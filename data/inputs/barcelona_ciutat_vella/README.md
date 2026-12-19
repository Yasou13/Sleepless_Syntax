# Barcelona · Ciutat Vella girdileri

Resmî idari sınır ve iklim sığınağı kaynakları insan tarayıcı kontrolünde 403 Forbidden verdi.
`official_facilities.geojson` boş şablondur. Yalnız belgeli kayıtlar eklenir; zorunlu alanlar
şablonda ve `docs/VERI_GIRISI.md` içinde açıklanmıştır.

Onaylı çekirdek AOI olmadan şehir verisi indirilmez veya hesaplanmaz. Onaylı EPSG:4326
pilot dikdörtgeni sağlanırsa config içindeki `core_bbox` doldurulur ve şu komutlar çalıştırılır:

```bash
python scripts/fetch_data.py --city configs/barcelona_ciutat_vella.yaml --only population
python scripts/fetch_data.py --city configs/barcelona_ciutat_vella.yaml --only osm
python scripts/build_city.py --city configs/barcelona_ciutat_vella.yaml --no-flood
python scripts/city_readiness.py --city configs/barcelona_ciutat_vella.yaml
```
