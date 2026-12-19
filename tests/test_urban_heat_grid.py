"""U-1 synthetic, offline 10x10 raster and readiness tests."""

from copy import deepcopy

import numpy as np
import pytest
import rasterio
import yaml
from rasterio.transform import from_origin
from shapely.geometry import Polygon, box, mapping, shape

from resilience.geo.preprocess import to_lonlat, to_metric
from resilience.readiness import city_readiness
from resilience.schema import dumps_strict, read_json, write_json
from resilience.sources.city import load_config
from resilience.sources.urban_heat_grid import (
    RasterBand, apply_scale_offset, build_urban_heat_grid, compute_ndvi, inspect_heat_grid,
    kelvin_to_celsius, mask_pixels, score_cells, validate_urban_heat_grid,
)
from scripts.build_urban_heat_grid import main
from tests.conftest import load_build_module


CRS = "EPSG:25831"
X, Y = 500000, 4600000
TRANSFORM = from_origin(X, Y + 200, 20, 20)
META = {"scene_date": "2000-01-01", "sensor": "SYNTHETIC", "resolution": "20 m",
        "cloud_fraction": 0.0, "limitations": ["SYNTHETIC test fixture"]}


@pytest.fixture
def aoi():
    return to_lonlat(box(X, Y, X + 200, Y + 200), CRS)


def band(values, transform=TRANSFORM):
    return RasterBand(values, transform, CRS)


def grid(aoi, *, lst=None, ndvi=None, population=None, **kwargs):
    return build_urban_heat_grid(band(np.arange(100).reshape(10, 10) / 10 + 20 if lst is None else lst),
                                 band(np.full((10, 10), .4) if ndvi is None else ndvi),
                                 aoi, population=population, synthetic=True, metadata=META,
                                 generated_at="2000-01-01T00:00:00Z", **kwargs)


def test_mask_cloud_nodata_and_scale_kelvin():
    values = np.ma.array([[100, -9999], [200, 300]], mask=[[False, False], [False, True]])
    masked = mask_pixels(values, cloud_mask=[[False, False], [True, False]], nodata=-9999)
    assert masked.mask.tolist() == [[False, True], [True, True]]
    calibrated = apply_scale_offset(masked, scale=0.1, offset=263.15)
    assert calibrated[0, 0] == pytest.approx(273.15)
    celsius = kelvin_to_celsius(calibrated)
    assert celsius[0, 0] == pytest.approx(0.0)
    assert celsius.mask.tolist() == masked.mask.tolist()
    assert values[0, 0] == 100 and not values.mask[1, 0]
    assert mask_pixels([np.nan, np.inf, 1]).mask.tolist() == [True, True, False]


def test_ndvi_zero_denominator_and_invalid_inputs():
    result = compute_ndvi([.8, 0, 1, np.nan, -1], [.2, 0, -1, .4, .5])
    assert result[0] == pytest.approx(.6)
    assert result.mask.tolist() == [False, True, True, True, True]


def test_pixel_fraction_threshold_and_null_score(aoi):
    cloud = np.zeros((10, 10), dtype=bool)
    cloud[:3, :5] = True
    masked = mask_pixels(np.full((10, 10), 25.), cloud_mask=cloud)
    doc = grid(aoi, lst=masked, min_valid_fraction=.7)
    assert len(doc["features"]) == 4
    rows = [f["properties"] for f in doc["features"]]
    bad = next(p for p in rows if p["lst_c"] is None)
    assert bad["valid_fraction"] == pytest.approx(.4)
    assert bad["ndvi"] == pytest.approx(.4)
    assert bad["priority_score"] is None and bad["rank"] is None
    assert "lst_insufficient_valid_fraction" in bad["flags"]
    assert len([p for p in rows if p["rank"] is not None]) == 3
    assert all(p["population"] is None and "population_missing" in p["flags"] for p in rows)
    inclusive = grid(aoi, lst=masked, min_valid_fraction=.4)
    assert all(f["properties"]["lst_c"] is not None for f in inclusive["features"])


def test_z_score_known_ranking_and_missing_values():
    rows = [{"cell_id": str(i), "lst_c": t, "ndvi": g, "population": pop}
            for i, (t, g, pop) in enumerate([(20., .8, 10.), (30., .4, 20.), (40., 0., 30.)])]
    result = score_cells(rows)
    assert [p["rank"] for p in result] == [3, 2, 1]
    assert [p["priority_score"] for p in result] == pytest.approx([-np.sqrt(1.5), 0, np.sqrt(1.5)])
    rows.append({"cell_id": "missing", "lst_c": None, "ndvi": None, "population": None})
    with_null = score_cells(rows)
    assert with_null[-1]["priority_score"] is None and with_null[-1]["rank"] is None
    assert [p["priority_score"] for p in with_null[:3]] == pytest.approx([p["priority_score"] for p in result])
    no_population = score_cells([{**r, "population": None} for r in rows[:3]])
    assert [p["priority_score"] for p in no_population] == pytest.approx(
        [-.7 * np.sqrt(1.5), 0, .7 * np.sqrt(1.5)])
    assert [p["rank"] for p in no_population] == [3, 2, 1]


