# Sleepless_Syntax — Resilience Atlas

Afet/iklim senaryolarında temel hizmet erişimini analiz eden ve sabit bütçeyle müdahale planlayan karar destek prototipi. Operasyonel acil durum navigasyonu değildir.

## Kurulum

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -e '.[geo,dev]'
source .venv/bin/activate
```

## Şehir paketi (kişi 1)

```python
from resilience.sources.city import load_city, load_flood_scenario

city = load_city("data/fixtures/tiny_city")          # SYNTHETIC fixture
flood = load_flood_scenario("data/fixtures/tiny_city/hazards/flood/tiny_flood.json", city)
```

- Sözleşme ve doğrulama: `resilience/schema.py` (v2)
- Fixture'ı yeniden üret: `python scripts/make_tiny_city.py`
- Testler: `pytest -q tests/test_contract.py`
