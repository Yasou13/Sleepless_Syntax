"""Multi-date satellite LST/NDVI compositing and optimization stability analysis (B6).

Builds a U-1 contract-compatible multi-date median composite on the shared 100 m
urban heat grid, computes per-cell temporal variability and persistent heat island
indicators, and quantifies cross-date optimization stability (Jaccard similarity,
candidate selection frequency, and access-gain dispersion).
"""

from __future__ import annotations

from collections import Counter, defaultdict
from itertools import combinations
import math
from typing import Any

import numpy as np

from resilience.hazards.heat_weighting import DEFAULT_HEAT_WEIGHT_PARAMS, compute_heat_cell_weights
from resilience.schema import SCHEMA_VERSION
from resilience.sources.manifest import utc_now
from resilience.sources.urban_heat_grid import (
    DEFAULT_WEIGHTS,
    GRID_FORMAT,
    LIMITATIONS,
    score_cells,
    validate_urban_heat_grid,
)

DEFAULT_MIN_VALID_SCENES = 3
DEFAULT_HIGH_PRIORITY_WEIGHT = 1.5
DEFAULT_PERSISTENCE_RATIO = 0.75
DEFAULT_LST_HIGH_Z = 1.0


def _finite(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    v = float(value)
    return v if math.isfinite(v) else None


def _summary_stats(values: list[float]) -> dict[str, float | None]:
    if not values:
        return {"min": None, "median": None, "mean": None, "max": None, "std": None, "iqr": None, "range": None}
    arr = np.asarray(values, dtype=float)
    q25, q50, q75 = np.percentile(arr, [25, 50, 75])
    std = float(np.std(arr, ddof=1)) if len(arr) >= 2 else None
    iqr = float(q75 - q25) if len(arr) >= 2 else None
    return {
        "min": float(np.min(arr)),
        "median": float(q50),
        "mean": float(np.mean(arr)),
        "max": float(np.max(arr)),
        "std": std,
        "iqr": iqr,
        "range": float(np.max(arr) - np.min(arr)),
    }


def jaccard_similarity(a: list[str] | set[str], b: list[str] | set[str]) -> float:
    """Jaccard similarity |A ∩ B| / |A ∪ B|; returns 1.0 if both sets are empty."""
    sa, sb = set(a), set(b)
    union = sa | sb
    if not union:
        return 1.0
    return float(len(sa & sb) / len(union))


def build_multidate_composite_grid(
    scene_grids: list[dict[str, Any]],
    *,
    min_valid_scenes: int = DEFAULT_MIN_VALID_SCENES,
    high_priority_weight: float = DEFAULT_HIGH_PRIORITY_WEIGHT,
    persistence_ratio_threshold: float = DEFAULT_PERSISTENCE_RATIO,
    lst_high_z_threshold: float = DEFAULT_LST_HIGH_Z,
    weights: dict[str, float] | None = None,
    metadata: dict[str, Any] | None = None,
    synthetic: bool = False,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Aggregate multiple U-1 scene grids on the shared 100 m grid into a median composite.

    Each entry in ``scene_grids`` must contain ``scene_id``, ``scene_date``, and ``grid_doc``.
    The returned GeoJSON FeatureCollection strictly passes ``validate_urban_heat_grid()``
    so it can be passed directly into ``map_demand_to_heat_weights()``.
    """
    if not scene_grids:
        raise ValueError("En az bir sahne grid'i gerekli")
    if min_valid_scenes < 1:
        raise ValueError("min_valid_scenes >= 1 olmalı")
    if not 0.0 < persistence_ratio_threshold <= 1.0:
        raise ValueError("persistence_ratio_threshold (0, 1] aralığında olmalı")

    n_scenes = len(scene_grids)
    effective_min_scenes = min(int(min_valid_scenes), n_scenes)
    min_valid_fraction = float(effective_min_scenes / n_scenes)

    first_doc = scene_grids[0]["grid_doc"]
    first_meta = first_doc.get("metadata") or {}
    base_features = first_doc.get("features") or []
    base_ids = [str(f["properties"]["cell_id"]) for f in base_features]
    base_geom_by_id = {str(f["properties"]["cell_id"]): f["geometry"] for f in base_features}
    base_pop_by_id = {str(f["properties"]["cell_id"]): _finite(f["properties"].get("population")) for f in base_features}
    base_pop_frac_by_id = {
        str(f["properties"]["cell_id"]): _finite(f["properties"].get("population_valid_fraction"))
        for f in base_features
    }

    per_cell_lst: dict[str, list[float]] = {cid: [] for cid in base_ids}
    per_cell_ndvi: dict[str, list[float]] = {cid: [] for cid in base_ids}
    per_cell_weights: dict[str, list[float]] = {cid: [] for cid in base_ids}
    per_cell_high_prio: dict[str, int] = {cid: 0 for cid in base_ids}
    per_cell_high_lst: dict[str, int] = {cid: 0 for cid in base_ids}
    per_cell_valid_both: dict[str, int] = {cid: 0 for cid in base_ids}

    scene_dates: list[str] = []
    scene_ids: list[str] = []
    cloud_fractions: list[float] = []

    for entry in scene_grids:
        doc = entry["grid_doc"]
        feats = doc.get("features") or []
        ids = [str(f["properties"]["cell_id"]) for f in feats]
        if ids != base_ids:
            raise ValueError(f"Sahne {entry.get('scene_id')} ortak 100 m ızgara hücre kimlikleriyle uyuşmuyor")

        scene_ids.append(str(entry["scene_id"]))
        scene_dates.append(str(entry["scene_date"]))
        cc = _finite(entry.get("cloud_cover_pct"))
        if cc is not None:
            cloud_fractions.append(cc / 100.0)

        w_map, _ = compute_heat_cell_weights(
            doc,
            a_lst=DEFAULT_HEAT_WEIGHT_PARAMS["a_lst"],
            b_ndvi=DEFAULT_HEAT_WEIGHT_PARAMS["b_ndvi"],
            w_min=DEFAULT_HEAT_WEIGHT_PARAMS["w_min"],
            w_max=DEFAULT_HEAT_WEIGHT_PARAMS["w_max"],
        )

        for feat in feats:
            p = feat["properties"]
            cid = str(p["cell_id"])
            lst_v = _finite(p.get("lst_c"))
            ndvi_v = _finite(p.get("ndvi"))
            if lst_v is not None:
                per_cell_lst[cid].append(lst_v)
            if ndvi_v is not None:
                per_cell_ndvi[cid].append(ndvi_v)
            w_rec = w_map[cid]
            if lst_v is not None and w_rec["z_lst"] is not None and w_rec["z_lst"] >= lst_high_z_threshold:
                per_cell_high_lst[cid] += 1
            if lst_v is not None and ndvi_v is not None and not w_rec["flagged"]:
                per_cell_valid_both[cid] += 1
                per_cell_weights[cid].append(float(w_rec["weight"]))
                if w_rec["weight"] >= high_priority_weight:
                    per_cell_high_prio[cid] += 1

    cells: list[dict[str, Any]] = []
    geometries: list[dict[str, Any]] = []
    persistent_heat_count = 0
    persistent_high_lst_count = 0

    for cid in base_ids:
        lst_vals = per_cell_lst[cid]
        ndvi_vals = per_cell_ndvi[cid]
        w_vals = per_cell_weights[cid]
        n_lst = len(lst_vals)
        n_ndvi = len(ndvi_vals)
        n_both = per_cell_valid_both[cid]

        lst_frac = float(n_lst / n_scenes)
        ndvi_frac = float(n_ndvi / n_scenes)
        lst_stats = _summary_stats(lst_vals)
        ndvi_stats = _summary_stats(ndvi_vals)
        w_stats = _summary_stats(w_vals)

        flags: list[str] = []
        lst_c = lst_stats["median"] if n_lst >= effective_min_scenes else None
        if lst_c is None:
            flags.append("lst_insufficient_valid_scenes")
        ndvi_c = ndvi_stats["median"] if n_ndvi >= effective_min_scenes else None
        if ndvi_c is None:
            flags.append("ndvi_insufficient_valid_scenes")

        pop = base_pop_by_id[cid]
        pop_frac = base_pop_frac_by_id[cid]
        if pop is None:
            flags.append("population_missing")
        elif pop_frac is not None and pop_frac < 1.0 - 1e-9:
            flags.append("population_partial")

        hp_ratio = float(per_cell_high_prio[cid] / n_both) if n_both > 0 else None
        hl_ratio = float(per_cell_high_lst[cid] / n_lst) if n_lst > 0 else None

        if n_both >= effective_min_scenes and hp_ratio is not None:
            persistent_hi = bool(hp_ratio >= persistence_ratio_threshold)
            if persistent_hi:
                persistent_heat_count += 1
        else:
            persistent_hi = None

        if n_lst >= effective_min_scenes and hl_ratio is not None:
            persistent_hl = bool(hl_ratio >= persistence_ratio_threshold)
            if persistent_hl:
                persistent_high_lst_count += 1
        else:
            persistent_hl = None

        cells.append(
            {
                "cell_id": cid,
                "lst_c": lst_c,
                "ndvi": ndvi_c,
                "valid_fraction": min(lst_frac, ndvi_frac),
                "lst_valid_fraction": lst_frac,
                "ndvi_valid_fraction": ndvi_frac,
                "population": pop,
                "population_valid_fraction": pop_frac,
                "flags": flags,
                # Multi-date specific fields
                "total_scene_count": n_scenes,
                "valid_scene_count": n_both,
                "valid_lst_scene_count": n_lst,
                "valid_ndvi_scene_count": n_ndvi,
                "lst_median_c": lst_c,
                "lst_mean_c": lst_stats["mean"] if n_lst >= effective_min_scenes else None,
                "lst_std_c": lst_stats["std"] if n_lst >= effective_min_scenes else None,
                "lst_iqr_c": lst_stats["iqr"] if n_lst >= effective_min_scenes else None,
                "lst_min_c": lst_stats["min"] if n_lst >= effective_min_scenes else None,
                "lst_max_c": lst_stats["max"] if n_lst >= effective_min_scenes else None,
                "ndvi_median": ndvi_c,
                "ndvi_std": ndvi_stats["std"] if n_ndvi >= effective_min_scenes else None,
                "ndvi_iqr": ndvi_stats["iqr"] if n_ndvi >= effective_min_scenes else None,
                "high_priority_scene_count": per_cell_high_prio[cid],
                "high_priority_persistence_ratio": hp_ratio,
                "high_lst_scene_count": per_cell_high_lst[cid],
                "high_lst_persistence_ratio": hl_ratio,
                "mean_scene_heat_weight": w_stats["mean"] if n_both >= effective_min_scenes else None,
                "median_scene_heat_weight": w_stats["median"] if n_both >= effective_min_scenes else None,
                "std_scene_heat_weight": w_stats["std"] if n_both >= effective_min_scenes else None,
                "persistent_heat_island": persistent_hi,
                "persistent_high_lst": persistent_hl,
            }
        )
        geometries.append(base_geom_by_id[cid])

    scored = score_cells(cells, weights)
    observation_kind = "SYNTHETIC" if synthetic else "OBSERVED"
    population_kind = "SYNTHETIC" if synthetic else "MODEL_ESTIMATE"
    has_pop = any(c["population"] is not None for c in scored)
    input_kinds = [observation_kind] if not has_pop else sorted({observation_kind, population_kind})
    date_span = f"{min(scene_dates)[:10]}..{max(scene_dates)[:10]}"

    extra_meta = dict(metadata or {})
    extra_limitations = list(extra_meta.pop("limitations", None) or [])
    composite_limitations = [
        *LIMITATIONS,
        "Çok tarihli medyan kompoziti, 2025 yazındaki düşük bulutlu uydu geçişlerinin medyan yüzey sıcaklığı ve NDVI değerlerini özetler; mahalle hava sıcaklığı ölçümü değildir.",
        f"Kalıcı ısı adası (persistent_heat_island), en az {effective_min_scenes} geçerli sahnede gözlenen ve sahnelerin en az %{int(round(persistence_ratio_threshold * 100))}'inde ısı ağırlığı w >= {high_priority_weight} olan hücreleri işaretler.",
        *extra_limitations,
    ]
    # Preserve order while deduplicating
    seen_lim: set[str] = set()
    dedup_limitations = []
    for lim in composite_limitations:
        if lim not in seen_lim:
            seen_lim.add(lim)
            dedup_limitations.append(lim)

    doc: dict[str, Any] = {
        "type": "FeatureCollection",
        "schema_version": SCHEMA_VERSION,
        "generated_at": generated_at or utc_now(),
        "kind": "SYNTHETIC" if synthetic else "SCENARIO",
        "source_kinds": input_kinds,
        "provenance": {
            "method": "multidate_median_composite_on_u1_grid",
            "scene_count": n_scenes,
            "scene_ids": scene_ids,
        },
        "metadata": {
            "scene_id": f"multidate_median_{n_scenes}scenes_{date_span}",
            "scene_date": date_span,
            "sensor": extra_meta.pop("sensor", "Landsat 8/9 OLI/TIRS (Collection 2 Level-2, multi-date median)"),
            "resolution": extra_meta.pop("resolution", first_meta.get("resolution", "30 m (Landsat TIRS 100 m -> 30 m)")),
            "cloud_fraction": float(np.mean(cloud_fractions)) if cloud_fractions else None,
            "format": GRID_FORMAT,
            "crs": "EPSG:4326",
            "metric_crs": first_meta.get("metric_crs", "EPSG:25831"),
            "cell_size_m": float(first_meta.get("cell_size_m", 100.0)),
            "min_valid_fraction": min_valid_fraction,
            "min_valid_scenes": effective_min_scenes,
            "total_scene_count": n_scenes,
            "scene_ids": scene_ids,
            "scene_dates": scene_dates,
            "persistence_definition": {
                "high_priority_weight_threshold": high_priority_weight,
                "persistence_ratio_threshold": persistence_ratio_threshold,
                "lst_high_z_threshold": lst_high_z_threshold,
                "min_valid_scenes": effective_min_scenes,
            },
            "summary": {
                "total_cells": len(scored),
                "valid_lst_cells": sum(c["lst_c"] is not None for c in scored),
                "valid_ndvi_cells": sum(c["ndvi"] is not None for c in scored),
                "valid_both_cells": sum(c["lst_c"] is not None and c["ndvi"] is not None for c in scored),
                "persistent_heat_island_cells": persistent_heat_count,
                "persistent_high_lst_cells": persistent_high_lst_count,
                "lst_median_c_stats": _summary_stats([c["lst_c"] for c in scored if c["lst_c"] is not None]),
                "lst_std_c_stats": _summary_stats([c["lst_std_c"] for c in scored if c["lst_std_c"] is not None]),
                "lst_iqr_c_stats": _summary_stats([c["lst_iqr_c"] for c in scored if c["lst_iqr_c"] is not None]),
                "ndvi_median_stats": _summary_stats([c["ndvi"] for c in scored if c["ndvi"] is not None]),
            },
            "layers": {
                "lst_c": {"kind": observation_kind},
                "ndvi": {"kind": observation_kind},
                "population": {"kind": population_kind, "status": "provided" if has_pop else "MISSING"},
                "priority_score": {"kind": "SCENARIO", "source_kinds": input_kinds},
            },
            "weights": {**DEFAULT_WEIGHTS, **(weights or {})},
            "weights_label": "varsayımsal",
            "population_mass": first_meta.get("population_mass"),
            "limitations": dedup_limitations,
            **extra_meta,
        },
        "features": [
            {
                "type": "Feature",
                "properties": {
                    **p,
                    "kind": "SYNTHETIC" if synthetic else "SCENARIO",
                    "priority_kind": "SCENARIO",
                    "source_kinds": input_kinds,
                },
                "geometry": g,
            }
            for p, g in zip(scored, geometries)
        ],
    }

    # Attach composite heat_weight (U-4 formula) onto each feature for downstream inspection
    comp_weights, comp_weight_meta = compute_heat_cell_weights(
        doc,
        a_lst=DEFAULT_HEAT_WEIGHT_PARAMS["a_lst"],
        b_ndvi=DEFAULT_HEAT_WEIGHT_PARAMS["b_ndvi"],
        w_min=DEFAULT_HEAT_WEIGHT_PARAMS["w_min"],
        w_max=DEFAULT_HEAT_WEIGHT_PARAMS["w_max"],
    )
    for feat in doc["features"]:
        cid = feat["properties"]["cell_id"]
        feat["properties"]["composite_heat_weight"] = comp_weights[cid]["weight"]
        feat["properties"]["composite_heat_flag"] = comp_weights[cid]["flag"]
    doc["metadata"]["composite_weight_metadata"] = comp_weight_meta

    validate_urban_heat_grid(doc)
    return doc


def analyze_multidate_stability(
    scene_plans: list[dict[str, Any]],
    composite_plans: dict[tuple[int, int], dict[str, Any]],
    single_ref_plans: dict[tuple[int, int], dict[str, Any]],
    *,
    candidate_names: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Measure cross-date optimization stability across scenes, composite, and 2025-08-15 reference.

    ``scene_plans`` is a list of per-scene plan summaries, each containing at minimum:
    ``scene_id``, ``scene_date``, ``threshold_min``, ``budget_units``, ``chosen_ids``,
    ``gain_pop_est``, ``composite_ref_heat_gain_units``, ``single_ref_heat_gain_units``.
    """
    names = candidate_names or {}
    grouped: dict[tuple[int, int], list[dict[str, Any]]] = defaultdict(list)
    for row in scene_plans:
        key = (int(row["threshold_min"]), int(row["budget_units"]))
        grouped[key].append(row)

    by_setting: list[dict[str, Any]] = []
    for key in sorted(grouped):
        threshold_min, budget_units = key
        rows = sorted(grouped[key], key=lambda r: (str(r["scene_date"]), str(r["scene_id"])))
        n_scenes = len(rows)
        comp = composite_plans[key]
        sref = single_ref_plans[key]
        comp_ids = list(comp["chosen_ids"])
        sref_ids = list(sref["chosen_ids"])

        # Pairwise Jaccard across all scene pairs
        pair_jaccards: list[float] = []
        min_pair: dict[str, Any] | None = None
        for r1, r2 in combinations(rows, 2):
            j = jaccard_similarity(r1["chosen_ids"], r2["chosen_ids"])
            pair_jaccards.append(j)
            if min_pair is None or j < min_pair["jaccard"]:
                min_pair = {
                    "scene_a": r1["scene_id"],
                    "date_a": r1["scene_date"],
                    "scene_b": r2["scene_id"],
                    "date_b": r2["scene_date"],
                    "jaccard": j,
                }

        # Jaccard vs composite and vs single-date 2025-08-15
        j_vs_comp: list[dict[str, Any]] = []
        j_vs_sref: list[dict[str, Any]] = []
        for r in rows:
            jc = jaccard_similarity(r["chosen_ids"], comp_ids)
            js = jaccard_similarity(r["chosen_ids"], sref_ids)
            j_vs_comp.append({"scene_id": r["scene_id"], "scene_date": r["scene_date"], "jaccard": jc})
            j_vs_sref.append({"scene_id": r["scene_id"], "scene_date": r["scene_date"], "jaccard": js})

        comp_vs_sref_jaccard = jaccard_similarity(comp_ids, sref_ids)

        # Candidate selection frequency and rank consistency
        counts: Counter[str] = Counter()
        ranks: dict[str, list[int]] = defaultdict(list)
        for r in rows:
            for pos, cid in enumerate(r["chosen_ids"], 1):
                counts[cid] += 1
                ranks[cid].append(pos)

        all_seen = sorted(set(counts) | set(comp_ids) | set(sref_ids))
        candidate_stability: list[dict[str, Any]] = []
        for cid in all_seen:
            cnt = counts[cid]
            rate = float(cnt / n_scenes) if n_scenes else 0.0
            if rate >= 0.75:
                tier = "core_consistent"
            elif rate >= 0.40:
                tier = "moderate_consistent"
            elif cnt > 0:
                tier = "scene_sensitive"
            else:
                tier = "composite_or_ref_only"
            candidate_stability.append(
                {
                    "facility_id": cid,
                    "name": names.get(cid),
                    "selection_count": cnt,
                    "total_scenes": n_scenes,
                    "selection_rate": rate,
                    "mean_rank_when_selected": float(np.mean(ranks[cid])) if ranks[cid] else None,
                    "in_composite_plan": cid in comp_ids,
                    "in_single_20250815_plan": cid in sref_ids,
                    "stability_tier": tier,
                }
            )
        candidate_stability.sort(key=lambda c: (-c["selection_rate"], c["mean_rank_when_selected"] or 999.0, c["facility_id"]))

        pop_gains = [float(r["gain_pop_est"]) for r in rows]
        comp_heat_gains = [float(r["composite_ref_heat_gain_units"]) for r in rows]
        sref_heat_gains = [float(r["single_ref_heat_gain_units"]) for r in rows]

        by_setting.append(
            {
                "threshold_min": threshold_min,
                "budget_units": budget_units,
                "scene_count": n_scenes,
                "unique_candidate_sets_count": len({tuple(sorted(r["chosen_ids"])) for r in rows}),
                "pairwise_jaccard": {
                    **_summary_stats(pair_jaccards),
                    "pair_count": len(pair_jaccards),
                    "lowest_pair": min_pair,
                },
                "vs_composite": {
                    **_summary_stats([x["jaccard"] for x in j_vs_comp]),
                    "exact_match_count": sum(1 for r in rows if set(r["chosen_ids"]) == set(comp_ids)),
                    "per_scene": j_vs_comp,
                },
                "vs_single_20250815": {
                    **_summary_stats([x["jaccard"] for x in j_vs_sref]),
                    "exact_match_count": sum(1 for r in rows if set(r["chosen_ids"]) == set(sref_ids)),
                    "per_scene": j_vs_sref,
                },
                "composite_vs_single_20250815": {
                    "jaccard": comp_vs_sref_jaccard,
                    "composite_chosen_ids": comp_ids,
                    "single_20250815_chosen_ids": sref_ids,
                    "common_ids": sorted(set(comp_ids) & set(sref_ids)),
                    "only_in_composite": sorted(set(comp_ids) - set(sref_ids)),
                    "only_in_single_20250815": sorted(set(sref_ids) - set(comp_ids)),
                    "delta_gain_pop_est": float(comp["gain_pop_est"] - sref["gain_pop_est"]),
                    "delta_composite_ref_heat_units": float(
                        comp["composite_ref_heat_gain_units"] - sref["composite_ref_heat_gain_units"]
                    ),
                    "delta_single_ref_heat_units": float(
                        comp["single_ref_heat_gain_units"] - sref["single_ref_heat_gain_units"]
                    ),
                },
                "access_gain_dispersion": {
                    "gain_pop_est": {
                        **_summary_stats(pop_gains),
                        "composite_value": float(comp["gain_pop_est"]),
                        "single_20250815_value": float(sref["gain_pop_est"]),
                    },
                    "composite_ref_heat_gain_units": {
                        **_summary_stats(comp_heat_gains),
                        "composite_value": float(comp["composite_ref_heat_gain_units"]),
                        "single_20250815_value": float(sref["composite_ref_heat_gain_units"]),
                    },
                    "single_ref_heat_gain_units": {
                        **_summary_stats(sref_heat_gains),
                        "composite_value": float(comp["single_ref_heat_gain_units"]),
                        "single_20250815_value": float(sref["single_ref_heat_gain_units"]),
                    },
                },
                "core_consistent_candidates": [
                    c["facility_id"] for c in candidate_stability if c["stability_tier"] == "core_consistent"
                ],
                "candidate_stability": candidate_stability,
            }
        )

    return {
        "schema_version": SCHEMA_VERSION,
        "kind": "SCENARIO",
        "settings_analyzed": len(by_setting),
        "by_setting": by_setting,
    }
