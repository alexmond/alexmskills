#!/usr/bin/env python3
"""prompt-coach v0.18+ — /prompt-coach:config helper.

Reads CONFIG_SCHEMA + DEFAULT_CONFIG from the sibling analyze-prompt.py and
implements the verbs used by the config slash command:

    show [category]     categorized dashboard (or one category)
    get <key>           print resolved value only
    describe <key>      metadata + description
    set <key> <value>   validate + write to scoped config
    reset <key>         remove key from scoped config
    reset-all           wipe the scoped config file
    diff                only keys where the resolved value != default
    export              print resolved config as JSON

Flags:
    --scope global (default) | repo
    --dry-run            on set/reset: show what would change without writing
    --cwd <path>         override working dir (for repo-scoped config)
    --json               machine-readable output (used by tests)

All writes preserve keys the schema doesn't know about (deep-merge, no truncation).
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
import textwrap
from pathlib import Path

# ── Locate + import the sibling analyzer for CONFIG_SCHEMA/DEFAULT_CONFIG ────

_HERE = Path(__file__).resolve().parent
_ANALYZER_PATH = _HERE / "analyze-prompt.py"
_spec = importlib.util.spec_from_file_location("_prompt_coach_analyzer",
                                                _ANALYZER_PATH)
_analyzer = importlib.util.module_from_spec(_spec)
# Register BEFORE exec so @dataclass decorators can resolve their module.
sys.modules["_prompt_coach_analyzer"] = _analyzer
_spec.loader.exec_module(_analyzer)

CONFIG_SCHEMA = _analyzer.CONFIG_SCHEMA
DEFAULT_CONFIG = _analyzer.DEFAULT_CONFIG
RULES = _analyzer.RULES

# Sibling task-matcher over the vendored prompt-library snapshot (optional).
_lib_spec = importlib.util.spec_from_file_location(
    "_prompt_coach_library", _HERE / "library.py")
_library = importlib.util.module_from_spec(_lib_spec)
sys.modules["_prompt_coach_library"] = _library
_lib_spec.loader.exec_module(_library)
RULE_HELP = getattr(_analyzer, "RULE_HELP", {})
POSITIVES = getattr(_analyzer, "POSITIVES", [])
_anthropic_url = getattr(_analyzer, "_anthropic_url", lambda ref: None)
config_key_source = _analyzer.config_key_source
config_categories = _analyzer.config_categories
config_keys_in_category = _analyzer.config_keys_in_category


# ── Config file paths ──────────────────────────────────────────────────────

def _global_config_path() -> Path:
    return Path.home() / ".claude" / "prompt-coach" / "config.json"


def _repo_config_path(cwd: Path) -> Path:
    return cwd / ".claude" / "prompt-coach" / "config.json"


def _load_json(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError:
        return {}


def _save_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n")


def _scope_path(scope: str, cwd: Path) -> Path:
    return _global_config_path() if scope == "global" else _repo_config_path(cwd)


def _resolve(cwd: Path) -> tuple[dict, dict, dict]:
    """Return (default, global_overrides, repo_overrides)."""
    gcfg = _load_json(_global_config_path())
    rcfg = _load_json(_repo_config_path(cwd))
    return DEFAULT_CONFIG, gcfg, rcfg


def _resolved_value(key: str, cwd: Path):
    """Layer resolution: repo → global → default."""
    _, gcfg, rcfg = _resolve(cwd)
    if key in rcfg:
        return rcfg[key]
    if key in gcfg:
        return gcfg[key]
    return DEFAULT_CONFIG.get(key)


# ── Value coercion / validation ────────────────────────────────────────────

def _coerce(key: str, raw: str):
    """Convert CLI string → typed value per schema. Raises ValueError on bad input."""
    if key not in CONFIG_SCHEMA:
        raise ValueError(f"unknown key: {key}")
    entry = CONFIG_SCHEMA[key]
    t = entry["type"]
    if t == "str":
        val = raw
        if "choices" in entry and val not in entry["choices"]:
            raise ValueError(
                f"'{val}' is not one of {entry['choices']} for {key}")
        return val
    if t == "int":
        try:
            return int(raw)
        except ValueError:
            raise ValueError(f"expected int for {key}, got '{raw}'")
    if t == "bool":
        low = raw.strip().lower()
        if low in ("true", "1", "yes", "on"):
            return True
        if low in ("false", "0", "no", "off"):
            return False
        raise ValueError(f"expected bool for {key}, got '{raw}'")
    if t == "list[str]":
        # Accept either JSON array or comma-separated
        raw = raw.strip()
        if raw.startswith("["):
            v = json.loads(raw)
        else:
            v = [s.strip() for s in raw.split(",") if s.strip()]
        if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
            raise ValueError(f"expected list[str] for {key}, got '{raw}'")
        return v
    if t == "obj":
        v = json.loads(raw)
        if not isinstance(v, dict):
            raise ValueError(f"expected object for {key}, got '{raw}'")
        return v
    raise ValueError(f"unknown schema type '{t}' for {key}")


# ── Rendering ───────────────────────────────────────────────────────────────

_BAR = "─" * 70


def _fmt_value(v) -> str:
    if isinstance(v, list) and not v:
        return "[]"
    if isinstance(v, dict):
        return json.dumps(v, separators=(",", ":"))
    return json.dumps(v) if isinstance(v, str) else str(v)


def cmd_show(cwd: Path, category_filter: str | None = None,
             as_json: bool = False) -> int:
    _, gcfg, rcfg = _resolve(cwd)

    if as_json:
        out = {}
        for cat in config_categories():
            if category_filter and cat != category_filter:
                continue
            for k in config_keys_in_category(cat):
                entry = CONFIG_SCHEMA[k]
                out[k] = {
                    "category": cat,
                    "type": entry["type"],
                    "value": _resolved_value(k, cwd),
                    "default": DEFAULT_CONFIG.get(k),
                    "source": config_key_source(k, gcfg, rcfg),
                    "since": entry.get("since"),
                }
        print(json.dumps(out, indent=2))
        return 0

    if category_filter and category_filter not in config_categories():
        print(f"unknown category: {category_filter}", file=sys.stderr)
        print(f"known: {', '.join(config_categories())}", file=sys.stderr)
        return 2

    print(f"prompt-coach — resolved config (default → global → repo)")
    print(f"  global: {_global_config_path()} {'(present)' if _global_config_path().exists() else '(none)'}")
    print(f"  repo:   {_repo_config_path(cwd)} {'(present)' if _repo_config_path(cwd).exists() else '(none)'}")
    print()

    for cat in config_categories():
        if category_filter and cat != category_filter:
            continue
        keys = config_keys_in_category(cat)
        print(f"── {cat} " + "─" * (68 - len(cat)))
        for k in keys:
            val = _resolved_value(k, cwd)
            src = config_key_source(k, gcfg, rcfg)
            entry = CONFIG_SCHEMA[k]
            src_tag = f"[{src}]" if src != "default" else "        "
            print(f"  {k:28s} {_fmt_value(val):20s} {src_tag}  ({entry['type']})")
        print()

    print("Verbs: describe <key> · set <key> <value> · reset <key> · diff · export")
    print("Flags: --scope global|repo · --dry-run")
    return 0


def cmd_get(cwd: Path, key: str, as_json: bool = False) -> int:
    if key not in CONFIG_SCHEMA:
        print(f"unknown key: {key}", file=sys.stderr)
        return 2
    val = _resolved_value(key, cwd)
    if as_json:
        print(json.dumps({key: val, "source": config_key_source(
            key, *_resolve(cwd)[1:])}))
    else:
        print(_fmt_value(val))
    return 0


def cmd_describe(cwd: Path, key: str, as_json: bool = False) -> int:
    if key not in CONFIG_SCHEMA:
        print(f"unknown key: {key}", file=sys.stderr)
        return 2
    entry = CONFIG_SCHEMA[key]
    _, gcfg, rcfg = _resolve(cwd)
    body = {
        "key": key,
        "category": entry["category"],
        "type": entry["type"],
        "default": DEFAULT_CONFIG.get(key),
        "current": _resolved_value(key, cwd),
        "source": config_key_source(key, gcfg, rcfg),
        "choices": entry.get("choices"),
        "example": entry.get("example"),
        "since": entry.get("since"),
        "description": entry["description"],
    }
    if as_json:
        print(json.dumps(body, indent=2))
    else:
        print(f"── {key} " + "─" * (68 - len(key)))
        print(f"  category:    {body['category']}")
        print(f"  type:        {body['type']}")
        if body["choices"]:
            print(f"  choices:     {body['choices']}")
        print(f"  default:     {_fmt_value(body['default'])}")
        print(f"  current:     {_fmt_value(body['current'])}  [{body['source']}]")
        if body["example"] is not None:
            print(f"  example:     {_fmt_value(body['example'])}")
        print(f"  since:       {body['since']}")
        print()
        print("  " + body["description"])
        print()
        print(f"  Set with:   /prompt-coach:config set {key} <value>")
        print(f"  Reset with: /prompt-coach:config reset {key}")
    return 0


def cmd_set(cwd: Path, key: str, raw_value: str, scope: str,
            dry_run: bool = False) -> int:
    if key not in CONFIG_SCHEMA:
        print(f"unknown key: {key}", file=sys.stderr)
        return 2
    try:
        value = _coerce(key, raw_value)
    except ValueError as e:
        print(f"invalid value: {e}", file=sys.stderr)
        return 2

    path = _scope_path(scope, cwd)
    existing = _load_json(path)
    previous = existing.get(key, "<unset>")

    if dry_run:
        print(f"[dry-run] would set {key} = {_fmt_value(value)} in {scope} "
              f"({path})")
        print(f"  previous ({scope}): {_fmt_value(previous) if previous != '<unset>' else '<unset>'}")
        return 0

    merged = dict(existing)
    merged[key] = value
    _save_json(path, merged)
    print(f"set {key} = {_fmt_value(value)} in {scope} config ({path})")
    if previous != "<unset>":
        print(f"  was: {_fmt_value(previous)}")
    resolved = _resolved_value(key, cwd)
    print(f"  resolved: {_fmt_value(resolved)}")
    return 0


def cmd_reset(cwd: Path, key: str, scope: str, dry_run: bool = False) -> int:
    if key not in CONFIG_SCHEMA:
        print(f"unknown key: {key}", file=sys.stderr)
        return 2
    path = _scope_path(scope, cwd)
    existing = _load_json(path)
    if key not in existing:
        print(f"nothing to reset — {key} is not overridden in {scope} config")
        return 0
    previous = existing[key]
    if dry_run:
        print(f"[dry-run] would remove {key} (was {_fmt_value(previous)}) "
              f"from {scope} ({path})")
        return 0
    del existing[key]
    _save_json(path, existing)
    print(f"reset {key} in {scope} config (removed override {_fmt_value(previous)})")
    resolved = _resolved_value(key, cwd)
    print(f"  now resolves to: {_fmt_value(resolved)}")
    return 0


def cmd_reset_all(cwd: Path, scope: str, dry_run: bool = False) -> int:
    path = _scope_path(scope, cwd)
    if not path.exists():
        print(f"nothing to reset — {scope} config does not exist ({path})")
        return 0
    existing = _load_json(path)
    if dry_run:
        print(f"[dry-run] would wipe {scope} config ({path})")
        print(f"  {len(existing)} key(s) would be removed:")
        for k in sorted(existing):
            print(f"    {k} = {_fmt_value(existing[k])}")
        return 0
    path.unlink()
    print(f"wiped {scope} config ({path}) — {len(existing)} key(s) removed")
    return 0


def cmd_diff(cwd: Path, as_json: bool = False) -> int:
    _, gcfg, rcfg = _resolve(cwd)
    diffs = {}
    for k in CONFIG_SCHEMA:
        resolved = _resolved_value(k, cwd)
        default = DEFAULT_CONFIG.get(k)
        if resolved != default:
            diffs[k] = {
                "resolved": resolved,
                "default": default,
                "source": config_key_source(k, gcfg, rcfg),
            }
    if as_json:
        print(json.dumps(diffs, indent=2))
        return 0
    if not diffs:
        print("no overrides — resolved config matches defaults")
        return 0
    print(f"{len(diffs)} override(s):")
    for k, d in diffs.items():
        print(f"  {k:28s} {_fmt_value(d['resolved']):20s} "
              f"(default: {_fmt_value(d['default'])}, source: {d['source']})")
    return 0


def cmd_export(cwd: Path, as_json: bool = True) -> int:
    resolved = {k: _resolved_value(k, cwd) for k in CONFIG_SCHEMA}
    print(json.dumps(resolved, indent=2))
    return 0


# ── v0.19.0: options + mastery ──────────────────────────────────────────────

def cmd_options(cwd: Path, key: str, as_json: bool = False) -> int:
    """v0.19.0 — enumerate the legal values for a key with per-choice
    explanations. For enums: one line per choice with its description.
    For int/bool/list/obj: current + default + example + description."""
    if key not in CONFIG_SCHEMA:
        print(f"unknown key: {key}", file=sys.stderr)
        return 2
    entry = CONFIG_SCHEMA[key]
    current = _resolved_value(key, cwd)
    default = DEFAULT_CONFIG.get(key)
    _, gcfg, rcfg = _resolve(cwd)
    source = config_key_source(key, gcfg, rcfg)
    choices = entry.get("choices")
    choice_descriptions = entry.get("choice_descriptions", {})

    if as_json:
        body = {
            "key": key,
            "type": entry["type"],
            "current": current,
            "default": default,
            "source": source,
        }
        if choices:
            body["options"] = [
                {
                    "value": c,
                    "description": choice_descriptions.get(c, ""),
                    "is_current": c == current,
                    "is_default": c == default,
                }
                for c in choices
            ]
        else:
            body["example"] = entry.get("example")
            body["description"] = entry["description"]
        print(json.dumps(body, indent=2))
        return 0

    print(f"── options for {key} " + "─" * max(4, 60 - len(key)))
    print(f"  type:      {entry['type']}")
    print(f"  current:   {_fmt_value(current)}  [{source}]")
    print(f"  default:   {_fmt_value(default)}")
    print()
    if choices:
        for c in choices:
            marker = ""
            if c == current: marker += " ← current"
            if c == default and c != current: marker += " (default)"
            elif c == default and c == current: marker = " ← current (default)"
            print(f"  * {c}{marker}")
            desc = choice_descriptions.get(c)
            if desc:
                # textwrap handles short tokens correctly (my ad-hoc wrapper
                # in v0.19 glued "+context" and "anti-disagreementguardrails"
                # because a solo short token was concatenated without space).
                for line in textwrap.wrap(desc, width=74,
                                          initial_indent="    ",
                                          subsequent_indent="    "):
                    print(line)
            print()
        print(f"  Set with: /prompt-coach:config set {key} <value>")
        print(f"  Reset:    /prompt-coach:config reset {key}")
    else:
        if entry.get("example") is not None:
            print(f"  example:   {_fmt_value(entry['example'])}")
        print()
        print(f"  {entry['description']}")
        print()
        print(f"  Set with: /prompt-coach:config set {key} <value>")
        print(f"  Reset:    /prompt-coach:config reset {key}")
    return 0


def _global_state_path() -> Path:
    return Path.home() / ".claude" / "prompt-coach" / "state.json"


def _rule_ids_by_tier() -> dict[int, list[str]]:
    """Group all shipped rule ids by tier from the RULES list."""
    out: dict[int, list[str]] = {}
    for r in RULES:
        out.setdefault(r.tier, []).append(r.id)
    return out


def _rule_id_set() -> set[str]:
    return {r.id for r in RULES}


def _mastery_snapshot() -> dict:
    """Read global state.json and classify every shipped rule.
    v0.27.0 — `inactive` is now a formal status (rule graduated with 0
    fires: didn't apply to the user's patterns rather than truly mastered).
    Reported as its own category so the mastered count reflects real
    learning."""
    state = _load_json(_global_state_path())
    rules_state = state.get("rules", {}) if isinstance(state, dict) else {}
    prompt_count = state.get("prompt_count", 0) if isinstance(state, dict) else 0

    mastered, inactive, in_progress, dormant = [], [], [], []
    for rule in RULES:
        rs = rules_state.get(rule.id, {}) or {}
        status = rs.get("status", "practicing")
        fires_total = int(rs.get("fires_total", 0))
        clean_streak = int(rs.get("clean_streak", 0))
        mastered_at = rs.get("mastered_at")
        item = {
            "id": rule.id,
            "tier": rule.tier,
            "name": rule.name,
            "fires_total": fires_total,
            "clean_streak": clean_streak,
            "status": status,
            "mastered_at": mastered_at,
        }
        if status == "mastered":
            mastered.append(item)
        elif status == "inactive":
            inactive.append(item)
        elif fires_total > 0 or clean_streak > 0:
            in_progress.append(item)
        else:
            dormant.append(item)
    return {
        "prompt_count": prompt_count,
        "mastered": mastered,
        "inactive": inactive,
        "in_progress": in_progress,
        "dormant": dormant,
        "totals": {
            "mastered": len(mastered),
            "inactive": len(inactive),
            "in_progress": len(in_progress),
            "dormant": len(dormant),
            "all": len(RULES),
        },
    }


def _mastery_analysis(snap: dict) -> dict:
    """v0.26.0 — classify mastered rules by fires_total (evidence quality)
    and surface in-progress rules close to graduating. Returns a dict with:
      well_tested   : mastered rules with fires_total ≥ 3 (solid)
      barely_tested : mastered rules with 1 ≤ fires_total < 3 (thin evidence)
      untested      : mastered rules with fires_total == 0 (rule may just be
                      irrelevant to the user's patterns, not truly mastered)
      close_to_mastery : in-progress rules with clean_streak ≥ 12 (about to
                         graduate; surfacing them helps users notice what's
                         about to lock in).
    """
    well_tested = []
    barely_tested = []
    untested = []
    for r in snap["mastered"]:
        if r["fires_total"] >= 3:
            well_tested.append(r)
        elif r["fires_total"] >= 1:
            barely_tested.append(r)
        else:
            untested.append(r)
    close = [r for r in snap["in_progress"] if r["clean_streak"] >= 12]
    return {
        "well_tested": sorted(well_tested, key=lambda r: (r["tier"], r["id"])),
        "barely_tested": sorted(barely_tested, key=lambda r: (r["tier"], r["id"])),
        "untested": sorted(untested, key=lambda r: (r["tier"], r["id"])),
        "close_to_mastery": sorted(close,
                                    key=lambda r: (-r["clean_streak"],
                                                    r["tier"], r["id"])),
    }


def cmd_mastery(cwd: Path, as_json: bool = False) -> int:
    """v0.19.0 — mastery dashboard: mastered / in-progress / dormant counts,
    with per-rule details for the first two groups.
    v0.26.0 — adds an ANALYSIS section that classifies mastered rules by
    evidence quality (well-tested / barely-tested / untested) and surfaces
    in-progress rules close to mastery, so users can spot rules worth
    resetting (untested masteries usually mean the rule is irrelevant to
    their patterns, not that they've internalized it)."""
    snap = _mastery_snapshot()
    analysis = _mastery_analysis(snap)
    if as_json:
        out = dict(snap)
        out["analysis"] = {k: [r["id"] for r in v] for k, v in analysis.items()}
        print(json.dumps(out, indent=2))
        return 0

    t = snap["totals"]
    print(f"prompt-coach — mastery snapshot")
    print(f"  Global state:  {_global_state_path()} "
          f"{'(present)' if _global_state_path().exists() else '(none — no fires yet)'}")
    print(f"  Total prompts analyzed: {snap['prompt_count']}")
    inactive_str = (f" · {t['inactive']} inactive"
                    if t.get("inactive", 0) > 0 else "")
    print(f"  Rules: {t['mastered']} mastered · {t['in_progress']} in progress"
          f"{inactive_str} · {t['dormant']} dormant / {t['all']} shipped")
    print()

    _cfg = _analyzer.resolve_config(cwd)
    _model = _analyzer.resolve_model(_cfg, cwd)
    gated = _analyzer.gated_out(_cfg, _model)
    if gated:
        print(f"── switched off for {_model or 'this model'} ──────────────")
        for rid, why in sorted(gated.items()):
            print(f"  ⊘ {rid}")
            print(f"      {why}")
        print("    Not counted as mastered — they simply don't apply here.")
        print("    Force one back on: model_rules → "
              f'{{"{_model}": {{"<id>": "on"}}}}')
        print("    Or set model_carveout=false to evaluate everything.")
        print()

    if snap.get("inactive"):
        # Show inactive as its own section — helps users see rules that
        # graduated on clean_streak alone (didn't apply to their patterns)
        # separately from real masteries.
        print(f"── inactive ({t['inactive']} rules graduated with 0 fires; "
              f"probably don't apply) ")
        by_tier: dict[int, list] = {}
        for r in snap["inactive"]:
            by_tier.setdefault(r["tier"], []).append(r["id"])
        for tier in sorted(by_tier):
            ids = sorted(by_tier[tier])
            shown = ", ".join(ids[:4])
            more = f", …+{len(ids) - 4}" if len(ids) > 4 else ""
            print(f"     L{tier}: {shown}{more}")
        print()

    if snap["mastered"]:
        print("── mastered ─────────────────────────────────────────────")
        for r in sorted(snap["mastered"], key=lambda x: (x["tier"], x["id"])):
            date = r["mastered_at"] or "unknown date"
            print(f"  ✓ L{r['tier']}  {r['id']:32s}  "
                  f"fires_total={r['fires_total']:<3d} mastered {date}")
        print()

    if snap["in_progress"]:
        print("── in progress (fires > 0, not yet mastered) ────────────")
        # Sort by clean_streak descending to surface the closest-to-mastery first
        for r in sorted(snap["in_progress"],
                        key=lambda x: (-x["clean_streak"], x["tier"], x["id"])):
            print(f"  · L{r['tier']}  {r['id']:32s}  "
                  f"fires_total={r['fires_total']:<3d} "
                  f"clean_streak={r['clean_streak']:<3d}")
        print()

    if snap["dormant"]:
        # List by tier count, don't enumerate 20+ ids
        by_tier: dict[int, int] = {}
        for r in snap["dormant"]:
            by_tier[r["tier"]] = by_tier.get(r["tier"], 0) + 1
        print(f"── dormant ({t['dormant']} rules never fired) ──────────")
        for tier in sorted(by_tier):
            print(f"     L{tier}: {by_tier[tier]} rule(s)")
        print()

    # ── v0.26.0 analysis + suggestions ──────────────────────────────
    a = analysis
    total_mastered = len(snap["mastered"])
    if total_mastered > 0 or a["close_to_mastery"]:
        print("── ANALYSIS ─────────────────────────────────────────────")
        print(f"  Mastery evidence quality (of {total_mastered} mastered "
              f"rules):")
        print(f"    ✓ well-tested   : {len(a['well_tested']):<3d}  "
              f"(fires_total ≥ 3 — solid mastery)")
        print(f"    ~ barely-tested : {len(a['barely_tested']):<3d}  "
              f"(1 ≤ fires_total < 3 — thin evidence)")
        print(f"    ? untested      : {len(a['untested']):<3d}  "
              f"(fires_total = 0 — rule may just be irrelevant to your "
              f"patterns)")
        print()

        if a["untested"]:
            print(f"  Untested mastered rules ({len(a['untested'])}):")
            for r in a["untested"][:12]:
                print(f"    ? L{r['tier']}  {r['id']}")
            if len(a["untested"]) > 12:
                print(f"    …+{len(a['untested']) - 12} more")
            print()
            print(f"  These graduated with clean_streak alone — they never "
                  f"actually caught you.")
            print(f"  If you want them to actively check you, reset one:")
            print(f"    /prompt-coach:config mastery-reset <rule-id>")
            print(f"  Or leave them mastered — the coach won't nag on them.")
            print()

        if a["close_to_mastery"]:
            print(f"  Close to mastery ({len(a['close_to_mastery'])} rule(s) "
                  f"at streak 12-14/15):")
            for r in a["close_to_mastery"]:
                print(f"    → L{r['tier']}  {r['id']:32s}  "
                      f"streak {r['clean_streak']}/15  "
                      f"(fires_total {r['fires_total']})")
            print(f"  A few more clean prompts and these graduate.")
            print()

    print("Reset one rule:    /prompt-coach:config mastery-reset <rule-id>")
    print("Reset everything:  /prompt-coach:config mastery-reset-all")
    return 0


def cmd_acceptance(cwd: Path, as_json: bool = False) -> int:
    """v0.42.0 — acceptance ledger: how often collaborator rewrites are taken
    (accepted / edited) vs rejected, globally and PER RULE (segmented, per
    CodeCompose — aggregate rate hides which rules carry vs drag). `edited`
    counts as a hit (the coaching landed, the specifics didn't); `blind`
    rejects (too fast to have read the block) are shown separately and
    excluded from the rate."""
    sp = _global_state_path()
    state = _load_json(sp) if sp.exists() else {}
    rules = state.get("rules", {}) if isinstance(state, dict) else {}
    tally = state.get("acceptance", {}) if isinstance(state, dict) else {}

    def _rate(a, e, r):
        d = a + e + r
        return (a + e) / d if d else None

    rows = []
    for rid, rs in rules.items():
        oc = rs.get("outcomes") or {}
        a, e = int(oc.get("accepted", 0)), int(oc.get("edited", 0))
        r, b = int(oc.get("rejected", 0)), int(oc.get("blind_reject", 0))
        if a + e + r + b == 0:
            continue
        fr = rs.get("friction") or {}
        rows.append({"id": rid, "accepted": a, "edited": e, "rejected": r,
                     "blind_reject": b, "rate": _rate(a, e, r),
                     "friction": {"windows": int(fr.get("windows", 0)),
                                  "events": int(fr.get("events", 0)),
                                  "hollow": int(fr.get("hollow", 0))}})
    rows.sort(key=lambda x: -(x["accepted"] + x["edited"]
                              + x["rejected"] + x["blind_reject"]))

    ga, ge = int(tally.get("accepted", 0)), int(tally.get("edited", 0))
    gr, gb = int(tally.get("rejected", 0)), int(tally.get("blind_reject", 0))
    overall = _rate(ga, ge, gr)

    if as_json:
        print(json.dumps({"global": {"accepted": ga, "edited": ge,
              "rejected": gr, "blind_reject": gb, "rate": overall},
              "rules": rows}, indent=2))
        return 0

    print("prompt-coach — acceptance ledger")
    print(f"  Global state: {sp} {'(present)' if sp.exists() else '(none)'}")
    if ga + ge + gr + gb == 0:
        print("  No rewrite replies recorded yet — reply yes/no/edit to a "
              "coach block and it accrues here.")
        return 0
    rate_str = f"{overall * 100:.0f}%" if overall is not None else "—"
    print(f"  Overall: {ga} accepted · {ge} edited · {gr} rejected"
          f"{f' · {gb} blind' if gb else ''}  →  acceptance rate {rate_str}")
    print("  (rate = (accepted+edited)/(accepted+edited+rejected); "
          "blind rejects excluded)")
    print()
    if rows:
        print("── per rule (by volume) ──────────────────────────────────")
        print(f"  {'rule':32s} {'✓':>3} {'✎':>3} {'✗':>3} {'blind':>5}  rate  friction")
        for row in rows:
            rstr = f"{row['rate'] * 100:.0f}%" if row["rate"] is not None else "—"
            sample = row["accepted"] + row["edited"] + row["rejected"]
            flag = ("  ⚠ dormant-risk" if row["rate"] is not None
                    and row["rate"] < 0.15 and sample >= 4 else "")
            fr = row.get("friction") or {}
            w, ev, ho = fr.get("windows", 0), fr.get("events", 0), fr.get("hollow", 0)
            fstr = "—" if not w else (f"{ev}/{w}w" + (f" · {ho} hollow" if ho else ""))
            print(f"  {row['id']:32s} {row['accepted']:>3} {row['edited']:>3} "
                  f"{row['rejected']:>3} {row['blind_reject']:>5}  {rstr:>4}  {fstr}{flag}")
        if any((r.get("friction") or {}).get("windows") for r in rows):
            print()
            print("  friction = corrective signals in the 3 prompts after an adopted")
            print("  rewrite (retries, re-coaching, complaints); hollow = accepted then")
            print("  original re-stated. SUGGESTIVE proxy only — no counterfactual (#30).")
    return 0


def _reset_rule_state(state: dict, rule_id: str) -> dict:
    """Zero a rule's accumulated mastery state so it re-earns from scratch.

    v0.40.0 — under earned mastery, `demonstrations` is the mastery driver,
    so a reset MUST zero it (and drop the `mastery_basis` tag); otherwise a
    demonstration-earned rule would instantly re-master on the next clean
    prompt. Also clears graduated_at / last_demo_at / post-mastery counters.
    """
    rules = state.setdefault("rules", {})
    prev = rules.get(rule_id, {}).copy()
    _reset_fields = {
        "fires_total": 0,
        "clean_streak": 0,
        "demonstrations": 0,
        "status": "practicing",
        "mastered_at": None,
        "graduated_at": None,
        "last_demo_at": None,
    }
    # Fields to drop entirely (not carried forward) on reset.
    _drop = {"mastery_basis", "recent_variants", "recent_fire_prompts",
             "silence_until_prompt", "post_mastery_fires",
             "post_mastery_fire_prompts", "demoted_at"}
    rules[rule_id] = {
        **_reset_fields,
        # Preserve any coach-internal fields the schema doesn't know about,
        # except the ones we explicitly reset or drop.
        **{k: v for k, v in rules.get(rule_id, {}).items()
           if k not in _reset_fields and k not in _drop},
    }
    return prev


def cmd_mastery_reset(cwd: Path, rule_id: str, dry_run: bool = False) -> int:
    """v0.19.0 — reset a single rule's mastery + fires + streak state."""
    if rule_id not in _rule_id_set():
        print(f"unknown rule id: {rule_id}", file=sys.stderr)
        print(f"  {len(RULES)} rules shipped. Run "
              "`/prompt-coach:config mastery` to see all ids.",
              file=sys.stderr)
        return 2
    state_path = _global_state_path()
    if not state_path.exists():
        print(f"no state file yet ({state_path}) — nothing to reset")
        return 0
    state = _load_json(state_path)
    rules = state.get("rules", {}) if isinstance(state, dict) else {}
    current = rules.get(rule_id, {})
    if not current or (current.get("fires_total", 0) == 0
                       and current.get("clean_streak", 0) == 0
                       and current.get("demonstrations", 0) == 0
                       and current.get("status", "practicing") == "practicing"
                       and "mastery_basis" not in current):
        print(f"nothing to reset — {rule_id} has no accumulated state")
        return 0
    if dry_run:
        print(f"[dry-run] would reset {rule_id}:")
        print(f"  fires_total: {current.get('fires_total', 0)} → 0")
        print(f"  clean_streak: {current.get('clean_streak', 0)} → 0")
        print(f"  demonstrations: {current.get('demonstrations', 0)} → 0")
        print(f"  status: {current.get('status', 'practicing')} → practicing")
        if current.get("mastery_basis"):
            print(f"  mastery_basis: {current.get('mastery_basis')} → (cleared)")
        if current.get("mastered_at"):
            print(f"  mastered_at: {current.get('mastered_at')} → null")
        return 0
    _reset_rule_state(state, rule_id)
    _save_json(state_path, state)
    print(f"reset {rule_id} — fires_total=0, clean_streak=0, "
          "demonstrations=0, status=practicing")
    return 0


_ANTHROPIC_BASE_URL = ("https://platform.claude.com/docs/en/build-with-claude/"
                       "prompt-engineering/claude-prompting-best-practices")


def _open_urls(urls: list[str]) -> int:
    """v0.36.0 — open one or more doc URLs in the user's default browser.
    Uses the stdlib `webbrowser` module (cross-platform: xdg-open on Linux,
    `open` on macOS, ShellExecute on Windows). Returns count opened."""
    import webbrowser
    opened = 0
    for u in urls:
        if not u:
            continue
        try:
            if webbrowser.open(u):
                opened += 1
                print(f"  ↗ opened {u}")
            else:
                print(f"  (could not open a browser for {u})", file=sys.stderr)
        except Exception as exc:  # noqa: BLE001
            print(f"  (browser open failed for {u}: {exc})", file=sys.stderr)
    return opened


def _analyze_one(text: str) -> tuple[list, list]:
    """Run the FULL rule catalog + positive detectors against one prompt.
    Unlike the passive hook, this ignores active-rule caps, mastery, and
    cooldowns — it's a complete read of every rule, for on-demand analysis."""
    fired = []
    for r in RULES:
        try:
            if r.check(text):
                fired.append(r)
        except Exception:  # noqa: BLE001 — a bad regex never breaks analysis
            pass
    positives = []
    for p in POSITIVES:
        try:
            if p.check(text):
                positives.append(p)
        except Exception:  # noqa: BLE001
            pass
    return fired, positives


def _read_last_prompts(cwd: Path, n: int) -> list[dict]:
    """Pull the last N substantive prompts from this repo's coach log.
    Returns [{prompt, outcome}] oldest→newest. Skips graduation-event lines
    (no prompt=) and empty/placeholder prompts."""
    import re
    log = cwd / ".claude" / "prompt-coach" / "log.md"
    if not log.exists():
        return []
    rows = []
    for line in log.read_text(errors="replace").splitlines():
        pm = re.search(r"prompt=«([^»]*)»", line)
        if not pm:
            continue
        prompt = pm.group(1).strip()
        if not prompt or prompt == "—":
            continue
        om = re.search(r"outcome=(\S+)", line)
        rows.append({"prompt": prompt, "outcome": om.group(1) if om else "?"})
    return rows[-n:]


def cmd_analyze(cwd: Path, text: str | None = None, last_n: int | None = None,
                as_json: bool = False) -> int:
    """v0.37.0 — on-demand prompt analysis. Runs the full rule catalog (all
    rules across 6 tiers + positive detectors) against either a specific
    prompt (`text`) or the last N logged prompts (`last_n`), and reports
    which rules fire so the user can improve. The passive hook only checks
    the handful of *active* rules; this checks everything.

    Emits JSON (for Claude to build rewrites / narrative) or a human
    table."""
    def rule_dict(r):
        return {
            "id": r.id, "tier": r.tier, "name": r.name,
            "guidance": getattr(r, "guidance", ""),
            "anthropic_ref": getattr(r, "anthropic_ref", None),
            "url": _anthropic_url(getattr(r, "anthropic_ref", None)),
        }

    # ---- Single prompt ----
    if text is not None:
        fired, positives = _analyze_one(text)
        if as_json:
            print(json.dumps({
                "mode": "single",
                "prompt": text,
                "fired": [rule_dict(r) for r in fired],
                "positives": [{"id": p.id, "mirrors": getattr(p, "mirrors", None)}
                              for p in positives],
                "clean": not fired,
            }, indent=2))
            return 0
        print(f"── prompt analysis " + "─" * 48)
        print(f"  «{text[:120]}{'…' if len(text) > 120 else ''}»")
        print()
        if not fired:
            print("  ✓ clean — no rules fired against the full catalog.")
        else:
            print(f"  {len(fired)} rule(s) fired (full catalog):")
            for r in sorted(fired, key=lambda r: r.tier):
                print(f"    · L{r.tier} {r.id} — {r.name}")
                if getattr(r, "guidance", ""):
                    print(f"        {r.guidance}")
                url = _anthropic_url(getattr(r, "anthropic_ref", None))
                if url:
                    print(f"        {url}")
        if positives:
            print()
            print(f"  Positive habits detected: "
                  + ", ".join(p.id for p in positives))
        return 0

    # ---- Last N prompts ----
    n = last_n or 10
    rows = _read_last_prompts(cwd, n)
    if not rows:
        print(f"No logged prompts found in {cwd}/.claude/prompt-coach/log.md",
              file=sys.stderr)
        return 1
    analyzed = []
    rule_counts: dict[str, int] = {}
    for row in rows:
        fired, positives = _analyze_one(row["prompt"])
        for r in fired:
            rule_counts[r.id] = rule_counts.get(r.id, 0) + 1
        analyzed.append({
            "prompt": row["prompt"], "outcome": row["outcome"],
            "fired": [r.id for r in fired],
            "positives": [p.id for p in positives],
        })
    top = sorted(rule_counts.items(), key=lambda kv: -kv[1])

    if as_json:
        print(json.dumps({
            "mode": "history", "n": len(rows),
            "prompts": analyzed,
            "rule_frequency": dict(top),
            "rule_detail": {rid: rule_dict(next(r for r in RULES if r.id == rid))
                            for rid, _ in top},
        }, indent=2))
        return 0

    print(f"── analysis of last {len(rows)} prompts " + "─" * 30)
    clean = sum(1 for a in analyzed if not a["fired"])
    print(f"  clean: {clean}/{len(rows)}   "
          f"({100*clean//max(1,len(rows))}% fired no rule)")
    print()
    if top:
        print("  Most-fired rules across these prompts:")
        for rid, cnt in top[:6]:
            r = next(r for r in RULES if r.id == rid)
            bar = "▮" * cnt
            print(f"    {cnt:2d} {bar} L{r.tier} {rid} — {r.name}")
    print()
    print("  Per-prompt:")
    for a in analyzed:
        tag = "✓ clean" if not a["fired"] else ", ".join(a["fired"])
        print(f"    · «{a['prompt'][:60]}{'…' if len(a['prompt'])>60 else ''}»")
        print(f"        {tag}")
    return 0


def cmd_paths(cwd: Path, as_json: bool = False,
              open_browser: bool = False) -> int:
    """v0.36.0 — expose the coach's own skill folders + state files as
    openable local paths. Complements `sources` (external doc URLs): this
    gives access to the LOCAL docs/config the skill ships and writes —
    SKILL.md, docs/sources.md, the plugin root, and the resolved
    config/state/log files. `--open` launches the plugin folder (and
    SKILL.md) in the OS file browser via file:// URLs."""
    plugin_root = Path(__file__).resolve().parent.parent
    scripts_dir = plugin_root / "scripts"
    analyzer = scripts_dir / "analyze-prompt.py"
    config_script = scripts_dir / "config.py"
    skill_md = plugin_root / "skills" / "prompt-coach" / "SKILL.md"
    sources_md = plugin_root / "docs" / "sources.md"
    home_pc = Path.home() / ".claude" / "prompt-coach"
    repo_pc = cwd / ".claude" / "prompt-coach"

    entries = [
        ("plugin root",   plugin_root,               True),
        ("scripts/",      scripts_dir,               True),
        ("SKILL.md",      skill_md,                  True),
        ("sources.md",    sources_md,                True),
        ("commands/",     plugin_root / "commands",  True),
        ("global config", home_pc / "config.json",   False),
        ("global state",  home_pc / "state.json",    False),
        ("repo config",   repo_pc / "config.json",   False),
        ("repo state",    repo_pc / "state.json",    False),
        ("repo log",      repo_pc / "log.md",        False),
    ]
    # v0.36.0 — runnable scripts + their exact invocations so the user (or
    # Claude) can access AND run the coach's own scripts, not just read them.
    runnable = [
        ("config surface", config_script,
         f"python3 {config_script} <verb> [args]"),
        ("prompt analyzer", analyzer,
         f'echo \'{{"prompt":"...","cwd":"{cwd}"}}\' | python3 {analyzer}'),
    ]

    if as_json:
        out = {
            "paths": {label: {"path": str(p), "url": p.as_uri() if p.exists() else None,
                              "exists": p.exists()}
                      for label, p, _ in entries},
            "runnable": {label: {"path": str(p), "run": cmd, "exists": p.exists()}
                         for label, p, cmd in runnable},
        }
        print(json.dumps(out, indent=2))
        return 0

    if open_browser:
        # Open the shipped docs the user is most likely to want to read.
        print("Opening the skill's folder + docs…")
        urls = [p.as_uri() for _, p, ship in entries
                if ship and p.exists()][:3]  # plugin root, scripts/, SKILL.md
        return 0 if _open_urls(urls) else 1

    print("prompt-coach — skill folders & state files")
    print("  (paths are clickable in most terminals; `--open` launches them)")
    print()
    for label, p, _ in entries:
        mark = "" if p.exists() else "  (not created yet)"
        print(f"  {label:14s} {p}{mark}")
    print()
    print("  Runnable scripts:")
    for label, p, cmd in runnable:
        mark = "" if p.exists() else "  (missing!)"
        print(f"    · {label}{mark}")
        print(f"        {cmd}")
    print()
    print("Open in browser/file-manager: "
          "/prompt-coach:config paths --open")
    return 0


def cmd_sources(cwd: Path, rule_id: str | None = None,
                as_json: bool = False, open_browser: bool = False) -> int:
    """v0.20.0 — surface the citation trail for a rule (or the full mapping).
    Shows every source cited by the rule + the canonical Anthropic-guide
    section slug (if any) with its URL — enables 'why does this rule exist?'
    trace back to authoritative material.

    v0.36.0 — `open_browser` (`--open`) launches the rule's doc URL(s) in the
    default browser so the user can review the docs without copy-pasting."""
    # No arg: summary — list every rule with its anthropic_ref
    if rule_id is None:
        if open_browser:
            # No specific rule → open the guide's top-level best-practices page.
            print(f"Opening the Anthropic prompting guide…")
            _open_urls([_ANTHROPIC_BASE_URL])
            return 0
        rules_by_ref: dict[str | None, list[str]] = {}
        for rule in RULES:
            rules_by_ref.setdefault(rule.anthropic_ref, []).append(rule.id)
        if as_json:
            out = {
                "linked": {ref: rules
                            for ref, rules in rules_by_ref.items() if ref},
                "unlinked": rules_by_ref.get(None, []),
                "anthropic_base_url": _ANTHROPIC_BASE_URL,
            }
            print(json.dumps(out, indent=2))
            return 0
        linked_count = sum(1 for r in RULES if r.anthropic_ref)
        total = len(RULES)
        print(f"prompt-coach — sources mapping ({linked_count}/{total} "
              f"rules link to an Anthropic-guide section)")
        print(f"  Anthropic guide: {_ANTHROPIC_BASE_URL}")
        print()
        for ref in sorted(k for k in rules_by_ref if k is not None):
            print(f"── {ref} " + "─" * max(4, 60 - len(ref)))
            for rid in sorted(rules_by_ref[ref]):
                print(f"  · {rid}")
            print()
        unlinked = rules_by_ref.get(None, [])
        if unlinked:
            print(f"── no Anthropic-guide mapping ({len(unlinked)} rules) "
                  + "─" * max(4, 40 - len(str(len(unlinked)))))
            print("  (Claude-Code-specific rules or novel coach concepts)")
            for rid in sorted(unlinked):
                print(f"  · {rid}")
            print()
        print("Per-rule detail: /prompt-coach:config sources <rule-id>")
        return 0

    # Single-rule detail
    rule = next((r for r in RULES if r.id == rule_id), None)
    if rule is None:
        print(f"unknown rule id: {rule_id}", file=sys.stderr)
        print(f"  Run `/prompt-coach:config sources` for the full list.",
              file=sys.stderr)
        return 2

    if as_json:
        out = {
            "id": rule.id,
            "tier": rule.tier,
            "name": rule.name,
            "anthropic_ref": rule.anthropic_ref,
            "anthropic_url": (f"{_ANTHROPIC_BASE_URL}#{rule.anthropic_ref}"
                              if rule.anthropic_ref else None),
            "sources": [{"title": t, "url": u} for t, u in rule.sources],
        }
        print(json.dumps(out, indent=2))
        return 0

    print(f"── sources for {rule.id} " + "─" * max(4, 55 - len(rule.id)))
    print(f"  tier:  L{rule.tier}")
    print(f"  name:  {rule.name}")
    print()
    if rule.anthropic_ref:
        print(f"  Anthropic guide (canonical upstream):")
        print(f"    section: {rule.anthropic_ref}")
        print(f"    url:     {_ANTHROPIC_BASE_URL}#{rule.anthropic_ref}")
    else:
        print(f"  Anthropic guide: (no direct mapping — coach-specific or "
              f"Claude-Code tool-native)")
    print()
    print(f"  Cited sources ({len(rule.sources)}):")
    for title, url in rule.sources:
        print(f"    · {title}")
        print(f"      {url}")

    if open_browser:
        # Collect the Anthropic-guide URL + every cited source URL and open
        # them all in the browser so the user can review the docs.
        urls = []
        if rule.anthropic_ref:
            urls.append(f"{_ANTHROPIC_BASE_URL}#{rule.anthropic_ref}")
        urls.extend(u for _, u in rule.sources if u)
        print()
        print(f"  Opening {len(urls)} doc URL(s) in your browser…")
        _open_urls(urls)
    return 0


def cmd_mastery_reset_all(cwd: Path, dry_run: bool = False) -> int:
    """v0.19.0 — reset EVERY rule's mastery + streak. Preserves prompt_count
    and any non-rule top-level state (like anti-habituation window state)."""
    state_path = _global_state_path()
    if not state_path.exists():
        print(f"no state file yet ({state_path}) — nothing to reset")
        return 0
    state = _load_json(state_path)
    rules = state.get("rules", {}) if isinstance(state, dict) else {}
    non_default = [rid for rid, rs in rules.items()
                   if rs.get("fires_total", 0) > 0
                   or rs.get("clean_streak", 0) > 0
                   or rs.get("status", "practicing") != "practicing"]
    if not non_default:
        print("nothing to reset — no rule has accumulated state")
        return 0
    if dry_run:
        print(f"[dry-run] would reset {len(non_default)} rule(s):")
        for rid in non_default:
            rs = rules[rid]
            summary = (f"fires={rs.get('fires_total', 0)} "
                       f"streak={rs.get('clean_streak', 0)} "
                       f"status={rs.get('status', 'practicing')}")
            print(f"  {rid:32s} {summary}")
        print()
        print("  prompt_count and other non-rule state will be preserved.")
        return 0
    for rid in non_default:
        _reset_rule_state(state, rid)
    _save_json(state_path, state)
    print(f"reset {len(non_default)} rule(s) — all mastery + streak state cleared")
    print(f"  prompt_count preserved: {state.get('prompt_count', 0)}")
    return 0


# ── CLI ─────────────────────────────────────────────────────────────────────

# ── v0.44.0 — web dashboard data + write API (shared by serve.py + the CLI) ──

def _plugin_version() -> str:
    try:
        pj = _HERE.parent / ".claude-plugin" / "plugin.json"
        return json.loads(pj.read_text()).get("version", "unknown")
    except Exception:
        return "unknown"


def build_dashboard(cwd: Path) -> dict:
    """One consolidated JSON blob for the web dashboard: stats, every rule
    (tier / status / demonstrations / reference URLs), every config key (schema
    + resolved value + scope), and the mastery analysis. Pure read — the single
    source the web UI renders."""
    _, gcfg, rcfg = _resolve(cwd)
    state = _load_json(_global_state_path())
    rules_state = state.get("rules", {}) if isinstance(state, dict) else {}
    snap = _mastery_snapshot()
    analysis = _mastery_analysis(snap)
    min_demos = _resolved_value("min_demonstrations", cwd)
    min_demos = int(min_demos) if isinstance(min_demos, (int, float)) else 3

    rules = []
    for r in RULES:
        rs = rules_state.get(r.id, {}) or {}
        anth = (f"{_ANTHROPIC_BASE_URL}#{r.anthropic_ref}"
                if r.anthropic_ref else None)
        help_ = RULE_HELP.get(r.id, {})
        rules.append({
            "id": r.id,
            "tier": r.tier,
            "name": r.name,
            "guidance": r.guidance,
            "catches": help_.get("catches", ""),
            "example_bad": help_.get("bad", ""),
            "example_good": help_.get("good", ""),
            "status": rs.get("status", "practicing"),
            "fires_total": int(rs.get("fires_total", 0)),
            "clean_streak": int(rs.get("clean_streak", 0)),
            "demonstrations": int(rs.get("demonstrations", 0)),
            "min_demonstrations": min_demos,
            "anthropic_ref": r.anthropic_ref,
            "anthropic_url": anth,
            "obsolete_on": list(r.obsolete_on),
            "obsolete_why": r.obsolete_why,
            "sources": [{"title": t, "url": u} for t, u in r.sources],
        })

    config = []
    for key, entry in CONFIG_SCHEMA.items():
        if key in rcfg:
            value, scope = rcfg[key], "repo"
        elif key in gcfg:
            value, scope = gcfg[key], "global"
        else:
            value, scope = DEFAULT_CONFIG.get(key), "default"
        config.append({
            "key": key,
            "category": entry.get("category", "other"),
            "type": entry.get("type", "str"),
            "description": entry.get("description", ""),
            "default": DEFAULT_CONFIG.get(key),
            "value": value,
            "scope": scope,
            "choices": entry.get("choices"),
            "since": entry.get("since"),
        })

    return {
        "meta": {
            "version": _plugin_version(),
            "cwd": str(cwd),
            "config_paths": {
                "global": str(_global_config_path()),
                "repo": str(_repo_config_path(cwd)),
            },
            "state_path": str(_global_state_path()),
            "rule_count": len(RULES),
            "anthropic_base_url": _ANTHROPIC_BASE_URL,
        },
        "stats": {
            "prompt_count": snap["prompt_count"],
            "totals": snap["totals"],
        },
        "rules": rules,
        "config": config,
        "mastery_analysis": {k: [r["id"] for r in v]
                             for k, v in analysis.items()},
        "library": _library_section(),
        "sources": _sources_section(),
    }


def _library_section() -> dict:
    """The vendored prompt-library snapshot, shaped for the dashboard's Library
    tab: every template with its slots filled, plus the source URL."""
    lib = _library.load()
    entries = []
    for e in lib.get("entries", []):
        entries.append({
            "id": e.get("id"),
            "cat": e.get("cat"),
            "sdlc": e.get("sdlc"),
            "roles": e.get("roles", []),
            "prompt": _library.fill(e),
        })
    return {"count": lib.get("count", len(entries)),
            "source_url": lib.get("source_url"),
            "note": lib.get("note"),
            "entries": entries}


# Authority ranking for the Sources tab. Importance = (authority tier, then how
# many rules lean on the source). Tier A is what's directly actionable + canonical
# to this tool; B is widely-cited engineering/research canon; C is practitioner
# and other-vendor material (variety, not canon). Classification is by host so it
# stays honest as sources are added.
_SOURCE_AUTHORITY = (
    ("official", "Official docs — Claude Code & Anthropic",
     ("code.claude.com", "docs.anthropic.com", "platform.claude.com",
      "anthropic.com")),
    ("foundational", "Foundational — standards, papers & engineering canon",
     ("arxiv.org", "sre.google", "google.aip.dev", "research.google.com",
      "kubernetes.io", "12factor.net", "google.github.io", "martinfowler.com",
      "sandimetz.com", "aws.amazon.com", "learn.microsoft.com", "deepmind.google",
      "docs.temporal.io", "docs.github.com", "en.wikipedia.org", "wiki.c2.com",
      "psycnet.apa.org", "journals.sagepub.com", "mitpress.mit.edu",
      "pragprog.com", "refactoring.guru")),
)
_AUTHORITY_ORDER = {"official": 0, "foundational": 1, "practitioner": 2}


def _classify_source(url: str) -> tuple[str, str]:
    from urllib.parse import urlparse
    host = (urlparse(url).netloc or "").lower()
    for rank, label, hosts in _SOURCE_AUTHORITY:
        if any(h in host for h in hosts):
            return rank, label
    return "practitioner", "Practitioner & other-vendor references"


def _sources_section() -> dict:
    """Every citation in the catalog, deduped by URL and ranked by importance
    for the dashboard's Sources tab. Importance = authority tier first
    (official docs > foundational canon > practitioner), then citation count
    (a source many rules rely on is more load-bearing). `r.sources` already
    includes the merged _EXTRA_SOURCES, so iterating it + the anthropic_ref
    anchor captures the full trail."""
    agg: dict[str, dict] = {}

    def add(title: str, url: str, rid: str) -> None:
        if not url:
            return
        e = agg.get(url)
        if e is None:
            rank, label = _classify_source(url)
            e = agg[url] = {"title": title, "url": url, "authority": rank,
                            "authority_label": label, "rules": set()}
        e["rules"].add(rid)

    for r in RULES:
        if getattr(r, "anthropic_ref", None):
            add(f"Anthropic prompting guide — #{r.anthropic_ref}",
                f"{_ANTHROPIC_BASE_URL}#{r.anthropic_ref}", r.id)
        for t, u in r.sources:
            add(t, u, r.id)

    items = []
    for e in agg.values():
        items.append({
            "title": e["title"], "url": e["url"],
            "authority": e["authority"], "authority_label": e["authority_label"],
            "cited_by": sorted(e["rules"]), "cite_count": len(e["rules"]),
        })
    items.sort(key=lambda x: (_AUTHORITY_ORDER.get(x["authority"], 9),
                              -x["cite_count"], x["title"].lower()))

    groups = []
    for rank, label, _ in (*_SOURCE_AUTHORITY,
                           ("practitioner", "Practitioner & other-vendor references", ())):
        n = sum(1 for it in items if it["authority"] == rank)
        groups.append({"authority": rank, "label": label, "count": n})

    return {"total": len(items), "groups": groups, "items": items}


def api_set(cwd: Path, key: str, value, scope: str) -> dict:
    """Typed config write for the web UI. `value` arrives already JSON-typed
    (bool/int/list/str); validate via the schema, write to the scope, return a
    status dict. Same write path as cmd_set, minus the CLI printing."""
    if key not in CONFIG_SCHEMA:
        return {"ok": False, "error": f"unknown key: {key}"}
    if scope not in ("global", "repo"):
        return {"ok": False, "error": f"bad scope: {scope}"}
    raw = value if isinstance(value, str) else json.dumps(value)
    try:
        typed = _coerce(key, raw)
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    path = _scope_path(scope, cwd)
    merged = dict(_load_json(path))
    merged[key] = typed
    _save_json(path, merged)
    return {"ok": True, "key": key, "scope": scope,
            "value": typed, "resolved": _resolved_value(key, cwd)}


def api_action(cwd: Path, payload: dict) -> dict:
    """Web UI action dispatch: mastery-reset (rule_id), mastery-reset-all,
    reset-key (key, scope). Returns a status dict."""
    action = payload.get("action")
    if action == "mastery-reset":
        rid = payload.get("rule_id")
        if rid not in _rule_id_set():
            return {"ok": False, "error": f"unknown rule id: {rid}"}
        st = _reset_rule_state(_load_json(_global_state_path()), rid)
        _save_json(_global_state_path(), st)
        return {"ok": True, "action": action, "rule_id": rid}
    if action == "mastery-reset-all":
        st = _load_json(_global_state_path())
        for rid in _rule_id_set():
            st = _reset_rule_state(st, rid)
        _save_json(_global_state_path(), st)
        return {"ok": True, "action": action}
    if action == "reset-key":
        key, scope = payload.get("key"), payload.get("scope", "global")
        if key not in CONFIG_SCHEMA:
            return {"ok": False, "error": f"unknown key: {key}"}
        path = _scope_path(scope, cwd)
        existing = _load_json(path)
        if key in existing:
            del existing[key]
            _save_json(path, existing)
        return {"ok": True, "action": action, "key": key,
                "resolved": _resolved_value(key, cwd)}
    return {"ok": False, "error": f"unknown action: {action}"}


def cmd_dashboard(cwd: Path) -> int:
    """v0.44.0 — emit the consolidated dashboard JSON (the web UI's data
    source, also scriptable on its own)."""
    print(json.dumps(build_dashboard(cwd), indent=2))
    return 0


def cmd_library(cwd: Path, query: str | None, as_json: bool = False,
                k: int = 3, category: str | None = None,
                role: str | None = None) -> int:
    """v0.47 — look up the closest gold-standard template(s) from Anthropic's
    Claude Code Prompt Library snapshot for a task the user describes, or list
    the library's taxonomy when no query is given. Read-only, offline."""
    lib = _library.load()
    entries = lib.get("entries", [])
    if not entries:
        msg = ("prompt-library snapshot not found — run "
               "`scripts/gen-prompt-library.py` to fetch it.")
        print(json.dumps({"error": msg}) if as_json else msg,
              file=sys.stderr)
        return 1

    if category or role:
        picked = (_library.by_category(category) if category
                  else _library.by_role(role))
        label = f"category '{category}'" if category else f"role '{role}'"
        if as_json:
            print(json.dumps({"filter": label, "matches": picked,
                              "source_url": lib.get("source_url")}, indent=2,
                             ensure_ascii=False))
            return 0
        if not picked:
            print(f"No library templates for {label}.")
            return 0
        print(f"Prompt Library templates for {label} ({len(picked)}):\n")
        for e in picked:
            print(f"  [{e['cat']} · {e['sdlc']}]  {e['_filled']}")
        print(f"\nSource: {lib.get('source_url')} (vendored snapshot)")
        return 0

    if not query:
        # Taxonomy overview.
        cats: dict[str, int] = {}
        phases: dict[str, int] = {}
        for e in entries:
            cats[e.get("cat", "?")] = cats.get(e.get("cat", "?"), 0) + 1
            phases[e.get("sdlc", "?")] = phases.get(e.get("sdlc", "?"), 0) + 1
        if as_json:
            print(json.dumps({"count": len(entries), "categories": cats,
                              "phases": phases, "source_url": lib.get("source_url")},
                             indent=2))
            return 0
        print(f"Claude Code Prompt Library — {len(entries)} templates "
              f"(source: {lib.get('source_url')})")
        print("\n  By phase:    " + " · ".join(f"{k}({v})" for k, v in sorted(phases.items())))
        print("  By category: " + " · ".join(f"{k}({v})" for k, v in sorted(cats.items())))
        print("\n  Look one up:  config.py library \"review my auth changes\"")
        return 0

    matches = _library.match(query, k=k)
    if as_json:
        print(json.dumps({"query": query, "matches": matches,
                          "source_url": lib.get("source_url")}, indent=2,
                         ensure_ascii=False))
        return 0
    if not matches:
        print(f"No close library template for: «{query}»")
        return 0
    print(f"Closest library templates for: «{query}»\n")
    for e in matches:
        print(f"  [{e['cat']} · {e['sdlc']}]  (score {e['_score']})")
        print(f"    {e['_filled']}")
        if e.get("roles"):
            print(f"    roles: {', '.join(e['roles'])}")
        print()
    print(f"Source: {lib.get('source_url')} (vendored snapshot)")
    return 0


def cmd_model(cwd: Path, model: str | None, item: str | None,
              state: str | None, scope: str, dry_run: bool = False,
              as_json: bool = False) -> int:
    """v1.6.0 — the per-model switch, without hand-editing JSON.

    No arguments: show the model this session runs, what is switched off for
    it and why, and the model_rules tables. With arguments: set one entry.
    `item` is a rule or tip id, or `*` for the whole catalog; `state` is
    on | off | clear.
    """
    cfg = _analyzer.resolve_config(cwd)
    if model is None:
        running = _analyzer.resolve_model(cfg, cwd)
        gated = _analyzer.gated_out(cfg, running) if running else {}
        tables = {s: _load_json(_scope_path(s, cwd)).get("model_rules") or {}
                  for s in ("global", "repo")}
        if as_json:
            print(json.dumps({"model": running, "coach_off":
                              _analyzer.coach_off_for_model(cfg, running),
                              "gated": gated, "model_rules": tables}, indent=2))
            return 0
        print(f"prompt-coach — per-model switch")
        print(f"  Model this session: {running or 'unknown (no transcript yet)'}")
        if running and _analyzer.coach_off_for_model(cfg, running):
            print("  The coach is switched OFF for this model.")
        elif gated:
            print(f"  Switched off here ({len(gated)}):")
            for rid, why in sorted(gated.items()):
                print(f"    ⊘ {rid} — {why}")
        else:
            print("  Nothing is switched off for this model.")
        for s, table in tables.items():
            if table:
                print(f"  model_rules ({s}): {json.dumps(table)}")
        print()
        print("  Change it:  config model <model> <rule-id | *> on|off|clear")
        print("  e.g.        config model fable '*' off        (coach off on Fable)")
        print("              config model opus-5-5 no-verify-loop on")
        return 0

    if item is None or state not in ("on", "off", "clear"):
        print("usage: config model <model> <rule-id | *> on|off|clear",
              file=sys.stderr)
        return 2
    known = {r.id for r in _analyzer.RULES} | {t.id for t in _analyzer.TIPS}
    if item != "*" and item not in known:
        print(f"unknown rule or tip id: {item}", file=sys.stderr)
        return 2
    key = _analyzer.model_key(model)
    if not key or key == "*":
        print("name a model, e.g. fable, opus-5-5, claude-sonnet-5",
              file=sys.stderr)
        return 2
    path = _scope_path(scope, cwd)
    existing = _load_json(path)
    table = dict(existing.get("model_rules") or {})
    entry = dict(table.get(key) or {})
    if state == "clear":
        entry.pop(item, None)
    else:
        entry[item] = state
    if entry:
        table[key] = entry
    else:
        table.pop(key, None)
    what = "every rule and tip" if item == "*" else item
    verb = {"on": "on", "off": "off", "clear": "back to the shipped default"}[state]
    if dry_run:
        print(f"[dry-run] would set {what} {verb} for {key}* in {scope} ({path})")
        return 0
    merged = dict(existing)
    if table:
        merged["model_rules"] = table
    else:
        merged.pop("model_rules", None)
    _save_json(path, merged)
    print(f"{what} is {verb} for models starting {key} ({scope} config: {path})")
    return 0


def _main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="config", description=__doc__)
    p.add_argument("--scope", choices=["global", "repo"], default="global")
    p.add_argument("--cwd", default=None,
                   help="override cwd (for repo-scoped resolution)")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--json", action="store_true", dest="as_json")
    sub = p.add_subparsers(dest="verb")
    sub.required = False  # default to 'show'

    sub.add_parser("show").add_argument("category", nargs="?", default=None)
    s_model = sub.add_parser("model")
    s_model.add_argument("model", nargs="?", default=None)
    s_model.add_argument("item", nargs="?", default=None)
    s_model.add_argument("state", nargs="?", default=None)
    sub.add_parser("get").add_argument("key")
    sub.add_parser("describe").add_argument("key")
    sub.add_parser("options").add_argument("key")
    s = sub.add_parser("set"); s.add_argument("key"); s.add_argument("value")
    sub.add_parser("reset").add_argument("key")
    sub.add_parser("reset-all")
    sub.add_parser("diff")
    sub.add_parser("export")
    sub.add_parser("mastery")
    sub.add_parser("mastery-reset").add_argument("rule_id")
    sub.add_parser("mastery-reset-all")
    sub.add_parser("acceptance")
    sub.add_parser("dashboard")
    s_sources = sub.add_parser("sources")
    s_sources.add_argument("rule_id", nargs="?", default=None)
    s_sources.add_argument("--open", dest="open_browser", action="store_true",
                           help="open the rule's doc URL(s) in a browser")
    s_paths = sub.add_parser("paths")
    s_paths.add_argument("--open", dest="open_browser", action="store_true",
                         help="open the skill folder + docs in a file browser")
    s_analyze = sub.add_parser("analyze")
    s_analyze.add_argument("text", nargs="?", default=None,
                           help="a prompt to analyze against the full catalog")
    s_analyze.add_argument("--last", dest="last_n", type=int, default=None,
                           help="instead analyze the last N logged prompts")
    s_library = sub.add_parser("library")
    s_library.add_argument("query", nargs="?", default=None,
                           help="task to match against the prompt-library snapshot")
    s_library.add_argument("-k", dest="k", type=int, default=3,
                           help="how many matches to return (default 3)")
    s_library.add_argument("--category", default=None,
                           help="list all templates in a category (e.g. Review)")
    s_library.add_argument("--role", default=None,
                           help="list all templates tagged with an org role (e.g. security)")

    args = p.parse_args(argv)
    cwd = Path(args.cwd) if args.cwd else Path.cwd()
    verb = args.verb or "show"

    if verb == "show":
        return cmd_show(cwd, getattr(args, "category", None), args.as_json)
    if verb == "get":
        return cmd_get(cwd, args.key, args.as_json)
    if verb == "model":
        return cmd_model(cwd, args.model, args.item, args.state, args.scope,
                         args.dry_run, args.as_json)
    if verb == "describe":
        return cmd_describe(cwd, args.key, args.as_json)
    if verb == "set":
        return cmd_set(cwd, args.key, args.value, args.scope, args.dry_run)
    if verb == "reset":
        return cmd_reset(cwd, args.key, args.scope, args.dry_run)
    if verb == "reset-all":
        return cmd_reset_all(cwd, args.scope, args.dry_run)
    if verb == "diff":
        return cmd_diff(cwd, args.as_json)
    if verb == "export":
        return cmd_export(cwd, args.as_json)
    if verb == "options":
        return cmd_options(cwd, args.key, args.as_json)
    if verb == "mastery":
        return cmd_mastery(cwd, args.as_json)
    if verb == "mastery-reset":
        return cmd_mastery_reset(cwd, args.rule_id, args.dry_run)
    if verb == "mastery-reset-all":
        return cmd_mastery_reset_all(cwd, args.dry_run)
    if verb == "acceptance":
        return cmd_acceptance(cwd, args.as_json)
    if verb == "dashboard":
        return cmd_dashboard(cwd)
    if verb == "sources":
        return cmd_sources(cwd, args.rule_id, args.as_json,
                           getattr(args, "open_browser", False))
    if verb == "paths":
        return cmd_paths(cwd, args.as_json,
                         getattr(args, "open_browser", False))
    if verb == "analyze":
        return cmd_analyze(cwd, args.text, getattr(args, "last_n", None),
                           args.as_json)
    if verb == "library":
        return cmd_library(cwd, getattr(args, "query", None), args.as_json,
                           getattr(args, "k", 3),
                           getattr(args, "category", None),
                           getattr(args, "role", None))
    print(f"unknown verb: {verb}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
