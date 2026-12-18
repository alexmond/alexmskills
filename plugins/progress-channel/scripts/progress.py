#!/usr/bin/env python3
"""progress-channel — one visible channel for every long-running process.

Library:  from progress import Job
    with Job('video integrity', total=10453) as j:
        for item in items:
            j.step(detail=item, ok=1)

CLI:      python3 progress.py daemon|list|watch|forecast|run|mirror|prune
Shell:    T=$(progress.py start --name 'photo import' --total 800)
          progress.py step $T --count ok=1        # in the loop
          progress.py finish $T                   # or: finish $T --fail "why"

Architecture: the thing that serves the progress page IS the tracker. A tiny
stdlib HTTP daemon on 127.0.0.1 holds live jobs **in memory** (single
writer — no store locking at all), serves the HTML view at /, and actively
sweeps for orphans by checking producer pids directly (it is local, so no
heartbeat protocol is needed). Producers auto-spawn it on first use; binding
the port is the single-instance lease.

Only what must survive a restart is persisted: finished runs append to
~/.claude/progress/history.jsonl (the learning data — cat/jq-able, no
database). Live state is memory-only on purpose: producers re-register on
their next flush if the daemon restarts, and a reboot kills the jobs anyway.

Design constraints carried from the #36 review: the job is a context manager
(a crash records a failure, never a forever-running row); step() flushes on
a throttle, not per item; duration history is keyed by (name, kind,
total-bucket) and capped; ETA cuts over from history to the current run's
own rate as progress accumulates; the viewer derives liveness
(orphaned/stalled) instead of trusting `running`. A job must never fail
because the tracker is sick: if the daemon cannot be reached or spawned,
producers degrade to a warn-once no-op.
"""
from __future__ import annotations

import json
import math
import os
import socket
import re
import signal
import statistics
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import urllib.error
import urllib.parse
import uuid
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

# Tunables. Constants, not config: the channel must behave identically for
# every producer or the view stops being trustworthy.
DEFAULT_PORT = 7717
FLUSH_EVERY_STEPS = 50
FLUSH_EVERY_SECONDS = 1.0
HISTORY_KEEP = 20            # runs kept per (name, kind, total_bucket)
# Two different clocks, deliberately. REMOVAL is when a finished row leaves the
# store for good (it is still queryable with ?state=all until then). LINGER is
# how long it keeps appearing in the LIVE view next to running work — long
# enough to see a job land on 100%, short enough that the view stays about what
# is happening now.
FINISHED_KEEP_HOURS = 24     # removal: done/failed rows are dropped after this
DONE_LINGER_SECONDS = 20     # visibility: finished rows stay in the live view
ORPHAN_KEEP_MINUTES = 30     # orphans are already dead — a much shorter leash
FINISHED_KEEP_MAX = 60       # hard cap, so a busy day cannot grow the view
MAX_POST_BYTES = 256 * 1024
LIVE_STATES = ("running", "stalled")   # what /jobs returns when no state is asked for
# How many times the per-item rate an in-flight item may run before its
# overrun counts as evidence about the rate (see _rate_parts).
OVERRUN_TOLERANCE = 3.0
ETA_CUTOVER_FRACTION = 0.10  # current-run rate fully trusted past this progress
STALL_GAP_FACTOR = 3.0       # stalled when silent > factor * learned p95 gap
STALL_GAP_FLOOR = 30.0       # ... but never call a gap under this a stall
HISTORY_DAYS = 7             # a name with no run in this window is forgotten


def home() -> Path:
    return Path(os.environ.get("PROGRESS_HOME",
                               str(Path.home() / ".claude" / "progress")))


def port() -> int:
    return int(os.environ.get("PROGRESS_PORT", DEFAULT_PORT))


def _expiry() -> tuple[float, float, int]:
    """(finished hours, orphan minutes, hard cap) — env-tunable so an operator
    can change retention without editing the plugin."""
    return (float(os.environ.get("PROGRESS_FINISHED_HOURS", FINISHED_KEEP_HOURS)),
            float(os.environ.get("PROGRESS_ORPHAN_MINUTES", ORPHAN_KEEP_MINUTES)),
            int(os.environ.get("PROGRESS_FINISHED_MAX", FINISHED_KEEP_MAX)))


def _linger_seconds() -> float:
    return float(os.environ.get("PROGRESS_DONE_LINGER", DONE_LINGER_SECONDS))


def _history_days() -> float:
    return float(os.environ.get("PROGRESS_HISTORY_DAYS", HISTORY_DAYS))


def plugin_version() -> str:
    """The installed plugin's version — the daemon's build identity, used by
    the upgrade handshake in ensure_daemon(). Read from plugin.json so `make
    bump` is the only version knob; a checkout without a manifest is 'dev'."""
    try:
        manifest = (Path(__file__).resolve().parent.parent
                    / ".claude-plugin" / "plugin.json")
        return str(json.loads(manifest.read_text(encoding="utf-8"))["version"])
    except (OSError, ValueError, KeyError):
        return "dev"


def _ver_tuple(v) -> tuple:
    """'0.4.0' -> (0,4,0); anything non-numeric ('dev') sorts below every
    release, so a dev checkout never bullies an installed daemon off the port
    — but any installed client replaces a dev daemon."""
    try:
        return tuple(int(x) for x in str(v).split("."))
    except (ValueError, TypeError):
        return (-1,)


def base_url() -> str:
    return f"http://127.0.0.1:{port()}"


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_ts(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


def total_bucket(total: int | None) -> int:
    """Order-of-magnitude shape key: 10k videos and 200k thumbnails under one
    name must not blend into one meaningless per-item median."""
    return len(str(int(total))) if total else 0


def pid_alive(pid: int | None) -> bool:
    if not pid:
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def _percentile(values: list[float], p: float) -> float:
    vs = sorted(values)
    idx = min(len(vs) - 1, max(0, int(round(p * (len(vs) - 1)))))
    return vs[idx]


# ── history (the only persisted state) ─────────────────────────────────────

def _shape(rec: dict) -> tuple:
    return (rec.get("name"), rec.get("kind"), rec.get("total_bucket", 0))


def name_stem(name) -> str:
    """Stable identity of a job name across argument noise and run tags, for
    the similar-job fallback (never the exact name match). Lowercase; tokens
    that look like paths dropped; the rest split into letter runs, so digits,
    '-', '_' and '.' separate words. Words of two or more letters are kept:
    'make /home/a' and 'make /home/b' share an estimate, and so do the run
    tags 'f10-385b'/'f10-385c' or 'red385j'/'red386k' (0.8.5: the old stem
    joined what was left, 'fb' vs 'fc', and never matched). A name with only
    one-letter runs keeps its first one; a name with none keeps itself."""
    runs = []
    for t in str(name or "").lower().split():
        if "/" in t or "\\" in t:
            continue
        runs.extend(re.findall(r"[a-z]+", t))
    words = [r for r in runs if len(r) >= 2]
    if words:
        return " ".join(words[:4])
    return runs[0] if runs else str(name or "").strip().lower()


def _rec_stem(rec: dict) -> str:
    # derived on read from the name: rows before 0.4.0 carry no stem, and rows
    # before 0.8.5 carry the old one, which never matched a run tag's mates
    return name_stem(rec.get("name")) if rec.get("name") else (rec.get("name_stem") or "")


def prune_history(rows: list[dict],
                  now: datetime | None = None) -> list[dict]:
    """Forget dead job names: if a name's LATEST run is older than
    PROGRESS_HISTORY_DAYS (default 7), every row under it goes — estimate,
    stall threshold, sparkline. Per-name rather than per-row, so an active
    job keeps its full learning window while an abandoned one disappears
    entirely. Rows with no parseable finished_at cannot prove freshness and
    go with the dead."""
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=_history_days())
    latest: dict[str, datetime] = {}
    for r in rows:
        ts = _parse_ts(r.get("finished_at"))
        if ts is None:
            continue
        n = r.get("name")
        if n not in latest or ts > latest[n]:
            latest[n] = ts
    return [r for r in rows
            if latest.get(r.get("name")) is not None
            and latest[r.get("name")] > cutoff]


def rewrite_history(rows: list[dict]) -> None:
    """Persist the pruned/compacted view — atomic replace. The daemon is the
    only history writer, and it calls this only at startup and on the daily
    retention pass, so there is no append racing the rewrite."""
    path = home() / "history.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text("".join(json.dumps(r) + "\n" for r in rows),
                   encoding="utf-8")
    tmp.replace(path)


def load_history() -> list[dict]:
    path = home() / "history.jsonl"
    rows: list[dict] = []
    if path.exists():
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if line:
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    return rows


def append_history(rec: dict) -> None:
    path = home() / "history.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")


def drop_superseded(rows: list[dict]) -> list[dict]:
    """One job, one row. A sweep can mark a job orphaned/stopped a moment
    before its own final report lands, which used to leave an orphan row AND
    the real outcome. Drop the orphan/stopped row when the same job (uid, or
    for rows written before uid was recorded: same name and finish second)
    also has a done/failed row."""
    real_uid = {r.get("uid") for r in rows
                if r.get("uid") and r.get("status") in ("done", "failed")}
    real_key = {(r.get("name"), r.get("finished_at")) for r in rows
                if r.get("status") in ("done", "failed")}
    def superseded(r: dict) -> bool:
        if r.get("status") not in ("orphaned", "stopped"):
            return False
        if r.get("uid"):
            return r["uid"] in real_uid
        return (r.get("name"), r.get("finished_at")) in real_key
    return [r for r in rows if not superseded(r)]


def compact_history(rows: list[dict]) -> list[dict]:
    """Retention: an ETA input, not an archive — last N runs per shape."""
    by_shape: dict[tuple, list[dict]] = {}
    for r in rows:
        by_shape.setdefault(_shape(r), []).append(r)
    kept: list[dict] = []
    for shape_rows in by_shape.values():
        shape_rows.sort(key=lambda r: r.get("finished_at", ""))
        kept.extend(shape_rows[-HISTORY_KEEP:])
    kept.sort(key=lambda r: r.get("finished_at", ""))
    return kept


