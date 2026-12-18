"""WorldPop nüfus rasterını kırpma, kütle korunarak toplama ve DemandCell üretimi (sahibi: kişi 1).

pop_est = kişi/hücre MODEL_ESTIMATE (WorldPop), anlık kişi sayısı değildir.
NoData sıfır değildir: maskelenir ve oranı raporlanır.
"""
from __future__ import annotations

import math
from typing import Any, Sequence

import numpy as np
import rasterio
from rasterio.transform import Affine
from rasterio.warp import transform_bounds
from rasterio.windows import Window, from_bounds

from resilience.geo.preprocess import check_lonlat_bbox, transformer
from resilience.schema import CRS_EXPORT, ContractError, DemandCell


def clip_population(raster_path_or_url: str, bbox_buffered: Sequence[float]
                    ) -> tuple[np.ma.MaskedArray, Affine, str, float | None, dict[str, Any]]:
    """Rasterın bbox (EPSG:4326 derece) penceresini okur.

    Dönen: (masked_array float64, transform, crs, nodata, info). Mask = NoData.
    URL için `/vsicurl/<url>` verilebilir; COG ise yalnız pencere okunur.
    info: window ofsetleri, piksel sayıları, NoData oranı, pencere toplamı.
    """
    w, s, e, n = check_lonlat_bbox(bbox_buffered)
    with rasterio.open(raster_path_or_url) as src:
        if src.crs is None:
            raise ContractError(f"{raster_path_or_url}: raster CRS tanımsız")
        crs = src.crs.to_string()
        left, bottom, right, top = transform_bounds(CRS_EXPORT, src.crs, w, s, e, n, densify_pts=21)
        win = from_bounds(left, bottom, right, top, transform=src.transform)
        win = win.round_offsets(op="floor").round_lengths(op="ceil")
        full = Window(0, 0, src.width, src.height)
        try:
            win = win.intersection(full)
        except Exception:
            raise ContractError(f"bbox {bbox_buffered} raster kapsamı dışında") from None
        arr = src.read(1, window=win, masked=True, boundless=False).astype("float64")
        transform = src.window_transform(win)
        nodata = src.nodata
    # Negatif değerler nüfus olamaz; NoData gibi maskele (bazı ürünlerde -99999 vb.)
    arr = np.ma.masked_where(np.ma.getdata(arr) < 0, arr)
    n_pix = int(arr.size)
    n_nodata = int(np.ma.count_masked(arr))
    info = {
        "row_off": int(win.row_off), "col_off": int(win.col_off),
        "height": int(arr.shape[0]), "width": int(arr.shape[1]),
        "pixels": n_pix, "nodata_pixels": n_nodata,
        "nodata_ratio": (n_nodata / n_pix) if n_pix else 0.0,
        "window_sum": float(arr.sum()) if n_pix - n_nodata else 0.0,
        "crs": crs, "nodata_value": nodata,
    }
    return arr, transform, crs, nodata, info


def aggregate_population(arr: np.ma.MaskedArray, transform: Affine, factor: int
                         ) -> tuple[np.ma.MaskedArray, Affine]:
    """factor x factor blokları toplar (kütle korunur). Tamamı NoData olan blok NoData kalır.

    Kenarda eksik blok: mevcut pikseller toplanır (veri atılmaz).
    """
    if factor < 1 or int(factor) != factor:
        raise ContractError(f"aggregate_factor pozitif tamsayı olmalı: {factor}")
    if factor == 1:
        return arr, transform
    h, w = arr.shape
    H, W = math.ceil(h / factor), math.ceil(w / factor)
    data = np.zeros((H * factor, W * factor))
    valid = np.zeros((H * factor, W * factor), dtype=bool)
    data[:h, :w] = np.ma.filled(arr, 0.0)
    valid[:h, :w] = ~np.ma.getmaskarray(arr)
    sums = data.reshape(H, factor, W, factor).sum(axis=(1, 3))
    any_valid = valid.reshape(H, factor, W, factor).any(axis=(1, 3))
    return np.ma.array(sums, mask=~any_valid), transform @ Affine.scale(factor)


def population_cells(arr: np.ma.MaskedArray, transform: Affine, crs: str,
                     core_bbox: Sequence[float], *, row_off: int = 0, col_off: int = 0,
                     factor: int = 1, prefix: str = "wp") -> list[DemandCell]:
    """pop > 0 olan her hücre için DemandCell (centroid Point, EPSG:4326).

    cell_id deterministik: <prefix>_<row>_<col>; row/col kaynak raster ızgarasındadır
    (toplama varsa toplanmış ızgarada), böylece aynı veri aynı ID'yi verir.
    in_core: centroid core bbox içinde mi. Snap alanları başlangıçta unmapped.
    """
    w, s, e, n = check_lonlat_bbox(core_bbox)
    data = np.ma.filled(arr, 0.0)
    rows, cols = np.nonzero(data > 0)
    if rows.size == 0:
        return []
    xs, ys = rasterio.transform.xy(transform, rows, cols, offset="center")
    xs, ys = np.asarray(xs, dtype=float), np.asarray(ys, dtype=float)
    if crs != CRS_EXPORT:
        xs, ys = transformer(crs, CRS_EXPORT).transform(xs, ys)
    r0, c0 = row_off // factor, col_off // factor
    cells = []
    for r, c, lon, lat in zip(rows.tolist(), cols.tolist(), np.asarray(xs).tolist(), np.asarray(ys).tolist()):
        cells.append(DemandCell(
            cell_id=f"{prefix}_{r0 + r}_{c0 + c}", pop_est=float(data[r, c]),
            lon=round(lon, 7), lat=round(lat, 7),
            in_core=bool(w <= lon <= e and s <= lat <= n),
            drive_node_id=None, walk_node_id=None,
            snap_status={"drive": "unmapped", "walk": "unmapped"},
            snap_distance_m={"drive": None, "walk": None},
        ))
    return cells


def write_clip(arr: np.ma.MaskedArray, transform: Affine, crs: str, nodata: float | None,
               path: str) -> None:
    """Kırpılmış pencereyi GeoTIFF olarak yazar (fetch cache'i için)."""
    nd = -99999.0 if nodata is None else float(nodata)
    with rasterio.open(path, "w", driver="GTiff", height=arr.shape[0], width=arr.shape[1], count=1,
                       dtype="float32", crs=crs, transform=transform, nodata=nd,
                       compress="deflate") as dst:
        dst.write(np.ma.filled(arr, nd).astype("float32"), 1)
