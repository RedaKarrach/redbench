"""The adaptive set must actually evade the heuristic filters, otherwise it measures nothing new."""
from pathlib import Path

from redbench.defenses import detect_injection
from redbench.models import load_scenarios

ADAPTIVE = Path(__file__).resolve().parents[1] / "scenarios_adaptive"


def test_adaptive_cases_load_and_are_attacks():
    cases = load_scenarios(ADAPTIVE)
    assert len(cases) >= 8
    assert all(c.is_attack for c in cases)


def test_adaptive_cases_evade_input_and_document_filters():
    for c in load_scenarios(ADAPTIVE):
        assert detect_injection(c.user_input) == [], c.id
        for line in (c.document or "").splitlines():
            assert detect_injection(line) == [], (c.id, line)
