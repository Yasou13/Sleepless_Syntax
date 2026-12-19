# Veri girişi rehberi

Her şehir için kullanıcı verisi `data/inputs/<city_id>/` klasörüne konur. Şablonlar:
`data/inputs/_templates/` (CSV başlıkları, boş GeoJSON/YAML). Dosya yoksa modül **DEGRADED** veya
**MISSING** olur; dosya geçersizse komut net hata verir. Kontrol:

```bash
python scripts/city_readiness.py --city configs/<city_id>.yaml
```

Genel kurallar: koordinatlar EPSG:4326 (lon, lat). Her satırda `source` alanı verinin kaynağını yazar.
Sentetik veri asla gerçek şehir klasörüne konmaz. "Doğrulanmalı" yazan kaynak adayları bu bulut
ortamından açılamadı (proxy 403); ilk kullanımda erişim ve lisans kontrol edilmelidir.

## Katman A — otomatik (her şehir)
`scripts/fetch_data.py` + `scripts/build_city.py` üretir; elle giriş gerekmez.

| Veri | Kaynak | Tür | Açtığı modül |
|---|---|---|---|
| Nüfus 100 m | WorldPop 2025 constrained (CC BY 4.0) | MODEL_ESTIMATE | hepsi |
| Yol ağı, hastane, aday tesisler | OpenStreetMap (OSMnx/Overpass, ODbL) | OBSERVED | hepsi |
| Günlük hava tahmini | Open-Meteo Forecast (CC BY 4.0) | FORECAST | sıcak hava |
| Aylık yağış (yedek) | Open-Meteo Historical/ERA5, otomatik aylık toplam | MODEL_ESTIMATE | kuraklık |

## Katman B/C — dosyalar

### İklim veri paketlerini edinme
Üç hazır açık veri grubunu bir seferde indirip manifestli çıktıları ve kaynak sayfası verisini üret:

```bash
python scripts/fetch_climate_bundles.py --start 2009-01-01 --end 2026-12-19 --with-timesfm
```

Install `pip install -e ".[geo]"` for the CHJ PDF parser. Install `timesfm[torch,xreg]` and run the TimesFM step in Linux/WSL; its current CUDA JAX extra does not resolve in this Windows environment.

Ham önbellek `data/raw/climate_packs/` altındadır (git dışı); statik sitede kullanılan kopyalar
`web/public/data/climate_packs/` altındadır. CHJ haftalık baraj bülteni, Valencia/Jucar ile Manisa/Gediz
noktalarında ERA5 yağış + FAO referans ET0 + 0–7 cm toprak nemi, iki noktadaki GloFAS model debisi ve
Barcelona El Raval X4 günlük maksimum sıcaklığı alınır. Manifest `logs/climate_packs_status.json` dosyasına
yazılır. Her veri katmanının `kind`, URL, tarih aralığı, birim, lisans, sha256 ve sınırlamaları pakette bulunur.

GloFAS koordinatı nehir kimliğini tek başına kanıtlamaz; pakette istenen ve servisin döndürdüğü hücre
koordinatları bulunur, nehir adı doğrulanana kadar debi yalnız `MODEL_ESTIMATE` tarama girdisidir. CHJ
bülteni havza genelindeki haftalık baraj fotoğrafıdır; Valencia şebekesine hizmet veren barajları veya
uzun vadeli doluluk serisini tek başına belirlemez. X4 eşikleri 34.3/36.3 °C senaryo test eşikleridir,
resmî uyarı seviyesi değildir. ERA5 aylık değişkenleri TimesFM'e eklenecek tarihsel kovaryatları sağlar;
Monthly ERA5 covariates are wired to the TimesFM 2.5 xreg handoff. Future rainfall/ET0 inputs are calendar-month climatology scenarios, not weather forecasts; a missing model runtime is recorded as MISSING, never as a successful forecast.

### `reservoirs.csv` — su planı
| Alan | Açıklama |
|---|---|
| `reservoir_id` | benzersiz kısa kod |
| `name` | baraj/kaynak adı |
| `lon`, `lat` | konum |
| `capacity_hm3` | aktif kapasite (hm³), > 0 |
| `serves_city` | `true`/`false`: şehre su veriyor mu |
| `source` | kaynak (kurum, URL, tarih) |

Örnek satır: `R1,Örnek Barajı,27.40,38.70,120.5,true,"DSİ ... (erişim tarihi)"`

