import json
from types import SimpleNamespace

import networkx as nx
import pytest

from resilience.access import calculate_access


def demand_cell(cell_id, node, pop, in_core=True):
    status = "unmapped" if node is None else "mapped"
    return {
        "cell_id": cell_id,
        "pop_est": pop,
        "drive_node_id": node,
        "walk_node_id": node,
        "in_core": in_core,
        "snap_status": {"drive": status, "walk": status},
    }


def facility(facility_id, node, facility_type="hospital", availability="assumed"):
    return {
        "facility_id": facility_id,
        "type": facility_type,
        "drive_node_id": node,
        "walk_node_id": node,
        "availability": availability,
        "capacity": None,
        "cost_units": 1 if facility_type == "cooling_candidate" else None,
        "source": "SYNTHETIC",
    }


def synthetic_city(demand, facilities):
    return {"kind": "SYNTHETIC", "demand": demand, "facilities": facilities}


@pytest.fixture
def tiny_city():
    """Frozen SYNTHETIC v2 fixture from AGENTS.md, independent of city loader."""
    coordinates = {
        "A": (-0.41, 39.44),
        "B": (-0.40, 39.44),
        "C": (-0.39, 39.44),
        "D": (-0.38, 39.44),
        "E": (-0.39, 39.45),
        "F": (-0.38, 39.45),
    }
    graph = nx.MultiDiGraph(kind="SYNTHETIC")
    for node, (lon, lat) in coordinates.items():
        graph.add_node(node, x=lon, y=lat)
    edges = [
        ("A", "B", "0", "AB", 120), ("B", "A", "0", "AB", 120),
        ("B", "C", "0", "BC", 120), ("C", "B", "0", "BC", 120),
        ("B", "C", "1", "BC_ALT", 360), ("C", "B", "1", "BC_ALT", 360),
        ("C", "D", "0", "CD", 120), ("D", "C", "0", "CD", 120),
        ("C", "E", "0", "CE", 120), ("E", "C", "0", "CE", 120),
        ("E", "F", "0", "EF", 120),
    ]
    for u, v, key, segment, seconds in edges:
        graph.add_edge(u, v, key=key, physical_segment_id=segment,
                       travel_time_s=seconds, length_m=1000)

    demand = []
    for cell_id, node, pop in [
        ("a", "A", 100), ("b", "B", 80), ("c", "C", 60),
        ("d", "D", 40), ("e", "E", 50), ("f", "F", 20), ("x", None, 10),
    ]:
        cell = demand_cell(cell_id, node, pop)
        point = coordinates[node] if node is not None else (-0.42, 39.43)
        cell["geometry"] = {"type": "Point", "coordinates": list(point)}
        demand.append(cell)

    facilities = []
    for facility_id, node, facility_type in [
        ("H1", "D", "hospital"), ("H2", "F", "hospital"),
        ("K1", "B", "cooling_candidate"), ("K2", "E", "cooling_candidate"),
    ]:
        record = facility(facility_id, node, facility_type)
        record["geometry"] = {"type": "Point", "coordinates": list(coordinates[node])}
        facilities.append(record)

    return {
        "city_id": "tiny_city",
        "kind": "SYNTHETIC",
        "manifest": {"city_id": "tiny_city", "schema_version": "2", "kind": "SYNTHETIC"},
        "drive": graph,
        "walk": graph.copy(),
        "demand": demand,
        "facilities": facilities,
        "flood_closed_segments": ["BC", "BC_ALT", "CE"],
        "heat_weights": {cell["cell_id"]: 1.5 for cell in demand},
        "heat_candidate_ids": ["K1", "K2"],
        "threshold_s": 300,
        "budget_units": 1,
        "seed": 42,
    }


def assert_population_conservation(result):
    assert result["total_pop"] == pytest.approx(
        result["accessible_pop_est"]
        + result["inaccessible_mapped_pop_est"]
        + result["unmapped_pop"]
    )
    assert result["mapped_pop"] == pytest.approx(
        result["accessible_pop_est"] + result["inaccessible_mapped_pop_est"]
    )


