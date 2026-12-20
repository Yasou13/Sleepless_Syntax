# Tahmin ve gerçekleşen (G02)

Model içi geçmiş sınaması: her ay için model yalnız o tarihe kadarki veriyi görür. Değerler yayınlanan tahminler gibi 0 (ve doluluk için 100) ile sınırlanır. Operasyonel uyarı doğrulaması değildir.

Kayan başlangıç, son 36 ay. Bant 10–90% (beklenen kapsama %80). Model her ufukta G01 tablosunun en iyisi.

| Seri | Ufuk | Model | Ay sayısı | Bant içinde | Kapsama |
|---|---:|---|---:|---:|---:|
| Cape Town · Big-6 baraj doluluğu (%) · OBSERVED | 1 ay | `persistence_seasonal` | 36 | 27 | %75,0 |
| Cape Town · Big-6 baraj doluluğu (%) · OBSERVED | 3 ay | `persistence_seasonal` | 34 | 27 | %79,4 |
| València · aylık yağış (mm) · ERA5 MODEL_ESTIMATE | 1 ay | `climatology` | 36 | 25 | %69,4 |
| València · aylık yağış (mm) · ERA5 MODEL_ESTIMATE | 3 ay | `climatology` | 34 | 23 | %67,7 |
| Manisa · aylık yağış (mm) · ERA5 MODEL_ESTIMATE | 1 ay | `climatology` | 36 | 25 | %69,4 |
| Manisa · aylık yağış (mm) · ERA5 MODEL_ESTIMATE | 3 ay | `climatology` | 34 | 23 | %67,7 |

Kapsama %80'in çok altındaysa bant dar (fazla güvenli), çok üstündeyse geniştir. Aylık tarih bazlı değerler `web/public/data/forecast_vs_actual.json` içinde; Öngörü sayfasında çizilir.
