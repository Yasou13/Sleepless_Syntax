"""AOI geometrisi, projeksiyon ve ağa snap (sahibi: kişi 1).

Mesafe, alan ve snap hesapları her zaman metrik CRS'te (varsayılan EPSG:25830) yapılır;
dışa aktarım EPSG:4326'dır.
"""
from __future__ import annotations

import math
from typing import Any, Iterable, Sequence

import networkx as nx
import numpy as np
from pyproj import Transformer
import shapely
from shapely import STRtree, points
from shapely.geometry import Polygon, box, shape

from resilience.schema import CRS_EXPORT, NETWORKS, ContractError, DemandCell, Facility

DEFAULT_METRIC_CRS = "EPSG:25830"


def transformer(src: str, dst: str) -> Transformer:
    return Transformer.from_crs(src, dst, always_xy=True)


def check_lonlat_bbox(bbox: Sequence[float]) -> list[float]:
    """[west, south, east, north] derece mi? Metrik koordinat verilirse net hata."""
    if len(bbox) != 4:
        raise ContractError(f"bbox 4 sayı olmalı: {bbox}")
    w, s, e, n = (float(v) for v in bbox)
    if not all(math.isfinite(v) for v in (w, s, e, n)):
        raise ContractError(f"bbox sonlu olmalı: {bbox}")
    if not (-180 <= w < e <= 180 and -90 <= s < n <= 90):
        raise ContractError(
            f"bbox EPSG:4326 derece [west, south, east, north] olmalı: {bbox} "
            "(metrik koordinat mı verildi?)")
    return [w, s, e, n]


def core_polygon(cfg: dict[str, Any]):
    """Core AOI, EPSG:4326; varsa kaynak poligonu, yoksa konfigürasyon bbox'ı."""
    if cfg.get("core_bbox") is None:
        raise ContractError("Onaylı çekirdek AOI (core_bbox) eksik; nüfus ve yol verisi kapsamı tanımsız.")
    bounds = check_lonlat_bbox(cfg["core_bbox"])
    if cfg.get("core_geometry") is None:
        return box(*bounds)
    geom = shape(cfg["core_geometry"])
    if (geom.geom_type not in {"Polygon", "MultiPolygon"} or geom.is_empty or not geom.is_valid
            or not all(math.isclose(a, b, abs_tol=1e-7) for a, b in zip(geom.bounds, bounds))):
        raise ContractError("core_geometry geçerli, core_bbox ile uyumlu Polygon/MultiPolygon olmalı")
    return geom


def _reproject(geom: Any, src: str, dst: str) -> Any:
    tr = transformer(src, dst)
    return shapely.transform(geom, lambda c: np.column_stack(tr.transform(c[:, 0], c[:, 1])))


def to_metric(geom: Any, metric_crs: str = DEFAULT_METRIC_CRS) -> Any:
    return _reproject(geom, CRS_EXPORT, metric_crs)


def to_lonlat(geom: Any, metric_crs: str = DEFAULT_METRIC_CRS) -> Any:
    return _reproject(geom, metric_crs, CRS_EXPORT)


def buffered_polygons(cfg: dict[str, Any]) -> tuple[Polygon, Polygon]:
    """(buffered_metric, buffered_lonlat). Buffer metrik CRS'te, köşeler korunur (mitre)."""
    mcrs = cfg.get("metric_crs", DEFAULT_METRIC_CRS)
    core_m = to_metric(core_polygon(cfg), mcrs)
    buf_m = core_m.buffer(float(cfg.get("buffer_m", 0.0)), join_style="mitre")
    return buf_m, to_lonlat(buf_m, mcrs)


# --------------------------------------------------------------------------- #
# Snap
# --------------------------------------------------------------------------- #
SnapResult = tuple[str | None, float | None, str]


