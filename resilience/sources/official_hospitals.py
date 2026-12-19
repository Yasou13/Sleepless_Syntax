"""Prepare the Generalitat Valenciana public-hospital inventory for a city bundle."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from shapely import wkt
from shapely.geometry import mapping, box

from resilience.geo.preprocess import to_lonlat, to_metric
from resilience.schema import ContractError, write_json

HOSPITALS_URL = (
    "https://terramapas.icv.gva.es/15_SistemaValencianoSalud?"
    "request=GetFeature&service=WFS&version=2.0.0&typename=CentrosSanitarios.Hospitales&outputformat=csv"
)
HOSPITALS_CATALOG = "https://datos.gob.es/es/catalogo/a10002983-sistema-valenciano-de-salud-centros-sanitarios-hospitales1"


def hospitals_csv_to_geojson(csv_path: str | Path, *, city_id: str, core_bbox: list[float],
                             buffer_m: float, metric_crs: str, retrieved_at: str,
                             output_path: str | Path | None = None) -> dict[str, Any]:
    """Filter the official CSV to the city+buffer and return point GeoJSON in EPSG:4326."""
    import geopandas as gpd
    import pandas as pd

    frame = pd.read_csv(csv_path)
    required = {"id", "cen_desclar", "WKT"}
    if not required <= set(frame.columns):
        raise ContractError(f"hospital CSV required columns missing: {sorted(required - set(frame.columns))}")
    try:
        frame["geometry"] = frame["WKT"].map(wkt.loads)
    except Exception as exc:
        raise ContractError(f"hospital CSV WKT parse failed: {exc}") from exc
    gdf = gpd.GeoDataFrame(frame, geometry="geometry", crs="EPSG:25830").to_crs(metric_crs)
    aoi = to_metric(box(*map(float, core_bbox)), metric_crs).buffer(float(buffer_m))
    gdf = gdf[gdf.geometry.notna() & gdf.geometry.apply(aoi.covers)].copy().to_crs("EPSG:4326")
    features = []
    for _, row in gdf.sort_values("id", key=lambda col: col.astype(str)).iterrows():
        geom = to_lonlat(row.geometry, "EPSG:4326")
        name = str(row.get("cen_desclar") or "Generalitat public hospital").strip()
        features.append({"type": "Feature", "id": f"gva_hospital_{row['id']}",
                         "properties": {"facility_id": f"gva_hospital_{row['id']}", "type": "hospital",
                                        "name": name, "availability": "unknown", "capacity": None,
                                        "cost_units": None, "source": "Generalitat Valenciana · CC BY",
                                        "source_record_id": str(row["id"]),
                                        "operational_status_note": "location inventory; event-time status unknown"},
                         "geometry": mapping(geom)})
    fc = {"type": "FeatureCollection", "metadata": {
        "kind": "OBSERVED", "source_id": "gv_svs_public_hospitals", "source": HOSPITALS_CATALOG,
        "url": HOSPITALS_URL, "license": "CC BY 4.0", "input_crs": "EPSG:25830",
        "output_crs": "EPSG:4326", "city_id": city_id, "retrieved_at": retrieved_at,
        "feature_count": len(features),
        "limitations": ["public-hospital location inventory; not historical operational status or capacity"]},
        "features": features}
    if output_path is not None:
        write_json(fc, output_path)
    return fc
