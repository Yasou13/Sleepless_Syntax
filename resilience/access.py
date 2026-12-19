"""Directed, uncapacitated service accessibility under the v2 city contract."""

import math
from collections import defaultdict
from collections.abc import Mapping
from numbers import Real

import networkx as nx


_SOURCE_KINDS = {"OBSERVED", "MODEL_ESTIMATE", "FORECAST", "SCENARIO", "SYNTHETIC"}


def _field(record, name, default=None):
    if isinstance(record, Mapping):
        return record.get(name, default)
    return getattr(record, name, default)


def _records(city, name):
    collection = _field(city, name)
    if collection is None:
        raise ValueError(f"City is missing {name}")
    if isinstance(collection, Mapping):
        if collection.get("type") != "FeatureCollection":
            raise ValueError(f"{name} must be records or a GeoJSON FeatureCollection")
        yield from (feature["properties"] for feature in collection["features"])
    else:
        yield from collection


def _nonnegative(value, name):
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{name} must be a finite nonnegative number")
    try:
        value = float(value)
    except OverflowError as exc:
        raise ValueError(f"{name} must be a finite nonnegative number") from exc
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"{name} must be a finite nonnegative number")
    return value


def _population_sum(values):
    try:
        return math.fsum(values)
    except OverflowError as exc:
        raise ValueError("Population sum exceeds the finite numeric range") from exc


def _node_id(record, node_field):
    node = _field(record, node_field)
    if node is not None and not isinstance(node, str):
        raise ValueError(f"{node_field} must be a string or null")
    return node


def _source_kinds(city, graph):
    manifest = _field(city, "manifest", {})
    kinds = [_field(city, "kind"), _field(manifest, "kind"), graph.graph.get("kind")]
    kinds.extend(graph.graph.get("source_kinds", ()))
    kinds.extend(
        _field(dataset, "kind")
        for dataset in _field(manifest, "datasets", [])
        if _field(dataset, "status") != "missing"
    )
    return sorted({kind for kind in kinds if kind in _SOURCE_KINDS})


def _facility_sources(city, graph, facility_type, node_field, warnings):
    sources = set()
    for facility in _records(city, "facilities"):
        if _field(facility, "type") != facility_type:
            continue
        availability = _field(facility, "availability")
        if availability not in {"observed", "assumed"}:
            warnings.add("Facilities with unknown availability are excluded.")
            continue
        node = _node_id(facility, node_field)
        if node is None or node not in graph:
            warnings.add("Facilities without a valid network node are excluded.")
            continue
        if availability == "assumed":
            warnings.add("Some facilities are treated as available by assumption.")
        sources.add(node)
    if not sources:
        warnings.add("No active mapped facilities for the selected service.")
    return sources


def _weighted_travel_times(reachable, accessible_pop):
    """Population-weighted mean and lower median for demand within threshold."""
    if not accessible_pop:
        return None, None
    mean = math.fsum(distance * (pop / accessible_pop) for distance, pop in reachable)
    cumulative = 0.0
    median = None
    for distance, pop in sorted(reachable):
        cumulative += pop
        if cumulative >= accessible_pop / 2:
            median = distance
            break
    return mean, median


def _travel_time_weight(graph):
    """Use the fastest parallel edge while preserving directed topology."""
    if graph.is_multigraph():
        return lambda u, v, data: min(float(edge["travel_time_s"]) for edge in data.values())
    return lambda u, v, data: float(data["travel_time_s"])


