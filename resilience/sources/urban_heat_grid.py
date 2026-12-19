"""Offline, area-weighted raster preparation and U-1 inspection grid."""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import shapely
from pyproj import CRS
from rasterio import Affine
from shapely.geometry import box, mapping, shape
from shapely.ops import unary_union

from resilience.geo.preprocess import transformer
from resilience.schema import SCHEMA_VERSION, dumps_strict, read_json
from resilience.sources.manifest import sha256_file, utc_now


GRID_FORMAT = "urban_heat_grid_u1"
DEFAULT_WEIGHTS = {"w_lst": 0.4, "w_ndvi": 0.3, "w_pop": 0.3}
MAX_BYTES = 5 * 1024 * 1024
LIMITATIONS = [
    "LST, uydu geçiş saatindeki yüzey sıcaklığıdır, hava sıcaklığı değildir",
    "sahne tarihi 14-16 Ağustos 2025 olay gününü temsil etmez",
    "LST ve NDVI uydu ölçümlerinden geri çıkarılan ürünlerdir; mahalle hava sıcaklığı ölçümü yapılmaz.",
    "Öncelikli inceleme alanı skoru boyutsuz bir senaryodur; fiziksel müdahale veya sıcaklık düşüşü hesaplanmaz.",
]


def mask_pixels(values, *, cloud_mask=None, nodata=None) -> np.ma.MaskedArray:
    """Mask True (cloud), explicit NoData, existing mask and nonfinite values."""
    result = np.ma.masked_invalid(np.ma.array(values, dtype=float, copy=True))
    if nodata is not None:
        result = np.ma.masked_where(result.data == nodata, result)
    if cloud_mask is not None:
        cloud = np.ma.asarray(cloud_mask)
        if cloud.shape != result.shape or cloud.dtype.kind != "b":
            raise ValueError("cloud_mask aynı boyutta bool dizisi olmalı")
        result = np.ma.masked_where(np.ma.filled(cloud, True), result)
    return result


def apply_scale_offset(values, *, scale: float, offset: float) -> np.ma.MaskedArray:
    """Physical product calibration; masking is preserved."""
    if not math.isfinite(scale) or not math.isfinite(offset):
        raise ValueError("scale ve offset sonlu olmalı")
    with np.errstate(over="ignore", invalid="ignore"):
        return mask_pixels(mask_pixels(values) * scale + offset)


def kelvin_to_celsius(values) -> np.ma.MaskedArray:
    return apply_scale_offset(values, scale=1.0, offset=-273.15)


def compute_ndvi(nir, red) -> np.ma.MaskedArray:
    """(NIR − RED)/(NIR + RED); missing, zero denominator and invalid range are masked."""
    nir, red = mask_pixels(nir), mask_pixels(red)
    if nir.shape != red.shape:
        raise ValueError("NIR ve RED aynı grid boyutunda olmalı")
    with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
        value = np.ma.divide(nir - red, nir + red)
    value = mask_pixels(value)
    return np.ma.masked_where((value.data < -1) | (value.data > 1), value)


@dataclass(frozen=True)
class RasterBand:
    """Single-band array with its pixel-corner affine and geographic CRS."""

    values: Any
    transform: Affine
    crs: str


def read_raster(path: str | Path) -> RasterBand:
    """Local raster only. Rasterio's mask, including NoData, is preserved."""
    import rasterio

    with rasterio.open(path) as src:
        if src.crs is None:
            raise ValueError(f"{path}: raster CRS eksik")
        return RasterBand(src.read(1, masked=True), src.transform, src.crs.to_string())


def _project(geometry, source_crs: str, target_crs: str):
    if source_crs == target_crs:
        return geometry
    tr = transformer(source_crs, target_crs)
    return shapely.transform(geometry, lambda xy: np.column_stack(tr.transform(xy[:, 0], xy[:, 1])))


def _polygon(geometry):
    if geometry.geom_type in {"Polygon", "MultiPolygon"}:
        return geometry
    return unary_union([g for g in shapely.get_parts(geometry) if g.geom_type in {"Polygon", "MultiPolygon"}])


