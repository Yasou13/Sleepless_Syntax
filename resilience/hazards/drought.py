"""Drought and water-supply scenario: SPI, reservoir fill, alarm levels, time to
level, and a coverage scenario (heat format, ``hazard_type: "drought"``) for
water distribution points.

Sharp lines (MVP §7 Faz 4): no litres per person, no outage date, no network
failure model. Alarm levels are user parameters, not official thresholds.
A forecast reaching a level is a planning signal, not a supply cut.
"""
from __future__ import annotations

import math
from statistics import NormalDist, fmean
from typing import Any

from resilience.forecast import ForecastError, available_forecasters, best_available_forecast, compare_forecasters

# Fill % below which a level applies (user parameter; not an official threshold).
DEFAULT_LEVELS = (("dikkat", 50.0), ("alarm", 30.0), ("acil", 15.0))
LEVEL_WEIGHT = {"normal": 1.0, "dikkat": 1.0, "alarm": 1.5, "acil": 2.0}


# --------------------------------------------------------------------------- #
# SPI (gamma, Thom MLE; zeros handled by mixed distribution)
# --------------------------------------------------------------------------- #
def _gamma_p(a: float, x: float) -> float:
    """Regularized lower incomplete gamma P(a, x) (series / continued fraction)."""
    if x <= 0:
        return 0.0
    gln = math.lgamma(a)
    if x < a + 1:
        term = total = 1.0 / a
        ap = a
        for _ in range(500):
            ap += 1
            term *= x / ap
            total += term
            if abs(term) < abs(total) * 1e-12:
                break
        return total * math.exp(-x + a * math.log(x) - gln)
    b = x + 1 - a
    c, d = 1e300, 1 / b
    h = d
    for i in range(1, 500):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        d = 1e-300 if abs(d) < 1e-300 else d
        c = b + an / c
        c = 1e-300 if abs(c) < 1e-300 else c
        d = 1 / d
        delta = d * c
        h *= delta
        if abs(delta - 1) < 1e-12:
            break
    return 1 - math.exp(-x + a * math.log(x) - gln) * h


def spi(rows: list[dict[str, Any]], scale: int = 3, value_key: str = "precip_mm") -> list[dict[str, Any]]:
    """Standardized Precipitation Index on ``scale``-month sums, fitted per calendar month.

    Needs >= 10 sums per calendar month; otherwise that month's SPI is None.
    """
    values = [float(r[value_key]) for r in rows]
    months = [r["month"] for r in rows]
    sums = [None] * len(values)
    for i in range(scale - 1, len(values)):
        sums[i] = sum(values[i - scale + 1:i + 1])
    norm = NormalDist()
    params = {}
    for cal in range(1, 13):
        sample = [s for s, m in zip(sums, months) if s is not None and int(m[5:7]) == cal]
        if len(sample) < 10:
            continue
        positive = [s for s in sample if s > 0]
        q = 1 - len(positive) / len(sample)
        if len(positive) < 3:
            continue
        mean = fmean(positive)
        A = math.log(mean) - fmean(math.log(s) for s in positive)
        alpha = (1 + math.sqrt(1 + 4 * A / 3)) / (4 * A) if A > 0 else 1e6
        params[cal] = (alpha, mean / alpha, q)
    out = []
    for month, s in zip(months, sums):
        value = None
        p = params.get(int(month[5:7]))
        if s is not None and p is not None:
            alpha, beta, q = p
            h = q + (1 - q) * _gamma_p(alpha, s / beta)
            value = round(norm.inv_cdf(min(max(h, 1e-6), 1 - 1e-6)), 3)
        out.append({"month": month, f"spi_{scale}": value})
    return out


def spi_category(value: float | None) -> str:
    if value is None:
        return "unknown"
    if value <= -2:
        return "aşırı kurak"
    if value <= -1.5:
        return "çok kurak"
    if value <= -1:
        return "orta kurak"
    return "normal veya nemli"


# --------------------------------------------------------------------------- #
# Levels
# --------------------------------------------------------------------------- #
def classify_level(fill_pct: float, levels=DEFAULT_LEVELS) -> str:
    current = "normal"
    for name, below in levels:
        if fill_pct < below:
            current = name
    return current


