"""U-4 synthetic and regression tests for population-free LST/NDVI heat-weighted cooling access."""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path

import networkx as nx
import pytest
import yaml
from shapely.geometry import box, mapping

from resilience.hazards.heat_weighting import (
    UI_SUMMARY_TEXT,
    WEIGHTED_METRIC_LABEL,
    compute_heat_cell_weights,
    map_demand_to_heat_weights,
)
from resilience.hazards.osm_proxy_access import (
    run_proxy_access,
    run_weighted_proxy_comparison,
)
from resilience.readiness import city_readiness
from resilience.schema import CityBundle, DemandCell, Facility, Manifest, dumps_strict, read_json
from resilience.sources.urban_heat_grid import GRID_FORMAT
from resilience.web_export import MAX_BYTES

ROOT = Path(__file__).resolve().parents[1]


def _make_grid_doc(cells: list[tuple[str, tuple[float, float, float, float], float | None, float | None, float | None]]):
    feats = []
    for cid, bounds, lst_c, ndvi, pop in cells:
        feats.append({
            "type": "Feature",
            "properties": {
                "cell_id": cid,
                "lst_c": lst_c,
                "ndvi": ndvi,
                "population": pop,
                "priority_score": 999.0 if pop else None,  # intentionally huge to verify it is NEVER used
                "rank": 1 if pop else None,
                "valid_fraction": 1.0 if lst_c is not None and ndvi is not None else 0.0,
                "flags": [],
                "kind": "SYNTHETIC",
                "priority_kind": "SCENARIO",
                "source_kinds": ["SYNTHETIC"],
            },
            "geometry": mapping(box(*bounds)),
        })
    return {
        "type": "FeatureCollection",
        "schema_version": "2",
        "generated_at": "2025-08-15T00:00:00Z",
        "kind": "SYNTHETIC",
        "source_kinds": ["SYNTHETIC"],
        "metadata": {
            "format": GRID_FORMAT,
            "scene_id": "SYNTHETIC_SCENE",
            "scene_date": "2025-08-15T10:30:00Z",
            "sensor": "SYNTHETIC",
            "resolution": "30 m",
            "cloud_fraction": 0.0,
            "crs": "EPSG:4326",
            "metric_crs": "EPSG:25831",
            "cell_size_m": 100.0,
            "min_valid_fraction": 0.7,
        },
        "features": feats,
    }


