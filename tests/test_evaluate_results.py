import json
from copy import deepcopy

import pytest

from resilience.evaluate import GAIN_LABEL
from resilience.optimize import plan
from resilience.ui.results import build_baseline_comparison, build_kpi_cards, build_results_view, render_results
from tests.test_access import tiny_city
from tests.test_optimize import flood_scenario
from tests.test_optimize_flood import tiny_impacts
from tests.test_optimize_heat import heat_scenario


@pytest.fixture
def flood_result(tiny_city):
    return plan(tiny_city, flood_scenario(tiny_city, tiny_impacts(tiny_city)), 1, 300)


@pytest.fixture
def heat_result(tiny_city):
    return plan(tiny_city, heat_scenario(tiny_city), 1, 300)


def _cards(view):
    return {card["key"]: card for card in view["kpi_cards"]}


def _comparison(view, method):
    return next(row for row in view["comparisons"] if row["method"] == method)


def test_flood_view_uses_actual_plan_result_and_preserves_sources(flood_result):
    original = deepcopy(flood_result)
    view = build_results_view(flood_result)
    cards = _cards(view)
    assert view["city_id"] == "tiny_city"
    assert view["source_kinds"] == ["SCENARIO", "SYNTHETIC"]
    assert cards["accessible_pop_est"]["value"] == flood_result["after"]["accessible_pop_est"] == 250
    assert cards["access_loss"]["value"] == 80
    assert cards["gain_accessible_pop_est"]["label"] == GAIN_LABEL
    assert cards["gain_accessible_pop_est"]["value"] == flood_result["gain_accessible_pop_est"] == 80
    assert cards["coverage_all_core"]["value"] == pytest.approx(100 * 250 / 360)
    assert cards["spent_units"]["value"] == 1
    assert cards["random_gain_difference"]["value"] == 56
    assert all("Sentetik gösterim" in card["context"] and "SYNTHETIC" in card["context"] for card in cards.values())
    assert [row["stage"] for row in view["stages"]] == ["before", "disrupted", "restored"]
    assert [row["accessible_pop_est"] for row in view["stages"]] == [250, 170, 250]
    assert [row["mean_travel_time_min"] for row in view["stages"]] == [
        flood_result[name]["travel_time_reachable_s"] / 60 for name in ("before", "disrupted", "after")
    ]
    assert [row["Erişim (%)"] for row in view["coverage_chart"]] == pytest.approx([100 * 250 / 360, 100 * 170 / 360, 100 * 250 / 360])
    random_row = _comparison(view, "random")
    assert random_row["completed_runs"] == random_row["requested_runs"] == 10
    assert random_row["gain_accessible_pop_est"] == 24
    assert random_row["min_gain_accessible_pop_est"] == 0
    assert random_row["max_gain_accessible_pop_est"] == 80
    assert view["chosen_ids"] == flood_result["chosen_ids"]
    assert flood_result == original


def test_heat_view_keeps_weighted_units_separate(heat_result):
    view = build_results_view(heat_result)
    cards = _cards(view)
    assert view["capacity_model"] == "uncapacitated"
    assert cards["accessible_pop_est"]["value"] == 330
    assert cards["accessible_pop_est"]["unit"] == "kişi"
    assert cards["weighted_accessible_pop_est"]["value"] == 495
    assert cards["weighted_accessible_pop_est"]["unit"] == "öncelik birimi"
    assert cards["weighted_gain_accessible_pop_est"]["value"] == 495
    assert cards["weighted_coverage"]["value"] == pytest.approx(100 * 495 / 540)
    assert cards["random_gain_difference"]["value"] == 75
    assert view["stages"][-1]["weighted_accessible_pop_est"] == 495
    assert _comparison(view, "random")["weighted_gain_accessible_pop_est"] == 420
    assert _comparison(view, "random")["gain_accessible_pop_est"] == 280
    assert _comparison(view, "random")["min_weighted_gain_accessible_pop_est"] == 345
    assert _comparison(view, "random")["max_weighted_gain_accessible_pop_est"] == 495


