import json
from pathlib import Path

import networkx as nx
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin
from shapely.geometry import box, mapping

from resilience.hazards.population_focus import focus_population_on_polygon, summarize_access_impact
from resilience.schema import CityBundle, DemandCell, Facility, Manifest, SCHEMA_VERSION


def test_population_focus_area_weights_boundary_cells(tmp_path: Path):
    raster_path = tmp_path / "population.tif"
    with rasterio.open(raster_path, "w", driver="GTiff", height=1, width=2, count=1,
                       dtype="float32", crs="EPSG:4326", transform=from_origin(0, 1, 1, 1)) as dst:
        dst.write(np.asarray([[100, 200]], dtype="float32"), 1)
    extent_path = tmp_path / "aoi.geojson"
    extent_path.write_text(json.dumps({
        "type": "FeatureCollection", "metadata": {"kind": "OBSERVED", "source_id": "test_aoi",
                                                     "locality": "test"},
        "features": [{"type": "Feature", "properties": {"layer": "analysis_aoi03"},
                      "geometry": mapping(box(0, 0, 0.25, 1))}],
    }), encoding="utf-8")
    demand = [
        DemandCell("wp_0_0", 100, 0.5, 0.5, True, "a", "a", {"drive": "snapped", "walk": "snapped"}),
        DemandCell("wp_0_1", 200, 1.5, 0.5, True, "b", "b", {"drive": "snapped", "walk": "snapped"}),
        DemandCell("wp_0_2", 50, 2.5, 0.5, False, "c", "c", {"drive": "snapped", "walk": "snapped"}),
    ]
    city = CityBundle(
        Manifest(SCHEMA_VERSION, "test", [0, 0, 3, 1], "EPSG:4326", 2025, []),
        nx.MultiDiGraph(), nx.MultiDiGraph(), demand,
        [Facility("gva_hospital_1", "hospital", 0.5, 0.5, None, None, "unknown", None, None, "Generalitat")],
        {"type": "FeatureCollection", "features": []},
    )

    focused, meta = focus_population_on_polygon(city, extent_path, raster_path, metric_crs="EPSG:25830")

    assert 24 <= focused.demand[0].pop_est <= 26
    assert focused.demand[1].pop_est == 0
    assert focused.demand[2].pop_est == 50  # non-core value remains outside the focus calculation
    assert meta["kind"] == "OBSERVED"
    assert meta["total_population_est"] == pytest.approx(focused.demand[0].pop_est)
    assert len(focused.facilities) == 1 and focused.facilities[0].availability == "assumed"
    assert city.demand[0].pop_est == 100  # source city is immutable for this planning view


def test_population_focus_rejects_unobserved_polygon(tmp_path: Path):
    raster_path = tmp_path / "population.tif"
    with rasterio.open(raster_path, "w", driver="GTiff", height=1, width=1, count=1,
                       dtype="float32", crs="EPSG:4326", transform=from_origin(0, 1, 1, 1)) as dst:
        dst.write(np.asarray([[100]], dtype="float32"), 1)
    extent_path = tmp_path / "synthetic.geojson"
    extent_path.write_text(json.dumps({
        "type": "FeatureCollection", "metadata": {"kind": "SYNTHETIC"},
        "features": [{"type": "Feature", "properties": {}, "geometry": mapping(box(0, 0, 1, 1))}],
    }), encoding="utf-8")
    city = CityBundle(
        Manifest(SCHEMA_VERSION, "test", [0, 0, 1, 1], "EPSG:4326", 2025, []),
        nx.MultiDiGraph(), nx.MultiDiGraph(), [], [], {"type": "FeatureCollection", "features": []},
    )

    with pytest.raises(ValueError, match="must be OBSERVED"):
        focus_population_on_polygon(city, extent_path, raster_path, metric_crs="EPSG:25830")


def test_summarize_access_impact_reports_delay_and_no_route_separately():
    before = {"cell_access": {
        "a": {"pop_est": 10.0, "travel_time_s": 100.0},
        "b": {"pop_est": 20.0, "travel_time_s": 50.0},
    }}
    disrupted = {"cell_access": {
        "a": {"pop_est": 10.0, "travel_time_s": 160.0},
        "b": {"pop_est": 20.0, "travel_time_s": None},
    }}
    after = {"cell_access": {
        "a": {"pop_est": 10.0, "travel_time_s": 120.0},
        "b": {"pop_est": 20.0, "travel_time_s": 80.0},
    }}

    result = summarize_access_impact(before, disrupted, after)

    assert result["population_est"] == 30.0
    assert result["slower_route_population_est"] == 10.0
    assert result["additional_travel_time_person_minutes_est"] == 10.0
    assert result["no_route_population_est"] == 20.0
    assert result["reconnected_population_est"] == 20.0
    assert result["reduced_travel_time_person_minutes_est"] == pytest.approx(6.6666667)
