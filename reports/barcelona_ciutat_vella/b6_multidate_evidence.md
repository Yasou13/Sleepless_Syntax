# B6 — Çok Tarihli Uydu Analizi (2025 Yaz) ve Optimizasyon Kararlılığı

**Tarih:** 19 Aralık 2026 · **Bölge:** `barcelona_ciutat_vella` · **Hesaplama:** **MET** · **Modül hazırlık durumu:** **DEGRADED**

Bu rapor, Barcelona · Ciutat Vella için mevcut tek sahneli (`2025-08-15`, `LC09_L2SP_197031_20250815_02_T1`) Landsat 9 analizini Haziran–Eylül 2025 dönemindeki tüm uygun **Landsat 8 ve 9 Collection 2 Level-2** sahnelerine genişletir; ortak 100 m ızgarada çok tarihli yüzey sıcaklığı (LST) ve bitki örtüsü (NDVI) kompozitini, kalıcı ısı adası bölgelerini ve B2 resmî tesis paketi (155 resmî tesis + 97 ortak OSM meydan adayı) üzerindeki günler arası optimizasyon kararlılığını belgeler.

Mevcut tek sahneli (`2025-08-15`) girdi (`data/inputs/barcelona_ciutat_vella/urban_heat_grid.geojson`), B3 çıktıları ve eski OSM proxy arşivi değiştirilmeden korunmuştur.

---

## 1. Sahne Envanteri ve QA_PIXEL Maskeleme (Haziran–Eylül 2025)

Planetary Computer STAC (`landsat-c2-l2`, platformlar `landsat-8`, `landsat-9`, dönem `2025-06-01/2025-09-30`, AOI + 500 m tampon) üzerinden **29 sahne** listelendi:
- **7 sahne** tam sahne bulut oranı (`eo:cloud_cover ≥ %20`) nedeniyle elendi (`excluded_scene_cloud`).
- **22 sahnenin** Ciutat Vella + 500 m tampon COG pencereleri (`lwir11`, `red`, `nir08`, `qa_pixel`; 148×181 piksel) okundu ve USGS Collection 2 Level-2 `QA_PIXEL` bit `0..5` (Fill, Dilated Cloud, Cirrus, Cloud, Cloud Shadow, Snow) maskesi uygulandı.
- **4 sahne** tam sahnede düşük bulutlu görünmesine karşın Ciutat Vella çekirdeğindeki yerel bulut/maske nedeniyle elendi (`excluded_local_cloud`, AOI geçerli 100 m hücre oranı `< %70`: `2025-06-12` %58,1, `2025-06-19` %0,0, `2025-07-22` %0,0, `2025-09-15` %15,7).
- **18 sahne** (`10 Landsat 8 + 8 Landsat 9`, tarih aralığı `2025-06-11` – `2025-09-23`, yaklaşık 10:30–10:37 UTC) AOI'nin en az `%72,8`'inde geçerli LST+NDVI verisi sağladı ve kompozit ile sahne bazlı optimizasyona dahil edildi (`failed = 0`).

