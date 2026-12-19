"""Compound hazard (multi-crisis) stress test module for Atlasova (SYNTHETIC).

Evaluates simultaneous overlapping hazards on the shared v2 network/capacity model:
  (a) Road disruption (flood or earthquake debris) + Extreme heat (cooling access & capacity overflow)
  (b) Flood (road closures + disabled hospital) + Defined hospital capacity overflow (pre- & post-repair)

All outputs are strictly labelled SYNTHETIC and SCENARIO. Original graphs and CityBundle
instances are never mutated.
"""

from __future__ import annotations

from dataclasses import replace
import math
from typing import Any

import networkx as nx

from resilience.hazards.capacity_sensitivity import evaluate_defined_capacities
from resilience.hazards.earthquake import simulate
from resilience.schema import SCHEMA_VERSION


def apply_segment_impacts(
    graph: nx.MultiDiGraph,
    edge_impacts: list[dict[str, Any]],
    *,
    reopened_segment_ids: tuple[str, ...] | list[str] = (),
) -> nx.MultiDiGraph:
    """Return a copy of ``graph`` with physical-segment closures/slowdowns applied.

    Never mutates ``graph``. Preserves directed MultiDiGraph topology and parallel edges.
    """
    reopened = set(reopened_segment_ids)
    by_seg: dict[str, tuple[str, float | None]] = {}
    for imp in edge_impacts:
        seg = str(imp["physical_segment_id"])
        if seg in reopened:
            continue
        status = str(imp["status"])
        mult = imp.get("multiplier")
        if status == "closed":
            by_seg[seg] = ("closed", None)
        elif status == "slow" and seg not in by_seg:
            by_seg[seg] = ("slow", float(mult) if mult is not None else 1.0)
        elif status == "slow" and by_seg[seg][0] == "slow":
            prev_m = by_seg[seg][1] or 1.0
            cur_m = float(mult) if mult is not None else 1.0
            by_seg[seg] = ("slow", max(prev_m, cur_m))

    disrupted = graph.copy()
    to_remove: list[tuple[Any, Any, Any]] = []
    for u, v, k, data in disrupted.edges(keys=True, data=True):
        seg = str(data.get("physical_segment_id", ""))
        rule = by_seg.get(seg)
        if rule is None:
            continue
        status, mult = rule
        if status == "closed":
            to_remove.append((u, v, k))
        elif status == "slow" and mult is not None:
            if not math.isfinite(mult) or mult < 1.0:
                raise ValueError(f"Invalid slow multiplier for segment {seg}: {mult!r}")
            data["travel_time_s"] = float(data["travel_time_s"]) * mult
    disrupted.remove_edges_from(to_remove)
    return disrupted


def disable_facilities(city, disabled_ids: tuple[str, ...] | list[str]):
    """Return a shallow-copied CityBundle where ``disabled_ids`` have availability='unknown'."""
    dset = set(disabled_ids)
    if not dset:
        return city
    updated = [
        replace(f, availability="unknown") if f.facility_id in dset else f
        for f in city.facilities
    ]
    return replace(city, facilities=updated)


def _extract_scale(eval_doc: dict[str, Any], scale_multiplier: float) -> dict[str, Any]:
    for sc in eval_doc["scales"]:
        if sc["scale_multiplier"] is not None and math.isclose(
            float(sc["scale_multiplier"]), float(scale_multiplier), rel_tol=1e-9, abs_tol=1e-9
        ):
            return sc
    raise ValueError(f"Requested scale_multiplier={scale_multiplier} not found")


def _snapshot_metrics(eval_doc: dict[str, Any], scale_multiplier: float) -> dict[str, Any]:
    sc = _extract_scale(eval_doc, scale_multiplier)
    total_pop = float(eval_doc["core_total_pop_est"])
    acc = float(eval_doc["accessible_uncapacitated_pop_est"])
    served = float(sc["served_pop_est"])
    overflow = float(sc["overflow_pop_est"])
    inacc = float(sc["inaccessible_network_pop_est"])
    unmapped = float(sc["unmapped_pop_est"])
    total_unserved = float(sc["total_unserved_pop_est"])
    if not math.isclose(served + overflow, acc, rel_tol=1e-6, abs_tol=1e-4):
        raise ValueError("Compound snapshot mass conservation failed (served + overflow != accessible)")
    if not math.isclose(acc + inacc + unmapped, total_pop, rel_tol=1e-6, abs_tol=1e-4):
        raise ValueError("Compound snapshot mass conservation failed (acc + inacc + unmapped != total)")
    return {
        "core_total_pop_est": total_pop,
        "accessible_pop_est": acc,
        "inaccessible_network_pop_est": inacc,
        "unmapped_pop_est": unmapped,
        "total_defined_capacity": sc["total_defined_capacity"],
        "served_pop_est": served,
        "overflow_pop_est": overflow,
        "total_unserved_pop_est": total_unserved,
        "served_coverage_all_core": sc["served_coverage_all_core"],
        "overflow_share_of_accessible": sc["overflow_share_of_accessible"],
        "overloaded_facility_count": int(sc["overloaded_facility_count"]),
        "total_active_facility_count": int(sc["total_active_facility_count"]),
        "top_bottlenecks": sc["top_bottlenecks"],
    }


