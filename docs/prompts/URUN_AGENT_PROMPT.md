# Yerel ajan görevi: Resilience Atlas hackathon teslimini `docs/URUN_PLANI.md` §0'a göre bitir

Sen bu makinede, internet erişimi olan bir ortamda çalışan yazılım ajanısın. Görevin **`docs/URUN_PLANI.md` Bölüm 0'daki
hackathon teslimini uçtan uca tamamlamak**: Atlasova omurgalı etkileşimli demo, zorunlu tutarlılık düzeltmeleri ve
"Gerçek şehirlerden kanıt" görünümü. Gerekirse **açık veriyi kendin topla**. Kullanıcıya soru sorma; karar gerekirse
makul, belgelenmiş bir varsayım yap ve devam et. Bölüm 1–10 uzun vadeli ürün planıdır; yalnız §0'ın gerektirdiği kadarını yap.

**Saat:** Başlangıç Cumartesi ~12:30 · **Kod dondurma Pazar 09:00** · Teslim Pazar 12:00 (Europe/Istanbul).
Her öncelik bloğu bitince commit + push; Pazar 08:30'da ne durumdaysan raporu yaz ve dur.

---

## 0. Başlangıç

```bash
cd ~/Desktop/Sleepless_Syntax
git status                                  # MVP.md değişikliği ve docs/URUN_PLANI.md henüz commit edilmemiş olabilir
git fetch --all --prune
git stash push -u -m "urun-plani" -- MVP.md docs/URUN_PLANI.md docs/prompts/URUN_AGENT_PROMPT.md 2>/dev/null || true
git switch main && git pull --ff-only
git switch -c feature/urun-hackathon
git stash pop || true                       # MVP.md + URUN_PLANI.md + bu prompt branch'e gelir
git add MVP.md docs/URUN_PLANI.md docs/prompts/URUN_AGENT_PROMPT.md
git commit -m "Ürün planı (hackathon §0) ve MVP bağlantısı"
source .venv/bin/activate                   # yoksa: uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -e '.[all]'
pytest -q -o addopts=""                     # beklenen: 351 passed, 1 skipped — değilse önce düzelt
```

Sırayla oku: **`docs/URUN_PLANI.md` (özellikle §0, §2.3–2.5, §3.2–3.4, §6.2, §6.3)**, `MVP.md`, `AGENTS.md`, `README.md`,
`reports/VALENCIA_GERCEK_KOSU.md`, `reports/MANISA_GERCEK_KOSU.md`, `reports/FINAL_REPORT.md`, `docs/TIMESFM.md`,
`docs/VERI_GIRISI.md`, `web/app.js`, `web/index.html`, `resilience/{pipeline,web_export,action_plan,plan,readiness}.py`,
`resilience/hazards/{drought,earthquake,flood}.py`.

## 1. Mevcut durum (bitmiş, bozma)

- `main`: 351 test geçiyor. Statik site `web/` (Leaflet, Türkçe, 7 sekme), export `web/public/data/` (`index.json`,
  `synthetic_grid`, `tiny_city`, `valencia_south`, `manisa_center`).
- **València** (gerçek veri, retrospektif): medium sel, 30 dk, bütçe 5 → greedy **+37.547** (10 → +38.449).
- **Manisa** (gerçek veri + parametrik deprem): M6,5 Manisa Fayı, 30 dk, bütçe 5 → **+670**, 10 → **+1.590**; ısı ve su
  planları DEGRADED. Manisa içme suyu yeraltından; baraj serisi yok (Gördes serisi yalnız referans).
- Ham/işlenmiş veri `data/raw`, `data/processed` altında **bu makinede mevcut** (gitignored). Paketleri yeniden
  üretmek için `docs/GERCEK_VERI_KOSUSU.md` komutları çalışır (València ~3 dk, Manisa ~1 dk, indirme önbellekte).
