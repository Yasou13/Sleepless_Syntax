"""Tests for Atlasova SYNTHETIC defined-capacity & bottleneck analysis."""

from __future__ import annotations

import math
from pathlib import Path

import networkx as nx

from resilience.hazards.capacity_sensitivity import (
    compare_defined_baseline_vs_plan,
    evaluate_defined_capacities,
)
from resilience.schema import CityBundle, DemandCell, Facility, Manifest, read_json

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
ATL_DIR = WEB / "public/data/atlasova"
BCN_DIR = WEB / "public/data/barcelona_ciutat_vella"


def _mini_synthetic_city() -> CityBundle:
    g = nx.MultiDiGraph()
    for u, v in (("n0", "n1"), ("n1", "n0"), ("n1", "n2"), ("n2", "n1")):
        g.add_edge(u, v, key="0", length_m=75.0, travel_time_s=60.0, physical_segment_id=f"{u}_{v}")
    demand = [
        DemandCell("c0", 120.0, 0.0, 0.0, True, None, "n0", {"drive": "unmapped", "walk": "snapped"}),
        DemandCell("c1", 180.0, 0.01, 0.0, True, None, "n2", {"drive": "unmapped", "walk": "snapped"}),
    ]
    facilities = [
        Facility("f_ex", "cooling_existing", 0.0, 0.0, None, "n0", "observed", 200.0, None, "SYNTHETIC", "Mevcut A"),
        Facility("f_ca", "cooling_candidate", 0.01, 0.0, None, "n2", "unknown", None, 1.0, "SYNTHETIC", "Aday B"),
    ]
    manifest = Manifest("2", "mini_syn", [0.0, 0.0, 0.02, 0.02], "EPSG:4326", None, [], kind="SYNTHETIC")
    return CityBundle(manifest=manifest, drive=nx.MultiDiGraph(), walk=g, demand=demand, facilities=facilities, core={})


def test_defined_capacity_unit_and_plan_comparison():
    city = _mini_synthetic_city()
    base = evaluate_defined_capacities(city, service_type="cooling", threshold_s=300.0)
    plan = evaluate_defined_capacities(
        city,
        service_type="cooling",
        threshold_s=300.0,
        added_candidate_ids=("f_ca",),
        candidate_capacities={"f_ca": 200.0},
    )
    cmp = compare_defined_baseline_vs_plan(base, plan)

    b100 = next(s for s in base["scales"] if s["scale_multiplier"] == 1.0)
    assert math.isclose(b100["served_pop_est"], 200.0)
    assert math.isclose(b100["overflow_pop_est"], 100.0)
    assert b100["overloaded_facility_count"] == 1

    c100 = next(r for r in cmp if r["scale_multiplier"] == 1.0)
    assert math.isclose(c100["plan_served_pop_est"], 300.0)
    assert math.isclose(c100["served_gain_pop_est"], 100.0)
    assert math.isclose(c100["overflow_reduction_pop_est"], 100.0)
    assert c100["plan_overloaded_facilities"] == 0


def test_atlasova_capacity_export_conservation_and_real_city_isolation():
    cap_path = ATL_DIR / "capacity_analysis.json"
    assert cap_path.is_file()
    assert cap_path.stat().st_size < 5_000_000

    doc = read_json(cap_path)
    assert doc["kind"] == "SYNTHETIC"
    assert doc["source_kinds"] == ["SYNTHETIC"]
    for key in ("heat", "drought", "hospital"):
        svc = doc["services"][key]
        base = svc["baseline"]
        for sc in base["scales"]:
            assert math.isclose(
                sc["served_pop_est"] + sc["overflow_pop_est"],
                base["accessible_uncapacitated_pop_est"],
                abs_tol=1e-4,
            )

    atl_city = read_json(ATL_DIR / "city.json")
    assert atl_city["capacity_analysis"] == "capacity_analysis.json"
    assert "capacity_analysis.json" in atl_city["files"]

    # Real city (Barcelona) must NOT carry fabricated capacity analysis
    bcn_city = read_json(BCN_DIR / "city.json")
    assert "capacity_analysis" not in bcn_city
    assert "capacity_sensitivity_analysis" not in bcn_city


def test_atlasova_capacity_web_helper_has_no_hardcoded_values():
    js = (WEB / "atlasova_capacity.js").read_text(encoding="utf-8")
    for lit in (
        "1.400",
        "3.800",
        "1.200",
        "4.400",
        "11.500",
        "21.922",
        "Yeni Yaka Parkı",
        "Kuzey Sırtı Kültür Evi",
        "Eski Merkez Çeşme",
    ):
        assert lit not in js, f"Hardcoded Atlasova capacity value {lit!r} found in web/atlasova_capacity.js"

    assert "renderAtlasovaCapacityCard" in js
    assert "atlasova_capacity.js" in (WEB / "panel.html").read_text(encoding="utf-8")
    assert "appendAtlasovaCapacity" in (WEB / "app.js").read_text(encoding="utf-8")
