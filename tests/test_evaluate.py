import json
import socket
import subprocess
import sys
from copy import deepcopy
from pathlib import Path
from types import ModuleType

import networkx as nx
import pytest

from resilience.cli import build_fixture, main
from resilience.evaluate import (
    GAIN_LABEL,
    POPULATION_ASSUMPTION,
    equity_proxy,
    regional_equity,
    sensitivity_analysis,
    stage_comparison,
    validate_plan_result,
    validate_report,
)
from resilience.optimize import plan
from tests.test_access import tiny_city
from tests.test_optimize import flood_scenario
from tests.test_optimize_flood import tiny_impacts


@pytest.fixture
def reference(tiny_city):
    scenario = flood_scenario(tiny_city, tiny_impacts(tiny_city))
    return plan(tiny_city, scenario, 5, 300)


def test_cli_fixture_matches_frozen_v2_fixture(tiny_city):
    """CLI fixture mode loads data/fixtures/tiny_city through the shared loader; it must equal the frozen spec."""
    city, scenario, regions = build_fixture()

    def edges(graph):
        return {(u, v, k, d["physical_segment_id"], float(d["travel_time_s"]))
                for u, v, k, d in graph.edges(keys=True, data=True)}

    for network in ("drive", "walk"):
        assert edges(getattr(city, network)) == edges(tiny_city[network])
        assert set(getattr(city, network).nodes) == set(tiny_city[network].nodes)
    assert city.city_id == tiny_city["city_id"] and city.manifest.kind == tiny_city["kind"]
    assert {(c.cell_id, c.drive_node_id, c.walk_node_id, c.pop_est) for c in city.demand} == {
        (c["cell_id"], c["drive_node_id"], c["walk_node_id"], c["pop_est"]) for c in tiny_city["demand"]}
    assert {(f.facility_id, f.type, f.drive_node_id, f.cost_units) for f in city.facilities} == {
        (f["facility_id"], f["type"], f["drive_node_id"], f["cost_units"]) for f in tiny_city["facilities"]}
    fields = ("u", "v", "key", "physical_segment_id", "status", "multiplier", "reopen_cost_units")
    assert {tuple(edge[field] for field in fields) for edge in scenario["edge_impacts"]} == {
        tuple(edge[field] for field in fields) for edge in tiny_impacts(tiny_city)
    }
    assert scenario["kind"] == "SCENARIO"
    assert set(regions) == {cell["cell_id"] for cell in tiny_city["demand"]}


def test_stage_table_reads_actual_plan_metrics(reference):
    validate_plan_result(reference)
    rows = stage_comparison(reference)
    assert [row["stage"] for row in rows] == ["before", "disrupted", "restored"]
    assert [row["accessible_pop_est"] for row in rows] == [250, 170, 250]
    assert [row["inaccessible_mapped_pop_est"] for row in rows] == [100, 180, 100]
    assert [row["unmapped_pop"] for row in rows] == [10, 10, 10]
    assert [row["spent_units"] for row in rows] == [0, 0, 1]
    assert rows[2]["coverage_all_core"] == pytest.approx(250 / 360)
    assert rows[2]["source_kinds"] == ["SCENARIO", "SYNTHETIC"]
    assert rows[2]["travel_time_reachable_s"] == reference["after"]["travel_time_reachable_s"]


@pytest.mark.parametrize(("field", "value", "error"), [
    ("schema_version", "1", "schema_version"),
    ("kind", "OBSERVED", "kind"),
    ("budget_units", "5", "budget_units"),
    ("spent_units", 6, "exceeds budget"),
    ("chosen_ids", ["BC", "BC"], "chosen_ids"),
    ("source_kinds", ["invented"], "source_kinds"),
])
def test_schema_and_budget_validation(reference, field, value, error):
    reference[field] = value
    with pytest.raises(ValueError, match=error):
        validate_plan_result(reference)


def test_missing_required_metric_and_inconsistent_population(reference):
    broken = deepcopy(reference)
    broken["after"].pop("weighted_coverage")
    with pytest.raises(ValueError, match="weighted_coverage"):
        validate_plan_result(broken)
    broken = deepcopy(reference)
    broken["after"]["unmapped_pop"] = 11
    with pytest.raises(ValueError, match="population conservation"):
        validate_plan_result(broken)
    broken = deepcopy(reference)
    broken["after"]["coverage_all_core"] = 0.1
    with pytest.raises(ValueError, match="coverage_all_core"):
        validate_plan_result(broken)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_nonfinite_nested_values_rejected(reference, value):
    reference["after"]["cell_access"]["a"]["travel_time_s"] = value
    with pytest.raises(ValueError, match="JSON"):
        validate_plan_result(reference)


