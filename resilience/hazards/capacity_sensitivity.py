"""Facility capacity and bottleneck analysis using defined facility capacities (Atlasova SYNTHETIC).

Uses the shared v2 ``calculate_access`` and ``facility_utilization`` (reverse-Dijkstra
nearest-facility assignment with equal load sharing among co-located facilities) to
evaluate served population, overflow demand, and overloaded facilities when each
facility has a known/defined capacity (and under scaled stress multipliers).
"""

from __future__ import annotations

from dataclasses import replace
import math
from typing import Any

import numpy as np

from resilience.access import calculate_access, facility_utilization
from resilience.schema import SCHEMA_VERSION


def _view_with_candidates(
    city,
    added_candidate_ids: tuple[str, ...] | list[str],
    *,
    service_type: str,
    candidate_capacities: dict[str, float] | None = None,
):
    added_set = set(added_candidate_ids)
    cap_map = candidate_capacities or {}
    if not added_set:
        return city, set()
    existing_type, candidate_type = {
        "cooling": ("cooling_existing", "cooling_candidate"),
        "water": ("water_point_existing", "water_point_candidate"),
        "greening": ("greening_existing", "greening_candidate"),
    }[service_type]

    found: set[str] = set()
    updated = []
    for f in city.facilities:
        if f.facility_id in added_set and f.type == candidate_type:
            cap = cap_map.get(f.facility_id, f.capacity)
            updated.append(replace(f, type=existing_type, availability="assumed", capacity=cap))
            found.add(f.facility_id)
        else:
            updated.append(f)
    missing = sorted(added_set - found)
    if missing:
        raise ValueError(f"Unknown candidate facility_id(s): {missing}")
    return replace(city, facilities=updated), found


def evaluate_defined_capacities(
    city,
    *,
    service_type: str,
    threshold_s: float,
    added_candidate_ids: tuple[str, ...] | list[str] = (),
    candidate_capacities: dict[str, float] | None = None,
    scale_multipliers: tuple[float | None, ...] = (0.5, 1.0, 1.5, None),
    top_n: int = 5,
) -> dict[str, Any]:
    """Evaluate per-facility demand loads against each facility's defined capacity."""
    view, added_set = _view_with_candidates(
        city,
        added_candidate_ids,
        service_type=service_type,
        candidate_capacities=candidate_capacities,
    )
    graph = view.drive if service_type == "hospital" else view.walk
    access = calculate_access(view, graph, service_type, threshold_s)
    util = facility_utilization(view, graph, service_type, threshold_s, access["cell_access"])

    fac_by_id = {f.facility_id: f for f in view.facilities}
    rows = util["facilities"]
    assigned_total = math.fsum(float(r["assigned_pop_est"]) for r in rows)
    accessible_pop = float(access["accessible_pop_est"])
    if not math.isclose(assigned_total, accessible_pop, rel_tol=1e-6, abs_tol=1e-4):
        raise ValueError(
            f"Nearest-facility assignment mass mismatch: assigned={assigned_total} vs accessible={accessible_pop}"
        )

    total_pop = float(access["total_pop"])
    inaccessible_pop = float(access["inaccessible_mapped_pop_est"])
    unmapped_pop = float(access["unmapped_pop"])
    nonzero_loads = [float(r["assigned_pop_est"]) for r in rows if float(r["assigned_pop_est"]) > 1e-9]

    scales: list[dict[str, Any]] = []
    for mult in scale_multipliers:
        if mult is not None:
            if isinstance(mult, bool) or not isinstance(mult, (int, float)) or not math.isfinite(mult) or mult <= 0:
                raise ValueError(f"scale_multiplier pozitif sayı veya null olmalı: {mult!r}")
            m_val: float | None = float(mult)
            pct = int(round(m_val * 100))
            label = "Tanımlı kapasite (%100)" if pct == 100 else f"Tanımlı kapasite × %{pct}"
        else:
            m_val = None
            label = "Sınırsız (uncapacitated)"

        served_total = 0.0
        overflow_total = 0.0
        overloaded_count = 0
        total_capacity = 0.0
        per_fac: list[dict[str, Any]] = []

        for r in rows:
            fid = str(r["facility_id"])
            fobj = fac_by_id[fid]
            assigned = float(r["assigned_pop_est"])
            base_cap = fobj.capacity
            if m_val is None or base_cap is None:
                eff_cap = None
                served = assigned
                overflow = 0.0
                overloaded = False
                ratio = None
            else:
                eff_cap = float(base_cap) * m_val
                total_capacity += eff_cap
                served = min(assigned, eff_cap)
                overflow = max(0.0, assigned - eff_cap)
                overloaded = assigned > eff_cap + 1e-9
                ratio = assigned / eff_cap if eff_cap > 0 else None
            served_total += served
            overflow_total += overflow
            if overloaded:
                overloaded_count += 1
            per_fac.append(
                {
                    "facility_id": fid,
                    "name": fobj.name or fid,
                    "is_added_candidate": fid in added_set,
                    "lon": float(fobj.lon),
                    "lat": float(fobj.lat),
                    "base_capacity": float(base_cap) if base_cap is not None else None,
                    "effective_capacity": eff_cap,
                    "assigned_pop_est": assigned,
                    "served_pop_est": served,
                    "overflow_pop_est": overflow,
                    "utilization_ratio": ratio,
                    "overloaded": overloaded,
                }
            )

        if not math.isclose(served_total + overflow_total, accessible_pop, rel_tol=1e-6, abs_tol=1e-4):
            raise ValueError("Capacity split mass conservation failed")

        per_fac.sort(key=lambda x: (-x["overflow_pop_est"], -x["assigned_pop_est"], x["facility_id"]))
        scales.append(
            {
                "scale_multiplier": m_val,
                "label": label,
                "is_uncapacitated": m_val is None,
                "total_defined_capacity": total_capacity if m_val is not None else None,
                "served_pop_est": served_total,
                "overflow_pop_est": overflow_total,
                "inaccessible_network_pop_est": inaccessible_pop,
                "unmapped_pop_est": unmapped_pop,
                "total_unserved_pop_est": inaccessible_pop + overflow_total,
                "served_coverage_all_core": served_total / total_pop if total_pop else None,
                "overflow_share_of_accessible": overflow_total / accessible_pop if accessible_pop else None,
                "overloaded_facility_count": overloaded_count,
                "active_assigned_facility_count": len(nonzero_loads),
                "total_active_facility_count": len(rows),
                "top_bottlenecks": per_fac[:top_n],
                "facilities": per_fac,
            }
        )

    return {
        "schema_version": SCHEMA_VERSION,
        "kind": str(city.manifest.kind),
        "service_type": service_type,
        "threshold_s": float(threshold_s),
        "threshold_min": float(threshold_s / 60.0),
        "added_candidate_ids": list(added_candidate_ids),
        "total_active_facilities": len(rows),
        "active_assigned_facilities": len(nonzero_loads),
        "core_total_pop_est": total_pop,
        "accessible_uncapacitated_pop_est": accessible_pop,
        "inaccessible_network_pop_est": inaccessible_pop,
        "unmapped_pop_est": unmapped_pop,
        "load_distribution": {
            "max_assigned_pop_est": float(max(nonzero_loads)) if nonzero_loads else 0.0,
            "median_assigned_pop_est": float(np.median(nonzero_loads)) if nonzero_loads else 0.0,
            "mean_assigned_pop_est": float(np.mean(nonzero_loads)) if nonzero_loads else 0.0,
        },
        "scales": scales,
    }


