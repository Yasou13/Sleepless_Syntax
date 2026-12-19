"""Yerel su envanteri ve doluluk serisi (v2). Ağ/öngörü içermez.

Su kaynaklarının hizmet durumu kullanıcı beyanıdır. Şehir baraj doluluğu yalnız
serves_city=true barajların ortak ölçüm tarihindeki kapasite ağırlıklı oranıdır.
share_pct kaynak beyanı olarak korunur. Boş değerler bilinmeyendir ve doldurulmaz.
Katalog/seri dosyası eksik veya tümüyle geçersizse MISSING; kısmi hatalar, eksik
dönemler ve sentetik kaynaklar DEGRADED olarak raporlanır. Sıralama bozukluğu
bildirilir, yinelenen anahtarların tüm kayıtları dışlanır.

water.frequency aylık/haftalık/günlük (monthly/weekly/daily) seçilebilir; auto
yalnız tarih biçimi veya düzenli tarih dizisinden sıklık çıkarır. Boşluk konumları
ilk ve son gözlem arasındaki kesintisiz dönem aralıklarıdır. Eşik sayımı yalnız
eşik altı gözlem içeren farklı dönemleri sayar. Su kesintisi çıkarımı yapılmaz.
"""
from __future__ import annotations

import argparse
import calendar
import csv
import hashlib
import io
import math
import re
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from statistics import fmean
from typing import Any

from resilience.geo.preprocess import check_lonlat_bbox
from resilience.schema import CRS_EXPORT, SCHEMA_VERSION, ContractError, write_json
from resilience.sources.city import load_config


RESOURCE_COLUMNS = ("reservoir_id", "name", "type", "lon", "lat", "capacity_hm3",
                    "serves_city", "share_pct", "source")
LEVEL_COLUMNS = ("date", "reservoir_id", "volume_hm3", "source")
METRICS = {"fill_pct": ("%", "yüzde puan"), "volume_hm3": ("hm3", "hm3"), "level_m": ("m", "m")}
PERIOD_UNITS = {"monthly": "ay", "weekly": "hafta", "daily": "gün", "unknown": "gözlem"}
LIMITATIONS = [
    "Yerel olarak sağlanan kayıtlar; kaynak, kapsam ve hizmet ilişkisi ayrıca doğrulanmalı.",
    "Ortalama yalnız gözlenen değerlerden hesaplanır; eksik dönemler doldurulmaz.",
    "Kritik eşikler kullanıcı varsayımıdır; doluluk su kesintisi veya kuraklık tahmini değildir.",
]


def _issue(report: dict, line: int | None, code: str, message: str, level: str = "errors") -> None:
    report[level].append({"line": line, "code": code, "message": message})


def _read_csv(path: Path, required: tuple[str, ...], alternatives: tuple[str, ...] = ()
              ) -> tuple[list[tuple[int, dict[str, str]]], dict]:
    report = {"path": str(path), "status": "missing", "reason": None, "sha256": None,
              "rows_read": 0, "valid_rows": 0, "invalid_row_count": 0,
              "errors": [], "warnings": [], "notes": []}
    try:
        data = path.read_bytes()
        report["sha256"] = hashlib.sha256(data).hexdigest()
        stream = io.StringIO(data.decode("utf-8-sig"), newline="")
        delimiter = ";" if ";" in stream.readline() else ","
        stream.seek(0)
        reader = csv.reader(stream, delimiter=delimiter, strict=True)
        header = next(reader, [])
        missing = sorted(set(required) - set(header))
        if alternatives and not set(alternatives).intersection(header):
            missing.append(" veya ".join(alternatives))
        if missing:
            raise ValueError(f"zorunlu CSV sütunları eksik: {', '.join(missing)}")
        if len(header) != len(set(header)):
            raise ValueError("CSV başlığında yinelenen sütun var")
        rows = []
        for values in reader:
            if not values or (len(values) == 1 and not values[0].strip()):
                continue
            report["rows_read"] += 1
            if len(values) != len(header):
                _issue(report, reader.line_num, "column_count", "Satırın sütun sayısı başlıkla uyuşmuyor.")
                continue
            rows.append((reader.line_num, dict(zip(header, (value.strip() for value in values)))))
        if not report["rows_read"]:
            raise ValueError("CSV'de veri satırı yok")
        report["status"] = "provided"
        return rows, report
    except FileNotFoundError:
        report["reason"] = f"Beklenen dosya bulunamadı: {path}"
    except csv.Error as exc:
        report["status"] = "failed"
        report["reason"] = f"{path}: CSV okunamadı: {exc}"
        if reader.line_num > 1:
            report["rows_read"] += 1
        _issue(report, reader.line_num, "csv_invalid", report["reason"])
    except (OSError, ValueError) as exc:
        report["status"] = "failed"
        report["reason"] = f"{path}: {exc}"
        _issue(report, None, "file_invalid", report["reason"])
    return [], report


