"""Parametric earthquake "what if" scenarios -> road network damage (flood
format, ``hazard_type: "earthquake"``) -> robust restoration order.

Earthquakes are NOT predicted. A scenario is a user-defined magnitude, epicentre
and depth (``earthquake_scenarios.yaml``); catalogues (AFAD, USGS ComCat) and
hazard maps (ESHM20) are only references for choosing it.

Ground motion uses a simple attenuation form
    ln PGA[g] = a + b*M - c*ln(R_hyp_km + d) + eps,  eps ~ N(0, sigma)
with ILLUSTRATIVE coefficients (not a calibrated published GMPE; chosen so that
M6.5 at 10 km ~ 0.3 g and at 30 km ~ 0.1 g). Damage uses HAZUS-type lognormal
fragility curves with ASSUMED medians/betas. Replace both with a published GMPE
or a ShakeMap scenario product and calibrated fragilities for real use.
"""
from __future__ import annotations

import math
import random
from pathlib import Path
from statistics import NormalDist, fmean
from time import perf_counter
from types import SimpleNamespace
from typing import Any

import yaml

from resilience.access import _field, _population_sum, calculate_access
from resilience.optimize import (
    _BudgetSearch, _FloodSearch, _carried, _comparison, _flood_steps, _random_comparison, _run_searches,
    _shortest_path_tree, prepare_flood,
)
from resilience.search import tie_key
from resilience.schema import SCHEMA_VERSION

GMPE = {"a": -4.842, "b": 1.1, "c": 1.297, "d": 5.0, "sigma": 0.6,
        "status": "ILLUSTRATIVE (kalibre değil)"}
# P(state >= ds | PGA) = Phi(ln(PGA / median) / beta). Assumed values (HAZUS-type form).
FRAGILITY = {
    "bridge": {"slow": (0.25, 0.6), "closed": (0.45, 0.6)},
    "road": {"slow": (0.60, 0.7), "closed": (1.20, 0.7)},
}
# Optional debris blockage of narrow streets (building collapse into the road); ASSUMED median/beta.
DEBRIS = {"highways": ("residential", "living_street", "service", "unclassified"), "closed": (0.50, 0.6)}
SHAKEMAP_SIGMA = 0.3  # residual scatter around a ShakeMap/scenario PGA field (ln units), assumed
_NORMAL = NormalDist()


def load_scenarios(path: str | Path) -> list[dict[str, Any]]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    out = []
    for i, s in enumerate(data.get("scenarios") or []):
        try:
            sc = {"id": str(s["id"]), "magnitude": float(s["magnitude"]), "lon": float(s["lon"]),
                  "lat": float(s["lat"]), "depth_km": float(s.get("depth_km", 10.0)),
                  "source": str(s.get("source") or s.get("gerekce") or "unknown")}
            for opt in ("label", "variant", "basis_card", "use_building_exposure", "debris"):
                if s.get(opt) is not None:
                    sc[opt] = s[opt]
            if s.get("disabled_facility_ids"):
                sc["disabled_facility_ids"] = [str(x) for x in s["disabled_facility_ids"]]
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"earthquake_scenarios[{i}]: invalid ({exc})") from None
        if not 3.0 <= sc["magnitude"] <= 9.5 or sc["depth_km"] < 0:
            raise ValueError(f"earthquake_scenarios[{i}]: magnitude/depth out of range")
        out.append(sc)
    return out


def _haversine_km(lon1, lat1, lon2, lat2) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))


def median_pga_g(magnitude: float, epicentral_km: float, depth_km: float) -> float:
    r = math.hypot(epicentral_km, depth_km)
    return math.exp(GMPE["a"] + GMPE["b"] * magnitude - GMPE["c"] * math.log(r + GMPE["d"]))


def damage_probabilities(pga_g: float, segment_class: str) -> dict[str, float]:
    curves = FRAGILITY[segment_class]
    p = {state: _NORMAL.cdf(math.log(max(pga_g, 1e-6) / median) / beta)
         for state, (median, beta) in curves.items()}
    return {"closed": p["closed"], "slow": max(0.0, p["slow"] - p["closed"])}


