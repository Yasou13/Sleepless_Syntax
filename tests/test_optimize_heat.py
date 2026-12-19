import json
import random
from copy import deepcopy

import networkx as nx
import pytest

from resilience.evaluate import validate_plan_result
from resilience.optimize import plan
from tests.test_access import demand_cell, facility, synthetic_city, tiny_city
from tests.test_optimize import comparison


def heat_scenario(city, weights=None, candidates=None):
    if weights is None:
        weights = city["heat_weights"]
    if candidates is None:
        candidates = city["heat_candidate_ids"]
    return {
        "schema_version": "2", "city_id": city["city_id"], "scenario_id": "synthetic_heat",
        "hazard_type": "heat", "kind": "SCENARIO", "valid_time": "2025-07-01T00:00:00Z",
        "assumptions": ["SYNTHETIC fixture priority weights and hypothetical candidates"],
        "source_refs": [{"kind": "SYNTHETIC"}],
        "forecast": {"provider": "SYNTHETIC", "model": "SYNTHETIC", "kind": "SYNTHETIC",
                     "timestamp": "2025-07-01T00:00:00Z", "units": {"temperature_2m_max": "°C"},
                     "daily": [{"date": "2025-07-01", "temperature_2m_max": 35}]},
        "demand_weights": [{"cell_id": cell, "weight": weight} for cell, weight in weights.items()],
        "candidate_facility_ids": list(candidates),
    }


def custom_city(graph, demand, facilities):
    city = synthetic_city(demand, facilities)
    city.update(city_id="synthetic_heat_test", manifest={"schema_version": "2", "city_id": "synthetic_heat_test", "kind": "SYNTHETIC"},
                walk=graph, drive=nx.MultiDiGraph())
    return city


def test_tiny_heat_coverage_sets_and_v2_plan(tiny_city):
    scenario = heat_scenario(tiny_city)
    original_walk = deepcopy(tiny_city["walk"])
    original_facilities = deepcopy(tiny_city["facilities"])
    result = plan(tiny_city, scenario, tiny_city["budget_units"], tiny_city["threshold_s"])

    assert result["kind"] == "SCENARIO"
    assert result["source_kinds"] == ["SCENARIO", "SYNTHETIC"]
    assert result["service_type"] == "cooling"
    assert result["capacity_model"] == "uncapacitated"
    assert result["objective"] == "priority_weighted_population_coverage"
    from resilience.search import tie_key
    assert result["candidate_ids"] == sorted(["K1", "K2"], key=tie_key)
    assert result["candidate_coverage"]["K1"]["reachable_node_ids"] == ["A", "B", "C", "D", "E"]
    assert result["candidate_coverage"]["K2"]["reachable_node_ids"] == ["B", "C", "D", "E"]
    assert result["candidate_coverage"]["K1"]["covered_cell_ids"] == ["a", "b", "c", "d", "e"]
    assert result["candidate_coverage"]["K2"]["covered_cell_ids"] == ["b", "c", "d", "e"]
    assert result["candidate_coverage"]["K1"]["accessible_pop_est"] == 330
    assert result["candidate_coverage"]["K2"]["accessible_pop_est"] == 230
    assert result["candidate_coverage"]["K1"]["weighted_accessible_pop_est"] == 495
    assert result["candidate_coverage"]["K2"]["weighted_accessible_pop_est"] == 345
    assert result["chosen_ids"] == ["K1"]
    assert result["spent_units"] == 1
    assert result["before"]["accessible_pop_est"] == result["disrupted"]["accessible_pop_est"] == 0
    after = result["after"]
    assert after["total_pop"] == 360
    assert after["mapped_pop"] == 350
    assert after["unmapped_pop"] == 10
    assert after["accessible_pop_est"] == 330
    assert after["inaccessible_mapped_pop_est"] == 20
    assert after["weighted_total_pop_est"] == 540
    assert after["weighted_mapped_pop_est"] == 525
    assert after["weighted_unmapped_pop_est"] == 15
    assert after["weighted_accessible_pop_est"] == 495
    assert after["weighted_inaccessible_mapped_pop_est"] == 30
    assert after["coverage_all_core"] == pytest.approx(330 / 360)
    assert after["weighted_coverage"] == pytest.approx(495 / 540)
    assert after["weighted_coverage_mapped_only"] == pytest.approx(495 / 525)
    assert after["cell_access"]["f"]["unreachable"] is True
    assert after["cell_access"]["x"]["unmapped"] is True
    assert after["cell_access"]["x"]["weighted_pop_est"] == 15
    assert result["gain_accessible_pop_est"] == 330
    assert result["weighted_gain_accessible_pop_est"] == 495
    assert result["greedy_gap"] == 0
    assert comparison(result, "greedy")["chosen_ids"] == ["K1"]
    assert comparison(result, "cheapest")["chosen_ids"] == [sorted(["K1", "K2"], key=tie_key)[0]]
    assert comparison(result, "exhaustive")["chosen_ids"] == ["K1"]
    assert nx.utils.graphs_equal(tiny_city["walk"], original_walk)
    assert tiny_city["facilities"] == original_facilities
    validate_plan_result(result)
    json.dumps(result, allow_nan=False)


