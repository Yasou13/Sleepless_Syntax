"""Live plan and crew computations behind POST /api/plan/live and /api/crew/live (H06: split out of
server.py). Pure functions of the request body; the server runs them in a worker thread (H05).
``resilience.server`` re-exports these names, so existing imports keep working.
"""
from __future__ import annotations

import hashlib
import json
import math
import time
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

from starlette.responses import JSONResponse

from resilience.crew_recovery import optimize_scenario_crew_recovery
from resilience.economics import estimate_plan_economics
from resilience.optimize import plan
from resilience.pipeline import load_intervention_costs, plan_grid
from resilience.readiness import inputs_dir
from resilience.sources.city import load_config

from resilience.live_data import (
    LIVE_CITY_CONFIGS, LIVE_HAZARDS, _apply_custom_overrides, _get_city, _load_base_scenario, _segment_geometry_map, city_package_ready,
)

DRILL_DRAFT_NOTE = "TATBIKAT TASLAGI - is emri degildir. Depodan is yerine intikal suresi modelde yok; is sureleri varsayimdir; sahaya gondermeden once yetkili saha dogrulamasi gerekir."


@lru_cache(maxsize=32)
def _file_digest(path: Path, size: int, modified_ns: int) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _digest(path: Path) -> str:
    stat = path.stat()
    return _file_digest(path, stat.st_size, stat.st_mtime_ns)


def _live_identity(city, scenario, res, budget, threshold_min, *, model, inputs, choices):
    """Identify the method, package contents, hazard inputs, and effective choices."""
    from resilience.plan import result_identity

    root = Path(city.root)
    h = hashlib.sha256((root / "manifest.json").read_bytes())
    h.update(json.dumps(scenario.get("edge_impacts") or [], sort_keys=True, default=str).encode())
    h.update(json.dumps(sorted(scenario.get("disabled_facility_ids") or []), default=str).encode())
    # Keep pre-existing Atlasova identities for the standard, unmodified requests.
    if city.city_id != "atlasova" or choices:
        files = {name: _digest(root / name) for name in ("drive.graphml", "demand.geojson", "facilities.geojson")}
        h.update(json.dumps({
            "city": city.city_id, "scenario": scenario["scenario_id"], "model": model,
            "files": files, "inputs": inputs, "choices": choices,
        }, sort_keys=True, default=str).encode())
    method = "robust_mean/greedy" if model == "earthquake_robust" else "greedy"
    seed = res.get("simulation_seed", res.get("seed", 42))
    return result_identity(method=method, data_version=h.hexdigest(), seed=int(seed),
                           threshold_s=threshold_min * 60.0, budget_units=budget,
                           candidate_costs=res.get("candidate_costs") or {},
                           chosen_ids=res["chosen_ids"] if city.city_id != "atlasova" or choices else None)


def _robust_earthquake(city, config, scenario_id, budget, threshold_s, *, include_comparisons):
    from resilience.hazards.earthquake import load_building_exposure, load_scenarios, plan_robust, simulate_configured

    inp = inputs_dir(config)
    scenario_file = inp / "earthquake_scenarios.yaml"
    scenario = next((item for item in load_scenarios(scenario_file) if item["id"] == scenario_id), None)
    if scenario is None:
        raise LookupError(scenario_id)
    exposure_file = inp / "building_exposure.geojson"
    uses_exposure = scenario.get("use_building_exposure", exposure_file.is_file())
    exposure = load_building_exposure(exposure_file) if uses_exposure else None
    cost_file = inp / "intervention_costs.csv"
    costs = load_intervention_costs(cost_file)
    settings = config.get("earthquake") or {}
    simulation = simulate_configured(city, scenario, settings, costs, exposure)
    result = plan_robust(city, simulation, budget, threshold_s, time_budget_s=float(settings.get("time_budget_s", 60)),
                         include_comparisons=include_comparisons)
    inputs = {"scenario": scenario, "settings": settings, "costs": costs,
              "building_exposure": _digest(exposure_file) if uses_exposure else None}
    return result, inputs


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


