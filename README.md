# Sleepless_Syntax — Resilience Atlas

> **Final teslim (feature/final-plan):** Ana akış tek karar sorusudur: *Ciutat Vella'da beş yeni serinleme noktası
> için hangi yerleri önce inceleyelim?* Ana sayfa → **Planı karşılaştır** → panelde bütçe, eşik ve amaç → tek sayfa
> yazdırma. Referans değerler `docs/TESLIM_REFERANSI.md`, demo `docs/DEMO_AKISI.md`, teslim kararı
> `reports/final/TESLIM_KARARI.md`, çalıştırma modları (statik, canlı, tam veri, Streamlit) `docs/CALISTIRMA_MODLARI.md`. Aşağıdaki eski tablolar tarihsel kanıttır; sunumda kullanılmayan iddialar
> (eşdeğer tasarruf, verimlilik katı, iş emri) bu dalda ekrandan kaldırıldı.


**Afet gelmeden öngör, veriyle önceden hazırlan.** Google TimesFM 2.5 kovaryatlı zaman serisi tahminleri, çok yıllık iklim/baraj/istasyon gözlemleri, uydu yüzey ısısı (Landsat 9), yapı stoğu (İBB 959 mahalle) ve yönlü yol ağlarını birleştirerek belediyeler için **afet öncesi öngörü ve hazırlık sırası** kıyaslayan; afet gerçekleşirse **opsiyonel yol açma ve çoklu ekip vardiyası tatbikat taslağı** (QGIS GeoJSON · CSV) üreten karar destek aracı. Bireysel acil durum navigasyonu değildir.

## Canlı Ürün ve Hızlı Başlangıç

```bash
source .venv/bin/activate
python scripts/serve.py --port 8080 --preload   # Canlı Karar Motoru + Web Platformu -> http://localhost:8080
# Yalnızca statik / tam çevrimdışı sunum için:
python -m http.server -d web 8080
```