def compare_defined_baseline_vs_plan(
    baseline_eval: dict[str, Any],
    plan_eval: dict[str, Any],
) -> list[dict[str, Any]]:
    by_scale = {s["scale_multiplier"]: s for s in baseline_eval["scales"]}
    rows: list[dict[str, Any]] = []
    for ps in plan_eval["scales"]:
        m = ps["scale_multiplier"]
        bs = by_scale[m]
        rows.append(
            {
                "scale_multiplier": m,
                "label": ps["label"],
                "is_uncapacitated": ps["is_uncapacitated"],
                "baseline_total_capacity": bs["total_defined_capacity"],
                "plan_total_capacity": ps["total_defined_capacity"],
                "baseline_served_pop_est": bs["served_pop_est"],
                "plan_served_pop_est": ps["served_pop_est"],
                "served_gain_pop_est": ps["served_pop_est"] - bs["served_pop_est"],
                "baseline_overflow_pop_est": bs["overflow_pop_est"],
                "plan_overflow_pop_est": ps["overflow_pop_est"],
                "overflow_reduction_pop_est": bs["overflow_pop_est"] - ps["overflow_pop_est"],
                "baseline_total_unserved_pop_est": bs["total_unserved_pop_est"],
                "plan_total_unserved_pop_est": ps["total_unserved_pop_est"],
                "total_unserved_reduction_pop_est": bs["total_unserved_pop_est"] - ps["total_unserved_pop_est"],
                "baseline_served_coverage": bs["served_coverage_all_core"],
                "plan_served_coverage": ps["served_coverage_all_core"],
                "baseline_overloaded_facilities": bs["overloaded_facility_count"],
                "plan_overloaded_facilities": ps["overloaded_facility_count"],
                "overloaded_facility_delta": ps["overloaded_facility_count"] - bs["overloaded_facility_count"],
            }
        )
    return rows
