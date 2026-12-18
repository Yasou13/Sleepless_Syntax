"""Provenance: sha256, indirme günlüğü (fetch_log.json) ve manifest üretimi (sahibi: kişi 1).

Kural: bir kaynak sayfasının var olması dosyanın indirildiği anlamına gelmez. Her indirme
denemesi url, zaman, HTTP durumu, byte, sha256 ve status (downloaded/cached/failed) ile
günlüğe yazılır. Başarısız indirme asla başarılı gibi kaydedilmez.
"""
from __future__ import annotations

import hashlib
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from resilience.schema import (
    CRS_EXPORT, SCHEMA_VERSION, SOURCE_KINDS, ContractError, DatasetRecord, Manifest,
    read_json, write_json,
)


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def sha256_file(path: str | Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


class FetchLog:
    """reports/member1/fetch_log.json: her indirme denemesi bir kayıt (sona eklenir)."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.entries: list[dict[str, Any]] = read_json(self.path) if self.path.exists() else []

    def add(self, *, source_id: str, url: str | None, status: str, path: str | Path | None = None,
            http_status: int | None = None, error: str | None = None, note: str | None = None
            ) -> dict[str, Any]:
        if status not in ("downloaded", "cached", "failed", "skipped"):
            raise ValueError(f"bilinmeyen fetch status: {status}")
        p = Path(path) if path else None
        ok = status in ("downloaded", "cached") and p is not None and p.exists()
        entry = {
            "source_id": source_id, "url": url, "time_utc": utc_now(), "http_status": http_status,
            "bytes": p.stat().st_size if ok else None,
            "sha256": sha256_file(p) if ok else None,
            "status": status, "path": str(p) if p else None, "error": error, "note": note,
        }
        self.entries.append(entry)
        self.save()
        return entry

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        write_json(self.entries, self.path)

    def latest(self, source_id: str) -> dict[str, Any] | None:
        for e in reversed(self.entries):
            if e["source_id"] == source_id:
                return e
        return None


def download_file(url: str, dest: str | Path, log: FetchLog, source_id: str, *,
                  timeout: float = 120, retries: int = 3, backoff_s: float = 2.0,
                  force: bool = False, session: Any = None,
                  sleep: Callable[[float], None] = time.sleep) -> Path | None:
    """URL'yi dest'e indirir (retry + üstel backoff + cache). Başarısızsa None döner, log'a yazar.

    Önce `.part` dosyasına yazar; yalnız tamamlanınca adını değiştirir (yarım dosya cache sayılmaz).
    """
    import requests

    dest = Path(dest)
    if dest.exists() and not force:
        log.add(source_id=source_id, url=url, status="cached", path=dest)
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    sess = session or requests.Session()
    last_err, last_status = None, None
    for attempt in range(1, retries + 1):
        tmp = dest.with_name(dest.name + ".part")
        try:
            with sess.get(url, stream=True, timeout=timeout) as r:
                last_status = r.status_code
                r.raise_for_status()
                with open(tmp, "wb") as f:
                    for block in r.iter_content(1 << 20):
                        f.write(block)
            tmp.replace(dest)
            log.add(source_id=source_id, url=url, status="downloaded", path=dest,
                    http_status=last_status, note=f"attempt {attempt}")
            return dest
        except Exception as exc:  # ağ/HTTP/proxy hataları
            last_err = f"{type(exc).__name__}: {exc}"
            tmp.unlink(missing_ok=True)
            if attempt < retries:
                sleep(backoff_s * 2 ** (attempt - 1))
    log.add(source_id=source_id, url=url, status="failed", path=None, http_status=last_status,
            error=last_err, note=f"{retries} deneme")
    return None


def dataset_record(id: str, *, kind: str, status: str, url: str | None = None,
                   version: str | None = None, units: str | None = None,
                   resolution: str | None = None, license: str | None = None,
                   path: str | Path | None = None, limitations: list[str] | None = None
                   ) -> DatasetRecord:
    """DatasetRecord üretir; path verilmiş ve varsa sha256 dosyadan hesaplanır."""
    if kind not in SOURCE_KINDS:
        raise ContractError(f"dataset {id!r}: kind geçersiz: {kind!r}")
    sha = sha256_file(path) if path is not None and Path(path).is_file() else None
    return DatasetRecord(id=id, url=url, version=version, units=units, resolution=resolution,
                         kind=kind, license=license, sha256=sha, status=status,
                         limitations=list(limitations or []))


def build_manifest(cfg: dict[str, Any], records: list[DatasetRecord], *,
                   population_year: int | None = None, notes: list[str] | None = None,
                   kind: str = "SCENARIO") -> Manifest:
    return Manifest(
        schema_version=SCHEMA_VERSION,
        city_id=str(cfg["city_id"]),
        core_bbox=[float(v) for v in cfg["core_bbox"]],
        crs=cfg.get("export_crs", CRS_EXPORT),
        population_year=population_year,
        datasets=records,
        kind=kind,
        buffer_m=float(cfg.get("buffer_m", 0.0)),
        metric_crs=cfg.get("metric_crs"),
        notes=list(notes or []),
    )
