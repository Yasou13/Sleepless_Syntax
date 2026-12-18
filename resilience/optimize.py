"""Flood scenario application and budget-constrained restoration (contract v2)."""

import math
import random
from dataclasses import dataclass, field, replace
from fractions import Fraction
from itertools import combinations
from os import PathLike
from time import perf_counter

import networkx as nx

from resilience.access import _SOURCE_KINDS, _field, _nonnegative, calculate_access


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


def prepare_flood(city, graph, edge_impacts, threshold_s) -> FloodState:
    """Build a restorable scenario and measure before/disrupted hospital access.

    A physical segment with at least one closed edge is a restoration candidate.
    Its snapshot includes every original direction and parallel key sharing its
    segment ID, including edges whose weights were slowed by the scenario.
    """
    before = calculate_access(city, graph, "hospital", threshold_s)
    disrupted_graph, costs = _apply_impacts(graph, edge_impacts)
    disrupted = calculate_access(city, disrupted_graph, "hospital", threshold_s)

    original_edges = {segment: [] for segment in costs}
    for u, v, key, data in graph.edges(keys=True, data=True):
        segment = data.get("physical_segment_id")
        if segment in original_edges:
            original_edges[segment].append((u, v, key, dict(data)))

    return FloodState(disrupted_graph, before, disrupted, costs, original_edges)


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
    chosen_ids: tuple[str, ...]
    accessible_pop: float
    status: str = "complete"
    stop_reason: str | None = None


class _FloodSearch:
    """Shared initial state, feasible costs and subset objective cache."""

    def __init__(self, city, state, threshold_s, budget_units, candidates):
        self.city = city
        self.state = state
        self.threshold_s = threshold_s
        self.budget = Fraction(str(budget_units))
        self.costs = {candidate: Fraction(str(state.candidate_costs[candidate]))
                      for candidate in candidates}
        self.initial = _Selection((), state.disrupted["accessible_pop_est"])
        self.cache = {frozenset(): self.initial.accessible_pop}
        self.cache_hits = 0
        self.evaluations = 0

    def cost(self, chosen_ids):
        return sum((self.costs[candidate] for candidate in chosen_ids), Fraction(0))

    def full_metrics(self, chosen_ids):
        if not chosen_ids:
            return self.state.disrupted
        working = replace(self.state, graph=self.state.graph.copy(),
                          restored_ids=set(), spent_units=0.0)
        for candidate in sorted(chosen_ids):
            restore(working, candidate)
        return calculate_access(self.city, working.graph, "hospital", self.threshold_s)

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
            self.cache[key] = self.full_metrics(key)["accessible_pop_est"]
            self.evaluations += 1
        self.check_time(deadline)
        return self.cache[key]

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
                    gain = accessible - selected.accessible_pop
                    ratio = Fraction(str(gain)) / self.costs[candidate]
                    if ratio > best_ratio:
                        best = _Selection(chosen, accessible)
                        best_ratio = ratio
                if best is None:
                    return replace(selected, stop_reason="no_positive_marginal_gain")
                selected = best
        except _SearchTimeout:
            return replace(selected, status="timeout", stop_reason="time_budget_exceeded")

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


