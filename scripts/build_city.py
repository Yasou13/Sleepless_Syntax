"""Ham veriden şehir paketini ve sel senaryolarını üretir (kişi 1).

Kullanım:
    python scripts/build_city.py --city configs/valencia_south.yaml [--no-flood]

Girdi (scripts/fetch_data.py çıktısı, data/raw/<city_id>/):
  worldpop_clip.tif veya tam WorldPop tif, osm_{drive,walk}_raw.graphml, osm_pois.geojson,
  cems/<EMSR773 ZIP> (yoksa SYNTHETIC sel fallback'i).
Çıktı: data/processed/<city_id>/ (manifest.json, core.geojson, drive.graphml, walk.graphml,
  demand.geojson, facilities.geojson, hazards/flood/*.json, hazards/flood_extent/*.geojson)
  ve reports/member1/{qc_report.json, qc_report.md, data_manifest.json}.
Paket sonunda load_city ile yeniden yüklenip doğrulanır. Ham veri yoksa sahte paket ÜRETİLMEZ.
"""
from __future__ import annotations

import argparse
import math
import sys
import time
from pathlib import Path
from typing import Any

import networkx as nx

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    import resource
except ImportError:  # Windows does not provide the POSIX resource module.
    resource = None

from resilience.geo.graph import graph_stats, prepare_graph
from resilience.geo.preprocess import (
    buffered_polygons, core_polygon, snap_demand, snap_facilities, to_metric,
)
from resilience.schema import CityBundle, ContractError, DatasetRecord, read_json, write_json
from resilience.sources.city import load_city, load_config, load_flood_scenario, save_city
from resilience.sources.manifest import FetchLog, build_manifest, dataset_record, utc_now


class BuildError(RuntimeError):
    pass


def _rss_mb() -> float | None:
    if resource is not None:
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        divisor = 1024 * 1024 if sys.platform == "darwin" else 1024
        return round(peak / divisor, 1)
    if sys.platform != "win32":
        return None

    from ctypes import POINTER, Structure, WinDLL, byref, c_size_t, sizeof
    from ctypes.wintypes import BOOL, DWORD, HANDLE

    class ProcessMemoryCounters(Structure):
        _fields_ = [
            ("cb", DWORD), ("PageFaultCount", DWORD),
            ("PeakWorkingSetSize", c_size_t), ("WorkingSetSize", c_size_t),
            ("QuotaPeakPagedPoolUsage", c_size_t), ("QuotaPagedPoolUsage", c_size_t),
            ("QuotaPeakNonPagedPoolUsage", c_size_t), ("QuotaNonPagedPoolUsage", c_size_t),
            ("PagefileUsage", c_size_t), ("PeakPagefileUsage", c_size_t),
        ]

    counters = ProcessMemoryCounters()
    counters.cb = sizeof(counters)
    kernel32 = WinDLL("Kernel32.dll")
    kernel32.GetCurrentProcess.restype = HANDLE
    psapi = WinDLL("Psapi.dll")
    psapi.GetProcessMemoryInfo.argtypes = [HANDLE, POINTER(ProcessMemoryCounters), DWORD]
    psapi.GetProcessMemoryInfo.restype = BOOL
    if not psapi.GetProcessMemoryInfo(kernel32.GetCurrentProcess(), byref(counters), counters.cb):
        return None
    return round(counters.PeakWorkingSetSize / (1024 * 1024), 1)


def _population_file(cfg: dict[str, Any], raw: Path) -> tuple[Path, dict[str, Any]] | None:
    src = cfg["sources"]["population"]
    for p, rec in ((raw / "worldpop_clip.tif", src), (raw / Path(src["url"]).name, src),
                   *((raw / Path(fb["url"]).name, fb) for fb in src.get("fallbacks") or [])):
        if p.exists():
            return p, rec
    return None


def _raw_graph(cfg: dict[str, Any], raw: Path, net: str, buf_ll: Any) -> tuple[Any, str]:
    from resilience.sources import osm
    p = raw / f"osm_{net}_raw.graphml"
    if p.exists():
        return osm.load_raw_graph(p), str(p)
    pbf_url = cfg["sources"]["osm"].get("geofabrik_url")
    pbf = raw / Path(pbf_url).name if pbf_url else None
    if pbf is not None and pbf.exists():
        try:
            return osm.raw_graph_from_pbf(pbf, net, buf_ll), str(pbf)
        except ImportError as exc:
            raise BuildError(f"{pbf} var ama okunamadı (osmium python paketi gerekir): {exc}") from None
    raise BuildError(f"{net} ham grafı yok: {p} (önce scripts/fetch_data.py --only osm)")


