"""Series-based drought/reservoir backtest, forecast and 4-state alarm CLI.

Runs the drought module's time-series pipeline on a standalone reservoir or
rainfall CSV without requiring a full road/population city bundle.

Examples:
    python scripts/forecast_series.py \\
        --series data/inputs/cape_town/reservoir_levels.csv \\
        --reservoirs data/inputs/cape_town/reservoirs.csv \\
        --no-timesfm --out reports/cape_town/series_forecast.json

    python scripts/forecast_series.py \\
        --series data/inputs/valencia_south/rainfall_monthly.csv \\
        --kind rainfall --no-timesfm --out reports/valencia_south/rain_forecast.json
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from resilience.forecast import ForecastError, available_forecasters, best_available_forecast, compare_forecasters
from resilience.hazards.drought import DEFAULT_LEVELS, alarm_status_summary, classify_level, spi, spi_category, time_to_level
from resilience.schema import dumps_strict, write_json
from resilience.sources.rainfall import load_rainfall_csv, load_reservoir_levels, load_reservoirs


def run_series_forecast(series_path: Path, *, reservoirs_path: Path | None = None, series_type: str = "auto",
                        horizon: int = 12, holdout: int = 36, backtest_horizon: int = 3,
                        use_timesfm: bool = False, alarm_levels=DEFAULT_LEVELS) -> dict[str, Any]:
    if series_type == "auto":
        series_type = "reservoir" if reservoirs_path is not None else "rainfall"

    if series_type == "reservoir":
        if reservoirs_path is None:
            raise ValueError("--reservoirs is required for reservoir series")
        res_meta = load_reservoirs(reservoirs_path)
        levels = load_reservoir_levels(series_path, res_meta)
        rows = levels["rows"]
        pairs = [(r["month"], r["fill_pct"]) for r in rows]
        alarm_th = dict(alarm_levels).get("alarm", 30.0)
        try:
            bt = compare_forecasters(pairs, available_forecasters(use_timesfm), holdout=holdout,
                                     horizon=backtest_horizon, threshold=alarm_th)
        except ForecastError as exc:
            bt = {"rows": [], "best_by_mae": None, "verdict": f"sınama yapılamadı: {exc}"}
        fc = best_available_forecast(pairs, horizon, use_timesfm=use_timesfm,
                                     prefer=bt.get("best_by_mae"), clip_min=0, clip_max=100)
        cur = rows[-1]["fill_pct"]
        cur_m = rows[-1]["month"]
        ttls = {name: time_to_level(fc, below, current_fill_pct=cur, current_month=cur_m) for name, below in alarm_levels}
        st_stub = {"reservoir": levels, "current_fill_pct": cur, "current_month": cur_m, "time_to_levels": ttls}
        alarm = alarm_status_summary(st_stub)
        timesfm_ran = any(r.get("model") == "timesfm" for r in bt.get("rows", [])) or bool(fc.get("timesfm_ran"))
        return {
            "schema_version": "1",
            "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            "kind": "FORECAST",
            "source_kinds": sorted({levels["kind"], "FORECAST"}),
            "series_type": "reservoir",
            "series_file": str(series_path),
            "reservoirs_file": str(reservoirs_path),
            "period": levels["period"],
            "months": len(rows),
            "total_capacity_hm3": levels["total_capacity_hm3"],
            "units": levels["units"],
            "current_fill_pct": cur,
            "current_month": cur_m,
            "current_level": classify_level(cur, alarm_levels),
            "alarm_levels": [{"level": n, "below_pct": b} for n, b in alarm_levels],
            "alarm_levels_note": "Seviyeler kullanıcı parametresidir; resmî eşik değildir.",
            "alarm_status": alarm,
            "time_to_levels": ttls,
            "timesfm_ran": timesfm_ran,
            "backtest_horizon_months": backtest_horizon,
            "holdout_months": holdout,
            "backtest": bt,
            "forecast": fc,
            "recent_rows": rows[-60:],
        }

    rain = load_rainfall_csv(series_path)
    rows = rain["rows"]
    pairs = [(r["month"], r["precip_mm"]) for r in rows]
    spi3, spi6 = spi(rows, 3), spi(rows, 6)
    try:
        bt = compare_forecasters(pairs, available_forecasters(use_timesfm), holdout=holdout, horizon=backtest_horizon)
    except ForecastError as exc:
        bt = {"rows": [], "best_by_mae": None, "verdict": f"sınama yapılamadı: {exc}"}
    fc = best_available_forecast(pairs, horizon, use_timesfm=use_timesfm, prefer=bt.get("best_by_mae"), clip_min=0)
    timesfm_ran = any(r.get("model") == "timesfm" for r in bt.get("rows", [])) or bool(fc.get("timesfm_ran"))
    return {
        "schema_version": "1",
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "kind": "FORECAST",
        "source_kinds": sorted({rain["kind"], "FORECAST"}),
        "series_type": "rainfall",
        "series_file": str(series_path),
        "period": rain["period"],
        "months": len(rows),
        "units": rain["units"],
        "spi": {"latest_month": rows[-1]["month"], "spi_3": spi3[-1]["spi_3"],
                "spi_6": spi6[-1]["spi_6"], "category_3": spi_category(spi3[-1]["spi_3"])},
        "alarm_status": alarm_status_summary(None),
        "timesfm_ran": timesfm_ran,
        "backtest_horizon_months": backtest_horizon,
        "holdout_months": holdout,
        "backtest": bt,
        "forecast": fc,
        "recent_rows": rows[-60:],
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--series", type=Path, required=True, help="reservoir_levels.csv or rainfall_monthly.csv")
    parser.add_argument("--reservoirs", type=Path, default=None, help="reservoirs.csv (required for reservoir series)")
    parser.add_argument("--kind", choices=("auto", "reservoir", "rainfall"), default="auto")
    parser.add_argument("--horizon", type=int, default=12)
    parser.add_argument("--holdout", type=int, default=36)
    parser.add_argument("--backtest-horizon", type=int, default=3)
    parser.add_argument("--no-timesfm", action="store_true", help="Run baseline forecasters only")
    parser.add_argument("--timesfm-checkpoint", default=None)
    parser.add_argument("--allow-noncommercial", action="store_true")
    parser.add_argument("--out", type=Path, default=None, help="Output JSON path (stdout if omitted)")
    args = parser.parse_args(argv)
    if args.timesfm_checkpoint:
        os.environ["RESILIENCE_TIMESFM_CHECKPOINT"] = args.timesfm_checkpoint
    if args.allow_noncommercial:
        os.environ["RESILIENCE_TIMESFM_ALLOW_NONCOMMERCIAL"] = "1"
    result = run_series_forecast(
        args.series, reservoirs_path=args.reservoirs, series_type=args.kind,
        horizon=args.horizon, holdout=args.holdout, backtest_horizon=args.backtest_horizon,
        use_timesfm=not args.no_timesfm,
    )
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        write_json(result, args.out)
        print(f"[forecast_series] {result['series_type']} ({result['months']} months) -> {args.out}")
        print(f"  best={result['backtest'].get('best_by_mae')} timesfm_ran={result['timesfm_ran']} alarm={result['alarm_status']['status']}")
    else:
        print(dumps_strict(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
