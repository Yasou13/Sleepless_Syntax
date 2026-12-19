"""Sel kapsamı (hazard extent) kaynakları (sahibi: kişi 1).

Gerçek kaynak: Copernicus EMS rapid mapping EMSR773 (València, 29 Ekim 2024), GRA ürün ZIP'i
içindeki observedEvent katmanı -> kind=OBSERVED. Afet alanı yol kapanmasının kanıtı değildir.
Fallback: açıkça SYNTHETIC etiketli hipotetik poligon (gerçek 2024 sınırı değildir).

Ortak çıktı: EPSG:4326 GeoJSON FeatureCollection + "metadata" yabancı üyesi
(kind, source_id, url, valid_time, license, product, notes). build_flood_scenario bunu okur.
"""
from __future__ import annotations

import re
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

from shapely.geometry import LineString, Polygon, mapping, shape
from shapely.ops import unary_union

from resilience.geo.preprocess import DEFAULT_METRIC_CRS, to_lonlat, to_metric
from resilience.schema import ContractError, read_json, write_json

VECTOR_EXT = (".shp", ".json", ".geojson", ".gpkg", ".kml")
DATE_COL = re.compile(r"(date|time|dat$|_dat|acq|obs)", re.I)


def list_layers(zip_path: str | Path) -> list[str]:
    """ZIP içindeki vektör katman dosyaları (sıralı)."""
    with zipfile.ZipFile(zip_path) as z:
        return sorted(n for n in z.namelist() if n.lower().endswith(VECTOR_EXT))


def _safe_extract(z: zipfile.ZipFile, members: list[str], dest: Path) -> None:
    dest = dest.resolve()
    for m in members:
        p = PurePosixPath(m)
        if p.is_absolute() or ".." in p.parts:
            raise ContractError(f"ZIP içinde güvensiz yol: {m}")
        target = (dest / m).resolve()
        if dest not in target.parents:
            raise ContractError(f"ZIP içinde güvensiz yol: {m}")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(z.read(m))


def read_observed_event(zip_path: str | Path, extract_dir: str | Path, *,
                        layer_pattern: str = "observedEvent",
                        metric_crs: str = DEFAULT_METRIC_CRS):
    """CEMS ZIP'inden observedEvent poligonlarını okur.

    Dönen: (gdf_metric, meta). meta: seçilen katman(lar), tüm katmanlar, kolonlar,
    tarih benzeri kolonların değerleri, kayıt sayısı. shp varsa shp, yoksa json tercih edilir.
    """
    import geopandas as gpd
    import pandas as pd

    layers = list_layers(zip_path)
    pat = layer_pattern.lower()
    hits = [n for n in layers if pat in PurePosixPath(n).name.lower()]
    if not hits:
        raise ContractError(f"{zip_path}: '{layer_pattern}' katmanı yok. Katmanlar: {layers}")
    shp = [n for n in hits if n.lower().endswith(".shp")]
    chosen = shp or [n for n in hits if n.lower().endswith((".json", ".geojson"))] or hits
    extract_dir = Path(extract_dir)
    with zipfile.ZipFile(zip_path) as z:
        names = z.namelist()
        members = []
        for c in chosen:
            stem = c[: -len(PurePosixPath(c).suffix)]
            members += [n for n in names if n.startswith(stem + ".")]
        # tarih bilgisi için kaynak/footprint katmanlarının da okunması gerekebilir
        extra = [n for n in layers if re.search(r"(source|footprint|image)", n, re.I)]
        for c in extra:
            stem = c[: -len(PurePosixPath(c).suffix)]
            members += [n for n in names if n.startswith(stem + ".")]
        _safe_extract(z, sorted(set(members)), extract_dir)

    frames = []
    for c in chosen:
        g = gpd.read_file(extract_dir / c)
        if g.crs is None:
            raise ContractError(f"{c}: CRS tanımsız")
        g["_layer"] = c
        frames.append(g.to_crs(metric_crs))
    gdf = gpd.GeoDataFrame(pd.concat(frames, ignore_index=True), crs=metric_crs)
    gdf = gdf[gdf.geometry.notna() & ~gdf.geometry.is_empty]
    gdf = gdf[gdf.geom_type.isin(["Polygon", "MultiPolygon"])]

    date_values: dict[str, list[str]] = {}
    for c in sorted({*extra, *chosen}):
        try:
            g = gpd.read_file(extract_dir / c, ignore_geometry=True)
        except Exception:
            continue
        for col in g.columns:
            if DATE_COL.search(str(col)):
                vals = sorted({str(v) for v in g[col].dropna().tolist()})[:20]
                if vals:
                    date_values[f"{PurePosixPath(c).name}:{col}"] = vals
    meta = {
        "all_layers": layers, "chosen_layers": chosen,
        "columns": [c for c in gdf.columns if c != "geometry"],
        "features": int(len(gdf)), "date_like_values": date_values,
    }
    for col in ("notation", "obj_desc", "event_type", "det_method"):
        if col in gdf.columns:
            meta[f"values_{col}"] = sorted({str(v) for v in gdf[col].dropna().tolist()})
    return gdf, meta


