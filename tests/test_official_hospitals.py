from __future__ import annotations

import pandas as pd
from shapely.geometry import Point

from resilience.geo.preprocess import to_metric
from resilience.sources.official_hospitals import hospitals_csv_to_geojson


def test_hospital_csv_is_projected_filtered_and_status_is_unknown(tmp_path):
    inside = to_metric(Point(-0.40, 39.44), "EPSG:25830")
    outside = to_metric(Point(-0.40, 39.60), "EPSG:25830")
    source = tmp_path / "hospitals.csv"
    pd.DataFrame([
        {"id": 10, "cen_desclar": "Hospital interior", "WKT": inside.wkt},
        {"id": 11, "cen_desclar": "Hospital exterior", "WKT": outside.wkt},
    ]).to_csv(source, index=False)
    result = hospitals_csv_to_geojson(source, city_id="tiny", core_bbox=[-0.43, 39.42, -0.37, 39.46],
                                      buffer_m=1000, metric_crs="EPSG:25830", retrieved_at="2026-12-19T00:00:00Z")
    assert len(result["features"]) == 1
    feature = result["features"][0]
    assert feature["id"] == "gva_hospital_10"
    assert feature["properties"]["availability"] == "unknown"
    assert result["metadata"]["kind"] == "OBSERVED"
    assert result["metadata"]["license"] == "CC BY 4.0"
