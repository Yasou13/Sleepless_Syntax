"""OSM yol ağı ve tesis (POI) verisi (sahibi: kişi 1).

Kaynak: OpenStreetMap via OSMnx (ODbL 1.0, © OpenStreetMap contributors). kind=OBSERVED
(topluluk haritası; eksik/eski olabilir). Ham graflar fetch adımında OSMnx GraphML olarak
data/raw/<city>/ altına yazılır; build adımı bunları sözleşme grafına çevirir.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import networkx as nx

from resilience.schema import Facility

OSM_SOURCE = "OpenStreetMap (ODbL 1.0, © OpenStreetMap contributors)"
POI_COLUMNS = ("name", "amenity", "healthcare", "building", "operator")


def configure_osmnx(cfg: dict[str, Any]) -> None:
    import osmnx as ox
    paths = cfg.get("paths", {})
    cache = Path(paths.get("cache_dir", "data/cache")) / "osmnx"
    cache.mkdir(parents=True, exist_ok=True)
    ox.settings.use_cache = True
    ox.settings.cache_folder = str(cache)
    ox.settings.log_console = False
    ox.settings.requests_timeout = int(cfg.get("http", {}).get("timeout_s", 180))
    overpass = cfg.get("sources", {}).get("osm", {}).get("overpass_url")
    if overpass:
        ox.settings.overpass_url = overpass
    if "overpass_rate_limit" in cfg.get("sources", {}).get("osm", {}):
        ox.settings.overpass_rate_limit = bool(cfg["sources"]["osm"]["overpass_rate_limit"])
    # bridge/tunnel ve ref edge'de kalsın (sel adaptörü kullanır)
    tags = list(ox.settings.useful_tags_way)
    for t in ("bridge", "tunnel", "ref", "layer"):
        if t not in tags:
            tags.append(t)
    ox.settings.useful_tags_way = tags


def fetch_raw_graph(polygon_lonlat: Any, network: str) -> nx.MultiDiGraph:
    """Overpass'tan ham OSMnx grafı (retain_all=True, simplify=True)."""
    import osmnx as ox
    return ox.graph_from_polygon(polygon_lonlat, network_type=network, simplify=True, retain_all=True)


def raw_graph_from_pbf(pbf_path: str | Path, network: str, polygon_lonlat: Any) -> nx.MultiDiGraph:
    """Fallback: Geofabrik PBF'den graf (OSMnx graph_from_pbf, `osmium` python paketi gerekir),
    sonra buffered poligona kırpılır."""
    import osmnx as ox
    G = ox.graph.graph_from_pbf(pbf_path, network_type=network, simplify=True, retain_all=True)
    return ox.truncate.truncate_graph_polygon(G, polygon_lonlat)


def save_raw_graph(G: nx.MultiDiGraph, path: str | Path) -> None:
    import osmnx as ox
    path = Path(path)
    temporary = path.with_name(path.name + ".part")
    ox.save_graphml(G, temporary)
    temporary.replace(path)


def load_raw_graph(path: str | Path) -> nx.MultiDiGraph:
    import osmnx as ox
    return ox.load_graphml(path)


def poi_tags(cfg: dict[str, Any]) -> dict[str, list[str]]:
    fcfg = cfg.get("facilities", {})
    tags: dict[str, set[str]] = {}
    for group in ("hospital_tags", "cooling_candidate_tags", "water_candidate_tags"):
        for k, vals in (fcfg.get(group) or {}).items():
            tags.setdefault(k, set()).update(vals)
    return {k: sorted(v) for k, v in tags.items()}


def fetch_pois(polygon_lonlat: Any, cfg: dict[str, Any]):
    import osmnx as ox
    return ox.features_from_polygon(polygon_lonlat, poi_tags(cfg))


def save_pois(gdf: Any, path: str | Path, *, extra_columns: tuple[str, ...] = ()) -> None:
    """POI GeoDataFrame'ini GeoJSON yazar (yalnız gerekli kolonlar, hepsi string)."""
    out = gdf.reset_index()
    keep = [c for c in ("element", "id", *POI_COLUMNS, *extra_columns) if c in out.columns]
    out = out[keep + ["geometry"]].copy()
    for c in keep:
        out[c] = out[c].map(lambda v: None if v is None or (isinstance(v, float) and math.isnan(v)) else str(v))
    out.to_file(path, driver="GeoJSON")


def fetch_cooling_proxy_pois(polygon_lonlat: Any):
    """OSM park/bahçe ve meydan kayıtları; resmî iklim sığınağı kataloğu değildir."""
    import osmnx as ox

    return ox.features_from_polygon(polygon_lonlat, {"leisure": ["park", "garden"], "place": "square"})


