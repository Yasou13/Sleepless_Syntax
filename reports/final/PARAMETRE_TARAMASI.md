# Parametre taraması (E09)

Atlasova sel, bütçe 4 birim, eşik 10 dk, canlı motor. Üç etken × üç düzey = 27 koşu. Sentetik eğitim şehri; sayılar senaryoda erişen tahmini nüfustur, kurtarılan kişi değildir.

| Etken | Düşük | Merkezi | Yüksek |
|---|---|---|---|
| Yol hızı (yavaş yol stres çarpanı) | 1,0× | 1,5× | 2,0× |
| Kapanma (sel vakası) | A1 çok iyi | A1 orta | A1 çok kötü |
| Tesis çalışırlığı (kapalı hastane) | hiçbiri | vakanın kendi listesi | vaka listesi + ATL-H003 |

## Aday seçilme sıklığı

| Aday | Seçildiği koşu | Oran |
|---|---:|---:|
| `ATL-S001` | 18/27 | %67 |
| `ATL-S002` | 18/27 | %67 |

Hiç onarım seçilmeyen koşu: 9/27.

## Sonuç dağılımı (ek erişim, kişi)

En düşük 0 · medyan 10.039 · en yüksek 10.039.

## Okuma

Onarım seçilen her koşuda aynı küme seçildi: ATL-S001, ATL-S002. Kalan açığı olan koşuların tamamında en az bir hastane kapalı: evet.

## En kötü kalan açık

8.379 kişi plan sonrası da eşik dışında (başlangıç 33.422, plan sonrası 25.043). Koşul: yol hızı düşük, kapanma yüksek, tesis merkezi; seçilen adımlar ATL-S001, ATL-S002.

## Bütün koşular

| Yol hızı | Kapanma | Tesis | Seçilen | Ek erişim | Kalan açık |
|---|---|---|---|---:|---:|
| düşük | düşük | düşük | — | 0 | 0 |
| düşük | düşük | merkezi | — | 0 | 0 |
| düşük | düşük | yüksek | — | 0 | 0 |
| düşük | merkezi | düşük | ATL-S001, ATL-S002 | 10.039 | 0 |
| düşük | merkezi | merkezi | ATL-S001, ATL-S002 | 10.039 | 0 |
| düşük | merkezi | yüksek | ATL-S001, ATL-S002 | 10.039 | 183 |
| düşük | yüksek | düşük | ATL-S001, ATL-S002 | 10.039 | 0 |
| düşük | yüksek | merkezi | ATL-S001, ATL-S002 | 10.039 | 8.379 |
| düşük | yüksek | yüksek | ATL-S001, ATL-S002 | 10.039 | 8.379 |
| merkezi | düşük | düşük | — | 0 | 0 |
| merkezi | düşük | merkezi | — | 0 | 0 |
| merkezi | düşük | yüksek | — | 0 | 56 |
| merkezi | merkezi | düşük | ATL-S001, ATL-S002 | 10.039 | 0 |
| merkezi | merkezi | merkezi | ATL-S001, ATL-S002 | 10.039 | 0 |
| merkezi | merkezi | yüksek | ATL-S001, ATL-S002 | 10.039 | 183 |
| merkezi | yüksek | düşük | ATL-S001, ATL-S002 | 10.039 | 0 |
| merkezi | yüksek | merkezi | ATL-S001, ATL-S002 | 10.039 | 8.379 |
| merkezi | yüksek | yüksek | ATL-S001, ATL-S002 | 10.039 | 8.379 |
| yüksek | düşük | düşük | — | 0 | 0 |
| yüksek | düşük | merkezi | — | 0 | 0 |
| yüksek | düşük | yüksek | — | 0 | 56 |
| yüksek | merkezi | düşük | ATL-S001, ATL-S002 | 10.039 | 0 |
| yüksek | merkezi | merkezi | ATL-S001, ATL-S002 | 10.039 | 0 |
| yüksek | merkezi | yüksek | ATL-S001, ATL-S002 | 10.039 | 8.379 |
| yüksek | yüksek | düşük | ATL-S001, ATL-S002 | 10.039 | 0 |
| yüksek | yüksek | merkezi | ATL-S001, ATL-S002 | 10.039 | 8.379 |
| yüksek | yüksek | yüksek | ATL-S001, ATL-S002 | 10.039 | 8.379 |

Gerçek şehirler (València, İstanbul, Manisa) ağ paketi gerektirir; paket kurulunca aynı betik o şehirlerle koşturulmalı.