def test_random_heat_baseline_uses_ten_reproducible_seeds(tiny_city):
    scenario = heat_scenario(tiny_city)
    first = plan(tiny_city, scenario, 1, 300, method="random", seed=42)
    second = plan(tiny_city, scenario, 1, 300, method="random", seed=42)
    row = comparison(first, "random")
    assert row["completed_runs"] == 10
    assert row["seeds"] == list(range(42, 52))
    from resilience.search import tie_key
    expected_pop, expected_weighted = [], []
    for run in row["runs"]:
        order = sorted(["K1", "K2"], key=tie_key)
        random.Random(run["seed"]).shuffle(order)
        assert run["chosen_ids"] == order[:1]
        assert run["spent_units"] == 1
        expected_pop.append(330 if order[0] == "K1" else 230)
        expected_weighted.append(495 if order[0] == "K1" else 345)
    assert row["mean_gain_accessible_pop_est"] == pytest.approx(sum(expected_pop) / 10)
    assert row["mean_weighted_gain_accessible_pop_est"] == pytest.approx(sum(expected_weighted) / 10)
    assert row["min_weighted_gain_accessible_pop_est"] == min(expected_weighted)
    assert row["max_weighted_gain_accessible_pop_est"] == max(expected_weighted)
    assert first["chosen_ids"] == second["chosen_ids"] == row["runs"][0]["chosen_ids"]
    assert first["after"] == second["after"]


def test_overlapping_candidate_coverage_never_double_counts(tiny_city):
    scenario = heat_scenario(tiny_city)
    result = plan(tiny_city, scenario, 2, 300)
    assert result["chosen_ids"] == ["K1"]
    assert comparison(result, "greedy")["stop_reason"] == "no_positive_marginal_gain"
    from resilience.search import tie_key
    cheapest = comparison(result, "cheapest")
    assert cheapest["chosen_ids"] == sorted(["K1", "K2"], key=tie_key)
    assert cheapest["accessible_pop_est"] == 330
    assert cheapest["weighted_accessible_pop_est"] == 495
    assert cheapest["spent_units"] == 2
    assert comparison(result, "random")["weighted_accessible_pop_est"] == 495
    exact = comparison(result, "exhaustive")
    assert exact["chosen_ids"] == ["K1"]
    assert exact["weighted_accessible_pop_est"] == 495
    cheapest_plan = plan(tiny_city, scenario, 2, 300, method="cheapest")
    assert cheapest_plan["after"]["accessible_pop_est"] == 330
    assert cheapest_plan["after"]["weighted_accessible_pop_est"] == 495


def test_existing_cooling_coverage_is_free_and_excluded_from_marginal_gain(tiny_city):
    for record in tiny_city["facilities"]:
        if record["facility_id"] == "K2":
            record["type"] = "cooling_existing"
    scenario = heat_scenario(tiny_city, candidates=["K1"])
    result = plan(tiny_city, scenario, 1, 300)
    assert result["before"]["accessible_pop_est"] == 230
    assert result["disrupted"]["weighted_accessible_pop_est"] == 345
    assert result["after"]["accessible_pop_est"] == 330
    assert result["gain_accessible_pop_est"] == 100
    assert result["weighted_gain_accessible_pop_est"] == 150
    assert result["candidate_coverage"]["K1"]["initial_marginal_weighted_pop_est"] == 150
    assert result["spent_units"] == 1


