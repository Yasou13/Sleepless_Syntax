"""Offline-first Kişi 3 flood demo CLI."""

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

import networkx as nx

from resilience.evaluate import GAIN_LABEL, equity_proxy, sensitivity_analysis, stage_comparison, validate_report
from resilience.optimize import plan


DEFAULT_CITY = Path("configs/valencia_south.yaml")
DEFAULT_REPORT = Path("reports/member3/demo_results.json")


def build_fixture():
    """Construct the frozen SYNTHETIC v2 demo locally, without test or loader imports."""
    coordinates = {
        "A": (-0.41, 39.44), "B": (-0.40, 39.44), "C": (-0.39, 39.44),
        "D": (-0.38, 39.44), "E": (-0.39, 39.45), "F": (-0.38, 39.45),
    }
    graph = nx.MultiDiGraph(kind="SYNTHETIC")
    for node, (lon, lat) in coordinates.items():
        graph.add_node(node, x=lon, y=lat)
    edges = [
        ("A", "B", "0", "AB", 120), ("B", "A", "0", "AB", 120),
        ("B", "C", "0", "BC", 120), ("C", "B", "0", "BC", 120),
        ("B", "C", "1", "BC_ALT", 360), ("C", "B", "1", "BC_ALT", 360),
        ("C", "D", "0", "CD", 120), ("D", "C", "0", "CD", 120),
        ("C", "E", "0", "CE", 120), ("E", "C", "0", "CE", 120),
        ("E", "F", "0", "EF", 120),
    ]
    for u, v, key, segment, seconds in edges:
        graph.add_edge(u, v, key=key, physical_segment_id=segment,
                       travel_time_s=seconds, length_m=1000)

    demand = []
    for cell_id, node, pop in [("a", "A", 100), ("b", "B", 80), ("c", "C", 60),
                               ("d", "D", 40), ("e", "E", 50), ("f", "F", 20), ("x", None, 10)]:
        point = coordinates[node] if node is not None else (-0.42, 39.43)
        status = "unmapped" if node is None else "mapped"
        demand.append({"cell_id": cell_id, "pop_est": pop, "drive_node_id": node, "walk_node_id": node,
                       "in_core": True, "snap_status": {"drive": status, "walk": status},
                       "geometry": {"type": "Point", "coordinates": list(point)}})

    facilities = []
    for facility_id, node, facility_type in [("H1", "D", "hospital"), ("H2", "F", "hospital"),
                                             ("K1", "B", "cooling_candidate"), ("K2", "E", "cooling_candidate")]:
        facilities.append({"facility_id": facility_id, "type": facility_type, "drive_node_id": node,
                           "walk_node_id": node, "availability": "assumed", "capacity": None,
                           "cost_units": 1 if facility_type == "cooling_candidate" else None,
                           "source": "SYNTHETIC", "geometry": {"type": "Point", "coordinates": list(coordinates[node])}})

    closed = ["BC", "BC_ALT", "CE"]
    city = {
        "city_id": "tiny_city", "kind": "SYNTHETIC",
        "manifest": {"schema_version": "2", "city_id": "tiny_city", "kind": "SYNTHETIC"},
        "drive": graph, "walk": graph.copy(), "demand": demand, "facilities": facilities,
        "flood_closed_segments": closed, "heat_weights": {cell["cell_id"]: 1.5 for cell in demand},
        "heat_candidate_ids": ["K1", "K2"], "threshold_s": 300, "budget_units": 1, "seed": 42,
    }
    scenario = {
        "schema_version": "2", "city_id": "tiny_city", "scenario_id": "synthetic_flood",
        "hazard_type": "flood", "kind": "SCENARIO", "valid_time": "2025-01-01T00:00:00Z",
        "assumptions": ["SYNTHETIC fixture, temsili zaman ve yol kapanma senaryosu"],
        "source_refs": [{"kind": "SYNTHETIC"}],
        "edge_impacts": [{"u": u, "v": v, "key": key, "physical_segment_id": segment,
                          "status": "closed", "multiplier": None, "reopen_cost_units": 1,
                          "reason": "SYNTHETIC fixture kapanma senaryosu"}
                         for u, v, key, segment, _ in edges if segment in closed],
    }
    # Demo aggregation only: the frozen cells themselves are unchanged.
    regions = {cell["cell_id"]: "west_demo" if cell["geometry"]["coordinates"][0] < -0.395 else "east_demo"
               for cell in demand}
    return city, scenario, regions


def _fixture_inputs(reason):
    city, scenario, regions = build_fixture()
    return city, scenario, regions, "fixture", reason, "SYNTHETIC tiny_city v2"


