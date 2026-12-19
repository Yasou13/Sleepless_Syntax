# Eski kişi bazlı bağımlılık listeleri (arşiv)

Bu dosyalar ilk paralel çalışma döneminden kalmadır ve artık kullanılmaz.
Tek kaynak `pyproject.toml` (bağımlılık aralıkları ve `geo`, `climate-ui`, `dev`, `all` ekstraları);
sabit sürümler tek kilit dosyasındadır: kökteki `requirements.txt` (`uv pip freeze`, Python 3.12, Linux).

```bash
uv pip install -e '.[all]'                     # aralıklarla
uv pip install -r requirements.txt -e .        # sabit sürümlerle (kilit)
```
