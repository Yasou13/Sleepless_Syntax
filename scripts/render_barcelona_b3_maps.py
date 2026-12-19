"""Build the offline, selectable B3 access map and output provenance manifest."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from resilience.schema import dumps_strict, read_json, write_json
from resilience.sources.city import load_config
from resilience.sources.manifest import sha256_file


TEMPLATE = '''<!doctype html>
<html lang="tr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Ciutat Vella — Serinlemeye yaya erişimi</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f5f6f8;color:#152b39;font:15px system-ui,sans-serif}main{max-width:1250px;margin:auto;padding:24px}h1{font-size:26px;margin:0 0 6px}h2{font-size:18px;margin:0 0 4px}p{margin:8px 0;line-height:1.4}.notice{color:#425869;max-width:1050px}.controls,.legend{display:flex;flex-wrap:wrap;align-items:center;gap:12px;margin:16px 0}.controls label{font-weight:600}select{font:inherit;border:1px solid #91a2ae;border-radius:5px;padding:7px 10px;background:white}.cards{display:grid;grid-template-columns:1fr 1fr;gap:14px}.card{min-width:0;background:white;border:1px solid #bcc8d0;border-radius:8px;padding:14px}.metric{font-size:18px;font-weight:650}.sub{color:#425869;font-size:13px}canvas{display:block;width:100%;height:auto;background:#e9eff2;border-radius:4px}footer{margin-top:12px;font-size:12px;color:#425869}.dot{display:inline-block;width:12px;height:12px;border-radius:50%;margin-right:5px;vertical-align:-1px}.high{border:2px solid #d89300;background:white}.existing{background:#17764d}.gained{background:#1667b7}.inaccessible{background:#b63b37}.unmapped{background:#777}@media(max-width:780px){main{padding:14px}.cards{grid-template-columns:1fr}.controls{gap:8px}}
</style>
<main><h1>Ciutat Vella · Serinlemeye yaya erişimi</h1>
<p class="notice">SCENARIO · Kapasitesiz tahmini erişim. 2026 tesis kayıtları ve OSM ağı ile 2025 WorldPop ve Landsat yüzey sıcaklığı. Mevcut tesisler senaryoda kullanılabilir varsayılmıştır.</p>
<div class="controls"><label for="threshold">Yürüme süresi</label><select id="threshold"></select><label for="budget">Bütçe (senaryo birimi)</label><select id="budget"></select><label for="mode">Öncelik</label><select id="mode"><option value="uniform">Nüfus</option><option value="heat_weighted">LST/NDVI</option></select></div>
<div class="legend"><span><i class="dot existing"></i>Mevcut erişim</span><span><i class="dot gained"></i>Ek erişim</span><span><i class="dot inaccessible"></i>Erişemiyor</span><span><i class="dot unmapped"></i>Ağa eşlenemedi</span><span><i class="dot high"></i>Yüksek ısı önceliği</span><span>＋ Seçilen müdahale adayı</span></div>
<div class="cards"><section class="card"><h2>Resmî tesis senaryosu</h2><div class="metric" id="official-metric"></div><div class="sub" id="official-detail"></div><canvas id="official-map" width="680" height="540" aria-label="Resmî tesis erişim haritası"></canvas></section><section class="card"><h2>OSM proxy senaryosu</h2><div class="metric" id="proxy-metric"></div><div class="sub" id="proxy-detail"></div><canvas id="proxy-map" width="680" height="540" aria-label="OSM proxy erişim haritası"></canvas></section></div>
<p id="cell-info" class="sub" aria-live="polite">Bir nüfus hücresinin ayrıntısını görmek için haritada üzerine gelin.</p>
<footer>Noktalar WorldPop çekirdek talep hücresi merkezleridir. Turuncu çember senaryoda yüksek ısı önceliğidir (w ≥ 1,5). LST yüzey sıcaklığıdır; ısı ağırlıklı kapsama birimsizdir. Kaynaklar: © OpenStreetMap contributors (ODbL 1.0), WorldPop (CC BY 4.0), USGS Landsat, Generalitat de Catalunya, Ajuntament de Barcelona. Tesis ve maliyet sınırlamaları B3 kanıt raporunda.</footer></main>
<script id="data" type="application/json">__DATA__</script>
<script>
const data=JSON.parse(document.getElementById('data').textContent), fmt=new Intl.NumberFormat('tr-TR',{maximumFractionDigits:1});
const controls={threshold:document.querySelector('#threshold'),budget:document.querySelector('#budget'),mode:document.querySelector('#mode')};
for(const t of data.thresholds){controls.threshold.add(new Option(t+' dk',t))}for(const b of data.budgets){controls.budget.add(new Option(b,b))}controls.budget.value='5';
const colors={existing:'#17764d',gained:'#1667b7',inaccessible:'#b63b37',unmapped:'#777'};
const polys=data.core.type==='Polygon'?[data.core.coordinates]:data.core.coordinates, coords=polys.flat(2);
const xs=coords.map(p=>p[0]),ys=coords.map(p=>p[1]),xmin=Math.min(...xs),xmax=Math.max(...xs),ymin=Math.min(...ys),ymax=Math.max(...ys),cos=Math.cos((ymin+ymax)/2*Math.PI/180);
function projector(canvas){const w=canvas.width,h=canvas.height,pad=25,s=Math.min((w-2*pad)/((xmax-xmin)*cos),(h-2*pad)/(ymax-ymin));return p=>[w/2+(p[0]-(xmin+xmax)/2)*cos*s,h/2-(p[1]-(ymin+ymax)/2)*s]}
function draw(name,basis){const canvas=document.getElementById(name+'-map'),ctx=canvas.getContext('2d'),project=projector(canvas),key=[controls.threshold.value,controls.budget.value,controls.mode.value].join('|'),row=data.rows.find(r=>r.basis===basis&&r.key===key);ctx.clearRect(0,0,canvas.width,canvas.height);ctx.fillStyle='#eef1e9';ctx.strokeStyle='#6d7e83';ctx.lineWidth=1.4;
for(const poly of polys){ctx.beginPath();for(const ring of poly){ring.forEach((p,i)=>{const [x,y]=project(p);if(i===0)ctx.moveTo(x,y);else ctx.lineTo(x,y)});ctx.closePath()}ctx.fill('evenodd');ctx.stroke()}
const points=[];for(const f of data.maps[basis]){const p=f.p,[x,y]=project(f.xy),status=p.access_by_plan[key],radius=3.0;ctx.beginPath();ctx.arc(x,y,radius,0,Math.PI*2);ctx.fillStyle=colors[status]||'#777';ctx.fill();if(p.high_priority===true){ctx.strokeStyle='#d89300';ctx.lineWidth=1.4;ctx.stroke()}points.push({x,y,p,status})}
for(const fid of row.chosen_ids){const c=data.candidates[fid];if(!c)continue;const [x,y]=project(c);ctx.strokeStyle='#14293a';ctx.lineWidth=3.5;ctx.beginPath();ctx.moveTo(x-6,y);ctx.lineTo(x+6,y);ctx.moveTo(x,y-6);ctx.lineTo(x,y+6);ctx.stroke()}
document.getElementById(name+'-metric').textContent=fmt.format(row.after_pop)+' tahmini kişi erişiyor';document.getElementById(name+'-detail').textContent='Ek erişim '+fmt.format(row.gain_pop)+' kişi · Erişemeyen '+fmt.format(row.inaccessible)+' kişi · Isı ağırlıklı ek kapsama '+fmt.format(row.heat_gain)+' birim';canvas.onmousemove=e=>{const b=canvas.getBoundingClientRect(),x=(e.clientX-b.left)*canvas.width/b.width,y=(e.clientY-b.top)*canvas.height/b.height;let best=null,d=12;for(const p of points){const dist=Math.hypot(p.x-x,p.y-y);if(dist<d){d=dist;best=p}}if(best){const labels={existing:'Mevcut erişim',gained:'Ek erişim',inaccessible:'Erişemiyor',unmapped:'Ağa eşlenemedi'};document.getElementById('cell-info').textContent=best.p.cell_id+' · '+labels[best.status]+' · '+fmt.format(best.p.pop_est)+' tahmini kişi · ısı ağırlığı '+fmt.format(best.p.heat_weight)+(best.p.heat_flag?' · eksik ısı girdisi':'')}};
}function render(){draw('official','official_registry');draw('proxy','osm_proxy')}for(const c of Object.values(controls))c.addEventListener('change',render);render();
</script></html>'''


def render(cfg: dict) -> None:
    reports = Path(cfg["paths"]["reports_dir"])
    base = Path(cfg["paths"]["processed_dir"])
    results = read_json(reports / "b3_registry_results.json")
    tiles = {basis: [{"xy": f["geometry"]["coordinates"], "p": f["properties"]} for f in read_json(reports / name)["features"]]
             for basis, name in (("official_registry", "b3_official_access.geojson"), ("osm_proxy", "b3_proxy_comparison_access.geojson"))}
    candidates = {f["properties"]["facility_id"]: f["geometry"]["coordinates"] for f in read_json(reports / "b3_interventions.geojson")["features"]}
    data = {"core": read_json(base / "core.geojson")["features"][0]["geometry"], "maps": tiles, "candidates": candidates,
            "thresholds": results["thresholds_min"], "budgets": results["budgets"],
            "rows": [{"basis": r["basis"], "key": f"{r['threshold_s']/60:g}|{r['budget_units']:g}|{r['weighting']}",
                      "after_pop": r["after"]["accessible_pop_est"], "gain_pop": r["gain_pop_est"],
                      "inaccessible": r["after"]["inaccessible_mapped_pop_est"], "heat_gain": r["reference_heat_gain_units"],
                      "chosen_ids": r["chosen_ids"]} for r in results["plans"]]}
    html = TEMPLATE.replace("__DATA__", dumps_strict(data, indent=None, separators=(",", ":")).replace("</", "<\\/"))
    (reports / "b3_access_maps.html").write_text(html, encoding="utf-8", newline="\n")
    src = read_json(reports / "b2_data_manifest.json")
    names = ["b3_registry_results.json", "b3_registry_sensitivity.json", "b3_registry_roadmap.json", "b3_official_access.geojson",
             "b3_proxy_comparison_access.geojson", "b3_priority.geojson", "b3_interventions.geojson", "b3_access_maps.html"]
    manifest = {"schema_version": "2", "city_id": cfg["city_id"], "kind": "SCENARIO", "source_kinds": results["source_kinds"],
        "status": "DEGRADED", "crs": "EPSG:4326", "metric_crs": cfg["metric_crs"], "core_bbox": cfg["core_bbox"],
        "buffer_m": cfg["buffer_m"], "population_year": src["population_year"], "datasets": src["datasets"],
        "input_hashes": results["inputs"], "assumptions": results["assumptions"], "outputs": []}
    for name in names:
        path = reports / name
        if path.stat().st_size > 5_000_000:
            raise ValueError(f"Output exceeds 5 MB: {name}")
        resolution = ("100 m heat grid polygons" if name == "b3_priority.geojson" else
                      "per OSM square" if name == "b3_interventions.geojson" else
                      "per WorldPop demand cell center" if name.endswith("geojson") else "scenario / plan / method")
        manifest["outputs"].append({"id": name, "file": name, "url": None,
            "version": "2025 WorldPop/Landsat, 2026 OSM and official registry; B3 scenario grid",
            "units": "estimated people, dimensionless priority units, scenario cost units; geographic coordinates in degrees",
            "resolution": resolution, "sha256": sha256_file(path), "bytes": path.stat().st_size,
            "kind": "SCENARIO", "source_kinds": results["source_kinds"],
            "crs": "EPSG:4326" if name.endswith(("geojson", "html")) else None,
            "license": "Derived; source attribution and conditions in datasets", "status": "derived",
            "limitations": results["assumptions"]})
    write_json(manifest, reports / "b3_analysis_manifest.json")
    master_path = reports / "data_manifest.json"
    master = read_json(master_path)
    master["b3_official_access_analysis"] = {"status": manifest["status"], "analysis_status": "MET",
        "manifest": "reports/barcelona_ciutat_vella/b3_analysis_manifest.json", "manifest_sha256": sha256_file(reports / "b3_analysis_manifest.json"),
        "results": "reports/barcelona_ciutat_vella/b3_registry_results.json", "results_sha256": sha256_file(reports / "b3_registry_results.json"),
        "sensitivity": "reports/barcelona_ciutat_vella/b3_registry_sensitivity.json", "roadmap": "reports/barcelona_ciutat_vella/b3_registry_roadmap.json",
        "map": "reports/barcelona_ciutat_vella/b3_access_maps.html", "primary_plans": len(results["plans"]),
        "sensitivity_plans": len(read_json(reports / "b3_registry_sensitivity.json")["plans"]),
        "source_kinds": results["source_kinds"], "legacy_proxy_retained": True}
    write_json(master, master_path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--city", default="configs/barcelona_ciutat_vella.yaml")
    args = parser.parse_args()
    render(load_config(args.city))
