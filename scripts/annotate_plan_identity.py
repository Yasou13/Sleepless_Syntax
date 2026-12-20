"""Verify ready network plans against the live engine and record matched identities."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from resilience.plan import IDENTITY_TOLERANCE_POP  # noqa: E402
from resilience.schema import dumps_strict  # noqa: E402
from resilience.server import LIVE_CITY_CONFIGS, LIVE_HAZARDS, city_package_ready, plan_live_response  # noqa: E402

DATA = ROOT / "web" / "public" / "data"


def comparison_issue(ready: dict, live: dict, status: int) -> dict | None:
    if status != 200:
        return {"status": status, "code": live.get("code"), "message": live.get("error")}
    differences = {}
    for stage in ("before", "disrupted", "after"):
        delta = live[f"{stage}_accessible_pop_est"] - ready[stage]["accessible_pop_est"]
        if abs(delta) > IDENTITY_TOLERANCE_POP:
            differences[f"{stage}_pop_diff"] = round(delta, 3)
    if abs(live["spent_units"] - ready["spent_units"]) > 0.011:
        differences["spent_units_diff"] = round(live["spent_units"] - ready["spent_units"], 3)
    if [step["intervention_id"] for step in live["steps"]] != ready["chosen_ids"]:
        differences["ordered_candidates_differ"] = True
    if live["plan_status"] != "complete" or ready["status"] != "complete":
        differences["plan_status"] = {"ready": ready["status"], "live": live["plan_status"]}
    return {"status": status, **differences} if differences else None


def annotate(city_id: str, *, scenario=None, budgets=None, threshold=None, write=True) -> dict[str, int]:
    counts = {"matched": 0, "mismatch": 0, "not_annotated": 0}
    ready = city_package_ready(city_id)
    for hazard in ("flood", "earthquake"):
        for path in sorted((DATA / city_id / "scenarios" / hazard).glob("*/plans.json")):
            doc = json.loads(path.read_text(encoding="utf-8"))
            if scenario and scenario != doc["scenario_id"]:
                continue
            rows = [p for p in doc["plans"] if p.get("weighting") in (None, "uniform")]
            checked = []
            for row in rows:
                if (budgets and row["budget_units"] not in budgets
                        or threshold is not None and row["threshold_min"] != threshold):
                    continue
                if not ready or hazard not in LIVE_HAZARDS.get(city_id, []):
                    counts["not_annotated"] += 1
                    continue
                response = plan_live_response(
                    {"city_id": city_id, "hazard": hazard, "scenario_id": doc["scenario_id"],
                     "budget": row["budget_units"], "threshold_min": row["threshold_min"]},
                    include_comparisons=False,
                )
                live = json.loads(response.body)
                issue = comparison_issue(row, live, response.status_code)
                if issue is None and not write and row.get("identity") and row["identity"] != live["identity"]:
                    issue = {"status": response.status_code, "recorded_identity_differs": True}
                checked.append(row)
                if issue is None:
                    row["identity"] = live["identity"]
                    row.pop("identity_mismatch", None)
                    counts["matched"] += 1
                else:
                    row.pop("identity", None)
                    row["identity_mismatch"] = issue
                    counts["mismatch"] += 1
                print(json.dumps({
                    "city": city_id, "scenario": doc["scenario_id"], "budget": row["budget_units"],
                    "threshold_min": row["threshold_min"], "model": live.get("plan_model"),
                    "ready_after": row["after"]["accessible_pop_est"], "live_after": live.get("after_accessible_pop_est"),
                    "issue": issue,
                }), flush=True)
            if checked:
                doc["identity_status"] = ("annotated" if all(p.get("identity") for p in rows) else
                                          "partial" if any(p.get("identity") for p in rows) else "mismatch")
                if write:
                    path.write_text(dumps_strict(doc, indent=None, separators=(",", ":"), sort_keys=True) + "\n",
                                    encoding="utf-8")
    return counts


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--city", choices=sorted(LIVE_CITY_CONFIGS))
    parser.add_argument("--scenario")
    parser.add_argument("--budget", type=float, action="append")
    parser.add_argument("--threshold", type=float)
    parser.add_argument("--check", action="store_true", help="Verify without rewriting plans")
    args = parser.parse_args()
    verified = True
    for city in [args.city] if args.city else LIVE_CITY_CONFIGS:
        counts = annotate(city, scenario=args.scenario, budgets=args.budget, threshold=args.threshold, write=not args.check)
        print(city, counts, flush=True)
        verified &= counts["matched"] > 0 and counts["mismatch"] == 0 and counts["not_annotated"] == 0
    return int(args.check and not verified)


if __name__ == "__main__":
    raise SystemExit(main())