def test_frozen_tiny_city_baseline(tiny_city):
    graph = tiny_city["drive"]
    original_edges = list(graph.edges(keys=True, data=True))
    result = calculate_access(tiny_city, graph, "hospital", tiny_city["threshold_s"])

    assert result["total_pop"] == 360
    assert result["mapped_pop"] == 350
    assert result["unmapped_pop"] == 10
    assert result["accessible_pop_est"] == 250
    assert result["inaccessible_mapped_pop_est"] == 100
    assert result["unreachable_mapped_pop_est"] == 0
    assert result["coverage_all_core"] == pytest.approx(250 / 360)
    assert result["coverage_mapped_only"] == pytest.approx(250 / 350)
    assert result["travel_time_reachable_s"] == pytest.approx(129.6)
    assert result["median_travel_time_reachable_s"] == 120
    assert result["active_facility_nodes"] == ["D", "F"]
    assert result["kind"] == "SCENARIO"
    assert result["source_kinds"] == ["SYNTHETIC"]
    assert result["weighted_coverage"] is None
    assert result["cell_access"]["a"]["travel_time_s"] == 360
    assert result["cell_access"]["a"]["unreachable"] is False
    assert result["cell_access"]["a"]["accessible"] is False
    assert list(graph.edges(keys=True, data=True)) == original_edges
    assert_population_conservation(result)


def test_flood_fixture_access_on_disrupted_graph(tiny_city):
    graph = tiny_city["drive"].copy()
    closed = set(tiny_city["flood_closed_segments"])
    graph.remove_edges_from([
        (u, v, key) for u, v, key, data in graph.edges(keys=True, data=True)
        if data["physical_segment_id"] in closed
    ])
    result = calculate_access(tiny_city, graph, "hospital", 300)
    assert result["accessible_pop_est"] == 170
    assert result["unreachable_mapped_pop_est"] == 180
    assert result["cell_access"]["b"]["travel_time_s"] is None
    assert result["cell_access"]["b"]["unreachable"] is True
    assert tiny_city["drive"].number_of_edges() == 11
    assert_population_conservation(result)


def test_three_node_directed_graph_uses_reverse_and_inclusive_threshold():
    graph = nx.DiGraph()
    graph.add_edge("A", "B", travel_time_s=120)
    graph.add_edge("B", "C", travel_time_s=120)
    city = synthetic_city(
        [demand_cell("a", "A", 10), demand_cell("b", "B", 20), demand_cell("c", "C", 30)],
        [facility("H", "B")],
    )
    result = calculate_access(city, graph, "hospital", 120)
    assert result["accessible_pop_est"] == 30
    assert result["cell_access"]["a"]["travel_time_s"] == 120
    assert result["cell_access"]["b"]["travel_time_s"] == 0
    assert result["cell_access"]["c"]["travel_time_s"] is None
    assert result["cell_access"]["c"]["unreachable"] is True
    assert_population_conservation(result)


def test_parallel_edges_and_direction_specific_weights():
    graph = nx.MultiDiGraph()
    graph.add_edge("A", "B", key="0", travel_time_s=50)
    graph.add_edge("A", "B", key="1", travel_time_s=10)
    graph.add_edge("B", "A", key="0", travel_time_s=70)
    demand = [demand_cell("a", "A", 10), demand_cell("b", "B", 20)]
    forward = calculate_access(synthetic_city(demand, [facility("H", "B")]), graph, "hospital", 10)
    backward = calculate_access(synthetic_city(demand, [facility("H", "A")]), graph, "hospital", 10)
    assert forward["cell_access"]["a"]["travel_time_s"] == 10
    assert forward["accessible_pop_est"] == 30
    assert backward["cell_access"]["b"]["travel_time_s"] == 70
    assert backward["accessible_pop_est"] == 10
    assert graph.number_of_edges() == 3


