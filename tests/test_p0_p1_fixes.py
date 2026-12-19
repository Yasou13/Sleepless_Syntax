"""P0/P1 fixes: flooded hospitals, serial bottlenecks, reconnection shortlist, earthquake
expected impact, cell vulnerability weights, UHI score and greening plan (all SYNTHETIC)."""
from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import networkx as nx
import pytest

from resilience.evaluate import validate_plan_result
from resilience.hazards.drought import drought_status
from resilience.hazards.earthquake import plan_robust
from resilience.hazards.flood import build_flood_scenario
from resilience.hazards.greening import (
    DROUGHT_CONFLICT, NO_CELSIUS, build_greening_scenario, candidates_from_hotspots, drought_conflict, finalize,
    load_greening_candidates,
)
from resilience.hazards.heat import build_heat_scenario
from resilience.optimize import plan
from resilience.schema import dumps_strict
from resilience.sources.city import load_city
from resilience.sources.rainfall import load_rainfall_csv, load_reservoir_levels, load_reservoirs
from resilience.sources.thermal import heat_priority, load_heat_grid

ROOT = Path(__file__).resolve().parents[1]
TINY = ROOT / "data" / "fixtures" / "tiny_city"
GRID = ROOT / "data" / "fixtures" / "grid_city"
INPUTS = GRID / "inputs"


def mini_city(graph, pop_nodes, hospitals=("H",)):
    demand = [{"cell_id": f"c{n}", "pop_est": p, "drive_node_id": n, "walk_node_id": n, "in_core": True,
               "snap_status": {"drive": "snapped", "walk": "snapped"}} for n, p in pop_nodes.items()]
    facs = [{"facility_id": f"H_{h}", "type": "hospital", "drive_node_id": h, "walk_node_id": h,
             "availability": "assumed", "capacity": None, "cost_units": None, "source": "SYNTHETIC"} for h in hospitals]
    return {"city_id": "mini", "kind": "SYNTHETIC", "manifest": {"schema_version": "2", "city_id": "mini",
            "kind": "SYNTHETIC"}, "drive": graph, "walk": graph, "demand": demand, "facilities": facs}


def edge(g, u, v, seg, t=60, **attrs):
    for a, b in ((u, v), (v, u)):
        g.add_edge(a, b, key="0", physical_segment_id=seg, travel_time_s=t, length_m=100, **attrs)


def closures(graph, costs):
    return [{"u": u, "v": v, "key": k, "physical_segment_id": d["physical_segment_id"], "status": "closed",
             "multiplier": None, "reopen_cost_units": costs[d["physical_segment_id"]], "reason": "SYNTHETIC"}
            for u, v, k, d in graph.edges(keys=True, data=True) if d["physical_segment_id"] in costs]


def scenario(city, impacts, **extra):
    return {"schema_version": "2", "city_id": city["city_id"], "scenario_id": "s", "hazard_type": "flood",
            "kind": "SCENARIO", "assumptions": [], "source_refs": [{"kind": "SYNTHETIC"}], "edge_impacts": impacts,
            **extra}


# ---------------------------------------------------------------- P0-1
def test_disabled_hospital_reduces_access_on_tiny_city():
    city = load_city(TINY)
    sc = json.loads((TINY / "hazards" / "flood" / "tiny_flood.json").read_text(encoding="utf-8"))
    base = plan(city, sc, 1, 300)
    hit = plan(city, {**sc, "disabled_facility_ids": ["H1"]}, 1, 300)
    assert hit["disrupted"]["accessible_pop_est"] < base["disrupted"]["accessible_pop_est"]
    assert hit["disabled_facility_ids"] == ["H1"]
    assert any("disabled by the scenario" in w for w in hit["warnings"])
    assert base["before"]["accessible_pop_est"] == hit["before"]["accessible_pop_est"] == 250
    with pytest.raises(ValueError):
        plan(city, {**sc, "disabled_facility_ids": ["NOPE"]}, 1, 300)


