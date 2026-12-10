"""Dispatch and intervention policies for Below Eight (ColdTwin)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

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


class TwinOptimiserPolicy(Policy):
    """Digital-twin policy that fast-forwards candidates and applies top-ranked action."""

    def __init__(self, hold_risk_threshold_min: float = 160.0) -> None:
        self.hold_risk_threshold_min = hold_risk_threshold_min
        self._evaluated_states: set[tuple[int, tuple[str, ...], tuple[str, ...]]] = set()

    @property
    def name(self) -> str:
        return "twin_optimiser"

    def decide(self, sim: "ColdTwinSimulation") -> None:
        from coldtwin.batch import _remaining_route_metrics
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

        # Quick pre-check: intervene only when a vehicle is blocked or thermal margin is tight.
        hold_times = sim.get_hold_times()
        at_risk: list[str] = []
        for cons in sim.network.consignments:
            if cons.status != "in_transit":
                continue
            veh = sim._vehicles_by_id[cons.vehicle_id]
            if veh.target_hub_id is not None or veh.speed_override_kmh is not None:
                continue
            exp_delay, _ = _remaining_route_metrics(sim, veh.id)
            rem_eta = max(0.0, (cons.planned_eta_min + exp_delay) - t)
            hold_min = hold_times.get(cons.id, 999.0)
            margin = hold_min - rem_eta
            if margin < 30.0 or hold_min <= 60.0:
                at_risk.append(cons.id)

        if not at_risk:
            return None

        state_key = (sim.seed, active_scen_ids, tuple(sorted(at_risk)))
        if state_key in self._evaluated_states:
            return None
        self._evaluated_states.add(state_key)

        snap = take_snapshot(sim)
        out = recommend_actions(snap, params=sim.params, top_k=3)
        recs = out["recommendations"]
        if not recs:
            return None

        best = recs[0]
        if best.weighted_score > 0.0 and (
            best.doses_saved > 0 or best.delay_added_min < -5.0
        ):
            apply_action_to_simulation(sim, best.action)
        return None
