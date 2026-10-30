# Per-model gate (v1.4+)

A prompting rule is advice about a *model*, and models move. A rule that was
sound guidance for one model can become redundant on the next — or worse, can
teach a habit the newer model already overdoes.

Rules **and tips** carry lists of model ids, and the gate runs both ways:

- `obsolete_on` — advice this model has made redundant or harmful. Suppressed.
- `applies_only_on` — advice that is *only* correct on certain models. Inert
  everywhere else.

Both directions are needed because drift runs both ways. A behaviour a model
grew is as real as one it lost, and "don't ask this model to double-check
itself" is advice that would be actively wrong to give someone on Opus 4.8.

## Tips are gated too

A tip is the same advice in a friendlier voice, so a gate that stops the rule
and leaves the tip is not a gate at all. `tip-verify-loop` and
`tip-chain-of-thought` mirror two of the carved rules and are gated with them.

Tips carry their **own** gate fields rather than inheriting from a paired
rule. The `_TIP_ON_MASTERY` pairing is a *learning sequence* — master a
fundamental, unlock an advanced technique — not a claim that the two teach the
same thing. `tip-verify-loop` is unlocked by `no-definition-of-done`, a rule
with no verification content at all, so deriving the gate through that map
would have gated the wrong tip.

Both tip paths are covered: the on-topic matcher and the graduation-unlock
path, which never consults the tip's own heuristic and so needs the gate
applied independently.

## What's carved out, and why

Three rules are suppressed on Claude Opus 5 and Opus 5.5:

| Rule | Why it's off |
|---|---|
| `no-verify-loop` | Opus 5 verifies its own work unprompted. Instructions telling it to verify cause over-verification with no capability gain; Anthropic's migration guidance calls removing them "a delete, not a rewrite". |
| `no-chain-of-thought` | Extended thinking is on by default, so the reasoning already happens. Asking for it *in the response* only converts silent thinking into narration — and over-narration is already the behaviour this model needs tuned down. |
| `no-agents-for-parallel-lookup` | Opus 5 reaches for subagents more readily than Opus 4.8 did, which reverses the rule's premise. The two-or-three lookups it fires on are the exact case the guidance names as *not* worth a subagent: work finishable in a handful of tool calls. |

The shape is the one Anthropic's Opus 5 guidance explicitly asks for — on
self-check instructions it notes this "inverts a standard prompting best
practice … so a prompt library that applies it uniformly needs a carve-out for
this model rather than a global rule."

Local evidence agrees on the first: `no-verify-loop` is the noisiest rule in
the eval set, 10 rows at 0.00 precision.

## Rules that exist only because of a model (v1.5+)

The gate's other direction. Two rules carry `applies_only_on=OPUS_5` and are
inert on every other model, because on those models their advice would be
wrong:

| Rule | What it catches |
|---|---|
| `self-check-request` | The user asking the model to double-check or re-verify its own work. Opus 5 guidance calls this an inversion of standard practice: the model already verifies, so the phrasing buys work, not correctness. On Opus 4.8 the same ask is good prompting. |
| `subagent-for-verification` | The user asking for a subagent whose job is checking work done in this session. *"Do NOT use subagents for … review, verification, or to double check your work. Verification belongs in your main agent loop."* |

Two more (v1.6) come from the Opus 5.5 guidance:

| Rule | Gated to | What it catches |
|---|---|---|
| `think-less-prompt` | Opus 5.5, Fable 5 / 5.1, Mythos 5.1 | The user asking the model to think less or not to overthink. Thinking cannot be switched off on these models, and the guidance says to "lower the effort level before adding 'think less' instructions": effort cuts thinking, cost and latency more reliably than prompting. The coach answers briefly and points at `/effort low`. |
| `vague-style-avoid` | Opus 5.5 | A design ask that says "not generic" or "not AI-looking" without naming what to avoid. Asked for frontend work without design direction, Opus 5.5 falls back on a few default styles, and "a general instruction such as 'avoid a generic AI look' mostly swaps one default for another". Naming the patterns is what works. |

