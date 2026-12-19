"""B6 — Multi-date Landsat 8/9 (Summer 2025) composite & optimization stability tests."""

from __future__ import annotations

import math
from pathlib import Path

from jsonschema import Draft202012Validator
import numpy as np
import pytest
from rasterio.transform import from_origin
from shapely.geometry import box

from resilience.hazards.multidate_heat import (
    analyze_multidate_stability,
    build_multidate_composite_grid,
    jaccard_similarity,
)
from resilience.schema import SOURCE_KINDS, read_json
from resilience.sources.manifest import sha256_file
from resilience.sources.urban_heat_grid import RasterBand, build_urban_heat_grid, validate_urban_heat_grid

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports/barcelona_ciutat_vella"
INPUTS = ROOT / "data/inputs/barcelona_ciutat_vella"
WEB_BCN = ROOT / "web/public/data/barcelona_ciutat_vella"


def _synthetic_scene_grid(scene_id: str, scene_date: str, lst_arr: np.ndarray, ndvi_arr: np.ndarray) -> dict:
    # Small 300 m x 300 m AOI in EPSG:25831 projected back to EPSG:4326
    from resilience.geo.preprocess import to_lonlat

    aoi_m = box(431000.0, 4581000.0, 431300.0, 4581300.0)
    aoi_4326 = to_lonlat(aoi_m, "EPSG:25831")
    transform = from_origin(431000.0, 4581300.0, 100.0, 100.0)
    lst_band = RasterBand(np.ma.masked_invalid(lst_arr), transform, "EPSG:25831")
    ndvi_band = RasterBand(np.ma.masked_invalid(ndvi_arr), transform, "EPSG:25831")
    doc = build_urban_heat_grid(
        lst_band,
        ndvi_band,
        aoi_4326,
        metric_crs="EPSG:25831",
        cell_size_m=100.0,
        min_valid_fraction=0.7,
        metadata={
            "scene_id": scene_id,
            "scene_date": scene_date,
            "sensor": "SYNTHETIC_TEST_SENSOR",
            "resolution": "100 m",
            "cloud_fraction": 0.05,
        },
        synthetic=True,
    )
    return {
        "scene_id": scene_id,
        "scene_date": scene_date,
        "platform": "synthetic",
        "cloud_cover_pct": 5.0,
        "grid_doc": doc,
    }


def test_synthetic_multidate_composite_median_variability_and_persistence():
    # 3x3 grid across 4 synthetic dates; cell (0,0) is persistently hot + low NDVI
    base_lst = np.array(
        [
            [45.0, 36.0, 34.0],
            [35.0, 34.0, 33.0],
            [33.0, 32.0, 31.0],
        ],
        dtype=float,
    )
    base_ndvi = np.array(
        [
            [0.05, 0.25, 0.30],
            [0.25, 0.30, 0.35],
            [0.35, 0.40, 0.45],
        ],
        dtype=float,
    )
    scenes = []
    for i, delta in enumerate((-2.0, 0.0, 2.0, 4.0)):
        lst = base_lst + delta
        if i == 0:
            # Mask one cell in one scene to verify valid_scene_count = 3
            lst = lst.copy()
            lst[2, 2] = np.nan
        scenes.append(_synthetic_scene_grid(f"SYN_{i}", f"2025-07-0{i + 1}T10:30:00Z", lst, base_ndvi))

    comp = build_multidate_composite_grid(
        scenes,
        min_valid_scenes=3,
        high_priority_weight=1.5,
        persistence_ratio_threshold=0.75,
        synthetic=True,
    )
    validate_urban_heat_grid(comp)
    assert comp["kind"] == "SYNTHETIC"
    assert comp["metadata"]["total_scene_count"] == 4
    feats = {f["properties"]["cell_id"]: f["properties"] for f in comp["features"]}
    assert len(feats) == 9

    # Persistently hot cell has median of [43, 45, 47, 49] = 46.0, IQR = 4.0
    hot_cells = [p for p in feats.values() if p["persistent_heat_island"] is True]
    assert len(hot_cells) >= 1
    hottest = max(feats.values(), key=lambda p: p["lst_median_c"])
    assert math.isclose(hottest["lst_median_c"], 46.0, abs_tol=1e-6)
    assert math.isclose(hottest["lst_iqr_c"], 3.0, abs_tol=1e-6)
    assert hottest["valid_scene_count"] == 4
    assert hottest["persistent_heat_island"] is True
    assert math.isclose(hottest["high_priority_persistence_ratio"], 1.0, abs_tol=1e-6)

    # Masked-once cell still passes min_valid_scenes=3 with valid_scene_count=3
    masked_once = min(feats.values(), key=lambda p: p["valid_scene_count"])
    assert masked_once["valid_scene_count"] == 3
    assert masked_once["lst_c"] is not None