class _RasterCoverage:
    """Projected footprints of pixels intersecting the AOI, with masked values."""

    def __init__(self, band: RasterBand, aoi, metric_crs: str, *, population: bool = False):
        values = mask_pixels(band.values)
        affine = band.transform
        if values.ndim != 2 or not isinstance(affine, Affine) or not all(map(math.isfinite, affine[:6])) or affine.determinant == 0:
            raise ValueError("Geçerli 2B raster ve afin dönüşüm gerekli")
        source_bounds = _project(aoi, metric_crs, band.crs).bounds
        left, bottom, right, top = source_bounds
        corners = [(~affine) @ (x, y) for x in (left, right) for y in (bottom, top)]
        c0 = max(0, math.floor(min(c for c, _ in corners)) - 1)
        c1 = min(values.shape[1], math.ceil(max(c for c, _ in corners)) + 1)
        r0 = max(0, math.floor(min(r for _, r in corners)) - 1)
        r1 = min(values.shape[0], math.ceil(max(r for _, r in corners)) + 1)
        rows, cols = np.meshgrid(np.arange(r0, r1), np.arange(c0, c1), indexing="ij")
        rows, cols = rows.ravel(), cols.ravel()
        # Project complete pixel footprints so both physical means and people/pixel
        # mass use area intersections, even when input resolutions differ.
        x = cols[:, None] + np.array([0, 1, 1, 0])
        y = rows[:, None] + np.array([0, 0, 1, 1])
        coords = np.stack([affine.a * x + affine.b * y + affine.c,
                           affine.d * x + affine.e * y + affine.f], axis=-1)
        geoms = _project(shapely.polygons(coords), band.crs, metric_crs)
        areas = shapely.area(geoms)
        keep = (areas > 0) & shapely.intersects(geoms, aoi)
        self.geoms, self.areas = geoms[keep], areas[keep]
        self.values = values[rows[keep], cols[keep]]
        if population:
            self.values = np.ma.masked_where(self.values.data < 0, self.values)
        self.tree = shapely.STRtree(self.geoms)

    def aggregate(self, cell, *, population: bool = False) -> tuple[float | None, float]:
        hits = self.tree.query(cell, predicate="intersects")
        hits = hits[~np.ma.getmaskarray(self.values)[hits]]
        areas = shapely.area(shapely.intersection(self.geoms[hits], cell))
        covered = float(areas.sum())
        fraction = min(1.0, max(0.0, covered / cell.area))
        if covered == 0:
            return None, fraction
        weights = areas / self.areas[hits] if population else areas / covered
        result = float(np.dot(self.values.data[hits], weights))
        if not math.isfinite(result):
            raise ValueError("Raster agregasyonu sonlu değil")
        return result, fraction


def _z_scores(values: list[float | None]) -> list[float | None]:
    if any(x is not None and (isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x))
           for x in values):
        raise ValueError("z-skor girdileri sonlu sayı veya null olmalı")
    valid = np.array([x for x in values if x is not None], dtype=float)
    if not len(valid):
        return [None] * len(values)
    scale = float(np.max(np.abs(valid))) or 1.0
    scaled = valid / scale
    mean, std = float(scaled.mean()), float(scaled.std())
    # Geometric aggregation of a constant raster can differ at machine precision.
    if float(np.ptp(scaled)) <= 1e-10:
        std = 0.0
    return [None if x is None else (x / scale - mean) / std if std > 0 else 0.0 for x in values]


