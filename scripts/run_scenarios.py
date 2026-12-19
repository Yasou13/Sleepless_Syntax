"""Compute every READY/DEGRADED module of a city over the budget x threshold grid.

    python scripts/run_scenarios.py --city configs/grid_city.yaml
Outputs: reports/scenarios/<city_id>/ (slim PlanResults, drought status, action_plan.json).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from resilience.pipeline import run_scenarios


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--city", required=True, help="configs/<city>.yaml")
    parser.add_argument("--out", type=Path, default=None, help="default: reports/scenarios")
    parser.add_argument("--no-timesfm", action="store_true", help="TimesFM'i hiç deneme (yalnız baseline)")
    args = parser.parse_args(argv)
    summary = run_scenarios(args.city, args.out, use_timesfm=not args.no_timesfm)
    print(f"[run] OK: {summary['city_id']} -> modüller: {', '.join(summary['modules'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
