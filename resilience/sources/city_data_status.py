"""Kaynak denetimi ve eksik şehir paketi için v2 etiketli rapor."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from resilience.schema import SCHEMA_VERSION, write_json
from resilience.sources.manifest import FetchLog, utc_now
from resilience.sources.official_facilities import load_official_facilities


AOI_MISSING = "Onaylı çekirdek AOI eksik; nüfus kesiti ve OSM sorgu kapsamı tanımsız."
PORTAL_LIMITATION = "Kaynak portal URL'si kayıtlı; dosyanın tam URL'si, lisansı ve içeriği doğrulanamadı."


def record_reported_failures(cfg: dict, log: FetchLog) -> None:
    for source in cfg.get("source_audit", {}).get("blocked_sources", []):
        if log.latest(source["id"]) is None:
            log.add(source_id=source["id"], url=source["url"], status="failed",
                    http_status=403, error=source["reason"], note="İnsan tarayıcı kontrolü; ajan indirme denemedi.")


def audit_sources(cfg: dict) -> list[dict]:
    population = cfg["sources"]["population"]
    osm = cfg["sources"]["osm"]
    sources = [population]
    if cfg["sources"].get("osm_boundary"):
        sources.append(cfg["sources"]["osm_boundary"])
    for net in cfg.get("graph", {}).get("networks", ("drive", "walk")):
        sources.append({**osm, "id": f"{osm['id']}_{net}", "url": osm["overpass_url"],
                        "units": "m", "resolution": "vector", "crs": "EPSG:4326"})
    if cfg.get("facilities", {}).get("osm_proxy"):
        sources.append({**osm, "id": f"{osm['id']}_cooling_proxy", "url": osm["overpass_url"],
                        "units": "degrees", "resolution": "vector", "crs": "EPSG:4326"})
    sources.extend(cfg.get("source_audit", {}).get("additional_sources", []))
    return sources


def source_records(cfg: dict, log: FetchLog) -> list[dict]:
    records = []
    blocked = cfg.get("source_audit", {}).get("blocked_sources", [])
    for source in [*audit_sources(cfg), *blocked]:
        entry = log.latest(source["id"]) or {}
        denied = source in blocked
        status = "failed" if denied else entry.get("status", "missing")
        reason = source.get("reason") if denied else entry.get("error")
        if status not in {"downloaded", "cached"} and reason is None:
            reason = AOI_MISSING if cfg.get("core_bbox") is None else "Kaynak dosyası henüz indirilemedi."
        limitations = ([PORTAL_LIMITATION] if denied else ["SYNTHETIC test girdisi."] if source["kind"] == "SYNTHETIC" else
                       ["WorldPop nüfus model tahminidir; NoData sıfır sayılmaz."] if source["kind"] == "MODEL_ESTIMATE" else
                       ["Topluluk haritası; kapsam ve güncellik sınırlı olabilir."])
        if reason:
            limitations.append(reason)
        download_status = status
        if not denied and (not entry or entry.get("note") == "AOI eksik; ağ çağrısı yapılmadı."):
            download_status = "not_attempted"
        sha = entry.get("sha256") if not denied and status in {"downloaded", "cached"} else None
        local_path = Path(entry["path"]) if sha and entry.get("path") else None
        if local_path and not local_path.is_absolute() and cfg.get("_root"):
            local_path = Path(cfg["_root"]) / local_path
        ready = bool(local_path and local_path.is_file())
        if sha and not ready:
            reason = "İndirme kaydı var; yerel dosya bulunamadı."
            limitations.append(reason)
        version = source.get("version")
        if source["kind"] == "OBSERVED" and not denied and sha and not source.get("snapshot_version"):
            version = entry.get("time_utc")
        elif source.get("snapshot_version"):
            version = source["snapshot_version"]
        records.append({"id": source["id"], "name": source.get("name"), "url": source.get("url"),
                        "catalog_url": source.get("catalog_url"), "version": version,
                        "units": source.get("units"), "resolution": source.get("resolution"),
                        "crs": source.get("crs"), "kind": source["kind"], "license": source.get("license"),
                        "sha256": sha, "file": local_path.name if local_path else None,
                        "status": status, "download_status": download_status,
                        "http_status": 403 if denied else entry.get("http_status"),
                        "readiness": "READY" if ready else "MISSING", "reason": reason,
                        "limitations": limitations})
    return records


def write_data_status(cfg: dict, log: FetchLog, qc: dict | None = None) -> dict[str, Any]:
    """Paket yokken bile kaynak durumunu ve bilinmeyen KPI'ları kaydet."""
    record_reported_failures(cfg, log)
    if cfg.get("_root"):
        root = Path(cfg["_root"])
        for entry in log.entries:
            path = Path(entry["path"]) if entry.get("path") else None
            if path and path.is_absolute() and path.is_relative_to(root):
                entry["path"] = path.relative_to(root).as_posix()
        log.save()
    records = source_records(cfg, log)
    steps = (qc or {}).get("steps", {})
    uhi_step = steps.get("urban_heat_grid") or {}
    if uhi_step.get("status") == "READY" and isinstance(uhi_step.get("provenance"), dict):
        uhi_prov = uhi_step["provenance"]
        records = [r for r in records if r.get("id") != uhi_prov.get("id")] + [uhi_prov]
    facilities = steps.get("osm_proxy_facilities") or steps.get("official_facilities")
    if facilities is None:
        path = Path(cfg["paths"]["inputs_dir"]) / "official_facilities.geojson"
        _, facilities = load_official_facilities(path, metric_crs=cfg["metric_crs"],
                                                snap_max_m=cfg["snap_max_m"])
    source_kinds = sorted({r["kind"] for r in records if r["readiness"] == "READY"}
                          | set(facilities.get("source_kinds", [])))
    aoi = cfg.get("core_bbox")
    built = bool(qc and qc.get("status") == "ok")
    missing = [r["reason"] for r in records if r["readiness"] == "MISSING" and r["reason"]]
    reasons = []
    if aoi is None:
        reasons.append(AOI_MISSING)
    if not built:
        reasons.append((qc or {}).get("error") or "Doğrulanmış şehir paketi henüz üretilmedi.")
    if missing:
        reasons.extend(f"{r['id']}: {r['reason']}" for r in records if r["readiness"] == "MISSING")
    if facilities["reason"]:
        reasons.append(f"Tesisler: {facilities['reason']}")
    population = (qc or {}).get("population_scope") if built else {
        "kind": cfg["sources"]["population"]["kind"], "outside_core_pop": None,
        "raster_window_total_pop": None,
        "networks": {net: {"total_pop": None, "mapped_pop": None, "unmapped_pop": None}
                     for net in cfg.get("graph", {}).get("networks", ("drive", "walk"))}}
    status = "MISSING" if not built else "DEGRADED" if missing or facilities["status"] != "READY" else "READY"
    proxy_ready = bool(built and cfg.get("facilities", {}).get("osm_proxy")
                       and facilities.get("status") == "DEGRADED"
                       and all(r["readiness"] == "READY" for r in records if not r["id"].startswith("bcn_")))
    report = {"schema_version": SCHEMA_VERSION, "generated_at": utc_now(), "city_id": cfg["city_id"],
              "kind": cfg.get("kind", "SCENARIO"), "source_kinds": source_kinds,
              "status": status, "real_data_status": "UNVERIFIED" if status == "READY" or proxy_ready else "NOT MET",
              **({"official_data_status": "NOT MET", "proxy_data_status": "DEGRADED" if proxy_ready else "MISSING"}
                 if cfg.get("facilities", {}).get("osm_proxy") else {}),
              "reason": "; ".join(dict.fromkeys(reasons)) or None,
              "coverage_scope": {"core_bbox": aoi, "core_source": cfg["sources"].get("osm_boundary"),
                                 "official_boundary_status": "MISSING" if
                                 cfg.get("source_audit", {}).get("blocked_sources") else "unknown",
                                 "core_status": "MISSING" if aoi is None else "READY",
                                 "crs": cfg["export_crs"], "metric_crs": cfg["metric_crs"],
                                 "timezone": cfg["timezone"], "buffer_m": cfg["buffer_m"],
                                 "kpi_scope": "Yalnız çekirdek AOI nüfusu; tampon ağ ve tesis kenar etkisi içindir.",
                                 "population_scope": "AOI dışı nüfus yalnız kırpılmış raster penceresinin toplamıdır."},
              "population_year": cfg["sources"]["population"]["year"],
              "population": population,
              "facilities": facilities,
              **({"urban_heat_grid": {k: v for k, v in uhi_step.items() if k != "provenance"}}
                 if uhi_step.get("status") == "READY" else {}),
              "provenance": records}
    output = Path(cfg["paths"]["reports_dir"]) / "data_status.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    write_json(report, output)
    return report