def test_flood_polygon_over_grid_hospital_disables_it(tmp_path):
    city = load_city(GRID)
    h3 = next(f for f in city.facilities if f.facility_id == "H3")
    d = 0.0015
    poly = {"type": "FeatureCollection", "metadata": {"kind": "SCENARIO", "source_id": "test_box"},
            "features": [{"type": "Feature", "properties": {}, "geometry": {"type": "Polygon", "coordinates": [[
                [h3.lon - d, h3.lat - d], [h3.lon + d, h3.lat - d], [h3.lon + d, h3.lat + d],
                [h3.lon - d, h3.lat + d], [h3.lon - d, h3.lat - d]]]}}]}
    path = tmp_path / "box.geojson"
    path.write_text(json.dumps(poly), encoding="utf-8")
    sc = build_flood_scenario(city, path, "medium", metric_crs="EPSG:3857")
    assert sc["disabled_facility_ids"] == ["H3"] and sc["summary"]["hospitals_in_flood"] == 1
    with_h = plan(city, {**sc, "disabled_facility_ids": []}, 3, 300)
    without_h = plan(city, sc, 3, 300)
    assert without_h["disrupted"]["accessible_pop_est"] < with_h["disrupted"]["accessible_pop_est"]


# ---------------------------------------------------------------- P0-2
def serial_city():
    g = nx.MultiDiGraph(kind="SYNTHETIC")
    edge(g, "N", "B", "bridge", bridge="yes", name="Köprü X")
    edge(g, "B", "H", "approach", name="Bağlantı Yolu")
    return mini_city(g, {"N": 100})


@pytest.mark.parametrize("grouping", ["segment", "corridor"])
def test_serial_bottleneck_with_different_names_is_fully_restored(grouping):
    city = serial_city()
    sc = scenario(city, closures(city["drive"], {"bridge": 1, "approach": 1}))
    result = plan(city, sc, 2, 600, grouping=grouping)
    assert result["gain_accessible_pop_est"] == 100
    if grouping == "corridor":
        assert result["chosen_ids"] == ["grp:approach"]
        assert result["intervention_groups"]["grp:approach"] == ["approach", "bridge"]
    else:
        assert result["greedy_pair_steps"] == 1


def test_reconnection_shortlist_finds_cheap_bottleneck_off_the_shortest_path():
    g = nx.MultiDiGraph(kind="SYNTHETIC")
    edge(g, "N", "a", "r1a", t=30)   # fast route, two expensive closures
    g.add_edge("N", "a", key="1", physical_segment_id="r1a", travel_time_s=30.0, name="r1a", highway="local")
    edge(g, "a", "H", "r1b", t=30)
    edge(g, "N", "b", "r2a", t=100)  # slower route, one cheap closure
    edge(g, "b", "H", "r2b", t=100)
    city = mini_city(g, {"N": 100})
    sc = scenario(city, closures(g, {"r1a": 3, "r1b": 3, "r2a": 1}))
    new = plan(city, sc, 1, 300, max_candidates=1)
    old = plan(city, sc, 1, 300, max_candidates=1, shortlist="edge_count")
    assert new["candidate_ids"] == ["r2a"] and new["gain_accessible_pop_est"] == 100
    assert old["gain_accessible_pop_est"] == 0


# ---------------------------------------------------------------- P0-3
def test_earthquake_shortlist_prefers_expected_impact_over_frequency():
    g = nx.MultiDiGraph(kind="SYNTHETIC")
    edge(g, "N", "H", "busy_bridge", bridge="yes")      # carries 500 people
    edge(g, "E", "X", "empty_bridge", bridge="yes")     # no one depends on it
    edge(g, "X", "H", "x_h")
    city = mini_city(g, {"N": 500, "E": 0})
    sims = []
    for r in range(10):
        costs = {"empty_bridge": 1}               # closes in 90% of realizations
        if r < 4:
            costs["busy_bridge"] = 1              # closes in 40%
        if r == 9:
            costs = {}
        sims.append(scenario(city, closures(g, costs), scenario_id=f"r{r}", hazard_type="earthquake"))
    sim = {"scenario": {"id": "eq"}, "realizations": 10, "seed": 0, "scenarios": sims}
    result = plan_robust(city, sim, 1, 600, max_candidates=1)
    assert result["candidate_ids"] == ["busy_bridge"]
    assert result["candidate_expected_impact_pop_est"]["busy_bridge"] == pytest.approx(200)
    assert result["shortlist_policy"].startswith("descending_expected_impact")


