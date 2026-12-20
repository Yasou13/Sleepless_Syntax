"""City action plan (MVP §7 Faz 6): one road map from every READY/DEGRADED plan.

- Preparedness: water distribution points (deadline: month the pessimistic
  forecast reaches the alarm level) and cooling centres (before the hot season).
- Post-disaster response: flood and earthquake restoration orders; interventions
  that appear in more than one hazard plan are marked ``priority``.

Budgets are NOT shared across hazards: every plan keeps its own budget, and the
combined total is shown separately. No joint optimisation is performed.
"""
from __future__ import annotations

from typing import Any

from resilience.hazards.drought import ALARM_MISSING_TEXT, alarm_status_summary

SCHEMA_VERSION = "2"
PREPAREDNESS = ("drought", "heat", "greening")
RESPONSE = ("flood", "earthquake")
HAZARD_LABEL = {"drought": "Kuraklık ve su", "heat": "Sıcak hava", "greening": "Ağaçlandırma ve gölgelendirme",
                "flood": "Sel", "earthquake": "Deprem"}


def _segment_ids(step: dict[str, Any]) -> list[str]:
    return list(step.get("segment_ids") or [step["intervention_id"]])


def build_action_plan(city_id: str, plans: dict[str, dict[str, Any]], *, readiness: dict[str, Any] | None = None,
                      generated_at: str, drought_status: dict[str, Any] | None = None) -> dict[str, Any]:
    """``plans`` maps hazard -> PlanResult (with steps[]). Missing hazards are listed, not invented."""
    response_segments: dict[str, set[str]] = {}
    for hazard in RESPONSE:
        if hazard in plans:
            for step in plans[hazard].get("steps", []):
                for seg in _segment_ids(step):
                    response_segments.setdefault(seg, set()).add(hazard)

    sections: dict[str, list[dict[str, Any]]] = {"preparedness": [], "response": []}
    totals, kinds, warnings = {}, set(), set()
    alarm_summary = (drought_status.get("alarm_status") if isinstance(drought_status, dict)
                     and drought_status.get("alarm_status") else alarm_status_summary(drought_status))
    for group, hazards in (("preparedness", PREPAREDNESS), ("response", RESPONSE)):
        for hazard in hazards:
            result = plans.get(hazard)
            if result is None:
                continue
            kinds.update(result.get("source_kinds", []))
            steps = []
            for step in result.get("steps", []):
                shared = sorted({h for seg in _segment_ids(step) for h in response_segments.get(seg, set())})
                deadline = step.get("deadline_month")
                dstatus = step.get("deadline_status") or (result.get("drought_alarm_status") or {}).get("status")
                if hazard == "heat":
                    deadline_text = "sıcak sezon öncesi (tarih kullanıcı tarafından belirlenir)"
                elif hazard == "greening":
                    deadline_text = "dikim/kurulum sezonu (tarih kullanıcı tarafından belirlenir)"
                elif hazard == "drought":
                    st = dstatus or alarm_summary["status"]
                    if st == "missing_evidence":
                        deadline_text = ALARM_MISSING_TEXT
                    elif st == "already_exceeded":
                        deadline_text = step.get("deadline_basis") or f"Eşik zaten aşıldı ({deadline or 'güncel'})"
                    elif st == "date_computed" and deadline:
                        deadline_text = deadline
                    elif st == "not_crossed_in_horizon":
                        deadline_text = step.get("deadline_basis") or "Hesaplandı: tahmin ufkunda alarm eşiği geçilmiyor"
                    else:
                        deadline_text = deadline or ALARM_MISSING_TEXT
                else:
                    deadline_text = "afet sonrası, sıra numarasına göre"
                steps.append({
                    "order": step["order"], "intervention_id": step["intervention_id"], "label": step["label"],
                    "type": step["type"], "cost_units": step["cost_units"],
                    "gain_pop_est": step["gain_pop_est"], "cumulative_pop_est": step["cumulative_pop_est"],
                    "cumulative_cost": step["cumulative_cost"], "geometry_ref": step.get("geometry_ref"),
                    "deadline": deadline_text, "deadline_status": dstatus if hazard == "drought" else None,
                    "scenarios": shared or [hazard],
                    "priority": group == "response" and len(shared) > 1,
                    "note": step.get("note"),
                    **({"step_group": step["step_group"]} if step.get("step_group") else {}),
                })
            totals[hazard] = {"budget_units": result["budget_units"], "spent_units": result["spent_units"],
                              "threshold_s": result["threshold_s"],
                              "gain_pop_est": steps[-1]["cumulative_pop_est"] if steps else 0.0}
            sections[group].append({
                "hazard": hazard, "label": HAZARD_LABEL[hazard], "scenario_id": result["scenario_id"],
                "service_type": result["service_type"], "method": result["method"],
                "mode": result.get("mode", "single_scenario"), "source_kinds": result.get("source_kinds", []),
                "steps": steps, "warnings": result.get("warnings", []),
            })
    missing = {h: (readiness or {}).get("modules", {}).get(h, {"status": "MISSING", "reason": "plan yok"})
               for h in PREPAREDNESS + RESPONSE if h not in plans}
    warnings.add("Bütçe tehlikeler arasında paylaştırılmadı; her plan kendi bütçesiyle hesaplandı. "
                 "Birleşik toplam yalnız bilgi amaçlıdır; ortak bütçe optimizasyonu yapılmadı.")
    warnings.add("Kazançlar 'senaryoda ek erişim kazanan tahmini nüfus'tur; kurtarılan kişi veya hizmet garantisi değildir.")
    if any(s["priority"] for sec in sections["response"] for s in sec["steps"]):
        warnings.add("'priority' işaretli müdahaleler birden fazla afet senaryosunun planında ortak çıktı.")
    deadline = (drought_status or {}).get("time_to_levels", {}).get("alarm", {}).get("pessimistic")
    spent_by_type: dict[str, dict[str, float]] = {}
    for sec in sections["preparedness"] + sections["response"]:
        for step in sec["steps"]:
            row = spent_by_type.setdefault(step["type"], {"cost_units": 0.0, "steps": 0})
            row["cost_units"] += step["cost_units"]
            row["steps"] += 1
    for sec in sections["preparedness"]:
        warnings.update(w for w in sec["warnings"] if w.startswith(("Kuraklık riski yüksek", "Bu plan kesin")))
    return {
        "schema_version": SCHEMA_VERSION, "city_id": city_id, "generated_at": generated_at, "kind": "SCENARIO",
        "source_kinds": sorted(kinds | {"SCENARIO"}),
        "provenance": {"generator": "resilience.action_plan.build_action_plan",
                       "inputs": sorted(plans), "budget_policy": "per_hazard_no_sharing"},
        "preparedness": sections["preparedness"], "response": sections["response"],
        "missing_modules": missing,
        "totals": {"per_hazard": totals, "spent_by_type": spent_by_type,
                   "combined_note": "Maliyetler müdahale türüne göre ayrı gösterilir; farklı tür birimleri tek bir "
                                    "toplamda birleştirilmez. Tehlikeler arası bütçe paylaşımı yapılmadı."},
        "water_alarm_deadline": deadline,
        "water_alarm_status": alarm_summary["status"],
        "water_alarm_status_text": alarm_summary["text"],
        "warnings": sorted(warnings),
    }


