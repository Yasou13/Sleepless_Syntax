from collections import Counter
import hashlib
import json
import math
from pathlib import Path

import pytest

from resilience.hazards.official_cooling_access import cooling_scenario, summarize_plan
from resilience.optimize import plan
from resilience.schema import read_json
from resilience.sources.manifest import sha256_file
from tests.test_u4_heat_weighting import _make_two_zone_city

REPORTS = Path(__file__).resolve().parents[1] / "reports/barcelona_ciutat_vella"


def _sha256_matches_eol(path: Path, expected_hex: str) -> bool:
    """Match raw file SHA-256 or its LF/CRLF line-ending equivalent across OS checkouts."""
    if sha256_file(path) == expected_hex:
        return True
    raw = path.read_bytes()
    lf = raw.replace(b"\r\n", b"\n")
    crlf = lf.replace(b"\n", b"\r\n")
    return expected_hex in {hashlib.sha256(lf).hexdigest(), hashlib.sha256(crlf).hexdigest()}


def test_common_heat_evaluation_is_separate_from_population_and_random_is_complete():
    city = _make_two_zone_city()
    ref = {"D_COOL": 1., "D_HOT": 2.}
    uniform = {cid: 1. for cid in ref}
    rows = []
    for mode, weights in (("uniform", uniform), ("heat_weighted", ref)):
        result = plan(city, cooling_scenario(city, "official_registry", mode, weights), 1, 300, max_candidates=2)
        rows.append(summarize_plan(result, ref))
    assert rows[0]["chosen_ids"] == ["C_COOL"]
    assert rows[1]["chosen_ids"] == ["C_HOT"]
    assert rows[0]["gain_pop_est"] == 120
    assert rows[1]["gain_pop_est"] == 100
    assert rows[0]["reference_heat_gain_units"] == 120
    assert rows[1]["reference_heat_gain_units"] == 200
    for row in rows:
        random = next(m for m in row["comparisons"] if m["method"] == "random")
        assert random["completed_runs"] == 10
        assert random["reference_heat_gain_units"] == pytest.approx(sum(r["reference_heat"]["gain_units"] for r in random["runs"]) / 10)
        assert row["steps"][0]["cumulative_reference_heat_gain_units"] == row["reference_heat_gain_units"]


