"""Fetch Landsat Collection 2 Level-2 LST/NDVI windows via Planetary Computer STAC and build U-1 heat grid.

Reads only the AOI + buffer pixel window from Cloud-Optimized GeoTIFFs (never downloads full scenes),
extracts scale/offset/nodata from STAC asset ``raster:bands`` metadata, applies USGS C2 L2 ``qa_pixel``
cloud/quality masking via U-1 helpers, builds ``data/inputs/<city_id>/urban_heat_grid.geojson`` using
``resilience.sources.urban_heat_grid.build_urban_heat_grid``, and records provenance in
``data_manifest.json``, ``data_status.json``, ``urban_heat_grid_status.json``, and ``fetch_log.json``.
"""

from __future__ import annotations

import argparse
import math
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import numpy as np
import rasterio
import shapely
from rasterio.transform import Affine
from rasterio.windows import Window, from_bounds, transform as window_transform
from shapely.geometry import box

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from resilience.geo.preprocess import core_polygon, to_lonlat, to_metric, transformer
from resilience.readiness import inputs_dir
from resilience.schema import CRS_EXPORT, SCHEMA_VERSION, read_json, write_json
from resilience.sources.city import load_config
from resilience.sources.manifest import FetchLog, sha256_file, utc_now
from resilience.sources.urban_heat_grid import (
    MAX_BYTES,
    RasterBand,
    apply_scale_offset,
    build_urban_heat_grid,
    compute_ndvi,
    kelvin_to_celsius,
    mask_pixels,
    validate_urban_heat_grid,
)

DEFAULT_STAC_URL = "https://planetarycomputer.microsoft.com/api/stac/v1"
DEFAULT_COLLECTION = "landsat-c2-l2"
DEFAULT_PLATFORMS = ("landsat-8", "landsat-9")
DEFAULT_ASSETS = {"lst": "lwir11", "red": "red", "nir": "nir08", "qa": "qa_pixel"}
DEFAULT_DATETIME_RANGE = "2025-06-01/2025-09-30"
DEFAULT_TARGET_DATE_RANGE = ("2025-08-14", "2025-08-16")
DEFAULT_MAX_CLOUD_COVER_PCT = 20.0
DEFAULT_BUFFER_M = 500.0

DATASET_ID = "landsat_c2_l2_urban_heat_grid"
USGS_LICENSE = (
    "Public Domain / USGS Landsat Data Policy "
    "(STAC collection license: proprietary; "
    "https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits)"
)

# USGS Landsat Collection 2 Level-2 QA_PIXEL bit indices:
# Bit 0: Fill, Bit 1: Dilated Cloud, Bit 2: Cirrus (L8/L9),
# Bit 3: Cloud, Bit 4: Cloud Shadow, Bit 5: Snow.
QA_CLOUD_MASK_BITS = (1 << 0) | (1 << 1) | (1 << 2) | (1 << 3) | (1 << 4) | (1 << 5)


class SceneSelectionError(RuntimeError):
    """Raised when no STAC scene satisfies the configured criteria."""


def _parse_utc(value: str | datetime) -> datetime:
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc) if value.tzinfo else value.replace(tzinfo=timezone.utc)
    text = str(value).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    dt = datetime.fromisoformat(text)
    return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _item_datetime(item: Any) -> datetime:
    dt = getattr(item, "datetime", None)
    if dt is not None:
        return _parse_utc(dt)
    props = getattr(item, "properties", None) or {}
    raw = props.get("datetime")
    if not raw:
        raise ValueError(f"STAC öğesinde datetime eksik: {getattr(item, 'id', '<unknown>')}")
    return _parse_utc(raw)


def _item_assets(item: Any) -> dict[str, Any]:
    assets = getattr(item, "assets", None)
    if isinstance(assets, dict):
        return assets
    raise ValueError(f"STAC öğesinde assets sözlüğü yok: {getattr(item, 'id', '<unknown>')}")


def _asset_extra(asset: Any) -> dict[str, Any]:
    if isinstance(asset, dict):
        return asset
    return getattr(asset, "extra_fields", None) or {}


