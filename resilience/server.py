"""Live Starlette API + static web server for Resilience Atlas.

Turns the static Resilience Atlas web frontend into a live, interactive
municipal decision-support OS while remaining 100% backward-compatible with
static-file hosting (`python -m http.server -d web 8080`).

Start with:
    python scripts/serve.py [--host 127.0.0.1] [--port 8080]
"""
from __future__ import annotations

import csv
import io
import hashlib
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from starlette.concurrency import run_in_threadpool
from starlette.applications import Starlette
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from resilience.crew_recovery import optimize_scenario_crew_recovery
from resilience.economics import default_currency_for_city, estimate_plan_economics
from resilience.hazards.earthquake import load_scenarios, simulate
from resilience.live_telemetry import fetch_live_telemetry
from resilience.optimize import plan
from resilience.preparedness import build_preparedness_brief
from resilience.sources.city import flood_scenario_paths, load_city, load_flood_scenario, resolve_city_dir
from resilience.whatif import apply_flood_whatif_scenario

ROOT = Path(__file__).resolve().parents[1]
WEB_DIR = ROOT / "web"
DATA_DIR = WEB_DIR / "public" / "data"

LIVE_CITY_CONFIGS: dict[str, Path] = {
    "atlasova": ROOT / "configs" / "atlasova.yaml",
    "valencia_south": ROOT / "configs" / "valencia_south.yaml",
    "manisa_center": ROOT / "configs" / "manisa_center.yaml",
    "istanbul_kadikoy_uskudar": ROOT / "configs" / "istanbul_kadikoy_uskudar.yaml",
}

LIVE_HAZARDS: dict[str, list[str]] = {
    "atlasova": ["flood"],
    "valencia_south": ["flood"],
    "manisa_center": ["earthquake"],
    "istanbul_kadikoy_uskudar": ["earthquake"],
}
_CITY_CACHE: dict[str, Any] = {}
_SCENARIO_CACHE: dict[tuple[str, str, str], dict[str, Any]] = {}
_STARTED_AT = time.time()


DRILL_DRAFT_NOTE = "TATBIKAT TASLAGI - is emri degildir. Depodan is yerine intikal suresi modelde yok; is sureleri varsayimdir; sahaya gondermeden once yetkili saha dogrulamasi gerekir."
_PACKAGE_FILES = ("manifest.json", "core.geojson", "drive.graphml", "walk.graphml", "demand.geojson", "facilities.geojson")


def _live_identity(city, scenario: dict[str, Any], res: dict[str, Any], budget: float, threshold_min: float) -> dict[str, Any]:
    """E01: method, data version, seed, threshold, budget and candidate/cost identity of a live result."""
    from resilience.plan import result_identity
    manifest = Path(getattr(city, "root", "") or "") / "manifest.json"
    h = hashlib.sha256(manifest.read_bytes() if manifest.is_file() else b"")
    h.update(json.dumps(scenario.get("edge_impacts") or [], sort_keys=True, default=str).encode())
    h.update(json.dumps(sorted(scenario.get("disabled_facility_ids") or []), default=str).encode())
    return result_identity(method="greedy", data_version=h.hexdigest(), seed=int(res.get("seed", 42)),
                           threshold_s=threshold_min * 60.0, budget_units=budget,
                           candidate_costs=res.get("candidate_costs") or {})


def _bad_param(message: str) -> JSONResponse:
    return JSONResponse({"error": message, "code": "bad_parameter"}, status_code=400)


def _finite(body: dict[str, Any], key: str, default: float) -> float:
    """H04: a numeric request field must be a finite number ("NaN", "inf" and text are rejected)."""
    value = float(body.get(key, default))
    if not math.isfinite(value):
        raise ValueError(f"{key} sonlu bir sayı olmalıdır")
    return value


def _unknown_facilities(city, ids) -> list[str]:
    """H04: facility ids that do not exist in the city (a typo must not silently disable nothing)."""
    known = {f.facility_id for f in city.facilities}
    return [str(x) for x in ids if str(x) not in known]


def city_package_ready(city_id: str) -> bool:
    """True when the city's network package is installed (B10: no live ops without it)."""
    cfg_path = LIVE_CITY_CONFIGS.get(city_id)
    if cfg_path is None or not cfg_path.is_file():
        return False
    try:
        root = resolve_city_dir(cfg_path)
    except Exception:
        return False
    return all((Path(root) / name).exists() for name in _PACKAGE_FILES)


def _get_city(city_id: str):
    if city_id not in LIVE_CITY_CONFIGS:
        raise KeyError(f"Desteklenmeyen canlı şehir: {city_id}")
    if city_id not in _CITY_CACHE:
        _CITY_CACHE[city_id] = load_city(LIVE_CITY_CONFIGS[city_id])
    return _CITY_CACHE[city_id]


def _load_earthquake_cfg(city_id: str, scenario_id: str) -> dict[str, Any]:
    candidates = [
        ROOT / "data" / "inputs" / city_id / "earthquake_scenarios.yaml",
        ROOT / "data" / "fixtures" / city_id / "inputs" / "earthquake_scenarios.yaml",
    ]
    for path in candidates:
        if path.is_file():
            scs = load_scenarios(path)
            for s in scs:
                if s["id"] == scenario_id:
                    return s
            if scs:
                return scs[0]
    raise KeyError(f"Deprem senaryosu bulunamadı: {city_id}/{scenario_id}")


