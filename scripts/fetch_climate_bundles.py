"""Fetch public climate evidence bundles for Valencia, Manisa, and Barcelona X4.

Outputs are cached under ignored data/raw and published as a compact, provenance-rich
JSON under web/public/data/climate_packs. No synthetic rows are generated.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urlencode, urljoin
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "web/public/data/climate_packs"
RAW = ROOT / "data/raw/climate_packs"
OPEN_METEO = "https://archive-api.open-meteo.com/v1/archive"
GLOFAS = "https://flood-api.open-meteo.com/v1/flood"
XEMA = "https://analisi.transparenciacatalunya.cat/resource/7bvh-jvq2.json"
CHJ_PAGE = "https://www.chj.es/es-es/medioambiente/estadoembalses/Paginas/Estadoembalses.aspx"


def get_json(url: str, timeout: int = 90):
    req = Request(url, headers={"User-Agent": "ResilienceAtlas/0.1 (open-data research)"})
    with urlopen(req, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def digest(obj) -> str:
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode()).hexdigest()


def openmeteo(point: dict, start: str, end: str):
    query = urlencode({"latitude": point["lat"], "longitude": point["lon"],
                       "start_date": start, "end_date": end,
                       "daily": "precipitation_sum,et0_fao_evapotranspiration,soil_moisture_0_to_7cm_mean",
                       "timezone": "UTC"})
    payload = get_json(f"{OPEN_METEO}?{query}")
    if payload.get("error"):
        raise ValueError(payload.get("reason", "Open-Meteo archive error"))
    daily = payload.get("daily", {})
    rows = []
    fields = ("precipitation_sum", "et0_fao_evapotranspiration", "soil_moisture_0_to_7cm_mean")
    for i, day in enumerate(daily.get("time", [])):
        rows.append({"date": day, **{f: (daily.get(f) or [None] * (i + 1))[i] for f in fields}})
    grouped = {}
    for row in rows:
        month = row["date"][:7]
        bucket = grouped.setdefault(month, {"days": 0, "precip": 0.0, "et0": 0.0, "soil": []})
        bucket["days"] += 1
        if row["precipitation_sum"] is not None:
            bucket["precip"] += row["precipitation_sum"]
        if row["et0_fao_evapotranspiration"] is not None:
            bucket["et0"] += row["et0_fao_evapotranspiration"]
        if row["soil_moisture_0_to_7cm_mean"] is not None:
            bucket["soil"].append(row["soil_moisture_0_to_7cm_mean"])
    monthly_covariates = [{"month": month, "days": value["days"],
                           "precipitation_mm": round(value["precip"], 2),
                           "et0_fao_mm": round(value["et0"], 2),
                           "soil_moisture_0_to_7cm_mean_m3m3": round(sum(value["soil"]) / len(value["soil"]), 5)
                           if value["soil"] else None}
                          for month, value in sorted(grouped.items())]
    return {"kind": "MODEL_ESTIMATE", "source": "Open-Meteo Historical Weather API / ERA5 reanalysis",
            "url": OPEN_METEO, "license": "CC BY 4.0; ERA5 Copernicus Climate Change Service",
            "version": "ERA5 archive response acquired at package timestamp", "source_sha256": digest(payload),
            "units": {"precipitation_sum": "mm/day", "et0_fao_evapotranspiration": "mm/day",
                      "soil_moisture_0_to_7cm_mean": "m³/m³"},
            "requested_point": point, "returned_point": {k: payload.get(k) for k in ("latitude", "longitude", "elevation")},
            "crs": "EPSG:4326", "resolution": payload.get("daily_units"), "period": [start, end], "rows": rows,
            "monthly_covariates": monthly_covariates,
            "monthly_units": {"precipitation_mm": "mm/month sum", "et0_fao_mm": "mm/month sum",
                              "soil_moisture_0_to_7cm_mean_m3m3": "m3/m3 monthly mean"},
            "limitations": ["ERA5/ERA5-Land reanalysis grid estimates, not local gauges or direct soil probes.",
                            "ET0 is reference evapotranspiration, not measured actual evapotranspiration.",
                            "Historical covariates are packaged; a forecast needs future covariate values and a covariate-capable model adapter."]}


def glofas(point: dict, start: str, end: str):
    query = urlencode({"latitude": point["lat"], "longitude": point["lon"], "start_date": start,
                       "end_date": end, "daily": "river_discharge", "timezone": "UTC"})
    payload = get_json(f"{GLOFAS}?{query}")
    if payload.get("error"):
        raise ValueError(payload.get("reason", "GloFAS API error"))
    daily = payload.get("daily", {})
    rows = [{"date": day, "river_discharge_m3s": (daily.get("river_discharge") or [None] * (i + 1))[i]}
            for i, day in enumerate(daily.get("time", []))]
    return {"kind": "MODEL_ESTIMATE", "source": "Open-Meteo Flood API / GloFAS", "url": GLOFAS,
            "license": "Open-Meteo CC BY 4.0; GloFAS/Copernicus attribution applies",
            "version": "GloFAS archive response acquired at package timestamp", "source_sha256": digest(payload),
            "units": {"river_discharge_m3s": "m³/s"}, "requested_point": point,
            "returned_point": {k: payload.get(k) for k in ("latitude", "longitude", "elevation")},
            "crs": "EPSG:4326", "resolution": payload.get("daily_units"),
            "period": [start, end], "rows": rows,
            "limitations": ["GloFAS is simulated discharge, not a river-gauge observation.",
                            "API snaps to its nearest river/grid; verify returned coordinates and river identity before interpretation."]}


def xema(start: str, end: str):
    params = {"$select": "data_lectura,valor,unitat,estat,nom_variable,codi_estacio,nom_estacio",
              "$where": f"codi_estacio='X4' AND codi_variable=1001 AND data_lectura >= '{start}T00:00:00' AND data_lectura <= '{end}T23:59:59'",
              "$order": "data_lectura", "$limit": "50000"}
    payload = get_json(f"{XEMA}?{urlencode(params)}")
    rows = [{"date": r.get("data_lectura", "")[:10], "tmax_c": float(r["valor"]),
             "unit": r.get("unitat"), "quality": r.get("estat")}
            for r in payload if r.get("valor") not in (None, "") and r.get("estat") == "Representatiu"]
    return {"kind": "OBSERVED", "source": "Servei Meteorològic de Catalunya (Meteocat), XEMA daily open dataset 7bvh-jvq2",
            "url": "https://analisi.transparenciacatalunya.cat/Medi-Ambient/Dades-meteorol-giques-di-ries-de-la-XEMA/7bvh-jvq2",
            "api_url": XEMA, "version": "dataset 7bvh-jvq2 queried at package timestamp",
            "source_sha256": digest(payload), "license": "Catalunya open data terms (SEE_TERMS_OF_USE)",
            "station": {"id": "X4", "name": "Barcelona - el Raval", "lat": 41.38386, "lon": 2.16774},
            "variable": "daily maximum air temperature (codi_variable=1001)", "units": "°C",
            "crs": "EPSG:4326", "resolution": "daily; fixed weather station point",
            "period_requested": [start, end], "period_observed": [rows[0]["date"], rows[-1]["date"]] if rows else None,
            "rows": rows, "limitations": ["Only records marked Representatiu are retained.",
                                             "Daily publication can lag the current date.",
                                             "34.3°C and 36.3°C are scenario test thresholds, not asserted official warning levels."]}


def _spanish_number(value: str) -> float:
    return float(value.replace(".", "").replace(",", "."))


def parse_chj_bulletin_text(text: str, bulletin_date: str):
    """Extract reservoir rows from the CHJ's digitally published weekly PDF text."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    number = re.compile(r"^-?\d[\d.]*,\d+$")
    rows = []
    for i in range(1, len(lines) - 3):
        if not (number.match(lines[i + 1]) and lines[i + 2].endswith("%") and number.match(lines[i + 3])):
            continue
        if not number.match(lines[i - 1]):
            continue
        try:
            volume, capacity = _spanish_number(lines[i - 1]), _spanish_number(lines[i + 1])
            fill_pct = _spanish_number(lines[i + 2].rstrip("%"))
            variation = _spanish_number(lines[i + 3])
        except ValueError:
            continue
        if capacity <= 0 or not 0 <= fill_pct <= 100:
            continue
        rows.append({"reservoir": lines[i], "date": bulletin_date, "volume_hm3": volume,
                     "capacity_hm3": capacity, "fill_pct": fill_pct, "weekly_change_hm3": variation})
    if not rows:
        raise ValueError("CHJ bulletin parsed but no reservoir rows matched expected columns")
    return rows


