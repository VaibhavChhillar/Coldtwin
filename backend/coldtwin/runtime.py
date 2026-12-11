"""Runtime state controller and deterministic demo orchestrator for ColdTwin."""

from __future__ import annotations

import json
import threading
from collections import deque
from typing import Any

from coldtwin.batch import _remaining_route_metrics
from coldtwin.config import PROJECT_ROOT, ColdTwinParams, get_params
from coldtwin.data_provider import SyntheticProvider
from coldtwin.models import Scenario
from coldtwin.network import INDIA_REGIONS, build_seeded_network
from coldtwin.optimiser import recommend_actions
from coldtwin.predictor import TimeToExcursionPredictor
from coldtwin.simulation import ColdTwinSimulation, vehicle_ambient
from coldtwin.snapshot import (
    ActionSpec,
    apply_action_to_simulation,
    fast_forward,
    take_snapshot,
)

RESULTS_JSON_PATH = PROJECT_ROOT / "results" / "results.json"
MAX_HISTORY_POINTS = 240


def _compute_gauge_status(
    spoiled: bool,
    status: str,
    hold_min: float,
    margin_min: float,
    veh_status: str,
    params: ColdTwinParams,
) -> str:
    if spoiled:
        return "red"
    if status in ("delivered", "at_hub_cold_store"):
        return "green"
    if hold_min <= params.prediction.excursion_critical_minutes or margin_min < 0.0:
        return "red"
    if (
        hold_min <= params.prediction.excursion_warning_minutes
        or margin_min < 30.0
        or veh_status == "delayed"
    ):
        return "amber"
    return "green"


