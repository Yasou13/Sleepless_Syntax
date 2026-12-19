# MVP — Resilience Atlas: ne yapmaya çalışıyoruz?

> Bu dosya projede çalışan **her insan ve her ajan** için yön belgesidir. Kod yazmadan önce oku.
> Ayrıntılı rol kuralları rol dosyalarındadır (AGENTS-01/02/03); çelişki olursa veri sözleşmesi v2 ve
> rol dosyası önceliklidir, bu dosya "neyi neden yaptığımızı" anlatır.
>
> **Teslim:** Pazar 20 Aralık 2026, 12:00 (Europe/Istanbul). **Kod dondurma:** Pazar 09:00.

---

## 1. Tek cümlede amaç

**Bir şehrin afet ve iklim senaryolarında temel hizmetlere (hastane, serinleme, su) kimin ulaşamadığını
ölçen ve sınırlı bütçeyle hangi müdahalenin hangi sırayla yapılması gerektiğini gösteren bir yol
haritası çıkaran karar destek aracı.**

Şehir değişince yalnız veri değişir; motor aynı kalır.

### Yapar
- Senaryo kurar: geçmiş olay (2024 València seli), modellenmiş tehlike (deprem senaryosu), tahmine dayalı risk (kuraklık, sıcak).
- Erişim kaybını ölçer: "selden sonra X kişi 30 dakikada hastaneye ulaşamıyor".
- **Yol haritası** üretir: bütçe adım adım harcanır; her adımda ne yapıldığı ve kaç kişinin erişim kazandığı listelenir.
- Kendi yöntemini adil baseline'larla (rastgele 10 seed, en ucuz önce) **aynı bütçe** altında kıyaslar.

### Yapmaz (keskin çizgi)
- Depremi **tahmin etmez**; "olursa" senaryosu kurar.
- "Kurtarılan kişi / önlenen ölüm / hizmet garantisi" iddia etmez. Doğru ifade: *"senaryoda ek erişim kazanan tahmini nüfus"*.
- Gerçek zamanlı navigasyon veya acil durum yönlendirmesi değildir.
- Etiketli veri olmadan "kendi AI modelimizi eğittik" demez. Tahmin için **hazır, eğitim gerektirmeyen** model (TimesFM) kullanılır ve sınanır.

---

## 2. Hibrit yapı: iki tür tehlike, tek karar motoru

| | **Ani afet** (sel, deprem) | **Yavaş afet** (kuraklık, sıcak hava) |
|---|---|---|
| Önceden bilinir mi? | Hayır | Kısmen (haftalar–aylar önce sinyal) |
| Soru | "Olursa ne olur, **sonra** ne yapmalı?" | "Ne zaman, ne şiddette gelir, **önceden** nasıl hazırlanmalı?" |
| Tehlikeyi kim üretir | **Bizim senaryo motorumuz** (gözlenen olay haritası veya varsayımsal senaryo) | **Tahmin modeli:** Google TimesFM (uzun vadeli seri), Open-Meteo (kısa vadeli hava) |
| Etki | Yollar kapanır/yavaşlar, köprüler hasar görür | Belli bölgelerde ihtiyaç artar (serinleme, su) |
| Karar | Hangi yol/köprü önce açılmalı (**restorasyon**) | Hangi noktaya merkez/dağıtım noktası kurulmalı (**yerleşim**) |
| Algoritma (Kişi 3) | Greedy restorasyon + baseline + küçük örnekte exhaustive | Maximum coverage greedy + baseline |

### Neden tek motor yeter?
Tüm tehlikeler iki **senaryo ailesine** iner:

1. **Ağ bozulması senaryosu** (`edge_impacts[]`): sel, deprem. Sözleşme v2'deki flood JSON formatı.
   Deprem de aynı formatta üretilir (`hazard_type: "earthquake"`). Kişi 3'ün `plan()`'ı değişmeden çalışır.
2. **İhtiyaç/kapsama senaryosu** (`demand_weights[]` + `candidate_facility_ids[]`): sıcak, kuraklık.
   Sözleşme v2'deki heat JSON formatı. Kuraklık aynı formatta üretilir (`hazard_type: "drought"`,
   adaylar su dağıtım noktaları). Kişi 3'ün maximum coverage'ı değişmeden çalışır.

> Yeni bir tehlike eklemek = o tehlikeyi bu iki formattan birine çeviren bir **adaptör** yazmak.
> Karar motoruna dokunulmaz. "İlerde başka şeyler ekleriz" fikrinin teknik karşılığı budur.