def load_shakemap(path: str | Path) -> dict[str, Any]:
    """ShakeMap-like PGA field (GeoJSON). Supports Polygon/MultiPolygon contours,
    USGS MultiLineString/LineString closed contour rings (e.g. cont_pga.json),
    or Point grids with ``pga_g`` (g) or ``pga_pctg`` / ``value`` (%g)."""
    from shapely.geometry import Polygon, shape
    from shapely.ops import polygonize

    from resilience.schema import read_json
    polys, points = [], []
    for i, f in enumerate(read_json(path).get("features", [])):
        p = f.get("properties") or {}
        if p.get("pga_g") is not None:
            pga = float(p["pga_g"])
        elif p.get("pga_pctg", p.get("value")) is not None:
            pga = float(p.get("pga_pctg", p.get("value"))) / 100
        else:
            raise ValueError(f"shakemap feature {i}: pga_g, pga_pctg or value required")
        geom = shape(f["geometry"])
        if geom.geom_type == "Point":
            points.append((geom, pga))
        elif geom.geom_type in ("Polygon", "MultiPolygon"):
            polys.append((geom, pga))
        elif geom.geom_type in ("LineString", "MultiLineString"):
            built = list(polygonize(geom))
            if not built:
                lines = [geom] if geom.geom_type == "LineString" else list(geom.geoms)
                for ls in lines:
                    if len(ls.coords) >= 4 and ls.coords[0] == ls.coords[-1]:
                        built.append(Polygon(ls.coords))
            for poly in built:
                if not poly.is_empty:
                    polys.append((poly, pga))
        else:
            polys.append((geom, pga))
    if not polys and not points:
        raise ValueError("shakemap has no features")
    return {"polygons": polys, "points": points, "source": Path(path).name}


def shakemap_pga(shakemap: dict[str, Any], lon: float, lat: float) -> float:
    """Highest contour containing the point, else nearest grid point, else 0 (outside the field)."""
    from shapely.geometry import Point
    pt = Point(lon, lat)
    inside = [pga for geom, pga in shakemap["polygons"] if geom.covers(pt)]
    if inside:
        return max(inside)
    if shakemap["points"]:
        return min(shakemap["points"], key=lambda gp: gp[0].distance(pt))[1]
    return 0.0


def load_building_exposure(path: str | Path) -> dict[str, Any]:
    """Load neighborhood/district building-stock exposure polygons (GeoJSON).

    Each polygon carries aggregate floor-height shares (e.g. ``share_5plus_kat``),
    building-age shares (``share_pre1980``), scenario damage ratio
    (``severe_damage_ratio``) and composite ``debris_risk_index`` (0..1).
    Neighborhood distributions are NEVER assigned to individual buildings; they
    weight narrow-street debris closure probability at the corridor level.
    """
    from shapely.geometry import shape
    from shapely.strtree import STRtree

    from resilience.schema import read_json
    doc = read_json(path)
    geoms, props = [], []
    for f in doc.get("features", []):
        geom = shape(f["geometry"])
        if geom.is_empty:
            continue
        p = dict(f.get("properties") or {})
        if p.get("debris_risk_index") is None:
            sh5 = float(p.get("share_5plus_kat") or 0.0)
            pre = float(p.get("share_pre1980") or 0.0)
            sev = float(p.get("severe_damage_ratio") or 0.0)
            p["debris_risk_index"] = min(1.0, round(0.40 * sh5 + 0.30 * pre + 0.30 * min(1.0, sev * 5.0), 4))
        geoms.append(geom)
        props.append(p)
    if not geoms:
        raise ValueError("building_exposure has no valid polygon features")
    return {
        "geoms": geoms,
        "props": props,
        "tree": STRtree(geoms),
        "source": Path(path).name,
        "formula": doc.get("formula") or "0.40*share_5plus_kat + 0.30*share_pre1980 + 0.30*min(1, 5*severe_damage_ratio)",
        "note": doc.get("note") or "Mahalle düzeyi bina katı/yaşı kırılganlık ağırlığı (SCENARIO, kalibre değil; tekil binaya atanmaz).",
    }


def exposure_for_point(exposure: dict[str, Any], lon: float, lat: float) -> dict[str, Any] | None:
    """Return neighborhood exposure properties covering (lon, lat), or None."""
    from shapely.geometry import Point
    pt = Point(lon, lat)
    for idx in exposure["tree"].query(pt):
        if exposure["geoms"][idx].covers(pt):
            return exposure["props"][idx]
    return None


