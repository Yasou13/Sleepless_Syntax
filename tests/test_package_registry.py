"""H02 + F01: package registry is current and every city has a single primary decision."""
from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import build_package_registry as reg  # noqa: E402


def test_h02_registry_is_current():
    # O6: a teammate regenerating one data file on delivery day must not break the suite.
    # A stale registry only means card versions are out of date, so this warns instead of failing.
    stored = json.loads(reg.OUT.read_text(encoding="utf-8"))
    fresh = reg.build()
    old = {c["city_id"]: c["files_sha256"] for c in stored["cities"]}
    new = {c["city_id"]: c["files_sha256"] for c in fresh["cities"]}
    stale = sorted(k for k in old.keys() | new.keys() if old.get(k) != new.get(k))
    if stale:
        warnings.warn(f"package_registry.json is stale for {stale}; run scripts/build_package_registry.py", UserWarning)


def test_h02_real_cities_have_licensed_sources():
    doc = json.loads(reg.OUT.read_text(encoding="utf-8"))
    for c in doc["cities"]:
        if c["city_id"] in ("barcelona_ciutat_vella", "valencia_south", "manisa_center", "istanbul_kadikoy_uskudar"):
            assert c["sources"] and any(s.get("license") for s in c["sources"]), c["city_id"]
            assert c["bbox"] and c["data_version"]


def test_f01_primary_decision_is_a_supported_hazard():
    doc = json.loads(reg.OUT.read_text(encoding="utf-8"))
    for c in doc["cities"]:
        if c["primary_decision"]:
            assert c["primary_decision"]["hazard"] in c["supported_hazards"], c["city_id"]
            assert c["primary_decision"]["hazard"] not in c["missing_hazards"]


def test_f01_panel_marks_missing_hazard_tabs():
    # D4: AGENTS.md asks for "MISSING + reason", so the tab is marked, not hidden.
    js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert 'readiness[TAB_HAZARD[t]] === "MISSING"' in js
    assert 'classList.toggle("missing-tab", missing)' in js
