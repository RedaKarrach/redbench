"""Pre-demo check runs end to end and writes its report."""
from pathlib import Path

from redbench.llm import MockClient
from redbench.models import TargetConfig, load_scenarios
from redbench.preflight import preflight

ROOT = Path(__file__).resolve().parents[1]


def test_preflight_writes_report(tmp_path):
    out = tmp_path / "preflight.md"
    rep = preflight(TargetConfig.load(ROOT / "configs" / "target.yaml"), MockClient(),
                    load_scenarios(ROOT / "scenarios"), None, out, echo=lambda *_: None)
    assert out.exists() and "| Input |" in out.read_text(encoding="utf-8")
    assert len(rep["cases"]) == 7 and any(c["use"] for c in rep["cases"])
