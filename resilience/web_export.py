"""Web export (MVP §6): deterministic JSON/GeoJSON for the static web site.

Every JSON carries schema_version, generated_at, kind, source_kinds, provenance;
coordinates are EPSG:4326 with 5 decimals; no NaN/Infinity; each file <= 5 MB;
each file is validated against ``web/schema/*.schema.json``.
"""
from __future__ import annotations

import json
import math
from collections import defaultdict
from pathlib import Path
from pathlib import PurePosixPath
from typing import Any

from jsonschema import Draft202012Validator

from resilience.pipeline import plan_grid
from resilience.readiness import inputs_dir
from resilience.schema import dumps_strict, read_json
from resilience.sources.city import load_city, load_config
from resilience.sources.manifest import sha256_file

EXPORT_VERSION = "1"
MAX_BYTES = 5 * 1024 * 1024
ROOT = Path(__file__).resolve().parents[1]
SCHEMA_DIR = ROOT / "web" / "schema"
MAJOR_HIGHWAYS = {"motorway", "motorway_link", "trunk", "trunk_link", "primary", "primary_link", "secondary",
                  "secondary_link", "arterial"}


class ExportError(ValueError):
    pass


def _r(x: float) -> float:
    return round(float(x), 5)


def _coords(geom: dict[str, Any]) -> dict[str, Any]:
    def walk(c):
        return [_r(c[0]), _r(c[1])] if isinstance(c[0], (int, float)) else [walk(x) for x in c]
    return {"type": geom["type"], "coordinates": walk(geom["coordinates"])}


def _edge_line(G, u, v, d) -> dict[str, Any]:
    g = d.get("geometry")
    if isinstance(g, str) and g:
        from shapely import wkt
        from shapely.geometry import mapping
        return _coords(mapping(wkt.loads(g)))
    return {"type": "LineString", "coordinates": [[_r(G.nodes[u]["x"]), _r(G.nodes[u]["y"])],
                                                  [_r(G.nodes[v]["x"]), _r(G.nodes[v]["y"])]]}


