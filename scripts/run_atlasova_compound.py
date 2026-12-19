"""Run Compound Hazard (Multi-Crisis) Stress Tests for Atlasova (SYNTHETIC reference city).

Only runs on Atlasova (SYNTHETIC). Real cities and web/public/data/index.json are never modified.

Computes simultaneous overlapping crises:
  1. Earthquake (A3 M6.9 debris, 20 realizations) + Extreme Heat (cooling access & capacity overflow)
  2. Flood (A1 Çok kötü) + Extreme Heat (cooling access, flooded cooling centers & capacity overflow)
  3. Flood (A1 Çok kötü) + Defined Hospital Capacity Overflow (pre-repair and post-repair stress)

Exports:
  - web/public/data/atlasova/compound_hazard.json (< 5 MB, kind=SYNTHETIC, source_kinds=[SCENARIO, SYNTHETIC])
  - updates web/public/data/atlasova/city.json additively (never touches index.json)
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Any

from shapely.geometry import Point, shape

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from resilience.atlasova import (
    build_atlasova,
    earthquake_scenarios,
    flood_polygon,
    flood_scenarios,
)
from resilience.hazards.compound_hazard import (
    evaluate_compound_cooling,
    evaluate_compound_earthquake_heat,
    evaluate_compound_flood_hospital,
)
from resilience.schema import read_json, write_json
from resilience.sources.manifest import utc_now

MAX_BYTES = 5_000_000
COOLING_CAP_PER_COST_UNIT = 600.0


def _pick_plan(plans_doc: dict[str, Any], budget: int, threshold_min: int) -> dict[str, Any]:
    return next(
        p
        for p in plans_doc["plans"]
        if int(p["budget_units"]) == int(budget) and int(p["threshold_min"]) == int(threshold_min)
    )


def run_atlasova_compound(
    web_dir: Path = ROOT / "web/public/data/atlasova",
    *,
    eq_realizations: int = 20,
    eq_seed: int = 42,
) -> dict[str, Any]:
    city = build_atlasova()
    city_json_path = web_dir / "city.json"
    city_doc = read_json(city_json_path)

    default_budget = int(city_doc["plan_grid"]["default_budget"])
    default_threshold_min = int(city_doc["plan_grid"]["default_threshold_min"])
    threshold_s = float(default_threshold_min * 60)

    heat_plans = read_json(web_dir / "scenarios/heat/heat/plans.json")
    p_heat = _pick_plan(heat_plans, default_budget, default_threshold_min)
    cooling_cand_caps = {
        f.facility_id: float((f.cost_units or 1.0) * COOLING_CAP_PER_COST_UNIT)
        for f in city.facilities_of("cooling_candidate")
    }
    fac_names = {f.facility_id: (f.name or f.facility_id) for f in city.facilities}

    fl_by_id = {sc["scenario_id"]: sc for sc in flood_scenarios(city)}
    fl_bad = fl_by_id["atlasova_a1_sel_cok_kotu"]
    fl_bad_plans = read_json(web_dir / "scenarios/flood/atlasova_a1_sel_cok_kotu/plans.json")
    p_fl_bad = _pick_plan(fl_bad_plans, default_budget, default_threshold_min)

    eq_by_variant = {sc["variant"]: sc for sc in earthquake_scenarios()}
    eq_bad = eq_by_variant["cok_kotu"]

    # Determine which active heat-plan cooling facilities fall inside the synthetic flood polygon
    fl_poly = shape(flood_polygon()["features"][0]["geometry"])
    active_heat_ids = list(p_heat["chosen_ids"]) + [f.facility_id for f in city.facilities_of("cooling_existing")]
    flooded_cooling_ids = sorted(
        f.facility_id
        for f in city.facilities
        if f.facility_id in set(active_heat_ids) and fl_poly.covers(Point(f.lon, f.lat))
    )

    # (a1) Earthquake (M6.9 debris, 20 realizations) + Extreme Heat (cooling access & capacity)
    eq_heat = evaluate_compound_earthquake_heat(
        city,
        eq_scenario=eq_bad,
        threshold_s=threshold_s,
        added_candidate_ids=p_heat["chosen_ids"],
        candidate_capacities=cooling_cand_caps,
        realizations=eq_realizations,
        seed=eq_seed,
    )

    # (a2) Flood (A1 Çok kötü) + Extreme Heat (road closures + flooded cooling centers)
    fl_heat = evaluate_compound_cooling(
        city,
        threshold_s=threshold_s,
        added_candidate_ids=p_heat["chosen_ids"],
        candidate_capacities=cooling_cand_caps,
        edge_impacts=fl_bad["edge_impacts"],
        disabled_facility_ids=flooded_cooling_ids,
    )
    fl_heat_road_only = evaluate_compound_cooling(
        city,
        threshold_s=threshold_s,
        added_candidate_ids=p_heat["chosen_ids"],
        candidate_capacities=cooling_cand_caps,
        edge_impacts=fl_bad["edge_impacts"],
        disabled_facility_ids=(),
    )

    # (b) Flood (A1 Çok kötü) + Defined Hospital Capacity Overflow (pre- & post-repair)
    fl_hosp = evaluate_compound_flood_hospital(
        city,
        flood_scenario=fl_bad,
        threshold_s=threshold_s,
        repair_segment_ids=p_fl_bad["chosen_ids"],
    )

    scenarios: list[dict[str, Any]] = [
        {
            "scenario_id": "atlasova_compound_eq_heat",
            "group": "road_disruption_plus_heat",
            "title": "Deprem (M6,9 moloz) + Aşırı Sıcak",
            "subtitle": f"Serinleme erişimi ve kapasite yığılması · {default_threshold_min} dk yürüyüş · {eq_realizations} tekrar ortalaması",
            "single_label": "Yalnız Aşırı Sıcak (bütçe 4 planı)",
            "compound_label": "Deprem M6,9 + Aşırı Sıcak",
            "kind": "SCENARIO",
            "source_kinds": ["SCENARIO", "SYNTHETIC"],
            "result": eq_heat,
            "summary_note": (
                "Deprem molozu (dar sokak kapanmaları) yaya ağını parçaladığı için tekil sıcak hava "
                "planında erişilebilir olan nüfusun önemli bölümü serinleme merkezlerine ulaşamaz; "
                "kalan merkezlere erişenlerde yığılma sürer."
            ),
        },
        {
            "scenario_id": "atlasova_compound_flood_heat",
            "group": "road_disruption_plus_heat",
            "title": "Sel (A1 Çok kötü) + Aşırı Sıcak",
            "subtitle": f"Serinleme erişimi ve taşkın alanı tesis kaybı · {default_threshold_min} dk yürüyüş",
            "single_label": "Yalnız Aşırı Sıcak (bütçe 4 planı)",
            "compound_label": "Sel A1 Çok kötü + Aşırı Sıcak",
            "kind": "SCENARIO",
            "source_kinds": ["SCENARIO", "SYNTHETIC"],
            "disabled_facility_names": [fac_names[fid] for fid in flooded_cooling_ids],
            "result": fl_heat,
            "sensitivity_road_only": {
                "label": "Duyarlılık: yalnız yol kesintisi (serinleme merkezleri açık varsayımı)",
                "compound_hazard": fl_heat_road_only["compound_hazard"],
                "compound_penalty": fl_heat_road_only["compound_penalty"],
            },
            "summary_note": (
                "Taşkın yol kesintisi ile birlikte taşkın alanı içindeki serinleme merkezlerinin "
                "senaryo varsayımıyla devre dışı kalması hem aktif serinleme kapasitesini hem de "
                "yaya erişimini belirgin biçimde düşürür."
            ),
        },
        {
            "scenario_id": "atlasova_compound_flood_hospital",
            "group": "flood_plus_hospital_capacity",
            "title": "Sel (A1 Çok kötü) + Hastane Kapasite Aşımı",
            "subtitle": f"Hastane ağı erişimi ve tanımlı kapasite daralması · {default_threshold_min} dk sürüş",
            "single_label": "Yalnız Sel (kapasitesiz ağ modeli)",
            "compound_label": "Sel + Tanımlı Hastane Kapasitesi",
            "kind": "SCENARIO",
            "source_kinds": ["SCENARIO", "SYNTHETIC"],
            "disabled_facility_names": [fac_names[fid] for fid in fl_bad.get("disabled_facility_ids", [])],
            "result": fl_hosp,
            "summary_note": (
                "Yalnız yol erişimine bakan kapasitesiz sel analizi hastane yığılmasını görmez. "
                "Nehir Ovası Sağlık Tesisi devre dışıyken köprüler onarılsa bile (bütçe 4) geri bağlanan "
                "nüfus açık iki hastanede kapasite aşımını katlar."
            ),
        },
    ]

    doc: dict[str, Any] = {
        "schema_version": str(city_doc["schema_version"]),
        "generated_at": utc_now(),
        "city_id": city.city_id,
        "kind": "SYNTHETIC",
        "scenario_kind": "SCENARIO",
        "source_kinds": ["SCENARIO", "SYNTHETIC"],
        "provenance": {
            "generator": "scripts/run_atlasova_compound.py",
            "city_model": "resilience.atlasova.build_atlasova (seed=101, n=20)",
            "engine": "resilience.hazards.compound_hazard (shared v2 calculate_access + facility_utilization)",
        },
        "threshold_min": default_threshold_min,
        "budget_units": default_budget,
        "disclaimer": (
            "SYNTHETIC · SCENARIO: Atlasova gerçek bir şehir değildir. Bileşik afet stres testi, "
            "iki krizin aynı anda çakıştığı 'olursa' senaryolarında erişim kaybı ve tanımlı kapasite "
            "aşımı farkını (compound penalty) yöntem gösterimi için ölçer; gerçek olay tahmini veya "
            "kurtarılan kişi sayısı değildir."
        ),
        "scenarios": scenarios,
        "limitations": [
            "SYNTHETIC · SCENARIO: Tüm nüfus, ağ ve tesis kapasitesi değerleri Atlasova sentetik şehir modelinden gelir; gerçek şehirlere taşınmaz.",
            "Tesis devre dışı kalma kuralları (taşkın alanı içindeki serinleme merkezleri ve Nehir Ovası Sağlık Tesisi) yapısal hasar modeli değil, açık senaryo varsayımıdır.",
            "En yakın tesis ataması (nearest-facility) yapılır; taşan talebin ikinci en yakın tesise ikincil yönlendirilmesi modellenmemiştir.",
            "Deprem + Sıcak bileşik senaryosunda yürüyüş ağına aynı fiziksel segment kapanmaları uygulanır; ısı stresinin yürüme hızını düşürmesi ayrıca varsayılmamıştır.",
        ],
    }

    out_path = web_dir / "compound_hazard.json"
    write_json(doc, out_path)
    if out_path.stat().st_size >= MAX_BYTES:
        raise ValueError(f"Atlasova compound_hazard.json exceeds 5 MB: {out_path.stat().st_size}")

    city_doc["compound_hazard"] = "compound_hazard.json"
    city_doc["files"] = sorted(set(city_doc.get("files") or []) | {"compound_hazard.json"})
    write_json(city_doc, city_json_path)
    return doc


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    doc = run_atlasova_compound()
    for sc in doc["scenarios"]:
        res = sc["result"]
        if sc["group"] == "flood_plus_hospital_capacity":
            s = res["single_hazard_uncapacitated"]
            c = res["compound_hazard"]
            p = res["compound_penalty_vs_single_uncapacitated"]
            rep = res["post_repair_capacity_stress"]
            print(
                f"=== {sc['title']} === single_acc={s['accessible_pop_est']:.0f} "
                f"comp_served={c['served_pop_est']:.0f} comp_ov={c['overflow_pop_est']:.0f} "
                f"penalty_unserved={p['additional_total_unserved_pop_est']:+.0f} | "
                f"post_repair_acc_gain={rep['accessible_gain_pop_est']:+.0f} "
                f"post_repair_ov_surge={rep['overflow_surge_pop_est']:+.0f}"
            )
        else:
            s = res["single_hazard"]
            c = res["compound_hazard"]
            p = res["compound_penalty"]
            print(
                f"=== {sc['title']} === single_acc={s['accessible_pop_est']:.1f} -> comp_acc={c['accessible_pop_est']:.1f} "
                f"(loss={p['additional_access_loss_pop_est']:+.1f}) | "
                f"served={s['served_pop_est']:.1f} -> {c['served_pop_est']:.1f} "
                f"(unserved_delta={p['additional_total_unserved_pop_est']:+.1f})"
            )


if __name__ == "__main__":
    main()
