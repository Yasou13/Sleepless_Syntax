"""OSMnx grafı -> sözleşme grafı (kişi 1). Girdi: sentetik OSM XML, OSMnx'in gerçek okuyucusuyla."""
from __future__ import annotations

import networkx as nx
import pytest
from shapely.geometry import LineString

from resilience.geo.graph import graph_stats, physical_segment_id, prepare_graph
from resilience.schema import ContractError, validate_graph
from resilience.sources.city import read_graphml, write_graphml

CFG = {"city_id": "t", "speeds": {"drive_kph": {"residential": 25, "secondary": 40},
                                  "drive_fallback_kph": 30, "walk_kph": 4.5}}


def _edge_by_osmid(G, osmid):
    return [(u, v, k, d) for u, v, k, d in G.edges(keys=True, data=True) if d.get("osmid") == osmid]


def test_contract_graph_types_and_validity(raw_graph):
    G = prepare_graph(raw_graph, "drive", CFG)
    validate_graph(G, "drive")
    assert isinstance(G, nx.MultiDiGraph) and G.is_directed()
    assert all(isinstance(n, str) for n in G.nodes)
    assert all(isinstance(k, str) for _, _, k in G.edges(keys=True))
    assert all(d["travel_time_s"] >= 0 and d["length_m"] >= 0 for *_, d in G.edges(data=True))
    assert G.graph["kind"] == "OBSERVED" and "speed_assumption" in G.graph


def test_one_way_and_parallel_edges_preserved(raw_graph):
    G = prepare_graph(raw_graph, "drive", CFG)
    assert G.has_edge("1", "7") and not G.has_edge("7", "1")  # tek yön primary
    assert len(G["2"]["3"]) == 3  # Carrer A + iki ayrı paralel yol
    assert raw_graph.number_of_edges() == G.number_of_edges()


def test_segment_id_groups_directions_but_not_parallel_roads(raw_graph):
    G = prepare_graph(raw_graph, "drive", CFG)
    segs_2_3 = {d["physical_segment_id"] for d in G["2"]["3"].values()}
    segs_3_2 = {d["physical_segment_id"] for d in G["3"]["2"].values()}
    assert len(segs_2_3) == 3  # paralel ama farklı yollar ayrı
    assert segs_2_3 == segs_3_2  # iki yön aynı ID
    for osmid in ("1002", "1003", "1004"):
        assert len({d["physical_segment_id"] for *_, d in _edge_by_osmid(G, osmid)}) == 1


def test_segment_id_same_osmid_different_geometry_differs():
    G = nx.MultiDiGraph()
    G.add_node("a", x=0.0, y=0.0)
    G.add_node("b", x=1.0, y=0.0)
    d1 = {"osmid": 5, "geometry": LineString([(0, 0), (0.5, 0.1), (1, 0)])}
    d2 = {"osmid": 5, "geometry": LineString([(0, 0), (0.5, -0.1), (1, 0)])}
    d1r = {"osmid": 5, "geometry": LineString([(1, 0), (0.5, 0.1), (0, 0)])}
    assert physical_segment_id(G, "a", "b", d1) != physical_segment_id(G, "a", "b", d2)
    assert physical_segment_id(G, "a", "b", d1) == physical_segment_id(G, "b", "a", d1r)


def test_text_attrs_bridge_and_speeds(raw_graph):
    G = prepare_graph(raw_graph, "drive", CFG)
    (_, _, _, d), = [e for e in _edge_by_osmid(G, "1004") if e[0] == "3"]
    assert d["bridge"] == "yes" and d["highway"] == "secondary"
    assert d["speed_kph"] == 40.0  # tablodan
    (_, _, _, p), = _edge_by_osmid(G, "1005")
    assert p["speed_kph"] == 50.0  # maxspeed etiketi
    assert p["travel_time_s"] == pytest.approx(p["length_m"] / (50 / 3.6), rel=1e-3)


def test_walk_constant_speed_and_geometry_dropped(raw_graph):
    G = prepare_graph(raw_graph, "walk", CFG, keep_geometry=False)
    for *_, d in G.edges(data=True):
        assert d["travel_time_s"] == pytest.approx(d["length_m"] / (4.5 / 3.6), rel=1e-3)
        assert "geometry" not in d
    D = prepare_graph(raw_graph, "drive", CFG, keep_geometry=True)
    assert any("geometry" in d for *_, d in D.edges(data=True))


def test_graphml_roundtrip_keeps_contract(raw_graph, tmp_path):
    G = prepare_graph(raw_graph, "drive", CFG)
    write_graphml(G, tmp_path / "d.graphml")
    H = read_graphml(tmp_path / "d.graphml")
    validate_graph(H, "drive")
    assert set(H.edges(keys=True)) == set(G.edges(keys=True))
    assert H.edges["2", "3", "1"]["physical_segment_id"] == G.edges["2", "3", "1"]["physical_segment_id"]


def test_isolated_nodes_dropped_and_input_unchanged(raw_graph):
    raw_graph.add_node(999, x=-0.4, y=39.44)
    n0 = raw_graph.number_of_nodes()
    G = prepare_graph(raw_graph, "drive", CFG)
    assert "999" not in G and G.graph["isolated_nodes_dropped"] == 1
    assert raw_graph.number_of_nodes() == n0 and "travel_time_s" not in next(iter(raw_graph.edges(data=True)))[2]


def test_invalid_length_rejected(raw_graph):
    u, v, k = next(iter(raw_graph.edges(keys=True)))
    raw_graph.edges[u, v, k]["length"] = float("nan")
    with pytest.raises(ContractError, match="geçersiz"):
        prepare_graph(raw_graph, "walk", CFG)


def test_graph_stats(raw_graph):
    s = graph_stats(prepare_graph(raw_graph, "drive", CFG))
    assert s["nodes"] == 6 and s["edges"] == 13 and s["physical_segments"] == 7
