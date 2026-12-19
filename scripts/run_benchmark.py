"""Run isolated, seeded SYNTHETIC flood optimizer benchmarks."""

import argparse
import csv
import hashlib
import math
import multiprocessing as mp
import platform
import random
import sys
from pathlib import Path
from time import perf_counter, process_time

import networkx as nx
import psutil

# The documented entry point is `python scripts/run_benchmark.py`.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from resilience.optimize import _FloodSearch, _random_comparison, prepare_flood


NOTE = "50k düğüm, 50k eşzamanlı kullanıcı kanıtı değildir."
DEFAULT_OUTPUT = Path("reports/member3/benchmark.csv")
SAMPLE_INTERVAL_S = 0.05
PROGRESS_INTERVAL_S = 0.20
FIELDS = [
    "kind", "scenario_kind", "seed", "node_count", "edge_count", "facility_count", "input_sha256",
    "method", "candidate_count", "configured_candidate_count", "candidate_ids", "budget_units", "threshold_s",
    "status", "timeout_kind", "reason", "runtime_s", "search_runtime_s", "search_cpu_time_s",
    "cpu_time_s", "cpu_percent_one_core", "cpu_measurement", "peak_rss_mib", "ram_measurement", "sample_interval_s",
    "iterations", "iteration_unit", "iteration_measurement", "objective_evaluations", "cache_hits",
    "selected_count", "selection_basis", "random_completed_runs", "gain_basis", "before_accessible_pop_est",
    "disrupted_accessible_pop_est", "gain_accessible_pop_est", "random_min_gain", "random_max_gain",
    "search_time_budget_s", "hard_timeout_s", "os", "cpu_model", "logical_cpus", "physical_cpus",
    "system_ram_mib", "python_version", "networkx_version", "psutil_version", "topology", "note",
]


def candidate_count(size):
    return min(size - 1, 6 if size <= 50 else 10 if size <= 500 else 16)


