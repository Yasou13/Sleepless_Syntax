"""Prepare and score a GloFAS-discharge TimesFM + ERA5 covariate handoff."""
from __future__ import annotations

import calendar
import math
from collections import defaultdict
from datetime import date
from statistics import fmean
from typing import Any

from resilience.forecast import (ClimatologyForecaster, ForecastError, HoltWintersForecaster,
                                 SeasonalNaiveForecaster, TimesFMUnavailable, backtest)
from resilience.forecast.covariates import TimesFMCovariateForecaster

XREG_FIELDS = ("precipitation_mm", "et0_fao_mm")


def complete_monthly_climate(era5: dict[str, Any], flow: dict[str, Any]) -> list[dict[str, Any]]:
    """Join complete ERA5 months with monthly-mean GloFAS discharge, no gap filling."""
    covariates = {r["month"]: r for r in era5.get("monthly_covariates", [])
                  if r.get("days") == calendar.monthrange(int(r["month"][:4]), int(r["month"][5:7]))[1]
                  and all(isinstance(r.get(k), (int, float)) and math.isfinite(r[k]) for k in XREG_FIELDS)}
    grouped: dict[str, list[float]] = defaultdict(list)
    for row in flow.get("rows", []):
        raw = row.get("river_discharge_m3s")
        if isinstance(raw, (int, float)) and math.isfinite(raw) and raw >= 0:
            grouped[row["date"][:7]].append(float(raw))
    joined = []
    for month in sorted(set(covariates) & set(grouped)):
        expected = calendar.monthrange(int(month[:4]), int(month[5:7]))[1]
        if len(grouped[month]) != expected:
            continue
        c = covariates[month]
        joined.append({"month": month, "river_discharge_m3s_mean": round(fmean(grouped[month]), 4),
                       **{field: float(c[field]) for field in XREG_FIELDS}})
    if len(joined) < 60:
        raise ForecastError(f"need at least 60 aligned complete months; found {len(joined)}")
    return joined


def next_months(last_month: str, horizon: int) -> list[str]:
    year, month = map(int, last_month.split("-"))
    out = []
    for _ in range(horizon):
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
        out.append(f"{year:04d}-{month:02d}")
    return out


def seasonal_covariate_estimate(history: list[dict[str, Any]], future_months: list[str]) -> list[dict[str, Any]]:
    """Estimate future covariates from same-calendar-month training history only."""
    by_calendar_month: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for row in history:
        calendar_month = row["month"][5:7]
        for field in XREG_FIELDS:
            by_calendar_month[calendar_month][field].append(float(row[field]))
    result = []
    for month in future_months:
        calendar_month = month[5:7]
        values = {}
        for field in XREG_FIELDS:
            sample = by_calendar_month[calendar_month][field]
            if not sample:
                raise ForecastError(f"no historical covariates for calendar month {calendar_month}")
            values[field] = round(fmean(sample), 4)
        result.append({"month": month, **values})
    return result


def _clamp_nonnegative(values: list[float]) -> list[float]:
    return [max(0.0, float(x)) for x in values]


class _NonnegativeForecaster:
    """Apply the same physical lower bound to every candidate in the comparison."""

    def __init__(self, inner):
        self.inner = inner
        self.name = inner.name
        self.version = inner.version

    def predict(self, values, horizon, freq, quantiles):
        point, bands = self.inner.predict(values, horizon, freq, quantiles)
        return _clamp_nonnegative(point), {q: _clamp_nonnegative(v) for q, v in bands.items()}


def covariate_backtest(rows: list[dict[str, Any]], model: TimesFMCovariateForecaster,
                       *, holdout: int = 36, horizon: int = 3) -> dict[str, Any]:
    """Rolling origin test; future xregs are seasonal means computed at each origin."""
    if holdout < 1 or len(rows) - holdout < 60:
        raise ForecastError("aligned series is too short for the requested covariate backtest")
    errors, smape, origins = [], [], 0
    y = [r["river_discharge_m3s_mean"] for r in rows]
    for origin in range(len(rows) - holdout, len(rows) - horizon + 1):
        history = rows[:origin]
        future = seasonal_covariate_estimate(history, next_months(history[-1]["month"], horizon))
        covars = {field: [r[field] for r in history] + [r[field] for r in future] for field in XREG_FIELDS}
        point, _ = model.predict_with_covariates(y[:origin], covars, horizon, (0.5,))
        point = _clamp_nonnegative(point)
        origins += 1
        for lead, predicted in enumerate(point):
            actual = y[origin + lead]
            errors.append(abs(actual - predicted))
            denominator = abs(actual) + abs(predicted)
            smape.append(0.0 if denominator == 0 else 200 * abs(actual - predicted) / denominator)
    return {"model": f"{model.name}+xreg", "model_version": model.version, "origins": origins,
            "holdout": holdout, "horizon": horizon, "freq": "M", "mae": round(fmean(errors), 4),
            "smape_pct": round(fmean(smape), 4), "future_covariate_method": "training-window calendar-month mean",
            "covariates": list(XREG_FIELDS), "postprocessing": "negative flow forecasts clipped to 0 m3/s"}