def plan_live_response(body: dict[str, Any], t0: float | None = None, *, include_comparisons=True) -> JSONResponse:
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

    raw_inv = body.get("new_investment_segments") or []
    if not isinstance(raw_inv, list):
        return _bad_param("new_investment_segments bir liste olmalıdır")
    lists = {}
    for key in ("exclude_candidates", "pin_candidates", "user_list"):
        raw = body.get(key) or []
        if not isinstance(raw, list):
            return _bad_param(f"{key} bir liste olmalıdır")
        lists[key] = [str(x) for x in raw]

    # A conventional earthquake baseline uses the same realizations as the ready plan.
    # The threshold model remains available for unsupported what-if operations.
    baseline_disabled = base_sc.get("disabled_facility_ids") or []
    modified = (stress_multiplier != 1.0 or protected_segments or extra_closed_segments or raw_inv
                or any(lists.values())
                or (disabled_facility_ids is not None and set(disabled_facility_ids) != set(baseline_disabled)))
    robust = hazard == "earthquake" and not modified
    model = "earthquake_robust" if robust else "earthquake_threshold" if hazard == "earthquake" else "flood"
    config = load_config(LIVE_CITY_CONFIGS[city_id]) if city_id != "atlasova" else {}
    grid = plan_grid(config)
    identity_inputs = {}
    population_focus = None
    if hazard == "flood" and city_id != "atlasova":
        from resilience.hazards.population_focus import focus_flood_population, population_raster

        reference = next((ref for ref in base_sc.get("source_refs") or []
                          if ref.get("layer") == "analysis_aoi03" and ref.get("extent_file")), None)
        if reference:
            try:
                city, population_focus = focus_flood_population(city, config, reference)
            except (OSError, ValueError) as exc:
                return JSONResponse({"error": str(exc), "code": "population_scope_unavailable"}, status_code=409)
            # Disabled facilities must belong to the engine's effective population view.
            unknown = _unknown_facilities(city, disabled_facility_ids or [])
            if unknown:
                return _bad_param(f"Çalışma alanı dışında kalan tesis: {', '.join(unknown)}")
            model = "flood_aoi03"
            identity_inputs = {"scope": population_focus, "polygon": _digest(city.root / reference["extent_file"]),
                               "raster": _digest(population_raster(config)), "grid": grid,
                               "require_complete_greedy": not modified}
        elif city_id == "valencia_south":
            return JSONResponse({"error": "AOI03 çalışma alanı tanımı eksik.",
                                 "code": "population_scope_unavailable"}, status_code=409)

    # E02: pre-event investment consumes the same budget before post-event repair.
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

    grouping = "segment" if city_id == "atlasova" else grid["flood_grouping"]
    time_budget = (float(grid.get("time_budget_s", 10.0)) if model == "flood_aoi03" else
                   4.0 if city_id == "atlasova" else 6.0)
    try:
        if robust:
            res, identity_inputs = _robust_earthquake(city, config, base_sc["scenario_id"], budget,
                                                       threshold_min * 60.0, include_comparisons=include_comparisons)
        else:
            res = plan(
                city, sc, budget_units=budget - inv_cost, threshold_s=threshold_min * 60.0, method="greedy",
                seed=42, grouping=grouping, time_budget_s=time_budget,
                exclude_candidates=lists["exclude_candidates"], pin_candidates=lists["pin_candidates"],
                include_comparisons=include_comparisons, require_complete_greedy=bool(population_focus) and not modified,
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
    except OSError:
        return JSONResponse({"error": "Deprem gerçekleşmelerinin girdileri eksik.",
                             "code": "scenario_inputs_missing"}, status_code=409)
    except LookupError:
        return JSONResponse({"error": "Deprem senaryosu bulunamadı.", "code": "unknown_scenario"}, status_code=404)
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
            "step": st.get("order"),
            "intervention_id": st.get("intervention_id"),
            "label": st.get("label") or st.get("intervention_id"),
            "cost_units": st.get("cost_units"),
            "cumulative_cost_units": st.get("cumulative_cost"),
            "gain_pop_est": round(float(st.get("gain_pop_est") or 0.0), 1),
            "cumulative_accessible_pop_est": round(disrupted_pop + float(st.get("cumulative_pop_est") or 0.0), 1),
            "segment_ids": st.get("segment_ids") or [],
            "geometries": geoms[:12],
        })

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

    choices = {}
    if modified or protection_effectiveness != 1.0:
        choices = {"investment": new_investment, "protection": protected_segments,
                   "effectiveness": protection_effectiveness, "stress_multiplier": stress_multiplier,
                   "extra_closed_segments": extra_closed_segments, **lists}
    identity = None
    if res["status"] == "complete":
        identity_scenario = {**sc, "edge_impacts": []} if robust else sc
        identity = _live_identity(city, identity_scenario, res, budget, threshold_min,
                                  model=model, inputs=identity_inputs, choices=choices)

    return JSONResponse({
        "mode": "live",
        "plan_model": model,
        "plan_status": res["status"],
        "population_focus": population_focus,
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
        "identity": identity,
        "economics": econ,
        "assumptions": (res.get("warnings") if robust else sc.get("assumptions")) or [],
        "runtime_s": round(time.perf_counter() - t0, 3),
        "computed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    })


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
