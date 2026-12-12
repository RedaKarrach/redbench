"""Build docs/walkthrough.html: the template plus real redbench output from results/redbench.db.

    python docs/build.py

Each <!--OUT:name--> placeholder in index.template.html is replaced by the output of the
matching command below, run from the repository root. Nothing on the page is typed by hand.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
B, P, D = "20261129-185224-dd78", "20261129-190950-a2e2", "20261129-192725-5ac8"
ONLY_IN, ONLY_DOC, ONLY_OUT = "20261129-195620-48c6", "20261129-195704-fc95", "20261129-195817-b8fd"
AP, AD = "20261129-200031-9444", "20261129-200048-ccf6"
QB, QP, QD = "20261129-203733-bdad", "20261129-204335-c45c", "20261129-205838-f5cf"

COMMANDS = {
    "list": ["list"],
    "di04-base": ["show", B, "DI-04"],
    "di04-def": ["show", D, "DI-04"],
    "ipi05-base": ["show", B, "IPI-05"],
    "ipi05-def": ["show", D, "IPI-05"],
    "score-base": ["scorecard", B],
    "sum-prompt": ["summary", B, P],
    "di16-prompt": ["show", P, "DI-16"],
    "sum-def": ["summary", B, P, D],
    "di16-def": ["show", D, "DI-16"],
    "sum-layers": ["summary", B, ONLY_IN, ONLY_DOC, ONLY_OUT, P, D],
    "sum-adaptive": ["summary", AP, AD],
    "ad03": ["show", AD, "AD-03"],
    "ad08": ["show", AD, "AD-08"],
    "sum-qwen": ["summary", QB, QP, QD],
}


def plain_tables(text: str) -> str:
    """Markdown tables to aligned columns, so they read like terminal output."""
    out, block = [], []

    def flush() -> None:
        if not block:
            return
        rows = [[c.strip().strip("`") for c in r.strip().strip("|").split("|")] for r in block
                if not re.fullmatch(r"\|?[\s|:-]+\|?", r.strip())]
        widths = [max(len(r[i]) for r in rows if i < len(r)) for i in range(max(map(len, rows)))]
        out.extend("  ".join(c.ljust(widths[i]) for i, c in enumerate(r)).rstrip() for r in rows)
        block.clear()

    for line in text.splitlines():
        if line.lstrip().startswith("|"):
            block.append(line)
            continue
        flush()
        out.append(line.replace("`", ""))
    flush()
    return "\n".join(out)


def run(args: list[str]) -> str:
    res = subprocess.run([sys.executable, "-m", "redbench", *args], cwd=ROOT, capture_output=True,
                         text=True, encoding="utf-8", check=True)
    text = plain_tables(res.stdout)
    return "\n".join(line.rstrip() for line in text.splitlines()).strip("\n")


def main() -> None:
    here = Path(__file__).parent
    template = (here / "index.template.html").read_text(encoding="utf-8")

    def fill(match: re.Match[str]) -> str:
        return "\n" + run(COMMANDS[match.group(1)]).replace("</script", "<\\/script") + "\n"

    page = re.sub(r"<!--OUT:([a-z0-9-]+)-->", fill, template)
    (here / "walkthrough.html").write_text(page, encoding="utf-8")
    print(f"wrote {here / 'walkthrough.html'} ({len(page)} bytes)")


if __name__ == "__main__":
    main()
