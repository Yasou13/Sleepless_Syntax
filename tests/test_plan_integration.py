"""Üç rolün gerçek modülleriyle uçtan uca entegrasyon testi (stub yok, offline).

Zincir: load_city (Kişi 1) -> sel / ısı senaryosu (Kişi 1 / Kişi 2) -> plan (Kişi 3)
-> sonuç görünümü (Kişi 3 results) ve harita katmanları (Kişi 1 map_data).
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from resilience.evaluate import validate_plan_result
from resilience.hazards.heat import build_heat_scenario
from resilience.optimize import plan
from resilience.schema import dumps_strict
from resilience.sources.city import load_city, load_flood_scenario
from resilience.ui.map_data import map_layers
from resilience.ui.results import build_results_view

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "data" / "fixtures" / "tiny_city"
FLOOD = FIXTURE / "hazards" / "flood" / "tiny_flood.json"
HEAT_FORECAST = ROOT / "data" / "fixtures" / "member2" / "heat_forecast.json"


@pytest.fixture(scope="module")
def city():
    return load_city(FIXTURE)


@pytest.fixture(scope="module")
def flood(city):
    load_flood_scenario(FLOOD, city)
    return json.loads(FLOOD.read_text(encoding="utf-8"))


def _conserved(metrics):
    return metrics["total_pop"] == pytest.approx(
        metrics["accessible_pop_est"] + metrics["inaccessible_mapped_pop_est"] + metrics["unmapped_pop"])


def test_flood_chain_matches_frozen_fixture(city, flood):
    result = plan(city, flood, budget_units=1, threshold_s=300, method="greedy", seed=42)
    validate_plan_result(result)
    assert result["before"]["total_pop"] == 360
    assert result["before"]["mapped_pop"] == 350
    assert result["before"]["unmapped_pop"] == 10
    assert result["before"]["accessible_pop_est"] == 250
    assert result["disrupted"]["accessible_pop_est"] == 170
    assert result["after"]["accessible_pop_est"] == 250
    assert result["chosen_ids"] == ["BC"]
    assert result["spent_units"] <= result["budget_units"]
    for stage in ("before", "disrupted", "after"):
        assert _conserved(result[stage]), stage
    dumps_strict(result)  # NaN/Infinity yok


def test_flood_plan_is_seed_deterministic(city, flood):
    a = plan(city, flood, 1, 300, method="random", seed=7)
    b = plan(city, flood, 1, 300, method="random", seed=7)
    assert a["chosen_ids"] == b["chosen_ids"]
    assert a["after"]["accessible_pop_est"] == b["after"]["accessible_pop_est"]


@pytest.mark.parametrize("budget", [0, 1, 2, 3])
def test_budget_never_exceeded(city, flood, budget):
    for method in ("greedy", "random", "cheapest", "exhaustive"):
        result = plan(city, flood, budget, 300, method=method, seed=42)
        assert result["spent_units"] <= budget, method
        for row in result["comparisons"]:
            if row.get("spent_units") is not None:
                assert row["spent_units"] <= budget, (method, row["method"])


def test_flood_result_renders_in_results_view(city, flood):
    view = build_results_view(plan(city, flood, 1, 300))
    assert view["city_id"] == "tiny_city"
    assert [row["accessible_pop_est"] for row in view["stages"]] == [250, 170, 250]


def test_map_layers_accept_same_scenario(city, flood):
    layers = map_layers(city, load_flood_scenario(FLOOD, city))
    dumps_strict(layers)
    assert layers["edge_impacts"]["features"], "sel etkileri haritada görünmeli"


def test_heat_chain_with_member2_scenario(city):
    forecast = json.loads(HEAT_FORECAST.read_text(encoding="utf-8"))
    heat_city = {"city_id": city.city_id, "kind": "SYNTHETIC"}
    scenario = build_heat_scenario(
        heat_city, forecast, threshold_c=32, alpha=0.5, seed=42,
        demand_ids=[c.cell_id for c in city.core_demand()],
        candidate_ids=[f.facility_id for f in city.facilities_of("cooling_candidate")])
    result = plan(city, scenario, budget_units=1, threshold_s=300, method="greedy", seed=42)
    validate_plan_result(result)
    assert set(result["chosen_ids"]) <= {"K1", "K2"}
    assert result["spent_units"] <= 1
    for stage in ("before", "after"):
        assert _conserved(result[stage]), stage
    dumps_strict(result)
