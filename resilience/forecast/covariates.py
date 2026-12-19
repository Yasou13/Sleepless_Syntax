"""TimesFM 2.5 forecasts with known or explicitly estimated future covariates."""
from __future__ import annotations

import math
from typing import Any, Sequence

from resilience.forecast import DEFAULT_QUANTILES, ForecastError, TimesFMUnavailable


class TimesFMCovariateForecaster:
    """TimesFM 2.5 xreg adapter (TimesFM 3.0 currently has no xreg path here).

    ``model`` is injectable to test shape/validation behavior without downloading
    pretrained weights. The real path needs ``timesfm[xreg,torch]`` and the
    Apache-2.0 ``google/timesfm-2.5-200m-pytorch`` checkpoint.
    """

    name = "timesfm_2.5"
    version = "google/timesfm-2.5-200m-pytorch"
    DECILES = tuple(round(0.1 * i, 1) for i in range(1, 10))

    def __init__(self, model: Any = None, checkpoint: str = version):
        self.checkpoint = checkpoint
        self.version = checkpoint
        self._model = model

    def _load(self):
        if self._model is not None:
            return self._model
        try:
            import timesfm
            model = timesfm.TimesFM_2p5_200M_torch.from_pretrained(self.checkpoint)
            model.compile(timesfm.ForecastConfig(max_context=1024, max_horizon=256,
                                                  normalize_inputs=True,
                                                  use_continuous_quantile_head=True,
                                                  return_backcast=True))
        except Exception as exc:
            raise TimesFMUnavailable(f"TimesFM 2.5/xreg could not be loaded: {exc}") from exc
        if not callable(getattr(model, "forecast_with_covariates", None)):
            raise TimesFMUnavailable("Installed TimesFM build has no forecast_with_covariates; install timesfm[xreg]")
        self._model = model
        return model

    @staticmethod
    def _values(values: Sequence[float], label: str) -> list[float]:
        out = [float(v) for v in values]
        if not out or any(not math.isfinite(v) for v in out):
            raise ForecastError(f"{label} must contain finite values")
        return out

    @staticmethod
    def _one_series(array, horizon: int, label: str) -> list[float]:
        import numpy as np
        result = np.asarray(array, dtype=float)
        if result.ndim == 2:
            if result.shape[0] != 1:
                raise ForecastError(f"{label} returned {result.shape[0]} series; expected one")
            result = result[0]
        if result.ndim != 1 or len(result) < horizon:
            raise ForecastError(f"{label} returned an invalid forecast shape: {result.shape}")
        values = [float(v) for v in result[:horizon]]
        if any(not math.isfinite(v) for v in values):
            raise ForecastError(f"{label} returned non-finite values")
        return values

    def _quantiles(self, raw, horizon: int, quantiles: Sequence[float]) -> dict[float, list[float]]:
        import numpy as np
        arr = np.asarray(raw, dtype=float)
        if arr.ndim == 3:
            if arr.shape[0] != 1:
                raise ForecastError("TimesFM xreg returned more than one series")
            arr = arr[0]
        if arr.ndim != 2 or arr.shape[0] < horizon:
            raise ForecastError(f"TimesFM xreg returned invalid quantiles shape: {arr.shape}")
        # TimesFM 2.5 exposes the point in column 0 followed by nine deciles.
        if arr.shape[1] >= 10:
            arr = arr[:, 1:10]
        if arr.shape[1] < len(self.DECILES):
            raise ForecastError(f"TimesFM xreg returned only {arr.shape[1]} quantiles")
        result = {}
        for q in quantiles:
            rounded = round(float(q), 1)
            if rounded not in self.DECILES:
                raise ForecastError(f"TimesFM xreg supports deciles 0.1..0.9, got {q}")
            result[q] = [float(v) for v in arr[:horizon, self.DECILES.index(rounded)]]
        if any(not math.isfinite(v) for values in result.values() for v in values):
            raise ForecastError("TimesFM xreg returned non-finite quantiles")
        return result

    def predict(self, values, horizon, freq, quantiles):
        """Univariate route, for a fair TimesFM baseline against its xreg route."""
        import numpy as np
        values = self._values(values, "target history")
        model = self._load()
        try:
            point, raw_q = model.forecast(horizon=horizon, inputs=[np.asarray(values, dtype=np.float32)])
        except Exception as exc:
            raise TimesFMUnavailable(f"TimesFM 2.5 univariate prediction failed: {exc}") from exc
        return self._one_series(point, horizon, "TimesFM"), self._quantiles(raw_q, horizon, quantiles)

    def predict_with_covariates(self, values, covariates: dict[str, Sequence[float]], horizon: int,
                                quantiles=DEFAULT_QUANTILES, *, xreg_mode: str = "timesfm + xreg"):
        """Forecast with each dynamic numerical covariate sized context+horizon."""
        import numpy as np
        values = self._values(values, "target history")
        if not covariates:
            raise ForecastError("at least one dynamic numerical covariate is required")
        expected = len(values) + horizon
        xreg = {}
        for name, sequence in covariates.items():
            clean = self._values(sequence, f"covariate {name}")
            if len(clean) != expected:
                raise ForecastError(f"covariate {name} has {len(clean)} values; expected {expected}")
            xreg[name] = [np.asarray(clean, dtype=np.float32)]
        if xreg_mode not in {"xreg + timesfm", "timesfm + xreg"}:
            raise ForecastError("xreg_mode must be 'xreg + timesfm' or 'timesfm + xreg'")
        model = self._load()
        try:
            point, raw_q = model.forecast_with_covariates(
                inputs=[np.asarray(values, dtype=np.float32)],
                dynamic_numerical_covariates=xreg,
                xreg_mode=xreg_mode,
            )
        except Exception as exc:
            raise TimesFMUnavailable(f"TimesFM 2.5 covariate prediction failed: {exc}") from exc
        return (self._one_series(point, horizon, "TimesFM xreg"),
                self._quantiles(raw_q, horizon, quantiles))