def _finish_report(report: dict, count: int) -> None:
    report["valid_rows"] = count
    report["invalid_row_count"] = report["rows_read"] - count
    if report["status"] == "provided" and not count:
        report.update(status="failed", reason=f"{report['path']}: geçerli veri satırı yok.")
    elif report["status"] == "provided" and report["invalid_row_count"]:
        report.update(status="partial", reason=f"{report['path']}: geçersiz satırlar dışlandı.")


def _number(row: dict, key: str, minimum: float | None = None, maximum: float | None = None,
            *, required: bool = False) -> float | None:
    value = row.get(key, "")
    if not value and not required:
        return None
    try:
        number = float(value.replace(",", "."))
    except ValueError:
        raise ValueError(f"{key}: sayısal değer gerekli") from None
    if (not math.isfinite(number) or (minimum is not None and number < minimum)
            or (maximum is not None and number > maximum)):
        raise ValueError(f"{key}: sonlu ve geçerli aralıkta olmalı")
    return number


def _source(row: dict, kind: str) -> str:
    source = row["source"]
    if not source:
        raise ValueError("source boş")
    if kind == "OBSERVED" and source.upper().startswith("SYNTHETIC"):
        raise ValueError("SYNTHETIC source OBSERVED olarak etiketlenemez")
    return source


def _inside(lon: float, lat: float, bbox: list[float]) -> bool:
    west, south, east, north = bbox
    return west <= lon <= east and south <= lat <= north


def _resources(rows: list, report: dict, cfg: dict, kind: str) -> dict[str, dict]:
    bounds = check_lonlat_bbox(cfg["water"].get("coordinate_bounds", [-180, -90, 180, 90]))
    core = check_lonlat_bbox(cfg["core_bbox"])
    counts = Counter(row["reservoir_id"] for _, row in rows)
    resources = {}
    for line, row in rows:
        try:
            identifier, name = row["reservoir_id"], row["name"]
            if not identifier or not name:
                raise ValueError("reservoir_id ve name zorunlu")
            if counts[identifier] > 1:
                raise ValueError(f"yinelenen reservoir_id: {identifier}")
            if row["type"] not in {"baraj", "kuyu_sahasi", "kaynak"}:
                raise ValueError("type baraj/kuyu_sahasi/kaynak olmalı")
            serves = row["serves_city"].lower()
            if serves not in {"true", "false", "unknown"}:
                raise ValueError("serves_city true/false/unknown olmalı")
            lon = _number(row, "lon", -180, 180, required=True)
            lat = _number(row, "lat", -90, 90, required=True)
            if not _inside(lon, lat, bounds):
                if _inside(lat, lon, bounds):
                    _issue(report, line, "coordinates_swapped", f"{identifier}: lon/lat yer değiştirmiş olabilir.", "warnings")
                raise ValueError("lon/lat beklenen coğrafi aralığın dışında")
            capacity = _number(row, "capacity_hm3", 0)
            share = _number(row, "share_pct", 0, 100)
            source = _source(row, kind)
            in_core = _inside(lon, lat, core)
            if not in_core:
                _issue(report, line, "outside_city_bbox", f"{identifier}: şehir core bbox dışında.", "notes")
            resources[identifier] = {"reservoir_id": identifier, "name": name, "type": row["type"],
                                     "lon": lon, "lat": lat, "capacity_hm3": capacity,
                                     "serves_city": serves, "share_pct": share, "source": source,
                                     "service_status": {"true": "hizmet veriyor (beyan)", "false": "hizmet vermiyor (beyan)",
                                                        "unknown": "doğrulanmadı"}[serves],
                                     "in_core": in_core, "kind": kind}
        except ValueError as exc:
            _issue(report, line, "invalid_resource", str(exc))
    _finish_report(report, len(resources))
    return resources


