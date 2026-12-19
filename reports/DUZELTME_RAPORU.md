# Resilience Atlas — Düzeltme Turu Raporu (D1–D5)

- **Branch:** `fix/algoritma-demo` (taban: `feature/urun-hackathon` @ `82faafc`)
- **Tarih:** 19 Aralık 2026 (Europe/Istanbul)
- **Kapsam:** Bağımsız incelemede tespit edilen algoritma isim sızıntısı, dar ikili ileri bakış, Atlasova tek tip maliyetleri, yöntem başarısı ölçümü, arayüz/güncellik/ondalık düzeltmeleri ve tüm 6 şehrin yeniden üretimi (D1–D5).
- **Korunan sınırlar:** `configs/istanbul_kadikoy_uskudar.yaml`, `data/inputs/istanbul*` ve ekip arkadaşına ait `reports/istanbul_kadikoy_uskudar/` içerik olarak değiştirilmedi; yalnız yeni algoritmayla yeniden koşulup export edildi. `main`'e push, force-push, PR, merge ve deploy yapılmadı.

---

## 1. D1–D5 Durum Özeti (Yapılan / Küçültülen / Yapılmayan)

| Blok | Durum | Yapılanlar | Küçültülen / Yapılmayan ve Nedeni | Commit |
|---|---|---|---|---|
| **D1 · Algoritma ve adil baseline** | Tamam | `resilience/search.py`: ad-nötr deterministik eşitlik bozma (`tie_key = sha256(id)`); her greedy adımında en iyi tek aday ile kısa listenin ilk `K=12` adayından en iyi çiftin (`kazanç/maliyet`) kıyası; opsiyonel `step_group` etiketi; zaman aşımında tek adıma güvenli dönüş (`pair_lookahead_time_budget_fallback`); tek adımlı pozitif kazanç varken ikili ileri bakışı süre bütçesinin en fazla `%35`'iyle sınırlayan koruyucu (`pair_time_fraction = 0,35` — İstanbul `b=10` açlık regresyonunu önledi); greedy sonrası 1-değişim yerel iyileştirme (`_local_swap_improve`). `flood_opt.py`, `coverage_opt.py`, `earthquake.py` (`_RobustSearch.lookahead = 2`), `action_plan.py` ve `reports/final/assumptions.md` güncellendi. `tests/test_search_fairness.py` (8 test) eklendi. | Greedy için optimum garantisi verilmez; 2+ tesisin eşzamanlı değişimini gerektiren kaplama/çakışma durumları 1-değişim kapsamı dışındadır (`synthetic_grid/heat` `thr=10, b=5` satırında %5,24 tam arama farkı — §2'de açıkça raporlandı). | `d7f309f` + D5 (`pair_time_fraction`) |
| **D2 · Atlasova maliyetleri ve vaka anlatımı** | Tamam | Belgelenmiş sentetik maliyet tablosu (`data/fixtures/atlasova/inputs/intervention_costs.csv`, `SYNTHETIC`): köprü = 3, yaklaşım yolu = 1, iç sokak = 1, hastane geçici erişim = 4; bütçe ızgarası `[0, 2, 4, 6, 8, 10]` (varsayılan `4`). Aday kimlikleri ad-nötrleştirildi (`ATL-S001..`, `ATL-H001..`, `ATL-C001..`, `ATL-W001..`, `ATL-G001..`) ve okunur `label` ayrı alanda korundu. Dayanak kartında maliyet tablosu gösteriliyor. A3 deprem çok kötü varyantına Eski Merkez dar sokak moloz kapanması eklenerek A1 çok kötüden ayrıştırıldı (`13.521` vs `15.004`) ve `ATL-H003` devre dışı durumu kartta + "Nasıl hesaplandı?" panelinde açıkça `"senaryo varsayımı (yapısal model çıktısı değil)"` olarak yazıldı. | — | `318d2b6` |
| **D3 · Yöntem başarısı ölçümü** | Tamam | `scripts/method_report.py` tüm export'lardaki bütçe > 0 plan satırlarından ve tahmin sınamalarından `reports/YONTEM_BASARI.md` ve şema-doğrulanmış `web/public/data/method_report.json` (`web/schema/method_report.schema.json`) üretir. `#kaynaklar` sekmesine optimizasyon + tahmin tabloları ve zorunlu *"Model içi kıyas: aynı varsayımlar altında yöntemler arası fark. Gerçek olayla dış doğrulama değildir."* uyarısı eklendi; aynı uyarı her sayfadaki *"Aynı bütçe ve aday havuzuyla yöntem kıyası"* tablosunun altına da eklendi. `tests/test_method_report.py` eklendi. | TimesFM satırı gerçek koşu olmadığı için kural gereği eklenmedi (`timesfm_ran: true` kapısı korunur). | `92c279a` |
| **D4 · Arayüz düzeltmeleri** | Tamam | Mor `SENTETİK GÖSTERİM` bandı yalnız sentetik içerikte görünür; `#kanit` sayfasında seçili şehirden bağımsız gizlidir. İlk ziyarette rehber tek satırlık daraltılmış şerit olarak açılır (`Rehberi aç` tercihi `localStorage`'da, klavye erişimi korunur) ve üst boşluklar sıkıştırılarak 1280×800 masaüstünde harita + üst KPI'ların tamamı kaydırmadan görünür hale getirildi. Tüm export'larda (Cape Town ve Noto kartları dahil) ve arayüzde Türkçe ondalık virgül/binlik nokta sağlandı ve testle korundu. Tüm kanıt kartlarına `latest_observation` ve `"N ay önce"` güncellik etiketi eklendi. | — | `00ecad2` + D5 (`noto.json` TR ondalık) |
| **D5 · Yeniden üretim, belgeler ve doğrulama** | Tamam | 6 şehrin tamamı (`atlasova`, `valencia_south`, `manisa_center`, `istanbul_kadikoy_uskudar`, `synthetic_grid`, `tiny_city`) yeni algoritmayla yeniden koşuldu ve export edildi; `build_evidence.py` ve `method_report.py` yenilendi. `README.md`, `docs/DEMO_AKISI.md` (València 15 dk demo adımı eklendi), `docs/URUN_PLANI.md`, `reports/VALENCIA_GERCEK_KOSU.md`, `reports/MANISA_GERCEK_KOSU.md`, `reports/FINAL_REPORT.md`, `reports/URUN_HACKATHON_RAPORU.md` güncellendi. 9 görünümde (1280×800 + 390 px, port 8080) gerçek Chrome doğrulaması ve `392 passed, 1 skipped` test sonucuyla tamamlandı. | `docs/archive/` ve eski benchmark CSV'leri tarihsel kayıt olarak bırakıldı. | Bu commit (`git log -1`) |

---

## 2. Algoritma Değişikliğinin Etkisi (Eski → Yeni Tablo)

### 2.1 Gerçek Şehirler (València, Manisa, İstanbul · 84 bütçe > 0 satır, **0 regresyon**)

İstanbul ilk D5 denemesinde `b=10` satırlarında ikili ileri bakışın 90 sn'lik süre bütçesini tüketip tek adımlı greedy'yi erken kesmesi nedeniyle küçük bir düşüş (ör. `5.914 → 5.605`) yakalandı; `resilience/search.py`'ye eklenen `pair_time_fraction = 0,35` koruyucusuyla bu sorun giderildi ve tüm gerçek şehirlerde **0 greedy regresyonu** doğrulandı.

| Şehir / Senaryo | Eşik / Bütçe | Kayıp (kişi) | Greedy (Eski → Yeni) | Rastgele Ort. (Yeni) | En Ucuz (Yeni) | Geri Kazanım % (Eski → Yeni) |
|---|---|---:|---:|---:|---:|---:|
| **València · sel** (`medium`) | 15 dk / b=3 | 148.108 | 40.525 → **43.350** (+2.825) | 4.931 | 0 | %27,4 → **%29,3** |
| **València · sel** (`medium`) | 15 dk / b=5 | 148.108 | 43.350 → **43.616** (+266) | 1.815 | 16.342 | %29,3 → **%29,4** |
| **València · sel** (`medium`) | 15 dk / b=10 | 148.108 | 44.493 → **44.493** | 3.377 | 40.525 | %30,0 → %30,0 |
| **València · sel** (`medium`) | 30 dk / b=3 | 82.192 | 37.236 → **37.251** (+15) | 4.959 | 0 | %45,3 → %45,3 |
| **València · sel** (`medium`, varsayılan) | 30 dk / b=5 | 82.192 | 37.547 → **37.562** (+15) | 1.872 | 16.342 | %45,7 → %45,7 |
| **València · sel** (`medium`) | 30 dk / b=10 | 82.192 | 38.449 → **38.449** | 3.457 | 37.236 | %46,8 → %46,8 |
| **València · sel** (`medium`) | 60 dk / b=10 | 82.192 | 38.449 → **39.271** (+822) | 5.691 | 37.236 | %46,8 → **%47,8** |
| **València · su dağıtımı** | 15 dk / b=5 | — | 251.731 → **258.247** (+6.516) | 180.478 | 189.129 | — |
| **València · sıcak hava** | 15 dk / b=10 | — | 369.846 → **374.622** (+4.776) | 259.099 | 240.408 | — |
| **Manisa · deprem** (`M6,5 Manisa Fayı`) | 30 dk / b=5 | 5.312 | 670 → **670** | 78 | 6 | %12,6 → %12,6 |
| **Manisa · deprem** (`M6,5 Manisa Fayı`) | 30 dk / b=10 | 5.312 | 1.590 → **1.590** | 269 | 298 | %29,9 → %29,9 |
| **Manisa · deprem** (`M6,8 Gediz doğu`) | 30 dk / b=5 / 10 | 3.696 | 866 / 1.257 → **866 / 1.257** | 59 / 285 | 90 / 90 | %23,4 / %34,0 |
| **Manisa · su dağıtımı** | 15 dk / b=3 / 5 | — | 121.421 / 160.499 → **136.554 / 168.404** | 96.464 / 125.028 | 81.297 / 86.001 | — |
| **İstanbul · deprem** (`Mw 7,5 İBB bina katı`) | 15 dk / b=5 / 10 | 545.441 | 3.830 / 5.914 → **3.830 / 5.914** | 962 / 2.476 | 1.838 / 3.581 | %0,7 / %1,1 |
| **İstanbul · deprem** (`Mw 7,5 yalnız GMPE`) | 15 dk / b=5 / 10 | 53.748 | 4.904 / 6.936 → **4.904 / 6.936** | 1.208 / 2.155 | 2.870 / 3.511 | %9,1 / %12,9 |
| **İstanbul · su dağıtımı** | 15 dk / b=10 | — | 439.158 → **445.617** (+6.459) | 304.250 | 326.756 | — |
| **İstanbul · sıcak hava** | 15 dk / b=10 | — | 477.875 → **482.796** (+4.921) | 368.646 | 296.899 | — |

### 2.2 Atlasova (`SYNTHETIC` · D1 algoritması + D2 gerçekçi maliyet tablosu)

Önceki turda tüm segmentler maliyet=1 olduğundan alfabetik kimlik sızıntısıyla `en ucuz önce` tesadüfen `atl_bridge_kuzey + atl_ova_yaklasim` çiftini seçiyor, dar ileri bakışlı greedy ise `a1_sel_cok_kotu` bütçe 2–3 satırlarında en ucuzun ve tam aramanın gerisinde kalıyordu (`5 dk b=2: 112 vs 1.084`; `10 dk b=2: 8.379 vs 10.039`; ortalama tam arama farkı `%10,2`).

D1 + D2 sonrasında (köprü=3, yaklaşım=1, sokak=1; bütçe ızgarası `0, 2, 4, 6, 8, 10`; ad-nötr ID + `sha256(id)` tie-break):

| Atlasova Senaryosu | Eşik / Bütçe | Kayıp (kişi) | Greedy | Rastgele Ort. | En Ucuz | Tam Arama | Tam Arama Farkı | Geri Kazanım % |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| **A1 Sel · Orta** (seri darboğaz) | 10 dk / b=2 | 10.039 | **0** | 0 | 0 | 0 | %0,0 | %0,0 |
| **A1 Sel · Orta** (seri darboğaz) | 10 dk / b=4 | 10.039 | **10.039** (`pair_1`) | 0 | 0 | 10.039 | %0,0 | %100,0 |
| **A1 Sel · Çok kötü** | 5 dk / b=4 | 9.463 | **1.084** | 11 | 0 | 1.084 | %0,0 | %11,5 |
| **A1 Sel · Çok kötü** | 5 dk / b=8 | 9.463 | **1.196** | 467 | 0 | 1.196 | %0,0 | %12,6 |
| **A1 Sel · Çok kötü** | 10 dk / b=4 | 18.418 | **10.039** (`pair_swap_1`) | 838 | 0 | 10.039 | %0,0 | %54,5 |
| **A1 Sel · Çok kötü** | 10 dk / b=8 | 18.418 | **18.418** (`pair_1`) | 6.529 | 0 | 18.418 | %0,0 | %100,0 |
| **A3 Deprem · Çok kötü** (`dis=13.521`) | 10 dk / b=2 / 4 / 10 | 19.901 | **1.984 / 3.489 / 8.530** | 103 / 193 / 1.226 | 681 / 747 / 1.611 | — (>12 aday) | — | %10,0 / %17,5 / %42,9 |

### 2.3 Greedy'nin Geride Kaldığı Satırlar (6 Şehir, 224 Bütçe > 0 Satır)
- **Baseline kıyası (rastgele ort. ve en ucuz önce):** **0 / 224** satırda greedy geride kaldı (tüm 224/224 satırda `greedy ≥ rastgele` ve `greedy ≥ en ucuz`; kapsama ailelerinde optimize edilen ağırlıklı öncelik birimi üzerinden).
- **Tam arama kıyası (tüm şehirlerde tam arama tamamlanan satırlar):**
  - Atlasova (80/80 satır), Manisa (12/12 satır), `tiny_city` (6/6 satır): **%0,0 fark**.
  - `synthetic_grid`: yalnızca 2 satırda sıfır olmayan fark var (ikisinde de greedy tüm baseline'ların üzerinde):
    1. `synthetic_grid / greening` (`thr=5 dk, b=5`): greedy `972,1` vs tam arama `984,8` (**%1,30 fark**).
    2. `synthetic_grid / heat` (`thr=10 dk, b=5`): greedy `9.970,3` vs tam arama `10.521,3` (**%5,24 fark** — örtüşen aday kümelerinde 2 tesisin aynı anda değiştirilmesini gerektirdiğinden 1-değişim yerel arama kapsamında yakalanmaz; greedy optimum garantisi iddia edilmez).

### 2.4 Belgelerde Güncellenen Eski → Yeni Değerler
- `README.md`, `docs/URUN_PLANI.md`, `docs/DEMO_AKISI.md`, `reports/VALENCIA_GERCEK_KOSU.md`, `reports/FINAL_REPORT.md`, `reports/URUN_HACKATHON_RAPORU.md`:
  - València 30 dk `b=5`: `+37.547` → **`+37.562`** (plan sonrası `660.006` → **`660.021`**; ilk adım `Carrer d'Alacant onarımı`); `b=10` `+38.449` değişmedi; `15 dk b=5` `+43.616` (`kayıp 148.108`) eklendi.
  - Atlasova A1 orta bütçe eşiği `1 → 3` yerine yeni sentetik maliyetlerle **`2 → 4`** (`0 → +10.039`); A1 çok kötü `2 → 5` yerine **`4 → 8`** (`+10.039 → +18.418`); A3 çok kötü kayıp sonrası erişen `15.004` → **`13.521`**.
  - Manisa M6,5 (`+670 / +1.590`) ve İstanbul Mw 7,5 (`+3.830 / +5.914`) greedy değerleri değişmedi (rastgele/en ucuz SHA-256 tie-break sütunları güncellendi).

---

## 3. `YONTEM_BASARI.md` Özeti

> **Model içi kıyas: aynı varsayımlar altında yöntemler arası fark. Gerçek olayla dış doğrulama değildir.**

Tam tablo: [`reports/YONTEM_BASARI.md`](YONTEM_BASARI.md) ve [`web/public/data/method_report.json`](../web/public/data/method_report.json) (`#kaynaklar` sekmesinde canlı tablo).

- **Optimizasyon (21 şehir × tehlike satırı, toplam 224 bütçe > 0 satır, 0 zaman aşımı):**
  - `Greedy ≥ Rastgele`: **224/224 (%100)** · `Greedy ≥ En ucuz`: **224/224 (%100)**.
  - Rastgeleye medyan kat: València sel **10,51×** (medyan kayıp geri kazanımı %37,7), Atlasova deprem **7,27×** (%40,6), Manisa deprem **7,05×** (%5,6), İstanbul deprem **3,35×** (%5,7), Atlasova sel **2,73×** (%54,5).
- **Tahmin sınaması (7 kayan başlangıç satırı, yalnız baseline — TimesFM koşulmadı):**
  - Cape Town Big-6 baraj (36 ay): `persistence_seasonal` MAE **4,65**, sMAPE **%5,5** (34 başlangıç).
  - Cape Town Big-6 baraj (108 ay · 2017–2018 krizi): `persistence_seasonal` MAE **4,87**, sMAPE **%8,8**, alarm yakalama **%76,2**, yanlış alarm **%15,8** (106 başlangıç).
  - València / Manisa / İstanbul ERA5 aylık yağış: `climatology` MAE **32,46 / 29,54 / 28,29 mm** (34 başlangıç).

---

## 4. Test Sayısı ve Gerçek Tarayıcı Doğrulaması

### 4.1 Otomatik Testler
```text
pytest -q -o addopts=""
392 passed, 1 skipped
```
- Korunan `tiny_city` sözleşmesi: 360 / 350 / 10; 300 sn'de 250 → 170 → `BC` ile 250.
- Yeni test dosyaları/eklemeleri: `tests/test_search_fairness.py` (8 test: ad-nötr yeniden adlandırma değişmezliği, seri çift, 1-değişim, zaman aşımı fallback, `pair_time_fraction` açlık koruyucusu, Atlasova 90 satır adillik ve %5 tam arama sınırı), `tests/test_method_report.py` (2 test), `tests/test_web_site.py` (TR ondalık, güncellik ve `#kanit` bant gizleme testi).

### 4.2 Gerçek Tarayıcı Doğrulaması (Headless Chrome CDP, `http://127.0.0.1:8080`)
Tüm 9 görünümde `overflow = false`, `undefined = false`, `NaN = false`, İngilizce ondalık = **0**, konsol/JS hatası = **0**:

| Görünüm | Boyut | Yatay Taşma | Sentetik Bant | Öne Çıkan Kontrol | Ekran Görüntüsü |
|---|---|---|---|---|---|
| Atlasova A1 Orta (ilk ziyaret) | 1280×800 | Yok (1265/1280) | Görünür ✓ | Rehber tek satır (`60 px`), KPI üstü `471 px` & harita üstü `516 px` — **kaydırmadan ilk ekranda** ✓ | `reports/screens/d5_atlasova_orta_1280x800.png` (130 KB) |
| Atlasova A1 Çok kötü (b=8) | 1280×800 | Yok (1265/1280) | Görünür ✓ | `ATL-H003` devre dışı uyarısı, `+18.418` | `reports/screens/d5_atlasova_cok_kotu_1280x800.png` (134 KB) |
| València sel (15 dk, b=5) | 1280×800 | Yok (1265/1280) | Gizli ✓ | Kayıp `148.108`, greedy `+43.616` | `reports/screens/d5_valencia_15dk_1280x800.png` (534 KB) |
| València sel (30 dk, b=5) | 1280×800 | Yok (1265/1280) | Gizli ✓ | Kayıp `82.192`, greedy `+37.562` | `reports/screens/d5_valencia_30dk_1280x800.png` (535 KB) |
| Manisa deprem M6,5 (b=10) | 1280×800 | Yok (1265/1280) | Gizli ✓ | Kayıp `5.312`, greedy `+1.590` | `reports/screens/d5_manisa_m65_1280x800.png` (358 KB) |
| Gerçek şehirlerden kanıt (`city=atlasova#kanit`) | 1280×800 | Yok (1265/1280) | **Gizli ✓** | Atlasova seçiliyken bant gizli; `Son gözlem` + `N ay önce` görünür | `reports/screens/d5_kanit_1280x800.png` (269 KB) |
| Yöntem başarısı (`#kaynaklar`) | 1280×800 | Yok (1265/1280) | Görünür ✓ | Zorunlu *"Model içi kıyas"* uyarısı ve tüm satırlar TR ondalık | `reports/screens/d5_yontem_basari_1280x800.png` (124 KB) |
| Atlasova mobil | 390×844 | Yok (390/390) | Görünür ✓ | Taşma yok, seçiciler kullanılabilir | `reports/screens/d5_atlasova_390.png` (81 KB) |
| Gerçek şehirlerden kanıt mobil | 390×844 | Yok (390/390) | **Gizli ✓** | Taşma yok, bant gizli | `reports/screens/d5_kanit_390.png` (91 KB) |

---

## 5. Açık Riskler ve Ekibe Kalanlar

1. **TimesFM gerçek koşusu (ekip arkadaşının PC'si):** `docs/TIMESFM_DEVIR.md` tek komut zinciriyle Cape Town Big-6 doluluk serisi (asıl hedef) + València/Manisa ERA5 aylık yağış serileri koşulup JSON çıktıları döndürüldüğünde, `scripts/build_evidence.py` ve `scripts/method_report.py` `timesfm_ran: true` kapısıyla sonuçları otomatik bağlar.
2. **Barcelona serinleme erişim koşusu:** Serinleme merkezleri CSV kaynağı HTTP 403 döndürdüğünden kart şu an *"tesis verisi bekleniyor"* durumundadır; ekip arkadaşının Barcelona erişim çıktısı aynı `evidence.schema.json` şemasıyla bağlanabilir.
3. **Manisa `su_kaynaklari.csv` / MASKİ kuyu serisi:** Önceki arşivde yanlış dosya gelen `su_kaynaklari.csv` güncellenebilir; yeraltı kuyu seviyesi zaman serisi yoksa Manisa kuraklık modülü dürüst biçimde `DEGRADED (yalnız yağış)` ve `"Alarm zamanı hesaplanamadı"` olarak kalır.
4. **Model içi sınırlar (sunumda vurgulanacak):** Deprem GMPE/kırılganlık ve moloz katsayıları gösterim amaçlıdır (kalibre değil); València sel yol kapanmaları retrospektif kesişim varsayımıdır; `YONTEM_BASARI.md` sayıları model içi kıyastır, gerçek olayla dış doğrulama değildir; OSM altlık karoları internet ister (kesilirse vektör katmanları altlıksız çizilir).