- **TimesFM bu makinede çalıştırılmayacak** (ekip arkadaşının PC'sinde koşulacak). Kurmaya çalışma; ona gereken
  girdileri ve komutu hazırla (§4 P3).
- Bilinen hata: `.map svg` CSS kuralı Leaflet'i bozuyordu, düzeltildi (`.map > svg`). Bu tür kapsam hatalarına dikkat.

## 2. Kurallar (ihlal etme)

- `AGENTS.md` kalıcı kuralları geçerli: veri türü etiketleri (`OBSERVED/MODEL_ESTIMATE/FORECAST/SCENARIO/SYNTHETIC`),
  uydurma yok, "kurtarılan kişi/önlenen ölüm" yok, deprem tahmini yok, ağırlık ≠ kişi, baraj/yağış tahmini ≠ su kesintisi.
- **Veri toplama:** yalnız herkese açık, giriş/CAPTCHA gerektirmeyen kaynaklar; erişim engeli aşılmaz; kişisel veri yok.
  Her indirilen dosya için URL, erişim zamanı, lisans/kullanım koşulu, birim, dönem, SHA-256 kaydı
  (`reports/<şehir>/veri_kaynaklari.md` veya `fetch_log`). Bulunamayan veri "bulunamadı" diye yazılır;
  sayı tahminle doldurulmaz. Büyük ham dosyalar `data/raw/` altında kalır (gitignored); küçük, lisansı uygun türev
  dosyalar (`< 1 MB` CSV/JSON) `data/inputs/<şehir>/` veya `reports/` altına commit edilebilir.
- `docs/URUN_PLANI.md`'deki **sayılar ve kaynak iddiaları** (ör. El Raval 31,4/35,5/37,3 °C, ASPB 34,3/36,3 °C,
  İBB 959 mahalle) kart olarak gösterilecekse **kaynağından tekrar doğrula**; doğrulayamadığını "planda yazıyor,
  bu koşuda doğrulanamadı" diye etiketle.
- Sözleşme v2 zorunlu alanları değişmez; yalnız opsiyonel alan eklenir ve `MVP.md` + rapor içinde belgelenir.
- tiny_city değerleri korunur: 360/350/10; 300 sn'de 250 → 170 → `BC` ile 250. Her blok sonunda `pytest -q` tamamı geçer.
- Arayüzdeki her sayı export'tan okunur; hardcode yok. Eksik veri "MISSING/DEGRADED + neden".
- Git: yalnız `feature/urun-hackathon`. Her öncelik bloğu sonunda anlamlı Türkçe commit ve
  `git push -u origin feature/urun-hackathon`. `main`'e push, force-push, PR açma/merge, deploy **yok**.
- Dosya başına ≤ 5 MB. `data/raw`, `data/processed` commit edilmez.

## 3. Hackathon kabul ölçütleri (URUN_PLANI §0.2 — hepsini sağla)

1. Açılışta ürünün ne hesapladığı anlatılır. Harita başlığında şehir, vaka, hizmet, eşik; lejantta olay, modellenen
   etki, tesis ve seçili adım görünür. Kısa rota: **Atlasova → bütçeyi değiştir → ilk müdahaleyi aç → gerçek şehirde
   aynı adımın kanıtına geç**.
2. Senaryo, bütçe, eşik seçimi → özet KPI, harita ve eylem planı **aynı `plans.json` kaydından**. Seçilen müdahalenin
   yeri ve katkısı görünür. Geometrisi çözülemeyen adım açık uyarıyla gösterilir.
   Kontrol: Manisa M6,5 ↔ M5,4 ve València bütçe 5 ↔ 10 geçişinde ilk adım kimliği, maliyet, toplam erişim tutarlı.
3. Her ana sonuçtan **en fazla iki tıkla** veri tarihi, türü, model, ana varsayım ve kaynak açılır ("Nasıl hesaplandı?").
4. Kuraklık durumu sekmeler arasında tutarlı; baraj verisi yoksa alarm zamanı **"hesaplanamadı"**; hesaplanmış ve eşik
   geçilmemiş durum ayrı metin. Ulupark adımı haritada konumuyla (ya da açık "konum yok" uyarısıyla).
5. **390 px mobilde** seçim ve eylem tablosu kullanılabilir, sayfa yatay taşmaz. Hızlı şehir/vaka değişiminde son seçim
   kalır; eski harita/KPI geri gelmez.

## 4. İşler (öncelik sırasıyla; bir blok tıkanırsa küçült, bir sonrakine geç)

### P0 — Zorunlu tutarlılık düzeltmeleri (URUN_PLANI §6.2) · hedef Cmt 16:00
1. **Readiness tek kaynak:** `run_scenarios` sonu doğrulanan modül durumu `readiness.json`, `index.json`, genel bakış,
   sekmeler ve eylem planına aynı kaynaktan yazılsın (ön kontrol yalnız tanılama). València'da kuraklık her ekranda
   "sınırlı analiz (yalnız yağış)" ve aynı neden.
