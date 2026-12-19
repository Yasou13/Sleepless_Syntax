"""Time-series forecasting for slow hazards (drought, water): one interface,
TimesFM plus two explainable baselines, and a rolling-origin backtest.

    forecast_series(series, horizon, freq="M", quantiles=(0.1, 0.5, 0.9), forecaster=None)
        -> {"point": [...], "quantiles": {"0.1": [...], ...}, "dates": [...],
            "model": ..., "model_version": ..., "kind": "FORECAST", "timesfm_ran": bool}

``series`` is a list of ``(date, value)`` pairs (``date`` or ``YYYY-MM[-DD]``
strings) with a regular step. Forecasts are model outputs, never observations.
"""
from __future__ import annotations

import math
from datetime import date, timedelta
from statistics import fmean
from typing import Any, Protocol, Sequence

PERIOD = {"M": 12, "W": 52, "D": 7}
DEFAULT_QUANTILES = (0.1, 0.5, 0.9)


class ForecastError(ValueError):
    """Input series or forecaster cannot produce a forecast."""


class Forecaster(Protocol):
    name: str
    version: str

    def predict(self, values: Sequence[float], horizon: int, freq: str,
                quantiles: Sequence[float]) -> tuple[list[float], dict[float, list[float]]]:
        ...


def _quantile(values: Sequence[float], q: float) -> float:
    ordered = sorted(values)
    if not ordered:
        raise ForecastError("empty sample")
    pos = q * (len(ordered) - 1)
    lo, hi = math.floor(pos), math.ceil(pos)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (pos - lo)


class ClimatologyForecaster:
    """Long-term mean of the same seasonal position (calendar month for M)."""

    name, version = "climatology", "1"

    def predict(self, values, horizon, freq, quantiles):
        period = PERIOD[freq]
        n = len(values)
        point, qs = [], {q: [] for q in quantiles}
        for step in range(1, horizon + 1):
            same = [values[i] for i in range((n + step - 1) % period, n, period)]
            if not same:
                raise ForecastError("series shorter than one seasonal period")
            point.append(fmean(same))
            for q in quantiles:
                qs[q].append(_quantile(same, q))
        return point, qs


class SeasonalNaiveForecaster:
    """Last observed value of the same seasonal position; spread from the
    empirical distribution of one-period changes."""

    name, version = "seasonal_naive", "1"

    def predict(self, values, horizon, freq, quantiles):
        period = PERIOD[freq]
        n = len(values)
        if n < period + 1:
            raise ForecastError("series shorter than one seasonal period + 1")
        changes = [values[i] - values[i - period] for i in range(period, n)]
        point, qs = [], {q: [] for q in quantiles}
        for step in range(1, horizon + 1):
            base = values[n - period + (step - 1) % period]
            point.append(base)
            for q in quantiles:
                qs[q].append(base + _quantile(changes, q) - _quantile(changes, 0.5))
        return point, qs


class PersistenceSeasonalForecaster:
    """Last value plus the historical mean change over the same lead and season
    (y_t + mean(y[i+h] - y[i]) for past i at the same seasonal position).
    Suited to persistent series such as reservoir fill; quantiles from the
    empirical distribution of those changes."""

    name, version = "persistence_seasonal", "1"

    def predict(self, values, horizon, freq, quantiles):
        period = PERIOD[freq]
        n = len(values)
        last = values[-1]
        point, qs = [], {q: [] for q in quantiles}
        for step in range(1, horizon + 1):
            changes = [values[i + step] - values[i] for i in range((n - 1) % period, n - step, period)]
            if len(changes) < 2:
                raise ForecastError("series too short for persistence_seasonal")
            point.append(last + fmean(changes))
            for q in quantiles:
                qs[q].append(last + _quantile(changes, q))
        return point, qs


class TimesFMUnavailable(ForecastError):
    """TimesFM package or checkpoint is not available in this environment."""


