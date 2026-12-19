"""B6 — Multi-date Landsat 8/9 (Summer 2025) heat analysis and optimization stability for Barcelona · Ciutat Vella.

Queries Planetary Computer STAC for Landsat 8/9 Collection 2 Level-2 scenes over June–September 2025,
reads AOI + 500 m buffer COG windows, applies USGS QA_PIXEL cloud/shadow/quality masking, builds
per-scene and multi-date median composite 100 m grids on the shared U-1/U-2 grid, runs the shared v2
optimization engine on the B2 official facility bundle (155 official + 97 shared candidates), and
measures cross-date selection stability (Jaccard similarity, candidate selection frequency, and
access-gain dispersion) compared against the preserved single-date 2025-08-15 analysis.
"""

from __future__ import annotations

import argparse
import hashlib
import math
from pathlib import Path
import sys
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from resilience.hazards.heat_weighting import DEFAULT_HEAT_WEIGHT_PARAMS, map_demand_to_heat_weights
from resilience.hazards.multidate_heat import (
    DEFAULT_HIGH_PRIORITY_WEIGHT,
    DEFAULT_LST_HIGH_Z,
    DEFAULT_MIN_VALID_SCENES,
    DEFAULT_PERSISTENCE_RATIO,
    analyze_multidate_stability,
    build_multidate_composite_grid,
)
from resilience.hazards.official_cooling_access import cooling_scenario, summarize_plan
from resilience.optimize import plan
from resilience.schema import SCHEMA_VERSION, dumps_strict, read_json, write_json
from resilience.sources.city import load_city, load_config
from resilience.sources.manifest import sha256_file, utc_now
from resilience.sources.urban_heat_grid import (
    RasterBand,
    apply_scale_offset,
    build_urban_heat_grid,
    compute_ndvi,
    kelvin_to_celsius,
    mask_pixels,
)
from scripts.fetch_heat_grid import (
    DEFAULT_ASSETS,
    DEFAULT_BUFFER_M,
    DEFAULT_COLLECTION,
    DEFAULT_DATETIME_RANGE,
    DEFAULT_MAX_CLOUD_COVER_PCT,
    DEFAULT_PLATFORMS,
    DEFAULT_STAC_URL,
    USGS_LICENSE,
    _asset_href,
    _default_open_catalog,
    _item_assets,
    _item_datetime,
    _resolve_population_path,
    _sensor_label,
    buffered_aoi_4326,
    extract_band_metadata,
    qa_pixel_cloud_mask,
    read_windowed_band,
)
from resilience.geo.preprocess import core_polygon

SEED = 42
MIN_AOI_VALID_CELL_FRACTION = 0.70
# Primary 5-min threshold across budgets 1, 3, 5, 10 + 10-min check at budget 5
SETTINGS: tuple[tuple[int, int], ...] = (
    (5, 1),
    (5, 3),
    (5, 5),
    (5, 10),
    (10, 5),
)
SINGLE_REF_SCENE_ID = "LC09_L2SP_197031_20250815_02_T1"


def _sha256_json_obj(obj: Any) -> str:
    return hashlib.sha256((dumps_strict(obj) + "\n").encode("utf-8")).hexdigest()


