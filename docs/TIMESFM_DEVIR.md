# TimesFM Devir Paketi (Ekip Arkadaşının PC'si için)

Bu belge, **Google TimesFM** tahmin sınamasını ayrı bir makinede (GPU veya yeterli RAM'li CPU) tek komut zinciriyle çalıştırmak, lisans bayraklarını doğru seçmek ve çıkan sonuçları web sitesine güvenle bağlamak için hazırlanmıştır.

> **Kural:** TimesFM sonuçları sitede **yalnız** `timesfm_ran: true` **ve** aynı ufukta (`horizon=3`, `holdout=36` veya `108`) baseline modelleriyle (`climatology`, `seasonal_naive`, `persistence_seasonal`, `holt_winters_damped`) gerçek kıyas çıktısı varsa gösterilir. TimesFM kazanmazsa bu açıkça yazılır; çalışmadıysa satır gizli kalır.

## 1. Hazır girdi dosyaları (repoda commit'li)

| Hedef | Seri dosyası | Ek dosya | Kapsam | Tür |
|---|---|---|---|---|
| **Cape Town baraj doluluğu (asıl hedef)** | `data/inputs/cape_town/reservoir_levels.csv` | `data/inputs/cape_town/reservoirs.csv` | 2000-01 – 2026-04 (316 ay, Big-6 birleşik %) | `OBSERVED` |
| **València aylık yağış** | `data/inputs/valencia_south/rainfall_monthly.csv` | — | 1991-01 – 2026-11 (431 ay, mm/ay, ERA5) | `MODEL_ESTIMATE` |
| **Manisa aylık yağış** | `data/inputs/manisa_center/rainfall_monthly.csv` | — | 1991-01 – 2026-11 (431 ay, mm/ay, ERA5) | `MODEL_ESTIMATE` |

## 2. Lisans ve checkpoint seçimi

İki seçenek vardır (bkz. `docs/TIMESFM.md`):
- **Seçenek A — TimesFM 2.5 (Apache-2.0, ticari kullanıma açık):**
  `--timesfm-checkpoint google/timesfm-2.5-200m-pytorch`
- **Seçenek B — TimesFM 3.0 (ticari olmayan / araştırma-demo amaçlı `timesfm-non-commercial-license-v1.0`):**
  `--allow-noncommercial` (varsayılan checkpoint `google/timesfm-3.0-pytorch`)

Bayrak verilmezse kod 3.0 ağırlıklarını yüklemez ve baseline'lara düşer (`timesfm_ran: false`).

## 3. Tek komut zinciri (ekip arkadaşının PC'si)

```bash
git fetch --all && git switch feature/urun-hackathon && git pull --ff-only
source .venv/bin/activate
uv pip install --python .venv/bin/python 'timesfm[torch]'

# --- Seçenek B (TimesFM 3.0, ticari olmayan demo/hackathon bayrağıyla) ---
# (Apache-2.0 2.5 için '--allow-noncommercial' yerine '--timesfm-checkpoint google/timesfm-2.5-200m-pytorch' yazın)

# 1) Asıl hedef: Cape Town Big-6 baraj doluluğu (36 ay ve 108 ay kuraklık holdout)
python scripts/forecast_series.py \
  --series data/inputs/cape_town/reservoir_levels.csv \
  --reservoirs data/inputs/cape_town/reservoirs.csv \
  --holdout 36 --backtest-horizon 3 --horizon 12 \
  --allow-noncommercial \
  --out reports/cape_town/series_forecast_timesfm.json

python scripts/forecast_series.py \
  --series data/inputs/cape_town/reservoir_levels.csv \
  --reservoirs data/inputs/cape_town/reservoirs.csv \
  --holdout 108 --backtest-horizon 3 --horizon 12 \
  --allow-noncommercial \
  --out reports/cape_town/series_forecast_drought_holdout_timesfm.json

# 2) València ERA5 aylık yağış (431 ay)
python scripts/forecast_series.py \
  --series data/inputs/valencia_south/rainfall_monthly.csv \
  --kind rainfall --holdout 36 --backtest-horizon 3 --horizon 12 \
  --allow-noncommercial \
  --out reports/valencia_south/rain_forecast_timesfm.json

# 3) Manisa ERA5 aylık yağış (431 ay)
python scripts/forecast_series.py \
  --series data/inputs/manisa_center/rainfall_monthly.csv \
  --kind rainfall --holdout 36 --backtest-horizon 3 --horizon 12 \
  --allow-noncommercial \
  --out reports/manisa_center/rain_forecast_timesfm.json
```

## 4. Beklenen çıktılar ve geri gönderilecek dosyalar

Her dosya JSON'dur (`< 100 KB`) ve içinde `"timesfm_ran": true`, `"backtest": {"rows": [...], "best_by_mae": "...", "verdict": "..."}` ile `"forecast"` bulunur:

1. `reports/cape_town/series_forecast_timesfm.json` (zorunlu ana teslim)
2. `reports/cape_town/series_forecast_drought_holdout_timesfm.json` (2017–2018 alarm yakalama kıyası için)
3. `reports/valencia_south/rain_forecast_timesfm.json`
4. `reports/manisa_center/rain_forecast_timesfm.json`

Ekip arkadaşı bu 4 dosyayı (ve kullandığı checkpoint/cihaz bilgisini) aynı branch'e veya ayrı bir devir branch'ine commit'leyip gönderir.

## 5. Siteye bağlama (geri geldikten sonra)

Dosyalar yerlerine konduktan sonra:

```bash
python scripts/build_evidence.py
pytest -q tests/test_evidence.py tests/test_web_site.py
```

`scripts/build_evidence.py` şu kapıyı otomatik kontrol eder:
- `reports/cape_town/series_forecast_timesfm.json` varsa **ve** `timesfm_ran === true` **ve** aynı ufukta en az bir baseline satırı varsa, Cape Town kanıt kartına (`web/public/data/evidence/cape_town.json`) TimesFM satırı ve sınama hükmü eklenir.
- Aksi halde (`timesfm_ran: false` veya dosya yok) TimesFM satırı **gizli kalır** ve kart yalnız doğrulanmış baseline sınamasını gösterir.

València veya Manisa kuraklık sekmesinin kendisinde TimesFM çıktısını göstermek istenirse aynı makinede:

```bash
RESILIENCE_TIMESFM_ALLOW_NONCOMMERCIAL=1 python scripts/run_scenarios.py --city configs/valencia_south.yaml
python scripts/export_web.py --city configs/valencia_south.yaml --out web/public/data
```
çalıştırılıp `web/public/data/` güncellenir.
