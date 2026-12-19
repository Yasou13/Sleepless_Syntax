"""Export the Atlasova street map drawn by the website (web/site.js) and the panel (web/app.js).

Reads only the committed SYNTHETIC fixture (drive graph, districts, reservoirs) and the
generator's own river/canal constants; writes web/public/data/site/atlasova_map.json.
Run: python scripts/export_site_map.py
"""
from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path

import networkx as nx

from resilience.atlasova import CANAL_ROW, N_DEFAULT, RIVER_COL, SPACING_DEG
from resilience.schema import dumps_strict

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "data" / "fixtures" / "atlasova"
OUT = ROOT / "web" / "public" / "data" / "site" / "atlasova_map.json"


def build() -> dict:
    graph = nx.read_graphml(FIXTURE / "drive.graphml")
    roads, seen = [], set()
    for u, v, d in graph.edges(data=True):
        seg = d["physical_segment_id"]
        if seg in seen:  # both directions of one physical segment are one line on the map
            continue
        seen.add(seg)
        a, b = graph.nodes[u], graph.nodes[v]
        roads.append({"id": seg, "name": d.get("name", ""), "class": d.get("highway", ""),
                      "bridge": d.get("bridge") == "yes",
                      "coords": [[float(a["x"]), float(a["y"])], [float(b["x"]), float(b["y"])]]})
    roads.sort(key=lambda r: r["id"])

    districts = json.loads((FIXTURE / "inputs" / "districts.geojson").read_text(encoding="utf-8"))
    with (FIXTURE / "inputs" / "reservoirs.csv").open(encoding="utf-8") as fh:
        reservoirs = [{"id": r["reservoir_id"], "name": r["name"], "coords": [float(r["lon"]), float(r["lat"])]}
                      for r in csv.DictReader(fh)]

    # River runs between grid columns RIVER_COL-1 and RIVER_COL; the east-bank canal between rows CANAL_ROW-1 and CANAL_ROW.
    top = (N_DEFAULT - 1) * SPACING_DEG
    river_x = (RIVER_COL - 0.5) * SPACING_DEG
    canal_y = (CANAL_ROW - 0.5) * SPACING_DEG
    water = [
        {"kind": "river", "name": "Atlasova Nehri", "coords": [[river_x, 0.0], [river_x, top]]},
        {"kind": "canal", "name": "Ova Kanalı", "coords": [[river_x, canal_y], [top, canal_y]]},
    ]
    return {
        "schema_version": "1",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "kind": "SYNTHETIC",
        "source_kinds": ["SYNTHETIC"],
        "provenance": {"city_id": "atlasova", "generator": "scripts/export_site_map.py",
                       "source": "data/fixtures/atlasova (drive.graphml, inputs/districts.geojson, inputs/reservoirs.csv)"},
        "spacing_deg": SPACING_DEG,
        "roads": roads,
        "districts": [{"name": f["properties"]["district"], "building_period": f["properties"]["building_period"],
                       "usage": f["properties"]["usage"], "ring": f["geometry"]["coordinates"][0]}
                      for f in districts["features"]],
        "water": water,
        "reservoirs": reservoirs,
    }


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(dumps_strict(build(), indent=None, separators=(",", ":")), encoding="utf-8")
    print(OUT.relative_to(ROOT), OUT.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
