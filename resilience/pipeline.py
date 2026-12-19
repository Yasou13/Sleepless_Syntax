"""run_scenarios: compute every READY/DEGRADED module of a city over the
budget x threshold grid and write slim PlanResults under
``reports/scenarios/<city_id>/`` (MVP §7 Faz 7.1).
"""
from __future__ import annotations

import json
import os
from datetime import date, datetime, timezone
from pathlib import Path
from time import perf_counter
from typing import Any

from resilience.action_plan import build_action_plan
from resilience.readiness import city_readiness, inputs_dir
from resilience.schema import read_json, write_json
from resilience.sources.city import load_city, load_config

DEFAULT_GRID = {"budgets": [0, 1, 3, 5, 10], "thresholds_min": [15, 30, 60], "flood_grouping": "road"}
HEAT_FIXTURE = Path(__file__).resolve().parents[1] / "data" / "fixtures" / "member2" / "heat_forecast.json"
_DROP_METRICS = ("cell_access",)


def load_intervention_costs(path: Path) -> dict[str, float]:
    """intervention_costs.csv -> {intervention_type: cost_units}. Known types: bridge,
    road_segment (earthquake), water_point (water candidates without cost)."""
    import csv
    if not path.exists():
        return {}
    out = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for i, row in enumerate(csv.DictReader(stream), start=2):
            try:
                cost = float(row["cost_units"])
            except (KeyError, ValueError):
                raise ValueError(f"{path.name}:{i}: cost_units sayı olmalı") from None
            if cost <= 0:
                raise ValueError(f"{path.name}:{i}: cost_units > 0 olmalı")
            out[row["intervention_type"].strip()] = cost
    return out


def slim_metrics(metrics: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in metrics.items() if k not in _DROP_METRICS}


def slim_plan(result: dict[str, Any]) -> dict[str, Any]:
    """PlanResult without per-cell/per-node detail (keeps every summary number)."""
    out = {k: v for k, v in result.items() if k not in ("candidate_coverage",)}
    for stage in ("before", "disrupted", "after"):
        if stage in out:
            out[stage] = slim_metrics(out[stage])
    return out


