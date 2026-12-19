"""Şehir paketi okuma/yazma (sahibi: kişi 1).

Standart import:  from resilience.sources.city import load_city

Paket dizini (data/processed/<city_id>/ veya data/fixtures/tiny_city/):
  manifest.json, core.geojson, drive.graphml, walk.graphml,
  demand.geojson, facilities.geojson, hazards/flood/<scenario_id>.json
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import networkx as nx
import yaml

from resilience.schema import (
    CityBundle,
    ContractError,
    DemandCell,
    Facility,
    FloodScenario,
    Manifest,
    read_json,
    validate_city,
    validate_flood,
    write_json,
)

_FLOAT_NODE_ATTRS = ("x", "y")
_FLOAT_EDGE_ATTRS = ("length_m", "travel_time_s")


# --------------------------------------------------------------------------- #
# GraphML
# --------------------------------------------------------------------------- #
GRAPH_CACHE_ENV = "RESILIENCE_GRAPH_CACHE"   # "0" kapatır
GRAPH_CACHE_MIN_BYTES = 2_000_000
GRAPH_CACHE_DIR = Path(__file__).resolve().parents[2] / "data" / "cache" / "graphs"


def _graph_cache_path(path: Path) -> Path | None:
    """data/cache/graphs/<ad>-<boyut>-<mtime>.pkl; yalnız büyük dosyalarda ve env kapalı değilse."""
    import os
    if os.environ.get(GRAPH_CACHE_ENV, "1") == "0":
        return None
    st = path.stat()
    if st.st_size < GRAPH_CACHE_MIN_BYTES:
        return None
    key = f"{path.parent.name}-{path.stem}-{st.st_size}-{int(st.st_mtime)}"
    return GRAPH_CACHE_DIR / f"{key}.pkl"


def read_graphml(path: str | Path) -> nx.MultiDiGraph:
    """GraphML'i yönlü MultiDiGraph olarak okur; ID/key string, sayısal alanlar float.

    OSMnx'in save_graphml çıktısı tüm alanları string yazar; burada sözleşme
    alanları normalize edilir. Büyük dosyalar için normalize edilmiş graf
    data/cache/graphs/ altında pickle olarak önbelleğe alınır (dosya boyutu +
    değişiklik zamanı anahtarlı; yalnız bu programın yazdığı dosya okunur).
    """
    import pickle
    path = Path(path)
    cache = _graph_cache_path(path)
    if cache is not None and cache.exists():
        with cache.open("rb") as stream:
            return pickle.load(stream)
    G = _read_graphml_uncached(path)
    if cache is not None:
        cache.parent.mkdir(parents=True, exist_ok=True)
        tmp = cache.with_suffix(".tmp")
        with tmp.open("wb") as stream:
            pickle.dump(G, stream, protocol=pickle.HIGHEST_PROTOCOL)
        tmp.replace(cache)
    return G


def _read_graphml_uncached(path: Path) -> nx.MultiDiGraph:
    G = nx.read_graphml(path, node_type=str, edge_key_type=str, force_multigraph=True)
    if not G.is_directed():
        raise ContractError(f"{path}: yönlü graf bekleniyor")
    for _, d in G.nodes(data=True):
        for a in _FLOAT_NODE_ATTRS:
            if a in d:
                d[a] = float(d[a])
    for _, _, d in G.edges(data=True):
        for a in _FLOAT_EDGE_ATTRS:
            if a in d:
                d[a] = float(d[a])
        if "physical_segment_id" in d:
            d["physical_segment_id"] = str(d["physical_segment_id"])
    return G


def write_graphml(G: nx.MultiDiGraph, path: str | Path) -> None:
    """Sözleşme alanlarıyla GraphML yazar. None değerler atlanır (GraphML null desteklemez)."""
    H = nx.MultiDiGraph()
    H.graph.update({k: v for k, v in G.graph.items() if v is not None and not isinstance(v, (dict, list))})
    for n, d in G.nodes(data=True):
        H.add_node(str(n), **{k: v for k, v in d.items() if v is not None})
    for u, v, k, d in G.edges(keys=True, data=True):
        H.add_edge(str(u), str(v), key=str(k), **{a: b for a, b in d.items() if b is not None})
    nx.write_graphml(H, path)


# --------------------------------------------------------------------------- #
# GeoJSON <-> nesneler
# --------------------------------------------------------------------------- #
def _point(lon: float, lat: float) -> dict[str, Any]:
    return {"type": "Point", "coordinates": [lon, lat]}


def _features(path: Path) -> list[dict[str, Any]]:
    fc = read_json(path)
    if fc.get("type") != "FeatureCollection":
        raise ContractError(f"{path.name}: FeatureCollection bekleniyor")
    return fc["features"]


def demand_to_geojson(cells: list[DemandCell]) -> dict[str, Any]:
    feats = []
    for c in cells:
        props = {
            "cell_id": c.cell_id, "pop_est": c.pop_est, "in_core": c.in_core,
            "drive_node_id": c.drive_node_id, "walk_node_id": c.walk_node_id,
            "snap_status": c.snap_status, "snap_distance_m": c.snap_distance_m,
        }
        feats.append({"type": "Feature", "geometry": _point(c.lon, c.lat), "properties": props})
    return {"type": "FeatureCollection", "features": feats}


def demand_from_geojson(path: Path) -> list[DemandCell]:
    out = []
    for i, f in enumerate(_features(path)):
        p, g = f["properties"], f["geometry"]
        if g is None or g.get("type") != "Point":
            raise ContractError(f"demand.geojson feature {i}: Point geometri gerekli")
        try:
            out.append(DemandCell(
                cell_id=str(p["cell_id"]), pop_est=p["pop_est"],
                lon=g["coordinates"][0], lat=g["coordinates"][1],
                in_core=p["in_core"],
                drive_node_id=_opt_id(p.get("drive_node_id")),
                walk_node_id=_opt_id(p.get("walk_node_id")),
                snap_status=dict(p.get("snap_status") or {}),
                snap_distance_m=dict(p.get("snap_distance_m") or {}),
            ))
        except KeyError as exc:
            raise ContractError(f"demand.geojson feature {i}: eksik alan {exc}") from None
    return out


def facilities_to_geojson(facs: list[Facility]) -> dict[str, Any]:
    feats = []
    for f in facs:
        props = {
            "facility_id": f.facility_id, "type": f.type, "name": f.name,
            "drive_node_id": f.drive_node_id, "walk_node_id": f.walk_node_id,
            "availability": f.availability, "capacity": f.capacity,
            "cost_units": f.cost_units, "source": f.source,
        }
        feats.append({"type": "Feature", "geometry": _point(f.lon, f.lat), "properties": props})
    return {"type": "FeatureCollection", "features": feats}


def facilities_from_geojson(path: Path) -> list[Facility]:
    out = []
    for i, f in enumerate(_features(path)):
        p, g = f["properties"], f["geometry"]
        if g is None or g.get("type") != "Point":
            raise ContractError(f"facilities.geojson feature {i}: Point geometri gerekli")
        try:
            out.append(Facility(
                facility_id=str(p["facility_id"]), type=p["type"],
                lon=g["coordinates"][0], lat=g["coordinates"][1],
                drive_node_id=_opt_id(p.get("drive_node_id")),
                walk_node_id=_opt_id(p.get("walk_node_id")),
                availability=p["availability"], capacity=p.get("capacity"),
                cost_units=p.get("cost_units"), source=str(p["source"]), name=p.get("name"),
            ))
        except KeyError as exc:
            raise ContractError(f"facilities.geojson feature {i}: eksik alan {exc}") from None
    return out


def _opt_id(x: Any) -> str | None:
    return None if x is None else str(x)


# --------------------------------------------------------------------------- #
# Yükleyiciler
# --------------------------------------------------------------------------- #
def load_config(path: str | Path) -> dict[str, Any]:
    """configs/<city>.yaml okur. Göreli yollar repo köküne göre çözülür (cwd'den bağımsız).

    Dönen dict'e `_root` (repo kökü) ve `_config_path` eklenir; `paths.*` mutlak yola çevrilir.
    """
    p = Path(path)
    if not p.is_file():
        raise ContractError(f"config bulunamadı: {p}")
    cfg = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    if "city_id" not in cfg:
        raise ContractError(f"{p}: config içinde city_id yok")
    # configs/x.yaml -> repo kökü bir üst dizin; aksi halde config'in kendi dizini.
    root = p.resolve().parent
    if root.name == "configs":
        root = root.parent
    paths = dict(cfg.get("paths") or {})
    paths.setdefault("processed_dir", f"data/processed/{cfg['city_id']}")
    for k, v in list(paths.items()):
        if v is not None and not Path(v).is_absolute():
            paths[k] = str(root / v)
    cfg["paths"] = paths
    cfg["_root"] = str(root)
    cfg["_config_path"] = str(p.resolve())
    return cfg


def resolve_city_dir(path: str | Path) -> Path:
    """Paket dizinini veya configs/<city>.yaml dosyasını paket dizinine çevirir."""
    p = Path(path)
    if p.suffix in (".yaml", ".yml"):
        p = Path(load_config(p)["paths"]["processed_dir"])
    if not p.is_dir():
        raise ContractError(
            f"şehir paketi bulunamadı: {p}. Önce `python scripts/build_city.py --city <config>` çalıştırın"
            " ya da fixture için data/fixtures/tiny_city kullanın.")
    return p


OFFICIAL_FACILITY_TYPES = ("hospital", "cooling_existing", "cooling_candidate",
                           "water_point_existing", "water_point_candidate")


def load_point_facilities(path: str | Path, city: CityBundle, *, allowed: tuple[str, ...], default_type: str,
                          metric_crs: str = "EPSG:3857", snap_max_m: float = 300.0,
                          label: str = "facilities") -> list[Facility]:
    """Point GeoJSON -> snapped Facility records. Properties: facility_id, type, name,
    availability, capacity, cost_units, source."""
    from resilience.geo.preprocess import snap_facilities

    out = []
    for i, feature in enumerate(read_json(path).get("features", [])):
        props = feature.get("properties") or {}
        geometry = feature.get("geometry") or {}
        if geometry.get("type") != "Point":
            raise ValueError(f"{label} feature {i}: Point geometry required")
        ftype = props.get("type", default_type)
        if ftype not in allowed:
            raise ValueError(f"{label} feature {i}: invalid type {ftype!r} (allowed: {', '.join(allowed)})")
        lon, lat = map(float, geometry["coordinates"][:2])
        out.append(Facility(str(props.get("facility_id") or f"{label}{i + 1}"), ftype, lon, lat, None, None,
                            props.get("availability", "unknown" if ftype.endswith("candidate") else "assumed"),
                            props.get("capacity"), props.get("cost_units"), str(props.get("source", "user")),
                            props.get("name")))
    if out:
        snap_facilities(out, {"drive": city.drive, "walk": city.walk},
                        {"drive": snap_max_m * 2, "walk": snap_max_m}, metric_crs)
    return out


def merge_official_facilities(city: CityBundle, path: str | Path, metric_crs: str = "EPSG:3857",
                              dedup_m: float = 50.0) -> CityBundle:
    """Add official facilities; public hospitals also replace nearby OSM duplicates."""
    from dataclasses import replace
    from shapely.geometry import Point
    from resilience.geo.preprocess import to_metric

    official = load_point_facilities(path, city, allowed=OFFICIAL_FACILITY_TYPES, default_type="cooling_existing",
                                     metric_crs=metric_crs, label="official_")
    ids = {f.facility_id for f in official}
    official_hospitals = [f for f in official if f.type == "hospital"]
    official_xy = [to_metric(Point(f.lon, f.lat), metric_crs) for f in official_hospitals]
    keep = []
    for facility in city.facilities:
        if facility.facility_id in ids:
            continue
        if facility.type == "hospital" and official_hospitals:
            p = to_metric(Point(facility.lon, facility.lat), metric_crs)
            if min(p.distance(q) for q in official_xy) <= float(dedup_m):
                continue
        keep.append(facility)
    return replace(city, facilities=keep + official)


def merge_water_points(city: CityBundle, path: str | Path, metric_crs: str = "EPSG:3857",
                       snap_max_m: float = 300.0) -> CityBundle:
    """Adds data/inputs/<city>/water_points.geojson to the bundle so plans and web export
    share the exact same facility IDs and geometries (e.g. mns_wp01 Ulupark)."""
    from dataclasses import replace
    pts = load_point_facilities(path, city, allowed=("water_point_candidate", "water_point_existing"),
                                default_type="water_point_candidate", metric_crs=metric_crs,
                                snap_max_m=snap_max_m, label="wp")
    ids = {f.facility_id for f in pts}
    return replace(city, facilities=[f for f in city.facilities if f.facility_id not in ids] + pts)


def load_city(path: str | Path, validate: bool = True) -> CityBundle:
    """Şehir paketini yükler ve (varsayılan) sözleşmeye göre doğrular.

    Config ile çağrılırsa ve inputs dizininde official_facilities.geojson veya
    water_points.geojson varsa resmî/manuel tesisler pakete eklenir."""
    root = resolve_city_dir(path)
    need = ["manifest.json", "core.geojson", "drive.graphml", "walk.graphml",
            "demand.geojson", "facilities.geojson"]
    missing = [n for n in need if not (root / n).exists()]
    if missing:
        raise ContractError(f"{root}: eksik dosya(lar): {missing}")
    city = CityBundle(
        manifest=Manifest.from_dict(read_json(root / "manifest.json")),
        drive=read_graphml(root / "drive.graphml"),
        walk=read_graphml(root / "walk.graphml"),
        demand=demand_from_geojson(root / "demand.geojson"),
        facilities=facilities_from_geojson(root / "facilities.geojson"),
        core=read_json(root / "core.geojson"),
        root=root,
    )
    if Path(path).suffix in (".yaml", ".yml"):
        cfg = load_config(path)
        inp = Path(cfg["paths"].get("inputs_dir") or Path(cfg["_root"]) / "data" / "inputs" / cfg["city_id"])
        mcrs = cfg.get("metric_crs", "EPSG:3857")
        dedup_m = float((cfg.get("facilities") or {}).get("dedup_m", 50.0))
        # Belgeli-only / osm_proxy akışında build, doğrulanan kayıtları pakete yazar;
        # eski toleranslı yükleyiciye tekrar sokulmaz.
        if ((inp / "official_facilities.geojson").exists()
                and not (cfg.get("facilities", {}).get("official_only") or cfg.get("facilities", {}).get("osm_proxy"))):
            city = merge_official_facilities(city, inp / "official_facilities.geojson", mcrs, dedup_m)
        if (inp / "water_points.geojson").exists():
            city = merge_water_points(city, inp / "water_points.geojson", mcrs)
    if validate:
        validate_city(city)
    return city


def flood_scenario_paths(city: CityBundle) -> list[Path]:
    if city.root is None:
        return []
    return sorted((city.root / "hazards" / "flood").glob("*.json"))


def load_flood_scenario(path: str | Path, city: CityBundle | None = None,
                        validate: bool = True) -> FloodScenario:
    """Sel senaryosu JSON'unu okur; city verilirse edge'leri grafa karşı doğrular."""
    sc = FloodScenario.from_dict(read_json(path))
    if validate:
        validate_flood(sc, city)
    return sc


def save_city(city: CityBundle, root: str | Path) -> Path:
    """CityBundle'ı sözleşme dosya düzeninde yazar (manifest hariç sha256 hesabı çağırana ait)."""
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    write_graphml(city.drive, root / "drive.graphml")
    write_graphml(city.walk, root / "walk.graphml")
    write_json(demand_to_geojson(city.demand), root / "demand.geojson")
    write_json(facilities_to_geojson(city.facilities), root / "facilities.geojson")
    write_json(city.core, root / "core.geojson")
    write_json(city.manifest.to_dict(), root / "manifest.json")
    return root
