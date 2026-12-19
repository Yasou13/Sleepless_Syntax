"""Sel kapsamını drive yol ağı üzerinde edge etkilerine çeviren adaptör (sahibi: kişi 1).

Çıktı kind="SCENARIO"dur: gözlenen (OBSERVED) bir sel alanından türetilmiş, varsayımlara
dayalı retrospektif bir senaryo. Olay anındaki gerçek yol kapanmaları değildir.

Kurallar:
- Orijinal graf değişmez; yalnız edge_impacts listesi üretilir.
- f = edge geometrisinin (yoksa u->v düz çizgi) sel içinde kalan uzunluk oranı (metrik CRS).
- Severity eşikleri ve slow çarpanı config'ten (varsayım).
- bridge/tunnel etiketli segment kapatılmaz: slow + reason="bridge_or_tunnel_uncertain".
- Bir fiziksel segmentin tüm yön/key kayıtları aynı status/multiplier/maliyeti alır
  (segmentteki en kötü f).
"""
from __future__ import annotations

import math
import warnings
from pathlib import Path
from typing import Any

import numpy as np
import shapely
from shapely import STRtree, wkt
from shapely.geometry import LineString, Point

from resilience.geo.preprocess import DEFAULT_METRIC_CRS, transformer
from resilience.schema import (
    CRS_EXPORT, SCHEMA_VERSION, CityBundle, ContractError, FloodScenario, validate_flood,
)
from resilience.sources.flood import read_extent_geojson

DEFAULT_THRESHOLDS = {
    "low": {"slow_f_min": 0.5, "closed_f_min": None},
    "medium": {"slow_f_min": 0.2, "closed_f_min": 0.6},
    "high": {"slow_f_min": 0.0, "closed_f_min": 0.3},
}
DEFAULT_MULT = {"base": 1.0, "per_f": 2.0}
DEFAULT_COST = {"min_units": 1.0, "units_per_km": 1.0}


def _truthy_tag(val: Any) -> bool:
    if val is None:
        return False
    parts = {p.strip().lower() for p in str(val).split(";")}
    return bool(parts - {"", "no", "false", "0"})


def _edge_line_metric(G, u, v, d, tr) -> LineString:
    g = d.get("geometry")
    if isinstance(g, str) and g:
        coords = list(wkt.loads(g).coords)
    elif g is not None and hasattr(g, "coords"):
        coords = list(g.coords)
    else:
        coords = [(G.nodes[u]["x"], G.nodes[u]["y"]), (G.nodes[v]["x"], G.nodes[v]["y"])]
    xs, ys = tr.transform([c[0] for c in coords], [c[1] for c in coords])
    return LineString(list(zip(xs, ys)))


def _classify(f: float, th: dict[str, Any]) -> str:
    closed = th.get("closed_f_min")
    if closed is not None and f >= float(closed):
        return "closed"
    if f > 0 and f >= float(th.get("slow_f_min", 0.0)):
        return "slow"
    return "open"


