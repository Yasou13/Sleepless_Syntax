> **ARŞİV — tarihsel belge (19 Aralık 2026, paralel 3 kişilik çalışma dönemi).**
> Bu dosyadaki rol sahipliği, "başkasının dosyasına dokunma", paralel branch, stub ve zaman çizelgesi
> kuralları **artık geçersizdir**. Güncel talimat: kökteki `AGENTS.md` ve `MVP.md`.
> Hâlâ geçerli olanlar yalnız veri dürüstlüğü/etiket kuralları, kaynak kataloğu ve sözleşme tablolarıdır;
> çelişki olursa `resilience/schema.py` > `MVP.md` > `AGENTS.md` > bu arşiv.
> Not: Sel kaynağı olarak AOI30 yerine **AOI03 Horta Sud GRA v2** kullanılıyor (AOI30 core AOI'yi kapsamıyor).

# AGENTS — Kişi 2: İklim Tahmini, Sıcaklık ve Demo Arayüzü
**Branch:** `feature/climate-dashboard` | **Yük:** P1 heat adapter + P0/P1 ortak demo shell

## Görevin
Açık meteorolojik tahminleri al; sıcak hava dalgası senaryosunda tahmini öncelik ağırlığı ve serinleme merkezi adayları üret. Ardından iki hazard modülünün ve kişi 3'ün sonuçlarının görülebildiği ortak dashboard'u geliştir. Sel fiziksel etkisini veya optimizasyon motorunu yeniden yazma.

## Veri sahipliği ve kaynaklar
| Veri | Kaynak / yapılacak iş |
|---|---|
| WX | [Open-Meteo Forecast API](https://open-meteo.com/en/docs), [Historical Forecast API](https://open-meteo.com/en/docs/historical-forecast-api). Günlük max hava sıcaklığı, precipitation_sum, tarih ve forecast timestamp; yaz replay için 2025-07-01–07 geçmiş veri (forecast diye etiketleme); API kullanım koşulu ve atıf. Geçmiş tahmin arşivi ~2022 sonrası. |
| LST (opsiyon) | [Landsat 9 L2](https://developers.google.com/earth-engine/datasets/catalog/LANDSAT_LC09_C02_T1_L2), [USGS ST boşlukları](https://www.usgs.gov/faqs/why-does-my-landsat-collection-2-surface-temperature-product-have-missing-data). Native thermal ~100 m, 30 m resampled; bulut/nodata mask; scale/offset doğrula. Hava sıcaklığı değil. |
| Resmî serinleme ağı (P1) | [Generalitat Valenciana katalog](https://dadesobertes.gva.es/dataset/catalogo-de-espacios-climaticos-de-la-comunitat-valenciana). GPKG/CSV/WFS; kendi branch'inde ayrı climate_facilities.geojson olarak export, fixtures ile UI geliştir. |
| AQ (P2) | [Open-Meteo Air Quality](https://open-meteo.com/en/docs/air-quality-api), [OpenAQ](https://openaq.org/). CAMS global ~45 km, Avrupa ~11 km. Mahalle kirliliği/sağlık talebi türetme. |
| Ortak | Gerçek nüfus/walk graph ve OSM adayları son entegrasyonda kişi 1'den. Şimdilik inline fixture; kişi 1'i bekleme. |

## Sorumlu olduğun dosyalar
- `resilience/sources/weather.py`, opsiyonel `resilience/sources/air_quality.py`, `resilience/sources/lst.py`
- `resilience/hazards/heat.py`, `resilience/ui/controls.py`, `app.py` (tek sahip; ortak dashboard)
- `tests/test_weather*.py`, `tests/test_heat*.py`, `tests/test_app_smoke.py`
- `reports/member2/{sources.json,assumptions.md,forecast_sample.json,evidence.md}`, heat scenario JSON/opsiyonel GeoJSON ve climate_facilities.geojson
- `resilience/ui/map_data.py` kişi 1'den; results UI helper kişi 3'ten import et. Kod henüz gelmediyse fixture adapter ve disabled/unknown panel, hardcoded başarılı sonuç yok.

## Geliştirme sırası
1. Forecast client: AOI centroid ve opsiyonel birkaç sample nokta; GET https://api.open-meteo.com/v1/forecast?latitude=<LAT>&longitude=<LON>&daily=temperature_2m_max,precipitation_sum&timezone=auto&forecast_days=7. Timeout/cache/retry, daily tarihler ve units doğrula; forecast başlangıcını ve model/çözünürlüğü metadata. Eğer cevap model sürümünü vermiyorsa unknown; uydurma.
2. Offline fixture: açıkça SYNTHETIC ya da kaydedilmiş FORECAST, timestamp, valid time, stale gösterimi; gerçek API erişimi yoksa bunu görünür yap. Forecast geçmiş veri değildir; model tahminini gözlemle eşleştirmeden forecast accuracy iddia etme.
3. Heat scenario: yerel hava sıcaklığı percentile/threshold. Geçmiş seri varsa tarihsel 90. yüzdelik gibi açıklanabilir eşik; yoksa user-defined senaryo threshold (sağlık eşiği değil). Örnek öncelik multiplier = 1 + alpha * min(max((T-T_threshold)/scale,0),1); alpha/scale örnek varsayım, medikal kalibrasyon değil; sıcaklık tüm AOI'de aynıysa weight de aynı olabilir. Mekânsal farklılık uydurma. LST opsiyonel relative percentile, sıcaklık derecelerine direkt ekleme yok.
4. Bağımsız fixture walk graph ve demand/candidate ID'leri ile başla; gerçekleri son entegrasyonda kullan. Adaylar doğrulanmadıysa hypothetical. Heat output contract'a uy; fixture için üret. Kişi 3 maximum coverage'ı uygular; sen sadece priority weights ve candidate listesi sağla.
5. Dashboard shell (P0 önce): şehir, hazard, scenario/forecast zamanı, budget, threshold, severity controls; before/disrupted/after view; kaynak provenance ve belirsizlik; layer legend. Kişi 1 harita layer datası, kişi 3 KPI/comparisons helper. Streamlit+Folium, cache, offline fixtures, map attribution (OSM). Renk yanında etiket/simge. Türkçe arayüz.
6. P1 heat tab fixture/stub contract ile bağımsız çalışır; son merge sonra kişi 3'ün gerçek plan fonksiyonu çağrılır. Heat ve flood KPI'ları farklı objective/threshold ile etiketlenir; weighted coverage'ı gerçek insan sayısıyla karıştırma. Bütçe değişince gerçek plan hesaplanır.
7. P2 AQ yalnızca yardımcı bölgesel gösterge ve source badge, default OFF. Gerçek kirlilik etkisi modeli yoksa health demand veya combined risk iddiası yok.

## Arayüz ve teslim
- `fetch_forecast(lat, lon, days=7) -> dict`
- `build_heat_scenario(city, forecast, threshold_c, alpha, seed) -> dict` (ortak contract)
- `streamlit run app.py`, `pytest -q tests/test_weather*.py tests/test_heat*.py tests/test_app_smoke.py`.
- Test: API timeout, malformed/empty response, cached/expired days, missing value, below threshold zero excess, uniform weights, candidate missing, UI fixture load, real/synthetic tag, no data warning. No future leakage (opsiyonel backtest).
- Teslim: dashboard P0 sel planı + P1 ısı planı (P1 hazır değilse disabled); forecast ve hazard çıktısı; gerçek ve fixture mode belirgin.

## Zaman yönetimi
İlk 1 saat client+fixture+UI skeleton; sonraki 2–3 saat heat adapter + gerçek dashboard; en son data/optimizer bağlantısı. P0 dashboard önce. LST ve AQ kolay doğrulanmıyorsa geç. Ağ/tesis optimizasyonu yazma, food modelini sahiplenme.

## Ortak proje sözleşmesi (üç dosyada da aynı: v2)

Resilience Atlas: bölgesel afet/iklim riskleri altında temel hizmet erişimini analiz eden ve sabit bütçeyle müdahale planlayan bir karar destek prototipi. Ana BM hedefleri 11.5 ve 13.1; sağlık (3), erişim eşitsizliği (10) destekleyici. Operasyonel acil durum navigasyonu değildir.

**P0:** gerçek nüfus + yol + hastane katmanları; sel senaryosu; önce/sonra/onarım erişimi ve eşit bütçeli kıyas. **P1:** sıcaklık tahmini + serinleme merkezi yerleşimi. **P2:** hava kirliliği, gıda/su; yalnız veri ve P0/P1 yeterliyse. Deprem kısa vadeli tahmin edilmez.

- Proje kökündeki ana AGENTS.md genel rehber olarak korunur. Bu rol dosyası özel görev, sahiplik ve ortak sözleşme bakımından önceliklidir; diğer genel kurallar geçerli.
- Önce kendi branch'ini aç (aşağıda), mevcut repo ve bağımlılıkları incele. Ortak sözleşme üzerinde mutabakat sağla; başkasının dosyalarını değiştirme. Aynı branch'e paralel push yok. Public push/deploy/ücretli servis ancak izinliyse.
- Önerilen stack Python 3.11/3.12, GeoPandas, Rasterio, Shapely, OSMnx, NetworkX, NumPy, pandas, requests, pytest, Streamlit/Folium. Var olan çalışan stack'i koru. Gerçekte kurulan sürümleri sabitle. Her kişi kendi bağımlılık önerisini PR'da bildirir; 1 ortak requirements çıkar.
- Kaynakları OBSERVED, MODEL_ESTIMATE, FORECAST, SCENARIO, SYNTHETIC olarak etiketle. Kaynak sayfası var diye dosya indirilmiş/çalışmış sayılmaz. Sentetik veriye gerçekmiş gibi davranma. Veri yoksa kapsamı eksik/unknown göster. Kişisel veri yok, anahtarlar .env, raw ve büyük processed dosyalar gitignored; küçük fixture lisans uygunsa commit. Kaynak lisansı, zaman, çözünürlük, CRS, birim, SHA-256, durum ve eksik veri oranını manifestte tut.
- València sabit core AOI + 3 km buffer (başlangıç varsayımı, yukarıdaki bbox). Metrikler core nüfusa; yollar ve tesisler buffer içinden de alınır. Harita EPSG:4326, mesafe/alan yerel metrik CRS. Nüfus kişi/hücre (NoData != sıfır); gerçek zamandaki kişi sayısı değil. Aynı tesis/segment tekrar sayılmaz.
- Farklı veri yılları açıkça belirtilir. Afet alanı yol kapanması kanıtı değildir; hava tahmini mahalle termometresi değildir; fiyat anomalisi açlık değildir. Önlenen ölüm, kurtarılan kişi, hizmet garantisi iddia etme.

### Ortak dosya ve veri API'si

Bu veri sözleşmesi v2 olarak dondurulur. Herkes aşağıda verilen fixture'ı kendi testinde bağımsız oluşturur; kişi 1'in şemasını/PR'ını beklemez. Uyuşmazlık varsa ekip kararına kadar kendi local stub'ını kullan, ortak kontratı tek taraflı değiştirme.

```text
configs/valencia_south.yaml
resilience/schema.py                     # kişi 1
data/fixtures/tiny_city/                # kişi 1, açıkça SYNTHETIC
data/processed/<city_id>/
  manifest.json                          # kişi 1, şehir tabanı
  core.geojson
  drive.graphml
  walk.graphml
  demand.geojson
  facilities.geojson
  hazards/
    flood/<scenario_id>.json             # kişi 1
    heat/<scenario_id>.json              # kişi 2
    heat/<scenario_id>.geojson           # kişi 2, opsiyonel risk katmanı
  climate_facilities.geojson            # kişi 2 official shelters; ayrı, kişi 1 facilities dosyasını değiştirme
reports/
  member1/  member2/  member3/           # ayrı çıktı dizinleri
```

Ortak IDs: OSM node ID'leri GraphML'den okunurken tek tip string'e normalize edilir. MultiDiGraph edge key dahil (u,v,key) string tuple; kayıtlarda alanlar ayrı. Kılavuzdaki optional alanlar yoksa null/unknown. JSON'da NaN/Infinity yok. Düğüm ID'leri drive ve walk graflarında eşleşmek zorunda değil. Tesis ve demand için her grafa ayrı snap yapılır.

| Nesne | Zorunlu alanlar ve birimler |
|---|---|
| manifest.json | schema_version: "2", city_id, core_bbox, crs:"EPSG:4326", population_year, datasets[] (id, url, version/date, units, resolution, kind, license, sha256, status, limitations) |
| drive/walk.graphml | node id, x=lon, y=lat; her yönlü edge: u,v,key, length_m, travel_time_s >= 0, physical_segment_id; geometry WKT opsiyonel; eksik hız varsayımı metadata |
| demand.geojson | Point; properties cell_id (unique string), pop_est (kişi >=0), drive_node_id nullable, walk_node_id nullable, in_core (bool), snap_status per network; yalnız core nüfus metrikte |
| facilities.geojson | Point; facility_id, type (hospital/cooling_candidate/cooling_existing), drive_node_id nullable, walk_node_id nullable, availability (observed/assumed/unknown), capacity nullable, cost_units nullable, source |
| flood scenario JSON | schema_version, city_id, scenario_id, hazard_type:"flood", kind:"SCENARIO" (observed extent source separately), valid_time, assumptions[], source_refs[], edge_impacts[]: u,v,key, physical_segment_id, status (open/slow/closed), multiplier >=1 (closed için null kabul), reopen_cost_units >0 (fiziksel segment başına), reason |
| heat scenario JSON | schema_version, city_id, scenario_id, hazard_type:"heat", kind:"SCENARIO", valid_time, assumptions[], source_refs[], forecast (provider/model/timestamp/units/daily values; kind), demand_weights[]: cell_id, weight >=0 (dimensionless priority multiplier), candidate_facility_ids[]; varsa eksik cell ayrı belirtilir |
| PlanResult JSON | schema_version, city_id, scenario_id, service_type, threshold_s, budget_units, spent_units, chosen_ids[], before/disrupted/after metrics, comparisons[], runtime_s, warnings[], seed; metrics: total_pop, mapped_pop, accessible_pop_est, inaccessible_mapped_pop_est, unmapped_pop, coverage_all_core, coverage_mapped_only, nullable travel_time_reachable_s, nullable weighted_coverage; units explicit |

Kapasite bilinmiyorsa "karşılanamayan gerçek talep" hesaplama; erişilebilirlik proxy'sini kullan. P1 ağırlıklı nüfusun gerçek kişi sayısı olmadığını açıkla; unweighted kişi tahminini ayrıca ver. JSON output türü SCENARIO model sonucu olarak işaretlenir.

**Fonksiyon sınırı:** Kişi 1 `load_city(path)` ile CityBundle (manifest, drive/walk MultiDiGraph veya graph file path, demand, facilities, core) sağlar; kişi 2 city bundle'dan heat scenario üretir; kişi 3 city bundle+scenario ile plan üretir. Pydantic veya dataclass ortak schema.py içinde. Ortak loader kişi 1, validation kişi 1 + diğerlerinin contract testleri. Standart import yolunu ekipte kesinleştir: `from resilience.sources.city import load_city`.

## Sabit pilot ve veri edinme kararı (v2 — 19 Aralık 2026)

**Pilot: València, İspanya — güney metropol alt bölgesi; city_id=valencia_south.** Mevcut 29 Ekim 2024 taşkın olayına ait CEMS ürünleri ve resmî iklim sığınakları kayıtları bulunması nedeniyle seçilmiştir. İlk sprintte şehir değiştirme. Core AOI bir demo dikdörtgenidir, idari sınır değildir: WGS84 bbox [west=-0.46, south=39.39, east=-0.34, north=39.48]. València'nın güneyi ve Paiporta/Benetússer çevresi hedeflenir; tam il veya belediye olduğu iddia edilmez. Buffer=3000 m, metrik CRS EPSG:25830 (ETRS89 / UTM 30N), export EPSG:4326, timezone Europe/Madrid. AOI sınırının CEMS ile gerçek örtüşmesini test et. İlk 1 saatte gerçek veriye ulaşılmazsa aynı şehrin senaryo/fixture moduyla devam et; erişim engelini aşma. AOI değişikliği yalnız ekip kararıyla, üç rolün config'ine birlikte uygulanır.

| Öncelik / sahibi | Sabit kaynak, erişim ve fallback |
|---|---|
| P0 kişi 1 nüfus | [WorldPop Spain 2025](https://hub.worldpop.org/geodata/summary?id=75487); katalogda 88.32 MB GeoTIFF, 3 arc-second kişi/piksel, R2025A v1 alpha. [Doğrudan GeoTIFF hedefi](https://data.worldpop.org/GIS/Population/Global_2015_2030/R2025A/2025/ESP/v1/100m/constrained/esp_pop_2025_CN_100m_R2025A_v1.tif). Dosya indirmesi bu rehber hazırlanırken test edilmedi. 1 km WorldPop/GHSL fallback ve kaynak etiketi. |
| P0 kişi 1 afet | [CEMS EMSR773](https://mapping.emergency.copernicus.eu/activations/EMSR773/), [resmî olay raporu](https://mapping.emergency.copernicus.eu/news/flood-in-valencia-region-spain/). [OCHA DAP arşiv indeksi](https://ocha-dap.github.io/ds-geospatial-impact-estimates/cems-unosat/cems-flood-archive/) AOI30 Valencia Sud GRA v1 paketini, observedEventA JSON/SHP katmanlarını kayıt ediyor. [CEMS ZIP hedefi (~10.5 MB)](https://rapidmapping.emergency.copernicus.eu/backend/EMSR773/AOI30/GRA_PRODUCT/EMSR773_AOI30_GRA_PRODUCT_v1.zip). GRA ürününün olay geometrisi/attribute tanımını, zamanını ve kapsamasını kontrol et; flood extent uygunsa kullan. Öncelikle AOI30, gerekirse aktivasyondaki AOI01 Delineation/Monitoring vektörlerini edin. JRC modellenmiş nehir taşkını alternatif; hiçbiri yoksa açık etiketli varsayımsal polygon, gerçek 2024 sınırı değil. |
| P0 kişi 1 yol/tesis | [OSMnx](https://osmnx.readthedocs.io/en/stable/), [Geofabrik Spain](https://download.geofabrik.de/europe/spain.html), [OSM](https://www.openstreetmap.org/copyright). OSM yol/hastane snapshot'ı 2024 olay tarihiyle aynı olmayabilir. Graph from polygon, küçük bbox ve disk cache. |
| P1 kişi 2 resmî serinleme merkezleri | [Generalitat Valenciana — Catálogo de Espacios Climáticos](https://dadesobertes.gva.es/dataset/catalogo-de-espacios-climaticos-de-la-comunitat-valenciana) (GPKG, CSV, WFS). [GPKG hedefi](https://terramapas.icv.gva.es/0507_EspaciosClimaticos?outputformat=gpkg&request=GetFeature&service=WFS&typename=Catalogo&version=2.0.0); format/CRS/coverage doğrula. [València belediyesi 2026 duyurusu](https://www.valencia.es/es/-/activaci%C3%B3n-refugios-clim%C3%A1ticos-calor-val%C3%A8ncia) şehir genelinde 39 merkez bildiriyor; core AOI'de 39 bulunduğunu veya kışın açık olduğunu iddia etme. Mevcut merkezler ve varsayımsal açılacak adayları ayır. |
| P1 kişi 2 iklim | [Open-Meteo](https://open-meteo.com/en/docs) live; [Historical Weather](https://open-meteo.com/en/docs/historical-weather-api) geçmiş model/reanalysis; [Historical Forecast](https://open-meteo.com/en/docs/historical-forecast-api) arşiv. Sabit yaz replay: 2025-07-01–07, hava sıcaklığı verisi edin; otomatik olarak heatwave ilan etme. Aralık'ta gerçek sıcak dalga beklenemez; yaz replay ayrı etiket. Örnek eşik 32°C (kullanıcı senaryo parametresi, tıbbi eşik değil). Live forecast yanında gösterilebilir. |

Kaynak sayfaları ve katalogdaki veri dosyası hedefleri kontrol edildi; binary dosyalar indirilemedi/doğrulanmadı. Bu nedenle garanti değil, güçlü veri fizibilitesi adayı. İndirme başarılı/başarısız loglayın. 2025 nüfus + güncel OSM + 2024 CEMS retrospektif senaryodur, olay anındaki gerçek erişim kaybı değildir. Isı senaryosu ayrı zaman dilimidir; aynı anda meydana gelmiş sel + ısı olayı gibi birleştirilmez.

## Tam paralel geliştirme ve son entegrasyon (zorunlu)

**Üç kişi aynı dondurulmuş veri sözleşmesiyle aynı anda başlar; kimse kişi 1'in PR'ını veya gerçek veri indirmesini beklemez.** Başlangıçta en fazla 10 dakika isim/branch/contract mutabakatı; bundan sonra bağımsız feature branch'lerinde çalışma. Her rol kendi unit testinde aşağıdaki minik fixture'ı kendi dosyasında oluşturur (aynen aynı sayı ve ID'ler); ortak schema.py veya gerçek city loader bulunmuyorsa dict + local stub kullanır. Stub dosyası kendi tests/fixture ya da demo harness dizininde olmalı, başka rolün üretim import yolunu taklit eden dosya commit edilmez. Ortak şema ve ortak production loader kişi 1'e aittir ama bekleme koşulu değildir. Entegrasyon PR'ları **son aşamaya kadar birleştirilmez**.

### Dondurulmuş fixture: sözleşme v2

Bu tablo gerçek València verisi değil; her agent kendi testinde aynı SYNTHETIC fixture'ı baştan oluşturur. node string ID'ler, weights saniye, nüfus kişi. Drive ve walk test grafına aynı düğüm/edge listesini koymak sadece fixture kolaylığıdır. Edge değerleri ters yön hariç yönlü; her fiziksel segmentin iki yönü aynı segment_id'de. Node koordinatını A-F için sırasıyla (-0.41,39.44),(-0.40,39.44),(-0.39,39.44),(-0.38,39.44),(-0.39,39.45),(-0.38,39.45) kullan; graph geometrisi yoksa doğrudan çizgi. length_m=1000 (temsili, gerçek mesafe değil). Her kayıt için key string; bu testin amacı topoloji ve kontrat. Nüfus ve facility noktası ilgili node koordinatı, X için (-0.42,39.43).

```json
{
  "city_id": "tiny_city",
  "kind": "SYNTHETIC",
  "nodes": ["A","B","C","D","E","F"],
  "edges": [
    ["A","B","0","AB",120],["B","A","0","AB",120],
    ["B","C","0","BC",120],["C","B","0","BC",120],
    ["B","C","1","BC_ALT",360],["C","B","1","BC_ALT",360],
    ["C","D","0","CD",120],["D","C","0","CD",120],
    ["C","E","0","CE",120],["E","C","0","CE",120],
    ["E","F","0","EF",120]
  ],
  "demand": [
    ["a","A",100],["b","B",80],["c","C",60],
    ["d","D",40],["e","E",50],["f","F",20],["x",null,10]
  ],
  "facilities": [
    ["H1","D","hospital"],["H2","F","hospital"],
    ["K1","B","cooling_candidate"],["K2","E","cooling_candidate"]
  ],
  "flood_closed_segments": ["BC","BC_ALT","CE"],
  "heat_weights": {"a":1.5,"b":1.5,"c":1.5,"d":1.5,"e":1.5,"f":1.5,"x":1.5},
  "heat_candidate_ids": ["K1","K2"],
  "threshold_s": 300,
  "budget_units": 1,
  "seed": 42
}
```

Edge tuple [u,v,key,physical_segment_id,travel_time_s]. Demand tuple [cell_id,node_id,pop_est]; node_id iki grafa da yaz, null ise unmapped; tüm demand core. Facility tuple [facility_id,node_id,type], availability=assumed, capacity=null, cooling candidate ve fiziksel segment başına cost=1. Flood closure ilgili tüm direction/key için; reopen_cost=1, kind SCENARIO, source SYNTHETIC. Heat weights adaylar için ayrı, kind SCENARIO, source SYNTHETIC; forecast alanında synthetic timestamp/units. Beklenen P0 toplam 360, mapped 350, unmapped 10; baseline erişebilen 250 (5 dakika), flood sonrası 170, bütçe 1 ile en iyi müdahale BC, erişebilen 250; diğer sonuçları test edip gerçek hesapla (aşağıdaki değerler yönlü graf ve eşik dahil kontrol edilir).

### Bağımsız yürütme
| Aynı zaman dilimi | Kişi 1 | Kişi 2 | Kişi 3 |
|---|---|---|---|
| T0–1 saat | Gerçek kaynak smoke test + city loader/fixture | API/iklim kataloğu smoke test + heat fixture + dashboard iskeleti | Access + restoration fixture testleri, bağımsız CLI |
| T1–3 saat | València paketi + flood adapter + map layer export | Heat scenario + official centres + fixture UI | Greedy/random/cheapest + exact tiny + benchmark |
| T3–5 saat | QC/metadata, offline reproducibility | P1 demo + UI test, sonuç contract üzerinden fake/placeholder yalnız SYNTHETIC | Heat maximum coverage + sonuç helper, sensitivity |
| Son blok (en az 60–90 dk) | Gerçek city + flood ve data contract teslim | app.py ve heat + climate facility export teslim | optimizer + results teslim; üçlü smoke ve integration test |

Saatler tahminidir, deadline'a göre ekip ayarlar. Diğer branch'lere bağımlı import yerel testte zorunlu değil; UI fixture/stub mode çalışır, gerçek birleşimde stub kesinlikle kapatılır. Fixture çıktıları ölçülmüş gerçek şehir başarısı değildir.

### Son birleşim (bir defalık, son ayrılmış blok)
1. Herkes kendi branch'inde unit testlerini geçirir ve bir tagged/commit snapshot, kendi kaynak dosyası, çıktı örneği, eksik görev listesini paylaşır.
2. Ekip bir integration branch açar. Sıra yalnız merge aşamasında: kişi 1 (schema/city/flood), kişi 3 (access/optimizer/result), kişi 2 (heat/official shelters/UI). Main'e public push değil, yetki varsa.
3. Adaptasyon yalnız sınır katmanında: kişi 2 gerçek resmi shelter kayıtlarını `climate_facilities.geojson` ile getirir ve Kişi 1'in city bundle'daki OSM candidate'larıyla spatial/id dedup eder; resmi tesisleri walk node'a snap etmek için city loader/snap helper kullanılır. Resmi tesis mevcut (sezon/durum unknown/assumed), yeni aday hypothetical. State/kapsama varsayımı görünür; dosyayı overwrite etme, birleşik facilities listesi entegrasyon sırasında bellekte oluşturulur (climate tarafı owner).
4. Fonksiyon bağlantısı: load_city → flood scenario veya heat scenario → plan → render. Kişi 2 app.py, kişi 3 CLI/results, kişi 1 loader/map data; gerçek importlarda fixture stub kullanma. Dependencies tek listede merge. Aynı city_id/hash + schema_version, ID doğrulaması ve absence/unknown testleri.
5. Gerçek veri elde edildiyse València smoke, yoksa gerçek kısım NOT MET ve demo fixture mode. Test: sabit fixture eşitliği, flood + heat plan, bütçe slider, erişim metriği, data source tags, offline run. En az 1 tam çalışan P0 pipeline olmadan P2 ekleme. Final 2 dakikalık demo prova. Yerel CampusHack şartı için ekip Türkiye/Manisa gözlemini ayrı problem doğrulaması olarak belgelendirir; València'nın bu yerel kriteri sağladığı iddiası yok.


### Ortak kabul kriterleri

- pytest çalışır; eksik/geçersiz veri için net hata. SYNTHETIC demo offline çalışır; gerçek kaynaklar edinildiyse ayrı mod. README komutları gerçekten mevcut olmalı.
- En az 1 şehirde gerçek nüfus+yol+tesis ile etiketli sel senaryosu; gerçek veri elde edilememişse açıkça NOT MET. 2. şehir opsiyonel.
- Nüfus korunumu: total = accessible + inaccessible_mapped + unmapped (floating tolerance); directed graph; bütçe aşımı yok; aynı seed aynı sonuç. Aynı candidate pool ve maliyette adil baseline.
- Benchmark 50/500/5.000/50.000 düğümde gerçek ölçüm, hardware/runtime/timeouts. Bu, 50.000 eşzamanlı kullanıcı ispatı değildir. 15/30/60 dak erişim eşikleri ve alternatif risk varsayımlarında duyarlılık.
- Her modül kendi kaynak/varsayım dosyasını ve testini verir. Manisa yerel kanıtı (gerçek gözlem/kurum verisi) ekipçe toplanır; uydurulmaz.
