# Barcelona Ciutat Vella — B-2/B-3 veri kapsamı

- B1 (19.12.2026): belediye tarafından kaynak olarak bildirilen Generalitat tesis kayıtları ve belediyenin kamuya açık detayları ayrı B2 girdisinde tutulur. Çekirdek OSM relation 3765380 ve EPSG:25831 mesafe hesabı kullanılır. Projenin mitre tamponunun dışa uzayan uçları 1500 m gerçek metrik uzaklıkla sınırlandırıldı. İki kaynağın noktaları 300 m üzerinde ayrışırsa kayıt B2 girdisinden çıkarıldı; çakışmayan kaynaklar korunur. Yayınlanmış kayıtlar saat, kapasite veya seçilen tarihte açıklık garantisi vermez. Ayrıntı [B1 raporunda](b1_evidence.md).

- Belediye idari sınır ve iklim sığınağı katalogları için insan kontrolünde 403 Forbidden bildirildi. Portal URL'leri kayıtlı, tam dosya URL'leri bilinmiyor. B-3 OSM relation 3765380 kaynak poligonunu kullanır.
- Config EPSG:25831 metrik CRS, EPSG:4326 dışa aktarım, Europe/Madrid saat dilimi ve 1500 m tampon kullanır. KPI yalnız OSM çekirdek poligonundaki raster merkezleriyle sınırlıdır. Raster penceresinde çekirdek dışında kalan nüfus ayrı raporlanır. Tampon, 15 dakikalık 4,5 km/saat yürüyüş ve 300 m snap sınırını kapsar.
- WorldPop İspanya R2025A v1 2025 ürünü indirildi, AOI+tampon penceresi yerelde kırpıldı. OSM yaya ağı ve POI verisi 19 Aralık 2026 anlık kesitidir.
- Yaya grafı etkin. v2 paket üretildiğinde drive grafı boş ve MISSING etiketli olur.
- OSM park/bahçeleri varsayılan açık alan proxy'leridir. Kamusal erişim kesin olarak doğrulanmadı, bilinen kısıtlı/ücretli kayıtlar dışlandı. OSM meydanları veya yüksek erişim açığı olan talep düğümleri için gölgeli nokta senaryo adayları kurulur. Aday maliyeti 1 senaryo birimi; alan, gerçek maliyet, kapasite ve sıcaklık etkisi bilinmiyor.
- B-3 üniform, kapasitesiz senaryoda yalnız yaya erişimi ve ek erişim kazanan tahmini nüfusu hesaplar. Isı gözlemi ve ASPB sağlık bağlamı ayrı veri ürünleridir. Ayrı UHI/ağaçlandırma öncelik modeli veri yokluğunda MISSING kalır.
