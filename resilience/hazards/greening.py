"""Tree planting / shading priority plan from the UHI score (resilience.sources.thermal).

Objective: with a fixed budget, choose greening sites whose walking catchment
covers the largest sum of S_i x pop_i (heat priority x population). Reuses the
maximum coverage engine (``hazard_type: "greening"``, walk network).

Sharp line: the plan does NOT predict a temperature reduction in °C.
"""
from __future__ import annotations

from typing import Any

from resilience.schema import Facility, read_json

NO_CELSIUS = ("Bu plan kesin °C düşüşü tahmin etmez; en yüksek ısı adası + düşük bitki örtüsü + yüksek nüfus "
              "kesişimine göre yatırım önceliği çıkarır.")
DROUGHT_CONFLICT = ("Kuraklık riski yüksek: yoğun sulama gerektiren türler yerine kuraklığa dayanıklı türler veya "
                    "yapısal gölgelik (shade_structure) tercih edilmeli.")
TYPES = ("tree_corridor", "shade_structure")


def load_greening_candidates(path, city, *, metric_crs: str = "EPSG:3857", snap_max_m: float = 300.0,
                             default_cost: float | None = None) -> tuple[list[Facility], dict[str, dict[str, Any]]]:
    """greening_candidates.geojson (Point or Polygon; properties candidate_id/facility_id, name,
    intervention_type, area_m2, cost_units, source) -> walk-snapped Facility records + extras."""
    from shapely.geometry import shape

    from resilience.geo.preprocess import snap_facilities

    facs, extra = [], {}
    for i, f in enumerate(read_json(path).get("features", [])):
        p = f.get("properties") or {}
        kind = p.get("intervention_type", "tree_corridor")
        if kind not in TYPES:
            raise ValueError(f"greening_candidates feature {i}: intervention_type must be one of {TYPES}")
        cost = p.get("cost_units", default_cost)
        if cost is None or float(cost) <= 0:
            raise ValueError(f"greening_candidates feature {i}: cost_units > 0 required")
        point = shape(f["geometry"]).representative_point()
        fid = str(p.get("candidate_id") or p.get("facility_id") or f"G{i + 1:02d}")
        facs.append(Facility(fid, "greening_candidate", point.x, point.y, None, None, "unknown", None, float(cost),
                             str(p.get("source", "user")), p.get("name")))
        extra[fid] = {"intervention_type": kind, "area_m2": p.get("area_m2")}
    snap_facilities(facs, {"drive": city.drive, "walk": city.walk},
                    {"drive": snap_max_m * 2, "walk": snap_max_m}, metric_crs)
    return facs, extra


def candidates_from_hotspots(city, priority: dict[str, Any], *, count: int = 10,
                             cost_units: float = 1.0) -> tuple[list[Facility], dict[str, dict[str, Any]]]:
    """Fallback (DEGRADED): hypothetical shade sites at the highest-S core cells."""
    cells = {c.cell_id: c for c in city.core_demand()}
    top = sorted(priority["cells"].items(), key=lambda kv: (-kv[1]["S"], kv[0]))[:count]
    facs, extra = [], {}
    for i, (cell_id, _) in enumerate(top, start=1):
        c = cells[cell_id]
        fid = f"GH{i:02d}"
        facs.append(Facility(fid, "greening_candidate", c.lon, c.lat, c.drive_node_id, c.walk_node_id, "unknown",
                             None, cost_units, "hotspot_cell (hypothetical)", f"Sıcak nokta {cell_id} (varsayımsal)"))
        extra[fid] = {"intervention_type": "shade_structure", "area_m2": None}
    return facs, extra


def drought_conflict(drought_status: dict[str, Any] | None) -> bool:
    """True when drought is at alarm/acil now, or the pessimistic forecast reaches alarm within the horizon."""
    if not drought_status or drought_status.get("readiness") == "MISSING":
        return False
    if drought_status.get("current_level") in ("alarm", "acil"):
        return True
    alarm = (drought_status.get("time_to_levels") or {}).get("alarm") or {}
    if alarm.get("pessimistic"):
        return True
    spi3 = (drought_status.get("spi") or {}).get("spi_3")
    return spi3 is not None and spi3 <= -1.5 and "current_level" not in drought_status


def build_greening_scenario(city_id: str, priority: dict[str, Any], candidate_ids: list[str], *,
                            scenario_id: str = "greening") -> dict[str, Any]:
    return {
        "schema_version": "2", "city_id": city_id, "scenario_id": scenario_id, "hazard_type": "greening",
        "kind": "SCENARIO", "valid_time": None,
        "assumptions": priority["assumptions"] + [
            NO_CELSIUS, "Etki alanı: adaydan yürüme eşiği içindeki hücreler (walk ağı).",
            "Ağırlık S_i boyutsuz öncelik indeksidir; ağırlıklı kapsama = Σ S_i x nüfus_i."],
        "source_refs": [{"id": "urban_heat_grid", "kind": priority["kind"]}],
        "forecast": {"kind": "MODEL_ESTIMATE", "model": "uhi_priority_index"},
        "weighting": "cell_vulnerability",
        "demand_weights": [{"cell_id": k, "weight": v["S"]} for k, v in priority["cells"].items()],
        "candidate_facility_ids": list(candidate_ids),
    }


def finalize(result: dict[str, Any], extra: dict[str, dict[str, Any]], facilities: list[Facility],
             conflict: bool) -> dict[str, Any]:
    names = {f.facility_id: f.name for f in facilities}
    for step in result.get("steps", []):
        kind = extra.get(step["intervention_id"], {}).get("intervention_type", "tree_corridor")
        step["type"] = kind
        label = "ağaçlandırma koridoru" if kind == "tree_corridor" else "gölgelik yapısı"
        step["label"] = f"{names.get(step['intervention_id']) or step['intervention_id']}: {label}"
        step["drought_conflict"] = conflict
        step["geometry_ref"] = f"scenarios/greening/{result['scenario_id']}/candidates.geojson#{step['intervention_id']}"
        if conflict:
            step["note"] = DROUGHT_CONFLICT
    warnings = set(result.get("warnings", [])) | {NO_CELSIUS}
    if conflict:
        warnings.add(DROUGHT_CONFLICT)
    result["warnings"] = sorted(warnings)
    result["drought_conflict"] = conflict
    result["no_temperature_claim"] = NO_CELSIUS
    return result
