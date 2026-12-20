"""Plan B items: user-visible claims must be defensible (docs/FINAL_GOREV_PLANI.md B01-B11)."""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
DATA = WEB / "public" / "data"


def _web_text() -> str:
    return "\n".join(p.read_text(encoding="utf-8") for p in sorted(WEB.glob("*.html")) + sorted(WEB.glob("*.js")))


def test_b03_no_fixed_saving_or_equivalent_saving_claim():
    site = (WEB / "site.js").read_text(encoding="utf-8")
    assert "eşdeğer kaynak tasarrufu" not in site
    assert "CITY_CURRENCY" not in site and "? 95 :" not in site
    assert "Para tutarı ve tasarruf gösterilmez" in site


def test_b04_skipped_and_timeout_are_not_shown_as_zero():
    site = (WEB / "site.js").read_text(encoding="utf-8")
    assert '"Çalıştırılmadı"' in site and '"Eksik"' in site
    studio = (WEB / "studio.js").read_text(encoding="utf-8")
    assert "K.methodRowsHtml" in studio


def test_b01_earthquake_live_model_has_its_own_name():
    studio = (WEB / "studio.js").read_text(encoding="utf-8")
    assert "Hazır deprem planı" in studio and "Canlı eşik modeli" in studio


def test_b07_no_life_saving_or_protected_people_wording():
    text = _web_text()
    for phrase in ("hayat kurtarır", "Hayat kurtarıldı", "kişi korundu", "Önleyici hazırlıkla korunan"):
        assert phrase not in text, phrase
    atlas = (WEB / "atlasova.html").read_text(encoding="utf-8")
    assert "sentetik" in re.search(r"<title>(.*?)</title>", atlas).group(1)


def test_b08_b09_preparedness_brief_is_data_driven_and_honest():
    brief = json.loads((DATA / "preparedness_brief.json").read_text(encoding="utf-8"))
    cards = {c["city_id"]: c for c in brief["city_cards"]}
    bcn = " ".join(cards["barcelona_ciutat_vella"]["preparedness_actions"])
    assert "nüfus hedefinde +1.976" in bcn and "ısı hedefinde +1.952" in bcn
    assert "akış öngörüsünden bağımsız" in " ".join(cards["manisa_center"]["preparedness_actions"])
    val = cards["valencia_south"]["forecast_signal"]
    assert "doğrulanmadı" in val["evidence"] and "TimesFM" not in val["badge"]
    ct = cards["cape_town"]
    assert "%15,8 yanlış alarm" in ct["forecast_signal"]["badge"]
    assert "varsayımsal" in " ".join(ct["preparedness_actions"])
    proof = brief["atlasova_mitigation_proof"]
    assert proof["existing_protection_spent_units"] == 0.0 and proof["new_investment_effect_pop_est"] == 0.0


def test_b11_crew_outputs_are_drill_drafts():
    for name in ("site.js", "studio.js"):
        js = (WEB / name).read_text(encoding="utf-8")
        assert "Tatbikat taslağı, iş emri değildir" in js
        assert "Vardiya Emri Yazdır" not in js


def test_b10_snapshot_telemetry_never_labeled_live():
    site = (WEB / "site.js").read_text(encoding="utf-8")
    assert "paintTelemetry(snap, { fromSnapshot: true })" in site


def test_g04_forecast_never_drives_road_closures():
    """G04: no validated physical link exists, so road closure modules must not read forecasts or river flow."""
    for rel in ("resilience/hazards/flood.py", "resilience/hazards/road_damage.py", "resilience/hazards/earthquake.py",
                "resilience/flood_opt.py", "resilience/sources/flood.py"):
        src = (ROOT / rel).read_text(encoding="utf-8")
        assert "resilience.forecast" not in src and "discharge" not in src.lower(), rel


