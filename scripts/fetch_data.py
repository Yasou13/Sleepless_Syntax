"""Ham verileri indirir: WorldPop nüfus, OSM yol ağı + POI, Copernicus EMS EMSR773 (kişi 1).

Kullanım:
    python scripts/fetch_data.py --city configs/valencia_south.yaml [--only population|osm|flood] [--force]

Çıktı: data/raw/<city_id>/ (gitignored). Her deneme reports/member1/fetch_log.json'a yazılır.
Bir kaynak başarısız olursa net mesaj verilir, log'lanır ve diğer kaynaklara geçilir.
Dünya verisi toptan indirilmez; nüfus için önce yalnız AOI+buffer penceresi okunur.
"""
from __future__ import annotations

import argparse
import traceback
from pathlib import Path


from resilience.geo.preprocess import buffered_polygons
from resilience.sources.city import load_config
from resilience.sources.manifest import FetchLog, download_file

SOURCES = ("population", "osm", "flood")


def _http(cfg):
    h = cfg.get("http", {})
    return {"timeout": float(h.get("timeout_s", 120)), "retries": int(h.get("retries", 3)),
            "backoff_s": float(h.get("backoff_s", 2.0))}


def fetch_population(cfg, raw: Path, log: FetchLog, force: bool) -> bool:
    from resilience.sources.population import clip_population, write_clip

    src = cfg["sources"]["population"]
    clip_path = raw / "worldpop_clip.tif"
    full_path = raw / Path(src["url"]).name
    if clip_path.exists() and not force:
        log.add(source_id=src["id"], url=src["url"], status="cached", path=clip_path,
                note="AOI+buffer penceresi (önceki çalıştırma)")
        return True
    _, buf_ll = buffered_polygons(cfg)
    # 1) COG ise yalnız pencereyi oku (/vsicurl/)
    try:
        arr, tr, crs, nodata, info = clip_population("/vsicurl/" + src["url"], buf_ll.bounds)
        write_clip(arr, tr, crs, nodata, str(clip_path))
        log.add(source_id=src["id"], url=src["url"], status="downloaded", path=clip_path,
                note=f"/vsicurl/ pencere okuma; window_sum={info['window_sum']:.3f}, "
                     f"nodata_ratio={info['nodata_ratio']:.4f}; sha256 kırpılmış dosyanındır")
        return True
    except Exception as exc:
        forbidden = bool(cfg.get("source_audit") and "403" in str(exc))
        log.add(source_id=src["id"], url="/vsicurl/" + src["url"], status="failed",
                error=f"{type(exc).__name__}: {exc}", http_status=403 if forbidden else None,
                note="403 Forbidden; yeniden denenmedi" if forbidden else "pencere okuma başarısız, tam indirme denenecek")
        if forbidden:
            return False
    # 2) tam dosya
    if download_file(src["url"], full_path, log, src["id"], force=force, **_http(cfg)):
        return True
    # 3) config'teki fallback'ler (boşsa denenmez)
    for fb in src.get("fallbacks") or []:
        dest = raw / Path(fb["url"]).name
        if download_file(fb["url"], dest, log, fb.get("id", "population_fallback"), force=force, **_http(cfg)):
            return True
    if not src.get("fallbacks"):
        log.add(source_id="population_fallback", url=None, status="skipped",
                note="config'te doğrulanmış fallback URL yok (WorldPop 1 km / GHSL)")
    return False


