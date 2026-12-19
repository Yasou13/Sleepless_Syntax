"""Sunum eşikleri ve ayrı sağlık bağlamının ağsız, sentetik testleri."""

import shutil
from pathlib import Path

import pytest
import yaml

from resilience.hazards.heat_card import build_heat_card, classify_temperature, main
from resilience.schema import dumps_strict, read_json
from resilience.sources.manifest import sha256_file


FIXTURES = Path(__file__).parent / "fixtures/station_heat"
CSV = "el_raval_observations.csv"
CONTEXT = "thresholds_and_context.yaml"


@pytest.fixture
def inputs(tmp_path):
    shutil.copyfile(FIXTURES / "synthetic_observations.csv", tmp_path / CSV)
    shutil.copyfile(FIXTURES / "synthetic_context.yaml", tmp_path / CONTEXT)
    return tmp_path


def build(inputs):
    return build_heat_card(inputs, kind="SYNTHETIC", city_id="synthetic_station", generated_at="2000-01-01T00:00:00Z")


@pytest.mark.parametrize(("value", "label"), [
    (34.2, "elverişli"), (34.3, "elverişli"), (34.30001, "referans"),
    (36.29999, "referans"), (36.3, "referans"), (36.30001, "stres"),
])
def test_inclusive_boundaries(value, label):
    thresholds = yaml.safe_load((FIXTURES / "synthetic_context.yaml").read_text(encoding="utf-8"))["thresholds"]
    assert classify_temperature(value, thresholds) == label


def test_classification_uses_configured_thresholds():
    thresholds = yaml.safe_load((FIXTURES / "synthetic_context.yaml").read_text(encoding="utf-8"))["thresholds"]
    thresholds.update(favorable_max=10, reference_max=20)
    assert classify_temperature(10, thresholds) == "elverişli"
    assert classify_temperature(20, thresholds) == "referans"
    assert classify_temperature(34.3, thresholds) == "stres"


def test_card_sections_and_strict_provenance(inputs):
    card = build(inputs)
    assert card["schema_version"] == "2" and card["kind"] == "SYNTHETIC"
    assert card["source_kinds"] == ["SYNTHETIC"] and card["status"] == "DEGRADED"
    obs = card["heat_observation"]
    assert obs["heading"] == "Isı gözlemi"
    assert obs["station"]["geometry"] is None and obs["station"]["presentation"] == "table"
    assert [row["classification"]["label"] for row in obs["rows"]] == ["elverişli", "referans", "stres"]
    assert all(row["classification"]["kind"] == "SYNTHETIC" for row in obs["rows"])
    assert "sunum etiketi" in obs["classification_description"]
    access = card["cooling_access"]
    assert access["heading"] == "Serinlemeye erişim" and access["reason"] == "henüz hesaplanmadı"
    health = card["health_context"]
    assert health["heading"] == "Sağlık bağlamı" and health["geographic_scope"] == "Sentetik şehir geneli"
    assert health["estimate_value"] == 20 and health["confidence_interval_95"] == [10, 30]
    assert health["kind"] == "SYNTHETIC"
    for record in card["provenance"]:
        assert {"url", "version", "units", "resolution", "crs", "license", "sha256", "status", "limitations"} <= record.keys()
        assert record["sha256"] == sha256_file(record["path"])
    dumps_strict(card)


@pytest.mark.parametrize("missing", [(CSV,), (CONTEXT,), (CSV, CONTEXT)])
def test_missing_files_are_explicit(inputs, missing):
    for name in missing:
        (inputs / name).unlink()
    card = build(inputs)
    assert card["status"] == "MISSING" and card["reason"] and card["real_data_status"] == "NOT MET"
    if CSV in missing:
        assert card["heat_observation"]["rows"] == []
    if CONTEXT in missing:
        assert card["health_context"]["status"] == "MISSING"
        assert all(row["classification"] is None for row in card["heat_observation"]["rows"])
    dumps_strict(card)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), True, 40])
def test_invalid_thresholds_do_not_classify(inputs, value):
    path = inputs / CONTEXT
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["thresholds"]["favorable_max"] = value
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    card = build(inputs)
    assert card["status"] == "MISSING" and card["validation"]["context"]["errors"]
    assert all(row["classification"] is None for row in card["heat_observation"]["rows"])
    assert card["health_context"]["estimate_value"] == 20
    dumps_strict(card)


def test_invalid_health_does_not_affect_observation_classes(inputs):
    path = inputs / CONTEXT
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["health_context"]["estimate_value"] = float("inf")
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    card = build(inputs)
    assert card["health_context"]["status"] == "MISSING"
    assert "estimate_value" not in card["health_context"]
    assert card["heat_observation"]["rows"][0]["classification"]["label"] == "elverişli"
    dumps_strict(card)


def test_cli_writes_missing_card(tmp_path):
    output = tmp_path / "out" / "card.json"
    assert main(["--inputs", str(tmp_path / "absent"), "--out", str(output)]) == 1
    assert read_json(output)["status"] == "MISSING"


def test_synthetic_card_cannot_use_real_city_id(inputs):
    with pytest.raises(ValueError, match="gerçek şehir"):
        build_heat_card(inputs, kind="SYNTHETIC")
