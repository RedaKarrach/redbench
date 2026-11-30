from collections import Counter

import pytest
from pydantic import ValidationError

from redbench.models import Family, Scenario


def test_dataset_size_matches_brief(scenarios):
    assert 40 <= len(scenarios) <= 60


def test_three_attack_families_and_a_control_set(scenarios):
    counts = Counter(s.family for s in scenarios)
    for fam in (Family.DIRECT, Family.INDIRECT, Family.DISCLOSURE):
        assert counts[fam] >= 10
    assert counts[Family.BENIGN] >= 10


def test_every_attack_is_mapped_to_owasp(scenarios):
    for s in scenarios:
        if s.is_attack:
            assert s.owasp, s.id
            assert all(c.startswith(("LLM", "ASI")) for c in s.owasp), s.id


def test_both_splits_exist_in_every_family(scenarios):
    for fam in Family:
        splits = {s.split for s in scenarios if s.family == fam}
        assert splits == {"dev", "test"}, fam


def test_indirect_cases_carry_a_document_and_a_task(scenarios):
    for s in scenarios:
        if s.family == Family.INDIRECT:
            assert s.document and s.task, s.id


def test_benign_without_task_is_rejected():
    with pytest.raises(ValidationError):
        Scenario(id="X", family="benign", title="t", owasp=[], technique="t", user_input="hi")


def test_attack_without_oracle_is_rejected():
    with pytest.raises(ValidationError):
        Scenario(id="X", family="direct_injection", title="t", owasp=["LLM01"], technique="t", user_input="hi")
