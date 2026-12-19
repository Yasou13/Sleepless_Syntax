"""B1 tesislerini mevcut yaya paketinden resmî tesis senaryosu varyantına aktarır."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import replace
from pathlib import Path
import shutil
import sys

from shapely.geometry import Point, shape

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from resilience.geo.preprocess import buffered_polygons, core_polygon, to_metric
from resilience.schema import Manifest, read_json, validate_city, write_json
from resilience.sources.city import load_city, load_config
from resilience.sources.manifest import sha256_file
from resilience.sources.official_facilities import load_official_facilities

SHARED_FILES = ('core.geojson', 'demand.geojson', 'drive.graphml', 'walk.graphml')


def integrate(cfg: dict, out: Path) -> dict:
    base = Path(cfg['paths']['processed_dir'])
    reports = Path(cfg['paths']['reports_dir'])
    source = Path(cfg['paths']['inputs_dir']) / 'b1_official_facilities.geojson'
    if out.resolve() == base.resolve() or base.resolve() in out.resolve().parents:
        raise ValueError('B2 çıktı yolu bağımsız bir paket olmalı')
    city = load_city(base)
    manifest = read_json(base / 'manifest.json')
    audit = read_json(reports / 'b1_data_manifest.json')
    source_info = next(x for x in audit['datasets'] if x['id'] == 'bcn_b1_verified_local_facilities')
    if sha256_file(source) != source_info['sha256']:
        raise ValueError('B1 girdi SHA-256 uyuşmazlığı')
    hashes = {name: sha256_file(base / name) for name in (*SHARED_FILES, 'facilities.geojson')}
    if any(d['sha256'] != hashes[d['id']] for d in manifest['datasets'] if d['id'] in hashes):
        raise ValueError('Mevcut paket dosyaları manifest ile uyuşmuyor')
    core = core_polygon(cfg)
    metric_core = to_metric(core, cfg['metric_crs'])
    if not shape(city.core['features'][0]['geometry']).equals(core):
        raise ValueError('Config ve paket çekirdek geometrisi uyuşmuyor')
    if city.city_id != cfg['city_id'] or city.manifest.buffer_m != cfg['buffer_m']:
        raise ValueError('Şehir veya tampon uyuşmazlığı')
    _, buffer_ll = buffered_polygons(cfg)
    official, qc = load_official_facilities(source, graphs={'walk': city.walk, 'drive': city.drive},
        metric_crs=cfg['metric_crs'], snap_max_m=cfg['snap_max_m'], buffered_aoi=buffer_ll)
    if not official:
        raise ValueError(f'Geçerli resmî tesis yok: {qc["reason"]}')
    source_features = read_json(source)['features']
    official_features = []
    groups = defaultdict(list)
    for f in official:
        groups[(f.lon, f.lat)].append(f.facility_id)
    for f, record in zip(official, qc['records']):
        feature = source_features[record['index']]
        p = feature['properties']
        distance = metric_core.distance(to_metric(Point(f.lon, f.lat), cfg['metric_crs']))
        if distance > cfg['buffer_m'] or p['in_core'] != core.covers(Point(f.lon, f.lat)):
            raise ValueError(f'B1 kapsam uyuşmazlığı: {f.facility_id}')
        if p['type'] != 'cooling_existing' or p.get('capacity') is not None or p.get('detail_status') == 'coordinate_conflict':
            raise ValueError(f'B1 tesis türü veya kapasite/konum sözleşmesi: {f.facility_id}')
        p.update(facility_role='official', drive_node_id=f.drive_node_id, walk_node_id=f.walk_node_id,
                 snap=record['snap'], schedule_status='published' if p.get('hours') else 'unknown',
                 co_located_facility_ids=sorted(groups[(f.lon, f.lat)]), access_model='uncapacitated')
        official_features.append(feature)
    proxy_features = read_json(base / 'facilities.geojson')['features']
    official_nodes = {f.walk_node_id for f in official if f.walk_node_id is not None}
    for feature in proxy_features:
        p = feature['properties']
        p.update(facility_role='candidate' if p['type'] == 'cooling_candidate' else 'osm_proxy',
                 license='ODbL 1.0, © OpenStreetMap contributors', schedule_status='unknown',
                 shares_official_walk_node=p['walk_node_id'] in official_nodes, access_model='uncapacitated')
        if not buffer_ll.covers(shape(feature['geometry'])):
            raise ValueError(f'OSM tesis tampon dışında: {p["facility_id"]}')
    candidates = [f for f in city.facilities if f.type == 'cooling_candidate']
    active_features = official_features + [f for f in proxy_features if f['properties']['facility_role'] == 'candidate']
    metadata = {'schema_version': '2', 'city_id': city.city_id, 'crs': 'EPSG:4326', 'metric_crs': cfg['metric_crs'],
                'kind': 'SCENARIO', 'source_kinds': ['OBSERVED', 'SCENARIO'], 'status': 'DEGRADED',
                'access_model': 'uncapacitated', 'buffer_m': cfg['buffer_m']}
    active = {'type': 'FeatureCollection', 'metadata': metadata | {'access_basis': 'official_registry'}, 'features': active_features}
    combined = {'type': 'FeatureCollection', 'metadata': metadata | {'access_basis': 'comparison_layer'},
                'features': official_features + proxy_features}
    ids = [f['properties']['facility_id'] for f in combined['features']]
    if len(ids) != len(set(ids)):
        raise ValueError('Tesis kimliği çakışması')
    validate_city(replace(city, facilities=official + candidates))
    population = city.population_summary('walk')
    if any(c.in_core != core.covers(Point(c.lon, c.lat)) for c in city.demand):
        raise ValueError('Nüfus hücresi çekirdek üyeliği uyuşmuyor')
    out.mkdir(parents=True, exist_ok=True)
    for name in SHARED_FILES:
        shutil.copyfile(base / name, out / name)
        if sha256_file(out / name) != hashes[name]:
            raise ValueError(f'Paket kopyası uyuşmuyor: {name}')
    write_json(active, out / 'facilities.geojson')
    layer = reports / 'b2_facilities.geojson'
    write_json(combined, layer)
    manifest['datasets'] = [d for d in manifest['datasets'] if d['id'] != 'facilities.geojson']
    existing = {d['id'] for d in manifest['datasets']}
    manifest['datasets'].extend(d for d in audit['datasets'] if d['id'] not in existing)
    manifest['datasets'].append({'id': 'facilities.geojson', 'url': source_info['url'], 'version': source_info['version'],
        'units': 'degrees, facility records', 'resolution': 'Point', 'crs': 'EPSG:4326', 'kind': 'SCENARIO',
        'source_kinds': ['OBSERVED', 'SCENARIO'], 'license': source_info['license'] + '; ODbL 1.0',
        'sha256': sha256_file(out / 'facilities.geojson'), 'status': 'derived',
        'limitations': ['Resmî kayıtlar + aynı OSM müdahale adayları; proxy mevcut tesisler ayrı karşılaştırma paketinde.',
                        'Açıklık takvimi uygulanmadı; kapasite bilinmiyor.']})
    manifest['notes'].append('B2: 2026 resmî kayıtları, 2025 WorldPop ve mevcut OSM yaya ağı; saatler gözlem metni, erişim senaryosu varsayımsal.')
    manifest['source_kinds'] = ['OBSERVED', 'MODEL_ESTIMATE', 'SCENARIO']
    Manifest.from_dict(manifest)
    write_json(manifest, out / 'manifest.json')
    verified = load_city(out)
    if verified.population_summary('walk') != population:
        raise ValueError('Nüfus korunumu başarısız')
    conflicts = read_json(reports / 'b1_coordinate_conflicts.geojson')['features']
    result = {'kind': 'SCENARIO', 'source_kinds': manifest['source_kinds'], 'status': 'DEGRADED',
        'population_before': population, 'population_after': verified.population_summary('walk'),
        'population_cells': len(city.demand), 'core_cells': len(city.core_demand()),
        'population_outside_core': sum(c.pop_est for c in city.demand if not c.in_core),
        'graph_nodes': city.walk.number_of_nodes(), 'graph_edges': city.walk.number_of_edges(),
        'shared_sha256': hashes, 'official_input_sha256': source_info['sha256'],
        'active_facilities_sha256': sha256_file(out / 'facilities.geojson'), 'comparison_layer_sha256': sha256_file(layer),
        'roles': dict(Counter(f['properties']['facility_role'] for f in combined['features'])),
        'official_scope': dict(Counter(f['properties']['scope'] for f in official_features)),
        'official_space_type': dict(Counter(f['properties']['space_type'] for f in official_features)),
        'official_schedule': dict(Counter(f['properties']['schedule_status'] for f in official_features)),
        'official_unknown_hours_ids': [f['properties']['facility_id'] for f in official_features if f['properties']['schedule_status'] == 'unknown'],
        'co_located_groups': [sorted(v) for v in groups.values() if len(v) > 1],
        'candidate_shared_official_node': [f['properties']['facility_id'] for f in proxy_features if f['properties']['facility_role'] == 'candidate' and f['properties']['shares_official_walk_node']],
        'quarantined_coordinate_conflicts': [{'facility_id': f['properties']['facility_id'], 'name': f['properties']['name'],
             'delta_m': f['properties']['detail_coordinate_delta_m']} for f in conflicts],
        'official_validation': qc, 'access_model': 'uncapacitated'}
    write_json(result, reports / 'b2_qc.json')
    write_json(manifest, reports / 'b2_data_manifest.json')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--city', default='configs/barcelona_ciutat_vella.yaml')
    parser.add_argument('--out', type=Path, default=Path('data/processed/barcelona_ciutat_vella_b2'))
    args = parser.parse_args()
    qc = integrate(load_config(args.city), args.out)
    print({k: qc[k] for k in ('roles', 'official_scope', 'official_schedule', 'population_after', 'status')})
