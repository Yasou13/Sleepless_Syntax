import json
from copy import deepcopy
from types import SimpleNamespace

import networkx as nx
import pytest

from resilience.access import calculate_access
from resilience.optimize import apply_flood, prepare_flood, restore
from tests.test_access import (
    assert_population_conservation,
    demand_cell,
    facility,
    synthetic_city,
    tiny_city,
)


def impact(u, v, key, segment, status="closed", multiplier=None, cost=1):
    return {
        "u": u, "v": v, "key": key, "physical_segment_id": segment,
        "status": status, "multiplier": multiplier, "reopen_cost_units": cost,
        "reason": "SYNTHETIC test scenario",
    }


def tiny_impacts(city):
    closed = set(city["flood_closed_segments"])
    return [
        impact(u, v, key, data["physical_segment_id"])
        for u, v, key, data in city["drive"].edges(keys=True, data=True)
        if data["physical_segment_id"] in closed
    ]


def test_frozen_fixture_before_and_disrupted_metrics(tiny_city):
    graph = tiny_city["drive"]
    original = deepcopy(graph)
    state = prepare_flood(tiny_city, graph, tiny_impacts(tiny_city), tiny_city["threshold_s"])

    assert state.before["accessible_pop_est"] == 250
    assert state.disrupted["accessible_pop_est"] == 170
    assert state.disrupted["unreachable_mapped_pop_est"] == 180
    assert state.before["source_kinds"] == ["SYNTHETIC"]
    assert state.disrupted["kind"] == "SCENARIO"
    assert state.disrupted["source_kinds"] == ["SCENARIO", "SYNTHETIC"]
    assert state.candidate_costs == {"BC": 1, "BC_ALT": 1, "CE": 1}
    assert state.graph.number_of_edges() == 5
    assert state.spent_units == 0
    assert state.restored_ids == set()
    assert set(state.graph.nodes) == set(graph.nodes)
    assert nx.utils.graphs_equal(graph, original)
    assert_population_conservation(state.before)
    assert_population_conservation(state.disrupted)
    json.dumps(state.disrupted, allow_nan=False)


@pytest.mark.parametrize(("segment", "accessible", "gain"), [
    ("BC", 250, 80), ("BC_ALT", 170, 0), ("CE", 170, 0),
])
def test_each_frozen_segment_independently(tiny_city, segment, accessible, gain):
    graph = tiny_city["drive"]
    state = prepare_flood(tiny_city, graph, tiny_impacts(tiny_city), 300)
    expected_edges = {
        (u, v, key) for u, v, key, data in graph.edges(keys=True, data=True)
        if data["physical_segment_id"] == segment
    }

    assert restore(state, segment) == 1
    after = calculate_access(tiny_city, state.graph, "hospital", 300)

    assert after["accessible_pop_est"] == accessible
    assert after["accessible_pop_est"] - state.disrupted["accessible_pop_est"] == gain
    assert state.disrupted["accessible_pop_est"] == 170
    assert state.spent_units == 1
    assert state.restored_ids == {segment}
    assert state.graph.number_of_edges() == 5 + len(expected_edges)
    assert all(state.graph.has_edge(*edge) for edge in expected_edges)
    for u, v, key, data in graph.edges(keys=True, data=True):
        if data["physical_segment_id"] in tiny_city["flood_closed_segments"] and (u, v, key) not in expected_edges:
            assert not state.graph.has_edge(u, v, key)
    assert graph.number_of_edges() == 11
    assert_population_conservation(after)


def test_application_preserves_exact_directions_parallel_keys_and_original_graph():
    graph = nx.MultiDiGraph(kind="OBSERVED")
    graph.add_edge("A", "B", key="0", physical_segment_id="S", travel_time_s=10)
    graph.add_edge("B", "A", key="0", physical_segment_id="S", travel_time_s=20)
    graph.add_edge("A", "B", key="1", physical_segment_id="P", travel_time_s=30)
    graph.add_edge("B", "C", key="0", physical_segment_id="T", travel_time_s=40)
    graph.add_node("isolated")
    original = deepcopy(graph)
    impacts = [
        impact("A", "B", "0", "S"),
        SimpleNamespace(**impact("B", "A", "0", "S", "slow", 2.5)),
        impact("B", "C", "0", "T", "open", 1),
    ]

    disrupted = apply_flood(graph, impacts)

    assert not disrupted.has_edge("A", "B", "0")
    assert disrupted.edges["B", "A", "0"]["travel_time_s"] == 50
    assert disrupted.edges["A", "B", "1"]["travel_time_s"] == 30
    assert disrupted.edges["B", "C", "0"]["travel_time_s"] == 40
    assert not disrupted.has_edge("C", "B", "0")
    assert set(disrupted.nodes) == set(graph.nodes)
    assert disrupted.graph["kind"] == "SCENARIO"
    assert disrupted.graph["source_kinds"] == ["OBSERVED"]
    assert nx.utils.graphs_equal(graph, original)


