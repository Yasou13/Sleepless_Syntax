"""Ağsız poligon, OSM proxy ve gerçek rapor/export regresyon testi."""

import json
import shutil
import subprocess
from pathlib import Path

import networkx as nx
import pytest
from shapely.geometry import Polygon, Point, mapping, shape

from resilience.geo.preprocess import core_polygon, snap_demand
from resilience.hazards.osm_proxy_access import run_proxy_access
from resilience.schema import CityBundle, DemandCell, Manifest, dumps_strict, read_json, write_json
from resilience.sources.osm_cooling import cooling_proxies


ROOT = Path(__file__).resolve().parents[1]
CITY = "barcelona_ciutat_vella"
DATA = ROOT / "web/public/data" / CITY
REPORTS = ROOT / "reports" / CITY


def test_source_polygon_not_bounding_rectangle():
    geom = Polygon([(0, 0), (.01, 0), (0, .01)])
    cfg = {"core_bbox": list(geom.bounds), "core_geometry": mapping(geom)}
    result = core_polygon(cfg)
    assert result.covers(Point(.001, .001))
    assert not result.covers(Point(.009, .009))


def test_synthetic_proxy_candidates_and_population_conservation(tmp_path):
    core = Polygon([(0, 0), (.01, 0), (.01, .01), (0, .01)])
    walk = nx.MultiDiGraph(kind="SYNTHETIC")
    for node, lon in (("1", .001), ("2", .004), ("3", .007), ("4", .009)):
        walk.add_node(node, x=lon, y=.005)
    for u, v in (("1", "2"), ("2", "3"), ("3", "4")):
        walk.add_edge(u, v, key="0", travel_time_s=300.0, length_m=400.0, physical_segment_id=u+v)
        walk.add_edge(v, u, key="0", travel_time_s=300.0, length_m=400.0, physical_segment_id=u+v)
    graphs = {"walk": walk, "drive": nx.MultiDiGraph()}
    cells = [DemandCell(str(i), pop, lon, .005, in_core, None, None,
                        {"walk": "unmapped", "drive": "unmapped"}) for i, (pop, lon, in_core) in enumerate(
        [(20, .001, True), (50, .004, True), (80, .007, True), (10, .009, False)])]
    cfg = {"kind": "SYNTHETIC", "metric_crs": "EPSG:32631", "snap_max_m": {"walk": 80, "drive": 80},
           "plan_grid": {"default_threshold_min": 1}, "sources": {"osm": {"snapshot_date": "2000-01-01"}}}
    snap_demand(cells, graphs, cfg["snap_max_m"], cfg["metric_crs"])
    path = tmp_path / "synthetic_proxy.geojson"
    def poi(fid, lon, **props):
        return {"type": "Feature", "properties": {"id": fid, "element": "node", "name": f"SYNTHETIC {fid}", **props},
                "geometry": {"type": "Point", "coordinates": [lon, .005]}}
    write_json({"type": "FeatureCollection", "features": [
        poi("11", .001, leisure="park"), poi("12", .004, place="square"),
        poi("13", .007, leisure="garden", access="private")]}, path)
    facilities, report = cooling_proxies(path, core, graphs, cells, cfg)
    assert report["existing_count"] == 1 and report["candidate_count"] == 2
    assert all(r["kind"] == "SYNTHETIC" for r in report["records"])
    assert any("uygun değil" in e["reason"] for e in report["errors"])
    assert {f.walk_node_id for f in facilities} == {"1", "2", "3"}
    city = CityBundle(Manifest("2", "synthetic_proxy", list(core.bounds), "EPSG:4326", 2000, [],
                               kind="SYNTHETIC"), graphs["drive"], walk, cells, facilities,
                      {"type": "FeatureCollection", "features": []})
    scenario, results, access = run_proxy_access(city, [0, 2], [1])
    assert scenario["weighting"] == "uniform"
    assert results[0]["before"]["accessible_pop_est"] == 20
    assert results[1]["after"]["accessible_pop_est"] == 150
    assert results[1]["after"]["total_pop"] == 150
    assert set(access["1|2"].values()) == {"existing", "gained"}
    assert all("3" not in m for m in access.values())  # buffer cell is excluded
    dumps_strict(results)