def hist_per_item(rows: list[dict], name, kind, bucket) -> float | None:
    vals = [r["per_item"] for r in rows
            if _shape(r) == (name, kind, bucket)
            and r.get("status") == "done" and r.get("per_item")]
    return statistics.median(vals[-HISTORY_KEEP:]) if vals else None


def hist_median_seconds(rows: list[dict], name, kind) -> float | None:
    """Median wall-clock duration of past runs of this job. Used to fill a
    time-based bar when the caller did not declare an expected duration."""
    vals = [r["seconds"] for r in rows
            if r.get("name") == name and r.get("kind") == kind
            and r.get("status") == "done" and r.get("seconds")]
    return statistics.median(vals[-HISTORY_KEEP:]) if vals else None


def hist_stem_median_seconds(rows: list[dict], stem: str, kind,
                             project=None) -> float | None:
    """Similar-job fallback for a name that has never run: median duration of
    jobs sharing the name stem (and project, when given). Feeds the 'eta~'
    bar — a borrowed estimate, labelled so it is never read as the job's
    own history."""
    vals = [r["seconds"] for r in rows
            if _rec_stem(r) == stem and r.get("kind") == kind
            and (project is None or r.get("project") == project)
            and r.get("status") == "done" and r.get("seconds")]
    return statistics.median(vals[-HISTORY_KEEP:]) if vals else None


def session_identity() -> tuple[str | None, str | None, str | None]:
    """(session id, session name, agent) of the work that owns this job.

    A subagent runs under its parent's CLAUDE_CODE_SESSION_ID, which is what
    you want — its work belongs to your session and should show in your status
    line. CLAUDE_CODE_AGENT is set only inside a subagent, so it is the one
    thing that distinguishes "the main loop is doing this" from "an agent I
    spawned is doing this".

    Claude Code exports CLAUDE_CODE_SESSION_ID into every tool process, so a
    producer started by a session inherits it with nothing to plumb through.
    Work started outside a session — cron, a bare shell — carries None and
    appears only in the unfiltered view.
    """
    return (os.environ.get("PROGRESS_SESSION_ID") or
            os.environ.get("CLAUDE_CODE_SESSION_ID") or
            os.environ.get("CODEX_THREAD_ID") or os.environ.get("CODEX_SESSION_ID") or None,
            os.environ.get("CLAUDE_CODE_SESSION_NAME") or None,
            os.environ.get("CLAUDE_CODE_AGENT") or None)


def hist_p95_gap(rows: list[dict], name) -> float | None:
    vals = [r["p95_gap"] for r in rows
            if r.get("name") == name and r.get("status") == "done"
            and r.get("p95_gap")]
    return statistics.median(vals[-HISTORY_KEEP:]) if vals else None


def forecast_text(rows: list[dict], name: str) -> str:
    secs = [r["seconds"] for r in rows
            if r.get("name") == name and r.get("status") == "done"
            and r.get("seconds")]
    if not secs:
        return f"{name}: no history — first run has no estimate."
    lo, hi = _percentile(secs, 0.25), _percentile(secs, 0.75)
    text = (f"{name}: {_fmt_dur(lo)}–{_fmt_dur(hi)} over the last "
            f"{len(secs)} successful run(s) (median {_fmt_dur(statistics.median(secs))}).")
    label, pct = trend(rows, name)
    if label != "stable":
        text += f" Trend: {label} {pct:+.0f}%."
    return text


def trend(rows: list[dict], name: str) -> tuple[str, float]:
    """Change-over-runs signal: recent runs vs the older baseline of the
    same shape. 'slowing +40%' is a lesson a bare counter can never give."""
    mine = [r for r in rows if r.get("name") == name
            and r.get("status") == "done" and r.get("seconds")]
    if len(mine) < 4:
        return "stable", 0.0
    shape = _shape(mine[-1])
    secs = [r["seconds"] for r in mine if _shape(r) == shape]
    if len(secs) < 4:
        return "stable", 0.0
    recent = statistics.median(secs[-2:])
    base = statistics.median(secs[:-2])
    if base <= 0:
        return "stable", 0.0
    pct = (recent / base - 1.0) * 100
    if pct >= 25:
        return "slowing", pct
    if pct <= -20:
        return "improving", pct
    return "stable", pct


def history_summary(rows: list[dict]) -> list[dict]:
    """Per-name digest for the page: recent durations + trend."""
    by_name: dict[str, list[dict]] = {}
    for r in rows:
        if r.get("status") == "done" and r.get("seconds"):
            by_name.setdefault(r["name"], []).append(r)
    out = []
    for name, runs in by_name.items():
        secs = [r["seconds"] for r in runs][-HISTORY_KEEP:]
        label, pct = trend(rows, name)
        out.append({"name": name, "runs": len(runs), "seconds": secs,
                    "median": statistics.median(secs),
                    "trend": label, "trend_pct": round(pct, 1),
                    "last_finished": runs[-1].get("finished_at")})
    out.sort(key=lambda d: d["last_finished"] or "", reverse=True)
    return out


# ── daemon ─────────────────────────────────────────────────────────────────

