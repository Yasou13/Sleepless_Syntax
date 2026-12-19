"""Tests for Atlasova SYNTHETIC Compound Hazard (Multi-Crisis) Stress Test."""

from __future__ import annotations

import math
from pathlib import Path

import networkx as nx

from resilience.hazards.compound_hazard import (
    apply_segment_impacts,
    evaluate_compound_cooling,
    evaluate_compound_earthquake_heat,
    evaluate_compound_flood_hospital,
)
from resilience.schema import CityBundle, DemandCell, Facility, Manifest, read_json

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
DATA_DIR = WEB / "public/data"
ATL_DIR = DATA_DIR / "atlasova"


def _mini_compound_city() -> CityBundle:
    """Minimal synthetic 3-node city with drive & walk graphs for unit tests."""
    g_walk = nx.MultiDiGraph()
    g_drive = nx.MultiDiGraph()
    edges = [
        ("n0", "n1", "seg_ab", 100.0, 60.0),
        ("n1", "n0", "seg_ab", 100.0, 60.0),
        ("n1", "n2", "seg_bc", 100.0, 60.0),
        ("n2", "n1", "seg_bc", 100.0, 60.0),
    ]
    for g in (g_walk, g_drive):
        g.add_node("n0", x=0.0, y=0.0)
        g.add_node("n1", x=0.002, y=0.0)
        g.add_node("n2", x=0.004, y=0.0)
        for u, v, seg, length, tt in edges:
            g.add_edge(u, v, key="0", physical_segment_id=seg, length_m=length, travel_time_s=tt, highway="residential")

    demand = [
        DemandCell("c0", 200.0, 0.0, 0.0, True, "n0", "n0", {"drive": "snapped", "walk": "snapped"}),
        DemandCell("c1", 150.0, 0.002, 0.0, True, "n1", "n1", {"drive": "snapped", "walk": "snapped"}),
        DemandCell("c2", 250.0, 0.004, 0.0, True, "n2", "n2", {"drive": "snapped", "walk": "snapped"}),
        DemandCell("c_off", 20.0, -0.01, -0.01, True, None, None, {"drive": "too_far", "walk": "too_far"}),
    ]
    facilities = [
        Facility("h0", "hospital", 0.0, 0.0, "n0", "n0", "observed", 300.0, None, "SYNTHETIC", "Mini Hastane A"),
        Facility("h1", "hospital", 0.004, 0.0, "n2", "n2", "observed", 200.0, None, "SYNTHETIC", "Mini Hastane B"),
        Facility("ce0", "cooling_existing", 0.0, 0.0, "n0", "n0", "observed", 250.0, None, "SYNTHETIC", "Mini Serinleme A"),
        Facility("cc1", "cooling_candidate", 0.004, 0.0, "n2", "n2", "unknown", None, 1.0, "SYNTHETIC", "Mini Aday B"),
    ]
    manifest = Manifest("2", "mini_compound_syn", [0.0, 0.0, 0.01, 0.01], "EPSG:4326", None, [], kind="SYNTHETIC")
    return CityBundle(manifest=manifest, drive=g_drive, walk=g_walk, demand=demand, facilities=facilities, core={})


def test_apply_segment_impacts_does_not_mutate_original():
    city = _mini_compound_city()
    orig_edges = city.drive.number_of_edges()
    orig_tt = city.drive.edges["n0", "n1", "0"]["travel_time_s"]

    impacts = [
        {"physical_segment_id": "seg_ab", "status": "slow", "multiplier": 2.5},
        {"physical_segment_id": "seg_bc", "status": "closed", "multiplier": None},
    ]
    disrupted = apply_segment_impacts(city.drive, impacts)

    assert city.drive.number_of_edges() == orig_edges
    assert city.drive.edges["n0", "n1", "0"]["travel_time_s"] == orig_tt
    assert disrupted.number_of_edges() == 2
    assert math.isclose(disrupted.edges["n0", "n1", "0"]["travel_time_s"], orig_tt * 2.5)

    reopened = apply_segment_impacts(city.drive, impacts, reopened_segment_ids=("seg_bc",))
    assert reopened.number_of_edges() == orig_edges


def test_compound_cooling_and_penalty_conservation():
    city = _mini_compound_city()
    impacts = [{"physical_segment_id": "seg_bc", "status": "closed", "multiplier": None}]
    res = evaluate_compound_cooling(
        city,
        threshold_s=300.0,
        added_candidate_ids=("cc1",),
        candidate_capacities={"cc1": 200.0},
        edge_impacts=impacts,
        disabled_facility_ids=("cc1",),
    )
    assert res["kind"] == "SCENARIO"
    assert res["source_kinds"] == ["SCENARIO", "SYNTHETIC"]

    # Single heat: all 600 mapped accessible; ce0 serves 250 (of 200+150=350 -> 100 ov), cc1 serves 200 (of 250 -> 50 ov)
    # Wait: n1 is equidistant to n0 and n2; tie breaks by lowest facility_id ('cc1' < 'ce0')!
    s = res["single_hazard"]
    c = res["compound_hazard"]
    p = res["compound_penalty"]
    assert math.isclose(s["accessible_pop_est"], 600.0)
    assert math.isclose(c["accessible_pop_est"], 350.0)  # n2 (250) cut off
    assert math.isclose(p["additional_access_loss_pop_est"], 250.0)
    assert math.isclose(c["served_pop_est"], 250.0)
    assert math.isclose(c["overflow_pop_est"], 100.0)
    assert math.isclose(c["served_pop_est"] + c["overflow_pop_est"], c["accessible_pop_est"])


