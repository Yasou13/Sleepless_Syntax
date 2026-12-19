"""Faz 4: SPI, reservoir levels, time to level, drought scenario -> plan() -> steps (SYNTHETIC)."""
from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from resilience.evaluate import validate_plan_result
from resilience.forecast import PersistenceSeasonalForecaster, forecast_series
from resilience.hazards.drought import (
    _gamma_p, attach_deadlines, build_drought_scenario, classify_level, drought_status, load_water_points, spi,
    time_to_level,
)
from resilience.optimize import plan
from resilience.schema import dumps_strict
from resilience.sources.city import load_city
from resilience.sources.rainfall import load_rainfall_csv, load_reservoir_levels, load_reservoirs

ROOT = Path(__file__).resolve().parents[1]
GRID = ROOT / "data" / "fixtures" / "grid_city"
INPUTS = GRID / "inputs"


@pytest.fixture(scope="module")
def inputs():
    rain = load_rainfall_csv(INPUTS / "rainfall_monthly.csv")
    levels = load_reservoir_levels(INPUTS / "reservoir_levels.csv", load_reservoirs(INPUTS / "reservoirs.csv"))
    return rain, levels


def test_gamma_p_matches_exponential_case():
    # P(1, x) = 1 - exp(-x)
    for x in (0.1, 1.0, 3.0, 10.0):
        assert _gamma_p(1.0, x) == pytest.approx(1 - math.exp(-x), rel=1e-9)


def test_spi_is_standardized_and_detects_dry_spell(inputs):
    rain, _ = inputs
    values = [r["spi_3"] for r in spi(rain["rows"], 3) if r["spi_3"] is not None]
    mean = sum(values) / len(values)
    assert abs(mean) < 0.2
    assert values[-1] < -1.0  # last 20 SYNTHETIC months are dry


def test_levels_and_time_to_level():
    assert classify_level(60) == "normal" and classify_level(40) == "dikkat"
    assert classify_level(20) == "alarm" and classify_level(10) == "acil"
    fc = {"dates": ["2026-01", "2026-02", "2026-03"], "horizon": 3,
          "quantiles": {"0.1": [35, 28, 20], "0.5": [40, 33, 29], "0.9": [45, 40, 38]}}
    out = time_to_level(fc, 30)
    assert out["pessimistic"] == {"months": 2, "month": "2026-02"}
    assert out["median"]["months"] == 3 and out["optimistic"] is None


def test_persistence_seasonal_forecaster_bounds():
    series = [(f"{2000 + i // 12}-{i % 12 + 1:02d}", 50 + 10 * math.sin(i / 2)) for i in range(60)]
    out = forecast_series(series, 4, forecaster=PersistenceSeasonalForecaster(), clip_min=0, clip_max=100)
    assert out["model"] == "persistence_seasonal" and len(out["point"]) == 4


def test_drought_end_to_end_plan(inputs):
    rain, levels = inputs
    city = load_city(GRID)
    status = drought_status(rain, levels, use_timesfm=False)
    assert status["readiness"] == "READY"
    assert status["fill_backtest"]["rows"] and "çalıştırılmadı" in status["fill_backtest"]["verdict"]
    scenario = build_drought_scenario(city.city_id, status, [c.cell_id for c in city.core_demand()],
                                      [f.facility_id for f in city.facilities_of("water_point_candidate")])
    assert scenario["hazard_type"] == "drought" and scenario["planning_level"] in {"alarm", "acil"}
    result = attach_deadlines(plan(city, scenario, 3, 600), status)
    validate_plan_result(result)
    assert result["service_type"] == "water" and result["hazard_type"] == "drought"
    assert result["spent_units"] <= 3
    gains = {r["method"]: r.get("gain_accessible_pop_est") for r in result["comparisons"]}
    assert gains["greedy"] >= gains["random"]
    steps = result["steps"]
    assert steps and steps[-1]["cumulative_pop_est"] == pytest.approx(
        result["after"]["accessible_pop_est"] - result["before"]["accessible_pop_est"])
    assert all(s["deadline_month"] == result["drought_deadline_month"] for s in steps)
    text = json.dumps(result, ensure_ascii=False).lower()
    assert "litre" not in text.replace("litre/kişi ihtiyacı", "")
    dumps_strict(status)
    dumps_strict(result)


def test_degraded_and_missing(inputs):
    rain, _ = inputs
    degraded = drought_status(rain, None, use_timesfm=False)
    assert degraded["readiness"] == "DEGRADED" and "fill_forecast" not in degraded
    assert drought_status(None, None)["readiness"] == "MISSING"
    with pytest.raises(ValueError):
        build_drought_scenario("x", {"readiness": "MISSING", "reason": "r"}, [], [])
    scenario = build_drought_scenario("x", degraded, ["a"], ["W1"])
    assert scenario["planning_level"] == "alarm"  # SPI-3 <= -1.5 in the SYNTHETIC dry spell


def test_water_points_geojson_loader(tmp_path):
    city = load_city(GRID)
    path = tmp_path / "water_points.geojson"
    path.write_text(json.dumps({"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": {"type": "Point", "coordinates": [0.01, 0.01]},
         "properties": {"facility_id": "WPX", "type": "water_point_candidate", "cost_units": 1, "source": "SYNTHETIC"}},
    ]}), encoding="utf-8")
    [fac] = load_water_points(path, city)
    assert fac.walk_node_id is not None and fac.type == "water_point_candidate"
