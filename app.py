"""Resilience Atlas dashboard. Run with ``streamlit run app.py``."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from resilience.hazards.heat import build_heat_scenario
from resilience.sources.weather import WeatherDataError, fetch_forecast, fetch_historical_forecast
from resilience.ui.city_adapter import load_dashboard_city
from resilience.ui.controls import render_access_comparison, render_layer_legend, render_scenario_controls, select_scenario_day

ROOT = Path(__file__).resolve().parent
FIXTURE_PATH = ROOT / "data" / "fixtures" / "member2" / "heat_forecast.json"
FORECAST_PATH = ROOT / "reports" / "member2" / "forecast_sample.json"
ARCHIVE_PATH = ROOT / "reports" / "member2" / "historical_forecast_2025-07-01_07.json"
CLIMATE_FACILITIES_PATH = ROOT / "data" / "processed" / "valencia_south" / "climate_facilities.geojson"
CITY_CONFIG_PATH = ROOT / "configs" / "valencia_south.yaml"


def load_heat_fixture() -> dict:
    with FIXTURE_PATH.open(encoding="utf-8") as stream:
        return json.load(stream)


def load_recorded_forecast(path: Path) -> dict:
    with path.open(encoding="utf-8") as stream:
        forecast = json.load(stream)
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
    with path.open(encoding="utf-8") as stream:
        return json.load(stream)


def main() -> None:
    try:
        import streamlit as st
    except ImportError:
        raise SystemExit("Streamlit is not installed. Install the climate-ui extra to run this app.")

    st.set_page_config(page_title="Resilience Atlas", page_icon="🌍", layout="wide")
    st.title("Resilience Atlas")
    st.caption("Bölgesel hizmet erişimi için senaryo karar desteği · acil durum navigasyonu değildir")
    controls = render_scenario_controls(st)
    official_data = load_climate_facilities()
    city = None
    facilities = []
    city_status = None
    if (CITY_CONFIG_PATH.exists() and (ROOT / "data/processed/valencia_south/manifest.json").exists()):
        try:
            city, facilities, city_status = load_dashboard_city(CITY_CONFIG_PATH, official_data)
        except Exception as error:
            st.error(f"València şehir paketi yüklenemedi: {error}")
    if city is None:
        st.info("Gerçek şehir paketi bulunamadı. Önce `fetch_data.py` ve `build_city.py` komutlarını çalıştırın. Isı adapterı aşağıda açıkça SYNTHETIC fixture kipinde gösterilir.")
        heat_city = {"city_id": "tiny_city", "demand_ids": ["a", "b", "c", "d", "e", "f", "x"],
                     "heat_candidate_ids": ["K1", "K2"], "kind": "SYNTHETIC"}
        demand_ids = None
        candidate_ids = None
    else:
        heat_city = {"city_id": city.city_id, "demand_kind": "MODEL_ESTIMATE",
                     "candidate_kind": "OBSERVED", "kind": "OBSERVED"}
        demand_ids = [cell.cell_id for cell in city.core_demand()]
        candidate_ids = [f.facility_id for f in facilities if f.type == "cooling_candidate"]
        st.subheader(controls.city_label)
        summary = city.population_summary("drive")
        snap = city.snap_summary("drive")
        columns = st.columns(4)
        columns[0].metric("Core nüfus tahmini", f"{summary['total_pop']:,.0f}", help="WorldPop MODEL_ESTIMATE; olay anındaki gerçek nüfus değildir.")
        columns[1].metric("Drive ağına snap", f"{snap['snapped_pop']:,.0f}")
        columns[2].metric("Snap limiti dışında", f"{snap['too_far_pop']:,.0f}", help="Erişilemez sayılmadı; ağ düğümüne eşlenemedi.")
        columns[3].metric("Ağa eşlenemedi", f"{snap['unmapped_pop']:,.0f}")
        st.caption(f"Şehir: {city.city_id} · {len(city.drive):,} drive düğümü · {len(city.walk):,} walk düğümü · {len(city.facilities)} OSM tesis/adayı · {city_status['official_count']} resmi iklim merkezi · resmi/OSM dedup yarıçapı {city_status['dedup_radius_m']:g} m")
        st.caption("Paket retrospektif/planlama girdisidir: 2025 MODEL_ESTIMATE nüfus, OSM alım tarihindeki ağ, 2024 tarihli CEMS olay ürünü. Gerçek olay anındaki hizmet kaybı ölçümü değildir.")

    heat_tab, flood_tab, sources_tab = st.tabs(["Isı senaryosu", "Sel erişim planı", "Kaynaklar ve sınırlar"])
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
            st.warning(f"Hava kaynağına erişilemedi ({error}); sentetik offline fixture kullanılıyor.")

    with heat_tab:
        selected_date, selected_forecast = select_scenario_day(st, forecast)
        scenario = None
        if selected_forecast["daily"]:
            scenario = build_heat_scenario(heat_city, selected_forecast,
                                           threshold_c=controls.heat_threshold_c, alpha=controls.alpha,
                                           seed=controls.seed, demand_ids=demand_ids,
                                           candidate_ids=candidate_ids)
        if forecast["kind"] == "SYNTHETIC":
            st.markdown("**Hava verisi:** SYNTHETIC offline fixture; örnek tarihler gerçek hava kaydı değildir.")
        elif forecast.get("product") == "HISTORICAL_FORECAST":
            st.markdown("**Hava verisi:** Open-Meteo Historical Forecast arşivi; gözlem/reanalysis değildir.")
        elif controls.weather_mode.startswith("Kaydedilmiş"):
            st.markdown("**Hava verisi:** kaydedilmiş Open-Meteo FORECAST snapshot'ı; mahalle gözlemi değildir.")
        else:
            st.markdown("**Hava verisi:** Open-Meteo FORECAST; AOI noktasındaki grid hücresi mahalle ölçümü değildir.")
        if scenario is None:
            st.warning("Geçerli sıcaklık verisi olmadığından ısı senaryosu üretilemedi.")
        else:
            columns = st.columns(2)
            columns[0].metric("Seçili gün maksimumu", f"{scenario['forecast']['peak_temperature_c']:.1f} °C")
            columns[1].metric("Boyutsuz öncelik ağırlığı", f"{scenario['demand_weights'][0]['weight']:.2f}×" if scenario["demand_weights"] else "—")
            st.caption(f"Seçili gün: {selected_date} · senaryo eşiği: {controls.heat_threshold_c:g} °C · alpha: {controls.alpha:g}")
            st.caption(f"Girdi türleri: hava {scenario['input_kinds']['forecast']} · talep {scenario['input_kinds']['demand']} · merkez adayı {scenario['input_kinds']['candidate_facilities']}")
        st.caption(f"Alım zamanı: {forecast.get('fetched_at', 'unknown')} · model: {forecast.get('model', 'unknown')}")
        if forecast.get("stale"):
            st.warning("Kaydedilmiş forecast snapshot 24 saatten eski veya alım zamanı eksik.")
        if city is None:
            st.caption("Talep hücreleri ve K1/K2 adayları SYNTHETIC fixture'dır.")
        elif facilities:
            st.caption("Resmi merkez ve OSM adayları walk ağına snap edildi. Katalog kaydı mevcut sezon açıklığını veya kapasiteyi doğrulamaz.")
            st.dataframe([{"Tesis": f.name or f.facility_id, "Tür": f.type, "Durum": f.availability,
                           "Walk snap": "eşlendi" if f.walk_node_id else "unknown", "Kaynak": f.source}
                          for f in facilities if f.type in {"cooling_existing", "cooling_candidate"}],
                         use_container_width=True, hide_index=True)
        st.caption("Ağırlık gerçek kişi sayısı, sağlık riski veya tahmin doğruluğu değildir. Şehir çapında tek hava girdisi tüm hücrelere eşit uygulanır.")
        render_access_comparison(st, "Sıcaklık · P1", controls.drive_threshold_min,
                                 controls.walk_threshold_min, controls.budget_units)

    with flood_tab:
        st.warning("Optimizer/erişim sonuç adaptörü henüz gelmedi; sel önce/sonra ve müdahale KPI'ları unknown.")
        render_access_comparison(st, "Sel · P0", controls.drive_threshold_min,
                                 controls.walk_threshold_min, controls.budget_units)
        render_layer_legend(st, city_status["official_count"] if city_status else None,
                            city_connected=city is not None)
    with sources_tab:
        st.write("Hava: Open-Meteo Forecast / Historical Forecast · Weather data by Open-Meteo.com, CC BY 4.0; ücretsiz API ticari olmayan kullanım içindir.")
        if city is not None:
            st.write("Nüfus: WorldPop Spain 2025, MODEL_ESTIMATE. Yol ve OSM tesisleri: OSM snapshot alım zamanında, © OpenStreetMap contributors, ODbL.")
            st.write("Sel: Copernicus EMS EMSR773 AOI03 Horta Sud GRA v2, 29 Ekim 2024 olay ürünü. Yol kesişimi otomatik gerçek kapanma kanıtı değildir.")
            st.write("Resmi serinleme merkezi: Generalitat Valenciana iklim alanları kataloğu; availability unknown, kapasite bilinmiyor.")
        else:
            st.write("València nüfus, ağ ve tesis paketi henüz bulunamadı; sentetik demo verileri gerçek şehir metriği değildir.")
        render_layer_legend(st, city_status["official_count"] if city_status else None,
                            city_connected=city is not None)


if __name__ == "__main__":
    main()
