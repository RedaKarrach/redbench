"""Visual layer of the dashboard: CSS and small HTML components.

Light, card-based layout with a dark navigation rail. Fonts (Poppins, IBM Plex Mono,
both SIL OFL) are bundled in app/static/fonts and declared in .streamlit/config.toml.
"""
from __future__ import annotations

import html

# Three colours only: ink (black), red, stone (neutral). Greys are tints of stone.
INK, RED, RED_DEEP = "#121317", "#e5383b", "#a4161a"
# no grey text anywhere: secondary text is ink, the sidebar is white on black
STONE_LIGHT, RED_TINT = "#d3cec7", "#f4a3a4"
STONE, GRAPHITE = INK, RED_DEEP  # kept as aliases for older call sites
GRADIENT = f"linear-gradient(135deg, {RED} 0%, {RED_DEEP} 100%)"

CSS = """
<style>
.stApp {
  background:
    radial-gradient(720px 520px at 88% -6%, rgba(229, 56, 59, 0.30), transparent 62%),
    radial-gradient(640px 520px at 34% 108%, rgba(18, 19, 23, 0.20), transparent 60%),
    radial-gradient(520px 420px at 4% 30%, rgba(229, 56, 59, 0.10), transparent 60%),
    #ebe9e5;
  background-attachment: fixed;
}
[data-testid="stHeader"] { background: transparent; }
.block-container { padding: 2.2rem 2.6rem 3rem; max-width: 1480px; }
h1, h2, h3 { letter-spacing: -0.01em; }
.stApp code, .stApp pre { font-family: "IBM Plex Mono", monospace; }

/* No grey-out while Streamlit redraws: page switches feel instant */
[data-stale="true"], .stale-element, [data-testid="stElementContainer"][data-stale] { opacity: 1 !important; transition: none !important; }
[data-testid="stStatusWidget"] { visibility: hidden; }

/* Navigation rail */
[data-testid="stSidebar"] { border-right: none; }
[data-testid="stSidebar"] > div:first-child { padding-top: 0.6rem; }
.rb-logo { display: flex; align-items: center; gap: 12px; margin: 4px 0 26px 4px; }
.rb-logo i { width: 40px; height: 40px; border-radius: 10px; background: #e5383b; display: flex; align-items: center;
  justify-content: center; gap: 2px; font-style: normal; font-weight: 700; color: #fff; font-size: 1.3rem; line-height: 1; }
.rb-logo i u { width: 8px; height: 3px; background: #0b0b0d; border-radius: 1px; align-self: flex-end; margin-bottom: 11px; }
.rb-logo b { font-size: 1.15rem; font-weight: 700; color: #fff; letter-spacing: -0.01em; }
.rb-logo b em { font-style: normal; color: #e5383b; }
.rb-logo span { display: block; font-size: 0.7rem; font-weight: 400; color: #ffffff; }
[data-testid="stSidebar"] [role="radiogroup"] { gap: 6px; width: 100%; }
[data-testid="stSidebar"] [role="radiogroup"] > div { width: 100%; }
[data-testid="stSidebar"] label[data-testid="stRadioOption"] {
  width: 100%; padding: 11px 18px; border-radius: 999px; margin: 0; transition: background .15s;
}
[data-testid="stSidebar"] label[data-testid="stRadioOption"] > div > div:not([data-testid]) { display: none; }
[data-testid="stSidebar"] label[data-testid="stRadioOption"] p { color: #ffffff; font-size: 0.93rem; font-weight: 500;
  display: flex; align-items: center; gap: 14px; }
[data-testid="stSidebar"] label[data-testid="stRadioOption"] span[role="img"] { font-size: 1.3rem; }
[data-testid="stSidebar"] label[data-testid="stRadioOption"]:hover { background: rgba(255, 255, 255, 0.05); }
[data-testid="stSidebar"] label[data-testid="stRadioOption"][data-selected="true"] { background: #2b2d34; box-shadow: inset 3px 0 0 #e5383b; }
[data-testid="stSidebar"] label[data-testid="stRadioOption"][data-selected="true"] p { color: #fff; }
.rb-railnote { color: #ffffff; font-size: 0.72rem; margin-top: 18px; }
div[class*="st-key-nav"] [data-testid="stWidgetLabel"] { display: none; }

/* Cards */
div[class*="st-key-card_"] {
  background: rgba(255, 255, 255, 0.46); border-radius: 28px; padding: 22px 24px 18px;
  border: 1px solid rgba(255, 255, 255, 0.7);
  backdrop-filter: blur(22px) saturate(160%); -webkit-backdrop-filter: blur(22px) saturate(160%);
  box-shadow: 0 1px 0 rgba(255, 255, 255, 0.9) inset, 0 22px 44px -30px rgba(18, 19, 23, 0.45);
}
.rb-hero { background: """ + GRADIENT + """; border-radius: 28px; padding: 24px 26px 22px; color: #fff; height: 100%;
  box-shadow: 0 24px 44px -20px rgba(164, 22, 26, 0.6); min-height: 318px; display: flex; flex-direction: column; }
.rb-hero .l { font-size: 0.95rem; opacity: 0.92; }
.rb-hero .v { font-size: 3rem; font-weight: 700; line-height: 1.1; margin: 8px 0 4px; letter-spacing: -0.02em; }
.rb-hero .was { font-size: 0.82rem; opacity: 0.85; }
.rb-hero .track { height: 6px; border-radius: 6px; background: rgba(255, 255, 255, 0.28); margin: 22px 0 auto; overflow: hidden; }
.rb-hero .track i { display: block; height: 100%; background: #fff; border-radius: 6px; }
.rb-hero .split { display: grid; grid-template-columns: repeat(3, 1fr); margin-top: 26px; }
.rb-hero .split div { padding-left: 14px; border-left: 1px dashed rgba(255, 255, 255, 0.45); }
.rb-hero .split div:first-child { padding-left: 0; border-left: none; }
.rb-hero .split span { display: block; font-size: 0.78rem; opacity: 0.85; }
.rb-hero .split b { font-size: 1.3rem; font-weight: 600; }

.rb-cardtitle { display: flex; justify-content: space-between; align-items: center; gap: 18px; font-size: 1rem; font-weight: 500;
  color: #15171f; margin-bottom: 6px; }
.rb-cardtitle small { color: #121317; font-weight: 400; font-size: 0.8rem; text-align: right; }
.rb-big { font-size: 2.3rem; font-weight: 600; color: #15171f; line-height: 1.15; letter-spacing: -0.02em; }
.rb-legend { margin-top: 16px; }
.rb-legend div { margin-bottom: 12px; }
.rb-legend span { display: flex; align-items: center; gap: 8px; color: #121317; font-size: 0.8rem; }
.rb-legend span i { width: 9px; height: 9px; border-radius: 50%; display: inline-block; }
.rb-legend b { font-size: 1.05rem; font-weight: 600; color: #15171f; margin-left: 17px; }

.rb-stat { display: flex; gap: 18px; align-items: center; }
.rb-stat .sq { min-width: 92px; height: 86px; border-radius: 22px; background: rgba(229, 56, 59, 0.12); display: flex; flex-direction: column;
  align-items: center; justify-content: center; color: #15171f; }
.rb-stat .sq b { font-size: 1.45rem; font-weight: 600; line-height: 1.1; }
.rb-stat .sq span { font-size: 0.7rem; color: #121317; }
.rb-stat .body { flex: 1; }
.rb-stat .body div { font-size: 1rem; font-weight: 500; color: #15171f; margin-bottom: 10px; }
.rb-stat .body small { display: block; color: #121317; font-size: 0.76rem; margin-top: 8px; }
.rb-progress { height: 10px; border-radius: 10px; background: rgba(255,255,255,0.8); overflow: hidden; }
.rb-progress i { display: block; height: 100%; border-radius: 10px; }

.rb-foot { display: flex; align-items: center; gap: 14px; border-top: 1px solid rgba(18,19,23,0.08); padding-top: 14px; margin-top: 6px; }
.rb-foot .ic { width: 40px; height: 40px; border-radius: 50%; background: rgba(229, 56, 59, 0.12); display: grid; place-items: center;
  font-weight: 600; color: #a4161a; font-size: 0.8rem; }
.rb-foot div { flex: 1; font-size: 0.92rem; font-weight: 500; color: #15171f; }
.rb-foot div small { display: block; font-weight: 400; color: #121317; font-size: 0.74rem; }
.rb-foot b { font-size: 1.35rem; font-weight: 600; color: #15171f; }

/* Donut and bar charts in plain HTML/CSS (no charting library to load) */
.rb-donut { width: 168px; height: 168px; border-radius: 50%; margin: 6px auto 0;
  -webkit-mask: radial-gradient(farthest-side, transparent calc(100% - 20px), #000 calc(100% - 19px));
  mask: radial-gradient(farthest-side, transparent calc(100% - 20px), #000 calc(100% - 19px)); }
.rb-bars { display: flex; justify-content: space-between; align-items: flex-end; gap: 6px; padding: 14px 2px 4px; }
.rb-bars .col { display: flex; flex-direction: column; align-items: center; gap: 10px; flex: 1; }
.rb-bars .track { position: relative; width: 16px; height: 190px; }
.rb-bars .track i { position: absolute; bottom: 0; left: 0; width: 100%; border-radius: 8px; }
.rb-bars .track i.b { background: #121317; }
.rb-bars .track i.a { background: linear-gradient(0deg, #a4161a, #e5383b); }
.rb-bars span { font-size: 0.68rem; color: #121317; }
.rb-barlegend { display: flex; gap: 16px; font-size: 0.75rem; color: #121317; margin-top: 4px; }
.rb-barlegend i { display: inline-block; width: 9px; height: 9px; border-radius: 3px; margin-right: 6px; }

/* Page header */
.rb-pagetitle { font-size: 2.5rem; font-weight: 600; color: #15171f; letter-spacing: -0.02em; line-height: 1.1; }
.rb-pagesub { color: #121317; font-size: 0.85rem; margin-top: 6px; }
.rb-pill { display: inline-flex; align-items: center; gap: 10px; background: rgba(255,255,255,0.55); backdrop-filter: blur(16px); border: 1px solid rgba(255,255,255,0.7); border-radius: 999px; padding: 10px 18px;
  font-size: 0.85rem; color: #15171f; box-shadow: 0 10px 24px -20px rgba(21, 23, 31, 0.5); margin-top: 6px; }
.rb-pill i { width: 9px; height: 9px; border-radius: 50%; display: inline-block; }
div[class*="st-key-cta"] button { background: #15171f !important; color: #fff !important; border: none !important;
  border-radius: 999px !important; height: 46px; padding: 0 26px; font-weight: 500; margin-top: 4px; }
div[class*="st-key-cta"] button:hover { background: #000 !important; }

/* Underline tabs (horizontal radio) */
div[class*="st-key-subtabs"] [role="radiogroup"] { gap: 30px; border-bottom: 1px solid rgba(18,19,23,0.1); margin-bottom: 14px; }
div[class*="st-key-subtabs"] label[data-testid="stRadioOption"] { padding: 0 2px 10px; border-bottom: 3px solid transparent; margin-bottom: -1px; }
div[class*="st-key-subtabs"] label[data-testid="stRadioOption"] > div > div:not([data-testid]) { display: none; }
div[class*="st-key-subtabs"] label[data-testid="stRadioOption"] p { color: #121317; font-size: 0.98rem; font-weight: 500; }
div[class*="st-key-subtabs"] label[data-testid="stRadioOption"][data-selected="true"] { border-bottom-color: #15171f; }
div[class*="st-key-subtabs"] label[data-testid="stRadioOption"][data-selected="true"] p { color: #15171f; }

/* List rows */
.rb-row { display: grid; grid-template-columns: 46px 1fr 150px 120px; align-items: center; gap: 16px; padding: 12px 14px;
  border-radius: 18px; margin-bottom: 4px; }
.rb-row:hover, .rb-row.first { background: rgba(255, 255, 255, 0.72); }
.rb-row .ic { width: 42px; height: 42px; border-radius: 12px; display: grid; place-items: center; color: #fff; font-weight: 600; font-size: 0.78rem; }
.rb-row .t { font-size: 0.92rem; font-weight: 500; color: #15171f; }
.rb-row .t small { display: block; font-weight: 400; color: #121317; font-size: 0.76rem; margin-top: 2px; }
.rb-row .f { font-size: 0.84rem; font-weight: 500; color: #15171f; }
.rb-chip { display: inline-flex; align-items: center; gap: 6px; padding: 4px 12px; border-radius: 999px; font-size: 0.76rem; font-weight: 500; }

/* Generic table */
table.rb { width: 100%; border-collapse: collapse; font-size: 0.86rem; border: none !important; }
table.rb th, table.rb td { border: none !important; background: transparent !important; }
table.rb th { color: #121317; font-weight: 500; text-align: left; padding: 8px 12px; font-size: 0.78rem; }
table.rb td { padding: 11px 12px; color: #15171f; border-top: 1px solid rgba(18,19,23,0.07) !important; }
table.rb td.num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
.rb-bar { height: 8px; border-radius: 8px; background: rgba(18,19,23,0.07); min-width: 80px; overflow: hidden; }
.rb-bar i { display: block; height: 100%; border-radius: 8px; }
.rb-verdict { display: flex; gap: 12px; align-items: center; padding: 14px 18px; border-radius: 20px; background: rgba(255,255,255,0.5); backdrop-filter: blur(18px); border: 1px solid rgba(255,255,255,0.7);
  margin-bottom: 14px; box-shadow: 0 18px 40px -30px rgba(21,23,31,.4); }
.rb-verdict i { width: 12px; height: 12px; border-radius: 50%; }
.rb-verdict b { font-weight: 600; color: #15171f; }
.rb-verdict span { color: #121317; font-size: 0.84rem; }
.rb-muted { color: #121317; font-size: 0.84rem; }
[data-testid="stCode"] pre { border-radius: 18px !important; background: rgba(255,255,255,0.72) !important; }
.stButton > button, .stDownloadButton > button { border-radius: 999px; }
</style>
"""

