"""Faz 3: forecast interface, TimesFM adapter (mock), backtest, rainfall clients."""
from __future__ import annotations

import json
import math
from pathlib import Path
from types import SimpleNamespace

import pytest

from resilience.forecast import (
    ClimatologyForecaster, ForecastError, SeasonalNaiveForecaster, TimesFMForecaster, TimesFMUnavailable,
    backtest, best_available_forecast, compare_forecasters, forecast_series,
)
from resilience.schema import dumps_strict
from resilience.sources.rainfall import (
    RainfallDataError, load_rainfall_csv, load_reservoir_levels, load_reservoirs, monthly_from_openmeteo,
)

ROOT = Path(__file__).resolve().parents[1]
INPUTS = ROOT / "data" / "fixtures" / "grid_city" / "inputs"


def seasonal_series(years=10):
    """SYNTHETIC monthly series: pure seasonal cycle + small trend."""
    out = []
    for i in range(years * 12):
        y, m = 2010 + i // 12, i % 12 + 1
        out.append((f"{y}-{m:02d}", 50 + 30 * math.cos(2 * math.pi * (m - 1) / 12) + 0.01 * i))
    return out


class MockTimesFM:
    """Same predict_batch interface as timesfm3.TimesFM3Evaluator."""

    def __init__(self):
        self.calls = 0

    def predict_batch(self, inputs, horizon, return_quantiles, use_symmetric_averaging):
        self.calls += 1
        last = float(inputs[0][-12])
        forecast = [last] * horizon
        quantiles = [[last - 5 + 1.25 * i for i in range(9)] for _ in range(horizon)]
        return iter([SimpleNamespace(forecast=forecast, quantiles=quantiles)])


def test_forecast_interface_shape():
    out = forecast_series(seasonal_series(), horizon=6, freq="M")
    assert out["kind"] == "FORECAST" and out["model"] == "climatology" and not out["timesfm_ran"]
    assert out["dates"][0] == "2020-01" and len(out["point"]) == 6
    assert set(out["quantiles"]) == {"0.1", "0.5", "0.9"}
    for lo, mid, hi in zip(out["quantiles"]["0.1"], out["quantiles"]["0.5"], out["quantiles"]["0.9"]):
        assert lo <= mid <= hi
    dumps_strict(out)


def test_seasonal_naive_repeats_last_cycle():
    series = seasonal_series(3)
    out = forecast_series(series, 12, forecaster=SeasonalNaiveForecaster())
    assert out["point"] == pytest.approx([round(v, 4) for _, v in series[-12:]])


def test_timesfm_adapter_with_mock_model():
    mock = MockTimesFM()
    out = forecast_series(seasonal_series(), 3, forecaster=TimesFMForecaster(model=mock))
    assert out["model"] == "timesfm" and out["timesfm_ran"] and mock.calls == 1
    assert out["quantiles"]["0.1"][0] < out["quantiles"]["0.9"][0]


def test_timesfm_unavailable_falls_back_and_is_labelled(monkeypatch):
    def boom(self):
        raise TimesFMUnavailable("not installed")
    monkeypatch.setattr(TimesFMForecaster, "_load", boom)
    out = best_available_forecast(seasonal_series(), 3)
    assert out["model"] == "climatology"
    assert any("TimesFM çalıştırılmadı" in note for note in out["notes"])
    table = compare_forecasters(seasonal_series(), [TimesFMForecaster(), ClimatologyForecaster()],
                                holdout=24, horizon=3)
    assert table["unavailable"][0]["model"] == "timesfm"
    assert "çalıştırılmadı" in table["verdict"]


def test_backtest_metrics_and_event_detection():
    series = seasonal_series()
    row = backtest(series, ClimatologyForecaster(), holdout=24, horizon=3, threshold=30)
    assert row["origins"] == 22 and row["mae"] < 1.0
    assert row["hit_rate"] is not None and 0 <= row["hit_rate"] <= 1
    naive = backtest(series, SeasonalNaiveForecaster(), holdout=24, horizon=3)
    assert naive["mae"] < 1.0
    with pytest.raises(ForecastError):
        backtest(series[:13], ClimatologyForecaster(), holdout=12)


def test_backtest_sees_only_past(monkeypatch):
    seen = []

    class Spy(ClimatologyForecaster):
        def predict(self, values, horizon, freq, quantiles):
            seen.append(len(values))
            return super().predict(values, horizon, freq, quantiles)
    backtest(seasonal_series(), Spy(), holdout=12, horizon=2)
    assert seen == list(range(108, 119))


def test_bad_series_rejected():
    with pytest.raises(ForecastError):
        forecast_series([("2020-01", 1.0), ("2020-01", 2.0)], 1)
    with pytest.raises(ForecastError):
        forecast_series([("2020-01", float("nan"))] + seasonal_series(2), 1)


def test_openmeteo_recorded_fixture_monthly():
    payload = json.loads((ROOT / "data" / "fixtures" / "openmeteo" / "archive_precip_sample.json").read_text())
    out = monthly_from_openmeteo(payload)
    assert out["kind"] == "MODEL_ESTIMATE"
    assert [r["month"] for r in out["rows"]] == ["2020-01"]
    assert out["incomplete_months_dropped"] == ["2020-02"]
    expected = sum(v for t, v in zip(payload["daily"]["time"], payload["daily"]["precipitation_sum"])
                   if t.startswith("2020-01") and v is not None)
    assert out["rows"][0]["precip_mm"] == pytest.approx(expected, abs=0.01)
    with pytest.raises(RainfallDataError):
        monthly_from_openmeteo({"daily": {}})


def test_grid_inputs_load_as_synthetic():
    rain = load_rainfall_csv(INPUTS / "rainfall_monthly.csv")
    assert rain["kind"] == "SYNTHETIC" and len(rain["rows"]) == 26 * 12
    levels = load_reservoir_levels(INPUTS / "reservoir_levels.csv", load_reservoirs(INPUTS / "reservoirs.csv"))
    assert levels["kind"] == "SYNTHETIC" and levels["total_capacity_hm3"] == 160.0
    assert all(0 <= r["fill_pct"] <= 100 for r in levels["rows"])


def test_holt_winters_and_noncommercial_flag(monkeypatch):
    from resilience.forecast import HoltWintersForecaster
    out = forecast_series(seasonal_series(), 6, forecaster=HoltWintersForecaster())
    assert out["model"] == "holt_winters_damped"
    truth = [v for _, v in seasonal_series(11)[-12:-6]]
    assert max(abs(a - b) for a, b in zip(out["point"], truth)) < 3
    monkeypatch.delenv("RESILIENCE_TIMESFM_ALLOW_NONCOMMERCIAL", raising=False)
    with pytest.raises(TimesFMUnavailable, match="ticari olmayan"):
        TimesFMForecaster()._load()
    with pytest.raises(TimesFMUnavailable):
        TimesFMForecaster(allow_noncommercial=True)._load()  # package not installed here
