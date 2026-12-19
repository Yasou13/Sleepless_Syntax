"""Export a city's scenario outputs for the static web site (MVP §6).

    python scripts/run_scenarios.py --city configs/grid_city.yaml
    python scripts/export_web.py --city configs/grid_city.yaml --out web/public/data
Then: python -m http.server -d web 8000  ->  http://localhost:8000
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from resilience.web_export import export_city

ROOT = Path(__file__).resolve().parents[1]


def default_generated_at() -> str:
    """SOURCE_DATE_EPOCH (reproducible builds) or now, UTC, seconds precision."""
    epoch = os.environ.get("SOURCE_DATE_EPOCH")
    moment = datetime.fromtimestamp(int(epoch), timezone.utc) if epoch else datetime.now(timezone.utc)
    return moment.replace(microsecond=0).isoformat()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--city", required=True, help="configs/<city>.yaml")
    parser.add_argument("--out", type=Path, default=ROOT / "web" / "public" / "data")
    parser.add_argument("--scenarios", type=Path, default=None, help="default: reports/scenarios")
    parser.add_argument("--generated-at", default=None)
    args = parser.parse_args(argv)
    result = export_city(args.city, args.out, generated_at=args.generated_at or default_generated_at(),
                         scenarios_root=args.scenarios)
    removed = result.get("removed_stale_files", 0)
    suffix = f", {removed} eski dosya temizlendi" if removed else ""
    print(f"[export] {result['city_id']}: {len(result['files'])} dosya{suffix} -> {args.out / result['city_id']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
