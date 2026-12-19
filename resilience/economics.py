"""Transparent municipal operational cost & impact efficiency estimator.

Converts physical optimization outputs (reconnected population, saved travel
person-minutes, crew-hours, and algorithm baseline comparisons) into editable
planning cost & ROI indicators for municipal crisis desks and CAPEX/OPEX
planning.

No verified municipal tariff exists in this repository, so by default no money
amount and no "equivalent savings" figure is produced: results are reported in
planning units (budget units, crew-hours, people). A currency cost is computed
only when the caller supplies its own tariff (``tariff_status="USER_SUPPLIED"``).
DEFAULT_RATES are kept only as a reference table for the UI and are never applied
silently. No observed financial loss or value-of-life claim is made.
"""
from __future__ import annotations

from typing import Any

DEFAULT_RATES: dict[str, dict[str, Any]] = {
    "EUR": {
        "currency": "EUR",
        "symbol": "€",
        "repair_crew_hour": 185.0,
        "inspection_crew_hour": 95.0,
        "mobilization_per_job": 240.0,
        "budget_unit_cost": 1200.0,
    },
    "TRY": {
        "currency": "TRY",
        "symbol": "₺",
        "repair_crew_hour": 6800.0,
        "inspection_crew_hour": 3500.0,
        "mobilization_per_job": 8500.0,
        "budget_unit_cost": 42000.0,
    },
}


def default_currency_for_city(city_id: str) -> str:
    if any(k in (city_id or "").lower() for k in ("istanbul", "manisa", "kahramanmaras")):
        return "TRY"
    return "EUR"