class TwinRuntime:
    """Thread-safe manager for the live digital twin simulation and demo mode."""

    def __init__(self, params: ColdTwinParams | None = None) -> None:
        self.params: ColdTwinParams = params or get_params()
        self.lock = threading.RLock()
        self.provider = SyntheticProvider(
            seed=self.params.simulation.seed, params=self.params
        )
        self.predictor = TimeToExcursionPredictor(params=self.params)

        self.running: bool = False
        self.speed_multiplier: float = 2.0
        self.demo_mode: bool = False
        self.demo_disruption_triggered: bool = False
        self.region_id: str = "north_garhwal"
        self._scenario_counter: int = 0
        self._history: deque[dict[str, Any]] = deque(maxlen=MAX_HISTORY_POINTS)
        self._pending_history_deltas: list[dict[str, Any]] = []
        self._disruption_markers: list[dict[str, Any]] = []

        self.sim: ColdTwinSimulation = self._create_sim(
            seed=self.params.simulation.seed, lid_open_prob=0.2
        )
        self._record_history_point()

    def _create_sim(
        self, seed: int, lid_open_prob: float = 0.2
    ) -> ColdTwinSimulation:
        if self.region_id == "north_garhwal":
            net = self.provider.get_network(seed=seed)
        else:
            net = build_seeded_network(
                seed=seed, params=self.params, region_id=self.region_id
            )
        return ColdTwinSimulation(
            network=net,
            seed=seed,
            params=self.params,
            lid_open_prob_per_hour=lid_open_prob,
        )

    def set_region(self, region_id: str) -> dict[str, Any]:
        """Switch active Indian regional corridor and reset simulation cleanly."""
        with self.lock:
            if region_id not in INDIA_REGIONS:
                raise ValueError(f"Unknown region_id: {region_id}")
            self.region_id = region_id
            return self.reset(seed=self.params.simulation.seed, demo_mode=False)

    def list_regions(self) -> list[dict[str, Any]]:
        return [
            {
                "id": rid,
                "label": cfg["label"],
                "center": cfg["center"],
                "ambient_offset_c": cfg["ambient_offset_c"],
            }
            for rid, cfg in INDIA_REGIONS.items()
        ]

    def _record_history_point(self) -> None:
        t = round(float(self.sim.env.now), 1)
        hold_times = self.sim.get_hold_times()
        cons_data: dict[str, dict[str, float]] = {}
        for cons in self.sim.network.consignments:
            box = self.sim._boxes_by_id[cons.cold_box_id]
            coolant_pct = (
                round((box.coolant_remaining / box.coolant_capacity) * 100.0, 1)
                if box.coolant_capacity > 0
                else 0.0
            )
            cons_data[cons.id] = {
                "temp_c": round(box.internal_temp, 2),
                "hold_min": round(hold_times.get(cons.id, 0.0), 1),
                "coolant_pct": coolant_pct,
            }
        point = {"time_min": t, "consignments": cons_data}
        if self._history and abs(self._history[-1]["time_min"] - t) < 0.05:
            self._history[-1] = point
        else:
            self._history.append(point)
            self._pending_history_deltas.append(point)

    def reset(self, seed: int | None = None, demo_mode: bool = False) -> dict[str, Any]:
        """Reset simulation to t=0 with clean baseline state."""
        with self.lock:
            used_seed = self.params.simulation.seed if seed is None else seed
            self.running = False
            self.demo_mode = demo_mode
            self.demo_disruption_triggered = False
            self._scenario_counter = 0
            self._history.clear()
            self._pending_history_deltas.clear()
            self._disruption_markers.clear()
            self.sim = self._create_sim(
                seed=used_seed,
                lid_open_prob=0.0 if demo_mode else 0.2,
            )
            self._record_history_point()
            return self.get_network_state(include_full_history=True)

    def start_demo(self) -> dict[str, Any]:
        """Start deterministic scripted demo from fixed seed=42."""
        with self.lock:
            self.reset(seed=42, demo_mode=True)
            self.speed_multiplier = 5.0
            for target_t in (5.0, 10.0, 15.0):
                self.sim.run(until_min=target_t)
                self._record_history_point()
            self.running = True
            return self.get_network_state(include_full_history=True)

    def trigger_demo_disruption(self) -> dict[str, Any]:
        """Trigger deterministic road washout (R07, R11) + heatwave (area_east)."""
        with self.lock:
            if not self.demo_disruption_triggered:
                t = float(self.sim.env.now)
                for scen in (
                    Scenario(
                        id="DEMO_WASH_R07",
                        type="road_washout",
                        start_time=t,
                        duration=260.0,
                        severity=0.92,
                        target="R07",
                    ),
                    Scenario(
                        id="DEMO_WASH_R11",
                        type="road_washout",
                        start_time=t,
                        duration=260.0,
                        severity=0.82,
                        target="R11",
                    ),
                    Scenario(
                        id="DEMO_HEAT_EAST",
                        type="heatwave",
                        start_time=t,
                        duration=280.0,
                        severity=0.90,
                        target="area_east",
                    ),
                ):
                    self.sim.inject_scenario(scen)
                self._disruption_markers.append(
                    {
                        "time_min": round(t, 1),
                        "label": "Washout (R07/R11) + Heatwave",
                        "type": "demo_disruption",
                    }
                )
                self.demo_disruption_triggered = True
            return self.get_network_state(include_full_history=True)

    def tick(self, delta_min: float | None = None) -> dict[str, Any]:
        """Advance live simulation by delta_min (or speed_multiplier if running)."""
        with self.lock:
            step = self.speed_multiplier if delta_min is None else delta_min
            if self.sim.env.now < self.params.simulation.max_sim_minutes:
                target = min(
                    self.params.simulation.max_sim_minutes,
                    float(self.sim.env.now) + step,
                )
                self.sim.run(until_min=target)
                self._record_history_point()
                if (
                    self.demo_mode
                    and not self.demo_disruption_triggered
                    and float(self.sim.env.now) >= 25.0
                ):
                    self.trigger_demo_disruption()
            return self.get_network_state(include_full_history=False)

    def pop_ws_payload(self) -> dict[str, Any]:
        """Advance if running and return compact WebSocket delta payload."""
        with self.lock:
            if self.running:
                self.tick()
            payload = self.get_network_state(include_full_history=False)
            payload["history_delta"] = list(self._pending_history_deltas)
            self._pending_history_deltas.clear()
            return payload

    def set_control(
        self, running: bool | None = None, speed_multiplier: float | None = None
    ) -> dict[str, Any]:
        with self.lock:
            if running is not None:
                self.running = running
            if speed_multiplier is not None:
                self.speed_multiplier = max(0.5, min(20.0, speed_multiplier))
            return {
                "running": self.running,
                "speed_multiplier": self.speed_multiplier,
                "sim_time_min": round(float(self.sim.env.now), 2),
            }

    def inject_scenario(
        self,
        scen_type: str,
        target: str,
        severity: float = 0.85,
        duration: float = 180.0,
    ) -> dict[str, Any]:
        with self.lock:
            self._scenario_counter += 1
            t = float(self.sim.env.now)
            scen = Scenario(
                id=f"SCEN_LIVE_{self._scenario_counter}",
                type=scen_type,  # type: ignore[arg-type]
                start_time=t,
                duration=duration,
                severity=severity,
                target=target,
            )
            self.sim.inject_scenario(scen)
            self._disruption_markers.append(
                {
                    "time_min": round(t, 1),
                    "label": f"{scen_type.replace('_', ' ')} ({target})",
                    "type": scen_type,
                }
            )
            return self.get_network_state(include_full_history=True)

    def get_predictions(self) -> dict[str, Any]:
        with self.lock:
            preds = self.predictor.predict_simulation(self.sim)
            hold_times = self.sim.get_hold_times()
            items: list[dict[str, Any]] = []
            for cons in self.sim.network.consignments:
                box = self.sim._boxes_by_id[cons.cold_box_id]
                veh = self.sim._vehicles_by_id[cons.vehicle_id]
                p = preds[cons.id]
                hold_min = hold_times[cons.id]
                exp_delay, road_q = _remaining_route_metrics(self.sim, veh.id)
                rem_eta = max(
                    0.0, (cons.planned_eta_min + exp_delay) - float(self.sim.env.now)
                )
                margin_min = hold_min - rem_eta
                gauge = _compute_gauge_status(
                    spoiled=cons.spoiled,
                    status=cons.status,
                    hold_min=hold_min,
                    margin_min=margin_min,
                    veh_status=veh.status,
                    params=self.params,
                )
                items.append(
                    {
                        "consignment_id": cons.id,
                        "destination": cons.destination,
                        "doses": cons.doses,
                        "internal_temp": box.internal_temp,
                        "coolant_remaining": box.coolant_remaining,
                        "coolant_capacity": box.coolant_capacity,
                        "lid_open_events": box.lid_open_events,
                        "predicted_tte_min": p["predicted_tte_min"],
                        "thermal_hold_min": hold_min,
                        "remaining_eta_min": round(rem_eta, 1),
                        "expected_delay_min": exp_delay,
                        "road_quality_ahead": road_q,
                        "gauge_status": gauge,
                        "prediction_source": p["source"],
                    }
                )
            return {
                "sim_time_min": round(float(self.sim.env.now), 2),
                "model_loaded": self.predictor.is_trained_model_loaded,
                "predictions": items,
            }

    def run_whatif(
        self,
        scenario: Scenario | None = None,
        actions: list[ActionSpec] | None = None,
    ) -> dict[str, Any]:
        """Simulate a scenario and optional comparison actions with full trajectories."""
        with self.lock:
            snap = take_snapshot(self.sim)
            base_ff = fast_forward(
                snap,
                action=ActionSpec(action_type="none", description="Do nothing"),
                extra_scenario=scenario,
                params=self.params,
                return_trajectory=True,
            )
            baseline = base_ff["metrics"]

            comparisons: list[dict[str, Any]] = []
            for act in actions or []:
                res = fast_forward(
                    snap,
                    action=act,
                    extra_scenario=scenario,
                    params=self.params,
                    return_trajectory=True,
                )
                m = res["metrics"]
                comparisons.append(
                    {
                        "action": act.model_dump(),
                        "doses_saved": int(m["preserved_doses"])
                        - int(baseline["preserved_doses"]),
                        "delay_added_min": round(
                            float(m["total_delay_min"])
                            - float(baseline["total_delay_min"]),
                            2,
                        ),
                        "co2_change_kg": round(
                            float(m["total_co2_kg"]) - float(baseline["total_co2_kg"]),
                            3,
                        ),
                        "projected_metrics": m,
                        "trajectories": res.get("trajectories", {}),
                    }
                )

            return {
                "sim_time_min": round(float(self.sim.env.now), 2),
                "scenario": scenario.model_dump() if scenario else None,
                "baseline_metrics": baseline,
                "baseline_trajectories": base_ff.get("trajectories", {}),
                "comparisons": comparisons,
            }

    def get_recommendations(self, include_trajectories: bool = True) -> dict[str, Any]:
        with self.lock:
            snap = take_snapshot(self.sim)
            out = recommend_actions(
                snap,
                params=self.params,
                include_trajectories=include_trajectories,
            )
            return {
                "sim_time_min": round(float(self.sim.env.now), 2),
                "baseline_metrics": out["baseline_metrics"],
                "baseline_trajectories": out.get("baseline_trajectories", {}),
                "recommendations": [r.model_dump() for r in out["recommendations"]],
                "unrecoverable_notice": out.get("unrecoverable_notice"),
            }

    def approve_action(self, action: ActionSpec) -> dict[str, Any]:
        with self.lock:
            apply_action_to_simulation(self.sim, action)
            return {
                "approved": action.model_dump(),
                "network": self.get_network_state(include_full_history=True),
            }

    def get_evaluation_headline(self) -> dict[str, Any]:
        """Return latest evaluation metrics from results/results.json if present."""
        if RESULTS_JSON_PATH.exists():
            try:
                data = json.loads(RESULTS_JSON_PATH.read_text(encoding="utf-8"))
                return {"available": True, **data}
            except json.JSONDecodeError:
                pass
        return {
            "available": False,
            "note": "No evaluation run recorded yet. Run scripts/evaluate.py to generate metrics.",
        }

    def get_network_state(
        self, include_full_history: bool = True
    ) -> dict[str, Any]:
        with self.lock:
            hold_times = self.sim.get_hold_times()
            preds = self.predictor.predict_simulation(self.sim)
            t = float(self.sim.env.now)

            vehicles_out: list[dict[str, Any]] = []
            for v in self.sim.network.vehicles:
                lat, lng = self.sim.get_vehicle_position(v.id)
                vehicles_out.append(
                    {
                        **v.model_dump(),
                        "lat": lat,
                        "lng": lng,
                    }
                )

            boxes_by_id = self.sim._boxes_by_id
            vehs_by_id = self.sim._vehicles_by_id
            cons_out: list[dict[str, Any]] = []
            for c in self.sim.network.consignments:
                box = boxes_by_id[c.cold_box_id]
                veh = vehs_by_id[c.vehicle_id]
                hold_min = hold_times[c.id]
                exp_delay, road_q = _remaining_route_metrics(self.sim, veh.id)
                rem_eta = max(0.0, (c.planned_eta_min + exp_delay) - t)
                gauge = _compute_gauge_status(
                    spoiled=c.spoiled,
                    status=c.status,
                    hold_min=hold_min,
                    margin_min=hold_min - rem_eta,
                    veh_status=veh.status,
                    params=self.params,
                )
                coolant_pct = (
                    round((box.coolant_remaining / box.coolant_capacity) * 100.0, 1)
                    if box.coolant_capacity > 0
                    else 0.0
                )
                cons_out.append(
                    {
                        **c.model_dump(),
                        "internal_temp": box.internal_temp,
                        "coolant_remaining": box.coolant_remaining,
                        "coolant_capacity": box.coolant_capacity,
                        "coolant_pct": coolant_pct,
                        "lid_open_events": box.lid_open_events,
                        "remaining_hold_min": hold_min,
                        "predicted_tte_min": preds[c.id]["predicted_tte_min"],
                        "expected_delay_min": exp_delay,
                        "road_quality_ahead": road_q,
                        "gauge_status": gauge,
                        "ambient_temp_c": round(
                            vehicle_ambient(
                                veh, self.sim._nodes_by_id, self.sim._routes_by_pair
                            ),
                            2,
                        ),
                    }
                )

            active_scenarios = [
                s.model_dump()
                for s in self.sim.scenarios
                if s.start_time <= t < (s.start_time + s.duration)
            ]

            total_doses = sum(c.doses for c in self.sim.network.consignments)
            payload: dict[str, Any] = {
                "region_id": self.region_id,
                "india_regions": self.list_regions(),
                "district_name": self.sim.network.district_name,
                "coordinates_note": self.sim.network.coordinates_note,
                "is_simulated": self.provider.is_simulated,
                "provider_name": self.provider.provider_name,
                "sim_time_min": round(t, 2),
                "running": self.running,
                "speed_multiplier": self.speed_multiplier,
                "demo_mode": self.demo_mode,
                "demo_disruption_triggered": self.demo_disruption_triggered,
                "total_doses": total_doses,
                "nodes": [n.model_dump() for n in self.sim.network.nodes],
                "routes": [r.model_dump() for r in self.sim.network.routes],
                "cold_boxes": [b.model_dump() for b in self.sim.network.cold_boxes],
                "vehicles": vehicles_out,
                "consignments": cons_out,
                "active_scenarios": active_scenarios,
                "metrics": self.sim.get_metrics(),
                "event_log": self.sim.event_log[-15:],
                "disruption_markers": list(self._disruption_markers),
                "evaluation_headline": self.get_evaluation_headline(),
            }
            if include_full_history:
                payload["history"] = list(self._history)
            return payload
