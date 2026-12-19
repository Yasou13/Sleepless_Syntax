# Resilience Atlas · Uçtan uca ürün planı

| | |
|---|---|
| Durum | Hackathon teslim planı ve uzun vadeli ürün planı |
| Hackathon teslimi | Atlasova omurgalı etkileşimli demo ve aynı karar akışına bağlanan gerçek şehir örnekleri |
| Uzun vadeli ürün kapsamı | Atlasova sentetik deneyimi, València sel ve Cape Town kuraklık veri sınamaları |
| Deprem araştırma hattı | İstanbul / Kadıköy–Üsküdar senaryo kıyası ve Noto olay sonrası yol verisi |
| Sıcak ve sağlık araştırma hattı | Barcelona'da ısı maruziyeti, sağlık önceliği, serinleme erişimi ve veri uygunsa geçmiş tahmin sınaması |
| Ana kullanıcı | Belediye afet, iklim ve altyapı planlama ekipleri |
| Yetki ve sözleşme | [MVP](../MVP.md), [proje kuralları](../AGENTS.md), [veri sözleşmesi v2](../resilience/schema.py) |

## 0. Hackathon teslim kararı · 12 saat

**Atlasova sunumun omurgasıdır.** Jüri önce tek bir sentetik şehirde **tehlike → erişim → müdahale → kanıt** akışını dener. Ardından her gerçek şehir, aynı akışın hangi adımının yerel veriyle desteklendiğini gösterir. Belediye pilotu açılmayacak. Bölüm 1–10 uzun vadeli ürün planıdır. Hackathon tesliminin kabulü bu bölümdeki ölçütlere göre yapılır.

### 0.1 Atlasova ve gerçek şehirlerin sunumdaki rolü

| Akış | Gösterilen kanıt veya demo kartı | İddianın sınırı |
|---|---|---|
| **Atlasova · sentetik ana demo** | Mevcut `synthetic_grid` paketi **Atlasova prototipi · sentetik** etiketiyle açılır. Aynı yol, nüfus ve tesis envanterinde önce erişim değişimi, sonra bütçe ve ilk müdahale gösterilir. Aynı şehrin diğer tehlikeleri bu örnekten açılır. | Aynı tehlikede çok iyi, orta ve çok kötü kıyası ancak ortak envanter, sabit bütçe/eşik ve belgelenmiş değişkenle gösterilir. Tam 15 varyant ve envanter için Bölüm 3 kullanılır. |
| **València · sel** | Haritada taşkın alanı, modellenen yol etkisi ve ilk onarım ayrı görünür. 30 dk eşiğinde bütçe 5 → 10 değişince adımlar ve erişim özeti aynı planı izler. Güncel pakette tahmini net kazanım 37.562 → 38.449 kişidir (15 dk eşiğinde bütçe 5: 43.616). Ekip arkadaşının yeni paketi gelirse rakamlar o paketten tekrar okunur. [Mevcut plan](../web/public/data/valencia_south/scenarios/flood/cems_emsr773_aoi03_gra_v2_medium/plans.json) | Gözlenen alan ile varsayılan kapanma ayrıdır. Aynı aday havuzuyla yöntem kıyası, optimizasyon davranışını gösterir. Olay günündeki gerçek yol ve erişim durumu ayrıca doğrulanır. |
| **Manisa · deprem** | M6,5 Manisa Fayı vakasında aynı 30 dk eşiği ve 5 → 10 bütçe değişimiyle karar motorunun gerçek şehir verisi üzerinde ikinci tehlikeye uygulandığı gösterilir. Mevcut koşuda yaklaşık 670 → 1.590 net erişim kazanımı vardır. [Mevcut plan](../web/public/data/manisa_center/scenarios/earthquake/manisa_m65_manisa_fayi/plans.json) | Sonuçlar senaryo gerçekleşmelerinin özetidir. M5,4, M6,5 ve M6,8 olaylarının konumları da değiştiği için ekranda olay adı ve büyüklüğüyle gösterilir. Bina yıkımı ve hastane hizmet durumu için ayrı veri gerekir. |
| **İstanbul · deprem girdisi** | İBB–Kandilli ilçe kitapçıkları ve eşleşen mahalle stoku tablolarıyla Atlasova'nın bina yaşı, kat ve sarsıntı varsayımlarını hangi tür yerel verinin destekleyebildiğini göster. | Mahalle dağılımı ve referans senaryo. Tekil bina yıkımı, yol kapanması veya hastane işlevi için ayrı kanıt gerekir. |
| **Noto · deprem dış kıyası** | Tarihli yol durumunun Atlasova ve Manisa yol etkisi varsayımlarını nasıl sınayacağını bir koridor örneğiyle göster. | Tarihi ve kapsamı belli yol gözlemi. Eşleşen kapalı koridor, zaman ve erişim tabanı yoksa nicel doğrulama sonucu gösterilmez. |
| **Barcelona · sıcak ve serinleme** | El Raval'da üç belgeli gündüz sıcaklığı örneği, resmî eşik dayanağı ve ASPB sağlık bağlamı. Veri yeterliyse 10/15 dk yaya serinleme erişimi. | İstasyon ölçümü ve tarihli sağlık kanıtı ayrı sunulur. Mahalle ölüm riski için sonuç üretilmez. Tesis tarihi eksikse erişim ancak açıkça etiketlenmiş güncel ağ senaryosunda çalışır. |
| **Cape Town · kuraklık** | Tarihli sistem doluluğu veya yağış örneğiyle Atlasova su alarmı ve hazırlık senaryosunun gerçek girdi ihtiyacını göster. | Şehre su veren sistem, veri dönemi ve birim doğrulanır. Baseline veya TimesFM ancak gerçekten koşulduğu kapsamda gösterilir. |
| **Buffalo · kar** | Bir istasyon ve tarihli kar gözlemiyle Atlasova kar senaryosunun girişini somutlaştır. | Yol kapanma ve küreme kayıtları ayrıca gerekir. Mevcut kanıtla operasyon sonucu yerine veri kartı gösterilir. |
| **Kahramanmaraş · deprem ek referansı** | Copernicus olay sonrası bina hasarı katmanının, ayrı bir doğrulama çalışmasında neyi ölçebileceğini İstanbul/Noto kartlarından aç. | Olay ve değerlendirme alanıyla sınırlı kaynak kartı. Eşleşmiş hasar tahmini olmadığı sürece model performansı gösterilmez. |

Her şehir **Gerçek şehirlerden kanıt** görünümünde tek bir bağlantıyla açılır. Kart **soru, yerel veri ve tarihi, Atlasova ile bağı, sonuç veya eksik girdi, kaynak** sırasını izler. Koşu varsa harita ve eylem planı açılır. Kanıt kartı düzeyinde olan şehirde mevcut veri, çözünürlük ve bir sonraki hesap için gereken veri görünür. `READY`, `DEGRADED` ve `MISSING` yalnız değerlendirilen modül için kullanılır.

### 0.2 Öncelik sırası ve teknik kabul

| Öncelik | İş | Açık kabul örneği |
|---|---|---|
| **Zorunlu** | Açılışta hesaplanan faydayı anlat. Haritanın başlığında şehir, vaka, hizmet ve eşik, lejantta olay, modellenen etki, tesis ve seçili adım görünür olsun. | Kısa rota **Atlasova → bütçeyi değiştir → ilk müdahaleyi aç → gerçek şehirlerde aynı adımın kanıtına geç**. Haritada mahalle bazlı erişim geçişi yoksa şehir toplamı ve yol/tesis etkisi ayrı adlandırılır. |
| **Zorunlu** | Senaryo, bütçe ve eşik seçiminden özet, harita ve eylem planını aynı yayın paketi ve plan satırına bağla. Kullanıcı seçtiği müdahalenin yerini ve katkısını görsün. | Manisa M6,5 → M5,4 ve València 5 → 10 geçişi. İlk adım kimliği, maliyet ve toplam erişim aynı `plans.json` kaydından kontrol edilir. Referansı çözülemeyen adım bir geometriyle eşlenene kadar açık uyarıyla görünür. |
| **Zorunlu** | Her ana sonuçtan en fazla iki etkileşimle veri tarihi, türü, model, ana varsayım ve kaynak açılır. | València'da taşkın alanı ve kapanma varsayımı, Manisa'da deprem senaryosu ve varsayılan yol etkisi, sentetik vakada üretici ve varsayımlar ayırt edilir. Gerçek veri yoksa `MISSING` veya `DEGRADED` gerekçesi görünür. |
| **Zorunlu** | Aynı gerçek şehirde kuraklık durumu sekmeler arasında tutarlı olsun. Alarm mesajı mevcut çıktının durumunu taşısın. | València ve Manisa mevcut paketlerinde ERA5 yağış var, baraj doluluğu yok. Yağış analizi sınırlı gösterilir ve alarm zamanı **hesaplanamadı** görünür. Hesaplanmış bir tahminde eşik geçilmediyse bu ayrı durum olarak gösterilir. Ulupark adımı haritada konumuyla ya da açık konum eksikliğiyle gösterilir. |
| **Zorunlu** | 390 px mobilde seçim ve eylem tablosu kullanılabilir olsun. Hızlı şehir/vaka değişiminde son seçim ekranda kalsın. | Masaüstü ve mobil tarayıcıda Atlasova, bir gerçek koşu ve bir yalnız kaynak kartı açılır. Sayfa yatay taşmaz. Yeni seçimden sonra eski harita veya eski KPI geri gelmez. |
| **Hazırsa** | Seçili vaka için bölgesel erişim geçişi, üçlü sentetik varyant, TimesFM sonucu veya ek model kıyası. | Bölgesel toplam şehir metriğiyle uyuşur. Varyantlar için kaynak ve değişen girdiler kayıtlıdır. TimesFM ancak checkpoint ve gerçekten çalıştırılmış, aynı zaman aralığındaki baseline kıyasıyla görünür. Baseline sonucu mevcutsa kendi adıyla gösterilir. |

### 0.3 İş bölümü, GitHub entegrasyonu ve prova

| Sorumlu | Üstlendiği teslim |
|---|---|
| **València ekip arkadaşı** | València sel verisi, varsayım/kanıt kartı ve kendi şehir çıktısı. |
| **Barcelona ekip arkadaşı** | El Raval gözlem ve eşik kartı, ASPB sağlık bağlamı, doğrulanırsa tesis kapsamı, erişim koşusu ve kendi şehir çıktısı. |
| **Proje sahibi** | Atlasova, Manisa, İstanbul, Noto, Cape Town, Buffalo ve Kahramanmaraş kaynak referansı. Ortak web, şehir dizini ve GitHub birleştirmesinin sahibi. |

| Geçen süre | Uygulama ekibinin teslimi |
|---|---|
| **0–1 saat** | Üç iş hattı ekipçe kararlaştırılan aynı GitHub taban commit'inden ayrı branch'lerde başlar. Atlasova girdileri, mevcut València/Manisa paketleri ve ortak kart alanları sabitlenir. |
| **1–5 saat** | İki ekip arkadaşı kendi şehir paketlerinde çalışır. Proje sahibi Atlasova'daki etkileşimli karar akışını, diğer şehirlerin asgari kaynak kartlarını ve ortak tutarlılık düzeltmelerini tamamlar. |
| **5–8 saat** | Ekip arkadaşları branch/commit, değişen dosyalar, veri durumu ve kanıtı teslim eder. Proje sahibi şehir değişikliklerini GitHub'da ayrı ayrı birleştirir ve ortak `index.json` dosyasını son paketlere göre tek kez günceller. Etkileşimli koşu yetişmezse şehir kaynak kartıyla bağlanır. |
| **8–10 saat** | Demo paketini dondur. `pytest -q`, `tiny_city` regresyonu, masaüstü/mobil kontrolü ve şehir kartlarının bağlantı kontrolü. Atlasova ile en az bir gerçek koşuda plan satırı, konum ve kaynak mutabakatını kaydet. |
| **10–12 saat** | İki dakikalık prova, yerel veri paketi ve ekran kaydı hazırla. Canlı bağlantı aksarsa doğrulanmış yerel paket, harita altlığı gelmezse yerel katmanların kullanılabilirliği kontrolü ve ekran kaydı devreye girer. |

**Gösterim sırası.** 0:00–0:45 Atlasova haritasında erişim farkı, bütçe ve ilk müdahale. 0:45–1:30 gerçek şehirler görünümü. València–Manisa'da iki koşu karşılığı, İstanbul–Noto'da girdi ve doğrulama, Barcelona–Cape Town–Buffalo'da sıcak, su ve kar kanıtları. Kahramanmaraş deprem zincirindeki ek kaynak bağlantısıdır. 1:30–2:00 seçilen gerçek şehirden kaynağı ve Atlasova'daki karşılığı aç, eylem planına dön. İki dakikada her kartı tek tek açmak gerekmez. València paketi gecikirse mevcut doğrulanmış sürüm kullanılır. Barcelona ağ verisi yetişmezse El Raval ve ASPB kartı gösterilir.

## 1. Ürün vaadi

**Afet ve iklim senaryolarında temel hizmetlere erişimin nerede bozulduğunu haritada görün. Aynı bütçeyle hangi müdahalenin, nerede ve hangi sırayla en çok erişim sağladığını karşılaştırın.**

Bir planlama oturumunun sonunda kullanıcı şu üç soruya cevap verebilmeli.

1. **Ne oldu veya neyi varsaydık?** Olayı, çalışma alanını, veri tarihlerini ve model varsayımlarını tarif edebilmeli.
2. **Erişim nerede değişti?** Hastane, serinleme ya da su için hangi bölgede ne kadar tahmini erişim kaybı, kazanım veya belirsizlik olduğunu bulabilmeli.
3. **İlk hangi işi yaparım?** Müdahalenin yerini, seçilme nedenini, maliyet varsayımını, tahmini katkısını ve uygulama öncesi doğrulanması gereken bilgileri gösterebilmeli.

Ürün planlama ve karşılaştırma içindir. Karar sınırı hizmete fiziksel erişimdir. Hizmet kapasitesi, canlı saha durumu, yapısal güvenlik ve gerçek müdahale süresi ancak uygun verileri varsa hesaplanır. Arayüz bu sınırı ilgili kararın yanında açıklar. Canlı acil durum yönlendirmesi ve saha ekiplerinin sevki kapsam dışıdır.

| Kullanıcı | İşi | Elde ettiği çıktı |
|---|---|---|
| Belediye planlamacısı | Kritik erişim kaybını bulmak ve müdahaleleri kıyaslamak | Haritayla bağlantılı müdahale sırası |
| Veri analisti | Sonucu yeniden üretmek, veri boşluklarını ve duyarlılığı incelemek | Veri manifesti, çalışma kimliği, yöntem kıyası ve indirilebilir özet |
| Ekip yöneticisi | Planı toplantıda sunmak ve varsayımlarını denetlemek | Paylaşılabilir görünüm ve tek sayfalık karar özeti |
| Yeni kullanıcı | Ürünü elinde yerel veri olmadan öğrenmek | Atlasova'da rehberli, gerçek pilotla aynı denetimleri kullanan deneyim |

**İlk ürün sürümü** interaktif web, Atlasova, iki gerçek pilot, paylaşılabilir karar özeti ve yeniden üretme kaydını içerir. **Kurumla kontrollü pilot** veri içe alma, kalite kontrolü, saha uzmanı incelemesi ve kullanım oturumlarını ekler. **Sonraki genişleme** İstanbul ve Noto deprem araştırması, gözlenen kar ve yol verisiyle kış bakımı ve uygun veriyle kapasiteli veya süreli müdahale planlarıdır.

