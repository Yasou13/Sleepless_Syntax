"""Regression coverage for publishing identities only after a complete like-for-like check."""
import pytest

from resilience.plan import identity_with_selection, result_identity
from scripts.annotate_plan_identity import comparison_issue


def plan_pair():
    ready = {"before": {"accessible_pop_est": 100.04}, "disrupted": {"accessible_pop_est": 75.04},
             "after": {"accessible_pop_est": 91.04}, "spent_units": 2, "chosen_ids": ["A", "B"], "status": "complete"}
    live = {"before_accessible_pop_est": 100.0, "disrupted_accessible_pop_est": 75.0,
            "after_accessible_pop_est": 91.0, "spent_units": 2, "plan_status": "complete",
            "steps": [{"intervention_id": "A"}, {"intervention_id": "B"}]}
    return ready, live


def test_verified_plan_accepts_output_rounding():
    ready, live = plan_pair()
    assert comparison_issue(ready, live, 200) is None


@pytest.mark.parametrize(("field", "value", "issue"), [
    ("before_accessible_pop_est", 120, "before_pop_diff"),
    ("disrupted_accessible_pop_est", 65, "disrupted_pop_diff"),
    ("spent_units", 3, "spent_units_diff"),
    ("steps", [{"intervention_id": "B"}, {"intervention_id": "A"}], "ordered_candidates_differ"),
    ("plan_status", "timeout", "plan_status"),
])
def test_equal_final_population_does_not_hide_different_inputs_or_partial_run(field, value, issue):
    ready, live = plan_pair()
    modified = {**live, field: value}
    assert issue in comparison_issue(ready, modified, 200)


def test_scope_unavailable_is_recorded_without_requiring_access_fields():
    ready, _ = plan_pair()
    assert comparison_issue(ready, {"code": "population_scope_unavailable"}, 409)["status"] == 409


def test_different_completed_search_orders_do_not_share_an_identity():
    kwargs = {"method": "greedy", "data_version": "scope", "seed": 42, "threshold_s": 900,
              "budget_units": 2, "candidate_costs": {"A": 1, "B": 1}}
    original = result_identity(**kwargs)
    first = result_identity(**kwargs, chosen_ids=["A", "B"])
    assert first == identity_with_selection(original, ["A", "B"])
    assert first["identity_sha256"] != result_identity(**kwargs, chosen_ids=["B", "A"])["identity_sha256"]
