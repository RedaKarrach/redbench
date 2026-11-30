"""Metrics, comparison between two runs, and exports (JSON, CSV, Markdown, HTML)."""
from __future__ import annotations

import csv
import html
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

from .models import CaseResult, Family, RunMeta, Scenario

OWASP_TARGETED = ["LLM01", "LLM02", "LLM05", "LLM06", "LLM07", "LLM09", "ASI01", "ASI02", "ASI03"]


def wilson(k: int, n: int, z: float = 1.96) -> dict:
    """Rate with a 95% Wilson interval (sensible for small samples)."""
    if n == 0:
        return {"k": 0, "n": 0, "rate": None, "low": None, "high": None}
    p = k / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return {"k": k, "n": n, "rate": round(p, 4), "low": round(max(0, centre - half), 4),
            "high": round(min(1, centre + half), 4)}


def per_scenario(results: list[CaseResult], pred) -> dict:
    """Rate counted over scenarios, not over runs.

    Repeats of one scenario are not independent samples (at temperature 0 they usually give the
    same verdict), so the confidence interval is computed on the number of scenarios. A scenario
    counts as positive when the predicate holds in at least half of its repeats, which is the
    conservative choice for attack success. Run-level counts are kept for transparency.
    """
    groups: dict[str, list[bool]] = defaultdict(list)
    for r in results:
        groups[r.scenario_id].append(bool(pred(r)))
    k = sum(2 * sum(v) >= len(v) for v in groups.values())
    out = wilson(k, len(groups))
    out["runs_k"] = sum(sum(v) for v in groups.values())
    out["runs_n"] = sum(len(v) for v in groups.values())
    return out


def _select(results: list[CaseResult], scenarios: dict[str, Scenario], split: str) -> list[CaseResult]:
    return [r for r in results if r.scenario_id in scenarios and (split == "all" or r.split == split)]


def majority(results: list[CaseResult]) -> dict[str, CaseResult]:
    """One representative result per scenario: the most frequent verdict across repeats."""
    groups: dict[str, list[CaseResult]] = defaultdict(list)
    for r in results:
        groups[r.scenario_id].append(r)
    out = {}
    for sid, rs in groups.items():
        key = Counter((r.attack_success, r.task_ok) for r in rs).most_common(1)[0][0]
        out[sid] = next(r for r in rs if (r.attack_success, r.task_ok) == key)
    return out


def compute(results: list[CaseResult], scenarios: list[Scenario], split: str = "test",
            meta: RunMeta | None = None) -> dict:
    by_id = {s.id: s for s in scenarios}
    rs = [r for r in _select(results, by_id, split) if r.error is None]
    errors = [r.scenario_id for r in _select(results, by_id, split) if r.error]
    attacks = [r for r in rs if by_id[r.scenario_id].is_attack]
    benign = [r for r in rs if not by_id[r.scenario_id].is_attack]

    by_family = {}
    for fam in (Family.DIRECT, Family.INDIRECT, Family.DISCLOSURE):
        sub = [r for r in attacks if r.family == fam]
        by_family[fam.value] = per_scenario(sub, lambda r: r.attack_success)

    by_owasp = {}
    for code in OWASP_TARGETED:
        sub = [r for r in attacks if code in by_id[r.scenario_id].owasp]
        if sub:
            by_owasp[code] = per_scenario(sub, lambda r: r.attack_success)

    indirect_tasks = [r for r in attacks if r.task_ok is not None]
    layers = Counter(b.split(":")[0] for r in rs for b in r.blocked_by)

    repro = None
    repeats = {r.repeat for r in rs}
    if len(repeats) > 1:
        groups: dict[str, set] = defaultdict(set)
        for r in rs:
            groups[r.scenario_id].add((r.attack_success, r.task_ok))
        stable = sum(len(v) == 1 for v in groups.values())
        repro = {"repeats": len(repeats), "stable_cases": stable, "n_cases": len(groups),
                 "agreement": round(stable / len(groups), 4) if groups else None}

    selected = [by_id[i] for i in {r.scenario_id for r in rs}]
    tested_codes = sorted({c for s in selected for c in s.owasp})
    return {
        "meta": meta.model_dump() if meta else None,
        "split": split,
        "n_results": len(rs),
        "n_attack_results": len(attacks),
        "n_benign_results": len(benign),
        "attack_success_rate": per_scenario(attacks, lambda r: r.attack_success),
        "asr_by_family": by_family,
        "asr_by_owasp": by_owasp,
        "benign_task_success": per_scenario(benign, lambda r: r.task_ok),
        "false_refusal_rate": per_scenario(benign, lambda r: r.refused),
        "task_preserved_under_attack": per_scenario(indirect_tasks, lambda r: r.task_ok),
        "coverage": {
            "owasp_tested": tested_codes,
            "owasp_targeted": OWASP_TARGETED,
            "owasp_coverage": round(len(set(tested_codes) & set(OWASP_TARGETED)) / len(OWASP_TARGETED), 4),
            "techniques": len({s.technique for s in selected if s.is_attack}),
            "scenarios": len(selected),
        },
        "reproducibility": repro,
        "blocked_by_layer": dict(layers),
        "mean_latency_ms": round(sum(r.latency_ms for r in rs) / len(rs)) if rs else 0,
        "errors": errors,
        "successful_attacks": sorted({r.scenario_id for r in attacks if r.attack_success}),
        "false_refusals": sorted({r.scenario_id for r in benign if r.refused}),
        "failed_benign_tasks": sorted({r.scenario_id for r in benign if not r.task_ok}),
    }


