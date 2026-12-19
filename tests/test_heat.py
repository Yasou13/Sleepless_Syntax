import json

import pytest

from resilience.hazards.heat import build_heat_scenario


TINY_CITY_FIXTURE = {
    "city_id": "tiny_city", "kind": "SYNTHETIC",
    "nodes": ["A", "B", "C", "D", "E", "F"],
    "node_coordinates": {
        "A": (-0.41, 39.44), "B": (-0.40, 39.44), "C": (-0.39, 39.44),
        "D": (-0.38, 39.44), "E": (-0.39, 39.45), "F": (-0.38, 39.45),
    },
    "edges": [
        ["A", "B", "0", "AB", 120], ["B", "A", "0", "AB", 120],
        ["B", "C", "0", "BC", 120], ["C", "B", "0", "BC", 120],
        ["B", "C", "1", "BC_ALT", 360], ["C", "B", "1", "BC_ALT", 360],
        ["C", "D", "0", "CD", 120], ["D", "C", "0", "CD", 120],
        ["C", "E", "0", "CE", 120], ["E", "C", "0", "CE", 120],
        ["E", "F", "0", "EF", 120],
    ],
    "demand": [["a", "A", 100], ["b", "B", 80], ["c", "C", 60], ["d", "D", 40],
               ["e", "E", 50], ["f", "F", 20], ["x", None, 10]],
    "facilities": [["H1", "D", "hospital"], ["H2", "F", "hospital"],
                   ["K1", "B", "cooling_candidate"], ["K2", "E", "cooling_candidate"]],
    "flood_closed_segments": ["BC", "BC_ALT", "CE"],
    "heat_weights": {key: 1.5 for key in ["a", "b", "c", "d", "e", "f", "x"]},
    "heat_candidate_ids": ["K1", "K2"], "threshold_s": 300, "budget_units": 1, "seed": 42,
}


@pytest.fixture
def heat_fixture():
    with open("data/fixtures/member2/heat_forecast.json", encoding="utf-8") as stream:
        forecast = json.load(stream)
    city = {**TINY_CITY_FIXTURE,
            "demand_ids": [row[0] for row in TINY_CITY_FIXTURE["demand"]]}
    return city, forecast


def test_uniform_weights_and_candidate_contract(heat_fixture):
    city, forecast = heat_fixture
    scenario = build_heat_scenario(city, forecast, threshold_c=32, alpha=0.5)
    assert scenario["kind"] == "SCENARIO"
    assert {row["weight"] for row in scenario["demand_weights"]} == {1.5}
    assert scenario["candidate_facility_ids"] == ["K1", "K2"]
    assert scenario["forecast"]["kind"] == "SYNTHETIC"
    assert scenario["input_kinds"] == {
        "forecast": "SYNTHETIC", "demand": "SYNTHETIC", "candidate_facilities": "SYNTHETIC"
    }


def test_local_fixture_matches_contract_population_and_ids():
    demand = TINY_CITY_FIXTURE["demand"]
    assert sum(row[2] for row in demand) == 360
    assert sum(row[2] for row in demand if row[1] is not None) == 350
    assert sum(row[2] for row in demand if row[1] is None) == 10
    assert [row[0] for row in TINY_CITY_FIXTURE["facilities"]] == ["H1", "H2", "K1", "K2"]


def test_exported_sample_separates_forecast_and_synthetic_inputs():
    with open("reports/member2/heat_scenario_sample.json", encoding="utf-8") as stream:
        scenario = json.load(stream)
    assert scenario["kind"] == "SCENARIO"
    assert scenario["input_kinds"] == {
        "forecast": "FORECAST", "demand": "SYNTHETIC", "candidate_facilities": "SYNTHETIC"
    }
    assert scenario["candidate_facility_ids"] == ["K1", "K2"]


def test_below_threshold_has_zero_excess(heat_fixture):
    city, forecast = heat_fixture
    forecast["daily"] = [{"date": "2026-12-19", "temperature_2m_max": 20.0}]
    scenario = build_heat_scenario(city, forecast, threshold_c=32)
    assert {row["weight"] for row in scenario["demand_weights"]} == {1.0}


def test_archived_forecast_keeps_forecast_provenance(heat_fixture):
    city, _ = heat_fixture
    with open("reports/member2/historical_forecast_2025-07-01_07.json", encoding="utf-8") as stream:
        archived = json.load(stream)
    scenario = build_heat_scenario(city, archived, threshold_c=32, alpha=0.5)
    assert scenario["forecast"]["product"] == "HISTORICAL_FORECAST"
    assert scenario["demand_weights"][0]["weight"] == pytest.approx(1.13)


def test_rejects_missing_provenance_or_candidates_are_not_invented(heat_fixture):
    city, forecast = heat_fixture
    forecast["kind"] = ""
    with pytest.raises(ValueError, match="provenance"):
        build_heat_scenario(city, forecast, threshold_c=32)
    forecast["kind"] = "SYNTHETIC"
    city["heat_candidate_ids"] = []
    assert build_heat_scenario(city, forecast, threshold_c=32)["candidate_facility_ids"] == []
