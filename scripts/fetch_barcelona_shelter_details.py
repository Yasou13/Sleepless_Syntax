"""B1 için kayıt bazlı kamuya açık belediye sayfalarını ham cache'e alır."""
from __future__ import annotations

import argparse
import hashlib
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from resilience.schema import read_json, write_json
from resilience.sources.barcelona_shelters import detail_url, select_rows, parse_detail
from resilience.sources.manifest import sha256_file, utc_now


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--city", type=Path, default=Path("configs/barcelona_ciutat_vella.yaml"))
    args = parser.parse_args()
    cfg = yaml.safe_load(args.city.read_text(encoding="utf-8"))
    raw = Path(cfg["paths"]["raw_dir"])
    cache = raw / "b1_details"
    cache.mkdir(parents=True, exist_ok=True)
    reports = Path(cfg["paths"]["reports_dir"])
    out = reports / "b1_detail_fetch_log.json"
    supplements_path = reports / "b1_supplemental_links.json"
    supplements = read_json(supplements_path) if supplements_path.exists() else {}
    previous = {entry["url"]: entry for entry in read_json(out)} if out.exists() else {}
    rows, _ = select_rows(raw / "b1_catalonia_shelters.csv", cfg)
    urls = sorted({url for item in rows if (url := detail_url(item["row"], supplements))})
    # En fazla üç eşzamanlı, saniyede en fazla iki yeni istek. 429'da dur; 403'ü yeniden deneme.
    lock, stopped = threading.Lock(), threading.Event()
    last_start = 0.0

    def fetch(url: str) -> dict:
        nonlocal last_start
        name = hashlib.sha256(url.encode()).hexdigest()[:20] + ".html"
        path = cache / name
        record = {"source_id": "bcn_shelter_detail", "url": url, "time_utc": utc_now(),
                  "http_status": None, "status": "failed", "path": None,
                  "bytes": None, "sha256": None, "error": None}
        try:
            if url in previous and (previous[url]["status"] == "failed" or
                    path.exists() and previous[url].get("sha256") == sha256_file(path)):
                return previous[url]
            if path.exists():
                record["status"] = "cached"
            else:
                with lock:
                    if stopped.is_set():
                        raise RuntimeError("429 sonrası diğer istekler durduruldu")
                    time.sleep(max(0, 0.5 - (time.monotonic() - last_start)))
                    last_start = time.monotonic()
                response = requests.get(url, timeout=25)
                record.update(http_status=response.status_code, final_url=response.url, time_utc=utc_now())
                if response.status_code == 429:
                    stopped.set()
                response.raise_for_status()
                if "text/html" not in response.headers.get("Content-Type", "") or not parse_detail(response.text)["detail_title"]:
                    raise ValueError("Geçerli belediye tesis sayfası değil")
                path.write_bytes(response.content)
                record["status"] = "downloaded"
            record.update(path=path.as_posix(), bytes=path.stat().st_size, sha256=sha256_file(path))
        except (OSError, ValueError, RuntimeError, requests.RequestException) as exc:
            record.update(status="failed", error=str(exc))
        return record

    with ThreadPoolExecutor(max_workers=3) as pool:
        entries = list(pool.map(fetch, urls))
    write_json(entries, out)
    print(f"{len(entries)} URL; {sum(e['status'] != 'failed' for e in entries)} başarılı/cache; {out}")


if __name__ == "__main__":
    main()
