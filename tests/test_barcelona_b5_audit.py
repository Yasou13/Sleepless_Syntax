"""B5 independent scientific audit tests for Barcelona Ciutat Vella (B1-B4)."""
from __future__ import annotations

import hashlib
import math
from collections import Counter
from pathlib import Path

import pytest

from resilience.schema import SOURCE_KINDS, read_json

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports/barcelona_ciutat_vella"
WEB = ROOT / "web/public/data"
WEB_BCN = WEB / "barcelona_ciutat_vella"
PROC_B2 = ROOT / "data/processed/barcelona_ciutat_vella_b2"
PROC_PROXY = ROOT / "data/processed/barcelona_ciutat_vella"


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _sha256_lf(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def test_b5_manifests_provenance_licenses_and_403_honesty():
    for name in ("b1_data_manifest.json", "b2_data_manifest.json", "b3_analysis_manifest.json"):
        doc = read_json(REPORTS / name)
        for ds in doc["datasets"]:
            assert ds["kind"] in SOURCE_KINDS, f"{name}: invalid kind for {ds['id']}"
            if ds["status"] == "downloaded":
                assert ds.get("url"), f"{name}: missing url for {ds['id']}"
                assert ds.get("license"), f"{name}: missing license for {ds['id']}"
                assert ds.get("sha256"), f"{name}: missing sha256 for {ds['id']}"

    m3 = read_json(REPORTS / "b3_analysis_manifest.json")
    by_id = {d["id"]: d for d in m3["datasets"]}
    for failed_id in ("bcn_administrative_boundaries", "bcn_climate_refuges", "bcn_b1_municipal_csv"):
        assert by_id[failed_id]["status"] == "failed"

    for out in m3.get("outputs", []):
        fname = out.get("file") or out.get("path")
        expected = out.get("sha256")
        if fname and expected:
            p = REPORTS / Path(fname).name
            assert p.exists(), f"Missing B3 output {p}"
            assert _sha256_file(p) == expected or _sha256_lf(p) == expected


def test_b5_population_mass_conservation_and_quarantine_exclusion():
    qc = read_json(REPORTS / "b2_qc.json")
    assert qc["core_cells"] == 648
    assert qc["population_before"] == qc["population_after"]
    core_pop = qc["population_after"]["total_pop"]
    assert math.isclose(core_pop, 83998.43149966002, rel_tol=0, abs_tol=1e-4)
    assert qc["population_after"]["unmapped_pop"] == 0.0
    assert qc["roles"] == {"official": 155, "osm_proxy": 73, "candidate": 97}
    assert qc["official_scope"] == {"buffer": 102, "core": 53}

    fac = read_json(REPORTS / "b2_facilities.geojson")["features"]
    quarantine = read_json(REPORTS / "b1_coordinate_conflicts.geojson")["features"]
    q_ids = {f["properties"]["facility_id"] for f in quarantine}
    assert len(q_ids) == 4
    active_official_ids = {
        f["properties"]["facility_id"] for f in fac if f["properties"]["facility_role"] == "official"
    }
    assert not (q_ids & active_official_ids)
    assert Counter(f["properties"]["facility_role"] for f in fac) == qc["roles"]

    priority = read_json(REPORTS / "b3_priority.geojson")["features"]
    matched_pop = sum(f["properties"].get("matched_core_pop_est", 0.0) for f in priority)
    assert math.isclose(matched_pop, core_pop, rel_tol=0, abs_tol=1e-4)


def test_b5_baseline_fairness_across_all_108_plans():
    b3 = read_json(REPORTS / "b3_registry_results.json")
    sens = read_json(REPORTS / "b3_registry_sensitivity.json")
    fac = read_json(REPORTS / "b2_facilities.geojson")["features"]
    candidates = {f["properties"]["facility_id"] for f in fac if f["properties"]["facility_role"] == "candidate"}
    assert len(candidates) == 97
    assert len(b3["plans"]) == 60
    assert len(sens["plans"]) == 48

    for plan in b3["plans"] + sens["plans"]:
        methods = {c["method"]: c for c in plan["comparisons"]}
        assert set(methods) == {"greedy", "random", "cheapest"}
        rnd = methods["random"]
        assert rnd["completed_runs"] == 10 and len(rnd["runs"]) == 10
        pop_gains = [r["gain_accessible_pop_est"] for r in rnd["runs"]]
        heat_gains = [r["reference_heat"]["gain_units"] for r in rnd["runs"]]
        assert math.isclose(sum(pop_gains) / 10, rnd["gain_accessible_pop_est"], abs_tol=1e-6)
        assert math.isclose(min(pop_gains), rnd["min_gain_accessible_pop_est"], abs_tol=1e-6)
        assert math.isclose(max(pop_gains), rnd["max_gain_accessible_pop_est"], abs_tol=1e-6)
        assert math.isclose(sum(heat_gains) / 10, rnd["reference_heat_gain_units"], abs_tol=1e-6)
        for r in rnd["runs"]:
            assert set(r["chosen_ids"]).issubset(candidates)
        chp = methods["cheapest"]
        assert set(chp["chosen_ids"]).issubset(candidates)
        assert chp["spent_units"] <= plan["budget_units"] + 1e-9


def test_b5_web_exports_and_evidence_match_b3():
    b3 = read_json(REPORTS / "b3_registry_results.json")
    web_res = read_json(WEB_BCN / "scenarios/heat/registry/results.json")
    web_plans = read_json(WEB_BCN / "scenarios/heat/registry/plans.json")
    city = read_json(WEB_BCN / "city.json")
    readiness = read_json(WEB_BCN / "readiness.json")
    index = read_json(WEB / "index.json")

    assert web_res["plans"] == b3["plans"]
    assert web_res["objective_comparison"] == b3["objective_comparison"]
    expected_u = [p for p in b3["plans"] if p["basis"] == "official_registry" and p["weighting"] == "uniform"]
    web_u = [p for p in web_plans["plans"] if p["weighting"] == "uniform"]  # A02 adds heat plans after these
    assert len(web_u) == len(expected_u) == 15
    for wp, ep in zip(web_u, expected_u):
        assert math.isclose(wp["gain_pop_est"], ep["gain_pop_est"], abs_tol=1e-6)
        assert math.isclose(wp["after"]["accessible_pop_est"], ep["after"]["accessible_pop_est"], abs_tol=1e-6)

    bcn_idx = next(c for c in index["cities"] if c["city_id"] == "barcelona_ciutat_vella")
    assert bcn_idx["readiness"]["heat"] == readiness["modules"]["heat"]["status"] == "DEGRADED"
    assert math.isclose(city["summary"]["core_total_pop"], expected_u[0]["before"]["total_pop"], abs_tol=1e-4)
    assert read_json(WEB_BCN / "scenarios/heat/heat/plans.json")["access_basis"] == "osm_proxy"

    for f in WEB_BCN.rglob("*"):
        if f.is_file() and f.suffix in (".json", ".geojson"):
            assert f.stat().st_size < 5_000_000
            read_json(f)


@pytest.mark.skipif(not (PROC_B2 / "walk.graphml").exists(), reason="Local gitignored B2 bundle not present")
def test_b5_independent_reverse_dijkstra_on_local_bundle():
    import networkx as nx

    G = nx.read_graphml(PROC_B2 / "walk.graphml")
    assert isinstance(G, nx.MultiDiGraph)
    assert G.number_of_nodes() == 20871 and G.number_of_edges() == 63684

    rev = nx.DiGraph()
    for u, v, d in G.edges(data=True):
        w = float(d["travel_time_s"])
        if not rev.has_edge(v, u) or w < rev[v][u]["w"]:
            rev.add_edge(v, u, w=w)

    demand = read_json(PROC_B2 / "demand.geojson")["features"]
    node_pop: dict[str, float] = {}
    for f in demand:
        if f["properties"]["in_core"]:
            nid = str(f["properties"]["walk_node_id"])
            node_pop[nid] = node_pop.get(nid, 0.0) + f["properties"]["pop_est"]

    fac = read_json(REPORTS / "b2_facilities.geojson")["features"]
    official_nodes = [str(f["properties"]["walk_node_id"]) for f in fac if f["properties"]["facility_role"] == "official"]
    cand_map = {f["properties"]["facility_id"]: str(f["properties"]["walk_node_id"]) for f in fac if f["properties"]["facility_role"] == "candidate"}

    b3 = read_json(REPORTS / "b3_registry_results.json")
    for thr_s in (300, 600, 900):
        row = next(p for p in b3["plans"] if p["basis"] == "official_registry" and p["weighting"] == "uniform" and p["threshold_s"] == thr_s and p["budget_units"] == 5)
        before_cov = set(nx.multi_source_dijkstra_path_length(rev, [n for n in official_nodes if n in rev], cutoff=thr_s, weight="w"))
        after_targets = official_nodes + [cand_map[cid] for cid in row["chosen_ids"]]
        after_cov = set(nx.multi_source_dijkstra_path_length(rev, [n for n in after_targets if n in rev], cutoff=thr_s, weight="w"))
        before_pop = sum(node_pop.get(n, 0.0) for n in before_cov)
        after_pop = sum(node_pop.get(n, 0.0) for n in after_cov)
        assert math.isclose(before_pop, row["before"]["accessible_pop_est"], abs_tol=1e-6)
        assert math.isclose(after_pop, row["after"]["accessible_pop_est"], abs_tol=1e-6)