def test_real_b3_artifacts_preserve_population_and_map_every_plan():
    results = read_json(REPORTS / "b3_registry_results.json")
    sensitivity = read_json(REPORTS / "b3_registry_sensitivity.json")
    pool = set(results["candidate_pool"]["ids"])
    assert len(pool) == 97
    assert len(results["plans"]) == 2 * len(results["thresholds_min"]) * len(results["budgets"]) * 2
    assert len(results["objective_comparison"]) == len(results["plans"]) // 2
    comparison = next(r for r in results["objective_comparison"] if r["basis"] == "official_registry" and r["threshold_s"] == 300 and r["budget_units"] == 5)
    assert comparison["delta_pop_heat_minus_uniform"] < 0 < comparison["delta_reference_heat_units_heat_minus_uniform"]
    assert len(sensitivity["plans"]) == 4 * len(results["thresholds_min"]) * (len(results["budgets"]) - 1)
    maps = {basis: read_json(REPORTS / name)["features"] for basis, name in (
        ("official_registry", "b3_official_access.geojson"), ("osm_proxy", "b3_proxy_comparison_access.geojson"))}
    for row in results["plans"] + sensitivity["plans"]:
        assert row["status"] == "complete" and row["candidate_count"] == len(pool)
        assert not row["excluded_candidates"] and set(row["chosen_ids"]) <= pool
        assert row["spent_units"] <= row["budget_units"]
        for metrics in (row["before"], row["after"]):
            assert metrics["total_pop"] == pytest.approx(metrics["accessible_pop_est"] + metrics["inaccessible_mapped_pop_est"] + metrics["unmapped_pop"])
        methods = {m["method"]: m for m in row["comparisons"]}
        assert set(methods) == {"greedy", "random", "cheapest"}
        assert all(m["status"] == "complete" for m in methods.values())
        random = methods["random"]
        assert random["seeds"] == list(range(42, 52)) and random["completed_runs"] == 10
        assert random["min_gain_accessible_pop_est"] <= random["gain_accessible_pop_est"] <= random["max_gain_accessible_pop_est"]
        for m in [methods["greedy"], methods["cheapest"], *random["runs"]]:
            assert set(m["chosen_ids"]) <= pool and m["spent_units"] <= row["budget_units"]
        if row["weighting"] in ("uniform", "heat_weighted"):
            key = f"{row['threshold_s']/60:g}|{row['budget_units']:g}|{row['weighting']}"
            features = maps[row["basis"]]
            pop_by_status = Counter()
            heat_by_status = Counter()
            for f in features:
                p = f["properties"]
                status = p["access_by_plan"][key]
                pop_by_status[status] += p["pop_est"]
                heat_by_status[status] += p["heat_units"]
            assert sum(pop_by_status.values()) == pytest.approx(row["after"]["total_pop"])
            assert pop_by_status["gained"] == pytest.approx(row["gain_pop_est"], abs=1e-6)
            assert pop_by_status["inaccessible"] == pytest.approx(row["after"]["inaccessible_mapped_pop_est"])
            assert heat_by_status["gained"] == pytest.approx(row["reference_heat_gain_units"], abs=1e-6)
    priority = read_json(REPORTS / "b3_priority.geojson")["features"]
    assert sum(f["properties"]["matched_core_pop_est"] for f in priority) == pytest.approx(results["weight_metadata"]["core_total_pop"])
    assert all(f["properties"]["high_priority"] is None for f in priority if f["properties"]["heat_flag"])
    intervention = read_json(REPORTS / "b3_interventions.geojson")["features"]
    assert {f["properties"]["facility_id"] for f in intervention} == pool
    assert all(f["properties"]["capacity"] is None and f["properties"]["feasibility"] == "unverified" for f in intervention)
    roadmap = read_json(REPORTS / "b3_registry_roadmap.json")["plans"]
    assert len(roadmap) == len(results["plans"]) // 2
    for row in roadmap:
        assert [s["intervention_id"] for s in row["steps"]] == row["chosen_ids"]
        assert sum(s["cost_units"] for s in row["steps"]) == row["spent_units"]
        assert sum(s["gain_pop_est"] for s in row["steps"]) == pytest.approx(row["gain_pop_est"], abs=1e-6)
        assert sum(s["reference_heat_gain_units"] for s in row["steps"]) == pytest.approx(row["reference_heat_gain_units"], abs=1e-6)
        assert all(s["geometry_ref"] == f"b3_interventions.geojson#{s['intervention_id']}" and s["intervention_id"] in pool for s in row["steps"])


def test_b3_manifest_hashes_and_legacy_results_are_unchanged():
    manifest = read_json(REPORTS / "b3_analysis_manifest.json")
    master = read_json(REPORTS / "data_manifest.json")["b3_official_access_analysis"]
    assert master["manifest_sha256"] == sha256_file(REPORTS / "b3_analysis_manifest.json")
    assert master["results_sha256"] == sha256_file(REPORTS / "b3_registry_results.json")
    for artifact in manifest["outputs"]:
        path = REPORTS / artifact["file"]
        assert path.stat().st_size <= 5_000_000 and sha256_file(path) == artifact["sha256"]
    assert _sha256_matches_eol(REPORTS / "b3_access_results.json", manifest["input_hashes"]["legacy_proxy_sha256"])
    assert _sha256_matches_eol(REPORTS / "u4_heat_weighted_results.json", manifest["input_hashes"]["legacy_u4_sha256"])
    html = (REPORTS / "b3_access_maps.html").read_text(encoding="utf-8")
    embedded = json.loads(html.split('<script id="data" type="application/json">')[1].split('</script>')[0])
    assert len(embedded["maps"]["official_registry"]) == 648
    assert len(embedded["rows"]) == 60
    assert not math.isnan(embedded["rows"][0]["after_pop"])
