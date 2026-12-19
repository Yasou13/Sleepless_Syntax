"""Tests for Istanbul 39-district IBB building height/age exposure & earthquake integration."""
from __future__ import annotations

import csv
import json
from pathlib import Path

from resilience.atlasova import build_atlasova, earthquake_scenarios
from resilience.hazards.earthquake import exposure_for_point, load_building_exposure, simulate

ROOT = Path(__file__).resolve().parents[1]
IST_INP = ROOT / "data" / "inputs" / "istanbul"
PILOT_INP = ROOT / "data" / "inputs" / "istanbul_kadikoy_uskudar"


def test_istanbul_ibb_959_neighborhoods_and_39_districts():
    rows = list(csv.DictReader((IST_INP / "ibb_959_mahalle_bina_deprem.csv").open(encoding="utf-8")))
    assert len(rows) == 959
    districts = {r["ilce_adi"] for r in rows}
    assert len(districts) == 39
    # Verify building floor columns and pre-1980 exist and sum cleanly
    assert sum(int(r["kat_5_9"]) for r in rows) > 100_000
    assert sum(int(r["kat_9_19"]) for r in rows) > 10_000

    geo39 = json.loads((IST_INP / "istanbul_39_ilce.geojson").read_text(encoding="utf-8"))
    assert len(geo39["features"]) == 39
    for feat in geo39["features"]:
        p = feat["properties"]
        assert 0.0 <= p["debris_risk_index"] <= 1.0
        assert 0.0 <= p["share_5plus_kat"] <= 1.0
        assert 0.0 <= p["share_pre1980"] <= 1.0


def test_kadikoy_uskudar_54_neighborhoods_building_exposure_lookup():
    exp = load_building_exposure(PILOT_INP / "building_exposure.geojson")
    assert len(exp["geoms"]) == 54
    # Caferağa / Kadıköy center point
    hit = exposure_for_point(exp, 29.027, 40.987)
    assert hit is not None
    assert "KADIK" in hit["ilce_adi"].upper()
    assert 0.0 < hit["share_5plus_kat"] <= 1.0
    assert 0.0 < hit["debris_risk_index"] <= 1.0
    # Outside point returns None
    assert exposure_for_point(exp, 0.0, 0.0) is None


def test_building_exposure_increases_narrow_street_closure_probability(tmp_path):
    city = build_atlasova()
    w, s, e, n = city.manifest.core_bbox
    # Build a synthetic high-risk exposure polygon covering all of Atlasova
    poly_path = tmp_path / "bexp.geojson"
    poly_path.write_text(json.dumps({
        "type": "FeatureCollection",
        "features": [{
            "type": "Feature",
            "properties": {
                "ilce_adi": "SENTETIK", "mahalle_adi": "YUKSEK_KAT_ESKI",
                "share_5plus_kat": 0.85, "share_pre1980": 0.75,
                "severe_damage_ratio": 0.18, "debris_risk_index": 0.84,
            },
            "geometry": {"type": "Polygon", "coordinates": [[[w - 0.1, s - 0.1], [e + 0.1, s - 0.1], [e + 0.1, n + 0.1], [w - 0.1, n + 0.1], [w - 0.1, s - 0.1]]]},
        }],
    }), encoding="utf-8")
    exp = load_building_exposure(poly_path)
    eq = next(x for x in earthquake_scenarios() if x["variant"] == "orta")

    sim_base = simulate(city, eq, realizations=15, seed=42, building_exposure=None)
    sim_bexp = simulate(city, eq, realizations=15, seed=42, building_exposure=exp)

    assert sim_base["building_exposure"] is None
    assert sim_bexp["building_exposure"] is not None
    assert sim_bexp["building_exposure"]["matched_segments"] > 0

    closed_base = sum(len(sc["edge_impacts"]) for sc in sim_base["scenarios"])
    closed_bexp = sum(len(sc["edge_impacts"]) for sc in sim_bexp["scenarios"])
    assert closed_bexp > closed_base


def test_exported_istanbul_kadikoy_uskudar_package_and_evidence():
    base = ROOT / "web" / "public" / "data" / "istanbul_kadikoy_uskudar"
    city = json.loads((base / "city.json").read_text(encoding="utf-8"))
    assert city["city_id"] == "istanbul_kadikoy_uskudar"
    assert city["has_building_exposure"] is True
    assert (base / "layers" / "building_exposure.geojson").exists()
    p_bina = json.loads((base / "scenarios" / "earthquake" / "istanbul_mw75_ibb_bina_kati" / "plans.json").read_text(encoding="utf-8"))
    p_gmpe = json.loads((base / "scenarios" / "earthquake" / "istanbul_mw75_yalniz_gmpe" / "plans.json").read_text(encoding="utf-8"))
    assert p_bina["building_exposure"] is not None
    assert p_bina["building_exposure"]["matched_segments"] > 5000
    assert p_gmpe["building_exposure"] is None
    # With IBB building height/age exposure, Mw 7.5 disruption loss must exceed road/bridge-only GMPE loss
    loss_bina = p_bina["plans"][0]["before"]["accessible_pop_est"] - p_bina["plans"][0]["disrupted"]["accessible_pop_est"]
    loss_gmpe = p_gmpe["plans"][0]["before"]["accessible_pop_est"] - p_gmpe["plans"][0]["disrupted"]["accessible_pop_est"]
    assert loss_bina > loss_gmpe