def read_cems_aoi(zip_path: str | Path, area_id: str, metric_crs: str = DEFAULT_METRIC_CRS):
    """Read one official CEMS Area of Interest polygon from a product ZIP."""
    import geopandas as gpd

    zip_path = Path(zip_path)
    with zipfile.ZipFile(zip_path) as archive:
        layer = next((name for name in archive.namelist()
                      if "areaofinteresta" in PurePosixPath(name).name.lower()
                      and name.lower().endswith(".shp")), None)
    if layer is None:
        raise ContractError(f"{zip_path}: areaOfInterestA shapefile not found")
    gdf = gpd.read_file(f"zip://{zip_path.as_posix()}!{layer}")
    if gdf.crs is None or "area_id" not in gdf.columns:
        raise ContractError(f"{layer}: CRS or area_id missing")
    rows = gdf[gdf["area_id"].astype(str).str.zfill(2) == str(area_id).zfill(2)]
    if len(rows) != 1:
        raise ContractError(f"{layer}: expected one AOI {area_id}, found {len(rows)}")
    row = rows.iloc[0]
    properties = {key: str(row[key]) for key in ("emsr_id", "area_id", "locality", "map_type")
                  if key in rows.columns and row[key] is not None}
    return row.geometry, properties


def guess_valid_time(meta: dict[str, Any]) -> str | None:
    """Tarih benzeri değerlerden ISO tarih (YYYY-MM-DD...) seçer; en geç tarihi döner.

    Kaynak/görüntü tarihleri belirsiz olabilir; seçilen değer evidence'a yazılır.
    """
    found: list[str] = []
    for vals in meta.get("date_like_values", {}).values():
        for v in vals:
            m = re.search(r"(\d{4}-\d{2}-\d{2})(?:[T ](\d{2}:\d{2}(?::\d{2})?))?", v)
            if m:
                found.append(m.group(1) + (f"T{m.group(2)}Z" if m.group(2) else ""))
    return max(found) if found else None


def aoi_overlap(gdf_metric: Any, aoi_metric: Polygon) -> dict[str, float]:
    """Sel poligonları ile AOI kesişimi (m², oranlar). Metrik CRS'te."""
    flood = unary_union(list(gdf_metric.geometry)) if len(gdf_metric) else Polygon()
    inter = flood.intersection(aoi_metric)
    aoi_a, fl_a, in_a = aoi_metric.area, flood.area, inter.area
    return {
        "aoi_area_m2": round(aoi_a, 1), "flood_area_m2": round(fl_a, 1),
        "intersection_m2": round(in_a, 1),
        "ratio_of_aoi": round(in_a / aoi_a, 6) if aoi_a else 0.0,
        "ratio_of_flood": round(in_a / fl_a, 6) if fl_a else 0.0,
    }


def synthetic_flood_polygon(core_metric: Polygon, width_m: float = 800.0) -> Polygon:
    """Hipotetik SYNTHETIC sel koridoru: core'un güneybatı-kuzeydoğu köşegeni boyunca
    `width_m` genişlikte şerit. Gerçek 2024 sel sınırı DEĞİLDİR; yalnız boru hattını
    gerçek veri yokken çalıştırmak içindir. Rastgelelik yok (deterministik)."""
    minx, miny, maxx, maxy = core_metric.bounds
    line = LineString([(minx, miny + 0.25 * (maxy - miny)), (maxx, maxy - 0.25 * (maxy - miny))])
    return line.buffer(width_m / 2, cap_style="flat").intersection(core_metric)


def write_extent_geojson(geoms_metric: list[Any], path: str | Path, metadata: dict[str, Any],
                         metric_crs: str = DEFAULT_METRIC_CRS, simplify_m: float = 0.0,
                         feature_properties: list[dict[str, Any]] | None = None) -> Path:
    """Metrik geometrileri EPSG:4326 GeoJSON'a yazar (+ metadata yabancı üyesi)."""
    if feature_properties is not None and len(feature_properties) != len(geoms_metric):
        raise ContractError("feature_properties length must match geoms_metric")
    feats = []
    for i, g in enumerate(geoms_metric):
        if simplify_m:
            g = g.simplify(simplify_m, preserve_topology=True)
        properties = {"id": i, "kind": metadata.get("kind")}
        if feature_properties is not None:
            properties.update(feature_properties[i])
        feats.append({"type": "Feature", "properties": properties,
                      "geometry": mapping(to_lonlat(g, metric_crs))})
    fc = {"type": "FeatureCollection", "metadata": metadata, "features": feats}
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    write_json(_round_coords(fc), path)
    return path


def read_extent_geojson(path: str | Path, metric_crs: str = DEFAULT_METRIC_CRS
                        ) -> tuple[Any, dict[str, Any]]:
    """(union_metric, metadata). metadata yoksa kind=UNKNOWN değil hata: kaynak etiketsiz kullanılmaz."""
    fc = read_json(path)
    meta = fc.get("metadata")
    if not isinstance(meta, dict) or meta.get("kind") not in ("OBSERVED", "SYNTHETIC", "MODEL_ESTIMATE",
                                                              "FORECAST", "SCENARIO"):
        raise ContractError(f"{path}: metadata.kind (kaynak etiketi) eksik/geçersiz")
    geoms = [to_metric(shape(f["geometry"]), metric_crs) for f in fc.get("features", [])
             if f.get("geometry")]
    return (unary_union(geoms) if geoms else Polygon()), meta


def _round_coords(obj: Any, nd: int = 7) -> Any:
    if isinstance(obj, float):
        return round(obj, nd)
    if isinstance(obj, (list, tuple)):
        return [_round_coords(v, nd) for v in obj]
    if isinstance(obj, dict):
        return {k: _round_coords(v, nd) for k, v in obj.items()}
    return obj