def _compound_penalty(single: dict[str, Any], compound: dict[str, Any]) -> dict[str, Any]:
    acc_loss = float(single["accessible_pop_est"]) - float(compound["accessible_pop_est"])
    served_loss = float(single["served_pop_est"]) - float(compound["served_pop_est"])
    overflow_delta = float(compound["overflow_pop_est"]) - float(single["overflow_pop_est"])
    unserved_delta = float(compound["total_unserved_pop_est"]) - float(single["total_unserved_pop_est"])
    cap_single = single.get("total_defined_capacity")
    cap_comp = compound.get("total_defined_capacity")
    cap_loss = (float(cap_single) - float(cap_comp)) if (cap_single is not None and cap_comp is not None) else None
    return {
        "additional_access_loss_pop_est": acc_loss,
        "additional_served_loss_pop_est": served_loss,
        "overflow_delta_pop_est": overflow_delta,
        "additional_total_unserved_pop_est": unserved_delta,
        "active_capacity_loss_pop_est": cap_loss,
        "overloaded_facility_delta": int(compound["overloaded_facility_count"]) - int(single["overloaded_facility_count"]),
    }


def evaluate_compound_cooling(
    city,
    *,
    threshold_s: float,
    added_candidate_ids: tuple[str, ...] | list[str],
    candidate_capacities: dict[str, float],
    edge_impacts: list[dict[str, Any]],
    disabled_facility_ids: tuple[str, ...] | list[str] = (),
    scale_multiplier: float = 1.0,
) -> dict[str, Any]:
    """Compare single-hazard Extreme Heat vs Compound (Road disruption + Extreme Heat)."""
    single_eval = evaluate_defined_capacities(
        city,
        service_type="cooling",
        threshold_s=threshold_s,
        added_candidate_ids=added_candidate_ids,
        candidate_capacities=candidate_capacities,
        scale_multipliers=(scale_multiplier, None),
    )
    single_snap = _snapshot_metrics(single_eval, scale_multiplier)

    disabled_set = set(disabled_facility_ids)
    disrupted_walk = apply_segment_impacts(city.walk, edge_impacts)
    comp_city = disable_facilities(replace(city, walk=disrupted_walk), list(disabled_set))
    active_added = [cid for cid in added_candidate_ids if cid not in disabled_set]

    comp_eval = evaluate_defined_capacities(
        comp_city,
        service_type="cooling",
        threshold_s=threshold_s,
        added_candidate_ids=active_added,
        candidate_capacities=candidate_capacities,
        scale_multipliers=(scale_multiplier, None),
    )
    comp_snap = _snapshot_metrics(comp_eval, scale_multiplier)

    closed_segs = sorted({str(e["physical_segment_id"]) for e in edge_impacts if e.get("status") == "closed"})
    slow_segs = sorted({str(e["physical_segment_id"]) for e in edge_impacts if e.get("status") == "slow"})

    return {
        "schema_version": SCHEMA_VERSION,
        "kind": "SCENARIO",
        "source_kinds": ["SCENARIO", "SYNTHETIC"],
        "service_type": "cooling",
        "network": "walk",
        "threshold_s": float(threshold_s),
        "threshold_min": float(threshold_s / 60.0),
        "scale_multiplier": float(scale_multiplier),
        "closed_segment_count": len(closed_segs),
        "slow_segment_count": len(slow_segs),
        "disabled_facility_ids": sorted(disabled_set),
        "single_hazard": single_snap,
        "compound_hazard": comp_snap,
        "compound_penalty": _compound_penalty(single_snap, comp_snap),
    }