def _build_earthquake_deterministic_scenario(city, city_id: str, scenario_id: str) -> dict[str, Any]:
    """Build a deterministic expected-impact earthquake scenario (fast, repeatable)
    from exported hazard probabilities or a quick seeded Monte Carlo run."""
    key = (city_id, "earthquake", scenario_id)
    if key in _SCENARIO_CACHE:
        return _SCENARIO_CACHE[key]

    eq_cfg = _load_earthquake_cfg(city_id, scenario_id)
    haz_path = DATA_DIR / city_id / "scenarios" / "earthquake" / scenario_id / "hazard.geojson"
    seg_probs: dict[str, dict[str, float]] = {}

    if haz_path.is_file():
        gj = json.loads(haz_path.read_text(encoding="utf-8"))
        for feat in gj.get("features") or []:
            props = feat.get("properties") or {}
            if props.get("layer") != "segment":
                continue
            seg_id = str(props.get("physical_segment_id") or feat.get("id") or "")
            if not seg_id:
                continue
            p_closed = float(props.get("closure_probability") or 0.0)
            seg_probs[seg_id] = {"closed": p_closed, "slow": max(0.0, min(0.5, p_closed * 0.5))}

    if not seg_probs:
        sim = simulate(city, eq_cfg, realizations=5, seed=42)
        for row in sim.get("segment_probabilities") or []:
            seg_id = str(row["physical_segment_id"])
            p_closed = float(row.get("closure_probability") or 0.0)
            seg_probs[seg_id] = {"closed": p_closed, "slow": max(0.0, min(0.5, p_closed * 0.5))}

    # Map segment IDs to graph edges for direct flood-format edge_impacts
    edges_by_seg: dict[str, list[tuple[Any, Any, Any, dict[str, Any]]]] = {}
    for u, v, k, data in city.drive.edges(keys=True, data=True):
        seg = str(data.get("physical_segment_id") or "")
        if seg:
            edges_by_seg.setdefault(seg, []).append((u, v, k, data))

    impacts = []
    road_evidence = []
    # Keep top impacted segments so live optimization runs in <2s while capturing key corridors.
    ranked_segs = sorted(seg_probs.items(), key=lambda kv: -kv[1]["closed"])
    for seg_id, probs in ranked_segs:
        p_closed = probs["closed"]
        if p_closed < 0.20:
            continue
        is_closed = p_closed >= 0.35
        status = "closed" if is_closed else "slow"
        road_evidence.append({
            "physical_segment_id": seg_id,
            "damage_class": "Damaged" if is_closed else "Possibly damaged",
        })
        for u, v, k, data in edges_by_seg.get(seg_id, []):
            reopen_cost = round(max(0.5, float(data.get("length_m") or 150.0) / 1000.0), 3)
            impacts.append({
                "u": u,
                "v": v,
                "key": k,
                "physical_segment_id": seg_id,
                "status": status,
                "multiplier": None if is_closed else 2.5,
                "reopen_cost_units": reopen_cost,
                "reason": f"Deprem beklenen kapanma olasılığı %{round(p_closed * 100)}",
            })

    sc = {
        "schema_version": "2",
        "city_id": city_id,
        "scenario_id": scenario_id,
        "hazard_type": "earthquake",
        "kind": "SCENARIO",
        "network": "drive",
        "edge_impacts": impacts,
        "road_evidence": road_evidence,
        "segment_probabilities": seg_probs,
        "disabled_facility_ids": list(eq_cfg.get("disabled_facility_ids") or []),
        "assumptions": [
            f"Deprem canlı senaryo: M{eq_cfg['magnitude']:g}, derinlik {eq_cfg['depth_km']:g} km (olursa senaryosu, tahmin değildir).",
            "Canlı modda ≥%35 kapanma olasılıklı yollar kapalı (enkaz/hasar), %20–35 arası yavaşlamış (kontrol) kabul edilir.",
        ],
    }
    _SCENARIO_CACHE[key] = sc
    return sc


def _load_base_scenario(city, city_id: str, hazard: str, scenario_id: str | None) -> dict[str, Any]:
    hz = hazard.lower()
    if hz == "flood":
        paths = flood_scenario_paths(city)
        if not paths:
            raise KeyError(f"{city_id} için sel senaryosu yok")
        # H04: an unknown scenario id is an error, never a silent fallback to the first file.
        if scenario_id:
            chosen = next((p for p in paths if p.stem == scenario_id), None)
            if chosen is None:
                raise LookupError(f"Bilinmeyen senaryo: {scenario_id}")
        else:
            chosen = paths[0]
        key = (city_id, "flood", chosen.stem)
        if key not in _SCENARIO_CACHE:
            from dataclasses import asdict, is_dataclass
            raw = load_flood_scenario(chosen, city)
            _SCENARIO_CACHE[key] = asdict(raw) if is_dataclass(raw) else dict(raw)
        return _SCENARIO_CACHE[key]
    if hz == "earthquake":
        eq_id = scenario_id
        if not eq_id:
            city_meta = json.loads((DATA_DIR / city_id / "city.json").read_text(encoding="utf-8"))
            eq_id = (city_meta.get("default_cases") or {}).get("earthquake")
            if not eq_id:
                eq_id = city_meta["scenarios"]["earthquake"][0]["scenario_id"]
        known = {s.get("scenario_id") for s in (json.loads((DATA_DIR / city_id / "city.json").read_text(encoding="utf-8"))
                                                .get("scenarios") or {}).get("earthquake") or []}
        if known and eq_id not in known:
            raise LookupError(f"Bilinmeyen senaryo: {eq_id}")
        return _build_earthquake_deterministic_scenario(city, city_id, eq_id)
    raise ValueError(f"Canlı ağ optimizasyonu için desteklenmeyen tehlike: {hazard}")


