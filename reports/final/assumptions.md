# Varsayımlar (Faz 1–8, final dal)

Her yeni modülün varsayımları. Kod içindeki docstring'lerle aynıdır; değişirse ikisi birlikte güncellenir.

## Faz 1 — sel planı (`resilience/optimize.py`)
- Aday listesi: orijinal grafta eşik içinde hastaneye ulaşan ama sel sonrası ulaşamayan hücrelerin en kısa
  yol ağacı (en yakın hastaneye, paralel kenarlardan en hızlısı) üzerindeki kapalı adaylara, taşıdıkları
  nüfus eklenir. Sıralama: taşınan nüfus ↓, kenar sayısı ↓, ID. Aynı liste tüm yöntemlerde kullanılır.
- Yol grubu (`grouping="road"`): aynı OSM `name` (yoksa `osmid`) taşıyan ve bir düğümü paylaşan kapalı
  segmentler tek müdahaledir; maliyet üye segment maliyetlerinin toplamıdır. Adı/osmid'i olmayan segment
  tek başına kalır.
- Hızlı değerlendirme: grafı kopyalamadan kenarlar geri yüklenir, eşik cutoff'lu Dijkstra çalışır, geri
  alınır. Sonuç `calculate_access` ile aynıdır (test: `steps[-1].cumulative == after - disrupted`).
- `steps[]` seçim sırasıdır (greedy için bütçe/fayda oranı sırası); optimum iddiası yoktur.

## Faz 3 — tahmin (`resilience/forecast`)
- Baseline'lar: klimatoloji (aynı takvim ayının ortalaması, desiller empirik), mevsimsel naive (geçen yılın
  aynı ayı, yayılım tek-dönem değişimlerinden), persistence_seasonal (son değer + aynı mevsim ve ufuk için
  geçmiş ortalama değişim).
- Sınama: son 36 ay, her ay bir başlangıç, 3 ay ufuk; model yalnız başlangıçtan önceki veriyi görür.
- Plan tahmini sınamada en düşük MAE'yi veren modelle yapılır. TimesFM yalnız çalışıp kazanırsa seçilir.

## Faz 4 — kuraklık ve su (`resilience/hazards/drought.py`)
- SPI: takvim ayı başına gamma (Thom MLE yaklaşımı), sıfırlar karma dağılımla; her ay için ≥ 10 toplam şartı.
- Doluluk: şehre hizmet eden barajların kapasite ağırlıklı ortalaması; eksik ay doldurulmaz, atlanır.
- Alarm seviyeleri %50 / %30 / %15 kullanıcı parametresidir; resmî eşik değildir.
- Seviyeye kalan süre: q0.1 kötümser, q0.5 medyan, q0.9 iyimser tahmin serisinin eşiğin altına ilk indiği ay.
- Öncelik ağırlığı: ufuk içinde kötümser tahminle ulaşılan en kötü seviye (normal/dikkat 1.0, alarm 1.5,
  acil 2.0); tüm hücrelere eşit (mekânsal kırılganlık verisi yok). Kişi sayısı değildir.
- Su noktası adayları varsayımsaldır; kapasite ve su miktarı modellenmez (uncapacitated). Litre/kişi,
  kesinti tarihi ve şebeke arızası hesaplanmaz.
- "En geç kurulum ayı": kötümser tahminin `alarm` seviyesine indiği ay.

