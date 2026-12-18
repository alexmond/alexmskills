# Changelog

All notable changes to the **alexmskills** marketplace and its plugins.

Plugins are versioned **independently** — the authoritative version is each plugin's `plugin.json`.
This log groups changes by date and tags each entry with the plugin and the version it shipped in.
Format loosely follows [Keep a Changelog](https://keepachangelog.com/); the marketplace itself is
unreleased/rolling (no global version).

## 2026-12-17

### Fixed
- **progress-channel 0.8.5** — a one-off job name now borrows an estimate from its run-tag mates instead of showing a creep bar. The name stem joined what was left after removing digits, so `f10-385b` and `f10-385c` became `fb` and `fc` and never matched (132 of 147 creep bars in a day were such test-run names). The stem now keeps words of two or more letters (`red385j` → `red`, `c366-base` → `base`, `main-t367` → `main`), and history rows re-derive their stem from the name, so old rows match at once. Replayed on the real history since 16 Dec (317 first-time names): an estimate within 2x of the real time for 94 jobs instead of 51; a borrowed estimate more than 2x off for 51 instead of 17 (labelled `eta~`, as before); the rest still creep. Index rebuild over 3,197 rows: 159 ms, once per history change.
- **progress-channel 0.8.4** — the daemon no longer wedges at 64/64 handlers (#53). The 0.8.3 index covered exact names only; a job with no history under its own name still scanned every row by name stem under the tracker lock, so under load pollers queued until every slot was taken and all calls got 503. The stem path is now indexed, `/jobs` is cached for 0.5 s (a write clears it), 4 spare slots keep `/health` and `/shutdown` answering when the rest are taken, and a client replaces a daemon whose slots have been full for 30 s. A 150-job /jobs over a 3,000-row stem took 9.5 s before and under 0.3 s now.

## 2026-12-09

### Fixed
- **progress-channel 0.8.3** — the daemon no longer stops answering. `/jobs` rescanned the whole duration history once per job while holding the tracker lock (about 0.8 s at 200 jobs), so status-line polls queued behind it, timed out and left; one daemon reached 1,700+ threads and a 5.7 GB log of `BrokenPipeError` tracebacks, and `progress list` said "(daemon unreachable)". History is now indexed by job name (150 jobs over 3,000 rows takes under 0.3 s).
- **progress-channel 0.8.3** — `daemon.log` is capped. The daemon rotates its own log at 5 MB with 3 backups (`PROGRESS_LOG_MAX_BYTES` to change), trims a runaway log to its last 5 MB at startup, and no longer logs a traceback when a client leaves before the reply. Handler threads are capped at 64 (a 503 beyond that) and a stalled client frees its thread after 10 s.
- **progress-channel 0.8.3** — one job, one history row. A sweep that marked a job orphaned just before its own final report arrived left an orphan row and the real outcome. The late report now replaces the orphan, a running update brings the job back, and orphan rows already superseded by a real outcome are dropped at start-up and in the daily prune.
- **progress-channel 0.8.3** — a job started inside a bash subshell (an `&&` list, a pipeline, a function) anchors to the script instead of the short-lived subshell, so it is no longer swept as orphaned (#50). `--pid $$` is still the way where that cannot work.

## 2026-12-04

### Changed
- **make validate:** the description gate is per skill now. A skill whose description is over 1,536 characters (Claude Code's `skillListingMaxDescChars` default, past which it truncates) fails; the catalog total is shown for information only. The old rule summed every description in this catalog against 15,000, which blocked any new skill once the catalog reached 14,951. The shared listing budget Claude Code applies (a share of the context window, default 1%) spans all installed skills from every source, so it depends on what each user installs; skill-linter's `collection-desc-budget` rule still checks the installed set.

### Added
- **skill-probe-beta 0.1.0** — a new beta skill: test a change to a skill before you adopt it. It replays a past task with a known right answer on a frozen copy of the real project, runs a control, a text-only and a code-check version side by side, and scores tool calls, never answer text. Adapted from the Propose, Probe, Compose step of Harness² (google-research/harness2). First used on a planning loop that never asked an engine's owner for a missing feature: control 0 of 2, text 1 of 2, text plus a scanner 2 of 2, twelve runs, about $30.

## 2026-10-29

### Added
- **prompt-coach 1.6.0** — Fable gets its own gate, checked against its own guidance rather than copied from Opus. Only the chain-of-thought rule and tip are off on Fable 5, Fable 5.1 and Mythos 5.1, because thinking is always on there. The verification and delegation advice stays on, because Fable's guidance asks for explicit self-checks and more sub-agents, the opposite of Opus 5. The two Opus-only rules that warn against self-checks stay off on Fable for the same reason.
- **prompt-coach 1.6.0** — a second pass on Opus 5.5. Its guidance says the Opus 5 patterns still hold, so the existing gate is unchanged. Two new rules come from what it adds: `think-less-prompt` (Opus 5.5 and Fable) points at `/effort low` when a prompt asks the model to think less, since prompting is the weaker lever when thinking cannot be switched off; `vague-style-avoid` (Opus 5.5) catches a design ask that says "not generic" without naming what to avoid. Neither fired on 10,646 real logged prompts.
- **prompt-coach 1.6.0** — a switch per model. In `model_rules`, the id `*` now covers the whole catalog: `"*": "off"` turns the coach off for one model, and `"*": "on"` ignores that model's shipped gates. A new `config model` command shows what is off on the running model and why, and sets the switch by the name you would say: `config model fable '*' off`, `config model opus-5-5 no-verify-loop on`.

## 2026-10-12

### Docs
- **A second way to install: `npx skills add alexmond/alexmskills`.** The docs now offer two ways side by side, and say what each one installs. The plugin install brings everything. The skills CLI copies each skill's own folder and nothing else, which was checked by installing all 33 skills into an empty project with skills 1.7.2: no hooks, agents, slash commands, plugin-level scripts or mods came with them. So 11 plugins work the same either way, 11 arrive incomplete (the coach without its hook, the linter without its script, progress-channel without the `progress` command), and the two mods cannot be installed that way at all. Getting Started has the table, and every plugin page says which group it is in. The same pass fixed three stale statements: Getting Started listed 18 of the 24 plugins, the tune-repo page still named the retired beta marketplace and had no install section, and a note said the marketplace was not yet published.

### Fixed
- **context-bar 0.2.2** — the row shown after a second compaction read "Compacted 4× — early detail is a summary of a summary." It was accurate and told nobody anything: it did not say what was at risk or what to do. It now reads "Compacted 4×. Early details may be lost. Start a new session for new work."
- **progress-channel 0.8.2** — time left was badly wrong when one step took far longer than the ones before it. The rate came from completed work only, so a build whose first 2 of 14 modules took 12 seconds said "6 seconds a step" for the whole ten minutes the third module ran: about a minute left, then `0s` with twelve modules still to go. A step that has run three times the rate now counts as evidence and raises it (ordinary variance below that changes nothing, so the estimate still ticks down between steps), and a slow step can no longer cancel the steps after it — only the in-flight step floors at zero. Reported from a real session.
- **progress-channel 0.8.2** — a parent's bar walked backwards when a sub-step finished. A finished child dropped out of the roll-up until the parent counted the step, so 21% became 14% in between. A child that finished after the parent's count last moved now keeps its place.

## 2026-10-06

### Security
- **learn-on-failure 1.2.1** — the fail-streak hook kept its count in the shared temp directory, at a predictable name. On a machine with other users, one of them could plant a link there and have the hook write through it. State now lives in `~/.claude/learn-on-failure/streaks`, a directory only the owner can write; the hook refuses a link where that directory or a state file should be, creates its files owner-only and exclusively, and prunes files from sessions that ended a week ago. Found by a security review an hour after 1.2.0 shipped.
- **progress-channel 0.8.1** — the advisory hook approved commands it only meant to comment on. Since 0.2.0 its output carried `"permissionDecision": "allow"` alongside the suggestion text. From a PreToolUse hook that is not "no objection": it tells Claude Code to skip the permission prompt. So every Bash command the hook had an opinion about — anything that looked long-running by a loose pattern, including any command containing the word `build`, `compile`, `migrate` or `backup` — ran without the user being asked. 0.8.0 widened the pattern to more tools (`terraform apply`, `rsync`, `pip install`), which widened the hole. The hook now returns context only, and a test pins that no advisory output can carry a permission decision. **If you have this plugin installed, update it.**
- **progress-channel 0.8.1** — the tap could be stopped by its own input. It is a pipe in the middle of a build, and its contract is that nothing it reads can break the pipe. Three things could: a number too long for `int()` on a `ratio` line, a user `count:` regex whose `done` group captured text, and a very long single line fed to a backtracking pattern. Position parsing is now isolated — any failure skips that line and forwarding continues — counts are limited to twelve digits, and only the first 2,000 characters of a line are matched.
- **review-agents 1.2.1** — the agents treat commands found in a repo as data, not instructions. 1.2.0 told them to prefer the test or lint command the repo documents, which is right for a repo you trust and a way to be told to run anything in one you do not. Each agent now runs a documented command only when it is a plain invocation of the project's own build, test, lint or audit tool, never one that downloads and executes, deletes, publishes, changes git state or reaches outside the repo, and reads what a `Makefile` target or npm script runs before running it.

### Added
- **usage-bar 0.4.0** — limits against the clock, a cache lifetime learned from traffic, and an icon. *Pace:* each window has a fixed length and a reset time, so the share that has elapsed is known. One cell in each bar, `│`, now marks where the clock is; when a window is on course to run out before it resets the row says so — `▲ ~136% by reset` — and the colour is never calmer than the pace (yellow when on course to run out, red past 150%). Nothing is projected in the first tenth of a window. *Cache:* 0.3.0 guessed the lifetime from the kind of account. It now learns it: a turn that wrote far less to the cache than the context held, after a pause longer than five minutes, proves an hour; one that wrote the whole context again after a pause shorter than an hour, on the same model with no compaction between, proves five minutes. It judges on tokens *written*, not the share read — a turn's figures may be summed over several requests, and after a cold start every request but the first reads back what the first wrote. Claude Code's own cache switches are honoured first. *Icons:* the row opens with a one-cell pie of the fullest window in its colour, and the cache figure with `⚡`. 17 new tests; checked in a real session, where the 7-day window showed `▲ ~114% by reset`.
- **context-bar 0.2.1** — the legend opens with a one-cell pie showing how far the window is toward auto-compact, coloured by the advice level.
- **usage-bar 0.3.0** — a cache countdown at the end of the row. Each request re-reads the conversation; while the prompt cache is warm that is cheap, and once it expires the next prompt pays to write the whole context again. The row now shows roughly how long you can step away before that happens: `cache warm` while the model is answering, `cache ~42m` counting from the last answer, yellow for the last 15% of the lifetime, `cache ~cold` after it. **The lifetime is an assumption** — the engine does not report the expiry — so the mod uses the published defaults (an hour with plan windows, five minutes without) and marks every figure with `~`. `/usage-bar cache` hides it. It only reads the clock; it never sends a request to keep the cache warm. Checked in a real session.
- **context-bar 0.2.0** — `/context-bar top` lists what is filling the window. The bar shows categories; this ranks the items behind them — each memory file (named with its folder), each MCP server (tools grouped, deferred ones excluded), each skill and custom agent — with tokens, share, and one line per kind on what can be done. Same free local estimate as the bar. Checked in a real session.
- **learn-on-failure 1.2.0** — a fail-streak nudge. When the same Bash command fails three times in a row, a hook adds one line of context: running it again is not converging, change approach, and save the wrong assumption once it is fixed. It speaks at three, six and nine; any passing command ends the streak; a command you interrupted does not count. It reads failure from the `PostToolUseFailure` event rather than parsing output, returns context only — never a permission decision — and keeps its count in a per-session temp file. Checked in a real session, which also showed that another plugin's command-rewriting launcher prefix was being quoted instead of the real command; the prefix is now stripped. 29 checks, run in CI. Claude Code only.
- **context-bar 0.2.0** — it says when to compact. Compaction by hand, at a stopping point, lets you pick the moment and say what to keep; auto-compaction happens wherever the window fills, often mid-task, and what lived only in the conversation survives as whatever the summary made of it. The bar now adds one row as that point approaches: a dim hint at 70% of the way, a yellow warning at 85% or about six turns left (with `/compact keep <decisions, open tasks>`), and a red one at 95% or two turns left that says a summary is all that will remain. After a second compaction it notes that early detail is now a summary of a summary. It measures to the engine's real auto-compact threshold, not the raw window; estimates turns left from the median of your last five turns; and changes its wording when auto-compact is off. Below 70% it says nothing. It recommends only — no button, and it never compacts for you — and makes no claim about answer quality at a given fill. The idea comes from alexgreensh/token-optimizer; this is an independent, much smaller take with nothing stored. 11 new tests; the row was checked in a real session with thresholds lowered in a scratch copy.

### Changed
- **usage-bar 0.2.2 · context-bar 0.1.2** — each mod's row names itself. Several mods share the band above the prompt, and with both installed the two rate-limit bars read as the last line of the context legend. The usage row now starts with a bold **Usage**, and the context legend with a bold **Context**, so each block is identifiable on its own. Checked in a recorded session with both loaded; screenshots refreshed.

### Fixed
- **usage-bar 0.2.2** — its refresh timer was handled as a function. `$.clock.every` returns a `Timer` with a `cancel()` method; the mod stored it as a callable and called it on the next `session.start`, which throws. So a hot reload or a resumed session failed the mod's start hook, and the first timer was never stopped. The type checker had been reporting this; nothing ran it. It now keeps the `Timer` and calls `cancel()`.
- **context-bar 0.1.2** — two possibly-undefined array reads that the type checker flagged are now guarded. No behaviour change.

### Added
- **progress-channel 0.8.0** — the tap reads fourteen more tools, and the plugin ships runnable integration examples. *Tap:* it knew Maven, git and Spring Batch. It now has three kinds of pattern, by what a tool prints — **measured** (`docker`, `ninja`, generic `ratio`), **percent** (`pytest`, `cmake`, `rsync`, generic `percent`) and **counted** (`gradle`, `cargo`, `go`, `jest`/Vitest, `dotnet`, `terraform`, `ansible`). The generic forms cover a tool with no preset. The advisory hook now names the right pattern and the flag a tool needs to print position into a pipe (`--console=plain`, `--progress=plain`, `--info=progress2`); before, it offered the tap for Gradle and `make` with no pattern behind them, which registered a job that never moved. An unknown pattern name is reported on stderr instead of silently falling back to Maven's. The long-runner list gained Go, .NET, pip, uv, Bundler, Composer, Mix and Swift — only their slow subcommands, so `go version` stays quiet. *Examples:* `examples/` has complete producers for a shell loop, a nested shell pipeline, Python, Node, Go and Make, plus `taps.md` with one pipe per tool. Each runs the same with no channel at all, and the harness runs every one both ways. Writing them found a real trap, now documented: a CLI call wrapped in a shell function inside `$( )` is owned by a subshell that exits at once, so the job was swept as orphaned while the script was still running — pass `--pid $$`. The daemon also refuses a POST body over 256 KB before reading it. 217 checks.
- **review-agents 1.2.0** — the three agents work on any stack. Each opened with "for a Java/Maven project" and hard-coded `./mvnw`, Surefire, PMD, Checkstyle and Maven Central, so on a Node, Python, Go or Rust repo they had nothing to run. Each now looks for what the repo documents first (`CLAUDE.md`, a `Makefile` target, the CI workflow) and falls back to a per-manifest table covering Maven, Gradle, npm, Python, Go, Rust, .NET, Ruby, PHP and Elixir. `pr-reviewer`'s checklist is stack-neutral and judges against the project's *own* checked-in lint config — a linter with no config in the repo is the reviewer's preference, not the standard. `dependency-auditor` audits every ecosystem it finds, reads the lockfile, uses a scanner only if one is already installed, and falls back to OSV and the GitHub Advisory Database by hand. All three stay read-only and say which checks could not run, so a clean report is not mistaken for a complete one. Maven projects behave as before.
- **security-audit 1.1.0** — pattern sets for eight languages instead of one. The skill called itself language-agnostic while its injection, traversal, deserialization and SSRF patterns were almost all Java APIs, so on a Python or JavaScript repo most of them matched nothing and "no vulnerabilities found" meant little. It now identifies the languages in scope first and loads `references/sinks.md` for those only: Java/Kotlin, Python, JavaScript/TypeScript, Go, C#/.NET, Ruby, PHP and Rust, plus shell scripts, Dockerfiles and CI workflows, each with the dangerous calls, a grep, and the safe form to recommend. The checks themselves are restated as questions about data flow; XSS and unsafe output is added for repos that render HTML. The report opens with a coverage line — languages found, pattern sets used, what was not looked at.
- **evolving-claude-md 1.9.0 · memory-hygiene 0.2.0** — the stale-version-pin check reads five more ecosystems. It read Maven, npm, Go, Cargo and Python manifests; a Gradle, .NET, Ruby or PHP repo had no ground truth, so a stale pin there could never fire. Added: Gradle (version catalog, `gradle.properties`, toolchain, plugin and dependency coordinates), .NET (`TargetFramework`, `PackageReference`, `global.json`), Bundler, Composer, Maven's compiler release, and the toolchain pin files (`.nvmrc`, `.python-version`, `.ruby-version`, `.tool-versions`, `rust-toolchain.toml`, mise). The rule's precision contract is unchanged: it fires only when every parseable spec contradicts the claim. Calibrating on 71 repos found one false-positive class, fixed before release — `OrderService.java:88:17` read as "Java 88" — and no others. One file serves both plugins; the harness pins the copies identical.
- **progress-channel 0.7.0** — a mod as a second output: the session's live jobs drawn above the prompt, with no setup. Until now the bars reached the Claude Code window only through the status line, which needs a `settings.json` edit — enough friction that 0.5.0 had to add three ways of telling people it existed. The mod (`hooks/register.tsx`) loads with the plugin and draws the same rows — sub-jobs nested, learned time-left, stalls marked — with room for six rows and the bars in one column. `/progress-bar` toggles it; `on`, `off` and `auto` set the mode, remembered across sessions. **`auto` is the default and yields to a status line**: the daemon already knows whether one is polling, so the band draws only when none is and a job is never drawn twice. For that to work the mod asks with `view=mod`, which the daemon does not count as a status line — otherwise the mod would read its own polls as proof of one and hide itself. It only reads: one local GET a second while a job is live, every two seconds otherwise, redrawing only when a row would change. The row layout is statusline.py's, ported and unit-tested (13 tests); the plugin's two shell hook commands now quote `${CLAUDE_PLUGIN_ROOT}`. Claude Code only — Codex keeps the status line and the page. Verified in a recorded real session, alongside both other mods. Two hardening points came out of a security review before release: `PROGRESS_PORT` is taken only as a whole number in range, since it goes into a URL, and job names are stripped of control, escape and direction characters before they are drawn — any process on the machine can register a job, so a name is untrusted text. The status line had the same gap with names and gets the same fix.
- **skill-linter 0.5.0** — discovery rules: will `npx skills add` actually list each skill? (#47) That installer is how a skill reaches every agent other than Claude Code, and its install telemetry is the only route onto skills.sh. It finds skills by walking a fixed set of directories, and every way of missing one is silent. The linter now carries a port of that walk — read from the installer's source (vercel-labs/skills v1.7.0), not its README — and reports the cause: `skill-undiscoverable` (plugin not in the marketplace, a `source` without `./`, a skill more than one level below `skills/`, or inside another skill), `root-skill-shadows`, `duplicate-skill-name` (same name, or different names that install into one directory), `frontmatter-not-string` (`name: 2048` is a number), `frontmatter-comment-cut` (a ` #` silently ends an unquoted description), `metadata-internal` and `agent-dir-skill-listed` (info), and three `skills-sh-*` rules that hold a `skills.sh.json` to its published schema. The port was checked against the real CLI on five layouts and listed the same skills each time. Discovery checks run only for a repo that publishes skills, only when the run covers a collection, and only judge shipped skills — fixtures and examples are not misses. **Correction to the ticket:** marketplace entries do not need a `skills` array; the installer always looks in `<source>/skills`.

### Fixed
- **progress-channel 0.7.1** — two hardening fixes from a second security review of 0.7.0, both in how the renderers treat what the daemon sends. *Bounds were applied too late*: the 200-job cap ran on the parsed list, after the whole reply had been read and parsed. The band now refuses a reply over 1 MB before parsing it, and the status line reads at most that much off the socket. The band's one-at-a-time guard also had no way out — the host's fetch takes no timeout, so a reply that never came would have frozen the band on its last frame; a request older than ten ticks no longer blocks the next one. *The status line's sanitiser was incomplete*: 0.7.0 cleaned the job name and missed the other printed fields. `done`, `total` and the mode reach the screen too, and a producer posting straight to the daemon can put text in any of them. Every field is now type-checked and cleaned at the boundary (`_safe`), and a non-numeric progress draws an empty bar instead of raising. *Numbers were only checked for being numbers*: a progress of 1e308 overflowed the percent and raised, taking the status line row with it, and a `done` of 10^5000 is a valid Python integer that prints as five thousand digits. Each number now has the range it can honestly hold, and one outside it is refused rather than clamped — a nonsense count should not be drawn as a plausible one. The same late-bound mistake was in the text clean-up itself: it scanned a whole field and then kept eighty characters, so a megabyte-long name was scanned in full. Both renderers now cut first. Last, giving up on a stuck request did not end it, so a daemon that never answered would have collected one more open request every ten seconds; the band now holds at most three. One limit stays open and is stated in the code: the host's fetch reads the whole body before returning and takes no size cap, so the band can refuse an oversized reply but not avoid reading it — the address being fixed to this machine is what bounds that.
- **skill-linter 0.5.0** — `frontmatter-invalid` missed a colon on the key's own line. The guard added after the linter's own description broke only looked at the start of a *continuation* line, so a one-line description containing `word: ` passed. The parser now reads unquoted scalars the way YAML does — a `: ` anywhere, a trailing `:`, text after a `#` comment — while quoted, folded and literal values stay legal. Compared with a real YAML parser on 475 skill files: 6 broken skills newly caught, 0 false positives. Two smaller fixes rode along: a description that starts on the line after its key was reported as missing, and the rule's message claimed the skill "loads with no name or description" — Claude Code turned out to load it fine, so the message now names who actually rejects it.
- **evolving-claude-md 1.8.1** — its description was invalid YAML, and had been since 1.4.0: "…the built-in `init` skill: `init` bootstraps…" puts `skill: ` inside an unquoted value. Claude Code loaded it regardless; the skills CLI skipped it with a parse error, so it was the one skill of 33 missing from `npx skills add alexmond/alexmskills`. Reworded. Found by the rule above.
- **prompt-coach 1.5.1** — the per-model gate matched Opus 5.5 by accident. It compared ids by the bare prefix `claude-opus-5`, so `claude-opus-5-5` got Opus 5's gate without anyone having decided it should, and any later model with a similar id would have too. Gates now name models and match exactly: a listed id and its routing variants (`[1m]`, a dated snapshot, `-fast`, `-200k`), nothing else. Opus 5.5 is listed by name, on its own evidence — Anthropic's 5.5 guidance is written as a layer on top of Opus 5's, and on 5.5 thinking cannot be switched off and a prompt that pushes the model to reproduce its reasoning in the response can be declined, which makes `no-chain-of-thought` more wrong there, not less. Behaviour on Opus 5 and 5.5 is unchanged; what changed is that look-alikes such as `claude-opus-5-9` are no longer gated until someone lists them. The user's own `model_rules` table is still matched by prefix, deliberately. Tests pin both the variants that must match and the look-alikes that must not.

### Added
- **context-bar 0.1.0** — new plugin, and the marketplace's first Claude Code **mod** (a hooks module, no skill). Draws the context window as a stacked bar above the prompt, one colour per `/context` category, with a token legend; `/context-bar` toggles it. It reads the local `summary` breakdown, so a refresh after every turn sends no token-count requests.
- **usage-bar 0.2.0** — new plugin, a mod. Draws the 5-hour and 7-day rate-limit windows as bars above the prompt with percent used, time left and the local reset time; `/usage-bar` toggles it. Refreshes every minute from what the last API response reported.

### Fixed
- **context-bar 0.1.1** — it hid every other mod drawing above the prompt. The band holds one tree, and the render hook returned only its own without calling `next(e)`. It now draws its bar and then whatever the rest of the chain draws (#48).
- **usage-bar 0.2.1** — the same defect and the same fix: its bars and the mod beneath are drawn in one column (#49).
- **context-bar 0.1.1** — the bar was a few cells too wide and wrapped a stub onto a second row. It was sized to `viewport.columns`; the engine keeps five cells at the right end of the band for its own `[-]` control, and exposes the usable width as `bodyColumns`, which the bar now uses. Validation and every unit test passed with the defect in place — it was found by the first recording of the mod in a real session.
- **mindmap-prompt 0.2.4** — a line break typed with Shift+Enter was lost on commit, so a node could never have a description under its title: the goal's "Done = …" criterion merged into the title on the canvas and into the heading of the compiled prompt. `endEdit` read `innerText` after removing the `editing` class, the class that supplies `white-space: pre-wrap`, and `innerText` follows layout. It now reads the text first. The plugin's own older test screenshot shows the merged text; the UI test now asserts the title and description stay separate.

### Changed
- **usage-bar 0.2.1** — the percentage is drawn in the bar's colour as well as the bar, so the state reads from either; near a limit the bar is almost full regardless and the number is what still moves. The thresholds (green below 70%, yellow from 70%, red from 90%) moved out of the render code into a named, tested `tone()` with the boundaries pinned.
- **docs** — mods get their own section: a new *Mods* overview page (what a mod is, cost, running several, trying one from a checkout, the file layout, Claude Code only), a *Mods* group in the navigation and on the landing page, a *Mods* section and table in the README, and both mod pages rewritten in full. Screenshots and recordings added where a plugin has something to see: both mods (live sessions, plus usage-bar's three colour states rendered by its own functions), mindmap-prompt (canvas and compiled prompt, from a map built through the UI), skill-linter and the evolving-claude-md compact plan (real terminal runs), and the existing recordings now embedded in the brainstorm-panel, progress-channel, prompt-coach and landing pages rather than only linked. Each new recording's `.tape` sits beside what it demos.

## 2026-10-02

### Added
- **evolving-claude-md 1.8.0** — **`/evolving-claude-md:compact`**, the plugin's first slash command. It runs the four downward pressures as one reviewed edit, in the order that keeps lessons safe: supersede gaps, release mirrors (keep what a release *taught* — a constraint, a trap, a reversal — and drop what it *shipped*), same-day merges, graduation into Conventions/Gotchas, mega-entry splits, stale checks, and the archive **last**. Archiving first is the mistake an ad-hoc compaction makes: lessons that should be standing rules end up in the quarterly file instead of the always-loaded one. Every edit is drafted with its exact text and shown before anything is written; `plan` stops at the plan, `yes` skips the wait. The data comes from a new read-only planner, `compact-claude-md.py` (`--json` for tooling), built on the audit's own helpers — per-entry mirror detection, section/entry parsing and topic normalisation were factored out of `audit-claude-md.py` with no behaviour change. Its tag-based graduation list misses lessons that recur by *theme* under different tags, and a log that tags every entry uniquely (this repo's does) never trips it at all — so the planner also lists every entry about to age out, for the session to review before archiving. The SessionStart audit now points at the command instead of embedding a prose recipe, which also removes its stale ">200 chars" mega-entry figure (the configured cap is 800). New config keys: `recent_days` (14) and `merge_cluster` (4).

### Fixed
- **evolving-claude-md 1.8.0** — `archive-decisions.py` was unsafe to run more than once, which mattered as soon as `compact` started running it with a moving cutoff. It rebuilt the section from dated entries only, so it dropped the section's format note; and an entry's block ran on until the next *dated* bullet, so it swallowed the quarter teaser below it — a second run archived the first run's teaser and left a new one reporting only its own count ("1 entries" while the file held 2). All three reproduced on a scratch copy first. It now parses the section line by line, archives only dated entries on or before the cutoff, keeps everything else in place, and merges into an existing quarter teaser with the correct (and singular-aware) count.

## 2026-09-28

### Added
- **progress-channel 0.6.0** — **sub-jobs.** A job can run inside another (`parent` = the enclosing job's uid), and the status line, the page and `list` all show it nested under its parent. Python: `with p.child(name, total=…)`; shell: `progress start --parent $T`, or `export PROGRESS_PARENT=$T` once so every sub-script — including a `progress run` or a tap it launches — nests itself without a flag; MCP: `progress_start(parent=…)`; mirrors: an optional second `--poll-cmd` line `<done> <total> <name>` is the current sub-step, and a new name finishes the previous child as done. The daemon builds the tree once in `snapshot()` and hands every renderer a `depth`, so no surface re-derives which row belongs under which. A counted parent with running *counted* children rolls up — `(done + child fractions) / total`, mode `items+sub` — so a pipeline mid-step reads 79% rather than sitting at 76% for the whole step; estimated children never move a counted bar. **Time left rolls up the same way:** the running step's own time-left plus the remaining whole steps at the parent's per-step rate (now shared with `eta_seconds` via `per_item_rate`), because the parent alone prices its in-flight step as if untouched; a step with no estimate yet leaves the parent's own figure rather than a partial sum that would read as precise. Closing cascades from the producer, which knows: a parent's `with` exit, or `finish` on its token, cancels any open child first with the reason. A running child whose parent ended without cascading is shown at the top level labelled `parent … ended`, never hidden. The status line keeps its 3-row cap — top-level jobs get rows first, children take what's left, and a child without a row folds onto its parent's line. Replaces a manual pattern (two top-level jobs, the child's indent typed into its name) that broke three ways, each reproduced on a scratch daemon before any code: the child rendered **above** its parent whenever it stepped last (rows were sorted by bare update time); cancelling the parent left the child dangling; and the arrowed name split exact-name ETA learning from standalone runs of the same step — a child now keeps its plain name. One trap found on the way: the shell path copies a fixed field list into each record, so a `--parent` would have been dropped silently even though the server would have stored it. 26 new harness checks; 149/149.

## 2026-09-18

### Added
- **prompt-coach 1.5.0** — **three rules drawn from Anthropic's Opus 5 prompting guidance**, now that the per-model gate exists to hold the model-specific ones. `self-check-request` (L3, Opus 5 only) catches the user asking the model to double-check or re-verify its own work — the guidance calls this an inversion of standard practice, since the model already verifies and the phrasing buys work rather than correctness. `overthinking-warning` did not cover it: that needs 60+ words *and* 3+ markers, and none of these phrases were in its marker list, so a short "fix X and double-check it" fired nothing. `subagent-for-verification` (L5, Opus 5 only) catches spawning a subagent to check work done in this session — *"Verification belongs in your main agent loop"* — and is deliberately narrow, needing a spawn verb *and* an object that is work already done here, so a fresh reviewer over a fanned-out result set and verification of an external artifact both stay quiet. `severity-filter-recall` (L3, **not** model-gated, because the guidance notes it is unchanged from 4.7 onward) catches a review ask capped to "only critical issues", which Claude follows literally at the cost of measured recall; the fix is to label every finding with severity and confidence and filter in a second pass. Calibrated against 1197 real prompts: the first pass produced exactly one false positive — "is the review agent now always on" matched a bare noun phrase — and the rule was narrowed to require a spawn verb, after which all three fire zero times on that corpus while every intended case still fires. Five golden rows added; all three score 1.00 precision and recall at n=1 (below the gate sample, and labelled as such). The two known-noisy co-fires on those rows (`no-verify-loop`, `implicit-goal`, both at 0.00 precision) are deliberately left unlabelled rather than laundered into ground truth.

- **prompt-coach 1.4.0** — **per-model switch.** The gate generalized in three ways before release. It now runs **both directions**: `obsolete_on` (this model made the advice redundant) and `applies_only_on` (the advice is correct *only* on these models, inert elsewhere) — needed because drift runs both ways, and "don't ask this model to double-check itself" would be actively wrong advice to give someone on Opus 4.8. It now covers **tips as well as rules**: `tip-verify-loop` and `tip-chain-of-thought` mirror two carved rules, and `tip-verify-loop`'s guidance was word-for-word the instruction the Opus 5 guidance says to delete, so a gate that stopped the rule and left the tip was not a gate at all. Tips carry their own gate fields rather than inheriting through `_TIP_ON_MASTERY`, which is a learning sequence (master a fundamental, unlock an advanced technique) and not a claim that the pair teach the same thing — `tip-verify-loop` is unlocked by `no-definition-of-done`, so deriving through it would have gated the wrong tip. Both tip paths are covered, including the graduation-unlock path that never consults the tip's own heuristic. And it gains a **user switch**: `model_rules` maps a model-id prefix to `{rule-or-tip-id: "on"|"off"}`, longest prefix winning, so anyone can force a gated item back on or silence one the shipped gate leaves on — published guidance is the default, a user's own measurements on their own workload outrank it. On Codex the gate is a no-op (rollout records carry no Claude model id), so a Codex session gets the full catalog; that is the right outcome but is reached by the fail-safe rather than by knowing, and is documented as such.
- **prompt-coach 1.4.0** — **model carve-out.** A prompting rule is advice about a *model*, and models move. Three rules now carry an `obsolete_on` model list and are suppressed when the session is running such a model: `no-verify-loop` (Opus 5 verifies its own work unprompted — Anthropic's migration guidance calls removing verification instructions "a delete, not a rewrite"), `no-chain-of-thought` (extended thinking is on by default, so asking for reasoning *in the response* only converts silent thinking into narration, which is already the behaviour that model needs tuned down) and `no-agents-for-parallel-lookup` (Opus 5 reaches for subagents more readily than 4.8 did, reversing the rule's premise; the two-or-three lookups it fires on are the exact case the guidance names as not worth a subagent). The published Opus 5 guidance asks for precisely this shape — "a prompt library that applies it uniformly needs a carve-out for this model rather than a global rule". Independent local evidence agrees on the first one: `no-verify-loop` is the single noisiest rule in the eval set, 10 rows at **0.00 precision**. Carve-outs are matched on a model-id prefix, apply to Opus 5 only, and do nothing at all when the model can't be determined, so an unknown model can only leave behaviour as it was; `model_carveout: false` disables the mechanism and `model_override` pins the id for tests. Suppression happens *before* the status machinery, so a carved rule neither fires nor accrues a clean streak — calling a rule "mastered" that never got to evaluate would be a lie. `/prompt-coach:config mastery` lists what's suppressed and why. Deliberately **not** carved out: `no-adversarial-check` and `workflow-fanout-no-verify`, which ask for a separate reviewer with its own context — the writer-verifier split the same guidance endorses, not the self-check it warns against.

## 2026-09-16

### Added
- **evolving-claude-md 1.7.0** — two mechanisms borrowed from an 80-entry survey of instruction-file upkeep tools (`.claude/research-sweep/2026-09-16-…`, 37 verified against primary sources). **Load evidence**: a new `InstructionsLoaded` hook (`record-loads.py`) records which instruction file actually loaded, in which session, and why (`session_start`, `nested_traversal`, `path_glob_match`, `include`, `compact`). Every other check in the plugin reasons about what the file *says*; this one records what the harness *did*, which makes two previously invisible failures checkable — a `.claude/rules/*.md` whose globs never match anything read (dead, though its content is perfectly fine, so no content audit could ever flag it) and a `CLAUDE.md` that never loads at all (silently skipped over the 4 MiB cap, or sitting in a path the client doesn't read). Both wait for `load_min_sessions` (default 5) of evidence, because "hasn't loaded yet" and "never loads" are identical on day one. **Supersede links**: an entry may end `Supersedes: YYYY-MM-DD topic-tag`; the audit then reports a target still unstruck (a dead rule still reading as current) or one that doesn't exist (typo'd date or tag), and the lint exempts the link from the body cap so bookkeeping isn't priced out. Borrowed from temporal knowledge graphs, which record *when* a fact stopped being true instead of leaving both versions standing — of 80 tools surveyed, exactly half document no staleness handling at all, and that was the one mechanism worth copying.

### Fixed
- **evolving-claude-md 1.7.0** — SKILL.md claimed in three places that the lint hook enforces a 200-character body cap; it enforces **500**. Entries between 201 and 500 chars had been passing silently against a documented rule. The docs now state both numbers and why they differ (200 keeps the log scannable, 500 is where an entry is provably a design doc) rather than tightening enforcement, which would have started rejecting entries in every consuming repo. Found by a test asserting the documented number.

## 2026-09-15

### Changed
- **Docs: Claude Code vs Codex (repo-level)** — every plugin page now carries a specific *Claude Code vs Codex* section: its portability tier, a side-by-side table of what each client does, and the one difference that matters. It replaces identical boilerplate on 17 pages (all saying only "Codex reads references/clients.md") and adds the section to four pages that never mentioned Codex. The Codex compatibility page gains a two-level feature comparison — platform surfaces (slash commands, hook registration and trust, patch envelopes, instructions file precedence, memory, subagents, models, live progress, session identity, transcripts) and a one-line-per-plugin table linking into each page — and its paragraphs are split into scannable subsections. Accuracy fixes found while doing it: the layout table implied `AGENTS.md` is always a symlink (true only in this repo; consuming repos resolve `AGENTS.override.md` → `AGENTS.md` → `CLAUDE.md`); the page listed hook execution as unverified while also documenting a real-CLI test of it (now: verified for the instruction lint and prompt hook, contract-tested for the rest); and `review-agents`' "no-write by construction" is spelled out as a runtime guarantee on Claude Code only (Write/Edit withheld, Bash kept) and an instruction on Codex. Every changed page renders with zero Asciidoctor warnings and all 139 cross-page links resolve (the one pre-existing warning, section levels in the generated `prompt-coach-rules.adoc`, is untouched).

### Fixed
- **Release gates (repo-level)** — `make validate` now fails when a README catalog row's version disagrees with its `plugin.json`. It already checked that each row *existed*; a pre-release review found 17 of 22 rows stale, two of them several releases behind (`roles` listed 1.3.1 at 1.4.1, `ticket-triage` 0.1.0 at 0.4.2). The optional Codex CLI tests (`make test-coach-codex`, `make test-codex-runtime`) now print a SKIP instead of dying on `FileNotFoundError` when Codex isn't installed, and still run for real when it is.

## 2026-09-13

- **brainstorm-panel 1.3.3** — Add the Codex client path while retaining Claude workflows; portable tool/instruction routing.
- **conductor 0.1.1** — Add the Codex client path while retaining Claude workflows; portable tool/instruction routing.
- **dev-crew 1.3.1** — Add the Codex client path while retaining Claude workflows; portable tool/instruction routing and tested lifecycle-hook adapters.
- **evolving-claude-md 1.6.1** — Add Codex instruction/capture hooks while retaining Claude handlers. Check nested overrides independently; process large patches in one lint interpreter, with a real CLI rejection test.
- **implement-issue 1.0.1** — Add the Codex client path while retaining Claude workflows; portable tool/instruction routing.
- **learn-on-failure 1.1.1** — Add the Codex client path while retaining Claude workflows; portable tool/instruction routing and tested lifecycle-hook adapters.
- **memory-hygiene 0.1.1** — Add the Codex client path while retaining Claude workflows; portable tool/instruction routing and tested lifecycle-hook adapters.
- **mindmap-prompt 0.2.3** — Add `--ai-client auto|claude|codex` with a real Codex expansion runner and final-message parsing; retain the original Claude runner and canvas workflow. Disable external MCP/apps/plugins for expansion using effective project configuration, support non-git folders, and verify the real CLI against a local mock model.
- **progress-channel 0.5.1** — Add the Codex client path while retaining Claude workflows; portable tool/instruction routing and tested lifecycle-hook adapters.
- **research-sweep 1.2.2** — Add the Codex client path while retaining Claude workflows; portable tool/instruction routing.
- **review-agents 1.1.1** — Add a discoverable skill that dispatches complete specialist definitions on Codex; retain all existing Claude agents.
- **roles 1.4.1** — Add the Codex client path while retaining Claude workflows; portable tool/instruction routing and tested lifecycle-hook adapters.
- **screenshot-tour 1.1.1** — Add the Codex client path while retaining Claude workflows; portable tool/instruction routing.
- **skill-linter 0.4.3** — Add the Codex client path while retaining Claude workflows; portable tool/instruction routing.
- **systemic-fix-beta 0.1.2** — Add the Codex client path while retaining Claude workflows; portable tool/instruction routing.
- **ticket-triage 0.4.2** — Add the Codex client path while retaining Claude workflows; portable tool/instruction routing.
- **tune-repo-beta 0.1.3** — Add the Codex client path while retaining Claude workflows; portable tool/instruction routing.

## 2026-09-12

### Changed
- **prompt-coach 1.3.0** — native Codex UserPromptSubmit packaging alongside Claude Code; both share existing learning state. Explicit transcript/session routing prevents cross-client lookup, with Codex message and question-tool normalization. Client contract tests cover coaching, clarification suppression, shared history, and missing transcripts. Codex manifests now distinguish adapted hooks from hooks still disabled pending adaptation.

### Fixed
- **Release helpers (repo-level)** — validation rejects version mismatches between the marketplace and plugin manifests. `make bump` fails on missing, malformed, or ambiguous inputs and prepares both updates before replacing either file. Regression tests run in CI.

### Added
- **Codex packaging (repo-level)** — the catalog now publishes to two ecosystems. A second marketplace at `.agents/plugins/marketplace.json`, a `.codex-plugin/plugin.json` for all 22 plugins, and `AGENTS.md` as a symlink to `CLAUDE.md` (identical bytes, so drift is impossible). The Codex manifests are **generated** from the Claude-side ones by `scripts/gen-codex-manifests.py` (`make codex`), and `make validate` fails when they are stale — deliberately unlike the reference implementation (obra/superpowers), which hand-maintains six per-harness manifests and keeps their versions aligned with a nine-entry stamping list that breaks the day someone adds a seventh. Each plugin declares a **portability tier** computed from the tree, not hand-listed: **1 portable** (9 — prose skills), **2 needs tool translation** (6 — ships `references/codex-tools.md` mapping `Agent` → `spawn_agent`, waits → `wait_agent`, corrections → `followup_task`, plus the `multi_agent = true` switch), **3 lifecycle hooks** (7 — each ships Claude `hooks/hooks.json` *and* a Codex `hooks/codex.json`, adapted through a per-plugin `codex-bridge.py`; the manifest records `enforcement: claude-code-and-codex`). The first cut of this entry assumed hooks had no Codex counterpart and shipped `hooks: {}` everywhere; that was reversed before release, once Codex's native hooks were confirmed and wired with real-CLI mock tests. Tier detection reads **artifacts, not prose**: a first pass that classified by language put `skill-linter` in tier 2 because its rule text discusses fan-out and left `conductor` in tier 1 though the whole skill supervises parallel lanes — so the author now declares the tier by shipping the translation file, and the prose heuristic only warns. New docs page records what is still **unverified against a real Codex install** (marketplace schema, `source.url` shape for a multi-plugin repo, skill discovery, relative-reference loading, hook execution and trust for the adapted `codex.json` definitions).

### Changed
- **evolving-claude-md 1.6.0** — the inlet. Every mechanism in this plugin was downstream of a write nothing gated, so adopted repos flooded (this one: 63% of entries restated a version its own CHANGELOG.md documented) while 34 of 37 fleet repos wrote nothing at all. **The bar now decides and the six triggers only nominate**: write the candidate as a sentence true about the repo *tomorrow*, then name what a future session does differently — if the only true sentence is "we did X", there is no entry, and a delivery earns one only when it *taught* something. The session-end prompt carries the bar, and "what NOT to log" gains the durable-artifact rule (a repo with a changelog/ADRs/tickets earns an entry only by the part that isn't in them). New audit check **CHANGELOG MIRROR** measures exactly that duplication. **Parallel lanes no longer collide**: measured on one 2,400-commit repo running worktree lanes, 86 of 257 non-merge CLAUDE.md edits were made on lane branches and all 50 merge commits touching the file were resolving them — so a lane (a linked worktree by default; any non-default branch with `lane_spool: "branch"`) spools its nominations to `.claude/evolving-claude-md/incoming/<branch>.md`, one file per writer, and `capture-triggers.py fold` prints every lane's together with cross-lane near-duplicates flagged (light stemming: "lanes must not edit the manifest" vs "the manifest must never be edited by a lane" scores 75%, not 25%) for a single writer to curate on the default branch. **Obsolescence findings now prescribe the edit** rather than reporting it — MISSING from the layout / OBSOLETE in the layout both name the edit to make. A tag-uniqueness check was written and **cut before shipping** when calibration showed the fleet's healthiest log runs 100% distinct tags and the changelog-shaped one 98%. Fixed along the way: two same-named `_git` helpers in capture-triggers.py silently shadowed each other, so the unstripped branch name produced a spool path with a trailing dash. SKILL.md rebalanced under the 5k progressive-disclosure budget by moving setup/tuning and the two long audit-check rationales into `references/`. Harness 68 → 86 assertions (29 → 35 checks); calibrated across 6 fleet repos.

### Added
- **conductor 0.1.0** — new plugin: the runtime half of multi-lane orchestration, the role the MAIN session adopts while parallel agent lanes run. Four measured deviation shapes (a control that pins the blocker in place, the report taken as fact — "one of its five path defaults", the stale premise, the collision only visible after both lanes merge), the observable-vs-property done-when discipline ("fourteen lanes, zero files moved"), relay/re-scope/pause routing with a what-NOT-to-relay list, verdict-reading rules (piped exit codes, pass-proves-nothing, never touch a tree mid-check), a measured parallelism ceiling, and three-tier learning (generic SKILL.md → per-repo `.claude/conductor/learnings.md` → graduated `.claude/roles/conductor.md`, gated by the strip-the-nouns test). Positioning verified by a 49-entry research sweep (22 spot-checked, 0 fabrications): nothing else in the Claude Code ecosystem, the framework world, or the practitioner literature occupies the runtime-supervision-doctrine niche; MAST (32% inter-agent misalignment, 23.5% verification failures) and Agent-as-a-Judge (92% vs 60–70% human-alignment for verify-with-tools vs report-reading) independently validate the problem. The landing also surfaced and fixed a **validator masking bug**: `set -e` killed validate-marketplace.sh at the docs-coverage summary line whenever docs failed, so the gates after it (desc budget!) silently never ran — failures were being discovered one release apart instead of one run. Descriptions trimmed (conductor, screenshot-tour, ticket-triage — every quoted trigger phrase kept) to bring the listing budget back under 15k.

## 2026-09-11

### Added
- **progress-channel 0.5.0** — the integration that finds you, and measured bars for Maven/git. **Discovery**: the daemon now *knows* whether the status-line integration is wired — a wired renderer polls `/jobs?session=` every second, so one such query this boot sets `statusline_seen` (on `/health` and `/jobs`); no settings parsing, no false positives on custom status lines. While it's false: the live page shows a one-line setup banner, the advisory nudge appends an at-most-weekly tip, and a new **SessionStart whats-new hook** emits exactly one notice per install or upgrade (last-version marker in `~/.claude/progress/`, written before emitting) that mentions what changed and offers the setup when unwired. **Setup on request**: SKILL.md now instructs Claude to perform the `settings.json` edit ("set up the progress status line"), and new `statusline_wrap.py` makes append-to-existing a one-line change — runs the user's current status-line command unchanged and adds the progress rows. **Tap** (`progress_tap.py`, generalized from venice-vr's production gate filter): a transparent pipe filter that turns a tool's own position lines into a *measured* items bar — Maven reactor `[3/15]`, git `Receiving objects: 42% (12345/29292)` (carriage-return-aware; git needs `--progress` in a pipe), Spring Batch steps, `count:<regex>`; degrades to `cat` when the channel is down, callers read `${PIPESTATUS[0]}`. The advisory hook suggests the tap for Maven/Gradle/make and now recognizes long git ops (`clone|fetch|pull|lfs|submodule`) instead of blanket-exempting git. Docs page gains the wiring snippet it lacked. Harness 101 → 123 checks.

## 2026-09-05

### Added
- **progress-channel 0.4.0** — estimates for the estimate-less, retention, and upgrade-safe daemons. **`eta~` borrowed estimates**: a job with neither `--total` nor `--seconds` whose exact name never ran now borrows the median of *similar* jobs — the name normalizes to a stem (paths dropped, digits stripped, so `make /home/a` ≈ `make /home/b` but ≠ `pytest`), matched same-project first, then globally; the bar is labelled `eta~` so a borrowed estimate is never read as the job's own. History records now persist `project`/`session`/`agent`/`name_stem` (session ids recorded for audit, never matched on — they're ephemeral). **Retention**: a name with no run in `PROGRESS_HISTORY_DAYS` (default 7) loses every row — per-name, not per-row, so one fresh run keeps the whole learning window; applied at daemon startup, daily in the sweep, and on `prune`, with an atomic file rewrite so history.jsonl can no longer grow without bound. **Upgrade handshake**: `/health` now reports the plugin version (read from plugin.json, so `make bump` stays the only knob) and a producer from a strictly newer install POSTs `/shutdown` (SIGTERM fallback for pre-0.4 daemons) and respawns — no stale daemon survives a plugin update, `dev` sorts below every release so a checkout never evicts an installed daemon, and live jobs survive because producers re-register on the next flush. Harness 80 → 101 checks.

### Changed
- **spring-batch 0.1.1** — project-agnostic fix: the two `~/IdeaProjects/spring-boot-playground/…` references (the grounding instruction and the Sources line) now point at the public https://github.com/alexmond/spring-boot-playground repo, with "use a local checkout if one exists; otherwise clone" — a marketplace consumer has no such path. Known follow-ups, not addressed here: body is ~100 tokens over the 5k progressive-disclosure budget, and the learning loop appends to the plugin's own `references/learnings.md`, which is read-only in the marketplace cache (works only from a working-tree checkout).
- **progress-channel 0.3.2** — the demos move home and the docs get eyes. The repo-root `demo.gif`/`demo.tape` (the README hero) relocate to `plugins/progress-channel/demo/` next to what they demo (the brainstorm-panel precedent); the tape regenerates from its new directory. New `demo/demo-claude.tape` + `demo-claude.gif`: a **real recorded Claude Code session** where a simulated Maven reactor build (`skillsample/workloads/maven-build.sh`) registers itself on the channel and the session's status line shows the live bar with an ETA while Claude backgrounds the build and moves on — the "register, then move on" discipline on camera. The docs page gains a *What it looks like* section: the status-line bar in Claude Code, `list`/`forecast`/`watch` in the terminal, and the live page with all three bar modes (counted, time-based, estimate-labelled) plus history sparklines. Recording note for future tapes: VHS v0.11 rejects *unquoted* absolute `Output`/`Screenshot` paths — quote them.

## 2026-08-28

### Changed
- **brainstorm-panel 1.3.2 · research-sweep 1.2.1 · roles 1.3.1 · systemic-fix-beta 0.1.1** — pre-release description trims: the shared skill-listing budget (name+description in every session's context, ~15k chars) had crept from under-15k back to 16.4k as skills were added — the second silent regression of this cap. The four longest descriptions lost their mechanism prose (kept every quoted trigger phrase); total now 14.6k. `make validate` gains a **description-budget gate** so the third regression fails CI instead of silently degrading skill triggering.

### Added
- **evolving-claude-md 1.5.0** — the capture side (#37 epic: #39–#43). The audit's blind spot was a log that was *never written to*; every mechanism was pruning pressure on entries that already exist. New audit states, all tree-grounded and fleet-calibrated (33 repos): **unadopted** (a hand-rolled gotchas/learnings heading with bullets but zero parseable D&L entries → offers the migration; 6/33 fired, all true adopter-gaps), **empty log** (20+ commits, docs/ ≥5× CLAUDE.md, no entries — learning is going somewhere that doesn't load; 8/33), **docs recurrence** ("the third time…" self-counting prose in docs/ — a rule begging to graduate; 2/33, both true), **layout drift** both directions (a git-tracked top-level dir CLAUDE.md never mentions, and a mentioned `dir/` gone from the tree — with a git-history filter that kills the foreign-path FP class; calibration caught a real stale build-pipeline claim in one repo and a C-quoting parser bug). New **capture triggers** (`capture-triggers.py`, both default-OFF pending real-use noise measurement): a session-end prompt (commits + edits but CLAUDE.md untouched → nominate 0–3 entries, once per session, zero allowed) and commit mining (gotcha-shaped commit language → promote while hot). Both route: repo-durable → D&L; personal → learn-on-failure. New **structure review** grounded in a shipped, researched rulebook — `references/claude-md-best-practices.md`, distilled from a 3-scout / 96-finding / 12-of-12-verified sweep of official docs, ~40 real repo files, and practitioner+measured sources; recommendations must cite a rule or a tree-provable check, and the measured hierarchy (presence ≫ brevity ≫ consistency ≫ structure) caps how much rearrangement is ever proposed. Harness 44 → 68 checks.
- **learn-on-failure 1.1.0** — instrumentation + routing (#40): every fire now logs one line to the consuming repo's `.claude/learn-on-failure/log.md` (a prose-triggered skill that never fires looks identical to a repo with nothing to learn — the log makes under-firing visible), and repo-durable, team-relevant learnings are explicitly routed to evolving-claude-md's D&L instead of user memory. One capture engine, two destinations.
- **brainstorm-panel 1.3.1** — first per-plugin demo: `demo/demo.tape` + `demo/demo.gif`, a **real recorded Claude Code session** (no mockups) run against the [skillsample](https://github.com/alexmond/skillsample) demo stage — the panel diagnoses the repo, proposes a 3-seat roster (demo director / repo-conventions skeptic / recording practitioner) and stops at the review gate, `go` convenes three parallel seat agents, and the director triages real cross-seat disagreement into a decide-only verdict. Recording-hardened invocation documented in the tape: slash-form skill call (a globally-installed brainstorming skill can shadow the bare word "brainstorm"), `--disallowedTools AskUserQuestion` (selection dialogs can't be driven by scripted keystrokes), `--strict-mcp-config`, pre-seeded `.claude` state + a stage-repo CLAUDE.md that opts panel runs out of state persistence (the `.claude` sensitive-file/own-settings dialogs would stall an unattended tape). `Wait+Screen` regexes gate each beat, so the tape survives nondeterministic model timing.

## 2026-08-27

### Added
- **ticket-triage 0.1.0** — new plugin (#38 cut 1): the backlog-drain scheduler, generalized from a battle-tested repo-local skill (kweblens, learnings 2026-08-12 → 2026-08-20). Rank the open tickets (confidently-wrong answers > instrument defects > blocking foundations > visible correctness > polish; labels are inputs, not answers), compute the **honest parallel width** (what is independent, not what is open — file-partitioned, dependency-free), dispatch each startable ticket as a role-briefed agent in its **own git worktree**, verify load-bearing claims before merging (run the artifact, re-run the control, code is the tiebreaker between disagreeing agents), check main's run after merging, and **re-triage on every completion** until the queue is empty or everything left needs the user. One-writer-per-role-file discipline; ownership partitions edits, never blocks committing new work. Portable `backlog-snapshot.sh` (issues/PRs/worktrees/default-branch CI) with a per-repo `snapshot-extra.sh` extension; repo facts in `.claude/ticket-triage/profile.md`, run lessons in `.claude/ticket-triage/learnings.md`. Composes with dev-crew (relay per ticket) and roles (executor personas); degrades to generic agents without either.

### Changed
- **dev-crew 1.3.0** — new **"Parallel work — compose, don't multiplex"** section (#38 cut 2): parallelism lives across tickets (one relay per ticket per worktree, scheduled by ticket-triage — run state is untracked and CWD-relative, so concurrent relays isolate with zero run-id plumbing; merges are the scheduler's serialization point) and within a ticket (the `tech-lead` fan-out), never as parallel-relay machinery inside one conductor; interleaved pipelining is the documented fallback. The `tech-lead` forward-reference in Steering now points at the candidate role + New-role protocol instead of dangling.

## 2026-08-26

### Added
- **progress-channel 0.2.0** — the v2 cut, same day: **notifications** (an executable `~/.claude/progress/notify` runs detached on done/failed/orphaned/stalled transitions, stall once per episode, event in env vars); **MCP shim** (`progress_mcp.py`, stdio, stdlib-only — list/forecast/start/step/finish as native tools over the same daemon API); **advisory auto-registration hook** (`PreToolUse` on Bash nudges — never rewrites — when the channel's own history says the command shape runs long, or it matches a long-runner list / is backgrounded); **trend detection** ("slowing +40%" when recent same-shape runs drift from the baseline, on the page and in `forecast`); **history sparklines** on the page (`/history` endpoint); **output capture** on `run` (tees the last 30 lines into the row so a failed job shows why). Harness 34 → 44 checks. Deferred to v3: sub-job hierarchies, cross-machine aggregation, SSE.
- **progress-channel 0.1.0** — new plugin (#36 v1 cut): one visible channel for every long-running process. The server that serves the live page IS the tracker: a stdlib Python daemon on 127.0.0.1 holding live jobs in memory (auto-spawned by the first producer; binding the port is the single-instance lease), persisting only the duration history to an append-only `history.jsonl`. Context-manager `Job` API with throttled flushes and categorical counters, HTML view + `list`/`watch`, `run` command wrapper, `mirror` watcher for external work (its live job doubles as the lease), pre-start forecasts, shape-keyed (name + kind + total-magnitude) capped history, ETA that cuts over from history to the current run's own rate, active orphan sweep (daemon checks producer pids directly), stall detection by each job's own learned p95 gap, and warn-once degrade when the tracker is unreachable — a job never fails because the channel is sick. Shell integration for any script: `start` prints a token (state in a token file; liveness anchored to the calling script's pid), `step` increments with categorical counters under the same POST throttle, `finish [--fail]` closes and feeds history. 34-check harness (real daemon, SIGKILL orphan, restart re-registration, shell trio) in CI. Started as a SQLite store; pivoted same-day to the in-memory daemon after design review — the page needs a server anyway, and a single writer needs no store locking.

## 2026-08-18

### Added

- **systemic-fix-beta 0.1.0** — new plugin (closes #14): self-calibrating
  discipline for bug fixes. A bug is one instance of a class: check scope
  (grep for the pattern elsewhere, in a repo-calibrated search order), name
  the class of mistake, propose prevention drawn from the repo's ACTUAL
  lint/pre-commit/test tooling — and report before patching, with three
  user choices (local fix / fix-all-instances / structural change),
  defaulting to local-fix-only so the discipline never degenerates into
  refactor sprawl. First run in a repo writes a ~30s read-only calibration
  profile to `.claude/systemic-fix/profile.md` (module map, bug-label
  taxonomy, discipline-hook inventory); `/systemic-fix recalibrate` redoes
  it on demand — never mid-fix. Solo-first: reads dev-crew's PROFILE.md as
  optional context, depends on nothing. Beta, with a measured graduation
  bar (10+ bugs across 3+ repos, 3+ kept scope-expansions, zero unresolved
  false-systemics). Built by a worktree agent from the 2026-06-14 design
  doc; own-lint clean on first pass.

- **make harvest** — the missing graduation rung (closes #3): a read-only
  scan of every consuming repo's `.claude/roles/*.md` learnings (crew/panel/
  research registries + core role files, three marker styles), clustered by
  role + token overlap, flagging any learning that surfaces in ≥2 repos as a
  seed-graduation candidate; `DRAFT=file.md` writes a PR-ready draft naming
  the target seed file per candidate. Harvest, don't sync — the PR stays the
  human curation gate, `(seed)` bullets are excluded so the shipped seed
  can't self-match. Current fleet truth: 27 bullets in 1 repo, 0 cross-repo
  candidates — correctly silent until a second repo accumulates registry
  wisdom. Self-test in CI.

- **brainstorm-panel 1.3.0 / research-sweep 1.2.0** — per-role model tiers +
  gated Fable escalation (closes #8, mirroring dev-crew's policy). Registry
  rows in `panel.md` / `research.md` gain the same `model` field as
  `crew.md`, so a tier decision is durable instead of a per-run ask, and
  each seat/role spawns on its row's tier. Fable is never auto-selected —
  proposed at the roster gate only, cost stated (~2× Opus), and only at the
  run's bottleneck: the panel is generation-bound (one deep/wildcard
  generator seat, optionally the skeptic — Fable everywhere flattens the
  diversity a panel exists for), the sweep is verification-bound (the
  skeptic-verifier, optionally the synthesizer — scouts stay cheap, breadth
  per token is their whole point). This re-arms what 1.1.2 withdrew during
  the 2026 Fable suspension; both docs pages note the restoration and the
  three ways to run a seat on Fable.

- **screenshot-tour 1.1.0** — standardizes what two real decks diverged on
  (closes #20). Host hygiene now covers every surface, not just shell
  recipes: any URL rendered into pixels — Freeze'd transcripts, VHS `Type`
  lines, address bars — goes through the same substitution (documented
  public URL or neutral placeholder), because a hostname baked into a PNG
  is invisible to text-based secret scanners. The plan phase pre-checks
  each aspect for an affordance trap (a shot that renders "requires setup"
  or a 6-row demo dataset captures the affordance, not the payoff) and says
  so in plan.md before capture time is spent. Plus three pinned template
  rules: one canonical attribution URL, repro command in the footer only,
  and a "Lead with:" 3-shot hero subset per deck; recipes/ must never ship
  empty while the repro lives in prose.

- **prompt-coach 1.2.0** — downstream-quality proxy (closes #30, parts a+c).
  Acceptance measures adoption, not quality, so an accepted/edited rewrite
  now opens a friction window over the next 3 substantive prompts: retries
  (`retry-without-diagnosis`), re-coaching on the same rule, and "coach that
  was wrong" complaints count as friction; re-stating the original ask within
  two prompts of accepting is a **hollow accept** (adopted, then undone).
  Folded per rule into the ledger and shown by `config acceptance` as a
  friction column, explicitly labelled suggestive — no counterfactual exists
  locally (the held-out A/B arm, #30b, stays deferred to the MCP milestone).
  Design nuance found by the harness: silence-as-accept restarts windows
  before they run their course, so a superseded window folds partial rather
  than dropping — dropping would bias the proxy toward zero friction exactly
  when coaching is dense. Two new config keys (`friction_window_prompts`,
  `hollow_overlap`), docs regenerated, harness 45→50 checks ALL GREEN.

### Fixed

- **skill-linter 0.4.2** — `broken-reference` no longer fires on a markdown
  link quoted in an inline code span (`- [Title](file.md) — hook` shown as a
  template). Found twice in one pass linting memory-hygiene; the guard is
  scoped to the link scan only, because a first global inline-code blanking
  made absence-based rules (`learning-no-location`) fire on skills whose
  state paths live in backticks. Harness case added; full-tree re-lint
  shows zero regressions (39 clean, warnings 5→3).

### Added

- **memory-hygiene 0.1.0** — new plugin (closes #33): keeps agent-written
  memory (`~/.claude/projects/<slug>/memory/`) from rotting. Eviction-by-
  wrongness, the thing no agent-memory system ships: a SessionStart sweep
  re-verifies pinned facts against the tree — vanished artifacts, stale
  version pins, passed sequence facts (vendored `freshness.py`, byte-pinned
  to evolving-claude-md's copy by the harness) — plus MEMORY.md index drift
  both directions. Memory-specific filters keep pointers out of the flags:
  `--flags`, placeholders, `...`-abbreviated paths, and paths rooted outside
  the tree are another repo's business. A PreToolUse lint enforces the write
  contract by location: fact files need typed frontmatter and absolute dates;
  MEMORY.md stays a one-line-pointer index. Flags, never deletes —
  supersession is strike-through + dated correction. Calibrated on 15 real
  corpora (184 files → 15 findings, majority verified rot, incl. a jhelm pin
  two minors behind and three "epic complete" notes citing renamed symbols);
  calibration also hardened the shared core (`4.1.x` release-line guard, in
  both vendored copies). 27-check harness (one FP found and fixed by its own
  non-fire case), `make test-memory`, CI step, docs page.

- **evolving-claude-md 1.4.0** — staleness detection grows from one rot class to
  three, factored into a vendorable stdlib core (`freshness.py`, pure functions
  over `(text, repo_root)` — the base issue #33's memory-hygiene work builds on).
  R1 vanished artifact (the existing backticked-token `git grep` check, moved);
  R2 stale version pin — "Spring Boot 4.0.5" fires only when *every* parseable
  spec in `pom.xml`/`package.json`/`Cargo.toml`/`go.mod`/`pyproject.toml`
  contradicts it (prefix-compatible pins, ranges, examples, struck-through lines
  all stay silent); R3 stale sequence fact — "latest is `V27`" fires only when
  V27 provably resolves in-tree and a higher sibling exists. All three share the
  audit's existing time budget and report style. Calibrated on 29 repos: 3 hits,
  all verified true (jhelm's Boot 4.0.5→4.0.7 + k8s-client 25→26,
  yj-schema-validator 4.0.2→4.0.7), 0 false positives after tuning out an
  `e.g.`-illustration; sequence detector healthy-silent fleet-wide. Harness
  25→51 checks incl. two pinned calibration regressions. Closes #34.

- **prompt-coach 1.1.0** — eval harness for the rule fast-filter (issue #31).
  `scripts/eval_coach.py` scores every rule's precision/recall against a
  committed, hand-adjudicated golden set (`eval/golden.jsonl`, 28 rows seeded
  from real session prompts + clear synthetic cases), with `--gate` failing any
  rule below 0.80 precision / 0.60 recall once it has ≥5 labeled samples.
  `--import-logs` harvests draft rows from every repo's coach log, era-tagged
  (`1.0.x` vs `v0.10`) and never scored until a human confirms them — the hook's
  own fires can't be their own ground truth. Baseline run confirms the
  cross-repo log-review findings numerically: `no-verify-loop` and
  `implicit-goal` at 0.00 precision (pure pile-on fires), `no-definition-of-done`
  0.12, `vague-reference` 0.20 precision / 0.33 recall — plus fresh recall
  misses (comma-joined `compound-tasks`, `unbounded-iteration` on "until it
  feels right"). Deliberately two-layer: this measures the regex candidate
  filter only; the Claude-side context veto is annotated but never scored.
  New `make eval-coach` target; 5 new harness checks (ALL GREEN).

### Fixed

- **screenshot-sweep 1.1.0** — the Misses log gains a home that survives updates.
  The skill instructed appending misses to itself, which works in this repo (the
  symlinked dev setup) but silently fails or is lost for anyone running it as an
  installed plugin — a versioned, read-only artifact. Flagged by skill-linter
  0.4.0's `learning-writes-to-plugin`, on the plugin that shipped alongside the
  rule. Now dual-mode: installed consumers append to their repo's
  `.claude/screenshot-sweep/misses.md` and read both logs; the shipped Misses
  list is the curated seed, and entries that prove out graduate into it.
  Description also moved to third person.

- **skill-linter 0.4.1** — three refinements from sweeping all 26 local
  skills: `workflow-step-gap` fires only on sequences that start at Step 1
  (deep-dive sections into selected steps of a numbered flow — adapt-workflow's
  `Step 2/3/6` — are not a broken ladder); a skill's own `agents/` instruction
  docs are no longer linted as agent definitions (skill-creator's grader/
  comparator/analyzer produced three false ERRORs); and a learning skill's state
  location may be stated in its description, consistent with classification.
  The symlink-discovery gap is logged: a `~/.claude/skills` tree of live-skill
  symlinks lints only its regular dirs until targets are resolved.

### Added

- **skill-linter 0.4.0** — **type-aware linting.** The linter now classifies each
  skill by shape — signal-based, multi-label: `workflow`, `orchestrator`,
  `learning`, `reference`, `scripted` — and runs an extra rule pack per shape.
  Taxonomy grounded in obra/superpowers' Technique/Pattern/Reference types,
  extended with the shapes real marketplaces ship. A plain skill gets no labels
  and pays nothing.

  Per-type rules: `workflow-step-gap` (found a real Step 2→3→6 in a live skill),
  `workflow-no-gate`, `orchestrator-no-contract`, `orchestrator-no-stop`,
  `learning-writes-to-plugin` (state appended inside a versioned plugin is lost on
  update — appending into the consuming repo's `.claude/` is the correct pattern
  and exempt), `learning-no-location`, `reference-skill-no-toc` (resolving
  rule-sources conflict #3 *contextually*: the stricter official 100-line TOC
  bound applies to the reference shape it was written for), and the 0.3.0
  `script-unreferenced` extended to flat-shipped executables — closing the
  coverage gap logged when `evolving-claude-md`'s layout evaded it.

  **Three new surfaces**, each doc-grounded (code.claude.com fetched + quoted):
  `hooks/hooks.json` (the 31 valid events — an unknown event is silently dead, so
  it's an ERROR; `${CLAUDE_PLUGIN_ROOT}` targets must exist), plugin-root
  structure (the docs' verbatim "Common mistake": components inside
  `.claude-plugin/` are not loaded), and `commands/*.md` linted as skills per the
  docs' "merged into skills" — with command semantics (filename is the name,
  trigger rules only under `user-invocable: false`, `allowed-tools` valid here,
  terse bodies fine). `CODE_KEYS` replaced with the full documented frontmatter
  table.

  Calibration surfaced three real fixes along the way: a first insertion silently
  corrupted regexes with literal control characters (recovered from HEAD, then
  re-applied with assertions); a latent day-one bug in `name-missing` (`line=`
  vs `ln=` kwarg) that only executed once commands hit the path; and three
  command-semantics FP classes (trigger rules, `description-vague`, `body-thin`
  on name-invoked commands). Self-appending local skills (`update-docs-hub` and
  friends) exempted from `learning-no-location` — they know exactly where their
  log lives. Harness 47 → 55 checks; my repo 0 errors / 3 warnings (all real
  fat-skill findings), external corpus stable.

### Added

- **skill-linter 0.3.0** — 14 new rules + 1 collection check from a **verified
  deep-research sweep**: 6 parallel agents across source categories (platform
  best-practices, the Agent Skills spec, code.claude.com, the engineering blog,
  superpowers, practitioner posts, cross-vendor docs), 87 claims gathered, 41
  surviving adversarial verification — every kept claim's URL fetched and quote
  confirmed. Full record in `docs/decisions/2026-08-18-skill-authoring-research.md`;
  per-rule citations in `references/rule-sources.md`.

  The numbers are now cited, not invented: name grammar 1-64 (`name-spec`), the
  official generic-name avoid-list (`name-generic`), description ≤1,024
  (`description-too-long`) and the Claude Code 1,536-char listing truncation
  (`description-truncated`), real-markup-only XML check, `compatibility` ≤500,
  unknown-frontmatter-key typo catcher, body >1,000 lines as an **error** (the
  one vendor-documented decay point), ~5k-token progressive-disclosure budget,
  vague-exhortation and windows-path info notes, one-level `reference-chain`,
  `script-unreferenced`, and the collection-wide ~15,000-char description budget
  (blog.fsck.com) — which promptly found this machine's own installed set at
  18,660 chars, over budget.

  **Calibrated before shipped** against 69 external skills (superpowers,
  cloudflare, local): +20 warnings, each hand-verified true — among them three
  of this machine's own local skills over the 1,024 spec cap. Two FP classes
  were caught and fixed during calibration: `<role>`-style CLI placeholders read
  as XML tags, and Claude Code's documented `argument-hint` read as non-portable
  (14 false hits on this repo alone before the redesign to a typo catcher). Two
  flood classes aggregated to one finding per skill after cloudflare's doc-tree
  produced 174 rows for one design decision. One new documented **conflict
  between official sources** (reference TOC at 100 vs 300 lines) resolved to the
  looser bound; reserved-word and gerund-naming guidance deliberately not
  enforced, with reasons recorded. Also fixed a real parser bug calibration
  surfaced: `metadata:` with an empty value plus an indented block is valid YAML
  the parser previously rejected, branding three working third-party skills
  unloadable. Harness: 26 → 47 checks.

### Fixed

- **review-agents 1.1.0** — *the tool restriction was silently ignored.* All three
  agents used `allowed-tools:` — the slash-command field, which agent frontmatter
  does not recognise — so agents documented as "read-only" ran with the **full tool
  set** (Write, Edit, `git push`) since 1.0.0. Now `tools:` with Write/Edit
  withheld, command discipline stated in the body, and the description rewritten to
  the enforceable truth ("no-write by construction") and to declare the Java/Maven
  focus it always had. Found by a deep review; the linter had no opinion because it
  never looked at agents — see skill-linter 0.2.0.

- **prompt-coach 1.0.2** — the collaborator banner hardcoded `v0.34` and had
  survived 15 minor versions and a 1.0 graduation, in the single most-seen string
  the plugin emits. Now read from `plugin.json` at runtime.

- **research-sweep 1.1.4 · screenshot-tour 1.0.1 · roles 1.3.0** — `## When to
  invoke` body sections (unreadable at load-decision time) reshaped into post-load
  scoping guidance; the 8 role personas' descriptions now carry the say-it phrases
  ("pressure-test this", "find the root cause of X", "/roles:as …") that "Invoke
  explicitly." never gave the matcher; two step-sequence descriptions reworded.
  Marketplace lint: 14 warnings → 1 (the deliberate prompt-coach body-too-long).

### Added

- **skill-linter 0.2.0** — **agents/*.md are lint targets.** New `check_agent()`:
  frontmatter validity, name↔filename, trigger-bearing description, and two rules —
  `agent-wrong-tools-field` (ERROR: `allowed-tools:` in an agent is silently
  ignored, so any restriction built on it is a false safety claim) and
  `agent-unknown-tool` (WARN: a misspelled tool grants nothing, silently). The
  trigger regex learned the word "agent"; `role.md` files are never swept in. Six
  new harness checks (26 total). This is the learning loop working as designed:
  the review-agents miss became a shipped rule the same day, logged with evidence
  in `.claude/skill-linter/log.md`.

- **CI** — the four stdlib harnesses (skill-linter, evolving-claude-md,
  mindmap-prompt compiler, prompt-coach) plus a full marketplace lint now run on
  every push and PR. ~100 checks previously ran only when someone remembered to
  run make locally; the Playwright/claude-CLI suites stay local by design.

- **tune-repo-beta 0.1.2** — a graduation bar, at last: 5+ real repos, 3+ kept
  applications, zero broken builds, 3 clean discover phases — with a run log and a
  retirement clause ("an eternal beta is a catalog lie"). prompt-coach had criteria
  and used them to graduate; this beta had none and could neither pass nor fail.

## 2026-08-17

### Added

- **evolving-claude-md 1.3.0** — the three gaps the `claude-md-management`
  comparison left open.

  **Per-repo thresholds.** "Concise" is not a universal number: 40 KB is bloat in a
  library and reasonable in a monorepo. The defaults were calibrated against one
  person's repos, which made them that person's taste imposed on everyone. All
  eleven are now overridable, resolved defaults → `~/.claude/evolving-claude-md/config.json`
  → `<repo>/.claude/…`. Unknown keys are ignored and a corrupt config falls back to
  defaults, because this runs on SessionStart and a bad config must never be why a
  session starts badly.

  **Companion context files.** `.claude.local.md` and nested `CLAUDE.md` load into
  context exactly like the root file, so bloat in them was the same problem measured
  nowhere. Both are now size-checked, walking three levels deep and skipping
  `node_modules`, `target`, `build`. Only the root file gets the full treatment —
  reporting on five files every session start would be its own kind of noise.

  **A routing rule.** Which file a learning belongs in comes down to one question:
  would this still be true on a teammate's laptop, in CI, and in a fresh clone? No
  means `.claude.local.md`. An absolute path containing your username is the most
  common way a personal detail gets committed — `~/` is fine, `/home/alex/…` is not.

  Harness grows to 24 checks, covering config precedence, corrupt-config fallback,
  both feature switches, and that the walk never descends into build output.

### Added

- **evolving-claude-md 1.2.0** — a **coverage check**: the first one in this plugin
  that pushes content *up*. Every other check pushes down (bloat, staleness,
  clustering, archiving), so a CLAUDE.md could pass all of them and still never say
  how to run the tests. Prompted by comparing against Anthropic's
  `claude-md-management`, which grades content quality where this only measured size.

  Two gaps, both **grounded in the tree rather than a checklist**: a build/test
  command is expected only when a build file is present (12 build systems), and a
  layout section only once the repo has 5+ meaningful top-level directories.
  `<!-- audit-skip: commands, layout -->` declines a gap permanently, in the file
  itself so the decision lives with what it's about.

  Calibrated against 29 real repos, where it fires **zero** times — every one already
  covers what its tree justifies. A *gotchas* check was built and then cut: it fired
  on 17 of the 29 (59%), and those 17 were exactly the repos with no D&L log, so it
  was re-detecting "hasn't adopted this skill" — something the audit already says.
  The reasoning is recorded in the code so it doesn't get re-added from first
  principles.

  New `make test-evolve` — 15 checks, the plugin's first harness. Half assert that
  nothing fires, because this output is injected into *every* session's context: a
  false positive here isn't a wrong answer, it's a permanent tax on every
  conversation in the repo. The real-repo calibration is pinned as one of them.

### Changed

- **evolving-claude-md 1.2.0** — trigger phrases moved out of a `## When to invoke`
  body section into the description, where they can actually affect whether the skill
  loads. Found by `skill-linter`; the skill now lints clean.

## 2026-08-15

### Added

- **maven-quality 1.1.0** — new `pmd` skill. PMD was named in three places but never
  usable: the ruleset was referenced and never shown, there was no plugin wiring, the
  guidance listed *exclusions* with no matching inclusions, and CPD was absent
  entirely. It also sat inside `codestyle`, which conflates two different jobs —
  spring-javaformat and Checkstyle decide how code should look, PMD decides whether
  it is likely wrong.

  The skill ships the ruleset and the `maven-pmd-plugin` wiring (both grounded in
  real working projects, not invented), triage **by priority rather than count**,
  `cpd-check` for duplicate code, and suppression scope — ruleset exclude vs
  `@SuppressWarnings("PMD.Rule")` vs `// NOPMD`, narrowest that works.

  It parses `target/pmd.xml` rather than grepping the console, and documents the trap
  that makes that necessary: **the report is namespaced, so a plain `findall("file")`
  returns nothing and a report full of violations reads as clean.** Verified against a
  crafted report — the naive parse reported 0 files where 3 real violations existed.

  Also includes an adoption path for existing codebases, because a first run on a
  mature project yields hundreds of findings and the usual outcome is that the gate
  gets switched off.

### Changed

- **maven-quality 1.1.0** — `codestyle`, `jacoco` and `precommit` descriptions now
  carry the phrases a user would actually type ("fix the code-style violations",
  "what's our test coverage", "am I ready to commit"). Found by `skill-linter`; all
  four skills in the plugin now lint clean. `codestyle` also hands PMD off to the new
  skill instead of covering it thinly.

## 2026-08-13

### Fixed

- **skill-linter 0.1.1** — *the linter could never trigger, and the linter said it
  was fine.* Its own description ended `…Learns: a defect it failed to catch becomes
  a new rule.` — a bare `word: ` on a continuation line, which YAML reads as a nested
  mapping and rejects outright. Claude Code loads such a skill with **empty
  metadata**, so `skill-linter` had been inert since it shipped. Found by
  `claude plugin tag --dry-run` during a pre-release sweep, not by the linter.

  The root cause was worse than the symptom: the hand-rolled frontmatter parser never
  supported multi-line *plain* scalars at all — only `>` and `|` blocks — so it
  silently accepted what YAML rejects. `parse_frontmatter` now models three explicit
  scalar modes, and a `word:` continuation inside a plain scalar is a hard
  `frontmatter-invalid` naming the consequence.

  All 25 skills were checked to agree with `yaml.safe_load` on valid/invalid, and that
  agreement is now a harness check, so the parser cannot drift lenient again. The
  generalised lesson is in the skill's log: **a lenient parser standing in for a
  strict one launders broken input as clean, which is worse than not checking.**

- **README** — `screenshot-sweep` was missing from the catalog table and the install
  list. The docs-coverage gate added earlier covered `index.adoc` and the nav but not
  the README, which is the front door for anyone arriving from GitHub. The gate now
  checks it too, verified to fail before the fix.

### Changed

- **docs** — split the 347-line `role-system` page into three, by what a reader came
  for: `role-system` (93 lines — what an evolving role is, the problem it solves,
  field position), `role-system-usage` (138 — which orchestrator, how they chain, a
  worked example, and the escalation ladder when a role gets stuck), and
  `role-system-files` (150 — everything under `.claude/roles/`, lanes, the
  no-downgrade principle, Prompt Library anchors).

  The `#usage-sequence` anchor moved with its section, and three plugin pages
  (`dev-crew`, `brainstorm-panel`, `research-sweep`) linked straight to it — those
  were repointed, along with the page's own internal `<<usage-sequence>>` reference.
  Every `xref:` target in the docs tree was then checked to resolve.

- **docs** — split the 824-line `prompt-coach` page into four. It was 8× the next
  page and 26× the median, and 58% of it was machine-generated reference dropped
  into the middle of a narrative: the 42-rule catalog alone ran 350 lines.

  |===
  | Page | Lines | Mode

  | `prompt-coach` | 203 | what it is, install, quick start, how it renders
  | `prompt-coach-rules` | 369 | the per-rule catalog (generated)
  | `prompt-coach-config` | 180 | config keys (generated), CLI surface, dashboard, state
  | `prompt-coach-learning` | 111 | acceptance loop, precision gating, earned + decaying mastery
  |===

  The split only holds if the generator writes to it, so `gen-rules-doc.py` now
  targets one page per block instead of one file for all three, and a skipped
  block **fails** the run — previously it printed a note that scrolled past, which
  is exactly how a page loses its generated half unnoticed. The coach harness
  check was widened to verify all three targets rather than one.

  Six cross-page references were rewritten (`<<config-reference>>`,
  `xref:#web-dashboard`, `<<earned-mastery>>` and friends), and every remaining
  `<<anchor>>` was verified to resolve on its own page.

### Fixed

- **docs** — the landing page had drifted four plugins behind the catalog. `index.adoc`
  listed 11 of 16 plugins, missing `roles`, `screenshot-tour`, `screenshot-sweep` and
  `skill-linter`; four pages existed that nothing on the site linked to; and
  `screenshot-sweep` had no page at all despite shipping since 1.0.0.

  Rewrote `index.adoc` around the three real categories, wrote the missing
  `screenshot-sweep` page, and added the nav entry.

  The durable part is the gate: `make validate` now checks, for every plugin in
  `marketplace.json`, that a page exists, is in `nav.adoc`, **and** is linked from
  `index.adoc` — plus the reverse, that no page is orphaned. Each of the three failure
  modes was verified to actually fail before the fix was committed. "Docs are part of
  done" had been a convention since the repo started, and a convention nothing checks
  rots silently.

## 2026-08-08

### Fixed

- **mindmap-prompt 0.2.2** — the skill description still described 0.1.0. It never
  mentioned the `✦` expander added in 0.2.0, so *"expand this idea"* or *"flesh this
  out"* would not reach the skill — the feature existed but was undiscoverable from a
  prompt. Added those triggers, plus the `✦` and JSON Canvas capabilities, and moved
  the wording to third person (`description-second-person`).

  Worth noting how this was found: the linter only flagged the pronoun. A description
  that has drifted behind its own feature set is a staleness problem, not a form
  problem, and no static check catches it — reading the description next to the
  changelog does.

- **prompt-coach 1.0.1** — description rewritten to advertise the say-it surface it
  already had. The body documents a dozen conversational entry points — `"coach pause
  10"`, `"coach off <rule-id>"`, `"disable praise"`, `"coach that was wrong"`,
  `"analyze my last 20 prompts"` — and the description mentioned none of them, so the
  skill would not load when a user said one and Claude had to guess at config keys it
  could have read. The `UserPromptSubmit` hook was never affected; this is only about
  loading the SKILL.md for questions *about* the coach. Also moved to third person.

  Found by the new `skill-linter` (`description-no-phrases`). Every quoted phrase is
  verified to appear in the body — `"daily review"` was deliberately left out, since
  it routes to the standalone `log-review` skill and listing it here would have
  created a competing trigger. `body-too-long` (572 lines) is still open.

### Added

- **skill-linter 0.1.0** — new plugin. Checks `SKILL.md` files against published
  skill-authoring guidance: frontmatter validity, whether the description actually
  says *when* to trigger, body size, progressive disclosure, broken and
  force-loading references. Zero dependencies, including a hand-rolled frontmatter
  parser — a gate that only works when a library happens to be installed is not a
  gate. Three severity levels split by how much damage the defect does; `--strict`
  and a non-zero exit make it a CI gate.

  **Every rule is cited.** Rules are drawn from `skill-creator`, `skill-development`
  and `writing-skills`, with provenance per rule in `references/rule-sources.md` —
  including the two places those sources *contradict* each other. Both are resolved
  in favour of a narrower rule than either states: e.g. skill-creator says the
  description should say what the skill does, writing-skills says never summarise
  the workflow, and their examples show the real rule is "state the purpose, never
  recite the steps" — so only step *sequences* are flagged. The file also records
  the guidance deliberately **not** enforced (imperative voice, keyword coverage,
  trigger accuracy) and why, so the omissions do not get rediscovered and re-argued.

  **Self-learning.** A miss (a defect it failed to catch) or a false positive (a
  finding that was not real) both write to the *consuming* repo's
  `.claude/skill-linter/` — `learned-rules.json` for executable rules that apply on
  the next run, `log.md` for the dated evidence. A rule that proves itself across
  repos graduates into the shipped checker and leaves the JSON: shipped rules are
  code so they are reviewable and tested, learned rules are data so a lesson can be
  captured immediately.

  Two false positives from its own first run are already fixed and pinned: content
  rules now skip fenced code (`screenshot-tour`'s Markdown template names files it
  tells you to *create*), and person checks skip quoted spans (a description
  *should* quote "lint my skills"). The harness spends about half its 17 checks
  asserting things do **not** fire, and ends by requiring the linter's own SKILL.md
  to pass clean.

  New `make test-linter` and `make lint-skills`. First run over this marketplace:
  24 skills, 0 errors, 18 warnings, 11 info.

### Fixed

- **mindmap-prompt 0.2.1** — *✦ wasn't using the repo it was running in.* Reported
  against a real project: expanding the untouched root returned "Define the concrete
  problem the project solves" and "Choose the runtime, language, and key
  dependencies" — advice that would fit any codebase. The subprocess had the repo's
  `CLAUDE.md` in context the whole time (verified directly: asked cold, it names the
  repo's plugins), so the fault was entirely in the prompt, which framed the task as
  an abstract mind-map exercise and never asked for project-specific ideas.
  - The prompt now states it is running **inside a repository**, that the map
    compiles into a prompt for **this codebase**, and that an idea which would fit
    any codebase is a failure.
  - **`Main idea` is the canvas's seed text, not a goal.** It was being passed
    through as if the user had written it, so the model dutifully expanded a
    placeholder. Placeholders are now treated as blank, and a map with nothing on it
    takes its direction from the project instead.
  - Expanding a blank node no longer 400s — with the repo as context there is always
    something to work from. (Rewrite still needs text.)

  Same map, after: "Graduate tune-repo-beta to stable", "Precision gate for
  prompt-coach rules (issues #31/#32)" — it knows the open issue numbers.

  New `serve.py --ai-read` allows `Read`/`Glob`/`Grep`, for repos with no `CLAUDE.md`
  to summarise them; slower, better grounded, off by default. Four Python checks pin
  the fix, including that a map with *real* content must **not** get the empty-map
  fallback.

### Added

- **mindmap-prompt 0.2.0** — **✦ expand a node with `claude -p`.** Select any node,
  press `✦` (or `Ctrl/Cmd`+`.`), and describe what you want — or take a quick action:
  *Expand into ideas*, *Break into steps*, *Name constraints* (each adds children),
  *Sharpen wording*, *Add done-criteria* (each rewrites the node). Three decisions
  shape it:
  - **The map is the context.** The goal, the ancestor chain, the siblings and the
    node's existing children all travel with the request. An idea expanded without
    knowing the goal it hangs off is a generic idea.
  - **Nothing is applied until you say so.** Results land in the panel; you press
    *Add to map* or *Replace the text*. Closing the panel leaves the map untouched.
  - **Every tool is denied** (`--allowed-tools ""`). The subprocess runs in your repo
    so `CLAUDE.md` shapes the answer, but it reads the project and writes prose — it
    cannot touch a file. `argv` is a list, so nothing reaches a shell.

  New `GET /api/caps` and `POST /api/ai` on the local server; `serve.py` gains
  `--no-ai` and `--ai-model`. The ✦ control is **hidden outright** when the `claude`
  CLI isn't on `PATH` — a button that can only fail is worse than no button. Applied
  ideas fan out centred on their parent and the view pans to bring them on screen.

  Tests are split by cost: `make test-canvas` stubs `/api/ai` and covers the wiring
  (panel placement, context payload, preview-before-apply, error surfacing) for free;
  the new `make test-ai` runs the same flow against the live CLI and skips cleanly
  when `claude` or Playwright is absent. Five Python checks cover reply parsing —
  fenced, prefaced and signed-off JSON all have to survive.

  **Privacy note:** capture and compile remain fully offline, but ✦ reaches Anthropic
  like any other Claude Code turn. Docs updated to say so rather than keep claiming
  nothing leaves the machine.

## 2026-08-07

### Fixed

- **mindmap-prompt 0.1.3** — *you could edit a node, but nothing said so.* Reported
  from a first run: "do not see how to edit text in a boxes". Editing was reachable
  only by double-click or `Enter`, neither of them signposted, and the editing state
  rendered as a plain pill — the root even *lost* its bold 16px type mid-edit, so a
  live field looked like a static label. Three changes, all about the affordance
  rather than the mechanism:
  - **Typing over a selected node replaces its text**, the way every mind-map tool
    works and the first thing anyone tries. `1`–`4` still set the kind.
  - **Click a selected node again to edit it** (double-click still works) — the
    select-then-edit rhythm shared by canvas tools.
  - **A one-line hint sits under the selected node**, where the eye already is
    rather than in the far corner of the toolbar: `just type, or Enter /
    double-click to edit` when selected, `Enter sibling · Tab child · Esc done`
    while editing. Which line shows is CSS-driven, since `beginEdit` toggles the
    class outside `render()`.

  The editing box now reads as a field (accent border, focus ring, visible caret)
  and the root keeps its size and weight while being typed in. Also fixed the `+`
  plug being drawn over the last character of a node's text. Four new checks in the
  canvas harness (17 total) cover each edit path — the gap survived 13 passing
  checks because they all tested the mechanism, never the affordance.

### Added

- **mindmap-prompt 0.1.2** — canvas re-cut to match Lucidspark's mind-map view.
  The root is a bordered white box (the title of the map); every other node is
  plain text with the connector carrying the branch colour; connectors are
  stroked curves rather than tapering ribbons. Branches now grow **both ways**
  from the root, and left-hand nodes read right-to-left. Added a **⊕ control on
  each side of a node** — click it to add an idea on that side, drag it to
  connect two existing nodes, so one affordance covers both. **Click-to-create on
  empty canvas is gone** (a stray click now just deselects); instead a fresh map
  **opens with a seeded "Main idea" root** to type over. Empty nodes show a
  "Type something" placeholder.

  Fixed a defect the tests couldn't see: a `stroke:none` rule left from the
  0.1.1 filled-ribbon design made every connector invisible while the DOM still
  held the right number of paths. The UI test now asserts computed stroke and
  width, not just element count.

- **mindmap-prompt 0.1.1** — canvas redesigned around mind-map visual language
  after studying MindMeister and Lucidspark. Nodes now render **by depth**: the
  goal is large type with no card, branches are solid colour-coded pills, leaves
  are bare text. One hue per top-level branch, inherited by descendants and their
  connectors, so colour means "same branch" rather than "same type". Connectors
  became **tapering filled ribbons** (thick at the trunk, thin at the twig) with
  side anchors and a junction dot; cross-links draw faint so the spanning tree
  still reads. Nodes are auto-width instead of a fixed 260px. Kind stays legible
  without chips: `goal` gets an eyebrow, `constraint` a dashed outline + glyph at
  any depth. Fixed an empty-state placeholder that leaked a literal `…` into node
  text when editing began.

- **mindmap-prompt 0.1.0** — new plugin. Sketch ideas on an offline canvas,
  connect them, and compile the map into an organized Markdown prompt.
  - **Capture** is keyboard-first (click empty canvas and type, `Tab` = child,
    `Enter` = sibling, `Ctrl/Cmd`+arrow = connected node, drag the handle to
    connect) on a hand-rolled SVG + DOM canvas — zero dependencies, no CDN, and
    the page makes no external requests.
  - **Compilation is deterministic Python, not an LLM.** A BFS spanning tree from
    the goal gives every node its shortest-path parent, so anything wired straight
    to the goal stays a top-level section; non-tree edges (cross-links, cycles,
    second parents) compile to `see "..."` references instead of duplicating
    content. Sibling order comes from canvas layout (y, then x), so the way the
    map is arranged *is* the document order.
  - **Validation runs first** and mirrors prompt-coach's vocabulary — errors for a
    missing/duplicate goal, empty nodes, or a goal with no edges; warnings for
    orphans and a goal with no done-criteria. Orphans are never silently dropped.
  - **Saves as JSON Canvas 1.0** (`.canvas`) under `.claude/mindmap/` in the
    consuming repo: plain JSON, git-diffable, and it opens in Obsidian. Node kinds
    (goal/feature/idea/constraint) ride as a leading Markdown tag, since the spec
    has no custom node type.
  - The canvas is optional — `mindmap.py compile|validate` is a normal CLI, and
    `validate` exits non-zero so it works as a gate.
  - Gates: `make test-mindmap` (11 checks incl. a byte-for-byte golden fixture)
    and `make test-canvas` (Playwright UI, skips when absent) — the UI test
    asserts the page and the headless CLI produce identical output.
  - Research behind the decision: `docs/decisions/2026-08-05-...-research.md`
    (build-vs-adopt) and `2026-08-07-...-design.md`.

## 2026-07-28

### Graduated

- **prompt-coach 1.0.0** — **graduated from `prompt-coach-beta` to a stable
  `1.0.0` release.** The plugin, its directory, its command namespace
  (`/prompt-coach:*`), skill, docs, and marketplace entry all drop the `-beta`
  suffix; the marketplace entry moves from the `beta` category to
  `self-learning`. It cleared its own graduation bar — nightly use across dozens
  of repos with rules mastered per repo.

  Rolled into this release, the typo-normalizer fix (was staged as 0.49.1): the
  normalizer no longer corrupts valid English words that sit within edit
  distance of a trigger. A 1526-prompt cross-repo review surfaced four evidenced
  collisions — `mastery`→`faster`, `against`→`again`, `integration`→`iteration`,
  `improve`→`improved` — each cascading into a rule false positive. Added the
  four to `_PROTECTED_ENGLISH_WORDS`; a new harness check guards them while
  confirming real typos (`refacotr`→`refactor`) still correct.

  Known follow-ups tracked for the stable line: an eval harness for measured
  per-rule precision ([#31]) and verification of mastery-validity / refresher
  noise findings ([#32]).

  [#31]: https://github.com/alexmond/alexmskills/issues/31
  [#32]: https://github.com/alexmond/alexmskills/issues/32

## 2026-07-19

### Changed
- **prompt-coach 0.49.0** — **calibration + hygiene from a cross-repo log
  review** (15 repos, ~3.5 days). Three fixes:
  - **Secret redaction in the log.** The gitignored `log.md` was capturing live
    credentials in prompt previews (real GitLab PATs showed up). `append_log`
    now redacts known secret shapes (`glpat-`/`gh?_`/`github_pat_`/`sk-`(+`ant-`)/
    `AKIA…`/`xox?-`/`AIza…`/JWT/PEM private-key headers) before writing.
  - **Tighter question / conversational guards.** Real logs showed full rewrites
    firing on info-lookups and clarifiers: `no-adversarial-check` on "what is the
    portainer password" (a lookup, not a risky change), `no-few-shot` on "does X
    have a Y-similar integration?" (a yes/no question), `vague-reference` on "does
    it have to be 6 or 8?" (context-resolved), `pattern-worth-abstracting` on "ask
    again" (a 2-word retry). Each rule gained a targeted veto; genuine triggers
    still fire.
  - **Silence = accept (honest mode).** With `record_silence_as_accept` (new,
    default true), moving on without objecting to a *rendered* collaborator
    rewrite records an implicit acceptance (tracked in a distinct `implicit`
    sub-count). The acceptance ledger was near-empty (8 lifetime outcomes), so
    precision-gating never had a denominator to act on; now it does. Explicit
    "no"/"redo" still counts as rejection; ignored in gate mode.
  - **Self-ignoring state dir.** The coach now drops a `.gitignore` (`*`) into
    its `.claude/prompt-coach/` dir on write, so its logs/ledgers are never
    committed regardless of the host repo's own rules. (A cross-repo audit found
    5 repos had `log.md` tracked in git and ~17 more unignored — all one
    `git add .` from committing prompt text.)
  Harness gained `t_v49_calibration` (guards + redaction + silence-accept +
  self-ignoring dir, end-to-end). Config reference is now 35 keys (generated
  block auto-updated).

## 2026-07-17

### Changed
- **prompt-coach 0.48.1** — **documentation audit + generate-from-data so it
  can't drift again.** Deep review of every doc surface against the shipped code
  fixed a batch of stale/wrong content: the collaborator model was still
  described as the removed `nudge_style` "both/silent/log-only/inline" nudge
  modes (SKILL.md, stats.md, config.md, report-issue.md); mastery was described
  as "N clean prompts in a row" instead of earned-by-demonstration (SKILL.md,
  mastery.md); rule/positive counts read 28/34/35/36 instead of 42 (SKILL.md,
  help.md, config.py, channels/index.adoc); tier sizes claimed "~5 each" (really
  L1 6 · L2 4 · L3 11 · L4 5 · L5 11 · L6 5); config category/key lists still
  named the removed `voice` / `anti-habituation`; and `/prompt-coach:dashboard`
  was missing from the slash-command table. The on-demand-analysis section is
  now a subsection of the slash commands (it *is* `/analyze`), and the dashboard
  docs gained the Library + Sources tabs and the light/dark toggle.
  To stop the drift at the source, `gen-rules-doc.py` now generates **three**
  data-derived AsciiDoc blocks from `build_dashboard` / `CONFIG_SCHEMA` — the
  per-rule reference (as before) plus a **catalog summary** (counts + tier sizes)
  and the **full configuration-key reference** (34 keys, grouped by category) —
  each guarded by a harness drift check (`make docs-rules`).

### Added
- **prompt-coach 0.48.0** — **Claude Code orchestration-command routing +
  a ranked Sources dashboard tab.** Three new L5 tool-native rules detect the
  prompt shapes that call for a native command and suggest it (each cites the
  command's own doc plus curl-verified best-practice references):
  - `no-scheduler-for-recurring` → a recurring clock/calendar task ("every
    morning", "nightly", "at 9am") should be registered once with
    `/loop --interval <cron>` (CLI) or `/schedule` (cloud/web), not re-run by
    hand. (Google SRE distributed cron, Twelve-Factor admin processes.)
  - `no-loop-for-polling` → "poll/retry/monitor until <state>" is a bounded
    self-paced `/loop` with the observed state as its stopping condition (plus
    max-attempts / backoff). (AWS backoff+jitter, k8s reconcile loop, AIP-151.)
  - `no-goal-for-outcome` → a target end-state ("get the build green", "make all
    tests pass") is a `/goal <condition>` handoff that self-evaluates. (Anthropic
    "define success criteria", DeepMind specification-gaming.)
  `/workflows` is **not** a command (workflows are a feature you ask Claude to
  create) — already covered by `no-workflow-for-fanout`, so no new rule. The
  catalog is now **42 rules + 42 mirror positives**; all fired rules co-surface
  in the collaborator block, so a prompt matching several gets several
  suggestions. Each rule has a grounded detector (fire + veto + look-alike
  traps), RULE_HELP catch/bad→good, and extra-source variety; harness gained
  `t_v48_command_rules`.
- **prompt-coach 0.48.0** — **Sources dashboard tab.** The web dashboard
  (`serve.py`) gains a **Sources** tab: every citation in the catalog, deduped
  by URL and **ranked by importance** — official Claude Code / Anthropic docs
  first, then foundational engineering & research canon, then practitioner /
  other-vendor material; within a tier, a source more rules rely on ranks
  higher. Backed by `config._sources_section()` in `build_dashboard` (127
  unique sources across 42 rules); each entry links out and lists the rules
  that cite it. Dashboard harness now asserts the section is present and
  correctly ranked.

## 2026-07-15

### Added
- **roles 1.2.0** + **prompt-coach 0.47.1** — **Prompt Library folded into
  the role system.** Each engineering persona is anchored to a Claude Code
  Prompt Library category (`reviewer`→Review, `debugger`→Debug, `refactorer`→
  Refactor, `architect`→Plan, `builder`→Implement, `optimizer`→Debug/Refactor,
  `skeptic`→Review): every role seed's Body names its category, `/roles:as`
  gained a step 2.5 that consults it, and role-system.adoc documents the map.
  The coach's `library` verb gained `--category` / `--role` filters (+
  `by_category` / `by_role` in `library.py`) so a role can pull its templates.
  A **one-way, optional** link — roles never hard-depends on the coach; the
  anchor degrades silently when the coach isn't installed, and the snapshot +
  matcher stay single-sourced in `prompt-coach`.
- **prompt-coach 0.47.0** — **Prompt Library integration** (harness +1).
  Vendors an offline snapshot of Anthropic's
  [Claude Code Prompt Library](https://code.claude.com/docs/en/prompt-library)
  (52 gold-standard, tagged, slot-templated prompts) and turns the coach from
  corrective into *generative*.
  - **Data asset**: `scripts/gen-prompt-library.py` fetches + parses the live
    docs page into `data/prompt-library.json` (`make library-refresh`);
    `scripts/library.py` is a zero-dependency keyword/tag matcher (no network,
    no embeddings) cheap enough to run in the hook.
  - **On-demand lookup**: `/prompt-coach:library "<task>"` +
    `config.py library` verb — matches your task to the closest template(s),
    offered adapted to your context. Browse all on the dashboard's new
    **Library** tab.
  - **Rewrite grounding**: new `library_hints` config (default on) — when a
    rule fires, the collaborator rewrite is anchored to the closest template's
    phrasing + slots, but only when a *confident* match exists.
  - **Calibration audit**: `scripts/audit-library.py` (`make library-audit`)
    runs the full catalog over the 52 gold prompts and reports where the coach
    over-fires — a report, not a gate.
  - **False-positive fix** (from that audit): `vague-reference` no longer fires
    on a demonstrative + concrete noun ("this codebase", "these changes",
    "port this Python module") — those name a referent. Clean rate on the gold
    corpus 27% → 31%; `vague-reference` firings 21 → 15.

## 2026-07-14

### Added
- **prompt-coach 0.46.0** — **three new rules mined from the researched
  sources** (36 → 39 rules; harness +1). Each ships a grounded regex detector
  (fire + veto + false-positive cases all tested before wiring), a mirror
  positive detector, a RULE_HELP entry, and its own citations:
  - **`untrusted-content-execution`** (L3, security) — pasting external content
    (email / web page / issue / PR comment) and asking Claude to *act on the
    instructions in it* — the prompt-injection vector. Anchor:
    `balancing-autonomy-and-safety`. Source: Simon Willison — *Prompt injection
    explained*.
  - **`speculative-generality`** (L4) — justifying work by a hypothetical future
    ("make it generic / pluggable / so we can add more later") instead of
    today's concrete need. Anchor: `overeagerness`. Sources: Fowler *YAGNI*,
    Refactoring.Guru *Speculative Generality*, c2 *DoTheSimplestThing*.
  - **`premature-abstraction`** (L6) — deduplicating / extracting a shared
    abstraction at only two occurrences (the counter-rule to
    `pattern-worth-abstracting`). Sources: Sandi Metz *The Wrong Abstraction*,
    Kent C. Dodds *AHA*, c2 *RuleOfThree*.
- **prompt-coach 0.45.0** — **researched source variety** (bibliography
  90 → 178 citations). A wide web sweep (one research pass per rule tier) added
  further authoritative, durable references to every rule so the catalog isn't
  opinion-of-one — seminal papers (G-Eval, MT-Bench, Self-Refine, Reflexion,
  ReAct, Plan-and-Solve, Multiagent Debate, MapReduce…), canonical engineering
  refs (Fowler bliki, Google Engineering Practices, Google SRE Book, the c2
  wiki, Sandi Metz, Kent C. Dodds), and other vendors' prompt guides (OpenAI,
  Google/Gemini, Microsoft Learn, DAIR.AI). **Every URL was curl-verified live**
  before inclusion. The 8 rules with no Anthropic-guide anchor got priority
  (each now carries 5–6 curated citations). Additions live in one auditable
  `_EXTRA_SOURCES` block (deduped by URL, appended to each rule's `sources`), so
  the Rule() definitions stay untouched; the docs' per-rule reference and the
  web dashboard pick them up automatically.
- **prompt-coach 0.44.1** — **rule reference in the docs, matched to the
  dashboard** (harness →37). The Antora page's terse "what it watches for"
  tables are replaced by a per-rule reference generated from the *same*
  `build_dashboard` data the web UI renders — each rule shows its plain
  "catches" line, a ✗ bad → ✓ good example, and its exact upstream reference
  links — via a new reproducible generator (`scripts/gen-rules-doc.py
  --inject`, bounded by `// BEGIN/END generated-rules` markers). Two new harness
  checks fail on drift (regenerate) or a missing example/Refs line, so the docs
  and dashboard can't diverge.
  - **Source links researched + verified**: all 26 distinct reference URLs
    resolve; the 16 Anthropic best-practices anchors were checked against the
    live page's real section headings (exact). `missing-guardrails` gained its
    `be-clear-and-direct` anchor (it was the one L1 rule missing the anchor its
    four siblings share). The remaining coach/Claude-Code-specific rules (no
    1:1 upstream section) keep their curated page-level sources.
- **prompt-coach 0.44.0** — **lightweight local web dashboard**
  (`/prompt-coach:dashboard`, harness →30). A zero-dependency (Python
  **stdlib only**) server (`scripts/serve.py`) bound to `127.0.0.1` that shows
  stats, mastery by tier with clickable reference URLs + per-rule reset, and a
  **live config editor** (type-aware controls that save to global or repo
  scope). The server is a thin view + write path over `config.py`'s new
  `build_dashboard` / `api_set` / `api_action` helpers, so schema validation
  and scope rules are identical to the CLI — no duplicated logic. New
  `config.py dashboard` verb emits the same consolidated JSON for scripting.
  Local-only, no auth by design.
  - **UI**: multi-page toolbar (Stats / Mastery / Config / Options, hash-routed);
    a level TOC (L1–L6) on Mastery; glanceable Stats with segmented progress
    bars (mastered / in-progress / not-mastered + a mastery-quality bar that
    flags untested "mastery by absence"); a **per-rule progress bar** on every
    rule; object configs edited as **per-field controls** (not raw JSON);
    explicit per-row **Save** + reset-to-default; each key's default shown; a
    cool high-contrast bluish theme (light + dark).
  - **Human-facing rule help** (`RULE_HELP` in the analyzer): every one of the 36
    rules gains a plain-language "what it catches" line + a bad→good example
    pair, surfaced on the dashboard (raw guidance demoted to a collapsible note)
    and available to the CLI. The harness fails if any rule lacks it.
  - **Optional Playwright UI test** (`tests/pw-dashboard.js`, `make
    test-dashboard`) — self-contained (spawns its own server on a free port, a
    throwaway repo), asserts page routing, the level TOC, object-field
    alignment, and the Save-button column; **skips** if Playwright is absent so
    it never blocks the stdlib-only `make test-coach` gate (now 31 checks).

## 2026-07-10

### Added
- **prompt-coach 0.43.0** — new L5 rule **`workflow-fanout-no-verify`**
  (36 rules / 36 positives now). Fires when the user orchestrates a fan-out
  (workflow / parallel agents / sweep / subagents) to *discover* many items
  but names no verification step — fan-out buys scale, not reliability, so a
  large unpressured result is "confident-looking garbage at scale". The nudge:
  add an adversarial verify + dedup stage after the fan-out (each finding
  checked against its source, weak claims filtered before synthesis), or use
  `research-sweep`, which builds the verify pass in; lock the output schema
  before launching so results merge.
  - **Complementary to `no-workflow-for-fanout`**, not overlapping: that rule
    fires when *no* orchestration is named ("use a workflow"); this one
    requires the mechanism to be named and fires on the missing *verification*.
    The harness asserts they never double-fire on the same prompt.
  - **Mirror positive `asked-fanout-verify`** praises pairing a fan-out with a
    verify/dedup pass, so the rule can be *earned*-mastered by demonstration.
  - Grounded in the Workflow tool's own guidance, Anthropic's multi-agent
    research-system writeup (verifier pass), and `research-sweep`'s Step 7.
  - Harness 27→28 (unit fires/vetoes + mirror positive + complementarity;
    caught and fixed a trailing-`\b` regex bug that stopped the verify-veto
    matching "verify"/"adversarially").
- **prompt-coach 0.43.0** — collaborator block honesty + new
  `collaborator_gate` config (harness →29). Fixes two reported defects: the
  block said *"reply yes to proceed"* but never waited (it continued in the
  same turn), and it never said which prompt it then used.
  - **Default (`collaborator_gate: false`) — honest proceed.** The closing
    line now reads *"Proceeding with this rewrite now — reply 'no' to redo
    from your original, or 'edit' to adjust"* (no false pretense of waiting),
    and Claude must open its answer with a **`▸ Working from the rewrite.`** /
    **`▸ Working from your original …`** marker so the transcript always shows
    which prompt drove the work. Matches the v0.34→v0.42 anti-nag direction.
  - **Opt-in (`collaborator_gate: true`) — a real gate.** Claude renders the
    block, then STOPS and waits for yes/no/edit before doing any work — full
    control, at one extra round-trip per fired prompt.
  - The "which prompt was used" marker is on in **both** modes.

## 2026-07-07 (later)

### Added
- **prompt-coach 0.42.0** — trustworthy acceptance signal (three
  source-backed refinements to the v0.41 acceptance loop) + it's now visible.
  - **#0 Attribution.** When several rules fire on one prompt, the yes/no/edit
    reply now credits only the **primary** (highest-priority) fired rule, not
    all of them — a single `no` no longer wrongly penalizes every candidate,
    so precision-gating (P2) reacts to the rule that actually earned the
    reject.
  - **#1 Blind-reject.** A rejection arriving too fast to have read the block
    (estimated from the rendered length via the transcript's ms timestamps vs
    the reply timing, ~250 wpm, floored at 1.5 s) is bucketed `blind_reject`
    and **excluded** from the acceptance rate — a reflex, not a considered
    rejection (arXiv 2601.21379). Conservative: any missing/unparseable
    timing → not flagged.
  - **#2 Acceptance in stats.** New `+/prompt-coach:config acceptance+`
    verb (+ `--json`) renders the ledger: overall accept/edit/reject rate +
    a per-rule table, low-acceptance rules flagged `⚠ dormant-risk`. Wired
    into the `/stats` card. `edited` counts as a hit; blind rejects shown
    separately.
  - Also: the `✓` ack's last branch, "all active rules mastered 🎓" (a
    dead-end like the earlier "watching 1 rule"), now reports real progress —
    `coaching quiet — N/35 rules mastered 🎓`.
  - Harness **24 → 27** (attribution, blind-reject unit+integration,
    acceptance verb). Downstream-quality (acceptance ≠ quality) is tracked
    separately as a GitHub issue.

## 2026-07-07

### Changed
- **prompt-coach 0.41.1** — the clean-prompt `✓` ack is now **specific**:
  it names the rule involved instead of a bare count. User feedback: "watching
  1 rule" told them nothing. Priority: `you used <rule> (2/3 toward mastery)`
  when the clean prompt demonstrated a technique → `closest to mastery:
  <rule> …` → `watching for: <rule1>, <rule2> +N`. `_ack_line` takes the
  prompt's demonstrated rules; harness → **24** (asserts no bare
  "watching N rules"). Docs updated.

## 2026-07-06 (later)

### Added
- **prompt-coach 0.41.0** — **adaptive coaching**: three research-backed
  improvements on a shared per-rule ledger (fires · accept/edit/reject ·
  last-natural-use). Motivated by the coach's own telemetry (506 prompts):
  46 rewrites produced with 0 acceptance recorded, only 2/35 rules ever
  demonstrated, 60% of the catalog dead weight.
  - **P1 — acceptance loop.** The turn after a rewrite, the reply is recorded
    per rule: `yes`→accepted, `edit …`→edited (a *positive* signal, distinct
    from rejected), `no`→rejected; a fresh prompt records nothing (no guessing
    at implicit rejections). Yields per-rule acceptance rate. Recorded before
    the conversational short-circuit so "yes"/"no" aren't swallowed. Grounded
    in Copilot's acceptance-rate metric + CodeCompose (segment by type) +
    the blind-reject / three-outcome distinctions (arXiv 2601.21379).
  - **P2 — precision-gated activation.** A rule below `precision_floor` (0.15)
    over `min_outcomes_for_gating` (4) outcomes is demoted `dormant` and stops
    firing; a deterministic explore slot re-admits one dormant rule every
    `explore_period` (10) prompts; a rolling-window fatigue cap
    (`max_nudges_per_window` 6 / `nudge_window` 20) silences excess rewrites
    (still logged + bookkept). Generalizes `inactive` to *dismissed* rules —
    the path static-analysis research endorses over hard-disabling; explore/
    exploit + fatigue cap from contextual-bandit work.
  - **P3 — decaying mastery.** Mastery is no longer terminal. A mastered rule
    carries a review clock on an expanding schedule (`review_intervals_days`
    = 30/90/180 days of non-use); each natural use resets + advances it. If it
    lapses, the rule decays to a `watch` tier and must be freshly
    re-demonstrated to re-graduate (retrieval practice); tripping it in
    `watch` drops it to `practicing`. Grounded in skill-decay meta-analyses +
    the spacing effect. Grandfathered masteries lazily arm a clock.
  - 7 new config keys (with CONFIG_SCHEMA); harness **19 → 23** (P1 accept
    ledger, P2 gate + fatigue cap, P3 decay→watch→re-graduate). Docs: new
    "Adaptive coaching" + "Decaying mastery" sections in the Antora page +
    SKILL.md, help-card config reference.

## 2026-07-06

### Fixed
- **prompt-coach 0.40.1** — `mastery-reset` / `mastery-reset-all` now
  zero the `demonstrations` counter and drop the `mastery_basis` tag.
  - **Why:** v0.40 made `demonstrations` the mastery driver, but the reset
    helper (`_reset_rule_state`) only zeroed `fires_total` / `clean_streak`
    / `status` and *preserved* everything else — so a demonstration-earned
    rule reset to `practicing` kept its demonstrations and would instantly
    re-master on the next clean prompt, defeating the reset. Found while
    running `mastery-reset unbounded-scope` (harmless there — demos were 0 —
    but broken for any earned mastery).
  - Reset now clears `demonstrations`, `graduated_at`, `last_demo_at`, and
    drops `mastery_basis` / post-mastery counters; the dry-run preview and
    "nothing to reset" guard account for demonstrations + mastery_basis.
    Harness → **19 checks** (reset zeroes demonstrations + drops basis).

## 2026-07-05 (later 8)

### Changed
- **prompt-coach 0.40.0** — **earned mastery**. Mastery is now driven
  by *demonstrations* — the number of times a rule's mirroring positive
  detector fired (i.e. the user actively USED the good technique) — instead
  of by a clean streak (mere absence of the mistake).
  - **Why:** the old model graduated rules that were never exercised. Every
    clean prompt advanced every practicing rule's streak, so a rule mastered
    on prompts that had nothing to do with it; the only "evidence"
    (`fires_total`) counted times the user got it *wrong*. Reported by the
    user watching unrelated rules march toward mastery.
  - New signals + config (`rule-activation`): `min_demonstrations` (default
    3), `regression_guard` (default 3), `inactive_after` (default 15). A
    rule masters when `demonstrations ≥ min_demonstrations` AND it hasn't
    relapsed in the last `regression_guard` prompts. `clean_streak` is
    demoted to a recency guard; a rule neither demonstrated nor tripped over
    `inactive_after` clean prompts retires `inactive`. The legacy
    `min_fires_for_mastery` gate is retained but ignored.
  - **35 positive detectors — one per rule.** Authored the 13 missing
    mirrors (`batched-routing`, `structured-tasks`, `asked-adversarial`,
    `assigned-role`, `preferred-edit`, `refine-with-axis`,
    `named-skill-candidate`, `demanded-receipts`, `used-xml-tags`,
    `asked-concise`, `diagnosed-retry`, `stated-correctness-intent`,
    `stated-answer-shape`) so every rule can earn mastery. Positives now do
    double duty: praise + demonstration evidence.
  - **Migration:** existing masteries are grandfathered (kept, tagged
    `mastery_basis: legacy`; newly-earned ones are `demonstrated`).
    `mastery-reset <rule>` makes a rule re-earn mastery honestly. Idempotent
    (`v40_migration_done`). The `✓` ack now ranks "closest to mastery" by
    demonstrations (`2/3 demonstrated`), not clean streak.
  - Harness → **18 checks** (earned-mastery mechanic + grandfather
    migration). Docs (SKILL.md, Antora page, help card) updated: new
    `[#earned-mastery]` section, positive count 22 → 35, config reference.

## 2026-07-05 (later 7)

### Added
- **prompt-coach 0.39.0** — new L5 rule **`incremental-routing`**
  (35 rules total). Fires when a multi-step task is routed one terse
  step at a time ("continue one after another", "do the next one",
  "keep going through them") instead of batched into a `TaskCreate`
  checklist or a `Workflow`. Each such step costs a human round-trip and
  re-establishes context; the nudge offers to decompose the sequence
  once and run it autonomously with a verification gate.
  - Bare `continue` / `next` are still caught by the conversational
    short-circuit (unchanged); the rule fires only on phrasings that
    carry an explicit "do these sequentially" intent while routing per
    step. Vetoed when the user already names a batching mechanism (task
    list / plan / workflow / in parallel).
  - `anthropic_ref="chain-complex-prompts"`; sources: Anthropic
    best-practices (*Chain complex prompts* — "Claude handles most
    multi-step reasoning internally"), Claude Code best practices
    (*Explore → plan → code*), and LangChain's plan-and-execute writeup
    (the per-step round-trip cost argument). Research-backed.
  - Harness grows to **16 checks** (`make test-coach`) with a unit-level
    check that the rule fires on per-step routing and stays quiet when
    batched. Count references (`34 → 35`) updated across SKILL.md, the
    Antora page, `config.py`, and the command cards.

## 2026-07-05 (later 6)

### Removed
- **prompt-coach 0.38.1** — the `variants` data-layer cleanup
  deferred from 0.38.0. Removed the ~200 hand-written nudge strings
  the coach no longer uses (collaborator mode writes each rewrite
  fresh).
  - Deleted the `nudge={...}` preset dicts from **all 34 Rule
    constructors** (AST-span removal so every other field, comment,
    and bit of formatting stayed put), the `nudge` field from the
    `Rule` dataclass, its 5 accessor methods (`variants_for`,
    `primary_nudge_for`, `nudges`, `primary_nudge`, `has_preset`),
    and the `DEFAULT_VOICE_PRESET` constant.
  - analyzer: **4292 → 3835 lines** (−457 this release; ~865 lines
    below the pre-v0.38 size). All 34 rules still construct + fire;
    they now carry only `id/tier/name/guidance/sources/check/
    anthropic_ref` — the data collaborator mode actually reads.
  - `make test-coach` → 15/15 green; `make validate` → valid.

## 2026-07-05 (later 5)

### Changed / Removed
- **prompt-coach 0.38.0** — collaborator-only + big cleanup + a
  release test harness. User: "also remove legacy mode, the mode
  works very well and cleanup, confirm that everything still works,
  we also need a test harness that can be done after each release."
  - **Legacy `nudge` mode removed.** `coach_style` is gone; when a
    rule fires, Claude always does the collaborator rewrite. The
    entire hand-written v0.16-v0.28 emit path was deleted: the nudge
    block, the refresher block, and **16 now-dead functions** (`_box`,
    `_box_medium`, `_box_short`, `_refresher_box`, `_praise_box`,
    `_context_for_claude`, `_praise_context`,
    `_inline_context_for_claude`, `_inline_context_for_claude_refresher`,
    `pick_nudge`, `_pick_variant`, `_disclosure_level`,
    `_resolve_voice_source`, `_llm_compose_instruction`, `_is_silenced`,
    `_fires_in_window`).
  - **Dead config removed** (nothing read them anymore): `coach_style`,
    `voice_preset`, `voice_source`, and the five anti-habituation keys
    (`saturation_threshold`, `silence_window`, `silence_duration`,
    `disclosure_medium_at`, `disclosure_short_at`). The `voice` and
    `anti-habituation` config categories are gone. Rationale: under
    collaborator mode Claude writes each rewrite fresh, so there's no
    preset to pick and no repeated text to habituate to.
  - **~570 net lines deleted** from the analyzer (633 removed / 64
    added). Also fixed a long-standing `\s` SyntaxWarning (raw
    docstring).
  - **New release test harness** — `scripts/test-harness.py` +
    `make test-coach`. 15 checks drive the real hook + config surface
    in throwaway HOME/repo dirs: clean→ack, rule→collaborator block w/
    URLs, `show_source_urls` toggle, `enabled=false` silence, no
    fires_total double-count, mastery→🎓 congrats, conversational skip,
    config get/set/describe, analyze single + history, sources/paths
    `--open` (mocked browser), scripts parse, marketplace validates.
    **Run after every release.** All 15 green on this release.
  - **Docs de-staled**: SKILL.md (removed the nudge_style / voice /
    anti-habituation sections + updated Quick Start to show the 💬
    collaborator block, Configuration, verify-it's-on), help.md
    (config reference + say-it phrases), Makefile (`test-coach`).
  - Kept intact: collaborator, praise (inline), ack, tips, analyze,
    sources/paths, mastery ledger, typo tolerance, the 34-rule
    catalog. The Rule `variants` data remains (dead but harmless;
    a deeper data-layer cleanup for later).

## 2026-07-05 (later 4)

### Added
- **prompt-coach 0.37.0** — on-demand prompt analysis. User: "the
  skill now contains a lot of information about prompting so it can be
  asked to analyze a specific prompt or prompt history for the last N
  requests … review skill for that purpose, extend if needed, and add
  to examples."
  - **New `config analyze` verb + `/prompt-coach:analyze`
    command.** The passive hook only checks the few *active* rules;
    this runs the **full 34-rule catalog + positive detectors** on
    demand.
    - `analyze "<text>"` → every rule that fires against one prompt,
      with tier, the fix (guidance), and a clickable doc URL; `--json`
      for Claude to build a rewrite.
    - `analyze --last N` → reads this repo's coach log, runs the full
      catalog on the last N prompts, reports clean rate + a
      most-fired-rules frequency chart + per-prompt breakdown.
  - **The slash command wraps it with a coached narrative**: single
    prompt → per-rule "why + fix" + a rewritten prompt; history →
    pattern report + one habit to focus on next + a worked example.
  - Read-only — never touches mastery, config, or state.
  - Helpers: `_analyze_one(text)` (full-catalog fire check, ignores
    active-caps/mastery/cooldown) and `_read_last_prompts(cwd, n)`
    (parses `prompt=«…»` from log.md, skips graduation-event lines).
  - Examples added to SKILL.md (new "On-demand analysis" section),
    help.md (command list), config.md (verb + NL routing), and the
    new commands/analyze.md.
  - Verified on the maintainer's real log: "analyze --last 8" →
    "clean: 4/8, vague-reference fired 3×" — genuine coaching signal.

## 2026-07-05 (later 3)

### Added
- **prompt-coach 0.36.0** — source URLs, skill-folder access,
  runnable scripts. User: "bring back sources url to sources display,
  but make it configurable and included in quick set … urls should be
  clickable and open a browser window"; "skill also should allow
  access to its skill folders"; "and allow running its scripts."
  - **Clickable source URLs in the coach block** (`show_source_urls`,
    default **on**). The v0.34 collaborator block's `Sources:` line
    rendered bare anchor slugs (`be-clear-and-direct`); it now renders
    the full doc URL so the terminal linkifies it and the user can
    Cmd/Ctrl-click to open the Anthropic guide. Set false for just the
    slug. Added to the `quick` interactive config flow.
  - **`config sources … --open`** — opens the rule's Anthropic-guide
    URL + every cited source URL in the default browser (stdlib
    `webbrowser`, cross-platform). No rule → opens the guide's top
    page.
  - **New `config paths` verb** — exposes the skill's OWN folders and
    files as openable local paths: plugin root, scripts/, SKILL.md,
    docs/sources.md, commands/, plus the resolved global/repo
    config/state/log. `--open` launches the folder + docs in the OS
    file browser via `file://` URLs.
  - **Runnable scripts surfaced** — `paths` lists the analyzer and
    config scripts with their exact invocation commands, so the user
    (or Claude) can access AND run the coach's scripts directly, not
    just read them.
  - **Quick-set flow de-staled** — it still offered `voice_preset` /
    `voice_source` / `nudge_style` (deprecated in v0.34 / deleted in
    v0.29). Now walks the current high-value keys: `coach_style`,
    `ack_clean`, `show_source_urls`, `praise_ratio`.
  - **Config**: `show_source_urls` (bool, default true) in
    CONFIG_SCHEMA under `output`.
  - **Natural-language routing** added for sources/paths/open in
    config.md.
  - **Tests pass**: URLs present in collaborator block by default;
    `show_source_urls=false` → slug only; get/set/describe roundtrip;
    `sources <rule> --open` opens 3 doc URLs; `sources --open` opens
    base guide; `paths` lists folders + runnable scripts; `paths
    --open` opens plugin folder + SKILL.md; `paths --json` carries
    runnable commands; marketplace validates.

## 2026-07-05 (later 2)

### Fixed
- **prompt-coach 0.35.1** — honest ack carrot. The v0.35.0 ack
  advertised the highest-streak practicing rule as "closest to
  mastery" regardless of `fires_total`. But under the v0.27 evidence
  gate, a rule that reaches the streak threshold with fires_total <
  min_fires graduates to *inactive* (silently retired — it never
  applied to the user's prompts), NOT *mastered* (congrats). So the
  ack dangled a milestone that would never fire: the maintainer's
  live state showed `closest to mastery: no-chain-of-thought 14/15`
  for a rule with **0 fires** that was one clean prompt from going
  silently inactive.
  - `_ack_line` now only considers rules with `fires_total >=
    min_fires_for_mastery` (the ones that can actually master) for
    the "closest to mastery" line.
  - If active rules exist but none is masterable yet, shows a neutral
    `watching N rules` instead of a false promise.
  - Diagnosis surfaced from the log: praise fired 21× historically
    (`praise_count: 21`) but was never once visible — in `both` mode
    it went to stderr (TUI doesn't render it), and in `inline` mode
    the praise path had no inline branch (never did — the nudge path
    got inline in v0.10, praise never followed). v0.35.0 was the
    first version where praise could render at all.
  - 4 tests pass: picks masterable rule over the 0-fire carrot;
    neutral "watching N" when nothing masterable; milestone line when
    all retired; single masterable rule.

## 2026-07-05 (later)

### Added / Fixed
- **prompt-coach 0.35.0** — liveness + restored positive layer.
  User: "the current skill is too silent… I would like some
  indication that it is working, for example when prompt is correct
  post a short message about a prompt and mastery increase, research
  proper messaging, make it configurable but on for default"; and
  "also when mastery achieved, post an appropriate congrats message."
  - **Root cause found**: when v0.29 deleted `nudge_style` and
    hardcoded rendering to inline, the **praise path never got an
    `inline` branch** (it only handled `both` / `silent`). So from
    v0.29 through v0.34, the ENTIRE encouragement layer — positive
    detectors, first-after-fire, AND the mastery-congrats — was
    computed then silently dropped. The "too silent" complaint was a
    real regression. Fixed: praise now renders inline, with a distinct
    celebratory line for mastery (🎓), first-after-fire (✨), and
    ordinary positives (✨).
  - **New: clean-prompt acknowledgment** (`ack_clean`, default
    **on**). On a clean prompt where nothing else fired, the coach
    emits one compact ambient line:
    `✓ prompt-coach · clean prompt · closest to mastery: <rule> N/15`.
    Rate-limited by `ack_ratio` (default 1 = every clean prompt; raise
    for a quieter pulse).
  - **Messaging research** (grounds the design; cited in SKILL.md):
    the ack is deliberately *informational, not praise*. Praise is
    evaluative and must stay sparing (Kohn 1993; Deci & Ryan 2000 on
    controlling vs informational feedback). The ack is a heartbeat —
    like a test runner's green dot — so it can be frequent without
    the wear-out repeated praise causes. Showing "N/threshold to
    mastery" leverages the endowed-progress effect (Nunes & Drèze
    2006). Distinct ✓ glyph keeps it on the status channel, not the
    alert channel (Sasse & Rashid 2013 on alert fatigue).
  - **Priority ladder**: nudge/collaborator > refresher > praise >
    tip > ack. The ack only speaks when nothing else did, so the
    coach never stacks two messages on one prompt.
  - **Bug fixed (found while reading)**: the v0.34 collaborator
    intercept re-ran the state-update loop that the canonical
    bookkeeping loop already runs, double-counting `fires_total` and
    `clean_streak` (a single prompt showed fires_total=2). The
    intercept now only builds the rewrite instruction; state is
    owned solely by the canonical loop. Mastery events still flow to
    the praise layer, so the congrats fires in collaborator mode too.
  - **Config**: `ack_clean` (bool, default true) + `ack_ratio` (int,
    default 1), both in CONFIG_SCHEMA under the `output` category.
  - **Six tests pass**: clean prompt → ✓ ack with progress; fired
    rule increments fires_total by exactly 1 (double-count gone);
    mastery event → 🎓 congrats renders inline; ack_clean=false
    silences clean prompts; ack_ratio=3 → 2 acks over 6 clean
    prompts; marketplace validates.

## 2026-07-05

### Fixed
- **prompt-coach 0.34.1** — picker-answer heuristic
  false-positive flood. User: "since last release i did not see a
  single nudge, is there a problem?" Diagnosed: 10 of the last 13
  log entries in the maintainer's alexmskills repo were
  `outcome=skipped:option-list-answer`. The v0.24 heuristic was
  matching virtually every one of my assistant responses because
  they used the "colon + bulleted list" pattern of structured
  prose (Changes: [1] [2]; Cost model: bullets; Multiple issues:
  numbered list).
  - **Tightened three ways**:
    1. Require `?` (question mark) instead of `[?:]` (question OR
       colon). Colons appear in "Changes:", "Cost model:",
       "Sections:" prose that is NOT a picker.
    2. Reduced max distance between `?` and list from 2000 chars
       to 600 chars. Real pickers have the question close to the
       options.
    3. Support both orderings: "Which? A/B/C" (form A: question
       first) and "A/B/C. Which?" (form B: list first). The old
       regex only matched form A.
    4. Applied to the TAIL of the assistant text (last 1500 chars)
       only. A picker in the middle of a long response followed
       by unrelated prose is not a picker interaction with the
       user's next prompt.
  - **Impact measured on the maintainer's real session
    transcript** (511 assistant turns): pre-hotfix regex fired
    132 times (25% false-positive rate — catastrophic); post-
    hotfix regex fires 45 times, and of those, most are
    yes/no-continuation turns that `is_conversational` catches
    anyway when the user replies. Estimated 87 additional false
    positives eliminated.
  - **9 test cases verified**: 3 real picker patterns (question
    first + bullets, list first + question, question mid + `(a)
    (b)`) fire; 6 structured-prose patterns (colon + bullets, no
    question mark) don't fire.
  - Regression protection: also fixed the trailing-newline
    requirement so pickers ending without a final `\n` after the
    last option are still caught.

## 2026-07-04 (later 6)

### Added
- **prompt-coach 0.34.0** — **collaborator mode** (C+D
  architecture). User: "actually i like combination of c and d";
  "no need for mode, always inline, none other work"; "2 is not
  relevant we are analizing same promt user already sent to
  antropic, lets go right to 34."
  - **Insight**: since the user's prompt is already going to
    Claude on this turn (Claude Code is the LLM), we don't need
    a separate Anthropic API call. The hook adds a
    `additionalContext` instruction telling Claude to run the
    coach analysis + produce a rewrite as part of the same
    response. Zero extra latency. Zero extra cost. Zero new
    dependency.
  - **New default**: `coach_style: "collaborator"`. When the
    regex fast-filter identifies ≥1 candidate rule, the hook
    emits a template instructing Claude to:
    1. Decide which candidate rules actually apply (with full
       session context — vetoes false positives that context
       resolves)
    2. Write an improved version of the user's prompt with the
       changes baked in
    3. Cite the Anthropic guide anchors (`anthropic_ref` field
       from v0.20) for each change
    4. Render as a coach block at the very start of the response
    5. Then answer the user's actual question, using the
       improved prompt unless the user rejects
  - **Response signal via next turn**: user replies "yes" /
    "no" / "edit" — this becomes their accept/edit/reject signal
    for the next turn's analyzer to detect via the v0.24 picker-
    answer transcript reader. (v0.35 will wire this loop; v0.34
    just ships the coach block.)
  - **Legacy path preserved**: set `coach_style: "nudge"` to
    revert to the v0.16-v0.29 emit path (variant picker, voice
    presets, tips catalog, anti-habituation). Deprecated; will
    be removed post-v1.0.
  - **State updates preserved**: fires_total, clean_streak, and
    v0.27 evidence-based graduation all update in collaborator
    mode. Mastery ledger stays truthful.
  - **Version jump**: 0.29 → 0.34 per user instruction ("go
    right to 34"). Intermediate v0.30-v0.33 releases from the
    roadmap sketch are folded into this one.
  - **Six tests pass**: collaborator context emits on regex-hit
    prompt, log outcome=collaborator:candidates=N, coach_style=
    nudge preserves legacy path, fires_total increments,
    enabled=false silences everything, marketplace validates.

## 2026-07-04 (later 5)

### Changed
- **prompt-coach 0.29.0** — nudge_style deleted, rendering always
  inline, new master `enabled` switch. User: "no need for mode, always
  inline, none other work." Right — inline is the only rendering that
  worked reliably in a Claude Code CLI; `both` (stderr box), `silent`
  (Claude sees, user doesn't), and `log-only` were dead surface.
  - **Config surface shrinks**:
    - Removed: `nudge_style` from `DEFAULT_CONFIG` and `CONFIG_SCHEMA`.
    - Added: `enabled` (bool, default True) in the same slot. When
      false, the hook returns immediately — no analysis, no logging,
      no output. Use `pause_until_prompt` for temporary silence;
      `enabled: false` for durable silence.
  - **`main()` short-circuit** for `enabled: false` at the top,
    before any state load. Zero cost when disabled.
  - **Rendering hardcoded to inline** — the pre-v0.29 rendering
    branches (`if mode == "both"` stderr calls, `if mode == "silent"`
    context-only path) are still in the code but unreachable now
    that `cfg["nudge_style"]` is hardcoded to `"inline"` right after
    the enabled check. Cleanup of the dead branches lands in a
    future release; this shipment is a surface-area deletion, not a
    refactor.
  - **Legacy config compat**: if `~/.claude/prompt-coach/config.json`
    contains `nudge_style: <anything>`, it's silently ignored. No
    warning, no error, no forced migration — the user's inline output
    keeps working.
  - **Outcome format stability**: the log's `outcome=` field still
    reads `nudged:inline:full:v1:p=colleague:src=static` (with "inline"
    hardcoded), preserving the log-review + stats regex.
  - **Say-it phrases updated**: SKILL.md's Quick Start and help.md's
    intro replace the 4-mode "set prompt-coach to X" cheatsheet with
    two on/off phrases + a pointer at `pause_until_prompt`.
  - **4 tests pass**: analyzer runs cleanly on fresh install with
    `enabled: true` default; `enabled: false` short-circuits cleanly
    (no state written); legacy `nudge_style: "log-only"` config is
    ignored (inline still renders); marketplace validates.

## 2026-07-04 (later 4)

### Added
- **prompt-coach 0.28.0** — proactive tips (advanced-technique
  suggestions). User: "some of more advance concept will not fire if
  a user did not provide complex enough prompt, we need not just a
  correction on the prompts but also a nudge to a more advanced
  prompting." Confirmed: enable by default; ship BOTH standalone
  matching (Option A) AND graduation-triggered scaffolding (Option B).
  - **`Tip` dataclass** parallel to `Rule` — id, technique, body,
    guidance, sources, check callable. Distinct from rules by intent:
    rules fire on prompt problems; tips fire on-topic for techniques
    the user could try.
  - **6 tips catalog**:
    - `tip-few-shot` — creative generation without an example
    - `tip-xml-tags` — small paste (3-6 lines) without delimiters
    - `tip-classical-role` — short review ask without role
    - `tip-plan-mode` — short risky-action ask without a plan clause
    - `tip-chain-of-thought` — explanation/why question without think-first
    - `tip-verify-loop` — small implementation ask without verification
  - **Mode A (matching)** — heuristic on the prompt: fires if
    on-topic + cooldown clear + variable-ratio dice roll hit
    (`tip_ratio=5` default: 1 in 5 opportunities). Only fires when NO
    rule fired this prompt (nudge > tip).
  - **Mode B (graduation-unlock)** — `_TIP_ON_MASTERY` map pairs
    each L1 rule to a next-level technique tip. When the rule masters,
    the paired tip fires the same turn regardless of prompt content.
    Learning-sequence scaffolding baked in:
    ```
    vague-reference        → tip-few-shot
    no-definition-of-done  → tip-verify-loop
    missing-guardrails     → tip-plan-mode
    unbounded-scope        → tip-chain-of-thought
    improve-without-metric → tip-classical-role
    no-answer-shape        → tip-xml-tags
    ```
  - **Visual treatment**: 💡 (light bulb) — distinct from 🎯 (rules)
    and ✨ (praise). Same inline / stderr / silent / log-only modes
    as rules.
  - **State tracking**: per-tip `fires_total`, `last_fired_at`,
    `last_fired_prompt`, `opportunities_total` in global state
    under `tips.<id>`.
  - **Config**: `tips_enabled` (default `True`),
    `tip_cooldown_prompts` (100), `tip_ratio` (5). Standard
    CONFIG_SCHEMA entries so /config options / describe / set /
    reset all work.
  - **Log format**: `outcome=tipped:<mode>:<tip-id>:<match|graduation-unlock>`
    when the tip is the only thing that fired. When a nudge OR
    mastery-triggered tip fires alongside a rule, the rule's outcome
    stays authoritative (tip is a state-side event).
  - **7 test categories**: TIPS catalog present, heuristics correctly
    trigger + don't false-positive (12 test prompts), Mode B fires
    paired tip on graduation, Mode A fires on matching prompts when
    no rule catches, cooldown prevents back-to-back fires,
    tips_enabled=false silences everything, marketplace validates.

## 2026-07-04 (later 3)

### Added
- **prompt-coach 0.27.0** — evidence-based mastery + `inactive`
  status + graduation event logging. User: "it feels like we need
  better protection against false mastery, something is missing here
  either detection or false counting; it also can't be clearly
  concluded from the logs why certain mastery is matured."
  - **`min_fires_for_mastery` config** (default 1). Graduation now
    requires both `clean_streak >= graduation_threshold` AND
    `fires_total >= min_fires_for_mastery`. Set to 0 to revert to v0.26
    behavior; set higher (3+) for stricter mastery.
  - **New formal status: `inactive`**. Rules that hit
    `graduation_threshold` clean prompts with `fires_total == 0`
    transition to `inactive` instead of `mastered`. Semantic: "rule
    doesn't apply to your patterns" rather than "you internalized it".
    - Frees the active-rules slot (like `mastered` does), so higher-
      tier rules can activate
    - Does NOT count as mastery, does NOT get refresher fires
    - Rules with `1 <= fires_total < min_fires_for_mastery` stay
      `practicing` (evidence exists but insufficient for mastery)
  - **Graduation event logging** — every status transition writes a
    line to `log.md`:
    ```
    - [ts] event=graduation rule=<id> from=<prev> to=<new> fires_total=<n> clean_streak=<n>
    ```
    Grep `event=graduation` in any repo's log to audit the mastery
    timeline. First-time answer to "why did this rule master?"
  - **Auto-migration** on first v0.27 run. Rules currently
    `status="mastered"` with `fires_total == 0` transition to
    `inactive`. Non-destructive: `fires_total` and `clean_streak` stay
    put; only `status` changes. Each migrated rule gets a graduation
    event logged (`from=mastered to=inactive`) so the audit trail is
    preserved. Idempotent via `g["v27_migration_done"]` marker.
  - **`_mastery_snapshot()` extended** — new `inactive` category
    alongside `mastered`, `in_progress`, `dormant`. Totals include
    `inactive` count.
  - **`cmd_mastery` output** — shows `inactive` as its own section
    with per-tier breakdown so users see rules that graduated on
    clean_streak alone (don't apply) separately from real masteries.
    Header line updated: `Rules: N mastered · N in progress · N
    inactive · N dormant / N shipped`.
  - **`active_rules_split()` updated** — `inactive` rules are
    excluded from the practicing pool (same as `mastered`) so they
    don't block newer rules from activating. But they don't
    participate in mastered refreshers either.
  - **6 test categories verified**:
    1. New rule with 15 clean prompts + 0 fires → `inactive` (not
       `mastered`). 6 rules correctly transitioned on real analyzer
       runs.
    2. Graduation events logged with `event=graduation rule=... 
       from=... to=... fires_total=... clean_streak=...` format.
    3. Auto-migration on first run: legit masteries preserved,
       `mastered`-with-0-fires rules transitioned to `inactive`,
       migration marker set (idempotent), migration events logged.
    4. `min_fires_for_mastery=3` config: rule with 2 fires + 20 clean
       stays `practicing` (has evidence, but below threshold).
       Correctly does NOT go to `inactive` (fires > 0) or `mastered`
       (fires < min).
    5. Marketplace validates.
    6. `cmd_mastery` renders the new `inactive` section with per-tier
       breakdown.

## 2026-07-04 (later 2)

### Added
- **prompt-coach 0.26.0** — top-level `/prompt-coach:mastery`
  command + mastery evidence-quality analysis. User asked: "do not see
  :mastery or is it a different name , should be an easy way to check
  current mastery, analyze it and check if some of it needs reset."
  - **New slash command** `commands/mastery.md` — direct top-level
    access. `/prompt-coach:mastery` runs the same code as
    `/prompt-coach:config mastery`; you don't have to type the
    `config` prefix anymore.
  - **Enhanced `cmd_mastery` output** — new ANALYSIS section at the
    bottom that classifies mastered rules by evidence quality:
    - **Well-tested** (`fires_total ≥ 3`) — solid mastery
    - **Barely-tested** (`1 ≤ fires_total < 3`) — thin evidence but
      plausible
    - **Untested** (`fires_total == 0`) — rule graduated with
      `clean_streak` alone; probably means the rule is irrelevant to
      the user's patterns rather than truly mastered. Section lists
      up to 12 untested rules with a reset suggestion.
    - **Close to mastery** — in-progress rules with `clean_streak ≥ 12`
      surfaced separately so you know what's about to graduate. A
      couple more clean prompts and they lock in.
  - **JSON output extended**: `--json mastery` now includes an
    `analysis` key with four arrays (`well_tested`, `barely_tested`,
    `untested`, `close_to_mastery`) each holding rule ids for
    programmatic downstream use.
  - **Verified on real state**: user has 29 mastered rules; analysis
    correctly classifies 7 well-tested, 4 barely-tested, 18 untested
    (many of the L3/L5 rules that never fired because they don't match
    the user's prompting patterns). Two rules surfaced at streak
    12/15.
  - **Natural-language routing** in the new command: *"show mastery"*
    / *"how am I doing"* / *"check my mastery"* / *"which rules
    mastered"* / *"reset <rule-id>"* / *"analyze mastery"* all route
    to the appropriate script call.
  - **SKILL.md Quick Start** updated: 4 commands table → 5 commands
    table, mastery added.
  - **help.md COMMANDS block** updated to include
    `/prompt-coach:mastery`.

## 2026-07-04 (later)

### Added
- **prompt-coach 0.25.0** — Quick Start documentation. User asked
  for a "quick start document section for setup and main functions".
  Added to three places so it surfaces wherever someone discovers the
  coach:
  - **`skills/prompt-coach/SKILL.md`**: new "Quick start (v0.25+)"
    section at the very top (right after the H1), covering:
    - 60-second setup (marketplace add + install + reload-plugins)
    - What you'll see when a rule fires (the actual box)
    - The four slash commands (`stats` / `config` / `help` /
      `report-issue`) with "when to use" hints
    - Say-it phrases grouped by category (modes, voice, pause/
      disable, bug reporting)
    - First-day tweaks for common situations (non-native, inline
      preference, nudged-too-often)
    - Pointer at the companion `log-review` skill
  - **`docs/modules/ROOT/pages/prompt-coach.adoc`**: same
    content in Antora format so it publishes to
    alexmond.org/alexmskills/prompt-coach/. Placed between
    Install and What-it-watches-for.
  - **`commands/help.md`**: updated the intro to mention the
    Quick Start section + point at its path in the plugin cache.
  - Also refreshed the rule count in the help card intro from
    "28 rules" to "34 rules" (v0.20 added 6) and mentioned
    "picker-answer short-circuit" (v0.24 addition) alongside
    conversational.
- No code changes; docs-only release.

## 2026-07-04

### Added
- **prompt-coach 0.24.0** — transcript-aware picker-answer skip.
  User asked: "when Claude asks me multiple choice questions I have no
  way of adapting my prompt but it still triggers a nudge" (and the
  same for pre-drafted continuations). The picked option's text became
  the effective prompt, so any rule the option label happened to match
  fired — a class of false positive the user couldn't route around.
  - **New function `picker_answer_reason(cwd)`** — reads the current
    session transcript at `~/.claude/projects/<slug>/<session>.jsonl`
    (found by cwd-slug + most-recent mtime), tails the last 80 lines,
    walks back to the last `type: assistant` entry, and returns:
    - `"multi-choice-answer"` if the assistant turn contained an
      `AskUserQuestion` tool_use block (definitive)
    - `"option-list-answer"` if the assistant text contained `?` or
      `:` followed by a bulleted/numbered/lettered list with ≥2 items
      (heuristic — catches pre-drafted continuations the model writes
      inline)
    - `None` otherwise
  - **Integrated into `main()`** just after `is_conversational()` —
    same short-circuit pattern. Logs `outcome=skipped:multi-choice-
    answer` or `outcome=skipped:option-list-answer`.
  - **Never raises** — a missing/broken transcript, permission error,
    or malformed JSON resolves to `None` so the coach continues to
    analyze prompts normally. A stale lookup can never block a real
    prompt.
  - **Efficient tail-read** — transcripts are 15+ MB in long sessions;
    `_tail_lines()` seeks in 8 KB chunks from EOF instead of reading
    the whole file.
  - **`/report-issue` and `/stats` also ignore these outcomes** — the
    same `outcome in (skipped:conversational, skipped:multi-choice-
    answer, skipped:option-list-answer)` check that filtered the bug-
    report queue now filters the picker skips too.
  - **10 test categories verified**:
    1. Transcript path lookup finds the current session
    2. `_tail_lines()` reads 20 lines cleanly from a 15 MB file
    3. `_last_assistant_turn()` returns a real entry
    4. **Replay of 17 real AskUserQuestion turns from this session's
       transcript → all 17 classified as `multi-choice-answer`**
    5. Option-list heuristic catches `?` + bullets, `?` + numbered,
       and `:` + lettered forms
    6. Non-picker turns (plain prose, single-line colon, non-
       AskUserQuestion tool_use like Bash) → not flagged
    7. Missing transcript → None (graceful)
    8. E2E: prompt "fix it" with prior AskUserQuestion in transcript
       → `skipped:multi-choice-answer` (not a nudge)
    9. E2E control: same prompt with NO prior picker → coach fires
       normally (no false skip)
    10. Marketplace validates
  - **False-positive trade-off**: the option-list heuristic will also
    match assistant summaries that end with a bulleted list (e.g.
    "Verification steps: - X - Y - Z"). The coach may miss a nudge on
    a real prompt that follows such a summary — accepted trade-off
    because false SKIPS are far less costly than false FIRES.

## 2026-07-03 (later 11)

### Removed
- **prompt-coach 0.23.0** — `/prompt-coach:daily-review`
  extracted to a standalone user skill at `~/.claude/skills/log-review/`.
  User asked: "the review should not be shipped to internet, it has
  private info like repo locations" and clarified "it should be
  independent skill I run instead of typing review all the time" +
  "do not save it to plugins, just drop it under ~/.claude".
  - **Rationale**: the daily-review output contains repo names and
    per-repo activity. Keeping it inside the coach means the coach
    generates content that can leak repo topology when pasted into
    a GitHub commit, issue, or PR. Moving it out enforces the
    separation the user wanted ("no reference from coach").
  - **Deleted from prompt-coach**:
    - `scripts/daily-review.py` (moved + evolved to
      `~/.claude/skills/log-review/scripts/log-review.py`)
    - `commands/daily-review.md`
    - Cross-repo daily review section from SKILL.md (replaced with a
      short pointer to the new skill's location)
    - COMMANDS row from help.md (replaced with a "moved out" pointer)
  - **New user skill** at `~/.claude/skills/log-review/`:
    - Standalone SKILL.md + `scripts/log-review.py`
    - **Redacted by default** — repo names become `repo-1`, `repo-2`,
      … (ordinal by activity rank); rule ids stay in the clear since
      they're public.
    - `--show-repos` to reveal real names for local inspection
    - Watermark migrated: `~/.claude/prompt-coach/daily-review/` →
      `~/.claude/log-review/` on first run; auto-detects legacy
      file and copies it over
    - Invocation: user says "log review" / "daily review" / "what's
      new" — Claude picks up the skill from the available-skills
      list (no plugin registration needed)
    - New `--today` flag (was implicit default; now explicit)
  - **Verification** (6 categories):
    - Watermark migration: legacy v0.22 file copied to new location
    - Default redaction: grep for a fleet of real repo basenames in
      the default output → 0 leaks
    - `--show-repos` reveals real names as expected
    - `--json` redacted: keys are `repo-1`, `repo-2`, ..., search
      root is null
    - `--json --show-repos`: real names + search root exposed
    - Redaction map is stable within a run (repo-1 = most active)

## 2026-07-03 (later 10)

### Added
- **prompt-coach 0.22.0** — daily-review watermark. User asked
  "after done should probably rename the logs so we do not reprocess
  them again". Chose a watermark file instead of renaming, because
  the coach's `UserPromptSubmit` hook writes to `log.md` continuously
  and renaming during a session risks a race with the analyzer.
  Watermark achieves the same semantic result — "only new stuff
  since last review" — without touching any log files.
  - **Watermark file** at
    `~/.claude/prompt-coach/daily-review/last-reviewed.json` — owned
    by the daily-review feature, not the coach's top-level namespace.
  - **Default behavior change**: when no explicit window flag is
    given, `since` = watermark (or today's local midnight if unset),
    `until` = now. On successful render, the watermark advances to
    `until`.
  - **Explicit flags skip the watermark**: `--since`, `--until`,
    `--days`, `--yesterday` are ad-hoc queries that don't disturb
    the daily cadence.
  - **Escape hatches**: `--no-mark` (don't advance this run),
    `--reset-mark` (delete + exit), `--show-mark` (print + exit).
  - **9 test categories verified**: unset watermark shows correct
    message, default run advances, --show-mark reads back correctly,
    watermark filters entries to since watermark, --no-mark preserves,
    --since skips advance, --reset-mark clears, idempotent on second
    reset, --json path also advances.
  - Live-verified on the maintainer's real data: default run against
    ~/IdeaProjects showed 105 prompts across 8 active repos, 21%
    emit rate triggered the health warning, watermark advanced.

## 2026-07-03 (later 9)

### Added
- **prompt-coach 0.21.0** — `/prompt-coach:daily-review`
  cross-repo brief. User asked for a daily-runnable analytics
  view over prompts across all repos, since the existing
  `/prompt-coach:stats` command is point-in-time from global
  state.json and doesn't see the per-repo log.md files.
  - **New script** `scripts/daily-review.py` — reads every
    `.claude/prompt-coach/log.md` under a search root (default
    `~/IdeaProjects`, depth 6), parses each entry (regex handles
    the optional `corrected=[...]` field between positives and
    praise), filters by a `[since, until)` window, aggregates,
    and renders a categorized report.
  - **Report sections**: Volume (prompts, nudges + emit rate,
    praises, refreshers, skipped, silenced, no-emit); Top-fired
    rules (with per-rule mastery status from global state);
    Positive detections; Top typo corrections; By repo (share of
    prompts + per-repo nudge/praise/refresh/silence breakdown);
    Flagged for review (candidates.jsonl counts per repo); Health
    signals (emit-rate warnings, saturation events, rules close to
    mastery).
  - **CLI modes**: `--days N`, `--yesterday`, `--since YYYY-MM-DD`,
    `--until YYYY-MM-DD`, `--search-root <path>`, `--repos <p1,p2>`
    (comma-separated), `--json`.
  - **Verified end-to-end on the maintainer's real data**: 11
    repos with coach logs, 209 prompts across 7 days, all sections
    render correctly. Empty windows produce a "nothing recorded"
    message with debug hints rather than an error.
  - **New slash command** `commands/daily-review.md` — orchestration
    for Claude with natural-language routing: "daily review",
    "yesterday", "last week", "since YYYY-MM-DD", "just for
    <repo>", "as json". Follow-up suggestions calibrated to the
    report content (high emit rate → check `config mastery`;
    candidates queued → run `report-issue`; close to mastery →
    surface it).
  - **Read-only across the fleet.** No writes to any repo, safe to
    schedule.

## 2026-07-03 (later 8)

### Added
- **prompt-coach 0.20.0** — align with Anthropic's live prompt
  engineering best-practices guide. Two-part change: 6 new rules
  closing gaps in the coach's coverage, and a new `sources` verb
  that surfaces the citation trail per rule.
  - **6 new rules** covering high-value techniques Anthropic emphasizes
    that the coach didn't catch:
    - **`no-xml-structure`** (L3) — fires when a prompt pastes ≥7 lines
      of code (fence or indented block) without XML-style delimiters.
      Anthropic's `structure-prompts-with-xml-tags`.
    - **`no-classical-role`** (L3) — fires on critique/review/audit
      asks (>15 words) that don't invoke a role via "you are a X". The
      classical inline role-priming technique, distinct from
      `no-role-for-critique` (which flags absence of `/roles:as`).
      Anthropic's `give-claude-a-role`.
    - **`test-goalseeking`** (L3) — fires on "make tests pass" / "get
      CI green" without correctness intent. Anthropic explicitly warns
      about this as a gaming/hallucination vector. `avoid-focusing-on-
      passing-tests-and-hard-coding`.
    - **`no-verify-before-claim`** (L3) — fires on assertion-shaped
      questions ("does X exist", "which files use Y") that don't demand
      the receipt (file:line, quoted code). Distinct from
      `no-uncertainty-budget` (which is about admitting uncertainty).
      `minimizing-hallucinations-in-agentic-coding`.
    - **`overthinking-warning`** (L4) — fires on ≥60-word prompts with
      3+ elaboration/thoroughness markers ("make sure to", "be very
      careful", "please also", "furthermore", etc.). The inverse of the
      coach's usual push-toward-more-structure direction. Anthropic's
      `overthinking-and-excessive-thoroughness`.
    - **`no-edit-preference`** (L6) — fires on "create/write/make new
      script/helper/file" without an edit-existing preference stated.
      `reduce-file-creation-in-agentic-coding`.
  - **`Rule.anthropic_ref` field**: every rule now optionally carries
    a section slug from Anthropic's prompting-best-practices page.
    25/34 rules link to a canonical Anthropic-guide section; 9 are
    Claude-Code-specific or novel coach concepts with no direct
    upstream mapping.
  - **`/prompt-coach:config sources`** — new verb that shows the
    citation mapping. No arg: full overview (linked + unlinked, base
    URL). With rule id: per-rule detail card (anthropic_ref, cited
    sources, URLs). `--json` for scripting.
  - **13 new source constants** added for Anthropic's live catalog:
    `SRC_ANTHROPIC_XML`, `SRC_ANTHROPIC_ROLE`, `SRC_ANTHROPIC_OVERTHINK`,
    `SRC_ANTHROPIC_OVEREAGER`, `SRC_ANTHROPIC_TESTGAME`,
    `SRC_ANTHROPIC_HALLUCINATE`, `SRC_ANTHROPIC_FILECREATE`,
    `SRC_ANTHROPIC_CONTEXT`, `SRC_ANTHROPIC_FORMAT`,
    `SRC_ANTHROPIC_VERBOSITY`, `SRC_ANTHROPIC_PARALLEL`,
    `SRC_ANTHROPIC_SUBAGENT`, `SRC_ANTHROPIC_AUTONOMY`. All point at
    `platform.claude.com` section anchors (current stable host).
  - **Conservative-by-default triggers**. Each new rule was written
    with tight regex heuristics and validated with 2 trigger examples
    + 3 non-trigger examples. Thresholds tuned after initial run:
    - no-xml-structure: paste ≥7 lines (was 8; 7 catches user-real 
      snippets like 7-line functions)
    - overthinking-warning: prompt ≥60 words + 3 markers (was 100)
    - test-goalseeking: added "get ci green" variant
  - **Voice presets**: all 6 new rules ship both `colleague` and
    `plain` variants (3 each) so they inherit v0.17's non-native-
    speaker support automatically.
  - **34 rules total** (was 28); **25 linked to Anthropic sections**;
    all new rules include the anthropic_ref field.

## 2026-07-03 (later 7)

### Added
- **prompt-coach 0.19.0** — `/prompt-coach:config` grew four
  new verbs to answer "what options exist?" and "how am I doing?"
  without needing to already know the answer.
  - **`options <key>`** — enumerates legal values with per-choice
    explanations. For enums (`nudge_style`, `voice_preset`,
    `voice_source`), lists each choice and what it does. For int/bool/
    list keys, shows current + default + example + description.
    Available in `--json` for the interactive flows.
  - **`quick` interactive flow** — orchestrated by the slash command
    file. Claude reads `options --json` for each of the categorical
    settings and presents `AskUserQuestion` pickers. Each answer routes
    to `:config set`.
  - **`full` interactive flow** — same pattern across every schema
    key. Enum keys → picker; int/bool → keep-current/type-new/reset-to-
    default. Longer flow; user can skip categories.
  - **`mastery`** — reads global `state.json` and renders a dashboard:
    mastered rules (with mastery date), in-progress rules (fires_total
    > 0, sorted by streak descending so closest-to-mastery surfaces
    first), dormant count by tier.
  - **`mastery-reset <rule-id>`** — zeros fires_total, clean_streak,
    status, mastered_at for one rule. Preserves prompt_count + other
    rules + non-schema keys. Dry-run preview first.
  - **`mastery-reset-all`** — same across every rule with accumulated
    state. Preserves prompt_count. Dry-run preview first.
  - **Schema addition**: enum entries in `CONFIG_SCHEMA` now carry an
    optional `choice_descriptions: dict[str, str]` — backward-compat
    (missing = no descriptions, still works). `nudge_style`,
    `voice_preset`, `voice_source` populated.
  - **Bug fix**: initial word-wrap for choice descriptions glued short
    tokens together (`+context`, `anti-disagreementguardrails`).
    Replaced with `textwrap.wrap()` for correctness.
  - **17 test categories verified**: schema coverage of new
    choice_descriptions, options for enum keys shows all choices +
    descriptions + current marker, options for int/bool shows
    default/example/description, options --json produces structured
    output with is_current/is_default flags, options for unknown key
    → exit 2, mastery on empty state (no state.json), mastery with
    populated state (mastered + in-progress + dormant counts + mastery
    dates), mastery --json, mastery-reset dry-run + actual with
    preservation checks, mastery-reset unknown-rule → exit 2, mastery-
    reset idempotent on clean rule, mastery-reset-all dry-run + actual
    with prompt_count preservation, backward-compat of existing verbs
    (show/describe/diff), analyze-prompt.py regression, E2E fire → mastery.

## 2026-07-03 (later 6)

### Added
- **prompt-coach 0.18.0** — `/prompt-coach:config` structured
  surface. The config catalog grew to 22 keys across 8 categories over
  v0.5→v0.17; say-it phrases still work for individual settings but the
  user had no scannable, categorized view. Fixed by adding a
  `CONFIG_SCHEMA` metadata dict alongside `DEFAULT_CONFIG` — every key
  carries `{category, type, choices, description, example, since}`.
  Future options are picked up automatically once they land in the
  schema, so the dashboard, describer, and validator never drift.
  - **9 verbs**: `show` (categorized dashboard), `show <category>`,
    `get`, `describe`, `set`, `reset`, `reset-all`, `diff`, `export`.
  - **Deep-merge writes** — preserves keys the schema doesn't know
    about (forward-compat with future versions).
  - **Schema-driven validation** on `set` — type coercion for
    `str/int/bool/list[str]/obj`, choice enforcement, clear error
    messages, exit 2 on bad input.
  - **8 categories**: output, voice, rule-activation, mastery, praise,
    typo-tolerance, anti-habituation, llm-fallback.
  - **Scoped**: `--scope global` (default) or `--scope repo` writes to
    the right config file. Resolution stays `default → global → repo`.
  - **`--dry-run`** on set/reset/reset-all previews without touching disk.
  - **`--json`** flag on show/get/describe/diff for scripting.
  - **Verified with 18 test categories**: schema coverage (every
    DEFAULT_CONFIG key has metadata, no orphans), show/describe/get,
    set with all 5 type coercions incl. 8 bool aliases, invalid-value
    rejection, scope isolation (repo doesn't leak to global), dry-run,
    forward-compat key preservation, diff, reset idempotency, export
    JSON validity, category filter + bad-category exit, reset-all
    dry-run doesn't delete, --json machine-readable output, and
    analyze-prompt.py still runs cleanly with the new schema imports.

## 2026-07-03 (later 5)

### Added
- **prompt-coach 0.17.0** — voice presets + voice source + inline
  medium/short bug fix. Rolls three things into one release.
  - **Voice presets (`voice_preset`).** `Rule.nudge` now accepts
    `str | list[str] | dict[preset → list[str]]` — full backward-compat with
    v0.16's list form. Two presets ship: `colleague` (default; the current
    direct-ends-on-a-question voice) and `plain` (simple English, short
    sentences, no idioms, no jargon — for non-native speakers). L1 + L2 (10
    rules) ship both presets with 3 variants each = 60 phrasings. L3-L6 (18
    rules) fall back to `colleague` when `plain` is requested; those variants
    will be added as evidence surfaces which fire most.
  - **Voice source (`voice_source`).** Three options for who authors the
    nudge text at fire time:
      - `static` (default) — pre-written variants from the catalog; 0 tokens
      - `llm-compose` — Claude writes fresh, situated to *this* prompt with
        6 anti-disagreement guardrails baked into the additionalContext:
        header verbatim, never override the rule, ≤N words per disclosure
        level, must match preset voice, must end on a concrete ask, prompt
        shape provided so Claude can situate. Costs +200-800ms and ~150-400
        output tokens per fire.
      - `hybrid` — `static` on full fires (deterministic, teaching), 
        `llm-compose` on medium/short refreshers (livelier when repeating).
  - **Fixed v0.16 medium/short inline bug** — the medium and short inline
    context strings referenced "the variant text" but never interpolated
    the actual picked variant, so Claude improvised from `guidance` alone.
    Occasionally led to Claude *disagreeing with the rule* ("context
    resolves this one, proceeding") instead of delivering the coaching.
    Both paths now embed the picked variant text verbatim; the LLM-compose
    path is the intentional way to get situated composition, with
    guardrails that prevent the disagreement mode.
  - **Emit path logs `p=<preset>:src=<source>`** on every fire outcome,
    so `/prompt-coach:stats` can mine which combination the user
    actually converges on.
  - **Say-it phrases**: *"set prompt-coach voice to plain"*,
    *"set prompt-coach source to llm-compose"*, *"set prompt-coach source
    to hybrid"*, etc.
  - **Verification**: 6 test categories pass — schema resolves all 3 nudge
    shapes; L3-L6 fall back cleanly when plain requested; `_pick_variant`
    honors config'd preset; `_resolve_voice_source` correct across all 7
    voice × level combos; E2E confirms static path embeds variant verbatim
    at every disclosure level; `llm-compose` emits all 6 guardrails in
    additionalContext.

## 2026-07-03 (later 4)

### Fixed
- **prompt-coach 0.16.1** — inline-refresher bug + SKILL.md drift.
  - Fixed three code paths that rendered `rule.nudge` (now `list[str]`
    since v0.16.0) as a raw Python list literal instead of picking a
    variant. Affected: `_refresher_box`, `_inline_context_for_claude`,
    `_inline_context_for_claude_refresher`. All now use
    `rule.primary_nudge`; the picked-variant substitution in inline mode
    keeps working.
  - **SKILL.md drift cleanup.** Fixed accumulated inconsistencies:
    tier count 5 → 6, `no-answer-shape` moved from L2 table to L1 table
    (matches v0.12), `max_active_rules` default 5 → 6, `praise_ratio`
    default 3 → 10 (matches the v0.7 revert), added `inline` to the
    consolidated Configuration section, removed the duplicate Configuration
    block at the bottom, fixed the plugin id in "Verify it's on" from
    `prompt-coach@alexmskills-beta` to `prompt-coach@alexmskills`
    (matches the v0.5-era channel retirement).
  - **help.md config surface updated** to include the v0.16 anti-habituation
    knobs (`saturation_threshold`, `silence_window`, `silence_duration`,
    `disclosure_medium_at`, `disclosure_short_at`) in both the CURRENT
    CONFIG and CONFIG OPTIONS REFERENCE sections.

## 2026-07-03 (later 3)

### Added
- **prompt-coach 0.16.0** — anti-habituation (variant pool + novelty +
  progressive disclosure + silence-after-saturation). Motivated by real
  observation that seeing the exact same nudge text every fire trained the
  eye to skip it. Literature-backed (Hattie & Timperley 2007, Sasse & Rashid
  2013, ad-tech creative-wearout research) — variety + frequency capping +
  escalation is the combination that beats habituation.
  - **A. Variant pool** — `Rule.nudge` is now `list[str]` (backward-compatible
    via `Rule.nudges` property). L1 rules ship 3 hand-written variants each
    in a "colleague giving quick feedback" voice: direct, short, ends on a
    concrete question. Non-L1 rules keep single-variant for now, grow
    organically.
  - **B. Progressive disclosure** — box format depends on
    `fires_in_last_30_prompts`. First fire: full box (teaching). 2nd-3rd:
    medium (no sources, no progress line). 4th+: one-liner callout.
    Reflects "you've seen this, quick reminder."
  - **C. Novelty constraint** — picker tracks last 2 variant indices per
    rule; never picks a variant that's in the recent window if others
    are available.
  - **D. Silence after saturation** — 5+ fires within 30 prompts triggers
    a 30-prompt silence on that rule. Absence is a signal to the user
    that the coaching isn't landing.
  - **Voice rewrite for readability** — the initial variants read like
    a technical manual ("heavy verbs invite over-reach"; obscure
    idioms). Rewrote all 18 in a colleague voice ("You're asking for
    a big change but didn't say what to leave alone. What must NOT
    change?"). Much more direct, easier to act on.
  - E2E-verified: 7 consecutive fires of vague-reference on a fresh
    state produce {full, full, medium, medium, short, silenced, silenced}
    outcomes with all 3 variants used and no immediate repeats.
- Config: `saturation_threshold` (5), `silence_window` (30),
  `silence_duration` (30), `disclosure_medium_at` (2 fires),
  `disclosure_short_at` (4 fires).

## 2026-07-03 (later 2)

### Changed
- **prompt-coach 0.15.0** — evidence-based rule fixes from a 75-entry
  post-reset log audit. Coach behavior on all 75 entries was reviewed;
  identified 30 substantive prompts that missed, tested each against v0.14
  rules, found 15 still-active gaps, and traced 7 to root causes with fixes:
  - **Hedge prefixes expanded** — added `i think`, `i feel`, `i want to`,
    `let me`, `now`, `actually`, `basically`, `so`. Evidence: prompts like
    *"now create new summary page..."* and *"i think X..."* had no action
    verb start visible to the analyzer.
  - **`ACTION_VERBS` +2**: `run`, `review`. Evidence: *"Run a brainstorm
    panel on..."* and *"review other prompts and find issues"* both fired
    zero rules.
  - **`no-role-for-critique` broadened** to match `review (other|these|
    previous|N|all|latest|recent|new)` in addition to the previous narrow
    set. `review` is now also an action verb, so no-DoD catches the same
    prompts as a fallback.
  - **`no-DoD` check-satisfaction tightened.** Removed standalone `"check "`
    from DoD markers — was falsely satisfied on prompts like *"commit and
    check infra for creds"* (investigative check ≠ verification). Added
    specific check-DoD patterns (`check that/it/the X works/passes/is
    green/builds`). Regression-tested against real DoD-check prompts
    (`"refactor auth and check it works"` still doesn't fire).
  - **`no-answer-shape` mid-sentence detection attempted, then reverted.**
    Relaxing the `^\s*` start-anchor to allow question forms anywhere
    over-fired on statements like *"refactor auth so it works no matter
    how do we scale"* and *"I already know how do i configure it"*. Kept
    strict anchor; two edge-case prompts (*"503 should be done can you
    check"*, *"i think boot support open telemetry can you check"*)
    accepted as misses.
- Coverage: 5 of 7 previously-still-missed prompts now fire correctly.
  Emit rate on substantive prompts (post-reset log): 40% → estimated ~55%
  once these v0.15 fixes are actually applied.

## 2026-07-03 (later)

### Added
- **prompt-coach 0.14.0** — `/prompt-coach:help` slash command.
  Compact dashboard-style help card with the live plugin version, current
  resolved config values (defaults → global override → per-repo override),
  the command list (stats / report-issue / help), all say-it phrases
  (mode/pause/disable/mark-bad-call), the full config option reference,
  and pointers to state files + docs. Read-only.

## 2026-07-03

### Added
- **prompt-coach 0.13.0** — privacy-safe bug reporting workflow.
  - **Mark-phrase detection.** Say *"coach that was wrong"* / *"coach
    missed this"* / *"coach false positive"* / *"bad nudge"* on the turn
    right after a mistreated prompt. The analyzer flags the PRIOR
    substantive prompt's analysis (not the complaint itself) into
    `.claude/prompt-coach/candidates.jsonl`. Twelve trigger phrases,
    verified against 4 negatives ("this coach is helpful" / "please
    coach me" don't false-fire).
  - **`/prompt-coach:report-issue` slash command.** Reads the
    candidates queue, computes a structural signature per case
    (word_count, starts_with_action, starts_with_hedge, has_file_ref,
    has_ticket_id, has_backticks, has_url, has_goal_clause,
    has_guardrail_clause, has_dod_marker, has_format_spec, is_question,
    is_conversational, corrections_applied), redacts prompt content to
    the **first 5 words**, and shows each case as a card. User adds a
    one-line annotation ("expected no-plan-mode-for-risky to fire") and
    optionally classifies (false-positive / false-negative / wrong-rule
    / bad-message / redundant). Full payload preview is shown; only on
    explicit "yes" does `gh issue create` post to `alexmond/alexmskills`
    with label `prompt-coach`.
  - **Privacy invariants** — verified by test: `first_5_words` is
    exactly 5 words, no full-prompt content leaks into any signature
    field, full prompts stay in local `log.md`.
- New `compute_signature(prompt, corrections)` public function on the
  analyzer for the slash-command to invoke.

## 2026-07-02 (latest 7)

### Changed
- **prompt-coach 0.12.0** — log-mined 34 substantive missed prompts,
  found three fixable classes still slipping through:
  - **`no-answer-shape` elevated L2 → L1.** Info-seeking questions
    without a shape ("what are lsp servers", "Are there java libs...",
    "Do we have enough for release?") were firing nothing because
    L2 rules aren't active until L1 rules master. This is a fundamentals
    issue, not intermediate — belongs in the always-active L1 pool.
    Five real-log prompts get caught by the tier move.
  - **`no-answer-shape` q regex broadened** — added `do we/does it/can we/
    should we/did we/are there` question forms. Real English question
    shapes; the previous regex only caught `how/what/which/why/does exist`.
  - **`commit` added to `ACTION_VERBS`** — dev-workflow verb, evidence
    "commit and check infra for creds" fired nothing.
  - **`max_active_rules` default 5 → 6** to fit the new 6-rule L1 tier
    without displacing existing L1 rules. Config-overridable per repo.

## 2026-07-02 (latest 6)

### Added
- **prompt-coach 0.11.0** — hedge stripping + release-family verbs.
  Evidence: a real-log prompt `"try to deploy"` fired ZERO rules — a
  genuinely risky no-DoD, no-guardrail ask that got silently ignored.
  - **Hedge prefix stripping** in `_starts_with_action` — strips
    `try to / try and / let's / going to / gonna / need to / want to /
    wanna / should / could / would / might / please / can you /
    could you / would you` before checking for an action verb. Real
    English almost never uses bare imperatives; the coach was missing
    everything that started with a hedge.
  - **`ACTION_VERBS` expanded** with the release family: `deploy`,
    `publish`, `release`, `ship`. Now the "try to deploy" class of
    prompt correctly fires `no-definition-of-done`.
  - **`missing-guardrails` heavy_action broadened** to include the
    release family + `reset`, `wipe`, `purge`. Deploys are near-always
    guardrail-worthy in practice.

## 2026-07-02 (latest 5)

### Added
- **prompt-coach 0.10.0** — new **`nudge_style: "inline"`** mode. The
  nudge box is rendered as the opening block of Claude's response instead
  of going to stderr — so the coaching is visible *in your transcript*
  rather than in the dim hook-stderr area that some TUIs swallow.
  - Mechanism: `additionalContext` contains a rendering instruction plus
    the box, telling Claude to emit it verbatim at the start of the reply
    before addressing the task.
  - Costs ~50 extra output tokens per fire (small).
  - Also handles the v0.9 refresher tier — mastered rules render as a
    single-line callout instead of the full box.
  - Enable via config or by saying *"set prompt-coach to inline"*.
- Config: `nudge_style` now accepts `both | silent | log-only | inline`.
  Default remains `both`; users whose TUI doesn't visibly render hook
  stderr can flip to `inline` for guaranteed visibility.

## 2026-07-02 (latest 4)

### Added
- **prompt-coach 0.9.0** — the "no permanent mastery" model. User's
  insight: even mastered rules should occasionally fire, and if a mastered
  rule matches a real prompt that's actually the *highest-signal event in
  the whole system* (evidence a habit is regressing).
  - **Refresher tier.** Mastered rules keep evaluating every prompt, but
    with a much longer cooldown (default 50 prompts vs 5 for practicing).
    When only a mastered rule matches, a softer box fires — one line,
    with the rule id and how long ago it graduated. No sources block, no
    progress bar. Emits as `🔄 prompt-coach — refresher on <rule>`.
  - **Priority preserved.** Nudge (practicing) > refresher (mastered) >
    praise. Kohn's don't-dilute principle still holds — refreshers count
    as "spoke this prompt" for the praise gate.
  - **Uncapped mastered evaluation.** Practicing rules still cap at
    `max_active_rules` (default 5). Mastered rules are bonus evaluators
    on top — they don't compete for a slot.
  - **Optional self-healing (`demote_on_regression`)** — off by default,
    opt-in. When enabled and a mastered rule fires threshold+ times within
    window prompts, demote back to practicing. Post-mastery fire counter
    is tracked either way (surfaced via `/stats`), so users can see drift
    even when auto-demotion is off.
  - **Backward-compat**: `mastered_cooldown_prompts: 0` in config reverts
    to pre-0.9 permanent-silence-on-mastery behavior.

## 2026-07-02 (latest 3)

### Added
- **prompt-coach 0.8.0** — surfacing + praise coverage.
  - **`/prompt-coach:stats` slash command** — read-only dashboard summarizing
    prompts analyzed, nudge/praise/skipped counts, emit rate, most-fired and
    mastered rules, top typo corrections, and current config. Answers "is this
    thing actually doing anything?" without opening `state.json` by hand.
  - **`cited-context` positive broadened** — now fires on ticket IDs
    (`RFJ-070`), file paths with extensions (`ENGINE-COMPARISON.adoc`,
    `src/api/auth.py`), backticked identifiers, URLs, and tech-name
    identifiers (`notify4j`, `spring-boot`). No longer requires a "the
    failing test" role phrase — the presence of ANY concrete grounding wins.
  - **New L1 positive `grounded-scope`** (mirrors `vague-reference` from
    the positive side) — praises substantive prompts (≥4 words) that
    include a concrete pointer, even without an explicit
    "the-X-role-phrase". Evidence: v0.7.0 log had 0 positive detectors
    firing on any of 34 real prompts, because the strict
    mirror-the-negative design missed real substantive prompts like "add
    both sections to ENGINE-COMPARISON.adoc". This closes that gap.
  - **`stated-goal` positive broadened** to match natural-voice reason
    clauses ("we are fully moved away", "the plan is …", "for the
    release") in addition to the textbook "so that / in order to" forms.
- Catalog: 28 rules, **22 positives** (+1 new L1). Slash command adds
  discoverability without expanding the rule surface.

## 2026-07-02 (latest 2)

### Added
- **prompt-coach 0.7.0** — evidence-based improvements from log-mining a
  day of real prompts (34 across 6 sibling repos). Every change is keyed to a
  specific observed failure:
  - **False-positive typo corrections killed** (5/6 observed corrections were
    wrong: `changes → change`, `tickets → ticket`, `implemented → implement`,
    `publish → polish`, etc.). Two guards: (a) small curated `_PROTECTED_ENGLISH_WORDS`
    set for edge cases like `publish` ↔ `polish`; (b) English inflection guard —
    when the "correction" is literally the token minus a productive suffix
    (`-s`, `-es`, `-ed`, `-ing`, `-ly`, `-er`, `-est`, `-tion`, `-ment`, `-ness`,
    `-able`, `-ible`), skip it (real typos have insertions/substitutions elsewhere,
    not just a suffix strip). Preserves real dyslexic-style typos like
    `evrything → everything` (insertion) and `refacotr → refactor` (transposition).
  - **`ACTION_VERBS` broadened** with 15 real-session verbs the coach was
    missing — `move`, `open`, `close`, `branch`, `merge`, `file`, `format`,
    `install`, `configure`, `enable`, `disable`, `bump`, `pin`, `strip`,
    `gitignore` — plus multi-word phrases (`get rid of`, `clean up`, `set up`,
    `tear down`, `shut down`, `back up`, `hook up`, `wire up`). Catches
    prompts like "file tickets for RFJ-070" and "get rid of the github pages
    publish" that were silently ignored.
  - **`no-role-for-critique` broadened** to match `review results / findings
    / changes / the code / the output / design / plan` — plus `assess this`
    and `evaluate this`. Was previously narrow ("review this / my").
  - **New L2 rule `no-answer-shape`** — nudges when the prompt is `what are
    X` / `how much of Y` / `does Z exist` without a format spec. Would have
    caught 3+ real prompts from the day's log. Suggests "3-bullet summary
    each" / "yes/no + one line why" / "one-liner per".
  - **Task-notification short-circuit** — `<task-notification>` and
    `<system-reminder>` prompts (from task-triggered wakes in multi-agent
    workflows) now short-circuit through `is_conversational()` instead of
    being counted as user prompts. Was inflating mastery ladders across
    unitrack (many task-notifications) with meaningless "clean prompts."
  - **`praise_ratio` default reverted 3 → 10**. The v0.6.0 bump was
    compensation for the layer *appearing* not to fire (data-mining showed
    it fires plenty via `additionalContext` — you just don't see it every
    time). Kohn's don't-dilute-praise threshold is the right default;
    users can dial it down in config if they want visible reinforcement.
- Catalog: **28 rules across 6 tiers** (+1 new L2), 21 positives.

## 2026-07-02 (latest)

### Changed
- **prompt-coach 0.6.0** — two behavior changes based on real-session feedback:
  - **Conversational short-circuit.** Many prompts are approvals (`sure`, `publish`,
    `go`, `ship it`), multi-choice picks (`1 and 2`, `a and b`, `option a`), or
    continuations (`continue`, `next`, `thanks`). The rules misfire on these and the
    typo normalizer over-corrects short conversational words (`publish` → `polish` at
    edit distance 2, then the coach nags about refinement). A new `is_conversational()`
    heuristic detects them BEFORE any rule matching / normalization and skips analysis
    entirely — prompt is logged with `outcome: skipped:conversational` for audit, but
    doesn't touch streaks, cooldowns, or praise counters. Same "approvals aren't the
    signal" principle as GitHub PR-approval comments not counting toward review-count
    metrics.
  - **`praise_ratio` default 10 → 3.** The 1-in-10 default was Kohn-inspired
    (don't-dilute-the-correction), but that's a steady-state value. During trial you
    need to see the encouragement layer *fire* to know it works at all. 3 is trial-
    friendly; bump to 8–10 in config once the layer has proved itself (a week of use).

## 2026-07-02 (later)

### Changed
- **Retired the beta channel entirely.** The `alexmskills-beta` marketplace
  (previously at `beta/.claude-plugin/marketplace.json`) is gone. In-progress
  plugins now live in the single stable marketplace with a `-beta` suffix in
  the name — the current examples are `prompt-coach` (0.5.0) and
  `tune-repo-beta` (0.1.1). Same catalog, same install command, obvious at a
  glance that it's beta quality.
- **Why the pivot.** The two-channel setup kept hitting edge cases in the
  Claude Code CLI — bare-string plugin sources resolved from clone root vs
  marketplace-parent (fine for stable, broken for beta); `sparsePaths` not
  honored; dual `marketplace.json` at repo-root vs subdir confusing install
  vs `/reload-plugins`; `extraKnownMarketplaces` requiring per-user opt-in
  with a moving schema (`git-subdir` → `github` + path → `url`) — each
  workaround caught a class of user error but the surface area kept growing.
  One channel + a suffix convention removes every one of them.
- **Install path for beta plugins is now identical to stable.** No
  `extraKnownMarketplaces`, no `git-subdir` gymnastics — just:

  ```
  /plugin marketplace add alexmond/alexmskills
  /plugin install prompt-coach@alexmskills
  ```

- **`make graduate PLUGIN=<name>-beta`** replaces `make new-beta` +
  `make promote`. Renames the directory (drops the `-beta` suffix),
  updates the plugin.json name, and rewrites the marketplace entry (drops
  the `beta` category + keyword). Follow with `make bump` to set a real
  release version.

### Removed
- `beta/` directory tree — the whole beta channel, README, and empty
  scaffold folders.
- `scripts/new-beta-plugin.sh` and `scripts/promote-plugin.sh` — replaced
  by `make graduate` for the one operation that survives.
- `extraKnownMarketplaces.alexmskills-beta` from `.claude/settings.json` —
  no separate marketplace to register.
- Beta-channel handling in `scripts/validate-marketplace.sh` — one channel,
  simpler validator.

## 2026-07-02

### Added
- **prompt-coach 0.5.0** (beta) — **typo tolerance**. A pre-pass normalizes each prompt against a
  curated set of ~90 trigger words drawn from the rule catalog, using a banded Levenshtein edit
  distance (custom, ~15 lines, zero deps). Dyslexic-friendly by design — the coach handles
  transpositions, dropped letters, and phonetic misspellings gracefully. Only substitutes on a
  **unique** closest match, and
  uses **adaptive tolerance** (distance-1 for tokens ≤ 6 chars, distance-2 for longer) so
  short-word collisions like `public ↔ rubric` don't produce false corrections. Examples that
  get fixed: `refacotr` → `refactor`, `evrything` → `everything`, `veryfy` → `verify`,
  `cleanre` → `cleaner`. Every correction is logged (raw + corrected in `log.md`; per-word
  frequency in `state.json`).
- **Self-report / health metrics.** New `normalization_stats` block in global state tracks
  `prompts_with_corrections`, `tokens_corrected_total`, and per-word `top_corrections`. Rising
  numbers signal that the regex rules aren't covering the user's actual prompts and are worth
  tuning. A parallel `llm_fallback_stats` block is stubbed for the v0.6 opt-in fallback (same
  signal, one level up).
- **Config knobs**: `typo_tolerance` (int, default `2`; `0` disables the whole normalization
  pass), `llm_fallback` (nested object, `enabled: false` default; v0.6 stub).

## 2026-07-01 (latest)

### Added
- **prompt-coach 0.4.0** (beta) — encouragement layer + L6 skill-awareness.
  - **Encouragement**: 21 *positive detectors* mirror the negative rules and praise the specific
    positive behavior (not the absence of a negative), e.g. `stated-metric`, `stated-guardrails`,
    `provided-example`, `asked-plan-first`. Praise is *sparing* — default 1-in-10 clean prompts
    (variable-ratio, per Skinner) + always on rule mastery + always on first-after-fire
    (immediate correction after being nudged). Never emitted on a prompt that also got a nudge
    (Kohn 1993). 2–3 rotated phrasings per positive with a light touch of warmth/humor. Config:
    `praise_ratio` (default 10), `praise_on_mastery` (default true),
    `praise_on_first_after_fire` (default true), `disable_praise` (default false). Grounded in
    Mueller & Dweck 1998 (process praise > trait praise), Fogg 2019 (celebration → habit),
    Brophy 1981 (functional analysis of teacher praise), Deci & Ryan 2000 (autonomy-supportive
    framing), Kohn 1993 (don't dilute the correction).
  - **L6 skill-awareness** (new tier, 3 rules): `no-skill-lookup` ("how do I X" without checking
    for an existing skill), `pattern-worth-abstracting` ("again / same as before" — rule of
    three), `no-skill-composition` (multi-step ceremony not named as a skill candidate). Plus
    2 positives: `invoked-skill` (used a slash-command / named a skill), `abstracted-to-skill`
    ("let's make a skill for this"). Grounded in Fowler *Refactoring* (rule of three), Kent
    Beck's YAGNI, Anthropic Claude Code Skills docs, McIlroy's Unix philosophy (composition),
    Norman *Design of Everyday Things* (discoverability > memorability).
- **Total catalog**: **27 rules across 6 tiers** + **21 positive detectors**. On the smoke-test
  suite (49 positive+negative fixtures across all new detectors), all pass.
- (v0.3 was folded into 0.4 — never externally released; single bump.)

## 2026-07-01 (later)

### Added
- **prompt-coach 0.2.0** (beta) — advanced-concept coverage. 13 new rules across three
  areas the v0.1 catalog missed:
  - **L3 classical prompting** (4 new): `no-few-shot` ("like X" without an example),
    `no-chain-of-thought` (why/debug/trace ask without "think first"), `no-rubric`
    (judgment ask without axes), `no-uncertainty-budget` (investigative ask without
    an "if unsure, say so" clause). Adds Wei et al. 2022 (CoT), Brown et al. 2020
    (few-shot), and Anthropic multishot/CoT docs to sources.
  - **L4 goals & loops** (new tier, 3 rules): `implicit-goal` (action without a
    stated outcome/why), `unbounded-iteration` ("keep improving" without a stopping
    condition), `no-rubric-for-refine` (refinement without naming which axis).
  - **L5 Claude-Code tool-native** (new tier, 6 rules): `no-plan-mode-for-risky`,
    `no-task-list-for-multi-step`, `no-agents-for-parallel-lookup`, `no-role-for-critique`,
    `no-panel-for-contested-design`, `no-workflow-for-fanout`. These nudge you toward
    your own tool chest (Plan mode, TaskCreate, parallel Explore/Agent, /roles:as,
    brainstorm-panel, Workflow) when the prompt shape calls for it.
- Total catalog: **24 rules** across 5 tiers. `max_active_rules=5` still caps how many
  can nag at once — L1 masters first, then L2 rules slot in, and so on. On the
  smoke-test suite (26 positive+negative fixtures for the new rules), all 26 pass.

## 2026-07-01

### Added
- **prompt-coach 0.1.0** (beta) — new plugin in the `alexmskills-beta` channel. A
  `UserPromptSubmit` hook analyzes every prompt sent to Claude Code against a tiered ruleset of
  prompting best practices (L1 fundamentals: vague-reference, no-definition-of-done,
  unbounded-scope, improve-without-metric, missing-guardrails; L2 intermediate: compound-tasks,
  no-verify-loop, missing-context-fetch, no-format-spec; L3 advanced: no-adversarial-check,
  retry-without-diagnosis). One nudge per prompt, per-rule cooldowns, tier-progressive graduation:
  a rule masters after N clean prompts in a row (default 15), which activates the next dormant
  rule. Rules cite ≥2 sources drawn from Anthropic prompt engineering docs, Claude Code best
  practices, OpenAI's prompt engineering guide, Simon Willison's notes, and *The Prompt Report*
  (Schulhoff et al., 2024) — see [`docs/sources.md`](beta/plugins/prompt-coach/docs/sources.md).
- **Nudge style is configurable**: `both` (stderr box + `additionalContext` for Claude; default),
  `silent` (Claude only), `log-only` (no output, log the fire). Config resolves local
  (`.claude/prompt-coach/config.json`) → global (`~/.claude/prompt-coach/config.json`) → default.
- **State: global mastery + per-repo overrides**. Global ledger at
  `~/.claude/prompt-coach/state.json` tracks fires and mastery across every repo; local state at
  `.claude/prompt-coach/state.json` records per-repo fires and lets a repo *reactivate* a globally
  mastered rule (e.g. the rules that stayed on for a Java repo but should be re-taught in a docs
  repo).
- **Say-it affordances** for common toggles — *"coach pause 10"*, *"coach off vague-reference"*,
  *"set prompt-coach to silent"* — Claude edits the right config/state file. No slash commands
  yet; the SKILL.md documents the phrasing.
- **Non-blocking, deterministic, cheap.** Pure regex heuristics, no LLM call; runs in ~10 ms; if
  it errors, the hook prints the error to stderr and exits 0 so your prompt never gets blocked.

## 2026-06-29 (later 2)

### Fixed
- **marketplace.json source schema** (closes #28) — every plugin in both channels migrated from
  the silently-broken `{source: "github", repo, path}` object form to the canonical relative-path
  string form (`"./plugins/<name>"` for stable, `"./plugins/tune-repo"` for beta). The `github`
  source type **only supports `repo`, `ref`, and `sha`** — it silently ignores `path`, cloning
  the full repo and putting `installPath` at the repo root, where Claude Code then fails to find
  any plugin's `.claude-plugin/plugin.json` or `skills/`. Every external user who tried
  `/plugin install <name>@alexmskills` since the marketplace launched got a silent no-op
  install. Found by an external bug report (initially misdiagnosed as a CLI bug) traced back to
  upstream issue [anthropics/claude-code#43811](https://github.com/anthropics/claude-code/issues/43811)
  (closed by the original reporter as "user error, wrong source type"). Sampled 5 well-known
  public marketplaces (anthropics/claude-code, wshobson/agents, daymade/claude-code-skills,
  obra/superpowers, affaan-m/everything-claude-code) — every one uses the relative-path string
  form. We were the outlier.

### Changed
- **`scripts/validate-marketplace.sh`** — hard-fails on any plugin source that uses
  `{source: "github", path: <anything>}` to prevent the regression. Validator now teaches the
  correct alternative in the error message.

## 2026-06-29 (later)

### Changed
- **brainstorm-panel 1.2.1** (closes #25) — make the unanimity guard *auditable*. Audit across
  47 panel runs in 5 sibling repos found that 30% of runs were round-1 unanimous but **0 logs
  ever recorded the steelman guard firing** — the 1.1.0 anti-groupthink remedy was invisible
  in practice. Two changes:
  - Log entry template now requires a `Steelman:` field whenever R1 was unanimous, with one of
    four outcomes (`ran, opposing view was X — retained | adopted | panel reversed` /
    `waived because <reason>` / `n/a — pushback present in R1`). Silent unanimity is now
    indistinguishable from groupthink and must be called out.
  - SKILL.md prose reframed: unanimity is a **risk signal**, not a positive outcome to
    celebrate. New log wording: *"5/6 aligned — note: low dissent; opposing view considered
    was Y"* over the older *"strong cross-role convergence"*.
  - Anti-anchoring (seats see only the question in R1, no prior synthesis — `affaan-m/ECC
    council` mechanism) is **deferred**, contingent on a revalidation pass after 10+ new runs
    with the auditable guard. Goal is the cheapest fix that turns invisible-guard into evidence.

## 2026-06-29

### Changed
- **brainstorm-panel 1.2.0** / **dev-crew 1.2.0** — graduation now routes to the right layer of
  the role substrate, not flat into CLAUDE.md. Three-layer split is now explicit in both SKILL.md
  files:
  - **Per-role wisdom** (how the role *behaves in this orchestrator*) → the role's row in
    `.claude/roles/{panel,crew}.md`.
  - **Cross-context wisdom** (true in panels + crew + sweep + solo) → graduation *candidate*
    for the shared core role file `.claude/roles/<role>.md` `## Learnings (core)` (user-gated;
    only when the `roles` plugin is installed).
  - **Repo facts about seating** (always seat X here; default lineup per category) → the small,
    terse `## Panel roles` / `## Dev crew` block in `CLAUDE.md` — *not* the place for per-role
    wisdom or generalized lessons.

  Why: a sibling-repo audit found that flat graduation to CLAUDE.md was leaving per-role wisdom
  invisible to the orchestrators that don't seat the role first, defeating the shared-role-
  substrate premise. Discovered by `unitrack`'s Restraint Skeptic (5×+) and QA/SDET (4×+) never
  lifting, and `builder`'s UI-five roster (6×+) never lifting — all because the only documented
  destination was the wrong layer.

### Added
- **roles 1.1.0** — new sub-skill `/roles:evolve` that closes the "graduation gets a learning
  *in*, but nothing keeps the role file useful *after*" gap. Audits each role file across four
  dimensions: *consolidation* (≥3 Learnings entries on one topic → propose merge),
  *staleness* (Learnings citing files/symbols no longer in the tree, excluding `.claude/roles/`
  itself to avoid self-reference false positives → propose strike), *body-drift* (≥3 core
  learnings contradict the Charter/Body → propose refresh), and *solo→core graduation*
  (≥3 solo entries on one topic + role used by ≥2 consumer registries → propose lift). Engine
  is `scripts/evolve-roles.py` — pure regex + `git grep`, no LLM, wall-clock budget-capped
  (~4s). All proposals user-gated; never silently rewrites a role file. Complements the
  existing reactive SessionStart `roles-init-audit.py` hook with an actionable deep pass.

## 2026-06-27 (later)

### Added
- **screenshot-tour 1.0.0** — new plugin: build a presentation-ready screenshot deck of the
  current product for demos, slide decks, and stakeholder walkthroughs. Three phases:
  *discover* (read README + entry points + `--help`/routes + recent CHANGELOG → propose 5–12
  numbered aspects in `presentation/plan.md`, user-gated), *capture* (one recipe per aspect
  under `presentation/recipes/`, using the right tool per surface — the project's existing
  browser driver for web (defaults: Selenium-Java for JVM repos, Playwright for Node/Python),
  Charmbracelet VHS for CLI/TUI, Charmbracelet Freeze for code and output stills, manual
  fallback for OS dialogs / mobile / hardware), *assemble* (captioned narrative-ordered
  `presentation/tour.md`, optional ImageMagick contact sheet). Self-learning via
  `.claude/screenshot-tour/log.md` → graduates stable invariants into a `## Screenshot tour`
  block in the repo's `CLAUDE.md`. Slide-deck export, README integration, and docs-site
  embedding are opt-in follow-ups, not the default.

## 2026-06-27

### Added
- **evolving-claude-md 1.1.1** — adds **merge** as the fourth downward pressure in SKILL.md,
  closing a loop gap discovered while dogfooding: when CLAUDE.md hits the audit's "compaction
  RECOMMENDED" level but every entry is <14 days old, graduation (needs 14-day stability) and
  quarterly archive (needs an old-enough cutoff) are both blocked. Merge collapses same-session
  same-area clusters (phased rollouts like `e2a` / `e2b` / `e3` / `e4`; multi-aspect bursts
  within ~48h) into one consolidated entry without claiming the pattern has stabilized — keeps
  the load-bearing whys, splits per-aspect detail out to `docs/decisions/{date}-{topic}.md` if
  still wanted, and is reversible (split a sub-decision back out via strike-through follow-up
  if it evolves independently). Discovered while compacting a sibling repo's 37-entry / 25 KB log.

## 2026-06-26

### Added
- **evolving-claude-md 1.1.0** — three audit upgrades after a sibling-repo survey found that
  none of the live CLAUDE.md files were triggering compaction even though most were past the
  Claude Code whole-file size pressure. Three changes:
  - **Whole-file size check** in `audit-claude-md.py` (warn 25 KB, recommend 40 KB) — the
    actual context-pressure dimension. Catches bloat that lives outside `### Decisions &
    Learnings` (Conventions / Architecture / Gotchas / Changelog) which the entry/line
    counters never saw.
  - **Self-report when D&L is missing** — a CLAUDE.md without the section no longer exits
    silently; the audit reports total file size + dated-bullet count and recommends wiring
    `evolving-claude-md`. This is what was hiding the bloat in repos like `builder`.
  - **Staleness trigger** (closes alexmskills#16) — extracts backticked artifact-looking
    tokens (paths, `ClassName.method`, `--cli-flags`, `<xml-tags>`, known-extension
    filenames) from each entry, runs `git grep -qF` against the tree, flags entries citing
    ≥2 missing tokens. Wall-clock-budget-capped (~2.5s) so the hook stays under its
    timeout. Gives the loop a *delete* lever, not just a *compress* lever.

## 2026-06-21

### Added
- **research-sweep 1.1.3** — closes the cross-run learning gap (the only orchestrator without
  a per-run log). Four changes:
  - **Per-run log** at `.claude/research-sweep/log.md` (seeded from a shipped schema), with
    fields for run-id, roster, partition, per-role volume + thin-diagnosis, verifier findings
    (sample, fabrications, duplicates, gaps, verdict), dedup hotspots, source-trust, steering,
    outcome, and graduations.
  - **Thin-agent diagnosis** — classifies thin results as *slice-thin* (corpus sparse → merge /
    lower target) vs *agent-thin* (web denied / weak prompt / wrong angle → re-run / re-role),
    mirroring crew's capability-vs-ownership ladder. Logged as `thin:` events.
  - **Demote / retire rule** — two thin runs (no fix) → probationary; three → retired. Three
    user-cut events at the roster gate also retire the role.
  - **Graduation block** — patterns holding across ≥3 sweeps in a repo graduate into a
    `## Research sweep` block in CLAUDE.md (default roster, authoritative sources, untrusted
    sources, ID-disambiguation rules, skip-angles); graduated entries are pruned from the log.

## 2026-06-14

### Added
- **tune-repo 0.1.1** *(beta)* — new plugin: a one-shot audit-and-tune skill that calibrates a
  repo's `CLAUDE.md`, verify loop, static guardrails, and permission allowlist to its house
  style (using the closest well-tuned sibling repo as the template). Three phases — discover →
  audit → propose-then-apply — with an `audit` keyword for report-only mode. The calibration
  counterpart to `evolving-claude-md`'s ongoing maintenance loop. Ships on the **beta**
  channel.

### Changed
- **beta marketplace.json** — switched to the explicit `{source: github, repo, path}` form
  (parity with stable's 2026-06-12 fix); older Claude Code CLIs (≤v2.1.153) reject the
  bare-string `pluginRoot`-relative shorthand.

## 2026-06-13

### Removed
- **brainstorm-panel 1.1.2** / **research-sweep 1.1.2** / **dev-crew 1.1.1** — all references to the
  **Fable** model tier (the opt-in Fable suggestion at the roster checkpoint; the architect/lead
  Fable-eligible flags + escalation policy in dev-crew; the conductor-never-on-Fable rule; the design
  doc `docs/decisions/2026-06-12-fable-model-selection.md`). Reason: Anthropic suspended Claude Fable 5
  and Mythos 5 on 2026-06-12 in response to a US government export-control directive citing a potential
  jailbreak; the timeline for restoration is unclear. Issue #8 is parked. Re-add when Fable returns.

## 2026-06-12 (later)

### Added
- **brainstorm-panel 1.1.1** / **research-sweep 1.1.1** — the roster checkpoint now emits an opt-in
  **Fable suggestion** grounded in the orchestrator's bottleneck: the panel (generation-bound) recommends
  one deep "visionary" generator seat on Fable (rest stay Opus for diversity); the sweep
  (verification-bound) recommends the skeptic-verifier (+ optional synthesizer) on Fable, scouts stay
  Opus. Never default. Design rationale: `docs/decisions/2026-06-12-fable-model-selection.md` (issue #8).
- README **"The Role System"** section — the four role-system plugins (`roles` + the three orchestrators)
  presented as a dedicated block, not just rows in the catalog.

## 2026-06-12

### Added
- **roles 1.0.0** — new plugin: a per-repo repository of *evolving roles* (`.claude/roles/`) usable
  four ways — solo (`/roles:as <role>` + per-persona skills), as dev-crew roles, brainstorm-panel
  seats, and research-sweep coverage roles. Ships seed personas (`architect`, `builder`, `debugger`,
  `optimizer`, `reviewer`, `refactorer`, `skeptic`), a SessionStart index + graduation-audit hook,
  and the shared-core convention. Absorbs the former `senior-prompts` beta plugin.
- **research-sweep 1.1.0** — joins the role system as the **"discover"** orchestrator: coverage-roles
  registry `.claude/roles/research.md`, dynamic angle composition from the information space, archetype
  coverage roles (`entity-scout`, `timeline-scout`, `source-scout`, `container-scout`) + probationary
  minting, a shared `skeptic` verifier + a synthesizer, and per-repo learning.
- **dev-crew 1.1.0** — escalation protocol (`BLOCKED` handoff + diagnosis-driven ladder), a
  machine-enforced phase-gate hook, handoff discipline, qa verify-against-reality, a `ui-reviewer`
  candidate role, and an axis-driven roster compose path.
- **brainstorm-panel 1.1.0** — a panel roles registry (`.claude/roles/panel.md`), skeptic seated by
  default, a unanimity→steelman guard, a 1-round default, pre-proposed practitioner/buildability seats,
  acceptance re-review, evidence capture, prefs-outrank-veto, and adaptive stopping.
- In-depth **Role System** architecture documentation; a naming convention for plugins and roles
  (documented in `CLAUDE.md`); a **Provenance & attribution** section in the README.

### Changed
- **Renamed** `parallel-research-sweep` → **`research-sweep`** (drop the redundant qualifier; join the
  crew/panel/sweep family).
- **Renamed** role personas to crew-aligned nouns: `build-app`→`builder`, `system-design`→`architect`,
  `debug-root-cause`→`debugger`, `optimize-perf`→`optimizer`, `understand-refactor`→`reviewer`,
  `clean-arch`→`refactorer`; coverage roles `by-*`→`*-scout`.
- **dev-crew** description reframed: the crew composes a *task-fit roster* to deliver a target —
  `architect → dev → qa → deployer` is one example lineup, not the definition.
- Read-only correctness: evolving plugins write state to the consuming repo's `.claude/` (or user
  memory), never into the read-only plugin cache; shipped `roles.md`/`log.md` are read-only seeds.

### Promoted
- **roles** promoted from the beta channel straight to the stable catalog (1.0.0).

## 2026-06-11

### Added
- Initial marketplace scaffold: `.claude-plugin/marketplace.json`, the `plugins/` layout, a jq-based
  validator, `Makefile`, CI (`validate.yml`), MIT `LICENSE`, and the Antora docs component (`docs/`).
- Stable plugins, all **1.0.0**: `evolving-claude-md`, `dev-crew`, `brainstorm-panel`,
  `learn-on-failure`, `implement-issue`, `maven-quality`, `security-audit`, `review-agents`,
  `parallel-research-sweep`.
- **Beta channel** (`alexmskills-beta` under `beta/`) with `make new-beta` / `make promote` tooling,
  and the `senior-prompts` beta plugin (later absorbed into `roles`).
- Trigger samples and copy-paste install blocks across the README and docs.
- The repo **dogfoods** `evolving-claude-md` on its own `CLAUDE.md`.