def _segment_geometry_map(city_id: str, hazard: str, scenario_id: str) -> dict[str, Any]:
    """Load GeoJSON geometries for hazard segments from web/public/data."""
    haz_path = DATA_DIR / city_id / "scenarios" / hazard / scenario_id / "hazard.geojson"
    if not haz_path.is_file():
        return {}
    gj = json.loads(haz_path.read_text(encoding="utf-8"))
    by_id: dict[str, Any] = {}
    for feat in gj.get("features") or []:
        props = feat.get("properties") or {}
        for k in (feat.get("id"), props.get("intervention_id"), props.get("physical_segment_id")):
            if k:
                by_id.setdefault(str(k), []).append(feat["geometry"])
    return by_id


def _apply_custom_overrides(
    city,
    base_sc: dict[str, Any],
    *,
    protected_segments: list[str] | None = None,
    disabled_facility_ids: list[str] | None = None,
    extra_closed_segments: list[str] | None = None,
    stress_multiplier: float = 1.0,
) -> dict[str, Any]:
    sc = apply_flood_whatif_scenario(
        base_sc,
        protected_segments=protected_segments or (),
        protect_hospitals=False,
        stress_multiplier=max(0.5, min(4.0, float(stress_multiplier or 1.0))),
    )
    if disabled_facility_ids is not None:
        sc["disabled_facility_ids"] = [str(x) for x in disabled_facility_ids]
    if extra_closed_segments:
        existing_segs = {str(imp.get("physical_segment_id")) for imp in sc.get("edge_impacts") or []}
        extras = [str(s) for s in extra_closed_segments if str(s) not in existing_segs]
        if extras:
            extra_set = set(extras)
            for u, v, k, data in city.drive.edges(keys=True, data=True):
                seg = str(data.get("physical_segment_id") or "")
                if seg in extra_set:
                    reopen_cost = round(max(0.5, float(data.get("length_m") or 150.0) / 1000.0), 3)
                    sc["edge_impacts"].append({
                        "u": u,
                        "v": v,
                        "key": k,
                        "physical_segment_id": seg,
                        "status": "closed",
                        "multiplier": None,
                        "reopen_cost_units": reopen_cost,
                        "reason": "Kullanıcı canlı 'Ne Olursa?' kapanışı",
                    })
    sc["scenario_id"] = base_sc.get("scenario_id", sc.get("scenario_id"))
    sc["hazard_type"] = base_sc.get("hazard_type", "flood")
    return sc


async def api_health(request: Request) -> JSONResponse:
    return JSONResponse({
        "ok": True,
        "engine": "resilience-atlas-live",
        "version": "2.0",
        "uptime_s": round(time.time() - _STARTED_AT, 1),
        "live_cities": sorted(c for c in LIVE_CITY_CONFIGS if city_package_ready(c)),
        "missing_package_cities": sorted(c for c in LIVE_CITY_CONFIGS if not city_package_ready(c)),
        # H04: capability per city, so the UI can tell "no package" from "hazard not supported".
        "cities": {c: {"package_ready": city_package_ready(c), "live_hazards": LIVE_HAZARDS.get(c, [])}
                   for c in sorted(LIVE_CITY_CONFIGS)},
        "loaded_cities": sorted(_CITY_CACHE.keys()),
        "capabilities": [
            "live_network_optimization",
            "live_whatif_hospital_outage",
            "live_whatif_corridor_hardening",
            "live_multi_crew_scheduling",
            "live_drought_policy_simulation",
            "live_open_data_telemetry",
            "dispatch_export_geojson_csv",
        ],
    })


async def api_telemetry(request: Request) -> JSONResponse:
    force = request.query_params.get("refresh") in ("1", "true", "yes")
    data = fetch_live_telemetry(force=force, save_snapshot=force)
    return JSONResponse(data)


async def api_preparedness(request: Request) -> JSONResponse:
    brief = build_preparedness_brief()
    brief["live_telemetry"] = fetch_live_telemetry(force=False, save_snapshot=False)
    return JSONResponse(brief)


async def api_city_interactive(request: Request) -> JSONResponse:
    city_id = request.path_params["city_id"]
    city_path = DATA_DIR / city_id / "city.json"
    if not city_path.is_file():
        return JSONResponse({"error": f"Şehir bulunamadı: {city_id}"}, status_code=404)
    city_meta = json.loads(city_path.read_text(encoding="utf-8"))
    fac_path = DATA_DIR / city_id / "layers" / "facilities.geojson"
    hospitals = []
    if fac_path.is_file():
        fac = json.loads(fac_path.read_text(encoding="utf-8"))
        for f in fac.get("features") or []:
            p = f.get("properties") or {}
            if p.get("type") == "hospital":
                hospitals.append({
                    "facility_id": p.get("facility_id"),
                    "name": p.get("name") or p.get("facility_id"),
                    "coords": f["geometry"]["coordinates"],
                })

    # Collect top candidate corridors from default flood/earthquake scenario
    corridors = []
    hazard = "flood" if (city_meta.get("scenarios") or {}).get("flood") else "earthquake"
    default_case = (city_meta.get("default_cases") or {}).get(hazard)
    if not default_case and (city_meta.get("scenarios") or {}).get(hazard):
        default_case = city_meta["scenarios"][hazard][0]["scenario_id"]
    if default_case:
        plans_path = DATA_DIR / city_id / "scenarios" / hazard / default_case / "plans.json"
        if plans_path.is_file():
            pdoc = json.loads(plans_path.read_text(encoding="utf-8"))
            seen = set()
            for pl in pdoc.get("plans") or []:
                for st in pl.get("steps") or []:
                    sid = st.get("intervention_id")
                    if sid and sid not in seen:
                        seen.add(sid)
                        corridors.append({
                            "id": sid,
                            "segment_ids": st.get("segment_ids") or [sid],
                            "label": st.get("label") or sid,
                            "cost_units": st.get("cost_units"),
                            "gain_pop_est": st.get("gain_pop_est"),
                        })
                    if len(corridors) >= 12:
                        break
                if len(corridors) >= 12:
                    break

    return JSONResponse({
        "city_id": city_id,
        "name": city_meta.get("name"),
        "live_capable": city_package_ready(city_id),
        "default_hazard": hazard,
        "default_case": default_case,
        "currency": default_currency_for_city(city_id),
        "hospitals": hospitals[:40],
        "corridors": corridors,
    })


