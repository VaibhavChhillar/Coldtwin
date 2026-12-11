"""Dispatch and intervention policies for Below Eight (ColdTwin)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from coldtwin.simulation import ColdTwinSimulation


class Policy(ABC):
    """Interface for operational policies evaluated in the digital twin."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Human-readable policy name."""

    @abstractmethod
    def decide(self, sim: "ColdTwinSimulation") -> None:
        """Inspect current simulation state and optionally apply interventions."""


class BaselinePolicy(Policy):
    """Fixed shortest-route dispatch with no mid-route intervention."""

    @property
    def name(self) -> str:
        return "baseline"

    def decide(self, sim: "ColdTwinSimulation") -> None:
        """Baseline makes no dynamic adjustments after initial dispatch."""
        return None


def _run_causal_optimiser(
    sim: "ColdTwinSimulation",
    at_risk_ids: list[str],
    evaluated_states: set[tuple[Any, ...]],
    extra_tag: tuple[Any, ...] = (),
) -> None:
    from coldtwin.optimiser import recommend_actions
    from coldtwin.snapshot import apply_action_to_simulation, take_snapshot

    t = float(sim.env.now)
    active_scen_ids = tuple(
        sorted(
            s.id
            for s in sim.scenarios
            if s.start_time <= t < (s.start_time + s.duration)
        )
    )
    total_lids = sum(b.lid_open_events for b in sim.network.cold_boxes)
    state_key = (sim.seed, active_scen_ids, tuple(sorted(at_risk_ids)), total_lids, extra_tag)
    if state_key in evaluated_states:
        return None
    evaluated_states.add(state_key)

    # Strictly causal snapshot: never reveal future scenarios or hidden evaluator noise.
    snap = take_snapshot(sim, include_future_scenarios=False)
    out = recommend_actions(snap, params=sim.params, top_k=3)
    recs = out["recommendations"]
    if not recs:
        return None

    best = recs[0]
    if best.doses_saved > 0:
        apply_action_to_simulation(sim, best.action)
    return None


class ReactiveDispatchPolicy(Policy):
    """Reactive baseline: intervenes only after a consignment turns red."""

    def __init__(self) -> None:
        self._evaluated_states: set[tuple[Any, ...]] = set()

    @property
    def name(self) -> str:
        return "reactive"

    def decide(self, sim: "ColdTwinSimulation") -> None:
        from coldtwin.batch import _remaining_route_metrics

        t = float(sim.env.now)
        hold_times = sim.get_hold_times()
        red_ids: list[str] = []
        for cons in sim.network.consignments:
            if cons.status != "in_transit":
                continue
            veh = sim._vehicles_by_id[cons.vehicle_id]
            if veh.target_hub_id is not None or veh.speed_override_kmh is not None:
                continue
            box = sim._boxes_by_id[cons.cold_box_id]
            exp_delay, _ = _remaining_route_metrics(sim, veh.id)
            rem_eta = max(0.0, (cons.planned_eta_min + exp_delay) - t)
            hold_min = hold_times.get(cons.id, 999.0)
            margin = hold_min - rem_eta
            is_red = (
                box.internal_temp > sim.params.thermal.safe_max_c
                or hold_min <= sim.params.prediction.excursion_critical_minutes
                or margin < 0.0
            )
            if is_red:
                red_ids.append(cons.id)

        if not red_ids:
            return None
        return _run_causal_optimiser(sim, red_ids, self._evaluated_states)


class TwinOptimiserPolicy(Policy):
    """Proactive digital-twin policy acting on predicted margin before excursion."""

    def __init__(self, margin_threshold_min: float = 35.0) -> None:
        self.margin_threshold_min = margin_threshold_min
        self._evaluated_states: set[tuple[Any, ...]] = set()

    @property
    def name(self) -> str:
        return "twin_optimiser"

    def decide(self, sim: "ColdTwinSimulation") -> None:
        from coldtwin.batch import _remaining_route_metrics

        t = float(sim.env.now)
        hold_times = sim.get_hold_times()
        at_risk: list[str] = []
        red_ids: list[str] = []
        for cons in sim.network.consignments:
            if cons.status != "in_transit":
                continue
            veh = sim._vehicles_by_id[cons.vehicle_id]
            if veh.target_hub_id is not None or veh.speed_override_kmh is not None:
                continue
            box = sim._boxes_by_id[cons.cold_box_id]
            exp_delay, _ = _remaining_route_metrics(sim, veh.id)
            rem_eta = max(0.0, (cons.planned_eta_min + exp_delay) - t)
            hold_min = hold_times.get(cons.id, 999.0)
            margin = hold_min - rem_eta
            if (
                box.internal_temp > sim.params.thermal.safe_max_c
                or hold_min <= sim.params.prediction.excursion_critical_minutes
                or margin < 0.0
            ):
                red_ids.append(cons.id)
            if margin < self.margin_threshold_min or hold_min <= 60.0:
                at_risk.append(cons.id)

        if not at_risk:
            return None
        return _run_causal_optimiser(
            sim, at_risk, self._evaluated_states, extra_tag=tuple(sorted(red_ids))
        )
