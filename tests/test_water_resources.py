"""Ağsız sentetik envanter, doluluk serisi ve şehir paketi testleri."""
from pathlib import Path
import shutil

import pytest
import yaml

from resilience.schema import ContractError, dumps_strict, read_json
from resilience.sources.city import load_city, load_config
from resilience.sources.manifest import sha256_file
from resilience.sources.water_resources import load_water_resources, main
from tests.conftest import ROOT, load_build_module, make_raw_city


FIXTURES = Path(__file__).parent / "fixtures" / "water"
FILES = ("su_kaynaklari.csv", "baraj_doluluk.csv")


def synthetic_config(path=FIXTURES):
    return {"city_id": "synthetic_water", "core_bbox": [27.33, 38.57, 27.52, 38.67],
            "paths": {"raw_dir": str(path)},
            "water": {"kind": "SYNTHETIC", "resources_path": FILES[0], "levels_path": FILES[1],
                      "coordinate_bounds": [26.5, 38.0, 29.5, 39.5], "frequency": "auto",
                      "critical_thresholds": {"fill_pct": 50, "level_m": 9}}}


@pytest.fixture
def local_catalog(tmp_path):
    for name in FILES:
        shutil.copyfile(FIXTURES / name, tmp_path / name)
    return tmp_path


def _by_id(result):
    return {resource["reservoir_id"]: resource for resource in result["resources"]}


def _append(path, line):
    with path.open("a", encoding="utf-8") as stream:
        stream.write("\n" + line + "\n")


def test_valid_monthly_weekly_series_and_city_summary():
    result = load_water_resources(synthetic_config())
    assert result["schema_version"] == "2" and result["kind"] == "SYNTHETIC"
    assert result["source_kinds"] == ["SYNTHETIC"]
    assert result["status"] == "DEGRADED" and result["real_data_status"] == "NOT MET"
    assert result["sources"] == ["SYNTHETIC inventory", "SYNTHETIC monthly", "SYNTHETIC weekly"]
    assert result["validation"]["resources"]["valid_rows"] == 5
    assert result["validation"]["levels"]["valid_rows"] == 11
    assert all(report["invalid_row_count"] == 0 for report in result["validation"].values())
    assert [source["sha256"] for source in result["provenance"]] == [sha256_file(FIXTURES / name) for name in FILES]

    resources = _by_id(result)
    a = resources["synthetic_a"]
    assert a["quality"]["series_length"] == 3
    assert a["quality"]["missing_month_count"] == 1
    assert a["quality"]["missing_week_count"] is None
    assert a["quality"]["gaps"] == [{"start": "2020-03", "end": "2020-03", "count": 1}]
    metrics = a["metrics"]["fill_pct"]
    assert metrics["last_value"] == 30 and metrics["last_date"] == "2020-04"
    assert (metrics["mean"], metrics["min"], metrics["max"]) == pytest.approx((50, 30, 70))
    assert metrics["trend"]["slope"] == pytest.approx(-90 / 7)
    assert metrics["trend"]["unit"] == "yüzde puan/ay"
    assert metrics["threshold"] == {"value": 50, "kind": "SCENARIO", "label": "varsayımsal"}
    assert metrics["below_threshold_count"] == 1 and metrics["below_threshold_count_unit"] == "ay"

    b = resources["synthetic_b"]
    assert b["in_core"] is False
    assert b["series"][1]["fill_pct"] == 60
    assert "fill_pct_from_volume_and_capacity" in b["series"][1]["flags"]
    assert any(note["code"] == "outside_city_bbox" for note in result["validation"]["resources"]["notes"])

    e = resources["synthetic_e"]
    assert e["quality"]["frequency"] == "weekly" and e["quality"]["missing_week_count"] == 1
    assert e["quality"]["gaps"] == [{"start": "2020-W02", "end": "2020-W02", "count": 1}]
    assert e["metrics"]["level_m"]["trend"] == {"slope": pytest.approx(-1), "unit": "m/hafta"}
    assert e["metrics"]["level_m"]["below_threshold_count"] == 2
    assert e["metrics"]["fill_pct"]["last_value"] is None
    assert "no_observations" in e["metrics"]["fill_pct"]["flags"]

    assert resources["synthetic_c"]["service_status"] == "doğrulanmadı"
    city = result["city_summary"]
    assert city["serving_resource_ids"] == ["synthetic_a", "synthetic_b", "synthetic_e"]
    assert city["unverified_resource_ids"] == ["synthetic_c"] and city["not_serving_resource_ids"] == ["synthetic_d"]
    assert city["reservoir_ids"] == ["synthetic_a", "synthetic_b"]
    assert city["date"] == "2020-04" and city["fill_pct"] == pytest.approx(37.5)
    dumps_strict(result)


