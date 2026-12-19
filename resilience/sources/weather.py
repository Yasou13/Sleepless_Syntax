"""Open-Meteo daily forecast adapter with a small in-memory cache."""

from __future__ import annotations

import json
import time
from datetime import date as date_cls, datetime, timezone
from math import isfinite
from threading import Lock
from typing import Any
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

API_URL = "https://api.open-meteo.com/v1/forecast"
_CACHE: dict[tuple[Any, ...], tuple[float, dict[str, Any]]] = {}
_CACHE_LOCK = Lock()


class WeatherDataError(ValueError):
    """The weather provider returned unusable data."""


def _parse_response(payload: dict[str, Any], fetched_at: str) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise WeatherDataError("Forecast response must be a JSON object")
    daily = payload.get("daily")
    units = payload.get("daily_units")
    if not isinstance(daily, dict) or not isinstance(units, dict):
        raise WeatherDataError("Forecast response is missing daily values or units")
    dates = daily.get("time")
    temps = daily.get("temperature_2m_max")
    rain = daily.get("precipitation_sum")
    if not isinstance(dates, list) or not isinstance(temps, list) or len(dates) != len(temps):
        raise WeatherDataError("Forecast dates and maximum temperatures are missing or mismatched")
    if not isinstance(rain, list) or len(rain) != len(dates):
        raise WeatherDataError("Forecast precipitation values do not match the date list")
    if units.get("precipitation_sum") not in ("mm", "inch"):
        raise WeatherDataError("Unsupported or missing precipitation unit")
    if units.get("temperature_2m_max") not in ("°C", "°F"):
        raise WeatherDataError("Unsupported or missing temperature unit")
    records = []
    for index, date in enumerate(dates):
        if not isinstance(date, str):
            raise WeatherDataError("Forecast day must be an ISO date string")
        try:
            date_cls.fromisoformat(date)
        except ValueError as exc:
            raise WeatherDataError(f"Invalid forecast date: {date}") from exc
        temperature = temps[index]
        precipitation = rain[index]
        if temperature is not None and (isinstance(temperature, bool) or not isinstance(temperature, (int, float)) or not isfinite(temperature)):
            raise WeatherDataError(f"Invalid maximum temperature for {date}")
        if precipitation is not None and (isinstance(precipitation, bool) or not isinstance(precipitation, (int, float)) or not isfinite(precipitation)):
            raise WeatherDataError(f"Invalid precipitation for {date}")
        records.append({"date": date, "temperature_2m_max": temperature, "precipitation_sum": precipitation})
    if not records:
        raise WeatherDataError("Forecast contains no daily records")
    if not any(record["temperature_2m_max"] is not None for record in records):
        raise WeatherDataError("Forecast contains no usable daily maximum temperature")
    model = payload.get("model") or payload.get("model_name")
    return {
        "provider": "Open-Meteo",
        "kind": "FORECAST",
        "fetched_at": fetched_at,
        "forecast_timestamp": "unknown",
        "generationtime_ms": payload.get("generationtime_ms"),
        "model": model if isinstance(model, str) else "unknown",
        "model_resolution": "unknown",
        "coordinates": {"latitude": payload.get("latitude"), "longitude": payload.get("longitude")},
        "timezone": payload.get("timezone", "unknown"),
        "temperature_unit": units["temperature_2m_max"],
        "precipitation_unit": units.get("precipitation_sum", "unknown"),
        "daily": records,
        "source_url": "https://open-meteo.com/en/docs",
        "attribution": "Weather data by Open-Meteo.com (CC BY 4.0)",
        "stale": False,
    }


