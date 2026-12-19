# Sleepless_Syntax — Resilience Atlas

Afet/iklim senaryolarında temel hizmet erişimini analiz eden ve sabit bütçeyle müdahale planlayan karar destek prototipi. Operasyonel acil durum navigasyonu değildir. Amaç ve yol haritası: [`MVP.md`](MVP.md); ajan kuralları: [`AGENTS.md`](AGENTS.md); eski rol dosyaları: `docs/archive/`.

## Final ürün (hackathon teslimi · `feature/urun-hackathon`)

| Parça | Nerede | Nasıl açılır |
|---|---|---|
| Web sitesi (Ana sayfa, Atlasova, Gerçek şehirler, Planı dene, Yöntem, Hakkında; yakınlaştırılabilir harita, 3B önce/sonra) | `web/*.html`, `web/site.js`, `web/site.css`, `scripts/export_site_map.py` | `python -m http.server -d web 8080` → http://localhost:8080 |
| Ayrıntılı panel (8 sekme, analist görünümü) | `web/panel.html`, `web/app.js` | aynı sunucu → http://localhost:8080/panel.html |
| Atlasova sentetik ana demo (A1/A3/A4/A5/A7, 3 varyant, 5 adımlı rehber) | `resilience/atlasova.py`, `scripts/make_atlasova.py` | Site açılışında varsayılan olarak Atlasova → orta sel açılır |
| Gerçek şehirlerden kanıt (8 şehir kartı) | `web/public/data/evidence/`, `scripts/build_evidence.py` | `#kanit` sekmesi (València, Manisa, Cape Town, Barcelona, İstanbul, Noto, Buffalo, Kahramanmaraş) |
| Analiz paneli (sel, sıcak, kuraklık/su, deprem) | `app.py` | `streamlit run app.py` (`RESILIENCE_DATA_MODE=fixture` ağsız demo) |
| Senaryo hesaplama ve seri sınaması | `scripts/run_scenarios.py`, `scripts/forecast_series.py` | `python scripts/run_scenarios.py --city configs/<city>.yaml` |
| Web export (+ JSON Schema + `geometry_ref` doğrulama) | `scripts/export_web.py`, `web/schema/` | `python scripts/export_web.py --city configs/<city>.yaml --out web/public/data` |
| 2 dakikalık demo provası ve TimesFM devir paketi | `docs/DEMO_AKISI.md`, `docs/TIMESFM_DEVIR.md` | — |
| Veri girişi, gerçek veri koşusu, TimesFM | `docs/VERI_GIRISI.md`, `docs/GERCEK_VERI_KOSUSU.md`, `docs/TIMESFM.md` | — |
| Raporlar ve kabul tablosu | `reports/URUN_HACKATHON_RAPORU.md`, `reports/DUZELTME_RAPORU.md`, `reports/YONTEM_BASARI.md`, `reports/FINAL_REPORT.md` | — |

`web/public/data/` içindeki hazır export'lar:
- **SYNTHETIC** demolar (`atlasova`, `synthetic_grid`, `tiny_city`): site bunları mor "SENTETİK GÖSTERİM" bandıyla gösterir (kanıt sekmesinde gizli). Varsayılan açılış **`atlasova`** (A1 orta sel, sentetik maliyet tablosu + daraltılabilir 5 adımlı rehber).
- **`valencia_south`**: yerelde üretilmiş gerçek veri export'u (2025 WorldPop, güncel OSM, 2024 CEMS EMSR773 AOI03 GRA v2 `damage_gra` + resmî kamu hastaneleri — **retrospektif senaryo**). Merkez rekonstrüksiyonda 30 dk erişim kaybı **12** kişi; ihtiyatlı stres testinde (yüksek etki) **641** kişi, 15 dk eşikte **2.951** kişi ve bütçe 10 ile **+2.275**. Asıl çıktı **3 ekip × 8 saatlik vardiya çizelgesi**: 24 iş, tahmini **18.266 kişi-dakika** yol süresi tasarrufu ve web sitesinde adım adım simülasyon ([`reports/VALENCIA_SCENARIO_SAVUNMA_NOTLARI.md`](reports/VALENCIA_SCENARIO_SAVUNMA_NOTLARI.md)).
- **`barcelona_ciutat_vella`**: Landsat 9 LST/NDVI yüzey ısı adası ızgarası (15 Ağustos 2025 geçişi), El Raval istasyon kanıtı ve OSM park/meydan vekiliyle serinleme noktasına yürüyerek erişim. OSM noktaları resmî iklim sığınağı değildir; yüzey sıcaklığı hava sıcaklığı değildir.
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
