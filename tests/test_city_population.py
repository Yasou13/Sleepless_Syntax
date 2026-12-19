"""Nüfus rasterı: NoData, kütle korunumu, CRS, core/buffer (kişi 1). Sentetik raster."""
from __future__ import annotations

import numpy as np
import pytest

from tests.conftest import write_raster
from resilience.schema import ContractError
from resilience.sources.population import aggregate_population, clip_population, population_cells

RES = 0.001
WEST, NORTH = -0.45, 39.47


@pytest.fixture()
def raster(tmp_path):
    data = np.arange(1, 20 * 30 + 1, dtype=float).reshape(20, 30) / 10.0
    data[0, :5] = -99999.0  # NoData
    data[5, 5] = 0.0        # gerçek sıfır
    return write_raster(tmp_path / "pop.tif", data, west=WEST, north=NORTH, res=RES), data


def test_nodata_is_masked_not_zero(raster):
    path, data = raster
    arr, _, crs, nodata, info = clip_population(str(path), [WEST, NORTH - 20 * RES, WEST + 30 * RES, NORTH])
    assert nodata == -99999.0 and crs == "EPSG:4326"
    assert info["nodata_pixels"] == 5
    assert info["nodata_ratio"] == pytest.approx(5 / 600)
    valid = data[data >= 0]
    assert info["window_sum"] == pytest.approx(valid.sum(), rel=1e-6)  # NoData toplamı bozmadı
    assert not np.ma.getmaskarray(arr)[5, 5]  # 0 değeri NoData sayılmadı


def test_clip_window_and_mass_conservation(raster):
    path, data = raster
    bbox = [WEST + 10 * RES + 1e-6, NORTH - 15 * RES + 1e-6, WEST + 20 * RES - 1e-6, NORTH - 5 * RES - 1e-6]
    arr, tr, crs, _, info = clip_population(str(path), bbox)
    assert arr.shape == (10, 10) and (info["row_off"], info["col_off"]) == (5, 10)
    assert info["window_sum"] == pytest.approx(data[5:15, 10:20].sum(), rel=1e-6)
    for factor in (1, 2, 3):
        agg, _ = aggregate_population(arr, tr, factor)
        assert float(agg.sum()) == pytest.approx(info["window_sum"], rel=1e-9)


def test_aggregation_keeps_all_nodata_block_masked(tmp_path):
    data = np.ones((4, 4))
    data[0:2, 0:2] = -99999.0   # bir 2x2 blok tamamen NoData
    data[0, 2] = -99999.0       # komşu blokta yalnız bir NoData
    path = write_raster(tmp_path / "p.tif", data, west=WEST, north=NORTH, res=RES)
    arr, tr, *_ = clip_population(str(path), [WEST, NORTH - 4 * RES, WEST + 4 * RES, NORTH])
    agg, tr2 = aggregate_population(arr, tr, 2)
    assert np.ma.getmaskarray(agg)[0, 0]
    assert not np.ma.getmaskarray(agg)[0, 1] and agg[0, 1] == pytest.approx(3.0)
    assert tr2.a == pytest.approx(2 * RES)
    with pytest.raises(ContractError):
        aggregate_population(arr, tr, 0)


def test_cells_core_flag_ids_and_positive_only(raster):
    path, data = raster
    arr, tr, crs, _, info = clip_population(str(path), [WEST, NORTH - 20 * RES, WEST + 30 * RES, NORTH])
    core = [WEST, NORTH - 10 * RES, WEST + 15 * RES, NORTH]  # sol üst çeyrek
    cells = population_cells(arr, tr, crs, core, row_off=info["row_off"], col_off=info["col_off"])
    assert len(cells) == 600 - 5 - 1  # NoData ve sıfır hücre yok
    assert sum(c.pop_est for c in cells) == pytest.approx(info["window_sum"], rel=1e-9)
    by_id = {c.cell_id: c for c in cells}
    assert by_id["wp_1_0"].in_core and not by_id["wp_15_25"].in_core
    assert all(c.snap_status == {"drive": "unmapped", "walk": "unmapped"} for c in cells)
    again = population_cells(arr, tr, crs, core, row_off=info["row_off"], col_off=info["col_off"])
    assert [c.cell_id for c in again] == [c.cell_id for c in cells]


def test_metric_raster_is_reprojected_correctly(tmp_path):
    # EPSG:25830'da 100 m'lik raster; bbox derece verilir, centroid'ler dereceye dönmeli.
    data = np.ones((10, 10))
    path = write_raster(tmp_path / "m.tif", data, west=725000, north=4370000, res=100, crs="EPSG:25830")
    from pyproj import Transformer
    t = Transformer.from_crs("EPSG:25830", "EPSG:4326", always_xy=True)
    lon0, lat0 = t.transform(725000, 4369000)
    lon1, lat1 = t.transform(726000, 4370000)
    arr, tr, crs, _, info = clip_population(str(path), [lon0 - 0.01, lat0 - 0.01, lon1 + 0.01, lat1 + 0.01])
    assert crs == "EPSG:25830" and info["window_sum"] == pytest.approx(100)
    cells = population_cells(arr, tr, crs, [lon0 - 1, lat0 - 1, lon1 + 1, lat1 + 1])
    assert len(cells) == 100 and all(c.in_core for c in cells)
    assert all(lon0 - 0.01 < c.lon < lon1 + 0.01 and lat0 - 0.01 < c.lat < lat1 + 0.01 for c in cells)


def test_bbox_outside_raster_or_metric_bbox_rejected(raster):
    path, _ = raster
    with pytest.raises(ContractError):
        clip_population(str(path), [10.0, 50.0, 10.1, 50.1])
    with pytest.raises(ContractError, match="derece"):
        clip_population(str(path), [720000, 4360000, 730000, 4370000])