def test_disconnected_component_counts_as_mapped_unreachable():
    graph = nx.MultiDiGraph()
    graph.add_edge("A", "B", travel_time_s=60)
    graph.add_edge("C", "D", travel_time_s=20)
    city = synthetic_city([demand_cell("a", "A", 5), demand_cell("c", "C", 7)], [facility("H", "B")])
    result = calculate_access(city, graph, "hospital", 60)
    assert result["mapped_pop"] == 12
    assert result["accessible_pop_est"] == 5
    assert result["unreachable_mapped_pop_est"] == 7
    assert result["cell_access"]["c"]["unmapped"] is False
    assert result["cell_access"]["c"]["unreachable"] is True
    assert_population_conservation(result)


def test_empty_facilities(tiny_city):
    tiny_city["facilities"] = []
    result = calculate_access(tiny_city, tiny_city["drive"], "hospital", 300)
    assert result["accessible_pop_est"] == 0
    assert result["inaccessible_mapped_pop_est"] == 350
    assert result["unreachable_mapped_pop_est"] == 350
    assert result["unmapped_pop"] == 10
    assert result["coverage_all_core"] == 0
    assert result["travel_time_reachable_s"] is None
    assert result["cell_access"]["d"]["unreachable"] is True
    assert_population_conservation(result)


def test_empty_graph(tiny_city):
    result = calculate_access(tiny_city, nx.MultiDiGraph(), "hospital", 300)
    assert result["total_pop"] == 360
    assert result["mapped_pop"] == 0
    assert result["accessible_pop_est"] == 0
    assert result["inaccessible_mapped_pop_est"] == 0
    assert result["unmapped_pop"] == 360
    assert result["coverage_mapped_only"] is None
    assert result["cell_access"]["d"]["unmapped"] is True
    assert_population_conservation(result)


def test_null_and_missing_nodes_remain_unmapped():
    graph = nx.MultiDiGraph()
    graph.add_node("H")
    city = synthetic_city(
        [demand_cell("x", None, 10), demand_cell("y", "missing", 20)],
        [facility("H1", "H")],
    )
    result = calculate_access(city, graph, "hospital", 0)
    assert result["unmapped_pop"] == 30
    for cell in result["cell_access"].values():
        assert cell["travel_time_s"] is None
        assert cell["unmapped"] is True
        assert cell["unreachable"] is None
    assert_population_conservation(result)


def test_core_only_and_multiple_cells_per_node():
    graph = nx.MultiDiGraph()
    graph.add_edge("A", "B", travel_time_s=1)
    city = synthetic_city([
        demand_cell("a1", "A", 1.25), demand_cell("a2", "A", 2.75),
        demand_cell("outside", "B", 99, in_core=False),
    ], [facility("H", "B")])
    result = calculate_access(city, graph, "hospital", 1)
    assert result["total_pop"] == 4
    assert result["accessible_pop_est"] == 4
    assert result["travel_time_reachable_s"] == 1
    assert "outside" not in result["cell_access"]
    assert_population_conservation(result)


def test_unavailable_and_unsnapped_facilities_are_excluded():
    graph = nx.MultiDiGraph()
    graph.add_node("A")
    city = synthetic_city([demand_cell("a", "A", 10)], [
        facility("unknown", "A", availability="unknown"),
        facility("unsnapped", None),
        facility("other_service", "A", "cooling_candidate"),
    ])
    result = calculate_access(city, graph, "hospital", 0)
    assert result["active_facility_nodes"] == []
    assert result["accessible_pop_est"] == 0
    assert result["inaccessible_mapped_pop_est"] == 10
    assert result["warnings"]


