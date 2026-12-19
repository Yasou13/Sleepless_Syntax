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
