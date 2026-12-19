"""Tests for interactive What-If mitigation & stress-test engine (A2 + Streamlit)."""
from __future__ import annotations

import copy
import json
from pathlib import Path

from jsonschema import Draft202012Validator

from resilience.atlasova import (
    SEG_BRIDGE_KUZEY,
    SEG_OVA_YAKLASIM,
    build_atlasova,
    build_atlasova_whatif,
    drought_variant_series,
    earthquake_scenarios,
    flood_scenarios,
    monthly_rainfall,
    reservoirs,
)
from resilience.whatif import (
    apply_flood_whatif_scenario,
    drought_whatif,
    earthquake_whatif,
    flood_whatif,
)

ROOT = Path(__file__).resolve().parents[1]


def test_flood_whatif_atlasova_a2_1x_vs_2x():
    city = build_atlasova()
    by_id = {sc["scenario_id"]: sc for sc in flood_scenarios(city)}
    sc_1x = by_id["atlasova_a1_sel_orta"]
    sc_2x = by_id["atlasova_a1_sel_cok_kotu"]
    snap_1x = copy.deepcopy(sc_1x)
    snap_2x = copy.deepcopy(sc_2x)

    # 1x flood + Kuzey corridor hardened -> 0 residual loss
    r1 = flood_whatif(
        city, sc_1x,
        protected_segments=(SEG_BRIDGE_KUZEY, SEG_OVA_YAKLASIM),
        stress_scenario=sc_1x,
        threshold_s=600.0,
        budget_units=3.0,
        grouping="segment",
    )
    assert r1["no_mitigation"]["loss_pop_est"] > 0
    assert r1["with_mitigation"]["residual_loss_pop_est"] == 0.0
    assert r1["mitigation_protected_pop_est"] == r1["no_mitigation"]["loss_pop_est"]

    # 2x flood + Kuzey corridor ONLY -> protects north but still leaves south residual loss!
    r2_kuzey = flood_whatif(
        city, sc_1x,
        protected_segments=(SEG_BRIDGE_KUZEY, SEG_OVA_YAKLASIM),
        protect_hospitals=False,
        stress_multiplier=2.0,
        stress_scenario=sc_2x,
        threshold_s=600.0,
        budget_units=3.0,
        grouping="segment",
    )
    assert r2_kuzey["no_mitigation"]["loss_pop_est"] > r1["no_mitigation"]["loss_pop_est"]
    assert r2_kuzey["mitigation_protected_pop_est"] > 0
    assert r2_kuzey["with_mitigation"]["residual_loss_pop_est"] > 0

    # 2x flood + BOTH Kuzey corridor AND hospital barrier -> 0 residual loss!
    r2_both = flood_whatif(
        city, sc_1x,
        protected_segments=(SEG_BRIDGE_KUZEY, SEG_OVA_YAKLASIM),
        protect_hospitals=True,
        stress_multiplier=2.0,
        stress_scenario=sc_2x,
        threshold_s=600.0,
        budget_units=3.0,
        grouping="segment",
    )
    assert r2_both["with_mitigation"]["residual_loss_pop_est"] == 0.0
    assert r2_both["mitigation_protected_pop_est"] == r2_both["no_mitigation"]["loss_pop_est"]

    # Input scenarios must never be mutated
    assert sc_1x == snap_1x
    assert sc_2x == snap_2x


def test_apply_flood_whatif_scales_slow_edges_to_closed():
    sc = {
        "scenario_id": "s1",
        "edge_impacts": [
            {"u": "a", "v": "b", "key": "0", "physical_segment_id": "seg_slow",
             "status": "slow", "multiplier": 2.5, "reopen_cost_units": 1.0, "reason": "test"},
            {"u": "b", "v": "c", "key": "0", "physical_segment_id": "seg_prot",
             "status": "closed", "multiplier": None, "reopen_cost_units": 1.0, "reason": "test"},
        ],
        "disabled_facility_ids": ["H1"],
    }
    mod = apply_flood_whatif_scenario(
        sc, protected_segments=("seg_prot",), protect_hospitals=True, stress_multiplier=2.5,
    )
    assert len(mod["edge_impacts"]) == 1
    assert mod["edge_impacts"][0]["physical_segment_id"] == "seg_slow"
    assert mod["edge_impacts"][0]["status"] == "closed"  # 1 + (2.5-1)*2.5 = 4.75 >= 4.0
    assert mod["disabled_facility_ids"] == []
    assert sc["disabled_facility_ids"] == ["H1"]  # untouched


