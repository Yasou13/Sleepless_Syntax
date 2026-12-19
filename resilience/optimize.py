"""Budget-constrained flood restoration and cooling coverage (contract v2)."""

import math
import random
from collections import defaultdict
from dataclasses import dataclass, field, replace
from fractions import Fraction
from itertools import combinations
from os import PathLike
from time import perf_counter

import networkx as nx

from resilience.access import (
    _SOURCE_KINDS, _field, _node_id, _nonnegative, _population_sum, _records,
    _travel_time_weight, calculate_access, facility_utilization,
)


@dataclass
class FloodState:
    """Working scenario graph, original segment edges, and restoration ledger."""

    graph: nx.MultiDiGraph
    before: dict
    disrupted: dict
    candidate_costs: dict[str, float]
    _original_edges: dict[str, list[tuple]]
    restored_ids: set[str] = field(default_factory=set)
    spent_units: float = 0.0
    # City view without facilities disabled by the scenario (None = all facilities active).
    scenario_city: object = None
    disabled_facility_ids: tuple = ()


def _scenario_copy(graph):
    disrupted = graph.copy()
    kinds = set(graph.graph.get("source_kinds", ()))
    original_kind = graph.graph.get("kind")
    if original_kind in _SOURCE_KINDS:
        kinds.add(original_kind)
    disrupted.graph["source_kinds"] = sorted(kinds)
    disrupted.graph["kind"] = "SCENARIO"
    return disrupted


def _apply_impacts(graph, edge_impacts):
    if not graph.is_directed() or not graph.is_multigraph():
        raise ValueError("Flood impacts require a directed MultiDiGraph")

    disrupted = _scenario_copy(graph)
    seen_edges = set()
    segment_costs = {}
    closed_segments = set()

    for impact in edge_impacts:
        edge_id = tuple(_field(impact, name) for name in ("u", "v", "key"))
        if not all(isinstance(part, str) and part for part in edge_id):
            raise ValueError("Flood impact u, v and key must be nonempty strings")
        if edge_id in seen_edges:
            raise ValueError(f"Duplicate flood impact for edge {edge_id}")
        if not graph.has_edge(*edge_id):
            raise ValueError(f"Unknown flood edge {edge_id}")
        seen_edges.add(edge_id)

        original = graph.edges[edge_id]
        segment_id = _field(impact, "physical_segment_id")
        if (not isinstance(segment_id, str) or not segment_id
                or original.get("physical_segment_id") != segment_id):
            raise ValueError(f"physical_segment_id mismatch for edge {edge_id}")

        status = _field(impact, "status")
        if status not in {"open", "slow", "closed"}:
            raise ValueError(f"Invalid flood status for edge {edge_id}: {status!r}")
        multiplier = _field(impact, "multiplier")
        if status != "closed" or multiplier is not None:
            multiplier = _nonnegative(multiplier, f"multiplier for edge {edge_id}")
            if multiplier < 1:
                raise ValueError(f"multiplier for edge {edge_id} must be at least 1")

        cost = _nonnegative(_field(impact, "reopen_cost_units"), "reopen_cost_units")
        if cost <= 0:
            raise ValueError("reopen_cost_units must be positive")
        if segment_id in segment_costs and segment_costs[segment_id] != cost:
            raise ValueError(f"Conflicting reopen_cost_units for segment {segment_id!r}")
        segment_costs[segment_id] = cost

        if status == "closed":
            disrupted.remove_edge(*edge_id)
            closed_segments.add(segment_id)
        elif status == "slow":
            seconds = _nonnegative(original.get("travel_time_s"), "travel_time_s")
            disrupted.edges[edge_id]["travel_time_s"] = _nonnegative(
                seconds * multiplier, f"slowed travel_time_s for edge {edge_id}"
            )

    candidate_costs = {segment: segment_costs[segment] for segment in sorted(closed_segments)}
    return disrupted, candidate_costs


def apply_flood(graph, edge_impacts) -> nx.MultiDiGraph:
    """Copy the v2 graph, remove closed edges, and multiply slow edge weights.

    Each impact addresses one (u, v, key). Unlisted and open edges retain their
    original weights. The original graph, directions, keys and nodes are preserved.
    """
    disrupted, _ = _apply_impacts(graph, edge_impacts)
    return disrupted


def _without_facilities(city, disabled):
    """City view whose facility list omits ``disabled`` IDs (the bundle itself is not changed)."""
    disabled = set(disabled)
    return {"manifest": _field(city, "manifest", {}), "kind": _field(city, "kind"),
            "city_id": _field(city, "city_id"), "demand": _field(city, "demand"),
            "facilities": [f for f in _records(city, "facilities") if _field(f, "facility_id") not in disabled]}


