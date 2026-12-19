# Kişi 3 — Doğrulama ve deney kanıtı

**19 Aralık 2026 · Resilience Atlas · sözleşme v2**

## Tekrarlanabilir kanıtlar

- Unit ve entegrasyon testleri `tests/test_access.py`, `tests/test_optimize_flood.py`, `tests/test_optimize.py`, `tests/test_evaluate.py`, `tests/test_optimize_benchmark.py`, `tests/test_optimize_heat.py` ve `tests/test_evaluate_results.py` içinde bulunur.
- K3-7 yerel doğrulamasında tüm pytest paketi **117 passed**, 0 başarısız. Sonuç helper'ının dokuz testi arasında Streamlit 1.68.0 AppTest ile P0 ve P1 fixture'larının gerçek render çalıştırmaları da vardır. Kişi 2'nin `app.py` entegrasyonu henüz bu çalışma alanında bulunmuyor.
- Yerel demo [demo_results.json](demo_results.json), ölçülmüş benchmark [benchmark.csv](benchmark.csv) dosyalarındadır. Her iki çalışma sentetik girdiler içerir.
- Fixture'dan çalışan P0/P1 planlayıcı, şema ve sonuç helper testleri algoritma teslimini doğrular. Gerçek València erişim, nüfus, sel ve serinleme merkezi girdileriyle entegrasyon yapılmadı. Gerçek veri kriteri `NOT MET`.

