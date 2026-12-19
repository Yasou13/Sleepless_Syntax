"""Sel adaptörü: tiny_city drive grafı + sentetik sel poligonları (kişi 1)."""
from __future__ import annotations

import json
import warnings
import zipfile
from pathlib import Path

import geopandas as gpd
import pytest
from shapely.geometry import Polygon, box

from resilience.geo.preprocess import to_metric
from resilience.hazards.flood import build_flood_scenario
from resilience.schema import ContractError, FloodScenario, dumps_strict, validate_flood
from resilience.sources import flood as fl
from resilience.sources.city import load_city

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "data" / "fixtures" / "tiny_city"
# tiny_city: B(-0.40,39.44) C(-0.39,39.44) D(-0.38,39.44); E(-0.39,39.45) F(-0.38,39.45)


@pytest.fixture()
def city():
    return load_city(FIXTURE)


def _extent(tmp_path, polys_lonlat, kind="SYNTHETIC", name="ext.geojson"):
    return fl.write_extent_geojson([to_metric(p) for p in polys_lonlat], tmp_path / name,
                                   {"kind": kind, "source_id": "test_flood", "valid_time": None})


def _by_seg(sc):
    out = {}
    for e in sc["edge_impacts"]:
        out.setdefault(e["physical_segment_id"], []).append(e)
    return out


def test_no_overlap_gives_empty_impacts_with_warning(city, tmp_path):
    ext = _extent(tmp_path, [box(0.5, 40.0, 0.6, 40.1)])
    with pytest.warns(UserWarning, match="örtüşmüyor"):
        sc = build_flood_scenario(city, ext, "high")
    assert sc["edge_impacts"] == [] and any("UYARI" in a for a in sc["assumptions"])
    validate_flood(FloodScenario.from_dict(sc), city)


def test_segment_shares_status_cost_and_covers_all_directions(city, tmp_path):
    # B-C arasının ~%70'ini kaplayan dikdörtgen (y=39.44 hattı)
    ext = _extent(tmp_path, [box(-0.399, 39.439, -0.392, 39.441)])
    sc = build_flood_scenario(city, ext, "medium")
    segs = _by_seg(sc)
    assert set(segs) == {"BC", "BC_ALT"}
    for seg, edges in segs.items():
        assert {(e["status"], e["reopen_cost_units"], e["multiplier"]) for e in edges} == \
            {(edges[0]["status"], edges[0]["reopen_cost_units"], edges[0]["multiplier"])}
    assert {(e["u"], e["v"], e["key"]) for e in segs["BC"]} == {("B", "C", "0"), ("C", "B", "0")}
    assert segs["BC"][0]["status"] == "closed" and segs["BC"][0]["multiplier"] is None
    validate_flood(FloodScenario.from_dict(sc), city)
    assert FloodScenario.from_dict(sc).segment_costs().keys() == {"BC", "BC_ALT"}


def test_severity_thresholds(city, tmp_path):
    # B-C'nin ~%40'ı: low -> yok (0.5 altı), medium -> slow, high -> closed (>=0.3)
    ext = _extent(tmp_path, [box(-0.399, 39.439, -0.395, 39.441)])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # low senaryosu boş: beklenen uyarı
        res = {sev: _by_seg(build_flood_scenario(city, ext, sev)).get("BC") for sev in ("low", "medium", "high")}
    assert res["low"] is None
    assert res["medium"][0]["status"] == "slow"
    m = res["medium"][0]["multiplier"]
    assert 1.7 < m < 1.9  # 1 + 2f, f ~ 0.4
    assert res["high"][0]["status"] == "closed"
    with pytest.raises(ContractError, match="severity"):
        build_flood_scenario(city, ext, "extreme")


def test_bridge_or_tunnel_never_closed(city, tmp_path):
    for k in ("0",):
        city.drive.edges["B", "C", k]["bridge"] = "yes"
        city.drive.edges["C", "B", k]["bridge"] = "yes"
    ext = _extent(tmp_path, [box(-0.401, 39.439, -0.389, 39.441)])  # BC tamamen
    sc = build_flood_scenario(city, ext, "high")
    bc = _by_seg(sc)["BC"]
    assert {e["status"] for e in bc} == {"slow"} and {e["reason"] for e in bc} == {"bridge_or_tunnel_uncertain"}
    assert sc["summary"]["segments_bridge_or_tunnel_uncertain"] == 1
    assert any("bridge/tunnel" in a for a in sc["assumptions"])


def test_reopen_cost_by_affected_km(city, tmp_path):
    # tiny_city length_m=1000 her edge; tam kaplanan segment: ceil(1.0 km) = 1; özel tablo ile 3
    ext = _extent(tmp_path, [box(-0.401, 39.439, -0.389, 39.441)])
    sc = build_flood_scenario(city, ext, "high", reopen_cost={"min_units": 1.0, "units_per_km": 2.5})
    assert {e["reopen_cost_units"] for e in _by_seg(sc)["BC"]} == {3.0}