---

## 3. Katmanlar ve sahipler

```
[1] Şehir verisi        nüfus, yol ağları, tesisler           Kişi 1   (València HAZIR)
        │
[2] Tehlike             sel (CEMS)        deprem senaryosu     Kişi 1
                        sıcak (Open-Meteo) kuraklık (TimesFM)   Kişi 2
        │
[3] Senaryo JSON        ağ bozulması  |  ihtiyaç/kapsama       sözleşme v2 (+ hazard_type genişlemesi)
        │
[4] Karar motoru        erişim, greedy, baseline, yol haritası Kişi 3
        │
[5] Arayüz              harita, kontroller, KPI, yol haritası  Kişi 2 (app.py) + Kişi 3 (results helper) + Kişi 1 (map_data)
```

Standart çağrı zinciri:
`load_city(config) → build_*_scenario(city, ...) → plan(city, scenario, budget, threshold, method, seed) → render`

---

## 4. Mevcut durum (19 Aralık 03:45)

| Parça | Durum | Nerede |
|---|---|---|
| Sözleşme v2, `load_city`, tiny_city fixture | ✅ | `main` |
| València şehir paketi üretimi (fetch + build) | ✅ kod `main`'de, gerçek sonuçlar `feature/valencia-data` | `data/processed/valencia_south/` (gitignored, komutla üretilir) |
| Sel senaryosu (CEMS EMSR773 **AOI03 Horta Sud** GRA v2; low/medium/high) | ✅ | `feature/valencia-data` |
| Harita katmanları `map_layers(city, scenario)` | ✅ | `main` |
| Erişim + optimizasyon + baseline + benchmark | ⏳ Kişi 3'ten gelecek | `feature/decision-optimizer` |
| Isı senaryosu + dashboard | ⏳ Kişi 2'den gelecek | `feature/climate-dashboard` |
| Kuraklık (TimesFM) | ❌ yeni | — |
| Deprem senaryosu | ❌ yeni | — |
| İkinci şehir | ❌ yeni | — |

València gerçek sayıları: core nüfus 712 273 (WorldPop 2025, MODEL_ESTIMATE); drive 19 058 düğüm /
36 360 edge; walk 78 922 / 240 914; 32 hastane; 183 serinleme adayı (hypothetical); medium sel
senaryosunda 2 357 kapalı + 429 yavaş segment. Ayrıntı: `reports/member1/evidence.md`.

---

## 5. Kişi 2 ve 3'ün kodu geldikten sonra yapılacaklar

**İlke:** Gelen kod hatalı olabilir; düzeltiriz. Ama düzeltirken **sözleşmeyi değil kodu** düzeltiriz.
Sözleşme değişikliği gerekiyorsa üç kişinin onayıyla yapılır ve bu dosyaya yazılır.

### Faz 0 — Entegrasyon (kritik yol · Kişi 2 ve 3 gelir gelmez)
1. `integration` branch'i aç (`main`'den). Merge sırası: Kişi 1 (`feature/valencia-data`) → Kişi 3 → Kişi 2.
2. Tek `requirements`/`pyproject` birleştir; Python 3.12 venv'de `pytest -q` tamamı geçsin.
3. Stub/fixture adaptörlerini kapat: Kişi 2 ve 3'ün kodu gerçek `resilience.sources.city.load_city` ve `resilience.schema` nesnelerini kullansın. Başka rolün import yolunu taklit eden stub kalmasın.
4. **Ortak entegrasyon testi** `tests/test_plan_integration.py`:
   - tiny_city: toplam 360, mapped 350, unmapped 10; 300 sn'de erişen 250; sel sonrası 170; bütçe 1 → seçilen `BC`, erişen 250.
   - Nüfus korunumu: `total = accessible + inaccessible_mapped + unmapped`.
   - Bütçe aşımı yok; aynı seed aynı sonuç; JSON'da NaN/Infinity yok.
5. Bilinen sözleşme noktaları (Kişi 1 kararları, kontrol edilecek):
   - `snap_status = {"drive": ..., "walk": ...}`; `too_far` nüfus **unmapped** sayılır, inaccessible değil.
   - Flood JSON'da `network: "drive"`.
   - `reopen_cost_units` her yön kaydında tekrarlanır; maliyet **segment başına bir kez** (`FloodScenario.segment_costs()`).