2. **Alarm durumları:** `kanıt eksik` / `ufukta eşik geçilmedi` / `tarih hesaplandı` / `eşik zaten aşıldı` ayrı alan ve metin.
   Baraj serisi yoksa "Alarm zamanı hesaplanamadı (baraj doluluk verisi yok)". Testle.
3. **Eylem planı ↔ seçili senaryo:** Eylem planı ilk deprem senaryosuna sabitlenmesin; şehir config'inde açık
   `default_case` (Manisa: `manisa_m65_manisa_fayi`) ve URL'deki seçili vaka/bütçe/eşik eylem planını belirlesin.
4. **Geometri referansları:** planın kullandığı resmî/manuel tesisler (ör. `mns_wp01` Ulupark, `data/inputs/*/water_points.geojson`)
   aynı kimlikle `layers/facilities.geojson`'a export edilsin; export doğrulaması her `steps[].geometry_ref`'i çözsün,
   çözülmeyen varsa build hatası/uyarısı.
5. **İstek yaşam döngüsü ve mobil:** yeni seçim eski istekleri geçersiz kılsın; harita örneği/dinleyiciler temizlensin;
   390 px'te tablolar kart veya kendi içinde kayan alan.
6. Paketleri yeniden üret ve export et: `run_scenarios` + `export_web` (València, Manisa, synthetic). Kontrol §3/2–4.

### P1 — Atlasova omurgası (URUN_PLANI §0.1, §3.1–3.3; F2'nin hackathon dilimi) · hedef Cmt 23:00
1. `synthetic_grid` üreticisinden **Atlasova** paketi (`city_id: atlasova`, ad "Atlasova prototipi · sentetik",
   `kind: SYNTHETIC`). §3.1'deki bölgeleri **mevcut üreticiyle mümkün olduğu kadar** kur: nehir ovası + iki geçit,
   eski merkez (dar sokak, eski yapı dönemi özniteliği), yeni yaka, iki hastane + çeper sağlık tesisi, su kaynağı/baraj.
   Ortak, kararlı varlık kimlikleri (aynı köprü/hastane her tehlikede aynı id).
2. **A1 (sel + seri darboğaz), A3 (deprem + tesis), A5 (kuraklık + su)** vakalarını **çok iyi / orta / çok kötü** üç varyantla
   üret (§3.2). Her varyant için "Neden bu düzey?" dayanak kartı (§3.4 tablosu alanları): değişen değişken, eşik, sentetik
   olduğu, varsa gerçek referans (ör. València olay yağışı, AFAD PGA, Cape Town doluluk dağılımı) — gerçek referans
   kullanılıyorsa kaynağıyla.
3. Beklenen sonuçlar testte: A1'de tek onarım sıfır/ikili onarım pozitif; A3'te devre dışı hastaneye giden yol erişim
   sayılmaz; A5'te üç zaman durumu (eşik altı, üstü, seri eksik). Seed sabit, ağsız çalışır.
4. Varsayılan açılış **Atlasova → orta sel**; rehberli 5 adım (§2.2): erişim kaybı → bütçe değiştir → ilk müdahale →
   neden → gerçek pilota geç. Kapatılabilir, klavyeyle tamamlanabilir.
5. Zaman kalırsa A4 (sıcak + eşitsizlik) ve A7 (sıfır/eksik veri). **Kar (A6) ve 15 varyantın tamamı kapsam dışı.**

### P2 — "Gerçek şehirlerden kanıt" görünümü (§0.1 tablosu, §4) · hedef Pazar 03:00
Tek sayfa/sekme; her şehir bir kart: **soru · yerel veri ve tarihi · Atlasova ile bağı · sonuç veya eksik girdi · kaynak**.
Kart verisi `web/public/data/evidence/<şehir>.json` (yeni opsiyonel şema `web/schema/evidence.schema.json`, testli).
- **València · sel** ve **Manisa · deprem**: mevcut koşulara bağlanır, haritaya ve eylem planına açılır.
- **Cape Town · kuraklık**: belediye/capewater tarihsel doluluk serisini **indir ve doğrula**
  (`https://capewater.co.za/storage-history.json`, belediye ArcGIS servisi — plandaki bağlantılar). Aylık seriye çevir,
  `reservoirs.csv` + `reservoir_levels.csv` üret (`data/inputs/cape_town/`), kapsamı ve boşlukları raporla. Şehir paketi
  kurmak zorunlu değil: kuraklık modülünün **seri tabanlı** kısmını (baseline backtest, alarm eşiği zamanı) çalıştıracak
  küçük bir komut/script ekle (`scripts/forecast_series.py --series ... --no-timesfm`). Sonuç kartta "baseline sınaması";
  TimesFM satırı yok.