Komutlar proje kökünde Windows sanal ortamıyla çalıştırıldı.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m resilience.cli run --city configs/valencia_south.yaml --hazard flood --budget 5 --seed 42
.\.venv\Scripts\python.exe scripts/run_benchmark.py --sizes 50 500 5000 50000 --seed 42
```

## Sel restorasyonu — SYNTHETIC tiny_city

T=300 saniye, bütçe=1, seed=42. Toplam nüfus 360, eşlenmiş 350 ve eşlenmemiş 10. Afet öncesi erişebilen 250, sel sonrası 170, BC restorasyonu sonrası 250.

| Yöntem | Ek erişim kazanan tahmini nüfus | Maliyet / aday |
|---|---:|---|
| Greedy | 80 | 1 / BC |
| Random 10 seed ortalaması | 24 (0–80) | Aynı bütçe ve aday havuzu |
| Cheapest | 80 | 1 / BC |
| Exhaustive | 80 | 1 / BC |

Greedy kazancı 80 kişi tahmini, artış 22,22 yüzde puan ve göreli %47,06. Küçük örnekte Exhaustive ile kazanç farkı sıfırdır. İki kenarlı bağımsız sinerji testinde Greedy sıfır, Exhaustive 100 ek erişim sağladı. `test_two_segment_synergy_documents_greedy_limit_and_exact_gap` bu sınırlılığı ölçer.

CLI demo bütçesi ayrıca 5 birim, seçili Greedy BC'nin maliyeti 1, kazanım 80. Bu kayıt, yukarıdaki bütçe 1 karşılaştırmasından farklı bir bütçedir.

## Serinleme yerleşimi — SYNTHETIC tiny_city

T=300 saniye, bütçe=1, seed=42. Her hücrenin temsili ağırlığı 1,5. Mevcut merkez yoktur.

| Aday | Kapsanan hücreler | Tahmini kişi | Öncelik birimi |
|---|---|---:|---:|
| K1 | a, b, c, d, e | 330 | 495 |
| K2 | b, c, d, e | 230 | 345 |

Greedy, Cheapest ve Exhaustive K1'i seçer. Random 10 seed ortalaması 280 tahmini kişi ve 420 öncelik birimidir. Kapsama birleşimi, her iki aday seçilse de K1'in 330 kişi kapsamını aşmaz. Ağırlıklı coverage 495/540, ağırlıksız core coverage 330/360. Kapasite modeli `uncapacitated`.

## Duyarlılık ve equity

CLI demo (bütçe 5, 300 s referans) içindeki 11 ayrı çalışma tamamlandı. Raporlanan aralıkların birimi ek erişim kazanan tahmini nüfustur.

| Faktör | Değerler | Kazanç aralığı |
|---|---|---:|
| Erişim eşiği (dk) | 15 / 30 / 60 | 180–180 |
| Bütçe | 1 / 3 / 5 | 80–80 |
| Etki | düşük / orta / yüksek | 0–80 |
| Nüfus | 0,8× / 1,2× | 64–96 |

Batı/doğu sentetik bölge gruplarında minimum coverage sel sonrası %0, restorasyon sonrası %42,11. Max-min farkı 100'den 57,89 yüzde puana iner. ±%20 nüfus değişimi varsayımsaldır. Resmî hata payı değildir.

## Ölçülmüş P0 benchmark

`213e0be` aşamasının CSV'si seed=42, bütçe=5, eşik=1800 s ile üretildi. Windows 11, Intel64 Family 6 Model 165 Stepping 2, 6 fiziksel/12 mantıksal çekirdek, 16.220 MiB sistem RAM'i, Python 3.12.4, NetworkX 3.7, psutil 7.2.2. 14 çalışma: 13 başarılı, 1 kooperatif zaman aşımı. Yalnız flood optimizasyonu ölçüldü. Her boyutta yöntemler aynı sentetik girdi SHA-256 değerini kullandı.

| Düğüm | Aday | Greedy arama (sn) | Random arama (sn) | Cheapest arama (sn) | Exhaustive arama (sn) |
|---:|---:|---:|---:|---:|---:|
| 50 | 6 | 0,008 | 0,006 | 0,001 | 0,018 |
| 500 | 10 | 0,136 | 0,064 | 0,006 | 0,322 |
| 5.000 | 16 | 3,531 | 0,750 | 0,079 | atlandı |
| 50.000 | 16 | 8,542 (timeout) | 7,445 | 0,884 | atlandı |

50.000 düğüm için ölçülen tam süreç süreleri Greedy 11,443 s, Random 10,339 s ve Cheapest 3,831 s. Tepe RAM sırasıyla 359,5 / 359,4 / 359,4 MiB. Greedy 9 tamamlanmış amaç çağrısında zaman aşımına ulaştı. CPU, tekrar sayısı, cache, durum ve donanımın tüm satırları CSV'dedir. 50k düğüm, 50k eşzamanlı kullanıcı kanıtı değildir.

## Kaynaklar ve doğrulama sınırları

- Proje pilotunda öngörülen kaynaklar [WorldPop Spain 2025](https://hub.worldpop.org/geodata/summary?id=75487), [OpenStreetMap](https://www.openstreetmap.org/copyright), [CEMS EMSR773](https://mapping.emergency.copernicus.eu/activations/EMSR773/), [Generalitat Valenciana iklim alanları kataloğu](https://dadesobertes.gva.es/dataset/catalogo-de-espacios-climaticos-de-la-comunitat-valenciana) ve [Open-Meteo](https://open-meteo.com/en/docs) olarak proje rehberinde kayıtlıdır (`docs/archive/AGENTS_v1_paralel.md`). Kişi 3 bu kaynakların ham dosyalarını indirmemiştir. Gerçek paket doğrulaması veri ve iklim adapter'ı entegrasyonuna bağlıdır.
- Weiss vd. (2020), sağlık tesislerine tahmini seyahat süresini haritalayan araştırmaların model ve veri kapsamı sınırlamalarını ele alır. Lokasyona erişim göstergesinin hizmet alımıyla özdeşleştirilmemesi bu proje için de yöntemsel önem taşır. [Nature Medicine](https://www.nature.com/articles/s41591-020-1059-1)
- Kar vd. (2025), serinleme merkezi yerleşiminde mekânsal erişim ve kapsama değerlendirmesi için mevcut bir yaklaşım sunar. Bu prototip, sabit bütçe ve yönlü yol/yaya ağı altında aday müdahaleleri kıyaslayan yerel uygulama deneyidir. [GIScience & Remote Sensing](https://doi.org/10.1080/15481603.2025.2500770)
- Gıda fizibilitesi ve erişim engelleri [food_feasibility.md](food_feasibility.md) içinde değerlendirilmiştir. P2 için eğitim veya gıda ihtiyacı tahmini yapılmadı.
- Manisa'ya ait saha gözlemi ve kurum verisi bu çalışma alanında bulunmuyor. Yerel CampusHack gerekçesi ekip tarafından gerçekten gözlemlenen sorunla belgelenmelidir.
- Projenin hedef bağlantıları [SDG 11](https://sdgs.un.org/goals/goal11) ve [SDG 13](https://sdgs.un.org/goals/goal13), destekleyici olarak [SDG 3](https://sdgs.un.org/goals/goal3) ve [SDG 10](https://sdgs.un.org/goals/goal10) şeklindedir. Sentetik ölçümler gerçek SDG etkisi veya önlenen ölüm sayılarını doğrulamaz.
