"""Tests for the upgraded Resilience Atlas Live Platform:
- economics.py (municipal cost & ROI estimator)
- crew_recovery.py (unified flood + earthquake multi-crew scheduling)
- live_telemetry.py (alert evaluation + snapshot integrity)
- server.py (Starlette ASGI live endpoints: health, plan, crew, drought, dispatch export)
- generated web assets (platform_summary, Cape Town series, multi-city crew schedules)
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest

from resilience.crew_recovery import default_crew_allocation, optimize_scenario_crew_recovery
from resilience.economics import default_currency_for_city, estimate_plan_economics
from resilience.live_telemetry import _evaluate_alert, load_telemetry_snapshot
from resilience.server import app as asgi_app
from resilience.sources.city import flood_scenario_paths, load_city, load_flood_scenario

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "web" / "public" / "data"


def _asgi_request(method: str, path: str, body: dict[str, Any] | None = None, query: str = "") -> tuple[int, dict[str, str], bytes]:
    """Invoke the Starlette ASGI app directly without external HTTP client dependencies."""
    payload = json.dumps(body).encode("utf-8") if body is not None else b""
    headers = [(b"content-type", b"application/json")] if body is not None else []
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method.upper(),
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("utf-8"),
        "query_string": query.encode("utf-8"),
        "headers": headers,
        "client": ("127.0.0.1", 12345),
        "server": ("127.0.0.1", 8080),
    }
    sent = False
    status_code = 500
    resp_headers: dict[str, str] = {}
    chunks: list[bytes] = []

    async def receive():
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": payload, "more_body": False}
        return {"type": "http.disconnect"}

    async def send(message):
        nonlocal status_code
        if message["type"] == "http.response.start":
            status_code = message["status"]
            for k, v in message.get("headers") or []:
                resp_headers[k.decode("latin1").lower()] = v.decode("latin1")
        elif message["type"] == "http.response.body":
            chunks.append(message.get("body") or b"")

    asyncio.run(asgi_app(scope, receive, send))
    return status_code, resp_headers, b"".join(chunks)


def test_economics_estimator_and_currencies():
    assert default_currency_for_city("istanbul_kadikoy_uskudar") == "TRY"
    assert default_currency_for_city("manisa_center") == "TRY"
    assert default_currency_for_city("valencia_south") == "EUR"

    ec = estimate_plan_economics(
        city_id="valencia_south",
        gain_pop=10000,
        loss_pop=12500,
        spent_units=5,
        step_count=3,
        comparisons={"random": {"mean_gain_accessible_pop_est": 2500}, "cheapest": {"gain_accessible_pop_est": 1000}},
    )
    assert ec["currency"] == "EUR"
    assert ec["recovery_pct"] == 80.0
    assert ec["efficiency_vs_random_x"] == 4.0
    # B03: no verified tariff -> no money amount and no "equivalent saving" claim.
    assert ec["tariff_status"] == "UNVERIFIED"
    assert ec["estimated_budget_saving_pct"] is None
    assert ec["estimated_dispatch_cost"] is None and ec["cost_per_1000_reconnected"] is None
    assert ec["gain_per_planning_unit"] == 2000.0
    ec2 = estimate_plan_economics(city_id="valencia_south", gain_pop=10000, loss_pop=12500, spent_units=5,
                                  step_count=3, comparisons={"random": {"gain_accessible_pop_est": 0}},
                                  budget_unit_cost=1200)
    assert ec2["tariff_status"] == "USER_SUPPLIED"
    assert ec2["cost_per_1000_reconnected"] == 600.0
    assert ec2["estimated_budget_saving_pct"] is None


def test_crew_allocation_and_atlasova_crew_recovery():
    assert default_crew_allocation(1) == {"Damaged": 1, "Possibly damaged": 0}
    assert default_crew_allocation(3) == {"Damaged": 2, "Possibly damaged": 1}
    assert default_crew_allocation(4) == {"Damaged": 3, "Possibly damaged": 1}

    city = load_city(ROOT / "configs" / "atlasova.yaml")
    sc_path = next(p for p in flood_scenario_paths(city) if "orta" in p.stem)
    sc = load_flood_scenario(sc_path, city)
    res = optimize_scenario_crew_recovery(city, sc, crew_count=2, shift_hours=8.0, threshold_s=600.0)
    assert res["work_package_count"] >= 2
    assert res["reconnected_population_est"] > 0
    assert res["makespan_h"] <= 8.0
    assert res["economics"]["estimated_dispatch_cost"] is None
    assert res["economics"]["tariff_status"] == "UNVERIFIED"


def test_telemetry_alert_evaluation_and_snapshot():
    cfg = {"rain_warn_mm": 25.0, "heat_warn_c": 34.3}
    assert _evaluate_alert(cfg, {"forecast_5d_max_daily_rain_mm": 5.0, "forecast_5d_max_temp_c": 22.0}, None)["level"] == "normal"
    assert _evaluate_alert(cfg, {"forecast_5d_max_daily_rain_mm": 35.0, "forecast_5d_max_temp_c": 22.0}, None)["level"] == "watch"
    assert _evaluate_alert(cfg, {"forecast_5d_max_daily_rain_mm": 0.0, "forecast_5d_max_temp_c": 37.5}, None)["level"] == "alert"
    assert _evaluate_alert(cfg, None, {"count_30d_m25": 4, "max_mag_30d": 4.8})["level"] == "alert"

    snap = load_telemetry_snapshot()
    assert snap is not None and len(snap["cities"]) == 5


def test_generated_platform_assets_exist_and_are_valid():
    summary = json.loads((DATA / "platform_summary.json").read_text(encoding="utf-8"))
    assert summary["modeled_real_population_est"] > 1_500_000
    assert summary["modeled_road_nodes"] > 40_000
    # B05/B06: real and synthetic rows are separate; no fixed multiplier fallback is published.
    assert summary["real_optimization_rows"] == 138 and summary["synthetic_optimization_rows"] == 140
    assert summary["real_greedy_strictly_beats_both_rows"] == 114
    assert summary["synthetic_greedy_strictly_beats_both_rows"] == 101
    assert "max_efficiency_multiplier_vs_random" not in summary
    assert "real_city_max_multiplier_vs_random" not in summary

    ct = json.loads((DATA / "cape_town" / "drought_series.json").read_text(encoding="utf-8"))
    assert ct["month_count"] >= 300
    assert len(ct["forecast_12m"]["point"]) == 12
    assert ct["day_zero_crisis"]["min_fill_pct"] < 25.0

    for cid in ("istanbul_kadikoy_uskudar", "manisa_center", "atlasova"):
        crew = json.loads((DATA / cid / "crew_recovery.json").read_text(encoding="utf-8"))
        assert crew["work_package_count"] > 0
        assert crew["reconnected_population_est"] > 0
        assert crew["assignments"]


def test_live_server_endpoints_end_to_end():
    code, _, body = _asgi_request("GET", "/api/health")
    assert code == 200
    health = json.loads(body)
    assert health["ok"] is True
    assert "atlasova" in health["live_cities"]

    code, _, body = _asgi_request("GET", "/api/cities/atlasova/interactive")
    assert code == 200
    inter = json.loads(body)
    assert inter["live_capable"] is True and len(inter["hospitals"]) == 3

    # Live plan on Atlasova baseline vs pre-hardening North Bridge + Approach
    code, _, body = _asgi_request("POST", "/api/plan/live", {
        "city_id": "atlasova", "hazard": "flood", "scenario_id": "atlasova_a1_sel_orta",
        "budget": 4, "threshold_min": 10, "stress_multiplier": 1.0,
    })
    assert code == 200
    p1 = json.loads(body)
    assert p1["mode"] == "live"
    assert p1["gain_pop_est"] > 9000
    assert p1["economics"]["tariff_status"] == "UNVERIFIED"
    assert p1["economics"]["estimated_dispatch_cost"] is None

    # Pre-hardening ATL-S001 and ATL-S002 drops flood access loss to 0 and reports +10,039 protected!
    code, _, body = _asgi_request("POST", "/api/plan/live", {
        "city_id": "atlasova", "hazard": "flood", "scenario_id": "atlasova_a1_sel_orta",
        "budget": 4, "threshold_min": 10, "protected_segments": ["ATL-S001", "ATL-S002"],
    })
    assert code == 200
    p2 = json.loads(body)
    assert p2["loss_pop_est"] == 0.0
    assert p2["unmitigated_loss_pop_est"] > 9000
    assert p2["mitigation_protected_pop_est"] > 9000
    # B02: existing protection is not spending; new investment effect is zero.
    assert p2["existing_protection"]["protected_pop_est"] > 9000
    assert p2["existing_protection"]["spent_units"] == 0.0
    assert p2["new_investment"] == {**p2["new_investment"], "spent_units": 0.0, "effect_pop_est": 0.0}
    assert p2["economics"]["spent_planning_units"] == p2["spent_units"]

    # Live crew scheduling on Atlasova
    code, _, body = _asgi_request("POST", "/api/crew/live", {
        "city_id": "atlasova", "hazard": "flood", "scenario_id": "atlasova_a1_sel_orta",
        "crew_count": 2, "shift_hours": 8, "threshold_min": 10,
    })
    assert code == 200
    cr = json.loads(body)
    assert cr["mode"] == "live" and cr["work_package_count"] >= 2

    # Live Cape Town drought policy simulator
    code, _, body = _asgi_request("POST", "/api/drought/whatif", {
        "demand_reduction_pct": 20, "rainfall_anomaly_pct": -15, "alarm_threshold_pct": 30,
    })
    assert code == 200
    dr = json.loads(body)
    assert dr["buffer_gained_pp"] > 0 and len(dr["policy_points"]) == 12

    # Dispatch exports: CSV & GeoJSON
    code, hdrs, csv_bytes = _asgi_request("POST", "/api/dispatch/export", {
        "format": "csv", "city_id": "atlasova", "hazard": "flood",
        "scenario_id": "atlasova_a1_sel_orta", "assignments": cr["assignments"],
    })
    assert code == 200 and "text/csv" in hdrs.get("content-type", "")
    assert "Ekip 1" in csv_bytes.decode("utf-8")
    assert "TATBIKAT TASLAGI" in csv_bytes.decode("utf-8").splitlines()[0]  # B11

    code, hdrs, gj_bytes = _asgi_request("POST", "/api/dispatch/export", {
        "format": "geojson", "city_id": "atlasova", "hazard": "flood",
        "scenario_id": "atlasova_a1_sel_orta", "assignments": cr["assignments"],
    })
    assert code == 200 and "geo+json" in hdrs.get("content-type", "")
    gj = json.loads(gj_bytes)
    assert gj["type"] == "FeatureCollection" and len(gj["features"]) >= 1
    assert gj["metadata"]["status"] == "DRILL_DRAFT"  # B11

    # Preparedness API & TimesFM 2.5 integration
    code, _, prep_bytes = _asgi_request("GET", "/api/preparedness")
    assert code == 200
    prep = json.loads(prep_bytes)
    assert prep["timesfm_summary"]["timesfm_ran"] is True
    assert len(prep["timesfm_summary"]["datasets"]) == 2
    manisa_tfm = next(d for d in prep["timesfm_summary"]["datasets"] if d["city_id"] == "manisa_center")
    assert manisa_tfm["backtest_summary"]["beats_best_baseline"] is True
    assert prep["barcelona_heat_trend"]["record_count"] >= 6000
    assert prep["jucar_reservoirs"]["reservoir_count"] == 30
    assert len(prep["city_cards"]) == 5


def test_ongoru_page_and_preparedness_brief():
    import re
    import shutil
    import subprocess

    html = (ROOT / "web" / "ongoru.html").read_text(encoding="utf-8")
    assert 'lang="tr"' in html and 'src="site.js"' in html and 'src="ongoru.js"' in html
    assert "OpenStreetMap" in html and 'href="panel.html"' in html
    assert not re.search(r"\d[\d.,]*\s*(kişi|birim|dk)", html), "ongoru.html'de sabit sayı olmamalı"

    brief = json.loads((DATA / "preparedness_brief.json").read_text(encoding="utf-8"))
    assert brief["timesfm_summary"]["timesfm_ran"] is True
    assert len(brief["city_cards"]) == 5

    if shutil.which("node"):
        subprocess.run(["node", "--check", str(ROOT / "web" / "ongoru.js")], check=True)
        subprocess.run(["node", "--check", str(ROOT / "web" / "studio.js")], check=True)



def test_b10_missing_city_package_has_no_live_ops():
    """B10: a city without its network package is listed as missing and refuses live ops."""
    from resilience.server import city_package_ready
    code, _, body = _asgi_request("GET", "/api/health")
    health = json.loads(body)
    missing = set(health["missing_package_cities"])
    assert "atlasova" in health["live_cities"] and "atlasova" not in missing
    for cid in missing:
        assert not city_package_ready(cid)
        code, _, body = _asgi_request("POST", "/api/plan/live", {"city_id": cid, "hazard": "earthquake", "budget": 5,
                                                                 "threshold_min": 30})
        assert code == 409 and json.loads(body)["code"] == "package_missing"


def test_h04_health_and_distinct_errors():
    """H04: per-city capability; unknown scenario, bad parameters and missing package are different errors."""
    code, _, body = _asgi_request("GET", "/api/health")
    caps = json.loads(body)["cities"]
    assert caps["atlasova"] == {"package_ready": True, "live_hazards": ["flood"]}
    code, _, body = _asgi_request("POST", "/api/plan/live", {"city_id": "atlasova", "hazard": "flood",
                                                             "scenario_id": "no_such_case", "budget": 2, "threshold_min": 10})
    assert code == 404 and json.loads(body)["code"] == "unknown_scenario"
    code, _, body = _asgi_request("POST", "/api/plan/live", {"city_id": "atlasova", "budget": "abc"})
    assert code == 400 and json.loads(body)["code"] == "bad_parameter"
    code, _, body = _asgi_request("POST", "/api/plan/live", {"city_id": "atlasova", "hazard": "heat", "budget": 2,
                                                             "threshold_min": 10})
    assert code == 400 and json.loads(body)["code"] == "bad_parameter"
    code, _, body = _asgi_request("POST", "/api/plan/live", {"city_id": "nowhere", "budget": 2, "threshold_min": 10})
    assert code == 404 and json.loads(body)["code"] == "unsupported_city"


def test_h04_bad_inputs_from_plan_review_return_400_not_500():
    """H04 (plan review): both bodies that returned 500 now return an explained 400; valid input stays 200."""
    code, _, body = _asgi_request("POST", "/api/plan/live", {"disabled_facility_ids": ["UNKNOWN_999"]})
    doc = json.loads(body)
    assert code == 400 and doc["code"] == "bad_parameter" and "UNKNOWN_999" in doc["error"]
    code, _, body = _asgi_request("POST", "/api/plan/live", {"budget": "NaN"})
    doc = json.loads(body)
    assert code == 400 and doc["code"] == "bad_parameter" and "sonlu" in doc["error"]
    for bad in ({"budget": "inf"}, {"threshold_min": "nan"}, {"stress_multiplier": "-inf"},
                {"protection_effectiveness": "NaN"}, {"disabled_facility_ids": "ATL-H001"}):
        code, _, body = _asgi_request("POST", "/api/plan/live", bad)
        assert code == 400 and json.loads(body)["code"] == "bad_parameter", bad
    code, _, body = _asgi_request("POST", "/api/crew/live", {"city_id": "atlasova", "crew_count": "NaN"})
    assert code == 400 and json.loads(body)["code"] == "bad_parameter"
    code, _, body = _asgi_request("POST", "/api/crew/live", {"city_id": "atlasova", "disabled_facility_ids": ["UNKNOWN_999"]})
    assert code == 400 and "UNKNOWN_999" in json.loads(body)["error"]
    code, _, _ = _asgi_request("POST", "/api/plan/live", {"budget": 2, "threshold_min": 10})
    assert code == 200


def test_e01_same_identity_same_numbers():
    """E01: same method, data version, seed, threshold, budget and candidates -> numbers match within tolerance."""
    from resilience.plan import IDENTITY_TOLERANCE_POP
    req = {"city_id": "atlasova", "hazard": "flood", "scenario_id": "atlasova_a1_sel_orta", "budget": 2, "threshold_min": 10}
    runs = []
    for _ in range(2):
        code, _, body = _asgi_request("POST", "/api/plan/live", req)
        assert code == 200
        runs.append(json.loads(body))
    a, b = runs
    assert a["identity"]["identity_sha256"] == b["identity"]["identity_sha256"]
    assert abs(a["after_accessible_pop_est"] - b["after_accessible_pop_est"]) <= IDENTITY_TOLERANCE_POP
    code, _, body = _asgi_request("POST", "/api/plan/live", {**req, "budget": 4})
    assert json.loads(body)["identity"]["identity_sha256"] != a["identity"]["identity_sha256"]


def test_e02_e03_protection_repair_split_and_partial_success():
    """E02: protected loss and recovered access are not double counted. E03: p=0 and p=1 end points."""
    req = {"city_id": "atlasova", "hazard": "flood", "scenario_id": "atlasova_a1_sel_orta", "budget": 4,
           "threshold_min": 10, "protected_segments": ["ATL-S001"]}
    out = {}
    for p in (0.0, 0.5, 1.0):
        code, _, body = _asgi_request("POST", "/api/plan/live", {**req, "protection_effectiveness": p})
        assert code == 200
        out[p] = json.loads(body)
    r = out[1.0]
    before, unmit = r["before_accessible_pop_est"], r["unmitigated_disrupted_pop_est"]
    protected, repaired = r["existing_protection"]["protected_pop_est"], r["post_event_repair"]["gain_pop_est"]
    assert unmit + protected + repaired <= before + 0.5  # E02: never more than what was lost
    assert out[0.0]["existing_protection"]["expected_protected_pop_est"] == 0.0
    assert out[0.0]["existing_protection"]["expected_loss_pop_est"] == r["unmitigated_loss_pop_est"]
    assert out[1.0]["existing_protection"]["expected_protected_pop_est"] == protected
    assert out[1.0]["existing_protection"]["expected_loss_pop_est"] == r["loss_pop_est"]
    mid = out[0.5]["existing_protection"]["expected_protected_pop_est"]
    assert abs(mid - 0.5 * protected) <= 0.1
    code, _, body = _asgi_request("POST", "/api/plan/live", {**req, "protection_effectiveness": 2})
    assert code == 400


def test_e02_new_investment_is_paid_from_budget_and_not_double_counted():
    """E02: a budgeted pre-event investment with a known effect gets positive spend and expected access effect;
    the remaining budget goes to repair on the network the investment already kept open."""
    req = {"city_id": "atlasova", "hazard": "flood", "scenario_id": "atlasova_a1_sel_orta", "budget": 4, "threshold_min": 10}
    _, _, body = _asgi_request("POST", "/api/plan/live", req)
    base = json.loads(body)
    loss_without = base["loss_pop_est"]
    assert base["new_investment"]["spent_units"] == 0 and base["new_investment"]["effect_pop_est"] == 0
    # Both serial segments hardened before the event: the whole loss is avoided, nothing left to repair.
    code, _, body = _asgi_request("POST", "/api/plan/live", {**req, "new_investment_segments": ["ATL-S001", "ATL-S002"]})
    inv = json.loads(body)
    assert code == 200
    assert inv["new_investment"]["spent_units"] == pytest.approx(4.0) and inv["new_investment"]["effect_pop_est"] == pytest.approx(loss_without)
    assert inv["post_event_repair"]["budget_units"] == pytest.approx(0.0) and inv["post_event_repair"]["gain_pop_est"] == 0
    assert inv["spent_units"] == pytest.approx(4.0)
    # Only one of the two serial segments: no avoided loss by itself; repair finishes the job with the rest.
    _, _, body = _asgi_request("POST", "/api/plan/live", {**req, "new_investment_segments": ["ATL-S001"]})
    half = json.loads(body)
    assert half["new_investment"]["effect_pop_est"] == 0 and half["post_event_repair"]["budget_units"] == pytest.approx(1.0)
    for doc in (base, inv, half):
        assert doc["new_investment"]["effect_pop_est"] + doc["post_event_repair"]["gain_pop_est"] <= loss_without + 1e-6
        assert doc["existing_protection"]["spent_units"] == 0.0
    code, _, body = _asgi_request("POST", "/api/plan/live", {**req, "budget": 2, "new_investment_segments": ["ATL-S001", "ATL-S002"]})
    assert code == 400 and "bütçeyi" in json.loads(body)["error"]
    code, _, body = _asgi_request("POST", "/api/plan/live", {**req, "new_investment_segments": ["NOPE"]})
    assert code == 400 and json.loads(body)["code"] == "bad_parameter"


def test_e01_ready_plans_carry_the_live_identity_and_match():
    """E01: a ready Atlasova plan and a live run of the same request share one identity and agree in numbers;
    Real-city identities appear only on rows verified against an installed package."""
    from resilience.plan import IDENTITY_TOLERANCE_POP
    data = ROOT / "web" / "public" / "data"
    doc = json.loads((data / "atlasova/scenarios/flood/atlasova_a1_sel_orta/plans.json").read_text(encoding="utf-8"))
    assert doc["identity_status"] == "annotated"
    rows = [p for p in doc["plans"] if p.get("identity")]
    assert rows
    for p in rows[:4]:
        code, _, body = _asgi_request("POST", "/api/plan/live", {"city_id": "atlasova", "hazard": "flood",
                                                                 "scenario_id": doc["scenario_id"], "budget": p["budget_units"],
                                                                 "threshold_min": p["threshold_min"]})
        live = json.loads(body)
        assert code == 200 and live["identity"]["identity_sha256"] == p["identity"]["identity_sha256"]
        assert abs(live["after_accessible_pop_est"] - p["after"]["accessible_pop_est"]) <= IDENTITY_TOLERANCE_POP
    for city in ("manisa_center", "valencia_south", "istanbul_kadikoy_uskudar"):
        for path in (data / city / "scenarios").glob("*/*/plans.json"):
            if path.parent.parent.name in ("flood", "earthquake"):
                d = json.loads(path.read_text(encoding="utf-8"))
                verified = [p for p in d["plans"] if p.get("identity")]
                if not verified:
                    assert d["identity_status"] in ("package_missing", "mismatch"), path
                else:
                    assert d["identity_status"] == ("annotated" if len(verified) == len(d["plans"]) else "partial"), path
                    assert all(not p.get("identity_mismatch") for p in verified), path


def test_f05_f06_reject_pin_and_own_list_use_the_same_budget():
    """F05: a rejected candidate leaves the plan and another is chosen; a pinned one is required.
    F06: the user's list is compared with the recommendation and with no intervention under the same budget cap."""
    req = {"city_id": "atlasova", "hazard": "flood", "scenario_id": "atlasova_a1_sel_cok_kotu", "budget": 6, "threshold_min": 10}
    base = json.loads(_asgi_request("POST", "/api/plan/live", req)[2])
    base_ids = [s["intervention_id"] for s in base["steps"]]
    assert base_ids and base["candidate_options"][0]["id"] == base_ids[0]
    rejected = base_ids[0]
    code, _, body = _asgi_request("POST", "/api/plan/live", {**req, "exclude_candidates": [rejected]})
    alt = json.loads(body)
    assert code == 200 and alt["user_excluded_candidates"] == [rejected]
    assert rejected not in [s["intervention_id"] for s in alt["steps"]]
    assert alt["gain_pop_est"] <= base["gain_pop_est"]
    # Pinning a candidate the plan would not pick puts it first and keeps the budget.
    other = next(o["id"] for o in base["candidate_options"] if o["id"] not in base_ids)
    code, _, body = _asgi_request("POST", "/api/plan/live", {**req, "pin_candidates": [other]})
    pinned = json.loads(body)
    assert code == 200 and pinned["steps"][0]["intervention_id"] == other
    assert pinned["spent_units"] <= 6 + 1e-9
    # Own list: same cap, recommendation is never worse than the list or doing nothing.
    code, _, body = _asgi_request("POST", "/api/plan/live", {**req, "user_list": [other]})
    cmp_ = json.loads(body)["user_list_comparison"]
    assert code == 200 and cmp_["budget_cap_units"] == 6 and cmp_["user_list"] == [other]
    assert cmp_["user_spent_units"] <= cmp_["budget_cap_units"]
    assert cmp_["recommended_gain_pop_est"] >= cmp_["user_gain_pop_est"] >= cmp_["no_intervention_gain_pop_est"] == 0
    # Bad lists are rejected with 400, not 500.
    for bad in ({"user_list": "x"}, {"user_list": ["NOPE"]}, {"exclude_candidates": 3},
                {"user_list": [o["id"] for o in base["candidate_options"]]}):
        assert _asgi_request("POST", "/api/plan/live", {**req, **bad})[0] == 400, bad
