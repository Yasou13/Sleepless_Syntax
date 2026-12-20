"""Public entry point: plan() validates the request and dispatches to network or coverage planning."""

from time import perf_counter

from resilience.access import _field, _nonnegative
from resilience.coverage_opt import PinnedOverBudgetError, _plan_heat
from resilience.flood_opt import _plan_network


NETWORK_HAZARDS = frozenset({"flood", "earthquake"})
COVERAGE_HAZARDS = frozenset({"heat", "drought", "greening"})


def plan(city, scenario, budget_units, threshold_s, method="greedy", seed=42, *,
         max_candidates=32, time_budget_s=10.0, shortlist="impact", grouping="segment",
         exclude_candidates=(), pin_candidates=(), include_comparisons=True, require_complete_greedy=False) -> dict:
    """Compute a v2 flood or heat PlanResult and equal-budget method comparisons.

    Every method uses a shared deterministic shortlist and objective cache. The
    cooperative time limit applies separately to each method's search (including
    the ten random trials together); an in-flight graph evaluation can overrun.
    Preparation and final metric calculation are outside this search limit.
    Greedy stops at zero marginal gain. A selected random plan uses the base
    seed; random comparison metrics aggregate all ten seeds when complete.
    """
    if not include_comparisons and (method != "greedy" or pin_candidates or _field(scenario, "hazard_type") not in NETWORK_HAZARDS):
        raise ValueError("Comparison-free planning requires greedy network planning without pins")
    if pin_candidates and _field(scenario, "hazard_type") not in COVERAGE_HAZARDS:
        return _plan_with_pins(city, scenario, budget_units, threshold_s, method, seed, pin_candidates,
                               exclude_candidates=exclude_candidates, max_candidates=max_candidates,
                               time_budget_s=time_budget_s, shortlist=shortlist, grouping=grouping)
    exclude_candidates = tuple(str(x) for x in exclude_candidates or ())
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
                          method, seed, max_candidates, time_budget_s, started, exclude_candidates,
                          tuple(str(x) for x in pin_candidates or ()))
    if shortlist not in {"impact", "edge_count"}:
        raise ValueError(f"Unsupported shortlist policy: {shortlist}")
    if grouping not in {"segment", "road", "corridor"}:
        raise ValueError(f"Unsupported grouping: {grouping}")
    hazard_type = _field(scenario, "hazard_type")
    if hazard_type not in NETWORK_HAZARDS or _field(scenario, "kind") != "SCENARIO":
        raise ValueError("Only SCENARIO flood/earthquake/heat/drought planning is supported")
    return _plan_network(city, scenario, city_id, scenario_id, budget_units, threshold_s, method, seed,
                         max_candidates, time_budget_s, started, shortlist, grouping, hazard_type,
                         exclude_candidates, include_comparisons=include_comparisons,
                         require_complete_greedy=require_complete_greedy)


