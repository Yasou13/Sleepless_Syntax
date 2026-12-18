"""Ortak test ayarları ve offline sentetik girdiler (kişi 1).

Ağ gerektiren testler @pytest.mark.network ile işaretlenir ve --run-network verilmezse atlanır.
Buradaki OSM XML / raster / poligon girdileri SYNTHETIC'tir; gerçek València verisi değildir.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest


def pytest_addoption(parser):
    parser.addoption("--run-network", action="store_true", default=False,
                     help="ağ gerektiren (@pytest.mark.network) testleri de çalıştır")


def pytest_configure(config):
    config.addinivalue_line("markers", "network: ağ erişimi gerektirir (varsayılan atlanır)")


def pytest_collection_modifyitems(config, items):
    if config.getoption("--run-network"):
        return
    skip = pytest.mark.skip(reason="ağ testi: --run-network ile çalıştırın")
    for item in items:
        if "network" in item.keywords:
            item.add_marker(skip)


# --------------------------------------------------------------------------- #
# Sentetik OSM XML (core içinde, ~(-0.40, 39.44) çevresi)
# --------------------------------------------------------------------------- #
# Düğümler: 1-2-3 doğu-batı caddesi; 2-4-3 ve 2-5-3 aynı uçlar arasında iki ayrı yol
# (paralel ama farklı geometri/osmid); 3-6 köprü; 1-7 tek yön primary; 7-8 yaya yolu.
OSM_NODES = {
    1: (-0.4100, 39.4400), 2: (-0.4050, 39.4400), 3: (-0.4000, 39.4400),
    4: (-0.4025, 39.4410), 5: (-0.4025, 39.4390), 6: (-0.3950, 39.4400),
    7: (-0.4100, 39.4450), 8: (-0.4050, 39.4450),
    # POI düğümleri (yol ağına bağlı değil)
    101: (-0.4031, 39.4421), 102: (-0.4029, 39.4423), 103: (-0.4027, 39.4421), 104: (-0.4029, 39.4419),
    105: (-0.4030, 39.4422),  # aynı isimli hastane düğümü (poligonun ~10 m yakını)
    106: (-0.4060, 39.4380),  # kütüphane
    107: (-0.3980, 39.4430),  # belediye binası
    108: (-0.4200, 39.4500),  # isimsiz başka hastane
}
OSM_WAYS = [
    (1001, [1, 2, 3], {"highway": "residential", "name": "Carrer A"}),
    (1002, [2, 4, 3], {"highway": "residential", "name": "Carrer Nord"}),
    (1003, [2, 5, 3], {"highway": "residential", "name": "Carrer Sud"}),
    (1004, [3, 6], {"highway": "secondary", "bridge": "yes", "name": "Pont"}),
    (1005, [1, 7], {"highway": "primary", "oneway": "yes", "maxspeed": "50"}),
    (1006, [7, 8], {"highway": "footway"}),
    (2001, [101, 102, 103, 104, 101], {"amenity": "hospital", "name": "Hospital Test", "building": "yes"}),
]
OSM_POI_NODES = {
    105: {"amenity": "hospital", "name": "Hospital Test"},
    106: {"amenity": "library", "name": "Biblioteca"},
    107: {"amenity": "townhall", "name": "Ajuntament"},
    108: {"healthcare": "hospital"},
}


def write_osm_xml(path: Path) -> Path:
    lines = ['<?xml version="1.0" encoding="UTF-8"?>', '<osm version="0.6" generator="test">']
    for nid, (lon, lat) in OSM_NODES.items():
        tags = OSM_POI_NODES.get(nid)
        if tags:
            lines.append(f'  <node id="{nid}" lat="{lat}" lon="{lon}" version="1">')
            lines += [f'    <tag k="{k}" v="{v}"/>' for k, v in tags.items()]
            lines.append("  </node>")
        else:
            lines.append(f'  <node id="{nid}" lat="{lat}" lon="{lon}" version="1"/>')
    for wid, nds, tags in OSM_WAYS:
        lines.append(f'  <way id="{wid}" version="1">')
        lines += [f'    <nd ref="{n}"/>' for n in nds]
        lines += [f'    <tag k="{k}" v="{v}"/>' for k, v in tags.items()]
        lines.append("  </way>")
    lines.append("</osm>")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


@pytest.fixture()
def osm_xml(tmp_path) -> Path:
    return write_osm_xml(tmp_path / "test.osm")


@pytest.fixture()
def raw_graph(osm_xml):
    """Yol ağı (yaya yolu dahil) — OSMnx'in gerçek XML okuyucusuyla, offline."""
    import networkx as nx
    import osmnx as ox
    G = ox.graph_from_xml(osm_xml, simplify=True, retain_all=True)
    G.remove_nodes_from(list(nx.isolates(G)))  # XML'deki POI düğümleri (Overpass graf sorgusu getirmez)
    return G


# --------------------------------------------------------------------------- #
# Sentetik raster
# --------------------------------------------------------------------------- #
def write_raster(path: Path, data: np.ndarray, *, west: float, north: float, res: float,
                 crs: str = "EPSG:4326", nodata: float | None = -99999.0) -> Path:
    import rasterio
    from rasterio.transform import from_origin
    with rasterio.open(path, "w", driver="GTiff", height=data.shape[0], width=data.shape[1], count=1,
                       dtype="float32", crs=crs, transform=from_origin(west, north, res, res),
                       nodata=nodata) as dst:
        dst.write(data.astype("float32"), 1)
    return path


# --------------------------------------------------------------------------- #
# Uçtan uca build için sentetik ham dizin + config
# --------------------------------------------------------------------------- #
ROOT = Path(__file__).resolve().parents[1]
SMALL_CORE = [-0.412, 39.437, -0.396, 39.447]


def make_raw_city(tmp_path: Path, *, with_pois: bool = True) -> Path:
    """tmp_path altında raw/ (raster, OSMnx ham graflar, POI) ve config.yaml üretir; config yolunu döner."""
    import networkx as nx
    import osmnx as ox
    import yaml

    from resilience.sources import osm

    raw = tmp_path / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    cfg = yaml.safe_load((ROOT / "configs" / "valencia_south.yaml").read_text(encoding="utf-8"))
    cfg.update(city_id="synthetic_test", core_bbox=SMALL_CORE, buffer_m=500)
    cfg["paths"] = {"raw_dir": str(raw), "cache_dir": str(tmp_path / "cache"),
                    "processed_dir": str(tmp_path / "out"), "reports_dir": str(tmp_path / "reports")}
    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text(yaml.safe_dump(cfg), encoding="utf-8")

    xml = write_osm_xml(tmp_path / "test.osm")
    G = ox.graph_from_xml(xml, simplify=True, retain_all=True)
    G.remove_nodes_from(list(nx.isolates(G)))
    osm.save_raw_graph(G, raw / "osm_drive_raw.graphml")
    osm.save_raw_graph(G, raw / "osm_walk_raw.graphml")
    if with_pois:
        osm.save_pois(ox.features_from_xml(xml, tags=osm.poi_tags(cfg)), raw / "osm_pois.geojson")
    data = np.full((30, 40), 10.0)
    data[0:3, 0:3] = -99999.0  # NoData köşe
    data[10, 10] = 0.0
    write_raster(raw / "worldpop_clip.tif", data, west=-0.425, north=39.455, res=0.000833)
    return cfg_path


def load_build_module():
    import importlib.util
    spec = importlib.util.spec_from_file_location("build_city", ROOT / "scripts" / "build_city.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
