"""Ağ kullanılmadan tarihsel deprem kataloğu ve şehir paketi bağlantısı."""

import shutil
from pathlib import Path

import pytest
import yaml

from resilience.sources.earthquake_catalog import build_earthquake_catalog, main
from resilience.schema import ContractError, dumps_strict, read_json
from resilience.sources.city import load_city, load_config
from resilience.sources.manifest import sha256_file
from tests.conftest import ROOT, SMALL_CORE, load_build_module, make_raw_city


FIXTURES = Path(__file__).parent / "fixtures" / "earthquake"


def synthetic_config(path):
    return {
        "city_id": "synthetic_test", "core_bbox": SMALL_CORE, "buffer_m": 500,
        "metric_crs": "EPSG:25830", "timezone": "Europe/Istanbul",
        "paths": {"raw_dir": str(path.parent)},
        "sources": {"earthquake": {"path": path.name, "kind": "SYNTHETIC", "format": "auto",
                                   "license": "CC0-1.0", "version": "test-v1"}},
        "earthquake": {"magnitude_threshold": 4.0},
    }


@pytest.mark.parametrize("provider", ["usgs", "afad"])
def test_catalog_formats_filter_core_and_metric_buffer(provider):
    path = FIXTURES / f"synthetic_{provider}.csv"
    cfg = synthetic_config(path)
    result = build_earthquake_catalog(cfg)
    assert result["schema_version"] == "2"
    assert result["hazard_type"] == "earthquake"
    assert result["layer_type"] == "historical_epicenters"
    assert result["kind"] == "SYNTHETIC" and result["source_kinds"] == ["SYNTHETIC"]
    assert result["status"] == "DEGRADED" and result["real_data_status"] == "NOT MET"
    assert result["export_crs"] == "EPSG:4326"
    assert result["provenance"]["format"] == provider
    assert result["provenance"]["sha256"] == sha256_file(path)
    assert result["summary"] == {
        "catalog_event_count": 4, "excluded_non_earthquake_count": int(provider == "usgs"),
        "event_count": 3, "core_event_count": 2, "buffer_only_event_count": 1,
        "outside_event_count": 1, "max_magnitude": 4.2, "events_at_or_above_threshold": 2,
        "min_depth_km": 5.0, "max_depth_km": 10.0,
        "catalog_first_event_date": "2020-01-01T08:00:00+00:00",
        "catalog_last_event_date": "2020-01-04T08:00:00+00:00",
        "first_event_date": "2020-01-01T08:00:00+00:00", "last_event_date": "2020-01-03T08:00:00+00:00",
    }
    assert [feature["properties"]["event_id"] for feature in result["features"]] == [
        "synthetic_1", "synthetic_2", "synthetic_3"]
    assert result["features"][0]["geometry"] == {"type": "Point", "coordinates": [-0.405, 39.442]}
    assert result["features"][0]["properties"]["depth_km"] == 7
    assert [f["properties"]["in_core"] for f in result["features"]] == [True, True, False]
    assert all(f["properties"]["kind"] == "SYNTHETIC" for f in result["features"])
    dumps_strict(result)

    cfg["buffer_m"] = 0
    assert build_earthquake_catalog(cfg)["summary"]["event_count"] == 2


def test_afad_localized_header_and_decimal_comma(tmp_path):
    path = tmp_path / "synthetic.csv"
    path.write_text("Tarih(TS);Enlem;Boylam;Derinlik(km);Büyüklük;Tip;EventID;kind\n"
                    "01.01.2020 11:00:00;39,442;-0,405;7,5;4,2;ML;synthetic_1;SYNTHETIC\n",
                    encoding="utf-8-sig")
    result = build_earthquake_catalog(synthetic_config(path))
    assert result["summary"]["event_count"] == 1
    properties = result["features"][0]["properties"]
    assert properties["date"] == "2020-01-01T08:00:00+00:00"
    assert properties["depth_km"] == 7.5 and properties["magnitude"] == 4.2
    assert properties["magnitude_type"] == "ML"


def test_valid_catalog_with_no_matching_events_is_not_missing():
    cfg = synthetic_config(FIXTURES / "synthetic_usgs.csv")
    cfg.update(core_bbox=[-0.6, 39.7, -0.5, 39.8])
    result = build_earthquake_catalog(cfg)
    assert result["status"] == "DEGRADED"
    assert result["summary"]["event_count"] == 0
    assert result["summary"]["max_magnitude"] is None
    assert result["summary"]["events_at_or_above_threshold"] == 0
    assert result["features"] == []