def _load_inputs(city_path, scenario_path, force_fixture):
    if force_fixture:
        if scenario_path is not None:
            raise ValueError("--fixture ve --scenario birlikte kullanılamaz")
        return _fixture_inputs("--fixture seçildi")

    # The v2 convention uses data/processed/<city_id> for the city bundle.
    if city_path.is_dir():
        bundle = city_path
    elif city_path.name == "manifest.json":
        bundle = city_path.parent
    else:
        bundle = Path("data/processed") / city_path.stem
    required = ("manifest.json", "core.geojson", "drive.graphml", "walk.graphml", "demand.geojson", "facilities.geojson")
    missing = [name for name in required if not (bundle / name).is_file()]
    if missing:
        if scenario_path is not None:
            raise ValueError(f"Seçilen senaryo için şehir paketi eksik: {bundle}")
        return _fixture_inputs(f"Şehir paketi eksik: {bundle} ({', '.join(missing)})")

    if scenario_path is None:
        scenarios = sorted((bundle / "hazards" / "flood").glob("*.json"))
        if not scenarios:
            return _fixture_inputs(f"Şehir paketinde sel senaryosu bulunamadı: {bundle}")
        scenario_path = scenarios[0]
    if not scenario_path.is_file():
        raise ValueError(f"Sel senaryosu bulunamadı: {scenario_path}")

    # Person 1 owns this production loader. Import it only when a package is present.
    try:
        from resilience.sources.city import load_city
    except ModuleNotFoundError as exc:
        if exc.name not in {"resilience.sources", "resilience.sources.city"}:
            raise
        return _fixture_inputs("Kişi 1 şehir loader'ı henüz mevcut değil")
    city = load_city(bundle)
    with scenario_path.open(encoding="utf-8") as stream:
        scenario = json.load(stream)
    return city, scenario, None, "city_bundle", None, str(scenario_path)


def _write_report(report, output):
    validate_report(report)
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=output.parent,
                                         suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(report, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")
        os.replace(temporary, output)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()


def run(args):
    city, scenario, regions, mode, fallback_reason, scenario_source = _load_inputs(args.city, args.scenario, args.fixture)
    threshold_min = args.threshold_min if args.threshold_min is not None else (5 if mode == "fixture" else 30)
    options = {"max_candidates": args.max_candidates, "time_budget_s": args.time_budget_s}
    result = plan(city, scenario, args.budget, threshold_min * 60, args.method, args.seed, **options)
    report = {
        **result, "result_label": GAIN_LABEL, "requested_city": str(args.city),
        "data_mode": mode,
        "real_data_status": "NOT MET" if mode == "fixture" or "SYNTHETIC" in result["source_kinds"] else "UNVERIFIED",
        "fallback_reason": fallback_reason, "scenario_source": scenario_source,
        "scenario_assumptions": scenario.get("assumptions", []),
        "stage_comparison": stage_comparison(result),
        "sensitivity": sensitivity_analysis(city, scenario, result),
        "equity": equity_proxy(city, result, regions,
                               region_basis="SYNTHETIC demo bölge ayrımı, boylam -0.395" if mode == "fixture" else None),
    }
    _write_report(report, args.output)

    print(f"{result['city_id']} | {result['kind']} | {', '.join(result['source_kinds'])}")
    if fallback_reason:
        print(f"Fixture modu ({fallback_reason}). Gerçek şehir kriteri: NOT MET.")
    print("Aşama          Erişebilen   Erişemeyen (mapped)   Eşlenmemiş")
    for row in report["stage_comparison"]:
        print(f"{row['stage']:<15}{row['accessible_pop_est']:>10g}{row['inaccessible_mapped_pop_est']:>21g}{row['unmapped_pop']:>15g}")
    print(f"{GAIN_LABEL}: {result['gain_accessible_pop_est']:g}")
    print(f"Rapor: {args.output}")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description="Resilience Atlas v2 sel senaryosu değerlendirme CLI")
    commands = parser.add_subparsers(dest="command", required=True)
    command = commands.add_parser("run", help="Yerel şehir veya SYNTHETIC fixture ile plan üret")
    command.add_argument("--city", type=Path, default=DEFAULT_CITY)
    command.add_argument("--hazard", choices=["flood"], default="flood")
    command.add_argument("--budget", type=float, default=5)
    command.add_argument("--seed", type=int, default=42)
    command.add_argument("--fixture", action="store_true", help="Ağsız tiny_city fixture kullan")
    command.add_argument("--scenario", type=Path, help="Yerel sel senaryosu JSON yolu")
    command.add_argument("--threshold-min", type=float, help="Erişim eşiği dakika (fixture 5, şehir paketi 30)")
    command.add_argument("--method", choices=["greedy", "random", "cheapest", "exhaustive"], default="greedy")
    command.add_argument("--max-candidates", type=int, default=32)
    command.add_argument("--time-budget-s", type=float, default=10.0)
    command.add_argument("--output", type=Path, default=DEFAULT_REPORT)
    args = parser.parse_args(argv)
    try:
        run(args)
    except (ValueError, OSError, ImportError, nx.NetworkXException) as exc:
        print(f"Hata: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
