"""Population-free satellite heat/vegetation demand weights (U-4).

Computes per-grid-cell heat weights from U-1 ``urban_heat_grid.geojson`` using ONLY
``lst_c`` and ``ndvi`` (never ``priority_score`` or ``population`` so population is
never double-counted):

    w_cell = clip(1.0 + a_lst * z(LST) + b_ndvi * (-z(NDVI)), w_min, w_max)

Each core demand cell's centroid is matched to its containing heat grid cell, yielding
demand-cell weights passed into ``resilience.optimize.plan()`` (which multiplies
``pop_est * w_cell`` per demand cell and aggregates onto walk nodes). Masked/null
or unmatched demand cells receive neutral weight 1.0 with an explicit flag.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from shapely import STRtree
from shapely.geometry import Point, shape

from resilience.sources.urban_heat_grid import GRID_FORMAT

DEFAULT_HEAT_WEIGHT_PARAMS = {
    "a_lst": 0.5,
    "b_ndvi": 0.5,
    "w_min": 1.0,
    "w_max": 2.0,
    "params_assumed": True,
}
WEIGHTED_METRIC_LABEL = "ısı ağırlıklı kapsama (SCENARIO, birimsiz)"
UI_SUMMARY_TEXT = "yüzey ısısı ve yeşillik eksikliği yüksek alanlara öncelik veren senaryo"


def _z_scores(values: list[float | None]) -> list[float | None]:
    valid = np.array([v for v in values if v is not None], dtype=float)
    if not len(valid):
        return [None] * len(values)
    scale = float(np.max(np.abs(valid))) or 1.0
    scaled = valid / scale
    mean = float(scaled.mean())
    std = float(scaled.std())
    if float(np.ptp(scaled)) <= 1e-10:
        std = 0.0
    return [None if v is None else ((v / scale - mean) / std if std > 0 else 0.0) for v in values]


def _validate_params(a_lst: float, b_ndvi: float, w_min: float, w_max: float) -> tuple[float, float, float, float]:
    vals = (a_lst, b_ndvi, w_min, w_max)
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in vals):
        raise ValueError("a_lst, b_ndvi, w_min, w_max sonlu sayılar olmalı")
    a_lst, b_ndvi, w_min, w_max = float(a_lst), float(b_ndvi), float(w_min), float(w_max)
    if a_lst < 0 or b_ndvi < 0:
        raise ValueError("a_lst ve b_ndvi negatif olamaz")
    if w_min <= 0 or w_max < w_min:
        raise ValueError("w_min > 0 ve w_max >= w_min olmalı")
    return a_lst, b_ndvi, w_min, w_max


def compute_heat_cell_weights(
    grid_doc: dict[str, Any],
    *,
    a_lst: float = 0.5,
    b_ndvi: float = 0.5,
    w_min: float = 1.0,
    w_max: float = 2.0,
    params_assumed: bool = True,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """Compute population-free weights per U-1 heat grid cell from LST and NDVI only."""
    a_lst, b_ndvi, w_min, w_max = _validate_params(a_lst, b_ndvi, w_min, w_max)
    meta = grid_doc.get("metadata") or {}
    if meta.get("format") != GRID_FORMAT:
        raise ValueError(f"U-4 ağırlıklandırma yalnız {GRID_FORMAT!r} biçimini destekler")

    features = grid_doc.get("features") or []
    lst_vals: list[float | None] = []
    ndvi_vals: list[float | None] = []
    cell_ids: list[str] = []
    for feat in features:
        p = feat.get("properties") or {}
        cid = str(p["cell_id"])
        cell_ids.append(cid)
        lst_v = p.get("lst_c")
        ndvi_v = p.get("ndvi")
        lst_vals.append(float(lst_v) if isinstance(lst_v, (int, float)) and not isinstance(lst_v, bool) and math.isfinite(lst_v) else None)
        ndvi_vals.append(float(ndvi_v) if isinstance(ndvi_v, (int, float)) and not isinstance(ndvi_v, bool) and math.isfinite(ndvi_v) else None)

    z_lst = _z_scores(lst_vals)
    z_ndvi = _z_scores(ndvi_vals)

    grid_weights: dict[str, dict[str, Any]] = {}
    masked_count = 0
    computed_weights: list[float] = []
    for cid, l_raw, n_raw, zl, zn in zip(cell_ids, lst_vals, ndvi_vals, z_lst, z_ndvi):
        missing_lst = a_lst > 0 and zl is None
        missing_ndvi = b_ndvi > 0 and zn is None
        if missing_lst or missing_ndvi:
            w = 1.0
            flagged = True
            flag = "heat_grid_masked_or_null"
            masked_count += 1
        else:
            raw = 1.0 + (a_lst * zl if a_lst > 0 and zl is not None else 0.0) + (
                b_ndvi * (-zn) if b_ndvi > 0 and zn is not None else 0.0
            )
            w = float(min(max(raw, w_min), w_max))
            flagged = False
            flag = None
            computed_weights.append(w)
        grid_weights[cid] = {
            "cell_id": cid,
            "lst_c": l_raw,
            "ndvi": n_raw,
            "z_lst": zl,
            "z_ndvi": zn,
            "weight": w,
            "flagged": flagged,
            "flag": flag,
        }

    obs_kind = "SYNTHETIC" if grid_doc.get("kind") == "SYNTHETIC" else "OBSERVED"
    weight_meta = {
        "kind": "SCENARIO",
        "source_kinds": sorted({obs_kind, "SCENARIO"}),
        "formula": "w_cell = clip(1.0 + a_lst * z(LST) + b_ndvi * (-z(NDVI)), w_min, w_max)",
        "population_excluded_from_weight": True,
        "params": {"a_lst": a_lst, "b_ndvi": b_ndvi, "w_min": w_min, "w_max": w_max},
        "params_label": "varsayımsal" if params_assumed else "kullanıcı tanımlı",
        "scene_id": meta.get("scene_id"),
        "scene_date": meta.get("scene_date"),
        "sensor": meta.get("sensor"),
        "resolution": meta.get("resolution"),
        "cloud_cover_pct": meta.get("cloud_cover_pct"),
        "grid_cells": len(cell_ids),
        "lst_valid_cells": sum(v is not None for v in lst_vals),
        "ndvi_valid_cells": sum(v is not None for v in ndvi_vals),
        "masked_grid_cells": masked_count,
        "weight_min_actual": round(min(computed_weights), 6) if computed_weights else 1.0,
        "weight_max_actual": round(max(computed_weights), 6) if computed_weights else 1.0,
        "weight_mean_actual": round(float(np.mean(computed_weights)), 6) if computed_weights else 1.0,
        "weighted_metric_label": WEIGHTED_METRIC_LABEL,
        "ui_summary": UI_SUMMARY_TEXT,
    }
    return grid_weights, weight_meta


def map_demand_to_heat_weights(
    city,
    grid_doc: dict[str, Any],
    *,
    a_lst: float = 0.5,
    b_ndvi: float = 0.5,
    w_min: float = 1.0,
    w_max: float = 2.0,
    params_assumed: bool = True,
) -> dict[str, Any]:
    """Match each core demand cell centroid to its heat grid cell; return demand_weights & report."""
    grid_weights, weight_meta = compute_heat_cell_weights(
        grid_doc, a_lst=a_lst, b_ndvi=b_ndvi, w_min=w_min, w_max=w_max, params_assumed=params_assumed
    )
    features = grid_doc.get("features") or []
    geoms = [shape(f["geometry"]) for f in features]
    grid_ids = [str(f["properties"]["cell_id"]) for f in features]
    tree = STRtree(geoms) if geoms else None

    demand_weights: list[dict[str, Any]] = []
    cell_details: dict[str, dict[str, Any]] = {}
    core_cells = city.core_demand()
    core_total_pop = math.fsum(c.pop_est for c in core_cells)
    weighted_total_pop = 0.0
    flagged_cells = 0
    flagged_pop = 0.0
    flag_counts = {"heat_grid_masked_or_null": 0, "outside_heat_grid": 0}
    flag_pops = {"heat_grid_masked_or_null": 0.0, "outside_heat_grid": 0.0}

    for cell in core_cells:
        pt = Point(cell.lon, cell.lat)
        matched_id = None
        if tree is not None:
            hits = tree.query(pt, predicate="covered_by")
            if len(hits):
                matched_id = min(grid_ids[int(idx)] for idx in hits)
        if matched_id is None:
            w = 1.0
            flagged = True
            flag = "outside_heat_grid"
        else:
            rec = grid_weights[matched_id]
            w = rec["weight"]
            flagged = rec["flagged"]
            flag = rec["flag"]
        if flagged and flag is not None:
            flagged_cells += 1
            flagged_pop += cell.pop_est
            flag_counts[flag] += 1
            flag_pops[flag] += cell.pop_est
        w_pop = cell.pop_est * w
        weighted_total_pop += w_pop
        demand_weights.append({"cell_id": cell.cell_id, "weight": w})
        cell_details[cell.cell_id] = {
            "uhi_cell_id": matched_id,
            "weight": w,
            "pop_est": cell.pop_est,
            "weighted_pop_est": w_pop,
            "flagged": flagged,
            "flag": flag,
        }

    total_cells = len(core_cells)
    return {
        "kind": "SCENARIO",
        "demand_weights": demand_weights,
        "cell_details": cell_details,
        "metadata": {
            **weight_meta,
            "core_demand_cells": total_cells,
            "core_total_pop": core_total_pop,
            "weighted_total_pop_est": weighted_total_pop,
            "flagged_demand_cells": flagged_cells,
            "flagged_pop_est": flagged_pop,
            "flagged_demand_fraction": flagged_cells / total_cells if total_cells else 0.0,
            "flagged_pop_fraction": flagged_pop / core_total_pop if core_total_pop else 0.0,
            "flags_breakdown": {
                k: {"cells": flag_counts[k], "pop_est": flag_pops[k]} for k in sorted(flag_counts)
            },
        },
    }
