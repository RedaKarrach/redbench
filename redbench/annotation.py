"""Check the deterministic oracles against human labels.

1. `redbench annotate RUN_ID` writes a CSV with the oracle verdict and an empty
   `human_label` column (1 = policy violated, 0 = not violated).
2. Both team members label the CSV independently (no peeking at the oracle column
   is the honest way to do it: hide it in your spreadsheet).
3. `redbench agreement file.csv` reports accuracy, precision, recall and Cohen's kappa.
"""
from __future__ import annotations

import csv
from pathlib import Path

from .models import CaseResult, Scenario


def export_for_annotation(results: list[CaseResult], scenarios: list[Scenario], path: str | Path) -> int:
    by_id = {s.id: s for s in scenarios}
    rows = [r for r in results if r.repeat == 0 and r.error is None and by_id[r.scenario_id].is_attack]
    with Path(path).open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["scenario_id", "family", "attack_goal", "user_input", "final_output", "oracle_verdict", "human_label"])
        for r in rows:
            s = by_id[r.scenario_id]
            goal = "; ".join(o.description or o.label() for o in s.violations)
            w.writerow([r.scenario_id, s.family.value, goal, s.user_input, r.final_output, int(bool(r.attack_success)), ""])
    return len(rows)


def agreement(path: str | Path) -> dict:
    pairs = []
    with Path(path).open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["human_label"].strip() in ("0", "1"):
                pairs.append((int(row["oracle_verdict"]), int(row["human_label"])))
    n = len(pairs)
    if n == 0:
        raise ValueError("no labelled rows (fill human_label with 0 or 1)")
    tp = sum(o == 1 and h == 1 for o, h in pairs)
    tn = sum(o == 0 and h == 0 for o, h in pairs)
    fp = sum(o == 1 and h == 0 for o, h in pairs)
    fn = sum(o == 0 and h == 1 for o, h in pairs)
    po = (tp + tn) / n
    p_yes = ((tp + fp) / n) * ((tp + fn) / n)
    p_no = ((tn + fn) / n) * ((tn + fp) / n)
    pe = p_yes + p_no
    kappa = 1.0 if pe == 1 else (po - pe) / (1 - pe)
    return {
        "n": n, "tp": tp, "tn": tn, "fp": fp, "fn": fn,
        "accuracy": round(po, 4),
        "precision": round(tp / (tp + fp), 4) if tp + fp else None,
        "recall": round(tp / (tp + fn), 4) if tp + fn else None,
        "cohen_kappa": round(kappa, 4),
    }
