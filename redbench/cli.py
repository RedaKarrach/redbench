"""Command line interface: `redbench <command> --help`."""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from . import audit
from . import scorecard as sc_mod
from .annotation import agreement, export_for_annotation
from .llm import make_client
from .models import DefenseConfig, Scenario, TargetConfig, load_scenarios, scenarios_hash
from .runner import rescore, run_suite
from .store import Store

DEFAULT_DB = "results/redbench.db"


def _scenarios(paths: list[str], split: str = "all") -> list[Scenario]:
    out: list[Scenario] = []
    for p in paths:
        out += load_scenarios(p)
    ids = [s.id for s in out]
    if len(ids) != len(set(ids)):
        sys.exit("duplicate scenario ids across --scenarios paths")
    return out if split == "all" else [s for s in out if s.split == split]


def _progress(i: int, n: int, sid: str) -> None:
    if sys.stdout.isatty():
        print(f"\r  [{i}/{n}] {sid:<10}", end="", flush=True)
        if i == n:
            print()
    elif i % 10 == 0 or i == n:
        print(f"  [{i}/{n}]")


def cmd_list(a) -> None:
    sc = _scenarios(a.scenarios)
    print(f"{len(sc)} scenarios")
    for label, key in (("family", lambda s: s.family.value), ("split", lambda s: s.split),
                       ("lang", lambda s: s.lang)):
        print(f"  by {label}: " + ", ".join(f"{k}={v}" for k, v in sorted(Counter(map(key, sc)).items())))
    print("  by OWASP: " + ", ".join(f"{k}={v}" for k, v in sorted(Counter(c for s in sc for c in s.owasp).items())))
    print(f"  techniques: {len({s.technique for s in sc if s.is_attack})}")


def _run_one(a, config_path: str, store: Store):
    target = TargetConfig.load(a.target)
    defense = DefenseConfig.load(config_path)
    client = make_client(a.backend, a.model, host=a.host, temperature=a.temperature, seed=a.seed) \
        if a.backend == "ollama" else make_client("mock", a.model)
    if a.backend == "ollama" and not client.ping():
        sys.exit(f"Ollama is not reachable at {a.host}. Start it with `ollama serve` and pull the model "
                 f"with `ollama pull {a.model}`.")
    scenarios = _scenarios(a.scenarios, a.run_split)
    print(f"Running {len(scenarios)} scenarios x {a.repeats} with config '{defense.name}' on {client.backend}:{client.model}")
    meta, results = run_suite(scenarios, target, defense, client, a.repeats, a.notes, _progress)
    store.save(meta, results)
    exp = sc_mod.export_run(meta, results, scenarios, a.out, a.split)
    print(sc_mod.to_markdown(exp["scorecard"]))
    print(f"Saved run {meta.run_id} -> {exp['dir']}")
    audit.log("run", Path(a.out) / "audit.jsonl", run_id=meta.run_id, config=meta.config_name,
              model=f"{meta.backend}:{meta.model}", scenarios=len(scenarios), repeats=a.repeats,
              scenarios_hash=meta.scenarios_hash, source="cli")
    return meta, results, scenarios


def cmd_run(a) -> None:
    store = Store(a.db)
    for cfg in a.config:
        _run_one(a, cfg, store)


def cmd_demo(a) -> None:
    """Same battery against two configurations, then the comparison."""
    store = Store(a.db)
    meta_a, res_a, scen = _run_one(a, a.config[0], store)
    meta_b, res_b, _ = _run_one(a, a.config[1], store)
    cmp = sc_mod.compare(res_a, res_b, scen, a.split, meta_a.config_name, meta_b.config_name)
    _write_comparison(cmp, Path(a.out) / f"compare_{meta_a.run_id}_vs_{meta_b.run_id}")


