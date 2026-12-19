"""E05/E06: budget-benefit curve and minimum tried budget for a target, on exported plans."""
from __future__ import annotations

import json
from pathlib import Path

from resilience.action_plan import budget_benefit_curve, min_budget_for_target

DATA = Path(__file__).resolve().parents[1] / "web" / "public" / "data"


def _plans(rel):
    return json.loads((DATA / rel).read_text(encoding="utf-8"))["plans"]


def test_e05_barcelona_curve_marginal_gains_add_up():
    plans = _plans("barcelona_ciutat_vella/scenarios/heat/registry/results.json")
    curve = budget_benefit_curve(plans, 5.0, weighting="uniform", basis="official_registry")
    assert [r["budget_units"] for r in curve] == [0.0, 1.0, 3.0, 5.0, 10.0]
    assert abs(sum(r["marginal_gain_pop_est"] for r in curve) - curve[-1]["gain_pop_est"]) < 1e-6
    assert len(curve[3]["added_ids"]) == 2 and curve[3]["gain_pop_est"] > curve[2]["gain_pop_est"]
    assert all(r["unspent_units"] >= 0 for r in curve)


def test_e05_unspent_budget_is_visible_when_greedy_stops():
    plans = _plans("barcelona_ciutat_vella/scenarios/heat/registry/results.json")
    curve = budget_benefit_curve(plans, 10.0, weighting="uniform", basis="official_registry")
    assert curve[-1]["unspent_units"] > 0  # greedy found no further gain at 10 min


def test_e06_unreachable_target_has_no_saving_percentage():
    plans = _plans("valencia_south/scenarios/flood/cems_emsr773_aoi03_gra_v2_high/plans.json")
    reach = min_budget_for_target(plans, 30.0, 300.0)
    assert reach["min_tried_budget"]["greedy"] == 10.0
    assert reach["min_tried_budget"]["random"] is None
    assert reach["budget_saving_vs"]["random"] is None


def test_e06_reachable_target_reports_units_and_pct():
    plans = _plans("valencia_south/scenarios/flood/cems_emsr773_aoi03_gra_v2_high/plans.json")
    reach = min_budget_for_target(plans, 30.0, 80.0)
    g, r = reach["min_tried_budget"]["greedy"], reach["min_tried_budget"]["random"]
    assert g is not None and r is not None and g <= r
    assert reach["budget_saving_vs"]["random"]["units"] == r - g
