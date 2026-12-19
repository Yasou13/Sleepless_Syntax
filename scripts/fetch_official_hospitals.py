"""Fetch the official Generalitat Valenciana public-hospital locations (no API key).

Usage: python -m scripts.fetch_official_hospitals --city configs/valencia_south.yaml
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import requests

from resilience.sources.city import load_config
from resilience.sources.manifest import utc_now
from resilience.sources.official_hospitals import HOSPITALS_URL, hospitals_csv_to_geojson


def fetch(config_path: str | Path, *, csv_path: str | Path | None = None) -> Path:
    cfg = load_config(config_path)
    raw = Path(cfg["paths"]["raw_dir"]) / "hospitals"
    raw.mkdir(parents=True, exist_ok=True)
    source_csv = Path(csv_path) if csv_path else raw / "generalitat_hospitals.csv"
    if csv_path is None:
        response = requests.get(HOSPITALS_URL, timeout=int(cfg.get("http", {}).get("timeout_s", 120)))
        response.raise_for_status()
        if "text/csv" not in response.headers.get("Content-Type", "").lower():
            raise RuntimeError(f"Official hospital endpoint did not return CSV: {response.headers.get('Content-Type')}")
        source_csv.write_bytes(response.content)
    inputs = Path(cfg["paths"].get("inputs_dir") or Path(cfg["_root"]) / "data" / "inputs" / cfg["city_id"])
    output = inputs / "official_facilities.geojson"
    output.parent.mkdir(parents=True, exist_ok=True)
    fc = hospitals_csv_to_geojson(source_csv, city_id=cfg["city_id"], core_bbox=cfg["core_bbox"],
                                  buffer_m=float(cfg["buffer_m"]), metric_crs=cfg["metric_crs"],
                                  retrieved_at=utc_now(), output_path=output)
    print(f"[hospitals] {fc['metadata']['feature_count']} public hospitals -> {output}")
    return output


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--city", required=True, help="configs/<city>.yaml")
    parser.add_argument("--csv", type=Path, default=None, help="use a previously downloaded CSV")
    args = parser.parse_args(argv)
    fetch(args.city, csv_path=args.csv)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
