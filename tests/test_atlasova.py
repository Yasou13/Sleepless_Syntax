"""P1 Atlasova SYNTHETIC backbone acceptance tests (URUN_PLANI §3.1-3.4).

Covers:
- Stable shared entity IDs across hazards (bridges, hospitals, water/cooling points)
- A1 Flood + serial 2-segment bottleneck (single repair = 0, pair repair > 0)
- A3 Earthquake + disabled hospital (road to disabled hospital not counted as access)
- A4 Heat + spatial inequality (Eski Merkez vulnerability vs Yeni Yaka park)
- A5 Drought + all 4 alarm states (not_crossed, date_computed, already_exceeded, missing_evidence)
- A7 Zero budget and unmapped off-grid demand cell
- Basis cards ("Neden bu duzey?") present on all variants
"""
from __future__ import annotations

import json
from pathlib import Path

from resilience import atlasova
from resilience.access import calculate_access
from resilience.flood_opt import prepare_flood, restore
from resilience.hazards.earthquake import plan_robust, simulate
from resilience.optimize import plan
from resilience.sources.city import load_city

ROOT = Path(__file__).resolve().parents[1]
ATLASOVA_CFG = ROOT / "configs" / "atlasova.yaml"
ATLASOVA_WEB = ROOT / "web" / "public" / "data" / "atlasova"


def test_atlasova_shared_stable_inventory_and_a7_unmapped():
    city = load_city(ATLASOVA_CFG)
    assert city.city_id == "atlasova"
    assert city.manifest.kind == "SYNTHETIC"
    fac_ids = {f.facility_id for f in city.facilities}
    assert {atlasova.HOSP_MERKEZ, atlasova.HOSP_YENI, atlasova.HOSP_OVA} <= fac_ids
    segs = {d["physical_segment_id"] for *_, d in city.drive.edges(keys=True, data=True)}
    assert {atlasova.SEG_BRIDGE_KUZEY, atlasova.SEG_OVA_YAKLASIM, atlasova.SEG_BRIDGE_GUNEY} <= segs
    # A7: off-grid cell counted as unmapped, never inaccessible
    pop = city.population_summary("drive")
    assert pop["unmapped_pop"] == 30.0
    assert pop["mapped_pop"] + pop["unmapped_pop"] == pop["total_pop"]


def test_atlasova_a1_serial_bottleneck_single_zero_pair_positive():
    city = load_city(ATLASOVA_CFG)
    scs = {s["scenario_id"]: s for s in atlasova.flood_scenarios(city)}
    assert set(scs) == {"atlasova_a1_sel_cok_iyi", "atlasova_a1_sel_orta", "atlasova_a1_sel_cok_kotu"}
    for sc in scs.values():
        bc = sc["basis_card"]
        for k in ("variant_level", "decision_variable", "threshold_method", "real_reference", "synthetic_notice"):
            assert bc.get(k), (sc["scenario_id"], k)

    orta = scs["atlasova_a1_sel_orta"]
    # Single repair of either serial segment gives ZERO gain
    st1 = prepare_flood(city, city.drive, orta["edge_impacts"], 600)
    base_pop = st1.disrupted["accessible_pop_est"]
    restore(st1, atlasova.SEG_BRIDGE_KUZEY)
    assert calculate_access(city, st1.graph, "hospital", 600)["accessible_pop_est"] == base_pop
    st2 = prepare_flood(city, city.drive, orta["edge_impacts"], 600)
    restore(st2, atlasova.SEG_OVA_YAKLASIM)
    assert calculate_access(city, st2.graph, "hospital", 600)["accessible_pop_est"] == base_pop
    # Restoring BOTH together unlocks Nehir Ovasi Kuzey (> 0 gain)
    restore(st2, atlasova.SEG_BRIDGE_KUZEY)
    both = calculate_access(city, st2.graph, "hospital", 600)["accessible_pop_est"]
    assert both > base_pop + 5000

    # Optimizer: budget 0 -> 0 steps (A7), budget 2 -> 0 gain (bridge=3 + approach=1 = 4), budget 4 -> restores the pair
    res0 = plan(city, orta, budget_units=0, threshold_s=600, grouping="segment")
    assert res0["steps"] == [] and res0["spent_units"] == 0
    res2 = plan(city, orta, budget_units=2, threshold_s=600, grouping="segment")
    assert res2["gain_accessible_pop_est"] == 0
    res4 = plan(city, orta, budget_units=4, threshold_s=600, grouping="segment")
    assert res4["gain_accessible_pop_est"] > 5000
    assert set(res4["chosen_ids"]) == {atlasova.SEG_BRIDGE_KUZEY, atlasova.SEG_OVA_YAKLASIM}
    # D2: documented synthetic cost table & neutral IDs
    assert atlasova.SEG_BRIDGE_KUZEY == "ATL-S001"
    assert (ROOT / "data" / "fixtures" / "atlasova" / "inputs" / "intervention_costs.csv").exists()