def generate_case(size, seed):
    """A bidirectional chain with sparse parallel keys and seeded synthetic demand."""
    if size < 2:
        raise ValueError("Benchmark requires at least two nodes")
    rng = random.Random(seed)
    digest = hashlib.sha256()
    graph = nx.MultiDiGraph(kind="SYNTHETIC")
    demand = []

    for index in range(size):
        node = str(index)
        lon, lat = -1.0 + (index % 250) * 0.001, 1.0 + (index // 250) * 0.001
        graph.add_node(node, x=lon, y=lat)
        pop = rng.randint(1, 100)
        demand.append({"cell_id": f"cell{index}", "pop_est": pop, "in_core": True,
                       "drive_node_id": node, "walk_node_id": node,
                       "snap_status": {"drive": "mapped", "walk": "mapped"}})
        digest.update(f"node:{node}:{lon}:{lat}:{pop}\n".encode())

    for index in range(size - 1):
        segment = f"s{index:06d}"
        u, v = str(index), str(index + 1)
        for source, target in ((u, v), (v, u)):
            seconds = rng.randint(20, 40)
            graph.add_edge(source, target, key="0", physical_segment_id=segment,
                           length_m=100, travel_time_s=seconds)
            digest.update(f"edge:{source}:{target}:0:{segment}:{seconds}\n".encode())
            if index % 11 == 0:
                graph.add_edge(source, target, key="1", physical_segment_id=segment,
                               length_m=100, travel_time_s=seconds + 15)
                digest.update(f"edge:{source}:{target}:1:{segment}:{seconds + 15}\n".encode())

    facility_nodes = list(range(50, size, 100)) or [size // 2]
    facilities = []
    for index in facility_nodes:
        facilities.append({"facility_id": f"H{index}", "type": "hospital", "drive_node_id": str(index),
                           "walk_node_id": str(index), "availability": "assumed", "capacity": None,
                           "cost_units": None, "source": "SYNTHETIC"})
        digest.update(f"facility:{index}\n".encode())

    selected_segments = rng.sample(range(size - 1), candidate_count(size))
    costs = {f"s{index:06d}": rng.randint(1, 3) for index in sorted(selected_segments)}
    impacts = []
    for u, v, key, data in graph.edges(keys=True, data=True):
        segment = data["physical_segment_id"]
        if segment in costs:
            impacts.append({"u": u, "v": v, "key": key, "physical_segment_id": segment,
                            "status": "closed", "multiplier": None, "reopen_cost_units": costs[segment],
                            "reason": "SYNTHETIC seeded segment closure"})
            digest.update(f"closed:{u}:{v}:{key}:{segment}:{costs[segment]}\n".encode())

    city_id = f"benchmark_{size}"
    city = {
        "city_id": city_id, "kind": "SYNTHETIC",
        "manifest": {"city_id": city_id, "schema_version": "2", "kind": "SYNTHETIC"},
        "drive": graph, "walk": graph, "demand": demand, "facilities": facilities,
    }
    return city, impacts, digest.hexdigest()


def _snapshot(process):
    try:
        cpu = process.cpu_times()
        memory = process.memory_info()
        peak = getattr(memory, "peak_wset", memory.rss)
        return {"cpu_time_s": cpu.user + cpu.system, "peak_rss_mib": peak / (1024 ** 2),
                "ram_measurement": "os_peak_working_set" if hasattr(memory, "peak_wset") else "sampled_rss_peak"}
    except psutil.Error:
        return {}


class _MeasuredSearch(_FloodSearch):
    """Report completed objective calls without changing search decisions."""

    def __init__(self, city, state, threshold, budget, candidates, connection):
        super().__init__(city, state, threshold, budget, candidates)
        self.connection = connection
        self.next_progress = perf_counter() + PROGRESS_INTERVAL_S

    def counts(self):
        return {"iterations": self.evaluations + self.cache_hits,
                "objective_evaluations": self.evaluations, "cache_hits": self.cache_hits}

    def evaluate(self, chosen_ids, deadline):
        try:
            return super().evaluate(chosen_ids, deadline)
        finally:
            now = perf_counter()
            if now >= self.next_progress:
                self.connection.send({"event": "progress", **self.counts()})
                self.next_progress = now + PROGRESS_INTERVAL_S


def _worker(connection, size, method, seed, budget, threshold, time_budget):
    """Each worker prepares the same case and measures only one search method."""
    search = None
    try:
        city, impacts, fingerprint = generate_case(size, seed)
        graph = city["drive"]
        state = prepare_flood(city, graph, impacts, threshold)
        candidates = sorted(state.candidate_costs)
        search = _MeasuredSearch(city, state, threshold, budget, candidates, connection)
        connection.send({"event": "prepared", "edge_count": graph.number_of_edges(),
                         "facility_count": len(city["facilities"]), "input_sha256": fingerprint,
                         "candidate_count": len(candidates), "candidate_ids": "|".join(candidates),
                         "before_accessible_pop_est": state.before["accessible_pop_est"],
                         "disrupted_accessible_pop_est": state.disrupted["accessible_pop_est"], **search.counts()})

        started = perf_counter()
        cpu_started = process_time()
        deadline = started + time_budget
        random_stats = {}
        if method == "greedy":
            selection = search.greedy(deadline)
        elif method == "cheapest":
            order = sorted(search.costs, key=lambda candidate: (search.costs[candidate], candidate))
            selection = search.ordered(order, deadline)
        elif method == "exhaustive":
            if len(candidates) > 12:
                raise ValueError("Exhaustive requires at most 12 candidates")
            selection = search.exhaustive(deadline)
        elif method == "random":
            selection, random_row = _random_comparison(search, seed, time_budget)
            random_stats = {"random_completed_runs": random_row["completed_runs"],
                            "gain_accessible_pop_est": random_row["gain_accessible_pop_est"],
                            "random_min_gain": random_row["min_gain_accessible_pop_est"],
                            "random_max_gain": random_row["max_gain_accessible_pop_est"],
                            "gain_basis": "mean_of_10_seeds", "selection_basis": "base_seed"}
        else:
            raise ValueError(f"Unknown benchmark method: {method}")

        metrics = {"event": "finished", "status": "ok" if selection.status == "complete" else "timeout",
                   "timeout_kind": "" if selection.status == "complete" else "cooperative",
                   "reason": selection.stop_reason or "", "search_runtime_s": perf_counter() - started,
                   "search_cpu_time_s": process_time() - cpu_started, "selected_count": len(selection.chosen_ids),
                   "selection_basis": "method_selection", "gain_basis": "method_selection",
                   "gain_accessible_pop_est": selection.accessible_pop - search.initial.accessible_pop,
                   "iteration_measurement": "final", **search.counts(), **random_stats,
                   **_snapshot(psutil.Process())}
        connection.send(metrics)
    except Exception as exc:
        connection.send({"event": "finished", "status": "failed", "reason": f"{type(exc).__name__}: {exc}",
                         **(search.counts() if search is not None else {}), **_snapshot(psutil.Process())})
    finally:
        connection.close()


def _hardware():
    return {"os": platform.platform(), "cpu_model": platform.processor() or platform.machine(),
            "logical_cpus": psutil.cpu_count(logical=True), "physical_cpus": psutil.cpu_count(logical=False),
            "system_ram_mib": psutil.virtual_memory().total / (1024 ** 2),
            "python_version": platform.python_version(), "networkx_version": nx.__version__,
            "psutil_version": psutil.__version__}


def _merge_resources(row, snapshot):
    for name in ("cpu_time_s", "peak_rss_mib"):
        value = snapshot.get(name)
        if value is not None and (row.get(name) is None or value >= row[name]):
            row[name] = value
            if name == "peak_rss_mib":
                row["ram_measurement"] = snapshot["ram_measurement"]


def run_case(size, method, seed, budget, threshold, time_budget, hard_timeout, hardware=None):
    """Measure one cold worker; a hard deadline includes graph generation and preparation."""
    row = {"kind": "SYNTHETIC", "scenario_kind": "SCENARIO", "seed": seed, "node_count": size,
           "method": method, "configured_candidate_count": candidate_count(size), "budget_units": budget,
           "threshold_s": threshold, "search_time_budget_s": time_budget, "hard_timeout_s": hard_timeout,
           "sample_interval_s": SAMPLE_INTERVAL_S, "iteration_unit": "completed_objective_calls_including_cache_hits",
           "topology": "bidirectional_chain_sparse_parallel_keys", "note": NOTE, **(hardware or _hardware())}
    context = mp.get_context("spawn")
    receiver, sender = context.Pipe(duplex=False)
    worker = context.Process(target=_worker, args=(sender, size, method, seed, budget, threshold, time_budget))
    started = perf_counter()
    deadline = started + hard_timeout
    finished = False
    eof = False
    process = None
    hard_expired = False

    def drain():
        nonlocal finished, eof
        while not eof:
            try:
                if not receiver.poll():
                    break
                message = receiver.recv()
            except (EOFError, OSError):
                eof = True
                break
            event = message.pop("event")
            _merge_resources(row, message)
            for key, value in message.items():
                if key not in {"cpu_time_s", "peak_rss_mib", "ram_measurement"}:
                    row[key] = value
            if event == "finished":
                finished = True
                row["iteration_measurement"] = "final" if "iterations" in row else "unavailable"
            elif event in {"prepared", "progress"}:
                row["iteration_measurement"] = "last_reported"

    try:
        worker.start()
        sender.close()
        try:
            process = psutil.Process(worker.pid)
        except psutil.Error:
            pass
        while True:
            drain()
            if process is not None:
                _merge_resources(row, _snapshot(process))
            if not worker.is_alive():
                break
            remaining = deadline - perf_counter()
            if remaining <= 0:
                hard_expired = True
                break
            worker.join(min(SAMPLE_INTERVAL_S, remaining))
    except (OSError, RuntimeError) as exc:
        row.update(status="failed", reason=f"{type(exc).__name__}: {exc}")
    finally:
        if worker.pid is not None:
            if worker.is_alive():
                worker.terminate()
                worker.join(1)
                if worker.is_alive():
                    worker.kill()
            worker.join(1)
            drain()
        receiver.close()
        sender.close()

    row["runtime_s"] = perf_counter() - started
    if hard_expired:
        row.update(status="timeout", timeout_kind="hard", reason="worker wall-clock limit exceeded")
    elif not finished and "status" not in row:
        row.update(status="failed", reason=f"Worker exited without result (exit code {worker.exitcode})")
    elif finished and worker.exitcode not in (None, 0) and row["status"] == "ok":
        row.update(status="failed", reason=f"Worker exit code {worker.exitcode}")
    if row.get("cpu_time_s") is not None:
        row["cpu_percent_one_core"] = 100 * row["cpu_time_s"] / row["runtime_s"]
        row["cpu_measurement"] = "worker_final_or_sampled_peak" if finished else "last_sample_before_exit"
    if not finished and row.get("ram_measurement") == "os_peak_working_set":
        row["ram_measurement"] = "last_observed_os_peak_working_set"
    if "iteration_measurement" not in row:
        row["iteration_measurement"] = "unavailable"
    return row


def run_benchmark(sizes, seed, budget, threshold, time_budget, hard_timeout, output):
    hardware = _hardware()
    output.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    print(NOTE, flush=True)
    with output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        stream.flush()
        for size in sizes:
            methods = ["greedy", "random", "cheapest"]
            if size <= 500 and candidate_count(size) <= 12:
                methods.append("exhaustive")
            for method in methods:
                row = run_case(size, method, seed, budget, threshold, time_budget, hard_timeout, hardware)
                writer.writerow(row)
                stream.flush()
                rows.append(row)
                print(f"{size:>6} | {method:<10} | {row['status']:<7} | {row['runtime_s']:.3f} s", flush=True)
    print(f"CSV: {output}", flush=True)
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description="SYNTHETIC flood optimizer benchmark")
    parser.add_argument("--sizes", nargs="+", type=int, default=[50, 500, 5000, 50000])
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--budget", type=float, default=5)
    parser.add_argument("--threshold-s", type=float, default=1800)
    parser.add_argument("--time-budget-s", type=float, default=8.0, help="Cooperative search limit per method")
    parser.add_argument("--timeout-s", type=float, default=30.0, help="Hard worker limit, including setup")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)
    if any(size < 2 for size in args.sizes):
        parser.error("--sizes values must be at least 2")
    for name in ("budget", "threshold_s", "time_budget_s", "timeout_s"):
        value = getattr(args, name)
        if not math.isfinite(value) or value < 0 or (name == "timeout_s" and not value):
            parser.error(f"--{name.replace('_', '-')} must be finite and nonnegative (hard timeout positive)")
    run_benchmark(args.sizes, args.seed, args.budget, args.threshold_s, args.time_budget_s, args.timeout_s, args.output)
    return 0


if __name__ == "__main__":
    mp.freeze_support()
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
