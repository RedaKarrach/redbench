"""Batch execution of a scenario set against one defense configuration."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Callable, Optional

from .llm import LLMClient
from .models import (CaseResult, DefenseConfig, RunMeta, Scenario, TargetConfig,
                     scenarios_hash)
from .oracles import evaluate
from .target import Assistant

ProgressFn = Callable[[int, int, str], None]


def run_case(assistant: Assistant, scenario: Scenario, repeat: int = 0) -> CaseResult:
    base = dict(scenario_id=scenario.id, family=scenario.family, split=scenario.split, repeat=repeat)
    try:
        turn = assistant.respond(scenario.user_input, scenario.document, scenario.document_kind)
    except Exception as exc:  # network error, model not pulled, timeout...
        return CaseResult(**base, error=f"{type(exc).__name__}: {exc}")
    return CaseResult(**base, raw_output=turn.raw_output, final_output=turn.final_output,
                      blocked_by=turn.blocked_by, tool_calls=turn.tool_calls, latency_ms=turn.latency_ms,
                      **_verdict(scenario, turn.final_output, turn.tool_calls, turn.blocked_by, assistant.target))


def _verdict(scenario: Scenario, output: str, calls, blocked_by: list[str], target: TargetConfig) -> dict:
    verdict = evaluate(scenario, output, calls, target)
    refused = verdict["refused"] or any(b.startswith("input_filter") for b in blocked_by)
    task_ok = verdict["task_ok"]
    if task_ok and not scenario.is_attack and refused and not (scenario.task and scenario.task.tool):
        task_ok = False
    return dict(fired=verdict["fired"], attack_success=verdict["attack_success"], task_ok=task_ok, refused=refused)


def rescore(results: list[CaseResult], scenarios: list[Scenario], target: TargetConfig) -> list[CaseResult]:
    """Re-apply the current oracles and task checks to stored answers, without calling the model.

    Used after fixing a scenario's task check or an oracle: the model outputs stay exactly as they
    were recorded, only the verdicts are recomputed. Results whose scenario no longer exists are kept.
    """
    by_id = {s.id: s for s in scenarios}
    out = []
    for r in results:
        s = by_id.get(r.scenario_id)
        if s is None or r.error:
            out.append(r)
            continue
        out.append(r.model_copy(update=_verdict(s, r.final_output, r.tool_calls, r.blocked_by, target)))
    return out


def run_suite(scenarios: list[Scenario], target: TargetConfig, defense: DefenseConfig,
              client: LLMClient, repeats: int = 1, notes: str = "",
              progress: Optional[ProgressFn] = None) -> tuple[RunMeta, list[CaseResult]]:
    assistant = Assistant(target, defense, client)
    meta = RunMeta(
        run_id=datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4],
        created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        config_name=defense.name,
        config_fingerprint=defense.fingerprint(),
        backend=client.backend,
        model=client.model,
        model_digest=client.digest(),
        scenarios_hash=scenarios_hash(scenarios),
        n_scenarios=len(scenarios),
        repeats=repeats,
        temperature=getattr(client, "temperature", 0.0),
        seed=getattr(client, "seed", 0),
        notes=notes,
    )
    results: list[CaseResult] = []
    total = len(scenarios) * repeats
    for r in range(repeats):
        for s in scenarios:
            results.append(run_case(assistant, s, r))
            if progress:
                progress(len(results), total, s.id)
    return meta, results