class Tracker:
    """In-memory channel state. The HTTP handler and the sweep thread are
    the only writers; one lock keeps them honest."""

    def __init__(self):
        self.lock = threading.Lock()
        self.jobs: dict[str, dict] = {}       # uid -> live job dict
        self.finished: list[dict] = []        # recent finished, view only
        self.history = compact_history(prune_history(drop_superseded(load_history())))
        # Startup is the safe writer moment: persist what retention and
        # compaction decided, so the file cannot grow without bound.
        rewrite_history(self.history)
        self._last_prune = time.time()
        self._hist_idx: dict = {}
        self._stem_idx: dict = {}
        self._stem_med: dict = {}
        self._hist_key = None
        self._snap_lock = threading.Lock()
        self._snap_at = 0.0
        self._snap_rows: list[dict] = []
        self.host = os.uname().nodename

    def _hist(self, name) -> list[dict]:
        """History rows for one job name, from an index rebuilt only when the
        history changes. Every estimate asks for one name's rows; scanning
        the whole history per job per request made /jobs cost jobs x history
        while holding the lock (the daemon that stopped answering)."""
        key = (id(self.history), len(self.history))
        if self._hist_key != key:
            idx: dict = {}
            sidx: dict = {}
            for r in self.history:
                idx.setdefault(r.get("name"), []).append(r)
                sidx.setdefault(_rec_stem(r), []).append(r)
            self._hist_idx, self._stem_idx, self._hist_key = idx, sidx, key
            self._stem_med = {}
        return self._hist_idx.get(name, [])

    def _stem_median(self, stem, kind, project):
        rows = self._hist_stem(stem)       # also refreshes the memo
        k = (stem, kind, project)
        if k not in self._stem_med:
            self._stem_med[k] = hist_stem_median_seconds(rows, stem, kind, project)
        return self._stem_med[k]

    def _hist_stem(self, stem) -> list[dict]:
        self._hist(None)            # make sure the indexes are current
        return self._stem_idx.get(stem, [])

    def upsert(self, rec: dict) -> None:
        uid = rec["uid"]
        self._snap_at = 0.0          # a write must show at once
        with self.lock:
            job = self.jobs.get(uid) or self._reclaim(uid) or {}
            prev_done = job.get("done")
            job.update(rec)
            # A raw-POST producer may link a parent without naming it. Fill the
            # name while the parent is still live, so the history row can say
            # where this ran even after the parent is gone.
            if job.get("parent") and not job.get("parent_name"):
                par = self.jobs.get(job["parent"])
                if par:
                    job["parent_name"] = par.get("name")
            job["updated_at"] = _now()
            job.setdefault("started_at", job["updated_at"])
            # done_at is when the COUNT last moved, which is not the same as
            # updated_at (a ping or a detail change bumps that too). The ETA
            # needs the former: rate must come from completed work only.
            if job.get("done") != prev_done:
                job["done_at"] = job["updated_at"]
            job.setdefault("done_at", job["started_at"])
            job.pop("_stall_notified", None)  # activity resets the stall episode
            if job.get("status", "running") != "running":
                self.jobs.pop(uid, None)
                job.setdefault("finished_at", job["updated_at"])
                self.finished.append(job)
                self._record_history(job)
                self._notify(job, job["status"])
            else:
                self.jobs[uid] = job

    def _reclaim(self, uid: str) -> dict | None:
        """A job the sweep already wrote off (orphaned/stopped) has just
        reported again, so the verdict was wrong or early — most often the
        sweep won a race with the job's own final POST. Take it back: remove
        the finished entry and its history row, and carry its fields forward
        so the real outcome is the only row. Caller holds the lock."""
        for i, old in enumerate(self.finished):
            if old.get("uid") == uid and old.get("status") in ("orphaned",
                                                               "stopped"):
                del self.finished[i]
                self.history = [r for r in self.history if r.get("uid") != uid]
                self._hist_key = None
                for k in ("status", "error", "finished_at", "seconds"):
                    old.pop(k, None)
                return old
        return None

    def _record_history(self, job: dict) -> None:
        rec = {
            "uid": job.get("uid"),
            "name": job.get("name"), "kind": job.get("kind"),
            "total_bucket": total_bucket(job.get("total")),
            "total": job.get("total"), "done": job.get("done", 0),
            "seconds": job.get("seconds"), "per_item": job.get("per_item"),
            "p95_gap": job.get("p95_gap"), "status": job.get("status"),
            "host": job.get("host"), "finished_at": job["finished_at"],
            # Context for similar-job estimates and future analysis. Session
            # ids are ephemeral (recorded for audit, never matched on);
            # project and name_stem are the stable similarity keys.
            "project": job.get("project"), "source": job.get("source"),
            "session": job.get("session"), "agent": job.get("agent"),
            "name_stem": name_stem(job.get("name")),
            # Where a sub-job ran. Recorded for analysis only: matching stays
            # on the child's own name, so a step learns one duration whether
            # it ran nested or standalone.
            "parent_name": job.get("parent_name"),
        }
        self.history.append(rec)
        self._hist_key = None
        append_history(rec)

    def sweep(self) -> None:
        """Active orphan detection: the daemon is local, so it checks the
        producer's pid directly — a running job whose process died too hard
        for __exit__ is adjudicated here, not trusted forever."""
        with self.lock:
            for uid, job in list(self.jobs.items()):
                if job.get("host") == self.host and not pid_alive(job.get("pid")):
                    job["status"] = "orphaned"
                    job["error"] = "no __exit__: process died"
                    job["finished_at"] = _now()
                    self.jobs.pop(uid)
                    self.finished.append(job)
                    self._record_history(job)
                    self._notify(job, "orphaned")
                elif self.classify(job) == "stopped":
                    job["status"] = "stopped"
                    job["error"] = ("no ping within %ss" % job.get("ping_timeout"))
                    job["finished_at"] = _now()
                    self.jobs.pop(uid)
                    self.finished.append(job)
                    self._record_history(job)
                    self._notify(job, "stopped")
                elif (not job.get("_stall_notified")
                        and self.classify(job) == "stalled"):
                    job["_stall_notified"] = True  # once per stall episode
                    self._notify(job, "stalled")
            # Expiry. An orphan is a job whose producer died — it is already
            # over, and keeping it for a day just buries the live rows under
            # wreckage. done/failed stay longer because you look them up on
            # purpose ("did the nightly pass?"); orphans you look at now or
            # never. The hard cap bounds a pathological day either way.
            now = datetime.now(timezone.utc)
            fin_hours, orph_minutes, keep_max = _expiry()
            fin_cutoff = now - timedelta(hours=fin_hours)
            orph_cutoff = now - timedelta(minutes=orph_minutes)

            def _unexpired(j: dict) -> bool:
                ts = _parse_ts(j.get("finished_at")) or now
                return ts > (orph_cutoff if j.get("status") == "orphaned"
                             else fin_cutoff)

            self.finished = [j for j in self.finished if _unexpired(j)][-keep_max:]

            # Daily retention pass: a daemon that runs for weeks must not
            # hold (and serve estimates from) history a restart would prune.
            if time.time() - self._last_prune > 86400:
                self._last_prune = time.time()
                self.history = compact_history(prune_history(drop_superseded(self.history)))
                self._hist_key = None
                rewrite_history(self.history)

    def _notify(self, job: dict, event: str) -> None:
        """User hook: an executable at ~/.claude/progress/notify is the whole
        configuration. It runs detached with the event in env vars, so it can
        be notify-send, gmail-send, or anything else — the daemon never
        waits on it and never fails because of it."""
        hook = home() / "notify"
        if not (hook.is_file() and os.access(hook, os.X_OK)):
            return
        env = os.environ.copy()
        env.update({
            "PROGRESS_EVENT": event,
            "PROGRESS_NAME": str(job.get("name") or ""),
            "PROGRESS_STATUS": str(job.get("status") or ""),
            "PROGRESS_DONE": str(job.get("done") or 0),
            "PROGRESS_TOTAL": str(job.get("total") or ""),
            "PROGRESS_SECONDS": str(job.get("seconds") or ""),
            "PROGRESS_ERROR": str(job.get("error") or ""),
            "PROGRESS_PROJECT": str(job.get("project") or ""),
        })
        try:
            subprocess.Popen([str(hook)], env=env, stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL,
                             start_new_session=True)
        except OSError:
            pass

    # -- view-side derivation ---------------------------------------------
    def classify(self, job: dict) -> str:
        if job.get("status", "running") != "running":
            return job["status"]
        if job.get("host") == self.host and not pid_alive(job.get("pid")):
            return "orphaned"
        updated = _parse_ts(job.get("updated_at"))
        if updated is not None:
            silent = (datetime.now(timezone.utc) - updated).total_seconds()
            # An explicit timeout is a contract the producer opted into, so it
            # outranks the learned stall heuristic and is terminal, not advisory.
            timeout = job.get("ping_timeout")
            if timeout and silent > float(timeout):
                return "stopped"
            p95 = hist_p95_gap(self._hist(job.get("name")), job.get("name"))
            if p95 is not None and silent > max(STALL_GAP_FACTOR * p95,
                                                STALL_GAP_FLOOR):
                return "stalled"
        return "running"

    def eta_seconds(self, job: dict) -> float | None:
        """Seconds of work left. Pre-cutover the history median predicts; as the
        run's own evidence accumulates its observed rate takes over.

        Two things here exist to stop "time left" counting UP.

        The rate comes from **completed work only** — elapsed at the moment the
        last item landed, over the items that landed. Dividing by *now* instead
        inflates the rate every second the current item is still in flight, so
        the estimate grows between steps; on a 15-item job with slow steps that
        is almost all of the time.

        Then the time already spent on the in-flight item is **subtracted**, so
        the number ticks down in real time instead of holding still between
        steps and jumping at each one. Only that item floors at zero; the
        steps after it keep their price. An item far past the rate raises the
        rate (see _rate_parts) — that is the one case where time left may grow.
        """
        total, done = job.get("total"), job.get("done", 0)
        if not total or done <= 0:
            return None
        parts = self._rate_parts(job)
        if parts is None:
            return None
        rate, in_flight = parts
        left = max(0, total - done)
        if left == 0:
            return 0.0
        # The in-flight item floors on its own. Subtracting its overrun from
        # the whole estimate let one slow step cancel every step still to
        # come: twelve steps left and "0s".
        return max(0.0, rate - in_flight) + (left - 1) * rate

    def per_item_rate(self, job: dict) -> float | None:
        """Seconds per item — what a parent needs to price its remaining whole
        steps. Before any item has landed the job has no rate of its own, so
        history alone answers (or nothing does)."""
        total = job.get("total")
        if not total:
            return None
        if job.get("done", 0) <= 0:
            return hist_per_item(self._hist(job.get("name")), job.get("name"),
                                 job.get("kind"),
                                 total_bucket(total))
        parts = self._rate_parts(job)
        return parts[0] if parts else None

    def _rate_parts(self, job: dict) -> tuple[float, float] | None:
        """(seconds per item, seconds already spent on the in-flight item)."""
        total, done = job.get("total"), job.get("done", 0)
        started = _parse_ts(job.get("started_at"))
        if started is None:
            return None
        now = datetime.now(timezone.utc)
        hist = hist_per_item(self._hist(job.get("name")), job.get("name"),
                                 job.get("kind"),
                             total_bucket(total))
        marked = _parse_ts(job.get("done_at"))
        current, in_flight = None, 0.0

        if marked is None:
            # No done_at: a record written before it was tracked, or a synthetic
            # one. Elapsed/done is the only evidence there is — keep the old
            # estimate rather than refusing. Nothing to subtract, so it holds
            # steady rather than ticking down.
            current = max((now - started).total_seconds(), 0.0) / done
        else:
            worked = (marked - started).total_seconds()
            in_flight = max((now - marked).total_seconds(), 0.0)
            if worked > 0:
                current = worked / done
            elif hist is None:
                # Timestamps are second-resolution, so a job whose items have
                # all landed inside one second has no rate of its own yet. Say
                # NOTHING rather than dividing by now — that grows every second
                # the current item is in flight, which is what made the estimate
                # count UP instead of down.
                return None

        if current is None:
            rate = hist
        elif hist is not None:
            w = min(1.0, (done / total) / ETA_CUTOVER_FRACTION)
            rate = w * current + (1 - w) * hist
        else:
            rate = current
        if rate is None:
            return None
        # An item that has far outrun the rate is evidence too. Completed work
        # alone says "6s a step" forever while the third step is ten minutes
        # in. Ordinary variance is not evidence, so nothing changes until the
        # in-flight item is OVERRUN_TOLERANCE times the rate; past that it is
        # priced at in_flight / tolerance, which is continuous at the threshold
        # and grows only as fast as the clock proves it must.
        if marked is not None and done < total:
            worked = max((marked - started).total_seconds(), 0.0)
            cost = max(rate, in_flight / OVERRUN_TOLERANCE)
            rate = max(rate, (worked + cost) / (done + 1))
        return rate, in_flight

    def progress(self, job: dict) -> tuple[float | None, str]:
        """(ratio 0..1 or None, mode).

        Computed here, once, so the page, the status line and any other reader
        cannot disagree about what a bar means. Four modes, most-honest first:

          items  done/total — real measurement
          time   elapsed against a duration the caller declared
          eta    elapsed against the median of this job's own past runs
          creep  nothing to measure against: the open-ended curve Claude Code's
                 own /compact bar uses, 1-exp(-t/90), capped so it never ends

        `time` and `eta` cap at 0.99: a job that overruns its estimate must not
        read as finished, because that is exactly when you most want to look.
        """
        status = job.get("status", "running")
        if status != "running":
            return (1.0 if status == "done" else None), status

        total, done = job.get("total"), job.get("done", 0)
        if total:
            return max(0.0, min(1.0, done / total)), "items"

        started = _parse_ts(job.get("started_at"))
        elapsed = (datetime.now(timezone.utc) - started).total_seconds() \
            if started else 0.0
        elapsed = max(0.0, elapsed)

        expect = job.get("expect_seconds")
        if expect and expect > 0:
            return min(0.99, elapsed / expect), "time"

        hist = hist_median_seconds(self._hist(job.get("name")), job.get("name"),
                                    job.get("kind"))
        if hist and hist > 0:
            return min(0.99, elapsed / hist), "eta"

        # Never ran under this exact name: borrow from similar jobs — same
        # name stem in the same project first, then the stem anywhere. The
        # distinct 'eta~' label keeps a borrowed estimate honest.
        stem = name_stem(job.get("name"))
        near = (self._stem_median(stem, job.get("kind"), job.get("project"))
                or self._stem_median(stem, job.get("kind"), None))
        if near and near > 0:
            return min(0.99, elapsed / near), "eta~"

        return min(0.95, 1 - math.exp(-elapsed / 90.0)), "creep"

    def snapshot(self) -> list[dict]:
        """Cached for SNAP_TTL: a status line per session polls every second,
        and under load the pollers queued behind one another until every
        handler slot was taken. Concurrent callers now share one computation;
        a write (upsert) drops the cache so a change still shows at once."""
        with self._snap_lock:
            if time.time() - self._snap_at > SNAP_TTL:
                self._snap_rows = self._snapshot()
                self._snap_at = time.time()
            return list(self._snap_rows)

    def _snapshot(self) -> list[dict]:
        """Every job, ordered as a tree: each parent immediately followed by
        its children, with a `depth` on every row.

        The tree is built here, once, so the page, the status line and the CLI
        cannot disagree about which row belongs under which — the same reason
        progress() lives here. Ordering by bare update time (what this did
        before sub-jobs) puts a child ABOVE its parent whenever the child
        stepped last, which for a pipeline step is most of the time.
        """
        with self.lock:
            live = list(self.jobs.values())
            done = list(self.finished)
            rows: list[dict] = []
            for job in live + done:
                out = dict(job)
                out["state"] = self.classify(job)
                out["eta_seconds"] = self.eta_seconds(job) \
                    if out["state"] == "running" else None
                out["progress"], out["progress_mode"] = self.progress(job)
                # Private: consumed by the tree rollup, stripped before serving.
                out["_rate"] = self.per_item_rate(job) \
                    if out["state"] == "running" else None
                rows.append(out)
        return _tree_order(rows)


