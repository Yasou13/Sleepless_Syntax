"""Flood scenario application and physical-segment restoration (contract v2)."""

from dataclasses import dataclass, field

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