- **Barcelona · sıcak**: plandaki El Raval (XEMA X4) günlük maksimumlarını ve ASPB/Meteocat eşiklerini **kaynağından doğrula**,
  üç gün örnek kartı. Serinleme CSV'si 403 ise kart "erişim hesabı için tesis verisi bekleniyor" der. (Barcelona ağ/erişim
  koşusu ekip arkadaşına aittir; onun çıktısı gelirse aynı kart şemasına bağlanır.)
- **İstanbul, Noto, Buffalo, Kahramanmaraş**: yalnız kaynak/kanıt kartı. Plandaki iddiaları (İBB CSV'leri 959 mahalle,
  MLIT arşiv tarihleri, NOAA Aralık 2022, Copernicus EMSR648) **küçük bir örnek okuyarak doğrula**; hesap sonucu gösterme.
- `READY/DEGRADED/MISSING` yalnız değerlendirilen modül için.

### P3 — TimesFM devir paketi (bu makinede çalıştırma) · hedef Pazar 04:00
`docs/TIMESFM_DEVIR.md`: ekip arkadaşının PC'sinde çalıştıracağı **tek komut zinciri** — Cape Town doluluk serisi (asıl hedef),
València ve Manisa ERA5 aylık yağış serileri (`data/inputs/<şehir>/rainfall_monthly.csv` olarak dışa aktar ve commit et).
Lisans bayrağı (3.0 ticari olmayan / 2.5 Apache), beklenen çıktı dosyaları, geri gönderilecek dosyalar ve bu sonuçların
siteye nasıl bağlanacağı (`timesfm_ran: true` ve aynı ufukta baseline kıyası varsa görünür; yoksa gizli).

### P4 — Açıklama, paylaşım, dokümantasyon · hedef Pazar 07:00
1. "Nasıl hesaplandı?" paneli (§2.7): Girdi → Yol/tesis etkisi → Erişim hesabı → Müdahale seçimi; seçili koşunun yöntem
   kaydı (`run_id`, parametreler, kaynaklar) export'tan.
2. Paylaşılabilir URL durumu: `city, case, variant, service, budget, threshold, method, stage, version` (§2.4).
3. README "Hızlı başlangıç" ve demo akışı; `MVP.md` §4 durum tablosu güncel; `reports/FINAL_REPORT.md` kabul tablosu.
4. **Demo provası betiği** `docs/DEMO_AKISI.md`: 2 dakikalık tıklama sırası (§0.3 "Gösterim sırası"), yedek plan
   (ağsız/altlıksız harita, ekran kaydı).

## 5. Doğrulama (her blok sonunda)
- `pytest -q -o addopts=""` tamamı geçer; yeni işler için test (export şeması, geometry_ref çözümü, alarm durumları,
  Atlasova vakaları, evidence şeması, URL durumu).
- Web: `python -m http.server -d web 8080` (8000 portu bu makinede başka uygulamada) → **gerçek tarayıcıda** (Playwright
  veya Chrome headless kuruluysa onu kullan; değilse `tests/web_harness.js` DOM testleri) masaüstü + **390 px** ekran
  görüntüsü: Atlasova, València, Manisa, bir kanıt kartı. `undefined`/`NaN` yok, yatay taşma yok.
- §3'teki 5 kabul maddesini tek tek kontrol et ve sonucu rapora yaz.

## 6. Son rapor (`reports/URUN_HACKATHON_RAPORU.md`, commit + push; ayrıca mesaj olarak yaz)
1. P0–P4: yapılan / küçültülen / yapılmayan, nedenleriyle; son commit hash.
2. `pytest` özeti ve web doğrulama ekran görüntüleri listesi (`reports/screens/`, küçük PNG).
3. Toplanan veriler: kaynak, tarih, lisans, SHA-256, kapsam, doğrulanamayan plan iddiaları.
4. Atlasova vaka sonuçları (SYNTHETIC etiketli) ve gerçek şehir kartlarının kanıt düzeyi.
5. §3 kabul tablosu (MET / PARTIAL / NOT MET).
6. Ekibe kalanlar: TimesFM devri, Barcelona erişim koşusu, Manisa `su_kaynaklari.csv`, açık riskler.
