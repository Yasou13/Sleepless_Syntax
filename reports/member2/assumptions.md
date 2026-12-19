# Kişi 2 — varsayımlar ve sınırlar

- Isı senaryosu eşiği kullanıcı girdisidir; tıbbi veya resmi uyarı eşiği değildir.
- Öncelik ağırlığı `1 + alpha * min(max((T - eşik) / 10, 0), 1)` formülünü kullanır. Alpha ve 10 °C ölçeği doğrulanmış kalibrasyon değildir.
- Tek forecast grid sıcaklığı fixture talep hücrelerine eşit uygulanır. Mahalle sıcaklık farkı tahmin edilmez.
- Ağırlık boyutsuz senaryo göstergesidir; nüfus, sağlık talebi veya hastalık tahmini değildir.
- `data/fixtures/member2/heat_forecast.json` SYNTHETIC'tir. 2025-07-01–07 tarihleri fixture tarihidir.
- Forecast hava sıcaklığını temsil eder; mahalle istasyonu ölçümü değildir. Provider model adı, çözünürlük ve yayın zamanı doğrulanmadığında `unknown` kalır.
- Arşivlenmiş Historical Forecast, geçmiş hava gözlemi/reanalysis veya doğruluk değerlendirmesi değildir.
- Open-Meteo için CC BY 4.0 atfı gerekir; ücretsiz API ticari olmayan kullanım içindir.
- Generalitat Valenciana resmi iklim kataloğu CC BY olarak listelenmiştir. İndirme TLS doğrulaması açıkken yapılmıştır; orijinal CSV ham dizinde tutulur. İşlenmiş GeoJSON iletişim telefonu/e-posta alanlarını içermez.
- Katalog snapshot'ındaki 24 kaydın biri core AOI + 3 km buffer ile kesişti. Kaydın listeye alınması şu anda açık olduğunu göstermez. Mevsimsel işletim durumu ve kapasite bilinmiyor.
- Resmi tesis koordinatı EPSG:25830'da sağlanır, GeoJSON EPSG:4326'ya dönüştürülür. Düzlemsel buffer València için EPSG:25830'da hesaplanır.
- Resmi tesis henüz walk grafına snap edilmedi; city bundle/optimizer entegrasyonu gelene kadar yaya erişim ve aday merkez planı `unknown` kalır.
- Forecast, sıcaklık ve resmi katalog farklı tarih/ürünleri temsil eder. Isı replay'i tarihsel arşiv verisidir; güncel forecast ayrı gösterilir.