def test_physical_segment_restores_all_keys_once_including_slow_directions():
    graph = nx.MultiDiGraph(kind="SYNTHETIC")
    graph.add_edge("A", "B", key="0", physical_segment_id="S", travel_time_s=10, length_m=100)
    graph.add_edge("A", "B", key="1", physical_segment_id="S", travel_time_s=20, length_m=90)
    graph.add_edge("B", "A", key="0", physical_segment_id="S", travel_time_s=30, length_m=100)
    graph.add_edge("A", "B", key="2", physical_segment_id="P", travel_time_s=80)
    graph.add_edge("B", "C", key="0", physical_segment_id="T", travel_time_s=10)
    original = deepcopy(graph)
    city = synthetic_city([demand_cell("a", "A", 10)], [facility("H", "C")])
    impacts = [
        impact("A", "B", "0", "S", cost=2.5),
        impact("A", "B", "1", "S", "slow", 3, cost=2.5),
        impact("B", "A", "0", "S", cost=2.5),
        impact("A", "B", "2", "P", "slow", 2, cost=4),
    ]
    state = prepare_flood(city, graph, impacts, 30)
    assert state.candidate_costs == {"S": 2.5}
    assert state.before["accessible_pop_est"] == 10
    assert state.disrupted["accessible_pop_est"] == 0

    assert restore(state, "S") == 2.5
    assert restore(state, "S") == 0
    assert state.restored_ids == {"S"}
    assert state.spent_units == 2.5
    for edge in [("A", "B", "0"), ("A", "B", "1"), ("B", "A", "0")]:
        assert state.graph.edges[edge] == original.edges[edge]
    assert state.graph.edges["A", "B", "2"]["travel_time_s"] == 160
    assert not state.graph.has_edge("C", "B", "0")
    assert calculate_access(city, state.graph, "hospital", 30)["accessible_pop_est"] == 10
    assert nx.utils.graphs_equal(graph, original)
    with pytest.raises(ValueError, match="Unknown restoration candidate"):
        restore(state, "P")
    assert state.spent_units == 2.5


def test_one_way_segment_restoration_does_not_invent_reverse_edge():
    graph = nx.MultiDiGraph(kind="SYNTHETIC")
    graph.add_edge("A", "B", key="0", physical_segment_id="AB", travel_time_s=10)
    city = synthetic_city([demand_cell("a", "A", 3)], [facility("H", "B")])
    state = prepare_flood(city, graph, [impact("A", "B", "0", "AB")], 10)
    assert state.disrupted["accessible_pop_est"] == 0
    assert restore(state, "AB") == 1
    assert state.graph.has_edge("A", "B", "0")
    assert not state.graph.has_edge("B", "A", "0")
    assert calculate_access(city, state.graph, "hospital", 10)["accessible_pop_est"] == 3


def test_empty_impacts_are_a_copy_with_no_candidates(tiny_city):
    graph = tiny_city["drive"]
    state = prepare_flood(tiny_city, graph, [], 300)
    assert state.graph is not graph
    assert state.graph.number_of_edges() == 11
    assert state.candidate_costs == {}
    assert state.before["accessible_pop_est"] == state.disrupted["accessible_pop_est"] == 250
    with pytest.raises(ValueError, match="Unknown restoration candidate"):
        restore(state, "BC")


@pytest.mark.parametrize(("updates", "message"), [
    ({"key": "missing"}, "Unknown flood edge"),
    ({"key": 0}, "must be nonempty strings"),
    ({"physical_segment_id": "wrong"}, "physical_segment_id mismatch"),
    ({"status": "invalid"}, "Invalid flood status"),
    ({"status": "slow", "multiplier": None}, "multiplier"),
    ({"status": "slow", "multiplier": 0.5}, "multiplier"),
    ({"status": "slow", "multiplier": float("inf")}, "multiplier"),
    ({"status": "closed", "multiplier": float("nan")}, "multiplier"),
    ({"reopen_cost_units": 0}, "reopen_cost_units"),
    ({"reopen_cost_units": -1}, "reopen_cost_units"),
    ({"reopen_cost_units": float("inf")}, "reopen_cost_units"),
])
def test_invalid_impact_is_rejected_without_mutating_graph(tiny_city, updates, message):
    graph = tiny_city["drive"]
    original = deepcopy(graph)
    invalid = impact("B", "C", "0", "BC")
    invalid.update(updates)
    with pytest.raises(ValueError, match=message):
        apply_flood(graph, [impact("C", "E", "0", "CE"), invalid])
    assert nx.utils.graphs_equal(graph, original)


def test_duplicate_impacts_and_conflicting_segment_costs_rejected(tiny_city):
    graph = tiny_city["drive"]
    edge = impact("B", "C", "0", "BC")
    with pytest.raises(ValueError, match="Duplicate flood impact"):
        apply_flood(graph, [edge, edge])
    with pytest.raises(ValueError, match="Conflicting reopen_cost_units"):
        apply_flood(graph, [edge, impact("C", "B", "0", "BC", cost=2)])
    assert graph.number_of_edges() == 11