6. **Çıkış kriteri:** `streamlit run app.py` tiny_city ile açılıyor, bütçe slider'ı değişince gerçek `plan()` çağrılıyor.

### Faz 1 — València sel demosu, uçtan uca (kritik yol · Faz 0 biter bitmez)
1. València paketiyle `plan()`: before / disrupted / after; T = 15/30/60 dk; bütçe 1/3/5/10.
2. **Yol haritası çıktısı** (PlanResult'a opsiyonel alan önerisi, ekip onayıyla):
   `steps[]: {order, intervention_id, cost_units, gain_pop_est, cumulative_pop_est, cumulative_cost}`.
   Greedy seçim sırası = öncelik sırası. Arayüzde tablo + kümülatif kazanç grafiği.
3. Baseline kıyası aynı aday havuzu, maliyet, başlangıç grafı, T ve nüfusla: greedy vs random (10 seed, ortalama + aralık) vs cheapest. Kazanmıyorsak bunu da yaz.
4. Performans: València drive grafında `plan()` süresi; gerekirse aday shortlist (kayıtlı, tüm yöntemlerde aynı).
5. Benchmark: 50 / 500 / 5 000 / 50 000 düğüm, donanım + süre + RAM.
6. **Çıkış kriteri:** Paiporta hikâyesi ekranda 2 dakikada anlatılabiliyor (bkz. §8).

### Faz 2 — Sıcak hava ve serinleme (Faz 0'dan sonra, Faz 1 ile paralel)
1. Kişi 2'nin heat senaryosu (2025-07-01–07 yaz replay, eşik 32 °C kullanıcı parametresi) + resmî iklim sığınakları (`climate_facilities.geojson`) + OSM adayları; bellekte birleştir, dedup.
2. Kişi 3 maximum coverage, walk ağı; ağırlıklı ve ağırlıksız kapsama ayrı gösterilir.
3. **Çıkış kriteri:** Isı sekmesi gerçek planla çalışıyor; ağırlıklı kapsamanın kişi sayısı olmadığı ekranda yazıyor.

### Faz 3 — Kuraklık: TimesFM ile tahmin + hazırlık planı (tahmin kısmı hemen başlar)
**Sahibi önerisi:** Kişi 2 (tahmin), Kişi 3 (yerleşim — mevcut max coverage), Kişi 1 (su noktası adayları + veri).

1. **Model:** Google TimesFM (`google-research/timesfm`). İlk adımda "3.0" sürümünün varlığı, lisansı ve CPU'da çalışıp çalışmadığı doğrulanır; yoksa en güncel yayınlanmış sürüm. Sürüm ve checkpoint adı manifest'e yazılır.
2. **Veri (şehirden bağımsız, ücretsiz):** aylık yağış serisi — CHIRPS (1981–bugün, ~5 km) veya Open-Meteo Historical (ERA5). Şehrin AOI'si için alan ortalaması. Kaynak, çözünürlük, dönem manifest'te.
3. **Gösterge:** SPI-3 / SPI-6 (standartlaştırılmış yağış indeksi) — açıklanabilir, literatürde standart.
4. **Tahmin:** TimesFM ile 6–12 ay ileri aylık yağış (nokta + kantiller) → tahmini SPI.
5. **Sınama (zorunlu):** son 3 yılı sakla; TimesFM'i iki basit tahminle kıyasla: (a) klimatoloji (ayın uzun dönem ortalaması), (b) mevsimsel naive (geçen yılın aynı ayı). Metrik: MAE ve kuraklık ayını yakalama oranı. **TimesFM kazanmazsa bunu açıkça yaz.**
6. **Etki → senaryo:** tahmini SPI eşiği aşarsa (ör. SPI ≤ −1.0, kullanıcı parametresi) ihtiyaç ağırlığı üret → `drought` senaryo JSON'u (heat formatı: `demand_weights[]`, `candidate_facility_ids[]`). Adaylar: su dağıtım noktası olabilecek kamu tesisleri (OSM `amenity=drinking_water`, okul, spor salonu, belediye binası; hypothetical).
7. Kişi 3 max coverage → "kuraklık gelmeden önce şu N noktaya su dağıtımı hazırla" yol haritası.
8. **Keskin çizgi:** Yağış tahmini ≠ su kesintisi. Su şebekesi/baraj verisi yoksa etki **proxy**'dir ve öyle etiketlenir (`kind: "FORECAST"` tahmin, `kind: "SCENARIO"` etki). "X litre su gerekir" gibi uydurma ihtiyaç yok.
9. **Çıkış kriteri:** Arayüzde tahmin grafiği (gözlem + tahmin + belirsizlik bandı), sınama tablosu ve yerleşim planı.

### Faz 4 — Deprem senaryosu + ikinci şehir (veri ve adaptör hemen başlar)
**Sahibi önerisi:** Kişi 1.

1. **Deprem tahmin edilmez.** Senaryo: "M büyüklüğünde, şu merkezde deprem olursa".
2. Yer sarsıntısı: basit, açıklanabilir yaklaşım — merkezden uzaklığa göre PGA (yer ivmesi) azalımı (yayımlanmış bir GMPE veya USGS ShakeMap senaryo ürünü varsa o). Geçmiş depremler ve tehlike haritası (USGS ComCat, ESHM20; Türkiye için AFAD) yalnız **gerçekçi senaryo seçimi** için.
3. Hasar: OSM `bridge=*` ve `tunnel=*` edge'leri + PGA → hasar olasılığı (HAZUS tipi kırılganlık eğrisi; parametreler varsayım, kaynağıyla). Seed'li Monte Carlo: N tekrar → her segment için kapanma olasılığı. Çıktı **flood ile aynı** `edge_impacts[]` formatı, `hazard_type: "earthquake"`.
4. Karar: aynı restorasyon motoru. Monte Carlo sayesinde "**çoğu senaryoda** işe yarayan" sağlam plan (opsiyonel: N senaryo ortalaması üzerinden greedy).
5. **İkinci şehir önerisi: Manisa.** Hem deprem bölgesi hem rol dosyalarındaki "Türkiye/Manisa yerel kanıt" şartı hem de ölçeklenebilirlik kanıtı. Aynı `fetch_data`/`build_city` komutları, yeni config `configs/manisa_center.yaml` (AOI ekip kararıyla). WorldPop Turkey + OSM. Sel ürünü yoksa yalnız deprem senaryosu.
6. **Çıkış kriteri:** Manisa paketi `load_city` + `validate_city` geçiyor; deprem senaryosu `validate_flood` uyumlu doğrulamadan geçiyor; arayüzde şehir seçimi çalışıyor.

### Faz 5 — Son cila ve sunum (tüm şeritler bitince; en geç Pazar 09:00 dondurma)
- 09:00 **kod dondurma**. Sonrası yalnız hata düzeltme.
- Temiz makinede README komutlarıyla sıfırdan kurulum provası (offline fixture modu dahil).
- Demo provası (2 dakika, §8), yedek: önceden kaydedilmiş PlanResult JSON'larıyla çalışan offline mod.
- Raporlar: her rolün `reports/memberN/` dosyaları + kabul kriterleri tablosu (MET / PARTIAL / NOT MET).

---

## 6. Akış: saat yok, bağımlılık var — en hızlı şekilde

**Kural:** Bir işin çıkış kriteri karşılandığı anda sıradaki iş başlar; kimse saati beklemez.
Bağımlılığı olmayan her iş **şimdi** başlar. Tek sabit nokta: **Pazar 09:00 kod dondurma, 12:00 teslim.**

### Bağımlılık grafiği

```
                ┌─────────────── Faz 1 València sel demosu ──┐
Faz 0 ──────────┤                                            ├──► Faz 5 cila + sunum
(entegrasyon)   └─────────────── Faz 2 sıcak + serinleme ────┤
                                                             │
Faz 3a TimesFM tahmin + sınama ── (Faz 0 sonrası) Faz 3b ────┤
   (bağımsız, hemen)              kuraklık yerleşim planı    │
                                                             │
Faz 4a Manisa paketi + deprem ─── (Faz 0 sonrası) Faz 4b ────┘
   adaptörü (bağımsız, hemen)     deprem restorasyon planı
```

- **Kritik yol:** Faz 0 → Faz 1 → Faz 5. Bu yol hiç beklemez; tıkanırsa herkes ona yardım eder.
- **Hemen başlayabilenler** (Kişi 2/3 kodunu beklemez): Faz 3a ve Faz 4a. Sözleşme v2 dosya formatına
  çıktı üretirler; birleşimde karar motoruna doğrudan takılırlar.

### Paralel şeritler

| Şerit | Şimdi (Faz 0'ı beklemeden) | Faz 0 biter bitmez | Sonra |
|---|---|---|---|
| **Kişi 1** | Faz 4a: Manisa config + fetch/build; deprem senaryo adaptörü (`edge_impacts[]`, `hazard_type: "earthquake"`) + testleri; su noktası adayları (OSM) | Faz 0'da sözleşme/loader sorunlarını düzelt | Faz 4b deprem planı arayüzde; Manisa şehir seçimi |
| **Kişi 2** | Faz 3a: TimesFM sürüm/lisans doğrula, yağış serisi (CHIRPS/Open-Meteo), SPI, tahmin + sınama | `app.py`'yi gerçek `plan()`'a bağla | Faz 2 ısı sekmesi → Faz 3b kuraklık sekmesi |
| **Kişi 3** | Kendi kodunu gerçek València paketiyle dene (`feature/valencia-data`'dan üret) | Faz 1: yol haritası (`steps[]`), baseline kıyası, performans | Benchmark; Faz 2/3b max coverage; Faz 4b sağlam (çok senaryolu) plan |

### Önceliklendirme ve kesme kuralları
1. Öncelik: Faz 0 > 1 > 2 > 3 > 4. Bir iş tıkanırsa **daha düşük öncelikli** işten adam çekilir, tersi değil.
2. Bir faz uzarsa çıkış kriteri **küçültülür**, önceki fazın çalışan hali bozulmaz.
   Örnek küçültmeler: deprem → yalnız València'da tek senaryo; Manisa → yalnız paket + erişim, deprem yok;
   kuraklık → tahmin + sınama grafiği, yerleşim planı yok.
3. Her çıkış kriteri karşılandığında: testler geçer → commit → kendi branch'ine push → ekibe tek satır
   "Faz X bitti" mesajı. Birleşim `integration` branch'inde yapılır.
4. Pazar 09:00'dan sonra yeni özellik yok; yalnız hata düzeltme ve prova.

---

## 7. Herkesin uyacağı kurallar

- **Veri dürüstlüğü:** her çıktı `OBSERVED / MODEL_ESTIMATE / FORECAST / SCENARIO / SYNTHETIC` etiketli. İndirilemeyen veri `failed` diye loglanır; sahte veriyle "başarılı" denmez. Gerçek veri yoksa ilgili kriter **NOT MET**.
- Afet alanı ≠ yol kapanması; yağış tahmini ≠ su kesintisi; hava tahmini ≠ mahalle termometresi.
- Farklı veri yılları açıkça yazılır (nüfus 2025, OSM güncel, sel 2024): retrospektif senaryo.
- Sözleşme v2 tek taraflı değişmez; yalnız opsiyonel alan eklenebilir, bu dosyaya ve ilgili rol raporuna yazılır.
- `data/raw`, `data/cache`, `data/processed` commit edilmez. Anahtarlar `.env`.
- Her yeni modül: kendi testi + `reports/memberN/assumptions.md` girdisi.
- Git: herkes kendi branch'inde; aynı branch'e paralel push yok; `main`'e doğrudan push yok; birleşim `integration` üzerinden.

---

## 8. Demo hikâyesi (2 dakika)

1. **Problem (15 sn):** Ekim 2024, València. Paiporta'da sel. Hastaneye ulaşabilen kim?
2. **Önce/sonra (30 sn):** Haritada 30 dakika içinde hastaneye ulaşan nüfus: normal gün → sel sonrası. Kaç kişi açıkta kaldı.
3. **Yol haritası (30 sn):** Bütçe 5 birim. Algoritma sırayla şu segmentleri açıyor; her adımda kazanılan nüfus. Rastgele seçim ve en ucuz önce ile kıyas.
4. **Önceden hazırlık (30 sn):** Kuraklık sekmesi: TimesFM tahmini ve sınama sonucu → su dağıtım noktaları planı. Sıcak sekmesi: serinleme merkezleri.
5. **Ölçek (15 sn):** Manisa deprem senaryosu — aynı motor, farklı şehir, farklı tehlike. Benchmark tablosu.

---

## 9. Sonrası (hackathon dışı)
Gıda krizi, su şebekesi, tarımsal üretim kaybı, hava kirliliği, zincirleme (çoklu) riskler.
Hepsi §2'deki iki senaryo ailesinden birine adaptör olarak eklenir; veri birimi/dönem/etiket örtüşmesi
doğrulanmadan model kurulmaz.
