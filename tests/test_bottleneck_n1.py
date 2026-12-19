"""Tests for Istanbul and Manisa N-1 Critical Bottleneck (Single-Point-of-Failure) Analysis."""

from __future__ import annotations

import math
from pathlib import Path

import networkx as nx

from resilience.hazards.bottleneck_n1 import N1_DISCLAIMER, evaluate_n1_bottlenecks
from resilience.schema import CityBundle, DemandCell, Facility, Manifest, read_json

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
DATA_DIR = WEB / "public/data"


def _mini_n1_city() -> tuple[CityBundle, dict]:
    """Mini graph with:
    - n0 (hospital) <-> n1 via 'bridge_cut' (60s, single-point-of-failure to n1 & n2)
    - n0 (hospital) <-> n3 via 'bridge_fast' (60s) AND parallel detour n0 <-> n4 <-> n3 (180s + 180s = 360s)
    """
    G = nx.MultiDiGraph(city_id="mini_n1", network_type="drive", crs="EPSG:4326", kind="SYNTHETIC")
    coords = {"n0": (0.0, 0.0), "n1": (0.01, 0.0), "n2": (0.02, 0.0), "n3": (-0.01, 0.0), "n4": (-0.005, 0.01)}
    for nid, (x, y) in coords.items():
        G.add_node(nid, x=x, y=y)

    edges = [
        ("n0", "n1", "seg_cut", "Kritik Kopru A", "trunk", True, 60.0),
        ("n1", "n2", "seg_leaf", "Yan Yol B", "secondary", False, 60.0),
        ("n0", "n3", "seg_fast", "Hizli Gecit C", "primary", True, 60.0),
        ("n0", "n4", "seg_det1", "Alternatif Yol D1", "secondary", False, 180.0),
        ("n4", "n3", "seg_det2", "Alternatif Yol D2", "secondary", False, 180.0),
    ]
    meta = {}
    for u, v, seg, name, hw, is_br, tt in edges:
        for a, b in ((u, v), (v, u)):
            G.add_edge(a, b, key="0", physical_segment_id=seg, length_m=500.0, travel_time_s=tt, name=name, highway=hw, is_bridge=is_br)
        meta[seg] = {
            "segment_id": seg,
            "name": name,
            "highway": hw,
            "is_bridge": is_br,
            "length_m": 500.0,
            "lon": (coords[u][0] + coords[v][0]) / 2,
            "lat": (coords[u][1] + coords[v][1]) / 2,
            "geometry": {"type": "LineString", "coordinates": [list(coords[u]), list(coords[v])]},
        }

    demand = [
        DemandCell("c1", 300.0, 0.01, 0.0, True, "n1", None, {"drive": "snapped", "walk": "unmapped"}),
        DemandCell("c2", 200.0, 0.02, 0.0, True, "n2", None, {"drive": "snapped", "walk": "unmapped"}),
        DemandCell("c3", 400.0, -0.01, 0.0, True, "n3", None, {"drive": "snapped", "walk": "unmapped"}),
    ]
    facilities = [
        Facility("h0", "hospital", 0.0, 0.0, "n0", None, "assumed", None, None, "SYNTHETIC", "Mini Hastane"),
    ]
    manifest = Manifest("2", "mini_n1", [-0.02, -0.01, 0.03, 0.02], "EPSG:4326", None, [], kind="SYNTHETIC")
    return CityBundle(manifest=manifest, drive=G, walk=nx.MultiDiGraph(), demand=demand, facilities=facilities, core={}), meta


