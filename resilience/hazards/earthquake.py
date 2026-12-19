"""AFAD/USGS geçmiş deprem kataloğundan yerel referans katmanı (v2)."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import math
import unicodedata
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from shapely.geometry import Point

from resilience.geo.preprocess import buffered_polygons, core_polygon, transformer
from resilience.schema import CRS_EXPORT, SCHEMA_VERSION, ContractError, write_json
from resilience.sources.city import load_config


CATALOG_SOURCES = {
    "afad": {
        "url": "https://deprem.afad.gov.tr/event-catalog",
        "license": "AFAD Deprem Dairesi atfı gerekli; açık lisans belirtilmemiştir.",
    },
    "usgs": {
        "url": "https://earthquake.usgs.gov/earthquakes/search/",
        "license": "USGS üretimi veriler ABD kamu malı; USGS atfı ve üçüncü taraf koşulları geçerli.",
    },
}
LIMITATIONS = [
    "Kaynak ve çıktı koordinatları EPSG:4326; derinlik km cinsinden.",
    "Yalnız verilen katalogdaki tarihsel episantr kayıtları; katalog dönemi ve tamlığı ayrıca doğrulanmalı.",
    "Büyüklük türleri kaynakta bildirildiği gibi korunur; eşik yalnız betimsel bir sayım parametresidir.",
    "Episantr noktaları yerel sarsıntı şiddeti, yol hasarı veya gelecek deprem tahmini göstermez.",
]


def _column_name(value: str) -> str:
    plain = unicodedata.normalize("NFKD", value.casefold().replace("ı", "i"))
    return "".join(c for c in plain if c.isascii() and c.isalnum())


def _event_date(value: str, local_zone: timezone | ZoneInfo) -> str:
    value = value.strip()
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        pass
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        # AFAD'ın yerel saatli tablo dışa aktarımında gün.ay.yıl biçimi de kullanılabilir.
        for fmt in ("%d.%m.%Y %H:%M:%S", "%d.%m.%Y %H:%M:%S.%f", "%d.%m.%Y"):
            try:
                parsed = datetime.strptime(value, fmt)
                if fmt == "%d.%m.%Y":
                    return parsed.date().isoformat()
                break
            except ValueError:
                continue
        else:
            raise ValueError("tarih geçersiz") from None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=local_zone)
    return parsed.astimezone(timezone.utc).isoformat()


def _finite_number(value: str) -> float:
    number = float(value.strip().replace(",", "."))
    if not math.isfinite(number):
        raise ValueError("sonlu sayı gerekli")
    return number


def _read_catalog(data: bytes, expected_format: str, kind: str, city_timezone: str
                  ) -> tuple[str, list[dict[str, Any]], int]:
    """CSV sütunlarını ortak alana çevirir; eksik/geçersiz satır katalog hatasıdır."""
    stream = io.StringIO(data.decode("utf-8-sig"), newline="")
    first_line = stream.readline()
    stream.seek(0)
    delimiter = ";" if ";" in first_line else ","
    reader = csv.reader(stream, delimiter=delimiter, strict=True)
    header = [_column_name(value) for value in next(reader, [])]
    if len(set(header)) != len(header):
        raise ValueError("CSV başlığında yinelenen sütun var")
    columns = set(header)

    def column(*aliases: str, required: bool = True) -> str | None:
        name = next((alias for alias in aliases if alias in columns), None)
        if required and name is None:
            raise ValueError(f"zorunlu CSV sütunu eksik: {aliases[0]}")
        return name

    latitude = column("latitude", "enlem", "lat")
    longitude = column("longitude", "boylam", "lon")
    magnitude = column("mag", "magnitude", "buyukluk")
    depth = column("depth", "depthkm", "derinlik", "derinlikkm")
    date_column = column("time", "date", "dateutc", "datets", "datetsi", "tarih", "tarihutc",
                         "tarihts", "tarihtsi")
    detected_format = "usgs" if magnitude == "mag" or date_column == "time" else "afad"
    if expected_format not in ("auto", detected_format):
        raise ValueError(f"CSV biçimi {detected_format}, config biçimi {expected_format}")
    event_id = column("id", "eventid", required=False)
    mag_type = column("magtype", "magnitudetype", "buyuklukturu", "tip", required=False)
    if detected_format == "afad" and mag_type is None:
        mag_type = column("type", required=False)
    local_zone = (ZoneInfo(city_timezone) if date_column in {"datets", "datetsi", "tarihts", "tarihtsi"}
                  else timezone.utc)

    events = []
    seen_ids: set[str] = set()
    skipped = 0
    for row in reader:
        if not any(value.strip() for value in row):
            continue
        try:
            values = dict(zip(header, row, strict=True))
            if "kind" in values and values["kind"].strip() != kind:
                raise ValueError("CSV kind etiketi config ile uyuşmuyor")
            # USGS type olay türüdür; AFAD Type ise büyüklük türüdür.
            if detected_format == "usgs" and values.get("type", "").strip().casefold() not in ("", "earthquake"):
                skipped += 1
                continue
            lat, lon = _finite_number(values[latitude]), _finite_number(values[longitude])
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                raise ValueError("WGS84 enlem/boylam aralık dışında")
            identifier = values.get(event_id, "").strip() or None
            if identifier is not None:
                if identifier in seen_ids:
                    raise ValueError(f"yinelenen olay kimliği: {identifier}")
                seen_ids.add(identifier)
            events.append({"event_id": identifier, "latitude": lat, "longitude": lon,
                           "magnitude": _finite_number(values[magnitude]),
                           "magnitude_type": values.get(mag_type, "").strip() or None,
                           "depth_km": _finite_number(values[depth]),
                           "date": _event_date(values[date_column], local_zone)})
        except (ValueError, OverflowError) as exc:
            raise ValueError(f"CSV satır {reader.line_num}: {exc}") from None
    if not events and not skipped:
        raise ValueError("katalog boş; olay dönemi ve kapsamı doğrulanamıyor")
    return detected_format, events, skipped


def build_earthquake_catalog(cfg: dict[str, Any]) -> dict[str, Any]:
    """Config'teki yerel CSV'den EPSG:4326 nokta katmanı ve katalog özeti üretir.

    Katalog yoksa/geçersizse MISSING, summary=null ve boş features döner.
    Geçerli katalogda AOI dışında kalan olaylar gerçek filtre sonucudur.
    """
    source = cfg.get("sources", {}).get("earthquake") or {}
    kind = source.get("kind", "OBSERVED")
    if kind not in ("OBSERVED", "SYNTHETIC"):
        raise ContractError("deprem kataloğu kind OBSERVED veya SYNTHETIC olmalı")
    expected_format = source.get("format", "auto")
    if expected_format not in ("auto", "afad", "usgs"):
        raise ContractError("deprem kataloğu format auto, afad veya usgs olmalı")
    threshold_value = cfg.get("earthquake", {}).get("magnitude_threshold", 4.0)
    if (isinstance(threshold_value, bool) or not isinstance(threshold_value, (float, int))
            or not math.isfinite(threshold_value)):
        raise ContractError("earthquake.magnitude_threshold sonlu olmalı")
    threshold = float(threshold_value)
    core = core_polygon(cfg)
    buffer_m, _ = buffered_polygons(cfg)
    metric_crs = cfg["metric_crs"]
    tr = transformer(CRS_EXPORT, metric_crs)

    filename = source.get("path")
    path = Path(cfg["paths"]["raw_dir"]) / filename if filename else None
    provenance = {
        "id": source.get("id", "earthquake_catalog"), "kind": kind,
        "url": source.get("url"), "version": source.get("version"),
        "license": source.get("license"), "units": "degrees, km, magnitude",
        "resolution": "epicenter points (catalog precision)", "crs": CRS_EXPORT,
        "path": str(path) if path is not None else None, "format": expected_format,
        "sha256": None, "status": "missing", "limitations": list(LIMITATIONS),
    }
    result = {
        "type": "FeatureCollection", "schema_version": SCHEMA_VERSION,
        "city_id": cfg["city_id"], "hazard_type": "earthquake", "layer_type": "historical_epicenters", "kind": kind,
        "source_kinds": [], "status": "MISSING", "real_data_status": "NOT MET",
        "reason": "Deprem kataloğu config'te tanımlı değil.", "provenance": provenance,
        "export_crs": CRS_EXPORT, "core_bbox": list(cfg["core_bbox"]),
        "buffer_m": cfg.get("buffer_m", 0), "metric_crs": metric_crs,
        "magnitude_threshold": threshold, "summary": None, "features": [],
    }
    if path is None:
        return result
    # Dosya içeriği ve SHA-256 aynı okunan baytlardan gelir.
    try:
        data = path.read_bytes()
        provenance["sha256"] = hashlib.sha256(data).hexdigest()
        detected_format, events, skipped = _read_catalog(data, expected_format, kind,
                                                         cfg.get("timezone", "Europe/Istanbul"))
    except FileNotFoundError:
        result["reason"] = f"Deprem kataloğu bulunamadı: {path}"
        return result
    except (OSError, ValueError, csv.Error) as exc:
        provenance["status"] = "failed"
        result["reason"] = f"Deprem kataloğu eksik veya geçersiz: {exc}"
        return result

    provenance.update(format=detected_format, status="provided")
    if kind == "OBSERVED":
        for key, value in CATALOG_SOURCES[detected_format].items():
            if provenance[key] is None:
                provenance[key] = value
    features = []
    for event in events:
        lon, lat = event["longitude"], event["latitude"]
        in_core = core.covers(Point(lon, lat))
        if not in_core:
            x, y = tr.transform(lon, lat)
            if not (math.isfinite(x) and math.isfinite(y) and buffer_m.covers(Point(x, y))):
                continue
        props = {**event, "kind": kind, "in_core": in_core}
        features.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [lon, lat]},
                         "properties": props})

    retained = [feature["properties"] for feature in features]
    core_count = sum(event["in_core"] for event in retained)
    result.update(
        source_kinds=[kind], status="READY" if kind == "OBSERVED" else "DEGRADED",
        real_data_status="UNVERIFIED" if kind == "OBSERVED" else "NOT MET",
        reason=None if kind == "OBSERVED" else "SYNTHETIC katalog; yalnız test gösterimi.",
        features=features,
        summary={
            "catalog_event_count": len(events), "excluded_non_earthquake_count": skipped,
            "event_count": len(retained), "core_event_count": core_count,
            "buffer_only_event_count": len(retained) - core_count,
            "outside_event_count": len(events) - len(retained),
            "max_magnitude": max((event["magnitude"] for event in retained), default=None),
            "events_at_or_above_threshold": sum(event["magnitude"] >= threshold for event in retained),
            "min_depth_km": min((event["depth_km"] for event in retained), default=None),
            "max_depth_km": max((event["depth_km"] for event in retained), default=None),
            "catalog_first_event_date": min((event["date"] for event in events), default=None),
            "catalog_last_event_date": max((event["date"] for event in events), default=None),
            "first_event_date": min((event["date"] for event in retained), default=None),
            "last_event_date": max((event["date"] for event in retained), default=None),
        },
    )
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--city", required=True)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(argv)
    result = build_earthquake_catalog(load_config(args.city))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    write_json(result, args.out)
    print(f"Deprem: {result['status']} / {result['real_data_status']} — {result['reason'] or args.out}")
    return int(result["status"] == "MISSING")


if __name__ == "__main__":
    raise SystemExit(main())
