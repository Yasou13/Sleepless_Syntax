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
