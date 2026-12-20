# Eleştirmen incelemesi — `feature/final-plan` (`793aa96`)

**Özet:** Ana karar akışı (ana sayfa → panel Barcelona → bütçe/amaç → yazdırma) sağlam ve sayılar referansla tutuyor.
Ama “bitti” dediğim üç maddede açık var: **D03 aslında geçmiyor**, **B11 ve B02 metinleri sitenin başka sayfalarında
duruyor**. Jüri bunları stüdyo, şehirler, yöntem ve öngörü sayfalarında görebilir. Bu turda kod düzeltmedim.

Yeniden koşum (bu inceleme): `pytest` 599 test, 596 geçti, 3 atlandı, 0 hata. Çevrimdışı tarayıcı denetimi 10/10.
Ek olarak 15 sayfa çevrimdışı tarandı (`/tmp` taraması): JS hatası 0, yatay taşma yok.

## Düzeltme durumu (20 Aralık, kod dondurmadan önce)

Tüm bulgular `feature/final-plan` dalında düzeltildi. Son koşu: `pytest` 603 geçti, 3 atlandı, 0 hata; tarayıcı
denetimi 11/11 (yeni D3 kontrolü dahil); 15 sayfa taramasında JS hatası 0.

| Bulgu | Düzeltme | Commit |
|---|---|---|
| K1 | Başarısız şehir yüklemesinde seçici geri alınır, hata mesajı çıkar; sıkı kontrol eski kodda düşüyor | `72a2543` |
| Y1–Y5 | Saha emri, önleyici yatırım, canlı stüdyo ifadeleri kaldırıldı; stüdyo Mod 1 “olay sonrası onarım sırası (hazır plan)”; şehir kartında hava bilgisi kayıtlı ve tarihli | `ff0d6df` |
| O1 | A02 planda kısmi işaretlendi | bu belgeyle |
| O2 | Platform özeti, hazırlık kartları, ana sayfa ve öngörü sayıları veriden okunuyor | `e710011` |
| O3 | Süre azalması için “tasarruf” kullanılmıyor | `ff0d6df` |
| O4 | Paketsiz şehirde canlı ekip düğmesi gösterilmiyor | `e710011` |
| O5 | Görünür tüm kaynaklarda yasak ifade taraması | `8bc57c2` |
| O6 | Eski paket kaydı testi düşürmez, uyarı verir | `565ca66` |
| O7 | Zorunlu adaylı plan çıktısında alanlar tutarlı | `e6625ec` |
| D1–D6 | Panel menüsü, Ctrl+P özeti, harita → liste seçimi, MISSING sekmesi işaretli, ölü kod, TimesFM genellemesi | `b32688d` |

Kalan sınır: D03 canlı motorlu sunucuda tekrarlanamadı (bu ortamda Manisa, İstanbul ve València paketleri yok).

## Kritik

**K1 — D03 geçmiyor; başarısız istekte ekran yanlış şehirde kalıyor.** Panelde Barcelona açıkken Manisa seçilir ve
`manisa_center/city.json` isteği başarısız olursa: seçici “Manisa”, adres `city=barcelona_ciutat_vella`, sayfa hâlâ
Barcelona sonuçlarını (`#reg-kpis`) gösteriyor, hata mesajı yok. Plan §3 karar kuralı: “yanlış şehir … varsa final
hazır değil.” `tests/final_browser_check.cjs` içindeki kontrol koşulu (`!Ciutat Vella || okunamadı || Manisa`) neredeyse
her zaman doğru, yani test bu hatayı yakalamıyor; `TESLIM_KARARI.md` ve plandaki “D03 kısmi/geçti” yanlış.
Statik demoda istek nadiren düşer, ama madde “bitti” sayılamaz.
*Öneri:* `selectCity` hata dalında seçiciyi eski şehre döndür veya sayfayı “okunamadı” mesajıyla temizle; kontrolü
`select == url.city` ve “Barcelona KPI yok” olarak sıkılaştır.

## Yüksek

**Y1 — B11 artıkları: “saha emri” hâlâ yazıyor.** `web/yontem.html`: “… QGIS GeoJSON ve PDF saha emri üretir.”
`web/sehirler.html` girişi: “… ekip vardiyasını oynatıp saha emrini indirin.” B11 “bitti” işaretli.

**Y2 — B02 ile çelişen “önleyici yatırım” anlatısı.** `web/ongoru.html`/`ongoru.js`: “Önleyici Yatırım Kanıtı”,
“Afet öncesi güçlendirme neden afet sonrası onarımdan üstündür?”, “köprü yükseltme ve hastane bariyeri yatırımının …
erişim kaybını nasıl sıfırladığını”. Aynı kartın altında yeni metin “mevcut koruma varsayımı, yeni yatırım değildir”
diyor; iki metin yan yana çelişiyor. `hakkinda.html`: “… 1× ve 2× stres testiyle kanıtlar.”

