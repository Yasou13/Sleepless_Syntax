"""Write the SYNTHETIC grid city fixture to data/fixtures/grid_city (deterministic).

    python scripts/make_grid_city.py            # n=24, seed=7

The fixture is SYNTHETIC: no real place, used for tests and the offline demo.
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

import yaml

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from resilience.schema import write_json
from resilience.sources.city import save_city
from resilience import synthetic

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "data" / "fixtures" / "grid_city"


def _write_csv(rows, path):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows([{k: ("" if v is None else v) for k, v in row.items()} for row in rows])


def write_grid_city(out: Path = DEFAULT_OUT, n: int = 24, seed: int = 7) -> Path:
    city = synthetic.build_grid_city(n, seed=seed)
    save_city(city, out)
    flood_dir = out / "hazards" / "flood"
    flood_dir.mkdir(parents=True, exist_ok=True)
    write_json(synthetic.flood_scenario(city, n=n), flood_dir / "synthetic_flood.json")
    inputs = out / "inputs"
    inputs.mkdir(exist_ok=True)
    rain = synthetic.monthly_rainfall()
    _write_csv(rain, inputs / "rainfall_monthly.csv")
    _write_csv(synthetic.reservoirs(n), inputs / "reservoirs.csv")
    _write_csv(synthetic.reservoir_levels(rain), inputs / "reservoir_levels.csv")
    write_json(synthetic.flood_polygon(n), inputs / "hazard_flood.geojson")
    write_json(synthetic.urban_heat_grid(city, n), inputs / "urban_heat_grid.geojson")
    write_json(synthetic.greening_candidates(n), inputs / "greening_candidates.geojson")
    (inputs / "earthquake_scenarios.yaml").write_text(
        "# SYNTHETIC 'olursa' senaryoları; deprem tahmini değildir.\n"
        + yaml.safe_dump({"scenarios": synthetic.earthquake_scenarios(n)}, allow_unicode=True, sort_keys=False),
        encoding="utf-8")
    return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--n", type=int, default=24)
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args(argv)
    print(write_grid_city(args.out, args.n, args.seed))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