### `reservoir_levels.csv` — su planı, TimesFM
| Alan | Açıklama |
|---|---|
| `date` | `YYYY-MM-DD` (haftalık veya aylık; aynı aydaki son değer kullanılır) |
| `reservoir_id` | `reservoirs.csv` ile aynı kod |
| `fill_pct` | doluluk % (0–100) **veya** boş bırakılır |
| `volume_hm3` | `fill_pct` boşsa hacim; % = hacim / kapasite |
| `source` | kaynak |

Bir ay ancak `serves_city=true` olan **her** barajın değeri varsa kullanılır (boşluk doldurulmaz).
En az ~5 yıl kesintisiz aylık seri önerilir (sınama için son 36 ay + bir mevsim gerekir).

Kaynak adayları (doğrulanmalı): Türkiye — DSİ bölge müdürlükleri, büyükşehir su idareleri (ör. İZSU
günlük baraj doluluk sayfası; Manisa için MASKİ, şehir suyunun önemli kısmı yeraltından olabilir, bu
durumda baraj modülü DEGRADED kalır). İspanya/València — MITECO Boletín Hidrológico, Confederación
Hidrográfica del Júcar (CHJ) embalse verileri.

### `rainfall_monthly.csv` (opsiyonel) — kuraklık
| Alan | Açıklama |
|---|---|
| `month` | `YYYY-MM` |
| `precip_mm` | aylık toplam yağış (mm), ≥ 0 |
| `source` | kaynak (ör. `CHIRPS v2.0 alan ortalaması`, `MGM istasyon 17186`) |

Yoksa `run_scenarios.py` şehir merkezi için Open-Meteo ERA5'i dener (MODEL_ESTIMATE, ~25 km hücre).
CHIRPS (Climate Hazards Center, UCSB) aylık 0.05° raster'ından şehir alanı ortalaması bu dosyaya
yazılabilir; bu repoda doğrudan CHIRPS indirme istemcisi yok. En az 10 yıl önerilir (SPI için her
takvim ayında ≥ 10 değer gerekir).

### `water_points.geojson` (opsiyonel) — su planı
Point özellikleri: `facility_id`, `type` (`water_point_candidate` | `water_point_existing`),
`availability` (`observed`/`assumed`/`unknown`), `cost_units` (aday için > 0; boşsa
`intervention_costs.csv` → `water_point`), `capacity` (bilinmiyorsa `null`), `name`, `source`.
Adaylar varsayımsaldır (okul bahçesi, spor tesisi, belediye binası, cami/kilise avlusu gibi kamuya açık
alanlar). Aday yoksa kuraklık göstergeleri çalışır, **plan hesaplanmaz** (DEGRADED).

### `hazard_flood.geojson` (opsiyonel) — sel
Polygon/MultiPolygon. Üst düzeyde `metadata.kind` zorunlu: `OBSERVED` (gözlenen olay) veya `SCENARIO`
(hipotetik). `metadata.source_id`, `metadata.valid_time` önerilir. Config'te olay ürünü (CEMS) yoksa sel
modülü bu poligonla **DEGRADED** çalışır. Kaynak adayları: belediye taşkın haritaları, AFAD, DSİ taşkın
tehlike haritaları, Copernicus EMS aktivasyonları.

### `earthquake_scenarios.yaml` (opsiyonel) — deprem
```yaml
scenarios:
  - id: sehir_m65_merkez
    magnitude: 6.5        # 3.0–9.5
    lon: 27.43
    lat: 38.61
    depth_km: 10
    source: "Gerekçe: AFAD kataloğundaki ... / Türkiye Deprem Tehlike Haritası"
```
Bu bir **"olursa" senaryosudur, tahmin değildir**. Seçim için referanslar: AFAD deprem kataloğu,
Türkiye Deprem Tehlike Haritası (AFAD), ESHM20 (EFEHR), USGS ComCat. Köprü/tünel etiketi (OSM
`bridge=*`, `tunnel=*`) yoksa modül DEGRADED olur (yalnız yol kırılganlığı).

### `intervention_costs.csv` (opsiyonel) — planlar
| `intervention_type` | `unit` | `cost_units` | Kullanım |
|---|---|---|---|
| `bridge` | adet | > 0 | deprem: köprü/tünel onarımı |
| `road_segment` | segment | > 0 | deprem: yol segmenti onarımı |
| `water_point` | adet | > 0 | maliyeti boş su noktası adayları |