def test_independent_walk_snap_and_existing_cooling_facility():
    graph = nx.MultiDiGraph()
    graph.add_edge("walk_a", "walk_h", travel_time_s=50)
    cell = demand_cell("a", "drive_a", 10)
    cell["walk_node_id"] = "walk_a"
    existing = facility("K", "drive_h", "cooling_existing", "observed")
    existing["walk_node_id"] = "walk_h"
    candidate = facility("candidate", "walk_a", "cooling_candidate")
    result = calculate_access(synthetic_city([cell], [existing, candidate]), graph, "cooling", 50)
    assert result["active_facility_nodes"] == ["walk_h"]
    assert result["accessible_pop_est"] == 10
    assert result["cell_access"]["a"]["travel_time_s"] == 50


def test_empty_core_has_null_coverage():
    result = calculate_access(synthetic_city([], []), nx.MultiDiGraph(), "hospital", 0)
    assert result["total_pop"] == 0
    assert result["coverage_all_core"] is None
    assert result["coverage_mapped_only"] is None
    assert_population_conservation(result)


@pytest.mark.parametrize("weight", [-1, float("nan"), float("inf"), float("-inf"), None])
def test_invalid_weight_rejected_even_on_disconnected_parallel_edge(weight):
    graph = nx.MultiDiGraph()
    graph.add_edge("A", "B", travel_time_s=1)
    graph.add_edge("C", "D", key="0", travel_time_s=1)
    graph.add_edge("C", "D", key="1", travel_time_s=weight)
    city = synthetic_city([demand_cell("a", "A", 10)], [facility("H", "B")])
    with pytest.raises(ValueError, match="travel_time_s"):
        calculate_access(city, graph, "hospital", 1)


def test_missing_edge_weight_rejected():
    graph = nx.MultiDiGraph()
    graph.add_edge("A", "B")
    with pytest.raises(ValueError, match="travel_time_s"):
        calculate_access(synthetic_city([], []), graph, "hospital", 0)


@pytest.mark.parametrize("value", [-1, float("nan"), float("inf")])
def test_invalid_population_and_threshold_rejected(value):
    graph = nx.MultiDiGraph()
    graph.add_node("A")
    with pytest.raises(ValueError, match="pop_est"):
        calculate_access(synthetic_city([demand_cell("a", "A", value)], []), graph, "hospital", 0)
    with pytest.raises(ValueError, match="threshold_s"):
        calculate_access(synthetic_city([], []), graph, "hospital", value)


def test_undirected_graph_is_rejected():
    with pytest.raises(ValueError, match="directed"):
        calculate_access(synthetic_city([], []), nx.Graph(), "hospital", 0)


def test_json_contains_no_nonfinite_values(tiny_city):
    tiny_city["facilities"] = []
    result = calculate_access(tiny_city, tiny_city["drive"], "hospital", 300)
    decoded = json.loads(json.dumps(result, allow_nan=False))
    assert decoded["cell_access"]["a"]["travel_time_s"] is None
    assert decoded["cell_access"]["a"]["unreachable"] is True
    assert decoded["cell_access"]["x"]["unmapped"] is True
    assert decoded["cell_access"]["x"]["unreachable"] is None
    assert decoded["travel_time_reachable_s"] is None


def test_population_overflow_is_rejected():
    graph = nx.MultiDiGraph()
    graph.add_node("A")
    city = synthetic_city([
        demand_cell("a", "A", 1e308), demand_cell("b", "A", 1e308),
    ], [facility("H", "A")])
    with pytest.raises(ValueError, match="Population sum"):
        calculate_access(city, graph, "hospital", 0)


def test_object_city_and_geojson_records_preserve_provenance():
    graph = nx.MultiDiGraph(kind="OBSERVED")
    graph.add_node("A")
    city = SimpleNamespace(
        manifest={"datasets": [{"kind": "MODEL_ESTIMATE", "status": "available"}]},
        demand={"type": "FeatureCollection", "features": [
            {"type": "Feature", "properties": demand_cell("a", "A", 10)},
        ]},
        facilities=[SimpleNamespace(**facility("H", "A", availability="observed"))],
    )
    result = calculate_access(city, graph, "hospital", 0)
    assert result["accessible_pop_est"] == 10
    assert result["source_kinds"] == ["MODEL_ESTIMATE", "OBSERVED"]
