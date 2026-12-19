"""H02 + F01: city package registry -> web/public/data/package_registry.json.

For each exported city: kind, the decision it is used for in the final demo (F01), supported and
missing hazards, source list with version/licence, coverage bbox and a digest of every exported
file, so a card can point to the exact data version it used. Reads local files only.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from resilience.schema import dumps_strict

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "web" / "public" / "data"
OUT = DATA / "package_registry.json"

# F01: one decision per city in the final catalogue; other combinations are not offered there.
PRIMARY_DECISION = {
    "barcelona_ciutat_vella": {"hazard": "heat", "decision": "Serinleme noktası erişimi (yürüme)"},
    "valencia_south": {"hazard": "flood", "decision": "Geçmiş sel sonrası hastane erişimi (retrospektif)"},
    "manisa_center": {"hazard": "earthquake", "decision": "Deprem senaryosunda hastane erişimi"},
    "istanbul_kadikoy_uskudar": {"hazard": "earthquake", "decision": "Yol ağı kırılganlığı ve hastane erişimi"},
    "cape_town": {"hazard": "drought", "decision": "Baraj rezervi ve talep tasarrufu politikası"},
    "atlasova": {"hazard": "flood", "decision": "Eğitim örneği (sentetik)"},
}


def file_digest(city_dir: Path) -> tuple[int, str]:
    h = hashlib.sha256()
    files = sorted(p for p in city_dir.rglob("*") if p.is_file())
    for p in files:
        h.update(p.relative_to(city_dir).as_posix().encode())
        h.update(hashlib.sha256(p.read_bytes()).digest())
    return len(files), h.hexdigest()


def build() -> dict:
    index = json.loads((DATA / "index.json").read_text(encoding="utf-8"))
    entries = []
    cities = [(c["city_id"], c) for c in index["cities"]] + [("cape_town", {"city_id": "cape_town", "kind": "SCENARIO",
                                                                           "name": "Cape Town · Big-6", "readiness": {"drought": "READY"}})]
    for cid, meta in cities:
        cdir = DATA / cid
        if not cdir.is_dir():
            continue
        city = json.loads((cdir / "city.json").read_text(encoding="utf-8")) if (cdir / "city.json").is_file() else {}
        if not city and (cdir / "drought_series.json").is_file():
            ds = json.loads((cdir / "drought_series.json").read_text(encoding="utf-8"))
            city = {"generated_at": ds.get("generated_at"), "sources": ds.get("sources") or []}
        n, digest = file_digest(cdir)
        ready = meta.get("readiness") or {}
        entries.append({
            "city_id": cid, "name": meta.get("name"), "kind": meta.get("kind"),
            "primary_decision": PRIMARY_DECISION.get(cid),
            "supported_hazards": sorted(h for h, v in ready.items() if v in ("READY", "DEGRADED") and h in
                                        ("flood", "earthquake", "heat", "drought", "greening")),
            "missing_hazards": sorted(h for h, v in ready.items() if v == "MISSING"),
            "generated_at": city.get("generated_at"), "population_year": city.get("population_year"),
            "bbox": city.get("bbox"),
            "sources": [{k: s.get(k) for k in ("id", "name", "kind", "version", "license", "url", "status")}
                        for s in city.get("sources") or [] if isinstance(s, dict)],
            "file_count": n, "files_sha256": digest, "data_version": digest[:12],
        })
    return {"schema_version": "1", "kind": "SCENARIO", "provenance": {"generator": "scripts/build_package_registry.py"},
            "note": "files_sha256 bu kayıt dışındaki dışa aktarılmış dosyaları kapsar; veri değişince data_version değişir.",
            "cities": entries}


def main() -> int:
    doc = build()
    OUT.write_text(dumps_strict(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[package_registry] {len(doc['cities'])} cities -> {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
