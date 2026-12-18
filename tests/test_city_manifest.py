"""Fetch log, indirme (retry/cache/başarısızlık) ve manifest kayıtları (kişi 1). Offline."""
from __future__ import annotations

import hashlib

import pytest

from resilience.schema import ContractError, read_json
from resilience.sources.manifest import FetchLog, build_manifest, dataset_record, download_file, sha256_file


class _Resp:
    def __init__(self, status, body=b""):
        self.status_code, self._body = status, body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def iter_content(self, n):
        yield self._body


class _Session:
    def __init__(self, responses):
        self.responses, self.calls = list(responses), 0

    def get(self, url, **kw):
        self.calls += 1
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def test_failed_download_logged_never_success(tmp_path):
    log = FetchLog(tmp_path / "fetch_log.json")
    sess = _Session([ConnectionError("proxy 403"), _Resp(503), ConnectionError("x")])
    sleeps = []
    out = download_file("https://example.invalid/a.zip", tmp_path / "a.zip", log, "src", retries=3,
                        backoff_s=1.0, session=sess, sleep=sleeps.append)
    assert out is None and not (tmp_path / "a.zip").exists() and not (tmp_path / "a.zip.part").exists()
    assert sess.calls == 3 and sleeps == [1.0, 2.0]  # üstel backoff
    (e,) = read_json(tmp_path / "fetch_log.json")
    assert e["status"] == "failed" and e["sha256"] is None and e["bytes"] is None and "x" in e["error"]


def test_success_then_cached(tmp_path):
    log = FetchLog(tmp_path / "fetch_log.json")
    body = b"hello"
    out = download_file("u", tmp_path / "f.bin", log, "s", session=_Session([_Resp(200, body)]),
                        sleep=lambda s: None)
    assert out.read_bytes() == body
    again = download_file("u", tmp_path / "f.bin", log, "s", session=_Session([]))
    assert again == out
    entries = read_json(tmp_path / "fetch_log.json")
    assert [e["status"] for e in entries] == ["downloaded", "cached"]
    assert entries[0]["sha256"] == hashlib.sha256(body).hexdigest() == sha256_file(out)
    assert entries[0]["http_status"] == 200 and entries[0]["bytes"] == 5
    assert log.latest("s")["status"] == "cached"


def test_fetch_log_rejects_unknown_status(tmp_path):
    with pytest.raises(ValueError):
        FetchLog(tmp_path / "l.json").add(source_id="x", url=None, status="ok")


def test_dataset_record_and_manifest(tmp_path):
    f = tmp_path / "x.tif"
    f.write_bytes(b"abc")
    rec = dataset_record("pop", kind="MODEL_ESTIMATE", status="downloaded", path=f, license="CC BY 4.0",
                         limitations=["NoData oranı 0.1"])
    assert rec.sha256 == hashlib.sha256(b"abc").hexdigest()
    missing = dataset_record("cems", kind="OBSERVED", status="failed", path=tmp_path / "yok")
    assert missing.sha256 is None
    with pytest.raises(ContractError):
        dataset_record("bad", kind="REAL", status="downloaded")
    m = build_manifest({"city_id": "c", "core_bbox": [-1, 39, 0, 40], "buffer_m": 3000,
                        "metric_crs": "EPSG:25830"}, [rec, missing], population_year=2025)
    assert m.crs == "EPSG:4326" and m.buffer_m == 3000.0 and m.population_year == 2025
    assert [d.status for d in m.datasets] == ["downloaded", "failed"]