def _process_stac_item(
    item: Any,
    *,
    cfg: dict[str, Any],
    core_geom: Any,
    window_geom: Any,
    pop_band: RasterBand | None,
    assets_cfg: dict[str, str],
    collection_url: str,
    cache_dir: Path,
    use_cache: bool,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Process one STAC item into a cached U-1 100 m grid and inventory record."""
    scene_id = str(item.id)
    props = getattr(item, "properties", None) or {}
    scene_dt = _item_datetime(item)
    scene_date_iso = scene_dt.replace(microsecond=0).isoformat().replace("+00:00", "Z")
    platform = str(props.get("platform") or "unknown")
    sensor = _sensor_label(item)
    cc_raw = props.get("eo:cloud_cover")
    cloud_cover_pct = float(cc_raw) if isinstance(cc_raw, (int, float)) and not isinstance(cc_raw, bool) else None
    item_url = f"{collection_url}/items/{scene_id}"
    cache_file = cache_dir / f"{scene_id}.json"

    uhg = cfg.get("urban_heat_grid") or {}
    max_cloud_pct = float(uhg.get("max_cloud_cover_pct", DEFAULT_MAX_CLOUD_COVER_PCT))

    base_rec: dict[str, Any] = {
        "scene_id": scene_id,
        "scene_date": scene_date_iso,
        "date_ymd": scene_date_iso[:10],
        "platform": platform,
        "sensor": sensor,
        "url": item_url,
        "cloud_cover_pct": cloud_cover_pct,
        "license": USGS_LICENSE,
        "kind": "OBSERVED",
        "resolution": "30 m (Landsat TIRS 100 m -> 30 m)",
        "crs": "EPSG:4326 (export); EPSG:25831 (grid)",
    }

    if cloud_cover_pct is None or not (0.0 <= cloud_cover_pct < max_cloud_pct):
        return (
            {
                **base_rec,
                "status": "excluded_scene_cloud",
                "included_in_composite": False,
                "reason": f"eo:cloud_cover ({cloud_cover_pct}%) >= {max_cloud_pct}% eşiği",
                "window_valid_pixel_fraction": None,
                "aoi_valid_cell_count": None,
                "aoi_total_cell_count": None,
                "aoi_valid_cell_fraction": None,
                "sha256": None,
            },
            None,
        )

    assets = _item_assets(item)
    req = (assets_cfg["lst"], assets_cfg["red"], assets_cfg["nir"], assets_cfg["qa"])
    if not all(k in assets for k in req):
        return (
            {
                **base_rec,
                "status": "excluded_missing_assets",
                "included_in_composite": False,
                "reason": f"Gerekli STAC bantları eksik: {[k for k in req if k not in assets]}",
                "window_valid_pixel_fraction": None,
                "aoi_valid_cell_count": None,
                "aoi_total_cell_count": None,
                "aoi_valid_cell_fraction": None,
                "sha256": None,
            },
            None,
        )

    if use_cache and cache_file.is_file():
        cached = read_json(cache_file)
        grid_doc = cached["grid_doc"]
        rec = dict(cached["record"])
        rec["sha256"] = sha256_file(cache_file)
        return rec, grid_doc

    try:
        lst_meta = extract_band_metadata(assets[assets_cfg["lst"]], require_scale_offset=True)
        red_meta = extract_band_metadata(assets[assets_cfg["red"]], require_scale_offset=True)
        nir_meta = extract_band_metadata(assets[assets_cfg["nir"]], require_scale_offset=True)
        qa_meta = extract_band_metadata(assets[assets_cfg["qa"]], require_scale_offset=False)

        lst_raw, lst_tr, lst_crs, lst_win, _ = read_windowed_band(_asset_href(assets[assets_cfg["lst"]]), window_geom)
        red_raw, red_tr, red_crs, _, _ = read_windowed_band(_asset_href(assets[assets_cfg["red"]]), window_geom)
        nir_raw, nir_tr, nir_crs, _, _ = read_windowed_band(_asset_href(assets[assets_cfg["nir"]]), window_geom)
        qa_raw, qa_tr, qa_crs, _, _ = read_windowed_band(_asset_href(assets[assets_cfg["qa"]]), window_geom)

        if not (lst_raw.shape == red_raw.shape == nir_raw.shape == qa_raw.shape):
            raise ValueError("Bant pencere boyutları uyuşmuyor")
        if not (lst_crs == red_crs == nir_crs == qa_crs):
            raise ValueError("Bant CRS değerleri uyuşmuyor")

        cloud_mask = qa_pixel_cloud_mask(qa_raw, nodata=qa_meta["nodata"])
        total_px = int(cloud_mask.size)
        clear_px = int((~cloud_mask).sum())

        lst_masked = mask_pixels(lst_raw, cloud_mask=cloud_mask, nodata=lst_meta["nodata"])
        lst_scaled = apply_scale_offset(lst_masked, scale=lst_meta["scale"], offset=lst_meta["offset"])
        unit = str(lst_meta.get("unit") or "kelvin").lower()
        lst_c = kelvin_to_celsius(lst_scaled) if unit == "kelvin" else lst_scaled

        red_masked = mask_pixels(red_raw, cloud_mask=cloud_mask, nodata=red_meta["nodata"])
        red_sr = apply_scale_offset(red_masked, scale=red_meta["scale"], offset=red_meta["offset"])
        nir_masked = mask_pixels(nir_raw, cloud_mask=cloud_mask, nodata=nir_meta["nodata"])
        nir_sr = apply_scale_offset(nir_masked, scale=nir_meta["scale"], offset=nir_meta["offset"])
        ndvi = compute_ndvi(nir_sr, red_sr)

        valid_both_px = int((~np.ma.getmaskarray(lst_c) & ~np.ma.getmaskarray(ndvi)).sum())
        win_valid_frac = float(valid_both_px / total_px) if total_px else 0.0
        win_clear_frac = float(clear_px / total_px) if total_px else 0.0

        spatial_res = lst_meta.get("spatial_resolution") or 30
        resolution_str = f"{spatial_res} m (Landsat TIRS 100 m -> {spatial_res} m)"
        scene_metadata = {
            "scene_id": scene_id,
            "scene_date": scene_date_iso,
            "sensor": sensor,
            "resolution": resolution_str,
            "cloud_fraction": cloud_cover_pct / 100.0,
            "cloud_cover_pct": cloud_cover_pct,
            "source_url": item_url,
            "license": USGS_LICENSE,
            "limitations": [
                "LST, uydu geçiş saatindeki yüzey sıcaklığıdır, hava sıcaklığı değildir.",
                "Bulut ve gölge maskesi USGS Collection 2 Level-2 QA_PIXEL bitlerine (0..5) dayanır.",
            ],
        }
        grid_doc = build_urban_heat_grid(
            RasterBand(lst_c, lst_tr, lst_crs),
            RasterBand(ndvi, red_tr, red_crs),
            core_geom,
            population=pop_band,
            metric_crs=cfg["metric_crs"],
            cell_size_m=float(uhg.get("cell_size_m", 100.0)),
            min_valid_fraction=float(uhg.get("min_valid_fraction", 0.7)),
            weights=uhg.get("weights"),
            weights_assumed=bool(uhg.get("weights_assumed", True)),
            metadata=scene_metadata,
        )

        feats = grid_doc["features"]
        total_cells = len(feats)
        valid_both_cells = sum(
            1 for f in feats if f["properties"]["lst_c"] is not None and f["properties"]["ndvi"] is not None
        )
        valid_lst_cells = sum(1 for f in feats if f["properties"]["lst_c"] is not None)
        valid_ndvi_cells = sum(1 for f in feats if f["properties"]["ndvi"] is not None)
        aoi_valid_frac = float(valid_both_cells / total_cells) if total_cells else 0.0
        lst_vals = [f["properties"]["lst_c"] for f in feats if f["properties"]["lst_c"] is not None]
        ndvi_vals = [f["properties"]["ndvi"] for f in feats if f["properties"]["ndvi"] is not None]

        included = aoi_valid_frac >= MIN_AOI_VALID_CELL_FRACTION
        rec = {
            **base_rec,
            "resolution": resolution_str,
            "crs": f"EPSG:4326 (export); {cfg['metric_crs']} (grid); {lst_crs} (scene)",
            "status": "included" if included else "excluded_local_cloud",
            "included_in_composite": included,
            "reason": None if included else f"AOI geçerli hücre oranı ({aoi_valid_frac:.3f}) < {MIN_AOI_VALID_CELL_FRACTION:.2f}",
            "window_pixels": {"width": int(lst_win.width), "height": int(lst_win.height)},
            "window_clear_qa_fraction": round(win_clear_frac, 6),
            "window_valid_pixel_fraction": round(win_valid_frac, 6),
            "aoi_total_cell_count": total_cells,
            "aoi_valid_lst_cell_count": valid_lst_cells,
            "aoi_valid_ndvi_cell_count": valid_ndvi_cells,
            "aoi_valid_cell_count": valid_both_cells,
            "aoi_valid_cell_fraction": round(aoi_valid_frac, 6),
            "aoi_lst_median_c": round(float(np.median(lst_vals)), 3) if lst_vals else None,
            "aoi_ndvi_median": round(float(np.median(ndvi_vals)), 4) if ndvi_vals else None,
            "grid_sha256": _sha256_json_obj(grid_doc),
        }
        cache_dir.mkdir(parents=True, exist_ok=True)
        write_json({"record": rec, "grid_doc": grid_doc}, cache_file)
        rec["sha256"] = sha256_file(cache_file)
        return rec, grid_doc
    except Exception as exc:
        return (
            {
                **base_rec,
                "status": "failed",
                "included_in_composite": False,
                "reason": f"{type(exc).__name__}: {exc}",
                "window_valid_pixel_fraction": None,
                "aoi_valid_cell_count": None,
                "aoi_total_cell_count": None,
                "aoi_valid_cell_fraction": None,
                "sha256": None,
            },
            None,
        )


def _run_weighted_plan(
    city,
    *,
    label: str,
    weights: dict[str, float],
    candidate_ids: set[str],
    threshold_min: int,
    budget_units: int,
    composite_ref_weights: dict[str, float],
    single_ref_weights: dict[str, float],
) -> dict[str, Any]:
    """Run shared v2 plan() and evaluate under own, composite, and 2025-08-15 weights."""
    scenario = cooling_scenario(city, "official_registry", label, weights)
    result = plan(
        city,
        scenario,
        budget_units,
        threshold_min * 60,
        max_candidates=len(candidate_ids),
        seed=SEED,
        time_budget_s=30,
    )
    if set(result["candidate_ids"]) != candidate_ids or result["excluded_candidates"]:
        raise ValueError("Common full 97-candidate pool was not retained")
    if next(r for r in result["comparisons"] if r["method"] == "random")["completed_runs"] != 10:
        raise ValueError("Expected 10 completed random runs")

    summary = summarize_plan(result, composite_ref_weights)
    before_cells = result["before"]["cell_access"]
    after_cells = result["after"]["cell_access"]
    gained_ids = [
        cid for cid, cell in after_cells.items() if cell["accessible"] and not before_cells[cid]["accessible"]
    ]
    own_gain_units = float(summary["objective_weighted_gain_units"])
    single_gain_units = float(math.fsum(before_cells[cid]["pop_est"] * single_ref_weights[cid] for cid in gained_ids))
    rnd = next(c for c in summary["comparisons"] if c["method"] == "random")
    chp = next(c for c in summary["comparisons"] if c["method"] == "cheapest")

    return {
        "threshold_min": threshold_min,
        "threshold_s": threshold_min * 60,
        "budget_units": budget_units,
        "spent_units": summary["spent_units"],
        "chosen_ids": list(summary["chosen_ids"]),
        "before_accessible_pop_est": summary["before"]["accessible_pop_est"],
        "after_accessible_pop_est": summary["after"]["accessible_pop_est"],
        "gain_pop_est": summary["gain_pop_est"],
        "own_heat_gain_units": own_gain_units,
        "composite_ref_heat_gain_units": summary["reference_heat_gain_units"],
        "single_ref_heat_gain_units": single_gain_units,
        "random_mean_gain_pop_est": rnd["gain_accessible_pop_est"],
        "random_min_gain_pop_est": rnd["min_gain_accessible_pop_est"],
        "random_max_gain_pop_est": rnd["max_gain_accessible_pop_est"],
        "random_mean_composite_heat_units": rnd["reference_heat_gain_units"],
        "cheapest_gain_pop_est": chp["gain_accessible_pop_est"],
        "cheapest_composite_heat_units": chp["reference_heat"]["gain_units"],
        "steps": [
            {
                "order": s["order"],
                "intervention_id": s["intervention_id"],
                "label": s.get("label"),
                "cost_units": s["cost_units"],
                "gain_pop_est": s["gain_pop_est"],
                "cumulative_pop_est": s["cumulative_pop_est"],
            }
            for s in summary["steps"]
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--city", default="configs/barcelona_ciutat_vella.yaml")
    parser.add_argument("--official", type=Path, default=Path("data/processed/barcelona_ciutat_vella_b2"))
    parser.add_argument("--cache-dir", type=Path, default=Path("data/cache/barcelona_b6_scenes"))
    parser.add_argument("--use-cache", action="store_true", help="Reuse cached per-scene grids if available")
    parser.add_argument("--offline-cache-only", action="store_true", help="Run strictly from existing cache without STAC queries")
    args = parser.parse_args()

    cfg = load_config(args.city)
    uhg = cfg.get("urban_heat_grid") or {}
    stac_cfg = uhg.get("stac") or {}
    api_url = str(stac_cfg.get("api_url", DEFAULT_STAC_URL))
    collection = str(stac_cfg.get("collection", DEFAULT_COLLECTION))
    platforms = list(stac_cfg.get("platforms", DEFAULT_PLATFORMS))
    assets_cfg = {**DEFAULT_ASSETS, **(stac_cfg.get("assets") or {})}
    datetime_range = str(uhg.get("datetime_range", DEFAULT_DATETIME_RANGE))
    buffer_m = float(stac_cfg.get("buffer_m", DEFAULT_BUFFER_M))
    collection_url = f"{api_url.rstrip('/')}/collections/{collection}"

    reports_dir = Path(cfg["paths"]["reports_dir"])
    inputs_dir = Path(cfg["paths"]["inputs_dir"])
    reports_dir.mkdir(parents=True, exist_ok=True)
    inputs_dir.mkdir(parents=True, exist_ok=True)

    # Verify preserved single-date 2025-08-15 grid untouched
    single_grid_path = inputs_dir / "urban_heat_grid.geojson"
    single_grid_sha_before = sha256_file(single_grid_path)
    single_grid_doc = read_json(single_grid_path)

    inventory: list[dict[str, Any]] = []
    eligible_scene_grids: list[dict[str, Any]] = []

    if args.offline_cache_only:
        manifest_prev = read_json(reports_dir / "b6_multidate_manifest.json")
        inventory = manifest_prev["scene_inventory"]
        for rec in inventory:
            if rec.get("included_in_composite"):
                cpath = args.cache_dir / f"{rec['scene_id']}.json"
                cached = read_json(cpath)
                eligible_scene_grids.append(
                    {
                        "scene_id": rec["scene_id"],
                        "scene_date": rec["scene_date"],
                        "platform": rec["platform"],
                        "cloud_cover_pct": rec["cloud_cover_pct"],
                        "grid_doc": cached["grid_doc"],
                    }
                )
    else:
        core_geom = core_polygon(cfg)
        window_geom = buffered_aoi_4326(cfg, buffer_m)
        search_bbox = [float(v) for v in window_geom.bounds]

        pop_band = None
        pop_path = _resolve_population_path(cfg)
        if pop_path is not None:
            pop_raw, pop_tr, pop_crs, _, _ = read_windowed_band(pop_path, window_geom)
            pop_band = RasterBand(pop_raw, pop_tr, pop_crs)

        catalog = _default_open_catalog(api_url)
        search = catalog.search(
            collections=[collection],
            bbox=search_bbox,
            datetime=datetime_range,
            query={"platform": {"in": platforms}},
        )
        items = sorted(list(search.items()), key=lambda it: (_item_datetime(it), str(it.id)))
        print(f"STAC query returned {len(items)} Landsat 8/9 items for {datetime_range}", flush=True)

        for idx, item in enumerate(items, 1):
            rec, grid_doc = _process_stac_item(
                item,
                cfg=cfg,
                core_geom=core_geom,
                window_geom=window_geom,
                pop_band=pop_band,
                assets_cfg=assets_cfg,
                collection_url=collection_url,
                cache_dir=args.cache_dir,
                use_cache=args.use_cache,
            )
            inventory.append(rec)
            print(
                f"[{idx:02d}/{len(items)}] {rec['scene_id']} ({rec['date_ymd']}, {rec['platform']}, "
                f"cloud={rec['cloud_cover_pct']}%) -> {rec['status']} "
                f"(aoi_valid={rec.get('aoi_valid_cell_fraction')})",
                flush=True,
            )
            if rec["included_in_composite"] and grid_doc is not None:
                eligible_scene_grids.append(
                    {
                        "scene_id": rec["scene_id"],
                        "scene_date": rec["scene_date"],
                        "platform": rec["platform"],
                        "cloud_cover_pct": rec["cloud_cover_pct"],
                        "grid_doc": grid_doc,
                    }
                )

    if len(eligible_scene_grids) < 2:
        raise RuntimeError(f"Çok tarihli analiz için en az 2 uygun sahne gerekli, bulunan: {len(eligible_scene_grids)}")

    print(f"Building multi-date 100 m composite from {len(eligible_scene_grids)} eligible scenes...", flush=True)
    composite_doc = build_multidate_composite_grid(
        eligible_scene_grids,
        min_valid_scenes=DEFAULT_MIN_VALID_SCENES,
        high_priority_weight=DEFAULT_HIGH_PRIORITY_WEIGHT,
        persistence_ratio_threshold=DEFAULT_PERSISTENCE_RATIO,
        lst_high_z_threshold=DEFAULT_LST_HIGH_Z,
        weights=uhg.get("weights"),
        metadata={
            "city_id": cfg["city_id"],
            "datetime_range": datetime_range,
            "collection": collection,
            "stac_api_url": api_url,
            "license": USGS_LICENSE,
        },
    )

    composite_input_path = inputs_dir / "urban_heat_grid_multidate_2025.geojson"
    composite_report_path = reports_dir / "b6_multidate_composite.geojson"
    write_json(composite_doc, composite_input_path)
    write_json(composite_doc, composite_report_path)

    # Load official B2 city bundle and shared 97 candidates
    city = load_city(args.official)
    candidates = {f.facility_id: f for f in city.facilities_of("cooling_candidate")}
    candidate_ids = set(candidates)
    candidate_names = {fid: (f.name or fid) for fid, f in candidates.items()}
    if len(candidate_ids) != 97:
        raise ValueError(f"Beklenen 97 ortak aday, bulunan: {len(candidate_ids)}")

    # Compute U-4 weights for composite, single-date 2025-08-15, and uniform
    comp_w_info = map_demand_to_heat_weights(city, composite_doc, **DEFAULT_HEAT_WEIGHT_PARAMS)
    single_w_info = map_demand_to_heat_weights(city, single_grid_doc, **DEFAULT_HEAT_WEIGHT_PARAMS)
    comp_weights = {r["cell_id"]: r["weight"] for r in comp_w_info["demand_weights"]}
    single_weights = {r["cell_id"]: r["weight"] for r in single_w_info["demand_weights"]}
    uniform_weights = {c.cell_id: 1.0 for c in city.core_demand()}

    # Run plans for composite, single-date 2025-08-15, and uniform across SETTINGS
    composite_plans: dict[tuple[int, int], dict[str, Any]] = {}
    single_ref_plans: dict[tuple[int, int], dict[str, Any]] = {}
    uniform_plans: dict[tuple[int, int], dict[str, Any]] = {}

    for t_min, budget in SETTINGS:
        print(f"Optimizing composite / single_20250815 / uniform for {t_min} min, b={budget}...", flush=True)
        composite_plans[(t_min, budget)] = _run_weighted_plan(
            city,
            label="heat_weighted_multidate_composite",
            weights=comp_weights,
            candidate_ids=candidate_ids,
            threshold_min=t_min,
            budget_units=budget,
            composite_ref_weights=comp_weights,
            single_ref_weights=single_weights,
        )
        single_ref_plans[(t_min, budget)] = _run_weighted_plan(
            city,
            label="heat_weighted_single_20250815",
            weights=single_weights,
            candidate_ids=candidate_ids,
            threshold_min=t_min,
            budget_units=budget,
            composite_ref_weights=comp_weights,
            single_ref_weights=single_weights,
        )
        uniform_plans[(t_min, budget)] = _run_weighted_plan(
            city,
            label="uniform",
            weights=uniform_weights,
            candidate_ids=candidate_ids,
            threshold_min=t_min,
            budget_units=budget,
            composite_ref_weights=comp_weights,
            single_ref_weights=single_weights,
        )

    # Run per-scene optimizations
    scene_plans: list[dict[str, Any]] = []
    for s_idx, entry in enumerate(eligible_scene_grids, 1):
        sid = entry["scene_id"]
        sdate = entry["scene_date"]
        s_w_info = map_demand_to_heat_weights(city, entry["grid_doc"], **DEFAULT_HEAT_WEIGHT_PARAMS)
        s_weights = {r["cell_id"]: r["weight"] for r in s_w_info["demand_weights"]}
        for t_min, budget in SETTINGS:
            res = _run_weighted_plan(
                city,
                label=f"heat_weighted_{sid}",
                weights=s_weights,
                candidate_ids=candidate_ids,
                threshold_min=t_min,
                budget_units=budget,
                composite_ref_weights=comp_weights,
                single_ref_weights=single_weights,
            )
            scene_plans.append(
                {
                    "scene_id": sid,
                    "scene_date": sdate,
                    "date_ymd": sdate[:10],
                    "platform": entry["platform"],
                    "cloud_cover_pct": entry["cloud_cover_pct"],
                    "weighted_total_pop_est": s_w_info["metadata"]["weighted_total_pop_est"],
                    "flagged_demand_cells": s_w_info["metadata"]["flagged_demand_cells"],
                    **res,
                }
            )
        print(f"Scene optimization [{s_idx:02d}/{len(eligible_scene_grids)}] {sid} complete.", flush=True)

    # Cross-check against preserved B3 registry results (2025-08-15 single-date)
    b3_doc = read_json(reports_dir / "b3_registry_results.json")
    b3_checks: list[dict[str, Any]] = []
    for t_min, budget in SETTINGS:
        b3_match = next(
            p
            for p in b3_doc["plans"]
            if p["basis"] == "official_registry"
            and p["weighting"] == "heat_weighted"
            and int(p["threshold_s"] / 60) == t_min
            and int(p["budget_units"]) == budget
        )
        sref = single_ref_plans[(t_min, budget)]
        b6_aug15 = next(
            (
                p
                for p in scene_plans
                if p["scene_id"] == SINGLE_REF_SCENE_ID
                and p["threshold_min"] == t_min
                and p["budget_units"] == budget
            ),
            None,
        )
        b3_checks.append(
            {
                "threshold_min": t_min,
                "budget_units": budget,
                "b3_chosen_ids": b3_match["chosen_ids"],
                "single_ref_chosen_ids": sref["chosen_ids"],
                "b6_20250815_scene_chosen_ids": b6_aug15["chosen_ids"] if b6_aug15 else None,
                "exact_match_single_ref": b3_match["chosen_ids"] == sref["chosen_ids"]
                and math.isclose(b3_match["gain_pop_est"], sref["gain_pop_est"], abs_tol=1e-6),
                "exact_match_b6_scene": (
                    b6_aug15 is not None
                    and b3_match["chosen_ids"] == b6_aug15["chosen_ids"]
                    and math.isclose(b3_match["gain_pop_est"], b6_aug15["gain_pop_est"], abs_tol=1e-6)
                ),
            }
        )

    stability = analyze_multidate_stability(
        scene_plans,
        composite_plans,
        single_ref_plans,
        candidate_names=candidate_names,
    )

    # Ensure preserved single-date grid was never modified
    if sha256_file(single_grid_path) != single_grid_sha_before:
        raise RuntimeError("Mevcut tek sahneli urban_heat_grid.geojson değiştirildi!")

    generated_at = utc_now()
    results_doc = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": generated_at,
        "city_id": cfg["city_id"],
        "kind": "SCENARIO",
        "status": "DEGRADED",
        "source_kinds": ["MODEL_ESTIMATE", "OBSERVED", "SCENARIO"],
        "capacity_model": "uncapacitated",
        "access_basis": "official_registry",
        "datetime_range": datetime_range,
        "seed": SEED,
        "candidate_pool_count": len(candidate_ids),
        "official_facilities_count": len(city.facilities_of("cooling_existing")),
        "settings": [{"threshold_min": t, "budget_units": b} for t, b in SETTINGS],
        "scene_summary": {
            "total_stac_items": len(inventory),
            "eligible_scene_count": len(eligible_scene_grids),
            "excluded_scene_cloud_count": sum(1 for r in inventory if r["status"] == "excluded_scene_cloud"),
            "excluded_local_cloud_count": sum(1 for r in inventory if r["status"] == "excluded_local_cloud"),
            "failed_count": sum(1 for r in inventory if r["status"] == "failed"),
            "eligible_scene_ids": [e["scene_id"] for e in eligible_scene_grids],
            "eligible_date_range": [
                min(e["scene_date"] for e in eligible_scene_grids),
                max(e["scene_date"] for e in eligible_scene_grids),
            ],
            "min_aoi_valid_cell_fraction": MIN_AOI_VALID_CELL_FRACTION,
        },
        "composite_summary": composite_doc["metadata"]["summary"],
        "composite_weight_metadata": comp_w_info["metadata"],
        "single_20250815_weight_metadata": single_w_info["metadata"],
        "composite_plans": [composite_plans[k] for k in SETTINGS],
        "single_20250815_plans": [single_ref_plans[k] for k in SETTINGS],
        "uniform_plans": [uniform_plans[k] for k in SETTINGS],
        "scene_plans": scene_plans,
        "stability": stability,
        "b3_cross_check": b3_checks,
        "limitations": [
            "Sonuçlar kapasitesiz (uncapacitated) ve yaya ağına dayalı retrospektif senaryo tahminleridir.",
            "Landsat 8/9 LST, uydu geçiş saatindeki (yaklaşık 10:30 UTC) yüzey sıcaklığıdır; mahalle hava sıcaklığı veya gece ısı stresi ölçümü değildir.",
            "2025 WorldPop nüfusu, 2025 yaz Landsat sahneleri ve 2026 OSM/belediye tesis kayıtları farklı tarihlerdedir.",
            "97 OSM meydan adayının fiziksel fizibilitesi, gölge/termal etkisi ve gerçek parasal maliyeti doğrulanmamıştır.",
            "Kurtarılan kişi, önlenen ölüm veya hizmet garantisi iddia edilmez.",
        ],
    }

    results_path = reports_dir / "b6_multidate_results.json"
    write_json(results_doc, results_path)

    outputs_meta = []
    for p in (composite_input_path, composite_report_path, results_path):
        outputs_meta.append(
            {
                "file": p.relative_to(ROOT).as_posix(),
                "sha256": sha256_file(p),
                "size_bytes": p.stat().st_size,
            }
        )

    manifest_doc = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": generated_at,
        "city_id": cfg["city_id"],
        "kind": "SCENARIO",
        "source_kinds": ["MODEL_ESTIMATE", "OBSERVED", "SCENARIO"],
        "stac_api_url": api_url,
        "collection": collection,
        "platforms": platforms,
        "datetime_range": datetime_range,
        "max_cloud_cover_pct": float(uhg.get("max_cloud_cover_pct", DEFAULT_MAX_CLOUD_COVER_PCT)),
        "min_aoi_valid_cell_fraction": MIN_AOI_VALID_CELL_FRACTION,
        "qa_pixel_mask_bits": "0..5 (Fill, Dilated Cloud, Cirrus, Cloud, Cloud Shadow, Snow)",
        "license": USGS_LICENSE,
        "preserved_single_date_reference": {
            "scene_id": SINGLE_REF_SCENE_ID,
            "file": single_grid_path.relative_to(ROOT).as_posix(),
            "sha256": single_grid_sha_before,
            "preserved_unmodified": True,
        },
        "counts": results_doc["scene_summary"],
        "scene_inventory": inventory,
        "outputs": outputs_meta,
    }
    manifest_path = reports_dir / "b6_multidate_manifest.json"
    write_json(manifest_doc, manifest_path)
    print(f"Done! Manifest: {manifest_path}, Results: {results_path}", flush=True)


if __name__ == "__main__":
    main()