def build(cfg: dict[str, Any], *, with_flood: bool = True, qc: dict[str, Any] | None = None
          ) -> dict[str, Any]:
    """Paketi üretir. qc verilirse adım bilgileri ona yazılır (hata olsa bile çağıran raporlar)."""
    from resilience.sources import osm
    from resilience.sources.population import aggregate_population, clip_population, population_cells

    t_start = time.time()
    paths = cfg["paths"]
    raw, out = Path(paths["raw_dir"]), Path(paths["processed_dir"])
    mcrs = cfg["metric_crs"]
    qc = qc if qc is not None else {}
    config_path = cfg.get("_config_path")
    if cfg.get("source_audit") and config_path:
        config_path = Path(config_path).name
    qc.update({"city_id": cfg["city_id"], "status": "running", "started_utc": utc_now(),
               "config": config_path, "steps": {}, "warnings": []})
    records = []
    synthetic = cfg.get("kind") == "SYNTHETIC"
    proxy = bool(cfg.get("facilities", {}).get("osm_proxy"))
    source_boundary = cfg["sources"].get("osm_boundary")
    boundary_note = ("OSM relation kaynak poligonu; resmî belediye idari sınırı 403 nedeniyle kullanılamadı."
                     if source_boundary else "Core AOI demo dikdörtgenidir, idari sınır değildir.")
    notes = [boundary_note,
             f"Buffer {cfg.get('buffer_m')} m: yollar/tesisler buffer içinden de alındı; "
             "metrikler yalnız in_core=true hücreler içindir.",
             cfg.get("data_years_note",
                     "Veri yılları farklı: nüfus 2025 (model), OSM güncel, sel 2024 -> retrospektif senaryo.")]
    if not cfg["sources"].get("flood"):
        qc["warnings"].append("Sel modülü MISSING: config'te sel kaynağı yok.")
    if cfg.get("source_audit"):
        from resilience.sources.city_data_status import record_reported_failures, source_records

        log = FetchLog(Path(paths["reports_dir"]) / "fetch_log.json")
        record_reported_failures(cfg, log)
        blocked_ids = {r["id"] for r in cfg["source_audit"]["blocked_sources"]}
        if source_boundary:
            blocked_ids.add(source_boundary["id"])
        blocked_ids.update(r["id"] for r in cfg["source_audit"].get("additional_sources", []))
        records.extend(DatasetRecord.from_dict(r) for r in source_records(cfg, log) if r["id"] in blocked_ids)

    def step(name: str, t0: float, **info: Any) -> None:
        qc["steps"][name] = {"seconds": round(time.time() - t0, 2), "max_rss_mb": _rss_mb(), **info}

    from resilience.sources.urban_heat_grid import inspect_heat_grid

    core_ll = core_polygon(cfg) if cfg.get("core_bbox") is not None else None
    grid_path = Path(paths.get("inputs_dir") or Path(cfg.get("_root", ".")) / "data" / "inputs" / cfg["city_id"]) / "urban_heat_grid.geojson"
    grid_report = inspect_heat_grid(grid_path, core_aoi=core_ll)
    if cfg.get("_root") and grid_path.is_relative_to(Path(cfg["_root"])):
        grid_report["expected_path"] = grid_path.relative_to(cfg["_root"]).as_posix()
    if grid_report["status"] == "READY" and grid_report.get("format") == "urban_heat_grid_u1":
        grid_doc = read_json(grid_path)
        gmeta = grid_doc.get("metadata") or {}
        rec_id = "landsat_c2_l2_urban_heat_grid" if gmeta.get("collection") == "landsat-c2-l2" else "urban_heat_grid"
        rec_kind = "SYNTHETIC" if grid_doc.get("kind") == "SYNTHETIC" else "OBSERVED"
        scene_id = gmeta.get("scene_id")
        scene_date = gmeta.get("scene_date")
        version = f"{scene_id} ({scene_date})" if scene_id and scene_date else scene_date
        records.append(dataset_record(
            rec_id,
            kind=rec_kind,
            status="downloaded" if gmeta.get("source_url") else "derived",
            url=gmeta.get("source_url"),
            version=version,
            units="°C (LST), dimensionless -1..1 (NDVI)",
            resolution=gmeta.get("resolution"),
            license=gmeta.get("license"),
            path=grid_path,
            limitations=list(gmeta.get("limitations") or []),
        ))
        grid_report["provenance"] = {
            "id": rec_id,
            "name": "Landsat Collection 2 Level-2 (Planetary Computer STAC) — LST & NDVI"
            if gmeta.get("collection") == "landsat-c2-l2" else "Urban heat grid (LST & NDVI)",
            "url": gmeta.get("source_url"),
            "catalog_url": gmeta.get("stac_api_url"),
            "collection": gmeta.get("collection"),
            "scene_id": scene_id,
            "scene_date": scene_date,
            "version": version,
            "sensor": gmeta.get("sensor"),
            "units": "°C (LST), dimensionless -1..1 (NDVI)",
            "resolution": gmeta.get("resolution"),
            "crs": f"EPSG:4326 (export); {gmeta.get('metric_crs')} (grid)"
            + (f"; {gmeta.get('source_crs')} (scene)" if gmeta.get("source_crs") else ""),
            "kind": rec_kind,
            "output_kind": grid_doc.get("kind"),
            "source_kinds": grid_doc.get("source_kinds", []),
            "license": gmeta.get("license"),
            "sha256": grid_report.get("sha256"),
            "file": grid_report.get("expected_path"),
            "cloud_cover_pct": gmeta.get("cloud_cover_pct"),
            "cloud_fraction": gmeta.get("cloud_fraction"),
            "status": "downloaded" if gmeta.get("source_url") else "derived",
            "download_status": "downloaded" if gmeta.get("source_url") else "derived",
            "http_status": 200 if gmeta.get("source_url") else None,
            "readiness": "READY",
            "reason": None,
            "limitations": list(gmeta.get("limitations") or []),
        }
    qc["steps"]["urban_heat_grid"] = grid_report
    if core_ll is None:
        core_ll = core_polygon(cfg)
    core_m = to_metric(core_ll, mcrs)
    buf_m, buf_ll = buffered_polygons(cfg)

    # Katalog şehir paketinden bağımsız bir referans girdisidir; ham nüfus/yol
    # eksik olsa bile hazırlık durumunu QC raporunda göster.
    earthquake_layer = None
    if "earthquake" in cfg["sources"]:
        from resilience.sources.earthquake_catalog import build_earthquake_catalog

        t0 = time.time()
        earthquake_layer = build_earthquake_catalog(cfg)
        provenance = earthquake_layer["provenance"]
        record = DatasetRecord.from_dict(provenance)
        if earthquake_layer["reason"] is not None:
            record.limitations.append(earthquake_layer["reason"])
            qc["warnings"].append(f"Deprem: {earthquake_layer['status']} — {earthquake_layer['reason']}")
        records.append(record)
        step("earthquake", t0, **{key: earthquake_layer[key] for key in
                                 ("kind", "source_kinds", "status", "real_data_status", "reason", "summary", "provenance")})

    water_data = None
    if "water" in cfg:
        from resilience.sources.water_resources import load_water_resources

        t0 = time.time()
        water_data = load_water_resources(cfg)
        records.extend(DatasetRecord.from_dict(source) for source in water_data["provenance"])
        if water_data["reason"]:
            qc["warnings"].append(f"Su: {water_data['status']} — {water_data['reason']}")
        step("water", t0, **{key: water_data[key] for key in
                            ("kind", "source_kinds", "status", "real_data_status", "reason",
                             "expected_paths", "validation", "city_summary", "provenance")})

    # 1) nüfus -------------------------------------------------------------- #
    t0 = time.time()
    found = _population_file(cfg, raw)
    if found is None:
        raise BuildError(f"nüfus rasterı yok ({raw}); önce scripts/fetch_data.py --only population")
    pop_path, pop_src = found
    arr, tr, crs, _nd, info = clip_population(str(pop_path), buf_ll.bounds)
    factor = int(cfg.get("population", {}).get("aggregate_factor", 1))
    agg, tr2 = aggregate_population(arr, tr, factor)
    agg_sum = float(agg.sum()) if agg.count() else 0.0
    cells = population_cells(agg, tr2, crs, cfg["core_bbox"], row_off=info["row_off"],
                             col_off=info["col_off"], factor=factor)
    if cfg.get("core_geometry") is not None:
        from shapely.geometry import Point

        for cell in cells:
            cell.in_core = bool(core_ll.covers(Point(cell.lon, cell.lat)))
    cell_sum = sum(c.pop_est for c in cells)
    conserved = math.isclose(info["window_sum"], agg_sum, rel_tol=1e-6, abs_tol=1e-3) and \
        math.isclose(agg_sum, cell_sum, rel_tol=1e-9, abs_tol=1e-6)
    if not conserved:
        raise BuildError(f"nüfus kütlesi korunmadı: pencere={info['window_sum']} agg={agg_sum} hücre={cell_sum}")
    step("population", t0, file=str(pop_path), window=info, aggregate_factor=factor,
         window_sum=info["window_sum"], aggregated_sum=agg_sum, cells_sum=cell_sum,
         cells=len(cells), core_cells=sum(c.in_core for c in cells), mass_conserved=conserved)
    records.append(dataset_record(
        pop_src.get("id", "population"), kind=pop_src.get("kind", "MODEL_ESTIMATE"), status="downloaded",
        url=pop_src.get("url"), version=pop_src.get("version"), units=pop_src.get("units"),
        resolution=pop_src.get("resolution"), license=pop_src.get("license"), path=pop_path,
        limitations=[f"{crs}; NoData oranı (AOI+buffer penceresi) {info['nodata_ratio']:.4f}; NoData 0 sayılmadı.",
                     "Model tahmini (kişi/piksel), anlık nüfus değil.",
                     f"sha256 {'kırpılmış pencere' if pop_path.name == 'worldpop_clip.tif' else 'tam dosya'} içindir."]))

    # 2) graflar ------------------------------------------------------------ #
    osm.configure_osmnx(cfg)
    keep_geom = cfg.get("graph", {}).get("keep_geometry", {"drive": True, "walk": False})
    graphs, graph_src = {}, {}
    enabled_networks = cfg.get("graph", {}).get("networks", ("drive", "walk"))
    for net in ("drive", "walk"):
        t0 = time.time()
        if net not in enabled_networks:
            graphs[net] = nx.MultiDiGraph(crs="EPSG:4326", network_type=net, kind="SYNTHETIC" if synthetic else "SCENARIO",
                                        status="MISSING", source="Bu ağ yapılandırmada devre dışı.")
            step(f"graph_{net}", t0, status="MISSING", **graph_stats(graphs[net]))
            continue
        G_raw, src_path = _raw_graph(cfg, raw, net, buf_ll)
        graphs[net] = prepare_graph(G_raw, net, cfg, city_id=cfg["city_id"],
                                    keep_geometry=bool(keep_geom.get(net, net == "drive")))
        if synthetic:
            graphs[net].graph["kind"] = "SYNTHETIC"
        graph_src[net] = src_path
        del G_raw
        step(f"graph_{net}", t0, source=src_path, **graph_stats(graphs[net]),
             speed_assumption=graphs[net].graph["speed_assumption"])
    osm_cfg = cfg["sources"]["osm"]
    for net in enabled_networks:
        records.append(dataset_record(
            f"{osm_cfg['id']}_{net}", kind="SYNTHETIC" if synthetic else "OBSERVED", status="downloaded",
            url=osm_cfg.get("overpass_url"), version=osm_cfg.get("version"), units="m, s",
            resolution="vector", license=osm_cfg.get("license"), path=graph_src[net],
            limitations=["Topluluk haritası; eksik/eski olabilir.", graphs[net].graph["speed_assumption"]]))

    # 3) tesisler ----------------------------------------------------------- #
    t0 = time.time()
    pois_path = raw / "osm_pois.geojson"
    snap_cfg = cfg.get("snap_max_m", {"drive": 500, "walk": 300})
    if proxy:
        from resilience.sources.osm_cooling import cooling_proxies, LIMITATION

        dstats = snap_demand(cells, graphs, snap_cfg, mcrs)
        proxy_path = raw / "osm_cooling_proxy.geojson"
        facs, fstats = cooling_proxies(proxy_path, core_ll, graphs, cells, cfg)
        qc["steps"]["osm_proxy_facilities"] = fstats
        records.append(dataset_record(f"{osm_cfg['id']}_cooling_proxy",
                                      kind="SYNTHETIC" if synthetic else "OBSERVED",
                                      status="downloaded" if proxy_path.is_file() else "missing",
                                      url=osm_cfg["overpass_url"], version=osm_cfg.get("snapshot_date"),
                                      units="degrees", resolution="vector", license=osm_cfg["license"],
                                      path=proxy_path, limitations=[LIMITATION]))
    elif cfg.get("facilities", {}).get("official_only"):
        from resilience.sources.official_facilities import load_official_facilities

        path = Path(paths["inputs_dir"]) / "official_facilities.geojson"
        facs, fstats = load_official_facilities(path, graphs=graphs, metric_crs=mcrs,
                                              snap_max_m=cfg["snap_max_m"], buffered_aoi=buf_ll,
                                              synthetic=cfg.get("kind") == "SYNTHETIC")
        qc["steps"]["official_facilities"] = fstats
        if fstats["reason"]:
            qc["warnings"].append(f"Tesisler: {fstats['status']} — {fstats['reason']}")
        for kind in fstats.get("source_kinds", []):
            records.append(dataset_record(
                f"official_facilities_{kind.lower()}", kind=kind, status="provided",
                version=", ".join(sorted({r["source_date"] for r in fstats["records"] if r["kind"] == kind})),
                units="degrees", resolution="point", path=path,
                limitations=["Belgeli yerel girdi; kaynaklar ve saatler official_facilities QC kaydında."]))
    elif pois_path.exists():
        facs, fstats = osm.facilities_from_pois(osm.load_pois(pois_path), cfg, mcrs)
    else:
        facs, fstats = [], {"input_features": 0}
        qc["warnings"].append(f"POI dosyası yok ({pois_path}); tesis listesi boş.")
    if not cfg.get("facilities", {}).get("official_only") and not proxy:
        records.append(dataset_record(
            f"{osm_cfg['id']}_pois", kind="OBSERVED", status="downloaded" if pois_path.exists() else "missing",
            url=osm_cfg.get("overpass_url"), version=osm_cfg.get("version"), units=None,
            resolution="vector", license=osm_cfg.get("license"), path=pois_path,
            limitations=["Hastane availability=assumed (açık/kapasite bilinmiyor).",
                         "Serinleme adayları hipotetiktir (cost_units varsayım); resmî sığınak değildir."]))

    # 4) snap --------------------------------------------------------------- #
    if not proxy:
        dstats = snap_demand(cells, graphs, snap_cfg, mcrs)
    fsnap = snap_facilities(facs, graphs, snap_cfg, mcrs)
    for net, s in dstats.items():
        if not s["conserved"]:
            raise BuildError(f"{net}: core nüfus snapped+too_far+unmapped toplamı tutmuyor: {s}")
    step("facilities_and_snap", t0, facilities=fstats, facility_snap=fsnap, demand_snap=dstats,
         snap_max_m=snap_cfg)

    # 5) paket -------------------------------------------------------------- #
    t0 = time.time()
    from shapely.geometry import mapping

    boundary_kind = "SYNTHETIC" if synthetic else "OBSERVED" if source_boundary else "SCENARIO"
    core_fc = {"type": "FeatureCollection", "features": [{
        "type": "Feature",
        "properties": {"name": f"{cfg['city_id']} core", "kind": boundary_kind,
                       "note": boundary_note if source_boundary else "demo AOI rectangle, not an administrative boundary",
                       **({"source_url": source_boundary["url"], "relation_id": source_boundary["relation_id"]} if source_boundary else {})},
        "geometry": mapping(core_ll)}]}
    city = CityBundle(manifest=build_manifest(cfg, records, population_year=pop_src.get("year"), notes=notes,
                                             kind=cfg.get("kind", "SCENARIO")),
                      drive=graphs["drive"], walk=graphs["walk"], demand=cells, facilities=facs,
                      core=core_fc, root=out)
    save_city(city, out)
    if cfg.get("facilities", {}).get("official_only") or proxy:
        records_by_id = {r["facility_id"]: r for r in fstats["records"]}
        facility_path = out / "facilities.geojson"
        collection = read_json(facility_path)
        kinds = fstats.get("source_kinds", [])
        collection["metadata"] = {"kind": "SYNTHETIC" if synthetic else "SCENARIO" if "SCENARIO" in kinds or not kinds else "OBSERVED",
                                  "source_kinds": kinds, "status": fstats["status"]}
        for feature in collection["features"]:
            row = records_by_id[feature["properties"]["facility_id"]]
            feature["properties"].update({key: row[key] for key in
                                          ("kind", "accessibility", "source_date", "active_season", "days", "hours",
                                           "snap", "source_url", "osm_tag", "limitation", "unmet_node_pop_est") if key in row})
            feature["properties"]["source_kinds"] = [row["kind"]]
        write_json(collection, facility_path)
    city = load_city(cfg.get("_config_path") or out)
    step("package", t0, out=str(out))

    if earthquake_layer is not None:
        rel = "hazards/earthquake/catalog.geojson"
        output = out / rel
        output.parent.mkdir(parents=True, exist_ok=True)
        write_json(earthquake_layer, output)
        qc["steps"]["earthquake"]["layer_file"] = rel
        records.append(dataset_record(
            rel, kind=earthquake_layer["kind"],
            status="missing" if earthquake_layer["status"] == "MISSING" else "derived",
            version=utc_now()[:10], units="degrees, km, magnitude", resolution="epicenter points",
            license=earthquake_layer["provenance"]["license"], path=output,
            limitations=earthquake_layer["provenance"]["limitations"]))

    if water_data is not None:
        rel = "water_resources.json"
        write_json(water_data, out / rel)
        qc["steps"]["water"]["data_file"] = rel
        records.append(dataset_record(
            rel, kind=water_data["kind"], status="missing" if water_data["status"] == "MISSING" else "derived",
            version=utc_now()[:10], units="%, hm3, m", resolution="source observation periods",
            license="türetilmiş; kaynak lisansları geçerli", path=out / rel,
            limitations=water_data["limitations"]))

    # 6) sel ---------------------------------------------------------------- #
    if with_flood and (cfg.get("sources") or {}).get("flood"):  # no flood source (e.g. Manisa) -> skip
        t0 = time.time()
        flood_info = build_floods(cfg, city, raw, out, core_m, buf_m, records, qc)
        step("flood", t0, **flood_info)

    # 7) türetilmiş dosya kayıtları + son manifest ------------------------- #
    inputs_dir = Path(cfg["paths"].get("inputs_dir") or Path(cfg["_root"]) / "data" / "inputs" / cfg["city_id"])
    official_hospitals = inputs_dir / "official_facilities.geojson"
    hospital_source = (cfg.get("sources") or {}).get("hospitals") or {}
    if official_hospitals.exists():
        records.append(dataset_record(
            hospital_source.get("id", "official_hospitals"), kind="OBSERVED", status="downloaded",
            url=hospital_source.get("url"), version=hospital_source.get("version"),
            units=hospital_source.get("units", "hospital locations"),
            resolution=hospital_source.get("resolution", "point locations"),
            license=hospital_source.get("license", "CC BY 4.0"), path=official_hospitals,
            limitations=["Official public-hospital locations; no event-time operational status or capacity.",
                         "Only hospitals in the city core plus buffer were included."]))
    derived = [("core.geojson", "SCENARIO"), ("drive.graphml", "OBSERVED"), ("walk.graphml", "OBSERVED"),
               ("demand.geojson", "MODEL_ESTIMATE"), ("facilities.geojson", "OBSERVED")]
    derived += [(str(p.relative_to(out)), "SCENARIO") for p in sorted((out / "hazards").rglob("*.json"))]
    for rel, kind in derived:
        if rel == "drive.graphml" and "drive" not in enabled_networks:
            records.append(dataset_record(rel, kind="SYNTHETIC" if synthetic else "SCENARIO", status="missing", path=out / rel,
                                          limitations=["v2 boş drive grafı; yalnız yaya ağı etkin."]))
            continue
        if rel == "facilities.geojson" and (cfg.get("facilities", {}).get("official_only") or proxy):
            metadata = read_json(out / rel)["metadata"]
            records.append(dataset_record(rel, kind=metadata["kind"],
                                          status="derived" if city.facilities else "missing", path=out / rel,
                                          license=osm_cfg["license"] if proxy else None,
                                          limitations=["OSM proxy tesisler ve senaryo adayları; resmî sığınak değildir." if proxy else
                                                       "Belgeli tesisler; ayrıntılar data_status.json raporunda."]))
            continue
        if rel == "core.geojson" and source_boundary:
            kind = boundary_kind
        records.append(dataset_record(rel, kind="SYNTHETIC" if synthetic else kind, status="derived", url=None, version=utc_now()[:10],
                                      license="türetilmiş; kaynak lisansları geçerli", path=out / rel))
    unm = {net: dstats[net]["pop"]["too_far"] + dstats[net]["pop"]["unmapped"] for net in dstats}
    tot = dstats["drive"]["core_total_pop"]
    notes.append("Ağa bağlanamayan core nüfus oranı: " + ", ".join(
        f"{n} {(unm[n] / tot if tot else 0):.4f}" for n in unm))
    city.manifest = build_manifest(cfg, records, population_year=pop_src.get("year"), notes=notes,
                                   kind=cfg.get("kind", "SCENARIO"))
    write_json(city.manifest.to_dict(), out / "manifest.json")
    city = load_city(cfg.get("_config_path") or out)
    for p in sorted((out / "hazards" / "flood").glob("*.json")):
        load_flood_scenario(p, city)

    qc.update({
        "status": "ok", "finished_utc": utc_now(), "seconds_total": round(time.time() - t_start, 1),
        "max_rss_mb": _rss_mb(),
        "population_summary": {n: city.population_summary(n) for n in ("drive", "walk")},
        "snap_summary": {n: city.snap_summary(n) for n in ("drive", "walk")},
        "counts": {"hospitals": len(city.facilities_of("hospital")),
                   "cooling_candidates": len(city.facilities_of("cooling_candidate")),
                   "demand_cells": len(city.demand), "core_cells": len(city.core_demand())},
    })
    if cfg.get("source_audit"):
        outside = sum(c.pop_est for c in city.demand if not c.in_core)
        qc["population_scope"] = {"kind": pop_src.get("kind", "MODEL_ESTIMATE"),
                                  "outside_core_pop": outside, "raster_window_total_pop": cell_sum,
                                  "networks": {n: city.population_summary(n) for n in enabled_networks}}
    write_reports(cfg, qc, city)
    return qc


