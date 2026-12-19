"""Evaluation and sensitivity of v2 flood planning results."""

import json
import math
from collections import defaultdict
from collections.abc import Mapping

from jsonschema import Draft202012Validator, ValidationError

from resilience.access import _SOURCE_KINDS, _field, _nonnegative, _records
from resilience.optimize import plan


GAIN_LABEL = "senaryoda ek erişim kazanan tahmini nüfus"
POPULATION_ASSUMPTION = "±%20 nüfus değişimi varsayımsaldır. Resmî hata payı değildir."
_STAGES = (("before", "before"), ("disrupted", "disrupted"), ("restored", "after"))
_COUNT_FIELDS = ("total_pop", "mapped_pop", "accessible_pop_est",
                 "inaccessible_mapped_pop_est", "unmapped_pop")
_COVERAGE_FIELDS = ("coverage_all_core", "coverage_mapped_only", "weighted_coverage")
_NONNEGATIVE = {"type": "number", "minimum": 0}
_NULLABLE_NUMBER = {"type": ["number", "null"], "minimum": 0}
_COVERAGE = {"type": ["number", "null"], "minimum": 0, "maximum": 1}
_NONEMPTY_STRING = {"type": "string", "minLength": 1}
_KINDS = {"type": "array", "items": {"enum": sorted(_SOURCE_KINDS)}, "uniqueItems": True}
_METRICS_SCHEMA = {
    "type": "object",
    "required": [*_COUNT_FIELDS, *_COVERAGE_FIELDS, "travel_time_reachable_s"],
    "properties": {
        **{name: _NONNEGATIVE for name in _COUNT_FIELDS},
        **{name: _COVERAGE for name in _COVERAGE_FIELDS},
        "travel_time_reachable_s": _NULLABLE_NUMBER,
        "median_travel_time_reachable_s": _NULLABLE_NUMBER,
        "source_kinds": _KINDS,
    },
}
_SENSITIVITY_ROW_SCHEMA = {
    "type": "object",
    "required": ["dimension", "value", "kind", "source_kinds", "scenario_id", "population_factor",
                 "threshold_s", "budget_units", "spent_units", "status", "total_pop",
                 "before_accessible_pop_est", "disrupted_accessible_pop_est", "restored_accessible_pop_est",
                 "gain_accessible_pop_est", "coverage_all_core", "runtime_s"],
    "properties": {
        "dimension": {"enum": ["threshold_min", "budget_units", "impact_level", "population_factor"]},
        "value": {"type": ["number", "string"]}, "kind": {"const": "SCENARIO"}, "source_kinds": _KINDS,
        "scenario_id": _NONEMPTY_STRING, "status": {"enum": ["complete", "timeout"]},
        **{name: _NONNEGATIVE for name in ("threshold_s", "budget_units", "spent_units", "population_factor",
                                          "total_pop", "before_accessible_pop_est", "disrupted_accessible_pop_est",
                                          "restored_accessible_pop_est", "gain_accessible_pop_est", "runtime_s")},
        "coverage_all_core": _COVERAGE,
    },
}
_REGION_SCHEMA = {
    "type": "object", "required": ["region_id", "total_pop", "accessible_pop_est", "unmapped_pop", "coverage_all_core"],
    "properties": {"region_id": _NONEMPTY_STRING, "total_pop": _NONNEGATIVE,
                   "accessible_pop_est": _NONNEGATIVE, "unmapped_pop": _NONNEGATIVE, "coverage_all_core": _COVERAGE},
}
_EQUITY_STAGE_SCHEMA = {
    "type": "object", "required": ["status", "regions", "unassigned_pop", "min_coverage", "max_min_gap", "least_access_regions"],
    "properties": {"status": {"enum": ["unavailable", "insufficient_regions", "partial", "complete"]},
                   "regions": {"type": "array", "items": _REGION_SCHEMA}, "unassigned_pop": _NONNEGATIVE,
                   "min_coverage": _COVERAGE, "max_min_gap": _COVERAGE,
                   "least_access_regions": {"type": "array", "items": _NONEMPTY_STRING}},
}
_PLAN_SCHEMA = {
    "type": "object",
    "required": [
        "schema_version", "city_id", "scenario_id", "kind", "source_kinds", "service_type",
        "threshold_s", "budget_units", "spent_units", "chosen_ids", "before", "disrupted",
        "after", "comparisons", "runtime_s", "warnings", "seed", "units",
    ],
    "properties": {
        "schema_version": {"const": "2"}, "kind": {"const": "SCENARIO"},
        "source_kinds": _KINDS,
        "city_id": _NONEMPTY_STRING, "scenario_id": _NONEMPTY_STRING,
        "service_type": _NONEMPTY_STRING,
        "threshold_s": _NONNEGATIVE, "budget_units": _NONNEGATIVE,
        "spent_units": _NONNEGATIVE, "runtime_s": _NONNEGATIVE,
        "seed": {"type": "integer"},
        "chosen_ids": {"type": "array", "items": _NONEMPTY_STRING, "uniqueItems": True},
        **{name: _METRICS_SCHEMA for _, name in _STAGES},
        "comparisons": {"type": "array", "items": {
            "type": "object", "required": ["method", "status", "runtime_s"],
            "properties": {"method": _NONEMPTY_STRING,
                           "status": {"enum": ["complete", "timeout", "skipped"]},
                           "runtime_s": _NONNEGATIVE},
        }},
        "warnings": {"type": "array", "items": {"type": "string"}},
        "units": {"type": "object", "required": ["population", "travel_time", "coverage", "cost"],
                  "additionalProperties": {"type": "string"}},
    },
}
_REPORT_SCHEMA = {
    "allOf": [_PLAN_SCHEMA, {
        "type": "object",
        "required": ["stage_comparison", "sensitivity", "equity", "result_label", "data_mode", "real_data_status"],
        "properties": {
            "result_label": {"const": GAIN_LABEL},
            "data_mode": {"enum": ["fixture", "city_bundle"]},
            "real_data_status": {"enum": ["NOT MET", "UNVERIFIED"]},
            "stage_comparison": {"type": "array", "minItems": 3, "maxItems": 3,
                                 "items": {"allOf": [_METRICS_SCHEMA, {
                                     "type": "object", "required": ["stage", "spent_units"],
                                     "properties": {"stage": {"enum": ["before", "disrupted", "restored"]},
                                                    "spent_units": _NONNEGATIVE},
                                 }]}},
            "sensitivity": {"type": "object", "required": ["kind", "rows", "ranges", "population_assumption"],
                            "properties": {"kind": {"const": "SCENARIO"},
                                           "rows": {"type": "array", "minItems": 11, "maxItems": 11, "items": _SENSITIVITY_ROW_SCHEMA},
                                           "ranges": {"type": "object"},
                                           "population_assumption": {"const": POPULATION_ASSUMPTION}}},
            "equity": {"type": "object", "required": ["kind", "stages"],
                       "properties": {"kind": {"const": "SCENARIO"}, "stages": {
                           "type": "object", "required": [stage for stage, _ in _STAGES],
                           "properties": {stage: _EQUITY_STAGE_SCHEMA for stage, _ in _STAGES},
                       }}},
        },
    }],
}


