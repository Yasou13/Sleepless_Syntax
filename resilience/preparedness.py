"""Pre-disaster forecasting & preparedness synthesis engine.

Aggregates all real climate/hydrology forecasts, TimesFM 2.5+xreg covariate
runs, multi-decade station & reservoir observations, satellite urban heat
island data, building exposure, and pre-disaster mitigation results into a
single transparent preparedness brief (`web/public/data/preparedness_brief.json`).

Scientific boundaries are strictly preserved:
- GloFAS discharge forecasts are screening-point MODEL_ESTIMATE/FORECAST
  outputs (not validated basin gauge forecasts).
- Earthquakes are NOT predicted; pre-disaster preparedness uses historical
  catalogs and municipal building stock to prioritize structural hardening.
- Barcelona 34.3 C / 36.3 C are ASPB heat-mortality test thresholds, not
  official Meteocat/AEMET alert levels.
"""
from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "web" / "public" / "data"
CLIMATE_DIR = DATA_DIR / "climate_packs"


# Series whose grid point does not represent the named river. They stay in the data package
# for audit, but pages must not present them as a forecast for that river.
RIVER_POINT_EXCLUDED = {
    "valencia_south": (
        "GloFAS noktası 641 m yükseklikte ve ortalama akışı yaklaşık 0,03 m³/s; Júcar Nehri'ni temsil ettiği "
        "doğrulanmadı. Bu yüzden València akış öngörüsü gösterilmiyor."
    ),
}


def _load_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _summarize_timesfm_handoff(filename: str, label: str, city_id: str) -> dict[str, Any] | None:
    doc = _load_json(CLIMATE_DIR / filename)
    if not doc:
        return None
    hist_rows = doc.get("input_rows") or []
    recent_hist = hist_rows[-36:] if len(hist_rows) >= 36 else hist_rows
    fc = doc.get("forecast") or {}
    dates = fc.get("dates") or []
    points = [round(float(v), 4) for v in (fc.get("point") or [])]
    q10 = [round(float(v), 4) for v in ((fc.get("quantiles") or {}).get("0.1") or [])]
    q90 = [round(float(v), 4) for v in ((fc.get("quantiles") or {}).get("0.9") or [])]
    comp_rows = (doc.get("model_comparison") or {}).get("rows") or []

    peak_idx = max(range(len(points)), key=lambda i: points[i]) if points else None
    low_idx = min(range(len(points)), key=lambda i: points[i]) if points else None

    xreg_mae = (doc.get("covariate_backtest") or {}).get("mae")
    univ_mae = (doc.get("univariate_backtest") or {}).get("mae")
    base_rows = (doc.get("baseline_backtest") or {}).get("rows") or []
    best_base = min(base_rows, key=lambda r: float(r.get("mae", 1e9))) if base_rows else None

    excluded_reason = RIVER_POINT_EXCLUDED.get(city_id)
    beats_univ = (xreg_mae is not None and univ_mae is not None and float(xreg_mae) < float(univ_mae))
    beats_best_base = (xreg_mae is not None and best_base is not None and float(xreg_mae) < float(best_base["mae"]))

    return {
        "city_id": city_id,
        "label": label,
        "target": doc.get("target"),
        "excluded_reason": excluded_reason,
        "units": doc.get("target_units") or "m3/s",
        "kind": doc.get("kind") or "FORECAST",
        "source_kinds": doc.get("source_kinds") or ["MODEL_ESTIMATE", "SCENARIO", "FORECAST"],
        "model": fc.get("model") or "timesfm_2.5+xreg",
        "model_version": fc.get("model_version") or doc.get("model_version"),
        "timesfm_ran": bool(doc.get("timesfm_ran")),
        "history_period": doc.get("history_period"),
        "history_count": int(doc.get("history_count") or len(hist_rows)),
        "covariates": doc.get("covariates") or [],
        "recent_history": [
            {
                "month": r["month"],
                "value": round(float(r["river_discharge_m3s_mean"]), 4),
                "precip_mm": round(float(r.get("precipitation_mm") or 0.0), 1),
                "et0_mm": round(float(r.get("et0_fao_mm") or 0.0), 1),
            }
            for r in recent_hist
        ],
        "forecast_12m": {
            "dates": dates,
            "point": points,
            "q10": q10,
            "q90": q90,
            "peak_month": dates[peak_idx] if peak_idx is not None else None,
            "peak_value": points[peak_idx] if peak_idx is not None else None,
            "low_month": dates[low_idx] if low_idx is not None else None,
            "low_value": points[low_idx] if low_idx is not None else None,
        },
        "backtest_summary": {
            "origins": (doc.get("covariate_backtest") or {}).get("origins", 34),
            "holdout_months": (doc.get("covariate_backtest") or {}).get("holdout", 36),
            "lead_months": (doc.get("covariate_backtest") or {}).get("horizon", 3),
            "xreg_mae": xreg_mae,
            "univariate_mae": univ_mae,
            "best_baseline_model": best_base.get("model") if best_base else None,
            "best_baseline_mae": best_base.get("mae") if best_base else None,
            "beats_univariate": beats_univ,
            "beats_best_baseline": beats_best_base,
            "comparison_rows": [
                {
                    "model": r.get("model"),
                    "mae": r.get("mae"),
                    "smape_pct": r.get("smape_pct"),
                }
                for r in comp_rows
            ],
        },
        "limitations": (doc.get("limitations") or [])[:4],
    }