def test_threshold_not_configured_does_not_calculate_count():
    cfg = synthetic_config()
    cfg["water"]["critical_thresholds"] = {"fill_pct": None}
    metrics = _by_id(load_water_resources(cfg))["synthetic_a"]["metrics"]["fill_pct"]
    assert metrics["threshold"] is None and metrics["below_threshold_count"] is None
    assert "threshold_not_configured" in metrics["flags"]


@pytest.mark.parametrize("missing", [(FILES[0],), (FILES[1],), FILES])
def test_missing_files_are_explicit(local_catalog, missing):
    for name in missing:
        (local_catalog / name).unlink()
    result = load_water_resources(synthetic_config(local_catalog))
    assert result["status"] == "MISSING" and result["real_data_status"] == "NOT MET"
    assert result["city_summary"] is None
    for name in missing:
        assert str(local_catalog / name) in result["reason"]
    assert all(resource["metrics"] is None for resource in result["resources"])
    dumps_strict(result)


@pytest.mark.parametrize("content", ["", "date,reservoir_id,fill_pct,volume_hm3,source\n",
                                     "date,reservoir_id,fill_pct,volume_hm3\n2020-01,synthetic_a,50,5\n"])
def test_empty_series_or_missing_header(local_catalog, content):
    (local_catalog / FILES[1]).write_text(content, encoding="utf-8")
    result = load_water_resources(synthetic_config(local_catalog))
    assert result["status"] == "MISSING" and result["city_summary"] is None
    assert result["validation"]["levels"]["status"] == "failed"
    assert all(r["metrics"] is None and r["quality"]["series_length"] == 0 for r in result["resources"])


@pytest.mark.parametrize("row, message", [
    ("2020-05,synthetic_a,101,5,SYNTHETIC monthly,", "fill_pct"),
    ("2020-05,synthetic_a,-1,5,SYNTHETIC monthly,", "fill_pct"),
    ("2020-05,synthetic_a,NaN,5,SYNTHETIC monthly,", "fill_pct"),
    ("2020-05,synthetic_a,55,Infinity,SYNTHETIC monthly,", "volume_hm3"),
    ("2020-05,synthetic_a,55,5,,", "source boş"),
    ("2020-05,synthetic_missing,55,5,SYNTHETIC monthly,", "eşleşmeyen reservoir_id"),
    ("2020-02-30,synthetic_a,55,5,SYNTHETIC monthly,", "day is out of range"),
    ("2020-5,synthetic_a,55,5,SYNTHETIC monthly,", "YYYY-MM"),
    ("2020-05,synthetic_a,,,SYNTHETIC monthly,", "değeri gerekli"),
    ("2020-05,synthetic_a,55,5,SYNTHETIC monthly", "sütun sayısı"),
    (",,,,,", "eşleşmeyen reservoir_id"),
])
def test_bad_measurement_counted_and_reported(local_catalog, row, message):
    _append(local_catalog / FILES[1], row)
    result = load_water_resources(synthetic_config(local_catalog))
    report = result["validation"]["levels"]
    assert report["status"] == "partial" and report["invalid_row_count"] == 1
    assert report["valid_rows"] == 11 and report["rows_read"] == 12
    assert len(report["errors"]) == 1 and message in report["errors"][0]["message"]
    assert result["real_data_status"] == "NOT MET"
    assert "partial_input" in result["city_summary"]["flags"]
    dumps_strict(result)


def test_duplicate_date_and_reservoir_both_rejected(local_catalog):
    _append(local_catalog / FILES[1], "2020-02,synthetic_a,80,8,SYNTHETIC duplicate,")
    result = load_water_resources(synthetic_config(local_catalog))
    report = result["validation"]["levels"]
    assert report["invalid_row_count"] == 2
    assert all("yinelenen (date, reservoir_id)" in error["message"] for error in report["errors"])
    assert [v["date"] for v in _by_id(result)["synthetic_a"]["series"]] == ["2020-01", "2020-04"]


def test_date_order_reported_and_series_sorted(local_catalog):
    _append(local_catalog / FILES[1], "2019-12,synthetic_a,75,7.5,SYNTHETIC monthly,")
    result = load_water_resources(synthetic_config(local_catalog))
    report = result["validation"]["levels"]
    assert report["invalid_row_count"] == 0
    assert report["warnings"][0]["code"] == "date_out_of_order"
    assert _by_id(result)["synthetic_a"]["series"][0]["date"] == "2019-12"


