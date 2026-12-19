# Kişi 3 — Model varsayımları ve entegrasyon sözleşmesi

**19 Aralık 2026 · Resilience Atlas · veri sözleşmesi v2**

## Kapsam ve veri durumu

- Kişi 3'ün P0 sel restorasyonu ve P1 serinleme merkezi optimizasyonu `tiny_city` sentetik verisiyle test edildi. Gerçek València şehir paketi, gerçek afet katmanı ve resmî merkez kayıtlarıyla uçtan uca doğrulama bekliyor. Gerçek veri kabul kriteri `NOT MET`.
- Pilot `valencia_south` için planlanan core alan WGS84 bbox `[-0.46, 39.39, -0.34, 39.48]`, buffer 3.000 m ve metrik CRS EPSG:25830'dur. Core alan temsili dikdörtgendir. Fixture ID'si `tiny_city` ayrıdır. Nüfus, yollar ve tesisler yalnızca sentetiktir.
- Katman türleri `OBSERVED` (gözlem), `MODEL_ESTIMATE` (model tahmini), `FORECAST` (öngörü), `SCENARIO` (varsayımsal senaryo), `SYNTHETIC` (sentetik veri) olarak tutulur. PlanResult `kind=SCENARIO` ve `source_kinds` alanlarıyla girdi kökenini taşır. Gerçek entegrasyonda kaynak, veri sürümü, tarih, lisans ve kapsama manifestten doğrulanmalıdır.
- 2025 WorldPop, güncel OSM ve 29 Ekim 2024 CEMS girdilerinin birlikte kullanılması planlanan retrospektif simülasyondur. Olay anındaki nüfus, yol kapanmaları ve seyahat süreleri ölçülmüş olmayacaktır. Isı senaryosu ayrı tarih ve kaynakla yürütülür.

## Erişim ve sel restorasyonu (P0)

- Yönlü `MultiDiGraph` üzerinde kenar maliyeti saniyedir. Reverse multi-source Dijkstra, erişim yönlerini ve paralel kenarları korur. Eşik dahil (`<= T`) değerlendirilir. Fixture eşiği 300 s, planlanan gerçek şehir varsayılanı 30 dakikadır. Her iki eşik de senaryo parametresidir.
- Yalnız core tahmini nüfusu paydada yer alır. Yol ve tesisler buffer içinden de gelebilir. Eşlenmemiş nüfus ayrı tutulur. Nüfus korunumu `total_pop = accessible_pop_est + inaccessible_mapped_pop_est + unmapped_pop`. Core coverage ve mapped-only coverage ayrı gösterilir. Erişim süresi ortalama ve medyanı yalnızca eşik içinde erişebilen nüfusa aittir.
- Gözlemlenmiş veya varsayılmış kullanılabilirlikteki eşlenmiş tesisler aktif kabul edilir. Durumu bilinmeyen veya ağ bağlantısı eksik tesisler uyarıyla dışarıda tutulur. Tesis kapasitesi ve hizmet kalitesi mevcut erişim göstergesine dahil değildir.
- Sel senaryosu açık kenarları korur, yavaş kenarlarda süreyi çarpanla artırır ve kapalı kenarları çıkarır. Ana graf korunur. Kapanmış fiziksel segmentin tüm ilgili direction/key kenarları tek maliyetle geri yüklenir. Aynı segment tekrardan ücretlendirilmez. Maliyetler temsili senaryo birimidir.
- Greedy, güncel durumda pozitif marjinal erişim kazancı/maliyet üzerinden seçer. Sıfır kazançta durması, birleşik müdahalelerin faydalı olabildiği durumlarda sınırlılık oluşturur. Random 10 seed, Cheapest artan maliyet ve deterministik ID, Exhaustive en çok 12 kısa listedeki adayla çalışır. Tüm yöntemlerde başlangıç durumu, eşik, nüfus, maliyet ve bütçe ortaktır. Paylaşımlı cache ile yöntem başına varsayılan 10 s kooperatif arama limiti vardır. Hazırlık ve tek bir devam eden graf hesabı bu sürenin dışında kalabilir. Varsayılan kısa liste sınırı 32 adettir.

## Serinleme merkezi yerleşimi (P1)