def _make_two_zone_city():
    """Small synthetic walk graph with two disconnected demand zones:
    - Zone 1 (west, lon 0.005): COOL & MORE CROWDED (pop = 120), candidate C_COOL
    - Zone 2 (east, lon 0.025): HOT / LOW NDVI & LESS CROWDED (pop = 100), candidate C_HOT
    - Existing facility at node '0' (far away, covers 0 demand at 5 min)
    """
    walk = nx.MultiDiGraph(kind="SYNTHETIC")
    walk.add_node("0", x=0.050, y=0.050)
    walk.add_node("W", x=0.005, y=0.005)
    walk.add_node("E", x=0.025, y=0.005)
    walk.add_edge("W", "E", key="0", travel_time_s=900.0, length_m=2000.0, physical_segment_id="WE")
    walk.add_edge("E", "W", key="0", travel_time_s=900.0, length_m=2000.0, physical_segment_id="WE")
    drive = nx.MultiDiGraph(kind="SYNTHETIC")

    cells = [
        DemandCell("D_COOL", 120.0, 0.005, 0.005, True, None, "W", {"drive": "unmapped", "walk": "snapped"}),
        DemandCell("D_HOT", 100.0, 0.025, 0.005, True, None, "E", {"drive": "unmapped", "walk": "snapped"}),
    ]
    facilities = [
        Facility("EX0", "cooling_existing", 0.050, 0.050, None, "0", "assumed", None, None, "SYNTHETIC", "Existing"),
        Facility("C_COOL", "cooling_candidate", 0.005, 0.005, None, "W", "unknown", None, 1.0, "SYNTHETIC", "Cool Plaza"),
        Facility("C_HOT", "cooling_candidate", 0.025, 0.005, None, "E", "unknown", None, 1.0, "SYNTHETIC", "Hot Plaza"),
    ]
    core = {"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {}, "geometry": mapping(box(0, 0, 0.04, 0.02))}]}
    manifest = Manifest("2", "synthetic_u4", [0.0, 0.0, 0.04, 0.02], "EPSG:4326", 2025, [], kind="SYNTHETIC")
    return CityBundle(manifest, drive, walk, cells, facilities, core)


def test_weight_formula_clip_bounds_and_no_population_double_counting():
    grid_a = _make_grid_doc([
        ("g_cool", (0.0, 0.0, 0.01, 0.01), 30.0, 0.6, 5000.0),
        ("g_hot", (0.02, 0.0, 0.03, 0.01), 44.0, 0.05, 10.0),
        ("g_masked", (0.03, 0.0, 0.04, 0.01), None, 0.2, 100.0),
    ])
    w_a, meta_a = compute_heat_cell_weights(grid_a, a_lst=0.5, b_ndvi=0.5, w_min=1.0, w_max=2.0)
    # Two valid symmetric cells -> z = -1 and +1:
    # cool: 1 + 0.5*(-1) + 0.5*(-1) = 0.0 -> clipped to w_min = 1.0
    # hot:  1 + 0.5*(+1) + 0.5*(+1) = 2.0 -> clipped to w_max = 2.0
    assert w_a["g_cool"]["weight"] == pytest.approx(1.0)
    assert w_a["g_hot"]["weight"] == pytest.approx(2.0)
    assert w_a["g_masked"]["weight"] == pytest.approx(1.0)
    assert w_a["g_masked"]["flagged"] is True
    assert w_a["g_masked"]["flag"] == "heat_grid_masked_or_null"
    assert meta_a["population_excluded_from_weight"] is True
    assert meta_a["params_label"] == "varsayımsal"

    # Mutate grid population & priority_score massively -> weights must be IDENTICAL (no double-counting!)
    grid_b = deepcopy(grid_a)
    for f in grid_b["features"]:
        f["properties"]["population"] = 1e6
        f["properties"]["priority_score"] = -12345.0
    w_b, _ = compute_heat_cell_weights(grid_b, a_lst=0.5, b_ndvi=0.5, w_min=1.0, w_max=2.0)
    assert {k: v["weight"] for k, v in w_a.items()} == {k: v["weight"] for k, v in w_b.items()}


def test_demand_cell_mapping_flags_and_population_conservation():
    city = _make_two_zone_city()
    # Add an unmatched demand cell outside the heat grid
    city.demand.append(DemandCell("D_OUT", 50.0, 0.039, 0.019, True, None, "W", {"drive": "unmapped", "walk": "snapped"}))
    grid = _make_grid_doc([
        ("g_cool", (0.0, 0.0, 0.01, 0.01), 30.0, 0.6, 100.0),
        ("g_hot", (0.02, 0.0, 0.03, 0.01), 44.0, 0.05, 100.0),
    ])
    res = map_demand_to_heat_weights(city, grid, a_lst=0.5, b_ndvi=0.5, w_min=1.0, w_max=2.0)
    by_id = {r["cell_id"]: r["weight"] for r in res["demand_weights"]}
    assert by_id == {"D_COOL": 1.0, "D_HOT": 2.0, "D_OUT": 1.0}
    meta = res["metadata"]
    assert meta["core_total_pop"] == pytest.approx(270.0)
    assert meta["weighted_total_pop_est"] == pytest.approx(120.0 * 1.0 + 100.0 * 2.0 + 50.0 * 1.0)
    assert meta["flagged_demand_cells"] == 1
    assert meta["flagged_pop_est"] == pytest.approx(50.0)
    assert meta["flags_breakdown"]["outside_heat_grid"]["cells"] == 1


def test_weight_one_matches_uniform_and_heat_weight_switches_hot_vs_cool_selection():
    city = _make_two_zone_city()
    grid = _make_grid_doc([
        ("g_cool", (0.0, 0.0, 0.01, 0.01), 30.0, 0.6, 100.0),
        ("g_hot", (0.02, 0.0, 0.03, 0.01), 44.0, 0.05, 100.0),
    ])
    # 1) Neutral weights (a=0, b=0 -> w=1.0 everywhere) must match old uniform run_proxy_access identically
    _, uniform_rows, _ = run_proxy_access(city, [1], [5])
    neutral_u4 = run_weighted_proxy_comparison(
        city, [1], [5], grid, heat_weighted_cfg={"a_lst": 0.0, "b_ndvi": 0.0, "w_min": 1.0, "w_max": 2.0}
    )
    assert neutral_u4["plan_b_rows"][0]["chosen_ids"] == uniform_rows[0]["chosen_ids"] == ["C_COOL"]
    assert neutral_u4["plan_b_rows"][0]["after"]["accessible_pop_est"] == pytest.approx(
        uniform_rows[0]["after"]["accessible_pop_est"]
    )

    # 2) Heat-weighted (a=0.5, b=0.5, w_min=1, w_max=2):
    # Cool zone: 120 * 1.0 = 120 weighted units; Hot zone: 100 * 2.0 = 200 weighted units -> Plan B switches to C_HOT!
    u4 = run_weighted_proxy_comparison(
        city, [1], [5], grid, heat_weighted_cfg={"a_lst": 0.5, "b_ndvi": 0.5, "w_min": 1.0, "w_max": 2.0}
    )
    comp = u4["plan_comparisons"][0]
    assert comp["shared_candidate_count"] == 2
    assert comp["plan_a_uniform"]["chosen_ids"] == ["C_COOL"]
    assert comp["plan_b_heat_weighted"]["chosen_ids"] == ["C_HOT"]
    assert comp["common_count"] == 0
    assert comp["only_in_plan_a"] == ["C_COOL"]
    assert comp["only_in_plan_b"] == ["C_HOT"]
    assert comp["pop_gain_diff_b_minus_a"] == pytest.approx(-20.0)
    assert comp["weighted_gain_diff_b_minus_a"] == pytest.approx(80.0)
    assert u4["weighted_metric_label"] == WEIGHTED_METRIC_LABEL
    assert u4["ui_summary"] == UI_SUMMARY_TEXT
    dumps_strict(u4)


def test_missing_heat_grid_keeps_old_uniform_readiness_text(tmp_path):
    cfg = yaml.safe_load((ROOT / "configs" / "barcelona_ciutat_vella.yaml").read_text(encoding="utf-8"))
    cfg["paths"]["inputs_dir"] = str(tmp_path / "inputs")
    cfg["paths"]["reports_dir"] = str(tmp_path / "reports")
    cfg_path = tmp_path / "bcn_no_uhi.yaml"
    cfg_path.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    mod = city_readiness(cfg_path, city=_make_two_zone_city())["modules"]["heat"]
    assert mod["status"] == "DEGRADED"
    assert mod["weighting"] == "uniform"
    assert "Üniform" in mod["reason"]


def test_barcelona_u4_report_and_separate_web_export_strict_and_clean():
    report_path = ROOT / "reports" / "barcelona_ciutat_vella" / "u4_heat_weighted_results.json"
    export_root = ROOT / "reports" / "barcelona_ciutat_vella" / "u4_web_export"
    assert report_path.is_file()
    u4 = read_json(report_path)
    dumps_strict(u4)
    assert u4["status"] == "DEGRADED"
    assert u4["weighting_mode"] == "heat_weighted"
    assert u4["weight_metadata"]["population_excluded_from_weight"] is True
    assert u4["weight_metadata"]["core_total_pop"] == pytest.approx(83998.43149966002)

    plans_path = export_root / "barcelona_ciutat_vella" / "scenarios" / "heat" / "heat" / "plans.json"
    assert plans_path.is_file()
    plans_doc = read_json(plans_path)
    assert "u4_weighted_comparison" in plans_doc
    text = dumps_strict(plans_doc).lower()
    for forbidden in ("kurak", "ısı adası riskini azalttık", "hayat kurtarır", "önlenen ölüm"):
        assert forbidden not in text, forbidden

    for p in list(export_root.rglob("*.json")) + list(export_root.rglob("*.geojson")):
        assert p.stat().st_size <= MAX_BYTES, p.name
        dumps_strict(read_json(p))


def test_barcelona_common_web_export_and_app_js_u4_integration():
    import re

    web_bcn = ROOT / "web" / "public" / "data" / "barcelona_ciutat_vella"
    plans_doc = read_json(web_bcn / "scenarios" / "heat" / "heat" / "plans.json")
    assert "u4_weighted_comparison" in plans_doc
    u4 = plans_doc["u4_weighted_comparison"]
    assert u4["weighting_mode"] == "heat_weighted"
    assert u4["status"] == "DEGRADED"
    assert len(u4["plan_comparisons"]) == len(plans_doc["plans"])
    assert len(u4["sensitivity"]) >= 1
    for p in list(web_bcn.rglob("*.json")) + list(web_bcn.rglob("*.geojson")):
        assert p.stat().st_size <= MAX_BYTES, p.name
        dumps_strict(read_json(p))

    readiness = read_json(web_bcn / "readiness.json")
    assert readiness["modules"]["heat"]["status"] == "DEGRADED"
    assert readiness["modules"]["heat"]["weighting"] == "heat_weighted"
    assert "Isı ağırlıklı (SCENARIO)" in readiness["modules"]["heat"]["reason"]

    js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert "Isı ağırlıklı (SCENARIO, birimsiz) · DEGRADED (OSM proxy)" in js
    match = re.search(r"function u4ComparisonHtml\(.*?\n\}\n", js, flags=re.S)
    assert match, "u4ComparisonHtml fonksiyonu web/app.js içinde bulunamadı"
    block = match.group(0)
    for required in (
        "Yalnız Nüfus (Plan A) vs. Isı Ağırlıklı (Plan B) Karşılaştırma ve Duyarlılık",
        "Yüzey ısısı ve yeşillik eksikliği yüksek alanlara öncelik veren senaryo",
        "Ortak aday sayısı",
        "Değişen adaylar",
        "Duyarlılık",
        "flagged_demand_fraction",
    ):
        assert required in block, required
    lower = block.lower()
    for forbidden in ("kurak", "ısı adası riskini azalttık", "hayat kurtarır", "önlenen ölüm", "kurtarılan kişi"):
        assert forbidden not in lower, forbidden
