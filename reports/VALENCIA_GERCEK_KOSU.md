# València gerçek veri koşusu — 20 Aralık 2026

Bu belge önceki Linux koşusunun ölçümlerini kaydeder. Güncel çalışma alanında yeniden kurulan şehir paketi,
readiness ve web çıktısının esas alınacak ölçümleri `reports/FINAL_REPORT.md` §9 altında yer alır.

Makine: Intel Core i7-1165G7, 14 GB RAM, Linux, Python 3.12. Kod: `main` @ `28d6c83` + bu branch'teki düzeltmeler.
Komutlar: `docs/GERCEK_VERI_KOSUSU.md` §2 (`--no-timesfm`). Veri türleri: nüfus MODEL_ESTIMATE (WorldPop 2025),
yol/tesis OBSERVED (OSM, 2026-12-18 anlık görüntüsü), sel alanı OBSERVED (CEMS EMSR773 AOI03 GRA v2, 2024 olayı),
yol etkileri ve planlar SCENARIO. Retrospektif senaryodur; 2024'teki gerçek erişim kaybının ölçümü değildir.

## Süreler (ölçülen)
| Adım | Süre | En yüksek bellek |
|---|---|---|
| fetch_data (önbellekten) | 2 sn | 0,2 GB |
| build_city | 85 sn | 2,2 GB |
| city_readiness | 2 sn | 0,5 GB |
| run_scenarios (sel 35 sn, ısı 22 sn, kuraklık 17 sn) | 76 sn | 0,5 GB |
| export_web | 2 sn | 0,5 GB |

## Hazırlık durumu
city READY · flood READY · heat DEGRADED (hücre bazlı ısı verisi yok, üniform ağırlık) · drought DEGRADED
(Open-Meteo ERA5 yağışı alındı, baraj serisi yok → yalnız SPI) · earthquake MISSING (senaryo dosyası yok) ·
greening MISSING (LST/NDVI yok).

## Sel (medium senaryo, 30 dk araç eşiği)
| | Hastaneye 30 dk'da erişen tahmini nüfus |
|---|---|
| Sel öncesi | 704 651 |
| Sel sonrası | 622 459 (kayıp 82 192) |
| Plan sonrası, bütçe 5 (4 birim kullanıldı) | 660 006 |

| Yöntem (bütçe 5) | Senaryoda ek erişim kazanan tahmini nüfus |
|---|---|
| **Greedy** | **37 547** |
| Rastgele (10 seed ortalaması) | 6 643 |
| En ucuz önce | 0 |
| Önceki sürüm (kenar sayısı kuralı, 10 sn) | 73 |

Yol haritası (bütçe 5): 1) Avinguda del País Valencià onarımı +16 342 · 2) Avinguda del Doctor Gómez Ferrer
onarımı +20 894 (kümülatif 37 236) · 3) bir yol segment grubu +311. Bütçe 10'da greedy 38 449, en ucuz önce
37 236. Su basan hastane yok. Uyarılar: ortak kısa aday listesi; tam arama aday > 12 olduğu için atlandı;
hastane kapasitesi bilinmiyor; açıklık varsayımı.

## Sıcak hava (bütçe 5, yürüme)
Mevcut serinleme merkezleriyle erişen: 0 (katalogdaki kayıtların açıklık durumu `unknown`, erişimde
aktif sayılmıyor). 5 aday merkez ile greedy 140 939 kişi (rastgele ort. 106 048, en ucuz 101 237).
DEGRADED: ağırlıklar üniform.

## Kuraklık ve su (bütçe 5)
SPI-3 son ay (2026-11): normal veya nemli. Baraj verisi yok. Alarm seviyesi tahmin ufkunda görülmüyor.
Su dağıtım noktası planı (OSM adayları, varsayımsal): greedy 137 184 kişi kapsama (rastgele ort. 97 109,
en ucuz 108 173).

## Bu koşuda düzeltilenler
- `web/style.css`: `.map svg` kuralı Leaflet'in kendi SVG'lerine de uygulanıyordu (atıf bayrağı dev boyutta,
  sel çizgi katmanı bozuk çiziliyordu). Kural yalnız altlıksız yedek çizime (`.map > svg`) daraltıldı.
- `configs/valencia_south.yaml`: şehir seçicide görünen ad eklendi.

## Açık
- TimesFM bu koşuda çalıştırılmadı (`--no-timesfm`).
- Deprem senaryosu ve ısı adası verisi València için yok.
- Mevcut serinleme merkezi açıklık durumu doğrulanırsa ısı "önce" değeri anlamlı hale gelir.