def test_h05_concurrent_live_requests_do_not_mix_results():
    """H05: two users with different selections get their own results, also when requests overlap."""
    import asyncio
    from tests.test_live_platform import _asgi_request

    async def both():
        loop = asyncio.get_running_loop()
        reqs = [{"city_id": "atlasova", "hazard": "flood", "scenario_id": "atlasova_a1_sel_orta", "budget": b,
                 "threshold_min": 10} for b in (0, 4)]
        return await asyncio.gather(*[loop.run_in_executor(None, _asgi_request, "POST", "/api/plan/live", r) for r in reqs])

    (c0, _, b0), (c4, _, b4) = asyncio.run(both())
    r0, r4 = json.loads(b0), json.loads(b4)
    assert c0 == c4 == 200
    assert r0["budget_units"] == 0 and r0["gain_pop_est"] == 0
    assert r4["budget_units"] == 4 and r4["gain_pop_est"] > 9000


# O5: scan every user-visible source (pages, scripts, served data) for wording the
# final review flagged, instead of only checking one string per item.
FORBIDDEN_PHRASES = (
    "saha emri",
    "önleyici yatırım",
    "canlı stüdyo",
    "canlı karar",
    "kişi-dakika tasarruf",
    "hayat kurtar",
)
NEGATED_CLAIMS = ("kurtarılan kişi", "hizmet garantisi", "önlenen ölüm")
NEGATIONS = ("değil", "edilmez", "hesaplanmaz", "yapılmaz", "içermez", "üretilmez", "iddia edilmez")


def _visible_sources() -> list[Path]:
    files = sorted(WEB.glob("*.html")) + sorted(WEB.glob("*.js"))
    return files + sorted(DATA.rglob("*.json"))


def test_o5_no_flagged_wording_on_any_visible_surface():
    hits = []
    for path in _visible_sources():
        low = path.read_text(encoding="utf-8").lower()
        hits += [f"{path.relative_to(ROOT)}: {p}" for p in FORBIDDEN_PHRASES if p in low]
    assert not hits, hits


def test_o5_safety_claims_only_appear_negated():
    bad = []
    for path in _visible_sources():
        low = path.read_text(encoding="utf-8").lower()
        for phrase in NEGATED_CLAIMS:
            for m in re.finditer(re.escape(phrase), low):
                if low[m.end():m.end() + 1] == "|":  # part of a filter regex, not shown text
                    continue
                sentence = re.split(r"[.!?\"<]", low[m.start():m.end() + 160])[0]
                if not any(n in sentence for n in NEGATIONS):
                    bad.append(f"{path.relative_to(ROOT)}: {low[m.start():m.end() + 60]!r}")
    assert not bad, bad


def test_o2_preparedness_numbers_come_from_plan_files():
    import resilience.preparedness as prep
    gmpe = prep._plan_loss("istanbul_kadikoy_uskudar", "earthquake", "istanbul_mw75_yalniz_gmpe", 15.0)
    ibb = prep._plan_loss("istanbul_kadikoy_uskudar", "earthquake", "istanbul_mw75_ibb_bina_kati", 15.0)
    brief = json.loads((DATA / "preparedness_brief.json").read_text(encoding="utf-8"))
    card = next(c for c in brief["city_cards"] if c["city_id"] == "istanbul_kadikoy_uskudar")
    assert prep._tr(gmpe) in card["forecast_signal"]["evidence"] and prep._tr(ibb) in card["forecast_signal"]["evidence"]
    src = (ROOT / "resilience" / "preparedness.py").read_text(encoding="utf-8")
    for literal in ("545.441", "53.748", "2.951", "10039", "18418"):
        assert literal not in src, literal


def test_o2_platform_summary_counts_are_not_literals():
    src = (ROOT / "scripts" / "build_live_assets.py").read_text(encoding="utf-8")
    for literal in ('"real_interactive_cities": 5', '"hazards_supported": 4', ': 959,', ': 316,'):
        assert literal not in src, literal
    for js, literal in (("site.js", "bir yer değişir"), ("ongoru.js", "~3× artış"), ("ongoru.js", "155 belediye")):
        assert literal not in (WEB / js).read_text(encoding="utf-8"), literal


def test_o4_live_crew_controls_check_city_package():
    site = (WEB / "site.js").read_text(encoding="utf-8")
    block = site[site.index("const missingPkg"):site.index("box.innerHTML", site.index("const missingPkg"))]
    assert "missing_package_cities" in block and "canlı yeniden çizelgeleme kapalı" in block


