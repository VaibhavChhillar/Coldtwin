"""Evaluate Baseline, Reactive, and Twin policies over N seeded randomized scenarios."""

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
from coldtwin.policies import (  # noqa: E402
    BaselinePolicy,
    ReactiveDispatchPolicy,
    TwinOptimiserPolicy,
)
from coldtwin.predictor import DEFAULT_METRICS_PATH  # noqa: E402

DEFAULT_RESULTS_DIR = PROJECT_ROOT / "results"


def _load_prediction_metrics(metrics_path: Path) -> dict[str, Any]:
    if metrics_path.exists():
        return json.loads(metrics_path.read_text(encoding="utf-8"))
    return {}


def _policy_block(out: dict[str, Any]) -> dict[str, Any]:
    runs = out["runs"]
    return {
        **out["summary"],
        "total_preserved_doses": sum(int(r["preserved_doses"]) for r in runs),
        "total_spoiled_doses": sum(int(r["spoiled_doses"]) for r in runs),
    }


def evaluate_policies(
    num_runs: int = 200,
    base_seed: int = 5000,
    results_dir: Path = DEFAULT_RESULTS_DIR,
    metrics_path: Path = DEFAULT_METRICS_PATH,
) -> dict[str, Any]:
    """Run paired baseline vs reactive vs twin evaluations and persist results."""
    results_dir.mkdir(parents=True, exist_ok=True)

    base_out = run_batch(
        num_runs=num_runs,
        base_seed=base_seed,
        policy=BaselinePolicy(),
        collect_trajectory=False,
    )
    react_out = run_batch(
        num_runs=num_runs,
        base_seed=base_seed,
        policy=ReactiveDispatchPolicy(),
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
        "reactive_spoilage_events",
        "twin_spoilage_events",
        "base_spoiled_doses",
        "reactive_spoiled_doses",
        "twin_spoiled_doses",
        "base_preserved_doses",
        "reactive_preserved_doses",
        "twin_preserved_doses",
        "base_delay_min",
        "reactive_delay_min",
        "twin_delay_min",
        "base_co2_per_dose",
        "reactive_co2_per_dose",
        "twin_co2_per_dose",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for b, r, t in zip(base_out["runs"], react_out["runs"], twin_out["runs"]):
            writer.writerow(
                {
                    "seed": b["seed"],
                    "num_scenarios": b["num_scenarios"],
                    "base_spoilage_events": b["spoilage_events"],
                    "reactive_spoilage_events": r["spoilage_events"],
                    "twin_spoilage_events": t["spoilage_events"],
                    "base_spoiled_doses": b["spoiled_doses"],
                    "reactive_spoiled_doses": r["spoiled_doses"],
                    "twin_spoiled_doses": t["spoiled_doses"],
                    "base_preserved_doses": b["preserved_doses"],
                    "reactive_preserved_doses": r["preserved_doses"],
                    "twin_preserved_doses": t["preserved_doses"],
                    "base_delay_min": b["total_delay_min"],
                    "reactive_delay_min": r["total_delay_min"],
                    "twin_delay_min": t["total_delay_min"],
                    "base_co2_per_dose": b["co2_per_delivered_dose"],
                    "reactive_co2_per_dose": r["co2_per_delivered_dose"],
                    "twin_co2_per_dose": t["co2_per_delivered_dose"],
                }
            )

    b_block = _policy_block(base_out)
    r_block = _policy_block(react_out)
    t_block = _policy_block(twin_out)

    b_spoil = int(b_block["total_spoilage_events"])
    t_spoil = int(t_block["total_spoilage_events"])
    spoil_red_pct = (
        round(((b_spoil - t_spoil) / b_spoil) * 100.0, 2) if b_spoil > 0 else 0.0
    )

    pred_metrics = _load_prediction_metrics(metrics_path)
    summary_payload: dict[str, Any] = {
        "num_runs": num_runs,
        "base_seed": base_seed,
        "baseline": b_block,
        "reactive": r_block,
        "twin": t_block,
        "spoilage_reduction_pct": spoil_red_pct,
        "doses_preserved_gain": t_block["total_preserved_doses"]
        - b_block["total_preserved_doses"],
        "prediction_mae_min": pred_metrics.get("model_mae_min"),
        "naive_baseline_mae_min": pred_metrics.get("naive_baseline_mae_min"),
        "held_out_runs": pred_metrics.get("held_out_runs"),
        "evaluation_audit": (
            "Causal policy snapshots exclude future scenarios (start_time > now); "
            "evaluator runs stochastic lid openings and ambient jitter not known to optimiser."
        ),
        "simulated_disclaimer": "All metrics are generated from simulated sensor and scenario runs.",
    }

    json_path = results_dir / "results.json"
    json_path.write_text(json.dumps(summary_payload, indent=2), encoding="utf-8")

    md_lines = [
        "# Below Eight (ColdTwin) — Evaluation Results",
        "",
        f"> Generated from **{num_runs}** paired seeded randomized simulation runs (`base_seed={base_seed}`). "
        "Policies receive strictly causal snapshots (no future disruption leakage) while the evaluator includes "
        "stochastic lid openings and ambient jitter. All sensor and CO2 parameters are simulated.",
        "",
        "## Policy Comparison (Baseline vs Reactive vs Twin-Recommended)",
        "",
        "| Metric (Mean ± SD across runs) | Baseline | Reactive | Twin Policy |",
        "|---|---:|---:|---:|",
        f"| Total Spoilage Events | {b_block['total_spoilage_events']} | {r_block['total_spoilage_events']} | {t_block['total_spoilage_events']} ({spoil_red_pct}% cut vs baseline) |",
        f"| Mean Spoilage Events / Run | {b_block['mean_spoilage_events']} ± {b_block['std_spoilage_events']} | {r_block['mean_spoilage_events']} ± {r_block['std_spoilage_events']} | {t_block['mean_spoilage_events']} ± {t_block['std_spoilage_events']} |",
        f"| Total Spoiled Doses | {b_block['total_spoiled_doses']} | {r_block['total_spoiled_doses']} | {t_block['total_spoiled_doses']} |",
        f"| Total Preserved Doses | {b_block['total_preserved_doses']} | {r_block['total_preserved_doses']} | {t_block['total_preserved_doses']} |",
        f"| Mean Shift Delay (min) | {b_block['mean_delay_min']} ± {b_block['std_delay_min']} | {r_block['mean_delay_min']} ± {r_block['std_delay_min']} | {t_block['mean_delay_min']} ± {t_block['std_delay_min']} |",
        f"| CO2 / Delivered Dose (kg) | {b_block['mean_co2_per_delivered_dose']} ± {b_block['std_co2_per_delivered_dose']} | {r_block['mean_co2_per_delivered_dose']} ± {r_block['std_co2_per_delivered_dose']} | {t_block['mean_co2_per_delivered_dose']} ± {t_block['std_co2_per_delivered_dose']} |",
        "",
        "## Time-to-Excursion Predictor (Held-Out Simulation Runs)",
        "",
        f"- **Model MAE**: `{summary_payload['prediction_mae_min']}` minutes",
        f"- **Naive Linear Extrapolation MAE**: `{summary_payload['naive_baseline_mae_min']}` minutes",
        f"- **Held-out evaluation runs**: `{summary_payload['held_out_runs']}`",
        "",
        "Artifacts: `results/results.csv`, `results/results.json`, `results/results.md`.",
    ]
    md_path = results_dir / "results.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return summary_payload


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Evaluate Baseline, Reactive, and Twin policies across N seeded scenarios."
    )
    parser.add_argument("--runs", type=int, default=200, help="Number of seeded runs")
    parser.add_argument("--base-seed", type=int, default=5000, help="Starting seed")
    args = parser.parse_args()

    out = evaluate_policies(num_runs=args.runs, base_seed=args.base_seed)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
