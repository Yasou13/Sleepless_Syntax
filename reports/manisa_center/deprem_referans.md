# Manisa Merkez — Deprem Tehlike ve Katalog Referansları (OBSERVED / REFERENCE)

Bu dosya, Manisa merkez (Şehzadeler ve Yunusemre) için deprem tehlike adaptörü (`resilience/hazards/earthquake.py`) kapsamında kullanılacak resmî veri kaynaklarını, tarihsel referans olayları ve beklenen katalog dosya yolunu belgeler.

## 1. Resmî Deprem Katalog Kaynakları
- **AFAD Deprem Dairesi (Geçmiş Deprem Kataloğu):** https://deprem.afad.gov.tr/
  - **Kullanım:** Manisa ve yakın çevresi için tarih, enlem, boylam, derinlik ve büyüklük (Mw/ML) içeren CSV katalog çıktısı.
- **USGS Earthquake Hazards Program (API / CSV):** https://earthquake.usgs.gov/
  - **Kullanım:** AFAD verisine alternatif veya doğrulama amaçlı uluslararası sismik katalog (adaptör hem AFAD hem USGS sütun biçimlerini destekler).
- **Beklenen Ham Veri Yolu:** `data/raw/manisa_center/earthquake_catalog.csv`
- **Veri Durumu Notu:** Gerçek katalog CSV dosyası repoya eklenmeden önce deprem modülü `MISSING` / `NOT MET` olarak raporlanır; sentetik veya uydurma deprem verisi üretilmez.

## 2. Tarihsel ve Kurumsal Referanslar
- **22 Ocak 2020 Akhisar–Manisa Depremi (Mw 5.4) ve Deprem Fırtınası**
  - **Kaynak:** Boğaziçi Üniversitesi Kandilli Rasathanesi (KOERİ)
  - **URL:** http://www.koeri.boun.edu.tr/sismo/2/22-ocak-2020-musalar-akhisar-manisa-depremi-3/
  - **Önem:** Manisa il merkezinde yoğun şekilde hissedilmiş; hastane erişimi, köprü/üstgeçit kırılganlığı ve toplanma alanı hazırlığı açısından yerel referans olay olarak alınmıştır.
- **AFAD Manisa İl Afet Risk Azaltma Planı (İRAP)**
  - **Kaynak:** AFAD Manisa İl Müdürlüğü
  - **URL:** https://manisa.afad.gov.tr/
  - **Önem:** Şehzadeler ve Yunusemre ilçeleri birinci derece deprem riski ve aktif fay zonlarına yakınlık (Manisa Fayı / Gediz Grabeni) nedeniyle öncelikli risk alanı olarak tanımlanmaktadır.

## 3. AFAD Türkiye Deprem Tehlike Haritası (TDTH) Referansı
- **Kaynak:** AFAD TDTH (https://tdth.afad.gov.tr) — Erişim: 2026-12-19
- **Sorgulanan Nokta:** Manisa Merkez, Şehzadeler / Ahmet Bedevi Mh. (`lon: 27.44837`, `lat: 38.62488`)
- **PGA (DD-2, 475 yıllık tekrarlanma / 50 yılda %10 aşılma olasılığı):** `0.475 g` (Zemin sınıfı: ZC, TBDY 2018)
- **Ek:** `ekler/afad_tdth_pga.png`

## 4. MTA Diri Fay Haritası Referansı
- **Kaynak:** MTA Türkiye Yer Bilimleri Harita Görüntüleyici (https://yerbilimleri.mta.gov.tr/) — Katman: Dirifay 2026, Erişim: 2026-12-19
- **Gözlem:** Manisa merkez (Şehzadeler ve Yunusemre) güney sınırından, Spil Dağı etekleri boyunca uzanan Holosen / Kuvaterner aktif fay zonları (Manisa Fayı / Gediz Grabeni) doğrudan kent yerleşimine bitişiktir.
- **Ek:** `ekler/mta_diri_fay_manisa.png`

## 5. Model Kapsam Notu
- Bu veri katmanı **geçmiş gözlemlenen (OBSERVED)** deprem kayıtlarını ve kurumsal tehlike referanslarını kapsar.
- Deprem tahmini (forecast) yapılmaz; katalog verisi yalnızca şehir merkezindeki kritik altyapı (hastaneler ve köprü/kavşaklar) için tarihsel maruziyet özeti ve senaryo bağlamı üretmek amacıyla kullanılır.