def test_real_proxy_export_matches_audited_core_population_and_plans():
    status = read_json(REPORTS / "data_status.json")
    results = read_json(REPORTS / "b3_access_results.json")
    plans = read_json(DATA / "scenarios/heat/heat/plans.json")
    core = shape(read_json(DATA / "layers/core.geojson")["features"][0]["geometry"])
    facilities = read_json(DATA / "layers/facilities.geojson")["features"]
    coverage = read_json(DATA / "scenarios/heat/heat/access.geojson")["features"]
    assert status["status"] == "DEGRADED" and status["official_data_status"] == "NOT MET"
    assert {r["id"] for r in status["provenance"] if r["http_status"] == 403} == {
        "bcn_administrative_boundaries", "bcn_climate_refuges"}
    summary = status["population"]["networks"]["walk"]
    assert summary["total_pop"] == pytest.approx(summary["mapped_pop"] + summary["unmapped_pop"])
    assert status["population"]["raster_window_total_pop"] == pytest.approx(summary["total_pop"] + status["population"]["outside_core_pop"])
    assert sum(f["properties"]["pop_est"] for f in coverage) == pytest.approx(summary["total_pop"])
    assert all(core.buffer(.00001).covers(shape(f["geometry"])) for f in coverage)
    assert all(core.buffer(.00001).covers(shape(f["geometry"])) for f in facilities)
    assert all(f["properties"]["source"] == "OSM_proxy" for f in facilities)
    assert {f["properties"]["kind"] for f in facilities} == {"OBSERVED", "SCENARIO"}
    u4 = plans.get("u4_weighted_comparison")
    for idx, (result, plan) in enumerate(zip(results["plans"], plans["plans"])):
        key = f'{result["threshold_s"]/60:g}|{result["budget_units"]:g}'
        gained = sum(f["properties"]["pop_est"] for f in coverage if f["properties"]["access_by_plan"][key] == "gained")
        if u4:
            comp = u4["plan_comparisons"][idx]
            assert comp["plan_a_uniform"]["after_accessible_pop_est"] if "after_accessible_pop_est" in comp["plan_a_uniform"] else comp["plan_a_uniform"]["accessible_pop_est"] == pytest.approx(result["after_accessible_pop_est"])
            assert gained == pytest.approx(comp["plan_b_heat_weighted"]["gain_pop_est"], abs=1e-6)
            assert plan["after"]["accessible_pop_est"] == pytest.approx(comp["plan_b_heat_weighted"]["accessible_pop_est"])
        else:
            assert gained == pytest.approx(result["gain_pop_est"], abs=1e-6)
            assert plan["after"]["accessible_pop_est"] == result["after_accessible_pop_est"]
    assert {3, 5} <= {len(r["chosen_ids"]) for r in results["plans"] if r["threshold_s"] == 300}
    assert not (DATA / "scenarios/heat/heat/forecast.json").exists()
    assert read_json(DATA / "heat_context.json")["health_context"] == read_json(REPORTS / "heat_card.json")["health_context"]


@pytest.mark.skipif(shutil.which("node") is None, reason="node yok")
def test_full_proxy_heat_page_renders_three_context_sections():
    out = subprocess.run(["node", str(ROOT / "tests/web_harness.js"), str(ROOT / "web"), CITY],
                         capture_output=True, text=True, encoding="utf-8", check=True)
    pages = {r[1]: r for r in json.loads(out.stdout)}
    heat = pages["sicak"][5]
    for token in ("Isı gözlemi", "35,5 °C", "Serinlemeye erişim", "OSM proxy senaryosu", "403 Forbidden",
                  "proxy-access-body", "Sağlık bağlamı", "370 ısıya atfedilebilir ölüm", "189–533"):
        assert token in heat
    assert all(row[2] == "ok" for row in pages.values())