| Tarih (UTC) | Uydu | Sahne ID | Sahne bulut % | Pencere geçerli piksel | AOI geçerli hücre (547) | AOI LST medyan (°C) | Durum |
|---|---|---|---:|---:|---:|---:|---|
| 2025-06-03 | landsat-9 | `LC09_L2SP_198031_20250603_02_T1` | 25,06% | — | — | — | `excluded_scene_cloud` |
| 2025-06-04 | landsat-8 | `LC08_L2SP_197031_20250604_02_T1` | 22,39% | — | — | — | `excluded_scene_cloud` |
| 2025-06-11 | landsat-8 | `LC08_L2SP_198031_20250611_02_T1` | 13,78% | 72,5% | 86,5% (473) | 43,5 | **included** |
| 2025-06-12 | landsat-9 | `LC09_L2SP_197031_20250612_02_T1` | 16,78% | 75,5% | 58,1% (318) | 36,2 | `excluded_local_cloud` |
| 2025-06-19 | landsat-9 | `LC09_L2SP_198031_20250619_02_T1` | 5,78% | 0,0% | 0,0% (0) | — | `excluded_local_cloud` |
| 2025-06-20 | landsat-8 | `LC08_L2SP_197031_20250620_02_T1` | 1,92% | 88,0% | 83,0% (454) | 43,0 | **included** |
| 2025-06-27 | landsat-8 | `LC08_L2SP_198031_20250627_02_T1` | 0,88% | 93,8% | 88,8% (486) | 44,2 | **included** |
| 2025-06-28 | landsat-9 | `LC09_L2SP_197031_20250628_02_T1` | 0,30% | 93,4% | 93,1% (509) | 46,2 | **included** |
| 2025-07-05 | landsat-9 | `LC09_L2SP_198031_20250705_02_T1` | 68,19% | — | — | — | `excluded_scene_cloud` |
| 2025-07-06 | landsat-8 | `LC08_L2SP_197031_20250706_02_T1` | 16,31% | 84,1% | 97,1% (531) | 43,4 | **included** |
| 2025-07-13 | landsat-8 | `LC08_L2SP_198031_20250713_02_T1` | 7,99% | 100,0% | 99,1% (542) | 40,7 | **included** |
| 2025-07-14 | landsat-9 | `LC09_L2SP_197031_20250714_02_T1` | 2,03% | 83,7% | 95,6% (523) | 44,2 | **included** |
| 2025-07-21 | landsat-9 | `LC09_L2SP_198031_20250721_02_T1` | 16,23% | 96,9% | 91,2% (499) | 41,1 | **included** |
| 2025-07-22 | landsat-8 | `LC08_L2SP_197031_20250722_02_T1` | 15,58% | 0,0% | 0,0% (0) | — | `excluded_local_cloud` |
| 2025-07-29 | landsat-8 | `LC08_L2SP_198031_20250729_02_T1` | 2,83% | 96,7% | 93,1% (509) | 37,4 | **included** |
| 2025-07-30 | landsat-9 | `LC09_L2SP_197031_20250730_02_T1` | 24,66% | — | — | — | `excluded_scene_cloud` |
| 2025-08-06 | landsat-9 | `LC09_L2SP_198031_20250806_02_T1` | 16,09% | 67,8% | 72,8% (398) | 38,5 | **included** |
| 2025-08-07 | landsat-8 | `LC08_L2SP_197031_20250807_02_T1` | 4,74% | 84,5% | 90,9% (497) | 39,3 | **included** |
| 2025-08-14 | landsat-8 | `LC08_L2SP_198031_20250814_02_T1` | 3,19% | 97,6% | 92,9% (508) | 42,7 | **included** |
| 2025-08-15 | landsat-9 | `LC09_L2SP_197031_20250815_02_T1` | 0,09% | 94,4% | 95,1% (520) | 42,0 | **included** (B3 tek sahne ref.) |
| 2025-08-22 | landsat-9 | `LC09_L2SP_198031_20250822_02_T1` | 9,79% | 79,8% | 99,5% (544) | 40,0 | **included** |
| 2025-08-23 | landsat-8 | `LC08_L2SP_197031_20250823_02_T1` | 15,27% | 88,2% | 89,4% (489) | 38,3 | **included** |
| 2025-08-30 | landsat-8 | `LC08_L2SP_198031_20250830_02_T1` | 0,76% | 84,0% | 100,0% (547) | 36,6 | **included** |
| 2025-08-31 | landsat-9 | `LC09_L2SP_197031_20250831_02_T1` | 13,00% | 85,1% | 94,5% (517) | 37,2 | **included** |
| 2025-09-07 | landsat-9 | `LC09_L2SP_198031_20250907_02_T1` | 35,61% | — | — | — | `excluded_scene_cloud` |
| 2025-09-08 | landsat-8 | `LC08_L2SP_197031_20250908_02_T1` | 55,39% | — | — | — | `excluded_scene_cloud` |
| 2025-09-15 | landsat-8 | `LC08_L2SP_198031_20250915_02_T1` | 1,94% | 41,0% | 15,7% (86) | 31,9 | `excluded_local_cloud` |
| 2025-09-16 | landsat-9 | `LC09_L2SP_197031_20250916_02_T1` | 36,41% | — | — | — | `excluded_scene_cloud` |
| 2025-09-23 | landsat-9 | `LC09_L2SP_198031_20250923_02_T1` | 8,50% | 79,8% | 100,0% (547) | 30,7 | **included** |

Tüm sahnelerin STAC URL, USGS Public Domain lisansı ve SHA-256 özetleri [b6_multidate_manifest.json](b6_multidate_manifest.json) içindedir.

---

## 2. Ortak 100 m Izgarada Çok Tarihli Kompozit ve Kalıcı Isı Adası

Ortak 547 hücreli Ciutat Vella 100 m ızgarasında (EPSG:25831 hesap, EPSG:4326 export; minimum 3 geçerli sahne şartı) 18 sahneden üretilen kompozit:

