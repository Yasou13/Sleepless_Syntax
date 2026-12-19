# Resilience Atlas — Hackathon Teslim Raporu (`docs/URUN_PLANI.md` §0)

- **Branch:** `feature/urun-hackathon` (taban: `main` @ `f27ec33`)
- **Tarih:** 19 Aralık 2026 (Europe/Istanbul)
- **Kapsam:** `docs/URUN_PLANI.md` Bölüm 0 (P0–P4); uzun vadeli Bölüm 1–10 ve belediye pilotu kapsam dışıdır.
- **Not:** `main`'e push, force-push, PR açma/merge ve deploy yapılmamıştır.

---

## 1. P0–P4 Durum Özeti (Yapılan / Küçültülen / Yapılmayan)

| Blok | Durum | Yapılanlar | Küçültülen / Yapılmayan ve Nedeni | Commit |
|---|---|---|---|---|
| **Başlangıç** | Tamam | `MVP.md`, `docs/URUN_PLANI.md`, `docs/prompts/URUN_AGENT_PROMPT.md` `feature/urun-hackathon`'a alındı; başlangıç `pytest` (351 passed, 1 skipped) doğrulandı | — | `7d240c5` |
| **P0 · Zorunlu tutarlılık** | Tamam | Tek kaynak readiness (`run_scenarios` sonu mutabakat → `readiness.json`, `index.json`, sekmeler, eylem planı); 4 durumlu alarm (`missing_evidence`, `already_exceeded`, `date_computed`, `not_crossed_in_horizon`); `default_case` (`manisa_m65_manisa_fayi`, `cems_emsr773_aoi03_gra_v2_medium`) ve eylem planının seçili senaryo/bütçe/eşikle aynı `plans.json` kaydından beslenmesi; `water_points.geojson` otomatik birleştirme (`mns_wp01` Ulupark `layers/facilities.geojson`'da) + export `validate_geometry_refs()`; istek yaşam döngüsü (sequence token), Leaflet `map.remove()` temizliği, 390 px mobil tablo/düzen. Tüm şehirler yeniden üretildi ve export edildi | Harita üzerinde bölge bazlı erişim geçiş poligonu (`Hazırsa` sınıfı, §0.2) kapsam dışında bırakıldı; şehir toplamı ve yol/tesis etkisi açıkça ayrı adlandırıldı | `602c0dc` |
| **P1 · Atlasova omurgası** | Tamam | `atlasova` (`Atlasova prototipi · sentetik`, `SYNTHETIC`, seed=101, ağsız) ortak envanteri (Nehir Ovası + 2 geçit, Eski Merkez, Yeni Yaka, Kuzey Sırtı, Sulama Havzası, kararlı köprü/hastane/tesis ID'leri); A1 (sel + seri 2-segment darboğaz), A3 (deprem + devre dışı `ATL_HOSP_OVA`), A5 (kuraklık + 4 alarm durumu) üçlü varyantlar + A4 (sıcak + eşitsizlik) + A7 (sıfır bütçe + `unmapped=30`); her varyantta §3.4 "Neden bu düzey?" dayanak kartı; varsayılan açılış Atlasova → orta sel + kapatılabilir, klavyeyle tamamlanabilir 5 adımlı rehber | Kar (A6) ve 15 varyantın tamamı §0 gereği kapsam dışıdır | `ba7325a` |
| **P2 · Gerçek şehirlerden kanıt** | Tamam | `#kanit` sekmesi + `web/schema/evidence.schema.json` + 8 şehir kartı (`valencia`, `manisa`, `cape_town`, `barcelona`, `istanbul`, `noto`, `buffalo`, `kahramanmaras`). València ve Manisa doğrudan harita/eylem planına bağlanır. Cape Town `capewater.co.za/storage-history.json` (2000–2026, 316 ay) indirildi, `data/inputs/cape_town/` CSV'leri ve `scripts/forecast_series.py` ile baseline sınaması koşuldu (TimesFM satırı yok). Barcelona El Raval X4 + ASPB 2025 PDF doğrulandı; serinleme CSV 403 doğrulandı. İstanbul, Noto, Buffalo, Kahramanmaraş kaynak kartları birincil kaynaklardan örnekle doğrulandı | Barcelona ağ/erişim koşusu ekip arkadaşına aittir; TimesFM bu makinede çalıştırılmadı | `a4e7e4e` |
| **P3 · TimesFM devir paketi** | Tamam | `data/inputs/{valencia_south,manisa_center}/rainfall_monthly.csv` (1991-01–2026-11, 431 ay ERA5, `MODEL_ESTIMATE`) dışa aktarıldı; `docs/TIMESFM_DEVIR.md` tek komut zinciri, lisans bayrakları (3.0 non-commercial / 2.5 Apache-2.0), beklenen çıktı dosyaları ve `timesfm_ran: true` entegrasyon kapısı hazırlandı | TimesFM kurulumu/koşusu kural gereği bu makinede yapılmadı | `4402d96` |
| **P4 · Açıklama, paylaşım, dokümantasyon** | Tamam | 4 duraklı "Nasıl hesaplandı?" paneli (`Girdi → Yol/tesis etkisi → Erişim hesabı → Müdahale seçimi`, `run_id` ve parametreler export'tan); tam paylaşılabilir URL durumu (`city`, `case`, `variant`, `service`, `budget`, `threshold`, `method`, `stage`, `version`) + sürüm uyumsuzluğu uyarısı + kopyalama düğmesi; `docs/DEMO_AKISI.md` (2 dk prova + ağsız yedek plan); `README.md`, `MVP.md` §4.2/§6.1 ve `reports/FINAL_REPORT.md` §7.1 güncellendi | — | P4 commit'i (`git log -n 2`) |

---

## 2. Doğrulama Özeti (`pytest` ve Gerçek Tarayıcı)

### 2.1 Otomatik Testler
```text
pytest -q -o addopts=""
392 passed, 1 skipped in ~35 s   # (ilk P0-P4 tesliminde 371; D1-D5 düzeltme turuyla +21 yeni test)
```
- **Korunan sözleşme:** `tiny_city` 360 / 350 / 10; 300 sn'de erişen 250 → 170 → `BC` ile 250.
- **Yeni testler:** `tests/test_p0_consistency.py`, `tests/test_atlasova.py`, `tests/test_evidence.py`, `tests/test_real_data_inputs.py`, `tests/test_search_fairness.py`, `tests/test_method_report.py`, genişletilen `tests/test_web_site.py`.
- **Gerçek veriyle yakalanıp düzeltilen hata:** Gerçek USGS Noto 2024 ShakeMap (`cont_pga.json`) `MultiLineString` kontur çizgileri içerdiği için `load_shakemap()` ilk sınamada 0,0 g döndürdü; kapalı kontur halkaları `polygonize` ile poligona çevrilerek düzeltildi ve gerçek USGS verisinde doğrulandı (Wajima 1,0 g, Suzu 0,5 g, Kanazawa 0,2 g).
- **Dosya boyutu ve git hijyeni:** Commit'li hiçbir dosya > 5 MB değil; `data/raw/`, `data/cache/`, `data/processed/` commit edilmedi.

### 2.2 Gerçek Tarayıcı (Headless Chrome CDP, `http://127.0.0.1:8080`)
Tüm görünümlerde `undefined`/`NaN` = **0**, konsol hatası = **0**, 390 px mobilde yatay taşma = **0** (`scrollWidth: 390 / innerWidth: 390`).

| Görünüm | Ekran Boyutu | Yatay Taşma | `undefined/NaN` | Ekran Görüntüsü |
|---|---|---|---|---|
| Atlasova açılış (`/` → `#sel` orta) | 1280×900 | Yok (1265/1280) | Yok | `reports/screens/atlasova_desktop.png` (155 KB) |
| Atlasova mobil | 390×844 | Yok (390/390) | Yok | `reports/screens/atlasova_mobile_390.png` (89 KB) |
| València sel (`?city=valencia_south#sel`) | 1280×900 | Yok (1265/1280) | Yok | `reports/screens/valencia_sel_desktop.png` (490 KB) |
| Manisa deprem (`?city=manisa_center#deprem`) | 1280×900 | Yok (1265/1280) | Yok | `reports/screens/manisa_deprem_desktop.png` (347 KB) |
| Manisa kuraklık (`?city=manisa_center#kuraklik`) | 1280×900 | Yok (1265/1280) | Yok | `reports/screens/manisa_kuraklik_desktop.png` (138 KB) |
| Gerçek şehirlerden kanıt (`#kanit`) | 1280×900 | Yok (1265/1280) | Yok | `reports/screens/kanit_desktop.png` (242 KB) |
| Gerçek şehirlerden kanıt mobil | 390×844 | Yok (390/390) | Yok | `reports/screens/kanit_mobile_390.png` (91 KB) |

**Canlı tarayıcı mutabakat kontrolleri:**
- Hızlı şehir geçişi (`manisa_center → valencia_south → atlasova`): son seçim (`atlasova`) ekranda kaldı, eski KPI/harita geri gelmedi.
- València Eylem Planı (`#eylem`): 30 dk bütçe `5 → 10` geçişinde `+37.562 → +38.449` (15 dk bütçe 5: `+43.616`), kuraklık satırı `"Alarm zamanı hesaplanamadı (baraj doluluk verisi yok)"`.
- Manisa Eylem Planı (`#eylem`): `manisa_m65_manisa_fayi` (+670, Ulupark `mns_wp01` haritada çözüldü) ↔ `manisa_m54_akhisar2020_tekrar` (+0) tutarlı.

---

## 3. Toplanan ve Doğrulanan Açık Veriler

Tam kayıt: `reports/evidence_fetch_log.json` ve `reports/cape_town/veri_kaynaklari.md`. Ham dosyalar `data/raw/evidence/` altında (gitignored), küçük türev CSV'ler `data/inputs/` altındadır.

| Veri | Kaynak URL | Erişim (UTC) | Tür / Lisans | SHA-256 (ilk 16) | Kapsam / Durum |
|---|---|---|---|---|---|
| Cape Town birleşik baraj doluluğu | `https://capewater.co.za/storage-history.json` | 2026-12-19T09:32Z | `OBSERVED` · City of Cape Town Open Data Terms | `a5b3713860a2409c` | 2000-01-01–2026-04-29 (9.598 geçerli / 18 eksik gün → 316 ay, 0 eksik ay; >%100 taşıntı olan 25 ay %100'e kırpıldı) |
| Cape Town ArcGIS servisi | `https://esapqa.capetown.gov.za/.../ODP_SPLIT_13/FeatureServer/13` | 2026-12-19T09:32Z | `OBSERVED` · City of Cape Town Open Data Terms | `2e1dba5d3fe07cce` | HTTP 200 servis metadatası doğrulandı |
| València ERA5 aylık yağış | Open-Meteo Historical Archive (`lat=39.435, lon=-0.40`) | 2026-12-19 | `MODEL_ESTIMATE` · CC BY 4.0 (ticari olmayan) | `79e620902f54...` | 1991-01–2026-11 (431 ay), `data/inputs/valencia_south/rainfall_monthly.csv` |
| Manisa ERA5 aylık yağış | Open-Meteo Historical Archive (`lat=38.62, lon=27.425`) | 2026-12-19 | `MODEL_ESTIMATE` · CC BY 4.0 (ticari olmayan) | `1a475d45eed8...` | 1991-01–2026-11 (431 ay), `data/inputs/manisa_center/rainfall_monthly.csv` |
| Barcelona El Raval (XEMA X4) | `https://analisi.transparenciacatalunya.cat/resource/7bvh-jvq2.json` | 2026-12-19T09:33Z | `OBSERVED` · Generalitat de Catalunya Open Data | `5db1ca1ba284ca25` | 1 May–30 Eyl 2025: 153 gün Tmax; 15 Ağu **31,4 °C**, 14 Ağu **35,5 °C**, 16 Ağu **37,3 °C** doğrulandı |
| Barcelona ASPB 2025 Raporu | `https://www.aspb.cat/wp-content/uploads/2026/02/Mortalitat-atribuible-calor-Barcelona-2025.pdf` | 2026-12-19T09:40Z | `MODEL_ESTIMATE` · ASPB kamu yayını | `6c447613dce5874f` | `34,3 °C` (yoğun ısı), `36,3 °C` (çok yoğun ısı) ve `370` atfedilebilir ölüm PDF'ten doğrulandı |
| Barcelona Serinleme Merkezleri | `https://opendata-ajuntament.barcelona.cat/data/dataset/refugis-climatics/resource/` | 2026-12-19T09:33Z | `OBSERVED` · CC BY 4.0 | — | **HTTP 403 Forbidden** (erişim engeli aşılmadı; kartta "tesis verisi bekleniyor" yazılı) |
| İstanbul İBB 2017 Bina Sayıları | `https://data.ibb.gov.tr/.../2017-yl-mahalle-bazl-bina-saylar.csv` | 2026-12-19T09:33Z | `OBSERVED` · İBB Açık Veri Lisansı | `05f4a57bc5789236` | 959 mahalle (Windows-1254, `;`), Kadıköy 21 + Üsküdar 33 |
| İstanbul İBB Deprem Senaryosu | `https://data.ibb.gov.tr/.../deprem-senaryosu-analiz-sonuclar.csv` | 2026-12-19T09:33Z | `SCENARIO` · İBB Açık Veri Lisansı | `0270f552c3c5eb12` | 959 mahalle; UAVT kodlarıyla **959/959 (%100)** eşleşme doğrulandı |
| Noto MLIT Yol Arşivi | `https://www.mlit.go.jp/road/r6noto/index2.html` | 2026-12-19T09:33Z | `OBSERVED` · MLIT kamu verisi | `01dc95801a56c4e0` | HTTP 200; `0112` (12 Ocak) ve `0214` (14 Şubat) tarih belirteçleri doğrulandı |
| Noto USGS ComCat & ShakeMap | `https://earthquake.usgs.gov/fdsnws/event/1/query?eventid=us6000m0xl&format=geojson` | 2026-12-19T09:33Z | `OBSERVED` · Public Domain | `084c466c48ed70be` | HTTP 200; M7,5 Noto 2024 ve `shakemap` ürünü doğrulandı |
| Buffalo NOAA Aralık 2022 | `https://www.ncei.noaa.gov/access/services/data/v1?...USW00014733...` | 2026-12-19T09:33Z | `OBSERVED` · Public Domain (NOAA) | `d72b96778a212035` | 31 gün; pik kar 2022-12-23 **56,6 cm**, pik kar kalınlığı **69,0 cm** (25–26 Ara), TMIN **−15,5 °C** |
| Kahramanmaraş Copernicus EMSR648 | `https://mapping.emergency.copernicus.eu/activations/EMSR648/` | 2026-12-19T09:33Z | `OBSERVED` · Copernicus EMS | `1831add5637721d8` | HTTP 200; EMSR648 aktivasyonu doğrulandı |

**Bu koşuda doğrudan doğrulanamayan plan iddiaları (kartta açıkça etiketlendi):**
- Meteocat 2026 gece yoğun ısı eşiği (`27,0 °C`) ve ASPB TEMOB 1987–2016 / 73 mahalle ayrıntısı (`meteocat_llindars` statik HTML'inde tablo doğrudan yer almadığından `"planda yazıyor, bu koşuda doğrudan doğrulanamadı"` notuyla işaretlendi).

---

## 4. Atlasova (`SYNTHETIC`) Sonuçları ve Gerçek Şehir Kartları

### 4.1 Atlasova (`kind: SYNTHETIC`, gerçek şehir değildir · D2 maliyet tablosu ve nötr ID'ler güncel)
Core nüfus: **33.452** (eşlenen 33.422, `unmapped` **30** — A7 testi). Tüm tehlikelerde ortak, ad-nötr varlık kimlikleri (`ATL-S001` Kuzey Köprüsü, `ATL-S002` Yaklaşım Yolu, `ATL-S003` Güney Köprüsü, `ATL-H001`, `ATL-H002`, `ATL-H003`). Sentetik maliyet tablosu (`data/fixtures/atlasova/inputs/intervention_costs.csv`): köprü = 3, yaklaşım = 1, sokak = 1, hastane geçici erişim = 4; bütçe ızgarası `[0, 2, 4, 6, 8, 10]`.

| Vaka / Varyant | Eşik / Bütçe | Önce → Sonra (kişi) | Ek Erişim (kişi) | Doğrulanan Davranış |
|---|---|---|---|---|
| **A1 Sel · Çok iyi** | 10 dk / bütçe 4 | 33.422 → 33.422 | +0 | Yalnız geçit yavaşlaması; tüm hastaneler açık |
| **A1 Sel · Orta (varsayılan)** | 10 dk / bütçe 2 vs 4 | 33.422 → 23.383 | **bütçe 2: +0 · bütçe 4+: +10.039** | Seri 2-segment darboğaz: tek onarım veya ucuz sokaklar = 0, ikili onarım (`ATL-S001` + `ATL-S002`, maliyet 3+1=4, `pair_1`) = +10.039 (tam arama farkı %0,0) |
| **A1 Sel · Çok kötü** | 10 dk / bütçe 4 vs 8 | 33.422 → 15.004 | **bütçe 4: +10.039 · bütçe 8: +18.418** | `ATL-H003` senaryo varsayımıyla devre dışı; her bütçede greedy == tam arama (fark %0,0) |
| **A3 Deprem · Çok iyi / Orta / Çok kötü** | 10 dk / bütçe 4–10 | 33.422 → 33.422 / 31.881 / **13.521** (M6,9) | M5,2: 0 · M6,3 b=4: +1.541 · M6,9 b=4→10: **+3.489 → +8.530** | Eski Merkez dar sokak moloz kapanmasıyla A1 çok kötüden ayrışır (13.521 vs 15.004); `ATL-H003` devre dışı = senaryo varsayımı |
| **A4 Sıcak + Eşitsizlik** | 10 dk yürüme | Hücre ağırlıklı (`cell_vulnerability`) | Ağırlıklı öncelikte tam arama farkı %0,0 | Eski Merkez yüksek LST/yaşlı, Yeni Yaka park; üniform DEGRADED değil |
| **A5 Kuraklık · 4 Varyant** | 12 ay ufuk, %30 alarm | `cok_iyi` (%65,6) · `orta` (%30,8) · `cok_kotu` (%17,5) · `seri_eksik` (yok) | — | 4 ayrı alarm durumu: `not_crossed_in_horizon`, `date_computed` (2026-09), `already_exceeded`, `missing_evidence` |

### 4.2 Gerçek Şehirler Kanıt Düzeyi (`#kanit`)
| Şehir | Tehlike | Kanıt Düzeyi | Değerlendirilen Modül Durumu | Öne Çıkan Çıktı / Sınır |
|---|---|---|---|---|
| **València güneyi** | Sel | `run_available` | `flood: READY` (`drought: DEGRADED`) | 30 dk bütçe 5→10: **+37.562 → +38.449**; 15 dk b=5: **+43.616** (retrospektif senaryo) |
| **Manisa merkez** | Deprem | `run_available` | `earthquake: READY` (`drought: DEGRADED`, `flood: MISSING`) | M6,5 Manisa Fayı, 30 dk, bütçe 5→10: **+670 → +1.590**; Ulupark haritada |
| **Cape Town** | Kuraklık | `series_backtest` | `drought: DEGRADED` (yalnız seri) | 316 ay gerçek seri; baseline `persistence_seasonal` 36 ay MAE **4,65**, 108 ay alarm yakalama **%76,2**; TimesFM satırı yok |
| **Barcelona** | Sıcak | `source_card` | `heat: MISSING` (tesis 403) | El Raval 31,4 / 35,5 / 37,3 °C + ASPB 34,3 / 36,3 °C doğrulandı; tesis verisi bekleniyor |
| **İstanbul (39 ilçe + Kadıköy–Üsküdar)** | Deprem | `run_available` | `earthquake: READY` (`drought: DEGRADED`, `heat: DEGRADED`) | 39/39 ilçe + 54/54 mahalle İBB bina katı/yaşı eşlendi; Mw 7,5 bina katı dahil kayıp **545.441** (yalnız GMPE: **53.748**); bütçe 5→10: **+3.830 → +5.914** |
| **Noto** | Deprem | `source_card` | `SOURCE_ONLY` | MLIT 0112/0214 + USGS M7,5 ShakeMap doğrulandı |
| **Buffalo** | Kar | `source_card` | `SOURCE_ONLY` | NOAA USW00014733 Aralık 2022 (56,6 cm / 69 cm) doğrulandı |
| **Kahramanmaraş** | Deprem | `source_card` | `SOURCE_ONLY` | Copernicus EMSR648 ek bina hasarı referansı doğrulandı |

---

## 5. §3 Hackathon Kabul Tablosu (`docs/URUN_PLANI.md` §0.2)

| # | Kabul Ölçütü (§3) | Durum | Kanıt |
|---|---|---|---|
| **1** | Açılışta ürünün ne hesapladığı anlatılır; harita başlığı (şehir, vaka, hizmet, eşik) ve lejant (olay, etki, tesis, seçili adım) görünür; kısa rota (Atlasova → bütçe → ilk müdahale → gerçek şehir kanıtı) çalışır | **MET** | `web/index.html`, `web/app.js` (`renderHeroGuide`, `mapTitleHtml`), `reports/screens/atlasova_desktop.png`, `docs/DEMO_AKISI.md` |
| **2** | Senaryo, bütçe, eşik → özet KPI, harita ve eylem planı aynı `plans.json` kaydından; seçilen müdahale konumu & katkısı görünür; çözülemeyen geometri uyarısı var; Manisa M6,5↔M5,4 ve València 5↔10 tutarlı | **MET** | `resilience/web_export.py` (`validate_geometry_refs`), `web/app.js` (`pageAction` dinamik `plans.json`), `tests/test_p0_consistency.py`, canlı Chrome doğrulaması |
| **3** | Her ana sonuçtan ≤ 2 tıkla veri tarihi, türü, model, ana varsayım ve kaynak açılır ("Nasıl hesaplandı?") | **MET** | `web/app.js` (`howCalculatedHtml`, `basisCardHtml`), `tests/test_web_site.py::test_url_state_roundtrip_and_how_calculated_panel` |
| **4** | Kuraklık durumu sekmeler arasında tutarlı; baraj verisi yoksa "Alarm zamanı hesaplanamadı", eşik geçilmemiş durum ayrı metin; Ulupark adımı haritada konumuyla | **MET** | `resilience/pipeline.py` (`_reconcile_readiness`), `resilience/hazards/drought.py` (`alarm_status_summary`), `resilience/sources/city.py` (`merge_water_points`), `tests/test_p0_consistency.py`, `reports/screens/manisa_kuraklik_desktop.png` |
| **5** | 390 px mobilde seçim ve eylem tablosu kullanılabilir, yatay taşma yok; hızlı şehir/vaka değişiminde son seçim kalır, eski harita/KPI geri gelmez | **MET** | `web/style.css` (`.table-wrap`, `@media (max-width: 600px)`), `web/app.js` (`routeSeq`/`citySeq`, `cleanupMaps`), Chrome `390/390` ve `rapid_switch` doğrulaması |

---

## 6. Ekibe Kalanlar ve Açık Riskler

1. **TimesFM gerçek koşusu (ekip arkadaşının PC'si):** `docs/TIMESFM_DEVIR.md` içindeki tek komut zinciriyle Cape Town (asıl hedef) + València/Manisa ERA5 serilerinde çalıştırılıp 4 JSON geri gönderilecek; `python scripts/build_evidence.py` ile siteye otomatik bağlanacak.
2. **Barcelona ağ/erişim koşusu:** Ekip arkadaşının Barcelona serinleme erişim çıktısı geldiğinde aynı `web/schema/evidence.schema.json` şemasıyla `barcelona.json` güncellenebilir.
3. **Manisa `su_kaynaklari.csv`:** Önceki zip'te hatalı gelen dosyanın doğru sürümü (ve bulunabilirse MASKİ kuyu serisi) eklenebilir; kuyu serisi yoksa Manisa kuraklık `DEGRADED` (yalnız yağış) olarak dürüstçe kalır.
4. **Sunum öncesi 2 dk ekran kaydı:** İnternetsiz/altlıksız yedek mekanizması (`web/vendor/leaflet/` + SVG fallback) hazırdır; yine de sunumdan önce `docs/DEMO_AKISI.md` sırasıyla tek bir yerel ekran kaydı alınması önerilir.
5. **Açık riskler:** Deprem GMPE/kırılganlık katsayıları gösterim amaçlıdır (kalibre değil); València sel kapanmaları retrospektif kesişim varsayımıdır; OSM altlık karoları internet ister (kesilirse vektör katmanları altlıksız çizilir).

---

## 7. Düzeltme Turu (`fix/algoritma-demo`, D1–D5)

Bağımsız incelemede tespit edilen algoritma isim sızıntısı, dar ikili ileri bakış, Atlasova tek tip maliyetleri ve arayüz eksikleri `fix/algoritma-demo` branch'inde giderilmiştir (ayrıntılı eski→yeni tablosu ve doğrulama kanıtları: [`reports/DUZELTME_RAPORU.md`](DUZELTME_RAPORU.md)):

- **D1 (`d7f309f` + D5 süre bütçesi koruyucusu):** Tüm deterministik eşitlik bozmalarda alfabetik ID yerine ad-nötr `sha256(id)` (`tie_key`); her greedy adımında en iyi tek aday ile ilk `K=12` kısa listeden en iyi çiftin (`kazanç/maliyet`) kıyası (`step_group` etiketi ve `pair_time_fraction = 0,35` süre bütçesi koruyucusu); 1-değişim yerel iyileştirme. 6 şehrin 224/224 bütçe > 0 satırında greedy ≥ rastgele ve ≥ en ucuz; gerçek şehirlerde **0 regresyon**, València sel ve tüm gerçek şehir su/ısı planlarında kazanım artışı.
- **D2 (`318d2b6`):** Atlasova için belgelenmiş sentetik maliyet tablosu (`data/fixtures/atlasova/inputs/intervention_costs.csv`: köprü 3, yaklaşım 1, sokak 1, hastane geçici erişim 4), nötr ID'ler (`ATL-S001..`, `ATL-H001..`) + ayrı okunur `label`, bütçe ızgarası `[0, 2, 4, 6, 8, 10]`, A3 deprem çok kötü varyantının dar sokak moloz kapanmasıyla A1 çok kötüden ayrıştırılması (`13.521` vs `15.004`) ve açık `"senaryo varsayımı"` metni.
- **D3 (`92c279a`):** `scripts/method_report.py` → `reports/YONTEM_BASARI.md` ve `web/public/data/method_report.json` (şemalı, testli); `#kaynaklar` sekmesinde ve her yöntem kıyası tablosunun altında zorunlu `"Model içi kıyas: aynı varsayımlar altında yöntemler arası fark. Gerçek olayla dış doğrulama değildir."` notu.
- **D4 (`00ecad2`):** `#kanit` sekmesinde mor sentetik bandın gizlenmesi; ilk ziyarette tek satırlık daraltılmış rehber şeridiyle 1280×800 ekranda harita + üst KPI'ların kaydırmadan görünmesi; tüm export ve arayüz metinlerinde Türkçe ondalık virgül (`0` İngilizce ondalık); kanıt kartlarında `Son gözlem` + `N ay önce` güncellik etiketi.
- **D5:** 6 şehrin tamamı (`atlasova`, `valencia_south`, `manisa_center`, `istanbul_kadikoy_uskudar`, `synthetic_grid`, `tiny_city`) yeni algoritmayla yeniden koşuldu ve export edildi; `docs/DEMO_AKISI.md`'ye València 15 dk görünümü eklendi; 9 görünümde (1280×800 + 390 px) gerçek Chrome doğrulaması ve `392 passed, 1 skipped` test sonucuyla tamamlandı.