def fetch_osm(cfg, raw: Path, log: FetchLog, force: bool) -> bool:
    from resilience.sources import osm

    src = cfg["sources"]["osm"]
    osm.configure_osmnx(cfg)
    _, buf_ll = buffered_polygons(cfg)
    ok = True
    for net in cfg.get("graph", {}).get("networks", ("drive", "walk")):
        dest = raw / f"osm_{net}_raw.graphml"
        sid = f"{src['id']}_{net}"
        if dest.exists() and not force:
            log.add(source_id=sid, url=src["overpass_url"], status="cached", path=dest)
            continue
        try:
            G = osm.fetch_raw_graph(buf_ll, net)
            osm.save_raw_graph(G, dest)
            log.add(source_id=sid, url=src["overpass_url"], status="downloaded", path=dest,
                    note=f"OSMnx graph_from_polygon network_type={net}; "
                         f"{G.number_of_nodes()} düğüm, {G.number_of_edges()} edge")
        except Exception as exc:
            ok = False
            log.add(source_id=sid, url=src["overpass_url"], status="failed",
                    error=f"{type(exc).__name__}: {exc}")
    if cfg.get("facilities", {}).get("osm_proxy"):
        from resilience.geo.preprocess import core_polygon

        pois = raw / "osm_cooling_proxy.geojson"
        sid = f"{src['id']}_cooling_proxy"
        if pois.exists() and not force:
            log.add(source_id=sid, url=src["overpass_url"], status="cached", path=pois)
        else:
            try:
                gdf = osm.fetch_cooling_proxy_pois(core_polygon(cfg))
                osm.save_pois(gdf, pois, extra_columns=("leisure", "place", "access", "opening_hours", "fee", "garden:type"))
                log.add(source_id=sid, url=src["overpass_url"], status="downloaded", path=pois,
                        note=f"{len(gdf)} OSM park/bahçe/meydan; resmî sığınak değildir.")
            except Exception as exc:
                log.add(source_id=sid, url=src["overpass_url"], status="failed", error=str(exc))
                ok = False
        return ok
    if cfg.get("facilities", {}).get("official_only"):
        return ok
    pois = raw / "osm_pois.geojson"
    if pois.exists() and not force:
        log.add(source_id=f"{src['id']}_pois", url=src["overpass_url"], status="cached", path=pois)
    else:
        try:
            gdf = osm.fetch_pois(buf_ll, cfg)
            osm.save_pois(gdf, pois)
            log.add(source_id=f"{src['id']}_pois", url=src["overpass_url"], status="downloaded",
                    path=pois, note=f"{len(gdf)} POI; etiketler {osm.poi_tags(cfg)}")
        except Exception as exc:
            ok = False
            log.add(source_id=f"{src['id']}_pois", url=src["overpass_url"], status="failed",
                    error=f"{type(exc).__name__}: {exc}")
    if not ok and src.get("geofabrik_url"):
        # Fallback: bölge PBF'i (build_city, osmium python paketi ile okur)
        download_file(src["geofabrik_url"], raw / Path(src["geofabrik_url"]).name, log,
                      "osm_geofabrik_pbf", force=force, **_http(cfg))
    return ok


def fetch_flood(cfg, raw: Path, log: FetchLog, force: bool) -> bool:
    src = cfg["sources"].get("flood")
    if not src:
        log.add(source_id="flood", url=None, status="skipped",
                note="Config'te sel kaynağı yok; sel modülü hipotetik/yerel poligonla DEGRADED veya MISSING.")
        return True
    dest = raw / "cems" / Path(src["url"]).name
    if download_file(src["url"], dest, log, src["id"], force=force, **_http(cfg)):
        return True
    log.add(source_id="jrc_flood_hazard_v2_1", url=None, status="skipped",
            note="Google Earth Engine erişimi gerekir; bu betik denemiyor. build_city SYNTHETIC fallback kullanır.")
    return False


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--city", required=True)
    ap.add_argument("--only", choices=SOURCES)
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args(argv)
    cfg = load_config(a.city)
    raw = Path(cfg["paths"]["raw_dir"])
    raw.mkdir(parents=True, exist_ok=True)
    log = FetchLog(Path(cfg["paths"].get("reports_dir", "reports/member1")) / "fetch_log.json")
    if cfg.get("source_audit"):
        from resilience.sources.city_data_status import (
            AOI_MISSING, audit_sources, record_reported_failures, write_data_status,
        )

        record_reported_failures(cfg, log)
        if cfg.get("core_bbox") is None:
            for source in audit_sources(cfg):
                is_population = source["id"] == cfg["sources"]["population"]["id"]
                if a.only is None or a.only == ("population" if is_population else "osm"):
                    log.add(source_id=source["id"], url=source["url"], status="failed",
                            error=AOI_MISSING, note="AOI eksik; ağ çağrısı yapılmadı.")
            write_data_status(cfg, log)
            print(f"[fetch] MISSING: {AOI_MISSING}")
            return 1
    funcs = {"population": fetch_population, "osm": fetch_osm, "flood": fetch_flood}
    results = {}
    for name in ([a.only] if a.only else SOURCES):
        print(f"[fetch] {name} ...", flush=True)
        try:
            results[name] = funcs[name](cfg, raw, log, a.force)
        except Exception as exc:  # beklenmeyen hata: logla, diğerlerine devam et
            traceback.print_exc()
            log.add(source_id=name, url=None, status="failed", error=f"{type(exc).__name__}: {exc}")
            results[name] = False
        print(f"[fetch] {name}: {'OK' if results[name] else 'BAŞARISIZ (fetch_log.json)'}", flush=True)
    if cfg.get("source_audit"):
        write_data_status(cfg, log)
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