class TimesFMForecaster:
    """Google TimesFM adapter (default: TimesFM 3.0, ``timesfm`` PyPI package).

    Uses the documented ``timesfm3.TimesFM3Evaluator(ModelConfig(...)).predict_batch``
    API, which returns a median forecast and 9 deciles (0.1..0.9). A ``model``
    object with the same ``predict_batch`` method can be injected (tests use a mock).
    TimesFM 3.0 weights are under a non-commercial licence; 2.5 weights are Apache-2.0.
    """

    name = "timesfm"
    DECILES = tuple(round(0.1 * i, 1) for i in range(1, 10))

    def __init__(self, checkpoint: str = "google/timesfm-3.0-pytorch", device: str = "cpu", model: Any = None):
        self.checkpoint = checkpoint
        self.version = checkpoint
        self.device = device
        self._model = model

    def _load(self):
        if self._model is not None:
            return self._model
        try:
            from timesfm3 import ModelConfig, TimesFM3Evaluator  # type: ignore[import-not-found]
        except ImportError as exc:
            raise TimesFMUnavailable(
                "TimesFM kurulu değil (pip install 'timesfm[torch]'); bkz. docs/TIMESFM.md") from exc
        try:
            self._model = TimesFM3Evaluator(ModelConfig(checkpoint_path=self.checkpoint,
                                                        per_core_batch_size=1, device=self.device))
        except Exception as exc:  # checkpoint download / device errors
            raise TimesFMUnavailable(f"TimesFM checkpoint yüklenemedi ({self.checkpoint}): {exc}") from exc
        return self._model

    def predict(self, values, horizon, freq, quantiles):
        import numpy as np

        model = self._load()
        output = list(model.predict_batch([np.asarray(values, dtype=np.float32)], horizon=horizon,
                                          return_quantiles=True, use_symmetric_averaging=False))[0]
        forecast = [float(x) for x in output.forecast][:horizon]
        deciles = output.quantiles
        qs = {}
        for q in quantiles:
            if round(q, 1) not in self.DECILES:
                raise ForecastError(f"TimesFM yalnız 0.1..0.9 desillerini verir: {q}")
            idx = self.DECILES.index(round(q, 1))
            qs[q] = [float(row[idx]) for row in deciles][:horizon]
        return forecast, qs


# --------------------------------------------------------------------------- #
# Dates
# --------------------------------------------------------------------------- #
def _parse_date(value: Any) -> date:
    if isinstance(value, date):
        return value
    text = str(value)
    if len(text) == 7:
        text += "-01"
    return date.fromisoformat(text[:10])


