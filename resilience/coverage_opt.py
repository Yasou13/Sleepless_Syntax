"""Maximum coverage planning on the walk network (heat / drought / greening)."""

import math
from collections import defaultdict
from fractions import Fraction
from os import PathLike
from time import perf_counter

import networkx as nx

from resilience.access import (
    _SOURCE_KINDS, _field, _node_id, _nonnegative, _population_sum, _records, _travel_time_weight,
    calculate_access, facility_utilization,
)
from resilience.search import _BudgetSearch, _gain_metrics, _percentage, _random_trials, _run_searches, tie_key


def _heat_weights(city, scenario):
    known_ids = {_field(cell, "cell_id") for cell in _records(city, "demand")}
    records = _field(scenario, "demand_weights")
    if records is None:
        raise ValueError("Heat scenario requires demand_weights; flood edge_impacts alone is invalid")
    weights = {}
    for record in records:
        cell_id = _field(record, "cell_id")
        if not isinstance(cell_id, str) or cell_id not in known_ids:
            raise ValueError(f"Unknown heat demand cell_id: {cell_id!r}")
        if cell_id in weights:
            raise ValueError(f"Duplicate heat demand weight for {cell_id!r}")
        weights[cell_id] = _nonnegative(_field(record, "weight"), f"weight for cell {cell_id}")
    return weights


class _HeatDemand:
    """Aggregate core demand into walking nodes and retain cell-level unknowns."""

    def __init__(self, baseline, weights):
        self.cells = baseline["cell_access"]
        self.weights = weights
        self.weighted_cells = {
            cell_id: _nonnegative(cell["pop_est"] * weights[cell_id], f"weighted population for {cell_id}")
            for cell_id, cell in self.cells.items() if cell_id in weights
        }
        self.missing_ids = sorted(set(self.cells) - set(weights))
        self.missing_pop = _population_sum(self.cells[cell_id]["pop_est"] for cell_id in self.missing_ids)
        self.weighted_total = _population_sum(self.weighted_cells.values())
        self.weighted_mapped = _population_sum(pop for cell_id, pop in self.weighted_cells.items()
                                               if not self.cells[cell_id]["unmapped"])
        self.weighted_unmapped = _population_sum(pop for cell_id, pop in self.weighted_cells.items()
                                                 if self.cells[cell_id]["unmapped"])
        populations, priorities = defaultdict(list), defaultdict(list)
        for cell_id, cell in self.cells.items():
            if not cell["unmapped"]:
                populations[cell["node_id"]].append(cell["pop_est"])
                if cell_id in self.weighted_cells:
                    priorities[cell["node_id"]].append(self.weighted_cells[cell_id])
        self.node_pop = {node: _population_sum(values) for node, values in populations.items()}
        self.node_priority = {node: _population_sum(values) for node, values in priorities.items()}

    def coverage(self, nodes):
        ordered_nodes = sorted(nodes)
        return (_population_sum(self.node_pop.get(node, 0) for node in ordered_nodes),
                _population_sum(self.node_priority.get(node, 0) for node in ordered_nodes))

    def covered_cells(self, nodes):
        return sorted(cell_id for cell_id, cell in self.cells.items()
                      if not cell["unmapped"] and cell["node_id"] in nodes)

    def annotate(self, metrics, source_kinds):
        cells = metrics["cell_access"]
        accessible = _population_sum(pop for cell_id, pop in self.weighted_cells.items()
                                     if cells[cell_id]["accessible"])
        inaccessible = _population_sum(pop for cell_id, pop in self.weighted_cells.items()
                                       if not cells[cell_id]["unmapped"] and not cells[cell_id]["accessible"])
        return {
            **metrics, "source_kinds": source_kinds,
            "weighted_total_pop_est": self.weighted_total,
            "weighted_mapped_pop_est": self.weighted_mapped,
            "weighted_unmapped_pop_est": self.weighted_unmapped,
            "weighted_accessible_pop_est": accessible,
            "weighted_inaccessible_mapped_pop_est": inaccessible,
            "weighted_coverage": accessible / self.weighted_total if self.weighted_total else None,
            "weighted_coverage_mapped_only": accessible / self.weighted_mapped if self.weighted_mapped else None,
            "weighted_coverage_basis": "known_weights_core_including_unmapped",
            "missing_weight_cell_ids": self.missing_ids, "missing_weight_pop_est": self.missing_pop,
            "capacity_model": "uncapacitated",
            "cell_access": {cell_id: {**cell, "priority_weight": self.weights.get(cell_id),
                                      "weighted_pop_est": self.weighted_cells.get(cell_id)}
                            for cell_id, cell in cells.items()},
            "units": {**metrics["units"], "weighted_population": "priority_weighted_population_units"},
        }


