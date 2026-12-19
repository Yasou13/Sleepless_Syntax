# B1 — Resmî serinleme merkezleri ve veri toplama

19 Aralık 2026 · `barcelona_ciutat_vella` · **PARTIAL / DEGRADED**

Belediyenin doğrudan Open Data BCN CSV dağıtımı 403 Forbidden döndürdü. Generalitat de Catalunya'nın yayımladığı belediye kaynaklı veri ve Barcelona Belediyesi'nin kendi tesis detay sayfaları başarıyla indirildi. Tesis envanteri ve konum doğrulaması tamamlandı, çalışma saatleri ve mevsim bilgileri kısmi. B2 verisi hazırdır.

## Kaynaklar ve indirme kanıtı

| Kaynak | Tarih/sürüm, lisans | Sonuç |
|---|---|---|
| [Datos.gob.es — Barcelona ağ kataloğu](https://datos.gob.es/es/catalogo/l01080193-red-de-refugios-climaticos-en-la-ciudad-de-barcelona) · [CSV dağıtımı](https://opendata-ajuntament.barcelona.cat/data/dataset/8f9da263-ff41-4765-ab0d-61b97d7a00b2/resource/7ecae024-6cb2-427d-b2d0-e170500e2a38/download) | Katalog 23.09.2025, dağıtım metadata 21.07.2021; CC BY 4.0 | **failed**, HTTP 403; 146 byte HTML hata yanıtı. CRS ve dosya SHA-256 null. |
| [Aynı kataloğun JSON dağıtımı](https://opendata-ajuntament.barcelona.cat/data/dataset/8f9da263-ff41-4765-ab0d-61b97d7a00b2/resource/d88129fe-7aaa-4ae6-b9fd-908ad3f7480d/download) | Katalog 23.09.2025; CC BY 4.0 | Aynı engelli host, indirilmedi. |
| [2017 ekipman ve park sığınakları GPKG kataloğu](https://datos.gob.es/es/catalogo/l01080193-espacios-y-equipamientos-publicos-refugio-de-la-ciudad-de-barcelona-para-la-poblacion-mas-vulnerable-a-una-ola-de-calor) | Tarihsel 2017, dağıtım metadata 06.10.2022; CC BY 4.0 | Aynı engelli host, indirilmedi. 2026 güncel ağından ayrı tarihsel ürün. |
| [Generalitat 9gu7-iwci](https://analisi.transparenciacatalunya.cat/d/9gu7-iwci) · [CSV](https://analisi.transparenciacatalunya.cat/api/v3/views/9gu7-iwci/export.csv?accessType=DOWNLOAD) · [JSON alternatif](https://analisi.transparenciacatalunya.cat/api/v3/views/9gu7-iwci/query.json?accessType=DOWNLOAD) | Dataset satır güncellemesi 10.12.2026 10:04:24 UTC; seçilen belediye kayıtları 01.12.2026. [Generalitat yeniden kullanım şartları](https://web.gencat.cat/ca/generalitat/dades-indicadors/dades-obertes/llicencies), metadata `SEE_TERMS_OF_USE`. | **CSV downloaded**, HTTP 200, 794.857 byte, SHA-256 `be032ed2b12c615dc830137e10676d9a52b3a89fdb459179c665e3a37d466e4f`. JSON formatı keşfedildi, CSV yeterli olduğu için ayrıca indirilmedi. |
| [Generalitat metadata JSON](https://analisi.transparenciacatalunya.cat/api/views/9gu7-iwci) | 10.12.2026; aynı şartlar. Latitude/longitude WGS84 (EPSG:4326) olarak belgelenmiştir. | **downloaded**, HTTP 200, SHA-256 `1515981863ec994a80788b6e88320c0e415d01fc3c11fcc4898aa04f90af9736`. |
| [Belediye ağ tanımı](https://www.barcelona.cat/barcelona-pel-clima/en/specific-actions/climate-shelters-network) · [belediye listesi](https://www.barcelona.cat/barcelona-pel-clima/ca/projectes-i-accions/accions-concretes/xarxa-de-refugis-climatics/llistat-refugis) · tesis detayları | 19.12.2026 anlık web kaydı; [Barcelona yeniden kullanım şartları](https://www.barcelona.cat/ca/avis-legal) | Ağ sayfası ve liste başarıyla indirildi. Belediye listesinde görünen ilçe filtrelerinin JSON yanıtlarıyla 21 ek bağlantı ad/adres karşılaştırmasıyla bulundu. 153 farklı detay URL'sinden 151 HTTP 200, iki HTTP 500. |

Atıf: Generalitat de Catalunya, Departament d'Interior i Seguretat Pública ve Ajuntament de Barcelona. Kaynak adları, tarihler ve koşullar kayıt başına korunur. Belediye sayfalarından yalnız tesis bilgisi, yayımlanan saat/fiyat/özellik ve bağlantılar aktarılır. Ham CSV ve sayfalar `data/raw/barcelona_ciutat_vella/` altında gitignored tutulur.

Tüm ilk denemeler, HTTP durumları, hatalar, URL'ler, dosya byte sayıları ve SHA-256 değerleri [b1_source_fetch_log.json](b1_source_fetch_log.json), [b1_detail_fetch_log.json](b1_detail_fetch_log.json), [b1_district_fetch_log.json](b1_district_fetch_log.json) ve birleştirilmiş [fetch_log.json](fetch_log.json) içindedir. İlk sandbox DNS hatalarından sonra izinli HTTP istekleri yapıldı. Open Data BCN engeline karşı kimlik değiştirme veya alternatif IP kullanılmadı. İlçe JSON sayfalamasının beş HTTP 200 yanıtı ilk ayrıştırmada başarısız oldu, yanıt biçimine uygun olarak yeniden işlendi. Her ham başarılı sayfanın kendi hash'i logdadır.

## Kapsam ve kalite kontrolü

Katalonya CSV'si 2733 kayıt içerir. `Codi Municipi=080193`, `Municipi=Barcelona` ile 576 Barcelona kaydı elde edildi. Kaynağı `Ajuntament de Barcelona` olarak belirtilen 557 kayıt seçildi. Diğer 19 Barcelona kaydı farklı kurum kökenli olduğundan belediye ağı hesabına dahil edilmedi. Bu değerler sadece filtreleme denetimidir.

Mevcut OSM Ciutat Vella relation 3765380 çekirdek poligonu, EPSG:25831 ve 1500 m tampon kullanıldı. Proje mitre tamponu 198 noktayı kapsar ancak bazı sivri uçları çekirdekten 1500 m uzağa taşar. Gerçek metrik uzaklık da en çok 1500 m olacak şekilde 39 nokta dışlandı. Kalan 159 aday kayıt 53 çekirdek ve 106 tampon konumundaydı. Kimlikler benzersiz, koordinatlar sonlu, kaynak kodları ve tarihler geçerliydi.

Belediye detay sayfasının ve Generalitat kaydının konumu arasındaki fark EPSG:25831 ile hesaplandı. 300 m (mevcut yaya snap sınırı) üzerindeki dört kayıt [karantina GeoJSON](b1_coordinate_conflicts.geojson) içinde saklandı. Kalan 155 kayıt B2 girdisidir. Aynı konumdaki yedi kayıt ayrı tesis/alt tesis kimliklerine sahiptir; kapasite veya fiziksel benzersiz mekan sayısı için birleştirilmeden sayılmamalıdır.

| Alan türü | Çekirdek | Tampon | Toplam |
|---|---:|---:|---:|
| Kapalı | 44 | 79 | 123 |
| Açık | 7 | 23 | 30 |
| Karma | 1 | 0 | 1 |
| Bilinmeyen | 1 | 0 | 1 |
| **Toplam** | **53** | **102** | **155** |

Alan türü 145 tesiste belediye detayındaki iç/dış alan etiketleriyle, 9 tesiste belediye türünün belirgin anlamıyla sınıflandırıldı. Bir alan türü bilinmiyor (Filmoteca de Catalunya). Mikro sığınaklar belediyenin tanımı gereği kısa süreli kapalı alanlardır. Türü karma olabilecek kayıtlarda detay etiketi bulunmadığında `unknown` kullanılır.

132 kayıt yayımlanmış saat tablosuna, 72 kayıt açık dönem satırına sahiptir. 23 kayıtta saatler bilinmiyor (çekirdekte 7). 3 alt tesis aynı detay URL'sini paylaşır; zaman çizelgeleri tek tek güvenle atanmadan kayıtlarda null tutulur. Dört kayıtta belediye listesindeki doğrudan link bulunamadı veya ad/adres güvenle eşleştirilemedi. İki detay sayfası HTTP 500 döndürdü. 14 tesiste yayımlanan uyarılar, 17 tesiste fiyat alanı ve 13 yüzme tesisi kaydında ücret olasılığı ayrı saklanır. Belediye ağı genel şartlarında yüzme havuzları ücretli olabilir. Kütüphaneler için grev kaynaklı açıklık uyarıları vardır. 20 kayıtta Generalitat hareket kısıtı erişilebilirlik bildirimleriyle belediyenin daha kısıtlayıcı detay etiketi birlikte görüldü, `mobility_access_conflict` olarak işaretlendi. Bu alanlar B2'de erişim kısıtlarını parametreleştirmek için kullanılabilir.

Belediyenin güncel kış listesi, yaz mevsiminin tam aktif tesis listesinden farklıdır. Detay tablosu takvim dönemleri, günler, saatler, fiyat ve açıklamalar içerir. Kayıt bazında yalnız yayımlanan değerler korunur, `null` eksiktir. 2026 veri kesiti, 2025 Ağustos sıcak hava olayındaki gerçek sığınak açıklığını göstermez. Sığınak ağı `OBSERVED`, bu girdiden yürütülecek erişim ve kullanılabilirlik varsayımları `SCENARIO`; kapasite bilinmiyor (`uncapacitated`).

## B2 devir paketi

- [b1_official_facilities.geojson](../../data/inputs/barcelona_ciutat_vella/b1_official_facilities.geojson), EPSG:4326, `cooling_existing`, v2 uyumlu. `source_date`, `source`, `kind`, `source_kinds`, `accessibility`, `active_season`, `days`, `hours` alanları mevcut. `schedule[]` dönem-gün-saat ilişkisini, fiyat ve kayıt açıklamasını korur. Alan türü `space_type`, kaynağı `classification_source`, kapsamı `scope`, `in_core`, `distance_to_core_m`. `availability=observed` yayımlanmış ağ üyeliğini ifade eder. Seçilen tarih/saatte hizmet varsayımını `schedule`, `detail_warning`, `access_policy` ve `mobility_access_conflict` ile B2 ayrı tanımlamalıdır.
- [b1_shelter_qc.json](b1_shelter_qc.json) — 155/155 kayıt mevcut yaya grafına 300 m sınırı içinde snap edildi, 0 unmapped; v2 alan doğrulamasında 0 geçersiz kayıt. Dosya SHA-256 `f04f59fbb63fc6227d2c6ef8e8ff6189bc61f19e4f2776a2b5e056bbabfb7621`.
- [b1_data_manifest.json](b1_data_manifest.json) — B1 veri kaynakları ve çıktı manifesti. [data_manifest.json](data_manifest.json) içinde de B1 provenance ve ayrı edinim durumu kaydedildi. Üst `manifest` bölümü mevcut OSM proxy paketinin üretim manifestidir.
- [b1_supplemental_links.json](b1_supplemental_links.json) — sonradan bulunan URL, ad ve adres eşleştirmesi, ilgili belediye liste endpoint'i ve yanıt SHA-256'sı.

B2 mevcut `resilience.sources.official_facilities.load_official_facilities` yükleyicisine `b1_official_facilities.geojson` yolunu, mevcut yaya grafını, `metric_crs` ve `snap_max_m` ayarlarını açıkça verebilir. Resmî tesis senaryosunda mevcut OSM proxy sığınak kümesinden ayrı tesis kümesi kullanarak ortak karar motoruyla karşılaştırma yapılabilir. B1 dosyası genel şehir paketi konfigürasyonuna otomatik eklenmedi. Özgün `official_facilities.geojson`, OSM proxy config'i, B-3 erişim sonuçları ve mevcut web export'ları karşılaştırmaya hazır olarak korunur.

Yerel ham CSV ve detay sayfalarıyla yeniden üretim:

```powershell
python scripts/fetch_barcelona_shelter_details.py --city configs/barcelona_ciutat_vella.yaml
python scripts/build_barcelona_shelters.py --city configs/barcelona_ciutat_vella.yaml
```

İlk komut kayıtlı URL/SHA geçmişini kullanır, yeni bağlantılar varsa kontrollü hızda indirir. İkinci komut yerel ham dosyalardan bağımsız B1 girdi ve QC dosyasını üretir. Veri kaynağı yeni bir sürüme güncellenirse manifest ve log hash'leri yeni sürüm için yeniden kaydedilmelidir.

## Doğrulama ve sıradaki adım

- `python scripts/build_barcelona_shelters.py --city configs/barcelona_ciutat_vella.yaml` → 155 geçerli kayıt, 155 yaya snap, 0 unmapped, 4 ayrı koordinat çatışması. 146 doğrulanmış tekil detay bağlantısının tamamında sayfadan alınan WGS84 nokta mevcuttu.
- 198 başarılı ham indirme kaydının byte ve SHA-256 değerleri tekrar hesaplandı. B1 manifesti `Manifest.from_dict` doğrulamasından geçti; B2 dosyasının SHA-256'sı manifest, QC ve ana veri manifestinde eşleşti.
- `python -m pytest -q --basetemp .pytest-tmp/b1-check -o addopts=''` → **504 passed in 98.68s** (çıkış 0). Varsayılan Windows sandbox temp yolu üç mevcut testte uzun yol hatası verdi; ilk kısa geçici dizin denemesinde üst klasör eksikti. Üst klasör oluşturulup kısa yol kullanıldığında tüm paket geçti.
- B1 **MET** — belediye kaynaklı alternatif açık veri indirme, koordinat/ad/tür kontrolü, iç/dış alan etiketleri, yerel filtre, SHA-256, kaynak/lisans/CRS, B2 girdisi ve mevcut yaya ağı uyumu.
- B1 **NOT MET** — doğrudan belediye Open Data dağıtımı ve resmî sınır dosyası, tüm tesislerde eksiksiz sezon/saat bilgisi; dört konum uyuşmazlığı, iki HTTP 500. Toplam hazırlık DEGRADED.
- B2 kapsamı — bu girdiyle farklı açık alan/kapalı alan ve saat/mevsim varsayımları altında erişim hesapları; mevcut OSM proxy senaryosu karşılaştırması. B1 optimizasyon veya yeni web çıktısı üretmedi.
