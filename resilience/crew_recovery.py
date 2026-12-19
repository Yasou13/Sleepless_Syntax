"""Scenario-based multi-crew scheduling for post-flood road restoration.

Crew counts and work rates are explicit planning assumptions. This module is a
decision-support what-if model; it does not describe observed Valencia crews.
"""
from __future__ import annotations

import itertools
import math
import random
from collections import defaultdict
from time import perf_counter
from typing import Any

import networkx as nx

from resilience.access import _field, _population_sum
from resilience.flood_opt import (
    _FloodSearch, _impact_scores, _intervention_label,
    _shortest_path_tree, prepare_flood,
)


DEFAULT_HOURS_PER_KM = {
    "Possibly damaged": 1.0,
    "Damaged": 4.0,
    "Destroyed": 12.0,
    "documented_closure": 4.0,
}


def _delay_scores(state, threshold_s: float, candidate_of_segment: dict[str, str]) -> dict[str, float]:
    """Rank segments that carry population-weighted delay on current shortest paths."""
    sources = [node for node in state.disrupted["active_facility_nodes"] if node in state.graph]
    _, pred = _shortest_path_tree(state.graph, sources, threshold_s)
    score: dict[str, float] = defaultdict(float)
    before_cells, after_cells = state.before["cell_access"], state.disrupted["cell_access"]
    delay_by_node: dict[str, float] = defaultdict(float)
    for cell_id, before in before_cells.items():
        after = after_cells[cell_id]
        old_time, new_time = before.get("travel_time_s"), after.get("travel_time_s")
        if old_time is None or new_time is None or new_time <= old_time:
            continue
        delay_by_node[before["node_id"]] += float(before["pop_est"]) * (float(new_time) - float(old_time))
    for node, impact in delay_by_node.items():
        touched = set()
        current = node
        while current in pred:
            u, v, key = pred[current]
            group = candidate_of_segment.get(state.graph.edges[u, v, key].get("physical_segment_id"))
            if group is not None:
                touched.add(group)
            current = v
        for group in touched:
            score[group] += impact
    return dict(score)


def _effort_hours(state, members, scenario, hours_per_km, min_task_hours):
    damage_class = {row["physical_segment_id"]: row["damage_class"]
                    for row in (_field(scenario, "road_evidence", []) or [])}
    statuses = {}
    for impact in (_field(scenario, "edge_impacts", []) or []):
        statuses[str(_field(impact, "physical_segment_id"))] = str(_field(impact, "status"))
    effort = {}
    for group, segments in members.items():
        total = 0.0
        for segment in segments:
            edges = [edge for edge in state._original_edges[group]
                     if str(edge[3].get("physical_segment_id")) == segment]
            length_m = max((float(edge[3].get("length_m", 0.0)) for edge in edges), default=0.0)
            kind = damage_class.get(segment, "documented_closure")
            rate = float(hours_per_km.get(kind, hours_per_km["documented_closure"]))
            total += max(float(min_task_hours), length_m / 1000.0 * rate)
        effort[group] = total
    return dict(sorted(effort.items())), damage_class, statuses


def _schedule_for_order(order, durations, crew_count):
    ready = [0.0] * crew_count
    assignments = []
    for task in order:
        crew = min(range(crew_count), key=lambda i: (ready[i], i))
        start = ready[crew]
        finish = start + durations[task]
        assignments.append((task, crew + 1, start, finish))
        ready[crew] = finish
    return assignments, max(ready, default=0.0)


def _schedule_loss(assignments, access_for_subset, baseline_access, disrupted_access):
    completed: set[str] = set()
    events = sorted((finish, task) for task, _crew, _start, finish in assignments)
    now = 0.0
    current_access = disrupted_access
    person_hours = 0.0
    timeline = []
    for finish, task in events:
        person_hours += max(0.0, baseline_access - current_access) * (finish - now)
        completed.add(task)
        current_access = access_for_subset(frozenset(completed))
        timeline.append({"time_h": finish, "completed_task_ids": sorted(completed),
                         "accessible_pop_est": current_access,
                         "unserved_pop_est": max(0.0, baseline_access - current_access)})
        now = finish
    return person_hours, timeline