def test_grid_clips_to_polygon_and_preserves_different_resolution_population():
    # 3 of 4 cells; the fourth only touches the boundary, with zero area.
    metric = Polygon([(X, Y), (X+200, Y), (X+200, Y+100), (X+100, Y+100),
                      (X+100, Y+200), (X, Y+200)])
    aoi = to_lonlat(metric, CRS)
    population = band(np.array([[400.]]), from_origin(X, Y+200, 200, 200))
    doc = grid(aoi, population=population)
    assert len(doc["features"]) == 3
    assert sum(f["properties"]["population"] for f in doc["features"]) == pytest.approx(300)
    mass = doc["metadata"]["population_mass"]
    assert mass["source_core_pop_est"] == pytest.approx(300) and mass["conserved"] is True
    for f in doc["features"]:
        geom = to_metric(shape(f["geometry"]), CRS)
        assert geom.difference(metric).area < 1e-5
    assert doc["metadata"]["layers"]["priority_score"]["kind"] == "SCENARIO"
    assert doc["kind"] == "SYNTHETIC" and doc["metadata"]["layers"]["lst_c"]["kind"] == "SYNTHETIC"
    assert doc["metadata"]["weights_label"] == "varsayımsal"
    assert validate_urban_heat_grid(doc, core_aoi=aoi)["status"] == "READY"
    partial = grid(aoi, weights={"w_lst": 1.0}, weights_assumed=False)
    assert partial["metadata"]["weights_label"] == "varsayımsal"


def test_disjoint_rasters_and_all_missing_are_explicit(aoi):
    disjoint = band(np.full((10, 10), .4), from_origin(X+500, Y+700, 20, 20))
    doc = build_urban_heat_grid(band(np.full((10, 10), 30.)), disjoint, aoi,
                                metadata=META, synthetic=True)
    assert validate_urban_heat_grid(doc)["status"] == "MISSING"
    assert all(f["properties"]["ndvi"] is None and f["properties"]["priority_score"] is None for f in doc["features"])
    dumps_strict(doc)


def test_validator_strict_json_invalid_geometry_overlap_and_size(aoi):
    doc = grid(aoi)
    assert validate_urban_heat_grid(doc, max_bytes=10)["warnings"]
    invalid = deepcopy(doc)
    invalid["features"][0]["properties"]["lst_c"] = float("nan")
    with pytest.raises(ValueError):
        validate_urban_heat_grid(invalid)
    invalid = deepcopy(doc)
    invalid["features"][0]["geometry"] = mapping(Polygon([(0, 0), (1, 1), (0, 1), (1, 0)]))
    with pytest.raises(ValueError, match="geçersiz geometri"):
        validate_urban_heat_grid(invalid)
    invalid = deepcopy(doc)
    invalid["features"][1]["geometry"] = invalid["features"][0]["geometry"]
    with pytest.raises(ValueError, match="örtüşüyor"):
        validate_urban_heat_grid(invalid)


def config_for(tmp_path, aoi):
    paths = {key: str(tmp_path / key) for key in ("raw_dir", "processed_dir", "reports_dir", "inputs_dir")}
    cfg = {"city_id": "synthetic_u1", "kind": "SYNTHETIC", "core_bbox": list(aoi.bounds),
           "core_geometry": mapping(aoi), "metric_crs": CRS, "buffer_m": 0, "paths": paths,
           "sources": {"population": {"url": "https://example.invalid/synthetic"}}, "urban_heat_grid": {"metadata": META}}
    path = tmp_path / "config.yaml"
    # JSON round-trip changes coordinate tuples into plain YAML lists.
    import json
    path.write_text(yaml.safe_dump(json.loads(dumps_strict(cfg))), encoding="utf-8")
    return path


def test_missing_input_cli_and_readiness_then_local_rasters(tmp_path, aoi):
    config = config_for(tmp_path, aoi)
    assert main(["--city", str(config)]) == 1
    status_file = tmp_path / "reports_dir/urban_heat_grid_status.json"
    output = tmp_path / "inputs_dir/urban_heat_grid.geojson"
    status = read_json(status_file)
    assert status["status"] == "MISSING" and status["expected_paths"]["lst"].endswith("lst_c.tif")
    assert not output.exists()
    assert inspect_heat_grid(output)["status"] == "MISSING"
    assert city_readiness(config)["modules"]["greening"]["status"] == "MISSING"
    raw = tmp_path / "raw_dir"
    raw.mkdir()
    for name, values in (("lst_c.tif", np.full((10, 10), 30.)), ("ndvi.tif", np.full((10, 10), .5))):
        with rasterio.open(raw / name, "w", driver="GTiff", width=10, height=10, count=1,
                           dtype="float32", crs=CRS, transform=TRANSFORM, nodata=-9999) as dst:
            dst.write(values, 1)
    cfg = yaml.safe_load(config.read_text(encoding="utf-8"))
    cfg["urban_heat_grid"]["population_file"] = "population.tif"
    config.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    assert main(["--city", str(config)]) == 0
    assert any("population.tif" in warning for warning in read_json(status_file)["warnings"])
    assert all(row["properties"]["population"] is None for row in read_json(output)["features"])
    result = inspect_heat_grid(output)
    assert result["status"] == "READY" and result["kind"] == "SYNTHETIC"
    readiness = city_readiness(config)["modules"]["greening"]
    assert readiness["status"] == "READY" and readiness["scope"] == "inspection_only"
    assert not (tmp_path / "inputs_dir/greening_candidates.geojson").exists()


def test_build_reports_grid_readiness_even_when_city_raw_missing(tmp_path, aoi):
    config = config_for(tmp_path, aoi)
    cfg = load_config(config)
    module = load_build_module()
    qc = {}
    with pytest.raises(module.BuildError, match="nüfus rasterı yok"):
        module.build(cfg, with_flood=False, qc=qc)
    assert qc["steps"]["urban_heat_grid"]["status"] == "MISSING"
    output = tmp_path / "inputs_dir/urban_heat_grid.geojson"
    output.parent.mkdir()
    write_json(grid(aoi), output)
    qc = {}
    with pytest.raises(module.BuildError, match="nüfus rasterı yok"):
        module.build(cfg, with_flood=False, qc=qc)
    assert qc["steps"]["urban_heat_grid"]["status"] == "READY"
