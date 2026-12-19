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
    assert "0,0147" in val["evidence"] and "0,0174" in val["evidence"]
    assert "holt_winters_damped daha iyi" in val["badge"]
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