## Faz 5 — deprem (`resilience/hazards/earthquake.py`)
- Senaryo kullanıcı tanımlıdır ("olursa"); deprem tahmini yapılmaz.
- GMPE: `ln PGA[g] = -4.842 + 1.1 M − 1.297 ln(R_hip + 5)`, σ = 0.6 (olaylar arası ½σ, içi ≈0.87σ).
  Katsayılar **gösterim amaçlı**, kalibre edilmiş yayımlanmış bir GMPE değildir (M6.5: 10 km'de ≈0.3 g,
  30 km'de ≈0.1 g olacak şekilde seçildi). Gerçek kullanımda yayımlanmış GMPE veya ShakeMap senaryo ürünü
  kullanılmalıdır.
- Kırılganlık: HAZUS tipi lognormal; köprü/tünel medyan yavaşlama 0.25 g, kapanma 0.45 g (β 0.6); diğer
  yollar 0.60 g / 1.20 g (β 0.7). Değerler **varsayımsaldır**.
- Maliyet: köprü 5, yol segmenti 1 birim (config veya `intervention_costs.csv` ile değişir).
- Sağlam plan: N tekrarın ortalama erişimine göre greedy; adaylar herhangi bir tekrarda kapanan
  segmentler, kapanma sıklığına göre kısa liste. Random/cheapest aynı aday ve bütçeyle.
- Manisa AOI `[27.33, 38.57, 27.52, 38.67]` başlangıç önerisidir; ekip onayı gerekir. Örnek senaryolar
  (M6.5 merkez, M6.0 doğu) varsayımsaldır.

## Faz 6 — eylem planı (`resilience/action_plan.py`)
- Her tehlike varsayılan bütçe/eşikteki planıyla girer; bütçe paylaştırılmaz, birleşik toplam bilgi amaçlıdır.
- Birden fazla müdahale senaryosunda ortak çıkan segment `priority` işaretlenir.
- Sıcak hava son tarihi "sıcak sezon öncesi" metnidir; tarih uydurulmaz.

## Faz 7 — export (`resilience/web_export.py`)
- Nüfus grid'i: core hücreler 500 m'lik (enlem düzeltmeli derece) kutulara toplanır; toplam korunur,
  sapma > max(1 kişi, 1e-6) ise export durur.
- Ana yollar: OSM `motorway…secondary` sınıfları; grafta bu sınıf yoksa (sentetik) tüm segmentler.
- `generated_at` dışında aynı girdiden aynı dosyalar üretilir (`SOURCE_DATE_EPOCH` ile tamamen sabit).

## SYNTHETIC grid şehir (`resilience/synthetic.py`)
- 24×24 sokak ağı, kuzey-güney nehir yalnız 4 satırda bir köprüyle geçilir, hastaneler batı yakada.
- İki sel bölgesi: nehir kıyısı (yüksek etki) ve paralel servis yollu sanayi köşesi (çok kenar, düşük etki).
- Yağış serisi mevsimsel + son 20 ayda kuraklık; baraj serisi basit kova modeli. Hepsi sentetiktir;
  gerçek sonuç gibi sunulmaz.

## Düzeltme turu (P0–P3)
Kod artık `resilience/search.py` (ortak arama), `flood_opt.py` (sel/deprem ağ onarımı), `coverage_opt.py`
(ısı/su/ağaçlandırma kapsaması) ve `plan.py` (`plan()`) dosyalarındadır; `resilience.optimize` eski
importlar için yeniden dışa aktarır.

- **Su basan hastane (P0-1):** sel poligonu içinde kalan hastane `disabled_facility_ids` ile senaryo boyunca
  devre dışıdır. Binanın gerçekten hizmet dışı kaldığının kanıtı değildir. Derinlik rasterinde eşik nokta
  derinliğidir.
- **Ad-nötr eşitlik bozma (D1):** `en ucuz önce` (`cheapest`), kısa liste, `greedy` ve `tam arama`
  deterministik eşitlik bozmada alfabetik aday kimliği yerine `sha256(id)` özetini (`tie_key`) kullanır.
  Böylece aday isimlendirmesi (ör. `atl_bridge_kuzey`) baseline sıralamasına sızmaz.
- **Genişletilmiş ileri bakış ve 1-değişim (D1):** `greedy` her adımda bütçeye sığan en iyi tek aday ile
  kısa listenin ilk `K=12` adayından (en çok 66 çift) bütçeye sığan en iyi çifti `kazanç / maliyet`
  oranıyla karşılaştırır; çift daha iyiyse ikisini birlikte ekler ve `steps[]` kaydında opsiyonel
  `step_group` (ör. `pair_1`) ile işaretler. Çift aramasında zaman bütçesi aşılırsa tek adıma düşer ve
  `stop_reason: "pair_lookahead_time_budget_fallback"` yazar. Ardından bütçeye sığan 1-değişim yerel
  iyileştirme (1-swap) uygulanır; optimum garantisi iddia edilmez.
- **Seri darboğaz (P0-2):** `grouping="corridor"`: yol grubu + yalnız iki komşulu düğümde
  birleşen ardışık kapalı segmentler tek müdahale. Aday listesi önce **en ucuz yeniden bağlanma ağacına**
  (kapalı segment cezası = 10 × eşik × segment süresi), sonra orijinal en kısa yol ağacına göre sıralanır.
- **Deprem kısa listesi (P0-3):** beklenen etki = tekrarlar üzerinden ortalama taşınan kayıp nüfus
  (kapanma sıklığı × kayıp nüfus); eşitlikte sıklık, sonra `sha256(id)`.
- **Hücre ağırlıkları (P0-4):** ağırlık_i = w · (1 + v_i); v_i ısıda S, kuraklıkta V skorudur. Veri yoksa
  üniform ağırlık ve "DEGRADED: uniform" uyarısı.
- **Isı adası skoru (P1-5):** H = LST'nin şehir içi 5–95. yüzdelik aralığına göre normalize aşımı, G = 1 − NDVI
  (0–1'e kırpılmış) ile geçirimsiz yüzey ortalaması, V = yaşlı oranı × nüfus yoğunluğu (normalize).
  S = 0,4·H + 0,3·G + 0,3·V (config `uhi`). **°C tahmini değildir.**
- **Ağaçlandırma planı (P1-6):** hedef Σ S·nüfus (yürüme mesafesinde); kesin °C düşüşü iddiası yok.
  Kuraklık seviyesi alarm/acil ise kuraklığa dayanıklı tür / gölgelik uyarısı eklenir.
- **Tesis yükü (P2-7):** her erişen hücre eşik içindeki en yakın tesise atanır (eşitlikte küçük ID);
  `utilization_ratio = atanan / kapasite`. Kapasite bilinmeyen tesiste oran yoktur. Plan kapasiteyi kısıt
  olarak **kullanmaz** (kapasiteli model ikinci adım olarak bırakıldı: fixture'larda kapasite verisi yok).
- **Deprem fiziği (P2-8):** ShakeMap alanında artık dağılım σ = 0,3 (ln); mekânsal korelasyon `corr_km`
  bloklarında varyansın yarısı ortak (ayrı seed'li RNG; `corr_km=0` eski diziyi aynen üretir). Moloz kapanması
  medyan 0,50 g, β 0,6 (varsayımsal), yalnız dar sokak sınıflarında.
- **Sel derinliği (P2-8):** > 0,3 m otomobil, > 0,6 m ambulans için kapalı; arası yavaş (çarpan 1 + 2·d/eşik).
  Yüksek şiddette köprü kapatma yalnız `bridge_policy="close_on_high"` ile.
- **Hız (P2-9):** sel amaç fonksiyonu tek seferlik ters komşuluk listesi + heapq Dijkstra; büyük GraphML
  okumaları `data/cache/graphs/` altında pickle önbelleğe alınır (dosya boyutu + değişiklik zamanı anahtarlı;
  `RESILIENCE_GRAPH_CACHE=0` kapatır). Sağlam deprem planı 30 tekrarda ~1,7 sn olduğu için paralel işlem
  eklenmedi.
- **TimesFM (P2-10):** 3.0 ağırlıkları yalnız açık lisans bayrağıyla; 2.5 (Apache-2.0) checkpoint'i
  `forecast.timesfm_checkpoint` ile seçilir (adaptör doğrulanmadı). Holt-Winters: sönümlü (φ 0,9) toplamsal
  trend + mevsim, α/β/γ küçük ızgarada bir-adım hatasına göre.
- **Resmî tesisler (P3-11):** `official_facilities.geojson` her şehirde pakete eklenir; aynı ID'de resmî kayıt
  kazanır. OSM su noktası aday etiketleri opsiyoneldir ve varsayımsaldır.
