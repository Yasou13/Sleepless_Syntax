# B5 — Barcelona · Ciutat Vella Bilimsel Doğrulama ve Final Kanıt Raporu

**Tarih:** 19 Aralık 2026 · **Bölge:** `barcelona_ciutat_vella` · **Denetim durumu:** **MET** · **Modül hazırlık durumu:** **DEGRADED**

Bu rapor, Barcelona · Ciutat Vella sıcak hava ve serinleme erişimi modülünün B1–B4 aşamalarının bağımsız bilimsel doğrulamasını, kalite kontrol bulgularını, sınırlamalarını ve gerçek verilere dayalı proje sunum metnini özetler.

---

## 1. Aşama Özeti (B1–B5)

| Aşama | Kapsam | Sonuç | Kanıt |
|---|---|---|---|
| **B1** | Resmî serinleme merkezleri toplama & QC | **PARTIAL / DEGRADED** (Open Data BCN 403; Generalitat + belediye detayları indirildi; 155 kayıt, 4 karantina) | [b1_evidence.md](b1_evidence.md), [b1_data_manifest.json](b1_data_manifest.json) |
| **B2** | v2 coğrafi veri entegrasyonu | **MET / DEGRADED** (155 resmî + 97 aday aktif paket; 73 OSM proxy kıyas katmanı; 0 unmapped) | [b2_evidence.md](b2_evidence.md), [b2_qc.json](b2_qc.json), [b2_data_manifest.json](b2_data_manifest.json) |
| **B3** | Resmî erişim, optimizasyon, duyarlılık | **MET / DEGRADED** (60 ana + 48 duyarlılık planı, 1.080 rastgele seed, ortak 97 aday havuzu) | [b3_registry_evidence.md](b3_registry_evidence.md), [b3_registry_results.json](b3_registry_results.json), [b3_analysis_manifest.json](b3_analysis_manifest.json) |
| **B4** | Web export, panel & Gerçek Şehirler | **MET / DEGRADED** (17 JSON/GeoJSON < 5 MB, 5 katman, Edge headless 0 JS hatası, proxy arşivi korundu) | [b4_evidence.md](b4_evidence.md), [test_barcelona_b4.py](../../tests/test_barcelona_b4.py) |
| **B5** | Bağımsız bilimsel doğrulama ve kalite kontrol | **MET** (6/6 bağımsız denetim boyutu 0 hata; tam test paketi 508 geçti, 7 atlandı) | Bu rapor, [test_barcelona_b5_audit.py](../../tests/test_barcelona_b5_audit.py) |

---

## 2. Bağımsız Denetim Sonuçları (6 Boyut)

### 2.1 Kaynaklar, Lisanslar, Tarihler ve Veri Türleri
- `b1_data_manifest.json`, `b2_data_manifest.json` ve `b3_analysis_manifest.json` içindeki tüm veri setlerinin `kind` alanı sözleşme v2 (`OBSERVED`, `MODEL_ESTIMATE`, `SCENARIO`) değerleriyle doğrulandı.
- İndirilen tüm veri setlerinin URL, sürüm/tarih, lisans ve SHA-256 alanları eksiksizdir; B3 manifestindeki tüm çıktıların SHA-256 değerleri diskteki dosyalarla (LF-normalize dahil) birebir eşleşti.
- **403 dürüstlüğü:** Doğrudan Open Data BCN idari sınır ve iklim sığınağı dağıtımları (`bcn_administrative_boundaries`, `bcn_climate_refuges`, `bcn_b1_municipal_csv`) tüm manifestlerde `status: "failed"` olarak korunmuştur; erişim engeli aşılmamış, Generalitat (`9gu7-iwci`) + Ajuntament de Barcelona tesis detay sayfaları alternatif açık kaynak olarak kullanılmıştır.
- **Farklı veri yılları açıkça ayrılmıştır:** 2025 WorldPop nüfusu (`MODEL_ESTIMATE`, CC BY 4.0) + 15.08.2025 Landsat 9 LST/NDVI (`OBSERVED`, USGS Public Domain) + 14–16.08.2025 Meteocat X4 El Raval gözlemi (`OBSERVED`) + Mayıs–Eylül 2025 ASPB şehir geneli sağlık bağlamı (`MODEL_ESTIMATE`) + 01.12.2026 Generalitat kayıtları ve 19.12.2026 OSM/belediye kesiti (`OBSERVED`, ODbL 1.0 / belediye şartları). Bu bileşim **retrospektif bir senaryodur**, 2025 olay anındaki fiilî erişimi ölçmez.
- **Kapsam ayrımı:** ASPB'nin Mayıs–Eylül 2025 dönemine ait 370 (%95 GA: 189–533) ısıya atfedilebilir ölüm tahmini yalnızca **Barcelona şehir geneline** aittir; Ciutat Vella çekirdek erişim metrikleriyle karıştırılmaz.

