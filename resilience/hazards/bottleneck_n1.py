"""N-1 Single-Point-of-Failure (Critical Bottleneck) Analysis for real city road/bridge networks.

Evaluates the exact hospital accessibility and alternative-route delay impact of removing
each individual critical bridge or major road link (N-1) on a directed MultiDiGraph.

All outputs are strictly labelled SCENARIO. This is a network topology N-1 vulnerability
stress test, NOT real-time traffic or a deterministic structural collapse prediction.
"""

from __future__ import annotations

from collections import defaultdict
import math
from pathlib import Path
from typing import Any

import networkx as nx
from pyproj import Transformer
from shapely.geometry import shape

from resilience.access import calculate_access
from resilience.schema import (
    CRS_EXPORT,
    SCHEMA_VERSION,
    CityBundle,
    DatasetRecord,
    DemandCell,
    Facility,
    Manifest,
    read_json,
)

DEFAULT_SPEED_KMH: dict[str, float] = {
    "motorway": 90.0,
    "motorway_link": 55.0,
    "trunk": 70.0,
    "trunk_link": 45.0,
    "primary": 45.0,
    "primary_link": 35.0,
    "secondary": 35.0,
    "secondary_link": 25.0,
    "tertiary": 25.0,
    "tertiary_link": 25.0,
    "unclassified": 25.0,
    "residential": 20.0,
    "living_street": 10.0,
    "service": 15.0,
    "road": 25.0,
}

N1_DISCLAIMER = (
    "SCENARIO: Gerçek zamanlı trafik veya kesin yıkım tahmini değildir; mevcut doğrulanmış "
    "ana yol/köprü ağı (roads_major) topolojisi üzerinde tek tek bağlantı kesintisi (N-1) "
    "kırılganlık stres testidir (tali mahalle sokakları alternatif rota olarak dahil değildir). "
    "Sayılar senaryo altında tahmini erişim kaybı ve alternatif rota gecikmesidir."
)


def _node_key(lon: float, lat: float) -> str:
    return f"{lon:.5f},{lat:.5f}"


def _edge_length_m(coords: list[list[float]], tr: Transformer) -> float:
    xs, ys = tr.transform([c[0] for c in coords], [c[1] for c in coords])
    return math.fsum(
        math.hypot(xs[i + 1] - xs[i], ys[i + 1] - ys[i])
        for i in range(len(xs) - 1)
    )


