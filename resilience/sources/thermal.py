"""Urban heat island (UHI) and green deficit score per demand cell.

Input ``urban_heat_grid.geojson``: features with ``lst_c`` (satellite land
surface temperature, e.g. Landsat/Sentinel-3), ``ndvi`` (-1..1), optional
``impervious_pct`` and ``elderly_pct`` (share 65+, 0..1 or 0..100). A feature is
matched to a demand cell by its ``cell_id`` property, else by polygon containment
of the cell point.

Score (all components 0..1, weights from config, written to assumptions):
    H_i = norm(max(0, LST_i - LST_median))       heat excess
    G_i = 1 - clip(NDVI_i, 0, 1)                  green deficit
    V_i = norm(pop_i * (1 + beta * elderly_i))    exposure / vulnerability
    S_i = wH*H_i + wG*G_i + wV*V_i
Surface temperature is not air temperature; S is a priority index, not °C.
"""
from __future__ import annotations

from pathlib import Path
from statistics import median
from typing import Any
from math import isfinite

from resilience.schema import read_json

DEFAULT_WEIGHTS = {"w_heat": 0.4, "w_green": 0.3, "w_vuln": 0.3, "beta_elderly": 1.0}


class ThermalDataError(ValueError):
    pass


def _norm(values: dict[str, float]) -> dict[str, float]:
    top = max(values.values(), default=0.0)
    return {k: (v / top if top > 0 else 0.0) for k, v in values.items()}


def _elderly(props: dict[str, Any]) -> float:
    value = props.get("elderly_pct")
    if value is None:
        return 0.0
    value = float(value)
    return value / 100 if value > 1 else value


def load_heat_grid(path: str | Path, city) -> dict[str, dict[str, float]]:
    """Map demand cell_id -> {lst_c, ndvi, elderly, impervious_pct} (cells without data omitted)."""
    fc = read_json(path)
    by_id: dict[str, dict[str, Any]] = {}
    polygons = []
    for i, f in enumerate(fc.get("features", [])):
        p = f.get("properties") or {}
        try:
            rec = {"lst_c": float(p["lst_c"]), "ndvi": float(p["ndvi"]), "elderly": _elderly(p),
                   "impervious_pct": None if p.get("impervious_pct") is None else float(p["impervious_pct"])}
        except (KeyError, TypeError, ValueError) as exc:
            raise ThermalDataError(f"urban_heat_grid feature {i}: lst_c/ndvi missing or invalid ({exc})") from None
        if not isfinite(rec["lst_c"]):
            raise ThermalDataError(f"urban_heat_grid feature {i}: lst_c sonlu sayı olmalı")
        if not -1 <= rec["ndvi"] <= 1:
            raise ThermalDataError(f"urban_heat_grid feature {i}: ndvi outside -1..1")
        if p.get("cell_id") is not None:
            by_id[str(p["cell_id"])] = rec
        elif (f.get("geometry") or {}).get("type") in ("Polygon", "MultiPolygon"):
            polygons.append((f["geometry"], rec))
    out = {}
    cells = city.core_demand()
    for c in cells:
        if c.cell_id in by_id:
            out[c.cell_id] = by_id[c.cell_id]
    if polygons:
        from shapely import STRtree
        from shapely.geometry import Point, shape
        geoms = [shape(g) for g, _ in polygons]
        tree = STRtree(geoms)
        for c in cells:
            if c.cell_id in out:
                continue
            hits = tree.query(Point(c.lon, c.lat), predicate="intersects")
            if len(hits):
                out[c.cell_id] = polygons[int(min(hits))][1]
    if not out:
        raise ThermalDataError(f"{Path(path).name}: no feature matched a core demand cell")
    return out


def heat_priority(city, grid: dict[str, dict[str, float]], params: dict[str, float] | None = None) -> dict[str, Any]:
    """Per-cell H, G, V, S and the assumptions used."""
    p = {**DEFAULT_WEIGHTS, **(params or {})}
    cells = {c.cell_id: c for c in city.core_demand() if c.cell_id in grid}
    lst_med = median(grid[k]["lst_c"] for k in cells)
    H = _norm({k: max(0.0, grid[k]["lst_c"] - lst_med) for k in cells})
    G = {k: 1 - min(max(grid[k]["ndvi"], 0.0), 1.0) for k in cells}
    V = _norm({k: cells[k].pop_est * (1 + p["beta_elderly"] * grid[k]["elderly"]) for k in cells})
    S = {k: round(p["w_heat"] * H[k] + p["w_green"] * G[k] + p["w_vuln"] * V[k], 6) for k in cells}
    missing = sorted(c.cell_id for c in city.core_demand() if c.cell_id not in grid)
    return {
        "kind": "MODEL_ESTIMATE", "params": p, "lst_median_c": round(lst_med, 3),
        "cells": {k: {"H": round(H[k], 6), "G": round(G[k], 6), "V": round(V[k], 6), "S": S[k],
                      "lst_c": grid[k]["lst_c"], "ndvi": grid[k]["ndvi"]} for k in sorted(cells)},
        "missing_cell_ids": missing,
        "assumptions": [
            f"S = {p['w_heat']}*H + {p['w_green']}*G + {p['w_vuln']}*V; H = LST medyan üstü (normalize), "
            f"G = 1 - NDVI (0..1), V = nüfus x (1 + {p['beta_elderly']} x yaşlı oranı) (normalize).",
            "LST uydu yüzey sıcaklığıdır, hava sıcaklığı değildir; S bir öncelik indeksidir, °C değildir.",
            f"Veri olmayan {len(missing)} core hücre skor dışında kaldı.",
        ],
    }


def vulnerability_weights(priority: dict[str, Any] | None, component: str = "S") -> dict[str, float] | None:
    """cell_id -> 0..1 vulnerability from a heat_priority result (None if no data)."""
    if not priority:
        return None
    return {k: v[component] for k, v in priority["cells"].items()}
