# Resilience Atlas — Final görev planı

**Durum — Öneri, uygulamaya başlanmadı.** İnceleme tabanı `47c6591`. Bütün kutular açık. Mevcut özellikler için görev, önce kabul ölçütünü sınamak ve yalnız eksik kısmı tamamlamaktır. Bu belge kod değişikliği, silme, yayınlama veya dağıtım talimatı vermiyor.

## 1. Son değerlendirme ve ürün kararı

**Bugünkü hâliyle geniş kapsamlı final sunumunu önermiyorum.** Aynı Manisa seçiminin iki modelde farklı sonuç vermesi, maliyet kartının kanıtsız tasarruf göstermesi ve temiz kopyada eksik ağların canlı görünebilmesi güveni zedeliyor. Yeni arayüz bunları tek başına çözmez.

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

- [ ] **A01** Teslim sürümünü, veri paketi tarihini ve şehir kapsamını kaydet. Hazır, canlı, sentetik ve kullanılamayan işlemler şehir bazında listelensin.
- [ ] **A02** Barcelona resmî kayıt senaryosunu 5 dk ve 0, 3, 5 birimde aç. [Plan dosyası](../web/public/data/barcelona_ciutat_vella/scenarios/heat/registry/plans.json), ekran ve aşağıdaki tablo aynı kaynağı kullansın.
- [ ] **A03** Manisa M6,5, 30 dk, 10 birim, 1× stres, ek önlem yok ayarını iki yöntemle kaydet. Hazır +1.590 ve canlı +2.502 farkının başlangıç kaybı ve maliyet farkıyla birlikte açıklaması bulunsun.
- [ ] **A04** València merkez ve yüksek etki örneklerini 30 dk, bütçe 10 ile kaydet. Merkezde yaklaşık +12 ile eşitlik, yüksek etkide öneri +335, en ucuz +128 ve rastgele +83 ayrıştırılsın.

#### Barcelona kabul tablosu

| Amaç | Bütçe | Ek erişim, tahmini kişi | Referans ısı puanı kazanımı |
|---|---:|---:|---:|
| Nüfus | 0 | 0 | 0 |
| Nüfus | 3 | 1.423,41 | 1.828,89 |
| Nüfus | 5 | 1.975,79 | 2.538,71 |
| Isı | 5 | 1.952,43 | 2.647,11 |

