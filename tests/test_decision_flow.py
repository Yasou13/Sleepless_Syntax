"""C04-C09 + D01/D03: Barcelona decision flow in the panel, run in a DOM stub (no browser)."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")


@pytest.fixture(scope="module")
def flow():
    out = subprocess.run(["node", str(ROOT / "tests" / "web_decision_flow.js"), str(ROOT / "web")],
                         capture_output=True, text=True, timeout=120, check=True)
    return {s["label"]: s for s in json.loads(out.stdout)} | {"_list": json.loads(out.stdout)}


def test_c02_initial_selection_is_registry_population_budget5_threshold5(flow):
    first = flow["_list"][0]
    assert first["selection"].startswith("Seçim: Nüfus hedefi · bütçe 5 birim · 5 dk")
    assert "resmî tesisler" in first["selection"]


def test_c05_kpis_show_baseline_after_gain_and_remaining_gap(flow):
    k = flow["_list"][0]["kpis"]
    for text in ("Başlangıç", "79.641", "Plan sonrası", "81.617", "Ek erişim", "1.976", "Kalan açık", "2.381", "Ağa eşlenmeyen"):
        assert text in k, text


def test_c04_budget_switches_leave_no_stale_points_or_counters(flow):
    seq = flow["_list"]
    assert [s["steps"].count("data-reg-focus") for s in seq[:5]] == [5, 3, 5, 0, 5]
    assert "Bütçe 0" in seq[3]["steps"]
    assert seq[4]["kpis"] == seq[0]["kpis"] and seq[4]["steps"] == seq[0]["steps"]
    assert "budget=0" in seq[3]["url"] and "budget=5" in seq[4]["url"]


def test_c06_objective_change_marks_exactly_one_changed_site(flow):
    heat = flow["heat"]
    assert heat["selection"].startswith("Seçim: Isı hedefi")
    assert heat["steps"].count(">değişir<") == 1
    assert "Konum (lon, lat)" in heat["steps"] and "Birim maliyet" in heat["steps"]
    assert "−23 tahmini kişi · +108,4 ısı puanı · 1 aday değişiyor" in heat["kpis"]


def test_c07_method_comparison_same_threshold_budget_with_limits(flow):
    c = flow["_list"][0]["comparison"]
    assert "Yöntem kıyası · 5 dk · bütçe 5" in c
    assert "Rastgele (10 seed)" in c and "En ucuz önce" in c and "Ek ısı puanı" in c
    assert "veri sınırları" in c


def test_heat_objective_survives_reopening_its_address(flow):
    assert "objective=heat_weighted" in flow["heat"]["url"]
    assert flow["reopened heat URL"]["kpis"] == flow["heat"]["kpis"]


def test_c08_print_summary_distinguishes_export_date_and_input_dates(flow):
    pr = flow["_list"][0]["print"]
    assert pr.count("☐ saat") == 5
    assert "Plan üretim tarihi 2026-12-19" in pr and "Landsat 2025-08-15" in pr
    assert "WorldPop 2025" in pr and "kalan açık" in pr and "Ek erişim" in pr


def test_c09_links_to_method_and_sources_keep_selection():
    js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert 'href="yontem.html">Yöntem</a>' in js and 'href="#kaynaklar">Veri kaynakları' in js


def test_k1_failed_city_load_does_not_relabel_previous_result(flow):
    r = flow["failed_load"]
    assert r["select"] == r["cityId"] == "barcelona_ciutat_vella"
    assert "okunamadı" in r["banner"]
    assert r["cached"] is False  # the failed request is not cached, so a retry can succeed
