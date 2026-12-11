"""SimPy discrete-event simulation for Below Eight (ColdTwin)."""

from __future__ import annotations

import math
import random
from typing import Any

import simpy

from coldtwin.config import ColdTwinParams, get_params
from coldtwin.models import (
    ColdBox,
    Consignment,
    DistrictNetwork,
    Node,
    Route,
    Scenario,
    Vehicle,
)
from coldtwin.network import build_seeded_network, shortest_route_plan
from coldtwin.scenarios import apply_active_scenarios_to_network
from coldtwin.thermal import estimate_remaining_hold_time, is_excursion, step_thermal


def ambient_at_time(
    base_temp: float, time_min: float, params: ColdTwinParams
) -> float:
    """Smooth daytime warming curve peaking around mid-shift."""
    amp = params.simulation.ambient_diurnal_amp_c
    phase = (time_min / max(1.0, params.simulation.max_sim_minutes)) * math.pi
    return round(base_temp + amp * math.sin(phase), 3)


def vehicle_ambient(
    vehicle: Vehicle,
    nodes_by_id: dict[str, Node],
    routes_by_pair: dict[tuple[str, str], Route],
) -> float:
    """Interpolated ambient temperature at vehicle's current position."""
    curr = nodes_by_id[vehicle.current_node_id]
    if vehicle.route_index + 1 < len(vehicle.route_plan):
        nxt = nodes_by_id[vehicle.route_plan[vehicle.route_index + 1]]
        route = routes_by_pair.get((curr.id, nxt.id))
        if route and route.distance_km > 0:
            frac = min(1.0, vehicle.progress_on_leg_km / route.distance_km)
            return curr.ambient_temp_c * (1.0 - frac) + nxt.ambient_temp_c * frac
    return curr.ambient_temp_c