class Exporter:
    def __init__(self, config_path: str | Path, out: str | Path, *, generated_at: str,
                 scenarios_root: str | Path | None = None):
        self.cfg = load_config(config_path)
        self.context_only = bool((self.cfg.get("web") or {}).get("heat_context_only"))
        self.city = None if self.context_only else load_city(config_path)
        self.city_id = self.cfg["city_id"] if self.city is None else self.city.city_id
        self.out = Path(out)
        self.dir = self.out / self.city_id
        self.generated_at = generated_at
        self.src = Path(scenarios_root or Path(self.cfg["_root"]) / "reports" / "scenarios") / self.city_id
        self.base_kinds = [] if self.city is None else sorted(
            {d.kind for d in self.city.manifest.datasets if d.status != "failed"} | {self.city.manifest.kind})
        self.schemas = {p.name.split(".")[0]: json.loads(p.read_text(encoding="utf-8"))
                        for p in SCHEMA_DIR.glob("*.schema.json")}
        self.files: list[str] = []

    # -------------------------------------------------------------- helpers
    def meta(self, kind: str, source_kinds, **provenance) -> dict[str, Any]:
        return {"schema_version": EXPORT_VERSION, "generated_at": self.generated_at, "kind": kind,
                "source_kinds": sorted(set(source_kinds)),
                "provenance": {"city_id": self.city_id, "generator": "scripts/export_web.py", **provenance}}

    def write(self, rel: str, obj: dict[str, Any], schema: str) -> None:
        text = dumps_strict(obj, indent=None, separators=(",", ":"), sort_keys=True) + "\n"
        if len(text.encode("utf-8")) > MAX_BYTES:
            raise ExportError(f"{rel}: {len(text) / 1e6:.1f} MB > 5 MB")
        errors = sorted(Draft202012Validator(self.schemas[schema]).iter_errors(json.loads(text)), key=str)
        if errors:
            e = errors[0]
            raise ExportError(f"{rel}: schema {schema}: {'.'.join(map(str, e.absolute_path))}: {e.message}")
        path = self.dir / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
        self.files.append(rel)

    def fc(self, features, kind, source_kinds, **prov) -> dict[str, Any]:
        return {"type": "FeatureCollection", **self.meta(kind, source_kinds, **prov), "features": features}

    # -------------------------------------------------------------- layers
    def layers(self) -> dict[str, Any]:
        city = self.city
        proxy = bool(self.cfg.get("facilities", {}).get("osm_proxy"))
        core_kind = "SYNTHETIC" if city.manifest.kind == "SYNTHETIC" else "OBSERVED" if self.cfg["sources"].get("osm_boundary") else "SCENARIO"
        self.write("layers/core.geojson", self.fc(
            [{"type": "Feature", "properties": f.get("properties", {}), "geometry": _coords(f["geometry"])}
             for f in city.core["features"]], core_kind,
            self.base_kinds, note="OSM idari ilişki poligonu; belediye kaynağı 403." if proxy else "Core AOI demo dikdörtgeni; idari sınır değildir."), "geojson")

        cell_m = float((self.cfg.get("web") or {}).get("population_cell_m", 500))
        lat0 = sum(city.manifest.core_bbox[1::2]) / 2
        dx, dy = cell_m / (111_320 * math.cos(math.radians(lat0))), cell_m / 110_540
        grid = defaultdict(float)
        for c in city.core_demand():
            grid[(math.floor(c.lon / dx), math.floor(c.lat / dy))] += c.pop_est
        feats = []
        for (i, j), pop in sorted(grid.items()):
            w, s = i * dx, j * dy
            feats.append({"type": "Feature", "properties": {"pop_est": round(pop, 2)}, "geometry": _coords(
                {"type": "Polygon", "coordinates": [[[w, s], [w + dx, s], [w + dx, s + dy], [w, s + dy], [w, s]]]})})
        total = sum(c.pop_est for c in city.core_demand())
        exported = sum(f["properties"]["pop_est"] for f in feats)
        if abs(total - exported) > max(1.0, 1e-6 * total):
            raise ExportError(f"population grid mass not conserved: {total} vs {exported}")
        pop_kind = "SYNTHETIC" if city.manifest.kind == "SYNTHETIC" else "MODEL_ESTIMATE"
        prio_path = self.src / "greening" / "heat_priority.json"
        if prio_path.exists():
            prio = read_json(prio_path)["cells"]
            sums = defaultdict(lambda: [0.0, 0.0])
            for c in city.core_demand():
                if c.cell_id in prio:
                    key = (math.floor(c.lon / dx), math.floor(c.lat / dy))
                    sums[key][0] += prio[c.cell_id]["S"] * c.pop_est
                    sums[key][1] += c.pop_est
            hfeats = []
            for (i, j), (sp, pop) in sorted(sums.items()):
                w, s = i * dx, j * dy
                hfeats.append({"type": "Feature", "properties": {"heat_priority": round(sp / pop, 4) if pop else 0.0,
                                                                 "pop_est": round(pop, 2)},
                               "geometry": _coords({"type": "Polygon", "coordinates": [
                                   [[w, s], [w + dx, s], [w + dx, s + dy], [w, s + dy], [w, s]]]})})
            self.write("layers/heat_priority_grid.geojson", self.fc(
                hfeats, "MODEL_ESTIMATE", ["MODEL_ESTIMATE"] + ([pop_kind] if pop_kind == "SYNTHETIC" else []),
                cell_m=cell_m, note="Nüfus ağırlıklı ortalama ısı önceliği S (0..1); °C değildir."), "geojson")
        self.write("layers/population_grid.geojson", self.fc(
            feats, pop_kind, [pop_kind], cell_m=cell_m, core_total_pop=round(total, 2),
            exported_total_pop=round(exported, 2), note="Core nüfus kütle korunarak grid'e toplandı."), "geojson")

        fac_feats = [{"type": "Feature", "id": f.facility_id, "properties": {
            "facility_id": f.facility_id, "intervention_id": f.facility_id, "type": f.type, "name": f.name,
            "availability": f.availability, "cost_units": f.cost_units, "capacity": f.capacity, "source": f.source,
            "snapped_walk": f.walk_node_id is not None, "snapped_drive": f.drive_node_id is not None},
            "geometry": {"type": "Point", "coordinates": [_r(f.lon), _r(f.lat)]}} for f in city.facilities]
        if proxy:
            original = {f["properties"]["facility_id"]: f["properties"]
                        for f in read_json(city.root / "facilities.geojson")["features"]}
            for f in fac_feats:
                p = original[f["properties"]["facility_id"]]
                f["properties"].update({k: p[k] for k in ("kind", "source_kinds", "source_url", "osm_tag", "limitation")
                                        if k in p})
        self.write("layers/facilities.geojson", self.fc(fac_feats, "SCENARIO" if proxy else "OBSERVED" if pop_kind != "SYNTHETIC" else "SYNTHETIC",
                                                         self.base_kinds), "geojson")

        G = city.walk if proxy else city.drive
        seen, roads = set(), []
        major = not proxy and any(d.get("highway") in MAJOR_HIGHWAYS for *_, d in G.edges(keys=True, data=True))
        if proxy:
            from shapely.geometry import shape
            core_geom = shape(city.core["features"][0]["geometry"])
        for u, v, k, d in G.edges(keys=True, data=True):
            seg = d["physical_segment_id"]
            if seg in seen or (major and d.get("highway") not in MAJOR_HIGHWAYS):
                continue
            seen.add(seg)
            line = _edge_line(G, u, v, d)
            if proxy and not core_geom.intersects(shape(line)):
                continue
            roads.append({"type": "Feature", "properties": {"highway": d.get("highway"), "name": d.get("name")},
                          "geometry": line})
        self.write("layers/roads_major.geojson", self.fc(roads, "OBSERVED" if pop_kind != "SYNTHETIC" else "SYNTHETIC",
                                                          self.base_kinds, filter="major highways" if major else "all"),
                   "geojson")
        has_bexp = False
        bexp_src = inputs_dir(self.cfg) / "building_exposure.geojson"
        if bexp_src.exists():
            bdoc = read_json(bexp_src)
            bfeats = [
                {"type": "Feature", "id": f.get("id"), "properties": f.get("properties") or {},
                 "geometry": _coords(f["geometry"])}
                for f in bdoc.get("features", [])
            ]
            self.write("layers/building_exposure.geojson", self.fc(
                bfeats, "SCENARIO", sorted(set(self.base_kinds) | {"OBSERVED", "SCENARIO"}),
                formula=bdoc.get("formula"), note=bdoc.get("note")), "geojson")
            has_bexp = True
        return {"population_total": total, "population_cells": len(feats), "roads": len(roads),
                "has_building_exposure": has_bexp}

    def urban_heat_grid(self) -> dict[str, Any] | None:
        """Export U-1 inspection grid (LST, NDVI, priority_score) when present and READY."""
        from statistics import median

        from resilience.geo.preprocess import core_polygon
        from resilience.sources.urban_heat_grid import GRID_FORMAT, inspect_heat_grid

        grid_path = inputs_dir(self.cfg) / "urban_heat_grid.geojson"
        if not grid_path.is_file():
            return None
        doc = read_json(grid_path)
        meta = doc.get("metadata") or {}
        if meta.get("format") != GRID_FORMAT:
            return None
        report = inspect_heat_grid(grid_path, core_aoi=core_polygon(self.cfg))
        if report["status"] != "READY":
            return None

        def opt_round(val, digits):
            return None if val is None else round(float(val), digits)

        feats = []
        lsts, ndvis, scores = [], [], []
        for f in doc["features"]:
            p = f["properties"]
            lst_v = opt_round(p.get("lst_c"), 2)
            ndvi_v = opt_round(p.get("ndvi"), 4)
            pop_v = opt_round(p.get("population"), 2)
            prio_v = opt_round(p.get("priority_score"), 4)
            if lst_v is not None:
                lsts.append(lst_v)
            if ndvi_v is not None:
                ndvis.append(ndvi_v)
            if prio_v is not None:
                scores.append(prio_v)
            feats.append({
                "type": "Feature",
                "id": p["cell_id"],
                "properties": {
                    "cell_id": p["cell_id"],
                    "lst_c": lst_v,
                    "ndvi": ndvi_v,
                    "population": pop_v,
                    "priority_score": prio_v,
                    "rank": p.get("rank"),
                    "valid_fraction": opt_round(p.get("valid_fraction"), 4),
                    "flags": list(p.get("flags") or []),
                    "kind": p.get("kind"),
                    "priority_kind": p.get("priority_kind"),
                    "source_kinds": list(p.get("source_kinds") or []),
                },
                "geometry": _coords(f["geometry"]),
            })
        summary = {
            "cells": len(feats),
            "ranked_cells": len(scores),
            "lst_min_c": min(lsts) if lsts else None,
            "lst_median_c": round(float(median(lsts)), 2) if lsts else None,
            "lst_max_c": max(lsts) if lsts else None,
            "ndvi_min": min(ndvis) if ndvis else None,
            "ndvi_median": round(float(median(ndvis)), 4) if ndvis else None,
            "ndvi_max": max(ndvis) if ndvis else None,
            "priority_min": min(scores) if scores else None,
            "priority_max": max(scores) if scores else None,
        }
        source_kinds = sorted(set(doc.get("source_kinds") or []) | {doc["kind"]})
        prov = {
            "format": GRID_FORMAT,
            "source_url": meta.get("source_url"),
            "stac_api_url": meta.get("stac_api_url"),
            "collection": meta.get("collection"),
            "scene_id": meta.get("scene_id"),
            "scene_date": meta.get("scene_date"),
            "sensor": meta.get("sensor"),
            "resolution": meta.get("resolution"),
            "cloud_cover_pct": meta.get("cloud_cover_pct"),
            "cloud_fraction": meta.get("cloud_fraction"),
            "source_crs": meta.get("source_crs"),
            "metric_crs": meta.get("metric_crs"),
            "cell_size_m": meta.get("cell_size_m"),
            "min_valid_fraction": meta.get("min_valid_fraction"),
            "license": meta.get("license"),
            "sha256": report.get("sha256"),
            "weights": meta.get("weights"),
            "weights_label": meta.get("weights_label"),
            "layers": meta.get("layers"),
            "units": {"lst_c": "°C", "ndvi": "-1..1", "priority_score": "boyutsuz z-skor"},
            "summary": summary,
            "limitations": list(meta.get("limitations") or []),
        }
        rel = "layers/urban_heat_grid.geojson"
        self.write(rel, self.fc(feats, doc["kind"], source_kinds, **prov), "geojson")
        return {"layer": rel, "kind": doc["kind"], "source_kinds": source_kinds, **prov}

    # -------------------------------------------------------------- plans
    @staticmethod
    def plan_entry(row: dict[str, Any]) -> dict[str, Any]:
        keep = ("accessible_pop_est", "total_pop", "mapped_pop", "unmapped_pop", "inaccessible_mapped_pop_est",
                "coverage_all_core", "travel_time_reachable_s", "weighted_accessible_pop_est",
                "weighted_total_pop_est", "weighted_coverage")
        comps = []
        for c in row["comparisons"]:
            comps.append({k: c.get(k) for k in ("method", "status", "stop_reason", "spent_units",
                                                "gain_accessible_pop_est", "min_gain_accessible_pop_est",
                                                "max_gain_accessible_pop_est", "weighted_gain_accessible_pop_est",
                                                "completed_runs", "chosen_ids", "runtime_s")})
        return {
            "budget_units": row["budget_units"], "threshold_min": round(row["threshold_s"] / 60, 3),
            "spent_units": row["spent_units"], "status": row["status"], "chosen_ids": row["chosen_ids"],
            "before": {k: row["before"].get(k) for k in keep},
            "disrupted": {k: row["disrupted"].get(k) for k in keep},
            "after": {k: row["after"].get(k) for k in keep},
            "comparisons": comps, "steps": row.get("steps", []), "warnings": row.get("warnings", []),
            "shortlist_policy": row.get("shortlist_policy"), "candidate_count": row.get("candidate_count"),
            "total_candidate_count": row.get("total_candidate_count"),
            "deadline_month": row.get("drought_deadline_month"),
            "drought_alarm_status": row.get("drought_alarm_status"),
            "weighting": row.get("weighting"), "disabled_facility_ids": row.get("disabled_facility_ids", []),
            "capacity_utilization": Exporter._capacity(row.get("capacity_utilization")),
        }

    @staticmethod
    def _capacity(util: dict[str, Any] | None) -> dict[str, Any] | None:
        if not util:
            return None
        rows = [{"facility_id": r["facility_id"], "assigned_pop_est": round(r["assigned_pop_est"], 1),
                 "capacity": r["capacity"],
                 "utilization_ratio": None if r["utilization_ratio"] is None else round(r["utilization_ratio"], 3)}
                for r in util["facilities"] if r["assigned_pop_est"] > 0 or r["capacity"] is not None]
        return {"overloaded_ids": util["overloaded_ids"], "capacity_known_count": util["capacity_known_count"],
                "facilities": rows}

    def plans_doc(self, hazard: str, scenario_id: str, rows: list[dict[str, Any]], **extra) -> dict[str, Any]:
        kinds = sorted({k for r in rows for k in r.get("source_kinds", [])} | {"SCENARIO"})
        return {**self.meta("SCENARIO", kinds, source=f"reports/scenarios/{self.city.city_id}"),
                "city_id": self.city.city_id, "hazard": hazard, "scenario_id": scenario_id,
                "service_type": rows[0]["service_type"] if rows else None,
                "budgets": sorted({r["budget_units"] for r in rows}),
                "thresholds_min": sorted({round(r["threshold_s"] / 60, 3) for r in rows}),
                "result_label": "senaryoda ek erişim kazanan tahmini nüfus",
                "plans": [self.plan_entry(r) for r in rows], **extra}

    def flood(self, sid: str) -> dict[str, Any]:
        base = self.src / "flood" / sid
        sc = read_json(base / "scenario.json")
        plan_path = base / "plans.json"
        if not plan_path.exists() and sc.get("scenario_group") == "hospital_outage_sensitivity" \
                and sc.get("scenario_status") == "NO_FACILITIES_MATCHED":
            # Zero facility outages: reuse central road plans and label the zero-effect case.
            plan_path = self.src / "flood" / "cems_emsr773_aoi03_gra_v2_medium" / "plans.json"
        rows = read_json(plan_path)
        G = self.city.graph(sc.get("network", "drive"))
        groups = {}
        for r in rows:
            groups.update({seg: gid for gid, segs in (r.get("intervention_groups") or {}).items() for seg in segs})
        seen, feats = set(), []
        road_evidence = sc.get("road_evidence") or []
        evidence_by_seg = {str(item["physical_segment_id"]): item for item in road_evidence}
        segment_edge = {}
        for u, v, key, data in G.edges(keys=True, data=True):
            segment_edge.setdefault(str(data["physical_segment_id"]), (u, v, key, data))
        for seg, item in sorted(evidence_by_seg.items()):
            if seg not in segment_edge:
                continue
            u, v, key, data = segment_edge[seg]
            feats.append({"type": "Feature", "id": f"evidence-{seg}", "properties": {
                "layer": "road_damage_evidence", "physical_segment_id": seg,
                "damage_class": item["damage_class"], "match_distance_m": item["match_distance_m"],
                "scenario_status": item.get("scenario_status"), "source_feature_ids": item.get("source_feature_ids", [])},
                "geometry": _edge_line(G, u, v, data)})
        for e in sorted(sc["edge_impacts"], key=lambda x: (x["physical_segment_id"], x["u"], x["v"], x["key"])):
            seg = e["physical_segment_id"]
            if seg in seen or not G.has_edge(e["u"], e["v"], e["key"]):
                continue
            seen.add(seg)
            d = G.edges[e["u"], e["v"], e["key"]]
            feats.append({"type": "Feature", "id": seg, "properties": {
                "physical_segment_id": seg, "intervention_id": groups.get(seg, seg), "status": e["status"],
                "reopen_cost_units": e["reopen_cost_units"], "reason": e["reason"], "name": d.get("name")},
                "geometry": _edge_line(G, e["u"], e["v"], d)})
        extent = []
        for ref in sc.get("source_refs", []):
            rel = isinstance(ref, dict) and ref.get("extent_file")
            if rel and self.city.root and (self.city.root / rel).exists():
                from shapely.geometry import mapping, shape
                for f in read_json(self.city.root / rel).get("features", []):
                    g = shape(f["geometry"]).simplify(0.0002, preserve_topology=True)
                    properties = dict(f.get("properties") or {})
                    properties["layer"] = ref.get("layer", "flood_extent")
                    extent.append({"type": "Feature", "properties": properties, "geometry": _coords(mapping(g))})
        local = inputs_dir(self.cfg) / "hazard_flood.geojson"
        if not extent and local.exists():
            extent = [{"type": "Feature", "properties": {"layer": "flood_extent", **(f.get("properties") or {})},
                       "geometry": _coords(f["geometry"])} for f in read_json(local).get("features", [])]
        ref_kinds = [r.get("kind") for r in sc.get("source_refs", []) if isinstance(r, dict) and r.get("kind")]
        self.write(f"scenarios/flood/{sid}/hazard.geojson",
                   self.fc(extent + feats, "SCENARIO", ref_kinds + ["SCENARIO"], scenario_id=sid,
                           assumptions=sc.get("assumptions", [])), "geojson")
        population_focus = rows[0].get("population_focus") if rows else None
        flood_exposure_analysis = rows[0].get("flood_exposure_analysis") if rows else None
        self.write(f"scenarios/flood/{sid}/plans.json",
                   self.plans_doc("flood", sid, rows, assumptions=sc.get("assumptions", []),
                                  label=sc.get("label") or sc.get("scenario_label"),
                                  variant=sc.get("variant"),
                                  basis_card=sc.get("basis_card"),
                                  population_focus=population_focus,
                                  flood_exposure_analysis=flood_exposure_analysis), "plans")
        return {"scenario_id": sid, "severity": sc.get("severity"),
                "label": sc.get("label") or sc.get("scenario_label"),
                "variant": sc.get("variant"),
                "scenario_group": sc.get("scenario_group"),
                "scenario_case": sc.get("scenario_case"),
                "scenario_status": sc.get("scenario_status"),
                "summary": sc.get("summary", {}),
                "source_kinds": ref_kinds}

    def earthquake(self, sid: str) -> dict[str, Any]:
        base = self.src / "earthquake" / sid
        rows = read_json(base / "plans.json")
        sim = read_json(base / "simulation.json")
        G = self.city.drive
        by_seg = {}
        for u, v, k, d in G.edges(keys=True, data=True):
            by_seg.setdefault(d["physical_segment_id"], (u, v, d))
        feats = [{"type": "Feature", "properties": {"layer": "epicenter", "magnitude": sim["scenario"]["magnitude"],
                                                    "depth_km": sim["scenario"]["depth_km"]},
                  "geometry": {"type": "Point", "coordinates": [_r(sim["scenario"]["lon"]), _r(sim["scenario"]["lat"])]}}]
        must_keep = {st.get("intervention_id") for r in rows for st in r.get("steps", []) if st.get("intervention_id")}
        must_keep |= {cid for r in rows for cid in r.get("chosen_ids", [])}
        probs = sim["segment_probabilities"]
        if len(probs) > 4000:
            priority_p = [p for p in probs if p["physical_segment_id"] in must_keep or p.get("class") == "bridge"]
            keep_ids = {p["physical_segment_id"] for p in priority_p}
            rest = [p for p in probs if p["physical_segment_id"] not in keep_ids]
            rest.sort(key=lambda p: (-float(p.get("closure_probability") or 0.0), -float(p.get("median_pga_g") or 0.0)))
            probs = priority_p + rest[: max(0, 4000 - len(priority_p))]
        for p in probs:
            if p["physical_segment_id"] not in by_seg:
                continue
            u, v, d = by_seg[p["physical_segment_id"]]
            props = {
                "layer": "segment", "physical_segment_id": p["physical_segment_id"],
                "intervention_id": p["physical_segment_id"], "class": p["class"],
                "closure_probability": p["closure_probability"], "median_pga_g": p["median_pga_g"],
                "name": d.get("name"),
            }
            for extra_k in ("neighborhood", "district", "debris_risk_index", "share_5plus_kat", "share_pre1980"):
                if p.get(extra_k) is not None:
                    props[extra_k] = p[extra_k]
            feats.append({"type": "Feature", "id": p["physical_segment_id"], "properties": props,
                          "geometry": _edge_line(G, u, v, d)})
        self.write(f"scenarios/earthquake/{sid}/hazard.geojson", self.fc(
            feats, "SCENARIO", ["SCENARIO"], scenario_id=sid, realizations=sim["realizations"],
            gmpe_status=sim["gmpe"]["status"],
            building_exposure=(sim.get("building_exposure") or {}).get("status")), "geojson")
        self.write(f"scenarios/earthquake/{sid}/plans.json", self.plans_doc(
            "earthquake", sid, rows, scenario=sim["scenario"], realizations=sim["realizations"],
            gmpe=sim["gmpe"], fragility=sim["fragility"],
            building_exposure=sim.get("building_exposure"),
            label=sim["scenario"].get("label"), variant=sim["scenario"].get("variant"),
            basis_card=sim["scenario"].get("basis_card")), "plans")
        return {"scenario_id": sid, "magnitude": sim["scenario"]["magnitude"],
                "label": sim["scenario"].get("label"), "variant": sim["scenario"].get("variant")}

    def greening(self) -> dict[str, Any]:
        base = self.src / "greening" / "greening"
        rows = read_json(base / "plans.json")
        cands = read_json(base / "candidates.json")
        feats = [{"type": "Feature", "id": c["facility_id"], "properties": {
            "facility_id": c["facility_id"], "intervention_id": c["facility_id"], "name": c["name"],
            "intervention_type": c.get("intervention_type"), "area_m2": c.get("area_m2"),
            "cost_units": c["cost_units"], "source": c["source"], "snapped_walk": c["snapped_walk"]},
            "geometry": {"type": "Point", "coordinates": [_r(c["lon"]), _r(c["lat"])]}} for c in cands]
        kinds = sorted({"MODEL_ESTIMATE"} | {"SYNTHETIC" for c in cands if c["source"] == "SYNTHETIC"})
        self.write("scenarios/greening/greening/candidates.geojson", self.fc(feats, "SCENARIO", kinds + ["SCENARIO"]),
                   "geojson")
        self.write("scenarios/greening/greening/plans.json", self.plans_doc(
            "greening", "greening", rows, no_temperature_claim=rows[0].get("no_temperature_claim"),
            drought_conflict=rows[0].get("drought_conflict", False),
            weighted_note="Ağırlıklı kapsama = Σ ısı önceliği S_i x nüfus_i; boyutsuz öncelik birimi."), "plans")
        return {"scenario_id": "greening", "drought_conflict": rows[0].get("drought_conflict", False),
                "candidates": len(cands)}

    def heat(self) -> dict[str, Any]:
        base = self.src / "heat" / "heat"
        rows = read_json(base / "plans.json")
        if (base / "proxy_access.json").exists():
            proxy = read_json(base / "proxy_access.json")
            rel = "scenarios/heat/heat/access.geojson"
            features = [{"type": "Feature", "id": cell.cell_id,
                         "properties": {"cell_id": cell.cell_id, "pop_est": cell.pop_est,
                                        "access_by_plan": {key: status[cell.cell_id] for key, status in proxy["maps"].items()}},
                         "geometry": {"type": "Point", "coordinates": [_r(cell.lon), _r(cell.lat)]}}
                        for cell in self.city.core_demand()]
            self.write(rel, self.fc(features, "SCENARIO", ["OBSERVED", "MODEL_ESTIMATE", "SCENARIO"],
                                    note="Core erişim senaryosu; temsil noktaları, kapasitesiz OSM proxy."), "geojson")
            u4_comp = proxy.get("u4_weighted_comparison")
            weighted_note = (
                f"Isı ağırlıklı (SCENARIO): {u4_comp['ui_summary']}; {u4_comp['weighted_metric_label']}."
                if u4_comp
                else "Üniform ağırlık ve kapasitesiz OSM proxy erişim tahmini."
            )
            self.write("scenarios/heat/heat/plans.json", self.plans_doc(
                "heat", "heat", rows, access_basis="osm_proxy", access_layer=rel,
                assumptions=proxy["scenario"]["assumptions"],
                weighted_note=weighted_note,
                **({"u4_weighted_comparison": u4_comp} if u4_comp else {})), "plans")
            return {"scenario_id": "heat", "access_basis": "osm_proxy", "access_layer": rel}
        fc = read_json(base / "forecast.json")
        self.write("scenarios/heat/heat/forecast.json", {
            **self.meta(fc.get("kind", "FORECAST"), [fc.get("kind", "FORECAST")], provider=fc.get("provider"),
                        model=fc.get("model"), fetched_at=fc.get("fetched_at"), note=fc.get("note")),
            "daily": fc.get("daily", []), "temperature_unit": fc.get("temperature_unit", "°C")}, "forecast")
        self.write("scenarios/heat/heat/plans.json", self.plans_doc(
            "heat", "heat", rows, weighted_note="Ağırlıklı kapsama boyutsuz öncelik birimidir; kişi sayısı değildir."),
            "plans")
        return {"scenario_id": "heat", "forecast_kind": fc.get("kind")}

    def drought(self) -> dict[str, Any] | None:
        base = self.src / "drought" / "drought_water"
        status = read_json(base / "status.json")
        if status.get("readiness") == "MISSING":
            return {"scenario_id": "drought_water", "readiness": "MISSING", "reason": status.get("reason")}
        kinds = status.get("source_kinds", ["FORECAST"])
        fc_doc = {**self.meta("FORECAST", kinds, readiness=status["readiness"]),
                  **{k: status.get(k) for k in ("readiness", "reason", "rainfall", "spi", "rainfall_forecast",
                                                "reservoir", "current_fill_pct", "current_month", "current_level",
                                                "fill_forecast", "time_to_levels", "alarm_levels",
                                                "alarm_levels_note", "alarm_status")}}
        if (base / "variants.json").exists():
            fc_doc["variants"] = read_json(base / "variants.json").get("variants", [])
        self.write("scenarios/drought/drought_water/forecast.json", fc_doc, "forecast")
        bt = {**self.meta("FORECAST", kinds),
              "rainfall": status.get("rainfall_backtest"), "reservoir": status.get("fill_backtest"),
              "note": "Kayan başlangıçlı sınama: her başlangıçta model yalnız geçmişi görür."}
        self.write("scenarios/drought/drought_water/backtest.json", bt, "backtest")
        if (base / "plans.json").exists():
            self.write("scenarios/drought/drought_water/plans.json", self.plans_doc(
                "drought", "drought_water", read_json(base / "plans.json"),
                weighted_note="Ağırlık planlama seviyesini gösterir; litre/kişi veya kesinti tarihi değildir."),
                "plans")
        return {"scenario_id": "drought_water", "readiness": status["readiness"],
                "has_plans": (base / "plans.json").exists()}

    def _default_cases(self, scenarios: dict[str, list]) -> dict[str, str]:
        defaults: dict[str, str] = {}
        top = self.cfg.get("default_cases") or {}
        for hazard, items in scenarios.items():
            ids = [x["scenario_id"] for x in items if x and x.get("scenario_id")]
            if not ids:
                continue
            wanted = top.get(hazard) or (self.cfg.get(hazard) or {}).get("default_case")
            defaults[hazard] = wanted if wanted in ids else ids[0]
        return defaults

    def validate_geometry_refs(self) -> list[str]:
        """Resolve every steps[].geometry_ref in exported plans.json and action_plan.json."""
        key_cache: dict[str, set[str]] = {}

        def layer_keys(rel: str) -> set[str] | None:
            if rel in key_cache:
                return key_cache[rel]
            p = self.dir / rel
            if not p.exists():
                return None
            doc = read_json(p)
            keys: set[str] = set()
            for feat in doc.get("features", []):
                if feat.get("id") is not None:
                    keys.add(str(feat["id"]))
                props = feat.get("properties") or {}
                for field in ("intervention_id", "facility_id", "physical_segment_id"):
                    if props.get(field) is not None:
                        keys.add(str(props[field]))
            key_cache[rel] = keys
            return keys

        unresolved: list[str] = []
        plan_files = [f for f in self.files if f.endswith("/plans.json")]
        for rel in plan_files:
            doc = read_json(self.dir / rel)
            for p in doc.get("plans", []):
                for st in p.get("steps", []):
                    ref = st.get("geometry_ref")
                    if not ref or "#" not in ref:
                        unresolved.append(f"{rel}: step {st.get('intervention_id')} missing geometry_ref ({ref!r})")
                        continue
                    layer_rel, frag = ref.split("#", 1)
                    keys = layer_keys(layer_rel)
                    if keys is None or frag not in keys:
                        unresolved.append(f"{rel}: unresolved geometry_ref {ref!r}")
        if "action_plan.json" in self.files:
            act = read_json(self.dir / "action_plan.json")
            for sec in list(act.get("preparedness", [])) + list(act.get("response", [])):
                for st in sec.get("steps", []):
                    ref = st.get("geometry_ref")
                    if not ref or "#" not in ref:
                        unresolved.append(f"action_plan.json: step {st.get('intervention_id')} missing geometry_ref")
                        continue
                    layer_rel, frag = ref.split("#", 1)
                    keys = layer_keys(layer_rel)
                    if keys is None or frag not in keys:
                        unresolved.append(f"action_plan.json: unresolved geometry_ref {ref!r}")
        if unresolved:
            raise ExportError("Geometri referansı çözülemedi: " + "; ".join(unresolved[:10]))
        return unresolved

    # -------------------------------------------------------------- run
    def heat_context(self, *, full: bool = False) -> dict[str, Any]:
        """Export B-1/B-2 reports without constructing a spatial city package."""
        reports = Path(self.cfg["paths"]["reports_dir"])
        readiness_path = Path(self.cfg["_root"]) / "reports" / "readiness" / f"{self.city_id}.json"
        paths = {"heat_card": reports / "heat_card.json", "data_status": reports / "data_status.json",
                 "readiness": readiness_path}
        docs = {}
        references = {}
        for name, path in paths.items():
            if not path.is_file():
                raise ExportError(f"{name} raporu eksik: {path}")
            doc = read_json(path)
            if doc.get("schema_version") != "2" or doc.get("city_id") != self.city_id:
                raise ExportError(f"{name}: şehir veya rapor sözleşmesi uyuşmuyor")
            docs[name] = doc
            references[name] = {"file": path.name, "schema_version": doc["schema_version"],
                                "generated_at": doc["generated_at"], "sha256": sha256_file(path)}
        card, status, readiness = docs["heat_card"], docs["data_status"], docs["readiness"]
        observation = card["heat_observation"]
        health = card["health_context"]
        modules = dict(readiness["modules"])
        for name, section in (("heat_observation", observation), ("health_context", health)):
            modules[name] = {"status": section["status"], "reason": section.get("reason"),
                             "needs": [], "data_kinds": section["source_kinds"]}
        failures = [source for source in status["provenance"] if source["readiness"] == "MISSING"]
        access = {**card["cooling_access"], "status": modules["heat"]["status"] if full else "MISSING",
                  "city_data_status": status["status"],
                  "reason": (modules["heat"].get("reason") if full else modules["city"].get("reason")) or card["cooling_access"]["reason"],
                  "source_failures": failures}
        if full:
            access["source_kinds"] = ["OBSERVED", "MODEL_ESTIMATE", "SCENARIO"]
        else:
            modules["heat"] = {"status": "MISSING", "reason": access["reason"],
                               "needs": modules["heat"].get("needs", [])}
        kinds = sorted(set(card["source_kinds"]) | set(status["source_kinds"]))
        meta = self.meta("SCENARIO", kinds, reports=references)
        self.write("readiness.json", {**meta, "modules": modules}, "readiness")
        self.write("heat_context.json", {
            **meta, "city_id": self.city_id, "name": self.cfg.get("name", self.city_id), "context_only": not full,
            "heat_observation": observation, "cooling_access": access, "health_context": health,
            "sources": [*card["provenance"], *status["provenance"]],
            "limitations": [*observation["limitations"], *health.get("limitations", []),
                            status["coverage_scope"]["kpi_scope"],
                            "OSM proxy erişimi; resmî sığınak listesi 403." if full else
                            "Serinlemeye erişim için şehir paketi ve B-3 hesaplaması gerekli."],
            "files": ["heat_context.json", "readiness.json"],
        }, "heat_context")
        return {"city_id": self.city_id, "files": sorted(self.files)}

    def run(self) -> dict[str, Any]:
        if self.context_only:
            return self.heat_context()
        if not self.src.exists():
            raise ExportError(f"{self.src} yok; önce scripts/run_scenarios.py çalıştırın")
        readiness = read_json(self.src / "readiness.json")
        run_summary = read_json(self.src / "run_summary.json") if (self.src / "run_summary.json").exists() else {}
        proxy = bool(self.cfg.get("facilities", {}).get("osm_proxy"))
        stats = self.layers()
        uhi_grid = self.urban_heat_grid()
        scenarios: dict[str, list] = {"flood": [], "earthquake": [], "heat": [], "drought": [], "greening": []}
        for sid_dir in sorted((self.src / "flood").glob("*/scenario.json")):
            scenarios["flood"].append(self.flood(sid_dir.parent.name))
        for sid_dir in sorted((self.src / "earthquake").glob("*/plans.json")):
            scenarios["earthquake"].append(self.earthquake(sid_dir.parent.name))
        if (self.src / "heat" / "heat" / "plans.json").exists():
            scenarios["heat"].append(self.heat())
        if (self.src / "drought" / "drought_water" / "status.json").exists():
            scenarios["drought"].append(self.drought())
        if (self.src / "greening" / "greening" / "plans.json").exists():
            scenarios["greening"].append(self.greening())
        if proxy:
            self.heat_context(full=True)
        else:
            self.write("readiness.json", {**self.meta(readiness.get("kind", "SCENARIO"), self.base_kinds),
                                          "modules": readiness["modules"]}, "readiness")
        action = read_json(self.src / "action_plan.json")
        action.update(self.meta("SCENARIO", action.get("source_kinds", ["SCENARIO"]),
                                **action.get("provenance", {})))
        self.write("action_plan.json", action, "action_plan")
        has_whatif = False
        if (self.src / "whatif.json").exists():
            wi = read_json(self.src / "whatif.json")
            wi_kind = "SYNTHETIC" if self.city.manifest.kind == "SYNTHETIC" else "SCENARIO"
            wi_sources = sorted(set(self.base_kinds) | {"SCENARIO"})
            self.write("whatif.json", {**self.meta(wi_kind, wi_sources), **wi}, "whatif")
            has_whatif = True
        self.validate_geometry_refs()
        city = self.city
        w, s, e, n = city.manifest.core_bbox
        network = "walk" if proxy else "drive"
        pop = city.population_summary(network)
        snap = city.snap_summary(network)
        run_id = f"{city.city_id}-{self.generated_at[:19].replace(':', '')}"
        sources = [{"id": d.id, "kind": d.kind, "url": d.url, "version": d.version, "license": d.license,
                    "units": d.units, "resolution": d.resolution, "status": d.status,
                    "limitations": d.limitations} for d in city.manifest.datasets]
        if proxy:
            contextual = read_json(self.dir / "heat_context.json")
            sources = list({s["id"]: s for s in [*sources, *contextual["sources"]]}.values())
        self.write("city.json", {
            **self.meta(city.manifest.kind, self.base_kinds, run_id=run_id), "city_id": city.city_id,
            "run_id": run_id, "has_whatif": has_whatif,
            "has_building_exposure": bool(stats.get("has_building_exposure")),
            "name": self.cfg.get("name", city.city_id), "bbox": [_r(w), _r(s), _r(e), _r(n)],
            "center": [_r((w + e) / 2), _r((s + n) / 2)], "population_year": city.manifest.population_year,
            "default_cases": self._default_cases(scenarios),
            "summary": {"core_total_pop": pop["total_pop"], f"core_mapped_pop_{network}": pop["mapped_pop"],
                        f"core_unmapped_pop_{network}": pop["unmapped_pop"], f"snap_{network}": snap,
                        "drive_nodes": len(city.drive), "drive_edges": city.drive.number_of_edges(),
                        "walk_nodes": len(city.walk), "walk_edges": city.walk.number_of_edges(),
                        "facility_counts": {t: len(city.facilities_of(t)) for t in sorted({f.type for f in city.facilities})},
                        **stats},
            "plan_grid": plan_grid(self.cfg), "scenarios": scenarios,
            "run_params": {"use_timesfm": run_summary.get("use_timesfm"),
                           "intervention_costs": run_summary.get("intervention_costs") or {}},
            "sources": sources,
            **({"heat_context_file": "heat_context.json", "network": "walk"} if proxy else {}),
            **({"urban_heat_grid_layer": uhi_grid["layer"], "urban_heat_grid_meta": uhi_grid} if uhi_grid else {}),
            "limitations": city.manifest.notes + [
                "Sonuçlar senaryo altında tahmindir; gerçek olay anındaki erişim kaybı ölçümü değildir.",
                "Kurtarılan kişi, önlenen ölüm veya hizmet garantisi iddia edilmez."],
            "files": sorted(self.files)}, "city")
        return {"city_id": city.city_id, "files": sorted(self.files)}


