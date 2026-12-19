"""Faz 1: impact shortlist, road grouping, steps[] road map (SYNTHETIC grid city)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from resilience.evaluate import validate_plan_result
from resilience.optimize import plan
from resilience.schema import FloodScenario, dumps_strict, validate_flood
from resilience.sources.city import load_city
from resilience.synthetic import build_grid_city, flood_scenario

ROOT = Path(__file__).resolve().parents[1]
TINY = ROOT / "data" / "fixtures" / "tiny_city"


@pytest.fixture(scope="module")
def grid():
    city = build_grid_city()
    scenario = flood_scenario(city)
    validate_flood(FloodScenario.from_dict(scenario), city)
    return city, scenario


def _gains(result):
    return {row["method"]: row.get("gain_accessible_pop_est") for row in result["comparisons"]}


def test_impact_shortlist_beats_edge_count_shortlist(grid):
    city, scenario = grid
    old = plan(city, scenario, 6, 300, shortlist="edge_count", max_candidates=8)
    new = plan(city, scenario, 6, 300, shortlist="impact", max_candidates=8)
    assert new["shortlist_policy"].startswith("descending_lost_population")
    assert new["after"]["accessible_pop_est"] > old["after"]["accessible_pop_est"]


def test_greedy_at_least_random_mean_and_cheapest(grid):
    city, scenario = grid
    result = plan(city, scenario, 5, 300, grouping="road")
    validate_plan_result(result)
    gains = _gains(result)
    assert gains["greedy"] >= gains["random"]
    assert gains["greedy"] >= gains["cheapest"]


def test_road_grouping_sums_member_costs(grid):
    city, scenario = grid
    result = plan(city, scenario, 5, 300, grouping="road")
    seg_cost = FloodScenario.from_dict(scenario).segment_costs()
    groups = result["intervention_groups"]
    assert any(len(members) > 1 for members in groups.values())
    for gid, members in groups.items():
        assert result["candidate_costs"][gid] == pytest.approx(sum(seg_cost[s] for s in members))
        if len(members) > 1:
            assert gid.startswith("grp:")


def test_steps_cumulative_equals_after_minus_disrupted(grid):
    city, scenario = grid
    result = plan(city, scenario, 5, 300, grouping="road")
    steps = result["steps"]
    assert [s["intervention_id"] for s in steps] == result["chosen_ids"]
    assert steps[-1]["cumulative_pop_est"] == pytest.approx(
        result["after"]["accessible_pop_est"] - result["disrupted"]["accessible_pop_est"])
    assert steps[-1]["cumulative_cost"] == pytest.approx(result["spent_units"])
    assert sum(s["gain_pop_est"] for s in steps) == pytest.approx(steps[-1]["cumulative_pop_est"])
    dumps_strict(result)


def test_tiny_city_values_unchanged_with_new_defaults():
    city = load_city(TINY)
    scenario = json.loads((TINY / "hazards" / "flood" / "tiny_flood.json").read_text(encoding="utf-8"))
    for grouping in ("segment", "road"):
        result = plan(city, scenario, 1, 300, grouping=grouping)
        assert [result[s]["accessible_pop_est"] for s in ("before", "disrupted", "after")] == [250, 170, 250]
        assert result["chosen_ids"] == ["BC"]
        assert result["steps"][0]["cumulative_pop_est"] == 80


def test_invalid_policy_rejected(grid):
    city, scenario = grid
    with pytest.raises(ValueError):
        plan(city, scenario, 1, 300, shortlist="nope")
    with pytest.raises(ValueError):
        plan(city, scenario, 1, 300, grouping="nope")


def test_grid_fixture_on_disk_matches_generator(tmp_path):
    import filecmp
    import importlib.util

    spec = importlib.util.spec_from_file_location("make_grid_city", ROOT / "scripts" / "make_grid_city.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    out = module.write_grid_city(tmp_path / "grid")
    committed = ROOT / "data" / "fixtures" / "grid_city"
    for name in ("manifest.json", "demand.geojson", "facilities.geojson", "hazards/flood/synthetic_flood.json",
                 "inputs/reservoir_levels.csv", "inputs/rainfall_monthly.csv"):
        assert filecmp.cmp(out / name, committed / name, shallow=False), name
    city = load_city(committed)
    assert city.manifest.kind == "SYNTHETIC"
    assert city.city_id == "synthetic_grid"
