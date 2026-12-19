"""P2 evidence cards and standalone series forecast tests."""
from __future__ import annotations

import json
from pathlib import Path

from jsonschema import Draft202012Validator

from scripts.forecast_series import run_series_forecast

ROOT = Path(__file__).resolve().parents[1]
EV_DIR = ROOT / "web" / "public" / "data" / "evidence"
SCHEMA = json.loads((ROOT / "web" / "schema" / "evidence.schema.json").read_text(encoding="utf-8"))
VALIDATOR = Draft202012Validator(SCHEMA)


def test_all_evidence_cards_validate_against_schema():
    idx = json.loads((EV_DIR / "index.json").read_text(encoding="utf-8"))
    ids = {c["city_id"] for c in idx["cities"]}
    expected = {"valencia", "manisa", "cape_town", "barcelona", "istanbul", "noto", "buffalo", "kahramanmaras"}
    assert ids == expected
    web_cities = {c["city_id"] for c in json.loads((ROOT / "web" / "public" / "data" / "index.json").read_text(encoding="utf-8"))["cities"]}
    for item in idx["cities"]:
        doc = json.loads((EV_DIR / f"{item['city_id']}.json").read_text(encoding="utf-8"))
        VALIDATOR.validate(doc)
        if doc["app_link"]:
            assert doc["app_link"]["city_id"] in web_cities
        assert doc["sources"]


def test_cape_town_card_is_baseline_only_without_timesfm_row():
    ct = json.loads((EV_DIR / "cape_town.json").read_text(encoding="utf-8"))
    assert ct["evidence_level"] == "series_backtest"
    rows = ct["result_or_gap"]["table"]["rows"]
    assert rows and all("timesfm" not in r[0].lower() for r in rows)


def test_barcelona_and_source_only_cards():
    bcn = json.loads((EV_DIR / "barcelona.json").read_text(encoding="utf-8"))
    txt = json.dumps(bcn, ensure_ascii=False)
    assert "31,4 °C" in txt and "35,5 °C" in txt and "37,3 °C" in txt
    assert "403" in txt and "bekleniyor" in txt
    assert bcn["evidence_level"] == "run_available"
    assert bcn["module_status"] == "DEGRADED"
    assert bcn["app_link"]["city_id"] == "barcelona_ciutat_vella"
    ist = json.loads((EV_DIR / "istanbul.json").read_text(encoding="utf-8"))
    assert ist["evidence_level"] == "run_available"
    assert ist["module_status"] == "READY"
    assert ist["app_link"]["city_id"] == "istanbul_kadikoy_uskudar"
    assert ist.get("map_layer") == "evidence/istanbul_39_ilce.geojson"
    assert (ROOT / "web" / "public" / "data" / ist["map_layer"]).exists()
    for cid in ("noto", "buffalo", "kahramanmaras"):
        doc = json.loads((EV_DIR / f"{cid}.json").read_text(encoding="utf-8"))
        assert doc["evidence_level"] == "source_card"
        assert doc["module_status"] == "SOURCE_ONLY"
        assert doc["app_link"] is None


def test_forecast_series_cli_on_cape_town_csv():
    res = run_series_forecast(
        ROOT / "data" / "inputs" / "cape_town" / "reservoir_levels.csv",
        reservoirs_path=ROOT / "data" / "inputs" / "cape_town" / "reservoirs.csv",
        use_timesfm=False,
    )
    assert res["series_type"] == "reservoir"
    assert res["months"] >= 300
    assert res["timesfm_ran"] is False
    assert res["alarm_status"]["status"] in {"not_crossed_in_horizon", "date_computed", "already_exceeded"}
    assert res["backtest"]["best_by_mae"] is not None