def test_compound_flood_hospital_and_post_repair_overflow_surge():
    city = _mini_compound_city()
    flood_sc = {
        "scenario_id": "mini_fl",
        "edge_impacts": [{"physical_segment_id": "seg_bc", "status": "closed", "multiplier": None}],
        "disabled_facility_ids": ["h1"],
    }
    res = evaluate_compound_flood_hospital(
        city,
        flood_scenario=flood_sc,
        threshold_s=300.0,
        repair_segment_ids=("seg_bc",),
    )
    assert res["kind"] == "SCENARIO"
    assert res["source_kinds"] == ["SCENARIO", "SYNTHETIC"]

    # Pre-repair: n0+n1=350 reach h0 (cap 300) -> 300 served, 50 overflow
    comp = res["compound_hazard"]
    assert math.isclose(comp["accessible_pop_est"], 350.0)
    assert math.isclose(comp["served_pop_est"], 300.0)
    assert math.isclose(comp["overflow_pop_est"], 50.0)
    assert math.isclose(res["compound_penalty_vs_single_uncapacitated"]["additional_total_unserved_pop_est"], 50.0)

    # Post-repair (seg_bc reopened while h1 still disabled): all 600 reach h0 (cap 300) -> overflow surges +250!
    pr = res["post_repair_capacity_stress"]
    assert math.isclose(pr["accessible_gain_pop_est"], 250.0)
    assert math.isclose(pr["served_gain_pop_est"], 0.0)
    assert math.isclose(pr["overflow_surge_pop_est"], 250.0)


def test_compound_earthquake_heat_runs_deterministically():
    city = _mini_compound_city()
    eq = {"id": "mini_eq", "magnitude": 6.8, "lon": 0.002, "lat": 0.0, "depth_km": 7.0, "debris": True, "source": "SYNTHETIC"}
    res1 = evaluate_compound_earthquake_heat(
        city, eq_scenario=eq, threshold_s=300.0, added_candidate_ids=("cc1",),
        candidate_capacities={"cc1": 200.0}, realizations=4, seed=7,
    )
    res2 = evaluate_compound_earthquake_heat(
        city, eq_scenario=eq, threshold_s=300.0, added_candidate_ids=("cc1",),
        candidate_capacities={"cc1": 200.0}, realizations=4, seed=7,
    )
    assert res1["compound_hazard"]["accessible_pop_est"] == res2["compound_hazard"]["accessible_pop_est"]
    assert res1["range"]["accessible_pop_min"] <= res1["compound_hazard"]["accessible_pop_est"] <= res1["range"]["accessible_pop_max"]


def test_atlasova_compound_export_and_real_city_isolation():
    cmp_path = ATL_DIR / "compound_hazard.json"
    assert cmp_path.is_file()
    assert cmp_path.stat().st_size < 5_000_000

    doc = read_json(cmp_path)
    assert doc["city_id"] == "atlasova"
    assert doc["kind"] == "SYNTHETIC"
    assert doc["scenario_kind"] == "SCENARIO"
    assert set(doc["source_kinds"]) == {"SCENARIO", "SYNTHETIC"}
    assert len(doc["scenarios"]) == 3

    for sc in doc["scenarios"]:
        assert sc["kind"] == "SCENARIO"
        assert set(sc["source_kinds"]) == {"SCENARIO", "SYNTHETIC"}
        comp = sc["result"]["compound_hazard"]
        assert math.isclose(
            comp["served_pop_est"] + comp["overflow_pop_est"],
            comp["accessible_pop_est"],
            abs_tol=1e-3,
        )
        assert math.isclose(
            comp["accessible_pop_est"] + comp["inaccessible_network_pop_est"] + comp["unmapped_pop_est"],
            comp["core_total_pop_est"],
            abs_tol=1e-3,
        )

    atl_city = read_json(ATL_DIR / "city.json")
    assert atl_city["compound_hazard"] == "compound_hazard.json"
    assert "compound_hazard.json" in atl_city["files"]

    # Real city isolation: NO real city may contain compound_hazard, and index.json must stay clean
    index_text = (DATA_DIR / "index.json").read_text(encoding="utf-8")
    assert "compound_hazard" not in index_text

    for city_dir in sorted(p for p in DATA_DIR.iterdir() if p.is_dir()):
        if city_dir.name in {"atlasova", "tiny_city"}:
            continue
        assert not (city_dir / "compound_hazard.json").exists(), f"Unexpected compound_hazard.json in {city_dir.name}"
        cjson = city_dir / "city.json"
        if cjson.is_file():
            cdoc = read_json(cjson)
            assert "compound_hazard" not in cdoc, f"Real city {city_dir.name} must not carry compound_hazard"


def test_atlasova_compound_web_helper_has_no_hardcoded_values():
    js = (WEB / "atlasova_compound.js").read_text(encoding="utf-8")
    for lit in (
        "8.104",
        "4.160",
        "4.456",
        "3.944",
        "3.648",
        "15.004",
        "25.043",
        "6.004",
        "16.043",
        "10.039",
        "9.000",
        "2.600",
        "3.800",
        "Nehir Ovası Kuzey Okulu",
        "Nehir Ovası Sağlık Tesisi",
        "Atlasova Merkez Hastanesi",
        "ATL-H003",
        "ATL-C004",
        "ATL-C006",
    ):
        assert lit not in js, f"Hardcoded Atlasova compound value {lit!r} found in web/atlasova_compound.js"

    assert "renderAtlasovaCompoundCard" in js
    assert "atlasova_compound.js" in (WEB / "panel.html").read_text(encoding="utf-8")
    assert "appendAtlasovaCompound" in (WEB / "app.js").read_text(encoding="utf-8")
