# Kişi 1 — Varsayımlar (valencia_south)

Bu dosya kodda ve config'te (`configs/valencia_south.yaml`) kullanılan varsayımları toplar.
Değerler config'ten değiştirilebilir; değiştirilirse burası da güncellenmelidir.

## Alan ve koordinat sistemi
- Core AOI `[-0.46, 39.39, -0.34, 39.48]` (EPSG:4326) bir **demo dikdörtgenidir, idari sınır değildir**.
- Buffer 3000 m, metrik CRS'te (EPSG:25830) köşeler korunarak (mitre) uygulanır. Yollar, tesisler ve
  nüfus hücreleri buffer içinden alınır; metrikler yalnız `in_core=true` hücreler içindir.
- Mesafe, alan, snap ve sel kesişimi EPSG:25830'da; dışa aktarım EPSG:4326. Saat dilimi Europe/Madrid.

## Veri yılları uyumsuzluğu
- Nüfus WorldPop 2025 (model tahmini), OSM indirme anındaki güncel harita, sel kapsamı 29 Ekim 2024
  (CEMS EMSR773). Birleşimi **retrospektif bir senaryodur**; olay anındaki gerçek erişim kaybı değildir.
  "Kurtarılan kişi", "önlenen ölüm" gibi iddialar yapılmaz.

## Nüfus
- WorldPop değeri kişi/piksel MODEL_ESTIMATE'tir, anlık kişi sayısı değildir.
- NoData sıfır sayılmaz: maskelenir, oranı manifest ve QC'ye yazılır. Negatif değerler de NoData sayılır.
- Varsayılan çözünürlük native 100 m (`aggregate_factor: 1`). 2 seçilirse 200 m'ye blok toplanır;
  toplam korunur (kenarda eksik bloklar da toplanır, veri atılmaz).
- Yalnız `pop > 0` hücreler DemandCell olur. `cell_id = wp_<row>_<col>` (kaynak raster ızgarası).
- Nüfus fallback'i (WorldPop 1 km / GHSL): doğrulanmış dosya URL'si elimde olmadığı için config'te boş
  bırakıldı. URL uydurulmadı; doldurulursa `fetch_data.py` sırayla dener.

## Yol ağı
- OSM via OSMnx, `graph_from_polygon(retain_all=True, simplify=True)`, drive ve walk ayrı.
  OSM = OBSERVED (topluluk haritası; eksik veya eski olabilir).
- Hiç edge'i olmayan (izole) düğümler atılır; sayısı graf metadata'sında (`isolated_nodes_dropped`).
  Küçük kopuk bileşenler korunur (retain_all); bileşen sayısı QC'de.
- Drive hızı: OSM `maxspeed` etiketi > config'teki highway sınıfı tablosu > 30 km/h fallback
  (OSMnx `add_edge_speeds` + `add_edge_travel_times`). Tablo (km/h): motorway 100, motorway_link 60,
  trunk 80, trunk_link 50, primary 50, primary_link 40, secondary 40, secondary_link 30, tertiary 30,
  tertiary_link 30, unclassified 30, residential 25, living_street 10, service 15, road 30.
  Bunlar serbest akış varsayımıdır; trafik, kavşak gecikmesi ve dönüş cezası yoktur.
- Walk hızı sabit 4.5 km/h.
- Walk grafında edge geometrisi dosya boyutu için atılır (`keep_geometry.walk: false`); drive grafında
  sel kesişimi ve harita için WKT olarak tutulur.
- `physical_segment_id = "<osmid>:<min(u,v)>-<max(u,v)>:<sha1(geometri)[:8]>"`. Geometri, küçük ID'li uç
  düğümden başlayacak şekilde yönlendirilip 7 ondalığa yuvarlanır. Sonuç: bir yolun iki yönü aynı ID'yi
  alır; aynı düğümler arasında farklı osmid veya farklı geometriye sahip paralel yollar farklı ID alır.
  Birden çok osmid birleştirilmiş edge'lerde osmid'ler sıralanıp `+` ile birleştirilir.

## Snap
- En yakın düğüm, EPSG:25830'da (shapely STRtree). Limit: drive 500 m, walk 300 m.
- Limit dışı: `too_far` (node yok, mesafe kaydedilir). Graf boş/konum yok: `unmapped`.
  Eşit uzaklıkta en küçük node ID seçilir (deterministik).
- Nüfus korunumu: her ağ için core toplam = snapped + too_far + unmapped (`CityBundle.snap_summary`).
  `population_summary` içindeki `unmapped_pop` = too_far + unmapped.