def test_coordinate_swap_rejected_with_separate_warning(local_catalog):
    _append(local_catalog / FILES[0], "synthetic_swap,SYNTHETIC Swap,baraj,38.6,27.4,10,true,,SYNTHETIC inventory")
    _append(local_catalog / FILES[0], "synthetic_out,SYNTHETIC Outside,baraj,30.0,38.6,10,true,,SYNTHETIC inventory")
    result = load_water_resources(synthetic_config(local_catalog))
    report = result["validation"]["resources"]
    assert report["invalid_row_count"] == 2
    assert report["warnings"][0]["code"] == "coordinates_swapped"
    assert len(report["errors"]) == 2
    assert "synthetic_swap" not in _by_id(result) and "synthetic_out" not in _by_id(result)


def test_inventory_mandatory_source_and_duplicate_id(local_catalog):
    _append(local_catalog / FILES[0], "synthetic_empty,SYNTHETIC No source,baraj,27.4,38.6,10,true,,")
    _append(local_catalog / FILES[0], "synthetic_c,SYNTHETIC Duplicate,baraj,27.4,38.6,10,true,,SYNTHETIC inventory")
    result = load_water_resources(synthetic_config(local_catalog))
    report = result["validation"]["resources"]
    assert report["invalid_row_count"] == 3
    assert any("source boş" in issue["message"] for issue in report["errors"])
    assert sum("yinelenen reservoir_id" in issue["message"] for issue in report["errors"]) == 2
    assert "synthetic_c" not in _by_id(result)
    assert any("eşleşmeyen reservoir_id: synthetic_c" in issue["message"] for issue in result["validation"]["levels"]["errors"])


def test_malformed_csv_reported_without_partial_series(local_catalog):
    _append(local_catalog / FILES[1], '2020-05,synthetic_a,40,4,"SYNTHETIC unclosed')
    result = load_water_resources(synthetic_config(local_catalog))
    report = result["validation"]["levels"]
    assert result["status"] == "MISSING" and report["status"] == "failed"
    assert report["rows_read"] == report["invalid_row_count"] == 12
    assert report["errors"][0]["code"] == "csv_invalid"
    assert all(resource["metrics"] is None for resource in result["resources"])


def test_groundwater_alternative_column_and_missing_metrics(local_catalog):
    (local_catalog / FILES[1]).write_text("date,reservoir_id,volume_hm3,source,level_m\n"
                                         "2020-01-01,synthetic_e,,SYNTHETIC weekly,10\n"
                                         "2020-01-15,synthetic_e,,SYNTHETIC weekly,8\n", encoding="utf-8")
    result = load_water_resources(synthetic_config(local_catalog))
    assert result["validation"]["levels"]["valid_rows"] == 2
    assert _by_id(result)["synthetic_a"]["metrics"] is None
    e = _by_id(result)["synthetic_e"]
    assert e["metrics"]["level_m"]["last_value"] == 8
    assert e["metrics"]["fill_pct"]["last_value"] is None
    assert result["city_summary"]["fill_pct"] is None
    assert "no_common_fill_date" in result["city_summary"]["flags"]


def test_configured_daily_gap_and_threshold_count(local_catalog):
    (local_catalog / FILES[1]).write_text("date,reservoir_id,fill_pct,volume_hm3,source\n"
                                         "2020-01-01,synthetic_a,45,4.5,SYNTHETIC daily\n"
                                         "2020-01-03,synthetic_a,40,4,SYNTHETIC daily\n", encoding="utf-8")
    cfg = synthetic_config(local_catalog)
    cfg["water"]["frequency"] = "daily"
    a = _by_id(load_water_resources(cfg))["synthetic_a"]
    assert a["quality"]["missing_day_count"] == 1
    assert a["quality"]["gaps"] == [{"start": "2020-01-02", "end": "2020-01-02", "count": 1}]
    assert a["metrics"]["fill_pct"]["below_threshold_count"] == 2
    assert a["metrics"]["fill_pct"]["trend"]["slope"] == pytest.approx(-2.5)


def test_finite_input_cannot_emit_infinite_trend(local_catalog):
    (local_catalog / FILES[1]).write_text("date,reservoir_id,fill_pct,volume_hm3,source,level_m\n"
                                         "2020-01-01,synthetic_e,,,SYNTHETIC daily,-1e308\n"
                                         "2020-01-02,synthetic_e,,,SYNTHETIC daily,1e308\n", encoding="utf-8")
    result = load_water_resources(synthetic_config(local_catalog))
    metric = _by_id(result)["synthetic_e"]["metrics"]["level_m"]
    assert metric["mean"] == 0 and metric["trend"]["slope"] is None
    assert "trend_not_finite" in metric["flags"]
    dumps_strict(result)


def test_missing_capacity_disables_weighted_city_metric(local_catalog):
    path = local_catalog / FILES[0]
    path.write_text(path.read_text(encoding="utf-8").replace("27.8,38.6,30,true", "27.8,38.6,,true"), encoding="utf-8")
    result = load_water_resources(synthetic_config(local_catalog))
    assert result["city_summary"]["fill_pct"] is None
    assert "missing_capacity" in result["city_summary"]["flags"]