Sözleşme v2'nin mevcut alanları korunur. Bu belge ürün kapsamını önerir. Uygulamada eklenmesi gereken opsiyonel sözleşme alanları, ilgili değişiklikle birlikte [MVP](../MVP.md) ve kanıt raporunda belgelenir.

## 2. İnteraktif web sitesi

### 2.1 Bilgi mimarisi

Üst gezinme **Keşfet · Planı karşılaştır · Şehir eylem planı · Veri ve yöntem**. Şehir, olay ve hizmet tek bağlam çubuğunda durur. Tehlike seçenekleri seçili şehirden gelir. Kullanıcı València'ya geçtiğinde seli, Cape Town'a geçtiğinde su pilotunu bulur. Veri eksikse hangi analiz için hangi girdinin gerektiği ve incelenebilecek uygun örnek gösterilir.

| Ekran | Kullanıcının sorusu | Birincil eylem |
|---|---|---|
| Açılış | Bu ürün neyi hesaplıyor? | **Atlasova'da dene**. İkinci eylem **Gerçek pilotları incele** |
| Keşfet | Olay, erişim ve tesisler nerede? | Senaryoyu seç, önceyi ve sonrayı incele, bir bölgeyi aç |
| Planı karşılaştır | Bütçeyi, eşiği veya yöntemi değiştirince ne oluyor? | Hazır ayarlardan seçim yap, iki planı sabitle ve farkını gör |
| Şehir eylem planı | İlk ne yaparım, neden, nerede, hangi koşulla? | Adımı haritada aç, karar özetini paylaş ya da indir |
| Veri ve yöntem | Sayılar hangi veri ve varsayımdan geldi? Yöntem başka kentte çalışır mı? | Seçili koşunun yöntem kaydını aç, pilot kanıtına ve yeni şehir veri gereksinimlerine git |

Açılış metni **“Afet senaryolarında hastane, su ve serinleme erişiminin nerede değiştiğini görün. Sınırlı bütçeyle müdahaleleri karşılaştırın.”** Pilot kartı tek karar sorusu taşımalı. Örnek **“València · Sel sonrası hangi yollar önce onarılır?”** Durum etiketleri **Analiz hazır**, **Sınırlı veriyle analiz**, **Bu analiz için veri eksik** ve **Sentetik deneyim**.

### 2.2 İlk ziyaret ve rehberli deneyim

1. **Atlasova'da dene** seçilince sel senaryosu ve hastane hizmeti açılır. Örnek bütçe ve erişim eşiği görünür.
2. **Nerede erişim kaybedildi?** Harita olay sonrası erişim farkını, yan panel seçili bölgenin önceki ve sonraki sonucunu gösterir.
3. **Bütçeyi değiştir.** Kullanıcı bir hazır bütçe seçer. Harita, kartlar ve adımlar aynı plana geçer.
4. **İlk müdahaleyi incele.** Yol ya da tesis haritada vurgulanır ve etkilenen bölgeler görünür. Seçim nedeni ve varsa önkoşul açıklanır.
5. **Gerçek pilotu aç.** València'nın retrospektif veri etiketi görünür. Aynı kontrollerle gerçek olay analizi incelenir.

Rehber kapatılabilir ve yeniden başlatılabilir. Aynı deneyim klavye ve bölge listesi üzerinden tamamlanır.

### 2.3 Haritanın düzeni

```text
Şehir / olay       Çok iyi · Orta · Çok kötü    Hizmet / eşik / tarih
──────────────────────────────────────────────────────────────────────
Afet öncesi     │     Senaryo sonrası     │     Plan sonrası
──────────────────────────────────────────────────────────────────────
                                        │  30 dk içinde hastaneye erişim
  Harita                                │  Önce / sonra / plan sonrası
  Seçili bölge ve görünür lejant         │  Seçili bölgenin özeti
  Katmanlar · tüm alana dön · bölge bul  │  İlk müdahale ve etkisi
                                        │  Planı karşılaştır
──────────────────────────────────────────────────────────────────────
  Müdahale sırası · yöntem kıyası · varsayımlar · paylaş / indir
```

Harita başlığı her zaman ne izlendiğini söyler. Örnek **“Sel senaryosu sonrası · 30 dk araçla hastane erişimi”**. **“Plan sonrası · 2. adım tamamlandığında”** ifadesi yalnız elinizde adım bazında hesap varsa görünür. Mekânsal çözünürlük ve payda lejantta açıklanır.

| Katman | Ne gösterir | Kullanım |
|---|---|---|
| Erişim değişimi | Bölge bazında erişimi kaybeden, geri kazanan ve hâlâ erişemeyen tahmini nüfus | Birincil katman |
| Afet etkisi | Gözlenen ya da varsayılan taşkın alanı, sarsıntı şiddeti veya ilgili tehlike girdisi | Veri türü ve birimi görünür |
| Isı ve sağlık önceliği | Hava sıcaklığı veya yüzey sıcaklığı, kırılgan nüfus ve serinleme açığı | Her ölçü ayrı katmandır. Sağlık önceliğinin bileşenleri, birimi ve veri güveni görünür |
| Yol durumu | Kapalı, yavaş, açık veya durumu bilinmeyen kesimler | Çizgi biçimi ve metin etiketi |
| Tesisler | Mevcut, senaryoda devre dışı, durumu bilinmeyen veya önerilen tesis | Seçilen hizmete göre filtrelenir |
| Müdahale ve etkisi | Seçili adımın yeri ve varsa erişim kazanan bölgeler | Kartla çift yönlü seçilebilir |
| Nüfus ve çalışma alanı | Model nüfusu ve rapora dahil edilen alan | Kullanıcı isteğiyle açılır |
| Şehir envanteri | Bina yapım dönemi ve katları, altyapı, tarım, su ve arazi örtüsü | Her katmanda **Hesaba giriyor**, **Harita bağlamı** veya **Veri eksik** açıklaması |

- Lejant görünür katmanla birlikte değişir. Birim, işaretin anlamı ve renk aralığı yazılır. **Veri yok**, **ağa bağlanamadı** ve **sıfır değişim** ayrı görünümlerdir.
- Karşılaştırmada kamera, ölçek ve metrik aralığı eşlenir. Masaüstünde iki harita seçeneği, mobilde aynı kamerayı koruyan önce/sonra düğmesi kullanılır.
- Yol veya tesis kartı kaynağı ve geçerlilik durumunu gösterir. Bölge kartı tahmini nüfusu ve erişim değişimini verir. İdari sınır yoksa “analiz bölgesi” veya “ızgara hücresi” denir.
- Kuraklıkta zaman serisi ve geçmiş sınaması birincildir. Harita havza ve kaynakların yerini gösterir. Su dağıtım noktası planı yayımlanırsa aynı harita denetimleri açılır. Şehir geneli doluluk verisinden mahalle bazında su riski üretilmez.
- **Bu veri neyi değiştirdi?** bölümü seçili vaka için tehlike girdisini, etkilenen yolu veya tesisi, değişen erişimi ve önerilen müdahaleyi haritada sırayla açar. Atlasova'da aynı varlık farklı afetlerde yeniden bulunabilir. Örneğin aynı köprü selde su derinliği, depremde yapısal hasar senaryosu, karda buzlanma varsayımıyla etkilenebilir. Her görünüm hangi mekanizmanın işlendiğini gösterir.

### 2.4 Kontroller ve durumlar

| Kullanıcı eylemi | Beklenen davranış |
|---|---|
| Şehir veya olay değiştir | Desteklenen olay ve hizmetler yüklenir. Önceki şehrin geometrileri ve rakamları temizlenir. Geçerli seçim korunur, değişen seçim bildirilir |
| Çok iyi, orta veya çok kötü varyantı seç | Değişen fiziksel girdiler veya arıza varsayımları ve bunların kaynak türü görünür. **Neden bu düzey?** kartı geçerli eşik, dönem, yer ve kaynak dayanağını açar. İki varyant aynı bütçe, erişim eşiği, harita ölçeği ve şehir paketi ile kıyaslanabilir |
| Bütçe veya erişim eşiğini değiştir | Çıktısı bulunan seçenekler gösterilir. Harita, KPI, yöntem kıyası ve eylem planı birlikte güncellenir |
| Müdahale seç | Harita müdahaleyi odaklar, yer ve etki görünür. Konum bulunmuyorsa sebep gösterilir ve yakınlaşma denetimi kapatılır |
| Haritada bölge seç | Bölge adı, tahmini nüfus, önce ve sonra erişim, plan sonrası durum ve veri kaynağı açılır |
| İki planı kıyasla | Aynı senaryo, hizmet ve eşikte yöntem veya bütçe kıyaslanır. Eşik değişiyorsa bunun da sonucu etkilediği görünür |
| Bağlantıyı paylaş veya aç | Şehir, vaka, hizmet, bütçe, eşik, yöntem, aşama ve veri sürümü tekrar yüklenir. Sürüm bulunamazsa yeni sürüme geçiş açık seçim olur |
| Ağ veya altlık kesilir | Paket mevcutsa vektör katmanları ve liste kullanılır. Katman hatası kendi alanında açıklanır |
| Sıfır etki veya eksik sonuç | Gerçek sıfır, uygulanabilir aday yok, veri eksik ve yarım kalan hesap farklı metinler alır |

`city`, `case`, `variant`, `service`, `budget`, `threshold`, `method`, `stage` ve `version` paylaşılabilir görünümün çekirdeğidir. Harita konumu isteğe bağlıdır. Yeni seçim eski istekleri geçersiz kılar. Son istek bütün görünümü tek seferde günceller. Yeniden çizimde önceki harita örneği ve dinleyiciler temizlenir. Yükleme sırasında eski sonuç yeni seçime aitmiş gibi görünmez.

### 2.5 Eylem planı, paylaşım ve rapor

Sayfanın üstünde **seçili senaryo**, **geçerli bütçe ve eşik** ve **ilk öneri** görünür. Her adım bir karar kartı olarak okunur.

- **Ne ve nerede?** Okunabilir müdahale adı, yol veya tesis türü, bölge ve haritada açma bağlantısı.
- **Neden bu sırada?** Önceki adımlara bağlı marjinal fayda, varsa birlikte açılması gereken bağlantı ve alternatiflerle fark.
- **Maliyeti ve zaman koşulu ne?** Para, varsayımsal bütçe birimi veya kaynak miktarı açıkça yazılır. Süre veya teyitli maliyet yoksa bilinmiyor olarak gösterilir.
- **Kim faydalanıyor?** Senaryoda ek erişim kazanan tahmini nüfus ve yayımlanabilir bölge dağılımı.
- **Uygulama öncesi ne doğrulanmalı?** Uygulanabilirlik, sahiplik, tesisin açıklığı veya kapasitesi ve maliyet dayanağı.

Hazırlık ve afet sonrası adımlar seçili koşularla ilişkilendirilir. Birden çok senaryoda ortak görülen yol işaretlenebilir. Ortak bütçe modeli yoksa farklı planların bütçesi veya nüfus etkisi birleştirilmez. Yazdırılabilir sayfa karar özetini, CSV müdahale tablosunu, JSON yeniden üretilebilir kaydı taşır. Yeniden dağıtım koşulları uygunsa ilgili GeoJSON açılır. Exportun başlığı, veri sürümü, seçili parametreler, tarih, çalışma alanı, kaynaklar ve varsayımlar çıktı içinde kalır.

### 2.6 Görsel tasarım ve erişilebilirlik

