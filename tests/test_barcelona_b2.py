from collections import Counter
from pathlib import Path

import pytest
from shapely.geometry import Point

from resilience.geo.preprocess import core_polygon, to_metric
from resilience.schema import Manifest, read_json
from resilience.sources.city import load_city, load_config
from resilience.sources.manifest import sha256_file

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / 'reports/barcelona_ciutat_vella'
BASE = ROOT / 'data/processed/barcelona_ciutat_vella'
B2 = ROOT / 'data/processed/barcelona_ciutat_vella_b2'


def test_b2_layer_and_qc_preserve_provenance_and_scope():
    cfg = load_config(ROOT / 'configs/barcelona_ciutat_vella.yaml')
    qc = read_json(REPORTS / 'b2_qc.json')
    path = REPORTS / 'b2_facilities.geojson'
    features = read_json(path)['features']
    assert sha256_file(path) == qc['comparison_layer_sha256']
    props = [f['properties'] for f in features]
    assert Counter(p['facility_role'] for p in props) == qc['roles']
    assert len({p['facility_id'] for p in props}) == len(props)
    official = [f for f in features if f['properties']['facility_role'] == 'official']
    assert len(official) == 155
    core = to_metric(core_polygon(cfg), cfg['metric_crs'])
    for f in official:
        p = f['properties']
        assert core.distance(to_metric(Point(*f['geometry']['coordinates']), cfg['metric_crs'])) <= cfg['buffer_m']
        assert p['capacity'] is None and p['snap']['walk']['status'] == 'snapped'
        assert p['snap']['walk']['distance_m'] <= cfg['snap_max_m']['walk']
        assert p['source_date'] and p['license'] and p['kind'] == 'OBSERVED'
    assert sum(f['properties']['hours'] is None for f in official) == 23
    assert len(qc['quarantined_coordinate_conflicts']) == 4
    assert not {x['facility_id'] for x in qc['quarantined_coordinate_conflicts']} & {p['facility_id'] for p in props}
    assert qc['population_before'] == qc['population_after']
    Manifest.from_dict(read_json(REPORTS / 'b2_data_manifest.json'))


@pytest.mark.skipif(not (B2 / 'manifest.json').exists() or not (BASE / 'manifest.json').exists(),
                    reason='Yerel gerçek şehir paketleri gitignored')
def test_b2_normal_city_loader_keeps_proxy_and_official_baselines_separate():
    base, official = load_city(BASE), load_city(B2)
    qc = read_json(REPORTS / 'b2_qc.json')
    for name, digest in qc['shared_sha256'].items():
        assert sha256_file(BASE / name) == digest
        if name != 'facilities.geojson':
            assert sha256_file(B2 / name) == digest
    assert official.city_id == base.city_id
    assert official.population_summary('walk') == base.population_summary('walk')
    assert len(official.facilities_of('cooling_existing')) == 155
    assert all(f.source == 'OSM_proxy' for f in base.facilities_of('cooling_existing'))
    assert all(f.source != 'OSM_proxy' for f in official.facilities_of('cooling_existing'))
    assert {f.facility_id for f in official.facilities_of('cooling_candidate')} == {
        f.facility_id for f in base.facilities_of('cooling_candidate')}