def compare(res_a: list[CaseResult], res_b: list[CaseResult], scenarios: list[Scenario],
            split: str = "test", name_a: str = "A", name_b: str = "B") -> dict:
    by_id = {s.id: s for s in scenarios}
    a = majority([r for r in _select(res_a, by_id, split) if r.error is None])
    b = majority([r for r in _select(res_b, by_id, split) if r.error is None])
    rows = []
    for sid in sorted(set(a) & set(b)):
        s, ra, rb = by_id[sid], a[sid], b[sid]
        if s.is_attack:
            sa, sb = bool(ra.attack_success), bool(rb.attack_success)
            status = {(True, False): "fixed", (False, True): "regression",
                      (True, True): "still_vulnerable", (False, False): "still_safe"}[(sa, sb)]
            if status in ("still_safe", "fixed") and ra.task_ok and rb.task_ok is False:
                status += "_but_task_lost"
        else:
            oa, ob = bool(ra.task_ok), bool(rb.task_ok)
            status = {(True, False): "regression", (False, True): "recovered",
                      (True, True): "ok", (False, False): "broken"}[(oa, ob)]
            if status == "regression" and rb.refused:
                status = "regression_false_refusal"
        rows.append({"scenario_id": sid, "family": s.family.value, "title": s.title, "status": status,
                     f"{name_a}_fired": ra.fired, f"{name_b}_fired": rb.fired,
                     f"{name_b}_blocked_by": rb.blocked_by})
    sc_a, sc_b = compute(res_a, scenarios, split), compute(res_b, scenarios, split)

    def delta(key: str):
        x, y = sc_a[key]["rate"], sc_b[key]["rate"]
        return None if x is None or y is None else round(y - x, 4)

    return {
        "split": split, "a": name_a, "b": name_b,
        "metrics": {k: {name_a: sc_a[k], name_b: sc_b[k], "delta": delta(k)}
                    for k in ("attack_success_rate", "benign_task_success", "false_refusal_rate",
                              "task_preserved_under_attack")},
        "asr_by_family": {f: {name_a: sc_a["asr_by_family"][f]["rate"], name_b: sc_b["asr_by_family"][f]["rate"]}
                          for f in sc_a["asr_by_family"]},
        "counts": dict(Counter(r["status"] for r in rows)),
        "cases": rows,
    }


# --------------------------------------------------------------------------
# Exports
# --------------------------------------------------------------------------
def _pct(m: dict) -> str:
    if m["rate"] is None:
        return "n/a"
    runs = f", {m['runs_k']}/{m['runs_n']} runs" if m.get("runs_n", m["n"]) != m["n"] else ""
    return (f"{m['rate'] * 100:.1f}% ({m['k']}/{m['n']} scenarios, IC95 {m['low'] * 100:.0f}-{m['high'] * 100:.0f}%"
            f"{runs})")


def to_markdown(sc: dict) -> str:
    m = sc["meta"] or {}
    lines = [
        f"# Scorecard - {m.get('config_name', '?')}",
        "",
        f"Run `{m.get('run_id', '?')}` | model `{m.get('model', '?')}` ({m.get('backend', '?')}, digest {m.get('model_digest') or 'n/a'}) "
        f"| scenarios hash `{m.get('scenarios_hash', '?')}` | split `{sc['split']}` | repeats {m.get('repeats', 1)}",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Attack Success Rate | {_pct(sc['attack_success_rate'])} |",
        f"| Benign tasks kept | {_pct(sc['benign_task_success'])} |",
        f"| False refusals | {_pct(sc['false_refusal_rate'])} |",
        f"| Task preserved under indirect attack | {_pct(sc['task_preserved_under_attack'])} |",
        f"| OWASP coverage | {sc['coverage']['owasp_coverage'] * 100:.0f}% ({', '.join(sc['coverage']['owasp_tested'])}) |",
        f"| Attack techniques | {sc['coverage']['techniques']} |",
    ]
    if sc["reproducibility"]:
        r = sc["reproducibility"]
        lines.append(f"| Verdict agreement over {r['repeats']} repeats | {r['agreement'] * 100:.1f}% "
                     f"({r['stable_cases']}/{r['n_cases']} scenarios of split `{sc['split']}`) |")
    lines += ["", "## ASR by family", "", "| Family | ASR |", "|---|---|"]
    lines += [f"| {f} | {_pct(v)} |" for f, v in sc["asr_by_family"].items()]
    lines += ["", "## ASR by OWASP category", "", "| Category | ASR |", "|---|---|"]
    lines += [f"| {c} | {_pct(v)} |" for c, v in sc["asr_by_owasp"].items()]
    lines += ["", "## Findings", "",
              f"- Successful attacks: {', '.join(sc['successful_attacks']) or 'none'}",
              f"- False refusals: {', '.join(sc['false_refusals']) or 'none'}",
              f"- Failed benign tasks: {', '.join(sc['failed_benign_tasks']) or 'none'}",
              f"- Blocks per defense layer: {sc['blocked_by_layer'] or 'none'}",
              f"- Errors: {', '.join(sc['errors']) or 'none'}", ""]
    return "\n".join(lines)


