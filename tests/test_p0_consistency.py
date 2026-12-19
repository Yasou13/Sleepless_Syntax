"""P0 consistency tests: single-source readiness, 4-state drought alarms,
default_case action plan binding, geometry_ref resolution (Ulupark / water_points).
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from resilience.action_plan import build_action_plan
from resilience.hazards.drought import (
    ALARM_MISSING_TEXT, alarm_status_summary, attach_deadlines, drought_status, time_to_level,
)
from resilience.pipeline import _reconcile_readiness
from resilience.web_export import ExportError, Exporter

ROOT = Path(__file__).resolve().parents[1]
WEB_DATA = ROOT / "web" / "public" / "data"


def _make_rain(years: int = 12, value: float = 40.0):
    rows = [{"month": f"{2014 + i // 12:04d}-{i % 12 + 1:02d}", "precip_mm": value} for i in range(years * 12)]
    return {"kind": "SYNTHETIC", "source": "test", "period": [rows[0]["month"], rows[-1]["month"]], "rows": rows}


def _make_levels(fill_values: list[float]):
    rows = [{"month": f"{2020 + i // 12:04d}-{i % 12 + 1:02d}", "fill_pct": v} for i, v in enumerate(fill_values)]
    return {"kind": "SYNTHETIC", "source": "test", "period": [rows[0]["month"], rows[-1]["month"]],
            "reservoir_ids": ["R1"], "total_capacity_hm3": 100.0, "units": "%", "rows": rows}


def test_alarm_four_distinct_states():
    rain = _make_rain()

    # 1. missing_evidence: no reservoir series
    st_missing = drought_status(rain, None, use_timesfm=False)
    assert st_missing["alarm_status"]["status"] == "missing_evidence"
    assert ALARM_MISSING_TEXT in st_missing["alarm_status"]["text"]
    plan_stub = {"steps": [{"order": 1, "intervention_id": "W1", "label": "W1", "type": "water_point",
                            "cost_units": 1.0, "gain_pop_est": 10.0, "cumulative_pop_est": 10.0,
                            "cumulative_cost": 1.0}]}
    attach_deadlines(plan_stub, st_missing)
    assert plan_stub["drought_deadline_month"] is None
    assert plan_stub["steps"][0]["deadline_status"] == "missing_evidence"
    assert ALARM_MISSING_TEXT in plan_stub["steps"][0]["deadline_basis"]

    action = build_action_plan("c", {"drought": {
        "scenario_id": "drought_water", "service_type": "water", "method": "greedy",
        "budget_units": 1, "spent_units": 1, "threshold_s": 600, "source_kinds": ["SYNTHETIC"],
        "steps": plan_stub["steps"], "warnings": [], "drought_alarm_status": plan_stub["drought_alarm_status"],
    }}, generated_at="2026-12-20T00:00:00+00:00", drought_status=st_missing)
    assert action["water_alarm_status"] == "missing_evidence"
    assert ALARM_MISSING_TEXT in action["preparedness"][0]["steps"][0]["deadline"]

    # 2. already_exceeded: current fill below 30%
    fc_low = {"dates": ["2026-01", "2026-02"], "horizon": 2,
              "quantiles": {"0.1": [18.0, 15.0], "0.5": [22.0, 20.0], "0.9": [26.0, 25.0]}}
    ttl_ex = time_to_level(fc_low, 30.0, current_fill_pct=24.0, current_month="2025-12")
    assert ttl_ex["status"] == "already_exceeded"
    st_ex = {"reservoir": {"rows": []}, "current_fill_pct": 24.0, "current_month": "2025-12",
             "time_to_levels": {"alarm": ttl_ex}}
    al_ex = alarm_status_summary(st_ex)
    assert al_ex["status"] == "already_exceeded" and "zaten aşıldı" in al_ex["text"].lower()

    # 3. date_computed: current fill >= 30%, pessimistic drops below 30%
    fc_drop = {"dates": ["2026-01", "2026-02", "2026-03"], "horizon": 3,
               "quantiles": {"0.1": [34.0, 28.0, 22.0], "0.5": [38.0, 35.0, 31.0], "0.9": [42.0, 41.0, 40.0]}}
    ttl_drop = time_to_level(fc_drop, 30.0, current_fill_pct=36.0, current_month="2025-12")
    assert ttl_drop["status"] == "date_computed"
    st_drop = {"reservoir": {"rows": []}, "current_fill_pct": 36.0, "current_month": "2025-12",
               "time_to_levels": {"alarm": ttl_drop}}
    al_drop = alarm_status_summary(st_drop)
    assert al_drop["status"] == "date_computed" and al_drop["month"] == "2026-02" and al_drop["months"] == 2

    # 4. not_crossed_in_horizon: current >= 30% and forecast stays >= 30%
    fc_safe = {"dates": ["2026-01", "2026-02", "2026-03"], "horizon": 3,
               "quantiles": {"0.1": [62.0, 60.0, 58.0], "0.5": [70.0, 68.0, 66.0], "0.9": [78.0, 76.0, 74.0]}}
    ttl_safe = time_to_level(fc_safe, 30.0, current_fill_pct=72.0, current_month="2025-12")
    assert ttl_safe["status"] == "not_crossed_in_horizon"
    st_safe = {"reservoir": {"rows": []}, "current_fill_pct": 72.0, "current_month": "2025-12",
               "time_to_levels": {"alarm": ttl_safe}}
    al_safe = alarm_status_summary(st_safe)
    assert al_safe["status"] == "not_crossed_in_horizon" and "geçilmiyor" in al_safe["text"].lower()


def test_reconcile_readiness_updates_drought_to_degraded():
    preflight = {"modules": {
        "city": {"status": "READY", "reason": None, "needs": []},
        "flood": {"status": "READY", "reason": None, "needs": []},
        "earthquake": {"status": "MISSING", "reason": "yok", "needs": []},
        "heat": {"status": "DEGRADED", "reason": "üniform", "needs": []},
        "drought": {"status": "MISSING", "reason": "Aylık yağış serisi yok", "needs": ["rainfall_monthly.csv"]},
        "greening": {"status": "MISSING", "reason": "yok", "needs": []},
    }}
    reconciled = _reconcile_readiness(
        preflight, flood_scenarios=["f1"], eq_scenarios=[], heat_ran=True, heat_note=None,
        drought_status={"readiness": "DEGRADED", "reason": "Sınırlı analiz (yalnız yağış)",
                        "source_kinds": ["MODEL_ESTIMATE", "FORECAST"],
                        "alarm_status": {"status": "missing_evidence"}},
        drought_has_plans=True, drought_has_reservoirs=False, drought_has_water_candidates=True,
        greening_ran=False, greening_candidates_source=None,
    )
    assert reconciled["modules"]["drought"]["status"] == "DEGRADED"
    assert "yalnız yağış" in reconciled["modules"]["drought"]["reason"]
    assert reconciled["modules"]["drought"]["alarm_status"] == "missing_evidence"


def test_validate_geometry_refs_rejects_unresolved(tmp_path):
    exp = Exporter.__new__(Exporter)
    exp.dir = tmp_path
    exp.files = ["scenarios/drought/drought_water/plans.json", "layers/facilities.geojson"]
    (tmp_path / "layers").mkdir(parents=True)
    (tmp_path / "scenarios" / "drought" / "drought_water").mkdir(parents=True)
    (tmp_path / "layers" / "facilities.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "features": []}), encoding="utf-8"
    )
    (tmp_path / "scenarios" / "drought" / "drought_water" / "plans.json").write_text(
        json.dumps({"plans": [{"steps": [{"intervention_id": "mns_wp01",
                                          "geometry_ref": "layers/facilities.geojson#mns_wp01"}]}]}),
        encoding="utf-8",
    )
    with pytest.raises(ExportError, match="mns_wp01"):
        exp.validate_geometry_refs()


def test_committed_valencia_and_manisa_p0_consistency():
    index = json.loads((WEB_DATA / "index.json").read_text(encoding="utf-8"))
    by_id = {c["city_id"]: c for c in index["cities"]}

    # València: drought is DEGRADED everywhere, alarm is missing_evidence
    if "valencia_south" in by_id:
        v_read = json.loads((WEB_DATA / "valencia_south" / "readiness.json").read_text(encoding="utf-8"))
        v_fc = json.loads((WEB_DATA / "valencia_south" / "scenarios" / "drought" / "drought_water" / "forecast.json").read_text(encoding="utf-8"))
        assert by_id["valencia_south"]["readiness"]["drought"] == "DEGRADED"
        assert v_read["modules"]["drought"]["status"] == "DEGRADED"
        assert v_fc["readiness"] == "DEGRADED"
        assert v_read["modules"]["drought"]["reason"] == v_fc["reason"]
        assert v_fc["alarm_status"]["status"] == "missing_evidence"
        assert ALARM_MISSING_TEXT in v_fc["alarm_status"]["text"]

    # Manisa: default earthquake case is M6.5, Ulupark mns_wp01 is in layers/facilities.geojson
    if "manisa_center" in by_id:
        m_city = json.loads((WEB_DATA / "manisa_center" / "city.json").read_text(encoding="utf-8"))
        m_act = json.loads((WEB_DATA / "manisa_center" / "action_plan.json").read_text(encoding="utf-8"))
        m_fac = json.loads((WEB_DATA / "manisa_center" / "layers" / "facilities.geojson").read_text(encoding="utf-8"))
        m_read = json.loads((WEB_DATA / "manisa_center" / "readiness.json").read_text(encoding="utf-8"))
        assert by_id["manisa_center"]["readiness"]["drought"] == "DEGRADED"
        assert m_read["modules"]["drought"]["status"] == "DEGRADED"
        assert m_city["default_cases"]["earthquake"] == "manisa_m65_manisa_fayi"
        eq_sec = next(s for s in m_act["response"] if s["hazard"] == "earthquake")
        assert eq_sec["scenario_id"] == "manisa_m65_manisa_fayi"
        fac_ids = {f["properties"]["facility_id"] for f in m_fac["features"]}
        assert "mns_wp01" in fac_ids
        assert m_act["water_alarm_status"] == "missing_evidence"
