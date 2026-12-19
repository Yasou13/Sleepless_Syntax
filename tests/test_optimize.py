import json
import random
from copy import deepcopy

import networkx as nx
import pytest

from resilience.optimize import plan
from tests.test_access import demand_cell, facility, synthetic_city, tiny_city
from tests.test_optimize_flood import impact, tiny_impacts


def flood_scenario(city, impacts):
    return {
        "schema_version": "2", "city_id": city["city_id"],
        "scenario_id": "synthetic_flood", "hazard_type": "flood", "kind": "SCENARIO",
        "valid_time": "2025-01-01T00:00:00Z",
        "assumptions": ["SYNTHETIC scenario for algorithm tests"],
        "source_refs": [{"kind": "SYNTHETIC"}], "edge_impacts": impacts,
    }


def city_with_graph(graph, demand):
    city = synthetic_city(demand, [facility("H1", "H")])
    city.update(city_id="synthetic_test_city", drive=graph,
                manifest={"schema_version": "2", "city_id": "synthetic_test_city", "kind": "SYNTHETIC"})
    return city


def comparison(result, method):
    return next(row for row in result["comparisons"] if row["method"] == method)


def assert_feasible(result):
    rows = [result]
    for row in result["comparisons"]:
        if row["method"] == "random":
            rows.extend(row["runs"])
        elif row["status"] != "skipped":
            rows.append(row)
    for row in rows:
        assert len(row["chosen_ids"]) == len(set(row["chosen_ids"]))
        assert set(row["chosen_ids"]) <= set(result["candidate_ids"])
        assert row["spent_units"] == pytest.approx(sum(result["candidate_costs"][key] for key in row["chosen_ids"]))
        assert 0 <= row["spent_units"] <= result["budget_units"]


def test_tiny_plan_v2_and_fair_baselines(tiny_city):
    scenario = flood_scenario(tiny_city, tiny_impacts(tiny_city))
    original_graph = deepcopy(tiny_city["drive"])
    result = plan(tiny_city, scenario, tiny_city["budget_units"], tiny_city["threshold_s"])

    assert result["schema_version"] == "2"
    assert result["city_id"] == "tiny_city"
    assert result["scenario_id"] == "synthetic_flood"
    assert result["service_type"] == "hospital"
    assert result["kind"] == "SCENARIO"
    assert result["source_kinds"] == ["SCENARIO", "SYNTHETIC"]
    assert result["before"]["accessible_pop_est"] == 250
    assert result["disrupted"]["accessible_pop_est"] == 170
    assert result["after"]["accessible_pop_est"] == 250
    assert result["chosen_ids"] == ["BC"]
    assert result["spent_units"] == 1
    assert result["gain_accessible_pop_est"] == 80
    assert result["coverage_gain_pp"] == pytest.approx(100 * 80 / 360)
    assert result["relative_gain_pct"] == pytest.approx(100 * 80 / 170)
    assert result["candidate_ids"] == ["BC", "BC_ALT", "CE"]
    assert result["candidate_count"] == result["total_candidate_count"] == 3
    assert result["greedy_gap"] == 0
    assert comparison(result, "greedy")["chosen_ids"] == ["BC"]
    assert comparison(result, "cheapest")["chosen_ids"] == ["BC"]
    assert comparison(result, "exhaustive")["chosen_ids"] == ["BC"]

    random_row = comparison(result, "random")
    assert random_row["status"] == "complete"
    assert random_row["completed_runs"] == 10
    assert random_row["seeds"] == list(range(42, 52))
    expected_gains = []
    for run in random_row["runs"]:
        order = result["candidate_ids"].copy()
        random.Random(run["seed"]).shuffle(order)
        assert run["chosen_ids"] == order[:1]
        expected_gains.append(80 if order[0] == "BC" else 0)
    assert random_row["gain_accessible_pop_est"] == pytest.approx(sum(expected_gains) / 10)
    assert random_row["mean_gain_accessible_pop_est"] == random_row["gain_accessible_pop_est"]
    assert random_row["min_gain_accessible_pop_est"] == min(expected_gains)
    assert random_row["max_gain_accessible_pop_est"] == max(expected_gains)
    assert result["cache"]["hits"] > 0
    assert result["cache"]["evaluations"] == 3
    assert result["cache"]["cached_subsets"] == 4
    assert result["runtime_s"] >= 0
    assert nx.utils.graphs_equal(tiny_city["drive"], original_graph)
    assert_feasible(result)
    json.dumps(result, allow_nan=False)


