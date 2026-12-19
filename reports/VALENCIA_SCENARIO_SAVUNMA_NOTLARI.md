# València sel senaryoları — savunma notları

Güncelleme: 2026-12-19

## Karar özeti

Sel sonrası hastaneye erişim ve yol onarım sıralamasını inceliyoruz. Üç yol senaryosu olasılık tahmini değildir: belgelenmiş kapanış referansı, kanıta dayalı merkez rekonstrüksiyon ve ihtiyatlı stres testidir. Dördüncü seçenek, hastane hizmet dışı kalırsa oluşacak etkiyi ayrıca incelemek içindir; mevcut veri bu olayı doğrulamadığı için şu an sayısal etki uygulamaz.

## Üç yol senaryosu

| Senaryo | Yol ağına uygulanan etki | Ne ifade eder |
|---|---|---|
| Düşük etki · belgelenmiş kapanışlar | Tarihli resmî DGT/Bakanlık A-7 kapanışı; CEMS hasarları haritada kanıt olarak gösterilir, grafı değiştirmez | Belgelendirilebilen kapanış alt sınırı |
| Merkez · kanıta dayalı rekonstrüksiyon | Resmî kapanış + CEMS `Destroyed` kapalı, `Damaged` yavaş; `Possibly damaged` geçiş etkisi yok | En iyi desteklenen merkez varsayımı; istatistiksel medyan değildir |
| Yüksek etki · ihtiyatlı stres testi | Resmî kapanış + `Destroyed` ve `Damaged` kapalı; `Possibly damaged` yavaş | Daha ağır geçiş varsayımlarının duyarlılık testi |

Her yol hasarı gözlemi haritada kendi Copernicus sınıfıyla gösterilir. Hasar sınıfı gerçek zamanlı trafik durumu ya da kesin kapanış değildir. Yavaşlama/kapanma kuralları senaryo varsayımıdır. Eşleştirme EPSG:25830'da en çok 15 m ile fiziksel OSM segmentine yapılır; aynı fiziksel segmentin yön/key kayıtları birlikte etkilenir. Eşit mesafeli sınıf çelişkileri belirsiz sayılıp dışarıda bırakılır.

Bu koşuda CEMS yol hasarı katmanından 3.638 belirsiz olmayan OSM fiziksel segment eşleşmesi üretildi (3.490 `Possibly damaged`, 135 `Damaged`, 13 `Destroyed`); 11 belirsiz eşleşme etki hesabına alınmadı. Eşleşme, olayda gerçek geçişin doğrulandığı anlamına gelmez. CEMS/OSM yol envanterlerinin farklı zaman ve kapsamlarından dolayı eşleşmeyen çizgiler de vardır.

## Dördüncü senaryo: hastane hizmet dışı hassasiyeti

Valensiya hükümetinin resmî kamu hastaneleri envanteri indirildi ve şehir kapsamına göre filtrelendi. Bu envanter konum ve kurum türü sağlar; 2024 seli sırasındaki hastane çalışma durumu veya kapasitesini sağlamaz. Mevcut CEMS gözlenen sel poligonu resmi/OSM hastane noktalarıyla kesişmedi (0). Bu nedenle uygulama uydurma hastane kapatmaz. Dördüncü seçenek bunu açıkça bildirir ve yol ağı olarak merkez senaryoyu kullanır. Gerçek bir hastane kapanma kaydı veya yeni, açıkça senaryo varsayımı onaylandığında etki hesabı ayrıca yapılabilir.

Hastane envanterinde `availability=unknown` kalır. Hastanenin sel poligonunun dışında olması hizmetin açık olduğunu kanıtlamaz; poligonla kesişmesi de tek başına kapalı olduğunu kanıtlamaz. Yatak kapasitesi ve karşılanamayan talep hesaplanmaz.

## Haritadaki sonuçlar

Web kıyasının nüfus odağı, resmi CEMS EMSR773 AOI03 Horta Sud sınırının mevcut `core_bbox` ile kesişimidir. WorldPop 2025'in 100 m hücre nüfusu, EPSG:25830'da hücre alanının AOI03 içinde kalan oranıyla ağırlıklandırılır. Odağın tahmini nüfusu **312.987**'dir. Projenin core alanı hâlâ demo dikdörtgenidir; bu yüzden AOI03'ün dışarıda kalan batı/güney bölümleri ve oradaki nüfus hesaba katılmaz. Bu sayı sel poligonunda yaşayan kişi sayısı veya tamamı hizmet kaybı yaşayan nüfus değildir.

Varsayılan kıyas her senaryoda aynı 5 bütçe birimi, 30 dakika eşiği ve resmî 9 kamu hastanesi konumunu kullanır. Tesislerin olay anındaki çalışma durumu bilinmediğinden yalnız erişim hesabında varsayımsal olarak açık kabul edilir; yatak kapasitesi bilinmez.