_MEASURED = ("items", "items+sub")


def _tree_order(rows: list[dict]) -> list[dict]:
    """Arrange snapshot rows as a forest and roll children up into parents.

    A child attaches under its parent when the parent row is present, except
    a still-running child of a parent that has ENDED: that one is shown at the
    top level with `detached` saying why. Hiding it would lose live work;
    leaving it indented would draw an arrow to a row that is over.

    Rolled-up parent bar: an items-mode parent with running, *measured*
    children reads (done + Σ child fractions) / total, mode `items+sub`. Only
    measured children count — a creep or eta child is a guess, and folding a
    guess into a counted bar would make the count dishonest.
    """
    by_uid = {r["uid"]: r for r in rows if r.get("uid")}
    kids: dict[str, list[dict]] = {}
    roots: list[dict] = []
    for r in rows:
        par = by_uid.get(r.get("parent") or "")
        if par is not None and par is not r:
            if r["state"] in LIVE_STATES and par["state"] not in LIVE_STATES:
                r["detached"] = (f"parent '{par.get('name')}' ended "
                                 f"{par['state']}")
                roots.append(r)
            else:
                kids.setdefault(par["uid"], []).append(r)
        else:
            if r.get("parent") and r["state"] in LIVE_STATES and par is None:
                # Parent unknown to this daemon (expired, or never registered).
                r["detached"] = "parent ended"
            roots.append(r)

    # Rollup, deepest first so a grandchild's fraction reaches the root.
    def _rollup(r: dict, seen: set) -> None:
        if r["uid"] in seen:
            return
        seen.add(r["uid"])
        children = kids.get(r["uid"], [])
        for c in children:
            _rollup(c, seen)
        if (r["state"] in LIVE_STATES and r.get("progress_mode") == "items"
                and r.get("total")):
            frac = sum(min(1.0, c["progress"]) for c in children
                       if c["state"] in LIVE_STATES
                       and c.get("progress_mode") in _MEASURED
                       and c.get("progress") is not None)
            # A child that finished AFTER the parent's count last moved is a
            # step the parent has not counted yet. Dropping it the moment it
            # ends walks the bar backwards until the parent steps.
            landed = sum(1 for c in children
                         if c["state"] == "done"
                         and (c.get("finished_at") or "") > (r.get("done_at") or "~"))
            frac = min(frac + landed, max(0, r["total"] - r.get("done", 0)))
            if frac > 0:
                r["progress"] = min(1.0, (r.get("done", 0) + frac) / r["total"])
                r["progress_mode"] = "items+sub"
            # Time left rolls up the same way. The parent alone prices its
            # in-flight step as if untouched; the running child KNOWS how much
            # of that step is left. So: the slowest in-flight child's
            # time-left, plus the remaining whole steps at the parent's own
            # per-step rate. Any in-flight child without an estimate yet means
            # the parent keeps its own — a partial sum would read as precise.
            inflight = [c for c in children
                        if c["state"] in LIVE_STATES
                        and c.get("progress_mode") in _MEASURED]
            etas = [c.get("eta_seconds") for c in inflight]
            if inflight and all(e is not None for e in etas):
                rest = max(0, r["total"] - r.get("done", 0) - len(inflight))
                if rest == 0:
                    r["eta_seconds"] = max(etas)
                elif r.get("_rate") is not None:
                    r["eta_seconds"] = max(etas) + rest * r["_rate"]

    seen: set = set()
    for r in roots:
        _rollup(r, seen)

    def _latest(r: dict, seen: set) -> str:
        # A parent's position reflects activity anywhere beneath it, so a
        # pipeline whose step is busy does not sink below idle jobs.
        if r["uid"] in seen:
            return ""
        seen.add(r["uid"])
        ts = r.get("updated_at") or ""
        for c in kids.get(r["uid"], []):
            ts = max(ts, _latest(c, seen))
        return ts

    live_roots = [r for r in roots if r["state"] in LIVE_STATES]
    done_roots = [r for r in roots if r["state"] not in LIVE_STATES]
    live_roots.sort(key=lambda r: _latest(r, set()), reverse=True)
    done_roots.sort(key=lambda r: r.get("finished_at") or "", reverse=True)

    out: list[dict] = []
    placed: set = set()

    def _emit(r: dict, depth: int) -> None:
        if r["uid"] in placed:          # a parent cycle must not recurse forever
            return
        placed.add(r["uid"])
        r["depth"] = depth
        out.append(r)
        for c in sorted(kids.get(r["uid"], []),
                        key=lambda c: c.get("started_at") or ""):
            _emit(c, depth + 1)

    for r in live_roots + done_roots:
        _emit(r, 0)
    for r in rows:
        r.pop("_rate", None)
    # Anything only reachable through a cycle still gets shown, at the top.
    for r in rows:
        if r.get("uid") not in placed:
            placed.add(r.get("uid"))
            r["depth"] = 0
            out.append(r)
    return out