def test_selected_random_plan_uses_base_seed_reproducibly(tiny_city):
    scenario = flood_scenario(tiny_city, tiny_impacts(tiny_city))
    first = plan(tiny_city, scenario, 1, 300, method="random", seed=43)
    second = plan(tiny_city, scenario, 1, 300, method="random", seed=43)
    assert first["chosen_ids"] == second["chosen_ids"]
    assert first["after"] == second["after"]
    assert first["spent_units"] == second["spent_units"]
    first_trials = comparison(first, "random")["runs"]
    second_trials = comparison(second, "random")["runs"]
    assert [run["chosen_ids"] for run in first_trials] == [run["chosen_ids"] for run in second_trials]
    assert first["chosen_ids"] == first_trials[0]["chosen_ids"]
    assert first["gain_accessible_pop_est"] == first_trials[0]["gain_accessible_pop_est"]
    assert_feasible(first)


@pytest.mark.parametrize("method", ["greedy", "random", "cheapest", "exhaustive"])
def test_zero_budget(tiny_city, method):
    result = plan(tiny_city, flood_scenario(tiny_city, tiny_impacts(tiny_city)), 0, 300, method=method)
    assert result["chosen_ids"] == []
    assert result["spent_units"] == 0
    assert result["after"]["accessible_pop_est"] == 170
    assert result["gain_accessible_pop_est"] == 0
    assert result["greedy_gap"] == "N/A"
    assert_feasible(result)


def test_expensive_candidates_are_skipped_without_overspending(tiny_city):
    impacts = tiny_impacts(tiny_city)
    for edge in impacts:
        edge["reopen_cost_units"] = 5
    result = plan(tiny_city, flood_scenario(tiny_city, impacts), 1, 300)
    assert result["candidate_count"] == 3
    assert result["chosen_ids"] == []
    assert result["after"]["accessible_pop_est"] == 170
    assert result["greedy_gap"] == "N/A"
    assert_feasible(result)


def test_greedy_uses_gain_per_cost_and_sha256_tie_break():
    from resilience.search import tie_key

    graph = nx.MultiDiGraph(kind="SYNTHETIC")
    # The highest individual gain (A) is less cost-efficient than B or C.
    for segment in ["C", "A", "B"]:
        graph.add_edge(segment, "H", key="0", physical_segment_id=segment, travel_time_s=1)
    city = city_with_graph(graph, [demand_cell("a", "A", 100), demand_cell("b", "B", 60), demand_cell("c", "C", 60)])
    impacts = [impact("C", "H", "0", "C"), impact("A", "H", "0", "A", cost=2), impact("B", "H", "0", "B")]
    result = plan(city, flood_scenario(city, impacts), 2, 1)
    expected_bc = sorted(["B", "C"], key=tie_key)
    assert result["chosen_ids"] == expected_bc
    assert result["gain_accessible_pop_est"] == 120
    assert comparison(result, "cheapest")["chosen_ids"] == expected_bc
    assert comparison(result, "exhaustive")["chosen_ids"] == expected_bc
    assert_feasible(result)


def test_greedy_recomputes_marginal_gain_after_each_restoration():
    graph = nx.MultiDiGraph(kind="SYNTHETIC")
    graph.add_edge("A", "H", key="0", physical_segment_id="A1", travel_time_s=1)
    graph.add_edge("A", "H", key="1", physical_segment_id="A2", travel_time_s=1)
    graph.add_edge("B", "H", key="0", physical_segment_id="B", travel_time_s=1)
    city = city_with_graph(graph, [demand_cell("a", "A", 100), demand_cell("b", "B", 20)])
    impacts = [impact("A", "H", "0", "A1"), impact("A", "H", "1", "A2"), impact("B", "H", "0", "B")]
    result = plan(city, flood_scenario(city, impacts), 2, 1)
    assert result["chosen_ids"] == ["A1", "B"]
    assert result["gain_accessible_pop_est"] == 120
    assert comparison(result, "cheapest")["gain_accessible_pop_est"] == 100
    assert_feasible(result)


def test_two_segment_serial_bottleneck_solved_by_pair_lookahead():
    """Serial bottleneck: each segment alone gains 0. The 2-step lookahead (P0)
    restores both; before it, greedy stopped at no_positive_marginal_gain."""
    graph = nx.MultiDiGraph(kind="SYNTHETIC")
    graph.add_edge("A", "B", key="0", physical_segment_id="AB", travel_time_s=1)
    graph.add_edge("B", "H", key="0", physical_segment_id="BH", travel_time_s=1)
    city = city_with_graph(graph, [demand_cell("a", "A", 100)])
    scenario = flood_scenario(city, [impact("A", "B", "0", "AB"), impact("B", "H", "0", "BH")])

    greedy = plan(city, scenario, 2, 2)
    exact = plan(city, scenario, 2, 2, method="exhaustive")
    assert greedy["chosen_ids"] == ["AB", "BH"]
    assert greedy["gain_accessible_pop_est"] == 100
    assert greedy["greedy_pair_steps"] == 1
    assert greedy["greedy_gap"] == 0
    assert comparison(greedy, "cheapest")["gain_accessible_pop_est"] == 100
    assert exact["chosen_ids"] == ["AB", "BH"]
    assert exact["gain_accessible_pop_est"] == 100
    assert exact["coverage_gain_pp"] == 100
    assert exact["relative_gain_pct"] == "N/A"
    assert exact["greedy_gap"] == 0
    # Budget for only one segment: nothing reconnects, greedy reports the stop honestly.
    single = plan(city, scenario, 1, 2)
    assert single["chosen_ids"] == []
    assert comparison(single, "greedy")["stop_reason"] == "no_positive_marginal_gain"
    assert_feasible(greedy)
    assert_feasible(exact)