- Snap, düğümün büyük bileşende olup olmadığına bakmaz; kopuk adacığa snap olan hücre erişim hesabında
  ulaşılamaz görünebilir (kişi 3'ün motoru bunu doğal olarak yansıtır).

## Tesisler
- Hastane: `amenity=hospital` veya `healthcare=hospital`. `availability="assumed"` (açık olup olmadığı,
  kapasitesi bilinmiyor), `capacity=null`.
- Serinleme adayı: `amenity` ∈ {community_centre, library, townhall, social_centre}; `type="cooling_candidate"`,
  hipotetik; `cost_units=1.0` varsayım. Resmî iklim sığınakları eklenmedi (kişi 2'nin işi).
- Poligon → `representative_point()` (poligonun içinde garanti nokta).
- Tekilleştirme: aynı OSM objesi bir kez; aynı tip + aynı isim (büyük/küçük harf duyarsız) + 50 m
  içindeyse ID'si alfabetik küçük olan tutulur. İsimsiz objeler isimle eşleşmediği için tekilleştirilmez.
- `facility_id = osm_<element>_<id>` (ör. `osm_way_123`).

## Sel senaryosu
- Gerçek kaynak: CEMS EMSR773 **AOI03 "Horta Sud" GRA v2** ürünü, `observedEvent` katmanı (OBSERVED).
  İlk aday AOI30 "Valencia Sud" (lat 39.27–39.36) core AOI'nin (39.39–39.48) güneyinde kaldı; 3 km
  buffer'la bile drive ağıyla örtüşme 0 çıktı (2026-12-19 ölçümü). AOI03 bbox (-0.639, 39.353, -0.362,
  39.505) Paiporta/Benetússer'i kapsıyor; v2 "tüm sel izleri çizilmemişti" düzeltmesidir. AOI sınırı
  değişmedi, yalnız sel ürünü seçimi değişti. Katmandaki tüm
  poligonlar (ör. "Flooded area", "Flood trace") birlikte kullanılır; değerler QC'ye yazılır.
  Kapsam AOI+buffer poligonuna kırpılır ve 2 m toleransla sadeleştirilir (yalnız dosya boyutu için).
- valid_time: ZIP içindeki tarih benzeri kolonlardan en geç ISO tarih seçilir; ham değerler QC'ye yazılır.
  Bulunamazsa null.
- **Afet alanı yol kapanmasının kanıtı değildir.** Senaryo `kind="SCENARIO"`dur.
- f = edge geometrisinin (yoksa u→v düz çizgi) sel poligonu içindeki uzunluk oranı.
- Severity eşikleri: low → slow f ≥ 0.5, closed yok; medium → slow f ≥ 0.2, closed f ≥ 0.6;
  high → slow f > 0, closed f ≥ 0.3.
- Slow çarpanı `1 + 2f` (≥ 1). Closed için multiplier null.
- Köprü/tünel (`bridge`/`tunnel` etiketi "no" dışında bir değer) segmentleri kapatılmaz: durumları
  bilinmediği için `slow` + `reason="bridge_or_tunnel_uncertain"`.
- Bir fiziksel segmentin tüm yön/key kayıtları aynı status, multiplier ve maliyeti alır (segmentteki en
  yüksek f).
- Yeniden açma maliyeti: `max(1, ceil(etkilenen_km × 1))` birim, segment başına; etkilenen_km = f ×
  segment uzunluğu. Birim soyut bütçe birimidir, para değildir.
- `seed=42` yalnız kayıt içindir; hesapta rastgelelik yoktur. Aynı girdi aynı JSON'u verir.
- Örtüşme yoksa boş `edge_impacts` ve uyarı (hata değil).
- Fallback: CEMS ZIP yoksa core'un güneybatı–kuzeydoğu köşegeni boyunca 800 m genişlikte hipotetik bir
  koridor (`kind="SYNTHETIC"`). **Gerçek 2024 sel sınırı değildir.** JRC Flood Hazard v2.1 (GEE erişimi
  gerektirir) bu betikte denenmez.

## İndirme
- Her indirme: timeout 120 s, 3 deneme, üstel backoff (2, 4 s), `.part` dosyasına yazıp tamamlanınca
  ad değiştirme, cache. Sonuç `fetch_log.json`'a (url, zaman, http durumu, byte, sha256, status, hata).
- Nüfus için önce `/vsicurl/` ile yalnız AOI+buffer penceresi okunur; bu durumda sha256 kırpılmış
  dosyanındır (manifest limitations'ta belirtilir). Olmazsa tam dosya indirilir.
- OSM fallback'i Geofabrik `valencia-latest.osm.pbf`; okumak için `osmium` python paketi (`.[pbf]`)
  gerekir ve POI'ler bu yoldan gelmez (tesis listesi boş kalır, QC uyarısı yazılır).
