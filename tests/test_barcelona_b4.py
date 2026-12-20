from pathlib import Path
from collections import Counter

from jsonschema import Draft202012Validator
from resilience.schema import read_json

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / 'web/public/data/barcelona_ciutat_vella'
REPORTS = ROOT / 'reports/barcelona_ciutat_vella'


def test_registry_export_matches_b3_and_preserves_proxy():
    registry = WEB / 'scenarios/heat/registry'
    results = read_json(registry/'results.json')
    b3 = read_json(REPORTS/'b3_registry_results.json')
    assert results['plans'] == b3['plans']
    assert results['objective_comparison'] == b3['objective_comparison']
    assert results['roadmap'] == read_json(REPORTS/'b3_registry_roadmap.json')['plans']
    facilities = read_json(registry/'facilities.geojson')
    assert Counter(f['properties']['facility_role'] for f in facilities['features']) == results['counts']
    assert read_json(WEB/'scenarios/heat/heat/plans.json')['access_basis'] == 'osm_proxy'
    for file in registry.iterdir():
        assert file.stat().st_size < 5_000_000
        if file.suffix == '.geojson':
            Draft202012Validator(read_json(ROOT/'web/schema/geojson.schema.json')).validate(read_json(file))
    plans = read_json(registry/'plans.json')
    Draft202012Validator(read_json(ROOT/'web/schema/plans.schema.json')).validate(plans)
    # A02: both objectives are exported; population plans first.
    assert [p['weighting'] for p in plans['plans']] == ['uniform'] * 15 + ['heat_weighted'] * 15
    assert read_json(WEB.parent/'evidence/barcelona.json')['app_link']['case_id'] == 'registry'