def prepare_flood(city, graph, edge_impacts, threshold_s, disabled_facility_ids=()) -> FloodState:
    """Build a restorable scenario and measure before/disrupted hospital access.

    A physical segment with at least one closed edge is a restoration candidate.
    Its snapshot includes every original direction and parallel key sharing its
    segment ID, including edges whose weights were slowed by the scenario.
    """
    before = calculate_access(city, graph, "hospital", threshold_s)
    disrupted_graph, costs = _apply_impacts(graph, edge_impacts)
    disabled = tuple(sorted(set(disabled_facility_ids or ())))
    known = {_field(f, "facility_id") for f in _records(city, "facilities")}
    if set(disabled) - known:
        raise ValueError(f"Unknown disabled_facility_ids: {sorted(set(disabled) - known)}")
    scenario_city = _without_facilities(city, disabled) if disabled else None
    disrupted = calculate_access(scenario_city or city, disrupted_graph, "hospital", threshold_s)
    if disabled:
        disrupted["warnings"] = sorted(set(disrupted["warnings"]) | {
            f"{len(disabled)} facility(ies) disabled by the scenario (e.g. hospital inside the flood extent)."})
        disrupted["disabled_facility_ids"] = list(disabled)

    original_edges = {segment: [] for segment in costs}
    for u, v, key, data in graph.edges(keys=True, data=True):
        segment = data.get("physical_segment_id")
        if segment in original_edges:
            original_edges[segment].append((u, v, key, dict(data)))

    return FloodState(disrupted_graph, before, disrupted, costs, original_edges,
                      scenario_city=scenario_city, disabled_facility_ids=disabled)


def restore(state: FloodState, physical_segment_id: str) -> float:
    """Restore all original edges of a closed segment and return its charged cost.

    The working graph is updated in place; a repeated restoration is a no-op
    with zero incremental cost. Before/disrupted metrics remain snapshots.
    """
    if physical_segment_id not in state.candidate_costs:
        raise ValueError(f"Unknown restoration candidate {physical_segment_id!r}")
    if physical_segment_id in state.restored_ids:
        return 0.0

    cost = state.candidate_costs[physical_segment_id]
    new_spent = _nonnegative(state.spent_units + cost, "spent_units")
    for u, v, key, data in state._original_edges[physical_segment_id]:
        state.graph.add_edge(u, v, key=key)
        attributes = state.graph.edges[u, v, key]
        attributes.clear()
        attributes.update(data)

    state.restored_ids.add(physical_segment_id)
    state.spent_units = new_spent
    return cost


class _SearchTimeout(Exception):
    pass


@dataclass(frozen=True)
class _Selection:
    """Selection score: population for flood, weighted priority units for heat."""

    chosen_ids: tuple[str, ...]
    accessible_pop: float
    status: str = "complete"
    stop_reason: str | None = None