- **Kapsama iyileşmesi:** Geçerli LST+NDVI hücre sayısı tek sahneli `2025-08-15` analizindeki **515/547 (%94,1)** düzeyinden **545/547 (%99,6)** düzeyine yükseldi. Çekirdek talep eşlemesinde maskeli/nötr ağırlıklı talep hücresi sayısı **9 hücreden (95,36 kişi) 0 hücreye (0,00 kişi)** düştü — 648 çekirdek talep hücresinin tamamı (%100) doğrudan uydu gözlemleriyle ağırlıklandırıldı.
- **Çok tarihli LST medyanı:** Medyan **40,79 °C**, ortalama **39,54 °C**, aralık **27,55–44,09 °C** (hücreler arası IQR **3,76 °C**).
- **Günler arası LST değişkenliği (hücre bazlı):** Standart sapma medyanı **3,67 °C** (aralık `0,95–4,63 °C`), IQR medyanı **4,44 °C** (aralık `0,69–6,50 °C`).
- **Çok tarihli NDVI medyanı:** Medyan **0,149**, ortalama **0,188**, aralık **-0,077–0,710**.
- **Kalıcı ısı adası (Persistent Heat Island):** En az 3 geçerli sahnede gözlenen ve geçerli sahnelerin en az `%75`'inde U-4 ısı ağırlığı `w ≥ 1,5` olan **118 hücre (%21,7)** kalıcı ısı adası olarak işaretlendi. Geçerli sahnelerin en az `%75`'inde yüksek görece yüzey sıcaklığı (`z(LST) ≥ 1,0`) gösteren **7 hücre** tespit edildi.
- **Kompozit ağırlıklı çekirdek toplamı:** `113.197,77` birimsiz öncelik birimi (83.998,43 tahmini kişi nüfusundan ayrı tutulur; tek sahneli `2025-08-15` toplamı `114.554,11` birim).

---

## 3. Günler Arası Optimizasyon Kararlılığı (B2 Resmî Tesisler · 97 Ortak Aday)

