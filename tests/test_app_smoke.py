from pathlib import Path
import json
from types import SimpleNamespace
from uuid import uuid4

from app import load_climate_facilities, load_heat_fixture, load_recorded_forecast
from resilience.ui.controls import select_scenario_day
from streamlit.testing.v1 import AppTest


def test_app_loads_explicit_offline_fixture():
    forecast = load_heat_fixture()
    assert forecast["kind"] == "SYNTHETIC"
    assert len(forecast["daily"]) == 7


def test_app_loads_official_climate_catalogue_export():
    facilities = load_climate_facilities()
    assert facilities is not None
    assert facilities["metadata"]["kind"] == "OBSERVED"
    assert facilities["metadata"]["record_count"] == 1
    assert facilities["features"][0]["properties"]["availability"] == "unknown"


def test_empty_forecast_shows_warning_and_has_no_scenario_day():
    warnings = []
    fake_ui = SimpleNamespace(warning=warnings.append)
    selected_date, selected = select_scenario_day(fake_ui, {"daily": []})
    assert selected_date == "unknown"
    assert selected["daily"] == []
    assert warnings


def test_dashboard_renders_from_recorded_snapshot_offline(monkeypatch):
    monkeypatch.setenv("RESILIENCE_DATA_MODE", "fixture")  # offline + hızlı; yerelde València paketi olsa bile
    app_path = Path(__file__).resolve().parents[1] / "app.py"
    result = AppTest.from_file(str(app_path), default_timeout=60).run()
    assert not result.exception
    metrics = {metric.label: metric.value for metric in result.metric}
    assert "Seçili gün maksimumu" in metrics
    assert "Mevcut merkezlerle erişim" in metrics
    # Sel sekmesi gerçek plan() sonucunu okur (tiny_city: 250 -> 170 -> 250), unknown değil
    assert metrics["Önce · hastaneye araç erişimi"] == "250 kişi"
    assert metrics["Sel senaryosu sonrası"] == "170 kişi"
    assert metrics["Bütçe planı sonrası"] == "250 kişi"
    # Faz 2: ısı sekmesi gerçek plan() (heat) sonucunu okur; unknown kalmaz
    assert metrics["Mevcut merkezlerle erişim"].endswith("kişi")
    assert metrics["Aday planı sonrası ağırlıklı kapsama"].endswith("birim")
    assert not any(value == "unknown" for value in metrics.values())
    # Kuraklık ve deprem sekmeleri SYNTHETIC grid şehirde gerçek hesapla
    assert metrics["Güncel baraj doluluğu"].startswith("%")
    assert metrics["Plan sonrası erişen"].endswith("kişi")
    assert metrics["Sağlam plan sonrası (ortalama)"].endswith("kişi")
    assert not result.error, [e.value for e in result.error]


def test_dashboard_budget_change_recomputes_plan(monkeypatch):
    monkeypatch.setenv("RESILIENCE_DATA_MODE", "fixture")
    app_path = Path(__file__).resolve().parents[1] / "app.py"
    app = AppTest.from_file(str(app_path), default_timeout=60).run()
    budget = next(s for s in app.slider if s.label.startswith("Müdahale bütçesi"))
    budget.set_value(0).run()
    assert not app.exception
    metrics = {metric.label: metric.value for metric in app.metric}
    assert metrics["Bütçe planı sonrası"] == "170 kişi"  # bütçe 0 -> müdahale yok


def test_stale_saved_forecast_is_flagged_but_archive_is_not_stale():
    test_dir = Path(__file__).resolve().parent
    old_path = test_dir / f"forecast-test-{uuid4().hex}.json"
    archive_path = test_dir / f"forecast-test-{uuid4().hex}.json"
    try:
        old_path.write_text(json.dumps({"fetched_at": "2020-01-01T00:00:00+00:00", "kind": "FORECAST"}),
                            encoding="utf-8")
        old = load_recorded_forecast(old_path)
        assert old["stale"] is True

        archive_path.write_text(json.dumps({"fetched_at": "2020-01-01T00:00:00+00:00", "kind": "FORECAST",
                                            "product": "HISTORICAL_FORECAST"}), encoding="utf-8")
        archive = load_recorded_forecast(archive_path)
        assert archive["stale"] is False
    finally:
        old_path.unlink(missing_ok=True)
        archive_path.unlink(missing_ok=True)