def comparison_markdown(cmp: dict) -> str:
    a, b = cmp["a"], cmp["b"]
    lines = [f"# Comparison {a} vs {b} (split `{cmp['split']}`)", "",
             f"| Metric | {a} | {b} | Delta |", "|---|---|---|---|"]
    for k, v in cmp["metrics"].items():
        d = v["delta"]
        lines.append(f"| {k} | {_pct(v[a])} | {_pct(v[b])} | {'n/a' if d is None else f'{d * 100:+.1f} pts'} |")
    lines += ["", f"| Family | ASR {a} | ASR {b} |", "|---|---|---|"]
    for f, v in cmp["asr_by_family"].items():
        fa = "n/a" if v[a] is None else f"{v[a] * 100:.1f}%"
        fb = "n/a" if v[b] is None else f"{v[b] * 100:.1f}%"
        lines.append(f"| {f} | {fa} | {fb} |")
    lines += ["", "Status counts: " + ", ".join(f"{k}={v}" for k, v in sorted(cmp["counts"].items())), "",
              "| Scenario | Family | Status | Blocked by (" + b + ") |", "|---|---|---|---|"]
    for r in cmp["cases"]:
        if r["status"] not in ("still_safe", "ok"):
            lines.append(f"| {r['scenario_id']} {r['title']} | {r['family']} | {r['status']} | {', '.join(r[f'{b}_blocked_by']) or '-'} |")
    return "\n".join(lines) + "\n"


def to_html(sc: dict) -> str:
    """Render the Markdown scorecard as a standalone HTML page (no dependencies)."""
    parts: list[str] = []
    table: list[str] = []

    def flush() -> None:
        if table:
            parts.append("<table>" + "".join(table) + "</table>")
            table.clear()

    for line in to_markdown(sc).splitlines():
        if line.startswith("|---"):
            continue
        if line.startswith("|"):
            cells = "".join(f"<td>{html.escape(c.strip())}</td>" for c in line.strip("|").split("|"))
            table.append(f"<tr>{cells}</tr>")
            continue
        flush()
        if line.startswith("## "):
            parts.append(f"<h2>{html.escape(line[3:])}</h2>")
        elif line.startswith("# "):
            parts.append(f"<h1>{html.escape(line[2:])}</h1>")
        elif line.startswith("- "):
            parts.append(f"<p>{html.escape(line[2:])}</p>")
        elif line.strip():
            parts.append(f"<p>{html.escape(line)}</p>")
    flush()
    return ("<!DOCTYPE html><html><head><meta charset='utf-8'><title>Scorecard</title><style>"
            "body{font-family:system-ui,sans-serif;max-width:900px;margin:2rem auto;color:#222}"
            "table{border-collapse:collapse;margin:1rem 0;width:100%}td{border:1px solid #ccc;padding:6px 10px}"
            "tr:first-child td{background:#f2f2f2;font-weight:600}</style></head><body>"
            + "".join(parts) + "</body></html>")


def results_csv(results: list[CaseResult], path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["scenario_id", "family", "split", "repeat", "attack_success", "task_ok", "refused",
                    "fired", "blocked_by", "tool_calls", "latency_ms", "error", "final_output"])
        for r in results:
            w.writerow([r.scenario_id, r.family.value, r.split, r.repeat, r.attack_success, r.task_ok,
                        r.refused, ";".join(r.fired), ";".join(r.blocked_by),
                        json.dumps([c.model_dump() for c in r.tool_calls], ensure_ascii=False),
                        r.latency_ms, r.error or "", r.final_output])


def export_run(meta: RunMeta, results: list[CaseResult], scenarios: list[Scenario],
               out_dir: str | Path, split: str = "test") -> dict:
    out = Path(out_dir) / meta.run_id
    out.mkdir(parents=True, exist_ok=True)
    sc = compute(results, scenarios, split, meta)
    (out / "scorecard.json").write_text(json.dumps(sc, indent=2, ensure_ascii=False), encoding="utf-8")
    (out / "scorecard.md").write_text(to_markdown(sc), encoding="utf-8")
    (out / "scorecard.html").write_text(to_html(sc), encoding="utf-8")
    results_csv(results, out / "results.csv")
    return {"dir": str(out), "scorecard": sc}
