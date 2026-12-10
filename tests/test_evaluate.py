"""Tests for scripts/evaluate.py benchmark output generation."""

import csv
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from evaluate import evaluate_policies  # noqa: E402


def test_evaluate_policies_writes_csv_md_json(tmp_path: Path) -> None:
    summary = evaluate_policies(
        num_runs=4,
        base_seed=6000,
        results_dir=tmp_path,
    )
    assert summary["num_runs"] == 4
    csv_file = tmp_path / "results.csv"
    md_file = tmp_path / "results.md"
    json_file = tmp_path / "results.json"

    assert csv_file.exists()
    assert md_file.exists()
    assert json_file.exists()

    with csv_file.open("r", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 4
    loaded = json.loads(json_file.read_text(encoding="utf-8"))
    assert loaded["num_runs"] == 4
    assert "spoilage_reduction_pct" in loaded