def score_cells(cells: list[dict], weights: dict[str, float] | None = None) -> list[dict]:
    """Independent core z-scores; absent population removes that term for all cells.

    A cell with missing LST/NDVI or missing population in a supplied population
    layer gets no priority/rank. Constant valid components have z=0.
    """
    weights = {**DEFAULT_WEIGHTS, **(weights or {})}
    if set(weights) != set(DEFAULT_WEIGHTS) or any(
        isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0
        for v in weights.values()
    ) or not any(weights.values()):
        raise ValueError("w_lst, w_ndvi, w_pop sonlu, negatif olmayan ve toplamı pozitif olmalı")
    scored = [{**cell, "flags": list(cell.get("flags", []))} for cell in cells]
    z_lst = _z_scores([p["lst_c"] for p in scored])
    z_ndvi = _z_scores([p["ndvi"] for p in scored])
    z_pop = _z_scores([p["population"] for p in scored])
    use_pop = weights["w_pop"] > 0 and any(z is not None for z in z_pop)
    for p, h, g, n in zip(scored, z_lst, z_ndvi, z_pop):
        p["rank"] = None
        if h is None or g is None or (use_pop and n is None):
            p["priority_score"] = None
            p["flags"].append("priority_unavailable")
        else:
            p["priority_score"] = weights["w_lst"] * h - weights["w_ndvi"] * g + (weights["w_pop"] * n if use_pop else 0.0)
    ranked = sorted((p for p in scored if p["priority_score"] is not None),
                    key=lambda p: (-p["priority_score"], p["cell_id"]))
    for rank, p in enumerate(ranked, 1):
        p["rank"] = rank
    return scored


def build_urban_heat_grid(lst: RasterBand, ndvi: RasterBand, core_aoi, *,
                          population: RasterBand | None = None, metric_crs: str = "EPSG:25831",
                          cell_size_m: float = 100.0, min_valid_fraction: float = 0.7,
                          weights: dict[str, float] | None = None, weights_assumed: bool = True,
                          metadata: dict, synthetic: bool = False, generated_at: str | None = None) -> dict:
    """Generate a clipped metric grid, exported as GeoJSON EPSG:4326."""
    if not math.isfinite(cell_size_m) or cell_size_m <= 0 or not 0 <= min_valid_fraction <= 1:
        raise ValueError("cell_size_m > 0 ve valid_fraction eşiği 0..1 olmalı")
    projected = CRS.from_user_input(metric_crs)
    if not projected.is_projected or any(axis.unit_conversion_factor != 1 for axis in projected.axis_info):
        raise ValueError("Hesap CRS'i metre birimli projeksiyon olmalı")
    if core_aoi.geom_type not in {"Polygon", "MultiPolygon"} or core_aoi.is_empty or not core_aoi.is_valid:
        raise ValueError("Geçerli, boş olmayan çekirdek AOI poligonu gerekli")
    aoi = _project(core_aoi, "EPSG:4326", metric_crs)
    lst_src = _RasterCoverage(lst, aoi, metric_crs)
    green_values = mask_pixels(ndvi.values)
    green_values = np.ma.masked_where((green_values.data < -1) | (green_values.data > 1), green_values)
    ndvi_src = _RasterCoverage(RasterBand(green_values, ndvi.transform, ndvi.crs), aoi, metric_crs)
    pop_src = _RasterCoverage(population, aoi, metric_crs, population=True) if population is not None else None
    w, s, e, n = aoi.bounds
    cells, geometries = [], []
    min_area = max(1e-6, cell_size_m ** 2 * 1e-10)
    for i in range(math.floor(w / cell_size_m), math.ceil(e / cell_size_m)):
        for j in range(math.floor(s / cell_size_m), math.ceil(n / cell_size_m)):
            cell = _polygon(aoi.intersection(box(i * cell_size_m, j * cell_size_m,
                                                 (i + 1) * cell_size_m, (j + 1) * cell_size_m)))
            if cell.is_empty or cell.area <= min_area:
                continue
            heat, lst_fraction = lst_src.aggregate(cell)
            green, ndvi_fraction = ndvi_src.aggregate(cell)
            flags = []
            if heat is None or lst_fraction + 1e-9 < min_valid_fraction:
                heat = None
                flags.append("lst_insufficient_valid_fraction")
            if green is None or ndvi_fraction + 1e-9 < min_valid_fraction:
                green = None
                flags.append("ndvi_insufficient_valid_fraction")
            pop, pop_fraction = pop_src.aggregate(cell, population=True) if pop_src is not None else (None, None)
            if pop is None:
                flags.append("population_missing")
            elif pop_fraction < 1 - 1e-9:
                flags.append("population_partial")
            cells.append({"cell_id": f"uhi_{i}_{j}", "lst_c": heat, "ndvi": green,
                          "valid_fraction": min(lst_fraction, ndvi_fraction),
                          "lst_valid_fraction": lst_fraction, "ndvi_valid_fraction": ndvi_fraction,
                          "population": pop, "population_valid_fraction": pop_fraction, "flags": flags})
            geometries.append(mapping(_project(cell, metric_crs, "EPSG:4326")))
    scored = score_cells(cells, weights)
    expected_pop = pop_src.aggregate(aoi, population=True)[0] if pop_src is not None else None
    grid_pop = math.fsum(p["population"] for p in scored if p["population"] is not None) if expected_pop is not None else None
    if expected_pop is not None and not math.isclose(expected_pop, grid_pop, rel_tol=1e-8, abs_tol=1e-6):
        raise ValueError(f"AOI nüfus kütlesi korunmadı: {expected_pop} / {grid_pop}")
    observation_kind = "SYNTHETIC" if synthetic else "OBSERVED"
    population_kind = "SYNTHETIC" if synthetic else "MODEL_ESTIMATE"
    input_kinds = [observation_kind] if population is None else sorted({observation_kind, population_kind})
    doc = {"type": "FeatureCollection", "schema_version": SCHEMA_VERSION,
           "generated_at": generated_at or utc_now(), "kind": "SYNTHETIC" if synthetic else "SCENARIO",
           "source_kinds": input_kinds, "provenance": {"method": "area_weighted_pixel_intersections"},
           "metadata": {**metadata, "format": GRID_FORMAT, "crs": "EPSG:4326", "metric_crs": metric_crs,
                        "cell_size_m": cell_size_m, "min_valid_fraction": min_valid_fraction,
                        "valid_fraction_definition": "min(LST, NDVI) geçerli alan oranı; AOI içindeki hücre alanı payda.",
                        "numeric_area_tolerance_m2": min_area,
                        "layers": {"lst_c": {"kind": observation_kind}, "ndvi": {"kind": observation_kind},
                                   "population": {"kind": population_kind, "status": "MISSING" if population is None else "provided"},
                                   "priority_score": {"kind": "SCENARIO", "source_kinds": input_kinds}},
                        "weights": {**DEFAULT_WEIGHTS, **(weights or {})},
                        "weights_label": "varsayımsal" if weights_assumed or set(weights or {}) != set(DEFAULT_WEIGHTS)
                        else "kullanıcı tanımlı",
                        "population_mass": {"source_core_pop_est": expected_pop, "grid_core_pop_est": grid_pop,
                                            "conserved": None if expected_pop is None else True},
                        "limitations": [*LIMITATIONS, *(metadata.get("limitations") or []),
                                        "Nüfus kişi/piksel alan oranıyla paylaştırılır. Kısmi nüfus bilinen alt toplamdır.",
                                        "Nüfus tamamen eksikse nüfus terimi bütün hücrelerde kullanılmaz."]},
           "features": [{"type": "Feature", "properties": {**p, "kind": "SYNTHETIC" if synthetic else "SCENARIO",
                                                            "priority_kind": "SCENARIO", "source_kinds": input_kinds},
                         "geometry": g} for p, g in zip(scored, geometries)]}
    validate_urban_heat_grid(doc, core_aoi=core_aoi)
    return doc


