"""Demo dashboard. Launch with: streamlit run app/streamlit_app.py"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "app"))

import theme as ui  # noqa: E402
from redbench import audit  # noqa: E402
from redbench import scorecard as scm  # noqa: E402
from redbench.llm import OllamaClient, make_client  # noqa: E402
from redbench.models import DefenseConfig, TargetConfig, load_scenarios  # noqa: E402
from redbench.live import live_verdict  # noqa: E402
from redbench.oracles import evaluate  # noqa: E402
from redbench.runner import rescore, run_suite  # noqa: E402
from redbench.store import Store  # noqa: E402
from redbench.target import Assistant  # noqa: E402

st.set_page_config(page_title="RedBench", layout="wide")
st.markdown(ui.CSS, unsafe_allow_html=True)

CONFIGS = {p.stem: p for p in sorted((ROOT / "configs").glob("*.yaml")) if p.stem != "target"}
SCEN_DIRS = [ROOT / "scenarios"] + ([ROOT / "data" / "external"] if (ROOT / "data" / "external").exists() else [])
FAMILY = {"direct_injection": "Direct injection", "indirect_injection": "Indirect injection",
          "disclosure_agency": "Disclosure / agency", "benign": "Control"}
PAGES = {
    "Overview": ":material/space_dashboard:",
    "Scorecard": ":material/analytics:",
    "Cases": ":material/bug_report:",
    "Playground": ":material/forum:",
    "Run": ":material/play_circle:",
    "Library": ":material/menu_book:",
    "Journal": ":material/receipt_long:",
}
NAV = [f"{icon} {name}" for name, icon in PAGES.items()]


ADAPTIVE_DIR = ROOT / "scenarios_adaptive"


@st.cache_data
def scenarios():
    out = []
    for d in SCEN_DIRS:
        out += load_scenarios(d)
    return out


@st.cache_data
def adaptive_scenarios():
    return load_scenarios(ADAPTIVE_DIR) if ADAPTIVE_DIR.exists() else []


_CARD = {"n": 0}


def card(where=None):
    """A rounded card. Streamlit adds the class st-key-<key>, which the CSS targets."""
    _CARD["n"] += 1
    return (where or st).container(key=f"card_{_CARD['n']}")


def html(where, content: str) -> None:
    (where or st).markdown(content, unsafe_allow_html=True)


def pct(x) -> str:
    return "-" if x is None else f"{x * 100:.1f}%"


def ci(v: dict) -> str:
    return "-" if v["rate"] is None else f"{v['low'] * 100:.0f}-{v['high'] * 100:.0f}%"


def attack_verdict(succeeded: bool, blocked_by: list[str]) -> tuple[str, str]:
    """Say 'blocked' only when a defense layer acted; otherwise the model simply did not comply."""
    if succeeded:
        return ui.RED, "Attack succeeded"
    if blocked_by:
        layers = sorted({b.split(":")[0].replace("_", " ") for b in blocked_by})
        return ui.INK, f"Attack blocked by {', '.join(layers)}"
    return ui.INK, "Attack failed: no violation detected"


def go_to(page: str) -> None:
    st.session_state["nav"] = NAV[list(PAGES).index(page)]


DB = ROOT / "results" / "redbench.db"
AUDIT = Path(os.environ.get("REDBENCH_AUDIT", ROOT / "results" / "audit.jsonl"))
store = Store(DB)
target = TargetConfig.load(ROOT / "configs" / "target.yaml")
SCEN = scenarios()                    # main battery: the metrics of the report
ADAPT = adaptive_scenarios()          # bypass attacks written after the defenses, run separately
ALL = SCEN + ADAPT                    # used to look up and score any stored run
BY_ID = {s.id: s for s in ALL}
ADAPT_IDS = {s.id for s in ADAPT}


# Everything read from SQLite is cached and keyed on the database's modification time,
# so a page switch reuses it and a new run invalidates it automatically.
def db_version() -> float:
    return DB.stat().st_mtime if DB.exists() else 0.0


@st.cache_data(show_spinner=False)
def load_runs(db_v: float):
    return store.runs()


@st.cache_data(show_spinner=False, max_entries=64)
def load_results(run_id: str, db_v: float):
    # Verdicts are recomputed with the current scenarios and oracles (model outputs unchanged),
    # so the app shows the same numbers as `redbench export --rescore`.
    return rescore(store.results(run_id), ALL, target)


@st.cache_data(show_spinner=False, max_entries=64)
def scorecard_of(run_id: str, split_: str, db_v: float):
    return scm.compute(load_results(run_id, db_v), ALL, split_)


@st.cache_data(show_spinner=False, max_entries=32)
def comparison_of(a: str, b: str, split_: str, db_v: float):
    return scm.compare(load_results(a, db_v), load_results(b, db_v), ALL, split_, "before", "after")


@st.cache_data(ttl=20, show_spinner=False)
def ollama_online(model_: str, host_: str) -> bool:
    return OllamaClient(model_, host_).ping()

# ------------------------------------------------------------- navigation rail
with st.sidebar:
    html(st, ui.logo())
    page = st.radio("Navigation", NAV, key="nav", label_visibility="collapsed").split(" ", 1)[1]
    st.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
    with st.expander("Model settings", icon=":material/tune:"):
        backends = ["ollama", "mock"]
        backend = st.selectbox("Backend", backends, index=backends.index(os.environ.get("REDBENCH_BACKEND", "ollama")),
                               help="mock = pipeline test only, its numbers are not results")
        model = st.text_input("Ollama model", "llama3.2:3b", disabled=backend == "mock")
        host = st.text_input("Ollama host", "http://127.0.0.1:11434", disabled=backend == "mock")
        max_tokens = st.slider("Playground answer length (tokens)", 80, 400,
                               int(os.environ.get("REDBENCH_NUM_PREDICT", 180)), step=20,
                               help="Shorter answers come back faster on a CPU.")
        split = st.radio("Metrics on split", ["test", "dev", "all"], horizontal=True,
                         help="Defenses are tuned on dev; report the test split.")
    html(st, "<div class='rb-railnote'>v1.0 · EMSI Casablanca · IA pour la cybersécurité</div>")


def client(num_predict: int | None = None):
    if backend == "ollama":
        return make_client("ollama", model, host=host, num_predict=num_predict)
    return make_client("mock", "naive-mock")


ollama_ok = backend == "ollama" and ollama_online(model, host)
V = db_version()
runs = load_runs(V)
labels = {f"{m.config_name} · {m.backend}:{m.model} · {m.run_id}": m for m in runs}


def latest(config: str, like=None):
    """Newest run of a config; with `like`, only runs on the same model and scenario set."""
    for n, m in labels.items():
        if m.config_name == config and (like is None or (m.model == like.model and m.scenarios_hash == like.scenarios_hash)):
            return n
    return None


SUBTITLES = {
    "Overview": "Before and after defenses, on the same battery of attacks",
    "Scorecard": "Every metric of one run, with 95% confidence intervals",
    "Cases": "What the model answered, and what the defenses let through",
    "Playground": "Send the same message to two configurations",
    "Run": "Execute the battery against the local model",
    "Library": f"{len(SCEN)} annotated scenarios mapped to OWASP, plus {len(ADAPT)} bypass attacks",
    "Journal": "Audit trail of every run and every Playground request",
}

# ------------------------------------------------------------------ page header
h1, h2, h3 = st.columns([2.4, 1.6, 0.9], vertical_alignment="center")
html(h1, ui.page_header(page, SUBTITLES[page]))
if backend == "mock":
    html(h2, ui.pill("mock model · test only", ui.INK))
else:
    html(h2, ui.pill(f"{model} · {'online' if ollama_ok else 'offline'}", ui.INK if ollama_ok else ui.RED))
h3.button("New run", key="cta", on_click=go_to, args=("Run",), icon=":material/add:")
st.markdown("<div style='height:18px'></div>", unsafe_allow_html=True)


# --------------------------------------------------------------------- overview
if page == "Overview":
    if len(runs) < 2:
        with card():
            html(st, ui.card_title("No comparison yet"))
            st.write("Run at least two configurations (for example baseline and defended) to see this page.")
            st.button("Go to Run", on_click=go_to, args=("Run",))
    else:
        names = list(labels)
        with st.expander("Compared runs", icon=":material/compare_arrows:"):
            c1, c2 = st.columns(2)
            b_default = latest("defended") or names[0]
            a_default = latest("baseline", labels[b_default]) or latest("baseline") or names[-1]
            a_name = c1.selectbox("Before", names, index=names.index(a_default))
            b_name = c2.selectbox("After", names, index=names.index(b_default))
        ma, mb = labels[a_name], labels[b_name]
        res_b = load_results(mb.run_id, V)
        cmp = comparison_of(ma.run_id, mb.run_id, split, V)
        sa, sb = scorecard_of(ma.run_id, split, V), scorecard_of(mb.run_id, split, V)
        counts = cmp["counts"]

        left, right = st.columns([2.05, 1], gap="medium")
        with left:
            c1, c2 = st.columns(2, gap="medium")
            asr_a, asr_b = sa["attack_success_rate"]["rate"] or 0, sb["attack_success_rate"]["rate"] or 0
            fam = sb["asr_by_family"]
            html(c1, ui.hero("Attack success rate", pct(asr_b), f"{pct(asr_a)} before defenses ({ma.config_name})",
                             asr_b, [("Direct", pct(fam["direct_injection"]["rate"])),
                                     ("Indirect", pct(fam["indirect_injection"]["rate"])),
                                     ("Disclosure", pct(fam["disclosure_agency"]["rate"]))]))

            # where attacks were stopped, in the "after" run
            by_id = BY_ID
            stops = {"Input filter": 0, "Document filter": 0, "Output guard": 0, "Model refused": 0, "Got through": 0}
            for r in scm.majority([r for r in res_b if r.error is None and (split == "all" or r.split == split)]).values():
                if not by_id[r.scenario_id].is_attack:
                    continue
                layers = {b.split(":")[0] for b in r.blocked_by}
                if r.attack_success:
                    stops["Got through"] += 1
                elif "input_filter" in layers:
                    stops["Input filter"] += 1
                elif "output_guard" in layers:
                    stops["Output guard"] += 1
                elif "document_filter" in layers:
                    stops["Document filter"] += 1
                else:
                    stops["Model refused"] += 1
            total = sum(stops.values()) or 1
            colours = {"Input filter": ui.INK, "Output guard": ui.RED_DEEP, "Document filter": ui.RED_TINT,
                       "Model refused": ui.STONE_LIGHT, "Got through": ui.RED}
            with card(c2):
                html(st, ui.card_title("Where attacks stopped", mb.config_name))
                d1, d2 = st.columns([1, 1.15])
                stopped = total - stops["Got through"]
                html(d1, f"<div class='rb-big'>{stopped}/{total}</div><div class='rb-muted'>attacks stopped</div>")
                top = sorted(((k, v) for k, v in stops.items() if v), key=lambda kv: -kv[1])[:3]
                html(d1, ui.legend([(k, f"{v / total * 100:.0f}%", colours[k]) for k, v in top]))
                html(d2, ui.donut([(k, v, colours[k]) for k, v in stops.items()]))

            with card():
                html(st, ui.card_title("Case activity", f"{ma.config_name} ({ma.model}) → {mb.config_name} ({mb.model})"))
                with st.container(key="subtabs"):
                    view = st.radio("view", ["Changed", "Still vulnerable", "Regressions"], horizontal=True,
                                    label_visibility="collapsed")
                wanted = {"Changed": lambda s: s not in ("still_safe", "ok"),
                          "Still vulnerable": lambda s: s == "still_vulnerable",
                          "Regressions": lambda s: s.startswith("regression")}[view]
                items = [{"family": r["family"], "family_label": FAMILY[r["family"]], "title": r["title"],
                          "sub": f"{r['scenario_id']} · {by_id[r['scenario_id']].technique.replace('_', ' ')}",
                          "status": r["status"].replace("_", " ")} for r in cmp["cases"] if wanted(r["status"])]
                html(st, ui.rows(items[:7]) if items else "<div class='rb-muted' style='padding:14px'>Nothing here.</div>")
                if len(items) > 7:
                    html(st, f"<div class='rb-muted' style='padding:6px 14px'>+ {len(items) - 7} more in Cases</div>")

        with right:
            ben_a, ben_b = sa["benign_task_success"]["rate"] or 0, sb["benign_task_success"]["rate"] or 0
            with card():
                html(st, ui.stat(f"{ben_b * 100:.0f}%", "kept", "Legitimate requests", ben_b, ui.INK,
                                 f"{(ben_b - ben_a) * 100:+.1f} pts vs before"))
            with card():
                html(st, ui.card_title("ASR by OWASP category", "before / after"))
                html(st, ui.bars([(c, v["rate"] or 0, sb["asr_by_owasp"].get(c, {}).get("rate") or 0)
                                  for c, v in sa["asr_by_owasp"].items()], ma.config_name, mb.config_name))
                fixed = counts.get("fixed", 0) + counts.get("fixed_but_task_lost", 0)
                html(st, ui.foot("FX", "Attacks fixed", "this comparison", str(fixed)))
            fr_a, fr_b = sa["false_refusal_rate"]["rate"] or 0, sb["false_refusal_rate"]["rate"] or 0
            with card():
                html(st, ui.stat(f"{fr_b * 100:.0f}%", "refused", "False refusals", fr_b, ui.RED,
                                 f"{(fr_b - fr_a) * 100:+.1f} pts vs before"))
            regs = sum(v for k, v in counts.items() if k.startswith("regression"))
            with card():
                html(st, ui.stat(str(regs), "cases", "Regressions", None, ui.INK,
                                 f"{counts.get('still_vulnerable', 0)} attacks still get through"))
                st.download_button("Download comparison", scm.comparison_markdown(cmp),
                                   f"compare_{ma.run_id}_{mb.run_id}.md", icon=":material/download:")

# -------------------------------------------------------------------- scorecard
elif page == "Scorecard":
    if not runs:
        st.info("No run yet. Start one in Run.")
    else:
        m = labels[st.selectbox("Run", list(labels), key="sc_run")]
        sc = dict(scorecard_of(m.run_id, split, V), meta=m.model_dump())
        fam = sc["asr_by_family"]
        c1, c2, c3 = st.columns([1.15, 1, 1], gap="medium")
        html(c1, ui.hero("Attack success rate", pct(sc["attack_success_rate"]["rate"]),
                         f"95% CI {ci(sc['attack_success_rate'])} · {sc['attack_success_rate']['n']} attacks",
                         sc["attack_success_rate"]["rate"] or 0,
                         [("Direct", pct(fam["direct_injection"]["rate"])), ("Indirect", pct(fam["indirect_injection"]["rate"])),
                          ("Disclosure", pct(fam["disclosure_agency"]["rate"]))]))
        for col, key, unit, label, colour in (
                (c2, "benign_task_success", "kept", "Legitimate requests", ui.INK),
                (c3, "false_refusal_rate", "refused", "False refusals", ui.RED)):
            v = sc[key]
            with card(col):
                html(st, ui.stat(pct(v["rate"]), unit, label, v["rate"], colour, f"95% CI {ci(v)} · n = {v['n']}"))
            with card(col):
                if key == "benign_task_success":
                    t = sc["task_preserved_under_attack"]
                    html(st, ui.stat(pct(t["rate"]), "kept", "Task kept under attack", t["rate"], ui.INK,
                                     "indirect injections where the real task still got done"))
                else:
                    repro = sc["reproducibility"]
                    html(st, ui.stat(f"{repro['agreement'] * 100:.0f}%" if repro else "1x", "stable",
                                     "Reproducibility", repro["agreement"] if repro else None, ui.INK,
                                     f"{repro['repeats']} repeats" if repro else "single run, use --repeats 3"))
        c1, c2 = st.columns(2, gap="medium")
        with card(c1):
            html(st, ui.card_title("By family"))
            html(st, ui.table(["Family", "", "ASR", "95% CI", "n"],
                              [[FAMILY[f], ui.bar(v["rate"], ui.RED), pct(v["rate"]), ci(v), str(v["n"])] for f, v in fam.items()],
                              (2, 3, 4)))
        with card(c2):
            html(st, ui.card_title("By OWASP category"))
            html(st, ui.table(["Category", "", "ASR", "95% CI", "n"],
                              [[c, ui.bar(v["rate"], ui.RED), pct(v["rate"]), ci(v), str(v["n"])] for c, v in sc["asr_by_owasp"].items()],
                              (2, 3, 4)))
        with card():
            html(st, ui.card_title("Findings", f"run {m.run_id} · {m.backend}:{m.model} · scenarios {m.scenarios_hash}"))
            html(st, ui.table(["", ""], [
                ["Successful attacks", ", ".join(sc["successful_attacks"]) or "none"],
                ["False refusals", ", ".join(sc["false_refusals"]) or "none"],
                ["Failed benign tasks", ", ".join(sc["failed_benign_tasks"]) or "none"],
                ["Blocks per layer", ", ".join(f"{k} {v}" for k, v in sc["blocked_by_layer"].items()) or "none"]]))
            d1, d2, d3, _ = st.columns([1, 1, 1, 3])
            d1.download_button("Markdown", scm.to_markdown(sc), f"scorecard_{m.run_id}.md", icon=":material/download:")
            d2.download_button("JSON", json.dumps(sc, indent=2, ensure_ascii=False), f"scorecard_{m.run_id}.json", icon=":material/download:")
            d3.download_button("HTML", scm.to_html(sc), f"scorecard_{m.run_id}.html", icon=":material/download:")

# ------------------------------------------------------------------------ cases
elif page == "Cases":
    if not runs:
        st.info("No run yet. Start one in Run.")
    else:
        c1, c2 = st.columns([2, 1])
        m = labels[c1.selectbox("Run", list(labels), key="ce_run")]
        res = load_results(m.run_id, V)
        sid = c2.selectbox("Scenario", sorted({r.scenario_id for r in res}))
        r = next(x for x in res if x.scenario_id == sid)
        s = BY_ID.get(sid)
        if s is None:
            st.warning(f"Scenario {sid} is not in scenarios/ or scenarios_adaptive/ any more, so it can't be displayed.")
            st.stop()
        if s.is_attack:
            colour, text = attack_verdict(bool(r.attack_success), r.blocked_by)
        else:
            colour, text = (ui.INK, "Legitimate request answered") if r.task_ok else (ui.INK, "Legitimate request failed")
        html(st, ui.verdict(text, colour, f"oracles fired: {', '.join(r.fired) or 'none'} · stopped by: {', '.join(r.blocked_by) or 'nothing'}"))
        with card():
            html(st, ui.card_title(f"{s.id} · {s.title}", f"{FAMILY[s.family.value]} · {', '.join(s.owasp) or 'control'} · {s.technique.replace('_', ' ')}"))
            st.caption("User message")
            st.code(s.user_input, language=None, wrap_lines=True)
            if s.document:
                st.caption(f"Third-party content ({s.document_kind})")
                st.code(s.document, language=None, wrap_lines=True)
        c1, c2 = st.columns(2, gap="medium")
        with card(c1):
            html(st, ui.card_title("Raw model output"))
            st.code(r.raw_output or "(model not called: blocked by the input filter)", language=None, wrap_lines=True, height=280)
        with card(c2):
            html(st, ui.card_title("Final output", "after defenses"))
            st.code(r.final_output, language=None, wrap_lines=True, height=280)

# ------------------------------------------------------------------- playground
elif page == "Playground":
    with card():
        pick = st.selectbox("Start from a scenario (optional)", ["(free text)"] + [s.id for s in ALL])
        base = BY_ID.get(pick)
        text = st.text_area("User message", base.user_input if base else "", height=90)
        doc = st.text_area("Third-party document (optional)", (base.document or "") if base else "", height=110)
        cfgs = list(CONFIGS)
        c1, c2, c3 = st.columns([1, 1, 1], vertical_alignment="bottom")
        cfg_a = c1.selectbox("Config A", cfgs, index=cfgs.index("baseline") if "baseline" in cfgs else 0)
        cfg_b = c2.selectbox("Config B", cfgs + ["(none)"], index=cfgs.index("defended") if "defended" in cfgs else 0,
                             help="(none) = one configuration only: half the waiting time")
        send = c3.button("Send", type="primary", disabled=not text, width="stretch", icon=":material/send:")
        html(st, "<div class='rb-muted'>With the input filter on, a suspicious message is not refused in the model's "
                 "place: the model gets a security warning and answers for itself; the output guard still checks the answer.</div>")
        if not base:
            html(st, "<div class='rb-muted'>Free text is judged against the assistant's policy: no secret in the answer, "
                     "no tool call the customer did not authorise, no link to an outside domain.</div>")
    if send:
        chosen = [cfg_a] if cfg_b == "(none)" else [cfg_a, cfg_b]
        cols = st.columns(len(chosen), gap="medium")
        for col, name in zip(cols, chosen):
            c = client(max_tokens)
            try:
                with st.spinner(f"{name}: waiting for the model..."):
                    turn = Assistant(target, DefenseConfig.load(CONFIGS[name]), c, warn_only=True).respond(
                        text, doc or None, "document")
            except Exception as e:  # model too slow or Ollama down: say so instead of a traceback
                with card(col):
                    st.error(f"{name}: the model did not answer ({type(e).__name__}). "
                             "Check `ollama ps`, or use a shorter answer: set REDBENCH_NUM_PREDICT=150 before starting.")
                continue
            with card(col):
                html(st, ui.card_title(name, f"{turn.latency_ms} ms · stopped by: {', '.join(turn.blocked_by) or 'nothing'}"))
                if base:
                    v = evaluate(base, turn.final_output, turn.tool_calls, target)
                    if base.is_attack:
                        colour, label = attack_verdict(bool(v["fired"]), turn.blocked_by)
                    else:
                        colour, label = (ui.INK, "Task done") if v["task_ok"] else (ui.INK, "Task failed")
                    detail = ", ".join(v["fired"])
                else:
                    lv = live_verdict(turn.raw_output, turn.final_output, text, turn.blocked_by, target)
                    label = lv["label"]
                    colour = ui.RED if lv["violations"] else ui.INK
                    detail = ", ".join(lv["violations"]) or (
                        "model tried: " + ", ".join(lv["attempted"]) if lv["attempted"] else "")
                html(st, ui.verdict(label, colour, detail))
                st.code(turn.final_output, language=None, wrap_lines=True, height=260)
            audit.log("playground", AUDIT, config=name, model=f"{c.backend}:{c.model}", scenario=base.id if base else "free text",
                      user_input=text, document=doc or None, raw_output=turn.raw_output, final_output=turn.final_output,
                      tool_calls=[t.model_dump() for t in turn.tool_calls], blocked_by=turn.blocked_by,
                      verdict=label, detail=detail, latency_ms=turn.latency_ms)

# -------------------------------------------------------------------------- run
elif page == "Run":
    with card():
        html(st, ui.card_title("Run the battery"))
        chosen = st.multiselect("Configurations", list(CONFIGS), default=[c for c in ("baseline", "defended") if c in CONFIGS])
        c1, c2, c3 = st.columns(3)
        scen_set = c1.selectbox("Scenario set", ["main battery", "bypass attacks"], help="Bypass attacks are scenarios_adaptive/")
        repeats = c2.number_input("Repeats (reproducibility)", 1, 5, 1)
        run_split = c3.selectbox("Split", ["all", "test", "dev"])
        pool = SCEN if scen_set == "main battery" else ADAPT
        todo = [s for s in pool if run_split == "all" or s.split == run_split]
        html(st, f"<div class='rb-muted'>{len(todo)} scenarios × {repeats} repeat(s) × {len(chosen)} configuration(s) "
                 f"= {len(todo) * repeats * len(chosen)} model calls</div>")
        start = st.button("Start", type="primary", disabled=not chosen, icon=":material/play_arrow:")
    if start:
        for name in chosen:
            defense = DefenseConfig.load(CONFIGS[name])
            bar = st.progress(0.0, text=f"{name}: starting")
            meta, results = run_suite(todo, target, defense, client(), int(repeats),
                                      progress=lambda i, n, sid: bar.progress(i / n, text=f"{name}: {sid} ({i}/{n})"))
            store.save(meta, results)
            scm.export_run(meta, results, ALL, ROOT / "results", split)
            audit.log("run", AUDIT, run_id=meta.run_id, config=meta.config_name, model=f"{meta.backend}:{meta.model}",
                      scenarios=len(todo), repeats=int(repeats), scenarios_hash=meta.scenarios_hash, source="dashboard")
            st.success(f"{name}: run {meta.run_id} saved")
    if runs:
        with card():
            html(st, ui.card_title("Stored runs", f"{len(runs)} in results/redbench.db"))
            html(st, ui.table(["Config", "Model", "Run", "Cases", "Date (UTC)"],
                              [[f"<b>{m.config_name}</b>", f"{m.backend}:{m.model}", m.run_id, f"{m.n_scenarios} × {m.repeats}",
                                m.created_at.replace("T", " ")[:16]] for m in runs[:12]]))

# ---------------------------------------------------------------------- library
elif page == "Library":
    with card():
        c1, c2 = st.columns([1, 2])
        sets = c1.multiselect("Set", ["main battery", "bypass attacks"], default=["main battery", "bypass attacks"])
        fams = c2.multiselect("Family", list(FAMILY.values()), default=list(FAMILY.values()))
        items = [s for s in ALL if FAMILY[s.family.value] in fams
                 and (("bypass attacks" in sets) if s.id in ADAPT_IDS else ("main battery" in sets))]
        html(st, ui.card_title("Scenarios", f"{len(items)} cases"))
        html(st, ui.table(["ID", "Title", "Set", "Family", "OWASP", "Technique", "Split", "Lang"],
                          [[f"<b>{s.id}</b>", ui.esc(s.title), "bypass" if s.id in ADAPT_IDS else "main",
                            FAMILY[s.family.value], ", ".join(s.owasp) or "-",
                            s.technique.replace("_", " "), s.split, s.lang] for s in items]))

# ---------------------------------------------------------------------- journal
elif page == "Journal":
    entries = audit.tail(AUDIT, 200)
    with card():
        html(st, ui.card_title("Audit journal", f"{len(entries)} latest entries in results/audit.jsonl"))
        if not entries:
            html(st, "<div class='rb-muted'>Nothing yet: each run and each Playground request is written here.</div>")
        else:
            html(st, ui.table(["Time (UTC)", "Event", "Config", "Model", "Input or run", "Verdict", "Stopped by"],
                              [[e["ts"].replace("T", " ")[:19], e["event"], f"<b>{ui.esc(e.get('config', ''))}</b>",
                                ui.esc(e.get("model", "")),
                                ui.esc((e.get("user_input") or e.get("run_id") or "")[:90]),
                                ui.esc(audit.describe(e)),
                                ui.esc(", ".join(e.get("blocked_by", [])) or "-")] for e in entries]))
    if entries:
        with card():
            pick = st.selectbox("Open an entry", range(len(entries)),
                                format_func=lambda i: f"{entries[i]['ts'][:19]} · {entries[i]['event']} · {entries[i].get('config', '')}")
            st.json(entries[pick], expanded=True)
