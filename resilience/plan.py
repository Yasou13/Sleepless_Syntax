"""Public entry point: plan() validates the request and dispatches to network or coverage planning."""

from time import perf_counter

from resilience.access import _field, _nonnegative
from resilience.coverage_opt import _plan_heat
from resilience.flood_opt import _plan_network


NETWORK_HAZARDS = frozenset({"flood", "earthquake"})
COVERAGE_HAZARDS = frozenset({"heat", "drought", "greening"})


def plan(city, scenario, budget_units, threshold_s, method="greedy", seed=42, *,
         max_candidates=32, time_budget_s=10.0, shortlist="impact", grouping="segment") -> dict:
    """Compute a v2 flood or heat PlanResult and equal-budget method comparisons.

    Every method uses a shared deterministic shortlist and objective cache. The
    cooperative time limit applies separately to each method's search (including
    the ten random trials together); an in-flight graph evaluation can overrun.
    Preparation and final metric calculation are outside this search limit.
    Greedy stops at zero marginal gain. A selected random plan uses the base
    seed; random comparison metrics aggregate all ten seeds when complete.
    """
    started = perf_counter()
    if method not in {"greedy", "random", "cheapest", "exhaustive"}:
        raise ValueError(f"Unsupported optimization method: {method}")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed must be an integer")
    if isinstance(max_candidates, bool) or not isinstance(max_candidates, int) or max_candidates < 1:
        raise ValueError("max_candidates must be a positive integer")
    budget_units = _nonnegative(budget_units, "budget_units")
    threshold_s = _nonnegative(threshold_s, "threshold_s")
    time_budget_s = _nonnegative(time_budget_s, "time_budget_s")

    manifest = _field(city, "manifest", {})
    bundle_id = _field(city, "city_id")
    city_id = _field(manifest, "city_id", bundle_id)
    scenario_id = _field(scenario, "scenario_id")
    if not isinstance(city_id, str) or not city_id or _field(scenario, "city_id") != city_id:
        raise ValueError("Scenario city_id must match the city bundle")
    if bundle_id is not None and bundle_id != city_id:
        raise ValueError("City bundle city_id must match its manifest")
    if (_field(scenario, "schema_version") != "2" or
            _field(manifest, "schema_version", "2") != "2"):
        raise ValueError("Only schema_version '2' is supported")
    if not isinstance(scenario_id, str) or not scenario_id:
        raise ValueError("scenario_id must be a nonempty string")
    if _field(scenario, "hazard_type") in COVERAGE_HAZARDS and _field(scenario, "kind") == "SCENARIO":
        return _plan_heat(city, scenario, city_id, scenario_id, budget_units, threshold_s,
                          method, seed, max_candidates, time_budget_s, started)
    if shortlist not in {"impact", "edge_count"}:
        raise ValueError(f"Unsupported shortlist policy: {shortlist}")
    if grouping not in {"segment", "road", "corridor"}:
        raise ValueError(f"Unsupported grouping: {grouping}")
    hazard_type = _field(scenario, "hazard_type")
    if hazard_type not in NETWORK_HAZARDS or _field(scenario, "kind") != "SCENARIO":
        raise ValueError("Only SCENARIO flood/earthquake/heat/drought planning is supported")
    return _plan_network(city, scenario, city_id, scenario_id, budget_units, threshold_s, method, seed,
                         max_candidates, time_budget_s, started, shortlist, grouping, hazard_type)


def result_identity(*, method: str, data_version: str, seed: int, threshold_s: float, budget_units: float,
                    candidate_costs: dict) -> dict:
    """E01: identity of a plan computation. Two results with the same identity must match within
    ``IDENTITY_TOLERANCE_POP`` people; a different identity means the numbers are not comparable."""
    import hashlib
    import json

    cand = json.dumps(sorted((str(k), float(v)) for k, v in (candidate_costs or {}).items()), separators=(",", ":"))
    fields = {"method": method, "data_version": data_version, "seed": int(seed), "threshold_s": float(threshold_s),
              "budget_units": float(budget_units), "candidates_sha256": hashlib.sha256(cand.encode()).hexdigest()}
    fields["identity_sha256"] = hashlib.sha256(json.dumps(fields, sort_keys=True).encode()).hexdigest()
    return fields


IDENTITY_TOLERANCE_POP = 0.5