def _asset_href(asset: Any) -> str:
    href = asset.get("href") if isinstance(asset, dict) else getattr(asset, "href", None)
    if not href or not isinstance(href, str):
        raise ValueError("STAC asset href eksik")
    return href


def extract_band_metadata(asset: Any, *, require_scale_offset: bool = True) -> dict[str, Any]:
    """Read scale, offset, nodata, unit, and spatial_resolution from STAC ``raster:bands``."""
    extra = _asset_extra(asset)
    bands = extra.get("raster:bands")
    if not isinstance(bands, list) or not bands or not isinstance(bands[0], dict):
        raise ValueError("STAC asset metadata içinde 'raster:bands' bulunamadı")
    info = bands[0]
    scale = info.get("scale")
    offset = info.get("offset")
    if require_scale_offset:
        if (
            isinstance(scale, bool)
            or isinstance(offset, bool)
            or not isinstance(scale, (int, float))
            or not isinstance(offset, (int, float))
            or not math.isfinite(scale)
            or not math.isfinite(offset)
        ):
            raise ValueError(
                f"STAC raster:bands scale/offset eksik veya geçersiz: scale={scale!r}, offset={offset!r}"
            )
    nodata = info.get("nodata")
    if nodata is not None and (
        isinstance(nodata, bool) or not isinstance(nodata, (int, float)) or not math.isfinite(nodata)
    ):
        raise ValueError(f"STAC raster:bands nodata geçersiz: {nodata!r}")
    return {
        "scale": float(scale) if scale is not None else None,
        "offset": float(offset) if offset is not None else None,
        "nodata": nodata,
        "unit": info.get("unit"),
        "spatial_resolution": info.get("spatial_resolution"),
        "data_type": info.get("data_type"),
    }


def qa_pixel_cloud_mask(qa_values: Any, *, nodata: int | float | None = 1) -> np.ndarray:
    """Build boolean cloud/fill/shadow/cirrus/snow mask (True = masked) from USGS Landsat C2 L2 QA_PIXEL."""
    arr = np.ma.array(qa_values, copy=False)
    invalid = np.ma.getmaskarray(arr).copy()
    raw = np.asarray(arr.data)
    if raw.dtype.kind == "f":
        invalid |= ~np.isfinite(raw)
        ints = np.where(invalid, 0, raw).astype(np.uint32)
    else:
        ints = raw.astype(np.uint32)
    masked = invalid | ((ints & np.uint32(QA_CLOUD_MASK_BITS)) != 0)
    if nodata is not None:
        masked |= ints == np.uint32(int(nodata))
    return np.asarray(masked, dtype=bool)


def select_best_scene(
    items: list[Any],
    *,
    max_cloud_cover_pct: float,
    target_start: str,
    target_end: str,
    required_assets: tuple[str, ...],
) -> Any:
    """Select the eligible scene below cloud threshold closest to ``target_start..target_end``.

    Tie-breaking:
    1. Shortest time distance to the target date interval (0 s for scenes inside the interval).
    2. Lowest ``eo:cloud_cover`` percentage.
    3. Shortest time distance to the target interval midpoint.
    4. Lexicographic item ID for determinism.
    """
    t0 = _parse_utc(f"{target_start}T00:00:00Z")
    t1 = _parse_utc(f"{target_end}T23:59:59Z")
    if t1 < t0:
        raise ValueError(f"target_date_range geçersiz: {target_start}..{target_end}")
    mid = t0 + (t1 - t0) / 2

    candidates: list[tuple[tuple[float, float, float, str], Any]] = []
    for item in items:
        props = getattr(item, "properties", None) or {}
        cc = props.get("eo:cloud_cover")
        if isinstance(cc, bool) or not isinstance(cc, (int, float)) or not math.isfinite(cc):
            continue
        if not (0.0 <= float(cc) < float(max_cloud_cover_pct)):
            continue
        assets = _item_assets(item)
        if not all(key in assets for key in required_assets):
            continue
        dt = _item_datetime(item)
        if dt < t0:
            dist_interval = (t0 - dt).total_seconds()
        elif dt > t1:
            dist_interval = (dt - t1).total_seconds()
        else:
            dist_interval = 0.0
        dist_mid = abs((dt - mid).total_seconds())
        key = (dist_interval, float(cc), dist_mid, str(getattr(item, "id", "")))
        candidates.append((key, item))

    if not candidates:
        raise SceneSelectionError(
            f"Uygun sahne bulunamadı (eo:cloud_cover < {max_cloud_cover_pct}%, "
            f"gerekli bantlar: {', '.join(required_assets)}, aday sayısı: {len(items)})."
        )
    candidates.sort(key=lambda pair: pair[0])
    return candidates[0][1]


