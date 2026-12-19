"""Barcelona konfigürasyon ve yaya paketi akışının ağsız testleri."""

from pathlib import Path

import pytest
import yaml

from resilience.readiness import city_readiness
from resilience.schema import read_json, write_json
from resilience.sources.city import load_city, load_config
from resilience.sources.manifest import FetchLog, sha256_file
from scripts import fetch_data, new_city
from tests.conftest import ROOT, OSM_NODES, load_build_module, make_raw_city
from tests.test_documented_facilities import feature


def test_new_city_can_preserve_missing_boundary(tmp_path):
    assert new_city.main(["--city-id", "synthetic_missing", "--name", "SYNTHETIC",
                          "--missing-aoi", "--country", "ESP", "--metric-crs", "EPSG:25831",
                          "--timezone", "Europe/Madrid"], root=tmp_path) == 0
    assert load_config(tmp_path / "configs/synthetic_missing.yaml")["core_bbox"] is None


def test_missing_barcelona_aoi_never_fetches(monkeypatch, tmp_path):
    cfg = yaml.safe_load((ROOT / "configs/barcelona_ciutat_vella.yaml").read_text(encoding="utf-8"))
    assert cfg["metric_crs"] == "EPSG:25831"
    cfg["core_bbox"] = None
    cfg.pop("core_geometry", None)
    cfg["sources"].pop("osm_boundary", None)
    cfg["source_audit"].pop("additional_sources", None)
    cfg["facilities"] = {"official_only": True}
    assert cfg["export_crs"] == "EPSG:4326" and cfg["timezone"] == "Europe/Madrid"
    cfg["paths"] = {k: str(tmp_path / k) for k in cfg["paths"]}
    config = tmp_path / "config.yaml"
    config.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    def network_call(*args, **kwargs):
        pytest.fail("Missing AOI must not call the network")
    monkeypatch.setattr(fetch_data, "fetch_population", network_call)
    monkeypatch.setattr(fetch_data, "fetch_osm", network_call)
    assert fetch_data.main(["--city", str(config), "--only", "population"]) == 1
    assert fetch_data.main(["--city", str(config), "--only", "osm"]) == 1
    assert load_build_module().main(["--city", str(config), "--no-flood"]) == 1
    report = read_json(Path(cfg["paths"]["reports_dir"]) / "data_status.json")
    manifest = read_json(Path(cfg["paths"]["reports_dir"]) / "data_manifest.json")
    assert report["status"] == manifest["status"] == "MISSING" and manifest["manifest"] is None
    assert report["real_data_status"] == manifest["real_data_status"] == "NOT MET"
    assert report["population"]["networks"]["walk"]["mapped_pop"] is None
    assert report["population"]["outside_core_pop"] is None
    for source in report["provenance"]:
        assert source["sha256"] is None and source["status"] == "failed"
        assert {"url", "version", "units", "resolution", "crs", "license", "limitations"} <= source.keys()
        if source["id"].startswith("bcn_"):
            assert source["http_status"] == 403 and "403 Forbidden" in source["reason"]
            assert source["download_status"] == "failed"
        else:
            assert source["download_status"] == "not_attempted"
    assert city_readiness(config)["modules"]["city"]["status"] == "MISSING"
    assert not Path(cfg["paths"]["processed_dir"]).exists()


@pytest.mark.parametrize("with_facilities", [False, True])
def test_walk_only_package_conserves_core_and_excludes_buffer(tmp_path, with_facilities):
    cfg_path = make_raw_city(tmp_path)
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    cfg["kind"] = "SYNTHETIC"
    cfg["source_audit"] = {"blocked_sources": []}
    cfg["graph"]["networks"] = ["walk"]
    cfg["facilities"] = {"official_only": True}
    cfg["sources"].pop("flood")
    cfg["sources"]["population"].update(kind="SYNTHETIC", id="synthetic_population",
                                         url="https://example.invalid/synthetic/population", crs="EPSG:4326")
    cfg["sources"]["osm"].update(kind="SYNTHETIC", id="synthetic_network",
                                  overpass_url="https://example.invalid/synthetic/osm")
    cfg["paths"]["inputs_dir"] = str(tmp_path / "inputs")
    cfg_path.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    features = [feature("existing", OSM_NODES[1]), feature("candidate", OSM_NODES[2], "cooling_candidate")] if with_facilities else []
    write_json({"type": "FeatureCollection", "features": features}, inputs / "official_facilities.geojson")
    raw = tmp_path / "raw"
    (raw / "osm_drive_raw.graphml").unlink()
    log = FetchLog(tmp_path / "reports/fetch_log.json")
    for sid, name, url in (("synthetic_population", "worldpop_clip.tif", cfg["sources"]["population"]["url"]),
                           ("synthetic_network_walk", "osm_walk_raw.graphml", cfg["sources"]["osm"]["overpass_url"])):
        log.add(source_id=sid, url=url, status="cached", path=raw / name)
    qc = load_build_module().build(load_config(cfg_path), with_flood=False)
    city = load_city(cfg_path)
    assert city.manifest.kind == "SYNTHETIC" and city.drive.number_of_nodes() == 0
    assert city.walk.number_of_nodes() > 0
    scope = qc["population_scope"]
    walk = scope["networks"]["walk"]
    assert walk["total_pop"] == pytest.approx(walk["mapped_pop"] + walk["unmapped_pop"])
    assert scope["outside_core_pop"] > 0
    assert scope["raster_window_total_pop"] == pytest.approx(walk["total_pop"] + scope["outside_core_pop"])
    assert city.population_summary("walk") == walk
    assert len(city.facilities) == (2 if with_facilities else 0)
    assert all(f.walk_node_id is not None for f in city.facilities)
    collection = read_json(tmp_path / "out/facilities.geojson")
    assert collection["metadata"]["kind"] == "SYNTHETIC"
    for item in collection["features"]:
        assert item["properties"]["source_date"] == "2000-01-01"
        assert item["properties"]["snap"]["walk"]["status"] == "snapped"
    status = read_json(tmp_path / "reports/data_status.json")
    assert status["population"] == scope and status["status"] == "DEGRADED"
    assert status["facilities"]["valid_rows"] == len(city.facilities)
    for record in status["provenance"]:
        assert record["sha256"] == sha256_file(raw / ("worldpop_clip.tif" if
               record["id"] == "synthetic_population" else "osm_walk_raw.graphml"))
    ready = city_readiness(cfg_path)
    assert ready["modules"]["heat"]["status"] == ("DEGRADED" if with_facilities else "MISSING")