| Yol senaryosu | AOI03 nüfusunda senaryo öncesi erişen | Kesinti sonrası erişen | Senaryo kaynaklı erişim kaybı | Onarım sonrası erişen | Onarımla geri kazanılan |
|---|---:|---:|---:|---:|---:|
| Düşük etki | 311.072 | 311.072 | 0 | 311.072 | 0 |
| Merkez | 311.072 | 311.060 | 12 | 311.072 | 12 |
| Yüksek etki | 311.072 | 310.431 | 641 | 310.626 | 195 |

Erişim kaybı senaryo öncesi ve yol etkisi sonrası erişebilen tahmini nüfus arasındaki farktır. Onarım kazancı bu kaybın bütçeyle geri kazanılabilen kısmıdır. Ek erişim kazancı afet şiddetini sıralamaz; her ağda optimizer aynı bütçeyle yeniden çalışır. Bu sonuçlar istatistiksel güven aralığı veya gerçek hasta yolculuğu değildir. Hastane senaryosunda kesişen tesis olmadığı için hastane kapatma etkisi eklenmemiştir.

### Sel izinde yaşayan nüfusta yol etkisi

Ekranda ikinci bir ölçü grubu, CEMS AOI03 `observedEventA_v2` içindeki `Flooded area` + `Flood trace` poligonlarını mevcut demo core alanıyla kesiştirir. WorldPop 2025'in 100 m hücre nüfusu alan oranıyla dağıtıldığında bu kesişimde **50.200 tahmini kişi** bulunur. Bu, tüm l’Horta Sud nüfusu, tahliye sayısı veya zarar gören kişi sayısı değildir.

| Yol senaryosu | Sel izi içindeki tahmini nüfus | 30 dk içinde erişen: önce → kesinti | Erişim eşiği kaybı | Yolu uzayan nüfus | Ek yol süresi | Rota bulamayan | 5 birim onarımla yeniden rota bulan |
|---|---:|---:|---:|---:|---:|---:|---:|
| Düşük · belgelenmiş kapanış | 50.200 | 49.919 → 49.919 | 0 | 0 | 0 kişi-dk | 0 | 0 |
| Merkez · kanıta dayalı rekonstrüksiyon | 50.200 | 49.919 → 49.919 | <1 | 1.618 | 599 kişi-dk | 0 | <1 |
| Yüksek · ihtiyatlı stres testi | 50.200 | 49.919 → 49.681 | 238 | 48.587 | 65.562 kişi-dk | 238 | 85 |

Ek yol süresi, kesinti öncesi ve sonrası grafikte de rotası bulunan hücrelerin tahmini süre farkıdır; grafikte hiçbir rotası kalmayan nüfusa uydurma dakika verilmez, ayrı sayılır. `Yolu uzayan nüfus` ve kişi-dakika, `30 dk` eşiğinin altında kalan gecikmeleri de görünür kılar. Yüksek senaryoda 5 planlama birimiyle iki müdahale seçilir; kişi erişim kazancı tahmini **84,5**'tir. Bu birimler **ekip sayısı veya ölçülmüş onarım saati değildir**; mevcut segment uzunluğu maliyet vekilidir.

İspanya Ulaştırma Bakanlığının 22 Kasım 2024 açıklaması, V-31, V-30, A-3 ve A-7'de 118 km yolu yeniden trafiğe açmak için yoğun saatlerde 300 kişi ve 120 makineye kadar kaynak kullanıldığını bildirir. Bu kaynaklar eyalet ana yolları ve ilk erişim/temizlik çalışmalarına aittir; ekiplerin yerel OSM segmentlerine dağılımı, segment başına iş süresi ve saatlik kaynak envanteri verilmez. Bu yüzden sayı gerçek ekip sayısıymış gibi bu dar demo core'a aktarılmamış, mevcut optimizasyona da girdi yapılmamıştır.

## Veri, zaman ve iddia sınırları

### Temsili ekip vardiyası (SCENARIO)

Valencia yüksek stres (`cautious`) yol senaryosu için ayrı bir 3 ekip × 8 saat vardiya pilotu eklendi. Ekip sayısı ve yol-km başına çalışma saatleri gerçek envanter değildir: `Possibly damaged` 1, `Damaged` 4, `Destroyed` 12, belgelenmiş kapanış 4 ekip-saat/km; ayrıca fiziksel yol kesimi başına en az 0,5 ekip-saat varsayılır. Her fiziksel yol kesimi ayrı iş paketidir; yolun yönlü kenarları aynı müdahaleyle onarılır. Adaylar nüfus ağırlıklı gecikme ve eşik dışı erişim etkisiyle sıralanır. Seçim 30 dk içinde hastaneye erişebilen nüfusa öncelik verir; ekiplerin depodan iş yerine seyahati ve küresel optimum garanti edilmez.

