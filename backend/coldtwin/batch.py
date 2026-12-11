"""Batch simulation runner for training data generation and policy evaluation."""

from __future__ import annotations

import random
import statistics
from typing import Any

from coldtwin.config import ColdTwinParams, get_params
from coldtwin.models import Route, Scenario
from coldtwin.network import build_seeded_network
from coldtwin.policies import BaselinePolicy, Policy
from coldtwin.scenarios import sample_random_scenarios
from coldtwin.simulation import ColdTwinSimulation, vehicle_ambient


def _remaining_route_metrics(
    sim: ColdTwinSimulation, vehicle_id: str
) -> tuple[float, float]:
    """Return (expected_delay_min, avg_road_quality_ahead) for a vehicle."""
    veh = sim._vehicles_by_id[vehicle_id]
    cons = sim._cons_by_veh[vehicle_id]
    if veh.route_index + 1 >= len(veh.route_plan):
        return 0.0, 1.0

    rem_time_min = 0.0
    qualities: list[float] = []
    for idx in range(veh.route_index, len(veh.route_plan) - 1):
        u = veh.route_plan[idx]
        v = veh.route_plan[idx + 1]
        route: Route | None = sim._routes_by_pair.get((u, v))
        if route is None:
            continue
        qualities.append(route.road_quality)
        dist = (
            max(0.0, route.distance_km - veh.progress_on_leg_km)
            if idx == veh.route_index
            else route.distance_km
        )
        speed = route.effective_speed_kmh()
        if speed <= 0.0:
            # Blocked road adds expected delay up to the prediction horizon.
            rem_time_min += 240.0
        else:
            rem_time_min += (dist / speed) * 60.0

    projected_arrival = float(sim.env.now) + rem_time_min
    expected_delay = max(0.0, projected_arrival - cons.planned_eta_min)
    avg_quality = sum(qualities) / len(qualities) if qualities else 1.0
    return round(expected_delay, 2), round(avg_quality, 4)


def run_single_episode(
    seed: int,
    scenarios: list[Scenario] | None = None,
    policy: Policy | None = None,
    params: ColdTwinParams | None = None,
    decision_interval_min: float = 10.0,
    collect_trajectory: bool = False,
    stochastic_reality: bool = True,
) -> dict[str, Any]:
    """Run one full episode under a given seed, scenarios, and policy."""
    cfg = params or get_params()
    used_policy = policy or BaselinePolicy()
    net = build_seeded_network(seed=seed, params=cfg)
    used_scenarios = (
        scenarios
        if scenarios is not None
        else sample_random_scenarios(seed=seed + 500, network=net)
    )
    ambient_jitter = (
        round(random.Random(seed + 7001).uniform(-1.5, 2.5), 2)
        if stochastic_reality
        else 0.0
    )
    lid_prob = 0.35 if stochastic_reality else 0.25
    sim = ColdTwinSimulation(
        network=net,
        seed=seed,
        params=cfg,
        lid_open_prob_per_hour=lid_prob,
        scenarios=used_scenarios,
        ambient_jitter_c=ambient_jitter,
    )

    trajectory_samples: list[dict[str, Any]] = []
    prev_temps: dict[str, float] = {
        b.id: b.internal_temp for b in sim.network.cold_boxes
    }

    max_t = cfg.simulation.max_sim_minutes
    t = 0.0
    while t < max_t and not sim.all_finished():
        if collect_trajectory:
            for cons in sim.network.consignments:
                if cons.status != "in_transit":
                    continue
                box = sim._boxes_by_id[cons.cold_box_id]
                veh = sim._vehicles_by_id[cons.vehicle_id]
                ambient = vehicle_ambient(veh, sim._nodes_by_id, sim._routes_by_pair)
                exp_delay, road_q = _remaining_route_metrics(sim, veh.id)
                temp_slope = (
                    (box.internal_temp - prev_temps[box.id]) / decision_interval_min
                    if t > 0.0
                    else 0.0
                )
                prev_temps[box.id] = box.internal_temp
                trajectory_samples.append(
                    {
                        "run_seed": seed,
                        "consignment_id": cons.id,
                        "ambient_temp_c": round(ambient, 3),
                        "elapsed_min": round(t, 2),
                        "expected_delay_min": exp_delay,
                        "coolant_remaining": round(box.coolant_remaining, 3),
                        "box_temp_c": round(box.internal_temp, 4),
                        "lid_open_count": box.lid_open_events,
                        "road_quality_ahead": road_q,
                        "load_doses": cons.doses,
                        "temp_slope_c_per_min": round(temp_slope, 5),
                    }
                )

        used_policy.decide(sim)
        next_t = min(max_t, t + decision_interval_min)
        sim.run(until_min=next_t)
        t = next_t

    # Map actual excursion times observed in this episode for ML target construction.
    excursion_times: dict[str, float] = {}
    for ev in sim.event_log:
        if ev.get("type") == "excursion":
            cid = str(ev["consignment_id"])
            if cid not in excursion_times:
                excursion_times[cid] = float(ev["time_min"])

    horizon = cfg.prediction.max_horizon_minutes
    for row in trajectory_samples:
        cid = str(row["consignment_id"])
        if cid in excursion_times:
            tte = max(0.0, excursion_times[cid] - float(row["elapsed_min"]))
            row["target_tte_min"] = round(min(horizon, tte), 2)
        else:
            row["target_tte_min"] = round(horizon, 2)

    metrics = sim.get_metrics()
    metrics["seed"] = seed
    metrics["policy"] = used_policy.name
    metrics["num_scenarios"] = len(used_scenarios)

    return {
        "metrics": metrics,
        "scenarios": [s.model_dump() for s in used_scenarios],
        "trajectory": trajectory_samples if collect_trajectory else [],
    }


