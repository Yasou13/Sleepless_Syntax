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
import json
import time
from datetime import datetime, timezone

from starlette.concurrency import run_in_threadpool
from starlette.applications import Starlette
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from resilience.economics import default_currency_for_city
from resilience.live_telemetry import fetch_live_telemetry
from resilience.preparedness import build_preparedness_brief

from resilience.live_data import (  # noqa: F401  (H06: re-exported for scripts and tests)
    DATA_DIR, LIVE_CITY_CONFIGS, LIVE_HAZARDS, ROOT, WEB_DIR, _CITY_CACHE, _PACKAGE_FILES, _SCENARIO_CACHE,
    _apply_custom_overrides, _build_earthquake_deterministic_scenario, _get_city, _load_base_scenario,
    _load_earthquake_cfg, _segment_geometry_map, city_package_ready,
)
from resilience.live_plan import (  # noqa: F401
    DRILL_DRAFT_NOTE, _bad_param, _finite, _live_identity, _unknown_facilities, crew_live_response, plan_live_response,
)

_STARTED_AT = time.time()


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


async def api_crew_live(request: Request) -> JSONResponse:
    t0 = time.perf_counter()
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"error": "Geçersiz JSON gövdesi"}, status_code=400)
    if not isinstance(body, dict):
        return _bad_param("İstek gövdesi bir JSON nesnesi olmalıdır")
    return await run_in_threadpool(crew_live_response, body, t0)  # H05: same as the live plan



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


class RevalidatedStaticFiles(StaticFiles):
    """Browsers must revalidate (ETag) so an updated page or plan never shows up as the old one."""

    def file_response(self, *args: Any, **kwargs: Any) -> Response:
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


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
        Mount("/", app=RevalidatedStaticFiles(directory=str(WEB_DIR), html=True), name="static"),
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
