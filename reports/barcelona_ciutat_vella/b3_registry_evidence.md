# B3 — Resmî serinleme erişimi ve optimizasyon

**Hesaplama MET, veri hazırlığı DEGRADED.** B2 resmî kayıt varyantı ve önceki OSM proxy paketi ortak v2 `plan()` motoruyla karşılaştırıldı. Kayıtlı tesislerin senaryoda tamamının kullanılabilir olduğu varsayılır. Sonuçlar kapasitesiz, yaya ağına dayalı model tahminleridir. Kaynak tarihleri farklıdır ve 2025 sıcak hava olayının gerçek erişim durumunu ölçmez.

## 1. Başlangıç erişimi

Çekirdek nüfus 83.998,43 tahmini kişi (648 hücre), tampon yalnız tesis ve ağ kapsamına dahil. Ağa eşlenemeyen çekirdek nüfus 0. Resmî kayıtlı mevcut tesis 155, OSM proxy 73, aday havuzu 97. Sabit yürüme hızı 4,5 km/saat.

| Yaya eşiği | Resmî erişen (kişi) | Resmî erişemeyen (kişi) | OSM proxy erişen (kişi) | Proxy erişemeyen (kişi) | Resmî / proxy kapsama |
|---|---:|---:|---:|---:|---:|
| 5 dk | 79.641,29 | 4.357,14 | 66.093,92 | 17.904,51 | %94,81 / %78,68 |
| 10 dk | 83.265,46 | 732,97 | 81.453,05 | 2.545,39 | %99,13 / %96,97 |
| 15 dk | 83.819,10 | 179,33 | 83.375,80 | 622,63 | %99,79 / %99,26 |

Yayımlanmış çalışma saatleri olan 132 tesis varsayımıyla 5 dk erişim 78.370,69 kişi (%93,30); yalnız 123 kapalı tesis varsayımıyla 79.216,45 kişi (%94,31). Her iki alt kümenin 10 ve 15 dakika sonuçları JSON'dadır. Saat bilgisine sahip olmak seçilen saatte açık olmayı doğrulamaz. 23 kayıt bilinmeyen saatli; kapasite, ücret, grev ve mevsim koşulları B1/B2'de kayıtlıdır.

## 2. Isı önceliği ve erişemeyen bölgeler

