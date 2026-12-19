"""Copernicus road damage evidence -> explicitly assumed passability scenarios."""
from __future__ import annotations

import math
import zipfile
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np
from shapely import STRtree, distance, wkt
from shapely.geometry import LineString

from resilience.geo.preprocess import to_metric
from resilience.schema import SCHEMA_VERSION, CityBundle, ContractError, FloodScenario, validate_flood

ROAD_CLASSES = {"Possibly damaged", "Damaged", "Destroyed"}
ROAD_TYPES = {"Highway", "Main roads", "Local roads"}
SCENARIOS = {
    "documented": {"label": "Düşük etki · belgelenmiş kapanışlar", "damage_policy": {}},
    "central": {"label": "Merkez · kanıta dayalı rekonstrüksiyon",
                 "damage_policy": {"Destroyed": "closed", "Damaged": "slow"}},
    "cautious": {"label": "Yüksek etki · ihtiyatlı stres testi",
                 "damage_policy": {"Destroyed": "closed", "Damaged": "closed",
                                   "Possibly damaged": "slow"}},
}


def has_cems_road_damage(zip_path: str | Path) -> bool:
    """Whether the package contains the grading road layer needed for this mode."""
    with zipfile.ZipFile(zip_path) as zf:
        return any(n.lower().endswith("transportationl_v2.shp") for n in zf.namelist())


def read_cems_road_damage(zip_path: str | Path, *, metric_crs: str) -> tuple[Any, dict[str, Any]]:
    """Read road/grade records only (never rail) from a CEMS GRA ZIP."""
    import geopandas as gpd

    zip_path = Path(zip_path).resolve()
    with zipfile.ZipFile(zip_path) as zf:
        matches = [n for n in zf.namelist() if n.lower().endswith("transportationl_v2.shp")]
    if len(matches) != 1:
        raise ContractError(f"{zip_path}: transportationL_v2 layer not unique: {matches}")
    gdf = gpd.read_file(f"zip://{zip_path}!{matches[0]}")
    if gdf.crs is None:
        raise ContractError(f"{matches[0]}: CRS missing")
    required = {"simplified", "damage_gra", "geometry"}
    if not required <= set(gdf.columns):
        raise ContractError(f"{matches[0]}: required fields missing: {sorted(required - set(gdf.columns))}")
    gdf = gdf[gdf["simplified"].isin(ROAD_TYPES) & gdf["damage_gra"].isin(ROAD_CLASSES)].copy()
    gdf["source_feature_id"] = gdf.index.astype(str)
    gdf = gdf.to_crs(metric_crs).reset_index(drop=True)
    return gdf, {"layer": matches[0], "records": len(gdf),
                 "classes": {str(k): int(v) for k, v in gdf.damage_gra.value_counts().items()},
                 "metric_crs": metric_crs}


