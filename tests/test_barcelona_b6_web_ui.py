"""Hardcode-catching, contract, and graceful-degradation tests for Barcelona B6 web UI."""

from __future__ import annotations

import copy
import json
from pathlib import Path
import shutil
import subprocess

import pytest

from resilience.schema import read_json

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
HELPER_JS = WEB / "barcelona_multidate.js"
SUMMARY_PATH = WEB / "public/data/barcelona_ciutat_vella/scenarios/heat/registry/multidate_summary.json"
COMPOSITE_PATH = WEB / "public/data/barcelona_ciutat_vella/scenarios/heat/registry/multidate_composite.geojson"


def test_b6_web_helper_has_no_hardcoded_barcelona_metrics():
    js = HELPER_JS.read_text(encoding="utf-8")
    # None of the real Barcelona B6 output numbers or candidate names may be hardcoded in the UI module
    forbidden_literals = [
        "40.79",
        "40,79",
        "40,8",
        "118",
        "545",
        "547",
        "1.952",
        "1952",
        "2.718",
        "2718",
        "0.8889",
        "0.8170",
        "Plaça del Portal",
        "Plaça de la Vila",
        "Plaça del Mar",
        "Plaça de Correus",
        "LC09_L2SP_197031_20250815",
    ]
    for lit in forbidden_literals:
        assert lit not in js, f"Hardcoded Barcelona value {lit!r} found in web/barcelona_multidate.js"

    # Required scientific honesty & label hooks
    assert "OBSERVED" in js
    assert "SCENARIO" in js
    assert "DEGRADED" in js
    assert "uydu sahnesine duyarsızlığını gösterir" in js
    assert "Bu kombinasyon hesaplanmadı" in js

    # Panel & app wiring present
    panel_html = (WEB / "panel.html").read_text(encoding="utf-8")
    app_js = (WEB / "app.js").read_text(encoding="utf-8")
    assert "barcelona_multidate.js" in panel_html
    assert "persistent_heat_island" in app_js
    assert "renderMultidateStabilityCard" in app_js
    assert "describePersistentHeatFeature" in app_js


def test_b6_summary_exports_persistence_definition_dynamically():
    summary = read_json(SUMMARY_PATH)
    pdef = summary.get("persistence_definition")
    assert isinstance(pdef, dict)
    assert pdef["min_valid_scenes"] >= 1
    assert 0.0 < pdef["persistence_ratio_threshold"] <= 1.0
    assert pdef["high_priority_weight_threshold"] >= 1.0

    comp = read_json(COMPOSITE_PATH)
    assert comp["metadata"]["persistence_definition"] == pdef


def _run_node(script: str, payload: dict) -> dict | None:
    node = shutil.which("node")
    if not node:
        return None
    proc = subprocess.run(
        [node, "-e", script],
        input=json.dumps(payload),
        text=True,
        encoding="utf-8",
        capture_output=True,
        cwd=str(ROOT),
        check=True,
    )
    return json.loads(proc.stdout)


def test_b6_multidate_card_mutation_in_js_runtime():
    real_summary = read_json(SUMMARY_PATH)
    mutated = copy.deepcopy(real_summary)
    mutated["status"] = "DEGRADED"
    mutated["scene_summary"]["eligible_scene_count"] = 7
    mutated["scene_summary"]["total_stac_items"] = 13
    mutated["scene_summary"]["eligible_date_range"] = ["2025-07-02T10:30:00Z", "2025-08-19T10:30:00Z"]
    mutated["composite_summary"]["total_cells"] = 200
    mutated["composite_summary"]["valid_both_cells"] = 190
    mutated["composite_summary"]["persistent_heat_island_cells"] = 42
    mutated["composite_summary"]["lst_median_c_stats"]["median"] = 31.4
    mutated["composite_summary"]["lst_std_c_stats"]["median"] = 2.2
    mutated["composite_summary"]["lst_iqr_c_stats"]["median"] = 2.9
    mutated["persistence_definition"] = {
        "min_valid_scenes": 5,
        "persistence_ratio_threshold": 0.6,
        "high_priority_weight_threshold": 1.7,
    }
    s55 = next(s for s in mutated["stability"]["by_setting"] if s["threshold_min"] == 5 and s["budget_units"] == 5)
    s55["scene_count"] = 7
    s55["unique_candidate_sets_count"] = 3
    s55["pairwise_jaccard"] = {"mean": 0.42, "min": 0.2, "max": 0.8}
    s55["vs_composite"]["exact_match_count"] = 3
    s55["composite_vs_single_20250815"]["jaccard"] = 0.6
    s55["candidate_stability"] = [
        {
            "facility_id": "syn_cand_1",
            "name": "Sentetik Meydan Alpha",
            "selection_count": 5,
            "total_scenes": 7,
            "selection_rate": 5 / 7,
        }
    ]

    node_code = r"""
    const fs = require('fs');
    const mod = require('./web/barcelona_multidate.js');
    const inp = JSON.parse(fs.readFileSync(0, 'utf8'));
    const out = {
      real_5_5: mod.renderMultidateStabilityCard(inp.real, { thresholdMin: 5, budgetUnits: 5 }),
      mutated_5_5: mod.renderMultidateStabilityCard(inp.mutated, { thresholdMin: 5, budgetUnits: 5 }),
      uncomputed_15_3: mod.renderMultidateStabilityCard(inp.real, { thresholdMin: 15, budgetUnits: 3 }),
      missing_null: mod.renderMultidateStabilityCard(null, { thresholdMin: 5, budgetUnits: 5 }),
      corrupt_obj: mod.renderMultidateStabilityCard({ foo: 'bar' }, { thresholdMin: 5, budgetUnits: 5 }),
      popup_real: mod.describePersistentHeatFeature(inp.feat_real),
      popup_mutated: mod.describePersistentHeatFeature(inp.feat_mutated),
    };
    process.stdout.write(JSON.stringify(out));
    """
    comp = read_json(COMPOSITE_PATH)
    feat_real = next(f["properties"] for f in comp["features"] if f["properties"].get("persistent_heat_island") is True)
    feat_mutated = {
        "cell_id": "uhi_test_999",
        "persistent_heat_island": False,
        "high_priority_persistence_ratio": 0.25,
        "high_priority_scene_count": 2,
        "valid_scene_count": 8,
        "total_scene_count": 10,
        "lst_median_c": 33.33,
        "lst_std_c": 1.45,
        "lst_iqr_c": 1.95,
        "ndvi_median": 0.412,
    }
    res = _run_node(
        node_code,
        {"real": real_summary, "mutated": mutated, "feat_real": feat_real, "feat_mutated": feat_mutated},
    )
    if res is None:
        pytest.skip("Node.js unavailable in sandbox; live V8 mutation check covered by scripts/verify_b6_edge_cdp.py")

    mut_html = res["mutated_5_5"]
    assert "7 / 13" in mut_html
    assert "2025-07-02 – 2025-08-19" in mut_html
    assert "31,4 °C" in mut_html or "31.4 °C" in mut_html
    assert "42 hücre" in mut_html
    assert "en az 5 geçerli sahne" in mut_html
    assert "Sentetik Meydan Alpha" in mut_html
    assert "40,8 °C" not in mut_html
    assert "118 hücre" not in mut_html
    assert "Bu kombinasyon hesaplanmadı" in res["uncomputed_15_3"]
    assert res["missing_null"] == ""
    assert res["corrupt_obj"] == ""
    assert "uhi_test_999" in res["popup_mutated"]
    assert "Evet (kalıcı ısı adası)" in res["popup_real"]