Ortak v2 `plan()` motoru (`official_registry`, 155 resmî tesis, 97 ortak OSM meydan adayı, shortlist yok, seed 42, 10 rastgele baseline seed'i) her bir 18 uygun sahne, çok tarihli medyan kompozit ve `2025-08-15` tek sahne referansı için ayrı ayrı çalıştırıldı (toplam 90 sahne planı + 15 kompozit/referans/üniform plan):

| Eşik · Bütçe | Benzersiz aday kümesi | Çiftler arası Jaccard (ort. / min–max) | Kompozitle birebir eşleşme | Kompozit vs 2025-08-15 Jaccard | Ek erişim kişi (min–max / kompozit) | Kompozit ref. ısı birimi (min–max / kompozit) |
|---|---:|---:|---:|---:|---:|---:|
| **5 dk · b=1** | 2 | **0,8889** (0,00–1,00) | 17/18 | **1,0000** | 462,70–544,16 / **544,16** | 648,36–907,32 / **907,32** |
| **5 dk · b=3** | 2 | **0,8170** (0,50–1,00) | 14/18 | **1,0000** | 1.302,82–1.400,04 / **1.400,04** | 1.951,10–1.982,85 / **1.982,85** |
| **5 dk · b=5** | **1** | **1,0000** (1,00–1,00) | **18/18** | **1,0000** | 1.952,43–1.952,43 / **1.952,43** | 2.718,02–2.718,02 / **2.718,02** |
| **5 dk · b=10** | **1** | **1,0000** (1,00–1,00) | **18/18** | **1,0000** | 2.730,26–2.730,26 / **2.730,26** | 3.562,32–3.562,32 / **3.562,32** |
| **10 dk · b=5** | **1** | **1,0000** (1,00–1,00) | **18/18** | **1,0000** | 240,15–240,15 / **240,15** | 244,64–244,64 / **244,64** |

### Ana kararlılık bulguları
1. **5 dk / bütçe 5, bütçe 10 ve 10 dk / bütçe 5 ayarlarında %100 kararlılık:** 18 farklı yaz sahnesinin tamamında (`18/18`, pairwise Jaccard = `1,0000`) ve çok tarihli medyan kompozitte birebir aynı aday kümeleri seçildi. Ana karar ayarında (5 dk / b=5) her koşulda tutarlı biçimde öncelik kazanan 5 çekirdek aday:
   - *Plaça del Portal de la Pau* (`osm_relation_1714642`, 18/18)
   - *Plaça de la Vila de Madrid* (`osm_relation_305087`, 18/18)
   - *Plaça del Mar* (`osm_relation_21279781`, 18/18)
   - *Plaça de Correus* (`osm_way_57683714`, 18/18)
   - *Plaça de Charles Darwin* (`osm_way_74070545`, 18/18)
2. **Küçük bütçelerde (b=1 ve b=3) sınırlı günler arası duyarlılık:**
   - **b=1:** 17/18 sahnede (%94,4) *Plaça del Portal de la Pau* (+544,16 kişi) birinci seçilirken yalnızca `2025-06-20` sahnesinde (`LC08_L2SP_197031_20250620_02_T1`) *Plaça de la Vila de Madrid* (+462,70 kişi) öne geçti.
   - **b=3:** *Plaça del Portal de la Pau* (18/18) ve *Plaça de la Vila de Madrid* (18/18) tüm günlerde sabit kaldı; 3. sıra 14/18 sahnede (%77,8) *Plaça del Mar* (+1.400,04 kişi), 4/18 sahnede (`2025-07-21`, `2025-07-29`, `2025-08-06`, `2025-08-23`) *Plaça de Correus* (+1.302,82 kişi) oldu. Bütçe 5'e çıktığında iki aday da aynı anda seçildiğinden bu fark ortadan kalkar.
3. **Tek sahneli 2025-08-15 analiziyle doğrulama:**
   - Çok tarihli medyan kompozit, test edilen 5 ayarın tamamında `2025-08-15` tek sahne planıyla **Jaccard = 1,0000** (sıfır aday değişimi) ile örtüştü.
   - B3 çapraz doğrulamasında hem korunan `urban_heat_grid.geojson` hem de B6 içinde STAC'tan taze işlenen `LC09_L2SP_197031_20250815_02_T1` sahnesi tüm 5 ayarda B3 sonuçlarıyla birebir (`exact_match = true`) eşleşti.

---

## 4. Çıktılar, Sınırlamalar ve Doğrulama

### Üretilen dosyalar (tümü `< 5 MB`)
- [b6_multidate_manifest.json](b6_multidate_manifest.json) — 29 sahnelik STAC envanteri, filtreleme nedenleri, lisans, URL ve SHA-256 kayıtları.
- [b6_multidate_results.json](b6_multidate_results.json) (314 KB) — sahne bazlı 90 plan, kompozit/referans/üniform planlar, Jaccard/frekans kararlılık metrikleri ve B3 çapraz doğrulaması.
- [b6_multidate_composite.geojson](b6_multidate_composite.geojson) (1,28 MB) ve `data/inputs/barcelona_ciutat_vella/urban_heat_grid_multidate_2025.geojson` (1,28 MB) — U-1 sözleşmesine uyumlu 547 hücreli çok tarihli 100 m kompozit.
- Web eklemeli export'lar: `web/public/data/barcelona_ciutat_vella/scenarios/heat/registry/multidate_summary.json` (136 KB) ve `multidate_composite.geojson` (1,28 MB); `city.json` içinde `multidate_heat_analysis` ve `multidate_heat_layer` alanları eklendi, mevcut tek sahneli (`registry`) ve OSM proxy (`heat`) çıktıları bozulmadan korundu.

### Sınırlamalar
- Tüm sonuçlar **kapasitesiz (`uncapacitated`)** ve yaya ağına dayalı retrospektif senaryo tahminleridir; "kurtarılan kişi", "önlenen ölüm" veya "sıcaklık düşüşü" iddia edilmez.
- Landsat 8/9 LST, uydu geçiş saatindeki (~10:30 UTC) gündüz yüzey sıcaklığıdır; mahalle hava sıcaklığı veya gece ısı stresi ölçümü değildir.
- 2025 WorldPop nüfusu, 2025 yaz Landsat sahneleri ve 2026 OSM/belediye tesis kayıtları farklı tarihlerdedir; tesis açıklığı/kapasitesi ve 97 meydan adayının fiziksel fizibilitesi hâlâ doğrulanmamıştır (`DEGRADED`).
- Barcelona şehir geneline ait ASPB ölüm tahmini bu Ciutat Vella analizine karıştırılmamıştır.

### Çalıştırma ve test kanıtı
```powershell
.venv\Scripts\python.exe scripts\run_barcelona_b6_multidate.py --use-cache
.venv\Scripts\python.exe scripts\export_barcelona_b6.py
.venv\Scripts\python.exe -m pytest -q tests/test_barcelona_b6_multidate.py tests/test_barcelona_b4.py tests/test_barcelona_b5_audit.py
```
- B6 + B4 + B5 doğrulama: **10 passed** (tüm B3 çapraz kontrolleri, U-1 sözleşme doğrulaması, GeoJSON/city şema doğrulaması ve 5 MB sınırları geçti).
- Tam test paketi (`$env:PYTHONUTF8=1; .venv\Scripts\python.exe -m pytest -q`): **526 passed, 7 skipped** (0 failed, çıkış kodu 0).
