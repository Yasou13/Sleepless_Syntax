# MVP — Resilience Atlas: ne yapıyoruz, finalde ne olacak?

> Bu dosya projede çalışan **her insan ve her ajan** için ana yön belgesidir. Kod yazmadan önce baştan sona oku.
> Kalıcı kurallar: `AGENTS.md`. Eski rol dosyaları ve kaynak kataloğu yalnız başvuru için `docs/archive/` altında
> (oradaki sahiplik/paralel branch kuralları geçersiz). Çelişki olursa: `resilience/schema.py` > bu dosya > `AGENTS.md` > `docs/archive/`.
>
> **Teslim:** Pazar 20 Aralık 2026, 12:00 (Europe/Istanbul). **Kod dondurma:** Pazar 09:00.
> **Final teslim (20 Aralık 2026):** Güncel kapsam ve kabul ölçütleri [`docs/FINAL_GOREV_PLANI.md`](docs/FINAL_GOREV_PLANI.md); kontrol değerleri [`docs/TESLIM_REFERANSI.md`](docs/TESLIM_REFERANSI.md); demo [`docs/DEMO_AKISI.md`](docs/DEMO_AKISI.md); teslim kararı [`reports/final/TESLIM_KARARI.md`](reports/final/TESLIM_KARARI.md). Aşağıdaki 12 saatlik plan tarihsel kayıttır.
>
> **Hackathon teslim kabulü:** Kalan 12 saat için [teslim planındaki](docs/URUN_PLANI.md#0-hackathon-teslim-kararı--12-saat) doğrulanmış akışlar ve kabul ölçütleri esas alınır. Belediye pilotu bu teslimin kapsamında değildir. Fazlar ve v2 sözleşmesi yürürlüktedir.

---

## 1. Tek cümlede amaç

**Bir şehrin afet ve iklim senaryolarında temel hizmetlere (hastane, serinleme, su) kimin ulaşamayacağını
ölçen ve sınırlı bütçeyle hangi müdahalenin hangi sırayla yapılması gerektiğini gösteren bir "şehir
eylem planı" (yol haritası) çıkaran karar destek aracı.**

Şehir değişince yalnız veri değişir; motor aynı kalır. Verisi az olan şehirde de çalışır, eksik olanı
açıkça söyler.

### Yapar
- Senaryo kurar: geçmiş olay (2024 València seli), parametrik senaryo (deprem), tahmine dayalı risk (kuraklık, sıcak).
- Erişim kaybını ölçer: "selden sonra X kişi 30 dakikada hastaneye ulaşamıyor".
- **Yol haritası** üretir: bütçe adım adım harcanır; her adımda ne yapıldığı, maliyeti ve kaç kişinin erişim kazandığı.
- Kendi yöntemini adil baseline'larla (rastgele 10 seed, en ucuz önce) **aynı bütçe** altında kıyaslar.
- Yavaş afetlerde (kuraklık, su) **Google TimesFM** ile zaman serisi tahmini yapar ve tahmini basit yöntemlerle sınar.

### Yapmaz (keskin çizgi)
- Depremi **tahmin etmez**; "olursa" senaryosu kurar.
- "Kurtarılan kişi / önlenen ölüm / hizmet garantisi" iddia etmez. Doğru ifade: *"senaryoda ek erişim kazanan tahmini nüfus"*.
- Yağış veya baraj tahmini ≠ su kesintisi. Afet alanı ≠ yol kapanması. Hava tahmini ≠ mahalle termometresi.
- Etiketli veri olmadan model eğitmez. Tahmin için hazır, eğitim gerektirmeyen model (TimesFM) kullanılır.
- Gerçek zamanlı navigasyon veya acil durum yönlendirmesi değildir.

---

## 2. Finalde elimizde ne olacak (teslim edilecek ürün)

### 2.1 Web sitesi (jürinin göreceği ana ürün)
Statik bir web sitesi (`web/`). Python sunucusu gerektirmez; önceden hesaplanmış JSON/GeoJSON çıktılarını
okur. Türkçe arayüz, harita tabanlı.

Şehir seçici: **València** · **Manisa** (+ `new_city` akışıyla eklenen her şehir).

| Sayfa / sekme | Tür | Ne gösterir |
|---|---|---|
| **Genel bakış** | — | Harita: nüfus yoğunluğu, hastaneler, yol ağı, aday tesisler. Özet sayılar. Modül hazırlık durumu (hangi tehlike bu şehirde çalışıyor, hangisi eksik veri yüzünden kapalı). |
| **Sel** | Ani afet · sonrası | Su basan alan + kapanan/yavaşlayan yollar. Önce/sonra erişim. **Onarım yol haritası** (adım adım). Baseline kıyası. Bütçe ve eşik seçimi (önceden hesaplanmış seçenekler). |
| **Deprem** | Ani afet · sonrası | Senaryo seçimi (büyüklük, merkez). Hasar olasılığı yüksek köprü/tüneller. Çok senaryolu (Monte Carlo) **sağlam onarım sırası**. |
| **Sıcak hava** | Yavaş afet · öncesi | Sıcaklık tahmini/arşiv, serinleme merkezine yürüyerek ulaşamayanlar, **merkez yerleşim planı**. |
| **Kuraklık ve su** | Yavaş afet · öncesi | Yağış ve **baraj doluluk** serisi + TimesFM tahmini (belirsizlik bandı) + sınama tablosu. Su alarm seviyesine kalan tahmini süre. **Su dağıtım noktası planı**. |
| **Şehir eylem planı** | Hepsinin özeti | Tek sayfa: **Önceden hazırlık** (su noktaları, serinleme merkezleri; ne zamana kadar) + **Afet sonrası müdahale** (yol/köprü onarım sırası) + her adımın etkisi ve maliyeti. Projenin ana çıktısı. |
| **Kaynaklar ve sınırlar** | — | Her verinin kaynağı, türü (OBSERVED/MODEL_ESTIMATE/FORECAST/SCENARIO/SYNTHETIC), tarihi, lisansı, sınırları. |

### 2.2 Analiz paneli (Streamlit, `app.py`)
Ekip içi analiz ve canlı hesaplama için kalır (bütçe slider'ı gerçek `plan()` çalıştırır). Web sitesiyle
aynı çıktı sözleşmesini kullanır.

### 2.3 Diğer teslimler
- **Web export sözleşmesi** (§6): web sitesinin ve ileride yapılacak her arayüzün okuyacağı JSON şemaları.
- **Veri girişi rehberi** `docs/VERI_GIRISI.md`: hangi veriyi nereden, hangi formatta, hangi klasöre koyacağımız.
- **Gerçek veri koşu listesi** `docs/GERCEK_VERI_KOSUSU.md`: bulut ajanının erişemediği veriyi yerelde indirip tüm çıktıları üretmek için adım adım komutlar.
- Benchmark tablosu (50 / 500 / 5 000 / 50 000 düğüm), testler, raporlar (`reports/memberN/`), çalışan README komutları.
- 2 dakikalık demo senaryosu (§10).

---

## 3. Hibrit yapı: iki tür tehlike, tek karar motoru

| | **Ani afet** (sel, deprem) | **Yavaş afet** (kuraklık/su, sıcak) |
|---|---|---|
| Önceden bilinir mi? | Hayır | Kısmen (haftalar–aylar önce) |
| Soru | "Olursa ne olur, **sonra** ne yapmalı?" | "Ne zaman, ne şiddette gelir, **önceden** nasıl hazırlanmalı?" |
| Tehlikeyi üreten | Bizim senaryo motoru (gözlenen olay haritası veya parametrik senaryo) | Tahmin: **Google TimesFM** (aylık seri), Open-Meteo (kısa vadeli hava) |
| Etki | Yollar kapanır/yavaşlar, köprüler hasar görür | Bölgelerde ihtiyaç artar (serinleme, su) |
| Karar | Hangi yol/köprü önce açılmalı (**restorasyon**) | Nereye merkez/dağıtım noktası (**yerleşim**) |
| Algoritma | Greedy restorasyon + baseline + küçük örnekte exhaustive | Maximum coverage greedy + baseline |

### Neden tek motor yeter: iki senaryo ailesi
1. **Ağ bozulması** (`edge_impacts[]`): sel, deprem. Flood JSON formatı; deprem `hazard_type: "earthquake"`.
2. **İhtiyaç/kapsama** (`demand_weights[]` + `candidate_facility_ids[]`): sıcak, kuraklık/su. Heat JSON formatı; kuraklık `hazard_type: "drought"`.

> Yeni tehlike = onu bu iki formattan birine çeviren bir **adaptör**. Karar motoruna dokunulmaz.
> `plan()` `hazard_type`'a göre ilgili aileye yönlendirir; yeni tür eklemek için yalnız dispatch genişler.

### Katmanlar
```
[1] Şehir verisi     nüfus, yol ağları, tesisler                     resilience/sources, geo
[2] Tehlike          sel (CEMS)  deprem (parametrik)                 resilience/hazards
                     sıcak (Open-Meteo)  kuraklık/su (TimesFM)       resilience/forecast, hazards
[3] Senaryo JSON     ağ bozulması | ihtiyaç/kapsama                  sözleşme v2 + hazard_type genişlemesi
[4] Karar motoru     erişim, greedy, baseline, yol haritası          resilience/access, optimize, evaluate
[5] Eylem planı      tüm senaryoların birleşik yol haritası          resilience/action_plan.py
[6] Çıktı            web export (JSON/GeoJSON) · Streamlit paneli    scripts/export_web.py, web/, app.py
```

---

## 4. Mevcut durum (19 Aralık 04:15, `integration` branch'i)

| Parça | Durum |
|---|---|
| Sözleşme v2, `load_city`, tiny_city fixture | ✅ |
| València paketi üretimi (`fetch_data` + `build_city`), gerçek veriyle doğrulandı | ✅ (veri gitignored; bu makinede üretildi) |
| Sel senaryosu CEMS EMSR773 **AOI03 Horta Sud** GRA v2, low/medium/high | ✅ |
| `map_layers(city, scenario)` | ✅ (arayüzde henüz kullanılmıyor) |
| Erişim, sel restorasyon planı, ısı max coverage, baseline, sensitivity, equity, benchmark, CLI | ✅ (Kişi 3) |
| Isı senaryosu, Open-Meteo istemcisi, resmî iklim sığınakları, Streamlit paneli | ✅ (Kişi 2) |
| Panelde sel sekmesi gerçek `plan()`'a bağlı; fixture modu `RESILIENCE_DATA_MODE=fixture` | ✅ |
| Ortak entegrasyon testi `tests/test_plan_integration.py`; 222 test geçiyor | ✅ |
| **Zayıf nokta:** València medium selde 82 192 kişi erişim kaybediyor, plan yalnız +73 kişi geri kazandırıyor | ❌ Faz 1 |
| Panelde ısı planı ve harita | ❌ Faz 1–2 |
| Kuraklık/su, TimesFM, deprem, Manisa, eylem planı, web export, web sitesi, yeni şehir akışı | ❌ Faz 3–8 |

València gerçek sayıları: core nüfus 712 273 (WorldPop 2025); drive 19 058 düğüm / 36 360 edge; walk
78 922 / 240 914; 32 hastane; 183 serinleme adayı (hypothetical). Ayrıntı: `reports/member1/evidence.md`.

**Önemli:** `data/raw/` ve `data/processed/` git'te yok. Bulut ortamı veri sitelerine erişemeyebilir
(ilk denemede WorldPop/OSM/Copernicus 403 verdi). Bu yüzden §8'deki çalışma modeli geçerlidir.

### 4.1 Final durum (20 Aralık, `feature/final-app`)
Faz 1–8 kodu, testleri, web sitesi, panel ve dokümanlar tamam; tümü SYNTHETIC/fixture veriyle uçtan uca
çalışıyor. Gerçek veri çıktıları ekip makinesinde üretilecek (`docs/GERCEK_VERI_KOSUSU.md`). Faz bazında
MET/PARTIAL/NOT MET tablosu ve açık maddeler: `reports/FINAL_REPORT.md`.

### 4.2 Hackathon teslim durumu (`feature/urun-hackathon`, `docs/URUN_PLANI.md` §0)
| Parça | Durum | Kanıt |
|---|---|---|
| P0: Tek kaynak readiness, 4 durumlu alarm, `default_case`, `geometry_ref` (Ulupark `mns_wp01`), istek yaşam döngüsü & 390 px mobil | ✅ | `tests/test_p0_consistency.py`, yeniden export edilen València & Manisa |
| P1: Atlasova sentetik omurgası (A1 seri darboğaz, A3 devre dışı hastane, A4/A5/A7, 3 varyant, dayanak kartı, 5 adımlı rehber) | ✅ | `resilience/atlasova.py`, `tests/test_atlasova.py`, `web/public/data/atlasova/` |
| P2: "Gerçek şehirlerden kanıt" görünümü (`#kanit`, 8 şehir kartı + Cape Town baseline sınaması) | ✅ | `web/schema/evidence.schema.json`, `scripts/forecast_series.py`, `tests/test_evidence.py` |
| P3: TimesFM devir paketi (Cape Town + València/Manisa ERA5 aylık yağış CSV'leri) | ✅ | `docs/TIMESFM_DEVIR.md`, `data/inputs/{cape_town,valencia_south,manisa_center}/` |
| P4: "Nasıl hesaplandı?" 4 duraklı panel, paylaşılabilir URL durumu, demo provası, tarayıcı doğrulama | ✅ | `docs/DEMO_AKISI.md`, `reports/URUN_HACKATHON_RAPORU.md`, `reports/screens/` |

---

## 5. Veri stratejisi: her şehirde València kadar veri yok

### 5.1 Üç veri katmanı
| Katman | Nerede bulunur | Örnekler | Bu katmanla ne çalışır |
|---|---|---|---|
| **A · Küresel (her şehir, otomatik)** | Dünya çapında açık API/dosya | WorldPop nüfus, OSM yol + tesis, Open-Meteo (sıcaklık, yağış; ERA5 arşivi), CHIRPS aylık yağış | Erişim analizi, sıcak hava, yağış tabanlı kuraklık, parametrik deprem senaryosu, hipotetik sel |
| **B · Bölgesel/resmî açık veri (bazı şehirler)** | Ülke/AB kurumları | CEMS/JRC sel haritası, ESHM20/AFAD deprem tehlikesi, resmî iklim sığınakları, baraj doluluk serileri (ör. İspanya MITECO/CHJ, Türkiye DSİ/belediye su idaresi) | Gerçek olay sel senaryosu, gerçekçi deprem senaryo seçimi, baraj tabanlı su planı |
| **C · Yerel/manuel (kullanıcı yükler)** | Belediye, ekip, saha | Baraj/kaynak listesi, müdahale maliyetleri, tesis kapasiteleri, yerel tehlike poligonları | Daha gerçekçi maliyet/kapasite; eksik B verisinin yerine geçer |

### 5.2 Modül hazırlık durumu (readiness)
Her modül hangi girdilere ihtiyaç duyduğunu bildirir. `scripts/city_readiness.py --city <config>` her şehir
için her modülü sınıflar ve `reports/readiness/<city_id>.json` yazar:
- **READY** — gerçek veriyle çalışır.
- **DEGRADED** — fallback ile çalışır (ör. CEMS yok → hipotetik sel; baraj verisi yok → yalnız yağış tabanlı kuraklık). Arayüzde sarı rozet + neden.
- **MISSING** — gerekli veri yok; modül kapalı, arayüzde "şu veri gerekli: …" mesajı. **Asla sahte sonuçla doldurulmaz.**

### 5.3 Yeni şehir ekleme akışı
```bash
python scripts/new_city.py --city-id izmir_karsiyaka --name "İzmir Karşıyaka" --bbox W S E N --country TUR --metric-crs EPSG:32635
python scripts/fetch_data.py --city configs/izmir_karsiyaka.yaml        # A katmanı otomatik
# B/C verisi varsa data/inputs/izmir_karsiyaka/ altına şablonlara göre konur (docs/VERI_GIRISI.md)
python scripts/build_city.py --city configs/izmir_karsiyaka.yaml
python scripts/city_readiness.py --city configs/izmir_karsiyaka.yaml
python scripts/run_scenarios.py --city configs/izmir_karsiyaka.yaml     # tüm READY/DEGRADED modüller
python scripts/export_web.py --city configs/izmir_karsiyaka.yaml --out web/public/data
```

### 5.4 Kullanıcı veri girişi (`data/inputs/<city_id>/`)
Her dosyanın şablonu `data/inputs/_templates/` altında, JSON Schema/CSV başlığıyla ve `docs/VERI_GIRISI.md`'de
açıklamasıyla bulunur. Dosya yoksa ilgili modül DEGRADED/MISSING olur; dosya geçersizse net hata.

| Dosya | İçerik | Kullanan modül |
|---|---|---|
| `reservoirs.csv` | `reservoir_id, name, lon, lat, capacity_hm3, serves_city (bool), source` | Su planı |
| `reservoir_levels.csv` | `date (YYYY-MM-DD), reservoir_id, fill_pct (0–100) veya volume_hm3, source` (haftalık/aylık) | Su planı, TimesFM |
| `rainfall_monthly.csv` (ops.) | `month (YYYY-MM), precip_mm, source` — yoksa CHIRPS/Open-Meteo'dan otomatik | Kuraklık |
| `water_points.geojson` (ops.) | Mevcut/aday su dağıtım noktaları (Point; `facility_id, type, availability, cost_units, capacity`) | Su planı |
| `hazard_flood.geojson` (ops.) | Yerel sel poligonu (`kind` zorunlu: OBSERVED/SCENARIO) | Sel |
| `earthquake_scenarios.yaml` (ops.) | Senaryo listesi: `id, magnitude, lon, lat, depth_km, source/gerekçe` | Deprem |
| `intervention_costs.csv` (ops.) | `intervention_type, unit, cost_units` (yol km, köprü, merkez açma, su noktası) | Tüm planlar |
| `official_facilities.geojson` (ops.) | Resmî tesisler (sığınak, hastane) | Sıcak, sel |

---

## 6. Web export sözleşmesi (web sitesi bunu okur)

`python scripts/export_web.py --city <config> --out web/public/data` aşağıdaki yapıyı **deterministik**
üretir. Her JSON `schema_version`, `generated_at`, `kind`, `source_kinds[]`, `provenance` taşır; NaN/Infinity yok;
koordinatlar EPSG:4326, 5 ondalık; her dosya ≤ 5 MB (büyük katmanlar sadeleştirilir/aggregate edilir).
Şemalar `web/schema/*.schema.json` (JSON Schema 2020-12) ve testle doğrulanır.

```
web/public/data/
  index.json                                  # şehir listesi, modül readiness, sürüm
  <city_id>/
    city.json                                 # özet sayılar, bbox, merkez, kaynaklar, sınırlamalar
    readiness.json                            # §5.2
    layers/
      core.geojson
      population_grid.geojson                 # ör. 500 m grid'e kütle korunarak toplanmış nüfus
      facilities.geojson                      # hastane, serinleme (mevcut/aday), su noktası
      roads_major.geojson                     # sadeleştirilmiş ana yollar (görsel)
    scenarios/
      flood/<scenario_id>/
        hazard.geojson                        # sel alanı + etkilenen segmentler (sadeleştirilmiş)
        plans.json                            # bütçe {0,1,3,5,10} × eşik {15,30,60 dk} PlanResult özetleri + steps[]
      earthquake/<scenario_id>/{hazard.geojson, plans.json}
      heat/<scenario_id>/{forecast.json, plans.json}
      drought/<scenario_id>/{forecast.json, backtest.json, plans.json}
    action_plan.json                          # §7 Faz 6 birleşik eylem planı
```

`plans.json` her bütçe/eşik için: `before/disrupted/after` metrikleri, `comparisons[]` (greedy/random/cheapest),
`steps[]` (yol haritası), seçilen müdahalelerin geometrisi (harita vurgusu için), uyarılar.

**Yol haritası adımı** (PlanResult'a opsiyonel alan, sözleşme genişlemesi):
```json
{"order": 1, "intervention_id": "...", "label": "Avinguda X köprüsü onarımı", "type": "road_segment_group",
 "cost_units": 2, "gain_pop_est": 12450, "cumulative_pop_est": 12450, "cumulative_cost": 2,
 "geometry_ref": "scenarios/flood/<id>/hazard.geojson#<feature_id>"}
```

### 6.1 Sözleşme v2 opsiyonel genişlemeleri (Faz 1–7 ve düzeltme turu)
Zorunlu alanlar değişmedi; aşağıdakiler yalnız **eklenen** opsiyonel alan/değerlerdir.

| Nerede | Eklenen | Not |
|---|---|---|
| `FloodScenario.hazard_type` | `"earthquake"` | aynı ağ bozulması formatı; `validate_flood` kabul eder |
| Senaryo `hazard_type` (heat formatı) | `"drought"` | `plan()` max coverage ailesine yönlendirir (walk ağı) |
| `FACILITY_TYPES` | `water_point_candidate`, `water_point_existing` | su dağıtım noktaları; `calculate_access(..., "water")` |
| `plan()` argümanları | `shortlist="impact"\|"edge_count"`, `grouping="segment"\|"road"` | varsayılan impact + segment; tiny_city değerleri değişmez |
| PlanResult (sel/deprem) | `steps[]`, `intervention_groups`, `candidate_impact_pop_est`, `hazard_type`, `grouping` | `shortlist_policy` artık seçilen politikayı yazar |
| PlanResult (sıcak/kuraklık) | `steps[]` (+ `weighted_gain`, `cumulative_weighted`) | kuraklıkta `deadline_month`, `drought_deadline_month` |
| PlanResult (deprem sağlam plan) | `mode: "robust_mean"`, `realizations`, `candidate_closure_frequency` | `disrupted/after` N tekrarın ortalaması |
| Config | `paths.inputs_dir`, `plan_grid`, `heat`, `drought`, `earthquake`, `web` | hepsi opsiyonel, varsayılanlı |
| `FloodScenario` (düzeltme turu) | `disabled_facility_ids`, `facility_impacts` | senaryo boyunca devre dışı hastaneler; bilinmeyen ID reddedilir |
| Senaryo `hazard_type` (heat formatı) | `"greening"` | ağaçlandırma/gölgelik max coverage; ağırlık = ısı adası skoru S |
| `FACILITY_TYPES` | `greening_candidate`, `greening_existing` | `calculate_access(..., "greening")`, walk ağı |
| `plan()` argümanları | `grouping="corridor"` | yol grubu + ardışık seri segment zinciri |
| PlanResult (sel) | `candidate_reconnect_pop_est`, `greedy_lookahead`, `greedy_pair_steps`, `disabled_facility_ids` | aday sıralaması önce yeniden bağlanma ağacı |
| PlanResult (deprem) | `candidate_expected_impact_pop_est` | kısa liste beklenen etkiye göre |
| PlanResult (sıcak/kuraklık/ağaçlandırma) | `weighting: "uniform"\|"cell_vulnerability"` | üniformda DEGRADED uyarısı |
| PlanResult (hepsi) | `capacity_utilization` (`facilities[].assigned_pop_est`, `utilization_ratio`, `overloaded_ids`) | yük raporu; plan kapasiteyi kısıt olarak kullanmaz |
| Eylem planı `totals` | `spent_by_type` | tek skaler toplam yerine müdahale türüne göre |
| Config | `uhi`, `greening`, `forecast.timesfm_checkpoint`, `forecast.timesfm_allow_noncommercial`, `facilities.water_candidate_tags`, `facilities.water_cost_units`, `default_cases`, `<hazard>.default_case` | hepsi opsiyonel |
| Kuraklık / Eylem planı (hackathon §0) | `alarm_status` (`missing_evidence` \| `already_exceeded` \| `date_computed` \| `not_crossed_in_horizon`), `drought_alarm_status`, `deadline_status`, `water_alarm_status`, `water_alarm_status_text`, `variants[]` | 4 durumlu alarm ayrımı ve A5 varyantları |
| Senaryo / Export (hackathon §0) | `label`, `variant`, `basis_card`, `default_cases`, `run_id`, `run_params`, `step_group` | "Neden bu düzey?" dayanak kartı, "Nasıl hesaplandı?" yöntem kaydı ve ikili adım grubu |
| Kanıt kartları & Yöntem başarısı (hackathon §0) | `web/schema/evidence.schema.json`, `web/public/data/evidence/<şehir>.json`, `web/schema/method_report.schema.json`, `web/public/data/method_report.json` | opsiyonel kanıt kartı ve yöntem başarısı sözleşmeleri |
| Config (Barcelona) | `graph.networks`, `facilities.official_only`, `source_audit.blocked_sources` | yaya ağı, belgeli tesisler ve kaynak başarısızlığı raporu; onaylı AOI yoksa config `core_bbox: null`, v2 paket oluşturulmaz. |
| Belgeli `facilities.geojson` | `kind`, `source_kinds`, `accessibility`, `source_date`, `active_season`, `days`, `hours`, `snap` | opsiyonel tesis özellikleri; kayıt bazlı kaynak ve ağ bağlantısı. |
| Barcelona B1 `b1_official_facilities.geojson` | `source_id`, `facility_typology`, `space_type`, `classification_source`, `scope`, `in_core`, `distance_to_core_m`, `schedule[]`, `schedule_status`, `detail_status`, `detail_warning`, `mobility_access_conflict`, kaynak/lisans/SHA alanları | B2 için ayrı belgeli mevcut tesis girdisi. v2 zorunlu alanları aynıdır; dönem/gün/saat, fiyat ve gözlemler kaynak metniyle korunur, eksikler null. Mevcut OSM proxy senaryosuyla kıyas için dosya açıkça seçilir. |
| Barcelona B2 tesis katmanı | `facility_role` (`official`, `osm_proxy`, `candidate`), `co_located_facility_ids`, `shares_official_walk_node`, `access_model` | B2 v2 paketinde resmî mevcut tesisler ve ortak aday havuzu kullanılır; karşılaştırma katmanı üç rolü taşır. Aynı düğüme eşlenen kayıtlar kapasiteye çevrilmez. |
| Barcelona B3 resmî erişim analizi | `access_basis: official_registry`, `reference_heat_*`, `candidate_policy`, `access_by_plan`, `high_priority_gap_rank` | Resmî kayıt ve OSM proxy senaryoları tam ortak aday havuzuyla karşılaştırılır. `reference_heat_*` sabit birleşik LST/NDVI ağırlıklarında boyutsuz değerlendirmedir; nüfus ayrı tutulur. B3 ayrı rapor ve erişim katmanları üretir. |
| Barcelona B4 web export | `city.registry_analysis`, `city.registry_counts`, `scenarios/heat/registry/` | B3 eşik/bütçe/odak ve resmî/proxy kıyasları, kaynak tesis ve öncelik katmanları. Eski `heat/heat` proxy export'u ayrı arşiv olarak korunur. |
| Barcelona B6 çok tarihli uydu analizi | `city.multidate_heat_analysis`, `city.multidate_heat_layer`, `scenarios/heat/registry/multidate_summary.json`, `multidate_composite.geojson` | Haziran–Eylül 2025 Landsat 8/9 çok tarihli 100 m LST/NDVI medyan kompoziti, kalıcı ısı adası göstergeleri ve günler arası optimizasyon kararlılığı (Jaccard/frekans). Tek sahneli `2025-08-15` analizi ve OSM proxy arşivi korunur. |
| Atlasova tanımlı kapasite analizi | `city.capacity_analysis`, `atlasova/capacity_analysis.json` | Yalnız `SYNTHETIC` Atlasova'da tanımlı tesis kapasiteleriyle (`%50/%100/%150/sınırsız`) en yakın tesis yığılma/darboğaz analizi; gerçek şehirlerde kapasite uydurulmaz. |
| Web export (Barcelona) | `web.heat_context_only`, index girdisinde `context_only`, `heat_context.json` | AOI/paket eksikken B-1/B-2 raporlarından gözlem ve sağlık bağlamı; erişim MISSING. Ayrı web şeması, v2 şehir paketi sözleşmesi korunur. |
| OSM proxy (Barcelona) | `core_geometry`, `sources.osm_boundary`, `facilities.osm_proxy`, `heat.osm_proxy_access` | OSM idari ilişki poligonuna göre hücre merkezi üyeliği, belgeli OSM park/bahçe proxy'leri ve varsayımsal gölge adayları; üniform erişim senaryosu. Web'de opsiyonel `access.geojson` hesaplanmış erişim durumlarını taşır. |
| U-1 `urban_heat_grid.geojson` | `metadata.format: urban_heat_grid_u1`, `valid_fraction`, `population`, `priority_score`, `rank`, `flags`; config `urban_heat_grid` | Ağsız metrik grid ve z-skorlu öncelikli inceleme alanı. Legacy H/G/V/S korunur; U-1 aday/plan üretmez. |

---

## 7. Fazlar (tek ajan sırayla yapar; her faz bitince test → commit → push)

Öncelik sırası bu listedir. Bir faz tıkanırsa çıkış kriterini küçült, önceki fazların çalışan halini bozma.

### Faz 1 — Sel planını gerçekten işe yarar hale getir + harita
1. **Etkiye dayalı aday listesi:** orijinal grafta erişimi kaybolan nüfusun hastaneye en kısa yol ağacını (reverse Dijkstra + predecessor) çıkar; kapalı segmentleri bu ağaçta taşıdıkları nüfusa göre sırala. Shortlist bu sıralamayla; politika `shortlist_policy` alanında kayıtlı; tüm yöntemlerde aynı.
2. **Müdahale gruplama:** aynı OSM yolu/köprüsü üzerindeki bitişik kapalı segmentleri tek müdahale (`road_segment_group`) say; maliyet = segment maliyetleri toplamı. Tekil segment modu da seçilebilir kalır.
3. **Hız:** Dijkstra'da eşik cutoff'u, değerlendirme önbelleği, gerekirse yalnız etkilenen bölgeyi yeniden hesaplama. Varsayılan `time_budget_s` demo için yeterli olsun (ölç, kaydet).
4. **`steps[]` yol haritası** PlanResult'a (opsiyonel alan); greedy seçim sırası ve kümülatif kazanç.
5. Panelde **harita** (`map_layers`): sel alanı, kapalı/yavaş yollar, seçilen müdahaleler, hastaneler.
6. Testler: sentetik "grid şehir" üretici (benchmark üreticisinden) üzerinde etkiye dayalı shortlist'in eski kuraldan **daha fazla** kazanç bulduğu; gruplama maliyetinin doğru toplandığı; `steps[]` kümülatifinin `after - disrupted`'a eşit olduğu; tiny_city değerleri değişmeden.
7. **Çıkış:** tiny_city 250→170→250 korunur; sentetik grid şehirde greedy ≥ random ortalaması ve ≥ cheapest; README'de gerçek València koşusu için komut.

### Faz 2 — Sıcak hava planını bağla
1. Panelde ısı sekmesi gerçek `plan()` (heat) → mevcut merkezlerle erişim, ağırlıklı/ağırlıksız kapsama, merkez yerleşim `steps[]`.
2. Resmî sığınaklar (`climate_facilities.geojson`) + OSM adayları bellekte birleştirilir (mevcut `city_adapter`).
3. **Çıkış:** ısı sekmesinde "unknown" kalmaz (veri varsa); ağırlıklı kapsamanın kişi sayısı olmadığı ekranda yazar.

### Faz 3 — Tahmin altyapısı: TimesFM adaptörü + sınama
1. `resilience/forecast/` paketi, ortak arayüz:
   `forecast_series(series: list[(date, value)], horizon: int, freq: "M"|"W"|"D", quantiles=(0.1,0.5,0.9)) -> {point[], quantiles{}, model, model_version, kind:"FORECAST"}`.
2. Uygulamalar: `TimesFMForecaster` (Google TimesFM; `timesfm` Python paketi + Hugging Face checkpoint), `ClimatologyForecaster` (ayın uzun dönem ortalaması), `SeasonalNaiveForecaster` (geçen yılın aynı ayı). Hepsi aynı arayüz.
3. **TimesFM sürümü:** önce "TimesFM 3.0"ın varlığı/lisansı/CPU desteği doğrulanır; yoksa en güncel yayınlanmış sürüm. Sürüm ve checkpoint adı çıktıya ve manifest'e yazılır. TimesFM kurulamıyor veya ağırlıklar inemiyorsa: kod yine çalışır, `TimesFMForecaster` net hata verir, çıktılar baseline ile üretilir ve **"TimesFM çalıştırılmadı"** diye etiketlenir. Testlerde TimesFM bir mock ile (aynı arayüz) test edilir.
4. `backtest(series, forecaster, holdout_months=36, horizon)`: kayan başlangıçla geçmişte tahmin; MAE, sMAPE, eşik altı (kuraklık) ayını yakalama oranı (hit rate / false alarm). TimesFM vs iki baseline tablosu. **TimesFM kazanmazsa açıkça yazılır.**
5. Veri istemcileri: Open-Meteo Historical (ERA5) günlük yağış → aylık toplam; CHIRPS aylık (alan ortalaması) opsiyonel; kullanıcı `rainfall_monthly.csv`. Hepsi `kind`, kaynak, dönem, çözünürlük ile.
6. **Çıkış:** sentetik mevsimsel seri (açıkça SYNTHETIC) üzerinde backtest tablosu üretilir; Open-Meteo/CHIRPS istemcisi kayıtlı örnek yanıtla (fixture) test edilir.

### Faz 4 — Kuraklık ve su planı (yağış + baraj doluluğu)
1. **Göstergeler:** SPI-3/SPI-6 (gamma dağılımı, açıklanabilir); baraj doluluk oranı (%) serisi (`reservoir_levels.csv`, şehre hizmet eden barajların kapasite ağırlıklı ortalaması).
2. **Tahmin:** TimesFM ile 3–12 ay ileri aylık yağış ve doluluk (kantillerle) + baseline'lar.
3. **Su alarm seviyeleri** (kullanıcı parametresi, resmî eşik değil; ör. normal ≥ %50, dikkat < %50, alarm < %30, acil < %15) ve **seviyeye kalan tahmini süre** (medyan + iyimser/kötümser kantil).
4. **Etki → senaryo** (`hazard_type: "drought"`, heat formatı): alarm/acil seviyesinde ihtiyaç ağırlıkları (nüfus; varsa yaşlı/hassas oranı proxy'si açıkça etiketli) ve aday su dağıtım noktaları (`water_points.geojson` veya OSM: `amenity=drinking_water`, okul, spor tesisi, belediye binası, cami/kilise avlusu gibi kamuya açık alanlar; hypothetical).
5. Karar: mevcut max coverage (walk ağı, ör. 10/15 dk yürüme) → **su dağıtım noktası yol haritası** + "en geç ne zamana kadar kurulmalı" (alarm seviyesine kalan süreye göre).
6. Baraj verisi yoksa: yalnız SPI tabanlı kuraklık (DEGRADED). Yağış da yoksa MISSING.
7. Keskin çizgi: litre/kişi ihtiyaç, kesinti tarihi veya şebeke arızası uydurulmaz; su şebekesi modeli yoktur.
8. **Çıkış:** sentetik baraj serisiyle uçtan uca: tahmin → seviye → senaryo → `plan()` → `steps[]`; şema doğrulaması.

### Faz 5 — Deprem senaryosu + Manisa
1. **Senaryo:** `earthquake_scenarios.yaml` (büyüklük, merkez, derinlik). Gerçekçi senaryo seçimi için geçmiş deprem kataloğu (USGS ComCat; Türkiye için AFAD) ve tehlike haritası (ESHM20) yalnız **referans**; tahmin değil.
   İsteğe bağlı yerel `data/raw/<city_id>/earthquake_catalog.csv` girdisinden v2 etiketli `hazards/earthquake/catalog.geojson` episantr katmanı ve katalog özeti üretilebilir. Katalog eksikse özet null ve durum MISSING / NOT MET olur.
2. **Yer sarsıntısı:** yayımlanmış basit bir GMPE (ör. Boore-Atkinson tipi) ile uzaklığa göre PGA; parametreler ve kaynağı `assumptions`'ta. ShakeMap senaryo ürünü verilirse o kullanılır.
3. **Hasar:** OSM `bridge=*`/`tunnel=*` edge'leri ve (ops.) diğer yollar için HAZUS tipi kırılganlık eğrisi (PGA → hasar olasılığı). Seed'li Monte Carlo (N tekrar) → segment kapanma olasılığı; her tekrar flood formatında `edge_impacts[]`, `hazard_type: "earthquake"`.
4. **Karar:** aynı restorasyon motoru; N senaryonun ortalama kazancına göre greedy → **sağlam onarım sırası** (+ tek senaryo modu).
5. **Manisa:** `configs/manisa_center.yaml` (AOI: Manisa merkez ilçeleri Şehzadeler + Yunusemre çevresi; başlangıç bbox önerisi `[27.33, 38.57, 27.52, 38.67]`, metrik CRS `EPSG:32635`; ekip onaylar). WorldPop Turkey 2025 + OSM. Sel ürünü yoksa sel DEGRADED (hipotetik) veya MISSING.
6. **Çıkış:** sentetik grafta deprem senaryosu `validate_flood` uyumlu doğrulamadan geçer; Monte Carlo seed determinizmi; Manisa config + readiness raporu üretilebilir (veri olmadan MISSING doğru raporlanır).

### Faz 6 — Şehir eylem planı (birleşik yol haritası)
1. `resilience/action_plan.py`: bir şehrin tüm READY/DEGRADED senaryo planlarını birleştirir:
   - **Önceden hazırlık:** kuraklık/su noktaları (son tarih: alarm seviyesine kalan süre), serinleme merkezleri (sıcak sezon öncesi).
   - **Afet sonrası müdahale:** sel ve deprem onarım sıraları; birden çok senaryoda ortak çıkan müdahaleler "öncelikli" işaretlenir.
   - Her adım: ne, nerede, maliyet, etkilenen tahmini nüfus, hangi senaryo(lar), veri türü etiketleri.
2. Bütçe tehlikeler arasında **paylaştırılmaz** (her senaryo kendi bütçesiyle); birleşik toplam ayrıca gösterilir. Ortak bütçe optimizasyonu yapılmadığı açıkça yazılır.
3. **Çıkış:** tiny_city + sentetik senaryolarla `action_plan.json` şemadan geçer.

### Faz 7 — Web export + web sitesi
1. `scripts/run_scenarios.py --city <config>`: readiness'a göre tüm senaryoları ve §6'daki bütçe × eşik ızgarasını hesaplar, `reports/scenarios/<city_id>/` altına PlanResult'ları yazar.
2. `scripts/export_web.py --city <config> --out web/public/data`: §6 yapısı + JSON Schema doğrulaması + boyut kontrolü.
3. **Web sitesi `web/`:** statik (build adımı gerektirmeyen HTML + JS; harita için MapLibre GL veya Leaflet; açık kaynak altlık harita ve OSM atfı). Sayfalar §2.1. Veri yalnız `web/public/data/`'dan okunur; hardcode sayı yok. Fixture modunda tiny_city ile açılır.
4. `python -m http.server -d web 8000` ile yerelde açılır. **Deploy yapılmaz** (izin gerekir); deploy talimatı README'de.
5. **Çıkış:** fixture verisiyle export → web sitesi açılır, tüm sekmeler veri okur; şema testleri geçer; bir headless smoke test (ör. Playwright varsa, yoksa HTML/JSON yapısı testi).

### Faz 8 — Yeni şehir akışı, dokümantasyon, cila
1. `scripts/new_city.py`, `scripts/city_readiness.py`, `data/inputs/_templates/`.
2. `docs/VERI_GIRISI.md`: her girdi dosyası (§5.4), nereden bulunur (kaynak adayları + "doğrulanmalı" notu), format, örnek satır, hangi modülü açar.
3. `docs/GERCEK_VERI_KOSUSU.md`: bu makinede sırayla çalıştırılacak komutlar (València + Manisa: fetch → build → readiness → run_scenarios → export_web → web sitesi), beklenen süreler, kontrol edilecek sayılar, olası hatalar.
4. `docs/TIMESFM.md`: modelin ne olduğu, sürümü, nasıl kurulduğu, hangi seriye uygulandığı, sınama sonuçlarının nasıl okunacağı, sınırları.
5. README, raporlar, kabul kriterleri tablosu (MET / PARTIAL / NOT MET), demo senaryosu.

---

## 8. Çalışma modeli (bulut ajanı + biz)

- **Ajan kodu, testleri, sentetik veriyi, dokümanları ve web sitesini yazar.** Gerçek şehir verisini
  indiremeyebilir; bunu sorun saymaz, sentetik/fixture ile her şeyi uçtan uca çalışır halde bırakır.
- **Mock/sentetik veri serbesttir** ama: `kind: "SYNTHETIC"` etiketli, `data/fixtures/` veya `tests/` altında,
  gerçek şehir adıyla karıştırılmaz, raporlarda gerçek sonuç gibi sunulmaz.
- **Biz** `docs/GERCEK_VERI_KOSUSU.md`'yi bu makinede çalıştırırız: gerçek veri → gerçek çıktılar → web sitesi.
- Gerçek veri koşusunda çıkan hataları düzeltmek için ajan'a dönülür veya yerelde düzeltilir.

---

## 9. Herkesin uyacağı kurallar

- Her çıktı `OBSERVED / MODEL_ESTIMATE / FORECAST / SCENARIO / SYNTHETIC` etiketli. İndirilemeyen veri `failed` loglanır; sahte veriyle "başarılı" denmez; gerçek veri yoksa kriter **NOT MET**.
- Farklı veri yılları açıkça yazılır: retrospektif senaryo.
- Sözleşme v2 tek taraflı değişmez; yalnız **opsiyonel** alan eklenebilir (`steps[]`, `hazard_type: earthquake|drought` gibi) ve bu dosyada + `reports/` altında belgelenir. Mevcut testler kırılmaz.
- `data/raw`, `data/cache`, `data/processed` commit edilmez. Anahtarlar `.env`. Lisans ve atıflar (OSM ODbL, WorldPop CC BY, Copernicus, Open-Meteo CC BY, CHIRPS, TimesFM lisansı) README ve web sitesinde.
- Her yeni modül: testi + `assumptions` girdisi. Her faz sonunda `pytest -q` tamamı geçer.
- Git: ajan kendi branch'inde çalışır; `main`'e push, PR açma, merge, force-push yok. Deploy yok.

---

## 10. Demo hikâyesi (2 dakika, web sitesinden)

1. **0:00–0:45 · Atlasova.** Sentetik şehirde afet öncesi ve sonrası erişimi göster. Bütçeyi değiştir, ilk müdahaleyi ve tahmini erişim katkısını aç.
2. **0:45–1:30 · Gerçek şehirlerden kanıt.** València ve Manisa'da aynı karar zincirinin gerçek veriyle çalışan örneklerini işaretle. İstanbul ile Noto'yu deprem girdisi ve doğrulama, Barcelona ile Cape Town ve Buffalo'yu sıcak, kuraklık ve kar kanıtı olarak göster. Kahramanmaraş deprem grubunda ek hasar kaynağıdır. Her kartta veri tarihi ve kanıt düzeyi okunur.
3. **1:30–2:00 · Kaynaktan karara.** Bir şehir kartından yerel kaynağı ve Atlasova'daki karşılığını aç. Eylem planına dön. Baraj doluluğu eksikse alarm zamanı hesaplanamadı görünür. TimesFM yalnız gerçek koşu ve baseline kıyası hazırsa gösterilir.

**Yedek demo.** València verisinin yeni sürümü gecikirse son doğrulanan sürüm kullanılır. Erişim hesabı tamamlanmayan şehir kaynak kartıyla gösterilir. Atlasova kararı yerel demo paketinden açılır.

---

## 11. Sonrası (hackathon dışı)
Gıda krizi, su şebekesi modeli, tarımsal üretim kaybı, hava kirliliği, zincirleme (çoklu) riskler, tehlikeler
arası ortak bütçe optimizasyonu. Hepsi §3'teki iki senaryo ailesinden birine adaptör olarak eklenir; veri
birimi/dönem/etiket örtüşmesi doğrulanmadan model kurulmaz.


### Hazır ve canlı ağ planlarının yöntem kimliği

Canlı plan yanıtında isteğe bağlı `plan_model`, `plan_status` ve `population_focus` alanları hesap yöntemini ve kapsamını belirtir. Standart Manisa ve İstanbul deprem seçimleri hazır planın yapı verisi, gerçekleşme sayısı, tohumu ve maliyetleriyle yeniden hesaplanır. Deprem girdileri değiştirildiğinde sonuç `earthquake_threshold` yöntemini taşır. València sel hesabı CEMS AOI03 nüfus kapsamını ve kamu hastanelerini kullanır. Gerekli nüfus rasterı veya kapsam dosyası yoksa API açıklamalı 409 döndürür. E01 kimliği yalnız erişim göstergeleri, harcama ve seçilen müdahale sırası doğrulandığında hazır satıra yazılır. [Doğrulama kaydı](reports/final/HAZIR_CANLI_DOGRULAMA.md).
