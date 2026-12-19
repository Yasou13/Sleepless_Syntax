"""SYNTHETIC "grid city" generator for end-to-end tests and the offline demo.

Everything produced here is labelled ``SYNTHETIC``; the city has no real name or
location (it sits near lon/lat 0, 0). It is meant to exercise every module
(flood, earthquake, heat, drought/water, export, web) without real data.

Layout: an ``n x n`` street grid, a north-south river crossed only by bridges
every ``bridge_every`` rows, hospitals on the west bank, and two flood zones:
one on the river banks (high impact) and one in an industrial corner with
parallel service lanes (many directed edges, low impact) so that an
edge-count shortlist and an impact shortlist pick different candidates.
"""
from __future__ import annotations

import math
import random
from datetime import date
from typing import Any

import networkx as nx

from resilience.schema import (
    SCHEMA_VERSION, CityBundle, DatasetRecord, DemandCell, Facility, Manifest, validate_city,
)

CITY_ID = "synthetic_grid"
SPACING_DEG = 0.0025  # ~ 278 m at the equator
DRIVE_KMH = {"arterial": 50.0, "local": 30.0, "service": 15.0}
WALK_MS = 1.3


def _xy(row: int, col: int) -> tuple[float, float]:
    return round(col * SPACING_DEG, 6), round(row * SPACING_DEG, 6)


def _length_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    dx = (a[0] - b[0]) * 111_320 * math.cos(math.radians((a[1] + b[1]) / 2))
    dy = (a[1] - b[1]) * 110_540
    return math.hypot(dx, dy)


def _add_street(G: nx.MultiDiGraph, u: str, v: str, *, segment: str, name: str, cls: str,
                speed_ms: float, bridge: bool = False, keys: int = 1) -> None:
    a, b = (G.nodes[u]["x"], G.nodes[u]["y"]), (G.nodes[v]["x"], G.nodes[v]["y"])
    length = _length_m(a, b)
    for s, t in ((u, v), (v, u)):
        for k in range(keys):
            G.add_edge(s, t, key=str(k), physical_segment_id=segment, length_m=round(length, 2),
                       travel_time_s=round(length / speed_ms * (1 + 0.15 * k), 2), name=name,
                       osmid=f"syn-{name}", highway=cls, bridge="yes" if bridge else "")


