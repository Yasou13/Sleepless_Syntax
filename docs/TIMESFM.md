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
| 3.0 ağırlık lisansı | `timesfm-non-commercial-license-v1.0`: **ticari olmayan, üretim dışı kullanım**. Hackathon prototipi için uygun; ticari kullanım için 2.5 ağırlıkları (Apache-2.0) seçilmeli. |
| Çıktı | medyan tahmin + 9 desil (0.1 … 0.9) |
| API (paket README'si) | `from timesfm3 import TimesFM3Evaluator, ModelConfig` → `predict_batch([seri], horizon=h, return_quantiles=True, use_symmetric_averaging=False)` |

> **Bu bulut ortamında TimesFM çalıştırılmadı.** Hugging Face erişimi proxy tarafından engellendi
> (403, `logs/access_check_2026-12-19.json`), ağırlıklar inemedi; paket de kurulmadı. Kod adaptörü
> yazıldı ve aynı arayüzlü bir **mock** ile test edildi. Tüm SYNTHETIC çıktılar baseline modellerle
> üretildi ve "TimesFM bu ortamda çalıştırılmadı" diye etiketlendi. CPU'da çalışma (`device="cpu"`)
> README'de örneklenmiyor (örnek `cuda`); ilk koşuda doğrulayın.

## Kurulum (ekip makinesinde)
```bash
source .venv/bin/activate
uv pip install --python .venv/bin/python 'timesfm[torch]'     # veya: pip install 'timesfm[torch]'
python -c "from timesfm3 import TimesFM3Evaluator, ModelConfig; print('timesfm3 OK')"
# İlk çağrıda checkpoint Hugging Face'ten iner (internet gerekir). Gerekirse: huggingface-cli login
```
Kurulum veya indirme başarısız olursa kod durmaz: `TimesFMForecaster` net bir `TimesFMUnavailable`
hatası verir, çıktılar baseline ile üretilir ve etiketlenir.

2.5 ağırlıklarını (Apache-2.0) kullanmak isterseniz `resilience/forecast/__init__.py` içindeki
`TimesFMForecaster(checkpoint=...)` çağrısına 2.5 checkpoint'ini verin; 2.5'in Python API'si farklıdır
(`timesfm` modülü), adaptörün `_load` kısmının uyarlanması gerekir. Bu yol test edilmedi.

## Kodda nerede
- `resilience/forecast/__init__.py`
  - `forecast_series(series, horizon, freq="M", quantiles=(0.1, 0.5, 0.9), forecaster=None)` — ortak arayüz,
    çıktı `{"point", "quantiles", "dates", "model", "model_version", "kind": "FORECAST", "timesfm_ran"}`.
  - `TimesFMForecaster`, `ClimatologyForecaster` (ayın uzun dönem ortalaması), `SeasonalNaiveForecaster`
    (geçen yılın aynı ayı), `PersistenceSeasonalForecaster` (son değer + aynı mevsimde geçmiş ortalama
    değişim; baraj gibi kalıcı seriler için).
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
