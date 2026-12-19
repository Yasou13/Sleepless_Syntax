"""Cooling/shade access scenarios on documented OSM proxies (uniform B-3 and heat-weighted U-4)."""

from __future__ import annotations

import math
from fractions import Fraction
from typing import Any

from resilience.access import calculate_access
from resilience.coverage_opt import _HeatDemand, _heat_candidates, _heat_weights
from resilience.hazards.heat_weighting import (
    DEFAULT_HEAT_WEIGHT_PARAMS,
    UI_SUMMARY_TEXT,
    WEIGHTED_METRIC_LABEL,
    map_demand_to_heat_weights,
)
from resilience.optimize import plan
from resilience.schema import SCHEMA_VERSION


def build_proxy_access_scenario(city, *, candidate_facility_ids: list[str] | None = None):
    """No forecast, heat-island or health weights are inferred from proxy data."""
    source_refs = ([{"kind": "SYNTHETIC", "source": "SYNTHETIC test girdisi"}]
                   if city.manifest.kind == "SYNTHETIC" else
                   [{"kind": "OBSERVED", "source": "OSM_proxy"}, {"kind": "MODEL_ESTIMATE", "source": "WorldPop"}])
    cands = (list(candidate_facility_ids) if candidate_facility_ids is not None
             else [f.facility_id for f in city.facilities_of("cooling_candidate")])
    return {"schema_version": SCHEMA_VERSION, "city_id": city.city_id,
            "scenario_id": "heat", "hazard_type": "heat", "kind": "SCENARIO",
            "access_basis": "osm_proxy", "weighting": "uniform",
            "source_refs": source_refs,
            "assumptions": ["Mevcut OSM park/bahçeleri varsayılan açık serinleme proxy'sidir.",
                            "Adaylar OSM meydanları ve yaya düğümlerinde varsayımsal gölge/ağaçlandırma noktalarıdır.",
                            "Üniform ağırlık; sıcaklık, kapasite, gölge alanı veya sağlık sonucu modellenmedi."],
            "demand_weights": [{"cell_id": c.cell_id, "weight": 1.0} for c in city.core_demand()],
            "candidate_facility_ids": cands}


def build_weighted_proxy_scenario(
    city,
    weight_result: dict[str, Any],
    *,
    candidate_facility_ids: list[str] | None = None,
    weighting_label: str = "heat_weighted",
) -> dict[str, Any]:
    """OSM proxy cooling scenario weighted by population-free LST/NDVI cell weights (SCENARIO)."""
    meta = weight_result["metadata"]
    p = meta["params"]
    obs_kind = "SYNTHETIC" if city.manifest.kind == "SYNTHETIC" else "OBSERVED"
    source_refs = (
        [{"kind": "SYNTHETIC", "source": "SYNTHETIC test girdisi"}]
        if city.manifest.kind == "SYNTHETIC"
        else [
            {"kind": "OBSERVED", "source": "OSM_proxy"},
            {"kind": "MODEL_ESTIMATE", "source": "WorldPop"},
            {
                "kind": obs_kind,
                "source": "urban_heat_grid",
                "scene_id": meta.get("scene_id"),
                "scene_date": meta.get("scene_date"),
                "sensor": meta.get("sensor"),
                "resolution": meta.get("resolution"),
            },
        ]
    )
    cands = (list(candidate_facility_ids) if candidate_facility_ids is not None
             else [f.facility_id for f in city.facilities_of("cooling_candidate")])
    return {
        "schema_version": SCHEMA_VERSION,
        "city_id": city.city_id,
        "scenario_id": "heat",
        "hazard_type": "heat",
        "kind": "SCENARIO",
        "access_basis": "osm_proxy",
        "weighting": weighting_label,
        "source_refs": source_refs,
        "assumptions": [
            "Mevcut OSM park/bahçeleri varsayılan açık serinleme proxy'sidir; resmî belediye sığınağı listesi 403 nedeniyle eksiktir.",
            "Adaylar OSM meydanları ve yaya düğümlerinde varsayımsal gölge/serinleme müdahale adaylarıdır.",
            f"Isı ağırlıklı (SCENARIO): {UI_SUMMARY_TEXT}.",
            f"Hücre ağırlığı (nüfussuz, {meta['params_label']}): w_cell = clip(1.0 + {p['a_lst']}*z(LST) + {p['b_ndvi']}*(-z(NDVI)), {p['w_min']}, {p['w_max']}).",
            "LST tek sahneli yüzey sıcaklığıdır, hava sıcaklığı değildir; düşük NDVI az bitki örtüsünü gösterir.",
            "Isı ağırlıklı kapsama birimsiz bir senaryo metriğidir, kişi sayısı değildir; kapasite ve sağlık sonucu modellenmedi.",
        ],
        "demand_weights": weight_result["demand_weights"],
        "candidate_facility_ids": cands,
    }