def _validate_json(result, schema, name):
    try:
        json.dumps(result, allow_nan=False)
        Draft202012Validator(schema).validate(result)
    except ValidationError as exc:
        path = ".".join(map(str, exc.absolute_path)) or "root"
        raise ValueError(f"Invalid {name} at {path}: {exc.message}") from exc
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid {name} JSON: {exc}") from exc


def validate_plan_result(result):
    """Validate the frozen PlanResult fields and population/budget invariants."""
    _validate_json(result, _PLAN_SCHEMA, "PlanResult")
    if result["spent_units"] > result["budget_units"]:
        raise ValueError("PlanResult spent_units exceeds budget_units")
    for _, name in _STAGES:
        metrics = result[name]
        total = metrics["total_pop"]
        mapped = metrics["mapped_pop"]
        accessible = metrics["accessible_pop_est"]
        if (not math.isclose(total, mapped + metrics["unmapped_pop"], abs_tol=1e-8)
                or not math.isclose(mapped, accessible + metrics["inaccessible_mapped_pop_est"], abs_tol=1e-8)):
            raise ValueError(f"PlanResult {name} population conservation failed")
        if not math.isclose(total, result["before"]["total_pop"], abs_tol=1e-8):
            raise ValueError(f"PlanResult {name} core population differs from before")
        for denominator, coverage_field in ((total, "coverage_all_core"), (mapped, "coverage_mapped_only")):
            coverage = metrics[coverage_field]
            if denominator and (coverage is None or not math.isclose(coverage, accessible / denominator, abs_tol=1e-8)):
                raise ValueError(f"PlanResult {name} {coverage_field} is inconsistent")
            if not denominator and coverage is not None:
                raise ValueError(f"PlanResult {name} {coverage_field} must be null for zero population")


def validate_report(report):
    validate_plan_result(report)
    _validate_json(report, _REPORT_SCHEMA, "evaluation report")
    if [row["stage"] for row in report["stage_comparison"]] != [stage for stage, _ in _STAGES]:
        raise ValueError("Evaluation stage_comparison must be before, disrupted, restored")
    for row, (_, name) in zip(report["stage_comparison"], _STAGES):
        if any(row[field] != report[name][field] for field in _COUNT_FIELDS + _COVERAGE_FIELDS):
            raise ValueError(f"Evaluation stage_comparison differs from {name} metrics")
    if report["data_mode"] == "fixture" and (report["city_id"] != "tiny_city"
            or "SYNTHETIC" not in report["source_kinds"] or report["real_data_status"] != "NOT MET"):
        raise ValueError("Fixture reporting must retain tiny_city and SYNTHETIC provenance")


