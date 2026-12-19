"""OSM parks/squares and documented walking-node proxies for cooling access."""

from collections import defaultdict
from pathlib import Path

from shapely.geometry import Point

from resilience.access import calculate_access
from resilience.geo.preprocess import snap_facilities, to_metric
from resilience.schema import Facility
from resilience.sources.osm import _val, load_pois
from resilience.sources.manifest import sha256_file


LIMITATION = "OSM_proxy: park/bahçe veya yaya düğümü; resmî belediye iklim sığınağı değildir. Açıklık, gölge ve kapasite yerinde doğrulanmadı."
RESTRICTED = {"private", "no", "customers", "permit", "members", "destination"}


def cooling_proxies(path: Path, core, graphs, cells, cfg):
    """Use mapped POIs and actual graph nodes; candidates target unmet core demand."""
    walk = graphs["walk"]
    metric_crs = cfg["metric_crs"]
    threshold = cfg["plan_grid"]["default_threshold_min"] * 60
    synthetic = cfg.get("kind") == "SYNTHETIC"
    observed, scenario = ("SYNTHETIC", "SYNTHETIC") if synthetic else ("OBSERVED", "SCENARIO")
    report = {"path": path.name, "kind": scenario, "status": "MISSING", "reason": None,
              "sha256": None, "source_kinds": [], "records": [], "errors": [],
              "policy": "Mevcut yaya erişiminde eksik kalan core nüfusu hedefleyen OSM meydanları ve yoğun talep düğümleri; aday maliyeti 1 senaryo birimi.",
              "threshold_s": threshold, "limitations": [LIMITATION, "Erişim modeli tek temsil noktası kullanır; giriş/çalışma saati modeli yoktur."]}
    if not path.is_file():
        report["reason"] = "OSM park/bahçe/meydan dosyası eksik."
        return [], report
    df = load_pois(path).to_crs("EPSG:4326")
    report["sha256"] = sha256_file(path)
    existing, squares, park_geometries = [], [], []
    metadata = {}
    source_date = cfg["sources"]["osm"].get("snapshot_date")
    for _, row in df.sort_values(["element", "id"]).iterrows():
        osm_id = f"{row['element']}/{row['id']}"
        if _val(row, "access") in RESTRICTED or _val(row, "fee") == "yes":
            report["errors"].append({"source_id": osm_id, "reason": "OSM erişim/ücret etiketi kamusal proxy için uygun değil."})
            continue
        geom = row.geometry
        if geom is None or geom.is_empty or not geom.is_valid or not geom.intersects(core):
            report["errors"].append({"source_id": osm_id, "reason": "Geometri geçersiz veya core dışında."})
            continue
        geom = geom.intersection(core)
        point = geom.representative_point()
        is_park = _val(row, "leisure") in {"park", "garden"}
        if not is_park and _val(row, "place") != "square":
            continue
        fid = f"osm_{row['element']}_{row['id']}"
        if fid in metadata:
            continue
        f = Facility(fid, "cooling_existing" if is_park else "cooling_candidate",
                     point.x, point.y, None, None, "assumed", None, None if is_park else 1.0,
                     "OSM_proxy", _val(row, "name") or fid)
        metadata[fid] = {"kind": observed if is_park else scenario, "source_url": f"https://www.openstreetmap.org/{osm_id}",
                         "source_date": source_date, "accessibility": _val(row, "access") or "unknown; kamusal proxy varsayımı",
                         "active_season": None, "days": None, "hours": _val(row, "opening_hours"),
                         "osm_tag": _val(row, "leisure") if is_park else "place=square",
                         "limitation": LIMITATION}
        if is_park:
            existing.append(f)
            park_geometries.append(geom)
        else:
            squares.append(f)

    snap_facilities(existing + squares, graphs, cfg["snap_max_m"], metric_crs)
    occupied = {f.walk_node_id for f in existing if f.walk_node_id is not None}
    candidates = []
    seen = set(occupied)
    for f in squares:
        if f.walk_node_id is None or f.walk_node_id in seen or any(g.covers(Point(f.lon, f.lat)) for g in park_geometries):
            report["errors"].append({"source_id": f.facility_id, "reason": "Aday eşlenemedi veya mevcut park/yaya düğümüyle çakıştı."})
            continue
        candidates.append(f)
        seen.add(f.walk_node_id)

    baseline = calculate_access({"demand": cells, "facilities": existing}, walk, "cooling", threshold)
    unmet = defaultdict(float)
    for row in baseline["cell_access"].values():
        if not row["unmapped"] and not row["accessible"]:
            unmet[row["node_id"]] += row["pop_est"]
    selected_points = [to_metric(Point(f.lon, f.lat), metric_crs) for f in candidates]
    for node, pop in sorted(unmet.items(), key=lambda item: (-item[1], item[0])):
        if len(candidates) >= 60:
            break
        if node in seen:
            continue
        data = walk.nodes[node]
        point = Point(data["x"], data["y"])
        metric = to_metric(point, metric_crs)
        if not core.covers(point) or any(g.covers(point) for g in park_geometries):
            continue
        if any(metric.distance(p) < 60 for p in selected_points):
            continue
        fid = f"osm_walk_candidate_{node}"
        f = Facility(fid, "cooling_candidate", point.x, point.y, None, node, "assumed", None, 1.0,
                     "OSM_proxy", f"OSM yaya düğümü {node} gölge adayı")
        candidates.append(f)
        seen.add(node)
        selected_points.append(metric)
        metadata[fid] = {"kind": scenario, "source_url": f"https://www.openstreetmap.org/node/{node}",
                         "source_date": source_date, "accessibility": "Yaya grafında; fiziksel uygunluk unknown",
                         "active_season": None, "days": None, "hours": None,
                         "osm_tag": "walk_network_node", "unmet_node_pop_est": pop, "limitation": LIMITATION}
    facilities = existing + candidates
    report["records"] = [{"facility_id": f.facility_id, "type": f.type, "name": f.name, "lon": f.lon, "lat": f.lat,
                          "source": f.source, "capacity": f.capacity, "cost_units": f.cost_units,
                          "availability": f.availability, "walk_node_id": f.walk_node_id,
                          **metadata[f.facility_id]} for f in facilities]
    report["source_kinds"] = sorted({r["kind"] for r in report["records"]})
    report["rows_read"] = len(df)
    report["valid_rows"] = len(facilities)
    report["existing_count"] = len(existing)
    report["candidate_count"] = len(candidates)
    report["walk_mapped"] = sum(f.walk_node_id is not None for f in facilities)
    report["walk_unmapped"] = len(facilities) - report["walk_mapped"]
    report["status"] = "DEGRADED" if occupied and candidates else "MISSING"
    report["reason"] = LIMITATION if report["status"] == "DEGRADED" else "Yaya ağına eşlenen mevcut proxy veya aday yok."
    return facilities, report