def build_exported_major_network(
    city_dir: Path,
    *,
    metric_crs: str,
    speed_table: dict[str, float] | None = None,
    max_snap_m: float = 1500.0,
) -> tuple[CityBundle, dict[str, dict[str, Any]]]:
    """Reconstruct a v2 CityBundle (drive network + hospitals + core population) from
    verified exported GeoJSON layers inside ``web/public/data/<city_id>/``.
    """
    city_doc = read_json(city_dir / "city.json")
    roads_gj = read_json(city_dir / "layers/roads_major.geojson")
    facs_gj = read_json(city_dir / "layers/facilities.geojson")
    pop_gj = read_json(city_dir / "layers/population_grid.geojson")

    # Optionally enrich bridge metadata from the city's exported earthquake hazard layer
    bridge_meta: dict[tuple[str, str], dict[str, Any]] = {}
    eq_default = (city_doc.get("default_cases") or {}).get("earthquake")
    if eq_default:
        hz_path = city_dir / "scenarios/earthquake" / eq_default / "hazard.geojson"
        if hz_path.is_file():
            hz_gj = read_json(hz_path)
            for feat in hz_gj.get("features") or []:
                props = feat.get("properties") or {}
                if props.get("class") != "bridge":
                    continue
                geom = feat.get("geometry") or {}
                gtype = geom.get("type")
                coords = (
                    geom["coordinates"][0]
                    if gtype == "MultiLineString" and geom.get("coordinates")
                    else geom.get("coordinates")
                )
                if not coords or len(coords) < 2:
                    continue
                u = _node_key(float(coords[0][0]), float(coords[0][1]))
                v = _node_key(float(coords[-1][0]), float(coords[-1][1]))
                if u != v:
                    bridge_meta[tuple(sorted((u, v)))] = props

    speeds = speed_table or DEFAULT_SPEED_KMH
    tr = Transformer.from_crs(CRS_EXPORT, metric_crs, always_xy=True)

    G = nx.MultiDiGraph(
        city_id=str(city_doc["city_id"]),
        network_type="drive",
        crs=CRS_EXPORT,
        kind="OBSERVED",
    )
    segment_meta: dict[str, dict[str, Any]] = {}

    for i, feat in enumerate(roads_gj.get("features") or []):
        geom = feat.get("geometry") or {}
        gtype = geom.get("type")
        if gtype == "LineString":
            lines = [geom["coordinates"]]
        elif gtype == "MultiLineString":
            lines = list(geom["coordinates"])
        else:
            continue
        props = feat.get("properties") or {}
        hw = str(props.get("highway") or "primary")
        speed_ms = float(speeds.get(hw, 25.0)) / 3.6
        for j, line in enumerate(lines):
            if not line or len(line) < 2:
                continue
            u = _node_key(float(line[0][0]), float(line[0][1]))
            v = _node_key(float(line[-1][0]), float(line[-1][1]))
            if u == v:
                continue
            length_m = max(1.0, _edge_length_m(line, tr))
            travel_s = max(1.0, length_m / speed_ms)

            bm = bridge_meta.get(tuple(sorted((u, v))))
            seg_id = str(bm["physical_segment_id"]) if bm and bm.get("physical_segment_id") else f"{city_doc['city_id']}_maj_{i}_{j}"
            raw_name = (bm.get("name") if bm and bm.get("name") else props.get("name"))
            name = str(raw_name).strip() if raw_name else ""

            G.add_node(u, x=float(line[0][0]), y=float(line[0][1]))
            G.add_node(v, x=float(line[-1][0]), y=float(line[-1][1]))
            edge_attrs = {
                "physical_segment_id": seg_id,
                "length_m": round(length_m, 2),
                "travel_time_s": round(travel_s, 2),
                "highway": hw,
                "name": name,
                "is_bridge": bool(bm),
            }
            G.add_edge(u, v, key="0", **edge_attrs)
            G.add_edge(v, u, key="0", **edge_attrs)

            mid = line[len(line) // 2]
            if seg_id not in segment_meta:
                segment_meta[seg_id] = {
                    "segment_id": seg_id,
                    "name": name,
                    "highway": hw,
                    "is_bridge": bool(bm),
                    "length_m": round(length_m, 1),
                    "lon": round(float(mid[0]), 5),
                    "lat": round(float(mid[1]), 5),
                    "district": bm.get("district") if bm else None,
                    "neighborhood": bm.get("neighborhood") if bm else None,
                    "geometry": {
                        "type": "LineString",
                        "coordinates": [[round(float(c[0]), 5), round(float(c[1]), 5)] for c in line],
                    },
                }

    # Precompute metric coordinates of all graph nodes for snapping
    node_list = list(G.nodes(data=True))
    n_ids = [n for n, _ in node_list]
    n_xy = [tr.transform(float(d["x"]), float(d["y"])) for _, d in node_list]

    def _snap(lon: float, lat: float) -> tuple[str | None, float | None, str]:
        if not n_ids:
            return None, None, "unmapped"
        x, y = tr.transform(lon, lat)
        best_i = min(range(len(n_ids)), key=lambda idx: (n_xy[idx][0] - x) ** 2 + (n_xy[idx][1] - y) ** 2)
        dist = math.hypot(n_xy[best_i][0] - x, n_xy[best_i][1] - y)
        if dist <= max_snap_m:
            return n_ids[best_i], round(dist, 2), "snapped"
        return None, round(dist, 2), "too_far"

    facilities: list[Facility] = []
    for idx, feat in enumerate(facs_gj.get("features") or []):
        props = feat.get("properties") or {}
        if props.get("type") != "hospital":
            continue
        geom = feat.get("geometry") or {}
        if geom.get("type") != "Point":
            continue
        lon, lat = float(geom["coordinates"][0]), float(geom["coordinates"][1])
        nid, _, _ = _snap(lon, lat)
        facilities.append(
            Facility(
                facility_id=str(props.get("facility_id") or f"hosp_{idx}"),
                type="hospital",
                lon=lon,
                lat=lat,
                drive_node_id=nid,
                walk_node_id=None,
                availability=str(props.get("availability") or "assumed"),
                capacity=props.get("capacity"),
                cost_units=None,
                source=str(props.get("source") or "OpenStreetMap"),
                name=props.get("name"),
            )
        )

    demand: list[DemandCell] = []
    for idx, feat in enumerate(pop_gj.get("features") or []):
        props = feat.get("properties") or {}
        pop_est = float(props.get("pop_est") or 0.0)
        centroid = shape(feat["geometry"]).centroid
        lon, lat = float(centroid.x), float(centroid.y)
        nid, dist_m, status = _snap(lon, lat)
        demand.append(
            DemandCell(
                cell_id=str(props.get("cell_id") or f"grid_{idx}"),
                pop_est=pop_est,
                lon=lon,
                lat=lat,
                in_core=True,
                drive_node_id=nid,
                walk_node_id=None,
                snap_status={"drive": status, "walk": "unmapped"},
                snap_distance_m={"drive": dist_m, "walk": None},
            )
        )

    manifest = Manifest(
        schema_version=SCHEMA_VERSION,
        city_id=str(city_doc["city_id"]),
        core_bbox=[float(v) for v in city_doc["bbox"]],
        crs=CRS_EXPORT,
        population_year=city_doc.get("population_year"),
        datasets=[
            DatasetRecord(
                id="exported_major_network",
                url=None,
                version=str(city_doc.get("generated_at") or ""),
                units="m, s, persons",
                resolution="major road network + population grid",
                kind="OBSERVED",
                license="ODbL 1.0 (OSM) / CC BY 4.0 (WorldPop)",
                sha256=None,
                status="derived",
                limitations=[N1_DISCLAIMER],
            )
        ],
        kind="SCENARIO",
        metric_crs=metric_crs,
    )
    city = CityBundle(
        manifest=manifest,
        drive=G,
        walk=nx.MultiDiGraph(city_id=str(city_doc["city_id"]), network_type="walk", crs=CRS_EXPORT),
        demand=demand,
        facilities=facilities,
        core={},
    )
    return city, segment_meta


def evaluate_n1_bottlenecks(
    city: CityBundle,
    segment_meta: dict[str, dict[str, Any]],
    *,
    threshold_s: float,
    top_n: int = 5,
    deduplicate_by_name: bool = True,
) -> dict[str, Any]:
    """Run exact N-1 single-segment removal stress test for hospital access.

    Never mutates ``city.drive``. Uses shared v2 ``calculate_access`` for baseline
    metrics and shortest-path tree filtering for exact N-1 evaluation.
    """
    base_access = calculate_access(city, city.drive, "hospital", threshold_s)
    hosp_nodes = set(base_access["active_facility_nodes"])
    base_acc_pop = float(base_access["accessible_pop_est"])
    total_pop = float(base_access["total_pop"])
    mapped_pop = float(base_access["mapped_pop"])
    unmapped_pop = float(base_access["unmapped_pop"])
    base_mean_tt = base_access["travel_time_reachable_s"]

    # Map demand cells by node for fast exact N-1 scoring
    pop_by_node: dict[str, float] = defaultdict(float)
    cells_by_node: dict[str, int] = defaultdict(int)
    for cell_id, rec in base_access["cell_access"].items():
        if not rec["unmapped"] and rec["node_id"] is not None:
            pop_by_node[rec["node_id"]] += float(rec["pop_est"])
            cells_by_node[rec["node_id"]] += 1

    # Work on a copy of city.drive so original graph is never mutated
    G = city.drive.copy()
    G_rev = G.reverse(copy=False)
    base_dist, base_paths = (
        nx.multi_source_dijkstra(G_rev, hosp_nodes, weight="travel_time_s")
        if hosp_nodes
        else ({}, {})
    )

    # Exactness filter: only segments used in at least one baseline shortest path can alter access/times
    tree_segs: set[str] = set()
    for nid in pop_by_node:
        path = base_paths.get(nid)
        if not path or len(path) < 2:
            continue
        for a, b in zip(path[:-1], path[1:]):
            # path is reversed (hospital -> demand), so original directed edge is (b -> a)
            if G.has_edge(b, a):
                for _, ed in G[b][a].items():
                    seg = ed.get("physical_segment_id")
                    if seg:
                        tree_segs.add(str(seg))

    seg_edges: dict[str, list[tuple[Any, Any, Any, dict[str, Any]]]] = defaultdict(list)
    for u, v, k, ed in G.edges(keys=True, data=True):
        seg = ed.get("physical_segment_id")
        if seg and str(seg) in tree_segs:
            seg_edges[str(seg)].append((u, v, k, dict(ed)))

    evaluated: list[dict[str, Any]] = []
    for seg_id in sorted(tree_segs):
        removed = seg_edges.get(seg_id)
        if not removed:
            continue
        for u, v, k, _ in removed:
            G.remove_edge(u, v, key=k)
        dist_n1 = (
            nx.multi_source_dijkstra_path_length(G.reverse(copy=False), hosp_nodes, weight="travel_time_s")
            if hosp_nodes
            else {}
        )
        for u, v, k, ed in removed:
            G.add_edge(u, v, key=k, **ed)

        n1_acc_pop = 0.0
        n1_reach_tt_sum = 0.0
        common_reach_pop = 0.0
        common_delay_person_s = 0.0
        unreachable_pop = 0.0
        affected_nodes = 0
        affected_cells = 0
        affected_pop = 0.0
        detour_pop = 0.0
        delay_person_s = 0.0
        max_delay_s = 0.0

        for nid, pop in pop_by_node.items():
            d0 = base_dist.get(nid)
            d1 = dist_n1.get(nid)
            if d1 is not None and d1 <= threshold_s:
                n1_acc_pop += pop
                n1_reach_tt_sum += pop * float(d1)
                if d0 is not None and d0 <= threshold_s:
                    common_reach_pop += pop
                    common_delay_person_s += pop * max(0.0, float(d1) - float(d0))
            if d0 is None:
                continue
            if d1 is None:
                affected_nodes += 1
                affected_cells += cells_by_node[nid]
                affected_pop += pop
                unreachable_pop += pop
            elif float(d1) > float(d0) + 1e-3:
                delta = float(d1) - float(d0)
                affected_nodes += 1
                affected_cells += cells_by_node[nid]
                affected_pop += pop
                detour_pop += pop
                delay_person_s += pop * delta
                if delta > max_delay_s:
                    max_delay_s = delta

        lost_pop = max(0.0, base_acc_pop - n1_acc_pop)
        lost_pct = (lost_pop / base_acc_pop * 100.0) if base_acc_pop > 0 else 0.0
        mean_detour_s = (delay_person_s / detour_pop) if detour_pop > 0 else None
        max_detour_s = max_delay_s if detour_pop > 0 else None
        after_mean_tt = (n1_reach_tt_sum / n1_acc_pop) if n1_acc_pop > 0 else None
        # Matched-cohort citywide delay avoids survivor-bias negative deltas when distant cells drop out
        citywide_delay_s = (
            (common_delay_person_s / common_reach_pop)
            if common_reach_pop > 0
            else None
        )

        meta = segment_meta.get(seg_id, {})
        raw_name = str(meta.get("name") or "").strip()
        hw = str(meta.get("highway") or "road")
        is_bridge = bool(meta.get("is_bridge"))
        display_name = raw_name if raw_name else (f"Adsız köprü ({hw})" if is_bridge else f"Adsız ana bağlantı ({hw})")

        evaluated.append(
            {
                "segment_id": seg_id,
                "name": display_name,
                "has_osm_name": bool(raw_name),
                "highway": hw,
                "is_bridge": is_bridge,
                "district": meta.get("district"),
                "neighborhood": meta.get("neighborhood"),
                "length_m": meta.get("length_m"),
                "lon": meta.get("lon"),
                "lat": meta.get("lat"),
                "geometry": meta.get("geometry"),
                "lost_access_pop_est": round(lost_pop, 2),
                "lost_access_pct": round(lost_pct, 4),
                "unreachable_pop_est": round(unreachable_pop, 2),
                "affected_node_count": int(affected_nodes),
                "affected_cell_count": int(affected_cells),
                "affected_pop_est": round(affected_pop, 2),
                "detour_pop_est": round(detour_pop, 2),
                "mean_detour_delay_s": round(mean_detour_s, 2) if mean_detour_s is not None else None,
                "max_detour_delay_s": round(max_detour_s, 2) if max_detour_s is not None else None,
                "total_delay_person_min": round(delay_person_s / 60.0, 2),
                "citywide_mean_travel_time_after_s": round(after_mean_tt, 2) if after_mean_tt is not None else None,
                "citywide_mean_delay_s": round(citywide_delay_s, 2) if citywide_delay_s is not None else None,
            }
        )

    evaluated.sort(
        key=lambda r: (
            -r["lost_access_pop_est"],
            -r["total_delay_person_min"],
            -r["affected_pop_est"],
            r["segment_id"],
        )
    )

    if deduplicate_by_name:
        # Prefer named roads/bridges first so Top N highlights distinct identifiable links;
        # fall back to unnamed links only if fewer than top_n named links have positive impact.
        selected: list[dict[str, Any]] = []
        seen_names: set[str] = set()
        for prefer_named in (True, False):
            for row in evaluated:
                if len(selected) >= top_n:
                    break
                if prefer_named and not (row["has_osm_name"] or row["is_bridge"]):
                    continue
                if row["lost_access_pop_est"] <= 0 and row["total_delay_person_min"] <= 0:
                    continue
                key = row["name"].strip().lower() if row["has_osm_name"] else row["segment_id"]
                if key in seen_names:
                    continue
                seen_names.add(key)
                selected.append(row)
        top_list = selected[:top_n]
    else:
        top_list = evaluated[:top_n]

    for rank, item in enumerate(top_list, start=1):
        item["rank"] = rank

    return {
        "schema_version": SCHEMA_VERSION,
        "kind": "SCENARIO",
        "source_kinds": ["MODEL_ESTIMATE", "OBSERVED", "SCENARIO"],
        "service_type": "hospital",
        "network": "drive",
        "threshold_s": float(threshold_s),
        "threshold_min": float(threshold_s / 60.0),
        "evaluated_segment_count": len(evaluated),
        "total_network_nodes": G.number_of_nodes(),
        "total_network_edges": G.number_of_edges(),
        "active_hospital_node_count": len(hosp_nodes),
        "baseline": {
            "core_total_pop_est": round(total_pop, 2),
            "mapped_pop_est": round(mapped_pop, 2),
            "unmapped_pop_est": round(unmapped_pop, 2),
            "accessible_pop_est": round(base_acc_pop, 2),
            "coverage_all_core": round(base_acc_pop / total_pop, 6) if total_pop else None,
            "mean_travel_time_s": round(float(base_mean_tt), 2) if base_mean_tt is not None else None,
        },
        "top_bottlenecks": top_list,
    }