def _choose_schedule(task_ids, durations, crew_count, access_for_subset,
                     baseline_access, disrupted_access, *, max_exact_tasks=7,
                     max_subset_evaluations=96):
    priority_order = list(task_ids)
    baseline_assignments, _ = _schedule_for_order(priority_order, durations, crew_count)
    baseline_loss, _ = _schedule_loss(baseline_assignments, access_for_subset,
                                      baseline_access, disrupted_access)
    orders = [priority_order]
    if len(task_ids) <= max_exact_tasks:
        orders.extend(itertools.permutations(task_ids))
        search_kind = "all_priority_orders_with_earliest_available_crew"
    else:
        orders.extend([sorted(task_ids, key=lambda x: (-durations[x], x)),
                       sorted(task_ids, key=lambda x: (durations[x], x))])
        for index in range(len(task_ids) - 1):
            swapped = list(priority_order)
            swapped[index], swapped[index + 1] = swapped[index + 1], swapped[index]
            orders.append(swapped)
        rng = random.Random(42)
        for _ in range(40):
            order = list(task_ids)
            rng.shuffle(order)
            orders.append(order)
        search_kind = "priority_lists_plus_local_swaps_and_40_seeded_orders"

    best = None
    evaluated = 0
    seen_orders = set()
    used_subset_keys = set(getattr(access_for_subset, "cache", {frozenset(): None}))
    for order in orders:
        order_key = tuple(order)
        if order_key in seen_orders:
            continue
        seen_orders.add(order_key)
        assignments, makespan = _schedule_for_order(order, durations, crew_count)
        event_sets = []
        completed = set()
        for _finish, task in sorted((finish, task) for task, _crew, _start, finish in assignments):
            completed.add(task)
            event_sets.append(frozenset(completed))
        next_keys = set(event_sets)
        added = next_keys - used_subset_keys
        if len(used_subset_keys) + len(added) > max_subset_evaluations and best is not None:
            continue
        loss, timeline = _schedule_loss(assignments, access_for_subset,
                                        baseline_access, disrupted_access)
        used_subset_keys.update(next_keys)
        evaluated += 1
        key = (loss, makespan, tuple(order))
        if best is None or key < best[0]:
            best = (key, assignments, timeline)

    if best is None:
        return {"status": "complete", "method": search_kind, "evaluated_orders": 0,
                "person_hours_without_30min_access_est": 0.0, "priority_baseline_person_hours_est": 0.0,
                "person_hours_reduced_vs_priority_est": 0.0, "makespan_h": 0.0, "assignments": [], "timeline": []}
    return {
        "status": "complete", "method": search_kind, "evaluated_orders": evaluated,
        "person_hours_without_30min_access_est": best[0][0],
        "priority_baseline_person_hours_est": baseline_loss,
        "person_hours_reduced_vs_priority_est": baseline_loss - best[0][0],
        "makespan_h": best[0][1],
        "assignments": [{"task_id": task, "crew": crew, "start_h": start, "finish_h": finish}
                        for task, crew, start, finish in best[1]],
        "timeline": best[2],
    }


def _class_constrained_schedule(task_ids, durations, task_class, crew_ids,
                               access_for_subset, baseline_access, disrupted_access):
    assignments = []
    roles = {"Damaged": "onarım", "Possibly damaged": "saha kontrolü / geçiş doğrulaması"}
    makespan = 0.0
    for damage_grade in ("Damaged", "Possibly damaged"):
        jobs = [task for task in task_ids if task_class.get(task) == damage_grade]
        pool = crew_ids.get(damage_grade, [])
        if jobs and not pool:
            raise ValueError(f"No crew allocated for {damage_grade}")
        local, pool_finish = _schedule_for_order(jobs, durations, len(pool))
        makespan = max(makespan, pool_finish)
        for task, local_crew, start, finish in local:
            crew = pool[local_crew - 1]
            assignments.append({"task_id": task, "crew": crew, "crew_role": roles[damage_grade],
                                "start_h": start, "finish_h": finish})
    loss, timeline = _schedule_loss(
        [(row["task_id"], row["crew"], row["start_h"], row["finish_h"]) for row in assignments],
        access_for_subset, baseline_access, disrupted_access)
    return {"assignments": assignments, "timeline": timeline, "makespan_h": makespan,
            "person_hours_without_30min_access_est": loss,
            "priority_baseline_person_hours_est": loss,
            "person_hours_reduced_vs_priority_est": 0.0}