def _segments(graph):
    """physical_segment_id -> (midpoint lon/lat, class, edges)."""
    segs: dict[str, dict[str, Any]] = {}
    for u, v, k, d in graph.edges(keys=True, data=True):
        seg = segs.setdefault(d["physical_segment_id"], {"edges": [], "bridge": False, "pts": []})
        seg["edges"].append((u, v, k))
        seg["bridge"] |= str(d.get("bridge", "")).lower() not in ("", "no", "none", "nan", "false") or \
            str(d.get("tunnel", "")).lower() not in ("", "no", "none", "nan", "false")
        seg["pts"] += [(graph.nodes[u]["x"], graph.nodes[u]["y"]), (graph.nodes[v]["x"], graph.nodes[v]["y"])]
    for seg in segs.values():
        xs, ys = zip(*seg.pop("pts"))
        seg["lon"], seg["lat"] = fmean(xs), fmean(ys)
        seg["cls"] = "bridge" if seg["bridge"] else "road"
    for u, v, k, d in graph.edges(keys=True, data=True):
        segs[d["physical_segment_id"]].setdefault("highway", str(d.get("highway", "")))
    return segs


def simulate(city, eq: dict[str, Any], *, realizations: int = 30, seed: int = 42, network: str = "drive",
             include_roads: bool = True, bridge_cost: float = 5.0, road_cost: float = 1.0,
             slow_multiplier: float = 2.0, shakemap: dict[str, Any] | None = None, corr_km: float = 0.0,
             debris: bool = False, building_exposure: dict[str, Any] | None = None) -> dict[str, Any]:
    """Seeded Monte Carlo: per realization a flood-format scenario with
    ``hazard_type: "earthquake"``; plus per-segment closure probability.

    shakemap: if given, its PGA field replaces the illustrative GMPE median.
    corr_km > 0: spatially correlated within-event term (segments in the same
    corr_km x corr_km block share half of the variance; separate seeded RNG).
    debris: narrow streets can also be closed by debris (assumed fragility).
    building_exposure: optional neighborhood building-height/age/damage layer
    (SCENARIO, uncalibrated) weighting narrow-street debris closure probability."""
    graph = city.graph(network)
    segs = _segments(graph)
    rng = random.Random(seed)
    order = sorted(segs)
    seg_exp: dict[str, dict[str, Any] | None] = {}
    if building_exposure is not None:
        seg_exp = {s: exposure_for_point(building_exposure, segs[s]["lon"], segs[s]["lat"]) for s in order}
    if shakemap is not None:
        base_pga = {s: shakemap_pga(shakemap, segs[s]["lon"], segs[s]["lat"]) for s in order}
    else:
        base_pga = {s: median_pga_g(eq["magnitude"], _haversine_km(eq["lon"], eq["lat"], segs[s]["lon"],
                                                                   segs[s]["lat"]), eq["depth_km"]) for s in order}
    sigma = SHAKEMAP_SIGMA if shakemap is not None else GMPE["sigma"]
    block_rng = random.Random(seed + 1_000_003)
    block_of = {}
    if corr_km > 0:
        deg = corr_km / 111.0
        block_of = {s: (math.floor(segs[s]["lon"] / deg), math.floor(segs[s]["lat"] / deg)) for s in order}
    closed_count = {s: 0 for s in order}
    scenarios = []
    narrow_hw = set(DEBRIS["highways"]) | {"tertiary", "tertiary_link"}
    arterial_hw = {"secondary", "secondary_link", "primary", "primary_link"}
    for r in range(realizations):
        event_term = rng.gauss(0, sigma * 0.5)
        blocks = {b: block_rng.gauss(0, 1) for b in sorted(set(block_of.values()))}
        impacts = []
        for s in order:
            seg = segs[s]
            if seg["cls"] == "road" and not include_roads:
                continue
            within = rng.gauss(0, 1)
            if block_of:
                within = math.sqrt(0.5) * blocks[block_of[s]] + math.sqrt(0.5) * within
            pga = base_pga[s] * math.exp(event_term + sigma * 0.866 * within)
            p = damage_probabilities(pga, seg["cls"])
            exp = seg_exp.get(s)
            if exp is not None and seg["cls"] == "road":
                risk = max(0.0, min(1.0, float(exp.get("debris_risk_index") or 0.0)))
                median_base, beta = DEBRIS["closed"]
                # Higher 5+ floor share, pre-1980 share, and IBB severe damage ratio lower debris-closure PGA median
                median_eff = median_base / (0.75 + 1.50 * risk)
                if seg["highway"] in narrow_hw:
                    p_debris = _NORMAL.cdf(math.log(max(pga, 1e-6) / median_eff) / beta)
                    closed = 1 - (1 - p["closed"]) * (1 - p_debris)
                    p = {"closed": closed, "slow": max(0.0, p["slow"] - (closed - p["closed"]))}
                elif seg["highway"] in arterial_hw:
                    p_debris = 0.35 * _NORMAL.cdf(math.log(max(pga, 1e-6) / (median_eff * 1.4)) / beta)
                    closed = 1 - (1 - p["closed"]) * (1 - p_debris)
                    p = {"closed": closed, "slow": max(0.0, p["slow"] - (closed - p["closed"]))}
            elif debris and seg["cls"] == "road" and seg["highway"] in DEBRIS["highways"]:
                median, beta = DEBRIS["closed"]
                p_debris = _NORMAL.cdf(math.log(max(pga, 1e-6) / median) / beta)
                closed = 1 - (1 - p["closed"]) * (1 - p_debris)
                p = {"closed": closed, "slow": max(0.0, p["slow"] - (closed - p["closed"]))}
            u = rng.random()
            status = "closed" if u < p["closed"] else "slow" if u < p["closed"] + p["slow"] else None
            if status is None:
                continue
            closed_count[s] += status == "closed"
            cost = bridge_cost if seg["cls"] == "bridge" else road_cost
            for a, b, k in seg["edges"]:
                impacts.append({"u": a, "v": b, "key": k, "physical_segment_id": s, "status": status,
                                "multiplier": None if status == "closed" else slow_multiplier,
                                "reopen_cost_units": cost,
                                "reason": f"earthquake_{seg['cls']}_damage_{status}"})
        assumptions = [
            f"'Olursa' senaryosu M{eq['magnitude']:g}, derinlik {eq['depth_km']:g} km; tahmin değildir.",
            f"GMPE {GMPE['status']}; kırılganlık parametreleri varsayımsal.",
            f"Monte Carlo tekrar {r + 1}/{realizations}, seed={seed}.",
        ]
        if building_exposure is not None:
            assumptions.append(building_exposure["note"])
        scenarios.append({
            "schema_version": SCHEMA_VERSION, "city_id": city.city_id,
            "scenario_id": f"{eq['id']}_r{r:03d}", "hazard_type": "earthquake", "kind": "SCENARIO",
            "network": network, "severity": None, "valid_time": None,
            "assumptions": assumptions,
            "source_refs": [{"id": eq["id"], "kind": "SCENARIO", "source": eq["source"]}],
            "edge_impacts": impacts,
            "disabled_facility_ids": list(eq.get("disabled_facility_ids") or []),
        })
    prob = []
    for s in order:
        if closed_count[s] > 0 or segs[s]["cls"] == "bridge":
            row = {"physical_segment_id": s, "class": segs[s]["cls"], "median_pga_g": round(base_pga[s], 4),
                   "closure_probability": round(closed_count[s] / realizations, 4),
                   "lon": round(segs[s]["lon"], 5), "lat": round(segs[s]["lat"], 5)}
            exp = seg_exp.get(s)
            if exp is not None:
                row["neighborhood"] = exp.get("mahalle_adi")
                row["district"] = exp.get("ilce_adi")
                row["debris_risk_index"] = exp.get("debris_risk_index")
                row["share_5plus_kat"] = exp.get("share_5plus_kat")
                row["share_pre1980"] = exp.get("share_pre1980")
            prob.append(row)
    bexp_meta = None
    if building_exposure is not None:
        matched_segs = sum(1 for v in seg_exp.values() if v is not None)
        bexp_meta = {
            "status": "applied (SCENARIO, kalibre değil)",
            "source": building_exposure["source"],
            "formula": building_exposure["formula"],
            "note": building_exposure["note"],
            "matched_segments": matched_segs,
            "total_segments": len(order),
        }
    return {"kind": "SCENARIO", "scenario": eq, "realizations": realizations, "seed": seed,
            "gmpe": GMPE if shakemap is None else {**GMPE, "status": f"ShakeMap alanı kullanıldı ({shakemap['source']})"},
            "ground_motion": "shakemap" if shakemap is not None else "illustrative_gmpe",
            "spatial_correlation_km": corr_km, "debris": debris or (building_exposure is not None),
            "building_exposure": bexp_meta,
            "fragility": {k: {s: list(v) for s, v in c.items()} for k, c in FRAGILITY.items()},
            "segment_probabilities": prob, "scenarios": scenarios}