- Reverse Dijkstra, ayrı yaya snap'leriyle her uygun adayın eşik içindeki düğüm kümesini oluşturur. Gerçek şehir için planlanan başlangıç eşiği 15 dakika, sentetik testte 5 dakikadır.
- Existing merkezler başlangıç kapsamına ücretsiz dahil edilir. Seçilen `cooling_candidate` tesislerin senaryoda kullanılabilir olacağı varsayılır. Aynı düğüm veya hücre birden çok merkezin kapsamına girse de nüfus bir kez sayılır. Ağ bağlantısı veya maliyeti bilinmeyen adaylar ortak havuzdan çıkarılır.
- Amaç, yalnız yeni kapsanan öncelik ağırlıklı nüfus/maliyet oranıdır. `weighted_pop = pop_est × weight`. Ağırlıklar negatif olamaz ve boyutsuzdur. Ağırlıksız sonuç tahmini kişi, ağırlıklı sonuç öncelik birimi cinsindendir. Ağırlığı bilinmeyen hücrelerin kişi tahmini korunur. Ağırlıklı payda yalnız ağırlığı bilinen core nüfusu, eşlenmemiş olanlar dahil, kapsar. Sıfır paydada oran null olur.
- Kapasite modeli `uncapacitated`. Tesis açma uygunluğu, operasyonel kapasite ve gerçek hizmet ataması modellenmemiştir. Isı `before` ve `disrupted` mevcut merkezlerin aynı yaya ağı ve senaryo ağırlıklarıyla erişimini gösterir. `after` varsayımsal yeni merkezleri de kapsar.
- Kısa liste ilk marjinal ağırlıklı kazanım/maliyet sırasıyla oluşturulur. Greedy, Random, Cheapest ve uygun boyutta Exhaustive aynı adayları kullanır. Kapsam kümelerinin hazırlanması arama süresi limitinden ayrı yürütülür.

## Duyarlılık ve benchmark

- Duyarlılık tek seferde bir faktörü değiştirir. Eşik 15/30/60 dakika, bütçe 1/3/5, düşük etki 1,5× süre, orta etki 3× süre ve yüksek etki kapanmadır. Bu kurallar varsayımsaldır. Kapalı segment oluşmayan varyantlarda restorasyon adayı bulunmaz.
- Nüfus tüm hücrelerde ayrı deneylerde 0,8 ve 1,2 ile çarpılır. ±%20 değişim varsayımsaldır. Resmî hata payı değildir. Sonuç aralıkları tamamlanan koşulardan hesaplanır.
- Equity proxy bölge içi erişebilen tahmini nüfusun toplam core nüfusa oranıdır. Minimum ve maksimum-minimum farkı hesaplanır. Demo bölgesi ayrımı batı/doğu temsili gruplarından oluşur. Bölge ataması bilinmeyen nüfus ayrı raporlanır. İki pozitif nüfuslu bölgeden azsa fark null olur. Kullanılan ifade “erişim açısından dezavantajlı bölge”dir.
- Benchmark, seed'li yönlü zincir ve seyrek paralel kenarlardan oluşan sentetik flood grafıdır. Her boyut ve yöntem ayrı süreç, aynı fingerprint ve ortak maliyet/aday havuzu ile ölçülür. Arama limiti 8 s, süreç limiti 30 s. `runtime_s` hazırlık ve süreç başlangıcı dahil duvar süresi, `search_runtime_s` arama süresidir. `iterations` tamamlanmış amaç çağrılarıdır (cache hit dahil). Windows RAM ölçümü süreç tepe çalışma kümesidir. CPU tek çekirdek eşdeğeridir. Ölçüm donanıma ve topolojiye bağlıdır. 50k düğüm, 50k eşzamanlı kullanıcı kanıtı değildir.

## Kişi 2 sonuç entegrasyonu

```python
from resilience.ui.results import build_results_view, render_results

view = build_results_view(plan_result)  # Ham KPI, aşama/kıyas tablosu ve grafik verileri
render_results(plan_result, st=st)      # Streamlit uygulaması veya container
```

`render_results` PlanResult şemasını ve nüfus/bütçe değişmezlerini doğrular. KPI kartlarında senaryo ve kaynak türleri gösterilir. Nullable alanlar ve eksik Random ortalamaları “—” olur. Kısmi veya atlanan yöntemler kıyas tablosunda durumlarıyla kalır. Sayısal ham değerler grafik ve tablolar için korunur. Veri hatasında render uyarı verir.

Çıktı dili “senaryoda ek erişim kazanan tahmini nüfus”tur. Kullanım alanı planlama ve karar desteğidir. Gıda, gerçek kapasite/talep ve sağlık sonucu doğrulaması gelecekteki veri çalışmasına bağlıdır.
