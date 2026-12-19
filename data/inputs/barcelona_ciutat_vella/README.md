# Barcelona · Ciutat Vella girdileri

**B1 (19 Aralık 2026):** `b1_official_facilities.geojson` B2 için belediye kaynaklı,
doğrulanmış 155 kayıt içerir (53 çekirdek, 102 tampon). Kaynak Generalitat'ın açık
veri CSV'si ve belediyenin kamuya açık tesis detaylarıdır. Çalışma saatleri/aktif
dönem eksik olduğunda null kalır. B1 kanıtı ve kullanım yönergesi [raporda](../../../reports/barcelona_ciutat_vella/b1_evidence.md).

`official_facilities.geojson` mevcut şablondur. Ayrı B1 dosyası, OSM proxy senaryosuyla
karşılaştırmayı mümkün kılar. B2 dosyayı `load_official_facilities` ile açıkça yüklemelidir.

**B2 entegrasyonu:** `python scripts/integrate_barcelona_b2.py` mevcut OSM paketinden
`data/processed/barcelona_ciutat_vella_b2/` varyantını üretir. Ortak `load_city` bu dizini
doğrudan kabul eder. Orijinal config ve OSM paketi karşılaştırma için kullanılır.
[B2 raporu](../../../reports/barcelona_ciutat_vella/b2_evidence.md).

**B3 erişim ve optimizasyon:** `python scripts/run_barcelona_b3.py` ve
`python scripts/render_barcelona_b3_maps.py` komutları iki şehir paketini aynı 97 adayla
karşılaştırır. [B3 raporu](../../../reports/barcelona_ciutat_vella/b3_registry_evidence.md) ve
[çevrimdışı haritalar](../../../reports/barcelona_ciutat_vella/b3_access_maps.html).

B-3 için OSM relation 3765380 poligonu doğrulandı ve config içine işlendi. Mevcut B-3
hesapları açık OSM alan proxy'leri ve varsayımsal adaylar kullanır. Belediyenin doğrudan
Open Data dağıtımı ve resmî idari sınır dosyası erişim engeli nedeniyle eksiktir.
Ham veri ve cache yerelde tutulur. Yeniden üretim:

```bash
python scripts/fetch_data.py --city configs/barcelona_ciutat_vella.yaml --only population
python scripts/fetch_data.py --city configs/barcelona_ciutat_vella.yaml --only osm
python scripts/build_city.py --city configs/barcelona_ciutat_vella.yaml --no-flood
python scripts/city_readiness.py --city configs/barcelona_ciutat_vella.yaml
python scripts/run_scenarios.py --city configs/barcelona_ciutat_vella.yaml --no-timesfm
python scripts/export_web.py --city configs/barcelona_ciutat_vella.yaml --out web/public/data
```
