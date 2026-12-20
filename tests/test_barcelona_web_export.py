"""B-4: actual report export, offline rendering and regression checks."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml
from jsonschema import Draft202012Validator

from resilience.schema import dumps_strict, read_json, write_json
from resilience.sources.manifest import sha256_file
from resilience.web_export import ExportError, MAX_BYTES, export_city


ROOT = Path(__file__).resolve().parents[1]
CITY = "barcelona_ciutat_vella"
CONFIG = ROOT / "configs" / f"{CITY}.yaml"
REPORTS = ROOT / "reports" / CITY
DATA = ROOT / "web/public/data"
GEN = "2026-12-20T00:00:00Z"


def schema(name):
    return Draft202012Validator(read_json(ROOT / "web/schema" / f"{name}.schema.json"))


@pytest.fixture
def context_config(tmp_path):
    """B-4 fallback is still executable when a spatial package is unavailable."""
    cfg = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    cfg["web"]["heat_context_only"] = True
    cfg["core_bbox"] = None
    cfg.pop("core_geometry", None)
    cfg["paths"]["reports_dir"] = str(REPORTS)
    folder = tmp_path / "configs"
    folder.mkdir()
    config = folder / f"{CITY}.yaml"
    config.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    readiness = tmp_path / "reports/readiness"
    readiness.mkdir(parents=True)
    fallback = read_json(ROOT / "reports/readiness" / f"{CITY}.json")
    for module in fallback["modules"].values():
        module.update(status="MISSING", reason="Onaylı AOI yok; şehir paketi eksik.")
    write_json(fallback, readiness / f"{CITY}.json")
    return config


def test_context_export_uses_reports_without_spatial_package(tmp_path, context_config):
    result = export_city(context_config, tmp_path, generated_at=GEN)
    assert result["files"] == ["heat_context.json", "readiness.json"]
    base = tmp_path / CITY
    assert {p.name for p in base.iterdir()} == set(result["files"])
    context = read_json(base / "heat_context.json")
    card = read_json(REPORTS / "heat_card.json")
    status = read_json(REPORTS / "data_status.json")
    schema("heat_context").validate(context)
    assert context["heat_observation"] == card["heat_observation"]
    assert context["health_context"] == card["health_context"]
    assert context["cooling_access"]["city_data_status"] == status["status"]
    assert context["cooling_access"]["status"] == "MISSING"
    failures = context["cooling_access"]["source_failures"]
    assert {s["id"] for s in failures if s["http_status"] == 403} == {
        "bcn_administrative_boundaries", "bcn_climate_refuges"}
    assert context["heat_observation"]["station"]["geometry"] is None
    assert {"OBSERVED", "SCENARIO", "MODEL_ESTIMATE"} <= set(context["source_kinds"])
    assert context["sources"] == card["provenance"] + status["provenance"]
    assert context["provenance"]["reports"]["heat_card"]["sha256"] == sha256_file(REPORTS / "heat_card.json")
    assert context["provenance"]["reports"]["data_status"]["sha256"] == sha256_file(REPORTS / "data_status.json")
    readiness = read_json(base / "readiness.json")
    schema("readiness").validate(readiness)
    assert readiness["modules"]["heat"]["status"] == "MISSING"
    assert readiness["modules"]["heat_observation"]["status"] == "READY"
    assert readiness["modules"]["health_context"]["status"] == "READY"
    index = read_json(tmp_path / "index.json")
    schema("index").validate(index)
    assert index["cities"][0]["context_only"] is True and index["cities"][0]["center"] is None
    for path in tmp_path.rglob("*.json"):
        assert path.stat().st_size <= MAX_BYTES
        dumps_strict(read_json(path))
    before = {p.relative_to(tmp_path): p.read_bytes() for p in tmp_path.rglob("*.json")}
    export_city(context_config, tmp_path, generated_at=GEN)
    assert before == {p.relative_to(tmp_path): p.read_bytes() for p in tmp_path.rglob("*.json")}


def test_existing_city_export_files_are_preserved(tmp_path, context_config):
    cities = ("valencia_south", "manisa_center")
    for city in cities:
        shutil.copytree(DATA / city, tmp_path / city)
    before = {p.relative_to(tmp_path): sha256_file(p) for p in tmp_path.rglob("*") if p.is_file()}
    export_city(context_config, tmp_path, generated_at=GEN)
    assert all(sha256_file(tmp_path / rel) == sha for rel, sha in before.items())
    entries = {c["city_id"]: c for c in read_json(tmp_path / "index.json")["cities"]}
    existing = {c["city_id"]: c for c in read_json(DATA / "index.json")["cities"]}
    assert all(entries[c] == existing[c] for c in cities)


def test_missing_context_report_fails_explicitly(tmp_path):
    cfg = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    cfg["web"]["heat_context_only"] = True
    cfg["paths"]["reports_dir"] = str(tmp_path / "absent")
    local = tmp_path / "config.yaml"
    local.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    with pytest.raises(ExportError, match="heat_card raporu eksik"):
        export_city(local, tmp_path / "out", generated_at=GEN)
    assert not (tmp_path / "out" / CITY).exists()


@pytest.mark.skipif(shutil.which("node") is None, reason="node yok")
def test_context_pages_show_all_three_sections_without_access_metrics(tmp_path, context_config):
    web = tmp_path / "web"
    export_city(context_config, web / "public/data", generated_at=GEN)
    shutil.copyfile(ROOT / "web/app.js", web / "app.js")
    shutil.copyfile(ROOT / "web/shared.js", web / "shared.js")
    run = subprocess.run(["node", str(ROOT / "tests/web_harness.js"), str(web), CITY],
                         capture_output=True, text=True, check=True, encoding="utf-8")
    pages = {row[1]: row for row in json.loads(run.stdout)}
    for page in ("genel", "sicak"):
        html = pages[page][5]
        assert pages[page][2] == "ok"
        assert html.index("Isı gözlemi") < html.index("Serinlemeye erişim") < html.index("Sağlık bağlamı")
        for token in ("35,5 °C", "31,4 °C", "37,3 °C", "referans", "elverişli", "stres",
                      "OBSERVED", "SCENARIO", "MODEL_ESTIMATE", "370 ısıya atfedilebilir ölüm",
                      "189–533", "Mayıs-Eylül 2025", "Barcelona şehir geneli", "mahallelere dağıtılmaz",
                      "önlenen ölüm", "MISSING · hesaplanamadı", "403 Forbidden"):
            assert token in html, token
        assert "class=\"map\"" not in html and "planSection" not in html
        assert "NaN" not in html and "undefined" not in html
    for page in ("sel", "deprem", "kuraklik", "eylem"):
        assert "veri yok" in pages[page][5]
        assert "class=\"map\"" not in pages[page][5]
    assert "ASPB" in pages["kaynaklar"][5] or "aspb.cat" in pages["kaynaklar"][5]