Neither fired on 10,646 real prompts from this machine's logs. That is the
calibration result: no false positives, and also no evidence yet of how often
they help.

A third rule from the same guidance, `severity-filter-recall`, is **not**
gated: a review ask capped to "only critical issues" depresses measured recall,
and the guidance notes this is unchanged from 4.7 onward.

`subagent-for-verification` is narrower than it looks. It needs a spawn verb
*and* an object that is work already done here. A fresh reviewer over a large
fanned-out result set is the writer-verifier pattern the same guidance
endorses, and verifying an external artifact is not self-check at all — both
stay quiet.

## Opus 5.5

Opus 5.5 carries the same gate as Opus 5, and it is listed by name — it is not
caught by a prefix. Until 1.5.1 the gate was the bare prefix `claude-opus-5`,
which matched Opus 5.5 by accident of spelling. The outcome was right; the
reason was luck, and the same prefix would have applied the gate unexamined to
any later model with a similar id.

The evidence for listing it:

- Anthropic's Opus 5.5 migration guidance is written as a layer *on top of* the
  Opus 5 guidance, so the same prompt re-tuning applies: no verification
  scaffolding, no "delegate more".
- Thinking cannot be switched off on Opus 5.5 at all, and the guidance says to
  remove instructions that stood in for thinking. A prompt that pushes the
  model to reproduce its reasoning in the response can be *declined*. That
  makes `no-chain-of-thought` — "think it through in your response" — more
  wrong here than on Opus 5, not less.

Re-checked on 2026-10-29 against the current Opus 5.5 guidance. It says the
Opus 5 prompting patterns "remain a reasonable starting point" and asks for
Opus 5-specific instructions to be re-tested rather than dropped, so the gate
is unchanged. What it adds is two new prompt-level shifts, which became the two
v1.6 rules above.

## Fable (v1.6)

Fable 5, Fable 5.1 and Mythos 5.1 (the same model as Fable 5.1, per the
guidance) are listed by name in `FABLE`. They do **not** inherit the Opus gate,
because their guidance runs the other way on two of the three points:

| Item | On Fable | Why |
|---|---|---|
| `no-chain-of-thought`, `tip-chain-of-thought` | **off** | Thinking is always on and the raw chain of thought is never returned. Asking for the reasoning in the reply buys narration, as on Opus 5. |
| `no-verify-loop`, `tip-verify-loop` | on | "Make self-verification explicit. For long-running builds, instruct it to establish and run its own checking harness." |
| `no-agents-for-parallel-lookup` | on | "Instead of suppressing delegation (a common prior-model guardrail), use sub-agents frequently." |
| `self-check-request`, `subagent-for-verification` | off (Opus only) | "Separate fresh-context verifier sub-agents tend to outperform self-critique." Telling a Fable user not to use a verifier subagent would be wrong advice. |
| `think-less-prompt` | on | Thinking is always on, so effort is the lever, as on Opus 5.5. |

Other Fable guidance was checked and needs no rule change: "give the reason,
not just the request" is what `implicit-goal` already teaches, and "state
boundaries explicitly" is `missing-guardrails`. The guidance against
anti-formatting language is about system prompts, not a user's one-off "no
bullets", so no rule was added for it.

`claude-fable-6` or `claude-mythos-5` are not gated until someone lists them
with evidence.

## What is deliberately kept

`no-adversarial-check` and `workflow-fanout-no-verify` look similar and are
**not** carved out. They ask for a *separate reviewer with its own context*,
which is the writer-verifier split the same guidance endorses — not the
self-check it warns against. The distinction is "don't tell one agent to
double-check itself", not "don't verify".

`no-workflow-for-fanout` is also kept. It requires a fan-out phrase *and* a
count of five or more items, which is the "genuinely independent and
parallelizable" case the guidance still endorses delegating.

## How it behaves

- **Per-model, not a deletion.** On Opus 4.8, Sonnet, Haiku and any
  unrecognized model, the full catalog still runs.
