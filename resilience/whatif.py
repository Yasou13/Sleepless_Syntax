"""Interactive 'What-If' mitigation & stress-test engine (A2 / live dashboard).

Compares a city WITH vs WITHOUT pre-disaster municipal mitigations (e.g.
hardening bridges/corridors, flood-proofing hospitals) under baseline (1x)
and stronger-than-expected (e.g. 2x) hazard scenarios.

Sharp lines (AGENTS.md / URUN_PLANI §5.1):
- NOT a 2D hydraulic/drainage model. When an external higher-intensity flood
  scenario (``stress_scenario``) is provided, the engine compares the two
  external inputs directly. When ``stress_multiplier`` is used on an existing
  scenario, it scales modeled travel-time slowdown / passability thresholds as
  an explicit SCENARIO stress test.
- All gains are 'senaryoda ek erişim kazanan/korunan tahmini nüfus'; never
  'kurtarılan kişi' or 'önlenen ölüm'.
"""
from __future__ import annotations

import copy
from typing import Any

from resilience.flood_opt import prepare_flood
from resilience.hazards.drought import drought_status
from resilience.hazards.earthquake import plan_robust, simulate
from resilience.optimize import plan


def apply_flood_whatif_scenario(
    scenario: dict[str, Any],
    *,
    protected_segments: tuple[str, ...] | list[str] = (),
    protect_hospitals: bool = False,
    stress_multiplier: float = 1.0,
    close_slow_at_multiplier: float = 4.0,
) -> dict[str, Any]:
    """Return a modified copy of ``scenario`` reflecting municipal mitigation
    and optional stress scaling (original scenario is never mutated)."""
    if stress_multiplier <= 0:
        raise ValueError("stress_multiplier must be positive")
    protected = set(protected_segments)
    out = copy.deepcopy(scenario)
    new_impacts = []
    upgraded_to_closed = 0
    for imp in out.get("edge_impacts", []):
        seg = imp["physical_segment_id"]
        if seg in protected:
            continue  # hardened / elevated by municipal mitigation -> remains open
        item = dict(imp)
        if item["status"] == "slow" and stress_multiplier != 1.0:
            base_m = float(item.get("multiplier") or 1.0)
            scaled = round(1.0 + (base_m - 1.0) * stress_multiplier, 4)
            if scaled >= close_slow_at_multiplier:
                item["status"] = "closed"
                item["multiplier"] = None
                item["reason"] = f"{item.get('reason', 'slow')} [stres {stress_multiplier:g}x -> kapalı]"
                upgraded_to_closed += 1
            else:
                item["multiplier"] = max(1.0, scaled)
                item["reason"] = f"{item.get('reason', 'slow')} [stres {stress_multiplier:g}x]"
        new_impacts.append(item)
    out["edge_impacts"] = new_impacts
    if protect_hospitals:
        out["disabled_facility_ids"] = []
        out["facility_impacts"] = []
    notes = list(out.get("assumptions") or [])
    if protected:
        notes.append(f"Belediye önlemi (SCENARIO): {len(protected)} segment/köprü güçlendirildi ve açık tutuldu.")
    if protect_hospitals:
        notes.append("Belediye önlemi (SCENARIO): hastane taşkın bariyeri/yedek güç ile hizmette tutuldu.")
    if stress_multiplier != 1.0:
        notes.append(
            f"Stres testi ({stress_multiplier:g}x, SCENARIO): hidrolik taşkın modeli değildir; "
            f"yavaşlayan yol çarpanı ölçeklendi ({upgraded_to_closed} kenar kapanma eşiğine geçti)."
        )
    out["assumptions"] = notes
    out["scenario_id"] = f"{scenario['scenario_id']}_whatif"
    return out