def _random_comparison(search, seed, time_budget_s):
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
        runs.append({"seed": trial_seed, **_comparison(
            search, "random", selection, perf_counter() - trial_start
        )})

    complete = len(runs) == len(seeds)
    row = {
        "method": "random", "status": "complete" if complete else "timeout",
        "aggregation": "mean_of_10_seeds", "seeds": seeds, "completed_runs": len(runs),
        "runs": runs, "chosen_ids": None, "runtime_s": perf_counter() - started,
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
    else:
        representative = replace(representative, status="timeout", stop_reason="time_budget_exceeded")
    return representative, row


def plan(city, scenario, budget_units, threshold_s, method="greedy", seed=42, *,
         max_candidates=32, time_budget_s=10.0) -> dict:
    """Compute a v2 flood PlanResult and equal-budget method comparisons.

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
    if _field(scenario, "hazard_type") != "flood" or _field(scenario, "kind") != "SCENARIO":
        raise ValueError("Only SCENARIO flood planning is supported")
    impacts = _field(scenario, "edge_impacts")
    if impacts is None:
        raise ValueError("Flood scenario is missing edge_impacts")
    graph = _field(city, "drive")
    if isinstance(graph, (str, PathLike)):
        graph = nx.read_graphml(graph, node_type=str, edge_key_type=str, force_multigraph=True)
    if not isinstance(graph, nx.MultiDiGraph):
        raise ValueError("City drive must be a directed MultiDiGraph or GraphML path")

    state = prepare_flood(city, graph, impacts, threshold_s)
    source_kinds = set(state.disrupted["source_kinds"])
    for reference in _field(scenario, "source_refs", ()):
        kind = _field(reference, "kind", reference if isinstance(reference, str) else None)
        if kind in _SOURCE_KINDS:
            source_kinds.add(kind)
    state.graph.graph["source_kinds"] = sorted(source_kinds)
    state.disrupted["source_kinds"] = sorted(source_kinds)

    # More represented direction/key edges first; stable IDs resolve equal ranks.
    ranked = sorted(state.candidate_costs, key=lambda item: (-len(state._original_edges[item]), item))
    candidates = sorted(ranked[:max_candidates])
    search = _FloodSearch(city, state, threshold_s, budget_units, candidates)
    if method == "exhaustive" and len(candidates) > 12:
        raise ValueError("Exhaustive search supports at most 12 shortlisted candidates")

    comparisons = []
    selections = {}
    method_start = perf_counter()
    selections["greedy"] = search.greedy(method_start + time_budget_s)
    comparisons.append(_comparison(search, "greedy", selections["greedy"], perf_counter() - method_start))

    selections["random"], random_row = _random_comparison(search, seed, time_budget_s)
    comparisons.append(random_row)

    method_start = perf_counter()
    order = sorted(search.costs, key=lambda candidate: (search.costs[candidate], candidate))
    selections["cheapest"] = search.ordered(order, method_start + time_budget_s)
    comparisons.append(_comparison(search, "cheapest", selections["cheapest"], perf_counter() - method_start))

    if len(candidates) <= 12:
        method_start = perf_counter()
        selections["exhaustive"] = search.exhaustive(method_start + time_budget_s)
        comparisons.append(_comparison(search, "exhaustive", selections["exhaustive"], perf_counter() - method_start))
    else:
        comparisons.append({"method": "exhaustive", "status": "skipped",
                            "stop_reason": "candidate_limit_exceeded", "runtime_s": 0.0})

    chosen = selections[method]
    after = search.full_metrics(chosen.chosen_ids)
    greedy = selections["greedy"]
    exact = selections.get("exhaustive")
    gap = "N/A"
    if exact and exact.status == greedy.status == "complete":
        optimum_gain = exact.accessible_pop - search.initial.accessible_pop
        if optimum_gain > 0:
            gap = (exact.accessible_pop - greedy.accessible_pop) / optimum_gain

    warnings = set(state.before["warnings"] + state.disrupted["warnings"] + after["warnings"])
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
        **_gain_metrics(state.disrupted, after["accessible_pop_est"] - search.initial.accessible_pop),
        "comparisons": comparisons, "greedy_gap": gap,
        "candidate_ids": candidates, "candidate_count": len(candidates),
        "total_candidate_count": len(ranked), "candidate_limit": max_candidates,
        "candidate_costs": {candidate: state.candidate_costs[candidate] for candidate in candidates},
        "shortlist_policy": "descending_original_directed_edge_count_then_id",
        "cache": {"scope": "shared_plan_comparisons", "hits": search.cache_hits, "evaluations": search.evaluations,
                  "cached_subsets": len(search.cache)},
        "time_budget_s_per_method": time_budget_s,
        "units": {"population": "people", "travel_time": "seconds", "cost": "scenario_units",
                  "coverage": "fraction", "coverage_gain_pp": "percentage_points",
                  "relative_gain_pct": "percent", "greedy_gap": "fraction"},
        "runtime_s": perf_counter() - started, "warnings": sorted(warnings),
    }