- **Models are matched by name, not by prefix.** A gate entry matches that
  model's id and its routing variants — a bracketed context tag
  (`claude-opus-5[1m]`), a dated snapshot (`claude-opus-5-20260115`), a
  routing suffix (`-fast`, `-200k`) — and nothing else. `claude-opus-5-9`
  would be a different model and is not gated until it is listed.
- **Fail-safe.** The model is read from the transcript's most recent assistant
  turn — the only place the running model is stated, since the
  `UserPromptSubmit` payload doesn't carry it and an env var would report the
  CLI default rather than what `/model` switched to. When it can't be
  determined the carve-out does nothing, so an unknown model can only ever
  leave behaviour exactly as it was.
- **Suppressed before the status machinery**, so a carved rule neither fires
  nor accrues a clean streak. Calling a rule "mastered" when it never got to
  evaluate would be a lie about the evidence.

## Config and inspection

- `model_rules` — **the per-model switch.** A model-id prefix maps to a table
  of ids and `"on"` / `"off"`:

  ```json
  {
    "model_rules": {
      "claude-opus-5":      { "no-verify-loop": "on" },
      "claude-opus-5-2026": { "tip-verify-loop": "off" }
    }
  }
  ```

  This table, unlike the shipped gates, IS matched by prefix — it is your
  own, and a short key such as `claude-opus-5` is a convenient way to cover
  Opus 5 and 5.5 together. A longer key (`claude-opus-5-5`) overrides it.

  The id `*` stands for every rule and tip (v1.6). `"*": "off"` switches the
  coach off for that model: the hook logs `skipped:model-off` and analyzes
  nothing, so no mastery is earned or lost. `"*": "on"` ignores every shipped
  gate on that model. A named id beats `*`, so
  `{"*": "off", "vague-reference": "on"}` runs that one rule only.

  The easy way to set it is the `model` command, which takes a model the way
  you would say it:

  ```bash
  config.py model                                   # what is off on this model, and why
  config.py --scope global model fable '*' off      # coach off on every Fable model
  config.py --scope global model opus-5-5 no-verify-loop on
  config.py --scope global model fable '*' clear    # back to the shipped default
  ```

  `fable` becomes the prefix `claude-fable`, and `Opus 5.5` becomes
  `claude-opus-5-5`.

  `"on"` forces an item back on for that model, overriding a shipped gate;
  `"off"` silences one the shipped gate leaves on. Longest matching prefix
  wins, so a pin for one build beats a family-wide entry. This is the escape
  hatch in both directions — the shipped gates encode what published guidance
  says, and a user's own measurements on their own workload outrank them.
- `model_carveout: false` — evaluate everything regardless of model.
- `model_override: "<model-id>"` — pin the id instead of reading the
  transcript. For tests, and for a harness whose transcript the coach can't
  see.
- `/prompt-coach:config mastery` lists what is switched off and why.

## Other clients

The model is read from the transcript's last assistant turn. Codex rollout
records carry no Claude model id, so `detect_model` returns `""` there and the
gate is a no-op: **a Codex session gets the full catalog.** That is the right
outcome — Codex's default model is not Opus 5, so Opus 5 gates shouldn't apply
— but it is reached by the fail-safe rather than by knowing. The coach cannot
currently tell "Codex on another vendor's model" from "Claude session, first
prompt, no transcript yet"; both get everything. Gating rules for a non-Claude
model would need that model's id plumbed through the Codex normalizer first,
plus behavioural evidence for it of the kind Anthropic publishes for its own.

## Adding a carve-out

Set `obsolete_on` and `obsolete_why` on the `Rule`. Both are required — the
harness fails a rule that carries a carve-out with no rationale, because a
suppression nobody can argue with is one nobody can re-litigate when the next
model lands.

Keep the `OPUS_5`-style model lists narrow, and add a model by name. Every rule carved out here is
carved out on published guidance about *that specific model*. Widening a
carve-out to a whole model generation without equivalent per-model evidence is
how a carve-out turns into a blind spot.
