"""D1 tests: name-neutral SHA-256 tie-breaking, extended pair lookahead, 1-swap, and fairness invariants."""
from __future__ import annotations

import copy
from pathlib import Path

import networkx as nx
import pytest

from resilience import atlasova
from resilience.optimize import plan
from resilience.search import _BudgetSearch, _SearchTimeout, tie_key
from resilience.sources.city import load_city

ROOT = Path(__file__).resolve().parents[1]


def _make_graph_city(edge_specs, demand_specs):
    G = nx.MultiDiGraph(kind="SYNTHETIC", crs="EPSG:4326", network_type="drive")
    nodes = {"H"}
    for u, v, seg, t in edge_specs:
        nodes.update((u, v))
        G.add_edge(u, v, key="0", physical_segment_id=seg, travel_time_s=float(t), name=seg)
    for n in nodes:
        G.add_node(n, x=0.0, y=0.0)
    demand = [
        {"cell_id": cid, "pop_est": float(pop), "lon": 0.0, "lat": 0.0, "in_core": True,
         "drive_node_id": node, "walk_node_id": node, "snap_status": {"drive": "snapped"}, "snap_distance_m": {"drive": 0.0}}
        for cid, node, pop in demand_specs
    ]
    facilities = [
        {"facility_id": "H1", "type": "hospital", "lon": 0.0, "lat": 0.0,
         "drive_node_id": "H", "walk_node_id": "H", "availability": "assumed"}
    ]
    return {"city_id": "test_fair", "kind": "SYNTHETIC",
            "manifest": {"city_id": "test_fair", "schema_version": "2", "kind": "SYNTHETIC"},
            "drive": G, "walk": G, "demand": demand, "facilities": facilities}


def _scenario(city, impact_specs):
    return {
        "schema_version": "2", "city_id": city["city_id"], "scenario_id": "sc1",
        "hazard_type": "flood", "kind": "SCENARIO", "network": "drive", "source_refs": [],
        "edge_impacts": [
            {"u": u, "v": v, "key": "0", "physical_segment_id": seg,
             "status": "closed", "multiplier": None, "reopen_cost_units": float(cost), "reason": "test"}
            for u, v, seg, cost in impact_specs
        ],
    }


def test_tiny_city_contract_invariants_preserved():
    city = load_city(ROOT / "data" / "fixtures" / "tiny_city")
    pop = city.population_summary("drive")
    assert pop["total_pop"] == 360.0
    assert pop["mapped_pop"] == 350.0
    assert pop["unmapped_pop"] == 10.0
    sc = next((ROOT / "data" / "fixtures" / "tiny_city" / "hazards" / "flood").glob("*.json"))
    import json
    res = plan(city, json.loads(sc.read_text(encoding="utf-8")), 1, 300)
    assert res["before"]["accessible_pop_est"] == 250.0
    assert res["disrupted"]["accessible_pop_est"] == 170.0
    assert res["after"]["accessible_pop_est"] == 250.0
    assert res["chosen_ids"] == ["BC"]


def test_extended_pair_lookahead_beats_small_positive_single_and_sets_step_group():
    """When a single candidate gains 200 (cost 2, ratio 100) while a 2-segment serial pair
    gains 1000 (cost 1+1=2, ratio 500), extended lookahead chooses the pair and marks step_group."""
    city = _make_graph_city(
        [("N1", "M1", "seg_p1", 10), ("M1", "H", "seg_p2", 10), ("S1", "H", "seg_single", 10)],
        [("c_north", "N1", 1000), ("c_south", "S1", 200)],
    )
    sc = _scenario(city, [("N1", "M1", "seg_p1", 1), ("M1", "H", "seg_p2", 1), ("S1", "H", "seg_single", 2)])
    res = plan(city, sc, budget_units=2, threshold_s=60, grouping="segment")
    assert res["gain_accessible_pop_est"] == 1000.0
    assert set(res["chosen_ids"]) == {"seg_p1", "seg_p2"}
    assert res["greedy_pair_steps"] == 1
    assert res["greedy_gap"] == 0.0
    assert len(res["steps"]) == 2
    assert res["steps"][0].get("step_group") == "pair_1"
    assert res["steps"][1].get("step_group") == "pair_1"


