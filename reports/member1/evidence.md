# Kişi 1 — Kanıt raporu (valencia_south)

Çalıştırma: 2026-12-18, bulut geliştirme ortamı (Python 3.12, OSMnx 2.2.0, rasterio 1.5.2,
geopandas 1.2.1, shapely 2.2.0). Ayrıntılı günlük: `fetch_log.json`, `qc_report.json`, `data_manifest.json`.

## Özet

Kod, testler ve komutlar tamam. **Gerçek veri bu ortamda indirilemedi**: ortamın ağ politikası
WorldPop, Copernicus EMS, Overpass ve Geofabrik adreslerine bağlantıyı reddetti (proxy, HTTP 403,
"no rule or network setting allows this host"). Engel aşılmaya çalışılmadı; sahte veri üretilmedi.
Bu yüzden València paketi ve València sel senaryosu **üretilmedi**. Aynı komutlar bu adreslere erişimi
olan bir makinede çalıştırıldığında paketi üretir (bkz. "Yeniden üretim").

## İndirme denemeleri (`fetch_log.json`)

| kaynak | URL | sonuç | sha256 | not |
|---|---|---|---|---|
| WorldPop 2025 100 m (pencere, `/vsicurl/`) | data.worldpop.org/…/esp_pop_2025_CN_100m_R2025A_v1.tif | failed | — | `CURL error: CONNECT tunnel failed, response 403` |
| WorldPop 2025 100 m (tam dosya, 3 deneme) | aynı | failed | — | ProxyError, tünel 403 |
| Nüfus fallback (1 km / GHSL) | — | skipped | — | config'te doğrulanmış URL yok |
| OSM drive (OSMnx/Overpass) | overpass-api.de/api | failed | — | ProxyError, tünel 403 |
| OSM walk | overpass-api.de/api | failed | — | ProxyError, tünel 403 |
| OSM POI (hastane/aday) | overpass-api.de/api | failed | — | ProxyError, tünel 403 |
| Geofabrik valencia-latest.osm.pbf (3 deneme) | download.geofabrik.de/europe/spain/… | failed | — | ProxyError, tünel 403 |
| CEMS EMSR773 AOI30 GRA ZIP (3 deneme) | rapidmapping.emergency.copernicus.eu/… | failed | — | ProxyError, tünel 403 |
| JRC Flood Hazard v2.1 | — | skipped | — | GEE erişimi gerekir, betik denemez |

`http_status` alanı null'dır çünkü 403'ü hedef sunucu değil, ortamın proxy'si CONNECT aşamasında
döndürdü; kod ve gerekçe `error` alanında yazılıdır.

## CEMS – AOI örtüşmesi

**Ölçülemedi** (ZIP indirilemedi). Ölçüm kodu hazır: `resilience.sources.flood.aoi_overlap`
(EPSG:25830'da kesişim alanı, AOI'ye ve sel alanına oranı). `build_city.py` bunu core ve buffer için
`qc_report.json` → `steps.flood.overlap_core / overlap_buffer` altına yazar; katman listesi, seçilen
`observedEvent` katmanı, `notation` değerleri ve tarih benzeri kolon değerleri de oraya düşer.

## QC sayıları

València için yok: `build_city.py` nüfus rasterı bulunamadığı için ilk adımda durdu ve
`qc_report.json`'a `status: failed` yazdı. Paket dizini oluşturulmadı.

Boru hattının uçtan uca çalıştığını gösteren kanıt **SYNTHETIC** test verisidir (València değil):
`tests/test_city_build.py` küçük bir sentetik raster, OSMnx'in gerçek XML okuyucusuyla okunan sentetik
bir OSM ağı ve POI'lerle tüm adımları koşar: nüfus korunumu, graf hazırlama, snap, tesis tekilleştirme,
paket yazma, `load_city` + `validate_city`, SYNTHETIC ve sahte-CEMS (yapı olarak) ZIP'ten low/medium/high
sel senaryoları ve `validate_flood`. Bu sayılar raporlara gerçek sonuç olarak yazılmadı.

## Testler

`pytest -q tests/test_city*.py tests/test_flood*.py tests/test_contract.py` → **69 passed** (eski 20 +
yeni 49), tamamen offline. Ağ testi yok; `--run-network` bayrağı ve `network` marker'ı hazır.

## Kabul kriterleri

| kriter | durum | neden |
|---|---|---|
| Tüm testler geçiyor (eski 20 + yeniler), offline | MET | 69 passed |
| `load_city("configs/valencia_south.yaml")` gerçek paketi yüklüyor, `validate_city` geçiyor | NOT MET | Gerçek veri indirilemedi (ağ politikası 403). Paket yokken net hata veriyor (testli). |
| Nüfus korunumu: core total = mapped + too_far + unmapped (her ağ) | PARTIAL | Kod kontrol ediyor ve tutmazsa build'i durduruyor; sentetik veride testli. València verisiyle çalıştırılamadı. |
| En az bir sel senaryosu `validate_flood(sc, city)` geçiyor, kaynağı etiketli | NOT MET | València paketi olmadan senaryo üretilemez. Kod OBSERVED/SYNTHETIC etiketiyle üretiyor ve doğruluyor (sentetik pakette testli). |
| Orijinal graf sel uygulamasından sonra değişmemiş | MET | `test_deterministic_and_graph_unchanged` |
| Manifest'te her dataset için lisans, zaman, çözünürlük, CRS/birim, sha256, status | PARTIAL | `build_manifest`/`dataset_record` bunları dolduruyor (sentetik pakette testli); València manifest'i üretilmedi. Başarısız kaynaklar `fetch_log.json`'da. |
| Hiçbir sonuç uydurulmamış; başarısız indirme loglanmış | MET | Tüm denemeler `failed`/`skipped` olarak loglandı; sahte paket yok. |
| Büyük/raw/processed veri commit edilmemiş (>5 MB yok) | MET | `data/raw`, `data/cache`, `data/processed` gitignored; `git ls-files` kontrol edildi. |

## Yeniden üretim (erişimi olan bir makinede)

```bash
python scripts/fetch_data.py --city configs/valencia_south.yaml
python scripts/build_city.py --city configs/valencia_south.yaml
python -c "from resilience.sources.city import load_city, flood_scenario_paths, load_flood_scenario; c=load_city('configs/valencia_south.yaml'); print(c.population_summary('drive'), c.population_summary('walk')); [print(p, len(load_flood_scenario(p, c).edge_impacts)) for p in flood_scenario_paths(c)]"
```

Çalıştırdıktan sonra bu dosyadaki tablo `fetch_log.json` ve `qc_report.md`'deki gerçek sayılarla
güncellenmelidir. Walk grafı büyük olabilir; süre ve en yüksek RSS `qc_report.json` → `steps.graph_walk`.