def test_jaccard_and_stability_metrics():
    assert jaccard_similarity(["a", "b"], ["a", "b"]) == 1.0
    assert jaccard_similarity(["a", "b"], ["b", "c"]) == pytest.approx(1 / 3)
    assert jaccard_similarity([], []) == 1.0

    scene_plans = [
        {
            "scene_id": "S1",
            "scene_date": "2025-07-01T10:30:00Z",
            "threshold_min": 5,
            "budget_units": 3,
            "chosen_ids": ["c1", "c2", "c3"],
            "gain_pop_est": 100.0,
            "composite_ref_heat_gain_units": 150.0,
            "single_ref_heat_gain_units": 148.0,
        },
        {
            "scene_id": "S2",
            "scene_date": "2025-07-10T10:30:00Z",
            "threshold_min": 5,
            "budget_units": 3,
            "chosen_ids": ["c1", "c2", "c4"],
            "gain_pop_est": 98.0,
            "composite_ref_heat_gain_units": 147.0,
            "single_ref_heat_gain_units": 146.0,
        },
        {
            "scene_id": "S3",
            "scene_date": "2025-07-20T10:30:00Z",
            "threshold_min": 5,
            "budget_units": 3,
            "chosen_ids": ["c1", "c2", "c3"],
            "gain_pop_est": 100.0,
            "composite_ref_heat_gain_units": 150.0,
            "single_ref_heat_gain_units": 148.0,
        },
    ]
    comp = {(5, 3): scene_plans[0]}
    sref = {(5, 3): scene_plans[1]}
    stab = analyze_multidate_stability(scene_plans, comp, sref, candidate_names={"c1": "Square 1"})
    assert stab["settings_analyzed"] == 1
    row = stab["by_setting"][0]
    assert row["scene_count"] == 3
    assert row["core_consistent_candidates"] == ["c1", "c2"]
    assert row["composite_vs_single_20250815"]["jaccard"] == pytest.approx(0.5)
    assert row["vs_composite"]["exact_match_count"] == 2


def test_barcelona_b6_manifest_outputs_and_preservation():
    manifest_path = REPORTS / "b6_multidate_manifest.json"
    results_path = REPORTS / "b6_multidate_results.json"
    comp_report_path = REPORTS / "b6_multidate_composite.geojson"
    comp_input_path = INPUTS / "urban_heat_grid_multidate_2025.geojson"
    assert manifest_path.is_file(), "b6_multidate_manifest.json eksik"
    assert results_path.is_file(), "b6_multidate_results.json eksik"
    assert comp_report_path.is_file(), "b6_multidate_composite.geojson eksik"
    assert comp_input_path.is_file(), "urban_heat_grid_multidate_2025.geojson eksik"

    manifest = read_json(manifest_path)
    results = read_json(results_path)
    comp_doc = read_json(comp_report_path)

    # Validate U-1 contract on multi-date composite
    validate_urban_heat_grid(comp_doc)
    assert len(comp_doc["features"]) == 547
    assert comp_doc["kind"] == "SCENARIO"

    # Preserved single-date 2025-08-15 grid untouched (accept LF/CRLF checkout equivalence)
    single_ref = manifest["preserved_single_date_reference"]
    single_path = ROOT / single_ref["file"]
    assert single_path.is_file()
    raw = single_path.read_bytes()
    lf = raw.replace(b"\r\n", b"\n")
    crlf = lf.replace(b"\n", b"\r\n")
    import hashlib
    assert single_ref["sha256"] in {
        sha256_file(single_path),
        hashlib.sha256(lf).hexdigest(),
        hashlib.sha256(crlf).hexdigest(),
    }

    # Every included scene has provenance, license, date, cloud %, valid ratio, and SHA-256
    included = [s for s in manifest["scene_inventory"] if s["included_in_composite"]]
    assert len(included) >= 5
    for s in included:
        assert s["kind"] in SOURCE_KINDS
        assert s["url"] and s["license"] and s["scene_date"] and s["platform"]
        assert s["cloud_cover_pct"] is not None and s["cloud_cover_pct"] < 20.0
        assert s["aoi_valid_cell_fraction"] >= manifest["min_aoi_valid_cell_fraction"]
        assert s["grid_sha256"] and len(s["grid_sha256"]) == 64

    # All recorded output SHA-256 hashes and < 5 MB limits hold
    for out in manifest["outputs"]:
        p = ROOT / out["file"]
        assert p.is_file()
        assert p.stat().st_size < 5_000_000
        assert sha256_file(p) == out["sha256"]

    # B3 cross-check: 2025-08-15 single-date reference reproduces B3 exactly
    assert results["b3_cross_check"]
    for chk in results["b3_cross_check"]:
        assert chk["exact_match_single_ref"] is True, f"B3 single-ref mismatch: {chk}"
        assert chk["exact_match_b6_scene"] is True, f"B3 2025-08-15 scene mismatch: {chk}"

    # Stability metrics well-formed
    stab = results["stability"]["by_setting"]
    assert len(stab) == 5
    for row in stab:
        assert 0.0 <= row["pairwise_jaccard"]["mean"] <= 1.0
        assert 0.0 <= row["composite_vs_single_20250815"]["jaccard"] <= 1.0
        assert row["scene_count"] == len(included)


def test_barcelona_b6_web_exports_and_schema():
    reg_dir = WEB_BCN / "scenarios/heat/registry"
    summary_path = reg_dir / "multidate_summary.json"
    comp_path = reg_dir / "multidate_composite.geojson"
    assert summary_path.is_file()
    assert comp_path.is_file()
    assert summary_path.stat().st_size < 5_000_000
    assert comp_path.stat().st_size < 5_000_000

    geojson_schema = read_json(ROOT / "web/schema/geojson.schema.json")
    Draft202012Validator(geojson_schema).validate(read_json(comp_path))

    city = read_json(WEB_BCN / "city.json")
    city_schema = read_json(ROOT / "web/schema/city.schema.json")
    Draft202012Validator(city_schema).validate(city)
    assert city["multidate_heat_analysis"] == "scenarios/heat/registry/multidate_summary.json"
    assert city["multidate_heat_layer"] == "scenarios/heat/registry/multidate_composite.geojson"
    assert "scenarios/heat/registry/multidate_summary.json" in city["files"]
    assert "scenarios/heat/registry/multidate_composite.geojson" in city["files"]

    # Legacy OSM proxy archive and single-date official registry remain intact
    assert read_json(WEB_BCN / "scenarios/heat/heat/plans.json")["access_basis"] == "osm_proxy"
    assert read_json(reg_dir / "plans.json")["access_basis"] == "official_registry"