def build_flood_scenario(city: CityBundle, hazard_file: str | Path, severity: str = "medium",
                         seed: int = 42, *, thresholds: dict[str, Any] | None = None,
                         multiplier: dict[str, float] | None = None,
                         reopen_cost: dict[str, float] | None = None,
                         metric_crs: str | None = None, scenario_id: str | None = None,
                         extent_ref: str | None = None, bridge_policy: str = "slow",
                         disable_flooded_facilities: bool = True) -> dict[str, Any]:
    """Sel kapsamı GeoJSON'undan (resilience.sources.flood.write_extent_geojson çıktısı)
    sözleşmeye uygun senaryo dict'i üretir ve validate_flood ile doğrular.

    seed kayıt içindir; hesapta rastgelelik yok (aynı girdi -> aynı JSON).

    bridge_policy: "slow" (varsayılan; köprü/tünel kapatılmaz, yavaşlar) veya "close_on_high"
    (high şiddette köprü/tünel de kapanabilir). disable_flooded_facilities: sel poligonu içinde
    kalan hastaneler ``disabled_facility_ids`` olarak senaryo boyunca devre dışı sayılır.
    """
    if bridge_policy not in ("slow", "close_on_high"):
        raise ContractError(f"bilinmeyen bridge_policy: {bridge_policy!r}")
    th_all = thresholds or DEFAULT_THRESHOLDS
    if severity not in th_all:
        raise ContractError(f"bilinmeyen severity: {severity!r} ({sorted(th_all)})")
    th = th_all[severity]
    mult = multiplier or DEFAULT_MULT
    cost = reopen_cost or DEFAULT_COST
    mcrs = metric_crs or city.manifest.metric_crs or DEFAULT_METRIC_CRS
    flood_m, meta = read_extent_geojson(hazard_file, mcrs)
    G = city.drive
    tr = transformer(CRS_EXPORT, mcrs)

    edges = sorted(G.edges(keys=True, data=True), key=lambda e: (e[0], e[1], e[2]))
    seg_f: dict[str, float] = {}
    seg_len: dict[str, float] = {}
    seg_bridge: dict[str, bool] = {}
    edge_seg = []
    lines = []
    for u, v, k, d in edges:
        seg = d["physical_segment_id"]
        edge_seg.append(seg)
        lines.append(_edge_line_metric(G, u, v, d, tr))
        seg_f.setdefault(seg, 0.0)
        seg_len[seg] = max(seg_len.get(seg, 0.0), float(d["length_m"]))
        seg_bridge[seg] = seg_bridge.get(seg, False) or _truthy_tag(d.get("bridge")) \
            or _truthy_tag(d.get("tunnel"))

    if not flood_m.is_empty and lines:
        tree = STRtree(lines)
        cand = sorted(set(tree.query(flood_m, predicate="intersects").tolist()))
        if cand:
            shapely.prepare(flood_m)
            sub = np.array([lines[i] for i in cand], dtype=object)
            inter_len = shapely.length(shapely.intersection(sub, flood_m))
            for i, il in zip(cand, inter_len.tolist()):
                L = lines[i].length
                f = min(1.0, il / L) if L > 0 else (1.0 if il > 0 else 0.0)
                seg = edge_seg[i]
                seg_f[seg] = max(seg_f[seg], f)

    seg_status: dict[str, tuple[str, float | None, float, str]] = {}
    counts = {"slow": 0, "closed": 0, "bridge_or_tunnel_uncertain": 0}
    for seg, f in seg_f.items():
        status = _classify(f, th)
        if status == "open":
            continue
        reason = f"flood overlap f={f:.3f} ({severity})"
        if seg_bridge[seg] and not (bridge_policy == "close_on_high" and severity == "high"):
            status, reason = "slow", "bridge_or_tunnel_uncertain"
            counts["bridge_or_tunnel_uncertain"] += 1
        m = None if status == "closed" else round(float(mult["base"]) + float(mult["per_f"]) * f, 4)
        affected_km = f * seg_len[seg] / 1000.0
        c = max(float(cost["min_units"]), float(math.ceil(affected_km * float(cost["units_per_km"]))))
        seg_status[seg] = (status, m, c, reason)
        counts[status] += 1

    impacts = []
    for (u, v, k, d), seg in zip(edges, edge_seg):
        if seg in seg_status:
            status, m, c, reason = seg_status[seg]
            impacts.append({"u": u, "v": v, "key": k, "physical_segment_id": seg, "status": status,
                            "multiplier": m, "reopen_cost_units": c, "reason": reason})

    disabled: list[str] = []
    if disable_flooded_facilities and not flood_m.is_empty:
        for fac in sorted(city.facilities_of("hospital"), key=lambda f: f.facility_id):
            if flood_m.covers(Point(*tr.transform(fac.lon, fac.lat))):
                disabled.append(fac.facility_id)

    src_kind = meta.get("kind")
    assumptions = [
        "kind=SCENARIO: gözlenen/hipotetik sel alanının yol ağına varsayımsal yansıması; "
        "gerçek kapanma kaydı değildir. Afet alanı yol kapanmasının kanıtı değildir.",
        f"f = edge'in sel poligonu içindeki uzunluk oranı ({mcrs}).",
        f"severity={severity}: slow f>0 ve f>={th.get('slow_f_min')}; "
        f"closed f>={th.get('closed_f_min')} (null = closed yok).",
        f"slow multiplier = {mult['base']} + {mult['per_f']}*f; closed multiplier=null.",
        f"reopen_cost_units = max({cost['min_units']}, ceil(etkilenen_km*{cost['units_per_km']})), "
        "fiziksel segment başına; segmentin tüm yön/key kayıtlarında aynı.",
        "bridge/tunnel etiketli segmentler kapatılmaz: durumları bilinmiyor -> slow "
        "(reason=bridge_or_tunnel_uncertain)." if bridge_policy == "slow" else
        "bridge_policy=close_on_high: high şiddette köprü/tünel diğer segmentler gibi kapanabilir.",
        "Sel poligonu içindeki hastaneler senaryo boyunca devre dışı sayılır (disabled_facility_ids); "
        "binanın gerçekten hizmet dışı kaldığının kanıtı değildir.",
        f"seed={seed} yalnız kayıt içindir; hesapta rastgelelik yok.",
    ]
    if src_kind == "OBSERVED":
        assumptions.append("Retrospektif: güncel OSM ve 2025 nüfusu 2024 olayının gözlenen sel alanıyla "
                           "birleştirildi; olay anındaki gerçek erişim kaybı değildir.")
    if src_kind == "SYNTHETIC":
        assumptions.append("SYNTHETIC: sel alanı hipotetik fallback poligonudur, gerçek 2024 sınırı değildir.")
    if not impacts:
        msg = f"sel alanı ile drive ağı örtüşmüyor ({severity}); edge_impacts boş"
        warnings.warn(msg, stacklevel=2)
        assumptions.append("UYARI: " + msg + ".")

    ref = {k: meta.get(k) for k in ("source_id", "url", "product", "license", "valid_time") if k in meta}
    ref.update({"id": meta.get("source_id", "flood_extent"), "kind": src_kind})
    if extent_ref:
        ref["extent_file"] = extent_ref
    sc = {
        "schema_version": SCHEMA_VERSION,
        "city_id": city.city_id,
        "scenario_id": scenario_id or f"{meta.get('source_id', 'flood')}_{severity}",
        "hazard_type": "flood",
        "kind": "SCENARIO",
        "network": "drive",
        "severity": severity,
        "valid_time": meta.get("valid_time"),
        "seed": seed,
        "summary": {"segments_slow": counts["slow"], "segments_closed": counts["closed"],
                    "segments_bridge_or_tunnel_uncertain": counts["bridge_or_tunnel_uncertain"],
                    "edges_listed": len(impacts), "hospitals_in_flood": len(disabled)},
        "assumptions": assumptions,
        "source_refs": [ref],
        "edge_impacts": impacts,
        "disabled_facility_ids": disabled,
        "facility_impacts": [{"facility_id": f, "status": "disabled", "reason": "inside_flood_extent"}
                             for f in disabled],
    }
    validate_flood(FloodScenario.from_dict(sc), city)
    return sc