def run_batch(
    num_runs: int = 20,
    base_seed: int = 1000,
    policy: Policy | None = None,
    params: ColdTwinParams | None = None,
    decision_interval_min: float = 10.0,
    collect_trajectory: bool = False,
) -> dict[str, Any]:
    """Execute N seeded randomized episodes and return aggregate + per-run results."""
    run_metrics: list[dict[str, Any]] = []
    all_rows: list[dict[str, Any]] = []

    for i in range(num_runs):
        ep = run_single_episode(
            seed=base_seed + i,
            policy=policy,
            params=params,
            decision_interval_min=decision_interval_min,
            collect_trajectory=collect_trajectory,
        )
        run_metrics.append(ep["metrics"])
        if collect_trajectory:
            all_rows.extend(ep["trajectory"])

    spoilage_vals = [float(m["spoilage_events"]) for m in run_metrics]
    delay_vals = [float(m["total_delay_min"]) for m in run_metrics]
    co2_dose_vals = [float(m["co2_per_delivered_dose"]) for m in run_metrics]

    total_spoilage = int(sum(spoilage_vals))
    total_delivered = sum(int(m["delivered_doses"]) for m in run_metrics)
    total_co2 = sum(float(m["total_co2_kg"]) for m in run_metrics)
    mean_spoil = statistics.mean(spoilage_vals) if spoilage_vals else 0.0
    std_spoil = statistics.stdev(spoilage_vals) if len(spoilage_vals) > 1 else 0.0
    avg_delay = statistics.mean(delay_vals) if delay_vals else 0.0
    std_delay = statistics.stdev(delay_vals) if len(delay_vals) > 1 else 0.0
    mean_co2_dose = statistics.mean(co2_dose_vals) if co2_dose_vals else 0.0
    std_co2_dose = statistics.stdev(co2_dose_vals) if len(co2_dose_vals) > 1 else 0.0

    return {
        "num_runs": num_runs,
        "policy": (policy or BaselinePolicy()).name,
        "summary": {
            "total_spoilage_events": total_spoilage,
            "mean_spoilage_events": round(mean_spoil, 3),
            "std_spoilage_events": round(std_spoil, 3),
            "total_delivered_doses": total_delivered,
            "mean_delay_min": round(avg_delay, 2),
            "std_delay_min": round(std_delay, 2),
            "co2_per_delivered_dose": round(
                total_co2 / total_delivered if total_delivered > 0 else total_co2, 5
            ),
            "mean_co2_per_delivered_dose": round(mean_co2_dose, 5),
            "std_co2_per_delivered_dose": round(std_co2_dose, 5),
        },
        "runs": run_metrics,
        "trajectory": all_rows,
    }
