# Manisa gerçek veri koşusu — 19 Aralık 2026

Makine: Intel Core i7-1165G7, 14 GB RAM, Linux, Python 3.12. Komutlar: `docs/GERCEK_VERI_KOSUSU.md` §3
(`--no-timesfm`). Çalışma alanı `[27.33, 38.57, 27.52, 38.67]` (Şehzadeler + Yunusemre çevresi, idari sınır değil) + 3 km buffer.

Girdiler:
- **Otomatik:** WorldPop Türkiye 2025 100 m (MODEL_ESTIMATE, 77 MB, URL doğrulandı), OSM araç/yürüme ağı ve tesisler
  (OBSERVED, 2026-12-19 anlık görüntüsü), Open-Meteo ERA5 aylık yağış.
- **Ekip veri toplaması** (`reports/manisa_center/veri_kaynaklari.md`): USGS deprem kataloğu (2000–2026, merkeze 100 km,
  M≥2,5, 1 329 olay), 3 deprem senaryosu (öneri), 6 su dağıtım noktası adayı, 4 klimalı kamusal alan, 6 hastane
  (doğrulama için), 3 kritik köprü (referans), yerel kanıt, AFAD TDTH PGA 0,475 g ve MTA diri fay ekran görüntüleri.

## Süreler
| Adım | Süre |
|---|---|
| fetch_data (WorldPop + OSM indirme) | 414 sn |
| build_city | 8 sn |
| city_readiness | 1 sn |
| run_scenarios (deprem 3 senaryo × 10 tekrar 45 sn, ısı 4 sn, kuraklık 5 sn) | 56 sn |
| export_web | 1 sn |

## Paket
Core nüfus **353 823** (WorldPop 2025 model tahmini). Araç ağına bağlanan 351 292; snap limiti dışında 2 531.
OSM'de 10 "hastane" kaydı: ekibin 6 hastanesinin **hepsi OSM'de var** (en fazla 129 m fark); kalan kayıtlar Hafsa Sultan
kampüsünün ek binaları (aynı yol düğümüne bağlanır) ve 1 semt polikliniği (`amenity=hospital` etiketli, acil servisi olan bir
hastane değildir; erişim sonuçlarını hafifçe iyimser yapabilir). Bu yüzden resmî tesis dosyasına hastane eklenmedi.

## Hazırlık durumu
city READY · earthquake READY · heat DEGRADED (hücre bazlı ısı verisi yok) · drought DEGRADED (ERA5 yağışı var, baraj
yok) · flood MISSING (Gediz taşkın planının GIS katmanı açık değil) · greening MISSING.

## Deprem ("olursa", 10 Monte Carlo tekrarı, 30 dk araç eşiği · D1 güncel)
| Senaryo | Önce | Deprem sonrası (ort.) | Greedy, bütçe 5 | Bütçe 10 | Rastgele / en ucuz (bütçe 10, SHA-256 tie-break) |
|---|---|---|---|---|---|
| M5,4 Akhisar 2020 tekrarı (~45 km) | 350 553 | 350 551 | 0 | 0 | 0 / 0 |
| M6,5 Manisa Fayı (merkez, varsayılan) | 350 553 | 345 241 (−5 312) | +670 | +1 590 | +269 / +298 |
| M6,8 Gediz doğu | 350 553 | 346 857 (−3 696) | +866 | +1 257 | +285 / +90 |

İlk adımlar: Manisa–Balıkesir/Bursa yolu (köprü/geçit grubu, 5 birim) ve Dumlupınar Caddesi onarımı.

**Önemli sınır:** Model yalnız **yol ve köprü kapanmalarını** canlandırır; hastane binalarının hasarı, bina yıkımı ve
can kaybı modellenmez. Bu yüzden merkezdeki M6,5 senaryosunda bile erişim kaybı ~%1,5'te kalır. GMPE ve
kırılganlık katsayıları gösterim amaçlıdır, kalibre değildir. Sonuç "hasar tahmini" değil, senaryolar arası **onarım
önceliği karşılaştırmasıdır**.

## Sıcak hava (bütçe 5, 10 dk yürüme)
4 klimalı kamusal alan (2 AVM, İl Halk Kütüphanesi, Kültür Merkezi; **resmî serinleme merkezi değil, varsayım**) ile mevcut
erişim 65 652 kişi → 5 yeni nokta ile 82 112 (greedy +16 460; rastgele ort. +12 074; en ucuz +8 504). İlk adım: Manisa
Büyükşehir Belediyesi binası.

## Kuraklık ve su (bütçe 5, 10 dk yürüme)
- Manisa merkez içme suyu **yeraltı kuyularından** sağlanıyor (MASKİ); kuyu seviyesi serisi açık değil. Ekibin gönderdiği
  baraj serisi İzmir'e su veren **Gördes Barajı**'na ait ve yalnız 2 yıl / 13 ölçüm: su planına **girmedi**, referans olarak
  `reports/manisa_center/gordes_baraj_doluluk_referans.csv`'de (2025'te %0'a düşüşü bölgesel kuraklık kanıtıdır).
- Yağış: Open-Meteo ERA5; SPI-3 son ay (2026-11) "normal veya nemli"; alarm zamanı hesaplanamadı (`missing_evidence`).
- Su dağıtım noktası planı (6 ekip adayı + OSM okul/toplum merkezi adayları, varsayımsal): greedy 109 543 kişi kapsama
  (rastgele ort. 78 211, en ucuz 51 792; 15 dk bütçe 5'te 168 404). İlk adım: Ulupark (`mns_wp01`, haritada çözüldü).

## Eksik / sonraki
- `su_kaynaklari.csv` zip'te yanlış içerikle geldi (su noktalarının kopyası); doğru dosya istenecek.
- TimesFM çalıştırılmadı (ayrı makinede yapılacak).
- Sel: Gediz Havzası taşkın haritası GIS olarak bulunamadı → MISSING.
- ~~Web sitesinde deprem sekmesi varsayılan olarak etkisiz Akhisar senaryosunu açıyor~~ → P0'da `default_case: manisa_m65_manisa_fayi` ile düzeltildi.
