# Resilience Atlas — final raporu (bulut ajanı)

- Dal: `feature/final-app` (başlangıç: `docs/mvp-plan` @ `0649822`). Push yalnız bu dala; PR, merge, deploy yok.
- Son kod/doküman commit'i: **`7db4c8e`** (bu rapor onun üstünde ayrı bir commit'tir).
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

### Tamamlanamayan / küçültülen maddeler
| Madde | Durum | Neden |
|---|---|---|
| Gerçek València/Manisa çıktıları | yapılmadı | veri siteleri proxy 403; ekip koşusu: `docs/GERCEK_VERI_KOSUSU.md` |
| TimesFM gerçek çalıştırma | yapılmadı | Hugging Face 403, ağırlık inmedi; paket kurulmadı. Adaptör mock ile test edildi, çıktılar baseline ile ve etiketli |
| CHIRPS doğrudan indirme istemcisi | küçültüldü | erişim yok; CHIRPS alan ortalaması `rainfall_monthly.csv` olarak girilir. Open-Meteo ERA5 istemcisi var |
| OSM'den otomatik su noktası adayı (okul, spor tesisi vb.) | küçültüldü | `build_city` OSM etiket sorgusu değiştirilmedi; adaylar `water_points.geojson` ile verilir, yoksa plan hesaplanmaz (DEGRADED) |
| ShakeMap senaryo ürünü girişi | yapılmadı | yalnız parametrik GMPE; GMPE katsayıları gösterim amaçlı |
| Yayımlanmış GMPE / kalibre kırılganlık | yapılmadı | doğrulanabilir katsayı kaynağına erişim yoktu; varsayımsal olarak etiketlendi |
| `official_facilities.geojson` genel birleştirme | küçültüldü | panelde yalnız València iklim sığınakları birleştiriliyor; diğer şehirlerde dosya henüz okunmuyor |
| Tarayıcıda (Playwright) smoke test | küçültüldü | tarayıcı yok; yerine node DOM stub'ıyla her sayfa her şehirde çizim testi + yapı testi |
| Deprem planı eşik ızgarası | küçültüldü | süre için deprem yalnız varsayılan eşikte, tüm bütçelerle hesaplanır |

## 2. Test özeti
```
pytest -q -o addopts=""
266 passed, 1 skipped in 21.63s
```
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
kazanç (`test_impact_shortlist_beats_edge_count_shortlist`).

**Deprem sağlam plan** (M6.5 merkez senaryosu, 30 tekrar, eşik 5 dk): önce 32 168 → deprem sonrası ortalama
22 322 → plan sonrası ortalama 24 439 (bütçe 5) / 24 554 (bütçe 10).
| Yöntem (bütçe 5) | Ortalama ek erişim |
|---|---|
| Greedy | 2 116 (ilk adım: "Köprü 13 onarımı") |
| Rastgele (10 seed ort.) | 52 |
| En ucuz önce | 1 |

**Kuraklık sınama tablosu** (son 36 ay, 3 ay ufuk, 34 başlangıç):
| Seri | Model | MAE | sMAPE % |
|---|---|---|---|
| Baraj doluluğu (%) | climatology | 13,74 | 20,1 |
| | seasonal_naive | 12,38 | 18,5 |
| | persistence_seasonal | **3,42** | 5,3 |
| Aylık yağış (mm) | climatology | 18,79 | 60,2 |
| | seasonal_naive | 18,16 | 56,4 |
| | persistence_seasonal | **17,20** | 84,5 |
Sınama döneminde %30 altı olay olmadığı için alarm yakalama/yanlış alarm oranları hesaplanmadı ("—").

**Su planı**: güncel doluluk %34,7 (dikkat), SPI-3 −2,67 (aşırı kurak). Alarm (%30) seviyesine kalan süre:
kötümser 6 ay (2026-06), medyan 8 ay (2026-08), iyimser ufukta yok. Bütçe 5, 10 dk yürüme: mevcut noktalara
erişen 721 → plan sonrası 6 092 kişi (greedy +5 371; rastgele ort. +3 938; en ucuz +3 602); 5 su noktası,
en geç kurulum ayı 2026-06.

**Sıcak hava** (bütçe 5, 10 dk yürüme): 2 449 → 6 826 kişi (greedy +4 377; rastgele ort. +2 242; tam arama
+4 639, yani greedy optimumun altında kaldı ve bu uyarıda yazıyor).

**Benchmark** (`reports/final/benchmark.csv`, SYNTHETIC zincir graf): 50 000 düğümde greedy 9,9 sn'de
tamamlandı (önceki `reports/member3/benchmark.csv` kaydında 11,4 sn'de zaman aşımına düşüp 0 kazanç vermişti;
ölçümler farklı makinelerde olabilir). Küçük boyutlarda kazançlar önceki kayıtla aynı.

