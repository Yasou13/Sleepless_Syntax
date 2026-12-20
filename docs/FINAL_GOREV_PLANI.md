# Resilience Atlas — Final görev planı

**20 Aralık 2026 · durumlar `feature/final-plan-2` dalına göre güncellendi (önceki referans [main / e5aa333](https://github.com/Yasou13/Sleepless_Syntax/tree/e5aa333))**

Barcelona teknik demosu hazır. Kullanıcı doğrulaması ve belediye pilotu açık. Aşağıdaki sayılar ilk değerlendirmedeki önerileri değil, bu plandaki 71 görevi sayar. Durumlar ilgili sürümün teslim kayıtlarına ve son kontrolde yeniden sınanan maddelere dayanır.

| Öncelik | Bitti [x] | Kısmi [~] | Açık [ ] | Kalan görevler |
|---|---:|---:|---:|---|
| P0 · Final | 29 | 1 | 1 | D07, D06 |
| P1 · Ürün | 27 | 5 | 1 | E07, E08, G01, H03, H07, F10 |
| P2 · Pilot | 0 | 0 | 7 | I01, I02, I03, I04, I05, I06, I07 |
| **Toplam** | **56** | **6** | **9** | **15 iş kaldı** |

### Önce hangi işleri kapatalım?

1. **H04 · Canlı hesapta hatalı girdiler.** Atlasova'da iki istek sunucu hatası verdi. Önce bunları otomatik teste ekleyip açıklamalı 400 yanıtını doğrulayın.
2. **A02 ve D03 · Veri tutarlılığı.** Barcelona ısı planını ortak çıktıya ekleyin. Paketli sunucuda hızlı şehir değişimi ve başarısız istek sırasında şehir adı, harita ve sonuçların birlikte kaldığını doğrulayın.
3. **D06 ve D07 · Sunum.** Projeyi tanımayan biriyle iki dakikalık görevi deneyin. Yardım gereken adımları ve sözlü prova süresini kaydedin.
4. **E01, E02 ve H01 · Hesapların karşılaştırılması.** Hazır planlara yöntem kimliği ekleyin. Yeni yatırımın etkisini ayrı hesaplayın. Aynı girdilerle tarayıcı ve sunucu sonuçlarını karşılaştırın.
5. **E04, F04–F06 · Karar ekranı.** Adayı listeden haritada bulun, eleyin veya sabitleyin. Yeni planı önceki plan ve kullanıcının listesiyle aynı bütçede karşılaştırın.

### 20 Aralık gece turu (`feature/final-plan-2`)

Yukarıdaki 1, 2, 4 ve 5. maddeler kapandı: H04, A02, D03, E01 (Atlasova), E02, H01, E04 ve F04–F06. Ayrıca F02, F03, F07–F09, G02, G03, G05, H05, H06 ve E09 bitti; E07, E08 Atlasova ile, H03 CI tanımıyla, H07 ilk aşamayla kısmi. Aşağıdaki "H04 yeniden açıldı" ve "E02 kısmi" notları bu turdan öncedir; güncel durum görev satırlarındadır. Açık kalanlar insan işi (D06, D07 sözlü prova, F10, I01–I07) veya veri ister (E01, E07, E08 gerçek şehirler; G01 TimesFM).

### Son kontrolde değişen kararlar

**A03 · E01 düzeltmesi öncesindeki ölçüm.** Manisa Merkez, `manisa_m65_manisa_fayi`, 30 dakika, 10 birim, 1× stres, ek önlem yok. Hazır sonuç 19 Aralık tarihli `plans.json` dosyasından, canlı sonuç yerel Manisa paketiyle `POST /api/plan/live` çağrısından alındı.

| Yöntem | Erişimi kaybeden kişi tahmini | Yeniden erişen kişi tahmini | Harcanan birim |
|---|---:|---:|---:|
| Hazır, 10 deprem gerçekleşmesi | 5.312,46 | 1.589,80 | 10,00 |
| Canlı, eşik modeli | 2.501,70 | 2.501,70 | 5,20 |

Önceki canlı eşik modeli %20 altındaki etkiyi dışarıda bırakıyor, %35 ve üzerini kapalı sayıyor ve onarım maliyetini yol uzunluğundan hesaplıyor. Başlangıç kaybı ve maliyetler farklı olduğundan bu iki kazanımla yöntem sıralaması yapılamaz. Güncel canlı hesap standart seçimde hazır planla aynı gerçekleşmeleri kullanıyor. Eşik modeli Ne Olursa? değişikliklerinde ayrı etiketle gösteriliyor. Son kontrol E01 maddesinde.

**H04 yeniden açıldı.** Aşağıdaki gövdeleri ayrı ayrı `POST /api/plan/live` adresine gönderin. Her iki örnekte de varsayılan şehir Atlasova ve tehlike sel.

| JSON gövdesi | Ölçülen HTTP | Kabul koşulu |
|---|---:|---|
| `{"disabled_facility_ids":["UNKNOWN_999"]}` | 500 | 400, `bad_parameter`, bilinmeyen tesis kimliğini belirten mesaj |
| `{"budget":"NaN"}` | 500 | 400, `bad_parameter`, sonlu sayı gerektiğini belirten mesaj |

Geçerli istek 200 dönmeli. Eksik paket ve bilinmeyen senaryo kendi hata kodlarını korumalı. Bu iki örnek mevcut 603 geçen ve 3 atlanan testin dışında ayrıca denendi.

**E02 kısmi.** Mevcut koruma ve onarım ayrımı çalışıyor. `resilience/server.py` içindeki `new_investment` alanları her istekte sıfır. B02'nin sıfır bütçe kontrolü geçerli. E02 için ayrıca bütçenin yettiği ve etkisi bilinen bir yatırım örneğinde pozitif harcama ve beklenen erişim etkisi doğrulanmalı.

## 1. Son değerlendirme ve ürün kararı

**Finalde Barcelona hazır planını kullanın.** Manisa ekranı artık yöntem farkını açıklıyor. Doğrulanmamış tasarruf iddiası kaldırıldı ve şehir paketi denetimi eklendi. Geçersiz girdiler H04'te, gerçek şehir geçişleri D03'te sınandı.

**Dar kapsamlı final, iyi bir hackathon ürünü olabilir.** Jüri, sabit kaynağı iki farklı amaçla dağıtabilmeli, haritada hangi yerin değiştiğini görebilmeli ve seçimin bedelini açıklayabilmeli. Bu deneyim, [MVP'nin hizmet erişimi ve müdahale sırası hedefini](../MVP.md) doğrudan sınar. Belediyede ölçülmüş fayda, gerçek yatırım getirisi ve operasyonel erken uyarı için henüz yeterli kanıt yok.

### Finalde kullanıcının elinde ne olacak?

1. **Tek karar sorusu.** Ciutat Vella'da beş yeni serinleme noktası için hangi yerleri önce inceleyelim?
2. **Etkileşimli karşılaştırma.** Kullanıcı bütçeyi ve hedefi değiştirir. Harita, sıralı aday listesi, ek erişim, alternatifler ve kalan açık birlikte güncellenir.
3. **Toplantıda kullanılabilir bir sayfa.** Seçilen yerler, gerekçe, sonuç, varsayım ve sahada kontrol edilecekler yazdırılabilir. Hazır plan kullanıldığı anlaşılır.
4. **İkinci bir sınama.** València'da önerinin alternatiflerle eşit kaldığı örnek gösterilir. Türkiye örneği sorulursa yöntem etiketiyle Manisa hazır planı açılır. Öngörü sorulursa en iyi basit yöntemle kıyas gösterilir.

### Finalden çıkardığım yük

Önceki plandaki tam stüdyo dönüşümünü, yeni yatırım motorunu ve beş sayfalık PDF'yi final önkoşulu yapmıyorum. Barcelona'nın çalışan ekranı [analist panelinde](../web/panel.html). Ana düğme doğrudan bu örneğe gitsin. Yeni stüdyoya taşımak iki arayüzün farklı sonuç gösterme riskini artırıyor. İlk teslimde mevcut panel ve tarayıcıdan tek sayfa yazdırma yeterli. Hazır senaryo seçimi “canlı optimizasyon” diye sunulmasın.

[MVP takvimi](../MVP.md) 20 Aralık 2026 İstanbul saatiyle 09.00 kod dondurma, 12.00 teslim öngörüyor. Takvim geçerliyse kalan süreyi yeniden hesaplayın. Önceki 12 saatlik tahmini taahhüt saymayın. Son 90 dakikayı doğrulama ve geri dönüşe ayırmayı öneriyorum. Süre yetmezse doğrulanmamış özelliği sunumdan çıkarın. Ana karar akışı geçmiyorsa etkileşimli finali hazır ilan etmeyin.

## 2. Uygulama sırası

| Sıra | İş paketi | Önerilen sorumlu | Çıkış koşulu |
|---|---|---|---|
| 1 | A — Referansı sabitle | Veri ve model | Kabul örnekleri ve veri sürümü kayıtlı |
| 2 | B — Yanlış iddiaları gider | Model ve ürün | Kullanıcının gördüğü her iddia savunulabilir |
| 3 | C — Karar akışını tamamla | Web ve tasarım | Şehirden yazdırılabilir sonuca tek akış |
| 4 | D — Teslimi sına | Tüm ekip | Karar, test ve prova kanıtları kayıtlı |
| 5 | E–H — Ürün geliştirme | İlgili ekip | Finalden sonra ayrı kabul |
| 6 | I — Belediye pilotu | Kurum ve saha uzmanları | Saha kanıtı ve yetkili değerlendirmesi |

A tamamlanınca B ve C paralel yürüyebilir. D için ikisi de gerekir. Her kutunun son cümlesi kabul ölçütüdür. Kapatırken değişiklik veya test bağlantısı, veri sürümü ve sonuç ekleyin. Gizlenen işlevi “düzeltildi” diye kaydetmeyin. Hangi yüzeyden çekildiğini ve kalan işi belirtin.

## 3. P0 — Final için zorunlu işler

### A. Referansı sabitle

- [x] **A01** Teslim sürümünü, veri paketi tarihini ve şehir kapsamını kaydet. Hazır, canlı, sentetik ve kullanılamayan işlemler şehir bazında listelensin. — _Durum: `docs/TESLIM_REFERANSI.md` §A01._
- [x] **A02** Barcelona resmî kayıt senaryosunu 5 dk ve 0, 3, 5 birimde aç. [Plan dosyası](../web/public/data/barcelona_ciutat_vella/scenarios/heat/registry/plans.json), ekran ve aşağıdaki tablo aynı kaynağı kullansın. — _Durum: `plans.json` artık 15 nüfus (uniform, varsayılan) ve 15 ısı odaklı plan taşıyor; panel, plans.json ve tablo aynı kaynak. `tests/test_final_reference.py` iki ağırlığı da sınar._
- [x] **A03** Manisa M6,5, 30 dk, 10 birim, 1× stres, ek önlem yok ayarını iki yöntemle kaydet. Hazır +1.590 ve canlı +2.502 farkının başlangıç kaybı ve maliyet farkıyla birlikte açıklaması bulunsun. — _Durum: İki sonuç ve maliyet farkı yukarıdaki Manisa tablosunda kayıtlı._
- [x] **A04** València merkez ve yüksek etki örneklerini 30 dk, bütçe 10 ile kaydet. Merkezde yaklaşık +12 ile eşitlik, yüksek etkide öneri +335, en ucuz +128 ve rastgele +83 ayrıştırılsın. — _Durum: `tests/test_final_reference.py::test_a04_*`._

#### Barcelona kabul tablosu

| Amaç | Bütçe | Ek erişim, tahmini kişi | Referans ısı puanı kazanımı |
|---|---:|---:|---:|
| Nüfus | 0 | 0 | 0 |
| Nüfus | 3 | 1.423,41 | 1.828,89 |
| Nüfus | 5 | 1.975,79 | 2.538,71 |
| Isı | 5 | 1.952,43 | 2.647,11 |

[Karşılaştırma verisine](../reports/barcelona_ciutat_vella/b3_registry_evidence.md#L36) göre 5 birim nüfus planında yaklaşık 79.641 kişiden 81.617 kişiye çıkılır. Yaklaşık 2.381 kişi hâlâ beş dakika eşiğinin dışında kalır. Rastgele 10 deneme ortalaması +370, en ucuz +391. Her aday bir birim olduğundan “en ucuz” kıyası eşit maliyetlerde kimlik sırasını kullanır. Bunu gerçek fiyat avantajı diye yorumlamayın. Isı hedefine geçişte beş adaydan biri değişir. Yaklaşık 23 kişi daha az ek erişim ve 108,40 puan daha fazla ısı ağırlıklı kazanım görülür. Bu puan sıcaklık düşüşü veya kişi sayısı değildir. Farkları yuvarlamadan önce hesaplayın. Bunlar bu sürümün kontrol değerleri, uygulamaya gömülecek sabitler değildir.

### B. Güveni bozan sonuçları düzelt veya finalden çek

- [x] **B01** [Stüdyoda](../web/studio.js) Manisa ve İstanbul için varsayılanı hazır deprem planı yap. [Canlı eşik modeli](../resilience/server.py#L110) görünürse ayrı ad ve açıklama taşısın. Yöntem sessizce değişmesin. — _Durum: `web/studio.js` yöntem adı; `tests/test_final_claims.py`._
- [x] **B02** Mevcut koruma varsayımını yeni yatırım ve olay sonrası onarımdan ayır. Atlasova A1'de 0 bütçe ve iki açık segmentte +10.039 yalnız mevcut korumaya yazılsın. Yeni harcama ve yeni yatırım etkisi sıfır olsun. — _Durum: `/api/plan/live` existing_protection / new_investment / post_event_repair; `tests/test_live_platform.py`._
- [x] **B03** [Ekonomi kartından](../web/site.js#L451) sabit %95 ve eşdeğer tasarruf iddiasını çıkar. Doğrulanmış tarife yoksa ekranda ve çıktıda yalnız planlama birimi görünsün. — _Durum: `resilience/economics.py`, `web/site.js` planlama birimi kartı._
- [x] **B04** Tam arama atlandıysa “Çalıştırılmadı”, süre bittiyse “Eksik” göster. Yalnız ölçülen sıfır +0 olarak görünsün. Manisa 10 birimle doğrula. — _Durum: `methodRowsHtml` Çalıştırılmadı/Eksik; Manisa 10 birimde tam arama 'Çalıştırılmadı'._
- [x] **B05** [Özet üretimindeki](../scripts/build_live_assets.py#L204) yanlış alan adlarını ve sabit başarı yedeklerini düzelt veya bu göstergeleri yayından çek. 7,1× genel medyan gibi görünmesin. — _Durum: `scripts/build_live_assets.py`, `platform_summary.json` v2; verimlilik katı çekildi._
- [x] **B06** [Yöntem tablosunda](../web/public/data/method_report.json) 138 gerçek şehir senaryosu ile 140 sentetik satırı ayır. İki alternatifi kesin geçen 114 ve 101 satırı eşitliklerden ayırt et. Güncel sunumda eski 266 sayısı kalmasın. — _Durum: `method_report.json` totals_by_kind 138/140, 114/101._
- [x] **B07** Atlasova'yı başlık, harita ve çıktıda sentetik olarak işaretle. “Hayat kurtarıldı”, “kişi korundu” ve kanıtsız “en iyi” ifadeleri yerine ölçülen erişim sonucunu yaz. — _Durum: Atlasova başlık ve stüdyoda sentetik; ifadeler `tests/test_final_claims.py`._
- [x] **B08** [Hazırlık kartlarında](../resilience/preparedness.py#L221) nüfus ve ısı hedeflerini düzelt. Gediz akışının deprem yol sıralamasını belirlediği izlenimi oluşmasın. — _Durum: `resilience/preparedness.py` veri güdümlü kartlar._
- [x] **B09** Öngörüde 3 aylık sınamayı 12 aylık projeksiyondan ayır. València'da Holt-Winters MAE 0,0147 ve TimesFM+xreg 0,0174 birlikte görünsün. Cape Town'da %76,2 yakalama yanında %15,8 yanlış alarm oranı ve tasarruf katsayısının varsayım olduğu yazsın. — _Durum: Öngörü sayfası ve hazırlık kartı; `tests/test_final_claims.py`._
- [x] **B10** Şehir paketi yoksa canlı işlem sunma. Temiz kopyada eksik ağ “hazır plan” olarak açılsın. Eski telemetri kaydı canlı görünmesin. — _Durum: `/api/health` missing_package_cities, 409; şehirler sayfasında paketsiz şehirde canlı ekip düğmesi gizli; kayıtlı telemetri şehir kartında da 'canlı değil' ve tarihli._
- [x] **B11** Kriz modülü erişilebiliyorsa vardiya ekranı ve çıktısına tatbikat taslağı, intikal süresi eksikliği ve saha doğrulaması uyarısı koy. İş emri izlenimi veren çıktıları finalden çek. — _Durum: Tatbikat taslağı uyarısı ve CSV/GeoJSON başlığı; 'Vardiya Emri' yazdırma kaldırıldı._

### C. Web sitesinde tek karar akışı

- [x] **C01** [Ana sayfayı](../web/index.html) tek soruyla aç. “Beş serinleme noktasını nereye kuralım?” sorusu, ilçe, 5 dk yürüme, senaryo etiketi ve “Planı karşılaştır” ilk ekranda görünsün. — _Durum: `web/index.html`; tarayıcı denetimi._
- [x] **C02** Ana düğmeyi `panel.html?city=barcelona_ciutat_vella&case=registry&budget=5&threshold=5#sicak` adresine bağla. İlk açılışta resmî kayıt ve nüfus hedefi seçili olsun. — _Durum: `tests/final_browser_check.cjs` C02._
- [x] **C03** Ana menüde şehirler, planlama, öngörü ve yöntemi öne al. Telemetriyi öngörüye, eğitim örneğini ikincil bağlantıya, ürün bilgisini alt menüye taşı. Eski doğrudan bağlantılar çalışsın. — _Durum: Menü sırası `tests/test_site.py::test_c01_c03_*`._
- [x] **C04** Panelde bütçe, yürüme eşiği ve amaç seçimini sonuçla birlikte göster. 3 → 5 → 0 → 5 geçişlerinde önceki seçimin noktaları ve sayaçları kalmasın. — _Durum: `tests/test_decision_flow.py`, tarayıcı 3/5/0/5._
- [x] **C05** Sonuçta başlangıç, plan sonrası, ek erişim ve kalan açığı birlikte göster. Ağa eşlenmeyen nüfus eşiğin dışında sayılmasın. — _Durum: Panel KPI: başlangıç, plan sonrası, ek erişim, kalan açık, eşlenmeyen ayrı._
- [x] **C06** Aday sırası ile harita seçimini eşleştir. İlk adayın adı, konumu, birim maliyeti ve ek katkısı bulunabilsin. Aynı bütçede amaç değişince değişen yerler işaretlensin. — _Durum: Aday tablosu konum, birim maliyet, katkı, 'değişir'; listeden haritaya ve haritadan listeye seçim._
- [x] **C07** Öneri, rastgele ve en ucuz seçimi aynı eşik ve bütçede göster. Kişi ve ısı puanı farklı sütunlarda olsun. Veri sınırlamalarını sonucun yanına koy. — _Durum: Yöntem kıyası aynı eşik/bütçe, kişi ve ısı puanı ayrı, veri sınırları._
- [x] **C08** Seçili planın yazdırılabilir tek sayfalık özetini hazırla. Beş aday, hedef, bütçe, ek erişim, kalan açık, kaynak tarihi ve saat/kapasite kontrolü A4 önizlemede kesilmesin. — _Durum: A4 tek sayfa (tarayıcı PDF 1 sayfa)._
- [x] **C09** Sonuçtan yöntem ve veri kaynağına erişim sağla. Kullanıcı geri döndüğünde seçtiği senaryoyu kaybetmesin. — _Durum: Yöntem/kaynak bağlantısı; geri dönüşte seçim korunuyor._

### D. Teslim kararı ve kanıt

- [x] **D01** A01–A04 ve B01–B06 için otomatik tekrar testleri ekle. Tam test sonucunda geçen, atlanan ve başarısız kontrolleri ayrı kaydet. — _Durum: `reports/final/TESLIM_KARARI.md` D01._
- [x] **D02** Temiz kopyada dış internet kapalıyken yerel statik sunucuyla C01–C09'u dene. Harita, kıyas ve yazdırma haricî kaynağa ihtiyaç duymasın. — _Durum: `reports/screens/final/final_browser_check.json`._
- [x] **D03** Veri paketli sunucuda aynı seçimi tekrarla. Hızlı şehir değişimi ve başarısız istekten sonra sonuç yanlış şehre taşınmasın. — _Durum: Atlasova kontrolüne ek olarak gerçek Manisa ve İstanbul paketleriyle Chromium'da dört kontrol geçti. İki yönde geç gelen gerçek HTTP 200 önceki şehrin sonucunu ekrana taşımadı. Her iki şehirde kontrollü HTTP 500, hazır kazancı ve müdahale sırasını korudu. [Doğrulama kaydı](../reports/final/HAZIR_CANLI_DOGRULAMA.md)._
- [x] **D04** Masaüstü ve 390 px genişlikte ana akışı kaydet. Klavye odağı, harita dışı liste, taşma ve okunabilirliği kontrol et. İki görünümün ekran görüntüsünü sakla. — _Durum: `reports/screens/final/*_1280x800.png`, `*_390.png`._
- [x] **D05** [README](../README.md), [demo metni](DEMO_AKISI.md) ve MVP'nin eksik belge bağlantılarını güncel teslimle eşleştir. Eski raporları tarihsel kanıt olarak koru. — _Durum: README, `docs/DEMO_AKISI.md`, MVP bağlantıları._
- [ ] **D06** Projeyi tanımayan birine iki dakikalık görev ver. Yardım almadan ilk adayı, plan farkını, kalan açığı ve bir sınırlamayı söyleyebilsin. Katılımcı yoksa kullanıcı doğrulamasını açık bırak. — _Durum: Açık: katılımcıyla görev testi ekipte._
- [~] **D07** Sürüm, kanıt, açık kusurlar ve devre dışı özelliklerle teslim kararını kaydet. İki dakikalık provayı ve çevrimdışı yedeği doğrula. — _Durum: Karar ve çevrimdışı yedek kayıtlı; sözlü iki dakikalık prova ekipte._

**Karar kuralı.** Yanlış şehir, tutarsız bütçe, kaynaksız fayda, yanlış yöntem veya çalışmayan ana akış varsa final hazır değil. Yalnız ek modül başarısızsa onu görünür teslimden çıkarıp ana akışı yeniden sına. D06 yapılmadıysa teknik demo sunulabilir, kullanılabilirlik doğrulandı denemez. Geçen test sayısı tek başına yeterli değildir.

## 4. P1 — Final sonrası ürün çalışmaları

Önce E ile ortak hesaplama kurallarını belirleyin. F ve G bu kuralları kullansın. H'deki yapısal değişiklikleri çalışan akışın karşılaştırma testleri hazır oldukça küçük parçalarla yapın. Yeni klasör açmak kendi başına teslim ölçütü değildir.

### E. Model ve yatırım kararları

- [x] **E01** Hazır ve canlı sonuçlara aynı yöntem, veri sürümü, tohum, eşik, bütçe, aday ve maliyet kimliğini ekle. Aynı kimlikli hesaplar belirlenen sayısal toleransta eşleşsin. — _Durum: Manisa ve İstanbul'da standart canlı hesap hazır planla aynı deprem gerçekleşmeleri, maliyetler ve tohumla çalışıyor. València aynı CEMS AOI03 nüfus ağırlıklarını ve resmî hastaneleri kullanıyor. Manisa 15/15, İstanbul 15/15 ve València 60/60 standart hazır satırı canlı hesapla eşleşti. Kimlikler doğrulanan 90 satıra yazıldı. [Ölçümler](../reports/final/HAZIR_CANLI_DOGRULAMA.md)._
- [x] **E02** Mevcut koruma, yeni yatırım ve olay sonrası onarıma ayrı harcama ve etki alanları ver. Önlenen kayıp ile geri kazanılan erişim iki kez sayılmasın. — _Durum: Yeni yatırım bütçeden ödenir, harcama ve beklenen erişim etkisi ayrı alanlarda; onarım kalan bütçeyle yatırımın açık tuttuğu ağda çalışır (`test_e02_new_investment_is_paid_from_budget_and_not_double_counted`)._
- [x] **E03** Korumanın kısmi başarısını modelle. Etkisiz ve tam etkili önlem uçlarında beklenen referans sonuçlar alınsın. — _Durum: protection_effectiveness; p=0 ve p=1 uç testleri._
- [x] **E04** Aday eleme ve sabitleme ekle. Elenen aday tekrar seçilmesin, zorunlu aday bütçeyi aşıyorsa anlaşılır gerekçe verilsin. — _Durum: Ağda ve ısıda eleme ve sabitleme; bütçeyi aşan sabitleme `PinnedOverBudgetError` ile anlaşılır 400 döner (`test_plan_constraints.py`)._
- [x] **E05** Bütçe–fayda eğrisi üret. Her adımın ek katkısı, birlikte gereken işler ve kullanılmayan bütçe ayrı görülsün. — _Durum: `action_plan.budget_benefit_curve`, `reports/final/BUTCE_EGRILERI.md`._
- [x] **E06** Hedef erişime ulaşan en düşük denenmiş bütçeyi yöntemler arasında karşılaştır. Ulaşılamayan hedefte tasarruf yüzdesi çıkmasın. — _Durum: `action_plan.min_budget_for_target`; ulaşılamayan hedefte yüzde yok._
- [~] **E07** Mahalle sınırlarıyla nüfus hücrelerini eşleştir. Normal, afet sonrası, plan sonrası, kalan açık ve eşlenmeyen nüfus toplamları şehir hesabıyla tutarlı olsun. — _Durum: Atlasova'da çekirdek hücreler mahalle sınırlarına eşlendi; normal, sel sonrası ve plan sonrası mahalle toplamları şehir toplamına eşit (`scripts/district_objectives.py`, `reports/final/MAHALLE_HEDEFLERI.md`, `test_e07_*`). Gerçek şehirler mahalle sınırı verisi bekliyor._
- [~] **E08** Nüfus, en az hizmet alan mahalle ve çoklu senaryo dayanıklılığı hedeflerini karşılaştır. Hedef değişince kazanan ve kaybeden bölgeler görülsün. — _Durum: Atlasova'da nüfus, en az hizmet alan mahalle ve çoklu senaryo dayanıklılığı tam aramayla kıyaslandı; kazanan ve kaybeden mahalleler raporda (`reports/final/MAHALLE_HEDEFLERI.md`, `test_e08_*`). Arayüz görünümü ve gerçek şehirler açık._
- [x] **E09** Düşük, merkezi ve yüksek etkide yol hızı, kapanma ve tesis çalışırlığını değiştir. Aday seçilme sıklığı, sonuç dağılımı ve en kötü kalan açık raporlansın. — _Durum: Atlasova selde yol hızı, kapanma ve tesis çalışırlığı üç düzeyde 27 canlı koşu: seçilme sıklığı, dağılım ve en kötü açık `reports/final/PARAMETRE_TARAMASI.md`. Gerçek şehirler paket kurulunca aynı betikle (`scripts/parameter_sweep.py`)._

### F. Web ve karar çıktıları

- [x] **F01** Şehir kataloğunda Manisa'yı hastane erişimi, Barcelona'yı serinleme, València'yı geçmiş sel, İstanbul'u ağ kırılganlığı ve Cape Town'u rezerv politikasıyla eşleştir. Desteklenmeyen kombinasyonlar seçilemesin. — _Durum: `package_registry.json` primary_decision; MISSING sekmeler seçilemez._
- [x] **F02** Stüdyoda masaüstünde sol girdi, orta harita, sağ karar özeti kur. Mobilde aynı bilgiler sıralı açılsın. Teknik kontroller başlangıçta kapalı olsun. — _Durum: Geniş ekranda girdi, harita ve karar özeti üç sütun; 1280 px altında özet haritanın altında, mobilde aynı sıra. Eşik, stres ve koruma ayarları başta kapalı (`final_browser_check` F02)._
- [x] **F03** Normal, afet ve plan sonrası katmanlarını ortak ölçekle karşılaştır. Isı ve kuraklıkta ilgili hizmete uygun görünüm kullan. 2B varsayılan, 3B isteğe bağlı olsun. — _Durum: Şehirler sayfasında önce, olay sonrası ve plan sonrası erişim aynı tam ölçekte; ısıda yüzey sıcaklığı, öncelik ve yeni noktalar, kuraklıkta baraj grafiği. 2B varsayılan, 3B isteğe bağlı (`final_browser_check` F03)._
- [x] **F04** Adsız yollara yakın kavşak, koordinat ve kalıcı kimlik ekle. Listede seçilen müdahale haritada ve GeoJSON'da aynı varlık olsun. — _Durum: Her yol adımında kendi geometrisinden konum ve 250 m içindeki adlı yol (`scripts/annotate_step_locations.py`); liste, harita, CSV ve GeoJSON aynı kimliği taşır (`test_f04_*`)._
- [x] **F05** E04'ü arayüze bağla. Bir aday reddedildiğinde yeni öneri, gerekçe ve önceki plana göre kayıp aynı ekranda görünsün. — _Durum: Canlı planda her adımda Reddet ve Sabitle; yeni öneri, gerekçe ve önceki plana göre fark aynı ekranda (`test_f05_f06_*`, `live_browser_check`)._
- [x] **F06** Kullanıcının kendi listesini önerilen ve müdahalesiz planlarla karşılaştır. Tüm seçeneklerde aynı bütçe üst sınırı kullanılsın. — _Durum: Kendi liste önerilen plan ve müdahalesiz durumla aynı bütçe üst sınırında kıyaslanır; bütçeyi aşan liste 400 (`test_f05_f06_*`, `live_browser_check`)._
- [x] **F07** Paylaşılabilir bağlantı ve senaryo JSON'una tüm aktif seçimleri ekle. Yeni oturumda aynı plan açılsın veya veri sürümünün değiştiği bildirilsin. — _Durum: Stüdyo adresi ve indirilen JSON tüm seçimleri taşır; bağlantı yeni oturumda aynı canlı planı açar, farklı veri sürümünde uyarı gösterir (`live_browser_check`)._
- [x] **F08** Karar çıktısını yönetici özeti, risk haritası, öncelikler, alternatifler ve sınırlamalarla genişlet. PDF, CSV, GeoJSON ve ekrandaki kimlikler eşleşsin. — _Durum: Stüdyoda yönetici özeti, risk haritası, öncelikler, alternatifler ve sınırlamalar; yazdır/PDF ile harita aynı sayfada. Ekran, CSV ve GeoJSON kimlikleri aynı (`final_browser_check` F08)._
- [x] **F09** Atlasova'da iki bağlantının birlikte neden fayda sağladığını adım adım göster. Öğrenci tek bağlantı ve çift bağlantı sonuçlarını karşılaştırabilsin. — _Durum: Atlasova stüdyosunda hiçbiri, yalnız köprü, yalnız yaklaşım ve ikisi birlikte canlı motorla kıyaslanır, beş adımlık açıklama (`scripts/export_atlasova_pair.py`, `test_f09_*`)._
- [ ] **F10** Öğrenci, öğretmen ve planlamacılarla görev testi yap. Önerilen hedef altı kişiden beşinin iki dakikada kararını gerekçelendirmesi ve kimsenin erişimi kurtarılan hayat sayısı sanmaması. — _Durum: Açık: kullanıcı testi ekipte._

### G. Öngörü ve bilimsel doğrulama

- [~] **G01** TimesFM ve basit yöntemleri aynı geçmiş pencerelerinde 1, 3, 6 ve 12 ay için karşılaştır. Her ufukta hata, örnek sayısı ve en iyi yöntem ayrı verilsin. — _Durum: Basit yöntemler 1/3/6/12 ay `reports/final/ONGORU_UFUKLARI.md`; TimesFM bu ortamda çalışmadı._
- [x] **G02** Tahmin ile gerçekleşeni tarih bazında çiz. Belirsizlik aralığı varsa geçmiş kapsama oranı, yoksa veri kısıtı gösterilsin. — _Durum: Son 36 ayda 1 ve 3 ay ileri tahmin, 10–90% bant ve gerçekleşen tarih bazında; Öngörü sayfasında kapsama oranıyla (`scripts/forecast_vs_actual.py`, `reports/final/TAHMIN_GERCEKLESEN.md`, `test_g02_*`)._
- [x] **G03** Cape Town'da müdahalesiz rezerv ile farklı tasarruf oranlarını karşılaştır. Eşik kaynağı, tahmini tarih, sorumlu ve iptal koşulu kayıtlı olsun. — _Durum: Müdahalesiz ve %10/20/30 tasarruf aynı yağış ve eşikle; karar kaydında eşik kaynağı (proje senaryo eşiği), tahmini eşik ayı, sorumlu ve iptal koşulu, JSON indirme (`final_browser_check` G03). Sorumlu alanı kurumun doldurması gerekir._
- [x] **G04** Her sinyalin etkilediği kararı belgeleyip bir örnekle sına. Doğrulanmış fiziksel ilişki yoksa akış tahmininden yol kapanması türetilmesin. — _Durum: `docs/SINYAL_KARAR.md`, `test_g04_*`._
- [x] **G05** İstasyon sıcaklığı, uydu yüzey sıcaklığı ve erişim ağırlığını ayrı göster. Ağırlık değişince yer seçiminin ne kadar değiştiği raporlansın. — _Durum: Barcelona panelinde istasyon hava sıcaklığı, uydu yüzey sıcaklığı ve erişim ağırlığı ayrı kartlar; her bütçede ağırlığın kaç yeri değiştirdiği tablo (`final_browser_check` G05)._

### H. Altyapı ve repo bakımı

- [x] **H01** Mevcut v2 sözleşmesini koruyarak model → hazır çıktı/API → site → rapor eşleşmesini test et. Tarayıcı ve sunucudaki kuraklık ve maliyet hesapları aynı örnekleri geçsin. — _Durum: Kuraklık politikası 28 örnekte ve planlama birimi ekonomisi tarayıcı ikizleriyle sunucuda aynı (`tests/test_contract_h01.py`, `tests/web_contract.js`)._
- [x] **H02** Şehir paketi, kaynak tarihi, lisans, coğrafi kapsam ve dosya özeti kaydı oluştur. Bir karttan kullanılan veri sürümüne ulaşılabilsin. — _Durum: `web/public/data/package_registry.json`; panel veri sürümü._
- [~] **H03** Temiz kurulumda gerçek şehir verisini edinme veya üretme akışını belgele. Ağsız statik, yerel canlı ve tam veri kontrolleri CI'da ayrı raporlansın. — _Durum: `.github/workflows/ci.yml`: ağsız, yerel canlı ve tam veri ayrı işler. Bu ortamda koşturulmadı; tam veri işi paket üretim adımları eklenene kadar bilerek başarısız._
- [x] **H04** Sağlık yanıtını şehir ve yetenek bazında doğrula. Geçersiz senaryoda ilk dosyaya düşme. Eksik paket ve bozuk parametreler farklı hatalar dönsün. — _Durum: NaN/inf, bilinmeyen tesis ve liste olmayan alanlar 400 `bad_parameter`; eksik paket ve bilinmeyen senaryo kendi kodlarını korur (`test_h04_*`, eski kodda başarısız)._
- [x] **H05** Uzun hesaplar sürerken diğer istekleri ve geç gelen yanıtları sına. İki kullanıcı birbirinin seçim veya sonucunu görmesin. — _Durum: Canlı plan ve ekip hesabı iş parçacığında; aynı olay döngüsünde uzun bir plan sürerken sağlık ve başka kullanıcının planı önce döner, sonuçlar karışmaz (`test_h05_*`, eski kodda başarısız)._
- [x] **H06** `server.py` içindeki şehir, plan, tahmin ve dışa aktarma işlemlerini test kapsamıyla ayır. Mevcut URL ve yanıtlar korunabilsin. — _Durum: `resilience/live_data.py` (şehir ve senaryo yükleme) ve `resilience/live_plan.py` (plan ve ekip hesabı) ayrıldı; `server.py` uç noktalar. URL ve adlar korunur (`test_h06_*`)._
- [~] **H07** `site.js`, `app.js` ve `studio.js` içindeki harita, durum, veri ve sonuç kodunu aşamalı paylaş. Önceki bağlantılar ve çevrimdışı kullanım bozulmasın. — _Durum: İlk aşama: `web/shared.js` ortak `pickPlan`, `esc` ve veri yolu; panel artık eksik bütçede başka eşiğe düşmüyor (`test_h07_*`). Harita ve durum kodunun paylaşımı sonraki aşama._
- [x] **H08** Eski belgeler, günlükler, ekran görüntüleri ve scriptler için bağımlılık envanteri çıkar. Kullanılmayanları gerekçesiyle arşiv adayı yap. Testleri, deney kanıtlarını ve veri üreticilerini koru. — _Durum: `reports/final/ENVANTER.md`; silme yok._
- [x] **H09** Streamlit'in ayrı geliştirici aracı rolünü ve çalıştırma yolunu belgeye işle. Tek güncel başlangıç belgesinden tüm desteklenen modlara erişilsin. — _Durum: `docs/CALISTIRMA_MODLARI.md` Streamlit satırı._

## 5. P2 — Belediye pilotu öncesi

- [ ] **I01** Bir ilçe, bir hizmet, bir karar sahibi belirle. Belediye mevcut önceliklerini model önerisini görmeden kaydetsin. — _Durum: Açık: saha ve kurum çalışması; protokol `docs/PILOT_PROTOKOLU.md`._
- [ ] **I02** İlk beş adayı yerinde incele. Mülkiyet, yetki, saat, kapasite, personel, yaya engeli ve ret gerekçeleri kaydedilsin. — _Durum: Açık: saha ve kurum çalışması; protokol `docs/PILOT_PROTOKOLU.md`._
- [ ] **I03** Önceki olayın kapanma, seyahat ve tesis kayıtlarıyla modeli kalibre et. Ayrı bir olayda hata ve eksik kapsama raporlansın. — _Durum: Açık: saha ve kurum çalışması; protokol `docs/PILOT_PROTOKOLU.md`._
- [ ] **I04** Ekip hareketine depo, intikal, uzmanlık ve güvenli çalışma kısıtları ekle. Ulaşılamayan işe görev atanmasın. — _Durum: Açık: saha ve kurum çalışması; protokol `docs/PILOT_PROTOKOLU.md`._
- [ ] **I05** Yerel keşif, bakım ve birim tarifeleri doğrula. Bütçe aralığı ve dönemi olmadan parasal getiri yayımlanmasın. — _Durum: Açık: saha ve kurum çalışması; protokol `docs/PILOT_PROTOKOLU.md`._
- [ ] **I06** Yetkili onay, veri kullanım izni, kayıt sürümü, güncellik, geri çekme ve kesinti tatbikatını sınayıp kaydet. — _Durum: Açık: saha ve kurum çalışması; protokol `docs/PILOT_PROTOKOLU.md`._
- [ ] **I07** Mevcut süreçle planlama süresini, uygulanabilir öneri oranını ve uygulama sonrası ölçülen erişimi karşılaştır. Uygulama yoksa gerçekleşmiş fayda iddiasını açık bırak. — _Durum: Açık: saha ve kurum çalışması; protokol `docs/PILOT_PROTOKOLU.md`._

## 6. İki dakikalık son prova

| Süre | Gösterilecek karar |
|---|---|
| 0–20 sn | Barcelona'da mevcut serinleme erişimini ve ilçe sınırını göster. |
| 20–55 sn | Bütçeyi 3'ten 5'e çıkar. İki ek yerin katkısını ve kalan açığı göster. |
| 55–85 sn | Isı hedefine geç. Değişen bir yeri ve iki ölçütün nasıl değiştiğini açıkla. |
| 85–105 sn | Yazdırma önizlemesinde saha incelemesine gidecek adayları ve sınırlamaları göster. |
| 105–120 sn | València'da eşit sonuç örneğiyle yöntemin hangi koşulda fark yaratmadığını anlat. |

**Son kontrol sorusu** — Sunumu izleyen biri yarın hangi yeri neden inceleyeceğini, hangi alternatiften vazgeçtiğini ve sonucun neden garanti olmadığını söyleyebiliyor mu? Söyleyemiyorsa yeni özellik eklemeden önce karar ekranını sadeleştirin.

Bu kapsamda yeni şehir, yeni afet, model değişimi, sohbet botu, kullanıcı hesabı, mobil uygulama veya framework göçü planlanmıyor. Mevcut deneysel modüller araştırma görünümünde korunabilir. Kapsam, daha önceki [dış değerlendirmedeki](../reports/DIS_DEGERLENDIRME_47c6591.md) bulguları teslim ve pilot olarak yeniden sıralar. Buradaki görev kimlikleri bu belgeye aittir.
