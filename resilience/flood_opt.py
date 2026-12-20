"""Network restoration (flood / earthquake): scenario state, impact shortlist, segment grouping, plan body."""

import math
from collections import defaultdict
from dataclasses import dataclass, field, replace
from os import PathLike
from time import perf_counter

import networkx as nx

from resilience.access import (
    _SOURCE_KINDS, _field, _nonnegative, _population_sum, _records, calculate_access, facility_utilization,
)
from resilience.search import _BudgetSearch, _comparison, _gain_metrics, _random_comparison, _run_searches, tie_key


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


def _apply_impacts(graph, edge_impacts, *, include_slow_candidates=False):
    if not graph.is_directed() or not graph.is_multigraph():
        raise ValueError("Flood impacts require a directed MultiDiGraph")

    disrupted = _scenario_copy(graph)
    seen_edges = set()
    segment_costs = {}
    closed_segments = set()
    slow_segments = set()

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
            slow_segments.add(segment_id)

    candidates = closed_segments | (slow_segments if include_slow_candidates else set())
    candidate_costs = {segment: segment_costs[segment] for segment in sorted(candidates)}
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


def prepare_flood(city, graph, edge_impacts, threshold_s, disabled_facility_ids=(), *,
                  include_slow_candidates=False) -> FloodState:
    """Build a restorable scenario and measure before/disrupted hospital access.

    A physical segment with at least one closed edge is a restoration candidate.
    Its snapshot includes every original direction and parallel key sharing its
    segment ID, including edges whose weights were slowed by the scenario.
    """
    before = calculate_access(city, graph, "hospital", threshold_s)
    disrupted_graph, costs = _apply_impacts(graph, edge_impacts,
                                            include_slow_candidates=include_slow_candidates)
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

    def __init__(self, city, state, threshold_s, budget_units, candidates, *,
                 shortlist_order=None, objective_mode="access"):
        self.city = city
        self.state = state
        self.threshold_s = threshold_s
        if objective_mode not in {"access", "capped_travel_time"}:
            raise ValueError(f"Unsupported flood objective: {objective_mode}")
        self.objective_mode = objective_mode
        self.node_pop = _core_node_population(state.before)
        self.sources = list(state.disrupted["active_facility_nodes"])
        initial_value = (state.disrupted["accessible_pop_est"] if objective_mode == "access"
                         else self.objective(frozenset()))
        super().__init__(budget_units, {candidate: state.candidate_costs[candidate] for candidate in candidates},
                         initial_value, shortlist_order=shortlist_order)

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

        if not chosen_ids and self.objective_mode == "access":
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
        if self.objective_mode == "access":
            return _population_sum(self.node_pop[node] for node in sorted(dist) if node in self.node_pop)
        # Lexicographic approximation: first maximize population within the
        # threshold, then prefer shorter routes. The coverage bonus exceeds
        # the largest possible aggregate in-threshold travel-time term.
        coverage_bonus = 2.0 * cutoff * (sum(self.node_pop.values()) + 1.0)
        return _population_sum(
            self.node_pop[node] * (coverage_bonus + cutoff - dist[node])
            for node in sorted(dist) if node in self.node_pop
        )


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
    group_of = dict(getattr(selection, "step_groups", ()) or ())
    for order, candidate in enumerate(selection.chosen_ids, start=1):
        value = search.evaluate(selection.chosen_ids[:order], math.inf)
        cost = float(search.costs[candidate])
        cumulative_cost += cost
        segment_ids = members.get(candidate, [candidate])
        step = {
            "order": order, "intervention_id": candidate,
            "label": _intervention_label(search.state._original_edges[candidate], candidate),
            "type": "road_segment_group" if len(segment_ids) > 1 else "road_segment",
            "segment_ids": segment_ids, "cost_units": cost,
            "gain_pop_est": value - previous, "cumulative_pop_est": value - search.initial.accessible_pop,
            "cumulative_cost": cumulative_cost,
            "geometry_ref": f"scenarios/{hazard_type}/{scenario_id}/hazard.geojson#{candidate}",
        }
        if candidate in group_of:
            step["step_group"] = group_of[candidate]
        steps.append(step)
        previous = value
    return steps


def _plan_network(city, scenario, city_id, scenario_id, budget_units, threshold_s, method, seed,
                  max_candidates, time_budget_s, started, shortlist, grouping, hazard_type, exclude_candidates=(),
                  *, include_comparisons=True, require_complete_greedy=False):
    """Restoration plan on the drive network (flood/earthquake); called by plan.plan()."""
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
        # shortest-path tree, then edge count, then name-neutral SHA-256 digest.
        ranked = sorted(state.candidate_costs, key=lambda item: (
            -reconnect.get(item, 0.0), -impact.get(item, 0.0), -len(state._original_edges[item]), tie_key(item)))
        policy = ("descending_lost_population_on_cheapest_reconnection_tree_then_original_shortest_path_tree"
                  "_then_edge_count_then_sha256_id")
    else:
        # More represented direction/key edges first; SHA-256 digest resolves equal ranks neutrally.
        ranked = sorted(state.candidate_costs, key=lambda item: (-len(state._original_edges[item]), tie_key(item)))
        policy = "descending_original_directed_edge_count_then_sha256_id"
    # E04: a rejected candidate (or a group containing a rejected segment) is never offered again.
    rejected = set(exclude_candidates)
    user_excluded = [item for item in ranked if item in rejected or rejected & set(members.get(item, ()))]
    ranked = [item for item in ranked if item not in user_excluded]
    shortlisted = ranked[:max_candidates]
    candidates = sorted(shortlisted, key=tie_key)
    search = _FloodSearch(city, state, threshold_s, budget_units, candidates, shortlist_order=shortlisted)
    search.require_complete_greedy = require_complete_greedy
    if method == "exhaustive" and len(candidates) > 12:
        raise ValueError("Exhaustive search supports at most 12 shortlisted candidates")

    if include_comparisons:
        selections, comparisons = _run_searches(search, seed, time_budget_s, _comparison, _random_comparison)
    else:
        method_start = perf_counter()
        greedy_only = search.greedy(method_start + time_budget_s)
        selections = {"greedy": greedy_only}
        comparisons = [_comparison(search, "greedy", greedy_only, perf_counter() - method_start)]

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
        "user_excluded_candidates": user_excluded,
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