def _plan_threshold_min(p: dict[str, Any]) -> float:
    if p.get("threshold_min") is not None:
        return float(p["threshold_min"])
    return float(p["threshold_s"]) / 60.0


def _plan_gain(p: dict[str, Any]) -> float:
    if p.get("gain_pop_est") is not None:
        return float(p["gain_pop_est"])
    base = p.get("disrupted") or p["before"]
    return float(p["after"]["accessible_pop_est"]) - float(base["accessible_pop_est"])


def budget_benefit_curve(plans: list[dict[str, Any]], threshold_min: float, *,
                         weighting: str | None = None, basis: str | None = None) -> list[dict[str, Any]]:
    """E05: one row per tried budget with gain, marginal gain, steps added and unspent budget."""
    rows = sorted((p for p in plans if abs(_plan_threshold_min(p) - threshold_min) < 1e-9
                   and (weighting is None or p.get("weighting", weighting) == weighting)
                   and (basis is None or p.get("basis", basis) == basis)),
                  key=lambda p: float(p["budget_units"]))
    out, prev_gain, prev_ids = [], 0.0, []
    for p in rows:
        gain = _plan_gain(p)
        ids = list(p.get("chosen_ids") or [])
        groups = sorted({s["step_group"] for s in p.get("steps") or [] if s.get("step_group")})
        out.append({
            "budget_units": float(p["budget_units"]),
            "spent_units": float(p.get("spent_units") or 0.0),
            "unspent_units": round(float(p["budget_units"]) - float(p.get("spent_units") or 0.0), 6),
            "gain_pop_est": gain,
            "marginal_gain_pop_est": gain - prev_gain,
            "added_ids": [i for i in ids if i not in prev_ids],
            "joint_step_groups": groups,
        })
        prev_gain, prev_ids = gain, ids
    return out


def min_budget_for_target(plans: list[dict[str, Any]], threshold_min: float, target_gain_pop: float, *,
                          weighting: str | None = None, basis: str | None = None) -> dict[str, Any]:
    """E06: lowest *tried* budget at which each method reaches the target gain.

    A saving is reported only when both the proposal and the baseline reach the target;
    otherwise it stays None (no percentage for an unreachable target)."""
    by_method: dict[str, float | None] = {"greedy": None, "random": None, "cheapest": None}
    for p in sorted((p for p in plans if abs(_plan_threshold_min(p) - threshold_min) < 1e-9
                     and (weighting is None or p.get("weighting", weighting) == weighting)
                     and (basis is None or p.get("basis", basis) == basis)),
                    key=lambda p: float(p["budget_units"])):
        gains = {c["method"]: c.get("gain_accessible_pop_est") for c in p.get("comparisons") or []
                 if c.get("status") == "complete"}
        gains.setdefault("greedy", _plan_gain(p))
        for method in by_method:
            g = gains.get(method)
            if by_method[method] is None and g is not None and float(g) >= target_gain_pop - 1e-9:
                by_method[method] = float(p["budget_units"])
    out: dict[str, Any] = {"target_gain_pop_est": target_gain_pop, "threshold_min": threshold_min,
                           "min_tried_budget": by_method, "budget_saving_vs": {}}
    for base in ("random", "cheapest"):
        g, b = by_method["greedy"], by_method[base]
        out["budget_saving_vs"][base] = (None if g is None or b is None else
                                         {"units": b - g, "pct": round(100.0 * (b - g) / b, 1) if b > 0 else None})
    return out
