"""Resilience Atlas dashboard. Run with ``streamlit run app.py``."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from resilience.hazards.heat import build_heat_scenario
from resilience.optimize import plan
from dataclasses import replace

from resilience.sources.city import load_city, load_config, load_flood_scenario, resolve_city_dir
from resilience.ui.map_data import flood_deck, map_layers
from resilience.sources.weather import WeatherDataError, fetch_forecast, fetch_historical_forecast
from resilience.ui.city_adapter import load_dashboard_city
from resilience.ui.results import render_results
from resilience.ui.controls import render_access_comparison, render_layer_legend, render_scenario_controls, select_scenario_day

ROOT = Path(__file__).resolve().parent
FIXTURE_PATH = ROOT / "data" / "fixtures" / "member2" / "heat_forecast.json"
FORECAST_PATH = ROOT / "reports" / "member2" / "forecast_sample.json"
ARCHIVE_PATH = ROOT / "reports" / "member2" / "historical_forecast_2025-07-01_07.json"
CLIMATE_FACILITIES_PATH = ROOT / "data" / "processed" / "valencia_south" / "climate_facilities.geojson"
CONFIG_DIR = ROOT / "configs"
CITY_CONFIG_PATH = CONFIG_DIR / "valencia_south.yaml"  # preferred default when its package exists
DEMO_LABEL = "Offline demo · SYNTHETIC (tiny_city + grid)"
FIXTURE_CITY_DIR = ROOT / "data" / "fixtures" / "tiny_city"
FIXTURE_THRESHOLD_MIN = 5  # sözleşme v2 fixture eşiği (300 sn)
# auto (varsayılan): şehir paketi varsa onu, yoksa fixture'ı kullan; fixture: her zaman tiny_city (offline, hızlı)
DATA_MODE_ENV = "RESILIENCE_DATA_MODE"

def _tr_int(value: float) -> str:
    """Türkçe binlik ayırıcı: 704651 -> '704.651'."""
    return f"{value:,.0f}".replace(",", ".")



def _package_exists(config: Path) -> bool:
    try:
        return (resolve_city_dir(config) / "manifest.json").exists()
    except Exception:
        return False


def city_configs() -> dict[str, Path | None]:
    """Picker options: every configs/*.yaml (built packages first), plus the offline demo.
    A config without a built package is listed with "paket yok" and falls back to the demo."""
    built, missing = {}, {}
    for path in sorted(CONFIG_DIR.glob("*.yaml")):
        try:
            cfg = load_config(path)
        except Exception:
            continue
        kind = " · SYNTHETIC" if cfg.get("kind") == "SYNTHETIC" else ""
        label = f"{cfg.get('name') or cfg['city_id']} ({path.name}){kind}"
        (built if _package_exists(path) else missing)[label] = path
    real = {k: v for k, v in built.items() if "SYNTHETIC" not in k}
    synthetic = {k: v for k, v in built.items() if k not in real}
    return {**real, DEMO_LABEL: None, **synthetic, **{f"{k} · paket yok": v for k, v in missing.items()}}


def default_city_index(options: dict[str, Path | None]) -> int:
    labels = list(options)
    for i, label in enumerate(labels):
        if options[label] == CITY_CONFIG_PATH and "paket yok" not in label:
            return i
    return 0  # first built real city, else the offline demo


def data_mode(config: Path | None = None) -> str:
    """``fixture`` or the config path of a built city package; never pretends a missing package exists."""
    if os.environ.get(DATA_MODE_ENV, "auto").strip().lower() == "fixture":
        return "fixture"
    config = CITY_CONFIG_PATH if config is None else config
    return str(config) if config and config.exists() and _package_exists(config) else "fixture"


def config_center(mode: str) -> tuple[float, float]:
    """(lat, lon) of the core bbox; the demo keeps the recorded València point."""
    if mode == "fixture":
        return 39.435, -0.4
    w, s, e, n = load_config(mode)["core_bbox"]
    return (s + n) / 2, (w + e) / 2


def _cache_resource(fn):
    """Streamlit cache when available; plain function otherwise (tests, CLI)."""
    try:
        import streamlit as st
    except ImportError:
        return fn
    return st.cache_resource(show_spinner=False)(fn)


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


@_cache_resource
def cached_dashboard_city(config: str):
    """Şehir paketini (varsa processed_dir/climate_facilities.geojson resmî merkezleriyle) bir kez yükle."""
    return load_dashboard_city(Path(config), load_climate_facilities(resolve_city_dir(config) / "climate_facilities.geojson"))


@_cache_resource
def cached_fixture_city():
    return load_city(FIXTURE_CITY_DIR)


def flood_scenario_options(mode: str) -> dict[str, Path]:
    root = FIXTURE_CITY_DIR if mode == "fixture" else resolve_city_dir(mode)
    return {path.stem: path for path in sorted((root / "hazards" / "flood").glob("*.json"))}


@_cache_resource
def cached_flood_plan(mode: str, scenario_path: str, budget_units: int, threshold_min: int, seed: int) -> dict:
    """Gerçek plan() çağrısı (etkiye dayalı aday listesi + yol grubu); sonuç önbellekten gelir."""
    city = cached_fixture_city() if mode == "fixture" else cached_dashboard_city(mode)[0]
    with open(scenario_path, encoding="utf-8") as stream:
        scenario = json.load(stream)
    return plan(city, scenario, budget_units, threshold_min * 60, method="greedy", seed=seed, grouping="road")


def heat_plan_city(mode: str):
    """Isı planı için şehir: fixture'da tiny_city, şehir kipinde resmî+OSM birleşik tesislerle paket."""
    if mode == "fixture":
        return cached_fixture_city()
    city, facilities, _ = cached_dashboard_city(mode)
    return replace(city, facilities=facilities)


def flood_map(mode: str, scenario_path: str, result: dict):
    """Sel alanı, etkilenen yollar, seçilen müdahaleler ve hastaneler için pydeck haritası."""
    city = cached_fixture_city() if mode == "fixture" else cached_dashboard_city(mode)[0]
    scenario = load_flood_scenario(scenario_path, city, validate=False)
    chosen = {seg for gid in result["chosen_ids"] for seg in result.get("intervention_groups", {}).get(gid, [gid])}
    return flood_deck(map_layers(city, scenario), chosen)


GRID_CONFIG_PATH = ROOT / "configs" / "grid_city.yaml"


def slow_hazard_config(mode: str) -> Path:
    """Kuraklık/deprem sekmeleri: fixture kipinde SYNTHETIC grid şehir, şehir kipinde seçilen config."""
    return GRID_CONFIG_PATH if mode == "fixture" else Path(mode)


@_cache_resource
def cached_city_from_config(config: str):
    return load_city(config)


@_cache_resource
def cached_readiness(config: str) -> dict:
    from resilience.readiness import city_readiness
    return city_readiness(config, cached_city_from_config(config))


@_cache_resource
def cached_drought(config: str):
    """Kuraklık durumu (SPI, baraj, tahmin, sınama). TimesFM yoksa baseline ile ve etiketli."""
    from resilience.hazards.drought import drought_status
    from resilience.readiness import inputs_dir
    from resilience.sources.city import load_config
    from resilience.sources.rainfall import load_rainfall_csv, load_reservoir_levels, load_reservoirs
    inp = inputs_dir(load_config(config))
    rain = load_rainfall_csv(inp / "rainfall_monthly.csv") if (inp / "rainfall_monthly.csv").exists() else None
    levels = None
    if rain and (inp / "reservoirs.csv").exists() and (inp / "reservoir_levels.csv").exists():
        levels = load_reservoir_levels(inp / "reservoir_levels.csv", load_reservoirs(inp / "reservoirs.csv"))
    return drought_status(rain, levels)


@_cache_resource
def cached_drought_plan(config: str, budget_units: int, threshold_min: int) -> dict | None:
    from resilience.hazards.drought import attach_deadlines, build_drought_scenario
    city = cached_city_from_config(config)
    status = cached_drought(config)
    ids = [f.facility_id for f in city.facilities_of("water_point_candidate")]
    if status["readiness"] == "MISSING" or not ids:
        return None
    scenario = build_drought_scenario(city.city_id, status, [c.cell_id for c in city.core_demand()], ids)
    return attach_deadlines(plan(city, scenario, budget_units, threshold_min * 60), status)


@_cache_resource
def cached_quake_plan(config: str, scenario_id: str, realizations: int, budget_units: int, threshold_min: int) -> dict:
    from resilience.hazards.earthquake import load_building_exposure, load_scenarios, plan_robust, simulate
    from resilience.readiness import inputs_dir
    from resilience.sources.city import load_config
    city = cached_city_from_config(config)
    inp = inputs_dir(load_config(config))
    eq = next(e for e in load_scenarios(inp / "earthquake_scenarios.yaml") if e["id"] == scenario_id)
    bexp_p = inp / "building_exposure.geojson"
    bexp = load_building_exposure(bexp_p) if bexp_p.exists() and eq.get("use_building_exposure", True) else None
    return plan_robust(city, simulate(city, eq, realizations=realizations, seed=42, building_exposure=bexp),
                       budget_units, threshold_min * 60)


@_cache_resource
def cached_flood_whatif(mode: str, scenario_path: str, protected_segments: tuple[str, ...],
                        protect_hospitals: bool, stress_multiplier: float,
                        threshold_min: int, budget_units: int) -> dict:
    from resilience.whatif import flood_whatif
    city = cached_fixture_city() if mode == "fixture" else cached_dashboard_city(mode)[0]
    with open(scenario_path, encoding="utf-8") as stream:
        scenario = json.load(stream)
    return flood_whatif(
        city, scenario,
        protected_segments=protected_segments,
        protect_hospitals=protect_hospitals,
        stress_multiplier=stress_multiplier,
        threshold_s=threshold_min * 60,
        budget_units=budget_units,
        grouping="segment" if city.city_id in {"tiny_city", "atlasova"} else "road",
    )


@_cache_resource
def cached_drought_whatif(config: str, rain_multiplier: float, fill_shift_pct: float) -> dict | None:
    from resilience.readiness import inputs_dir
    from resilience.sources.city import load_config
    from resilience.sources.rainfall import load_rainfall_csv, load_reservoir_levels, load_reservoirs
    from resilience.whatif import drought_whatif
    inp = inputs_dir(load_config(config))
    if not (inp / "rainfall_monthly.csv").exists():
        return None
    rain = load_rainfall_csv(inp / "rainfall_monthly.csv")
    levels = None
    if (inp / "reservoirs.csv").exists() and (inp / "reservoir_levels.csv").exists():
        levels = load_reservoir_levels(inp / "reservoir_levels.csv", load_reservoirs(inp / "reservoirs.csv"))
    return drought_whatif(rain, levels, rain_multiplier=rain_multiplier, fill_shift_pct=fill_shift_pct, use_timesfm=False)


@_cache_resource
def cached_quake_whatif(config: str, scenario_id: str, magnitude_delta: float,
                        harden_bridges: bool, protect_hospitals: bool,
                        realizations: int, budget_units: int, threshold_min: int) -> dict:
    from resilience.hazards.earthquake import load_building_exposure, load_scenarios
    from resilience.readiness import inputs_dir
    from resilience.sources.city import load_config
    from resilience.whatif import earthquake_whatif
    city = cached_city_from_config(config)
    inp = inputs_dir(load_config(config))
    eq = next(e for e in load_scenarios(inp / "earthquake_scenarios.yaml") if e["id"] == scenario_id)
    bexp_p = inp / "building_exposure.geojson"
    bexp = load_building_exposure(bexp_p) if bexp_p.exists() and eq.get("use_building_exposure", True) else None
    return earthquake_whatif(
        city, eq,
        magnitude_delta=magnitude_delta,
        harden_bridges=harden_bridges,
        protect_hospitals=protect_hospitals,
        realizations=realizations,
        threshold_s=threshold_min * 60,
        budget_units=budget_units,
        seed=42,
        building_exposure=bexp,
    )


def _steps_table(st, result: dict, deadline: bool = False) -> None:
    rows = []
    for s in result.get("steps", []):
        row = {"Sıra": s["order"], "Müdahale": s["label"], "Maliyet": s["cost_units"],
               "Ek erişim (kişi, senaryo)": round(s["gain_pop_est"]), "Kümülatif (kişi)": round(s["cumulative_pop_est"])}
        if deadline:
            row["En geç kurulum ayı"] = s.get("deadline_month") or "ufukta yok"
        rows.append(row)
    if rows:
        st.dataframe(rows, hide_index=True, width="stretch")
    else:
        st.caption("Bu bütçeyle seçilen müdahale yok.")


def render_drought_tab(st, mode: str, controls) -> None:
    config = str(slow_hazard_config(mode))
    if mode == "fixture":
        st.info("Kuraklık ve su sekmesi SYNTHETIC grid şehir üzerinde çalışıyor; gerçek şehir sonucu değildir.")
    try:
        readiness = cached_readiness(config)["modules"]["drought"]
    except Exception as error:
        st.warning(f"Şehir verisi yok: {error}")
        return
    if readiness["status"] == "MISSING":
        st.warning(f"Modül kapalı (MISSING): {readiness['reason']} · gerekli: {', '.join(readiness['needs'])}")
        return
    status = cached_drought(config)
    columns = st.columns(4)
    if "current_fill_pct" in status:
        columns[0].metric("Güncel baraj doluluğu", f"%{status['current_fill_pct']:.1f}")
        columns[1].metric("Güncel seviye", status["current_level"])
    columns[2].metric("SPI-3", "unknown" if status["spi"]["spi_3"] is None else f"{status['spi']['spi_3']:.2f}")
    forecast = status.get("fill_forecast") or status["rainfall_forecast"]
    columns[3].metric("Tahmin modeli", forecast["model"])
    st.caption(f"{status.get('alarm_levels_note', '')} Tahmin ≠ su kesintisi; litre/kişi ve kesinti tarihi hesaplanmaz.")
    if status.get("time_to_levels"):
        st.subheader("Alarm seviyesine kalan tahmini süre")
        st.dataframe([{"Seviye": name, "Eşik %": t["threshold_pct"],
                       **{label: (f"{t[key]['months']} ay ({t[key]['month']})" if t[key] else "ufukta yok")
                          for key, label in (("pessimistic", "Kötümser q0.1"), ("median", "Medyan"),
                                             ("optimistic", "İyimser q0.9"))}}
                      for name, t in status["time_to_levels"].items()], hide_index=True, width="stretch")
        history = {r["month"]: {"gözlem/girdi": r["fill_pct"]} for r in status["reservoir"]["rows"]}
        for month, value in zip(forecast["dates"], forecast["point"]):
            history.setdefault(month, {})["tahmin (medyan)"] = value
        st.line_chart(history and {k: [history[m].get(k) for m in sorted(history)] for k in ("gözlem/girdi", "tahmin (medyan)")})
    backtest = status.get("fill_backtest") or status.get("rainfall_backtest")
    if backtest:
        st.subheader("Tahmin sınaması")
        st.caption(backtest.get("verdict", ""))
        st.dataframe(backtest.get("rows", []), hide_index=True, width="stretch")
    result = cached_drought_plan(config, controls.budget_units, controls.walk_threshold_min)
    st.subheader("Su dağıtım noktası planı")
    if result is None:
        st.warning("Aday su dağıtım noktası yok; plan hesaplanmadı (water_points.geojson gerekli).")
        return
    columns = st.columns(3)
    columns[0].metric("Mevcut noktalara yürüme eşiğinde erişen", f"{_tr_int(result['before']['accessible_pop_est'])} kişi")
    columns[1].metric("Plan sonrası erişen", f"{_tr_int(result['after']['accessible_pop_est'])} kişi")
    columns[2].metric("Kullanılan bütçe", f"{result['spent_units']:g} / {controls.budget_units}")
    _steps_table(st, result, deadline=True)
    render_results(result, st)


def render_quake_tab(st, mode: str, controls) -> None:
    from resilience.hazards.earthquake import load_scenarios
    from resilience.readiness import inputs_dir
    from resilience.sources.city import load_config
    config = str(slow_hazard_config(mode))
    if mode == "fixture":
        st.info("Deprem sekmesi SYNTHETIC grid şehir üzerinde çalışıyor; gerçek şehir sonucu değildir.")
    st.caption("Deprem tahmin edilmez: 'olursa' senaryosu. GMPE ve kırılganlık parametreleri gösterim amaçlıdır (kalibre değil).")
    try:
        readiness = cached_readiness(config)["modules"]["earthquake"]
    except Exception as error:
        st.warning(f"Şehir verisi yok: {error}")
        return
    if readiness["status"] == "MISSING":
        st.warning(f"Modül kapalı (MISSING): {readiness['reason']} · gerekli: {', '.join(readiness['needs'])}")
        return
    scenarios = load_scenarios(inputs_dir(load_config(config)) / "earthquake_scenarios.yaml")
    names = {f"{s['id']} · M{s['magnitude']:g}": s["id"] for s in scenarios}
    choice = st.selectbox("Deprem senaryosu (SCENARIO)", list(names))
    realizations = st.slider("Monte Carlo tekrar sayısı", 5, 50, 10, step=5)
    threshold = FIXTURE_THRESHOLD_MIN if mode == "fixture" else controls.drive_threshold_min
    with st.spinner("Sağlam onarım sırası hesaplanıyor…"):
        result = cached_quake_plan(config, names[choice], realizations, controls.budget_units, threshold)
    columns = st.columns(3)
    columns[0].metric("Önce · hastaneye erişen", f"{_tr_int(result['before']['accessible_pop_est'])} kişi")
    columns[1].metric("Deprem sonrası (tekrar ortalaması)", f"{_tr_int(result['disrupted']['accessible_pop_est'])} kişi")
    columns[2].metric("Sağlam plan sonrası (ortalama)", f"{_tr_int(result['after']['accessible_pop_est'])} kişi")
    _steps_table(st, result)
    render_results(result, st)


def render_whatif_tab(st, mode: str, controls) -> None:
    st.subheader("Ne Olursa? · Canlı Önlem ve Stres Testi (SCENARIO)")
    st.caption(
        "Belediyenin afet öncesi bir çözümü uyguladığını varsayın ve afetin beklenenden daha şiddetli (ör. 2×) "
        "olması hâlinde erişimin ne kadar korunduğunu canlı hesaplayın. Hidrolik taşkın veya kalibre hasar modeli değildir."
    )
    module = st.radio(
        "Stres testi modülü",
        ["Sel · Önlem + Stres (1×–2,5×)", "Kuraklık · Yağış Stresi (0,5×–2×)", "Deprem · Güçlendirme + ΔM"],
        horizontal=True,
        key="whatif_module",
    )

    if module.startswith("Sel"):
        options = flood_scenario_options(mode)
        if not options:
            st.warning("Bu şehir paketinde sel senaryosu yok.")
            return
        names = list(options)
        default_idx = next((i for i, n in enumerate(names) if "orta" in n or n.endswith("_medium")), 0)
        sc_name = st.selectbox("Temel sel senaryosu (stres testi)", names, index=default_idx)
        with open(options[sc_name], encoding="utf-8") as stream:
            sc_doc = json.load(stream)
        seg_ids = sorted({e["physical_segment_id"] for e in sc_doc.get("edge_impacts", [])})
        closed_ids = sorted({e["physical_segment_id"] for e in sc_doc.get("edge_impacts", []) if e.get("status") == "closed"})
        default_protected = closed_ids[:1] if closed_ids else seg_ids[:1]
        c1, c2 = st.columns([2, 1])
        protected = c1.multiselect(
            "Belediyenin afet öncesi güçlendirdiği / yükselttiği segmentler (açık kalır)",
            seg_ids[:40],
            default=default_protected[:1],
        )
        protect_hosp = c2.checkbox(
            "Hastaneleri taşkın bariyeri ile koru",
            value=bool(sc_doc.get("disabled_facility_ids")),
        )
        stress_mult = st.slider(
            "Sel şiddeti / yavaşlama stres çarpanı (1,0× referans · 2,0× iki kat stres)",
            min_value=1.0, max_value=2.5, value=1.5, step=0.25,
        )
        thr = FIXTURE_THRESHOLD_MIN if mode == "fixture" else controls.drive_threshold_min
        res = cached_flood_whatif(
            mode, str(options[sc_name]), tuple(sorted(protected)), protect_hosp,
            float(stress_mult), int(thr), int(controls.budget_units),
        )
        cols = st.columns(4)
        cols[0].metric("Stres testi · önlemsiz kayıp", f"{_tr_int(res['no_mitigation']['loss_pop_est'])} kişi")
        cols[1].metric("Belediye çözümüyle kalan kayıp", f"{_tr_int(res['with_mitigation']['residual_loss_pop_est'])} kişi")
        cols[2].metric("Önlemin koruduğu tahmini erişim", f"+{_tr_int(res['mitigation_protected_pop_est'])} kişi")
        rec = res.get("recovery_plan")
        after_rec = rec["after_accessible_pop_est"] if rec else res["with_mitigation"]["accessible_pop_est"]
        cols[3].metric("Afet sonrası planla erişim", f"{_tr_int(after_rec)} kişi")
        st.dataframe([
            {"Durum": "Afet öncesi (referans)", "Erişen (tahmini kişi)": round(res["before_accessible_pop_est"]),
             "Kayıp (kişi)": 0},
            {"Durum": f"Önlem yok ({stress_mult:g}× stres)", "Erişen (tahmini kişi)": round(res["no_mitigation"]["accessible_pop_est"]),
             "Kayıp (kişi)": round(res["no_mitigation"]["loss_pop_est"])},
            {"Durum": "Belediye önlemiyle", "Erişen (tahmini kişi)": round(res["with_mitigation"]["accessible_pop_est"]),
             "Kayıp (kişi)": round(res["with_mitigation"]["residual_loss_pop_est"])},
            {"Durum": f"Önlem + afet sonrası plan (bütçe {controls.budget_units})",
             "Erişen (tahmini kişi)": round(after_rec),
             "Kayıp (kişi)": round(max(0.0, res["before_accessible_pop_est"] - after_rec))},
        ], hide_index=True, width="stretch")
        st.info(res["disclaimer"])
        return

    if module.startswith("Kuraklık"):
        config = str(slow_hazard_config(mode))
        c1, c2 = st.columns(2)
        rain_mult = c1.slider("Son 24 ay yağış çarpanı (0,5× yarı · 2,0× iki kat yağış)", 0.5, 2.0, 2.0, step=0.25)
        fill_shift = c2.slider("Baraj doluluk kayması (yüzde puan)", -20.0, 20.0, 0.0, step=5.0)
        res = cached_drought_whatif(config, float(rain_mult), float(fill_shift))
        if res is None:
            st.warning("Bu şehir paketinde yağış serisi (rainfall_monthly.csv) bulunamadı.")
            return
        b, s = res["baseline"], res["stressed"]
        cols = st.columns(3)
        cols[0].metric(
            "Stresli SPI-3",
            "—" if s["spi_3"] is None else f"{s['spi_3']:.2f}",
            delta=None if (s["spi_3"] is None or b["spi_3"] is None) else f"{s['spi_3'] - b['spi_3']:+.2f}",
        )
        cols[1].metric(
            "Stresli baraj doluluğu",
            "veri yok" if s["current_fill_pct"] is None else f"%{s['current_fill_pct']:.1f}",
            delta=None if (s["current_fill_pct"] is None or b["current_fill_pct"] is None) else f"{s['current_fill_pct'] - b['current_fill_pct']:+.1f} puan",
        )
        cols[2].metric("Stresli alarm durumu", (s.get("alarm_status") or {}).get("label") or "—")
        st.dataframe([
            {"Senaryo": "Referans (1,0×)", "SPI-3": b["spi_3"], "Kategori": b["category_3"],
             "Baraj doluluğu %": b["current_fill_pct"], "Alarm": (b.get("alarm_status") or {}).get("text")},
            {"Senaryo": f"Stres ({rain_mult:g}× yağış, {fill_shift:+g} puan)", "SPI-3": s["spi_3"], "Kategori": s["category_3"],
             "Baraj doluluğu %": s["current_fill_pct"], "Alarm": (s.get("alarm_status") or {}).get("text")},
        ], hide_index=True, width="stretch")
        st.info(res["disclaimer"])
        return

    # Deprem what-if
    from resilience.hazards.earthquake import load_scenarios
    from resilience.readiness import inputs_dir
    from resilience.sources.city import load_config
    config = str(slow_hazard_config(mode))
    eq_file = inputs_dir(load_config(config)) / "earthquake_scenarios.yaml"
    if not eq_file.exists():
        st.warning("Bu şehir paketinde deprem senaryosu yok.")
        return
    scenarios = load_scenarios(eq_file)
    names = {f"{s['id']} · M{s['magnitude']:g}": s["id"] for s in scenarios}
    choice = st.selectbox("Temel deprem senaryosu (stres testi)", list(names))
    c1, c2, c3 = st.columns(3)
    mag_delta = c1.slider("Beklenenden deprem büyüklüğü farkı (ΔM)", -0.5, 0.8, 0.3, step=0.1)
    harden_bridges = c2.checkbox("Köprü ve tünelleri güçlendir", value=True)
    protect_hosp = c3.checkbox("Hastaneleri sismik koruma ile açık tut", value=True)
    thr = FIXTURE_THRESHOLD_MIN if mode == "fixture" else controls.drive_threshold_min
    with st.spinner("Deprem stres testi hesaplanıyor…"):
        res = cached_quake_whatif(
            config, names[choice], float(mag_delta), harden_bridges, protect_hosp,
            10, int(controls.budget_units), int(thr),
        )
    cols = st.columns(3)
    cols[0].metric("Deprem · önlemsiz ortalama kayıp", f"{_tr_int(res['no_mitigation']['loss_pop_est'])} kişi")
    cols[1].metric("Deprem · güçlendirmeyle kalan kayıp", f"{_tr_int(res['with_mitigation']['residual_loss_pop_est'])} kişi")
    cols[2].metric("Deprem · korunan tahmini erişim", f"+{_tr_int(res['mitigation_protected_pop_est'])} kişi")
    st.caption(f"Stresli büyüklük: M{res['magnitude']:.1f} (ΔM = {mag_delta:+.1f}) · 10 Monte Carlo tekrarı.")
    st.info(res["disclaimer"])


def main() -> None:
    try:
        import streamlit as st
    except ImportError:
        raise SystemExit("Streamlit is not installed. Install the climate-ui extra to run this app.")

    st.set_page_config(page_title="Resilience Atlas", page_icon="🌍", layout="wide")
    st.title("Resilience Atlas")
    st.caption("Bölgesel hizmet erişimi için senaryo karar desteği · acil durum navigasyonu değildir")
    options = city_configs()
    controls = render_scenario_controls(st, list(options), default_city_index(options))
    city = None
    facilities = []
    city_status = None
    selected = options.get(controls.city_label)
    if controls.city_label.endswith("paket yok"):
        st.warning(f"{selected.name} için şehir paketi yok. Önce `python scripts/fetch_data.py --city {selected.relative_to(ROOT)}` "
                   "ve `build_city.py` çalıştırın. Aşağıda offline SYNTHETIC demo gösteriliyor.")
        selected = None
    mode = data_mode(selected) if selected is not None else "fixture"
    city_kind = "SYNTHETIC"
    if mode != "fixture":
        try:
            with st.spinner("Şehir paketi yükleniyor (büyük şehirde ilk açılışta ~15 sn)…"):
                city, facilities, city_status = cached_dashboard_city(mode)
            city_kind = city.manifest.kind
        except Exception as error:
            st.error(f"Şehir paketi yüklenemedi: {error}")
            mode = "fixture"
    if city is None:
        st.info("Gerçek şehir paketi bulunamadı. Önce `fetch_data.py` ve `build_city.py` komutlarını çalıştırın. Isı adapterı aşağıda açıkça SYNTHETIC fixture kipinde gösterilir.")
        heat_city = {"city_id": "tiny_city", "demand_ids": ["a", "b", "c", "d", "e", "f", "x"],
                     "heat_candidate_ids": ["K1", "K2"], "kind": "SYNTHETIC"}
        demand_ids = None
        candidate_ids = None
    else:
        heat_city = {"city_id": city.city_id, "demand_kind": "SYNTHETIC" if city_kind == "SYNTHETIC" else "MODEL_ESTIMATE",
                     "candidate_kind": city_kind, "kind": city_kind}
        demand_ids = [cell.cell_id for cell in city.core_demand()]
        candidate_ids = [f.facility_id for f in facilities if f.type == "cooling_candidate"]
        st.subheader(controls.city_label)
        summary = city.population_summary("drive")
        snap = city.snap_summary("drive")
        columns = st.columns(4)
        if city_kind == "SYNTHETIC":
            st.info("Seçilen şehir SYNTHETIC test paketidir; gerçek yer veya gerçek sonuç değildir.")
        columns[0].metric("Core nüfus tahmini", _tr_int(summary['total_pop']), help="Nüfus model tahmini (SYNTHETIC pakette sentetik); olay anındaki gerçek nüfus değildir.")
        columns[1].metric("Drive ağına snap", _tr_int(snap['snapped_pop']))
        columns[2].metric("Snap limiti dışında", _tr_int(snap['too_far_pop']), help="Erişilemez sayılmadı; ağ düğümüne eşlenemedi.")
        columns[3].metric("Ağa eşlenemedi", _tr_int(snap['unmapped_pop']))
        st.caption(f"Şehir: {city.city_id} · {len(city.drive):,} drive düğümü · {len(city.walk):,} walk düğümü · {len(city.facilities)} OSM tesis/adayı · {city_status['official_count']} resmi iklim merkezi · resmi/OSM dedup yarıçapı {city_status['dedup_radius_m']:g} m")
        st.caption("Paket retrospektif/planlama girdisidir: 2025 MODEL_ESTIMATE nüfus, OSM alım tarihindeki ağ, 2024 tarihli CEMS olay ürünü. Gerçek olay anındaki hizmet kaybı ölçümü değildir.")

    heat_tab, flood_tab, drought_tab, quake_tab, whatif_tab, sources_tab = st.tabs(
        ["Isı senaryosu", "Sel erişim planı", "Kuraklık ve su", "Deprem", "Ne Olursa? (Stres Testi)", "Kaynaklar ve sınırlar"])
    forecast = load_heat_fixture()
    if controls.weather_mode == "Kaydedilmiş tahmin · FORECAST":
        forecast = load_recorded_forecast(FORECAST_PATH)
    elif controls.weather_mode == "Kaydedilmiş 2025 yaz arşivi · FORECAST":
        forecast = load_recorded_forecast(ARCHIVE_PATH)
    elif controls.weather_mode != "Offline demo · SYNTHETIC":
        try:
            if controls.weather_mode.startswith("Canlı"):
                forecast = fetch_forecast(*config_center(mode), days=7)
            else:
                forecast = fetch_historical_forecast(*config_center(mode), "2025-07-01", "2025-07-07")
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
                         width="stretch", hide_index=True)
        st.caption("Ağırlık gerçek kişi sayısı, sağlık riski veya tahmin doğruluğu değildir. Şehir çapında tek hava girdisi tüm hücrelere eşit uygulanır.")
        heat_result = None
        heat_threshold_min = FIXTURE_THRESHOLD_MIN if mode == "fixture" else controls.walk_threshold_min
        if scenario is not None and scenario["candidate_facility_ids"]:
            try:
                heat_result = plan(heat_plan_city(mode), scenario, controls.budget_units,
                                   heat_threshold_min * 60, method="greedy", seed=controls.seed)
            except Exception as error:
                st.error(f"Isı planı hesaplanamadı: {error}")
        if heat_result is None:
            render_access_comparison(st, "Sıcaklık · P1", controls.drive_threshold_min,
                                     heat_threshold_min, controls.budget_units)
        else:
            render_access_comparison(
                st, "Sıcaklık · P1", controls.drive_threshold_min, heat_threshold_min, controls.budget_units,
                values=(heat_result["before"]["accessible_pop_est"],
                        heat_result["before"]["weighted_accessible_pop_est"],
                        heat_result["after"]["weighted_accessible_pop_est"]),
                spent_units=heat_result["spent_units"])
            st.info("Ağırlıklı kapsama boyutsuz öncelik birimidir, kişi sayısı değildir. "
                    "Kişi olarak gösterilen yalnız mevcut merkezlere yürüme eşiğinde erişen tahmini nüfustur.")
            render_results(heat_result, st)

    with flood_tab:
        options = flood_scenario_options(mode)
        if mode == "fixture":
            st.info("Sel planı SYNTHETIC tiny_city fixture üzerinde çalışıyor; gerçek şehir sonucu değildir. "
                    f"Fixture sözleşme eşiği {FIXTURE_THRESHOLD_MIN} dakikadır.")
        threshold_min = FIXTURE_THRESHOLD_MIN if mode == "fixture" else controls.drive_threshold_min
        if not options:
            st.warning("Sel senaryosu bulunamadı. `python scripts/build_city.py --city configs/valencia_south.yaml` çalıştırın.")
            render_access_comparison(st, "Sel · P0", threshold_min,
                                     controls.walk_threshold_min, controls.budget_units)
        else:
            names = list(options)
            default = next((i for i, name in enumerate(names) if name.endswith("_medium")), 0)
            scenario_name = st.selectbox("Sel senaryosu (SCENARIO)", names, index=default)
            try:
                with st.spinner("Plan hesaplanıyor (gerçek optimizer; şehir paketinde ~15–60 sn)…"):
                    flood_result = cached_flood_plan(mode, str(options[scenario_name]), controls.budget_units,
                                                     threshold_min, controls.seed)
            except Exception as error:
                st.error(f"Sel planı hesaplanamadı: {error}")
                flood_result = None
            if flood_result is None:
                render_access_comparison(st, "Sel · P0", threshold_min,
                                         controls.walk_threshold_min, controls.budget_units)
            else:
                render_access_comparison(
                    st, "Sel · P0", threshold_min, controls.walk_threshold_min, controls.budget_units,
                    values=(flood_result["before"]["accessible_pop_est"],
                            flood_result["disrupted"]["accessible_pop_est"],
                            flood_result["after"]["accessible_pop_est"]),
                    spent_units=flood_result["spent_units"])
                render_results(flood_result, st)
                if flood_result.get("steps"):
                    st.subheader("Onarım yol haritası (seçim sırası)")
                    st.dataframe([{"Sıra": s["order"], "Müdahale": s["label"], "Tür": s["type"],
                                   "Maliyet": s["cost_units"], "Ek erişim (kişi, senaryo)": round(s["gain_pop_est"]),
                                   "Kümülatif (kişi)": round(s["cumulative_pop_est"])}
                                  for s in flood_result["steps"]], hide_index=True, width="stretch")
                try:
                    st.pydeck_chart(flood_map(mode, str(options[scenario_name]), flood_result))
                    st.caption("Harita: mavi sel alanı (varsa), turuncu yavaş / kırmızı kapalı yol, yeşil plan "
                               "müdahalesi, beyaz nokta hastane. © OpenStreetMap contributors (ODbL).")
                except Exception as error:
                    st.warning(f"Harita çizilemedi: {error}")
        render_layer_legend(st, city_status["official_count"] if city_status else None,
                            city_connected=city is not None)
    with drought_tab:
        try:
            render_drought_tab(st, mode, controls)
        except Exception as error:
            st.error(f"Kuraklık sekmesi hesaplanamadı: {error}")
    with quake_tab:
        try:
            render_quake_tab(st, mode, controls)
        except Exception as error:
            st.error(f"Deprem sekmesi hesaplanamadı: {error}")
    with whatif_tab:
        try:
            render_whatif_tab(st, mode, controls)
        except Exception as error:
            st.error(f"Stres testi sekmesi hesaplanamadı: {error}")
    with sources_tab:
        st.write("Hava: Open-Meteo Forecast / Historical Forecast · Weather data by Open-Meteo.com, CC BY 4.0; ücretsiz API ticari olmayan kullanım içindir.")
        if city is not None and Path(mode).name != CITY_CONFIG_PATH.name:
            st.write(f"Şehir paketi: {city.city_id} ({city_kind}). Kaynaklar paketin manifest.json dosyasındadır; "
                     "OSM verisi © OpenStreetMap contributors, ODbL.")
        elif city is not None:
            st.write("Nüfus: WorldPop Spain 2025, MODEL_ESTIMATE. Yol ve OSM tesisleri: OSM snapshot alım zamanında, © OpenStreetMap contributors, ODbL.")
            st.write("Sel: Copernicus EMS EMSR773 AOI03 Horta Sud GRA v2, 29 Ekim 2024 olay ürünü. Yol kesişimi otomatik gerçek kapanma kanıtı değildir.")
            st.write("Resmi serinleme merkezi: Generalitat Valenciana iklim alanları kataloğu; availability unknown, kapasite bilinmiyor.")
        else:
            st.write("Seçili şehir paketi yok; sentetik demo verileri gerçek şehir metriği değildir.")
        render_layer_legend(st, city_status["official_count"] if city_status else None,
                            city_connected=city is not None)


if __name__ == "__main__":
    main()