def _summarize_barcelona_heat_trend() -> dict[str, Any] | None:
    doc = _load_json(CLIMATE_DIR / "barcelona_x4_tmax.json")
    if not doc:
        return None
    rows = doc.get("rows") or []
    by_year: dict[str, list[float]] = defaultdict(list)
    for r in rows:
        dt = str(r.get("date") or "")
        val = r.get("tmax_c")
        if len(dt) >= 4 and val is not None:
            by_year[dt[:4]].append(float(val))

    yearly = []
    for yr in sorted(by_year):
        vals = by_year[yr]
        if len(vals) < 300:
            continue
        yearly.append({
            "year": yr,
            "days": len(vals),
            "max_c": round(max(vals), 1),
            "days_ge_34_3": sum(1 for v in vals if v >= 34.3),
            "days_ge_36_3": sum(1 for v in vals if v >= 36.3),
            "summer_mean_c": round(sum(vals) / len(vals), 1),
        })

    peak_days = max(yearly, key=lambda y: y["days_ge_34_3"]) if yearly else None
    first5 = yearly[:5]
    last5 = yearly[-5:]
    avg_first5 = round(sum(y["days_ge_34_3"] for y in first5) / max(1, len(first5)), 1)
    avg_last5 = round(sum(y["days_ge_34_3"] for y in last5) / max(1, len(last5)), 1)
    peak_row = max(rows, key=lambda r: float(r.get("tmax_c") or -99.0)) if rows else None

    return {
        "city_id": "barcelona_ciutat_vella",
        "station": "El Raval (Meteocat XEMA X4)",
        "kind": "OBSERVED",
        "period": [rows[0]["date"], rows[-1]["date"]] if rows else None,
        "record_count": len(rows),
        "threshold_intense_c": 34.3,
        "threshold_very_intense_c": 36.3,
        "peak_observed_c": round(float(peak_row["tmax_c"]), 1) if peak_row else None,
        "peak_observed_date": peak_row["date"] if peak_row else None,
        "avg_days_ge_34_3_first_5y": avg_first5,
        "avg_days_ge_34_3_last_5y": avg_last5,
        "peak_days_year": peak_days["year"] if peak_days else None,
        "peak_days": peak_days["days_ge_34_3"] if peak_days else None,
        "yearly": yearly,
        "note": (
            "34,3 °C ve 36,3 °C ASPB ısı-ölüm senaryo test eşikleridir; resmî Meteocat/AEMET uyarı düzeyi değildir. "
            "Veri: 2009–2026 Meteocat XEMA X4 temsilî günlük Tmax gözlemleri."
        ),
    }