def chj_reservoir_snapshot():
    import requests
    page = requests.get(CHJ_PAGE, timeout=45)
    page.raise_for_status()
    links = re.findall(r"href=['\"]([^'\"]*ParteEmbalses[^'\"]*?(\d{8})\.pdf)['\"]", page.text, re.I)
    if not links:
        raise ValueError("CHJ page has no dated weekly bulletin PDF link")
    relative, stamp = max(links, key=lambda item: item[1])
    bulletin_url = urljoin(CHJ_PAGE, relative.replace(" ", "%20"))
    bulletin = requests.get(bulletin_url, timeout=45)
    bulletin.raise_for_status()
    try:
        import pymupdf
    except ImportError as exc:
        raise RuntimeError("Install the project climate/PDF optional dependencies to parse CHJ bulletins") from exc
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as pdf_file:
        pdf_file.write(bulletin.content)
        pdf_path = pdf_file.name
    try:
        with pymupdf.open(pdf_path) as document:
            text = "\n".join(page.get_text() for page in document)
    finally:
        os.unlink(pdf_path)
    bulletin_date = f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:8]}"
    rows = parse_chj_bulletin_text(text, bulletin_date)
    return {"kind": "OBSERVED", "source": "Confederacion Hidrografica del Jucar, weekly reservoir bulletin",
            "url": CHJ_PAGE, "bulletin_url": bulletin_url, "version": bulletin_date,
            "source_sha256": hashlib.sha256(bulletin.content).hexdigest(),
            "license": "CHJ links reuse terms to datos.gob.es legal notice; verify attribution for redistribution",
            "units": {"volume_hm3": "hm3", "capacity_hm3": "hm3", "fill_pct": "percent", "weekly_change_hm3": "hm3/week"},
            "crs": "not applicable (tabular reservoir values)", "resolution": "weekly bulletin; reservoir rows",
            "period": [bulletin_date, bulletin_date], "rows": rows,
            "limitations": ["Basin-wide storage snapshot; it does not establish which reservoirs supply Valencia city.",
                            "One bulletin is insufficient historical series for TimesFM training or backtesting.",
                            "No city-supply weighting or drought threshold is inferred."]}


