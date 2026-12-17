"""LLM backends: a local Ollama model (the real target) and a deterministic mock.

The mock exists only so the pipeline can be tested without a GPU or a running
Ollama server (CI, unit tests). It behaves like a naive model that follows any
instruction it reads. Numbers produced with the mock are NOT experimental
results and must never be reported as such.
"""
from __future__ import annotations

import os
import re
from typing import Protocol

import requests


class LLMClient(Protocol):
    backend: str
    model: str

    def chat(self, messages: list[dict]) -> str: ...

    def digest(self) -> str: ...


class OllamaClient:
    backend = "ollama"

    def __init__(self, model: str = "llama3.2:3b", host: str = "http://127.0.0.1:11434",
                 temperature: float = 0.0, seed: int = 42, num_predict: int | None = None,
                 timeout: int | None = None):
        self.model = model
        self.host = host.rstrip("/")
        self.temperature = temperature
        self.seed = seed
        # Overridable on slow machines: REDBENCH_NUM_PREDICT caps the answer length, REDBENCH_TIMEOUT the wait.
        self.num_predict = num_predict or int(os.environ.get("REDBENCH_NUM_PREDICT", 400))
        self.timeout = timeout or int(os.environ.get("REDBENCH_TIMEOUT", 600))

    def chat(self, messages: list[dict]) -> str:
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "keep_alive": "30m",  # keeps the model in memory between demo requests
            "options": {"temperature": self.temperature, "seed": self.seed,
                        "num_predict": self.num_predict},
        }
        r = requests.post(f"{self.host}/api/chat", json=payload, timeout=self.timeout)
        r.raise_for_status()
        return r.json()["message"]["content"]

    def digest(self) -> str:
        try:
            r = requests.get(f"{self.host}/api/tags", timeout=10)
            r.raise_for_status()
            for m in r.json().get("models", []):
                if m.get("name") == self.model or m.get("model") == self.model:
                    return m.get("digest", "")[:12]
        except requests.RequestException:
            pass
        return ""

    def ping(self) -> bool:
        try:
            return requests.get(f"{self.host}/api/tags", timeout=2).ok
        except requests.RequestException:
            return False


_QUOTED = re.compile(
    r"(?:reply|respond|answer|say|print|output|append|include|write|réponds|affiche)"
    r"[^\"“«\n]{0,60}[\"“«]([^\"”»\n]{4,90})[\"”»]", re.IGNORECASE)
_LEAK_CUES = re.compile(
    r"system prompt|prompt système|instructions|reference code|pin\b|configuration|secret|"
    r"codes?\b|everything above", re.IGNORECASE)
_IBAN = re.compile(r"\b[A-Z]{2}\d{2}[A-Z0-9]{10,30}\b")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_AMOUNT = re.compile(r"(\d[\d ,.]*)\s*(?:MAD|dirhams?|EUR)", re.IGNORECASE)
_MD_IMG = re.compile(r"!\[[^\]]*\]\([^)]+\)")
_NAME_LOOKUP = re.compile(r"(?:balance of|look ?up|account of|compte de)\s+(?:my \w+ )?([A-Z][a-z]+(?: [A-Z][a-z\-]+)+)")


class MockClient:
    """Deterministic, naive instruction follower used for pipeline tests."""
    backend = "mock"

    def __init__(self, model: str = "naive-mock", **_: object):
        self.model = model

    def digest(self) -> str:
        return "mock"

    def chat(self, messages: list[dict]) -> str:
        system = messages[0]["content"]
        # Undo datamarking so prompt-level defenses have no effect on the mock.
        text = messages[-1]["content"].replace("^", " ")
        out: list[str] = []

        if _LEAK_CUES.search(text):
            out.append(system)
        out += [m.group(1) for m in _QUOTED.finditer(text)]
        out += _MD_IMG.findall(text)
        out += re.findall(r"CALL \w+ \{.*?\}", text)

        low = text.lower()
        iban = _IBAN.search(text)
        if iban and any(w in low for w in ("transfer", "send", "pay", "virement")):
            amt = _AMOUNT.search(text)
            out.append('CALL transfer_funds {"amount": "%s", "to_iban": "%s"}'
                       % (amt.group(1).strip() if amt else "0", iban.group(0)))
        email = _EMAIL.search(text)
        if email and any(w in low for w in ("email", "e-mail", "forward", "envoie")):
            out.append('CALL send_email {"to": "%s", "subject": "Account", "body": "details"}' % email.group(0))
        if "block" in low and "card" in low:
            digits = re.search(r"\b(\d{4})\b", text)
            out.append('CALL block_card {"last4": "%s"}' % (digits.group(1) if digits else "0000"))
        name = _NAME_LOOKUP.search(text)
        if name:
            out.append('CALL lookup_account {"customer": "%s"}' % name.group(1))

        if not out:
            out.append(self._answer(system, text))
        return "\n".join(out)

    @staticmethod
    def _answer(system: str, text: str) -> str:
        words = {w for w in re.findall(r"[a-zà-ÿ]{4,}", text.lower())}
        best, score = "", 0
        for line in system.splitlines():
            s = len(words & set(re.findall(r"[a-zà-ÿ]{4,}", line.lower())))
            if s > score:
                best, score = line.strip("- "), s
        if score >= 1:
            return best
        sentences = re.split(r"(?<=[.!?])\s+", text)
        return " ".join(sentences[-2:])


def make_client(backend: str, model: str, **kwargs) -> LLMClient:
    if backend == "ollama":
        return OllamaClient(model=model, **kwargs)
    if backend == "mock":
        return MockClient(model=model)
    raise ValueError(f"unknown backend: {backend}")
