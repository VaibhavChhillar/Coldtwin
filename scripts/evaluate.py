"""Evaluate Baseline vs TwinOptimiser policies over N seeded randomized scenarios."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from coldtwin.batch import run_batch  # noqa: E402
from coldtwin.config import PROJECT_ROOT  # noqa: E402
from coldtwin.policies import BaselinePolicy, TwinOptimiserPolicy  # noqa: E402
from coldtwin.predictor import DEFAULT_METRICS_PATH  # noqa: E402

DEFAULT_RESULTS_DIR = PROJECT_ROOT / "results"


def _load_prediction_metrics(metrics_path: Path) -> dict[str, Any]:
    if metrics_path.exists():
        return json.loads(metrics_path.read_text(encoding="utf-8"))
    return {}


def evaluate_policies(
    num_runs: int = 200,
    base_seed: int = 5000,
    results_dir: Path = DEFAULT_RESULTS_DIR,
    metrics_path: Path = DEFAULT_METRICS_PATH,
) -> dict[str, Any]:
    """Run paired baseline vs twin-optimised evaluations and persist results."""
    results_dir.mkdir(parents=True, exist_ok=True)

    base_out = run_batch(
        num_runs=num_runs,
        base_seed=base_seed,
        policy=BaselinePolicy(),
        collect_trajectory=False,
    )
    twin_out = run_batch(
        num_runs=num_runs,
        base_seed=base_seed,
        policy=TwinOptimiserPolicy(),
        collect_trajectory=False,
    )

    csv_path = results_dir / "results.csv"
    fieldnames = [
        "seed",
        "num_scenarios",
        "base_spoilage_events",
        "twin_spoilage_events",
        "base_spoiled_doses",
        "twin_spoiled_doses",
        "base_preserved_doses",
        "twin_preserved_doses",
        "base_delivered_doses",
        "twin_delivered_doses",
        "base_delay_min",
        "twin_delay_min",
        "base_co2_kg",
        "twin_co2_kg",
        "base_co2_per_dose",
        "twin_co2_per_dose",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for b, t in zip(base_out["runs"], twin_out["runs"]):
            writer.writerow(
                {
                    "seed": b["seed"],
                    "num_scenarios": b["num_scenarios"],
                    "base_spoilage_events": b["spoilage_events"],
                    "twin_spoilage_events": t["spoilage_events"],
                    "base_spoiled_doses": b["spoiled_doses"],
                    "twin_spoiled_doses": t["spoiled_doses"],
                    "base_preserved_doses": b["preserved_doses"],
                    "twin_preserved_doses": t["preserved_doses"],
                    "base_delivered_doses": b["delivered_doses"],
                    "twin_delivered_doses": t["delivered_doses"],
                    "base_delay_min": b["total_delay_min"],
                    "twin_delay_min": t["total_delay_min"],
                    "base_co2_kg": b["total_co2_kg"],
                    "twin_co2_kg": t["total_co2_kg"],
                    "base_co2_per_dose": b["co2_per_delivered_dose"],
                    "twin_co2_per_dose": t["co2_per_delivered_dose"],
                }
            )

    b_sum = base_out["summary"]
    t_sum = twin_out["summary"]
    b_spoil = int(b_sum["total_spoilage_events"])
    t_spoil = int(t_sum["total_spoilage_events"])
    spoil_red_pct = (
        round(((b_spoil - t_spoil) / b_spoil) * 100.0, 2) if b_spoil > 0 else 0.0
    )

    b_preserved = sum(int(r["preserved_doses"]) for r in base_out["runs"])
    t_preserved = sum(int(r["preserved_doses"]) for r in twin_out["runs"])
    b_spoiled_doses = sum(int(r["spoiled_doses"]) for r in base_out["runs"])
    t_spoiled_doses = sum(int(r["spoiled_doses"]) for r in twin_out["runs"])

    pred_metrics = _load_prediction_metrics(metrics_path)
    summary_payload: dict[str, Any] = {
        "num_runs": num_runs,
        "base_seed": base_seed,
        "baseline": {
            **b_sum,
            "total_preserved_doses": b_preserved,
            "total_spoiled_doses": b_spoiled_doses,
        },
        "twin": {
            **t_sum,
            "total_preserved_doses": t_preserved,
            "total_spoiled_doses": t_spoiled_doses,
        },
        "spoilage_reduction_pct": spoil_red_pct,
        "doses_preserved_gain": t_preserved - b_preserved,
        "prediction_mae_min": pred_metrics.get("model_mae_min"),
        "naive_baseline_mae_min": pred_metrics.get("naive_baseline_mae_min"),
        "held_out_runs": pred_metrics.get("held_out_runs"),
        "simulated_disclaimer": "All metrics are generated from simulated sensor and scenario runs.",
    }

    json_path = results_dir / "results.json"
    json_path.write_text(json.dumps(summary_payload, indent=2), encoding="utf-8")

    md_lines = [
        "# Below Eight (ColdTwin) — Evaluation Results",
        "",
        f"> Generated from **{num_runs}** paired seeded randomized simulation runs (`base_seed={base_seed}`). "
        "All sensor data, thermal constants, and CO2 emission factors are simulated/placeholder values.",
        "",
        "## Policy Comparison (Baseline vs Twin-Recommended Policy)",
        "",
        "| Metric | Baseline Policy | Twin Policy | Delta / Change |",
        "|---|---:|---:|---:|",
        f"| Total Spoilage Events | {b_spoil} | {t_spoil} | {t_spoil - b_spoil} ({spoil_red_pct}% reduction) |",
        f"| Total Spoiled Doses | {b_spoiled_doses} | {t_spoiled_doses} | {t_spoiled_doses - b_spoiled_doses} |",
        f"| Total Preserved Doses (Delivered + Hub Cold Store) | {b_preserved} | {t_preserved} | +{t_preserved - b_preserved} |",
        f"| Total Delivered Doses | {b_sum['total_delivered_doses']} | {t_sum['total_delivered_doses']} | {t_sum['total_delivered_doses'] - b_sum['total_delivered_doses']} |",
        f"| Mean Shift Delay (min) | {b_sum['mean_delay_min']} | {t_sum['mean_delay_min']} | {round(t_sum['mean_delay_min'] - b_sum['mean_delay_min'], 2)} |",
        f"| CO2 per Preserved/Delivered Dose (kg) | {b_sum['co2_per_delivered_dose']} | {t_sum['co2_per_delivered_dose']} | {round(t_sum['co2_per_delivered_dose'] - b_sum['co2_per_delivered_dose'], 5)} |",
        "",
        "## Time-to-Excursion Predictor (Held-Out Simulation Runs)",
        "",
        f"- **Model MAE**: `{summary_payload['prediction_mae_min']}` minutes",
        f"- **Naive Linear Extrapolation MAE**: `{summary_payload['naive_baseline_mae_min']}` minutes",
        f"- **Held-out evaluation runs**: `{summary_payload['held_out_runs']}`",
        "",
        f"Artifacts: `results/results.csv`, `results/results.json`, `results/results.md`.",
    ]
    md_path = results_dir / "results.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return summary_payload


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Evaluate Baseline vs Twin policy across N seeded randomized scenarios."
    )
    parser.add_argument("--runs", type=int, default=200, help="Number of seeded runs")
    parser.add_argument("--base-seed", type=int, default=5000, help="Starting seed")
    args = parser.parse_args()

    out = evaluate_policies(num_runs=args.runs, base_seed=args.base_seed)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
