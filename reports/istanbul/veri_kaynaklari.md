# İstanbul · Kadıköy–Üsküdar Veri Kaynakları ve Doğrulama Kaydı

> Bu dosya, `AGENTS.md` veri dürüstlüğü kuralına uygun olarak İstanbul 39 ilçe / 959 mahalle İBB bina stoğu ve Kadıköy–Üsküdar pilot şehir paketi için indirilen ve türetilen her dosyanın kaynağını, dönemini, lisansını, SHA-256 özetini ve kullanım sınırını belgeler.

## 1. Kaynak ve Türev Dosyalar

| Dosya | Kaynak / URL | Veri Türü | Dönem / Kapsam | Lisans | SHA-256 |
|---|---|---|---|---|---|
| `data/raw/evidence/istanbul_bina_2017.csv` *(gitignored ham)* | İBB Açık Veri — [2017 Mahalle Bazlı Bina Sayıları](https://data.ibb.gov.tr/dataset/be3582eb-09d7-42f8-84d3-b3817dc9ab0a/resource/cef193d5-0bd2-4e8d-8a69-275c50288875/download/2017-yl-mahalle-bazl-bina-saylar.csv) | `OBSERVED` | 2016–2017 MAKS · 39 ilçe / 959 mahalle (yaş + 1–4 / 5–9 / 9–19 kat) | İBB Açık Veri Lisansı | `05f4a57bc578923673e8b91014727fe99b1f431b060d66d2c2c1461d5c72d7a7` |
| `data/raw/evidence/istanbul_senaryo.csv` *(gitignored ham)* | İBB Açık Veri — [Mw 7,5 Deprem Senaryosu Analiz Sonuçları](https://data.ibb.gov.tr/dataset/c13514d9-86b1-4b83-a9b9-1a15cb5f254c/resource/9c3ac492-de4b-4245-b418-7ad3df67a193/download/deprem-senaryosu-analiz-sonuclar.csv) | `SCENARIO` | İBB–Kandilli 2019 Mw 7,5 gece senaryosu · 39 ilçe / 959 mahalle | İBB Açık Veri Lisansı | `0270f552c3c5eb12f59726172ca68a548cd00a5a604a05aa0a6d0b920e0df495` |
| `data/inputs/istanbul/kadikoy_2021_bina_yas.csv` | Kadıköy Belediyesi Açık Veri (2021 bina yaşı) | `OBSERVED` | 2021 · Kadıköy 21 mahalle (+ TOPLAM) | CC BY 4.0 | `0f489013373c3936a1b630bb989a58debaeec85ded8551eb2d0dfaa7ddaedd34` |
| `data/inputs/istanbul/kadikoy_2021_bina_kat.csv` | Kadıköy Belediyesi Açık Veri (2021 kat sınıfı) | `OBSERVED` | 2021 · Kadıköy 21 mahalle (+ TOPLAM) | CC BY 4.0 | `504d6948c4b9c5277e3248e12956bc5673b269e189c081897afba575915c64a0` |
| `data/inputs/istanbul/ibb_959_mahalle_bina_deprem.csv` | `scripts/build_istanbul_ibb_layers.py` birleşik UTF-8 tablo | `SCENARIO` (`OBSERVED` + `SCENARIO`) | 959/959 UAVT eşleşmesi (39 ilçe) | İBB Açık Veri Lisansı | `37bea8c9ed8eb07f8abd3b025d568025552ec3c774a459d2c533e7ddc7dbd7e5` |
| `data/inputs/istanbul/istanbul_39_ilce.geojson` | İBB 39 ilçe özeti + OSM `admin_level=6` sınırları | `SCENARIO` (`OBSERVED` + `SCENARIO`) | **39 / 39 ilçe (%100)** eşleşti | İBB Açık Veri + OSM ODbL 1.0 | `10dd48add6ff56fff3e547a453f293a748bacefe00b5a3686e30f591908ca19a` |
| `data/inputs/istanbul_kadikoy_uskudar/building_exposure.geojson` | İBB 54 mahalle (Kadıköy 21 + Üsküdar 33) + OSM `admin_level=8` sınırları | `SCENARIO` (`OBSERVED` + `SCENARIO`) | **54 / 54 mahalle (%100)** eşleşti | İBB Açık Veri + OSM ODbL 1.0 | `e53ed8ad6ffc6f89174829bf91f36a4cbd629c497172ef941278ede436db78c7` |
| `data/inputs/istanbul_kadikoy_uskudar/rainfall_monthly.csv` | [Open-Meteo Archive API (ERA5)](https://archive-api.open-meteo.com/v1/archive) (`41,00°N, 29,055°E`) | `MODEL_ESTIMATE` | 1991-01 – 2026-11 (431 ay) | CC BY 4.0 (ticari olmayan API) | `99bb0d27d1e7308ab9e6efd0b339c2d3d69e1c292c1138911b80a755e34c3ac0` |
| `data/raw/istanbul_kadikoy_uskudar/tur_pop_2025_CN_100m_R2025A_v1.tif` *(gitignored)* | [WorldPop Turkey 2025 Constrained 100 m](https://hub.worldpop.org/geodata/summary?id=75775) | `MODEL_ESTIMATE` | 2025 · 100 m (200 m kütle korumalı agregasyon) | CC BY 4.0 (WorldPop) | Manisa koşusuyla aynı dosya (symlink) |
| OSM yol ağı ve tesisleri (`osm_drive`, `osm_walk`, `osm_pois`) | OpenStreetMap (Overpass / Geofabrik) | `OBSERVED` | İndirme anındaki harita snapshot'ı | ODbL 1.0, © OpenStreetMap contributors | `data/processed/istanbul_kadikoy_uskudar/manifest.json` |

## 2. Bina Katı ve Yaşı Kırılganlık Kuralı (Şeffaf Varsayım Sınırı)

- `debris_risk_index = min(1, 0,40 × share_5plus_kat + 0,30 × share_pre1980 + 0,30 × min(1, 5 × severe_damage_ratio))`
  - `share_5plus_kat`: mahalledeki 5–9 kat ve 9–19 kat binaların toplam içindeki payı (İBB 2017).
  - `share_pre1980`: mahalledeki 1980 öncesi binaların payı (İBB 2017).
  - `severe_damage_ratio`: İBB Mw 7,5 senaryosundaki `(cok_agir_hasarli + agir_hasarli) / bina_toplam` oranı.
- **Sınırlar (`AGENTS.md`):**
  - Mahalle dağılımı **asla tekil binaya atanmaz**; yalnız yol segmentinin geçtiği mahallenin dar sokak moloz kapanma olasılığı ağırlıklandırılır (`SCENARIO`, kalibre edilmemiş gösterim parametresi).
  - Deprem tahmini yapılmaz; "kurtarılan kişi" veya "önlenen ölüm" hesaplanmaz.
  - İBB tablosundaki boru hasarı sayımlarından boru konumu, hastanede tedavi tahmininden hastane kapasitesi türetilmez.