### 2.2 Coğrafi Kapsam, CRS ve Nüfus Kütle Korunumu
- Hesaplama ve mesafe ölçümleri yerel metrik CRS **EPSG:25831**, harita ve web dışa aktarımları **EPSG:4326** üzerinden yürütülür.
- `data/processed/barcelona_ciutat_vella_b2/` (resmî paket) ile `data/processed/barcelona_ciutat_vella/` (OSM proxy paketi) arasındaki paylaşımlı `core.geojson`, `demand.geojson`, `walk.graphml` ve `drive.graphml` dosyalarının byte-düzeyi SHA-256 değerleri birebir aynıdır.
- **155 resmî tesisin tamamı** EPSG:25831'de Ciutat Vella çekirdek poligonuna en çok **1.491,27 m** uzaklıktadır (≤ 1.500 m tampon sınırı; 53 çekirdek + 102 tampon).
- **4 koordinat çatışmalı kayıt** (ACRA 1.094,91 m, Consum Compte Borrell 1.752,96 m, Fnac Rambles 1.324,13 m, Foodcoop BCN 306,71 m) karantinada (`b1_coordinate_conflicts.geojson`) tutulur ve aktif B2/B3 tesis kümesinde yer almaz.
- **Nüfus kütle korunumu:**
  - Ciutat Vella çekirdek: **648 hücre**, **83.998,43 kişi** (`MODEL_ESTIMATE`), yaya ağına eşlenen **83.998,43 kişi**, eşlenemeyen (`unmapped`) **0,00 kişi**.
  - Çekirdek dışı kırpılmış raster penceresi: **1.070.461,53 kişi** — çekirdek erişim KPI'larına kesinlikle dahil edilmemiştir.
  - `b3_priority.geojson` içindeki `matched_core_pop_est` toplamı çekirdek nüfusla (`83.998,43` kişi) birebir eşleşir; 9 maskeli hücre (`95,36` kişi) nötr `1,0` ağırlıkla işaretlenmiştir.
  - Çekirdek ısı önceliği ağırlıklı toplamı **114.554,11 birimsiz birim** olarak bağımsız mekansal eşlemeyle doğrulandı (`|fark| < 1e-3`).

### 2.3 Yaya Ağı, Eşleme ve Bağımsız Ters-Dijkstra Erişim Doğrulaması
- `walk.graphml` yönlü `MultiDiGraph` (20.871 düğüm, 63.684 yönlü kenar); tüm kenarlarda `length_m ≥ 0`, `travel_time_s ≥ 0` ve sabit yürüme hızı **4,5 km/saat (1,25 m/s)** doğrulandı.
- `resilience/access.py` çağrılmadan doğrudan `walk.graphml` + `demand.geojson` + `b2_facilities.geojson` üzerinde kurulan bağımsız ters-Dijkstra hesabıyla tüm başlangıç erişimleri `< 1e-6` toleransla doğrulandı:

| Eşik | Resmî mevcut (155 tesis) | OSM proxy (73 tesis) | Yalnız saatli (132 tesis) | Yalnız kapalı (123 tesis) |
|---|---:|---:|---:|---:|
| 5 dk | 79.641,29 (%94,81) | 66.093,92 (%78,68) | 78.370,69 (%93,30) | 79.216,45 (%94,31) |
| 10 dk | 83.265,46 (%99,13) | 81.453,05 (%96,97) | — | — |
| 15 dk | 83.819,10 (%99,79) | 83.375,80 (%99,26) | — | — |

- **162,15 erişilemeyen kişi bulgusu:** Bağımsız ters-Dijkstra doğrulaması, 15 dk'da tüm 155 resmî tesis + tüm 97 aday eklendiğinde (ve hatta sınırsız yürüme süresinde) erişilemeyen **162,15 kişinin** tek bir WorldPop hücresinden (`wp_2880_24414`, `[2.18458, 41.38958]`) geldiğini ve bu hücrenin yönlü yaya grafında `out_deg = 1, in_deg = 1` olan kopuk bir alt bileşene eşlendiğini kanıtladı. Proje kuralı gereği kopuk bileşenler silinmediği için bu nüfus erişilemeyen olarak dürüstçe raporlanır.

