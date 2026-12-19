# Atlasova (SYNTHETIC) — Tanımlı Kapasite ve Yığılma Analizi

**Tür:** `SYNTHETIC` (gerçek şehir adı taşımaz; tüm kapasite değerleri Atlasova sentetik şehir modelinde açıkça tanımlıdır).

> **Veri dürüstlüğü ilkesi:** Gerçek şehirlerde (ör. Barcelona · Ciutat Vella) tesis kapasiteleri bilinmediği için kapasite uydurulmaz ve analiz `uncapacitated` olarak kalır. Kapasite ve yığılma (bottleneck/overflow) analizi yalnızca tüm tesis kapasitelerinin tanımlı olduğu sentetik referans şehir **Atlasova** üzerinde gösterilir.

---

## 1. Tanımlı Sentetik Kapasite Envanteri (`resilience/atlasova.py`)

- **Hastaneler (sürüş ağı):** Atlasova Merkez Hastanesi `4.000`, Yeni Yaka Bölge Hastanesi `5.000`, Nehir Ovası Sağlık Tesisi `2.500` kişi (toplam `11.500`).
- **Mevcut serinleme merkezleri (yaya ağı):** Yeni Yaka Parkı Serinleme Merkezi `800`, Kuzey Sırtı Kültür Evi `600` kişi (toplam `1.400`). Aday serinleme merkezleri: maliyet birimi başına `600` kişi (`1` birim = `600`, `2` birim = `1.200`).
- **Mevcut su dağıtım noktası (yaya ağı):** Eski Merkez Çeşme İstasyonu `1.200` kişi. Aday su noktaları: maliyet birimi başına `800` kişi (`1` birim = `800`, `2` birim = `1.600`).

---

## 2. Sonuç Özeti (10 dk Eşik · Bütçe 4 · Tanımlı %100 Kapasite)

| Hizmet | Başlangıç kapasite → Plan kapasitesi | Başlangıç karşılanan / aşım (kişi) | Plan sonrası karşılanan / aşım (kişi) | Kapasite altında ek karşılanan (kişi) |
|---|---:|---:|---:|---:|
| **Sıcak hava · Serinleme** | 1.400 → 3.800 | 1.400 / 555 | 3.800 / 4.304 | **+2.400** |
| **Kuraklık · Su dağıtım** | 1.200 → 4.400 | 1.200 / 273 | 4.400 / 3.492 | **+3.200** |
| **Hastane ağı (başlangıç)** | 11.500 | 11.500 / 21.922 | — | — |

- Tüm ölçekler (`%50`, `%100`, `%150`, `Sınırsız`) ve tesis bazlı yük dağılımları `web/public/data/atlasova/capacity_analysis.json` içindedir.
- Web arayüzü: Yalnız Atlasova (`city.capacity_analysis` tanımlı şehir) `#sicak` ve `#kuraklik` sekmelerinde `web/atlasova_capacity.js` üzerinden dinamik olarak gösterilir; gerçek şehirlerde görünmez.