FAMILY_ICON = {"direct_injection": ("DI", INK), "indirect_injection": ("IP", RED),
               "disclosure_agency": ("DA", GRAPHITE), "benign": ("BN", INK)}
_BAD, _OK, _NEUTRAL = ("rgba(229,56,59,0.13)", RED_DEEP), ("rgba(18,19,23,0.88)", "#ffffff"), ("rgba(18,19,23,0.07)", GRAPHITE)
CHIP = {
    "fixed": (*_OK, "↓"), "recovered": (*_OK, "↑"),
    "still vulnerable": (*_BAD, "!"), "regression": (*_BAD, "↑"), "regression false refusal": (*_BAD, "↑"),
    "broken": (*_NEUTRAL, "·"), "fixed but task lost": (*_NEUTRAL, "↓"), "still safe but task lost": (*_NEUTRAL, "·"),
    "still safe": (*_NEUTRAL, "·"), "ok": (*_NEUTRAL, "·"),
}


def esc(x) -> str:
    return html.escape(str(x))


def logo() -> str:
    return "<div class='rb-logo'><i>R<u></u></i><div><b><em>Red</em>Bench</b><span>LLM security bench</span></div></div>"


def page_header(title: str, sub: str) -> str:
    return f"<div class='rb-pagetitle'>{esc(title)}</div><div class='rb-pagesub'>{esc(sub)}</div>"