ALARM_MISSING_TEXT = "Alarm zamanı hesaplanamadı (baraj doluluk verisi yok)"
DROUGHT_RAIN_ONLY_REASON = "Sınırlı analiz (yalnız yağış): baraj doluluk verisi yok; yalnız SPI tabanlı kuraklık gösterilir."


def time_to_level(forecast: dict[str, Any], threshold: float, *,
                  current_fill_pct: float | None = None, current_month: str | None = None) -> dict[str, Any]:
    """Months until the forecast first drops below ``threshold`` per quantile.

    q0.1 = pessimistic, q0.5 = median, q0.9 = optimistic. None = not within horizon.
    Also tags explicit status: already_exceeded | date_computed | not_crossed_in_horizon.
    """
    out: dict[str, Any] = {}
    for label, key in (("pessimistic", "0.1"), ("median", "0.5"), ("optimistic", "0.9")):
        series = forecast["quantiles"].get(key)
        hit = next((i for i, v in enumerate(series or []) if v < threshold), None)
        out[label] = None if hit is None else {"months": hit + 1, "month": forecast["dates"][hit]}
    out["threshold_pct"] = threshold
    out["horizon_months"] = forecast["horizon"]
    if current_fill_pct is not None and current_fill_pct < threshold:
        out["status"] = "already_exceeded"
        out["status_text"] = (
            f"Eşik zaten aşıldı (güncel doluluk %{current_fill_pct:.1f} < %{threshold:g}"
            + (f"; {current_month}" if current_month else "") + ")"
        )
    elif out["pessimistic"] is not None:
        out["status"] = "date_computed"
        out["status_text"] = (
            f"Kötümser (q0.1) tahmin {out['pessimistic']['months']} ay içinde "
            f"({out['pessimistic']['month']}) %{threshold:g} eşiğinin altına iniyor"
        )
    else:
        out["status"] = "not_crossed_in_horizon"
        out["status_text"] = f"Hesaplandı: {forecast['horizon']} aylık tahmin ufkunda %{threshold:g} eşiği geçilmiyor"
    return out


def alarm_status_summary(status: dict[str, Any] | None, level: str = "alarm") -> dict[str, Any]:
    """Explicit 4-state alarm summary:
    missing_evidence | already_exceeded | date_computed | not_crossed_in_horizon.
    """
    default_th = dict(DEFAULT_LEVELS).get(level, 30.0)
    if not status or not status.get("reservoir") or not status.get("time_to_levels"):
        return {
            "status": "missing_evidence",
            "level": level,
            "threshold_pct": default_th,
            "month": None,
            "months": None,
            "label": "Alarm zamanı hesaplanamadı",
            "text": ALARM_MISSING_TEXT,
        }
    info = (status.get("time_to_levels") or {}).get(level) or {}
    th = info.get("threshold_pct", default_th)
    current = status.get("current_fill_pct")
    cur_month = status.get("current_month")
    if current is not None and current < th:
        return {
            "status": "already_exceeded",
            "level": level,
            "threshold_pct": th,
            "month": cur_month,
            "months": 0,
            "label": "Eşik zaten aşıldı",
            "text": (f"Eşik zaten aşıldı (güncel doluluk %{current:.1f} < %{th:g}"
                     + (f"; {cur_month}" if cur_month else "") + ")"),
        }
    pess = info.get("pessimistic")
    if pess is not None:
        return {
            "status": "date_computed",
            "level": level,
            "threshold_pct": th,
            "month": pess["month"],
            "months": pess["months"],
            "label": f"Tahmini alarm: {pess['month']}",
            "text": f"Kötümser (q0.1) tahmin {pess['months']} ay içinde ({pess['month']}) '{level}' (%{th:g}) eşiğine iniyor",
        }
    horizon = info.get("horizon_months", 12)
    return {
        "status": "not_crossed_in_horizon",
        "level": level,
        "threshold_pct": th,
        "month": None,
        "months": None,
        "label": "Ufukta eşik geçilmedi",
        "text": f"Hesaplandı: {horizon} aylık tahmin ufkunda '{level}' (%{th:g}) eşiği geçilmiyor",
    }


