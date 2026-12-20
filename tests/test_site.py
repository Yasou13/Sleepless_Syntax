"""Website pages (web/*.html except panel.html): static checks, no browser."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
DATA = WEB / "public" / "data"
PAGES = ["index.html", "atlasova.html", "sehirler.html", "plan.html", "yontem.html", "hakkinda.html"]
sys.path.insert(0, str(ROOT / "scripts"))


@pytest.mark.parametrize("name", PAGES)
def test_page_shell_links_and_no_fixed_numbers(name):
    html = (WEB / name).read_text(encoding="utf-8")
    assert 'lang="tr"' in html and 'src="site.js"' in html and 'href="site.css"' in html
    assert "OpenStreetMap" in html and 'href="panel.html"' in html
    assert not re.search(r"\d[\d.,]*\s*(kişi|birim|dk)", html), "HTML'de sabit sayı olmamalı"
    for href in re.findall(r'href="([a-z]+\.html)', html):
        assert (WEB / href).is_file(), href


def test_panel_links_back_to_site():
    assert 'href="index.html"' in (WEB / "panel.html").read_text(encoding="utf-8")


def test_every_static_data_path_exists():
    js = (WEB / "site.js").read_text(encoding="utf-8")
    assert 'const DATA = "public/data"' in (WEB / "shared.js").read_text(encoding="utf-8")  # H07: shared constant
    static = set(re.findall(r'getJSON\("([^"$]+)"\)', js))
    assert {"site/atlasova_map.json", "atlasova/city.json", "evidence/index.json"} <= static
    for rel in static:
        assert (DATA / rel).is_file(), rel
    city = json.loads((DATA / "atlasova" / "city.json").read_text(encoding="utf-8"))
    for hazard in ("flood", "earthquake"):
        for sc in city["scenarios"][hazard]:
            for name in ("plans.json", "hazard.geojson"):
                assert (DATA / "atlasova" / "scenarios" / hazard / sc["scenario_id"] / name).is_file()


def test_real_city_maps_have_their_layers():
    """The Gerçek şehirler page draws every flood, earthquake or heat evidence run from its own export."""
    index = json.loads((DATA / "evidence" / "index.json").read_text(encoding="utf-8"))
    tabs = {"sel": "flood", "deprem": "earthquake", "sicak": "heat"}
    runs = set()
    for c in index["cities"]:
        ev = json.loads((DATA / c["file"]).read_text(encoding="utf-8"))
        link = ev.get("app_link")
        if not link or link["tab"] not in tabs or ev["module_status"] in ("MISSING", "SOURCE_ONLY"):
            continue
        hazard = tabs[link["tab"]]
        runs.add(hazard)
        base = DATA / link["city_id"]
        for rel in ("city.json", "layers/core.geojson", "layers/roads_major.geojson", "layers/population_grid.geojson",
                    "layers/facilities.geojson"):
            assert (base / rel).is_file(), (link["city_id"], rel)
        city = json.loads((base / "city.json").read_text(encoding="utf-8"))
        assert link["case_id"] in [s["scenario_id"] for s in city["scenarios"][hazard]]
        case = base / "scenarios" / hazard / link["case_id"]
        assert (case / "plans.json").is_file()
        if hazard == "heat":
            assert (base / city["urban_heat_grid_layer"]).is_file()
        else:
            assert (case / "hazard.geojson").is_file()
    assert {"flood", "earthquake", "heat"} <= runs


def test_crew_shift_tasks_exist_on_the_map():
    """Every crew task in the València shift can be drawn: it matches a hazard feature id or intervention id."""
    ev = json.loads((DATA / "evidence" / "valencia.json").read_text(encoding="utf-8"))
    case = DATA / ev["app_link"]["city_id"] / "scenarios" / "flood" / ev["app_link"]["case_id"]
    crew = json.loads((case / "plans.json").read_text(encoding="utf-8"))["flood_exposure_analysis"]["crew_recovery"]
    hazard = json.loads((case / "hazard.geojson").read_text(encoding="utf-8"))
    ids = {f.get("id") for f in hazard["features"]} | {f["properties"].get("intervention_id") for f in hazard["features"]}
    assert crew["assignments"] and all(a["task_id"] in ids for a in crew["assignments"])
    assert crew["timeline"][-1]["time_h"] <= crew["shift_hours"]


def test_map_export_matches_fixture():
    from export_site_map import OUT, build

    fresh, saved = build(), json.loads(OUT.read_text(encoding="utf-8"))
    for doc in (fresh, saved):
        doc.pop("generated_at")
    assert fresh == saved, "python scripts/export_site_map.py ile yeniden üretin"
    assert saved["kind"] == "SYNTHETIC" and len(saved["districts"]) == 5
    assert {r["id"] for r in saved["roads"] if r["bridge"]} == {"ATL-S001", "ATL-S003"}
    assert OUT.stat().st_size < 5_000_000


@pytest.mark.skipif(shutil.which("node") is None, reason="node yok")
def test_site_js_syntax():
    subprocess.run(["node", "--check", str(WEB / "site.js")], check=True)


def test_c01_c03_home_opens_with_the_decision_question_and_slim_nav():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert "Beş serinleme noktasını nereye kuralım?" in html
    assert "Ciutat Vella" in html and "beş dakika yürüme" in html and "Resmî tesis senaryosu" in html
    cta = 'href="panel.html?city=barcelona_ciutat_vella&amp;case=registry&amp;budget=5&amp;threshold=5#sicak"'
    assert cta in html and "Planı karşılaştır" in html
    assert 'id="telemetry-strip"' not in html  # telemetry moved to the forecast page
    assert 'id="telemetry-strip"' in (WEB / "ongoru.html").read_text(encoding="utf-8")
    for name in PAGES + ["ongoru.html"]:
        nav = re.search(r'<nav id="site-nav".*?</nav>', (WEB / name).read_text(encoding="utf-8"), re.S).group(0)
        labels = re.findall(r">([^<]+)</a>", nav)
        assert labels[:5] == ["Atlasova", "Şehirler", "Planlama", "Öngörü", "Yöntem"], name
        assert "Ürün" not in labels  # product info lives in the footer