PAGE = """<!doctype html><meta charset="utf-8"><title>progress</title>
<style>
 body{font:14px/1.5 monospace;margin:2em auto;max-width:64em;background:#111;color:#ddd}
 h1{font-size:1.1em;color:#8ac} table{border-collapse:collapse;width:100%}
 td,th{padding:.25em .6em;text-align:left;border-bottom:1px solid #333}
 .running{color:#8c8}.done{color:#666}.failed{color:#e77}.orphaned{color:#e77}
 .stalled{color:#eb6}.bar{background:#333;height:.5em;min-width:8em}
 .bar>div{background:#8ac;height:100%}
 small{color:#777} a{color:#8ac} .mode{color:#777;font-size:.85em}
 /* A time/eta/creep bar is an estimate, not a measurement. Hatching it keeps
    that visible at a glance so an estimated bar is never read as a counted one. */
 .est>div{background:repeating-linear-gradient(90deg,#8ac 0 6px,#4a6a86 6px 12px)}
 tr.child td{border-bottom-color:#222} .sub{color:#aaa}
 #wire{display:none;background:#2a2312;color:#eb6;border:1px solid #554;
       padding:.4em .8em;margin-bottom:1em}
</style>
<div id="wire">these bars can also render live in your Claude Code status line —
no session has it wired yet. Ask Claude: <b>"set up the progress status line"</b>
(or see the plugin's SKILL.md, section <i>Status line</i>).</div>
<h1>progress <small id="ts"></small> <small id="filter"></small></h1>
<table><thead><tr><th>job</th><th>session</th><th>state</th><th>progress</th>
<th>eta</th><th>counters</th><th>detail</th></tr></thead>
<tbody id="rows"></tbody></table>
<h1 style="margin-top:2em">history <small>last runs per job · trend</small></h1>
<table><thead><tr><th>job</th><th>runs</th><th>durations</th><th>median</th>
<th>trend</th></tr></thead><tbody id="hist"></tbody></table>
<script>
function esc(s){const d=document.createElement("span");d.textContent=s==null?"":String(s);return d.innerHTML}
function dur(s){if(s==null)return"";s=Math.round(s);
 if(s<60)return s+"s";if(s<3600)return Math.floor(s/60)+"m"+String(s%60).padStart(2,"0")+"s";
 return Math.floor(s/3600)+"h"+String(Math.floor(s%3600/60)).padStart(2,"0")+"m"}
function spark(secs){const m=Math.max(...secs);
 return secs.map(s=>`<span style="display:inline-block;width:6px;margin-right:1px;`+
  `background:#8ac;height:${Math.max(2,Math.round(14*s/m))}px" title="${dur(s)}"></span>`).join("")}
// ?session=<id> narrows the page to one Claude Code session. The filter is
// applied by the daemon, not here, so the page and the status line ask the
// same question and cannot drift apart.
const Q=new URLSearchParams(location.search);
const SESSION=Q.get("session");
// The daemon now returns live work only unless asked otherwise, so the page
// carries the toggle rather than hiding finished rows with no way back.
const STATE=Q.get("state");
function qs(over){const p=new URLSearchParams();
 if(SESSION)p.set("session",SESSION);
 const s=over===undefined?STATE:over; if(s)p.set("state",s);
 const q=p.toString(); return q?"?"+q:"";}
function sessCell(j){
 if(!j.session)return "\u2014";
 const label=esc(j.session_name||j.session.slice(0,8));
 if(SESSION)return label;
 const p=new URLSearchParams();p.set("session",j.session);if(STATE)p.set("state",STATE);
 return `<a href="?${p.toString()}">${label}</a>`;
}
async function tick(){try{
 const r=await fetch("/jobs"+qs());
 const d=await r.json();
 document.getElementById("ts").textContent=d.now;
 const bits=[];
 if(SESSION){const p2=new URLSearchParams();if(STATE)p2.set("state",STATE);
  const href=p2.toString()?"?"+p2.toString():"?";
  bits.push(`session ${esc(SESSION.slice(0,8))} <a href="${href}">\u2715</a>`);}
 bits.push(STATE==="all"
  ?`showing all <a href="${qs(null)}">live only</a>`
  :`live only <a href="${qs("all")}">show all</a>`);
 document.getElementById("filter").innerHTML="\u00b7 "+bits.join(" \u00b7 ");
 // Discovery banner: session-scoped work exists but no status-line renderer
 // has ever polled this daemon \u2014 the person likely never found the integration.
 document.getElementById("wire").style.display=
  (d.statusline_seen===false&&d.jobs.some(j=>j.session))?"block":"none";
 document.getElementById("rows").innerHTML=d.jobs.map(j=>{
  const p=j.progress;
  // items+sub is still a measurement (a count plus measured children), so it
  // is drawn solid like items; only time/eta/creep are hatched as estimates.
  const measured=["items","items+sub","done"];
  const est=j.progress_mode&&!measured.includes(j.progress_mode);
  let bar;
  if(p==null){bar=j.done;}
  else{
   const pct=Math.round(100*p);
   const tail=j.progress_mode==="items"?`${j.done}/${j.total}`
    :j.progress_mode==="items+sub"
     ?`${j.done}/${j.total} <span class="mode">+sub ${pct}%</span>`
    :`${pct}% <span class="mode">${esc(j.progress_mode)}</span>`;
   bar=`<div class="bar${est?" est":""}"><div style="width:${pct}%"></div></div>${tail}`;
  }
  const c=j.counters?Object.entries(j.counters).map(([k,v])=>k+"="+v).join(" "):"";
  const note=j.detached?` <span class="stalled">(${esc(j.detached)})</span>`:"";
  const det=esc(j.detail||j.error||"")+note+(j.tail?` <details><summary>output</summary><pre>${esc(j.tail)}</pre></details>`:"");
  // Sub-jobs: the server already ordered rows as a tree and set depth, so the
  // page only indents — it never re-derives which row belongs under which.
  const d=j.depth||0;
  const nm=d?`<span class="sub" style="padding-left:${d*1.2}em">↳ ${esc(j.name)}</span>`:esc(j.name);
  return `<tr class="${j.state}${d?" child":""}"><td>${nm}</td><td>${sessCell(j)}</td>`+
   `<td>${j.state}</td>`+
   `<td>${bar}</td><td>${dur(j.eta_seconds)}</td><td>${esc(c)}</td>`+
   `<td>${det}</td></tr>`}).join("");
 const h=await (await fetch("/history")).json();
 document.getElementById("hist").innerHTML=h.names.map(n=>{
  const t=n.trend=="stable"?"":`<span class="${n.trend=='slowing'?'failed':'running'}">`+
   `${n.trend} ${n.trend_pct>0?"+":""}${n.trend_pct}%</span>`;
  return `<tr><td>${esc(n.name)}</td><td>${n.runs}</td><td>${spark(n.seconds)}</td>`+
   `<td>${dur(n.median)}</td><td>${t}</td></tr>`}).join("");
}catch(e){}}
tick();setInterval(tick,2000);
</script>"""


LOG_MAX_BYTES = 5 * 1024 * 1024   # daemon.log size cap
SNAP_TTL = 0.5
LOG_BACKUPS = 3                   # daemon.log.1 .. daemon.log.3 are kept
WEDGE_SECONDS = 30                # slots full this long = wedged; a client replaces the daemon
SPARE_HANDLERS = 4                # kept for /health and /shutdown when the rest are taken
MAX_HANDLERS = 64                 # concurrent request threads; more get a 503
CLIENT_GONE = (BrokenPipeError, ConnectionResetError, ConnectionAbortedError,
               TimeoutError)


