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


def test_dashboard_renders_from_recorded_snapshot_offline():
    app_path = Path(__file__).resolve().parents[1] / "app.py"
    result = AppTest.from_file(str(app_path)).run()
    assert not result.exception
    labels = {metric.label for metric in result.metric}
    assert "Seçili gün maksimumu" in labels
    assert "Önce · hastaneye araç erişimi" in labels
    assert "Mevcut merkezlerle erişim" in labels
    assert any(metric.value == "unknown" for metric in result.metric)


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