def estimate_plan_economics(
    *,
    city_id: str,
    gain_pop: float,
    loss_pop: float,
    spent_units: float,
    step_count: int,
    comparisons: dict[str, Any] | None = None,
    crew_recovery: dict[str, Any] | None = None,
    currency: str | None = None,
    repair_crew_hour_cost: float | None = None,
    inspection_crew_hour_cost: float | None = None,
    budget_unit_cost: float | None = None,
) -> dict[str, Any]:
    """Compute transparent cost-efficiency and baseline advantage metrics."""
    cur = (currency or default_currency_for_city(city_id)).upper()
    rates = dict(DEFAULT_RATES.get(cur, DEFAULT_RATES["EUR"]))
    user_tariff = any(v is not None and v > 0 for v in (repair_crew_hour_cost, inspection_crew_hour_cost, budget_unit_cost))
    if repair_crew_hour_cost is not None and repair_crew_hour_cost > 0:
        rates["repair_crew_hour"] = float(repair_crew_hour_cost)
    if inspection_crew_hour_cost is not None and inspection_crew_hour_cost > 0:
        rates["inspection_crew_hour"] = float(inspection_crew_hour_cost)
    if budget_unit_cost is not None and budget_unit_cost > 0:
        rates["budget_unit_cost"] = float(budget_unit_cost)

    gain = max(0.0, float(gain_pop or 0.0))
    loss = max(0.0, float(loss_pop or 0.0))
    recovery_pct = round(100.0 * gain / loss, 1) if loss > 0 else (100.0 if gain == 0 else 0.0)

    # Cost from crew shift if available, otherwise from budget planning units.
    if crew_recovery and crew_recovery.get("assignments"):
        repair_h = 0.0
        inspect_h = 0.0
        for row in crew_recovery["assignments"]:
            dur = max(0.0, float(row.get("finish_h", 0.0)) - float(row.get("start_h", 0.0)))
            role = str(row.get("crew_role", ""))
            if "kontrol" in role.lower() or "doğrulama" in role.lower():
                inspect_h += dur
            else:
                repair_h += dur
        jobs = len(crew_recovery["assignments"])
        dispatch_cost = (
            repair_h * rates["repair_crew_hour"]
            + inspect_h * rates["inspection_crew_hour"]
            + jobs * rates["mobilization_per_job"]
        )
        cost_basis = "crew_shift_hours"
        effective_gain = max(gain, float(crew_recovery.get("reconnected_population_est") or 0.0))
        person_minutes_saved = float(crew_recovery.get("reduced_travel_time_person_minutes_est") or 0.0)
    else:
        repair_h = 0.0
        inspect_h = 0.0
        dispatch_cost = max(0.0, float(spent_units or 0.0)) * rates["budget_unit_cost"]
        cost_basis = "budget_planning_units"
        effective_gain = gain
        person_minutes_saved = 0.0

    if not user_tariff:
        dispatch_cost = None
    cost_per_1000 = (round(dispatch_cost / (effective_gain / 1000.0), 1)
                     if dispatch_cost is not None and effective_gain > 0 else None)
    gain_per_unit = round(effective_gain / float(spent_units), 1) if spent_units and float(spent_units) > 0 else None

    # Compare against baseline methods (random / cheapest) from plan() output.
    comp_map: dict[str, Any] = {}
    if isinstance(comparisons, list):
        for item in comparisons:
            if isinstance(item, dict) and item.get("method"):
                comp_map[str(item["method"])] = item
    elif isinstance(comparisons, dict):
        comp_map = comparisons
    random_gain = _extract_comp_gain(comp_map.get("random"))
    cheapest_gain = _extract_comp_gain(comp_map.get("cheapest"))

    vs_random_x = round(gain / random_gain, 2) if (gain > 0 and random_gain is not None and random_gain > 0) else None
    vs_cheapest_x = round(gain / cheapest_gain, 2) if (gain > 0 and cheapest_gain is not None and cheapest_gain > 0) else None

    # An "equivalent budget saving" needs the budget at which random reaches the same
    # access; that is not measured here, so no saving percentage is reported.
    est_efficiency_saving_pct = None

    # Hours to 80% of shift recovery (if crew timeline exists).
    hours_to_80pct = None
    if crew_recovery and crew_recovery.get("timeline"):
        disrupted = float(crew_recovery.get("disrupted_accessible_pop_est") or 0.0)
        reconnected = float(crew_recovery.get("reconnected_population_est") or 0.0)
        if reconnected > 0:
            target = disrupted + 0.8 * reconnected
            for snap in crew_recovery["timeline"]:
                if float(snap.get("accessible_pop_est") or 0.0) >= target - 1e-6:
                    hours_to_80pct = round(float(snap["time_h"]), 2)
                    break

    return {
        "kind": "PLANNING_ASSUMPTION",
        "tariff_status": "USER_SUPPLIED" if user_tariff else "UNVERIFIED",
        "spent_planning_units": round(float(spent_units or 0.0), 2),
        "gain_per_planning_unit": gain_per_unit,
        "currency": rates["currency"],
        "symbol": rates["symbol"],
        "cost_basis": cost_basis,
        "rates": {
            "repair_crew_hour": rates["repair_crew_hour"],
            "inspection_crew_hour": rates["inspection_crew_hour"],
            "mobilization_per_job": rates["mobilization_per_job"],
            "budget_unit_cost": rates["budget_unit_cost"],
        },
        "repair_crew_hours": round(repair_h, 2),
        "inspection_crew_hours": round(inspect_h, 2),
        "estimated_dispatch_cost": round(dispatch_cost, 0) if dispatch_cost is not None else None,
        "reconnected_pop_est": round(effective_gain, 1),
        "recovery_pct": recovery_pct,
        "cost_per_1000_reconnected": cost_per_1000,
        "person_minutes_saved_est": round(person_minutes_saved, 1),
        "hours_to_80pct_recovery": hours_to_80pct,
        "efficiency_vs_random_x": vs_random_x,
        "efficiency_vs_cheapest_x": vs_cheapest_x,
        "estimated_budget_saving_pct": est_efficiency_saving_pct,
        "note": (
            "Doğrulanmış belediye tarifesi yok; sonuç planlama birimi, ekip-saat ve kişi olarak verilir. "
            "Para tutarı yalnız kurum kendi tarifesini girdiğinde hesaplanır. Eşdeğer tasarruf iddiası yapılmaz."
        ),
    }


def _extract_comp_gain(entry: Any) -> float | None:
    if not isinstance(entry, dict):
        return None
    for key in ("gain_accessible_pop_est", "mean_gain_accessible_pop_est", "gain"):
        if entry.get(key) is not None:
            return float(entry[key])
    return None
