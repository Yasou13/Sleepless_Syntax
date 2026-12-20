"""Publish B3 artifacts as an additive, offline-compatible web scenario."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from resilience.schema import read_json, write_json
from resilience.sources.manifest import sha256_file

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / 'reports/barcelona_ciutat_vella'
WEB = ROOT / 'web/public/data/barcelona_ciutat_vella'


def update_evidence(card, data, counts):
    def fmt(v): return f'{v:,.0f}'.replace(',', '.')
    def row(t):
        return next(p for p in data['plans'] if p['basis'] == 'official_registry' and p['weighting'] == 'uniform' and p['threshold_s'] == t * 60 and p['budget_units'] == 5)
    p5,p10 = row(5),row(10)
    card['name'] = 'Barcelona · Ciutat Vella resmî serinleme erişimi ve Landsat LST/NDVI'
    card['hazard_label'] = 'Sıcak hava · resmî tesis senaryosu ve OSM proxy kıyası'
    card['local_data'].update(summary=f"Ciutat Vella çekirdeğinde {fmt(p5['before']['total_pop'])} tahmini kişi, {counts['official']} belediye kaynaklı tesis ve {counts['candidate']} varsayımsal OSM meydan adayı. El Raval istasyon gözlemleri ve Landsat 2025 LST/NDVI ile OSM 2026 yaya ağı kullanıldı.", resolution=f"{counts['official']} resmî kayıt · {counts['osm_proxy']} OSM proxy · {counts['candidate']} aday",records_verified='B1/B2 resmî ağ kayıtları ve B3 yeniden hesaplanan erişim senaryoları doğrulandı. Doğrudan belediye dağıtımı 403; Generalitat alternatifi kullanıldı.')
    result=card['result_or_gap']; result['summary']=f"5 dk, 5 senaryo biriminde nüfus planı +{fmt(p5['gain_pop_est'])} tahmini kişi; 10 dk +{fmt(p10['gain_pop_est'])}. Tüm kayıtlar kullanılabilir varsayımıyla, kapasitesiz DEGRADED senaryo."
    result['metrics']=result['metrics'][:2]+[{'label':f'Resmî tesis ek erişim ({t} dk, b=5)','value':f"+{fmt(p['gain_pop_est'])} kişi",'note':f"mevcut {fmt(p['before']['accessible_pop_est'])} → {fmt(p['after']['accessible_pop_est'])} · tahmin"} for t,p in [(5,p5),(10,p10)]]
    result['missing_for_next_step']=['Tesislerin seçilen saat ve mevsimde fiilî açıklığı, kapasite ve aday saha fizibilitesi için doğrulama bekleniyor.']
    result['claim_limit']='Belediye kaynaklı kayıtlar senaryoda kullanılabilir varsayılır; kapasite ve fiziksel serinletme etkisi bilinmez. ASPB ölüm tahmini Barcelona şehir geneline aittir.'
    card['app_link']['case_id']='registry'
    source=next(x for x in read_json(REPORT/'b2_data_manifest.json')['datasets'] if x['id']=='bcn_b1_generalitat_csv')
    card['sources']=[s for s in card['sources'] if s['title']!='Generalitat belediye kaynaklı iklim sığınakları']+[{'title':'Generalitat belediye kaynaklı iklim sığınakları','url':source['url'],'kind':source['kind'],'license':source['license'],'accessed_at':source['version'],'sha256':source['sha256'],'verified':True,'status_note':'HTTP 200; B1/B2 kayıtları'}]
    return card


def export():
    data=read_json(REPORT/'b3_registry_results.json'); manifest=read_json(REPORT/'b3_analysis_manifest.json')
    roadmap=read_json(REPORT/'b3_registry_roadmap.json'); qc=read_json(REPORT/'b2_qc.json')
    target=WEB/'scenarios/heat/registry'; target.mkdir(parents=True,exist_ok=True)
    city=read_json(WEB/'city.json'); meta={k:city[k] for k in ('schema_version','generated_at','kind','source_kinds')}; meta['kind']='SCENARIO';meta['provenance']={'source':'B2/B3 reports','input_hashes':data['inputs']}
    for name,source in [('facilities.geojson','b2_facilities.geojson'),('priority.geojson','b3_priority.geojson'),('official.geojson','b3_official_access.geojson'),('proxy.geojson','b3_proxy_comparison_access.geojson')]:
        doc=read_json(REPORT/source);doc.update(meta);doc['provenance']={'source':source,'sha256':sha256_file(REPORT/source)};write_json(doc,target/name)
    data.update(meta,counts=qc['roles'],schedule_counts=qc['official_schedule'],scope=qc['official_scope'],sources=manifest['datasets'],roadmap=roadmap['plans']);write_json(data,target/'results.json')
    # A02: the screen, plans.json and results.json share one source for both objectives. Uniform plans come
    # first, so a reader that takes the first plan for a budget and threshold still gets the population plan.
    plans=[]
    for weighting in ('uniform','heat_weighted'):
        for r in data['plans']:
            if r['basis']!='official_registry' or r['weighting']!=weighting:continue
            steps=[dict(s,geometry_ref=f'scenarios/heat/registry/facilities.geojson#{s["intervention_id"]}') for s in r['steps']]
            plans.append(dict(r,threshold_min=r['threshold_s']/60,disrupted=r['before'],steps=steps))
    write_json(dict(meta,city_id=city['city_id'],hazard='heat',scenario_id='registry',access_basis='official_registry',label='Resmî tesis senaryosu',service_type='cooling',budgets=data['budgets'],thresholds_min=data['thresholds_min'],result_label='senaryoda ek erişim kazanan tahmini nüfus',default_weighting='uniform',weightings=['uniform','heat_weighted'],plans=plans),target/'plans.json')
    city['registry_analysis']='scenarios/heat/registry/results.json';city['registry_counts']=qc['roles'];city['scenarios']['heat']=[s for s in city['scenarios']['heat'] if s['scenario_id']!='registry']+[{'scenario_id':'registry','access_basis':'official_registry','label':'Resmî tesis senaryosu','access_layer':'scenarios/heat/registry/official.geojson'}]
    existing={s['id'] for s in city['sources']};city['sources'].extend(s for s in manifest['datasets'] if s['id'].startswith('bcn_b1_') and s['id'] not in existing)
    city['files']=sorted(set(city['files'])|{f'scenarios/heat/registry/{f.name}' for f in target.iterdir()});write_json(city,WEB/'city.json')
    readiness=read_json(WEB/'readiness.json');readiness['modules']['heat']['reason']='Resmî belediye kaynaklı kayıtlar ve OSM proxy kıyası. Isı ağırlıklı (SCENARIO), kapasitesiz; açıklık, kapasite ve aday fizibilitesi bilinmiyor.';write_json(readiness,WEB/'readiness.json')
    act_path=WEB/'action_plan.json'
    if act_path.exists():
        act=read_json(act_path)
        p5=next(p for p in plans if p['threshold_min']==5 and p['budget_units']==5)
        steps=[dict(s,deadline='sıcak sezon öncesi (tarih kullanıcı tarafından belirlenir)',note=None,priority=False,scenarios=['registry']) for s in p5['steps']]
        act['generated_at']=city['generated_at']
        act['preparedness']=[{'hazard':'heat','label':'Sıcak hava · resmî serinleme merkezleri','method':'greedy','mode':'single_scenario','scenario_id':'registry','service_type':'cooling','source_kinds':meta['source_kinds'],'steps':steps,'warnings':p5.get('warnings',[])}]
        act['provenance'].update(inputs=['heat/registry'],access_basis='official_registry')
        act['totals']['per_hazard']['heat']={'budget_units':float(p5['budget_units']),'gain_pop_est':float(p5['gain_pop_est']),'spent_units':float(p5['spent_units']),'threshold_s':float(p5['threshold_s'])}
        act['totals']['spent_by_type']={'cooling_center':{'cost_units':float(p5['spent_units']),'steps':len(steps)}}
        write_json(act,act_path)
    evidence=WEB.parent/'evidence/barcelona.json';card=update_evidence(read_json(evidence),data,qc['roles']);write_json(card,evidence)
    index_path=evidence.parent/'index.json';index=read_json(index_path)
    for entry in index['cities']:
        if entry['city_id']=='barcelona':entry.update(name=card['name'],hazard_label=card['hazard_label'])
    write_json(index,index_path)


if __name__=='__main__': export()
