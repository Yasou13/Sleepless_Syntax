import networkx as nx

from resilience.crew_recovery import _choose_schedule, _class_constrained_schedule
from resilience.flood_opt import _FloodSearch, prepare_flood
from resilience.schema import CityBundle, DemandCell, Facility, Manifest


def _city_and_scenario():
    graph = nx.MultiDiGraph(kind="SYNTHETIC")
    for node in "ABC":
        graph.add_node(node)
    graph.add_edge("A", "B", key="0", physical_segment_id="AB", travel_time_s=600.0, length_m=1000.0)
    graph.add_edge("B", "C", key="0", physical_segment_id="BC", travel_time_s=600.0, length_m=1000.0)
    city = CityBundle(
        Manifest("2", "toy", [0, 0, 1, 1], "EPSG:4326", 2025, [], kind="SYNTHETIC"),
        graph, nx.MultiDiGraph(),
        [DemandCell("a", 10.0, 0.1, 0.1, True, "A", "A", {"drive": "snapped", "walk": "snapped"})],
        [Facility("H", "hospital", 0.2, 0.2, "C", "C", "assumed", None, None, "fixture")],
        {"type": "FeatureCollection", "features": []},
    )
    scenario = {
        "edge_impacts": [
            {"u": "A", "v": "B", "key": "0", "physical_segment_id": "AB", "status": "slow",
             "multiplier": 2.0, "reopen_cost_units": 1.0},
            {"u": "B", "v": "C", "key": "0", "physical_segment_id": "BC", "status": "closed",
             "multiplier": None, "reopen_cost_units": 1.0},
        ]
    }
    return city, scenario


def test_recovery_can_repair_slow_segments_and_scores_shorter_hospital_routes():
    city, scenario = _city_and_scenario()
    impacts = scenario["edge_impacts"]
    default_state = prepare_flood(city, city.drive, impacts, 1800)
    assert default_state.candidate_costs == {"BC": 1.0}

    state = prepare_flood(city, city.drive, impacts, 1800, include_slow_candidates=True)
    assert state.candidate_costs == {"AB": 1.0, "BC": 1.0}
    search = _FloodSearch(city, state, 1800, 2, ["AB", "BC"], objective_mode="capped_travel_time")

    assert search.objective(frozenset({"BC"})) > 0.0
    assert search.objective(frozenset({"AB", "BC"})) > search.objective(frozenset({"BC"}))
    assert search.objective(frozenset({"AB", "BC"})) > search.objective(frozenset({"BC"}))


def test_crew_assignment_search_never_worsens_priority_schedule():
    tasks = ["A", "B", "C"]
    durations = {"A": 3.0, "B": 2.0, "C": 1.0}
    values = {frozenset(): 0.0, frozenset({"A"}): 10.0, frozenset({"B"}): 30.0,
              frozenset({"C"}): 5.0, frozenset({"A", "B"}): 50.0,
              frozenset({"A", "C"}): 20.0, frozenset({"B", "C"}): 40.0,
              frozenset(tasks): 60.0}

    result = _choose_schedule(tasks, durations, 2, lambda ids: values[ids],
                              baseline_access=60.0, disrupted_access=0.0)

    assert result["evaluated_orders"] == 6
    assert result["person_hours_without_30min_access_est"] <= result["priority_baseline_person_hours_est"]
    assert len(result["assignments"]) == 3
    assert result["makespan_h"] == 3.0


def test_class_constrained_schedule_keeps_specialized_crews_on_their_tasks():
    tasks = ["D1", "D2", "P1"]
    values = {frozenset(): 0.0, frozenset({"D1"}): 1.0, frozenset({"D2"}): 2.0,
              frozenset({"P1"}): 3.0, frozenset({"D1", "D2"}): 4.0,
              frozenset({"D1", "P1"}): 5.0, frozenset({"D2", "P1"}): 6.0,
              frozenset(tasks): 7.0}
    result = _class_constrained_schedule(
        tasks, {"D1": 4.0, "D2": 4.0, "P1": 3.0},
        {"D1": "Damaged", "D2": "Damaged", "P1": "Possibly damaged"},
        {"Damaged": [1, 2], "Possibly damaged": [3]},
        lambda ids: values[ids], 7.0, 0.0)
    by_task = {row["task_id"]: row for row in result["assignments"]}
    assert by_task["D1"]["crew"] in {1, 2}
    assert by_task["D2"]["crew"] in {1, 2}
    assert by_task["P1"]["crew"] == 3
    assert by_task["P1"]["crew_role"] == "saha kontrolü / geçiş doğrulaması"
    assert result["makespan_h"] == 4.0