class _HeatSearch(_BudgetSearch):
    """Maximum coverage over cached reverse-walk neighbourhoods."""

    def __init__(self, budget, costs, coverages, existing_nodes, demand, baseline, *, shortlist_order=None):
        self.coverages = coverages
        self.existing_nodes = existing_nodes
        self.demand = demand
        self.baseline = baseline
        super().__init__(budget, costs, demand.coverage(existing_nodes)[1], shortlist_order=shortlist_order)

    def covered_nodes(self, chosen_ids):
        return self.existing_nodes.union(*(self.coverages[key] for key in chosen_ids))

    def coverage(self, chosen_ids):
        return self.demand.coverage(self.covered_nodes(chosen_ids))

    def objective(self, chosen_ids):
        return self.coverage(chosen_ids)[1]

    def marginal_gain(self, selected, candidate, accessible):
        newly_covered = self.coverages[candidate] - self.covered_nodes(selected.chosen_ids)
        return self.demand.coverage(newly_covered)[1]


def _heat_gain_metrics(baseline, accessible, weighted):
    gain = accessible - baseline["accessible_pop_est"]
    weighted_gain = weighted - baseline["weighted_accessible_pop_est"]
    total, weighted_total = baseline["total_pop"], baseline["weighted_total_pop_est"]
    return {
        "accessible_pop_est": accessible, "weighted_accessible_pop_est": weighted,
        "coverage_all_core": accessible / total if total else None,
        "weighted_coverage": weighted / weighted_total if weighted_total else None,
        **_gain_metrics(baseline, gain), "weighted_gain_accessible_pop_est": weighted_gain,
        "weighted_coverage_gain_pp": _percentage(weighted_gain, weighted_total),
        "weighted_relative_gain_pct": _percentage(weighted_gain, baseline["weighted_accessible_pop_est"]),
    }


def _heat_comparison(search, method, selection, runtime_s):
    accessible, weighted = search.coverage(selection.chosen_ids)
    return {"method": method, "status": selection.status, "stop_reason": selection.stop_reason,
            "chosen_ids": list(selection.chosen_ids), "spent_units": float(search.cost(selection.chosen_ids)),
            **_heat_gain_metrics(search.baseline, accessible, weighted), "runtime_s": runtime_s}


def _heat_random_comparison(search, seed, time_budget_s):
    representative, runs, seeds, runtime_s, complete = _random_trials(search, seed, time_budget_s, _heat_comparison)
    row = {"method": "random", "status": "complete" if complete else "timeout",
           "aggregation": "mean_of_10_seeds", "seeds": seeds, "completed_runs": len(runs),
           "runs": runs, "chosen_ids": None, "runtime_s": runtime_s}
    if complete:
        count = len(runs)
        mean_pop = math.fsum(run["accessible_pop_est"] / count for run in runs)
        mean_weighted = math.fsum(run["weighted_accessible_pop_est"] / count for run in runs)
        row.update(_heat_gain_metrics(search.baseline, mean_pop, mean_weighted))
        row["spent_units"] = math.fsum(run["spent_units"] / count for run in runs)
        for name in ("gain_accessible_pop_est", "weighted_gain_accessible_pop_est"):
            gains = [run[name] for run in runs]
            mean = math.fsum(gain / count for gain in gains)
            row.update({name: mean, f"mean_{name}": mean, f"min_{name}": min(gains), f"max_{name}": max(gains)})
    else:
        row.update({name: None for name in _heat_gain_metrics(search.baseline, 0, 0)})
        row["spent_units"] = None
        for name in ("gain_accessible_pop_est", "weighted_gain_accessible_pop_est"):
            row.update({f"{stat}_{name}": None for stat in ("mean", "min", "max")})
    return representative, row


