"""Harita katmanları için GeoJSON üretimi (sahibi: kişi 1). Streamlit/Folium kodu yoktur.

map_layers(city, scenario=None) -> {katman_adı: FeatureCollection}, hepsi EPSG:4326.
Her katmanda "metadata" (kind, source) ve her feature'da kind/source alanı bulunur.
"""
from __future__ import annotations

import math
from collections import defaultdict
from pathlib import Path
from typing import Any

from shapely import wkt
from shapely.geometry import mapping, shape

from resilience.schema import CityBundle, FloodScenario, read_json

MAX_POP_FEATURES = 5000
POP_BIN_DEG = 0.005  # sadeleştirme ızgarası (~450 m x 550 m, yalnız görsel)


def _fc(features: list[dict[str, Any]], kind: str, source: str, **extra: Any) -> dict[str, Any]:
    return {"type": "FeatureCollection", "metadata": {"kind": kind, "source": source, **extra},
            "features": features}


def _clean(v: Any) -> Any:
    if isinstance(v, float) and not math.isfinite(v):
        return None
    return v


def _dataset_kind(city: CityBundle, prefix: str, default: str) -> tuple[str, str]:
    for d in city.manifest.datasets:
        if d.id.startswith(prefix):
            return d.kind, d.license or d.url or d.id
    return (city.manifest.kind if city.manifest.kind == "SYNTHETIC" else default), city.manifest.city_id


def population_layer(city: CityBundle, max_features: int = MAX_POP_FEATURES) -> dict[str, Any]:
    kind, src = _dataset_kind(city, "demand", "MODEL_ESTIMATE")
    cells = city.demand
    if len(cells) <= max_features:
        feats = [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [c.lon, c.lat]},
                  "properties": {"cell_id": c.cell_id, "pop_est": c.pop_est, "in_core": c.in_core,
                                 "snap_drive": c.snap_status.get("drive"),
                                 "snap_walk": c.snap_status.get("walk"), "kind": kind}}
                 for c in cells]
        return _fc(feats, kind, src, aggregated=False)
    bins: dict[tuple[int, int, bool], list[float]] = defaultdict(lambda: [0.0, 0.0, 0.0, 0])
    for c in cells:
        key = (math.floor(c.lon / POP_BIN_DEG), math.floor(c.lat / POP_BIN_DEG), c.in_core)
        b = bins[key]
        b[0] += c.pop_est
        b[1] += c.lon * c.pop_est
        b[2] += c.lat * c.pop_est
        b[3] += 1
    feats = []
    for (ix, iy, core), (pop, sx, sy, n) in sorted(bins.items()):
        lon = sx / pop if pop else (ix + 0.5) * POP_BIN_DEG
        lat = sy / pop if pop else (iy + 0.5) * POP_BIN_DEG
        feats.append({"type": "Feature",
                      "geometry": {"type": "Point", "coordinates": [round(lon, 6), round(lat, 6)]},
                      "properties": {"pop_est": round(pop, 3), "cells": n, "in_core": core, "kind": kind}})
    return _fc(feats, kind, src, aggregated=True, bin_deg=POP_BIN_DEG)


def facilities_layer(city: CityBundle) -> dict[str, Any]:
    feats = [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [f.lon, f.lat]},
              "properties": {"facility_id": f.facility_id, "type": f.type, "name": f.name,
                             "availability": f.availability, "source": f.source,
                             "kind": "SYNTHETIC" if city.manifest.kind == "SYNTHETIC" else
                             ("OBSERVED" if f.type == "hospital" else "SCENARIO")}}
             for f in city.facilities]
    return _fc(feats, *_dataset_kind(city, "facilities", "OBSERVED"))


def edge_impacts_layer(city: CityBundle, scenario: FloodScenario) -> dict[str, Any]:
    """Fiziksel segment başına bir LineString (iki yön tekrar çizilmez)."""
    G = city.graph(scenario.network)
    seen: set[str] = set()
    feats = []
    for e in sorted(scenario.edge_impacts, key=lambda x: (x.physical_segment_id, x.u, x.v, x.key)):
        if e.physical_segment_id in seen or not G.has_edge(e.u, e.v, e.key):
            continue
        seen.add(e.physical_segment_id)
        d = G.edges[e.u, e.v, e.key]
        g = d.get("geometry")
        if isinstance(g, str) and g:
            geom = mapping(wkt.loads(g))
        else:
            geom = {"type": "LineString", "coordinates": [[G.nodes[e.u]["x"], G.nodes[e.u]["y"]],
                                                          [G.nodes[e.v]["x"], G.nodes[e.v]["y"]]]}
        feats.append({"type": "Feature", "geometry": geom, "properties": {
            "physical_segment_id": e.physical_segment_id, "status": e.status,
            "multiplier": e.multiplier, "reopen_cost_units": e.reopen_cost_units,
            "reason": e.reason, "kind": scenario.kind, "scenario_id": scenario.scenario_id}})
    return _fc(feats, scenario.kind, scenario.scenario_id, severity=scenario.severity)