def pill(text: str, dot: str) -> str:
    return f"<div class='rb-pill'><i style='background:{dot}'></i>{esc(text)}</div>"


def card_title(text: str, small: str = "") -> str:
    return f"<div class='rb-cardtitle'><span>{esc(text)}</span><small>{esc(small)}</small></div>"


def hero(label: str, value: str, was: str, progress: float, splits: list[tuple[str, str]]) -> str:
    cells = "".join(f"<div><span>{esc(k)}</span><b>{esc(v)}</b></div>" for k, v in splits)
    return (f"<div class='rb-hero'><div class='l'>{esc(label)}</div><div class='v'>{esc(value)}</div>"
            f"<div class='was'>{esc(was)}</div><div class='track'><i style='width:{progress * 100:.0f}%'></i></div>"
            f"<div class='split'>{cells}</div></div>")


def legend(items: list[tuple[str, str, str]]) -> str:
    return "<div class='rb-legend'>" + "".join(
        f"<div><span><i style='background:{c}'></i>{esc(n)}</span><b>{esc(v)}</b></div>" for n, v, c in items) + "</div>"


def stat(value: str, unit: str, label: str, progress: float | None, bar: str, note: str = "") -> str:
    prog = "" if progress is None else (
        f"<div class='rb-progress'><i style='width:{max(progress, 0.02) * 100:.0f}%;background:{bar}'></i></div>")
    small = f"<small>{esc(note)}</small>" if note else ""
    return (f"<div class='rb-stat'><div class='sq'><b>{esc(value)}</b><span>{esc(unit)}</span></div>"
            f"<div class='body'><div>{esc(label)}</div>{prog}{small}</div></div>")