def _date(value: str) -> date:
    if not re.fullmatch(r"\d{4}-\d{2}(-\d{2})?", value):
        raise ValueError("date YYYY-MM-DD veya YYYY-MM olmalı")
    return date.fromisoformat(value + "-01" if len(value) == 7 else value)


def _measurements(rows: list, report: dict, resources: dict, kind: str) -> dict[str, list[dict]]:
    candidates = []
    last_date: dict[str, date] = {}
    # Yinelenen anahtarın geçerli/geçersiz değeri için rastgele seçim yapılmaz.
    counts = Counter((row["date"], row["reservoir_id"]) for _, row in rows)
    for line, row in rows:
        try:
            identifier, stamp = row["reservoir_id"], row["date"]
            if identifier not in resources:
                raise ValueError(f"eşleşmeyen reservoir_id: {identifier}")
            day = _date(stamp)
            if counts[(stamp, identifier)] > 1:
                raise ValueError(f"yinelenen (date, reservoir_id): {stamp}, {identifier}")
            source = _source(row, kind)
            fill = _number(row, "fill_pct", 0, 100)
            volume = _number(row, "volume_hm3", 0)
            level = _number(row, "level_m")
            resource = resources[identifier]
            if level is not None and (resource["type"] == "baraj" or fill is not None):
                raise ValueError("level_m baraj dışı kaynakta fill_pct yerine kullanılabilir")
            if fill is None and volume is None and level is None:
                raise ValueError("fill_pct, volume_hm3 veya level_m değeri gerekli")
            flags = []
            capacity = resource["capacity_hm3"]
            if fill is None and level is None and volume is not None:
                if capacity is None or capacity == 0:
                    flags.append("fill_pct_capacity_unavailable")
                else:
                    if volume > capacity:
                        raise ValueError("volume_hm3 kapasiteyi aşıyor; fill_pct hesaplanamaz")
                    fill = (volume / capacity) * 100
                    flags.append("fill_pct_from_volume_and_capacity")
            elif volume is not None and capacity is not None and volume > capacity:
                flags.append("volume_exceeds_capacity")
                _issue(report, line, "volume_exceeds_capacity", f"{identifier}: bildirilen hacim kapasiteyi aşıyor.", "warnings")
            if identifier in last_date and day < last_date[identifier]:
                _issue(report, line, "date_out_of_order", f"{identifier}: tarih sırası bozuk; seri tarih sırasına kondu.", "warnings")
            last_date[identifier] = day
            candidates.append((identifier, {"date": stamp, "fill_pct": fill, "volume_hm3": volume,
                                            "level_m": level, "source": source, "kind": kind, "flags": flags}))
        except ValueError as exc:
            _issue(report, line, "invalid_measurement", str(exc))
    series = defaultdict(list)
    for identifier, measurement in candidates:
        series[identifier].append(measurement)
    for values in series.values():
        values.sort(key=lambda item: (_date(item["date"]), item["date"]))
    _finish_report(report, len(candidates))
    return dict(series)