def fetch_forecast(lat: float, lon: float, days: int = 7, *, timeout: float = 8.0,
                   cache_seconds: int = 3600, retries: int = 1,
                   timezone_name: str = "Europe/Madrid") -> dict[str, Any]:
    """Fetch daily maximum air temperature and precipitation for a point.

    A provider grid-cell coordinate may differ from the requested coordinate.
    ``fetched_at`` records retrieval time. The provider does not supply a
    forecast issue timestamp or model identifier in this standard response.
    """
    if not -90 <= lat <= 90 or not -180 <= lon <= 180:
        raise ValueError("Latitude/longitude out of range")
    if not 1 <= days <= 7:
        raise ValueError("days must be between 1 and 7")
    cache_key = ("forecast", round(lat, 5), round(lon, 5), days, timezone_name)
    now = time.monotonic()
    with _CACHE_LOCK:
        cached = _CACHE.get(cache_key)
        if cached and now - cached[0] < cache_seconds:
            result = dict(cached[1])
            result["stale"] = False
            return result

    params = urlencode({"latitude": lat, "longitude": lon,
                        "daily": "temperature_2m_max,precipitation_sum",
                        "timezone": timezone_name, "forecast_days": days,
                        "temperature_unit": "celsius", "precipitation_unit": "mm"})
    request = Request(f"{API_URL}?{params}", headers={"User-Agent": "ResilienceAtlas/0.1"})
    last_error: Exception | None = None
    for attempt in range(max(0, retries) + 1):
        try:
            with urlopen(request, timeout=timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
            if not isinstance(payload, dict):
                raise WeatherDataError("Forecast response must be a JSON object")
            if payload.get("error"):
                raise WeatherDataError(str(payload.get("reason", "Provider rejected forecast request")))
            fetched_at = datetime.now(timezone.utc).isoformat()
            result = _parse_response(payload, fetched_at)
            if len(result["daily"]) != days:
                raise WeatherDataError(f"Forecast returned {len(result['daily'])} days; requested {days}")
            with _CACHE_LOCK:
                _CACHE[cache_key] = (time.monotonic(), result)
            return dict(result)
        except (URLError, TimeoutError, json.JSONDecodeError, WeatherDataError) as exc:
            last_error = exc
            if attempt < max(0, retries):
                time.sleep(min(0.25 * (2 ** attempt), 1.0))
    # Show a cached value as stale instead of hiding its age.
    if cached:
        result = dict(cached[1])
        result["stale"] = True
        return result
    raise WeatherDataError(f"Could not fetch a valid forecast: {last_error}") from last_error


def fetch_historical_forecast(lat: float, lon: float, start_date: str = "2025-07-01",
                              end_date: str = "2025-07-07", *, timeout: float = 8.0,
                              cache_seconds: int = 86400, retries: int = 1,
                              timezone_name: str = "Europe/Madrid") -> dict[str, Any]:
    """Fetch archived model forecasts for a past period, not reanalysis/observations."""
    if not -90 <= lat <= 90 or not -180 <= lon <= 180:
        raise ValueError("Latitude/longitude out of range")
    try:
        start, end = date_cls.fromisoformat(start_date), date_cls.fromisoformat(end_date)
    except ValueError as exc:
        raise ValueError("Dates must use YYYY-MM-DD format") from exc
    days = (end - start).days + 1
    if days < 1 or days > 7:
        raise ValueError("Historical replay must contain 1 to 7 days")
    cache_key = ("historical_forecast", round(lat, 5), round(lon, 5), start_date, end_date, timezone_name)
    now = time.monotonic()
    with _CACHE_LOCK:
        cached = _CACHE.get(cache_key)
        if cached and now - cached[0] < cache_seconds:
            return dict(cached[1])
    params = urlencode({"latitude": lat, "longitude": lon,
                        "daily": "temperature_2m_max,precipitation_sum",
                        "timezone": timezone_name, "start_date": start_date, "end_date": end_date,
                        "temperature_unit": "celsius", "precipitation_unit": "mm"})
    request = Request(f"https://historical-forecast-api.open-meteo.com/v1/forecast?{params}",
                      headers={"User-Agent": "ResilienceAtlas/0.1"})
    last_error: Exception | None = None
    for attempt in range(max(0, retries) + 1):
        try:
            with urlopen(request, timeout=timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
            if not isinstance(payload, dict) or payload.get("error"):
                reason = payload.get("reason", "Provider rejected historical forecast request") if isinstance(payload, dict) else "Response was not a JSON object"
                raise WeatherDataError(str(reason))
            result = _parse_response(payload, datetime.now(timezone.utc).isoformat())
            if len(result["daily"]) != days:
                raise WeatherDataError("Historical forecast response does not cover the requested date range")
            result["product"] = "HISTORICAL_FORECAST"
            result["forecast_timestamp"] = "unknown; archived runs are stitched into a continuous series"
            result["source_url"] = "https://open-meteo.com/en/docs/historical-forecast-api"
            with _CACHE_LOCK:
                _CACHE[cache_key] = (time.monotonic(), result)
            return dict(result)
        except (URLError, TimeoutError, json.JSONDecodeError, WeatherDataError) as exc:
            last_error = exc
            if attempt < max(0, retries):
                time.sleep(min(0.25 * (2 ** attempt), 1.0))
    if cached:
        result = dict(cached[1])
        result["stale"] = True
        return result
    raise WeatherDataError(f"Could not fetch archived forecasts: {last_error}") from last_error
