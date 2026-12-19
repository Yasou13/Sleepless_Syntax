"""Write the Atlasova SYNTHETIC city fixture to data/fixtures/atlasova (deterministic).

    python scripts/make_atlasova.py

Everything produced is SYNTHETIC (URUN_PLANI §3.1-3.4); no real place name.
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

import yaml

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from resilience import atlasova
from resilience.schema import write_json
from resilience.sources.city import save_city

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "data" / "fixtures" / "atlasova"


def _write_csv(rows, path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows([{k: ("" if v is None else v) for k, v in row.items()} for row in rows])


def write_atlasova(out: Path = DEFAULT_OUT, n: int = atlasova.N_DEFAULT, seed: int = 101) -> Path:
    city = atlasova.build_atlasova(n=n, seed=seed)
    save_city(city, out)
    flood_dir = out / "hazards" / "flood"
    flood_dir.mkdir(parents=True, exist_ok=True)
    for sc in atlasova.flood_scenarios(city):
        write_json(sc, flood_dir / f"{sc['scenario_id']}.json")

    inputs = out / "inputs"
    inputs.mkdir(exist_ok=True)
    rain = atlasova.monthly_rainfall()
    _write_csv(rain, inputs / "rainfall_monthly.csv")
    _write_csv(atlasova.reservoirs(n), inputs / "reservoirs.csv")
    variants = atlasova.drought_variant_series(rain)
    _write_csv(variants["orta"], inputs / "reservoir_levels.csv")
    _write_csv(variants["cok_iyi"], inputs / "reservoir_levels_cok_iyi.csv")
    _write_csv(variants["cok_kotu"], inputs / "reservoir_levels_cok_kotu.csv")
    write_json(atlasova.drought_variants_spec(), inputs / "drought_variants.json")
    write_json(atlasova.flood_polygon(n), inputs / "hazard_flood.geojson")
    write_json(atlasova.districts_geojson(n), inputs / "districts.geojson")
    write_json(atlasova.urban_heat_grid(city, n), inputs / "urban_heat_grid.geojson")
    write_json(atlasova.greening_candidates(n), inputs / "greening_candidates.geojson")
    _write_csv(atlasova.COST_TABLE_ROWS, inputs / "intervention_costs.csv")
    (inputs / "earthquake_scenarios.yaml").write_text(
        "# Atlasova SYNTHETIC 'olursa' deprem senaryoları (A3); deprem tahmini değildir.\n"
        + yaml.safe_dump({"scenarios": atlasova.earthquake_scenarios(n)}, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--n", type=int, default=atlasova.N_DEFAULT)
    parser.add_argument("--seed", type=int, default=101)
    args = parser.parse_args(argv)
    print(write_atlasova(args.out, args.n, args.seed))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