def crosswalk_damage(city: CityBundle, records: Any, *, metric_crs: str,
                     max_distance_m: float = 15.0) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """Assign each physical OSM segment its nearest unambiguous CEMS road grade.

    A grade tie across different classes is excluded and counted as ambiguous. Many OSM
    segments may correspond to one longer CEMS geometry; that is expected segmentation,
    not treated as a one-to-one feature match.
    """
    graph = city.drive
    by_segment: dict[str, Any] = {}
    for u, v, _key, data in graph.edges(keys=True, data=True):
        sid = str(data["physical_segment_id"])
        if sid in by_segment:
            continue
        geom = data.get("geometry")
        if isinstance(geom, str) and geom:
            geom = wkt.loads(geom)
        if geom is None:
            geom = LineString([(graph.nodes[u]["x"], graph.nodes[u]["y"]),
                               (graph.nodes[v]["x"], graph.nodes[v]["y"])])
        by_segment[sid] = to_metric(geom, metric_crs)
    segment_ids = list(by_segment)
    segment_geoms = np.asarray([by_segment[s] for s in segment_ids], dtype=object)
    source_geoms = np.asarray(list(records.geometry), dtype=object)
    tree = STRtree(source_geoms)
    # Candidate search stays in metric CRS; resolve exact nearest distances after query.
    pairs = tree.query(segment_geoms, predicate="dwithin", distance=float(max_distance_m))
    distances = distance(segment_geoms[pairs[0]], source_geoms[pairs[1]]) if pairs.shape[1] else np.array([])
    best: dict[int, float] = {}
    nearest_classes: dict[int, set[str]] = defaultdict(set)
    nearest_ids: dict[int, set[str]] = defaultdict(set)
    for seg_idx, src_idx, dist_m in zip(pairs[0], pairs[1], distances):
        i, d = int(seg_idx), float(dist_m)
        old = best.get(i, math.inf)
        if d < old - 0.01:
            best[i] = d
            nearest_classes[i] = {str(records.iloc[int(src_idx)].damage_gra)}
            nearest_ids[i] = {str(records.iloc[int(src_idx)].source_feature_id)}
        elif abs(d - old) <= 0.01:
            nearest_classes[i].add(str(records.iloc[int(src_idx)].damage_gra))
            nearest_ids[i].add(str(records.iloc[int(src_idx)].source_feature_id))
    mapped: dict[str, dict[str, Any]] = {}
    ambiguous = 0
    for i, classes in nearest_classes.items():
        if len(classes) != 1:
            ambiguous += 1
            continue
        mapped[segment_ids[i]] = {"damage_class": next(iter(classes)),
                                  "distance_m": round(best[i], 3),
                                  "source_feature_ids": sorted(nearest_ids[i])}
    return mapped, {"physical_segments": len(segment_ids), "matched_unambiguous": len(mapped),
                    "ambiguous_excluded": ambiguous,
                    "unmatched": len(segment_ids) - len(mapped) - ambiguous,
                    "max_distance_m": float(max_distance_m),
                    "matched_by_class": {label: sum(x["damage_class"] == label for x in mapped.values())
                                         for label in sorted(ROAD_CLASSES)}}


