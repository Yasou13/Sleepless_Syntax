"""Belgeli tesis adaptörü, ağsız SYNTHETIC kayıtlar."""

import networkx as nx
import pytest
from shapely.geometry import box

from resilience.schema import write_json
from resilience.sources.official_facilities import load_official_facilities


def feature(fid, xy, ftype="cooling_existing", **props):
    return {"type": "Feature", "geometry": {"type": "Point", "coordinates": list(xy)},
            "properties": {"facility_id": fid, "type": ftype, "kind": "SYNTHETIC",
                           "availability": "observed" if ftype == "cooling_existing" else "assumed",
                           "accessibility": "SYNTHETIC accessible", "source": "https://example.invalid/synthetic",
                           "source_date": "2000-01-01", "name": fid, "capacity": None,
                           "cost_units": 1 if ftype == "cooling_candidate" else None,
                           "active_season": "summer", "days": ["Monday"], "hours": ["10:00-17:00"], **props}}


def load(tmp_path, features, *, graph=True):
    path = tmp_path / "official_facilities.geojson"
    write_json({"type": "FeatureCollection", "features": features}, path)
    walk = nx.MultiDiGraph()
    walk.add_node("n", x=0.01, y=0.01)
    return load_official_facilities(path, graphs={"walk": walk, "drive": nx.MultiDiGraph()} if graph else None,
                                    metric_crs="EPSG:32631", snap_max_m={"drive": 500, "walk": 300},
                                    buffered_aoi=box(0, 0, 0.03, 0.03), synthetic=True)


def test_existing_candidate_and_unmatched_have_individual_snap(tmp_path):
    facilities, report = load(tmp_path, [
        feature("open", (0.01, 0.01)), feature("candidate", (0.011, 0.01), "cooling_candidate"),
        feature("far", (0.02, 0.02), "cooling_candidate", hours=None, days=None, active_season=None),
        feature("outside", (0.04, 0.04)),
    ])
    assert report["status"] == "DEGRADED" and report["rows_read"] == 4
    assert report["walk_mapped"] == 2 and report["walk_unmapped"] == 1
    assert report["invalid_rows"] == 1 and report["errors"][0]["facility_id"] == "outside"
    assert [(f.facility_id, f.walk_node_id) for f in facilities] == [
        ("open", "n"), ("candidate", "n"), ("far", None)]
    records = {r["facility_id"]: r for r in report["records"]}
    assert records["open"]["capacity"] is None and records["open"]["active_season"] == "summer"
    assert records["open"]["source_date"] == "2000-01-01"
    assert records["far"]["snap"]["walk"]["status"] == "too_far"
    assert records["far"]["hours"] is None
    assert all(r["kind"] == "SYNTHETIC" for r in records.values())


@pytest.mark.parametrize("key,value", [
    ("source", ""), ("source_date", "2000-1-1"), ("accessibility", None),
    ("availability", "unknown"), ("facility_id", ""), ("capacity", -1), ("kind", "OBSERVED"),
])
def test_missing_or_invalid_fields_are_reported(tmp_path, key, value):
    invalid = feature("broken", (0.01, 0.01))
    invalid["properties"][key] = value
    facs, report = load(tmp_path, [invalid])
    assert facs == [] and report["status"] == "MISSING"
    assert report["invalid_rows"] == 1 and report["errors"][0]["index"] == 0


def test_duplicate_and_already_open_candidates_are_excluded(tmp_path):
    facs, report = load(tmp_path, [
        feature("open", (0.01, 0.01)),
        feature("candidate_same_point", (0.01, 0.01), "cooling_candidate"),
        feature("candidate_observed", (0.011, 0.01), "cooling_candidate", availability="observed"),
        feature("dup", (0.011, 0.01), "cooling_candidate"),
        feature("dup", (0.012, 0.01), "cooling_candidate"),
    ])
    assert [f.facility_id for f in facs] == ["open"]
    assert report["invalid_rows"] == 4 and len(report["errors"]) == 4


def test_missing_graph_preserves_unknown_mapping(tmp_path):
    facs, report = load(tmp_path, [feature("open", (0.01, 0.01))], graph=False)
    assert facs[0].walk_node_id is None and report["status"] == "MISSING"
    assert report["walk_mapped"] is None and report["walk_unmapped"] is None
    assert report["records"][0]["snap"]["walk"]["status"] == "unknown"
