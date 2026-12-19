"""Explainable heat priority scenario; weights are not health estimates."""

from __future__ import annotations

from datetime import datetime, timezone
from math import isfinite
from typing import Any


def build_heat_scenario(city: dict[str, Any], forecast: dict[str, Any], threshold_c: float,
                        alpha: float = 0.5, seed: int = 42,
                        demand_ids: list[str] | None = None,
                        candidate_ids: list[str] | None = None,
                        vulnerability: dict[str, float] | None = None) -> dict[str, Any]:
    """Build contract-v2 heat weights from a city-wide forecast threshold.

    The same weather input produces uniform weights unless callers supply
    spatially varying temperature data, which this implementation does not.

    ``vulnerability`` (cell_id -> 0..1, e.g. the UHI priority S_i from
    resilience.sources.thermal) makes weights vary per cell:
    weight_i = hazard_weight * (1 + v_i). Without it every cell gets the same
    weight and the scenario is marked ``weighting: "uniform"``.
    """
    if not isfinite(threshold_c) or not 0 <= alpha <= 1:
        raise ValueError("threshold_c must be finite and alpha must be between 0 and 1")
    if forecast.get("kind") not in {"FORECAST", "SYNTHETIC", "MODEL_ESTIMATE"}:
        raise ValueError("Forecast kind must identify its provenance")
    daily = forecast.get("daily")
    if not isinstance(daily, list) or not daily:
        raise ValueError("Forecast has no daily records")
    valid = [item for item in daily if isinstance(item, dict) and item.get("temperature_2m_max") is not None]
    if not valid:
        raise ValueError("Forecast has no usable maximum temperature")
    unit = forecast.get("temperature_unit", "°C")
    if unit != "°C":
        raise ValueError("Heat threshold is in Celsius; forecast must be converted to °C")
    peak = max(float(item["temperature_2m_max"]) for item in valid)
    if not isfinite(peak):
        raise ValueError("Forecast temperature must be finite")
    weight = 1.0 + alpha * min(max((peak - threshold_c) / 10.0, 0.0), 1.0)
    ids = demand_ids if demand_ids is not None else list(city.get("demand_ids", []))
    candidates = candidate_ids if candidate_ids is not None else list(city.get("heat_candidate_ids", []))
    return {
        "schema_version": "2", "city_id": city["city_id"],
        "scenario_id": f"heat-{valid[0].get('date', 'forecast')}",
        "hazard_type": "heat", "kind": "SCENARIO",
        "valid_time": {"start": valid[0].get("date"), "end": valid[-1].get("date")},
        "assumptions": [
            f"User-defined scenario threshold: {threshold_c:g} °C; not a medical threshold.",
            "A single city-wide forecast is applied uniformly; no neighborhood temperature variation is inferred.",
            "Priority weight is dimensionless and is not a person count, health outcome, or calibrated risk.",
            "Cooling candidates and their availability/capacity require separate verification.",
            ("Cell weights = hazard weight x (1 + UHI/vulnerability score); the score is a priority index, not °C."
             if vulnerability else
             "DEGRADED: no cell-level vulnerability data; uniform weights make weighted coverage equal to "
             "population coverage."),
        ],
        "source_refs": [forecast.get("source_url", "unknown")],
        "forecast": {**forecast, "peak_temperature_c": peak},
        "scenario_parameters": {"threshold_c": threshold_c, "alpha": alpha, "scale_c": 10.0, "seed": seed},
        "input_kinds": {
            "forecast": forecast.get("kind", "unknown"),
            "demand": city.get("demand_kind", city.get("kind", "unknown")),
            "candidate_facilities": city.get("candidate_kind", city.get("kind", "unknown")),
        },
        "weighting": "cell_vulnerability" if vulnerability else "uniform",
        "demand_weights": [{"cell_id": str(cell_id),
                            "weight": round(weight * (1 + float((vulnerability or {}).get(str(cell_id), 0.0))), 6)}
                           for cell_id in ids],
        "missing_vulnerability_cell_ids": sorted(str(c) for c in ids if vulnerability and str(c) not in vulnerability),
        "candidate_facility_ids": [str(item) for item in candidates],
        "missing_demand_cell_ids": [],
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
