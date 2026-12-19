> **ARŞİV — tarihsel belge (19 Aralık 2026, paralel 3 kişilik çalışma dönemi).**
> Bu dosyadaki rol sahipliği, "başkasının dosyasına dokunma", paralel branch, stub ve zaman çizelgesi
> kuralları **artık geçersizdir**. Güncel talimat: kökteki `AGENTS.md` ve `MVP.md`.
> Hâlâ geçerli olanlar yalnız veri dürüstlüğü/etiket kuralları, kaynak kataloğu ve sözleşme tablolarıdır;
> çelişki olursa `resilience/schema.py` > `MVP.md` > `AGENTS.md` > bu arşiv.
> Not: Sel kaynağı olarak AOI30 yerine **AOI03 Horta Sud GRA v2** kullanılıyor (AOI30 core AOI'yi kapsamıyor).

# AGENTS.md — Resilience Atlas
> Başlangıç rehberi / coding agent contract — 19 Aralık 2026
> Bu dosya proje köküne konur. Kodlama agent'ı önce bu dosyayı ve mevcut repository'yi incelemelidir.

## 1. Görev ve proje vizyonu

**Resilience Atlas — Predictive Regional Needs & Resource Optimization**

Bir şehrin çevresel tehlikelerini, nüfus dağılımını ve hizmet altyapısını birleştirerek olası temel hizmet erişim kayıplarını analiz eden; sınırlı bütçeyle hangi müdahalelerin önceliklendirilmesi gerektiğini hesaplayan coğrafi karar destek prototipi.

Ana soru: **Belirli bir risk senaryosunda hangi bölgelerde hangi ihtiyaçlar oluşabilir, mevcut hizmetler bu ihtiyacı karşılayabilir mi ve eldeki kaynaklarla erişimi nasıl iyileştirebiliriz?**

Hedef kullanıcı: belediye afet/iklim planlama ekibi, insani yardım lojistiği ekibi, araştırmacı. Son kullanıcıya acil durum navigasyonu sağlayan operasyonel bir sistem değildir.

BM SKA (SDG) bağlantıları:
- Ana: [11.5](https://sdgs.un.org/goals/goal11) — afetlerin temel hizmetlere ve kritik altyapıya etkisi; özellikle 11.5.3; [13.1](https://sdgs.un.org/goals/goal13) — afet ve iklim risklerine karşı dayanıklılık.
- Destekleyici: [3](https://sdgs.un.org/goals/goal3) sağlık erişimi, [10](https://sdgs.un.org/goals/goal10) bölgesel eşitsizlik.
- Gelecek modülleri: [2](https://sdgs.un.org/goals/goal2) gıda, [6](https://sdgs.un.org/goals/goal6) su. Henüz uygulanmadıkça bu hedeflerde etki sağlandığı iddia edilmez.

## 2. Agent çalışma kuralları

1. Mevcut kodu, bağımlılıkları ve yerel AGENTS.md dosyalarını kontrol et; çalışan kodu gereksiz yere yeniden yazma.
2. Veri fizibilitesi, optimizer fixture ve UI/iklim adapter geliştirmesi üç ayrı branch'te aynı anda başlar. Kendi rolünde öncelik sırasına uy; ortak birleşim en son. Tek seferde bütün modülleri geliştirme.
3. Eksik gerçek veriyi uydurma. Her veri katmanı OBSERVED / MODEL_ESTIMATE / FORECAST / SCENARIO / SYNTHETIC olarak etiketlenir. Çıktı metrikleri ayrıca hangi girdi türlerinden türetildiğini belirtir.
4. Çalışan kod ve testler olmadan başarı, doğruluk, performans, kurtarılan kişi veya önlenen ölüm iddiasında bulunma. Kaynak URL'leri aşağıda araştırılmıştır; dosyaları gerçekten indirip doğrulamadan erişilebilir olduklarını garanti etme.
5. Kullanıcı verisi, kişisel konum, özel API anahtarı, hassas sağlık verisi toplanmaz. Şehir düzeyinde açık/aggregate veri yeterlidir. İzinleri, atıfları, yeniden dağıtım ve API kullanım koşullarını kontrol et. Anahtarları .env içine al; git'e ekleme. Ücretli servis/deploy veya public GitHub push için açık yetki olmadan işlem yapma.
6. Veriler farklı gün/yıllara aitse bunu belirt. Güncel OSM + 2024 València sel poligonu = tarihsel olay girdisiyle retrospektif simülasyon; gerçek 2024 ulaşım kaybının ölçümü değildir.
7. Zaman kısıtı altında tek sağlam modül > çok sayıda yarım modül. Harita çizmek tek başına demo sayılmaz.
8. Her aşama sonunda küçük, anlamlı commit (repo yetkisi varsa); değişiklik özeti, çalıştırma komutu, test sonucu ve açık blocker kaydı. Kullanıcı kararını gerektiren konu dışında makul varsayım yap ve belgele.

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


## 3. MVP sınırları ve öncelikler

| Öncelik | Modül | Çalışan teslim |
|---|---|---|
| P0 | Ortak şehir veri modeli | AOI, WorldPop nüfus rasterı, OSM yol grafı + tesisler; kaynak manifesti |
| P0 | Sel senaryosu | Tarihsel sel veya modellenmiş taşkın rasterı ile maruz kalan yolların senaryo bazlı kapatılması/yavaşlatılması |
| P0 | Erişim analizi | Afet öncesi/sonrası hastaneye araçla tahmini erişim süresi, eşik altında erişebilen nüfus, izole nüfus |
| P0 | Optimizasyon | Aynı bütçede rastgele, en ucuz / basit sıralama, fayda odaklı restorasyon; gerçek karşılaştırma |
| P1 | Sıcak hava dalgası | 1–7 günlük sıcaklık tahmini + nüfus + mevcut/hipotetik serinleme noktaları; yaya erişim açığı ve aday merkez seçimi |
| P1 | İki pilot | İlk sprint yalnız València sabit AOI; P0/P1 tamamlandıktan sonra ikinci şehir opsiyonel |
| P2 | Hava kirliliği | CAMS/Open-Meteo bölgesel PM2.5 girdisi; çözünürlüğü uygunsa yalnızca yardımcı gösterge |
| P2 | Gıda/su/deprem | Araştırma ve adapter iskeleti, çalışan model yoksa UI'da pasif/gelecek çalışma olarak göster |

MVP'nin sonunda tek bir şehir paketi ağsız çalışabilmeli. Bir P0 senaryosu gerçek nüfus ve yol verisiyle çalışmıyorsa P1'e geçme. Son tarih yaklaşırsa sıcaklık modülünü kapsam dışı bırak ve P0'ı tamamla. Hiçbir risk için gerçek güvenli rota, canlı tahliye talimatı veya otomatik yardım dağıtımı üretme.

## 4. Veri kataloğu ve erişim planı

Aşağıdaki linkler kaynak sayfalarıdır. Veri sürümü, lisans, şartlar ve indirme yöntemlerini uygulamada doğrula; başarısızlıkta alternatif kullan. Dünya çapında kaynak olması her şehirde aynı doğruluk/kapasite anlamına gelmez.

| ID / durum | Veri ve kaynak | Erişim / çözünürlük / sınır | Kullanım |
|---|---|---|---|
| POP / P0 | [WorldPop Spain 2025](https://hub.worldpop.org/geodata/summary?id=75487), [Global2 katalog](https://hub.worldpop.org/project/categories?id=3) | GeoTIFF; R2025A v1 constrained, yaklaşık 3 arc-second (~100 m ekvatorda), EPSG:4326; kişi/piksel; model tahmini, alpha sürüm. Ülke rasterını indirip AOI'ye clip et. Gerekirse 1 km/global veya GHSL alternatif. | Yerleşik nüfus tahmini; olay anındaki gerçek konum değil |
| ROAD / P0 | [OpenStreetMap](https://www.openstreetmap.org/), [Geofabrik](https://download.geofabrik.de/), [OSMnx](https://osmnx.readthedocs.io/en/stable/) | OSMnx graph_from_polygon/graph_from_place; küçük AOI ve cache; büyük AOI için PBF offline. OSM'nin her yerde eşit veri kalitesi yok. [ODbL/atıf](https://www.openstreetmap.org/copyright) koşullarını uygula. | drive/walk MultiDiGraph, yol sınıfı, uzunluk, hız, bridge/tunnel, one-way |
| POI / P0 | OSMnx features_from_polygon; OSM amenity=hospital, healthcare=hospital | Nokta ve poligonları tekilleştir; geometri temsil noktası veya doğrulanmış giriş konumu. OSM kayıtları açık olma durumu ve gerçek kapasiteyi garanti etmez. | Hastane lokasyonları, erişim proxy'si |
| FLOOD_OBS / P0 | [Copernicus EMSR773](https://mapping.emergency.copernicus.eu/activations/EMSR773/), [CEMS aktivasyon kataloğu](https://mapping.emergency.copernicus.eu/) | València 2024; AOI30 GRA/observedEventA veya AOI01 Delineation ZIP; CRS/katman/ölçüm zamanı/AOI kontrolü. Sabit pilot tablosundaki hedefleri kullan. | Gözlemlenen taşkın alanı; yol kapanması olarak doğrudan yorumlanmaz |
| FLOOD_HAZ / P0 alternatif | [JRC GloFAS Flood Hazard v2.1](https://developers.google.com/earth-engine/datasets/catalog/JRC_CEMS_GLOFAS_FloodHazard_v2_1) | ~90 m su derinliği; 10–500 yıllık tekerrür senaryoları, 7 bant grubu. Earth Engine export için hesap/proje yetkisi gerekebilir; katalogdaki resmi erişim alternatifini incele. Nehir taşkını modeli; her türlü şehir içi seli kapsamaz; tekerrür periyodu olay tarihi değildir. | Seçilen su derinliği/tehlike senaryosu |
| FLOOD_FCST / P2 | [GloFAS](https://global-flood.emergency.copernicus.eu/general-information/about-glofas/), [Medium-range forecast](https://global-flood.emergency.copernicus.eu/technical-information/glofas-30day/) | Olasılıksal nehir debisi/taşkın tahmini 15 güne kadar; kayıt/ürün erişimi gerekebilir. Doğrudan gelecekteki su basma poligonu değildir. | İleride scenario trigger; MVP'de canlı sel sınırı tahmini iddiası yok |
| WX / P1 | [Open-Meteo Forecast API](https://open-meteo.com/en/docs), [Historical Forecast API](https://open-meteo.com/en/docs/historical-forecast-api) | JSON; lat/lon, daily temperature_2m_max, precipitation_sum, apparent_temperature_max (destekleniyorsa); 7 gün; hava modeli çözünürlüğünü raporla. Ücretsiz non-commercial koşulları/rate limit ve CC BY 4.0 atfı. Geçmiş tahmin arşivi 2022 civarından itibaren. | Sıcaklık tahmini ve geçmiş tahmin değerlendirmesi; mahalle ölçeğinde gerçek sensör değil |
| LST / P1 opsiyon | [Landsat L2](https://developers.google.com/earth-engine/datasets/catalog/LANDSAT_LC09_C02_T1_L2), [USGS termal çözünürlük](https://www.usgs.gov/centers/eros/science/usgs-eros-archive-landsat-archives-landsat-8-9-operational-land-imager-and), [USGS eksik ST](https://www.usgs.gov/faqs/why-does-my-landsat-collection-2-surface-temperature-product-have-missing-data) | Yüzey sıcaklığı; native 100 m termal bant 30 m'ye resample; bulut/nodata maskesi, doğru scale/offset; gün ve saat bilgisi. Hava sıcaklığı değildir. | Geçmiş yaz dönemi mekânsal sıcaklık proxy'si, tahmin sıcaklığıyla doğrudan derece bazında toplama yok |
| AQ / P2 | [Open-Meteo Air Quality](https://open-meteo.com/en/docs/air-quality-api), [OpenAQ](https://openaq.org/) | CAMS global atmosfer modeli ~45 km, Avrupa ürünü ~11 km; gözlem istasyonları seyrek, erişim koşulları değişebilir. | PM2.5/PM10 bölgesel gösterge; mahalle ayrıntısı uydurma |
| FOOD / P2 | [WFP Food Prices](https://data.humdata.org/visualization/wfp-food-price/), [HungerMap LIVE](https://hungermap.wfp.org/), [IPC](https://www.ipcinfo.org/), [FEWS NET](https://fews.net/) | Pazar/ürün/para birimi/tarih; IPC gıda güvensizliği etiketleri kapsama ve dönem açısından sınırlı; HungerMap UI veriyi indirilebilir veya API'li varsayma. | Fiyat anomalisi ve gıda güvensizliği araştırması; mahalle düzeyi açlık tahmini için yeterlilik garantisi yok |
| DROUGHT / P2 | [CHIRPS](https://www.chc.ucsb.edu/data), [Aqueduct](https://www.wri.org/aqueduct), [ERA5](https://cds.climate.copernicus.eu/) | CHIRPS3 0.05 derece, 60°N–60°S; yağış anomalisi, su stresi, iklim geçmişi; veri erişimi ve lisansı kontrol et. | Kuraklık/üretim etkisi araştırması; gerçek su talebi/üretim etiketi gerekir |
| EQ / P2 | [USGS ShakeMap](https://earthquake.usgs.gov/data/shakemap/), [USGS tahmin sınırı](https://www.usgs.gov/faqs/can-you-predict-earthquakes) | Gözlem tabanlı sarsıntı şiddeti, tarihsel veya senaryo. Yol hasarı değil; kısa vadeli deprem tarihi tahmin edilemez. | Varsayımsal yol hasar senaryosu |

Yerel problem kanıtı için ekip Manisa’da gerçekten gözlemlediği erişim sorununu, varsa belediye/AFAD IRAP ve TÜİK ile ayrıca belgelendirsin. Birincil teknik pilot València güney metropol demo AOI’sidir; idari il/şehir geneli değildir. Yerel gözlem uydurma. València resmi verisini yerel Manisa kanıtı gibi gösterme.

### 4.1 Veri edinme ve kalite kapısı

- İlk 30–60 dakika içinde AOI sınırını, POP, ROAD, POI ve FLOOD veri katmanını küçük bir alanda yükle; her dosyanın okunabildiğini doğrula. Erişim engeli / auth / zaman aşımı varsa logs/data_status.json'a yaz. API engelini aşma; izinli bir ortamda indirme komutu veya fixture ile devam et.
- Her veri için URL, provider, layer/date/version, value units, CRS, resolution, license, acquisition_timestamp, checksum, bbox, missing_fraction, record_count, kind, status (available/missing/stale/synthetic), limitations alanlarını manifestte sakla.
- Ham veri değişmez: data/raw/; AOI clip, temizleme, graf ve raster sonuçları data/processed/<city_id>/. Büyük ham dosyaları commit etme; reproducible scripts + küçük izinli fixture ve checksum ekle. Public veri paylaşım şartları belirsizse yalnız kaynak linki ve script ekle.
- Geometriyi doğrula; EPSG:4326 UI için; mesafe/alan işlemlerinde uygun yerel metrik CRS (AOI'den UTM seç, València için EPSG:25830).
- Raster NoData != 0; nüfus verisi kişi/piksel olduğundan yanlış resampling toplamı bozabilir. Örtüşme/alan ağırlıklı agregasyonla kütleyi koru, toplam öncesi/sonrası ve hariç kalan nüfusu kaydet.
- Nüfus hücrelerini yakın erişilebilir graf düğümüne bağla; snap uzaklığı limiti yapılandırılabilir (ör. başlangıç 300–500 m, kanıt değil). Limit dışında kalanları unknown/unmapped göster; erişilebilir sayma. Aynı düğüme bağlanan hücrelerin nüfusunu topla.
- Sınır etkisi için core AOI + buffer (ör. 2–5 km konfigürasyon); hizmet ve yol ağını buffer'dan da al, nüfus metriğini sadece core'dan hesapla. Gerekirse buffer hassasiyetini test et.
- OSM yol ağında kopuk bileşenleri koru (retain_all=True), yönleri ve paralel kenar anahtarlarını sakla. Ölü uçları ve bağlantısız alanları silerek erişimi yapay artırma. Çizgilerin geometrisini kullan; eksik hızda sınıfa göre varsayımı etiketle.
- Tesis veri eksikliği, raster kapsama ve snap oranını raporla. Nüfus toplamını varsa güvenilir idari sınır istatistiğiyle karşılaştır; farkı gizleme. Düşük kapsamda kesin sayı değil aralık/unknown göster.

## 5. Ortak risk modeli: modüler, açıklanabilir

Risk tek bir evrensel puan değildir. Her risk adapter'ı aynı sözleşmeyle ayrı çıktı üretir. Isı ve sel puanlarını rastgele ağırlıkla toplayıp 'açlık ihtimali %78' deme.

Önerilen tipler (Pydantic veya dataclass):
- CityConfig: id, name, country, core_bbox/polygon, buffer_m, crs, population_year, dataset_paths, service_threshold_min.
- HazardScenario: scenario_id, hazard_type, provenance_kind, valid_time, extent, intensity, units, assumptions, confidence_notes.
- DemandCell: id, geometry, pop_est, node_id nullable, vulnerability_proxy nullable, mapping_status.
- Facility: id, node_id, type, available (assumed/observed/unknown), capacity nullable, cost nullable.
- EdgeImpact: (u, v, key), exposure, status (open/slow/closed), multiplier, reopen_cost, scenario_reason.
- Intervention: id, type, target_ids, cost_units, operational_constraints.
- ServiceResult: available population, accessible population, inaccessible/unmapped population, weighted access time, coverage, assumptions, provenance.
- PlanResult: intervention list, budget, used budget, objective before/after, baseline comparisons, runtime, seed, warnings.

Birleşik ihtiyaç modeli (yalnız aynı birim ve dönem için):
    unmet_need = max(0, modeled_demand - reachable_service_capacity)
Kapasite verisi yoksa bunu hesaplamaya zorlama. MVP çıktısı "X dakika içinde bir tesise erişebilen tahmini nüfus" olup gerçek hizmet talebi, yatak ihtiyacı veya kurtarılan insan sayısı değildir.

### 5.1 Sel adapter (P0)

1. Poligon veya rezolüsyon/bant bilgisi bilinen derinlik rasterını yükle.
2. Yol geometrileriyle kesişim hesapla; poligon için etkilenen uzunluk oranı, raster için geçerli örneklerden derinlik istatistiği. Uzamsal indeks kullan.
3. Modellenmiş kapanma/slowdown senaryosunu kullanıcı ayarlanabilir kural ile üret. Temas tek başına kapanma kanıtı değildir. Bridge/tunnel/kat bilgisi ve gerçek yol kapanma durumu bilinmiyorsa uncertain; varsayımları UI'da göster. Düşük/orta/yüksek etki senaryosu veya seeded olasılık modeli; threshold'ların fiziksel doğrulanmış standart olduğunu iddia etme.
4. Ana grafı mutate etme; etkilenmiş grafın kopyası/view veya senaryo edge weight'leri kullan.
5. Gerçek hasar/kapanma datası olmadan "gözlemlenen kapanan yol" etiketi kullanma. Trafiğe güvenli rota üretme.
6. Kapanmış segmentleri müdahale adayı yap. Çift yön bir fiziksel yol segmenti ise tek müdahale ile her ilgili direction/key'i aynı anda geri ekle; maliyeti iki kez sayma. Birim maliyet tüm stratejiler için aynı; resmi onarım maliyeti değil.

### 5.2 Sıcaklık adapter (P1)

Open-Meteo örnek istek (lat/lon doğrulandıktan sonra config'e göre):
    GET https://api.open-meteo.com/v1/forecast?latitude=<LAT>&longitude=<LON>&daily=temperature_2m_max,precipitation_sum&timezone=auto&forecast_days=7

- forecast timestamp, model/çözünürlük, geçerli gün ve kaynak göster. İstek timeout, retry/backoff, cache (örn. 1 saat); offline fixture ile tarihi ve sentetik türü görünür yap.
- Yüksek sıcaklık senaryosu: yerel eşik/percentile (ör. tarihsel günlük maksimumun 90. yüzdelik değeri) ve aşılma sayısı. Eğer tarihsel seri yoksa kullanıcı tarafından ayarlanan temsili eşik, tıbbi risk eşiği değil.
- Sıcaklık şiddetini nüfusla birleştirerek "öncelik ağırlıklı nüfus" göstergesi hesapla. LST varsa yalnız tarihsel relative percentile ile mekânsal proxy olarak kullan; 100 m gride resample etmek fiziksel tahmin çözünürlüğünü yükseltmez.
- Walk grafı + serinleme noktası adayları (ör. kütüphane, toplum merkezi, kamu binası). Gerçek serinleme merkezi olarak doğrulanmadıysa hypothetical candidate. Bütçe B ile kaç adayın açılacağını seç. Yürüme süresi, adayların makul kapasite/uygunluk varsayımları görünür olsun. Parkın her koşulda güvenli serinleme noktası olduğunu varsayma.
- Çıktı: 15 dakika (konfigürasyon) içinde potansiyel serinleme noktasına erişen ağırlıklı tahmini nüfus. Sıcaklığa bağlı hastalık/ölüm tahmini değil.

### 5.3 Gıda ve çoklu risk genişlemesi (P2, demo hedefi değil)

- Gıda fiyatı anomalisi: aynı ürün+pazar+para birimi+ölçü birimi, sezon ve enflasyon düzeltmesi uygun ise; fiyat anomalisi doğrudan açlık değildir.
- Geçmiş IPC veya anket etiketleri varsa bölge-ay bazında yağış anomalisi, fiyat, NDVI, gelir/tedarik göstergeleriyle model dene (basit seasonal/lag baseline → XGBoost). Etiket yoksa model eğitme; açıklanabilir scenario index üret.
- Eğitim/test split zaman bazlı, mümkünse coğrafi holdout; geleceğin verisiyle feature leakage yasak. MAE/regression, PR-AUC/Brier/calibration/classification hedefe göre. IPC sınıfı ordinal olduğundan metriği uygun seç.
- Sel + kuraklık + gıda fiyatı arasındaki etki ilişkileri hipotezdir; kalibre edilmiş nedensel model olmadan birbirini otomatik artıran katsayılar yazma.
- Hava kirliliğini sağlık talebi tahmini olarak pazarlama. Depremde olay zamanı tahmini yok. Gerçek ihtiyaç tahmini ancak yerel gözlem/etiket ve hizmet kapasitesi doğrulanırsa.

## 6. Algoritmalar ve deney tasarımı

### 6.1 Erişilebilirlik ve hedef fonksiyon (P0)

Graf G = (V,E). Kenar maliyeti saniye cinsinden tahmini seyahat zamanı, negatif olamaz. Bir yönlü yollarda düğümden tesise erişim için grafın reverse view'ında hastaneleri kaynak alan multi-source Dijkstra kullan. Erişilemiyorsa infinity (JSON'da null + unreachable flag).

Her düğümdeki nüfus ağırlığı p[v]; eşik T (başlangıç 30 dakika, yerel standart iddiası değil). A(G) = sum(p[v] for v if distance[v] <= T). Unknown/unmapped ayrı. Erişim paydasını core AOI'nin tahmini toplam nüfusu olarak tanımla; ayrıca mapped-only coverage göster. Erişim süresi metriği yalnız erişebilen nüfus için ayrı etiketle; unreachable nüfusu gizleme.

Hedef: bütçe B altında toplam A artışını maksimize etmek. İkinci hedef opsiyonel: nüfus ağırlıklı yolculuk süresini azaltmak veya en kötü erişimli bölgelerin minimum coverage oranını artırmak. Ağırlık seçimini açıkla; equity metriği = bölge bazlı coverage minimumu ve max-min farkı (küçük hücreler için mahalle/zonal agregasyon). Sosyoekonomik veri yoksa "kırılgan nüfus" demek yerine "erişim açısından dezavantajlı bölge" de.

### 6.2 Restorasyon algoritması
- Baseline random: seed ile karıştır, bütçe içinde aday seç; en az 10 seed, ortalama ve aralık; tek kötü seed seçme.
- Baseline cheapest: aynı aday seti, maliyete artan sıralama; eşit maliyette deterministik id tie-break. Alternatif baseline en yakın tesise mesafe sıralaması.
- Proposed greedy: her iterasyonda feasible adayın marjinal A kazancı / maliyet oranını ölç; en büyük faydayı seç ve grafı güncelle. Eşitlik deterministik. Sıfır marjinal faydalı fakat birlikte değerli müdahale olasılığını raporla; küçük örnekte 2-adım lookahead veya küçük exhaustive arama ile karşılaştır.
- Bütün yöntemlerde aynı senaryo, yönler, nüfus, tesis durumu, aday havuzu, maliyet, bütçe ve threshold kullan. Önerilen yöntem her zaman üstün çıkmayabilir; sonuçları olduğu gibi raporla.
- Küçük graf + çok az aday için exhaustive optimum; greedy gap = (optimum_gain - greedy_gain)/optimum_gain (optimum_gain=0 ise N/A). Restorasyon set function her zaman submodular değildir; greedy optimum garantisi yok.
- Performans: Dijkstra ~O((V+E)log V); naif her aday/iterasyon değerlendirme pahalı. Candidate shortlist (senaryo maruziyeti/topolojik bağlantı; tüm yöntemlerde aynı liste), cache, time budget, pre-aggregated node pop, sparse/scipy graph gerekirse. Shortlist kullanıldığını ve aday sayısını açıkla; exact global optimum iddia etme.

### 6.3 Merkez yerleşimi (P1)
- Aday merkez i için, walk graph üzerinde T içinde erişebilen talep düğümleri kümesini hesapla.
- Maximum Coverage: sahip olunan merkezlerin kapsadığı düğümleri tekilleştir; en yüksek ek ağırlıklı kapsama/maliyet ile yeni merkez seç. Kapasite bilinmiyorsa kapasite kısıtsız model açık etiketli; gerçek kapasite varsa assignment/min-cost flow veya MILP eklenebilir.
- Kısıtlı kapasitede aynı kişiyi birden fazla merkezin kapasitesine sayma. Greedy vs random ve küçük exact baseline.

### 6.4 Ölçüm ve test
- Before / disrupted / restored: accessible_people_est, inaccessible_people_est, unmapped_people_est, population coverage, threshold, median/mean travel time for reachable, cost, runtime.
- Eşit bütçe tablosu, her yöntem için erişim artışı; yüzde puan ile göreli yüzdeyi ayır. Fayda = after - disrupted, before-afet erişim seviyesini de ayrı göster.
- Sensitivity: nüfus ağırlıkları (ör. +/-20% varsayımsal, resmi hata payı değil), düşük/orta/yüksek yol etki senaryosu, threshold 15/30/60 dk ve farklı bütçeler. Sonuç aralığı belirt, kullanıcıyı ondalık kesinlikle yanıltma.
- Benchmark 50 / 500 / 5,000 / 50,000 düğümlü seeded sentetik graf; ölçülen CPU/time/RAM, candidate count, iterations, hardware ve fallback. 50–50k düğüm ölçeğini raporlamak 50k eşzamanlı kullanıcı kapasitesini ispatlamaz. İsteniyorsa servis concurrency ayrı test edilir. Büyük benchmark timeout ise dürüstçe raporla.

## 7. Teknik mimari ve repository

Varsayılan hızlı hackathon stack: Python 3.11 veya ortamla uyumlu 3.12; OSMnx, NetworkX, GeoPandas, Shapely, Rasterio, PyProj, NumPy, pandas, requests/httpx, pytest; Streamlit + Folium/streamlit-folium (tek app, hızlı demo). Gerekirse scipy; ML P2 için scikit-learn. Mevcut repository'de çalışır bir React/FastAPI varsa koru; yeni frontend/backend ayrımı P0 teslimini geciktirmesin. Ana hesaplamalar UI'dan bağımsız fonksiyonlar olmalı. Bağımlılıkları çalışan sürümlerle pin et; sürümler varsayılmasın, kurulum test edilsin.

Önerilen yapı:

    AGENTS.md
    README.md
    requirements.txt
    .gitignore
    app.py
    configs/
      valencia_south.yaml
      second_city.yaml
    resilience/
      __init__.py
      schema.py
      sources/
        population.py
        osm.py
        flood.py
        weather.py
        manifest.py
      geo/
        preprocess.py
        graph.py
      hazards/
        base.py
        flood.py
        heat.py
      access.py
      optimize.py
      evaluate.py
      cli.py
    scripts/
      fetch_data.py
      build_city.py
      run_benchmark.py
    data/
      raw/                 # gitignored
      processed/           # büyükler ignored
      fixtures/            # küçük, izinli, etiketli demo veri
    tests/
      test_graph.py
      test_access.py
      test_flood.py
      test_optimize.py
      test_sources.py
      test_integration.py
    reports/
      data_manifest.json
      benchmark.csv
      assumptions.md
      evidence.md
      demo_results.json

Önerilen geliştirici komutları (agent gerçekten implemente eder ve README ile tutarlı hale getirir; bunlar henüz mevcut değil):
    python -m venv .venv
    python -m pip install -r requirements.txt
    python scripts/fetch_data.py --city configs/valencia_south.yaml
    python scripts/build_city.py --city configs/valencia_south.yaml
    python -m resilience.cli run --city configs/valencia_south.yaml --hazard flood --budget 5 --seed 42
    python -m pytest -q
    python scripts/run_benchmark.py --sizes 50 500 5000 50000 --seed 42
    streamlit run app.py

Data fetch tek komut değilse README'de manuel indirme + doğru dosya adı/format ver. Aktif ağ yoksa --offline/--fixture seçeneği sun. Her download timeout, kontrollü retry, yerel cache ve hata mesajlı olsun. Raster/graph preprocessing önceden yapılıp cache'lensin; user slider değişince tüm OSM'i indirme.

## 8. Demo UI sözleşmesi

Tek dashboard, görünür kontrol paneli, şehir seçimi veya hazır AOI, risk türü, senaryo/forecast tarihi, bütçe slider'ı, erişim eşiği, düşük/orta/yüksek etki. Üç harita görünümü: baseline / risk scenario / optimized. Katmanlar: core AOI, nüfus, maruziyet, yol durumu, tesisler, seçilen müdahaleler. Legend birim, source ve zaman içermeli. Base map attribution gerekli; tile API'sini toplu indirme.

KPI kartları: tahmini erişebilen nüfus, erişim kaybı, müdahaleyle kazanılan erişim, erişim oranı, kullanılan bütçe, eşit bütçeli baseline kıyası. Her kart "estimate under scenario" veya "synthetic demonstration" etiketi taşımalı. Veriler eksikse uyarı; hayali değerle kart doldurma. Erişim süresi + coverage ölçümüyle bir grafik; sonuçlar hesaplama motorundan gelsin, hardcoded iyileşme grafiği kullanma.

UI metinleri Türkçe; teknik modül/identifier İngilizce. İngilizce demo pitch opsiyonel. Kontrastlı, renk körlüğüne uygun palet ve sayısal/etiketli legend; tek başına kırmızı/yeşil renkle durum belirtme. Offline modda kaynak ve zaman eskiyse stale; online özelliği varmış gibi görünmesin.

## 9. Kabul kriterleri (Definition of Done)

- [ ] Repo temiz ortamda dokümante edilmiş komutlarla açılır veya eksik bağımlılık net belirtilir.
- [ ] En az bir gerçek nüfus + yol + POI katmanı ve açıkça etiketlenmiş afet senaryosu kullanılır. Gerçek veri indirilemiyorsa fixture demonstrasyonu ayrı gösterilir, P0 gerçek veri kriteri "NOT MET" olarak kalır.
- [ ] Before/disrupted/restored hesapları aynı karşılaştırma alanında ölçülür. Unmapped + mapped population tutarlı; bilinmeyen ve erişilemez ayrı.
- [ ] Test: üç düğümlü directed graph reverse Dijkstra; paralel kenar/çift yön; kapalı bağlantı isolated; facility yok/empty graph; sıfır bütçe; bütçe aşımı; negative weight reddi; sliver polygon/no overlap; nodata ve nüfus korunumu.
- [ ] Test: aynı seed aynı plan, fayda doğru yönde, baseline aynı bütçe, maksimum kapsama double-count yok, 2-intervention synergy durumunda greedy sınırlılığı belgeli.
- [ ] Restore işlemi gerçekten edge durumunu ve erişim metriklerini değiştirir; sadece harita rengi değişmez.
- [ ] Kullanıcı bütçeyi değiştirince gerçek fonksiyon çalışır; sonucu plan + KPI + karşılaştırma panelinde görür.
- [ ] Benchmark gerçek çalıştırılır, yöntemler eşit koşullu; başarısız/timeout dahil raporlanır.
- [ ] Bir ikinci şehir veri paketi mümkünse test edilir; yalnız şehir parametre değişimi iddiasıyla "globally validated" yazılmaz.
- [ ] reports/evidence.md kaynak linkleri, veri tarihleri, yerel gözlem kanıtı, literatür ve sınırlamaları barındırır.
- [ ] README: problem, SDG, rakipler/boşluk, kurulumu, veri kaynakları, demo adımı, algoritma, gerçek performans, bilinen kısıtlar, ekip katkıları. Public GitHub şartı varsa kullanıcı/ekip repo yayınlamayı doğrular.

## 10. Uygulama sırası (her rolün kendi içinde, üçü eşzamanlı)

1. **Fizibilite:** P0 verileri erişilebilir mi? AOI ve data manifesti; küçük fixture oluştur. Bir kaynağın çalışmaması durumunda alternatif kararı kaydet.
2. **Dikey dilim:** fixture → gerçek data, baseline graf + tesis erişimi + population aggregation. pytest ile hesap doğrula.
3. **Sel:** afet adapter, disrupted graph, affected reachability; veri ve varsayım etiketi.
4. **Optimization:** greedy + 2 baselines + küçük exact; CLI sonuçları JSON/CSV. Önce doğruluk, sonra performans.
5. **Demo:** Streamlit harita+kontroller+KPI; cached şehir paketi. Demo senaryosunu offline test et.
6. **Benchmark ve kaynaklar:** scale test, sensitivity, README, sonuç tabloları.
7. **Genişleme:** P0 tamamlandıysa heat adapter ve maximum coverage; mümkünse ikinci şehir. Gıda/air quality yalnız veri yeterliliği izin verirse.
8. **Son kontrol:** gerçek veri/varsayım ayrımı, test sayısı, eksik kriterler, 2 dakikalık pitch, geçerli çalıştırma komutu. Yeni feature açma.

Her adım sonunda "Done / Not done / Evidence / Next" listesi oluştur. Aşama 1–4 bitmeden görsel polish, hesap açma/deploy veya yeni AI modeline zaman harcama.

## 11. Literatür ve farklılaşma araştırması

- [INFORM Risk Index methodology](https://drmkc.jrc.ec.europa.eu/inform-index/INFORM-Risk/Methodology): hazard & exposure, vulnerability, lack of coping capacity. Kavramsal temel; aynı endeksin kopyası yapılmayacak.
- [WFP HungerMap LIVE](https://hungermap.wfp.org/): çoklu risk ve gıda güvensizliği izleme. Rakip/öncül; kendi çözümünü yalnız çoklu risk dashboard'u olarak konumlandırma.
- [Anticipation Hub](https://www.anticipation-hub.org/): impact-based forecasts, erken müdahale tetikleyicileri, önceden belirlenmiş aksiyonlar ve finansman.
- [World Bank — Building Transport Resilience to Natural Disasters](https://documents.worldbank.org/curated/en/891291560793167919/pdf/From-A-Rocky-Road-to-Smooth-Sailing-Building-Transport-Resilience-to-Natural-Disasters.pdf): ulaşım ağı maruziyeti ve dayanıklılık.
- [Weiss et al., Global maps of travel time to healthcare facilities, Nature Medicine (2020)](https://www.nature.com/articles/s41591-020-1059-1): sağlık erişim haritaları, veri eksikliği ve seyahat süresi modeli. Karşılaştırma bağlamı.
- [Kar et al., Where to cool off: a geospatial framework for placement of cooling centers (2025)](https://www.ornl.gov/publication/where-cool-geospatial-framework-placement-cooling-centers): mevcut cooling center siting yaklaşımı; salt heatmap veya tesis yerleşiminin tek başına yenilik olmadığının kanıtı.
- [UNDRR Sendai Framework](https://www.undrr.org/implementing-sendai-framework/what-sendai-framework): afet risk azaltma çerçevesi.

Hipotez/farklılaşma: açık verilere dayanan şehir ölçeğinde, aynı bütçe altında, farklı hazard adapter'larını ortak graph/service coverage optimizasyonuyla değerlendiren, belirsizliği ve erişim eşitsizliğini görünür kılan tekrarlanabilir prototip. Bu yaklaşımın dünyada ilk olduğu iddia edilmez; baseline deneyleriyle göster.

## 12. İlk göreve başla

Her agent kendi rol dosyasındaki görevlerden başlayarak üç küçük çıktı üretir; bunlar birbirini beklemez:
1. Repo/ortam inventory ve plan (hangi dosyalar, hangi komutlar, blocker).
2. Kişi 1: València AOI + nüfus/OSM/afet smoke test. Kişi 2: hava/sığınak kaynakları smoke test ve fixture UI. Kişi 3: aynı fixture ile access/optimizer. API engelinde manifest ve offline fallback.
3. Kendi rolü için unit test sonucu ve örnek output contract; son blokta üçlü integration test ve gerçek şehir denemesi.

Bu dosya araştırmaya dayalı proje talimatıdır; gerçek veri dosyaları henüz indirilip birleştirilmemiş ve uygulama inşa edilmemiştir. Agent fiili doğrulama sonuçlarını reports/ altında tutacak, bu belgeyi gerçek olmayan başarı beyanlarıyla güncellemeyecektir.
