"""Module readiness per city (MVP §5.2): READY / DEGRADED / MISSING + reason.

A module is never filled with fake results: MISSING means the UI shows which
data is needed. ``data_kinds`` tells whether a READY module runs on real
(OBSERVED/MODEL_ESTIMATE) or SYNTHETIC inputs.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from resilience.schema import ContractError, read_json
from resilience.sources.city import load_city, load_config

MODULES = ("city", "flood", "earthquake", "heat", "drought", "greening")


def inputs_dir(cfg: dict[str, Any]) -> Path:
    return Path(cfg["paths"].get("inputs_dir") or Path(cfg["_root"]) / "data" / "inputs" / cfg["city_id"])


def _entry(status: str, reason: str | None = None, needs: list[str] | None = None, **extra: Any):
    return {"status": status, "reason": reason, "needs": needs or [], **extra}


def city_readiness(config_path: str | Path, city=None) -> dict[str, Any]:
    cfg = load_config(config_path)
    inp = inputs_dir(cfg)
    modules: dict[str, Any] = {}
    if cfg.get("source_audit") and cfg.get("core_bbox") is None:
        from resilience.sources.city_data_status import AOI_MISSING

        modules["city"] = _entry("MISSING", AOI_MISSING, ["onaylı çekirdek AOI (EPSG:4326)"])
        for name in MODULES[1:]:
            modules[name] = _entry("MISSING", "Şehir paketi yok; " + AOI_MISSING, ["şehir paketi"])
        modules["greening"] = _entry("MISSING", AOI_MISSING, [str(inp / "urban_heat_grid.geojson")])
        return _report(cfg, modules)
    if city is None:
        try:
            city = load_city(config_path)
        except (ContractError, FileNotFoundError) as exc:
            city = None
            message = str(exc).replace(cfg["_root"] + "/", "")
            modules["city"] = _entry("MISSING", f"Şehir paketi yüklenemedi: {message}",
                                     ["python scripts/fetch_data.py --city <config>",
                                      "python scripts/build_city.py --city <config>"])
    if city is not None:
        kinds = sorted({d.kind for d in city.manifest.datasets if d.status != "failed"} | {city.manifest.kind})
        modules["city"] = _entry("READY", None, data_kinds=kinds,
                                 counts={"drive_nodes": len(city.drive), "walk_nodes": len(city.walk),
                                         "demand_cells": len(city.demand), "facilities": len(city.facilities)})
        if cfg.get("source_audit"):
            blocked = cfg["source_audit"].get("blocked_sources", [])
            if blocked or not city.facilities_of("cooling_existing", "cooling_candidate"):
                modules["city"].update(status="DEGRADED",
                                       reason="OSM idari ilişki sınırı ve açık alan proxy'leri kullanıldı; resmî sınır/tesis kaynağı 403."
                                       if cfg.get("facilities", {}).get("osm_proxy") else
                                       "Resmî sınır/tesis kaynağı eksik; yalnız onaylı pilot AOI ve mevcut veri.")
    from resilience.geo.preprocess import core_polygon
    from resilience.sources.urban_heat_grid import GRID_FORMAT, inspect_heat_grid

    grid_path = inp / "urban_heat_grid.geojson"
    grid_report = inspect_heat_grid(grid_path, city=city,
                                    core_aoi=core_polygon(cfg) if grid_path.is_file() and cfg.get("core_bbox") else None)
    inspection = grid_report["format"] == GRID_FORMAT
    if cfg.get("_root") and grid_path.is_relative_to(Path(cfg["_root"])):
        grid_report["expected_path"] = grid_path.relative_to(cfg["_root"]).as_posix()
    if inspection and grid_report["status"] == "READY":
        grid_entry = _entry("READY", "Öncelikli inceleme alanı grid katmanı hazır.", scope="inspection_only",
                            data_kinds=sorted(set(grid_report["source_kinds"]) | {grid_report["kind"]}),
                            grid=grid_report)
    else:
        grid_entry = _entry("MISSING", grid_report["reason"] or "Şehir paketi yok.",
                            [grid_report["expected_path"]], grid=grid_report)
    if city is None:
        for name in MODULES[1:]:
            modules[name] = _entry("MISSING", "Şehir paketi yok; önce şehir verisi üretilmeli.", ["şehir paketi"])
        modules["greening"] = grid_entry
        return _report(cfg, modules)

    hospitals = city.facilities_of("hospital")
    flood_files = sorted((city.root / "hazards" / "flood").glob("*.json")) if city.root else []
    local_flood = inp / "hazard_flood.geojson"
    if not hospitals:
        modules["flood"] = _entry("MISSING", "Hastane yok (OSM amenity=hospital).", ["hastane tesisleri"])
    elif flood_files:
        ref_kinds = sorted({r.get("kind", "unknown") for p in flood_files
                            for r in read_json(p).get("source_refs", []) if isinstance(r, dict)})
        status = "READY" if "OBSERVED" in ref_kinds or "SYNTHETIC" in ref_kinds else "DEGRADED"
        modules["flood"] = _entry(status, None if status == "READY" else "Gözlenen sel ürünü yok; hipotetik alan.",
                                  data_kinds=ref_kinds, scenarios=[p.stem for p in flood_files])
    elif local_flood.exists():
        modules["flood"] = _entry("DEGRADED", "Yerel/hipotetik sel poligonu kullanılacak (gözlenen olay ürünü yok).",
                                  data_kinds=["SCENARIO"], scenarios=["local_hazard_flood"])
    else:
        modules["flood"] = _entry("MISSING", "Sel olay ürünü veya yerel sel poligonu yok.",
                                  ["config sources.flood (CEMS) veya data/inputs/<city>/hazard_flood.geojson"])

    eq_file = inp / "earthquake_scenarios.yaml"
    bridges = sum(1 for *_, d in city.drive.edges(keys=True, data=True)
                  if str(d.get("bridge", "")).lower() not in ("", "no", "none", "nan", "false"))
    if not hospitals:
        modules["earthquake"] = _entry("MISSING", "Hastane yok.", ["hastane tesisleri"])
    elif not eq_file.exists():
        modules["earthquake"] = _entry("MISSING", "Deprem senaryosu tanımlı değil.",
                                       ["data/inputs/<city>/earthquake_scenarios.yaml"])
    else:
        modules["earthquake"] = _entry("READY" if bridges else "DEGRADED",
                                       None if bridges else "OSM bridge etiketli segment yok; yalnız yol kırılganlığı.",
                                       data_kinds=["SCENARIO"], bridge_edges=bridges)

    cooling = city.facilities_of("cooling_candidate")
    if cfg.get("facilities", {}).get("osm_proxy"):
        cooling = [f for f in cooling if f.walk_node_id is not None]
        proxy_existing = [f for f in city.facilities_of("cooling_existing") if f.walk_node_id is not None]
        if not proxy_existing:
            cooling = []
    if cfg.get("facilities", {}).get("official_only"):
        cooling = [f for f in cooling if f.walk_node_id is not None]
    heat_grid = grid_report["status"] == "READY" and not inspection
    if not cooling:
        modules["heat"] = _entry("MISSING", "Serinleme merkezi adayı yok.",
                                 ["OSM aday tesisleri veya official_facilities.geojson"])
    elif cfg.get("facilities", {}).get("osm_proxy"):
        heat_weighted_on = bool((cfg.get("heat") or {}).get("heat_weighted", {}).get("enabled"))
        if heat_weighted_on and inspection and grid_report["status"] == "READY":
            modules["heat"] = _entry(
                "DEGRADED",
                "OSM_proxy park ve bahçeleri; resmî sığınak listesi 403. Isı ağırlıklı (SCENARIO), kapasitesiz erişim senaryosu.",
                candidates=len(cooling),
                weighting="heat_weighted",
                data_kinds=["OBSERVED", "MODEL_ESTIMATE", "SCENARIO"],
            )
        else:
            modules["heat"] = _entry("DEGRADED", "OSM_proxy park ve bahçeleri; resmî sığınak listesi 403. Üniform, kapasitesiz erişim senaryosu.",
                                     candidates=len(cooling), weighting="uniform",
                                     data_kinds=["OBSERVED", "MODEL_ESTIMATE", "SCENARIO"])
    elif heat_grid:
        modules["heat"] = _entry("READY", None, candidates=len(cooling), weighting="cell_vulnerability",
                                 data_kinds=sorted({city.manifest.kind, "FORECAST"}))
    else:
        modules["heat"] = _entry("DEGRADED", "Hücre bazlı ısı/kırılganlık verisi yok; üniform ağırlık "
                                 "(ağırlıklı kapsama = nüfus kapsaması).", ["urban_heat_grid.geojson"],
                                 candidates=len(cooling), weighting="uniform")
    if not heat_grid or inspection:
        modules["greening"] = grid_entry
    elif (inp / "greening_candidates.geojson").exists():
        modules["greening"] = _entry("READY", None, data_kinds=["MODEL_ESTIMATE"])
    else:
        modules["greening"] = _entry("DEGRADED", "Aday alan dosyası yok; en sıcak hücrelerde varsayımsal "
                                     "gölgelik adayları kullanılır.", ["greening_candidates.geojson"])

    rain = inp / "rainfall_monthly.csv"
    reservoirs = (inp / "reservoirs.csv").exists() and (inp / "reservoir_levels.csv").exists()
    water = city.facilities_of("water_point_candidate") or (inp / "water_points.geojson").exists()
    if not rain.exists():
        modules["drought"] = _entry("MISSING", "Aylık yağış serisi yok (run_scenarios Open-Meteo ERA5'i dener).",
                                    ["data/inputs/<city>/rainfall_monthly.csv veya Open-Meteo erişimi"])
    elif not reservoirs:
        modules["drought"] = _entry("DEGRADED", "Baraj verisi yok; yalnız SPI tabanlı kuraklık.",
                                    ["reservoirs.csv", "reservoir_levels.csv"], water_candidates=bool(water))
    else:
        modules["drought"] = _entry("READY" if water else "DEGRADED",
                                    None if water else "Su dağıtım noktası adayı yok; plan hesaplanmaz.",
                                    [] if water else ["water_points.geojson"], water_candidates=bool(water))
    return _report(cfg, modules)


def _report(cfg: dict[str, Any], modules: dict[str, Any]) -> dict[str, Any]:
    report = {"schema_version": "2", "city_id": cfg["city_id"], "name": cfg.get("name", cfg["city_id"]),
            "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            "kind": cfg.get("kind", "SCENARIO"), "modules": modules}
    if cfg.get("source_audit"):
        from resilience.sources.city_data_status import source_records
        from resilience.sources.manifest import FetchLog

        provenance = source_records(cfg, FetchLog(Path(cfg["paths"]["reports_dir"]) / "fetch_log.json"))
        report.update(provenance=provenance,
                      source_kinds=sorted({r["kind"] for r in provenance if r["readiness"] == "READY"}))
    return report
