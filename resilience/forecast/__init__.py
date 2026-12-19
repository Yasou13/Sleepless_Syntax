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


class HoltWintersForecaster:
    """Additive Holt-Winters with damped trend (ETS(A,Ad,A)-like), smoothing
    parameters chosen by one-step in-sample SSE on a small fixed grid.
    Quantiles: empirical one-step residual quantiles widened by sqrt(h)."""

    name, version = "holt_winters_damped", "1"
    GRID = [(a, b, g) for a in (0.2, 0.4, 0.6) for b in (0.05, 0.15) for g in (0.1, 0.3)]
    PHI = 0.9

    def _fit(self, values, period, alpha, beta, gamma):
        level = fmean(values[:period])
        trend = (fmean(values[period:2 * period]) - level) / period if len(values) >= 2 * period else 0.0
        season = [values[i] - level for i in range(period)]
        sse, residuals = 0.0, []
        for t in range(period, len(values)):
            s_idx = t % period
            pred = level + self.PHI * trend + season[s_idx]
            err = values[t] - pred
            residuals.append(err)
            sse += err * err
            new_level = alpha * (values[t] - season[s_idx]) + (1 - alpha) * (level + self.PHI * trend)
            trend = beta * (new_level - level) + (1 - beta) * self.PHI * trend
            season[s_idx] = gamma * (values[t] - new_level) + (1 - gamma) * season[s_idx]
            level = new_level
        return sse, level, trend, season, residuals

    def predict(self, values, horizon, freq, quantiles):
        period = PERIOD[freq]
        n = len(values)
        if n < 2 * period + 2:
            raise ForecastError("series too short for holt_winters_damped")
        best = min((self._fit(values, period, *params) + (params,) for params in self.GRID),
                   key=lambda r: (r[0], r[5]))
        _, level, trend, season, residuals, _ = best
        point, qs = [], {q: [] for q in quantiles}
        damp = 0.0
        for step in range(1, horizon + 1):
            damp += self.PHI ** step
            value = level + damp * trend + season[(n - 1 + step) % period]
            point.append(value)
            for q in quantiles:
                qs[q].append(value + (_quantile(residuals, q) - _quantile(residuals, 0.5)) * math.sqrt(step))
        return point, qs


class TimesFMUnavailable(ForecastError):
    """TimesFM package or checkpoint is not available in this environment."""


class TimesFMForecaster:
    """Google TimesFM adapter (default: TimesFM 3.0, ``timesfm`` PyPI package).

    Uses the documented ``timesfm3.TimesFM3Evaluator(ModelConfig(...)).predict_batch``
    API, which returns a median forecast and 9 deciles (0.1..0.9). A ``model``
    object with the same ``predict_batch`` method can be injected (tests use a mock).
    TimesFM 3.0 weights are under a non-commercial licence, so they are used only
    with ``allow_noncommercial=True`` (config ``forecast.timesfm_allow_noncommercial``
    or env RESILIENCE_TIMESFM_ALLOW_NONCOMMERCIAL=1). 2.5 weights are Apache-2.0
    (checkpoint ``google/timesfm-2.5-200m-pytorch``; its API branch is NOT verified here).
    """

    name = "timesfm"
    DECILES = tuple(round(0.1 * i, 1) for i in range(1, 10))
    NONCOMMERCIAL = ("google/timesfm-3.0-pytorch",)

    def __init__(self, checkpoint: str = "google/timesfm-3.0-pytorch", device: str = "cpu", model: Any = None,
                 allow_noncommercial: bool | None = None):
        import os
        self.checkpoint = checkpoint
        self.version = checkpoint
        self.device = device
        self._model = model
        self.allow_noncommercial = (os.environ.get("RESILIENCE_TIMESFM_ALLOW_NONCOMMERCIAL") == "1"
                                    if allow_noncommercial is None else allow_noncommercial)

    def _load(self):
        if self._model is not None:
            return self._model
        if self.checkpoint in self.NONCOMMERCIAL and not self.allow_noncommercial:
            raise TimesFMUnavailable(
                f"{self.checkpoint} ağırlıkları ticari olmayan lisanslı; açmak için config "
                "forecast.timesfm_allow_noncommercial: true (veya RESILIENCE_TIMESFM_ALLOW_NONCOMMERCIAL=1) "
                "ya da Apache-2.0 lisanslı 2.5 checkpoint'i verin (docs/TIMESFM.md)")
        if "2.5" in self.checkpoint:
            return self._load_25()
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

    def _load_25(self):
        """TimesFM 2.5 (Apache-2.0) per the package's 2.5 documentation; not run in this environment."""
        try:
            import timesfm  # type: ignore[import-not-found]
            model = timesfm.TimesFM_2p5_200M_torch.from_pretrained(self.checkpoint)
            model.compile(timesfm.ForecastConfig(max_context=1024, max_horizon=256, normalize_inputs=True,
                                                 use_continuous_quantile_head=True))
        except Exception as exc:
            raise TimesFMUnavailable(f"TimesFM 2.5 yüklenemedi ({self.checkpoint}): {exc}") from exc
        self._model = _TimesFM25Adapter(model)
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


