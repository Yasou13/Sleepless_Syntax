"""Small dashboard adapter for the local València city package."""

from __future__ import annotations

from math import hypot
from pathlib import Path
from typing import Any

from pyproj import Transformer

from resilience.geo.preprocess import snap_facilities
from resilience.schema import CityBundle, Facility
from resilience.sources.city import load_city, load_config


def load_dashboard_city(config_path: Path, official_data: dict[str, Any] | None) -> tuple[CityBundle, list[Facility], dict[str, Any]]:
    """Load city data, prefer official shelters within configured dedup radius, then snap all facilities."""
    config = load_config(config_path)
    city = load_city(config_path)
    combined = list(city.facilities)
    official: list[Facility] = []
    tr = Transformer.from_crs("EPSG:4326", config.get("metric_crs", "EPSG:25830"), always_xy=True)
    radius_m = float(config.get("facilities", {}).get("dedup_m", 50))

    for feature in (official_data or {}).get("features", []):
        geometry = feature.get("geometry") or {}
        props = feature.get("properties") or {}
        coordinates = geometry.get("coordinates")
        if geometry.get("type") != "Point" or not coordinates or len(coordinates) < 2:
            continue
        lon, lat = map(float, coordinates[:2])
        x, y = tr.transform(lon, lat)
        nearby = []
        for facility in combined:
            fx, fy = tr.transform(facility.lon, facility.lat)
            distance = hypot(x - fx, y - fy)
            if distance <= radius_m:
                nearby.append((distance, facility.facility_id))
        # Official catalog identity and state take precedence over an OSM candidate.
        facility = Facility(
            facility_id=str(props.get("facility_id") or feature.get("id") or f"official-{len(official) + 1}"),
            type="cooling_existing", lon=lon, lat=lat, drive_node_id=None, walk_node_id=None,
            availability="unknown", capacity=None, cost_units=None,
            source=str(props.get("source", "Generalitat Valenciana climate spaces")),
            name=props.get("name"),
        )
        official.append(facility)
        # Prevent duplicate official IDs from creating duplicate records.
        duplicate_ids = {facility.facility_id} | {item_id for _distance, item_id in nearby}
        combined = [item for item in combined if item.facility_id not in duplicate_ids]
        combined.append(facility)

    snap = snap_facilities(
        combined,
        {"drive": city.drive, "walk": city.walk},
        config.get("snap_max_m", {"drive": 500, "walk": 300}),
        config.get("metric_crs", "EPSG:25830"),
    )
    # Keep the enriched list in memory so access/optimizer sees registered centers
    # alongside OSM facilities without modifying the city bundle files.
    city.facilities = combined
    return city, combined, {"snap": snap, "official_count": len(official), "dedup_radius_m": radius_m}