U-4 nüfussuz ağırlık formülü `clip(1 + 0,5*z(LST) + 0,5*(-z(NDVI)), 1, 2)` kullanıldı. 15.08.2025 Landsat 9 sahnesi LC09_L2SP_197031_20250815_02_T1, 10:30:32 UTC, 30 m ürün (termal bant 100 m'den örneklendi), 100 m ısı grid'i. LST yüzey sıcaklığıdır; NDVI bitki örtüsü göstergesidir. Nüfus yalnız kapsama hesabında bir kez ağırlıkla çarpılır. Çekirdek ağırlıklı toplam **114.554,11 birimsiz öncelik birimi**; 83.998,43 kişi tahmininden ayrı tutulur. Dokuz maskeli talep hücresi (95,36 kişi) nötr 1,0 ağırlıkla işaretlendi. Isı grid'i dışı talep yok.

Varsayımsal yüksek ısı önceliği `w ≥ 1,5` eşiğiyle 139 grid poligonu işaretlendi (maskeli alanlar unknown). Resmî mevcut tesisler senaryosunda 5 dakika eşiğinde 12 yüksek öncelikli grid poligonunda erişim açığı vardır. Bunlarda toplam 866,77 tahmini kişi ve 1.451,74 ağırlıklı erişim açığı birimi bulunur. 10/15 dakika eşiklerinde bu tanıma uyan açık kalmadı; diğer erişim açıkları ayrı tutulur.

| İlk beş bölge, 5 dk | Konum (lon, lat, WGS84) | Ulaşamayan tahmini kişi | Ağırlıklı açık (birim) |
|---|---|---:|---:|
| `uhi_4308_45817` | 2.17296, 41.38431 | 167,44 | 254,31 |
| `uhi_4311_45805` | 2.17668, 41.37352 | 93,67 | 186,70 |
| `uhi_4313_45809` | 2.17903, 41.37714 | 95,42 | 169,00 |
| `uhi_4311_45806` | 2.17667, 41.37442 | 85,24 | 157,10 |
| `uhi_4316_45813` | 2.18257, 41.38077 | 76,42 | 123,56 |

Bu koordinatlar poligon temsil noktalarıdır. [Öncelik katmanı](b3_priority.geojson) gerçek ısı grid'i geometrileri, LST/NDVI, ağırlık, maske ve eşlenen ağ talebi ile eşik bazlı açık/rank taşır. Ağ çekirdek nüfusu merkez eşlemesiyle ısı grid'ine aktarılır; U-1'in ayrı alan-ağırlıklı nüfus toplamı optimizasyon nüfusu olarak kullanılmaz.

## 3. Bütçe ve iki odaklı plan

Her iki mevcut tesis senaryosunda 97 OSM meydan adayının tamamı, aynı ağ ve nüfus, aynı maliyet (1 soyut bütçe birimi/nokta), aynı eşik ve bütçe, aynı seed 42 kullanıldı. Shortlist yok. Nüfus planı uniform, ısı planı LST/NDVI ağırlıklı. Her iki planı sabit birleşik LST/NDVI referansıyla ayrıca değerlendirdik.

| Eşik | Bütçe | Nüfus planı ek kişi / referans ısı birimi | Isı planı ek kişi / referans ısı birimi |
|---|---:|---:|---:|
| 5 dk | 1 | 567,53 / 783,92 | 544,16 / 892,32 |
| 5 dk | 3 | 1.423,41 / 1.828,89 | 1.400,04 / 1.937,29 |
| 5 dk | 5 | 1.975,79 / 2.538,71 | 1.952,43 / 2.647,11 |
| 5 dk | 10 | 2.730,26 / 3.477,88 | 2.730,26 / 3.477,88 |
| 10 dk | 1 | 154,24 / 154,24 | 154,24 / 154,24 |
| 10 dk | 3–10 | 240,15 / 241,03 | 240,15 / 241,03 |
| 15 dk | 1–10 | 17,18 / 17,18 | 17,18 / 17,18 |

5 dk/5 birimde ısı planı nüfus planından tahminen 23,37 kişi daha az ek erişim ve 108,40 birim daha fazla referans öncelik kapsaması sağlıyor. Bir aday değişir. 10 dk'da iki, 15 dk'da bir faydalı nokta seçildikten sonra greedy ek kazanç bulamadığı için kalan bütçeyi harcamaz. 162,15 tahmini kişi mevcut yönlü ağ modelinde hiçbir merkeze ulaşan rota bulamamaktadır; bu kalan nüfus ağ verisi ve yaya bağlantısı yönünden ayrı inceleme gerektirir.

Ana JSON'daki `objective_comparison` her iki baz için 30 nüfus/ısı planı çiftinin ortak ve değişen adaylarını, kişi farkını ve sabit referans ısı birimi farkını doğrudan taşır.

2015–2030 WorldPop 2025 ve güncel OSM ağı ile önceki OSM proxy başlangıç ölçümleri yeniden üretildi. Arşivdeki B-3 ve U-4 raporları 60/60+ aday shortlist politikası kullanıyordu. B3 tam ortak 97 adayla her iki bazı yeniden hesapladı. Örneğin önceki proxy 5 dk/5 birim nüfus planı son erişimi 79.073,22, aynı bazın yeni 97 adayla son erişimi 79.179,75 kişi. Resmî bazda aynı plan türü ve bütçeyle 81.617,08 kişi. Ayrıntılı baz farkları ve eski raporla karşılaştırma ana JSON'dadır.

## 4. Yöntem kıyası

Her plan üç yöntemle tamamlandı; 60 ana + 48 duyarlılık planı, toplam 1.080 rastgele seed çalıştırması (42–51). Greedy marjinal kazanç/maliyet kullanır, en ucuz önce eşit maliyetlerde deterministik kimlik sırası kullanır. Rastgele ortalama ve min–max her planda korunur. Örnek, resmî baz, 5 birim bütçe:

| Eşik · odak | Greedy ek kişi / ısı birimi | Rastgele ortalama ek kişi (aralık) / ısı birimi | En ucuz önce ek kişi / ısı birimi |
|---|---:|---:|---:|
| 5 dk · nüfus | 1.975,79 / 2.538,71 | 369,74 (167,44–523,64) / 498,68 | 391,01 / 607,40 |
| 5 dk · ısı | 1.952,43 / 2.647,11 | 369,74 (167,44–523,64) / 498,68 | 391,01 / 607,40 |
| 10 dk · her iki odak | 240,15 / 241,03 | 23,84 (0–154,24) / 23,93 | 154,24 / 154,24 |
| 15 dk · her iki odak | 17,18 / 17,18 | 1,72 (0–17,18) / 1,72 | 0 / 0 |

5 dk örneğinde rastgele referans ısı birimi aralığı 254,31–798,16. Diğer eşik, bütçe, ağırlık ve proxy yöntem sonuçlarının tüm run kayıtları [b3_registry_results.json](b3_registry_results.json) ve [b3_registry_sensitivity.json](b3_registry_sensitivity.json) içinde bulunur. Tam arama 97 aday nedeniyle atlandı; greedy global optimum olarak yorumlanmaz.

## 5. Duyarlılık

Dört parametre alternatifi birleşik (0,5/0,5) ağırlığa karşı test edildi: yalnız LST (0,5/0), yalnız NDVI (0/0,5), LST baskın (0,75/0,25), NDVI baskın (0,25/0,75). Ağırlık sınırı bütün koşularda [1,2]. Her varyantın kendi optimizasyon hedefi ve aynı birleşik referans ağırlığında yeniden değerlendirmesi saklandı. Örnek 5 dk / 5 birim:

| Ağırlık | Ek kişi | Birleşik referans ek birim | Birleşik plana ortak aday |
|---|---:|---:|---:|
| Birleşik | 1.952,43 | 2.647,11 | 5/5 |
| Yalnız LST | 1.952,43 | 2.647,11 | 5/5 |
| Yalnız NDVI | 1.954,92 | 2.548,65 | 2/5 |
| LST baskın | 1.952,43 | 2.647,11 | 5/5 |
| NDVI baskın | 1.952,43 | 2.647,11 | 5/5 |

5 dk/3 birimde LST baskın alternatif 1.302,82 kişi ve 1.917,93 birleşik birim verir; birleşikle iki ortak aday. 5 dk/1 birimde yalnız NDVI ilk seçimi nüfus planına çevirir. 5 dk/10 birimde tüm alternatifler aynı on aday kümesine ulaşır. 10/15 dk eşiklerinde bütün duyarlılık alternatifleri aynı seçilen kümeye ve kazanıma ulaşır. [48 duyarlılık planı](b3_registry_sensitivity.json) tüm pozitif bütçeler ve üç eşik içindir; değerlendirme varsayımsal parametre duyarlılığıdır.

## 6. Müdahale yol haritası ve uygulanabilirlik

Örnek, 5 dk / 5 birim / birleşik ısı planı. Kümülatif değerler ek erişim tahminidir:

| Sıra | OSM aday konumu | Maliyet | Ek kişi | Ek ısı birimi | Kümülatif ek kişi |
|---:|---|---:|---:|---:|---:|
| 1 | Plaça del Portal de la Pau | 1 | 544,16 | 892,32 | 544,16 |
| 2 | Plaça de la Vila de Madrid | 1 | 462,70 | 642,17 | 1.006,86 |
| 3 | Plaça del Mar | 1 | 393,18 | 402,79 | 1.400,04 |
| 4 | Plaça de Correus | 1 | 295,96 | 383,44 | 1.696,00 |
| 5 | Plaça de Charles Darwin | 1 | 256,43 | 326,38 | 1.952,43 |

97 konum OSM `place=square` geometrilerinden türetilmiştir. Geçici serinleme noktası ya da gölgelik seçeneği olarak araştırılabilir. Fiziksel alan, mülkiyet/izin, altyapı, gölge süresi, termal performans, işletme ve gerçek para maliyetleri doğrulanmadı; tüm adaylar `feasibility=unverified`, 1 soyut maliyet birimi ve null kapasite ile etiketli. İki aynı adlı aday (Plaça del Pi) saha eşleştirmesi için, dört resmî tesisle aynı yaya düğümündeki aday B2'deki eşleşme için işaretlendi. Bunlar ortak havuzda aynen korundu. Gölgelik veya serinleme etkisi hesaplanmış gibi yorumlanamaz. Müdahale türü, bütçe, seçilen kimlik, geometri ve her adımın kişi/ısı kazanımları [b3_registry_roadmap.json](b3_registry_roadmap.json) ve [97 aday katmanı](b3_interventions.geojson) içindedir.

## 7. Teslim ve kanıt

- [Çevrimdışı erişim haritaları (HTML)](b3_access_maps.html) — 5/10/15 dk, 0/1/3/5/10 bütçe, nüfus veya LST/NDVI planı seçilebilir; iki baz yan yana.
- [Resmî erişim GeoJSON](b3_official_access.geojson), [yeni proxy karşılaştırma GeoJSON](b3_proxy_comparison_access.geojson), [ısı öncelik GeoJSON](b3_priority.geojson), [müdahale GeoJSON](b3_interventions.geojson). EPSG:4326; erişim durumları `existing`, `gained`, `inaccessible`, `unmapped`.
- [Ana plan ve yöntem sonuçları](b3_registry_results.json), [duyarlılık](b3_registry_sensitivity.json), [yol haritası](b3_registry_roadmap.json), [veri ve çıktı manifesti](b3_analysis_manifest.json).

Kaynaklar B2 manifestinden taşındı: Generalitat ve Ajuntament de Barcelona (01.12.2026 kayıtları, 19.12.2026 detayları), OSM relation 3765380 / 19.12.2026 OSM yaya ağı ve meydan konumları (ODbL 1.0), WorldPop 2025 (CC BY 4.0), Landsat 15.08.2025 (USGS). Belediye lisans şartları ve URL'ler, grid kalibrasyonu, CRS, SHA-256 ve veri türleri mevcut kaynak manifesti ve B3 manifestinde belgelidir. Windows CRLF nedeniyle yerel ısı GeoJSON byte hash'i farklıydı; LF-normalize edilmiş içeriğin SHA-256 değeri B2 manifestiyle birebir eşleşti, iki hash de kayıtlı. Önceki OSM proxy raporları ve web çıktıları ayrı durumda korundu.

```powershell
python scripts/run_barcelona_b3.py
python scripts/render_barcelona_b3_maps.py
```

- Ana çalıştırma → `Completed 60 primary and 48 sensitivity plans`; her ana/duyarlılık planında 10 rastgele seed tamamlandı.
- Harita/manifest üretimi → 8 teslim dosyası, her biri 5 MB sınırı altında; tüm SHA-256 değerleri, v2 manifest ve ana manifest bağlantısı doğrulandı. Yerel Node canvas smoke kontrolü 30 eşik/bütçe/odak konfigürasyonunun tamamında iki harita panelini çalıştırdı.
- `python -m pytest -q --basetemp .pytest-tmp/b3-official -o addopts=''` → **509 passed in 126.28s**. Plan çiftleri ve manifest güncellemesi eklenip 108 plan tekrar üretildikten sonra `python -m pytest -q --basetemp .pytest-tmp/b3-final -o addopts=''` → **509 passed in 105.01s**, çıkış 0. Üç yeni B3 testi ortak ısı değerlendirmesini, nüfus kütlesini, tüm ana planlar için harita uyumunu, seed'leri, geometri kimliklerini, yol haritası toplamlarını ve manifest hash'lerini kontrol eder.

**Yapılan:** ortak karar motoru ile 60 ana ve 48 duyarlılık planı, tüm 97 adayın aynı koşullarda sınanması, erişim haritaları, ısı açık sıralaması, yol haritası. **Açık:** gerçek saat/mevsim kullanılabilirliği, fiziksel fizibilite, parasal maliyet ve kapasite (NOT MET); modül DEGRADED. B4 gösterim ve şehir eylem planı entegrasyonuna bu çıktı sözleşmesiyle geçilebilir.