def _summarize_jucar_reservoirs() -> dict[str, Any] | None:
    doc = _load_json(CLIMATE_DIR / "valencia_jucar_reservoir_weekly.json")
    if not doc:
        return None
    rows = doc.get("rows") or []
    tot_vol = sum(float(r.get("volume_hm3") or 0.0) for r in rows)
    tot_cap = sum(float(r.get("capacity_hm3") or 0.0) for r in rows)
    pct = round(100.0 * tot_vol / max(1.0, tot_cap), 1)
    low_list = sorted(rows, key=lambda r: float(r.get("fill_pct") or 100.0))[:5]
    high_list = sorted(rows, key=lambda r: -float(r.get("fill_pct") or 0.0))[:3]
    return {
        "city_id": "valencia_south",
        "kind": "OBSERVED",
        "date": (doc.get("period") or ["2026-12-14"])[0],
        "reservoir_count": len(rows),
        "total_volume_hm3": round(tot_vol, 1),
        "total_capacity_hm3": round(tot_cap, 1),
        "basin_fill_pct": pct,
        "lowest_reservoirs": [
            {
                "name": r.get("reservoir"),
                "fill_pct": round(float(r.get("fill_pct") or 0.0), 1),
                "volume_hm3": round(float(r.get("volume_hm3") or 0.0), 1),
                "capacity_hm3": round(float(r.get("capacity_hm3") or 0.0), 1),
            }
            for r in low_list
        ],
        "highest_reservoirs": [
            {"name": r.get("reservoir"), "fill_pct": round(float(r.get("fill_pct") or 0.0), 1)}
            for r in high_list
        ],
        "note": "CHJ Júcar havzası haftalık bülten anlık görüntüsüdür; tek haftalık veri tahmin serisi değildir ve hangi barajların şehir şebekesini beslediği ayrıca doğrulanmalıdır.",
    }


def _plan_gain(city_id: str, hazard: str, scenario_id: str, threshold_min: float, budget: float) -> float | None:
    doc = _load_json(DATA_DIR / city_id / "scenarios" / hazard / scenario_id / "plans.json")
    for p in (doc or {}).get("plans") or []:
        if float(p.get("threshold_min") or 0) == threshold_min and float(p.get("budget_units") or 0) == budget:
            return float(p["after"]["accessible_pop_est"]) - float(p["disrupted"]["accessible_pop_est"])
    return None


def _plan_loss(city_id: str, hazard: str, scenario_id: str, threshold_min: float) -> float | None:
    """Accessible population lost in a published scenario (before minus disrupted), budget 0."""
    doc = _load_json(DATA_DIR / city_id / "scenarios" / hazard / scenario_id / "plans.json")
    for p in (doc or {}).get("plans") or []:
        if float(p.get("threshold_min") or 0) == threshold_min and float(p.get("budget_units") or 0) == 0.0:
            return float(p["before"]["accessible_pop_est"]) - float(p["disrupted"]["accessible_pop_est"])
    return None


def _atlas_loss(whatif: dict[str, Any] | None, intensity: str, mitigation: str) -> float | None:
    for r in ((whatif or {}).get("flood_whatif") or {}).get("matrix") or []:
        if r.get("intensity_id") == intensity and r.get("mitigation_id") == mitigation:
            return float(r["with_mitigation"]["residual_loss_pop_est"])
    return None


def _bcn_registry_pair(budget: float = 5.0, threshold_s: float = 300.0) -> dict[str, Any] | None:
    doc = _load_json(DATA_DIR / "barcelona_ciutat_vella" / "scenarios" / "heat" / "registry" / "results.json")
    for r in (doc or {}).get("objective_comparison") or []:
        if r.get("basis") == "official_registry" and r.get("threshold_s") == threshold_s and r.get("budget_units") == budget:
            return r
    return None


def _tr(v: float | None, nd: int = 0) -> str:
    if v is None:
        return "—"
    txt = f"{v:,.{nd}f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return txt


def _forecast_badge(tfm: dict[str, Any] | None) -> str:
    """B09: the badge says which model won the 3-month backtest; it never claims a win it did not get."""
    if not tfm:
        return "Öngörü verisi yok"
    bt = tfm["backtest_summary"]
    if bt.get("beats_best_baseline"):
        return "TimesFM 2.5+xreg · 3 aylık sınamada en iyi basit yöntemi geçti"
    return f"3 aylık sınamada {bt.get('best_baseline_model')} daha iyi · TimesFM 2.5+xreg ikinci"