def test_f04_every_road_step_has_its_own_geometry_and_place():
    """F04: each ready road step carries a coordinate taken from the same id in hazard.geojson."""
    checked = 0
    for path in sorted(DATA.glob("*/scenarios/*/*/plans.json")):
        if path.parent.parent.name not in ("flood", "earthquake") or not (path.parent / "hazard.geojson").is_file():
            continue
        ids = {f["properties"].get("intervention_id") for f in
               json.loads((path.parent / "hazard.geojson").read_text(encoding="utf-8"))["features"]}
        for p in json.loads(path.read_text(encoding="utf-8"))["plans"]:
            for s in p.get("steps") or []:
                assert "location" in s and "near_road" in s, path
                if s["intervention_id"] in ids:
                    assert s["location"] and len(s["location"]) == 2, (path, s["intervention_id"])
                    checked += 1
                if s["near_road"]:
                    assert s["near_road_m"] is not None and s["near_road_m"] <= 250
    assert checked > 100
    site = (WEB / "site.js").read_text(encoding="utf-8")
    assert "Adsız yol kesimi · ${place}" in site and "Konum_Lon" in site


def test_f09_pair_explainer_matches_the_live_engine():
    """F09: the studio's single-vs-both link table is the live engine's own answer, not typed numbers."""
    import json
    from resilience.server import plan_live_response
    doc = json.loads((ROOT / "web/public/data/atlasova/pair_explainer.json").read_text(encoding="utf-8"))
    for case in doc["cases"]:
        assert [o["id"] for o in case["options"]] == ["none", "only_bridge", "only_approach", "both"]
        for o in case["options"]:
            r = json.loads(plan_live_response({"city_id": "atlasova", "hazard": "flood", "scenario_id": case["scenario_id"],
                                               "budget": 0, "threshold_min": doc["threshold_min"],
                                               "protected_segments": o["open_links"]}).body)
            assert r["disrupted_accessible_pop_est"] == o["accessible_pop_est"]
        gains = {o["id"]: o["gain_vs_none_pop_est"] for o in case["options"]}
        assert gains["both"] > gains["only_bridge"] + gains["only_approach"]  # the links work only together


def test_g02_forecast_vs_actual_is_dated_and_coverage_is_recounted():
    """G02: every month carries observed, point and band; coverage is the recount of months inside the band."""
    import json
    doc = json.loads((ROOT / "web/public/data/forecast_vs_actual.json").read_text(encoding="utf-8"))
    assert doc["nominal_coverage"] == 0.8 and doc["series"]
    for s in doc["series"]:
        for ld in s["leads"]:
            pts = ld["points"]
            months = [p["month"] for p in pts]
            assert months == sorted(months) and len(set(months)) == len(months) == ld["n"]
            for p in pts:
                assert p["q10"] <= p["point"] <= p["q90"] or p["q10"] <= p["q90"]
                assert p["inside"] == (p["q10"] <= p["actual"] <= p["q90"])
            assert ld["inside"] == sum(p["inside"] for p in pts)
            assert abs(ld["coverage"] - ld["inside"] / ld["n"]) < 1e-4
    assert (ROOT / "reports/final/TAHMIN_GERCEKLESEN.md").is_file()


def test_h05_long_live_plan_does_not_hold_up_other_requests(monkeypatch):
    """H05: on one server event loop, while one user's long plan is computing, another user's health and
    plan requests still answer, and each answer belongs to its own request."""
    import asyncio
    import time
    import resilience.server as server

    real = server.plan_live_response

    def slow(body, t0=None):
        if body.get("budget") == 6:
            time.sleep(1.5)  # stands in for a long search
        return real(body, t0)

    monkeypatch.setattr(server, "plan_live_response", slow)
    req = {"city_id": "atlasova", "hazard": "flood", "scenario_id": "atlasova_a1_sel_cok_kotu", "threshold_min": 10}

    async def call(method, path, body=None):
        payload = json.dumps(body).encode() if body is not None else b""
        scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method, "scheme": "http",
                 "path": path, "raw_path": path.encode(), "query_string": b"",
                 "headers": [(b"content-type", b"application/json")] if body is not None else [],
                 "client": ("127.0.0.1", 1), "server": ("127.0.0.1", 8080)}
        out = {"status": 500, "body": b""}
        sent = False

        async def receive():
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": payload, "more_body": False}
            await asyncio.sleep(3600)

        async def send(msg):
            if msg["type"] == "http.response.start":
                out["status"] = msg["status"]
            elif msg["type"] == "http.response.body":
                out["body"] += msg.get("body") or b""

        await server.app(scope, receive, send)
        out["at"] = time.perf_counter()
        return out

    async def scenario():
        t0 = time.perf_counter()
        long_ = asyncio.create_task(call("POST", "/api/plan/live", {**req, "budget": 6}))
        await asyncio.sleep(0.05)  # the long plan has started
        health, other = await asyncio.gather(call("GET", "/api/health"), call("POST", "/api/plan/live", {**req, "budget": 2}))
        return t0, await long_, health, other

    t0, long_, health, other = asyncio.run(scenario())
    assert long_["status"] == health["status"] == other["status"] == 200
    assert health["at"] < long_["at"] and other["at"] < long_["at"]
    assert health["at"] - t0 < 1.0
    assert json.loads(long_["body"])["budget_units"] == 6 and json.loads(other["body"])["budget_units"] == 2


