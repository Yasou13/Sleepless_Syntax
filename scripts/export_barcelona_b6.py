"""Publish B6 multi-date Landsat 8/9 (Summer 2025) summary and composite layer to web exports.

Additive only: preserves all existing single-date (2025-08-15) official registry exports and
OSM proxy archive intact. All outputs strictly < 5 MB and schema-compliant.
"""

from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from resilience.schema import read_json, write_json
from resilience.sources.manifest import sha256_file

REPORT = ROOT / "reports/barcelona_ciutat_vella"
WEB = ROOT / "web/public/data/barcelona_ciutat_vella"
MAX_BYTES = 5_000_000


def export_b6() -> dict:
    results = read_json(REPORT / "b6_multidate_results.json")
    manifest = read_json(REPORT / "b6_multidate_manifest.json")
    composite = read_json(REPORT / "b6_multidate_composite.geojson")
    city = read_json(WEB / "city.json")

    target = WEB / "scenarios/heat/registry"
    target.mkdir(parents=True, exist_ok=True)

    # 1. Multi-date composite GeoJSON (strictly geojson.schema.json compliant)
    comp_export = dict(composite)
    comp_export["schema_version"] = str(city["schema_version"])
    comp_export["generated_at"] = results["generated_at"]
    comp_export["kind"] = "SCENARIO"
    comp_export["source_kinds"] = sorted(set(results["source_kinds"]))
    comp_export["provenance"] = {
        "source": "b6_multidate_composite.geojson",
        "sha256": sha256_file(REPORT / "b6_multidate_composite.geojson"),
        "scene_count": results["scene_summary"]["eligible_scene_count"],
        "datetime_range": results["datetime_range"],
    }
    comp_path = target / "multidate_composite.geojson"
    write_json(comp_export, comp_path)

    # 2. Compact multi-date stability & summary JSON for web consumption
    summary_doc = {
        "schema_version": str(city["schema_version"]),
        "generated_at": results["generated_at"],
        "city_id": results["city_id"],
        "kind": "SCENARIO",
        "status": results["status"],
        "source_kinds": sorted(set(results["source_kinds"])),
        "provenance": {
            "source": "b6_multidate_results.json",
            "results_sha256": sha256_file(REPORT / "b6_multidate_results.json"),
            "manifest_sha256": sha256_file(REPORT / "b6_multidate_manifest.json"),
            "stac_api_url": manifest["stac_api_url"],
            "collection": manifest["collection"],
            "license": manifest["license"],
        },
        "access_basis": results["access_basis"],
        "capacity_model": results["capacity_model"],
        "datetime_range": results["datetime_range"],
        "preserved_single_date_reference": manifest["preserved_single_date_reference"],
        "scene_summary": results["scene_summary"],
        "composite_summary": results["composite_summary"],
        "persistence_definition": (composite.get("metadata") or {}).get("persistence_definition"),
        "weight_formula": ((composite.get("metadata") or {}).get("composite_weight_metadata") or {}).get("formula"),
        "composite_plans": results["composite_plans"],
        "single_20250815_plans": results["single_20250815_plans"],
        "uniform_plans": results["uniform_plans"],
        "stability": results["stability"],
        "b3_cross_check": results["b3_cross_check"],
        "scene_inventory": manifest["scene_inventory"],
        "limitations": results["limitations"],
    }
    summary_path = target / "multidate_summary.json"
    write_json(summary_doc, summary_path)

    for p in (comp_path, summary_path):
        size = p.stat().st_size
        if size >= MAX_BYTES:
            raise ValueError(f"Web export exceeds 5 MB limit: {p.name} ({size} bytes)")

    # 3. Additive update to city.json (preserving all existing scenarios and files)
    city["multidate_heat_analysis"] = "scenarios/heat/registry/multidate_summary.json"
    city["multidate_heat_layer"] = "scenarios/heat/registry/multidate_composite.geojson"
    city["files"] = sorted(
        set(city.get("files") or [])
        | {
            "scenarios/heat/registry/multidate_summary.json",
            "scenarios/heat/registry/multidate_composite.geojson",
        }
    )

    multidate_source_id = "landsat_c2_l2_multidate_2025_summer"
    existing_sources = [s for s in city.get("sources", []) if s.get("id") != multidate_source_id]
    existing_sources.append(
        {
            "id": multidate_source_id,
            "name": "Landsat 8/9 C2 L2 Çok Tarihli Yaz 2025 Kompoziti (Planetary Computer STAC)",
            "url": f"{manifest['stac_api_url'].rstrip('/')}/collections/{manifest['collection']}",
            "version": f"{results['datetime_range']} ({results['scene_summary']['eligible_scene_count']} uygun sahne)",
            "units": "°C (LST medyan/std/IQR), boyutsuz (NDVI medyan)",
            "resolution": "30 m (Landsat TIRS 100 m -> 30 m), 100 m ortak ızgara",
            "crs": "EPSG:4326 (export); EPSG:25831 (grid)",
            "kind": "OBSERVED",
            "license": manifest["license"],
            "sha256": sha256_file(REPORT / "b6_multidate_composite.geojson"),
            "status": "downloaded",
            "limitations": results["limitations"][:3],
        }
    )
    city["sources"] = existing_sources
    write_json(city, WEB / "city.json")

    return {
        "multidate_composite_bytes": comp_path.stat().st_size,
        "multidate_summary_bytes": summary_path.stat().st_size,
    }


if __name__ == "__main__":
    info = export_b6()
    print(f"B6 web export complete: {info}")