def _realization_impact(graph, state, threshold_s):
    """Lost population carried by each closed segment of one realization, on the
    original shortest-path tree to the nearest working hospital."""
    lost = {}
    for cell_id, cell in state.before["cell_access"].items():
        if cell["accessible"] and not state.disrupted["cell_access"][cell_id]["accessible"]:
            lost[cell["node_id"]] = lost.get(cell["node_id"], 0.0) + cell["pop_est"]
    if not lost:
        return {}
    sources = [node for node in state.disrupted["active_facility_nodes"] if node in graph]
    _, pred = _shortest_path_tree(graph, sources, threshold_s)
    return dict(_carried(graph, pred, lost, {c: c for c in state.candidate_costs}))


class _RobustSearch(_BudgetSearch):
    """Mean accessible population over N damage realizations."""

    lookahead = 2

    def __init__(self, searches, budget, costs, *, shortlist_order=None):
        self.searches = searches
        initial = fmean(s.initial.accessible_pop for s in searches)
        super().__init__(budget, costs, initial, shortlist_order=shortlist_order)
        first = searches[0].state
        self.state = SimpleNamespace(
            disrupted={"total_pop": first.disrupted["total_pop"], "accessible_pop_est": initial},
            _original_edges={c: [] for c in costs})

    def objective(self, chosen_ids):
        return fmean(s.objective(tuple(c for c in chosen_ids if c in s.state.candidate_costs))
                     for s in self.searches)