def test_empty_population_keeps_null_metrics_out_of_charts(tiny_city):
    tiny_city["demand"] = []
    result = plan(tiny_city, flood_scenario(tiny_city, tiny_impacts(tiny_city)), 0, 300)
    view = build_results_view(result)
    cards = _cards(view)
    assert cards["accessible_pop_est"]["value"] == 0
    assert cards["coverage_all_core"]["value"] is None
    assert cards["coverage_all_core"]["display"] == "—"
    assert view["coverage_chart"] == []
    assert view["travel_time_chart"] == []
    assert all(row["mean_travel_time_min"] is None for row in view["stages"])


def test_incomplete_random_and_skipped_exact_never_render_fabricated_means(tiny_city):
    result = plan(tiny_city, flood_scenario(tiny_city, tiny_impacts(tiny_city)), 1, 300, time_budget_s=0)
    random_row = next(row for row in result["comparisons"] if row["method"] == "random")
    # Even if an incomplete report contains a partial numeric mean, it is not displayable as the full baseline.
    random_row["gain_accessible_pop_est"] = 20
    random_row["mean_gain_accessible_pop_est"] = 20
    result["comparisons"][-1] = {"method": "exhaustive", "status": "skipped", "runtime_s": 0,
                                 "stop_reason": "candidate_limit_exceeded"}
    view = build_results_view(result)
    assert _comparison(view, "random")["status"] == "timeout"
    assert _comparison(view, "random")["gain_accessible_pop_est"] is None
    assert _comparison(view, "random")["completed_runs"] == 0
    assert _comparison(view, "exhaustive")["status"] == "skipped"
    assert _comparison(view, "exhaustive")["gain_accessible_pop_est"] is None
    assert _cards(view)["random_gain_difference"]["value"] is None


def test_missing_comparison_rows_and_stage_provenance_use_explicit_unknowns(flood_result):
    flood_result["comparisons"] = []
    flood_result["after"].pop("source_kinds")
    view = build_results_view(flood_result)
    assert build_baseline_comparison(flood_result) == []
    assert view["stages"][-1]["source_kinds"] == flood_result["source_kinds"]
    card = next(card for card in build_kpi_cards(flood_result) if card["key"] == "random_gain_difference")
    assert card["value"] is None
    assert card["display"] == "—"


def test_inconsistent_random_seed_count_does_not_show_a_complete_average(flood_result):
    random_row = next(row for row in flood_result["comparisons"] if row["method"] == "random")
    random_row["completed_runs"] = 5
    view = build_results_view(flood_result)
    assert _comparison(view, "random")["status_label"] == "Eksik seed verisi"
    assert _comparison(view, "random")["gain_accessible_pop_est"] is None
    assert _cards(view)["random_gain_difference"]["value"] is None


def test_missing_plan_result_warns_without_default_values():
    class WarningSink:
        def __init__(self):
            self.messages = []

        def warning(self, message):
            self.messages.append(message)

    sink = WarningSink()
    assert render_results(None, st=sink) is None
    assert "eksik veya geçersiz" in sink.messages[0]


@pytest.mark.parametrize("fixture_name", ["flood_result", "heat_result"])
def test_live_streamlit_renderer_from_plan_fixture(request, fixture_name):
    app_test = pytest.importorskip("streamlit.testing.v1").AppTest
    result = request.getfixturevalue(fixture_name)
    script = ("import json\nfrom resilience.ui.results import render_results\n"
              f"render_results(json.loads({json.dumps(result, allow_nan=False)!r}))\n")
    app = app_test.from_string(script).run(timeout=30)
    assert not app.exception
    assert len(app.dataframe) == 2
    assert any(metric.label == GAIN_LABEL for metric in app.metric)
    assert any("Sentetik gösterim" in caption.value for caption in app.caption)
    if fixture_name == "heat_result":
        assert any("495,0 öncelik birimi" == metric.value for metric in app.metric)
        assert any("uncapacitated" in caption.value for caption in app.caption)
    else:
        assert any("250 kişi" == metric.value for metric in app.metric)
