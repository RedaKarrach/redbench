"""Render the terminal GIFs of the README: docs/assets/tests.gif and docs/assets/cli.gif.

    pip install pillow
    python docs/assets/make_gifs.py

Runs the real commands in this repository. cli.gif compares the two main llama3.2:3b
runs stored in results/redbench.db (baseline vs defended, 3 repeats each).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "docs" / "assets"))
from termgif import Scene, build  # noqa: E402

BASELINE, DEFENDED = "20261129-185224-dd78", "20261129-192725-5ac8"
ENV = {**os.environ, "COLUMNS": "100", "PYTHONIOENCODING": "utf-8", "FORCE_COLOR": "1"}


def run(*args: str) -> str:
    p = subprocess.run(list(args), cwd=ROOT, env=ENV, capture_output=True, text=True,
                       encoding="utf-8", check=False)
    return (p.stdout + p.stderr).rstrip()


def redbench(*args: str) -> str:
    exe = shutil.which("redbench") or str(ROOT / ".venv" / "Scripts" / "redbench.exe")
    return run(exe, *args)


def keep(text: str, start: str, n: int) -> str:
    """n lines of `text` starting at the first line that contains `start`."""
    lines = text.split("\n")
    i = next((k for k, line in enumerate(lines) if start in line), 0)
    return "\n".join(lines[i:i + n])


def main() -> None:
    tests = run(sys.executable, "-m", "pytest", "-q", "--color=yes", "-p", "no:cacheprovider")
    build([Scene("redbench: tests", "pytest -q", tests, hold=20)], ROOT / "docs" / "assets" / "tests.gif")

    listing = redbench("list")
    compare = redbench("compare", BASELINE, DEFENDED, "--split", "test")
    build(
        [
            Scene("redbench: scenario set", "redbench list", listing, hold=14),
            Scene("redbench: llama3.2:3b, baseline vs defended", f"redbench compare {BASELINE} {DEFENDED}",
                  keep(compare, "| Metric", 14), hold=28),
        ],
        ROOT / "docs" / "assets" / "cli.gif",
    )


if __name__ == "__main__":
    main()