def test_deterministic_and_graph_unchanged(city, tmp_path):
    ext = _extent(tmp_path, [box(-0.399, 39.439, -0.385, 39.452)])
    before = sorted((u, v, k, tuple(sorted(d.items()))) for u, v, k, d in city.drive.edges(keys=True, data=True))
    a = build_flood_scenario(city, ext, "medium", seed=42)
    b = build_flood_scenario(city, ext, "medium", seed=42)
    assert dumps_strict(a) == dumps_strict(b)
    after = sorted((u, v, k, tuple(sorted(d.items()))) for u, v, k, d in city.drive.edges(keys=True, data=True))
    assert before == after
    assert a["kind"] == "SCENARIO" and a["network"] == "drive" and a["seed"] == 42
    assert a["source_refs"][0]["kind"] == "SYNTHETIC"
    json.loads(dumps_strict(a))  # NaN/Infinity yok


def test_extent_without_kind_rejected(city, tmp_path):
    p = tmp_path / "x.geojson"
    p.write_text(json.dumps({"type": "FeatureCollection", "features": []}))
    with pytest.raises(ContractError, match="kind"):
        build_flood_scenario(city, p)


# --- CEMS ZIP okuma (sentetik ZIP, gerçek ürün değil) ----------------------- #
def _cems_zip(tmp_path, polys, crs="EPSG:4326", traversal=False):
    shp_dir = tmp_path / "shp"
    shp_dir.mkdir()
    g = gpd.GeoDataFrame({"notation": ["Flooded area"] * len(polys),
                          "event_type": ["5-Flood"] * len(polys)}, geometry=polys, crs=crs)
    g.to_file(shp_dir / "EMSR773_AOI30_GRA_PRODUCT_observedEventA_r1_v1.shp")
    src = gpd.GeoDataFrame({"src_date": ["2024-10-30T17:50:00"]}, geometry=[box(-0.5, 39.3, -0.3, 39.5)], crs=crs)
    src.to_file(shp_dir / "EMSR773_AOI30_GRA_PRODUCT_imageFootprintA_r1_v1.shp")
    z = tmp_path / "cems.zip"
    with zipfile.ZipFile(z, "w") as zf:
        for f in sorted(shp_dir.iterdir()):
            zf.write(f, f"EMSR773_AOI30_GRA_PRODUCT_v1/{f.name}")
        if traversal:
            zf.writestr("../evil.txt", "x")
    return z


def test_read_observed_event_layers_meta_and_overlap(tmp_path):
    z = _cems_zip(tmp_path, [box(-0.42, 39.42, -0.40, 39.44), box(-0.30, 39.30, -0.29, 39.31)])
    assert any("observedEventA" in n for n in fl.list_layers(z))
    gdf, meta = fl.read_observed_event(z, tmp_path / "ex")
    assert len(gdf) == 2 and gdf.crs.to_string() == "EPSG:25830"
    assert meta["values_notation"] == ["Flooded area"]
    assert fl.guess_valid_time(meta) == "2024-10-30T17:50:00Z"
    core_m = to_metric(box(-0.46, 39.39, -0.34, 39.48))
    ov = fl.aoi_overlap(gdf, core_m)
    assert 0 < ov["ratio_of_flood"] < 1 and 0 < ov["ratio_of_aoi"] < 1
    assert ov["intersection_m2"] == pytest.approx(gdf.geometry.iloc[0].area, rel=1e-6)


def test_missing_layer_and_unsafe_zip_rejected(tmp_path):
    z = tmp_path / "e.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("readme.txt", "x")
    with pytest.raises(ContractError, match="observedEvent"):
        fl.read_observed_event(z, tmp_path / "ex")
    bad = _cems_zip(tmp_path, [box(-0.42, 39.42, -0.40, 39.44)], traversal=True)
    # güvensiz üye katman değil, çıkarılmaz; yine de okumalı ve dışarı yazmamalı
    fl.read_observed_event(bad, tmp_path / "ex2")
    assert not (tmp_path / "evil.txt").exists()


def test_synthetic_polygon_inside_core_and_labelled(tmp_path, city):
    core_m = to_metric(box(-0.46, 39.39, -0.34, 39.48))
    poly = fl.synthetic_flood_polygon(core_m)
    assert isinstance(poly, Polygon) and core_m.buffer(1).contains(poly) and poly.area > 0
    assert fl.synthetic_flood_polygon(core_m).equals(poly)
    p = fl.write_extent_geojson([poly], tmp_path / "s.geojson", {"kind": "SYNTHETIC", "source_id": "s"})
    _, meta = fl.read_extent_geojson(p)
    assert meta["kind"] == "SYNTHETIC"