def calculate_access(city, graph, service_type, threshold_s) -> dict:
    """Return core-population access metrics and per-cell modeled travel times.

    The city exposes v2 demand/facility records (dicts, objects, or GeoJSON
    feature collections) and optional manifest metadata. Hospitals use drive
    snaps; existing cooling facilities use walk snaps. Observed/assumed
    availability is active; unknown availability and candidates are excluded.
    Coverage is a fraction, and an empty denominator produces null. An unmapped
    cell has unknown reachability; a mapped cell with no route is unreachable.
    Travel time statistics cover residents within the inclusive threshold.
    """
    if service_type == "hospital":
        facility_type, node_field = "hospital", "drive_node_id"
    elif service_type in {"cooling", "cooling_existing"}:
        facility_type, node_field = "cooling_existing", "walk_node_id"
    elif service_type in {"water", "water_point_existing"}:
        facility_type, node_field = "water_point_existing", "walk_node_id"
    elif service_type in {"greening", "greening_existing"}:
        facility_type, node_field = "greening_existing", "walk_node_id"
    else:
        raise ValueError(f"Unsupported service type: {service_type}")

    threshold_s = _nonnegative(threshold_s, "threshold_s")
    if not graph.is_directed():
        raise ValueError("Accessibility requires a directed graph")
    # Validate all edges, including parallel edges and disconnected components.
    for u, v, data in graph.edges(data=True):
        _nonnegative(data.get("travel_time_s"), f"travel_time_s on edge {u!r} -> {v!r}")

    warnings = set()
    sources = _facility_sources(city, graph, facility_type, node_field, warnings)
    distances = (
        nx.multi_source_dijkstra_path_length(
            graph.reverse(copy=False), sources, weight=_travel_time_weight(graph)
        )
        if sources
        else {}
    )

    cell_access = {}
    population_by_node = defaultdict(list)
    unmapped_population = []
    for cell in _records(city, "demand"):
        in_core = _field(cell, "in_core")
        if not isinstance(in_core, bool):
            raise ValueError("in_core must be a boolean")
        if not in_core:
            continue
        cell_id = _field(cell, "cell_id")
        if not isinstance(cell_id, str) or not cell_id or cell_id in cell_access:
            raise ValueError("Core cell_id values must be unique nonempty strings")
        pop = _nonnegative(_field(cell, "pop_est"), f"pop_est for cell {cell_id}")
        node = _node_id(cell, node_field)
        unmapped = node is None or node not in graph
        distance = None if unmapped else distances.get(node)
        if distance is not None and not math.isfinite(distance):
            raise ValueError(f"Non-finite modeled travel time for cell {cell_id}")
        is_accessible = distance is not None and distance <= threshold_s
        cell_access[cell_id] = {
            "node_id": node,
            "pop_est": pop,
            "travel_time_s": None if distance is None else float(distance),
            "unmapped": unmapped,
            "unreachable": None if unmapped else distance is None,
            "accessible": is_accessible,
        }
        if unmapped:
            unmapped_population.append(pop)
        else:
            population_by_node[node].append(pop)

    reachable = []
    inaccessible_population = []
    unreachable_population = []
    for node, populations in population_by_node.items():
        pop = _population_sum(populations)
        distance = distances.get(node)
        if distance is not None and distance <= threshold_s:
            reachable.append((float(distance), pop))
        else:
            inaccessible_population.append(pop)
            if distance is None:
                unreachable_population.append(pop)

    accessible_pop = _population_sum(pop for _, pop in reachable)
    inaccessible_pop = _population_sum(inaccessible_population)
    unmapped_pop = _population_sum(unmapped_population)
    mapped_pop = _population_sum((accessible_pop, inaccessible_pop))
    total_pop = _population_sum((mapped_pop, unmapped_pop))
    mean, median = _weighted_travel_times(reachable, accessible_pop)
    source_kinds = _source_kinds(city, graph)
    if not source_kinds:
        warnings.add("Input provenance is unknown.")

    return {
        "kind": "SCENARIO",
        "source_kinds": source_kinds,
        "service_type": service_type,
        "threshold_s": threshold_s,
        "total_pop": total_pop,
        "mapped_pop": mapped_pop,
        "accessible_pop_est": accessible_pop,
        "inaccessible_mapped_pop_est": inaccessible_pop,
        "unmapped_pop": unmapped_pop,
        "unreachable_mapped_pop_est": _population_sum(unreachable_population),
        "coverage_all_core": accessible_pop / total_pop if total_pop else None,
        "coverage_mapped_only": accessible_pop / mapped_pop if mapped_pop else None,
        "travel_time_reachable_s": mean,
        "median_travel_time_reachable_s": median,
        "weighted_coverage": None,
        "active_facility_nodes": sorted(sources),
        "cell_access": cell_access,
        "units": {"population": "people", "travel_time": "seconds", "coverage": "fraction"},
        "warnings": sorted(warnings),
    }


def facility_utilization(city, graph, service_type, threshold_s, cell_access) -> dict:
    """Uncapacitated load report: every accessible cell is assigned to its nearest
    active facility (reverse Dijkstra; ties -> lowest facility_id) and
    ``utilization_ratio = assigned_pop_est / capacity`` is reported where capacity is
    known. Facilities sharing a network node split that node's load evenly.
    This does not change the plan; it only shows where the uncapacitated plan
    would overload a facility."""
    import heapq

    facility_type, node_field = {
        "hospital": ("hospital", "drive_node_id"), "cooling": ("cooling_existing", "walk_node_id"),
        "water": ("water_point_existing", "walk_node_id"), "greening": ("greening_existing", "walk_node_id"),
    }[service_type]
    by_node = defaultdict(list)
    for facility in _records(city, "facilities"):
        node = _node_id(facility, node_field)
        if (_field(facility, "type") == facility_type and _field(facility, "availability") in {"observed", "assumed"}
                and node is not None and node in graph):
            by_node[node].append(facility)
    for node in by_node:
        by_node[node].sort(key=lambda f: _field(f, "facility_id"))

    best = {}
    heap = [(0.0, min(_field(f, "facility_id") for f in fs), node, node) for node, fs in by_node.items()]
    heapq.heapify(heap)
    while heap:
        dist, label, node, origin = heapq.heappop(heap)
        if node in best:
            continue
        best[node] = origin
        for pred, _, data in graph.in_edges(node, data=True):
            if pred not in best:
                nd = dist + float(data["travel_time_s"])
                if nd <= threshold_s:
                    heapq.heappush(heap, (nd, label, pred, origin))

    load = defaultdict(float)
    for cell in cell_access.values():
        if cell.get("accessible") and cell.get("node_id") in best:
            load[best[cell["node_id"]]] += float(cell["pop_est"])

    rows, overloaded = [], []
    for node, facilities in sorted(by_node.items(), key=lambda item: _field(item[1][0], "facility_id")):
        share = load.get(node, 0.0) / len(facilities)
        for facility in facilities:
            capacity = _field(facility, "capacity")
            ratio = share / capacity if capacity else None
            fid = _field(facility, "facility_id")
            rows.append({"facility_id": fid, "assigned_pop_est": share, "capacity": capacity,
                         "utilization_ratio": ratio, "overloaded": bool(ratio is not None and ratio > 1)})
            if ratio is not None and ratio > 1:
                overloaded.append(fid)
    known = sum(row["capacity"] is not None for row in rows)
    warnings = []
    if overloaded:
        warnings.append(f"{len(overloaded)} facility(ies) would serve more people than their capacity "
                        "(utilization_ratio > 1); the plan does not enforce capacity.")
    if rows and known < len(rows):
        warnings.append(f"Capacity unknown for {len(rows) - known} of {len(rows)} facilities; "
                        "only assigned population is reported for them.")
    return {"model": "nearest_facility_within_threshold_uncapacitated", "facilities": rows,
            "overloaded_ids": overloaded, "capacity_known_count": known, "warnings": warnings}