# ---------------------------------------------------------------- P0-4, P1-5
@pytest.fixture(scope="module")
def grid():
    city = load_city(GRID)
    priority = heat_priority(city, load_heat_grid(INPUTS / "urban_heat_grid.geojson", city))
    return city, priority


def test_uhi_score_components_and_bounds(grid):
    city, priority = grid
    cells = priority["cells"]
    assert len(cells) == len([c for c in city.core_demand() if c.drive_node_id])
    for v in cells.values():
        assert 0 <= v["H"] <= 1 and 0 <= v["G"] <= 1 and 0 <= v["V"] <= 1 and 0 <= v["S"] <= 1
    assert any("°C değildir" in a for a in priority["assumptions"])
    hottest = max(cells, key=lambda k: cells[k]["lst_c"])
    assert cells[hottest]["H"] == 1.0


def test_heat_weights_vary_per_cell_only_with_vulnerability(grid):
    city, priority = grid
    forecast = json.loads((ROOT / "data" / "fixtures" / "member2" / "heat_forecast.json").read_text(encoding="utf-8"))
    ids = [c.cell_id for c in city.core_demand()]
    cands = [f.facility_id for f in city.facilities_of("cooling_candidate")]
    uniform = build_heat_scenario({"city_id": city.city_id}, forecast, 20, demand_ids=ids, candidate_ids=cands)
    varied = build_heat_scenario({"city_id": city.city_id}, forecast, 20, demand_ids=ids, candidate_ids=cands,
                                 vulnerability={k: v["S"] for k, v in priority["cells"].items()})
    assert uniform["weighting"] == "uniform" and len({w["weight"] for w in uniform["demand_weights"]}) == 1
    assert varied["weighting"] == "cell_vulnerability" and len({w["weight"] for w in varied["demand_weights"]}) > 50
    u = plan(city, uniform, 3, 600)
    assert any("uniform priority weights" in w for w in u["warnings"])
    assert u["weighting"] == "uniform"
    assert plan(city, varied, 3, 600)["weighting"] == "cell_vulnerability"


# ---------------------------------------------------------------- P1-6
def test_greening_plan_end_to_end_with_drought_conflict(grid):
    city, priority = grid
    rain = load_rainfall_csv(INPUTS / "rainfall_monthly.csv")
    levels = load_reservoir_levels(INPUTS / "reservoir_levels.csv", load_reservoirs(INPUTS / "reservoirs.csv"))
    status = drought_status(rain, levels, use_timesfm=False)
    conflict = drought_conflict(status)
    assert conflict is True  # SYNTHETIC drought reaches alarm within the horizon
    facs, extra = load_greening_candidates(INPUTS / "greening_candidates.geojson", city)
    gcity = replace(city, facilities=list(city.facilities) + facs)
    sc = build_greening_scenario(city.city_id, priority, [f.facility_id for f in facs])
    result = finalize(plan(gcity, sc, 4, 600), extra, facs, conflict)
    validate_plan_result(result)
    assert result["hazard_type"] == "greening" and result["spent_units"] <= 4
    assert NO_CELSIUS in result["warnings"] and DROUGHT_CONFLICT in result["warnings"]
    assert result["steps"] and all(s["type"] in {"tree_corridor", "shade_structure"} for s in result["steps"])
    assert all(s["drought_conflict"] for s in result["steps"])
    gains = {r["method"]: r["weighted_gain_accessible_pop_est"] for r in result["comparisons"] if r["status"] == "complete"}
    assert gains["greedy"] >= gains["random"]
    text = dumps_strict(result)
    assert "°C düşüş" not in text.replace("kesin °C düşüşü tahmin etmez", "")
    assert not drought_conflict(None)


def test_greening_hotspot_fallback(grid):
    city, priority = grid
    facs, extra = candidates_from_hotspots(city, priority, count=5)
    assert len(facs) == 5 and all(e["intervention_type"] == "shade_structure" for e in extra.values())
    top = max(priority["cells"], key=lambda k: priority["cells"][k]["S"])
    assert top in facs[0].name