def flood_extent_layer(city: CityBundle, scenario: FloodScenario,
                       simplify_deg: float = 0.0001) -> dict[str, Any] | None:
    if city.root is None:
        return None
    for ref in scenario.source_refs:
        rel = ref.get("extent_file")
        if not rel:
            continue
        p = Path(city.root) / rel
        if not p.exists():
            continue
        fc = read_json(p)
        meta = fc.get("metadata", {})
        feats = []
        for f in fc.get("features", []):
            g = shape(f["geometry"]).simplify(simplify_deg, preserve_topology=True)
            feats.append({"type": "Feature", "geometry": mapping(g),
                          "properties": {"kind": meta.get("kind"), "source": meta.get("source_id")}})
        return _fc(feats, meta.get("kind", "UNKNOWN"), meta.get("source_id", rel),
                   valid_time=meta.get("valid_time"))
    return None


def map_layers(city: CityBundle, scenario: FloodScenario | None = None) -> dict[str, dict[str, Any]]:
    """core, population, facilities ve (senaryo verilirse) edge_impacts, flood_extent katmanları."""
    core_kind = "SYNTHETIC" if city.manifest.kind == "SYNTHETIC" else "SCENARIO"
    core = {**city.core, "metadata": {"kind": core_kind,
                                      "source": "demo AOI rectangle (not an administrative boundary)"}}
    layers = {"core": core, "population": population_layer(city), "facilities": facilities_layer(city)}
    if scenario is not None:
        layers["edge_impacts"] = edge_impacts_layer(city, scenario)
        ext = flood_extent_layer(city, scenario)
        if ext is not None:
            layers["flood_extent"] = ext
    return _sanitize(layers)


def _sanitize(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: _sanitize(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_sanitize(v) for v in obj]
    return _clean(obj)


def flood_deck(layers: dict[str, Any], chosen_segments: set[str] | None = None):
    """pydeck Deck: sel alanı, etkilenen segmentler (kapalı/yavaş/seçilen), tesisler."""
    import pydeck as pdk

    chosen_segments = chosen_segments or set()
    impacts = layers.get("edge_impacts", {"features": []})
    paths = []
    for feature in impacts["features"]:
        props = feature["properties"]
        coords = feature["geometry"]["coordinates"]
        if feature["geometry"]["type"] != "LineString":
            continue
        if props["physical_segment_id"] in chosen_segments:
            color = [30, 170, 60]
        else:
            color = [220, 40, 40] if props["status"] == "closed" else [240, 150, 30]
        paths.append({"path": coords, "color": color, "segment": props["physical_segment_id"],
                      "status": props["status"]})
    hospitals = [{"position": f["geometry"]["coordinates"], "name": f["properties"].get("name") or
                  f["properties"].get("facility_id")}
                 for f in layers.get("facilities", {"features": []})["features"]
                 if f["properties"].get("type") == "hospital"]
    deck_layers = []
    if "flood_extent" in layers:
        deck_layers.append(pdk.Layer("GeoJsonLayer", layers["flood_extent"], get_fill_color=[40, 120, 220, 70],
                                     stroked=False))
    deck_layers.append(pdk.Layer("PathLayer", paths, get_path="path", get_color="color", width_min_pixels=3,
                                 pickable=True))
    deck_layers.append(pdk.Layer("ScatterplotLayer", hospitals, get_position="position", get_radius=120,
                                 get_fill_color=[255, 255, 255], get_line_color=[0, 0, 0], stroked=True,
                                 radius_min_pixels=5, pickable=True))
    points = [p for item in paths for p in item["path"]] + [h["position"] for h in hospitals]
    if points:
        lon = sum(p[0] for p in points) / len(points)
        lat = sum(p[1] for p in points) / len(points)
    else:
        lon, lat = 0.0, 0.0
    return pdk.Deck(layers=deck_layers, initial_view_state=pdk.ViewState(longitude=lon, latitude=lat, zoom=12),
                    map_style=None, tooltip={"text": "{segment} {status} {name}"})