def validate_urban_heat_grid(doc: dict, *, core_aoi=None, max_bytes: int = MAX_BYTES) -> dict:
    """Check U-1 contract, geometry, ranks, and serialized byte limit."""
    byte_size = len((dumps_strict(doc) + "\n").encode("utf-8"))
    meta = doc.get("metadata") or {}
    if (doc.get("type") != "FeatureCollection" or doc.get("schema_version") != SCHEMA_VERSION
            or meta.get("format") != GRID_FORMAT or meta.get("crs") != "EPSG:4326"):
        raise ValueError("U-1 FeatureCollection v2, EPSG:4326 gerekli")
    if not all(key in meta for key in ("scene_date", "sensor", "resolution", "cloud_fraction", "limitations",
                                       "metric_crs", "cell_size_m", "min_valid_fraction", "weights", "weights_label", "layers")):
        raise ValueError("U-1 sahne, sensör, çözünürlük, bulut veya skor metadata alanı eksik")
    if any(not meta[key] for key in ("scene_date", "sensor", "resolution")):
        raise ValueError("Sahne tarihi, sensör ve çözünürlük belirtilmeli")
    if not isinstance(meta["limitations"], list) or not all(note in meta["limitations"] for note in LIMITATIONS[:2]):
        raise ValueError("LST ve olay tarihi sınırlamaları eksik")
    if doc.get("kind") not in {"SCENARIO", "SYNTHETIC"}:
        raise ValueError("Grid kind SCENARIO veya SYNTHETIC olmalı")
    cloud = meta["cloud_fraction"]
    if cloud is not None and (isinstance(cloud, bool) or not isinstance(cloud, (int, float)) or not 0 <= cloud <= 1):
        raise ValueError("cloud_fraction 0..1 veya null olmalı")
    observation_kind = "SYNTHETIC" if doc["kind"] == "SYNTHETIC" else "OBSERVED"
    if (meta["layers"]["lst_c"]["kind"] != observation_kind or meta["layers"]["ndvi"]["kind"] != observation_kind
            or meta["layers"]["priority_score"]["kind"] != "SCENARIO"):
        raise ValueError("LST/NDVI veya öncelik skoru türü geçersiz")
    threshold = meta["min_valid_fraction"]
    if not isinstance(threshold, (int, float)) or isinstance(threshold, bool) or not 0 <= threshold <= 1:
        raise ValueError("Geçerli piksel oranı eşiği 0..1 olmalı")
    metric_crs = CRS.from_user_input(meta["metric_crs"])
    if (not metric_crs.is_projected or any(axis.unit_conversion_factor != 1 for axis in metric_crs.axis_info)
            or not isinstance(meta["cell_size_m"], (int, float)) or meta["cell_size_m"] <= 0):
        raise ValueError("Metre birimli hesap CRS'i ve pozitif hücre boyutu gerekli")
    if not isinstance(doc.get("features"), list):
        raise ValueError("features listesi gerekli")
    ids, geoms, ranked = set(), [], []
    for f in doc["features"]:
        p, geom = f["properties"], shape(f["geometry"])
        if f.get("type") != "Feature" or not isinstance(p.get("cell_id"), str) or not p["cell_id"] or p["cell_id"] in ids:
            raise ValueError("Benzersiz cell_id gerekli")
        ids.add(p["cell_id"])
        if geom.geom_type not in {"Polygon", "MultiPolygon"} or geom.is_empty or not geom.is_valid:
            raise ValueError(f"{p['cell_id']}: geçersiz geometri")
        w, s, e, n = geom.bounds
        if not (-180 <= w < e <= 180 and -90 <= s < n <= 90):
            raise ValueError(f"{p['cell_id']}: EPSG:4326 geometri gerekli")
        geoms.append(geom)
        if not isinstance(p["flags"], list) or not all(isinstance(flag, str) for flag in p["flags"]):
            raise ValueError("flags metin listesi olmalı")
        if p["kind"] != doc["kind"] or p["priority_kind"] != "SCENARIO":
            raise ValueError("Grid hücresi veya skor türü geçersiz")
        for key in ("lst_c", "ndvi", "population", "priority_score", "valid_fraction", "lst_valid_fraction", "ndvi_valid_fraction"):
            value = p[key]
            if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float))):
                raise ValueError(f"{key} sayı veya null olmalı")
            if key.endswith("fraction") and (value is None or not 0 <= value <= 1):
                raise ValueError(f"{key} 0..1 olmalı")
        if not math.isclose(p["valid_fraction"], min(p["lst_valid_fraction"], p["ndvi_valid_fraction"]), abs_tol=1e-9):
            raise ValueError("valid_fraction LST/NDVI oranlarının minimumu olmalı")
        for key, fraction in (("lst_c", "lst_valid_fraction"), ("ndvi", "ndvi_valid_fraction")):
            if (p[fraction] == 0 or p[fraction] + 1e-9 < threshold) and (p[key] is not None or not p["flags"]):
                raise ValueError(f"{key}: eşik altındaki hücre null ve flag taşımalı")
        if p["ndvi"] is not None and not -1 <= p["ndvi"] <= 1:
            raise ValueError("NDVI -1..1 dışında")
        if p["population"] is not None and p["population"] < 0:
            raise ValueError("Nüfus negatif olamaz")
        if p["priority_score"] is None:
            if p["rank"] is not None or "priority_unavailable" not in p["flags"]:
                raise ValueError("Bilinmeyen skorun rank alanı null ve flag zorunlu")
        else:
            if p["lst_c"] is None or p["ndvi"] is None or type(p["rank"]) is not int:
                raise ValueError("Skor için geçerli LST/NDVI ve sıra gerekli")
            ranked.append(p)
    ranked.sort(key=lambda p: (-p["priority_score"], p["cell_id"]))
    if [p["rank"] for p in ranked] != list(range(1, len(ranked) + 1)):
        raise ValueError("Öncelik sırası skorlarla uyumsuz")
    if geoms:
        projected = _project(np.array(geoms, dtype=object), "EPSG:4326", meta["metric_crs"])
        tree = shapely.STRtree(projected)
        left, right = tree.query(projected, predicate="intersects")
        distinct = left < right
        left, right = left[distinct], right[distinct]
        overlap = shapely.area(shapely.intersection(projected[left], projected[right]))
        # Numerical reprojection tolerance only; positive-area overlap is invalid.
        if np.any(overlap > 1e-5):
            raise ValueError("Grid hücreleri örtüşüyor")
        if core_aoi is not None:
            core = _project(core_aoi, "EPSG:4326", meta["metric_crs"])
            outside = shapely.area(shapely.difference(projected, core))
            if np.any(outside > 1e-5):
                raise ValueError("Grid hücresi çekirdek AOI dışında")
    warnings = []
    if byte_size > max_bytes:
        warnings.append(f"Grid {byte_size} byte, 5 MB sınırını aşıyor; geometri sadeleştirme/koordinat yuvarlama önerilir.")
    return {"status": "READY" if ranked else "MISSING", "reason": None if ranked else "Geçerli öncelik skoru olan hücre yok.",
            "format": GRID_FORMAT, "kind": doc["kind"], "source_kinds": doc["source_kinds"],
            "cells": len(doc["features"]), "ranked_cells": len(ranked), "size_bytes": byte_size,
            "cell_size_m": meta["cell_size_m"], "warnings": warnings}


