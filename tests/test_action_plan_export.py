"""Faz 6-7: action plan, run_scenarios, web export schemas and determinism (SYNTHETIC)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from resilience.action_plan import build_action_plan
from resilience.pipeline import _default_scenario, run_scenarios, slim_plan
from resilience.web_export import MAX_BYTES, export_city

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = ROOT / "web" / "schema"
GEN = "2026-12-20T00:00:00+00:00"


@pytest.fixture(scope="module")
def outputs(tmp_path_factory):
    base = tmp_path_factory.mktemp("export")
    for config in ("tiny_city", "grid_city"):
        run_scenarios(ROOT / "configs" / f"{config}.yaml", base / "scenarios", use_timesfm=False, log=lambda *_: None)
        export_city(ROOT / "configs" / f"{config}.yaml", base / "web", generated_at=GEN,
                    scenarios_root=base / "scenarios")
    return base


def _schema(name):
    return Draft202012Validator(json.loads((SCHEMAS / f"{name}.schema.json").read_text(encoding="utf-8")))


def test_action_plan_merges_and_flags_shared_interventions():
    def step(order, iid, segs=None, gain=10.0):
        return {"order": order, "intervention_id": iid, "label": iid, "type": "road_segment", "cost_units": 1.0,
                "gain_pop_est": gain, "cumulative_pop_est": gain * order, "cumulative_cost": float(order),
                "segment_ids": segs or [iid], "geometry_ref": None}
    base = {"budget_units": 2, "spent_units": 2, "threshold_s": 600, "service_type": "hospital",
            "method": "greedy", "source_kinds": ["SYNTHETIC"], "warnings": []}
    plans = {"flood": {**base, "scenario_id": "f", "steps": [step(1, "A"), step(2, "B")]},
             "earthquake": {**base, "scenario_id": "e", "steps": [step(1, "grp:B", ["B", "C"])]}}
    action = build_action_plan("x", plans, generated_at=GEN)
    _schema("action_plan").validate({**action, "provenance": action["provenance"]})
    flood_steps = action["response"][0]["steps"]
    assert flood_steps[0]["priority"] is False and flood_steps[1]["priority"] is True
    assert set(action["missing_modules"]) == {"drought", "heat", "greening"}
    assert action["totals"]["spent_by_type"] == {"road_segment": {"cost_units": 3.0, "steps": 3}}
    assert any("paylaştırılmadı" in w for w in action["warnings"])


def test_slim_plan_drops_cell_detail():
    row = {"before": {"cell_access": {"a": 1}, "accessible_pop_est": 1}, "disrupted": {}, "after": {},
           "candidate_coverage": {}}
    out = slim_plan(row)
    assert "cell_access" not in out["before"] and "candidate_coverage" not in out


def test_flood_action_plan_reference_severity_is_medium():
    scenarios = [{"scenario_id": "flood_high", "severity": "high"},
                 {"scenario_id": "flood_low", "severity": "low"},
                 {"scenario_id": "flood_medium", "severity": "medium"}]
    assert _default_scenario(scenarios, "medium")["scenario_id"] == "flood_medium"


def test_export_files_validate_and_fit(outputs):
    web = outputs / "web"
    index = json.loads((web / "index.json").read_text(encoding="utf-8"))
    _schema("index").validate(index)
    assert {c["city_id"] for c in index["cities"]} == {"tiny_city", "synthetic_grid"}
    tiny = next(c for c in index["cities"] if c["city_id"] == "tiny_city")
    assert tiny["readiness"]["earthquake"] == "MISSING" and tiny["readiness"]["drought"] == "MISSING"
    for path in web.rglob("*.json*"):
        text = path.read_text(encoding="utf-8")
        assert len(text.encode()) <= MAX_BYTES
        assert "NaN" not in text and "Infinity" not in text
        doc = json.loads(text)
        for key in ("schema_version", "generated_at", "kind", "source_kinds", "provenance"):
            assert key in doc, (path, key)


def test_export_numbers_come_from_plans(outputs):
    grid = outputs / "web" / "synthetic_grid"
    city = json.loads((grid / "city.json").read_text(encoding="utf-8"))
    assert set(city["scenarios"]) == {"flood", "earthquake", "heat", "drought", "greening"}
    plans = json.loads((grid / "scenarios" / "flood" / "synthetic_flood" / "plans.json").read_text(encoding="utf-8"))
    raw = json.loads((outputs / "scenarios" / "synthetic_grid" / "flood" / "synthetic_flood" / "plans.json").read_text(encoding="utf-8"))
    assert [p["after"]["accessible_pop_est"] for p in plans["plans"]] == [r["after"]["accessible_pop_est"] for r in raw]
    assert len(plans["plans"]) == 15  # 5 budgets x 3 thresholds
    hazard = json.loads((grid / "scenarios" / "flood" / "synthetic_flood" / "hazard.geojson").read_text(encoding="utf-8"))
    ids = {f["properties"].get("intervention_id") for f in hazard["features"]}
    for p in plans["plans"]:
        for s in p["steps"]:
            assert s["intervention_id"] in ids
    pop = json.loads((grid / "layers" / "population_grid.geojson").read_text(encoding="utf-8"))
    assert pop["provenance"]["core_total_pop"] == pytest.approx(city["summary"]["core_total_pop"], abs=0.5)
    bt = json.loads((grid / "scenarios" / "drought" / "drought_water" / "backtest.json").read_text(encoding="utf-8"))
    assert "çalıştırılmadı" in bt["reservoir"]["verdict"]


def test_export_is_deterministic(outputs, tmp_path):
    export_city(ROOT / "configs" / "grid_city.yaml", tmp_path, generated_at=GEN,
                scenarios_root=outputs / "scenarios")
    a = outputs / "web" / "synthetic_grid"
    for path in (tmp_path / "synthetic_grid").rglob("*"):
        if path.is_file():
            assert path.read_bytes() == (a / path.relative_to(tmp_path / "synthetic_grid")).read_bytes(), path


def test_export_removes_scenario_files_no_longer_generated(tmp_path):
    scenarios = tmp_path / "scenarios"
    web = tmp_path / "web"
    config = ROOT / "configs" / "grid_city.yaml"
    run_scenarios(config, scenarios, use_timesfm=False, log=lambda *_: None)
    export_city(config, web, generated_at=GEN, scenarios_root=scenarios)

    city_dir = web / "synthetic_grid"
    old_drought_files = [
        city_dir / "scenarios" / "drought" / "drought_water" / "forecast.json",
        city_dir / "scenarios" / "drought" / "drought_water" / "backtest.json",
        city_dir / "scenarios" / "drought" / "drought_water" / "plans.json",
    ]
    assert all(path.exists() for path in old_drought_files)

    status_path = scenarios / "synthetic_grid" / "drought" / "drought_water" / "status.json"
    status = json.loads(status_path.read_text(encoding="utf-8"))
    status["readiness"] = "MISSING"
    status["reason"] = "fixture missing"
    status_path.write_text(json.dumps(status), encoding="utf-8")

    result = export_city(config, web, generated_at=GEN, scenarios_root=scenarios)
    city = json.loads((city_dir / "city.json").read_text(encoding="utf-8"))
    assert result["removed_stale_files"] == 3
    assert not any(path.exists() for path in old_drought_files)
    assert not any(path.startswith("scenarios/drought/") for path in city["files"])
