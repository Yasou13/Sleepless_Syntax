"""F04: give every road step of a ready plan a place a person can find.

For each step of the published flood/earthquake plans, the step's own segment geometry in the scenario's
hazard.geojson (same ``intervention_id``) gives a midpoint coordinate. The nearest *named* road in the city's
roads_major.geojson within 250 m gives a "near" name for unnamed segments. The id itself stays the
permanent key that the list, the map and the GeoJSON export share. Nothing is invented: a step without
geometry or without a named road nearby keeps those fields empty.

    python scripts/annotate_step_locations.py
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from resilience.schema import dumps_strict  # noqa: E402

DATA = ROOT / "web" / "public" / "data"
NEAR_M = 250.0


def _lines(geom: dict) -> list[list[list[float]]]:
    if geom["type"] == "LineString":
        return [geom["coordinates"]]
    if geom["type"] == "MultiLineString":
        return geom["coordinates"]
    return []


def _midpoint(lines: list[list[list[float]]]) -> tuple[float, float] | None:
    pts = [p for line in lines for p in line]
    if not pts:
        return None
    line = max(lines, key=len)
    return tuple(line[len(line) // 2]) if len(line) % 2 else tuple(
        (a + b) / 2 for a, b in zip(line[len(line) // 2 - 1], line[len(line) // 2]))


def _dist_m(p: tuple[float, float], a: list[float], b: list[float]) -> float:
    kx = 111_320.0 * math.cos(math.radians(p[1]))
    ky = 110_540.0
    ax, ay, bx, by, px, py = a[0] * kx, a[1] * ky, b[0] * kx, b[1] * ky, p[0] * kx, p[1] * ky
    dx, dy = bx - ax, by - ay
    t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _nearest_named(point, roads) -> tuple[str | None, float | None]:
    best = (None, None)
    for name, lines in roads:
        for line in lines:
            for a, b in zip(line, line[1:]):
                d = _dist_m(point, a, b)
                if d <= NEAR_M and (best[1] is None or d < best[1]):
                    best = (name, d)
    return best


def annotate_city(city_dir: Path) -> int:
    roads_path = city_dir / "layers" / "roads_major.geojson"
    roads = []
    if roads_path.is_file():
        for f in json.loads(roads_path.read_text(encoding="utf-8"))["features"]:
            if f["properties"].get("name") and f.get("geometry"):
                roads.append((f["properties"]["name"], _lines(f["geometry"])))
    done = 0
    for hazard in ("flood", "earthquake"):
        for plans_path in sorted((city_dir / "scenarios" / hazard).glob("*/plans.json")):
            hz_path = plans_path.parent / "hazard.geojson"
            if not hz_path.is_file():
                continue
            geom = {}
            for f in json.loads(hz_path.read_text(encoding="utf-8"))["features"]:
                iid = f["properties"].get("intervention_id")
                if iid and f.get("geometry"):
                    geom.setdefault(iid, []).extend(_lines(f["geometry"]))
            doc = json.loads(plans_path.read_text(encoding="utf-8"))
            cache: dict[str, dict] = {}
            for p in doc["plans"]:
                for s in p.get("steps") or []:
                    iid = s.get("intervention_id")
                    if iid not in cache:
                        lines = geom.get(iid) or [l for sid in s.get("segment_ids") or [] for l in geom.get(sid, [])]
                        mid = _midpoint(lines) if lines else None
                        name, dist = _nearest_named(mid, roads) if mid else (None, None)
                        cache[iid] = {"location": [round(mid[0], 6), round(mid[1], 6)] if mid else None,
                                      "near_road": name, "near_road_m": round(dist) if dist is not None else None}
                    s.update(cache[iid])
                    done += 1
            plans_path.write_text(dumps_strict(doc, indent=None, separators=(",", ":"), sort_keys=True) + "\n",
                                  encoding="utf-8")
    return done


def main() -> None:
    for city_dir in sorted(p for p in DATA.iterdir() if (p / "city.json").is_file()):
        n = annotate_city(city_dir)
        if n:
            print(city_dir.name, n, "steps")


if __name__ == "__main__":
    main()