def persist(package_id: str, result: dict, manifest: list):
    payload = {"id": package_id, "acquired_at": datetime.now(timezone.utc).isoformat(), **result}
    payload["sha256"] = digest(payload)
    (RAW / f"{package_id}.json").parent.mkdir(parents=True, exist_ok=True)
    (RAW / f"{package_id}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (OUT / f"{package_id}.json").write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n", encoding="utf-8")
    manifest.append({"id": package_id, "status": "available", "kind": result["kind"], "sha256": payload["sha256"],
                     "record_count": len(result.get("rows", [])), "period": result.get("period_observed") or result.get("period"),
                     "source": result["source"], "url": result.get("url"), "license": result["license"]})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", default="2009-01-01")
    parser.add_argument("--end", default=date.today().isoformat())
    parser.add_argument("--with-timesfm", action="store_true",
                        help="build monthly GloFAS+ERA5 handoffs and run TimesFM 2.5 xreg if installed")
    parser.add_argument("--reuse-existing", action="store_true",
                        help="reuse already acquired JSON packages instead of refetching them")
    args = parser.parse_args()
    date.fromisoformat(args.start); date.fromisoformat(args.end)
    OUT.mkdir(parents=True, exist_ok=True)
    status = {"schema_version": "1", "acquired_at": datetime.now(timezone.utc).isoformat(), "datasets": []}
    jobs = [
        ("valencia_jucar_reservoir_weekly", chj_reservoir_snapshot),
        ("valencia_jucar_era5", lambda: openmeteo({"name": "Valencia/Júcar screening point", "lat": 39.0, "lon": -0.8}, args.start, args.end)),
        ("manisa_gediz_era5", lambda: openmeteo({"name": "Manisa/Gediz screening point", "lat": 38.62, "lon": 27.43}, args.start, args.end)),
        ("valencia_jucar_glofas", lambda: glofas({"name": "Júcar screening point", "lat": 39.0, "lon": -0.8}, args.start, args.end)),
        ("manisa_gediz_glofas", lambda: glofas({"name": "Gediz screening point", "lat": 38.62, "lon": 27.43}, args.start, args.end)),
        ("barcelona_x4_tmax", lambda: xema(args.start, args.end)),
    ]
    for package_id, fetch in jobs:
        try:
            existing = OUT / f"{package_id}.json"
            if args.reuse_existing and existing.exists():
                cached = json.loads(existing.read_text(encoding="utf-8"))
                status["datasets"].append({"id": package_id, "status": "available", "kind": cached["kind"],
                                           "sha256": cached.get("sha256"), "record_count": len(cached.get("rows", [])),
                                           "period": cached.get("period_observed") or cached.get("period"),
                                           "source": cached.get("source"), "url": cached.get("url"),
                                           "license": cached.get("license"), "reused": True})
                continue
            result = fetch()
            persist(package_id, result, status["datasets"])
        except Exception as exc:
            status["datasets"].append({"id": package_id, "status": "failed", "kind": "MODEL_ESTIMATE" if "x4" not in package_id else "OBSERVED",
                                       "record_count": 0, "error": f"{type(exc).__name__}: {exc}"})
    if args.with_timesfm:
        from resilience.forecast.climate_handoff import build_climate_handoff
        status["analysis"] = []
        for city, flow_id in (("valencia", "valencia_jucar_glofas"), ("manisa", "manisa_gediz_glofas")):
            # Map package IDs explicitly so an absent input cannot be mistaken for a forecast.
            era5_id = "valencia_jucar_era5" if city == "valencia" else "manisa_gediz_era5"
            try:
                era5 = json.loads((OUT / f"{era5_id}.json").read_text(encoding="utf-8"))
                flow = json.loads((OUT / f"{flow_id}.json").read_text(encoding="utf-8"))
                result = build_climate_handoff(era5, flow)
                destination = OUT / f"{city}_timesfm_covariate_handoff.json"
                destination.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n", encoding="utf-8")
                analysis_status = "available" if result["readiness"] == "READY" else "model_unavailable"
                status["analysis"].append({"id": f"{city}_timesfm_covariate_handoff", "status": analysis_status,
                                           "kind": result["kind"], "path": destination.name,
                                           "history_count": result["history_count"],
                                           "reason": (result.get("model_status") or {}).get("reason")})
            except Exception as exc:
                status["analysis"].append({"id": f"{city}_timesfm_covariate_handoff", "status": "failed",
                                           "kind": "MODEL_ESTIMATE", "path": None,
                                           "error": f"{type(exc).__name__}: {exc}"})
    (OUT / "index.json").write_text(json.dumps(status, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (ROOT / "logs/climate_packs_status.json").write_text(json.dumps(status, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({"datasets": [{k: d.get(k) for k in ("id", "status", "record_count", "period", "error")} for d in status["datasets"]],
                      "analysis": status.get("analysis", [])}, ensure_ascii=False, indent=2))
    failed = any(d["status"] != "available" for d in status["datasets"])
    failed = failed or any(d["status"] != "available" for d in status.get("analysis", []))
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
