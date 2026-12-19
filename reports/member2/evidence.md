# Kişi 2 — uygulama kanıtı

## Teslim edilenler

- Open-Meteo Forecast ve Historical Forecast adaptörleri: günlük sıcaklık/yağış alanı ve birim doğrulaması, timeout, bir retry, bir saatlik cache ve eski cache'i stale olarak sunma.
- Isı senaryosu contract v2 adapter'ı. Sentetik fixture ve gerçek forecast girdisi açık provenance etiketleriyle ayrılıyor; üretilen ağırlık sağlık riski veya insan sayısı değildir.
- Streamlit Türkçe dashboard: hava kaynağı modu, senaryo günü, eşik/alpha, erişim eşikleri ve bütçe kontrolleri; veri/optimizer yoksa metrikler `unknown`.
- Generalitat Valenciana resmi iklim alanları CSV adapter'ı: TLS doğrulaması açık, EPSG:25830'dan EPSG:4326'ya dönüştürme, core AOI + 3 km buffer filtrelemesi. Telefon/e-posta işlenmiş çıktıya alınmıyor.
- Ham CSV `data/raw/climate_centres/catalog.csv`; filtreli çıktı `data/processed/valencia_south/climate_facilities.geojson`.

## Veri edinimi (2026-12-18 UTC)

`.venv\Scripts\python.exe scripts/acquire_climate_sources.py` çalıştırıldı. Hava Forecast ve Historical Forecast endpoint'leri yedişer gün döndürdü. Arşiv tarihsel gözlem veya tahmin doğruluğu değerlendirmesi değildir. Güncel forecast grid noktası (39.459038, -0.45223618); model adı ve tahmin yayın zamanı yanıtla doğrulanmadığından `unknown`.

Resmi Generalitat kataloğu CSV'si başarıyla indirildi: kaynak 24 kayıt, sabit València güney bbox'ı ve 3 km metrik buffer içinde 1 kayıt. Dışarıda 23, koordinat hatası 0. Kayıt Museu de les Ciències (tesis id 14); zaman çizelgesi 2026 yaz sezonunu listeliyor. Bu kayıt bugünkü açıklık durumunu, kapasiteyi veya hizmeti kanıtlamaz. Nokta henüz walk graph'a snap edilmedi. Ham CSV ve GeoJSON SHA-256 değerleri `logs/data_status.json` ve `reports/member2/sources.json` içinde.

## Yerel şehir paketi smoke testi (2026-12-19 UTC)

GitHub `main`'de bulunan AOI03 Horta Sud değişikliğiyle `.venv\Scripts\python.exe scripts/fetch_data.py --city configs/valencia_south.yaml` ve ardından `build_city.py` Windows üzerinde çalıştırıldı. WorldPop (92.6 MB), OSM drive/walk/POI ve CEMS AOI03 GRA v2 indirildi; şehir paketi `data/processed/valencia_south/` altında üretildi ve loader doğrulamasından geçti. `data/raw/` ve `data/processed/` gitignored; ekip üyeleri kendi makinelerinde komutları çalıştırmalı.

QC: core MODEL_ESTIMATE nüfusu 712,273 kişi; drive snap 711,426, walk snap 712,245. Drive `too_far` nüfusu 847, walk `too_far` 27.6 kişidir. Erişim modelinde bunlar **unmapped** sayılmalıdır; mapped nüfustan çıkarılıp unreachable/inaccessible olarak raporlanmamalı. `CityBundle.population_summary()` bu sözleşmeyi uygular (`unmapped_pop = total_pop - mapped_pop`). Pakette 32 hastane ve 183 OSM cooling candidate var. Bu değerler OSM snapshot'ı ve 2025 nüfus modeline bağlıdır.

## Çalıştırma ve doğrulama

- Ortam: Python 3.13.2, Streamlit 1.68.0, pytest 9.2.0, Requests 2.34.2, pyproj 3.8.0, Shapely 2.2.0.
- Dashboard: `.venv\Scripts\python.exe -m streamlit run app.py`
- Test: `.venv\Scripts\python.exe -m pytest -q tests/test_weather.py tests/test_climate_facilities.py tests/test_heat.py tests/test_app_smoke.py` — **26 passed**.
- `README.md` documents environment setup, dashboard, tests and data refresh commands. `.gitignore` keeps raw CSV private to the checkout and permits the small AOI-filtered climate GeoJSON export.
- Combined project suite after Windows portability and fixture newline fixes: **96 passed** using Python 3.13, `PYTHONPATH` set to the repository root, and `.pytest-tmp` as pytest's base directory. The project metadata targets Python 3.11–3.12; Python 3.12 is not installed in this workspace.
- Veriyi yeniden edin: `.venv\Scripts\python.exe scripts/acquire_climate_sources.py` (ağ erişimi gerekir).

## Optimizer integration and local data run

The current main branch integrates the optimizer and result helpers. The heat plan calls `plan()` with the in-memory combined official-center/OSM-candidate list; flood uses the restoration flow. Official center availability remains `unknown`, and unknown facilities are excluded from existing-center baseline access.

Local Valencia readiness and scenario runs completed on 2026-12-19. A medium CEMS flood scenario and the 2025-07-01 to 07 Historical Forecast archive produced heat and flood plans. Results, limitations and the drought network blocker are recorded in `reports/FINAL_REPORT.md` section 9. Raw/processed data remain ignored; a compact source-tagged web export was generated.


## Post-PR #10 local run

The latest main integration was rerun against the local Valencia package. Readiness: heat DEGRADED with uniform weights because no cell-level thermal/vulnerability input is present; greening, earthquake and drought are MISSING. Flood (medium) and heat plans plus a schema-validated web export were regenerated. The complete suite passed 295 tests. Exact figures and command lines are in `reports/FINAL_REPORT.md` section 9. The heat baseline excludes the official center while its availability is unknown; candidate centers are hypothetical and uncapacitated.
