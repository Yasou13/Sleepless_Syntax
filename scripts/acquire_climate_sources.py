"""Acquire public weather and climate-space data, recording failures honestly."""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from resilience.sources.climate_facilities import save_climate_facilities
from resilience.sources.weather import fetch_forecast, fetch_historical_forecast

CITY_ID = "valencia_south"
LAT, LON = 39.435, -0.4


def _write_json(path: Path, payload: object) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    content = json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False)
    path.write_text(content + "\n", encoding="utf-8")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    acquired_at = datetime.now(timezone.utc).isoformat()
    status = {"schema_version": "2", "acquired_at": acquired_at, "city_id": CITY_ID, "datasets": []}
    jobs = [
        ("WX_FORECAST", ROOT / "reports/member2/forecast_sample.json", lambda: fetch_forecast(LAT, LON, 7)),
        ("WX_HISTORICAL_FORECAST", ROOT / "reports/member2/historical_forecast_2025-07-01_07.json",
         lambda: fetch_historical_forecast(LAT, LON, "2025-07-01", "2025-07-07")),
    ]
    for dataset_id, destination, fetcher in jobs:
        try:
            payload = fetcher()
            checksum = _write_json(destination, payload)
            status["datasets"].append({"id": dataset_id, "status": "available", "kind": payload["kind"],
                                        "path": destination.relative_to(ROOT).as_posix(), "sha256": checksum,
                                        "record_count": len(payload["daily"]), "error": None})
        except Exception as error:  # acquisition log must capture provider/network failures too
            status["datasets"].append({"id": dataset_id, "status": "missing", "kind": "FORECAST",
                                        "path": None, "sha256": None, "record_count": 0,
                                        "error": f"{type(error).__name__}: {error}"})
    facilities_path = ROOT / f"data/processed/{CITY_ID}/climate_facilities.geojson"
    raw_facilities_path = ROOT / "data/raw/climate_centres/catalog.csv"
    try:
        metadata = save_climate_facilities(facilities_path, raw_path=raw_facilities_path)
        status["datasets"].append({"id": "CLIMATE_CENTRES", "status": "available", "kind": "OBSERVED",
                                    "path": facilities_path.relative_to(ROOT).as_posix(),
                                    "sha256": hashlib.sha256(facilities_path.read_bytes()).hexdigest(),
                                    "raw_path": raw_facilities_path.relative_to(ROOT).as_posix(),
                                    "raw_sha256": metadata["source_csv_sha256"],
                                    "record_count": metadata["record_count"],
                                    "source_record_count": metadata["record_count_source"], "error": None})
    except Exception as error:
        status["datasets"].append({"id": "CLIMATE_CENTRES", "status": "missing", "kind": "OBSERVED",
                                    "path": None, "sha256": None, "record_count": 0,
                                    "error": f"{type(error).__name__}: {error}"})
    _write_json(ROOT / "logs/data_status.json", status)
    print(json.dumps({"acquired_at": acquired_at,
                      "datasets": [{"id": row["id"], "status": row["status"], "record_count": row["record_count"]}
                                   for row in status["datasets"]]}, ensure_ascii=False, indent=2))
    return 0 if all(row["status"] == "available" for row in status["datasets"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