def _frequency(values: list[dict], configured: str) -> tuple[str, str]:
    stamps = [value["date"] for value in values]
    days = [_date(stamp) for stamp in stamps]
    if not days:
        return "unknown", "empty"
    if any(len(stamp) == 7 for stamp in stamps):
        return ("monthly", "date_precision") if configured in {"auto", "monthly"} else ("unknown", "incompatible_date_precision")
    if configured != "auto":
        return configured, "configured"
    if len(days) < 2:
        return "unknown", "insufficient_dates"
    unique_months = len({(d.year, d.month) for d in days}) == len(days)
    if unique_months and (len({d.day for d in days}) == 1 or all(d.day == calendar.monthrange(d.year, d.month)[1] for d in days)):
        return "monthly", "inferred"
    if len({d.weekday() for d in days}) == 1:
        return "weekly", "inferred"
    if any((b - a).days == 1 for a, b in zip(days, days[1:])):
        return "daily", "inferred"
    return "unknown", "irregular_dates"


def _period(day: date, frequency: str) -> int:
    if frequency == "monthly":
        return (day.year - 1) * 12 + day.month - 1
    if frequency == "weekly":
        return (day.toordinal() - 1) // 7
    return day.toordinal()


def _period_label(index: int, frequency: str) -> str:
    if frequency == "monthly":
        year, month = divmod(index, 12)
        return f"{year + 1:04d}-{month + 1:02d}"
    if frequency == "weekly":
        year, week, _ = date.fromordinal(index * 7 + 1).isocalendar()
        return f"{year:04d}-W{week:02d}"
    return date.fromordinal(index).isoformat()


def _quality(values: list[dict], configured: str) -> dict:
    frequency, basis = _frequency(values, configured)
    flags = []
    gaps = []
    missing = None
    if frequency == "unknown":
        flags.append("no_series" if not values else "frequency_unknown")
    else:
        periods = sorted({_period(_date(value["date"]), frequency) for value in values})
        if len(periods) < len(values):
            flags.append("multiple_observations_per_period")
        for previous, current in zip(periods, periods[1:]):
            if current - previous > 1:
                gaps.append({"start": _period_label(previous + 1, frequency),
                             "end": _period_label(current - 1, frequency), "count": current - previous - 1})
        missing = sum(gap["count"] for gap in gaps)
        if missing:
            flags.append("missing_periods")
    return {"series_length": len(values), "frequency": frequency, "frequency_basis": basis,
            "first_date": values[0]["date"] if values else None, "last_date": values[-1]["date"] if values else None,
            "missing_period_count": missing, "missing_month_count": missing if frequency == "monthly" else None,
            "missing_week_count": missing if frequency == "weekly" else None,
            "missing_day_count": missing if frequency == "daily" else None,
            "gaps": gaps if missing is not None else None, "flags": flags}


def _metric(values: list[dict], metric: str, frequency: str, threshold: float | None) -> dict:
    points = [(value["date"], value[metric]) for value in values if value[metric] is not None]
    unit, slope_unit = METRICS[metric]
    time_unit = PERIOD_UNITS[frequency] if frequency != "unknown" else "gün"
    flags = []
    result = {"unit": unit, "observation_count": len(points), "last_date": None, "last_value": None,
              "mean": None, "min": None, "max": None, "trend": {"slope": None, "unit": f"{slope_unit}/{time_unit}"},
              "threshold": None if threshold is None else {"value": threshold, "kind": "SCENARIO", "label": "varsayımsal"},
              "below_threshold_count": None, "below_threshold_count_unit": PERIOD_UNITS[frequency], "flags": flags}
    if threshold is None:
        flags.append("threshold_not_configured")
    if not points:
        flags.append("no_observations")
        return result
    numbers = [point[1] for point in points]
    if points[-1][0] != values[-1]["date"]:
        flags.append("latest_period_missing_metric")
    # Ölçekleme çok büyük sonlu girdilerde ortalama/eğim ara toplamının taşmasını önler.
    scale = max(abs(number) for number in numbers) or 1.0
    y = [number / scale for number in numbers]
    y_mean = fmean(y)
    result.update(last_date=points[-1][0], last_value=numbers[-1], mean=y_mean * scale,
                  min=min(numbers), max=max(numbers))
    x = [_period(_date(stamp), frequency) for stamp, _ in points]
    x_mean = fmean(x)
    denominator = sum((value - x_mean) ** 2 for value in x)
    if frequency == "unknown" and any(len(stamp) == 7 for stamp, _ in points):
        flags.append("trend_time_precision_unknown")
    elif denominator:
        slope = sum((a - x_mean) * (b - y_mean) for a, b in zip(x, y)) / denominator * scale
        if math.isfinite(slope):
            result["trend"]["slope"] = slope
        else:
            flags.append("trend_not_finite")
    else:
        flags.append("insufficient_distinct_periods_for_trend")
    if threshold is not None:
        result["below_threshold_count"] = len({(_period(_date(stamp), frequency) if frequency != "unknown" else stamp)
                                               for stamp, number in points if number < threshold})
    return result


