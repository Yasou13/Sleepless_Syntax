"""Harita katmanları: tiny_city ile geçerli GeoJSON, NaN/Infinity yok (kişi 1)."""
from __future__ import annotations

import json
from pathlib import Path

from resilience.schema import dumps_strict
from resilience.sources.city import load_city, load_flood_scenario
from resilience.ui import map_data

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "data" / "fixtures" / "tiny_city"


def _valid_fc(fc):
    assert fc["type"] == "FeatureCollection" and "kind" in fc["metadata"]
    for f in fc["features"]:
        assert f["type"] == "Feature" and f["geometry"]["type"] in (
            "Point", "LineString", "Polygon", "MultiPolygon", "MultiLineString")
        for c in json.dumps(f["geometry"]["coordinates"]).replace("[", "").replace("]", "").split(","):
            if c.strip():
                float(c)


def test_layers_without_scenario():
    city = load_city(FIXTURE)
    layers = map_data.map_layers(city)
    assert set(layers) == {"core", "population", "facilities"}
    for fc in layers.values():
        _valid_fc(fc)
    assert len(layers["population"]["features"]) == len(city.demand)
    assert {f["properties"]["type"] for f in layers["facilities"]["features"]} == {"hospital", "cooling_candidate"}
    assert all(f["properties"]["kind"] == "SYNTHETIC" for f in layers["facilities"]["features"])
    json.loads(dumps_strict(layers))


def test_layers_with_scenario_one_feature_per_segment():
    city = load_city(FIXTURE)
    sc = load_flood_scenario(FIXTURE / "hazards" / "flood" / "tiny_flood.json", city)
    layers = map_data.map_layers(city, sc)
    imp = layers["edge_impacts"]
    _valid_fc(imp)
    assert sorted(f["properties"]["physical_segment_id"] for f in imp["features"]) == ["BC", "BC_ALT", "CE"]
    assert all(f["properties"]["status"] == "closed" for f in imp["features"])
    assert "flood_extent" not in layers  # fixture'da extent dosyası yok
    json.loads(dumps_strict(layers))


def test_population_aggregated_when_large(monkeypatch):
    city = load_city(FIXTURE)
    monkeypatch.setattr(map_data, "MAX_POP_FEATURES", 3)
    fc = map_data.population_layer(city, max_features=3)
    assert fc["metadata"]["aggregated"] is True
    assert sum(f["properties"]["pop_est"] for f in fc["features"]) == sum(c.pop_est for c in city.demand)