def _plan_with_pins(city, scenario, budget_units, threshold_s, method, seed, pin_candidates, *,
                    exclude_candidates, max_candidates, time_budget_s, shortlist, grouping):
    """E04: network plan where some physical segments must be repaired first.

    Pinned segments are reopened at their scenario cost, the rest of the budget is optimized
    without them, and the pinned repairs are reported as the first steps. Coverage hazards
    (heat/drought/greening) do not support pinning yet.
    """
    if _field(scenario, "hazard_type") not in NETWORK_HAZARDS:
        raise ValueError("Zorunlu aday (sabitleme) yalnız sel/deprem yol onarımında desteklenir.")
    if grouping != "segment":
        raise ValueError("Zorunlu aday yalnız segment gruplamasıyla desteklenir.")
    pins = [str(x) for x in pin_candidates]
    impacts = list(_field(scenario, "edge_impacts") or [])
    costs = {}
    for imp in impacts:
        if _field(imp, "status") == "closed":
            costs[_field(imp, "physical_segment_id")] = float(_field(imp, "reopen_cost_units"))
    unknown = [p for p in pins if p not in costs]
    if unknown:
        raise ValueError(f"Zorunlu aday kapalı bir yol segmenti değil: {', '.join(unknown)}")
    pin_cost = sum(costs[p] for p in pins)
    if pin_cost > float(budget_units) + 1e-9:
        raise PinnedOverBudgetError(
            f"Zorunlu adayların maliyeti ({pin_cost:g} birim) bütçeyi ({float(budget_units):g} birim) aşıyor; "
            "bütçeyi artırın veya zorunlu adaylardan birini çıkarın.")
    base = plan(city, scenario, 0.0, threshold_s, method, seed, max_candidates=max_candidates,
                time_budget_s=time_budget_s, shortlist=shortlist, grouping=grouping)
    opened = dict(scenario) if isinstance(scenario, dict) else {**scenario.__dict__}
    opened["edge_impacts"] = [imp for imp in impacts if _field(imp, "physical_segment_id") not in set(pins)]
    rest = plan(city, opened, float(budget_units) - pin_cost, threshold_s, method, seed,
                max_candidates=max_candidates, time_budget_s=time_budget_s, shortlist=shortlist,
                grouping=grouping, exclude_candidates=tuple(exclude_candidates or ()) + tuple(pins))
    pinned_gain = rest["disrupted"]["accessible_pop_est"] - base["disrupted"]["accessible_pop_est"]
    # O7: the pinned set is evaluated together, so no single pinned step carries a gain of its own;
    # later steps' running totals are shifted so they count from the same disrupted baseline.
    pin_steps = [{"order": i + 1, "intervention_id": p, "label": f"{p} (zorunlu)", "cost_units": costs[p],
                  "pinned": True, "gain_pop_est": None, "gain_scope": "pinned_set"} for i, p in enumerate(pins)]
    steps = pin_steps
    for i, s in enumerate(rest["steps"]):
        row = {**s, "order": len(pins) + int(s.get("order") or i + 1)}
        if row.get("cumulative_pop_est") is not None:
            row["cumulative_pop_est"] = float(row["cumulative_pop_est"]) + pinned_gain
        if row.get("cumulative_cost") is not None:
            row["cumulative_cost"] = float(row["cumulative_cost"]) + pin_cost
        steps.append(row)
    remaining = float(budget_units) - pin_cost
    return {**rest, "budget_units": float(budget_units), "spent_units": rest["spent_units"] + pin_cost,
            "disrupted": base["disrupted"], "pinned_candidates": pins, "pinned_cost_units": pin_cost,
            "pinned_gain_pop_est": pinned_gain, "chosen_ids": pins + list(rest["chosen_ids"]), "steps": steps,
            "remaining_budget_units": remaining, "remaining_spent_units": rest["spent_units"],
            "comparisons_scope": {"budget_units": remaining, "baseline": "pinned_segments_open",
                                  "note": "Yöntem kıyası zorunlu adaylar açıldıktan sonra kalan bütçe içindir."},
            "warnings": sorted(set(rest["warnings"]) | {
                "Zorunlu adaylar önce açıldı; yöntem kıyası kalan bütçe için yapıldı."})}


def result_identity(*, method: str, data_version: str, seed: int, threshold_s: float, budget_units: float,
                    candidate_costs: dict, chosen_ids=None) -> dict:
    """E01: identity of a plan computation. Two results with the same identity must match within
    ``IDENTITY_TOLERANCE_POP`` people; a different identity means the numbers are not comparable."""
    import hashlib
    import json

    cand = json.dumps(sorted((str(k), float(v)) for k, v in (candidate_costs or {}).items()), separators=(",", ":"))
    fields = {"method": method, "data_version": data_version, "seed": int(seed), "threshold_s": float(threshold_s),
              "budget_units": float(budget_units), "candidates_sha256": hashlib.sha256(cand.encode()).hexdigest()}
    return identity_with_selection(fields, chosen_ids)


def identity_with_selection(identity: dict, chosen_ids) -> dict:
    """Distinguish different completed decisions from the same bounded search inputs."""
    import hashlib
    import json

    fields = {key: value for key, value in identity.items() if key != "identity_sha256"}
    if chosen_ids is not None:
        encoded = json.dumps(list(chosen_ids), separators=(",", ":")).encode()
        fields["chosen_ids_sha256"] = hashlib.sha256(encoded).hexdigest()
    fields["identity_sha256"] = hashlib.sha256(json.dumps(fields, sort_keys=True).encode()).hexdigest()
    return fields


IDENTITY_TOLERANCE_POP = 0.5
