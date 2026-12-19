# Kişi 1 — Kanıt raporu (valencia_south)

Çalıştırma: 2026-12-19 (Europe/Madrid saatiyle 18 Aralık gece / UTC 2026-12-18T23:42–23:51), yerel makine.
Donanım: Intel Core i7-1165G7 (8 iş parçacığı), 14 GB RAM, Linux 7.0 x86_64. Python 3.12, OSMnx 2.2.0,
rasterio 1.5.2, geopandas 1.2.1, shapely 2.2.0. Ayrıntılı günlük: `fetch_log.json`, `qc_report.json`,
`data_manifest.json`.

## Özet

Gerçek veri indirildi ve València paketi üretildi: `data/processed/valencia_south/` (gitignored,
`python scripts/fetch_data.py` + `python scripts/build_city.py` ile yeniden üretilir). `load_city` ile
yükleniyor ve `validate_city` geçiyor; üç sel senaryosu `validate_flood` geçiyor.

İndirilen ham dosyalar 2026-12-19'da bu Windows çalışma alanında yeniden kullanılarak güncel `main` koduyla
tekrar işlendi. Aşağıdaki QC sayıları ve süreler bu son `reports/member1/qc_report.json` kaydındandır;
kaynak edinim günlükleri ilk Linux indirme koşusunu korur.

İlk denemeler bulut ortamında ağ politikası nedeniyle başarısız oldu (`fetch_log.json`'daki eski
`failed` kayıtları); bu kayıtlar silinmedi.

## İndirilen kaynaklar

| kaynak | tür | bayt | sha256 | not |
|---|---|---|---|---|
| WorldPop ESP 2025 100 m constrained R2025A v1 | MODEL_ESTIMATE | 92 611 639 | `db8bf15bd4de88df…2095a64f` | `/vsicurl/` pencere okuması başarısız (sunucu Range desteklemiyor); tam dosya indirildi |
| OSM drive (OSMnx/Overpass) | OBSERVED | 19 356 097 | `64c2d67e1cb65911…33aa60e8` | ham GraphML |
| OSM walk (OSMnx/Overpass) | OBSERVED | 100 198 940 | `160277834966b813…00dc7b20d` | ham GraphML |
| OSM POI (hastane + aday) | OBSERVED | 111 674 | `1cd8a1b1e0bec41b…5b904bc4ef` | GeoJSON |
| CEMS EMSR773 AOI30 GRA v1 | OBSERVED | 10 472 119 | `8dddf8a13b63a3d8…04a57730` | indirildi ama **kullanılmadı**: AOI dışında (aşağıya bakın) |
| CEMS EMSR773 AOI03 Horta Sud GRA v2 | OBSERVED | 70 968 988 | `8248feef4f0a9938…ad79880ba` | kullanılan sel kaynağı |

Tam sha256 değerleri `fetch_log.json` ve `data_manifest.json` içindedir.

## CEMS – AOI örtüşmesi

- **AOI30 "Valencia Sud" GRA v1** (rehberdeki ilk hedef): observedEvent poligonları lat 39.28–39.36;
  core AOI lat 39.39–39.48. Core ile kesişim 0; 3 km buffer'lı drive ağıyla örtüşen edge 0. Bu ürün
  pilot alanın güneyini (Albufera tarafı) kapsıyor.
- **AOI03 "Horta Sud" GRA v2** (kullanılan): CEMS aktivasyon API'sine göre bbox
  (-0.639, 39.353, -0.362, 39.505). 1528 poligon/nokta (`observedEventA` + `observedEventP`),
  notation: "Flooded area", "Flood trace"; olay türü "Riverine flood"; yöntem: foto-yorumlama ve
  yarı otomatik çıkarım.
  - Core AOI: kesişim 15.39 km² — core alanının %14.9'u; sel alanının %35.8'i core içinde.
  - Core + 3 km buffer: kesişim 24.78 km² — alanın %9.5'i; sel alanının %57.7'si.
