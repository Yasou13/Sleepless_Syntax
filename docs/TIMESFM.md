# Google TimesFM — kuraklık ve su tahmini

## Ne işe yarıyor
TimesFM, Google Research'ün **önceden eğitilmiş** zaman serisi temel modelidir. Kendi verimizle eğitim
gerektirmez; geçmiş seriyi (bağlam) verip ileriye nokta tahmini ve belirsizlik (desil) alırız.
Projede yalnız **yavaş afetlerde** kullanılır: aylık yağış ve baraj doluluğu (%).

Kural: tahmin her zaman basit yöntemlerle **sınanır**. TimesFM kazanmazsa bu açıkça yazılır ve
plan, sınamada en iyi çıkan modelle yapılır.

## Sürüm (19 Aralık 2026'da PyPI'dan doğrulandı)
| | Değer |
|---|---|
| Paket | `timesfm` 3.0.2 (PyPI), Python ≥ 3.10, kod lisansı Apache-2.0 |
| Varsayılan checkpoint | `google/timesfm-3.0-pytorch` (Hugging Face) |
| 3.0 ağırlık lisansı | `timesfm-non-commercial-license-v1.0`: **ticari olmayan, üretim dışı kullanım**. Kod bu ağırlıkları **yalnız açık bayrakla** yükler (aşağıya bakın); ticari kullanım için 2.5 ağırlıkları (Apache-2.0) seçilmeli. |
| Çıktı | medyan tahmin + 9 desil (0.1 … 0.9) |
| API (paket README'si) | `from timesfm3 import TimesFM3Evaluator, ModelConfig` → `predict_batch([seri], horizon=h, return_quantiles=True, use_symmetric_averaging=False)` |

> TimesFM 2.5 checkpoint'i Windows Python 3.12'de CPU ile çalıştırıldı. València ve Manisa için gerçek
> 12 aylık `FORECAST` çıktıları ve rolling-origin backtest JSON'ları üretildi. Bu, GPU yolunu doğrulamaz;
> XReg için upstream kaynak sürümü ve CPU uyumlu bağımlılık seti kullanıldı.

## Kurulum (TimesFM 3.0 tek değişkenli API)
```bash
source .venv/bin/activate
uv pip install --python .venv/bin/python 'timesfm[torch]'     # veya: pip install 'timesfm[torch]'
python -c "from timesfm3 import TimesFM3Evaluator, ModelConfig; print('timesfm3 OK')"
# İlk çağrıda checkpoint Hugging Face'ten iner (internet gerekir). Gerekirse: huggingface-cli login
```
Kurulum veya indirme başarısız olursa kod durmaz: `TimesFMForecaster` net bir `TimesFMUnavailable`
hatası verir, çıktılar baseline ile üretilir ve etiketlenir.

### Lisans bayrağı ve checkpoint seçimi
3.0 ağırlıkları ticari olmayan lisanslı olduğu için kod onları kendiliğinden yüklemez. İki yol var:

```yaml
# configs/<city>.yaml
forecast:
  timesfm_allow_noncommercial: true                 # 3.0 ağırlıkları (ticari olmayan, üretim dışı)
  # ya da Apache-2.0 lisanslı 2.5:
  # timesfm_checkpoint: google/timesfm-2.5-200m-pytorch
```

Aynı ayar ortam değişkeniyle de verilir: `RESILIENCE_TIMESFM_ALLOW_NONCOMMERCIAL=1` veya
`RESILIENCE_TIMESFM_CHECKPOINT=google/timesfm-2.5-200m-pytorch`. Bayrak yoksa 3.0 için net bir
`TimesFMUnavailable` ("ticari olmayan lisanslı…") verilir ve tahmin baseline modellerle yapılır.
2.5 için `timesfm.TimesFM_2p5_200M_torch.from_pretrained(...)` yoluna giden ayrı bir adaptör var; bu
ortamda ağırlık inemediği için **doğrulanmadı**, ilk koşuda kontrol edin.

## Kodda nerede
- `resilience/forecast/__init__.py`
  - `forecast_series(series, horizon, freq="M", quantiles=(0.1, 0.5, 0.9), forecaster=None)` — ortak arayüz,
    çıktı `{"point", "quantiles", "dates", "model", "model_version", "kind": "FORECAST", "timesfm_ran"}`.
  - `TimesFMForecaster`, `ClimatologyForecaster` (ayın uzun dönem ortalaması), `SeasonalNaiveForecaster`
    (geçen yılın aynı ayı), `PersistenceSeasonalForecaster` (son değer + aynı mevsimde geçmiş ortalama
    değişim; baraj gibi kalıcı seriler için), `HoltWintersForecaster` (sönümlü trendli toplamsal
    mevsimsel üstel düzeltme, ETS benzeri; katsayılar küçük bir ızgarada en düşük bir-adım hatasına göre
    seçilir, sönüm 0,9). Hepsi aynı sınamaya girer; en düşük MAE'li model plana gider.
  - `backtest(...)`, `compare_forecasters(...)`: kayan başlangıçlı sınama.
- `resilience/hazards/drought.py::drought_status`: yağış ve doluluk için önce sınama, sonra sınamada en
  düşük MAE'yi veren modelle 12 ay tahmin. Seçilen model çıktıda `model` alanındadır.

## Hangi seriye uygulanıyor
| Seri | Kaynak | Sıklık | Kullanım |
|---|---|---|---|
| Aylık yağış (mm) | `rainfall_monthly.csv` veya Open-Meteo ERA5 (aylık toplama) | M | SPI-3/6 ve yağış tahmini |
| Baraj doluluğu (%) | `reservoirs.csv` + `reservoir_levels.csv`, şehre hizmet eden barajların kapasite ağırlıklı ortalaması | M | Alarm seviyesine kalan süre, su noktası planının son tarihi |

## Sınama tablosu nasıl okunur
- Her başlangıç noktasında model **yalnız geçmişi** görür; son 36 ayın her biri bir başlangıçtır, 3 ay ileri tahmin edilir.
- **MAE**: ortalama mutlak hata (birim: mm veya yüzde puan). Küçük olan iyidir.
- **sMAPE**: simetrik yüzde hata.
- **Alarm yakalama (hit rate)**: gerçekte alarm eşiğinin altına düşülen ayların kaçta kaçı önceden tahmin edildi.
- **Yanlış alarm oranı**: "düşecek" denen ayların kaçta kaçı düşmedi.
- Sınama döneminde hiç alarm olayı yoksa bu iki oran "—" görünür (olay yok, oran hesaplanamaz).

## Sınırlar
- Yağış veya baraj tahmini **su kesintisi değildir**. Litre/kişi ihtiyacı, kesinti tarihi, şebeke arızası hesaplanmaz.
- Alarm seviyeleri (`%50 / %30 / %15`) kullanıcı parametresidir, resmî eşik değildir.
- Kısa seri (< ~3 yıl) sınamayı imkânsız kılar; uzun ve kesintisiz seri gerekir.
- TimesFM'in bu serilerde baseline'ı geçip geçmediği **ancak gerçek veriyle** söylenebilir.

## TimesFM 2.5 + yağış/ET0 kovaryatları (iklim devir paketi)

TimesFM 3.0 için mevcut adapter tek değişkenli `predict_batch` yolundadır. Exogenous covariate API'si
TimesFM 2.5 `forecast_with_covariates()` yolunda kullanılır; bu akış için 2.5 checkpoint seçilir (ağırlık
lisansı Apache-2.0) ve xreg eklentisi gerekir:

Verified Windows CPU setup (Python 3.12; creates an ignored local environment):

```powershell
py -3.12 -m venv .venv-timesfm-windows
.\.venv-timesfm-windows\Scripts\python.exe -m pip install --upgrade pip
.\.venv-timesfm-windows\Scripts\python.exe -m pip install "torch>=2.0.0" --index-url https://download.pytorch.org/whl/cpu
.\.venv-timesfm-windows\Scripts\python.exe -m pip install -e ".[timesfm]"
$env:HF_HOME = (Join-Path (Get-Location) ".venv-timesfm-windows\hf-cache")
.\.venv-timesfm-windows\Scripts\python.exe scripts\fetch_climate_bundles.py --start 2009-01-01 --end 2026-12-19 --with-timesfm --reuse-existing
```

Use the pinned upstream source commit because its `xreg` extra installs CPU JAX; the PyPI extra resolved to a CUDA JAX plugin that has no Windows wheel in the earlier attempt. First model use downloads the Apache-2.0 TimesFM 2.5 weights from Hugging Face. No HF token is needed for the public checkpoint. A successful run writes `readiness=READY` and `timesfm_ran=true`; `readiness=MISSING` remains baseline-only and must not be presented as a TimesFM result.

Tek komut ERA5 ve GloFAS paketlerini indirir, her ay için GloFAS günlük debi ortalamasını ERA5 aylık yağış
toplamı ve FAO referans ET0 toplamıyla hizalar, tam ay olmayan uç ayları atar; univariate TimesFM ve
TimesFM+xreg'i aynı kayan başlangıçlı sınamada kıyaslar ve 12 aylık xreg tahminini statik site JSON'una
yazar. Rolling-origin sınamasında gelecek yağış/ET0, her başlangıç noktasına kadar olan seriden takvim ayı
ortalamasıyla kurulur; ileri tarihli gerçekleşen kovaryat sızıntısı yapılmaz. Final 12 aylık dönemde de bu
aynı ay ortalaması **SCENARIO** girdisidir, hava tahmini değildir. Negatif debi tahminleri ve kantilleri
fiziksel alt sınır 0 m³/s'ye kesilir.

Çıktılar: `web/public/data/climate_packs/{valencia,manisa}_timesfm_covariate_handoff.json` ve
`logs/climate_packs_status.json`. `readiness=MISSING` ve `model_status` görünürse gerçek TimesFM modeli
çalışmamıştır; aynı JSON yalnız hizalanmış eğitim girdisi ve baseline sınamalarını içerebilir. Tam model
sonucu için `readiness=READY` ve `timesfm_ran=true` şarttır. Flow hedefi GloFAS model tahminidir; bu,
nehir ölçüm istasyonu, Valencia şehir su temini veya su kesintisi tahmini yerine geçmez.