def _city_summary(resources: list[dict]) -> dict:
    serving = [resource for resource in resources if resource["serves_city"] == "true"]
    dams = [resource for resource in serving if resource["type"] == "baraj"]
    result = {"serving_resource_ids": [r["reservoir_id"] for r in serving],
              "unverified_resource_ids": [r["reservoir_id"] for r in resources if r["serves_city"] == "unknown"],
              "not_serving_resource_ids": [r["reservoir_id"] for r in resources if r["serves_city"] == "false"],
              "reservoir_ids": [r["reservoir_id"] for r in dams], "fill_pct": None, "date": None,
              "method": "capacity_weighted_common_date", "flags": []}
    if not dams:
        result["flags"].append("no_serving_reservoirs")
        return result
    if any(r["capacity_hm3"] is None for r in dams):
        result["flags"].append("missing_capacity")
        return result
    if any(r["capacity_hm3"] == 0 for r in dams):
        result["flags"].append("nonpositive_capacity")
        return result
    # Aynı kaynak günü/dönemi birleştirilir; farklı tarihlerden doluluk alınmaz.
    series = [{row["date"]: row["fill_pct"] for row in r["series"] if row["fill_pct"] is not None} for r in dams]
    common = set.intersection(*(set(values) for values in series))
    if not common:
        result["flags"].append("no_common_fill_date")
        return result
    latest = max(common)
    if any(latest != max(values) for values in series):
        result["flags"].append("latest_common_date_is_older_than_some_series")
    max_capacity = max(r["capacity_hm3"] for r in dams)
    weights = [r["capacity_hm3"] / max_capacity for r in dams]
    result.update(date=latest, fill_pct=sum(weight * values[latest] for weight, values in zip(weights, series)) / sum(weights))
    return result