def optimize_crew_recovery(city, scenario, *, crew_count: int, shift_hours: float,
                           threshold_s: float, hours_per_km: dict[str, float] | None = None,
                           crew_allocation: dict[str, int] | None = None,
                           min_task_hours: float = 0.5, max_candidates: int = 32,
                           time_budget_s: float = 30.0, seed: int = 42) -> dict[str, Any]:
    """Select road jobs and schedule representative crews for one flood scenario.

    Road work times and the 2+1 crew allocation are scenario assumptions.
    Damaged segments go to two repair crews; Possibly damaged segments go to
    one verification crew; Destroyed segments remain closed and are excluded
    from this shift. Team travel to work sites is not included.
    """
    if isinstance(crew_count, bool) or not isinstance(crew_count, int) or crew_count < 1:
        raise ValueError("crew_count must be a positive integer")
    if not math.isfinite(shift_hours) or shift_hours <= 0:
        raise ValueError("shift_hours must be finite and positive")
    if not math.isfinite(threshold_s) or threshold_s <= 0:
        raise ValueError("threshold_s must be finite and positive")
    allocation = dict(crew_allocation or {"Damaged": 2, "Possibly damaged": 1})
    if set(allocation) != {"Damaged", "Possibly damaged"} or any(
            isinstance(value, bool) or not isinstance(value, int) or value < 0
            for value in allocation.values()) or sum(allocation.values()) != crew_count:
        raise ValueError("crew_allocation must split all crews between Damaged and Possibly damaged")
    crew_ids = {}
    next_crew = 1
    for grade in ("Damaged", "Possibly damaged"):
        crew_ids[grade] = list(range(next_crew, next_crew + allocation[grade]))
        next_crew += allocation[grade]
    rates = dict(DEFAULT_HOURS_PER_KM if hours_per_km is None else hours_per_km)
    if any(not math.isfinite(float(value)) or float(value) <= 0 for value in rates.values()):
        raise ValueError("hours_per_km values must be finite and positive")
    if "documented_closure" not in rates:
        raise ValueError("hours_per_km requires a documented_closure fallback")

    graph = _field(city, "drive")
    impacts = _field(scenario, "edge_impacts") or []
    state = prepare_flood(city, graph, impacts, threshold_s,
                          _field(scenario, "disabled_facility_ids") or (), include_slow_candidates=True)
    if not state.candidate_costs:
        return {"kind": "MODEL_ESTIMATE", "status": "no_repair_candidates", "source_kinds": ["SCENARIO"],
                "crew_count": crew_count, "shift_hours": shift_hours, "assignments": []}

    # Schedule one physical segment per work package so long same-name roads
    # do not become indivisible jobs that cannot fit any crew shift. The
    # underlying directed MultiDiGraph records remain a single intervention.
    members = {segment: [segment] for segment in sorted(state.candidate_costs)}
    candidate_of_segment = {segment: group for group, segments in members.items() for segment in segments}
    impact_scores, reconnect_scores = _impact_scores(graph, state, threshold_s, candidate_of_segment)
    delay_scores = _delay_scores(state, threshold_s, candidate_of_segment)
    original_length_costs = dict(state.candidate_costs)
    effort, damage_class, statuses = _effort_hours(state, members, scenario, rates, min_task_hours)

    task_class = {task: damage_class.get(task, "documented_closure") for task in effort}
    destroyed_held_closed_count = sum(value == "Destroyed" for value in damage_class.values())
    eligible = [task for task in effort if task_class[task] in {"Damaged", "Possibly damaged"}]
    rank_key = lambda task: (-(delay_scores.get(task, 0.0)
                               + threshold_s * (reconnect_scores.get(task, 0.0) + impact_scores.get(task, 0.0))),
                             effort[task], task)
    candidates_by_class = {
        grade: sorted((task for task in eligible if task_class[task] == grade), key=rank_key)
        for grade in ("Damaged", "Possibly damaged")
    }
    total_allocated_crews = max(1, sum(allocation.values()))
    candidates = []
    for grade in ("Damaged", "Possibly damaged"):
        quota = round(max_candidates * allocation[grade] / total_allocated_crews)
        if allocation[grade] > 0:
            quota = max(1, quota)
        candidates.extend(candidates_by_class[grade][:quota])
    candidates = list(dict.fromkeys(candidates))
    ranked = sorted(eligible, key=rank_key)
    if not candidates:
        return {"kind": "MODEL_ESTIMATE", "status": "no_eligible_crew_tasks",
                "source_kinds": ["OBSERVED", "SCENARIO", "MODEL_ESTIMATE"],
                "crew_count": crew_count, "shift_hours": shift_hours,
                "destroyed_held_closed_count": destroyed_held_closed_count,
                "assignments": [], "selected_steps": [], "warnings": []}
    rank_policy = "population_weighted_delay_and_lost_access_with_class_stratified_shortlist"
    state.candidate_costs = effort
    budget_hours = crew_count * shift_hours
    search_by_class = {
        grade: _FloodSearch(city, state, threshold_s, shift_hours * allocation[grade],
                            [task for task in candidates if task_class[task] == grade],
                            objective_mode="capped_travel_time")
        for grade in ("Damaged", "Possibly damaged") if allocation[grade] > 0
    }
    started = perf_counter()
    deadline = started + time_budget_s
    selections = {grade: planner.greedy(deadline) for grade, planner in search_by_class.items()}
    selection_status = "timeout" if any(result.status == "timeout" for result in selections.values()) else "complete"
    selected = tuple(task for grade in ("Damaged", "Possibly damaged")
                     for task in selections.get(grade, ()).chosen_ids)
    search = _FloodSearch(city, state, threshold_s, budget_hours, candidates,
                          objective_mode="capped_travel_time")

    # A second score object returns the familiar population-within-threshold KPI
    # for the schedule timeline, while selection uses capped travel-time utility.
    access_search = _FloodSearch(city, state, threshold_s, budget_hours, candidates,
                                 objective_mode="access")
    access_cache = {frozenset(): state.disrupted["accessible_pop_est"]}

    def access_for_subset(subset):
        if subset not in access_cache:
            access_cache[subset] = access_search.objective(subset)
        return access_cache[subset]

    access_for_subset.cache = access_cache

    # Keep separate pools: two crews repair Damaged segments, while the
    # Possibly damaged crew verifies passability and clears eligible segments.
    shift_pruned = []
    for grade in ("Damaged", "Possibly damaged"):
        while True:
            pool_jobs = [task for task in selected if task_class[task] == grade]
            _, pool_finish = _schedule_for_order(pool_jobs, effort, allocation[grade]) if pool_jobs else ([], 0.0)
            if pool_finish <= shift_hours + 1e-9:
                break
            current = frozenset(selected)
            marginal = {
            task: max(0.0, search_by_class[grade].objective(current)
                     - search_by_class[grade].objective(current - {task}))
                / max(effort[task], 1e-9)
                for task in pool_jobs
            }
            removed = min(pool_jobs, key=lambda task: (marginal[task], task))
            selected = tuple(task for task in selected if task != removed)
            shift_pruned.append(removed)

    durations = {task: effort[task] for task in selected}
    class_schedule = _class_constrained_schedule(
        selected, durations, task_class, crew_ids, access_for_subset,
        state.before["accessible_pop_est"], state.disrupted["accessible_pop_est"])
    schedule = {**class_schedule, "method": "damage_class_pools_in_selected_priority_order", "evaluated_orders": 1}
    after_metrics = search.full_metrics(selected)
    after_route_person_minutes = 0.0
    for cell_id, disrupted_cell in state.disrupted["cell_access"].items():
        repaired_cell = after_metrics["cell_access"][cell_id]
        old_time, new_time = disrupted_cell.get("travel_time_s"), repaired_cell.get("travel_time_s")
        if old_time is not None and new_time is not None:
            after_route_person_minutes += float(disrupted_cell["pop_est"]) * (float(old_time) - float(new_time)) / 60.0
    initial_utility = search.objective(frozenset())
    final_utility = search.objective(frozenset(selected))
    selected_steps = []
    for task in selected:
        segments = members.get(task, [task])
        classes = sorted({damage_class.get(segment, "documented_closure") for segment in segments})
        selected_steps.append({
            "intervention_id": task,
            "label": _intervention_label(state._original_edges[task], task),
            "crew_role": ("onarım" if task_class[task] == "Damaged"
                          else "saha kontrolü / geçiş doğrulaması"),
            "segment_ids": segments,
            "status_before_repair": sorted({statuses.get(segment, "unknown") for segment in segments}),
            "damage_classes": classes,
            "effort_crew_hours": effort[task],
            "length_proxy_units": original_length_costs.get(task, 0.0),
            "delay_priority_person_seconds": delay_scores.get(task, 0.0),
        })

    kinds = set(state.disrupted.get("source_kinds", []))
    kinds.update({"SCENARIO", "OBSERVED", "MODEL_ESTIMATE"})
    return {
        "kind": "MODEL_ESTIMATE", "source_kinds": sorted(kinds), "status": selection_status,
        "scenario_id": _field(scenario, "scenario_id"),
        "objective": "maximize population-weighted hospital-access margin within the configured time threshold",
        "service_utility_gain_population_seconds": final_utility - initial_utility,
        "budget_crew_hours": budget_hours, "spent_crew_hours": float(search.cost(selected)),
        "crew_count": crew_count, "shift_hours": shift_hours,
        "crew_allocation": allocation,
        "destroyed_held_closed_count": destroyed_held_closed_count,
        "destroyed_policy": "Scenario assumption: Destroyed segments stay closed and are not repair candidates in this shift.",
        "possibly_damaged_policy": "One assigned crew verifies passability; the class indicates lower interpretation confidence, not confirmed road damage.",
        "threshold_min": threshold_s / 60.0,
        "effort_assumptions": {"kind": "SCENARIO", "hours_per_km_by_cems_grade": rates,
                               "minimum_hours_per_physical_segment": min_task_hours,
                               "note": "These are planning assumptions, not observed Valencia repair durations.",
                               "crew_allocation": allocation,
                               "destroyed_remains_closed": True,
                               "possibly_damaged_crew_task": "inspection and passability verification"},
        "candidate_count_total": len(ranked), "candidate_count_shortlisted": len(candidates),
        "shortlist_policy": rank_policy, "work_package_count": len(selected),
        "before_accessible_pop_est": state.before["accessible_pop_est"],
        "disrupted_accessible_pop_est": state.disrupted["accessible_pop_est"],
        "after_accessible_pop_est": after_metrics["accessible_pop_est"],
        "reconnected_population_est": max(0.0, after_metrics["accessible_pop_est"]
                                           - state.disrupted["accessible_pop_est"]),
        "reduced_travel_time_person_minutes_est": after_route_person_minutes,
        "schedule_search": schedule["method"], "schedule_evaluated_orders": schedule["evaluated_orders"],
        "shift_feasible": schedule["makespan_h"] <= shift_hours + 1e-9,
        "jobs_pruned_to_fit_shift": shift_pruned,
        "makespan_h": schedule["makespan_h"],
        "person_hours_without_30min_access_est": schedule["person_hours_without_30min_access_est"],
        "priority_baseline_person_hours_est": schedule["priority_baseline_person_hours_est"],
        "person_hours_reduced_vs_priority_est": schedule["person_hours_reduced_vs_priority_est"],
        "assignments": [{**row, "label": next((task["label"] for task in selected_steps
                                                   if task["intervention_id"] == row["task_id"]), row["task_id"])}
                        for row in schedule["assignments"]],
        "timeline": schedule["timeline"], "selected_steps": selected_steps,
        "team_travel_included": False,
        "warnings": ["Crew hours and work rates are scenario assumptions.",
                     "Travel time from a depot to work sites is not included.",
                     "Destroyed segments remain closed by scenario policy; imagery damage grade alone does not confirm road passability.",
                     "Possibly damaged is a lower-confidence interpretation class; assigned work represents inspection and verification.",
                     "Road work selection uses a damage-class-stratified heuristic shortlist; no global optimality claim."],
    }