def test_drought_whatif_rainfall_sensitivity():
    from resilience.sources.rainfall import load_rainfall_csv, load_reservoir_levels, load_reservoirs

    inp = ROOT / "data" / "fixtures" / "atlasova" / "inputs"
    rain = load_rainfall_csv(inp / "rainfall_monthly.csv")
    levels = load_reservoir_levels(inp / "reservoir_levels.csv", load_reservoirs(inp / "reservoirs.csv"))

    r_dry = drought_whatif(rain, levels, rain_multiplier=0.5, use_timesfm=False)
    r_ref = drought_whatif(rain, levels, rain_multiplier=1.0, use_timesfm=False)
    r_wet = drought_whatif(rain, levels, rain_multiplier=2.0, use_timesfm=False)

    assert r_dry["stressed"]["spi_3"] < r_ref["stressed"]["spi_3"] < r_wet["stressed"]["spi_3"]
    assert r_dry["stressed"]["current_fill_pct"] < r_ref["stressed"]["current_fill_pct"] < r_wet["stressed"]["current_fill_pct"]
    assert r_dry["stressed"]["alarm_status"]["status"] == "already_exceeded"
    assert r_wet["stressed"]["alarm_status"]["status"] == "not_crossed_in_horizon"


def test_earthquake_whatif_mitigation_and_magnitude_delta():
    city = build_atlasova()
    eq = next(s for s in earthquake_scenarios() if s["variant"] == "cok_kotu")
    res = earthquake_whatif(
        city, eq, magnitude_delta=0.2, harden_bridges=True, protect_hospitals=True,
        realizations=6, threshold_s=600.0, budget_units=3.0, seed=42,
    )
    assert res["magnitude"] == round(eq["magnitude"] + 0.2, 2)
    assert res["mitigation_protected_pop_est"] > 0
    assert res["with_mitigation"]["residual_loss_pop_est"] < res["no_mitigation"]["loss_pop_est"]


def test_exported_atlasova_whatif_json_matches_schema():
    whatif_path = ROOT / "web" / "public" / "data" / "atlasova" / "whatif.json"
    city_path = ROOT / "web" / "public" / "data" / "atlasova" / "city.json"
    schema_path = ROOT / "web" / "schema" / "whatif.schema.json"
    assert whatif_path.exists()
    text = whatif_path.read_text(encoding="utf-8")
    assert "NaN" not in text and "Infinity" not in text
    doc = json.loads(text)
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    Draft202012Validator(schema).validate(doc)
    assert doc["kind"] == "SYNTHETIC"
    assert len(doc["flood_whatif"]["matrix"]) == 8
    assert len(doc["drought_whatif"]["multipliers"]) == 4
    city_meta = json.loads(city_path.read_text(encoding="utf-8"))
    assert city_meta.get("has_whatif") is True


def test_streamlit_whatif_tab_all_three_modules(monkeypatch):
    from streamlit.testing.v1 import AppTest

    monkeypatch.setenv("RESILIENCE_DATA_MODE", "fixture")
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
    assert not at.exception and not at.error
    metrics = {m.label: m.value for m in at.metric}
    assert "Stres testi · önlemsiz kayıp" in metrics
    assert "Önlemin koruduğu tahmini erişim" in metrics

    opts = list(next(r for r in at.radio if r.label == "Stres testi modülü").options)
    for opt in opts:
        radio = next(r for r in at.radio if r.label == "Stres testi modülü")
        at = radio.set_value(opt).run()
        assert not at.exception, (opt, at.exception)
        assert not at.error, (opt, [e.value for e in at.error])
