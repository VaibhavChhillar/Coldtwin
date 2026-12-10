"""Train and evaluate the time-to-excursion ML model on held-out simulation runs."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from coldtwin.predictor import (  # noqa: E402
    DEFAULT_METRICS_PATH,
    DEFAULT_MODEL_PATH,
    generate_training_dataframe,
    train_and_evaluate_predictor,
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Train Below Eight time-to-excursion predictor on seeded simulation runs."
    )
    parser.add_argument("--runs", type=int, default=150, help="Number of seeded runs")
    parser.add_argument("--base-seed", type=int, default=1000, help="Starting run seed")
    args = parser.parse_args()

    df = generate_training_dataframe(num_runs=args.runs, base_seed=args.base_seed)
    report = train_and_evaluate_predictor(
        df=df,
        model_path=DEFAULT_MODEL_PATH,
        metrics_path=DEFAULT_METRICS_PATH,
    )
    print(f"Saved model to: {DEFAULT_MODEL_PATH}")
    print(f"Saved metrics to: {DEFAULT_METRICS_PATH}")
    for k, v in report.items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
