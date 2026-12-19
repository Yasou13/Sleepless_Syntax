"""Faz 5: parametric earthquake -> flood-format damage -> robust restoration; Manisa readiness."""
from __future__ import annotations

from pathlib import Path

import pytest

from resilience.evaluate import validate_plan_result
from resilience.hazards.earthquake import (
    damage_probabilities, load_scenarios, median_pga_g, plan_robust, simulate,
)
from resilience.optimize import plan
from resilience.readiness import city_readiness
from resilience.schema import ContractError, FloodScenario, dumps_strict, validate_flood
from resilience.sources.city import load_city

ROOT = Path(__file__).resolve().parents[1]
GRID = ROOT / "data" / "fixtures" / "grid_city"


@pytest.fixture(scope="module")
def city():
    return load_city(GRID)


@pytest.fixture(scope="module")
def eq():
    return load_scenarios(GRID / "inputs" / "earthquake_scenarios.yaml")[0]


def test_gmpe_and_fragility_are_monotonic():
    assert median_pga_g(6.5, 10, 10) > median_pga_g(6.5, 30, 10) > median_pga_g(6.5, 60, 10)
    assert median_pga_g(7.0, 20, 10) > median_pga_g(6.0, 20, 10)
    assert 0.15 < median_pga_g(6.5, 7, 7) < 0.5
    low, high = damage_probabilities(0.1, "bridge"), damage_probabilities(0.8, "bridge")
    assert high["closed"] > low["closed"]
    assert damage_probabilities(0.5, "road")["closed"] < damage_probabilities(0.5, "bridge")["closed"]


def test_realizations_validate_as_network_scenarios_and_are_seeded(city, eq):
    a = simulate(city, eq, realizations=5, seed=3)
    b = simulate(city, eq, realizations=5, seed=3)
    c = simulate(city, eq, realizations=5, seed=4)
    assert a["scenarios"] == b["scenarios"]
    assert a["scenarios"] != c["scenarios"]
    for sc in a["scenarios"]:
        assert sc["hazard_type"] == "earthquake"
        validate_flood(FloodScenario.from_dict(sc), city)
    assert all(0 <= p["closure_probability"] <= 1 for p in a["segment_probabilities"])


def test_single_realization_runs_through_plan(city, eq):
    sc = simulate(city, eq, realizations=1, seed=1)["scenarios"][0]
    result = plan(city, sc, 5, 300)
    validate_plan_result(result)
    assert result["hazard_type"] == "earthquake"


def test_robust_plan(city, eq):
    sim = simulate(city, eq, realizations=8, seed=42)
    result = plan_robust(city, sim, 10, 300)
    validate_plan_result(result)
    assert result["mode"] == "robust_mean" and result["spent_units"] <= 10
    gains = {r["method"]: r.get("gain_accessible_pop_est") for r in result["comparisons"]}
    assert gains["greedy"] >= gains["random"] and gains["greedy"] >= gains["cheapest"]
    assert result["steps"][-1]["cumulative_pop_est"] == pytest.approx(result["gain_accessible_pop_est"])
    dumps_strict(result)


def test_flood_validation_rejects_other_hazards(city):
    sc = FloodScenario.from_dict({"schema_version": "2", "city_id": city.city_id, "scenario_id": "x",
                                  "hazard_type": "volcano", "kind": "SCENARIO", "assumptions": [],
                                  "source_refs": [], "edge_impacts": []})
    with pytest.raises(ContractError):
        validate_flood(sc, city)


def test_bad_scenario_file(tmp_path):
    p = tmp_path / "eq.yaml"
    p.write_text("scenarios:\n  - id: a\n    magnitude: 12\n    lon: 0\n    lat: 0\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_scenarios(p)


def test_manisa_readiness_without_data_reports_missing(tmp_path):
    # Ortamdan bağımsız: gerçek Manisa paketi bu makinede üretilmiş olsa bile boş dizinlere bakar.
    import yaml
    cfg = yaml.safe_load((ROOT / "configs" / "manisa_center.yaml").read_text(encoding="utf-8"))
    cfg["paths"] = {"raw_dir": str(tmp_path / "raw"), "cache_dir": str(tmp_path / "cache"),
                    "processed_dir": str(tmp_path / "processed"), "inputs_dir": str(tmp_path / "inputs"),
                    "reports_dir": str(tmp_path / "reports")}
    cfg_path = tmp_path / "manisa_center.yaml"
    cfg_path.write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")
    report = city_readiness(cfg_path)
    assert report["city_id"] == "manisa_center"
    assert report["modules"]["city"]["status"] == "MISSING"
    assert all(m["status"] == "MISSING" for m in report["modules"].values())
    assert load_scenarios(ROOT / "data" / "inputs" / "manisa_center" / "earthquake_scenarios.yaml")


def test_grid_readiness_ready(city):
    report = city_readiness(ROOT / "configs" / "grid_city.yaml")
    mods = report["modules"]
    assert {k: v["status"] for k, v in mods.items()} == {
        "city": "READY", "flood": "READY", "earthquake": "READY", "heat": "READY", "drought": "READY",
        "greening": "READY"}
    assert "SYNTHETIC" in mods["city"]["data_kinds"]
