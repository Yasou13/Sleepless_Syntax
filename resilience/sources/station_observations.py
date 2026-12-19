"""Tek istasyondan elle sağlanan günlük maksimum hava sıcaklığı kayıtları."""

from __future__ import annotations

import csv
import hashlib
import io
import math
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any


REQUIRED_COLUMNS = ("date", "station_id", "station_name", "variable_name", "value",
                    "unit", "day_definition", "quality_flag", "source_url")
OBSERVATION_LIMITATIONS = [
    "İnsan tarafından sağlanan istasyon kayıtları; kaynak sayfaları bağımsız doğrulanmadı.",
    "Günlük maksimum hava sıcaklığı, tek istasyon noktasıdır. Mahallelere dağıtılmaz.",
    "İstasyon koordinatları doğrulanmadığı için tablo olarak sunulur.",
    "Kaynak lisansı girdi dosyasında belirtilmemiştir; yeniden kullanım koşulları doğrulanmalı.",
]


def _iso_date(value: str) -> bool:
    try:
        return date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def load_station_observations(path: str | Path, *, kind: str = "OBSERVED") -> dict[str, Any]:
    """CSV'yi doğrula; hatalı satırları satır numarası ve nedenle raporla.

    Yalnız `passed` kalite işaretli, sonlu °C değerleri kullanılabilir. Aynı
    tarihin bütün tekrarları dışlanır; bilinmeyen opsiyonel alanlar null kalır.
    """
    if kind not in {"OBSERVED", "SYNTHETIC"}:
        raise ValueError("kind OBSERVED veya SYNTHETIC olmalı")
    path = Path(path)
    report = {"path": path.as_posix(), "status": "missing", "reason": None, "sha256": None,
              "rows_read": 0, "valid_rows": 0, "invalid_row_count": 0, "errors": []}
    rows: list[dict[str, Any]] = []
    sources: set[str] = set()

    def issue(line: int | None, code: str, message: str, day: str | None = None) -> None:
        report["errors"].append({"line": line, "date": day, "code": code, "message": message})

    try:
        data = path.read_bytes()
        report["sha256"] = hashlib.sha256(data).hexdigest()
        reader = csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
        header = next(reader, [])
        missing = sorted(set(REQUIRED_COLUMNS) - set(header))
        if missing:
            raise ValueError(f"zorunlu CSV sütunları eksik: {', '.join(missing)}")
        if len(set(header)) != len(header):
            raise ValueError("CSV başlığında yinelenen sütun var")
        records = []
        dates = Counter()
        date_index = header.index("date")
        for values in reader:
            report["rows_read"] += 1
            if len(values) > date_index:
                dates[values[date_index].strip()] += 1
            if len(values) != len(header):
                issue(reader.line_num, "column_count", "Satırın sütun sayısı başlıkla uyuşmuyor.")
                continue
            records.append((reader.line_num, dict(zip(header, (v.strip() for v in values)))))

        stations = {(row["station_id"], row["station_name"], row["day_definition"])
                    for _, row in records if all(row[key] for key in
                                                ("station_id", "station_name", "day_definition"))}
        for line, row in records:
            day = row["date"]
            before = len(report["errors"])
            for key in REQUIRED_COLUMNS:
                if not row[key]:
                    issue(line, "missing_value", f"{key} boş.", day)
            if not _iso_date(day):
                issue(line, "invalid_date", "Tarih YYYY-MM-DD biçiminde geçerli bir gün olmalı.", day)
            if row.get("accessed_at") and not _iso_date(row["accessed_at"]):
                issue(line, "invalid_access_date", "Erişim tarihi YYYY-MM-DD biçiminde olmalı.", day)
            if day and dates[day] > 1:
                issue(line, "duplicate_date", "Tarih yineleniyor; tüm tekrarlar dışlandı.", day)
            if row["unit"] != "°C":
                issue(line, "invalid_unit", "Birim °C olmalı.", day)
            if row["quality_flag"].casefold() != "passed":
                issue(line, "invalid_quality", f"Kalite işareti {row['quality_flag']!r}; passed gerekli.", day)
            if row["source_url"]:
                sources.add(row["source_url"])
            if row.get("kind", "OBSERVED") != kind:
                issue(line, "invalid_kind", "Satırın veri türü beklenen türle uyuşmuyor.", day)
            if len(stations) > 1:
                issue(line, "mixed_station", "Dosyada birden fazla istasyon veya gün tanımı var.", day)
            try:
                value = float(row["value"])
                if not math.isfinite(value):
                    raise ValueError
            except ValueError:
                issue(line, "invalid_value", "Sıcaklık sonlu bir sayı olmalı.", day)
                value = None
            if len(report["errors"]) != before:
                continue
            rows.append({"line": line, "date": day, "kind": kind, "source_kinds": [kind],
                         "station_id": row["station_id"], "station_name": row["station_name"],
                         "variable_name": row["variable_name"], "variable_code": row.get("variable_code") or None,
                         "value": value, "unit": row["unit"], "day_definition": row["day_definition"],
                         "sample_count": row.get("sample_count") or None, "quality_flag": row["quality_flag"],
                         "source_url": row["source_url"], "accessed_at": row.get("accessed_at") or None,
                         "note": row.get("note") or None})
        if not rows:
            raise ValueError("CSV'de geçerli gözlem satırı yok.")
        report["status"] = "partial" if report["errors"] else "provided"
        if report["errors"]:
            report["reason"] = "Geçersiz gözlem satırları dışlandı; ayrıntılar errors alanında."
    except FileNotFoundError:
        report["reason"] = f"Beklenen dosya bulunamadı: {path}"
    except csv.Error as exc:
        report["rows_read"] += 1
        report.update(status="failed", reason=str(exc))
        issue(reader.line_num, "csv_invalid", str(exc))
        rows = []
    except (OSError, ValueError) as exc:
        report.update(status="failed", reason=str(exc))
        issue(None, "file_invalid", str(exc))
        rows = []

    rows.sort(key=lambda row: row["date"])
    report["valid_rows"] = len(rows)
    report["invalid_row_count"] = report["rows_read"] - len(rows)
    limitations = list(OBSERVATION_LIMITATIONS)
    if kind == "SYNTHETIC":
        limitations.append("SYNTHETIC test verisi.")
    if report["reason"]:
        limitations.append(report["reason"])
    source_urls = sorted(sources)
    provenance = {"id": "station_observations", "path": path.as_posix(), "kind": kind,
                  "url": source_urls[0] if source_urls else None, "source_urls": source_urls,
                  "version": f"{rows[0]['date']} / {rows[-1]['date']}" if rows else None,
                  "units": "°C", "resolution": "tek istasyon, günlük maksimum", "crs": None,
                  "license": None, "sha256": report["sha256"], "status": report["status"],
                  "download_status": "not_attempted", "limitations": limitations}
    return {"kind": kind, "source_kinds": [kind] if rows else [], "rows": rows,
            "validation": report, "provenance": provenance}