async def api_plan_live(request: Request) -> JSONResponse:
    t0 = time.perf_counter()
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"error": "Geçersiz JSON gövdesi"}, status_code=400)
    if not isinstance(body, dict):
        return _bad_param("İstek gövdesi bir JSON nesnesi olmalıdır")
    # H05: the search runs in a worker thread, so a long plan never holds up other users' requests.
    return await run_in_threadpool(plan_live_response, body, t0)


def plan_live_response(body: dict[str, Any], t0: float | None = None) -> JSONResponse:
    """The live plan computation behind ``POST /api/plan/live``; scripts call it directly (E01)."""
    t0 = time.perf_counter() if t0 is None else t0
    city_id = str(body.get("city_id") or "atlasova")
    hazard = str(body.get("hazard") or "flood").lower()
    scenario_id = body.get("scenario_id")
    try:
        budget = _finite(body, "budget", 4.0)
        threshold_min = _finite(body, "threshold_min", 15.0)
        stress_multiplier = _finite(body, "stress_multiplier", 1.0)
    except ValueError as exc:
        msg = str(exc) if "sonlu" in str(exc) else "budget, threshold_min ve stress_multiplier sonlu sayı olmalıdır"
        return _bad_param(msg)
    except TypeError:
        return _bad_param("budget, threshold_min ve stress_multiplier sonlu sayı olmalıdır")
    if city_id not in LIVE_CITY_CONFIGS:
        return JSONResponse({"error": f"Canlı motor bu şehri desteklemiyor: {city_id}", "code": "unsupported_city"},
                            status_code=404)
    protected_segments = [str(x) for x in (body.get("protected_segments") or [])]
    disabled_facility_ids = body.get("disabled_facility_ids")
    extra_closed_segments = [str(x) for x in (body.get("extra_closed_segments") or [])]
    try:
        # E03: probability that the existing protection package works in this event (1 = fully effective).
        protection_effectiveness = _finite(body, "protection_effectiveness", 1.0)
    except (TypeError, ValueError):
        return _bad_param("protection_effectiveness 0 ile 1 arasında bir sayı olmalıdır")
    if not 0.0 <= protection_effectiveness <= 1.0:
        return _bad_param("protection_effectiveness 0 ile 1 arasında olmalıdır")
    currency = body.get("currency")
    budget_unit_cost = body.get("budget_unit_cost")
    repair_crew_hour_cost = body.get("repair_crew_hour_cost")

    if budget < 0 or budget > 50:
        return _bad_param("Bütçe 0 ile 50 arasında olmalıdır")
    if threshold_min < 3 or threshold_min > 90:
        return _bad_param("Erişim eşiği 3 ile 90 dakika arasında olmalıdır")

    if city_id in LIVE_CITY_CONFIGS and not city_package_ready(city_id):
        return JSONResponse({"error": "Şehir paketi yok; hazır plan kullanılmalı.", "code": "package_missing",
                             "city_id": city_id}, status_code=409)
    if hazard not in LIVE_HAZARDS.get(city_id, []):
        return _bad_param(f"{city_id} için canlı hesap desteklenmeyen tehlike: {hazard}")
    try:
        city = _get_city(city_id)
        base_sc = _load_base_scenario(city, city_id, hazard, scenario_id)
    except LookupError as exc:
        return JSONResponse({"error": str(exc).strip("'\""), "code": "unknown_scenario"}, status_code=404)
    except ValueError as exc:
        return _bad_param(str(exc))
    if disabled_facility_ids is not None:
        if not isinstance(disabled_facility_ids, list):
            return _bad_param("disabled_facility_ids bir liste olmalıdır")
        unknown = _unknown_facilities(city, disabled_facility_ids)
        if unknown:
            return _bad_param(f"Bilinmeyen tesis kimliği: {', '.join(unknown)}")

    # E02: a new investment hardens closed segments before the event and is paid from the budget. Its
    # cost is the segment's scenario reopen cost (planning assumption); the rest of the budget goes to
    # post-event repair on the network that the investment already kept open, so nothing is counted twice.
    raw_inv = body.get("new_investment_segments") or []
    if not isinstance(raw_inv, list):
        return _bad_param("new_investment_segments bir liste olmalıdır")
    new_investment = [str(x) for x in raw_inv if str(x) not in protected_segments]
    sc_existing = _apply_custom_overrides(
        city,
        base_sc,
        protected_segments=protected_segments,
        disabled_facility_ids=disabled_facility_ids,
        extra_closed_segments=extra_closed_segments,
        stress_multiplier=stress_multiplier,
    )
    inv_costs = {str(imp.get("physical_segment_id")): float(imp.get("reopen_cost_units") or 0.0)
                 for imp in sc_existing.get("edge_impacts") or [] if imp.get("status") == "closed"}
    unknown_inv = [s for s in new_investment if s not in inv_costs]
    if unknown_inv:
        return _bad_param(f"Yeni yatırım yalnız bu senaryoda kapanan yol kesimine yapılabilir: {', '.join(unknown_inv)}")
    inv_cost = sum(inv_costs[s] for s in new_investment)
    if inv_cost > budget + 1e-9:
        return _bad_param(f"Yeni yatırımın maliyeti ({inv_cost:g} birim) bütçeyi ({budget:g} birim) aşıyor")
    sc = sc_existing if not new_investment else _apply_custom_overrides(
        city,
        base_sc,
        protected_segments=protected_segments + new_investment,
        disabled_facility_ids=disabled_facility_ids,
        extra_closed_segments=extra_closed_segments,
        stress_multiplier=stress_multiplier,
    )

    grouping = "segment" if city_id == "atlasova" else "road"
    time_budget = 6.0 if city_id != "atlasova" else 4.0
    # F05/F06: rejected and required candidates, and the user's own list, use the same budget cap.
    lists = {}
    for key in ("exclude_candidates", "pin_candidates", "user_list"):
        raw = body.get(key) or []
        if not isinstance(raw, list):
            return _bad_param(f"{key} bir liste olmalıdır")
        lists[key] = [str(x) for x in raw]
    try:
        res = plan(
            city,
            sc,
            budget_units=budget - inv_cost,
            threshold_s=threshold_min * 60.0,
            method="greedy",
            seed=42,
            grouping=grouping,
            time_budget_s=time_budget,
            exclude_candidates=lists["exclude_candidates"],
            pin_candidates=lists["pin_candidates"],
        )
        user_res = None
        if lists["user_list"]:
            costs = {str(imp.get("physical_segment_id")): float(imp.get("reopen_cost_units") or 0.0)
                     for imp in sc.get("edge_impacts") or [] if imp.get("status") == "closed"}
            unknown_user = [x for x in lists["user_list"] if x not in costs]
            if unknown_user:
                return _bad_param(f"Kendi listede bu senaryoda kapanmayan yol kesimi var: {', '.join(unknown_user)}")
            user_cost = sum(costs[x] for x in lists["user_list"])
            if user_cost > budget - inv_cost + 1e-9:
                return _bad_param(f"Kendi listenin maliyeti ({user_cost:g} birim) bütçeyi ({budget - inv_cost:g} birim) aşıyor")
            user_res = plan(city, sc, budget_units=user_cost, threshold_s=threshold_min * 60.0, method="greedy",
                            seed=42, grouping=grouping, time_budget_s=time_budget, pin_candidates=lists["user_list"])
    except ValueError as exc:  # PinnedOverBudgetError and unsupported pin/grouping requests
        return _bad_param(str(exc))

    before_pop = float(res["before"]["accessible_pop_est"])
    disrupted_pop = float(res["disrupted"]["accessible_pop_est"])
    after_pop = float(res["after"]["accessible_pop_est"])
    loss_pop = max(0.0, before_pop - disrupted_pop)
    gain_pop = max(0.0, after_pop - disrupted_pop)
    existing_disrupted_pop = disrupted_pop
    if new_investment:
        from resilience.flood_opt import prepare_flood

        st_existing = prepare_flood(city, city.drive, sc_existing.get("edge_impacts") or [], threshold_min * 60.0,
                                    disabled_facility_ids=sc_existing.get("disabled_facility_ids") or ())
        existing_disrupted_pop = float(st_existing.disrupted["accessible_pop_est"])
    existing_loss_pop = max(0.0, before_pop - existing_disrupted_pop)
    new_investment_effect = max(0.0, disrupted_pop - existing_disrupted_pop)

    # When pre-disaster corridor hardening is active, also evaluate unmitigated
    # loss under the exact same stress & hospital settings so Mod 1 displays
    # the true population protected by pre-disaster hardening.
    unmitigated_disrupted_pop = existing_disrupted_pop
    unmitigated_loss_pop = existing_loss_pop
    mitigation_protected_pop = 0.0
    if protected_segments:
        from resilience.flood_opt import prepare_flood

        sc_unmit = _apply_custom_overrides(
            city,
            base_sc,
            protected_segments=[],
            disabled_facility_ids=disabled_facility_ids,
            extra_closed_segments=extra_closed_segments,
            stress_multiplier=stress_multiplier,
        )
        st_unmit = prepare_flood(
            city,
            city.drive,
            sc_unmit.get("edge_impacts") or [],
            threshold_min * 60.0,
            disabled_facility_ids=sc_unmit.get("disabled_facility_ids") or (),
        )
        unmitigated_disrupted_pop = float(st_unmit.disrupted["accessible_pop_est"])
        unmitigated_loss_pop = max(0.0, before_pop - unmitigated_disrupted_pop)
        mitigation_protected_pop = max(0.0, unmitigated_loss_pop - existing_loss_pop)

    geom_map = _segment_geometry_map(city_id, hazard, base_sc["scenario_id"])
    steps_out = []
    for st in res.get("steps") or []:
        geoms = list(geom_map.get(str(st.get("intervention_id")), []))
        if not geoms:
            for seg_id in st.get("segment_ids") or []:
                geoms.extend(geom_map.get(str(seg_id), []))
        steps_out.append({
            "step": st.get("step"),
            "intervention_id": st.get("intervention_id"),
            "label": st.get("label") or st.get("intervention_id"),
            "cost_units": st.get("cost_units"),
            "cumulative_cost_units": st.get("cumulative_cost_units"),
            "gain_pop_est": round(float(st.get("gain_pop_est") or 0.0), 1),
            "cumulative_accessible_pop_est": round(float(st.get("cumulative_accessible_pop_est") or 0.0), 1),
            "segment_ids": st.get("segment_ids") or [],
            "geometries": geoms[:12],
        })

    # Existing protection is an input assumption (no spend); only post-event repairs
    # chosen within the budget are spending. New investment is not modeled here.
    spent_units = float(res.get("spent_units") or 0.0) + inv_cost
    econ = estimate_plan_economics(
        city_id=city_id,
        gain_pop=gain_pop,
        loss_pop=loss_pop,
        spent_units=spent_units,
        step_count=len(steps_out),
        comparisons=res.get("comparisons"),
        currency=currency,
        repair_crew_hour_cost=float(repair_crew_hour_cost) if repair_crew_hour_cost else None,
        budget_unit_cost=float(budget_unit_cost) if budget_unit_cost else None,
    )

    return JSONResponse({
        "mode": "live",
        "city_id": city_id,
        "hazard": hazard,
        "scenario_id": base_sc["scenario_id"],
        "budget_units": budget,
        "spent_units": round(spent_units, 2),
        "threshold_min": threshold_min,
        "stress_multiplier": stress_multiplier,
        "protected_segments": protected_segments,
        "disabled_facility_ids": sc.get("disabled_facility_ids") or [],
        "before_accessible_pop_est": round(before_pop, 1),
        "unmitigated_disrupted_pop_est": round(unmitigated_disrupted_pop, 1),
        "unmitigated_loss_pop_est": round(unmitigated_loss_pop, 1),
        "mitigation_protected_pop_est": round(mitigation_protected_pop, 1),
        "disrupted_accessible_pop_est": round(disrupted_pop, 1),
        "after_accessible_pop_est": round(after_pop, 1),
        "loss_pop_est": round(loss_pop, 1),
        "gain_pop_est": round(gain_pop, 1),
        "steps": steps_out,
        "user_excluded_candidates": lists["exclude_candidates"],
        "pinned_candidates": lists["pin_candidates"],
        # F06: the user's own list against the recommendation and against no intervention, same budget cap.
        "user_list_comparison": None if user_res is None else {
            "budget_cap_units": round(budget - inv_cost, 2),
            "user_list": lists["user_list"],
            "user_spent_units": round(float(user_res["spent_units"]), 2),
            "user_gain_pop_est": round(float(user_res["after"]["accessible_pop_est"])
                                       - float(user_res["disrupted"]["accessible_pop_est"]), 1),
            "recommended_spent_units": round(float(res.get("spent_units") or 0.0), 2),
            "recommended_gain_pop_est": round(gain_pop, 1),
            "no_intervention_gain_pop_est": 0.0,
        },
        # Chosen candidates first, then the rest by id, so the list starts from the recommendation.
        "candidate_options": [
            {"id": k, "cost_units": v} for k, v in sorted(
                (res.get("candidate_costs") or {}).items(),
                key=lambda kv: (kv[0] not in set(res.get("chosen_ids") or []), kv[0]))
        ][:40],
        "existing_protection": {
            "protected_segments": protected_segments,
            "protected_pop_est": round(mitigation_protected_pop, 1),
            # E03: the package either works (probability p) or fails like no protection.
            "effectiveness": protection_effectiveness,
            "expected_protected_pop_est": round(protection_effectiveness * mitigation_protected_pop, 1),
            "expected_loss_pop_est": round(protection_effectiveness * existing_loss_pop
                                           + (1.0 - protection_effectiveness) * unmitigated_loss_pop, 1),
            "spent_units": 0.0,
            "note": ("Mevcut koruma varsayımı: bütçe dışı girdi, yeni yatırım değildir. Kısmi başarı, koruma "
                     "paketinin p olasılıkla tam çalıştığı, aksi hâlde korumasız gibi davrandığı varsayımıdır."),
        },
        "new_investment": {
            "segments": new_investment,
            "spent_units": round(inv_cost, 2),
            "effect_pop_est": round(new_investment_effect, 1),
            "note": ("Olay öncesi yol güçlendirme; maliyet senaryodaki yeniden açma birimi varsayılır. Etki, aynı olayda "
                     "mevcut korumaya göre önlenen erişim kaybıdır.") if new_investment else "Yeni yatırım seçilmedi.",
        },
        "post_event_repair": {
            "budget_units": round(budget - inv_cost, 2),
            "spent_units": round(float(res.get("spent_units") or 0.0), 2),
            "gain_pop_est": round(gain_pop, 1),
        },
        "comparisons": res.get("comparisons") or {},
        "identity": _live_identity(city, sc, res, budget, threshold_min),
        "economics": econ,
        "assumptions": sc.get("assumptions") or [],
        "runtime_s": round(time.perf_counter() - t0, 3),
        "computed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    })


async def api_crew_live(request: Request) -> JSONResponse:
    t0 = time.perf_counter()
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"error": "Geçersiz JSON gövdesi"}, status_code=400)
    if not isinstance(body, dict):
        return _bad_param("İstek gövdesi bir JSON nesnesi olmalıdır")
    return await run_in_threadpool(crew_live_response, body, t0)  # H05: same as the live plan


