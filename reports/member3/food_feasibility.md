# P2 — Gıda verisi fizibilitesi

**19 Aralık 2026 · Kaynak ve veri sözlüğü incelemesi · Kişi 3**

**Araştırma düzeyinde koşullu fizibilite. València pilotu için ortak gıda ve IPC etiketi örtüşmesi NOT MET.** Yerel veri dosyaları ile pazar/bölge/ay eşleşmesinin fiili satır sayısı doğrulanmadı. P0/P1 algoritmaları sentetik fixture ile çalışır. Gerçek pilot veri doğrulaması bekler.

## Kaynakların birim, dönem ve tür karşılaştırması

| Kaynak | Analiz birimi ve ölçü | Dönem / kapsama | Veri türü önerisi |
|---|---|---|---|
| WFP Food Prices | Pazar ID, ürün ID, ürün ölçü birimi (kg, litre, adet vb.), yerel para birimi başına fiyat, perakende/toptan türü, price flag | Aylık referans aralığı, HAPI dokümanında haftalık güncellenen aylık seri. Ülke ve pazar kapsaması eşit değil. | Gerçek ölçüm veya gözlem agregasyonu `OBSERVED`, tahmin edilen fiyat `MODEL_ESTIMATE`, geleceğe dönük fiyat `FORECAST`. |
| IPC Acute Food Insecurity | Analiz alanı veya hane grubu, sıralı 1–5 şiddet sınıfı, faz başına tahmini kişi veya pay | Analiz geçerlilik aralığı, güncel dönem ile projeksiyonlar ayrı. Birkaç haftadan bir yıla kadar değişebilir. | Kanıt değerlendirmesinden üretilen mevcut sınıf ve kişi tahmini `MODEL_ESTIMATE`, projeksiyon `FORECAST`. |
| CHIRPS v3 | 0,05 derece kara grid hücresi, dönem toplamı yağış mm | 1981–yakın günümüz, 60°G–60°K, günlük/pentad/dekad/aylık/yıllık. Ön ürün ve nihai ürün farklı yayın zamanlarına sahiptir. | Uydu tahmini ve istasyon girdilerinden oluşturulan grid `MODEL_ESTIMATE`. |