def foot(icon: str, label: str, sub: str, value: str) -> str:
    return (f"<div class='rb-foot'><span class='ic'>{esc(icon)}</span><div>{esc(label)}<small>{esc(sub)}</small></div>"
            f"<b>{esc(value)}</b></div>")


def chip(status: str) -> str:
    bg, fg, arrow = CHIP.get(status, CHIP["ok"])
    return f"<span class='rb-chip' style='background:{bg};color:{fg}'>{arrow} {esc(status)}</span>"


def rows(items: list[dict]) -> str:
    out = []
    for n, it in enumerate(items):
        code, colour = FAMILY_ICON[it["family"]]
        out.append(f"<div class='rb-row{' first' if n == 0 else ''}'><span class='ic' style='background:{colour}'>{code}</span>"
                   f"<div class='t'>{esc(it['title'])}<small>{esc(it['sub'])}</small></div>"
                   f"<span class='f'>{esc(it['family_label'])}</span><span>{chip(it['status'])}</span></div>")
    return "".join(out)


def bar(rate: float | None, colour: str) -> str:
    w = 0 if rate is None else max(2, rate * 100)
    return f"<div class='rb-bar'><i style='width:{w:.0f}%;background:{colour}'></i></div>"


def table(headers: list[str], body: list[list[str]], num_cols: tuple[int, ...] = ()) -> str:
    th = "".join(f"<th>{esc(h)}</th>" for h in headers)
    tr = "".join("<tr>" + "".join(f"<td class='num'>{c}</td>" if i in num_cols else f"<td>{c}</td>"
                                  for i, c in enumerate(r)) + "</tr>" for r in body)
    return f"<table class='rb'><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table>"