def _mean_metrics(metrics_list):
    first = metrics_list[0]
    out = {k: first[k] for k in ("kind", "service_type", "threshold_s", "units")}
    for key in ("total_pop", "mapped_pop", "accessible_pop_est", "inaccessible_mapped_pop_est", "unmapped_pop",
                "unreachable_mapped_pop_est"):
        out[key] = _population_sum(m[key] / len(metrics_list) for m in metrics_list)
    out["coverage_all_core"] = out["accessible_pop_est"] / out["total_pop"] if out["total_pop"] else None
    out["coverage_mapped_only"] = out["accessible_pop_est"] / out["mapped_pop"] if out["mapped_pop"] else None
    times = [m["travel_time_reachable_s"] for m in metrics_list if m["travel_time_reachable_s"] is not None]
    out["travel_time_reachable_s"] = fmean(times) if times else None
    out["median_travel_time_reachable_s"] = None
    out["weighted_coverage"] = None
    out["source_kinds"] = sorted({k for m in metrics_list for k in m["source_kinds"]})
    out["aggregation"] = f"mean_over_{len(metrics_list)}_realizations"
    out["warnings"] = sorted({w for m in metrics_list for w in m["warnings"]})
    return out


def simulate_configured(city, scenario, config, costs, building_exposure=None):
    """Use the same realization and cost settings for ready and live plans."""
    return simulate(
        city, scenario, realizations=int(config.get("realizations", 30)), seed=int(config.get("seed", 42)),
        bridge_cost=costs.get("bridge", float(config.get("bridge_cost_units", 5.0))),
        road_cost=costs.get("road_segment", float(config.get("road_cost_units", 1.0))),
        debris=bool(scenario.get("debris", False)),
        building_exposure=building_exposure if scenario.get("use_building_exposure", building_exposure is not None) else None,
    )


def prepare_states(city, simulation: dict[str, Any], threshold_s: float) -> list:
    """Disrupted graphs + before/disrupted access per realization (reusable across budgets)."""
    return [prepare_flood(city, _field(city, "drive"), sc["edge_impacts"], threshold_s,
                          disabled_facility_ids=sc.get("disabled_facility_ids") or ())
            for sc in simulation["scenarios"]]