def step_simulation_tick(
    network: DistrictNetwork,
    scenarios: list[Scenario],
    base_node_offsets: dict[str, float],
    sim_time_min: float,
    dt: float,
    params: ColdTwinParams,
    nodes_by_id: dict[str, Node],
    boxes_by_id: dict[str, ColdBox],
    vehicles_by_id: dict[str, Vehicle],
    cons_by_veh: dict[str, Consignment],
    routes_by_pair: dict[tuple[str, str], Route],
    rng: random.Random | None = None,
    lid_open_prob_per_hour: float = 0.0,
    event_log: list[dict[str, Any]] | None = None,
) -> tuple[float, float]:
    """Advance network thermal, scenario, and vehicle states by one tick dt.

    Returns (added_vehicle_km, added_hub_cold_hours).
    """
    base_ambient = {
        nid: ambient_at_time(
            params.simulation.ambient_base_c + offset, sim_time_min, params
        )
        for nid, offset in base_node_offsets.items()
    }
    apply_active_scenarios_to_network(
        network=network,
        scenarios=scenarios,
        sim_time_min=sim_time_min,
        base_ambient_by_node=base_ambient,
    )

    added_hub_hours = 0.0
    any_active_transit = any(c.status == "in_transit" for c in network.consignments)
    if any_active_transit:
        for node in network.nodes:
            if node.type == "hub" and node.has_cold_store and node.cold_store_active:
                added_hub_hours += dt / 60.0

    prob_per_step = (
        1.0 - (1.0 - lid_open_prob_per_hour) ** (dt / 60.0)
        if rng is not None and lid_open_prob_per_hour > 0.0
        else 0.0
    )

    for cons in network.consignments:
        if cons.status in ("delivered", "spoiled"):
            continue

        box = boxes_by_id[cons.cold_box_id]
        veh = vehicles_by_id[cons.vehicle_id]
        curr_node = nodes_by_id[veh.current_node_id]

        if (
            cons.status == "at_hub_cold_store"
            and curr_node.has_cold_store
            and curr_node.cold_store_active
        ):
            alpha = 1.0 - math.exp(-params.thermal.coolant_pull_rate * dt)
            box.internal_temp = round(
                box.internal_temp
                + alpha * (params.thermal.coolant_hold_temp_c - box.internal_temp),
                4,
            )
            continue

        ambient = vehicle_ambient(veh, nodes_by_id, routes_by_pair)
        lid_opened = (rng.random() < prob_per_step) if prob_per_step > 0.0 and rng is not None else False
        step_thermal(
            box=box,
            ambient_temp_c=ambient,
            dt_min=dt,
            params=params,
            lid_opened=lid_opened,
        )
        if lid_opened and event_log is not None:
            event_log.append(
                {
                    "time_min": round(sim_time_min, 2),
                    "type": "lid_open",
                    "box_id": box.id,
                    "consignment_id": cons.id,
                }
            )

        if is_excursion(box, params) and not cons.spoiled:
            cons.spoiled = True
            cons.status = "spoiled"
            if event_log is not None:
                event_log.append(
                    {
                        "time_min": round(sim_time_min, 2),
                        "type": "excursion",
                        "box_id": box.id,
                        "consignment_id": cons.id,
                        "temp_c": box.internal_temp,
                    }
                )

    added_km = 0.0
    next_time = sim_time_min + dt
    for vehicle in network.vehicles:
        if vehicle.status in ("arrived", "transferred"):
            continue
        cons = cons_by_veh.get(vehicle.id)

        if vehicle.route_index + 1 >= len(vehicle.route_plan):
            if cons and vehicle.current_node_id == cons.destination:
                vehicle.status = "arrived"
                if cons.status == "in_transit" and not cons.spoiled:
                    cons.status = "delivered"
                    cons.delivered_at_min = round(next_time, 2)
            else:
                # Reached a non-destination stop (e.g., hub with failed cold store).
                vehicle.status = "delayed"
            continue

        u = vehicle.route_plan[vehicle.route_index]
        v = vehicle.route_plan[vehicle.route_index + 1]
        route = routes_by_pair.get((u, v))
        if route is None or route.blocked or route.effective_speed_kmh() <= 0.0:
            vehicle.status = "delayed"
            continue

        speed_kmh = route.effective_speed_kmh()
        if vehicle.speed_override_kmh is not None and not route.blocked:
            quality_factor = max(0.25, route.road_quality)
            speed_kmh = max(
                speed_kmh,
                (vehicle.speed_override_kmh * quality_factor) / route.delay_multiplier,
            )

        remaining_km = max(0.0, route.distance_km - vehicle.progress_on_leg_km)
        step_km = min(remaining_km, speed_kmh * (dt / 60.0))
        vehicle.progress_on_leg_km = round(vehicle.progress_on_leg_km + step_km, 4)
        added_km += step_km
        vehicle.status = "delayed" if route.delay_multiplier > 1.0 else "en_route"

        if vehicle.progress_on_leg_km >= route.distance_km - 1e-6:
            vehicle.route_index += 1
            vehicle.current_node_id = v
            vehicle.progress_on_leg_km = 0.0

            # Coolant recharge stop at an active hub when resequenced.
            if (
                vehicle.refresh_coolant_at_hub_id == v
                and nodes_by_id[v].has_cold_store
                and nodes_by_id[v].cold_store_active
                and cons is not None
                and not cons.spoiled
            ):
                box = boxes_by_id[cons.cold_box_id]
                box.coolant_remaining = box.coolant_capacity
                box.internal_temp = params.thermal.coolant_hold_temp_c
                vehicle.refresh_coolant_at_hub_id = None

            # Safe hub transfer if targeted by transfer_to_hub action.
            if vehicle.target_hub_id == v and cons is not None:
                hub_node = nodes_by_id[v]
                if (
                    hub_node.has_cold_store
                    and hub_node.cold_store_active
                    and not cons.spoiled
                ):
                    vehicle.status = "transferred"
                    cons.status = "at_hub_cold_store"
                    cons.staged_at_min = round(next_time, 2)
                    if event_log is not None:
                        event_log.append(
                            {
                                "time_min": round(next_time, 2),
                                "type": "transferred_to_hub",
                                "consignment_id": cons.id,
                                "hub_id": v,
                            }
                        )
                    continue

            if cons and v == cons.destination:
                vehicle.status = "arrived"
                if not cons.spoiled and cons.status == "in_transit":
                    cons.status = "delivered"
                    cons.delivered_at_min = round(next_time, 2)
                    if event_log is not None:
                        event_log.append(
                            {
                                "time_min": round(next_time, 2),
                                "type": "delivered",
                                "consignment_id": cons.id,
                                "destination": cons.destination,
                            }
                        )

    return added_km, added_hub_hours