def test_atlasova_a3_earthquake_disabled_hospital_not_counted():
    city = load_city(ATLASOVA_CFG)
    eqs = {s["id"]: s for s in atlasova.earthquake_scenarios()}
    assert set(eqs) == {"atlasova_a3_deprem_cok_iyi", "atlasova_a3_deprem_orta", "atlasova_a3_deprem_cok_kotu"}

    bad = eqs["atlasova_a3_deprem_cok_kotu"]
    assert atlasova.HOSP_OVA in bad["disabled_facility_ids"]

    # Same epicenter/realizations WITH vs WITHOUT disabled hospital: disabling HOSP_OVA strictly drops access
    sim_disabled = simulate(city, bad, realizations=5, seed=101, debris=True)
    bad_open = {**bad, "disabled_facility_ids": []}
    sim_open = simulate(city, bad_open, realizations=5, seed=101, debris=True)

    res_disabled = plan_robust(city, sim_disabled, budget_units=6, threshold_s=600)
    res_open = plan_robust(city, sim_open, budget_units=6, threshold_s=600)
    assert res_disabled["disabled_facility_ids"] == [atlasova.HOSP_OVA]
    assert res_disabled["disrupted"]["accessible_pop_est"] < res_open["disrupted"]["accessible_pop_est"]
    # D2: A3 cok_kotu disrupted access differs from A1 cok_kotu (15,004) due to Eski Merkez debris closures
    a1_bad = json.loads((ATLASOVA_WEB / "scenarios" / "flood" / "atlasova_a1_sel_cok_kotu" / "plans.json").read_text(encoding="utf-8"))
    a3_bad = json.loads((ATLASOVA_WEB / "scenarios" / "earthquake" / "atlasova_a3_deprem_cok_kotu" / "plans.json").read_text(encoding="utf-8"))
    a1_dis = next(p for p in a1_bad["plans"] if p["threshold_min"] == 10)["disrupted"]["accessible_pop_est"]
    a3_dis = next(p for p in a3_bad["plans"] if p["threshold_min"] == 10)["disrupted"]["accessible_pop_est"]
    assert a3_dis != a1_dis
    assert "senaryo varsayımı" in bad["basis_card"]["threshold_method"].lower()
    # Even with zero road closures, disabling ATL_HOSP_OVA removes it as a valid access target
    st = prepare_flood(city, city.drive, [], 300, disabled_facility_ids=[atlasova.HOSP_OVA])
    assert st.disabled_facility_ids == (atlasova.HOSP_OVA,)
    assert st.disrupted["accessible_pop_est"] < st.before["accessible_pop_est"]


def test_atlasova_a5_drought_all_alarm_states_and_a4_heat_exported():
    fc = json.loads((ATLASOVA_WEB / "scenarios" / "drought" / "drought_water" / "forecast.json").read_text(encoding="utf-8"))
    by_var = {v["variant"]: v for v in fc["variants"]}
    assert by_var["cok_iyi"]["alarm_status"]["status"] == "not_crossed_in_horizon"
    assert by_var["orta"]["alarm_status"]["status"] == "date_computed"
    assert by_var["orta"]["alarm_status"]["month"] is not None
    assert by_var["cok_kotu"]["alarm_status"]["status"] == "already_exceeded"
    assert by_var["seri_eksik"]["alarm_status"]["status"] == "missing_evidence"
    assert "hesaplanamadı" in by_var["seri_eksik"]["alarm_status"]["text"].lower()

    # A4 heat uses cell_vulnerability weighting (not uniform DEGRADED)
    heat = json.loads((ATLASOVA_WEB / "scenarios" / "heat" / "heat" / "plans.json").read_text(encoding="utf-8"))
    assert heat["plans"][0]["weighting"] == "cell_vulnerability"

    # Default cases point to orta
    city_doc = json.loads((ATLASOVA_WEB / "city.json").read_text(encoding="utf-8"))
    assert city_doc["default_cases"]["flood"] == "atlasova_a1_sel_orta"
    assert city_doc["default_cases"]["earthquake"] == "atlasova_a3_deprem_orta"
