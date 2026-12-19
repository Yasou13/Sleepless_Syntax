# Sleepless_Syntax — Resilience Atlas

Afet/iklim senaryolarında temel hizmet erişimini analiz eden ve sabit bütçeyle müdahale planlayan karar destek prototipi. Operasyonel acil durum navigasyonu değildir. Amaç ve yol haritası: [`MVP.md`](MVP.md); ajan kuralları: [`AGENTS.md`](AGENTS.md); eski rol dosyaları: `docs/archive/`.

## Final ürün (feature/final-app)

| Parça | Nerede | Nasıl açılır |
|---|---|---|
| Web sitesi (7 sayfa, harita, Türkçe) | `web/` | `python -m http.server -d web 8000` → http://localhost:8000 |
| Analiz paneli (sel, sıcak, kuraklık/su, deprem) | `app.py` | `streamlit run app.py` (`RESILIENCE_DATA_MODE=fixture` ağsız demo) |
| Senaryo hesaplama | `scripts/run_scenarios.py` | `python scripts/run_scenarios.py --city configs/<city>.yaml` |
| Web export (+ JSON Schema doğrulama) | `scripts/export_web.py`, `web/schema/` | `python scripts/export_web.py --city configs/<city>.yaml --out web/public/data` |
| Yeni şehir / hazırlık durumu | `scripts/new_city.py`, `scripts/city_readiness.py` | bkz. MVP §5.3 |
| Veri girişi, gerçek veri koşusu, TimesFM | `docs/VERI_GIRISI.md`, `docs/GERCEK_VERI_KOSUSU.md`, `docs/TIMESFM.md` | — |
| Son rapor ve kabul tablosu | `reports/FINAL_REPORT.md` | — |

`web/public/data/` içindeki hazır export'lar:
- **SYNTHETIC** demolar (`synthetic_grid`, `tiny_city`): site bunları mor "sentetik gösterim" bandıyla gösterir.
- **`valencia_south`**: bu repoda yerelde üretilmiş gerçek veri export'u. 2025 WorldPop nüfus tahmini, OSM anlık
  görüntüsü ve 2024 CEMS sel ürünüyle kurulmuş **retrospektif senaryodur**; olay anındaki gerçek erişim kaybının
  ölçümü değildir. Ham raster ve graf dosyaları repoda yoktur. Sayılar ve süreler:
  [`reports/VALENCIA_GERCEK_KOSU.md`](reports/VALENCIA_GERCEK_KOSU.md); yeniden üretmek için
  `docs/GERCEK_VERI_KOSUSU.md`.

## Hızlı başlangıç (tüm proje)

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -e '.[all]'        # veya sabit sürümler: -r requirements.txt -e .
# Bağımlılıkların tek kaynağı pyproject.toml; requirements.txt yalnız kilit (sabit sürüm) dosyasıdır.
source .venv/bin/activate

pytest -q                                                    # tüm testler, offline
RESILIENCE_DATA_MODE=fixture streamlit run app.py           # ağsız SYNTHETIC demo (tiny_city + grid şehir)
python -m http.server -d web 8000                           # statik site (SYNTHETIC export hazır)

# SYNTHETIC grid şehirde uçtan uca zincir (≈15 sn)
python scripts/make_grid_city.py                             # fixture'ı yeniden üret (deterministik)
python scripts/city_readiness.py --city configs/grid_city.yaml
python scripts/run_scenarios.py  --city configs/grid_city.yaml --no-timesfm
python scripts/export_web.py     --city configs/grid_city.yaml --out web/public/data

# Gerçek veri (internet gerekir): docs/GERCEK_VERI_KOSUSU.md
python scripts/fetch_data.py --city configs/valencia_south.yaml
python scripts/build_city.py --city configs/valencia_south.yaml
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