def load_water_resources(cfg: dict[str, Any]) -> dict[str, Any]:
    """İki yerel CSV'yi doğrular, kaynak serilerini, kalite ve şehir özetini döndürür."""
    water = cfg.get("water") or {}
    cfg = {**cfg, "water": water}
    kind = water.get("kind", "OBSERVED")
    frequency = water.get("frequency", "auto")
    if kind not in {"OBSERVED", "SYNTHETIC"} or frequency not in {"auto", "monthly", "weekly", "daily"}:
        raise ContractError("water.kind veya water.frequency geçersiz")
    thresholds = water.get("critical_thresholds") or {}
    if not isinstance(thresholds, dict):
        raise ContractError("water.critical_thresholds eşleme olmalı")
    for metric, threshold in thresholds.items():
        if (metric not in METRICS or (threshold is not None and
            (isinstance(threshold, bool) or not isinstance(threshold, (int, float)) or not math.isfinite(threshold)
             or (metric == "fill_pct" and not 0 <= threshold <= 100)
             or (metric == "volume_hm3" and threshold < 0)))):
            raise ContractError(f"water.critical_thresholds.{metric} geçersiz")

    raw = Path(cfg["paths"]["raw_dir"])
    resource_path = raw / (water.get("resources_path") or "su_kaynaklari.csv")
    levels_path = raw / (water.get("levels_path") or "baraj_doluluk.csv")
    resource_rows, resource_report = _read_csv(resource_path, RESOURCE_COLUMNS)
    resources = _resources(resource_rows, resource_report, cfg, kind)
    level_rows, level_report = _read_csv(levels_path, LEVEL_COLUMNS, ("fill_pct", "level_m"))
    series = _measurements(level_rows, level_report, resources, kind)
    validation = {"resources": resource_report, "levels": level_report}
    source_lists = {"resources": sorted({r["source"] for r in resources.values()}),
                    "levels": sorted({v["source"] for values in series.values() for v in values})}
    provenance = []
    for name, report in validation.items():
        metadata = water.get(f"{name}_metadata") or {}
        limitations = list(LIMITATIONS)
        if name == "resources":
            limitations.append("Konumlar EPSG:4326; share_pct kaynak beyanıdır.")
        if source_lists[name]:
            limitations.append("CSV source alanları: " + ", ".join(source_lists[name]))
        if report["reason"]:
            limitations.append(report["reason"])
        provenance.append({"id": f"water_{name}", "kind": kind, "path": report["path"],
                           "url": metadata.get("url"), "version": metadata.get("version"), "license": metadata.get("license"),
                           "units": "degrees, hm3, %" if name == "resources" else "%, hm3, m",
                           "resolution": "point" if name == "resources" else "source observation periods",
                           "crs": CRS_EXPORT if name == "resources" else None, "sha256": report["sha256"],
                           "status": report["status"], "sources": source_lists[name],
                           "limitations": limitations})

    output_resources = []
    for identifier, resource in sorted(resources.items()):
        values = series.get(identifier, [])
        quality = _quality(values, frequency)
        metrics = {metric: _metric(values, metric, quality["frequency"], thresholds.get(metric)) for metric in METRICS} if values else None
        output_resources.append({**resource, "series": values, "quality": quality, "metrics": metrics})
    missing = not resources or not series or any(r["status"] in {"missing", "failed"} for r in validation.values())
    city_summary = None if missing else _city_summary(output_resources)
    partial = any(r["status"] == "partial" for r in validation.values())
    if city_summary is not None and partial:
        city_summary["flags"].append("partial_input")
    degraded = (kind == "SYNTHETIC" or partial or any(r["warnings"] for r in validation.values())
                or any(r["quality"]["flags"] for r in output_resources)
                or bool(city_summary and city_summary["flags"]))
    reason = None
    if missing:
        reason = "; ".join(r["reason"] for r in validation.values() if r["reason"]) or "Geçerli su serisi yok."
    elif degraded:
        reason = "SYNTHETIC test verisi." if kind == "SYNTHETIC" else "Seri kalitesi veya CSV satırları eksik; ayrıntılar validation ve quality alanlarında."
    return {"schema_version": SCHEMA_VERSION, "city_id": cfg["city_id"], "kind": kind,
            "source_kinds": [kind] if resources or series else [], "sources": sorted(set(source_lists["resources"] + source_lists["levels"])),
            "status": "MISSING" if missing else "DEGRADED" if degraded else "READY",
            "real_data_status": "NOT MET" if missing or degraded else "UNVERIFIED", "reason": reason,
            "export_crs": CRS_EXPORT, "expected_paths": {"resources": str(resource_path), "levels": str(levels_path)},
            "provenance": provenance, "validation": validation, "resources": output_resources,
            "city_summary": city_summary,
            "critical_thresholds": thresholds, "limitations": list(LIMITATIONS)}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--city", required=True)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(argv)
    result = load_water_resources(load_config(args.city))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    write_json(result, args.out)
    print(f"Su: {result['status']} / {result['real_data_status']} — {result['reason'] or args.out}")
    return int(result["status"] == "MISSING")


if __name__ == "__main__":
    raise SystemExit(main())
