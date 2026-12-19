import calendar
import sys
from types import SimpleNamespace
from datetime import date

import numpy as np
import pytest

from resilience.forecast import ForecastError
from resilience.forecast.climate_handoff import (build_climate_handoff, complete_monthly_climate,
                                                 seasonal_covariate_estimate)
from resilience.forecast.covariates import TimesFMCovariateForecaster


class MockTimesFM25:
    def __init__(self):
        self.xreg_calls = []

    def forecast(self, horizon, inputs):
        point = np.full((1, horizon), float(inputs[0][-1]))
        q = np.tile(np.arange(10, dtype=float), (1, horizon, 1))
        return point, q

    def forecast_with_covariates(self, inputs, dynamic_numerical_covariates, xreg_mode):
        history_len = len(inputs[0])
        horizon = len(next(iter(dynamic_numerical_covariates.values()))[0]) - history_len
        self.xreg_calls.append((history_len, horizon, xreg_mode))
        point = np.full((1, horizon), float(inputs[0][-1]))
        q = np.tile(np.arange(10, dtype=float), (1, horizon, 1))
        return point, q


def test_timesfm_loader_enables_backcast_for_xreg(monkeypatch):
    config = {}

    class FakeModel:
        def compile(self, forecast_config):
            self.forecast_config = forecast_config

        def forecast_with_covariates(self, **kwargs):
            pass

    model = FakeModel()
    fake_timesfm = SimpleNamespace(
        TimesFM_2p5_200M_torch=SimpleNamespace(
            from_pretrained=lambda checkpoint: model),
        ForecastConfig=lambda **kwargs: config.update(kwargs) or kwargs,
    )
    monkeypatch.setitem(sys.modules, "timesfm", fake_timesfm)

    assert TimesFMCovariateForecaster()._load() is model
    assert config["return_backcast"] is True

def test_timesfm_covariate_adapter_validates_context_plus_horizon_and_maps_deciles():
    fake = MockTimesFM25()
    adapter = TimesFMCovariateForecaster(model=fake)
    point, quantiles = adapter.predict_with_covariates(
        [3, 4, 5], {"rain": [1, 2, 3, 4, 5], "et0": [6, 7, 8, 9, 10]}, 2)
    assert point == [5.0, 5.0]
    assert quantiles[0.1] == [1.0, 1.0]
    assert quantiles[0.9] == [9.0, 9.0]
    assert fake.xreg_calls == [(3, 2, "timesfm + xreg")]
    with pytest.raises(ForecastError, match="expected 5"):
        adapter.predict_with_covariates([3, 4, 5], {"rain": [1, 2, 3]}, 2)


def _climate_inputs(month_count=72):
    monthly, flow = [], []
    year, month = 2009, 1
    for i in range(month_count):
        key = f"{year:04d}-{month:02d}"
        days = calendar.monthrange(year, month)[1]
        monthly.append({"month": key, "days": days,
                        "precipitation_mm": float(month), "et0_fao_mm": float(year - 2008)})
        flow.extend({"date": f"{key}-{day:02d}", "river_discharge_m3s": float(month)}
                    for day in range(1, days + 1))
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return ({"monthly_covariates": monthly, "kind": "MODEL_ESTIMATE"},
            {"rows": flow, "kind": "MODEL_ESTIMATE", "requested_point": {"name": "fixture basin"}})


def test_monthly_alignment_drops_incomplete_month_and_estimates_future_from_history():
    era5, flow = _climate_inputs(72)
    partial_month = "2015-01"
    era5["monthly_covariates"].append({"month": partial_month, "days": 5,
                                       "precipitation_mm": 999, "et0_fao_mm": 999})
    flow["rows"].extend({"date": f"{partial_month}-{day:02d}", "river_discharge_m3s": 999}
                        for day in range(1, 6))
    rows = complete_monthly_climate(era5, flow)
    assert len(rows) == 72
    assert rows[-1]["month"] == "2014-12"
    future = seasonal_covariate_estimate(rows, ["2015-01"])
    assert future[0]["precipitation_mm"] == 1
    assert future[0]["et0_fao_mm"] == 3.5


def test_complete_climate_handoff_runs_covariate_backtest_and_forecast():
    era5, flow = _climate_inputs()
    fake = MockTimesFM25()
    result = build_climate_handoff(era5, flow, horizon=2, holdout=12,
                                   model=TimesFMCovariateForecaster(model=fake))
    assert result["readiness"] == "READY"
    assert result["forecast"]["model"] == "timesfm_2.5+xreg"
    assert result["forecast"]["dates"] == ["2015-01", "2015-02"]
    assert result["forecast"]["future_covariates_kind"] == "SCENARIO"
    assert result["covariate_backtest"]["origins"] == 10
    assert fake.xreg_calls[-1] == (72, 2, "timesfm + xreg")