| Faz / Parça | Nerede | Öne Çıkan Gerçek Çıktılar |
|---|---|---|
| **Faz 1 · Öngörü & Erken Uyarı (TimesFM 2.5)** | `web/ongoru.html`, `web/ongoru.js`, `resilience/preparedness.py`, `web/public/data/climate_packs/` | **Google TimesFM 2.5 (`timesfm-2.5-200m-pytorch`, `timesfm_ran=true`)** ERA5 yağış/ET0 kovaryatlı 12 aylık akış tahmini: Manisa Gediz'de `MAE 5,63 m³/s` ile tek değişkenli TimesFM (`7,24`) ve tüm basit taban modelleri (`5,93`) geçer (3 aylık geçmiş sınaması, modellenmiş akış). València akış noktasının Júcar Nehri'ni temsil ettiği doğrulanmadığı için öngörüsü gösterilmez; **30 gözlenen CHJ barajı (%54,4 doluluk)** izlenir. **Barcelona El Raval X4** 18 yıllık 6.552 gözlemde `≥34,3 °C` gün sayısı ilk 5 yılda `1,4`, son 5 yılda `4,0 gün/yıl`; farkın çoğu 2026'daki 9 günden gelir, kesin eğilim kanıtı değildir. **Cape Town Big-6** 316 ay gerçek baraj serisi (`%76,2` alarm yakalama). **Canlı Open-Meteo 5g & USGS 30g telemetri.** |
| **Faz 2 · Afet Öncesi Hazırlık Stüdyosu (Mod 1)** | `web/plan.html`, `web/studio.js`, `resilience/whatif.py`, `resilience/server.py` | Hazır onarım sırası ve stres testi (`1× – 2,5×`; canlı hesap yalnız paketi olan şehirde): köprü/koridor onarım sırası, mevcut hastane koruması varsayımı, Cape Town su tasarrufu politikası (`%15` tasarrufla `+19,5 puan` rezerv) ve kademeli eylem tetikleyicileri, Barcelona resmî 155 belediye kaynaklı serinleme merkezi + 18 sahneli çok tarihli Landsat ısı adası planı (`+1.976` kişi 5 dk erişim · 5 yeni nokta). |
| **Faz 3 (Opsiyon) · Kriz Anı Yol & Ekip Vardiyası (Mod 2)** | `resilience/crew_recovery.py`, `resilience/economics.py`, `web/sehirler.html` | Önlemlere rağmen afet vurursa: València sel (`3×8 sa`, 24 iş, `18.266 kişi-dk`), İstanbul Mw 7,5 (`4×8 sa`, 16 iş, `+20.461 kişi`, `45.527 kişi-dk`), Manisa M6,5 (`3×8 sa`, 15 iş, `+2.493 kişi`, `208.595 kişi-dk`) canlı ekip çizelgeleme, planlama birimiyle etki kartı ve **tatbikat taslağı GeoJSON · CSV** çıktısı (iş emri değildir). |
| **İleri Dayanıklılık Stres Testleri** | `resilience/hazards/multidate_heat.py`, `bottleneck_n1.py`, `capacity_sensitivity.py`, `compound_hazard.py`, `drought_triggers.py` | **Barcelona B1–B6:** 155 resmî iklim sığınağı vs OSM proxy kıyası + 2025 yazından 18 Landsat sahnesiyle kalıcı ısı adası (118/547 hücre) ve Jaccard optimizasyon kararlılığı. **İstanbul & Manisa:** N-1 tek bağlantı kesintisi (SPOF) ana arter darboğaz taraması. **Atlasova (SYNTHETIC):** `%50/%100/%150` kapasite yığılma duyarlılığı ve bileşik afet (`Deprem+Sıcak`, `Sel+Sıcak`, `Sel+Hastane Kapasitesi`). **Cape Town:** 4 kademeli baraj doluluk eylem tetikleyicisi. |
| **Canlı Karar Sunucusu (API + Web)** | `resilience/server.py`, `scripts/serve.py` | `/api/health`, `/api/live/telemetry`, `/api/preparedness`, `/api/plan/live`, `/api/crew/live`, `/api/drought/whatif`, `/api/dispatch/export` (statik/çevrimdışı modda otomatik yedek). |
| **Ayrıntılı Analist Paneli (8 Sekme)** | `web/panel.html`, `web/app.js` | Tüm şehirler, iklim veri paketleri & TimesFM 2.5 JSON bağlantıları, yöntem kıyas tabloları (138 gerçek şehir senaryo satırının 114'ünde öneri iki alternatifi kesin geçiyor, kalanlarda eşitlik; 140 sentetik satır ayrı) ve 8 şehir kanıt kartı (`http://localhost:8080/panel.html`). |
| **İklim Paketleri & Varlık Üreticileri** | `scripts/fetch_climate_bundles.py`, `scripts/build_live_assets.py` | ERA5, GloFAS, CHJ baraj, Meteocat X4 + TimesFM 2.5 (`--with-timesfm`), telemetri kaydı, Cape Town serisi, çoklu ekip vardiyaları ve `preparedness_brief.json`. |

`web/public/data/` içindeki hazır export'lar:
- **SYNTHETIC** demolar (`atlasova`, `synthetic_grid`, `tiny_city`): site bunları mor "SENTETİK GÖSTERİM" bandıyla gösterir (kanıt sekmesinde gizli). Varsayılan açılış **`atlasova`** (A1 orta sel, sentetik maliyet tablosu + daraltılabilir 5 adımlı rehber).
- **`valencia_south`**: yerelde üretilmiş gerçek veri export'u (2025 WorldPop, güncel OSM, 2024 CEMS EMSR773 AOI03 GRA v2 `damage_gra` + resmî kamu hastaneleri — **retrospektif senaryo**). Merkez rekonstrüksiyonda 30 dk erişim kaybı **12** kişi; ihtiyatlı stres testinde (yüksek etki) **641** kişi, 15 dk eşikte **2.951** kişi ve bütçe 10 ile **+2.275**. Asıl çıktı **3 ekip × 8 saatlik vardiya çizelgesi**: 24 iş, tahmini **18.266 kişi-dakika** yol süresi tasarrufu ve web sitesinde adım adım simülasyon ([`reports/VALENCIA_SCENARIO_SAVUNMA_NOTLARI.md`](reports/VALENCIA_SCENARIO_SAVUNMA_NOTLARI.md)).
- **`barcelona_ciutat_vella`**: Generalitat belediye kaynaklı **155 resmî serinleme merkezi** (`+1.976 kişi` · 5 dk yürüme · 5 yeni nokta) ile OSM proxy kıyası, El Raval X4 18 yıllık istasyon gözlemi ve **2025 yazından 18 Landsat 8/9 sahnesinin çok tarihli kalıcı ısı adası + Jaccard kararlılık analizi** (yüzey sıcaklığı hava sıcaklığı değildir; tesis kapasitesi ve fiilî açıklık bilinmiyor).
- **`manisa_center`**: yerelde üretilmiş gerçek veri + parametrik deprem export'u (varsayılan M6,5 Manisa Fayı, bütçe 5 → 10: +670 → +1.590; Ulupark `mns_wp01` dahil tüm geometri referansları çözüldü; [`reports/MANISA_GERCEK_KOSU.md`](reports/MANISA_GERCEK_KOSU.md)).
- **`evidence/`**: 8 gerçek şehir için şema-doğrulanmış kanıt kartları (Cape Town 2000–2026 baseline sınaması, Barcelona El Raval X4 + ASPB, İstanbul İBB 959/959, Noto MLIT/USGS, Buffalo NOAA, Kahramanmaraş EMSR648).

## Hızlı başlangıç (tüm proje)

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -e '.[all]'        # veya sabit sürümler: -r requirements.txt -e .
# Bağımlılıkların tek kaynağı pyproject.toml; requirements.txt yalnız kilit (sabit sürüm) dosyasıdır.
source .venv/bin/activate

pytest -q -o addopts=""                                      # tüm testler, offline
python -m http.server -d web 8080                            # statik site (Atlasova + València + Manisa + İstanbul + Barcelona + Kanıt)
RESILIENCE_DATA_MODE=fixture streamlit run app.py            # ağsız SYNTHETIC analiz paneli

# Atlasova sentetik paketi yeniden üret + export et (≈8 sn)
python scripts/make_atlasova.py
python scripts/run_scenarios.py  --city configs/atlasova.yaml --no-timesfm
python scripts/export_web.py     --city configs/atlasova.yaml --out web/public/data
python scripts/export_site_map.py                            # site ve panel için Atlasova sokak haritası

# Gerçek şehir kanıt kartlarını (ve Cape Town baseline sınamasını) yenile
python scripts/forecast_series.py --series data/inputs/cape_town/reservoir_levels.csv \
  --reservoirs data/inputs/cape_town/reservoirs.csv --no-timesfm --out reports/cape_town/series_forecast.json
python scripts/build_evidence.py

# Gerçek veri (internet gerekir): docs/GERCEK_VERI_KOSUSU.md · Demo akışı: docs/DEMO_AKISI.md
```

- `RESILIENCE_DATA_MODE`: `auto` (varsayılan; `data/processed/valencia_south/` varsa onu kullanır) veya `fixture`.
- Paneldeki sekmeler gerçek `plan()` sonuçlarını gösterir; ağırlıklı kapsama kişi sayısı değildir.
- Deploy yapılmadı (izin gerekir). Statik site herhangi bir statik sunucuya `web/` klasörü kopyalanarak
  yayınlanabilir (ör. GitHub Pages: `web/` içeriği); yayın kararı ekibindir.

## Karar motoru (kişi 3)

```bash
python -m resilience.cli run --fixture --budget 1                                   # SYNTHETIC, beklenen 250 -> 170 -> 250
python -m resilience.cli run --city configs/valencia_south.yaml --hazard flood --budget 5 --seed 42 \
    --scenario data/processed/valencia_south/hazards/flood/cems_emsr773_aoi03_gra_v2_medium.json
python scripts/run_benchmark.py --sizes 50 500 5000 50000 --seed 42
```

```python
from resilience.optimize import plan
result = plan(city, scenario_dict, budget_units=5, threshold_s=1800, method="greedy", seed=42,
              grouping="road")              # PlanResult v2 + steps[] yol haritası (shortlist="impact" varsayılan)
```

Ayrıntı: `reports/member3/assumptions.md`, `reports/member3/evidence.md`.

## Şehir paketi ve sel (kişi 1)

Gerçek veriyle València paketi (`configs/valencia_south.yaml`, core AOI demo dikdörtgeni, buffer 3 km):

```bash
python scripts/fetch_data.py --city configs/valencia_south.yaml      # [--only population|osm|flood] [--force]
python scripts/build_city.py --city configs/valencia_south.yaml      # [--no-flood]
```

- `fetch_data.py` ham veriyi `data/raw/valencia_south/` altına indirir; her deneme `reports/member1/fetch_log.json`'a yazılır. Başarısız kaynak loglanır, diğerlerine devam edilir.
- `build_city.py` paketi `data/processed/valencia_south/` altına yazar, `load_city` ile yeniden doğrular, `hazards/flood/*.json` (low/medium/high) üretir ve `reports/member1/qc_report.{json,md}` + `data_manifest.json` yazar. CEMS ZIP yoksa sel kapsamı açıkça SYNTHETIC etiketli fallback'tir. Ham veri yoksa paket üretilmez.
- Geofabrik PBF fallback'i için: `uv pip install --python .venv/bin/python -e '.[geo,pbf,dev]'`.

```python
from resilience.sources.city import load_city, load_flood_scenario, flood_scenario_paths
from resilience.hazards.flood import build_flood_scenario
from resilience.ui.map_data import map_layers

city = load_city("configs/valencia_south.yaml")      # veya "data/fixtures/tiny_city" (SYNTHETIC)
city.population_summary("drive")                     # total / mapped / unmapped (unmapped = too_far + unmapped)
city.snap_summary("walk")                            # total / snapped / too_far / unmapped
for p in flood_scenario_paths(city):
    sc = load_flood_scenario(p, city)
layers = map_layers(city, sc)                        # dict[str, GeoJSON FeatureCollection], EPSG:4326
```

- Sözleşme ve doğrulama: `resilience/schema.py` (v2). Fixture'ı yeniden üret: `python scripts/make_tiny_city.py`
- Testler (offline): `pytest -q tests/test_city*.py tests/test_flood*.py tests/test_contract.py`. Ağ testleri `@pytest.mark.network` ile işaretlenir, `--run-network` ile çalışır.
- Varsayımlar ve kanıt: `reports/member1/assumptions.md`, `reports/member1/evidence.md`.
- Atıf: yol ağı ve tesisler © OpenStreetMap contributors (ODbL); nüfus WorldPop (CC BY 4.0); sel kapsamı © European Union, Copernicus Emergency Management Service.

### Manisa merkez (ikinci şehir)

`configs/manisa_center.yaml` aynı şehir paketi kodunu kullanır (WGS84 core AOI, 3 km buffer, UTM 35N, 30 dk hizmet eşiği). Gerçek veri koşusu:

```bash
python scripts/fetch_data.py --city configs/manisa_center.yaml --only population
python scripts/fetch_data.py --city configs/manisa_center.yaml --only osm
python scripts/build_city.py --city configs/manisa_center.yaml --no-flood
```

- Nüfus 2025 WorldPop Türkiye (MODEL_ESTIMATE, [kaynak kataloğu](https://hub.worldpop.org/geodata/summary?id=75775)); yol ağı ve tesisler indirme anındaki OSM (OBSERVED). Veri dosyaları bu görevde indirilmedi; gerçek Manisa paketi **NOT MET**. Sel kaynağı bulunmadığından sel modülü **MISSING**.
- Ağsız demo, dondurulmuş SYNTHETIC `tiny_city` verisini ve aynı v2 rapor sözleşmesini kullanır.

```bash
python -m resilience.cli run --city configs/manisa_center.yaml --fixture --budget 1 --output reports/manisa_center/fixture_demo.json
```

### Manisa deprem kataloğu

Geçmiş deprem kataloğunu [AFAD](https://deprem.afad.gov.tr/event-catalog) veya [USGS ComCat](https://earthquake.usgs.gov/earthquakes/search/) üzerinden CSV olarak dışa aktarın ve `data/raw/manisa_center/earthquake_catalog.csv` konumuna koyun. Dönem, coğrafi kapsam ve varsa kaynak sorgu URL'si/sürümü yerel config'te belgelenebilir. UTF-8 CSV'de AFAD için `Date,Latitude,Longitude,Depth,Magnitude`; USGS için `time,latitude,longitude,depth,mag` alanları gerekli. Varsa olay kimliği ve büyüklük türü de korunur.

```bash
python -m resilience.sources.earthquake_catalog --city configs/manisa_center.yaml --out reports/manisa_center/earthquake_catalog.geojson
```

- Komut yerel dosyayı okur. Şehrin diğer ham verileri olmadan da çalışır. `build_city.py` ayrıca şehir paketi üretilirken `hazards/earthquake/catalog.geojson` katmanını, kaynak manifestini ve QC durumunu yazar.
- Katalogdan core + 3 km buffer içindeki episantr noktaları, olay sayıları, maksimum büyüklük ve config'teki `M >= 4.0` sayımı elde edilir. Eksik, boş veya geçersiz dosya **MISSING / NOT MET** ve bilinmeyen metrikler (`summary: null`) ile işaretlenir.
- Geçmiş katalog, `OBSERVED` referans katmanıdır. Deprem tahmini veya yol hasarı senaryosu üretilmez. Ayrıntılar [deprem kataloğu varsayımlarında](reports/manisa_center/assumptions.md).

## Heat scenario and dashboard (member 2)

The project configuration supports Python 3.11–3.13. On Windows, install the project and dashboard extra in a separate environment:

```powershell
py -3.12 -m venv .venv-climate
.venv-climate\Scripts\python.exe -m pip install -e ".[geo,dev,climate-ui]"
.venv-climate\Scripts\python.exe -m streamlit run app.py
```

Run climate UI tests:

```powershell
.venv-climate\Scripts\python.exe -m pytest -q
```

Refresh Open-Meteo and Generalitat snapshots (internet required):

```powershell
.venv-climate\Scripts\python.exe scripts/acquire_climate_sources.py
```

The free Open-Meteo API is for non-commercial use. The flood and heat tabs run the real optimizer (heat shows priority-weighted coverage, not a person count); drought/water and earthquake tabs run on the SYNTHETIC grid city in fixture mode. See `reports/member2/evidence.md` and `reports/member2/assumptions.md`.