def _next_dates(last: date, horizon: int, freq: str) -> list[str]:
    out = []
    current = last
    for _ in range(horizon):
        if freq == "M":
            year, month = (current.year + current.month // 12, current.month % 12 + 1)
            current = date(year, month, 1)
            out.append(current.strftime("%Y-%m"))
        else:
            current = current + timedelta(days=7 if freq == "W" else 1)
            out.append(current.isoformat())
    return out


def _clean_series(series: Sequence[tuple[Any, Any]]) -> tuple[list[date], list[float]]:
    pairs = sorted((_parse_date(d), v) for d, v in series)
    values = []
    for d, v in pairs:
        if v is None or not isinstance(v, (int, float)) or not math.isfinite(v):
            raise ForecastError(f"missing or non-finite value at {d}")
        values.append(float(v))
    if len({d for d, _ in pairs}) != len(pairs):
        raise ForecastError("duplicate dates in series")
    return [d for d, _ in pairs], values


def forecast_series(series, horizon: int, freq: str = "M", quantiles=DEFAULT_QUANTILES,
                    forecaster: Forecaster | None = None, *, clip_min: float | None = None,
                    clip_max: float | None = None) -> dict[str, Any]:
    """Forecast ``horizon`` steps ahead with one forecaster (default: climatology)."""
    if freq not in PERIOD:
        raise ForecastError(f"freq must be one of {sorted(PERIOD)}")
    if horizon < 1:
        raise ForecastError("horizon must be >= 1")
    dates, values = _clean_series(series)
    forecaster = forecaster or ClimatologyForecaster()
    point, qs = forecaster.predict(values, horizon, freq, tuple(quantiles))

    def clip(x: float) -> float:
        if clip_min is not None:
            x = max(clip_min, x)
        if clip_max is not None:
            x = min(clip_max, x)
        return round(x, 4)

    return {
        "kind": "FORECAST", "model": forecaster.name, "model_version": forecaster.version,
        "timesfm_ran": forecaster.name == "timesfm", "freq": freq, "horizon": horizon,
        "history_start": dates[0].isoformat(), "history_end": dates[-1].isoformat(),
        "history_length": len(values),
        "dates": _next_dates(dates[-1], horizon, freq),
        "point": [clip(x) for x in point],
        "quantiles": {f"{q:g}": [clip(x) for x in qs[q]] for q in quantiles},
    }


# --------------------------------------------------------------------------- #
# Backtest
# --------------------------------------------------------------------------- #
def backtest(series, forecaster: Forecaster, holdout: int = 36, horizon: int = 3, freq: str = "M",
             threshold: float | None = None) -> dict[str, Any]:
    """Rolling-origin backtest over the last ``holdout`` steps.

    For each origin the forecaster sees only earlier values. Reports MAE, sMAPE
    and, when ``threshold`` is given, detection of "value below threshold"
    events at every lead: hit rate = hits / events, false alarm ratio =
    false alarms / predicted events (None when the denominator is 0).
    """
    _, values = _clean_series(series)
    n = len(values)
    if holdout < 1 or n - holdout < PERIOD[freq] + 1:
        raise ForecastError("series too short for this holdout")
    errors, smape = [], []
    hits = misses = false_alarms = 0
    origins = 0
    for origin in range(n - holdout, n - horizon + 1):
        point, _ = forecaster.predict(values[:origin], horizon, freq, (0.5,))
        origins += 1
        for lead in range(horizon):
            actual, pred = values[origin + lead], point[lead]
            errors.append(abs(actual - pred))
            denom = abs(actual) + abs(pred)
            smape.append(0.0 if denom == 0 else 200 * abs(actual - pred) / denom)
            if threshold is not None:
                event, predicted = actual < threshold, pred < threshold
                hits += event and predicted
                misses += event and not predicted
                false_alarms += predicted and not event
    events = hits + misses
    predicted_events = hits + false_alarms
    return {
        "model": forecaster.name, "model_version": forecaster.version, "origins": origins,
        "holdout": holdout, "horizon": horizon, "freq": freq,
        "mae": round(fmean(errors), 4), "smape_pct": round(fmean(smape), 4),
        "threshold": threshold, "events": events if threshold is not None else None,
        "hit_rate": round(hits / events, 4) if threshold is not None and events else None,
        "false_alarm_ratio": (round(false_alarms / predicted_events, 4)
                              if threshold is not None and predicted_events else None),
    }


def compare_forecasters(series, forecasters: Sequence[Forecaster], **kwargs: Any) -> dict[str, Any]:
    """Backtest table for several forecasters; unavailable ones are listed, not faked."""
    rows, unavailable = [], []
    for forecaster in forecasters:
        try:
            rows.append(backtest(series, forecaster, **kwargs))
        except TimesFMUnavailable as exc:
            unavailable.append({"model": forecaster.name, "reason": str(exc)})
    best = min(rows, key=lambda r: (r["mae"], r["model"]))["model"] if rows else None
    timesfm_row = next((r for r in rows if r["model"] == "timesfm"), None)
    if timesfm_row is None:
        verdict = "TimesFM bu ortamda çalıştırılmadı; tablo yalnız baseline yöntemleri içerir."
    elif best == "timesfm":
        verdict = "TimesFM bu seride en düşük MAE'yi verdi."
    else:
        verdict = f"TimesFM baseline'ı geçemedi; en düşük MAE: {best}."
    return {"kind": "FORECAST", "rows": rows, "unavailable": unavailable, "best_by_mae": best,
            "verdict": verdict, "settings": kwargs}


def available_forecasters(use_timesfm: bool = True) -> list[Forecaster]:
    out: list[Forecaster] = []
    if use_timesfm:
        out.append(TimesFMForecaster())
    out += [ClimatologyForecaster(), SeasonalNaiveForecaster(), PersistenceSeasonalForecaster()]
    return out


def forecaster_by_name(name: str) -> Forecaster:
    return {f.name: f for f in available_forecasters(True)}[name]


def best_available_forecast(series, horizon: int, freq: str = "M", quantiles=DEFAULT_QUANTILES,
                            *, use_timesfm: bool = True, prefer: str | None = None, **clip: Any) -> dict[str, Any]:
    """TimesFM if it runs (or ``prefer``, e.g. the best model of a backtest),
    else the next available model; the output says which one ran."""
    notes = []
    candidates = available_forecasters(use_timesfm)
    if prefer is not None:
        candidates.sort(key=lambda f: f.name != prefer)
    for forecaster in candidates:
        try:
            result = forecast_series(series, horizon, freq, quantiles, forecaster, **clip)
        except TimesFMUnavailable as exc:
            notes.append(f"TimesFM çalıştırılmadı: {exc}")
            continue
        result["notes"] = notes
        return result
    raise ForecastError("no forecaster produced a result")
