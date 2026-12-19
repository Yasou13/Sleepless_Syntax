"""P2: flood depth adapter, bridge policy, earthquake ShakeMap / correlation / debris,
graph pickle cache (all SYNTHETIC)."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from resilience.hazards import earthquake as eqmod
from resilience.hazards.flood import build_flood_scenario, build_flood_scenario_from_depth
from resilience.sources import city as city_mod
from resilience.sources.city import load_city
from tests.conftest import write_raster

ROOT = Path(__file__).resolve().parents[1]
GRID = ROOT / "data" / "fixtures" / "grid_city"


@pytest.fixture(scope="module")
def grid():
    return load_city(GRID)


def _depth_tif(tmp_path, depth):
    # 0.0..0.06 deg box; west strip (lon < 0.019) at `depth` metres, rest dry
    data = np.zeros((60, 60))
    data[:, :20] = depth
    return write_raster(tmp_path / "depth.tif", data, west=-0.001, north=0.0595, res=0.001)


def test_depth_adapter_vehicle_thresholds(grid, tmp_path):
    tif = _depth_tif(tmp_path, 0.4)
    car = build_flood_scenario_from_depth(grid, tif, vehicle="car")
    amb = build_flood_scenario_from_depth(grid, tif, vehicle="ambulance")
    car_closed = {e["physical_segment_id"] for e in car["edge_impacts"] if e["status"] == "closed"}
    amb_status = {e["status"] for e in amb["edge_impacts"]}
    assert car_closed, "0.4 m > 0.3 m must close roads for cars"
    assert amb_status == {"slow"}, "0.4 m < 0.6 m only slows ambulances"
    # hospitals in the flooded half are disabled for cars, not for ambulances
    assert car["disabled_facility_ids"] == ["H1", "H2"]
    assert amb["disabled_facility_ids"] == []
    # nothing east of the water line is touched
    for e in car["edge_impacts"]:
        assert min(grid.drive.nodes[e["u"]]["x"], grid.drive.nodes[e["v"]]["x"]) < 0.0195


def test_depth_adapter_rejects_unknown_vehicle(grid, tmp_path):
    with pytest.raises(Exception):
        build_flood_scenario_from_depth(grid, _depth_tif(tmp_path, 0.4), vehicle="boat")


def test_bridge_policy_close_on_high(grid):
    hazard = GRID / "inputs" / "hazard_flood.geojson"
    slow = build_flood_scenario(grid, hazard, "high")
    close = build_flood_scenario(grid, hazard, "high", bridge_policy="close_on_high")
    bridges = {d["physical_segment_id"] for *_, d in grid.drive.edges(data=True) if str(d.get("bridge", "")) not in ("", "False", "no", "None")}
    status = lambda sc: {e["physical_segment_id"]: e["status"] for e in sc["edge_impacts"]}
    hit = [s for s in status(slow) if s in bridges]
    assert hit, "fixture flood must touch at least one bridge"
    assert all(status(slow)[s] == "slow" for s in hit)
    assert any(status(close)[s] == "closed" for s in hit)
    # medium severity keeps bridges slow even with the option
    med = build_flood_scenario(grid, hazard, "medium", bridge_policy="close_on_high")
    assert all(e["status"] == "slow" for e in med["edge_impacts"] if e["physical_segment_id"] in bridges)
    with pytest.raises(Exception):
        build_flood_scenario(grid, hazard, "high", bridge_policy="always")


def _eq():
    return eqmod.load_scenarios(GRID / "inputs" / "earthquake_scenarios.yaml")[0]


def _shakemap(tmp_path, pga_pctg):
    box = [[[-1, -1], [1, -1], [1, 1], [-1, 1], [-1, -1]]]
    path = tmp_path / "shakemap.geojson"
    path.write_text(json.dumps({"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"pga_pctg": pga_pctg}, "geometry": {"type": "Polygon", "coordinates": box}}]}))
    return eqmod.load_shakemap(path)


def test_shakemap_replaces_gmpe(grid, tmp_path):
    strong = eqmod.simulate(grid, _eq(), realizations=5, shakemap=_shakemap(tmp_path, 90))
    calm = eqmod.simulate(grid, _eq(), realizations=5, shakemap=_shakemap(tmp_path, 1))
    assert strong["ground_motion"] == "shakemap"
    assert {p["median_pga_g"] for p in strong["segment_probabilities"]} == {0.9}
    closed = lambda sim: sum(e["status"] == "closed" for sc in sim["scenarios"] for e in sc["edge_impacts"])
    assert closed(strong) > closed(calm)
    # point grid: nearest point wins; outside every contour and no points -> 0
    assert eqmod.shakemap_pga({"polygons": [], "points": []}, 0, 0) == 0.0


def test_shakemap_requires_pga(tmp_path):
    path = tmp_path / "bad.geojson"
    path.write_text(json.dumps({"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {}, "geometry": {"type": "Point", "coordinates": [0, 0]}}]}))
    with pytest.raises(ValueError):
        eqmod.load_shakemap(path)


def test_correlation_off_keeps_default_sequence(grid):
    base = eqmod.simulate(grid, _eq(), realizations=4)
    same = eqmod.simulate(grid, _eq(), realizations=4, corr_km=0.0)
    corr = eqmod.simulate(grid, _eq(), realizations=4, corr_km=1.0)
    assert base["scenarios"] == same["scenarios"]
    assert corr["spatial_correlation_km"] == 1.0
    assert corr["scenarios"] != base["scenarios"]
    assert corr["scenarios"] == eqmod.simulate(grid, _eq(), realizations=4, corr_km=1.0)["scenarios"]


def test_debris_only_adds_closures(grid, monkeypatch):
    monkeypatch.setitem(eqmod.DEBRIS, "highways", ("local",))  # synthetic grid names narrow streets "local"
    base = eqmod.simulate(grid, _eq(), realizations=6)
    debris = eqmod.simulate(grid, _eq(), realizations=6, debris=True)
    closed = lambda sim: {(sc["scenario_id"], e["physical_segment_id"]) for sc in sim["scenarios"]
                          for e in sc["edge_impacts"] if e["status"] == "closed"}
    assert closed(base) <= closed(debris)
    assert len(closed(debris)) > len(closed(base))


def test_graph_cache_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(city_mod, "GRAPH_CACHE_MIN_BYTES", 0)
    monkeypatch.setattr(city_mod, "GRAPH_CACHE_DIR", tmp_path / "cache")
    monkeypatch.delenv(city_mod.GRAPH_CACHE_ENV, raising=False)
    first = city_mod.read_graphml(GRID / "drive.graphml")
    files = list((tmp_path / "cache").glob("*.pkl"))
    assert len(files) == 1
    second = city_mod.read_graphml(GRID / "drive.graphml")
    assert sorted(first.edges(keys=True, data=True)) == sorted(second.edges(keys=True, data=True))
    assert dict(first.nodes(data=True)) == dict(second.nodes(data=True))
    monkeypatch.setenv(city_mod.GRAPH_CACHE_ENV, "0")
    assert city_mod._graph_cache_path(GRID / "drive.graphml") is None


def test_capacity_utilization_flags_overload():
    import networkx as nx

    from resilience.access import facility_utilization
    from tests.test_p0_p1_fixes import edge, mini_city
    g = nx.MultiDiGraph()
    for n in "ABHK":
        g.add_node(n, x=0.0, y=0.0)
    edge(g, "A", "H", "s1"); edge(g, "B", "K", "s2")
    city = mini_city(g, {"A": 300, "B": 50}, hospitals=("H", "K"))
    city["facilities"][0]["capacity"] = 100  # H serves 300 -> overloaded
    city["facilities"][1]["capacity"] = None
    cells = {f"c{n}": {"node_id": n, "pop_est": p, "accessible": True} for n, p in {"A": 300, "B": 50}.items()}
    util = facility_utilization(city, g, "hospital", 600, cells)
    rows = {r["facility_id"]: r for r in util["facilities"]}
    assert rows["H_H"]["assigned_pop_est"] == 300 and rows["H_H"]["utilization_ratio"] == 3.0
    assert rows["H_K"]["assigned_pop_est"] == 50 and rows["H_K"]["utilization_ratio"] is None
    assert util["overloaded_ids"] == ["H_H"] and util["capacity_known_count"] == 1
    assert any("capacity" in w for w in util["warnings"])


def test_plans_report_capacity_utilization(grid):
    from resilience.hazards.heat import build_heat_scenario
    from resilience.optimize import plan
    flood = build_flood_scenario(grid, GRID / "inputs" / "hazard_flood.geojson", "high")
    res = plan(grid, flood, 6, 600)
    util = res["capacity_utilization"]
    assert {r["facility_id"] for r in util["facilities"]} <= {"H1", "H2", "H3"}
    assert sum(r["assigned_pop_est"] for r in util["facilities"]) == pytest.approx(res["after"]["accessible_pop_est"])
    forecast = json.loads((ROOT / "data" / "fixtures" / "member2" / "heat_forecast.json").read_text(encoding="utf-8"))
    scenario = build_heat_scenario({"city_id": grid.city_id}, forecast, 20,
                                   demand_ids=[c.cell_id for c in grid.core_demand()],
                                   candidate_ids=[f.facility_id for f in grid.facilities_of("cooling_candidate")])
    heat = plan(grid, scenario, 3, 600)
    assert heat["chosen_ids"]
    assert sum(r["assigned_pop_est"] for r in heat["capacity_utilization"]["facilities"]) == pytest.approx(
        heat["after"]["accessible_pop_est"])


def test_official_facilities_merged_for_any_city(tmp_path):
    import shutil

    import yaml
    inputs = tmp_path / "inputs"
    shutil.copytree(GRID / "inputs", inputs)
    (inputs / "official_facilities.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"facility_id": "OFF_C1", "type": "cooling_existing", "availability": "observed",
                                           "source": "SYNTHETIC official list"},
         "geometry": {"type": "Point", "coordinates": [0.03, 0.03]}},
        {"type": "Feature", "properties": {"facility_id": "H3", "type": "hospital", "name": "replaced"},
         "geometry": {"type": "Point", "coordinates": [0.025, 0.03]}}]}))
    cfg = yaml.safe_load((ROOT / "configs" / "grid_city.yaml").read_text(encoding="utf-8"))
    cfg["paths"] = {"processed_dir": str(GRID), "inputs_dir": str(inputs)}
    (tmp_path / "city.yaml").write_text(yaml.safe_dump(cfg))
    city = load_city(tmp_path / "city.yaml")
    by_id = {f.facility_id: f for f in city.facilities}
    assert by_id["OFF_C1"].type == "cooling_existing" and by_id["OFF_C1"].walk_node_id is not None
    assert by_id["H3"].name == "replaced" and sum(f.facility_id == "H3" for f in city.facilities) == 1
    assert len(load_city(GRID).facilities) == len(city.facilities) - 1
    bad = inputs / "official_facilities.geojson"
    bad.write_text(json.dumps({"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"type": "school"}, "geometry": {"type": "Point", "coordinates": [0, 0]}}]}))
    with pytest.raises(ValueError):
        load_city(tmp_path / "city.yaml")


def test_optimize_split_keeps_public_imports():
    import resilience.coverage_opt as cov
    import resilience.flood_opt as fo
    import resilience.optimize as opt
    import resilience.plan as pl
    import resilience.search as se
    assert opt.plan is pl.plan and opt.prepare_flood is fo.prepare_flood
    assert opt._BudgetSearch is se._BudgetSearch and opt._plan_heat is cov._plan_heat


def test_dense_grid_plan_completes():
    import importlib.util
    spec = importlib.util.spec_from_file_location("bench_dense_grid", ROOT / "scripts" / "bench_dense_grid.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    from resilience.optimize import plan
    city, scenario = mod.dense_city(40)
    res = plan(city, scenario, 6, 900, time_budget_s=10, grouping="road")
    greedy = next(r for r in res["comparisons"] if r["method"] == "greedy")
    assert greedy["status"] == "complete" and greedy["gain_accessible_pop_est"] > 0
