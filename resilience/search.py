"""Shared budget search (greedy with extended pair lookahead + 1-swap, random, cheapest, exhaustive)."""

import hashlib
import math
import random
from dataclasses import dataclass, replace
from fractions import Fraction
from itertools import combinations
from time import perf_counter


def tie_key(candidate_id: str) -> str:
    """Name-neutral deterministic tie-break key (SHA-256 hex digest of candidate ID)."""
    return hashlib.sha256(str(candidate_id).encode("utf-8")).hexdigest()


class _SearchTimeout(Exception):
    pass


@dataclass(frozen=True)
class _Selection:
    """Selection score: population for flood, weighted priority units for heat."""

    chosen_ids: tuple[str, ...]
    accessible_pop: float
    status: str = "complete"
    stop_reason: str | None = None
    step_groups: tuple[tuple[str, str], ...] = ()


class _BudgetSearch:
    """Shared feasible costs, search methods, and subset objective cache."""

    lookahead = 1  # 2: compare best single vs best pair (gain/cost) from top-K shortlist
    pair_shortlist_k = 12
    pair_time_fraction = 0.35  # reserve at least 65% of time budget for single-step greedy when single gains exist
    enable_local_swap = True
    require_complete_greedy = False

    def __init__(self, budget_units, candidate_costs, initial_value, *,
                 shortlist_order=None, pair_shortlist_k: int | None = None):
        self.budget = Fraction(str(budget_units))
        ordered_ids = sorted(candidate_costs, key=tie_key)
        self.costs = {candidate: Fraction(str(candidate_costs[candidate])) for candidate in ordered_ids}
        if shortlist_order is not None:
            valid = [c for c in shortlist_order if c in self.costs]
            seen = set(valid)
            self.pair_order = tuple(valid + [c for c in ordered_ids if c not in seen])
        else:
            self.pair_order = tuple(ordered_ids)
        if pair_shortlist_k is not None:
            self.pair_shortlist_k = max(2, int(pair_shortlist_k))
        self.initial = _Selection((), initial_value)
        self.cache = {frozenset(): self.initial.accessible_pop}
        self.cache_hits = 0
        self.evaluations = 0
        self.pair_steps = 0
        self.swap_steps = 0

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
        pair_fallback = False
        start_t = perf_counter()
        total_budget = max(0.0, deadline - start_t)
        pair_deadline = (deadline if self.require_complete_greedy else
                         start_t + total_budget * self.pair_time_fraction)
        try:
            while True:
                self.check_time(deadline)
                remaining = self.budget - self.cost(selected.chosen_ids)
                feasible = [candidate for candidate in self.costs
                            if candidate not in selected.chosen_ids and self.costs[candidate] <= remaining]
                if not feasible:
                    stop = "pair_lookahead_time_budget_fallback" if pair_fallback else "no_affordable_candidates"
                    selected = replace(selected, stop_reason=stop)
                    break

                best_single = None
                best_single_ratio = Fraction(0)
                # Costs are in name-neutral SHA-256 order. Strict improvement keeps the first tie.
                for candidate in feasible:
                    chosen = selected.chosen_ids + (candidate,)
                    accessible = self.evaluate(chosen, deadline)
                    gain = self.marginal_gain(selected, candidate, accessible)
                    if gain <= 0:
                        continue
                    ratio = Fraction(str(gain)) / self.costs[candidate]
                    if ratio > best_single_ratio:
                        best_single = _Selection(chosen, accessible, step_groups=selected.step_groups)
                        best_single_ratio = ratio

                best_pair, best_pair_ratio = None, Fraction(0)
                if self.lookahead >= 2 and not pair_fallback and len(feasible) >= 2:
                    # When single-step already yields positive gain, cap pair lookahead to pair_deadline
                    # so single-step greedy always has ample time to spend the remaining budget.
                    step_pair_deadline = min(deadline, pair_deadline) if best_single is not None else deadline
                    try:
                        best_pair, best_pair_ratio = self._pair_step(selected, feasible, remaining, step_pair_deadline)
                    except _SearchTimeout:
                        if best_single is None or self.require_complete_greedy:
                            raise
                        pair_fallback = True

                if best_pair is not None and (best_single is None or best_pair_ratio > best_single_ratio):
                    self.pair_steps += 1
                    gid = f"pair_{self.pair_steps}"
                    added = best_pair.chosen_ids[len(selected.chosen_ids):]
                    groups = selected.step_groups + tuple((c, gid) for c in added)
                    selected = replace(best_pair, step_groups=groups)
                elif best_single is not None:
                    selected = best_single
                else:
                    stop = "pair_lookahead_time_budget_fallback" if pair_fallback else "no_positive_marginal_gain"
                    selected = replace(selected, stop_reason=stop)
                    break
        except _SearchTimeout:
            stop = "pair_lookahead_time_budget_fallback" if pair_fallback else "time_budget_exceeded"
            return replace(selected, status="timeout", stop_reason=stop)

        if self.enable_local_swap and selected.chosen_ids and not pair_fallback:
            selected = self._local_swap_improve(selected, deadline)
        return selected

    def _pair_step(self, selected, feasible, remaining, deadline):
        """Best positive gain/cost pair among top-K shortlisted feasible candidates."""
        feasible_set = set(feasible)
        pool = [c for c in self.pair_order if c in feasible_set][:self.pair_shortlist_k]
        best, best_ratio = None, Fraction(0)
        for a, b in combinations(pool, 2):
            pair_cost = self.costs[a] + self.costs[b]
            if pair_cost > remaining:
                continue
            pair = (a, b) if tie_key(a) <= tie_key(b) else (b, a)
            chosen = selected.chosen_ids + pair
            accessible = self.evaluate(chosen, deadline)
            gain = accessible - selected.accessible_pop
            if gain <= 0:
                continue
            ratio = Fraction(str(gain)) / pair_cost
            if ratio > best_ratio:
                best, best_ratio = _Selection(chosen, accessible), ratio
        return best, best_ratio

    def _local_swap_improve(self, selected, deadline, max_passes: int = 10):
        """Post-greedy 1-change local search (swap 1 chosen for 1 unchosen if gain strictly increases).

        No optimality guarantee. Respects time budget; on timeout returns best found so far.
        """
        current = selected
        try:
            for _ in range(max_passes):
                self.check_time(deadline)
                chosen_set = set(current.chosen_ids)
                unchosen = [c for c in self.pair_order if c not in chosen_set][:max(self.pair_shortlist_k, 16)]
                best_cand = None
                for idx, old in enumerate(current.chosen_ids):
                    base = current.chosen_ids[:idx] + current.chosen_ids[idx + 1:]
                    base_cost = self.cost(base)
                    for new in unchosen:
                        if base_cost + self.costs[new] > self.budget:
                            continue
                        trial = base[:idx] + (new,) + base[idx:]
                        acc = self.evaluate(trial, deadline)
                        if acc > current.accessible_pop and (best_cand is None or acc > best_cand.accessible_pop):
                            kept_groups = tuple((c, g) for c, g in current.step_groups if c in trial)
                            best_cand = _Selection(trial, acc, status=current.status,
                                                   stop_reason=current.stop_reason, step_groups=kept_groups)
                    if self.lookahead >= 2 and len(unchosen) >= 2:
                        pair_pool = unchosen[:self.pair_shortlist_k]
                        for a, b in combinations(pair_pool, 2):
                            if base_cost + self.costs[a] + self.costs[b] > self.budget:
                                continue
                            pair = (a, b) if tie_key(a) <= tie_key(b) else (b, a)
                            trial = base[:idx] + pair + base[idx:]
                            acc = self.evaluate(trial, deadline)
                            if acc > current.accessible_pop and (best_cand is None or acc > best_cand.accessible_pop):
                                gid = f"pair_swap_{self.swap_steps + 1}"
                                kept_groups = tuple((c, g) for c, g in current.step_groups if c in base) + (
                                    (pair[0], gid), (pair[1], gid))
                                best_cand = _Selection(trial, acc, status=current.status,
                                                       stop_reason=current.stop_reason, step_groups=kept_groups)
                if best_cand is None:
                    break
                self.swap_steps += 1
                current = best_cand
                # After a swap frees budget, greedily fill if any remaining candidate strictly improves access
                rem = self.budget - self.cost(current.chosen_ids)
                for extra in [c for c in self.costs if c not in current.chosen_ids and self.costs[c] <= rem]:
                    trial = current.chosen_ids + (extra,)
                    acc = self.evaluate(trial, deadline)
                    if acc > current.accessible_pop:
                        current = replace(current, chosen_ids=trial, accessible_pop=acc)
                        rem = self.budget - self.cost(current.chosen_ids)
        except _SearchTimeout:
            if self.require_complete_greedy:
                return replace(current, status="timeout", stop_reason="time_budget_exceeded")
        return current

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
        best_tie = ()
        try:
            for size in range(1, len(self.costs) + 1):
                for chosen in combinations(self.costs, size):
                    self.check_time(deadline)
                    cost = self.cost(chosen)
                    if cost > self.budget:
                        continue
                    accessible = self.evaluate(chosen, deadline)
                    tkey = tuple(tie_key(c) for c in chosen)
                    # Prefer lower cost, then name-neutral SHA-256 digest order, on equal coverage.
                    if (accessible > best.accessible_pop or
                            (accessible == best.accessible_pop and
                             (cost, tkey) < (best_cost, best_tie))):
                        best = _Selection(chosen, accessible)
                        best_cost = cost
                        best_tie = tkey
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
    order = sorted(search.costs, key=lambda candidate: (search.costs[candidate], tie_key(candidate)))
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
