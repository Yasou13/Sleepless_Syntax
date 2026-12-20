"""Population weights for a documented flood study area."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import shapely
from pyproj import Transformer
import rasterio
from shapely.geometry import shape

from resilience.schema import CityBundle, ContractError, read_json


def population_raster(config: dict[str, Any]) -> Path | None:
    raw_dir = (config.get("paths") or {}).get("raw_dir")
    url = ((config.get("sources") or {}).get("population") or {}).get("url")
    return Path(raw_dir) / Path(url).name if raw_dir and url else None


def focus_flood_population(city, config, reference):
    """Apply the CEMS study area and official hospitals used for ready flood plans."""
    raster = population_raster(config)
    if raster is None or not raster.is_file():
        raise FileNotFoundError("AOI03 hesabı için nüfus rasterı eksik.")
    return focus_population_on_polygon(
        city, city.root / reference["extent_file"], raster,
        metric_crs=config.get("metric_crs", "EPSG:25830"),
        aggregate_factor=int((config.get("population") or {}).get("aggregate_factor", 1)),
    )


def focus_population_on_polygon(city: CityBundle, polygon_path: str | Path, raster_path: str | Path,
                                *, metric_crs: str, aggregate_factor: int = 1,
                                focus_label: str | None = None, focus_scope_note: str | None = None
                                ) -> tuple[CityBundle, dict[str, Any]]:
    """Weight core population cells by their area inside an observed polygon.

    The polygon is a focus region, not a claim that residents were displaced or
    lost service. Fractional cells retain only their intersecting population
    share. The returned city is a planning view; the original city stays intact.
    """
    if isinstance(aggregate_factor, bool) or int(aggregate_factor) != aggregate_factor or aggregate_factor < 1:
        raise ContractError("aggregate_factor must be a positive integer")
    doc = read_json(polygon_path)
    metadata = doc.get("metadata") or {}
    if metadata.get("kind") != "OBSERVED":
        raise ContractError("population focus polygon must be OBSERVED")
    features = [f for f in doc.get("features", []) if f.get("geometry")]
    if not features:
        raise ContractError("population focus polygon has no features")

    focus_geoms = [shape(f["geometry"]) for f in features]
    transformer = Transformer.from_crs("EPSG:4326", metric_crs, always_xy=True)
    focus_geoms = shapely.transform(focus_geoms, lambda x, y: transformer.transform(x, y), interleaved=False)
    focus = shapely.union_all(focus_geoms)
    if focus.is_empty or not shapely.is_valid(focus):
        raise ContractError("population focus polygon is empty or invalid")

    core_cells = [cell for cell in city.demand if cell.in_core]
    if not core_cells:
        raise ContractError("city has no core demand cells")
    with rasterio.open(raster_path) as src:
        if src.crs is None or not src.crs.is_geographic or src.transform.b != 0 or src.transform.d != 0:
            raise ContractError("population focus currently requires an axis-aligned geographic raster")
        width = abs(src.transform.a) * aggregate_factor
        height = abs(src.transform.e) * aggregate_factor

    import numpy as np

    lon = np.asarray([cell.lon for cell in core_cells], dtype=float)
    lat = np.asarray([cell.lat for cell in core_cells], dtype=float)
    cells = shapely.box(lon - width / 2, lat - height / 2, lon + width / 2, lat + height / 2)
    cells = shapely.transform(cells, lambda x, y: transformer.transform(x, y), interleaved=False)
    intersections = shapely.intersection(cells, focus)
    shares = np.divide(shapely.area(intersections), shapely.area(cells),
                       out=np.zeros(len(core_cells), dtype=float), where=shapely.area(cells) > 0)
    shares = np.clip(shares, 0.0, 1.0)
    weights = {cell.cell_id: float(share) for cell, share in zip(core_cells, shares) if share > 0}
    focused_demand = [replace(cell, pop_est=cell.pop_est * weights.get(cell.cell_id, 0.0))
                      if cell.in_core else cell for cell in city.demand]
    official_hospitals = [facility for facility in city.facilities
                          if facility.type == "hospital" and facility.facility_id.startswith("gva_hospital_")]
    if not official_hospitals:
        raise ContractError("official public hospital locations are required for the flood access analysis")
    focused_facilities = [
        replace(facility, availability="assumed") if facility in official_hospitals else facility
        for facility in city.facilities if facility.type != "hospital" or facility in official_hospitals
    ]
    focused_city = replace(city, demand=focused_demand, facilities=focused_facilities)
    total = float(sum(cell.pop_est * weights.get(cell.cell_id, 0.0) for cell in core_cells))
    core_total = float(sum(cell.pop_est for cell in core_cells))
    label = focus_label or metadata.get("focus_label") or metadata.get("locality") or "Gözlenen çalışma alanı"
    focus_meta = {
        "kind": "OBSERVED",
        "source_id": metadata.get("source_id"),
        "label": label if focus_label or metadata.get("focus_label") else f"CEMS AOI03 {label} · proje core alanıyla kesişim",
        "total_population_est": total,
        "source_population_year": city.manifest.population_year,
        "weighting_method": metadata.get(
            "weighting_method",
            "WorldPop hücreleri, gözlenen poligon ile EPSG:25830 alan kesişim oranında ağırlıklandırıldı",
        ),
        "scope_note": focus_scope_note or metadata.get(
            "focus_scope_note",
            "Hesap yalnız mevcut core_bbox içindeki nüfus hücrelerini kapsar.",
        ),
        "facility_scope": "Yaln\u0131z resm\u00ee kamu hastanelerinin konumlar\u0131 kullan\u0131l\u0131r; olay an\u0131ndaki \u00e7al\u0131\u015fma durumu bilinmez ve eri\u015fim hesab\u0131nda varsay\u0131msal olarak a\u00e7\u0131k kabul edilir.",
        "core_population_est": core_total,
        "active_hospital_count": len(official_hospitals),
        "weighted_cell_count": len(weights),
        "source_kinds": ["MODEL_ESTIMATE", "OBSERVED", "SCENARIO"],
    }
    return focused_city, focus_meta


def summarize_access_impact(before: dict[str, Any], disrupted: dict[str, Any],
                            after: dict[str, Any] | None = None) -> dict[str, float | None]:
    """Summarize route loss and delay for the same population cells.

    Person-minutes include only residents with a modeled route both before and
    after disruption. Residents with no remaining route are reported separately
    and are not assigned an invented travel time.
    """
    before_cells = before.get("cell_access") or {}
    disrupted_cells = disrupted.get("cell_access") or {}
    if before_cells.keys() != disrupted_cells.keys():
        raise ContractError("before and disrupted access metrics must use the same population cells")

    total = sum(float(cell["pop_est"]) for cell in before_cells.values())
    slowed = 0.0
    extra_person_minutes = 0.0
    no_route = 0.0
    for cell_id, baseline in before_cells.items():
        current = disrupted_cells[cell_id]
        population = float(baseline["pop_est"])
        baseline_time = baseline.get("travel_time_s")
        current_time = current.get("travel_time_s")
        if baseline_time is not None and current_time is None:
            no_route += population
        elif baseline_time is not None and current_time is not None and current_time > baseline_time:
            slowed += population
            extra_person_minutes += population * (float(current_time) - float(baseline_time)) / 60.0

    result: dict[str, float | None] = {
        "population_est": total,
        "slower_route_population_est": slowed,
        "no_route_population_est": no_route,
        "additional_travel_time_person_minutes_est": extra_person_minutes,
        "reconnected_population_est": None,
        "reduced_travel_time_person_minutes_est": None,
    }
    if after is not None:
        after_cells = after.get("cell_access") or {}
        if before_cells.keys() != after_cells.keys():
            raise ContractError("before and after access metrics must use the same population cells")
        reconnected = 0.0
        reduced_person_minutes = 0.0
        for cell_id, current in disrupted_cells.items():
            recovered = after_cells[cell_id]
            population = float(current["pop_est"])
            current_time = current.get("travel_time_s")
            recovered_time = recovered.get("travel_time_s")
            if current_time is None and recovered_time is not None:
                reconnected += population
            elif current_time is not None and recovered_time is not None and current_time > recovered_time:
                reduced_person_minutes += population * (float(current_time) - float(recovered_time)) / 60.0
        result["reconnected_population_est"] = reconnected
        result["reduced_travel_time_person_minutes_est"] = reduced_person_minutes
    return result
