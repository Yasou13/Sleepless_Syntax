"""Belgeli serinleme tesisleri: yerel Point GeoJSON, doğrulama ve snap raporu."""

from __future__ import annotations

import math
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

from shapely.geometry import Point

from resilience.geo.preprocess import snap_points
from resilience.schema import ContractError, Facility, NETWORKS, read_json
from resilience.sources.manifest import sha256_file


def _text(props: dict, key: str) -> str:
    value = props.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key} zorunlu")
    return value.strip()


def _number(value: Any, *, positive: bool = False) -> float | None:
    if value is None or value == "":
        return None
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or not math.isfinite(value) or value < 0 or (positive and value == 0)):
        raise ValueError("Sonlu, geçerli sayısal değer gerekli")
    return float(value)


def load_official_facilities(path: str | Path, *, graphs: dict | None = None,
                             metric_crs: str, snap_max_m: dict, buffered_aoi=None,
                             synthetic: bool = False) -> tuple[list[Facility], dict]:
    """Belgesiz kayıtları karantinaya alır; geçerli ama eşlenemeyenleri korur.

    Kaynak ve çalışma saatleri v2 Facility alanlarının dışında olduğu için
    kayıt bazlı raporda, v2 temel tesis alanları ise paket içinde saklanır.
    """
    path = Path(path)
    report = {"path": path.name, "status": "MISSING", "reason": None,
              "sha256": None, "rows_read": 0, "valid_rows": 0, "invalid_rows": 0,
              "kind": "SYNTHETIC" if synthetic else "SCENARIO", "source_kinds": [],
              "walk_mapped": None, "walk_unmapped": None, "errors": [], "records": []}
    try:
        report["sha256"] = sha256_file(path)
        doc = read_json(path)
        if not isinstance(doc, dict) or doc.get("type") != "FeatureCollection" or not isinstance(doc.get("features"), list):
            raise ValueError("FeatureCollection ve features listesi gerekli")
        if "crs" in doc and doc["crs"] != {"type": "name", "properties": {"name": "EPSG:4326"}}:
            raise ValueError("Koordinatlar EPSG:4326 olmalı")
        features = doc["features"]
    except FileNotFoundError:
        report["reason"] = "Resmî tesis dosyası yok."
        return [], report
    except (OSError, ValueError, ContractError) as exc:
        report["reason"] = str(exc)
        report["errors"].append({"index": None, "facility_id": None, "reason": str(exc)})
        return [], report

    report["rows_read"] = len(features)
    identifiers = Counter(str(f.get("properties", {}).get("facility_id", "")).strip()
                          for f in features if isinstance(f, dict) and isinstance(f.get("properties"), dict))
    accepted = []
    for index, feature in enumerate(features):
        identifier = None
        try:
            if not isinstance(feature, dict) or feature.get("type") != "Feature":
                raise ValueError("Feature gerekli")
            props = feature.get("properties")
            if not isinstance(props, dict):
                raise ValueError("properties gerekli")
            identifier = _text(props, "facility_id")
            if identifiers[identifier] > 1:
                raise ValueError("facility_id yineleniyor; tüm tekrarlar dışlandı")
            ftype = _text(props, "type")
            if ftype not in {"cooling_existing", "cooling_candidate"}:
                raise ValueError("type cooling_existing veya cooling_candidate olmalı")
            kind = ("SYNTHETIC" if synthetic else "OBSERVED" if ftype == "cooling_existing" else "SCENARIO")
            if props.get("kind", kind) != kind or (synthetic and props.get("kind") != kind):
                raise ValueError("Veri türü geçersiz")
            availability = _text(props, "availability")
            if availability != ("observed" if ftype == "cooling_existing" else "assumed"):
                raise ValueError("Mevcut tesis belgeli observed, aday tesis varsayımsal assumed olmalı")
            accessibility = _text(props, "accessibility")
            source = _text(props, "source")
            source_date = _text(props, "source_date")
            if date.fromisoformat(source_date).isoformat() != source_date:
                raise ValueError("source_date YYYY-MM-DD biçiminde olmalı")
            geometry = feature.get("geometry")
            if not isinstance(geometry, dict) or geometry.get("type") != "Point":
                raise ValueError("Point geometri gerekli")
            xy = geometry.get("coordinates")
            if (not isinstance(xy, list) or len(xy) != 2 or any(isinstance(x, bool) or
                    not isinstance(x, (int, float)) or not math.isfinite(x) for x in xy)):
                raise ValueError("İki sonlu koordinat gerekli")
            lon, lat = xy
            if not (-180 <= lon <= 180 and -90 <= lat <= 90):
                raise ValueError("Koordinat EPSG:4326 derece aralığı dışında")
            if buffered_aoi is not None and not buffered_aoi.covers(Point(lon, lat)):
                raise ValueError("Tesis çekirdek AOI + tampon kapsamı dışında")
            capacity = _number(props.get("capacity"))
            cost = _number(props.get("cost_units"), positive=True)
            if ftype == "cooling_candidate" and cost is None:
                raise ValueError("Belgeli senaryo adayı için cost_units gerekli")
            name = props.get("name")
            if name is not None and not isinstance(name, str):
                raise ValueError("name metin veya null olmalı")
            schedule = {key: props.get(key) for key in ("active_season", "days", "hours")}
            for key, value in schedule.items():
                if value is not None and not (isinstance(value, str) or
                        isinstance(value, list) and all(isinstance(s, str) for s in value)):
                    raise ValueError(f"{key} metin, metin listesi veya null olmalı")
            facility = Facility(identifier, ftype, float(lon), float(lat), None, None,
                                availability, capacity, cost, source, name)
            accepted.append((index, facility, {"kind": kind, "source_date": source_date,
                                                "accessibility": accessibility, **schedule}))
        except (ValueError, OverflowError) as exc:
            report["errors"].append({"index": index, "facility_id": identifier, "reason": str(exc)})

    existing_points = {(f.lon, f.lat) for _, f, _ in accepted if f.type == "cooling_existing"}
    facilities = []
    for index, f, metadata in accepted:
        if f.type == "cooling_candidate" and (f.lon, f.lat) in existing_points:
            report["errors"].append({"index": index, "facility_id": f.facility_id,
                                     "reason": "Aynı konumda açık tesis var; aday sayılmadı"})
            continue
        facilities.append(f)
        report["records"].append({"index": index, "facility_id": f.facility_id, "type": f.type,
                                  "name": f.name, "lon": f.lon, "lat": f.lat, "source": f.source,
                                  "availability": f.availability, "capacity": f.capacity,
                                  "cost_units": f.cost_units, **metadata, "snap": {}})

    for net in NETWORKS:
        if graphs is None:
            for record in report["records"]:
                record["snap"][net] = {"status": "unknown", "node_id": None, "distance_m": None}
            continue
        results = snap_points([(f.lon, f.lat) for f in facilities], graphs[net], snap_max_m[net], metric_crs)
        for facility, record, (node, distance, status) in zip(facilities, report["records"], results):
            setattr(facility, f"{net}_node_id", node)
            record["snap"][net] = {"status": status, "node_id": node, "distance_m": distance}

    report["valid_rows"] = len(facilities)
    report["invalid_rows"] = len(features) - len(facilities)
    report["source_kinds"] = sorted({r["kind"] for r in report["records"]})
    unmapped = sum(f.walk_node_id is None for f in facilities)
    report["walk_mapped"] = len(facilities) - unmapped if graphs is not None else None
    report["walk_unmapped"] = unmapped if graphs is not None else None
    if not facilities:
        report["reason"] = "Geçerli belgeli tesis kaydı yok."
    elif graphs is None or unmapped == len(facilities):
        report["reason"] = "Tesisler yaya ağına eşlenemedi veya yaya grafı henüz yok."
    elif report["errors"] or unmapped or synthetic:
        report.update(status="DEGRADED", reason="Kısmi tesis/snap kaydı veya SYNTHETIC test girdisi.")
    else:
        report.update(status="READY")
    return facilities, report