_COVERAGE_TYPES = {
    # hazard_type: (calculate_access service, candidate facility type, existing facility type)
    "heat": ("cooling", "cooling_candidate", "cooling_existing"),
    "drought": ("water", "water_point_candidate", "water_point_existing"),
    "greening": ("greening", "greening_candidate", "greening_existing"),
}


def _heat_candidates(city, scenario, graph, threshold, warnings, candidate_type="cooling_candidate"):
    requested = _field(scenario, "candidate_facility_ids")
    if requested is None or isinstance(requested, (str, bytes)):
        raise ValueError("Heat scenario requires a candidate_facility_ids list")
    requested = list(requested)
    if not all(isinstance(key, str) and key for key in requested) or len(set(requested)) != len(requested):
        raise ValueError("Heat candidate_facility_ids must be unique nonempty strings")

    facilities = {}
    for facility in _records(city, "facilities"):
        facility_id = _field(facility, "facility_id")
        if not isinstance(facility_id, str) or not facility_id or facility_id in facilities:
            raise ValueError("Facility IDs must be unique nonempty strings")
        facilities[facility_id] = facility

    costs, coverages, excluded = {}, {}, {}
    reverse = graph.reverse(copy=False)
    travel_time = _travel_time_weight(graph)
    for key in sorted(requested):
        facility = facilities.get(key)
        if facility is None or _field(facility, "type") != candidate_type:
            raise ValueError(f"Unknown {candidate_type} facility_id: {key!r}")
        node = _node_id(facility, "walk_node_id")
        cost = _field(facility, "cost_units")
        if node is None or node not in graph:
            excluded[key] = "unmapped_walk_node"
            continue
        if cost is None:
            excluded[key] = "unknown_cost"
            continue
        cost = _nonnegative(cost, f"cost_units for {key}")
        if cost <= 0:
            raise ValueError(f"cost_units for {key} must be positive")
        costs[key] = cost
        coverages[key] = set(nx.single_source_dijkstra_path_length(
            reverse, node, cutoff=threshold, weight=travel_time
        ))
    if excluded:
        warnings.add("Candidates with missing walking snaps or unknown costs are excluded from every method.")
    return facilities, costs, coverages, excluded, requested


def _heat_source_kinds(baseline, scenario, facilities, warnings):
    kinds = set(baseline["source_kinds"]) | {"SCENARIO"}
    forecast = _field(scenario, "forecast")
    forecast_kind = _field(forecast, "kind")
    if forecast_kind in _SOURCE_KINDS:
        kinds.add(forecast_kind)
    elif _field(scenario, "access_basis") != "osm_proxy":
        warnings.add("Heat forecast provenance is unknown.")
    for reference in _field(scenario, "source_refs", ()):
        kind = _field(reference, "kind", reference if isinstance(reference, str) else None)
        if kind in _SOURCE_KINDS:
            kinds.add(kind)
    for facility in facilities.values():
        if _field(facility, "type") in {"cooling_existing", "cooling_candidate", "water_point_existing",
                                         "water_point_candidate", "greening_candidate"}:
            kind = _field(facility, "source")
            if isinstance(kind, str) and kind in _SOURCE_KINDS:
                kinds.add(kind)
    return sorted(kinds)


