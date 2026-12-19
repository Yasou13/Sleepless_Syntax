# Resilience Atlas — final raporu (bulut ajanı)

- Dal: `feature/final-app` (başlangıç: `docs/mvp-plan` @ `0649822`). Push yalnız bu dala; PR, merge, deploy yok.
- İlk tur son kod commit'i `7db4c8e`; düzeltme turu (P0–P3) son kod commit'i **`6decdf0`** (bu rapor onun
  üstünde ayrı bir commit'tir).
- Tarih: 19 Aralık 2026. Teslim: 20 Aralık 12:00, kod dondurma 09:00 (Europe/Istanbul).

> Bu ortamda gerçek veri yoktu. Aşağıdaki tüm örnek sayılar **SYNTHETIC** grid şehirden gelir ve gerçek
> sonuç değildir. Gerçek çıktılar için: `docs/GERCEK_VERI_KOSUSU.md`.

## 1. Faz faz yapılanlar
| Faz | Yapılan | Commit |
|---|---|---|
| 1 | Etkiye dayalı aday listesi (en kısa yol ağacında kaybolan nüfus), yol grubu müdahalesi (`grouping="road"`), kopyasız hızlı değerlendirme, `steps[]` yol haritası; SYNTHETIC grid şehir üretici + fixture; panelde sel haritası (pydeck) ve yol haritası tablosu | `1138b1b`, `2f2ea85`, `7c67fee` |
| 2 | Panelde ısı sekmesi gerçek `plan()` (heat): mevcut merkez erişimi, ağırlıklı kapsama, merkez yerleşim `steps[]`; "ağırlıklı ≠ kişi" notu ekranda | `2f2ea85` |
| 3 | `resilience/forecast`: ortak `forecast_series` arayüzü, TimesFM 3.0 adaptörü (mock ile test), 3 baseline, kayan başlangıçlı sınama (MAE, sMAPE, alarm yakalama, yanlış alarm); Open-Meteo ERA5 aylık istemcisi (kayıtlı-şekilli fixture ile test), `rainfall_monthly.csv`, baraj kapasite ağırlıklı doluluk | `8d6ef21` |
| 4 | `hazards/drought`: SPI-3/6 (scipy'siz gamma), alarm seviyeleri, seviyeye kalan süre (q0.1/0.5/0.9), `hazard_type: drought` senaryosu → max coverage → su noktası `steps[]` + en geç kurulum ayı; DEGRADED/MISSING yolları; `water_points.geojson` | `a3d5a7b` |
| 5 | `hazards/earthquake`: senaryo YAML, gösterim amaçlı GMPE, HAZUS tipi kırılganlık, seed'li Monte Carlo (sel formatında `edge_impacts`, `hazard_type: earthquake`), sağlam onarım sırası (`plan_robust`); `readiness` modülü + `scripts/city_readiness.py`; `configs/manisa_center.yaml`; sel kaynağı yoksa fetch/build atlıyor | `9a44460` |
| 6 | `action_plan.py`: önceden hazırlık + afet sonrası müdahale, ortak müdahale `priority`, bütçe paylaşımı yok (açıkça yazılı), eksik modüller listelenir | `b924841` |
| 7 | `scripts/run_scenarios.py`, `scripts/export_web.py`, `web/schema/*.schema.json`; statik site `web/` (7 sayfa, Leaflet + OSM atfı, kütüphane yoksa SVG çizim); SYNTHETIC export `web/public/data/` | `9e202d4`, `408c8fe` |
| 7+ | Panelde kuraklık/su ve deprem sekmeleri (fixture kipinde SYNTHETIC grid şehir) | `1663ec2` |
| 8 | `scripts/new_city.py`, `data/inputs/_templates/`, yerel sel poligonu yolu, `intervention_costs.csv`; `docs/VERI_GIRISI.md`, `docs/GERCEK_VERI_KOSUSU.md`, `docs/TIMESFM.md`; README, MVP §4.1/§6.1, varsayımlar, benchmark | `636476b`, `7db4c8e` |

### Düzeltme turu (P0–P3, 19–20 Aralık)
| Madde | Yapılan | Commit |
|---|---|---|
| P0-1 | Sel poligonu (veya derinlik eşiği) içindeki hastaneler `disabled_facility_ids` ile devre dışı; tiny_city ve grid'de test | `855f183` |
| P0-2 | Seri darboğaz: greedy'de 2 adımlı çift ileri bakış, `grouping="corridor"`, en ucuz yeniden bağlanma ağacına göre aday listesi; "ardışık iki kapalı segment" testi tam kurtarıyor | `855f183` |
| P0-3 | Deprem kısa listesi beklenen etkiye göre (sıklık × kayıp nüfus); "sık kapanan boş köprü vs orta sıklıkta kalabalık köprü" testi | `855f183` |
| P0-4 | Isı ve kuraklıkta hücre bazlı ağırlık; veri yoksa DEGRADED "uniform" uyarısı | `855f183` |
| P1-5 | `sources/thermal.py`: `urban_heat_grid.geojson` → H, G, V, S skoru; sentetik şehir için sentetik desen; readiness | `70f90bc` |
| P1-6 | `hazards/greening.py`: ağaç koridoru / gölgelik planı, zorunlu "°C düşüşü tahmin etmez" notu, kuraklık çatışma uyarısı, sitede katman | `70f90bc` |
| P2-7 | Tesis yükü raporu (`utilization_ratio`, kapasite üstü uyarısı) sel, ısı, su, ağaçlandırma planlarında ve sitede | `3f6241b` |
| P2-8 | Derinlik rasteri adaptörü (0,3 / 0,6 m), yüksek şiddette köprü kapatma seçeneği, ShakeMap adaptörü, mekânsal korelasyon, dar sokak moloz kapanması | `7afaaf9` |
| P2-9 | Ters komşuluk listeli Dijkstra (50k greedy arama 7,9 → ~3,7 sn), GraphML pickle önbelleği | `7afaaf9` |
| P2-10 | TimesFM 3.0 yalnız lisans bayrağıyla, 2.5 checkpoint seçeneği (doğrulanmadı), Holt-Winters (sönümlü trend + mevsim) | `7afaaf9` |
| P3-11 | `official_facilities.geojson` her şehirde pakete ekleniyor; OSM'de opsiyonel `water_candidate_tags`; eylem planında `spent_by_type`, hazırlıkta ağaçlandırma | `93fe9a4`, `70f90bc` |
| P3-12 | Sitede adıma tıklayınca harita yaklaşıyor + vurgu + açılır pencere; yerel Leaflet yedeği (`web/vendor/leaflet`); panelde `configs/*.yaml` şehir seçici | `d8a11f1` |
| P3-13 | `optimize.py` → `search.py`, `flood_opt.py`, `coverage_opt.py`, `plan.py` (eski importlar çalışıyor); kişi bazlı requirements dosyaları arşivde, tek kaynak `pyproject.toml` + `requirements.txt` kilidi | `cb2fdf7` |
| Çıkış kontrolü | Web çıktıları yeniden üretildi; 50k zincir ve 50k yoğun 2B grid benchmark | `6decdf0` |

Bilerek yapılmayanlar: MILP (scipy yok; yerine çift ileri bakış), kapasiteli optimizasyon (fixture'larda kapasite
verisi yok; yalnız yük raporu), MapLibre 2.5D (opsiyoneldi; CDN erişimi yok, sunumda risk), sağlam deprem planında
paralel işlem (30 tekrar ~1,7 sn, gerek görülmedi).

### Tamamlanamayan / küçültülen maddeler
| Madde | Durum | Neden |
|---|---|---|
| Gerçek València/Manisa çıktıları | yapılmadı | veri siteleri proxy 403; ekip koşusu: `docs/GERCEK_VERI_KOSUSU.md` |
| TimesFM gerçek çalıştırma | yapılmadı | Hugging Face 403, ağırlık inmedi; paket kurulmadı. Adaptör mock ile test edildi, çıktılar baseline ile ve etiketli |
| CHIRPS doğrudan indirme istemcisi | küçültüldü | erişim yok; CHIRPS alan ortalaması `rainfall_monthly.csv` olarak girilir. Open-Meteo ERA5 istemcisi var |
| OSM'den otomatik su noktası adayı | düzeltme turunda yapıldı | opsiyonel `water_candidate_tags`; gerçek şehirde koşulmadı |
| ShakeMap senaryo ürünü girişi | düzeltme turunda yapıldı | `load_shakemap` + `simulate(shakemap=...)`; gerçek ShakeMap dosyasıyla denenmedi |
| Yayımlanmış GMPE / kalibre kırılganlık | yapılmadı | doğrulanabilir katsayı kaynağına erişim yoktu; varsayımsal olarak etiketlendi |
| `official_facilities.geojson` genel birleştirme | düzeltme turunda yapıldı | `load_city(config)` her şehirde ekliyor |
| Tarayıcıda (Playwright) smoke test | küçültüldü | tarayıcı yok; yerine node DOM stub'ıyla her sayfa her şehirde çizim testi + yapı testi |
| Deprem planı eşik ızgarası | küçültüldü | süre için deprem yalnız varsayılan eşikte, tüm bütçelerle hesaplanır |

## 2. Test özeti
```
pytest -q -o addopts=""
294 passed, 1 skipped in 20.79s     # düzeltme turu sonu (ilk tur sonu: 266 passed, 1 skipped)
```
Düzeltme turunda yeni test dosyaları: `test_p0_p1_fixes`, `test_p2_fixes` (+ `tests/web_focus.js`);
`test_optimize`, `test_earthquake`, `test_action_plan_export`, `test_forecast`, `test_city_osm`,
`test_web_site`, `test_app_smoke` genişletildi.
Başlangıç 222 passed, 1 skipped. Yeni test dosyaları: `test_flood_roadmap`, `test_forecast`, `test_drought`,
`test_earthquake`, `test_action_plan_export`, `test_web_site` (+ `tests/web_harness.js`), `test_new_city`;
`test_app_smoke` genişletildi. tiny_city sözleşme değerleri korunuyor: 360 / 350 / 10; 250 → 170 → `BC` ile 250.

## 3. Dış kaynak erişimi ve TimesFM
`logs/access_check_2026-12-19.json`:
| Kaynak | Sonuç |
|---|---|
| pypi.org | erişildi (yalnız sürüm/lisans bilgisi okundu) |
| huggingface.co, archive-api.open-meteo.com, data.worldpop.org, overpass-api.de, data.chc.ucsb.edu (CHIRPS), emergency.copernicus.eu, earthquake.usgs.gov, unpkg.com | proxy 403, erişilemedi |

TimesFM: **çalışmadı**. PyPI'da `timesfm` 3.0.2 (Apache-2.0 kod), varsayılan checkpoint
`google/timesfm-3.0-pytorch`; 3.0 ağırlıkları ticari olmayan lisanslı. Tüm tahminler baseline ile, "TimesFM bu
ortamda çalıştırılmadı" etiketiyle üretildi.

## 4. Örnek sonuçlar (SYNTHETIC grid şehir — gerçek sonuç değildir)
Grid: 576 düğüm, core nüfus 46 296 (sentetik). Kaynak: `web/public/data/synthetic_grid/`.

**Sel planı** (bütçe 5, eşik 5 dk, yol grubu): önce 32 168 → sel sonrası 19 085 → plan sonrası 21 238.
| Yöntem | Ek erişim (kişi, senaryo) |
|---|---|
| Greedy | 2 153 |
| Rastgele, 10 seed ortalaması (aralık) | 490,6 (169 – 1 969) |
| En ucuz önce | 187 |
| Tam arama | atlandı (aday > 12) |

Etkiye dayalı aday listesi: bütçe 6 / 8 adaylık kısa listede eski kuralın (kenar sayısı) bulduğundan fazla
kazanç (`test_impact_shortlist_beats_edge_count_shortlist`). Sentetik selde hastane sel alanında olmadığı için
devre dışı hastane yok; ilk iki adım "Yatay Cd. 13" ve "Yatay Cd. 9" onarımı.

**Deprem sağlam plan** (M6.5 merkez senaryosu, 30 tekrar, eşik 5 dk): önce 32 168 → deprem sonrası ortalama
22 322 → plan sonrası ortalama 24 439 (bütçe 5) / 25 278 (bütçe 10). Kısa liste artık beklenen etkiye göre.
| Yöntem (bütçe 5) | Ortalama ek erişim |
|---|---|
| Greedy | 2 116 (ilk adım: "Köprü 13 onarımı") |
| Rastgele (10 seed ort.) | 146 |
| En ucuz önce | 347 |

**Kuraklık sınama tablosu** (son 36 ay, 3 ay ufuk, 34 başlangıç):
| Seri | Model | MAE | sMAPE % |
|---|---|---|---|
| Baraj doluluğu (%) | climatology | 13,74 | 20,1 |
| | seasonal_naive | 12,38 | 18,5 |
| | persistence_seasonal | **3,42** | 5,3 |
| | holt_winters_damped | 4,24 | 6,6 |
| Aylık yağış (mm) | climatology | 18,79 | 60,2 |
| | seasonal_naive | 18,16 | 56,4 |
| | persistence_seasonal | **17,20** | 84,5 |
| | holt_winters_damped | 18,02 | 84,3 |
Sınama döneminde %30 altı olay olmadığı için alarm yakalama/yanlış alarm oranları hesaplanmadı ("—").

**Su planı**: güncel doluluk %34,7 (dikkat), SPI-3 −2,67 (aşırı kurak). Alarm (%30) seviyesine kalan süre:
kötümser 6 ay (2026-06), medyan 8 ay (2026-08), iyimser ufukta yok. Bütçe 5, 10 dk yürüme: mevcut noktalara
erişen 721 → plan sonrası 5 910 kişi (greedy +5 189; rastgele ort. +3 938; en ucuz +3 602); 4 su noktası,
en geç kurulum ayı 2026-06. Seçim artık hücre bazlı öncelik (V skoru) ağırlıklı olduğu için kişi kazancı ilk
turdaki +5 371'den biraz düşük; öncelikli hücrelere daha çok kapsama veriyor.

**Sıcak hava** (bütçe 5, 10 dk yürüme, hücre bazlı ağırlık): 2 449 → 6 826 kişi (greedy +4 377; rastgele ort.
+2 242; tam arama +4 639 kişi; seçim ağırlıklı kapsamaya göre yapıldığı için kişi sayısında tam arama önde,
bu uyarıda yazıyor).

**Ağaçlandırma / gölgelendirme** (bütçe 5, 10 dk yürüme): ağırlıklı öncelik kazancı greedy 2 375, rastgele ort.
1 189, en ucuz önce 594 birim (kişi değildir); 3 adım (2 ağaç koridoru, 1 gölgelik). Sentetik kuraklık seviyesi
yüksek olduğu için kuraklık çatışma uyarısı açık. Plan °C düşüşü iddia etmez.

**Benchmark** (`reports/final/benchmark.csv`, SYNTHETIC zincir graf): 50 000 düğümde greedy 5,9 sn'de
tamamlandı (ilk turda 9,9 sn). Yoğun 2B grid (`scripts/bench_dense_grid.py`, 224×224 = 50 176 düğüm, 199 808
kenar, nehir satırında 224 kapalı segment): plan 9,6 sn, greedy 5,7 sn'de tamamlandı, zaman aşımı yok
(`reports/final/benchmark_dense_grid.json`). Bunlar çalışma süresi kanıtıdır, şehir sonucu değildir.

## 5. Web sitesi ve export
```bash
python scripts/run_scenarios.py --city configs/grid_city.yaml --no-timesfm
python scripts/export_web.py    --city configs/grid_city.yaml --out web/public/data
python -m http.server -d web 8000            # http://localhost:8000
```
- Sayfalar: Genel bakış (harita + readiness), Sel, Deprem, Sıcak hava (+ ısı adası ve ağaçlandırma), Kuraklık
  ve su, Şehir eylem planı, Kaynaklar ve sınırlar. Şehir seçici `index.json`'dan gelir.
- Yol haritası tablosunda bir adıma tıklamak (veya Enter) haritayı o müdahaleye yaklaştırır, vurgular ve açılır
  pencereyi açar; Leaflet yoksa SVG çizimde aynı adım vurgulanır.
- Leaflet önce CDN'den, olmazsa `web/vendor/leaflet/` yerel kopyasından yüklenir; ikisi de yoksa SVG çizim.
- Şemalar: `web/schema/{index,city,readiness,plans,action_plan,forecast,backtest,geojson}.schema.json`
  (JSON Schema 2020-12). Export her dosyayı doğrular, > 5 MB'ı reddeder, NaN/Infinity yazmaz.
- Hazır export: `synthetic_grid` (tüm modüller READY) ve `tiny_city` (deprem/kuraklık MISSING örneği).
- Deploy yapılmadı.

## 6. Ekibin yapacağı gerçek veri koşusu
Özet (`docs/GERCEK_VERI_KOSUSU.md`): ortam kur → erişim kontrolü → València `fetch_data → build_city →
city_readiness → run_scenarios → export_web` → Manisa aynı zincir → (varsa) kuraklık dosyaları → (ops.)
TimesFM kurulumu ve `--no-timesfm` olmadan tekrar → site ve panel kontrolü.

Bizim temin etmemiz gereken veriler (`docs/VERI_GIRISI.md`):
- Manisa AOI onayı ve WorldPop TUR dosya adının doğrulanması.
- Manisa deprem senaryolarının AFAD/ESHM20 ile gözden geçirilmesi (`data/inputs/manisa_center/earthquake_scenarios.yaml`).
- Kuraklık/su için: aylık yağış (`rainfall_monthly.csv`; yoksa Open-Meteo ERA5 otomatik denenir), baraj listesi
  ve doluluk serisi (`reservoirs.csv`, `reservoir_levels.csv`), su dağıtım noktası adayları (`water_points.geojson`).
- (Ops.) Manisa yerel sel poligonu (`hazard_flood.geojson`), müdahale maliyetleri (`intervention_costs.csv`).

## 7. Kabul kriterleri
| Kriter | Durum | Kanıt / not |
|---|---|---|
| Mevcut testler kırılmadı, tiny_city 360/350/10 ve 250→170→250 | MET | `test_plan_integration`, `test_flood_roadmap` |
| Faz 1: greedy ≥ random ort. ve ≥ cheapest (sentetik grid) | MET | `test_greedy_at_least_random_mean_and_cheapest` |
| Faz 1: etkiye dayalı liste eski kuraldan fazla kazanç | MET | `test_impact_shortlist_beats_edge_count_shortlist` |
| Faz 1: gruplama maliyeti, steps kümülatifi = after − disrupted | MET | `test_flood_roadmap` |
| Faz 1: gerçek València'da plan kazancının artması | NOT MET (gerçek veri) | ekip koşusu §2 |
| Faz 2: ısı sekmesinde unknown kalmaz | MET (fixture) | `test_app_smoke` |
| Faz 3: TimesFM adaptörü + baseline + backtest | PARTIAL | kod + mock testi MET; TimesFM gerçek koşu NOT MET |
| Faz 3: Open-Meteo/CHIRPS istemcisi fixture testi | PARTIAL | Open-Meteo MET; CHIRPS istemcisi yok (CSV ile) |
| Faz 4: sentetik baraj serisiyle uçtan uca tahmin → seviye → plan → steps | MET | `test_drought_end_to_end_plan` |
| Faz 4: litre/kesinti tarihi uydurulmaz | MET | kod + test metin kontrolü |
| Faz 5: deprem senaryosu `validate_flood`'dan geçer, seed determinizmi | MET | `test_earthquake` |
| Faz 5: Manisa config + readiness (veri yokken MISSING) | MET | `reports/readiness/manisa_center.json` |
| Faz 5: kalibre GMPE / ShakeMap | PARTIAL | ShakeMap girişi var (test: sentetik PGA alanı); GMPE ve kırılganlık hâlâ gösterim amaçlı |
| P0–P3 düzeltme listesi | MET (offline) | §1 düzeltme turu tablosu; MILP, kapasiteli optimizasyon ve MapLibre bilerek yapılmadı |
| Çıkış listesi: testler, export şema/boyut, ağaçlandırma katmanı ve uyarılar, adım→harita, şehir seçici, 50k + yoğun grid | MET | `test_p2_fixes`, `test_web_site`, `test_app_smoke`, `reports/final/benchmark*.{csv,json}` |
| Faz 6: action_plan.json şemadan geçer | MET | `test_action_plan_export` |
| Faz 7: export şema + boyut + determinizm | MET | `test_export_*` |
| Faz 7: site tüm sekmelerde veri okur | MET (stub) | `test_every_page_renders_from_exported_data_in_node_dom_stub`; gerçek tarayıcı testi yapılmadı |
| Faz 8: new_city, readiness, şablonlar, dokümanlar | MET | `test_new_city`, `docs/` |
| Web/panel sayıları yalnız hesap çıktısından | MET | site `public/data` okur; test hardcode kontrolü |
| Gerçek veri çıktıları (València, Manisa) | NOT MET | erişim yok |
| > 5 MB dosya yok, `data/raw|processed` commit edilmedi | MET | en büyük export dosyası < 1 MB |

### 7.1 Hackathon teslimi güncellemesi (`feature/urun-hackathon` + `fix/algoritma-demo`, `docs/URUN_PLANI.md` §0)
| Kriter | Durum | Kanıt / not |
|---|---|---|
| Gerçek València sel koşusu (30 dk bütçe 5→10: +37.562→+38.449; 15 dk b=5: +43.616) | MET | `web/public/data/valencia_south/`, `reports/VALENCIA_GERCEK_KOSU.md` |
| Gerçek Manisa deprem/ısı/kuraklık koşusu (M6,5 +670→+1.590, Ulupark `mns_wp01` çözüldü) | MET | `web/public/data/manisa_center/`, `reports/MANISA_GERCEK_KOSU.md`, `tests/test_p0_consistency.py` |
| P0 tutarlılık: tek kaynak readiness, 4 durumlu alarm, `default_case`, `geometry_ref` doğrulama, istek yaşam döngüsü & 390 px mobil | MET | `tests/test_p0_consistency.py`, Chrome doğrulaması (`reports/screens/`) |
| P1 Atlasova omurgası (A1 seri darboğaz, A3 devre dışı hastane, A4/A5/A7, 3 varyant, dayanak kartı, 5 adımlı rehber) | MET | `resilience/atlasova.py`, `tests/test_atlasova.py`, `web/public/data/atlasova/` |
| P2 "Gerçek şehirlerden kanıt" (`#kanit`, 8 şehir, Cape Town baseline sınaması, Barcelona/İstanbul/Noto/Buffalo/Kahramanmaraş) | MET | `web/schema/evidence.schema.json`, `web/public/data/evidence/`, `tests/test_evidence.py` |
| P3 TimesFM devir paketi (Cape Town + València/Manisa ERA5 CSV + komut zinciri) | MET (devir hazır) | `docs/TIMESFM_DEVIR.md` (TimesFM gerçek koşusu ekip arkadaşının PC'sinde) |
| P4 "Nasıl hesaplandı?" 4 duraklı panel, paylaşılabilir URL, demo provası, gerçek Chrome masaüstü + 390 px mobil doğrulama | MET | `docs/DEMO_AKISI.md`, `tests/test_web_site.py`, `reports/URUN_HACKATHON_RAPORU.md` |
| D1–D5 Düzeltme turu: SHA-256 ad-nötr tie-break, genişletilmiş ikili ileri bakış + 1-değişim, Atlasova maliyet tablosu & nötr ID, Yöntem başarısı raporu, 1280×800 harita + TR ondalık | MET | `reports/DUZELTME_RAPORU.md`, `reports/YONTEM_BASARI.md`, `tests/test_search_fairness.py`, `tests/test_method_report.py` |

## 8. Açık riskler
- **Gerçek veri süresi**: València'da 15 sel planı + Manisa'da deprem Monte Carlo süresi ölçülmedi. Zaman aşımı
  olursa sonuçlar `timeout` etiketli çıkar; config'teki `time_budget_s` değerleri artırılmalı.
- **Deprem fiziği gösterim amaçlı**: GMPE katsayıları ve kırılganlıklar kalibre değil; jüriye "senaryo
  karşılaştırma aracı" olarak sunulmalı, hasar tahmini olarak değil.
- **TimesFM**: CPU'da çalışma ve `timesfm3` API'si yalnız paket README'sinden doğrulandı, çalıştırılmadı.
  3.0 ağırlıkları ticari olmayan lisanslı.
- **Manisa su kaynağı**: şehrin suyu büyük ölçüde yeraltından olabilir; baraj serisi yoksa kuraklık modülü
  SPI ile sınırlı kalır (doğrulanmalı).
- **WorldPop TUR URL** türetildi; yanlışsa fetch başarısız olur (log'a düşer, sahte veri üretilmez).
- **Leaflet**: CDN yoksa yerel kopya yüklenir, ama OSM altlık karoları yine internet ister; internetsiz sunumda
  harita katmanları altlıksız görünür. Yerel yedek gerçek tarayıcıda denenmedi (bu ortamda tarayıcı yok).
- **Su noktası adayları**: OSM etiketinden gelen adaylar (okul, toplum merkezi, çeşme) varsayımsaldır;
  belediyeyle doğrulanmalı.
- **Yeni fizik katmanları**: derinlik eşikleri (0,3 / 0,6 m), moloz kırılganlığı ve korelasyon bloğu planlama
  varsayımıdır; gerçek ShakeMap veya derinlik rasteriyle henüz koşulmadı.
- **Isı adası skoru**: gerçek LST/NDVI dosyası yoksa ısı modülü DEGRADED (üniform ağırlık), ağaçlandırma MISSING.

## 9. Latest local Valencia run after main sync (2026-12-19)

The current feature branch was synchronized with `origin/main` through PR #14. Valencia was rebuilt from the existing downloaded raw inputs, then readiness, scenarios and web export were regenerated. Raw and processed inputs remain ignored. The compact attributed output is in `web/public/data/valencia_south/`.

Commands (PowerShell):

```powershell
$env:PYTHONPATH = (Get-Location).Path
$env:PYTHONUTF8 = '1'
.venv\Scripts\python.exe scripts/build_city.py --city configs/valencia_south.yaml
.venv\Scripts\python.exe scripts/city_readiness.py --city configs/valencia_south.yaml
.venv\Scripts\python.exe scripts/run_scenarios.py --city configs/valencia_south.yaml --no-timesfm
.venv\Scripts\python.exe scripts/export_web.py --city configs/valencia_south.yaml --out web/public/data --scenarios reports/scenarios
```

- QC: `build_status=ok`; core population 712,273.0 (WorldPop MODEL_ESTIMATE); drive 19,059 nodes / 36,360 edges; walk 78,923 nodes / 240,916 edges; 32 hospitals and 183 cooling candidates. Drive `too_far` population is 847.1 and remains unmapped for access reporting.
- Readiness: city/flood `READY`; heat `DEGRADED` (no cell-level heat priority grid, so weights are uniform); earthquake/greening `MISSING`. The Open-Meteo ERA5 rainfall request was blocked with Windows `WinError 10013`, so drought is `MISSING` in this run. TimesFM was disabled.
- Runtime: rebuild 86.2 s; flood scenarios 187.8 s; heat 23.24 s; drought attempt 0.09 s; web export 5.8 s (17 files).
- Flood comparison population is weighted to the part of official CEMS EMSR773 AOI03 Horta Sud inside the current demo core: 312,987 estimated residents (WorldPop 2025; area-weighted 100 m cells). This is not the full Horta Sud population or a count of residents inside flooded polygons. At the same 5-unit budget and 30-minute threshold, low/central/high cases show 0/12/641 modeled access loss and 0/12/195 estimated residents regaining access after planned repairs. These are passability sensitivities, not event-time closure observations or probability quantiles.
- A separate flood-footprint view intersects CEMS observed `Flooded area` + `Flood trace` polygons with the current core and estimates 50,200 residents inside that footprint. Under low/central/high road cases, 0/1,618/48,587 residents have longer modeled hospital routes; high stress adds 65,562 resident-minutes among cells that retain a route and leaves 238 with no route. With 5 existing road-length proxy units, the high-case optimizer reconnects an estimated 84.5 residents. These are scenario estimates, not a census of affected people or measured event travel times.
- A Spanish Transport Ministry update reports up to 300 people and 120 machines at peak while reopening 118 km on the V-31, V-30, A-3, and A-7. It does not provide local crew assignments or repair duration per road segment; these totals are documented as context and are not used as local crew inventory. Current optimizer budget units are road-length proxies, not crew counts or work hours.
- Flood destinations use only 9 Generalitat public-hospital locations. Event-time operating status and capacities are unknown; they are assumed open only for this access calculation. No official public hospital intersects the mapped flood extent, so the separate hospital-outage sensitivity disables none.
- CEMS transportation damage is used as observed evidence and explicit passability assumptions. The spatial crosswalk matched 3,638 physical OSM segments unambiguously and excluded 11 ambiguous records; matching does not validate passability. The map outlines the AOI03 population focus.
- Heat: the 2025-07-01 to 07 Historical Forecast archive was used. Uniform priority weighting remains `DEGRADED`; existing-center baseline is 0 while official operating status is unknown. Five hypothetical OSM candidates produce 140,939 estimated accessible population at the 10-minute walking threshold; capacities are unknown.
- Export: 17 Valencia files; schema validation completed. Readiness modules in the report and web export match. Raw raster and graph files are not exported.
- Verification: full pytest suite passed (`PYTHONUTF8=1`, exit code 0); the population-focus and access-impact helper tests pass; the flood page rendered in-browser with zero console errors.

## 10. Flood scenario map playback

The flood page shows the AOI03 population boundary, observed CEMS road damage, scenario closures/slowing, and repair steps as separate map layers. Its comparison table reports access lost under each road case and estimated access regained after repairs. Low/central/high are sensitivity assumptions, not probabilities. Access gain need not increase with severity because each network disruption is optimized separately under the same budget; it is not a severity score. The extra hospital option is separate and currently reports no intersecting official hospital, so it applies no hospital closure.

Source provenance, limitations and defense-ready Q&A are recorded in [`reports/VALENCIA_SCENARIO_SAVUNMA_NOTLARI.md`](VALENCIA_SCENARIO_SAVUNMA_NOTLARI.md).

## 11. Scenario-based crew recovery pilot

The high-stress CEMS road case uses a scenario-based 3-crew, 8-hour shift: two crews repair `Damaged` segments, one verifies `Possibly damaged` segments, while `Destroyed` segments stay closed for this shift. A class-stratified shortlist selected 13 `Damaged` and 11 `Possibly damaged` jobs (21.35 assumed crew-hours); the schedule fits in 7.86 hours. Modeled population within the 30-minute access threshold rises by 120.8; the weighted route-time sum also falls by 18,266 person-minutes. Crew allocation, closure policy, and work rates are planning assumptions, not observed Valencia operations; depot travel is excluded and no global optimum is claimed. The web plan JSON labels the output `MODEL_ESTIMATE` derived partly from `SCENARIO` inputs.