class _TimesFM25Adapter:
    """Wraps the 2.5 ``forecast(horizon, inputs)`` API (mean + deciles) into predict_batch."""

    def __init__(self, model):
        self.model = model

    def predict_batch(self, inputs, horizon, return_quantiles=True, use_symmetric_averaging=False):
        from types import SimpleNamespace
        point, quantiles = self.model.forecast(horizon=horizon, inputs=list(inputs))
        for i in range(len(inputs)):
            yield SimpleNamespace(forecast=point[i], quantiles=[row[1:10] for row in quantiles[i]])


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
        import os
        out.append(TimesFMForecaster(os.environ.get("RESILIENCE_TIMESFM_CHECKPOINT", "google/timesfm-3.0-pytorch")))
    out += [ClimatologyForecaster(), SeasonalNaiveForecaster(), PersistenceSeasonalForecaster(),
            HoltWintersForecaster()]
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


def lead_backtest(series, forecaster: Forecaster, leads: Sequence[int] = (1, 3, 6, 12), holdout: int = 36,
                  freq: str = "M") -> dict[str, Any]:
    """G01: rolling-origin error at each lead separately (not averaged over leads 1..h).

    Every lead uses the same origins window; a lead is scored only where the actual value exists,
    so the sample count can differ by lead and is reported with it."""
    _, values = _clean_series(series)
    n = len(values)
    leads = sorted(set(int(x) for x in leads))
    hmax = leads[-1]
    if holdout < 1 or n - holdout < PERIOD[freq] + 1:
        raise ForecastError("series too short for this holdout")
    errs: dict[int, list[float]] = {h: [] for h in leads}
    for origin in range(n - holdout, n):
        point, _ = forecaster.predict(values[:origin], hmax, freq, (0.5,))
        for h in leads:
            if origin + h - 1 < n:
                errs[h].append(abs(values[origin + h - 1] - point[h - 1]))
    return {"model": forecaster.name, "holdout": holdout, "rows": [
        {"lead": h, "n": len(errs[h]), "mae": round(fmean(errs[h]), 4) if errs[h] else None} for h in leads]}


def lead_comparison(series, forecasters: Sequence[Forecaster], **kwargs: Any) -> dict[str, Any]:
    """G01: per-lead table and the best model at each lead; unavailable models are listed, not faked."""
    tables, unavailable = [], []
    for f in forecasters:
        try:
            tables.append(lead_backtest(series, f, **kwargs))
        except TimesFMUnavailable as exc:
            unavailable.append({"model": f.name, "reason": str(exc)})
    best = {}
    for t in tables:
        for r in t["rows"]:
            if r["mae"] is not None and (r["lead"] not in best or r["mae"] < best[r["lead"]][1]):
                best[r["lead"]] = (t["model"], r["mae"])
    return {"tables": tables, "unavailable": unavailable,
            "best_by_lead": {str(k): v[0] for k, v in sorted(best.items())}}