**Y3 — Stüdyo onarım planını “afet öncesi yatırım” diye etiketliyor.** `plan.html` Mod 1: “Afet Öncesi Hazırlık &
Önleyici Yatırım”, “Hazırlık / Yatırım Bütçesi”, liste başlığı “Afet öncesi öncelikli güçlendirme / koruma
yatırımları”. Gösterilen adımlar ise hazır planın **olay sonrası onarım** sırası (Manisa: 345.241 → 345.910). Jüri
“önleyici yatırımın etkisi” diye okur; model bunu ölçmüyor (E02/E03 yalnız canlı API'de).

**Y4 — Hazır seçim hâlâ “canlı” diye sunuluyor.** Plan §1: “Hazır senaryo seçimi canlı optimizasyon diye
sunulmasın.” Kalanlar: stüdyo başlığı “Canlı Karar ve Hazırlık Stüdyosu”, `sehirler.html`/`atlasova.html` düğmesi
“Canlı Stüdyoda Test Et →”, altbilgilerde “Canlı Stüdyo”.

**Y5 — Şehirler sayfasında kayıtlı hava verisi tarihsiz.** València kartında “Normal takip / 20,8 °C · 5 gün yağış
0,4 mm” anlık gibi duruyor; tarih ve “kayıtlı” etiketi yok. B10 (“eski telemetri canlı görünmesin”) bu yüzeyde eksik.

## Orta

**O1 — A02 “aynı kaynak” tam değil.** Ekran `results.json`, `plans.json` yalnız nüfus planlarını taşıyor (ısı planı
yok). Test ortak planların eşit olduğunu doğruluyor; madde “bitti” değil “kısmi” olmalı.

**O2 — Sabit sayılar sürüyor (B05, B08 kapsamı).** `platform_summary.json`: 5 şehir, 4 afet, 959 mahalle, 316 ay elle
yazılı. `preparedness.py`: İstanbul “10× artarak 545.441”, “53.748”, València “2.951” sabit. `ongoru.js`: “~3× artış”,
“155 belediye kaynaklı”. Ana sayfa kartı: “Isı hedefinde **bir** yer değişir” metni veri değişse de “bir” der.

**O3 — “Tasarruf” sözcüğü süre azalması için kullanılıyor.** Stüdyo kriz modu “kişi-dakika tasarruf”, şehirler
sayfası “18.266 kişi-dk” yanında. B03 parayı kaldırdı, ama “tasarruf” kelimesi jüriye para çağrıştırır; “rota süresi
azalması” daha doğru.

**O4 — B10 yarım: şehirler sayfasında canlı ekip düğmesi paket kontrolü yapmıyor.** `site.js` `liveCtrlHtml`
`engineState.live` kullanıyor; sunucu açık, Manisa paketi yokken “Canlı Yeniden Çizelgele” 409 ile hata verir.

**O5 — B01/B04/B11 testleri davranış değil metin arıyor.** `tests/test_final_claims.py` çoğunlukla JS kaynağında dize
arar. Y1–Y4 bu yüzden kaçtı. Sayfa taraması (render edilmiş metinde yasak ifade listesi) eklenmeli.

**O6 — `test_package_registry.py` teslim sabahı kırılgan.** Ekipten biri `web/public/data` altında tek dosya
yeniden üretirse test kırılır. Ya kayıt yeniden üretilmeli ya da test yalnız uyarı vermeli.

**O7 — E04 sabitleme çıktısı tutarsız alanlar içeriyor.** Zorunlu adımlarda yalnız sonuncusunda `gain_pop_est` var;
`comparisons` kalan bütçeye, `spent_units` toplam bütçeye ait. Arayüz kullanmıyor, ama API okuyan yanılır.

## Düşük

- **D1** Panel başlığı eski menüyü taşıyor (“Öngörü & TimesFM 2.5”, “Hazırlık Stüdyosu”, “Ana site”); C03 sırası panelde yok.
- **D2** Yazdırma yalnız düğmeyle tek sayfa; Ctrl+P tüm paneli çok sayfa basar.
- **D3** Haritadan tıklama listeyi seçmiyor (yalnız liste → harita, C06'nın yarısı).
- **D4** MISSING sekmeleri gizleniyor; AGENTS.md “MISSING + neden göster” der. Doğrudan bağlantıda kutu hâlâ görünüyor.
- **D5** `studio.js` içinde kullanılmayan `STATUS_TEXT`; B01/B04 commit'i B02 sunucu değişikliğini de içeriyor.
- **D6** `hakkinda.html`: “TimesFM 2.5+xreg tüm taban modelleri geride bırakır” yalnız Manisa akış serisi için doğru; genelleme gibi okunuyor.

## Önerilen düzeltme sırası (kod dondurmadan önce)

1. **K1** şehir değişiminde hata dalı + kontrolü sıkılaştır (yaklaşık 20 dk). Karar kuralı bunu istiyor.
2. **Y1, Y2, Y4** metin düzeltmeleri: “saha emri”, “önleyici yatırım kanıtı”, “canlı stüdyo” (yaklaşık 20 dk).
3. **Y3** stüdyo Mod 1 etiketlerini “olay sonrası onarım sırası (hazır plan)” yap (yaklaşık 10 dk).
4. **Y5** şehirler sayfası hava çipine “kayıtlı, tarih” ekle (yaklaşık 10 dk).
5. **O5** render edilmiş sayfalarda yasak ifade taraması testi (yaklaşık 20 dk); 1–4'ü bu test kilitler.
6. **O1** plan durumunu düzelt, **O3** “tasarruf” sözcüğü, **O6** kayıt testinin kırılganlığı.
7. Kalan orta/düşük maddeler finalden sonra.

Demo yalnız ana sayfa → panel → yazdırma → València ile yapılırsa 1–4 jürinin önüne çıkmaz; ama jüri stüdyo veya öngörü
sayfasını açarsa Y2–Y4 ilk görülen çelişkiler olur.