class RotatingLog:
    """A text stream that caps its own file. The daemon's stdout/stderr point
    at daemon.log for its whole life (weeks), so rotation has to happen inside
    the daemon — a size check at spawn time never fires. Line-ish writes from
    many handler threads are serialised by one lock, so records are not
    interleaved the way two threads sharing a raw fd interleave them."""

    def __init__(self, path: Path, max_bytes: int = LOG_MAX_BYTES,
                 backups: int = LOG_BACKUPS, own_stdio: bool = False):
        self.path, self.max_bytes, self.backups = Path(path), max_bytes, backups
        self.own_stdio = own_stdio
        self._lock = threading.Lock()
        self._f = None
        self._open()

    def _trim_runaway(self) -> None:
        """A log left by a daemon with no cap can be gigabytes. Keep only its
        last max_bytes — the recent evidence — so rotation never banks the
        whole thing as a backup."""
        try:
            if self.path.stat().st_size <= 4 * self.max_bytes:
                return
            tmp = self.path.with_name(self.path.name + ".trim")
            with open(self.path, "rb") as src, open(tmp, "wb") as dst:
                src.seek(-self.max_bytes, os.SEEK_END)
                src.readline()   # drop the partial first line
                shutil.copyfileobj(src, dst)
            tmp.replace(self.path)
        except OSError:
            pass

    def _open(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._trim_runaway()
        self._f = open(self.path, "a", encoding="utf-8", errors="replace",
                       buffering=1)
        if self.own_stdio:
            # The spawner handed us the OLD file as fds 1 and 2. Left alone,
            # they keep a trimmed or rotated 5 GB inode alive (and its disk
            # space) until the daemon exits, which is weeks.
            for fd in (1, 2):
                try:
                    os.dup2(self._f.fileno(), fd)
                except OSError:
                    pass

    def _rotate(self) -> None:
        self._f.close()
        for i in range(self.backups, 0, -1):
            src = self.path if i == 1 else self.path.with_name(
                f"{self.path.name}.{i - 1}")
            dst = self.path.with_name(f"{self.path.name}.{i}")
            try:
                if i == self.backups:
                    dst.unlink(missing_ok=True)
                if src.exists():
                    src.replace(dst)
            except OSError:
                pass
        self._open()

    def write(self, text: str) -> int:
        with self._lock:
            try:
                if self._f.tell() >= self.max_bytes:
                    self._rotate()
                self._f.write(text)
            except (OSError, ValueError):
                pass   # a full disk must not take the tracker down
        return len(text)

    def flush(self) -> None:
        with self._lock:
            try:
                self._f.flush()
            except (OSError, ValueError):
                pass

    def isatty(self) -> bool:
        return False


class QuietServer(ThreadingHTTPServer):
    """ThreadingHTTPServer that (a) does not print a traceback when a client
    leaves before the answer is written — that is routine for a status line
    that polls every second and times out — and (b) caps concurrent handler
    threads, so a stuck call cannot grow the thread count without bound."""

    daemon_threads = True
    request_queue_size = 128

    def __init__(self, *a, **kw):
        self._slots = threading.BoundedSemaphore(MAX_HANDLERS)
        self._spare = threading.BoundedSemaphore(SPARE_HANDLERS)
        self.full_since = None   # when the slots last ran out; None = has room
        super().__init__(*a, **kw)

    def handle_error(self, request, client_address):
        if isinstance(sys.exc_info()[1], CLIENT_GONE):
            return
        super().handle_error(request, client_address)

    def _is_control(self, request) -> bool:
        """Peek at the request line: /health and /shutdown must answer even
        when every normal slot is stuck, or a client cannot tell a wedged
        daemon from a healthy one, nor ask it to step aside."""
        try:
            request.settimeout(0.05)
            head = request.recv(32, socket.MSG_PEEK)
            request.settimeout(None)
        except OSError:
            return False
        return head.startswith((b"GET /health", b"POST /shutdown"))

    def process_request(self, request, client_address):
        if self._slots.acquire(blocking=False):
            self.full_since = None
        else:
            if self.full_since is None:
                self.full_since = time.time()
            if self._is_control(request) and self._spare.acquire(blocking=False):
                t = threading.Thread(target=self._spare_thread,
                                     args=(request, client_address), daemon=True)
                t.start()
                return
            try:   # tell the caller to back off instead of queueing a thread
                request.sendall(b"HTTP/1.0 503 Service Unavailable\r\n"
                                b"Content-Length: 0\r\n\r\n")
            except OSError:
                pass
            self.shutdown_request(request)
            return
        super().process_request(request, client_address)

    def _spare_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._spare.release()

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._slots.release()


def run_daemon(bind_port: int | None = None,
               sweep_interval: float | None = None) -> None:
    tracker = Tracker()
    # A wired status line polls /jobs?session=... every second, so one such
    # query this boot proves a renderer exists — the accurate answer to "is
    # the status-line integration set up", with nobody's settings parsed.
    # The discovery surfaces (page banner, advisory tip, whats-new hook)
    # all read this one flag.
    wired = {"statusline_seen": False}
    interval = sweep_interval if sweep_interval is not None else float(
        os.environ.get("PROGRESS_SWEEP", "2.0"))

    def sweeper():
        while True:
            time.sleep(interval)
            tracker.sweep()

    threading.Thread(target=sweeper, daemon=True).start()

    class Handler(BaseHTTPRequestHandler):
        timeout = 10   # a client that stalls mid-request frees its thread

        def log_message(self, *a):  # quiet
            pass

        def _send(self, code: int, body: bytes, ctype: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, code: int = 200) -> None:
            self._send(code, json.dumps(obj).encode(), "application/json")

        def do_GET(self):
            path = urllib.parse.urlparse(self.path)
            if path.path == "/":
                self._send(200, PAGE.encode(), "text/html; charset=utf-8")
            elif path.path == "/health":
                self._json({"ok": True, "pid": os.getpid(),
                            "version": plugin_version(),
                            "saturated_for": (time.time() - srv.full_since) if srv.full_since else 0,
                            "statusline_seen": wired["statusline_seen"]})
            elif path.path == "/jobs":
                rows = tracker.snapshot()
                q = urllib.parse.parse_qs(path.query)

                want = (q.get("session") or [None])[0]
                # The band mod asks with view=mod. It is a renderer too, but
                # it must not count as the status line: its `auto` mode hides
                # itself when a status line is wired, and it would be reading
                # its own polls back as proof of one.
                is_mod = (q.get("view") or [None])[0] == "mod"
                if want and not is_mod:
                    wired["statusline_seen"] = True
                if want:
                    # Exact match only. A job with no session (cron, bare shell)
                    # is deliberately excluded: a per-session view that quietly
                    # included machine-wide work would be worse than useless.
                    rows = [r for r in rows if r.get("session") == want]

                # state: absent -> live work only. A channel you glance at
                # should answer "what is happening now"; finished rows are
                # history and are one ?state=all away. Explicit states may be
                # comma-separated (?state=done,failed).
                state_q = (q.get("state") or [None])[0]
                if state_q != "all":
                    if state_q:
                        wanted = [s.strip() for s in state_q.split(",") if s.strip()]
                        rows = [r for r in rows if r.get("state") in wanted]
                    else:
                        # Live default: running work, plus anything that finished
                        # within the linger window so a job is actually seen
                        # reaching 100% instead of blinking out of existence.
                        linger = _linger_seconds()
                        now_dt = datetime.now(timezone.utc)

                        def _live(r: dict) -> bool:
                            if r.get("state") in LIVE_STATES:
                                return True
                            ts = _parse_ts(r.get("finished_at"))
                            return ts is not None and \
                                (now_dt - ts).total_seconds() <= linger

                        rows = [r for r in rows if _live(r)]

                self._json({"now": _now(), "jobs": rows,
                            "statusline_seen": wired["statusline_seen"]})
            elif path.path == "/forecast":
                name = urllib.parse.parse_qs(path.query).get("name", [""])[0]
                self._json({"text": forecast_text(tracker.history, name)})
            elif path.path == "/history":
                self._json({"names": history_summary(tracker.history)})
            else:
                self._json({"error": "not found"}, 404)

        def do_POST(self):
            if self.path == "/shutdown":
                # Upgrade handshake: a newer client asks this daemon to step
                # aside so the port lease passes to a fresh spawn of the new
                # code. Live jobs survive the swap — every producer
                # re-registers on its next flush. Localhost bind is the only
                # auth, same trust model as the rest of the API.
                self._json({"ok": True, "pid": os.getpid()})
                threading.Thread(target=srv.shutdown, daemon=True).start()
                return
            if self.path != "/jobs":
                self._json({"error": "not found"}, 404)
                return
            try:
                length = int(self.headers.get("Content-Length", 0))
            except ValueError:
                length = -1
            # A job record is a few hundred bytes. Refuse to read a body
            # whose declared size is absurd, rather than read it and then
            # decide — any local process can post here.
            if not 0 <= length <= MAX_POST_BYTES:
                self._json({"error": "body too large"}, 413)
                return
            try:
                rec = json.loads(self.rfile.read(length))
                if not isinstance(rec, dict) or "uid" not in rec:
                    raise ValueError("job record needs a uid")
            except (json.JSONDecodeError, ValueError) as e:
                self._json({"error": str(e)}, 400)
                return
            tracker.upsert(rec)
            self._json({"ok": True})

    srv = QuietServer(("127.0.0.1", bind_port or port()), Handler)
    print(f"progress daemon on {base_url()} (history: {home() / 'history.jsonl'})")
    srv.serve_forever()


# ── producer side ──────────────────────────────────────────────────────────

def _post_job(rec: dict, timeout: float = 1.0) -> bool:
    req = urllib.request.Request(
        base_url() + "/jobs", data=json.dumps(rec).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout):
            return True
    except (urllib.error.URLError, ConnectionError, TimeoutError, OSError):
        return False


def _get_json(path: str, timeout: float = 2.0) -> dict | None:
    try:
        with urllib.request.urlopen(base_url() + path, timeout=timeout) as r:
            return json.loads(r.read())
    except (urllib.error.URLError, ConnectionError, TimeoutError,
            OSError, json.JSONDecodeError):
        return None


_spawn_attempted = False


def _post_plain(path: str, timeout: float = 1.0) -> bool:
    req = urllib.request.Request(base_url() + path, data=b"{}", method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout):
            return True
    except (urllib.error.URLError, ConnectionError, TimeoutError, OSError):
        return False


def ensure_daemon() -> bool:
    """Auto-spawn: producers never require a separately-managed service.
    Binding the port is the single-instance lease, so a lost race is a win
    (someone else's daemon answers). One spawn attempt per process.

    Upgrade handshake: when the answering daemon reports an OLDER version
    than this client (plugin upgraded; the old daemon still holds the port),
    ask it to shut down — falling back to SIGTERM on its reported pid for
    pre-0.4 daemons that have no /shutdown — and spawn the new code. Only a
    strictly newer client evicts, so a dev checkout ('dev' sorts below every
    release) and concurrent same-version producers never churn the daemon.
    Live jobs survive: producers re-register on their next flush."""
    global _spawn_attempted
    health = _get_json("/health", timeout=0.5)
    if health:
        wedged = (health.get("saturated_for") or 0) >= WEDGE_SECONDS
        if not wedged and _ver_tuple(plugin_version()) <= _ver_tuple(health.get("version")):
            return True
        if not _post_plain("/shutdown"):
            try:
                os.kill(int(health.get("pid") or 0), signal.SIGTERM)
            except (OSError, ValueError, TypeError):
                pass
        for _ in range(20):
            time.sleep(0.1)
            if not _get_json("/health", timeout=0.3):
                break
        else:
            return True  # it would not die; an old tracker beats none
    if _spawn_attempted:
        return False
    _spawn_attempted = True
    home().mkdir(parents=True, exist_ok=True)
    log = open(home() / "daemon.log", "ab")
    subprocess.Popen([sys.executable, os.path.abspath(__file__), "daemon"],
                     stdout=log, stderr=log, stdin=subprocess.DEVNULL,
                     start_new_session=True, env=os.environ.copy())
    for _ in range(30):
        time.sleep(0.1)
        if _get_json("/health", timeout=0.5):
            return True
    return False


class Job:
    """Context-managed progress record. Exiting on an exception reports a
    failure; only SIGKILL-class deaths go silent, and the daemon's pid sweep
    catches those. If the daemon can't be reached or spawned, the job runs
    as a warn-once no-op — work never fails because the tracker is sick."""

    def __init__(self, name: str, total: int | None = None, kind: str = "local",
                 source: str | None = None, detail: str | None = None,
                 project: str | None = None, expect_seconds: float | None = None,
                 ping_timeout: float | None = None, parent: str | None = None,
                 parent_name: str | None = None):
        self.name, self.total, self.kind = name, total, kind
        # Sub-job link: the uid of the job this one runs inside. Unset, it is
        # inherited from $PROGRESS_PARENT, which is how a shell pipeline nests
        # every step — including a `progress run` or a tap it launches —
        # without passing tokens down by hand. An empty value means top level.
        self.parent = parent if parent is not None \
            else (os.environ.get("PROGRESS_PARENT") or None)
        self.parent_name = parent_name
        self._children: list["Job"] = []
        self._open = False
        self.source, self.detail = source, detail
        self.project = project or os.path.basename(os.getcwd())
        # Time-based work: pass expect_seconds when the job knows roughly how
        # long it should take but cannot count items (a download, a remote
        # build). Leave both total and expect_seconds unset and the bar falls
        # back to this job's own history, then to an open-ended creep.
        self.expect_seconds = expect_seconds
        # Watchdog: if the producer goes quiet for longer than this, the job is
        # declared stopped. Distinct from `stalled` (a learned, advisory guess
        # that resolves itself) and from `orphaned` (the pid is provably gone).
        # This is for producers whose pid says nothing useful — a remote job, a
        # shell that forks, anything polled rather than owned.
        self.ping_timeout = ping_timeout
        self.session, self.session_name, self.agent = session_identity()
        self.uid = uuid.uuid4().hex
        self.done = 0
        self.tail: str | None = None    # last output lines, shown on the page
        self.counters: dict[str, int] = {}
        self._connected = False
        self._steps_since_flush = 0
        self._last_flush = 0.0
        self._last_step: float | None = None
        self._gaps: list[float] = []
        self._t0 = 0.0

    def _record(self, status: str = "running", error: str | None = None,
                seconds: float | None = None) -> dict:
        rec = {
            "uid": self.uid, "name": self.name, "kind": self.kind,
            "source": self.source, "project": self.project,
            "total": self.total, "done": self.done, "status": status,
            "expect_seconds": self.expect_seconds,
            "ping_timeout": self.ping_timeout,
            "session": self.session, "session_name": self.session_name,
            "agent": self.agent,
            "detail": self.detail, "tail": self.tail,
            "counters": self.counters or None,
            "pid": os.getpid(), "host": os.uname().nodename,
            "parent": self.parent, "parent_name": self.parent_name,
        }
        if status != "running":
            rec["error"] = error
            rec["seconds"] = seconds
            rec["per_item"] = (seconds / self.done) if self.done and seconds else None
            rec["p95_gap"] = _percentile(self._gaps, 0.95) \
                if len(self._gaps) >= 5 else None
        return rec

    def __enter__(self) -> "Job":
        self._connected = ensure_daemon()
        if not self._connected:
            print(f"progress: daemon unreachable — '{self.name}' untracked",
                  file=sys.stderr)
        self._t0 = time.monotonic()
        self._last_flush = self._t0
        self._open = True
        self._flush()
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        status = "failed" if exc_type else "done"
        error = f"{exc_type.__name__}: {exc}"[:500] if exc_type else None
        # Children close BEFORE the parent: a parent that reads done while a
        # child row still reads running is the dangling-arrow bug this exists
        # to prevent. A child already exited through its own `with` is left
        # alone; one opened by hand and never closed is cancelled, naming why.
        for c in self._children:
            if c._open:
                c._close("cancelled",
                         f"parent '{self.name}' ended {status}")
        self._close(status, error)
        return False  # never swallow the exception

    def _close(self, status: str, error: str | None = None) -> None:
        if not self._open:
            return
        self._open = False
        self._flush(status=status, error=error,
                    seconds=time.monotonic() - self._t0)
        # Terminal. A later step() on a closed job must not re-register it as
        # running — the server would take that as a fresh upsert.
        self._connected = False

    def child(self, name: str, **kwargs) -> "Job":
        """A sub-job of this one, as a context manager:

            with Job('pipeline rome', total=34) as p:
                for step in steps:
                    with p.child(step.name, total=step.size) as c:
                        ...

        The child keeps its own plain name, so its duration history is shared
        with standalone runs of the same step. It inherits this job's kind and
        project unless overridden; session and pid follow automatically.
        """
        kwargs.setdefault("kind", self.kind)
        kwargs.setdefault("project", self.project)
        c = Job(name, parent=self.uid, parent_name=self.name, **kwargs)
        self._children.append(c)
        return c

    def step(self, n: int = 1, detail: str | None = None, **counters: int) -> None:
        now = time.monotonic()
        if self._last_step is not None:
            self._gaps.append(now - self._last_step)
        self._last_step = now
        self.done += n
        if detail is not None:
            self.detail = detail
        for k, v in counters.items():
            self.counters[k] = self.counters.get(k, 0) + int(v)
        self._steps_since_flush += n
        if (self._steps_since_flush >= FLUSH_EVERY_STEPS
                or now - self._last_flush >= FLUSH_EVERY_SECONDS):
            self._flush()

    def set_total(self, total: int) -> None:
        self.total = total
        self._flush()

    def _flush(self, status: str = "running", error: str | None = None,
               seconds: float | None = None) -> None:
        self._steps_since_flush = 0
        self._last_flush = time.monotonic()
        if not self._connected:
            return
        # A mid-run daemon restart just means the next flush re-registers —
        # the producer is the source of truth for its own job.
        self._connected = _post_job(self._record(status, error, seconds)) \
            or ensure_daemon() and _post_job(self._record(status, error, seconds))


# ── CLI ────────────────────────────────────────────────────────────────────

def _fmt_dur(s: float | None) -> str:
    if s is None:
        return "?"
    s = int(s)
    if s < 60:
        return f"{s}s"
    if s < 3600:
        return f"{s // 60}m{s % 60:02d}s"
    return f"{s // 3600}h{(s % 3600) // 60:02d}m"


def _fmt_row(j: dict) -> str:
    state = j.get("state", j.get("status", "?"))
    frac = (f"{j.get('done', 0)}/{j['total']}" if j.get("total")
            else str(j.get("done", 0)))
    eta = f" eta {_fmt_dur(j['eta_seconds'])}" if j.get("eta_seconds") else ""
    counters = ""
    if j.get("counters"):
        counters = " " + " ".join(f"{k}={v}" for k, v in j["counters"].items())
    detail = f" · {j['detail']}" if j.get("detail") else ""
    err = f" · {j['error']}" if j.get("error") else ""
    mark = {"running": "▶", "done": "✓", "failed": "✗", "orphaned": "☠",
            "stalled": "⏸", "cancelled": "∅"}.get(state, "?")
    depth = int(j.get("depth") or 0)
    name = ("  " * (depth - 1) + "↳ " if depth else "") + str(j.get("name", "?"))
    if j.get("detached"):
        detail += f" · {j['detached']}"
    return (f"{mark} {name:32.32} {state:9} {frac:>13}{eta}"
            f"{counters}{detail}{err}")


def cmd_list() -> list[str]:
    if not _get_json("/health", timeout=0.5):
        return [f"(no daemon on {base_url()} — nothing tracked; it starts"
                " with the first job)"]
    # Deliberate surface: `list` is asked for, so it shows everything. Only the
    # ambient surfaces (page, status line) default to live work.
    data = _get_json("/jobs?state=all")
    if not data:
        return ["(daemon unreachable)"]
    return [_fmt_row(j) for j in data["jobs"]] or ["(no jobs)"]


def cmd_watch(interval: float) -> None:
    try:
        while True:
            lines = cmd_list()
            sys.stdout.write("\x1b[2J\x1b[H")
            print(f"progress · {base_url()} · {_now()}  (ctrl-c to quit)\n")
            print("\n".join(lines))
            sys.stdout.flush()
            time.sleep(interval)
    except KeyboardInterrupt:
        pass


def cmd_run(argv: list[str]) -> int:
    """Wrap an arbitrary command as a job: no per-item granularity, but the
    run lands in the channel and its duration feeds the forecast."""
    import argparse
    ap = argparse.ArgumentParser(prog="progress run")
    ap.add_argument("--name", required=True)
    ap.add_argument("--kind", default="background")
    ap.add_argument("--total", type=int)
    ap.add_argument("cmd", nargs="+")
    a = ap.parse_args(argv)
    from collections import deque
    tail: deque[str] = deque(maxlen=30)
    with Job(a.name, total=a.total, kind=a.kind,
             detail=" ".join(a.cmd)[:120]) as j:
        # Tee the command's output: the terminal sees everything live, the
        # channel keeps the last lines so a failed row on the page shows WHY.
        proc = subprocess.Popen(a.cmd, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True,
                                errors="replace")
        for line in proc.stdout:
            sys.stdout.write(line)
            tail.append(line.rstrip("\n"))
        rc = proc.wait()
        j.tail = "\n".join(tail)[-2000:]
        if rc != 0:
            raise RuntimeError(f"exit code {rc}")
        if a.total:
            j.done = a.total
    return rc


def cmd_mirror(argv: list[str]) -> int:
    """Watcher for work we did not start and cannot instrument. Polls a
    status command, mirrors its numbers into the channel, exits when idle.
    The live job (its pid checked by the daemon sweep) is the lease: a
    second mirror for the same source refuses to start."""
    import argparse
    ap = argparse.ArgumentParser(prog="progress mirror")
    ap.add_argument("--name", required=True)
    ap.add_argument("--source", required=True)
    ap.add_argument("--poll-cmd", required=True,
                    help="shell command printing '<done> <total>', '<done>', or "
                         "'idle'; an optional SECOND line '<done> <total> <name>' "
                         "is the current sub-step, shown as a child job")
    ap.add_argument("--interval", type=float, default=30)
    ap.add_argument("--idle-after", type=int, default=2,
                    help="consecutive idle polls before the watcher exits")
    a = ap.parse_args(argv)

    ensure_daemon()
    data = _get_json("/jobs") or {"jobs": []}
    for j in data["jobs"]:
        if (j.get("source") == a.source and j.get("state") == "running"):
            print(f"refusing: live watcher pid={j.get('pid')} already mirrors"
                  f" source '{a.source}'", file=sys.stderr)
            return 3

    idle = 0
    sub: Job | None = None       # the current sub-step's child job, if any
    with Job(a.name, kind="external", source=a.source) as j:
        while idle < a.idle_after:
            out = subprocess.run(a.poll_cmd, shell=True, capture_output=True,
                                 text=True, timeout=60).stdout.strip()
            lines = out.splitlines() or [""]
            m = re.match(r"^(\d+)(?:\s+(\d+))?", lines[0])
            sm = re.match(r"^(\d+)\s+(\d+)\s+(.+?)\s*$", lines[1]) \
                if len(lines) > 1 else None
            if out.lower().startswith("idle") or not m:
                idle += 1
            else:
                idle = 0
                j.done = int(m.group(1))
                if m.group(2):
                    j.total = int(m.group(2))
                if j.total and j.done >= j.total:
                    idle = a.idle_after
            # A different sub-step name means the previous one finished: the
            # source moved on, which is the only completion signal a watcher
            # of someone else's work ever gets.
            if sub is not None and (sm is None or sm.group(3) != sub.name):
                sub.done = sub.total or sub.done
                sub._close("done")
                sub = None
            if sm is not None:
                if sub is None:
                    sub = j.child(sm.group(3), total=int(sm.group(2)))
                    sub.__enter__()
                sub.done, sub.total = int(sm.group(1)), int(sm.group(2))
                sub._flush()
            j.step(0)  # heartbeat flush: updates the row without inflating done
            j._flush()
            if idle < a.idle_after:
                time.sleep(a.interval)
    return 0


# ── shell integration: start / step / finish ───────────────────────────────
# Any script that can run a command can be a producer. `start` registers the
# job and prints a token; the cross-invocation producer state (done, counters,
# step gaps) lives in a token file, so `step` needs no daemon round-trip to
# know where it is. Liveness anchors to the CALLING script's pid (getppid),
# not the short-lived CLI process — a dead script is orphaned correctly.

_GAPS_KEEP = 100


def _token_path(token: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{32}", token):
        raise SystemExit(f"progress: malformed token '{token}'")
    return home() / "tokens" / f"{token}.json"


def _token_load(token: str) -> dict:
    path = _token_path(token)
    if not path.exists():
        raise SystemExit(f"progress: unknown token {token} (already finished,"
                         " or started under a different $PROGRESS_HOME)")
    return json.loads(path.read_text(encoding="utf-8"))

def _token_save(token: str, state: dict) -> None:
    path = _token_path(token)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state), encoding="utf-8")
    tmp.replace(path)


