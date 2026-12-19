# Barcelona · Ciutat Vella girdileri

Resmî idari sınır ve iklim sığınağı kaynakları insan tarayıcı kontrolünde 403 Forbidden verdi.
`official_facilities.geojson` boş şablondur. Yalnız belgeli kayıtlar eklenir; zorunlu alanlar
şablonda ve `docs/VERI_GIRISI.md` içinde açıklanmıştır.

B-3 için OSM relation 3765380 poligonu doğrulandı ve config içine işlendi. Belediyenin resmî
tesis verisi hâlâ eksik. Yalnız açık OSM alan proxy'leri ve varsayımsal adaylar kullanılır.
Ham veri ve cache yerelde tutulur. Yeniden üretim:

```bash
python scripts/fetch_data.py --city configs/barcelona_ciutat_vella.yaml --only population
python scripts/fetch_data.py --city configs/barcelona_ciutat_vella.yaml --only osm
python scripts/build_city.py --city configs/barcelona_ciutat_vella.yaml --no-flood
python scripts/city_readiness.py --city configs/barcelona_ciutat_vella.yaml
python scripts/run_scenarios.py --city configs/barcelona_ciutat_vella.yaml --no-timesfm
python scripts/export_web.py --city configs/barcelona_ciutat_vella.yaml --out web/public/data
```
