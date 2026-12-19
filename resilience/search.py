"""Shared budget search (greedy with lookahead, random, cheapest, exhaustive) and method comparisons."""

import math
import random
from dataclasses import dataclass, replace
from fractions import Fraction
from itertools import combinations
from time import perf_counter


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