def test_fractional_cost_budget_is_respected():
    graph = nx.MultiDiGraph(kind="SYNTHETIC")
    graph.add_edge("A", "H", key="0", physical_segment_id="A", travel_time_s=1)
    graph.add_edge("B", "H", key="0", physical_segment_id="B", travel_time_s=1)
    city = city_with_graph(graph, [demand_cell("a", "A", 1), demand_cell("b", "B", 2)])
    scenario = flood_scenario(city, [impact("A", "H", "0", "A", cost=0.1), impact("B", "H", "0", "B", cost=0.2)])
    result = plan(city, scenario, 0.3, 1)
    assert result["chosen_ids"] == ["A", "B"]
    assert result["spent_units"] == 0.3
    assert result["gain_accessible_pop_est"] == 3
    assert_feasible(result)


def test_shared_shortlist_deterministic_under_impact_reordering(tiny_city):
    impacts = tiny_impacts(tiny_city)
    result = plan(tiny_city, flood_scenario(tiny_city, impacts), 1, 300, max_candidates=1)
    reversed_result = plan(tiny_city, flood_scenario(tiny_city, list(reversed(impacts))), 1, 300, max_candidates=1)
    assert result["candidate_ids"] == reversed_result["candidate_ids"] == ["BC"]
    assert result["total_candidate_count"] == 3
    assert comparison(result, "random")["gain_accessible_pop_est"] == 80
    assert_feasible(result)
    assert_feasible(reversed_result)
    assert any("shortlist" in warning for warning in result["warnings"])


def test_exhaustive_limit_is_explicit():
    graph = nx.MultiDiGraph(kind="SYNTHETIC")
    demand, impacts = [], []
    for i in range(13):
        segment = f"S{i:02d}"
        graph.add_edge(segment, "H", key="0", physical_segment_id=segment, travel_time_s=1)
        demand.append(demand_cell(segment, segment, i + 1))
        impacts.append(impact(segment, "H", "0", segment))
    city = city_with_graph(graph, demand)
    scenario = flood_scenario(city, impacts)
    result = plan(city, scenario, 1, 1)
    assert result["candidate_count"] == 13
    assert comparison(result, "exhaustive")["status"] == "skipped"
    assert result["greedy_gap"] == "N/A"
    with pytest.raises(ValueError, match="at most 12"):
        plan(city, scenario, 1, 1, method="exhaustive")


def test_timeout_returns_a_feasible_labeled_result(tiny_city):
    result = plan(tiny_city, flood_scenario(tiny_city, tiny_impacts(tiny_city)), 1, 300, time_budget_s=0)
    assert result["status"] == "timeout"
    assert result["chosen_ids"] == []
    assert result["after"]["accessible_pop_est"] == 170
    assert result["greedy_gap"] == "N/A"
    assert all(row["status"] == "timeout" for row in result["comparisons"])
    random_row = comparison(result, "random")
    assert random_row["completed_runs"] == 0
    assert random_row["gain_accessible_pop_est"] is None
    assert any("time budget" in warning for warning in result["warnings"])
    assert_feasible(result)
    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize("budget", [-1, float("nan"), float("inf")])
def test_invalid_budget_rejected(tiny_city, budget):
    with pytest.raises(ValueError, match="budget_units"):
        plan(tiny_city, flood_scenario(tiny_city, tiny_impacts(tiny_city)), budget, 300)


@pytest.mark.parametrize(("update", "error"), [
    ({"city_id": "other"}, "city_id"), ({"schema_version": "1"}, "schema_version"),
    ({"kind": "OBSERVED"}, "SCENARIO"), ({"hazard_type": "heat"}, "flood"),
    ({"edge_impacts": None}, "edge_impacts"),
])
def test_invalid_scenario_rejected(tiny_city, update, error):
    scenario = flood_scenario(tiny_city, tiny_impacts(tiny_city))
    scenario.update(update)
    with pytest.raises(ValueError, match=error):
        plan(tiny_city, scenario, 1, 300)


def test_plan_can_load_v2_graphml_path(tiny_city, tmp_path):
    scenario = flood_scenario(tiny_city, tiny_impacts(tiny_city))
    path = tmp_path / "drive.graphml"
    nx.write_graphml(tiny_city["drive"], path)
    result = plan({**tiny_city, "drive": path}, scenario, 1, 300)
    assert result["chosen_ids"] == ["BC"]
    assert result["gain_accessible_pop_est"] == 80
