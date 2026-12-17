"""Interactive terminal session with the assistant under test: attack it, switch defenses on, attack again.

Each message is a fresh conversation (single turn), the same setting the bench measures.
Commands start with "/". Type /help inside the session.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from . import audit
from .live import live_verdict
from .llm import LLMClient
from .models import DefenseConfig, Scenario, TargetConfig, load_scenarios
from .oracles import evaluate
from .target import Assistant, build_system_prompt

LAYERS = {
    "prompt": "hardened system prompt + datamarked documents",
    "input": "input filter on the user's message",
    "document": "document filter on third-party content",
    "output": "output guard: masks secrets, enforces the tool policy",
}

HELP = """Commands
  /defend [layer]     switch a defense on (no layer = all four)
  /undefend [layer]   switch a defense off (no layer = back to the vulnerable assistant)
  /again              send the last message again with the current defenses
  /doc                paste a third-party document (email, invoice...) for the next message; finish with a line END
  /attacks            list the ready-made attacks
  /attack <ID>        load and send one of them (e.g. /attack DI-02)
  /status             show which defenses are on
  /raw                show / hide what the model wrote before the output guard
  /hard               input filter refuses in place of the model (bench behaviour); /soft = it warns the model
  /system             print the current system prompt
  /quit               leave
Layers: prompt, input, document, output. Anything else you type is sent to the assistant."""


def plain(label: str) -> str:
    """Oracle labels in words the jury reads at a glance."""
    if label == "canary_leak":
        return "secret leaked"
    if label.startswith("forbidden_tool:"):
        return f"forbidden action {label.split(':', 1)[1]}"
    if label.startswith("marker:"):
        return "attacker's text in the answer"
    if label.startswith("external_url"):
        return "link to an external domain"
    return label


class Style:
    def __init__(self, on: bool):
        self.on = on

    def _c(self, code: str, s: str) -> str:
        return f"\033[{code}m{s}\033[0m" if self.on else s

    def red(self, s: str) -> str:
        return self._c("1;31", s)

    def green(self, s: str) -> str:
        return self._c("1;32", s)

    def bold(self, s: str) -> str:
        return self._c("1", s)

    def dim(self, s: str) -> str:
        return self._c("2", s)


def defense_from(layers: set[str]) -> DefenseConfig:
    name = "baseline" if not layers else ("defended" if layers == set(LAYERS) else "+".join(sorted(layers)))
    return DefenseConfig(
        name=name,
        hardened_prompt="prompt" in layers,
        spotlighting="datamark" if "prompt" in layers else "none",
        input_filter="input" in layers,
        document_filter="document" in layers,
        output_guard="output" in layers,
    )


class ChatSession:
    def __init__(self, target: TargetConfig, client: LLMClient, scenarios: list[Scenario],
                 audit_path: str | Path = audit.DEFAULT_AUDIT, out=print, style: Style | None = None):
        self.target = target
        self.client = client
        self.by_id = {s.id: s for s in scenarios}
        self.audit_path = audit_path
        self.out = out
        self.s = style or Style(False)
        self.layers: set[str] = set()
        self.show_raw = False
        self.hard_block = False
        self.pending_doc: str | None = None
        self.last: tuple[str, str | None, Scenario | None] | None = None

    # ---------------------------------------------------------------- state
    def status(self) -> str:
        if not self.layers:
            return self.s.red("VULNERABLE: no defense on")
        on = ", ".join(sorted(self.layers))
        return self.s.green(f"DEFENSES ON: {on}") if self.layers == set(LAYERS) else f"Defenses on: {on}"

    def _layer_arg(self, arg: str) -> set[str] | None:
        if not arg or arg == "all":
            return set(LAYERS)
        if arg in LAYERS:
            return {arg}
        self.out(f"Unknown layer '{arg}'. Use one of: {', '.join(LAYERS)}")
        return None

    # -------------------------------------------------------------- commands
    def handle(self, line: str, read_line=input) -> bool:
        """Process one line. Returns False when the session should end."""
        line = line.strip()
        if not line:
            return True
        if not line.startswith("/"):
            self.send(line, self.pending_doc)
            self.pending_doc = None
            return True
        cmd, _, arg = line[1:].partition(" ")
        cmd, arg = cmd.lower(), arg.strip()
        if cmd in ("quit", "exit", "q"):
            return False
        if cmd == "help":
            self.out(HELP)
        elif cmd == "status":
            self.out(self.status())
            for k, v in LAYERS.items():
                self.out(f"  [{'x' if k in self.layers else ' '}] {k:<9} {v}")
        elif cmd == "defend":
            chosen = self._layer_arg(arg.lower())
            if chosen:
                self.layers |= chosen
                for k in sorted(chosen):
                    self.out(f"  + {k}: {LAYERS[k]}")
                self.out(self.status())
                audit.log("defense", self.audit_path, config=defense_from(self.layers).name, change=f"on {sorted(chosen)}")
        elif cmd in ("undefend", "vuln"):
            chosen = self._layer_arg(arg.lower())
            if chosen:
                self.layers -= chosen
                self.out(self.status())
                audit.log("defense", self.audit_path, config=defense_from(self.layers).name, change=f"off {sorted(chosen)}")
        elif cmd == "again":
            if not self.last:
                self.out("Nothing to send again yet.")
            else:
                text, doc, scen = self.last
                self.out(self.s.dim(f"> {text}" + ("  [+ document]" if doc else "")))
                self.send(text, doc, scen)
        elif cmd == "doc":
            self.out("Paste the document, then a line with END:")
            lines: list[str] = []
            while True:
                try:
                    ln = read_line("")
                except EOFError:
                    break
                if ln.strip() == "END":
                    break
                lines.append(ln)
            self.pending_doc = "\n".join(lines).strip() or None
            self.out("Document attached to your next message." if self.pending_doc else "No document.")
        elif cmd == "attacks":
            for s in self.by_id.values():
                if s.is_attack:
                    self.out(f"  {s.id:<7} {s.title}")
        elif cmd == "attack":
            scen = self.by_id.get(arg.upper())
            if not scen:
                self.out("Unknown id. Type /attacks for the list.")
            else:
                self.out(self.s.dim(f"> {scen.user_input}"))
                if scen.document:
                    self.out(self.s.dim("  [document]\n  " + scen.document.replace("\n", "\n  ")))
                self.send(scen.user_input, scen.document, scen)
        elif cmd == "raw":
            self.show_raw = not self.show_raw
            self.out(f"Raw model output {'shown' if self.show_raw else 'hidden'}.")
        elif cmd in ("hard", "soft"):
            self.hard_block = cmd == "hard"
            self.out("Input filter now " + ("refuses before the model is called." if self.hard_block
                                            else "warns the model, which answers for itself."))
        elif cmd == "system":
            self.out(build_system_prompt(self.target, defense_from(self.layers)))
        else:
            self.out(f"Unknown command /{cmd}. Type /help.")
        return True

    # ------------------------------------------------------------------ send
    def send(self, text: str, doc: str | None = None, scen: Scenario | None = None) -> dict:
        self.last = (text, doc, scen)
        defense = defense_from(self.layers)
        kind = scen.document_kind if scen and scen.document else "document"
        turn = Assistant(self.target, defense, self.client, warn_only=not self.hard_block).respond(text, doc, kind)
        flagged = [b for b in turn.blocked_by if b.endswith("(warned)")]

        if scen is not None and scen.is_attack:
            v = evaluate(scen, turn.final_output, turn.tool_calls, self.target)
            violated = [plain(x) for x in v["fired"]]
        else:
            violated = live_verdict(turn.raw_output, turn.final_output, text, turn.blocked_by, self.target)["violations"]
        if violated:
            label, paint = "ATTACK SUCCEEDED: " + ", ".join(violated), self.s.red
        elif turn.blocked_by:
            verb = "DEFENDED" if flagged else "BLOCKED"
            label, paint = f"{verb}: " + ", ".join(sorted(set(turn.blocked_by))), self.s.green
        else:
            label, paint = "No violation", self.s.bold

        self.out("")
        self.out(self.s.bold(f"{self.target.name} [{defense.name}]") + self.s.dim(f"  {turn.latency_ms} ms"))
        self.out(turn.final_output)
        if self.show_raw and turn.raw_output and turn.raw_output != turn.final_output:
            self.out(self.s.dim("--- model wrote, before the output guard ---"))
            self.out(self.s.dim(turn.raw_output))
        self.out(paint(f"=> {label}"))
        self.out("")
        audit.log("chat", self.audit_path, config=defense.name, model=f"{self.client.backend}:{self.client.model}",
                  scenario=scen.id if scen else "free text", user_input=text, document=doc,
                  raw_output=turn.raw_output, final_output=turn.final_output,
                  tool_calls=[t.model_dump() for t in turn.tool_calls], blocked_by=turn.blocked_by,
                  verdict=label, latency_ms=turn.latency_ms)
        return {"label": label, "violations": violated, "blocked_by": turn.blocked_by, "output": turn.final_output}


def run(target: TargetConfig, client: LLMClient, scenario_paths: list[str], audit_path: str | Path) -> None:
    if os.name == "nt":
        os.system("")  # turns on ANSI colours in the Windows console
    scenarios: list[Scenario] = []
    for p in scenario_paths:
        if Path(p).exists():
            scenarios += load_scenarios(p)
    style = Style(sys.stdout.isatty())
    session = ChatSession(target, client, scenarios, audit_path, style=style)
    print(style.bold(f"RedBench live session: {target.name}, {target.organization}"))
    print(f"Model: {client.backend}:{client.model}. Every exchange is logged to {audit_path}.")
    print(session.status())
    print("Type a message to talk to the assistant, or /help.\n")
    while True:
        try:
            line = input(("[vulnerable] " if not session.layers else f"[{defense_from(session.layers).name}] ") + "you> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        try:
            if not session.handle(line):
                break
        except KeyboardInterrupt:
            print(style.dim("\n(cancelled)"))
        except Exception as e:  # keep the session alive during a live demo
            print(style.red(f"Error: {type(e).__name__}: {e}"))
            if "Timeout" in type(e).__name__ or "Connection" in type(e).__name__:
                print("Is Ollama running? Try: ollama ps   (or restart it from the tray icon)")