def test_e07_district_sums_match_city_totals():
    """E07: district sums plus the population outside any district equal the city totals in every state."""
    import json
    doc = json.loads((ROOT / "web/public/data/atlasova/district_objectives.json").read_text(encoding="utf-8"))
    for state, tot in doc["totals"].items():
        dd = doc["districts"][state]
        assert abs(sum(d["pop"] for d in dd.values()) - tot["total"]) < 0.5, state
        assert abs(sum(d["accessible"] for d in dd.values()) - tot["accessible"]) < 0.5, state
        assert abs(sum(d["unmapped"] for d in dd.values()) - tot["unmapped"]) < 0.5, state
    assert doc["totals"]["normal"]["total"] == doc["totals"]["disrupted"]["total"]


def test_e08_objectives_respect_budget_and_their_own_goal():
    """E08: each objective's choice fits the budget and is at least as good as the others on its own goal."""
    import json
    doc = json.loads((ROOT / "web/public/data/atlasova/district_objectives.json").read_text(encoding="utf-8"))
    o = doc["objectives"]
    for v in o.values():
        assert v["spent_units"] <= doc["budget_units"] + 1e-9
        assert v["spent_units"] == sum(doc["candidates"][c] for c in v["chosen"])
    assert all(o["population"]["main_case_accessible"] >= v["main_case_accessible"] for v in o.values())
    assert all(o["least_served"]["least_served_share"] >= v["least_served_share"] for v in o.values())
    assert all(o["robust"]["worst_case_accessible"] >= v["worst_case_accessible"] for v in o.values())
    # The live engine gives the same main-case result for the population pick.
    from resilience.server import plan_live_response
    r = json.loads(plan_live_response({"city_id": "atlasova", "hazard": "flood", "scenario_id": doc["main_case"],
                                       "budget": 0, "threshold_min": doc["threshold_min"],
                                       "protected_segments": o["population"]["chosen"]}).body)
    assert r["disrupted_accessible_pop_est"] == o["population"]["main_case_accessible"]


def test_h06_server_split_keeps_urls_and_imports():
    """H06: city/scenario loading and plan/crew computation live in their own modules; the API URLs and the
    names scripts import from resilience.server stay the same."""
    import resilience.live_data as live_data
    import resilience.live_plan as live_plan
    import resilience.server as server
    paths = sorted((r.path, tuple(sorted(getattr(r, "methods", None) or ()))) for r in server.app.routes if r.path != "")
    assert [p for p, _ in paths if p.startswith("/api/")] == sorted([
        "/api/health", "/api/live/telemetry", "/api/preparedness", "/api/cities/{city_id}/interactive",
        "/api/plan/live", "/api/crew/live", "/api/drought/whatif", "/api/dispatch/export"])
    for name in ("plan_live_response", "crew_live_response", "_bad_param", "_finite"):
        assert getattr(server, name) is getattr(live_plan, name)
    for name in ("_get_city", "_load_base_scenario", "city_package_ready", "LIVE_CITY_CONFIGS", "_CITY_CACHE"):
        assert getattr(server, name) is getattr(live_data, name)


