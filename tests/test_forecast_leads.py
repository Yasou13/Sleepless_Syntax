"""G01: per-lead backtest gives error, sample count and best model at each horizon."""
from __future__ import annotations

import math

from resilience.forecast import ClimatologyForecaster, SeasonalNaiveForecaster, lead_backtest, lead_comparison


def _series(n=120):
    return [(f"{2000 + i // 12}-{i % 12 + 1:02d}-01", 50 + 10 * math.sin(2 * math.pi * i / 12) + 0.1 * i) for i in range(n)]


def test_g01_each_lead_has_its_own_error_and_count():
    res = lead_backtest(_series(), SeasonalNaiveForecaster(), leads=(1, 3, 6, 12), holdout=36)
    rows = {r["lead"]: r for r in res["rows"]}
    assert set(rows) == {1, 3, 6, 12}
    assert rows[1]["n"] == 36 and rows[12]["n"] == 25  # later leads lose the last origins
    assert all(r["mae"] is not None for r in rows.values())


def test_g01_best_model_by_lead():
    cmp = lead_comparison(_series(), [SeasonalNaiveForecaster(), ClimatologyForecaster()], leads=(1, 3, 6, 12))
    assert set(cmp["best_by_lead"]) == {"1", "3", "6", "12"}
    assert cmp["unavailable"] == []
