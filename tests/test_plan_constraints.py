"""E04: candidate exclusion and pinning on the Atlasova fixture (network) and grid city heat (coverage)."""
from __future__ import annotations

from pathlib import Path

import pytest

from resilience.plan import PinnedOverBudgetError, plan
from resilience.sources.city import flood_scenario_paths, load_city, load_flood_scenario
from tests.test_access import tiny_city  # noqa: F401  (pytest fixture)

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def atlasova():
    city = load_city(ROOT / "configs" / "atlasova.yaml")
    path = next(p for p in flood_scenario_paths(city) if "orta" in p.stem)
    return city, load_flood_scenario(path, city)


def test_e04_excluded_candidate_is_never_chosen(atlasova):
    city, sc = atlasova
    base = plan(city, sc, 4.0, 600.0, time_budget_s=4.0)
    assert base["chosen_ids"], "fixture should choose something"
    rejected = base["chosen_ids"][0]
    res = plan(city, sc, 4.0, 600.0, time_budget_s=4.0, exclude_candidates=[rejected])
    assert rejected not in res["chosen_ids"]
    assert rejected in res["user_excluded_candidates"]
    for row in res["comparisons"]:
        assert rejected not in (row.get("chosen_ids") or [])


def test_e04_pinned_over_budget_gives_a_reason(atlasova):
    city, sc = atlasova
    with pytest.raises(PinnedOverBudgetError, match="bütçeyi"):
        plan(city, sc, 0.0, 600.0, time_budget_s=4.0, pin_candidates=["ATL-S001"])


def test_e04_pinned_candidate_comes_first_and_budget_is_shared(atlasova):
    city, sc = atlasova
    res = plan(city, sc, 4.0, 600.0, time_budget_s=4.0, pin_candidates=["ATL-S002"])
    assert res["chosen_ids"][0] == "ATL-S002" and res["steps"][0]["pinned"] is True
    assert res["spent_units"] <= 4.0 + 1e-9
    assert "ATL-S002" not in res["chosen_ids"][1:]


def test_e04_pin_unknown_segment_is_rejected(atlasova):
    city, sc = atlasova
    with pytest.raises(ValueError, match="kapalı bir yol segmenti değil"):
        plan(city, sc, 4.0, 600.0, pin_candidates=["NOPE"])


def test_e04_heat_excluded_candidate_is_never_chosen(tiny_city):
    from tests.test_optimize_heat import heat_scenario
    sc = heat_scenario(tiny_city)
    base = plan(tiny_city, sc, 1.0, 300.0)
    if not base["chosen_ids"]:
        pytest.skip("fixture chooses nothing at budget 1")
    rejected = base["chosen_ids"][0]
    res = plan(tiny_city, sc, 1.0, 300.0, exclude_candidates=[rejected])
    assert rejected not in res["chosen_ids"]
    assert res["excluded_candidates"][rejected] == "excluded_by_user"


def test_o7_pinned_output_fields_are_consistent(atlasova):
    city, sc = atlasova
    res = plan(city, sc, 4.0, 600.0, time_budget_s=4.0, pin_candidates=["ATL-S002"])
    pinned = [s for s in res["steps"] if s.get("pinned")]
    assert all(s["gain_pop_est"] is None and s["gain_scope"] == "pinned_set" for s in pinned)
    assert res["remaining_budget_units"] == pytest.approx(4.0 - res["pinned_cost_units"])
    assert res["spent_units"] == pytest.approx(res["pinned_cost_units"] + res["remaining_spent_units"])
    assert res["comparisons_scope"]["budget_units"] == pytest.approx(res["remaining_budget_units"])
    rest = [s for s in res["steps"] if not s.get("pinned") and s.get("cumulative_pop_est") is not None]
    if rest:
        total = res["after"]["accessible_pop_est"] - res["disrupted"]["accessible_pop_est"]
        assert rest[-1]["cumulative_pop_est"] == pytest.approx(total, abs=1.0)


def test_e04_heat_pinned_candidate_comes_first_and_budget_is_shared(tiny_city):
    from tests.test_optimize_heat import heat_scenario
    sc = heat_scenario(tiny_city)
    free = plan(tiny_city, sc, 2.0, 300.0)
    cands = list(free["candidate_coverage"])
    pin = next((c for c in cands if c not in free["chosen_ids"]), cands[0])
    res = plan(tiny_city, sc, 2.0, 300.0, pin_candidates=[pin])
    assert res["chosen_ids"][0] == pin and res["steps"][0]["pinned"] is True
    assert res["steps"][0]["gain_pop_est"] is None and res["steps"][0]["gain_scope"] == "pinned_set"
    assert pin not in res["chosen_ids"][1:]
    assert res["spent_units"] <= 2.0 + 1e-9
    assert res["spent_units"] == pytest.approx(res["pinned_cost_units"] + res["remaining_spent_units"])
    assert res["comparisons_scope"]["budget_units"] == pytest.approx(res["remaining_budget_units"])
    total = res["after"]["accessible_pop_est"] - res["before"]["accessible_pop_est"]
    rest = [s for s in res["steps"] if not s.get("pinned")]
    expected_last = rest[-1]["cumulative_pop_est"] if rest else res["pinned_gain_pop_est"]
    assert expected_last == pytest.approx(total, abs=1e-6)


def test_e04_heat_pinned_over_budget_gives_a_reason(tiny_city):
    from tests.test_optimize_heat import heat_scenario
    sc = heat_scenario(tiny_city)
    cand = next(iter(plan(tiny_city, sc, 1.0, 300.0)["candidate_coverage"]))
    with pytest.raises(PinnedOverBudgetError, match="bütçeyi"):
        plan(tiny_city, sc, 0.0, 300.0, pin_candidates=[cand])
    with pytest.raises(ValueError, match="aday listesinde"):
        plan(tiny_city, sc, 1.0, 300.0, pin_candidates=["NOPE"])