class _BudgetSearch:
    """Shared feasible costs, search methods, and subset objective cache."""

    def __init__(self, budget_units, candidate_costs, initial_value):
        self.budget = Fraction(str(budget_units))
        self.costs = {candidate: Fraction(str(cost)) for candidate, cost in candidate_costs.items()}
        self.initial = _Selection((), initial_value)
        self.cache = {frozenset(): self.initial.accessible_pop}
        self.cache_hits = 0
        self.evaluations = 0

    def cost(self, chosen_ids):
        return sum((self.costs[candidate] for candidate in chosen_ids), Fraction(0))

    @staticmethod
    def check_time(deadline):
        if perf_counter() >= deadline:
            raise _SearchTimeout

    def evaluate(self, chosen_ids, deadline):
        self.check_time(deadline)
        key = frozenset(chosen_ids)
        if key in self.cache:
            self.cache_hits += 1
        else:
            self.cache[key] = self.objective(key)
            self.evaluations += 1
        self.check_time(deadline)
        return self.cache[key]

    def marginal_gain(self, selected, candidate, accessible):
        return accessible - selected.accessible_pop

    def greedy(self, deadline):
        selected = self.initial
        try:
            while True:
                self.check_time(deadline)
                remaining = self.budget - self.cost(selected.chosen_ids)
                feasible = [candidate for candidate, cost in self.costs.items()
                            if candidate not in selected.chosen_ids and cost <= remaining]
                if not feasible:
                    return replace(selected, stop_reason="no_affordable_candidates")

                best = None
                best_ratio = Fraction(0)
                # Costs are in stable ID order. Strict improvement keeps the first tie.
                for candidate in feasible:
                    chosen = selected.chosen_ids + (candidate,)
                    accessible = self.evaluate(chosen, deadline)
                    gain = self.marginal_gain(selected, candidate, accessible)
                    ratio = Fraction(str(gain)) / self.costs[candidate]
                    if ratio > best_ratio:
                        best = _Selection(chosen, accessible)
                        best_ratio = ratio
                if best is None and self.lookahead >= 2:
                    best = self._pair_step(selected, feasible, remaining, deadline)
                if best is None:
                    return replace(selected, stop_reason="no_positive_marginal_gain")
                selected = best
        except _SearchTimeout:
            return replace(selected, status="timeout", stop_reason="time_budget_exceeded")

    lookahead = 1  # 2: when no single candidate gains, try affordable pairs (serial bottlenecks)

    def _pair_step(self, selected, feasible, remaining, deadline):
        """Best positive gain/cost pair; both members are added (in ID order)."""
        best, best_ratio = None, Fraction(0)
        for a, b in combinations(feasible, 2):
            pair_cost = self.costs[a] + self.costs[b]
            if pair_cost > remaining:
                continue
            chosen = selected.chosen_ids + (a, b)
            accessible = self.evaluate(chosen, deadline)
            ratio = Fraction(str(accessible - selected.accessible_pop)) / pair_cost
            if ratio > best_ratio:
                best, best_ratio = _Selection(chosen, accessible), ratio
        if best is not None:
            self.pair_steps += 1
        return best

    pair_steps = 0

    def ordered(self, order, deadline):
        chosen = []
        remaining = self.budget
        try:
            for candidate in order:
                self.check_time(deadline)
                if self.costs[candidate] <= remaining:
                    chosen.append(candidate)
                    remaining -= self.costs[candidate]
            accessible = self.evaluate(chosen, deadline)
            return _Selection(tuple(chosen), accessible)
        except _SearchTimeout:
            return replace(self.initial, status="timeout", stop_reason="time_budget_exceeded")

    def exhaustive(self, deadline):
        best = self.initial
        best_cost = Fraction(0)
        try:
            for size in range(1, len(self.costs) + 1):
                for chosen in combinations(self.costs, size):
                    self.check_time(deadline)
                    cost = self.cost(chosen)
                    if cost > self.budget:
                        continue
                    accessible = self.evaluate(chosen, deadline)
                    # Prefer lower cost, then lexicographic IDs, on equal coverage.
                    if (accessible > best.accessible_pop or
                            (accessible == best.accessible_pop and
                             (cost, chosen) < (best_cost, best.chosen_ids))):
                        best = _Selection(chosen, accessible)
                        best_cost = cost
            return best
        except _SearchTimeout:
            return replace(best, status="timeout", stop_reason="time_budget_exceeded")


NETWORK_HAZARDS = frozenset({"flood", "earthquake"})
COVERAGE_HAZARDS = frozenset({"heat", "drought", "greening"})


def _apply_edges_temporarily(graph, edges):
    """Write original edge records into graph and return an undo log."""
    saved = []
    for u, v, key, data in edges:
        previous = dict(graph.edges[u, v, key]) if graph.has_edge(u, v, key) else None
        saved.append((u, v, key, previous))
        graph.add_edge(u, v, key=key)
        attributes = graph.edges[u, v, key]
        attributes.clear()
        attributes.update(data)
    return saved


def _undo_edges(graph, saved):
    for u, v, key, previous in reversed(saved):
        if previous is None:
            graph.remove_edge(u, v, key)
        else:
            attributes = graph.edges[u, v, key]
            attributes.clear()
            attributes.update(previous)


def _core_node_population(metrics):
    """Core mapped population per network node, from a calculate_access result."""
    grouped = defaultdict(list)
    for cell in metrics["cell_access"].values():
        if not cell["unmapped"]:
            grouped[cell["node_id"]].append(cell["pop_est"])
    return {node: _population_sum(values) for node, values in grouped.items()}