def buffered_aoi_4326(cfg: dict[str, Any], buffer_m: float) -> Any:
    """Return core AOI polygon buffered in the city's metric CRS, reprojected to EPSG:4326."""
    metric_crs = cfg["metric_crs"]
    core_m = to_metric(core_polygon(cfg), metric_crs)
    buf_m = core_m.buffer(float(buffer_m), join_style="mitre") if buffer_m > 0 else core_m
    return to_lonlat(buf_m, metric_crs)


def compute_raster_window(
    aoi_4326_geom: Any,
    raster_crs: str,
    raster_transform: Affine,
    raster_width: int,
    raster_height: int,
    *,
    pad_pixels: int = 2,
) -> tuple[Window, Affine]:
    """Compute a clipped rasterio pixel Window covering ``aoi_4326_geom`` in ``raster_crs``."""
    tr = transformer(CRS_EXPORT, raster_crs)
    projected = shapely.transform(aoi_4326_geom, lambda xy: np.column_stack(tr.transform(xy[:, 0], xy[:, 1])))
    left, bottom, right, top = projected.bounds
    raw_win = from_bounds(left, bottom, right, top, transform=raster_transform)
    col_off = max(0, math.floor(raw_win.col_off) - pad_pixels)
    row_off = max(0, math.floor(raw_win.row_off) - pad_pixels)
    col_end = min(raster_width, math.ceil(raw_win.col_off + raw_win.width) + pad_pixels)
    row_end = min(raster_height, math.ceil(raw_win.row_off + raw_win.height) + pad_pixels)
    width = col_end - col_off
    height = row_end - row_off
    if width <= 0 or height <= 0:
        raise ValueError("AOI penceresi raster kapsamıyla kesişmiyor")
    win = Window(col_off=col_off, row_off=row_off, width=width, height=height)
    return win, window_transform(win, raster_transform)


def _ascii_ca_bundle() -> str | None:
    """Return an ASCII path to certifi's CA bundle if available (avoids Windows GDAL/libcurl non-ASCII path errors)."""
    import os

    try:
        import certifi
    except ImportError:
        return None
    ca = certifi.where()
    if ca.isascii():
        return ca
    try:
        rel = os.path.relpath(ca)
        if rel.isascii() and os.path.isfile(rel):
            return rel
    except ValueError:
        pass
    if sys.platform == "win32":
        import ctypes

        buf = ctypes.create_unicode_buffer(512)
        if ctypes.windll.kernel32.GetShortPathNameW(ca, buf, len(buf)) and buf.value.isascii():
            return buf.value
    return None


def read_windowed_band(
    href: str | Path,
    aoi_4326_geom: Any,
    *,
    pad_pixels: int = 2,
) -> tuple[np.ma.MaskedArray, Affine, str, Window, tuple[int, int]]:
    """Read ONLY the AOI + buffer window from a local raster or remote COG."""
    import os

    ca = _ascii_ca_bundle()
    if ca:
        for var in ("CURL_CA_BUNDLE", "GDAL_CURL_CA_BUNDLE", "PROJ_CURL_CA_BUNDLE"):
            cur = os.environ.get(var)
            if cur is None or not cur.isascii():
                os.environ[var] = ca
    env_opts = {
        "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
        "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif,.TIF,.tiff,.TIFF",
        "GDAL_HTTP_MAX_RETRY": "2",
        "GDAL_HTTP_RETRY_DELAY": "1",
    }
    with rasterio.Env(**env_opts):
        with rasterio.open(href) as src:
            if src.crs is None:
                raise ValueError(f"{href}: raster CRS eksik")
            crs_str = src.crs.to_string()
            win, sub_transform = compute_raster_window(
                aoi_4326_geom, crs_str, src.transform, src.width, src.height, pad_pixels=pad_pixels
            )
            data = src.read(1, window=win, masked=True)
            return data, sub_transform, crs_str, win, (src.height, src.width)