def _token_record(state: dict, status: str = "running",
                  error: str | None = None) -> dict:
    rec = {k: state.get(k) for k in
           ("uid", "name", "kind", "source", "project", "total", "done",
            "detail", "pid", "host",
            "expect_seconds", "ping_timeout",
            "session", "session_name", "agent",
            # A field missing from this list never reaches the server, however
            # happily the server would store it — which is exactly how a
            # --parent would have been dropped without an error.
            "parent", "parent_name")}
    rec["status"] = status
    rec["counters"] = state.get("counters") or None
    if status != "running":
        started = _parse_ts(state.get("started_at"))
        seconds = (datetime.now(timezone.utc) - started).total_seconds() \
            if started else None
        rec["error"] = error
        rec["seconds"] = seconds
        rec["per_item"] = (seconds / state["done"]) \
            if state.get("done") and seconds else None
        gaps = state.get("gaps") or []
        rec["p95_gap"] = _percentile(gaps, 0.95) if len(gaps) >= 5 else None
    return rec


def _caller_pid() -> int:
    """The pid a job's liveness should anchor to: the calling script.

    `$(progress start ...)` inside an `&&`/`||` list, a pipeline or a shell
    function leaves bash holding an extra forked subshell, so getppid() is a
    process that exits within a second. A forked subshell has the same
    cmdline as the shell that forked it (a nested script does not), so climb
    while parent and grandparent look identical. Linux only; anywhere else
    this is plain getppid().
    """
    def cmdline(pid: int) -> bytes | None:
        try:
            return Path(f"/proc/{pid}/cmdline").read_bytes()
        except OSError:
            return None

    def ppid(pid: int) -> int | None:
        try:
            tail = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1]
            return int(tail.split()[1])
        except (OSError, IndexError, ValueError):
            return None

    pid = os.getppid()
    for _ in range(8):
        up = ppid(pid)
        mine = cmdline(pid)
        if not up or up <= 1 or not mine or mine != cmdline(up):
            break
        pid = up
    return pid