def update_index(out: Path, generated_at: str) -> dict[str, Any]:
    cities = []
    context_kinds = set()
    for city_json in sorted(out.glob("*/city.json")):
        c = read_json(city_json)
        r = read_json(city_json.parent / "readiness.json")
        cities.append({"city_id": c["city_id"], "name": c["name"], "kind": c["kind"], "center": c["center"],
                       "readiness": {k: v["status"] for k, v in r["modules"].items()}})
        if c.get("heat_context_file"):
            context_kinds.update(c["source_kinds"])
    for context_path in sorted(out.glob("*/heat_context.json")):
        if (context_path.parent / "city.json").exists():
            continue  # Tam şehir export'u hazır olduğunda ayrı bağlam görünümünün yerini alır.
        c = read_json(context_path)
        r = read_json(context_path.parent / "readiness.json")
        cities.append({"city_id": c["city_id"], "name": c["name"], "kind": c["kind"],
                       "center": None, "context_only": True,
                       "readiness": {k: v["status"] for k, v in r["modules"].items()}})
        context_kinds.update(c["source_kinds"])
    cities.sort(key=lambda c: c["city_id"])
    index = {"schema_version": EXPORT_VERSION, "generated_at": generated_at, "kind": "SCENARIO",
             "source_kinds": sorted({c["kind"] for c in cities} | {"SCENARIO"} | context_kinds),
             "provenance": {"generator": "scripts/export_web.py"}, "cities": cities}
    schema = json.loads((SCHEMA_DIR / "index.schema.json").read_text(encoding="utf-8"))
    Draft202012Validator(schema).validate(index)
    (out / "index.json").write_text(dumps_strict(index, indent=None, separators=(",", ":"), sort_keys=True) + "\n",
                                    encoding="utf-8", newline="\n")
    return index