- Harita ana çalışma alanı, KPI kartları karar özetidir. Birincil eylem görünür kalır. Kod adı, dosya yolu ve teknik durum değerleri yöntem veya tanılama görünümündedir.
- Mobilde senaryo bağlamı, özet ve harita ilk iki ekran içinde yer alır. Karar paneli açılabilir. Tablolar kartlara dönüşür ya da kendi içinde kayar. Sayfa yana taşmaz.
- Katman ve aşama seçimi klavyeden çalışır. Odak görünür kalır. Adımlar semantik düğme veya bağlantıdır. Haritanın bilgi karşılığı bölge listesi ve erişilebilir tablodur.
- Renk, kesik çizgi, simge ve metin birlikte kullanılır. Kontrast, büyütme, ekran okuyucu ve hareket azaltma tercihi kontrol edilir. WCAG 2.2 AA yayın hedefidir. Uygunluk ancak değerlendirme tamamlanınca açıklanır. [W3C WCAG 2.2](https://www.w3.org/TR/WCAG22/)

### 2.7 Web’de modelin hikâyesi ve dayanağı

Kullanıcı önce karar için gereken açıklamayı alır. Ayrıntılı yöntem kaydı aynı şehir, senaryo, bütçe, eşik ve veri sürümüne bağlıdır. Haritadaki bir katmanın kaynağı ile müdahale önerisini üreten hesap birbirine karıştırılmaz.

| Kullanıcı nerede? | Ne görür veya açar? |
|---|---|
| **Sonuç kartı** | Sayı, birim, bölge/hizmet, zaman ve veri niteliği. Örnek **“30 dk araçla hastaneye erişim · retrospektif senaryo”**. Yanında **Nasıl hesaplandı?** |
| **Haritada yol, tesis veya bölge** | **Veri** satırında kaynak ve tarih, **Uygulanan kural** satırında bu öğenin etki veya erişim hesabına nasıl girdiği, **Sonuç** satırında erişim değişimi. Etki varsayımsa gözlemden ayrı simge ve açıklama |
| **Nasıl hesaplandı? paneli** | Seçili sonuç için dört durak **Girdi → Yol/tesis etkisi → Erişim hesabı → Müdahale seçimi**. Aktif durak ilgili harita katmanını veya tabloyu odaklar. Her durakta girdi, dönüştürme, dayanak ve sınır görünür |
| **Neden bu müdahale?** | Bir önceki adıma göre ek katkı, maliyet, varsa bağımlı müdahale ve yayımlanan baseline kıyası. Alternatif adayın karşı-olgusal etkisi yalnız o değerlendirme paket içinde varsa gösterilir |
| **Veri ve yöntem sayfası** | Tüm yöntem ve veri sürümleri, kaynak bağlantıları, eşik ve maliyet dayanakları, hangi testlerin yapıldığı ve pilot kanıt raporu. **Başka şehirde uygula** bölümü gereken ve opsiyonel dosyaları, eksiklik halinde çıkan ürünü ve şablonları gösterir |

Masaüstünde panel haritanın yanında, mobilde açılır bir bölüm olarak çalışır. Harita ve metin aynı kanıt yoluna bağlanır. Panel kapandığında odak ilgili karta döner. İndirilen karar özeti ve paylaşılan bağlantı yöntem kaydının sürümünü taşır. Eski koşunun dayanağı eksikse **“Bu sürümde yöntem ayrıntısı yok”** görünür. Yeni sürümden ayrıntı çekilerek eski sonuca eklenmez.

**Örnek ekran · València, 30 dk, 5 bütçe birimi.** Kart **“Planla ek erişim kazanan tahmini nüfus · 37.562”** der. Panelde kullanıcı CEMS'in gözlenen taşkın alanını, yolun etkilenen bölüm oranından üretilen kapanma varsayımını, WorldPop nüfusu ile OSM ağına dayanan eşik hesabını ve aynı bütçedeki yöntem kıyasını açar. Kanıt bölümünde test edilen şeyin bu koşullardaki yöntem karşılaştırması olduğu, olay günündeki gerçek yol statüsünün ayrıca araştırıldığı görünür. Örnek, yayımlanmış koşu değerlerine dayanır. [València koşu raporu](../reports/VALENCIA_GERCEK_KOSU.md)

## 3. Atlasova sentetik şehri

Atlasova gerçek kent adı taşımayan, tekrar üretilebilir bir çalışma alanıdır. Mevcut [grid şehir](../configs/grid_city.yaml) üreticisi ve v2 sözleşmesi başlangıç noktasıdır. Küçük `tiny_city` örneği regresyon testi olarak kalır. Atlasova, farklı kararlar doğuracak geometriler ve deterministik senaryolar içeren ayrı bir sentetik pakettir.

### 3.1 Ortak şehir envanteri

**Atlasova tek coğrafya ve tek envanterdir.** Nehir Ovası taşkına açık ve iki geçide bağımlı, Eski Merkez dar sokaklı ve farklı dönemlerden yapılara sahip, Yeni Yaka daha yeni binalara ve alternatif yollara sahip, Kuzey Sırtı kışın erişimi zorlaşan bir yamaç, Sulama Havzası ise baraj, arıtma, tarım alanları ve su iletim omurgasının bulunduğu bölgedir. Yoğun fakat gölgesi az bir bölgeyle yakınında parkı olan benzer nüfuslu bir bölge sıcak senaryosuna farklı yanıt verir. Bir hastane merkezde, bir ikinci hastane karşı yakada ve daha küçük bir sağlık tesisi şehir çeperindedir. Hizmet türü ve kapasite farkı sentetik envanterde açıkça belirtilir.

| Katman | Temel öznitelikler | Kullanıldığı karar |
|---|---|---|
| Topoğrafya, zemin ve sınırlar | Yükseklik, eğim, sentetik zemin sınıfı, analiz alanı, mahalle ve havza sınırı | Sel yayılım girdisi, depremde yerel sarsıntı varyantı, karda yokuş ve yaya ağı |
| Bina ve arazi kullanımı | Bina poligonu, yapım yılı veya dönemi, yerüstü kat sayısı, yükseklik, taşıyıcı tip, kullanım, zemin ve varsa güçlendirme varsayımı | Deprem kırılganlığı, dar yola komşuluk ve moloz etkisi. Sıcakta yoğunluk ve arazi örtüsü bağlamı |
| Araç ve yaya ağı | Yön, fiziksel segment kimliği, hız, genişlik, eğim, alternatif yol, köprü/altgeçit, erişim sınıfı ve ekiplere ait sentetik depo | Kapanma ve yavaşlama sonucunda erişim, onarım ve küreme sırası |
| Nüfus ve talep | Hücre kimliği, yerleşik tahmini nüfus, gerekirse sentetik gece/gündüz dağılımı, kırılganlık grubu, ağ eşleşmesi | Hizmet eşiği içindeki erişim, bölge karşılaştırması ve müdahale ağırlığı |
| Hastaneler ve kamu hizmetleri | Konum, giriş düğümleri, hizmet türü, kapasite/kullanılabilirlik, yedek güç ve su bağlantısı, serinleme, barınma ve su noktaları | Açık ve erişilebilir tesislerin ayrımı, alternatif tesisin marjinal etkisi |
| Su, drenaj, enerji ve kritik altyapı | Akarsu, rezervuar, kuyu, taşkın alanı, içme suyu ve drenaj hatları, sentetik hat yaşı/malzemesi ve iletim kapasitesi, arıtma/pompa, elektrik beslemesi ve yedekleme | Sel önlemi, kuraklık eşiği, tesis arızası ve ortak altyapı bağımlılıkları. Mühendislik modeli hazır değilse harita bağlamı veya açık arıza kuralı |
| Tarım, doğal alan ve kentsel yüzey | Tarla sınırı, sulama kaynağı, yeşil alan, geçirimsiz yüzey, gölge ve sentetik sulama önceliği | Sel maruziyeti, gölge alternatifi, kuraklıkta sulama ve içme suyu için senaryo koşulları |
| Olay ve müdahale kayıtları | Şiddet ve zaman dizisi, yol/tesis durumları, aday konum, ekip, süre, bütçe ve önkoşul | Afet öncesi, olay ve toparlanma evreleri, aynı bütçeyle müdahale kıyası |

Bina, yol, köprü, tesis, altyapı ve analiz bölgesi kararlı kimliklerle ilişkilendirilir. Örneğin hastane girişinin ağ düğümü, su beslemesinin kaynak kimliği ve yedek güç durumu kayıttan izlenir. Şehir envanteri bütün senaryolarda yeniden kullanılır. Her modül hangi özniteliği hesapta kullandığını belirtir. Tarla sınırı tek başına ürün kaybı, boru çizgisi tek başına basınç veya su kesintisi, bina yaşı tek başına hasar olasılığı üretmez.

Sentetik dosyalar `data/fixtures/` altında kalır. Grafik ve harita dâhil türevler kaynak niteliğini taşır. Nüfus, maliyet ve süre sayıları üreticiden gelir. Her vakanın beklenen sonucu testte bulunur. Rastgelelik varsa seed sabitlenir. Senaryolar ağ bağlantısı gerektirmeden çalışır.

### 3.2 Çok iyi, orta ve çok kötü senaryolar

**Çok iyi (elverişli), orta (referans) ve çok kötü (stres)** her ana tehlike için üç açık varyanttır. Bunlardan bağımsız olarak bir **afet öncesi** başlangıç durumu vardır. Senaryoların olasılıkları veya geri dönüş periyotları ancak dayanak veri varsa ayrıca gösterilir. Karşılaştırmada şehir, nüfus, aday havuzu, bütçe ve erişim eşiği sabit tutulur. Değişen fiziksel girdiler kayda alınır. Aynı afet şiddetinde yedek güç, ikinci köprü veya ek kar küreme ekibi gibi hazırlık çözümleri ayrıca denenebilir.

| Tehlike | Çok iyi · elverişli | Orta · referans | Çok kötü · stres |
|---|---|---|---|
| Sel | Ovada sınırlı taşkın. Altgeçit yavaşlıyor, hastane erişimi iki geçitten de sürüyor | Bir geçit kapanıyor. Diğeri açık, bir mahalle eşik dışına düşüyor | İki geçit ile bir hastanenin girişi etkileniyor. Geçici bağlantı ve alternatif tesis birlikte kıyaslanıyor |
| Deprem | Sınırlı sarsıntı ve yerel yavaşlama. Hastane ve ana geçitler çalışıyor | Seçili bölgede sarsıntı ve dar sokak kapanması. Bir köprü veya hastane erişimi kısıtlanıyor | İlişkili köprü ve sokak kapanmaları ile tesis hizmet kaybı birlikte sınanıyor. Yedek yol, su veya güç varsayımları görünür |
| Sıcak hava | Kısa sıcak dönem. Mevcut merkezler çoğu bölgede erişilebilir | Birkaç gün süren aşım. Gölgesiz bölgelerde yaya erişim açığı büyüyor | Uzun sıcak dönem ve senaryoya bağlı elektrik kesintisi bir merkezi devre dışı bırakıyor. Alternatif merkez ve kırılgan bölge önceliği kıyaslanıyor |
| Kuraklık | Islak sezon dönüşü. Doluluk varsayılan alarm eşiğinin üstünde | Uzayan yağış açığı ve düşen doluluk. Su noktası hazırlığı ve eşik zamanı inceleniyor | Birden çok sezon düşük doluluk, alternatif kaynak veya pompa kısıtı. Sentetik sulama ve içme suyu koşulları ayrı görünür |
| Kar | Yerel birikim, ana koridorlar açık | Yamaç ve tali yolların bir bölümü kapanıyor. Bir ekip için ilk koridor seçiliyor | Kar ve buzlanmayla birden çok koridor kapanıyor. Kısıtlı ekip süresi altında erişimin toparlanması kıyaslanıyor |

Varyant kartı **neyin değiştiğini**, **hangi kaynaktan geldiğini** ve **hangi yol, tesis veya bölgeyi etkilediğini** gösterir. Üç varyantın aynı ilk müdahaleyi seçmesi geçerli bir sonuçtur. Kesin parametreler, birimleri ve beklenen test sonucu koşu dosyasında sürümlenir. Gerçek pilotta üç varyant ancak belgelenmiş senaryo girdisi varsa açılır. Eksik varyant, mevcut gerçek olay verisinin içine sentetik değerle eklenmez.

### 3.3 Senaryolar arası kabul örnekleri

| Vaka | Kurgu | Beklenen sonuç |
|---|---|---|
| A1 · Sel ve seri darboğaz | Nehir taşar, birbirini tamamlayan iki yol kapanır | Tek onarımın etkisi sıfır kalabilir. İki adımın ortak faydası harita ve planda tutarlı görünür |
| A2 · Sel önleme | Aynı yağışa ait önlemli ve önlemsiz sentetik taşkın girdileri | İki dış girdiden hesaplanan erişim farkı açıkça etiketlenir |
| A3 · Deprem ve tesis | Sarsıntı varyantları köprü ve hastaneyi etkiler | Devre dışı hastaneyi hedefleyen yol erişim sayılmaz. Alternatif açık tesis doğru hesaba girer |
| A4 · Sıcak ve eşitsizlik | En kalabalık bölgeyle en kırılgan bölge farklı | Mekânsal ağırlık seçimi değiştirebilir. Ağırlıklı kapsama kişi sayısından ayrı kalır |
| A5 · Kuraklık ve su | Bir seri eşiğin altına iner, biri üstünde kalır, birinde seri eksik | Üç zaman durumu görünür. Su dağıtım noktası kapsaması ve alarm eşiği ayrı hesaplanır |
| A6 · Yoğun kar ve ekip süresi | Yol kapanması, tek ekip ve bilinen iş süreleri | Erişimi ilk geri getiren sıra ile gün sonu toplam erişimi en çok artıran sıra kıyaslanır |
| A7 · Sıfır ve eksik veri | Sıfır bütçe, eşlenemeyen hücre, ağ dışında tesis ve eksik katman | Sıfır, eşlenemedi ve bilinmiyor ayrı görünür. Sayfa çalışır |
| A8 · Ortak altyapı bağımlılığı | Aynı sentetik hastane, köprü, pompa ve su kaynağı kimliği birden çok senaryoda kullanılır | Bir hastaneye yol açıkken yedek su veya güç varsayımı nedeniyle hizmet durumunun değişebildiği gösterilir. Aynı envanterde değişen durumlar ve nedenleri izlenebilir |

Rehberde kullanıcı önce **orta deprem** varyantını açar. Haritada bina dönemi ve dar yolun yerini görür, seçili sokaktaki kapanma varsayımını ve hastane erişim farkını takip eder. Ardından aynı şehri **çok kötü** varyanta ve sonra sel senaryosuna geçirir. Şehir envanteri yerinde kalır. Değişen katmanlar, hesap ilişkisi ve ilk müdahale görünür. Bu akış ürünün ortak motorunu ve her tehlikeye özgü varsayımlarını birlikte anlatır.

### 3.4 Bir senaryoya neden “orta” dediğimizi belgeleme

**Yoğunluk, maruziyet ve altyapı durumu ayrı kaydedilir.** Yağış ve hava sıcaklığı tehlike girdisi, sel alanı veya ısıya maruz nüfus bunun mekânsal karşılığı, köprü ve hastane durumu ise sistem etkisidir. Tek bir basamak adı bunlardan çıkarılan genel sağlık veya afet uyarısının yerine kullanılmaz. Örneğin València'daki gözlenen 2024 olay alanı sabit kalırken yola etki kuralının “orta” olması, yağışın veya olayın orta şiddette sınıflandığı anlamına gelmez. [IPCC risk ve senaryo sözlüğü](https://www.ipcc.ch/report/ar6/wg2/chapter/annex-ii/), [València olayının AEMET incelemesi](https://www.aemet.es/es/conocermas/recursos_en_linea/publicaciones_y_estudios/estudios/detalles/episodio_dana_oct_nov24), [València koşu ve yol varsayımları](../reports/VALENCIA_GERCEK_KOSU.md)

Her üç varyanta da bir **senaryo dayanak kartı** eklenir. Web'de kısa açıklama, indirilebilir çalışma kaydında tam dayanak görünür.

| Kayıt alanı | İçerik |
|---|---|
| Karar ve sınıflandırılan değişken | Soru, çalışma alanı, süre penceresi, neye “çok iyi / orta / çok kötü” dendiği. Örnek `Tmax`, `Tmin`, yağış, sarsıntı, doluluk veya yol etki kuralı |
| Dayanak türü | Gözlenen olay, yayımlanmış referans eşiği, seçili dönemin ampirik yüzdeliği, yayımlanmış mühendislik senaryosu veya kaynakla ilişkisi açıklanmış sentetik stres |
| Eşik ve yöntem | Birim, sayısal sınırlar, uçların dahil olup olmadığı, ardışık gün kuralı, referans dönemi, kaynak sürümü, eksik gün politikası ve varsa konumsal ölçek |
| Kaynak ve olay örneği | Doğrudan dosya/seri, istasyon veya alan kimliği, tarih ve saat dilimi, tablo/sayfa, edinim durumu, lisans ve dosya özeti. Olanak varsa her düzey için olayı veya pencereyi belirt |
| Atlasova'ya aktarım | Gerçek olaydan alınan örüntü, değiştirilen sentetik değer veya geometri, aktarım gerekçesi ve kaynak ile senaryo değerlerinin yan yana karşılığı |
| Model kuralı | Fiziksel girdinin yol, tesis, talep veya erişim hesabına nasıl geçtiği, hangi altyapı varsayımlarının eklendiği ve hangi bileşenin değişmediği |
| Kanıt ve inceleme | Olayla veya resmî eşikle karşılaştırma, kapsam, belirsizlik, sahibi, sürümü ve gözden geçiren rol |

Dayanak seçimi sonuçlara bakılmadan yapılır. Elverişli, referans ve stres pencereleri aynı uzunluk ve mevsimden seçilir veya uzunluk farkı ayrı deney olur. Resmî eşik yoksa yerel referans dağılımından seçilen yüzdeliklerin gerekçesi ve örnek büyüklüğü yayımlanır. Yetersiz tarihsel örnek varsa senaryo **varsayımsal stres** olarak sunulur. Tarihsel olay, tahmin bandı ve proje etkisi varsayımına ayrı dayanaklar bağlanır.

| Tehlike | Üç seviyeyi nereye bağlarız? |
|---|---|
| Sel | Yerel olay yağışı, varsa pik debi veya su derinliği, CEMS gibi taşkın haritası. Gözlenen olay alanı sabit kalırsa üç seviye yol etki duyarlılığı olarak adlandırılır. [AEMET València raporu](https://www.aemet.es/es/conocermas/recursos_en_linea/publicaciones_y_estudios/estudios/detalles/episodio_dana_oct_nov24) |
| Deprem | Resmî/akademik referans sarsıntı alanı veya açık parametrik olay, yerel zemin ve hasar modeli. Büyüklük ile mahallede hissedilen yer hareketi aynı değişken sayılmaz. [İBB–Kandilli proje kapsamı](https://depremzemin.ibb.istanbul/en/istanbul-province-possible-earthquake-loss-estimates-update-project) |
| Sıcak | Yerel gündüz maksimumu, gece minimumu, eşikte geçirilen süre, Meteocat ve belediye referansı. [Barcelona örnek kartı](#44-barcelona-sıcak-hava-ve-sağlık-pilotu) |
| Kuraklık | Baraj sisteminin aynı aya göre tarihsel doluluk dağılımı ve belgelenmiş yerel eşik. SPI varsa yağış göstergesi ayrı tutulur. [Cape Town tarihsel seri](https://capewater.co.za/storage-history.json), [belediye su görünümü](https://www.capetown.gov.za/media/w04oqo0q/water-outlook-september-2018.pdf) |
| Kar | Yerel günlük kar birikimi, süre ve varsa sıcaklık/rüzgâr. Yol kapanma ve küreme süreleri tarihli kayıtla ayrı modellenir. [NOAA istasyon gözlemleri](https://www.ncei.noaa.gov/products/land-based-station/global-historical-climatology-network-daily) |

**Atlasova etiketi örneği.** “Barcelona/El Raval 2025 sıcaklık eşikleri referans alınarak oluşturulmuş Atlasova sentetik ısı profili.” Kart, hangi gündüz ve gece değerinin sentetik olduğunu, hangi eşik sınıfına denk geldiğini ve kırılgan nüfus ile serinleme erişiminin Atlasova envanterinden geldiğini açıkça gösterir. Gerçek olayın ölüm, hasar veya kişi sayısı Atlasova'ya taşınmaz.

## 4. Gerçek pilotlar ve veri kapıları

Bir pilot açılmadan önce çalışma alanı, olay veya seri dönemi, gerekli dosyalar, lisans ve doğrulama ölçütü kayda alınır. **Analiz hazırlığı** ile **dış gözlemle doğrulama** ayrı alanlardır. Bir modül çalışabilir ve hâlâ bağımsız doğrulama bekleyebilir.

| Pilot | Karar sorusu ve gerekli girdi | İlk teslim ve kanıt |
|---|---|---|
| **València güneyi · 2024 seli** | Hastane erişimi için hangi yollar önce onarılmalı? CEMS EMSR773 AOI03, tarihli OSM ağı, WorldPop, hastaneler, yol etki kuralı ve varsa gözlenen kapanmalar | Ekip arkadaşının veri ve sel çalışması ortak arayüze bağlanır. Mevcut retrospektif sonuç yeniden üretilir. CEMS taşkın sınırı ve varsayımsal kapanma ayrı gösterilir. Yol kaydı bulunursa eşleşme ve zaman kapsamı raporlanır. [Koşu raporu](../reports/VALENCIA_GERCEK_KOSU.md), [şehir girdileri](../configs/valencia_south.yaml) |
| **Cape Town · Baraj doluluğu** | Düşük doluluk eşiğine yaklaşma ne kadar iyi öngörülüyor? Şehre hizmet eden kaynaklar, doluluk ve kapasite, zaman standardı, varsa havza yağışı | Belediye servisinden örnek kayıt okundu. Türetilmiş günlük seride 2015–2018 günlerinin kapsamı ön kontrolden geçti. İlk kanıt zaman serisi sınamasıdır. Su noktası ve yol ağı tamamlanırsa erişim planı ayrı senaryo olur. [Belediye veri servisi](https://esapqa.capetown.gov.za/agsext/rest/services/Theme_Based/ODP_SPLIT_13/FeatureServer/13), [tarihsel seri](https://capewater.co.za/storage-history.json), [belediye su görünümü](https://www.capetown.gov.za/media/w04oqo0q/water-outlook-september-2018.pdf) |
| **Barcelona · Sıcak hava ve sağlık araştırması** | Belgelenmiş bir sıcak epizodunda en çok maruz kalan, kırılgan nüfusu yüksek ve açık serinleme noktasına erişimi zayıf bölgeler nerede? | Meteocat ve ASPB referanslarıyla erişim ve ısı önceliği pilotu. ASPB'nin yayımladığı mortalite sonuçları bağımsız sağlık bağlamı veya koşulları uyumluysa karşılaştırma referansı. [ASPB TEMOB](https://www.aspb.cat/documents/temob/), [Belediye ısı planı](https://www.barcelona.cat/barcelona-pel-clima/en/pla-clima/heat-plan) |
| **Noto · 2024 depremi** | Belirli koridorlarda erişim değişimi, tarihli onarım ve yolculuk süreleriyle ne kadar uyuşuyor? USGS sarsıntı verisi, MLIT yol geometrisi ve zaman damgaları | 12 Ocak ve 14 Şubat arşivleri örnek olarak okundu. İlk test dar bir koridor setine odaklanır. Onarılan yol kayıtları ile başlangıç kapanma envanteri ayrı ele alınır. Hastane hizmeti teyitsizse koşullu senaryo kullanılır. [MLIT yol arşivi](https://www.mlit.go.jp/road/r6noto/index2.html), [USGS ShakeMap](https://earthquake.usgs.gov/earthquakes/eventpage/us6000m0xl/shakemap/) |
| **İstanbul · Kadıköy–Üsküdar deprem araştırması** | İBB–Kandilli'nin referans senaryosunda hangi bölgeler ve hastane koridorları kırılgan görünüyor? Mahalle bina stoku, İBB senaryo çıktısı, yol ve hastane envanteri | İBB'nin iki CSV dosyası 959 mahalle kimliğinde eşleşti. Dar alanda mahalle düzeyinde senaryo kıyası yapılabilir. Bina bazında hasar ve tekil yol kapanma kanıtı ek girdilere bağlıdır. [İBB ilçe kitapçıkları](https://depremzemin.ibb.istanbul/tr/olasi-deprem-kayip-tahminleri-ilce-kitapciklari), [Kadıköy–Üsküdar ulaşım çalışması](https://www.nature.com/articles/s41598-022-11991-2) |
| **Manisa · Parametrik deprem** | Farklı sarsıntı varsayımlarında hangi onarım sırası işe yarar? Mevcut şehir, tesis ve üç deprem senaryosu | Gerçek şehir verisi üzerine varsayımsal deprem olarak görünür. Kullanıcı M5,4, M6,5 ve M6,8 senaryolarını seçebilir. Kalibre yıkım veya gözlenmiş yol kapanması iddiası ek kanıta bağlıdır. [Manisa koşu raporu](../reports/MANISA_GERCEK_KOSU.md) |
| **Buffalo · Yoğun kar adayı** | Kar sonrasında erişim hangi koridorlardan daha erken geri gelir? Çok istasyonlu kar, kapanma veya temizleme kayıtları, iş süreleri | Aralık 2022 günlük kar gözlemi örnek olarak okundu. Kapanma ve operasyon verisi kabul edilene kadar küreme kararı Atlasova'da sınanır. [NOAA günlük istasyon arşivi](https://www.ncei.noaa.gov/products/land-based-station/global-historical-climatology-network-daily) |

Türkiye'de gözlenmiş olayla bina hasarı kıyaslanacaksa Kahramanmaraş 2023 araştırma adayıdır. Noto'nun tarihli yol gözlemleri ile İstanbul'un varsayımsal deprem çıktıları iki farklı kanıt sunar. Bina hasarı olasılığı için yapı tipi, yaş, kat, zemin, uygun kırılganlık ve dış hasar kaydı gerekir. Hastane işlevselliği için yapı hasarının yanında tesisin ve hizmet altyapısının durumu gerekir. [Copernicus EMSR648](https://mapping.emergency.copernicus.eu/activations/EMSR648/), [FEMA Hazus yöntemi](https://www.fema.gov/sites/default/files/2020-10/fema_hazus_earthquake_technical_manual_4-2.pdf#page=147)

### 4.1 İstanbul'da bina yaşı ve kat sayısı

| Kaynak ve doğrulama | Çözünürlük | Üründe kullanılabilecek bilgi |
|---|---|---|
| **İBB Mahalle Bazlı Bina Sayıları.** Resmî CSV okundu. 2016–2017 MAKS temelli 959 mahalle satırı var. Yapım dönemi ve kat grubu sayımları ayrı sütunlarda | Mahalle | Tarihsel bina stokunu dağılım olarak haritala. Aynı bina için kat ve yapım yılı eşleşmesi yok. Kaynaktaki `5-9` / `9-19` başlıkları sınırı 9'da paylaşıyor. Resmî tanım netleşene kadar başlıkları kaynakta yazıldığı gibi koru. [İBB veri dosyası](https://data.ibb.gov.tr/dataset/be3582eb-09d7-42f8-84d3-b3817dc9ab0a/resource/cef193d5-0bd2-4e8d-8a69-275c50288875/download/2017-yl-mahalle-bazl-bina-saylar.csv) |
| **İBB Deprem Senaryosu Analiz Sonuçları.** Resmî CSV okundu. 959 benzersiz UAVT kimliğinin tamamı bina stoku tablosuyla eşleşti | Mahalle · Mw 7,5 gece senaryosu | Hasar sınıfları ve altyapı hasarı tahminlerini `SCENARIO` olarak göster. CSV'deki boru hasarı sayımlarından boru konumu, hastanede tedavi tahmininden tekil hastane kapasitesi türetme. [İBB senaryo dosyası](https://data.ibb.gov.tr/dataset/c13514d9-86b1-4b83-a9b9-1a15cb5f254c/resource/9c3ac492-de4b-4245-b418-7ad3df67a193/download/deprem-senaryosu-analiz-sonuclar.csv) |
| **Kadıköy Belediyesi 2021 yaş ve kat tabloları.** İki CSV de okundu. Yapım dönemi ve kat grubu ayrı tablolarda | Mahalle | Kadıköy için daha yeni yerel çapraz kontrol. Kat sınıfları İBB tablosundan farklıdır. Önce sınıflar, sınır tarihi ve payda uyumunu kaydet. [Yapım dönemleri](https://acikveri.kadikoy.bel.tr/tr/dataset/yapim-yillarina-gore-binalarin-mekansal-dagilimi), [kat sayıları](https://acikveri.kadikoy.bel.tr/tr/dataset/kat-sayisina-gore-binalarin-mekansal-dagilimi) |
| **OpenStreetMap bina etiketleri ve GlobalBuildingAtlas.** Şema ve örnek İstanbul yükseklik çalışması incelendi. İlçe/bina kapsam ölçümü bekliyor | Etiket bulunan bina veya bina bölümü, model yükseklik poligonu | `building:levels` ve tarih etiketleri yalnız kaynakta bulunan kayıtlarda. Yükseklik ve yükseklikten tahmini kat `MODEL_ESTIMATE` olarak ayrı tutulur. Atlas'ın veri parçasına göre lisansı kontrol edilir. [OSM bina öznitelikleri](https://wiki.openstreetmap.org/wiki/Building_attributes), [İTÜ İstanbul Bina Atlası](https://earth3bee.itu.edu.tr/tr/haberler/2026/03/03/i-stanbul-bina-atlas%C4%B1), [GlobalBuildingAtlas veri makalesi](https://essd.copernicus.org/articles/17/6647/2025/) |

İBB ilçe kitapçıkları, kurumun çalışmada bina bazında yapım yılı, kat sayısı ve yapı türü alanları olan CBS envanteri kullandığını anlatıyor. Bu taramada bina geometrisiyle kesin kat ve yapım yılını birlikte içeren, İstanbul genelini kapsayan kamuya açık, indirilebilir ve yeniden kullanımı doğrulanmış bir dosya bulunamadı. İlk kapsam **mahalle ölçeği senaryo kıyasıdır**. Kurumdan paylaşım sağlanırsa alan kapsamı, güncellik, yeniden dağıtım izni ve ölçülen alan oranı doğrulandıktan sonra bina ölçeği açılır. Mahallenin istatistiği tekil binaya gerçek özellik olarak atanmaz. [İBB–Kandilli ilçe kitapçıkları](https://depremzemin.ibb.istanbul/tr/olasi-deprem-kayip-tahminleri-ilce-kitapciklari), [İBB raporundaki envanter açıklaması](https://depremzemin.ibb.istanbul/uploads/prefix-eyup-666ad59fd47f4.pdf#page=16)

İki belediye dosyasının resmî kaynak kaydında **İBB Açık Veri Lisansı** yazıyor. Orijinal CSV'ler Windows-1254 ile okundu. Birleştirmede mahalle adları yerine UAVT kodları kullanıldı. Bu kontrol dosya birleştirmesini doğrular. Mahalle poligonlarıyla eşleşme ve güncel bina stoku temsili sonraki veri kabul adımlarıdır.

### 4.2 İBB senaryolarını ve akademik çalışmaları kullanma

İBB–Kandilli 2019 çalışması bir **Mw 7,5** referans olayı, **15 simülasyon senaryosu** ve **72, 475 ve 2475 yıl** dönüş periyotlarına karşılık gelen yer hareketi dağılımlarını kapsıyor. Yayımlanan 39 ilçe kitapçığı Mw 7,5 referansındaki ilçe ve mahalle sonuçlarını kullanıyor. Bu turda doğrulanan açık CSV tek gece senaryosuna ait. Diğer simülasyon girdilerini veya sarsıntı gridlerini bulursak kapsama ve yeniden kullanım şartlarına göre ayrı vaka olarak ekleriz. Dönüş periyotları Atlasova'nın “çok iyi, orta, çok kötü” etiketlerine doğrudan eşlenmez. [İBB–Kandilli proje kapsamı](https://depremzemin.ibb.istanbul/en/istanbul-province-possible-earthquake-loss-estimates-update-project), [39 ilçe kitapçığı](https://depremzemin.ibb.istanbul/tr/olasi-deprem-kayip-tahminleri-ilce-kitapciklari)

| Çalışma | Bu projeye katkısı | Kapsam koşulu |
|---|---|---|
| **Bakioğlu ve Karaman, 2018** | Bina ve köprü hasarından yol işlevine, oradan hastane erişimine giden uçtan uca yöntem | Modelin kullandığı hasar ve trafik varsayımları olay gözlemi yerine geçmez. [International Journal of Disaster Risk Reduction](https://doi.org/10.1016/j.ijdrr.2018.05.018) |
| **Byun ve D’Ayala, 2022** | Kadıköy–Üsküdar örneğinde doğrudan yol hasarı ile komşu yapı molozunu ayrı modelleme ve bölgesel erişim kaybını haritalama | Çalışma alanı sınırlı, İBB'den sağlanan veriler ve model varsayımlarına bağlı. Pilot bölge ve çoklu gerçekleşme tasarımı için kullanılır. [Scientific Reports](https://www.nature.com/articles/s41598-022-11991-2) |
| **Konukcu, Karaman ve Şahin, 2017** | Tarihsel hava ve uydu görüntülerinden bina yapım dönemini tahmin etme yöntemi | Arşiv görüntüsü, izin ve mekânsal eşleşme gerekiyor. İlk ürün için bina bazlı güncel açık envanter olarak kabul edilmez. [İTÜ araştırma kaydı](https://research.itu.edu.tr/en/publications/determination-of-building-age-for-istanbul-buildings-to-be-used-f/) |
| **Akçay Pehlivanoğlu, 2024** | Kat, dönem, kullanım ve taşıyıcı tip içeren İstanbul stok modelinde eksik kaynaklar için kullanılan varsayımları inceleme | Tez girdileri ve varsayımları doğrulanmadan doğrudan hasar kalibrasyonuna alınmaz. [ODTÜ açık tez arşivi](https://open.metu.edu.tr/handle/11511/109796) |
| **İstanbul 2000 sonrası yapı stokunda karşılaştırmalı hasar çalışması** | Aynı yer hareketinde farklı kırılganlık yaklaşımlarının sonuçları değiştirebildiğini gösterir. Deprem modelinde yöntem duyarlılığı tasarlamak için referans | Eğri seçimi ancak pilotun yapı tipleri ve veri niteliğiyle gerekçelendirilir. [Teknik Dergi](https://dergipark.org.tr/en/pub/tekderg/article/326939) |

### 4.3 İstanbul için ilk uygulanabilir araştırma

1. **Kadıköy–Üsküdar çalışma alanını dondur.** İBB stok ve hasar tablolarını UAVT koduyla yıl uyumlu mahalle sınırına bağla. Geometriyle eşleşmeyen mahalleler, mahalle sınırı değişiklikleri ve eksik değerler için ayrı rapor üret.
2. **Yol ve hizmet envanterini kabul et.** Tarihli araç ve yaya ağı, köprüler ile hastane girişlerini eşleştir. Hastanenin faal olup olmadığına dair olay verisi yoksa en az iki açık varsayım tanımla.
3. **Üç bileşeni sökülebilir kur.** Yol kesimi durumu için köprü etkisi, bina komşuluğuna bağlı moloz varsayımı ve tesis devre dışı kalması ayrı ayrı çalıştırılabilsin. Tek tek ve birlikte uygulanınca hangi bölgelerin erişim kaybettiği karşılaştırılsın.
4. **İki doğrulama katmanını ayrı tut.** İBB senaryosuyla mahalle ölçeğinde dağılım veya sıralama uyumunu ölç. İBB çıktısını girdide kullanan bir koşu için aynı değere bakarak bağımsız doğrulama ilan etme. Tarihli kapanma veya yolculuk ölçümü gelirse koridor bazında dış doğrulamayı ayrı tasarla.
5. **Yayın sınırını kaydet.** Açık ilk çıktı mahalle bina stoku, İBB referans senaryosu ve koşullu hastane erişim planıdır. Sokak veya binaya özel sonuç için gerekli öznitelikler, ölçüm kaynağı ve yayın izni ayrıca kabul edilir.

### 4.4 Barcelona sıcak hava ve sağlık pilotu

2022 yazı için Ballester ve arkadaşları 35 Avrupa ülkesinde **61.672 ısıyla ilişkili ölüm** tahmin etti. Bu, haftalık mortalite ve sıcaklık serilerinden üretilen bölgesel epidemiyolojik tahmindir. Barcelona Halk Sağlığı Ajansı (ASPB), 2025 kenti için **370 ısıya atfedilebilir ölüm** tahmin etti. Ajansın TEMOB çalışması ise **1987–2016** serilerinden 73 mahalledeki ısı–mortalite ilişkisini tarihsel olarak gösteriyor. Bu üç kaynak farklı alan, dönem ve model kapsamlarında okunur. TEMOB tarihsel mahalle kıyası, ASPB 2025 şehir genelinde ayrı bir sağlık referansı olarak kullanılır. [Avrupa 2022 çalışması](https://www.nature.com/articles/s41591-023-02419-z), [ASPB 2025 raporu](https://www.aspb.cat/wp-content/uploads/2026/02/Mortalitat-atribuible-calor-Barcelona-2025.pdf), [TEMOB dönem ve kapsamı](https://www.aspb.cat/es/noticia/temperatura-mortalitat-web/)

#### Gerçek verili örnek senaryo kartı

Örnek, **Barcelona El Raval (XEMA X4) istasyonunda bir günlük gündüz sıcaklık şiddetini** belgeliyor. ASPB 2025 çalışması, 2015–2024 yaz günlük maksimumlarının 98. yüzdeliğini **34,3 °C**, bundan 2 °C fazlasını **36,3 °C** olarak veriyor. Meteocat'ın 2026 belediye tablosunda Barcelona için gündüz yoğun ısı eşiği **34,3 °C**, yoğun gece ısısı eşiği ayrı bir ölçü olarak **27,0 °C**. El Raval'ın 1 Mayıs–30 Eylül 2025 arasındaki **153 günlük maksimumu** Meteocat verisinden okundu. Aşağıdaki günler karşılaştırma ve arayüz örneği olarak seçildi. [ASPB 2025 eşikleri ve yöntem](https://www.aspb.cat/wp-content/uploads/2026/02/Mortalitat-atribuible-calor-Barcelona-2025.pdf#page=12), [Meteocat belediye eşikleri](https://www.meteo.cat/wpweb/divulgacio/la-prediccio-meteorologica/situacio-meteorologica-de-perill/distribucio-territorial-de-llindars/), [XEMA günlük gözlemler](https://analisi.transparenciacatalunya.cat/d/7bvh-jvq2)

| Ürün etiketi | Açık kural | El Raval'da gözlenen örnek |
|---|---|---|
| **Çok iyi · elverişli** | Günlük maksimum **34,3 °C ve altı** | **15 Ağustos 2025 · 31,4 °C** |
| **Orta · referans** | **34,3 °C üstü, 36,3 °C ve altı** | **14 Ağustos 2025 · 35,5 °C** |
| **Çok kötü · stres** | **36,3 °C üstü** | **16 Ağustos 2025 · 37,3 °C** |

Bu üç etiket yalnız **gündüz maksimumunun senaryo sınıfını** anlatır. “Orta” burada o yazın ortalaması anlamını taşımaz. Eşiğin altında da sağlık yükü oluşabilir. Çok günlük vaka açılırken ardışık eşik aşımı, gece sıcaklığı, nem verisi ve olay penceresi ayrıca kayıt altına alınır. Tek günlük istasyon örneği mahalle sıcaklık haritasına veya resmî uyarıya dönüştürülmez. [Meteocat sıcak dalgası tanımı ve süre ölçütü](https://canalsalut.gencat.cat/ca/inici/nota-premsa/?id=525122), [ASPB ısı ve mortalite yöntemi](https://www.aspb.cat/wp-content/uploads/2026/02/Mortalitat-atribuible-calor-Barcelona-2025.pdf)

#### Veri durumu ve ilk teslim

| Veri | Doğrulanan durum | Kullanım |
|---|---|---|
| Meteocat günlük hava ve belediye eşikleri | El Raval maksimumları ve 2026 Barcelona gündüz/gece eşikleri okundu. Fabra, Raval ve Zona Universitària istasyonları rakım ve kentsel doku farkıyla ayrı ele alınır | Geçmiş olay kartı ve çok istasyonlu hava sıcaklığı araştırması. [Meteocat istasyon listesi](https://meteo.cat/observacions/llistat-xema), [günlük veri kaynağı](https://datos.gob.es/es/catalogo/a09002970-datos-meteorologicos-diarios-de-la-xema) |
| ASPB/TEMOB ve belediye atlası | TEMOB'un çalışma dönemi ve 73 mahalle kapsamı yayımlanmış. ASPB 2025 raporu şehir düzeyinde. Tarihli mahalle mortalite girdisinin indirilebilirliği, tekrar kullanım ve çözünürlük koşulları açık | Sağlık bağlamı ve geçmiş harita kıyası. Şehir toplamı nüfus oranıyla mahallelere dağıtılmaz. [ASPB TEMOB](https://www.aspb.cat/documents/temob/), [Barcelona Isı Dayanıklılık Atlası](https://coneixement-eu.bcn.cat/widget/atles-resiliencia/en_index_calor.html) |
| Serinleme merkezleri | Belediye ağı ve açık veri kataloğu yayımlanmış. Bu kontrolde katalogdaki doğrudan CSV bağlantısı 403 döndürdü | Dosya okunup olay tarihine uygun açılış günleri ve saatleri doğrulanınca erişim hesabına girer. İzinli kamu alternatifi veya kurumdan sürümlü export beklenir. [Belediye merkez ağı](https://www.barcelona.cat/barcelona-pel-clima/en/specific-actions/climate-shelters-network), [katalog kaydı](https://datos.gob.es/ca/catalogo/l01080193-red-de-refugios-climaticos-en-la-ciudad-de-barcelona) |
| MoMo ve Eurostat | MoMo ulusal, özerk bölge ve il seviyesinde. Eurostat mevcut olduğu yerlerde haftalık ve NUTS 3 düzeyinde | Bölgesel geçmiş yük ve karşılaştırma. Mahalle düzeyinde günlük sağlık etiketi olarak kullanılmaz. [ISCIII MoMo](https://momo.isciii.es/panel_momo/), [Eurostat haftalık mortalite](https://ec.europa.eu/eurostat/databrowser/view/demo_r_mweek3/default/table) |

Barcelona hackathon web akışında sıcak hava kanıtını taşır. El Raval gözlem kartı ve ASPB sağlık bağlamı ilk teslimdir. Maruziyet haritası için mekânsal olarak uygun hava ve nüfus katmanları gerekir. Olay tarihli merkezler, yaya ağı ve nüfus birlikte doğrulanınca **“öncelikli bölgelerde serinleme açığı”** hesabı açılır. Güncel mahalle sağlık sonuçları olmadan mortalite göstergesi yalnız ASPB'nin yayımladığı tarihsel çözünürlük ve dönemle sunulur.

### Veri kabul sırası

1. Dosya açılır. URL veya kurum referansı, sürüm, tarih, lisans, SHA-256, format, birim, çözünürlük, CRS, erişim durumu ve kapsam manifestte tutulur.
2. Tarih, birim, CRS ve alan örtüşmesi doğrulanır. Boşluklar, tekrarlar, sıra hataları ve mekânsal eşleşme oranları kalite raporuna girer. Yol örneğinde kaynak geometrisinin olay tarihi ve OSM eşleşme dışı kalan kesimleri kaydedilir.
3. Çıktının türediği nüfus, ağ, tesis ve olay tarihleri görünür. Olay anındaki ölçüm ile başka yılların girdilerinden üretilen retrospektif hesap açıkça etiketlenir.
4. Gözlenen cevap verisi, model girdisi ve ayar seçmek için kullanılan kanıt ayrı dondurulur. Pilot yalnız gözlemle kıyaslanmış iddialarda doğrulama işareti taşır.
5. Yeniden dağıtım koşulları kayıt altına alınır. Yayımlanabilirliği belgelenmemiş katman için kamusal pakette izinli özet veya kaynak referansı bulunur.

### 4.5 Başka bir şehre aynı yöntemi uygulama

**Aynı motor, yeni şehir paketi, yerel varsayımlar ve yeniden doğrulama.** Şehir kimliği, girdiler ve desteklenen vaka seçenekleri yapılandırmadan gelir. València'nın değerleri, Barcelona'nın ısı eşikleri veya Cape Town tahmin modelinin o serideki başarısı otomatik olarak başka bir kente taşınmaz.

| Hesap ailesi | Yeniden kullanılabilecek parça | Yeni şehirde zorunlu kontrol | Veri eksikse sunulabilecek sonuç |
|---|---|---|---|
| Sel ve yol onarımı | Ağ bozulması sözleşmesi, erişim hesabı ve aynı bütçeli onarım kıyası | Yerel taşkın alanı, derinlik ürünü veya kapanma listesi. Eşzamanlı ağ ve ulaşım modu, tesislerin durumu, yol etki eşikleri ve maliyet varsayımı | Taşkın alanı varsa erişim için açıkça varsayımsal yol etkisi. Olay alanı da yoksa sel sonucu kapalı |
| Deprem ve yol onarımı | Yol/tesis etkisi sözleşmesi ve çoklu gerçekleşme kıyası | Yerel sarsıntı girdisi, zemin ve yapı/altyapı kırılganlığı. Mümkünse tarihli yol ve tesis gözlemi | Sınırları açık parametrik stres testi. Bina ve hizmet hasarı için gereken veri yoksa ilgili gösterge kapalı |
| Isı ve serinleme | Yaya erişimi, aday tesis kıyası ve ısı önceliği bileşenleri | Yerel gündüz/gece eşiği, gözlem çözünürlüğü, nüfus, açık tesisler ve yaya ağı. Kırılganlık ile erişim ayrı kontrol edilir | Yeterli istasyonla şehir/istasyon düzeyi ısı. Ağ ve tesis varsa serinleme erişimi. Mahalle sağlığı iddiası uygun yerel kanıta bağlı |
| Kuraklık ve su | Yağış göstergesi, zaman serisi sınaması, eşik hesabı ve kapsama motoru | Şehre gerçekten hizmet eden kaynaklar, birim, kapasite, zaman düzeni ve yerel eşik. Tahmin modeli yerel seride yeniden sınanır | Yalnız yağış varsa SPI görünümü. Doluluk eşiği ve şehir su alarm tarihi kapalı. Aday ve ağ varsa varsayımsal erişim çalışması ayrıca açılabilir |
| Kar | Yol ağı ve müdahale sırası bileşenleri | Yerel kar/buzlanma ve gözlenen yol durumu, küreme ekipleri, vardiya ve iş süreleri | Atlasova stress testi veya bilgisi bulunan yerel parametrik yol senaryosu. Süre verisi olmadan ekip çizelgesi üretilmez |

1. **İlk soruyu seç.** Örneğin yeni belediyede taşkın poligonu, araç ağı, nüfus ve hastane konumları var. Önce yalnız **“Bu sel senaryosu hastane erişimini nerede bozuyor?”** sorusunu aç. Kapanma kayıtları yoksa kapanmaları varsayım olarak kaydet. Yerel maliyet girdileri yoksa bütçeyi sentetik planlama birimi olarak işaretle.
2. **Şehir paketini hazırla.** Mevcut `new_city` akışıyla kimlik, çalışma alanı, yerel metrik CRS ve saat dilimini tanımla. Ortak bağdaştırıcıya veri eşlemesi yap. Birim, NoData, yol yönü, nüfus toplamı, ağa eşlenemeyen nüfus ve açık tesisleri doğrula. Yerel veri formatı yeni bir dönüştürücü gerektirirse dönüştürücüyü yeniden kullanılabilir yaz. [Yeni şehir akışı](../MVP.md#53-yeni-şehir-ekleme-akışı), [veri şablonları](VERI_GIRISI.md)
3. **Aktarım varsayımını kayda al.** Kullanılan yöntem sürümü, hangi ayarların taşındığı, hangi eşik ve ağırlıkların yerelden seçildiği ve hangi girdinin eksik olduğu görünür. Varsayılan bir değerin bir şehirde çalışmış olması yeni kentte kalibrasyon kanıtı sayılmaz.
4. **Önce referans, sonra yerel olay.** Afet öncesi ağda birkaç koridor ve tesis eşleşmesini incele. Sonra yerel olayı aynı hedefle çalıştır. Model seçimi için kullanılan olaylarla doğrulama için ayrılan olayları ayır. Tek olay varsa kapsamı ve belirsizliği raporla. Bağımsız veri yoksa ürün **“yerelde hesaplandı, gözlemle sınanmadı”** düzeyinde kalır.
5. **Sürümle ve yayımla.** Şehir hazırlığı, açılan her gösterge, yöntemin yerel kanıtı ve kapalı modüllerin gerekçesi aynı export'tan gelir. Kullanıcı yeni şehri seçince o şehrin sonuçlarına ve dayanağına gider. Farklı çözünürlük, hizmet, eşik, payda veya kanıt düzeyiyle sonuçlar varsa şehir sıralaması üretilmez.

**Aktarımı nasıl kanıtlarız?** Aynı sel ve erişim yöntemi ikinci bir yerel şehir paketinde, şehir koşuluna özel motor kodu eklemeden çalışmalı. Şehir ayarları, gerekiyorsa genel veri dönüştürücüsü, eksik alanlar ve yerel kontrol sonucu kayda girmeli. Şemadan geçmek teknik aktarımı, bağımsız olay verisiyle tutarlılık ise yerel doğrulamayı gösterir. Atlasova ve València'nın aynı motorla açılması ilk teknik kontrol, yeni gerçek şehir koşusu sonraki genelleme kontrolüdür.

## 5. Hesaplama ve kanıt

### 5.1 Ortak akış

```mermaid
flowchart LR
    S["Kaynak ve manifest"] --> C["Şehir paketi ve kalite kontrolü"]
    C --> H["Tehlike veya gözlenen değişim"]
    H --> A["Hizmet erişimi"]
    A --> P["Aynı bütçeyle müdahale planları"]
    P --> G["Bölge ve müdahale geometrileri"]
    G --> W["Harita, kıyas ve eylem planı"]
    V["Bağımsız gözlem veya geçmiş sınaması"] --> E["Kanıt ve yöntem kartı"]
    P --> E
    E --> W
```

- **Ağ bozulması** sel, deprem ve kar için yol hızını, açıklığını ve tesisin senaryo içindeki kullanılabilirliğini temsil eder.
- **Kapsama** sıcak hava ve su hazırlığı için yaya erişimini ve aday tesisleri temsil eder. Hesaplanan erişim ile ihtiyaç ağırlığı ayrı saklanır.
- **Önleyici altyapı** karşılaştırmanın tehlike girdisini değiştirir. Örneğin sel yatırımlarında aynı yağış ve başlangıç koşulu altında önlemli ve önlemsiz taşkın katmanı girilir. Uygun arazi, drenaj ve akış verileriyle dış hidrolik model çalışması ayrı bir iş paketidir. [USACE iki boyutlu taşkın modeli](https://www.hec.usace.army.mil/confluence/rasdocs/r2dum/latest/introduction/developing-a-2d-or-1d-2d-unsteady-flow-model)

Graf yönlü ve çok kenarlı kalır. Özgün kenar anahtarları ve kopuk bileşenler korunur. Fiziksel müdahale maliyeti bir kez sayılır. Önce, olay sonrası ve plan sonrası aynı alan, nüfus, hizmet ve eşikle hesaplanır. Kapasite bilinmiyorsa erişim `uncapacitated` olarak belirtilir.

| Metrik | Yorum |
|---|---|
| Erişimi kaybeden tahmini nüfus | Önce eşik içinde, olaydan sonra eşik dışında kalan eşlenmiş nüfus |
| Müdahaleyle ek erişim kazanan tahmini nüfus | Olay sonrasında eşik dışında, plan sonrasında eşik içinde olan eşlenmiş nüfus |
| Hâlâ erişemeyen ve eşlenemeyen nüfus | Plan sonunda eşik dışında kalan ile konumu ağa bağlanamadığı için ölçülemeyen ayrı gösterilir |
| Sonuç aralığı | Belirtilen ağ, tesis veya tehlike varyantlarında hesaplanır. Varyant aralığı ile tahmin kantili ayrı adlandırılır |
| Müdahale maliyeti ve süre | Birim ve dayanak görünür. Varsayımsal bütçe birimi yerel para birimi yerine kullanılmaz. Süre bilinmiyorsa sıra verilir |
| Dağılım ve eşitlik | Bölge farkı, mevcutsa veriyle belgelenmiş kırılganlık grupları ve düşük erişimli bölgeler görünür. Ağırlık ve payda açıklanır |

Toplam KPI farkı net değişimi, hücredeki geçişler nerede kayıp ve kazanım olduğunu verir. Erişim azalması ve artması aynı müdahalede mümkünse iki yön de gösterilir. Birden çok hasar gerçekleşmesinde geçişler aynı gerçekleşmenin önce ve sonrasından eşleştirilir. Ortalama, aralık ve gerçekleşme sayısı birlikte sunulur.

### 5.2 Karar motorunun deneyi

- Greedy, en ucuz önce ve en az 10 tohumla rastgele seçim aynı bütçe, aday havuzu, eşik, maliyet ve başlangıç durumuyla çalışır. Küçük Atlasova vakalarında tam arama referans alınır. Kısa liste politikası, durma nedeni ve zaman aşımı raporlanır.
- Farklı bütçe ve erişim eşiği değerleriyle duyarlılık eğrisi hazırlanır. Kırılganlık verisiyle ve onsuz seçim değişebiliyorsa neden gösterilir. Sıcaklık bütün hücreleri aynı oranda etkiliyorsa çıktı erişim planı olarak etiketlenir.
- Çoklu hasar gerçekleşmesinde ortalama ve kötü uç sonucu raporla. Birden çok senaryoda seçilen müdahalenin ne sıklıkla seçildiğini ve neye bağlı olduğunu göster.
- Ekip sayısı, seyahat, iş süresi ve önkoşullar varsa süreli plan sınanır. İlk çıktı erişimin ne zaman geri gelmeye başladığı, ikinci çıktı seçilen süre sonunda eşik içinde kalan tahmini nüfustur. İlk sürümde süreli optimizasyonun kanıt alanı Atlasova'dır.
- Olay zamanındaki gerçek yolculuk ve müdahale verisi yoksa pilotun kanıtı model içi karşılaştırma düzeyinde kalır. Gözlem varsa kapsamı, eşleşmeyen kesimleri ve hata ölçüsünü belirt.

### 5.3 Cape Town ve TimesFM sınaması

1. Kaynaklar, kapasite ve günlük veriden aylık hedef üretme kuralı yazılır. Eksik günler, tekrarlar, toplulaştırma ve kapasite değişimleri kayda alınır.
2. Tahmin hedefi, başlangıçları, test dönemi ve başarı ölçütleri skorlar görülmeden dondurulur. İlk aday ufuklar **1, 3 ve 6 ay**. Model seçimi yapılan dönemle nihai değerlendirme dönemi ayrılır.
3. TimesFM, mevsimsel ortalama ve bir önceki yılın aynı dönemi yöntemiyle aynı veri ve ufukta sınanır. Her başlangıçta yalnız o gün bilinebilen veriler kullanılır. Dış değişkenler için tarih ve erişilebilirlik kaydedilir. Checkpoint, sürüm ve lisans kayda alınır. [Google Research TimesFM](https://github.com/google-research/timesfm)
4. Yüzde puanla MAE, belirsizlik bandının kapsamı ve genişliği ölçülür. Eşik için yakalama, yanlış alarm ve uyarı süresi raporlanır. Yetersiz eşik olayı varsa bu metrikler buna göre işaretlenir.
5. Testten önce belirlenen kurala göre model seçilir. Basit yöntem daha iyi sonuç verirse onu yayımla. Su depolama eşiği, dağıtım şebekesinin kesinti tarihi olarak gösterilmez.

Yoğun kar için kısa vadeli istasyon tahmini ile uzun dönem mevsimsel eşik sıklığı ayrı sorulardır. İlk deney bunlardan birini seçer. Üç yıllık seri ön deneme olabilir. Mahalle düzeyinde nadir olay iddiası için gözlem yoğunluğu ve birden çok kışla yapılan değerlendirme gerekir. [NOAA GHCN-Daily](https://www.ncei.noaa.gov/products/land-based-station/global-historical-climatology-network-daily), [WMO iklim normalleri](https://community.wmo.int/site/knowledge-hub/programmes-and-initiatives/climate-services/wmo-climatological-normals)

### 5.4 Kanıt kartı

Her vaka **“Neyi sınadık?”** alanında şu bilgileri taşır: veri okundu mu, koşu yeniden üretilebildi mi, dış gözlem neyi karşılaştırmaya yetti ve hangi kapsam açık kaldı? Sonuç metrikleri ve doğrulama yöntemi kaynak raporuna bağlanır. Noto gibi gözlenen olayda yol tahmini sınanacaksa eşlenen, eşlenemeyen ve durumu bilinmeyen kesimlerin payı ayrı görünür.

### 5.5 Isı haritaları ve sağlık önceliği

| Harita | Hesap ve birim | Yayın koşulu |
|---|---|---|
| **Isı maruziyeti** | Hava sıcaklığı, gündüz/gece eşik aşımı ve süre. Yüzey sıcaklığı ayrı katman ve ölçüm saatiyle gösterilir | Hava sıcaklığını mahalle ölçeğinde çizmek için yeterli istasyon ve bağımsız mekânsal doğrulama ya da uygun çözünürlükte kabul edilmiş model ürünü. Tek istasyon varsa istasyon ve şehir bağlamı görünür |
| **Isıda sağlık önceliği** | Ölçülmüş veya modellenmiş maruziyet, doğrulanmış demografik kırılganlık ve ayrı gösterilen serinleme açığı. Puan, bileşen ve ağırlığıyla birlikte gösterilir | Puanın mekânsal düzeyi veri desteğiyle sınırlı. Ağırlık duyarlılığı, eksik veri, belirsizlik ve sıcak/gece etkisi ayrı gösterilir |
| **Serinleme erişimi** | Sıcak saatlerde açık serinleme tesisine yaya eşiği içinde ulaşabilen tahmini nüfus. Örnek karşılaştırma mahalle × yürüme eşiği × tesislerin çalışma saati | Tesisin açıklığı, ziyaret edilebilirliği, erişim modu ve varsa kapasitesi doğrulanır. Aday nokta senaryoda açık varsayılır ve bu durum işaretlenir |
| **Tarihsel sağlık kanıtı** | Kurumun yayımladığı ısıyla ilişkili toplulaştırılmış mortalite tahmini, göreli risk ve varsa güven aralığı | Kaynağın yayın düzeyi, paydası ve dönemi korunur. Güncel görünümde tarihsel ilişki olarak etiketlenir. Kaynağın model çıktısına `MODEL_ESTIMATE` niteliği taşınır |

Sağlık önceliği, mahalleler arasında nerede serinleme erişimi ve koruyucu hazırlık çalışmasının önce inceleneceğini açıklar. Kişi veya bina için ölüm olasılığı, müdahale başına önlenen ölüm ve zamanında yardım garantisi ürün çıktısı kapsamı dışındadır. Yaş ve sosyal kırılganlık uygun toplulaştırma düzeyinde kullanılır. Kamuya açık katmana birey, adres veya küçük hücreden sağlık kaydı girmez. [WHO Avrupa ısı eylem planı rehberi](https://www.who.int/europe/publications/i/item/9789289062930), [Barcelona Dayanıklılık Atlası](https://coneixement-eu.bcn.cat/widget/atles-resiliencia/en_index_calor.html)

İlk hesap **açıklanabilir bir öncelik sırası** ve aynı yerleşimin 10/15 dakika yürüyüş eşiğinde erişim farkıdır. Öncelik ağırlıkları sağlık uzmanı ve belediye planlamacısıyla gözden geçirilir. Modelde hava sıcaklığı arazi yüzey sıcaklığından doğrudan kopyalanmaz. Yüzey sıcaklığı, yerel istasyonlara karşı değerlendirilirse mekânsal yardımcı değişken olabilir. Su, enerji veya çalışma saati değişikliği yalnız belgelenmiş veriyle ya da açık senaryo varsayımıyla tesis durumunu değiştirir. [Barcelona mekânsal ısı–mortalite çalışması](https://pmc.ncbi.nlm.nih.gov/articles/PMC7177772/)

**Yeni epidemiyolojik tahmin için ayrı bir çalışma gerekir.** Yerel ve izinli toplulaştırılmış günlük tüm nedenlere bağlı mortalite, zaman uyumlu nüfus ve yaş grubu paydaları, karşılaştırılabilir hava ölçümleri ve yeterli zaman serisi gerekir. Yayımlanmış sıcaklık–mortalite ilişkisini kullanmak veya yetkili sağlık paydaşıyla dağıtılmış gecikmeli doğrusal olmayan model (DLNM) değerlendirmek seçeneklerdir. Model mevsimsellik, gecikmeli etki, uzun dönem eğilim ve küçük sayı belirsizliğini ele alır. Ayrılmış yaz dönemleri ve gerektiğinde mekânsal bloklarla sınanır. Bağımsız inceleme ve güven aralığı sağlanamıyorsa ürün yalnız öncelik, erişim ve yayımlanmış tarihsel kanıtı gösterir. [ASPB yerel model yöntemi](https://www.aspb.cat/wp-content/uploads/2026/02/Mortalitat-atribuible-calor-Barcelona-2025.pdf#page=10)

### 5.6 Google TimesFM ile hava tahmini sınaması

TimesFM, geçmiş istasyon serilerinden sıcaklık veya eşik aşımı önceliği tahmin etmek için **karşılaştırılacak aday**. Meteoroloji referansı, zamanında yayımlanmış Meteocat, AEMET veya uygun ECMWF tahmini. TimesFM tahmininin mekânsal düzeyi girdi verisi ve sonradan yapılan doğrulamayla sınırlıdır. Hava tahmini ile sıcaklığın sağlık etkisini değerlendiren model ayrı işlerdir. Avrupa'da yayımlanan bir örnek, önce hava tahmini alıp ayrı epidemiyolojik ilişkiyle sağlık etkisini değerlendiren Forecaster.Health hattıdır. [Google Research TimesFM](https://github.com/google-research/timesfm), [Forecaster.Health](https://forecaster.health/), [Avrupa tahmin değerlendirmesi](https://www.nature.com/articles/s41591-025-03954-7)

1. **Hedefi dondur.** İlk Barcelona deneyi istasyon bazında günlük maksimum, gece minimumu ve yerel ısı eşiğinin aşılıp aşılmamasını sınar. Önerilen ufuklar **1, 3 ve 5 gün**. Her girdi için başlangıç tarihi, saati, istasyon ve eksik veri kuralı kaydedilir.
2. **Aynı geçmiş karar anlarını kullan.** Basit süreklilik ve mevsimsel iklim ortalaması, TimesFM ve erişilebiliyorsa orijinal yayımlanma saatli meteoroloji tahmini aynı tarihlerde ve ufukta kıyaslanır. Reanaliz ve son ölçüm değerlendirme hedefi olabilir. Karar anında elde olmayan sıcaklık veya geleceğe ait gözlenen dış değişken model girdisi olmaz. Arşiv tahmini alınamazsa bu kıyas açık kalır.
3. **Olağan günleri ve aşırı günleri ölç.** Hava sıcaklığı için °C cinsinden hata ve yanlılık, eşik için yakalama ve yanlış alarm, olasılıksal çıktı için kantil başarımı ve bant kapsamı raporlanır. İstasyon, örnek sayısı, ufuk ve ayrılmış yaz dönemleri yazılır. Az sayıda aşırı gün güçlü bir başarı iddiasını desteklemez.
4. **Karara etkisini ölç.** Tahminle seçilen ilk hazırlık alanı ile gözlenen koşul altında seçilen alanı kıyasla. Yanlış alarm yüzünden gereksiz açılan tesisleri ve kaçırılan öncelikli erişim açıklarını senaryo düzeyinde raporla. Hedef farkı tesis kararı ve erişim üzerinden değerlendirilir.
5. **Yayımlamayı ölçüte bağla.** Checkpoint, lisans, veri dönemi ve ufuk belirtilir. TimesFM uygun doğrulamayı geçmezse meteorolojik referans veya daha iyi doğrulanan yöntem kullanılır. Başarılı sıcaklık tahmininden otomatik mahalle mortalite tahmini üretilmez.

### 5.7 Hangi model neye göre çalıştı?

Her koşu için model zinciri **tehlike girdisi veya tahmini → etki modeli → erişim hesabı → karar yöntemi** olarak kaydedilir. Gözlenen yol kapanması gibi doğrudan etki girdisi varsa etki modelinin yerini o kayıt alır. Tahmin kullanılmadığında zincirde tahmin modeli yoktur. Dört bileşen birbirinden bağımsız ve seçili koşuya bağlı açıklanır.

| Bileşen | Mevcut uygulama ve dayanak | Kanıt sınırı ve ürün planı |
|---|---|---|
| **Sel → yol/tesis etkisi** | CEMS veya yerel taşkın geometrisi, fiziksel yol bölümünün poligon içinde kalan oranıyla eşleştirilir. Orta kuralda varsayılan olarak %20'den itibaren yavaşlama, %60'tan itibaren kapanma. Köprü/tünel için ayrı kural var. Derinlik girdisi için ayrı bağdaştırıcı kodu mevcut. [Kesişim ve derinlik kuralları](../resilience/hazards/flood.py) | Poligon ve yol etkisi farklı kaynak niteliği taşır. Eşikler proje kuralıdır. Olay günündeki kapanma kayıtlarıyla kıyaslandığında yerel hata ayrıca raporlanır. [València senaryo koşusu](../reports/VALENCIA_GERCEK_KOSU.md) |
| **Deprem → yol ve köprü etkisi** | Büyüklük, derinlik ve uzaklıktan gösterim amaçlı yer ivmesi, sınıf bazlı kırılganlık eğrileri ve tohumlu Monte Carlo. Uygun veri varsa sarsıntı ızgarasını kabul eden kod yolu mevcut. [Deprem modülü](../resilience/hazards/earthquake.py) | Manisa koşusu parametrik. Yerel kapanma tahmini, bina yıkımı ve hastane işlevi için ayrı kanıt gerekir. Noto yol gözlemi ve İstanbul senaryo kıyası aynı doğrulama düzeyi olarak işaretlenmez. [Manisa koşusu](../reports/MANISA_GERCEK_KOSU.md) |
| **Sıcak → öncelik ve serinleme** | Şehir düzeyinde hava girdisinden eşik ağırlığı. Yerel kırılganlık katmanı varsa hücre ağırlıkları ayrışır. Mevcut veya aday merkezler yürüyüş grafında değerlendirilir. [Isı senaryosu](../resilience/hazards/heat.py), [kapsama motoru](../resilience/coverage_opt.py) | Tüm hücrelerin ağırlığı aynı oranda değiştiğinde aday sırası aynı kalabilir. Barcelona'da yerel maruziyet, demografi ve tesis açıklığıyla sınama planlandı. Sağlık kanıtı ayrı bir analiz hattı. |
| **Kuraklık → durum ve tahmin** | Yağışla SPI-3/6, uygun baraj serisiyle doluluk ve eşik zamanı. TimesFM ve basit yöntemler kayan başlangıçla kıyaslanır. [Kuraklık modeli](../resilience/hazards/drought.py), [TimesFM uygulama notu](TIMESFM.md) | Manisa ve València raporlarında yağış var, baraj serisi yok. Bu koşularda TimesFM çalıştırılmadı. Cape Town'da yeterlilik ve model seçimi yerel seriyle ölçülecek. |
| **Hizmete erişim** | Açık ve ağa eşlenmiş tesislerden yönlü ağ üzerinde en kısa seyahat süresi, nüfus hücresi ve seçili zaman eşiği. [Erişim hesabı](../resilience/access.py) | Nüfus model tahminidir. Kapasite verisi eksikse çıktı erişim göstergesi olarak kalır. Gerçek süre ve açık tesis bilgisi gelirse ayrı karşılaştırma yapılabilir. |
| **Müdahale sırası** | Ağ onarımında ve tesis kapsamasında ek katkıyı kullanan greedy ile aynı bütçe altındaki baseline'lar. [Karar motoru giriş noktası](../resilience/plan.py) | Aynı adaylar, maliyet, hizmet düzeyi, bütçe ve eşik karşılaştırma için korunur. Küçük senaryoda tam arama referansı kullanılır. Büyük senaryoda yöntem kıyası optimum garantisi vermez. |

Her **yöntem kaydı** iki düzeyi birbirine bağlar:

- **Ortak yöntem:** Hangi problem çözülüyor, yöntem ve sürümü ne, kaynak gösterilen çalışma/kurum veya proje kararı nedir, hangi girdi ve birimleri bekler, hangi durumlarda kullanıma uygun değil?
- **Şehirdeki çalıştırma:** Hangi dosya ve sürüm okundu, hangi alan/tarih kapsandı, hangi değer varsayılan veya yerel, kaynağın hangi sayfasına ya da sütununa dayanıyor, hangi baseline ve gözlemle hangi kapsamda sınandı, hangi sonuç ve katmanları üretti?

Bir parametrenin dayanağı **resmî eşik**, **yayımlanmış yöntem**, **yerel gözlemle kalibrasyon**, **uzman/proje varsayımı** veya **sentetik deney seçimi** olarak gösterilir. Bir makale kaynak göstermek katsayının o şehirde kalibre edildiği anlamına gelmez. Kanıt kartı **sentetik test**, **gerçek veriyle senaryo koşusu**, **bağımsız geçmiş dönem sınaması** ve **yerel dış gözlemle doğrulama** durumlarından hangilerinin gerçekten tamamlandığını gösterir. Her durumun yanına tarih, kapsam ve rapor konur.

## 6. Veri ve mimari planı

### 6.1 Üretim yolu

İlk web sürümü mevcut `web/` yapısında, sürümlü JSON/GeoJSON paketleriyle çalışır. Python boru hattı hesap ve kalite kontrolünden, web ise aynı paket üzerinden etkileşim ve gösterimden sorumludur. Hazır bütçe ve eşikler anında değiştirilebilir. Analist canlı hesap için mevcut `app.py` veya komut satırı girişini kullanır. Özel veri yükleme ya da serbest parametrelerle sunucu tarafı hesaplama kurumsal gereksinim doğrulanınca ikinci aşamaya alınır.

| Katman | Girdi ve çıktı | İş |
|---|---|---|
| Veri edinimi | Kaynak URL, yerel veri veya sentetik üretici → ham veri ve manifest | Sürümleme, indirme günlüğü, lisans, önbellek ve hata durumu |
| Şehir paketi | Nüfus, graf, tesisler ve alan → doğrulanmış v2 paket | Kütle korunumu, NoData, metrik CRS ve snap kontrolü |
| Senaryo koşusu | Şehir ve vaka → önceden hesaplanmış plan ızgarası | Ortak adaylar, seed, gerçekleşme sayısı, seçili plan ve yöntem kanıtı |
| Sunum paketi | Koşu → özet, geometri, bölge geçişi, hazırlık, kaynak ve eylem planı | Aynı sürümü referanslayan veriler, çapraz doğrulama, küçük istekler ve geri uyumluluk |
| Web görünümü | Kullanıcı seçimi → ilişkilendirilmiş görünüm | Paylaşılabilir durum, hata ve yükleme ayrımı, erişilebilir harita karşılığı |

Ham, cache ve işlenmiş paketler repoya girmez. Raporlar ve yayımlanmaya uygun küçük export'lar sürümlenir. Senaryo çalışması, giriş özetleri, kod commit'i, yöntem parametreleri, seed, saat, çalışma alanı ve çıkış kimliğiyle yeniden üretilebilir olur. Önceden hesaplanmış paket oluşana kadar mevcut geçerli paket servis edilebilir ve tarihi görünür kalır.

### 6.2 Mevcut hata düzeltmeleri

| Sorun | Uygulama yaklaşımı | Kabul örneği |
|---|---|---|
| Kuraklık genel bakışta eksik, kendi sayfasında çalışıyor | Ön girdi kontrolü tanılama olarak kalsın. Run sonu doğrulanan durum şehir, dizin, sekme ve eylem planına tek kaynaktan yansısın | ERA5 var, doluluk yok vakasında her ekranda sınırlı analiz ve aynı neden |
| Boş doluluk serisi güven verici alarm metnine dönüşüyor | Alarm kanıtı eksik, ufukta eşik geçilmedi, tarih var ve eşik zaten aşılmış durumlarını açık taşı | Atlasova'nın üç varyantı ve geçmişten mevcut durum testi |
| Eylem planı ilk deprem senaryosuna sabitleniyor | Varsayılan vaka açıkça yapılandırılır. Görüntülenen plan seçili vaka, yöntem, bütçe ve eşiği referanslar | Manisa M5,4 ve M6,5 arasında geçişte adımlar ve paylaşım bağlantısı değişir |
| Ulupark plan adımı haritada yok | Planın kullandığı resmi ve manuel tesisleri aynı kimlikle dışa aktar. Her adımın geometri referansını paket doğrulamasında çöz | Su planında Ulupark adımı haritada bulunur veya konum eksikliği girdide yakalanır |
| Harita erişim kaybının nerede olduğunu söylemiyor | Hücre geçişlerini plan özetinden çıkarmadan önce kararlı bölgelere topla ve sürümlü katmana yaz | Bölge toplamları aynı tanımlı şehir metriğiyle uyuşur |
| Hızlı seçim değişimi ve mobil taşma | İstek yaşam döngüsü, harita temizliği ve duyarlı tablo/kart görünümü | Son seçimin verisi kalır. 390 px'te sayfa genişliği taşmaz |

İlgili mevcut akışlar [koşu](../resilience/pipeline.py), [eylem planı](../resilience/action_plan.py), [web export](../resilience/web_export.py) ve [web uygulamasında](../web/app.js).

### 6.3 Sunum sözleşmesi

Mevcut `index.json`, `city.json`, `readiness.json`, `plans.json`, `action_plan.json` ve GeoJSON katmanları başlangıç noktasıdır. Yeni alanlar gerektikçe opsiyonel eklenir ve eski paketler için uygun boş durum tanımlanır.

| İhtiyaç | Tasarlanan içerik |
|---|---|
| Kimlik ve seçim | Veri ve koşu sürümü, şehir, vaka, üçlü şiddet varyantı, tehlike, hizmet, eşik, bütçe, yöntem, başlangıç ve gerçekleşme kimliği |
| Hazırlık | `READY` / `DEGRADED` / `MISSING`, kısa kullanıcı gerekçesi, eksik girdi ve son başarılı çalıştırma |
| Harita | Belediye bölgesi ya da kararlı grid kimliği, agregat nüfus, evre bazında erişim, geçiş türü, birim ve kaynak |
| Plan | Müdahale kimliği, geometri referansı, adım, önkoşul, maliyet birimi, katkı, kümülatif katkı ve belirsizlik bilgisi |
| Kanıt | Gözlem kaynağı, değerlendirme alanı ve tarihi, ölçütler, örnek büyüklüğü, sınırlamalar ve rapor referansı |
| Kaynak türleri | `OBSERVED`, `MODEL_ESTIMATE`, `FORECAST`, `SCENARIO`, `SYNTHETIC` ve doğru `source_kinds` |
| Ortak envanter | Geometri ve kalıcı varlık kimliği, kaynak tarihi, öznitelik bazında kaynak türü, başka varlığa bağlantı ve seçili vaka için kullanım açıklaması |
| Senaryo dayanağı | Varyantı sınıflandıran değişken, eşik, birim, sınır kuralı, referans/geçerlilik dönemi, kaynak sürümü, olay örneği, dönüşüm ve kanıt durumu |
| Isı ve sağlık katmanı | Hava/yüzey sıcaklığı ayrımı, gündüz/gece geçerliliği, maruziyet, öncelik bileşenleri ve sağlık kanıtının yayımlanmış coğrafi ve zamansal çözünürlüğü |
| Yöntem ve sonuç bağı | Ortak yöntem ve çalıştırma sürümü, modele giren manifest kayıtları, parametre bazında dayanak, doğrulama türü, üretilen KPI/katman/plan referansları ve varsa doğrudan indirilebilir inceleme kaydı |

Harita ve export EPSG:4326, mesafe, alan ve snap uygun yerel metrik CRS ile hesaplanır. Bölge katmanları aynı baz geometriyi kullanır. Nüfus ağırlıkları ve toplama işlemi doğrulanır. Açık paket hücre başı kişisel kayıt içermez. Boyut sınırı aşılırsa geometri sadeleştirilir veya bölünür, nüfus kütlesi korunur.

İki ayrı olay koşusu aynı klasörde yarım güncelleme bırakmamalı. Koşu geçici dizinde üretilir, şema ve çapraz referans testlerini geçince sürümlü olarak işaretlenir. Dizin en son güncellenir. Başarısız kaynak yeniden denendiğinde nedeni ve en son kullanılabilir sürüm korunur. Eski koşu silinmeden yeni çıktının bütünlüğü doğrulanır. Yeni pakette her ana KPI, katman ve plan bir koşu kimliğini ve ilgili yöntem kayıtlarını çözebilmelidir. Sonuç başka şehrin veya başka sürümün yöntem kaydını gösteremez.

## 7. Kurum kullanımı ve işletim

### 7.1 Analist ve inceleme akışı

1. **Yeni vaka aç.** Analist bölge, tehlike, hizmet, olay veya tahmin tarihi ve amaç girer. Dosya gereksinimleri [veri girişi rehberindeki](VERI_GIRISI.md) şablonlardan gelir.
2. **Veriyi içeri al ve kontrol et.** Tarih, kapsam, birim, lisans, dosya sürümü, geometri, eksik değer ve tesis id'leri kontrol edilir. Hata satırı, kaynak ve düzeltilmesi gereken alan raporlanır.
3. **Planı çalıştır.** Girdi listesi ve bütçe grubu dondurulur. Sonuçta çalışma kimliği, koşu durumu, harcanan süre ve uyarılar görünür.
4. **İncele.** Bir analist sayıları ve harita mutabakatını, bir alan uzmanı kaynakları ve önerinin uygulanabilirlik varsayımlarını kontrol eder. Farklı aday havuzu, maliyet veya tesis durumu istenirse yeni bir sürüm olarak koşulur.
5. **Paylaşılabilir sürüm oluştur.** Kapsam, veri niteliği ve kaynakların gösterimi onaylanır. Eski bağlantılar eski hesap sürümünü açar. Geri alma, önceki onaylı pakete dönmekle yapılır.

İlk sürümde bu akış repo komutlarıyla yürür. Kurum pilotu talep ederse özel çalışma alanı, doğrulanmış dosya yükleme ve inceleyici rolü eklenir. Bu aşamada iş kuyrukları, uzun hesap durumu, iptal ve aynı girdiyle güvenli tekrar ayrı kabul testlerine girer. Kamusal kullanıcı kendi konumunu paylaşmadan siteyi kullanır. Kişisel kimlik, konum izi ve hassas sağlık verisi toplanmaz.

### 7.2 Pilot işletimi

| İş | Kural |
|---|---|
| Veri güncelliği | Olay ve tarihsel seri paketlerinde veri kesim tarihi. Periyodik güncelleme açılırsa değişiklik kaydı, son başarılı koşu ve sonraki kontrol tarihi |
| Sağlık kontrolü | Paket şemaları, dosya bağlantıları, işaretlenen geometriler, pilot giriş sayfası, örnek plan ve veri eskimesi |
| Sorun çözme | Bir katman hatası diğer katmanları gizlemez. Paketin ana sayıları güvenilir değilse vaka paylaşım dışı kalır ve son geçerli sürüm işaretlenir |
| Geri dönüş | Son doğrulanmış paket, web varlıkları ve sürüm dizini saklanır. Geri dönüş provası pilot öncesi yapılır |
| İzleme | Hesap süresi, istek başarısızlığı ve paket büyüklüğü kişisel veri toplamadan ölçülür. Yerel tanılama ile kamusal metrik ayrılır |
| Güvenlik | Ortam anahtarları repo dışında tutulur. Kurum girdileri varsa erişim rol bazındadır. Yüklenen dosya türü, boyutu ve içerik sınırları doğrulanır |
| Lisans ve atıf | Harita ve export üzerinde doğru kaynak atfı. Geçici erişim engelinde izinli başka kaynak veya açık eksik veri mesajı |

İlk gösterim yerel veya ekip tarafından yetkilendirilmiş ortamda hazırlanır. Harici yayın, ücretli hizmet ve kurum verisini dışarı açma ürün sahibinin açık kararıyla ilerler.

## 8. Uzun vadeli uygulama sırası ve sahiplik

| Faz | İş | Çıkış kanıtı |
|---|---|---|
| **F0 · Referansı dondur** | Mevcut şehir paketleri, branch ve verinin tarihi kaydedilir. València ekip arkadaşının veri işi olarak kalır. Ortak tüketim sözleşmesi ve València entegrasyon noktası belirlenir | Temiz başlangıç, mevcut sayıların kaydı, tiny_city regresyonu ve pilot veri kontrol listesi |
| **F1 · Sistem tutarlılığı** | Run sonu hazırlık, alarm durumları, seçili senaryo, aday geometrileri ve sürümlü paket bütünlüğü düzeltilir. Sonuç ve yöntem kaydı aynı koşudan üretilir | Manisa ve València örneklerinde ortak durum, doğru alarm metni, geçerli geometri, seçime bağlı eylem planı ve kaynağı çözülen KPI örneği |
| **F2 · Atlasova ve mekânsal çıktı** | Ortak şehir envanteri üretilir. A1, A3 ve A5 üçer varyantla önce bağlanır. Erişim geçişleri ve adım geometrileri export edilir. A2, A4, A6, A7 ve A8 ile kapsam tamamlanır. Her varyantın kaynak veya sentetik dayanağı belgelenir | Sentetik test matrisi, kaynak eşik kartları, katman bağımlılıkları, bölge toplamlarının mutabakatı ve çevrimdışı demo |
| **F3 · İnteraktif ürün** | Açılış, rehber, harita lejantı, şiddet ve bütçe/eşik seçimi, varyant kıyası, eylem planı, kaynak ve paylaşım. “Nasıl hesaplandı?”, “Bu veri neyi değiştirdi?” ve “Neden bu düzey?” açıklamaları | Masaüstü ve mobil tarayıcı, paylaşım ve klavye akışı, aynı envanterden iki afetin açıklamalı gösterimi |
| **F4 · Gerçek veri kanıtı** | València paketi ortak arayüzle doğrulanır. Bağımsız Cape Town veri paketi, dondurulmuş sınama ve model seçimi tamamlanır | İki pilotun veri manifesti, yeniden üretilebilir koşusu, kanıt raporu ve ürün ekranı |
| **F5 · Kontrollü pilot ve sürüm** | Alan uzmanıyla sonuç inceleme, anlaşılabilirlik testleri, erişilebilirlik ve performans, bozuk paket ve geri dönüş provası | Sürüm kontrol listesi, kabul tutanağı, sınırlar ve açık işler |
| **F6 · Kanıt kapsamını genişlet** | İBB–Kandilli senaryo kıyası ve Kadıköy–Üsküdar koridorları. Noto tarihli yol gözlemleriyle dış doğrulama. Gerektiğinde Türkiye deprem olayı, kar saha verisi ve kurum akışları | İstanbul'da veri kapsamı ve varsayım raporu, Noto'da tarihli gözlem kıyası ve mevcut ürünle uyumluluk |
| **F6 · Barcelona sıcak pilotu** | Sürümü ve tarihi doğrulanmış hava, açık tesis ve nüfus katmanlarını bağla. ASPB tarihsel göstergelerini yorumla. Yeterli geçmiş tahmin arşivi varsa TimesFM kıyasını aç | Raval eşik kartı, maruziyet ve serinleme kapsamı haritası, sağlık verisinin dönem ve ölçek kaydı, uygun veriyle geriye dönük tahmin raporu |

**İş bölümü.** Hackathon sahipliği Bölüm 0.3'tedir. Uzun vadeli ortak değişiklikler önce Atlasova ve Manisa üzerinde test edilebilir. València ve Barcelona'nın son koşuları hazır olduğunda aynı sözleşmeyle entegre edilir.

**Bağımlılıklar.** F1, eylem planı ve paylaşılabilir görünümün ön koşuludur. F2'nin erişim katmanı olmadan web'de bölge kaybı görünümü açılmaz. Cape Town kaynak inceleme ve sınama protokolü F1 ile birlikte başlayabilir. València veri teslimi Atlasova'nın ilerlemesini engellemez. Noto verisinin eksik kalması ilk iki pilotu durdurmaz.

**Tahmini süre.** İki etkin katkıcı ve kullanılabilir başlangıç verisiyle **yaklaşık 5–7 hafta**, ürünleştirme için ilk planlama aralığıdır. İlk hafta referans ve tutarlılık, ikinci ve üçüncü hafta Atlasova ve ana web akışı, sonraki haftalar gerçek pilot doğrulaması ve kabul. Yeni saha verisi, yayın onayı veya süreli/kapasiteli motor bunları etkileyebilir. Bu tahmin mevcut teslim tarihi ya da şube kuralını değiştirmez.

## 9. Uzun vadeli ürün kabul ölçütleri

| Alan | İlk sürüm kabulü | Kanıt |
|---|---|---|
| Anlaşılabilirlik | İlk kez kullanan 5 deneme kullanıcısından en az 4'ü, açıklama almadan seçili göstergenin ne olduğunu, erişimini kaybeden bir bölgeyi ve ilk müdahalenin nedenini bulur | Kısa görev metni, sonuç ve tamamlanma süresi. Hedef en fazla 3 dakika |
| Temel harita | Erişim, tehlike, tesis ve müdahale katmanları ayırt edilir. Lejant evreyle birlikte değişir. Bölge ve adım birbirinden açılır | Masaüstü ve mobil tarayıcı kontrolü. Sonradan kıyas için ekran görüntüleri |
| Plan seçimi | Bütçe, eşik ve senaryo değişince tüm sayılar, geometri ve eylem planı aynı seçimi gösterir. Yavaş istek geri döndüğünde son seçim bozulmaz | Gerçek tarayıcı uçtan uca testi. Doğrudan bağlantı, geri düğmesi ve yükleme yarışı |
| Senaryo ve envanter | Beş ana tehlikede çok iyi, orta ve çok kötü Atlasova varyantları açılır. Sabit bütçe/eşik ile kıyaslanır. Aynı köprü veya hastane iki afette aynı kimlikle görünür. Katmanın hesap girdisi ya da harita bağlamı olduğu anlaşılır | Beş × üç varyant dosyası, ortak kimlik ve katman testleri, gerçek tarayıcı görev kaydı |
| Senaryo dayanağı | Kullanıcı her düzeyde hangi değişkenin, hangi eşik ve dönemle değiştiğini bulur. Belgelenemeyen gerçek vaka yayıma hazır gösterilmez. Sentetik aktarım ve gözlenen değerler ayrılır | Bağlantısı çözülen kaynak, sürüm ve tarih kaydı, sınıra eşit değer için test ve Barcelona üç günlük örnek kartı |
| Model açıklaması | Kullanıcı bir sonuçtan en çok iki eylemle yönteme, girdiye ve kaynağına gider. Yöntem sürümü ve yerel kanıt düzeyi görülür. Bütçe ya da şehir değişince açıklama da değişir | Bir València KPI'sı, bir Manisa varsayımı, bir eksik veri ve bir eski koşu ile tarayıcı ve referans kontrolü |
| Şehir aktarımı | İkinci şehir paketi şehre özel motor değişikliği gerektirmeden aynı analizden geçer. Yerel veri, yeniden değerlendirilen ayarlar, kanıt ve kapalı modüller görünür | Aynı yöntem sürümüyle iki paket, yerel kabul raporu, veri boşluğu denemesi ve yapılandırmadan export |
| Erişilebilirlik | Klavye ile temel görev tamamlanır. Harita bilgisinin liste veya tablo karşılığı var. 390 px ve %200 yakınlaştırmada temel eylemler kullanılabilir | Klavye, ekran okuyucu, kontrast, yeniden akış ve otomatik tarama kaydı |
| Veri bütünlüğü | JSON şeması geçer. NaN/Infinity yok. Referanslı her müdahale doğru geometriye bağlanır. Bölge toplamları ve önce/sonra sonuçları aynı hesapla tutarlı | Paket doğrulaması ve sözleşme testi. Şehir bazlı kütle, erişim ve eşlenemeyen nüfus kontrolleri |
| Hesap motoru | Tiny_city için nüfus 360, eşlenen 350, eşlenmeyen 10. 300 sn eşiğinde **250 → 170 → 250**, müdahale **BC**. Atlasova test vakaları beklenen sonuçlarını korur | `pytest -q`, vaka sonuçları ve CLI kayıtları |
| València | Gösterilen önce/sonra ve seçili bütçedeki onarım çıktısı, kabul edilen yeni çalışma sürümünden aynı parametrelerle geri okunur. Olay/yol varsayımı görünür | Koşu komutu, sürüm, manifest, yöntem kıyası, harita ve sayısal kontrol |
| Cape Town | Dondurulmuş dönem ve ufukta işletilen model karşılaştırması yeniden üretilebilir. Baseline sonuçları, tahmin bandı ve eşik hesabının veri koşulları görünür | Sınama protokolü, tablo, yürütülen checkpoint ve kullanılan veri sürümü |
| Barcelona araştırması | Hava sıcaklığı, yüzey sıcaklığı, sağlık önceliği, serinleme erişimi ve tarihsel mortalite ayrı okunur. Geçmiş ısı/sağlık sonucu verinin çözünürlüğü dışına taşınmaz. Deneysel tahminin başlangıç saati ve ufku görünür | İstasyon ve eşik örnekleri, mevcutsa olay tarihli tesisleri içeren kapsama koşusu, ASPB kaynak kartı ve tahmin sınaması |
| İstanbul araştırması | Mahalle stok ve senaryo tabloları UAVT koduyla eşleşir. Eşleşme geometriden bağımsız ve sonra geometriyle ayrı raporlanır. Mahalle istatistiğinden bina düzeyinde özellik veya kesin risk gösterilmez | Orijinal kaynak, çözünürlük ve dönem kaydı, kapsam tablosu, zemin/yol/tesis veri boşlukları ve yöntem raporu |
| Çevrimdışı demo | Atlasova'nın ilk görev akışı, harita altlığına dış ağ erişimi olmadan çalışır | Bağlantı kapalı gerçek tarayıcı denemesi |
| Performans | Ölçüm hedefi: tanımlı orta sınıf cihaz ve sabit ağ profilinde ilk kullanılabilir pilot görünümü en fazla 3 sn, önceden alınmış planda bütçe değişimi en fazla 300 ms. Sonuçlar cihaz ve koşulla raporlanır | Soğuk önbellek, sıcak önbellek ve ağ hatası kaydı. Dosya başına mevcut 5 MB sınırı |
| Paylaşım ve geri dönüş | Bağlantı ve export aynı vaka, bütçe ve sürümü taşır. Yeni paket bozulursa önceki sürüm açılabilir | Bozuk paket, yeniden deneme ve sürüm geri dönüş deneyi |

### Uzun vadeli ürün gösterimi

1. **Atlasova, 60 saniye.** Kullanıcı selden sonra erişimini kaybeden bir bölgeyi seçer. Bütçeyi değiştirir, ilk müdahaleyi açar ve neden sıra başında olduğunu görür.
2. **València, 60 saniye.** Gerçek taşkın alanı ve modellenen yol etkisini ayırt eder. Aynı bütçede önerilen ve basit yöntemin farkını görür.
3. **Cape Town, 60 saniye.** Gözlem ve tahmini ayırır. Hangi modelin hangi ufukta hangi hatayı verdiğini ve eşik bilgisinin dayanağını okur.
4. **Karar özeti, 30 saniye.** Seçili senaryoyu bir bağlantıyla paylaşır ve raporun kaynağını geri açar.

### Yayın kararı

- **Hazır:** Hesap ve web kabulü geçti, veri ve lisans incelemesi tamam, paylaşılan iddia kanıtın kapsamına uyuyor.
- **Sınırlı:** Belirli bir görünüm veya iddia eksik. Üründe nedeni ve güvenilen kapsamı açıkça görülen vaka sunulabilir.
- **Pilot için hazır değil:** Sayı, coğrafya, veri niteliği, plan seçimi veya kaynak koşulları çelişkili. Önceki onaylı sürüm korunur.

Siteyi gezebiliyor olmak ve testlerin geçmesi iki ayrı kabulün yalnız birer parçasıdır. İlk sürümün hedefi, yeni bir kullanıcının haritayı okuyup aynı veri sürümünden savunulabilir bir karar özeti çıkarabilmesidir.

## 10. Açık kararlar ve riskler

| Risk | İlk düzeltme | Ürün davranışı |
|---|---|---|
| Baraj ve hizmet alanı uyuşmuyor | Sisteme bağlı barajları, dönemini ve kapasite ağırlıklarını doğrula | Doluluk tahmini yalnız tanımlı su sistemi için görünür. Şehir su dağıtımı için ek girdiler ayrı beklenir |
| Yol veya tesis durumu alana veya saate uymuyor | Tarih ve mekânsal eşleşmeyi raporla, şüpheli kayıtları incele | Doğrulanmamış kesim ve tesislerin durumu koşullu gösterilir |
| İki yöntem arasındaki fark bir varsayıma çok duyarlı | Eşik, kısa liste, bütçe, tesis açıklığı ve hasar varyantlarını değiştirerek yeniden değerlendir | Alternatif planlar ve kazanç aralığı görünür. Tek bir kesin öncelik açıklanmaz |
| Isı önceliği haritası ölüm olasılığı sanılıyor | Katman başlığı, birim, veri dönemi ve kullanım görevini ayrı ayrı incele | Tarihsel sağlık kanıtı, ısı maruziyeti ve serinleme erişimi farklı görünür. Güncel mahalle sağlık tahmini ancak yeterli veri ve ayrı incelemeyle açılır |
| “Orta” etiketi gerçek olayın şiddeti sanılıyor | Hangi değişkenin sınıflandırıldığını, eşik kökenini ve varsa aktarımı denetle | Neden bu düzey? kartında olay ve varsayım ayrılır. Resmî uyarı seviyesi ile ürün düzeyi birbirine karışmaz |
| Yeni kullanıcı tehlike katmanını erişim kaybı sanıyor | Ayrı lejant, varsayılan erişim katmanı ve görev testi | Katman başlığı, alan birimi ve veri niteliği harita ile birlikte görünür |
| Performans hedefi gerçek şehirde aşılır | Ağ ve profil ölçümü, görünür alana uygun sadeleştirme, katmanları gerektiğinde yükleme | Önce karar özeti açılır. İsteğe bağlı büyük katman ayrı yüklenir ve hata ayrı açıklanır |

| Konu | Ne zaman gündeme alınır? |
|---|---|
| Birleşik şehir bütçesi | Yetkili kullanıcı tehlikeler arası harcamayı aynı birimde tanımlayabiliyor, çakışan fayda ve müdahaleler modellenebiliyorsa |
| Gerçek iş süreleri ve ekip ataması | Saha iş süresi, önkoşul ve ekip kapasitesi ölçümleri varsa. İlk deneme ve hata sınaması Atlasova'da yapılır |
| Depremde bina hasarı ve hastane işlevi | AOI için uygun envanter, kalibrasyon ve bağımsız hasar veya hizmet kaydı kabul edilmişse |
| Sel önleyici altyapı | Karşılaştırılabilir önlemli/önlemsiz tehlike katmanları, maliyet ve senaryo sınırı sağlanmışsa |
| Canlı siteye özel iş ve kullanıcı hesabı | Kurumla kontrollü pilot, veri yükleme ve taslak saklamanın gerçek ihtiyaç olduğunu doğrularsa |

İlk iş paketi F1'deki tutarlılık düzeltmeleri ile Atlasova sel, deprem ve su vakalarının kabul örneklerini somutlaştırır. Bunlar ilk web dilimini besler. Cape Town'un veri hazırlığı ve dondurulmuş sınama planı eş zamanlı ilerleyebilir.
