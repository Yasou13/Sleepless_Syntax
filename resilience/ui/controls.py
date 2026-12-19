"""Reusable Turkish dashboard controls and explicit unknown-result panels."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


def _tr_int(value: float) -> str:
    """Türkçe binlik ayırıcı: 704651 -> '704.651'."""
    return f"{value:,.0f}".replace(",", ".")


@dataclass(frozen=True)
class DashboardControls:
    city_label: str
    weather_mode: str
    heat_threshold_c: float
    alpha: float
    drive_threshold_min: int
    walk_threshold_min: int
    budget_units: int
    seed: int = 42


def render_scenario_controls(st: Any, city_options: list[str] | None = None, default_index: int = 0) -> DashboardControls:
    """Render sidebar controls; values are scenario inputs, not predictions.

    city_options: labels built from configs/*.yaml (app.city_configs); the first
    entry is used when none are given."""
    with st.sidebar:
        st.header("Senaryo kontrolleri")
        options = city_options or ["València güneyi · demo AOI"]
        city_label = st.selectbox("Şehir (configs/*.yaml)", options, index=min(default_index, len(options) - 1))
        weather_mode = st.selectbox("Hava verisi", [
            "Kaydedilmiş tahmin · FORECAST", "Offline demo · SYNTHETIC", "Canlı tahmin · Open-Meteo",
            "2025 yaz arşivi · Historical Forecast (network)", "Kaydedilmiş 2025 yaz arşivi · FORECAST",
        ])
        heat_threshold = st.slider("Isı senaryosu eşiği (°C)", 25, 45, 32)
        alpha = st.slider("Öncelik ağırlığı şiddeti (alpha)", 0.0, 1.0, 0.5, 0.1)
        drive_threshold = st.selectbox("Sel erişim eşiği (araçla, dakika)", [15, 30, 60], index=1)
        walk_threshold = st.selectbox("Isı erişim eşiği (yürüyerek, dakika)", [10, 15, 20, 30], index=1)
        budget = st.slider("Müdahale bütçesi (birim)", 0, 10, 1)
        st.caption("Eşikler ve alpha kullanıcı senaryosu parametreleridir; tıbbi veya resmî standart değildir.")
    return DashboardControls(city_label, weather_mode, float(heat_threshold), float(alpha),
                             int(drive_threshold), int(walk_threshold), int(budget))


def select_scenario_day(st: Any, forecast: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """Select one valid forecast day and return a one-day input for the adapter."""
    records = [row for row in forecast.get("daily", [])
               if isinstance(row, dict) and row.get("date") and row.get("temperature_2m_max") is not None]
    if not records:
        st.warning("Bu forecast içinde senaryo günü seçilebilecek sıcaklık verisi yok.")
        return "unknown", {**forecast, "daily": []}
    dates = [row["date"] for row in records]
    selected_date = st.selectbox("Isı senaryosu günü", dates)
    selected = next(row for row in records if row["date"] == selected_date)
    return selected_date, {**forecast, "daily": [selected]}


def render_access_comparison(st: Any, hazard: str, drive_threshold_min: int,
                             walk_threshold_min: int, budget_units: int,
                             values: tuple[float, float, float] | None = None,
                             spent_units: float | None = None) -> None:
    """Show the required before/scenario/plan comparison without invented KPIs.

    ``values`` are read from a real PlanResult (before, disrupted, after accessible_pop_est);
    when absent, the panel shows ``unknown`` instead of a placeholder number.
    """
    st.subheader("Erişim karşılaştırması")
    if values is not None and hazard == "Sel · P0":
        labels = ["Önce · hastaneye araç erişimi", "Sel senaryosu sonrası", "Bütçe planı sonrası"]
        before, disrupted, after = values
        columns = st.columns(3)
        columns[0].metric(labels[0], f"{_tr_int(before)} kişi")
        columns[1].metric(labels[1], f"{_tr_int(disrupted)} kişi", delta=_tr_int(disrupted - before))
        columns[2].metric(labels[2], f"{_tr_int(after)} kişi", delta=_tr_int(after - disrupted))
        st.caption(f"Objective: {drive_threshold_min} dakika araç eşiği içinde hastaneye erişebilen tahmini nüfus "
                   "(MODEL_ESTIMATE nüfus, SCENARIO sel etkisi). Kurtarılan kişi sayısı değildir.")
        spent = "—" if spent_units is None else f"{spent_units:g}"
        st.caption(f"Bütçe: {budget_units} birim · kullanılan: {spent} birim.")
        return
    if values is not None:
        before, weighted_before, weighted_after = values
        columns = st.columns(3)
        columns[0].metric("Mevcut merkezlerle erişim", f"{_tr_int(before)} kişi")
        columns[1].metric("Isı senaryosu ağırlıklı kapsama", f"{weighted_before:,.1f} birim")
        columns[2].metric("Aday planı sonrası ağırlıklı kapsama", f"{weighted_after:,.1f} birim",
                          delta=f"{weighted_after - weighted_before:,.1f}")
        st.caption(f"Objective: boyutsuz öncelik ağırlıklı kapsama; gerçek kişi sayısı değildir · "
                   f"{walk_threshold_min} dakika yaya eşiği.")
        spent = "—" if spent_units is None else f"{spent_units:g}"
        st.caption(f"Bütçe: {budget_units} birim · kullanılan: {spent} birim.")
        return
    if hazard == "Sel · P0":
        labels = ["Önce · hastaneye araç erişimi", "Sel senaryosu sonrası", "Bütçe planı sonrası"]
        threshold = f"{drive_threshold_min} dakika araç eşiği"
        missing = "Şehir grafı ve sel senaryosu bağlanınca hesaplanacak."
    else:
        labels = ["Mevcut merkezlerle erişim", "Isı senaryosu ağırlıklı kapsama", "Aday planı sonrası ağırlıklı kapsama"]
        threshold = f"{walk_threshold_min} dakika yaya eşiği"
        missing = "Resmî tesisler, walk graph ve merkez seçici bağlanınca hesaplanacak."
    columns = st.columns(3)
    for column, label in zip(columns, labels):
        with column:
            st.metric(label, "unknown")
    if hazard == "Sel · P0":
        st.caption(f"Objective: eşik içinde hastaneye erişebilen tahmini nüfus · {threshold}. {missing}")
    else:
        st.caption(f"Objective: boyutsuz öncelik ağırlıklı kapsama; gerçek kişi sayısı değildir · {threshold}. {missing}")
    st.caption(f"Bütçe girdisi: {budget_units} birim. Planlayıcı yokken seçilen bütçe sonuç üretmez.")


def render_layer_legend(st: Any, official_count: int | None = None,
                        city_connected: bool = False) -> None:
    """Text-and-symbol legend that remains meaningful while map layers are absent."""
    st.subheader("Harita katmanları")
    official_status = "download unavailable" if official_count is None else f"{official_count} registered · open state unknown"
    road_status = "city bundle loaded; map rendering pending" if city_connected else "city bundle unavailable"
    candidate_status = "OSM candidates loaded; plan pending" if city_connected else "SYNTHETIC fixture"
    st.markdown(
        "■ Sel extent · **map layer pending**  \n"
        f"━ Roads / hospitals · **{road_status}**  \n"
        f"● Official climate spaces · **{official_status}**  \n"
        f"◇ Cooling candidates · **{candidate_status}**"
    )
    st.caption("OSM attribution: © OpenStreetMap contributors, ODbL. Harita çizimi city bundle katman adaptörüyle eklenecek.")