def crew_live_response(body: dict[str, Any], t0: float) -> JSONResponse:

    city_id = str(body.get("city_id") or "valencia_south")
    hazard = str(body.get("hazard") or ("flood" if city_id in ("valencia_south", "atlasova") else "earthquake")).lower()
    scenario_id = body.get("scenario_id")
    try:
        crew_count = int(_finite(body, "crew_count", 3))
        shift_hours = _finite(body, "shift_hours", 8.0)
        threshold_min = _finite(body, "threshold_min", 30.0 if city_id != "atlasova" else 10.0)
        stress_multiplier = _finite(body, "stress_multiplier", 1.0)
    except (TypeError, ValueError):
        return _bad_param("crew_count, shift_hours, threshold_min ve stress_multiplier sonlu sayı olmalıdır")
    protected_segments = [str(x) for x in (body.get("protected_segments") or [])]
    disabled_facility_ids = body.get("disabled_facility_ids")
    currency = body.get("currency")
    repair_crew_hour_cost = body.get("repair_crew_hour_cost")
    inspection_crew_hour_cost = body.get("inspection_crew_hour_cost")

    if crew_count < 1 or crew_count > 10:
        return JSONResponse({"error": "Ekip sayısı 1 ile 10 arasında olmalıdır"}, status_code=400)
    if shift_hours < 2 or shift_hours > 24:
        return JSONResponse({"error": "Vardiya süresi 2 ile 24 saat arasında olmalıdır"}, status_code=400)

    if city_id in LIVE_CITY_CONFIGS and not city_package_ready(city_id):
        return JSONResponse({"error": "Şehir paketi yok; hazır vardiya planı kullanılmalı.", "code": "package_missing",
                             "city_id": city_id}, status_code=409)
    try:
        city = _get_city(city_id)
        base_sc = _load_base_scenario(city, city_id, hazard, scenario_id)
    except LookupError as exc:
        return JSONResponse({"error": str(exc).strip("'\""), "code": "unknown_scenario"}, status_code=404)
    except ValueError as exc:
        return _bad_param(str(exc))
    except Exception as exc:  # keep the previous behaviour for other load failures
        return JSONResponse({"error": str(exc)}, status_code=404)
    if disabled_facility_ids is not None:
        if not isinstance(disabled_facility_ids, list):
            return _bad_param("disabled_facility_ids bir liste olmalıdır")
        unknown = _unknown_facilities(city, disabled_facility_ids)
        if unknown:
            return _bad_param(f"Bilinmeyen tesis kimliği: {', '.join(unknown)}")

    sc = _apply_custom_overrides(
        city,
        base_sc,
        protected_segments=protected_segments,
        disabled_facility_ids=disabled_facility_ids,
        stress_multiplier=stress_multiplier,
    )
    if base_sc.get("road_evidence") and not sc.get("road_evidence"):
        sc["road_evidence"] = base_sc["road_evidence"]

    crew_res = optimize_scenario_crew_recovery(
        city,
        sc,
        crew_count=crew_count,
        shift_hours=shift_hours,
        threshold_s=threshold_min * 60.0,
        hazard_type=hazard,
        max_candidates=28,
        time_budget_s=10.0,
        currency=currency,
        repair_crew_hour_cost=float(repair_crew_hour_cost) if repair_crew_hour_cost else None,
        inspection_crew_hour_cost=float(inspection_crew_hour_cost) if inspection_crew_hour_cost else None,
    )
    crew_res["mode"] = "live"
    crew_res["city_id"] = city_id
    crew_res["runtime_s"] = round(time.perf_counter() - t0, 3)
    crew_res["computed_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return JSONResponse(crew_res)


async def api_drought_whatif(request: Request) -> JSONResponse:
    """Live demand-conservation & rainfall stress simulator on real Cape Town Big-6 data."""
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"error": "Geçersiz JSON gövdesi"}, status_code=400)

    try:
        demand_reduction_pct = max(0.0, min(40.0, _finite(body, "demand_reduction_pct", 15.0)))
        rainfall_anomaly_pct = max(-50.0, min(30.0, _finite(body, "rainfall_anomaly_pct", 0.0)))
        alarm_threshold_pct = max(10.0, min(55.0, _finite(body, "alarm_threshold_pct", 30.0)))
    except (TypeError, ValueError):
        return _bad_param("demand_reduction_pct, rainfall_anomaly_pct ve alarm_threshold_pct sonlu sayı olmalıdır")

    ct_path = DATA_DIR / "cape_town" / "drought_series.json"
    if not ct_path.is_file():
        return JSONResponse({"error": "Cape Town serisi bulunamadı"}, status_code=404)
    doc = json.loads(ct_path.read_text(encoding="utf-8"))
    base_fc = doc.get("forecast_12m") or {}
    base_points = [float(v) for v in (base_fc.get("point") or [])]
    dates = list(base_fc.get("dates") or [])
    current_fill = float(doc.get("latest_fill_pct") or (base_points[0] if base_points else 47.9))

    # Monthly hydrological adjustment (explicit scenario sensitivity model):
    # - Baseline seasonal delta from persistence_seasonal forecast
    # - Each +10% demand conservation reduces monthly drawdown by ~1.2 percentage points of Big-6 capacity
    # - Rainfall anomaly scales positive seasonal inflow proportionally
    prev_base = current_fill
    sim_fill = current_fill
    policy_points = []
    stressed_points = []
    stress_fill = current_fill
    for bp in base_points:
        delta = bp - prev_base
        prev_base = bp
        inflow_adj = delta * (1.0 + rainfall_anomaly_pct / 100.0) if delta > 0 else delta * (1.0 - min(0.0, rainfall_anomaly_pct) / 200.0)
        stress_fill = max(0.0, min(100.0, stress_fill + inflow_adj))
        stressed_points.append(round(stress_fill, 1))

        # Conservation saves water steadily every month (~0.12 pp per 1% demand cut per month)
        monthly_saving_pp = demand_reduction_pct * 0.12
        sim_fill = max(0.0, min(100.0, sim_fill + inflow_adj + monthly_saving_pp))
        policy_points.append(round(sim_fill, 1))

    def _first_cross(vals: list[float]) -> str | None:
        for d, v in zip(dates, vals):
            if v <= alarm_threshold_pct:
                return d
        return None

    cross_no_policy = _first_cross(stressed_points)
    cross_with_policy = _first_cross(policy_points)
    min_no_policy = min(stressed_points) if stressed_points else current_fill
    min_with_policy = min(policy_points) if policy_points else current_fill

    return JSONResponse({
        "mode": "live",
        "city_id": "cape_town",
        "kind": "SCENARIO",
        "current_fill_pct": round(current_fill, 1),
        "demand_reduction_pct": demand_reduction_pct,
        "rainfall_anomaly_pct": rainfall_anomaly_pct,
        "alarm_threshold_pct": alarm_threshold_pct,
        "dates": dates,
        "baseline_points": base_points,
        "stressed_no_policy_points": stressed_points,
        "policy_points": policy_points,
        "min_fill_no_policy_pct": round(min_no_policy, 1),
        "min_fill_with_policy_pct": round(min_with_policy, 1),
        "buffer_gained_pp": round(min_with_policy - min_no_policy, 1),
        "alarm_month_no_policy": cross_no_policy,
        "alarm_month_with_policy": cross_with_policy,
        "alarm_averted": bool(cross_no_policy and not cross_with_policy),
        "note": (
            "Gerçek 2000–2026 Cape Town Big-6 baraj serisinin persistence_seasonal tabanı üzerinde "
            "talep tasarrufu ve yağış sapması duyarlılık senaryosudur; hidrolojik akım modeli değildir."
        ),
    })


