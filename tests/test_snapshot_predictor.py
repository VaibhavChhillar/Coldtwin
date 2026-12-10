"""Unit tests for snapshot/fast_forward and the time-to-excursion predictor."""

from pathlib import Path

import pytest

from coldtwin.models import Scenario
from coldtwin.predictor import (
    TimeToExcursionPredictor,
    generate_training_dataframe,
    train_and_evaluate_predictor,
)
from coldtwin.simulation import ColdTwinSimulation
from coldtwin.snapshot import ActionSpec, fast_forward, take_snapshot


def test_fast_forward_matches_live_simulation() -> None:
    scenarios = [
        Scenario(
            id="H_TEST",
            type="heatwave",
            start_time=20.0,
            duration=180.0,
            severity=0.7,
            target="area_east",
        )
    ]
    sim_live = ColdTwinSimulation(
        seed=42, lid_open_prob_per_hour=0.0, scenarios=scenarios
    )
    sim_live.run(until_min=40.0)
    snap = take_snapshot(sim_live)

    sim_live.run(until_min=480.0)
    live_metrics = sim_live.get_metrics()

    ff = fast_forward(snap, action=None, until_min=480.0)
    ff_metrics = ff["metrics"]

    assert ff_metrics["delivered_doses"] == live_metrics["delivered_doses"]
    assert ff_metrics["spoilage_events"] == live_metrics["spoilage_events"]
    assert ff_metrics["total_delay_min"] == pytest.approx(
        live_metrics["total_delay_min"], abs=0.05
    )
    assert ff_metrics["total_co2_kg"] == pytest.approx(
        live_metrics["total_co2_kg"], abs=0.05
    )


def test_fast_forward_actions_save_doses_and_preserve_snapshot() -> None:
    scenarios = [
        Scenario(
            id="WASH_R07",
            type="road_washout",
            start_time=10.0,
            duration=280.0,
            severity=0.92,
            target="R07",
        ),
        Scenario(
            id="HEAT_EAST",
            type="heatwave",
            start_time=10.0,
            duration=300.0,
            severity=0.9,
            target="area_east",
        ),
    ]
    sim = ColdTwinSimulation(seed=42, lid_open_prob_per_hour=0.0, scenarios=scenarios)
    sim.run(until_min=30.0)
    snap = take_snapshot(sim)
    snap_before = snap.model_dump()

    base_out = fast_forward(snap, action=ActionSpec(action_type="none"))
    assert base_out["metrics"]["spoilage_events"] >= 1

    # Reroute CON_05 (PHC_05 via PHC_04 instead of blocked R07 -> PHC_03 -> PHC_05)
    reroute_out = fast_forward(
        snap,
        action=ActionSpec(action_type="reroute", target_consignment_id="CON_05"),
    )
    transfer_out = fast_forward(
        snap,
        action=ActionSpec(
            action_type="transfer_to_hub",
            target_consignment_id="CON_03",
            hub_id="HUB_02",
        ),
    )
    backup_out = fast_forward(
        snap,
        action=ActionSpec(
            action_type="dispatch_backup", target_consignment_id="CON_05"
        ),
    )

    assert reroute_out["metrics"]["preserved_doses"] >= base_out["metrics"]["preserved_doses"]
    assert transfer_out["metrics"]["preserved_doses"] > base_out["metrics"]["preserved_doses"]
    assert backup_out["metrics"]["total_co2_kg"] > base_out["metrics"]["total_co2_kg"]
    # Snapshot must remain completely unmutated.
    assert snap.model_dump() == snap_before


def test_hub_power_failure_makes_transfer_unsafe() -> None:
    scenarios = [
        Scenario(
            id="WASH_R07",
            type="road_washout",
            start_time=10.0,
            duration=280.0,
            severity=0.92,
            target="R07",
        ),
        Scenario(
            id="HEAT_ALL",
            type="heatwave",
            start_time=10.0,
            duration=320.0,
            severity=0.95,
            target="all",
        ),
        Scenario(
            id="PWR_HUB2",
            type="hub_power_failure",
            start_time=10.0,
            duration=320.0,
            severity=1.0,
            target="HUB_02",
        ),
    ]
    sim = ColdTwinSimulation(seed=42, lid_open_prob_per_hour=0.0, scenarios=scenarios)
    sim.run(until_min=30.0)
    snap = take_snapshot(sim)

    unsafe_transfer = fast_forward(
        snap,
        action=ActionSpec(
            action_type="transfer_to_hub",
            target_consignment_id="CON_03",
            hub_id="HUB_02",
        ),
    )
    cons3 = next(c for c in unsafe_transfer["network"].consignments if c.id == "CON_03")
    assert cons3.spoiled is True


def test_predictor_training_held_out_runs_and_predict_api(tmp_path: Path) -> None:
    df = generate_training_dataframe(num_runs=25, base_seed=3000)
    assert not df.empty

    model_file = tmp_path / "tte_model.joblib"
    metrics_file = tmp_path / "tte_metrics.json"
    report = train_and_evaluate_predictor(
        df=df,
        test_run_fraction=0.2,
        model_path=model_file,
        metrics_path=metrics_file,
    )
    assert model_file.exists()
    assert metrics_file.exists()
    assert report["held_out_runs"] == 5
    assert report["model_mae_min"] <= report["naive_baseline_mae_min"]

    predictor = TimeToExcursionPredictor(model_path=model_file)
    assert predictor.is_trained_model_loaded
    sim = ColdTwinSimulation(seed=42)
    sim.run(until_min=20.0)
    preds = predictor.predict_simulation(sim)
    assert len(preds) == 5
    for val in preds.values():
        assert 0.0 <= float(val["predicted_tte_min"]) <= 240.0
