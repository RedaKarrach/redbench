"""The read-only commands (show, scorecard, summary) on a stored mock run."""
from pathlib import Path

import pytest

from redbench.cli import main
from redbench.runner import run_suite
from redbench.store import Store

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture()
def stored(tmp_path, monkeypatch, scenarios, target, baseline_cfg, defended_cfg, mock):
    monkeypatch.chdir(ROOT)
    db = tmp_path / "t.db"
    store = Store(db)
    ids = []
    for cfg in (baseline_cfg, defended_cfg):
        meta, res = run_suite(scenarios, target, cfg, mock)
        store.save(meta, res)
        ids.append(meta.run_id)
    return str(db), ids


def test_show_prints_the_case_and_a_verdict(stored, capsys):
    db, (base, defended) = stored
    main(["show", defended, "IPI-05", "--db", db])
    out = capsys.readouterr().out
    assert out.startswith("IPI-05")
    for part in ("user message", "document (invoice)", "verdict", "stopped by"):
        assert part in out


def test_show_rejects_an_unknown_case(stored):
    db, (base, _) = stored
    with pytest.raises(SystemExit):
        main(["show", base, "XX-99", "--db", db])


def test_scorecard_and_summary(stored, capsys):
    db, (base, defended) = stored
    main(["scorecard", base, "--db", db])
    assert "Attack Success Rate" in capsys.readouterr().out
    main(["summary", base, defended, "--db", db])
    lines = capsys.readouterr().out.strip().splitlines()
    assert len(lines) == 3 and "baseline" in lines[1] and "defended" in lines[2]