def _series(rows, key):
    return [(r["month"], r[key]) for r in rows]


def drought_status(rainfall: dict[str, Any] | None, levels: dict[str, Any] | None, *, horizon: int = 12,
                   alarm_levels=DEFAULT_LEVELS, use_timesfm: bool = True, holdout: int = 36) -> dict[str, Any]:
    """Indicators, forecasts and backtests. Readiness: READY (rain + reservoir),
    DEGRADED (rain only, SPI-based), MISSING (no rainfall)."""
    if rainfall is None or not rainfall.get("rows"):
        out = {"readiness": "MISSING", "reason": "Yağış serisi yok (rainfall_monthly.csv veya Open-Meteo/CHIRPS)."}
        out["alarm_status"] = alarm_status_summary(out)
        return out
    rain_rows = rainfall["rows"]
    spi3, spi6 = spi(rain_rows, 3), spi(rain_rows, 6)
    try:
        rain_bt = compare_forecasters(_series(rain_rows, "precip_mm"), available_forecasters(use_timesfm),
                                      holdout=holdout, horizon=3)
    except ForecastError as exc:
        rain_bt = {"rows": [], "best_by_mae": None, "verdict": f"sınama yapılamadı: {exc}"}
    # Forecast with the model that won the backtest (TimesFM only if it ran and won).
    rain_fc = best_available_forecast(_series(rain_rows, "precip_mm"), horizon, use_timesfm=use_timesfm,
                                      prefer=rain_bt.get("best_by_mae"), clip_min=0)
    status: dict[str, Any] = {
        "readiness": "READY" if levels else "DEGRADED",
        "reason": None if levels else DROUGHT_RAIN_ONLY_REASON,
        "kind": "FORECAST", "source_kinds": sorted({rainfall["kind"], "FORECAST"} |
                                                   ({levels["kind"]} if levels else set())),
        "rainfall": {"source": rainfall.get("source"), "kind": rainfall["kind"], "period": rainfall["period"],
                     "units": rainfall.get("units", "mm/month"), "rows": rain_rows[-60:]},
        "spi": {"latest_month": rain_rows[-1]["month"], "spi_3": spi3[-1]["spi_3"], "spi_6": spi6[-1]["spi_6"],
                "category_3": spi_category(spi3[-1]["spi_3"]),
                "series": [{**a, **b} for a, b in zip(spi3[-60:], spi6[-60:])]},
        "rainfall_forecast": rain_fc,
        "alarm_levels": [{"level": n, "below_pct": b} for n, b in alarm_levels],
        "alarm_levels_note": "Seviyeler kullanıcı parametresidir; resmî eşik değildir.",
    }
    status["rainfall_backtest"] = rain_bt
    if not levels:
        status["alarm_status"] = alarm_status_summary(status)
        return status
    fill_rows = levels["rows"]
    current = fill_rows[-1]["fill_pct"]
    cur_month = fill_rows[-1]["month"]
    alarm_threshold = dict(alarm_levels).get("alarm", alarm_levels[-1][1])
    try:
        fill_bt = compare_forecasters(_series(fill_rows, "fill_pct"), available_forecasters(use_timesfm),
                                      holdout=holdout, horizon=3, threshold=alarm_threshold)
    except ForecastError as exc:
        fill_bt = {"rows": [], "best_by_mae": None, "verdict": f"sınama yapılamadı: {exc}"}
    fill_fc = best_available_forecast(_series(fill_rows, "fill_pct"), horizon, use_timesfm=use_timesfm,
                                      prefer=fill_bt.get("best_by_mae"), clip_min=0, clip_max=100)
    status.update({
        "reservoir": {"source": levels.get("source"), "kind": levels["kind"], "period": levels["period"],
                      "reservoir_ids": levels["reservoir_ids"], "total_capacity_hm3": levels["total_capacity_hm3"],
                      "units": levels["units"], "rows": fill_rows[-60:]},
        "current_fill_pct": current, "current_month": cur_month,
        "current_level": classify_level(current, alarm_levels),
        "fill_forecast": fill_fc, "fill_backtest": fill_bt,
        "time_to_levels": {name: time_to_level(fill_fc, below, current_fill_pct=current, current_month=cur_month)
                           for name, below in alarm_levels},
    })
    status["alarm_status"] = alarm_status_summary(status)
    return status