def build_climate_handoff(era5: dict[str, Any], flow: dict[str, Any], *, horizon: int = 12,
                          holdout: int = 36, model: TimesFMCovariateForecaster | None = None) -> dict[str, Any]:
    """Build training handoff, fair univariate comparisons, xreg hindcast and forecast."""
    rows = complete_monthly_climate(era5, flow)
    target = [(r["month"], r["river_discharge_m3s_mean"]) for r in rows]
    model = model or TimesFMCovariateForecaster()
    summary: dict[str, Any] = {
        "kind": "MODEL_ESTIMATE", "readiness": "MISSING", "city_id": flow["requested_point"]["name"],
        "target": "monthly mean GloFAS simulated river discharge", "target_units": "m3/s",
        "source_kinds": ["MODEL_ESTIMATE"], "history_period": [rows[0]["month"], rows[-1]["month"]],
        "history_count": len(rows), "covariates": list(XREG_FIELDS), "covariate_units": {
            "precipitation_mm": "mm/month sum", "et0_fao_mm": "mm/month sum"},
        "future_covariate_kind": "SCENARIO",
        "future_covariate_method": "same-calendar-month mean from training history (also recomputed per backtest origin)",
        "input_rows": rows,
        "limitations": ["Target discharge and covariates are model estimates, not gauge observations.",
                        "GloFAS nearest-cell river identity must be validated before interpreting this as a named river forecast.",
                        "Future rainfall and ET0 are seasonal-climatology scenario inputs, not weather forecasts.",
                        "This estimates basin-flow conditions; it does not estimate city water supply or outage."]}
    baselines = [ClimatologyForecaster(), SeasonalNaiveForecaster(), HoltWintersForecaster()]
    baseline_rows = []
    for forecaster in baselines:
        try:
            baseline_rows.append(backtest(target, _NonnegativeForecaster(forecaster),
                                          holdout=holdout, horizon=3, freq="M"))
        except ForecastError as exc:
            baseline_rows.append({"model": forecaster.name, "unavailable": str(exc)})
    summary["baseline_backtest"] = {"rows": baseline_rows, "holdout": holdout, "horizon": 3,
                                    "origins": "rolling; same complete monthly target series"}
    try:
        univariate = backtest(target, _NonnegativeForecaster(model), holdout=holdout, horizon=3, freq="M")
        cov_bt = covariate_backtest(rows, model, holdout=holdout, horizon=3)
        future_month_list = next_months(rows[-1]["month"], horizon)
        future = seasonal_covariate_estimate(rows, future_month_list)
        covars = {field: [r[field] for r in rows] + [r[field] for r in future] for field in XREG_FIELDS}
        point, quantiles = model.predict_with_covariates(
            [r["river_discharge_m3s_mean"] for r in rows], covars, horizon)
        point = _clamp_nonnegative(point)
        quantiles = {key: _clamp_nonnegative(values) for key, values in quantiles.items()}
        summary.update({
            "readiness": "READY", "kind": "FORECAST", "source_kinds": ["MODEL_ESTIMATE", "SCENARIO", "FORECAST"],
            "model": model.name, "model_version": model.version, "timesfm_ran": True,
            "univariate_backtest": univariate, "covariate_backtest": cov_bt,
            "forecast": {"kind": "FORECAST", "model": f"{model.name}+xreg", "model_version": model.version,
                         "timesfm_ran": True, "freq": "M", "horizon": horizon,
                         "dates": future_month_list, "point": point,
                         "quantiles": {f"{q:g}": values for q, values in quantiles.items()},
                         "covariates": list(XREG_FIELDS), "future_covariates_kind": "SCENARIO",
                         "postprocessing": "negative flow forecasts and quantiles clipped to 0 m3/s"},
            "future_covariate_rows": future,
        })
        score_rows = [r for r in baseline_rows + [univariate, cov_bt] if isinstance(r.get("mae"), (int, float))]
        summary["model_comparison"] = {"metric": "MAE m3/s, 36-month rolling holdout, 3-month lead",
                                       "rows": sorted(score_rows, key=lambda row: (row["mae"], row["model"])),
                                       "best_by_mae": min(score_rows, key=lambda row: (row["mae"], row["model"]))["model"]}
    except TimesFMUnavailable as exc:
        summary["model_status"] = {"status": "unavailable", "reason": str(exc),
                                   "required": "Python with compatible PyTorch plus timesfm[xreg,torch] and the 2.5 checkpoint"}
    return summary
