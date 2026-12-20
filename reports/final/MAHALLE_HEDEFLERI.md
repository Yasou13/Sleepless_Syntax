# Mahalle eşleştirmesi ve hedef kıyası (E07, E08)

Sentetik eğitim şehri. Tam arama; aynı aday, maliyet, bütçe ve eşik. Erişen tahmini nüfus, kurtarılan kişi değildir.

Ana vaka `atlasova_a1_sel_cok_kotu`, bütçe 6 birim, eşik 10 dk, 434 aday kümesi tarandı.

## E07 · Mahalle toplamları (erişen / nüfus)

| Mahalle | Normal | Sel sonrası | Plan: Nüfus | Plan: En az hizmet alan mahalle | Plan: Çoklu senaryo dayanıklılığı |
|---|---:|---:|---:|---:|---:|
| Eski Merkez | 7.545 / 7.545 | 7.545 / 7.545 | 7.545 / 7.545 | 7.545 / 7.545 | 7.545 / 7.545 |
| Kuzey Sırtı | 2.277 / 2.277 | 2.277 / 2.277 | 2.277 / 2.277 | 2.277 / 2.277 | 2.277 / 2.277 |
| Mahalle dışı | 0 / 30 | 0 / 30 | 0 / 30 | 0 / 30 | 0 / 30 |
| Nehir Ovası | 16.410 / 16.410 | 0 / 16.410 | 10.039 / 16.410 | 6.371 / 16.410 | 10.039 / 16.410 |
| Sulama Havzası | 2.008 / 2.008 | 0 / 2.008 | 0 / 2.008 | 2.008 / 2.008 | 0 / 2.008 |
| Yeni Yaka | 5.182 / 5.182 | 5.182 / 5.182 | 5.182 / 5.182 | 5.182 / 5.182 | 5.182 / 5.182 |

Her durumda mahalle toplamları ve mahalle dışı nüfus şehir toplamına eşittir (test: `test_e07_district_sums_match_city_totals`). Ağa eşlenmeyen nüfus: normal 30, disrupted 30, after_population 30, after_least_served 30, after_robust 30.

## E08 · Hedefler

| Hedef | Seçilen | Harcanan | Ana vakada erişen | En kötü vakada erişen | En zayıf mahalle payı |
|---|---|---:|---:|---:|---:|
| Nüfus | ATL-S001, ATL-S002 | 4 | 25.043 | 25.043 | %0,0 |
| En az hizmet alan mahalle | ATL-S003 | 3 | 23.383 | 23.383 | %38,8 |
| Çoklu senaryo dayanıklılığı | ATL-S001, ATL-S002 | 4 | 25.043 | 25.043 | %0,0 |

## Hedef değişince kazanan ve kaybeden mahalleler (nüfus hedefine göre, ana vaka)

- **En az hizmet alan mahalle:** kazanan Sulama Havzası +2.008; kaybeden Nehir Ovası −3.668.
- **Çoklu senaryo dayanıklılığı:** kazanan yok; kaybeden yok.

Gerçek şehirlerde mahalle sınırı verisi (E07) ve aynı hesap gerekir; bu rapor yalnız Atlasova içindir.
