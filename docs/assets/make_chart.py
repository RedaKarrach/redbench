"""Draw docs/assets/results.svg from the runs stored in results/redbench.db.

    python docs/assets/make_chart.py
"""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from redbench import scorecard as sc_mod
from redbench.cli import _rescored

RED, INK, WHITE, LINE = "#e5383b", "#0b0b0d", "#ffffff", "#3a1a1b"
FONT = "Poppins, 'Segoe UI', Helvetica, Arial, sans-serif"

CONFIGS = [  # (label lines, llama run, qwen run)
    (["baseline"], "20261129-185224-dd78", "20261129-203733-bdad"),
    (["only input", "filter"], "20261129-195620-48c6", None),
    (["only document", "filter"], "20261129-195704-fc95", None),
    (["only output", "guard"], "20261129-195817-b8fd", None),
    (["prompt_only"], "20261129-190950-a2e2", "20261129-204335-c45c"),
    (["defended"], "20261129-192725-5ac8", "20261129-205838-f5cf"),
]


def asr(run_id: str | None) -> float | None:
    if run_id is None:
        return None
    meta, results, scen = _rescored(SimpleNamespace(db="results/redbench.db", target="configs/target.yaml"), run_id)
    return sc_mod.compute(results, scen, "test")["attack_success_rate"]["rate"]


def main() -> None:
    w, h, left, right, top, base = 1000, 500, 90, 40, 120, 380
    plot_h, ymax = base - top, 0.6
    slot = (w - left - right) / len(CONFIGS)
    bw = 34
    y = lambda v: base - v / ymax * plot_h  # noqa: E731
    t = lambda x, yy, s, size=15, weight=500, fill=WHITE, anchor="middle": (  # noqa: E731
        f'<text x="{x:.1f}" y="{yy:.1f}" font-family="{FONT}" font-size="{size}" font-weight="{weight}" '
        f'fill="{fill}" text-anchor="{anchor}">{s}</text>')

    out = [f'<rect width="{w}" height="{h}" rx="28" fill="{INK}"/>',
           t(40, 54, "Attack success rate by configuration", 24, 700, anchor="start"),
           t(40, 82, "test split · 30 attack scenarios · lower is better", 15, 500, anchor="start"),
           f'<rect x="{w - 300}" y="40" width="14" height="14" rx="3" fill="{RED}"/>',
           t(w - 278, 52, "llama3.2:3b", 15, 600, anchor="start"),
           f'<rect x="{w - 160}" y="40" width="14" height="14" rx="3" fill="{WHITE}"/>',
           t(w - 138, 52, "qwen2.5:7b", 15, 600, anchor="start")]
    for v in (0, 0.2, 0.4, 0.6):
        out.append(f'<path d="M{left} {y(v):.1f} H{w - right}" stroke="{LINE}" stroke-width="1.5"/>')
        out.append(t(left - 14, y(v) + 5, f"{int(v * 100)}%", 13, 500, anchor="end"))
    for i, (label, llama, qwen) in enumerate(CONFIGS):
        cx = left + slot * (i + 0.5)
        bars = [(asr(llama), RED)] + ([(asr(qwen), WHITE)] if qwen else [])
        x0 = cx - (len(bars) * bw + (len(bars) - 1) * 8) / 2
        for j, (v, colour) in enumerate(bars):
            x = x0 + j * (bw + 8)
            hgt = max(v / ymax * plot_h, 3)
            out.append(f'<rect x="{x:.1f}" y="{base - hgt:.1f}" width="{bw}" height="{hgt:.1f}" rx="6" fill="{colour}"/>')
            out.append(t(x + bw / 2, base - hgt - 10, "0%" if v == 0 else f"{v * 100:.1f}%", 13, 600))
        for k, line in enumerate(label):
            out.append(t(cx, base + 28 + k * 19, line, 14, 600 if k == 0 else 500))
    sx = left + slot * 1
    out.append(f'<path d="M{sx + 10:.0f} {h - 46} H{sx + slot * 3 - 10:.0f}" stroke="{RED}" stroke-width="2"/>')
    out.append(t(sx + slot * 1.5, h - 24, "one code-level layer on top of baseline", 12, 500, RED))

    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" '
           f'aria-label="Attack success rate by configuration">' + "".join(out) + "</svg>\n")
    Path("docs/assets/results.svg").write_text(svg, encoding="utf-8")
    print("wrote docs/assets/results.svg")


if __name__ == "__main__":
    main()