def test_h07_shared_plan_pick_is_defined_once_and_loaded_first():
    """H07 (first stage): pickPlan, esc and DATA live in web/shared.js; site.js and app.js no longer define
    their own, and every page loads shared.js before them. The pick never jumps to another threshold."""
    import re
    import subprocess
    for f in ("site.js", "app.js"):
        src = (ROOT / "web" / f).read_text(encoding="utf-8")
        assert not re.search(r"^(const|function) (pickPlan|esc|DATA)\b", src, re.M), f
    for html in (ROOT / "web").glob("*.html"):
        t = html.read_text(encoding="utf-8")
        for main in ("site.js", "app.js"):
            if f'src="{main}"' in t:
                assert 0 <= t.find('src="shared.js"') < t.find(f'src="{main}"'), html.name
    js = (ROOT / "web/shared.js").read_text(encoding="utf-8") + """
const doc = { plans: [5, 10].flatMap(t => [0, 2, 4].map(b => ({ budget_units: b, threshold_min: t, id: `${t}-${b}` }))) };
console.log(JSON.stringify([pickPlan(doc, 2, 10).id, pickPlan(doc, 3, 10).id, pickPlan(doc, 9, 10).id, pickPlan(doc, 2, 7).id]));
"""
    out = subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout
    assert json.loads(out) == ["10-2", "10-2", "10-4", "5-2"]


def test_final_valencia_river_point_is_withheld_from_pages():
    """The València grid point (641 m, ~0.03 m3/s) is not shown as a Júcar forecast; its data stays for audit."""
    brief = json.loads((DATA / "preparedness_brief.json").read_text(encoding="utf-8"))
    by_city = {d["city_id"]: d for d in brief["timesfm_summary"]["datasets"]}
    assert "641 m" in by_city["valencia_south"]["excluded_reason"]
    assert by_city["manisa_center"]["excluded_reason"] is None
    assert "!d.excluded_reason" in (WEB / "ongoru.js").read_text(encoding="utf-8")
    assert (WEB / "app.js").read_text(encoding="utf-8").count("!d.excluded_reason") == 2


def test_final_heat_days_are_not_presented_as_a_trend_multiplier():
    brief = json.loads((DATA / "preparedness_brief.json").read_text(encoding="utf-8"))
    trend = brief["barcelona_heat_trend"]
    top = max(trend["yearly"], key=lambda y: y["days_ge_34_3"])
    assert (trend["peak_days_year"], trend["peak_days"]) == (top["year"], top["days_ge_34_3"])
    for name in ("ongoru.js", "app.js"):
        assert "avg_days_ge_34_3_last_5y / bcn.avg_days_ge_34_3_first_5y" not in (WEB / name).read_text(encoding="utf-8")


def test_final_hypothetical_earthquakes_and_old_data_are_labeled():
    studio = (WEB / "studio.js").read_text(encoding="utf-8")
    assert "Deprem · gerçek" not in studio and studio.count("Varsayımsal deprem") == 2
    site = (WEB / "site.js").read_text(encoding="utf-8")
    assert ">Güncel (" not in site and "Son veri (" in site
    assert "deprem simülasyonunun ortalamasıdır" in site and "flood_exposure_analysis" in site


def test_final_method_page_exhaustive_claim_matches_the_report():
    rows = json.loads((DATA / "method_report.json").read_text(encoding="utf-8"))
    rows = rows.get("optimization_summary") or rows.get("optimization_rows")
    real = [r for r in rows if r["city_kind"] != "SYNTHETIC"]
    n = sum(r["exhaustive_rows"] for r in real)
    assert f"{n} gerçek şehir satırında" in (WEB / "yontem.html").read_text(encoding="utf-8")
    assert all((r["max_exhaustive_gap_pct"] or 0) == 0 for r in real)


def test_final_static_files_are_revalidated():
    from tests.test_live_platform import _asgi_request
    code, headers, _ = _asgi_request("GET", "/index.html")
    values = {(k.decode() if isinstance(k, bytes) else k).lower(): (v.decode() if isinstance(v, bytes) else v)
              for k, v in (headers.items() if isinstance(headers, dict) else headers)}
    assert code == 200 and values["cache-control"] == "no-cache"