### 2.4 Bağımsız Optimizasyon Doğrulaması
- **Tüm 60 ana plan** (resmî + proxy × 3 eşik × 5 bütçe × 2 ağırlık) için raporlanan `after.accessible_pop_est`, `gain_pop_est` ve `reference_heat_gain_units` değerleri, seçilen `chosen_ids` kümelerinin doğrudan ters-Dijkstra değerlendirmesiyle `< 1e-6` hassasiyetle doğrulandı.
- **14 örneklem plan** bağımsız saf 1-adımlı greedy (SHA-256 tie-break) ile karşılaştırıldı:
  - Resmî tesis senaryolarının tamamında motor ve bağımsız greedy birebir aynı kümeleri ve kazançları üretti (15 dk'da eşit `+17,18` kazançlı adaylarda isimden bağımsız SHA-256 `tie_key` ile deterministik olarak `osm_way_1221716986` seçiliyor).
  - OSM proxy 5 dk / b=5 senaryosunda motorun post-greedy **1-swap yerel iyileştirmesi** (`_local_swap_improve`), saf 1-adımlı greedy'ye göre anlamlı iyileştirme sağladı:
    - Nüfus odaklı: saf greedy `12.979,29` → motor **`13.085,82`** kişi (`+106,53` kişi).
    - Isı odaklı: saf greedy `17.219,73` → motor **`18.019,25`** referans ısı birimi (`+799,53` birim).
  - Hiçbir planda global optimum iddiası yapılmaz.

### 2.5 Baseline Adilliği (108 Plan)
- 60 ana + 48 duyarlılık planının tamamında:
  - Aynı 97 adaylık ortak havuz (shortlist yok), aynı birim maliyet (`1,0` senaryo birimi), aynı yönlü yaya ağı ve aynı çekirdek nüfus kullanıldığı doğrulandı.
  - `random` baseline'ı her planda 10 seed (`42..51`, toplam 1.080 koşu) ile tamamlandı; raporlanan ortalama, min ve max değerleri hem kişi hem referans ısı birimi bazında ham koşu dizileriyle `< 1e-6` toleransla doğrulandı.
  - `cheapest` baseline'ı bütçe sınırını aşmadan aynı 97 aday havuzundan deterministik seçim yaptı.

### 2.6 Web Export ve Arayüz Tutarlılığı
- `web/public/data/barcelona_ciutat_vella/` altındaki **17 JSON/GeoJSON dosyasının** tamamı strict JSON (`NaN`/`Infinity` yok), < 5 MB sınırında ve B3 çıktılarıyla birebir tutarlıdır.
- `web/public/data/index.json` ile `barcelona_ciutat_vella/readiness.json` arasında `heat: DEGRADED` ve `greening: READY` durumları birebir uyumludur; `evidence/barcelona.json` kartındaki sayılar (`83.998`, `155`, `97`, `+1.976`, `+240`) B3'ten doğrudan türetilmiştir.
- Önceki `scenarios/heat/heat/plans.json` (`access_basis: osm_proxy`) karşılaştırma arşivi korunmuştur.
- Gerçek Microsoft Edge headless (CDP) tarayıcı doğrulaması (B4) tüm 7 senaryo/sayfa akışında **0 JS hatasıyla** geçmiştir.

---

## 3. Sınırlamalar ve İddia Sınırları

| Ne söylenebilir | Ne söylenemez |
|---|---|
| "Senaryoda 5 dk yürüme eşiğinde 5 yeni noktayla ek erişim kazanan tahmini nüfus +1.976 kişidir (nüfus odaklı) / +1.952 kişidir (ısı odaklı, +2.647,1 referans ısı birimi)." | "Kurtarılan kişi", "önlenen ölüm", "hizmet garantisi", "güvenli rota". |
| "155 belediye kaynaklı kayıt ve 73 OSM proxy noktası aynı 97 aday havuzunda karşılaştırılmıştır." | "155 tesisin tamamı sıcak hava dalgası anında açık ve yeterli kapasitededir." |
| "Landsat 9 15.08.2025 10:30 UTC yüzey sıcaklığı (LST) ve NDVI verisiyle varsayımsal ısı önceliği ağırlıklandırılmıştır." | "Mahalle hava sıcaklığı ölçülmüştür" veya "gölgelikler sıcaklığı X °C düşürür." |
| "ASPB Mayıs–Eylül 2025 şehir geneli tahmini 370 (%95 GA 189–533) ısıya atfedilebilir ölümdür (bağlam)." | "Ciutat Vella'daki ölüm sayısı" veya "planla önlenecek ölüm sayısı." |

**Açık kalan veri eksikleri (modülün DEGRADED olma nedenleri):**
1. Doğrudan Open Data BCN sınır/sığınak CSV/JSON dağıtımları HTTP 403 engellidir.
2. 23 resmî kayıtta çalışma saati bilinmemektedir; yayımlanan saatlerin seçilen gün/mevsimde fiilî açıklığı, ücretli havuz veya grev koşulları senaryoda sabit varsayılmıştır.
3. Tesis kapasiteleri bilinmemektedir (`uncapacitated` erişim proxy'si).
4. 97 OSM meydan adayının fiziksel saha uygunluğu, mülkiyet/izin, gölge süresi, termal performans ve gerçek para maliyeti doğrulanmamıştır (`feasibility: unverified`, `1` soyut senaryo birimi).

---

## 4. Test Kanıtı

- Bağımsız B5 denetim testleri:
  `PYTHONUTF8=1 .venv\Scripts\python.exe -m pytest -q tests/test_barcelona_b5_audit.py --basetemp .pytest-tmp/b5-unit -o addopts=''` → **5 passed in 3.51s**.
- Tam test paketi (Windows UTF-8, `tiny_city` sözleşme değerleri dahil):
  `PYTHONUTF8=1 .venv\Scripts\python.exe -m pytest -q --basetemp .pytest-tmp/b5-final -o addopts=''` → **508 passed, 7 skipped** (0 failed).

---

## 5. Proje Sunum Metni (Gerçek Veri Destekli)

> **Barcelona · Ciutat Vella: Sıcak Havada Serinleme Erişimi ve Öncelikli Müdahale Planı**
>
> Aşırı sıcaklar kentlerde özellikle yoğun yapılaşmış ve yeşil alanı sınırlı tarihi merkezlerde erişim eşitsizliklerini derinleştiriyor. **Resilience Atlas** kapsamında Barcelona'nın **Ciutat Vella** ilçesi için, belediye kaynaklı gerçek iklim sığınağı kayıtlarını, uydu yüzey sıcaklığı (Landsat 9 LST) ve bitki örtüsü (NDVI) verilerini, 2025 WorldPop nüfus tahminlerini ve OpenStreetMap yaya ağını tek bir açık karar destek motorunda birleştirdik.
>
> **Gerçek verilerle ne ölçtük?**
> - Ciutat Vella çekirdeğinde **83.998 tahmini kişi** (648 hücre) ve **20.871 düğümlü** yönlü yaya ağı üzerinde **155 belediye kaynaklı resmî serinleme merkezini** (53 çekirdek + 102 tampon) ve karşılaştırma için **73 OSM park/bahçe proxy'sini** değerlendirdik.
> - Resmî ağda 5 dakikalık yürüme eşiğinde nüfusun **%94,81'i (79.641 kişi)** mevcut bir merkeze ulaşabiliyor; **4.357 kişi** ise 5 dakikalık eşik dışında kalıyor. Yalnızca OSM park/bahçe proxy'si kullanıldığında bu oran **%78,68 (66.094 kişi)** olarak görünüyor — yani resmî kayıtların entegrasyonu başlangıç erişim tablosunu **+13.547 kişi** netleştiriyor.
> - 15.08.2025 Landsat 9 sahnesiyle oluşturulan yüksek ısı önceliği (`w ≥ 1,5`) katmanında 5 dk eşiğinde **12 grid hücresinde (867 kişi)** hem yüksek yüzey sıcaklığı / düşük yeşillik hem de serinleme erişim açığı çakışıyor.
>
> **Sınırlı bütçeyle nereye odaklanmalı?**
> - Ortak **97 OSM meydan aday havuzu** üzerinde, aynı maliyet ve ağ koşullarında 5 dakikalık yürüme ve 5 senaryo birimi bütçe ile:
>   - **Nüfus odaklı plan** tahminen **+1.976 kişiye** ek erişim kazandırıyor (`79.641 → 81.617`).
>   - **Isı odaklı (LST/NDVI) plan** tahminen **+1.952 kişiye** ek erişim kazandırırken referans ısı önceliği kapsamını **+2.647,1 birime** çıkarıyor (nüfus planına göre **+108,4 ısı birimi** artış, 1 aday değişimiyle: ilk 5 konum *Plaça del Portal de la Pau, Plaça de la Vila de Madrid, Plaça del Mar, Plaça de Correus, Plaça de Charles Darwin*).
> - Aynı 5 birim bütçede karar motorumuz, 10 farklı rastgele başlangıç ortalamasından (**+370 kişi**, aralık `167–524`) **5,3 kat**, en ucuz önce yaklaşımından (**+391 kişi**) **5,0 kat** daha fazla tahmini erişim kazancı üretiyor.
>
> **Veri dürüstlüğü ve sınırlar:**
> - Sonuçlar **kapasitesiz, retrospektif bir senaryo** tahminidir; "kurtarılan kişi" veya "sıcaklık düşüşü" iddia edilmez.
> - Doğrudan belediye açık veri portalındaki HTTP 403 engeli, 23 tesisteki bilinmeyen çalışma saatleri, tesis kapasitesi ve aday meydanların saha fizibilitesi belirsizlikleri şeffaf biçimde **DEGRADED** rozeti ve kaynak manifestleriyle arayüzde gösterilir.
> - Aynı karar motoru şehir değiştiğinde yalnızca veriyi değiştirerek çalışır; belediye planlama ekiplerine saha doğrulaması öncesi **nereden başlanacağını** kanıta dayalı bir yol haritasıyla sunar.
