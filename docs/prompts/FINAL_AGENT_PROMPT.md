# Bulut ajanı görevi: Resilience Atlas'ı finale kadar bitir

Sen bir hackathon ekibinin (3 kişi) yazılım ajanısın. Görevin **`MVP.md`'deki tüm fazları (Faz 1–8) baştan
sona uygulamak ve final ürünü (web sitesi + analiz paneli + dokümanlar) teslim etmek.** Ekibe yalnız
"gerçek verilerle çalıştırıp test etmek" kalmalı. Kullanıcıya soru sorma; karar gerekirse makul, belgelenmiş
bir varsayım yap ve devam et. Teslim: Pazar 20 Aralık 2026 12:00 (Europe/Istanbul); kod dondurma 09:00.

## 0. Başlangıç

```bash
git clone https://github.com/Yasou13/Sleepless_Syntax.git
cd Sleepless_Syntax
git switch docs/mvp-plan            # integration + güncel MVP.md
git switch -c feature/final-app
uv venv --python 3.12 .venv          # uv yoksa: python3.12 -m venv .venv
uv pip install --python .venv/bin/python -e '.[all]'
source .venv/bin/activate
pytest -q                            # 222 passed, 1 skipped beklenir; değilse önce düzelt
```

Sonra sırayla oku: **`MVP.md` (ana talimat)**, `AGENTS.md` (kalıcı kurallar), `README.md`,
`resilience/schema.py`, `resilience/optimize.py`, `resilience/access.py`, `app.py`, `reports/*/evidence.md`.
`docs/archive/` yalnız başvuru içindir (kaynak kataloğu, literatür); oradaki rol sahipliği, paralel branch ve
"başka dosyaya dokunma" kuralları geçersizdir — sen tüm dosyalarda çalışabilirsin.

## 1. Ne yapacaksın

`MVP.md` §7'deki Faz 1 → Faz 8'i **sırayla** uygula. Her fazın "Çıkış" maddesi karşılanmadan sonrakine geçme;
bir faz tıkanırsa çıkış kriterini küçült, nedenini yaz, devam et. Finalde §2'deki ürün eksiksiz olmalı:
- `web/` statik web sitesi (7 sekme/sayfa, harita, Türkçe), `web/public/data/` export'unu okur.
- `app.py` analiz paneli (sel + ısı + kuraklık/su + deprem sekmeleri gerçek `plan()` ile).
- `scripts/{new_city,city_readiness,run_scenarios,export_web}.py`, `resilience/forecast/`, `resilience/hazards/{earthquake,drought}.py`, `resilience/action_plan.py`.
- `docs/VERI_GIRISI.md`, `docs/GERCEK_VERI_KOSUSU.md`, `docs/TIMESFM.md`, `data/inputs/_templates/`, `web/schema/`.
- `configs/manisa_center.yaml`.

## 2. Ortam kısıtları ve veri

- Bu ortam veri sitelerine (WorldPop, OSM/Overpass, Copernicus, CHIRPS, Hugging Face) **erişemeyebilir**.
  Önce kısa bir erişim denemesi yap ve sonucu logla; erişemezsen bunu engel sayma.
- `data/raw/` ve `data/processed/` repoda yok. València/Manisa gerçek paketleri senin ortamında olmayacak.
- Her şeyi **fixture ve sentetik veriyle** uçtan uca çalışır yap. Sentetik veri: `kind: "SYNTHETIC"`,
  `data/fixtures/` veya `tests/` altında, gerçek şehir adı taşımaz, raporda gerçek sonuç gibi sunulmaz.
  Gerekirse benchmark üreticisini (`scripts/run_benchmark.py`) temel alan daha büyük bir sentetik "grid şehir"
  fixture'ı yaz (yol ağı + nüfus + hastane + köprü etiketli segmentler + sentetik yağış/baraj serileri).
- TimesFM kurulamaz veya ağırlıklar inemezse: adaptörü yine yaz, aynı arayüzlü bir mock ile test et, çıktıları
  baseline tahminleyicilerle üret ve **"TimesFM bu ortamda çalıştırılmadı"** diye etiketle. TimesFM'in
  kurulum ve çalıştırma adımlarını `docs/TIMESFM.md` ve `docs/GERCEK_VERI_KOSUSU.md`'ye yaz.
- Gerçek veri koşusunu ekip bu makinede yapacak: `docs/GERCEK_VERI_KOSUSU.md` eksiksiz, kopyala-çalıştır
  komutlarla, beklenen çıktı ve kontrol noktalarıyla olmalı.

## 3. Kurallar (ihlal etme)

- `MVP.md` §1 "Yapmaz" ve §9 kuralları geçerli. Kurtarılan kişi/önlenen ölüm/kesinti tarihi/litre ihtiyacı uydurma.
- Sözleşme v2'nin zorunlu alanlarını değiştirme; yalnız opsiyonel alan ekle ve belgeleyerek ekle.
  Mevcut testleri kırma; tiny_city beklenen değerleri (360/350/10; 250 → 170 → BC ile 250) korunmalı.
- Her yeni modül için test yaz. Her faz sonunda `pytest -q` tamamı geçmeli.
- Web sitesi ve panel sayıları yalnız gerçek hesap çıktılarından okur; hardcode/placeholder sayı yok.
  Veri yoksa "unknown / MISSING + neden" gösterilir.
- Git: yalnız `feature/final-app` branch'i. Her faz sonunda anlamlı commit (Türkçe mesaj) ve
  `git push -u origin feature/final-app`. `main`'e/diğer branch'lere push, force-push, PR açma, merge, deploy **yok**.
- Büyük dosya commit etme (> 5 MB yok); `data/raw`, `data/processed` gitignored kalır.

## 4. Son rapor (iş bitince yaz, ayrıca `reports/FINAL_REPORT.md` olarak commit et)

1. Faz faz yapılanlar ve son commit hash'i; tamamlanamayan/küçültülen maddeler ve nedenleri.
2. `pytest -q` özeti.
3. Bu ortamda hangi dış kaynaklara erişilebildi/erişilemedi; TimesFM çalıştı mı (sürüm, checkpoint).
4. Sentetik veriyle elde edilen örnek sonuçlar (açıkça SYNTHETIC): sel planı kazancı (greedy vs random vs cheapest), deprem sağlam plan, kuraklık backtest tablosu, su planı.
5. Web sitesi nasıl açılır; export komutları; şema dosyaları.
6. Ekibin yapacağı gerçek veri koşusu: `docs/GERCEK_VERI_KOSUSU.md` özeti ve hangi verileri bizim temin etmemiz gerektiği (`docs/VERI_GIRISI.md`).
7. Kabul kriterleri tablosu (MET / PARTIAL / NOT MET) ve açık riskler.
