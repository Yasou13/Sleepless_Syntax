"""Presentation page (web/sunum.html): static checks, no browser."""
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
sys.path.insert(0, str(ROOT / "scripts"))


def test_page_links_assets_and_has_no_fixed_numbers():
    html = (WEB / "sunum.html").read_text(encoding="utf-8")
    assert 'lang="tr"' in html and 'src="sunum.js"' in html and 'href="sunum.css"' in html
    assert "OpenStreetMap" in html and 'href="index.html"' in html
    assert not re.search(r"\d[\d.,]*\s*(kişi|birim|dk)", html), "HTML'de sabit sayı olmamalı"
    assert 'href="sunum.html"' in (WEB / "index.html").read_text(encoding="utf-8")


def test_every_static_data_path_exists():
    js = (WEB / "sunum.js").read_text(encoding="utf-8")
    assert 'const DATA = "public/data"' in js
    static = set(re.findall(r'getJSON\("([^"$]+)"\)', js))
    assert {"sunum/atlasova_map.json", "atlasova/city.json", "evidence/index.json"} <= static
    for rel in static:
        assert (DATA / rel).is_file(), rel
    city = json.loads((DATA / "atlasova" / "city.json").read_text(encoding="utf-8"))
    for hazard in ("flood", "earthquake"):
        for sc in city["scenarios"][hazard]:
            for name in ("plans.json", "hazard.geojson"):
                assert (DATA / "atlasova" / "scenarios" / hazard / sc["scenario_id"] / name).is_file()


def test_map_export_matches_fixture():
    from export_sunum_map import OUT, build

    fresh, saved = build(), json.loads(OUT.read_text(encoding="utf-8"))
    for doc in (fresh, saved):
        doc.pop("generated_at")
    assert fresh == saved, "python scripts/export_sunum_map.py ile yeniden üretin"
    assert saved["kind"] == "SYNTHETIC" and len(saved["districts"]) == 5
    assert {r["id"] for r in saved["roads"] if r["bridge"]} == {"ATL-S001", "ATL-S003"}
    assert OUT.stat().st_size < 5_000_000


@pytest.mark.skipif(shutil.which("node") is None, reason="node yok")
def test_sunum_js_syntax():
    subprocess.run(["node", "--check", str(WEB / "sunum.js")], check=True)
