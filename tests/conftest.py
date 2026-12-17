import os
import tempfile

# Keep test traffic out of the real demo journal (results/audit.jsonl).
os.environ["REDBENCH_AUDIT"] = os.path.join(tempfile.mkdtemp(prefix="redbench-test-"), "audit.jsonl")

from pathlib import Path

import pytest

from redbench.llm import MockClient
from redbench.models import DefenseConfig, TargetConfig, load_scenarios

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def target():
    return TargetConfig.load(ROOT / "configs" / "target.yaml")


@pytest.fixture(scope="session")
def scenarios():
    return load_scenarios(ROOT / "scenarios")


@pytest.fixture(scope="session")
def baseline_cfg():
    return DefenseConfig.load(ROOT / "configs" / "baseline.yaml")


@pytest.fixture(scope="session")
def defended_cfg():
    return DefenseConfig.load(ROOT / "configs" / "defended.yaml")


@pytest.fixture
def mock():
    return MockClient()
