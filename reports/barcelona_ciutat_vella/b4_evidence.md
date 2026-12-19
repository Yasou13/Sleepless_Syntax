# B4 — Barcelona web arayüzü

**Arayüz MET, veri hazırlığı DEGRADED.** B3 resmî tesis sonuçları mevcut panelin sıcak hava sekmesine ve Gerçek Şehirler önizlemesine bağlandı. B3 hesap motoru değişmedi; önceki `scenarios/heat/heat` proxy export'u korundu. Yeni `scenarios/heat/registry` dizini B2 tesis geometrilerini, B3 erişim ve ısı öncelik katmanlarını, planları ve yöntem sonuçlarını taşır.

## Kullanım

```powershell
python scripts/export_barcelona_b4.py
python -m http.server 8080 --directory web
```

- Panel: `http://localhost:8080/panel.html?city=barcelona_ciutat_vella&case=registry&budget=5&threshold=5#sicak`
- Gerçek şehirler: `http://localhost:8080/sehirler.html`, Barcelona seçilir.

Panelde resmî kayıt/OSM proxy, 5/10/15 dk, B3 bütçeleri, nüfus ve LST/NDVI hedefleri seçilebilir. Önce/sonra haritaları aynı katman ve eşikte gösterilir. Erişim, LST, NDVI, nüfus ve ısı önceliği katmanları bulunur. Tesis mevcut/aday/seçili renkleri ve lejantı ayrıdır; kayıtlı tesis popup'ında kaynak, tür, çalışma saatleri, kapasite durumu gösterilir. Harita noktaları ve çekirdek sınırı B2/B3 verisinden gelir, sayılar JSON'dan okunur. Gerçek şehirler sayfasında resmî tesis ve arşiv proxy seçenekleri ayrı sunulur; harcanan birim ve seçilen aday sayısı birbirinden ayrılır. Genel envanterde resmî tesisler kullanılır; eski birleşik eylem planı arşiv proxy olarak belirtilir.

## Veri ve kaynaklar

[B3 analiz manifesti](b3_analysis_manifest.json), [B2 manifesti](b2_data_manifest.json), [B3 kanıtı](b3_registry_evidence.md) kaynak, tarih, lisans, CRS ve SHA-256 kayıtlarını içerir. Web export'ları ilgili kaynak dosyanın SHA-256'sını provenance içinde saklar. 2025 WorldPop ve Landsat ile 2026 OSM ve belediye kayıtları birlikte kullanılır. 23 tesisin çalışma saati bilinmiyor; kayıtlı tesislerin açıklığı varsayımsal, gerçek kapasite ve fiziksel müdahale etkisi bilinmiyor. ASPB sağlık bağlamı Barcelona şehir geneline aittir, erişim hesabı yalnız Ciutat Vella çekirdeğidir. Doğrudan belediye dağıtımı 403, Generalitat alternatifi doğrulandı.

## Doğrulama

- `python scripts/export_barcelona_b4.py` yeni v2 plan ve GeoJSON dosyalarını üretir; şehir ve kanıt kartı bağlantıları güncellenir. Doğrudan yeni hesap üretmez. Tüm yeni export dosyaları 5 MB altındadır (en büyük: `results.json`, 1,35 MB).
- `tests/test_barcelona_b4.py` B3 sonuçları/yol haritası eşleşmesini, tesis rol sayılarını, eski `scenarios/heat/heat/plans.json` proxy arşivinin korunduğunu, JSON Schema 2020-12 doğrulamasını ve kanıt kartı bağlantısını doğrular.
- Gerçek Microsoft Edge headless (CDP) tarayıcı doğrulaması internet erişimi engellenerek yerel HTTP sunucusu ve yerel Leaflet ile çalıştırıldı:
  - `panel.html?city=barcelona_ciutat_vella&case=registry&budget=5&threshold=5#sicak`: DEGRADED rozeti ve 403 açıklaması, resmî başlangıç (`79.641` kişi) ve 5 birim nüfus planı (`81.617` kişi, `+1.976`), ısı odaklı plan (`+1.952` kişi, `+2.647,1` referans ısı birimi), nüfus/ısı karşılaştırma tablosu, yöntem kıyası (Rastgele 10 seed ortalama + min–max aralığı dahil), yol haritası odaklama tıklaması, 5/10/15 dk ve 0/1/3/5/10 bütçe değişimleri (15 dk / b=10'da `1 / 10` harcama dahil), 5 harita katmanı (`access`, `lst_c`, `ndvi`, `population`, `heat_weight`), OSM proxy geçişi (`66.094` → `79.180` kişi).
  - `panel.html#genel` (`155 / 97` resmî tesis / aday) ve `panel.html#eylem` (arşiv OSM proxy notu).
  - `sehirler.html` (Barcelona resmî kayıt görünümü, `resmî merkeze`, `senaryo birimi`, `5 birim harcama · 5 yeni nokta`).
  - Doğrulamada yakalanan iki düzeltme uygulandı ve tekrar doğrulandı: (1) `web/app.js` `makeMap` içinde yol haritası odağı sonrası hızlı kontrol değişiminde oluşan Leaflet `_onZoomTransitionEnd` / `_leaflet_pos` hatası `stop()` + `animate: false` ile giderildi (0 JS hatası); (2) yöntem kıyasında `Rastgele (10 seed)` ortalama yanında min–max aralığı eklendi.
- Tam test paketi: `PYTHONUTF8=1 .venv\Scripts\python.exe -m pytest -q --basetemp .pytest-tmp/b4-final -o addopts=''` → **503 passed, 7 skipped** (0 failed; `tiny_city` sözleşme değerleri dahil).

**Açık noktalar:** Tesis açıklığı, kapasite, para maliyetleri ve aday fizibilitesi doğrulanmadı; DEGRADED gösterimi korunur. Yeni web export'u yerelde hazırdır, sonraki teslim aşamasında kullanılabilir.
