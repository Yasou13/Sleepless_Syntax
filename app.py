"""Resilience Atlas demo shell. Run with ``streamlit run app.py``."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from resilience.hazards.heat import build_heat_scenario
from resilience.sources.weather import WeatherDataError, fetch_forecast, fetch_historical_forecast
from resilience.ui.controls import render_access_comparison, render_layer_legend, render_scenario_controls, select_scenario_day

ROOT = Path(__file__).resolve().parent
FIXTURE_PATH = ROOT / "data" / "fixtures" / "member2" / "heat_forecast.json"
FORECAST_PATH = ROOT / "reports" / "member2" / "forecast_sample.json"
ARCHIVE_PATH = ROOT / "reports" / "member2" / "historical_forecast_2025-07-01_07.json"
CLIMATE_FACILITIES_PATH = ROOT / "data" / "processed" / "valencia_south" / "climate_facilities.geojson"


def load_heat_fixture() -> dict:
    with FIXTURE_PATH.open(encoding="utf-8") as fixture_file:
        return json.load(fixture_file)


def load_recorded_forecast(path: Path) -> dict:
    with path.open(encoding="utf-8") as forecast_file:
        forecast = json.load(forecast_file)
    fetched_at = forecast.get("fetched_at")
    if forecast.get("product") == "HISTORICAL_FORECAST":
        forecast["stale"] = False
        return forecast
    try:
        fetched = datetime.fromisoformat(fetched_at.replace("Z", "+00:00"))
        forecast["stale"] = forecast.get("stale", False) or (datetime.now(timezone.utc) - fetched).total_seconds() > 86400
    except (AttributeError, TypeError, ValueError):
        forecast["stale"] = True
    return forecast


def load_climate_facilities(path: Path = CLIMATE_FACILITIES_PATH) -> dict | None:
    if not path.exists():
        return None
    with path.open(encoding="utf-8") as facilities_file:
        return json.load(facilities_file)


def main() -> None:
    try:
        import streamlit as st
    except ImportError:
        raise SystemExit("Streamlit is not installed. Add it to the shared requirements before running this app.")

    st.set_page_config(page_title="Resilience Atlas", page_icon="🌍", layout="wide")
    st.title("Resilience Atlas")
    st.caption("Bölgesel hizmet erişimi için senaryo karar desteği · operasyonel acil durum navigasyonu değildir")

    controls = render_scenario_controls(st)

    st.subheader(controls.city_label)
    st.info("Erişim girdileri: SYNTHETIC fixture. València nüfus, yol ağı ve resmi tesis katmanı henüz planlayıcıya bağlanmadı.")
    heat_tab, flood_tab, sources_tab = st.tabs(["Isı senaryosu", "Sel erişim planı", "Kaynaklar ve sınırlar"])
    official_facilities = load_climate_facilities()
    official_count = official_facilities["metadata"]["record_count"] if official_facilities else None
    forecast = load_heat_fixture()
    if controls.weather_mode == "Kaydedilmiş tahmin · FORECAST":
        forecast = load_recorded_forecast(FORECAST_PATH)
    elif controls.weather_mode == "Kaydedilmiş 2025 yaz arşivi · FORECAST":
        forecast = load_recorded_forecast(ARCHIVE_PATH)
    elif controls.weather_mode != "Offline demo · SYNTHETIC":
        try:
            if controls.weather_mode.startswith("Canlı"):
                forecast = fetch_forecast(39.435, -0.4, days=7)
            else:
                forecast = fetch_historical_forecast(39.435, -0.4, "2025-07-01", "2025-07-07")
            st.success(f"Hava kaynağı alındı: {forecast['provider']} · {forecast['kind']}")
        except WeatherDataError as error:
            st.warning(f"Hava kaynağına erişilemedi ({error}); açıkça etiketli sentetik offline fixture gösteriliyor.")
    heat_city = {"city_id": "tiny_city", "demand_ids": ["a", "b", "c", "d", "e", "f", "x"],
                 "heat_candidate_ids": ["K1", "K2"], "kind": "SYNTHETIC"}
    with heat_tab:
        selected_date, selected_forecast = select_scenario_day(st, forecast)
        scenario = None
        if selected_forecast["daily"]:
            scenario = build_heat_scenario(heat_city, selected_forecast,
                                           threshold_c=controls.heat_threshold_c, alpha=controls.alpha,
                                           seed=controls.seed)
        if forecast["kind"] == "SYNTHETIC":
            st.markdown("**Hava verisi:** SYNTHETIC offline fixture; 2025-07-01–07 tarihleri örnek tarihidir, gerçek hava kaydı değildir.")
        elif forecast.get("product") == "HISTORICAL_FORECAST":
            st.markdown("**Hava verisi:** Open-Meteo Historical Forecast arşivi, 2025-07-01–07. Gözlem/reanalysis değildir.")
        elif controls.weather_mode.startswith("Kaydedilmiş"):
            st.markdown("**Hava verisi:** alım zamanı gösterilen kaydedilmiş Open-Meteo FORECAST snapshot'ı; mahalle gözlemi değildir.")
        else:
            st.markdown("**Hava verisi:** Open-Meteo canlı FORECAST; grid hücresi koordinatı AOI noktasından farklı olabilir.")
        if scenario is None:
            st.warning("Geçerli sıcaklık verisi bulunmadığı için ısı senaryosu üretilemedi.")
        else:
            st.metric("Seçili gün maksimumu", f"{scenario['forecast']['peak_temperature_c']:.1f} °C")
            st.metric("Boyutsuz öncelik ağırlığı", f"{scenario['demand_weights'][0]['weight']:.2f}×")
            st.caption(f"Seçili gün: {selected_date} · senaryo eşiği: {controls.heat_threshold_c:g} °C · alpha: {controls.alpha:g} · ölçek: 10 °C")
        st.caption(f"Alım zamanı: {forecast.get('fetched_at', 'unknown')} · forecast grid: {forecast.get('coordinates', {}).get('latitude', 'unknown')}, {forecast.get('coordinates', {}).get('longitude', 'unknown')} · model: {forecast.get('model', 'unknown')}")
        if forecast.get("stale"):
            st.warning("Kaydedilmiş forecast snapshot 24 saatten eski veya alım zamanı eksik; canlı tahmin değildir.")
        st.caption("Ağırlık gerçek kişi sayısı, sağlık riski veya tahmin doğruluğu değildir. Talep hücreleri ve K1/K2 adayları SYNTHETIC fixture'dır; gerçek València planı değildir.")
        if scenario is not None:
            st.write(f"Sentetik fixture serinleme adayı ID'leri: {', '.join(scenario['candidate_facility_ids'])}")
        if official_facilities:
            official_rows = [{"Tesis": row["properties"].get("name"),
                              "Belediye": row["properties"].get("municipality"),
                              "İl": row["properties"].get("province"),
                              "Durum": row["properties"].get("availability"),
                              "Koordinat": row["geometry"].get("coordinates")}
                             for row in official_facilities["features"]]
            st.caption("Resmî katalog kaydı; sezonluk açık olma ve kapasite durumu bilinmiyor. Noktalar henüz walk graph'a snap edilmedi.")
            st.dataframe(official_rows, use_container_width=True, hide_index=True)
        else:
            st.info("AOI + 3 km buffer içinde resmî tesis dosyası bulunamadı.")
        st.dataframe(forecast["daily"], use_container_width=True, hide_index=True)
        st.warning("Gerçek yaya erişim ve merkez seçimi planlayıcısı henüz bağlanmadı; hesaplanmış plan yok.")
        render_access_comparison(st, "Sıcaklık · P1", controls.drive_threshold_min,
                                 controls.walk_threshold_min, controls.budget_units)
    with flood_tab:
        st.warning("Sel senaryosu ve optimizer henüz mevcut değil; P0 önce/bozulma/onarım metrikleri unknown.")
        render_access_comparison(st, "Sel · P0", controls.drive_threshold_min,
                                 controls.walk_threshold_min, controls.budget_units)
        render_layer_legend(st, official_count)
    with sources_tab:
        st.write("Hava servisi: Open-Meteo Forecast / Historical Forecast API · Weather data by Open-Meteo.com (CC BY 4.0). Free API non-commercial kullanımla sınırlı.")
        if official_facilities:
            st.write(f"Resmî Generalitat Valenciana kataloğu · {official_count} kayıt core AOI + 3 km buffer içinde. Sezon ve çalışma durumu bilinmiyor.")
        else:
            st.write("Resmî Generalitat Valenciana katalog meta verisi CC BY; AOI+buffer GeoJSON dosyası henüz indirilemedi.")
        st.write("Harita/OSM katmanları ve kaynak manifesti kişi 1'in city bundle entegrasyonunu bekliyor.")
        render_layer_legend(st, official_count)


if __name__ == "__main__":
    main()