def evaluate_compound_earthquake_heat(
    city,
    *,
    eq_scenario: dict[str, Any],
    threshold_s: float,
    added_candidate_ids: tuple[str, ...] | list[str],
    candidate_capacities: dict[str, float],
    realizations: int = 20,
    seed: int = 42,
    scale_multiplier: float = 1.0,
) -> dict[str, Any]:
    """Compare single-hazard Extreme Heat vs Monte Carlo Earthquake debris + Extreme Heat."""
    single_eval = evaluate_defined_capacities(
        city,
        service_type="cooling",
        threshold_s=threshold_s,
        added_candidate_ids=added_candidate_ids,
        candidate_capacities=candidate_capacities,
        scale_multipliers=(scale_multiplier, None),
    )
    single_snap = _snapshot_metrics(single_eval, scale_multiplier)

    sim = simulate(
        city,
        eq_scenario,
        realizations=realizations,
        seed=seed,
        debris=bool(eq_scenario.get("debris", True)),
    )

    per_real: list[dict[str, Any]] = []
    for idx, sc in enumerate(sim["scenarios"]):
        disrupted_walk = apply_segment_impacts(city.walk, sc["edge_impacts"])
        comp_city = replace(city, walk=disrupted_walk)
        ev = evaluate_defined_capacities(
            comp_city,
            service_type="cooling",
            threshold_s=threshold_s,
            added_candidate_ids=added_candidate_ids,
            candidate_capacities=candidate_capacities,
            scale_multipliers=(scale_multiplier, None),
        )
        snap = _snapshot_metrics(ev, scale_multiplier)
        closed_count = len({str(e["physical_segment_id"]) for e in sc["edge_impacts"] if e.get("status") == "closed"})
        per_real.append(
            {
                "realization_index": idx,
                "closed_segment_count": closed_count,
                "snapshot": snap,
            }
        )

    n = len(per_real)
    mean_acc = math.fsum(r["snapshot"]["accessible_pop_est"] for r in per_real) / n
    mean_inacc = math.fsum(r["snapshot"]["inaccessible_network_pop_est"] for r in per_real) / n
    mean_served = math.fsum(r["snapshot"]["served_pop_est"] for r in per_real) / n
    mean_ov = math.fsum(r["snapshot"]["overflow_pop_est"] for r in per_real) / n
    mean_unserved = math.fsum(r["snapshot"]["total_unserved_pop_est"] for r in per_real) / n
    mean_closed = math.fsum(r["closed_segment_count"] for r in per_real) / n
    mean_overloaded = math.fsum(r["snapshot"]["overloaded_facility_count"] for r in per_real) / n

    # Pick deterministic median-access realization for facility bottleneck inspection
    ordered = sorted(per_real, key=lambda r: (r["snapshot"]["accessible_pop_est"], r["realization_index"]))
    rep = ordered[n // 2]

    total_pop = float(single_snap["core_total_pop_est"])
    unmapped = float(single_snap["unmapped_pop_est"])
    mean_snap = {
        "core_total_pop_est": total_pop,
        "accessible_pop_est": mean_acc,
        "inaccessible_network_pop_est": mean_inacc,
        "unmapped_pop_est": unmapped,
        "total_defined_capacity": single_snap["total_defined_capacity"],
        "served_pop_est": mean_served,
        "overflow_pop_est": mean_ov,
        "total_unserved_pop_est": mean_unserved,
        "served_coverage_all_core": mean_served / total_pop if total_pop else None,
        "overflow_share_of_accessible": mean_ov / mean_acc if mean_acc else None,
        "overloaded_facility_count": int(round(mean_overloaded)),
        "total_active_facility_count": single_snap["total_active_facility_count"],
        "top_bottlenecks": rep["snapshot"]["top_bottlenecks"],
    }

    return {
        "schema_version": SCHEMA_VERSION,
        "kind": "SCENARIO",
        "source_kinds": ["SCENARIO", "SYNTHETIC"],
        "service_type": "cooling",
        "network": "walk",
        "threshold_s": float(threshold_s),
        "threshold_min": float(threshold_s / 60.0),
        "scale_multiplier": float(scale_multiplier),
        "realizations": n,
        "seed": int(seed),
        "mean_closed_segment_count": mean_closed,
        "representative_realization_index": int(rep["realization_index"]),
        "range": {
            "accessible_pop_min": float(min(r["snapshot"]["accessible_pop_est"] for r in per_real)),
            "accessible_pop_max": float(max(r["snapshot"]["accessible_pop_est"] for r in per_real)),
            "served_pop_min": float(min(r["snapshot"]["served_pop_est"] for r in per_real)),
            "served_pop_max": float(max(r["snapshot"]["served_pop_est"] for r in per_real)),
            "overflow_pop_min": float(min(r["snapshot"]["overflow_pop_est"] for r in per_real)),
            "overflow_pop_max": float(max(r["snapshot"]["overflow_pop_est"] for r in per_real)),
            "closed_segments_min": int(min(r["closed_segment_count"] for r in per_real)),
            "closed_segments_max": int(max(r["closed_segment_count"] for r in per_real)),
        },
        "single_hazard": single_snap,
        "compound_hazard": mean_snap,
        "compound_penalty": _compound_penalty(single_snap, mean_snap),
    }


def evaluate_compound_flood_hospital(
    city,
    *,
    flood_scenario: dict[str, Any],
    threshold_s: float,
    repair_segment_ids: tuple[str, ...] | list[str] = (),
    scale_multiplier: float = 1.0,
) -> dict[str, Any]:
    """Compare baseline hospital access vs single-hazard uncapacitated flood vs
    compound flood + defined hospital capacity overflow (pre-repair and post-repair).
    """
    base_eval = evaluate_defined_capacities(
        city,
        service_type="hospital",
        threshold_s=threshold_s,
        scale_multipliers=(scale_multiplier, None),
    )
    base_snap = _snapshot_metrics(base_eval, scale_multiplier)

    disabled_ids = list(flood_scenario.get("disabled_facility_ids") or [])
    impacts = list(flood_scenario.get("edge_impacts") or [])

    disrupted_drive = apply_segment_impacts(city.drive, impacts)
    fl_city = disable_facilities(replace(city, drive=disrupted_drive), disabled_ids)
    fl_eval = evaluate_defined_capacities(
        fl_city,
        service_type="hospital",
        threshold_s=threshold_s,
        scale_multipliers=(scale_multiplier, None),
    )
    comp_snap = _snapshot_metrics(fl_eval, scale_multiplier)

    # Single-hazard uncapacitated flood view (network loss only, overflow treated as 0)
    single_uncap = {
        "core_total_pop_est": comp_snap["core_total_pop_est"],
        "accessible_pop_est": comp_snap["accessible_pop_est"],
        "inaccessible_network_pop_est": comp_snap["inaccessible_network_pop_est"],
        "unmapped_pop_est": comp_snap["unmapped_pop_est"],
        "total_defined_capacity": None,
        "served_pop_est": comp_snap["accessible_pop_est"],
        "overflow_pop_est": 0.0,
        "total_unserved_pop_est": comp_snap["inaccessible_network_pop_est"],
        "served_coverage_all_core": comp_snap["accessible_pop_est"] / comp_snap["core_total_pop_est"]
        if comp_snap["core_total_pop_est"]
        else None,
        "overflow_share_of_accessible": 0.0,
        "overloaded_facility_count": 0,
        "total_active_facility_count": comp_snap["total_active_facility_count"],
        "top_bottlenecks": [],
    }

    post_repair = None
    if repair_segment_ids:
        rep_drive = apply_segment_impacts(city.drive, impacts, reopened_segment_ids=repair_segment_ids)
        rep_city = disable_facilities(replace(city, drive=rep_drive), disabled_ids)
        rep_eval = evaluate_defined_capacities(
            rep_city,
            service_type="hospital",
            threshold_s=threshold_s,
            scale_multipliers=(scale_multiplier, None),
        )
        rep_snap = _snapshot_metrics(rep_eval, scale_multiplier)
        post_repair = {
            "reopened_segment_ids": list(repair_segment_ids),
            "accessible_gain_pop_est": float(rep_snap["accessible_pop_est"]) - float(comp_snap["accessible_pop_est"]),
            "served_gain_pop_est": float(rep_snap["served_pop_est"]) - float(comp_snap["served_pop_est"]),
            "overflow_surge_pop_est": float(rep_snap["overflow_pop_est"]) - float(comp_snap["overflow_pop_est"]),
            "snapshot": rep_snap,
        }

    closed_segs = sorted({str(e["physical_segment_id"]) for e in impacts if e.get("status") == "closed"})
    slow_segs = sorted({str(e["physical_segment_id"]) for e in impacts if e.get("status") == "slow"})

    return {
        "schema_version": SCHEMA_VERSION,
        "kind": "SCENARIO",
        "source_kinds": ["SCENARIO", "SYNTHETIC"],
        "service_type": "hospital",
        "network": "drive",
        "threshold_s": float(threshold_s),
        "threshold_min": float(threshold_s / 60.0),
        "scale_multiplier": float(scale_multiplier),
        "closed_segment_count": len(closed_segs),
        "slow_segment_count": len(slow_segs),
        "disabled_facility_ids": disabled_ids,
        "baseline_no_hazard": base_snap,
        "single_hazard_uncapacitated": single_uncap,
        "compound_hazard": comp_snap,
        "compound_penalty_vs_single_uncapacitated": _compound_penalty(single_uncap, comp_snap),
        "compound_penalty_vs_baseline_capacity": _compound_penalty(base_snap, comp_snap),
        "post_repair_capacity_stress": post_repair,
    }
