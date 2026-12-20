"""F09: why the two northern links of Atlasova only help together.

For the expected and the 2x flood case, the live engine is run with neither, one or both of the two
northern links (bridge and approach road) kept open, at zero repair budget. The result is written to
web/public/data/atlasova/pair_explainer.json and shown step by step in the studio.

    python scripts/export_atlasova_pair.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from resilience.atlasova import SEG_BRIDGE_KUZEY, SEG_OVA_YAKLASIM  # noqa: E402
from resilience.schema import dumps_strict  # noqa: E402
from resilience.server import plan_live_response  # noqa: E402

DATA = ROOT / "web" / "public" / "data" / "atlasova"
CASES = ("atlasova_a1_sel_orta", "atlasova_a1_sel_cok_kotu")
THRESHOLD_MIN = 10
OPTIONS = (("none", []), ("only_bridge", [SEG_BRIDGE_KUZEY]), ("only_approach", [SEG_OVA_YAKLASIM]),
           ("both", [SEG_BRIDGE_KUZEY, SEG_OVA_YAKLASIM]))


def link_info(case_id: str) -> dict[str, dict]:
    """Name and repair cost of the two links, from the ready plan of the same case."""
    plans = json.loads((DATA / "scenarios" / "flood" / case_id / "plans.json").read_text(encoding="utf-8"))
    out = {}
    for p in plans["plans"]:
        for s in p.get("steps") or []:
            if s["intervention_id"] in (SEG_BRIDGE_KUZEY, SEG_OVA_YAKLASIM):
                out.setdefault(s["intervention_id"], {"id": s["intervention_id"], "label": s.get("label"),
                                                       "cost_units": s.get("cost_units")})
    return out


def run_case(case_id: str) -> dict:
    rows = []
    for option_id, kept_open in OPTIONS:
        resp = plan_live_response({"city_id": "atlasova", "hazard": "flood", "scenario_id": case_id, "budget": 0,
                                   "threshold_min": THRESHOLD_MIN, "protected_segments": kept_open})
        if resp.status_code != 200:
            raise SystemExit(f"{case_id} {option_id}: {resp.body!r}")
        r = json.loads(resp.body)
        rows.append({"id": option_id, "open_links": kept_open,
                     "accessible_pop_est": r["disrupted_accessible_pop_est"],
                     "gain_vs_none_pop_est": r["existing_protection"]["protected_pop_est"]})
    first = json.loads(plan_live_response({"city_id": "atlasova", "hazard": "flood", "scenario_id": case_id, "budget": 0,
                                           "threshold_min": THRESHOLD_MIN}).body)
    return {"scenario_id": case_id, "before_accessible_pop_est": first["before_accessible_pop_est"],
            "links": list(link_info(case_id).values()), "options": rows}


def main() -> None:
    doc = {
        "schema_version": "pair_explainer/v1", "city_id": "atlasova", "kind": "SCENARIO",
        "source_kinds": ["SCENARIO", "SYNTHETIC"], "threshold_min": THRESHOLD_MIN,
        "method": "Canlı motor, onarım bütçesi 0; yalnız açık tutulan bağlantılar değişir (plan_live_response).",
        "note": "Sentetik eğitim şehri. Sayılar senaryoda hastaneye eşik içinde erişen tahmini nüfustur; kurtarılan kişi değildir.",
        "cases": [run_case(c) for c in CASES],
    }
    (DATA / "pair_explainer.json").write_text(dumps_strict(doc, indent=None, separators=(",", ":"), sort_keys=True), encoding="utf-8")
    for c in doc["cases"]:
        print(c["scenario_id"], [(o["id"], o["gain_vs_none_pop_est"]) for o in c["options"]])


if __name__ == "__main__":
    main()