def build_floods(cfg: dict[str, Any], city: CityBundle, raw: Path, out: Path, core_m: Any, buf_m: Any,
                 records: list, qc: dict[str, Any]) -> dict[str, Any]:
    from resilience.hazards.flood import build_flood_scenario
    from resilience.sources import flood as fl

    mcrs = cfg["metric_crs"]
    fcfg = cfg.get("flood", {})
    src = cfg["sources"]["flood"]
    zip_path = raw / "cems" / Path(src["url"]).name
    info: dict[str, Any] = {}
    extent_feature_properties: list[dict[str, Any]] | None = None
    if zip_path.exists():
        gdf, meta = fl.read_observed_event(zip_path, raw / "cems" / "extracted",
                                           layer_pattern=src.get("layer_pattern", "observedEvent"),
                                           metric_crs=mcrs)
        geoms = []
        extent_feature_properties = []
        for _, feature in gdf.iterrows():
            geom = feature.geometry.intersection(buf_m)
            if geom.is_empty:
                continue
            geoms.append(geom)
            extent_feature_properties.append({
                "layer": "flood_extent",
                "notation": str(feature.get("notation")) if feature.get("notation") is not None else None,
                "source_layer": Path(str(feature.get("_layer", ""))).name,
            })
        valid_time = fl.guess_valid_time(meta)
        extent_meta = {"kind": "OBSERVED", "source_id": src["id"], "url": src["url"],
                       "product": src.get("version"), "license": src.get("license"),
                       "valid_time": valid_time, "layers": meta["chosen_layers"],
                       "note": "observedEvent poligonları, AOI+buffer'a kırpıldı"}
        info.update(source="CEMS", zip=str(zip_path), layers=meta["all_layers"],
                    chosen=meta["chosen_layers"], features=meta["features"],
                    date_like_values=meta["date_like_values"], valid_time=valid_time,
                    overlap_core=fl.aoi_overlap(gdf, core_m), overlap_buffer=fl.aoi_overlap(gdf, buf_m),
                    **{k: v for k, v in meta.items() if k.startswith("values_")})
        records.append(dataset_record(src["id"], kind="OBSERVED", status="downloaded", url=src["url"],
                                      version=src.get("version"), units="polygon", resolution="vector",
                                      license=src.get("license"), path=zip_path,
                                      limitations=["Gözlenen sel/iz alanı; yol kapanmasının kanıtı değildir.",
                                                   "Köprü/tünel durumu bilinmiyor."]))
        from resilience.hazards.road_damage import has_cems_road_damage
        if fcfg.get("scenario_mode") == "cems_road_damage" and has_cems_road_damage(zip_path):
            from resilience.hazards.road_damage import build_road_scenario, crosswalk_damage, read_cems_road_damage

            road_records, road_meta = read_cems_road_damage(zip_path, metric_crs=mcrs)
            damage, match_meta = crosswalk_damage(city, road_records, metric_crs=mcrs,
                                                 max_distance_m=float(fcfg.get("road_match_max_m", 15)))
            road_source = {"id": src["id"] + "_transportationL", "kind": "OBSERVED",
                           "source_id": src["id"], "url": src["url"], "product": src.get("version"),
                           "license": src.get("license"), "valid_time": "2024-10-31",
                           "layer": road_meta["layer"]}
            closure_sources = fcfg.get("documented_closures", [])
            extent_rel = f"hazards/flood_extent/{src['id']}.geojson"
            fl.write_extent_geojson(geoms, out / extent_rel, extent_meta, mcrs, simplify_m=2.0,
                                    feature_properties=extent_feature_properties)
            aoi_wgs84, aoi_props = fl.read_cems_aoi(zip_path, "03")
            aoi_metric = to_metric(aoi_wgs84, mcrs).intersection(core_m)
            if aoi_metric.is_empty:
                raise BuildError("CEMS AOI03 does not intersect configured core_bbox")
            aoi_rel = f"hazards/flood_extent/{src['id']}_analysis_aoi.geojson"
            aoi_meta = {"kind": "OBSERVED", "source_id": src["id"] + "_areaOfInterestA",
                        "url": src["url"], "product": src.get("version"), "license": src.get("license"),
                        "locality": aoi_props.get("locality", "Horta Sud"), "area_id": "03",
                        "note": "Resmî CEMS AOI03 sınırı, yalnız mevcut core_bbox ile kesişen bölüm"}
            fl.write_extent_geojson([aoi_metric], out / aoi_rel, aoi_meta, mcrs, simplify_m=2.0,
                                    feature_properties=[{"layer": "analysis_aoi03", **aoi_props}])
            source_refs = [road_source,
                           {"id": src["id"] + "_observedEvent", "kind": "OBSERVED", "url": src["url"],
                            "valid_time": valid_time, "extent_file": extent_rel, "layer": "flood_extent"},
                           {"id": src["id"] + "_areaOfInterestA", "kind": "OBSERVED", "url": src["url"],
                            "extent_file": aoi_rel, "layer": "analysis_aoi03", **aoi_props}]
            if closure_sources:
                source_refs.extend({"id": c["id"], "kind": "OBSERVED", "url": c["url"],
                                    "valid_time": c["valid_time"], "note": c["reason"]}
                                   for c in closure_sources)
            flood_dir = out / "hazards" / "flood"
            flood_dir.mkdir(parents=True, exist_ok=True)
            # Remove only the former polygon-threshold scenarios for this CEMS product.
            for pattern in ("cems_emsr773_aoi03_gra_v2_*.json", "valencia_road_*.json"):
                for stale in flood_dir.glob(pattern):
                    stale.unlink()
            summaries = {}
            for case in ("documented", "central", "cautious"):
                scenario = build_road_scenario(city, damage, case=case, closures=closure_sources,
                                               source_refs=source_refs, metric_crs=mcrs,
                                               cost_per_km=float((fcfg.get("reopen_cost") or {}).get("units_per_km", 1)))
                write_json(scenario, flood_dir / f"{scenario['scenario_id']}.json")
                summaries[scenario["scenario_id"]] = scenario["summary"]

            # Separate hospital outage sensitivity: only hospitals within observed water extent
            # are disabled. This AOI currently has none; retain an explicit zero-effect scenario.
            from shapely.geometry import Point
            from shapely.ops import unary_union
            flood_union = unary_union(list(gdf.geometry)) if len(gdf) else None
            tr = __import__("resilience.geo.preprocess", fromlist=["transformer"]).transformer("EPSG:4326", mcrs)
            disabled = []
            if flood_union is not None and not flood_union.is_empty:
                disabled = sorted(f.facility_id for f in city.facilities_of("hospital")
                                  if flood_union.covers(Point(*tr.transform(f.lon, f.lat))))
            hospital = build_road_scenario(city, damage, case="central", closures=closure_sources,
                                           source_refs=source_refs, metric_crs=mcrs,
                                           cost_per_km=float((fcfg.get("reopen_cost") or {}).get("units_per_km", 1)),
                                           disabled_facility_ids=disabled)
            hospital.update({"scenario_id": "valencia_hospital_outage_sensitivity",
                             "scenario_label": "Ek · sel alanındaki hastaneler hizmet dışı",
                             "scenario_group": "hospital_outage_sensitivity",
                             "scenario_status": "ACTIVE" if disabled else "NO_FACILITIES_MATCHED",
                             "hospital_outage_rule": "Yalnız gözlenen sel poligonu içindeki kayıtlı hastaneler devre dışı; poligon kesişimi gerçek kapanış kanıtı değil, duyarlılık varsayımıdır."})
            hospital["summary"]["hospitals_disabled"] = len(disabled)
            write_json(hospital, flood_dir / f"{hospital['scenario_id']}.json")
            summaries[hospital["scenario_id"]] = hospital["summary"]
            info.update(road_damage_source=road_meta, road_crosswalk=match_meta,
                        documented_closures=closure_sources, road_scenarios=summaries)
            records.append(dataset_record(src["id"] + "_transportationL", kind="OBSERVED", status="downloaded",
                                          url=src["url"], version=src.get("version"), units="damage class per road",
                                          resolution="vector", license=src.get("license"), path=zip_path,
                                          limitations=["Hasar sınıfı geçiş/kapalı bilgisi değildir.",
                                                       "OSM eşleştirmesi 15 m en yakın geometri; sınıf çatışmaları dışlanır."]))
            return info
    else:
        poly = fl.synthetic_flood_polygon(core_m)
        geoms = [poly]
        extent_meta = {"kind": "SYNTHETIC", "source_id": "synthetic_flood_corridor", "url": None,
                       "product": "hypothetical corridor (not the real 2024 extent)", "license": "CC0-1.0",
                       "valid_time": None,
                       "note": "CEMS ZIP indirilemedi; SYNTHETIC fallback. Gerçek 2024 sel sınırı değildir."}
        import geopandas as gpd
        g1 = gpd.GeoDataFrame(geometry=[poly], crs=mcrs)
        info.update(source="SYNTHETIC", reason=f"{zip_path} yok", overlap_core=fl.aoi_overlap(g1, core_m))
        qc["warnings"].append("Sel kaynağı SYNTHETIC fallback (CEMS ZIP yok).")
        records.append(dataset_record(src["id"], kind="OBSERVED", status="failed", url=src["url"],
                                      version=src.get("version"), license=src.get("license"),
                                      limitations=["İndirilemedi; yerine SYNTHETIC koridor kullanıldı."]))
    ext_rel = f"hazards/flood_extent/{extent_meta['source_id']}.geojson"
    fl.write_extent_geojson(geoms, out / ext_rel, extent_meta, mcrs, simplify_m=2.0,
                            feature_properties=extent_feature_properties)
    scen = {}
    flood_dir = out / "hazards" / "flood"
    flood_dir.mkdir(parents=True, exist_ok=True)
    for sev in fcfg.get("severities", ["medium"]):
        sc = build_flood_scenario(city, out / ext_rel, sev, int(fcfg.get("seed", 42)),
                                  thresholds=fcfg.get("thresholds"), multiplier=fcfg.get("slow_multiplier"),
                                  reopen_cost=fcfg.get("reopen_cost"), metric_crs=mcrs, extent_ref=ext_rel)
        write_json(sc, flood_dir / f"{sc['scenario_id']}.json")
        scen[sc["scenario_id"]] = sc["summary"]
    info["scenarios"] = scen
    info["extent_file"] = ext_rel
    return info


