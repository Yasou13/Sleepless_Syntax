# Barcelona · Ciutat Vella / El Raval — Kanıt raporu

## B5 bilimsel doğrulama ve final kanıtı

B1–B4 çıktıları 6 bağımsız boyutta denetlendi (kaynak/lisans/SHA-256, CRS/nüfus kütle korunumu, bağımsız ters-Dijkstra erişim ve 60 ana plan doğrulaması, 108 planda baseline adilliği, 17 web export dosyasının B3 uyumu). Tüm denetimler 0 hata ile geçti; ayrıntılı rapor ve gerçek veri destekli sunum metni [B5 final kanıt raporunda](b5_final_evidence.md).

## B4 web güncellemesi

B3 hesapları mevcut sıcak hava paneline ve Gerçek Şehirler önizlemesine bağlandı. Resmî kayıt ve OSM proxy seçenekleri, iki erişim haritası, beş katman, iki hedef ve bütçe/eşik seçimi çalışır. Ayrıntı [B4 raporunda](b4_evidence.md).

## B3 resmî tesis erişimi güncellemesi

155 belediye kaynaklı kayıt ve önceki 73 OSM proxy bazında 5/10/15 dakikada aynı 97 adayla ortak motor çalıştırıldı. Sonuçlar 60 ana plan ve 48 duyarlılık planıdır. [B3 kanıtı](b3_registry_evidence.md), [erişim haritası](b3_access_maps.html), [sonuçlar](b3_registry_results.json), [manifest](b3_analysis_manifest.json). Tarih/saat açıklığı ve kapasite bilinmediğinden senaryo hazırlığı DEGRADED.

## B2 güncellemesi

Resmî tesis varyantı mevcut v2 şehir paketi üzerinden üretildi. 155 resmî tesis ve 97 ortak aday aktif B2 paketindedir. 73 OSM proxy mevcut tesis karşılaştırma paketinde yer alır. [B2 kanıtı](b2_evidence.md), [QC](b2_qc.json), [manifest](b2_data_manifest.json), [üç rollü tesis katmanı](b2_facilities.geojson).

## B1 güncellemesi — 19 Aralık 2026

Generalitat'ın resmî kayıtlarında belediye kaynaklı sığınaklar ve belediyenin tesis detayları
doğrulandı. B2 için 53 çekirdek + 102 tampon kayıt [ayrı GeoJSON girdisinde](../../data/inputs/barcelona_ciutat_vella/b1_official_facilities.geojson)
hazırdır. Doğrudan Open Data BCN dağıtımı HTTP 403, resmî tesis B1 hazırlığı PARTIAL / DEGRADED.
[B1 kanıtı](b1_evidence.md), [manifest](b1_data_manifest.json) ve [QC](b1_shelter_qc.json).
Alttaki B-1–U-4 kayıtları önceki OSM proxy paketinin kanıtlarıdır.

## Durum

| Aşama | Durum | Kanıt |
|---|---|---|
| B-1: istasyon gözlemi ve sunum eşikleri | READY / kaynak doğrulaması UNVERIFIED | [heat_card.json](heat_card.json), commit `60dd3cf` |
| B-2: belediye sınırı ve sığınak kataloğu | MISSING / NOT MET | 403 kayıtları [data_status.json](data_status.json), [data_manifest.json](data_manifest.json), [fetch_log.json](fetch_log.json) içinde korunuyor. |
| B-3: OSM şehir paketi ve serinleme erişim hesabı | DEGRADED / proxy veriyle çalıştı | [qc_report.json](qc_report.json), [b3_access_results.json](b3_access_results.json) |
| B-4: web export'u | Tam şehir + gözlem ve sağlık bağlamı | [city.json](../../web/public/data/barcelona_ciutat_vella/city.json), [heat_context.json](../../web/public/data/barcelona_ciutat_vella/heat_context.json), [plans.json](../../web/public/data/barcelona_ciutat_vella/scenarios/heat/heat/plans.json) |
| U-2 / U-3: uydu LST & NDVI öncelikli inceleme alanı ve web export'u | READY (`inspection_only`) | [urban_heat_grid.geojson](../../data/inputs/barcelona_ciutat_vella/urban_heat_grid.geojson), [layers/urban_heat_grid.geojson](../../web/public/data/barcelona_ciutat_vella/layers/urban_heat_grid.geojson), [urban_heat_grid_status.json](urban_heat_grid_status.json) |
| U-4: uydu LST/NDVI ağırlıklı serinleme erişim optimizasyonu (opt-in) | DEGRADED (`Isı ağırlıklı (SCENARIO)`) | [u4_heat_weighted_results.json](u4_heat_weighted_results.json), ayrı yerel web export [u4_web_export/barcelona_ciutat_vella/scenarios/heat/heat/plans.json](u4_web_export/barcelona_ciutat_vella/scenarios/heat/heat/plans.json) |