def test_weighted_gain_per_cost_controls_selection_not_unweighted_population():
    graph = nx.MultiDiGraph(kind="SYNTHETIC")
    graph.add_nodes_from(["A", "B", "C"])
    demand = [demand_cell("a", "A", 100), demand_cell("b", "B", 40), demand_cell("c", "C", 30)]
    facilities = [facility("K1", "A", "cooling_candidate"), facility("K2", "B", "cooling_candidate"),
                  facility("K3", "C", "cooling_candidate")]
    facilities[1]["cost_units"] = 2
    city = custom_city(graph, demand, facilities)
    scenario = heat_scenario(city, {"a": 1, "b": 6, "c": 5}, ["K1", "K2", "K3"])
    result = plan(city, scenario, 2, 0)
    assert result["chosen_ids"] == ["K3", "K1"]
    assert result["after"]["accessible_pop_est"] == 130
    assert result["after"]["weighted_accessible_pop_est"] == 250
    assert set(comparison(result, "exhaustive")["chosen_ids"]) == {"K1", "K3"}
    assert result["spent_units"] == 2


def test_candidate_coverage_uses_walk_snaps_and_directed_edges_including_parallel_keys(tiny_city):
    tiny_city["drive"] = nx.MultiDiGraph()
    # Drive node IDs deliberately do not match any walk node.
    for record in tiny_city["demand"] + tiny_city["facilities"]:
        record["drive_node_id"] = "not_a_walk_node"
    result = plan(tiny_city, heat_scenario(tiny_city), 1, 300)
    assert result["candidate_coverage"]["K1"]["covered_cell_ids"] == ["a", "b", "c", "d", "e"]
    assert result["after"]["cell_access"]["c"]["travel_time_s"] == 120
    assert result["after"]["cell_access"]["d"]["travel_time_s"] == 240
    assert "f" not in result["candidate_coverage"]["K2"]["covered_cell_ids"]


def test_unknown_weights_preserve_unweighted_demand_and_are_reported(tiny_city):
    from resilience.search import tie_key
    weights = dict(tiny_city["heat_weights"])
    weights.pop("a")
    result = plan(tiny_city, heat_scenario(tiny_city, weights=weights), 1, 300)
    winner = sorted(["K1", "K2"], key=tie_key)[0]
    assert result["chosen_ids"] == [winner]
    assert result["missing_weight_cell_ids"] == ["a"]
    assert result["missing_weight_pop_est"] == 100
    assert result["after"]["weighted_total_pop_est"] == 390
    assert result["after"]["weighted_accessible_pop_est"] == 345
    assert result["after"]["accessible_pop_est"] == (330 if winner == "K1" else 230)
    assert result["after"]["weighted_coverage"] == pytest.approx(345 / 390)
    assert result["after"]["cell_access"]["a"]["priority_weight"] is None
    assert result["after"]["cell_access"]["a"]["weighted_pop_est"] is None
    assert result["after"]["cell_access"]["a"]["accessible"] is (winner == "K1")
    assert any("Missing demand weights" in warning for warning in result["warnings"])


def test_multiple_cells_at_same_node_are_counted_once_per_cell():
    from resilience.search import tie_key
    graph = nx.MultiDiGraph(kind="SYNTHETIC")
    graph.add_node("A")
    demand = [demand_cell("a1", "A", 10), demand_cell("a2", "A", 20),
              demand_cell("x", None, 5), demand_cell("outside", "A", 999, in_core=False)]
    facilities = [facility("K1", "A", "cooling_candidate"), facility("K2", "A", "cooling_candidate"),
                  facility("unknown_existing", "A", "cooling_existing", availability="unknown")]
    city = custom_city(graph, demand, facilities)
    scenario = heat_scenario(city, {"a1": 2, "a2": 3, "x": 1, "outside": 1}, ["K1", "K2"])
    result = plan(city, scenario, 2, 0)
    assert result["before"]["accessible_pop_est"] == 0
    assert result["chosen_ids"] == [sorted(["K1", "K2"], key=tie_key)[0]]
    assert result["after"]["total_pop"] == 35
    assert result["after"]["accessible_pop_est"] == 30
    assert result["after"]["weighted_accessible_pop_est"] == 80
    assert result["after"]["weighted_total_pop_est"] == 85
    assert comparison(result, "cheapest")["chosen_ids"] == sorted(["K1", "K2"], key=tie_key)
    assert comparison(result, "cheapest")["weighted_accessible_pop_est"] == 80
    assert "outside" not in result["after"]["cell_access"]


