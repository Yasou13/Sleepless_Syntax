"""Monthly precipitation and reservoir series for the drought/water module.

Sources (each result carries kind, source, period, resolution):
- Open-Meteo Historical Weather API (ERA5 reanalysis, daily ``precipitation_sum``)
  aggregated to monthly totals. ERA5 is MODEL_ESTIMATE (reanalysis), not a gauge.
- ``rainfall_monthly.csv`` supplied by the user (e.g. CHIRPS area means exported
  by the team, or an official station series): ``month, precip_mm, source``.
- ``reservoirs.csv`` + ``reservoir_levels.csv`` (see docs/VERI_GIRISI.md).
"""
from __future__ import annotations

import csv
import json
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from resilience.schema import SOURCE_KINDS

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
LICENSE = "Open-Meteo CC BY 4.0 (ERA5: Copernicus Climate Change Service)"


class RainfallDataError(ValueError):
    """Input precipitation/reservoir data is missing or invalid."""


def monthly_from_openmeteo(payload: dict[str, Any], *, min_days: int = 28) -> dict[str, Any]:
    """Aggregate an Open-Meteo archive response (daily precipitation_sum) to months.

    Months with fewer than ``min_days`` valid days are dropped and listed.
    """
    daily = payload.get("daily") or {}
    times, values = daily.get("time"), daily.get("precipitation_sum")
    if not isinstance(times, list) or not isinstance(values, list) or len(times) != len(values):
        raise RainfallDataError("Open-Meteo response has no daily time/precipitation_sum arrays")
    sums: dict[str, float] = defaultdict(float)
    counts: dict[str, int] = defaultdict(int)
    for day, value in zip(times, values):
        month = str(day)[:7]
        if isinstance(value, (int, float)) and value >= 0:
            sums[month] += float(value)
            counts[month] += 1
    months = sorted(set(str(t)[:7] for t in times))
    incomplete = [m for m in months if counts[m] < min_days]
    rows = [{"month": m, "precip_mm": round(sums[m], 2)} for m in months if m not in incomplete]
    if not rows:
        raise RainfallDataError("no complete month in Open-Meteo response")
    return {
        "kind": "MODEL_ESTIMATE", "source": "open-meteo-archive-era5", "license": LICENSE,
        "latitude": payload.get("latitude"), "longitude": payload.get("longitude"),
        "resolution": "ERA5 grid cell (~25 km), daily sums aggregated to months",
        "period": [rows[0]["month"], rows[-1]["month"]], "units": "mm/month",
        "incomplete_months_dropped": incomplete, "rows": rows,
    }


def fetch_openmeteo_monthly(lat: float, lon: float, start: str, end: str, *, timeout: float = 30.0,
                            timezone_name: str = "UTC") -> dict[str, Any]:
    """Fetch daily ERA5 precipitation from Open-Meteo and aggregate to months."""
    if not -90 <= lat <= 90 or not -180 <= lon <= 180:
        raise ValueError("Latitude/longitude out of range")
    params = urlencode({"latitude": lat, "longitude": lon, "start_date": start, "end_date": end,
                        "daily": "precipitation_sum", "timezone": timezone_name, "precipitation_unit": "mm"})
    request = Request(f"{ARCHIVE_URL}?{params}", headers={"User-Agent": "ResilienceAtlas/0.1"})
    try:
        with urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RainfallDataError(f"Open-Meteo archive request failed: {exc}") from exc
    if payload.get("error"):
        raise RainfallDataError(str(payload.get("reason", "provider error")))
    return monthly_from_openmeteo(payload)


