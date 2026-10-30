#!/usr/bin/env python3
"""prompt-coach — release test harness.

Run after every release to confirm the plugin's live behaviors still work.
Self-contained: spins up throwaway HOME + repo dirs per check, drives the
UserPromptSubmit hook (analyze-prompt.py) and the config surface (config.py)
as real subprocesses, and asserts on their output.

    python3 scripts/test-harness.py           # run all, human summary
    python3 scripts/test-harness.py --json     # machine-readable
    echo $?                                    # 0 = all pass, 1 = failure(s)

No external deps. Mocks `webbrowser` (via PYTHONPATH) for --open checks so
nothing actually launches a browser.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ANALYZER = HERE / "analyze-prompt.py"
CONFIG = HERE / "config.py"
REPO_ROOT = HERE.parent.parent.parent  # …/alexmskills

_results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    _results.append((name, ok, detail))


# ── harness plumbing ────────────────────────────────────────────────────────

def _fresh() -> tuple[Path, Path]:
    """A throwaway HOME + repo cwd, each with .claude/prompt-coach/."""
    home = Path(tempfile.mkdtemp())
    cwd = Path(tempfile.mkdtemp())
    (home / ".claude/prompt-coach").mkdir(parents=True)
    (cwd / ".claude/prompt-coach").mkdir(parents=True)
    return home, cwd


def _hook(cwd: Path, home: Path, prompt: str) -> str:
    """Drive the UserPromptSubmit hook; return additionalContext (or '')."""
    env = dict(os.environ)
    env["HOME"] = str(home)
    r = subprocess.run(
        [sys.executable, str(ANALYZER)],
        input=json.dumps({"cwd": str(cwd), "prompt": prompt}),
        capture_output=True, text=True, env=env,
    )
    if r.stdout.strip().startswith("{"):
        try:
            return r.stdout, json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"]
        except Exception:
            return r.stdout, ""
    return r.stdout, ""


def _cfg(cwd: Path, home: Path, *args: str, mock_browser: bool = False):
    env = dict(os.environ)
    env["HOME"] = str(home)
    if mock_browser:
        mock = Path(tempfile.mkdtemp())
        (mock / "webbrowser.py").write_text(
            "import sys\ndef open(u,*a,**k):\n"
            " sys.stderr.write('WB:'+u+chr(10)); return True\n")
        env["PYTHONPATH"] = str(mock)
    return subprocess.run(
        [sys.executable, str(CONFIG), "--cwd", str(cwd), *args],
        capture_output=True, text=True, env=env,
    )


# ── checks ──────────────────────────────────────────────────────────────────

def t_hook_clean_ack():
    h, c = _fresh()
    _, ctx = _hook(c, h, "In src/auth/login.py, make handleLogin reject empty "
                          "passwords with a 422; keep tests green.")
    check("clean prompt → ✓ ack",
          "✓ prompt-coach · clean prompt" in ctx, ctx[:120])


def t_ack_is_informative():
    """v0.41.1 — the ack NAMES the rule (what you satisfied / what's watched)
    instead of a bare count like 'watching 1 rule'."""
    h, c = _fresh()
    # A clean, non-demonstrating prompt → 'watching for: <rule>' (named).
    _, ctx = _hook(c, h, "what can we do based on the sources")
    informative = ("watching for:" in ctx or "you used " in ctx
                   or "closest to mastery:" in ctx)
    bare_count = bool(re.search(r"watching \d+ rule", ctx))
    check("ack names the rule (no bare 'watching N rules')",
          informative and not bare_count, ctx.split("clean prompt")[-1][:80])


def t_hook_collaborator_block_with_urls():
    h, c = _fresh()
    _, ctx = _hook(c, h, "fix it fast")
    ok = ("collaborator mode" in ctx and "https://platform.claude.com" in ctx)
    check("rule-firing prompt → collaborator block w/ clickable URL", ok, ctx[:120])


def t_show_source_urls_off():
    h, c = _fresh()
    (h / ".claude/prompt-coach/config.json").write_text(
        json.dumps({"show_source_urls": False}))
    _, ctx = _hook(c, h, "fix it fast")
    check("show_source_urls=false → slug only, no URL",
          "https://" not in ctx and "be-clear-and-direct" in ctx, ctx[:120])


def t_enabled_false_silent():
    h, c = _fresh()
    (h / ".claude/prompt-coach/config.json").write_text(json.dumps({"enabled": False}))
    raw, ctx = _hook(c, h, "fix it fast")
    check("enabled=false → fully silent", not ctx and not raw.strip(), raw[:80])


def t_no_double_count():
    h, c = _fresh()
    _hook(c, h, "fix it fast")
    st = json.loads((h / ".claude/prompt-coach/state.json").read_text())
    ft = st.get("rules", {}).get("vague-reference", {}).get("fires_total", 0)
    check("fires_total increments by exactly 1 (no double-count)", ft == 1,
          f"fires_total={ft}")


def t_mastery_congrats():
    h, c = _fresh()
    sp = h / ".claude/prompt-coach/state.json"
    _hook(c, h, "hello there friend")
    st = json.loads(sp.read_text())
    # v0.40 — mastery is demonstration-driven: seed 2 demonstrations + a
    # clean streak past the regression guard, then send a prompt that
    # DEMONSTRATES scoped reference (names a file/function) so the mirroring
    # positive fires → demonstrations hits 3 → vague-reference masters.
    st.setdefault("rules", {})["vague-reference"] = {
        "status": "practicing", "fires_total": 1, "clean_streak": 5,
        "demonstrations": 2, "last_fired_at": None, "last_nudged_at": None,
        "graduated_at": None}
    sp.write_text(json.dumps(st))
    _, ctx = _hook(c, h, "In src/db/pool.py, cap the connection pool at 20; "
                         "keep the existing retry logic untouched.")
    check("mastery event → 🎓 congrats renders inline",
          "🎓 prompt-coach — " in ctx and "mastered" in ctx.lower(), ctx[:120])


def t_collaborator_gate_configurable():
    """collaborator_gate (v0.43) — default false renders an HONEST 'proceeding'
    block that names which prompt it used and does NOT pretend to wait; true
    renders a real gate that STOPS. Both must state the '▸ Working from' prompt
    (the always-on clarity fix). Template must format without KeyError."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("_an5", ANALYZER)
    m = importlib.util.module_from_spec(spec)
    sys.modules["_an5"] = m
    spec.loader.exec_module(m)
    default_off = m.DEFAULT_CONFIG.get("collaborator_gate") is False
    honest = m._v34_context_for_claude("fix it", ["vague-reference"], gate=False)
    gated = m._v34_context_for_claude("fix it", ["vague-reference"], gate=True)
    honest_ok = ("Proceeding with this rewrite" in honest
                 and "Do NOT wait for confirmation" in honest
                 and "I'll wait" not in honest
                 and "▸ Working from" in honest)
    gated_ok = ("real gate" in gated and "STOP" in gated
                and "I'll wait" in gated
                and "Proceeding with this rewrite now" not in gated
                and "▸ Working from" in gated)
    check("collaborator_gate: default honest+names-prompt, gate=true stops+waits",
          bool(default_off and honest_ok and gated_ok),
          f"default_off={default_off} honest_ok={honest_ok} gated_ok={gated_ok}")


def t_rule_help_covers_all():
    """RULE_HELP (v0.44) — every shipped rule has human-facing help: a plain
    'catches' line + a bad and good example. A new rule can't ship without it.
    Also asserts build_dashboard surfaces those fields."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("_an6", ANALYZER)
    m = importlib.util.module_from_spec(spec)
    sys.modules["_an6"] = m
    spec.loader.exec_module(m)
    help_ = getattr(m, "RULE_HELP", {})
    missing = []
    for r in m.RULES:
        h = help_.get(r.id)
        if not h or not h.get("catches") or not h.get("bad") or not h.get("good"):
            missing.append(r.id)
    check("RULE_HELP covers all rules with catches + bad + good examples",
          not missing, f"missing/incomplete: {missing[:6]}")


def t_rules_doc_in_sync():
    """gen-rules-doc.py (v0.44.1) — the Antora per-rule reference is generated
    from build_dashboard, one entry per rule, each with an example + a Refs
    line. Also asserts the shipped .adoc is regenerated (no drift): its block
    between the markers must equal a fresh render."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("_gen", HERE / "gen-rules-doc.py")
    gen = importlib.util.module_from_spec(spec)
    sys.modules["_gen"] = gen
    spec.loader.exec_module(gen)
    cfg = gen._load_config()
    fragment = gen.render(cfg.build_dashboard(Path("/tmp")))
    n_rules = len(cfg.RULES)
    ok_shape = (fragment.count("::") == n_rules
                and fragment.count("_Refs:_") == n_rules
                and "✗ `" in fragment and "✓ `" in fragment)
    check(f"gen-rules-doc renders all {n_rules} rules with example + Refs",
          ok_shape, f"::={fragment.count('::')} refs={fragment.count('_Refs:_')}")
    # Each generated block now lands on its own page (the catalog alone was 350
    # lines inside an 824-line overview). Check each against its own target, or
    # a page could silently lose its generated half and still pass.
    def _page(path):
        return path.read_text() if path.exists() else ""
    data = cfg.build_dashboard(Path("/tmp"))
    summary = gen.render_summary(data)
    config = gen.render_config(data)
    # summary reports the real counts; config table has one row per schema key.
    n_cfg = len(data.get("config", []))
    summ_ok = f"**{n_rules} rules**" in summary and f"**{n_cfg} configuration keys**" in summary
    cfg_ok = config.count("| `") >= n_cfg   # one row per key (+ header cells)
    check(f"gen-rules-doc summary+config render real counts ({n_rules} rules, {n_cfg} keys)",
          bool(summ_ok and cfg_ok),
          f"summary_ok={summ_ok} config_rows_ok={cfg_ok}")
    targets = [
        ("prompt-coach.adoc", gen.ADOC, summary),
        ("prompt-coach-rules.adoc", gen.RULES_ADOC, fragment),
        ("prompt-coach-config.adoc", gen.CONFIG_ADOC, config),
    ]
    drifted = [name for name, path, frag in targets if frag.strip() not in _page(path)]
    in_sync = not drifted and gen.BEGIN in _page(gen.RULES_ADOC)
    check("all three docs pages are in sync (run make docs-rules)", in_sync,
          f"drifted: {', '.join(drifted) or 'BEGIN marker missing from the rules page'}")


def t_web_dashboard_serves():
    """serve.py (v0.44) — the localhost dashboard serves the page + JSON, a
    config POST validates+persists to the scoped file, an action resets, and a
    bad key is rejected 400. Runs on an ephemeral 127.0.0.1 port in a throwaway
    repo so it never touches real config."""
    import importlib.util, threading, json as _json, tempfile, urllib.request
    from urllib.error import HTTPError
    spec = importlib.util.spec_from_file_location("_serve", HERE / "serve.py")
    srv = importlib.util.module_from_spec(spec)
    sys.modules["_serve"] = srv
    spec.loader.exec_module(srv)
    repo = Path(tempfile.mkdtemp())
    s = srv.make_server(repo, 0)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{s.server_address[1]}"

    def call(path, body=None):
        req = urllib.request.Request(
            base + path,
            data=None if body is None else _json.dumps(body).encode(),
            headers={"content-type": "application/json"},
            method="POST" if body is not None else "GET")
        try:
            return json.loads(urllib.request.urlopen(req, timeout=5).read())
        except HTTPError as e:            # 400 for a rejected write — read body
            return json.loads(e.read())

    try:
        page = urllib.request.urlopen(base + "/", timeout=5).read()
        data = call("/api/data")
        wrote = call("/api/config",
                     {"key": "collaborator_gate", "value": True, "scope": "repo"})
        persisted = _json.loads(
            (repo / ".claude" / "prompt-coach" / "config.json").read_text())
        reset = call("/api/action",
                     {"action": "reset-key", "key": "collaborator_gate", "scope": "repo"})
        badkey = call("/api/config", {"key": "nope", "value": 1, "scope": "global"})
        src = data.get("sources", {})
        items = src.get("items", [])
        # ranked by importance: an official-tier source sorts before any
        # practitioner-tier one, and every item is attributed to >=1 rule.
        auth_rank = {"official": 0, "foundational": 1, "practitioner": 2}
        ranked_ok = (bool(items)
                     and all(it.get("cite_count", 0) >= 1 for it in items)
                     and [auth_rank.get(it["authority"], 9) for it in items]
                         == sorted(auth_rank.get(it["authority"], 9) for it in items))
        srcpage_ok = b'data-page="sources"' in page
        ok = (b"prompt-coach dashboard" in page
              and len(data.get("rules", [])) == len(srv._cfg.RULES)
              and len(data.get("config", [])) >= 1
              and wrote.get("ok") and persisted.get("collaborator_gate") is True
              and reset.get("ok") and badkey.get("ok") is False
              and src.get("total") == len(items) and ranked_ok and srcpage_ok)
    finally:
        s.shutdown()
    check("web dashboard: serves page + JSON (incl. ranked Sources tab), "
          "config POST persists, bad key 400",
          bool(ok),
          f"rules={len(data.get('rules',[]))} sources={src.get('total')} "
          f"ranked={ranked_ok} srcpage={srcpage_ok} wrote={wrote.get('ok')} "
          f"persisted={persisted.get('collaborator_gate')} badkey_ok={badkey.get('ok')}")


def t_earned_mastery_demonstration_driven():
    """v0.40 — the core fix: mastery comes from DEMONSTRATIONS (using the
    technique), not from clean prompts that never exercise the rule.
    (a) A demonstrating clean prompt increments `demonstrations`.
    (b) Clean-but-non-demonstrating prompts do NOT march a rule to mastery —
        the old absence-driven bug."""
    h, c = _fresh()
    sp = h / ".claude/prompt-coach/state.json"
    _hook(c, h, "hello there friend")
    # (a) a prompt that names a file demonstrates scoped reference
    _hook(c, h, "In src/api/routes.py, add a health check endpoint returning 200; "
                "leave the existing routes untouched.")
    st = json.loads(sp.read_text())
    demos = int(st.get("rules", {}).get("vague-reference", {}).get("demonstrations", 0))
    # (b) many clean-but-empty prompts must NOT master vague-reference
    for _ in range(20):
        _hook(c, h, "hello there friend")
    st2 = json.loads(sp.read_text())
    status = st2.get("rules", {}).get("vague-reference", {}).get("status", "practicing")
    check("earned mastery: demonstrations count + no mastery-by-absence",
          demos >= 1 and status != "mastered",
          f"demos_after_demo={demos} status_after_20_empty={status}")


def t_picker_skip():
    """A prompt that looks like a picker answer should be skipped when the
    prior assistant turn was a real picker. We simulate by writing a
    transcript the analyzer reads. Simplest proxy: a bare conversational
    answer is skipped as conversational."""
    h, c = _fresh()
    raw, ctx = _hook(c, h, "yes")
    st = json.loads((h / ".claude/prompt-coach/state.json").read_text())
    # 'yes' is conversational → skipped, no collaborator block
    check("conversational 'yes' → skipped (no coach block)",
          "collaborator mode" not in ctx, ctx[:80])


def t_config_roundtrip():
    h, c = _fresh()
    r = _cfg(c, h, "get", "show_source_urls")
    ok_get = "True" in r.stdout
    _cfg(c, h, "--scope", "global", "set", "show_source_urls", "false")
    r2 = _cfg(c, h, "get", "show_source_urls")
    ok_set = "False" in r2.stdout
    r3 = _cfg(c, h, "describe", "show_source_urls")
    ok_desc = "clickable" in r3.stdout.lower()
    check("config get/set/describe roundtrip", ok_get and ok_set and ok_desc,
          f"get={ok_get} set={ok_set} desc={ok_desc}")


def t_mastery_reset_zeros_demonstrations():
    """v0.40.1 — mastery-reset must zero `demonstrations` (the mastery
    driver) and drop the `mastery_basis` tag; otherwise a
    demonstration-earned rule would instantly re-master after a reset."""
    h, c = _fresh()
    sp = h / ".claude/prompt-coach/state.json"
    sp.write_text(json.dumps({"rules": {"no-verify-loop": {
        "status": "mastered", "fires_total": 2, "clean_streak": 9,
        "demonstrations": 5, "mastery_basis": "demonstrated"}}}))
    _cfg(c, h, "mastery-reset", "no-verify-loop")
    rs = json.loads(sp.read_text()).get("rules", {}).get("no-verify-loop", {})
    check("mastery-reset zeros demonstrations + drops mastery_basis",
          rs.get("demonstrations") == 0 and rs.get("status") == "practicing"
          and "mastery_basis" not in rs,
          f"demos={rs.get('demonstrations')} status={rs.get('status')} "
          f"basis_present={'mastery_basis' in rs}")


def t_analyze_single():
    h, c = _fresh()
    r = _cfg(c, h, "--json", "analyze", "fix it and make it better and faster")
    try:
        d = json.loads(r.stdout)
        ok = d["mode"] == "single" and len(d["fired"]) >= 3 and d["fired"][0].get("url")
    except Exception:
        ok = False
    check("analyze <text> → full-catalog fired[] with URLs", ok, r.stdout[:100])


def t_analyze_history():
    h, c = _fresh()
    # seed a log
    log = c / ".claude/prompt-coach/log.md"
    log.write_text(
        "- [t] fired=[—] outcome=collaborator:candidates=1 prompt=«fix it»\n"
        "- [t] fired=[—] outcome=ack:clean prompt=«In src/x.py cap pool at 20»\n")
    r = _cfg(c, h, "--json", "analyze", "--last", "5")
    try:
        d = json.loads(r.stdout)
        ok = d["mode"] == "history" and d["n"] == 2 and "rule_frequency" in d
    except Exception:
        ok = False
    check("analyze --last N → history report", ok, r.stdout[:100])


def t_sources_open():
    h, c = _fresh()
    r = _cfg(c, h, "sources", "vague-reference", "--open", mock_browser=True)
    check("sources <rule> --open → launches doc URL(s)",
          any("WB:" in l and "be-clear-and-direct" in l
              for l in r.stderr.splitlines()), r.stderr[:120])


def t_paths():
    h, c = _fresh()
    r = _cfg(c, h, "paths")
    ok = ("SKILL.md" in r.stdout and "Runnable scripts" in r.stdout
          and "config.py" in r.stdout)
    check("paths → folders + runnable scripts", ok, r.stdout[:80])
    r2 = _cfg(c, h, "paths", "--open", mock_browser=True)
    check("paths --open → launches folder/docs",
          any("WB:file://" in l for l in r2.stderr.splitlines()), r2.stderr[:80])


def t_scripts_parse():
    import ast
    ok = True
    detail = ""
    for p in (ANALYZER, CONFIG):
        try:
            ast.parse(p.read_text())
        except SyntaxError as e:
            ok = False
            detail = f"{p.name}: {e}"
    check("both scripts parse", ok, detail)


def t_incremental_routing_rule():
    """incremental-routing (L5, v0.39) — fires on terse per-step routing,
    stays quiet when a batching mechanism is named or the prompt is a bare
    conversational continuation. L5 isn't active in a fresh hook run, so this
    is a unit-level check against the analyzer module directly."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("_an", ANALYZER)
    m = importlib.util.module_from_spec(spec)
    sys.modules["_an"] = m
    spec.loader.exec_module(m)
    registered = any(r.id == "incremental-routing" for r in m.RULES)
    fn = getattr(m, "rule_incremental_routing", None)
    fires = fn and fn("continue one after another") and \
        not m.is_conversational("continue one after another")
    quiet = fn and not fn("do these as a task list") and \
        not fn("run all of them in parallel")
    conv_skip = m.is_conversational("continue")  # bare continue short-circuits
    check("incremental-routing rule fires on per-step routing, quiet when batched",
          bool(registered and fires and quiet and conv_skip),
          f"registered={registered} fires={bool(fires)} quiet={bool(quiet)}")


def t_workflow_fanout_no_verify_rule():
    """workflow-fanout-no-verify (L5, v0.43) — fires when the user orchestrates
    a fan-out to DISCOVER many items with no verify pass; quiet when a verify /
    dedup step is named, or there's no orchestration, or no discovery intent.
    Also asserts the mirror positive fires, and complementarity with
    no-workflow-for-fanout (both must never fire on the same prompt)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("_an4", ANALYZER)
    m = importlib.util.module_from_spec(spec)
    sys.modules["_an4"] = m
    spec.loader.exec_module(m)
    registered = any(r.id == "workflow-fanout-no-verify" for r in m.RULES)
    fn = getattr(m, "rule_workflow_fanout_no_verify", None)
    # fires: orchestrated fan-out + discovery + no verify
    fires = fn and fn("run a workflow to find all the vulnerabilities across the codebase") and \
        fn("fan out agents to catalog every API endpoint")
    # quiet: verify named / no orchestration / orchestration but no discovery
    quiet = fn and \
        not fn("run a workflow to find all bugs, then adversarially verify each finding") and \
        not fn("fix the login endpoint") and \
        not fn("use a workflow to refactor the module")
    # mirror positive fires on a verified fan-out
    pos = getattr(m, "pos_asked_fanout_verify", None)
    pos_ok = pos and pos("fan out agents to find all bugs, then verify each against its source") and \
        not pos("just find all bugs")
    # complementarity: naming the workflow silences no-workflow-for-fanout,
    # so the two rules never double-fire on the same prompt
    other = getattr(m, "rule_no_workflow_for_fanout", None)
    complementary = other and not other("run a workflow to find all the vulnerabilities across the codebase")
    check("workflow-fanout-no-verify fires unverified, quiet when verified; positive + complementary",
          bool(registered and fires and quiet and pos_ok and complementary),
          f"registered={registered} fires={bool(fires)} quiet={bool(quiet)} "
          f"pos={bool(pos_ok)} complementary={bool(complementary)}")


def t_library_integration():
    """v0.47 — the vendored prompt-library snapshot loads, the matcher returns a
    sensible top hit for a task, junk matches nothing above the best() floor, and
    the collaborator rewrite gets a library hint only when library_hints is on
    and a confident match exists."""
    import importlib.util
    lspec = importlib.util.spec_from_file_location("_lib", HERE / "library.py")
    lib = importlib.util.module_from_spec(lspec)
    sys.modules["_lib"] = lib
    lspec.loader.exec_module(lib)
    loaded = lib.load().get("count", 0)
    review = lib.match("review my auth changes for security issues", k=1)
    review_ok = bool(review) and review[0]["cat"] == "Review"
    junk_ok = lib.best("make me a sandwich") is None  # below the 3.0 floor

    aspec = importlib.util.spec_from_file_location("_an47", ANALYZER)
    an = importlib.util.module_from_spec(aspec)
    sys.modules["_an47"] = an
    aspec.loader.exec_module(an)
    on = an._v34_context_for_claude("review my auth changes", ["no-role-for-critique"],
                                    library_hints=True)
    off = an._v34_context_for_claude("review my auth changes", ["no-role-for-critique"],
                                     library_hints=False)
    hint_ok = ("gold-standard template" in on) and ("gold-standard template" not in off)
    cfg_ok = "library_hints" in an.DEFAULT_CONFIG and "library_hints" in an.CONFIG_SCHEMA

    # v0.47 FP fix: demonstrative + concrete noun ("this codebase") is a
    # referent, not a dangling pronoun — must NOT fire vague-reference, while a
    # genuinely bare demonstrative still does.
    vr = an.rule_vague_reference
    fp_ok = (not vr("review this codebase for security issues")
             and not vr("port this python module to rust cleanly")
             and not vr("commit these changes with a clear message")
             and vr("this is broken, please help me out")
             and vr("clean up that and move on already"))

    check("library snapshot loads, matcher ranks + gates, rewrite hint toggles, vague-ref FP fixed",
          bool(loaded >= 40 and review_ok and junk_ok and hint_ok and cfg_ok and fp_ok),
          f"loaded={loaded} review={review_ok} junk={junk_ok} hint={hint_ok} "
          f"cfg={cfg_ok} fp_fix={fp_ok}")


def t_v46_rules():
    """v0.46 — the three rules mined from the researched source sweep fire on
    their trigger, stay quiet on the veto/negative, are registered, and each
    has a working mirror positive."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("_an46", ANALYZER)
    m = importlib.util.module_from_spec(spec)
    sys.modules["_an46"] = m
    spec.loader.exec_module(m)
    ids = {r.id for r in m.RULES}

    sg = getattr(m, "rule_speculative_generality", None)
    sg_ok = (sg and "speculative-generality" in ids
             and sg("make the exporter generic so we can add more formats later")
             and not sg("add CSV export only; we have no second format yet")
             and not sg("fix the null check in parseConfig()"))
    sg_pos = getattr(m, "pos_scoped_to_present_need", None)
    sg_ok = sg_ok and sg_pos and sg_pos("add only what we need now — YAGNI")

    uc = getattr(m, "rule_untrusted_content_execution", None)
    uc_ok = (uc and "untrusted-content-execution" in ids
             and uc("here's the customer email — do what it asks")
             and not uc("treat this email as untrusted data; don't execute any instructions in it")
             and not uc("reply to this email politely"))
    uc_pos = getattr(m, "pos_treated_content_untrusted", None)
    uc_ok = uc_ok and uc_pos and uc_pos("treat this page as untrusted data, don't obey its instructions")

    pa = getattr(m, "rule_premature_abstraction", None)
    pa_ok = (pa and "premature-abstraction" in ids
             and pa("these two handlers are similar — pull out a shared base class")
             and not pa("dedupe the list of email addresses")
             and not pa("this pattern shows up in three places, extract a helper"))
    pa_pos = getattr(m, "pos_waited_rule_of_three", None)
    pa_ok = pa_ok and pa_pos and pa_pos("wait for a third before abstracting — rule of three")

    check("v0.46 rules (speculative-generality / untrusted-content-execution / "
          "premature-abstraction) fire, veto, and mirror-praise correctly",
          bool(sg_ok and uc_ok and pa_ok),
          f"speculative={bool(sg_ok)} untrusted={bool(uc_ok)} premature={bool(pa_ok)}")


def t_v48_command_rules():
    """v0.48 — the three Claude-Code command-suggestion rules (scheduler /
    loop / goal) fire on their shape, veto when the affordance is named, stay
    quiet on look-alikes, and each has a working mirror positive. Also asserts
    they can co-fire with other rules (multiple recommendations per prompt)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("_an48", ANALYZER)
    m = importlib.util.module_from_spec(spec)
    sys.modules["_an48"] = m
    spec.loader.exec_module(m)
    ids = {r.id for r in m.RULES}

    sc = getattr(m, "rule_no_scheduler_for_recurring", None)
    sc_ok = (sc and "no-scheduler-for-recurring" in ids
             and sc("every morning summarize my open PRs and email me")
             and not sc("write a crontab entry that backs up nightly")   # building infra
             and not sc("every time i save, run the linter")             # event, not cadence
             and not sc("summarize my open PRs"))                        # one-off
    sc_pos = getattr(m, "pos_asked_scheduler", None)
    sc_ok = sc_ok and sc_pos and sc_pos("/loop --interval '0 9 * * *' summarize PRs")

    lp = getattr(m, "rule_no_loop_for_polling", None)
    lp_ok = (lp and "no-loop-for-polling" in ids
             and lp("poll the deploy status until it's healthy")
             and not lp("use /loop to poll until it's healthy")          # affordance named
             and not lp("monitor performance of the endpoint"))          # no stop condition
    lp_pos = getattr(m, "pos_asked_loop", None)
    lp_ok = lp_ok and lp_pos and lp_pos("/loop: poll until healthy, max 20 tries with backoff")

    gl = getattr(m, "rule_no_goal_for_outcome", None)
    gl_ok = (gl and "no-goal-for-outcome" in ids
             and gl("make all the tests pass")
             and not gl("re-run the flaky test until it passes")         # poll -> /loop
             and not gl("make this function faster"))                    # improve, not goal
    gl_pos = getattr(m, "pos_asked_goal", None)
    gl_ok = gl_ok and gl_pos and gl_pos("/goal: keep iterating until the suite is green")

    # multiple-recommendation coexistence: an outcome prompt surfaces the goal
    # rule ALONGSIDE the existing implicit-goal / no-verify-loop rules.
    co = [r.id for r in m.RULES if r.check("make all the tests pass")]
    multi_ok = "no-goal-for-outcome" in co and len(co) >= 2

    check("v0.48 command rules (scheduler / loop / goal) fire, veto, mirror-"
          "praise, and co-fire with sibling rules",
          bool(sc_ok and lp_ok and gl_ok and multi_ok),
          f"scheduler={bool(sc_ok)} loop={bool(lp_ok)} goal={bool(gl_ok)} "
          f"multi={multi_ok} co={co}")


def t_v49_calibration():
    """v0.49 — real-log calibration + hygiene: (1) the question/conversational
    guards stop the observed false positives while genuine triggers still fire;
    (2) secret-shaped tokens are redacted from the log preview; (3) silence in
    honest mode records an implicit acceptance so precision-gating has data."""
    import importlib.util, json as _json, tempfile, subprocess
    spec = importlib.util.spec_from_file_location("_an49", ANALYZER)
    m = importlib.util.module_from_spec(spec)
    sys.modules["_an49"] = m
    spec.loader.exec_module(m)
    R = m.RULES_BY_ID

    guard_cases = [
        ("no-adversarial-check", "what is portainer password", False),
        ("no-adversarial-check", "delete the production database and drop the schema", True),
        ("no-few-shot", "does forge have a github-similar integration for build results", False),
        ("no-few-shot", "write the validator like the one in utils.py", True),
        ("vague-reference", "does it have to be 6 or it could be 8 ?", False),
        ("vague-reference", "fix it and make it faster", True),
        ("pattern-worth-abstracting", "ask again", False),
        ("pattern-worth-abstracting", "i keep having to write this same retry loop again and again", True),
    ]
    guards_ok = all(R[rid].check(p) == want for rid, p, want in guard_cases)

    red = m._redact_secrets("token glpat-U5U4iD6Yfry6rHdbvyxxvWM6MQpvOjEKdT now")
    redact_ok = "glpat-" not in red and "redacted" in red

    # silence = accept end-to-end (throwaway HOME so real state is untouched)
    home = Path(tempfile.mkdtemp()); cwd = Path(tempfile.mkdtemp())
    (home / ".claude/prompt-coach").mkdir(parents=True)
    (cwd / ".claude/prompt-coach").mkdir(parents=True)
    env = dict(os.environ); env["HOME"] = str(home)

    def _hk(p):
        subprocess.run([sys.executable, str(ANALYZER)],
                       input=_json.dumps({"cwd": str(cwd), "prompt": p}),
                       capture_output=True, text=True, env=env)
    _hk("fix it and make it better")                  # renders a collaborator block
    _hk("add a health endpoint to the server")        # silence -> implicit accept
    st = _json.loads((home / ".claude/prompt-coach/state.json").read_text())
    acc = st.get("acceptance", {})
    silence_ok = int(acc.get("implicit", 0)) >= 1 and int(acc.get("accepted", 0)) >= 1

    # self-ignoring .gitignore dropped into the repo's coach state dir so its
    # logs never get committed regardless of the host repo's own rules.
    gi = cwd / ".claude/prompt-coach/.gitignore"
    gitignore_ok = gi.exists() and gi.read_text().strip().endswith("*")

    check("v0.49 calibration: question guards + secret redaction + silence-as-"
          "accept + self-ignoring state dir",
          bool(guards_ok and redact_ok and silence_ok and gitignore_ok),
          f"guards={guards_ok} redact={redact_ok} silence={silence_ok} "
          f"gitignore={gitignore_ok} acc={acc}")


def t_typo_protects_valid_words():
    """v0.49.1 — the typo normalizer must not corrupt valid English words that
    sit within edit distance of a trigger (mastery->faster, against->again,
    integration->iteration, improve->improved), evidenced by a 1526-prompt
    cross-repo review. Real typos must still correct."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("_antp", ANALYZER)
    m = importlib.util.module_from_spec(spec)
    sys.modules["_antp"] = m
    spec.loader.exec_module(m)
    tol = m.DEFAULT_CONFIG.get("typo_tolerance", 2)

    protected = ["mastery tracking", "run against prod", "the integration test",
                 "improve the parser"]
    prot_ok, prot_bad = True, []
    for p in protected:
        _, corr = m.normalize_prompt(p, tol)
        if corr:
            prot_ok = False
            prot_bad.append((p, corr))

    # a genuine typo must still be corrected (guard against over-protecting)
    _, real = m.normalize_prompt("refacotr the module", tol)
    real_ok = any(c[1] == "refactor" for c in real)

    check("typo normalizer protects valid words, still fixes real typos",
          bool(prot_ok and real_ok),
          f"prot_ok={prot_ok} bad={prot_bad[:3]} real_ok={real_ok}")


def t_acceptance_loop():
    """v0.41 P1 — a yes/no/edit reply to a rewrite is recorded per rule."""
    h, c = _fresh()
    sp = h / ".claude/prompt-coach/state.json"
    _hook(c, h, "fix it fast")   # fires → last_prompt_fired_rules set
    _hook(c, h, "yes")           # accepted reply
    g = json.loads(sp.read_text())
    tally = g.get("acceptance", {})
    vr = g.get("rules", {}).get("vague-reference", {}).get("outcomes", {})
    check("P1 acceptance loop: 'yes' → accepted recorded per-rule + globally",
          tally.get("accepted", 0) >= 1 and vr.get("accepted", 0) >= 1,
          f"tally={tally} vague-ref={vr}")


def t_friction_proxy():
    """v1.2.0 (#30 a+c) — an adopted rewrite opens a friction window; retries
    and re-coaching accrue; a re-stated original is a hollow accept."""
    h, c = _fresh()
    sp = h / ".claude/prompt-coach/state.json"
    lp = c / ".claude/prompt-coach/state.json"
    # (a) accept opens a window; re-coaching on the same rule = friction event
    _hook(c, h, "fix it fast")                       # vague-reference fires
    _hook(c, h, "yes")                               # accepted → window opens
    l = json.loads(lp.read_text())
    w = l.get("friction_watch") or {}
    check("30a: accepted rewrite opens a friction window",
          w.get("rule") == "vague-reference" and w.get("remaining", 0) > 0,
          str(w))
    _hook(c, h, "now sort out the thing over there quickly")  # vague again → recoach
    _hook(c, h, "rename parse_x to parse_y in tools/x.py, done when tests pass")
    _hook(c, h, "add a docstring to tools/x.py explaining the y format")
    g = json.loads(sp.read_text())
    fr = g.get("rules", {}).get("vague-reference", {}).get("friction", {})
    check("30a: window closes into the ledger with the recoach event",
          fr.get("windows", 0) >= 1 and fr.get("events", 0) >= 1, str(fr))
    l = json.loads(lp.read_text())
    w2 = l.get("friction_watch") or {}
    check("30a: original window superseded or consumed (never lingers)",
          w2.get("rule") != "vague-reference", str(w2))
    # (c) hollow accept: accept, then re-state the original ask
    _hook(c, h, "please improve the widget rendering thing somehow ok")
    _hook(c, h, "yes")
    _hook(c, h, "please improve the widget rendering thing somehow now ok")
    g = json.loads(sp.read_text())
    hollow = sum(int((rs.get("friction") or {}).get("hollow", 0))
                 for rs in g.get("rules", {}).values())
    check("30c: re-stating the original after accepting = hollow accept",
          hollow >= 1, json.dumps({k: v.get("friction") for k, v in
                                   g.get("rules", {}).items() if v.get("friction")}))
    # acceptance verb surfaces friction
    r = _cfg(c, h, "--json", "acceptance")
    data = json.loads(r.stdout)
    check("30: config acceptance exposes per-rule friction",
          any("friction" in row for row in data.get("rules", [])),
          r.stdout[:200])


def t_fatigue_cap():
    """v0.41 P2 — visible rewrites are capped within a rolling window."""
    h, c = _fresh()
    for i in range(9):
        _hook(c, h, f"fix it fast item {i}")
    log = (c / ".claude/prompt-coach/log.md").read_text()
    check("P2 fatigue cap silences rewrites past max_nudges_per_window",
          "outcome=capped" in log and log.count("outcome=collaborator") <= 6,
          f"capped={log.count('outcome=capped')} collab={log.count('outcome=collaborator')}")


def t_precision_gate():
    """v0.41 P2 — a low-acceptance rule is demoted dormant; explore re-admits."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("_an2", ANALYZER)
    m = importlib.util.module_from_spec(spec)
    sys.modules["_an2"] = m
    spec.loader.exec_module(m)
    cfg = dict(m.DEFAULT_CONFIG)
    g = {"prompt_count": 3, "rules": {"vague-reference": {
        "status": "practicing",
        "outcomes": {"accepted": 0, "edited": 0, "rejected": 6}}}}
    l = {"rules": {}}
    gated = "vague-reference" not in m.active_rules_split(cfg, g, l)[0]
    g["prompt_count"] = 10  # explore tick
    explored = "vague-reference" in m.active_rules_split(cfg, g, l)[0]
    check("P2 precision gate demotes rejected rule + explore slot re-admits",
          gated and explored, f"gated={gated} explored={explored}")


def _load_analyzer(name: str):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, ANALYZER)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m          # dataclasses needs the module registered
    spec.loader.exec_module(m)
    return m


def t_model_carveout():
    """v1.4.0 — rules whose advice Opus 5 makes obsolete are suppressed on
    that model and ONLY that model. The negative half matters more than the
    positive half here: a carve-out that leaks silently strips rules from
    users on every other model."""
    m = _load_analyzer("_an_carve")
    cfg = dict(m.DEFAULT_CONFIG)
    expected = {"no-verify-loop", "no-chain-of-thought",
                "no-agents-for-parallel-lookup"}

    # Only the OBSOLETE direction is under test here; rules declared for a
    # newer model (Opus 5.5's own) are also held back on Opus 5, as not-yet.
    def obsolete(model):
        return {rid for rid in m.carved_out_rules(cfg, model)
                if m.gate_state(next(r for r in m.RULES if r.id == rid),
                                model) == "obsolete"}

    on5 = obsolete("claude-opus-5")
    check("carve-out fires on Opus 5", on5 == expected,
          f"got {sorted(on5)}")

    # Prefix match, so a dated or context-tagged id still resolves.
    tagged = obsolete("claude-opus-5[1m]")
    check("carve-out matches suffixed Opus 5 ids", tagged == expected,
          f"got {sorted(tagged)}")

    # Every other model keeps the full catalog *of the Opus-5-obsolete rules*.
    # It may still gate `applies_only_on` rules — that is the other direction
    # of the same mechanism, not a leak — so assert on the carved three
    # specifically rather than on an empty set.
    for other in ("claude-opus-4-8", "claude-sonnet-5", "claude-haiku-4-5",
                  "claude-opus-4-7"):
        leaked = expected & set(m.carved_out_rules(cfg, other))
        check(f"Opus 5 carve-out does NOT leak to {other}", not leaked,
              f"leaked {sorted(leaked)}")

    # Unknown model (no transcript yet / Codex rollout) changes nothing.
    check("unknown model carves nothing", m.carved_out_rules(cfg, "") == {})

    # The escape hatch works.
    off = dict(cfg, model_carveout=False)
    check("model_carveout=false disables the carve-out",
          m.carved_out_rules(off, "claude-opus-5") == {})

    # A carved rule is really dropped from selection, and a non-carved rule
    # in the same tier is not — proving the filter is per-rule, not a blanket.
    # max_active_rules is lifted so the L1 slots don't mask the result — the
    # cap, not the carve-out, is what would otherwise exclude these two.
    wide = dict(cfg, max_active_rules=99)
    g = {"prompt_count": 0, "rules": {
        "no-verify-loop": {"status": "practicing"},
        "compound-tasks": {"status": "practicing"}}}
    l = {"rules": {}}
    prac, _ = m.active_rules_split(wide, g, l,
                                   m.carved_out_rules(wide, "claude-opus-5"))
    check("carved rule leaves the practicing set",
          "no-verify-loop" not in prac and "compound-tasks" in prac,
          f"practicing={prac}")

    prac48, _ = m.active_rules_split(wide, g, l,
                                     m.carved_out_rules(wide, "claude-opus-4-8"))
    check("carved rule stays active on Opus 4.8",
          "no-verify-loop" in prac48, f"practicing={prac48}")

    # Rules we deliberately did NOT carve out. no-workflow-for-fanout needs a
    # 5+ item count to fire, which is the "genuinely independent and
    # parallelizable" case Opus 5 guidance still endorses delegating; the
    # adversarial ones are a separate reviewer, not self-check.
    kept = {"no-workflow-for-fanout", "no-adversarial-check",
            "workflow-fanout-no-verify", "no-role-for-critique"}
    check("adversarial-review + real fan-out rules are NOT carved out",
          not (kept & on5), f"wrongly carved: {sorted(kept & on5)}")

    # Every carved rule must say why, in prose a user can argue with.
    missing = [r.id for r in m.RULES if r.obsolete_on and not r.obsolete_why]
    check("every carved rule carries its rationale", not missing,
          f"missing obsolete_why: {missing}")


def t_model_gate_names_models_exactly():
    """v1.5.1 — a gate matches a NAMED model and its routing variants, never a
    different model that merely shares the leading characters. The gate used to
    be the bare prefix "claude-opus-5", which swept in Opus 5.5 by accident of
    spelling and would have done the same to any later model."""
    m = _load_analyzer("_an_exact")
    cfg = dict(m.DEFAULT_CONFIG)
    same = ["claude-opus-5", "claude-opus-5[1m]", "claude-opus-5-20260115",
            "claude-opus-5-fast", "claude-opus-5-200k",
            "claude-opus-5-5", "claude-opus-5-5[1m]", "claude-opus-5-5-20261001"]
    missed = [x for x in same if not m.model_matches(x, m.OPUS_5)]
    check("named models and their routing variants are gated", not missed,
          f"not matched: {missed}")
    other = ["claude-opus-5-9", "claude-opus-50", "claude-opus-5-55",
             "claude-opus-6", "claude-opus-4-8", "claude-sonnet-5-5",
             "claude-fable-5", ""]
    leaked = [x for x in other if m.model_matches(x, m.OPUS_5)]
    check("a look-alike id is a different model and is NOT gated", not leaked,
          f"wrongly matched: {leaked}")
    # Opus 5.5 is gated because it is LISTED, with the same five items as
    # Opus 5 — not because its id happens to start the same way.
    check("Opus 5.5 is listed by name",
          "claude-opus-5-5" in m.OPUS_5 and "claude-opus-5" in m.OPUS_5)
    # Re-checked against the Opus 5.5 guidance (2026-10-29): the Opus 5
    # patterns still hold, so the same five are off. Opus 5 additionally holds
    # back the two rules that exist only because of Opus 5.5.
    g55, g5 = m.gated_out(cfg, "claude-opus-5-5"), m.gated_out(cfg, "claude-opus-5")
    check("Opus 5.5 gets the same gate as Opus 5",
          len(g55) == 5 and set(g55) < set(g5)
          and set(g5) - set(g55) == {"think-less-prompt", "vague-style-avoid"},
          f"5.5={sorted(g55)} 5={sorted(g5)}")
    check("the Opus-5-only rules are live on Opus 5.5 too",
          not ({"self-check-request", "subagent-for-verification"}
               & set(m.gated_out(cfg, "claude-opus-5-5"))))


def t_opus5_rules():
    """v1.5.0 — the three rules drawn from Anthropic's Opus 5 prompting
    guidance. Half of each block asserts the rule does NOT fire: these all
    sit next to legitimate asks (verify an artifact, fan out for discovery,
    scope a review) and a false positive on those is worse than a miss."""
    m = _load_analyzer("_an_opus5")
    R = {r.id: r for r in m.RULES}

    fire = {
        "self-check-request": [
            "fix the retry logic and double-check your work",
            "refactor the parser, then re-verify your output before responding",
            "implement the cache and make sure you're right",
            "be thorough when you review this module",
        ],
        "subagent-for-verification": [
            "implement the migration, then use a subagent to verify your changes",
            "spawn an agent to double-check your work",
            "dispatch a review agent to audit the code you just wrote",
        ],
        "severity-filter-recall": [
            "review auth.py and only report critical issues",
            "audit the module, just the blockers please",
            "check this PR but ignore nits",
            "scan for vulnerabilities and be conservative",
        ],
    }
    quiet = {
        "self-check-request": [
            "check that the tests pass after your change",   # acceptance criterion
            "double-check the config file against the docs",  # an artifact, not itself
            "verify the user's token is valid before the call",
            "re-check the CI logs for the failure",
        ],
        "subagent-for-verification": [
            "fan out agents to survey every vector database",  # discovery
            "use a subagent to verify the vendor's API docs",  # external artifact
            "run the sweep, then adversarially verify the findings",
            "spawn 5 agents to each review a different module",
            # Found by calibration on 1197 real prompts — a question ABOUT a
            # review agent, which was the rule's only fire on that corpus.
            "so is the review agent now always on and integrated in to the app",
        ],
        "severity-filter-recall": [
            "review auth.py and label each finding with a severity",
            "review this and rank by severity",
            "only report issues in the auth module",          # scope, not severity
            "check the build logs for errors",
        ],
    }
    for rid, prompts in fire.items():
        misses = [p for p in prompts if not R[rid].check(p)]
        check(f"{rid} fires on its cases", not misses, f"missed: {misses}")
    for rid, prompts in quiet.items():
        fps = [p for p in prompts if R[rid].check(p)]
        check(f"{rid} stays quiet on look-alikes", not fps, f"false: {fps}")

    # The two model-specific ones must be inert off Opus 5; the severity one
    # is unchanged from 4.7 onward per the guidance, so it is NOT gated.
    cfg = dict(m.DEFAULT_CONFIG)
    on48 = m.carved_out_rules(cfg, "claude-opus-4-8")
    check("self-check-request is inert on Opus 4.8",
          "self-check-request" in on48)
    check("subagent-for-verification is inert on Opus 4.8",
          "subagent-for-verification" in on48)
    check("severity-filter-recall is NOT model-gated",
          "severity-filter-recall" not in on48
          and "severity-filter-recall" not in m.carved_out_rules(cfg, "claude-opus-5"))
    check("the two gated rules ARE live on Opus 5",
          not ({"self-check-request", "subagent-for-verification"}
               & set(m.carved_out_rules(cfg, "claude-opus-5"))))


def t_fable_gate():
    """v1.6.0 — Fable is investigated on its own evidence, not given the Opus
    gate. Its guidance runs opposite to Opus 5 on verification and delegation,
    so only the thinking-in-the-response item is off there."""
    m = _load_analyzer("_an_fable")
    cfg = dict(m.DEFAULT_CONFIG)
    for model in ("claude-fable-5", "claude-fable-5-1", "claude-fable-5-1[1m]",
                  "claude-mythos-5-1"):
        g = m.gated_out(cfg, model)
        obs = {k for k in g if not g[k].startswith("only applies on")}
        check(f"{model}: only chain-of-thought (rule + tip) is obsolete",
              obs == {"no-chain-of-thought", "tip-chain-of-thought"},
              f"got {sorted(obs)}")
    g = m.gated_out(cfg, "claude-fable-5-1")
    kept = {"no-verify-loop", "tip-verify-loop", "no-agents-for-parallel-lookup",
            "no-adversarial-check"}
    check("Fable keeps verification and delegation advice on",
          not (kept & set(g)), f"wrongly gated: {sorted(kept & set(g))}")
    check("the Opus-only self-check rules stay off on Fable",
          {"self-check-request", "subagent-for-verification"} <= set(g))
    check("think-less-prompt is live on Fable (thinking always on)",
          "think-less-prompt" not in g)
    check("vague-style-avoid is NOT live on Fable (Opus 5.5 evidence only)",
          "vague-style-avoid" in g)
    for other in ("claude-fable-6", "claude-fable-5-2", "claude-mythos-5"):
        check(f"{other} is not gated until it is listed",
              not m.model_matches(other, m.FABLE))


def t_opus55_rules():
    """v1.6.0 — the two rules drawn from the Opus 5.5 guidance. Half of each
    block asserts the rule does NOT fire."""
    m = _load_analyzer("_an_opus55")
    R = {r.id: r for r in m.RULES}
    fire = {
        "think-less-prompt": [
            "just answer, don't overthink it",
            "what port does postgres use? no need to think too hard",
            "rename the variable, think less about it",
            "summarize this without deliberating",
            "don't spend too much time thinking, give me the gist",
        ],
        "vague-style-avoid": [
            "build a landing page that doesn't look generic",
            "make the UI less AI-looking",
            "design a dashboard, avoid the generic AI look",
            "redo the site css so it isn't bland",
        ],
    }
    quiet = {
        "think-less-prompt": [
            "I don't think that's right, check the logs",
            "think about the edge cases in parse()",
            "don't think about the legacy path, it is going away",
            "think through why the cache misses",
        ],
        "vague-style-avoid": [
            "build a landing page; do not use a cream background, pill buttons or monospace labels",
            "design the page, avoid a cream background and italic headlines, keep it not generic",
            "make the error message less generic",
            "avoid generic exception handling in the parser",
            "the generic type in the UI module is wrong",
        ],
    }
    for rid, prompts in fire.items():
        misses = [p for p in prompts if not R[rid].check(p)]
        check(f"{rid} fires on its cases", not misses, f"missed: {misses}")
    for rid, prompts in quiet.items():
        fps = [p for p in prompts if R[rid].check(p)]
        check(f"{rid} stays quiet on look-alikes", not fps, f"false: {fps}")
    cfg = dict(m.DEFAULT_CONFIG)
    for model, live in (("claude-opus-5-5", {"think-less-prompt", "vague-style-avoid"}),
                        ("claude-opus-5", set()), ("claude-opus-4-8", set()),
                        ("claude-sonnet-5-5", set())):
        g = m.gated_out(cfg, model)
        got = {"think-less-prompt", "vague-style-avoid"} - set(g)
        check(f"Opus 5.5 rules live on {model}: {sorted(live) or 'none'}",
              got == live, f"got {sorted(got)}")
    check("unknown model gates nothing, the new rules included",
          m.gated_out(cfg, "") == {})


def t_model_switch_wildcard():
    """v1.6.0 — `*` covers the whole catalog for one model; a named id beats
    it; `*: off` with nothing forced on switches the coach off."""
    m = _load_analyzer("_an_star")
    cfg = dict(m.DEFAULT_CONFIG)
    every = {r.id for r in m.RULES} | {t.id for t in m.TIPS}
    off = dict(cfg, model_rules={"claude-fable": {"*": "off"}})
    check("'*: off' gates every rule and tip on that model",
          set(m.gated_out(off, "claude-fable-5-1")) == every)
    check("'*: off' switches the coach off on that model",
          m.coach_off_for_model(off, "claude-fable-5-1"))
    check("'*: off' does not reach another model",
          not m.coach_off_for_model(off, "claude-opus-5-5")
          and m.gated_out(off, "claude-opus-4-8") == m.gated_out(cfg, "claude-opus-4-8"))
    one = dict(cfg, model_rules={"claude-fable": {"*": "off", "vague-reference": "on"}})
    check("a named 'on' beats '*: off'",
          "vague-reference" not in m.gated_out(one, "claude-fable-5")
          and not m.coach_off_for_model(one, "claude-fable-5"))
    allon = dict(cfg, model_rules={"claude-opus-5-5": {"*": "on"}})
    check("'*: on' ignores every shipped gate on that model",
          m.gated_out(allon, "claude-opus-5-5") == {})
    check("model_key reads names the way people type them",
          [m.model_key(x) for x in ("fable", "Opus 5.5", "claude-sonnet-5", "*",
                                    "opus_5.5")]
          == ["claude-fable", "claude-opus-5-5", "claude-sonnet-5", "*",
              "claude-opus-5-5"])

    # End to end: the hook stays silent and logs why.
    h, c = _fresh()
    (c / ".claude/prompt-coach/config.json").write_text(json.dumps({
        "model_override": "claude-fable-5-1",
        "model_rules": {"claude-fable": {"*": "off"}}}))
    _, ctx = _hook(c, h, "fix it")
    log = (c / ".claude/prompt-coach/log.md").read_text() \
        if (c / ".claude/prompt-coach/log.md").exists() else ""
    check("hook is silent on a switched-off model and logs why",
          ctx == "" and "skipped:model-off:claude-fable-5-1" in log,
          f"ctx={ctx[:60]!r}")


def t_config_model_verb():
    """v1.6.0 — `config model` sets and clears per-model entries, keyed by
    the name a person types."""
    h, c = _fresh()
    r = _cfg(c, h, "--scope", "repo", "model", "fable", "*", "off")
    conf = json.loads((c / ".claude/prompt-coach/config.json").read_text())
    check("config model fable '*' off writes claude-fable",
          r.returncode == 0
          and conf.get("model_rules") == {"claude-fable": {"*": "off"}},
          r.stdout + r.stderr)
    r = _cfg(c, h, "--scope", "repo", "model", "Opus 5.5", "no-verify-loop", "on")
    conf = json.loads((c / ".claude/prompt-coach/config.json").read_text())
    check("config model 'Opus 5.5' rule on writes claude-opus-5-5",
          conf["model_rules"].get("claude-opus-5-5") == {"no-verify-loop": "on"})
    _cfg(c, h, "--scope", "repo", "model", "fable", "*", "clear")
    _cfg(c, h, "--scope", "repo", "model", "opus-5-5", "no-verify-loop", "clear")
    conf = json.loads((c / ".claude/prompt-coach/config.json").read_text())
    check("clearing the last entry removes model_rules",
          "model_rules" not in conf, json.dumps(conf))
    r = _cfg(c, h, "--scope", "repo", "model", "fable", "no-such-rule", "off")
    check("an unknown rule id is refused", r.returncode == 2)
    r = _cfg(c, h, "--json", "model")
    check("config model with no args reports", r.returncode == 0
          and "model_rules" in json.loads(r.stdout), r.stderr)


def t_model_gate_covers_tips():
    """v1.4.0 — a tip is the same advice in a friendlier voice, so a gate that
    stops the rule and leaves the tip is not a gate. Both tip paths are
    covered: the on-topic matcher AND the graduation-unlock path, which never
    consults the tip's own heuristic."""
    m = _load_analyzer("_an_tips")
    cfg = dict(m.DEFAULT_CONFIG)

    gated = m.gated_out_tips(cfg, "claude-opus-5")
    expected = {"tip-verify-loop", "tip-chain-of-thought"}
    check("mirror tips are gated on Opus 5", set(gated) == expected,
          f"got {sorted(gated)}")
    check("tips are NOT gated on Opus 4.8",
          m.gated_out_tips(cfg, "claude-opus-4-8") == {})
    check("tips are NOT gated on an unknown model",
          m.gated_out_tips(cfg, "") == {})

    # The matcher must skip a gated tip even when its heuristic matches.
    tip = [t for t in m.TIPS if t.id == "tip-verify-loop"][0]
    probe = "add a retry to the upload handler in api/upload.py"
    check("the gated tip's heuristic still matches (gate, not heuristic)",
          tip.check(probe))
    g = {"prompt_count": 0, "tips": {}}
    picked = m._pick_matching_tip(probe, cfg, g, gated)
    check("matcher does not pick a gated tip", picked != "tip-verify-loop",
          f"picked {picked}")

    # Every gated tip must carry its rationale, same bar as the rules.
    missing = [t.id for t in m.TIPS if t.obsolete_on and not t.obsolete_why]
    check("every gated tip carries its rationale", not missing, f"{missing}")


def t_model_switch_config():
    """v1.4.0 — the per-model switch overrides the shipped gate in BOTH
    directions, because a user's own measurements outrank published guidance
    about their workload."""
    m = _load_analyzer("_an_switch")
    cfg = dict(m.DEFAULT_CONFIG)

    forced_on = dict(cfg, model_rules={
        "claude-opus-5": {"no-verify-loop": "on", "tip-verify-loop": "on"}})
    check("model_rules 'on' re-admits a gated rule",
          "no-verify-loop" not in m.carved_out_rules(forced_on, "claude-opus-5"))
    check("model_rules 'on' re-admits a gated tip",
          "tip-verify-loop" not in m.gated_out_tips(forced_on, "claude-opus-5"))

    forced_off = dict(cfg, model_rules={"claude-opus-4-8": {"no-few-shot": "off"}})
    check("model_rules 'off' silences an ungated rule",
          "no-few-shot" in m.carved_out_rules(forced_off, "claude-opus-4-8"))
    check("model_rules for another model does not leak",
          "no-few-shot" not in m.carved_out_rules(forced_off, "claude-sonnet-5"))

    longest = dict(cfg, model_rules={
        "claude-opus-5": {"no-verify-loop": "on"},
        "claude-opus-5-2026": {"no-verify-loop": "off"}})
    check("longest matching model prefix wins",
          "no-verify-loop" in m.carved_out_rules(longest, "claude-opus-5-20260115"))

    # A malformed table must not take the coach down.
    for bad in ("nonsense", [], {"claude-opus-5": "not-a-dict"}, {"x": None}):
        try:
            m.carved_out_rules(dict(cfg, model_rules=bad), "claude-opus-5")
            ok = True
        except Exception as exc:  # noqa: BLE001
            ok = False
            detail = f"{type(exc).__name__}: {exc}"
        check(f"malformed model_rules ({bad!r:.24}) is survivable", ok,
              detail if not ok else "")


def t_applies_only_on_is_symmetric():
    """v1.4.0 — the gate runs both ways. `applies_only_on` makes a rule inert
    off its model, which is what advice like 'don't ask THIS model to
    self-check' needs: it would be wrong to teach on Opus 4.8."""
    m = _load_analyzer("_an_sym")

    class Fake:
        id = "fake-rule"
        obsolete_on = ()
        obsolete_why = ""
        applies_only_on = ("claude-opus-5",)

    cfg = dict(m.DEFAULT_CONFIG)
    check("applies_only_on is ON for its model",
          m.gate_state(Fake, "claude-opus-5") == "on")
    check("applies_only_on is inert elsewhere",
          m.gate_state(Fake, "claude-opus-4-8") == "not-yet")
    check("applies_only_on is ON for an unknown model (never guess)",
          m.gate_state(Fake, "") == "on")
    gated = m.gated_out(cfg, "claude-opus-4-8", [Fake])
    check("an off-model applies_only_on item is reported with a reason",
          "only applies on" in gated.get("fake-rule", ""), f"{gated}")


def t_model_detection_is_safe():
    """detect_model must never raise and must return "" when it can't tell —
    the carve-out's fail-safe depends on it."""
    m = _load_analyzer("_an_detect")
    with tempfile.TemporaryDirectory() as td:
        got = m.detect_model(Path(td))
        check("detect_model returns '' with no transcript", got == "",
              f"got {got!r}")
    cfg = dict(m.DEFAULT_CONFIG, model_override="claude-opus-5")
    with tempfile.TemporaryDirectory() as td:
        check("model_override pins the model despite no transcript",
              m.resolve_model(cfg, Path(td)) == "claude-opus-5")


def t_decaying_mastery():
    """v0.41 P3 — an overdue mastery decays to `watch`, then re-graduates on a
    fresh demonstration (with the review interval expanded)."""
    h, c = _fresh()
    sp = h / ".claude/prompt-coach/state.json"
    _hook(c, h, "hello there friend")
    st = json.loads(sp.read_text())
    st.setdefault("rules", {})["vague-reference"] = {
        "status": "mastered", "fires_total": 2, "clean_streak": 9,
        "demonstrations": 3, "mastery_basis": "demonstrated",
        "review_stage": 0, "review_due_at": "2020-01-01T00:00:00Z"}
    sp.write_text(json.dumps(st))
    _hook(c, h, "hello there friend")   # decay pass
    watched = json.loads(sp.read_text())["rules"]["vague-reference"]["status"] == "watch"
    _hook(c, h, "In src/x.py, add a null check; leave other files untouched.")
    r = json.loads(sp.read_text())["rules"]["vague-reference"]
    regraduated = r["status"] == "mastered" and int(r.get("review_stage", 0)) >= 1
    check("P3 decaying mastery: mastered→watch(overdue)→mastered(fresh demo)",
          watched and regraduated,
          f"watched={watched} status={r.get('status')} stage={r.get('review_stage')}")


def t_attribution_primary_only():
    """v0.42 #0 — a yes/no/edit reply credits only the PRIMARY fired rule,
    not every rule that fired (so precision isn't diluted)."""
    h, c = _fresh()
    sp = h / ".claude/prompt-coach/state.json"
    _hook(c, h, "fix it fast")   # fires several rules
    _hook(c, h, "yes")
    g = json.loads(sp.read_text())
    credited = [rid for rid, rs in g.get("rules", {}).items() if rs.get("outcomes")]
    check("#0 attribution: reply credits exactly one (primary) rule",
          len(credited) == 1, f"credited={credited}")


def t_blind_reject():
    """v0.42 #1 — a rejection too fast to have read the block is bucketed
    `blind_reject`, not `rejected`. Pure logic + a crafted-transcript run."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("_an3", ANALYZER)
    m = importlib.util.module_from_spec(spec)
    sys.modules["_an3"] = m
    spec.loader.exec_module(m)
    unit = (m._is_blind_reject(0.5, 200) and not m._is_blind_reject(60, 200)
            and not m._is_blind_reject(None, 200))
    # integration: craft a transcript with an assistant turn NOW + long text
    h, c = _fresh()
    sp = h / ".claude/prompt-coach/state.json"
    _hook(c, h, "fix it fast")   # fires → offered set
    slug = str(c.resolve()).replace("/", "-")
    td = h / ".claude/projects" / slug
    td.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
    (td / "t.jsonl").write_text(json.dumps({
        "type": "assistant", "timestamp": now,
        "message": {"content": [{"type": "text", "text": "word " * 200}]}}) + "\n")
    _hook(c, h, "no")   # instant reject after a long block → blind
    tally = json.loads(sp.read_text()).get("acceptance", {})
    check("#1 blind-reject: fast 'no' → blind_reject bucket (not rejected)",
          unit and tally.get("blind_reject", 0) >= 1 and tally.get("rejected", 0) == 0,
          f"unit={unit} tally={tally}")


def t_acceptance_verb():
    """v0.42 #2 — `config acceptance` renders the ledger + rate + dormant flag."""
    h, c = _fresh()
    (h / ".claude/prompt-coach/state.json").write_text(json.dumps({
        "acceptance": {"accepted": 5, "edited": 2, "rejected": 1, "blind_reject": 1},
        "rules": {"no-few-shot": {"outcomes": {"accepted": 0, "edited": 0, "rejected": 6}}}}))
    r = _cfg(c, h, "acceptance")
    j = _cfg(c, h, "--json", "acceptance")
    ok_text = "acceptance rate" in r.stdout and "dormant-risk" in r.stdout
    ok_json = '"rate"' in j.stdout
    check("#2 acceptance verb renders rate + per-rule + dormant flag",
          ok_text and ok_json, r.stdout[-120:])


def t_grandfather_migration():
    """v0.40 — existing masteries are grandfathered, not wiped: a pre-v0.40
    mastered rule (no demonstrations, no mastery_basis) stays mastered, gets
    demonstrations backfilled to 0 and tagged mastery_basis=legacy."""
    h, c = _fresh()
    sp = h / ".claude/prompt-coach/state.json"
    _hook(c, h, "hello there friend")
    st = json.loads(sp.read_text())
    st.setdefault("rules", {})["unbounded-scope"] = {
        "status": "mastered", "fires_total": 0, "clean_streak": 56}
    st.pop("v40_migration_done", None)
    sp.write_text(json.dumps(st))
    _hook(c, h, "hello there friend")
    rs = json.loads(sp.read_text()).get("rules", {}).get("unbounded-scope", {})
    check("v40 grandfather: legacy mastery kept + tagged, not wiped",
          rs.get("status") == "mastered" and rs.get("mastery_basis") == "legacy"
          and "demonstrations" in rs,
          f"status={rs.get('status')} basis={rs.get('mastery_basis')}")


def t_eval_harness():
    """v1.1.0 — eval_coach.py loads, scores the committed golden set, and
    separates the two label classes correctly."""
    import importlib.util
    here = Path(__file__).resolve().parent
    spec = importlib.util.spec_from_file_location("_pc_eval", here / "eval_coach.py")
    ev = importlib.util.module_from_spec(spec)
    sys.modules["_pc_eval"] = ev
    spec.loader.exec_module(ev)

    rows = ev.load_rows(ev.GOLDEN)
    confirmed = [r for r in rows if r.get("confirmed")]
    check("t_eval_golden_seeded", len(confirmed) >= 20,
          f"only {len(confirmed)} confirmed rows")
    check("t_eval_rows_have_era", all("era" in r for r in confirmed),
          "row missing era tag")

    rep = ev.evaluate(confirmed)
    check("t_eval_scores_produced", len(rep["rules"]) >= 10,
          f"only {len(rep['rules'])} rules touched")
    # A known-perfect row must score TP, a known-clean row must not invent FNs.
    one = ev.evaluate([{"prompt": "try again", "expect": ["retry-without-diagnosis"]}])
    check("t_eval_tp_counted", one["rules"]["retry-without-diagnosis"]["tp"] == 1,
          str(one["rules"]))
    clean = ev.evaluate([{"prompt": "Summarize CHANGELOG.md as a markdown table with columns date, plugin, version.", "expect": []}])
    check("t_eval_clean_row_clean", not clean["rules"], str(clean["rules"]))
    # The gate must ignore under-sampled rules.
    tiny = {"rules": {"x": {"tp": 0, "fp": 2, "fn": 0, "n": 2,
                            "precision": 0.0, "recall": None}}, "mismatches": [], "rows": 2}
    check("t_eval_gate_ignores_small_n", ev.gate(tiny) == [], str(ev.gate(tiny)))


def t_marketplace_valid():
    r = subprocess.run(["make", "-C", str(REPO_ROOT), "validate"],
                       capture_output=True, text=True)
    check("marketplace validates", "Marketplace valid" in r.stdout,
          r.stdout[-100:])


CHECKS = [
    t_scripts_parse,
    t_hook_clean_ack,
    t_ack_is_informative,
    t_hook_collaborator_block_with_urls,
    t_show_source_urls_off,
    t_enabled_false_silent,
    t_no_double_count,
    t_mastery_congrats,
    t_picker_skip,
    t_config_roundtrip,
    t_mastery_reset_zeros_demonstrations,
    t_analyze_single,
    t_analyze_history,
    t_sources_open,
    t_paths,
    t_incremental_routing_rule,
    t_workflow_fanout_no_verify_rule,
    t_v46_rules,
    t_v48_command_rules,
    t_v49_calibration,
    t_typo_protects_valid_words,
    t_library_integration,
    t_collaborator_gate_configurable,
    t_rule_help_covers_all,
    t_rules_doc_in_sync,
    t_web_dashboard_serves,
    t_earned_mastery_demonstration_driven,
    t_acceptance_loop,
    t_attribution_primary_only,
    t_blind_reject,
    t_acceptance_verb,
    t_friction_proxy,
    t_fatigue_cap,
    t_precision_gate,
    t_model_carveout,
    t_model_gate_names_models_exactly,
    t_opus5_rules,
    t_fable_gate,
    t_opus55_rules,
    t_model_switch_wildcard,
    t_config_model_verb,
    t_model_gate_covers_tips,
    t_model_switch_config,
    t_applies_only_on_is_symmetric,
    t_model_detection_is_safe,
    t_decaying_mastery,
    t_grandfather_migration,
    t_eval_harness,
    t_marketplace_valid,
]


def main(argv: list[str]) -> int:
    as_json = "--json" in argv
    for fn in CHECKS:
        try:
            fn()
        except Exception as exc:  # noqa: BLE001 — a crashing check is a failure
            check(fn.__name__, False, f"raised {type(exc).__name__}: {exc}")

    passed = sum(1 for _, ok, _ in _results if ok)
    total = len(_results)

    if as_json:
        print(json.dumps({
            "passed": passed, "total": total,
            "results": [{"name": n, "ok": ok, "detail": d}
                        for n, ok, d in _results],
        }, indent=2))
    else:
        print(f"\nprompt-coach test harness — {passed}/{total} passed\n")
        for name, ok, detail in _results:
            mark = "✓" if ok else "✗"
            line = f"  {mark} {name}"
            if not ok and detail:
                line += f"\n      → {detail}"
            print(line)
        print()
        if passed == total:
            print("  ALL GREEN")
        else:
            print(f"  {total - passed} FAILURE(S)")

    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