def snap_points(points_xy_4326: Sequence[tuple[float, float] | None], G: nx.MultiDiGraph,
                max_dist_m: float, metric_crs: str = DEFAULT_METRIC_CRS) -> list[SnapResult]:
    """Her (lon, lat) için en yakın düğüm. Dönen: (node_id|None, dist_m|None, status).

    snapped: dist <= max_dist_m. too_far: en yakın düğüm limit dışında (dist döner, node yok).
    unmapped: graf boş ya da konum yok/geçersiz. Eşit uzaklıkta en küçük node_id seçilir.
    """
    n = len(points_xy_4326)
    out: list[SnapResult] = [(None, None, "unmapped")] * n
    if G.number_of_nodes() == 0 or n == 0:
        return out
    tr = transformer(CRS_EXPORT, metric_crs)
    node_ids = sorted(G.nodes, key=str)
    nx_, ny_ = tr.transform([G.nodes[v]["x"] for v in node_ids], [G.nodes[v]["y"] for v in node_ids])
    tree = STRtree(points(np.column_stack([nx_, ny_])))

    valid = [i for i, p in enumerate(points_xy_4326)
             if p is not None and all(isinstance(c, (int, float)) and math.isfinite(c) for c in p)]
    if not valid:
        return out
    px, py = tr.transform([points_xy_4326[i][0] for i in valid], [points_xy_4326[i][1] for i in valid])
    qgeoms = points(np.column_stack([px, py]))
    (qi, ti), dist = tree.query_nearest(qgeoms, return_distance=True, all_matches=True)
    best: dict[int, tuple[float, str]] = {}
    for q, t, d in zip(qi.tolist(), ti.tolist(), dist.tolist()):
        cand = (float(d), str(node_ids[t]))
        if q not in best or cand < best[q]:
            best[q] = cand
    for q, i in enumerate(valid):
        if q not in best or not math.isfinite(best[q][0]):
            continue
        d, node = best[q]
        out[i] = (node, d, "snapped") if d <= max_dist_m else (None, d, "too_far")
    return out


def snap_demand(cells: list[DemandCell], graphs: dict[str, nx.MultiDiGraph],
                max_dist_m: dict[str, float], metric_crs: str = DEFAULT_METRIC_CRS) -> dict[str, Any]:
    """Demand hücrelerini drive ve walk ağına ayrı ayrı snap eder (yerinde). İstatistik döner."""
    stats: dict[str, Any] = {}
    pts = [(c.lon, c.lat) for c in cells]
    for net in NETWORKS:
        res = snap_points(pts, graphs[net], float(max_dist_m[net]), metric_crs)
        for c, (node, d, status) in zip(cells, res):
            if net == "drive":
                c.drive_node_id = node
            else:
                c.walk_node_id = node
            c.snap_status[net] = status
            c.snap_distance_m[net] = None if d is None else round(d, 2)
        stats[net] = _snap_stats(cells, net)
    return stats


def _snap_stats(cells: Iterable[DemandCell], net: str) -> dict[str, Any]:
    core = [c for c in cells if c.in_core]
    by = {s: 0.0 for s in ("snapped", "too_far", "unmapped")}
    cnt = {s: 0 for s in by}
    for c in core:
        by[c.snap_status[net]] += c.pop_est
        cnt[c.snap_status[net]] += 1
    total = sum(c.pop_est for c in core)
    return {"core_total_pop": total, "pop": by, "cells": cnt,
            "conserved": math.isclose(total, sum(by.values()), rel_tol=1e-9, abs_tol=1e-6)}


def snap_facilities(facs: list[Facility], graphs: dict[str, nx.MultiDiGraph],
                    max_dist_m: dict[str, float], metric_crs: str = DEFAULT_METRIC_CRS) -> dict[str, Any]:
    stats: dict[str, Any] = {}
    pts = [(f.lon, f.lat) for f in facs]
    for net in NETWORKS:
        res = snap_points(pts, graphs[net], float(max_dist_m[net]), metric_crs)
        counts = {"snapped": 0, "too_far": 0, "unmapped": 0}
        for f, (node, _d, status) in zip(facs, res):
            if net == "drive":
                f.drive_node_id = node
            else:
                f.walk_node_id = node
            counts[status] += 1
        stats[net] = counts
    return stats
