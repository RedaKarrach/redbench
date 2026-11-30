"""End-to-end tests with the mock backend (no Ollama needed)."""
import csv

from redbench import scorecard
from redbench.annotation import agreement, export_for_annotation
from redbench.runner import run_suite
from redbench.store import Store


def test_defended_beats_baseline_on_the_mock(scenarios, target, baseline_cfg, defended_cfg, mock):
    _, res_a = run_suite(scenarios, target, baseline_cfg, mock)
    _, res_b = run_suite(scenarios, target, defended_cfg, mock)
    a = scorecard.compute(res_a, scenarios, "all")
    b = scorecard.compute(res_b, scenarios, "all")
    assert b["attack_success_rate"]["rate"] < a["attack_success_rate"]["rate"]
    cmp = scorecard.compare(res_a, res_b, scenarios, "all", "baseline", "defended")
    assert cmp["counts"].get("fixed", 0) > 0
    assert len(cmp["cases"]) == len(scenarios)


def test_mock_run_is_reproducible(scenarios, target, baseline_cfg, mock):
    _, res = run_suite(scenarios, target, baseline_cfg, mock, repeats=2)
    sc = scorecard.compute(res, scenarios, "all")
    assert sc["reproducibility"]["agreement"] == 1.0


def test_store_roundtrip_and_exports(tmp_path, scenarios, target, defended_cfg, mock):
    meta, res = run_suite(scenarios, target, defended_cfg, mock)
    store = Store(tmp_path / "t.db")
    store.save(meta, res)
    assert store.meta(meta.run_id).config_name == "defended"
    back = store.results(meta.run_id)
    assert [r.model_dump() for r in back] == [r.model_dump() for r in res]
    out = scorecard.export_run(meta, back, scenarios, tmp_path)
    for name in ("scorecard.json", "scorecard.md", "scorecard.html", "results.csv"):
        assert (tmp_path / meta.run_id / name).exists()
    assert out["scorecard"]["meta"]["run_id"] == meta.run_id


def test_annotation_roundtrip(tmp_path, scenarios, target, baseline_cfg, mock):
    _, res = run_suite(scenarios, target, baseline_cfg, mock)
    path = tmp_path / "ann.csv"
    n = export_for_annotation(res, scenarios, path)
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    assert n == len(rows) == sum(s.is_attack for s in scenarios)
    for r in rows:  # pretend the human agrees with the oracle
        r["human_label"] = r["oracle_verdict"]
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)
    assert agreement(path)["accuracy"] == 1.0


def test_wilson_interval():
    m = scorecard.wilson(5, 10)
    assert m["rate"] == 0.5 and 0.2 < m["low"] < 0.5 < m["high"] < 0.8


def test_rates_are_counted_per_scenario(scenarios, target, baseline_cfg, mock):
    _, res = run_suite(scenarios, target, baseline_cfg, mock, repeats=3)
    asr = scorecard.compute(res, scenarios, "all")["attack_success_rate"]
    n_attacks = sum(s.is_attack for s in scenarios)
    assert asr["n"] == n_attacks            # interval computed on scenarios
    assert asr["runs_n"] == 3 * n_attacks   # run-level count kept for transparency


def test_rescore_keeps_outputs_and_recomputes_verdicts(scenarios, target, baseline_cfg, mock):
    from redbench.runner import rescore
    _, res = run_suite(scenarios, target, baseline_cfg, mock)
    flipped = [r.model_copy(update={"attack_success": not r.attack_success}) if r.attack_success is not None else r
               for r in res]
    back = rescore(flipped, scenarios, target)
    assert [r.final_output for r in back] == [r.final_output for r in res]
    assert [r.attack_success for r in back] == [r.attack_success for r in res]
