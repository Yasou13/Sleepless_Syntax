"""Classify every module of a city as READY / DEGRADED / MISSING (MVP §5.2).

    python scripts/city_readiness.py --city configs/manisa_center.yaml
Writes reports/readiness/<city_id>.json and prints a short table.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from resilience.readiness import city_readiness
from resilience.schema import write_json

ROOT = Path(__file__).resolve().parents[1]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--city", required=True, help="configs/<city>.yaml")
    parser.add_argument("--out-dir", type=Path, default=ROOT / "reports" / "readiness")
    args = parser.parse_args(argv)
    report = city_readiness(args.city)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    out = args.out_dir / f"{report['city_id']}.json"
    write_json(report, out)
    for name, module in report["modules"].items():
        reason = f" — {module['reason']}" if module.get("reason") else ""
        print(f"{name:11s} {module['status']:9s}{reason}")
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