async def api_dispatch_export(request: Request) -> Response:
    """Export an operational municipal dispatch plan as GeoJSON or CSV."""
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"error": "Geçersiz JSON gövdesi"}, status_code=400)

    fmt = str(body.get("format") or "csv").lower()
    city_id = str(body.get("city_id") or "valencia_south")
    hazard = str(body.get("hazard") or "flood")
    scenario_id = str(body.get("scenario_id") or "")
    assignments = body.get("assignments") or []
    steps = body.get("steps") or []

    if fmt == "csv":
        buf = io.StringIO()
        buf.write("\ufeff")  # UTF-8 BOM for Excel Turkish compatibility
        writer = csv.writer(buf)
        writer.writerow([f"# {DRILL_DRAFT_NOTE}"])  # B11: never looks like a work order
        if assignments:
            writer.writerow([
                "Sira", "Ekip", "Gorev_Rolu", "Is_ID", "Yol_Varlik_Adi",
                "Baslangic_Saat", "Bitis_Saat", "Sure_Saat", "Sehir", "Senaryo",
            ])
            for idx, a in enumerate(assignments, 1):
                start_h = float(a.get("start_h") or 0.0)
                finish_h = float(a.get("finish_h") or 0.0)
                writer.writerow([
                    idx,
                    f"Ekip {a.get('crew', 1)}",
                    a.get("crew_role") or "onarım",
                    a.get("task_id") or "",
                    a.get("label") or a.get("task_id") or "",
                    f"{start_h:.2f}",
                    f"{finish_h:.2f}",
                    f"{max(0.0, finish_h - start_h):.2f}",
                    city_id,
                    scenario_id,
                ])
        else:
            writer.writerow([
                "Sira", "Mudahale_ID", "Yol_Varlik_Adi", "Maliyet_Birimi",
                "Ek_Erisim_Kisi", "Toplam_Erisim_Kisi", "Sehir", "Senaryo",
            ])
            for idx, s in enumerate(steps, 1):
                writer.writerow([
                    idx,
                    s.get("intervention_id") or "",
                    s.get("label") or s.get("intervention_id") or "",
                    s.get("cost_units") or "",
                    round(float(s.get("gain_pop_est") or 0.0)),
                    round(float(s.get("cumulative_accessible_pop_est") or 0.0)),
                    city_id,
                    scenario_id,
                ])
        fname = f"resilience_atlas_dispatch_{city_id}_{scenario_id or hazard}.csv"
        return Response(
            content=buf.getvalue().encode("utf-8"),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{fname}"'},
        )

    if fmt == "geojson":
        geom_map = _segment_geometry_map(city_id, hazard, scenario_id) if scenario_id else {}
        features = []
        rows = assignments if assignments else steps
        for idx, row in enumerate(rows, 1):
            key = str(row.get("task_id") or row.get("intervention_id") or "")
            geoms = list(row.get("geometries") or []) or list(geom_map.get(key, []))
            if not geoms:
                for sid in row.get("segment_ids") or []:
                    geoms.extend(geom_map.get(str(sid), []))
            for geom in geoms[:6]:
                features.append({
                    "type": "Feature",
                    "geometry": geom,
                    "properties": {
                        "priority_rank": idx,
                        "city_id": city_id,
                        "hazard": hazard,
                        "scenario_id": scenario_id,
                        "id": key,
                        "label": row.get("label") or key,
                        "crew": row.get("crew"),
                        "crew_role": row.get("crew_role"),
                        "start_h": row.get("start_h"),
                        "finish_h": row.get("finish_h"),
                        "gain_pop_est": row.get("gain_pop_est"),
                        "cost_units": row.get("cost_units"),
                    },
                })
        fc = {
            "type": "FeatureCollection",
            "metadata": {
                "generator": "Resilience Atlas Live Dispatch Export",
                "status": "DRILL_DRAFT",
                "warning": DRILL_DRAFT_NOTE,
                "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "city_id": city_id,
                "hazard": hazard,
                "scenario_id": scenario_id,
                "feature_count": len(features),
            },
            "features": features,
        }
        fname = f"resilience_atlas_dispatch_{city_id}_{scenario_id or hazard}.geojson"
        return Response(
            content=json.dumps(fc, ensure_ascii=False, indent=2).encode("utf-8"),
            media_type="application/geo+json; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{fname}"'},
        )

    return JSONResponse({"error": f"Desteklenmeyen biçim: {fmt}"}, status_code=400)


def create_app() -> Starlette:
    routes = [
        Route("/api/health", api_health, methods=["GET"]),
        Route("/api/live/telemetry", api_telemetry, methods=["GET"]),
        Route("/api/preparedness", api_preparedness, methods=["GET"]),
        Route("/api/cities/{city_id}/interactive", api_city_interactive, methods=["GET"]),
        Route("/api/plan/live", api_plan_live, methods=["POST"]),
        Route("/api/crew/live", api_crew_live, methods=["POST"]),
        Route("/api/drought/whatif", api_drought_whatif, methods=["POST"]),
        Route("/api/dispatch/export", api_dispatch_export, methods=["POST"]),
        Mount("/", app=StaticFiles(directory=str(WEB_DIR), html=True), name="static"),
    ]
    app = Starlette(routes=routes)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    return app


app = create_app()