class _FloodSearch(_BudgetSearch):
    """Restoration search. The objective restores edges in place, runs a
    threshold-cutoff multi-source Dijkstra and undoes the change, so no graph
    copy is made per evaluation; the result equals calculate_access's
    accessible_pop_est for the same restoration set."""

    lookahead = 2

    def __init__(self, city, state, threshold_s, budget_units, candidates):
        self.city = city
        self.state = state
        self.threshold_s = threshold_s
        self.node_pop = _core_node_population(state.before)
        self.sources = list(state.disrupted["active_facility_nodes"])
        super().__init__(budget_units, {candidate: state.candidate_costs[candidate] for candidate in candidates},
                         state.disrupted["accessible_pop_est"])

    def after_graph(self, chosen_ids):
        if not chosen_ids:
            return self.state.graph
        working = replace(self.state, graph=self.state.graph.copy(),
                          restored_ids=set(), spent_units=0.0)
        for candidate in sorted(chosen_ids):
            restore(working, candidate)
        return working.graph

    def full_metrics(self, chosen_ids):
        if not chosen_ids:
            return self.state.disrupted
        return calculate_access(self.state.scenario_city or self.city, self.after_graph(chosen_ids), "hospital",
                                self.threshold_s)

    def _reverse_adjacency(self):
        """Static reverse adjacency of the disrupted graph (fastest parallel arc) plus,
        per candidate, the reverse arcs its restoration adds back. Built once per search."""
        if getattr(self, "_rev", None) is None:
            rev = defaultdict(dict)
            for u, v, data in self.state.graph.edges(data=True):
                t = float(data["travel_time_s"])
                if t < rev[v].get(u, math.inf):
                    rev[v][u] = t
            self._rev = {node: list(arcs.items()) for node, arcs in rev.items()}
            self._extra = {}
            for candidate, edges in self.state._original_edges.items():
                extra = defaultdict(dict)
                for u, v, _, data in edges:
                    t = float(data["travel_time_s"])
                    if t < extra[v].get(u, math.inf):
                        extra[v][u] = t
                self._extra[candidate] = extra
        return self._rev, self._extra

    def objective(self, chosen_ids):
        """Accessible population after restoring ``chosen_ids``: heap Dijkstra on the
        static reverse adjacency with the restored arcs added (no graph copy or mutation).
        Equals calculate_access's accessible_pop_est for the same restoration set."""
        import heapq

        if not chosen_ids:
            return self.state.disrupted["accessible_pop_est"]
        rev, extra_by_candidate = self._reverse_adjacency()
        extra = defaultdict(list)
        for candidate in chosen_ids:
            for v, arcs in extra_by_candidate[candidate].items():
                extra[v].extend(arcs.items())
        cutoff = self.threshold_s
        dist = {}
        heap = [(0.0, node) for node in sorted(set(self.sources))]
        heapq.heapify(heap)
        while heap:
            d, node = heapq.heappop(heap)
            if node in dist:
                continue
            dist[node] = d
            for arcs in (rev.get(node, ()), extra.get(node, ())):
                for u, t in arcs:
                    nd = d + t
                    if nd <= cutoff and u not in dist:
                        heapq.heappush(heap, (nd, u))
        return _population_sum(self.node_pop[node] for node in sorted(dist) if node in self.node_pop)


def _percentage(numerator, denominator):
    if not denominator:
        return "N/A"
    percent = 100 * (numerator / denominator)
    return percent if math.isfinite(percent) else "N/A"


def _gain_metrics(disrupted, gain):
    return {
        "gain_accessible_pop_est": gain,
        "coverage_gain_pp": _percentage(gain, disrupted["total_pop"]),
        "relative_gain_pct": _percentage(gain, disrupted["accessible_pop_est"]),
    }


def _comparison(search, method, selection, runtime_s):
    return {
        "method": method,
        "status": selection.status,
        "stop_reason": selection.stop_reason,
        "chosen_ids": list(selection.chosen_ids),
        "spent_units": float(search.cost(selection.chosen_ids)),
        "accessible_pop_est": selection.accessible_pop,
        **_gain_metrics(search.state.disrupted, selection.accessible_pop - search.initial.accessible_pop),
        "runtime_s": runtime_s,
    }


def _random_trials(search, seed, time_budget_s, comparison):
    started = perf_counter()
    deadline = started + time_budget_s
    seeds = list(range(seed, seed + 10))
    runs = []
    representative = search.initial
    for trial_seed in seeds:
        trial_start = perf_counter()
        order = list(search.costs)
        random.Random(trial_seed).shuffle(order)
        selection = search.ordered(order, deadline)
        if trial_seed == seed:
            representative = selection
        if selection.status == "timeout":
            break
        runs.append({"seed": trial_seed, **comparison(
            search, "random", selection, perf_counter() - trial_start
        )})

    complete = len(runs) == len(seeds)
    if not complete:
        representative = replace(representative, status="timeout", stop_reason="time_budget_exceeded")
    return representative, runs, seeds, perf_counter() - started, complete


def _random_comparison(search, seed, time_budget_s):
    representative, runs, seeds, runtime_s, complete = _random_trials(search, seed, time_budget_s, _comparison)
    row = {
        "method": "random", "status": "complete" if complete else "timeout",
        "aggregation": "mean_of_10_seeds", "seeds": seeds, "completed_runs": len(runs),
        "runs": runs, "chosen_ids": None, "runtime_s": runtime_s,
        "accessible_pop_est": None, "spent_units": None, "gain_accessible_pop_est": None,
        "coverage_gain_pp": None, "relative_gain_pct": None,
        "mean_gain_accessible_pop_est": None,
        "min_gain_accessible_pop_est": None, "max_gain_accessible_pop_est": None,
    }
    if complete:
        accessible = math.fsum(run["accessible_pop_est"] / len(runs) for run in runs)
        gains = [run["gain_accessible_pop_est"] for run in runs]
        mean_gain = math.fsum(gain / len(runs) for gain in gains)
        row.update(
            accessible_pop_est=accessible,
            spent_units=math.fsum(run["spent_units"] / len(runs) for run in runs),
            mean_gain_accessible_pop_est=mean_gain,
            min_gain_accessible_pop_est=min(gains), max_gain_accessible_pop_est=max(gains),
            **_gain_metrics(search.state.disrupted, mean_gain),
        )
    return representative, row