Yeni kural ile Valencia yüksek stres senaryosu: 3.625 uygun fiziksel kesimden hasar sınıfına göre ayrılan 32'lik kısa liste; 13 `Damaged` ve 11 `Possibly damaged` işi seçildi. İki onarım ekibi ve bir kontrol ekibi için toplam 21,35 varsayımsal ekip-saat harcandı; çizelge 7,86 saatte tamamlandı. 13 `Destroyed` kesim bu vardiyada kapalı tutuldu. 30 dk içinde erişebilen tahmini nüfus 49.680,8'den 49.801,5'e yükseldi (**+120,8**); rota bulabilen tahmini nüfusun ağırlıklı rota-süresi toplamı **18.266 kişi-dakika azaldı**. Arama 30 saniyelik süre sınırında `complete` oldu, fakat küresel optimum garantisi yoktur. Ekip görev ayrımı ve hasar sınıfına göre çalışma saatleri varsayımdır; iş yerine seyahat dahil değildir.

Copernicus, `Possibly damaged` sınıfını hasar şiddeti değil yorum güveninin düşük olması olarak açıklar ve GRA sınıflarını uydu görüntüsünden türetilen proxy olarak niteler. Bu nedenle bir ekip bu kesimlerde geçiş/hasar kontrolü yapar. `Destroyed` kesimleri kapalı tutmak da bu vardiya senaryosuna ait ihtiyatlı varsayımdır; CEMS etiketi tek başına yolun geçilemez olduğunu doğrulamaz. [Copernicus EMS hasar değerlendirme sınıfları](https://mapping.emergency.copernicus.eu/about/rapid-mapping-manual/detection-methods-damage-assessment/), [ulaşım katmanı](https://mapping.emergency.copernicus.eu/about/rapid-mapping-manual/product-overview/what-is-delivered-in-a-product/vector-package/group-c-asset-layers/transportation/).

-

- **Sel izi ve hasarlı yollar:** Copernicus EMS EMSR773, AOI03 Horta Sud, GRA v2. Ürün uydu gözlemine dayalıdır; yolun hangi saatte açık olduğunu göstermez.
- **Belgelenmiş yol durumu:** İspanya Ulaştırma Bakanlığının 31 Ekim 2024 tarihli DANA yol durumu açıklaması. Uygulama A-7 kapanışını tarihli referans olarak kullanır; yerel tüm sokakların tarihsel kapanış envanteri değildir.
- **Hastaneler:** Generalitat Valenciana / ICV resmî kamu hastaneleri envanteri, CC BY 4.0; mekânsal CRS EPSG:25830. Dokuz resmî kamu hastanesi erişim hedefi kullanılır; olay anı operasyonu ve kapasite bilinmez. Erişim hesabında açık olma varsayımı senaryo kısıtıdır.
- **Nüfus ve yol ağı:** WorldPop 2025 model tahmini ve indirilen OSM yol ağı. Bunlar 2024 olay anındaki nüfus/yol durumunun anlık görüntüsü değildir. Çıktı farklı tarihli verilerle retrospektif senaryodur.
- **Eylem planı:** Optimizer çıktısı “senaryoda ek erişim kazanan tahmini nüfus”tur; kurtarılan kişi, önlenen ölüm, güvenli rota, hizmet garantisi veya optimum çözüm iddiası taşımaz.

Güvenli sunum ifadesi: “Copernicus'un uyduyla haritaladığı sel izi ve yol hasarını, resmî olarak belgelenmiş kapanıştan ayrı tutuyoruz. Üç açık geçiş varsayımında aynı erişim ve bütçe kurallarıyla yol onarım sırasını karşılaştırıyoruz. Sonuçlar tahmini ek erişim nüfusudur. Resmî hastane envanteri konum sağlar; olay anı hastane durumu bilinmediği ve poligonla kesişen tesis olmadığı için hastane kapanış etkisi şu an uygulanmıyor.”

## Kaynaklar

- [Genelitat Valenciana kamu hastaneleri envanteri](https://datos.gob.es/es/catalogo/a10002983-sistema-valenciano-de-salud-centros-sanitarios-hospitales1)
- [Copernicus EMS ulaşım hasar sınıfları](https://mapping.emergency.copernicus.eu/about/rapid-mapping-manual/product-overview/what-is-delivered-in-a-product/vector-package/group-c-asset-layers/transportation/)
- [Copernicus EMS hasar tespit yöntemi ve yorum sınırları](https://mapping.emergency.copernicus.eu/about/rapid-mapping-manual/detection-methods-damage-assessment/)
- [İspanya Ulaştırma Bakanlığı, 31 Ekim 2024 yol durumu](https://www.lamoncloa.gob.es/serviciosdeprensa/notasprensa/transportes-movilidad-sostenible/paginas/2024/311024-oscar-puente-efectos-dana.aspx)
- [İspanya Ulaştırma Bakanlığı, 22 Kasım 2024 yol onarım kaynakları ve 118 km yeniden açılış](https://www.lamoncloa.gob.es/serviciosdeprensa/notasprensa/transportes-movilidad-sostenible/Paginas/2024/221124-dana-recuperacion-carreteras-valencia.aspx)
- [Conselleria acil sağlık hizmetleri açıklaması](https://www.apuntmedia.es/noticies/societat/atencio-d-urgencies-hospitalaries-mante-normalitat-tots-departaments-salut_1_1741464.amp.html)
