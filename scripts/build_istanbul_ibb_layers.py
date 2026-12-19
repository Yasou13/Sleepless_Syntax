"""Build Istanbul 39-district + Kadikoy-Uskudar neighborhood IBB building-exposure layers.

Combines official IBB Open Data CSVs (already verified with SHA-256):
- IBB 2017 Mahalle Bazli Bina Sayilari (959 mahalle: building period + floor count 1-4 / 5-9 / 9-19)
- IBB Mw 7.5 Deprem Senaryosu Analiz Sonuclari (959 mahalle: severe/heavy/moderate/light damage)
- Kadikoy Belediyesi 2021 Mahalle Bazli Bina Yas ve Kat CSVs (21 mahalle, CC BY 4.0)
with OSM administrative boundaries (admin_level=6 for 39 districts, admin_level=8 for Kadikoy+Uskudar).

Honesty limits (AGENTS.md):
- Neighborhood distributions are NEVER assigned to individual buildings.
- Building floor/age + IBB severe-damage ratios produce a transparent, UNCALIBRATED
  neighborhood-level debris_risk_index (0..1) used only as a SCENARIO corridor weight.
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
import time
import unicodedata
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from shapely.geometry import LineString, MultiPolygon, Polygon, mapping
from shapely.ops import polygonize, unary_union

ROOT = Path(__file__).resolve().parents[1]
RAW_BINA = ROOT / "data" / "raw" / "evidence" / "istanbul_bina_2017.csv"
RAW_SENARYO = ROOT / "data" / "raw" / "evidence" / "istanbul_senaryo.csv"
KADIKOY_KAT = ROOT / "data" / "inputs" / "istanbul" / "kadikoy_2021_bina_kat.csv"
KADIKOY_YAS = ROOT / "data" / "inputs" / "istanbul" / "kadikoy_2021_bina_yas.csv"

OUT_IST = ROOT / "data" / "inputs" / "istanbul"
OUT_PILOT = ROOT / "data" / "inputs" / "istanbul_kadikoy_uskudar"
CACHE_DIR = ROOT / "data" / "cache" / "istanbul_osm"

OVERPASS_MIRRORS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://lz4.overpass-api.de/api/interpreter",
]

PILOT_DISTRICTS = {"KADIKOY", "USKUDAR"}


def norm_tr(s: str) -> str:
    s = (s or "").strip()
    rep = {
        "İ": "I", "I": "I", "ı": "I", "i": "I",
        "Ş": "S", "ş": "S", "Ğ": "G", "ğ": "G",
        "Ü": "U", "ü": "U", "Ö": "O", "ö": "O",
        "Ç": "C", "ç": "C",
    }
    s = "".join(rep.get(ch, ch) for ch in s)
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
    s = s.upper()
    s = re.sub(r"\bMAHALLESI\b|\bMAH\.?\b|\bKOYU\b", "", s)
    s = re.sub(r"[^A-Z0-9]+", " ", s).strip()
    return s


def _int(v: Any) -> int:
    s = str(v or "").strip().replace(".", "").replace(",", "")
    return int(s) if s else 0


def load_ibb_merged() -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """Join IBB 2017 building stock and IBB Mw 7.5 scenario by UAVT code (959/959)."""
    bina_by_uavt: dict[str, dict[str, Any]] = {}
    with RAW_BINA.open(encoding="cp1254", errors="replace", newline="") as f:
        for row in csv.DictReader(f, delimiter=";"):
            uavt = row["mahalle_uavt"].strip()
            p_pre80 = _int(row["1980_oncesi"])
            p_80_00 = _int(row["1980-2000_arasi"])
            p_2000 = _int(row["2000_sonrasi"])
            k_1_4 = _int(row["1-4 kat_arasi"])
            k_5_9 = _int(row["5-9 kat_arasi"])
            k_9_19 = _int(row["9-19 kat_arasi"])
            tot = max(1, p_pre80 + p_80_00 + p_2000)
            tot_kat = max(1, k_1_4 + k_5_9 + k_9_19)
            bina_by_uavt[uavt] = {
                "uavt": uavt,
                "ilce_adi": row["ilce_adi"].strip(),
                "mahalle_adi": row["mahalle_adi"].strip(),
                "ilce_key": norm_tr(row["ilce_adi"]),
                "mahalle_key": norm_tr(row["mahalle_adi"]),
                "bina_toplam": p_pre80 + p_80_00 + p_2000,
                "pre1980": p_pre80,
                "y1980_2000": p_80_00,
                "post2000": p_2000,
                "kat_1_4": k_1_4,
                "kat_5_9": k_5_9,
                "kat_9_19": k_9_19,
                "share_pre1980": round(p_pre80 / tot, 4),
                "share_1_4_kat": round(k_1_4 / tot_kat, 4),
                "share_5_9_kat": round(k_5_9 / tot_kat, 4),
                "share_9_19_kat": round(k_9_19 / tot_kat, 4),
                "share_5plus_kat": round((k_5_9 + k_9_19) / tot_kat, 4),
            }

    merged: list[dict[str, Any]] = []
    with RAW_SENARYO.open(encoding="cp1254", errors="replace", newline="") as f:
        for row in csv.DictReader(f, delimiter=";"):
            uavt = row["mahalle_koy_uavt"].strip()
            rec = dict(bina_by_uavt[uavt])
            cok_agir = _int(row["cok_agir_hasarli_bina_sayisi"])
            agir = _int(row["agir_hasarli_bina_sayisi"])
            orta = _int(row["orta_hasarli_bina_sayisi"])
            hafif = _int(row["hafif_hasarli_bina_sayisi"])
            tot = max(1, rec["bina_toplam"])
            sev_ratio = (cok_agir + agir) / tot
            # Transparent, UNCALIBRATED composite corridor debris-risk proxy (0..1):
            # 40% high-rise share (5+ floors) + 30% pre-1980 share + 30% IBB Mw7.5 severe-damage ratio (capped at 20%->1.0)
            debris_idx = min(
                1.0,
                round(0.40 * rec["share_5plus_kat"] + 0.30 * rec["share_pre1980"] + 0.30 * min(1.0, sev_ratio * 5.0), 4),
            )
            rec.update({
                "cok_agir_hasarli": cok_agir,
                "agir_hasarli": agir,
                "orta_hasarli": orta,
                "hafif_hasarli": hafif,
                "gecici_barinma": _int(row["gecici_barinma"]),
                "dogalgaz_boru_hasari": _int(row["dogalgaz_boru_hasari"]),
                "icme_suyu_boru_hasari": _int(row["icme_suyu_boru_hasari"]),
                "atik_su_boru_hasari": _int(row["atik_su_boru_hasari"]),
                "severe_damage_ratio": round(sev_ratio, 4),
                "debris_risk_index": debris_idx,
            })
            merged.append(rec)

    # Aggregate 39 districts
    by_dist: dict[str, dict[str, Any]] = {}
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in merged:
        groups[r["ilce_key"]].append(r)
    for dk, items in sorted(groups.items()):
        tot = sum(x["bina_toplam"] for x in items)
        pre80 = sum(x["pre1980"] for x in items)
        y80 = sum(x["y1980_2000"] for x in items)
        p2000 = sum(x["post2000"] for x in items)
        k14 = sum(x["kat_1_4"] for x in items)
        k59 = sum(x["kat_5_9"] for x in items)
        k919 = sum(x["kat_9_19"] for x in items)
        tk = max(1, k14 + k59 + k919)
        ca = sum(x["cok_agir_hasarli"] for x in items)
        ag = sum(x["agir_hasarli"] for x in items)
        ort = sum(x["orta_hasarli"] for x in items)
        gb = sum(x["gecici_barinma"] for x in items)
        sev_ratio = (ca + ag) / max(1, tot)
        sh_5plus = (k59 + k919) / tk
        sh_pre80 = pre80 / max(1, tot)
        debris_idx = min(1.0, round(0.40 * sh_5plus + 0.30 * sh_pre80 + 0.30 * min(1.0, sev_ratio * 5.0), 4))
        by_dist[dk] = {
            "ilce_adi": items[0]["ilce_adi"],
            "ilce_key": dk,
            "mahalle_sayisi": len(items),
            "bina_toplam": tot,
            "pre1980": pre80,
            "y1980_2000": y80,
            "post2000": p2000,
            "kat_1_4": k14,
            "kat_5_9": k59,
            "kat_9_19": k919,
            "share_pre1980": round(sh_pre80, 4),
            "share_1_4_kat": round(k14 / tk, 4),
            "share_5_9_kat": round(k59 / tk, 4),
            "share_9_19_kat": round(k919 / tk, 4),
            "share_5plus_kat": round(sh_5plus, 4),
            "cok_agir_hasarli": ca,
            "agir_hasarli": ag,
            "orta_hasarli": ort,
            "gecici_barinma": gb,
            "severe_damage_ratio": round(sev_ratio, 4),
            "debris_risk_index": debris_idx,
        }
    return merged, by_dist


def fetch_overpass(query: str, cache_name: str) -> dict[str, Any]:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_path = CACHE_DIR / cache_name
    if cache_path.exists():
        return json.loads(cache_path.read_text(encoding="utf-8"))
    last_err = None
    data = urllib.parse.urlencode({"data": query}).encode("utf-8")
    for attempt in range(2):
        for url in OVERPASS_MIRRORS:
            try:
                req = urllib.request.Request(url, data=data, headers={"User-Agent": "ResilienceAtlas/0.2"})
                with urllib.request.urlopen(req, timeout=90) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))
                if payload.get("elements"):
                    cache_path.write_text(json.dumps(payload), encoding="utf-8")
                    return payload
            except Exception as exc:
                last_err = exc
                time.sleep(2)
    raise RuntimeError(f"Overpass query {cache_name} failed: {last_err}")


def relation_to_geom(el: dict[str, Any], simplify_tol: float = 0.0004) -> Polygon | MultiPolygon | None:
    outers, inners = [], []
    for m in el.get("members", []):
        if m.get("type") != "way" or not m.get("geometry"):
            continue
        coords = [(pt["lon"], pt["lat"]) for pt in m["geometry"]]
        if len(coords) < 2:
            continue
        ls = LineString(coords)
        if m.get("role") == "inner":
            inners.append(ls)
        else:
            outers.append(ls)
    polys = list(polygonize(outers))
    if not polys:
        return None
    geom = unary_union(polys)
    if inners:
        holes = list(polygonize(inners))
        if holes:
            geom = geom.difference(unary_union(holes))
    if simplify_tol > 0:
        geom = geom.simplify(simplify_tol, preserve_topology=True)
    return geom if not geom.is_empty else None


def round_coords(geom_dict: dict[str, Any], ndigits: int = 5) -> dict[str, Any]:
    def walk(c):
        return [round(float(c[0]), ndigits), round(float(c[1]), ndigits)] if isinstance(c[0], (int, float)) else [walk(x) for x in c]
    return {"type": geom_dict["type"], "coordinates": walk(geom_dict["coordinates"])}


def main() -> None:
    OUT_IST.mkdir(parents=True, exist_ok=True)
    OUT_PILOT.mkdir(parents=True, exist_ok=True)

    merged, by_dist = load_ibb_merged()
    print(f"IBB merged: {len(merged)} mahalle, {len(by_dist)} ilce")

    # Write clean UTF-8 summary CSV of all 959 neighborhoods (small, ~110 KB)
    csv_out = OUT_IST / "ibb_959_mahalle_bina_deprem.csv"
    fields = [
        "uavt", "ilce_adi", "mahalle_adi", "bina_toplam", "pre1980", "y1980_2000", "post2000",
        "kat_1_4", "kat_5_9", "kat_9_19", "share_pre1980", "share_5_9_kat", "share_9_19_kat", "share_5plus_kat",
        "cok_agir_hasarli", "agir_hasarli", "orta_hasarli", "gecici_barinma", "severe_damage_ratio", "debris_risk_index",
    ]
    with csv_out.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(merged)

    # 1) Fetch 39 Istanbul districts (admin_level=6 in Istanbul bbox)
    q_dist = """
    [out:json][timeout:60];
    relation["boundary"="administrative"]["admin_level"="6"](40.78,27.95,41.60,29.95);
    out geom;
    """
    dist_raw = fetch_overpass(q_dist, "istanbul_districts_al6.json")
    dist_feats = []
    matched_dists = set()
    dist_aliases = {"EYUPSULTAN": "EYUP"}
    for el in dist_raw.get("elements", []):
        name = (el.get("tags") or {}).get("name", "")
        key = norm_tr(name)
        key = dist_aliases.get(key, key)
        if key not in by_dist or key in matched_dists:
            continue
        geom = relation_to_geom(el, simplify_tol=0.0012)
        if geom is None:
            continue
        matched_dists.add(key)
        props = dict(by_dist[key])
        props["osm_name"] = name
        props["source"] = "İBB Açık Veri (2017 bina stoku + Mw 7,5 senaryo) + OSM (ODbL)"
        dist_feats.append({"type": "Feature", "id": key, "properties": props, "geometry": round_coords(mapping(geom), 4)})
    dist_feats.sort(key=lambda f: f["properties"]["ilce_key"])
    print(f"Matched 39-district polygons: {len(matched_dists)} / {len(by_dist)}")
    missing_d = sorted(set(by_dist) - matched_dists)
    if missing_d:
        print("Unmatched districts:", missing_d)

    dist_geo = {
        "type": "FeatureCollection",
        "kind": "SCENARIO",
        "source_kinds": ["OBSERVED", "SCENARIO"],
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "note": "İBB 2017 bina stoku (yaş + kat sınıfı) ve İBB Mw 7,5 gece senaryosu 39 ilçe özeti. Mahalle dağılımı tekil binaya atanmaz.",
        "features": dist_feats,
    }
    (OUT_IST / "istanbul_39_ilce.geojson").write_text(json.dumps(dist_geo, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    # Save 39-district JSON summary + Kadikoy/Uskudar neighborhoods for evidence & UI
    ozet = {
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "kind": "SCENARIO",
        "source_kinds": ["OBSERVED", "SCENARIO"],
        "total_districts": len(by_dist),
        "total_neighborhoods": len(merged),
        "matched_district_polygons": len(matched_dists),
        "districts": sorted(by_dist.values(), key=lambda x: -x["debris_risk_index"]),
        "top_risk_neighborhoods": sorted(merged, key=lambda x: -x["debris_risk_index"])[:25],
    }
    (OUT_IST / "ibb_39_ilce_ozet.json").write_text(json.dumps(ozet, ensure_ascii=False, indent=2), encoding="utf-8")

    # 2) Fetch Kadikoy + Uskudar neighborhoods (admin_level=8 in Kadikoy-Uskudar bbox)
    q_mah = """
    [out:json][timeout:60];
    relation["boundary"="administrative"]["admin_level"="8"](40.945,28.995,41.090,29.130);
    out geom;
    """
    mah_raw = fetch_overpass(q_mah, "kadikoy_uskudar_mahalle_al8.json")
    ku_by_name: dict[str, dict[str, Any]] = {}
    for r in merged:
        if r["ilce_key"] in PILOT_DISTRICTS:
            ku_by_name[r["mahalle_key"]] = r
    # Common spelling variants between OSM and IBB in Kadikoy/Uskudar
    aliases = {
        "19 MAYIS": "19 MAY",
        "CAFERAGA": "CAFERAGA",
        "OSMANAGA": "OSMANAGA",
        "RASIMPASA": "RASIMPASA",
        "ZEYNEP KAMIL": "ZEYNEP KAMIL",
        "VALIDE I ATIK": "VALIDEI ATIK",
        "VALIDEI ATIK": "VALIDE I ATIK",
        "MIMAR SINAN": "MIMAR SINAN",
        "KUCUKSU": "KUCUKSU",
        "KUCUK CAMLICA": "KUCUK CAMLICA",
        "BUYUK CAMLICA": "BUYUK CAMLICA",
        "MEHMET AKIF ERSOY": "MEHMET AKIF ERSOY",
        "YAVUZTURK": "YAVUZ TURK",
        "YAVUZ TURK": "YAVUZTURK",
        "BULGURLU": "BULGURLU",
        "KISIKLI": "KISIKLI",
        "ALTUNIZADE": "ALTUNIZADE",
        "BARBAROS": "BARBAROS",
        "ACIBADEM": "ACIBADEM",
        "KOSUYOLU": "KOSUYOLU",
        "HASANPASA": "HASANPASA",
        "FENERBAHCE": "FENERBAHCE",
        "FENERYOLU": "FENERYOLU",
        "FIKIRTEPE": "FIKIRTEPE",
        "DUMLUPINAR": "DUMLUPINAR",
        "EGITIM": "EGITIM",
        "MERDIVENKOY": "MERDIVENKOY",
        "GOZTEPE": "GOZTEPE",
        "CADDEBOSTAN": "CADDEBOSTAN",
        "SUADIYE": "SUADIYE",
        "BOSTANCI": "BOSTANCI",
        "ERENKOY": "ERENKOY",
        "KOZYATAGI": "KOZYATAGI",
        "SAHRAYICEDIT": "SAHRAYICEDIT",
        "ZUHURATPASA": "ZUHURATPASA",
        "ZUHTUPASA": "ZUHTUPASA",
    }
    # Index also by compact (no spaces) for Turkish spacing diffs like YAVUZTURK vs YAVUZ TURK
    ku_compact = {re.sub(r"\s+", "", k): v for k, v in ku_by_name.items()}
    # Track Kadikoy vs Uskudar duplicate names (e.g. ACIBADEM exists in both!)
    ku_by_dist_name = {(r["ilce_key"], re.sub(r"\s+", "", r["mahalle_key"])): r
                       for r in merged if r["ilce_key"] in PILOT_DISTRICTS}

    mah_feats = []
    matched_uavt = set()
    for el in mah_raw.get("elements", []):
        tags = el.get("tags") or {}
        name = tags.get("name", "")
        key = norm_tr(name)
        ckey = re.sub(r"\s+", "", key)
        geom = relation_to_geom(el, simplify_tol=0.0002)
        if geom is None:
            continue
        cy = geom.centroid.y
        # Disambiguate Acibadem (north -> Uskudar, south -> Kadikoy)
        rec = None
        if ckey == "ACIBADEM":
            dkey = "USKUDAR" if cy >= 41.005 else "KADIKOY"
            rec = ku_by_dist_name.get((dkey, ckey))
            if rec and rec["uavt"] in matched_uavt:
                other = "KADIKOY" if dkey == "USKUDAR" else "USKUDAR"
                rec = ku_by_dist_name.get((other, ckey))
        else:
            # Prefer exact district match via centroid latitude (Kadikoy south of ~41.01, Uskudar north)
            for dtry in (("USKUDAR", "KADIKOY") if cy >= 41.01 else ("KADIKOY", "USKUDAR")):
                if (dtry, ckey) in ku_by_dist_name:
                    rec = ku_by_dist_name[(dtry, ckey)]
                    break
            if rec is None and ckey in ku_compact:
                rec = ku_compact[ckey]
            if rec is None and key in aliases:
                rec = ku_by_name.get(aliases[key])
        if rec is None or rec["uavt"] in matched_uavt:
            continue
        matched_uavt.add(rec["uavt"])
        props = dict(rec)
        props["osm_name"] = name
        mah_feats.append({"type": "Feature", "id": rec["uavt"], "properties": props, "geometry": round_coords(mapping(geom), 5)})

    mah_feats.sort(key=lambda f: (f["properties"]["ilce_key"], f["properties"]["mahalle_key"]))
    total_ku = sum(1 for r in merged if r["ilce_key"] in PILOT_DISTRICTS)
    print(f"Matched Kadikoy+Uskudar mahalle polygons: {len(matched_uavt)} / {total_ku}")
    missing_m = sorted(f"{r['ilce_adi']}/{r['mahalle_adi']}" for r in merged
                       if r["ilce_key"] in PILOT_DISTRICTS and r["uavt"] not in matched_uavt)
    if missing_m:
        print("Unmatched Kadikoy/Uskudar mahalle:", missing_m)

    exp_geo = {
        "type": "FeatureCollection",
        "kind": "SCENARIO",
        "source_kinds": ["OBSERVED", "SCENARIO"],
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "formula": "debris_risk_index = 0.40 * share_5plus_kat + 0.30 * share_pre1980 + 0.30 * min(1, 5 * severe_damage_ratio)",
        "note": "Mahalle düzeyi bina yaşı (1980 öncesi), kat sınıfı (5–9 ve 9–19 kat) ve İBB Mw 7,5 çok ağır+ağır hasar oranı. Tekil binaya atanmaz; dar sokak moloz kapanma ağırlığı içindir (kalibre değil).",
        "features": mah_feats,
    }
    (OUT_PILOT / "building_exposure.geojson").write_text(json.dumps(exp_geo, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("Wrote:", csv_out, OUT_IST / "istanbul_39_ilce.geojson", OUT_PILOT / "building_exposure.geojson")


if __name__ == "__main__":
    main()
