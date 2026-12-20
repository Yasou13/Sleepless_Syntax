"""Live city and scenario loading for the API (H06: split out of server.py).

City bundles and base scenarios are cached per process. ``resilience.server`` re-exports these names,
so existing imports keep working.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


from resilience.hazards.earthquake import load_scenarios, simulate
from resilience.sources.city import flood_scenario_paths, load_city, load_flood_scenario, resolve_city_dir
from resilience.whatif import apply_flood_whatif_scenario

ROOT = Path(__file__).resolve().parents[1]
WEB_DIR = ROOT / "web"
DATA_DIR = WEB_DIR / "public" / "data"

LIVE_CITY_CONFIGS: dict[str, Path] = {
    "atlasova": ROOT / "configs" / "atlasova.yaml",
    "valencia_south": ROOT / "configs" / "valencia_south.yaml",
    "manisa_center": ROOT / "configs" / "manisa_center.yaml",
    "istanbul_kadikoy_uskudar": ROOT / "configs" / "istanbul_kadikoy_uskudar.yaml",
}

LIVE_HAZARDS: dict[str, list[str]] = {
    "atlasova": ["flood"],
    "valencia_south": ["flood"],
    "manisa_center": ["earthquake"],
    "istanbul_kadikoy_uskudar": ["earthquake"],
}
_CITY_CACHE: dict[str, Any] = {}
_SCENARIO_CACHE: dict[tuple[str, str, str], dict[str, Any]] = {}
_PACKAGE_FILES = ("manifest.json", "core.geojson", "drive.graphml", "walk.graphml", "demand.geojson", "facilities.geojson")


def city_package_ready(city_id: str) -> bool:
    """True when the city's network package is installed (B10: no live ops without it)."""
    cfg_path = LIVE_CITY_CONFIGS.get(city_id)
    if cfg_path is None or not cfg_path.is_file():
        return False
    try:
        root = resolve_city_dir(cfg_path)
    except Exception:
        return False
    return all((Path(root) / name).exists() for name in _PACKAGE_FILES)


def _get_city(city_id: str):
    if city_id not in LIVE_CITY_CONFIGS:
        raise KeyError(f"Desteklenmeyen canlı şehir: {city_id}")
    if city_id not in _CITY_CACHE:
        _CITY_CACHE[city_id] = load_city(LIVE_CITY_CONFIGS[city_id])
    return _CITY_CACHE[city_id]


def _load_earthquake_cfg(city_id: str, scenario_id: str) -> dict[str, Any]:
    candidates = [
        ROOT / "data" / "inputs" / city_id / "earthquake_scenarios.yaml",
        ROOT / "data" / "fixtures" / city_id / "inputs" / "earthquake_scenarios.yaml",
    ]
    for path in candidates:
        if path.is_file():
            scs = load_scenarios(path)
            for s in scs:
                if s["id"] == scenario_id:
                    return s
            if scs:
                return scs[0]
    raise KeyError(f"Deprem senaryosu bulunamadı: {city_id}/{scenario_id}")


def _build_earthquake_deterministic_scenario(city, city_id: str, scenario_id: str) -> dict[str, Any]:
    """Build a deterministic expected-impact earthquake scenario (fast, repeatable)
    from exported hazard probabilities or a quick seeded Monte Carlo run."""
    key = (city_id, "earthquake", scenario_id)
    if key in _SCENARIO_CACHE:
        return _SCENARIO_CACHE[key]

    eq_cfg = _load_earthquake_cfg(city_id, scenario_id)
    haz_path = DATA_DIR / city_id / "scenarios" / "earthquake" / scenario_id / "hazard.geojson"
    seg_probs: dict[str, dict[str, float]] = {}

    if haz_path.is_file():
        gj = json.loads(haz_path.read_text(encoding="utf-8"))
        for feat in gj.get("features") or []:
            props = feat.get("properties") or {}
            if props.get("layer") != "segment":
                continue
            seg_id = str(props.get("physical_segment_id") or feat.get("id") or "")
            if not seg_id:
                continue
            p_closed = float(props.get("closure_probability") or 0.0)
            seg_probs[seg_id] = {"closed": p_closed, "slow": max(0.0, min(0.5, p_closed * 0.5))}

    if not seg_probs:
        sim = simulate(city, eq_cfg, realizations=5, seed=42)
        for row in sim.get("segment_probabilities") or []:
            seg_id = str(row["physical_segment_id"])
            p_closed = float(row.get("closure_probability") or 0.0)
            seg_probs[seg_id] = {"closed": p_closed, "slow": max(0.0, min(0.5, p_closed * 0.5))}

    # Map segment IDs to graph edges for direct flood-format edge_impacts
    edges_by_seg: dict[str, list[tuple[Any, Any, Any, dict[str, Any]]]] = {}
    for u, v, k, data in city.drive.edges(keys=True, data=True):
        seg = str(data.get("physical_segment_id") or "")
        if seg:
            edges_by_seg.setdefault(seg, []).append((u, v, k, data))

    impacts = []
    road_evidence = []
    # Keep top impacted segments so live optimization runs in <2s while capturing key corridors.
    ranked_segs = sorted(seg_probs.items(), key=lambda kv: -kv[1]["closed"])
    for seg_id, probs in ranked_segs:
        p_closed = probs["closed"]
        if p_closed < 0.20:
            continue
        is_closed = p_closed >= 0.35
        status = "closed" if is_closed else "slow"
        road_evidence.append({
            "physical_segment_id": seg_id,
            "damage_class": "Damaged" if is_closed else "Possibly damaged",
        })
        for u, v, k, data in edges_by_seg.get(seg_id, []):
            reopen_cost = round(max(0.5, float(data.get("length_m") or 150.0) / 1000.0), 3)
            impacts.append({
                "u": u,
                "v": v,
                "key": k,
                "physical_segment_id": seg_id,
                "status": status,
                "multiplier": None if is_closed else 2.5,
                "reopen_cost_units": reopen_cost,
                "reason": f"Deprem beklenen kapanma olasılığı %{round(p_closed * 100)}",
            })

    sc = {
        "schema_version": "2",
        "city_id": city_id,
        "scenario_id": scenario_id,
        "hazard_type": "earthquake",
        "kind": "SCENARIO",
        "network": "drive",
        "edge_impacts": impacts,
        "road_evidence": road_evidence,
        "segment_probabilities": seg_probs,
        "disabled_facility_ids": list(eq_cfg.get("disabled_facility_ids") or []),
        "assumptions": [
            f"Deprem canlı senaryo: M{eq_cfg['magnitude']:g}, derinlik {eq_cfg['depth_km']:g} km (olursa senaryosu, tahmin değildir).",
            "Canlı modda ≥%35 kapanma olasılıklı yollar kapalı (enkaz/hasar), %20–35 arası yavaşlamış (kontrol) kabul edilir.",
        ],
    }
    _SCENARIO_CACHE[key] = sc
    return sc


