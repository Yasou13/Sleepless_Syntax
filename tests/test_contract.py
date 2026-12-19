"""Sözleşme v2 testleri: tiny_city fixture'ı ve doğrulama kuralları."""
from __future__ import annotations

import copy
import json
import math
from pathlib import Path

import networkx as nx
import pytest

from resilience.schema import (
    ContractError, FloodScenario, dumps_strict, loads_strict, validate_city, validate_flood,
)
from resilience.sources.city import load_city, load_flood_scenario

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "data" / "fixtures" / "tiny_city"
FLOOD = FIXTURE / "hazards" / "flood" / "tiny_flood.json"


@pytest.fixture()
def city():
    return load_city(FIXTURE)


@pytest.fixture()
def flood(city):
    return load_flood_scenario(FLOOD, city)


# --- fixture içeriği ------------------------------------------------------- #
def test_fixture_counts_and_population(city):
    assert city.city_id == "tiny_city"
    assert city.manifest.kind == "SYNTHETIC"
    assert city.drive.number_of_nodes() == 6
    assert city.drive.number_of_edges() == 11
    assert city.population_summary("drive") == {"total_pop": 360.0, "mapped_pop": 350.0, "unmapped_pop": 10.0}
    assert city.population_summary("walk")["mapped_pop"] == 350.0


def test_graph_is_directed_with_parallel_edges(city):
    G = city.drive
    assert isinstance(G, nx.MultiDiGraph)
    assert G.has_edge("E", "F") and not G.has_edge("F", "E")  # tek yön
    assert set(G["B"]["C"]) == {"0", "1"}  # paralel edge, string key
    assert G.edges["B", "C", "1"]["physical_segment_id"] == "BC_ALT"
    assert G.edges["C", "B", "0"]["physical_segment_id"] == "BC"
    assert all(isinstance(n, str) for n in G.nodes)
    assert all(isinstance(d["travel_time_s"], float) for *_, d in G.edges(data=True))


def test_facilities(city):
    hosp = {f.facility_id: f.drive_node_id for f in city.facilities_of("hospital")}
    assert hosp == {"H1": "D", "H2": "F"}
    cands = city.facilities_of("cooling_candidate")
    assert {f.facility_id for f in cands} == {"K1", "K2"}
    assert all(f.cost_units == 1.0 and f.capacity is None and f.availability == "assumed" for f in cands)


def test_flood_scenario_covers_all_directions(flood):
    assert flood.kind == "SCENARIO"
    closed = {e.edge for e in flood.edge_impacts if e.status == "closed"}
    assert closed == {("B", "C", "0"), ("C", "B", "0"), ("B", "C", "1"), ("C", "B", "1"),
                      ("C", "E", "0"), ("E", "C", "0")}
    assert flood.segment_costs() == {"BC": 1.0, "BC_ALT": 1.0, "CE": 1.0}


def test_manifest_hashes_match_files(city):
    import hashlib
    for d in city.manifest.datasets:
        assert d.kind == "SYNTHETIC"
        assert hashlib.sha256((FIXTURE / d.id).read_bytes()).hexdigest() == d.sha256, d.id


def _reachable_pop(city, G, threshold_s):
    """Kontrat sağlaması için minik referans: reverse graf üzerinde multi-source Dijkstra.

    Asıl erişim motoru kişi 3'ündür; burada yalnız fixture'ın beklenen değerleri doğrulanır.
    """
    simple = nx.DiGraph()
    simple.add_nodes_from(G)
    for u, v, d in G.edges(data=True):
        w = d["travel_time_s"]
        if not simple.has_edge(v, u) or simple[v][u]["w"] > w:
            simple.add_edge(v, u, w=w)  # ters yön
    sources = {f.drive_node_id for f in city.facilities_of("hospital")}
    dist = nx.multi_source_dijkstra_path_length(simple, sources, weight="w")
    return sum(c.pop_est for c in city.core_demand()
               if c.drive_node_id is not None and dist.get(c.drive_node_id, math.inf) <= threshold_s)


