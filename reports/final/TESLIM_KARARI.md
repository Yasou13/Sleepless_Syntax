# Teslim kararı (D01, D05–D07)

**Karar: Teknik demo olarak hazır. Kullanılabilirlik doğrulandı denemez (D06 açık).** Ana karar akışı
(ana sayfa → panel → bütçe/amaç → yazdırma) çevrimdışı gerçek tarayıcıda geçti. Yanlış şehir, tutarsız bütçe,
kaynaksız fayda veya yanlış yöntem bulgusu yok. Plan §3 karar kuralına göre D06 yapılmadığı için “kullanılabilirlik
doğrulandı” denmez.

| Alan | Değer |
|---|---|
| Dal | `feature/final-plan` (taban `main` `7eb50b0`) |
| Veri paketi | `web/public/data/` (Barcelona B3 `2026-12-19`; diğerleri JSON `generated_at`) |
| Referans | `docs/TESLIM_REFERANSI.md` |
| Prova | `docs/DEMO_AKISI.md` (iki dakika) |

## D01 — Otomatik testler

Komut: `pytest` (tam takım, `pyproject.toml` `-q`). Son koşu bu dalda:

| Sonuç | Sayı |
|---|---:|
| Geçen | 603 |
| Atlanan | 3 |
| Başarısız | 0 |

Atlananlar ve nedeni: `test_barcelona_b2.py` ve `test_barcelona_b5_audit.py` yerel, git dışı gerçek şehir paketi
ister; `test_city_build.py` yalnız Windows bellek sayacını sınar. Geçen test sayısı tek başına teslim ölçütü değildir.

A01–A04 ve B01–B11 tekrar testleri: `tests/test_final_reference.py`, `tests/test_final_claims.py`,
`tests/test_method_report.py` (B06), `tests/test_live_platform.py` (B02, B03, B10, B11). C04–C09 karar akışı:
`tests/test_decision_flow.py` (DOM taklidi, `node` gerekir). Eleştiri düzeltmeleri: `tests/test_final_claims.py` görünür tüm sayfa, betik ve veri dosyalarında yasak ifade taraması yapar (O5).

## D02–D04 — Tarayıcı

`CHROME_PATH=<chromium> node tests/final_browser_check.cjs` → `reports/screens/final/final_browser_check.json`.
Headless Chromium, tüm `https://` istekleri engelli (285 istek engellendi), yerel statik sunucu.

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
| D04 390 px: yatay taşma 0 px, düğme klavyeyle odaklanıyor, liste haritanın dışında | Geçti |
| JS istisnası | 0 |

Ekran görüntüleri: `reports/screens/final/index_1280x800.png`, `index_390.png`, `panel_sicak_1280x800.png`,
`panel_sicak_390.png`.

Sınırlar: Harita karoları çevrimdışı yüklenmez (OSM karosu yok, veri katmanları görünür). D03 canlı motorlu
sunucuyla tekrarlanmadı; bu ortamda Manisa/İstanbul/València şehir paketleri yok. Gerçek Safari/iPhone denenmedi.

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

Madde madde durum ve kanıt `docs/FINAL_GOREV_PLANI.md` içinde. Bu dalda yapılan P1 işleri ana akışı değiştirmez: canlı API kimliği ve hata kodları (E01, H04), aday eleme/sabitleme (E04), bütçe eğrisi (E05–E06), koruma etkinliği (E02–E03), duyarlılık (E09), ufuk sınaması (G01), paket kaydı (H02), envanter (H08). P2 pilot adımları `docs/PILOT_PROTOKOLU.md`.

## D05 — Belgeler

README başına final akış notu, `docs/DEMO_AKISI.md` yeni iki dakikalık prova (eski metin tarihsel bölümde),
MVP.md'ye final belge bağlantıları eklendi. Eski raporlar değiştirilmedi.

## D06 — Kullanıcı doğrulaması

**Açık.** Projeyi tanımayan bir katılımcıyla iki dakikalık görev yapılmadı (bu ortamda katılımcı yok). Ekip
yapmalı: katılımcı yardım almadan ilk adayı, plan farkını, kalan açığı ve bir sınırlamayı söyleyebilmeli.

## D07 — Prova ve çevrimdışı yedek

Çevrimdışı yedek: `python -m http.server -d web 8080`; tarayıcı denetimi bu modda geçti. İki dakikalık sözlü
prova ekip tarafından yapılmalı ve süresi bu dosyaya eklenmeli.
