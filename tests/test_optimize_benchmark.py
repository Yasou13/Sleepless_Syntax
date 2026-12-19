import csv
import subprocess
import sys
from pathlib import Path

import networkx as nx

from scripts.run_benchmark import NOTE, candidate_count, generate_case, run_case


def test_seeded_case_reproduces_graph_demand_and_physical_closures():
    city, impacts, fingerprint = generate_case(50, 42)
    other, other_impacts, other_fingerprint = generate_case(50, 42)
    changed, _, changed_fingerprint = generate_case(50, 43)
    assert nx.utils.graphs_equal(city["drive"], other["drive"])
    assert city["demand"] == other["demand"]
    assert city["facilities"] == other["facilities"]
    assert impacts == other_impacts
    assert fingerprint == other_fingerprint
    assert fingerprint != changed_fingerprint
    assert city["demand"] != changed["demand"]
    assert city["kind"] == "SYNTHETIC"
    assert city["drive"].number_of_nodes() == 50
    segments = {impact["physical_segment_id"] for impact in impacts}
    assert len(segments) == candidate_count(50)
    assert {(edge["u"], edge["v"], edge["key"]) for edge in impacts} == {
        (u, v, key) for u, v, key, data in city["drive"].edges(keys=True, data=True)
        if data["physical_segment_id"] in segments
    }


def test_benchmark_cli_smoke_writes_real_measurements(tmp_path):
    root = Path(__file__).resolve().parents[1]
    output = tmp_path / "benchmark.csv"
    process = subprocess.run([sys.executable, "scripts/run_benchmark.py", "--sizes", "12", "--seed", "42",
                              "--time-budget-s", "3", "--timeout-s", "10", "--output", str(output)],
                             cwd=root, capture_output=True, encoding="utf-8", errors="replace", timeout=45)
    assert process.returncode == 0, process.stderr
    assert NOTE in process.stdout
    with output.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert {row["method"] for row in rows} == {"greedy", "random", "cheapest", "exhaustive"}
    assert len(rows) == 4
    assert len({row["input_sha256"] for row in rows}) == 1
    assert len({row["candidate_ids"] for row in rows}) == 1
    for row in rows:
        assert row["kind"] == "SYNTHETIC"
        assert row["scenario_kind"] == "SCENARIO"
        assert row["node_count"] == "12"
        assert row["status"] == "ok"
        assert row["note"] == NOTE
        assert int(row["candidate_count"]) == candidate_count(12)
        assert float(row["runtime_s"]) > 0
        assert float(row["search_runtime_s"]) >= 0
        assert float(row["cpu_time_s"]) >= 0
        assert float(row["peak_rss_mib"]) > 0
        assert int(row["iterations"]) == int(row["objective_evaluations"]) + int(row["cache_hits"])
        assert row["iteration_measurement"] == "final"
        assert row["cpu_model"] and row["logical_cpus"] and row["system_ram_mib"]
    random_row = next(row for row in rows if row["method"] == "random")
    assert random_row["random_completed_runs"] == "10"
    assert random_row["gain_basis"] == "mean_of_10_seeds"


def test_cooperative_and_hard_timeout_are_distinguished():
    cooperative = run_case(12, "greedy", 42, 5, 1800, 0, 10)
    assert cooperative["status"] == "timeout"
    assert cooperative["timeout_kind"] == "cooperative"
    assert cooperative["iterations"] == 0
    assert cooperative["iteration_measurement"] == "final"
    assert cooperative["cpu_time_s"] >= 0
    assert cooperative["peak_rss_mib"] > 0

    hard = run_case(50, "greedy", 42, 5, 1800, 8, 0.001)
    assert hard["status"] == "timeout"
    assert hard["timeout_kind"] == "hard"
    assert hard["runtime_s"] >= 0.001
    assert hard["iteration_measurement"] in {"unavailable", "last_reported", "final"}


def test_worker_failure_is_reported_instead_of_raising():
    result = run_case(12, "invalid_method", 42, 5, 1800, 3, 10)
    assert result["status"] == "failed"
    assert "Unknown benchmark method" in result["reason"]
    assert result["runtime_s"] > 0
    assert result["kind"] == "SYNTHETIC"
