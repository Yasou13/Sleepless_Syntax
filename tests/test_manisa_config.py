"""İki şehir için ortak config/paket girişleri ve ağsız v2 fixture raporu."""
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
import yaml
from pyproj import CRS

from resilience.cli import main as cli_main
from resilience.evaluate import validate_report
from resilience.geo.preprocess import buffered_polygons, core_polygon, to_metric
from resilience.schema import read_json
from resilience.sources.city import flood_scenario_paths, load_city, load_config
from tests.conftest import ROOT, load_build_module, make_raw_city


MANISA = ROOT / "configs" / "manisa_center.yaml"
VALENCIA = ROOT / "configs" / "valencia_south.yaml"


def test_manisa_config_parameters():
    cfg = load_config(MANISA)
    assert cfg["city_id"] == "manisa_center"
    assert cfg["core_bbox"] == [27.33, 38.57, 27.52, 38.67]
    assert cfg["buffer_m"] == 3000
    assert cfg["metric_crs"] == "EPSG:32635"
    assert cfg["export_crs"] == "EPSG:4326"
    assert ZoneInfo(cfg["timezone"]).key == "Europe/Istanbul"
    assert cfg["service_threshold_min"] == 30
    assert cfg["sources"]["population"]["kind"] == "MODEL_ESTIMATE"
    assert cfg["sources"]["osm"]["kind"] == "OBSERVED"
    assert "flood" not in cfg["sources"]


@pytest.mark.parametrize("config_path", [MANISA, VALENCIA])
def test_city_config_geometry_and_paths(config_path):
    cfg = load_config(config_path)
    west, south, east, north = cfg["core_bbox"]
    assert -180 <= west < east <= 180
    assert -90 <= south < north <= 90

    metric_crs = CRS.from_user_input(cfg["metric_crs"])
    assert metric_crs.is_projected
    assert all(axis.unit_name == "metre" for axis in metric_crs.axis_info)
    area = metric_crs.area_of_use
    assert area.west <= west < east <= area.east
    assert area.south <= south < north <= area.north
    assert CRS.from_user_input(cfg["export_crs"]).to_epsg() == 4326

    core_m = to_metric(core_polygon(cfg), cfg["metric_crs"])
    assert 50 < core_m.area / 1_000_000 < 300  # km², pilot şehir AOI ölçeği
    buffer_m, buffer_ll = buffered_polygons(cfg)
    assert buffer_ll.contains(core_polygon(cfg))
    assert buffer_m.boundary.distance(core_m) == pytest.approx(3000, rel=1e-6)

    assert cfg["city_id"] == config_path.stem
    for key, folder in (("raw_dir", "raw"), ("processed_dir", "processed")):
        assert Path(cfg["paths"][key]) == ROOT / "data" / folder / cfg["city_id"]
    if config_path == MANISA:
        assert cfg["paths"]["reports_dir"] != load_config(VALENCIA)["paths"]["reports_dir"]


@pytest.mark.parametrize("config_path", [MANISA, VALENCIA])
def test_build_and_cli_load_same_config_without_data(config_path, tmp_path):
    cfg = load_config(config_path)
    cfg["paths"].update(raw_dir=str(tmp_path / "raw"),
                        processed_dir=str(tmp_path / "processed"),
                        reports_dir=str(tmp_path / "reports"))
    local_config = tmp_path / config_path.name
    local_config.write_text(yaml.safe_dump(cfg), encoding="utf-8")

    # Gerçek ham veri yokken build başarısızlığı doğru şehir kimliğiyle raporlanır.
    assert load_build_module().main(["--city", str(local_config)]) == 1
    qc = read_json(tmp_path / "reports" / "qc_report.json")
    assert qc["city_id"] == config_path.stem
    assert qc["status"] == "failed"
    assert "nüfus rasterı yok" in qc["error"]
    assert not (tmp_path / "processed" / "manifest.json").exists()

    output = tmp_path / "fixture.json"
    assert cli_main(["run", "--city", str(local_config), "--budget", "1", "--output", str(output)]) == 0
    report = read_json(output)
    validate_report(report)
    assert report["schema_version"] == "2"
    assert report["city_id"] == "tiny_city"
    assert report["data_mode"] == "fixture"
    assert report["real_data_status"] == "NOT MET"
    assert report["source_kinds"] == ["SCENARIO", "SYNTHETIC"]
    assert report["requested_city"] == str(local_config)
    assert report["threshold_s"] == 300
    assert report["chosen_ids"] == ["BC"]
    assert report["before"]["total_pop"] == 360
    assert report["before"]["mapped_pop"] == 350
    assert report["before"]["unmapped_pop"] == 10
    assert [report[stage]["accessible_pop_est"] for stage in ("before", "disrupted", "after")] == [250, 170, 250]


def test_build_without_configured_flood_source(tmp_path):
    # Mevcut sentetik ham veri test üreticisi kullanılır; gerçek şehir adı verilmez.
    cfg = load_config(make_raw_city(tmp_path))
    del cfg["sources"]["flood"]
    cfg["data_years_note"] = "SYNTHETIC test; sel kaynağı yok."

    qc = load_build_module().build(cfg)
    city = load_city(cfg["paths"]["processed_dir"])
    assert qc["status"] == "ok"
    assert city.city_id == "synthetic_test"
    assert cfg["data_years_note"] in city.manifest.notes
    assert any("MISSING" in warning for warning in qc["warnings"])
    assert not flood_scenario_paths(city)