def build_drought_scenario(city_id: str, status: dict[str, Any], demand_ids: list[str],
                           candidate_ids: list[str], *, scenario_id: str = "drought_water",
                           vulnerability: dict[str, float] | None = None) -> dict[str, Any]:
    """Coverage scenario for water distribution points (heat format).

    The weight reflects the forecast level reached within the horizon (pessimistic
    quantile); it is a dimensionless priority unit, equal for every cell because
    no spatial vulnerability data is used.
    """
    if status.get("readiness") == "MISSING":
        raise ValueError(f"drought module MISSING: {status.get('reason')}")
    level = status.get("current_level", "normal")
    for name, info in (status.get("time_to_levels") or {}).items():
        if info["pessimistic"] is not None and LEVEL_WEIGHT[name] > LEVEL_WEIGHT[level]:
            level = name
    if "current_level" not in status:  # SPI-only (DEGRADED)
        spi3 = status["spi"]["spi_3"]
        level = "alarm" if spi3 is not None and spi3 <= -1.5 else "dikkat" if spi3 is not None and spi3 <= -1 \
            else "normal"
    weight = LEVEL_WEIGHT[level]
    return {
        "schema_version": "2", "city_id": city_id, "scenario_id": scenario_id, "hazard_type": "drought",
        "kind": "SCENARIO", "valid_time": None,
        "assumptions": [
            f"Öncelik ağırlığı {weight:g} (ufuk içindeki en kötü seviye: {level}); boyutsuz, kişi sayısı değildir.",
            ("Hücre ağırlığı = seviye ağırlığı x (1 + kırılganlık skoru); skor nüfus yoğunluğu ve yaşlı oranından."
             if vulnerability else
             "DEGRADED: hücre bazlı kırılganlık verisi yok; tüm hücrelere aynı (üniform) ağırlık uygulandı."),
            "Su dağıtım noktası adayları varsayımsal (hypothetical); kapasite ve su miktarı modellenmez.",
            "Litre/kişi ihtiyacı, kesinti tarihi veya şebeke arızası hesaplanmaz.",
        ],
        "source_refs": [{"id": "drought_status", "kind": k} for k in status.get("source_kinds", [])],
        "forecast": {"kind": "FORECAST", "model": (status.get("fill_forecast") or status["rainfall_forecast"])["model"]},
        "planning_level": level, "weighting": "cell_vulnerability" if vulnerability else "uniform",
        "demand_weights": [{"cell_id": c, "weight": round(weight * (1 + float((vulnerability or {}).get(c, 0.0))), 6)}
                           for c in demand_ids],
        "candidate_facility_ids": list(candidate_ids),
    }


def attach_deadlines(result: dict[str, Any], status: dict[str, Any], *, level: str = "alarm") -> dict[str, Any]:
    """Add the 'set up before' month and explicit 4-state alarm status to each step.

    States: missing_evidence | already_exceeded | date_computed | not_crossed_in_horizon.
    """
    alarm = alarm_status_summary(status, level)
    deadline = alarm["month"] if alarm["status"] in ("date_computed", "already_exceeded") else None
    for step in result.get("steps", []):
        step["deadline_month"] = deadline
        step["deadline_status"] = alarm["status"]
        step["deadline_basis"] = alarm["text"]
    result["drought_deadline_month"] = deadline
    result["drought_alarm_status"] = alarm
    return result


def load_water_points(path, city, *, metric_crs: str = "EPSG:3857", snap_max_m: float = 300.0):
    """water_points.geojson -> walk-snapped Facility records (types water_point_*).

    Properties: facility_id, type (water_point_candidate|water_point_existing),
    availability, cost_units, capacity, name, source.
    """
    from resilience.sources.city import load_point_facilities
    return load_point_facilities(path, city, allowed=("water_point_candidate", "water_point_existing"),
                                 default_type="water_point_candidate", metric_crs=metric_crs,
                                 snap_max_m=snap_max_m, label="wp")
