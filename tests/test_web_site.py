"""Faz 7: static web site structure smoke test (no browser in CI; see docs for manual check)."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
DATA = WEB / "public" / "data"
TABS = ["genel", "sel", "deprem", "sicak", "kuraklik", "eylem", "kanit", "kaynaklar"]


def test_index_has_all_pages_and_assets():
    html = (WEB / "panel.html").read_text(encoding="utf-8")
    assert re.findall(r'data-tab="(\w+)"', html) == TABS
    assert 'src="app.js"' in html and 'href="style.css"' in html
    assert "OpenStreetMap" in html and 'lang="tr"' in html
    assert not re.search(r"\d[\d.,]*\s*(kişi|birim)", html), "HTML'de sabit sayı olmamalı"


def test_app_routes_every_tab_and_reads_only_public_data():
    js = (WEB / "app.js").read_text(encoding="utf-8")
    pages = re.search(r"const PAGES = \{([^}]*)\}", js).group(1)
    assert [k.split(":")[0].strip() for k in pages.split(",")] == TABS
    assert 'const DATA = "public/data"' in (WEB / "shared.js").read_text(encoding="utf-8")  # H07: shared constant
    assert "fetch(" in js and js.count("fetch(") == 1  # single loader, only under DATA


def test_static_paths_used_by_app_exist_in_committed_export():
    js = (WEB / "app.js").read_text(encoding="utf-8")
    index = json.loads((DATA / "index.json").read_text(encoding="utf-8"))
    static = set(re.findall(r'cityJSON\("([^"$]+)"\)', js))
    assert {"readiness.json", "action_plan.json", "layers/facilities.geojson"} <= static
    for city in index["cities"]:
        base = DATA / city["city_id"]
        if city.get("context_only"):
            assert city["center"] is None and (base / "heat_context.json").is_file()
            assert (base / "readiness.json").is_file()
            assert not (base / "city.json").exists() and not (base / "layers").exists()
            assert not (base / "scenarios").exists() and not (base / "action_plan.json").exists()
            continue
        meta = json.loads((base / "city.json").read_text(encoding="utf-8"))
        proxy = next((s for s in meta["scenarios"]["heat"] if s.get("access_basis") == "osm_proxy"), None)
        if proxy:
            assert (base / proxy["access_layer"]).is_file() and (base / meta["heat_context_file"]).is_file()
        for rel in static:
            if proxy and rel == "scenarios/heat/heat/forecast.json":
                assert not (base / rel).exists()
                continue
            if rel.startswith("scenarios/heat") and not meta["scenarios"]["heat"]:
                continue
            if (rel.startswith("scenarios/greening") or rel == "layers/heat_priority_grid.geojson") \
                    and not meta["scenarios"].get("greening"):
                continue
            if rel.startswith("scenarios/drought") and not any(
                    d.get("readiness") != "MISSING" for d in meta["scenarios"]["drought"]):
                continue
            assert (base / rel).exists(), (city["city_id"], rel)
        for hazard in ("flood", "earthquake"):
            for sc in meta["scenarios"][hazard]:
                for name in ("plans.json", "hazard.geojson"):
                    assert (base / "scenarios" / hazard / sc["scenario_id"] / name).exists()


@pytest.mark.skipif(shutil.which("node") is None, reason="node yok")
def test_app_js_syntax():
    subprocess.run(["node", "--check", str(WEB / "app.js")], check=True)


@pytest.mark.skipif(shutil.which("node") is None, reason="node yok")
def test_every_page_renders_from_exported_data_in_node_dom_stub():
    """Runs app.js page renderers against web/public/data with a DOM stub (no network, no Leaflet -> SVG map)."""
    index = json.loads((DATA / "index.json").read_text(encoding="utf-8"))
    ids = [c["city_id"] for c in index["cities"]]
    run = subprocess.run(["node", str(ROOT / "tests" / "web_harness.js"), str(WEB), *ids],
                         check=True, capture_output=True, text=True, timeout=120)
    rows = json.loads(run.stdout)
    assert len(rows) == len(ids) * len(TABS)
    assert all(r[2] == "ok" for r in rows), [r for r in rows if r[2] != "ok"]
    assert json.loads(run.stderr.strip().splitlines()[-1]) == [], "undefined/NaN rendered"


@pytest.mark.skipif(shutil.which("node") is None, reason="node yok")
def test_clicking_a_step_focuses_the_map():
    out = json.loads(subprocess.run(["node", str(ROOT / "tests" / "web_focus.js"), str(WEB)], capture_output=True,
                                    text=True, check=True).stdout)
    lf = out["leaflet"]
    assert lf["focusG1"] is True and lf["groupSize"] == 2  # both segments of the step are framed
    assert lf["styled"] >= 2 and lf["popup"] == 1 and lf["focusMissing"] is False
    svg = out["svg"]
    assert svg["focusC7"] is True and svg["lit"] == ["C7"] and svg["viewBox"] and svg["focusMissing"] is False
    js = (WEB / "app.js").read_text(encoding="utf-8")
    assert ".steps tbody tr" in js and "handle.focus(step.intervention_id" in js


def test_local_leaflet_fallback_is_vendored():
    html = (WEB / "panel.html").read_text(encoding="utf-8")
    assert 'onerror="loadVendorLeaflet()"' in html and "vendor/leaflet/leaflet.js" in html
    vendor = WEB / "vendor" / "leaflet"
    assert (vendor / "leaflet.js").read_text(encoding="utf-8").startswith("/* @preserve\n * Leaflet 1.9")
    assert (vendor / "leaflet.css").exists() and (vendor / "LICENSE").exists()
    assert sum(p.stat().st_size for p in vendor.rglob("*")) < 1_000_000


@pytest.mark.skipif(shutil.which("node") is None, reason="node yok")
def test_url_state_roundtrip_and_how_calculated_panel():
    js = (WEB / "app.js").read_text(encoding="utf-8")
    for param in ("city", "case", "variant", "service", "budget", "threshold", "method", "stage", "version"):
        assert f'"{param}"' in js, f"URL state missing {param}"
    assert "Nasıl hesaplandı?" in js
    # Execute readUrlSelection + syncUrl in node VM
    script = """
    const fs = require("fs"), vm = require("vm");
    const src = fs.readFileSync(process.argv[1], "utf8").replace(/\\ninit\\(\\);\\s*$/, "\\n");
    let replaced = null;
    const ctx = {
      document: { querySelector: () => null, querySelectorAll: () => [] },
      location: { hash: "#sel", href: "http://localhost:8080/?city=atlasova&case=atlasova_a1_sel_orta&variant=orta&service=hospital&budget=3&threshold=10&method=greedy&stage=after&version=v1#sel" },
      history: { replaceState(_a, _b, u) { replaced = String(u); } },
      window: {}, console, URL, Intl, Math, JSON, Number, String, Set, Map, Object, Array, Promise, setTimeout,
    };
    ctx.window = ctx;
    vm.createContext(ctx);
    vm.runInContext(src + "\\nglobalThis.__s = state; globalThis.__r = readUrlSelection; globalThis.__u = syncUrl;", ctx);
    ctx.__r();
    ctx.__s.cityId = "atlasova";
    ctx.__u({ budget: 5 });
    console.log(JSON.stringify({ sel: ctx.__s.sel, replaced }));
    """
    out = json.loads(subprocess.run(["node", "-e", script, str(WEB / "app.js")], capture_output=True, text=True, check=True).stdout)
    assert out["sel"]["case"] == "atlasova_a1_sel_orta"
    assert out["sel"]["variant"] == "orta"
    assert out["sel"]["service"] == "hospital"
    assert out["sel"]["threshold"] == 10
    assert out["sel"]["budget"] == 5
    assert "budget=5" in out["replaced"] and "version=v1" in out["replaced"] and "stage=after" in out["replaced"]


def test_turkish_decimal_formatting_freshness_and_banner_rules():
    """D4: no English decimals in Turkish evidence/report exports; freshness labels present;
    synthetic banner hidden on #kanit; collapsed guide persisted in localStorage."""
    eng_dec = re.compile(r"%\d+\.\d+|\b\d+\.\d+\s*(?:puan|°C|km|cm|hm³|mm|dk|birim|×)")
    for p in sorted((DATA / "evidence").glob("*.json")):
        if p.name == "index.json":
            continue
        doc = json.loads(p.read_text(encoding="utf-8"))
        assert doc["local_data"].get("latest_observation"), p.name
        assert doc["local_data"].get("freshness_label"), p.name

        def check_strings(obj):
            if isinstance(obj, str):
                if obj.startswith("http"):
                    return
                assert not eng_dec.search(obj), (p.name, obj)
            elif isinstance(obj, dict):
                for k, v in obj.items():
                    if k in ("url", "sha256", "generated_at", "accessed_at", "file", "map_layer", "run_id"):
                        continue
                    check_strings(v)
            elif isinstance(obj, list):
                for item in obj:
                    check_strings(item)

        check_strings(doc)

    md = (ROOT / "reports" / "YONTEM_BASARI.md").read_text(encoding="utf-8")
    assert not eng_dec.search(md), "YONTEM_BASARI.md contains English decimal"

    js = (WEB / "app.js").read_text(encoding="utf-8")
    assert 'if (page === "kanit")' in js and "ra_guide_open" in js and "updateKindBanner" in js
