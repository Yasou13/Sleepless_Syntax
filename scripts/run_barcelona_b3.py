"""Run B3 cooling access on official and proxy packages; keep legacy artifacts intact."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import replace
import hashlib
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from resilience.access import calculate_access
from resilience.hazards.heat_weighting import compute_heat_cell_weights, map_demand_to_heat_weights
from resilience.hazards.official_cooling_access import cell_status, compare_objectives, cooling_scenario, summarize_plan
from resilience.optimize import plan
from resilience.schema import read_json, write_json
from resilience.sources.city import load_city, load_config
from resilience.sources.manifest import sha256_file

THRESHOLDS = (5, 10, 15)
BUDGETS = (0, 1, 3, 5, 10)
SEED = 42
HIGH_PRIORITY = 1.5
PARAMETERS = {
    "heat_weighted": {"a_lst": .5, "b_ndvi": .5, "w_min": 1., "w_max": 2.},
    "lst_only": {"a_lst": .5, "b_ndvi": 0., "w_min": 1., "w_max": 2.},
    "ndvi_only": {"a_lst": 0., "b_ndvi": .5, "w_min": 1., "w_max": 2.},
    "lst_emphasis": {"a_lst": .75, "b_ndvi": .25, "w_min": 1., "w_max": 2.},
    "ndvi_emphasis": {"a_lst": .25, "b_ndvi": .75, "w_min": 1., "w_max": 2.},
}


def validate_inputs(base: Path, official: Path, grid_path: Path, reports: Path) -> dict:
    audit = read_json(reports / "b2_qc.json")
    for name, digest in audit["shared_sha256"].items():
        if sha256_file(base / name) != digest or (name != "facilities.geojson" and sha256_file(official / name) != digest):
            raise ValueError(f"B2/proxy input hash mismatch: {name}")
    if sha256_file(official / "facilities.geojson") != audit["active_facilities_sha256"]:
        raise ValueError("B2 facility hash mismatch")
    if sha256_file(reports / "b2_facilities.geojson") != audit["comparison_layer_sha256"]:
        raise ValueError("B2 comparison layer hash mismatch")
    manifest = read_json(official / "manifest.json")
    if manifest != read_json(reports / "b2_data_manifest.json"):
        raise ValueError("B2 manifest mismatch")
    source = next(d for d in manifest["datasets"] if d["id"] == "landsat_c2_l2_urban_heat_grid")
    raw = grid_path.read_bytes()
    actual = hashlib.sha256(raw).hexdigest()
    canonical = hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()
    if source["sha256"] not in (actual, canonical):
        raise ValueError("Landsat grid hash mismatch")
    return {"base_shared_sha256": audit["shared_sha256"], "official_facilities_sha256": audit["active_facilities_sha256"],
            "official_manifest_sha256": sha256_file(official / "manifest.json"),
            "comparison_layer_sha256": audit["comparison_layer_sha256"], "heat_grid_sha256": actual,
            "heat_grid_lf_sha256": canonical, "heat_grid_manifest_sha256": source["sha256"],
            "heat_grid_hash_note": "Windows CRLF checkout; canonical LF content checked against source manifest" if actual != canonical else "Raw bytes match",
            "legacy_proxy_sha256": sha256_file(reports / "b3_access_results.json"),
            "legacy_u4_sha256": sha256_file(reports / "u4_heat_weighted_results.json")}


def feature_collection(features: list, role: str, city_id: str) -> dict:
    return {"type": "FeatureCollection", "metadata": {"schema_version": "2", "city_id": city_id,
            "crs": "EPSG:4326", "kind": "SCENARIO", "source_kinds": ["MODEL_ESTIMATE", "OBSERVED", "SCENARIO"],
            "layer_role": role, "capacity_model": "uncapacitated", "high_priority_weight_threshold": HIGH_PRIORITY},
            "features": features}


def weights_for(city, grid_doc) -> tuple[dict, dict, dict]:
    details = {name: map_demand_to_heat_weights(city, grid_doc, **params) for name, params in PARAMETERS.items()}
    weights = {name: {row["cell_id"]: row["weight"] for row in detail["demand_weights"]} for name, detail in details.items()}
    weights["uniform"] = {c.cell_id: 1.0 for c in city.core_demand()}
    return weights, details, details["heat_weighted"]["cell_details"]


def run_plan(city, basis, weighting, weights, candidate_ids, budget, threshold, reference) -> tuple[dict, dict]:
    scenario = cooling_scenario(city, basis, weighting, weights)
    result = plan(city, scenario, budget, threshold * 60, max_candidates=len(candidate_ids), seed=SEED, time_budget_s=30)
    if set(result["candidate_ids"]) != candidate_ids or result["excluded_candidates"]:
        raise ValueError("Common full candidate pool was not retained")
    if any(row["status"] != "complete" for row in result["comparisons"] if row["method"] != "exhaustive"):
        raise ValueError("Incomplete method comparison")
    if next(row for row in result["comparisons"] if row["method"] == "random")["completed_runs"] != 10:
        raise ValueError("Expected 10 completed random runs")
    summary = summarize_plan(result, reference)
    summary["basis"] = basis
    return summary, result


def availability_checks(city, official_props: dict) -> list[dict]:
    checks = []
    for mode, predicate in (("published_hours_only", lambda p: p["schedule_status"] == "published"),
                            ("indoor_only", lambda p: p["space_type"] == "indoor")):
        facs = [f for f in city.facilities if f.type == "cooling_existing" and predicate(official_props[f.facility_id])]
        view = replace(city, facilities=facs)
        for threshold in THRESHOLDS:
            metrics = calculate_access(view, view.walk, "cooling", threshold * 60)
            checks.append({"availability_case": mode, "existing_facilities": len(facs), "threshold_min": threshold,
                           **{k: metrics[k] for k in ("accessible_pop_est", "inaccessible_mapped_pop_est", "unmapped_pop", "coverage_all_core")}})
    return checks


def priority_layer(grid, details, official_baselines, city_id) -> dict:
    grid_weights, _ = compute_heat_cell_weights(grid, **PARAMETERS["heat_weighted"])
    members = defaultdict(list)
    for cid, detail in details.items():
        members[detail["uhi_cell_id"]].append(cid)
    features = []
    for source in grid["features"]:
        p = source["properties"]
        gid = str(p["cell_id"])
        w = grid_weights[gid]
        ids = members[gid]
        gaps = {}
        for threshold, cells in official_baselines.items():
            missing = [cid for cid in ids if not cells[cid]["accessible"] and not cells[cid]["unmapped"]]
            gaps[str(threshold)] = {"inaccessible_pop_est": math.fsum(details[cid]["pop_est"] for cid in missing),
                "inaccessible_heat_units": math.fsum(details[cid]["weighted_pop_est"] for cid in missing),
                "unmapped_pop_est": math.fsum(details[cid]["pop_est"] for cid in ids if cells[cid]["unmapped"])}
        features.append({"type": "Feature", "geometry": source["geometry"], "properties": {"cell_id": gid,
            "lst_c": w["lst_c"], "ndvi": w["ndvi"], "valid_fraction": p.get("valid_fraction"),
            "heat_weight": w["weight"], "heat_flag": w["flag"], "high_priority": None if w["flagged"] else w["weight"] >= HIGH_PRIORITY,
            "matched_demand_cell_count": len(ids), "matched_core_pop_est": math.fsum(details[cid]["pop_est"] for cid in ids),
            "official_baseline_gaps": gaps}})
    for threshold in THRESHOLDS:
        key = str(threshold)
        ranked = sorted((f["properties"] for f in features if f["properties"]["high_priority"] and
                         f["properties"]["official_baseline_gaps"][key]["inaccessible_heat_units"] > 0),
                        key=lambda p: (-p["official_baseline_gaps"][key]["inaccessible_heat_units"], p["cell_id"]))
        for rank, p in enumerate(ranked, 1):
            p["official_baseline_gaps"][key]["high_priority_gap_rank"] = rank
    return feature_collection(features, "heat_priority_unserved", city_id)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--city", default="configs/barcelona_ciutat_vella.yaml")
    parser.add_argument("--official", type=Path, default=Path("data/processed/barcelona_ciutat_vella_b2"))
    args = parser.parse_args()
    cfg = load_config(args.city)
    reports = Path(cfg["paths"]["reports_dir"])
    base = Path(cfg["paths"]["processed_dir"])
    grid_path = Path(cfg["paths"]["inputs_dir"]) / "urban_heat_grid.geojson"
    hashes = validate_inputs(base, args.official, grid_path, reports)
    cities = {"official_registry": load_city(args.official), "osm_proxy": load_city(base)}
    official = cities["official_registry"]
    candidates = {f.facility_id: f for f in official.facilities_of("cooling_candidate")}
    if candidates != {f.facility_id: f for f in cities["osm_proxy"].facilities_of("cooling_candidate")}:
        raise ValueError("Candidate location/cost mismatch")
    shared_ids = set(candidates)
    grid = read_json(grid_path)
    weights, weight_details, cell_details = weights_for(official, grid)
    ref = weights["heat_weighted"]
    rows, sensitivity, maps, baselines = [], [], {}, {}
    candidate_marginals = defaultdict(dict)
    for basis, city in cities.items():
        maps[basis], baselines[basis] = defaultdict(dict), {}
        for threshold in THRESHOLDS:
            for budget in BUDGETS:
                for mode in ("uniform", "heat_weighted"):
                    summary, result = run_plan(city, basis, mode, weights[mode], shared_ids, budget, threshold, ref)
                    rows.append(summary)
                    before, after = result["before"]["cell_access"], result["after"]["cell_access"]
                    if budget == 0 and mode == "uniform":
                        baselines[basis][threshold] = before
                    if budget == 0:
                        for fid, coverage in result["candidate_coverage"].items():
                            key = f"{basis}|{threshold}"
                            candidate_marginals[fid].setdefault(key, {})[
                                "initial_gain_pop_est" if mode == "uniform" else "initial_gain_heat_units"] = coverage["initial_marginal_weighted_pop_est"]
                    key = f"{threshold}|{budget}|{mode}"
                    for cid, cell in after.items():
                        maps[basis][cid][key] = cell_status(cell, before[cid])
                    print(f"{basis} {threshold}min {budget} {mode}: {summary['gain_pop_est']:.2f}", flush=True)
    for mode in PARAMETERS:
        if mode == "heat_weighted":
            continue
        for threshold in THRESHOLDS:
            for budget in BUDGETS[1:]:
                summary, _ = run_plan(official, "official_registry", mode, weights[mode], shared_ids, budget, threshold, ref)
                sensitivity.append(summary)
                print(f"sensitivity {mode} {threshold}min {budget}: {summary['gain_pop_est']:.2f}", flush=True)

    source_layer = read_json(reports / "b2_facilities.geojson")
    official_props = {f["properties"]["facility_id"]: f["properties"] for f in source_layer["features"] if f["properties"]["facility_role"] == "official"}
    indexed = {(r["basis"], int(r["threshold_s"] / 60), int(r["budget_units"]), r["weighting"]): r for r in rows}
    legacy = read_json(reports / "b3_access_results.json")["plans"]
    archived_weighted = read_json(reports / "u4_heat_weighted_results.json")["plan_comparisons"]
    legacy_comparison = []
    for old in legacy:
        threshold, budget = int(old["threshold_s"] / 60), int(old["budget_units"])
        rerun = indexed["osm_proxy", threshold, budget, "uniform"]
        new = indexed["official_registry", threshold, budget, "uniform"]
        if not math.isclose(old["baseline_accessible_pop_est"], rerun["before"]["accessible_pop_est"], abs_tol=1e-6):
            raise ValueError("Archived proxy baseline differs from rerun")
        old_weighted = next(r for r in archived_weighted if r["threshold_min"] == threshold and r["budget_units"] == budget)
        legacy_comparison.append({"threshold_min": threshold, "budget_units": budget,
            "archived_proxy_uniform": {k: old[k] for k in ("baseline_accessible_pop_est", "after_accessible_pop_est", "gain_pop_est", "chosen_ids")},
            "archived_proxy_weighted": old_weighted["plan_b_heat_weighted"],
            "archived_proxy_weighted_candidate_count": old_weighted["shared_candidate_count"],
            "rerun_proxy_uniform_after_pop_est": rerun["after"]["accessible_pop_est"],
            "official_uniform_after_pop_est": new["after"]["accessible_pop_est"]})
    basis_comparison = []
    for threshold in THRESHOLDS:
        for budget in BUDGETS:
            for mode in ("uniform", "heat_weighted"):
                proxy, reg = (indexed[b, threshold, budget, mode] for b in ("osm_proxy", "official_registry"))
                basis_comparison.append({"threshold_min": threshold, "budget_units": budget, "weighting": mode,
                    "official_before_pop_est": reg["before"]["accessible_pop_est"], "proxy_before_pop_est": proxy["before"]["accessible_pop_est"],
                    "official_after_pop_est": reg["after"]["accessible_pop_est"], "proxy_after_pop_est": proxy["after"]["accessible_pop_est"],
                    "official_gain_pop_est": reg["gain_pop_est"], "proxy_gain_pop_est": proxy["gain_pop_est"],
                    "official_heat_gain_units": reg["reference_heat_gain_units"], "proxy_heat_gain_units": proxy["reference_heat_gain_units"]})
    sensitivity_summary = []
    for r in sensitivity:
        reference_plan = indexed["official_registry", int(r["threshold_s"] / 60), int(r["budget_units"]), "heat_weighted"]
        sensitivity_summary.append({"weighting": r["weighting"], "threshold_s": r["threshold_s"], "budget_units": r["budget_units"],
            "chosen_ids": r["chosen_ids"], "common_chosen_ids": sorted(set(r["chosen_ids"]) & set(reference_plan["chosen_ids"])),
            "gain_pop_est": r["gain_pop_est"], "reference_heat_gain_units": r["reference_heat_gain_units"],
            "delta_pop_vs_combined": r["gain_pop_est"] - reference_plan["gain_pop_est"],
            "delta_heat_units_vs_combined": r["reference_heat_gain_units"] - reference_plan["reference_heat_gain_units"]})

    scope = {"schema_version": "2", "city_id": official.city_id, "kind": "SCENARIO", "status": "DEGRADED",
        "source_kinds": ["MODEL_ESTIMATE", "OBSERVED", "SCENARIO"], "capacity_model": "uncapacitated",
        "inputs": hashes, "thresholds_min": list(THRESHOLDS), "budgets": list(BUDGETS), "seed": SEED,
        "candidate_pool": {"ids": sorted(shared_ids), "cost_units": {k: f.cost_units for k, f in sorted(candidates.items())},
                           "policy": "all 97 existing OSM square candidates; no shortlist"},
        "assumptions": ["All 155 registered official facilities treated as usable hypothetically; unknown hours and closures not resolved.",
                        "OSM proxy assumes parks/gardens available; no measured cooling effectiveness.",
                        "2025 WorldPop and Landsat with 2026 OSM and municipal registry; retrospective scenario not observed event access.",
                        "One scenario cost unit per square point; no verified monetary or engineering costs, capacities or physical intervention effects."],
        "metric_units": {"population": "people (model estimate)", "reference_heat": "priority-weighted units (dimensionless)", "cost": "scenario units"}}
    write_json(scope | {"weight_metadata": weight_details["heat_weighted"]["metadata"], "plans": rows,
                       "basis_comparison": basis_comparison, "objective_comparison": compare_objectives(rows),
                       "archived_proxy_comparison": legacy_comparison,
                       "availability_baselines": availability_checks(official, official_props)}, reports / "b3_registry_results.json")
    write_json(scope | {"reference_parameters": PARAMETERS["heat_weighted"], "parameter_metadata": {k: v["metadata"] for k, v in weight_details.items()},
                       "plans": sensitivity, "comparison_to_reference": sensitivity_summary}, reports / "b3_registry_sensitivity.json")
    for basis, statuses in maps.items():
        features = []
        for c in official.core_demand():
            d = cell_details[c.cell_id]
            features.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [c.lon, c.lat]},
                "properties": {"cell_id": c.cell_id, "pop_est": c.pop_est, "heat_weight": d["weight"], "heat_units": d["weighted_pop_est"],
                    "heat_grid_id": d["uhi_cell_id"], "heat_flag": d["flag"], "high_priority": None if d["flagged"] else d["weight"] >= HIGH_PRIORITY,
                    "baseline_travel_time_s": baselines[basis][5][c.cell_id]["travel_time_s"], "access_by_plan": statuses[c.cell_id]}})
        name = "b3_official_access.geojson" if basis == "official_registry" else "b3_proxy_comparison_access.geojson"
        write_json(feature_collection(features, basis, official.city_id), reports / name)
    write_json(priority_layer(grid, cell_details, baselines["official_registry"], official.city_id), reports / "b3_priority.geojson")
    candidate_features = [f for f in source_layer["features"] if f["properties"]["facility_role"] == "candidate"]
    names = Counter(f["properties"]["name"] for f in candidate_features)
    for f in candidate_features:
        p = f["properties"]
        fid = p["facility_id"]
        p.update(initial_marginal_gains=candidate_marginals[fid], feasibility="unverified",
                 source_kinds=["MODEL_ESTIMATE", "OBSERVED", "SCENARIO"],
                 intervention_options=["temporary cooling point", "shade installation (site review required)"],
                 duplicated_name_review=names[p["name"]] > 1, cost_basis="1 abstract scenario unit; no financial estimate",
                 selected_in_official=[f"{r['threshold_s']/60:g}|{r['budget_units']:g}|{r['weighting']}" for r in rows if r["basis"] == "official_registry" and fid in r["chosen_ids"]])
    write_json(feature_collection(candidate_features, "intervention_candidates", official.city_id), reports / "b3_interventions.geojson")
    write_json(scope | {"plans": [{k: r[k] for k in ("scenario_id", "basis", "weighting", "threshold_s", "budget_units", "spent_units", "chosen_ids", "gain_pop_est", "reference_heat_gain_units", "steps")}
                                  for r in rows if r["basis"] == "official_registry"]}, reports / "b3_registry_roadmap.json")
    print(f"Completed {len(rows)} primary and {len(sensitivity)} sensitivity plans", flush=True)


if __name__ == "__main__":
    main()
