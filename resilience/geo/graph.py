"""OSMnx grafını sözleşme v2 grafına çevirme (sahibi: kişi 1).

- Düğüm ID ve edge key string; graf yönlü MultiDiGraph (paralel edge'ler korunur).
- length_m: OSMnx `length` (metre). travel_time_s: drive için OSMnx hız/süre,
  walk için sabit hız. Hepsi sonlu ve >= 0, değilse hata.
- physical_segment_id: aynı yolun iki yönünü gruplar, paralel ama farklı yolları ayırır.
"""
from __future__ import annotations

import hashlib
import math
from typing import Any

import networkx as nx

from resilience.schema import ContractError

# Edge'de string olarak tutulan OSM alanları (sel adaptörü bridge/tunnel kullanır).
EDGE_TEXT_ATTRS = ("osmid", "highway", "name", "bridge", "tunnel", "oneway", "maxspeed", "ref")


def _norm_text(val: Any) -> str | None:
    """Liste/set -> sıralı ';' birleşimi; skaler -> str; boş/NaN -> None."""
    if val is None:
        return None
    if isinstance(val, float) and math.isnan(val):
        return None
    if isinstance(val, (list, tuple, set)):
        items = sorted({str(v) for v in val if v is not None})
        return ";".join(items) if items else None
    if isinstance(val, bool):
        return "yes" if val else "no"
    return str(val)


def _coords(G: nx.MultiDiGraph, u: Any, v: Any, data: dict[str, Any]) -> list[tuple[float, float]]:
    geom = data.get("geometry")
    if geom is not None and hasattr(geom, "coords"):
        return [(float(x), float(y)) for x, y in geom.coords]
    return [(float(G.nodes[u]["x"]), float(G.nodes[u]["y"])),
            (float(G.nodes[v]["x"]), float(G.nodes[v]["y"]))]


def physical_segment_id(G: nx.MultiDiGraph, u: Any, v: Any, data: dict[str, Any]) -> str:
    """f"{osmid}:{min(u,v)}-{max(u,v)}:{geomhash}".

    Geometri, uç düğümlerden küçük ID'li olandan başlayacak şekilde yönlendirilip 7 ondalığa
    yuvarlanır ve sha1'in ilk 8 hanesi alınır. Böylece bir yolun iki yönü (aynı osmid, ters
    geometri) aynı ID'yi alır; aynı (u,v) arasında farklı osmid veya farklı geometriye sahip
    paralel yollar farklı ID alır.
    """
    su, sv = str(u), str(v)
    pts = _coords(G, u, v, data)
    if su > sv or (su == sv and pts[::-1] < pts):  # döngüde yönden bağımsız kanonik sıra
        pts = pts[::-1]
    a, b = (su, sv) if su <= sv else (sv, su)
    osm = _norm_text(data.get("osmid")) or "na"
    gtxt = ";".join(f"{x:.7f},{y:.7f}" for x, y in pts)
    h = hashlib.sha1(gtxt.encode()).hexdigest()[:8]
    return f"{osm.replace(';', '+')}:{a}-{b}:{h}"


def prepare_graph(G: nx.MultiDiGraph, network: str, cfg: dict[str, Any] | None = None,
                  *, city_id: str | None = None, keep_geometry: bool = True) -> nx.MultiDiGraph:
    """OSMnx grafını sözleşme grafına çevirir; yeni graf döner (girdi değişmez).

    Drive: OSMnx add_edge_speeds (maxspeed > cfg tablo > fallback) + add_edge_travel_times.
    Walk: travel_time_s = length_m / (walk_kph / 3.6).
    """
    import osmnx as ox

    cfg = cfg or {}
    speeds = cfg.get("speeds", {})
    if not isinstance(G, nx.MultiDiGraph) or not G.is_directed():
        raise ContractError("prepare_graph: yönlü MultiDiGraph bekleniyor")
    G = G.copy()
    if network == "drive":
        table = {k: float(v) for k, v in (speeds.get("drive_kph") or {}).items()}
        fallback = float(speeds.get("drive_fallback_kph", 30.0))
        if G.number_of_edges():
            G = ox.add_edge_speeds(G, hwy_speeds=table or None, fallback=fallback)
            G = ox.add_edge_travel_times(G)
        assumption = (f"drive: maxspeed etiketi > highway tablosu {table} > fallback {fallback} km/h "
                      "(OSMnx add_edge_speeds/add_edge_travel_times)")
    elif network == "walk":
        kph = float(speeds.get("walk_kph", 4.5))
        for _, _, d in G.edges(data=True):
            d["speed_kph"] = kph
            d["travel_time"] = float(d.get("length", math.nan)) / (kph / 3.6)
        assumption = f"walk: sabit {kph} km/h"
    else:
        raise ContractError(f"bilinmeyen network: {network!r}")

    # Hiç edge'i olmayan düğümler rota taşımaz; snap'te tuzak olmasın diye atılır.
    isolates = [n for n in G.nodes if G.degree(n) == 0]
    G.remove_nodes_from(isolates)

    H = nx.MultiDiGraph()
    H.graph.update({
        "isolated_nodes_dropped": len(isolates),
        "city_id": city_id or cfg.get("city_id"), "network_type": network, "crs": "EPSG:4326",
        "kind": "OBSERVED", "source": "OpenStreetMap via OSMnx (ODbL, © OpenStreetMap contributors)",
        "speed_assumption": assumption,
        "segment_id_rule": "osmid:min(u,v)-max(u,v):sha1(oriented geometry)[:8]",
    })
    for n, d in G.nodes(data=True):
        x, y = d.get("x"), d.get("y")
        if not (isinstance(x, (int, float)) and isinstance(y, (int, float))
                and math.isfinite(x) and math.isfinite(y)):
            raise ContractError(f"{network}: düğüm {n} koordinatı geçersiz")
        H.add_node(str(n), x=float(x), y=float(y))
    for u, v, k, d in G.edges(keys=True, data=True):
        length = float(d.get("length", math.nan))
        tt = float(d.get("travel_time", math.nan))
        if not (math.isfinite(length) and length >= 0 and math.isfinite(tt) and tt >= 0):
            raise ContractError(f"{network}: edge ({u},{v},{k}) length={length} travel_time={tt} geçersiz")
        attrs: dict[str, Any] = {
            "length_m": round(length, 3),
            "travel_time_s": round(tt, 3),
            "physical_segment_id": physical_segment_id(G, u, v, d),
        }
        if network == "drive" and d.get("speed_kph") is not None:
            attrs["speed_kph"] = round(float(d["speed_kph"]), 3)
        for a in EDGE_TEXT_ATTRS:
            t = _norm_text(d.get(a))
            if t is not None:
                attrs[a] = t
        if keep_geometry and d.get("geometry") is not None:
            attrs["geometry"] = d["geometry"].wkt
        H.add_edge(str(u), str(v), key=str(k), **attrs)
    return H


def graph_stats(G: nx.MultiDiGraph) -> dict[str, Any]:
    comps = list(nx.weakly_connected_components(G)) if G.number_of_nodes() else []
    largest = max((len(c) for c in comps), default=0)
    segs = {d["physical_segment_id"] for *_, d in G.edges(data=True)}
    return {
        "nodes": G.number_of_nodes(), "edges": G.number_of_edges(),
        "physical_segments": len(segs),
        "weak_components": len(comps), "largest_component_nodes": largest,
        "total_length_km": round(sum(d["length_m"] for *_, d in G.edges(data=True)) / 1000, 3),
    }
