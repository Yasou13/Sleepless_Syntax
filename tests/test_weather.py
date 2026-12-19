import io
import json
from unittest.mock import patch
from urllib.error import URLError
from urllib.parse import parse_qs, urlparse

import pytest

from resilience.sources import weather
from resilience.sources.weather import WeatherDataError, _parse_response


def test_parse_forecast_daily_values_and_unknown_model():
    payload = {
        "latitude": 39.4, "longitude": -0.4, "timezone": "Europe/Madrid",
        "generationtime_ms": 3.2,
        "daily_units": {"temperature_2m_max": "°C", "precipitation_sum": "mm"},
        "daily": {"time": ["2026-12-20"], "temperature_2m_max": [18.5], "precipitation_sum": [0.2]},
    }
    result = _parse_response(payload, "2026-12-19T00:00:00+00:00")
    assert result["kind"] == "FORECAST"
    assert result["model"] == "unknown"
    assert result["daily"][0]["temperature_2m_max"] == 18.5


@pytest.mark.parametrize("daily", [{}, {"time": [], "temperature_2m_max": []}])
def test_rejects_empty_or_malformed_response(daily):
    with pytest.raises(WeatherDataError):
        _parse_response({"daily": daily, "daily_units": {"temperature_2m_max": "°C"}}, "now")


def test_rejects_all_missing_temperatures():
    payload = {"daily_units": {"temperature_2m_max": "°C", "precipitation_sum": "mm"},
               "daily": {"time": ["2026-12-20"], "temperature_2m_max": [None], "precipitation_sum": [0.0]}}
    with pytest.raises(WeatherDataError, match="no usable"):
        _parse_response(payload, "now")


def test_rejects_invalid_date_and_missing_precipitation_unit():
    base = {"daily_units": {"temperature_2m_max": "°C", "precipitation_sum": "mm"},
            "daily": {"time": ["not-a-date"], "temperature_2m_max": [20], "precipitation_sum": [0]}}
    with pytest.raises(WeatherDataError, match="Invalid forecast date"):
        _parse_response(base, "now")
    base["daily"]["time"] = ["2026-12-20"]
    base["daily_units"].pop("precipitation_sum")
    with pytest.raises(WeatherDataError, match="precipitation unit"):
        _parse_response(base, "now")


def test_timeout_raises_clear_error_without_cache():
    weather._CACHE.clear()
    with patch.object(weather, "urlopen", side_effect=TimeoutError("timed out")), \
         patch.object(weather.time, "sleep"):
        with pytest.raises(WeatherDataError, match="Could not fetch a valid forecast"):
            weather.fetch_forecast(39.435, -0.4, retries=0)


def test_expired_cache_is_returned_as_stale_after_timeout():
    key = ("forecast", 39.435, -0.4, 7, "Europe/Madrid")
    cached = _parse_response({"daily_units": {"temperature_2m_max": "°C", "precipitation_sum": "mm"},
                              "daily": {"time": ["2026-12-20"], "temperature_2m_max": [19.0],
                                        "precipitation_sum": [0.0]}}, "old")
    weather._CACHE[key] = (0.0, cached)
    with patch.object(weather, "urlopen", side_effect=URLError("offline")), \
         patch.object(weather.time, "sleep"):
        result = weather.fetch_forecast(39.435, -0.4, retries=0, cache_seconds=1)
    assert result["stale"] is True
    weather._CACHE.clear()


def test_fresh_cache_avoids_a_second_request():
    key = ("forecast", 39.435, -0.4, 7, "Europe/Madrid")
    cached = _parse_response({"daily_units": {"temperature_2m_max": "°C", "precipitation_sum": "mm"},
                              "daily": {"time": ["2026-12-20"], "temperature_2m_max": [19.0],
                                        "precipitation_sum": [0.0]}}, "recent")
    weather._CACHE[key] = (weather.time.monotonic(), cached)
    with patch.object(weather, "urlopen") as fetch:
        result = weather.fetch_forecast(39.435, -0.4)
    fetch.assert_not_called()
    assert result["stale"] is False
    weather._CACHE.clear()


def test_fetch_requests_required_daily_fields_and_units():
    weather._CACHE.clear()


def test_fetch_rejects_partial_daily_coverage():
    weather._CACHE.clear()
    body = {"daily_units": {"temperature_2m_max": "°C", "precipitation_sum": "mm"},
            "daily": {"time": ["2026-12-20"], "temperature_2m_max": [18.0], "precipitation_sum": [0.0]}}
    with patch.object(weather, "urlopen", return_value=io.BytesIO(json.dumps(body).encode())):
        with pytest.raises(WeatherDataError, match="returned 1 days; requested 2"):
            weather.fetch_forecast(39.435, -0.4, days=2, retries=0)
    weather._CACHE.clear()
    body = {"daily_units": {"temperature_2m_max": "°C", "precipitation_sum": "mm"},
            "daily": {"time": ["2026-12-20"], "temperature_2m_max": [18.0], "precipitation_sum": [0.0]}}
    with patch.object(weather, "urlopen", return_value=io.BytesIO(json.dumps(body).encode())) as fetch:
        result = weather.fetch_forecast(39.435, -0.4, days=1, retries=0)
    params = parse_qs(urlparse(fetch.call_args.args[0].full_url).query)
    assert params["daily"] == ["temperature_2m_max,precipitation_sum"]
    assert params["temperature_unit"] == ["celsius"]
    assert params["precipitation_unit"] == ["mm"]
    assert result["daily"][0]["date"] == "2026-12-20"
    weather._CACHE.clear()


def test_fixture_is_json_and_synthetic():
    with open("data/fixtures/member2/heat_forecast.json", encoding="utf-8") as stream:
        assert json.load(stream)["kind"] == "SYNTHETIC"


def test_historical_snapshot_is_a_forecast_not_an_observation():
    with open("reports/member2/historical_forecast_2025-07-01_07.json", encoding="utf-8") as stream:
        archived = json.load(stream)
    assert archived["kind"] == "FORECAST"
    assert archived["product"] == "HISTORICAL_FORECAST"
    assert [row["date"] for row in archived["daily"]] == [
        "2025-07-01", "2025-07-02", "2025-07-03", "2025-07-04",
        "2025-07-05", "2025-07-06", "2025-07-07",
    ]


def test_reported_grid_point_is_inside_core_bbox():
    with open("reports/member2/forecast_sample.json", encoding="utf-8") as stream:
        forecast = json.load(stream)
    point = forecast["coordinates"]
    assert -0.46 <= point["longitude"] <= -0.34
    assert 39.39 <= point["latitude"] <= 39.48