[Karşılaştırma verisine](../reports/barcelona_ciutat_vella/b3_registry_evidence.md#L36) göre 5 birim nüfus planında yaklaşık 79.641 kişiden 81.617 kişiye çıkılır. Yaklaşık 2.381 kişi hâlâ beş dakika eşiğinin dışında kalır. Rastgele 10 deneme ortalaması +370, en ucuz +391. Her aday bir birim olduğundan “en ucuz” kıyası eşit maliyetlerde kimlik sırasını kullanır. Bunu gerçek fiyat avantajı diye yorumlamayın. Isı hedefine geçişte beş adaydan biri değişir. Yaklaşık 23 kişi daha az ek erişim ve 108,40 puan daha fazla ısı ağırlıklı kazanım görülür. Bu puan sıcaklık düşüşü veya kişi sayısı değildir. Farkları yuvarlamadan önce hesaplayın. Bunlar bu sürümün kontrol değerleri, uygulamaya gömülecek sabitler değildir.

### B. Güveni bozan sonuçları düzelt veya finalden çek

- [ ] **B01** [Stüdyoda](../web/studio.js) Manisa ve İstanbul için varsayılanı hazır deprem planı yap. [Canlı eşik modeli](../resilience/server.py#L110) görünürse ayrı ad ve açıklama taşısın. Yöntem sessizce değişmesin.
- [ ] **B02** Mevcut koruma varsayımını yeni yatırım ve olay sonrası onarımdan ayır. Atlasova A1'de 0 bütçe ve iki açık segmentte +10.039 yalnız mevcut korumaya yazılsın. Yeni harcama ve yeni yatırım etkisi sıfır olsun.
- [ ] **B03** [Ekonomi kartından](../web/site.js#L451) sabit %95 ve eşdeğer tasarruf iddiasını çıkar. Doğrulanmış tarife yoksa ekranda ve çıktıda yalnız planlama birimi görünsün.
- [ ] **B04** Tam arama atlandıysa “Çalıştırılmadı”, süre bittiyse “Eksik” göster. Yalnız ölçülen sıfır +0 olarak görünsün. Manisa 10 birimle doğrula.
- [ ] **B05** [Özet üretimindeki](../scripts/build_live_assets.py#L204) yanlış alan adlarını ve sabit başarı yedeklerini düzelt veya bu göstergeleri yayından çek. 7,1× genel medyan gibi görünmesin.
- [ ] **B06** [Yöntem tablosunda](../web/public/data/method_report.json) 138 gerçek şehir senaryosu ile 140 sentetik satırı ayır. İki alternatifi kesin geçen 114 ve 101 satırı eşitliklerden ayırt et. Güncel sunumda eski 266 sayısı kalmasın.
- [ ] **B07** Atlasova'yı başlık, harita ve çıktıda sentetik olarak işaretle. “Hayat kurtarıldı”, “kişi korundu” ve kanıtsız “en iyi” ifadeleri yerine ölçülen erişim sonucunu yaz.
- [ ] **B08** [Hazırlık kartlarında](../resilience/preparedness.py#L221) nüfus ve ısı hedeflerini düzelt. Gediz akışının deprem yol sıralamasını belirlediği izlenimi oluşmasın.
- [ ] **B09** Öngörüde 3 aylık sınamayı 12 aylık projeksiyondan ayır. València'da Holt-Winters MAE 0,0147 ve TimesFM+xreg 0,0174 birlikte görünsün. Cape Town'da %76,2 yakalama yanında %15,8 yanlış alarm oranı ve tasarruf katsayısının varsayım olduğu yazsın.
- [ ] **B10** Şehir paketi yoksa canlı işlem sunma. Temiz kopyada eksik ağ “hazır plan” olarak açılsın. Eski telemetri kaydı canlı görünmesin.
- [ ] **B11** Kriz modülü erişilebiliyorsa vardiya ekranı ve çıktısına tatbikat taslağı, intikal süresi eksikliği ve saha doğrulaması uyarısı koy. İş emri izlenimi veren çıktıları finalden çek.

### C. Web sitesinde tek karar akışı

- [ ] **C01** [Ana sayfayı](../web/index.html) tek soruyla aç. “Beş serinleme noktasını nereye kuralım?” sorusu, ilçe, 5 dk yürüme, senaryo etiketi ve “Planı karşılaştır” ilk ekranda görünsün.
- [ ] **C02** Ana düğmeyi `panel.html?city=barcelona_ciutat_vella&case=registry&budget=5&threshold=5#sicak` adresine bağla. İlk açılışta resmî kayıt ve nüfus hedefi seçili olsun.
- [ ] **C03** Ana menüde şehirler, planlama, öngörü ve yöntemi öne al. Telemetriyi öngörüye, eğitim örneğini ikincil bağlantıya, ürün bilgisini alt menüye taşı. Eski doğrudan bağlantılar çalışsın.
- [ ] **C04** Panelde bütçe, yürüme eşiği ve amaç seçimini sonuçla birlikte göster. 3 → 5 → 0 → 5 geçişlerinde önceki seçimin noktaları ve sayaçları kalmasın.
- [ ] **C05** Sonuçta başlangıç, plan sonrası, ek erişim ve kalan açığı birlikte göster. Ağa eşlenmeyen nüfus eşiğin dışında sayılmasın.
- [ ] **C06** Aday sırası ile harita seçimini eşleştir. İlk adayın adı, konumu, birim maliyeti ve ek katkısı bulunabilsin. Aynı bütçede amaç değişince değişen yerler işaretlensin.
- [ ] **C07** Öneri, rastgele ve en ucuz seçimi aynı eşik ve bütçede göster. Kişi ve ısı puanı farklı sütunlarda olsun. Veri sınırlamalarını sonucun yanına koy.
- [ ] **C08** Seçili planın yazdırılabilir tek sayfalık özetini hazırla. Beş aday, hedef, bütçe, ek erişim, kalan açık, kaynak tarihi ve saat/kapasite kontrolü A4 önizlemede kesilmesin.
- [ ] **C09** Sonuçtan yöntem ve veri kaynağına erişim sağla. Kullanıcı geri döndüğünde seçtiği senaryoyu kaybetmesin.

### D. Teslim kararı ve kanıt

- [ ] **D01** A01–A04 ve B01–B06 için otomatik tekrar testleri ekle. Tam test sonucunda geçen, atlanan ve başarısız kontrolleri ayrı kaydet.
- [ ] **D02** Temiz kopyada dış internet kapalıyken yerel statik sunucuyla C01–C09'u dene. Harita, kıyas ve yazdırma haricî kaynağa ihtiyaç duymasın.
- [ ] **D03** Veri paketli sunucuda aynı seçimi tekrarla. Hızlı şehir değişimi ve başarısız istekten sonra sonuç yanlış şehre taşınmasın.
- [ ] **D04** Masaüstü ve 390 px genişlikte ana akışı kaydet. Klavye odağı, harita dışı liste, taşma ve okunabilirliği kontrol et. İki görünümün ekran görüntüsünü sakla.
- [ ] **D05** [README](../README.md), [demo metni](DEMO_AKISI.md) ve MVP'nin eksik belge bağlantılarını güncel teslimle eşleştir. Eski raporları tarihsel kanıt olarak koru.
- [ ] **D06** Projeyi tanımayan birine iki dakikalık görev ver. Yardım almadan ilk adayı, plan farkını, kalan açığı ve bir sınırlamayı söyleyebilsin. Katılımcı yoksa kullanıcı doğrulamasını açık bırak.
- [ ] **D07** Sürüm, kanıt, açık kusurlar ve devre dışı özelliklerle teslim kararını kaydet. İki dakikalık provayı ve çevrimdışı yedeği doğrula.

**Karar kuralı.** Yanlış şehir, tutarsız bütçe, kaynaksız fayda, yanlış yöntem veya çalışmayan ana akış varsa final hazır değil. Yalnız ek modül başarısızsa onu görünür teslimden çıkarıp ana akışı yeniden sına. D06 yapılmadıysa teknik demo sunulabilir, kullanılabilirlik doğrulandı denemez. Geçen test sayısı tek başına yeterli değildir.

## 4. P1 — Final sonrası ürün çalışmaları

Önce E ile ortak hesaplama kurallarını belirleyin. F ve G bu kuralları kullansın. H'deki yapısal değişiklikleri çalışan akışın karşılaştırma testleri hazır oldukça küçük parçalarla yapın. Yeni klasör açmak kendi başına teslim ölçütü değildir.

### E. Model ve yatırım kararları

- [ ] **E01** Hazır ve canlı sonuçlara aynı yöntem, veri sürümü, tohum, eşik, bütçe, aday ve maliyet kimliğini ekle. Aynı kimlikli hesaplar belirlenen sayısal toleransta eşleşsin.
- [ ] **E02** Mevcut koruma, yeni yatırım ve olay sonrası onarıma ayrı harcama ve etki alanları ver. Önlenen kayıp ile geri kazanılan erişim iki kez sayılmasın.
- [ ] **E03** Korumanın kısmi başarısını modelle. Etkisiz ve tam etkili önlem uçlarında beklenen referans sonuçlar alınsın.
- [ ] **E04** Aday eleme ve sabitleme ekle. Elenen aday tekrar seçilmesin, zorunlu aday bütçeyi aşıyorsa anlaşılır gerekçe verilsin.
- [ ] **E05** Bütçe–fayda eğrisi üret. Her adımın ek katkısı, birlikte gereken işler ve kullanılmayan bütçe ayrı görülsün.
- [ ] **E06** Hedef erişime ulaşan en düşük denenmiş bütçeyi yöntemler arasında karşılaştır. Ulaşılamayan hedefte tasarruf yüzdesi çıkmasın.
- [ ] **E07** Mahalle sınırlarıyla nüfus hücrelerini eşleştir. Normal, afet sonrası, plan sonrası, kalan açık ve eşlenmeyen nüfus toplamları şehir hesabıyla tutarlı olsun.
- [ ] **E08** Nüfus, en az hizmet alan mahalle ve çoklu senaryo dayanıklılığı hedeflerini karşılaştır. Hedef değişince kazanan ve kaybeden bölgeler görülsün.
- [ ] **E09** Düşük, merkezi ve yüksek etkide yol hızı, kapanma ve tesis çalışırlığını değiştir. Aday seçilme sıklığı, sonuç dağılımı ve en kötü kalan açık raporlansın.

### F. Web ve karar çıktıları

- [ ] **F01** Şehir kataloğunda Manisa'yı hastane erişimi, Barcelona'yı serinleme, València'yı geçmiş sel, İstanbul'u ağ kırılganlığı ve Cape Town'u rezerv politikasıyla eşleştir. Desteklenmeyen kombinasyonlar seçilemesin.
- [ ] **F02** Stüdyoda masaüstünde sol girdi, orta harita, sağ karar özeti kur. Mobilde aynı bilgiler sıralı açılsın. Teknik kontroller başlangıçta kapalı olsun.
- [ ] **F03** Normal, afet ve plan sonrası katmanlarını ortak ölçekle karşılaştır. Isı ve kuraklıkta ilgili hizmete uygun görünüm kullan. 2B varsayılan, 3B isteğe bağlı olsun.
- [ ] **F04** Adsız yollara yakın kavşak, koordinat ve kalıcı kimlik ekle. Listede seçilen müdahale haritada ve GeoJSON'da aynı varlık olsun.
- [ ] **F05** E04'ü arayüze bağla. Bir aday reddedildiğinde yeni öneri, gerekçe ve önceki plana göre kayıp aynı ekranda görünsün.
- [ ] **F06** Kullanıcının kendi listesini önerilen ve müdahalesiz planlarla karşılaştır. Tüm seçeneklerde aynı bütçe üst sınırı kullanılsın.
- [ ] **F07** Paylaşılabilir bağlantı ve senaryo JSON'una tüm aktif seçimleri ekle. Yeni oturumda aynı plan açılsın veya veri sürümünün değiştiği bildirilsin.
- [ ] **F08** Karar çıktısını yönetici özeti, risk haritası, öncelikler, alternatifler ve sınırlamalarla genişlet. PDF, CSV, GeoJSON ve ekrandaki kimlikler eşleşsin.
- [ ] **F09** Atlasova'da iki bağlantının birlikte neden fayda sağladığını adım adım göster. Öğrenci tek bağlantı ve çift bağlantı sonuçlarını karşılaştırabilsin.
- [ ] **F10** Öğrenci, öğretmen ve planlamacılarla görev testi yap. Önerilen hedef altı kişiden beşinin iki dakikada kararını gerekçelendirmesi ve kimsenin erişimi kurtarılan hayat sayısı sanmaması.

### G. Öngörü ve bilimsel doğrulama

- [ ] **G01** TimesFM ve basit yöntemleri aynı geçmiş pencerelerinde 1, 3, 6 ve 12 ay için karşılaştır. Her ufukta hata, örnek sayısı ve en iyi yöntem ayrı verilsin.
- [ ] **G02** Tahmin ile gerçekleşeni tarih bazında çiz. Belirsizlik aralığı varsa geçmiş kapsama oranı, yoksa veri kısıtı gösterilsin.
- [ ] **G03** Cape Town'da müdahalesiz rezerv ile farklı tasarruf oranlarını karşılaştır. Eşik kaynağı, tahmini tarih, sorumlu ve iptal koşulu kayıtlı olsun.
- [ ] **G04** Her sinyalin etkilediği kararı belgeleyip bir örnekle sına. Doğrulanmış fiziksel ilişki yoksa akış tahmininden yol kapanması türetilmesin.
- [ ] **G05** İstasyon sıcaklığı, uydu yüzey sıcaklığı ve erişim ağırlığını ayrı göster. Ağırlık değişince yer seçiminin ne kadar değiştiği raporlansın.

### H. Altyapı ve repo bakımı

- [ ] **H01** Mevcut v2 sözleşmesini koruyarak model → hazır çıktı/API → site → rapor eşleşmesini test et. Tarayıcı ve sunucudaki kuraklık ve maliyet hesapları aynı örnekleri geçsin.
- [ ] **H02** Şehir paketi, kaynak tarihi, lisans, coğrafi kapsam ve dosya özeti kaydı oluştur. Bir karttan kullanılan veri sürümüne ulaşılabilsin.
- [ ] **H03** Temiz kurulumda gerçek şehir verisini edinme veya üretme akışını belgele. Ağsız statik, yerel canlı ve tam veri kontrolleri CI'da ayrı raporlansın.
- [ ] **H04** Sağlık yanıtını şehir ve yetenek bazında doğrula. Geçersiz senaryoda ilk dosyaya düşme. Eksik paket ve bozuk parametreler farklı hatalar dönsün.
- [ ] **H05** Uzun hesaplar sürerken diğer istekleri ve geç gelen yanıtları sına. İki kullanıcı birbirinin seçim veya sonucunu görmesin.
- [ ] **H06** `server.py` içindeki şehir, plan, tahmin ve dışa aktarma işlemlerini test kapsamıyla ayır. Mevcut URL ve yanıtlar korunabilsin.
- [ ] **H07** `site.js`, `app.js` ve `studio.js` içindeki harita, durum, veri ve sonuç kodunu aşamalı paylaş. Önceki bağlantılar ve çevrimdışı kullanım bozulmasın.
- [ ] **H08** Eski belgeler, günlükler, ekran görüntüleri ve scriptler için bağımlılık envanteri çıkar. Kullanılmayanları gerekçesiyle arşiv adayı yap. Testleri, deney kanıtlarını ve veri üreticilerini koru.
- [ ] **H09** Streamlit'in ayrı geliştirici aracı rolünü ve çalıştırma yolunu belgeye işle. Tek güncel başlangıç belgesinden tüm desteklenen modlara erişilsin.

## 5. P2 — Belediye pilotu öncesi

- [ ] **I01** Bir ilçe, bir hizmet, bir karar sahibi belirle. Belediye mevcut önceliklerini model önerisini görmeden kaydetsin.
- [ ] **I02** İlk beş adayı yerinde incele. Mülkiyet, yetki, saat, kapasite, personel, yaya engeli ve ret gerekçeleri kaydedilsin.
- [ ] **I03** Önceki olayın kapanma, seyahat ve tesis kayıtlarıyla modeli kalibre et. Ayrı bir olayda hata ve eksik kapsama raporlansın.
- [ ] **I04** Ekip hareketine depo, intikal, uzmanlık ve güvenli çalışma kısıtları ekle. Ulaşılamayan işe görev atanmasın.
- [ ] **I05** Yerel keşif, bakım ve birim tarifeleri doğrula. Bütçe aralığı ve dönemi olmadan parasal getiri yayımlanmasın.
- [ ] **I06** Yetkili onay, veri kullanım izni, kayıt sürümü, güncellik, geri çekme ve kesinti tatbikatını sınayıp kaydet.
- [ ] **I07** Mevcut süreçle planlama süresini, uygulanabilir öneri oranını ve uygulama sonrası ölçülen erişimi karşılaştır. Uygulama yoksa gerçekleşmiş fayda iddiasını açık bırak.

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
