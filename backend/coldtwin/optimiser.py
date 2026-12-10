"""Candidate action generation, fast-forward evaluation, and ranking optimiser."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from coldtwin.config import ColdTwinParams, get_params
from coldtwin.models import Scenario
from coldtwin.network import shortest_route_plan
from coldtwin.scenarios import apply_active_scenarios_to_network
from coldtwin.simulation import ambient_at_time, vehicle_ambient
from coldtwin.snapshot import ActionSpec, SimulationSnapshot, fast_forward
from coldtwin.thermal import estimate_remaining_hold_time


class CandidateEvaluation(BaseModel):
    """Scored candidate intervention returned by the digital-twin optimiser."""

    rank: int = 0
    action: ActionSpec
    doses_saved: int
    delay_added_min: float
    co2_change_kg: float
    weighted_score: float
    projected_metrics: dict[str, float | int]


def compute_weighted_score(
    doses_saved: int,
    delay_added_min: float,
    co2_change_kg: float,
    params: ColdTwinParams,
) -> float:
    """Compute weighted multi-objective score using config/params.yaml weights."""
    w = params.optimiser
    score = (
        w.w_doses_saved * doses_saved
        - w.w_delay_min * delay_added_min
        - w.w_co2_kg * co2_change_kg
    )
    return round(score, 3)


def _describe_action(
    action_type: str, cons_id: str, dest: str, hub_id: str | None = None
) -> str:
    if action_type == "reroute":
        return f"Reroute {cons_id} ({dest}) along fastest unblocked road"
    if action_type == "transfer_to_hub":
        return f"Transfer {cons_id} ({dest}) to {hub_id} cold store"
    if action_type == "resequence":
        return f"Re-sequence {cons_id} ({dest}) via {hub_id} for ice-pack recharge"
    if action_type == "dispatch_backup":
        return f"Dispatch dedicated backup van from DEPOT_01 for {cons_id} ({dest})"
    return "Do nothing (baseline)"


def generate_candidate_actions(
    snapshot: SimulationSnapshot,
    extra_scenario: Scenario | None = None,
    params: ColdTwinParams | None = None,
    max_consignments: int = 3,
) -> list[ActionSpec]:
    """Generate plausible candidate actions for the most at-risk in-transit consignments."""
    cfg = params or get_params()
    net = snapshot.network.model_copy(deep=True)
    scenarios = [s.model_copy(deep=True) for s in snapshot.scenarios]
    if extra_scenario is not None:
        scenarios.append(extra_scenario.model_copy(deep=True))

    base_ambient = {
        nid: ambient_at_time(
            cfg.simulation.ambient_base_c + offset, snapshot.sim_time_min, cfg
        )
        for nid, offset in snapshot.base_node_offsets.items()
    }
    apply_active_scenarios_to_network(net, scenarios, snapshot.sim_time_min, base_ambient)

    nodes_by_id = {n.id: n for n in net.nodes}
    boxes_by_id = {b.id: b for b in net.cold_boxes}
    vehicles_by_id = {v.id: v for v in net.vehicles}
    routes_by_pair = {(r.from_node, r.to_node): r for r in net.routes}

    scored_cons: list[tuple[float, str]] = []
    for cons in net.consignments:
        if cons.status != "in_transit":
            continue
        veh = vehicles_by_id[cons.vehicle_id]
        # Skip vehicles already executing an approved hub transfer or backup run.
        if veh.target_hub_id is not None or veh.speed_override_kmh is not None:
            continue
        box = boxes_by_id[cons.cold_box_id]
        ambient = vehicle_ambient(veh, nodes_by_id, routes_by_pair)
        hold_min = estimate_remaining_hold_time(box, ambient, params=cfg)

        route_disrupted = False
        for idx in range(veh.route_index, len(veh.route_plan) - 1):
            leg = routes_by_pair.get((veh.route_plan[idx], veh.route_plan[idx + 1]))
            if leg is not None and (leg.blocked or leg.delay_multiplier > 1.1):
                route_disrupted = True
                break

        # Lower priority number = more urgent.
        priority = hold_min - (120.0 if route_disrupted else 0.0)
        scored_cons.append((priority, cons.id))

    scored_cons.sort(key=lambda item: item[0])
    selected_ids = [cid for _, cid in scored_cons[:max_consignments]]
    cons_map = {c.id: c for c in net.consignments}
    active_hubs = [
        n.id
        for n in net.nodes
        if n.type == "hub" and n.has_cold_store and n.cold_store_active
    ]

    candidates: list[ActionSpec] = []
    for cid in selected_ids:
        cons = cons_map[cid]
        veh = vehicles_by_id[cons.vehicle_id]
        anchor = (
            veh.route_plan[veh.route_index + 1]
            if veh.route_index + 1 < len(veh.route_plan)
            else veh.current_node_id
        )

        # 1. Reroute
        candidates.append(
            ActionSpec(
                action_type="reroute",
                target_consignment_id=cid,
                description=_describe_action("reroute", cid, cons.destination),
            )
        )

        # 2. Transfer to active hub cold store(s)
        for hub_id in active_hubs:
            candidates.append(
                ActionSpec(
                    action_type="transfer_to_hub",
                    target_consignment_id=cid,
                    hub_id=hub_id,
                    description=_describe_action(
                        "transfer_to_hub", cid, cons.destination, hub_id
                    ),
                )
            )

        # 3. Re-sequence via nearest active hub for coolant recharge
        if active_hubs:
            best_hub = min(
                active_hubs,
                key=lambda h: (
                    shortest_route_plan(net.routes, anchor, h) or ([], float("inf"))
                )[1],
            )
            candidates.append(
                ActionSpec(
                    action_type="resequence",
                    target_consignment_id=cid,
                    hub_id=best_hub,
                    description=_describe_action(
                        "resequence", cid, cons.destination, best_hub
                    ),
                )
            )

        # 4. Dispatch backup vehicle from DEPOT_01
        candidates.append(
            ActionSpec(
                action_type="dispatch_backup",
                target_consignment_id=cid,
                description=_describe_action("dispatch_backup", cid, cons.destination),
            )
        )

    return candidates


def recommend_actions(
    snapshot: SimulationSnapshot,
    extra_scenario: Scenario | None = None,
    params: ColdTwinParams | None = None,
    top_k: int = 8,
) -> dict[str, Any]:
    """Fast-forward baseline and candidate actions, score, and return ranked list."""
    cfg = params or get_params()
    baseline_res = fast_forward(
        snapshot=snapshot,
        action=ActionSpec(action_type="none", description="Baseline (no action)"),
        extra_scenario=extra_scenario,
        params=cfg,
    )
    base_metrics = baseline_res["metrics"]

    candidates = generate_candidate_actions(
        snapshot=snapshot,
        extra_scenario=extra_scenario,
        params=cfg,
    )

    evaluated: list[CandidateEvaluation] = []
    for action in candidates:
        res = fast_forward(
            snapshot=snapshot,
            action=action,
            extra_scenario=extra_scenario,
            params=cfg,
        )
        m = res["metrics"]
        doses_saved = int(m["preserved_doses"]) - int(base_metrics["preserved_doses"])
        delay_added = round(
            float(m["total_delay_min"]) - float(base_metrics["total_delay_min"]), 2
        )
        co2_change = round(
            float(m["total_co2_kg"]) - float(base_metrics["total_co2_kg"]), 3
        )
        if doses_saved == 0 and abs(delay_added) < 0.1 and abs(co2_change) < 0.01:
            continue

        score = compute_weighted_score(doses_saved, delay_added, co2_change, cfg)
        evaluated.append(
            CandidateEvaluation(
                action=action,
                doses_saved=doses_saved,
                delay_added_min=delay_added,
                co2_change_kg=co2_change,
                weighted_score=score,
                projected_metrics=m,
            )
        )

    evaluated.sort(
        key=lambda e: (e.weighted_score, e.doses_saved, -e.delay_added_min, -e.co2_change_kg),
        reverse=True,
    )
    ranked = evaluated[:top_k]
    for idx, item in enumerate(ranked, start=1):
        item.rank = idx

    return {
        "baseline_metrics": base_metrics,
        "recommendations": ranked,
    }