def _rows(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        raise RainfallDataError(f"file not found: {path}")
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def _kind(source: str) -> str:
    for k in ("SYNTHETIC", "MODEL_ESTIMATE", "FORECAST", "SCENARIO", "OBSERVED"):
        if k in source:
            return k
    return "OBSERVED"


def load_rainfall_csv(path: str | Path) -> dict[str, Any]:
    """``month (YYYY-MM), precip_mm, source`` -> monthly series."""
    path = Path(path)
    rows, sources = [], set()
    for i, row in enumerate(_rows(path), start=2):
        try:
            month = row["month"].strip()
            date.fromisoformat(month + "-01")
            value = float(row["precip_mm"])
        except (KeyError, ValueError) as exc:
            raise RainfallDataError(f"{path.name}:{i}: invalid row ({exc})") from None
        if value < 0:
            raise RainfallDataError(f"{path.name}:{i}: precip_mm < 0")
        rows.append({"month": month, "precip_mm": value})
        sources.add((row.get("source") or "unknown").strip())
    if not rows:
        raise RainfallDataError(f"{path.name}: empty")
    rows.sort(key=lambda r: r["month"])
    if len({r["month"] for r in rows}) != len(rows):
        raise RainfallDataError(f"{path.name}: duplicate months")
    kinds = sorted({_kind(s) for s in sources})
    return {"kind": "SYNTHETIC" if "SYNTHETIC" in kinds else kinds[0], "source": sorted(sources),
            "file": path.name, "units": "mm/month", "period": [rows[0]["month"], rows[-1]["month"]],
            "rows": rows}


def load_reservoirs(path: str | Path) -> list[dict[str, Any]]:
    out = []
    for i, row in enumerate(_rows(Path(path)), start=2):
        try:
            out.append({"reservoir_id": row["reservoir_id"].strip(), "name": row.get("name") or None,
                        "lon": float(row["lon"]), "lat": float(row["lat"]),
                        "capacity_hm3": float(row["capacity_hm3"]),
                        "serves_city": str(row.get("serves_city", "true")).strip().lower() in {"1", "true", "yes"},
                        "source": (row.get("source") or "unknown").strip()})
        except (KeyError, ValueError) as exc:
            raise RainfallDataError(f"reservoirs.csv:{i}: invalid row ({exc})") from None
        if out[-1]["capacity_hm3"] <= 0:
            raise RainfallDataError(f"reservoirs.csv:{i}: capacity_hm3 must be > 0")
    return out


def load_reservoir_levels(path: str | Path, reservoirs: list[dict[str, Any]]) -> dict[str, Any]:
    """Capacity-weighted mean fill % of the reservoirs serving the city, per month.

    A month is kept only if every serving reservoir has a value (no gap filling).
    ``fill_pct`` is used directly; otherwise ``volume_hm3 / capacity_hm3``.
    """
    serving = {r["reservoir_id"]: r for r in reservoirs if r["serves_city"]}
    if not serving:
        raise RainfallDataError("no reservoir with serves_city=true")
    by_month: dict[str, dict[str, float]] = defaultdict(dict)
    sources = set()
    for i, row in enumerate(_rows(Path(path)), start=2):
        rid = (row.get("reservoir_id") or "").strip()
        if rid not in serving:
            continue
        try:
            month = row["date"].strip()[:7]
            date.fromisoformat(month + "-01")
            if row.get("fill_pct") not in (None, ""):
                pct = float(row["fill_pct"])
            else:
                pct = 100 * float(row["volume_hm3"]) / serving[rid]["capacity_hm3"]
        except (KeyError, ValueError) as exc:
            raise RainfallDataError(f"reservoir_levels.csv:{i}: invalid row ({exc})") from None
        if not 0 <= pct <= 100:
            raise RainfallDataError(f"reservoir_levels.csv:{i}: fill outside 0-100%")
        by_month[month][rid] = pct  # last value in a month wins (weekly -> monthly)
        sources.add((row.get("source") or "unknown").strip())
    total_cap = sum(r["capacity_hm3"] for r in serving.values())
    rows, skipped = [], []
    for month in sorted(by_month):
        values = by_month[month]
        if set(values) != set(serving):
            skipped.append(month)
            continue
        pct = sum(values[rid] * serving[rid]["capacity_hm3"] for rid in serving) / total_cap
        rows.append({"month": month, "fill_pct": round(pct, 3)})
    if not rows:
        raise RainfallDataError("no month with values for every serving reservoir")
    kinds = sorted({_kind(s) for s in sources})
    return {"kind": "SYNTHETIC" if "SYNTHETIC" in kinds else kinds[0], "source": sorted(sources),
            "units": "% of capacity (capacity-weighted mean)", "reservoir_ids": sorted(serving),
            "total_capacity_hm3": total_cap, "months_skipped_incomplete": skipped,
            "period": [rows[0]["month"], rows[-1]["month"]], "rows": rows}