def compute_simulation_metrics(
    network: DistrictNetwork,
    sim_time_min: float,
    total_vehicle_km: float,
    total_hub_cold_hours: float,
    backup_dispatches: int,
    params: ColdTwinParams,
) -> dict[str, float | int]:
    """Compute operational, spoilage, delay, and CO2 metrics from network state."""
    delivered_doses = sum(
        c.doses for c in network.consignments if c.status == "delivered"
    )
    preserved_doses = sum(
        c.doses
        for c in network.consignments
        if not c.spoiled and c.status in ("delivered", "at_hub_cold_store")
    )
    spoiled_doses = sum(c.doses for c in network.consignments if c.spoiled)
    spoilage_events = sum(1 for c in network.consignments if c.spoiled)

    vehicles_by_id = {v.id: v for v in network.vehicles}
    total_delay_min = 0.0
    for c in network.consignments:
        if c.delivered_at_min is not None:
            total_delay_min += max(0.0, c.delivered_at_min - c.planned_eta_min)
        elif c.status == "at_hub_cold_store" and c.staged_at_min is not None:
            veh = vehicles_by_id[c.vehicle_id]
            res = shortest_route_plan(network.routes, veh.current_node_id, c.destination)
            rem_eta = res[1] if res is not None else 45.0
            projected = (
                c.staged_at_min + params.simulation.transfer_overhead_min + rem_eta
            )
            total_delay_min += max(0.0, projected - c.planned_eta_min)
        elif c.status == "in_transit":
            total_delay_min += max(0.0, sim_time_min - c.planned_eta_min)
        elif c.status == "spoiled":
            total_delay_min += max(
                0.0, params.simulation.max_sim_minutes - c.planned_eta_min
            )

    total_co2_kg = (
        total_vehicle_km * params.co2.diesel_van_kg_per_km
        + total_hub_cold_hours * params.co2.hub_cold_store_kg_per_hour
        + backup_dispatches * params.co2.backup_dispatch_penalty_kg
    )
    co2_denom = preserved_doses if preserved_doses > 0 else delivered_doses
    co2_per_dose = total_co2_kg / co2_denom if co2_denom > 0 else total_co2_kg
    return {
        "sim_time_min": round(sim_time_min, 2),
        "delivered_doses": delivered_doses,
        "preserved_doses": preserved_doses,
        "spoiled_doses": spoiled_doses,
        "spoilage_events": spoilage_events,
        "total_delay_min": round(total_delay_min, 2),
        "total_vehicle_km": round(total_vehicle_km, 2),
        "total_co2_kg": round(total_co2_kg, 3),
        "co2_per_delivered_dose": round(co2_per_dose, 5),
    }


