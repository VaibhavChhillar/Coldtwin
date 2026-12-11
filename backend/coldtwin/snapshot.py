"""Snapshot and fast-forward simulation engine (without cloning SimPy)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from coldtwin.config import ColdTwinParams, get_params
from coldtwin.models import (
    ColdBox,
    Consignment,
    DistrictNetwork,
    Route,
    Scenario,
    Vehicle,
)
from coldtwin.network import shortest_route_plan
from coldtwin.scenarios import apply_active_scenarios_to_network
from coldtwin.simulation import (
    ColdTwinSimulation,
    ambient_at_time,
    compute_simulation_metrics,
    step_simulation_tick,
    vehicle_ambient,
)
from coldtwin.thermal import estimate_remaining_hold_time

ActionType = Literal[
    "none",
    "reroute",
    "transfer_to_hub",
    "resequence",
    "dispatch_backup",
    "combined_plan",
]


class ActionSpec(BaseModel):
    """Candidate or approved operational intervention."""

    action_type: ActionType = "none"
    target_consignment_id: str | None = None
    hub_id: str | None = None
    description: str = ""
    sub_actions: list["ActionSpec"] = Field(default_factory=list)


ActionSpec.model_rebuild()


class SimulationSnapshot(BaseModel):
    """Serializable snapshot of mutable digital-twin state."""

    sim_time_min: float
    network: DistrictNetwork
    scenarios: list[Scenario]
    base_node_offsets: dict[str, float]
    total_vehicle_km: float
    total_hub_cold_hours: float
    backup_dispatches: int


def take_snapshot(
    sim: ColdTwinSimulation,
    include_future_scenarios: bool = True,
) -> SimulationSnapshot:
    """Capture a deep copy of simulation state without cloning SimPy internals.

    Set include_future_scenarios=False inside evaluation policies so decisions
    only use disruptions that have already started by sim.env.now.
    """
    now = float(sim.env.now)
    if include_future_scenarios:
        scenarios = [s.model_copy(deep=True) for s in sim.scenarios]
        offsets = dict(sim._base_node_offsets)
    else:
        scenarios = [
            s.model_copy(deep=True)
            for s in sim.scenarios
            if s.start_time <= now
        ]
        offsets = dict(sim._nominal_node_offsets)

    return SimulationSnapshot(
        sim_time_min=now,
        network=sim.network.model_copy(deep=True),
        scenarios=scenarios,
        base_node_offsets=offsets,
        total_vehicle_km=sim.total_vehicle_km,
        total_hub_cold_hours=sim.total_hub_cold_hours,
        backup_dispatches=sim.backup_dispatches,
    )


def _anchor_node_for_replan(
    veh: Vehicle,
    routes_by_pair: dict[tuple[str, str], Route],
) -> tuple[str, bool, float]:
    """Return (anchor_node_id, turned_back, turnaround_km) for replanning a vehicle."""
    if veh.route_index + 1 >= len(veh.route_plan):
        return veh.current_node_id, False, 0.0

    u = veh.route_plan[veh.route_index]
    v = veh.route_plan[veh.route_index + 1]
    leg = routes_by_pair.get((u, v))
    if (
        leg is not None
        and (leg.blocked or leg.delay_multiplier > 1.2)
        and veh.progress_on_leg_km <= 8.0
    ):
        turnaround_km = veh.progress_on_leg_km
        veh.progress_on_leg_km = 0.0
        return u, True, turnaround_km

    return v, False, 0.0


def _splice_tail(
    veh: Vehicle,
    turned_back: bool,
    new_tail: list[str],
) -> None:
    if turned_back:
        prefix = veh.route_plan[: veh.route_index + 1]
    else:
        prefix = veh.route_plan[: veh.route_index + 2]
    veh.route_plan = prefix + new_tail[1:]


def _choose_nearest_active_hub(
    network: DistrictNetwork,
    from_node: str,
    prefer_hub_id: str | None = None,
) -> str | None:
    if prefer_hub_id is not None:
        return prefer_hub_id
    best_hub: str | None = None
    best_eta = float("inf")
    for node in network.nodes:
        if node.type == "hub" and node.has_cold_store and node.cold_store_active:
            res = shortest_route_plan(network.routes, from_node, node.id)
            if res is not None and res[1] < best_eta:
                best_eta = res[1]
                best_hub = node.id
    return best_hub


def apply_action_to_state(
    network: DistrictNetwork,
    action: ActionSpec,
    params: ColdTwinParams,
) -> tuple[float, int]:
    """Apply an ActionSpec to a DistrictNetwork in-place.

    Returns (added_turnaround_km, added_backup_dispatches).
    """
    if action.action_type == "none":
        return 0.0, 0

    if action.action_type == "combined_plan":
        total_km = 0.0
        total_bk = 0
        for sub in action.sub_actions:
            km, bk = apply_action_to_state(network, sub, params)
            total_km += km
            total_bk += bk
        return total_km, total_bk

    if action.target_consignment_id is None:
        return 0.0, 0

    cons_map: dict[str, Consignment] = {c.id: c for c in network.consignments}
    veh_map: dict[str, Vehicle] = {v.id: v for v in network.vehicles}
    routes_by_pair = {(r.from_node, r.to_node): r for r in network.routes}

    cons = cons_map.get(action.target_consignment_id)
    if cons is None or cons.status != "in_transit":
        return 0.0, 0

    veh = veh_map[cons.vehicle_id]
    anchor, turned_back, turnaround_km = _anchor_node_for_replan(veh, routes_by_pair)

    if action.action_type == "reroute":
        res = shortest_route_plan(network.routes, anchor, cons.destination)
        if res is not None:
            _splice_tail(veh, turned_back, res[0])
            veh.target_hub_id = None
            veh.refresh_coolant_at_hub_id = None
        return turnaround_km, 0

    if action.action_type == "transfer_to_hub":
        hub_id = _choose_nearest_active_hub(network, anchor, action.hub_id)
        if hub_id is None:
            return turnaround_km, 0
        if anchor == hub_id and turned_back:
            veh.route_plan = veh.route_plan[: veh.route_index + 1]
            veh.target_hub_id = hub_id
            hub_node = next(n for n in network.nodes if n.id == hub_id)
            if (
                hub_node.has_cold_store
                and hub_node.cold_store_active
                and not cons.spoiled
            ):
                veh.status = "transferred"
                cons.status = "at_hub_cold_store"
            return turnaround_km, 0
        res = shortest_route_plan(network.routes, anchor, hub_id)
        if res is not None:
            _splice_tail(veh, turned_back, res[0])
            veh.target_hub_id = hub_id
            veh.refresh_coolant_at_hub_id = None
        return turnaround_km, 0

    if action.action_type == "resequence":
        hub_id = _choose_nearest_active_hub(network, anchor, action.hub_id)
        if hub_id is None:
            return turnaround_km, 0
        leg1 = shortest_route_plan(network.routes, anchor, hub_id)
        leg2 = shortest_route_plan(network.routes, hub_id, cons.destination)
        if leg1 is not None and leg2 is not None:
            combined = leg1[0] + leg2[0][1:]
            _splice_tail(veh, turned_back, combined)
            veh.target_hub_id = None
            veh.refresh_coolant_at_hub_id = hub_id
        return turnaround_km, 0

    if action.action_type == "dispatch_backup":
        # Dispatch high-priority backup vehicle from the District Depot (DEPOT_01)
        # with fresh conditioned cold box and fast response speed.
        best_origin = "DEPOT_01"
        res = shortest_route_plan(network.routes, best_origin, cons.destination)
        if res is None:
            return 0.0, 0
        best_plan = res[0]

        veh.status = "transferred"
        new_box_id = f"BOX_BK_{cons.id}"
        new_veh_id = f"VEH_BK_{cons.id}"
        network.cold_boxes.append(
            ColdBox(
                id=new_box_id,
                insulation_factor=round(
                    params.thermal.default_insulation_factor * 1.15, 3
                ),
                coolant_capacity=params.thermal.default_coolant_capacity,
                coolant_remaining=params.thermal.default_coolant_capacity,
                internal_temp=params.thermal.initial_box_temp_c,
                lid_open_events=0,
            )
        )
        network.vehicles.append(
            Vehicle(
                id=new_veh_id,
                route_plan=best_plan,
                cold_box_id=new_box_id,
                current_node_id=best_origin,
                route_index=0,
                progress_on_leg_km=0.0,
                status="en_route",
                speed_override_kmh=max(52.0, params.simulation.backup_speed_kmh),
            )
        )
        cons.vehicle_id = new_veh_id
        cons.cold_box_id = new_box_id
        return 0.0, 1

    return 0.0, 0


def apply_action_to_simulation(
    sim: ColdTwinSimulation,
    action: ActionSpec,
) -> None:
    """Apply an approved ActionSpec directly onto a live ColdTwinSimulation."""
    added_km, added_backups = apply_action_to_state(
        network=sim.network,
        action=action,
        params=sim.params,
    )
    sim.total_vehicle_km += added_km
    sim.backup_dispatches += added_backups

    sim._boxes_by_id = {b.id: b for b in sim.network.cold_boxes}
    sim._vehicles_by_id = {v.id: v for v in sim.network.vehicles}
    sim._cons_by_veh = {c.vehicle_id: c for c in sim.network.consignments}
    sim.event_log.append(
        {
            "time_min": round(float(sim.env.now), 2),
            "type": "action_applied",
            "action_type": action.action_type,
            "target_consignment_id": action.target_consignment_id,
            "hub_id": action.hub_id,
            "description": action.description,
        }
    )


def _record_trajectory_point(
    trajectories: dict[str, list[dict[str, float]]],
    net: DistrictNetwork,
    sim_time_min: float,
    nodes_by_id: dict[str, Any],
    boxes_by_id: dict[str, ColdBox],
    vehicles_by_id: dict[str, Vehicle],
    routes_by_pair: dict[tuple[str, str], Route],
    cfg: ColdTwinParams,
) -> None:
    for cons in net.consignments:
        box = boxes_by_id[cons.cold_box_id]
        veh = vehicles_by_id[cons.vehicle_id]
        curr_node = nodes_by_id[veh.current_node_id]
        if (
            cons.status == "at_hub_cold_store"
            and curr_node.has_cold_store
            and curr_node.cold_store_active
        ):
            hold_min = cfg.prediction.max_horizon_minutes
        else:
            ambient = vehicle_ambient(veh, nodes_by_id, routes_by_pair)
            hold_min = estimate_remaining_hold_time(box, ambient, params=cfg)
        coolant_pct = (
            round((box.coolant_remaining / box.coolant_capacity) * 100.0, 1)
            if box.coolant_capacity > 0
            else 0.0
        )
        trajectories.setdefault(cons.id, []).append(
            {
                "time_min": round(sim_time_min, 1),
                "temp_c": round(box.internal_temp, 2),
                "hold_min": round(hold_min, 1),
                "coolant_pct": coolant_pct,
            }
        )


def fast_forward(
    snapshot: SimulationSnapshot,
    action: ActionSpec | None = None,
    extra_scenario: Scenario | None = None,
    until_min: float | None = None,
    params: ColdTwinParams | None = None,
    return_trajectory: bool = False,
    trajectory_interval_min: float = 5.0,
) -> dict[str, Any]:
    """Deterministically fast-forward a snapshot under an optional action and scenario."""
    cfg = params or get_params()
    net = snapshot.network.model_copy(deep=True)
    scenarios = [s.model_copy(deep=True) for s in snapshot.scenarios]
    if extra_scenario is not None:
        scenarios.append(extra_scenario.model_copy(deep=True))

    t = snapshot.sim_time_min
    total_km = snapshot.total_vehicle_km
    total_hub_h = snapshot.total_hub_cold_hours
    backup_dispatches = snapshot.backup_dispatches

    base_ambient = {
        nid: ambient_at_time(cfg.simulation.ambient_base_c + offset, t, cfg)
        for nid, offset in snapshot.base_node_offsets.items()
    }
    apply_active_scenarios_to_network(net, scenarios, t, base_ambient)

    if action is not None and action.action_type != "none":
        added_km, added_backups = apply_action_to_state(net, action, cfg)
        total_km += added_km
        backup_dispatches += added_backups

    nodes_by_id = {n.id: n for n in net.nodes}
    boxes_by_id = {b.id: b for b in net.cold_boxes}
    vehicles_by_id = {v.id: v for v in net.vehicles}
    cons_by_veh = {c.vehicle_id: c for c in net.consignments}
    routes_by_pair = {(r.from_node, r.to_node): r for r in net.routes}

    trajectories: dict[str, list[dict[str, float]]] = {}
    next_sample_t = t
    if return_trajectory:
        _record_trajectory_point(
            trajectories,
            net,
            t,
            nodes_by_id,
            boxes_by_id,
            vehicles_by_id,
            routes_by_pair,
            cfg,
        )
        next_sample_t = t + trajectory_interval_min

    target_t = cfg.simulation.max_sim_minutes if until_min is None else until_min
    dt = cfg.simulation.dt_minutes

    while t < target_t and any(c.status == "in_transit" for c in net.consignments):
        step_dt = min(dt, target_t - t)
        added_km, added_h = step_simulation_tick(
            network=net,
            scenarios=scenarios,
            base_node_offsets=snapshot.base_node_offsets,
            sim_time_min=t,
            dt=step_dt,
            params=cfg,
            nodes_by_id=nodes_by_id,
            boxes_by_id=boxes_by_id,
            vehicles_by_id=vehicles_by_id,
            cons_by_veh=cons_by_veh,
            routes_by_pair=routes_by_pair,
            rng=None,
            lid_open_prob_per_hour=0.0,
            event_log=None,
        )
        total_km += added_km
        total_hub_h += added_h
        t += step_dt

        if return_trajectory and t + 1e-6 >= next_sample_t:
            _record_trajectory_point(
                trajectories,
                net,
                t,
                nodes_by_id,
                boxes_by_id,
                vehicles_by_id,
                routes_by_pair,
                cfg,
            )
            next_sample_t += trajectory_interval_min

    if return_trajectory and (
        not trajectories
        or any(
            abs(pts[-1]["time_min"] - t) > 0.5 for pts in trajectories.values() if pts
        )
    ):
        _record_trajectory_point(
            trajectories,
            net,
            t,
            nodes_by_id,
            boxes_by_id,
            vehicles_by_id,
            routes_by_pair,
            cfg,
        )

    metrics = compute_simulation_metrics(
        network=net,
        sim_time_min=t,
        total_vehicle_km=total_km,
        total_hub_cold_hours=total_hub_h,
        backup_dispatches=backup_dispatches,
        params=cfg,
    )
    out: dict[str, Any] = {
        "metrics": metrics,
        "network": net,
    }
    if return_trajectory:
        out["trajectories"] = trajectories
    return out
