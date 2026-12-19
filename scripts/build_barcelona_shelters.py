"""B1 ham CSV ve tesis sayfalarından B2'nin bağımsız GeoJSON girdisini üretir."""
from __future__ import annotations

import argparse
from collections import Counter
from math import hypot
from pathlib import Path
import sys

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from resilience.geo.preprocess import buffered_polygons, transformer
from resilience.schema import read_json, write_json
from resilience.sources.barcelona_shelters import (CATALOG_URL, CSV_URL, DETAIL_LICENSE_URL, LICENSE, LICENSE_URL,
                                                    classify, detail_url, parse_detail, select_rows, text_or_none)
from resilience.sources.city import load_city
from resilience.sources.manifest import sha256_file
from resilience.sources.official_facilities import load_official_facilities

def yes_no(value: str) -> bool | None:
    return {"Sí": True, "No": False}.get(value)


def build(cfg: dict) -> dict:
    raw, inputs, reports = (Path(cfg["paths"][p]) for p in ("raw_dir", "inputs_dir", "reports_dir"))
    csv_path = raw / "b1_catalonia_shelters.csv"
    entries = read_json(reports / "b1_detail_fetch_log.json")
    logs = {e["url"]: e for e in entries}
    supplements_path = reports / "b1_supplemental_links.json"
    supplements = read_json(supplements_path) if supplements_path.exists() else {}
    selected, stats = select_rows(csv_path, cfg)
    if not selected:
        raise ValueError("Geçerli belediye kaynaklı yerel sığınak kaydı bulunamadı")
    features, conflicts = [], []
    project = transformer("EPSG:4326", cfg["metric_crs"])
    url_counts = Counter(detail_url(x["row"], supplements) for x in selected)
    for item in selected:
        row = item["row"]
        url = detail_url(row, supplements)
        log = logs.get(url, {})
        detail, detail_status = {}, "missing_url" if url is None else "missing_page"
        detail_distance = None
        if log.get("status") in {"downloaded", "cached"}:
            path = Path(log["path"])
            if sha256_file(path) != log["sha256"]:
                raise ValueError(f"Tesis sayfası SHA-256 değişmiş: {path}")
            detail = parse_detail(path.read_text(encoding="utf-8"))
            if detail["detail_point"]:
                lon, lat = detail["detail_point"]
                x, y = project.transform(item["lon"], item["lat"])
                dx, dy = project.transform(lon, lat)
                detail_distance = round(hypot(x - dx, y - dy), 2)
            if detail_distance is not None and detail_distance > cfg["snap_max_m"]["walk"]:
                detail_status = "coordinate_conflict"
            elif url_counts[url] > 1:
                detail_status = "shared_url"
            elif not detail["detail_title"]:
                detail_status = "unexpected_page"
            else:
                detail_status = "verified_link"
        accepted_detail = detail if detail_status == "verified_link" else {}
        schedule = accepted_detail.get("schedule") or []
        space_type, classification_source = classify(row["Tipologia Refugi"], accepted_detail)
        mobility = yes_no(row["Accessibilitat"])
        props = {
            "facility_id": "bcn_" + row["Indicador Refugi"].split("|", 1)[1].lower(),
            "source_id": row["Indicador Refugi"], "type": "cooling_existing", "name": row["Nom"],
            "kind": "OBSERVED", "source_kinds": ["OBSERVED"], "availability": "observed",
            "availability_basis": "Belediye kaynaklı yayımlanmış ağ kaydı; seçilen tarihte açıklık teyidi değildir.",
            "source": CSV_URL, "source_date": item["source_date"], "source_origin": row["Origen Identificador"],
            "source_updated_raw": row["Última Actualització"], "license": LICENSE, "license_url": LICENSE_URL,
            "municipality_code": row["Codi Municipi"], "address": text_or_none(row["Adreça"]),
            "facility_typology": row["Tipologia Refugi"], "space_type": space_type, "classification_source": classification_source,
            "in_core": item["in_core"], "scope": "core" if item["in_core"] else "buffer",
            "distance_to_core_m": item["distance_to_core_m"],
            "accessibility": {True: "Sí — hareket kabiliyeti kısıtlı kişiler için erişilebilir",
                              False: "No — hareket kabiliyeti kısıtlı kişiler için erişilebilir değil",
                              None: "unknown — kaynakta belirtilmedi"}[mobility],
            "mobility_accessible": mobility, "drinking_water": yes_no(row["Aigua potable"]),
            "air_conditioning": yes_no(row["Climatització"]), "seating": yes_no(row["Àrea Descans"]),
            "toilets": yes_no(row["Lavabos"]), "capacity": None, "cost_units": None,
            "access_policy": "municipal_pool_fee_possible" if row["Tipologia Refugi"] == "Piscines" else "network_public_access_terms",
            "detail_url": url, "detail_status": detail_status, "detail_sha256": log.get("sha256"),
            "detail_link_evidence": supplements.get(row["Indicador Refugi"]),
            "detail_retrieved_at": log.get("time_utc"), "detail_license_url": DETAIL_LICENSE_URL if detail else None,
            "detail_title": detail.get("detail_title"), "detail_coordinates": detail.get("detail_point"),
            "detail_coordinate_delta_m": detail_distance,
            "detail_district": accepted_detail.get("detail_district"), "detail_labels": accepted_detail.get("detail_labels") or [],
            "detail_warning": accepted_detail.get("detail_warning"),
            "mobility_access_conflict": mobility is True and any(x in accepted_detail.get("detail_labels", []) for x in
                                          ("No accessible per a persones amb discapacitat física", "Parcialment accessible per a persones amb discapacitat física")),
            "schedule_status": "published" if schedule else "unknown", "schedule": schedule,
            "active_season": [r["period"] for r in schedule if r["period"]] or None,
            "days": [r["days"] for r in schedule if r["days"]] or None,
            "hours": [r["hours"] for r in schedule if r["hours"]] or None,
        }
        feature = {"type": "Feature", "geometry": {"type": "Point", "coordinates": [item["lon"], item["lat"]]},
                   "properties": props}
        (conflicts if detail_status == "coordinate_conflict" else features).append(feature)
    doc = {"type": "FeatureCollection", "metadata": {"schema_version": "2", "city_id": cfg["city_id"],
           "kind": "OBSERVED", "source_kinds": ["OBSERVED"], "crs": "EPSG:4326", "metric_crs": cfg["metric_crs"],
           "buffer_m": cfg["buffer_m"], "source": CATALOG_URL, "source_sha256": sha256_file(csv_path),
           "license": LICENSE, "license_url": LICENSE_URL, "scope": "OSM Ciutat Vella relation 3765380 + 1500 m",
           "limitations": ["Tesis kaydı açıklık veya kapasite garantisi vermez.",
                           "Türetilmiş alan sınıfı ve kapsam; bilinmeyen saatler null.",
                           "2026 kayıtları 2025 olay tarihindeki kullanılabilirliği doğrulamaz."]}, "features": features}
    out = inputs / "b1_official_facilities.geojson"
    write_json(doc, out)
    write_json({"type": "FeatureCollection", "metadata": doc["metadata"] | {"status": "QUARANTINED"},
                "features": conflicts}, reports / "b1_coordinate_conflicts.geojson")
    city = load_city(cfg["paths"]["processed_dir"])
    _, buffered_ll = buffered_polygons(cfg)
    _, qc = load_official_facilities(out, graphs={"drive": city.drive, "walk": city.walk},
                                     metric_crs=cfg["metric_crs"], snap_max_m=cfg["snap_max_m"], buffered_aoi=buffered_ll)
    if qc["invalid_rows"] or qc["valid_rows"] != len(features):
        raise ValueError(f"Tesis sözleşmesi doğrulanamadı: {qc['errors']}")
    props = [f["properties"] for f in features]
    stats.update({"selected_rows": len(features), "coordinate_conflicts": len(conflicts),
                  "verified_core_rows": sum(p["in_core"] for p in props), "verified_buffer_rows": sum(not p["in_core"] for p in props),
                  "source_dates": dict(Counter(p["source_date"] for p in props)),
                  "space_type": dict(Counter(p["space_type"] for p in props)),
                  "scope_space_type": {s: dict(Counter(p["space_type"] for p in props if p["scope"] == s)) for s in ("core", "buffer")},
                  "detail_status": dict(Counter(p["detail_status"] for p in props)),
                  "schedule_status": dict(Counter(p["schedule_status"] for p in props)),
                  "has_season_rows": sum(p["active_season"] is not None for p in props),
                  "detail_warnings": sum(p["detail_warning"] is not None for p in props),
                  "mobility_access_conflicts": sum(p["mobility_access_conflict"] for p in props),
                  "mobility_accessibility": dict(Counter(str(p["mobility_accessible"]) for p in props)),
                  "shared_coordinate_records": sum(n for n in Counter(tuple(f["geometry"]["coordinates"]) for f in features).values() if n > 1),
                  "walk_mapped": qc["walk_mapped"], "walk_unmapped": qc["walk_unmapped"],
                  "output_file": out.as_posix(), "output_sha256": sha256_file(out), "source_sha256": doc["metadata"]["source_sha256"],
                  "source_kinds": ["OBSERVED"], "kind": "OBSERVED", "status": "DEGRADED"})
    write_json(stats, reports / "b1_shelter_qc.json")
    return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--city", type=Path, default=Path("configs/barcelona_ciutat_vella.yaml"))
    args = parser.parse_args()
    print(build(yaml.safe_load(args.city.read_text(encoding="utf-8"))))
