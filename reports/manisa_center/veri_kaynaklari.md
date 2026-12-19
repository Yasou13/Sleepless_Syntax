# Manisa Merkez — Veri Kaynakları ve Durum Özeti

Erişim Tarihi: 2026-12-19  
Çalışma Alanı: Manisa merkez (Şehzadeler + Yunusemre; lon: 27.33–27.52, lat: 38.57–38.67, WGS84)  
Format: Tüm CSV dosyaları UTF-8, virgülle ayrılmış ve `lon, lat` sırasındadır. Kişisel veri ve tahmini/uydurma sayı içermez.

---

## hastaneler.csv (P0)
- Kaynak: T.C. Sağlık Bakanlığı / Manisa İl Sağlık Müdürlüğü, hastanelerin resmî sayfaları ve Google Maps (koordinat doğrulama).
- Dönem: 2026 güncel.
- Not: Manisa merkez (Şehzadeler ve Yunusemre) hastanelerinin ana/acil giriş koordinatları `lon, lat` sırasıyla doğrulandı.
- Bulunamayan: Bazı özel/ek hastanelerin güncel yatak sayıları doğrulanamadığı için boş bırakıldı.

## kopruler.csv (P0)
- Kaynak: Google Maps uydu ve sokak görünümü doğrulaması.
- Dönem: 2026 güncel.
- Not: Yaya üst geçitleri elendi; yalnızca ambulans ve araç trafiğini etkileyen 3 ana geçiş noktası (doğu, batı, kuzey arterleri) eklendi.
- Bulunamayan: Yapım yılı ve yapısal durum raporları (KGM/belediye açık verisinde bulunamadı).

## deprem_referans.md & deprem_senaryolari.csv & earthquake_catalog.csv (P0)
- Kaynak: USGS Earthquake Hazards Program API (`earthquake_catalog.csv`), Boğaziçi Üniversitesi KOERİ (22 Ocak 2020 Akhisar-Manisa depremi raporu), AFAD Manisa İRAP, AFAD TDTH (https://tdth.afad.gov.tr), MTA Türkiye Yer Bilimleri Harita Görüntüleyici (https://yerbilimleri.mta.gov.tr/).
- Dönem: 2000-01-01 – 2026-12-19 (USGS katalog filtresi: merkez 38.614, 27.430; yarıçap 100 km; Mw >= 2.5).
- Not: Deprem tahmini yapılmamaktadır; `deprem_senaryolari.csv` içindeki 3 senaryo tarihsel ve tektonik referanslara dayalı "öneri" olarak işaretlendi.
- Ekler: `ekler/afad_tdth_pga.png` (DD-2 / 475 yıl PGA = `0.475 g`) ve `ekler/mta_diri_fay_manisa.png` (Dirifay 2026 katmanı) eklendi.

## yerel_kanit.md (P0)
- Kaynak: AFAD İRAP, KOERİ, MASKİ, DSİ / Gediz Havzası kuraklık ve Yunusemre su baskını kayıtları.
- Dönem: 2020–2026.
- Not: Resmî kurum raporları ve basın/haber kayıtları ayrı etiketlendi.

---

## su_kaynaklari.csv (P1)
- Kaynak: MASKİ (https://www.manisasu.gov.tr), İZSU Baraj Su Durumu (https://www.izsu.gov.tr/bilgi-merkezi/barajlar/su-durumu), DSİ 2. Bölge Müdürlüğü.
- Dönem: 2026 güncel.
- Not: Manisa merkezin içme suyu esas olarak MASKİ yeraltı suyu kuyu sahalarından sağlanmaktadır (`serves_city=true`). Gördes Barajı (`mns_r02`, aktif kapasite 437.88 hm³) İzmir'e (İZSU) içme suyu sağlamakta, Demirköprü Barajı (`mns_r03`) ise sulama/enerji amaçlı kullanılmaktadır (`serves_city=false`).
- Bulunamayan: Kuyu sahalarının noktasal koordinatları, günlük üretim kapasiteleri ve `share_pct` (şehrin suyundaki payı) kamuya açık kesin veri olarak bulunamadığı için boş bırakıldı.

## baraj_doluluk.csv (P1)
- Kaynak: İZSU resmî baraj doluluk tabloları (https://www.izsu.gov.tr/bilgi-merkezi/barajlar/su-durumu).
- Dönem: 2025-01-15 – 2026-12-19 (13 gözlem; 2025–2026 iki aylık seriler + 19 Aralık 2026 güncel değeri).
- Not: Veri `mns_r02` (Gördes Barajı) içindir. İZSU tablolarındaki m³ hacim değerleri plandaki şablona uygun olarak `hm³` (milyon m³) cinsine çevrilmiştir.
- Bulunamayan: 10+ yıllık açık CSV arşivi ve MASKİ yeraltı suyu akifer/kuyu seviyesi zaman serisi bulunamadı.

## yagis_aylik.csv (P1 — Opsiyonel)
- Durum: Eklenmedi (opsiyonel).
- Not: Ekip uydu verisinden yağış serisini otomatik çekebildiği ve MGM MEVBİS detaylı veri talebi gerektirdiği için bu dosya oluşturulmadı.

## su_noktalari.csv (P1)
- Kaynak: OpenStreetMap (Nominatim) ve Google Maps.
- Dönem: 2026 güncel.
- Not: Şehzadeler (3) ve Yunusemre (3) ilçelerinden kamuya açık, geniş alanlı 6 nokta (park, cami avlusu, stadyum, meydan) koordinat bazında doğrulanarak eklendi (`lon, lat` sırası kontrol edildi).
- Bulunamayan: AFAD e-Devlet resmî toplanma alanı listesi toplu indirilemediği için `official` sütunu `false` olarak işaretlendi.

---

## sel.md (P2)
- Kaynak: SYGM (https://www.tarimorman.gov.tr/SYGM), DSİ (https://www.dsi.gov.tr), MASKİ (https://www.manisasu.gov.tr).
- Dönem: 2026 güncel.
- Not: Geçmiş sel/su baskını olayları için `yerel_kanit.md` dosyasına atıf yapıldı.
- Bulunamayan: Gediz Havzası Taşkın Yönetim Planı'na ait açık GIS/shapefile/GeoJSON dosyaları kamuya açık indirilebilir formatta bulunamadı.

## serinleme.csv (P2)
- Kaynak: OpenStreetMap (Nominatim) ve Google Maps.
- Dönem: 2026 güncel.
- Not: Manisa merkezde erişilebilir 4 klimalı kamusal alan (Magnesia AVM, 45 Park AVM, Manisa İl Halk Kütüphanesi, Manisa Kültür Merkezi) `lon, lat` sırasıyla doğrulandı.
- Bulunamayan: Belediyenin yaz aylarına özel resmî "serinleme merkezi" duyuru listesi bulunamadı.

## maliyetler.csv (P2)
- Durum: Bulunamadı / eklenmedi.
- Not: EKAP ihale kayıtları ve belediye birim maliyet dökümleri bu teslimde taranamadı; tahmini rakam yazılmadı.

## nufus_mahalle.csv (P2)
- Durum: Bulunamadı / opsiyonel.
- Not: TÜİK ADNKS mahalle bazlı tablo bu teslimde eklenmedi; uydu tabanlı nüfus verisi kullanılacak.
