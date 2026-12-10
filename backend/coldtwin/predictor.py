"""Time-to-excursion ML predictor and naive linear baseline for Below Eight."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error

from coldtwin.batch import _remaining_route_metrics, run_batch
from coldtwin.config import PROJECT_ROOT, ColdTwinParams, get_params
from coldtwin.simulation import ColdTwinSimulation, vehicle_ambient
from coldtwin.thermal import estimate_remaining_hold_time

FEATURE_COLUMNS: list[str] = [
    "ambient_temp_c",
    "elapsed_min",
    "expected_delay_min",
    "coolant_remaining",
    "box_temp_c",
    "lid_open_count",
    "road_quality_ahead",
    "load_doses",
]

DEFAULT_MODEL_PATH = PROJECT_ROOT / "data" / "tte_model.joblib"
DEFAULT_METRICS_PATH = PROJECT_ROOT / "data" / "tte_metrics.json"


def naive_linear_extrapolation_tte(
    box_temp_c: float,
    temp_slope_c_per_min: float,
    safe_max_c: float = 8.0,
    max_horizon_min: float = 240.0,
) -> float:
    """Naive baseline: linear extrapolation from current box temperature and slope."""
    if box_temp_c > safe_max_c:
        return 0.0
    if temp_slope_c_per_min <= 1e-4:
        return max_horizon_min
    est = (safe_max_c - box_temp_c) / temp_slope_c_per_min
    return float(max(0.0, min(max_horizon_min, est)))


def generate_training_dataframe(
    num_runs: int = 120,
    base_seed: int = 1000,
    params: ColdTwinParams | None = None,
) -> pd.DataFrame:
    """Run seeded randomized episodes and collect per-step feature/target rows."""
    batch = run_batch(
        num_runs=num_runs,
        base_seed=base_seed,
        params=params,
        decision_interval_min=10.0,
        collect_trajectory=True,
    )
    return pd.DataFrame(batch["trajectory"])


def train_and_evaluate_predictor(
    df: pd.DataFrame,
    test_run_fraction: float = 0.2,
    model_path: Path = DEFAULT_MODEL_PATH,
    metrics_path: Path = DEFAULT_METRICS_PATH,
    params: ColdTwinParams | None = None,
    seed: int = 42,
) -> dict[str, Any]:
    """Train regressor on train runs and evaluate MAE on strictly held-out runs."""
    cfg = params or get_params()
    unique_runs = sorted(df["run_seed"].unique().tolist())
    n_test = max(1, int(round(len(unique_runs) * test_run_fraction)))
    train_runs = set(unique_runs[:-n_test])
    test_runs = set(unique_runs[-n_test:])

    train_df = df[df["run_seed"].isin(train_runs)]
    test_df = df[df["run_seed"].isin(test_runs)]

    X_train = train_df[FEATURE_COLUMNS]
    y_train = train_df["target_tte_min"].to_numpy()

    X_test = test_df[FEATURE_COLUMNS]
    y_test = test_df["target_tte_min"].to_numpy()

    model = HistGradientBoostingRegressor(
        max_iter=200,
        max_depth=6,
        learning_rate=0.06,
        min_samples_leaf=20,
        random_state=seed,
    )
    model.fit(X_train, y_train)

    preds = np.clip(
        model.predict(X_test), 0.0, cfg.prediction.max_horizon_minutes
    )
    model_mae = float(mean_absolute_error(y_test, preds))

    naive_preds = np.array(
        [
            naive_linear_extrapolation_tte(
                box_temp_c=float(r.box_temp_c),
                temp_slope_c_per_min=float(r.temp_slope_c_per_min),
                safe_max_c=cfg.thermal.safe_max_c,
                max_horizon_min=cfg.prediction.max_horizon_minutes,
            )
            for r in test_df.itertuples(index=False)
        ]
    )
    naive_mae = float(mean_absolute_error(y_test, naive_preds))

    model_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, model_path)

    report: dict[str, Any] = {
        "train_runs": len(train_runs),
        "held_out_runs": len(test_runs),
        "train_rows": int(len(train_df)),
        "held_out_rows": int(len(test_df)),
        "model_mae_min": round(model_mae, 3),
        "naive_baseline_mae_min": round(naive_mae, 3),
        "mae_improvement_min": round(naive_mae - model_mae, 3),
        "features": FEATURE_COLUMNS,
        "model_type": "HistGradientBoostingRegressor",
    }
    metrics_path.parent.mkdir(parents=True, exist_ok=True)
    metrics_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


class TimeToExcursionPredictor:
    """Wrapper loading persisted model to expose predict() for the digital twin."""

    def __init__(
        self,
        model_path: Path = DEFAULT_MODEL_PATH,
        params: ColdTwinParams | None = None,
    ) -> None:
        self.model_path = Path(model_path)
        self.params = params or get_params()
        self._model = joblib.load(self.model_path) if self.model_path.exists() else None

    @property
    def is_trained_model_loaded(self) -> bool:
        return self._model is not None

    def predict(self, rows: pd.DataFrame | list[dict[str, Any]]) -> list[float]:
        """Predict time-to-excursion in minutes (capped at [0, max_horizon])."""
        df = rows if isinstance(rows, pd.DataFrame) else pd.DataFrame(rows)
        if df.empty:
            return []
        horizon = self.params.prediction.max_horizon_minutes
        if self._model is None:
            raise RuntimeError(
                f"Trained model not found at {self.model_path}. Run scripts/train_predictor.py first."
            )
        raw = self._model.predict(df[FEATURE_COLUMNS])
        return [round(float(max(0.0, min(horizon, val))), 2) for val in raw]

    def predict_simulation(
        self, sim: ColdTwinSimulation
    ) -> dict[str, dict[str, float | str]]:
        """Predict time-to-excursion for every consignment in a ColdTwinSimulation."""
        horizon = self.params.prediction.max_horizon_minutes
        results: dict[str, dict[str, float | str]] = {}
        active_rows: list[dict[str, Any]] = []
        active_ids: list[str] = []

        for cons in sim.network.consignments:
            box = sim._boxes_by_id[cons.cold_box_id]
            veh = sim._vehicles_by_id[cons.vehicle_id]
            curr_node = sim._nodes_by_id[veh.current_node_id]

            if cons.spoiled:
                results[cons.id] = {
                    "predicted_tte_min": 0.0,
                    "thermal_hold_min": 0.0,
                    "source": "excursion_active",
                }
                continue

            if (
                cons.status == "at_hub_cold_store"
                and curr_node.has_cold_store
                and curr_node.cold_store_active
            ) or cons.status == "delivered":
                results[cons.id] = {
                    "predicted_tte_min": horizon,
                    "thermal_hold_min": horizon,
                    "source": "protected_or_delivered",
                }
                continue

            ambient = vehicle_ambient(veh, sim._nodes_by_id, sim._routes_by_pair)
            thermal_hold = estimate_remaining_hold_time(box, ambient, params=self.params)
            exp_delay, road_q = _remaining_route_metrics(sim, veh.id)
            active_ids.append(cons.id)
            active_rows.append(
                {
                    "ambient_temp_c": round(ambient, 3),
                    "elapsed_min": round(float(sim.env.now), 2),
                    "expected_delay_min": exp_delay,
                    "coolant_remaining": round(box.coolant_remaining, 3),
                    "box_temp_c": round(box.internal_temp, 4),
                    "lid_open_count": box.lid_open_events,
                    "road_quality_ahead": road_q,
                    "load_doses": cons.doses,
                    "_thermal_hold": thermal_hold,
                }
            )

        if active_rows:
            if self._model is not None:
                ml_preds = self.predict(active_rows)
                for cid, row, ml_val in zip(active_ids, active_rows, ml_preds):
                    results[cid] = {
                        "predicted_tte_min": ml_val,
                        "thermal_hold_min": row["_thermal_hold"],
                        "source": "ml_model",
                    }
            else:
                for cid, row in zip(active_ids, active_rows):
                    results[cid] = {
                        "predicted_tte_min": row["_thermal_hold"],
                        "thermal_hold_min": row["_thermal_hold"],
                        "source": "thermal_fallback",
                    }

        return results
