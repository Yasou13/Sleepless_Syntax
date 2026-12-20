"""H01: the same examples give the same numbers in the browser and on the server.

Drought: web/site.js droughtPolicySim (offline twin) vs POST /api/drought/whatif.
Planning units: web/site.js computeClientEconomics vs resilience.economics.estimate_plan_economics, on the
published ready plans and crew schedules (model -> ready output -> site)."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from resilience.economics import estimate_plan_economics
from tests.test_live_platform import _asgi_request

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
DATA = WEB / "public" / "data"
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node is required")

DROUGHT_CASES = [{"cut": c, "rain": r, "thr": t} for c in (0, 15, 35) for r in (-30, 0, 20) for t in (25, 30, 40)]
DROUGHT_CASES += [{"cut": 60, "rain": -80, "thr": 5}]  # outside the slider range: both sides clamp


def _economics_cases() -> list[dict]:
    cases = []
    for path in sorted(DATA.glob("*/scenarios/*/*/plans.json")):
        if path.parent.parent.name not in ("flood", "earthquake"):
            continue
        doc = json.loads(path.read_text(encoding="utf-8"))
        for p in doc["plans"][:6]:
            gain = p["after"]["accessible_pop_est"] - p["disrupted"]["accessible_pop_est"]
            loss = p["before"]["accessible_pop_est"] - p["disrupted"]["accessible_pop_est"]
            cases.append({"gainPop": gain, "lossPop": loss, "spentUnits": p.get("spent_units") or 0,
                          "comparisons": p.get("comparisons"), "_path": str(path.relative_to(DATA))})
    for path in sorted(DATA.glob("*/crew_recovery.json")):
        crew = json.loads(path.read_text(encoding="utf-8"))
        if crew.get("assignments"):
            cases.append({"gainPop": crew.get("reconnected_population_est") or 0, "lossPop": 0, "spentUnits": 0,
                          "comparisons": None, "crew": crew, "_path": str(path.relative_to(DATA))})
    return cases


@pytest.fixture(scope="module")
def browser_results():
    drought_doc = json.loads((DATA / "cape_town" / "drought_series.json").read_text(encoding="utf-8"))
    payload = {"drought_doc": drought_doc, "drought": DROUGHT_CASES, "economics": _economics_cases()}
    out = subprocess.run(["node", str(ROOT / "tests" / "web_contract.js"), str(WEB)], input=json.dumps(payload),
                         capture_output=True, text=True, check=True).stdout
    return payload, json.loads(out)


def test_h01_drought_browser_and_server_agree(browser_results):
    _, out = browser_results
    keys = ("stressed_no_policy_points", "policy_points", "min_fill_no_policy_pct", "min_fill_with_policy_pct",
            "buffer_gained_pp", "alarm_month_no_policy", "alarm_month_with_policy", "dates")
    for case, js in zip(DROUGHT_CASES, out["drought"]):
        code, _, body = _asgi_request("POST", "/api/drought/whatif", {"demand_reduction_pct": case["cut"],
                                                                      "rainfall_anomaly_pct": case["rain"],
                                                                      "alarm_threshold_pct": case["thr"]})
        assert code == 200
        srv = json.loads(body)
        for k in keys:
            if isinstance(srv[k], list) and srv[k] and isinstance(srv[k][0], float):
                assert js[k] == pytest.approx(srv[k], abs=0.051), (case, k)
            elif isinstance(srv[k], float):
                assert js[k] == pytest.approx(srv[k], abs=0.051), (case, k)
            else:
                assert js[k] == srv[k], (case, k)


def test_h01_planning_units_browser_and_server_agree(browser_results):
    payload, out = browser_results
    assert len(payload["economics"]) > 20
    for case, js in zip(payload["economics"], out["economics"]):
        srv = estimate_plan_economics(city_id="x", gain_pop=case["gainPop"], loss_pop=case["lossPop"],
                                      spent_units=case["spentUnits"], step_count=0, comparisons=case["comparisons"],
                                      crew_recovery=case.get("crew"))
        assert srv["estimated_dispatch_cost"] is None  # no tariff: no money on either side
        assert js["effectiveGain"] == pytest.approx(srv["reconnected_pop_est"], abs=0.051), case["_path"]
        if case.get("crew"):
            assert js["repairH"] == pytest.approx(srv["repair_crew_hours"], abs=0.006), case["_path"]
            assert js["inspectH"] == pytest.approx(srv["inspection_crew_hours"], abs=0.006), case["_path"]
            assert js["personMin"] == pytest.approx(srv["person_minutes_saved_est"], abs=0.051), case["_path"]
        else:
            if js["perUnit"] is None:
                assert srv["gain_per_planning_unit"] is None, case["_path"]
            else:
                assert js["perUnit"] == pytest.approx(srv["gain_per_planning_unit"], abs=0.051), case["_path"]
            if case["lossPop"] > 0:
                assert js["recPct"] == pytest.approx(srv["recovery_pct"], abs=0.051), case["_path"]


def test_h01_drought_rejects_non_finite_input():
    code, _, body = _asgi_request("POST", "/api/drought/whatif", {"demand_reduction_pct": "NaN"})
    assert code == 400 and json.loads(body)["code"] == "bad_parameter"
