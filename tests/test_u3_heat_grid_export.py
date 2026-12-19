"""U-3 regression tests: urban_heat_grid readiness, web export, B-1/B-3/ASPB preservation, and UI copy."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml
from jsonschema import Draft202012Validator

from resilience.readiness import city_readiness
from resilience.schema import dumps_strict, read_json
from resilience.web_export import MAX_BYTES

ROOT = Path(__file__).resolve().parents[1]
CITY = "barcelona_ciutat_vella"
WEB_CITY = ROOT / "web" / "public" / "data" / CITY
REPORTS = ROOT / "reports" / CITY


def _validator(schema_name: str) -> Draft202012Validator:
    return Draft202012Validator(read_json(ROOT / "web" / "schema" / f"{schema_name}.schema.json"))


def test_barcelona_readiness_and_web_export_uhi_layer():
    readiness_report = read_json(ROOT / "reports" / "readiness" / f"{CITY}.json")
    web_readiness = read_json(WEB_CITY / "readiness.json")
    assert readiness_report["modules"]["greening"]["status"] == "READY"
    assert readiness_report["modules"]["greening"]["scope"] == "inspection_only"
    assert web_readiness["modules"]["greening"]["status"] == "READY"
    assert web_readiness["modules"]["greening"]["scope"] == "inspection_only"
    _validator("readiness").validate(web_readiness)

    index = read_json(ROOT / "web" / "public" / "data" / "index.json")
    _validator("index").validate(index)
    by_id = {c["city_id"]: c for c in index["cities"]}
    assert by_id[CITY]["readiness"]["greening"] == "READY"

    city_doc = read_json(WEB_CITY / "city.json")
    _validator("city").validate(city_doc)
    assert city_doc["urban_heat_grid_layer"] == "layers/urban_heat_grid.geojson"
    assert "layers/urban_heat_grid.geojson" in city_doc["files"]

    uhi_path = WEB_CITY / "layers" / "urban_heat_grid.geojson"
    assert uhi_path.is_file()
    assert uhi_path.stat().st_size <= MAX_BYTES
    uhi = read_json(uhi_path)
    _validator("geojson").validate(uhi)
    dumps_strict(uhi)

    assert {"OBSERVED", "SCENARIO"} <= set(uhi["source_kinds"])
    prov = uhi["provenance"]
    assert prov["scene_id"] == "LC09_L2SP_197031_20250815_02_T1"
    assert str(prov["scene_date"]).startswith("2025-08-15")
    assert "Landsat 9" in prov["sensor"]
    assert "30 m" in prov["resolution"]
    assert prov["cloud_cover_pct"] == pytest.approx(0.09)
    assert prov["units"]["lst_c"] == "°C"
    assert prov["units"]["ndvi"] == "-1..1"
    assert prov["summary"]["cells"] == len(uhi["features"]) == 547
    assert prov["summary"]["ranked_cells"] == 515
    assert any("hava sıcaklığı değildir" in note for note in prov["limitations"])


def test_missing_or_invalid_heat_grid_reports_missing(tmp_path):
    cfg = yaml.safe_load((ROOT / "configs" / f"{CITY}.yaml").read_text(encoding="utf-8"))
    cfg["paths"]["inputs_dir"] = str(tmp_path / "inputs")
    cfg_path = tmp_path / "barcelona_missing_uhi.yaml"
    cfg_path.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    assert city_readiness(cfg_path)["modules"]["greening"]["status"] == "MISSING"

    (tmp_path / "inputs").mkdir()
    (tmp_path / "inputs" / "urban_heat_grid.geojson").write_text('{"type": "FeatureCollection", "features": []}', encoding="utf-8")
    assert city_readiness(cfg_path)["modules"]["greening"]["status"] == "MISSING"


def test_previous_b1_b3_and_aspb_outputs_unchanged():
    card = read_json(REPORTS / "heat_card.json")
    context = read_json(WEB_CITY / "heat_context.json")
    # B-1 El Raval observation card preserved
    assert context["heat_observation"] == card["heat_observation"]
    temps = [row["value"] for row in context["heat_observation"]["rows"]]
    assert temps == [35.5, 31.4, 37.3]
    # ASPB health context preserved
    assert context["health_context"] == card["health_context"]
    assert context["health_context"]["estimate_value"] == 370.0
    assert context["health_context"]["confidence_interval_95"] == [189.0, 533.0]
    # B-3 OSM proxy cooling access preserved
    b3 = read_json(REPORTS / "b3_access_results.json")
    plans = read_json(WEB_CITY / "scenarios" / "heat" / "heat" / "plans.json")
    assert len(b3["plans"]) == len(plans["plans"])
    u4 = plans.get("u4_weighted_comparison")
    for idx, (expected, actual) in enumerate(zip(b3["plans"], plans["plans"])):
        if u4:
            comp = u4["plan_comparisons"][idx]
            assert comp["plan_a_uniform"]["accessible_pop_est"] == pytest.approx(expected["after_accessible_pop_est"])
            assert actual["after"]["accessible_pop_est"] == pytest.approx(comp["plan_b_heat_weighted"]["accessible_pop_est"])
            assert actual["before"]["accessible_pop_est"] == pytest.approx(expected["baseline_accessible_pop_est"])
        else:
            assert actual["after"]["accessible_pop_est"] == pytest.approx(expected["after_accessible_pop_est"])
            assert actual["before"]["accessible_pop_est"] == pytest.approx(expected["baseline_accessible_pop_est"])


def test_ui_uhi_wording_and_all_barcelona_web_files_strict():
    js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    match = re.search(r"async function renderUrbanHeatGrid\(.*?\n\}\n", js, flags=re.S)
    assert match, "renderUrbanHeatGrid fonksiyonu web/app.js içinde bulunamadı"
    block = match.group(0)
    for required in ("Öncelikli inceleme alanı", "LST", "NDVI", "OBSERVED", "SCENARIO", "Planetary Computer"):
        assert required in block, required
    # Remove the filter line and verify rendered UI copy makes no forbidden claims
    rendered = re.sub(r"if\s*\(/sıcaklık düşüşü.*?\)\s*return false;", "", block)
    for forbidden in ("sıcaklık düşüşü", "önlenen ölüm", "dikim noktası"):
        assert forbidden not in rendered.lower(), forbidden
    # Verify Leaflet map is reused via setStyle (no innerHTML wipe breaking Leaflet container)
    assert "uhiGeoLayer.setStyle" in block
    assert "host.innerHTML" not in block
    assert "_resilienceMap.remove()" in block
    assert "num2(s.ndvi_min)" in block and "num2(s.ndvi_max)" in block
    assert "seenLimits" in block
    assert '°C" : "unknown"} · °C' not in block
    assert "gölgeleme/serinleme müdahale adayı" in js
    assert "stepTypeLabel" in js and "stepLabel" in js

    for path in list(WEB_CITY.rglob("*.json")) + list(WEB_CITY.rglob("*.geojson")):
        assert path.stat().st_size <= MAX_BYTES, path.name
        dumps_strict(read_json(path))
