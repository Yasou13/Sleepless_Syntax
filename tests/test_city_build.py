"""Uçtan uca build: sentetik ham veri -> paket -> load_city + validate (kişi 1). Offline."""
from __future__ import annotations

import json
import subprocess
import sys
import zipfile
from pathlib import Path

import geopandas as gpd
import pytest
from shapely.geometry import box

from tests.conftest import ROOT, load_build_module, make_raw_city
from resilience.schema import read_json
from resilience.sources.city import flood_scenario_paths, load_city, load_config, load_flood_scenario
from resilience.ui.map_data import map_layers


@pytest.fixture()
def built(tmp_path):
    cfg_path = make_raw_city(tmp_path)
    cfg = load_config(cfg_path)
    qc = load_build_module().build(cfg)
    return cfg, qc, load_city(cfg["paths"]["processed_dir"])


@pytest.mark.skipif(sys.platform != "win32", reason="Exercises the Windows memory counter path")
def test_build_memory_counter_is_available_on_windows():
    assert load_build_module()._rss_mb() > 0


def test_build_produces_valid_package(built):
    cfg, qc, city = built
    assert qc["status"] == "ok" and city.city_id == "synthetic_test"
    assert qc["steps"]["population"]["mass_conserved"]
    for net in ("drive", "walk"):
        s = city.snap_summary(net)
        assert s["total_pop"] == pytest.approx(s["snapped_pop"] + s["too_far_pop"] + s["unmapped_pop"])
        assert s["total_pop"] > 0
    assert any(not c.in_core for c in city.demand)  # buffer hücreleri var ama metrik dışı
    assert {f.type for f in city.facilities} == {"hospital", "cooling_candidate"}
    by_id = {f.facility_id: f for f in city.facilities}
    assert by_id["osm_node_105"].drive_node_id is not None
    assert by_id["osm_node_108"].drive_node_id is None  # ağdan ~1 km uzak: snap limiti dışında
    ids = {d.id: d for d in city.manifest.datasets}
    assert ids["worldpop_esp_2025_100m_constrained"].kind == "MODEL_ESTIMATE"
    assert ids["osm_osmnx_drive"].kind == "OBSERVED" and ids["osm_osmnx_drive"].sha256
    assert ids[cfg["sources"]["flood"]["id"]].status == "failed"  # ZIP yok -> dürüstçe failed
    assert all(d.license and d.status for d in city.manifest.datasets)
    rep = cfg["paths"]["reports_dir"]
    assert read_json(f"{rep}/qc_report.json")["status"] == "ok"
    assert "manifest" in read_json(f"{rep}/data_manifest.json")


def test_build_synthetic_flood_scenarios_valid(built):
    _, qc, city = built
    paths = flood_scenario_paths(city)
    assert len(paths) == 3
    for p in paths:
        sc = load_flood_scenario(p, city)
        assert sc.kind == "SCENARIO" and sc.source_refs[0]["kind"] == "SYNTHETIC"
    sc = load_flood_scenario(paths[0], city)
    layers = map_layers(city, sc)
    assert layers["flood_extent"]["metadata"]["kind"] == "SYNTHETIC"


def test_build_with_cems_zip_is_observed(tmp_path):
    cfg_path = make_raw_city(tmp_path)
    cfg = load_config(cfg_path)
    shp = tmp_path / "shp"
    shp.mkdir()
    gpd.GeoDataFrame({"notation": ["Flooded area"]}, geometry=[box(-0.406, 39.438, -0.398, 39.442)],
                     crs="EPSG:4326").to_file(shp / "X_observedEventA_r1_v1.shp")
    z = tmp_path / "raw" / "cems" / Path(cfg["sources"]["flood"]["url"]).name
    z.parent.mkdir(parents=True)
    with zipfile.ZipFile(z, "w") as zf:
        for f in shp.iterdir():
            zf.write(f, f.name)
    qc = load_build_module().build(cfg)
    fl = qc["steps"]["flood"]
    assert fl["source"] == "CEMS" and fl["overlap_core"]["ratio_of_flood"] == pytest.approx(1.0)
    city = load_city(cfg["paths"]["processed_dir"])
    sc = load_flood_scenario(flood_scenario_paths(city)[0], city)
    assert sc.source_refs[0]["kind"] == "OBSERVED"
    assert {d.id: d for d in city.manifest.datasets}[cfg["sources"]["flood"]["id"]].status == "downloaded"


def test_build_without_raw_fails_clearly_and_reports(tmp_path):
    cfg_path = make_raw_city(tmp_path)
    (tmp_path / "raw" / "worldpop_clip.tif").unlink()
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "build_city.py"), "--city", str(cfg_path)],
                       capture_output=True, text=True)
    assert r.returncode == 1 and "nüfus rasterı yok" in r.stdout
    qc = json.loads((tmp_path / "reports" / "qc_report.json").read_text())
    assert qc["status"] == "failed" and not (tmp_path / "out" / "manifest.json").exists()