## 5. Web sitesi ve export
```bash
python scripts/run_scenarios.py --city configs/grid_city.yaml --no-timesfm
python scripts/export_web.py    --city configs/grid_city.yaml --out web/public/data
python -m http.server -d web 8000            # http://localhost:8000
```
- Sayfalar: Genel bakış (harita + readiness), Sel, Deprem, Sıcak hava, Kuraklık ve su, Şehir eylem planı,
  Kaynaklar ve sınırlar. Şehir seçici `index.json`'dan gelir.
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
| Phase 1: Valencia flood gain on local real-data run | PARTIAL / measured | Budget 5, 30 min: +614 estimated access after disruption; comparison against the former +73 run is in section 9. |
| Phase 2: heat tab has no unknown result | MET (fixture and local city) | Heat plan connected to optimizer; local result and unknown official-center baseline documented in section 9. |
| Faz 3: TimesFM adaptörü + baseline + backtest | PARTIAL | kod + mock testi MET; TimesFM gerçek koşu NOT MET |
| Faz 3: Open-Meteo/CHIRPS istemcisi fixture testi | PARTIAL | Open-Meteo MET; CHIRPS istemcisi yok (CSV ile) |
| Faz 4: sentetik baraj serisiyle uçtan uca tahmin → seviye → plan → steps | MET | `test_drought_end_to_end_plan` |
| Faz 4: litre/kesinti tarihi uydurulmaz | MET | kod + test metin kontrolü |
| Faz 5: deprem senaryosu `validate_flood`'dan geçer, seed determinizmi | MET | `test_earthquake` |
| Faz 5: Manisa config + readiness (veri yokken MISSING) | MET | `reports/readiness/manisa_center.json` |
| Faz 5: kalibre GMPE / ShakeMap | NOT MET | gösterim amaçlı katsayılar, etiketli |
| Faz 6: action_plan.json şemadan geçer | MET | `test_action_plan_export` |
| Faz 7: export şema + boyut + determinizm | MET | `test_export_*` |
| Faz 7: site tüm sekmelerde veri okur | MET (stub) | `test_every_page_renders_from_exported_data_in_node_dom_stub`; gerçek tarayıcı testi yapılmadı |
| Faz 8: new_city, readiness, şablonlar, dokümanlar | MET | `test_new_city`, `docs/` |
| Web/panel sayıları yalnız hesap çıktısından | MET | site `public/data` okur; test hardcode kontrolü |
| Real city outputs (Valencia, Manisa) | PARTIAL | Valencia readiness, flood/heat plans and web export generated locally; Manisa real outputs remain NOT MET. |
| No web export file exceeds 5 MB; raw/processed inputs not committed | MET | Valencia export largest file 1,703,129 bytes; raw/processed data remain untracked/ignored. |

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
- **Leaflet CDN**: sunum makinesinde internet yoksa harita altlıksız SVG çizime düşer.
- **Su noktası adayları**: OSM'den otomatik aday yok; dosya verilmezse su planı hesaplanmaz.

## 9. Local Valencia data run (2026-12-19)

This records the real city run performed on the team workstation, separately from the cloud-agent limitations above. Raw and processed source data remain under ignored `data/raw/` and `data/processed/`; they are not committed. The compact, attributed web export is under `web/public/data/valencia_south/`.

Reproduction commands (PowerShell):

```powershell
.venv\Scripts\python.exe scripts/city_readiness.py --city configs/valencia_south.yaml
.venv\Scripts\python.exe scripts/run_scenarios.py --city configs/valencia_south.yaml --no-timesfm
.venv\Scripts\python.exe scripts/export_web.py --city configs/valencia_south.yaml --out web/public/data
```

- Readiness: city/flood/heat `READY`; earthquake `MISSING` (no scenario file); drought `MISSING` (no monthly rainfall; Open-Meteo ERA5 request was blocked with Windows `WinError 10013`).
- Run times: flood 49.42 s, heat 24.61 s, drought readiness 0.14 s. TimesFM was explicitly disabled with `--no-timesfm`.
- Flood: EMSR773 AOI03 GRA v2 medium, budget 5, 30-minute threshold. Estimated accessible population: 704,492 before -> 622,299 disrupted -> 622,913 after planning. The scenario loss is about 82,192; selected road groups add about 614 estimated accessible people. This is a retrospective scenario, not a measurement of actual road closures or access during the event.
- Heat: Open-Meteo Historical Forecast archive for 2025-07-01 to 07, 10-minute walking threshold, budget 5. The official center availability is `unknown`, so it is excluded from existing-center baseline access (0). Five hypothetical OSM candidates yield 140,939 estimated accessible people (19.8% of core population); weighted access is 159,261 priority units, not people. Facility capacity is not modeled.
- Web export: 11 city files, 3,048,410 bytes total; largest file 1,703,129 bytes. Export completed with schema validation. The static package excludes raw raster and graph files.

This pipeline run is not a substitute for unit tests; pytest was not rerun in this update.
