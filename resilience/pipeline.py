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


def _default_case(cfg: dict[str, Any], hazard: str) -> str | None:
    top = (cfg.get("default_cases") or {}).get(hazard)
    if top:
        return str(top)
    sec = cfg.get(hazard)
    if isinstance(sec, dict) and sec.get("default_case"):
        return str(sec["default_case"])
    return None


def _default_scenario(scenarios, severity):
    """Choose the configured reference severity for the city-level action plan."""
    return (next((sc for sc in scenarios if sc.get("scenario_case") == "central"), None)
            or next((sc for sc in scenarios if sc.get("severity") == severity), scenarios[0] if scenarios else None))


def _reconcile_readiness(readiness: dict[str, Any], *, flood_scenarios: list[str],
                         eq_scenarios: list[str], heat_ran: bool, heat_note: str | None,
                         drought_status: dict[str, Any] | None, drought_has_plans: bool,
                         drought_has_reservoirs: bool, drought_has_water_candidates: bool,
                         greening_ran: bool, greening_candidates_source: str | None) -> dict[str, Any]:
    """Single source of truth for readiness after run_scenarios completes."""
    import copy
    out = copy.deepcopy(readiness)
    mods = out["modules"]
    if mods["flood"]["status"] in {"READY", "DEGRADED"} and not flood_scenarios:
        mods["flood"] = {"status": "MISSING", "reason": "Çalıştırılabilir sel senaryosu üretilmedi.",
                         "needs": ["sel senaryosu"]}
    elif flood_scenarios:
        mods["flood"]["scenarios"] = flood_scenarios
    if mods["earthquake"]["status"] in {"READY", "DEGRADED"} and not eq_scenarios:
        mods["earthquake"] = {"status": "MISSING", "reason": "Çalıştırılabilir deprem senaryosu üretilmedi.",
                              "needs": ["earthquake_scenarios.yaml"]}
    elif eq_scenarios:
        mods["earthquake"]["scenarios"] = eq_scenarios
    if not heat_ran and mods["heat"]["status"] in {"READY", "DEGRADED"}:
        mods["heat"] = {"status": "MISSING", "reason": heat_note or "Hava tahmini alınamadı; ısı planı çalıştırılmadı.",
                        "needs": ["Open-Meteo erişimi veya heat.forecast_file"]}
    if drought_status is not None:
        dr_status = drought_status.get("readiness", "MISSING")
        dr_reason = drought_status.get("reason")
        needs: list[str] = []
        if dr_status == "MISSING":
            needs = ["data/inputs/<city>/rainfall_monthly.csv veya Open-Meteo erişimi"]
        elif not drought_has_reservoirs:
            dr_status = "DEGRADED"
            needs = ["reservoirs.csv", "reservoir_levels.csv"]
            if not drought_has_water_candidates:
                needs.append("water_points.geojson")
        elif not drought_has_water_candidates:
            dr_status = "DEGRADED"
            dr_reason = "Su dağıtım noktası adayı yok; plan hesaplanmaz."
            needs = ["water_points.geojson"]
        mods["drought"] = {
            "status": dr_status,
            "reason": dr_reason,
            "needs": needs,
            "data_kinds": drought_status.get("source_kinds", []),
            "water_candidates": drought_has_water_candidates,
            "has_plans": drought_has_plans,
            "alarm_status": (drought_status.get("alarm_status") or {}).get("status"),
        }
    if greening_ran:
        is_deg = bool(greening_candidates_source and "DEGRADED" in greening_candidates_source)
        mods["greening"]["status"] = "DEGRADED" if is_deg else "READY"
    return out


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
    preflight = city_readiness(config_path, city)
    root = Path(out_root or Path(cfg["_root"]) / "reports" / "scenarios") / city.city_id
    grid = plan_grid(cfg)
    budgets, thresholds = grid["budgets"], grid["thresholds_min"]
    summary: dict[str, Any] = {"city_id": city.city_id, "started_at": datetime.now(timezone.utc).isoformat(),
                               "grid": grid, "modules": {}, "use_timesfm": use_timesfm,
                               "preflight_readiness": preflight["modules"]}
    headline: dict[str, dict[str, Any]] = {}
    mods = preflight["modules"]
    inp = inputs_dir(cfg)
    costs = load_intervention_costs(inp / "intervention_costs.csv")
    summary["intervention_costs"] = costs
    flood_done: list[str] = []
    eq_done: list[str] = []
    heat_ran, heat_note = False, None
    drought_has_plans, drought_has_reservoirs, drought_has_water_candidates = False, False, False
    greening_ran, greening_source = False, None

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
        default_fl = _default_case(cfg, "flood")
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
                f"{population_focus['total_population_est']:.0f} tahmini kişi")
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
            hl = _headline(rows, grid, thresholds)
            if (default_fl and sc["scenario_id"] == default_fl) or (not default_fl and sc is _default_scenario(scenarios, default_sev)):
                headline["flood"] = hl
            else:
                headline.setdefault("flood", hl)
            flood_done.append(sc["scenario_id"])
        summary["modules"]["flood"] = {"scenarios": flood_done,
                                       "default_case": headline["flood"]["scenario_id"] if "flood" in headline else None,
                                       "seconds": round(perf_counter() - t0, 2)}
        log(f"[run] flood: {len(scenarios)} senaryo, {summary['modules']['flood']['seconds']} s")

    # ---------------- earthquake ------------------------------------------ #
    if mods["earthquake"]["status"] in {"READY", "DEGRADED"}:
        from resilience.hazards.earthquake import (
            load_building_exposure, load_scenarios, plan_robust, prepare_states, simulate,
        )
        t0 = perf_counter()
        ecfg = cfg.get("earthquake") or {}
        eq_threshold = [grid["default_threshold_min"]]
        default_eq = _default_case(cfg, "earthquake")
        bexp_path = inp / "building_exposure.geojson"
        bexp_layer = load_building_exposure(bexp_path) if bexp_path.exists() else None
        for eq in load_scenarios(inp / "earthquake_scenarios.yaml"):
            use_bexp = eq.get("use_building_exposure", bexp_layer is not None)
            sim = simulate(city, eq, realizations=int(ecfg.get("realizations", 30)), seed=int(ecfg.get("seed", 42)),
                           bridge_cost=costs.get("bridge", float(ecfg.get("bridge_cost_units", 5.0))),
                           road_cost=costs.get("road_segment", float(ecfg.get("road_cost_units", 1.0))),
                           debris=bool(eq.get("debris", False)),
                           building_exposure=bexp_layer if use_bexp else None)
            states = {t * 60: prepare_states(city, sim, t * 60) for t in eq_threshold}
            rows = _run_grid(lambda b, t, sim=sim: plan_robust(
                city, sim, b, t, states=states[t], time_budget_s=float(ecfg.get("time_budget_s", 60.0))),
                budgets, eq_threshold)
            _write(root / "earthquake" / eq["id"] / "plans.json", rows)
            _write(root / "earthquake" / eq["id"] / "simulation.json",
                   {k: v for k, v in sim.items() if k != "scenarios"})
            hl = _headline(rows, grid, eq_threshold)
            if default_eq and eq["id"] == default_eq:
                headline["earthquake"] = hl
            else:
                headline.setdefault("earthquake", hl)
            eq_done.append(eq["id"])
        summary["modules"]["earthquake"] = {
            "scenarios": eq_done, "thresholds_min": eq_threshold,
            "default_case": headline["earthquake"]["scenario_id"] if "earthquake" in headline else None,
            "seconds": round(perf_counter() - t0, 2),
        }
        log(f"[run] earthquake: {len(eq_done)} senaryo, {summary['modules']['earthquake']['seconds']} s")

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
        heat_note = note
        if forecast is None:
            summary["modules"]["heat"] = {"skipped": note}
            log(f"[run] heat: atlandı ({note})")
        else:
            heat_ran = True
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
        drought_has_reservoirs = levels is not None
        status = drought_status(rain, levels, use_timesfm=use_timesfm,
                                horizon=int((cfg.get("drought") or {}).get("horizon_months", 12)))
        if rain_note:
            status["reason"] = rain_note
        _write(root / "drought" / "drought_water" / "status.json", status)
        if (inp / "drought_variants.json").exists() and rain is not None:
            vspec = read_json(inp / "drought_variants.json")
            variants_out = []
            for v in vspec.get("variants") or []:
                v_levels = None
                if v.get("levels_file") and (inp / v["levels_file"]).exists() and (inp / "reservoirs.csv").exists():
                    v_levels = load_reservoir_levels(inp / v["levels_file"], load_reservoirs(inp / "reservoirs.csv"))
                vst = drought_status(rain, v_levels, use_timesfm=use_timesfm,
                                     horizon=int((cfg.get("drought") or {}).get("horizon_months", 12)))
                variants_out.append({
                    "variant_id": v["variant_id"], "variant": v.get("variant"),
                    "label": v.get("label", v["variant_id"]),
                    "readiness": vst.get("readiness"), "reason": vst.get("reason"),
                    "current_fill_pct": vst.get("current_fill_pct"), "current_month": vst.get("current_month"),
                    "current_level": vst.get("current_level"),
                    "alarm_status": vst.get("alarm_status"),
                    "time_to_levels": vst.get("time_to_levels"),
                    "reservoir": vst.get("reservoir"), "fill_forecast": vst.get("fill_forecast"),
                    "basis_card": v.get("basis_card"),
                })
            _write(root / "drought" / "drought_water" / "variants.json", {"variants": variants_out})
        existing_ids = {f.facility_id for f in city.facilities}
        extra = []
        if (inp / "water_points.geojson").exists():
            loaded = load_water_points(inp / "water_points.geojson", city, metric_crs=cfg.get("metric_crs", "EPSG:3857"))
            extra = [f for f in loaded if f.facility_id not in existing_ids]
        from dataclasses import replace
        all_facs = list(city.facilities) + extra
        if "water_point" in costs:
            all_facs = [replace(f, cost_units=costs["water_point"])
                        if f.type == "water_point_candidate" and f.cost_units is None else f
                        for f in all_facs]
        candidates = [f for f in all_facs if f.type == "water_point_candidate"]
        drought_has_water_candidates = bool(candidates)
        if status["readiness"] != "MISSING" and candidates:
            plan_city = replace(city, facilities=all_facs)
            ids = [f.facility_id for f in candidates]
            scenario = build_drought_scenario(city.city_id, status, [c.cell_id for c in city.core_demand()], ids,
                                              vulnerability={k: v["V"] for k, v in priority["cells"].items()}
                                              if priority else None)
            d_thresholds = (cfg.get("drought") or {}).get("thresholds_min", [10, 15])
            rows = _run_grid(lambda b, t: attach_deadlines(plan(plan_city, scenario, b, t), status), budgets,
                             d_thresholds)
            _write(root / "drought" / "drought_water" / "plans.json", rows)
            headline["drought"] = _headline(rows, grid, d_thresholds)
            drought_has_plans = True
        summary["modules"]["drought"] = {"readiness": status["readiness"], "reason": status.get("reason"),
                                         "alarm_status": (status.get("alarm_status") or {}).get("status"),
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
        greening_ran, greening_source = True, gsource
        summary["modules"]["greening"] = {"candidates": gsource, "drought_conflict": conflict,
                                          "seconds": round(perf_counter() - t0, 2)}
        log(f"[run] greening: {gsource}, kuraklık çatışması={conflict}")

    # Reconcile readiness once from actual verified run outcomes (single source of truth).
    readiness = _reconcile_readiness(
        preflight,
        flood_scenarios=flood_done,
        eq_scenarios=eq_done,
        heat_ran=heat_ran,
        heat_note=heat_note,
        drought_status=status,
        drought_has_plans=drought_has_plans,
        drought_has_reservoirs=drought_has_reservoirs,
        drought_has_water_candidates=drought_has_water_candidates,
        greening_ran=greening_ran,
        greening_candidates_source=greening_source,
    )
    _write(root / "readiness.json", readiness)

    generated_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    action = build_action_plan(city.city_id, {k: v for k, v in headline.items() if v}, readiness=readiness,
                               generated_at=generated_at, drought_status=status)
    _write(root / "action_plan.json", action)
    if city.city_id == "atlasova":
        from resilience.atlasova import build_atlasova_whatif
        whatif = build_atlasova_whatif(
            city,
            rainfall=rain if "rain" in locals() else None,
            levels=levels if "levels" in locals() else None,
            threshold_s=float(grid["default_threshold_min"]) * 60.0,
            budget_units=float(grid["default_budget"]),
        )
        _write(root / "whatif.json", whatif)
        summary["has_whatif"] = True
    summary["readiness"] = {k: v["status"] for k, v in readiness["modules"].items()}
    summary["default_cases"] = {k: v["scenario_id"] for k, v in headline.items() if v}
    summary["finished_at"] = datetime.now(timezone.utc).isoformat()
    _write(root / "run_summary.json", summary)
    return summary


def load_plans(path: Path) -> list[dict[str, Any]]:
    return json.loads(path.read_text(encoding="utf-8"))
