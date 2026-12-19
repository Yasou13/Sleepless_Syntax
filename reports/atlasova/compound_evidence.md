# Atlasova (SYNTHETIC) — Bileşik Afet (Compound Hazard) Stres Testi Kanıt Raporu

**Tür:** `SYNTHETIC` · `SCENARIO` (gerçek şehir adı taşımaz; gerçek olay tahmini veya kurtarılan kişi sayısı değildir).

> **Kapsam ve veri dürüstlüğü:** Bu modül yalnızca tüm tesis kapasiteleri ve senaryo kuralları açıkça tanımlı olan sentetik referans şehir **Atlasova** üzerinde çalışır. Gerçek şehirlerin (`Barcelona`, `València`, `İstanbul`, `Manisa`, `Cape Town`) verilerine, ortak v2 karar motoruna ve ortak `web/public/data/index.json` dosyasına dokunulmaz.

---

## 1. Yöntem ve Girdi Kaynakları

- **Şehir modeli:** `resilience/atlasova.py` (`build_atlasova`, seed=101, 20×20 sentetik ızgara, core toplam tahmini nüfus `33.452`, ağa bağlanan `33.422`, unmapped `30`).
- **Ortak hesap çekirdeği:** `resilience/hazards/compound_hazard.py` — ortak v2 `calculate_access` ve `facility_utilization` fonksiyonlarını orijinal grafı değiştirmeden (kopya üzerinde) çağırır; her adımda `karşılanan + aşım = erişebilen` ve `erişebilen + ağ dışı + unmapped = toplam core nüfus` kütle korunumunu doğrular.
- **Eşik ve bütçe:** `10 dk` (`600 sn`), varsayılan bütçe `4` birim.
- **Üretici ve çıktı:** `scripts/run_atlasova_compound.py` → `web/public/data/atlasova/compound_hazard.json` (~29 KB, `< 5 MB`, `kind: "SYNTHETIC"`, `source_kinds: ["SCENARIO", "SYNTHETIC"]`).

---

## 2. Tekil Afet vs Bileşik Afet Sonuç Özeti (10 dk Eşik · %100 Tanımlı Kapasite)

| Bileşik senaryo | Tekil afet erişimi (kişi) | Bileşik erişim (kişi) | Ek erişim kaybı (compound penalty) | Tekil → Bileşik karşılanan (kişi) | Bileşik kapasite aşımı (kişi) | Ek toplam karşılanmayan (compound penalty) |
|---|---:|---:|---:|---:|---:|---:|
| **Deprem (M6,9 moloz · 20 tekrar) + Aşırı Sıcak** *(serinleme, yaya)* | 8.104 | 4.160 *(2.705–6.826)* | **−3.944** | 3.800 → 3.082 | 1.078 | **+718** |
| **Sel (A1 Çok kötü) + Aşırı Sıcak** *(serinleme, yaya; 2 taşkın içi tesis devre dışı)* | 8.104 | 4.456 | **−3.648** | 3.800 → 2.600 | 1.856 | **+1.200** |
| **Sel (A1 Çok kötü) + Hastane Kapasite Aşımı** *(sürüş; `ATL-H003` devre dışı)* | 15.004 *(kapasitesiz)* | 15.004 | 0 *(ağ aynı)* | 15.004 → 9.000 | **6.004** | **+6.004** *(vs kapasitesiz)* / **+2.500** *(vs afet öncesi)* |

### Öne Çıkan Planlama Bulguları (SYNTHETIC · SCENARIO)
1. **Deprem + Aşırı Sıcak:** Eski Merkez'deki dar sokak moloz kapanmaları yaya ağını kestiği için tekil sıcak hava planında (bütçe 4) serinleme merkezine ulaşabilen tahmini `8.104` kişinin ortalama **`3.944`'ü** (20 tekrar ortalaması; aralık `2.705–6.826`) erişimini kaybeder; tanımlı kapasite altında karşılanan nüfus `3.800`'den ortalama `3.082`'ye düşer.
2. **Sel + Aşırı Sıcak:** Taşkın poligonu içindeki iki serinleme merkezi (`ATL-C004` Nehir Ovası Kuzey Okulu, `ATL-C006` Nehir Ovası Güney Merkezi) senaryo varsayımıyla devre dışı kaldığında aktif serinleme kapasitesi `3.800 → 2.600` kişiye iner (`−1.200` kişi ek karşılanan kaybı). Yalnız yol kesintisi duyarlılığında (tesisler açık kalırsa) erişim `8.104 → 7.672` (`−432` kişi) olarak ölçülür.
3. **Sel + Hastane Kapasite Aşımı (Onarım Sonrası Darboğaz):** `ATL-H003` (Nehir Ovası Sağlık Tesisi, kapasite `2.500`) devre dışıyken aktif hastane kapasitesi `11.500 → 9.000` kişiye düşer; erişebilen `15.004` kişide `6.004` kişi aşım oluşur. Bütçe 4 sel onarım planıyla (`ATL-S001`, `ATL-S002`) köprüler açıldığında ağ erişimi `+10.039` kişi (`15.004 → 25.043`) artsa da batıdaki iki hastane zaten dolu olduğundan kapasite aşımı `6.004 → 16.043` (`+10.039` kişi) sıçrar.

---

## 3. Sınırlamalar ve Arayüz İzolasyonu

- Tüm sayılar Atlasova sentetik şehir modelinden üretilmiş **senaryo altında tahmindir**; gerçek şehir verisi değildir.
- Taşkın içi tesis devre dışı kuralları yapısal hasar modeli değil, açık senaryo varsayımıdır.
- En yakın tesis ataması (nearest-facility) kullanılır; taşan talebin ikinci en yakın tesise yönlendirilmesi modellenmemiştir.
- Web arayüzü (`web/atlasova_compound.js`) yalnızca `city.compound_hazard` alanını taşıyan Atlasova'da (`#genel` ve `#eylem`) görünür; dosya yoksa veya başka şehirdeysen hiç render edilmez.
