"""D3 tests: method_report.json schema, YONTEM_BASARI.md disclaimer, and TimesFM honesty."""
from __future__ import annotations

import json
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
REPORT_JSON = ROOT / "web" / "public" / "data" / "method_report.json"
REPORT_MD = ROOT / "reports" / "YONTEM_BASARI.md"
SCHEMA = json.loads((ROOT / "web" / "schema" / "method_report.schema.json").read_text(encoding="utf-8"))


def test_method_report_json_validates_against_schema():
    assert REPORT_JSON.exists()
    raw = REPORT_JSON.read_text(encoding="utf-8")
    assert "NaN" not in raw and "Infinity" not in raw
    doc = json.loads(raw)
    Draft202012Validator(SCHEMA).validate(doc)
    assert "Model içi kıyas" in doc["disclaimer"]
    assert "dış doğrulama değildir" in doc["disclaimer"]
    assert len(doc["optimization_rows"]) >= 10
    assert len(doc["forecast_rows"]) >= 4
    # TimesFM never shown unless timesfm_ran is True
    for f in doc["forecast_rows"]:
        if not f["timesfm_ran"]:
            assert "timesfm" not in f["best_model"].lower()


def test_method_report_markdown_has_disclaimer_and_cities():
    assert REPORT_MD.exists()
    md = REPORT_MD.read_text(encoding="utf-8")
    assert "Model içi kıyas: aynı varsayımlar altında yöntemler arası fark. Gerçek olayla dış doğrulama değildir." in md
    for city in ("Atlasova", "València", "Manisa", "Cape Town"):
        assert city in md


def test_b06_real_and_synthetic_rows_are_separate():
    doc = json.loads(REPORT_JSON.read_text(encoding="utf-8"))
    t = doc["totals_by_kind"]
    assert t["real"]["rows"] == 138 and t["synthetic"]["rows"] == 140
    assert t["real"]["greedy_strictly_beats_both"] == 114
    assert t["synthetic"]["greedy_strictly_beats_both"] == 101
    assert t["real"]["rows_with_a_tie_or_loss"] == 24


def test_b06_old_combined_count_is_not_presented():
    for rel in ("README.md", "docs/DEMO_AKISI.md", "web/index.html", "web/yontem.html", "web/site.js", "web/app.js"):
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert "266/266" not in text and "7,05×" not in text, rel