def flood_whatif(
    city,
    scenario: dict[str, Any],
    *,
    protected_segments: tuple[str, ...] | list[str] = (),
    protect_hospitals: bool = False,
    stress_multiplier: float = 1.0,
    stress_scenario: dict[str, Any] | None = None,
    threshold_s: float = 600.0,
    budget_units: float = 0.0,
    grouping: str = "segment",
) -> dict[str, Any]:
    """Compare 'no mitigation' vs 'with municipal mitigation' under a baseline
    or stressed flood scenario (optionally plus post-disaster recovery plan)."""
    base_sc = stress_scenario if stress_scenario is not None else scenario
    eff_mult = 1.0 if stress_scenario is not None else stress_multiplier

    sc_unmit = apply_flood_whatif_scenario(base_sc, stress_multiplier=eff_mult)
    sc_mit = apply_flood_whatif_scenario(
        base_sc,
        protected_segments=protected_segments,
        protect_hospitals=protect_hospitals,
        stress_multiplier=eff_mult,
    )

    st_unmit = prepare_flood(
        city, city.drive, sc_unmit["edge_impacts"], threshold_s,
        disabled_facility_ids=sc_unmit.get("disabled_facility_ids") or (),
    )
    st_mit = prepare_flood(
        city, city.drive, sc_mit["edge_impacts"], threshold_s,
        disabled_facility_ids=sc_mit.get("disabled_facility_ids") or (),
    )

    before_pop = float(st_unmit.before["accessible_pop_est"])
    unmit_pop = float(st_unmit.disrupted["accessible_pop_est"])
    mit_pop = float(st_mit.disrupted["accessible_pop_est"])

    recovery_plan = None
    after_recovery_pop = mit_pop
    recovery_steps: list[dict[str, Any]] = []
    if budget_units > 0 and sc_mit["edge_impacts"]:
        res = plan(city, sc_mit, budget_units=budget_units, threshold_s=threshold_s, grouping=grouping)
        after_recovery_pop = float(res["after"]["accessible_pop_est"])
        recovery_steps = res.get("steps", [])
        recovery_plan = {
            "budget_units": res["budget_units"],
            "spent_units": res["spent_units"],
            "after_accessible_pop_est": after_recovery_pop,
            "recovery_gain_pop_est": round(after_recovery_pop - mit_pop, 1),
            "steps": recovery_steps,
        }

    return {
        "kind": "SCENARIO",
        "source_kinds": sorted(set(st_unmit.before.get("source_kinds", [])) | {"SCENARIO"}),
        "scenario_id": base_sc["scenario_id"],
        "threshold_min": round(threshold_s / 60.0, 2),
        "stress_multiplier": stress_multiplier,
        "external_stress_scenario": stress_scenario is not None,
        "protected_segments": sorted(set(protected_segments)),
        "protect_hospitals": bool(protect_hospitals),
        "before_accessible_pop_est": round(before_pop, 1),
        "no_mitigation": {
            "accessible_pop_est": round(unmit_pop, 1),
            "loss_pop_est": round(before_pop - unmit_pop, 1),
            "disabled_facility_ids": list(sc_unmit.get("disabled_facility_ids") or []),
            "closed_segments": len(st_unmit.candidate_costs),
        },
        "with_mitigation": {
            "accessible_pop_est": round(mit_pop, 1),
            "residual_loss_pop_est": round(before_pop - mit_pop, 1),
            "disabled_facility_ids": list(sc_mit.get("disabled_facility_ids") or []),
            "closed_segments": len(st_mit.candidate_costs),
        },
        "mitigation_protected_pop_est": round(mit_pop - unmit_pop, 1),
        "recovery_plan": recovery_plan,
        "disclaimer": (
            "Senaryo stres testidir; hidrolik taşkın yayılım modeli değildir. "
            "Sayılar 'senaryoda ek erişim korunan/kazanan tahmini nüfus'tur; kurtarılan kişi değildir."
        ),
    }


def drought_whatif(
    rainfall: dict[str, Any],
    levels: dict[str, Any] | None = None,
    *,
    rain_multiplier: float = 1.0,
    tail_months: int = 24,
    fill_shift_pct: float = 0.0,
    use_timesfm: bool = False,
    horizon: int = 12,
) -> dict[str, Any]:
    """Compare baseline drought indicators vs a rainfall / storage stress scenario.

    Scales the last ``tail_months`` of rainfall by ``rain_multiplier`` (e.g.
    0.5x severe drought, 2.0x twice-normal rain) and optionally shifts the recent
    reservoir fill trajectory proportionally (sensitivity proxy, NOT a hydrological
    catchment model).
    """
    if rain_multiplier <= 0:
        raise ValueError("rain_multiplier must be positive")
    base = drought_status(rainfall, levels, use_timesfm=use_timesfm, horizon=horizon)

    st_rain = copy.deepcopy(rainfall)
    rows = st_rain["rows"]
    cut = max(0, len(rows) - tail_months)
    for r in rows[cut:]:
        r["precip_mm"] = round(float(r["precip_mm"]) * rain_multiplier, 2)
    st_rain["kind"] = "SCENARIO"

    st_levels = None
    if levels is not None:
        st_levels = copy.deepcopy(levels)
        lrows = st_levels["rows"]
        lcut = max(0, len(lrows) - tail_months)
        # Illustrative sensitivity: wet/dry anomaly gradually shifts recent storage + explicit fill_shift_pct
        n_tail = max(1, len(lrows) - lcut)
        rain_effect = (rain_multiplier - 1.0) * 18.0  # +18 pp at 2x rain, -9 pp at 0.5x rain (sensitivity proxy)
        for idx, r in enumerate(lrows[lcut:], start=1):
            ramp = idx / n_tail
            v = float(r["fill_pct"]) + ramp * (rain_effect + fill_shift_pct)
            r["fill_pct"] = round(min(100.0, max(0.0, v)), 2)
        st_levels["kind"] = "SCENARIO"

    stressed = drought_status(st_rain, st_levels, use_timesfm=use_timesfm, horizon=horizon)
    return {
        "kind": "SCENARIO",
        "rain_multiplier": rain_multiplier,
        "tail_months": tail_months,
        "fill_shift_pct": fill_shift_pct,
        "baseline": {
            "readiness": base.get("readiness"),
            "spi_3": (base.get("spi") or {}).get("spi_3"),
            "category_3": (base.get("spi") or {}).get("category_3"),
            "current_fill_pct": base.get("current_fill_pct"),
            "current_level": base.get("current_level"),
            "alarm_status": base.get("alarm_status"),
        },
        "stressed": {
            "readiness": stressed.get("readiness"),
            "spi_3": (stressed.get("spi") or {}).get("spi_3"),
            "category_3": (stressed.get("spi") or {}).get("category_3"),
            "current_fill_pct": stressed.get("current_fill_pct"),
            "current_level": stressed.get("current_level"),
            "alarm_status": stressed.get("alarm_status"),
        },
        "stressed_status_full": stressed,
        "disclaimer": (
            "Senaryo duyarlılık/stres testidir; hidrolojik havza veya su şebekesi modeli değildir. "
            "Baraj doluluğu tahmini su kesintisi tarihi değildir."
        ),
    }