def test_renaming_candidate_ids_preserves_greedy_and_distinct_cost_cheapest_gain():
    """Shuffling/renaming candidate IDs must NOT change greedy gain or distinct-cost cheapest gain."""
    city_a = _make_graph_city(
        [("N1", "M1", "aaa_bridge", 10), ("M1", "H", "aab_approach", 10),
         ("S1", "H", "zzz_south", 10), ("E1", "H", "mmm_east", 10)],
        [("c_n", "N1", 1000), ("c_s", "S1", 300), ("c_e", "E1", 150)],
    )
    sc_a = _scenario(city_a, [
        ("N1", "M1", "aaa_bridge", 1.5), ("M1", "H", "aab_approach", 1.2),
        ("S1", "H", "zzz_south", 2.0), ("E1", "H", "mmm_east", 1.0),
    ])
    # Rename every candidate ID adversarially (reversed alphabetical order)
    rename = {"aaa_bridge": "zzz_01", "aab_approach": "zzy_02", "zzz_south": "aaa_03", "mmm_east": "bbb_04"}
    city_b = _make_graph_city(
        [("N1", "M1", rename["aaa_bridge"], 10), ("M1", "H", rename["aab_approach"], 10),
         ("S1", "H", rename["zzz_south"], 10), ("E1", "H", rename["mmm_east"], 10)],
        [("c_n", "N1", 1000), ("c_s", "S1", 300), ("c_e", "E1", 150)],
    )
    sc_b = _scenario(city_b, [
        ("N1", "M1", rename["aaa_bridge"], 1.5), ("M1", "H", rename["aab_approach"], 1.2),
        ("S1", "H", rename["zzz_south"], 2.0), ("E1", "H", rename["mmm_east"], 1.0),
    ])

    for budget in (1, 2, 3, 4):
        ra = plan(city_a, sc_a, budget_units=budget, threshold_s=60, grouping="segment")
        rb = plan(city_b, sc_b, budget_units=budget, threshold_s=60, grouping="segment")
        ca = {c["method"]: c["gain_accessible_pop_est"] for c in ra["comparisons"]}
        cb = {c["method"]: c["gain_accessible_pop_est"] for c in rb["comparisons"]}
        assert ca["greedy"] == cb["greedy"], (budget, ca, cb)
        assert ca["cheapest"] == cb["cheapest"], (budget, ca, cb)
        assert ca["exhaustive"] == cb["exhaustive"]


def test_local_1swap_escapes_knapsack_trap():
    """Budget 2: cost-1 gives 51 (ratio 51/1), cost-2 gives 100 (ratio 50/1).
    Greedy alone takes cost-1 (51); 1-swap replaces it with cost-2 (100)."""
    city = _make_graph_city(
        [("A", "H", "cheap_small", 10), ("B", "H", "pricy_big", 10)],
        [("ca", "A", 51), ("cb", "B", 100)],
    )
    sc = _scenario(city, [("A", "H", "cheap_small", 1), ("B", "H", "pricy_big", 2)])
    res = plan(city, sc, budget_units=2, threshold_s=60, grouping="segment")
    assert res["gain_accessible_pop_est"] == 100.0
    assert res["chosen_ids"] == ["pricy_big"]


def test_pair_lookahead_timeout_falls_back_cleanly_to_single_step():
    """If time budget runs out during pair evaluation after finding a single step,
    greedy keeps the valid single step and records pair_lookahead_time_budget_fallback."""
    class SlowPairSearch(_BudgetSearch):
        lookahead = 2
        enable_local_swap = False

        def __init__(self):
            super().__init__(budget_units=2, candidate_costs={"a": 1, "b": 1, "c": 1}, initial_value=0.0)
            self.calls = 0

        def objective(self, chosen_ids):
            self.calls += 1
            return 10.0 * len(chosen_ids)

    s = SlowPairSearch()
    # Force check_time to expire on the 4th evaluation (right after the 3 single-step evals)
    counter = {"n": 0}
    orig_check = s.check_time

    def fake_check(deadline):
        counter["n"] += 1
        if counter["n"] > 8:
            raise _SearchTimeout

    s.check_time = fake_check
    sel = s.greedy(deadline=1e18)
    assert len(sel.chosen_ids) >= 1
    assert sel.stop_reason == "pair_lookahead_time_budget_fallback"


