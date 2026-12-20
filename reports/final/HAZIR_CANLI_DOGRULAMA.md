# Hazır ve canlı ağ planlarının doğrulanması

İnceleme tabanı `3ceb948` (PR #29). Manisa, İstanbul ve València yerel şehir paketleriyle sınandı.

## D03 · Şehir değişimi ve başarısız istek

Chromium'da Manisa → İstanbul ve İstanbul → Manisa geçişleri sınandı. Tarayıcı gerçekten sunucuya istek gönderdi ve HTTP 200 yanıtı alındı. Yanıt, kullanıcı diğer şehre geçene kadar tarayıcıda bekletildi. Yanıt serbest bırakıldıktan sonra etkin şehir, erişim kazanımı ve müdahale sırası yeni şehirde kaldı.

Manisa ve İstanbul'da ayrıca kontrollü bir HTTP 500 üretildi. Ekran hatayı gösterdi ve şehirdeki hazır planın kazanımını ve adaylarını korudu. Dört kontrol geçti, JavaScript istisnası kaydedilmedi.

## E01 · Kapsam ve yöntem

- Manisa ve İstanbul'un hazır deprem planı, yapı katmanı ve müdahale tarifeleriyle birden çok deprem gerçekleşmesini değerlendirir. Standart canlı istek artık aynı gerçekleşme sayısı, tohum, yapı katmanı ve maliyetlerle hesaplanır. Koridor, tesis veya stres girdisi değiştirildiğinde canlı sonuç eşik modeli olarak etiketlenir ve farklı yöntem kimliği taşır.
- València'nın hazır sel planı, WorldPop 2025 hücrelerini CEMS AOI03 sınırındaki örtüşmeye göre ağırlıklandırır ve resmî kamu hastanelerini kullanır. Canlı sel hesabı aynı kapsamı kullanır. Gerekli kaynak yoksa açıklamalı HTTP 409 döner.
- Doğrulama normal, afet sonrası ve plan sonrası erişimi 0,5 kişi toleransla karşılaştırır. Harcama, müdahale sırası ve tamamlanma durumu ayrıca karşılaştırılır. Doğrulanan satırlar canlı planın yöntem, veri, tohum, eşik, bütçe ve aday maliyeti ve sıralı müdahale kimliğini alır.

### Sonuçlar

| Şehir | Hazır ve canlı plan sayısı | Eşleşen |
|---|---:|---:|
| Manisa | 15 | 15 |
| İstanbul | 15 | 15 |
| València | 60 | 60 |
| **Toplam** | **90** | **90** |

Bu satırlarda hazır planların sayıları ve önerileri korundu. Her satıra doğrulanan kimlik eklendi. València'nın yüksek etki, 30 dakika, 10 birim satırı ayrıca HTTP üzerinden sınandı. Canlı hesapta plan sonrası tahmini erişim 310.766,6 kişi ve harcama 10 birim oldu.

València'da standart arama süre sınırına ulaşırsa sonuç eksik olarak işaretlenir. Arama sınırı nedeniyle müdahale sırası değişen bir koşuya hazır sonuç kimliği verilmez.

### Yeniden çalıştırma

Yerel paketler ve València WorldPop rasterı kurulu kopyada şu komutları çalıştırın. `--check` veriyi yazmadan doğrular.

```sh
python scripts/annotate_plan_identity.py --city manisa_center --check
python scripts/annotate_plan_identity.py --city istanbul_kadikoy_uskudar --check
python scripts/annotate_plan_identity.py --city valencia_south --check
```