def _run_searches(search, seed, time_budget_s, comparison, random_comparison):
    comparisons = []
    selections = {}
    method_start = perf_counter()
    selections["greedy"] = search.greedy(method_start + time_budget_s)
    comparisons.append(comparison(search, "greedy", selections["greedy"], perf_counter() - method_start))

    selections["random"], random_row = random_comparison(search, seed, time_budget_s)
    comparisons.append(random_row)

    method_start = perf_counter()
    order = sorted(search.costs, key=lambda candidate: (search.costs[candidate], candidate))
    selections["cheapest"] = search.ordered(order, method_start + time_budget_s)
    comparisons.append(comparison(search, "cheapest", selections["cheapest"], perf_counter() - method_start))

    if len(search.costs) <= 12:
        method_start = perf_counter()
        selections["exhaustive"] = search.exhaustive(method_start + time_budget_s)
        comparisons.append(comparison(search, "exhaustive", selections["exhaustive"], perf_counter() - method_start))
    else:
        comparisons.append({"method": "exhaustive", "status": "skipped",
                            "stop_reason": "candidate_limit_exceeded", "runtime_s": 0.0})
    return selections, comparisons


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

    def __init__(self, budget, costs, coverages, existing_nodes, demand, baseline):
        self.coverages = coverages
        self.existing_nodes = existing_nodes
        self.demand = demand
        self.baseline = baseline
        super().__init__(budget, costs, demand.coverage(existing_nodes)[1])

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
    else:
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
    for order, candidate in enumerate(selection.chosen_ids, start=1):
        pop, weighted = search.coverage(selection.chosen_ids[:order])
        cost = float(search.costs[candidate])
        cumulative_cost += cost
        name = _field(facilities.get(candidate, {}), "name")
        steps.append({
            "order": order, "intervention_id": candidate,
            "label": f"{name or candidate} noktasını aç",
            "type": {"drought": "water_point", "greening": "tree_corridor"}.get(hazard_type, "cooling_center"),
            "cost_units": cost, "gain_pop_est": pop - previous_pop, "cumulative_pop_est": pop - start_pop,
            "weighted_gain": weighted - previous_weighted, "cumulative_weighted": weighted - start_weighted,
            "cumulative_cost": cumulative_cost,
            "geometry_ref": f"layers/facilities.geojson#{candidate}",
        })
        previous_pop, previous_weighted = pop, weighted
    return steps