def _load_base_scenario(city, city_id: str, hazard: str, scenario_id: str | None) -> dict[str, Any]:
    hz = hazard.lower()
    if hz == "flood":
        paths = flood_scenario_paths(city)
        if not paths:
            raise KeyError(f"{city_id} için sel senaryosu yok")
        # H04: an unknown scenario id is an error, never a silent fallback to the first file.
        if scenario_id:
            chosen = next((p for p in paths if p.stem == scenario_id), None)
            if chosen is None:
                raise LookupError(f"Bilinmeyen senaryo: {scenario_id}")
        else:
            chosen = paths[0]
        key = (city_id, "flood", chosen.stem)
        if key not in _SCENARIO_CACHE:
            from dataclasses import asdict, is_dataclass
            raw = load_flood_scenario(chosen, city)
            _SCENARIO_CACHE[key] = asdict(raw) if is_dataclass(raw) else dict(raw)
        return _SCENARIO_CACHE[key]
    if hz == "earthquake":
        eq_id = scenario_id
        if not eq_id:
            city_meta = json.loads((DATA_DIR / city_id / "city.json").read_text(encoding="utf-8"))
            eq_id = (city_meta.get("default_cases") or {}).get("earthquake")
            if not eq_id:
                eq_id = city_meta["scenarios"]["earthquake"][0]["scenario_id"]
        known = {s.get("scenario_id") for s in (json.loads((DATA_DIR / city_id / "city.json").read_text(encoding="utf-8"))
                                                .get("scenarios") or {}).get("earthquake") or []}
        if known and eq_id not in known:
            raise LookupError(f"Bilinmeyen senaryo: {eq_id}")
        return _build_earthquake_deterministic_scenario(city, city_id, eq_id)
    raise ValueError(f"Canlı ağ optimizasyonu için desteklenmeyen tehlike: {hazard}")


def _segment_geometry_map(city_id: str, hazard: str, scenario_id: str) -> dict[str, Any]:
    """Load GeoJSON geometries for hazard segments from web/public/data."""
    haz_path = DATA_DIR / city_id / "scenarios" / hazard / scenario_id / "hazard.geojson"
    if not haz_path.is_file():
        return {}
    gj = json.loads(haz_path.read_text(encoding="utf-8"))
    by_id: dict[str, Any] = {}
    for feat in gj.get("features") or []:
        props = feat.get("properties") or {}
        for k in (feat.get("id"), props.get("intervention_id"), props.get("physical_segment_id")):
            if k:
                by_id.setdefault(str(k), []).append(feat["geometry"])
    return by_id


def _apply_custom_overrides(
    city,
    base_sc: dict[str, Any],
    *,
    protected_segments: list[str] | None = None,
    disabled_facility_ids: list[str] | None = None,
    extra_closed_segments: list[str] | None = None,
    stress_multiplier: float = 1.0,
) -> dict[str, Any]:
    sc = apply_flood_whatif_scenario(
        base_sc,
        protected_segments=protected_segments or (),
        protect_hospitals=False,
        stress_multiplier=max(0.5, min(4.0, float(stress_multiplier or 1.0))),
    )
    if disabled_facility_ids is not None:
        sc["disabled_facility_ids"] = [str(x) for x in disabled_facility_ids]
    if extra_closed_segments:
        existing_segs = {str(imp.get("physical_segment_id")) for imp in sc.get("edge_impacts") or []}
        extras = [str(s) for s in extra_closed_segments if str(s) not in existing_segs]
        if extras:
            extra_set = set(extras)
            for u, v, k, data in city.drive.edges(keys=True, data=True):
                seg = str(data.get("physical_segment_id") or "")
                if seg in extra_set:
                    reopen_cost = round(max(0.5, float(data.get("length_m") or 150.0) / 1000.0), 3)
                    sc["edge_impacts"].append({
                        "u": u,
                        "v": v,
                        "key": k,
                        "physical_segment_id": seg,
                        "status": "closed",
                        "multiplier": None,
                        "reopen_cost_units": reopen_cost,
                        "reason": "Kullanıcı canlı 'Ne Olursa?' kapanışı",
                    })
    sc["scenario_id"] = base_sc.get("scenario_id", sc.get("scenario_id"))
    sc["hazard_type"] = base_sc.get("hazard_type", "flood")
    return sc
