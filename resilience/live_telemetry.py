"""Live open-data early-warning telemetry for Resilience Atlas cities.

Fetches real-time observations & short-range forecasts from open public APIs:
- Open-Meteo Forecast API (current temperature, precipitation, wind, 5-day max temp & daily rain)
- USGS ComCat Earthquake Catalog (last 30 days M >= 2.5 near İstanbul/Marmara and Manisa/Aegean)

Results are cached in memory (15 min) and fall back cleanly to the last saved
local snapshot (`web/public/data/live_telemetry_snapshot.json`) when offline.
"""
from __future__ import annotations

import json
import math
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT_PATH = ROOT / "web" / "public" / "data" / "live_telemetry_snapshot.json"

MONITORED_CITIES: list[dict[str, Any]] = [
    {
        "city_id": "valencia_south",
        "name": "València",
        "primary_hazard": "flood",
        "lat": 39.435,
        "lon": -0.40,
        "rain_warn_mm": 25.0,
        "heat_warn_c": 36.0,
        "seismic_box": None,
    },
    {
        "city_id": "istanbul_kadikoy_uskudar",
        "name": "İstanbul",
        "primary_hazard": "earthquake",
        "lat": 41.00,
        "lon": 29.055,
        "rain_warn_mm": 25.0,
        "heat_warn_c": 35.0,
        "seismic_box": (40.2, 41.6, 27.8, 30.2),  # minlat, maxlat, minlon, maxlon
    },
    {
        "city_id": "manisa_center",
        "name": "Manisa",
        "primary_hazard": "earthquake",
        "lat": 38.62,
        "lon": 27.425,
        "rain_warn_mm": 25.0,
        "heat_warn_c": 38.0,
        "seismic_box": (37.8, 39.4, 26.5, 28.5),
    },
    {
        "city_id": "barcelona_ciutat_vella",
        "name": "Barcelona",
        "primary_hazard": "heat",
        "lat": 41.375,
        "lon": 2.181,
        "rain_warn_mm": 25.0,
        "heat_warn_c": 34.3,  # ASPB intense heat threshold
        "seismic_box": None,
    },
    {
        "city_id": "cape_town",
        "name": "Cape Town",
        "primary_hazard": "drought",
        "lat": -33.925,
        "lon": 18.424,
        "rain_warn_mm": 25.0,
        "heat_warn_c": 35.0,
        "seismic_box": None,
    },
]

_CACHE: dict[str, Any] = {"ts": 0.0, "data": None}
_TTL_S = 900.0  # 15 minutes


def _fetch_open_meteo(lat: float, lon: float, timeout: float = 5.0) -> dict[str, Any] | None:
    url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat:.4f}&longitude={lon:.4f}"
        "&current=temperature_2m,precipitation,wind_speed_10m,weather_code"
        "&daily=temperature_2m_max,precipitation_sum"
        "&timezone=auto&forecast_days=5"
    )
    resp = requests.get(url, timeout=timeout)
    resp.raise_for_status()
    payload = resp.json()
    cur = payload.get("current") or {}
    daily = payload.get("daily") or {}
    temps = [float(v) for v in (daily.get("temperature_2m_max") or []) if v is not None]
    rains = [float(v) for v in (daily.get("precipitation_sum") or []) if v is not None]
    return {
        "observed_at": cur.get("time"),
        "temp_c": round(float(cur["temperature_2m"]), 1) if cur.get("temperature_2m") is not None else None,
        "precip_mm": round(float(cur["precipitation"]), 1) if cur.get("precipitation") is not None else 0.0,
        "wind_kmh": round(float(cur["wind_speed_10m"]), 1) if cur.get("wind_speed_10m") is not None else None,
        "forecast_5d_max_temp_c": round(max(temps), 1) if temps else None,
        "forecast_5d_max_daily_rain_mm": round(max(rains), 1) if rains else 0.0,
        "forecast_5d_total_rain_mm": round(sum(rains), 1) if rains else 0.0,
        "source": "Open-Meteo (OBSERVED/FORECAST)",
    }