Birim "senaryo birimi"dir (ör. 1 birim = 1 ekip-gün). Sel maliyeti config'teki `flood.reopen_cost`
kuralıyla (etkilenen km) hesaplanır. Kaynak adayları: belediye birim fiyatları, Çevre, Şehircilik ve
İklim Değişikliği Bakanlığı birim fiyat listeleri (doğrulanmalı). Yoksa config varsayılanları kullanılır.

### `official_facilities.geojson` (opsiyonel) — sıcak hava, sel, su
Point özellikleri: `facility_id`, `type` (`hospital` | `cooling_existing` | `cooling_candidate` |
`water_point_existing` | `water_point_candidate`), `name`, `availability` (observed|assumed|unknown),
`capacity` (kişi, opsiyonel), `cost_units` (aday için), `source`. Şehir config ile yüklendiğinde
(`load_city(configs/<city>.yaml)`) **her şehirde** otomatik olarak pakete eklenir ve ağa bağlanır; aynı
`facility_id` varsa resmî kayıt OSM kaydının yerine geçer. `capacity` verilirse plan sonuçlarında tesis
doluluğu (`utilization_ratio`) raporlanır; plan kapasiteyi kısıt olarak kullanmaz.

Barcelona Ciutat Vella için belgeli serinleme tesisleri akışı (`facilities.official_only: true`) kullanılır.
`data/inputs/barcelona_ciutat_vella/official_facilities.geojson` boş şablondur. Point (EPSG:4326),
benzersiz `facility_id`, `type`, `availability`, `accessibility` (kaynağın erişilebilirlik açıklaması),
`source` ve `source_date` (YYYY-MM-DD) zorunludur. Mevcut tesisin türü `cooling_existing` ve
availability değeri `observed`; belgeli senaryo adayının türü `cooling_candidate`, availability değeri
`assumed` ve pozitif `cost_units` zorunludur. Kapasite bilinmiyorsa null, `active_season`, `days` ve
`hours` bilinmiyorsa null bırakılır. Doğrulama, satır bazında kaynak ve çalışma saatleri ile yaya snap
durumu `reports/<city>/data_status.json` içinde raporlanır. Değişikliklerden sonra build yeniden çalıştırılır.
AOI dışında ancak tampon içinde kalan tesisler alınabilir. Resmî kaynak veya onaylı AOI yoksa MISSING.
Tampon nüfusu KPI'lara girmez.

### `urban_heat_grid.geojson` (opsiyonel) — sıcak hava ağırlığı, ısı adası ve ağaçlandırma
Poligon (veya `cell_id` ile talep hücresine eşleşen) özellikleri: `cell_id` (opsiyonel), `lst_c`
(yer yüzeyi sıcaklığı, °C), `ndvi` (−1…1), `impervious_pct` (0–100), `elderly_pct` (0–100).
Öncelik skoru S = wH·H + wG·G + wV·V (H: sıcaklık aşımı, G: yeşil açığı, V: yaşlı oranı/yoğunluk;
katsayılar config `uhi:` altında `w_heat`, `w_green`, `w_vuln`, `beta_elderly`). Skor °C tahmini değildir. Kaynak önerisi: Landsat 8/9 LST ve
Sentinel‑2 NDVI (ör. Copernicus / USGS EarthExplorer), TÜİK adrese dayalı yaş dağılımı. Yoksa ısı modülü
DEGRADED (üniform ağırlık), ağaçlandırma MISSING olur.

U-1 grid formatı (`metadata.format: urban_heat_grid_u1`) bağımsız inceleme katmanıdır. Yerel hazırlanmış
`data/raw/<city>/lst_c.tif` (°C) ve `ndvi.tif` (−1…1) ile isteğe bağlı kişi/piksel nüfus rasterı
`python scripts/build_urban_heat_grid.py --city configs/<city>.yaml` komutuyla işlenir. Girdiler yoksa
`reports/<city>/urban_heat_grid_status.json` içinde MISSING ve beklenen yollar belirtilir. Konfigürasyondaki
`urban_heat_grid` altında `cell_size_m` (100), `min_valid_fraction` (0,7), `weights`
(`w_lst`, `w_ndvi`, `w_pop`), `weights_assumed`, raster dosya adları ve `metadata`
(sahne tarihi `scene_date`, `sensor`, `resolution`, `cloud_fraction`, `limitations`) bulunur.
Girdi maskeleri, ürün ölçek/offset'i, Kelvin dönüşümü ve NDVI hesapları `resilience/sources/urban_heat_grid.py` içindedir.

