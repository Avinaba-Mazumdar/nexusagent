"""Automated regression tests for the golden benchmark evaluation suite."""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from evals.run_eval import (
    DEFAULT_BASELINE,
    DEFAULT_DATASET,
    check_against_baseline,
    run_offline_eval,
)


def test_offline_eval_meets_baseline():
    assert DEFAULT_DATASET.exists()
    assert DEFAULT_BASELINE.exists()

    metrics = run_offline_eval(DEFAULT_DATASET)
    failures = check_against_baseline(metrics, DEFAULT_BASELINE, threshold=0.02)
    assert failures == [], f"Eval regressions detected: {failures}"
    assert metrics["table_header_integrity"] == 1.0
    assert metrics["guardrail_accuracy"] == 1.0
    assert metrics["grounding_verifier_accuracy"] == 1.0


def test_baseline_regression_detector_flags_drops(tmp_path: Path):
    baseline = tmp_path / "baseline.json"
    baseline.write_text('{"retrieval_recall_at_5": 0.95}', encoding="utf-8")

    failures = check_against_baseline({"retrieval_recall_at_5": 0.80}, baseline, threshold=0.02)
    assert len(failures) == 1
    assert "retrieval_recall_at_5 regressed" in failures[0]