def test_comparable_greedy_labels_interrupted_pair_search_as_incomplete(monkeypatch):
    class ComparableSearch(_BudgetSearch):
        lookahead = 2
        require_complete_greedy = True

        def objective(self, chosen_ids):
            return 10.0 * len(chosen_ids)

    def expire(*args):
        raise _SearchTimeout

    search = ComparableSearch(2, {"a": 1, "b": 1}, 0.0)
    monkeypatch.setattr(search, "_pair_step", expire)
    result = search.greedy(deadline=1e18)
    assert result.status == "timeout"
    assert result.stop_reason == "time_budget_exceeded"


def test_pair_time_fraction_prevents_single_step_starvation():
    """Pair lookahead uses at most pair_time_fraction of the budget when single gains exist,
    so single-step greedy still finishes spending the full budget with status='complete'."""
    from time import perf_counter

    class BudgetedPairSearch(_BudgetSearch):
        lookahead = 2
        pair_time_fraction = 0.0  # force pair_deadline to expire immediately while full deadline remains
        enable_local_swap = False

        def __init__(self):
            super().__init__(budget_units=3, candidate_costs={"a": 1, "b": 1, "c": 1, "d": 1}, initial_value=0.0)

        def objective(self, chosen_ids):
            return 10.0 * len(chosen_ids)

    s = BudgetedPairSearch()
    sel = s.greedy(deadline=perf_counter() + 5.0)
    assert sel.status == "complete"
    assert sel.stop_reason == "pair_lookahead_time_budget_fallback"
    assert len(sel.chosen_ids) == 3
    assert sel.accessible_pop == 30.0


def test_atlasova_flood_cok_kotu_greedy_matches_optimum_and_beats_baselines():
    city = load_city(ROOT / "configs" / "atlasova.yaml")
    scs = {s["scenario_id"]: s for s in atlasova.flood_scenarios(city)}
    sc = scs["atlasova_a1_sel_cok_kotu"]
    for thr in (5, 10, 15):
        for budget in (2, 4, 6, 8):
            r = plan(city, sc, budget_units=budget, threshold_s=thr * 60, grouping="segment")
            comps = {c["method"]: c for c in r["comparisons"]}
            g = comps["greedy"]["gain_accessible_pop_est"]
            assert g >= comps["cheapest"]["gain_accessible_pop_est"]
            assert g >= comps["random"]["gain_accessible_pop_est"]
            ex = comps["exhaustive"]["gain_accessible_pop_est"]
            if ex > 0:
                assert (ex - g) / ex <= 0.05


def test_atlasova_all_exported_rows_fair_and_within_5pct_of_exhaustive():
    import json
    base = ROOT / "web" / "public" / "data" / "atlasova" / "scenarios"
    checked = 0
    for p in sorted(base.glob("*/*/plans.json")):
        doc = json.loads(p.read_text(encoding="utf-8"))
        for pl in doc["plans"]:
            if pl["budget_units"] <= 0:
                continue
            checked += 1
            comps = {c["method"]: c for c in pl["comparisons"]}
            use_w = doc["hazard"] in {"heat", "drought", "greening"} and comps["greedy"].get("weighted_gain_accessible_pop_est") is not None
            key = "weighted_gain_accessible_pop_est" if use_w else "gain_accessible_pop_est"
            g = comps["greedy"][key]
            assert g >= comps["cheapest"][key] - 1e-6, (doc["scenario_id"], pl["budget_units"], pl["threshold_min"])
            assert g >= comps["random"][key] - 1e-6, (doc["scenario_id"], pl["budget_units"], pl["threshold_min"])
            if comps.get("exhaustive", {}).get("status") == "complete":
                ex = comps["exhaustive"][key]
                if ex > 0:
                    assert (ex - g) / ex <= 0.05, (doc["scenario_id"], pl["budget_units"], g, ex)
    assert checked >= 80