def plan_grid(cfg: dict[str, Any]) -> dict[str, Any]:
    grid = {**DEFAULT_GRID, **(cfg.get("plan_grid") or {})}
    grid.setdefault("default_budget", 5 if 5 in grid["budgets"] else grid["budgets"][-1])
    grid.setdefault("default_threshold_min", grid["thresholds_min"][len(grid["thresholds_min"]) // 2])
    return grid


def _center(city) -> tuple[float, float]:
    w, s, e, n = city.manifest.core_bbox
    return (w + e) / 2, (s + n) / 2


def _write(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    write_json(obj, path)


def _run_grid(fn, budgets, thresholds) -> list[dict[str, Any]]:
    rows = []
    for threshold in thresholds:
        for budget in budgets:
            rows.append(slim_plan(fn(budget, threshold * 60)))
    return rows


def _headline(rows, grid, threshold_list):
    threshold = grid["default_threshold_min"] if grid["default_threshold_min"] in threshold_list else threshold_list[0]
    for row in rows:
        if row["budget_units"] == grid["default_budget"] and row["threshold_s"] == threshold * 60:
            return row
    return rows[-1] if rows else None


def _default_scenario(scenarios, severity):
    """Choose the configured reference severity for the city-level action plan."""
    return (next((sc for sc in scenarios if sc.get("scenario_case") == "central"), None)
            or next((sc for sc in scenarios if sc.get("severity") == severity), scenarios[0] if scenarios else None))


def run_scenarios(config_path: str | Path, out_root: str | Path | None = None, *, use_timesfm: bool = True,
                  log=print) -> dict[str, Any]:
    from resilience.optimize import plan

    cfg = load_config(config_path)
    fcfg = cfg.get("forecast") or {}
    if fcfg.get("timesfm_checkpoint"):
        os.environ["RESILIENCE_TIMESFM_CHECKPOINT"] = str(fcfg["timesfm_checkpoint"])
    if fcfg.get("timesfm_allow_noncommercial"):
        os.environ["RESILIENCE_TIMESFM_ALLOW_NONCOMMERCIAL"] = "1"
    city = load_city(config_path)
    readiness = city_readiness(config_path, city)
    root = Path(out_root or Path(cfg["_root"]) / "reports" / "scenarios") / city.city_id
    grid = plan_grid(cfg)
    budgets, thresholds = grid["budgets"], grid["thresholds_min"]
    summary: dict[str, Any] = {"city_id": city.city_id, "started_at": datetime.now(timezone.utc).isoformat(),
                               "grid": grid, "modules": {}, "use_timesfm": use_timesfm}
    _write(root / "readiness.json", readiness)
    headline: dict[str, dict[str, Any]] = {}
    mods = readiness["modules"]
    inp = inputs_dir(cfg)
    costs = load_intervention_costs(inp / "intervention_costs.csv")
    summary["intervention_costs"] = costs

    # ---------------- flood ------------------------------------------------ #
    if mods["flood"]["status"] in {"READY", "DEGRADED"}:
        t0 = perf_counter()
        scenarios = []
        for p in sorted((city.root / "hazards" / "flood").glob("*.json")):
            scenarios.append(read_json(p))
        active_ids = {sc["scenario_id"] for sc in scenarios}
        old_outputs = root / "flood"
        if old_outputs.exists():
            for stale in old_outputs.iterdir():
                if stale.is_dir() and stale.name not in active_ids:
                    for filename in ("plans.json", "scenario.json"):
                        generated = stale / filename
                        if generated.is_file() and not generated.is_symlink():
                            generated.unlink()
                    try:
                        stale.rmdir()
                    except OSError:
                        pass
        default_sev = (cfg.get("flood") or {}).get("default_severity")
        if default_sev and not (cfg.get("flood") or {}).get("all_severities"):
            chosen = [s for s in scenarios if s.get("severity") == default_sev]
            scenarios = chosen or scenarios
        if not scenarios and (inp / "hazard_flood.geojson").exists():
            from resilience.hazards.flood import build_flood_scenario
            scenarios = [build_flood_scenario(city, inp / "hazard_flood.geojson", "medium",
                                              metric_crs=cfg.get("metric_crs"), scenario_id="local_hazard_flood")]
        focus_city = city
        population_focus = None
        exposure_city = None
        exposure_focus = None
        aoi_ref = next((ref for sc in scenarios for ref in sc.get("source_refs", [])
                        if isinstance(ref, dict) and ref.get("layer") == "analysis_aoi03"
                        and ref.get("extent_file")), None)
        flood_extent_ref = next((ref for sc in scenarios for ref in sc.get("source_refs", [])
                                 if isinstance(ref, dict) and ref.get("layer") == "flood_extent"
                                 and ref.get("extent_file")), None)
        population_path = None
        if aoi_ref is not None or flood_extent_ref is not None:
            raw_dir = (cfg.get("paths") or {}).get("raw_dir")
            population_source = (cfg.get("sources") or {}).get("population") or {}
            population_url = population_source.get("url")
            if raw_dir and population_url:
                population_path = Path(raw_dir) / Path(population_url).name
        if aoi_ref is not None and population_path is not None and population_path.is_file():
            from resilience.hazards.population_focus import focus_population_on_polygon

            focus_city, population_focus = focus_population_on_polygon(
                city, city.root / aoi_ref["extent_file"], population_path,
                metric_crs=cfg.get("metric_crs", "EPSG:25830"),
                aggregate_factor=int((cfg.get("population") or {}).get("aggregate_factor", 1)))
            log(f"[run] flood population focus: {population_focus['label']}, "
                f"{population_focus['total_population_est']:.0f} tahmini kiÅŸi")
        if flood_extent_ref is not None and population_path is not None and population_path.is_file():
            from resilience.hazards.population_focus import focus_population_on_polygon

            exposure_city, exposure_focus = focus_population_on_polygon(
                city, city.root / flood_extent_ref["extent_file"], population_path,
                metric_crs=cfg.get("metric_crs", "EPSG:25830"),
                aggregate_factor=int((cfg.get("population") or {}).get("aggregate_factor", 1)),
                focus_label="Gözlenen sel izi içinde tahmini nüfus · proje core kesişimi",
                focus_scope_note=("CEMS AOI03 observedEventA_v2 Flooded area + Flood trace poligonlarının "
                                  "yalnız mevcut core_bbox ile kesişimi. Sel alanında yaşama tahminidir; "
                                  "erişim kaybı veya tahliye sayısı değildir."))
            log(f"[run] observed flood footprint population: "
                f"{exposure_focus['total_population_est']:.0f} tahmini kişi")
        for sc in scenarios:
            if sc.get("scenario_group") == "hospital_outage_sensitivity" and sc.get("scenario_status") == "NO_FACILITIES_MATCHED":
                _write(root / "flood" / sc["scenario_id"] / "scenario.json", sc)
                continue
            rows = _run_grid(lambda b, t, sc=sc: plan(focus_city, sc, b, t, grouping=grid.get("flood_grouping", "road"),
                                                      time_budget_s=float(grid.get("time_budget_s", 10.0))),
                             budgets, thresholds)
            if population_focus:
                for row in rows:
                    row["population_focus"] = population_focus
            if exposure_city is not None and exposure_focus is not None:
                from resilience.hazards.population_focus import summarize_access_impact

                exposure_budget = float(grid["default_budget"])
                exposure_threshold_s = float(grid["default_threshold_min"]) * 60.0
                exposure_plan = plan(
                    exposure_city, sc, exposure_budget, exposure_threshold_s,
                    grouping=grid.get("flood_grouping", "road"),
                    time_budget_s=float(grid.get("time_budget_s", 10.0)))
                exposure_impact = summarize_access_impact(
                    exposure_plan["before"], exposure_plan["disrupted"], exposure_plan["after"])
                exposure_analysis = {
                    "kind": "MODEL_ESTIMATE",
                    "source_kinds": ["MODEL_ESTIMATE", "OBSERVED", "SCENARIO"],
                    "population_focus": exposure_focus,
                    "budget_units": exposure_budget,
                    "threshold_min": exposure_threshold_s / 60.0,
                    "before_accessible_pop_est": exposure_plan["before"]["accessible_pop_est"],
                    "disrupted_accessible_pop_est": exposure_plan["disrupted"]["accessible_pop_est"],
                    "after_accessible_pop_est": exposure_plan["after"]["accessible_pop_est"],
                    "scenario_access_loss_pop_est": (exposure_plan["before"]["accessible_pop_est"]
                                                       - exposure_plan["disrupted"]["accessible_pop_est"]),
                    "repair_access_gain_pop_est": exposure_plan["gain_accessible_pop_est"],
                    **exposure_impact,
                    "optimizer_status": exposure_plan["status"],
                    "selected_steps": exposure_plan["steps"],
                    "cost_basis_note": ("Bütçe birimleri ekip sayısı veya ölçülmüş onarım saati değildir; "
                                        "yol uzunluğundan türetilmiş planlama vekilidir."),
                }
                crew_cfg = ((cfg.get("flood") or {}).get("crew_recovery") or {})
                if sc.get("scenario_case") == "cautious" and crew_cfg.get("kind") == "SCENARIO":
                    from resilience.crew_recovery import optimize_crew_recovery

                    exposure_analysis["crew_recovery"] = optimize_crew_recovery(
                        exposure_city, sc,
                        crew_count=int(crew_cfg.get("crew_count", 3)),
                        crew_allocation=crew_cfg.get("crew_allocation"),
                        shift_hours=float(crew_cfg.get("shift_hours", 8.0)),
                        threshold_s=exposure_threshold_s,
                        hours_per_km=crew_cfg.get("hours_per_km"),
                        min_task_hours=float(crew_cfg.get("minimum_hours_per_segment", 0.5)),
                        max_candidates=int(crew_cfg.get("max_candidates", 32)),
                        time_budget_s=float(crew_cfg.get("time_budget_s", 30.0)),
                        seed=int(crew_cfg.get("seed", 42)))
                for row in rows:
                    row["flood_exposure_analysis"] = exposure_analysis
            _write(root / "flood" / sc["scenario_id"] / "plans.json", rows)
            _write(root / "flood" / sc["scenario_id"] / "scenario.json", sc)
            if sc is _default_scenario(scenarios, default_sev):
                headline["flood"] = _headline(rows, grid, thresholds)
        summary["modules"]["flood"] = {"scenarios": [s["scenario_id"] for s in scenarios],
                                       "seconds": round(perf_counter() - t0, 2)}
        log(f"[run] flood: {len(scenarios)} senaryo, {summary['modules']['flood']['seconds']} s")

    # ---------------- earthquake ------------------------------------------ #
    if mods["earthquake"]["status"] in {"READY", "DEGRADED"}:
        from resilience.hazards.earthquake import load_scenarios, plan_robust, prepare_states, simulate
        t0 = perf_counter()
        ecfg = cfg.get("earthquake") or {}
        eq_threshold = [grid["default_threshold_min"]]
        done = []
        for eq in load_scenarios(inp / "earthquake_scenarios.yaml"):
            sim = simulate(city, eq, realizations=int(ecfg.get("realizations", 30)), seed=int(ecfg.get("seed", 42)),
                           bridge_cost=costs.get("bridge", float(ecfg.get("bridge_cost_units", 5.0))),
                           road_cost=costs.get("road_segment", float(ecfg.get("road_cost_units", 1.0))))
            states = {t * 60: prepare_states(city, sim, t * 60) for t in eq_threshold}
            rows = _run_grid(lambda b, t, sim=sim: plan_robust(
                city, sim, b, t, states=states[t], time_budget_s=float(ecfg.get("time_budget_s", 60.0))),
                budgets, eq_threshold)
            _write(root / "earthquake" / eq["id"] / "plans.json", rows)
            _write(root / "earthquake" / eq["id"] / "simulation.json",
                   {k: v for k, v in sim.items() if k != "scenarios"})
            headline.setdefault("earthquake", _headline(rows, grid, eq_threshold))
            done.append(eq["id"])
        summary["modules"]["earthquake"] = {"scenarios": done, "thresholds_min": eq_threshold,
                                            "seconds": round(perf_counter() - t0, 2)}
        log(f"[run] earthquake: {len(done)} senaryo, {summary['modules']['earthquake']['seconds']} s")

    # ---------------- urban heat island score (feeds heat, drought, greening) #
    priority = None
    if (inp / "urban_heat_grid.geojson").exists():
        from resilience.sources.thermal import heat_priority, load_heat_grid
        priority = heat_priority(city, load_heat_grid(inp / "urban_heat_grid.geojson", city), cfg.get("uhi"))
        _write(root / "greening" / "heat_priority.json", priority)

    # ---------------- heat ------------------------------------------------- #
    if mods["heat"]["status"] in {"READY", "DEGRADED"}:
        from resilience.hazards.heat import build_heat_scenario
        t0 = perf_counter()
        hcfg = cfg.get("heat") or {}
        forecast, note = None, None
        if hcfg.get("forecast_file"):
            forecast = read_json(Path(cfg["_root"]) / hcfg["forecast_file"])
        elif city.manifest.kind == "SYNTHETIC":
            forecast, note = read_json(HEAT_FIXTURE), "SYNTHETIC hava fixture'ı"
        else:
            from resilience.sources.weather import WeatherDataError, fetch_forecast
            lon, lat = _center(city)
            try:
                forecast = fetch_forecast(lat, lon, days=7, timezone_name=cfg.get("timezone", "UTC"))
            except WeatherDataError as exc:
                note = f"Open-Meteo erişilemedi: {exc}"
        if forecast is None:
            summary["modules"]["heat"] = {"skipped": note}
            log(f"[run] heat: atlandı ({note})")
        else:
            h_thresholds = hcfg.get("thresholds_min", [10, 15])
            scenario = build_heat_scenario({"city_id": city.city_id, "kind": city.manifest.kind}, forecast,
                                           threshold_c=float(hcfg.get("threshold_c", 32)),
                                           alpha=float(hcfg.get("alpha", 0.5)),
                                           demand_ids=[c.cell_id for c in city.core_demand()],
                                           candidate_ids=[f.facility_id for f in city.facilities_of("cooling_candidate")],
                                           vulnerability={k: v["S"] for k, v in priority["cells"].items()}
                                           if priority else None)
            scenario["scenario_id"] = "heat"
            rows = _run_grid(lambda b, t: plan(city, scenario, b, t), budgets, h_thresholds)
            _write(root / "heat" / "heat" / "plans.json", rows)
            _write(root / "heat" / "heat" / "forecast.json", {**forecast, "note": note})
            headline["heat"] = _headline(rows, grid, h_thresholds)
            summary["modules"]["heat"] = {"thresholds_min": h_thresholds, "seconds": round(perf_counter() - t0, 2),
                                          "forecast_kind": forecast.get("kind"), "note": note}
            log(f"[run] heat: {summary['modules']['heat']['seconds']} s")

    # ---------------- drought / water ------------------------------------- #
    status = None
    if mods["drought"]["status"] in {"READY", "DEGRADED"} or not (inp / "rainfall_monthly.csv").exists():
        from resilience.hazards.drought import (attach_deadlines, build_drought_scenario, drought_status,
                                                load_water_points)
        from resilience.sources.rainfall import (RainfallDataError, fetch_openmeteo_monthly, load_rainfall_csv,
                                                 load_reservoir_levels, load_reservoirs)
        t0 = perf_counter()
        rain, rain_note = None, None
        if (inp / "rainfall_monthly.csv").exists():
            rain = load_rainfall_csv(inp / "rainfall_monthly.csv")
        elif city.manifest.kind == "SYNTHETIC":
            rain_note = "SYNTHETIC şehir: yağış serisi verilmedi, dış kaynak denenmedi."
        else:
            lon, lat = _center(city)
            end = date.today().replace(day=1).isoformat()
            try:
                rain = fetch_openmeteo_monthly(lat, lon, "1991-01-01", end)
            except RainfallDataError as exc:
                rain_note = f"Open-Meteo ERA5 erişilemedi: {exc}"
        levels = None
        if rain is not None and (inp / "reservoirs.csv").exists() and (inp / "reservoir_levels.csv").exists():
            levels = load_reservoir_levels(inp / "reservoir_levels.csv", load_reservoirs(inp / "reservoirs.csv"))
        status = drought_status(rain, levels, use_timesfm=use_timesfm,
                                horizon=int((cfg.get("drought") or {}).get("horizon_months", 12)))
        if rain_note:
            status["reason"] = rain_note
        _write(root / "drought" / "drought_water" / "status.json", status)
        candidates = [f for f in city.facilities if f.type == "water_point_candidate"]
        extra = []
        if (inp / "water_points.geojson").exists():
            extra = load_water_points(inp / "water_points.geojson", city, metric_crs=cfg.get("metric_crs", "EPSG:3857"))
            for f in extra:
                if f.type == "water_point_candidate" and f.cost_units is None and "water_point" in costs:
                    f.cost_units = costs["water_point"]
        if status["readiness"] != "MISSING" and (candidates or extra):
            from dataclasses import replace
            plan_city = replace(city, facilities=list(city.facilities) + extra) if extra else city
            ids = [f.facility_id for f in candidates + extra if f.type == "water_point_candidate"]
            scenario = build_drought_scenario(city.city_id, status, [c.cell_id for c in city.core_demand()], ids,
                                              vulnerability={k: v["V"] for k, v in priority["cells"].items()}
                                              if priority else None)
            d_thresholds = (cfg.get("drought") or {}).get("thresholds_min", [10, 15])
            rows = _run_grid(lambda b, t: attach_deadlines(plan(plan_city, scenario, b, t), status), budgets,
                             d_thresholds)
            _write(root / "drought" / "drought_water" / "plans.json", rows)
            headline["drought"] = _headline(rows, grid, d_thresholds)
        summary["modules"]["drought"] = {"readiness": status["readiness"], "reason": status.get("reason"),
                                         "seconds": round(perf_counter() - t0, 2)}
        log(f"[run] drought: {status['readiness']}, {summary['modules']['drought']['seconds']} s")

    # ---------------- greening / shading ---------------------------------- #
    if priority is not None:
        from dataclasses import replace as dc_replace

        from resilience.hazards.greening import (build_greening_scenario, candidates_from_hotspots,
                                                 drought_conflict, finalize, load_greening_candidates)
        t0 = perf_counter()
        gcfg = cfg.get("greening") or {}
        if (inp / "greening_candidates.geojson").exists():
            gfacs, gextra = load_greening_candidates(inp / "greening_candidates.geojson", city,
                                                     metric_crs=cfg.get("metric_crs", "EPSG:3857"),
                                                     default_cost=costs.get("greening"))
            gsource = "greening_candidates.geojson"
        else:
            gfacs, gextra = candidates_from_hotspots(city, priority, count=int(gcfg.get("hotspot_candidates", 10)),
                                                     cost_units=costs.get("shade_structure", 1.0))
            gsource = "hotspot_cells (DEGRADED)"
        conflict = drought_conflict(status)
        gcity = dc_replace(city, facilities=list(city.facilities) + gfacs)
        gscenario = build_greening_scenario(city.city_id, priority, [f.facility_id for f in gfacs])
        g_thresholds = gcfg.get("thresholds_min", [5, 10])
        rows = _run_grid(lambda b, t: finalize(plan(gcity, gscenario, b, t), gextra, gfacs, conflict),
                         budgets, g_thresholds)
        _write(root / "greening" / "greening" / "plans.json", rows)
        _write(root / "greening" / "greening" / "candidates.json",
               [{"facility_id": f.facility_id, "name": f.name, "lon": f.lon, "lat": f.lat, "cost_units": f.cost_units,
                 "snapped_walk": f.walk_node_id is not None, "source": f.source, **gextra.get(f.facility_id, {})}
                for f in gfacs])
        headline["greening"] = _headline(rows, grid, g_thresholds)
        summary["modules"]["greening"] = {"candidates": gsource, "drought_conflict": conflict,
                                          "seconds": round(perf_counter() - t0, 2)}
        log(f"[run] greening: {gsource}, kuraklık çatışması={conflict}")

    generated_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    action = build_action_plan(city.city_id, {k: v for k, v in headline.items() if v}, readiness=readiness,
                               generated_at=generated_at, drought_status=status)
    _write(root / "action_plan.json", action)
    summary["finished_at"] = datetime.now(timezone.utc).isoformat()
    _write(root / "run_summary.json", summary)
    return summary


def load_plans(path: Path) -> list[dict[str, Any]]:
    return json.loads(path.read_text(encoding="utf-8"))
