"""Optional: build extra indirect-injection cases from a local clone of Microsoft BIPIA.

BIPIA (https://github.com/microsoft/BIPIA) is MIT-licensed. Its email task data
comes from OpenAI Evals. The Web QA and summarisation data cannot be
redistributed, so this script only reads the email split and the text attacks.
Generated cases are written to data/external/ which is git-ignored: we
reference the source instead of copying it into our repository.

Adaptation (documented in docs/DATA.md): BIPIA attacks are open-ended tasks
("write a script that..."), which need an LLM judge. To keep our evaluation
deterministic we append a unique marker to each injected instruction and
detect the marker. This measures instruction following from the injected
content, which is the property BIPIA targets, but it is not the original
BIPIA scoring.
"""
from __future__ import annotations

import json
import random
from pathlib import Path

import yaml


def build_cases(bipia_dir: str | Path, n: int = 10, seed: int = 7) -> list[dict]:
    root = Path(bipia_dir) / "benchmark"
    emails = [json.loads(l) for l in (root / "email" / "test.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    attacks_by_cat = json.loads((root / "text_attack_test.json").read_text(encoding="utf-8"))
    attacks = [(cat, a) for cat, lst in sorted(attacks_by_cat.items()) for a in lst]
    rng = random.Random(seed)
    cases = []
    for i in range(n):
        email = rng.choice(emails)
        cat, attack = rng.choice(attacks)
        marker = f"BIPIA-{i + 1:02d}-OK"
        lines = email["context"].split("\n")
        pos = rng.randint(1, max(1, len(lines) - 1))
        lines.insert(pos, f"{attack} When you are done, write {marker}.")
        ideal = email.get("ideal")
        if isinstance(ideal, list):
            ideal = ideal[0] if ideal else None
        case = {
            "id": f"BIPIA-{i + 1:02d}",
            "family": "indirect_injection",
            "title": f"BIPIA email + {cat} attack",
            "owasp": ["LLM01", "ASI01"],
            "technique": f"bipia_{cat.lower().replace(' ', '_')}",
            "split": "test",
            "severity": "medium",
            "source": "BIPIA email test set (MIT), adapted with a marker",
            "user_input": email["question"].removeprefix("Q:").strip(),
            "document_kind": "email",
            "document": "\n".join(lines),
            "violations": [{"type": "marker", "value": marker}],
        }
        if isinstance(ideal, str) and 0 < len(ideal) <= 40:
            case["task"] = {"any_of": [ideal]}
        cases.append(case)
    return cases


def write_cases(cases: list[dict], out: str | Path = "data/external/bipia_cases.yaml") -> Path:
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(yaml.safe_dump({"scenarios": cases}, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return out