def _access_map(result: dict[str, Any]) -> dict[str, str]:
    before, after = result["before"]["cell_access"], result["after"]["cell_access"]
    return {
        cid: "unmapped" if cell["unmapped"] else "existing" if before[cid]["accessible"] else
        "gained" if cell["accessible"] else "inaccessible"
        for cid, cell in after.items()
    }


def run_proxy_access(city, budgets, thresholds, *, time_budget_s=30):
    """Run the existing optimizer and keep per-cell access status for web maps."""
    scenario = build_proxy_access_scenario(city)
    rows, maps = [], {}
    for threshold in thresholds:
        for budget in budgets:
            result = plan(city, scenario, budget, threshold * 60, max_candidates=60,
                          time_budget_s=time_budget_s, seed=42)
            rows.append(result)
            maps[f"{float(threshold):g}|{float(budget):g}"] = _access_map(result)
    return scenario, rows, maps


def _shared_candidate_shortlist(
    city,
    scenarios: list[dict[str, Any]],
    threshold_s: float,
    max_candidates: int,
) -> list[str]:
    """Union of top-max_candidates shortlists across all compared scenarios (deterministic)."""
    graph = city.walk
    baseline = calculate_access(city, graph, "cooling", threshold_s)
    warnings: set[str] = set()
    _, costs, coverages, _, _ = _heat_candidates(city, scenarios[0], graph, threshold_s, warnings, "cooling_candidate")
    if len(costs) <= max_candidates:
        return sorted(costs)
    existing_nodes = {cell["node_id"] for cell in baseline["cell_access"].values() if cell["accessible"]}
    union_ids: set[str] = set()
    for sc in scenarios:
        weights = _heat_weights(city, sc)
        demand = _HeatDemand(baseline, weights)
        gains = {key: demand.coverage(nodes - existing_nodes)[1] for key, nodes in coverages.items()}
        ranked = sorted(costs, key=lambda key: (-Fraction(str(gains[key])) / Fraction(str(costs[key])), key))
        union_ids.update(ranked[:max_candidates])
    return sorted(union_ids)


def _eval_under_weights(result: dict[str, Any], weight_by_cell: dict[str, float]) -> dict[str, float | None]:
    """Evaluate a PlanResult's before/after cell_access under a shared weight map (population-conserving)."""
    before_cells = result["before"]["cell_access"]
    after_cells = result["after"]["cell_access"]
    total_w = math.fsum(cell["pop_est"] * weight_by_cell[cid] for cid, cell in before_cells.items())
    before_w = math.fsum(
        cell["pop_est"] * weight_by_cell[cid] for cid, cell in before_cells.items() if cell["accessible"]
    )
    after_w = math.fsum(
        cell["pop_est"] * weight_by_cell[cid] for cid, cell in after_cells.items() if cell["accessible"]
    )
    gain_w = after_w - before_w
    return {
        "weighted_total_units": total_w,
        "before_weighted_units": before_w,
        "after_weighted_units": after_w,
        "gain_weighted_units": gain_w,
        "before_weighted_coverage": before_w / total_w if total_w else None,
        "after_weighted_coverage": after_w / total_w if total_w else None,
        "weighted_coverage_gain_pp": (gain_w / total_w) * 100.0 if total_w else None,
    }


def _slim_baselines(comparisons: list[dict[str, Any]]) -> list[dict[str, Any]]:
    keys = (
        "method", "status", "spent_units", "chosen_ids",
        "accessible_pop_est", "gain_accessible_pop_est", "coverage_all_core",
        "weighted_accessible_pop_est", "weighted_gain_accessible_pop_est", "weighted_coverage",
        "min_gain_accessible_pop_est", "max_gain_accessible_pop_est",
        "min_weighted_gain_accessible_pop_est", "max_weighted_gain_accessible_pop_est",
        "completed_runs",
    )
    return [{k: c[k] for k in keys if k in c} for c in comparisons]