- `valid_time` = null: ZIP'te tarih kolonu yok. Olay 29 Ekim 2024, ürün teslimi 6 Kasım 2024
  (aktivasyon API'si). Uydu görüntüsü tarihi manifest'e otomatik yazılmadı.
- **Gözlenen sel alanı yol kapanmasının kanıtı değildir**; senaryolar `kind="SCENARIO"`.

## QC sayıları (gerçek)

| ölçü | değer |
|---|---|
| Nüfus penceresi (AOI + buffer) toplamı | 1 276 598.8 kişi; agregasyon sonrası aynı (kütle korunumu ✓) |
| Nüfus hücresi (100 m) | 31 121 (core: 14 079) |
| Core nüfus (MODEL_ESTIMATE, 2025) | 712 273 kişi |
| drive: snapped / too_far / unmapped | 711 425.9 / 847.1 / 0 |
| walk: snapped / too_far / unmapped | 712 245.4 / 27.6 / 0 |
| Drive graf | 19 059 düğüm, 36 360 edge, 29 099 fiziksel segment, 18 zayıf bileşen (en büyüğü 19 012), 3 396 km |
| Walk graf | 78 923 düğüm, 240 916 edge, 120 458 fiziksel segment, 249 zayıf bileşen (en büyüğü 78 080), 10 686 km |
| Hastane | 32 |
| Serinleme adayı (hypothetical) | 183 |
| Build süresi / en yüksek RSS | 86.2 s / 2.08 GB |

## Sel senaryoları (AOI03, drive ağı)

| senaryo | slow segment | closed segment | köprü/tünel belirsiz | listelenen edge | toplam yeniden açma maliyeti (birim) |
|---|---|---|---|---|---|
| low | 2 474 | 0 | 31 | 3 334 | 2 474 |
| medium | 429 | 2 357 | 57 | 3 766 | 2 786 |
| high | 635 | 2 616 | 82 | 4 429 | 3 251 |

Eşikler ve maliyet formülü `assumptions.md` içinde; bunlar varsayımdır, gözlenen kapanma değildir.

## Testler

`pytest -q` → **353 passed**, offline (2026-12-19 main entegrasyonu sonrası tam proje paketi). Yeni export
regresyon testi, bir modül sonraki koşuda `MISSING` olduğunda eski üretilmiş JSON dosyalarının temizlendiğini
doğrular.

## Kabul kriterleri

| kriter | durum | neden |
|---|---|---|
| Tüm testler geçiyor, offline | MET | 69 passed |
| `load_city("configs/valencia_south.yaml")` gerçek paketi yüklüyor, `validate_city` geçiyor | MET | Bu makinede üretildi ve doğrulandı |
| Nüfus korunumu: core total = snapped + too_far + unmapped (her ağ) | MET | drive ve walk için float toleransta eşit; raster kütle korunumu ✓ |
| En az bir sel senaryosu `validate_flood(sc, city)` geçiyor, kaynağı etiketli | MET | 3 senaryo (low/medium/high), kaynak CEMS AOI03 OBSERVED, senaryo SCENARIO |
| Orijinal graf sel uygulamasından sonra değişmemiş | MET | `test_deterministic_and_graph_unchanged` |
| Manifest'te her dataset için lisans, zaman, çözünürlük, birim, sha256, status | MET | `data/processed/valencia_south/manifest.json`, kopyası `data_manifest.json` |
| Hiçbir sonuç uydurulmamış; başarısız indirmeler loglanmış | MET | Eski bulut denemeleri dahil tüm kayıtlar `fetch_log.json`'da |
| Büyük/raw/processed veri commit edilmemiş | MET | `data/raw`, `data/processed` gitignored |

## Bilinen sınırlamalar

- Veri yılları farklı: nüfus 2025 (model tahmini), OSM 2026-12 anlık görüntüsü, sel 2024. Retrospektif
  senaryodur; olay anındaki gerçek erişim kaybı değildir.
- AOI03 core AOI'nin tamamını kapsamayabilir (bbox örtüşmesi ~%82); kapsam dışı kalan kısımlarda sel
  "yok" değil "bilinmiyor" anlamına gelir.
- 847 kişilik drive `too_far` nüfusu snap limitinin (500 m) dışında; erişim metriklerinde inaccessible
  değil unmapped olarak ele alınmalı.
- WorldPop R2025A v1 "alpha" sürümüdür.

## Yeniden üretim

```bash
python scripts/fetch_data.py --city configs/valencia_south.yaml
python scripts/build_city.py --city configs/valencia_south.yaml
```
