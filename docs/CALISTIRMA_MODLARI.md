# Çalıştırma modları (tek başlangıç belgesi, H03 + H09)

Kurulum bir kez:

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -e '.[all]'
source .venv/bin/activate
```

| Mod | Komut | Ne çalışır | Ne gerekir |
|---|---|---|---|
| 1. Ağsız statik site (final demo) | `python -m http.server -d web 8080` | Ana sayfa, panel, şehirler, öngörü, yöntem; hazır planlar | Yalnız repo. İnternet gerekmez; harita karoları yüklenmez, veri katmanları görünür. |
| 2. Yerel canlı motor | `python scripts/serve.py --port 8080 --preload` | Mod 1 + `/api/plan/live`, `/api/crew/live`, kuraklık politikası | Canlı yeniden hesap için şehir paketi: `data/processed/<şehir>/` (Atlasova her kurulumda var). Paketi olmayan şehir `/api/health` içinde `missing_package_cities` listesindedir; arayüz hazır planı açar. |
| 3. Tam gerçek veri koşusu | `docs/GERCEK_VERI_KOSUSU.md` adımları | WorldPop, OSM, CEMS, Landsat vb. indirilir; paketler ve `web/public/data/` yeniden üretilir | İnternet ve kaynak erişimi. Bulut ortamında bu kaynaklar engelli olabilir. |
| 4. Geliştirici aracı (Streamlit) | `RESILIENCE_DATA_MODE=fixture streamlit run app.py` | Model ve katman incelemesi için ayrı analiz paneli | Final demoda kullanılmaz; web sitesiyle aynı sonucu göstermesi garanti değildir. |

## Kontroller ayrı raporlanır

| Kontrol | Komut | Ağ | Not |
|---|---|---|---|
| Ağsız birim ve sözleşme testleri | `pytest` | Yok | Canlı API testleri ASGI üzerinden Atlasova ile koşar. |
| Gerçek veri testleri | `pytest` | Yok | Yerel gerçek şehir paketi yoksa `skipped` (ör. `test_barcelona_b2.py`). Paket varken tekrar koşun. |
| Karar akışı (DOM taklidi) | `pytest tests/test_decision_flow.py` | Yok | `node` gerekir. |
| Gerçek tarayıcı, çevrimdışı | `CHROME_PATH=<chromium> node tests/final_browser_check.cjs` | Engelli | Sonuç `reports/screens/final/final_browser_check.json`. |
| Paket kaydı güncel mi | `python scripts/build_package_registry.py` sonra `pytest tests/test_package_registry.py` | Yok | Veri değişince kayıt yeniden üretilmeli. |

CI tanımı `.github/workflows/ci.yml`. Üç grup ayrı iş olarak raporlanır:

- `offline`: `pytest`, paket kaydı güncel mi, çevrimdışı gerçek tarayıcı kontrolü.
- `live`: `scripts/serve.py` Atlasova paketiyle başlar, `tests/live_browser_check.cjs` koşar.
- `full_data`: yalnız elle (`workflow_dispatch`, `full_data=true`). Gerçek kaynaklara erişim ister; paket üretim adımları `docs/GERCEK_VERI_KOSUSU.md` içindedir ve bu iş onlar eklenene kadar bilerek başarısız olur.

CI bu çalışma ortamında koşturulmadı; ilk GitHub koşusunda sonuçlar kontrol edilmeli.