def _resolve_population_path(cfg: dict[str, Any]) -> Path | None:
    raw_dir = Path(cfg["paths"]["raw_dir"])
    uhg = cfg.get("urban_heat_grid") or {}
    if uhg.get("population_file"):
        p = raw_dir / str(uhg["population_file"])
        return p if p.is_file() else None
    clip = raw_dir / "worldpop_clip.tif"
    if clip.is_file():
        return clip
    pop_url = (cfg.get("sources") or {}).get("population", {}).get("url")
    if pop_url:
        full = raw_dir / Path(str(pop_url)).name
        if full.is_file():
            return full
    return None


def _sensor_label(item: Any) -> str:
    props = getattr(item, "properties", None) or {}
    platform = str(props.get("platform") or "landsat").replace("-", " ").title()
    instruments = props.get("instruments") or []
    inst_str = "/".join(str(x).upper() for x in instruments) if instruments else "OLI/TIRS"
    return f"{platform} {inst_str} (Collection 2 Level-2)"


def _relative_posix(path: Path, root: Path | None) -> str:
    if root is not None and path.is_relative_to(root):
        return path.relative_to(root).as_posix()
    return path.as_posix()


def _upsert_by_id(records: list[dict[str, Any]], entry: dict[str, Any]) -> list[dict[str, Any]]:
    out = [r for r in records if not (isinstance(r, dict) and r.get("id") == entry["id"])]
    out.append(entry)
    return out


def _update_manifest_and_status(
    cfg: dict[str, Any],
    *,
    provenance_entry: dict[str, Any],
    dataset_entry: dict[str, Any],
    grid_summary: dict[str, Any],
) -> None:
    reports = Path(cfg["paths"]["reports_dir"])
    reports.mkdir(parents=True, exist_ok=True)

    manifest_path = reports / "data_manifest.json"
    if manifest_path.is_file():
        manifest_doc = read_json(manifest_path)
    else:
        manifest_doc = {
            "schema_version": SCHEMA_VERSION,
            "generated_at": utc_now(),
            "city_id": cfg["city_id"],
            "manifest": {"datasets": []},
            "provenance": [],
        }
    if isinstance(manifest_doc.get("manifest"), dict):
        datasets = manifest_doc["manifest"].get("datasets")
        if isinstance(datasets, list):
            manifest_doc["manifest"]["datasets"] = _upsert_by_id(datasets, dataset_entry)
    prov = manifest_doc.get("provenance")
    manifest_doc["provenance"] = _upsert_by_id(prov if isinstance(prov, list) else [], provenance_entry)
    write_json(manifest_doc, manifest_path)

    status_path = reports / "data_status.json"
    if status_path.is_file():
        status_doc = read_json(status_path)
    else:
        status_doc = {
            "schema_version": SCHEMA_VERSION,
            "generated_at": utc_now(),
            "city_id": cfg["city_id"],
            "kind": cfg.get("kind", "SCENARIO"),
            "source_kinds": [],
            "status": "MISSING",
            "provenance": [],
        }
    s_prov = status_doc.get("provenance")
    status_doc["provenance"] = _upsert_by_id(s_prov if isinstance(s_prov, list) else [], provenance_entry)
    status_doc["urban_heat_grid"] = grid_summary
    write_json(status_doc, status_path)

    write_json(grid_summary, reports / "urban_heat_grid_status.json")


def _default_open_catalog(api_url: str) -> Any:
    import planetary_computer
    import pystac_client

    return pystac_client.Client.open(api_url, modifier=planetary_computer.sign_inplace)