def _active_view(city, facilities, chosen_ids, types):
    active_facilities = [
        {"facility_id": key, "type": types[2], "availability": "assumed",
         "walk_node_id": _field(facility, "walk_node_id"), "capacity": _field(facility, "capacity")}
        if key in chosen_ids else facility
        for key, facility in facilities.items()
    ]
    return {"manifest": _field(city, "manifest", {}), "kind": _field(city, "kind"),
            "demand": _field(city, "demand"), "facilities": active_facilities}


def _heat_after(city, graph, threshold, facilities, chosen_ids, demand, source_kinds, baseline,
                types=_COVERAGE_TYPES["heat"]):
    if not chosen_ids:
        return baseline
    city_view = _active_view(city, facilities, chosen_ids, types)
    return demand.annotate(calculate_access(city_view, graph, types[0], threshold), source_kinds)


def _coverage_steps(search, selection, facilities, hazard_type, scenario_id):
    steps, cumulative_cost = [], 0.0
    previous_pop, previous_weighted = search.coverage(())
    start_pop, start_weighted = previous_pop, previous_weighted
    group_of = dict(getattr(selection, "step_groups", ()) or ())
    for order, candidate in enumerate(selection.chosen_ids, start=1):
        pop, weighted = search.coverage(selection.chosen_ids[:order])
        cost = float(search.costs[candidate])
        cumulative_cost += cost
        name = _field(facilities.get(candidate, {}), "name")
        step = {
            "order": order, "intervention_id": candidate,
            "label": f"{name or candidate} noktasını aç",
            "type": {"drought": "water_point", "greening": "tree_corridor"}.get(hazard_type, "cooling_center"),
            "cost_units": cost, "gain_pop_est": pop - previous_pop, "cumulative_pop_est": pop - start_pop,
            "weighted_gain": weighted - previous_weighted, "cumulative_weighted": weighted - start_weighted,
            "cumulative_cost": cumulative_cost,
            "geometry_ref": f"layers/facilities.geojson#{candidate}",
        }
        if candidate in group_of:
            step["step_group"] = group_of[candidate]
        steps.append(step)
        previous_pop, previous_weighted = pop, weighted
    return steps


class PinnedOverBudgetError(ValueError):
    """E04: the required (pinned) interventions alone cost more than the budget."""