def test_n1_bottleneck_unit_cut_and_detour_delay():
    city, meta = _mini_n1_city()
    orig_edges = city.drive.number_of_edges()

    res = evaluate_n1_bottlenecks(city, meta, threshold_s=600.0, top_n=5)
    # Original graph must remain intact
    assert city.drive.number_of_edges() == orig_edges
    assert res["kind"] == "SCENARIO"
    assert math.isclose(res["baseline"]["accessible_pop_est"], 900.0)

    top = res["top_bottlenecks"]
    # Rank #1 must be seg_cut (cuts off n1+n2 = 500 people, 2 nodes)
    assert top[0]["segment_id"] == "seg_cut"
    assert top[0]["rank"] == 1
    assert math.isclose(top[0]["lost_access_pop_est"], 500.0)
    assert math.isclose(top[0]["lost_access_pct"], 500.0 / 900.0 * 100.0, rel_tol=1e-4)
    assert top[0]["affected_node_count"] == 2
    assert math.isclose(top[0]["unreachable_pop_est"], 500.0)
    # Matched-cohort citywide delay must never be negative due to survivor bias
    assert top[0]["citywide_mean_delay_s"] is None or top[0]["citywide_mean_delay_s"] >= 0.0

    # seg_fast causes 0 lost_access (detour 360s <= 600s), but +300s detour delay for 400 people = 2000 person-min
    fast = next(item for item in top if item["segment_id"] == "seg_fast")
    assert math.isclose(fast["lost_access_pop_est"], 0.0)
    assert fast["affected_node_count"] == 1
    assert math.isclose(fast["mean_detour_delay_s"], 300.0)
    assert math.isclose(fast["total_delay_person_min"], 400.0 * 300.0 / 60.0)
    assert fast["citywide_mean_delay_s"] > 0.0


def test_istanbul_and_manisa_n1_exports_and_isolation():
    for cid in ("istanbul_kadikoy_uskudar", "manisa_center"):
        cdir = DATA_DIR / cid
        n1_path = cdir / "bottleneck_n1.json"
        assert n1_path.is_file(), f"Missing {n1_path}"
        assert n1_path.stat().st_size < 5_000_000

        doc = read_json(n1_path)
        assert doc["city_id"] == cid
        assert doc["kind"] == "SCENARIO"
        assert "SCENARIO" in doc["source_kinds"]
        assert "N-1" in doc["disclaimer"]
        assert len(doc["top_bottlenecks"]) == 5

        ranks = [b["rank"] for b in doc["top_bottlenecks"]]
        assert ranks == [1, 2, 3, 4, 5]
        for b in doc["top_bottlenecks"]:
            assert b["segment_id"]
            assert b["name"]
            assert b["lon"] is not None and b["lat"] is not None
            assert b["geometry"] is not None
            assert b["lost_access_pop_est"] >= 0
            assert b["affected_node_count"] >= 1
            assert b["citywide_mean_delay_s"] is None or b["citywide_mean_delay_s"] >= 0.0

        city_doc = read_json(cdir / "city.json")
        assert city_doc["bottleneck_n1"] == "bottleneck_n1.json"
        assert "bottleneck_n1.json" in city_doc["files"]

    # Isolation: Barcelona, Atlasova, Valencia, Cape Town, and index.json must NOT carry bottleneck_n1
    assert "bottleneck_n1" not in (DATA_DIR / "index.json").read_text(encoding="utf-8")
    for cid in ("barcelona_ciutat_vella", "atlasova", "valencia_south", "cape_town"):
        cdir = DATA_DIR / cid
        if not cdir.is_dir():
            continue
        assert not (cdir / "bottleneck_n1.json").exists()
        cjson = cdir / "city.json"
        if cjson.is_file():
            assert "bottleneck_n1" not in read_json(cjson)


def test_bottleneck_n1_web_helper_has_no_hardcoded_values():
    js = (WEB / "bottleneck_n1.js").read_text(encoding="utf-8")
    for lit in (
        "Nur Baba",
        "Mithat Süer",
        "Atatürk Caddesi",
        "Mehmet Akif Ersoy",
        "Sansar Sokağı",
        "Manisa - Muradiye",
        "Mimar Sinan Bulvarı",
        "Özsaruhan Bulvarı",
        "Bahtiyar Tosunbaş",
        "Manisa-Bursa",
        "18.822",
        "13.132",
        "6.747",
        "5.070",
    ):
        assert lit not in js, f"Hardcoded N-1 bottleneck value {lit!r} found in web/bottleneck_n1.js"

    assert "renderBottleneckCard" in js
    assert "bottleneck_n1.js" in (WEB / "panel.html").read_text(encoding="utf-8")
    assert "BottleneckN1" in (WEB / "app.js").read_text(encoding="utf-8")