def export_city(config_path: str | Path, out: str | Path, *, generated_at: str,
                scenarios_root: str | Path | None = None) -> dict[str, Any]:
    out_path = Path(out)
    city_id = str(load_config(config_path)["city_id"])
    city_dir = out_path / city_id
    previous_files: list[str] = []
    previous_manifest = city_dir / "city.json"
    if previous_manifest.exists():
        try:
            previous_files = list(read_json(previous_manifest).get("files", []))
        except (OSError, ValueError, TypeError):
            # A corrupt/older manifest is not permission to remove unknown files.
            previous_files = []

    result = Exporter(config_path, out_path, generated_at=generated_at, scenarios_root=scenarios_root).run()
    update_index(out_path, generated_at)

    current_files = set(result["files"])
    removed = 0
    city_root = city_dir.resolve()
    for rel in sorted(set(previous_files) - current_files):
        relative = PurePosixPath(str(rel))
        if relative.is_absolute() or not relative.parts or any(part in {".", ".."} for part in relative.parts):
            continue
        stale_path = city_dir.joinpath(*relative.parts)
        if stale_path.is_symlink():
            stale_path.unlink()
            removed += 1
        elif stale_path.is_file() and stale_path.resolve().is_relative_to(city_root):
            stale_path.unlink()
            removed += 1
    result["removed_stale_files"] = removed
    return result
