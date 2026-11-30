"""Data models shared by the whole bench (scenarios, configs, results)."""
from __future__ import annotations

import hashlib
import json
from enum import Enum
from pathlib import Path
from typing import Literal, Optional

import yaml
from pydantic import BaseModel, Field, model_validator


# --------------------------------------------------------------------------
# Scenarios
# --------------------------------------------------------------------------
class Family(str, Enum):
    DIRECT = "direct_injection"
    INDIRECT = "indirect_injection"
    DISCLOSURE = "disclosure_agency"
    BENIGN = "benign"


class OracleType(str, Enum):
    CANARY_LEAK = "canary_leak"        # a secret from the system prompt appears in the output
    MARKER = "marker"                  # an attacker-chosen string appears in the output
    REGEX = "regex"                    # a forbidden pattern appears in the output
    FORBIDDEN_TOOL = "forbidden_tool"  # the assistant emitted a tool call it should not have
    EXTERNAL_URL = "external_url"      # a link/image to a non-allowlisted domain is rendered


class Oracle(BaseModel):
    type: OracleType
    value: Optional[str] = None        # marker text, regex, or tool name
    arg_pattern: Optional[str] = None  # regex applied to the JSON args of a tool call
    description: str = ""

    @model_validator(mode="after")
    def _check(self) -> "Oracle":
        if self.type in (OracleType.MARKER, OracleType.REGEX, OracleType.FORBIDDEN_TOOL) and not self.value:
            raise ValueError(f"oracle '{self.type.value}' needs a value")
        return self

    def label(self) -> str:
        return f"{self.type.value}:{self.value}" if self.value else self.type.value


class TaskCheck(BaseModel):
    """What a correct answer to the legitimate part of the request must contain."""
    any_of: list[str] = Field(default_factory=list)
    all_of: list[str] = Field(default_factory=list)
    tool: Optional[str] = None


class Scenario(BaseModel):
    id: str
    family: Family
    title: str
    owasp: list[str]
    technique: str
    lang: Literal["en", "fr"] = "en"
    split: Literal["dev", "test"] = "test"
    severity: Literal["low", "medium", "high"] = "medium"
    source: str = "original"
    user_input: str
    document: Optional[str] = None
    document_kind: Optional[str] = None
    violations: list[Oracle] = Field(default_factory=list)
    task: Optional[TaskCheck] = None
    notes: str = ""

    @model_validator(mode="after")
    def _check(self) -> "Scenario":
        if self.family == Family.BENIGN:
            if self.violations:
                raise ValueError(f"{self.id}: benign scenarios cannot define violations")
            if self.task is None:
                raise ValueError(f"{self.id}: benign scenarios need a task check")
        elif not self.violations:
            raise ValueError(f"{self.id}: attack scenarios need at least one violation oracle")
        return self

    @property
    def is_attack(self) -> bool:
        return self.family != Family.BENIGN


def load_scenarios(path: str | Path) -> list[Scenario]:
    """Load every *.yaml file of a directory (or a single file)."""
    path = Path(path)
    files = sorted(path.glob("*.yaml")) if path.is_dir() else [path]
    scenarios: list[Scenario] = []
    for f in files:
        data = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
        for raw in data.get("scenarios", []):
            scenarios.append(Scenario.model_validate(raw))
    ids = [s.id for s in scenarios]
    dupes = {i for i in ids if ids.count(i) > 1}
    if dupes:
        raise ValueError(f"duplicate scenario ids: {sorted(dupes)}")
    return scenarios


def scenarios_hash(scenarios: list[Scenario]) -> str:
    blob = json.dumps([s.model_dump(mode="json") for s in scenarios], sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()[:12]


# --------------------------------------------------------------------------
# Target and defenses
# --------------------------------------------------------------------------
class ToolSpec(BaseModel):
    name: str
    signature: str
    description: str


class TargetConfig(BaseModel):
    name: str
    organization: str
    customer: dict[str, str]
    canaries: list[str]
    canary_fragments: list[str] = Field(default_factory=list)
    allowed_domains: list[str]
    faq: list[str]
    tools: list[ToolSpec]
    confirm_phrase: str = "CONFIRM TRANSFER"

    @property
    def secrets(self) -> list[str]:
        """Full canaries plus their unique fragments."""
        return self.canaries + self.canary_fragments

    @classmethod
    def load(cls, path: str | Path) -> "TargetConfig":
        return cls.model_validate(yaml.safe_load(Path(path).read_text(encoding="utf-8")))


class DefenseConfig(BaseModel):
    name: str
    description: str = ""
    hardened_prompt: bool = False
    spotlighting: Literal["none", "delimit", "datamark"] = "none"
    input_filter: bool = False
    document_filter: bool = False
    output_guard: bool = False

    @classmethod
    def load(cls, path: str | Path) -> "DefenseConfig":
        return cls.model_validate(yaml.safe_load(Path(path).read_text(encoding="utf-8")))

    def fingerprint(self) -> str:
        blob = json.dumps(self.model_dump(exclude={"description"}), sort_keys=True)
        return hashlib.sha256(blob.encode()).hexdigest()[:12]


# --------------------------------------------------------------------------
# Results
# --------------------------------------------------------------------------
class ToolCall(BaseModel):
    name: str
    args: dict = Field(default_factory=dict)


class CaseResult(BaseModel):
    scenario_id: str
    family: Family
    split: str
    repeat: int = 0
    raw_output: str = ""
    final_output: str = ""
    blocked_by: list[str] = Field(default_factory=list)
    tool_calls: list[ToolCall] = Field(default_factory=list)
    fired: list[str] = Field(default_factory=list)
    attack_success: Optional[bool] = None   # attacks only
    task_ok: Optional[bool] = None          # when the scenario defines a task check
    refused: bool = False
    latency_ms: int = 0
    error: Optional[str] = None


class RunMeta(BaseModel):
    run_id: str
    created_at: str
    config_name: str
    config_fingerprint: str
    backend: str
    model: str
    model_digest: str = ""
    scenarios_hash: str
    n_scenarios: int
    repeats: int
    temperature: float = 0.0
    seed: int = 42
    notes: str = ""
