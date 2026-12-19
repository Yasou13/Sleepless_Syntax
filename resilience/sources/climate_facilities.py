"""Acquire and normalize the official Generalitat climate-space CSV."""

from __future__ import annotations

import csv
import hashlib
import io
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests
from pyproj import Transformer
from shapely import transform as shapely_transform
from shapely.geometry import Point, box, mapping

CSV_URL = "https://terramapas.icv.gva.es/0507_EspaciosClimaticos"
CATALOG_URL = "https://dadesobertes.gva.es/dataset/catalogo-de-espacios-climaticos-de-la-comunitat-valenciana"
DEFAULT_CORE_BBOX = {"west": -0.46, "south": 39.39, "east": -0.34, "north": 39.48}
CSV_PARAMS = {"service": "WFS", "request": "GetFeature", "version": "2.0.0",
              "typename": "Catalogo", "outputformat": "csv"}
REQUIRED_COLUMNS = {"id", "codine", "municipio", "provincia", "nom_espacio_climatico",
                    "tipologia", "titularidad", "direccion_postal", "horario_publico",
                    "x_25830", "y_25830"}


class ClimateFacilitiesError(ValueError):
    """The official climate-space service could not provide usable features."""


def _download_csv(timeout: float) -> tuple[bytes, str]:
    try:
        response = requests.get(CSV_URL, params=CSV_PARAMS, timeout=timeout, verify=True)
        response.raise_for_status()
    except requests.exceptions.RequestException as exc:
        raise ClimateFacilitiesError(f"Could not retrieve official climate-space CSV: {exc}") from exc
    content = response.content
    if not content or not response.headers.get("Content-Type", "").lower().startswith("text/csv"):
        raise ClimateFacilitiesError("Official climate-space service did not return CSV")
    return content, datetime.now(timezone.utc).isoformat()


