"""Offline mock tests for U-2 scripts/fetch_heat_grid.py."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import rasterio
import yaml
from rasterio.transform import from_origin
from shapely.geometry import box, mapping

from resilience.geo.preprocess import to_lonlat
from resilience.schema import dumps_strict, read_json
from resilience.sources.urban_heat_grid import inspect_heat_grid, validate_urban_heat_grid
from scripts import fetch_heat_grid as mod


CRS = "EPSG:32631"
# Synthetic 40x40 pixel (1200m x 1200m) raster at 30m resolution
ORIGIN_X, ORIGIN_Y = 430000.0, 4582000.0
PIXEL_M = 30.0
FULL_W, FULL_H = 40, 40
FULL_TRANSFORM = from_origin(ORIGIN_X, ORIGIN_Y + FULL_H * PIXEL_M, PIXEL_M, PIXEL_M)


@dataclass
class FakeAsset:
    href: str
    extra_fields: dict[str, Any] = field(default_factory=dict)


@dataclass
class FakeItem:
    id: str
    datetime: datetime
    properties: dict[str, Any]
    assets: dict[str, FakeAsset]


class FakeSearch:
    def __init__(self, items: list[FakeItem]):
        self._items = items

    def items(self):
        return iter(self._items)


class FakeCatalog:
    def __init__(self, items: list[FakeItem]):
        self._items = items
        self.calls: list[dict[str, Any]] = []

    def search(self, **kwargs):
        self.calls.append(kwargs)
        return FakeSearch(self._items)


def _write_gtiff(path: Path, data: np.ndarray, *, transform=FULL_TRANSFORM, crs=CRS, nodata=0) -> Path:
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=data.shape[1],
        height=data.shape[0],
        count=1,
        dtype=data.dtype,
        crs=crs,
        transform=transform,
        nodata=nodata,
    ) as dst:
        dst.write(data, 1)
    return path


def _make_config(tmp_path: Path, aoi_4326) -> Path:
    paths = {k: str(tmp_path / k) for k in ("raw_dir", "processed_dir", "reports_dir", "inputs_dir")}
    cfg = {
        "city_id": "synthetic_u2",
        "kind": "SYNTHETIC",
        "core_bbox": list(aoi_4326.bounds),
        "core_geometry": mapping(aoi_4326),
        "metric_crs": "EPSG:25831",
        "export_crs": "EPSG:4326",
        "buffer_m": 0,
        "paths": paths,
        "sources": {"population": {"url": "https://example.invalid/synthetic/pop.tif"}},
        "urban_heat_grid": {
            "cell_size_m": 100,
            "min_valid_fraction": 0.7,
            "max_cloud_cover_pct": 20.0,
            "datetime_range": "2025-06-01/2025-09-30",
            "target_date_range": ["2025-08-14", "2025-08-16"],
            "stac": {
                "api_url": "https://example.invalid/stac/v1",
                "collection": "landsat-c2-l2",
                "platforms": ["landsat-8", "landsat-9"],
                "assets": {"lst": "lwir11", "red": "red", "nir": "nir08", "qa": "qa_pixel"},
                "buffer_m": 60,
            },
            "weights": {"w_lst": 0.4, "w_ndvi": 0.3, "w_pop": 0.3},
            "weights_assumed": True,
        },
    }
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(json.loads(dumps_strict(cfg))), encoding="utf-8")
    return path


def _fake_assets(tmp_path: Path) -> dict[str, FakeAsset]:
    # Known DN values so calibrated LST and NDVI are exact:
    # LST: scale=0.00341802, offset=149.0 -> DN=45100 -> 154.152702 + 149.0 = 303.152702 K -> 30.002702 C
    # Red: scale=0.0000275, offset=-0.2 -> DN=10909 -> ~0.10 reflectance
    # NIR: scale=0.0000275, offset=-0.2 -> DN=21818 -> ~0.40 reflectance -> NDVI = (0.4-0.1)/(0.4+0.1) = 0.6
    lst = np.full((FULL_H, FULL_W), 45100, dtype=np.uint16)
    red = np.full((FULL_H, FULL_W), 10909, dtype=np.uint16)
    nir = np.full((FULL_H, FULL_W), 21818, dtype=np.uint16)
    # QA_PIXEL: bit 6 (64) = Clear; add a small cloud patch (bit 3 = 8) in the corner outside most cells
    qa = np.full((FULL_H, FULL_W), 64, dtype=np.uint16)
    qa[:4, :4] = 8  # high-confidence cloud

    lst_p = _write_gtiff(tmp_path / "lwir11.tif", lst, nodata=0)
    red_p = _write_gtiff(tmp_path / "red.tif", red, nodata=0)
    nir_p = _write_gtiff(tmp_path / "nir08.tif", nir, nodata=0)
    qa_p = _write_gtiff(tmp_path / "qa_pixel.tif", qa, nodata=1)

    return {
        "lwir11": FakeAsset(
            str(lst_p),
            {"raster:bands": [{"unit": "kelvin", "scale": 0.00341802, "offset": 149.0, "nodata": 0, "spatial_resolution": 30}]},
        ),
        "red": FakeAsset(
            str(red_p),
            {"raster:bands": [{"scale": 2.75e-05, "offset": -0.2, "nodata": 0, "spatial_resolution": 30}]},
        ),
        "nir08": FakeAsset(
            str(nir_p),
            {"raster:bands": [{"scale": 2.75e-05, "offset": -0.2, "nodata": 0, "spatial_resolution": 30}]},
        ),
        "qa_pixel": FakeAsset(
            str(qa_p),
            {"raster:bands": [{"unit": "bit index", "nodata": 1, "spatial_resolution": 30}]},
        ),
    }


def test_select_best_scene_prefers_target_window_and_low_cloud():
    req = ("lwir11", "red", "nir08", "qa_pixel")
    full_assets = {k: FakeAsset(f"https://example.invalid/{k}.tif") for k in req}
    items = [
        FakeItem("cloudy_on_target", datetime(2025, 8, 15, 10, 30, tzinfo=timezone.utc),
                 {"eo:cloud_cover": 25.0}, full_assets),
        FakeItem("missing_band", datetime(2025, 8, 15, 10, 30, tzinfo=timezone.utc),
                 {"eo:cloud_cover": 0.01}, {"lwir11": FakeAsset("x")}),
        FakeItem("july_clear", datetime(2025, 7, 14, 10, 30, tzinfo=timezone.utc),
                 {"eo:cloud_cover": 0.01}, full_assets),
        FakeItem("aug14_some_cloud", datetime(2025, 8, 14, 10, 36, tzinfo=timezone.utc),
                 {"eo:cloud_cover": 3.19}, full_assets),
        FakeItem("aug15_clear", datetime(2025, 8, 15, 10, 30, tzinfo=timezone.utc),
                 {"eo:cloud_cover": 0.09}, full_assets),
    ]
    chosen = mod.select_best_scene(
        items,
        max_cloud_cover_pct=20.0,
        target_start="2025-08-14",
        target_end="2025-08-16",
        required_assets=req,
    )
    assert chosen.id == "aug15_clear"


def test_select_best_scene_raises_when_none_eligible():
    req = ("lwir11", "red", "nir08", "qa_pixel")
    full_assets = {k: FakeAsset(f"https://example.invalid/{k}.tif") for k in req}
    items = [
        FakeItem("too_cloudy", datetime(2025, 8, 15, 10, 30, tzinfo=timezone.utc),
                 {"eo:cloud_cover": 20.0}, full_assets),
    ]
    with pytest.raises(mod.SceneSelectionError, match="Uygun sahne bulunamadı"):
        mod.select_best_scene(
            items,
            max_cloud_cover_pct=20.0,
            target_start="2025-08-14",
            target_end="2025-08-16",
            required_assets=req,
        )


def test_extract_band_metadata_reads_scale_offset_and_rejects_missing():
    asset = FakeAsset(
        "https://example.invalid/lwir11.tif",
        {"raster:bands": [{"unit": "kelvin", "scale": 0.00341802, "offset": 149.0, "nodata": 0, "spatial_resolution": 30}]},
    )
    meta = mod.extract_band_metadata(asset, require_scale_offset=True)
    assert meta["scale"] == pytest.approx(0.00341802)
    assert meta["offset"] == pytest.approx(149.0)
    assert meta["nodata"] == 0
    assert meta["unit"] == "kelvin"

    broken = FakeAsset("https://example.invalid/broken.tif", {"raster:bands": [{"nodata": 0}]})
    with pytest.raises(ValueError, match="scale/offset"):
        mod.extract_band_metadata(broken, require_scale_offset=True)

    no_bands = FakeAsset("https://example.invalid/empty.tif", {})
    with pytest.raises(ValueError, match="raster:bands"):
        mod.extract_band_metadata(no_bands, require_scale_offset=False)


def test_qa_pixel_cloud_mask_bits():
    # Bits: 0=Fill(1), 1=Dilated(2), 2=Cirrus(4), 3=Cloud(8), 4=Shadow(16), 5=Snow(32), 6=Clear(64), 7=Water(128)
    qa = np.array([[1, 2, 4, 8], [16, 32, 64, 192]], dtype=np.uint16)
    mask = mod.qa_pixel_cloud_mask(qa, nodata=1)
    assert mask.tolist() == [[True, True, True, True], [True, True, False, False]]


def test_compute_raster_window_reads_only_aoi_subwindow_and_rejects_disjoint(tmp_path):
    # Inner 300m x 300m AOI centered inside 1200m x 1200m raster -> sub-window must be much smaller than 40x40
    inner = to_lonlat(box(ORIGIN_X + 450, ORIGIN_Y + 450, ORIGIN_X + 750, ORIGIN_Y + 750), CRS)
    win, sub_tr = mod.compute_raster_window(inner, CRS, FULL_TRANSFORM, FULL_W, FULL_H, pad_pixels=1)
    assert 0 < win.width < FULL_W
    assert 0 < win.height < FULL_H
    assert win.col_off > 0 and win.row_off > 0
    assert sub_tr.c > FULL_TRANSFORM.c

    # Verify read_windowed_band returns only that subwindow
    tif = _write_gtiff(tmp_path / "test.tif", np.ones((FULL_H, FULL_W), dtype=np.uint16))
    data, _, crs_str, read_win, full_shape = mod.read_windowed_band(tif, inner, pad_pixels=1)
    assert crs_str == CRS
    assert full_shape == (FULL_H, FULL_W)
    assert data.shape == (read_win.height, read_win.width)
    assert data.shape[0] < FULL_H and data.shape[1] < FULL_W

    # Disjoint AOI far away -> ValueError
    far = to_lonlat(box(ORIGIN_X + 50000, ORIGIN_Y + 50000, ORIGIN_X + 50200, ORIGIN_Y + 50200), CRS)
    with pytest.raises(ValueError, match="kesişmiyor"):
        mod.compute_raster_window(far, CRS, FULL_TRANSFORM, FULL_W, FULL_H)


def test_fetch_heat_grid_end_to_end_offline_mock(tmp_path):
    # 200m x 200m core AOI centered inside the 1200m x 1200m synthetic scene
    aoi_4326 = to_lonlat(box(ORIGIN_X + 500, ORIGIN_Y + 500, ORIGIN_X + 700, ORIGIN_Y + 700), CRS)
    cfg_path = _make_config(tmp_path, aoi_4326)
    assets = _fake_assets(tmp_path)
    item = FakeItem(
        id="LC09_L2SP_197031_20250815_02_T1",
        datetime=datetime(2025, 8, 15, 10, 30, 32, tzinfo=timezone.utc),
        properties={"eo:cloud_cover": 0.09, "platform": "landsat-9", "instruments": ["oli", "tirs"]},
        assets=assets,
    )
    catalog = FakeCatalog([item])

    summary = mod.fetch_heat_grid(cfg_path, open_catalog=lambda _url: catalog)
    assert summary["status"] == "READY"
    assert summary["download_status"] == "downloaded"
    assert summary["scene_id"] == "LC09_L2SP_197031_20250815_02_T1"
    assert summary["cloud_cover_pct"] == pytest.approx(0.09)
    assert summary["window_pixels"]["width"] < FULL_W
    assert summary["window_pixels"]["height"] < FULL_H

    out_geojson = tmp_path / "inputs_dir" / "urban_heat_grid.geojson"
    assert out_geojson.is_file()
    assert out_geojson.stat().st_size < 5 * 1024 * 1024

    doc = read_json(out_geojson)
    assert validate_urban_heat_grid(doc, core_aoi=aoi_4326)["status"] == "READY"
    assert inspect_heat_grid(out_geojson, core_aoi=aoi_4326)["status"] == "READY"
    # Verify calibrated values from STAC metadata scale/offset
    for feat in doc["features"]:
        assert feat["properties"]["lst_c"] == pytest.approx(30.002702, abs=1e-3)
        assert feat["properties"]["ndvi"] == pytest.approx(0.6, abs=1e-2)

    # Verify manifest, status, and fetch log records
    manifest = read_json(tmp_path / "reports_dir" / "data_manifest.json")
    status = read_json(tmp_path / "reports_dir" / "data_status.json")
    grid_status = read_json(tmp_path / "reports_dir" / "urban_heat_grid_status.json")
    fetch_log = read_json(tmp_path / "reports_dir" / "fetch_log.json")

    for rec in (manifest["provenance"][-1], status["provenance"][-1]):
        assert rec["id"] == mod.DATASET_ID
        assert rec["scene_id"] == "LC09_L2SP_197031_20250815_02_T1"
        assert rec["scene_date"] == "2025-08-15T10:30:32Z"
        assert rec["sensor"].startswith("Landsat 9")
        assert rec["sha256"] == summary["sha256"]
        assert rec["cloud_cover_pct"] == pytest.approx(0.09)
        assert rec["download_status"] == "downloaded"
        assert rec["readiness"] == "READY"
        assert rec["license"] and rec["crs"] and rec["resolution"] and rec["url"]
        assert rec["limitations"]
    assert grid_status["status"] == "READY"
    assert fetch_log[-1]["status"] == "downloaded"


def test_fetch_heat_grid_network_failure_records_failed_and_missing(tmp_path):
    aoi_4326 = to_lonlat(box(ORIGIN_X + 500, ORIGIN_Y + 500, ORIGIN_X + 700, ORIGIN_Y + 700), CRS)
    cfg_path = _make_config(tmp_path, aoi_4326)

    def broken_catalog(_url: str):
        raise ConnectionError("STAC API unreachable (simulated offline error)")

    summary = mod.fetch_heat_grid(cfg_path, open_catalog=broken_catalog)
    assert summary["status"] == "MISSING"
    assert summary["download_status"] == "failed"
    assert "ConnectionError" in summary["reason"]
    assert not (tmp_path / "inputs_dir" / "urban_heat_grid.geojson").exists()

    manifest = read_json(tmp_path / "reports_dir" / "data_manifest.json")
    status = read_json(tmp_path / "reports_dir" / "data_status.json")
    fetch_log = read_json(tmp_path / "reports_dir" / "fetch_log.json")
    assert manifest["provenance"][-1]["status"] == "failed"
    assert manifest["provenance"][-1]["readiness"] == "MISSING"
    assert manifest["provenance"][-1]["sha256"] is None
    assert status["provenance"][-1]["download_status"] == "failed"
    assert status["urban_heat_grid"]["status"] == "MISSING"
    assert fetch_log[-1]["status"] == "failed"


def test_fetch_heat_grid_cli_returns_nonzero_when_no_scene(monkeypatch, tmp_path):
    aoi_4326 = to_lonlat(box(ORIGIN_X + 500, ORIGIN_Y + 500, ORIGIN_X + 700, ORIGIN_Y + 700), CRS)
    cfg_path = _make_config(tmp_path, aoi_4326)
    monkeypatch.setattr(mod, "_default_open_catalog", lambda _url: FakeCatalog([]))
    assert mod.main(["--city", str(cfg_path)]) == 1
    assert not (tmp_path / "inputs_dir" / "urban_heat_grid.geojson").exists()
    assert read_json(tmp_path / "reports_dir" / "urban_heat_grid_status.json")["status"] == "MISSING"
