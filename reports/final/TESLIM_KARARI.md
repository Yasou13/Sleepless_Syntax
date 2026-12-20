# Teslim kararı (D01, D05–D07)

**Karar: Teknik demo olarak hazır. Kullanılabilirlik doğrulandı denemez (D06 açık).** Ana karar akışı
(ana sayfa → panel → bütçe/amaç → yazdırma) çevrimdışı gerçek tarayıcıda geçti. Yanlış şehir, tutarsız bütçe,
kaynaksız fayda veya yanlış yöntem bulgusu yok. Plan §3 karar kuralına göre D06 yapılmadığı için “kullanılabilirlik
doğrulandı” denmez.

| Alan | Değer |
|---|---|
| Dal | `feature/final-plan-2` (taban `main` `7097099`) |
| Veri paketi | `web/public/data/` (Barcelona B3 `2026-12-19`; diğerleri JSON `generated_at`) |
| Referans | `docs/TESLIM_REFERANSI.md` |
| Prova | `docs/DEMO_AKISI.md` (iki dakika) |

## D01 — Otomatik testler

Komut: `pytest` (tam takım, `pyproject.toml` `-q`). Son koşu bu dalda:

| Sonuç | Sayı |
|---|---:|
| Geçen | 620 |
| Atlanan | 3 |
| Başarısız | 0 |

Atlananlar ve nedeni: `test_barcelona_b2.py` ve `test_barcelona_b5_audit.py` yerel, git dışı gerçek şehir paketi
ister; `test_city_build.py` yalnız Windows bellek sayacını sınar. Geçen test sayısı tek başına teslim ölçütü değildir.

A01–A04 ve B01–B11 tekrar testleri: `tests/test_final_reference.py`, `tests/test_final_claims.py`,
`tests/test_method_report.py` (B06), `tests/test_live_platform.py` (B02, B03, B10, B11). C04–C09 karar akışı:
`tests/test_decision_flow.py` (DOM taklidi, `node` gerekir). Eleştiri düzeltmeleri: `tests/test_final_claims.py` görünür tüm sayfa, betik ve veri dosyalarında yasak ifade taraması yapar (O5).

## D02–D04 — Tarayıcı

`CHROME_PATH=<chromium> node tests/final_browser_check.cjs` → `reports/screens/final/final_browser_check.json`.
Headless Chromium, tüm `https://` istekleri engelli (305 istek engellendi), yerel statik sunucu. 19 kontrol geçti.

| Kontrol | Sonuç |
|---|---|
| C01 ana sayfa sorusu ve karar kartı (çevrimdışı) | Geçti |
| C02 düğme → panel, resmî kayıt, nüfus, bütçe 5, 5 dk | Geçti |
| C04/C05 bütçe 3 → 5 → 0 → 5, eski nokta ve sayaç kalmıyor | Geçti (3, 5, 0, 5 aday) |
| C06 amaç değişince bir yer “değişir” | Geçti |
| D3 haritada aday tıklanınca listede seçiliyor | Geçti |
| Bütçe kaydırıcısı 3 → 5, açılır menüyle aynı plan | Geçti |
| C07 yöntem kıyası | Geçti |
| C08 A4 yazdırma tek sayfa, beş aday (düğme ve Ctrl+P) | Geçti (1 sayfa) |
| C09 yöntem sayfasından geri dönünce seçim korunuyor | Geçti |
| D03 hızlı şehir değişimi ve başarısız istekten sonra doğru şehir | Geçti (statik sunucu; seçici, adres ve ekran aynı şehirde, hata mesajı var) |
| F09 Atlasova tek ve çift bağlantı adım adım | Geçti |
| G05 istasyon, uydu ve ağırlık ayrı; ağırlık değişim tablosu | Geçti |
| G02 tahmin ve gerçekleşen ay ay, bant kapsaması | Geçti |
| F02 stüdyo üç sütun, teknik ayarlar kapalı | Geçti |
| F08 karar çıktısı: ekran, CSV ve GeoJSON kimlikleri aynı | Geçti |
| F03 aşamalar ortak ölçekte, 2B varsayılan | Geçti |
| G03 Cape Town tasarruf oranları ve karar kaydı | Geçti |
| D04 390 px: yatay taşma 0 px, düğme klavyeyle odaklanıyor, liste haritanın dışında | Geçti |
| JS istisnası | 0 |

