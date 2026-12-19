"""Export Cape Town phased drought action triggers from the existing 316-month series.

Reads ONLY existing repo files:
  - web/public/data/cape_town/drought_series.json (OBSERVED 316 months + 12-month forecast)
  - reports/cape_town/series_forecast.json (optional metadata for timesfm_ran flag)

Exports:
  - web/public/data/cape_town/drought_triggers.json (< 5 MB, kind=SCENARIO)
Never modifies existing TimesFM outputs, other cities, or web/public/data/index.json.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from resilience.hazards.drought_triggers import TRIGGER_DISCLAIMER, evaluate_drought_triggers
from resilience.schema import read_json, write_json
from resilience.sources.manifest import utc_now

MAX_BYTES = 5_000_000


def run_cape_town_triggers(
    ct_dir: Path = ROOT / "web/public/data/cape_town",
    report_path: Path = ROOT / "reports/cape_town/series_forecast.json",
) -> dict[str, Any]:
    series_doc = read_json(ct_dir / "drought_series.json")
    timesfm_ran: bool | None = None
    if report_path.is_file():
        rep = read_json(report_path)
        if "timesfm_ran" in rep:
            timesfm_ran = bool(rep["timesfm_ran"])

    result = evaluate_drought_triggers(series_doc, timesfm_ran=timesfm_ran)
    doc: dict[str, Any] = {
        "generated_at": utc_now(),
        **result,
        "provenance": {
            "generator": "scripts/run_cape_town_triggers.py",
            "engine": "resilience.hazards.drought_triggers",
            "observed_source": "web/public/data/cape_town/drought_series.json (City of Cape Town Open Data Big-6, 316 ay)",
            "forecast_model": result["forecast_summary"]["model"],
            "timesfm_ran": timesfm_ran,
        },
        "limitations": [
            TRIGGER_DISCLAIMER,
            "Baraj gözlemleri OBSERVED (City of Cape Town Big-6, 316 ay), 12 aylık tahmin değerleri MODEL_ESTIMATE, kademeli eylem seviyeleri ise SCENARIO olarak ayrılmıştır.",
            "Bu çıktıda kullanılan 12 aylık öngörü, Cape Town 36 aylık sınamasında en düşük MAE'yi veren mevcut modeldir; TimesFM 2.5 çıktısı eklendiğinde aynı tetikleyici şemasıyla doğrudan bağlanabilir.",
            "Şehir geneli baraj doluluğu tek başına mahalle bazlı su kesintisi veya şebeke arızası tahmini değildir.",
        ],
    }

    out_path = ct_dir / "drought_triggers.json"
    write_json(doc, out_path)
    if out_path.stat().st_size >= MAX_BYTES:
        raise ValueError(f"Cape Town drought_triggers.json exceeds 5 MB: {out_path.stat().st_size}")
    return doc


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    doc = run_cape_town_triggers()
    obs = doc["observed_status"]
    fc = doc["forecast_summary"]
    print(
        f"=== {doc['city_name']} === observed={obs['latest_month']} ({obs['latest_fill_pct']}%, {obs['current_tier_label']}) | "
        f"model={fc['model']} (timesfm_ran={fc['timesfm_ran']}) | "
        f"point_min={fc['point_min_fill_pct']}% ({fc['point_min_month']}) | "
        f"q10_min={fc['q10_min_fill_pct']}% ({fc['q10_min_month']})"
    )
    for t in doc["trigger_tiers"]:
        print(
            f"  L{t['level']} {t['label']} ({t['rule_text']}): "
            f"point_first={t['point_first_trigger_month']} | q10_first={t['q10_first_trigger_month']}"
        )


if __name__ == "__main__":
    main()