def _official_closure_segments(city: CityBundle, closures: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    selected: dict[str, dict[str, Any]] = {}
    for closure in closures:
        ref = str(closure["route_ref"]).strip().upper()
        for _u, _v, _key, data in city.drive.edges(keys=True, data=True):
            refs = {part.strip().upper() for part in str(data.get("ref") or "").split(";")}
            if ref in refs:
                sid = str(data["physical_segment_id"])
                selected[sid] = {"reason": closure["reason"], "source_feature_id": closure["id"],
                                 "route_ref": ref}
    return selected


def build_road_scenario(city: CityBundle, damage: dict[str, dict[str, Any]], *,
                        case: str, closures: list[dict[str, Any]], source_refs: list[dict[str, Any]],
                        metric_crs: str, cost_per_km: float = 1.0,
                        disabled_facility_ids: list[str] | None = None) -> dict[str, Any]:
    """Create one road-impact scenario. Facility outages are optional and remain separate."""
    if case not in SCENARIOS:
        raise ContractError(f"unknown road scenario case: {case}")
    graph = city.drive
    rules = SCENARIOS[case]
    official = _official_closure_segments(city, closures)
    segment_edges: dict[str, list[tuple[str, str, str, dict[str, Any]]]] = defaultdict(list)
    for u, v, key, data in graph.edges(keys=True, data=True):
        segment_edges[str(data["physical_segment_id"])].append((str(u), str(v), str(key), data))
    impacts = []
    counts = {"closed_documented": 0, "closed_damage_assumption": 0, "slow_damage_assumption": 0}
    evidence = [{"physical_segment_id": sid, "damage_class": item["damage_class"],
                 "match_distance_m": item["distance_m"],
                 "source_feature_ids": item["source_feature_ids"]}
                for sid, item in sorted(damage.items())]
    evidence_by_seg = {item["physical_segment_id"]: item for item in evidence}
    for sid in sorted(set(damage) | set(official)):
        source = damage.get(sid)
        policy = rules["damage_policy"].get(source["damage_class"]) if source else None
        doc = official.get(sid)
        status = "closed" if doc else policy
        if status is None:
            continue
        is_doc = bool(doc)
        if status == "closed":
            counts["closed_documented" if is_doc else "closed_damage_assumption"] += 1
        else:
            counts["slow_damage_assumption"] += 1
        lengths = [float(d.get("length_m", 0.0)) for *_edge, d in segment_edges[sid]]
        length_m = max(lengths, default=0.0)
        cost = max(1.0, float(math.ceil(length_m / 1000.0 * cost_per_km)))
        reason = (f"DGT documented closure: {doc['reason']}" if is_doc else
                  f"CEMS {source['damage_class']} -> {status} (scenario assumption)")
        for u, v, key, _d in segment_edges[sid]:
            impacts.append({"u": u, "v": v, "key": key, "physical_segment_id": sid,
                            "status": status, "multiplier": None if status == "closed" else 1.5,
                            "reopen_cost_units": cost, "reason": reason})
        if source:
            evidence_by_seg[sid]["scenario_status"] = status if not is_doc else "closed_documented"
    assumptions = [
        "Bu, olay anındaki doğrulanmış yol geçiş kaydı değil; OBSERVED yol hasarı ve tarihli resmî kapanışlardan türetilmiş SCENARIO'dur.",
        "DGT 31 Ekim 2024 duyurusunda belirtilen A-7 kapanışı OSM ref alanındaki eşleşen fiziksel segmentlere uygulandı; yol hasarı kaydı ayrı kanıttır.",
        "CEMS hasar sınıfları geçiş durumu değildir: senaryoda Destroyed=kapalı, Damaged=yavaş; ihtiyatlı senaryoda Damaged=kapalı ve Possibly damaged=yavaş varsayıldı.",
        f"CEMS-OSM eşleştirmesi en yakın geometri, {15:g} m üst sınır ve sınıf çatışması dışlama kuralı ile yapıldı.",
        "Yavaş yol çarpanı 1.5 ve birim maliyet max(1, ceil(segment_km)) planlama vekilidir; saha maliyeti/ölçülmüş hız değildir.",
        "Nüfus 2025 WorldPop tahmini, yol ağı güncel OSM'dir; erişim sonuçları retrospektif model tahminidir.",
    ]
    if case == "documented":
        assumptions.append("Bu alt sınır senaryosunda CEMS hasar notları yalnızca harita kanıtı olarak tutulur; ağa etki vermez.")
    scenario_id = {"documented": "cems_emsr773_aoi03_gra_v2_low",
                   "central": "cems_emsr773_aoi03_gra_v2_medium",
                   "cautious": "cems_emsr773_aoi03_gra_v2_high"}[case]
    sc = {"schema_version": SCHEMA_VERSION, "city_id": city.city_id, "scenario_id": scenario_id,
          "scenario_label": rules["label"], "scenario_group": "road_passability",
          "scenario_case": case, "hazard_type": "flood", "kind": "SCENARIO", "network": "drive",
          "severity": {"documented": "low", "central": "medium", "cautious": "high"}[case],
          "valid_time": "2024-10-31", "assumptions": assumptions,
          "source_refs": source_refs, "edge_impacts": impacts,
          "road_evidence": evidence, "disabled_facility_ids": list(disabled_facility_ids or []),
          "facility_impacts": [{"facility_id": f, "status": "disabled",
                                "reason": "hospital outage sensitivity assumption"}
                               for f in (disabled_facility_ids or [])],
          "summary": {**counts, "segments_impacted": len({e["physical_segment_id"] for e in impacts}),
                      "cems_evidence_segments": len(evidence),
                      "hospitals_disabled": len(disabled_facility_ids or [])}}
    validate_flood(FloodScenario.from_dict(sc), city)
    return sc
