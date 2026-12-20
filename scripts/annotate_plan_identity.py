"""E01: add the live-engine result identity to ready network plans.

For every ready flood/earthquake plan of a city whose network package is installed, the same request is
run through the live engine (``plan_live_response``). When both give the same after-plan population
within ``IDENTITY_TOLERANCE_POP``, the live identity (method, data version, seed, threshold, budget,
candidate/cost hash) is written into the ready plan row. A mismatch is recorded, never hidden. Plans of
cities without a package get ``identity_status: package_missing`` and need a run where the package exists.

    python scripts/annotate_plan_identity.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from resilience.plan import IDENTITY_TOLERANCE_POP  # noqa: E402
from resilience.schema import dumps_strict  # noqa: E402
from resilience.server import LIVE_CITY_CONFIGS, LIVE_HAZARDS, city_package_ready, plan_live_response  # noqa: E402

DATA = ROOT / "web" / "public" / "data"


def annotate(city_id: str) -> dict[str, int]:
    counts = {"matched": 0, "mismatch": 0, "not_annotated": 0}
    ready = city_package_ready(city_id)
    for hazard in ("flood", "earthquake"):
        for path in sorted((DATA / city_id / "scenarios" / hazard).glob("*/plans.json")):
            doc = json.loads(path.read_text(encoding="utf-8"))
            live_ok = ready and hazard in LIVE_HAZARDS.get(city_id, [])
            doc["identity_status"] = "annotated" if live_ok else ("package_missing" if not ready else "live_hazard_unsupported")
            for p in doc["plans"]:
                if p.get("weighting") not in (None, "uniform"):
                    continue
                if not live_ok:
                    p.pop("identity", None)
                    counts["not_annotated"] += 1
                    continue
                resp = plan_live_response({"city_id": city_id, "hazard": hazard, "scenario_id": doc["scenario_id"],
                                           "budget": p["budget_units"], "threshold_min": p["threshold_min"]})
                live = json.loads(resp.body)
                diff = abs(float(live["after_accessible_pop_est"]) - float(p["after"]["accessible_pop_est"]))
                if resp.status_code == 200 and diff <= IDENTITY_TOLERANCE_POP:
                    p["identity"] = live["identity"]
                    p.pop("identity_mismatch", None)
                    counts["matched"] += 1
                else:
                    p.pop("identity", None)
                    p["identity_mismatch"] = {"status": resp.status_code, "after_pop_diff": round(diff, 3)}
                    counts["mismatch"] += 1
            # Same compact, key-sorted form as resilience/web_export.py writes.
            path.write_text(dumps_strict(doc, indent=None, separators=(",", ":"), sort_keys=True) + "\n", encoding="utf-8")
    return counts


def main() -> None:
    for city_id in LIVE_CITY_CONFIGS:
        print(city_id, annotate(city_id))


if __name__ == "__main__":
    main()
