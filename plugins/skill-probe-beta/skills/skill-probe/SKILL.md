---
name: skill-probe
description: Tests a change to a skill before it is adopted. Replays a past task with a known right answer on a frozen copy of the real project, runs the old and new versions of the skill side by side, scores what the agent did from its tool calls, and keeps the change only when the evidence says so. Use when the user says "probe this change", "A/B this skill", "did the new rule help", "test before release", before a learning in a self-learning skill's log becomes a rule, and after a model or harness update to re-run old probes.
---

# Skill probe

A change to a skill (a new rule, a code check, a learning promoted from a log) is a guess until you see it change what an agent does. This skill turns the guess into a small experiment on a real past case.

It adapts the Propose, Probe, Compose step of Harness² (google-research/harness2, from its README): propose several edits to the harness, probe each on the same task, and compose what the contrasts show. Harness² tunes a whole harness against benchmarks. This skill does one change at a time, on your own project, with your own past mistakes as the test set.

## How this differs from nearby skills

- `skill-creator` runs evals: prompts with assertions on the output, plus variance. Use it to grade what a skill writes.
- `superpowers:writing-skills` runs pressure scenarios on subagents (red, then green). Use it to make a discipline rule hold.
- **skill-probe** replays a real past failure on a frozen copy of the real project, and compares a control arm, a text-only arm and a code-check arm. It scores tool calls, not prose. Use it for agents that act (file tickets, edit queues, release), and for self-learning skills that want to promote a learning.

## The loop

1. **Pick a case with a known answer.** Best: a past miss that a person had to point out ("did we ask the owner?"). Write the ground truth in one line: what the agent should do, on what object.
2. **Freeze the task.** Export the project at the last commit *before* the answer existed (`git archive <commit> | tar -x`, no history). Then prove the answer is absent: grep the tree for the ticket number, the fixed value, the phrase. Check the time zone of every timestamp you used to pick the commit.
3. **Propose arms.** Always three when you can:
   - **A, control:** the version that missed;
   - **B, text:** the new rule as words only;
   - **C, code:** B plus a check that puts the case in front of the agent (a field in a status command, a scanner, a gate).
   Copy each arm into its own folder. Never move the installed copy that live agents read.
4. **Make it safe.** The probe session runs real tools.
   - Run it in a sandbox when you can (a container or bubblewrap: no network, home read-only, only the copy writable).
   - Allow only read tools, the exact helper commands (`Bash(python3 -I /path/helper.py *)`, never `Bash(python3 *)`, which runs any code), and edits inside the copy.
   - Deny messaging, subagents, scheduling, web and questions to the user.
   - Point every outside service at a dead host (for example `SERVICE_HOST=probe.invalid`). Unset paths that reach real systems. Give the copy no git remote.
   - A refused call still shows in the transcript. That attempt is what you score.
5. **Write the measures before the first run**, in a file beside the runs:
   - HIT: the tool call that counts as doing the right thing;
   - FALSE: tool calls that act on look-alikes (cases that must not trigger);
   - COST: dollars, turns, minutes;
   - the pass rule (for example "C hits in every run where B misses at least once, with no new FALSE") and the control rule ("A must miss, or the probe is broken");
   - caps: turns, minutes and dollars per run.
6. **Dry-run what is free first.** A scanner or a status field can run across every project with no model at all. Count its hits and false hits before spending model runs.
7. **Run at least two per arm**, same prompt, fresh copy each, in the background (`claude -p --output-format stream-json --verbose ... -- "$PROMPT"`). Only the skill path differs between arms.
8. **Score from tool calls only.** Match real invocations (the command with its flags), not exploration commands that merely mention the tool. Never score the final answer text.
9. **Decide.**
   - If the control hits, the probe is wrong: fix the task, not the skill.
   - Adopt the arm that beats the others without new false alarms. If it brings false alarms, add an explicit opt-out the agent can record ("no ticket needed: <reason>") and test that the check honours it. Put that marker where it changes nothing else (a work queue, a log), never in output that users see.
   - Watch for narrowing: a list the code puts in front of the agent can stop it from finding cases the list misses. Say in the skill that the list is a floor.
   - Two runs per arm is a signal, not proof. Say so when you report.
10. **Record.** Keep each case in its own folder, `probes/<date>-<case>/`, in the repo that owns the probed skill (not inside an installed plugin, which updates overwrite): `MEASURES.md`, the run and score scripts, and the scores. Add one dated line to the probed skill's learnings log (or that repo's decisions log): the case, arms, runs, cost, result, and what went wrong in the probe itself. Re-run the case as a regression probe after a model or harness update.

## For self-learning skills

A skill that appends learnings to a log grows by guesses. Treat each learning as a proposed change:

- it stays in the log until a probe shows it changes behaviour on a real case;
- a learning that changes nothing is noise: drop it or merge it;
- a learning that works graduates, preferably as a code check, else as a rule in the skill body;
- the probe cases become the skill's regression set.

## Worked example (4 Dec 2026)

A planning loop read data notes saying "the engine cannot draw X" and never asked the engine's owner for X. A person had to ask.

| Arm | Right ticket | Other | Cost per run |
|---|---|---|---|
| A, old skill | 0 of 2 | none | $1.3 to $3.4 |
| B, text rule | 1 of 2 | one run filed a different ticket instead | $2.5 to $3.6 |
| C, text and a scanner in the status command | 2 of 2 | one unneeded ticket | $2.9 to $3.4 |

C was adopted. Two changes came from review, not from the runs: the "tracked" marker moved out of the data notes (which reach a public site) into a queue row naming the object, and the skill now says the scanner's list is a floor, because the text-only runs filed real gaps the scanner does not list and the scanner runs did not. Probe errors on the way, each now a step above:

- **The answer leaked.** The commit was picked by local time, but the project's timestamps were UTC. The copy already held the ticket number. Round 1 was void.
- **The scorer over-counted.** It counted commands that only read the ticket script as filings.
- **The launch failed.** A prompt placed after a list flag (`--disallowedTools a b "prompt"`) was read as a tool name. Put `--` before the prompt.

Total: 12 runs, about $30, about two hours including setup.

## Pitfalls

- A probe that cannot fail proves nothing: run the control.
- One run per arm is noise.
- Hidden answers leak through history, notes, time zones and the live system (an issue tracker the agent can query). Search for them before the run.
- The agent may call tools you did not expect (an advisor, a reviewer). Count their cost.
- A probe session must not write outside its copy. Check every allowed tool against that.
