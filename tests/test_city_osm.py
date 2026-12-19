"""OSM POI -> Facility: sınıflama, poligon->nokta, tekilleştirme (kişi 1)."""
from __future__ import annotations

import geopandas as gpd
import osmnx as ox
from shapely.geometry import Point, Polygon

from resilience.sources import osm

CFG = {"facilities": {"dedup_m": 50,
                      "hospital_tags": {"amenity": ["hospital"], "healthcare": ["hospital"]},
                      "cooling_candidate_tags": {"amenity": ["community_centre", "library", "townhall"]},
                      "cooling_cost_units": 1.0}}


def test_facilities_from_xml_pois(osm_xml, tmp_path):
    gdf = ox.features_from_xml(osm_xml, tags=osm.poi_tags(CFG))
    osm.save_pois(gdf, tmp_path / "p.geojson")  # fetch'in yazdığı biçim
    facs, stats = osm.facilities_from_pois(osm.load_pois(tmp_path / "p.geojson"), CFG)
    ids = {f.facility_id: f for f in facs}
    # aynı isimli hastane düğümü + poligonu (50 m içinde) -> tek tesis
    assert stats["deduplicated"] == 1
    assert set(ids) == {"osm_node_105", "osm_node_106", "osm_node_107", "osm_node_108"}
    assert ids["osm_node_108"].type == "hospital" and ids["osm_node_108"].name is None
    assert ids["osm_node_106"].type == "cooling_candidate" and ids["osm_node_106"].cost_units == 1.0
    assert all(f.availability == "assumed" and f.capacity is None for f in facs)
    assert all(f.cost_units is None for f in facs if f.type == "hospital")
    assert all("OpenStreetMap" in f.source for f in facs)


def _gdf(rows):
    return gpd.GeoDataFrame(rows, crs="EPSG:4326").set_index(["element", "id"])


def test_polygon_becomes_representative_point_inside():
    poly = Polygon([(-0.401, 39.440), (-0.399, 39.440), (-0.399, 39.442), (-0.401, 39.442)])
    facs, _ = osm.facilities_from_pois(_gdf([{"element": "way", "id": 7, "amenity": "library",
                                              "name": "B", "geometry": poly}]), CFG)
    (f,) = facs
    assert f.facility_id == "osm_way_7" and poly.contains(Point(f.lon, f.lat))


def test_same_name_far_apart_kept_and_unrelated_dropped():
    rows = [
        {"element": "node", "id": 1, "amenity": "hospital", "name": "H", "geometry": Point(-0.40, 39.44)},
        {"element": "node", "id": 2, "amenity": "hospital", "name": "h ", "geometry": Point(-0.39, 39.44)},
        {"element": "node", "id": 3, "amenity": "school", "name": "S", "geometry": Point(-0.40, 39.45)},
        {"element": "node", "id": 4, "amenity": "library", "name": "H", "geometry": Point(-0.40, 39.44)},
    ]
    facs, stats = osm.facilities_from_pois(_gdf(rows), CFG)
    assert {f.facility_id for f in facs} == {"osm_node_1", "osm_node_2", "osm_node_4"}  # farklı tip dedup edilmez
    assert stats["unclassified"] == 1 and stats["deduplicated"] == 0


def test_empty_input():
    facs, stats = osm.facilities_from_pois(None, CFG)
    assert facs == [] and stats["input_features"] == 0


def test_optional_water_candidate_tags():
    cfg = {"facilities": {**CFG["facilities"], "water_candidate_tags": {"amenity": ["drinking_water", "school",
                                                                                     "community_centre"]},
                          "water_cost_units": 2.0}}
    rows = [
        {"element": "node", "id": 1, "amenity": "hospital", "name": "H", "geometry": Point(-0.40, 39.44)},
        {"element": "node", "id": 3, "amenity": "school", "name": "S", "geometry": Point(-0.40, 39.45)},
        {"element": "node", "id": 5, "amenity": "community_centre", "name": "C", "geometry": Point(-0.41, 39.45)},
        {"element": "node", "id": 6, "amenity": "drinking_water", "name": None, "geometry": Point(-0.41, 39.46)},
    ]
    assert "drinking_water" in osm.poi_tags(cfg)["amenity"]
    facs, stats = osm.facilities_from_pois(_gdf(rows), cfg)
    types = {f.facility_id: f.type for f in facs}
    assert types == {"osm_node_1": "hospital", "osm_node_3_wp": "water_point_candidate",
                     "osm_node_5": "cooling_candidate", "osm_node_5_wp": "water_point_candidate",
                     "osm_node_6_wp": "water_point_candidate"}
    assert stats["water_candidates"] == 3
    assert {f.cost_units for f in facs if f.type == "water_point_candidate"} == {2.0}
    # without the option nothing changes
    assert {f.facility_id for f in osm.facilities_from_pois(_gdf(rows), CFG)[0]} == {"osm_node_1", "osm_node_5"}
