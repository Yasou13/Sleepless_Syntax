# Öngörü ufukları (G01)

Kayan başlangıç, son 36 ay. Her ufuk ayrı puanlanır (1..h ortalaması değil); örnek sayısı ufukla azalır. Model içi geçmiş sınamasıdır, operasyonel uyarı doğrulaması değildir.

## Cape Town · Big-6 baraj doluluğu (%) · OBSERVED

| Model | 1 ay MAE (n) | 3 ay MAE (n) | 6 ay MAE (n) | 12 ay MAE (n) |
|---|---:|---:|---:|---:|
| `climatology` | 11,19 (36) | 10,50 (34) | 9,74 (31) | 9,09 (25) |
| `seasonal_naive` | 10,44 (36) | 10,33 (34) | 9,55 (31) | 7,82 (25) |
| `persistence_seasonal` | 3,24 (36) | 5,52 (34) | 7,43 (31) | 8,32 (25) |
| `holt_winters_damped` | 3,92 (36) | 6,78 (34) | 9,30 (31) | 8,79 (25) |

En iyi yöntem: 1 ay `persistence_seasonal`, 3 ay `persistence_seasonal`, 6 ay `persistence_seasonal`, 12 ay `seasonal_naive`.
`timesfm` bu ortamda çalıştırılamadı: google/timesfm-3.0-pytorch ağırlıkları ticari olmayan lisanslı; açmak için config forecast.timesfm_allow_noncommercial: true (veya RESILIENCE_TIMESFM_ALLOW_NONC

## València · aylık yağış (mm) · ERA5 MODEL_ESTIMATE

| Model | 1 ay MAE (n) | 3 ay MAE (n) | 6 ay MAE (n) | 12 ay MAE (n) |
|---|---:|---:|---:|---:|
| `climatology` | 33,36 (36) | 34,14 (34) | 35,12 (31) | 35,17 (25) |
| `seasonal_naive` | 40,38 (36) | 41,29 (34) | 43,37 (31) | 41,63 (25) |
| `persistence_seasonal` | 48,99 (36) | 48,89 (34) | 56,37 (31) | 42,23 (25) |
| `holt_winters_damped` | 38,48 (36) | 40,56 (34) | 44,05 (31) | 41,22 (25) |

En iyi yöntem: 1 ay `climatology`, 3 ay `climatology`, 6 ay `climatology`, 12 ay `climatology`.
`timesfm` bu ortamda çalıştırılamadı: google/timesfm-3.0-pytorch ağırlıkları ticari olmayan lisanslı; açmak için config forecast.timesfm_allow_noncommercial: true (veya RESILIENCE_TIMESFM_ALLOW_NONC

## Manisa · aylık yağış (mm) · ERA5 MODEL_ESTIMATE

| Model | 1 ay MAE (n) | 3 ay MAE (n) | 6 ay MAE (n) | 12 ay MAE (n) |
|---|---:|---:|---:|---:|
| `climatology` | 28,40 (36) | 29,71 (34) | 28,88 (31) | 31,50 (25) |
| `seasonal_naive` | 42,65 (36) | 42,61 (34) | 42,74 (31) | 45,04 (25) |
| `persistence_seasonal` | 39,84 (36) | 50,05 (34) | 52,48 (31) | 45,53 (25) |
| `holt_winters_damped` | 33,75 (36) | 37,98 (34) | 34,99 (31) | 35,15 (25) |

En iyi yöntem: 1 ay `climatology`, 3 ay `climatology`, 6 ay `climatology`, 12 ay `climatology`.
`timesfm` bu ortamda çalıştırılamadı: google/timesfm-3.0-pytorch ağırlıkları ticari olmayan lisanslı; açmak için config forecast.timesfm_allow_noncommercial: true (veya RESILIENCE_TIMESFM_ALLOW_NONC