def stage_comparison(result):
    """Tabular stages; restored refers to the v2 after result."""
    return [
        {"stage": stage, "kind": "SCENARIO", "source_kinds": result[name]["source_kinds"],
         **{field: result[name][field] for field in _COUNT_FIELDS + _COVERAGE_FIELDS},
         "threshold_s": result["threshold_s"],
         "travel_time_reachable_s": result[name]["travel_time_reachable_s"],
         "median_travel_time_reachable_s": result[name].get("median_travel_time_reachable_s"),
         "spent_units": result["spent_units"] if stage == "restored" else 0}
        for stage, name in _STAGES
    ]


def regional_equity(metrics, regions):
    """Core-population coverage per assigned region, including unmapped people."""
    groups = defaultdict(list)
    unassigned = []
    for cell_id, cell in metrics.get("cell_access", {}).items():
        region = regions.get(cell_id)
        if region is None:
            unassigned.append(cell["pop_est"])
        else:
            if not isinstance(region, str) or not region:
                raise ValueError("Region IDs must be nonempty strings or null")
            groups[region].append(cell)

    rows = []
    for region, cells in sorted(groups.items()):
        total = math.fsum(cell["pop_est"] for cell in cells)
        accessible = math.fsum(cell["pop_est"] for cell in cells if cell["accessible"])
        unmapped = math.fsum(cell["pop_est"] for cell in cells if cell["unmapped"])
        rows.append({"region_id": region, "total_pop": total, "accessible_pop_est": accessible,
                     "unmapped_pop": unmapped, "coverage_all_core": accessible / total if total else None})

    coverages = [row["coverage_all_core"] for row in rows if row["coverage_all_core"] is not None]
    minimum = min(coverages) if coverages else None
    gap = max(coverages) - minimum if len(coverages) >= 2 else None
    unassigned_pop = math.fsum(unassigned) if "cell_access" in metrics else metrics["total_pop"]
    if not coverages:
        status = "unavailable"
    elif len(coverages) < 2:
        status = "insufficient_regions"
    else:
        status = "partial" if unassigned_pop else "complete"
    return {
        "status": status, "regions": rows, "unassigned_pop": unassigned_pop,
        "min_coverage": minimum, "max_min_gap": gap,
        "max_min_gap_pp": None if gap is None else 100 * gap,
        "least_access_regions": [row["region_id"] for row in rows
                                 if minimum is not None and row["coverage_all_core"] == minimum],
    }


def equity_proxy(city, result, regions=None, *, region_basis=None):
    if regions is None:
        regions = {_field(cell, "cell_id"): _field(cell, "region_id") for cell in _records(city, "demand")}
        region_basis = region_basis or "Girdi verisindeki region_id alanı"
    return {
        "kind": "SCENARIO", "source_kinds": result["source_kinds"],
        "label": "erişim açısından dezavantajlı bölge", "region_basis": region_basis or "Sağlanan bölge eşlemesi",
        "coverage_basis": "core_population_including_unmapped", "units": "fraction",
        "stages": {stage: regional_equity(result[name], regions) for stage, name in _STAGES},
        "limitations": ["Bölgesi bilinmeyen nüfus ayrı raporlanır. En az iki pozitif nüfuslu bölge fark hesabı için gerekir.",
                        "Gösterge hizmet erişimine dayanır. Sosyoekonomik kırılganlık ölçülmemiştir."],
    }


def _record_dict(record, fields):
    return dict(record) if isinstance(record, Mapping) else {name: _field(record, name) for name in fields}


def _impact_variant(scenario, level, multiplier):
    variation = _record_dict(scenario, ("schema_version", "city_id", "scenario_id", "hazard_type", "kind",
                                        "valid_time", "assumptions", "source_refs", "edge_impacts"))
    variation["scenario_id"] += f"__sensitivity_{level}"
    rule = "Etkilenen kenarlar kapalı" if multiplier is None else f"Etkilenen kenarlarda süre çarpanı {multiplier:g}"
    variation["assumptions"] = list(variation.get("assumptions") or []) + [f"Varsayımsal etki senaryosu. {rule}."]
    variation["edge_impacts"] = []
    for impact in _field(scenario, "edge_impacts"):
        changed = _record_dict(impact, ("u", "v", "key", "physical_segment_id", "status", "multiplier", "reopen_cost_units", "reason"))
        if changed["status"] in {"slow", "closed"}:
            changed.update(status="closed" if multiplier is None else "slow", multiplier=multiplier,
                           reason=f"Varsayımsal etki senaryosu. {rule}.")
        variation["edge_impacts"].append(changed)
    return variation


