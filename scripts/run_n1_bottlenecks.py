"""Run N-1 Critical Bottleneck (Single-Point-of-Failure) Analysis for Istanbul and Manisa.

Uses ONLY existing verified exported road/bridge networks, hospitals, and population grids
already in the repository (zero external downloads).

Exports:
  - web/public/data/istanbul_kadikoy_uskudar/bottleneck_n1.json (< 5 MB, kind=SCENARIO)
  - web/public/data/manisa_center/bottleneck_n1.json (< 5 MB, kind=SCENARIO)
  - updates only Istanbul and Manisa city.json additively (never touches Barcelona, Atlasova, or index.json)
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from resilience.hazards.bottleneck_n1 import (
    N1_DISCLAIMER,
    build_exported_major_network,
    evaluate_n1_bottlenecks,
)
from resilience.schema import read_json, write_json
from resilience.sources.manifest import utc_now

MAX_BYTES = 5_000_000

TARGET_CITIES: tuple[dict[str, str], ...] = (
    {"city_id": "istanbul_kadikoy_uskudar", "metric_crs": "EPSG:32635"},
    {"city_id": "manisa_center", "metric_crs": "EPSG:32635"},
)


def run_city_n1(
    city_id: str,
    *,
    metric_crs: str,
    web_root: Path = ROOT / "web/public/data",
    top_n: int = 5,
) -> dict[str, Any]:
    city_dir = web_root / city_id
    city_json_path = city_dir / "city.json"
    city_doc = read_json(city_json_path)

    threshold_min = int(city_doc["plan_grid"]["default_threshold_min"])
    threshold_s = float(threshold_min * 60)

    city, seg_meta = build_exported_major_network(city_dir, metric_crs=metric_crs)
    result = evaluate_n1_bottlenecks(city, seg_meta, threshold_s=threshold_s, top_n=top_n)

    doc: dict[str, Any] = {
        "schema_version": str(city_doc["schema_version"]),
        "generated_at": utc_now(),
        "city_id": city_id,
        "city_name": str(city_doc.get("name") or city_id),
        "kind": "SCENARIO",
        "source_kinds": ["MODEL_ESTIMATE", "OBSERVED", "SCENARIO"],
        "provenance": {
            "generator": "scripts/run_n1_bottlenecks.py",
            "engine": "resilience.hazards.bottleneck_n1 (shared v2 calculate_access + exact N-1 tree scan)",
            "inputs": [
                f"web/public/data/{city_id}/layers/roads_major.geojson",
                f"web/public/data/{city_id}/layers/facilities.geojson",
                f"web/public/data/{city_id}/layers/population_grid.geojson",
            ],
        },
        "disclaimer": N1_DISCLAIMER,
        **result,
        "limitations": [
            N1_DISCLAIMER,
            "Analiz, mevcut repo içindeki dışa aktarılmış ana yol/köprü ağı (roads_major.geojson) ve ızgara nüfus katmanı (population_grid.geojson) üzerinde çalıştırılır; tali mahalle sokakları alternatif rota olarak bu katmanda yer almaz.",
            "Aynı isimli uzun bir koridorda art arda sıralanan kenarlar tekil darboğaz olarak gruplanır (en yüksek etkiyi veren kesim seçilir); böylece ilk 5 liste 5 ayrı kritik bağlantıyı gösterir.",
            "Hastane kapasiteleri bilinmediği için erişim kapasitesiz (uncapacitated) hesaplanır.",
        ],
    }

    out_path = city_dir / "bottleneck_n1.json"
    write_json(doc, out_path)
    if out_path.stat().st_size >= MAX_BYTES:
        raise ValueError(f"{city_id} bottleneck_n1.json exceeds 5 MB: {out_path.stat().st_size}")

    city_doc["bottleneck_n1"] = "bottleneck_n1.json"
    city_doc["files"] = sorted(set(city_doc.get("files") or []) | {"bottleneck_n1.json"})
    write_json(city_doc, city_json_path)
    return doc


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    for spec in TARGET_CITIES:
        doc = run_city_n1(spec["city_id"], metric_crs=spec["metric_crs"])
        print(
            f"=== {doc['city_name']} ({doc['city_id']}) | threshold={doc['threshold_min']:.0f}m | "
            f"evaluated={doc['evaluated_segment_count']} segs ==="
        )
        for item in doc["top_bottlenecks"]:
            print(
                f"  #{item['rank']} {item['name']} ({item['highway']}, bridge={item['is_bridge']}) | "
                f"lost={item['lost_access_pop_est']:.0f} ({item['lost_access_pct']:.2f}%) | "
                f"nodes={item['affected_node_count']} | detour_pmin={item['total_delay_person_min']:.1f} | "
                f"mean_delay_s={item['mean_detour_delay_s']}"
            )


if __name__ == "__main__":
    main()