def load_pois(path: str | Path):
    import geopandas as gpd
    return gpd.read_file(path)


def _val(row: Any, col: str) -> str | None:
    v = row.get(col) if hasattr(row, "get") else None
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return None
    return str(v)


def facilities_from_pois(gdf: Any, cfg: dict[str, Any], metric_crs: str = "EPSG:25830"
                         ) -> tuple[list[Facility], dict[str, Any]]:
    """POI'lerden Facility listesi. Poligon -> representative_point(). Tekilleştirme:
    aynı OSM objesi bir kez; aynı tip + aynı isim (büyük/küçük harf duyarsız) + `dedup_m`
    içindeyse ID'si küçük olan tutulur. Hastane availability="assumed"; serinleme adayı
    type="cooling_candidate", hypothetical, cost_units varsayım.
    """
    import geopandas as gpd

    fcfg = cfg.get("facilities", {})
    hosp_tags = fcfg.get("hospital_tags") or {}
    cool_tags = fcfg.get("cooling_candidate_tags") or {}
    water_tags = fcfg.get("water_candidate_tags") or {}  # optional: drinking_water, school, community_centre ...
    water_cost = float(fcfg.get("water_cost_units", 1.0))
    dedup_m = float(fcfg.get("dedup_m", 50))
    cool_cost = float(fcfg.get("cooling_cost_units", 1.0))
    stats = {"input_features": 0, "unclassified": 0, "duplicate_objects": 0, "deduplicated": 0}
    if gdf is None or len(gdf) == 0:
        return [], stats
    df = gdf.reset_index() if "element" not in getattr(gdf, "columns", []) else gdf.copy()
    if df.crs is None:
        df = df.set_crs("EPSG:4326")
    df = df.to_crs("EPSG:4326")
    stats["input_features"] = int(len(df))

    rows: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for _, row in df.iterrows():
        geom = row.geometry
        if geom is None or geom.is_empty:
            continue
        ftype = None
        for k, vals in hosp_tags.items():
            if _val(row, k) in vals:
                ftype = "hospital"
        if ftype is None:
            for k, vals in cool_tags.items():
                if _val(row, k) in vals:
                    ftype = "cooling_candidate"
        water = ftype != "hospital" and any(_val(row, k) in vals for k, vals in water_tags.items())
        if ftype is None and not water:
            stats["unclassified"] += 1
            continue
        fid = f"osm_{row['element']}_{row['id']}"
        if fid in seen_ids:
            stats["duplicate_objects"] += 1
            continue
        seen_ids.add(fid)
        pt = geom if geom.geom_type == "Point" else geom.representative_point()
        if ftype is not None:
            rows.append({"facility_id": fid, "type": ftype, "name": _val(row, "name"), "geometry": pt})
        if water:  # same building can be both a cooling and a water-point candidate
            rows.append({"facility_id": f"{fid}_wp", "type": "water_point_candidate", "name": _val(row, "name"),
                         "geometry": pt})
    if not rows:
        return [], stats

    rows.sort(key=lambda r: r["facility_id"])
    pts_m = gpd.GeoSeries([r["geometry"] for r in rows], crs="EPSG:4326").to_crs(metric_crs).tolist()
    drop: set[int] = set()
    for i, ri in enumerate(rows):
        if i in drop or not ri["name"]:
            continue
        key = ri["name"].strip().casefold()
        for j in range(i + 1, len(rows)):
            rj = rows[j]
            if j in drop or rj["type"] != ri["type"] or not rj["name"]:
                continue
            if rj["name"].strip().casefold() == key and pts_m[i].distance(pts_m[j]) <= dedup_m:
                drop.add(j)
    stats["deduplicated"] = len(drop)

    facs = []
    for i, r in enumerate(rows):
        if i in drop:
            continue
        hosp = r["type"] == "hospital"
        water = r["type"] == "water_point_candidate"
        facs.append(Facility(
            facility_id=r["facility_id"], type=r["type"],
            lon=round(r["geometry"].x, 7), lat=round(r["geometry"].y, 7),
            drive_node_id=None, walk_node_id=None, availability="assumed",
            capacity=None, cost_units=None if hosp else water_cost if water else cool_cost,
            source=OSM_SOURCE + ("" if hosp else "; hypothetical water-point candidate" if water
                                 else "; hypothetical cooling candidate"),
            name=r["name"],
        ))
    stats["hospitals"] = sum(f.type == "hospital" for f in facs)
    stats["cooling_candidates"] = sum(f.type == "cooling_candidate" for f in facs)
    stats["water_candidates"] = sum(f.type == "water_point_candidate" for f in facs)
    return facs, stats
