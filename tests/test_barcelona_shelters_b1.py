"""B1 kaynak ayrıştırması ve taşınabilir gerçek veri teslimi."""
from pathlib import Path

import pytest
import yaml
from shapely.geometry import Point

from resilience.geo.preprocess import core_polygon, to_metric
from resilience.schema import read_json
from resilience.sources.barcelona_shelters import classify, parse_detail, select_rows
from resilience.sources.manifest import sha256_file
from resilience.sources.official_facilities import load_official_facilities

ROOT = Path(__file__).resolve().parents[1]


def test_synthetic_detail_retains_calendar_prices_warnings_and_space():
    html = '''<meta property="og:title" content="SYNTHETIC test facility">
    <div class="description warning row"><div><p>Test closure</p></div></div>
    <div id="horari"><table><tbody><tr><td>Summer</td><td>Monday</td>
    <td>9–10</td><td>Free</td><td>Test note</td></tr></tbody></table></div>
    <div class="caracteristic"><ul><li>Interior</li><li>A l'aire lliure</li></ul></div>'''
    detail = parse_detail(html)
    assert detail["space_type"] == "mixed"
    assert detail["detail_warning"] == "Test closure"
    assert detail["schedule"] == [{"period": "Summer", "days": "Monday", "hours": "9–10",
                                    "price": "Free", "observations": "Test note"}]
    assert classify("Piscines", detail) == ("mixed", "municipal_detail")
    assert classify("Parcs i Jardins", {}) == ("outdoor", "municipal_typology")
    assert classify("Piscines", {}) == ("unknown", None)


def test_rejects_non_dataset_response(tmp_path):
    path = tmp_path / "synthetic.csv"
    path.write_text("<html>403 Forbidden</html>", encoding="utf-8")
    with pytest.raises(ValueError, match="beklenen alanları"):
        select_rows(path, {})


def test_delivered_shelters_are_v2_compatible_and_inside_scope():
    config = yaml.safe_load((ROOT / "configs/barcelona_ciutat_vella.yaml").read_text(encoding="utf-8"))
    path = ROOT / config["paths"]["inputs_dir"] / "b1_official_facilities.geojson"
    qc = read_json(ROOT / config["paths"]["reports_dir"] / "b1_shelter_qc.json")
    data = read_json(path)
    facilities, report = load_official_facilities(path, metric_crs=config["metric_crs"],
                                                snap_max_m=config["snap_max_m"])
    assert data["metadata"]["schema_version"] == "2"
    assert data["metadata"]["kind"] == "OBSERVED"
    assert sha256_file(path) == qc["output_sha256"]
    assert len(facilities) == qc["selected_rows"] > 0 and not report["errors"]
    core = to_metric(core_polygon(config), config["metric_crs"])
    for facility, feature in zip(facilities, data["features"]):
        props = feature["properties"]
        point = to_metric(Point(facility.lon, facility.lat), config["metric_crs"])
        assert core.distance(point) <= config["buffer_m"]
        assert core.covers(point) == props["in_core"]
        assert props["source_origin"] == "Ajuntament de Barcelona"
        assert props["detail_status"] != "coordinate_conflict"
        assert props["source_date"] and facility.capacity is None
        if props["schedule_status"] == "unknown":
            assert props["schedule"] == [] and props["hours"] is None
