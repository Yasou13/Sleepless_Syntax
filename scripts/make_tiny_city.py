"""Dondurulmuş sözleşme v2 fixture'ını (tiny_city, SYNTHETIC) üretir.

Kullanım:  python scripts/make_tiny_city.py [--out data/fixtures/tiny_city]

Bu gerçek València verisi DEĞİLDİR; yalnız topoloji ve kontrat testi içindir.
Değerler AGENTS rol dosyalarındaki fixture tablosuyla birebir aynıdır.
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import networkx as nx

from resilience.schema import (
    SCHEMA_VERSION, CityBundle, DatasetRecord, DemandCell, Facility, Manifest, write_json,
)
from resilience.sources.city import save_city

SPEC = {
    "city_id": "tiny_city",
    "kind": "SYNTHETIC",
    "nodes": ["A", "B", "C", "D", "E", "F"],
    "edges": [
        ["A", "B", "0", "AB", 120], ["B", "A", "0", "AB", 120],
        ["B", "C", "0", "BC", 120], ["C", "B", "0", "BC", 120],
        ["B", "C", "1", "BC_ALT", 360], ["C", "B", "1", "BC_ALT", 360],
        ["C", "D", "0", "CD", 120], ["D", "C", "0", "CD", 120],
        ["C", "E", "0", "CE", 120], ["E", "C", "0", "CE", 120],
        ["E", "F", "0", "EF", 120],
    ],
    "demand": [
        ["a", "A", 100], ["b", "B", 80], ["c", "C", 60],
        ["d", "D", 40], ["e", "E", 50], ["f", "F", 20], ["x", None, 10],
    ],
    "facilities": [
        ["H1", "D", "hospital"], ["H2", "F", "hospital"],
        ["K1", "B", "cooling_candidate"], ["K2", "E", "cooling_candidate"],
    ],
    "flood_closed_segments": ["BC", "BC_ALT", "CE"],
}
COORDS = {
    "A": (-0.41, 39.44), "B": (-0.40, 39.44), "C": (-0.39, 39.44),
    "D": (-0.38, 39.44), "E": (-0.39, 39.45), "F": (-0.38, 39.45),
}
UNMAPPED_COORD = (-0.42, 39.43)  # "x" hücresi
CORE_BBOX = [-0.43, 39.42, -0.37, 39.46]
SCENARIO_ID = "tiny_flood"
SYNTHETIC_TIME = "2000-01-01T00:00:00Z"


def build_graph(network: str) -> nx.MultiDiGraph:
    G = nx.MultiDiGraph(city_id=SPEC["city_id"], network_type=network, crs="EPSG:4326",
                        kind="SYNTHETIC", speed_assumption="fixture: travel_time_s doğrudan verildi")
    for n in SPEC["nodes"]:
        lon, lat = COORDS[n]
        G.add_node(n, x=lon, y=lat)
    for u, v, key, seg, tt in SPEC["edges"]:
        G.add_edge(u, v, key=key, length_m=1000.0, travel_time_s=float(tt), physical_segment_id=seg)
    return G


def build_city() -> CityBundle:
    demand = []
    for cid, node, pop in SPEC["demand"]:
        lon, lat = COORDS[node] if node else UNMAPPED_COORD
        status = "snapped" if node else "unmapped"
        demand.append(DemandCell(
            cell_id=cid, pop_est=float(pop), lon=lon, lat=lat, in_core=True,
            drive_node_id=node, walk_node_id=node,
            snap_status={"drive": status, "walk": status},
            snap_distance_m={"drive": 0.0 if node else None, "walk": 0.0 if node else None},
        ))
    facilities = []
    for fid, node, ftype in SPEC["facilities"]:
        lon, lat = COORDS[node]
        facilities.append(Facility(
            facility_id=fid, type=ftype, lon=lon, lat=lat,
            drive_node_id=node, walk_node_id=node, availability="assumed",
            capacity=None, cost_units=1.0 if ftype == "cooling_candidate" else None,
            source="SYNTHETIC", name=None,
        ))
    w, s, e, n = CORE_BBOX
    core = {"type": "FeatureCollection", "features": [{
        "type": "Feature", "properties": {"name": "tiny_city core", "kind": "SYNTHETIC"},
        "geometry": {"type": "Polygon", "coordinates": [[[w, s], [e, s], [e, n], [w, n], [w, s]]]},
    }]}
    manifest = Manifest(
        schema_version=SCHEMA_VERSION, city_id=SPEC["city_id"], core_bbox=CORE_BBOX,
        crs="EPSG:4326", population_year=None, datasets=[], kind="SYNTHETIC",
        buffer_m=0.0, metric_crs=None,
        notes=["Sözleşme v2 dondurulmuş fixture. Gerçek veri değildir.",
               "length_m=1000 temsili; travel_time_s fixture tablosundan."],
    )
    return CityBundle(manifest=manifest, drive=build_graph("drive"), walk=build_graph("walk"),
                      demand=demand, facilities=facilities, core=core)


def build_flood(G: nx.MultiDiGraph) -> dict:
    closed = set(SPEC["flood_closed_segments"])
    impacts = [
        {"u": u, "v": v, "key": k, "physical_segment_id": d["physical_segment_id"],
         "status": "closed", "multiplier": None, "reopen_cost_units": 1.0,
         "reason": "SYNTHETIC fixture kapanması"}
        for u, v, k, d in G.edges(keys=True, data=True) if d["physical_segment_id"] in closed
    ]
    return {
        "schema_version": SCHEMA_VERSION, "city_id": SPEC["city_id"], "scenario_id": SCENARIO_ID,
        "hazard_type": "flood", "kind": "SCENARIO", "network": "drive", "severity": None,
        "valid_time": SYNTHETIC_TIME,
        "assumptions": ["SYNTHETIC: BC, BC_ALT ve CE segmentleri her iki yönde kapalı.",
                        "Yeniden açma maliyeti fiziksel segment başına 1 birim."],
        "source_refs": [{"id": "tiny_city_fixture", "kind": "SYNTHETIC", "url": None}],
        "edge_impacts": impacts,
    }


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default="data/fixtures/tiny_city")
    args = ap.parse_args()
    out = Path(args.out)

    city = build_city()
    save_city(city, out)
    flood_dir = out / "hazards" / "flood"
    flood_dir.mkdir(parents=True, exist_ok=True)
    write_json(build_flood(city.drive), flood_dir / f"{SCENARIO_ID}.json")

    files = ["core.geojson", "drive.graphml", "walk.graphml", "demand.geojson",
             "facilities.geojson", f"hazards/flood/{SCENARIO_ID}.json"]
    city.manifest.datasets = [
        DatasetRecord(id=f, url=None, version="contract-v2", units=None, resolution=None,
                      kind="SYNTHETIC", license="CC0-1.0 (proje tarafından üretildi)",
                      sha256=sha256(out / f), status="generated",
                      limitations=["Sentetik test verisi; gerçek şehir sonucu değildir."])
        for f in files
    ]
    write_json(city.manifest.to_dict(), out / "manifest.json")
    print(f"tiny_city yazıldı: {out}")


if __name__ == "__main__":
    main()