def _plan_heat(city, scenario, city_id, scenario_id, budget, threshold, method, seed,
               max_candidates, time_budget_s, started, exclude_candidates=(), pin_candidates=()):
    hazard_type = _field(scenario, "hazard_type")
    types = _COVERAGE_TYPES[hazard_type]
    graph = _field(city, "walk")
    if isinstance(graph, (str, PathLike)):
        graph = nx.read_graphml(graph, node_type=str, edge_key_type=str, force_multigraph=True)
    if not isinstance(graph, nx.MultiDiGraph):
        raise ValueError("City walk must be a directed MultiDiGraph or GraphML path")
    weights = _heat_weights(city, scenario)
    baseline = calculate_access(city, graph, types[0], threshold)
    demand = _HeatDemand(baseline, weights)
    warnings = set(baseline["warnings"])
    facilities, costs, coverages, excluded, requested = _heat_candidates(
        city, scenario, graph, threshold, warnings, types[1])
    source_kinds = _heat_source_kinds(baseline, scenario, facilities, warnings)
    baseline = demand.annotate(baseline, source_kinds)
    existing_nodes = {cell["node_id"] for cell in baseline["cell_access"].values() if cell["accessible"]}
    # E04: pinned (required) sites are opened first at their own cost; the methods share the remaining budget
    # on top of the access those sites already give, so the comparison is fair and nothing is counted twice.
    pins = [str(k) for k in pin_candidates or ()]
    unknown = [k for k in pins if k not in costs]
    if unknown:
        raise ValueError(f"Zorunlu aday bu senaryonun aday listesinde değil: {', '.join(unknown)}")
    pin_cost = float(sum(costs[k] for k in pins))
    if pin_cost > float(budget) + 1e-9:
        raise PinnedOverBudgetError(
            f"Zorunlu adayların maliyeti ({pin_cost:g} birim) bütçeyi ({float(budget):g} birim) aşıyor; "
            "bütçeyi artırın veya zorunlu adaylardan birini çıkarın.")
    pinned_nodes = set().union(*(coverages[k] for k in pins)) if pins else set()
    pinned_pop = (demand.coverage(existing_nodes | pinned_nodes)[0] - demand.coverage(existing_nodes)[0]) if pins else 0.0
    existing_nodes = existing_nodes | pinned_nodes

    initial_gains = {key: demand.coverage(nodes - existing_nodes)[1] for key, nodes in coverages.items()}
    ranked = sorted(costs, key=lambda key: (-Fraction(str(initial_gains[key])) / Fraction(str(costs[key])), tie_key(key)))
    # E04: candidates the user rejected are removed from every method before shortlisting.
    for key in exclude_candidates:
        if key in costs:
            excluded[key] = "excluded_by_user"
    ranked = [key for key in ranked if key not in set(exclude_candidates) and key not in set(pins)]
    shortlisted = ranked[:max_candidates]
    candidates = sorted(shortlisted, key=tie_key)
    if method == "exhaustive" and len(candidates) > 12:
        raise ValueError("Exhaustive search supports at most 12 shortlisted candidates")
    search = _HeatSearch(float(budget) - pin_cost, {key: costs[key] for key in candidates}, coverages, existing_nodes, demand, baseline,
                         shortlist_order=shortlisted)
    selections, comparisons = _run_searches(search, seed, time_budget_s, _heat_comparison, _heat_random_comparison)
    chosen = selections[method]
    after = _heat_after(city, graph, threshold, facilities, pins + list(chosen.chosen_ids), demand, source_kinds,
                        baseline, types)
    greedy, exact = selections["greedy"], selections.get("exhaustive")
    gap = "N/A"
    if exact and exact.status == greedy.status == "complete":
        optimum_gain = exact.accessible_pop - search.initial.accessible_pop
        if optimum_gain > 0:
            gap = (exact.accessible_pop - greedy.accessible_pop) / optimum_gain

    candidate_coverage = {}
    for key, nodes in coverages.items():
        accessible, weighted = demand.coverage(nodes)
        candidate_coverage[key] = {
            "reachable_node_ids": sorted(nodes), "covered_cell_ids": demand.covered_cells(nodes),
            "accessible_pop_est": accessible, "weighted_accessible_pop_est": weighted,
            "initial_marginal_weighted_pop_est": initial_gains[key],
            "cost_units": costs[key], "shortlisted": key in candidates,
        }
    warnings.update(after["warnings"])
    utilization = facility_utilization(_active_view(city, facilities, pins + list(chosen.chosen_ids), types), graph,
                                       types[0], threshold, after["cell_access"])
    warnings.update(utilization["warnings"])
    warnings.add("Uncapacitated scenario: facility capacities and operational suitability are not modeled.")
    warnings.add("Weighted population measures priority units; unweighted estimates report population separately.")
    warnings.add("Heat before/disrupted both represent existing-only access under the same walk network and priority weights.")
    if chosen.chosen_ids:
        warnings.add("Selected cooling candidates are hypothetically available in the optimized scenario.")
    if _field(scenario, "weighting", "uniform") == "uniform":
        warnings.add("DEGRADED: uniform priority weights; weighted coverage ranks exactly like population coverage.")
    if demand.missing_ids:
        warnings.add("Missing demand weights are unknown and excluded from weighted totals; unweighted population remains included.")
    if len(candidates) < len(costs):
        warnings.add("A shared shortlist by initial marginal weighted gain per cost was applied.")
    if exact is None:
        warnings.add("Exhaustive search skipped because the shortlist exceeds 12 candidates.")
    if gap != "N/A" and gap > 0:
        warnings.add("Greedy achieved less weighted coverage than exhaustive search on the shared shortlist.")
    if any(row["status"] == "timeout" for row in comparisons):
        warnings.add("Search time budget exceeded; timed-out results are incomplete.")

    steps = _coverage_steps(search, chosen, facilities, hazard_type, scenario_id)
    pin_extra = {}
    if pins:
        pin_steps = [{"order": i + 1, "intervention_id": k,
                      "label": f"{_field(facilities.get(k, {}), 'name') or k} noktasını aç (zorunlu)",
                      "type": {"drought": "water_point", "greening": "tree_corridor"}.get(hazard_type, "cooling_center"),
                      "cost_units": float(costs[k]), "pinned": True, "gain_pop_est": None, "gain_scope": "pinned_set",
                      "geometry_ref": f"layers/facilities.geojson#{k}"} for i, k in enumerate(pins)]
        for s in steps:
            s["order"] += len(pins)
            s["cumulative_pop_est"] += pinned_pop
            s["cumulative_cost"] += pin_cost
        steps = pin_steps + steps
        warnings.add("Zorunlu adaylar önce açıldı; yöntem kıyası kalan bütçe için yapıldı.")
        pin_extra = {"pinned_candidates": pins, "pinned_cost_units": pin_cost, "pinned_gain_pop_est": pinned_pop,
                     "remaining_budget_units": float(budget) - pin_cost,
                     "remaining_spent_units": float(search.cost(chosen.chosen_ids)),
                     "comparisons_scope": {"budget_units": float(budget) - pin_cost, "baseline": "pinned_sites_open",
                                           "note": "Yöntem kıyası zorunlu adaylar açıldıktan sonra kalan bütçe içindir."}}
    return {
        **pin_extra,
        "schema_version": "2", "city_id": city_id, "scenario_id": scenario_id, "kind": "SCENARIO",
        "source_kinds": source_kinds, "service_type": types[0], "hazard_type": hazard_type,
        "steps": steps,
        "weighting": _field(scenario, "weighting", "uniform"),
        "capacity_model": "uncapacitated", "objective": "priority_weighted_population_coverage",
        "weighted_coverage_basis": "known_weights_core_including_unmapped",
        "method": method, "status": chosen.status, "threshold_s": threshold, "budget_units": budget,
        "spent_units": pin_cost + float(search.cost(chosen.chosen_ids)), "chosen_ids": pins + list(chosen.chosen_ids), "seed": seed,
        "before": baseline, "disrupted": baseline, "after": after,
        "capacity_utilization": utilization,
        **_heat_gain_metrics(baseline, after["accessible_pop_est"], after["weighted_accessible_pop_est"]),
        "comparisons": comparisons, "greedy_gap": gap, "candidate_ids": candidates,
        "candidate_count": len(candidates), "total_candidate_count": len(costs),
        "requested_candidate_count": len(requested), "excluded_candidates": excluded,
        "candidate_limit": max_candidates, "candidate_costs": {key: costs[key] for key in candidates},
        "candidate_coverage": candidate_coverage, "shortlist_policy": "descending_initial_weighted_gain_per_cost_then_sha256_id",
        "missing_weight_cell_ids": demand.missing_ids, "missing_weight_pop_est": demand.missing_pop,
        "cache": {"scope": "shared_plan_comparisons", "hits": search.cache_hits, "evaluations": search.evaluations,
                  "cached_subsets": len(search.cache)}, "time_budget_s_per_method": time_budget_s,
        "units": {"population": "people", "weighted_population": "priority_weighted_population_units",
                  "travel_time": "seconds", "cost": "scenario_units", "coverage": "fraction",
                  "coverage_gain_pp": "percentage_points", "relative_gain_pct": "percent",
                  "weighted_coverage_gain_pp": "percentage_points", "weighted_relative_gain_pct": "percent",
                  "greedy_gap": "fraction"},
        "runtime_s": perf_counter() - started, "warnings": sorted(warnings),
    }