def test_expected_access_values(city, flood):
    assert _reachable_pop(city, city.drive, 300) == 250
    disrupted = city.drive.copy()
    disrupted.remove_edges_from([e.edge for e in flood.edge_impacts if e.status == "closed"])
    assert _reachable_pop(city, disrupted, 300) == 170
    # BC segmentini (iki yön) geri açmak 250'ye döndürür; CE veya BC_ALT döndürmez
    for seg, expected in (("BC", 250), ("CE", 170), ("BC_ALT", 170)):
        g = disrupted.copy()
        for e in flood.edge_impacts:
            if e.physical_segment_id == seg:
                g.add_edge(e.u, e.v, key=e.key, **city.drive.edges[e.edge])
        assert _reachable_pop(city, g, 300) == expected, seg
    assert city.drive.number_of_edges() == 11  # orijinal graf değişmedi


# --- doğrulama kuralları --------------------------------------------------- #
def test_negative_travel_time_rejected(city):
    city.drive.edges["A", "B", "0"]["travel_time_s"] = -1.0
    with pytest.raises(ContractError, match="travel_time_s"):
        validate_city(city)


def test_nan_travel_time_rejected(city):
    city.walk.edges["A", "B", "0"]["travel_time_s"] = float("nan")
    with pytest.raises(ContractError, match="travel_time_s"):
        validate_city(city)


def test_missing_segment_id_rejected(city):
    del city.drive.edges["E", "F", "0"]["physical_segment_id"]
    with pytest.raises(ContractError, match="physical_segment_id"):
        validate_city(city)


def test_duplicate_cell_rejected(city):
    city.demand.append(copy.deepcopy(city.demand[0]))
    with pytest.raises(ContractError, match="tekrar"):
        validate_city(city)


def test_unknown_node_reference_rejected(city):
    city.demand[0].drive_node_id = "ZZZ"
    with pytest.raises(ContractError, match="grafında yok"):
        validate_city(city)


def test_snap_status_consistency(city):
    city.demand[-1].snap_status["drive"] = "snapped"  # x hücresi node'suz
    with pytest.raises(ContractError, match="tutarsız"):
        validate_city(city)


def test_bad_facility_type_rejected(city):
    city.facilities[0].type = "clinic"
    with pytest.raises(ContractError, match="type"):
        validate_city(city)


def _flood_dict():
    return json.loads(FLOOD.read_text(encoding="utf-8"))


def test_flood_edge_missing_in_graph_rejected(city):
    d = _flood_dict()
    d["edge_impacts"][0]["key"] = "9"
    with pytest.raises(ContractError, match="grafında yok"):
        validate_flood(FloodScenario.from_dict(d), city)


def test_flood_inconsistent_segment_cost_rejected(city):
    d = _flood_dict()
    d["edge_impacts"][0]["reopen_cost_units"] = 2.0
    with pytest.raises(ContractError, match="farklı maliyet"):
        validate_flood(FloodScenario.from_dict(d), city)


def test_flood_slow_requires_multiplier(city):
    d = _flood_dict()
    d["edge_impacts"][0]["status"] = "slow"
    with pytest.raises(ContractError, match="multiplier"):
        validate_flood(FloodScenario.from_dict(d), city)


def test_flood_wrong_city_rejected(city):
    d = _flood_dict()
    d["city_id"] = "valencia_south"
    with pytest.raises(ContractError, match="city_id"):
        validate_flood(FloodScenario.from_dict(d), city)


def test_json_nonfinite_rejected():
    with pytest.raises(ContractError):
        loads_strict('{"a": NaN}')
    with pytest.raises(ValueError):
        dumps_strict({"a": float("inf")})


def test_missing_city_dir_gives_clear_error(tmp_path):
    with pytest.raises(ContractError, match="bulunamadı"):
        load_city(tmp_path / "yok")
    (tmp_path / "manifest.json").write_text("{}")
    with pytest.raises(ContractError, match="eksik dosya"):
        load_city(tmp_path)


def test_fixture_regeneration_is_deterministic(tmp_path):
    import subprocess
    import sys
    subprocess.run([sys.executable, str(ROOT / "scripts" / "make_tiny_city.py"), "--out", str(tmp_path)],
                   check=True, capture_output=True)
    for f in FIXTURE.rglob("*"):
        if f.is_file():
            assert (tmp_path / f.relative_to(FIXTURE)).read_bytes() == f.read_bytes(), f.name
