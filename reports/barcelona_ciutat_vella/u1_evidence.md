# U-1 — Ağsız ısı adası öncelikli inceleme grid'i

## Ön inceleme

- Legacy `urban_heat_grid.geojson` FeatureCollection poligonları veya talep hücresi `cell_id` eşleşmesi kullanır. `lst_c` (°C yüzey sıcaklığı), `ndvi` (−1…1) zorunlu; `elderly_pct`, `impervious_pct` opsiyoneldir. `thermal.load_heat_grid` önce kimlik, sonra poligon ile eşler.
- `thermal.heat_priority` legacy H (medyan üstü yüzey sıcaklığı), G (yeşil açık), V (nüfus ve yaşlılık) bileşenlerini 0–1 ölçekli S skoruna dönüştürür. Ağaçlandırma/gölgelendirme adaptörü `priority["cells"][cell_id]["S"]`, varsayımlar ve aday listesini maksimum kapsama hattına verir. Legacy fixture ve S formülü korunur.
- Önceki `city_readiness.py` yalnız `urban_heat_grid.geojson` varlığını kontrol ediyordu. Barcelona girdisi bulunmadığından greening MISSING durumundaydı. Legacy grid mevcutsa ancak aday girdisi yoksa varsayımsal hotspot adaylarıyla DEGRADED oluyordu.
- `scripts/build_city.py` önceki durumda bu katmana özel QC kaydı taşımıyordu. U-1 ile dosya/biçim/geometri/puan doğrulama raporu eklenir. Geçerli U-1 dosyası READY (`inspection_only`) olur; aday dosyaları veya müdahale planları üretilmez.

## U-1 sözleşmesi ve varsayımlar

- U-1 yeni FeatureCollection formatı `metadata.format: urban_heat_grid_u1`; EPSG:25831 hesap ve EPSG:4326 çıktı. Config: 100 m, geçerli piksel alanı oranı ≥0,7, varsayımsal ağırlıklar LST 0,4 / NDVI 0,3 / nüfus 0,3. Çekirdek AOI içinde alanı olan hücreler kırpılır. Sayısal projeksiyon gürültüsü nedeniyle 1e-6 m² civarındaki artık alanlar dışlanır.
- Bulut/NoData maskeleri ölçek ve offset uygulanırken korunur. NDVI sıfır paydası maskelenir. Raster piksel ayak izleriyle AOI hücre kesişimleri alan ağırlıklı hesaplanır; farklı çözünürlüklere izin verilir. Minimum LST/NDVI geçerli alan oranı `valid_fraction` olarak raporlanır, her katmanın oranı ayrıca saklanır.
- Eşik altında ilgili değer null ve flag. Nüfus kişi/piksel, AOI içinde alan oranıyla kütlesi korunarak paylaştırılır. Nüfus yoksa null ve nüfus terimi tüm hücrelerde dışlanır. Nüfus kısmen mevcut olduğunda bilinen alt toplam açık flag ile saklanır. Diğer zorunlu bileşeni eksik hücrenin skoru ve sırası null olur.
- `priority_score = w_lst*z(lst) - w_ndvi*z(ndvi) + w_pop*z(population)`. Her bileşenin z değeri AOI'deki geçerli hücrelerden (popülasyon standart sapması) hesaplanır; sabit bileşenin z skoru sıfır. Sıralama azalan skor ve eşitlikte cell_id ile yapılır.
- Gerçek girdide LST/NDVI OBSERVED (uydu ürününden geri çıkarım), nüfus MODEL_ESTIMATE, öncelik skoru SCENARIO. Bu görevde tüm üretilen test katmanları SYNTHETIC. Sahne tarihi, sensör, çözünürlük, bulut oranı ve sınırlamalar metadata'da zorunludur.
- LST, uydu geçiş saatindeki yüzey sıcaklığıdır, hava sıcaklığı değildir.
- Sahne tarihi 14-16 Ağustos 2025 olay gününü temsil etmez.
- 5 MB üzeri durumda doğrulayıcı boyut uyarısı ve sadeleştirme/koordinat yuvarlama önerisi verir. U-3 web export ayrı görevdir.

## Barcelona durumu

[urban_heat_grid_status.json](urban_heat_grid_status.json) MISSING. `data/raw/barcelona_ciutat_vella/lst_c.tif` ve `ndvi.tif` bulunmuyor. Girdi dosyası, yeni gerçek grid, aday konum veya fayda tahmini oluşturulmadı. Ağ çağrısı yapılmadı. Mevcut B-3 web çıktıları U-1 kapsamında yeniden üretilmedi.

## Kontrol komutları

- `python scripts/build_urban_heat_grid.py --city configs/barcelona_ciutat_vella.yaml` → MISSING (çıkış kodu 1), beklenen yerel LST ve NDVI yolları raporlandı.
- `python scripts/city_readiness.py --city configs/barcelona_ciutat_vella.yaml --out-dir .pytest-tmp/u1/readiness` → `greening MISSING — Isı adası verisi (LST + NDVI) yok.` (çıkış kodu 0).
- `git diff --exit-code -- resilience/schema.py data/fixtures/tiny_city data/fixtures/grid_city web/public/data/valencia_south web/public/data/manisa_center web/public/data/barcelona_ciutat_vella` → çıkış kodu 0. Dondurulmuş şema, fixture ve mevcut web çıktılarında değişiklik yok.
- `python -m pytest -q -o addopts= --basetemp <test-dizini>` → **418 passed in 55.00s**, çıkış kodu 0. Windows satır sonu dönüşümlerinin dondurulmuş fixture SHA-256 kontrollerini etkilemesini önlemek için Git arşivi üzerine U-1 dosyaları kopyalanmış geçici çalışma dizininde, mevcut Python ortamıyla (`PYTHONUTF8=1`) çalıştırıldı. Dokuz yeni ağsız sentetik test pakete dahildir.
