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
        default_sev = (cfg.get("flood") or {}).get("default_severity")
        if default_sev and not (cfg.get("flood") or {}).get("all_severities"):
            chosen = [s for s in scenarios if s.get("severity") == default_sev]
            scenarios = chosen or scenarios
        if not scenarios and (inp / "hazard_flood.geojson").exists():
            from resilience.hazards.flood import build_flood_scenario
            scenarios = [build_flood_scenario(city, inp / "hazard_flood.geojson", "medium",
                                              metric_crs=cfg.get("metric_crs"), scenario_id="local_hazard_flood")]
        for sc in scenarios:
            rows = _run_grid(lambda b, t, sc=sc: plan(city, sc, b, t, grouping=grid.get("flood_grouping", "road"),
                                                      time_budget_s=float(grid.get("time_budget_s", 10.0))),
                             budgets, thresholds)
            _write(root / "flood" / sc["scenario_id"] / "plans.json", rows)
            _write(root / "flood" / sc["scenario_id"] / "scenario.json", sc)
            headline.setdefault("flood", _headline(rows, grid, thresholds))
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
    if ((inp / "urban_heat_grid.geojson").exists() and mods["greening"]["status"] != "MISSING"
            and mods["greening"].get("scope") != "inspection_only"):
        from resilience.sources.thermal import heat_priority, load_heat_grid
        priority = heat_priority(city, load_heat_grid(inp / "urban_heat_grid.geojson", city), cfg.get("uhi"))
        _write(root / "greening" / "heat_priority.json", priority)

    # ---------------- heat ------------------------------------------------- #
    proxy_access = bool((cfg.get("heat") or {}).get("osm_proxy_access"))
    if proxy_access and mods["heat"]["status"] in {"READY", "DEGRADED"}:
        from resilience.hazards.osm_proxy_access import run_proxy_access, run_weighted_proxy_comparison

        t0 = perf_counter()
        h_thresholds = cfg["heat"]["thresholds_min"]
        hw_cfg = (cfg.get("heat") or {}).get("heat_weighted") or {}
        uhi_path = inp / "urban_heat_grid.geojson"
        use_heat_weights = (
            bool(hw_cfg.get("enabled"))
            and uhi_path.is_file()
            and mods["greening"]["status"] == "READY"
            and mods["greening"].get("scope") == "inspection_only"
        )
        if use_heat_weights:
            grid_doc = read_json(uhi_path)
            u4 = run_weighted_proxy_comparison(
                city,
                budgets,
                h_thresholds,
                grid_doc,
                heat_weighted_cfg=hw_cfg,
                time_budget_s=float(grid.get("time_budget_s", 30)),
            )
            scenario = u4["scenario_b"]
            rows = [slim_plan(result) for result in u4["plan_b_rows"]]
            maps = u4["maps_b"]
            u4_payload = {
                "schema_version": u4["schema_version"],
                "city_id": u4["city_id"],
                "kind": u4["kind"],
                "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
                "status": u4["status"],
                "status_reason": u4["status_reason"],
                "weighting_mode": u4["weighting_mode"],
                "weighting_label": u4["weighting_label"],
                "weighted_metric_label": u4["weighted_metric_label"],
                "ui_summary": u4["ui_summary"],
                "weight_metadata": u4["weight_metadata"],
                "plan_comparisons": u4["plan_comparisons"],
                "sensitivity": u4["sensitivity"],
            }
            _write(root / "heat" / "heat" / "plans.json", rows)
            _write(root / "heat" / "heat" / "proxy_access.json",
                   {"scenario": scenario, "maps": maps, "u4_weighted_comparison": u4_payload})
            _write(Path(cfg["paths"]["reports_dir"]) / "u4_heat_weighted_results.json", u4_payload)
            headline["heat"] = _headline(rows, grid, h_thresholds)
            summary["modules"]["heat"] = {
                "thresholds_min": h_thresholds,
                "seconds": round(perf_counter() - t0, 2),
                "access_basis": "osm_proxy",
                "weighting": "heat_weighted",
                "note": scenario["assumptions"],
            }
            log(f"[run] heat OSM proxy (U-4 ısı ağırlıklı): {summary['modules']['heat']['seconds']} s")
        else:
            scenario, results, maps = run_proxy_access(city, budgets, h_thresholds,
                                                       time_budget_s=float(grid.get("time_budget_s", 30)))
            rows = [slim_plan(result) for result in results]
            _write(root / "heat" / "heat" / "plans.json", rows)
            _write(root / "heat" / "heat" / "proxy_access.json",
                   {"scenario": scenario, "maps": maps})
            headline["heat"] = _headline(rows, grid, h_thresholds)
            summary["modules"]["heat"] = {"thresholds_min": h_thresholds, "seconds": round(perf_counter() - t0, 2),
                                          "access_basis": "osm_proxy", "note": scenario["assumptions"]}
            report = {"schema_version": "2", "city_id": city.city_id, "kind": "SCENARIO",
                      "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
                      "provenance": {"source_refs": scenario["source_refs"], "plan_method": "greedy",
                                     "candidate_policy": "same shortlist and unit cost for all methods", "seed": 42},
                      "source_kinds": sorted({k for r in rows for k in r["source_kinds"]}),
                      "status": "DEGRADED", "scenario": scenario["assumptions"],
                      "plans": [{"budget_units": r["budget_units"], "threshold_s": r["threshold_s"],
                                 "status": r["status"], "chosen_ids": r["chosen_ids"], "spent_units": r["spent_units"],
                                 "total_pop": r["before"]["total_pop"], "mapped_pop": r["before"]["mapped_pop"],
                                 "unmapped_pop": r["before"]["unmapped_pop"],
                                 "baseline_accessible_pop_est": r["before"]["accessible_pop_est"],
                                 "after_accessible_pop_est": r["after"]["accessible_pop_est"],
                                 "gain_pop_est": r["after"]["accessible_pop_est"] - r["before"]["accessible_pop_est"],
                                 "comparisons": r["comparisons"]} for r in rows]}
            _write(Path(cfg["paths"]["reports_dir"]) / "b3_access_results.json", report)
            log(f"[run] heat OSM proxy: {summary['modules']['heat']['seconds']} s")
    elif not proxy_access and mods["heat"]["status"] in {"READY", "DEGRADED"}:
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
    if mods["drought"]["status"] in {"READY", "DEGRADED"} or (not proxy_access and not (inp / "rainfall_monthly.csv").exists()):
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