def test_sensitivity_sweeps_replan_without_mutating_fixture(tiny_city, reference):
    scenario = flood_scenario(tiny_city, tiny_impacts(tiny_city))
    original_graph = deepcopy(tiny_city["drive"])
    original_demand = deepcopy(tiny_city["demand"])
    original_scenario = deepcopy(scenario)
    sensitivity = sensitivity_analysis(tiny_city, scenario, reference)
    rows = {(row["dimension"], row["value"]): row for row in sensitivity["rows"]}
    assert sensitivity["kind"] == "SCENARIO"
    assert sensitivity["design"] == "one_factor_at_a_time"
    assert sensitivity["population_assumption"] == POPULATION_ASSUMPTION
    assert len(rows) == 11

    for minutes in (15, 30, 60):
        row = rows["threshold_min", minutes]
        assert row["threshold_s"] == minutes * 60
        assert row["budget_units"] == 5
        assert row["restored_accessible_pop_est"] == 350
        assert row["gain_accessible_pop_est"] == 180
    for budget in (1, 3, 5):
        row = rows["budget_units", budget]
        assert row["budget_units"] == budget
        assert row["threshold_s"] == 300
        assert row["chosen_ids"] == ["BC"]
        assert row["gain_accessible_pop_est"] == 80

    low, medium, high = (rows["impact_level", level] for level in ("low", "medium", "high"))
    assert [row["disrupted_accessible_pop_est"] for row in (low, medium, high)] == [250, 170, 170]
    assert [row["gain_accessible_pop_est"] for row in (low, medium, high)] == [0, 0, 80]
    assert low["chosen_ids"] == medium["chosen_ids"] == []
    assert high["chosen_ids"] == ["BC"]
    assert low["scenario_id"].endswith("_low")
    assert high["scenario_id"].endswith("_high")

    for factor, total, gain in ((0.8, 288, 64), (1.2, 432, 96)):
        row = rows["population_factor", factor]
        assert row["population_factor"] == factor
        assert row["total_pop"] == pytest.approx(total)
        assert row["gain_accessible_pop_est"] == pytest.approx(gain)
        assert row["coverage_all_core"] == pytest.approx(250 / 360)
        assert row["source_kinds"] == ["SCENARIO", "SYNTHETIC"]
    assert sensitivity["ranges"]["population_factor"] == {
        "min_gain_accessible_pop_est": 64, "max_gain_accessible_pop_est": 96, "complete_runs": 2,
    }
    assert all(row["status"] == "complete" and row["spent_units"] <= row["budget_units"] for row in rows.values())
    assert tiny_city["demand"] == original_demand
    assert scenario == original_scenario
    assert nx.utils.graphs_equal(tiny_city["drive"], original_graph)
    json.dumps(sensitivity, allow_nan=False)


def test_sensitivity_preserves_reference_search_controls(tiny_city):
    scenario = flood_scenario(tiny_city, tiny_impacts(tiny_city))
    reference = plan(tiny_city, scenario, 5, 300, max_candidates=1, time_budget_s=3)
    rows = sensitivity_analysis(tiny_city, scenario, reference)["rows"]
    assert all(row["candidate_limit"] == 1 and row["time_budget_s_per_method"] == 3 for row in rows)
    assert all(len(row["candidate_ids"]) <= 1 for row in rows)


def test_regional_equity_includes_unmapped_population(reference):
    city, _, regions = build_fixture()
    equity = equity_proxy(city, reference, regions, region_basis="SYNTHETIC bölgeler")
    assert equity["label"] == "erişim açısından dezavantajlı bölge"
    assert equity["source_kinds"] == ["SCENARIO", "SYNTHETIC"]
    before = equity["stages"]["before"]
    disrupted = equity["stages"]["disrupted"]
    restored = equity["stages"]["restored"]
    west = next(row for row in disrupted["regions"] if row["region_id"] == "west_demo")
    assert west["total_pop"] == 190
    assert west["unmapped_pop"] == 10
    assert west["accessible_pop_est"] == 0
    assert disrupted["min_coverage"] == 0
    assert disrupted["max_min_gap"] == 1
    assert disrupted["least_access_regions"] == ["west_demo"]
    assert before["min_coverage"] == pytest.approx(80 / 190)
    assert restored["min_coverage"] == pytest.approx(80 / 190)
    assert restored["max_min_gap_pp"] == pytest.approx(100 * (1 - 80 / 190))
    assert restored["status"] == "complete"