@pytest.mark.parametrize("content", [
    None, "", "time,latitude,longitude,depth,mag\n", "time,latitude,longitude,mag\n",
    "time,latitude,longitude,depth,mag\n2020-01-01,39.442,-0.405,,4\n",
    "time,latitude,longitude,depth,mag\n2020-01-01,39.442,-0.405,7,NaN\n",
    "time,latitude,longitude,depth,mag\n2020-01-01,95,-0.405,7,4\n",
    "time,latitude,longitude,depth,mag\nnot-a-date,39.442,-0.405,7,4\n",
    "time,latitude,longitude,depth,mag\n2020-01-01,39.442,-0.405,7,4\n2020-01-02,39.442,-0.402,7,\n",
    "time,latitude,longitude,depth,mag,id\n2020-01-01,39.442,-0.405,7,4,synthetic_1\n"
    "2020-01-02,39.442,-0.405,7,4,synthetic_1\n",
])
def test_missing_or_incomplete_catalog_has_unknown_metrics(tmp_path, content):
    path = tmp_path / "synthetic.csv"
    if content is not None:
        path.write_text(content, encoding="utf-8")
    result = build_earthquake_catalog(synthetic_config(path))
    assert result["status"] == "MISSING" and result["real_data_status"] == "NOT MET"
    assert result["summary"] is None and result["features"] == [] and result["source_kinds"] == []
    assert result["reason"]
    assert result["provenance"]["status"] == ("missing" if content is None else "failed")
    assert result["provenance"]["sha256"] == (None if content is None else sha256_file(path))
    dumps_strict(result)


def test_fixture_cannot_be_labeled_observed():
    cfg = synthetic_config(FIXTURES / "synthetic_usgs.csv")
    cfg["sources"]["earthquake"]["kind"] = "OBSERVED"
    result = build_earthquake_catalog(cfg)
    assert result["status"] == "MISSING" and "kind" in result["reason"]
    assert result["features"] == []


def test_invalid_config_threshold_rejected():
    cfg = synthetic_config(FIXTURES / "synthetic_usgs.csv")
    cfg["earthquake"]["magnitude_threshold"] = float("inf")
    with pytest.raises(ContractError, match="magnitude_threshold"):
        build_earthquake_catalog(cfg)


def test_manisa_missing_catalog_reported_even_without_city_package(tmp_path):
    cfg = load_config(ROOT / "configs" / "manisa_center.yaml")
    cfg["paths"].update(raw_dir=str(tmp_path / "raw"), processed_dir=str(tmp_path / "processed"),
                        reports_dir=str(tmp_path / "reports"))
    cfg_path = tmp_path / "manisa.yaml"
    cfg_path.write_text(yaml.safe_dump(cfg), encoding="utf-8")

    output = tmp_path / "catalog.geojson"
    assert main(["--city", str(cfg_path), "--out", str(output)]) == 1
    result = read_json(output)
    assert result["city_id"] == "manisa_center"
    assert result["status"] == "MISSING" and result["real_data_status"] == "NOT MET"
    assert result["summary"] is None
    assert load_build_module().main(["--city", str(cfg_path)]) == 1
    qc = read_json(tmp_path / "reports" / "qc_report.json")
    assert qc["steps"]["earthquake"]["status"] == "MISSING"
    assert qc["steps"]["earthquake"]["real_data_status"] == "NOT MET"
    assert not (tmp_path / "processed" / "manifest.json").exists()


def test_city_build_registers_earthquake_layer_and_replaces_stale_data(tmp_path):
    cfg = load_config(make_raw_city(tmp_path))
    del cfg["sources"]["flood"]
    path = tmp_path / "raw" / "synthetic_usgs.csv"
    shutil.copyfile(FIXTURES / path.name, path)
    cfg["sources"]["earthquake"] = synthetic_config(path)["sources"]["earthquake"]
    build = load_build_module().build
    qc = build(cfg)
    assert qc["status"] == "ok"
    assert qc["steps"]["earthquake"]["status"] == "DEGRADED"
    relative = qc["steps"]["earthquake"]["layer_file"]
    output = Path(cfg["paths"]["processed_dir"]) / relative
    layer = read_json(output)
    assert layer["summary"]["event_count"] == 3
    assert layer["city_id"] == "synthetic_test"
    datasets = {record.id: record for record in load_city(cfg["paths"]["processed_dir"]).manifest.datasets}
    assert datasets["earthquake_catalog"].kind == "SYNTHETIC"
    assert datasets["earthquake_catalog"].sha256 == sha256_file(path)
    assert datasets[relative].kind == "SYNTHETIC" and datasets[relative].sha256 == sha256_file(output)

    path.unlink()
    qc = build(cfg)
    layer = read_json(output)
    assert qc["steps"]["earthquake"]["status"] == "MISSING"
    assert layer["summary"] is None and layer["features"] == []
    datasets = {record.id: record for record in load_city(cfg["paths"]["processed_dir"]).manifest.datasets}
    assert datasets["earthquake_catalog"].status == "missing"
    assert datasets[relative].status == "missing"