def fetch_heat_grid(
    config_path: str | Path,
    *,
    open_catalog: Callable[[str], Any] | None = None,
    band_reader: Callable[..., tuple[np.ma.MaskedArray, Affine, str, Window, tuple[int, int]]] | None = None,
) -> dict[str, Any]:
    """Search Planetary Computer STAC, read AOI+buffer windows, build U-1 grid, and update reports."""
    cfg = load_config(config_path)
    root = Path(cfg["_root"]) if cfg.get("_root") else None
    uhg = cfg.get("urban_heat_grid") or {}
    stac_cfg = uhg.get("stac") or {}

    api_url = str(stac_cfg.get("api_url", DEFAULT_STAC_URL))
    collection = str(stac_cfg.get("collection", DEFAULT_COLLECTION))
    platforms = list(stac_cfg.get("platforms", DEFAULT_PLATFORMS))
    assets_cfg = {**DEFAULT_ASSETS, **(stac_cfg.get("assets") or {})}
    datetime_range = str(uhg.get("datetime_range", DEFAULT_DATETIME_RANGE))
    target_range = uhg.get("target_date_range", DEFAULT_TARGET_DATE_RANGE)
    target_start, target_end = str(target_range[0]), str(target_range[1])
    max_cloud_pct = float(uhg.get("max_cloud_cover_pct", DEFAULT_MAX_CLOUD_COVER_PCT))
    buffer_m = float(stac_cfg.get("buffer_m", DEFAULT_BUFFER_M))

    out_path = inputs_dir(cfg) / "urban_heat_grid.geojson"
    rel_out = _relative_posix(out_path, root)
    reports_dir = Path(cfg["paths"]["reports_dir"])
    log = FetchLog(reports_dir / "fetch_log.json")

    collection_url = f"{api_url.rstrip('/')}/collections/{collection}"
    catalog_opener = open_catalog or _default_open_catalog
    reader = band_reader or read_windowed_band

    base_limitations = [
        "LST, uydu geçiş saatindeki yüzey sıcaklığıdır, hava sıcaklığı değildir.",
        "Tek uydu geçişi anlık görüntüdür; 14-16 Ağustos 2025 sıcak hava olayının tamamını temsil etmez.",
        "Landsat TIRS termal bandı 100 m doğal çözünürlüktür; USGS tarafından 30 m'ye yeniden örneklenmiştir.",
        "Bulut ve gölge maskesi USGS Collection 2 Level-2 QA_PIXEL bitlerine (0..5) dayanır.",
    ]

    try:
        core_geom = core_polygon(cfg)
        window_geom = buffered_aoi_4326(cfg, buffer_m)
        search_bbox = [float(v) for v in window_geom.bounds]

        catalog = catalog_opener(api_url)
        search = catalog.search(
            collections=[collection],
            bbox=search_bbox,
            datetime=datetime_range,
            query={"platform": {"in": platforms}},
        )
        items = list(search.items())
        item = select_best_scene(
            items,
            max_cloud_cover_pct=max_cloud_pct,
            target_start=target_start,
            target_end=target_end,
            required_assets=(assets_cfg["lst"], assets_cfg["red"], assets_cfg["nir"], assets_cfg["qa"]),
        )

        scene_id = str(item.id)
        scene_dt = _item_datetime(item)
        scene_date_iso = scene_dt.replace(microsecond=0).isoformat().replace("+00:00", "Z")
        cloud_cover_pct = float(item.properties["eo:cloud_cover"])
        cloud_fraction = cloud_cover_pct / 100.0
        sensor = _sensor_label(item)
        item_url = f"{collection_url}/items/{scene_id}"

        assets = _item_assets(item)
        lst_meta = extract_band_metadata(assets[assets_cfg["lst"]], require_scale_offset=True)
        red_meta = extract_band_metadata(assets[assets_cfg["red"]], require_scale_offset=True)
        nir_meta = extract_band_metadata(assets[assets_cfg["nir"]], require_scale_offset=True)
        qa_meta = extract_band_metadata(assets[assets_cfg["qa"]], require_scale_offset=False)

        lst_raw, lst_tr, lst_crs, lst_win, lst_full_shape = reader(_asset_href(assets[assets_cfg["lst"]]), window_geom)
        red_raw, red_tr, red_crs, _, _ = reader(_asset_href(assets[assets_cfg["red"]]), window_geom)
        nir_raw, nir_tr, nir_crs, _, _ = reader(_asset_href(assets[assets_cfg["nir"]]), window_geom)
        qa_raw, qa_tr, qa_crs, _, _ = reader(_asset_href(assets[assets_cfg["qa"]]), window_geom)

        if not (lst_raw.shape == red_raw.shape == nir_raw.shape == qa_raw.shape):
            raise ValueError(
                f"Bant pencere boyutları uyuşmuyor: lst={lst_raw.shape}, red={red_raw.shape}, "
                f"nir={nir_raw.shape}, qa={qa_raw.shape}"
            )
        if not (lst_crs == red_crs == nir_crs == qa_crs):
            raise ValueError("Bant CRS değerleri uyuşmuyor")

        cloud_mask = qa_pixel_cloud_mask(qa_raw, nodata=qa_meta["nodata"])

        lst_masked = mask_pixels(lst_raw, cloud_mask=cloud_mask, nodata=lst_meta["nodata"])
        lst_scaled = apply_scale_offset(lst_masked, scale=lst_meta["scale"], offset=lst_meta["offset"])
        unit = str(lst_meta.get("unit") or "kelvin").lower()
        if unit == "kelvin":
            lst_c = kelvin_to_celsius(lst_scaled)
        elif unit in {"celsius", "degc", "c"}:
            lst_c = lst_scaled
        else:
            raise ValueError(f"Beklenmeyen LST birimi: {lst_meta.get('unit')!r}")

        red_masked = mask_pixels(red_raw, cloud_mask=cloud_mask, nodata=red_meta["nodata"])
        red_sr = apply_scale_offset(red_masked, scale=red_meta["scale"], offset=red_meta["offset"])
        nir_masked = mask_pixels(nir_raw, cloud_mask=cloud_mask, nodata=nir_meta["nodata"])
        nir_sr = apply_scale_offset(nir_masked, scale=nir_meta["scale"], offset=nir_meta["offset"])
        ndvi = compute_ndvi(nir_sr, red_sr)

        pop_band = None
        pop_path = _resolve_population_path(cfg)
        if pop_path is not None:
            pop_raw, pop_tr, pop_crs, _, _ = read_windowed_band(pop_path, window_geom)
            pop_band = RasterBand(pop_raw, pop_tr, pop_crs)

        spatial_res = lst_meta.get("spatial_resolution") or 30
        resolution_str = f"{spatial_res} m (Landsat TIRS 100 m -> {spatial_res} m)"
        scene_metadata = {
            "scene_id": scene_id,
            "scene_date": scene_date_iso,
            "sensor": sensor,
            "resolution": resolution_str,
            "cloud_fraction": round(cloud_fraction, 6),
            "cloud_cover_pct": round(cloud_cover_pct, 4),
            "source_url": item_url,
            "stac_api_url": api_url,
            "collection": collection,
            "source_crs": lst_crs,
            "license": USGS_LICENSE,
            "target_date_range": [target_start, target_end],
            "calibration": {
                "lst": {"asset": assets_cfg["lst"], "scale": lst_meta["scale"], "offset": lst_meta["offset"],
                        "nodata": lst_meta["nodata"], "unit": lst_meta.get("unit")},
                "red": {"asset": assets_cfg["red"], "scale": red_meta["scale"], "offset": red_meta["offset"],
                        "nodata": red_meta["nodata"]},
                "nir": {"asset": assets_cfg["nir"], "scale": nir_meta["scale"], "offset": nir_meta["offset"],
                        "nodata": nir_meta["nodata"]},
                "qa": {"asset": assets_cfg["qa"], "nodata": qa_meta["nodata"], "mask_bits": "0..5"},
            },
            "window_pixels": {"width": int(lst_win.width), "height": int(lst_win.height),
                              "full_scene_height": int(lst_full_shape[0]), "full_scene_width": int(lst_full_shape[1])},
            "limitations": base_limitations,
        }

        grid = build_urban_heat_grid(
            RasterBand(lst_c, lst_tr, lst_crs),
            RasterBand(ndvi, nir_tr, nir_crs),
            core_geom,
            population=pop_band,
            metric_crs=cfg["metric_crs"],
            cell_size_m=float(uhg.get("cell_size_m", 100)),
            min_valid_fraction=float(uhg.get("min_valid_fraction", 0.7)),
            weights=uhg.get("weights"),
            weights_assumed=bool(uhg.get("weights_assumed", True)),
            metadata=scene_metadata,
            synthetic=cfg.get("kind") == "SYNTHETIC",
        )
        validation = validate_urban_heat_grid(grid, core_aoi=core_geom, max_bytes=MAX_BYTES)
        if validation["size_bytes"] > MAX_BYTES:
            raise ValueError(f"Üretilen GeoJSON 5 MB sınırını aşıyor: {validation['size_bytes']} byte")

        out_path.parent.mkdir(parents=True, exist_ok=True)
        write_json(grid, out_path)
        actual_size = out_path.stat().st_size
        if actual_size > MAX_BYTES:
            out_path.unlink(missing_ok=True)
            raise ValueError(f"Yazılan GeoJSON 5 MB sınırını aşıyor: {actual_size} byte")
        digest = sha256_file(out_path)

        entry = log.add(
            source_id=DATASET_ID,
            url=item_url,
            status="downloaded",
            path=out_path,
            note=(
                f"scene={scene_id}, date={scene_date_iso}, cloud={cloud_cover_pct:.2f}%, "
                f"window={int(lst_win.width)}x{int(lst_win.height)}/{lst_full_shape[1]}x{lst_full_shape[0]}"
            ),
        )
        entry["path"] = rel_out
        log.save()

        provenance_entry = {
            "id": DATASET_ID,
            "name": "Landsat Collection 2 Level-2 (Planetary Computer STAC) — LST & NDVI",
            "url": item_url,
            "catalog_url": api_url,
            "collection": collection,
            "scene_id": scene_id,
            "scene_date": scene_date_iso,
            "version": f"{scene_id} ({scene_date_iso})",
            "sensor": sensor,
            "units": "°C (LST), dimensionless -1..1 (NDVI)",
            "resolution": resolution_str,
            "crs": f"{CRS_EXPORT} (export); {cfg['metric_crs']} (grid); {lst_crs} (scene)",
            "kind": "SYNTHETIC" if cfg.get("kind") == "SYNTHETIC" else "OBSERVED",
            "output_kind": grid["kind"],
            "source_kinds": grid["source_kinds"],
            "license": USGS_LICENSE,
            "sha256": digest,
            "file": rel_out,
            "cloud_cover_pct": round(cloud_cover_pct, 4),
            "cloud_fraction": round(cloud_fraction, 6),
            "status": "downloaded",
            "download_status": "downloaded",
            "http_status": 200,
            "readiness": validation["status"],
            "reason": validation["reason"],
            "limitations": base_limitations,
        }
        dataset_entry = {
            "id": DATASET_ID,
            "url": item_url,
            "version": f"{scene_id} ({scene_date_iso})",
            "units": "°C (LST), dimensionless -1..1 (NDVI)",
            "resolution": resolution_str,
            "kind": provenance_entry["kind"],
            "license": USGS_LICENSE,
            "sha256": digest,
            "status": "downloaded",
            "limitations": base_limitations,
        }
        grid_summary = {
            "schema_version": SCHEMA_VERSION,
            "generated_at": utc_now(),
            "city_id": cfg["city_id"],
            "kind": grid["kind"],
            "source_kinds": grid["source_kinds"],
            "status": validation["status"],
            "download_status": "downloaded",
            "expected_output": rel_out,
            "source_url": item_url,
            "scene_id": scene_id,
            "scene_date": scene_date_iso,
            "sensor": sensor,
            "resolution": resolution_str,
            "crs": provenance_entry["crs"],
            "license": USGS_LICENSE,
            "cloud_cover_pct": round(cloud_cover_pct, 4),
            "cloud_fraction": round(cloud_fraction, 6),
            "sha256": digest,
            "size_bytes": actual_size,
            "cells": validation["cells"],
            "ranked_cells": validation["ranked_cells"],
            "population_included": pop_band is not None,
            "window_pixels": scene_metadata["window_pixels"],
            "warnings": validation["warnings"],
            "reason": validation["reason"],
            "limitations": base_limitations,
        }
        _update_manifest_and_status(
            cfg,
            provenance_entry=provenance_entry,
            dataset_entry=dataset_entry,
            grid_summary=grid_summary,
        )
        return grid_summary

    except Exception as exc:
        reason = f"{type(exc).__name__}: {exc}"
        log.add(source_id=DATASET_ID, url=collection_url, status="failed", path=None, error=reason)
        provenance_entry = {
            "id": DATASET_ID,
            "name": "Landsat Collection 2 Level-2 (Planetary Computer STAC) — LST & NDVI",
            "url": collection_url,
            "catalog_url": api_url,
            "collection": collection,
            "scene_id": None,
            "scene_date": None,
            "version": None,
            "sensor": None,
            "units": "°C (LST), dimensionless -1..1 (NDVI)",
            "resolution": "30 m (Landsat TIRS 100 m -> 30 m)",
            "crs": f"{CRS_EXPORT} (export); {cfg['metric_crs']} (grid)",
            "kind": "SYNTHETIC" if cfg.get("kind") == "SYNTHETIC" else "OBSERVED",
            "output_kind": None,
            "source_kinds": [],
            "license": USGS_LICENSE,
            "sha256": None,
            "file": None,
            "cloud_cover_pct": None,
            "cloud_fraction": None,
            "status": "failed",
            "download_status": "failed",
            "http_status": None,
            "readiness": "MISSING",
            "reason": reason,
            "limitations": [*base_limitations, reason],
        }
        dataset_entry = {
            "id": DATASET_ID,
            "url": collection_url,
            "version": None,
            "units": "°C (LST), dimensionless -1..1 (NDVI)",
            "resolution": "30 m (Landsat TIRS 100 m -> 30 m)",
            "kind": provenance_entry["kind"],
            "license": USGS_LICENSE,
            "sha256": None,
            "status": "failed",
            "limitations": [*base_limitations, reason],
        }
        grid_summary = {
            "schema_version": SCHEMA_VERSION,
            "generated_at": utc_now(),
            "city_id": cfg["city_id"],
            "kind": "SCENARIO",
            "source_kinds": [],
            "status": "MISSING",
            "download_status": "failed",
            "expected_output": rel_out,
            "source_url": collection_url,
            "scene_id": None,
            "scene_date": None,
            "sensor": None,
            "resolution": "30 m (Landsat TIRS 100 m -> 30 m)",
            "crs": provenance_entry["crs"],
            "license": USGS_LICENSE,
            "cloud_cover_pct": None,
            "cloud_fraction": None,
            "sha256": None,
            "size_bytes": None,
            "cells": 0,
            "ranked_cells": 0,
            "population_included": False,
            "warnings": [],
            "reason": reason,
            "limitations": [*base_limitations, reason],
        }
        _update_manifest_and_status(
            cfg,
            provenance_entry=provenance_entry,
            dataset_entry=dataset_entry,
            grid_summary=grid_summary,
        )
        return grid_summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--city", required=True, help="Şehir config YAML yolu (ör. configs/barcelona_ciutat_vella.yaml)")
    args = parser.parse_args(argv)
    summary = fetch_heat_grid(args.city)
    if summary["status"] == "READY":
        print(
            f"Isı ızgarası: READY — sahne={summary['scene_id']} ({summary['scene_date']}), "
            f"bulut={summary['cloud_cover_pct']}%, hücre={summary['cells']} "
            f"(sıralı={summary['ranked_cells']}), boyut={summary['size_bytes']} B -> {summary['expected_output']}"
        )
        return 0
    print(f"Isı ızgarası: {summary['status']} ({summary['download_status']}) — {summary['reason']}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