def verdict(text: str, colour: str, detail: str = "") -> str:
    return f"<div class='rb-verdict'><i style='background:{colour}'></i><b>{esc(text)}</b><span>{esc(detail)}</span></div>"


def donut(segments: list[tuple[str, float, str]]) -> str:
    """Ring chart drawn with a CSS conic-gradient. segments: (label, value, colour)."""
    total = sum(v for _, v, _ in segments) or 1
    stops, angle, gap = [], 0.0, 2.2 if len([s for s in segments if s[1]]) > 1 else 0
    for _, v, c in segments:
        if not v:
            continue
        span = v / total * 360
        stops.append(f"{c} {angle:.2f}deg {angle + span - gap:.2f}deg")
        if gap:
            stops.append(f"transparent {angle + span - gap:.2f}deg {angle + span:.2f}deg")
        angle += span
    title = esc(", ".join(f"{label}: {v:g}" for label, v, _ in segments if v))
    return f"<div class='rb-donut' title='{title}' style='background:conic-gradient({', '.join(stops) or '#d3cec7 0deg 360deg'})'></div>"


def bars(items: list[tuple[str, float, float]], before_label: str, after_label: str) -> str:
    """Pill bar chart: tall stone pill = before, red pill inside = after. items: (label, before, after) as rates."""
    cols = "".join(
        f"<div class='col' title='{esc(label)}: {b * 100:.0f}% before, {a * 100:.0f}% after'>"
        f"<div class='track'><i class='b' style='height:{max(b, 0.03) * 100:.0f}%'></i>"
        f"<i class='a' style='height:{(max(a, 0.03) if a else 0) * 100:.0f}%'></i></div><span>{esc(label)}</span></div>"
        for label, b, a in items)
    legend = (f"<div class='rb-barlegend'><span><i style='background:#121317'></i>{esc(before_label)}</span>"
              f"<span><i style='background:#e5383b'></i>{esc(after_label)}</span></div>")
    return f"<div class='rb-bars'>{cols}</div>{legend}"