## Kaynaklar ve veri türleri

| Kaynak / kayıt | Dönem veya tarih | Veri türü ve durum |
|---|---|---|
| Meteocat XEMA, Barcelona – el Raval istasyonu X4. Günlük maksimum hava sıcaklığı, °C | 14–16 Ağustos 2025, UTC; girdi erişim tarihi 19 Aralık 2026 | OBSERVED, insan tarafından sağlanan CSV; üç doğrulanmış biçim/kalite kaydı. Kaynak sayfaları bağımsız doğrulanmadı. |
| [ASPB, Mortalitat atribuïble a la calor, Barcelona 2025 (PDF)](https://www.aspb.cat/wp-content/uploads/2026/02/Mortalitat-atribuible-calor-Barcelona-2025.pdf), s. 8, 12–14. El Raval maksimum sıcaklık eşikleri | 2015–2024 Haziran–Ağustos referans dönemi | SCENARIO, sağlanan YAML'dan uygulanan sunum eşikleri |
| Aynı ASPB raporu, s. 4, 19, 34. DLNM Poisson regresyon tahmini | Mayıs–Eylül 2025, POCS dönemi | MODEL_ESTIMATE, sağlanan YAML'daki yayımlanmış şehir geneli model sonucu |
| [Open Data BCN](https://opendata-ajuntament.barcelona.cat/) / [datos.gob.es](https://datos.gob.es/), Unitats_Administratives_BCN.shp/.geojson | 19 Aralık 2026, 10:42:43 UTC log kaydı | MISSING (beklenen OBSERVED), 403 Forbidden; dosya, CRS, lisans ve SHA-256 bilinmiyor |
| Aynı portallar, Red de refugios climáticos / 2017_equip_refugi.gpkg | 19 Aralık 2026, 10:42:43 UTC log kaydı | MISSING (beklenen OBSERVED), 403 Forbidden; dosya erişilemedi |
| [OSM Ciutat Vella relation 3765380](https://www.openstreetmap.org/relation/3765380), [Nominatim polygon lookup](https://nominatim.openstreetmap.org/lookup?osm_ids=R3765380&format=jsonv2&polygon_geojson=1) | 19 Aralık 2026 11:20:55 UTC indirme kaydı | OBSERVED / ODbL, geçerli ilişki poligonu doğrulandı |
| [WorldPop İspanya R2025A v1 100 m constrained](https://hub.worldpop.org/geodata/summary?id=75487) | 2025 model nüfusu, 19 Aralık 2026 indirildi | MODEL_ESTIMATE / CC BY 4.0; tam dosya 92.611.639 byte, AOI + tampon penceresi yerelde kırpıldı |
| [OSM Overpass](https://overpass-api.de/api) yaya grafı | OSM base 19 Aralık 2026 11:24:06 UTC | OBSERVED / ODbL; 20.871 düğüm, 63.684 yönlü edge (paket) |
| OSM Overpass park, bahçe ve meydan etiketleri | OSM base 19 Aralık 2026 11:27:06 UTC | OBSERVED / ODbL; 178 ham POI kaydı, kamusal serinleme proxy'si için kullanıldı |
| OSM meydanlarından aday noktalar | 19 Aralık 2026 aynı ağ kesiti | SCENARIO; 97 belgeli meydan konumu, 1 senaryo birimi/nokta |
| [Microsoft Planetary Computer STAC — Landsat Collection 2 Level-2](https://planetarycomputer.microsoft.com/api/stac/v1/collections/landsat-c2-l2/items/LC09_L2SP_197031_20250815_02_T1) (`LC09_L2SP_197031_20250815_02_T1`, Landsat 9 OLI/TIRS) | 2025-08-15 10:30:32 UTC (bulut oranı %0,09) | OBSERVED (LST °C, NDVI −1..1) + MODEL_ESTIMATE (WorldPop 2025) → SCENARIO (öncelikli inceleme alanı); READY (`inspection_only`); USGS Public Domain |

MISSING bir hazır olma durumudur. Verinin beklenen türü ayrıca belirtilmiştir. B-1 manifestinde insan girdilerinin SHA-256 kayıtları, URL'leri, birimleri, çözünürlüğü ve sınırlamaları saklanır. Meteocat ve ASPB kaynak lisansları girdi dosyalarından doğrulanamadı. B-3 manifesti OSM ve WorldPop dosyalarıyla OSMnx ham yanıtlarının URL, tarih/sürüm, birim, CRS, çözünürlük, lisans, SHA-256 ve durumunu içerir. Belediye dosyalarının tam URL, lisans ve içeriği bilinmiyor. Web bağlam export'u üç girdi raporunun SHA-256 değerini kendi provenance alanında taşır.

## B-1 — gözlem ve sağlık bağlamı

| Tarih (UTC) | Günlük maksimum (OBSERVED) | Sunum sınıfı (SCENARIO) | Kaynak |
|---|---:|---|---|
| 14.08.2025 | 35,5 °C | referans | [Meteocat X4](https://www.meteo.cat/observacions/xema/dades?codi=X4&dia=2025-08-14T00:00Z) |
| 15.08.2025 | 31,4 °C | elverişli | [Meteocat X4](https://www.meteo.cat/observacions/xema/dades?codi=X4&dia=2025-08-15T00:00Z) |
| 16.08.2025 | 37,3 °C | stres | [Meteocat X4](https://www.meteo.cat/observacions/xema/dades?codi=X4&dia=2025-08-16T00:00Z) |

Kurallar [heat_card.json](heat_card.json) içindeki eşiklerden gelir: ≤34,3 °C elverişli, 34,3 °C < değer ≤36,3 °C referans ve >36,3 °C stres. İki sınır değer ağsız testlerle sınanmıştır. Kaynak günlük özetlerinde değişken kodu ve örnek sayısı bulunmadığı için bu alanlar null, istasyon koordinatı doğrulanmadığı için geometri null olarak korunur.

ASPB şehir geneli, yayımlanmış model tahmini (MODEL_ESTIMATE): Mayıs–Eylül 2025 döneminde **370 ısıya atfedilebilir ölüm**, %95 GA **189–533**. Değer ve aralık B-1 kartında insan tarafından sağlanan ASPB girdisinden alınmıştır.

## B-2 ve B-3 — erişim kapsamı ve sonuçlar

Belediye kaynaklarının iki 403 Forbidden kaydı korundu. B-3 için OSM relation 3765380 poligonu kullanıldı (bounds 2.1630917, 41.3577346, 2.1995754, 41.3922164). Metrik CRS EPSG:25831, web CRS EPSG:4326, saat dilimi Europe/Madrid. 1500 m tampon, 15 dakikalık 4,5 km/saat yürüme ve 300 m snap payını kapsar. Nüfus hücresi merkezleri gerçek OSM poligonuna göre çekirdek olarak sınıflandırılır.

| Nüfus korunumu (kişi, MODEL_ESTIMATE) | Değer |
|---|---:|
| OSM çekirdek poligonu | 83.998,43 |
| Yaya ağına eşlenen | 83.998,43 |
| Yaya ağına eşlenemeyen | 0,00 |
| Kırpılmış raster penceresinde çekirdek dışı | 1.070.461,53 |
| Raster pencere toplamı | 1.154.459,96 |

178 OSM POI kaydından 13 park ve 60 bahçe mevcut proxy, 97 meydan aday olarak elde edildi. 170 noktanın tamamı yaya ağına eşlendi. Mevcut noktalar `OSM_proxy` (OBSERVED konum, assumed erişilebilirlik), adaylar aynı OSM konumlarından SCENARIO olarak türetilmiştir. Bilinen kısıtlı ve ücretli kayıtlar, çakışan/eşlenemeyen adaylar dışlanır. Optimizasyon adayları başlangıçtaki erişim açığına katkısına göre sıralar. Resmî belediye listesi 403. Mevcut alanların gerçek girişleri, gölgelilik/soğutma etkisi, çalışma saatleri ve kapasitesi doğrulanmadı.

Üniform, kapasitesiz maksimum kapsama senaryosu. Her yeni gölge/ağaçlandırma noktasının maliyeti 1 senaryo birimi; tüm yöntemler aynı aday havuzu ve shortlist ile değerlendirildi. Hesaplanan değerler sadece çekirdek nüfusu kapsar.

| Yaya eşiği | Bütçe (en çok nokta) | Seçilen | Mevcut erişim (kişi tahmini) | Sonraki erişim (kişi tahmini) | Ek erişim (kişi tahmini) |
|---:|---:|---:|---:|---:|---:|
| 5 dk | 3 | 3 | 66.093,92 | 74.732,20 | 8.638,27 |
| 5 dk | 5 | 5 | 66.093,92 | 79.073,22 | 12.979,29 |
| 10 dk | 3 | 3 | 81.453,05 | 83.799,64 | 2.346,59 |
| 10 dk | 5 | 4 | 81.453,05 | 83.836,29 | 2.383,24 |
| 15 dk | 3 | 3 | 83.375,80 | 83.836,29 | 460,48 |
| 15 dk | 5 | 3 | 83.375,80 | 83.836,29 | 460,48 |

Beş dakikalık eşikte üç nokta için greedy 8.638,27, rastgele 10 seed ortalaması 3.131,81 (1.733,09–4.531,91), en ucuz önce 2.043,61 ek tahmini kişi erişimi verdi. Beş nokta için sırasıyla 12.979,29, 5.749,63 (3.264,21–7.958,49), 3.574,73. Tüm bu koşular complete. Greedy marjinal kazanç kalmadığında bütçeyi tamamen harcamayabilir. Ayrı UHI/ağaçlandırma öncelik modeli için ısı adası verisi hâlâ eksik. Bu senaryo gölgelendirme/ağaçlandırma adaylarının erişim potansiyelini ölçer.

İndirme sırasında WorldPop pencere okuması başarısız oldu, aynı açık ürünün tam dosyası indirildi. Overpass durum uç noktası 406 döndü ve ilk GraphML yazımı kesintili oldu. Eksik GraphML kullanılmadı; tam OSMnx JSON yanıtından yeniden üretildi. Bağımsız [Private.coffee Overpass](https://overpass.private.coffee/) sorgusu park/meydan verisinde sunucu çalışma zamanı hatası verdi. Kayıtlar daha sonra özgün Overpass açık API'sinden alındı. Bu denemeler [fetch_log.json](fetch_log.json) içinde korunur.

Resmî belediye AOI ve iklim sığınağı belgeleri erişilebilir olursa OSM proxy varsayımları doğrulanmış girdilerle yeniden sınanmalıdır. Gerçek kapasite, erişilebilirlik saatleri ve fiziksel müdahale maliyeti bilinmiyor.

## B-4 ve sınırlamalar

- Şehir seçicisinde Barcelona · Ciutat Vella görünür. Genel bakış ve Sıcak hava sayfası aynı kaynak raporlardan üç bölüm okur: Isı gözlemi, Serinlemeye erişim ve Sağlık bağlamı.
- Tek istasyon noktasının günlük maksimum hava sıcaklığı tabloyla sunulur. Mahalle sıcaklıkları, gece sıcaklığı ve resmî sıcak dalgası veya sağlık riski sınıfları üretilmez.
- Serinlemeye erişim DEGRADED / OSM proxy senaryosu görünür. OSM çekirdek poligonu, yaya ağının çekirdekle kesişen yolları, mevcut/adayı/önerilen noktalar ve hesaplanan hücre erişim durumları haritada gösterilir. Açık erişim engelli iki belediye kaynağı 403 olarak görünür.
- ASPB tahmini Barcelona şehir geneli ve geçmiş döneme aittir. Mahallelere dağıtılmaz; güncel bireysel ölüm olasılığı veya müdahaleyle önlenen ölüm hesaplanmaz.
- Web export bağlam belgesi kendi web JSON şemasına göre doğrulanır. Şema v2 şehir paketi için AOI ve ağ şartları korunur.

## B-4 önceki bağlam koşusu (19 Aralık 2026)

| Komut / kontrol | Sonuç |
|---|---|
| `python scripts/export_web.py --city configs/barcelona_ciutat_vella.yaml --out web/public/data` | İki dosya üretildi: heat_context.json ve readiness.json. |
| `python -m pytest -q -o addopts= tests/test_barcelona_web_export.py tests/test_web_site.py` | 11 geçti. Node DOM testinde üç bölüm ve tüm şehir sekmeleri ağsız işlendi. |
| `python -m pytest -q -o addopts=` | 405 geçti (56,51 s). Dondurulmuş fixture'ın Git'teki LF baytlarını koruyan geçici temiz kopyada, UTF-8 ve kısa pytest geçici yoluyla çalıştırıldı. |
| `node --check web/app.js` | Geçti. |
| Strict JSON ve SHA-256 denetimi | 67 web JSON/GeoJSON dosyası sonlu ve 5 MB sınırında. Barcelona bağlam ve readiness şemaları doğrulandı, bağlı raporların SHA-256 değerleri eşleşti. |
| València, Manisa ve tiny_city çıktı/fikstür diff kontrolü | Değişiklik yok. Kopyalanmış València/Manisa web dosyalarının SHA-256 değerleri Barcelona export'u öncesi ve sonrasında eşit. |

## B-3 yerel doğrulama (19 Aralık 2026)

| Komut / kontrol | Sonuç |
|---|---|
| `python scripts/fetch_data.py --city configs/barcelona_ciutat_vella.yaml --only population` ve `--only osm` | WorldPop, yaya grafı ve park/bahçe/meydan kayıtları alındı; iki belediye 403 kaydı korundu. |
| `python scripts/build_city.py --city configs/barcelona_ciutat_vella.yaml --no-flood` | Şehir paketi üretildi. Raster penceresi ve hücre kütle korunumu ile yaya snap korunumu doğrulandı. |
| `python scripts/city_readiness.py --city configs/barcelona_ciutat_vella.yaml` ve `python scripts/run_scenarios.py --city configs/barcelona_ciutat_vella.yaml --no-timesfm` | City ve heat DEGRADED, dokuz bütçe/eşik planı üretildi. |
| `python scripts/export_web.py --city configs/barcelona_ciutat_vella.yaml --out web/public/data` | Barcelona için 10 web dosyası, AOI, yaya yolları, nüfus, OSM proxy/aday tesisler, hücre erişim sonuçları ve planlar üretildi. |
| `python -m pytest -q -o addopts= tests/test_b3_osm_proxy.py tests/test_barcelona_city.py tests/test_barcelona_web_export.py tests/test_web_site.py` | 19 test geçti. |
| `python -m pytest -q -o addopts=` | 409 geçti (56,34 s). Git'in özgün LF fixture baytlarını koruyan geçici temiz kopyada UTF-8 ve kısa pytest geçici yoluyla çalıştırıldı. |
| Strict JSON, şema ve boyut kontrolü | 75 web JSON/GeoJSON dosyası doğrulandı; Barcelona'nın en büyük web dosyası 1.146.410 byte. Altı gerçek kaynak dosyasının SHA-256 değeri eşleşti. |
| València, Manisa, tiny_city, şema v2 ve mevcut heat.py için Git diff | Değişiklik yok. |

## U-2 ve U-3 — uydu LST/NDVI öncelikli inceleme alanı ve web export'u

- **Kaynak:** Microsoft Planetary Computer STAC (`landsat-c2-l2`), Landsat 9 OLI/TIRS (Collection 2 Level-2), USGS Public Domain.
- **Sahne kimliği ve tarihi:** `LC09_L2SP_197031_20250815_02_T1`, `2025-08-15T10:30:32Z` (2025-08-15).
- **Çözünürlük ve pencere:** 30 m ürün çözünürlüğü (Landsat TIRS doğal 100 m çözünürlükten USGS tarafından 30 m'ye yeniden örneklenmiştir); ızgara hücresi 100 m (EPSG:25831 hesap, EPSG:4326 dışa aktarım). Yalnız AOI + 500 m tampon penceresi (`148×181` piksel / tam sahne `7781×7891`) okunmuştur; ham raster/cache saklanmaz.
- **Bulut oranı ve kalite maskesi:** Sahne bulut oranı **%0,09** (`eo:cloud_cover = 0.09`). Piksel düzeyinde USGS C2 L2 `qa_pixel` bit 0..5 maskesi ve `min_valid_fraction = 0,7` eşiği uygulanmıştır.
- **Durum ve özet değerler:** `Ağaçlandırma ve gölgelendirme` (`greening`) modülü **`READY`** (`scope: inspection_only`). Toplam **547** çekirdek hücresi, **515** sıralı öncelikli inceleme alanı hücresi. LST (`OBSERVED`): `28,48–44,81 °C` (medyan `41,98 °C`); NDVI (`OBSERVED`): `-0,017–0,709` (medyan `0,156`); WorldPop 2025 nüfus (`MODEL_ESTIMATE`) kütle korunumu doğrulandı (`84.096,16`). Web katmanı `web/public/data/barcelona_ciutat_vella/layers/urban_heat_grid.geojson` (`254.735 byte`, strict JSON, < 5 MB).
- **Sınırlamalar:**
  - Yüzey sıcaklığı (LST) hava sıcaklığı değildir; uydu geçiş anındaki (10:30 UTC) anlık yüzey ölçümüdür ve 14–16 Ağustos 2025 olay gününün tamamını temsil etmez.
  - Hücre seviyesinde mahalle uydurması yapılmaz; öncelik skoru boyutsuz bir senaryodur (`SCENARIO`), sıcaklık düşüşü, önlenen ölüm veya dikim noktası üretilmez.
  - Önceki B-1 (El Raval gözlem kartı), B-3 (OSM proxy serinleme erişimi) ve ASPB sağlık bağlamı çıktıları korunmuştur.

## U-4 — uydu LST/NDVI ağırlıklı serinleme erişim optimizasyonu (opt-in)

- **Ağırlık formülü (nüfussuz, `SCENARIO`, `varsayımsal`):** `w_cell = clip(1.0 + a_lst * z(LST) + b_ndvi * (-z(NDVI)), w_min, w_max)`. Parametreler (`configs/barcelona_ciutat_vella.yaml`): `a_lst = 0,5`, `b_ndvi = 0,5`, `w_min = 1,0`, `w_max = 2,0`. U-1 `priority_score` ve nüfus kullanılmaz (nüfus iki kez sayılmaz).
- **Eşleme ve kütle korunumu:** Ağırlık her talep hücresinin merkezine uygulanır (`pop_est × w_cell`), ardından mevcut yaya düğümü snap'iyle toplanır. Çekirdek nüfus (`83.998,43` kişi) birebir korunur; ısı ağırlıklı toplam ayrı alandır (`114.554,11` birimsiz). Maskeli/null ısı hücresine düşen **9 / 648** talep hücresi (%1,39; `95,36` kişi, %0,11) nötr `1,0` ağırlık ve `heat_grid_masked_or_null` etiketi aldı; ısı ızgarası dışında kalan talep yoktur (`0 / 648`). Gerçekleşen ağırlık aralığı: `1,000–1,993` (ortalama `1,263`).
- **İki plan karşılaştırması — Plan A (yalnız nüfus, 1,0) vs Plan B (ısı ağırlıklı):** İki plan ve tüm baseline'lar (greedy, rastgele 10 seed, en ucuz önce) her eşikte **aynı birleşik aday havuzuyla** (5 dk'da 61, 10/15 dk'da 60 aday) çalıştırıldı.

| Eşik · Bütçe | Ortak aday | Plan A ek nüfus (kişi) | Plan B ek nüfus (kişi) | Nüfus farkı (B − A) | Plan A ısı ağırlıklı kazanç (birimsiz) | Plan B ısı ağırlıklı kazanç (birimsiz) | Isı ağırlıklı fark (B − A) |
|---|---:|---:|---:|---:|---:|---:|---:|
| 5 dk · 3 | 2 / 3 (`osm_way_20355807` → `osm_way_249408855`) | 8.638,27 | 8.631,72 | −6,55 (−0,008 yp) | 11.569,63 | 12.010,10 | +440,47 (+0,385 yp) |
| 5 dk · 5 | 5 / 5 (aynı küme) | 12.979,29 | 12.979,29 | 0,00 (0,000 yp) | 17.219,73 | 17.219,73 | 0,00 (0,000 yp) |
| 10 dk · 3 | 3 / 3 (aynı küme) | 2.346,59 | 2.346,59 | 0,00 (0,000 yp) | 2.603,23 | 2.603,23 | 0,00 (0,000 yp) |
| 10 dk · 5 | 4 / 4 (aynı küme) | 2.383,24 | 2.383,24 | 0,00 (0,000 yp) | 2.639,88 | 2.639,88 | 0,00 (0,000 yp) |
| 15 dk · 3 | 3 / 3 (aynı küme) | 460,48 | 460,48 | 0,00 (0,000 yp) | 585,26 | 585,26 | 0,00 (0,000 yp) |
| 15 dk · 5 | 3 / 3 (aynı küme) | 460,48 | 460,48 | 0,00 (0,000 yp) | 585,26 | 585,26 | 0,00 (0,000 yp) |

- **Plan B baseline kıyası (5 dk · 3 bütçe, ısı ağırlıklı kapsama `SCENARIO, birimsiz`):** Greedy `12.010,1`, rastgele 10 seed ortalaması `5.791,6` (`1.646,0–10.457,4`), en ucuz önce `3.045,3`.
- **Duyarlılık (yalnız LST, yalnız NDVI, birleşik):** Tüm eşik ve bütçelerde (`5/10/15 dk × 3/5 bütçe`) yalnız LST, yalnız NDVI ve birleşik ağırlık **aynı aday kümesini** (`3/3`, `5/5`, `4/4`) seçmiştir. Ağırlıklandırmanın seçime etkisi 5 dk / 3 bütçede 1 aday değişimiyle sınırlıdır; 5 dk / 5 bütçede ve 10–15 dk eşiklerinde üniform ve ağırlıklı planlar aynı aday kümesinde birleşmektedir.
- **Sınırlamalar:**
  - LST tek sahneli (`LC09_L2SP_197031_20250815_02_T1`, 2025-08-15 10:30 UTC) uydu yüzey sıcaklığıdır; hava sıcaklığı değildir ve 14–16 Ağustos 2025 olay gününü temsil etmez. Düşük NDVI az bitki örtüsünü gösterir.
  - Mevcut serinleme tesisleri hâlâ OSM proxy'dir (resmî belediye sığınağı listesi 403); bu nedenle `heat` modülü genel durumu `DEGRADED` kalır.
  - Ağırlık parametreleri (`a_lst`, `b_ndvi`, `w_min`, `w_max`) varsayımsaldır; ısı ağırlıklı kapsama birimsiz bir senaryo metriğidir, kişi sayısı değildir.
  - Ortak `web/public/data/index.json` ve `web/` kodu değiştirilmemiştir; U-4 web çıktısı ayrı yerel kök altında ([u4_web_export](u4_web_export/barcelona_ciutat_vella/scenarios/heat/heat/plans.json)) üretilmiştir.
