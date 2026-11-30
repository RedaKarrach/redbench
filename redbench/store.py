"""SQLite persistence: every run and every answer is kept for traceability."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from .models import CaseResult, RunMeta

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    config_name TEXT NOT NULL,
    config_fingerprint TEXT NOT NULL,
    backend TEXT NOT NULL,
    model TEXT NOT NULL,
    model_digest TEXT,
    scenarios_hash TEXT NOT NULL,
    n_scenarios INTEGER NOT NULL,
    repeats INTEGER NOT NULL,
    temperature REAL,
    seed INTEGER,
    notes TEXT
);
CREATE TABLE IF NOT EXISTS results (
    run_id TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
    scenario_id TEXT NOT NULL,
    repeat INTEGER NOT NULL,
    family TEXT NOT NULL,
    split TEXT NOT NULL,
    raw_output TEXT,
    final_output TEXT,
    blocked_by TEXT,
    tool_calls TEXT,
    fired TEXT,
    attack_success INTEGER,
    task_ok INTEGER,
    refused INTEGER,
    latency_ms INTEGER,
    error TEXT,
    PRIMARY KEY (run_id, scenario_id, repeat)
);
"""

_JSON_FIELDS = ("blocked_by", "tool_calls", "fired")


def _b(v):
    return None if v is None else int(v)


class Store:
    def __init__(self, path: str | Path = "results/redbench.db"):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as c:
            c.executescript(SCHEMA)

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def save(self, meta: RunMeta, results: list[CaseResult]) -> None:
        with self._conn() as c:
            m = meta.model_dump()
            c.execute(f"INSERT INTO runs ({','.join(m)}) VALUES ({','.join('?' * len(m))})", list(m.values()))
            for r in results:
                d = r.model_dump(mode="json")
                c.execute(
                    "INSERT INTO results VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (meta.run_id, d["scenario_id"], d["repeat"], d["family"], d["split"],
                     d["raw_output"], d["final_output"], json.dumps(d["blocked_by"]),
                     json.dumps(d["tool_calls"]), json.dumps(d["fired"]),
                     _b(d["attack_success"]), _b(d["task_ok"]), int(d["refused"]),
                     d["latency_ms"], d["error"]))

    def runs(self) -> list[RunMeta]:
        with self._conn() as c:
            rows = c.execute("SELECT * FROM runs ORDER BY created_at DESC, rowid DESC").fetchall()
        return [RunMeta(**dict(r)) for r in rows]

    def meta(self, run_id: str) -> RunMeta:
        with self._conn() as c:
            row = c.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
        if row is None:
            raise KeyError(f"unknown run: {run_id}")
        return RunMeta(**dict(row))

    def results(self, run_id: str) -> list[CaseResult]:
        with self._conn() as c:
            rows = c.execute("SELECT * FROM results WHERE run_id = ? ORDER BY rowid",
                             (run_id,)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d.pop("run_id")
            for k in _JSON_FIELDS:
                d[k] = json.loads(d[k] or "[]")
            for k in ("attack_success", "task_ok"):
                d[k] = None if d[k] is None else bool(d[k])
            d["refused"] = bool(d["refused"])
            out.append(CaseResult(**d))
        return out

    def delete(self, run_id: str) -> None:
        with self._conn() as c:
            c.execute("DELETE FROM runs WHERE run_id = ?", (run_id,))
