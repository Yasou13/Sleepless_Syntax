"""Ağa snap: snapped / too_far / unmapped, nüfus korunumu (kişi 1)."""
from __future__ import annotations

import math

import networkx as nx
import pytest

from resilience.geo.preprocess import snap_demand, snap_points
from resilience.schema import DemandCell


def _graph():
    G = nx.MultiDiGraph()
    G.add_node("b", x=-0.40, y=39.44)
    G.add_node("a", x=-0.40, y=39.44)  # aynı konum: eşitlikte küçük ID seçilmeli
    G.add_node("c", x=-0.39, y=39.44)
    G.add_edge("a", "c", key="0")
    return G


def test_snap_statuses_and_tie_break():
    G = _graph()
    pts = [(-0.4001, 39.44), (-0.395, 39.44), None, (math.nan, 39.0)]
    res = snap_points(pts, G, max_dist_m=100)
    assert res[0][0] == "a" and res[0][2] == "snapped" and res[0][1] == pytest.approx(8.6, abs=1)
    assert res[1][0] is None and res[1][2] == "too_far" and res[1][1] > 100
    assert res[2] == (None, None, "unmapped") and res[3] == (None, None, "unmapped")


def test_empty_graph_unmapped():
    assert snap_points([(-0.4, 39.44)], nx.MultiDiGraph(), 500) == [(None, None, "unmapped")]


def test_snap_demand_population_conserved():
    G = _graph()
    cells = [DemandCell(cell_id=str(i), pop_est=p, lon=lon, lat=39.44, in_core=core,
                        drive_node_id=None, walk_node_id=None,
                        snap_status={"drive": "unmapped", "walk": "unmapped"})
             for i, (p, lon, core) in enumerate([(10, -0.4, True), (5, -0.30, True), (7, -0.39, False)])]
    stats = snap_demand(cells, {"drive": G, "walk": nx.MultiDiGraph()}, {"drive": 500, "walk": 300})
    d, w = stats["drive"], stats["walk"]
    assert d["core_total_pop"] == 15 and d["pop"] == {"snapped": 10, "too_far": 5, "unmapped": 0}
    assert w["pop"]["unmapped"] == 15 and d["conserved"] and w["conserved"]
    assert cells[0].drive_node_id == "a" and cells[0].walk_node_id is None
    assert cells[1].snap_distance_m["drive"] > 500