def inspect_heat_grid(path: str | Path, *, city=None, core_aoi=None) -> dict:
    """Readiness for new inspection grids and the frozen legacy thermal input."""
    path = Path(path)
    report = {"status": "MISSING", "expected_path": path.as_posix(), "format": None, "warnings": [], "sha256": None}
    if not path.is_file():
        return {**report, "reason": "Isı adası verisi (LST + NDVI) yok."}
    try:
        doc = read_json(path)
        report["sha256"] = sha256_file(path)
        if (doc.get("metadata") or {}).get("format") == GRID_FORMAT:
            report["format"] = GRID_FORMAT
            validated = validate_urban_heat_grid(doc, core_aoi=core_aoi)
            actual_size = path.stat().st_size
            validated["warnings"] = ([f"Grid {actual_size} byte, 5 MB sınırını aşıyor; "
                                      "geometri sadeleştirme/koordinat yuvarlama önerilir."]
                                     if actual_size > MAX_BYTES else [])
            return {**report, **validated, "size_bytes": actual_size}
        report["format"] = "legacy"
        if doc.get("type") != "FeatureCollection" or not doc.get("features"):
            raise ValueError("Boş veya geçersiz ısı ızgarası")
        dumps_strict(doc)
        if city is not None:
            from resilience.sources.thermal import load_heat_grid

            load_heat_grid(path, city)
        else:
            for f in doc["features"]:
                p = f["properties"]
                if not math.isfinite(float(p["lst_c"])) or not -1 <= float(p["ndvi"]) <= 1:
                    raise ValueError("Geçersiz legacy LST/NDVI")
        return {**report, "status": "READY", "reason": None, "kind": doc.get("kind", "MODEL_ESTIMATE"),
                "cells": len(doc["features"])}
    except (OSError, ValueError, KeyError, TypeError, AttributeError, shapely.GEOSException) as exc:
        return {**report, "reason": f"Isı ızgarası geçersiz: {exc}"}