WFP ve IPC veri sözlükleri alan kodlarını, başlangıç/bitiş tarihlerini ve ölçüm türlerini ayrı sunar. WFP aylık değerlerde bazı gözlemleri toplulaştırır. Sağlayıcı API belgelerinde gözlenen, toplulaştırılan, tahmin edilen ve öngörülen fiyat flag'leri bulunur. Flag'i bilinmeyen fiyatlar gözlem kabul edilmemelidir. [HDX HAPI veri sözlüğü](https://hdx-hapi.readthedocs.io/en/latest/data_usage_guides/food_security_nutrition_and_poverty/), [WFP VAM API belgesi](https://github.com/WFP-VAM/DataBridgesAPIClient/blob/main/docs/MarketPricesApi.md)

IPC güncel sınıflarını yerel koşullara ait çoklu kanıtın uzman değerlendirmesiyle oluşturur. Projeksiyon verileri ayrı tutulmalıdır. Alan bazlı faz, her kişinin aynı durumunu göstermediğinden bireysel sınıf etiketi çıkarılamaz. [IPC Analitik Parametreler](https://www.ipcinfo.org/ipc-manual-interactive/ipc-acute-food-insecurity-protocols/function-2-classify-severity-and-identify-key-drivers/protocol-23-adhere-to-analytical-parameters/en/), [IPC Population Tracking Tool](https://www.ipcinfo.org/ipc-country-analysis/population-tracking-tool/faqs/en/)

CHIRPS v3 yağış tahmininde uydu ve istasyon bilgilerini birleştirir. Nihai aylık sürüm gecikmeli yayımlanır. Aylık dönem toplamı mm, anomali için seçilen klimatoloji ve ürün sürümü kayıt altına alınmalıdır. [UCSB CHIRPS v3](https://chc.ucsb.edu/data/chirps3), [CHIRPS v3 teknik yayın](https://doi.org/10.1038/s41597-026-07096-4)

## València ve Manisa için örtüşme kontrolü

- **WFP** için HDX görselleştirme ve veri sözlüğü incelendi. Doğrudan WFP gıda fiyatı HDX paket/katalog sayfasına bu incelemede erişilemedi. İspanya/València veya Manisa düzeyindeki pazar, ürün ve aylık kapsam doğrulanmadı. Fiyat düzeyi ve örtüşme sayısı bilinmiyor. [HDX WFP Food Prices](https://data.humdata.org/visualization/wfp-food-price/), [HDX HAPI veri sözlüğü](https://hdx-hapi.readthedocs.io/en/latest/data_usage_guides/food_security_nutrition_and_poverty/)
- **IPC** resmî ülke ve bölge listesinde İspanya yer almıyor. València için uygun IPC AFI analiz alanı veya geçerlilik dönemli etiket bulunamadı. Türkiye/Manisa için de eşleşen IPC etiketi doğrulanmadı. Sonuç etiket durumu `missing/unverified`. Kapsama yokluğu bir IPC fazı veya sıfır ihtiyacı ifade etmez. [IPC Where We Work](https://www.ipcinfo.org/ipcinfo-website/where-what/en/)
- **CHIRPS** ürününün enlem kapsamına core bbox `[-0.46,39.39,-0.34,39.48]` ve Manisa dahildir. 0,05° grid ile küçük demo alanının mahalle ölçeğinde ayrıntısı sınırlıdır. Fiili raster clip, NoData ve tarih kapsaması test edilmedi. [CHIRPS v3 yayıncı kataloğu](https://chc.ucsb.edu/data/chirps3)

Ortak bölge-ay, ürün-pazar ayları ve geçerli mevcut IPC etiketlerinin sayısı **bilinmiyor**. Doğrulanmış eğitim tablosu bulunmuyor. Gıda fizibilitesi için pilot şehir değiştirilmedi.

## Önerilen veri kalite kapısı ve birleştirme yaklaşımı

1. Fiyat serilerini `country + market_id + commodity_id + unit + currency + price_type + reference_month` ile tekilleştir. Farklı paket ağırlığı, para birimi, perakende/toptan türü veya ürünleri birleştirme. Fiyat flag, eksik ay ve kaynak değişikliklerini sakla. Nominal fiyat trendi incelenirken uygun enflasyon ve mevsimsel referans gereksinimini belgeleyip aynı dönemde ve birimde dönüştürme yap. Nominal yerel fiyatların enflasyon düzeltmesi içerdiği varsayılmaz. [OCHA HDX WFP veri notu](https://centre.humdata.org/getting-up-to-speed-wfp-food-data-on-hdx/)
2. Pazar koordinatını geçerli IPC analiz poligonuna veya doğrulanmış yönetim koduna bağla. IPC alanı her zaman standart idari sınırla örtüşmeyebilir. Eşleşmeyenleri unknown tut. CHIRPS aylık toplamını aynı poligonda uygun alan ağırlığıyla toplulaştır. 0,05° grid değerini mahalleye kopyalayarak hassasiyet iddiası üretme. [HDX HAPI coğrafi notları](https://hdx-hapi.readthedocs.io/en/latest/data_usage_guides/food_security_nutrition_and_poverty/)
3. WFP aylık referansı ve CHIRPS yağış dönemi ile IPC mevcut sınıfının gerçek geçerlilik aralığı kesişimini kontrol et. Uzun IPC dönemini aylara çoğaltıp bağımsız etiket gibi sayma. Yayın tarihi, geçerlilik tarihi, ön/nihai sürüm ve projeksiyon türünü ayrı sakla. Öngörülen IPC sınıfını gerçekleşmiş etikete dönüştürme. İleride zaman sıralı değerlendirmede yalnız o tarihte yayımlanmış değişkenler kullanılabilir. [IPC analiz parametreleri](https://www.ipcinfo.org/ipc-manual-interactive/ipc-acute-food-insecurity-protocols/function-2-classify-severity-and-identify-key-drivers/protocol-23-adhere-to-analytical-parameters/en/)
4. Her kaynak için indirme durumu, lisans, tarih/sürüm, birim, CRS, checksum, kayıt sayısı ve missing_fraction değerini gerçek manifestte kaydet. Bölge-ay etiket dağılımını ve ortak kapsama oranını raporla. Ham satır sayısı veya sınıf dengesi doğrulanmadan performans iddiası yapılamaz.

## Erişim ve yeniden kullanım

WFP/HDX kaynağının yaygın lisansı CC BY-IGO olarak kataloglanır. Doğrudan kaynak paketi bu incelemede doğrulanamadığı için yeniden dağıtım öncesinde kaynak bazında lisans ve atıf tekrar kontrol edilmelidir. [NASA Lifelines veri kataloğu](https://nasalifelines.org/hfs-data-series/agriculture-food-security-environmental-monitoring-applications/), [HDX HAPI metadata](https://hdx-hapi.readthedocs.io/en/latest/data_usage_guides/metadata/)

IPC yayımlanmış sonuçları CC BY-NC-SA 3.0 IGO şartları altındadır. IPC API erişimi için sağlayıcıya başvuru ve anahtar istenebilir. Lisans/atıf koşulları ile API koşulları ayrıca uygulanır. Bu çalışmada anahtar istenmedi. [IPC veri lisansı](https://www.ipcinfo.org/ipcinfo-website/privacy-policy/en/), [IPC API erişimi](https://www.ipcinfo.org/ipc-country-analysis/api/)

CHIRPS v3 yayımcısı Creative Commons Attribution 4.0 lisansını belirtir. Veri edinilirse kaynak DOI'si ve erişim tarihi kaydedilir. [CHIRPS v3 lisans ve atıf](https://chc.ucsb.edu/data/chirps3)

## Teslim kararı

Gıda fiyatı anomalisi ve yağış anomalisi gelecekte ayrı, anlaşılır bağlamsal göstergeler olabilir. Yerel tüketim, gelir, stok, lojistik ve hizmet kapasitesi ölçümleri eksiktir. Gerçek karşılanamayan ihtiyaç hesabı aynı birim/dönemde talep ve erişilebilir kapasite verisi gerektirir. Bu aşamada model eğitimi, açlık olasılığı, kişi düzeyinde etiket ve gıda paketi tahmini üretilmedi.