def build_preparedness_brief() -> dict[str, Any]:
    """Build the unified Pre-Disaster Forecast & Preparedness dataset."""
    manisa_tfm = _summarize_timesfm_handoff(
        "manisa_timesfm_covariate_handoff.json",
        "Manisa · Gediz Havzası Tarama Noktası",
        "manisa_center",
    )
    valencia_tfm = _summarize_timesfm_handoff(
        "valencia_timesfm_covariate_handoff.json",
        "València · Júcar Havzası Tarama Noktası",
        "valencia_south",
    )
    bcn_trend = _summarize_barcelona_heat_trend()
    jucar_res = _summarize_jucar_reservoirs()
    ct_drought = _load_json(DATA_DIR / "cape_town" / "drought_series.json")
    atlas_whatif = _load_json(DATA_DIR / "atlasova" / "whatif.json")

    # Pre-disaster Preparedness Cards for all 5 real cities + Atlasova reference
    m65_b5 = _plan_gain("manisa_center", "earthquake", "manisa_m65_manisa_fayi", 30.0, 5.0)
    m65_b10 = _plan_gain("manisa_center", "earthquake", "manisa_m65_manisa_fayi", 30.0, 10.0)
    bcn = _bcn_registry_pair()
    # O2: scenario losses are read from the published plan files, not written by hand.
    ist_gmpe = _plan_loss("istanbul_kadikoy_uskudar", "earthquake", "istanbul_mw75_yalniz_gmpe", 15.0)
    ist_ibb = _plan_loss("istanbul_kadikoy_uskudar", "earthquake", "istanbul_mw75_ibb_bina_kati", 15.0)
    vlc_high = _plan_loss("valencia_south", "flood", "cems_emsr773_aoi03_gra_v2_high", 15.0)
    ct_fa = None
    for row in (_load_json(DATA_DIR / "method_report.json") or {}).get("forecast_rows") or []:
        if row.get("city_id") == "cape_town" and row.get("false_alarm_ratio") is not None:
            ct_fa = round(100.0 * float(row["false_alarm_ratio"]), 1)
    city_cards: list[dict[str, Any]] = [
        {
            "city_id": "manisa_center",
            "name": "Manisa Merkez & Gediz Havzası",
            "primary_hazards": ["Kuraklık / Hidroloji (TimesFM 2.5)", "Deprem Ön Hazırlık"],
            "forecast_signal": {
                "badge": _forecast_badge(manisa_tfm),
                "headline": (
                    f"12 aylık projeksiyon (sınanmadı): pik {manisa_tfm['forecast_12m']['peak_month']} "
                    f"({manisa_tfm['forecast_12m']['peak_value']:.1f} m³/s), yaz dibi "
                    f"{manisa_tfm['forecast_12m']['low_month']} ({manisa_tfm['forecast_12m']['low_value']:.2f} m³/s)"
                ) if manisa_tfm else "TimesFM 2.5 akış öngörüsü hazır",
                "evidence": (
                    f"3 aylık sınama, 34 kayan başlangıç: TimesFM 2.5+xreg MAE {manisa_tfm['backtest_summary']['xreg_mae']:.2f} m³/s "
                    f"(tek değişkenli TimesFM {manisa_tfm['backtest_summary']['univariate_mae']:.2f}, "
                    f"climatology {manisa_tfm['backtest_summary']['best_baseline_mae']:.2f})"
                ) if manisa_tfm else "",
                "kind": "FORECAST",
            },
            "preparedness_actions": [
                "Kış yüksek akış penceresi (Oca–Mar) öncesi dere/köprü menfez ve geçiş kontrolleri",
                "Yaz düşük akış penceresi (Ağu–Eyl) öncesi MASKİ kuyu/su noktası ve Ulupark erişim hazırlığı",
                (f"Deprem (ayrı hesap, akış öngörüsünden bağımsız): M6,5 hazır deprem planında 30 dk eşikte bütçe 5 → 10 ile "
                 f"senaryoda ek erişim +{_tr(m65_b5)} → +{_tr(m65_b10)} kişi"),
            ],
            "method_note": "Gediz akış öngörüsü yalnız su ve menfez hazırlığını etkiler; deprem yol sırası hazır deprem planından gelir.",
            "crisis_option": "Afet anı tatbikat taslağı (iş emri değildir): 3 ekip × 8 saat enkaz/köprü vardiyası; intikal süresi modelde yok.",
            "studio_link": "plan.html?city=manisa_center&mode=prep",
            "city_link": "sehirler.html",
        },
        {
            "city_id": "valencia_south",
            "name": "València Güneyi & Júcar Havzası",
            "primary_hazards": ["Sel Ön Hazırlık", "Baraj İzleme (CHJ 30 Baraj)"],
            "forecast_signal": {
                "badge": "Gözlenen baraj doluluğu · akış öngörüsü yok",
                "headline": (
                    f"CHJ 30 baraj toplam doluluğu %{jucar_res['basin_fill_pct']} "
                    f"({jucar_res['total_volume_hm3']}/{jucar_res['total_capacity_hm3']} hm³ · {jucar_res['date']})"
                ) if jucar_res else "Baraj bülteni yok",
                "evidence": RIVER_POINT_EXCLUDED["valencia_south"],
                "kind": "OBSERVED",
            },
            "preparedness_actions": [
                "Horta Sud (Paiporta–Benetússer) taşkın koridorlarında öncelikli altgeçit/köprü yükseltme ve erken kapatma bariyerleri",
                "Sel alanındaki hastane erişim koridorlarında alternatif geçiş ve yedek güç hazırlığı"
                + (f" (15 dk yüksek senaryoda {_tr(vlc_high)} kişi erişim kaybı)" if vlc_high else ""),
                "Júcar havzasında doluluğu <%25 olan kritik barajların (Amadorio, Guadalest) erken izlenmesi",
            ],
            "crisis_option": "Afet anı tatbikat taslağı (iş emri değildir): 3 ekip × 8 saat sel sonrası onarım/kontrol; intikal süresi modelde yok.",
            "studio_link": "plan.html?city=valencia_south&mode=prep",
            "city_link": "sehirler.html",
        },
        {
            "city_id": "barcelona_ciutat_vella",
            "name": "Barcelona · Ciutat Vella",
            "primary_hazards": ["Aşırı Sıcak Ön Hazırlık (18 Yıl Gözlem + Landsat 9)"],
            "forecast_signal": {
                "badge": "18 Yıl Gözlem (6.552 Gün) + Uydu LST",
                "headline": (
                    f"El Raval X4'te ≥34,3 °C gün ortalaması ilk 5 yılda {bcn_trend['avg_days_ge_34_3_first_5y']} iken "
                    f"son 5 yılda {bcn_trend['avg_days_ge_34_3_last_5y']}. Farkın büyük bölümü {bcn_trend['peak_days_year']} yılındaki "
                    f"{bcn_trend['peak_days']} günden geliyor; kesin eğilim kanıtı değildir"
                ) if bcn_trend else "18 yıllık sıcaklık gözlemi hazır",
                "evidence": "Landsat 9 yüzey sıcaklığı 28,5–44,8 °C + NDVI yeşil alan eksikliği ile mahalle öncelik skoru",
                "kind": "OBSERVED",
            },
            "preparedness_actions": [
                (f"5 yeni serinleme noktası, 5 dk yürüme, resmî tesis senaryosu: nüfus hedefinde +{_tr(bcn['uniform_gain_pop_est'])} kişi; "
                 f"ısı hedefinde +{_tr(bcn['heat_gain_pop_est'])} kişi ve +{_tr(bcn['delta_reference_heat_units_heat_minus_uniform'], 1)} "
                 "ısı puanı daha fazla (puan sıcaklık düşüşü değildir)") if bcn else "Serinleme planı verisi yok",
                "Kentsel ağaçlandırma ve su buharı/gölgelik yatırımlarını uydu LST+NDVI öncelik ızgarasına göre hedefleme",
                "Open-Meteo 5 günlük tahmin 34,3 °C test eşiğine yaklaştığında kırılgan mahalleler için ön uyarı tetikleme",
            ],
            "crisis_option": "Sıcak dalgası anında: 5/10 dk yürüyüş mesafesindeki mevcut park ve meydan erişim izleme.",
            "studio_link": "sehirler.html",
            "city_link": "sehirler.html",
        },
        {
            "city_id": "cape_town",
            "name": "Cape Town · Big-6 Baraj Sistemi",
            "primary_hazards": ["Kuraklık Erken Uyarı & Su Politikası (26 Yıl)"],
            "forecast_signal": {
                "badge": (f"316 ay seri · %{_tr(ct_drought['backtest']['window_108m_alarm_recall_pct'], 1)} alarm yakalama"
                          + (f", %{_tr(ct_fa, 1)} yanlış alarm" if ct_fa is not None else "")) if ct_drought else "Big-6 baraj serisi",
                "headline": (
                    f"Son gözlenen birleşik doluluk %{ct_drought['latest_fill_pct']} ({ct_drought['latest_month']}); "
                    f"2017 'Sıfır Günü' krizinde en düşük %{ct_drought['day_zero_crisis']['min_fill_pct']}"
                ) if ct_drought else "Big-6 baraj serisi hazır",
                "evidence": (f"108 aylık kriz sınamasında %{_tr(ct_drought['backtest']['window_108m_alarm_recall_pct'], 1)} alarm yakalama"
                             + (f", %{_tr(ct_fa, 1)} yanlış alarm" if ct_fa is not None else "") + f" · 36 ay MAE {_tr(ct_drought['backtest']['window_36m_mae_pp'], 2)} puan") if ct_drought else "",
                "kind": "OBSERVED",
            },
            "preparedness_actions": [
                "Baraj doluluğu %30 alarm eşiğine inmeden kademeli talep tasarrufu; rezerv etkisi varsayımsal tasarruf katsayısıyla hesaplanır, gözlenmiş etki değildir",
                "Kuraklık senaryosunda düşük gelirli mahallelere yürüyerek erişilebilir acil su dağıtım noktalarının önceden konumlandırılması",
                "Aylık doluluk ve ERA5 yağış sapmasının otomatik erken uyarı eşiğine bağlanması",
            ],
            "crisis_option": "Canlı kuraklık stüdyosu: talep kesintisi (%0–35) ve yağış sapmasıyla 12 aylık eşik testi.",
            "studio_link": "plan.html?city=cape_town&mode=prep",
            "city_link": "sehirler.html",
        },
        {
            "city_id": "istanbul_kadikoy_uskudar",
            "name": "İstanbul · 39 İlçe & Kadıköy–Üsküdar",
            "primary_hazards": ["Deprem Öncesi Kırılganlık & Güçlendirme"],
            "forecast_signal": {
                "badge": "İBB mahalle bina stoğu · USGS kayıtlı sismik akış",
                "headline": (
                    f"Deprem tahmin edilmez; İBB bina stoğu eklenince Mw 7,5 senaryosunda erişim kaybı "
                    f"{_tr(ist_gmpe)} kişiden {_tr(ist_ibb)} kişiye çıkıyor"
                ) if ist_gmpe and ist_ibb else "İBB bina stoğu senaryosu hazır",
                "evidence": (
                    f"15 dk eşik: yalnız yol hasarı (GMPE) {_tr(ist_gmpe)} kişi, İBB bina enkaz riski dahil {_tr(ist_ibb)} kişi"
                ) if ist_gmpe and ist_ibb else "",
                "kind": "SCENARIO",
            },
            "preparedness_actions": [
                "Deprem öncesi kentsel dönüşüm ve koridor güçlendirmede enkazla kapanma olasılığı en yüksek 1980 öncesi dar sokakların önceliklendirilmesi",
                "Kadıköy–Üsküdar hastane bağlantı arterlerinde kritik kesişim ve köprülerin yapısal güçlendirmesi",
                "USGS 30 günlük Marmara sismik akışı ile sürekli izleme (tahmin değildir, hazırlık referansıdır)",
            ],
            "crisis_option": "Afet anı tatbikat taslağı (iş emri değildir): 4 ekip × 8 saat enkaz kaldırma; intikal süresi modelde yok.",
            "studio_link": "plan.html?city=istanbul_kadikoy_uskudar&mode=prep",
            "city_link": "sehirler.html",
        },
    ]

    # Atlasova A2 pre-disaster mitigation proof (1x vs 2x stress)
    atlas_proof = {
        "city_id": "atlasova",
        "kind": "SYNTHETIC",
        "headline": "Mevcut koruma varsayımı (1× ve 2× stres testi · Atlasova sentetik)",
        "baseline_loss_1x": _atlas_loss(atlas_whatif, "1x", "none"),
        "mitigated_bridge_loss_1x": _atlas_loss(atlas_whatif, "1x", "kuzey_kopru"),
        "baseline_loss_2x": _atlas_loss(atlas_whatif, "2x", "none"),
        "mitigated_bridge_only_loss_2x": _atlas_loss(atlas_whatif, "2x", "kuzey_kopru"),
        "mitigated_bridge_plus_hospital_loss_2x": _atlas_loss(atlas_whatif, "2x", "ikisi_birlikte"),
        "existing_protection_spent_units": 0.0,
        "new_investment_effect_pop_est": 0.0,
    }
    atlas_proof["summary"] = (
        "Sentetik gösterim. Kuzey Geçidi ve yaklaşımı mevcut koruma varsayımıyla açık sayılırsa 1× taşkında "
        f"erişim kaybı {_tr(atlas_proof['baseline_loss_1x'])}'dan {_tr(atlas_proof['mitigated_bridge_loss_1x'])}'a iner. "
        f"2× taşkında yalnız köprüyle {_tr(atlas_proof['mitigated_bridge_only_loss_2x'])} kayıp kalır; köprü ve hastane "
        f"koruması birlikte varsayıldığında kayıp {_tr(atlas_proof['mitigated_bridge_plus_hospital_loss_2x'])} olur. "
        "Bu farklar bütçe harcaması veya yeni yatırım etkisi değildir."
    )
    if atlas_whatif and isinstance(atlas_whatif, dict):
        atlas_proof["source_file"] = "atlasova/whatif.json"

    return {
        "schema_version": "1",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "kind": "FORECAST",
        "source_kinds": ["OBSERVED", "MODEL_ESTIMATE", "FORECAST", "SCENARIO", "SYNTHETIC"],
        "timesfm_summary": {
            "model_version": "google/timesfm-2.5-200m-pytorch",
            "timesfm_ran": bool((manisa_tfm and manisa_tfm["timesfm_ran"]) or (valencia_tfm and valencia_tfm["timesfm_ran"])),
            "datasets": [x for x in (manisa_tfm, valencia_tfm) if x is not None],
            "scientific_note": (
                "TimesFM 2.5+xreg koşuları ERA5 aylık yağış ve ET0 kovaryatlarıyla GloFAS tarama noktası akışı üzerinde "
                "gerçek CPU koşusudur (34 kayan başlangıç, 36 ay holdout, 3 ay ufuk). Akım gözlem istasyonu değildir; "
                "havza ölçeğinde operasyonel karar öncesi nehir/istasyon doğrulaması gerekir."
            ),
        },
        "jucar_reservoirs": jucar_res,
        "barcelona_heat_trend": bcn_trend,
        "cape_town_drought": {
            "latest_month": ct_drought["latest_month"],
            "latest_fill_pct": ct_drought["latest_fill_pct"],
            "month_count": ct_drought["month_count"],
            "day_zero_min_pct": ct_drought["day_zero_crisis"]["min_fill_pct"],
            "alarm_recall_pct": ct_drought["backtest"]["window_108m_alarm_recall_pct"],
        } if ct_drought else None,
        "atlasova_mitigation_proof": atlas_proof,
        "city_cards": city_cards,
    }


def write_preparedness_brief(out_path: Path | None = None) -> dict[str, Any]:
    target = out_path or (DATA_DIR / "preparedness_brief.json")
    doc = build_preparedness_brief()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return doc