def test_semicolon_decimal_comma_and_zero_capacity(local_catalog):
    (local_catalog / FILES[0]).write_text(
        "reservoir_id;name;type;lon;lat;capacity_hm3;serves_city;share_pct;source\n"
        "synthetic_zero;SYNTHETIC Reservoir;baraj;27,4;38,6;0;true;;SYNTHETIC inventory\n", encoding="utf-8")
    (local_catalog / FILES[1]).write_text("date;reservoir_id;fill_pct;volume_hm3;source\n"
                                         "2020-01;synthetic_zero;;2,5;SYNTHETIC monthly\n", encoding="utf-8")
    result = load_water_resources(synthetic_config(local_catalog))
    resource = _by_id(result)["synthetic_zero"]
    assert resource["capacity_hm3"] == 0 and resource["lon"] == 27.4
    assert resource["metrics"]["volume_hm3"]["last_value"] == 2.5
    assert resource["metrics"]["fill_pct"]["last_value"] is None
    assert "fill_pct_capacity_unavailable" in resource["series"][0]["flags"]
    assert result["city_summary"]["fill_pct"] is None
    assert "nonpositive_capacity" in result["city_summary"]["flags"]


def test_observed_config_does_not_accept_synthetic_source():
    cfg = synthetic_config()
    cfg["water"]["kind"] = "OBSERVED"
    result = load_water_resources(cfg)
    assert result["status"] == "MISSING" and result["source_kinds"] == []
    assert any("SYNTHETIC" in issue["message"] for issue in result["validation"]["resources"]["errors"])


def test_invalid_config_threshold():
    cfg = synthetic_config()
    cfg["water"]["critical_thresholds"]["fill_pct"] = float("inf")
    with pytest.raises(ContractError, match="critical_thresholds.fill_pct"):
        load_water_resources(cfg)


def test_manisa_missing_water_report_without_base_package(tmp_path):
    cfg = load_config(ROOT / "configs" / "manisa_center.yaml")
    cfg["paths"].update(raw_dir=str(tmp_path / "raw"), processed_dir=str(tmp_path / "processed"),
                        reports_dir=str(tmp_path / "reports"))
    cfg_path = tmp_path / "manisa.yaml"
    cfg_path.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    output = tmp_path / "water.json"
    assert main(["--city", str(cfg_path), "--out", str(output)]) == 1
    result = read_json(output)
    assert result["city_id"] == "manisa_center" and result["status"] == "MISSING"
    assert result["real_data_status"] == "NOT MET" and result["city_summary"] is None
    assert load_build_module().main(["--city", str(cfg_path)]) == 1  # mevcut ham nüfus eksiği
    qc = read_json(tmp_path / "reports" / "qc_report.json")
    assert qc["steps"]["water"]["status"] == "MISSING"
    assert qc["steps"]["water"]["real_data_status"] == "NOT MET"
    assert "nüfus rasterı yok" in qc["error"]
    assert not (tmp_path / "processed" / "manifest.json").exists()


def test_city_build_water_data_and_missing_water_do_not_stop_build(tmp_path):
    cfg = load_config(make_raw_city(tmp_path))
    del cfg["sources"]["flood"]
    raw = Path(cfg["paths"]["raw_dir"])
    for name in FILES:
        shutil.copyfile(FIXTURES / name, raw / name)
    cfg["water"] = synthetic_config(raw)["water"]
    build = load_build_module().build
    qc = build(cfg)
    assert qc["status"] == "ok" and qc["steps"]["water"]["status"] == "DEGRADED"
    output = Path(cfg["paths"]["processed_dir"]) / qc["steps"]["water"]["data_file"]
    result = read_json(output)
    assert result["city_id"] == "synthetic_test" and result["city_summary"]["fill_pct"] == pytest.approx(37.5)
    datasets = {record.id: record for record in load_city(cfg["paths"]["processed_dir"]).manifest.datasets}
    assert datasets["water_resources"].kind == "SYNTHETIC"
    assert datasets["water_levels"].sha256 == sha256_file(raw / FILES[1])
    assert datasets[output.name].sha256 == sha256_file(output)

    (raw / FILES[1]).unlink()
    qc = build(cfg)
    assert qc["status"] == "ok" and qc["steps"]["water"]["status"] == "MISSING"
    assert read_json(output)["city_summary"] is None
    datasets = {record.id: record for record in load_city(cfg["paths"]["processed_dir"]).manifest.datasets}
    assert datasets["water_levels"].status == "missing" and datasets[output.name].status == "missing"