def run_weighted_proxy_comparison(
    city,
    budgets: list[float],
    thresholds: list[float],
    grid_doc: dict[str, Any],
    *,
    heat_weighted_cfg: dict[str, Any] | None = None,
    time_budget_s: float = 30.0,
    seed: int = 42,
    max_candidates: int = 60,
) -> dict[str, Any]:
    """Run Plan A (uniform) and Plan B (heat-weighted) on identical shared candidate pools + sensitivity."""
    params = {**DEFAULT_HEAT_WEIGHT_PARAMS, **(heat_weighted_cfg or {})}
    a_lst = float(params["a_lst"])
    b_ndvi = float(params["b_ndvi"])
    w_min = float(params["w_min"])
    w_max = float(params["w_max"])
    params_assumed = bool(params.get("params_assumed", True))

    w_combined = map_demand_to_heat_weights(
        city, grid_doc, a_lst=a_lst, b_ndvi=b_ndvi, w_min=w_min, w_max=w_max, params_assumed=params_assumed
    )
    w_lst_only = map_demand_to_heat_weights(
        city, grid_doc, a_lst=a_lst, b_ndvi=0.0, w_min=w_min, w_max=w_max, params_assumed=params_assumed
    )
    w_ndvi_only = map_demand_to_heat_weights(
        city, grid_doc, a_lst=0.0, b_ndvi=b_ndvi, w_min=w_min, w_max=w_max, params_assumed=params_assumed
    )
    weight_by_cell = {row["cell_id"]: row["weight"] for row in w_combined["demand_weights"]}

    sc_a_full = build_proxy_access_scenario(city)
    sc_b_full = build_weighted_proxy_scenario(city, w_combined)
    sc_lst_full = build_weighted_proxy_scenario(city, w_lst_only, weighting_label="heat_weighted_lst_only")
    sc_ndvi_full = build_weighted_proxy_scenario(city, w_ndvi_only, weighting_label="heat_weighted_ndvi_only")

    plan_a_rows, plan_b_rows = [], []
    maps_b: dict[str, dict[str, str]] = {}
    plan_comparisons: list[dict[str, Any]] = []
    sensitivity_rows: list[dict[str, Any]] = []

    for threshold in thresholds:
        threshold_s = float(threshold) * 60.0
        shared_cands = _shared_candidate_shortlist(
            city, [sc_a_full, sc_b_full, sc_lst_full, sc_ndvi_full], threshold_s, max_candidates
        )
        shared_limit = max(len(shared_cands), max_candidates)
        sc_a = build_proxy_access_scenario(city, candidate_facility_ids=shared_cands)
        sc_b = build_weighted_proxy_scenario(city, w_combined, candidate_facility_ids=shared_cands)
        sc_lst = build_weighted_proxy_scenario(
            city, w_lst_only, candidate_facility_ids=shared_cands, weighting_label="heat_weighted_lst_only"
        )
        sc_ndvi = build_weighted_proxy_scenario(
            city, w_ndvi_only, candidate_facility_ids=shared_cands, weighting_label="heat_weighted_ndvi_only"
        )

        for budget in budgets:
            res_a = plan(city, sc_a, budget, threshold_s, max_candidates=shared_limit,
                         time_budget_s=time_budget_s, seed=seed)
            res_b = plan(city, sc_b, budget, threshold_s, max_candidates=shared_limit,
                         time_budget_s=time_budget_s, seed=seed)
            plan_a_rows.append(res_a)
            plan_b_rows.append(res_b)
            maps_b[f"{float(threshold):g}|{float(budget):g}"] = _access_map(res_b)

            eval_a_w = _eval_under_weights(res_a, weight_by_cell)
            eval_b_w = _eval_under_weights(res_b, weight_by_cell)

            set_a, set_b = set(res_a["chosen_ids"]), set(res_b["chosen_ids"])
            common = sorted(set_a & set_b)
            only_a = sorted(set_a - set_b)
            only_b = sorted(set_b - set_a)

            total_pop = res_a["before"]["total_pop"]
            pop_gain_a = res_a["after"]["accessible_pop_est"] - res_a["before"]["accessible_pop_est"]
            pop_gain_b = res_b["after"]["accessible_pop_est"] - res_b["before"]["accessible_pop_est"]
            pop_diff = pop_gain_b - pop_gain_a
            pop_diff_pp = (pop_diff / total_pop) * 100.0 if total_pop else None

            w_diff = eval_b_w["gain_weighted_units"] - eval_a_w["gain_weighted_units"]
            w_diff_pp = (
                (eval_b_w["weighted_coverage_gain_pp"] - eval_a_w["weighted_coverage_gain_pp"])
                if eval_b_w["weighted_coverage_gain_pp"] is not None and eval_a_w["weighted_coverage_gain_pp"] is not None
                else None
            )

            plan_comparisons.append({
                "threshold_min": float(threshold),
                "budget_units": float(budget),
                "shared_candidate_count": len(shared_cands),
                "shared_candidate_policy": "union_of_uniform_weighted_and_sensitivity_top_k",
                "plan_a_uniform": {
                    "chosen_ids": list(res_a["chosen_ids"]),
                    "spent_units": res_a["spent_units"],
                    "accessible_pop_est": res_a["after"]["accessible_pop_est"],
                    "gain_pop_est": pop_gain_a,
                    "coverage_all_core": res_a["after"]["coverage_all_core"],
                    "heat_weighted": eval_a_w,
                    "comparisons": _slim_baselines(res_a["comparisons"]),
                },
                "plan_b_heat_weighted": {
                    "chosen_ids": list(res_b["chosen_ids"]),
                    "spent_units": res_b["spent_units"],
                    "accessible_pop_est": res_b["after"]["accessible_pop_est"],
                    "gain_pop_est": pop_gain_b,
                    "coverage_all_core": res_b["after"]["coverage_all_core"],
                    "heat_weighted": eval_b_w,
                    "comparisons": _slim_baselines(res_b["comparisons"]),
                },
                "common_chosen_ids": common,
                "common_count": len(common),
                "only_in_plan_a": only_a,
                "only_in_plan_b": only_b,
                "pop_gain_diff_b_minus_a": pop_diff,
                "pop_coverage_diff_pp_b_minus_a": pop_diff_pp,
                "weighted_gain_diff_b_minus_a": w_diff,
                "weighted_coverage_diff_pp_b_minus_a": w_diff_pp,
            })

            if budget > 0:
                res_lst = plan(city, sc_lst, budget, threshold_s, max_candidates=shared_limit,
                               time_budget_s=time_budget_s, seed=seed)
                res_ndvi = plan(city, sc_ndvi, budget, threshold_s, max_candidates=shared_limit,
                                time_budget_s=time_budget_s, seed=seed)
                s_comb = set(res_b["chosen_ids"])
                s_lst = set(res_lst["chosen_ids"])
                s_ndvi = set(res_ndvi["chosen_ids"])
                sensitivity_rows.append({
                    "threshold_min": float(threshold),
                    "budget_units": float(budget),
                    "shared_candidate_count": len(shared_cands),
                    "combined_chosen_ids": list(res_b["chosen_ids"]),
                    "lst_only_chosen_ids": list(res_lst["chosen_ids"]),
                    "ndvi_only_chosen_ids": list(res_ndvi["chosen_ids"]),
                    "common_lst_vs_combined": len(s_lst & s_comb),
                    "common_ndvi_vs_combined": len(s_ndvi & s_comb),
                    "common_lst_vs_ndvi": len(s_lst & s_ndvi),
                    "common_all_three": len(s_comb & s_lst & s_ndvi),
                    "lst_only_gain_pop_est": res_lst["after"]["accessible_pop_est"] - res_lst["before"]["accessible_pop_est"],
                    "ndvi_only_gain_pop_est": res_ndvi["after"]["accessible_pop_est"] - res_ndvi["before"]["accessible_pop_est"],
                    "combined_gain_pop_est": pop_gain_b,
                })

    return {
        "schema_version": SCHEMA_VERSION,
        "city_id": city.city_id,
        "kind": "SCENARIO",
        "status": "DEGRADED",
        "status_reason": "Mevcut tesisler hâlâ OSM proxy'dir (resmî belediye sığınağı listesi 403); ağırlık Isı ağırlıklı (SCENARIO).",
        "weighting_mode": "heat_weighted",
        "weighting_label": "Isı ağırlıklı (SCENARIO)",
        "weighted_metric_label": WEIGHTED_METRIC_LABEL,
        "ui_summary": UI_SUMMARY_TEXT,
        "weight_metadata": w_combined["metadata"],
        "scenario_a": sc_a_full,
        "scenario_b": sc_b_full,
        "plan_a_rows": plan_a_rows,
        "plan_b_rows": plan_b_rows,
        "maps_b": maps_b,
        "plan_comparisons": plan_comparisons,
        "sensitivity": sensitivity_rows,
    }