def write_reports(cfg: dict[str, Any], qc: dict[str, Any], city: CityBundle | None) -> None:
    reports = Path(cfg["paths"].get("reports_dir", "reports/member1"))
    reports.mkdir(parents=True, exist_ok=True)
    if cfg.get("source_audit") and cfg.get("_root"):
        root = Path(cfg["_root"])
        for row in qc["steps"].values():
            for key in ("file", "source", "out"):
                value = row.get(key)
                if isinstance(value, str) and Path(value).is_absolute() and Path(value).is_relative_to(root):
                    row[key] = Path(value).relative_to(root).as_posix()
    write_json(qc, reports / "qc_report.json")
    rss = qc.get("max_rss_mb")
    rss_label = f"{rss} MB" if rss is not None else "unknown"
    lines = [f"# QC raporu — {qc['city_id']}", "", f"- Durum: **{qc['status']}**",
             f"- Başlangıç: {qc.get('started_utc')}  Bitiş: {qc.get('finished_utc')}",
             f"- Toplam süre: {qc.get('seconds_total')} s, en yüksek RSS: {rss_label}"]
    if qc.get("error"):
        lines.append(f"- Hata: `{qc['error']}`")
    for w in qc.get("warnings", []):
        lines.append(f"- Uyarı: {w}")
    lines += ["", "## Adımlar", ""]
    for name, s in qc["steps"].items():
        brief = {k: v for k, v in s.items() if not isinstance(v, (dict, list))}
        lines.append(f"- **{name}**: " + ", ".join(f"{k}={v}" for k, v in brief.items()))
    if qc.get("snap_summary"):
        lines += ["", "## Core nüfus (kişi, MODEL_ESTIMATE)", "",
                  "| ağ | toplam | snapped | too_far | unmapped |", "|---|---|---|---|---|"]
        for n, s in qc["snap_summary"].items():
            lines.append(f"| {n} | {s['total_pop']:.1f} | {s['snapped_pop']:.1f} | {s['too_far_pop']:.1f} | "
                         f"{s['unmapped_pop']:.1f} |")
    if qc.get("counts"):
        lines += ["", "## Sayılar", ""] + [f"- {k}: {v}" for k, v in qc["counts"].items()]
    fl = qc["steps"].get("flood", {})
    if fl.get("scenarios"):
        lines += ["", "## Sel senaryoları", "", f"Kaynak: {fl.get('source')}", ""]
        lines += [f"- {k}: {v}" for k, v in fl["scenarios"].items()]
    (reports / "qc_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    log = FetchLog(reports / "fetch_log.json")
    latest = {}
    for e in log.entries:
        latest[e["source_id"]] = {k: e[k] for k in ("status", "url", "time_utc", "http_status",
                                                    "bytes", "sha256", "error")}
    manifest_report = {"build_status": qc["status"],
                       "manifest": city.manifest.to_dict() if city is not None else None,
                       "fetch_latest": latest}
    if cfg.get("source_audit"):
        from resilience.sources.city_data_status import write_data_status

        status = write_data_status(cfg, log, qc)
        manifest_report.update({key: status[key] for key in
                                ("schema_version", "city_id", "generated_at", "kind", "source_kinds",
                                 "status", "real_data_status", "reason", "coverage_scope", "provenance")})
        for key in ("official_data_status", "proxy_data_status"):
            if key in status:
                manifest_report[key] = status[key]
    write_json(manifest_report, reports / "data_manifest.json")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--city", required=True)
    ap.add_argument("--no-flood", action="store_true", help="sel senaryosu üretme")
    a = ap.parse_args(argv)
    cfg = load_config(a.city)
    qc: dict[str, Any] = {"city_id": cfg["city_id"], "steps": {}, "warnings": []}
    try:
        build(cfg, with_flood=not a.no_flood, qc=qc)
    except (BuildError, ContractError, FileNotFoundError) as exc:
        qc.update({"status": "failed", "finished_utc": utc_now(), "error": f"{type(exc).__name__}: {exc}"})
        write_reports(cfg, qc, None)
        print(f"[build] BAŞARISIZ: {exc}")
        return 1
    print(f"[build] OK: {cfg['paths']['processed_dir']}")
    for n, s in qc["snap_summary"].items():
        print(f"  {n}: {s}")
    print(f"  {qc['counts']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
