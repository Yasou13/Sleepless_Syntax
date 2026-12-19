"""Tests for Cape Town forecast-driven phased drought action triggers."""

from __future__ import annotations

import math
from pathlib import Path

from resilience.hazards.drought_triggers import classify_fill_tier, evaluate_drought_triggers
from resilience.schema import read_json

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
DATA_DIR = WEB / "public/data"
CT_DIR = DATA_DIR / "cape_town"


def test_classify_fill_tier_boundaries():
    assert classify_fill_tier(60.0)["tier_id"] == "normal"
    assert classify_fill_tier(59.9)["tier_id"] == "watch"
    assert classify_fill_tier(45.0)["tier_id"] == "watch"
    assert classify_fill_tier(44.9)["tier_id"] == "early_warning"
    assert classify_fill_tier(30.0)["tier_id"] == "early_warning"
    assert classify_fill_tier(29.9)["tier_id"] == "critical_restriction"


def test_evaluate_drought_triggers_unit():
    sample = {
        "city_id": "test_basin",
        "name": "Test Basin",
        "month_count": 3,
        "period": "2025-01 – 2025-03",
        "latest_month": "2025-03",
        "latest_fill_pct": 52.0,
        "series": [
            {"month": "2025-01", "fill_pct": 65.0},
            {"month": "2025-02", "fill_pct": 28.0},
            {"month": "2025-03", "fill_pct": 52.0},
        ],
        "forecast_12m": {
            "model": "test_model",
            "dates": ["2025-04", "2025-05", "2025-06"],
            "point": [62.0, 48.0, 38.0],
            "lo_10": [55.0, 40.0, 25.0],
            "hi_90": [70.0, 56.0, 46.0],
        },
    }
    res = evaluate_drought_triggers(sample, timesfm_ran=False)
    assert res["kind"] == "SCENARIO"
    assert res["observed_status"]["kind"] == "OBSERVED"
    assert res["forecast_summary"]["kind"] == "MODEL_ESTIMATE"
    assert res["observed_status"]["current_tier_id"] == "watch"
    assert res["observed_status"]["historical_months_below_30_pct"] == 1

    by_id = {t["tier_id"]: t for t in res["trigger_tiers"]}
    assert by_id["watch"]["point_first_trigger_month"] == "2025-05"
    assert by_id["watch"]["q10_first_trigger_month"] == "2025-04"
    assert by_id["early_warning"]["point_first_trigger_month"] == "2025-06"
    assert by_id["early_warning"]["q10_first_trigger_month"] == "2025-05"
    assert by_id["critical_restriction"]["point_first_trigger_month"] is None
    assert by_id["critical_restriction"]["q10_first_trigger_month"] == "2025-06"


def test_cape_town_triggers_export_and_isolation():
    tr_path = CT_DIR / "drought_triggers.json"
    assert tr_path.is_file()
    assert tr_path.stat().st_size < 5_000_000

    doc = read_json(tr_path)
    assert doc["city_id"] == "cape_town"
    assert doc["kind"] == "SCENARIO"
    assert set(doc["source_kinds"]) == {"MODEL_ESTIMATE", "OBSERVED", "SCENARIO"}
    assert doc["observed_status"]["kind"] == "OBSERVED"
    assert doc["observed_status"]["month_count"] == 316
    assert doc["forecast_summary"]["kind"] == "MODEL_ESTIMATE"
    assert len(doc["monthly_timeline"]) == 12
    assert len(doc["trigger_tiers"]) == 4
    for m in doc["monthly_timeline"]:
        assert m["forecast_kind"] == "MODEL_ESTIMATE"
        assert m["trigger_kind"] == "SCENARIO"

    # Isolation: index.json and all other cities must remain clean
    assert "drought_triggers" not in (DATA_DIR / "index.json").read_text(encoding="utf-8")
    for city_dir in sorted(p for p in DATA_DIR.iterdir() if p.is_dir()):
        if city_dir.name == "cape_town":
            continue
        assert not (city_dir / "drought_triggers.json").exists(), f"Unexpected drought_triggers.json in {city_dir.name}"
        cjson = city_dir / "city.json"
        if cjson.is_file():
            assert "drought_triggers" not in read_json(cjson)


def test_cape_town_triggers_web_helper_has_no_hardcoded_values():
    js = (WEB / "cape_town_triggers.js").read_text(encoding="utf-8")
    for lit in (
        "47,9",
        "47.9",
        "34,1",
        "34.1",
        "2026-04",
        "2027-02",
        "2027-03",
        "2027-04",
        "898,2",
        "19,5",
        "%60",
        "%45",
        "%30",
        "persistence_seasonal",
    ):
        assert lit not in js, f"Hardcoded Cape Town trigger value {lit!r} found in web/cape_town_triggers.js"

    assert "renderCapeTownTriggerCard" in js
    assert "panel.html?city=cape_town#kuraklik" in (WEB / "ongoru.html").read_text(encoding="utf-8")
    assert "cape_town_triggers.js" in (WEB / "panel.html").read_text(encoding="utf-8")
    assert "CapeTownTriggers" in (WEB / "app.js").read_text(encoding="utf-8")