def earthquake_whatif(
    city,
    eq_scenario: dict[str, Any],
    *,
    magnitude_delta: float = 0.0,
    harden_bridges: bool = False,
    protect_hospitals: bool = False,
    realizations: int = 10,
    threshold_s: float = 600.0,
    budget_units: float = 5.0,
    seed: int = 42,
    building_exposure: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compare unmitigated vs retrofitted (bridges hardened / hospitals protected)
    under an expected or stronger-than-expected earthquake magnitude."""
    stressed_eq = copy.deepcopy(eq_scenario)
    stressed_eq["magnitude"] = round(min(9.5, max(3.0, float(eq_scenario["magnitude"]) + magnitude_delta)), 2)

    sim_unmit = simulate(city, stressed_eq, realizations=realizations, seed=seed, building_exposure=building_exposure)
    res_unmit = plan_robust(city, sim_unmit, budget_units=budget_units, threshold_s=threshold_s)

    mit_eq = copy.deepcopy(stressed_eq)
    if protect_hospitals:
        mit_eq["disabled_facility_ids"] = []
    sim_mit = simulate(city, mit_eq, realizations=realizations, seed=seed, building_exposure=building_exposure)
    if harden_bridges:
        bridge_segs = {
            d["physical_segment_id"]
            for *_, d in city.drive.edges(keys=True, data=True)
            if str(d.get("bridge", "")).lower() not in ("", "no", "none", "nan", "false")
            or str(d.get("tunnel", "")).lower() not in ("", "no", "none", "nan", "false")
        }
        for sc in sim_mit["scenarios"]:
            sc["edge_impacts"] = [e for e in sc["edge_impacts"] if e["physical_segment_id"] not in bridge_segs]
    res_mit = plan_robust(city, sim_mit, budget_units=budget_units, threshold_s=threshold_s)

    before_pop = float(res_unmit["before"]["accessible_pop_est"])
    unmit_pop = float(res_unmit["disrupted"]["accessible_pop_est"])
    mit_pop = float(res_mit["disrupted"]["accessible_pop_est"])
    return {
        "kind": "SCENARIO",
        "scenario_id": stressed_eq["id"],
        "magnitude": stressed_eq["magnitude"],
        "magnitude_delta": magnitude_delta,
        "harden_bridges": harden_bridges,
        "protect_hospitals": protect_hospitals,
        "before_accessible_pop_est": round(before_pop, 1),
        "no_mitigation": {
            "disrupted_pop_est": round(unmit_pop, 1),
            "loss_pop_est": round(before_pop - unmit_pop, 1),
            "after_plan_pop_est": round(float(res_unmit["after"]["accessible_pop_est"]), 1),
        },
        "with_mitigation": {
            "disrupted_pop_est": round(mit_pop, 1),
            "residual_loss_pop_est": round(before_pop - mit_pop, 1),
            "after_plan_pop_est": round(float(res_mit["after"]["accessible_pop_est"]), 1),
            "steps": res_mit.get("steps", []),
        },
        "mitigation_protected_pop_est": round(mit_pop - unmit_pop, 1),
        "disclaimer": (
            "Deprem tahmini değildir; 'olursa' senaryo stres testidir. "
            "GMPE ve kırılganlık katsayıları gösterim amaçlıdır, kalibre değildir."
        ),
    }