def _scaled_city(city, factor):
    scaled = _record_dict(city, ("city_id", "kind", "manifest", "drive", "walk", "demand", "facilities"))
    scaled["kind"] = "SCENARIO"
    scaled["demand"] = []
    for cell in _records(city, "demand"):
        changed = _record_dict(cell, ("cell_id", "pop_est", "drive_node_id", "walk_node_id", "in_core", "snap_status", "region_id"))
        changed["pop_est"] = _nonnegative(changed["pop_est"], "pop_est") * factor
        scaled["demand"].append(changed)
    return scaled


def _sensitivity_row(result, dimension, value, factor=1.0):
    return {
        "dimension": dimension, "value": value, "kind": "SCENARIO", "source_kinds": result["source_kinds"],
        "scenario_id": result["scenario_id"], "population_factor": factor,
        "threshold_s": result["threshold_s"], "budget_units": result["budget_units"],
        "spent_units": result["spent_units"], "chosen_ids": result["chosen_ids"], "status": result["status"],
        "candidate_ids": result["candidate_ids"], "candidate_limit": result["candidate_limit"],
        "time_budget_s_per_method": result["time_budget_s_per_method"],
        "total_pop": result["before"]["total_pop"],
        "before_accessible_pop_est": result["before"]["accessible_pop_est"],
        "disrupted_accessible_pop_est": result["disrupted"]["accessible_pop_est"],
        "restored_accessible_pop_est": result["after"]["accessible_pop_est"],
        "gain_accessible_pop_est": result["gain_accessible_pop_est"],
        "coverage_all_core": result["after"]["coverage_all_core"],
        "coverage_gain_pp": result["coverage_gain_pp"], "relative_gain_pct": result["relative_gain_pct"],
        "runtime_s": result["runtime_s"], "warnings": result["warnings"],
    }


def sensitivity_analysis(city, scenario, reference):
    """One-factor-at-a-time sweeps, replanning with the selected reference method."""
    validate_plan_result(reference)
    if (reference["city_id"] != _field(scenario, "city_id")
            or reference["scenario_id"] != _field(scenario, "scenario_id")):
        raise ValueError("Sensitivity scenario must match the reference plan")
    method, seed = reference["method"], reference["seed"]
    budget, threshold = reference["budget_units"], reference["threshold_s"]
    max_candidates = reference["candidate_limit"]
    time_budget_s = reference["time_budget_s_per_method"]
    rows = []

    def calculate(input_city=city, input_scenario=scenario, input_budget=budget, input_threshold=threshold):
        return plan(input_city, input_scenario, input_budget, input_threshold, method, seed,
                    max_candidates=max_candidates, time_budget_s=time_budget_s)

    for minutes in (15, 30, 60):
        seconds = minutes * 60
        result = reference if threshold == seconds else calculate(input_threshold=seconds)
        rows.append(_sensitivity_row(result, "threshold_min", minutes))
    for cost in (1, 3, 5):
        result = reference if budget == cost else calculate(input_budget=cost)
        rows.append(_sensitivity_row(result, "budget_units", cost))
    for level, multiplier in (("low", 1.5), ("medium", 3), ("high", None)):
        result = calculate(input_scenario=_impact_variant(scenario, level, multiplier))
        rows.append(_sensitivity_row(result, "impact_level", level))
    for factor in (0.8, 1.2):
        result = calculate(input_city=_scaled_city(city, factor))
        rows.append(_sensitivity_row(result, "population_factor", factor, factor))

    ranges = {}
    for dimension in ("threshold_min", "budget_units", "impact_level", "population_factor"):
        values = [row["gain_accessible_pop_est"] for row in rows
                  if row["dimension"] == dimension and row["status"] == "complete"]
        ranges[dimension] = {"min_gain_accessible_pop_est": min(values) if values else None,
                             "max_gain_accessible_pop_est": max(values) if values else None,
                             "complete_runs": len(values)}
    return {
        "kind": "SCENARIO", "source_kinds": reference["source_kinds"],
        "design": "one_factor_at_a_time", "method": method, "seed": seed,
        "reference": _sensitivity_row(reference, "reference", None),
        "population_assumption": POPULATION_ASSUMPTION,
        "impact_assumption": ("Girdide etkilenmiş olarak işaretli kenarlarda düşük=1,5×, orta=3× seyahat "
                              "süresi, yüksek=kapanma. Varsayımsal kurallar. Restorasyon adayları kapanmış "
                              "fiziksel segmentlerden oluşur."),
        "rows": rows, "ranges": ranges,
    }
