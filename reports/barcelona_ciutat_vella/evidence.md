# Barcelona · Ciutat Vella / El Raval — Kanıt raporu

## Durum

| Aşama | Durum | Kanıt |
|---|---|---|
| B-1: istasyon gözlemi ve sunum eşikleri | READY / kaynak doğrulaması UNVERIFIED | [heat_card.json](heat_card.json), commit `60dd3cf` |
| B-2: şehir paketi ve belgeli tesisler | MISSING / NOT MET | [data_status.json](data_status.json), [data_manifest.json](data_manifest.json), [fetch_log.json](fetch_log.json), commit `820a0de` |
| B-3: serinleme erişim hesabı | MISSING / NOT MET | Resmî AOI ve tesis verisi 403 erişim engeli nedeniyle eksik; hesap çalıştırılmadı. |
| B-4: web bağlam export'u | Yerel çıktı | [heat_context.json](../../web/public/data/barcelona_ciutat_vella/heat_context.json), [readiness.json](../../web/public/data/barcelona_ciutat_vella/readiness.json) |

## Kaynaklar ve veri türleri

| Kaynak / kayıt | Dönem veya tarih | Veri türü ve durum |
|---|---|---|
| Meteocat XEMA, Barcelona – el Raval istasyonu X4. Günlük maksimum hava sıcaklığı, °C | 14–16 Ağustos 2025, UTC; girdi erişim tarihi 19 Aralık 2026 | OBSERVED, insan tarafından sağlanan CSV; üç doğrulanmış biçim/kalite kaydı. Kaynak sayfaları bağımsız doğrulanmadı. |
| [ASPB, Mortalitat atribuïble a la calor, Barcelona 2025 (PDF)](https://www.aspb.cat/wp-content/uploads/2026/02/Mortalitat-atribuible-calor-Barcelona-2025.pdf), s. 8, 12–14. El Raval maksimum sıcaklık eşikleri | 2015–2024 Haziran–Ağustos referans dönemi | SCENARIO, sağlanan YAML'dan uygulanan sunum eşikleri |
| Aynı ASPB raporu, s. 4, 19, 34. DLNM Poisson regresyon tahmini | Mayıs–Eylül 2025, POCS dönemi | MODEL_ESTIMATE, sağlanan YAML'daki yayımlanmış şehir geneli model sonucu |
| [Open Data BCN](https://opendata-ajuntament.barcelona.cat/) / [datos.gob.es](https://datos.gob.es/), Unitats_Administratives_BCN.shp/.geojson | 19 Aralık 2026, 10:42:43 UTC log kaydı | MISSING (beklenen OBSERVED), 403 Forbidden; dosya, CRS, lisans ve SHA-256 bilinmiyor |
| Aynı portallar, Red de refugios climáticos / 2017_equip_refugi.gpkg | 19 Aralık 2026, 10:42:43 UTC log kaydı | MISSING (beklenen OBSERVED), 403 Forbidden; dosya erişilemedi |
| [WorldPop İspanya R2025A v1 100 m constrained](https://hub.worldpop.org/geodata/summary?id=75487) | 2025 model nüfusu | MISSING (beklenen MODEL_ESTIMATE), onaylı çekirdek AOI yok; indirme yapılmadı |
| [OSM Overpass](https://overpass-api.de/api) yaya grafı | Planlanan indirme anındaki harita | MISSING (beklenen OBSERVED), AOI yok; sorgu yapılmadı |

MISSING bir hazır olma durumudur. Verinin beklenen türü ayrıca belirtilmiştir. B-1 manifestinde insan girdilerinin SHA-256 kayıtları, URL'leri, birimleri, çözünürlüğü ve sınırlamaları saklanır. Meteocat ve ASPB kaynak lisansları girdi dosyalarından doğrulanamadı. B-2 manifestinde kaynak portal URL'leri kayıtlıdır; tam indirilebilir belediye dosya URL'leri bilinmiyor. B-4 yeni harici veri indirmedi. Web export'u üç girdi raporunun SHA-256 değerini kendi provenance alanında taşır.

## B-1 — gözlem ve sağlık bağlamı

| Tarih (UTC) | Günlük maksimum (OBSERVED) | Sunum sınıfı (SCENARIO) | Kaynak |
|---|---:|---|---|
| 14.08.2025 | 35,5 °C | referans | [Meteocat X4](https://www.meteo.cat/observacions/xema/dades?codi=X4&dia=2025-08-14T00:00Z) |
| 15.08.2025 | 31,4 °C | elverişli | [Meteocat X4](https://www.meteo.cat/observacions/xema/dades?codi=X4&dia=2025-08-15T00:00Z) |
| 16.08.2025 | 37,3 °C | stres | [Meteocat X4](https://www.meteo.cat/observacions/xema/dades?codi=X4&dia=2025-08-16T00:00Z) |

Kurallar [heat_card.json](heat_card.json) içindeki eşiklerden gelir: ≤34,3 °C elverişli, 34,3 °C < değer ≤36,3 °C referans ve >36,3 °C stres. İki sınır değer ağsız testlerle sınanmıştır. Kaynak günlük özetlerinde değişken kodu ve örnek sayısı bulunmadığı için bu alanlar null, istasyon koordinatı doğrulanmadığı için geometri null olarak korunur.

ASPB şehir geneli, yayımlanmış model tahmini (MODEL_ESTIMATE): Mayıs–Eylül 2025 döneminde **370 ısıya atfedilebilir ölüm**, %95 GA **189–533**. Değer ve aralık B-1 kartında insan tarafından sağlanan ASPB girdisinden alınmıştır.

## B-2 ve B-3 — erişim kapsamı

Config `barcelona_ciutat_vella` için metrik CRS EPSG:25831, web CRS EPSG:4326, saat dilimi Europe/Madrid ve 3000 m tampon tanımlar. Onaylı çekirdek AOI (core_bbox) null. Kayıtlı iki 403 Forbidden sonucu üzerine engel aşılmaya çalışılmadı. Belgeli tesis şablonu boştur; nüfus, ağa eşlenen/eşlenemeyen nüfus, dış AOI nüfusu ve erişim ölçüleri bilinmiyor. Bu yüzden B-3'ün yürütülebilmesi için gerekli şehir paketi bulunmuyor.

Sonraki adım onaylı AOI ve belgeli mevcut/aday tesis verilerinin sağlanmasıdır. WorldPop ve OSM yaya verisi indirildikten sonra `build_city.py --no-flood`, `city_readiness.py` ve B-3 erişim hesabı çalıştırılır. Geçerli plan üretildiğinde `web.heat_context_only` kapatılarak tam şehir export'una geçilir. Tampon alan yol ve tesis kenar etkisine hizmet eder. Erişim KPI'ları yalnız çekirdek nüfusu üzerinden hesaplanır.

## B-4 ve sınırlamalar

- Şehir seçicisinde Barcelona · Ciutat Vella görünür. Genel bakış ve Sıcak hava sayfası aynı kaynak raporlardan üç bölüm okur: Isı gözlemi, Serinlemeye erişim ve Sağlık bağlamı.
- Tek istasyon noktasının günlük maksimum hava sıcaklığı tabloyla sunulur. Mahalle sıcaklıkları, gece sıcaklığı ve resmî sıcak dalgası veya sağlık riski sınıfları üretilmez.
- Serinlemeye erişim MISSING / hesaplanamadı görünür. AOI, ağ, tesis veya erişim harita katmanı üretilmez.
- ASPB tahmini Barcelona şehir geneli ve geçmiş döneme aittir. Mahallelere dağıtılmaz; güncel bireysel ölüm olasılığı veya müdahaleyle önlenen ölüm hesaplanmaz.
- Web export bağlam belgesi kendi web JSON şemasına göre doğrulanır. Şema v2 şehir paketi için AOI ve ağ şartları korunur.

## Yerel doğrulama

| Komut / kontrol | Sonuç |
|---|---|
| `python scripts/export_web.py --city configs/barcelona_ciutat_vella.yaml --out web/public/data` | İki dosya üretildi: heat_context.json ve readiness.json. |
| `python -m pytest -q -o addopts= tests/test_barcelona_web_export.py tests/test_web_site.py` | 11 geçti. Node DOM testinde üç bölüm ve tüm şehir sekmeleri ağsız işlendi. |
| `python -m pytest -q -o addopts=` | 405 geçti (56,51 s). Dondurulmuş fixture'ın Git'teki LF baytlarını koruyan geçici temiz kopyada, UTF-8 ve kısa pytest geçici yoluyla çalıştırıldı. |
| `node --check web/app.js` | Geçti. |
| Strict JSON ve SHA-256 denetimi | 67 web JSON/GeoJSON dosyası sonlu ve 5 MB sınırında. Barcelona bağlam ve readiness şemaları doğrulandı, bağlı raporların SHA-256 değerleri eşleşti. |
| València, Manisa ve tiny_city çıktı/fikstür diff kontrolü | Değişiklik yok. Kopyalanmış València/Manisa web dosyalarının SHA-256 değerleri Barcelona export'u öncesi ve sonrasında eşit. |
