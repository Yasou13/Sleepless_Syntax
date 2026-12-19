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

## Çalıştırma ve doğrulama

- Ortam: Python 3.13.2, Streamlit 1.68.0, pytest 9.2.0, Requests 2.34.2, pyproj 3.8.0, Shapely 2.2.0.
- Dashboard: `.venv\Scripts\python.exe -m streamlit run app.py`
- Test: `.venv\Scripts\python.exe -m pytest -q tests/test_weather.py tests/test_climate_facilities.py tests/test_heat.py tests/test_app_smoke.py` — **26 passed**.
- `README.md` documents environment setup, dashboard, tests and data refresh commands. `.gitignore` keeps raw CSV private to the checkout and permits the small AOI-filtered climate GeoJSON export.
- Combined project suite after Windows portability and fixture newline fixes: **96 passed** using Python 3.13, `PYTHONPATH` set to the repository root, and `.pytest-tmp` as pytest's base directory. The project metadata targets Python 3.11–3.12; Python 3.12 is not installed in this workspace.
- Veriyi yeniden edin: `.venv\Scripts\python.exe scripts/acquire_climate_sources.py` (ağ erişimi gerekir).

## Entegrasyon sınırı

Kişi 1'in şehir paketi kodu ve config'i ana dala entegre; ancak bu checkout'ta ham/işlenmiş València şehir verisi henüz indirilip üretilmedi. Kişi 3'ün erişim/optimizer modülü de henüz yok. Bu yüzden resmi nokta gerçek yaya grafına bağlanmadı, before/scenario/plan nüfus metrikleri üretilmedi ve bu değerler `unknown` gösteriliyor. Fixture planı València sonucu değildir.

## Git

`feature/climate-dashboard` dalı `origin/main` tabanında ve GitHub'da yayınlanmış durumda. Son değişikliklerin commit/push bilgisi Git geçmişinden doğrulanır. Ownership kontrolü yalnız komut bazında `safe.directory` parametresiyle geçildi; global Git ayarı değiştirilmedi.