def build_grid_city(n: int = 24, *, seed: int = 7, bridge_every: int = 4) -> CityBundle:
    """Build and validate the SYNTHETIC grid city bundle."""
    rng = random.Random(seed)
    river_col = n // 2  # river between river_col-1 and river_col
    graphs = {}
    for network in ("drive", "walk"):
        G = nx.MultiDiGraph(city_id=CITY_ID, network_type=network, crs="EPSG:4326", kind="SYNTHETIC",
                            speed_assumption="SYNTHETIC fixed speeds")
        for r in range(n):
            for c in range(n):
                x, y = _xy(r, c)
                G.add_node(f"n{r}_{c}", x=x, y=y)
        for r in range(n):
            for c in range(n):
                arterial_row, arterial_col = r % 6 == 0, c % 6 == 0
                if c + 1 < n:
                    crossing = c + 1 == river_col
                    if not crossing or r % bridge_every == 1:
                        cls = "arterial" if arterial_row or crossing else "local"
                        speed = WALK_MS if network == "walk" else DRIVE_KMH[cls] / 3.6
                        _add_street(G, f"n{r}_{c}", f"n{r}_{c + 1}", segment=f"h{r}_{c}",
                                    name=f"Köprü {r}" if crossing else f"Yatay Cd. {r}", cls=cls,
                                    speed_ms=speed, bridge=crossing)
                if r + 1 < n:
                    cls = "arterial" if arterial_col else "local"
                    # Industrial corner (south-east): parallel service lanes.
                    industrial = r >= n - 6 and c >= n - 5
                    if industrial:
                        cls = "service"
                    speed = WALK_MS if network == "walk" else DRIVE_KMH[cls] / 3.6
                    _add_street(G, f"n{r}_{c}", f"n{r + 1}_{c}", segment=f"v{r}_{c}",
                                name=f"Dikey Sk. {c}", cls=cls, speed_ms=speed, keys=3 if industrial else 1)
        graphs[network] = G

    demand = []
    for r in range(n):
        for c in range(n):
            x, y = _xy(r, c)
            in_core = 0 < r < n - 1 and 0 < c < n - 1
            industrial = r >= n - 6 and c >= n - 5
            base = 5 if industrial else 60 + (40 if c >= river_col else 0)
            pop = float(rng.randint(base // 2, base * 2))
            node = f"n{r}_{c}"
            demand.append(DemandCell(f"cell_{r}_{c}", pop, x, y, in_core, node, node,
                                     {"drive": "snapped", "walk": "snapped"}, {"drive": 0.0, "walk": 0.0}))
    # One cell outside the network: counted as unmapped, never as inaccessible.
    demand.append(DemandCell("cell_offgrid", 25.0, -SPACING_DEG, -SPACING_DEG, True, None, None,
                             {"drive": "too_far", "walk": "too_far"}, {"drive": 900.0, "walk": 900.0}))

    def fac(fid, ftype, r, c, *, cost=None, avail="assumed", name=None):
        x, y = _xy(r, c)
        node = f"n{r}_{c}"
        return Facility(fid, ftype, x, y, node, node, avail, None, cost, "SYNTHETIC", name)

    facilities = [
        fac("H1", "hospital", n // 4, 2, name="Sentetik Hastane A"),
        fac("H2", "hospital", 3 * n // 4, 3, name="Sentetik Hastane B"),
        fac("H3", "hospital", n // 2, river_col - 2, name="Sentetik Hastane C"),
        fac("C_EX1", "cooling_existing", 4, 4, name="Mevcut serinleme 1"),
        fac("C_EX2", "cooling_existing", n - 5, river_col + 3, name="Mevcut serinleme 2"),
        fac("W_EX1", "water_point_existing", n // 2, 4, name="Mevcut su noktası 1"),
    ]
    for i in range(12):
        r, c = rng.randrange(1, n - 1), rng.randrange(1, n - 1)
        facilities.append(fac(f"K{i + 1:02d}", "cooling_candidate", r, c, cost=float(rng.randint(1, 3)),
                              avail="unknown", name=f"Aday serinleme {i + 1}"))
    for i in range(14):
        r, c = rng.randrange(1, n - 1), rng.randrange(1, n - 1)
        facilities.append(fac(f"W{i + 1:02d}", "water_point_candidate", r, c, cost=float(rng.randint(1, 2)),
                              avail="unknown", name=f"Aday su noktası {i + 1}"))

    w, s = _xy(1, 1)
    e, nn = _xy(n - 2, n - 2)
    core = {"type": "FeatureCollection", "features": [{
        "type": "Feature",
        "properties": {"name": f"{CITY_ID} core", "kind": "SYNTHETIC"},
        "geometry": {"type": "Polygon", "coordinates": [[[w, s], [e, s], [e, nn], [w, nn], [w, s]]]},
    }]}
    datasets = [DatasetRecord(
        id="synthetic_grid_generator", url=None, version=f"seed={seed}, n={n}", units="persons per cell",
        resolution=f"{SPACING_DEG} deg grid", kind="SYNTHETIC", license="CC0 (generated)", sha256=None,
        status="generated", limitations=["SYNTHETIC: gerçek şehir değildir; sonuçlar gerçek sonuç gibi sunulamaz."])]
    manifest = Manifest(SCHEMA_VERSION, CITY_ID, [w, s, e, nn], "EPSG:4326", None, datasets, kind="SYNTHETIC",
                        buffer_m=300.0, metric_crs="EPSG:3857",
                        notes=["SYNTHETIC grid city (resilience.synthetic.build_grid_city)."])
    city = CityBundle(manifest, graphs["drive"], graphs["walk"], demand, facilities, core)
    validate_city(city)
    return city


def flood_scenario(city: CityBundle, *, n: int = 24) -> dict[str, Any]:
    """Two SYNTHETIC flood zones: river banks (impactful) and the industrial corner."""
    river_col = n // 2
    impacts = []
    seg_cost: dict[str, float] = {}
    for u, v, k, d in city.drive.edges(keys=True, data=True):
        (ru, cu), (rv, cv) = (tuple(map(int, x[1:].split("_"))) for x in (u, v))
        seg = d["physical_segment_id"]
        bank = min(cu, cv) >= river_col - 2 and max(cu, cv) <= river_col and n // 3 <= min(ru, rv) <= 2 * n // 3
        industrial = min(ru, rv) >= n - 6 and min(cu, cv) >= n - 5
        if not (bank or industrial):
            continue
        if d.get("bridge") == "yes":
            status, mult, reason = "slow", 3.0, "bridge_or_tunnel_uncertain"
        else:
            status, mult, reason = "closed", None, "SYNTHETIC flood zone"
        cost = seg_cost.setdefault(seg, float(1 + sum(map(int, seg[1:].split("_"))) % 3))
        impacts.append({"u": u, "v": v, "key": k, "physical_segment_id": seg, "status": status,
                        "multiplier": mult, "reopen_cost_units": cost, "reason": reason})
    return {
        "schema_version": SCHEMA_VERSION, "city_id": city.city_id, "scenario_id": "synthetic_flood",
        "hazard_type": "flood", "kind": "SCENARIO", "network": "drive", "severity": "medium",
        "valid_time": None,
        "assumptions": ["SYNTHETIC: nehir kıyısı ve sanayi köşesi sel bölgeleri üretildi.",
                        "Köprüler kapatılmaz, yavaşlatılır (durum belirsiz).",
                        "Maliyet segment başına 1-3 birim, sentetik."],
        "source_refs": [{"id": "synthetic_grid_generator", "kind": "SYNTHETIC", "url": None}],
        "edge_impacts": impacts,
    }


def flood_polygon(n: int = 24) -> dict[str, Any]:
    river_col = n // 2
    w, s = _xy(n // 3, river_col - 2)
    e, nn = _xy(2 * n // 3, river_col)
    w2, s2 = _xy(n - 6, n - 5)
    e2, n2 = _xy(n - 1, n - 1)
    rect = lambda a, b, c, d: [[[a, b], [c, b], [c, d], [a, d], [a, b]]]  # noqa: E731
    return {"type": "FeatureCollection", "kind": "SYNTHETIC",
            "metadata": {"kind": "SYNTHETIC", "source_id": "synthetic_grid_generator", "valid_time": None},
            "features": [
        {"type": "Feature", "properties": {"kind": "SCENARIO", "zone": "river_banks", "source": "SYNTHETIC"},
         "geometry": {"type": "Polygon", "coordinates": rect(w, s, e, nn)}},
        {"type": "Feature", "properties": {"kind": "SCENARIO", "zone": "industrial", "source": "SYNTHETIC"},
         "geometry": {"type": "Polygon", "coordinates": rect(w2, s2, e2, n2)}},
    ]}


def monthly_rainfall(start_year: int = 2000, years: int = 26, *, seed: int = 11) -> list[dict[str, Any]]:
    """Seasonal SYNTHETIC monthly precipitation (mm) with a dry spell in the last 20 months."""
    rng = random.Random(seed)
    rows = []
    total = years * 12
    for i in range(total):
        y, m = start_year + i // 12, i % 12 + 1
        seasonal = 45 + 40 * math.cos(2 * math.pi * (m - 1) / 12)
        dry = 0.45 if i >= total - 20 else 1.0
        value = max(0.0, seasonal * dry * rng.lognormvariate(0, 0.35))
        rows.append({"month": f"{y:04d}-{m:02d}", "precip_mm": round(value, 1), "source": "SYNTHETIC"})
    return rows


def reservoirs(n: int = 24) -> list[dict[str, Any]]:
    x1, y1 = _xy(n + 4, 2)
    x2, y2 = _xy(n + 6, n - 4)
    return [
        {"reservoir_id": "R1", "name": "Sentetik Baraj 1", "lon": x1, "lat": y1, "capacity_hm3": 120.0,
         "serves_city": True, "source": "SYNTHETIC"},
        {"reservoir_id": "R2", "name": "Sentetik Baraj 2", "lon": x2, "lat": y2, "capacity_hm3": 40.0,
         "serves_city": True, "source": "SYNTHETIC"},
    ]


def reservoir_levels(rain: list[dict[str, Any]], *, seed: int = 13) -> list[dict[str, Any]]:
    """Monthly fill % per reservoir driven by the SYNTHETIC rainfall (simple bucket)."""
    rng = random.Random(seed)
    rows = []
    for rid, start, inflow, draw in (("R1", 70.0, 0.11, 4.7), ("R2", 60.0, 0.15, 6.5)):
        level = start
        for row in rain:
            m = int(row["month"][5:7])
            summer = 1.4 if m in (6, 7, 8, 9) else 0.8
            level = min(100.0, max(0.0, level + inflow * row["precip_mm"] - draw * summer + rng.gauss(0, 0.8)))
            y, mo = map(int, row["month"].split("-"))
            rows.append({"date": date(y, mo, 1).isoformat(), "reservoir_id": rid, "fill_pct": round(level, 2),
                         "volume_hm3": None, "source": "SYNTHETIC"})
    return rows


def earthquake_scenarios(n: int = 24) -> list[dict[str, Any]]:
    x, y = _xy(n // 2, n // 2 + 2)
    return [
        {"id": "synthetic_m65_center", "magnitude": 6.5, "lon": x, "lat": y, "depth_km": 10.0,
         "source": "SYNTHETIC: şehir merkezine yakın sığ 'olursa' senaryosu; tahmin değildir."},
        {"id": "synthetic_m60_west", "magnitude": 6.0, "lon": round(-4 * SPACING_DEG, 6), "lat": y,
         "depth_km": 12.0, "source": "SYNTHETIC: batı dışında 'olursa' senaryosu; tahmin değildir."},
    ]


def urban_heat_grid(city: CityBundle, n: int = 24, *, seed: int = 17) -> dict[str, Any]:
    """SYNTHETIC LST/NDVI/elderly per core cell: a heat island on the dense east bank,
    a hot low-NDVI industrial corner and a green belt in the west."""
    rng = random.Random(seed)
    half = SPACING_DEG / 2
    cx, cy = _xy(int(n * 0.6), int(n * 0.6))
    feats = []
    for c in sorted(city.core_demand(), key=lambda c: c.cell_id):
        if c.drive_node_id is None:
            continue
        r, col = map(int, c.cell_id[5:].split("_"))
        d2 = ((c.lon - cx) ** 2 + (c.lat - cy) ** 2) / (6 * SPACING_DEG) ** 2
        island = math.exp(-d2)
        industrial = 1.0 if (r >= n - 6 and col >= n - 5) else 0.0
        park = 1.0 if col <= 3 else 0.0
        lst = 31 + 8 * island + 5 * industrial - 3 * park + rng.gauss(0, 0.6)
        ndvi = max(-0.1, min(0.85, 0.55 - 0.35 * island - 0.4 * industrial + 0.25 * park + rng.gauss(0, 0.04)))
        elderly = round(0.08 + 0.17 * (1 - abs(col - n / 2) / (n / 2)) + rng.uniform(0, 0.03), 3)
        x0, y0 = c.lon - half, c.lat - half
        feats.append({"type": "Feature", "properties": {
            "cell_id": c.cell_id, "lst_c": round(lst, 2), "ndvi": round(ndvi, 3), "elderly_pct": elderly,
            "impervious_pct": round(100 * (0.4 + 0.4 * island + 0.2 * industrial), 1), "source": "SYNTHETIC"},
            "geometry": {"type": "Polygon", "coordinates": [[[round(x0, 6), round(y0, 6)],
                                                             [round(x0 + SPACING_DEG, 6), round(y0, 6)],
                                                             [round(x0 + SPACING_DEG, 6), round(y0 + SPACING_DEG, 6)],
                                                             [round(x0, 6), round(y0 + SPACING_DEG, 6)],
                                                             [round(x0, 6), round(y0, 6)]]]}})
    return {"type": "FeatureCollection", "kind": "SYNTHETIC",
            "description": "SYNTHETIC LST (°C yüzey), NDVI, yaşlı oranı; gerçek uydu verisi değildir.",
            "features": feats}


def greening_candidates(n: int = 24, *, seed: int = 19) -> dict[str, Any]:
    rng = random.Random(seed)
    feats = []
    for i in range(12):
        r, c = rng.randrange(2, n - 2), rng.randrange(2, n - 2)
        x, y = _xy(r, c)
        kind = "tree_corridor" if i % 2 == 0 else "shade_structure"
        feats.append({"type": "Feature", "properties": {
            "candidate_id": f"G{i + 1:02d}", "name": f"Aday yeşil alan {i + 1}", "intervention_type": kind,
            "area_m2": rng.choice([800, 1500, 3000]), "cost_units": float(rng.randint(1, 3)), "source": "SYNTHETIC"},
            "geometry": {"type": "Point", "coordinates": [x, y]}})
    return {"type": "FeatureCollection", "kind": "SYNTHETIC", "features": feats}
