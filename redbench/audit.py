"""Audit journal: one JSON line per decision taken by the bench or the dashboard.

Runs are fully stored in SQLite (every prompt, raw answer, final answer and verdict).
This journal adds the interactive side: each Playground request, with the input, the
layers that acted and the verdict, so a live demo leaves a trace that can be checked later.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

# REDBENCH_AUDIT lets the tests write elsewhere, so they never pollute the demo journal.
DEFAULT_AUDIT = Path(os.environ.get("REDBENCH_AUDIT", Path("results") / "audit.jsonl"))


def log(event: str, path: str | Path = DEFAULT_AUDIT, **fields) -> dict:
    record = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "event": event, **fields}
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
    return record


def tail(path: str | Path = DEFAULT_AUDIT, n: int = 50) -> list[dict]:
    """The last `n` records, newest first. Unreadable lines are skipped."""
    path = Path(path)
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines()[-n:]:
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out[::-1]


def archive(path: str | Path = DEFAULT_AUDIT) -> Path | None:
    """Move the current journal aside (renamed with a timestamp) so a new session starts empty."""
    path = Path(path)
    if not path.exists() or path.stat().st_size == 0:
        return None
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    dest = path.with_name(f"{path.stem}-{stamp}{path.suffix}")
    path.rename(dest)
    return dest


def describe(r: dict) -> str:
    """One short line for any kind of entry."""
    if r.get("event") == "defense":
        return r.get("change", "")
    if r.get("event") == "run":
        return f"{r.get('scenarios', '')} cases x {r.get('repeats', '')}"
    return r.get("verdict", "")