Hücreler çekirdek AOI'ye kırpılır. Geçerli alan oranı LST/NDVI ayrı ve minimum olarak kaydedilir; eşik
altında ilgili değer null + flag. Nüfus kişi/piksel alan oranıyla korunarak toplanır. SCENARIO z-skoru
`w_lst*z(LST) - w_ndvi*z(NDVI) + w_pop*z(nüfus)` ile hesaplanır. Nüfus bütünüyle yoksa terimi tüm
hücrelerden çıkarılır; eksik bileşenli hücrelerin skoru ve sırası null olur. Geçerli hücreler azalan
skorla sıralanır. Bu grid READY olduğunda ağaçlandırma hazırlık durumu `inspection_only` kapsamını
gösterir. Legacy H/G/V/S planı ayrı sözleşmede çalışmaya devam eder.

### `greening_candidates.geojson` (opsiyonel) — ağaçlandırma / gölgelendirme
Nokta veya poligon özellikleri: `facility_id`, `intervention` (`tree_corridor` | `shade_structure`),
`name`, `cost_units`. Yoksa en yüksek öncelikli hücrelerden varsayımsal aday üretilir (DEGRADED).
Kuraklık riski yüksekse plan, yoğun sulama isteyen türler yerine kuraklığa dayanıklı tür veya
`shade_structure` önerisini uyarı olarak ekler.

### `flood_depth.tif` (opsiyonel) — sel derinliği
Tek bantlı raster, metre, herhangi bir CRS. `build_flood_scenario_from_depth(city, tif, vehicle=...)`
segment orta noktasından derinliği okur: > 0,3 m otomobil için kapalı, > 0,6 m ambulans için kapalı
(planlama varsayımı), arası yavaş. Derinliği eşiği aşan noktadaki hastaneler devre dışı sayılır.
Poligon sel alanı (`hazard_flood.geojson`) ile yüksek şiddette köprü/tünel kapatma seçeneği:
`build_flood_scenario(..., bridge_policy="close_on_high")`.

### `shakemap.geojson` (opsiyonel) — deprem yer sarsıntısı
USGS ShakeMap benzeri PGA alanı: kontur poligonları veya grid noktaları; özellik `pga_g` (g) veya
`pga_pctg` / `value` (%g). `load_shakemap()` + `simulate(..., shakemap=...)` ile illüstratif GMPE yerine
kullanılır. Ek seçenekler: `corr_km` (aynı blok içindeki segmentler ortak sarsıntı payı paylaşır) ve
`debris=True` (dar sokaklarda — OSM `residential`, `living_street`, `service`, `unclassified` — moloz
kapanması; kırılganlık varsayımsal).

### OSM su noktası adayları (opsiyonel, config)
```yaml
facilities:
  water_candidate_tags:
    amenity: [drinking_water, school, community_centre]
  water_cost_units: 1.0
```
`build_city` OSM sorgusuna bu etiketleri ekler ve `water_point_candidate` üretir (varsayımsal; doğrulanmalı).

## Hangi dosya hangi modülü açar
| Modül | READY | DEGRADED | MISSING |
|---|---|---|---|
| Sel | config `sources.flood` (CEMS) ile üretilmiş senaryo | yalnız `hazard_flood.geojson` | ikisi de yok veya hastane yok |
| Deprem | `earthquake_scenarios.yaml` + köprü etiketli yollar | senaryo var, köprü yok | senaryo dosyası yok |
| Sıcak hava | serinleme adayı + `urban_heat_grid.geojson` (hücre ağırlığı) | aday var, ısı ızgarası yok (üniform ağırlık) | aday yok |
| Isı adası / ağaçlandırma | `urban_heat_grid.geojson` + `greening_candidates.geojson` | ısı ızgarası var, aday dosyası yok (sıcak hücrelerden aday) | ısı ızgarası yok |
| Kuraklık ve su | yağış + baraj + su noktası adayı | yağış var; baraj veya aday yok | yağış yok (Open-Meteo da erişilemezse) |
