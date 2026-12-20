"""Final delivery reference values (docs/TESLIM_REFERANSI.md, plan items A02-A04).

These are regression checks for the current data release, not constants used by the app.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "web" / "public" / "data"
BCN = DATA / "barcelona_ciutat_vella" / "scenarios" / "heat" / "registry"


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _bcn_plan(weighting: str, budget: float, threshold_s: float = 300.0) -> dict:
    doc = _load(BCN / "results.json")
    return next(p for p in doc["plans"] if p["basis"] == "official_registry"
                and p["threshold_s"] == threshold_s and p["budget_units"] == budget and p["weighting"] == weighting)


@pytest.mark.parametrize("weighting,budget,gain,heat", [
    ("uniform", 0.0, 0.0, 0.0),
    ("uniform", 3.0, 1423.41, 1828.89),
    ("uniform", 5.0, 1975.79, 2538.71),
    ("heat_weighted", 5.0, 1952.43, 2647.11),
])
def test_a02_barcelona_acceptance_table(weighting, budget, gain, heat):
    p = _bcn_plan(weighting, budget)
    assert p["gain_pop_est"] == pytest.approx(gain, abs=0.01)
    assert p["reference_heat_gain_units"] == pytest.approx(heat, abs=0.01)


def test_a02_barcelona_context_values():
    p = _bcn_plan("uniform", 5.0)
    assert p["before"]["accessible_pop_est"] == pytest.approx(79641.29, abs=0.01)
    assert p["after"]["accessible_pop_est"] == pytest.approx(81617.08, abs=0.01)
    assert p["after"]["inaccessible_mapped_pop_est"] == pytest.approx(2381.35, abs=0.01)
    comp = {c["method"]: c for c in p["comparisons"]}
    assert comp["random"]["gain_accessible_pop_est"] == pytest.approx(369.74, abs=0.01)
    assert comp["cheapest"]["gain_accessible_pop_est"] == pytest.approx(391.01, abs=0.01)
    pair = next(r for r in _load(BCN / "results.json")["objective_comparison"]
                if r["basis"] == "official_registry" and r["threshold_s"] == 300 and r["budget_units"] == 5)
    assert len(pair["only_uniform"]) == 1 and len(pair["only_heat"]) == 1
    # Differences are computed from unrounded values.
    assert pair["delta_pop_heat_minus_uniform"] == pytest.approx(-23.37, abs=0.01)
    assert pair["delta_reference_heat_units_heat_minus_uniform"] == pytest.approx(108.40, abs=0.01)


def test_a02_plan_file_and_screen_source_agree():
    """plans.json and results.json (panel source) carry the same numbers for both objectives (A02)."""
    doc = _load(BCN / "plans.json")
    plans = doc["plans"]
    assert {p["weighting"] for p in plans} == {"uniform", "heat_weighted"} and doc["default_weighting"] == "uniform"
    for p in plans:
        r = _bcn_plan(p["weighting"], p["budget_units"], p["threshold_s"])
        assert p["chosen_ids"] == r["chosen_ids"]
        assert p["after"]["accessible_pop_est"] == pytest.approx(r["after"]["accessible_pop_est"], abs=1e-6)
        assert p["reference_heat_gain_units"] == pytest.approx(r["reference_heat_gain_units"], abs=1e-6)
    # Readers that take the first plan for a budget and threshold still get the population plan.
    for t in doc["thresholds_min"]:
        for b in doc["budgets"]:
            first = next(p for p in plans if p["threshold_min"] == t and p["budget_units"] == b)
            assert first["weighting"] == "uniform"


def _scenario_plan(path: Path, threshold: float, budget: float) -> dict:
    return next(p for p in _load(path)["plans"] if p["threshold_min"] == threshold and p["budget_units"] == budget)


def _gains(plan: dict) -> dict:
    return {c["method"]: c.get("gain_accessible_pop_est") for c in plan["comparisons"]}


def test_a03_manisa_ready_plan():
    p = _scenario_plan(DATA / "manisa_center/scenarios/earthquake/manisa_m65_manisa_fayi/plans.json", 30, 10)
    loss = p["before"]["accessible_pop_est"] - p["disrupted"]["accessible_pop_est"]
    assert loss == pytest.approx(5312.46, abs=0.01)
    assert _gains(p)["greedy"] == pytest.approx(1589.80, abs=0.01)
    assert p["candidate_count"] == 32


def test_a04_valencia_center_tie_and_high_impact_split():
    base = DATA / "valencia_south/scenarios/flood"
    mid = _gains(_scenario_plan(base / "cems_emsr773_aoi03_gra_v2_medium/plans.json", 30, 10))
    assert mid["greedy"] == pytest.approx(11.64, abs=0.01)
    assert mid["greedy"] == pytest.approx(mid["random"]) == pytest.approx(mid["cheapest"])
    high = _gains(_scenario_plan(base / "cems_emsr773_aoi03_gra_v2_high/plans.json", 30, 10))
    assert high["greedy"] == pytest.approx(335.49, abs=0.01)
    assert high["cheapest"] == pytest.approx(128.28, abs=0.01)
    assert high["random"] == pytest.approx(83.46, abs=0.01)
    assert high["exhaustive"] is None


def test_a01_reference_doc_lists_every_interactive_city():
    doc = (ROOT / "docs" / "TESLIM_REFERANSI.md").read_text(encoding="utf-8")
    for name in ("Barcelona", "València", "Manisa", "İstanbul", "Cape Town", "Atlasova"):
        assert name in doc
    assert "SENTETİK" in doc
