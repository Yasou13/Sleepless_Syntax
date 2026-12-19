"""İstasyon yükleyicisinin ağsız, sentetik CSV testleri."""

import csv
from pathlib import Path

import pytest

from resilience.schema import dumps_strict
from resilience.sources.manifest import sha256_file
from resilience.sources.station_observations import load_station_observations


FIXTURE = Path(__file__).parent / "fixtures/station_heat/synthetic_observations.csv"


def load(path=FIXTURE):
    return load_station_observations(path, kind="SYNTHETIC")


@pytest.fixture
def csv_rows():
    with FIXTURE.open(encoding="utf-8", newline="") as stream:
        return list(csv.reader(stream))


def save(tmp_path, rows):
    path = tmp_path / "synthetic.csv"
    with path.open("w", encoding="utf-8", newline="") as stream:
        csv.writer(stream).writerows(rows)
    return path


def test_valid_observations_and_provenance():
    result = load()
    assert result["validation"]["status"] == "provided"
    assert result["validation"]["valid_rows"] == 3
    assert result["validation"]["errors"] == []
    assert [row["value"] for row in result["rows"]] == [34.3, 36.3, 36.4]
    assert all(row["kind"] == "SYNTHETIC" and row["unit"] == "°C" for row in result["rows"])
    assert result["rows"][0]["sample_count"] is None
    assert result["rows"][0]["variable_code"] is None
    record = result["provenance"]
    assert record["sha256"] == sha256_file(FIXTURE)
    assert record["source_urls"] == [row["source_url"] for row in result["rows"]]
    assert record["crs"] is None and record["download_status"] == "not_attempted"
    dumps_strict(result)


@pytest.mark.parametrize(("column", "value", "code"), [
    ("date", "2000-7-01", "invalid_date"),
    ("date", "2000-02-30", "invalid_date"),
    ("date", "20000701", "invalid_date"),
    ("unit", "°F", "invalid_unit"),
    ("quality_flag", "", "invalid_quality"),
    ("quality_flag", "suspect", "invalid_quality"),
    ("quality_flag", "unknown", "invalid_quality"),
    ("source_url", " ", "missing_value"),
    ("value", "NaN", "invalid_value"),
    ("value", "Infinity", "invalid_value"),
    ("value", "", "invalid_value"),
])
def test_invalid_rows_are_reported(tmp_path, csv_rows, column, value, code):
    csv_rows[1][csv_rows[0].index(column)] = value
    result = load(save(tmp_path, csv_rows))
    assert result["validation"]["status"] == "partial"
    assert result["validation"]["rows_read"] == 3
    assert result["validation"]["invalid_row_count"] == 1
    assert any(e["line"] == 2 and e["code"] == code for e in result["validation"]["errors"])
    assert len(result["rows"]) == 2
    dumps_strict(result)


def test_duplicate_dates_exclude_both(tmp_path, csv_rows):
    csv_rows.append(list(csv_rows[1]))
    result = load(save(tmp_path, csv_rows))
    assert [row["date"] for row in result["rows"]] == ["2000-07-02", "2000-07-03"]
    assert [e["line"] for e in result["validation"]["errors"] if e["code"] == "duplicate_date"] == [2, 5]


def test_missing_column_and_wrong_column_count(tmp_path, csv_rows):
    short = [row[:-1] for row in csv_rows]
    short[0].remove("source_url")
    result = load(save(tmp_path, short))
    assert result["validation"]["status"] == "failed"
    assert "source_url" in result["validation"]["reason"]
    csv_rows[1].pop()
    result = load(save(tmp_path, csv_rows))
    assert result["validation"]["status"] == "partial"
    assert result["validation"]["errors"][0]["code"] == "column_count"


def test_missing_file(tmp_path):
    result = load(tmp_path / "missing.csv")
    assert result["validation"]["status"] == "missing"
    assert result["validation"]["reason"]
    assert result["rows"] == [] and result["provenance"]["sha256"] is None


def test_synthetic_rows_cannot_be_loaded_as_observed():
    result = load_station_observations(FIXTURE)
    assert result["validation"]["status"] == "failed" and result["rows"] == []


def test_mix_of_multiple_stations_is_rejected(tmp_path, csv_rows):
    csv_rows[2][csv_rows[0].index("station_id")] = "SYN2"
    result = load(save(tmp_path, csv_rows))
    assert result["validation"]["status"] == "failed" and result["rows"] == []
    assert any(e["code"] == "mixed_station" for e in result["validation"]["errors"])