def _fetch_usgs_recent(box: tuple[float, float, float, float], timeout: float = 5.0) -> dict[str, Any] | None:
    minlat, maxlat, minlon, maxlon = box
    now_utc = datetime.now(timezone.utc)
    start = (now_utc - timedelta(days=30)).strftime("%Y-%m-%d")
    url = (
        "https://earthquake.usgs.gov/fdsnws/event/1/query"
        f"?format=geojson&starttime={start}&minmagnitude=2.5"
        f"&minlatitude={minlat}&maxlatitude={maxlat}&minlongitude={minlon}&maxlongitude={maxlon}"
        "&orderby=magnitude&limit=20"
    )
    resp = requests.get(url, timeout=timeout)
    resp.raise_for_status()
    feats = resp.json().get("features") or []
    mags = [float(f["properties"]["mag"]) for f in feats if f.get("properties", {}).get("mag") is not None]
    latest = None
    if feats:
        top = feats[0]["properties"]
        t_ms = top.get("time")
        ts = datetime.fromtimestamp(t_ms / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d") if t_ms else None
        latest = {"mag": round(float(top.get("mag", 0.0)), 1), "place": top.get("place"), "date": ts}
    return {
        "count_30d_m25": len(feats),
        "max_mag_30d": round(max(mags), 1) if mags else None,
        "strongest": latest,
        "source": "USGS ComCat (OBSERVED · 30 gün)",
    }


def _evaluate_alert(cfg: dict[str, Any], weather: dict[str, Any] | None, seismic: dict[str, Any] | None) -> dict[str, str]:
    reasons: list[str] = []
    level = "normal"
    if weather:
        max_rain = weather.get("forecast_5d_max_daily_rain_mm") or 0.0
        max_temp = weather.get("forecast_5d_max_temp_c")
        if max_rain >= cfg["rain_warn_mm"]:
            level = "watch"
            reasons.append(f"5 günde {max_rain:.1f} mm/gün yağış beklentisi")
        if max_temp is not None and max_temp >= cfg["heat_warn_c"]:
            level = "alert" if max_temp >= cfg["heat_warn_c"] + 2.0 else "watch"
            reasons.append(f"5 gün pik sıcaklık {max_temp:.1f} °C (eşik {cfg['heat_warn_c']:.1f} °C)")
    if seismic and seismic.get("max_mag_30d") is not None:
        m = seismic["max_mag_30d"]
        if m >= 4.5:
            level = "alert"
            reasons.append(f"Son 30 günde M{m:.1f} sismik aktivite")
        elif m >= 3.5 and level == "normal":
            level = "watch"
            reasons.append(f"Son 30 günde {seismic['count_30d_m25']} deprem (maks M{m:.1f})")
    labels = {"normal": "Normal takip", "watch": "İzleme", "alert": "Eşik uyarısı"}
    if not reasons:
        reasons.append("Kısa vadeli meteorolojik/sismik eşik aşılmadı")
    return {"level": level, "label": labels[level], "reason": " · ".join(reasons)}


def fetch_live_telemetry(*, force: bool = False, save_snapshot: bool = False, timeout: float = 5.0) -> dict[str, Any]:
    """Fetch live telemetry for all monitored cities with 15-min caching and offline fallback."""
    now = time.time()
    if not force and _CACHE["data"] is not None and (now - _CACHE["ts"]) < _TTL_S:
        return _CACHE["data"]

    cities_out: list[dict[str, Any]] = []
    live_ok = 0
    for cfg in MONITORED_CITIES:
        weather = None
        seismic = None
        try:
            weather = _fetch_open_meteo(cfg["lat"], cfg["lon"], timeout=timeout)
            live_ok += 1
        except Exception:
            weather = None
        if cfg.get("seismic_box"):
            try:
                seismic = _fetch_usgs_recent(cfg["seismic_box"], timeout=timeout)
            except Exception:
                seismic = None
        alert = _evaluate_alert(cfg, weather, seismic)
        cities_out.append({
            "city_id": cfg["city_id"],
            "name": cfg["name"],
            "primary_hazard": cfg["primary_hazard"],
            "weather": weather,
            "seismic": seismic,
            "alert": alert,
        })

    if live_ok == 0 and SNAPSHOT_PATH.is_file():
        snap = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
        snap["mode"] = "snapshot_offline"
        _CACHE["data"] = snap
        _CACHE["ts"] = now
        return snap

    result = {
        "schema_version": "1",
        "mode": "live" if live_ok > 0 else "unavailable",
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source_kinds": ["OBSERVED", "FORECAST"],
        "sources": [
            "Open-Meteo Weather & 5-Day Forecast API",
            "USGS ComCat Real-Time Earthquake Catalog (30-day window)",
        ],
        "cities": cities_out,
    }
    _CACHE["data"] = result
    _CACHE["ts"] = now
    if save_snapshot and live_ok > 0:
        SNAPSHOT_PATH.parent.mkdir(parents=True, exist_ok=True)
        SNAPSHOT_PATH.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result


def load_telemetry_snapshot() -> dict[str, Any] | None:
    if SNAPSHOT_PATH.is_file():
        return json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    return None