def test_expensive_heat_candidate_is_skipped_by_every_method(tiny_city):
    for record in tiny_city["facilities"]:
        if record["facility_id"] == "K1":
            record["cost_units"] = 2
    result = plan(tiny_city, heat_scenario(tiny_city), 1, 300)
    assert result["chosen_ids"] == ["K2"]
    assert result["after"]["accessible_pop_est"] == 230
    assert result["after"]["weighted_accessible_pop_est"] == 345
    assert all(run["chosen_ids"] == ["K2"] and run["spent_units"] == 1 for run in comparison(result, "random")["runs"])


def test_zero_weights_and_zero_budget_do_not_invent_weighted_coverage(tiny_city):
    scenario = heat_scenario(tiny_city, weights={key: 0 for key in tiny_city["heat_weights"]})
    result = plan(tiny_city, scenario, 2, 300)
    assert result["chosen_ids"] == []
    assert result["after"]["weighted_coverage"] is None
    assert result["greedy_gap"] == "N/A"
    normal = plan(tiny_city, heat_scenario(tiny_city), 0, 300)
    assert normal["chosen_ids"] == []
    assert normal["spent_units"] == 0
    assert normal["after"]["weighted_accessible_pop_est"] == 0
    assert all(run["spent_units"] == 0 for run in comparison(normal, "random")["runs"])
    validate_plan_result(normal)


def test_missing_candidate_cost_and_walk_snap_are_excluded_for_all_methods(tiny_city):
    for record in tiny_city["facilities"]:
        if record["facility_id"] == "K1":
            record["cost_units"] = None
        elif record["facility_id"] == "K2":
            record["walk_node_id"] = None
    result = plan(tiny_city, heat_scenario(tiny_city), 5, 300)
    assert result["requested_candidate_count"] == 2
    assert result["candidate_count"] == 0
    assert result["excluded_candidates"] == {"K1": "unknown_cost", "K2": "unmapped_walk_node"}
    assert result["chosen_ids"] == []
    assert all(run["chosen_ids"] == [] for run in comparison(result, "random")["runs"])


@pytest.mark.parametrize("weight", [-1, float("inf"), float("nan")])
def test_invalid_heat_weights_rejected(tiny_city, weight):
    scenario = heat_scenario(tiny_city)
    scenario["demand_weights"][0]["weight"] = weight
    with pytest.raises(ValueError, match="weight for cell"):
        plan(tiny_city, scenario, 1, 300)


def test_duplicate_unknown_and_non_candidate_ids_rejected(tiny_city):
    scenario = heat_scenario(tiny_city)
    scenario["demand_weights"].append(scenario["demand_weights"][0].copy())
    with pytest.raises(ValueError, match="Duplicate heat demand weight"):
        plan(tiny_city, scenario, 1, 300)
    scenario = heat_scenario(tiny_city)
    scenario["demand_weights"][0]["cell_id"] = "unknown"
    with pytest.raises(ValueError, match="Unknown heat demand cell_id"):
        plan(tiny_city, scenario, 1, 300)
    with pytest.raises(ValueError, match="unique nonempty"):
        plan(tiny_city, heat_scenario(tiny_city, candidates=["K1", "K1"]), 1, 300)
    with pytest.raises(ValueError, match="Unknown cooling_candidate"):
        plan(tiny_city, heat_scenario(tiny_city, candidates=["H1"]), 1, 300)


def test_walk_graphml_path_support(tiny_city, tmp_path):
    path = tmp_path / "walk.graphml"
    nx.write_graphml(tiny_city["walk"], path)
    result = plan({**tiny_city, "walk": path}, heat_scenario(tiny_city), 1, 300)
    assert result["chosen_ids"] == ["K1"]
    assert result["after"]["weighted_accessible_pop_est"] == 495


def test_heat_shortlist_and_timeout_use_same_candidate_pool(tiny_city):
    scenario = heat_scenario(tiny_city, candidates=["K2", "K1"])
    limited = plan(tiny_city, scenario, 1, 300, max_candidates=1)
    assert limited["candidate_ids"] == ["K1"]
    assert limited["candidate_coverage"]["K2"]["shortlisted"] is False
    assert all(run["chosen_ids"] == ["K1"] for run in comparison(limited, "random")["runs"])
    timeout = plan(tiny_city, scenario, 1, 300, time_budget_s=0)
    assert timeout["status"] == "timeout"
    assert timeout["chosen_ids"] == []
    assert timeout["greedy_gap"] == "N/A"
    assert comparison(timeout, "random")["mean_weighted_gain_accessible_pop_est"] is None
    json.dumps(timeout, allow_nan=False)
