"""Run defined-capacity and bottleneck analysis for Atlasova (SYNTHETIC reference city).

Only runs on Atlasova (SYNTHETIC), where every facility capacity is explicitly defined in
the synthetic city model. Real cities without verified facility capacities remain untouched.

Exports:
- web/public/data/atlasova/capacity_analysis.json (< 5 MB, kind=SYNTHETIC)
- updates web/public/data/atlasova/city.json additively (never touches index.json)
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from resilience.atlasova import build_atlasova
from resilience.hazards.capacity_sensitivity import (
    compare_defined_baseline_vs_plan,
    evaluate_defined_capacities,
)
from resilience.schema import SCHEMA_VERSION, read_json, write_json
from resilience.sources.manifest import utc_now

MAX_BYTES = 5_000_000

# Explicit synthetic candidate capacities for Atlasova (SYNTHETIC):
# Standard 1-unit cooling buildings: 600 people; large 2-unit halls: 1,200 people.
# Standard 1-unit water points: 800 people; 2-unit depot-backed points: 1,600 people.
COOLING_CAP_PER_COST_UNIT = 600.0
WATER_CAP_PER_COST_UNIT = 800.0


def _pick_plan(plans_doc: dict[str, Any], budget: int, threshold_min: int) -> dict[str, Any]:
    return next(
        p
        for p in plans_doc["plans"]
        if int(p["budget_units"]) == int(budget) and int(p["threshold_min"]) == int(threshold_min)
    )


def run_atlasova_capacity(
    web_dir: Path = ROOT / "web/public/data/atlasova",
) -> dict[str, Any]:
    city = build_atlasova()
    city_json_path = web_dir / "city.json"
    city_doc = read_json(city_json_path)

    default_budget = int(city_doc["plan_grid"]["default_budget"])
    default_threshold_min = int(city_doc["plan_grid"]["default_threshold_min"])
    threshold_s = float(default_threshold_min * 60)

    heat_plans = read_json(web_dir / "scenarios/heat/heat/plans.json")
    drought_plans = read_json(web_dir / "scenarios/drought/drought_water/plans.json")
    p_heat = _pick_plan(heat_plans, default_budget, default_threshold_min)
    p_drought = _pick_plan(drought_plans, default_budget, default_threshold_min)

    cooling_cand_caps = {
        f.facility_id: float((f.cost_units or 1.0) * COOLING_CAP_PER_COST_UNIT)
        for f in city.facilities_of("cooling_candidate")
    }
    water_cand_caps = {
        f.facility_id: float((f.cost_units or 1.0) * WATER_CAP_PER_COST_UNIT)
        for f in city.facilities_of("water_point_candidate")
    }
    fac_names = {f.facility_id: (f.name or f.facility_id) for f in city.facilities}

    # 1. Cooling (heat) capacity analysis
    heat_base = evaluate_defined_capacities(
        city, service_type="cooling", threshold_s=threshold_s, added_candidate_ids=()
    )
    heat_plan = evaluate_defined_capacities(
        city,
        service_type="cooling",
        threshold_s=threshold_s,
        added_candidate_ids=p_heat["chosen_ids"],
        candidate_capacities=cooling_cand_caps,
    )

    # 2. Water (drought) capacity analysis
    water_base = evaluate_defined_capacities(
        city, service_type="water", threshold_s=threshold_s, added_candidate_ids=()
    )
    water_plan = evaluate_defined_capacities(
        city,
        service_type="water",
        threshold_s=threshold_s,
        added_candidate_ids=p_drought["chosen_ids"],
        candidate_capacities=water_cand_caps,
    )

    # 3. Hospital (baseline drive network) capacity analysis
    hosp_base = evaluate_defined_capacities(
        city, service_type="hospital", threshold_s=threshold_s, added_candidate_ids=()
    )

    doc: dict[str, Any] = {
        "schema_version": str(city_doc["schema_version"]),
        "generated_at": utc_now(),
        "city_id": city.city_id,
        "kind": "SYNTHETIC",
        "source_kinds": ["SYNTHETIC"],
        "provenance": {
            "generator": "scripts/run_atlasova_capacity.py",
            "city_model": "resilience.atlasova.build_atlasova (seed=101, n=20)",
            "assignment_model": "nearest_facility_within_threshold_reverse_dijkstra_equal_colocated_split",
        },
        "threshold_min": default_threshold_min,
        "budget_units": default_budget,
        "capacity_definition_note": (
            "SYNTHETIC (Atlasova): Mevcut tesis kapasiteleri Atlasova sentetik şehir modelinde "
            "doğrudan tanımlıdır (hastaneler 4.000/5.000/2.500; serinleme 800/600; su 1.200). "
            "Aday tesis kapasiteleri maliyet birimiyle orantılı sentetik katalog değerleridir "
            "(serinleme 600 kişi/birim, su 800 kişi/birim). Gerçek şehirlerde bilinmeyen kapasiteler uydurulmaz."
        ),
        "services": {
            "heat": {
                "service_type": "cooling",
                "label": f"Sıcak hava · Serinleme merkezleri ({default_threshold_min} dk yürüyüş, bütçe {default_budget})",
                "chosen_ids": list(p_heat["chosen_ids"]),
                "chosen_names": [fac_names[cid] for cid in p_heat["chosen_ids"]],
                "baseline": heat_base,
                "plan": heat_plan,
                "comparison_vs_baseline": compare_defined_baseline_vs_plan(heat_base, heat_plan),
            },
            "drought": {
                "service_type": "water",
                "label": f"Kuraklık · Su dağıtım noktaları ({default_threshold_min} dk yürüyüş, bütçe {default_budget})",
                "chosen_ids": list(p_drought["chosen_ids"]),
                "chosen_names": [fac_names[cid] for cid in p_drought["chosen_ids"]],
                "baseline": water_base,
                "plan": water_plan,
                "comparison_vs_baseline": compare_defined_baseline_vs_plan(water_base, water_plan),
            },
            "hospital": {
                "service_type": "hospital",
                "label": f"Hastane ağı · başlangıç yük dağılımı ({default_threshold_min} dk sürüş)",
                "baseline": hosp_base,
            },
        },
        "limitations": [
            "SYNTHETIC: Atlasova gerçek bir şehir değildir; kapasite ve nüfus değerleri yöntem gösterimi için sentetik olarak üretilmiştir.",
            "En yakın tesis ataması (nearest-facility) yapılır; dolan tesisten taşan nüfusun ikinci en yakın tesise ikincil yönlendirilmesi modellenmemiştir.",
            "Optimizasyon motoru kapasitesiz kapsama (uncapacitated) ile seçim yapar; bu modül seçilen planın tanımlı kapasiteler altındaki yığılma ve darboğaz etkisini raporlar.",
        ],
    }

    out_path = web_dir / "capacity_analysis.json"
    write_json(doc, out_path)
    if out_path.stat().st_size >= MAX_BYTES:
        raise ValueError(f"Atlasova capacity export exceeds 5 MB: {out_path.stat().st_size}")

    city_doc["capacity_analysis"] = "capacity_analysis.json"
    city_doc["files"] = sorted(set(city_doc.get("files") or []) | {"capacity_analysis.json"})
    write_json(city_doc, city_json_path)
    return doc


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    doc = run_atlasova_capacity()
    for key in ("heat", "drought"):
        svc = doc["services"][key]
        print(f"=== {svc['label']} ===")
        for row in svc["comparison_vs_baseline"]:
            print(
                f"  {row['label']:26s} | base_served={row['baseline_served_pop_est']:7.0f} "
                f"base_ov={row['baseline_overflow_pop_est']:7.0f} | plan_served={row['plan_served_pop_est']:7.0f} "
                f"gain={row['served_gain_pop_est']:+6.0f} ov_red={row['overflow_reduction_pop_est']:+6.0f}"
            )
    h100 = next(s for s in doc["services"]["hospital"]["baseline"]["scales"] if s["scale_multiplier"] == 1.0)
    print(f"=== Hospital %100 defined === served={h100['served_pop_est']:.0f}, overflow={h100['overflow_pop_est']:.0f}, overloaded={h100['overloaded_facility_count']}/3")


if __name__ == "__main__":
    main()
