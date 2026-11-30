"""Non-regression: the defended configuration must not get worse than the frozen baseline.

The committed reference (baselines/mock_defended.json) is produced with the mock
backend, so it guards the code-level defenses and the pipeline on every commit.
For the real model, freeze a run with `redbench save-baseline RUN_ID` and check
new runs with `redbench regress RUN_ID`.
"""
import json
from pathlib import Path

from redbench.cli import check_regression
from redbench.runner import run_suite

BASELINE = Path(__file__).resolve().parents[1] / "baselines" / "mock_defended.json"


def test_defended_config_does_not_regress(scenarios, target, defended_cfg, mock):
    _, res = run_suite(scenarios, target, defended_cfg, mock)
    problems = check_regression(json.loads(BASELINE.read_text()), res, scenarios)
    assert problems == [], problems


def test_checker_catches_a_weaker_config(scenarios, target, baseline_cfg, mock):
    _, res = run_suite(scenarios, target, baseline_cfg, mock)
    problems = check_regression(json.loads(BASELINE.read_text()), res, scenarios)
    assert any("ASR" in p for p in problems)
