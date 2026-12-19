# Yöntem Başarısı Raporu (Model İçi Kıyas)

> **Önemli not:** Model içi kıyas: aynı varsayımlar altında yöntemler arası fark. Gerçek olayla dış doğrulama değildir.
> Üretim zamanı: `2026-12-19T22:56:57+00:00` · Kaynak: `web/public/data/*/scenarios/*/*/plans.json` ve tahmin sınamaları.

## 1. Optimizasyon Yöntemleri (Şehir × Tehlike, Bütçe > 0)

Gerçek şehir senaryosu: **138** satır; greedy iki alternatifi kesin geçiyor **114** satırda, kalan 24 satırda en az bir eşitlik var. Sentetik: **140** satır; kesin üstünlük **101**. İki grup toplanmaz.

| Şehir | Tür | Tehlike | Satır | Amaç | Greedy ≥ Rastgele | Greedy ≥ En ucuz | İkisinden de iyi | Rastgeleye medyan kat | Kayıp geri kazanımı (medyan) | Tam arama (satır · maks fark) | Zaman aşımı |
|---|---|---|---:|---|---:|---:|---:|---:|---:|---|---:|
| Atlasova prototipi · sentetik | `SYNTHETIC` | Kuraklık / su | 10 | Ağırlıklı öncelik | 10/10 | 10/10 | 10/10 | 1,42× | — | 10 · %0,0 | 0 |
| Atlasova prototipi · sentetik | `SYNTHETIC` | Deprem | 15 | Erişen nüfus | 15/15 | 15/15 | 10/15 | 7,27× | %40,6 | 5 · %0,0 | 0 |
| Atlasova prototipi · sentetik | `SYNTHETIC` | Sel | 45 | Erişen nüfus | 45/45 | 45/45 | 18/45 | 2,73× | %54,5 | 45 · %0,0 | 0 |
| Atlasova prototipi · sentetik | `SYNTHETIC` | Ağaçlandırma / gölgelik | 10 | Ağırlıklı öncelik | 10/10 | 10/10 | 9/10 | 1,21× | — | 10 · %0,0 | 0 |
| Atlasova prototipi · sentetik | `SYNTHETIC` | Sıcak hava | 10 | Ağırlıklı öncelik | 10/10 | 10/10 | 10/10 | 1,31× | — | 10 · %0,0 | 0 |
| Barcelona · Ciutat Vella | `SCENARIO` | Sıcak hava | 18 | Ağırlıklı öncelik | 18/18 | 18/18 | 18/18 | 6,21× | — | — | 0 |
| İstanbul · Kadıköy–Üsküdar | `SCENARIO` | Kuraklık / su | 8 | Erişen nüfus | 8/8 | 8/8 | 8/8 | 1,30× | — | — | 0 |
| İstanbul · Kadıköy–Üsküdar | `SCENARIO` | Deprem | 12 | Erişen nüfus | 12/12 | 12/12 | 12/12 | 3,35× | %5,7 | — | 0 |
| İstanbul · Kadıköy–Üsküdar | `SCENARIO` | Sıcak hava | 8 | Erişen nüfus | 8/8 | 8/8 | 8/8 | 1,28× | — | — | 0 |
| Manisa Merkez | `SCENARIO` | Kuraklık / su | 8 | Erişen nüfus | 8/8 | 8/8 | 8/8 | 1,39× | — | — | 0 |
| Manisa Merkez | `SCENARIO` | Deprem | 12 | Erişen nüfus | 12/12 | 12/12 | 8/12 | 7,05× | %5,6 | 4 · %0,0 | 0 |
| Manisa Merkez | `SCENARIO` | Sıcak hava | 8 | Erişen nüfus | 8/8 | 8/8 | 6/8 | 1,70× | — | 8 · %0,0 | 0 |
| Sentetik Grid Şehir (SYNTHETIC) | `SYNTHETIC` | Kuraklık / su | 8 | Ağırlıklı öncelik | 8/8 | 8/8 | 8/8 | 1,41× | — | — | 0 |
| Sentetik Grid Şehir (SYNTHETIC) | `SYNTHETIC` | Deprem | 8 | Erişen nüfus | 8/8 | 8/8 | 8/8 | 5,25× | %12,8 | — | 0 |
| Sentetik Grid Şehir (SYNTHETIC) | `SYNTHETIC` | Sel | 12 | Erişen nüfus | 12/12 | 12/12 | 12/12 | 2,20× | %31,2 | — | 0 |
| Sentetik Grid Şehir (SYNTHETIC) | `SYNTHETIC` | Ağaçlandırma / gölgelik | 8 | Ağırlıklı öncelik | 8/8 | 8/8 | 7/8 | 1,84× | — | 8 · %1,3 | 0 |
| Sentetik Grid Şehir (SYNTHETIC) | `SYNTHETIC` | Sıcak hava | 8 | Ağırlıklı öncelik | 8/8 | 8/8 | 8/8 | 2,00× | — | 8 · %5,2 | 0 |
| tiny_city (SYNTHETIC fixture) | `SYNTHETIC` | Sel | 3 | Erişen nüfus | 3/3 | 3/3 | 0/3 | 1,67× | %100,0 | 3 · %0,0 | 0 |
| tiny_city (SYNTHETIC fixture) | `SYNTHETIC` | Sıcak hava | 3 | Erişen nüfus | 3/3 | 3/3 | 1/3 | 1,00× | — | 3 · %0,0 | 0 |
| València güneyi (Paiporta · Benetússer) | `SCENARIO` | Kuraklık / su | 8 | Erişen nüfus | 8/8 | 8/8 | 8/8 | 1,47× | — | — | 0 |
| València güneyi (Paiporta · Benetússer) | `SCENARIO` | Sel | 48 | Erişen nüfus | 48/48 | 48/48 | 30/48 | 4,68× | %100,0 | 36 · %0,0 | 0 |
| València güneyi (Paiporta · Benetússer) | `SCENARIO` | Sıcak hava | 8 | Erişen nüfus | 8/8 | 8/8 | 8/8 | 1,42× | — | — | 0 |