def test_equity_without_regions_or_with_partial_assignments(tiny_city, reference):
    unknown = equity_proxy(tiny_city, reference)
    assert unknown["stages"]["restored"]["status"] == "unavailable"
    assert unknown["stages"]["restored"]["unassigned_pop"] == 360
    assert unknown["stages"]["restored"]["min_coverage"] is None
    assert unknown["stages"]["restored"]["max_min_gap"] is None

    partial = regional_equity(reference["after"], {"a": "west", "b": "west", "c": "east"})
    assert partial["status"] == "partial"
    assert partial["unassigned_pop"] == 120
    assert partial["min_coverage"] == pytest.approx(80 / 180)
    assert partial["max_min_gap"] == pytest.approx(1 - 80 / 180)

    single_region = regional_equity(reference["after"], {"a": "only"})
    assert single_region["status"] == "insufficient_regions"
    assert single_region["max_min_gap"] is None


def test_fixture_cli_is_offline_and_writes_schema_valid_report(tmp_path, monkeypatch, capsys):
    def prohibit_network(*args, **kwargs):
        raise AssertionError("Offline fixture accessed the network")

    monkeypatch.setattr(socket.socket, "connect", prohibit_network)
    monkeypatch.setattr(socket, "getaddrinfo", prohibit_network)
    monkeypatch.chdir(tmp_path)
    assert main(["run", "--city", "configs/valencia_south.yaml", "--hazard", "flood", "--budget", "5", "--seed", "42"]) == 0
    path = tmp_path / "reports/member3/demo_results.json"
    report = json.loads(path.read_text(encoding="utf-8"))
    validate_report(report)
    assert report["data_mode"] == "fixture"
    assert report["city_id"] == "tiny_city"
    assert report["real_data_status"] == "NOT MET"
    assert report["requested_city"].endswith("valencia_south.yaml")
    assert report["kind"] == "SCENARIO"
    assert report["source_kinds"] == ["SCENARIO", "SYNTHETIC"]
    assert report["result_label"] == GAIN_LABEL
    assert report["threshold_s"] == 300
    assert report["chosen_ids"] == ["BC"]
    assert report["gain_accessible_pop_est"] == 80
    assert len(report["sensitivity"]["rows"]) == 11
    assert not list(path.parent.glob("*.tmp"))
    assert GAIN_LABEL in capsys.readouterr().out
    json.dumps(report, allow_nan=False)
    broken = deepcopy(report)
    broken["sensitivity"]["rows"][0]["gain_accessible_pop_est"] = float("nan")
    with pytest.raises(ValueError, match="JSON"):
        validate_report(broken)
    broken = deepcopy(report)
    broken["equity"]["stages"]["restored"].pop("max_min_gap")
    with pytest.raises(ValueError, match="max_min_gap"):
        validate_report(broken)


def test_explicit_fixture_module_invocation(tmp_path):
    project_root = Path(__file__).resolve().parents[1]
    output = tmp_path / "explicit_fixture.json"
    process = subprocess.run([sys.executable, "-m", "resilience.cli", "run", "--fixture", "--budget", "1",
                              "--seed", "42", "--output", str(output)], cwd=project_root,
                             capture_output=True, encoding="utf-8", errors="replace", timeout=30)
    assert process.returncode == 0, process.stderr
    report = json.loads(output.read_text(encoding="utf-8"))
    validate_report(report)
    assert report["fallback_reason"] == "--fixture seçildi"
    assert report["gain_accessible_pop_est"] == 80


def test_present_bundle_uses_city_loader_boundary(tmp_path, monkeypatch):
    city, scenario, _ = build_fixture()
    bundle = tmp_path / "tiny_city"
    hazard_dir = bundle / "hazards/flood"
    hazard_dir.mkdir(parents=True)
    for name in ("manifest.json", "core.geojson", "drive.graphml", "walk.graphml", "demand.geojson", "facilities.geojson"):
        (bundle / name).touch()
    scenario_path = hazard_dir / "synthetic_flood.json"
    scenario_path.write_text(json.dumps(scenario, ensure_ascii=False), encoding="utf-8")
    called = []

    def local_test_loader(path):
        called.append(path)
        return city

    # Test-local modules only. The production loader remains owned by Person 1.
    sources = ModuleType("resilience.sources")
    sources.__path__ = []
    loader = ModuleType("resilience.sources.city")
    loader.load_city = local_test_loader
    loader.load_flood_scenario = lambda path, city: None
    monkeypatch.setitem(sys.modules, "resilience.sources", sources)
    monkeypatch.setitem(sys.modules, "resilience.sources.city", loader)
    output = tmp_path / "bundle_report.json"
    assert main(["run", "--city", str(bundle), "--scenario", str(scenario_path), "--threshold-min", "5", "--output", str(output)]) == 0
    report = json.loads(output.read_text(encoding="utf-8"))
    assert called == [bundle]
    assert report["data_mode"] == "city_bundle"
    assert report["real_data_status"] == "NOT MET"
    assert report["fallback_reason"] is None
    assert report["equity"]["stages"]["restored"]["status"] == "unavailable"
    validate_report(report)