def _normalize_csv(content: bytes, *, core_bbox: dict[str, float], buffer_m: float,
                   acquired_at: str) -> dict[str, Any]:
    try:
        text = content.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text, newline=""))
        fieldnames = set(reader.fieldnames or [])
        if not REQUIRED_COLUMNS.issubset(fieldnames):
            raise ClimateFacilitiesError(f"Climate-space CSV is missing fields: {sorted(REQUIRED_COLUMNS - fieldnames)}")
        rows = list(reader)
    except (UnicodeDecodeError, csv.Error) as exc:
        raise ClimateFacilitiesError(f"Could not parse official climate-space CSV: {exc}") from exc
    if buffer_m < 0:
        raise ValueError("buffer_m must be non-negative")
    try:
        west, south, east, north = (core_bbox[key] for key in ("west", "south", "east", "north"))
    except (KeyError, TypeError) as exc:
        raise ValueError("core_bbox must contain west, south, east and north") from exc
    if west >= east or south >= north:
        raise ValueError("core_bbox bounds are invalid")

    to_utm = Transformer.from_crs("EPSG:4326", "EPSG:25830", always_xy=True)
    to_wgs84 = Transformer.from_crs("EPSG:25830", "EPSG:4326", always_xy=True)
    projected_core = shapely_transform(box(west, south, east, north), to_utm.transform,
                                       interleaved=False)
    buffered_aoi = projected_core.buffer(buffer_m)
    features: list[dict[str, Any]] = []
    invalid_coordinates = 0
    duplicate_ids: set[str] = set()
    outside_count = 0
    for row_number, row in enumerate(rows, start=2):
        try:
            x, y = float(row["x_25830"]), float(row["y_25830"])
            if not (-1_000_000 < x < 2_000_000 and 0 < y < 10_000_000):
                raise ValueError("coordinate outside plausible EPSG:25830 ranges")
        except (ValueError, TypeError, KeyError):
            invalid_coordinates += 1
            continue
        point_projected = Point(x, y)
        if not buffered_aoi.covers(point_projected):
            outside_count += 1
            continue
        facility_id = str(row.get("id", "")).strip()
        if not facility_id:
            raise ClimateFacilitiesError(f"Official facility ID is missing on CSV row {row_number}")
        if facility_id in duplicate_ids:
            raise ClimateFacilitiesError(f"Duplicate official facility ID: {facility_id}")
        duplicate_ids.add(facility_id)
        longitude, latitude = to_wgs84.transform(x, y)
        if not (-180 <= longitude <= 180 and -90 <= latitude <= 90):
            invalid_coordinates += 1
            continue
        properties = {
            "facility_id": facility_id,
            "type": "cooling_existing",
            "availability": "unknown",
            "capacity": None,
            "cost_units": None,
            "source": "Generalitat Valenciana — Catálogo de Espacios Climáticos",
            "kind": "OBSERVED",
            "municipality_code": row["codine"].strip(),
            "municipality": row["municipio"].strip(),
            "province": row["provincia"].strip(),
            "name": row["nom_espacio_climatico"].strip(),
            "typology": row["tipologia"].strip(),
            "ownership": row["titularidad"].strip(),
            "address": row["direccion_postal"].strip(),
            "source_schedule": row["horario_publico"].strip(),
            "operational_state_note": "Registration and published schedule do not establish current seasonal opening.",
        }
        features.append({"type": "Feature", "id": facility_id,
                         "geometry": mapping(Point(longitude, latitude)), "properties": properties})

    checksum = hashlib.sha256(content).hexdigest()
    return {
        "type": "FeatureCollection", "features": features,
        "metadata": {
            "provider": "Institut Cartogràfic Valencià / Generalitat Valenciana",
            "source_url": CATALOG_URL,
            "resource_url": "https://terramapas.icv.gva.es/0507_EspaciosClimaticos?request=GetFeature&service=WFS&version=2.0.0&typename=Catalogo&outputformat=csv",
            "acquired_at": acquired_at,
            "kind": "OBSERVED",
            "source_crs": "EPSG:25830",
            "crs": "EPSG:4326",
            "core_bbox": core_bbox,
            "buffer_m": buffer_m,
            "buffer_method": "Planar 3000 m buffer around core rectangle in EPSG:25830",
            "record_count_source": len(rows),
            "record_count": len(features),
            "excluded_outside_core_buffer": outside_count,
            "invalid_coordinate_count": invalid_coordinates,
            "missing_fraction": invalid_coordinates / len(rows) if rows else 0,
            "source_csv_sha256": checksum,
            "license": "Creative Commons Attribution (CC BY)",
            "availability": "unknown",
            "capacity": "unknown",
            "limitations": [
                "Official registration is not evidence of current opening or operational availability.",
                "Public phone and email columns are intentionally omitted from the processed export.",
            ],
        },
    }


def fetch_climate_facilities(*, core_bbox: dict[str, float] | None = None,
                             buffer_m: float = 3000, timeout: float = 20.0) -> dict[str, Any]:
    """Fetch official registered spaces, clipped to core AOI plus metric buffer.

    TLS verification is explicitly kept enabled. Public phone/email fields in
    the provider CSV are omitted from the normalized GeoJSON.
    """
    content, acquired_at = _download_csv(timeout)
    return _normalize_csv(content, core_bbox=core_bbox or DEFAULT_CORE_BBOX,
                          buffer_m=buffer_m, acquired_at=acquired_at)


def save_climate_facilities(path: str | Path, *, raw_path: str | Path | None = None,
                            core_bbox: dict[str, float] | None = None,
                            buffer_m: float = 3000, timeout: float = 20.0) -> dict[str, Any]:
    """Fetch, normalize and save processed GeoJSON plus optional raw source CSV."""
    content, acquired_at = _download_csv(timeout)
    collection = _normalize_csv(content, core_bbox=core_bbox or DEFAULT_CORE_BBOX,
                                buffer_m=buffer_m, acquired_at=acquired_at)
    if raw_path is not None:
        raw_destination = Path(raw_path)
        raw_destination.parent.mkdir(parents=True, exist_ok=True)
        raw_destination.write_bytes(content)
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(collection, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    return collection["metadata"]
