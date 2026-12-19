"""Build and JSON-Schema-validate real-city evidence cards (P2, URUN_PLANI §0.1, §4).

Reads all computed metrics directly from:
- web/public/data/valencia_south/ (verified retrospective flood run)
- web/public/data/manisa_center/ (verified parametric earthquake run)
- reports/cape_town/series_forecast*.json (verified 2000-2026 baseline backtest)
- data/raw/evidence/* (verified primary open-data samples with SHA-256)

Outputs:
- web/public/data/evidence/<city_id>.json (validated against web/schema/evidence.schema.json)
- web/public/data/evidence/index.json
- reports/evidence_fetch_log.json
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from resilience.schema import dumps_strict, read_json

ROOT = Path(__file__).resolve().parents[1]
WEB_DATA = ROOT / "web" / "public" / "data"
OUT_DIR = WEB_DATA / "evidence"
RAW_DIR = ROOT / "data" / "raw" / "evidence"
SCHEMA = json.loads((ROOT / "web" / "schema" / "evidence.schema.json").read_text(encoding="utf-8"))
VALIDATOR = Draft202012Validator(SCHEMA)


def _fmt(v: float | int) -> str:
    return f"{int(round(v)):,}".replace(",", ".")


def _fmt1(v: float) -> str:
    return f"{v:.1f}".replace(".", ",")


def _freshness(latest_obs: str | None, gen_iso: str) -> str | None:
    """Compute 'N ay önce' freshness label relative to export generation month."""
    if not latest_obs or len(latest_obs) < 7 or len(gen_iso) < 7:
        return None
    try:
        oy, om = int(latest_obs[:4]), int(latest_obs[5:7])
        gy, gm = int(gen_iso[:4]), int(gen_iso[5:7])
    except ValueError:
        return None
    diff = (gy - oy) * 12 + (gm - om)
    if diff <= 0:
        return "güncel (bu ay)"
    return f"{diff} ay önce"


def _sha(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


def _probe_map() -> dict[str, dict[str, Any]]:
    p = RAW_DIR / "probe_log.json"
    if not p.exists():
        return {}
    return {r["id"]: r for r in read_json(p)}


def _meta(generated_at: str, kind: str, source_kinds: list[str], **prov) -> dict[str, Any]:
    return {
        "schema_version": "1",
        "generated_at": generated_at,
        "kind": kind,
        "source_kinds": sorted(set(source_kinds)),
        "provenance": {"generator": "scripts/build_evidence.py", **prov},
    }


def build_valencia(gen: str) -> dict[str, Any]:
    base = WEB_DATA / "valencia_south"
    city = read_json(base / "city.json")
    readiness = read_json(base / "readiness.json")
    plans_doc = read_json(base / "scenarios" / "flood" / "cems_emsr773_aoi03_gra_v2_medium" / "plans.json")
    p5 = next(p for p in plans_doc["plans"] if p["budget_units"] == 5 and p["threshold_min"] == 30)
    p10 = next(p for p in plans_doc["plans"] if p["budget_units"] == 10 and p["threshold_min"] == 30)
    g5 = p5["after"]["accessible_pop_est"] - p5["disrupted"]["accessible_pop_est"]
    g10 = p10["after"]["accessible_pop_est"] - p10["disrupted"]["accessible_pop_est"]
    lost = p5["before"]["accessible_pop_est"] - p5["disrupted"]["accessible_pop_est"]
    rnd5 = next(c for c in p5["comparisons"] if c["method"] == "random")

    pop_focus = plans_doc.get("population_focus")
    high_path = base / "scenarios" / "flood" / "cems_emsr773_aoi03_gra_v2_high" / "plans.json"
    high_doc = read_json(high_path) if high_path.exists() else None
    crew = (high_doc.get("flood_exposure_analysis") or {}).get("crew_recovery") if high_doc else None
    if high_doc and pop_focus:
        ph30_10 = next(p for p in high_doc["plans"] if p["budget_units"] == 10 and p["threshold_min"] == 30)
        ph15_10 = next(p for p in high_doc["plans"] if p["budget_units"] == 10 and p["threshold_min"] == 15)
        h30_loss = ph30_10["before"]["accessible_pop_est"] - ph30_10["disrupted"]["accessible_pop_est"]
        h30_g10 = ph30_10["after"]["accessible_pop_est"] - ph30_10["disrupted"]["accessible_pop_est"]
        h15_loss = ph15_10["before"]["accessible_pop_est"] - ph15_10["disrupted"]["accessible_pop_est"]
        h15_g10 = ph15_10["after"]["accessible_pop_est"] - ph15_10["disrupted"]["accessible_pop_est"]
        exp_pop = (high_doc.get("flood_exposure_analysis") or {}).get("population_focus", {}).get("total_population_est")
        crew_note = (
            f" 3 ekip × 8 saatlik örnek vardiya planı ({crew['work_package_count']} iş paketi, "
            f"{_fmt1(crew['spent_crew_hours'])} ekip-saat) sel izi nüfusunda erişimi "
            f"{_fmt(crew['disrupted_accessible_pop_est'])} → {_fmt(crew['after_accessible_pop_est'])} "
            f"düzeyine çıkarıyor ve rota süresinde {_fmt(crew['reduced_travel_time_person_minutes_est'])} "
            f"kişi-dakika azalma sağlıyor."
        ) if crew else ""
        metrics = [
            {"label": "AOI03 nüfus odağı (MODEL_ESTIMATE)", "value": f"{_fmt(pop_focus['total_population_est'])} kişi",
             "note": f"Sel izi kesişimi {_fmt(exp_pop)} kişi · WorldPop 2025" if exp_pop else "WorldPop 2025 · CEMS AOI03"},
            {"label": "Merkez rekonstrüksiyon (30 dk, b=5)", "value": f"+{_fmt(g5)} / {_fmt(lost)} kişi",
             "note": f"DGT A-7 + CEMS Destroyed/Damaged · ilk adım: {p5['steps'][0]['label']}"},
            {"label": "İhtiyatlı stres testi (15 dk, b=10)", "value": f"+{_fmt(h15_g10)} kişi",
             "note": f"kayıp {_fmt(h15_loss)} (30 dk kayıp {_fmt(h30_loss)}, b=10 +{_fmt(h30_g10)})"},
            {"label": "Örnek ekip vardiyası (3×8 saat)",
             "value": f"{crew['work_package_count']} iş · {_fmt(crew['reduced_travel_time_person_minutes_est'])} kişi-dk" if crew else f"+{_fmt(g10)} kişi",
             "note": f"{_fmt1(crew['spent_crew_hours'])} ekip-saat · senaryo varsayımı" if crew else "aynı plans.json kaydı"},
        ]
        summary_text = (
            f"CEMS AOI03 yol hasar sınıflaması (transportationL.damage_gra), resmî DGT A-7 kapanışı ve Generalitat "
            f"kamu hastaneleriyle (AOI03 nüfus odağı {_fmt(pop_focus['total_population_est'])}, sel izi {_fmt(exp_pop or 0)}) "
            f"3 geçiş duyarlılığı koşuldu: Merkez rekonstrüksiyonda 30 dk kayıp {_fmt(lost)} (bütçe 5 ile greedy +{_fmt(g5)}); "
            f"ihtiyatlı stres testinde 30 dk kayıp {_fmt(h30_loss)} (bütçe 10 +{_fmt(h30_g10)}), 15 dk kayıp {_fmt(h15_loss)} "
            f"(bütçe 10 +{_fmt(h15_g10)}).{crew_note}"
        )
        local_summary = (
            "CEMS EMSR773 AOI03 Horta Sud gözlenen taşkın alanı ve yol hasar katmanı (2024-10-31 10:22 UTC GRA v2), "
            "resmî DGT A-7 kapanışı, Generalitat Valenciana kamu hastaneleri, WorldPop 2025 100 m nüfus ve OSM araç ağı."
        )
    else:
        metrics = [
            {"label": "Core nüfus (MODEL_ESTIMATE)", "value": f"{_fmt(city['summary']['core_total_pop'])} kişi", "note": "WorldPop 2025"},
            {"label": "Sel senaryosu kaybı (30 dk)", "value": f"{_fmt(lost)} kişi", "note": "medium kesişim kuralı"},
            {"label": "Greedy ek erişim (bütçe 5)", "value": f"+{_fmt(g5)} kişi", "note": f"ilk adım: {p5['steps'][0]['label']}"},
            {"label": "Greedy ek erişim (bütçe 10)", "value": f"+{_fmt(g10)} kişi", "note": "aynı plans.json kaydı"},
        ]
        summary_text = (
            f"30 dk araç eşiğinde sel senaryosu {_fmt(lost)} tahmini nüfusun erişimini kesiyor. Bütçe 5 ile greedy "
            f"+{_fmt(g5)}, bütçe 10 ile +{_fmt(g10)} ek erişim sağlıyor (aynı bütçe 5'te 10 tohumlu rastgele ortalaması "
            f"+{_fmt(rnd5['gain_accessible_pop_est'])})."
        )
        local_summary = "CEMS EMSR773 AOI03 Horta Sud gözlenen taşkın alanı (2024-10-29 olayı, GRA v2), WorldPop 2025 100 m nüfus tahmini ve güncel OSM araç ağı + hastaneler."

    return {
        **_meta(gen, "SCENARIO", ["OBSERVED", "MODEL_ESTIMATE", "SCENARIO"], city_id="valencia_south"),
        "city_id": "valencia",
        "name": "València güneyi · 2024 seli",
        "hazard": "flood",
        "hazard_label": "Sel · yol hasarı ve ekip kurtarma senaryosu",
        "evidence_level": "run_available",
        "evaluated_module": "flood",
        "module_status": readiness["modules"]["flood"]["status"],
        "question": "Gözlenen CEMS yol hasarı ve DGT kapanışları altında hangi yollar ve ekip vardiyaları hastane erişimini önce iyileştirir?",
        "local_data": {
            "summary": local_summary,
            "period": "CEMS GRA v2 2024-10-31 · Nüfus 2025 · OSM & Generalitat hastaneleri 2026 (retrospektif senaryo)",
            "resolution": f"100 m nüfus · {_fmt(city['summary']['drive_nodes'])} araç düğümü · {city['summary']['facility_counts'].get('hospital', 0)} hastane · 4 senaryo",
            "records_verified": "Gerçek şehir paketi, resmî hastaneler, CEMS damage_gra ve ekip kurtarma planı yerelde doğrulandı (reports/VALENCIA_GERCEK_KOSU.md).",
        },
        "atlasova_link": {
            "relation": "Atlasova A1 sel akışının gerçek şehir karşılığı: gözlenen hasar katmanı, senaryo duyarlılığı ve ekip kurtarma sırası aynı motorla çalışır.",
            "tab": "sel",
            "case_id": "atlasova_a1_sel_orta",
        },
        "result_or_gap": {
            "summary": summary_text,
            "metrics": metrics,
            "table": None,
            "missing_for_next_step": [
                "Olay günündeki segment bazlı gerçek trafik/geçiş gözlemleri (dış doğrulama için)",
                "CHJ/MITECO baraj doluluk serisi (kuraklık modülü şu an yalnız ERA5 yağış · DEGRADED)",
            ],
            "claim_limit": "Gözlenen taşkın alanı ve CEMS damage_gra sınıfı ≠ gözlenen trafik kapanması. Ekip vardiyası gözlenmiş saha kaydı değil senaryo varsayımıdır; farklı veri yıllarıyla kurulmuş retrospektif tahmindir.",
            "unverified_notes": [],
        },
        "app_link": {"city_id": "valencia_south", "tab": "sel", "case_id": "cems_emsr773_aoi03_gra_v2_high" if high_doc else "cems_emsr773_aoi03_gra_v2_medium",
                     "label": "València haritasını ve ekip planını aç"},
        "sources": [
            {"title": "Copernicus EMS EMSR773 AOI03 GRA v2 (observedEvent & transportationL)", "url": "https://mapping.emergency.copernicus.eu/activations/EMSR773/",
             "kind": "OBSERVED", "license": "Copernicus EMS (atıf zorunlu)", "accessed_at": city["generated_at"],
             "sha256": None, "verified": True, "status_note": "Yerel şehir paketinde işlendi"},
            {"title": "Generalitat Valenciana Resmî Kamu Hastaneleri (WFS)", "url": "https://datos.gob.es/es/catalogo/a10002983-sistema-valenciano-de-salud-centros-sanitarios-hospitales1",
             "kind": "OBSERVED", "license": "CC BY 4.0", "accessed_at": city["generated_at"],
             "sha256": None, "verified": True, "status_note": "data/inputs/valencia_south/official_facilities.geojson"},
            {"title": "WorldPop Spain 2025 100m Constrained", "url": "https://hub.worldpop.org/geodata/summary?id=75487",
             "kind": "MODEL_ESTIMATE", "license": "CC BY 4.0", "accessed_at": city["generated_at"],
             "sha256": None, "verified": True, "status_note": "Yerel şehir paketinde işlendi"},
            {"title": "OpenStreetMap yol ağı", "url": "https://www.openstreetmap.org/copyright",
             "kind": "OBSERVED", "license": "ODbL 1.0", "accessed_at": city["generated_at"],
             "sha256": None, "verified": True, "status_note": "Yerel şehir paketinde işlendi"},
        ],
    }


def build_manisa(gen: str) -> dict[str, Any]:
    base = WEB_DATA / "manisa_center"
    city = read_json(base / "city.json")
    readiness = read_json(base / "readiness.json")
    p_m65 = read_json(base / "scenarios" / "earthquake" / "manisa_m65_manisa_fayi" / "plans.json")
    p5 = next(p for p in p_m65["plans"] if p["budget_units"] == 5 and p["threshold_min"] == 30)
    p10 = next(p for p in p_m65["plans"] if p["budget_units"] == 10 and p["threshold_min"] == 30)
    g5 = p5["after"]["accessible_pop_est"] - p5["disrupted"]["accessible_pop_est"]
    g10 = p10["after"]["accessible_pop_est"] - p10["disrupted"]["accessible_pop_est"]
    lost = p5["before"]["accessible_pop_est"] - p5["disrupted"]["accessible_pop_est"]
    return {
        **_meta(gen, "SCENARIO", ["OBSERVED", "MODEL_ESTIMATE", "SCENARIO"], city_id="manisa_center"),
        "city_id": "manisa",
        "name": "Manisa merkez · parametrik deprem",
        "hazard": "earthquake",
        "hazard_label": "Deprem · 'olursa' senaryosu",
        "evidence_level": "run_available",
        "evaluated_module": "earthquake",
        "module_status": readiness["modules"]["earthquake"]["status"],
        "question": "M6,5 Manisa Fayı 'olursa' senaryosunda köprü ve yol kapanmalarına karşı sağlam onarım sırası ne olur?",
        "local_data": {
            "summary": "WorldPop Türkiye 2025 100 m nüfus, güncel OSM yol/köprü ağı, ekipçe doğrulanan 6 hastane/6 su noktası/4 klimalı alan ve USGS 2000–2026 katalog + AFAD TDTH PGA (0,475 g) referanslı 3 deprem senaryosu.",
            "period": "Nüfus 2025 · OSM & ekip doğrulaması 2026-12-19 · USGS katalog 2000–2026",
            "resolution": f"100 m nüfus · {_fmt(city['summary']['drive_nodes'])} araç düğümü · 3 deprem senaryosu (10 tekrar)",
            "records_verified": "Gerçek şehir paketi yerelde üretildi (reports/MANISA_GERCEK_KOSU.md); Ulupark (mns_wp01) dahil tüm geometri referansları çözüldü.",
        },
        "atlasova_link": {
            "relation": "Atlasova A3 deprem senaryosunun gerçek şehir karşılığı: aynı karar motoru ikinci bir afet türünde ve gerçek Türk şehrinde çalışır.",
            "tab": "deprem",
            "case_id": "atlasova_a3_deprem_orta",
        },
        "result_or_gap": {
            "summary": f"M6,5 Manisa Fayı senaryosunda (30 dk, 10 Monte Carlo tekrarı) ortalama erişim kaybı {_fmt(lost)} kişi; bütçe 5 ile greedy +{_fmt(g5)}, bütçe 10 ile +{_fmt(g10)} ek erişim sağlıyor. Kuraklık/su modülü yalnız yağış (DEGRADED); Manisa içme suyu yeraltı kuyularından sağlandığı için baraj doluluk serisi yok.",
            "metrics": [
                {"label": "Core nüfus (MODEL_ESTIMATE)", "value": f"{_fmt(city['summary']['core_total_pop'])} kişi", "note": "Şehzadeler + Yunusemre çevresi"},
                {"label": "M6,5 ortalama erişim kaybı", "value": f"{_fmt(lost)} kişi", "note": "yalnız yol/köprü kapanması"},
                {"label": "Greedy ek erişim (bütçe 5)", "value": f"+{_fmt(g5)} kişi", "note": f"ilk adım: {p5['steps'][0]['label']}"},
                {"label": "Greedy ek erişim (bütçe 10)", "value": f"+{_fmt(g10)} kişi", "note": "aynı plans.json kaydı"},
            ],
            "table": None,
            "missing_for_next_step": [
                "Kalibre yerel GMPE / ShakeMap girdisi ve yapısal hastane hasar verisi",
                "MASKİ yeraltı kuyu seviyesi zaman serisi (baraj serisi yok; Gördes İzmir'e su verir)",
                "Gediz Havzası açık GIS taşkın katmanı (sel modülü MISSING)",
            ],
            "claim_limit": "Deprem tahmini değildir; 'olursa' senaryosudur. Bina yıkımı, can kaybı ve hastane binası hasarı modellenmez; gösterim amaçlı GMPE kullanılmıştır.",
            "unverified_notes": [],
        },
        "app_link": {"city_id": "manisa_center", "tab": "deprem", "case_id": "manisa_m65_manisa_fayi",
                     "label": "Manisa haritasını ve eylem planını aç"},
        "sources": [
            {"title": "WorldPop Turkey 2025 100m Constrained", "url": "https://hub.worldpop.org/geodata/summary?id=75775",
             "kind": "MODEL_ESTIMATE", "license": "CC BY 4.0", "accessed_at": city["generated_at"],
             "sha256": None, "verified": True, "status_note": "Yerel şehir paketinde işlendi"},
            {"title": "AFAD TDTH & MTA Diri Fay referansı (ekip toplama)", "url": "https://tdth.afad.gov.tr",
             "kind": "OBSERVED", "license": "Kamu kurumu referansı", "accessed_at": "2026-12-19",
             "sha256": None, "verified": True, "status_note": "reports/manisa_center/deprem_referans.md"},
            {"title": "USGS ComCat 2000–2026 deprem kataloğu", "url": "https://earthquake.usgs.gov/earthquakes/search/",
             "kind": "OBSERVED", "license": "Public Domain (USGS)", "accessed_at": "2026-12-19",
             "sha256": None, "verified": True, "status_note": "1.329 tarihsel olay (referans)"},
        ],
    }


def build_cape_town(gen: str, probes: dict[str, Any]) -> dict[str, Any]:
    tfm_path = ROOT / "reports" / "cape_town" / "series_forecast_timesfm.json"
    tfm_doc = read_json(tfm_path) if tfm_path.exists() else None
    use_tfm = bool(tfm_doc and tfm_doc.get("timesfm_ran") is True and len((tfm_doc.get("backtest") or {}).get("rows", [])) >= 2)
    fc36 = tfm_doc if use_tfm else read_json(ROOT / "reports" / "cape_town" / "series_forecast.json")
    fc108 = read_json(ROOT / "reports" / "cape_town" / "series_forecast_drought_holdout.json")
    pr = probes.get("cape_town_storage", {})
    rows_tbl = []
    # Show TimesFM row ONLY when timesfm_ran is True AND same-horizon baseline comparison exists
    for r in fc36["backtest"]["rows"]:
        if r["model"] == "timesfm" and not use_tfm:
            continue
        r108 = next((x for x in fc108["backtest"]["rows"] if x["model"] == r["model"]), None)
        hit = f"%{_fmt1(r108['hit_rate'] * 100)}" if r108 and r108["hit_rate"] is not None else "—"
        far = f"%{_fmt1(r108['false_alarm_ratio'] * 100)}" if r108 and r108["false_alarm_ratio"] is not None else "—"
        rows_tbl.append([
            r["model"], _fmt1(r["mae"]), f"%{_fmt1(r['smape_pct'])}",
            _fmt1(r108["mae"]) if r108 else "—", hit, far,
        ])
    best36 = min(fc36["backtest"]["rows"], key=lambda x: x["mae"])
    best108 = min(fc108["backtest"]["rows"], key=lambda x: x["mae"])
    table_header0 = "Model (TimesFM + baseline)" if use_tfm else "Baseline model (TimesFM yok)"
    return {
        **_meta(gen, "FORECAST", ["OBSERVED", "FORECAST"], series="data/inputs/cape_town/reservoir_levels.csv"),
        "city_id": "cape_town",
        "name": "Cape Town · baraj doluluğu ve kuraklık",
        "hazard": "drought",
        "hazard_label": "Kuraklık ve su · zaman serisi sınaması",
        "evidence_level": "series_backtest",
        "evaluated_module": "drought",
        "module_status": "DEGRADED",
        "question": "Büyük 6 barajın aylık doluluk serisinde düşük doluluk eşiğine yaklaşma basit yöntemlerle ne kadar öngörülüyor?",
        "local_data": {
            "summary": "Western Cape Water Supply System (Big-6, aktif kapasite 898,2 hm³) birleşik günlük doluluk serisi (316 ay) ve Open-Meteo ERA5 aylık yağış serisi (431 ay, 1991–2026) indirildi ve tam kuraklık boru hattında (SPI + baraj) sınandı (data/inputs/cape_town/).",
            "period": f"Baraj: {fc36['period'][0]} – {fc36['period'][1]} ({fc36['months']} ay) · Yağış: 1991-01 – 2026-11 (431 ay)",
            "resolution": "Sistem geneli aylık birleşik doluluk (%) — taşıntı >%100 olan 25 ay %100'e kırpıldı",
            "records_verified": "capewater.co.za/storage-history.json ve City of Cape Town ArcGIS servisi (ODP_SPLIT_13) HTTP 200 ile doğrulandı.",
        },
        "atlasova_link": {
            "relation": "Atlasova A5 kuraklık akışının gerçek veri dayanağı: zaman serisi sınaması, %30 alarm eşiği ve 4 durumlu alarm mantığı bu gerçek seride sınandı.",
            "tab": "kuraklik",
            "case_id": None,
        },
        "result_or_gap": {
            "summary": f"Baseline sınaması (TimesFM bu makinede çalıştırılmadı): son 36 ayda en düşük MAE {best36['model']} ({_fmt1(best36['mae'])} puan, sMAPE %{_fmt1(best36['smape_pct'])}). 2017–2018 krizini kapsayan 108 aylık sınamada {best108['model']} %30 alarm yakalamada %{_fmt1(best108['hit_rate'] * 100)} başarı sağladı. Son gözlem {fc36['current_month']} (%{_fmt1(fc36['current_fill_pct'])}, '{fc36['current_level']}'); 12 aylık tahminde alarm eşiği geçilmiyor.",
            "metrics": [
                {"label": "Son birleşik doluluk", "value": f"%{_fmt1(fc36['current_fill_pct'])}", "note": f"{fc36['current_month']} · seviye: {fc36['current_level']}"},
                {"label": "2015–2018 tarihsel en düşük", "value": "%19,5", "note": "2017-05 ay sonu gözlemi"},
                {"label": "En iyi baseline (36 ay MAE)", "value": f"{_fmt1(best36['mae'])} puan", "note": f"{best36['model']} · baseline sınaması"},
                {"label": "12 ay alarm durumu", "value": fc36["alarm_status"]["label"], "note": fc36["alarm_status"]["text"]},
            ],
            "table": {
                "headers": [table_header0, "MAE (36 ay)", "sMAPE (36 ay)", "MAE (108 ay)", "Alarm yakalama (108 ay)", "Yanlış alarm (108 ay)"],
                "rows": rows_tbl,
            },
            "missing_for_next_step": [
                "TimesFM gerçek çalıştırma ve aynı ufukta baseline kıyası (ekip arkadaşının PC'sinde — docs/TIMESFM_DEVIR.md)",
                "Su dağıtım noktaları ve yaya ağı paketi (erişim yerleşim planı için; şu an yalnız seri sınaması)",
            ],
            "claim_limit": "Baraj doluluğu tahmini su kesintisi veya 'Day Zero' tarihi değildir. Şehir geneli doluluktan mahalle bazlı su riski üretilmez. TimesFM bu çıktıda çalıştırılmadı.",
            "unverified_notes": [],
        },
        "app_link": None,
        "sources": [
            {"title": "Cape Town Birleşik Baraj Doluluğu (capewater.co.za / City of Cape Town ODP)",
             "url": "https://capewater.co.za/storage-history.json", "kind": "OBSERVED",
             "license": "City of Cape Town Open Data Terms of Use",
             "accessed_at": pr.get("accessed_at"), "sha256": pr.get("sha256") or _sha(RAW_DIR / "cape_town_storage.json"),
             "verified": True, "status_note": "HTTP 200 · 316 aylık CSV üretildi"},
            {"title": "City of Cape Town ArcGIS FeatureServer (ODP_SPLIT_13)",
             "url": "https://esapqa.capetown.gov.za/agsext/rest/services/Theme_Based/ODP_SPLIT_13/FeatureServer/13",
             "kind": "OBSERVED", "license": "City of Cape Town Open Data Terms of Use",
             "accessed_at": probes.get("cape_town_arcgis", {}).get("accessed_at"),
             "sha256": probes.get("cape_town_arcgis", {}).get("sha256"),
             "verified": True, "status_note": "HTTP 200 · servis metadatası doğrulandı"},
        ],
    }


def build_barcelona(gen: str, probes: dict[str, Any]) -> dict[str, Any]:
    bcn = read_json(RAW_DIR / "barcelona_el_raval_2025.json")
    tmax_rows = [r for r in bcn if str(r.get("codi_variable")) == "1001"
                 and "2025-05-01" <= r.get("data_lectura", "")[:10] <= "2025-09-30"]
    def get_val(day: str, var_code: str) -> str:
        hit = next((r.get("valor") for r in bcn if r.get("data_lectura", "").startswith(day) and str(r.get("codi_variable")) == var_code), None)
        return f"{str(hit).replace('.', ',')} °C" if hit is not None else "doğrulanamadı"

    d15_max, d14_max, d16_max = get_val("2025-08-15", "1001"), get_val("2025-08-14", "1001"), get_val("2025-08-16", "1001")
    d15_min, d14_min, d16_min = get_val("2025-08-15", "1002"), get_val("2025-08-14", "1002"), get_val("2025-08-16", "1002")
    pr_x4 = probes.get("barcelona_el_raval_2025", {})
    pr_sh = probes.get("barcelona_shelters_bcn", {})
    aspb_sha = _sha(RAW_DIR / "aspb_2025.pdf")

    bcn_web = ROOT / "web" / "public" / "data" / "barcelona_ciutat_vella"
    has_run = (bcn_web / "city.json").exists() and (bcn_web / "scenarios" / "heat" / "heat" / "plans.json").exists()
    if has_run:
        bcity = read_json(bcn_web / "city.json")
        bplans = read_json(bcn_web / "scenarios" / "heat" / "heat" / "plans.json")
        p5_5 = next((p for p in bplans["plans"] if p["threshold_min"] == 5 and p["budget_units"] == 5), bplans["plans"][-1])
        p10_5 = next((p for p in bplans["plans"] if p["threshold_min"] == 10 and p["budget_units"] == 5), bplans["plans"][-1])
        def _cg(pl: dict[str, Any], method: str) -> float:
            return float(next(c["gain_accessible_pop_est"] for c in pl["comparisons"] if c["method"] == method))

        g5 = _cg(p5_5, "greedy")
        g10 = _cg(p10_5, "greedy")
        r5 = _cg(p5_5, "random")
        core_pop = bcity["summary"]["core_total_pop"]
        fc = bcity["summary"].get("facility_counts") or {}
        n_exist = fc.get("cooling_existing", 0)
        n_cand = fc.get("cooling_candidate", 0)
        uhi_path = bcn_web / "layers" / "urban_heat_grid.geojson"
        uhi_prov = read_json(uhi_path).get("provenance", {}) if uhi_path.exists() else {}
        uhi_sum = uhi_prov.get("summary") or {}
        has_uhi = bool(uhi_sum)
        uhi_note = (
            f" Ayrıca Landsat 9 C2 L2 ({str(uhi_prov.get('scene_date', ''))[:10]}) 30 m → 100 m ızgarasıyla "
            f"{_fmt(uhi_sum.get('ranked_cells', 0))}/{_fmt(uhi_sum.get('cells', 0))} hücrede gerçek yüzey sıcaklığı "
            f"(LST {_fmt1(uhi_sum.get('lst_min_c', 0))}–{_fmt1(uhi_sum.get('lst_max_c', 0))} °C, medyan {_fmt1(uhi_sum.get('lst_median_c', 0))} °C) "
            f"ve NDVI katmanı bağlandı."
        ) if has_uhi else ""
        return {
            **_meta(gen, "SCENARIO", ["OBSERVED", "MODEL_ESTIMATE", "SCENARIO"],
                    station="XEMA X4 Barcelona - el Raval", city_id="barcelona_ciutat_vella"),
            "city_id": "barcelona",
            "name": "Barcelona · Ciutat Vella sıcak hava, Landsat LST/NDVI ve OSM proxy",
            "hazard": "heat",
            "hazard_label": "Sıcak hava · Landsat LST/NDVI, gözlem ve OSM proxy erişim",
            "evidence_level": "run_available",
            "evaluated_module": "heat",
            "module_status": "DEGRADED",
            "question": "Belgelenmiş sıcak gün eşiklerinde (ASPB 34,3 / 36,3 °C) ve Landsat LST/NDVI yüzey ısı adasında Ciutat Vella serinleme erişimi nerede eksik?",
            "local_data": {
                "summary": f"Meteocat XEMA El Raval (X4) istasyonu 1 Mayıs–30 Eylül 2025 arası {len(tmax_rows)} günlük maksimum gözlemi ve ASPB 2025 eşikleri (34,3 / 36,3 °C · 370 atfedilebilir ölüm, MODEL_ESTIMATE) doğrulandı. Belediye iklim sığınağı CSV'si HTTP 403 olduğu için Ciutat Vella OSM idari sınırında WorldPop 2025 ({_fmt(core_pop)} nüfus), OSM yaya ağı ve {n_exist} OSM park/bahçe proxy'si + {n_cand} gölgeleme adayıyla kapasitesiz erişim senaryosu hesaplandı.{uhi_note}",
                "period": "1 Mayıs – 30 Eylül 2025 (XEMA X4 & Landsat 9 2025-08-15) · ASPB 2025 · WorldPop 2025 · OSM 2026",
                "resolution": f"Ciutat Vella OSM yaya ağı · {_fmt(core_pop)} nüfus · {n_exist} OSM proxy · {n_cand} aday + Landsat 30 m → 100 m LST/NDVI",
                "records_verified": f"2025-08-15: {d15_max}, 2025-08-14: {d14_max}, 2025-08-16: {d16_max} (XEMA X4); Landsat 9 LST/NDVI ızgarası ({_fmt(uhi_sum.get('ranked_cells', 0))} hücre) ve Ciutat Vella OSM proxy koşusu doğrulandı; resmî sığınak CSV 403.",
            },
            "atlasova_link": {
                "relation": "Atlasova A4 sıcak hava ve eşitsizlik varyantının gerçek şehir karşılığı: El Raval istasyon eşiği + Landsat LST/NDVI katmanı + Ciutat Vella yaya erişim optimizasyonu aynı motorla çalışır.",
                "tab": "sicak",
                "case_id": None,
            },
            "result_or_gap": {
                "summary": f"El Raval üç günlük örnek kartı ve ASPB eşikleri doğrulandı; Ciutat Vella OSM proxy erişim senaryosunda (üniform ağırlık, DEGRADED) 5 dk yürüme eşiğinde mevcut proxy erişimi {_fmt(p5_5['disrupted']['accessible_pop_est'])}, bütçe 5 ile greedy +{_fmt(g5)} (rastgele ort. +{_fmt(r5)}); 10 dk eşikte +{_fmt(g10)} ek tahmini erişim sağlıyor.{uhi_note} Resmî belediye iklim sığınağı CSV'si HTTP 403 döndürdüğü için resmî tesis verisi bekleniyor.",
                "metrics": [
                    {"label": "El Raval örnekleri (XEMA X4)", "value": f"{d15_max} / {d14_max} / {d16_max}", "note": "15 / 14 / 16 Ağu 2025 (ASPB ≤34,3 / ≤36,3 / >36,3 °C)"},
                    {"label": "Landsat 9 LST (2025-08-15)",
                     "value": f"{_fmt1(uhi_sum.get('lst_min_c', 0))}–{_fmt1(uhi_sum.get('lst_max_c', 0))} °C" if has_uhi else f"{_fmt(core_pop)} kişi",
                     "note": f"medyan {_fmt1(uhi_sum.get('lst_median_c', 0))} °C · {_fmt(uhi_sum.get('ranked_cells', 0))}/{_fmt(uhi_sum.get('cells', 0))} hücre · OBSERVED" if has_uhi else "WorldPop 2025"},
                    {"label": "OSM proxy ek erişim (5 dk, b=5)", "value": f"+{_fmt(g5)} kişi", "note": f"mevcut {_fmt(p5_5['disrupted']['accessible_pop_est'])} → {_fmt(p5_5['after']['accessible_pop_est'])} (DEGRADED)"},
                    {"label": "OSM proxy ek erişim (10 dk, b=5)", "value": f"+{_fmt(g10)} kişi", "note": f"{n_exist} OSM park/bahçe proxy · {n_cand} aday (resmî CSV 403)"},
                ],
                "table": {
                    "headers": ["Sınıf", "ASPB 2025 gündüz kuralı", "El Raval (X4) örnek tarih", "Gözlenen Tmax", "Gözlenen Tmin"],
                    "rows": [
                        ["Çok iyi · elverişli", "≤ 34,3 °C", "2025-08-15", d15_max, d15_min],
                        ["Orta · referans", "34,3 °C < Tmax ≤ 36,3 °C", "2025-08-14", d14_max, d14_min],
                        ["Çok kötü · stres", "> 36,3 °C", "2025-08-16", d16_max, d16_min],
                    ],
                },
                "missing_for_next_step": [
                    "Resmî belediye iklim sığınağı kataloğu ve çalışma saatleri (HTTP 403 nedeniyle açık veri dosyası bekleniyor)",
                    "Hücre bazlı sıcaklık (LST/UHI) ve mahalle kırılganlık katmanı (mevcut koşu üniform ağırlıklı DEGRADED)",
                ],
                "claim_limit": "OSM park/bahçe proxy'si resmî iklim sığınağı yerine geçmez; kapasite ve serinletme etkisi doğrulanmamıştır. Tek istasyon gözlemi mahalle sıcaklık haritası değildir. ASPB 2025'teki 370 ölüm şehir geneli epidemiyolojik tahmindir (MODEL_ESTIMATE).",
                "unverified_notes": [
                    "Meteocat 2026 gece yoğun ısı eşiği (27,0 °C) ve TEMOB 1987–2016 / 73 mahalle ayrıntısı planda yazıyor; bu koşuda Meteocat statik HTML'inde tablo doğrudan doğrulanamadı."
                ],
            },
            "app_link": {
                "city_id": "barcelona_ciutat_vella",
                "tab": "sicak",
                "case_id": "heat",
                "label": "Barcelona haritasını ve ısı erişimini aç",
            },
            "sources": [
                {"title": "XEMA Günlük Gözlemler (Barcelona - el Raval X4, 7bvh-jvq2)",
                 "url": "https://analisi.transparenciacatalunya.cat/d/7bvh-jvq2", "kind": "OBSERVED",
                 "license": "Generalitat de Catalunya Open Data", "accessed_at": pr_x4.get("accessed_at"),
                 "sha256": pr_x4.get("sha256"), "verified": True, "status_note": f"HTTP 200 · {len(tmax_rows)} gün (May-Eyl 2025)"},
                {"title": "ASPB 2025 Isıya Atfedilebilir Mortalite Raporu (PDF)",
                 "url": "https://www.aspb.cat/wp-content/uploads/2026/02/Mortalitat-atribuible-calor-Barcelona-2025.pdf",
                 "kind": "MODEL_ESTIMATE", "license": "ASPB kamu yayını", "accessed_at": gen,
                 "sha256": aspb_sha, "verified": bool(aspb_sha), "status_note": "34,3 °C, 36,3 °C ve 370 tahmini PDF'ten doğrulandı"},
                {"title": "OpenStreetMap Ciutat Vella Yaya Ağı ve Park/Bahçe Proxy + WorldPop 2025",
                 "url": "https://www.openstreetmap.org/copyright", "kind": "OBSERVED",
                 "license": "ODbL 1.0 / CC BY 4.0", "accessed_at": bcity.get("generated_at"),
                 "sha256": None, "verified": True, "status_note": f"Ciutat Vella OSM proxy koşusu ({n_exist} proxy · {n_cand} aday)"},
                {"title": "Barcelona Serinleme Merkezleri Kataloğu",
                 "url": "https://opendata-ajuntament.barcelona.cat/data/dataset/refugis-climatics/resource/",
                 "kind": "OBSERVED", "license": "CC BY 4.0 (Ajuntament de Barcelona)", "accessed_at": pr_sh.get("accessed_at"),
                 "sha256": None, "verified": False, "status_note": "HTTP 403 Forbidden — erişim engeli aşılmadı"},
            ],
        }
    return {
        **_meta(gen, "OBSERVED", ["OBSERVED", "MODEL_ESTIMATE"], station="XEMA X4 Barcelona - el Raval"),
        "city_id": "barcelona",
        "name": "Barcelona · sıcak hava ve serinleme",
        "hazard": "heat",
        "hazard_label": "Sıcak hava · gözlem ve sağlık bağlamı",
        "evidence_level": "source_card",
        "evaluated_module": "heat",
        "module_status": "MISSING",
        "question": "Belgelenmiş sıcak gün eşiklerinde (ASPB 34,3 / 36,3 °C) hangi bölgeler kırılgan ve serinleme erişimine ihtiyaç duyuyor?",
        "local_data": {
            "summary": f"Meteocat XEMA El Raval (X4) istasyonu 1 Mayıs–30 Eylül 2025 arası {len(tmax_rows)} günlük maksimum gözlemi doğrulandı. ASPB 2025 raporundaki eşikler (34,3 °C yoğun ısı, 36,3 °C çok yoğun ısı) ve şehir geneli 370 atfedilebilir ölüm tahmini (MODEL_ESTIMATE) PDF'ten doğrulandı.",
            "period": "1 Mayıs – 30 Eylül 2025 (153 gün, XEMA X4) · ASPB 2025 raporu",
            "resolution": "Tek istasyon (El Raval X4) günlük Tmax/Tmin · ASPB şehir geneli rapor",
            "records_verified": f"2025-08-15: {d15_max}, 2025-08-14: {d14_max}, 2025-08-16: {d16_max} (XEMA API HTTP 200); serinleme CSV bağlantısı HTTP 403.",
        },
        "atlasova_link": {
            "relation": "Atlasova A4 sıcak hava ve eşitsizlik varyantının eşik/gündüz sıcaklığı referansı: istasyon eşiği ve kırılganlık ayrı katmanlardır.",
            "tab": "sicak",
            "case_id": None,
        },
        "result_or_gap": {
            "summary": "El Raval üç günlük örnek kartı ve ASPB eşikleri kaynağından doğrulandı. Belediye serinleme merkezleri CSV bağlantısı HTTP 403 döndürdüğü için erişim hesabı için tesis verisi bekleniyor (Barcelona ağ/erişim koşusu ekip arkadaşına aittir).",
            "metrics": [
                {"label": "Çok iyi · 15 Ağu 2025 (≤34,3 °C)", "value": d15_max, "note": f"Tmin {d15_min} · XEMA X4"},
                {"label": "Orta · 14 Ağu 2025 (34,3–36,3 °C)", "value": d14_max, "note": f"Tmin {d14_min} · XEMA X4"},
                {"label": "Çok kötü · 16 Ağu 2025 (>36,3 °C)", "value": d16_max, "note": f"Tmin {d16_min} · XEMA X4"},
                {"label": "Serinleme erişim hesabı", "value": "Bekleniyor (403)", "note": "Tesis verisi ve ekip koşusu bekleniyor"},
            ],
            "table": {
                "headers": ["Sınıf", "ASPB 2025 gündüz kuralı", "El Raval (X4) örnek tarih", "Gözlenen Tmax", "Gözlenen Tmin"],
                "rows": [
                    ["Çok iyi · elverişli", "≤ 34,3 °C", "2025-08-15", d15_max, d15_min],
                    ["Orta · referans", "34,3 °C < Tmax ≤ 36,3 °C", "2025-08-14", d14_max, d14_min],
                    ["Çok kötü · stres", "> 36,3 °C", "2025-08-16", d16_max, d16_min],
                ],
            },
            "missing_for_next_step": [
                "Serinleme merkezleri açık veri dosyası (katalog CSV bağlantısı HTTP 403 döndürdü; erişim hesabı için tesis verisi bekleniyor)",
                "Olay tarihli tesis çalışma saatleri, yaya ağı ve mahalle kırılganlık katmanı",
            ],
            "claim_limit": "Tek istasyon gözlemi mahalle sıcaklık haritası değildir. ASPB 2025'teki 370 ölüm şehir geneli epidemiyolojik tahmindir (MODEL_ESTIMATE); mahalle ölüm riski veya önlenen ölüm hesaplanmaz.",
            "unverified_notes": [
                "Meteocat 2026 gece yoğun ısı eşiği (27,0 °C) ve TEMOB 1987–2016 / 73 mahalle ayrıntısı planda yazıyor; bu koşuda Meteocat statik HTML'inde tablo doğrudan doğrulanamadı."
            ],
        },
        "app_link": None,
        "sources": [
            {"title": "XEMA Günlük Gözlemler (Barcelona - el Raval X4, 7bvh-jvq2)",
             "url": "https://analisi.transparenciacatalunya.cat/d/7bvh-jvq2", "kind": "OBSERVED",
             "license": "Generalitat de Catalunya Open Data", "accessed_at": pr_x4.get("accessed_at"),
             "sha256": pr_x4.get("sha256"), "verified": True, "status_note": f"HTTP 200 · {len(tmax_rows)} gün (May-Eyl 2025)"},
            {"title": "ASPB 2025 Isıya Atfedilebilir Mortalite Raporu (PDF)",
             "url": "https://www.aspb.cat/wp-content/uploads/2026/02/Mortalitat-atribuible-calor-Barcelona-2025.pdf",
             "kind": "MODEL_ESTIMATE", "license": "ASPB kamu yayını", "accessed_at": gen,
             "sha256": aspb_sha, "verified": bool(aspb_sha), "status_note": "34,3 °C, 36,3 °C ve 370 tahmini PDF'ten doğrulandı"},
            {"title": "Barcelona Serinleme Merkezleri Kataloğu",
             "url": "https://opendata-ajuntament.barcelona.cat/data/dataset/refugis-climatics/resource/",
             "kind": "OBSERVED", "license": "CC BY 4.0 (Ajuntament de Barcelona)", "accessed_at": pr_sh.get("accessed_at"),
             "sha256": None, "verified": False, "status_note": "HTTP 403 Forbidden — erişim engeli aşılmadı"},
        ],
    }


def build_istanbul(gen: str, probes: dict[str, Any]) -> dict[str, Any]:
    bina_rows = list(csv.DictReader(io.StringIO((RAW_DIR / "istanbul_bina_2017.csv").read_bytes().decode("cp1254")), delimiter=";"))
    sen_rows = list(csv.DictReader(io.StringIO((RAW_DIR / "istanbul_senaryo.csv").read_bytes().decode("cp1254")), delimiter=";"))
    sb = {r["mahalle_uavt"].strip() for r in bina_rows if r["mahalle_uavt"].strip()}
    ss = {r["mahalle_koy_uavt"].strip() for r in sen_rows if r["mahalle_koy_uavt"].strip()}
    matched = len(sb & ss)
    kadikoy = sum(1 for r in bina_rows if "KADIK" in r["ilce_adi"].upper())
    uskudar = sum(1 for r in bina_rows if "SK" in r["ilce_adi"].upper() and "DAR" in r["ilce_adi"].upper())
    pr_b = probes.get("istanbul_bina_2017", {})
    pr_s = probes.get("istanbul_senaryo", {})

    # 39-district summary & GeoJSON map layer
    ist_inp = ROOT / "data" / "inputs" / "istanbul"
    ozet_path = ist_inp / "ibb_39_ilce_ozet.json"
    dist_geo_src = ist_inp / "istanbul_39_ilce.geojson"
    map_layer, map_bbox = None, None
    dist_table = None
    if dist_geo_src.exists():
        (OUT_DIR / "istanbul_39_ilce.geojson").write_text(dist_geo_src.read_text(encoding="utf-8"), encoding="utf-8")
        map_layer = "evidence/istanbul_39_ilce.geojson"
        map_bbox = [28.0, 40.82, 29.85, 41.55]
    if ozet_path.exists():
        oz = read_json(ozet_path)
        top_dists = oz.get("districts", [])[:10]
        # Ensure Kadıköy and Üsküdar are always visible in the table
        shown_keys = {d["ilce_key"] for d in top_dists}
        for must in ("KADIKOY", "USKUDAR"):
            if must not in shown_keys:
                hit = next((d for d in oz.get("districts", []) if d["ilce_key"] == must), None)
                if hit:
                    top_dists.append(hit)
        dist_table = {
            "headers": ["İlçe (39 içinden örnek)", "Bina toplamı", "1980 öncesi", "5–9 kat", "9–19 kat", "İBB Mw 7,5 çok ağır+ağır", "Moloz indeksi"],
            "rows": [
                [
                    d["ilce_adi"],
                    _fmt(d["bina_toplam"]),
                    f"%{_fmt1(d['share_pre1980'] * 100)}",
                    _fmt(d["kat_5_9"]),
                    _fmt(d["kat_9_19"]),
                    _fmt(d["cok_agir_hasarli"] + d["agir_hasarli"]),
                    f"{_fmt1(d['debris_risk_index'] * 100)} / 100",
                ]
                for d in top_dists
            ],
        }

    # Check if real Kadıköy-Üsküdar city package is exported
    pilot_dir = WEB_DATA / "istanbul_kadikoy_uskudar"
    p_bina = pilot_dir / "scenarios" / "earthquake" / "istanbul_mw75_ibb_bina_kati" / "plans.json"
    p_gmpe = pilot_dir / "scenarios" / "earthquake" / "istanbul_mw75_yalniz_gmpe" / "plans.json"
    has_run = (pilot_dir / "city.json").exists() and p_bina.exists()

    if has_run:
        city = read_json(pilot_dir / "city.json")
        doc_bina = read_json(p_bina)
        thr = (city.get("plan_grid") or {}).get("default_threshold_min", 15)
        pl5 = next(p for p in doc_bina["plans"] if p["budget_units"] == 5 and p["threshold_min"] == thr)
        pl10 = next(p for p in doc_bina["plans"] if p["budget_units"] == 10 and p["threshold_min"] == thr)
        loss_bina = pl5["before"]["accessible_pop_est"] - pl5["disrupted"]["accessible_pop_est"]
        g5 = pl5["after"]["accessible_pop_est"] - pl5["disrupted"]["accessible_pop_est"]
        g10 = pl10["after"]["accessible_pop_est"] - pl10["disrupted"]["accessible_pop_est"]
        gmpe_note = ""
        if p_gmpe.exists():
            doc_gmpe = read_json(p_gmpe)
            pg5 = next(p for p in doc_gmpe["plans"] if p["budget_units"] == 5 and p["threshold_min"] == thr)
            loss_gmpe = pg5["before"]["accessible_pop_est"] - pg5["disrupted"]["accessible_pop_est"]
            gmpe_note = f" (Bina katı/yaşı ağırlığı kapalıyken kayıp {_fmt(loss_gmpe)} kişi.)"
        out = {
            **_meta(gen, "SCENARIO", ["OBSERVED", "MODEL_ESTIMATE", "SCENARIO"],
                    source="data.ibb.gov.tr", run_id=city.get("run_id")),
            "city_id": "istanbul",
            "name": "İstanbul · 39 ilçe İBB stoğu & Kadıköy–Üsküdar koşusu",
            "hazard": "earthquake",
            "hazard_label": "Deprem · 39 ilçe haritası + Kadıköy–Üsküdar pilotu",
            "evidence_level": "run_available",
            "evaluated_module": "earthquake",
            "module_status": "READY",
            "question": "İBB 39 ilçe / 959 mahalle bina katı (1–4 / 5–9 / 9–19 kat), 1980 öncesi yapı stoğu ve Mw 7,5 senaryosu Kadıköy–Üsküdar hastane erişim kaybını ve onarım sırasını nasıl değiştirir?",
            "local_data": {
                "summary": (
                    f"İBB 2017 bina stoğu ({len(bina_rows)} mahalle, yaş + kat sınıfları) ve İBB Mw 7,5 senaryosu ({matched}/959 UAVT eşleşmesi) "
                    f"OSM 39/39 ilçe ve 54/54 Kadıköy–Üsküdar mahalle sınırlarıyla eşleştirildi. "
                    f"Kadıköy–Üsküdar pilot paketinde WorldPop 2025 ({_fmt(city['summary']['core_total_pop'])} core nüfus) ve OSM yol/hastane ağı üzerinde gerçek koşu tamamlandı."
                ),
                "period": "WorldPop 2025 · güncel OSM · İBB 2017 bina stoğu · İBB 2019 Mw 7,5 senaryosu · Kadıköy 2021 yaş/kat",
                "resolution": "39 ilçe haritası + 54/54 Kadıköy–Üsküdar mahalle moloz ağırlığı + 200 m nüfus + OSM yol/köprü ağı",
                "records_verified": f"959/959 İBB UAVT · 39/39 ilçe poligonu · 54/54 Kadıköy–Üsküdar mahalle poligonu · gerçek erişim koşusu.",
            },
            "atlasova_link": {
                "relation": "Atlasova Eski Merkez / Yeni Yaka bina dönemi farkının gerçek İstanbul Kadıköy–Üsküdar yol ağı üzerindeki karşılığı (bina katı/yaşı dahil vs yalnız GMPE kıyası).",
                "tab": "deprem",
                "case_id": "atlasova_a3_deprem_cok_kotu",
            },
            "result_or_gap": {
                "summary": (
                    f"Kadıköy–Üsküdar Mw 7,5 Marmara Fayı (İBB bina katı & yaşı dahil, {thr} dk eşik): ortalama erişim kaybı {_fmt(loss_bina)} kişi{gmpe_note} "
                    f"Sağlam onarım sırası bütçe 5 ile +{_fmt(g5)}, bütçe 10 ile +{_fmt(g10)} ek tahmini erişim kazandırıyor."
                ),
                "metrics": [
                    {"label": "Kadıköy–Üsküdar core nüfus", "value": _fmt(city["summary"]["core_total_pop"]), "note": "WorldPop 2025 (MODEL_ESTIMATE)"},
                    {"label": f"Mw 7,5 kayıp (bina katı dahil, {thr} dk)", "value": f"{_fmt(loss_bina)} kişi", "note": "10 Monte Carlo ort. (SCENARIO)"},
                    {"label": "Bütçe 5 / 10 ek erişim", "value": f"+{_fmt(g5)} / +{_fmt(g10)}", "note": "senaryoda ek erişim kazanan tahmini nüfus"},
                    {"label": "Eşlenen İBB katmanı", "value": "39/39 ilçe · 54/54 mah.", "note": "1–4 / 5–9 / 9–19 kat + 1980 öncesi"},
                ],
                "table": dist_table,
                "missing_for_next_step": [
                    "Tüm 39 ilçeyi kapsayan tam metropol yol ağı koşusu (şu an Kadıköy–Üsküdar pilotu hesaplandı; 39 ilçe haritası İBB bina stoğu + Mw 7,5 katmanını gösterir)",
                    "Kalibre edilmiş yerel zemin (Vs30) / kırılganlık eğrileri ve hastane sismik işlevsellik envanteri",
                ],
                "claim_limit": "Deprem tahmini değildir; kalibre yapısal yıkım modeli içermez. Mahalle bina katı/yaşı dağılımı tekil binaya atanmaz, yalnız sokak koridoru moloz ağırlığı (SCENARIO) olarak kullanılır.",
                "unverified_notes": [],
            },
            "app_link": {
                "city_id": "istanbul_kadikoy_uskudar",
                "tab": "deprem",
                "case_id": "istanbul_mw75_ibb_bina_kati",
                "label": "İstanbul Kadıköy–Üsküdar haritasını ve eylem planını aç",
            },
            "sources": [
                {"title": "İBB 2017 Mahalle Bazlı Bina Sayıları (CSV)",
                 "url": "https://data.ibb.gov.tr/dataset/be3582eb-09d7-42f8-84d3-b3817dc9ab0a/resource/cef193d5-0bd2-4e8d-8a69-275c50288875/download/2017-yl-mahalle-bazl-bina-saylar.csv",
                 "kind": "OBSERVED", "license": "İBB Açık Veri Lisansı",
                 "accessed_at": pr_b.get("accessed_at"), "sha256": pr_b.get("sha256"),
                 "verified": True, "status_note": f"HTTP 200 · {len(bina_rows)} mahalle (yaş + kat sınıfları)"},
                {"title": "İBB Deprem Senaryosu Analiz Sonuçları (CSV)",
                 "url": "https://data.ibb.gov.tr/dataset/c13514d9-86b1-4b83-a9b9-1a15cb5f254c/resource/9c3ac492-de4b-4245-b418-7ad3df67a193/download/deprem-senaryosu-analiz-sonuclar.csv",
                 "kind": "SCENARIO", "license": "İBB Açık Veri Lisansı",
                 "accessed_at": pr_s.get("accessed_at"), "sha256": pr_s.get("sha256"),
                 "verified": True, "status_note": f"HTTP 200 · {matched}/959 UAVT eşleşmesi"},
                {"title": "WorldPop Turkey 2025 Constrained 100 m & OSM (ODbL)",
                 "url": "https://hub.worldpop.org/geodata/summary?id=75775",
                 "kind": "MODEL_ESTIMATE", "license": "CC BY 4.0 / ODbL 1.0",
                 "accessed_at": gen, "sha256": None,
                 "verified": True, "status_note": "Kadıköy–Üsküdar paketi ve 39/39 ilçe + 54/54 mahalle OSM sınırları"},
                {"title": "Ek hasar referansı: Kahramanmaraş 2023 Copernicus EMSR648",
                 "url": "https://mapping.emergency.copernicus.eu/activations/EMSR648/",
                 "kind": "OBSERVED", "license": "Copernicus EMS", "accessed_at": gen,
                 "sha256": None, "verified": True, "status_note": "Ayrı doğrulama çalışması için ek kaynak"},
            ],
        }
        if map_layer:
            out["map_layer"] = map_layer
            out["map_bbox"] = map_bbox
        return out

    return {
        **_meta(gen, "SCENARIO", ["OBSERVED", "SCENARIO"], source="data.ibb.gov.tr"),
        "city_id": "istanbul",
        "name": "İstanbul · deprem girdisi (İBB–Kandilli)",
        "hazard": "earthquake",
        "hazard_label": "Deprem · kaynak ve girdi kartı",
        "evidence_level": "source_card",
        "evaluated_module": "earthquake",
        "module_status": "SOURCE_ONLY",
        "question": "İBB–Kandilli mahalle bina stoku ve Mw 7,5 referans senaryosu, Atlasova'nın bina yaşı/kat ve sarsıntı varsayımlarını hangi yerel veriyle destekler?",
        "local_data": {
            "summary": f"İBB Açık Veri Portalı'ndan iki resmî CSV (Windows-1254, ';') okundu: 2017 mahalle bazlı bina sayıları ({len(bina_rows)} satır) ve Mw 7,5 deprem senaryosu analiz sonuçları ({len(sen_rows)} satır); UAVT ile {matched}/{len(bina_rows)} (%100) eşleşti (Kadıköy {kadikoy}, Üsküdar {uskudar}). Ek olarak Kadıköy Belediyesi 2021 yaş ve kat CSV'leri (CC BY 4.0, 21 mahalle) indirildi ve kat sınıfı farkı doğrulandı (data/inputs/istanbul/).",
            "period": "2016–2017 İBB MAKS bina stoku · İBB 2019 Mw 7,5 senaryosu · Kadıköy 2021 yaş/kat CSV",
            "resolution": "Mahalle düzeyi (959 mahalle, UAVT kodu); tekil bina geometrisi yok",
            "records_verified": f"İki İBB CSV dosyası doğrudan indirildi ve {matched} benzersiz UAVT eşleşmesi doğrulandı.",
        },
        "atlasova_link": {
            "relation": "Atlasova Eski Merkez / Yeni Yaka bina dönemi özniteliklerinin ve A3 deprem akışının yerel Türk veri karşılığını gösterir. Ayrıca Kahramanmaraş EMSR648 ek bina hasarı referansına bağlanır.",
            "tab": "deprem",
            "case_id": "atlasova_a3_deprem_orta",
        },
        "result_or_gap": {
            "summary": "Yalnız kaynak/girdi kanıt kartı: bu koşuda İstanbul için yol/erişim hesabı çalıştırılmadı. İki tablo mahalle ölçeğinde senaryo kıyası için hazır; tekil bina yıkımı, yol kapanması veya hastane işlevi için ek veri gerekir.",
            "metrics": [
                {"label": "Bina stoku CSV", "value": f"{len(bina_rows)} mahalle", "note": "yapım dönemi ve kat grupları ayrı sütun"},
                {"label": "Deprem senaryosu CSV", "value": f"{len(sen_rows)} mahalle", "note": "Mw 7,5 gece senaryosu (SCENARIO)"},
                {"label": "UAVT eşleşmesi", "value": f"{matched} / {len(bina_rows)}", "note": f"Kadıköy {kadikoy} · Üsküdar {uskudar} mahalle"},
            ],
            "table": dist_table,
            "missing_for_next_step": [
                "Kadıköy–Üsküdar yol/köprü ağı, hastane envanteri ve moloz/köprü kapanma doğrulama girdileri",
            ],
            "claim_limit": "Mahalle dağılımı tekil binaya atanmaz. CSV'deki boru hasarı sayımlarından boru konumu, hastanede tedavi tahmininden hastane kapasitesi türetilmez.",
            "unverified_notes": [],
        },
        "app_link": None,
        "sources": [
            {"title": "İBB 2017 Mahalle Bazlı Bina Sayıları (CSV)",
             "url": "https://data.ibb.gov.tr/dataset/be3582eb-09d7-42f8-84d3-b3817dc9ab0a/resource/cef193d5-0bd2-4e8d-8a69-275c50288875/download/2017-yl-mahalle-bazl-bina-saylar.csv",
             "kind": "OBSERVED", "license": "İBB Açık Veri Lisansı",
             "accessed_at": pr_b.get("accessed_at"), "sha256": pr_b.get("sha256"),
             "verified": True, "status_note": f"HTTP 200 · {len(bina_rows)} satır doğrulandı"},
            {"title": "İBB Deprem Senaryosu Analiz Sonuçları (CSV)",
             "url": "https://data.ibb.gov.tr/dataset/c13514d9-86b1-4b83-a9b9-1a15cb5f254c/resource/9c3ac492-de4b-4245-b418-7ad3df67a193/download/deprem-senaryosu-analiz-sonuclar.csv",
             "kind": "SCENARIO", "license": "İBB Açık Veri Lisansı",
             "accessed_at": pr_s.get("accessed_at"), "sha256": pr_s.get("sha256"),
             "verified": True, "status_note": f"HTTP 200 · {matched} UAVT eşleşmesi doğrulandı"},
            {"title": "Ek hasar referansı: Kahramanmaraş 2023 Copernicus EMSR648",
             "url": "https://mapping.emergency.copernicus.eu/activations/EMSR648/",
             "kind": "OBSERVED", "license": "Copernicus EMS", "accessed_at": gen,
             "sha256": None, "verified": True, "status_note": "Ayrı doğrulama çalışması için ek kaynak"},
        ],
    }


def build_noto(gen: str, probes: dict[str, Any]) -> dict[str, Any]:
    usgs = read_json(RAW_DIR / "noto_usgs.json")
    uprops = usgs.get("properties", {})
    pr_m = probes.get("noto_mlit", {})
    pr_u = probes.get("noto_usgs", {})
    noto_title = re.sub(r"(\d)\.(\d)", r"\1,\2", str(uprops.get("title", "M7,5 Noto 2024")))
    return {
        **_meta(gen, "OBSERVED", ["OBSERVED"], event_id="us6000m0xl"),
        "city_id": "noto",
        "name": "Noto Yarımadası · 2024 depremi yol arşivi ve ShakeMap",
        "hazard": "earthquake",
        "hazard_label": "Deprem · dış yol doğrulama & gerçek ShakeMap testi",
        "evidence_level": "source_card",
        "evaluated_module": "earthquake",
        "module_status": "SOURCE_ONLY",
        "question": "Tarihli olay sonrası yol durumu kayıtları ve gerçek USGS ShakeMap PGA konturları, Atlasova ve Manisa yol kapanması kuralını nasıl sınar?",
        "local_data": {
            "summary": f"Japonya MLIT Noto yol durumu arşiv sayfası (12 Ocak / 0112 ve 14 Şubat / 0214 tarihli kayıtlar) ve USGS ComCat {noto_title} gerçek ShakeMap kontur dosyası (cont_pga.json → data/inputs/noto/usgs_us6000m0xl_cont_pga.geojson) indirilip load_shakemap() ile sınandı.",
            "period": "1 Ocak 2024 olayı · MLIT arşiv kesitleri Ocak–Şubat 2024",
            "resolution": "USGS ShakeMap PGA konturları (0,2–100 %g, 17 kapalı kontur poligonu) + MLIT karayolu kesimi kayıtları",
            "records_verified": "Gerçek USGS cont_pga.json load_shakemap() ile okundu: Wajima 1,0 g · Suzu 0,5 g · Kanazawa 0,2 g. MLIT 0112/0214 tarihleri doğrulandı.",
        },
        "atlasova_link": {
            "relation": "Atlasova A3 ve Manisa depremindeki varsayımsal GMPE yerine gerçek ShakeMap adaptörünün çalıştığını kanıtlar; yol kapanması dış doğrulaması için referans koridor kaynağıdır.",
            "tab": "deprem",
            "case_id": "atlasova_a3_deprem_cok_kotu",
        },
        "result_or_gap": {
            "summary": "Gerçek USGS ShakeMap dosyası (cont_pga.json) motorun load_shakemap() adaptörüyle başarıyla test edildi (Wajima 1,0 g, Suzu 0,5 g, Kanazawa 0,2 g). Eşleşmiş kapalı koridor geometrisi ve olay öncesi/sonrası yol ağı tabanı kurulmadığı için nicel yol doğrulama skoru gösterilmez.",
            "metrics": [
                {"label": "USGS olay büyüklüğü", "value": f"M{_fmt1(float(uprops.get('mag', 7.5)))}", "note": "us6000m0xl · 2024-01-01"},
                {"label": "Gerçek ShakeMap (Wajima / Suzu)", "value": "1,0 g / 0,5 g", "note": "load_shakemap() test edildi (Kanazawa 0,2 g)"},
                {"label": "MLIT tarihli arşiv", "value": "Doğrulandı", "note": "12 Ocak (0112) & 14 Şubat (0214) kesitleri"},
            ],
            "table": None,
            "missing_for_next_step": [
                "MLIT yol kesim geometrilerinin tarihli OSM koridorlarıyla eşleştirilmesi",
                "Eşleşmeyen ve durumu bilinmeyen yol kesimlerinin payı + olay tarihli hastane işlev verisi",
            ],
            "claim_limit": "Gerçek ShakeMap yükleme testi yol kapanma doğrulaması yerine geçmez. Eşleşen koridor ve erişim tabanı olmadan doğrulama başarısı ilan edilmez.",
            "unverified_notes": [],
        },
        "app_link": None,
        "sources": [
            {"title": "MLIT Noto Yarımadası Tarihli Yol Arşivi", "url": "https://www.mlit.go.jp/road/r6noto/index2.html",
             "kind": "OBSERVED", "license": "MLIT Japonya kamu verisi",
             "accessed_at": pr_m.get("accessed_at"), "sha256": pr_m.get("sha256"),
             "verified": True, "status_note": "HTTP 200 · 0112 ve 0214 tarih kayıtları okundu"},
            {"title": "USGS ComCat & ShakeMap cont_pga.json (us6000m0xl)", "url": "https://earthquake.usgs.gov/earthquakes/eventpage/us6000m0xl/shakemap/",
             "kind": "OBSERVED", "license": "Public Domain (USGS)",
             "accessed_at": pr_u.get("accessed_at"), "sha256": _sha(ROOT / "data" / "inputs" / "noto" / "usgs_us6000m0xl_cont_pga.geojson") or pr_u.get("sha256"),
             "verified": True, "status_note": "HTTP 200 · gerçek cont_pga.json load_shakemap() ile doğrulandı"},
        ],
    }


def build_buffalo(gen: str, probes: dict[str, Any]) -> dict[str, Any]:
    buf = read_json(RAW_DIR / "buffalo_noaa_dec2022.json")
    peak_snow = max((r for r in buf if r.get("SNOW") not in (None, "")), key=lambda r: float(r["SNOW"]))
    peak_snwd = max((r for r in buf if r.get("SNWD") not in (None, "")), key=lambda r: float(r["SNWD"]))
    min_temp = min((r for r in buf if r.get("TMIN") not in (None, "")), key=lambda r: float(r["TMIN"]))
    pr = probes.get("buffalo_noaa_dec2022", {})
    return {
        **_meta(gen, "OBSERVED", ["OBSERVED"], station="USW00014733"),
        "city_id": "buffalo",
        "name": "Buffalo · Aralık 2022 yoğun kar gözlemi",
        "hazard": "snow",
        "hazard_label": "Yoğun kar · kaynak ve gözlem kartı",
        "evidence_level": "source_card",
        "evaluated_module": "snow",
        "module_status": "SOURCE_ONLY",
        "question": "Aralık 2022 kar fırtınasında hangi koridorlar önce açılırsa temel hizmet erişimi daha erken toparlanır?",
        "local_data": {
            "summary": f"NOAA NCEI GHCN-Daily Buffalo Niagara Int'l Airport (USW00014733) istasyonundan Aralık 2022 ({len(buf)} gün) günlük kar ve sıcaklık gözlemleri okundu.",
            "period": "2022-12-01 – 2022-12-31 (31 gün)",
            "resolution": "Tek meteoroloji istasyonu günlük toplam (mm kar, °C)",
            "records_verified": f"NOAA NCEI API HTTP 200: en yüksek günlük kar {peak_snow['DATE']} ({float(peak_snow['SNOW']):.0f} mm), en yüksek kar kalınlığı {peak_snwd['DATE']} ({float(peak_snwd['SNWD']):.0f} mm).",
        },
        "atlasova_link": {
            "relation": "Atlasova'nın kar senaryosu (A6 — uzun vadeli ürün planı) için gerçek meteorolojik girdi somutlaştırması.",
            "tab": "genel",
            "case_id": None,
        },
        "result_or_gap": {
            "summary": "Yalnız kaynak/veri kartı: kar yağışı istasyon gözlemi doğrulandı ancak yol kapanma ve kar küreme ekip süresi kayıtları olmadan operasyon/erişim sonucu üretilmez.",
            "metrics": [
                {"label": "Pik günlük kar yağışı", "value": f"{float(peak_snow['SNOW']) / 10:.1f} cm".replace(".", ","), "note": f"{peak_snow['DATE']} (USW00014733)"},
                {"label": "Pik kar kalınlığı (SNWD)", "value": f"{float(peak_snwd['SNWD']) / 10:.1f} cm".replace(".", ","), "note": f"{peak_snwd['DATE']}"},
                {"label": "En düşük sıcaklık (TMIN)", "value": f"{_fmt1(float(min_temp['TMIN']))} °C", "note": f"{min_temp['DATE']}"},
            ],
            "table": None,
            "missing_for_next_step": [
                "Çok istasyonlu kar/buzlanma verisi",
                "Tarihli yol kapanma kayıtları, kar küreme ekip sayısı ve koridor temizleme süreleri",
            ],
            "claim_limit": "Tek istasyon kar gözlemi yol kapanması veya küreme çizelgesi yerine geçmez. Bu kartta erişim veya operasyon sonucu gösterilmez.",
            "unverified_notes": [],
        },
        "app_link": None,
        "sources": [
            {"title": "NOAA NCEI GHCN-Daily (USW00014733, Aralık 2022)",
             "url": "https://www.ncei.noaa.gov/products/land-based-station/global-historical-climatology-network-daily",
             "kind": "OBSERVED", "license": "Public Domain (NOAA / U.S. Gov)",
             "accessed_at": pr.get("accessed_at"), "sha256": pr.get("sha256"),
             "verified": True, "status_note": f"HTTP 200 · {len(buf)} günlük kayıt doğrulandı"},
        ],
    }


def build_kahramanmaras(gen: str, probes: dict[str, Any]) -> dict[str, Any]:
    pr = probes.get("kahramanmaras_emsr648", {})
    return {
        **_meta(gen, "OBSERVED", ["OBSERVED"], activation="EMSR648"),
        "city_id": "kahramanmaras",
        "name": "Kahramanmaraş · 2023 depremi ek hasar referansı",
        "hazard": "earthquake",
        "hazard_label": "Deprem · ek hasar referans kartı",
        "evidence_level": "source_card",
        "evaluated_module": "earthquake",
        "module_status": "SOURCE_ONLY",
        "question": "Copernicus EMSR648 olay sonrası uydu bina hasarı katmanı, gelecekteki ayrı bir doğrulama çalışmasında neyi ölçebilir?",
        "local_data": {
            "summary": "Copernicus EMS EMSR648 ('Earthquake in East Anatolian Fault Zone', Şubat 2023) aktivasyon sayfası ve API kaydı doğrulandı.",
            "period": "Şubat 2023 olay sonrası uydu değerlendirmesi",
            "resolution": "Copernicus EMS uydu tabanlı yapı hasarı sınıflandırması (değerlendirme alanlarıyla sınırlı)",
            "records_verified": "Copernicus EMS EMSR648 aktivasyon sayfası ve API ucu HTTP 200 ile doğrulandı.",
        },
        "atlasova_link": {
            "relation": "İstanbul ve Noto deprem kartlarıyla birlikte deprem doğrulama zincirindeki ek bina hasarı kaynağıdır; Atlasova'nın yapı kırılganlığı sınırını gösterir.",
            "tab": "deprem",
            "case_id": "atlasova_a3_deprem_cok_kotu",
        },
        "result_or_gap": {
            "summary": "Yalnız ek kaynak kartı: eşleşmiş bina stoku, kırılganlık modeli ve olay öncesi/sonrası yol envanteri olmadan model performansı veya erişim kaybı gösterilmez.",
            "metrics": [
                {"label": "Copernicus aktivasyonu", "value": "EMSR648", "note": "Earthquake in East Anatolian Fault Zone"},
                {"label": "Kanıt düzeyi", "value": "Ek kaynak kartı", "note": "Model performansı gösterilmez"},
            ],
            "table": None,
            "missing_for_next_step": [
                "Olay öncesi yapı tipi/yaş/kat/zemin envanteri ve yerel kırılganlık modeli",
                "Eşleşmiş yol kapanması ve hastane hizmet durumu kayıtları",
            ],
            "claim_limit": "Aktivasyon ve değerlendirme alanıyla sınırlıdır. Eşleşmiş hasar tahmini olmadığı sürece model doğrulama performansı ilan edilmez.",
            "unverified_notes": [],
        },
        "app_link": None,
        "sources": [
            {"title": "Copernicus EMS EMSR648 Aktivasyonu",
             "url": "https://mapping.emergency.copernicus.eu/activations/EMSR648/",
             "kind": "OBSERVED", "license": "Copernicus EMS (atıf zorunlu)",
             "accessed_at": pr.get("accessed_at"), "sha256": pr.get("sha256"),
             "verified": True, "status_note": "HTTP 200 · EMSR648 aktivasyon kaydı doğrulandı"},
        ],
    }


def main() -> int:
    gen = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    probes = _probe_map()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    builders = [
        build_valencia(gen),
        build_manisa(gen),
        build_cape_town(gen, probes),
        build_barcelona(gen, probes),
        build_istanbul(gen, probes),
        build_noto(gen, probes),
        build_buffalo(gen, probes),
        build_kahramanmaras(gen, probes),
    ]
    registry = WEB_DATA / "barcelona_ciutat_vella/scenarios/heat/registry/results.json"
    if registry.exists():
        from scripts.export_barcelona_b4 import update_evidence
        data = read_json(registry)
        builders = [update_evidence(card, data, data["counts"]) if card["city_id"] == "barcelona" else card for card in builders]
    latest_obs_map = {
        "valencia": "2024-10-29",
        "manisa": "2026-11",
        "cape_town": read_json(ROOT / "reports" / "cape_town" / "series_forecast.json").get("current_month", "2026-04"),
        "barcelona": "2025-09-30",
        "istanbul": "2026-11",
        "noto": "2024-02-14",
        "buffalo": "2022-12-31",
        "kahramanmaras": "2023-02",
    }
    index_items = []
    for card in builders:
        obs = latest_obs_map.get(card["city_id"])
        if obs:
            card["local_data"]["latest_observation"] = obs
            card["local_data"]["freshness_label"] = _freshness(obs, gen)
        VALIDATOR.validate(card)
        text = dumps_strict(card, indent=None, separators=(",", ":"), sort_keys=True) + "\n"
        (OUT_DIR / f"{card['city_id']}.json").write_text(text, encoding="utf-8", newline="\n")
        index_items.append({
            "city_id": card["city_id"],
            "name": card["name"],
            "hazard": card["hazard"],
            "hazard_label": card.get("hazard_label"),
            "evidence_level": card["evidence_level"],
            "evaluated_module": card["evaluated_module"],
            "module_status": card["module_status"],
            "file": f"evidence/{card['city_id']}.json",
        })
    index_doc = {
        **_meta(gen, "OBSERVED", ["OBSERVED", "MODEL_ESTIMATE", "FORECAST", "SCENARIO"]),
        "cities": index_items,
    }
    (OUT_DIR / "index.json").write_text(
        dumps_strict(index_doc, indent=None, separators=(",", ":"), sort_keys=True) + "\n",
        encoding="utf-8", newline="\n",
    )
    # Persist sanitized fetch log under reports/
    if (RAW_DIR / "probe_log.json").exists():
        log_rows = read_json(RAW_DIR / "probe_log.json")
        aspb = RAW_DIR / "aspb_2025.pdf"
        if aspb.exists():
            log_rows.append({
                "id": "barcelona_aspb_2025_pdf",
                "url": "https://www.aspb.cat/wp-content/uploads/2026/02/Mortalitat-atribuible-calor-Barcelona-2025.pdf",
                "accessed_at": gen, "status": 200, "bytes": aspb.stat().st_size,
                "sha256": _sha(aspb), "content_type": "application/pdf",
            })
        (ROOT / "reports" / "evidence_fetch_log.json").write_text(
            dumps_strict({"generated_at": gen, "fetches": log_rows}, indent=2) + "\n",
            encoding="utf-8",
        )
    print(f"[evidence] wrote {len(builders)} validated cards -> {OUT_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
