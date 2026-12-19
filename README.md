# Sleepless_Syntax — Resilience Atlas

Afet/iklim senaryolarında temel hizmet erişimini analiz eden ve sabit bütçeyle müdahale planlayan karar destek prototipi. Operasyonel acil durum navigasyonu değildir. Amaç ve yol haritası: [`MVP.md`](MVP.md); ajan kuralları: [`AGENTS.md`](AGENTS.md); eski rol dosyaları: `docs/archive/`.

## Hızlı başlangıç (tüm proje)

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -e '.[all]'        # veya sabit sürümler: -r requirements.txt -e .
source .venv/bin/activate

pytest -q                                                    # tüm testler, offline
RESILIENCE_DATA_MODE=fixture streamlit run app.py           # ağsız tiny_city (SYNTHETIC) demo
python scripts/fetch_data.py --city configs/valencia_south.yaml   # gerçek veri (~210 MB, internet)
python scripts/build_city.py --city configs/valencia_south.yaml   # València paketi + sel senaryoları
streamlit run app.py                                        # paket varsa València, yoksa fixture
```

- `RESILIENCE_DATA_MODE`: `auto` (varsayılan; `data/processed/valencia_south/` varsa onu kullanır) veya `fixture`.
- Arayüzde **Sel erişim planı** sekmesi gerçek `plan()` sonucunu gösterir (önce / sel sonrası / plan sonrası, eşit bütçeli yöntem kıyası). Isı planı henüz arayüze bağlı değildir (`unknown`).

## Karar motoru (kişi 3)

```bash
python -m resilience.cli run --fixture --budget 1                                   # SYNTHETIC, beklenen 250 -> 170 -> 250
python -m resilience.cli run --city configs/valencia_south.yaml --hazard flood --budget 5 --seed 42 \
    --scenario data/processed/valencia_south/hazards/flood/cems_emsr773_aoi03_gra_v2_medium.json
python scripts/run_benchmark.py --sizes 50 500 5000 50000 --seed 42
```

```python
from resilience.optimize import plan
result = plan(city, scenario_dict, budget_units=5, threshold_s=1800, method="greedy", seed=42)  # PlanResult v2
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

The free Open-Meteo API is for non-commercial use. The flood tab is connected to the real optimizer; heat access and centre-placement plans are not yet connected in the dashboard and show `unknown`. See `reports/member2/evidence.md` and `reports/member2/assumptions.md`.
