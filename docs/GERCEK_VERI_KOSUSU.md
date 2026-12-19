# Gerçek veri koşusu (ekip makinesinde)

Bulut ajanı veri sitelerine erişemedi (`logs/access_check_2026-12-19.json`: yalnız PyPI açıktı). Kod,
testler ve web sitesi SYNTHETIC verilerle uçtan uca çalışıyor. Bu belge, **gerçek** çıktıları üretmek
için bu makinede sırayla çalıştırılacak komutlardır. Her adımın sonunda "Kontrol" maddesine bakın;
beklenmeyen sonuçta durun ve "Olası hatalar" tablosuna geçin.

Süreler: SYNTHETIC grid şehirde (576 düğüm) tüm `run_scenarios` ~15 sn sürdü. Gerçek şehir süreleri bu
ortamda **ölçülmedi**; aşağıdaki süreler tahmindir ve ilk koşuda `reports/scenarios/<city>/run_summary.json`
içindeki `seconds` alanlarıyla değiştirilmelidir.

## 0. Ortam
```bash
git clone https://github.com/Yasou13/Sleepless_Syntax.git
cd Sleepless_Syntax
git switch feature/final-app
uv venv --python 3.12 .venv            # uv yoksa: python3.12 -m venv .venv
uv pip install --python .venv/bin/python -e '.[all]'
source .venv/bin/activate
pytest -q                              # beklenen: tüm testler geçer (1 skipped)
```
Kontrol: `pytest -q -o addopts=""` son satırı `… passed, 1 skipped`.

## 1. Erişim kontrolü (30 sn)
```bash
for u in https://data.worldpop.org/ https://overpass-api.de/api/status \
         https://rapidmapping.emergency.copernicus.eu/ https://archive-api.open-meteo.com/v1/archive \
         https://huggingface.co/ https://download.geofabrik.de/ ; do
  printf '%s %s\n' "$(curl -s -o /dev/null -w '%{http_code}' --max-time 20 "$u")" "$u"; done
```
Kontrol: 200/3xx/4xx (sunucu yanıt veriyor) beklenir; `000` erişim yok demektir.

## 2. València (sel + sıcak hava + kuraklık)
```bash
python scripts/fetch_data.py  --city configs/valencia_south.yaml          # ~210 MB indirme
python scripts/build_city.py  --city configs/valencia_south.yaml          # paket + CEMS sel senaryoları
python scripts/city_readiness.py --city configs/valencia_south.yaml
python scripts/run_scenarios.py  --city configs/valencia_south.yaml --no-timesfm   # tahmini 10–30 dk
python scripts/export_web.py     --city configs/valencia_south.yaml --out web/public/data
```
Kontrol noktaları (önceki doğrulanmış koşudan, `reports/member1/evidence.md`):
- `reports/member1/qc_report.md`: core nüfus **712 273** (WorldPop 2025), drive **19 058 düğüm / 36 360 edge**,
  walk **78 922 / 240 914**, **32 hastane**, **183 serinleme adayı**. Fark varsa OSM tarihi farklıdır; not edin.
- `data/processed/valencia_south/hazards/flood/` altında `cems_emsr773_aoi03_gra_v2_{low,medium,high}.json`.
- Readiness beklentisi: city READY, flood READY, heat READY, earthquake **MISSING** (senaryo dosyası yok;
  istenirse `data/inputs/valencia_south/earthquake_scenarios.yaml` eklenir), drought: Open-Meteo ERA5
  erişilirse **DEGRADED** (baraj ve su noktası adayı yok → plan yok), erişilemezse MISSING.
- `web/public/data/valencia_south/scenarios/flood/<medium>/plans.json`: bütçe 5, eşik 30 dk planında
  `after - disrupted` (ek erişim) değeri. Eski kuralla bu değer **+73 kişi** idi (MVP §4); etkiye dayalı aday
  listesi ve yol grubu ile artması beklenir. Greedy ≥ random ortalaması ve ≥ cheapest olmalı; değilse
  plan uyarılarında yazar, rapora aynen geçirin.
- `run_scenarios` yalnız `flood.default_severity` (medium) senaryosunu koşar; hepsi için config'e
  `flood: {all_severities: true}` ekleyin (süre ~3 katı).

