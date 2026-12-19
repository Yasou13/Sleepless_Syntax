"""Barcelona B3: registry and proxy scenarios using the shared coverage engine."""
from __future__ import annotations

import math
from typing import Any

from resilience.schema import SCHEMA_VERSION


def cooling_scenario(city, basis: str, weighting: str, weights: dict[str, float]) -> dict:
    if basis not in {"official_registry", "osm_proxy"}:
        raise ValueError(f"Unknown cooling access basis: {basis}")
    refs = [{"kind": "OBSERVED", "source": basis}, {"kind": "OBSERVED", "source": "OSM walk and square locations"},
            {"kind": "MODEL_ESTIMATE", "source": "WorldPop 2025"}]
    if weighting != "uniform":
        refs.append({"kind": "OBSERVED", "source": "Landsat LST/NDVI, 2025-08-15"})
    if city.manifest.kind == "SYNTHETIC":
        refs = [{"kind": "SYNTHETIC", "source": "SYNTHETIC test"}]
    return {"schema_version": SCHEMA_VERSION, "city_id": city.city_id, "scenario_id": f"heat_{basis}_{weighting}",
            "hazard_type": "heat", "kind": "SCENARIO", "access_basis": basis, "weighting": weighting,
            "source_refs": refs, "demand_weights": [{"cell_id": c.cell_id, "weight": weights[c.cell_id]} for c in city.core_demand()],
            "candidate_facility_ids": sorted(f.facility_id for f in city.facilities_of("cooling_candidate")),
            "assumptions": ["Kayıtlı mevcut noktaların tamamı senaryoda kullanılabilir kabul edilir; tarih/saat açıklığı doğrulanmaz.",
                            "Meydan adayları 1 varsayımsal bütçe birimiyle erişilebilir nokta kabul edilir; fiziksel uygulanabilirlik ve gölge etkisi modellenmez.",
                            "Kapasitesiz erişim; ağırlıklı kapsama birimsiz öncelik skorudur."]}


def _reference_metrics(cells: dict, reached: set[str], weights: dict[str, float]) -> dict:
    total = math.fsum(cell["pop_est"] * weights[cid] for cid, cell in cells.items())
    accessible = math.fsum(cells[cid]["pop_est"] * weights[cid] for cid in reached)
    return {"total_units": total, "accessible_units": accessible,
            "coverage": accessible / total if total else None}


def summarize_plan(result: dict[str, Any], reference_weights: dict[str, float]) -> dict:
    """Keep auditable compact plan/method results, with a common heat evaluation for all objectives."""
    cells = result["before"]["cell_access"]
    before_ids = {cid for cid, cell in cells.items() if cell["accessible"]}
    after_ids = {cid for cid, cell in result["after"]["cell_access"].items() if cell["accessible"]}
    reference_before = _reference_metrics(cells, before_ids, reference_weights)

    def reference(chosen: list[str]) -> dict:
        reached = before_ids.union(*(result["candidate_coverage"][fid]["covered_cell_ids"] for fid in chosen))
        metrics = _reference_metrics(cells, reached, reference_weights)
        return {**metrics, "gain_units": metrics["accessible_units"] - reference_before["accessible_units"]}

    def metric_summary(metrics: dict) -> dict:
        return {k: metrics[k] for k in ("total_pop", "mapped_pop", "unmapped_pop", "accessible_pop_est",
            "inaccessible_mapped_pop_est", "unreachable_mapped_pop_est", "coverage_all_core",
            "weighted_total_pop_est", "weighted_accessible_pop_est", "weighted_coverage")}

    method_rows = []
    for method in result["comparisons"]:
        if method["method"] == "exhaustive":
            continue
        row = dict(method)
        if method["method"] == "random":
            runs = [dict(run, reference_heat=reference(run["chosen_ids"])) for run in method["runs"]]
            row["runs"] = runs
            if method["status"] == "complete":
                gains = [run["reference_heat"]["gain_units"] for run in runs]
                row["reference_heat_gain_units"] = math.fsum(gains) / len(gains)
                row["reference_heat_min_gain_units"] = min(gains)
                row["reference_heat_max_gain_units"] = max(gains)
        else:
            row["reference_heat"] = reference(method["chosen_ids"])
        method_rows.append(row)
    after_reference = _reference_metrics(cells, after_ids, reference_weights)
    # Check that the independently compacted candidate sets reproduce the actual final access calculation.
    if not math.isclose(reference(result["chosen_ids"])["accessible_units"], after_reference["accessible_units"], abs_tol=1e-6):
        raise ValueError("Plan coverage and candidate coverage disagree")
    steps, prev = [], 0.0
    for step in result["steps"]:
        cumulative = reference(result["chosen_ids"][:step["order"]])["gain_units"]
        steps.append({**step, "geometry_ref": f"b3_interventions.geojson#{step['intervention_id']}",
                      "reference_heat_gain_units": cumulative - prev, "cumulative_reference_heat_gain_units": cumulative})
        prev = cumulative
    return {**{k: result[k] for k in ("schema_version", "city_id", "scenario_id", "kind", "source_kinds", "status",
            "weighting", "capacity_model", "threshold_s", "budget_units", "spent_units", "chosen_ids", "seed",
            "candidate_count", "candidate_limit", "total_candidate_count", "excluded_candidates", "time_budget_s_per_method",
            "units", "warnings")},
        "before": metric_summary(result["before"]), "after": metric_summary(result["after"]),
        "gain_pop_est": result["gain_accessible_pop_est"], "objective_weighted_gain_units": result["weighted_gain_accessible_pop_est"],
        "reference_heat_before": reference_before, "reference_heat_after": after_reference,
        "reference_heat_gain_units": after_reference["accessible_units"] - reference_before["accessible_units"],
        "comparisons": method_rows, "steps": steps,
        "candidate_policy": "full_common_candidate_pool_no_shortlist"}


def cell_status(cell: dict, baseline: dict) -> str:
    if cell["unmapped"]:
        return "unmapped"
    if baseline["accessible"]:
        return "existing"
    return "gained" if cell["accessible"] else "inaccessible"


def compare_objectives(rows: list[dict]) -> list[dict]:
    """Pair uniform/heat plans on the same basis, threshold and budget."""
    index = {(r["basis"], r["threshold_s"], r["budget_units"], r["weighting"]): r for r in rows}
    comparisons = []
    for key, uniform in index.items():
        basis, threshold, budget, weighting = key
        if weighting != "uniform":
            continue
        heat = index[basis, threshold, budget, "heat_weighted"]
        a, b = set(uniform["chosen_ids"]), set(heat["chosen_ids"])
        comparisons.append({"basis": basis, "threshold_s": threshold, "budget_units": budget,
            "uniform_chosen_ids": uniform["chosen_ids"], "heat_chosen_ids": heat["chosen_ids"],
            "common_chosen_ids": sorted(a & b), "only_uniform": sorted(a - b), "only_heat": sorted(b - a),
            "uniform_gain_pop_est": uniform["gain_pop_est"], "heat_gain_pop_est": heat["gain_pop_est"],
            "uniform_reference_heat_gain_units": uniform["reference_heat_gain_units"],
            "heat_reference_heat_gain_units": heat["reference_heat_gain_units"],
            "delta_pop_heat_minus_uniform": heat["gain_pop_est"] - uniform["gain_pop_est"],
            "delta_reference_heat_units_heat_minus_uniform": heat["reference_heat_gain_units"] - uniform["reference_heat_gain_units"]})
    return comparisons