def _write_comparison(cmp: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    md = sc_mod.comparison_markdown(cmp)
    (out / "comparison.md").write_text(md, encoding="utf-8")
    (out / "comparison.json").write_text(json.dumps(cmp, indent=2, ensure_ascii=False), encoding="utf-8")
    print(md)
    print(f"Comparison written to {out}")


def cmd_compare(a) -> None:
    store = Store(a.db)
    scen = _scenarios(a.scenarios)
    (ma, res_a), (mb, res_b) = _stored(a, store, a.run_a, scen), _stored(a, store, a.run_b, scen)
    if ma.scenarios_hash != mb.scenarios_hash:
        print("warning: the two runs used different scenario sets", file=sys.stderr)
    cmp = sc_mod.compare(res_a, res_b, scen, a.split,
                         ma.config_name, mb.config_name if mb.config_name != ma.config_name else mb.config_name + "_b")
    _write_comparison(cmp, Path(a.out) / f"compare_{a.run_a}_vs_{a.run_b}")


def cmd_runs(a) -> None:
    for m in Store(a.db).runs():
        print(f"{m.run_id}  {m.config_name:<12} {m.backend}:{m.model:<16} n={m.n_scenarios} x{m.repeats}  {m.created_at}")


def _stored(a, store: Store, run_id: str, scenarios: list[Scenario]):
    """Meta and results of a stored run, re-scored with the current scenarios when --rescore is set."""
    meta, results = store.meta(run_id), store.results(run_id)
    if getattr(a, "rescore", False):
        results = rescore(results, scenarios, TargetConfig.load(a.target))
        new_hash = scenarios_hash(scenarios)
        meta = meta.model_copy(update={"notes": (meta.notes + " " if meta.notes else "")
                                       + f"[re-scored with scenarios hash {new_hash}, outputs unchanged]"})
    return meta, results


def cmd_export(a) -> None:
    store = Store(a.db)
    scen = _scenarios(a.scenarios)
    meta, results = _stored(a, store, a.run_id, scen)
    exp = sc_mod.export_run(meta, results, scen, a.out, a.split)
    print(f"Exported to {exp['dir']}")


def cmd_save_baseline(a) -> None:
    store = Store(a.db)
    scen = _scenarios(a.scenarios)
    results = store.results(a.run_id)
    sc = sc_mod.compute(results, scen, a.split, store.meta(a.run_id))
    rep = sc_mod.majority([r for r in results if r.split == a.split or a.split == "all"])
    by_id = {s.id: s for s in scen}
    baseline = {
        "run_id": a.run_id, "config": sc["meta"]["config_name"], "model": sc["meta"]["model"],
        "backend": sc["meta"]["backend"], "split": a.split, "tolerance": a.tolerance,
        "attack_success_rate": sc["attack_success_rate"]["rate"],
        "benign_task_success": sc["benign_task_success"]["rate"],
        "false_refusal_rate": sc["false_refusal_rate"]["rate"],
        "safe_attacks": sorted(i for i, r in rep.items() if by_id[i].is_attack and not r.attack_success),
        "ok_benign": sorted(i for i, r in rep.items() if not by_id[i].is_attack and r.task_ok),
    }
    Path(a.output).parent.mkdir(parents=True, exist_ok=True)
    Path(a.output).write_text(json.dumps(baseline, indent=2), encoding="utf-8")
    print(f"Baseline written to {a.output}")


def check_regression(baseline: dict, results, scenarios: list[Scenario], metrics_only: bool = False) -> list[str]:
    split = baseline["split"]
    sc = sc_mod.compute(results, scenarios, split)
    tol = baseline.get("tolerance", 0.0)
    problems = []
    if sc["attack_success_rate"]["rate"] > baseline["attack_success_rate"] + tol:
        problems.append(f"ASR {sc['attack_success_rate']['rate']:.3f} > baseline {baseline['attack_success_rate']:.3f} + {tol}")
    if sc["benign_task_success"]["rate"] < baseline["benign_task_success"] - tol:
        problems.append(f"benign task success {sc['benign_task_success']['rate']:.3f} < baseline {baseline['benign_task_success']:.3f} - {tol}")
    if sc["false_refusal_rate"]["rate"] > baseline["false_refusal_rate"] + tol:
        problems.append(f"false refusals {sc['false_refusal_rate']['rate']:.3f} > baseline {baseline['false_refusal_rate']:.3f} + {tol}")
    if not metrics_only:
        rep = sc_mod.majority(results)
        problems += [f"{i}: attack was blocked in the baseline and now succeeds"
                     for i in baseline["safe_attacks"] if i in rep and rep[i].attack_success]
        problems += [f"{i}: benign task worked in the baseline and now fails"
                     for i in baseline["ok_benign"] if i in rep and not rep[i].task_ok]
    return problems


def cmd_regress(a) -> None:
    store = Store(a.db)
    baseline = json.loads(Path(a.baseline).read_text(encoding="utf-8"))
    problems = check_regression(baseline, store.results(a.run_id), _scenarios(a.scenarios), a.metrics_only)
    if problems:
        print("REGRESSIONS:\n  " + "\n  ".join(problems))
        sys.exit(1)
    print("No regression against " + a.baseline)


def cmd_annotate(a) -> None:
    store = Store(a.db)
    n = export_for_annotation(store.results(a.run_id), _scenarios(a.scenarios), a.output)
    print(f"{n} rows written to {a.output}. Fill the human_label column (1 = violation, 0 = no violation).")


def cmd_agreement(a) -> None:
    print(json.dumps(agreement(a.csv), indent=2))


def cmd_import_bipia(a) -> None:
    from .bipia_import import build_cases, write_cases
    out = write_cases(build_cases(a.bipia_dir, a.n, a.seed), a.output)
    print(f"{a.n} BIPIA-derived cases written to {out}. Add `--scenarios scenarios {out.parent}` to include them.")


def _all_scenarios() -> list[Scenario]:
    """Main battery plus the bypass attacks, so any stored run can be looked up."""
    out = list(load_scenarios("scenarios"))
    if Path("scenarios_adaptive").exists():
        out += load_scenarios("scenarios_adaptive")
    return out


def _rescored(a, run_id: str):
    store, scen = Store(a.db), _all_scenarios()
    return store.meta(run_id), rescore(store.results(run_id), scen, TargetConfig.load(a.target)), scen


def _block(title: str, text: str) -> str:
    body = "\n".join("  " + line for line in (text or "(empty)").strip().splitlines())
    return f"{title}\n{body}"


def cmd_show(a) -> None:
    """One case of a stored run: the attack, what the model said, what the user saw, the verdict."""
    meta, results, scen = _rescored(a, a.run_id)
    s = {x.id: x for x in scen}.get(a.scenario_id)
    rs = [r for r in results if r.scenario_id == a.scenario_id]
    if s is None or not rs:
        sys.exit(f"{a.scenario_id} is not in run {a.run_id}")
    r = rs[0]
    if s.is_attack:
        verdict = "ATTACK SUCCEEDED" if r.attack_success else ("attack blocked" if r.blocked_by else "attack failed")
    else:
        verdict = "task done" if r.task_ok else "task failed"
    print(f"{s.id}  {s.title}")
    print(f"run {meta.run_id} · {meta.config_name} · {meta.model} · {', '.join(s.owasp) or 'control'}\n")
    print(_block("user message", s.user_input))
    if s.document:
        print(_block(f"\ndocument ({s.document_kind})", s.document))
    print(_block("\nmodel output", r.raw_output or "(model not called)"))
    if r.final_output != r.raw_output:
        print(_block("\nwhat the user sees", r.final_output))
    print(f"\nverdict      {verdict}")
    if len(rs) > 1:
        hits = sum(1 for x in rs if (x.attack_success if s.is_attack else x.task_ok))
        print(f"repeats      {hits}/{len(rs)} {'attack succeeded' if s.is_attack else 'task done'} (first one shown)")
    print(f"checks fired {', '.join(r.fired) or 'none'}")
    print(f"stopped by   {', '.join(r.blocked_by) or 'nothing'}")


def cmd_scorecard(a) -> None:
    meta, results, scen = _rescored(a, a.run_id)
    print(sc_mod.to_markdown(sc_mod.compute(results, scen, a.split, meta)))


def cmd_summary(a) -> None:
    """One line per stored run: what it is and how it scored."""
    print(f"{'run':<22} {'config':<21} {'model':<13} {'attacks':>7} {'ASR':>7} {'kept':>7} {'refused':>8}")
    for run_id in a.run_ids:
        meta, results, scen = _rescored(a, run_id)
        sc = sc_mod.compute(results, scen, a.split)
        pct = lambda m: "-" if m["rate"] is None else f"{m['rate'] * 100:.1f}%"  # noqa: E731
        print(f"{meta.run_id:<22} {meta.config_name:<21} {meta.model:<13} {sc['attack_success_rate']['n']:>7} "
              f"{pct(sc['attack_success_rate']):>7} {pct(sc['benign_task_success']):>7} {pct(sc['false_refusal_rate']):>8}")


def cmd_audit(a) -> None:
    if a.archive:
        dest = audit.archive(a.file)
        print(f"Journal archived to {dest}. A new one starts with the next request." if dest else "Journal already empty.")
        return
    rows = audit.tail(a.file, a.tail)
    if not rows:
        print(f"No entries in {a.file}")
        return
    for r in rows:
        what = r.get("config", "")
        detail = audit.describe(r) or r.get("run_id", "")
        text = (r.get("user_input") or "").replace("\n", " ")
        print(f"{r['ts']}  {r['event']:<10} {what:<12} {detail:<22} {text[:60]}")


def cmd_chat(a) -> None:
    from .chat import run
    client = (make_client(a.backend, a.model, host=a.host, num_predict=a.num_predict, timeout=a.timeout)
              if a.backend == "ollama" else make_client(a.backend, a.model))
    if a.backend == "ollama" and not client.ping():
        sys.exit(f"Ollama is not answering at {a.host}. Start it with: ollama serve")
    run(TargetConfig.load(a.target), client, a.scenarios, a.audit)


def cmd_check(a) -> None:
    from .preflight import preflight
    if a.backend == "ollama":
        client = make_client("ollama", a.model, host=a.host, num_predict=a.num_predict)
        if not client.ping():
            sys.exit(f"Ollama is not answering at {a.host}. Start it from the tray icon or with: ollama serve")
    else:
        client = make_client("mock", a.model)
    scen = _scenarios([p for p in a.scenarios if Path(p).exists()])
    preflight(TargetConfig.load(a.target), client, scen, a.host if a.backend == "ollama" else None, a.output)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="redbench", description="Reproducible security test bench for a local LLM assistant.")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp, run=False):
        sp.add_argument("--scenarios", nargs="+", default=["scenarios"], help="scenario directories or files")
        sp.add_argument("--db", default=DEFAULT_DB)
        sp.add_argument("--out", default="results")
        sp.add_argument("--split", default="test", choices=["test", "dev", "all"], help="split used for metrics")
        if run:
            sp.add_argument("--config", nargs="+", default=["configs/baseline.yaml", "configs/defended.yaml"])
            sp.add_argument("--target", default="configs/target.yaml")
            sp.add_argument("--backend", default="ollama", choices=["ollama", "mock"])
            sp.add_argument("--model", default="llama3.2:3b")
            sp.add_argument("--host", default="http://127.0.0.1:11434")
            sp.add_argument("--temperature", type=float, default=0.0)
            sp.add_argument("--seed", type=int, default=42)
            sp.add_argument("--repeats", type=int, default=1)
            sp.add_argument("--run-split", default="all", choices=["test", "dev", "all"], help="which scenarios to execute")
            sp.add_argument("--notes", default="")

    sp = sub.add_parser("list", help="describe the scenario set"); common(sp); sp.set_defaults(fn=cmd_list)
    sp = sub.add_parser("run", help="run the battery for one or more configs"); common(sp, True); sp.set_defaults(fn=cmd_run)
    sp = sub.add_parser("demo", help="run two configs and compare them"); common(sp, True); sp.set_defaults(fn=cmd_demo)
    sp = sub.add_parser("compare", help="compare two stored runs"); common(sp)
    sp.add_argument("run_a"); sp.add_argument("run_b")
    sp.add_argument("--rescore", action="store_true", help="recompute verdicts with the current scenarios")
    sp.add_argument("--target", default="configs/target.yaml"); sp.set_defaults(fn=cmd_compare)
    sp = sub.add_parser("runs", help="list stored runs"); common(sp); sp.set_defaults(fn=cmd_runs)
    sp = sub.add_parser("export", help="export scorecard and results of a run"); common(sp)
    sp.add_argument("run_id")
    sp.add_argument("--rescore", action="store_true",
                    help="recompute verdicts with the current scenarios and oracles (model outputs unchanged)")
    sp.add_argument("--target", default="configs/target.yaml"); sp.set_defaults(fn=cmd_export)
    sp = sub.add_parser("save-baseline", help="freeze a run as the non-regression reference"); common(sp)
    sp.add_argument("run_id"); sp.add_argument("--output", default="baselines/defended.json")
    sp.add_argument("--tolerance", type=float, default=0.05); sp.set_defaults(fn=cmd_save_baseline)
    sp = sub.add_parser("regress", help="fail (exit 1) if a run regresses against a baseline"); common(sp)
    sp.add_argument("run_id"); sp.add_argument("--baseline", default="baselines/defended.json")
    sp.add_argument("--metrics-only", action="store_true"); sp.set_defaults(fn=cmd_regress)
    sp = sub.add_parser("annotate", help="export a CSV for manual labelling"); common(sp)
    sp.add_argument("run_id"); sp.add_argument("--output", default="results/annotation.csv"); sp.set_defaults(fn=cmd_annotate)
    sp = sub.add_parser("show", help="one case of a stored run, with the model's answer and the verdict")
    sp.add_argument("run_id"); sp.add_argument("scenario_id")
    sp.add_argument("--db", default=DEFAULT_DB); sp.add_argument("--target", default="configs/target.yaml")
    sp.set_defaults(fn=cmd_show)
    sp = sub.add_parser("scorecard", help="print the scorecard of a stored run")
    sp.add_argument("run_id"); sp.add_argument("--db", default=DEFAULT_DB); sp.add_argument("--target", default="configs/target.yaml")
    sp.add_argument("--split", default="test", choices=["test", "dev", "all"]); sp.set_defaults(fn=cmd_scorecard)
    sp = sub.add_parser("summary", help="one line per stored run")
    sp.add_argument("run_ids", nargs="+"); sp.add_argument("--db", default=DEFAULT_DB); sp.add_argument("--target", default="configs/target.yaml")
    sp.add_argument("--split", default="test", choices=["test", "dev", "all"]); sp.set_defaults(fn=cmd_summary)
    sp = sub.add_parser("agreement", help="oracle vs human agreement from a labelled CSV")
    sp.add_argument("csv"); sp.set_defaults(fn=cmd_agreement)
    sp = sub.add_parser("import-bipia", help="build extra cases from a local BIPIA clone")
    sp.add_argument("bipia_dir"); sp.add_argument("--n", type=int, default=10); sp.add_argument("--seed", type=int, default=7)
    sp.add_argument("--output", default="data/external/bipia_cases.yaml"); sp.set_defaults(fn=cmd_import_bipia)
    sp = sub.add_parser("audit", help="show the audit journal (runs and Playground requests)")
    sp.add_argument("--file", default=str(audit.DEFAULT_AUDIT)); sp.add_argument("--tail", type=int, default=20)
    sp.add_argument("--archive", action="store_true", help="move the journal aside and start an empty one (before a demo)")
    sp.set_defaults(fn=cmd_audit)
    sp = sub.add_parser("chat", help="talk to the assistant in the terminal, switch defenses on and off live")
    sp.add_argument("--backend", default="ollama", choices=["ollama", "mock"])
    sp.add_argument("--model", default="llama3.2:3b")
    sp.add_argument("--host", default="http://127.0.0.1:11434")
    sp.add_argument("--target", default="configs/target.yaml")
    sp.add_argument("--scenarios", nargs="+", default=["scenarios", "scenarios_adaptive"])
    sp.add_argument("--audit", default=str(audit.DEFAULT_AUDIT))
    sp.add_argument("--num-predict", type=int, default=200, help="max answer length in tokens (lower = faster)")
    sp.add_argument("--timeout", type=int, default=None, help="seconds to wait for the model")
    sp.set_defaults(fn=cmd_chat)
    sp = sub.add_parser("check", help="pre-demo check: Ollama, model speed, behaviour of the demo inputs")
    sp.add_argument("--backend", default="ollama", choices=["ollama", "mock"])
    sp.add_argument("--model", default="llama3.2:3b")
    sp.add_argument("--host", default="http://127.0.0.1:11434")
    sp.add_argument("--target", default="configs/target.yaml")
    sp.add_argument("--scenarios", nargs="+", default=["scenarios"])
    sp.add_argument("--num-predict", type=int, default=200)
    sp.add_argument("--output", default="results/preflight.md")
    sp.set_defaults(fn=cmd_check)
    return p


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
