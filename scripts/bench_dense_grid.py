"""SYNTHETIC dense 2D grid benchmark (n x n lattice, bidirectional streets, a closed river band).

Usage: python scripts/bench_dense_grid.py --n 224 --budget 10   (224 x 224 ≈ 50k nodes)
Prints one JSON line per method; numbers are runtime evidence only, not city results."""
from __future__ import annotations

import argparse
import json
import random
from time import perf_counter

import networkx as nx

from resilience.optimize import plan


def dense_city(n: int, seed: int = 42):
    rng = random.Random(seed)
    g = nx.MultiDiGraph()
    node = lambda i, j: f"n{i}_{j}"
    for i in range(n):
        for j in range(n):
            g.add_node(node(i, j), x=j * 0.001, y=i * 0.001)
    seg = 0
    impacts = []
    river = n // 2
    for i in range(n):
        for j in range(n):
            for di, dj in ((0, 1), (1, 0)):
                a, b = (i, j), (i + di, j + dj)
                if b[0] >= n or b[1] >= n:
                    continue
                seg += 1
                sid = f"s{seg:07d}"
                for u, v in ((a, b), (b, a)):
                    g.add_edge(node(*u), node(*v), key="0", physical_segment_id=sid, travel_time_s=30.0,
                               length_m=100.0)
                # the river band row: every crossing closed, a few slowed elsewhere
                if di == 1 and i == river - 1:
                    cost = float(rng.choice((1, 2, 3)))
                    for u, v in ((a, b), (b, a)):
                        impacts.append({"u": node(*u), "v": node(*v), "key": "0", "physical_segment_id": sid,
                                        "status": "closed", "multiplier": None,
                                        "reopen_cost_units": cost, "reason": "SYNTHETIC"})
    demand = [{"cell_id": f"c{i}_{j}", "pop_est": 10.0, "drive_node_id": node(i, j), "walk_node_id": node(i, j),
               "in_core": True, "snap_status": {"drive": "snapped", "walk": "snapped"}}
              for i in range(0, n, 2) for j in range(0, n, 2)]
    facilities = [{"facility_id": "H1", "type": "hospital", "drive_node_id": node(n // 4, n // 2),
                   "walk_node_id": node(n // 4, n // 2), "availability": "assumed", "capacity": None,
                   "cost_units": None, "source": "SYNTHETIC"}]
    city = {"city_id": "dense", "kind": "SYNTHETIC", "drive": g, "walk": g, "demand": demand,
            "facilities": facilities, "manifest": {"schema_version": "2", "city_id": "dense", "kind": "SYNTHETIC"}}
    scenario = {"schema_version": "2", "city_id": "dense", "scenario_id": "river", "hazard_type": "flood",
                "kind": "SCENARIO", "assumptions": [], "source_refs": [{"kind": "SYNTHETIC"}], "edge_impacts": impacts}
    return city, scenario


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--n", type=int, default=224)
    ap.add_argument("--budget", type=float, default=10)
    ap.add_argument("--threshold-s", type=float, default=1800)
    ap.add_argument("--time-budget-s", type=float, default=10)
    args = ap.parse_args()
    t0 = perf_counter()
    city, scenario = dense_city(args.n)
    build_s = perf_counter() - t0
    t0 = perf_counter()
    result = plan(city, scenario, args.budget, args.threshold_s, time_budget_s=args.time_budget_s, grouping="road")
    print(json.dumps({"kind": "SYNTHETIC", "nodes": len(city["drive"]), "edges": city["drive"].number_of_edges(),
                      "closed_segments": len({e["physical_segment_id"] for e in scenario["edge_impacts"]}),
                      "build_s": round(build_s, 2), "plan_s": round(perf_counter() - t0, 2),
                      "methods": {r["method"]: {"status": r["status"], "runtime_s": round(r["runtime_s"], 2),
                                                "gain": r.get("gain_accessible_pop_est")} for r in result["comparisons"]},
                      "candidate_count": result["candidate_count"], "total_candidate_count": result["total_candidate_count"]}))


if __name__ == "__main__":
    main()