class ColdTwinSimulation:
    """SimPy discrete-event simulation of last-mile vaccine deliveries."""

    def __init__(
        self,
        network: DistrictNetwork | None = None,
        seed: int | None = None,
        params: ColdTwinParams | None = None,
        lid_open_prob_per_hour: float = 0.25,
        scenarios: list[Scenario] | None = None,
        ambient_jitter_c: float = 0.0,
    ) -> None:
        self.params: ColdTwinParams = params or get_params()
        self.network: DistrictNetwork = (
            network.model_copy(deep=True)
            if network is not None
            else build_seeded_network(seed=seed, params=self.params)
        )
        self.seed = self.network.seed if seed is None else seed
        self.rng = random.Random(self.seed + 1009)
        self.lid_open_prob_per_hour = lid_open_prob_per_hour
        self.ambient_jitter_c = ambient_jitter_c
        self.scenarios: list[Scenario] = [
            s.model_copy(deep=True) for s in (scenarios or [])
        ]

        self.env = simpy.Environment()
        self.total_vehicle_km: float = 0.0
        self.total_hub_cold_hours: float = 0.0
        self.backup_dispatches: int = 0
        self.event_log: list[dict[str, Any]] = []

        self._nodes_by_id: dict[str, Node] = {n.id: n for n in self.network.nodes}
        self._nominal_node_offsets: dict[str, float] = {
            n.id: n.ambient_temp_c - self.params.simulation.ambient_base_c
            for n in self.network.nodes
        }
        self._base_node_offsets: dict[str, float] = {
            nid: off + ambient_jitter_c
            for nid, off in self._nominal_node_offsets.items()
        }
        self._boxes_by_id: dict[str, ColdBox] = {
            b.id: b for b in self.network.cold_boxes
        }
        self._vehicles_by_id: dict[str, Vehicle] = {
            v.id: v for v in self.network.vehicles
        }
        self._cons_by_veh: dict[str, Consignment] = {
            c.vehicle_id: c for c in self.network.consignments
        }
        self._routes_by_pair: dict[tuple[str, str], Route] = {
            (r.from_node, r.to_node): r for r in self.network.routes
        }

        self._sync_scenarios(0.0)
        self.env.process(self._tick_loop())

    def _sync_scenarios(self, sim_time_min: float) -> None:
        base_ambient = {
            nid: ambient_at_time(
                self.params.simulation.ambient_base_c + offset,
                sim_time_min,
                self.params,
            )
            for nid, offset in self._base_node_offsets.items()
        }
        apply_active_scenarios_to_network(
            network=self.network,
            scenarios=self.scenarios,
            sim_time_min=sim_time_min,
            base_ambient_by_node=base_ambient,
        )

    def inject_scenario(self, scenario: Scenario) -> None:
        """Add a disruption scenario and immediately sync state at current sim time."""
        self.scenarios.append(scenario.model_copy(deep=True))
        t = float(self.env.now)
        self._sync_scenarios(t)
        self.event_log.append(
            {
                "time_min": round(t, 2),
                "type": "scenario_injected",
                "scenario_id": scenario.id,
                "scenario_type": scenario.type,
                "target": scenario.target,
                "severity": scenario.severity,
            }
        )

    def _tick_loop(self) -> simpy.events.Event:
        dt = self.params.simulation.dt_minutes
        while True:
            if self.all_finished():
                yield self.env.timeout(dt)
                continue
            t = float(self.env.now)
            added_km, added_hub_h = step_simulation_tick(
                network=self.network,
                scenarios=self.scenarios,
                base_node_offsets=self._base_node_offsets,
                sim_time_min=t,
                dt=dt,
                params=self.params,
                nodes_by_id=self._nodes_by_id,
                boxes_by_id=self._boxes_by_id,
                vehicles_by_id=self._vehicles_by_id,
                cons_by_veh=self._cons_by_veh,
                routes_by_pair=self._routes_by_pair,
                rng=self.rng,
                lid_open_prob_per_hour=self.lid_open_prob_per_hour,
                event_log=self.event_log,
            )
            self.total_vehicle_km += added_km
            self.total_hub_cold_hours += added_hub_h
            yield self.env.timeout(dt)

    def run(self, until_min: float | None = None) -> None:
        """Advance the SimPy simulation until until_min."""
        target = (
            self.params.simulation.max_sim_minutes
            if until_min is None
            else until_min
        )
        if target > float(self.env.now):
            self.env.run(until=target)

    def step(self, delta_min: float | None = None) -> None:
        """Advance the simulation by delta_min minutes."""
        dt = self.params.simulation.dt_minutes if delta_min is None else delta_min
        self.run(until_min=float(self.env.now) + dt)

    def all_finished(self) -> bool:
        """Return True if every consignment is delivered, spoiled, or safely stored."""
        return all(c.status != "in_transit" for c in self.network.consignments)

    def get_vehicle_position(self, vehicle_id: str) -> tuple[float, float]:
        """Return interpolated (lat, lng) for a vehicle along its current leg."""
        veh = self._vehicles_by_id[vehicle_id]
        curr = self._nodes_by_id[veh.current_node_id]
        if veh.route_index + 1 < len(veh.route_plan):
            nxt = self._nodes_by_id[veh.route_plan[veh.route_index + 1]]
            route = self._routes_by_pair.get((curr.id, nxt.id))
            if route and route.distance_km > 0:
                frac = max(0.0, min(1.0, veh.progress_on_leg_km / route.distance_km))
                return (
                    round(curr.lat + (nxt.lat - curr.lat) * frac, 6),
                    round(curr.lng + (nxt.lng - curr.lng) * frac, 6),
                )
        return (curr.lat, curr.lng)

    def get_hold_times(self) -> dict[str, float]:
        """Return current thermal remaining_hold_time (min) per consignment."""
        hold_times: dict[str, float] = {}
        for cons in self.network.consignments:
            box = self._boxes_by_id[cons.cold_box_id]
            veh = self._vehicles_by_id[cons.vehicle_id]
            curr_node = self._nodes_by_id[veh.current_node_id]
            if (
                cons.status == "at_hub_cold_store"
                and curr_node.has_cold_store
                and curr_node.cold_store_active
            ):
                hold_times[cons.id] = self.params.prediction.max_horizon_minutes
            else:
                ambient = vehicle_ambient(veh, self._nodes_by_id, self._routes_by_pair)
                hold_times[cons.id] = estimate_remaining_hold_time(
                    box, ambient, params=self.params
                )
        return hold_times

    def get_metrics(self) -> dict[str, float | int]:
        """Compute summary operational, spoilage, delay, and CO2 metrics."""
        return compute_simulation_metrics(
            network=self.network,
            sim_time_min=float(self.env.now),
            total_vehicle_km=self.total_vehicle_km,
            total_hub_cold_hours=self.total_hub_cold_hours,
            backup_dispatches=self.backup_dispatches,
            params=self.params,
        )
