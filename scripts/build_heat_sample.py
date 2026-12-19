"""Rebuild the member 2 contract-v2 heat scenario sample offline."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from resilience.hazards.heat import build_heat_scenario


def main() -> None:
    forecast_path = ROOT / "reports/member2/historical_forecast_2025-07-01_07.json"
    with forecast_path.open(encoding="utf-8") as source_file:
        forecast = json.load(source_file)
    city = {
        "city_id": "tiny_city", "kind": "SYNTHETIC", "demand_kind": "SYNTHETIC",
        "candidate_kind": "SYNTHETIC",
        "demand_ids": ["a", "b", "c", "d", "e", "f", "x"],
        "heat_candidate_ids": ["K1", "K2"],
    }
    scenario = build_heat_scenario(city, forecast, threshold_c=32.0, alpha=0.5, seed=42)
    output_path = ROOT / "reports/member2/heat_scenario_sample.json"
    output_path.write_text(json.dumps(scenario, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    print(f"Wrote {output_path.relative_to(ROOT).as_posix()} ({scenario['kind']}; city={scenario['city_id']})")


if __name__ == "__main__":
    main()
