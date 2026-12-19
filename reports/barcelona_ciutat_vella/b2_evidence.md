# B2 — Coğrafi veri entegrasyonu

**Entegrasyon MET, veri hazırlığı DEGRADED.** B1'in 155 belediye kaynaklı OBSERVED kayıtları mevcut Ciutat Vella v2 şehir paketinin resmî tesis varyantına aktarıldı. Kaynaklar, tarih ve lisans B1 manifestinden taşındı. 2026 belediye tesisi/OSM ve 2025 WorldPop aynı analiz kapsamındadır. Tarihsel olay günü açıklığı belirlenmedi; kapasite null, erişim modeli `uncapacitated`.

## Teslim ve kullanım

- `data/processed/barcelona_ciutat_vella_b2/` — `load_city` ile doğrudan açılabilen v2 şehir paketi, 155 kayıtlı mevcut tesis ve 97 ortak müdahale adayı. Bu klasör repo kuralı gereği gitignored.
- [b2_facilities.geojson](b2_facilities.geojson) — EPSG:4326, toplam 325 tesis kaydı, üç rol açık etiketlidir. `official` resmî ağ, `osm_proxy` mevcut proxy ve `candidate` varsayımsal müdahale adayıdır. Karşılaştırma katmanı tek başına aktif senaryo tesis listesi olarak kullanılmamalıdır.
- [b2_qc.json](b2_qc.json) — snap kayıtları, eksik saat kimlikleri, koordinat çatışmaları, ortak konum grupları, nüfus ve dosya hash'leri.
- [b2_data_manifest.json](b2_data_manifest.json) — v2 manifest, B1 kaynak URL/tarih/lisans/CRS/hash ve mevcut altyapı kaynakları.

```powershell
python scripts/integrate_barcelona_b2.py
```

```python
from resilience.sources.city import load_city
official_city = load_city('data/processed/barcelona_ciutat_vella_b2')
proxy_city = load_city('configs/barcelona_ciutat_vella.yaml')
```

Her iki paket aynı `city_id`, çekirdek, yönlü yaya ağı, nüfus, 1500 m tampon ve 97 aday havuzuyla çalışır. B2 paketinde `cooling_existing` yalnız resmî kayıtları içerir. OSM proxy paketi ve önceki B-3 senaryo/web çıktılarına dokunulmadı. `facility_role` ve saatler ham tesis katmanında opsiyonel metadata olarak saklanır, v2 `Facility` temel alanları değişmez. B3 tarih/saat kullanılabilirliğini kaynak takviminden açıkça seçebilir; bütün kayıtları erişime açık sayan analiz bir senaryo varsayımıdır.

## Coğrafi ve veri kontrolü

| Ölçüt | Sonuç |
|---|---:|
| Resmî mevcut tesis kaydı | 155 |
| Çekirdek / tampon resmî kayıt | 53 / 102 |
| Kapalı / açık / karma / bilinmeyen | 123 / 30 / 1 / 1 |
| Yayımlanmış saat / bilinmeyen saat | 132 / 23 |
| OSM mevcut proxy / müdahale adayı | 73 / 97 |
| Resmî yaya eşlenen / eşlenemeyen | 155 / 0 |
| En uzak resmî snap | 67,31 m |
| Geçersiz B1 girdi kaydı | 0 |
| B1 koordinat çatışması, karantinada | 4 |
| Yaya ağı düğüm / yönlü kenar | 20.871 / 63.684 |
| Çekirdek nüfus (MODEL_ESTIMATE) | 83.998,43 kişi |
| Yaya eşlenen / eşlenemeyen çekirdek nüfus | 83.998,43 / 0 kişi |
| Çekirdek nüfus hücresi | 648 |

Nüfus ve graf dosyaları byte düzeyinde aynı SHA-256 ile kopyalanıp yeniden yüklenmiştir. Çekirdek poligonun config ile geometrik eşitliği, nüfus hücresi üyeliği, tesis konumlarının tampon içinde kalması, resmî tesislerin EPSG:25831'de çekirdeğe en çok 1500 m uzaklığı ve v2 graf referansları kontrol edildi. Çekirdek dışı raster pencere nüfusu 1.070.461,53 kişi, çekirdek KPI'sına dahil edilmedi.

Yedi kayıt üç aynı-koordinat grubuna aittir. Bunlar farklı alt tesis kimlikleri olarak kaynakta bulunduğu için kayıp olmadan saklandı, `co_located_facility_ids` ile işaretlendi. Aynı yaya düğümü ek kapsama sağlamaz ve bu kayıtlar fiziksel kapasite toplamına dönüştürülmez. Dört müdahale adayı mevcut resmî tesisle aynı yaya düğümündedir; aynı aday havuzunu korumak için `shares_official_walk_node` etiketiyle tutuldu.

ACRA (1.094,91 m), Consum Compte Borrell (1.752,96 m), Fnac Rambles (1.324,13 m) ve Foodcoop BCN (306,71 m) B1 koordinat uyuşmazlıkları nedeniyle [karantinada](b1_coordinate_conflicts.geojson) kalır, B2'ye dahil edilmedi. 23 açıkça `schedule_status=unknown` kayıt ve 1 bilinmeyen alan türü kaynakta olduğu gibi saklandı. Erişim engelleri, uyarılar ve fiyat satırları B1'den taşındı.

## Sıradaki

- `python scripts/integrate_barcelona_b2.py` → 155 resmî, 97 aday, 73 karşılaştırma proxy'si, 0 unmapped resmî tesis.
- `python -m pytest -q --basetemp .pytest-tmp/b2-check -o addopts=''` → **506 passed in 113.18s**, çıkış 0. İki yeni B2 entegrasyon testi gerçek tesis katmanını ve normal v2 paket yükleyicisini doğruladı.
- B2 manifest, aktif tesis dosyası, karşılaştırma katmanı ve mevcut OSM proxy dosyalarının SHA-256 değerleri yeniden hesaplandı ve QC ile eşleşti. `git diff --check` başarılı.

B3 için resmî tesisler ve OSM proxy karşılaştırması aynı ağ ve aday havuzuyla yapılabilir. Tarih/saat filtresi, kapalı/açık alan senaryoları ile gerçek açıklık kısıtlarının ayrıca tanımlanması gerekir. B2 erişim optimizasyonu veya web yayını üretmedi.