## 3. Manisa (deprem + sel durumu + readiness)
Önce `configs/manisa_center.yaml` içindeki **core_bbox** ve **WorldPop URL**'sini kontrol edin (URL València
kalıbından türetildi; https://hub.worldpop.org/ üzerinde "Turkey 2025 constrained 100m R2025A" kaydıyla
karşılaştırın). Deprem senaryoları `data/inputs/manisa_center/earthquake_scenarios.yaml` içinde **örnek
varsayımlardır**; AFAD kataloğu / Türkiye Deprem Tehlike Haritası ile gözden geçirin.
```bash
python scripts/fetch_data.py  --city configs/manisa_center.yaml           # sel kaynağı yok: "skipped" normal
python scripts/build_city.py  --city configs/manisa_center.yaml
python scripts/city_readiness.py --city configs/manisa_center.yaml
python scripts/run_scenarios.py  --city configs/manisa_center.yaml --no-timesfm   # deprem 10 tekrar; tahmini 5–20 dk
python scripts/export_web.py     --city configs/manisa_center.yaml --out web/public/data
```
Kontrol noktaları:
- `reports/manisa_center/qc_report.md`: nüfus, düğüm, hastane sayıları makul mü (Manisa merkez; hastane > 0).
- Readiness: city READY; earthquake READY (OSM köprü etiketi varsa) veya DEGRADED; flood MISSING
  (yerel poligon yok); heat READY/MISSING (OSM aday sayısına göre); drought MISSING/DEGRADED.
- `web/public/data/manisa_center/scenarios/earthquake/manisa_m65_center/plans.json`: `comparisons` içinde
  `status: timeout` varsa `configs/manisa_center.yaml` → `earthquake.time_budget_s` artırın ve tekrar koşun.

## 4. Kuraklık/su verisi (varsa)
`docs/VERI_GIRISI.md`'ye göre `data/inputs/<city>/` altına `rainfall_monthly.csv`, `reservoirs.csv`,
`reservoir_levels.csv`, `water_points.geojson` koyun; sonra 2. veya 3. adımdaki `city_readiness`,
`run_scenarios`, `export_web` komutlarını tekrarlayın. Kontrol: drought READY; `forecast.json` içinde
`current_fill_pct` ve `time_to_levels`; `backtest.json` içinde üç baseline satırı.

## 5. TimesFM (opsiyonel, ~2 GB indirme)
```bash
uv pip install --python .venv/bin/python 'timesfm[torch]'
python -c "from timesfm3 import TimesFM3Evaluator, ModelConfig; print('OK')"
python scripts/run_scenarios.py --city configs/<city>.yaml          # --no-timesfm OLMADAN
python scripts/export_web.py    --city configs/<city>.yaml --out web/public/data
```
Kontrol: `reports/scenarios/<city>/drought/drought_water/status.json` → `fill_backtest.rows` içinde
`timesfm` satırı ve `verdict`. TimesFM kazanmadıysa bu metin olduğu gibi raporlanır. Lisans:
TimesFM 3.0 ağırlıkları ticari olmayan kullanım içindir (`docs/TIMESFM.md`).

## 6. Web sitesi ve panel
```bash
python -m http.server -d web 8000        # http://localhost:8000  (şehir seçiciden València / Manisa)
streamlit run app.py                     # analiz paneli; València paketi varsa otomatik kullanır
RESILIENCE_DATA_MODE=fixture streamlit run app.py   # ağsız SYNTHETIC demo
```
Kontrol: her sekmede sayı veya "MISSING + neden" görünür; hiçbir sekmede `undefined`/`NaN` yok; sentetik
şehirlerde mor "SENTETİK GÖSTERİM" bandı var, gerçek şehirlerde yok.

## 7. Sonuçları saklama
- `data/raw`, `data/processed`, `reports/scenarios` git'e girmez. `web/public/data/<city>/` export'ları
  her dosya ≤ 5 MB olacak şekilde üretilir; commit etmek ekip kararıdır (lisans atıfları sitede var).
- `reports/FINAL_REPORT.md` kabul kriterleri tablosundaki "NOT MET (gerçek veri)" satırlarını bu koşunun
  sayılarıyla güncelleyin.

## Olası hatalar
| Belirti | Neden | Çözüm |
|---|---|---|
| `fetch_log.json` içinde `failed`, HTTP 403/000 | ağ/proxy engeli | başka ağ; Overpass yerine `geofabrik_url` PBF (osmium gerekir: `pip install -e '.[pbf]'`) |
| WorldPop 404 (Manisa) | türetilmiş URL yanlış | hub.worldpop.org'dan doğru dosya adını config'e yazın |
| `ContractError: … eksik dosya` | build_city tamamlanmadı | `reports/<city>/qc_report.md` hatasına bakın, build'i tekrarlayın |
| Plan `status: timeout` | arama süresi yetmedi | config `plan_grid.time_budget_s` / `earthquake.time_budget_s` artırın |
| Kuraklık MISSING | yağış yok ve Open-Meteo erişilemedi | `rainfall_monthly.csv` ekleyin |
| `export_web` "> 5 MB" | büyük katman | config'e `web: {population_cell_m: 1000}` ekleyin |
| Site boş, konsolda 404 | export yapılmadı veya site `web/` dışından açıldı | `python -m http.server -d web 8000` |
| Haritada altlık yok | Leaflet CDN'e erişim yok | site basit SVG çizime düşer; internet bağlantısını kontrol edin |
