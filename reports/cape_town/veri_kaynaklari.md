# Cape Town — Baraj Doluluk Verisi ve Kapsam Raporu

- **Erişim tarihi:** 2026-12-19
- **Birincil kaynak:** `https://capewater.co.za/storage-history.json` (City of Cape Town Open Data Portal birleşik arşivi; kaynak servisler: `Dam_Levels_from_2000` ve `ODP_SPLIT_13/FeatureServer/13`)
- **Kullanım koşulları:** https://www.capetown.gov.za/General/Terms-of-use-open-data
- **Ham dosya SHA-256:** `a5b3713860a2409c390377dfdc44c4f33d8f0cfe5c1337718a40b1e4b935cef2` (59.512 bayt, `data/raw/evidence/cape_town_storage.json` — gitignored)
- **Türev CSV'ler:** `data/inputs/cape_town/reservoirs.csv`, `data/inputs/cape_town/reservoir_levels.csv`
- **Veri türü:** `OBSERVED` (temizlenmiş günlük gözlem serisinden ay sonu geçerli okumayla aylık toplulaştırma)
- **Birim:** Birleşik doluluk oranı `%` (0–100); 2008-08-01 öncesi Big-5 kapasite 768.211 ML (768,211 hm³), 2008-08-01 sonrası Big-6 kapasite 898.221 ML (898,221 hm³).
- **Kapsam:** 2000-01-01 – 2026-04-29 (9616 gün: 9598 geçerli gün, 18 eksik gün; aylık seri: 316 ay, eksik takvim ayı: 0).
- **Eksik gün politikası:** Eksik günler doldurulmadı; her ay için o aydaki son geçerli gözlem alındı. Eksik günler: `2000-01-02, 2000-01-05, 2000-01-06, 2000-01-07, 2000-01-08, 2000-01-09, 2000-01-10, 2000-01-11, 2000-01-12, 2000-01-13, 2000-01-14, 2008-08-01, 2026-03-13, 2026-03-21, 2026-03-22, 2026-03-27, 2026-03-31, 2026-04-15`.
- **Tarihsel minimum (2015–2018 kuraklık dönemi):** 2017-05 ayında **%19.50**.
- **Son gözlem:** 2026-04-29 tarihinde **%47.92**.
- **Sınırlar:** Sistem geneli doluluk oranı mahalle bazlı su kesintisi veya şebeke arızası demek değildir.
- **Taşıntı (> %100) kuralı:** Dolu savak taşıntısı nedeniyle > %100 okunan 25 ay (en yüksek ('2013-08', 106.96)) v2 sözleşmesindeki `[0, 100]` aralığı için %100,00 olarak kırpıldı.
