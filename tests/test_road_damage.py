from __future__ import annotations

import geopandas as gpd
from pathlib import Path
import pytest

from resilience.geo.preprocess import to_metric
from resilience.hazards.road_damage import build_road_scenario, crosswalk_damage
from resilience.schema import FloodScenario, validate_flood
from resilience.sources.city import load_city
from shapely.geometry import LineString

FIXTURE = Path(__file__).resolve().parents[1] / "data" / "fixtures" / "tiny_city"


@pytest.fixture
def city():
    return load_city(FIXTURE)


def test_damage_classes_make_monotone_road_scenarios(city):
    segment = next(iter({str(d["physical_segment_id"]) for *_, d in city.drive.edges(keys=True, data=True)}))
    damage = {segment: {"damage_class": "Damaged", "distance_m": 0.0,
                        "source_feature_ids": ["cems-1"]}}
    refs = [{"id": "cems", "kind": "OBSERVED"}]
    documented = build_road_scenario(city, damage, case="documented", closures=[],
                                     source_refs=refs, metric_crs="EPSG:25830")
    central = build_road_scenario(city, damage, case="central", closures=[],
                                  source_refs=refs, metric_crs="EPSG:25830")
    cautious = build_road_scenario(city, damage, case="cautious", closures=[],
                                   source_refs=refs, metric_crs="EPSG:25830")
    assert documented["edge_impacts"] == []
    assert len(documented["road_evidence"]) == 1
    assert {e["status"] for e in central["edge_impacts"]} == {"slow"}
    assert {e["status"] for e in cautious["edge_impacts"]} == {"closed"}
    for sc in (documented, central, cautious):
        validate_flood(FloodScenario.from_dict(sc), city)


def test_official_route_closure_overrides_damage(city):
    segment = next(iter({str(d["physical_segment_id"]) for *_, d in city.drive.edges(keys=True, data=True)}))
    for _u, _v, _key, data in city.drive.edges(keys=True, data=True):
        if str(data["physical_segment_id"]) == segment:
            data["ref"] = "A-7"
    damage = {segment: {"damage_class": "Possibly damaged", "distance_m": 0.0,
                        "source_feature_ids": ["cems-2"]}}
    source = {"id": "dgt", "kind": "OBSERVED", "valid_time": "2024-10-31"}
    sc = build_road_scenario(city, damage, case="documented", closures=[
        {"id": "dgt-a7", "route_ref": "A-7", "reason": "documented test closure"}],
        source_refs=[source], metric_crs="EPSG:25830")
    assert {e["status"] for e in sc["edge_impacts"]} == {"closed"}
    assert all("DGT documented closure" in e["reason"] for e in sc["edge_impacts"])


def test_crosswalk_maps_unique_nearest_grade_and_excludes_conflict(city):
    edges = list(city.drive.edges(keys=True, data=True))
    seg = str(edges[0][3]["physical_segment_id"])
    u, v, _key, data = next(e for e in edges if str(e[3]["physical_segment_id"]) == seg)
    from shapely import wkt
    geom = data.get("geometry")
    geom = wkt.loads(geom) if isinstance(geom, str) else geom
    if geom is None:
        geom = LineString([(city.drive.nodes[u]["x"], city.drive.nodes[u]["y"]),
                           (city.drive.nodes[v]["x"], city.drive.nodes[v]["y"])])
    metric = to_metric(geom, "EPSG:25830")
    rows = gpd.GeoDataFrame({"damage_gra": ["Damaged"], "source_feature_id": ["cems-3"],
                             "geometry": [metric]}, crs="EPSG:25830")
    mapped, summary = crosswalk_damage(city, rows, metric_crs="EPSG:25830", max_distance_m=15)
    assert mapped[seg]["damage_class"] == "Damaged"
    assert summary["matched_unambiguous"] >= 1

    conflicts = gpd.GeoDataFrame({"damage_gra": ["Damaged", "Destroyed"],
                                  "source_feature_id": ["cems-4", "cems-5"],
                                  "geometry": [metric, metric]}, crs="EPSG:25830")
    mapped, summary = crosswalk_damage(city, conflicts, metric_crs="EPSG:25830", max_distance_m=15)
    assert seg not in mapped
    assert summary["ambiguous_excluded"] >= 1