def plan_robust(city, simulation: dict[str, Any], budget_units: float, threshold_s: float, *,
                method: str = "greedy", seed: int = 42, max_candidates: int = 32,
                time_budget_s: float = 20.0, states: list | None = None, include_comparisons: bool = True) -> dict[str, Any]:
    """Robust restoration order: greedy on mean gain across all realizations.

    Candidates = closed segments in any realization, ranked by how often they
    close (then ID); the same shortlist and costs are used by every method.
    """
    started = perf_counter()
    states = states if states is not None else prepare_states(city, simulation, threshold_s)
    costs, freq, impact_sum = {}, {}, {}
    for st in states:
        for c, cost in st.candidate_costs.items():
            costs[c] = cost
            freq[c] = freq.get(c, 0) + 1
        for c, pop in _realization_impact(_field(city, "drive"), st, threshold_s).items():
            impact_sum[c] = impact_sum.get(c, 0.0) + pop
    n = len(states)
    # expected_impact = P(closed) x lost population carried when closed (original shortest-path tree)
    expected = {c: impact_sum.get(c, 0.0) / n for c in costs}
    ranked = sorted(costs, key=lambda c: (-expected[c], -freq[c], tie_key(c)))
    shortlisted = ranked[:max_candidates]
    candidates = sorted(shortlisted, key=tie_key)
    searches = [_FloodSearch(city, st, threshold_s, budget_units, [c for c in candidates if c in st.candidate_costs],
                             shortlist_order=shortlisted)
                for st in states]
    search = _RobustSearch(searches, budget_units, {c: costs[c] for c in candidates}, shortlist_order=shortlisted)
    for st in states:  # labels for steps come from any realization that closes the segment
        for c in candidates:
            search.state._original_edges[c] = search.state._original_edges[c] or st._original_edges.get(c, [])
    if include_comparisons:
        selections, comparisons = _run_searches(search, seed, time_budget_s, _comparison, _random_comparison)
        chosen = selections[method]
    else:
        if method != "greedy":
            raise ValueError("Comparison-free earthquake calculation requires greedy")
        method_start = perf_counter()
        chosen = search.greedy(method_start + time_budget_s)
        comparisons = [_comparison(search, method, chosen, perf_counter() - method_start)]
    before = states[0].before
    disrupted = _mean_metrics([st.disrupted for st in states])
    afters = [s.full_metrics(tuple(c for c in chosen.chosen_ids if c in s.state.candidate_costs)) for s in searches]
    after = _mean_metrics(afters)
    gain = after["accessible_pop_est"] - disrupted["accessible_pop_est"]
    steps = _flood_steps(search, chosen, {}, "earthquake", simulation["scenario"]["id"])
    warnings = {"Deprem tahmini değildir; 'olursa' senaryosu ve varsayımsal GMPE/kırılganlık kullanıldı.",
                "Sonuçlar N tekrarın ortalamasıdır; tek bir olayın gerçek etkisi değildir."}
    if len(candidates) < len(ranked):
        warnings.add("A shared candidate shortlist was applied; excluded segments were not optimized.")
    return {
        "schema_version": "2", "city_id": _field(city, "city_id"), "scenario_id": simulation["scenario"]["id"],
        "kind": "SCENARIO", "hazard_type": "earthquake", "mode": "robust_mean",
        "realizations": simulation["realizations"], "simulation_seed": simulation["seed"],
        "source_kinds": sorted(set(disrupted["source_kinds"]) | {"SCENARIO"}), "service_type": "hospital",
        "method": method, "status": chosen.status, "threshold_s": threshold_s, "budget_units": budget_units,
        "spent_units": float(search.cost(chosen.chosen_ids)), "chosen_ids": list(chosen.chosen_ids), "seed": seed,
        "before": before, "disrupted": disrupted, "after": after,
        "gain_accessible_pop_est": gain, "comparisons": comparisons, "candidate_ids": candidates,
        "candidate_count": len(candidates), "total_candidate_count": len(ranked),
        "candidate_costs": {c: costs[c] for c in candidates},
        "candidate_closure_frequency": {c: freq[c] / len(states) for c in candidates},
        "candidate_expected_impact_pop_est": {c: expected[c] for c in candidates},
        "shortlist_policy": "descending_expected_impact_(closure_frequency_x_lost_population_on_shortest_path_tree)"
                            "_then_closure_frequency_then_sha256_id", "steps": steps,
        "disabled_facility_ids": list(simulation["scenario"].get("disabled_facility_ids") or []),
        "units": {"population": "people", "travel_time": "seconds", "cost": "scenario_units",
                  "coverage": "fraction"},
        "runtime_s": perf_counter() - started, "warnings": sorted(warnings),
    }


def single_access(city, scenario, threshold_s):
    """Before/disrupted hospital access for one realization (quick view)."""
    state = prepare_flood(city, city.drive, scenario["edge_impacts"], threshold_s)
    return state.before["accessible_pop_est"], calculate_access(city, state.graph, "hospital",
                                                                threshold_s)["accessible_pop_est"]