## 2. Tahmin Sınaması (Kayan Başlangıç · Geçmişte Tahmin)

TimesFM satırı yalnızca gerçek koşu yapılmışsa (`timesfm_ran: true`) yer alır; bu raporda TimesFM çalıştırılmadığı için yalnız baseline modelleri listelenir.

| Şehir | Seri | Tür | En iyi baseline | MAE | sMAPE | Alarm yakalama | Yanlış alarm | Başlangıç sayısı |
|---|---|---|---|---:|---:|---:|---:|---:|
| Cape Town | Cape Town · Big-6 baraj (36 ay) | `OBSERVED` | `persistence_seasonal` | 4,65 | %5,5 | — | — | 34 |
| Cape Town | Cape Town · Big-6 baraj (108 ay · 2017–2018 krizi) | `OBSERVED` | `persistence_seasonal` | 4,87 | %8,8 | %76,2 | %15,8 | 106 |
| València güneyi | Aylık yağış (mm) | `MODEL_ESTIMATE` | `climatology` | 32,46 | %79,1 | — | — | 34 |
| Manisa Merkez | Aylık yağış (mm) | `MODEL_ESTIMATE` | `climatology` | 29,54 | %72,7 | — | — | 34 |
| İstanbul · Kadıköy–Üsküdar | Aylık yağış (mm) | `MODEL_ESTIMATE` | `climatology` | 28,29 | %58,7 | — | — | 34 |
| Atlasova prototipi · sentetik | Baraj doluluğu (%) | `SYNTHETIC` | `persistence_seasonal` | 1,93 | %3,9 | — | — | 34 |
| Atlasova prototipi · sentetik | Aylık yağış (mm) | `SYNTHETIC` | `persistence_seasonal` | 15,29 | %56,8 | — | — | 34 |

## 3. Yorum ve Sınırlar

- Model içi kıyas: aynı varsayımlar altında yöntemler arası fark. Gerçek olayla dış doğrulama değildir.
- Ad-nötr eşitlik bozma (`sha256(id)`) ile aday kimliği isimlendirmesi `en ucuz önce` ve `greedy` sıralamasına sızmaz.
- Ağırlıklı kapsama modüllerinde (`heat`, `drought`, `greening`) yöntemler optimize ettikleri ağırlıklı öncelik birimi (`weighted_gain_accessible_pop_est`) üzerinden kıyaslanır; ham nüfus sayısı ayrıca raporlanır.
- Greedy optimum garantisi vermez; tam arama yalnız kısa liste ≤ 12 aday olduğunda çalışır.