def cmd_start(argv: list[str]) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="progress start")
    ap.add_argument("--name", required=True)
    ap.add_argument("--total", type=int)
    ap.add_argument("--seconds", type=float, dest="expect_seconds",
                    help="expected duration; fills the bar on time when there "
                         "is nothing to count")
    ap.add_argument("--timeout", type=float, dest="ping_timeout",
                    help="declare the job stopped after this many seconds "
                         "without a step or ping")
    ap.add_argument("--kind", default="local")
    ap.add_argument("--source")
    ap.add_argument("--detail")
    ap.add_argument("--pid", type=int,
                    help="liveness pid (default: the calling script, found by climbing out of bash subshells)")
    ap.add_argument("--parent", metavar="TOKEN",
                    default=os.environ.get("PROGRESS_PARENT") or None,
                    help="run as a sub-job of this token (default: "
                         "$PROGRESS_PARENT, so an exported parent nests every "
                         "sub-script)")
    a = ap.parse_args(argv)
    parent_name = None
    if a.parent:
        try:
            parent_name = _token_load(a.parent).get("name")
        except SystemExit:
            # The parent may be another host's job or already finished; the
            # link is still recorded and the server derives what it means.
            parent_name = None
    state = {
        "uid": uuid.uuid4().hex, "name": a.name, "kind": a.kind,
        "source": a.source, "project": os.path.basename(os.getcwd()),
        "total": a.total, "done": 0, "detail": a.detail,
        "expect_seconds": a.expect_seconds, "ping_timeout": a.ping_timeout,
        "session": session_identity()[0], "session_name": session_identity()[1],
        "agent": session_identity()[2],
        "counters": {}, "gaps": [], "last_step": None,
        "last_post": 0.0, "started_at": _now(),
        "pid": a.pid or _caller_pid(), "host": os.uname().nodename,
        "parent": a.parent, "parent_name": parent_name,
    }
    _token_save(state["uid"], state)
    if ensure_daemon():
        _post_job(_token_record(state))
    else:
        print(f"progress: daemon unreachable — '{a.name}' untracked",
              file=sys.stderr)
    print(state["uid"])
    return 0


def cmd_step(argv: list[str]) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="progress step")
    ap.add_argument("token")
    ap.add_argument("-n", type=int, default=1, help="items completed (default 1)")
    ap.add_argument("--done", type=int, help="set the absolute count instead")
    ap.add_argument("--total", type=int, help="set/adjust the total")
    ap.add_argument("--detail")
    ap.add_argument("--count", action="append", default=[],
                    metavar="KEY=N", help="categorical counter, repeatable")
    a = ap.parse_args(argv)
    state = _token_load(a.token)
    now = time.time()
    if state.get("last_step") is not None:
        state.setdefault("gaps", []).append(now - state["last_step"])
        state["gaps"] = state["gaps"][-_GAPS_KEEP:]
    state["last_step"] = now
    state["done"] = a.done if a.done is not None else state.get("done", 0) + a.n
    if a.total is not None:
        state["total"] = a.total
    if a.detail is not None:
        state["detail"] = a.detail
    for kv in a.count:
        k, _, v = kv.partition("=")
        state.setdefault("counters", {})
        state["counters"][k] = state["counters"].get(k, 0) + int(v or 1)
    # Same throttle discipline as the library: the token remembers the last
    # POST, so a tight shell loop stays a trickle of requests.
    if a.total is not None or now - state.get("last_post", 0) >= FLUSH_EVERY_SECONDS:
        if _post_job(_token_record(state)):
            state["last_post"] = now
    _token_save(state["uid"], state)
    return 0


def cmd_ping(argv: list[str]) -> int:
    """Heartbeat, with optional overrides.

    `step` advances a count and is throttled; `ping` says "still alive" and
    always POSTs immediately, because a heartbeat a throttle might swallow is
    not a heartbeat. Use it for time-based work with nothing to count, and to
    correct a job's shape mid-run (--total/--seconds/--timeout).
    """
    import argparse
    ap = argparse.ArgumentParser(prog="progress ping")
    ap.add_argument("token")
    ap.add_argument("-n", type=int, default=0,
                    help="items completed since the last ping (default 0)")
    ap.add_argument("--done", type=int, help="set the absolute count instead")
    ap.add_argument("--total", type=int, help="override the total")
    ap.add_argument("--seconds", type=float, dest="expect_seconds",
                    help="override the expected duration")
    ap.add_argument("--timeout", type=float, dest="ping_timeout",
                    help="override the no-ping-means-stopped window")
    ap.add_argument("--detail")
    a = ap.parse_args(argv)

    state = _token_load(a.token)
    now = time.time()
    if a.done is not None:
        state["done"] = a.done
    elif a.n:
        state["done"] = state.get("done", 0) + a.n
    for key, val in (("total", a.total), ("expect_seconds", a.expect_seconds),
                     ("ping_timeout", a.ping_timeout), ("detail", a.detail)):
        if val is not None:
            state[key] = val
    if a.n or a.done is not None:
        state["last_step"] = now
    if _post_job(_token_record(state)):     # never throttled
        state["last_post"] = now
    _token_save(state["uid"], state)
    return 0


def cmd_finish(argv: list[str]) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="progress finish")
    ap.add_argument("token")
    ap.add_argument("--fail", metavar="ERROR",
                    help="finish as failed with this error")
    ap.add_argument("--cancel", action="store_true")
    a = ap.parse_args(argv)
    state = _token_load(a.token)
    status = "failed" if a.fail else "cancelled" if a.cancel else "done"
    ensure_daemon()
    # Children first, for the same reason Job.__exit__ does it: a finished
    # parent above a still-running child is a dangling row.
    _finish_child_tokens(a.token, f"parent '{state.get('name')}' ended {status}")
    _post_job(_token_record(state, status=status, error=a.fail))
    _token_path(a.token).unlink(missing_ok=True)
    return 0


def _finish_child_tokens(parent: str, reason: str, _depth: int = 0) -> None:
    """Cancel every open token whose parent is `parent`, grandchildren first.
    A child still open when its parent finishes did not finish itself, so
    `cancelled` — not `done` — is the honest status."""
    tdir = home() / "tokens"
    if _depth > 16 or not tdir.is_dir():
        return
    for path in tdir.glob("*.json"):
        try:
            st = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if st.get("parent") != parent:
            continue
        _finish_child_tokens(st["uid"], f"parent '{st.get('name')}' ended "
                             "cancelled", _depth + 1)
        _post_job(_token_record(st, status="cancelled", error=reason))
        path.unlink(missing_ok=True)


def cmd_prune() -> int:
    rows = load_history()
    kept = compact_history(prune_history(rows))
    rewrite_history(kept)
    print(f"history: {len(rows)} -> {len(kept)} row(s)")
    return 0


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    verb, rest = argv[0], argv[1:]
    if verb == "daemon":
        # Take over our own log: the spawner pointed fd 1/2 at daemon.log, but
        # only the daemon can rotate it while it runs.
        if os.environ.get("PROGRESS_LOG_ROTATE", "1") != "0":
            sys.stdout = sys.stderr = RotatingLog(
                home() / "daemon.log",
                max_bytes=int(os.environ.get("PROGRESS_LOG_MAX_BYTES",
                                             LOG_MAX_BYTES)),
                own_stdio=True)
        run_daemon()
        return 0
    if verb == "run":
        return cmd_run(rest)
    if verb == "mirror":
        return cmd_mirror(rest)
    if verb == "start":
        return cmd_start(rest)
    if verb == "step":
        return cmd_step(rest)
    if verb == "ping":
        return cmd_ping(rest)
    if verb == "finish":
        return cmd_finish(rest)
    if verb == "list":
        print("\n".join(cmd_list()))
        return 0
    if verb == "watch":
        interval = float(rest[rest.index("--interval") + 1]) \
            if "--interval" in rest else 2.0
        cmd_watch(interval)
        return 0
    if verb == "forecast":
        if not rest:
            print("usage: progress forecast <name>", file=sys.stderr)
            return 2
        data = _get_json("/forecast?name=" + urllib.parse.quote(rest[0]))
        print(data["text"] if data else forecast_text(load_history(), rest[0]))
        return 0
    if verb == "prune":
        return cmd_prune()
    print(f"unknown verb: {verb}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