# Depth thresholds (m) for the raster adapter: vehicle -> depth at which a road is closed.
DEPTH_CLOSE_M = {"car": 0.3, "ambulance": 0.6}


def build_flood_scenario_from_depth(city: CityBundle, depth_tif: str | Path, *, vehicle: str = "car",
                                    slow_min_m: float = 0.05, scenario_id: str | None = None,
                                    source_kind: str = "MODEL_ESTIMATE", cost_units: float = 1.0) -> dict[str, Any]:
    """Flood depth raster (meters, any CRS) -> network scenario.

    Depth is sampled at each segment's midpoint: > DEPTH_CLOSE_M[vehicle] closed,
    > slow_min_m slow (multiplier 1 + 2*depth/close), else open. Hospitals whose
    point depth exceeds the closing depth are disabled. Thresholds are planning
    assumptions (passable depth guidance), not observed closures.
    """
    import rasterio

    if vehicle not in DEPTH_CLOSE_M:
        raise ContractError(f"vehicle must be one of {sorted(DEPTH_CLOSE_M)}")
    close_m = DEPTH_CLOSE_M[vehicle]
    G = city.drive
    with rasterio.open(depth_tif) as ds:
        tr = transformer(CRS_EXPORT, ds.crs.to_string())
        nodata = ds.nodata

        def depth_at(lon: float, lat: float) -> float:
            x, y = tr.transform(lon, lat)
            row, col = ds.index(x, y)
            if not (0 <= row < ds.height and 0 <= col < ds.width):
                return 0.0
            val = float(ds.read(1, window=((row, row + 1), (col, col + 1)))[0, 0])
            return 0.0 if (nodata is not None and val == nodata) or not math.isfinite(val) else max(0.0, val)

        seg_depth: dict[str, float] = {}
        for u, v, k, d in G.edges(keys=True, data=True):
            seg = d["physical_segment_id"]
            mid = ((G.nodes[u]["x"] + G.nodes[v]["x"]) / 2, (G.nodes[u]["y"] + G.nodes[v]["y"]) / 2)
            seg_depth[seg] = max(seg_depth.get(seg, 0.0), depth_at(*mid))
        disabled = sorted(f.facility_id for f in city.facilities_of("hospital") if depth_at(f.lon, f.lat) > close_m)
    impacts = []
    for u, v, k, d in sorted(G.edges(keys=True, data=True), key=lambda e: (e[0], e[1], e[2])):
        depth = seg_depth[d["physical_segment_id"]]
        if depth <= slow_min_m:
            continue
        closed = depth > close_m
        impacts.append({"u": u, "v": v, "key": k, "physical_segment_id": d["physical_segment_id"],
                        "status": "closed" if closed else "slow",
                        "multiplier": None if closed else round(1 + 2 * depth / close_m, 4),
                        "reopen_cost_units": cost_units, "reason": f"depth {depth:.2f} m ({vehicle})"})
    sc = {
        "schema_version": SCHEMA_VERSION, "city_id": city.city_id,
        "scenario_id": scenario_id or f"flood_depth_{vehicle}", "hazard_type": "flood", "kind": "SCENARIO",
        "network": "drive", "severity": None, "valid_time": None,
        "assumptions": [f"Derinlik eşiği: > {close_m} m kapalı ({vehicle}), > {slow_min_m} m yavaş; planlama varsayımı.",
                        "Derinlik segment orta noktasından örneklendi; gerçek kapanma kaydı değildir."],
        "source_refs": [{"id": Path(depth_tif).name, "kind": source_kind}],
        "edge_impacts": impacts, "disabled_facility_ids": disabled,
        "facility_impacts": [{"facility_id": f, "status": "disabled", "reason": "depth_above_threshold"}
                             for f in disabled],
    }
    validate_flood(FloodScenario.from_dict(sc), city)
    return sc