def _plan_heat(city, scenario, city_id, scenario_id, budget, threshold, method, seed,
               max_candidates, time_budget_s, started):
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

    initial_gains = {key: demand.coverage(nodes - existing_nodes)[1] for key, nodes in coverages.items()}
    ranked = sorted(costs, key=lambda key: (-Fraction(str(initial_gains[key])) / Fraction(str(costs[key])), key))
    candidates = sorted(ranked[:max_candidates])
    if method == "exhaustive" and len(candidates) > 12:
        raise ValueError("Exhaustive search supports at most 12 shortlisted candidates")
    search = _HeatSearch(budget, {key: costs[key] for key in candidates}, coverages, existing_nodes, demand, baseline)
    selections, comparisons = _run_searches(search, seed, time_budget_s, _heat_comparison, _heat_random_comparison)
    chosen = selections[method]
    after = _heat_after(city, graph, threshold, facilities, chosen.chosen_ids, demand, source_kinds, baseline,
                        types)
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
    utilization = facility_utilization(_active_view(city, facilities, chosen.chosen_ids, types), graph,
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

    return {
        "schema_version": "2", "city_id": city_id, "scenario_id": scenario_id, "kind": "SCENARIO",
        "source_kinds": source_kinds, "service_type": types[0], "hazard_type": hazard_type,
        "steps": _coverage_steps(search, chosen, facilities, hazard_type, scenario_id),
        "weighting": _field(scenario, "weighting", "uniform"),
        "capacity_model": "uncapacitated", "objective": "priority_weighted_population_coverage",
        "weighted_coverage_basis": "known_weights_core_including_unmapped",
        "method": method, "status": chosen.status, "threshold_s": threshold, "budget_units": budget,
        "spent_units": float(search.cost(chosen.chosen_ids)), "chosen_ids": list(chosen.chosen_ids), "seed": seed,
        "before": baseline, "disrupted": baseline, "after": after,
        "capacity_utilization": utilization,
        **_heat_gain_metrics(baseline, after["accessible_pop_est"], after["weighted_accessible_pop_est"]),
        "comparisons": comparisons, "greedy_gap": gap, "candidate_ids": candidates,
        "candidate_count": len(candidates), "total_candidate_count": len(costs),
        "requested_candidate_count": len(requested), "excluded_candidates": excluded,
        "candidate_limit": max_candidates, "candidate_costs": {key: costs[key] for key in candidates},
        "candidate_coverage": candidate_coverage, "shortlist_policy": "descending_initial_weighted_gain_per_cost_then_id",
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


def _shortest_path_tree(graph, sources, cutoff, extra_cost=None):
    """Reverse Dijkstra to the nearest source; pred[node] is the (u, v, key) edge
    leaving node on its shortest path toward a source (fastest parallel key).
    ``extra_cost(data)`` adds a penalty per edge (used for the reconnection proxy)."""
    import heapq

    dist = {node: 0.0 for node in sources}
    pred = {}
    heap = [(0.0, node) for node in sorted(sources)]
    heapq.heapify(heap)
    while heap:
        distance, node = heapq.heappop(heap)
        if distance > dist.get(node, math.inf):
            continue
        for u, _, key, data in graph.in_edges(node, keys=True, data=True):
            candidate = distance + float(data["travel_time_s"]) + (extra_cost(data) if extra_cost else 0.0)
            if candidate <= cutoff and candidate < dist.get(u, math.inf):
                dist[u] = candidate
                pred[u] = (u, node, key)
                heapq.heappush(heap, (candidate, u))
    return dist, pred


def _carried(graph, pred, lost, candidate_of_segment):
    carried = defaultdict(float)
    for node in sorted(lost):
        touched = set()
        current = node
        while current in pred:
            u, v, key = pred[current]
            candidate = candidate_of_segment.get(graph.edges[u, v, key].get("physical_segment_id"))
            if candidate is not None:
                touched.add(candidate)
            current = v
        for candidate in touched:
            carried[candidate] += lost[node]
    return carried


def _impact_scores(graph, state, threshold_s, candidate_of_segment):
    """Two proxies of how much lost population each closed candidate serves:
    ``spt``: on the original shortest-path tree to the nearest working hospital;
    ``reconnect``: on the cheapest-reconnection tree, where a closed edge costs
    its restoration cost x 10 x threshold extra (fewest/cheapest closures first),
    so cheap bottlenecks on alternative routes are not missed."""
    sources = [node for node in state.disrupted["active_facility_nodes"] if node in graph]
    lost = defaultdict(float)
    for cell_id, cell in state.before["cell_access"].items():
        if cell["accessible"] and not state.disrupted["cell_access"][cell_id]["accessible"]:
            lost[cell["node_id"]] += cell["pop_est"]
    _, pred = _shortest_path_tree(graph, sources, threshold_s)
    spt = _carried(graph, pred, lost, candidate_of_segment)
    seg_cost = {}
    for candidate, edges in state._original_edges.items():
        for *_, data in edges:
            seg_cost[data.get("physical_segment_id")] = state.candidate_costs[candidate] / max(1, len(edges))
    penalty = 10.0 * max(threshold_s, 1.0)
    _, pred_r = _shortest_path_tree(graph, sources, math.inf,
                                    lambda d: penalty * seg_cost.get(d.get("physical_segment_id"), 0.0))
    reconnect = _carried(graph, pred_r, lost, candidate_of_segment)
    ids = sorted(set(candidate_of_segment.values()))
    return {c: spt.get(c, 0.0) for c in ids}, {c: reconnect.get(c, 0.0) for c in ids}


def _impact_ranking(graph, state, threshold_s, candidate_of_segment):
    """Population that lost access, carried by each closed candidate on the
    original-graph shortest-path tree to the nearest hospital."""
    # Paths to facilities that still operate in the scenario.
    sources = [node for node in state.disrupted["active_facility_nodes"] if node in graph]
    _, pred = _shortest_path_tree(graph, sources, threshold_s)
    carried = defaultdict(float)
    lost = defaultdict(float)
    for cell_id, cell in state.before["cell_access"].items():
        if cell["accessible"] and not state.disrupted["cell_access"][cell_id]["accessible"]:
            lost[cell["node_id"]] += cell["pop_est"]
    for node in sorted(lost):
        touched = set()
        current = node
        while current in pred:
            u, v, key = pred[current]
            candidate = candidate_of_segment.get(graph.edges[u, v, key].get("physical_segment_id"))
            if candidate is not None:
                touched.add(candidate)
            current = v
        for candidate in touched:
            carried[candidate] += lost[node]
    return {candidate: carried.get(candidate, 0.0) for candidate in sorted(set(candidate_of_segment.values()))}


def _road_key(data):
    for attribute in ("name", "osmid"):
        value = data.get(attribute)
        if value not in (None, "", "nan"):
            return f"{attribute}:{value}"
    return None


def _group_segments(graph, state, mode="road"):
    """Merge closed segments into one road_segment_group intervention; cost is
    the sum of member costs.

    road: touching segments with the same OSM name/osmid.
    corridor: road rule plus serial chains, i.e. closed segments meeting at a
    node that has exactly two neighbours in the original graph (a bridge and
    its approach road): opening only one of them never reconnects anything."""
    segments = sorted(state.candidate_costs)
    parent = {segment: segment for segment in segments}

    def find(segment):
        while parent[segment] != segment:
            parent[segment] = parent[parent[segment]]
            segment = parent[segment]
        return segment

    by_node_key = defaultdict(set)
    for segment in segments:
        for u, v, _, data in state._original_edges[segment]:
            road = _road_key(data)
            if road is not None:
                by_node_key[(u, road)].add(segment)
                by_node_key[(v, road)].add(segment)
    if mode == "corridor":
        at_node = defaultdict(set)
        for segment in segments:
            for u, v, _, _ in state._original_edges[segment]:
                at_node[u].add(segment)
                at_node[v].add(segment)
        for node, members in at_node.items():
            if len(members) > 1 and len(set(graph.predecessors(node)) | set(graph.successors(node))) == 2:
                by_node_key[(node, "serial_chain")] |= members
    for members in by_node_key.values():
        ordered = sorted(members)
        for other in ordered[1:]:
            root_a, root_b = find(ordered[0]), find(other)
            if root_a != root_b:
                parent[max(root_a, root_b)] = min(root_a, root_b)

    groups = defaultdict(list)
    for segment in segments:
        groups[find(segment)].append(segment)
    costs, edges, members = {}, {}, {}
    for root, group in groups.items():
        group_id = root if len(group) == 1 else f"grp:{root}"
        costs[group_id] = math.fsum(state.candidate_costs[segment] for segment in group)
        edges[group_id] = [edge for segment in group for edge in state._original_edges[segment]]
        members[group_id] = group
    state.candidate_costs = dict(sorted(costs.items()))
    state._original_edges = edges
    return members


def _intervention_label(edges, candidate):
    for _, _, _, data in edges:
        name = data.get("name")
        if name not in (None, "", "nan"):
            return f"{name} onarımı"
    return f"Yol segmenti {candidate} onarımı"


def _flood_steps(search, selection, members, hazard_type, scenario_id):
    """Road map: chosen interventions in selection order with cumulative gain."""
    steps = []
    cumulative_cost = 0.0
    previous = search.initial.accessible_pop
    for order, candidate in enumerate(selection.chosen_ids, start=1):
        value = search.evaluate(selection.chosen_ids[:order], math.inf)
        cost = float(search.costs[candidate])
        cumulative_cost += cost
        segment_ids = members.get(candidate, [candidate])
        steps.append({
            "order": order, "intervention_id": candidate,
            "label": _intervention_label(search.state._original_edges[candidate], candidate),
            "type": "road_segment_group" if len(segment_ids) > 1 else "road_segment",
            "segment_ids": segment_ids, "cost_units": cost,
            "gain_pop_est": value - previous, "cumulative_pop_est": value - search.initial.accessible_pop,
            "cumulative_cost": cumulative_cost,
            "geometry_ref": f"scenarios/{hazard_type}/{scenario_id}/hazard.geojson#{candidate}",
        })
        previous = value
    return steps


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
    impacts = _field(scenario, "edge_impacts")
    if impacts is None:
        raise ValueError("Flood scenario is missing edge_impacts")
    graph = _field(city, "drive")
    if isinstance(graph, (str, PathLike)):
        graph = nx.read_graphml(graph, node_type=str, edge_key_type=str, force_multigraph=True)
    if not isinstance(graph, nx.MultiDiGraph):
        raise ValueError("City drive must be a directed MultiDiGraph or GraphML path")

    state = prepare_flood(city, graph, impacts, threshold_s, _field(scenario, "disabled_facility_ids") or ())
    source_kinds = set(state.disrupted["source_kinds"])
    for reference in _field(scenario, "source_refs", ()):
        kind = _field(reference, "kind", reference if isinstance(reference, str) else None)
        if kind in _SOURCE_KINDS:
            source_kinds.add(kind)
    state.graph.graph["source_kinds"] = sorted(source_kinds)
    state.disrupted["source_kinds"] = sorted(source_kinds)

    members = {}
    if grouping in {"road", "corridor"}:
        members = _group_segments(graph, state, grouping)
    candidate_of_segment = {segment: group for group, segs in members.items() for segment in segs} or {
        segment: segment for segment in state.candidate_costs}
    impact, reconnect = _impact_scores(graph, state, threshold_s, candidate_of_segment)
    if shortlist == "impact":
        # Lost population on the cheapest-reconnection tree, then on the original
        # shortest-path tree, then edge count, then ID.
        ranked = sorted(state.candidate_costs, key=lambda item: (
            -reconnect.get(item, 0.0), -impact.get(item, 0.0), -len(state._original_edges[item]), item))
        policy = ("descending_lost_population_on_cheapest_reconnection_tree_then_original_shortest_path_tree"
                  "_then_edge_count_then_id")
    else:
        # More represented direction/key edges first; stable IDs resolve equal ranks.
        ranked = sorted(state.candidate_costs, key=lambda item: (-len(state._original_edges[item]), item))
        policy = "descending_original_directed_edge_count_then_id"
    candidates = sorted(ranked[:max_candidates])
    search = _FloodSearch(city, state, threshold_s, budget_units, candidates)
    if method == "exhaustive" and len(candidates) > 12:
        raise ValueError("Exhaustive search supports at most 12 shortlisted candidates")

    selections, comparisons = _run_searches(search, seed, time_budget_s, _comparison, _random_comparison)

    chosen = selections[method]
    after = search.full_metrics(chosen.chosen_ids)
    greedy = selections["greedy"]
    exact = selections.get("exhaustive")
    gap = "N/A"
    if exact and exact.status == greedy.status == "complete":
        optimum_gain = exact.accessible_pop - search.initial.accessible_pop
        if optimum_gain > 0:
            gap = (exact.accessible_pop - greedy.accessible_pop) / optimum_gain

    utilization = facility_utilization(state.scenario_city or city, search.after_graph(chosen.chosen_ids),
                                       "hospital", threshold_s, after["cell_access"])
    warnings = set(state.before["warnings"] + state.disrupted["warnings"] + after["warnings"]
                   + utilization["warnings"])
    if greedy.stop_reason == "no_positive_marginal_gain":
        warnings.add("Greedy stopped at zero marginal gain; combined restorations can still improve access.")
    if gap != "N/A" and gap > 0:
        warnings.add("Greedy achieved less access than exhaustive search on the shared shortlist.")
    if greedy.status == "complete":
        for row in comparisons:
            if (row["method"] in {"random", "cheapest"} and row["status"] == "complete"
                    and row["gain_accessible_pop_est"] > greedy.accessible_pop - search.initial.accessible_pop):
                warnings.add(f"Greedy achieved less access than the {row['method']} baseline.")
    if len(candidates) < len(ranked):
        warnings.add("A shared candidate shortlist was applied; excluded segments were not optimized.")
    if exact is None:
        warnings.add("Exhaustive search skipped because the shortlist exceeds 12 candidates.")
    if any(row["status"] == "timeout" for row in comparisons):
        warnings.add("Search time budget exceeded; timed-out results are incomplete and have no optimality guarantee.")

    return {
        "schema_version": "2", "city_id": city_id, "scenario_id": scenario_id,
        "kind": "SCENARIO", "source_kinds": sorted(source_kinds), "service_type": "hospital",
        "method": method, "status": chosen.status, "threshold_s": threshold_s,
        "budget_units": budget_units, "spent_units": float(search.cost(chosen.chosen_ids)),
        "chosen_ids": list(chosen.chosen_ids), "seed": seed,
        "before": state.before, "disrupted": state.disrupted, "after": after,
        "capacity_utilization": utilization,
        **_gain_metrics(state.disrupted, after["accessible_pop_est"] - search.initial.accessible_pop),
        "comparisons": comparisons, "greedy_gap": gap,
        "candidate_ids": candidates, "candidate_count": len(candidates),
        "total_candidate_count": len(ranked), "candidate_limit": max_candidates,
        "candidate_costs": {candidate: state.candidate_costs[candidate] for candidate in candidates},
        "shortlist_policy": policy, "grouping": grouping, "hazard_type": hazard_type,
        "candidate_impact_pop_est": {candidate: impact.get(candidate, 0.0) for candidate in candidates},
        "candidate_reconnect_pop_est": {candidate: reconnect.get(candidate, 0.0) for candidate in candidates},
        "greedy_lookahead": search.lookahead, "greedy_pair_steps": search.pair_steps,
        "intervention_groups": {candidate: members.get(candidate, [candidate]) for candidate in candidates},
        "steps": _flood_steps(search, chosen, members, hazard_type, scenario_id),
        "disabled_facility_ids": list(state.disabled_facility_ids),
        "cache": {"scope": "shared_plan_comparisons", "hits": search.cache_hits, "evaluations": search.evaluations,
                  "cached_subsets": len(search.cache)},
        "time_budget_s_per_method": time_budget_s,
        "units": {"population": "people", "travel_time": "seconds", "cost": "scenario_units",
                  "coverage": "fraction", "coverage_gain_pp": "percentage_points",
                  "relative_gain_pct": "percent", "greedy_gap": "fraction"},
        "runtime_s": perf_counter() - started, "warnings": sorted(warnings),
    }