Canlı motorla: `python scripts/serve.py --port 8765 --preload` sonra
`CHROME_PATH=<chromium> BASE=http://127.0.0.1:8765 node tests/live_browser_check.cjs` →
`reports/screens/final/live_browser_check.json`. 8 kontrol geçti, JS istisnası 0: Atlasova canlı plan, adım
reddetme ve gerekçe (F05), kendi liste kıyası (F06), paylaşılan bağlantının aynı planı açması ve eski veri
sürümü uyarısı (F07), geç gelen canlı yanıtın şehir değişince gösterilmemesi ve başarısız isteğin hazır planı
koruması (D03), panelde hızlı şehir değişimi.

Ekran görüntüleri: `reports/screens/final/index_1280x800.png`, `index_390.png`, `panel_sicak_1280x800.png`,
`panel_sicak_390.png`.

Sınırlar: Harita karoları çevrimdışı yüklenmez (OSM karosu yok, veri katmanları görünür). D03 canlı motorlu
sunucuda yalnız Atlasova paketiyle sınandı; bu ortamda Manisa/İstanbul/València şehir paketleri yok, o şehirler
hazır plana düşer. Gerçek Safari/iPhone denenmedi. CI tanımı (`.github/workflows/ci.yml`) bu ortamda koşturulmadı.

## Açık kusurlar ve devre dışı özellikler

| Konu | Durum |
|---|---|
| Manisa canlı eşik modeli +2.502 | Bu ortamda yeniden üretilemedi (paket yok). Stüdyoda varsayılan hazır plan; canlı sonuç ayrı adla. |
| Para tutarı ve “eşdeğer tasarruf” | Ekrandan ve çıktıdan kaldırıldı; yalnız kurum kendi tarifesini API'ye verirse hesaplanır. |
| “Vardiya emri” yazdırma | Kaldırıldı. GeoJSON/CSV “tatbikat taslağı” başlığıyla. |
| Verimlilik katı (7,05×/7,27×) | Yayından çekildi. |
| Paketsiz şehirde canlı işlem | `/api/plan/live` ve `/api/crew/live` 409 döner; arayüz hazır planı açar. |
| Kayıtlı telemetri | “Kayıtlı açık veri, canlı değil” etiketiyle. |

## Final sonrası (P1/P2) durumu

Madde madde durum ve kanıt `docs/FINAL_GOREV_PLANI.md` içinde. `feature/final-plan-2` turunda 55/71 görev bitti, 7 kısmi, 9 açık. Barcelona panel akışı aynı kaldı; panelde sıcak hava sekmesine üç sinyal kartı (G05) eklendi ve plan seçimi stüdyo ile ortak (H07). Stüdyo yerleşimi (F02) ve karar çıktısı (F08) değişti; iki tarayıcı denetimi bunları sınar. P2 pilot adımları `docs/PILOT_PROTOKOLU.md`.

## D05 — Belgeler

README başına final akış notu, `docs/DEMO_AKISI.md` yeni iki dakikalık prova (eski metin tarihsel bölümde),
MVP.md'ye final belge bağlantıları eklendi. Eski raporlar değiştirilmedi.

## D06 — Kullanıcı doğrulaması

**Açık.** Projeyi tanımayan bir katılımcıyla iki dakikalık görev yapılmadı (bu ortamda katılımcı yok). Ekip
yapmalı: katılımcı yardım almadan ilk adayı, plan farkını, kalan açığı ve bir sınırlamayı söyleyebilmeli.

## D07 — Prova ve çevrimdışı yedek

Çevrimdışı yedek: `python -m http.server -d web 8080`; tarayıcı denetimi bu modda geçti. İki dakikalık sözlü
prova ekip tarafından yapılmalı ve süresi bu dosyaya eklenmeli.
