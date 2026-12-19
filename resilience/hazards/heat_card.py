"""Yerel istasyon gözlemi, sunum eşikleri ve ayrı sağlık bağlamı kartı (v2)."""

from __future__ import annotations

import argparse
import hashlib
import math
from pathlib import Path
from typing import Any

import yaml

from resilience.schema import SCHEMA_VERSION, write_json
from resilience.sources.manifest import utc_now
from resilience.sources.station_observations import load_station_observations


CITY_ID = "barcelona_ciutat_vella"
DEFAULT_INPUTS = Path("data/inputs") / CITY_ID
DEFAULT_OUTPUT = Path("reports") / CITY_ID / "heat_card.json"
CLASS_DESCRIPTION = "Günlük maksimum hava sıcaklığının sunum etiketidir."
LABELS = {"favorable": "elverişli", "reference": "referans", "stress": "stres"}
HEALTH_LABEL = "ASPB şehir geneli, yayımlanmış model tahmini"


def _number(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError("Sonlu sayısal değer gerekli.")
    return float(value)


def _text(data: dict, key: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key} boş veya geçersiz.")
    return value.strip()


def _source(data: dict) -> dict:
    pages = data.get("source_pages")
    if pages is not None and (not isinstance(pages, list) or
                              any(type(p) is not int or p < 1 for p in pages)):
        raise ValueError("source_pages pozitif sayfa numaraları olmalı.")
    return {"source_url": _text(data, "source_url"), "source_pages": pages}


def _threshold_bounds(thresholds: dict) -> tuple[float, float]:
    if thresholds.get("unit") != "°C":
        raise ValueError("Eşik birimi °C olmalı.")
    lower = _number(thresholds.get("favorable_max"))
    upper = _number(thresholds.get("reference_max"))
    if lower >= upper:
        raise ValueError("favorable_max, reference_max değerinden küçük olmalı.")
    if thresholds.get("labels") != LABELS:
        raise ValueError("Eşik etiketleri elverişli, referans ve stres olmalı.")
    return lower, upper


def classify_temperature(value: float, thresholds: dict) -> str:
    """Kullanıcı eşikleriyle sıcaklığın kapsayıcı üst sınırlarını uygular."""
    value = _number(value)
    lower, upper = _threshold_bounds(thresholds)
    labels = thresholds["labels"]
    if value <= lower:
        return labels["favorable"]
    if value <= upper:
        return labels["reference"]
    return labels["stress"]


def _thresholds(data: dict, kind: str) -> dict:
    lower, upper = _threshold_bounds(data)
    return {"kind": kind, "source_kinds": [kind], "unit": "°C", "favorable_max": lower,
            "reference_max": upper, "labels": dict(data["labels"]), "derivation": _text(data, "derivation"),
            **_source(data), "description": CLASS_DESCRIPTION}


def _health_context(data: dict, kind: str) -> dict:
    value = _number(data.get("estimate_value"))
    if value < 0 or data.get("kind") != kind:
        raise ValueError("Sağlık tahmini değeri veya veri türü geçersiz.")
    interval = data.get("confidence_interval_95")
    if interval is not None:
        if not isinstance(interval, list) or len(interval) != 2:
            raise ValueError("confidence_interval_95 iki sayı içermeli.")
        low, high = map(_number, interval)
        if not 0 <= low <= value <= high:
            raise ValueError("Güven aralığı tahmini kapsamalı.")
        interval = [low, high]
    label = _text(data, "label")
    scope = _text(data, "geographic_scope")
    if kind == "MODEL_ESTIMATE" and (label != HEALTH_LABEL or scope != "Barcelona şehir geneli"):
        raise ValueError("Sağlık bağlamı ASPB Barcelona şehir geneli model tahmini olmalı.")
    return {"kind": kind, "source_kinds": [kind], "label": label, "geographic_scope": scope,
            "estimate_value": value, "confidence_interval_95": interval, "unit": _text(data, "unit"),
            "period": _text(data, "period"), **_source(data), "note": _text(data, "note"),
            "limitations": ["Şehir geneli yayımlanmış model tahmini; mahallelere dağıtılmaz.",
                            "Güncel bireysel ölüm olasılığı veya müdahaleyle önlenen ölüm hesabı içermez."]}


def _load_context(path: Path, synthetic: bool) -> tuple[dict, dict, dict]:
    validation = {"path": path.as_posix(), "status": "missing", "sha256": None, "errors": []}
    threshold_kind = "SYNTHETIC" if synthetic else "SCENARIO"
    health_kind = "SYNTHETIC" if synthetic else "MODEL_ESTIMATE"
    thresholds, health = {}, {}
    try:
        raw = path.read_bytes()
        validation["sha256"] = hashlib.sha256(raw).hexdigest()
        config = yaml.safe_load(raw)
        if not isinstance(config, dict):
            raise ValueError("YAML bir eşik ve sağlık bağlamı sözlüğü olmalı.")
        if config.get("kind", "SCENARIO") != threshold_kind:
            raise ValueError("YAML veri türü beklenen türle uyuşmuyor.")
    except FileNotFoundError:
        validation["errors"].append(f"Beklenen dosya bulunamadı: {path}")
        return thresholds, health, validation
    except (OSError, ValueError, yaml.YAMLError) as exc:
        validation.update(status="failed", errors=[str(exc)])
        return thresholds, health, validation

    for key, loader, kind in (("thresholds", _thresholds, threshold_kind),
                              ("health_context", _health_context, health_kind)):
        try:
            data = config.get(key)
            if not isinstance(data, dict):
                raise ValueError("Bölüm yok veya geçersiz.")
            section = loader(data, kind)
            if key == "thresholds":
                thresholds = section
            else:
                health = section
        except (ValueError, OverflowError) as exc:
            validation["errors"].append(f"{key}: {exc}")
    validation["status"] = ("provided" if not validation["errors"] else
                            "partial" if thresholds or health else "failed")
    return thresholds, health, validation


def build_heat_card(inputs_dir: str | Path = DEFAULT_INPUTS, *, generated_at: str | None = None,
                    city_id: str = CITY_ID, kind: str = "OBSERVED") -> dict[str, Any]:
    """Girdileri ağsız oku ve web için üç bağımsız bölüm içeren v2 kartı oluştur."""
    if kind == "SYNTHETIC" and city_id == CITY_ID:
        raise ValueError("SYNTHETIC kart gerçek şehir kimliğiyle üretilemez.")
    path = Path(inputs_dir)
    synthetic = kind == "SYNTHETIC"
    observations = load_station_observations(path / "el_raval_observations.csv", kind=kind)
    thresholds, health, validation = _load_context(path / "thresholds_and_context.yaml", synthetic)
    rows = observations["rows"]
    threshold_kind = "SYNTHETIC" if synthetic else "SCENARIO"
    health_kind = "SYNTHETIC" if synthetic else "MODEL_ESTIMATE"
    for row in rows:
        row["classification"] = ({"label": classify_temperature(row["value"], thresholds),
                                  "kind": threshold_kind, "source_kinds": sorted({kind, threshold_kind})}
                                 if thresholds else None)

    observation_status = observations["validation"]["status"]
    observation_reason = observations["validation"]["reason"]
    reasons = [reason for reason in [observation_reason, *validation["errors"]] if reason]
    missing = not rows or not thresholds or validation["status"] == "missing"
    degraded = synthetic or observation_status == "partial" or not health
    status = "MISSING" if missing else "DEGRADED" if degraded else "READY"
    if synthetic:
        reasons.append("SYNTHETIC test verisi.")
    source_kinds = sorted({*observations["source_kinds"],
                           *thresholds.get("source_kinds", []), *health.get("source_kinds", [])})
    heat_source_kinds = sorted({*observations["source_kinds"], *thresholds.get("source_kinds", [])})
    heat_status = "READY"
    if not rows:
        heat_status = "MISSING"
    elif not thresholds or observation_status == "partial" or synthetic:
        heat_status = "DEGRADED"
    heat_reason = observation_reason
    if not thresholds and rows:
        heat_reason = "; ".join(filter(None, [heat_reason, "Sunum eşikleri eksik veya geçersiz."]))
    provenance = [observations["provenance"]]
    for name, section, section_kind, resolution in (
        ("thresholds", thresholds, threshold_kind, "tek istasyon, günlük maksimum"),
        ("health_context", health, health_kind, "şehir geneli, dönem toplamı"),
    ):
        provenance.append({"id": name, "path": validation["path"], "url": section.get("source_url"),
                           "version": section.get("period") or section.get("derivation"),
                           "units": section.get("unit"), "resolution": resolution, "crs": None,
                           "kind": section_kind, "license": None, "sha256": validation["sha256"],
                           "status": "provided" if section else "missing" if validation["status"] == "missing" else "failed",
                           "download_status": "not_attempted", "limitations": [
                               "İnsan tarafından sağlanan YAML; kaynak belge ve lisans bağımsız doğrulanmadı.",
                               *([CLASS_DESCRIPTION] if name == "thresholds" else health.get("limitations", [])),
                               *([] if section else validation["errors"]),
                           ]})
    title = ("Sentetik istasyon günlük maksimum hava sıcaklığı" if synthetic else
             "El Raval gözlenen günlük maksimum hava sıcaklığı")
    return {"schema_version": SCHEMA_VERSION, "generated_at": generated_at or utc_now(), "city_id": city_id,
            "kind": threshold_kind, "source_kinds": source_kinds, "status": status,
            "real_data_status": "NOT MET" if status != "READY" else "UNVERIFIED",
            "reason": "; ".join(reasons) or None, "provenance": provenance,
            "validation": {"observations": observations["validation"], "context": validation},
            "heat_observation": {"heading": "Isı gözlemi", "title": title, "kind": kind,
                                 "source_kinds": heat_source_kinds, "status": heat_status, "reason": heat_reason,
                                 "station": {"id": rows[0]["station_id"] if rows else None,
                                             "name": rows[0]["station_name"] if rows else None,
                                             "geometry": None, "location_verified": False, "presentation": "table"},
                                 "rows": rows, "thresholds": thresholds or None,
                                 "classification_description": CLASS_DESCRIPTION,
                                 "limitations": ["Tek istasyon, günlük maksimum hava sıcaklığı; mahallelere dağıtılmaz.",
                                                 "Sunum sınıfları resmî sıcak dalgası, gece sıcaklığı veya sağlık riski sınıfı üretmez."]},
            "cooling_access": {"heading": "Serinlemeye erişim", "status": "MISSING",
                               "reason": "henüz hesaplanmadı", "kind": threshold_kind, "source_kinds": []},
            "health_context": {"heading": "Sağlık bağlamı", "status": ("DEGRADED" if synthetic else "READY") if health else "MISSING",
                               "kind": health_kind, "source_kinds": [],
                               "reason": None if health else "Sağlık bağlamı eksik veya geçersiz.", **health}}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, default=DEFAULT_INPUTS)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)
    card = build_heat_card(args.inputs)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    write_json(card, args.out)
    print(f"Isı kartı: {card['status']} / {card['real_data_status']} — {card['reason'] or args.out}")
    return int(card["status"] == "MISSING")


if __name__ == "__main__":
    raise SystemExit(main())
