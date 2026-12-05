"""The D107 closing order as a fixed point: one integrator at a time, failed walks kept.

    uv run python results/ci/closure_fixedpoint.py plan  --wave w9                      # reads only
    uv run python results/ci/closure_fixedpoint.py run   --wave w9 --session NAME --apply [--push]
    uv run python results/ci/closure_fixedpoint.py check --wave w9                      # exit 0 only at the fixed point
    uv run python results/ci/closure_fixedpoint.py stanza --wave w9                     # the text the report must carry
    uv run python results/ci/closure_fixedpoint.py lease | release --session NAME

results/ci/closure_runbook.py (D133) walks the order. The wave-8 closing run was made
with it and its verifier listed what the runbook does not hold:

  - the closure took three walks and no trace of the two failed ones is committed;
  - two integrator sessions worked in one clone, and one ran `git stash` and
    `git stash pop` in the other's worktree;
  - the pushed-head entry of the open wave (PUSHED_HEAD in closing_record.py) was typed
    by hand, once per walk;
  - the tracked integration report does not state the closing outcome.

This script wraps the runbook and changes nothing in it. It adds no check of a receipt
and relaxes none: every step of the runbook is still run by `closure_runbook.run_step`
and judged by `closure_runbook.plan`. What it adds:

**One integrator.** A call that may write (`--apply`) needs `--session NAME` and holds a
lease in the git common directory, which every worktree of a clone shares. The lease is
created exclusively; a second session, or the same name from another worktree, is
refused. `--take-over NAME` displaces a named holder and is written to the ledger. While
a call runs it also holds a kernel lock, so two processes of one session do not
interleave. A stash entry in the clone, a HEAD that is not a descendant of the head the
lease last saw, and an origin branch that holds a commit this checkout lacks are each
refused before anything runs. The lease is cooperative: it stops a second call of this
script, not a person typing git.

**Walks.** A walk is one pass of the order over one source (the digest of the tree
without the layer paths). `results/ci/walks/<wave>.jsonl` is its ledger: one canonical
JSON row per event, each naming the SHA-256 of the row before it. A source change opens
the next walk and leaves the rows of the earlier one. A command of the order that exits
non-zero is a row `step_failed` with the command, the exit code and the contents it was
run on; a receipt the failed command left in the slot is copied, byte for byte, to
`results/ci/walks/<wave>/walk-<n>/failed-<step>/` and committed there as failed
evidence. It is never committed in the slot, and nothing is reverted. A hosted run at
the pushed head that completed without success is recorded the same way, by its run
ids. From wave 16 a row also carries `completion_evidence`: what the bytes the command left
say about completion, so a stopped or otherwise incomplete local receipt run is not read as
a completed red validation run from the bare event. Rows written before the field existed are
not rewritten; scripts/closure_step_semantics.py migrates them by the same evidence rule.
The ledger carries no clock time; rows are a function of git and of the files.

**One pushed-head entry.** The entry is derived, not typed: the commit origin holds
after step 3, required to be an ancestor of HEAD with HEAD's contents outside
results/ci/. It is written into the one-line literal of closing_record.py by this
script and refused when the literal holds a wave twice, when two waves name one commit,
when the commit was entered before, or when it is itself a commit that carries an entry
for these contents. An entry that already holds is left alone: a second call makes no
second commit. The commit that carries the entry is then pushed, because the hosted jobs
are red on a head without it (D141).

**The outcome, where it can be written.** Two places cannot hold it. A file outside
results/ci/ is source: writing it after the receipts restarts the order at step 1. And
`RELEASE_CLOSURE.json` (step 5) names the hash of every file under results/ci/ but
itself, so anything written after step 5 makes that record be about another tree. Both
are held by a test. So the outcome is `results/ci/<WAVE>_CLOSING_OUTCOME.md`, rendered
from the ledger before the receipts are committed and therefore named, by hash, in the
step-5 record; and the integration report, in its source commit, carries a fixed stanza
that names that file and this script's `check`. A walk is not opened without the stanza.
The outcome file states steps 1 to 4 and every walk; step 5 is the record that names it.

**Fixed point.** `check` exits 0 when every step of the runbook holds, the entry holds
and is on origin, the ledger is a chain whose committed part is a prefix, the outcome is
the rendering of the ledger and is about HEAD's contents, the report carries the stanza
and nothing is uncommitted. At that head `run --apply` runs nothing, appends no row and
makes no commit.

**Fresh, consistent reads (wave 10).** The first real use of this script, the wave-9
closing run, exited 2 at `closing_record` with "ran and still does not hold" while a
fresh process read the step as holding. The cause: the runbook judges the record with
the module `closing_record` it imported when the process started, and this script
rewrites PUSHED_HEAD in that file during the walk. The command (a fresh process) rendered
the record with the entry; the judge (this process) rendered it without. Now every read
of the state first reloads `closing_record.py` when its bytes on disk are not the bytes
the loaded module was made from; refuses when any other file of the program differs on
disk from what this process loaded; asks origin once per read, so every step of one
state is judged against one answer; and is repeated when HEAD, the status, the registry
or the ledger moved while it was being made, and refused when they keep moving.

**The tail is pushed, or the head is not the fixed point (wave 10).** The same run ended
with `--push` given and the last two commits (the receipts and the step-5 record) on the
integrator's machine only: `entry_pushed` held at the entry commit and nothing after it
asked origin again. The last step of the order is now `tail_pushed`: origin holds HEAD
itself. With `--push` it is pushed and read back; without, the call exits 3 and says
which commits origin lacks; `check` fails until origin holds HEAD.

**A call that stops inside a walk is a row (wave 10).** A refusal after the walk was
entered, and a step that ran and still does not hold, is a row `call_stopped` with the
step, the kind and the reason, committed like a failed command is. The same stop on the
same contents is one row. A stop before a walk is entered (the lease, the guards, a
broken ledger, the report, the opening of the walk) writes nothing, as before, and a
call that is blocked (a push not allowed, a hosted run not finished) is not a refusal
and is not a row. A row written after `receipts_closed` reopens the outcome step: the
outcome is rendered again and steps 4 (commit) and 5 are redone; no receipt is run
again or rewritten. An outcome rendered from a ledger without such rows is byte for byte
what it was before this change.

**What a later commit cannot take back (wave 11).** The checks above compare the ledger
with the commit under it, and a commit can be made by hand. Four things followed, each
shown in a scratch repository: a commit that drops a `call_stopped` row and chains the
rest again left a ledger that read as whole, and the head closed with an outcome that
named no stop; a commit that deletes a failed-evidence copy left the row pointing at
nothing; a row of an event this script does not write was carried along unread; and a
receipt replaced in the slot after `receipts_closed` was a second such row of which the
outcome showed only the last. Now the `ledger` step also holds that every version of the
ledger in the history of HEAD is a prefix of the committed one (a commit that removed
the file counts), that every copy a `step_failed` row names is committed with the bytes
the row names, and that every row is one of the events below with its fields; and an
outcome rendered from a ledger with more than one `receipts_closed` row lists each
earlier set and the files whose bytes changed. A ledger with one such row renders as it
did.

**A call that does not end (wave 11).** A call that is killed, or that dies of something
that is neither a refusal nor a block, printed nothing and wrote nothing, so the next
call closed the walk as if it had not been. Before a step is acted on the call writes
what it is about to do to a file in the git common directory, and removes it when it
ends by any of its exits. A call that finds the file of a call that did not end writes
one row `call_stopped` of kind `interrupted`, with the step, the head, the contents and
the paths found uncommitted, before it does anything else. A refusal raised while the
state is read after a step of this call ran is a row at `state_read`. The file is
outside the tree: it holds for a second call of this script, not for a person who
removes it.

**What a resumed call inherits (wave 12).** The wave-11 closing run was killed inside
`local_receipt`, and four things about the call that resumes it were shown in a scratch
repository. The `interrupted` row named the paths the dead call left and not their
bytes, so a receipt it left in the slot went on to be the closing receipt, or was
overwritten by the next run of the step, and the outcome could tell neither. The file the
dead call left is in the git directory of its clone, so a resume in another clone closed
the walk with no row at all. A slot file cut short by the kill ended every later call in
a traceback. And nothing said whether the receipt of the dead call was a receipt. Now
the row carries `left_in_slot`: every receipt, record and observation of the slot that
differs from HEAD, by SHA-256 and size, with a byte copy committed under
`results/ci/walks/<wave>/walk-<n>/interrupted-<step>/`, held like failed evidence; the
outcome says for each whether the receipt set recorded below names those bytes (the file
the dead call left was kept) or not (it was replaced). `--found-journal PATH` carries the
file of a dead call from the clone it ran in: it is refused unless it names this wave, a
commit in the history of HEAD and the contents of that commit, and the walk that is
open; the row says it was carried by hand and that what was left in that clone's slot is
not known; the file is read and never written. A slot file that is not a JSON object is
a refusal that names the file and the copy, and nothing is restored by this script. None
of this judges a receipt: whether a receipt left by a dead call holds is still what the
runbook's step says about its bytes.

The file is under results/ci/ for the reason closure_runbook.py is: a receipt is about
the tracked tree without results/ci/ (D080), so it moves no content hash.
"""
from __future__ import annotations

import argparse
import ast
import contextlib
import fcntl
import hashlib
import importlib.util
import itertools
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
_spec = importlib.util.spec_from_file_location("closure_runbook", HERE / "closure_runbook.py")
rb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rb)
ro, ci, fc, CI = rb.ro, rb.ci, rb.fc, rb.CI

SCHEMA = "malha-closure-fixedpoint/1"
OK, OPEN, REFUSED, BLOCKED = rb.OK, rb.OPEN, rb.REFUSED, rb.BLOCKED
Refused, Blocked = rb.Refused, rb.Blocked
LEASE, MUTEX = "closure-fixedpoint.lease.json", "closure-fixedpoint.mutex"
REGISTRY = f"{CI}closing_record.py"
ENTRY_LINE = re.compile(r"^PUSHED_HEAD: dict\[str, str\] = (\{.*\})[ \t]*$", re.MULTILINE)
SHA = re.compile(r"[0-9a-f]{40}")
SESSION = re.compile(r"[a-z0-9][a-z0-9-]{2,39}")
ZERO = "0" * 64
FAILED_CONCLUSIONS = ("failure", "timed_out", "startup_failure")
EVIDENCE_MAX_BYTES = 2_000_000
EVIDENCE = {"local_receipt": (ci.RECEIPT, fc.RECORD)}
BEGIN, END = "<!-- closing-outcome:begin -->", "<!-- closing-outcome:end -->"
ORDER = ("guards", "ledger", "report", "walk", "index", "preflight", "cross_gzip", "offline_proof",
         "slot", "pushed",
         "pushed_head_entry", "entry_pushed", "local_receipt", "hosted_receipts", "closing_record",
         "outcome", "commit_receipts", "release_close", "tail_pushed")
OWN = ("guards", "ledger", "report", "walk", "pushed_head_entry", "entry_pushed", "outcome",
       "tail_pushed")
REFUSE_ONLY = ("guards", "ledger", "report")
BEFORE_WALK = (*REFUSE_ONLY, "walk")  # a call that stops here has not entered a walk
STOP_KINDS = ("refused", "not_holding_after_run", "interrupted")
# What a `step_failed` row observed about completion. The row is written from the files the
# command left, not from the mere fact that the command exited non-zero. Rows written before
# this field existed have neither key nor value; closure_step_semantics.py migrates them by
# the same rule instead of rewriting the ledger.
COMPLETION_EVIDENCE = ("not_a_receipt_step", "red_receipt_evidence", "receipt_evidence_not_read_red",
                       "unparseable_receipt_evidence", "no_receipt_evidence")
EVENTS = ("walk_open", "step_failed", "call_stopped", "pushed_head_entry", "receipts_closed",
          "lease_taken_over")
JOURNAL = "closure-fixedpoint.call.json"
STATE_READ = "state_read"  # a stop while the state is read after a step of this call ran
READ_ATTEMPTS = 3
SLOT_FILES = (*ci.RECEIPTS, *rb.SLOT_OTHER)  # what a command of the order writes in the slot
LEFT_MAX = 16
HEX = re.compile(r"[0-9a-f]{7,64}|[0-9]+")


class Recorded(Refused):
    """A refusal that is already a row of the ledger (`step_failed`), or was found there."""


def _file_sha256(path: str | Path) -> str | None:
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError:
        return None


# the files this process judges with, as they were when it loaded them. closing_record.py
# is not among them: this script writes it, and reloads it (fresh_registry_module)
PROGRAM = {str(Path(m.__file__).resolve()): _file_sha256(m.__file__)
           for m in (rb, ro, ci, fc)}
PROGRAM[str(Path(__file__).resolve())] = _file_sha256(__file__)
_CR = {"sha256": None}


def fresh_registry_module() -> bool:
    """Make `rb.cr` the module closing_record.py is on disk now. The runbook renders the
    closing record and reads WAVES with the module it imported at start; this script
    rewrites PUSHED_HEAD in that file during a walk. True when the module was replaced."""
    path = HERE / "closing_record.py"
    try:
        raw = path.read_bytes()
    except OSError as e:
        raise Refused(f"{REGISTRY} cannot be read ({e.__class__.__name__}); nothing was run") from None
    if sha256(raw) == _CR["sha256"]:
        return False
    mod = type(rb.cr)("closing_record")
    mod.__file__ = str(path)
    try:
        exec(compile(raw, str(path), "exec"), mod.__dict__)
    except Exception as e:  # a registry that is not a program is judged by nothing
        raise Refused(f"{REGISTRY} on disk does not load ({e.__class__.__name__}: {e}); the "
                      "module in this process is older than the file, so nothing is judged") from None
    rb.cr, _CR["sha256"] = mod, sha256(raw)
    return True


def program_problems() -> list[str]:
    return [(f"{Path(p).name} changed on disk after this process loaded it: what would be judged "
             "is not what the file says; call again, a new process reads the new file")
            for p, h in sorted(PROGRAM.items()) if _file_sha256(p) != h]


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def ledger_path(wave: str) -> str:
    return f"{CI}walks/{wave}.jsonl"


def outcome_path(wave: str) -> str:
    return f"{CI}{wave.upper()}_CLOSING_OUTCOME.md"


def report_path(wave: str) -> str:
    return f"docs/{wave.upper()}_INTEGRATION_REPORT.md"


def evidence_dir(wave: str, walk: int, step: str) -> str:
    return f"{CI}walks/{wave}/walk-{walk}/failed-{step}/"


def left_dir(wave: str, walk: int, step: str) -> str:
    return f"{CI}walks/{wave}/walk-{walk}/interrupted-{step}/"


# ---------------------------------------------------------------- the lease

def common_dir(repo: Path) -> Path:
    return (repo / ro.git("rev-parse", "--git-common-dir", repo=repo)).resolve()


def read_lease(repo: Path) -> dict | None:
    p = common_dir(repo) / LEASE
    try:
        return json.loads(p.read_text())
    except (FileNotFoundError, ValueError):
        return None if not p.exists() else {"session": "?", "wave": "?", "worktree": "?", "head": None}


@contextlib.contextmanager
def call_mutex(repo: Path):
    """Held for the length of one writing call; the kernel drops it when the process ends."""
    fd = os.open(common_dir(repo) / MUTEX, os.O_CREAT | os.O_RDWR, 0o644)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise Refused("another call of this script is running in this clone now; "
                          "nothing was run") from None
        yield
    finally:
        os.close(fd)


def _write_exclusive(path: Path, data: dict) -> bool:
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
    except FileExistsError:
        return False
    with os.fdopen(fd, "w") as fh:
        fh.write(json.dumps(data, sort_keys=True) + "\n")
    return True


def hold(repo: Path, wave: str, session: str | None, take_over: str | None = None) -> dict:
    """Acquire the lease or confirm it is this session's. Returns {"how", "from"}."""
    if not session or not SESSION.fullmatch(session):
        raise Refused("a writing call needs --session NAME (lower-case letters, digits and "
                      "hyphens, 3 to 40): the name is what serializes two integrators")
    path, head = common_dir(repo) / LEASE, ro.git("rev-parse", "HEAD", repo=repo)
    mine = {"session": session, "wave": wave, "worktree": str(repo.resolve()), "head": head}
    if _write_exclusive(path, mine):
        return {"how": "acquired", "from": None}
    cur = read_lease(repo) or {}
    same = all(cur.get(k) == mine[k] for k in ("session", "wave", "worktree"))
    if same:
        if cur.get("head") and not (ro.has_commit(cur["head"], repo)
                                    and ro.is_ancestor(cur["head"], "HEAD", repo)):
            raise Refused(f"HEAD {head[:12]} does not descend from {str(cur['head'])[:12]}, the "
                          "head this session's lease last saw: the branch was rewound or switched "
                          "under it; read the history, then `release` and start again")
        return {"how": "held", "from": None}
    who = (f"session `{cur.get('session')}` for wave {cur.get('wave')} in worktree "
           f"{cur.get('worktree')}")
    if take_over is None or take_over != cur.get("session"):
        raise Refused(f"the closing lease of this clone is held by {who}; one integrator walks "
                      f"the order at a time. If that session is gone, pass --take-over "
                      f"{cur.get('session')}; the take-over is written to the ledger")
    aside = path.with_name(LEASE + ".taken")
    try:
        os.replace(path, aside)
    except FileNotFoundError:
        raise Refused("the lease changed hands while it was being taken over; call again") from None
    if not _write_exclusive(path, mine):
        raise Refused("the lease changed hands while it was being taken over; call again")
    aside.unlink(missing_ok=True)
    return {"how": "taken", "from": cur.get("session")}


def touch_lease(repo: Path, session: str) -> None:
    path, cur = common_dir(repo) / LEASE, read_lease(repo)
    if cur and cur.get("session") == session:
        cur["head"] = ro.git("rev-parse", "HEAD", repo=repo)
        path.write_text(json.dumps(cur, sort_keys=True) + "\n")


def release(repo: Path, session: str) -> bool:
    cur = read_lease(repo)
    if cur and cur.get("session") == session:
        (common_dir(repo) / LEASE).unlink(missing_ok=True)
        return True
    return False


# ---------------------------------------------------------------- the ledger

def canonical(row: dict) -> str:
    return json.dumps(row, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def receipt_read_red(obj: dict) -> bool:
    """Positive evidence that a validation receipt is red. Missing or green fields are not it."""
    return bool(obj.get("all_steps_passed") is False or obj.get("failing_tests")
                or obj.get("steps_not_passed"))


def completion_evidence(step: str, left: dict[str, bytes]) -> str:
    """The completion evidence of a failed command, from the bytes it left in the slot.

    `left` maps slot paths to the bytes that differed from HEAD. In particular,
    `no_receipt_evidence` does not say that no receipt existed; it says that the failed
    command left no local-receipt evidence for the ledger to copy. That is enough to stop a
    reader from treating the row as a completed red run, and not enough to claim why the
    command stopped.
    """
    if step != "local_receipt":
        return "not_a_receipt_step"
    raw = left.get(ci.RECEIPT)
    if raw is None:
        return "no_receipt_evidence"
    try:
        obj = json.loads(raw)
    except ValueError:
        return "unparseable_receipt_evidence"
    if not isinstance(obj, dict):
        return "unparseable_receipt_evidence"
    return "red_receipt_evidence" if receipt_read_red(obj) else "receipt_evidence_not_read_red"


COMPLETION_TEXT = {
    "not_a_receipt_step": "not a local-receipt step; receipt-completion evidence does not apply",
    "red_receipt_evidence": ("a local receipt read as red was left in the slot: positive evidence "
                             "of a completed red validation run"),
    "receipt_evidence_not_read_red": ("a local receipt was left in the slot and is not read as red: "
                                      "no positive evidence of a completed red validation run"),
    "unparseable_receipt_evidence": ("what was left as the local receipt is not parseable as a receipt: "
                                     "no positive evidence of a completed red validation run"),
    "no_receipt_evidence": ("no local receipt differing from HEAD was left in the slot: no positive "
                            "evidence of a completed red validation run"),
}


def read_ledger(repo: Path, wave: str) -> tuple[list[dict], list[str]]:
    """The rows and why the file is not a ledger. Reads the working tree."""
    p = repo / ledger_path(wave)
    if not p.is_file():
        return [], []
    raw = p.read_bytes()
    bad, rows, prev = [], [], ZERO
    head = rb.committed(repo, ledger_path(wave))
    if head is not None and not raw.startswith(head):
        bad.append(f"{ledger_path(wave)}: the committed rows are not a prefix of the file: "
                   "a ledger is appended to and never rewritten")
    if raw and not raw.endswith(b"\n"):
        bad.append(f"{ledger_path(wave)}: the last row is not ended")
    walk, digest, entries = 0, None, set()
    for n, line in enumerate(raw.decode("utf-8", "replace").splitlines(), 1):
        try:
            row = json.loads(line)
        except ValueError:
            bad.append(f"{ledger_path(wave)}: row {n} is not JSON")
            break
        if not isinstance(row, dict) or canonical(row) != line:
            bad.append(f"{ledger_path(wave)}: row {n} is not in canonical form")
            break
        if row.get("seq") != n or row.get("prev") != prev or row.get("wave") != wave \
                or row.get("schema") != SCHEMA:
            bad.append(f"{ledger_path(wave)}: row {n} breaks the chain (seq, prev, wave or schema)")
            break
        prev = sha256(line.encode())
        ev = row.get("event")
        if ev not in EVENTS:
            bad.append(f"{ledger_path(wave)}: row {n} is `{ev}`, which is no event of a ledger: a row "
                       "that nothing reads is not a record")
        if ev == "step_failed" and not _failed_row_ok(row):
            bad.append(f"{ledger_path(wave)}: row {n} (`step_failed`) does not say what failed, on "
                       "what, and what it left")
        if ev == "receipts_closed" and not (
                isinstance(row.get("files"), dict) and isinstance(row.get("content_tree_sha256"), str)):
            bad.append(f"{ledger_path(wave)}: row {n} (`receipts_closed`) does not name the files and "
                       "the contents")
        if ev == "walk_open":
            if row.get("walk") != walk + 1:
                bad.append(f"{ledger_path(wave)}: row {n} opens walk {row.get('walk')} after walk {walk}")
            if row.get("source_digest") == digest:
                bad.append(f"{ledger_path(wave)}: row {n} opens a second walk over the source of walk {walk}")
            walk, digest = walk + 1, row.get("source_digest")
        elif ev == "lease_taken_over":
            pass
        elif row.get("walk") != walk or walk == 0:
            bad.append(f"{ledger_path(wave)}: row {n} (`{ev}`) is not in the walk that is open")
        if ev == "call_stopped" and not (
                row.get("kind") in STOP_KINDS and isinstance(row.get("step"), str)
                and isinstance(row.get("reason"), list) and all(isinstance(x, str) for x in row["reason"])
                and isinstance(row.get("head"), str) and isinstance(row.get("content_tree_sha256"), str)):
            bad.append(f"{ledger_path(wave)}: row {n} (`call_stopped`) does not say what stopped, how and why")
        if ev == "call_stopped" and not _left_ok(row):
            bad.append(f"{ledger_path(wave)}: row {n} (`call_stopped`) does not say what the call left "
                       "in the slot in the form a row has")
        if ev == "pushed_head_entry":
            if row.get("entry") in entries:
                bad.append(f"{ledger_path(wave)}: row {n} enters {str(row.get('entry'))[:12]} a second time")
            entries.add(row.get("entry"))
        rows.append(row)
    return rows, bad


def _failed_row_ok(row: dict) -> bool:
    ev = row.get("evidence")
    completion_ok = ("completion_evidence" not in row
                     or row.get("completion_evidence") in COMPLETION_EVIDENCE)
    return (isinstance(row.get("step"), str) and isinstance(row.get("command"), list)
            and all(isinstance(x, str) for x in row["command"]) and isinstance(row.get("exit_code"), int)
            and isinstance(row.get("head"), str) and isinstance(row.get("content_tree_sha256"), str)
            and isinstance(row.get("hosted_runs"), list) and isinstance(ev, list) and completion_ok
            and all(isinstance(e, dict) and isinstance(e.get("path"), str)
                    and isinstance(e.get("sha256"), str) and isinstance(e.get("bytes"), int)
                    and (e.get("copy") is None or isinstance(e["copy"], str)) for e in ev))


def _left_ok(row: dict) -> bool:
    """`left_in_slot` and `carried` are of rows written from wave 12 on; an older row has neither."""
    left = row.get("left_in_slot")
    if "carried" in row and not (row["carried"] is True and row.get("kind") == "interrupted"
                                 and left is None):
        return False
    if left is None:
        return True
    return (row.get("kind") == "interrupted" and isinstance(left, list)
            and all(isinstance(e, dict) and isinstance(e.get("path"), str)
                    and isinstance(e.get("sha256"), str) and isinstance(e.get("bytes"), int)
                    and (e.get("copy") is None or isinstance(e["copy"], str)) for e in left))


def history_problems(repo: Path, wave: str) -> list[str]:
    """Every version of the ledger in the history of HEAD is a prefix of the committed one.
    `read_ledger` holds the file to the commit under it; a commit made by hand that drops a
    row and chains the rest again is a whole ledger there. It is not a prefix here."""
    rel = ledger_path(wave)
    log = subprocess.run(["git", "log", "--full-history", "--format=%H", "--", rel], cwd=repo,
                         capture_output=True, text=True, check=False)
    if log.returncode != 0:
        return [f"{rel}: its history could not be read, so it is not shown to be appended to only"]
    now, bad = rb.committed(repo, rel), []
    for c in log.stdout.split():
        tree = subprocess.run(["git", "ls-tree", c, "--", rel], cwd=repo, capture_output=True,
                              text=True, check=False)
        if tree.returncode == 0 and not tree.stdout.strip():
            bad.append(f"{rel}: commit {c[:12]} removed the ledger: rows are not withdrawn by "
                       "deleting the file")
            continue
        blob = subprocess.run(["git", "show", f"{c}:{rel}"], cwd=repo, capture_output=True, check=False)
        if tree.returncode != 0 or blob.returncode != 0:
            bad.append(f"{rel}: its version at commit {c[:12]} could not be read (a partial "
                       "clone?), so the ledger is not shown to be appended to only")
        elif now is None or not now.startswith(blob.stdout):
            bad.append(f"{rel}: its version at commit {c[:12]} is not a prefix of the committed "
                       "ledger: a row was dropped or rewritten by a commit, and the chain was made "
                       "again over what was left")
    return bad[:4]


def evidence_problems(repo: Path, wave: str, rows: list[dict]) -> list[str]:
    """Every copy a `step_failed` row names is committed, where the script puts it, with the
    bytes the row names. Failed evidence is not withdrawn by a later commit."""
    bad = []
    for r in rows:
        if r.get("event") == "call_stopped" and r.get("left_in_slot"):
            # what a call that did not end left in the slot (wave 12): held the same way
            for e in r["left_in_slot"]:
                copy = e.get("copy")
                if copy is None:
                    continue
                if not copy.startswith(left_dir(wave, r["walk"], r["step"])) or ".." in copy:
                    bad.append(f"row {r['seq']} names what an interrupted call left at {copy}, which "
                               "is not where the script puts it for that walk and step")
                    continue
                blob = rb.committed(repo, copy)
                if blob is None or sha256(blob) != e["sha256"]:
                    bad.append(f"row {r['seq']} names what an interrupted call left, {copy} (SHA-256 "
                               f"{e['sha256'][:16]}), " + ("which is not committed" if blob is None else
                                                          "and the committed file has other bytes")
                               + ": what a dead call left stays as it was found")
        if r.get("event") != "step_failed":
            continue
        for e in r.get("evidence", []):
            copy = e.get("copy")
            if copy is None:
                continue
            if not copy.startswith(evidence_dir(wave, r["walk"], r["step"])) or ".." in copy:
                bad.append(f"row {r['seq']} names failed evidence at {copy}, which is not where "
                           "the script puts the evidence of that walk and step")
                continue
            blob = rb.committed(repo, copy)
            if blob is None or sha256(blob) != e["sha256"]:
                bad.append(f"row {r['seq']} names failed evidence {copy} (SHA-256 {e['sha256'][:16]}), "
                           + ("which is not committed" if blob is None else "and the committed file "
                              "has other bytes") + ": failed evidence stays as the failed command left it")
    return bad[:4]


def append(repo: Path, wave: str, session: str, event: str, walk: int, **fields) -> dict:
    rows, bad = read_ledger(repo, wave)
    if bad:
        raise Refused("\n".join(bad))
    p = repo / ledger_path(wave)
    prev = sha256(canonical(rows[-1]).encode()) if rows else ZERO
    row = {"schema": SCHEMA, "seq": len(rows) + 1, "prev": prev, "wave": wave, "event": event,
           "walk": walk, "session": session, **fields}
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a") as fh:
        fh.write(canonical(row) + "\n")
    return row


def current_walk(rows: list[dict]) -> dict | None:
    return next((r for r in reversed(rows) if r["event"] == "walk_open"), None)


def walk_rows(rows: list[dict], walk: int) -> list[dict]:
    return [r for r in rows if r.get("walk") == walk and r["event"] != "lease_taken_over"]


def walk_state(rows: list[dict], walk: int) -> str:
    last = [r for r in walk_rows(rows, walk) if r["event"] != "call_stopped"][-1]["event"]
    return {"step_failed": "failed", "receipts_closed": "receipts closed"}.get(last, "open")


def commit_paths(repo: Path, paths: list[str], what: str, wave: str) -> None:
    ro.git("add", "--", *paths, repo=repo)
    ro.git("commit", "-q", "-m",
           f"results/ci: closing order of wave {wave} as a fixed point, {what}: changes "
           f"{CI} only (results/ci/closure_fixedpoint.py)", "--", *paths, repo=repo)


# ---------------------------------------------------------------- the pushed-head entry

def read_registry(text: str) -> tuple[dict[str, str] | None, list[str]]:
    """The PUSHED_HEAD literal and why it cannot be edited by a program."""
    found = ENTRY_LINE.findall(text)
    if len(found) != 1:
        return None, [(f"{REGISTRY}: PUSHED_HEAD is not exactly one one-line literal "
                      f"({len(found)} found); edit it by hand")]
    try:
        node = ast.parse(found[0], mode="eval").body
        keys = [ast.literal_eval(k) for k in node.keys]
        vals = [ast.literal_eval(v) for v in node.values]
    except (SyntaxError, ValueError, AttributeError, TypeError):
        return None, [f"{REGISTRY}: PUSHED_HEAD is not a literal of strings"]
    bad = [f"{REGISTRY}: PUSHED_HEAD holds wave {k} {keys.count(k)} times" for k in sorted(set(keys))
           if keys.count(k) > 1]
    bad += [f"{REGISTRY}: PUSHED_HEAD[{k!r}] is not a full commit id" for k, v in zip(keys, vals)
            if not (isinstance(v, str) and SHA.fullmatch(v))]
    bad += [f"{REGISTRY}: waves {', '.join(k for k, x in zip(keys, vals) if x == v)} name one "
            f"commit, {str(v)[:12]}" for v in sorted(set(map(str, vals))) if vals.count(v) > 1]
    return (None, bad) if bad else (dict(zip(keys, vals)), [])


def write_registry(text: str, entries: dict[str, str]) -> str:
    lit = "{" + ", ".join(f'"{k}": "{entries[k]}"' for k in sorted(entries)) + "}"
    return ENTRY_LINE.sub(lambda m: m.group(0).replace(m.group(1), lit), text, count=1)


def registry_at(repo: Path, ref: str) -> dict[str, str]:
    p = subprocess.run(["git", "show", f"{ref}:{REGISTRY}"], cwd=repo, capture_output=True, check=False)
    return (read_registry(p.stdout.decode("utf-8", "replace"))[0] or {}) if p.returncode == 0 else {}


def entry_problems(repo: Path, wave: str, rows: list[dict]) -> tuple[list[str], bool]:
    """(problems, fatal). Fatal problems are refused; the others are what the step repairs."""
    p = repo / REGISTRY
    if not p.is_file():
        return [f"{REGISTRY} is absent"], True
    entries, bad = read_registry(p.read_text())
    if bad:
        return bad, True
    sha = entries.get(wave)
    if sha is None:
        return [f"PUSHED_HEAD has no entry for wave {wave}"], False
    if not ro.has_commit(sha, repo) or not ro.is_ancestor(sha, "HEAD", repo):
        return [f"PUSHED_HEAD[{wave!r}] is {sha[:12]}, which is not in the history of HEAD"], False
    if ro.content_digest(sha, repo) != ro.content_digest("HEAD", repo):
        return [(f"PUSHED_HEAD[{wave!r}] is {sha[:12]}, whose contents outside {CI} are not HEAD's: "
                "the entry of an earlier walk")], False
    last = next((r for r in reversed(rows) if r["event"] == "pushed_head_entry"), None)
    if last is None or last["entry"] != sha:
        return [f"PUSHED_HEAD[{wave!r}] is {sha[:12]} and the ledger does not say so"], False
    return [], False


def entry_pushed_problems(repo: Path, wave: str, branch: str, remote_head) -> list[str]:
    here = (read_registry((repo / REGISTRY).read_text())[0] or {}).get(wave)
    sha = remote_head(repo, branch)
    if sha is None or not ro.has_commit(sha, repo):
        return [f"`{branch}` on origin could not be read as a commit of this clone"]
    if registry_at(repo, sha).get(wave) != here:
        return [(f"origin has `{branch}` at {sha[:12]}, which does not carry the pushed-head entry: "
                "the hosted jobs are red on a head without it (D141)")]
    return []


# ---------------------------------------------------------------- report and outcome

def stanza(wave: str) -> str:
    n = wave.lstrip("w")
    return "\n".join([
        BEGIN,
        "## Closing outcome",
        "",
        (f"This report is source: it is committed at step 0 of the D107 order, and a later edit "
        f"of it restarts the order. The outcome of the wave-{n} closing run is therefore not "
        f"typed here. It is written by `results/ci/closure_fixedpoint.py` to "
        f"`{outcome_path(wave)}`, from the ledger `{ledger_path(wave)}`: every walk of the "
        f"order, the walks that failed with their evidence, the pushed-head entry, and the "
        f"contents the receipts are about. `results/ci/RELEASE_CLOSURE.json` names that file "
        f"by hash. Whether the head you read is the fixed point is what "
        f"`make closure-fixedpoint-check CLOSURE_WAVE={wave}` prints; if that file is absent "
        f"or the check fails, the outcome is not recorded and this report claims none."),
        END])


def report_problems(repo: Path, wave: str) -> list[str]:
    blob = rb.committed(repo, report_path(wave))
    if blob is None:
        return [(f"{report_path(wave)} is not committed: the integration report belongs to the "
                "source commit (step 0)")]
    if stanza(wave) not in blob.decode("utf-8", "replace"):
        return [(f"{report_path(wave)} does not carry the closing-outcome stanza "
                f"(`closure_fixedpoint.py stanza --wave {wave}` prints it): add it in a source "
                "commit before the order starts; adding it later restarts the order")]
    return []


def receipt_hashes(repo: Path, wave: str) -> dict[str, str | None]:
    out = {}
    for rel in (*ci.RECEIPTS, rb.record_path(wave)):
        p = repo / rel
        out[rel] = sha256(p.read_bytes()) if p.is_file() else None
    return out


def render_outcome(wave: str, rows: list[dict]) -> str:
    """A function of the ledger rows and nothing else."""
    n = wave.lstrip("w")
    opens = [r for r in rows if r["event"] == "walk_open"]
    fails = [r for r in rows if r["event"] == "step_failed"]
    entries = [r for r in rows if r["event"] == "pushed_head_entry"]
    takes = [r for r in rows if r["event"] == "lease_taken_over"]
    closed = next((r for r in reversed(rows) if r["event"] == "receipts_closed"), None)
    stops = [r for r in rows if r["event"] == "call_stopped"]
    failed_walks = sorted({r["walk"] for r in fails})
    lines = [
        f"# Wave-{n} closing outcome", "",
        (f"Generated by `results/ci/closure_fixedpoint.py` from `{ledger_path(wave)}` "
        f"({len(rows)} rows). Nothing here is typed; `closure_fixedpoint.py check --wave {wave}` "
        "fails if this file is not the rendering of the ledger. The ledger carries no clock "
        "time: the order of the rows is the order of events."), "",
        ("This file is written before the receipts are committed (step 4 of D107), so it does "
        "not state step 5. Step 5 is `results/ci/RELEASE_CLOSURE.json`, which names this file "
        "by hash; `make release-closure-check` says whether that record is about the head "
        "you read."), "",
        "## Walks", "",
        f"Walks of the order: {len(opens)}. Walks with a failed step: {len(failed_walks)}"
        + (f" ({', '.join(str(w) for w in failed_walks)})." if failed_walks else ".")
        # a ledger without such rows renders to the bytes it rendered to before they existed
        + (f" Calls that stopped inside a walk with no failed command: {len(stops)}." if stops else ""),
        "",
        "| walk | source digest | head when opened | session | state |",
        "|---|---|---|---|---|"]
    for r in opens:
        state = walk_state(rows, r["walk"])
        if r is not opens[-1]:
            state += f"; superseded by walk {r['walk'] + 1} (the source changed)"
        lines.append(f"| {r['walk']} | `{r['source_digest'][:16]}` | `{r['head'][:12]}` | "
                     f"`{r['session']}` | {state} |")
    lines += ["", "## Failed steps", ""]
    if not fails:
        lines.append("None recorded.")
    for r in fails:
        lines.append(f"- walk {r['walk']}, step `{r['step']}`: `{' '.join(r['command'])}` exited "
                     f"{r['exit_code']} at `{r['head'][:12]}` (contents `{r['content_tree_sha256'][:16]}`).")
        if r.get("completion_evidence"):
            lines.append(f"  - completion evidence `{r['completion_evidence']}`: "
                         f"{COMPLETION_TEXT[r['completion_evidence']]}.")
        for e in r.get("evidence", []):
            where = f"`{e['copy']}`" if e.get("copy") else "not copied (too large)"
            lines.append(f"  - failed evidence: what the command left in `{e['path']}`, {where}, "
                         f"SHA-256 `{e['sha256']}`, {e['bytes']} bytes. Not a receipt of any head.")
        for h in r.get("hosted_runs", []):
            lines.append(f"  - hosted run {h['id']} at `{str(h['head_sha'])[:12]}`: {h['conclusion']}.")
    if stops:
        lines += ["", "## Stopped calls", "",
                  ("A call of the script that entered a walk and stopped with no command of the "
                   "order exiting non-zero: a refusal, or a step that ran and still did not hold. "
                   "The same stop on the same contents is one row. A blocked call (a push not "
                   "allowed, a hosted run not finished) and a stop before a walk is entered are "
                   "not rows."), ""]
        if any(r["kind"] == "interrupted" for r in stops):
            lines += [("A call that did not end (it was killed, or died of something that is "
                       "neither a refusal nor a block) wrote no row itself: the row is written by "
                       "the next call, from what the first left in the git common directory before "
                       "it acted on the step. The step named is the one it was about to act on."), ""]
        for r in stops:
            what = {"refused": "refused", "not_holding_after_run": "ran and still did not hold",
                    "interrupted": "the call did not end; found by a later call"}[r["kind"]]
            lines.append(f"- walk {r['walk']}, step `{r['step']}`: {what} at `{r['head'][:12]}` "
                         f"(contents `{r['content_tree_sha256'][:16]}`).")
            lines += [f"  - {x}" for x in r["reason"]]
            lines += render_left(r, rows, closed)
    lines += ["", "## Pushed-head entry", ""]
    if not entries:
        lines.append("None recorded.")
    for r in entries:
        was = f"; it replaced `{r['replaced'][:12]}`" if r.get("replaced") else ""
        how = "found in the script and adopted" if r.get("adopted") else "written by the script"
        lines.append(f"- walk {r['walk']}: `{r['entry']}`, {how}{was}.")
    if takes:
        lines += ["", "## Lease", ""]
        lines += [f"- session `{r['session']}` took the lease over from `{r['from_session']}`."
                  for r in takes]
    lines += ["", "## Steps 1 to 4", ""]
    if closed is None or closed is not rows[-1]:
        lines.append("Not recorded as holding: the last row of the ledger is not `receipts_closed`.")
    else:
        lines.append(f"Recorded as holding in walk {closed['walk']}, for the contents "
                     f"`{closed['content_tree_sha256']}` (the tree without `{CI}`), with these files:")
        lines += [""] + [f"- `{k}`: SHA-256 `{v}`" for k, v in sorted(closed["files"].items())]
    lines += render_receipt_sets(rows)
    return "\n".join(lines) + "\n"


def render_left(r: dict, rows: list[dict], closed: dict | None) -> list[str]:
    """What an interrupted call left in the slot, and whether the receipt set recorded as
    holding names those bytes. A row without the field (every row before wave 12) adds
    nothing, so its ledger renders to the bytes it rendered to before."""
    if r.get("carried"):
        return [("  - the file of this call was carried from another clone by hand "
                 "(`--found-journal`): what the call left in the slot of the clone it ran in "
                 "is not known to the ledger, and no file of it is kept here.")]
    left = r.get("left_in_slot")
    if left is None:
        return []
    if not left:
        return ["  - it left no receipt, record or observation of the slot changed."]
    lines = []
    for e in left:
        where = f"copied to `{e['copy']}`" if e.get("copy") else "not copied (too large)"
        if closed is None or closed is not rows[-1] or closed["seq"] < r["seq"]:
            then = "No receipt set is recorded as holding after it."
        elif e["path"] not in closed["files"]:
            then = "Not a file the receipt set below names by hash."
        elif closed["files"][e["path"]] == e["sha256"]:
            then = ("The receipt set below names these bytes: the file the dead call left was "
                    "kept, and holds by what the step says about it, not by this row.")
        else:
            then = ("The receipt set below names other bytes: the file was replaced after the "
                    "call, and these bytes are a receipt of no head.")
        lines.append(f"  - left in the slot: `{e['path']}`, SHA-256 `{e['sha256']}`, {e['bytes']} "
                     f"bytes, {where}. {then}")
    return lines


def render_receipt_sets(rows: list[dict]) -> list[str]:
    """The `receipts_closed` rows before the last. A ledger with one such row adds nothing,
    so it renders to the bytes it rendered to before this existed."""
    sets = [r for r in rows if r["event"] == "receipts_closed"]
    if len(sets) < 2:
        return []
    lines = ["", "## Earlier receipt sets", "",
             (f"The ledger holds {len(sets)} `receipts_closed` rows. Only the last can be the "
              "one above; each earlier one was recorded as holding and then superseded, because "
              "a row was written after it, the contents moved or a file of the slot was "
              "replaced. A file whose bytes are not those of the next set is named with the "
              "bytes it had."), ""]
    for a, b in itertools.pairwise(sets):
        moved = sorted(k for k in set(a["files"]) | set(b["files"]) if a["files"].get(k) != b["files"].get(k))
        same = "the same contents" if a["content_tree_sha256"] == b["content_tree_sha256"] \
            else f"other contents (`{a['content_tree_sha256'][:16]}`)"
        lines.append(f"- row {a['seq']}, walk {a['walk']}: superseded by row {b['seq']}; {same}; "
                     + ("the same files." if not moved else f"{len(moved)} file"
                        f"{'' if len(moved) == 1 else 's'} replaced:"))
        lines += [f"  - `{k}`: was SHA-256 `{a['files'].get(k)}`" for k in moved]
    return lines


def outcome_problems(repo: Path, wave: str, rows: list[dict]) -> list[str]:
    last = rows[-1] if rows else None
    bad = []
    if last is None or last["event"] != "receipts_closed":
        bad.append("the last row of the ledger is not `receipts_closed`")
    elif last["content_tree_sha256"] != ro.content_digest("HEAD", repo):
        bad.append("the `receipts_closed` row is about other contents than HEAD's")
    elif last["files"] != receipt_hashes(repo, wave):
        bad.append("the `receipts_closed` row names other receipt files than the slot holds")
    p = repo / outcome_path(wave)
    if not bad and (not p.is_file() or p.read_text() != render_outcome(wave, rows)):
        bad.append(f"{outcome_path(wave)} is not the rendering of the ledger")
    return bad


# ---------------------------------------------------------------- the state

def guard_problems(repo: Path, branch: str, remote_head) -> list[str]:
    bad = program_problems()
    stash = ro.git("stash", "list", repo=repo, check=False)
    if stash:
        bad.append(f"the clone holds {len(stash.splitlines())} stash entr"
                   f"{'y' if len(stash.splitlines()) == 1 else 'ies'}: a stash is shared by every "
                   "worktree of a clone, and a pop puts another session's edits into this tree; "
                   "apply or drop them by hand first")
    sha = remote_head(repo, branch)
    if sha is not None and not ro.has_commit(sha, repo):
        bad.append(f"origin has `{branch}` at {sha[:12]}, which this clone does not have: another "
                   "integrator pushed; fetch and read it before anything is run")
    elif sha is not None and not ro.is_ancestor(sha, "HEAD", repo):
        bad.append(f"origin has `{branch}` at {sha[:12]}, which is not in the history of HEAD: "
                   "the two have diverged, and this script never forces a push")
    return bad


def tail_problems(repo: Path, branch: str, remote_head) -> list[str]:
    """Origin holds HEAD itself. `pushed` asks for HEAD's contents and `entry_pushed` for
    the entry; neither says where the commits made after them are."""
    sha, head = remote_head(repo, branch), ro.git("rev-parse", "HEAD", repo=repo)
    if sha == head:
        return []
    if sha is None or not ro.has_commit(sha, repo):
        return [f"`{branch}` on origin could not be read as a commit of this clone, so it is not "
                f"known to hold HEAD {head[:12]}"]
    if not ro.is_ancestor(sha, "HEAD", repo):
        return [f"origin has `{branch}` at {sha[:12]}, which is not in the history of HEAD"]
    ahead = ro.git("rev-list", "--reverse", f"{sha}..HEAD", repo=repo).split()
    paths = ro.git("diff", "--name-only", sha, "HEAD", repo=repo).splitlines()
    outside = [x for x in paths if not x.startswith(CI)]
    return [(f"origin has `{branch}` at {sha[:12]}; HEAD {head[:12]} is {len(ahead)} commit"
             f"{'' if len(ahead) == 1 else 's'} ahead of it ({', '.join(c[:12] for c in ahead[:6])}"
             f"{', ...' if len(ahead) > 6 else ''}), "
             + (f"which change {CI} only" if not outside else
                f"which change {len(outside)} path{'' if len(outside) == 1 else 's'} outside {CI}")
             + ": these commits are on this machine only")]


def slot_unreadable(repo: Path, wave: str) -> list[str]:
    """A slot file in the working tree that is not a JSON object. The runbook reads each
    with json.loads, so one that a killed command cut short ended every call in a
    traceback: nothing was judged and nothing was said. Nothing is restored here."""
    bad = []
    rows = None
    for rel in SLOT_FILES:
        p = repo / rel
        if not p.is_file():
            continue
        raw = p.read_bytes()
        try:
            ok = isinstance(json.loads(raw), dict)
        except ValueError:
            ok = False
        if ok:
            continue
        if rows is None:
            rows = read_ledger(repo, wave)[0]
        h = sha256(raw)
        kept = next((e["copy"] for r in rows if r.get("event") == "call_stopped"
                     for e in (r.get("left_in_slot") or [])
                     if e["path"] == rel and e["sha256"] == h and e.get("copy")), None)
        bad.append(f"{rel} in the working tree is not a JSON object ({len(raw)} bytes, SHA-256 "
                   f"{h[:16]}): a command that wrote it did not end. Nothing is judged on it "
                   "and this script restores nothing; "
                   + (f"its bytes are kept as `{kept}`; " if kept else
                      "a call with --apply records what an interrupted call left; ")
                   + f"restore the file (`git checkout -- {rel}`, or remove it when it is not "
                   "committed) and call again: the step is then run again")
    return bad


def _mark(repo: Path, wave: str) -> tuple:
    """What a read of the state must not see move under it."""
    status = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"], cwd=repo,
                            capture_output=True, check=True).stdout
    return (ro.git("rev-parse", "HEAD", repo=repo), sha256(status),
            _file_sha256(repo / REGISTRY), _file_sha256(repo / ledger_path(wave)))


def state(repo: Path = ROOT, wave: str = "w8", branch: str | None = None, checks: dict | None = None,
          remote_head=rb.default_remote_head) -> dict:
    """Every step, whether it holds, and the first that does not. Reads only.

    One state is one read: the registry module is the file on disk, origin is asked once
    and every step is judged against that answer, and the read is made again when HEAD,
    the status, the registry or the ledger moved while it was made. Raises Refused when
    they moved under every attempt."""
    unreadable = slot_unreadable(repo, wave)
    if unreadable:
        raise Refused("\n".join(unreadable))
    for _ in range(READ_ATTEMPTS):
        fresh_registry_module()
        before = _mark(repo, wave)
        seen: dict[str, str | None] = {}

        def once(r, b, _seen=seen):
            if b not in _seen:
                _seen[b] = remote_head(r, b)
            return _seen[b]
        s = _state(repo, wave, branch, checks, once)
        if _mark(repo, wave) == before:
            return s
    raise Refused(f"HEAD, the status, {REGISTRY} or the ledger changed during each of "
                  f"{READ_ATTEMPTS} reads of the state: something else is writing in this clone; "
                  "nothing was run on a state that was not one state")


def _state(repo: Path, wave: str, branch: str | None, checks: dict | None, remote_head) -> dict:
    branch = branch or rb.branch_of(wave)
    p = rb.plan(repo, wave, branch, checks, remote_head)
    of = {s["id"]: s for s in p["steps"]}
    rows, ledger_bad = read_ledger(repo, wave)
    cur = current_walk(rows)
    source = ro.source_digest("HEAD", repo)
    walk_bad = [] if cur and cur["source_digest"] == source else [
        "no walk is open over this source" if cur is None else
        f"walk {cur['walk']} is over another source: the source changed, and the next walk opens"]
    entry_bad, fatal = entry_problems(repo, wave, rows)
    if not ledger_bad:
        ledger_bad = history_problems(repo, wave) + evidence_problems(repo, wave, rows)
    own = {"guards": guard_problems(repo, branch, remote_head), "ledger": ledger_bad,
           "report": report_problems(repo, wave), "walk": walk_bad, "pushed_head_entry": entry_bad,
           "entry_pushed": ([] if entry_bad else entry_pushed_problems(repo, wave, branch, remote_head)),
           "outcome": outcome_problems(repo, wave, rows),
           "tail_pushed": tail_problems(repo, branch, remote_head)}
    steps, first = [], None
    for sid in ORDER:
        bad = own[sid] if sid in OWN else ([] if of[sid]["done"] else of[sid]["problems"])
        if first is not None and not bad and sid in ("pushed_head_entry", "entry_pushed", "outcome"):
            bad = [f"after `{first}`"]  # what they read is written by the steps before them
        if first is not None and sid == "tail_pushed":
            bad = [f"after `{first}`"]      # the tail is what is left when every other step holds
        st = {"id": sid, "own": sid in OWN, "problems": bad, "done": not bad}
        steps.append(st)
        if bad and first is None:
            first = sid
    return {"schema": SCHEMA, "wave": wave, "branch": branch, "head": p["head"],
            "content_tree_sha256": p["content_tree_sha256"], "source_digest": source,
            "walk": cur["walk"] if cur else 0, "ledger_rows": len(rows), "entry_fatal": fatal,
            "uncommitted_paths": p["uncommitted_paths"], "steps": steps, "next": first,
            "lease": read_lease(repo), "runbook": p}


def fixed_point_problems(s: dict) -> list[str]:
    bad = [f"`{st['id']}`: {x}" for st in s["steps"] for x in st["problems"][:3]
           if not x.startswith("after `")]
    return bad + [f"uncommitted: {x}" for x in s["uncommitted_paths"][:8]]


def branch_refusal_lines(repo: Path, wave: str, branch: str | None) -> list[str]:
    """The exact checkout a branch mismatch refuses, and what a verifier does next.

    This changes the explanation, not the rule: the local branch still has to be the
    branch whose origin ref is being judged. Naming the ref matters because the fixed
    point is a statement about `refs/heads/<branch>` on origin, not only about a commit.
    """
    here = ro.git("rev-parse", "--abbrev-ref", "HEAD", repo=repo)
    want = branch or rb.branch_of(wave)
    canonical = rb.branch_of(wave)
    lines = [
        (f"HEAD is on `{here}`, not on `{want}`: the fixed point is exact about branch and "
         "ref; the same commit checked out under another local name is not this verification"),
        (f"exact requirement for this invocation: local branch `{want}` checked out here, and "
         f"origin ref `refs/heads/{want}` holding HEAD itself"),
        (f"fresh-clone verifier action 1: `git fetch origin "
         f"refs/heads/{want}:refs/remotes/origin/{want}`"),
        (f"fresh-clone verifier action 2: if the branch exists use `git switch {want}`; in a "
         f"fresh clone use `git switch -c {want} --track origin/{want}`"),
        (f"fresh-clone verifier action 3: rerun `make closure-fixedpoint-check "
         f"CLOSURE_WAVE={wave}`"),
    ]
    if branch is None:
        lines.append("`--branch` is not a verifier workaround: it chooses a different origin "
                     "ref to inspect, so it does not verify the wave's canonical fixed point")
    elif branch != canonical:
        lines.append(f"this invocation passed `--branch {branch}`; the wave's recorded closing "
                     f"branch is `{canonical}`, and a verifier of the canonical fixed point "
                     "reruns without `--branch` on that branch")
    return lines


def wave_problems(repo: Path, wave: str, branch: str | None) -> list[str]:
    """The runbook's wave guards with the fixed-point branch refusal made actionable."""
    bad = rb.wave_problems(repo, wave, branch)
    here = ro.git("rev-parse", "--abbrev-ref", "HEAD", repo=repo)
    want = branch or rb.branch_of(wave)
    if here == want:
        return bad
    prefix = f"HEAD is on `{here}`, not on `{want}`"
    out, inserted = [], False
    for problem in bad:
        if problem.startswith(prefix):
            if not inserted:
                out.extend(branch_refusal_lines(repo, wave, branch))
                inserted = True
        else:
            out.append(problem)
    if not inserted:
        out.extend(branch_refusal_lines(repo, wave, branch))
    return out


def render(s: dict) -> str:
    lease = s["lease"]
    lines = [f"closure fixed point: wave {s['wave']}, branch `{s['branch']}`, HEAD {s['head'][:12]}, "
             f"walk {s['walk'] or 'none'}, {s['ledger_rows']} ledger rows, lease "
             + (f"held by `{lease['session']}`" if lease else "free")]
    for st in s["steps"]:
        mark = "done" if st["done"] else ("NEXT" if st["id"] == s["next"] else "open")
        lines.append(f"  [{mark}] {st['id']}" + ("" if st["own"] else "  (closure_runbook.py)"))
        if st["id"] == s["next"]:
            lines += [f"         - {x}" for x in st["problems"][:6]]
    lines.append("  fixed point: a further call runs nothing and commits nothing"
                 if s["next"] is None and not s["uncommitted_paths"]
                 else f"  next: {s['next'] or 'commit or remove the uncommitted paths'}")
    return "\n".join(lines)


# ---------------------------------------------------------------- the actions

def _only_dirty(repo: Path, allowed: tuple[str, ...], step: str) -> None:
    stray = [x for x in rb.dirty(repo) if not any(x == a or x.startswith(a) for a in allowed)]
    if stray:
        raise Refused(f"step `{step}` commits its own paths only and the tree has other changes: "
                      f"{', '.join(stray[:8])}; commit or restore them (`git checkout -- <path>` "
                      "for a slot file a failed command rewrote; its copy is failed evidence)")


def open_walk(repo: Path, s: dict, session: str) -> None:
    _only_dirty(repo, (), "walk")
    rows, _ = read_ledger(repo, s["wave"])
    cur = current_walk(rows)
    row = append(repo, s["wave"], session, "walk_open", (cur["walk"] if cur else 0) + 1,
                 source_digest=s["source_digest"], head=s["head"],
                 previous_walk_state=walk_state(rows, cur["walk"]) if cur else None)
    commit_paths(repo, [ledger_path(s["wave"])], f"walk {row['walk']} opened", s["wave"])


def enter_pushed_head(repo: Path, s: dict, session: str, remote_head) -> None:
    wave = s["wave"]
    if s["entry_fatal"]:
        raise Refused("\n".join(next(x for x in s["steps"] if x["id"] == "pushed_head_entry")["problems"]))
    _only_dirty(repo, (), "pushed_head_entry")
    text = (repo / REGISTRY).read_text()
    entries, _ = read_registry(text)
    rows, _ = read_ledger(repo, wave)
    old = entries.get(wave)
    held = old is not None and ro.has_commit(old, repo) and ro.is_ancestor(old, "HEAD", repo) \
        and ro.content_digest(old, repo) == s["content_tree_sha256"]
    sha = old if held else remote_head(repo, s["branch"])
    if sha is None or not ro.has_commit(sha, repo) or not ro.is_ancestor(sha, "HEAD", repo) \
            or ro.content_digest(sha, repo) != s["content_tree_sha256"]:
        raise Refused(f"origin does not hold `{s['branch']}` at an ancestor of HEAD with HEAD's "
                      "contents: there is no pushed head to enter")
    if not held:
        there = registry_at(repo, sha).get(wave)
        if there and ro.has_commit(there, repo) and ro.content_digest(there, repo) == s["content_tree_sha256"]:
            raise Refused(f"origin is at {sha[:12]}, which already carries the entry {there[:12]} for "
                          "these contents: entering it would be a second entry for one pushed head")
        if any(v == sha for k, v in entries.items() if k != wave):
            raise Refused(f"{sha[:12]} is the pushed head of another wave in PUSHED_HEAD")
    if any(r["event"] == "pushed_head_entry" and r["entry"] == sha for r in rows):
        raise Refused(f"the ledger already holds an entry row for {sha[:12]}: one row per pushed head")
    if not held:
        (repo / REGISTRY).write_text(write_registry(text, {**entries, wave: sha}))
        if read_registry((repo / REGISTRY).read_text())[0] != {**entries, wave: sha}:
            raise Refused(f"{REGISTRY} did not take the entry; nothing committed, nothing reverted")
    append(repo, wave, session, "pushed_head_entry", s["walk"], entry=sha,
           content_tree_sha256=s["content_tree_sha256"], replaced=None if held else old, adopted=held)
    commit_paths(repo, [REGISTRY, ledger_path(wave)] if not held else [ledger_path(wave)],
                 f"the pushed-head entry of walk {s['walk']} ({sha[:12]}, the commit origin held "
                 "after step 3)", wave)


def push_entry(repo: Path, s: dict, runner, push: bool) -> None:
    cmd = ["git", "push", "origin", f"HEAD:refs/heads/{s['branch']}"]
    if not push:
        raise Blocked(f"{next(x for x in s['steps'] if x['id'] == 'entry_pushed')['problems'][0]}; "
                      f"push it, or pass --push to let this script run `{' '.join(cmd)}`")
    _only_dirty(repo, (), "entry_pushed")
    rc = runner(cmd, repo)
    if rc != 0:
        raise Refused(f"`{' '.join(cmd)}` exited {rc}; nothing was forced")


def push_tail(repo: Path, s: dict, runner, push: bool) -> None:
    cmd = ["git", "push", "origin", f"HEAD:refs/heads/{s['branch']}"]
    why = next(x for x in s["steps"] if x["id"] == "tail_pushed")["problems"][0]
    if not push:
        raise Blocked(f"{why}; push them (`{' '.join(cmd)}`), or pass --push to let this script "
                      "do it. Every other step holds; until origin holds HEAD this head is not "
                      "the fixed point and `check` fails")
    _only_dirty(repo, (), "tail_pushed")
    rc = runner(cmd, repo)
    if rc != 0:
        # the commits origin lacks are in the state printed above, not in the reason: a
        # reason that counts them would be another reason at every later head
        raise Refused(f"`{' '.join(cmd)}` exited {rc}; nothing was forced, and origin does not "
                      "hold HEAD")


def stop_key(text: str) -> str:
    """The reason without the commit ids, digests and counts in it: the same stop at a
    later head of the same contents is the same stop."""
    return sha256(HEX.sub("#", text).encode())


def record_stop(repo: Path, s: dict, session: str, kind: str, reason: str) -> str:
    """One row `call_stopped` for a call that entered a walk and stopped. Returns what was
    done, as a sentence. Never raises: a stop that cannot be recorded is said, not hidden."""
    assert kind in STOP_KINDS
    step, wave = s["next"], s["wave"]
    if step in BEFORE_WALK or not s["walk"]:
        return ("not a ledger row: the call stopped before a walk was entered, and nothing "
                "was written")
    try:
        rows, bad = read_ledger(repo, wave)
        if bad:
            return "not recorded: the ledger is not a chain (" + bad[0] + ")"
        here = str(repo.resolve())
        lines = [x.replace(here, "<clone>").strip()[:300] for x in reason.splitlines() if x.strip()][:6]
        fields = {"step": step, "kind": kind, "reason": lines, "reason_key_sha256": stop_key(reason),
                  "content_tree_sha256": s["content_tree_sha256"]}
        if any(r["event"] == "call_stopped" and all(r.get(k) == v for k, v in fields.items() if k != "reason")
               for r in walk_rows(rows, s["walk"])):
            return (f"already in the ledger: walk {s['walk']} holds this stop at `{step}` on "
                    "these contents; no row, no commit")
        row = append(repo, wave, session, "call_stopped", s["walk"], head=s["head"], **fields)
        commit_paths(repo, [ledger_path(wave)],
                     f"walk {s['walk']}: a call stopped at step `{step}` ({kind}); recorded as a "
                     "row, not as a receipt", wave)
        at = ro.git("rev-parse", "HEAD", repo=repo)
        return (f"recorded: row {row['seq']} of {ledger_path(wave)} (`call_stopped`), committed as "
                f"{at[:12]}, which changes {CI} only. HEAD is now that commit: where a message "
                "above names HEAD as the commit to push or to index, it is this one")
    except Exception as e:  # noqa: BLE001  (the refusal itself is what the caller reports)
        return f"not recorded: writing the row failed ({e.__class__.__name__}: {str(e)[:200]})"


def write_journal(repo: Path, s: dict, session: str) -> None:
    """What this call is about to act on, where the next call finds it if this one does
    not end. Not in the tree: a file there would be source or a layer path."""
    (common_dir(repo) / JOURNAL).write_text(json.dumps(
        {"session": session, "wave": s["wave"], "walk": s["walk"], "step": s["next"], "head": s["head"],
         "content_tree_sha256": s["content_tree_sha256"]}, sort_keys=True) + "\n")


def clear_journal(repo: Path) -> None:
    (common_dir(repo) / JOURNAL).unlink(missing_ok=True)


def left_in_slot(repo: Path, wave: str, walk: int, step: str) -> tuple[list[dict], list[tuple[str, bytes]]]:
    """The slot files that differ from HEAD, as a dead call left them, and the copies to
    make. Content-addressed, like failed evidence: a later copy never overwrites this one."""
    left, copies = [], []
    for rel in SLOT_FILES:
        p = repo / rel
        if not p.is_file():
            continue
        b = p.read_bytes()
        if b == rb.committed(repo, rel):
            continue
        copy = (left_dir(wave, walk, step) + f"{sha256(b)[:12]}-{Path(rel).name}"
                if len(b) <= EVIDENCE_MAX_BYTES else None)
        left.append({"path": rel, "copy": copy, "sha256": sha256(b), "bytes": len(b)})
        if copy:
            copies.append((copy, b))
    return left[:LEFT_MAX], copies[:LEFT_MAX]


def read_carried(repo: Path, wave: str, src: Path) -> dict:
    """The file a dead call left in the git directory of another clone, held to git before
    it becomes a row. Raises Refused; reads the file and never writes it."""
    own = common_dir(repo) / JOURNAL
    try:
        same = own.exists() and src.resolve() == own.resolve()
    except OSError:
        same = False
    if same:
        raise Refused(f"--found-journal names the file of this clone ({JOURNAL} in its git "
                      "directory): a call finds that one itself; nothing was run")
    if own.exists():
        raise Refused("this clone holds the file of a call of its own that did not end, and "
                      "--found-journal names another: call once without --found-journal (that "
                      "call records this clone's), then again with it; nothing was run")
    try:
        j = json.loads(src.read_text())
    except (OSError, ValueError) as e:
        raise Refused(f"--found-journal: the file cannot be read as JSON ({e.__class__.__name__}); "
                      "nothing was run") from None
    keys = ("session", "wave", "step", "head", "content_tree_sha256")
    if not (isinstance(j, dict) and all(isinstance(j.get(k), str) for k in keys)
            and isinstance(j.get("walk"), int) and set(j) <= {*keys, "walk"}):
        raise Refused("--found-journal: the file is not what a call of this script leaves "
                      "(session, wave, walk, step, head, content_tree_sha256 and nothing else); "
                      "nothing was run")
    if j["wave"] != wave:
        raise Refused(f"--found-journal: the file is of wave {j['wave']}, not of wave {wave}; "
                      "nothing was run")
    if not SESSION.fullmatch(j["session"]) or j["step"] not in ORDER or j["step"] in BEFORE_WALK:
        raise Refused(f"--found-journal: `{j['step'][:40]}` of session `{j['session'][:40]}` is not a "
                      "step inside a walk under a session name; nothing was run")
    if not SHA.fullmatch(j["head"]) or not ro.has_commit(j["head"], repo) \
            or not ro.is_ancestor(j["head"], "HEAD", repo):
        raise Refused(f"--found-journal: the file names {j['head'][:12]} as the head the call "
                      "acted on, which is not a commit in the history of HEAD here: it is of "
                      "another branch, or of commits this clone was not given; nothing was run")
    if ro.content_digest(j["head"], repo) != j["content_tree_sha256"]:
        raise Refused(f"--found-journal: the contents the file names are not those of "
                      f"{j['head'][:12]}: the file was not left by a call at that commit; "
                      "nothing was run")
    rows, bad = read_ledger(repo, wave)
    cur = current_walk(rows)
    if bad:
        raise Refused("\n".join(bad))
    if cur is None or cur["walk"] != j["walk"] or cur["source_digest"] != ro.source_digest(j["head"], repo):
        raise Refused(f"--found-journal: the file is of walk {j['walk']} and the ledger here is at "
                      f"walk {cur['walk'] if cur else 'none'}"
                      + ("" if cur is None or cur["walk"] != j["walk"] else
                         ", which is over another source than that commit")
                      + ": the call it is of is not a call of the walk that is open; nothing was run")
    return j


def record_interrupted(repo: Path, wave: str, session: str, carried: Path | None = None) -> str | None:
    """The row of a call that did not end, written by the call that finds what it left.
    None when nothing was left. Never raises, except Refused for a carried file that is
    not held by git (`read_carried`), which is raised before anything is written."""
    if carried is not None:
        return _record_carried(repo, wave, session, read_carried(repo, wave, carried))
    path = common_dir(repo) / JOURNAL
    if not path.exists():
        return None
    try:
        j = json.loads(path.read_text())
        ok = isinstance(j, dict) and all(isinstance(j.get(k), str) for k in
                                         ("session", "wave", "step", "head", "content_tree_sha256"))
    except (OSError, ValueError):
        j, ok = {}, False
    if not ok:
        path.unlink(missing_ok=True)
        return ("a call before this one did not end and what it left does not say where: "
                "not a ledger row")
    said = (f"a call of session `{j['session']}` entered step `{j['step']}` of wave {j['wave']} at "
            f"{j['head'][:12]} and did not end")
    if j["wave"] != wave:
        path.unlink(missing_ok=True)
        return f"{said}: not a row of the ledger of wave {wave}"
    try:
        rows, bad = read_ledger(repo, wave)
        cur = current_walk(rows)
        if bad:
            return f"{said}; not recorded yet: the ledger is not a chain ({bad[0]})"
        if cur is None:
            path.unlink(missing_ok=True)
            return f"{said}: no walk is open in the ledger, so it stopped before one and is not a row"
        left = rb.dirty(repo)
        reason = [(f"a call of session `{j['session']}` entered step `{j['step']}` and did not end: "
                   "it was killed, or died of something that is neither a refusal nor a block"),
                  f"found by the next call, of session `{session}`",
                  ("it left nothing uncommitted" if not left else
                   "it left uncommitted: " + ", ".join(left[:4]) + (", ..." if len(left) > 4 else ""))]
        if j.get("walk") != cur["walk"]:
            reason.append(f"it had read walk {j.get('walk') or 'none'}; the ledger it left is at "
                          f"walk {cur['walk']}")
        slot, copies = left_in_slot(repo, wave, cur["walk"], j["step"])
        fields = {"step": j["step"], "kind": "interrupted", "reason": reason,
                  "reason_key_sha256": stop_key("\n".join(reason)),
                  "content_tree_sha256": j["content_tree_sha256"], "left_in_slot": slot}
        if any(r["event"] == "call_stopped" and all(r.get(k) == v for k, v in fields.items() if k != "reason")
               for r in walk_rows(rows, cur["walk"])):
            path.unlink(missing_ok=True)
            return f"{said}; already in the ledger: the same stop on the same contents is one row"
        for copy, b in copies:
            (repo / copy).parent.mkdir(parents=True, exist_ok=True)
            (repo / copy).write_bytes(b)
        row = append(repo, wave, session, "call_stopped", cur["walk"], head=j["head"], **fields)
        commit_paths(repo, [ledger_path(wave), *[c for c, _ in copies]],
                     f"walk {cur['walk']}: a call entered step `{j['step']}` and did not end "
                     "(interrupted); recorded as a row by the next call, not as a receipt", wave)
        path.unlink(missing_ok=True)
        return (f"{said}; recorded: row {row['seq']} of {ledger_path(wave)} (`call_stopped`, "
                f"interrupted), committed as {ro.git('rev-parse', 'HEAD', repo=repo)[:12]}")
    except Exception as e:  # noqa: BLE001  (said, not hidden; the file stays for the next call)
        return f"{said}; not recorded: writing the row failed ({e.__class__.__name__}: {str(e)[:200]})"


def _record_carried(repo: Path, wave: str, session: str, j: dict) -> str:
    """One row for a call that did not end in another clone. One row per such call: the
    session that carries it is not part of what makes it the same stop."""
    said = (f"a call of session `{j['session']}` entered step `{j['step']}` of wave {wave} at "
            f"{j['head'][:12]} in another clone and did not end")
    rows, _ = read_ledger(repo, wave)
    same = ("step", "kind", "content_tree_sha256", "head", "carried")
    fields = {"step": j["step"], "kind": "interrupted", "content_tree_sha256": j["content_tree_sha256"],
              "head": j["head"], "carried": True, "left_in_slot": None}
    if any(r["event"] == "call_stopped" and r.get("kind") == "interrupted" and r.get("step") == j["step"]
           and r.get("content_tree_sha256") == j["content_tree_sha256"] and r.get("head") == j["head"]
           for r in walk_rows(rows, j["walk"])):
        return (f"{said}; already in the ledger: walk {j['walk']} holds an interrupted call at "
                f"`{j['step']}` at that commit; no row, no commit")
    assert all(k in fields for k in same)
    _only_dirty(repo, (), "found-journal")
    reason = [(f"a call of session `{j['session']}` entered step `{j['step']}` and did not end: "
               "it was killed, or died of something that is neither a refusal nor a block"),
              (f"it ran in another clone; the file it left there was carried to this one by hand "
               f"(--found-journal) by a call of session `{session}`"),
              ("the file names a commit in the history of HEAD and the contents of that commit; "
               "what the call left uncommitted in its clone is not known here")]
    row = append(repo, wave, session, "call_stopped", j["walk"], reason=reason,
                 reason_key_sha256=stop_key("\n".join(reason)), **fields)
    commit_paths(repo, [ledger_path(wave)],
                 f"walk {j['walk']}: a call entered step `{j['step']}` in another clone and did not "
                 "end (interrupted); its file was carried here and recorded as a row, not as a "
                 "receipt", wave)
    return (f"{said}; recorded: row {row['seq']} of {ledger_path(wave)} (`call_stopped`, "
            f"interrupted, carried), committed as {ro.git('rev-parse', 'HEAD', repo=repo)[:12]}")


def state_read_stop(repo: Path, wave: str, prev: dict | None) -> dict | None:
    """What `record_stop` needs when the state itself could not be read after a step of
    this call ran. None when no step ran: the call did not enter the walk."""
    if prev is None:
        return None
    try:
        rows, bad = read_ledger(repo, wave)
        cur = current_walk(rows)
        if bad or cur is None:
            return None
        return {"wave": wave, "next": STATE_READ, "walk": cur["walk"],
                "head": ro.git("rev-parse", "HEAD", repo=repo),
                "content_tree_sha256": ro.content_digest("HEAD", repo)}
    except (Exception, SystemExit):  # noqa: BLE001
        return None


def write_outcome(repo: Path, s: dict, session: str) -> None:
    wave = s["wave"]
    _only_dirty(repo, (CI,), "outcome")
    rows, _ = read_ledger(repo, wave)
    last = rows[-1]
    files = receipt_hashes(repo, wave)
    if not (last["event"] == "receipts_closed" and last["files"] == files
            and last["content_tree_sha256"] == s["content_tree_sha256"]):
        append(repo, wave, session, "receipts_closed", s["walk"], files=files,
               content_tree_sha256=s["content_tree_sha256"])
    rows, _ = read_ledger(repo, wave)
    (repo / outcome_path(wave)).write_text(render_outcome(wave, rows))
    # not committed here: the runbook's `commit_receipts` commits results/ci/ as one set


def failed_hosted_runs(repo: Path, sha: str | None) -> list[dict]:
    obs = ro.read_json(repo, ci.OBSERVATION) or {}
    return [{"id": r.get("id"), "head_sha": r.get("head_sha"), "conclusion": r.get("conclusion")}
            for r in obs.get("runs", []) if isinstance(r, dict) and sha and r.get("head_sha") == sha
            and r.get("status") == "completed" and r.get("conclusion") in FAILED_CONCLUSIONS]


def record_failure(repo: Path, s: dict, session: str, step: str, cmd: list[str], rc: int,
                   hosted: list[dict] | None = None) -> bool:
    """One row `step_failed`, with copies of what the command left in the slot. Returns
    False when the walk already holds this failure (step, command, exit code, contents,
    the bytes left in the slot, the hosted runs): a repeated call that learns nothing adds
    nothing. A failed run that leaves other bytes is another run, and another row."""
    wave, walk = s["wave"], s["walk"]
    evidence, copies, left = [], [], {}
    for rel in EVIDENCE.get(step, ()):
        p = repo / rel
        if not p.is_file() or p.read_bytes() == rb.committed(repo, rel):
            continue
        b = p.read_bytes()
        left[rel] = b
        # content-addressed: a later failed run of the step never overwrites an earlier copy
        copy = (evidence_dir(wave, walk, step) + f"{sha256(b)[:12]}-{Path(rel).name}"
                if len(b) <= EVIDENCE_MAX_BYTES else None)
        evidence.append({"path": rel, "copy": copy, "sha256": sha256(b), "bytes": len(b)})
        if copy:
            copies.append((copy, b))
    fields = {"step": step, "command": cmd, "exit_code": rc, "head": s["head"],
              "content_tree_sha256": s["content_tree_sha256"], "evidence": evidence,
              "hosted_runs": hosted or [], "completion_evidence": completion_evidence(step, left)}
    rows, _ = read_ledger(repo, wave)
    same = [r for r in walk_rows(rows, walk) if r["event"] == "step_failed"
            and all(r.get(k) == v for k, v in fields.items() if k != "head")]
    if same:
        return False
    for copy, b in copies:
        (repo / copy).parent.mkdir(parents=True, exist_ok=True)
        (repo / copy).write_bytes(b)
    append(repo, wave, session, "step_failed", walk, **fields)
    commit_paths(repo, [ledger_path(wave), *[c for c, _ in copies]],
                 f"walk {walk} failed at step `{step}` (`{' '.join(cmd)}` exited {rc}); "
                 "recorded as failed evidence, not as a receipt", wave)
    return True


def act(repo: Path, s: dict, session: str, *, runner, push: bool, env, remote_head) -> str:
    sid = s["next"]
    st = next(x for x in s["steps"] if x["id"] == sid)
    if sid in REFUSE_ONLY:
        raise Refused("\n".join(st["problems"][:8]))
    if sid == "walk":
        open_walk(repo, s, session)
    elif sid == "pushed_head_entry":
        enter_pushed_head(repo, s, session, remote_head)
    elif sid == "entry_pushed":
        push_entry(repo, s, runner, push)
    elif sid == "outcome":
        write_outcome(repo, s, session)
    elif sid == "tail_pushed":
        push_tail(repo, s, runner, push)
    else:
        ran: list[tuple[list[str], int]] = []

        def watched(cmd, where):
            rc = runner(cmd, where)
            ran.append((list(cmd), rc))
            return rc
        try:
            rb.run_step(repo, s["runbook"], runner=watched, push=push, env=env)
        except Blocked:
            red = failed_hosted_runs(repo, remote_head(repo, s["branch"])) if sid == "hosted_receipts" else []
            if not red or not ran:
                raise
            new = record_failure(repo, s, session, sid, *ran[-1], hosted=red)
            raise Recorded(f"the hosted run at the pushed head completed without success "
                          f"({', '.join(str(r['id']) for r in red)}): walk {s['walk']} failed. "
                          + ("Recorded in the ledger. " if new else "Already in the ledger. ")
                          + "Waiting will not help; a source change opens the next walk") from None
        except Refused as e:
            if ran and ran[-1][1] != 0:
                new = record_failure(repo, s, session, sid, *ran[-1])
                raise Recorded(f"{e}\nwalk {s['walk']} failed at `{sid}`; "
                              + ("recorded in the ledger with what the command left in the slot"
                                 if new else "already in the ledger")) from None
            raise
    return sid


def advance(repo: Path = ROOT, wave: str = "w8", branch: str | None = None, *, session: str | None = None,
            execute: bool = False, push: bool = False, take_over: str | None = None, checks=None,
            remote_head=rb.default_remote_head, runner=rb.default_runner, env=os.environ,
            out=print, found_journal: str | Path | None = None) -> int:
    bad = wave_problems(repo, wave, branch)
    if bad:
        out("closure fixed point: refused\n  - " + "\n  - ".join(bad))
        return REFUSED
    if found_journal is not None and not execute:
        out("closure fixed point: refused\n--found-journal makes a row and a commit: it needs "
            "`run --apply --session NAME`; nothing was read or written")
        return REFUSED
    if not execute:
        try:
            s = state(repo, wave, branch, checks, remote_head)
        except Refused as e:
            out(f"closure fixed point: refused\n{e}")
            return REFUSED
        out(render(s))
        if s["next"] is None and not s["uncommitted_paths"]:
            return OK
        out("dry run: nothing was run, written or committed (pass --apply and --session)")
        return OPEN
    try:
        with call_mutex(repo):
            got = hold(repo, wave, session, take_over)
            try:
                if got["how"] == "taken":
                    rows, _ = read_ledger(repo, wave)
                    cur = current_walk(rows)
                    _only_dirty(repo, (CI,), "lease")
                    append(repo, wave, session, "lease_taken_over", cur["walk"] if cur else 0,
                           from_session=got["from"])
                    commit_paths(repo, [ledger_path(wave)], f"session `{session}` took the lease "
                                 f"over from `{got['from']}`", wave)
                found = record_interrupted(repo, wave, session,
                                           Path(found_journal) if found_journal is not None else None)
                if found:
                    out(f"closure fixed point: {found}")
                rc = _walk(repo, wave, branch, session, push, checks, remote_head, runner, env, out)
                clear_journal(repo)  # every handled exit; a call that dies leaves it
            finally:
                touch_lease(repo, session)
            if rc == OK:
                release(repo, session)
            return rc
    except Refused as e:
        out(f"closure fixed point: refused\n{e}")
        return REFUSED


def _walk(repo, wave, branch, session, push, checks, remote_head, runner, env, out) -> int:
    prev = None  # the state a step of this call was acted on
    while True:
        try:
            s = state(repo, wave, branch, checks, remote_head)
        except Refused as e:
            return _state_refused(repo, wave, session, prev, e, out)
        out(render(s))
        if s["next"] is None:
            return OK if not s["uncommitted_paths"] else REFUSED
        if s["next"] not in REFUSE_ONLY:
            write_journal(repo, s, session)
        try:
            ran = act(repo, s, session, runner=runner, push=push, env=env, remote_head=remote_head)
        except Recorded as e:
            out(f"closure fixed point: refused at `{s['next']}`\n{e}")
            return REFUSED
        except Refused as e:
            out(f"closure fixed point: refused at `{s['next']}`\n{e}")
            out("closure fixed point: " + record_stop(repo, s, session, "refused", str(e)))
            return REFUSED
        except Blocked as e:
            out(f"closure fixed point: blocked at `{s['next']}`\n{e}")
            out("closure fixed point: blocked is not refused: nothing failed and no row is "
                "written; call again when what is missing is there")
            return BLOCKED
        prev = s
        try:
            after = state(repo, wave, branch, checks, remote_head)
        except Refused as e:
            return _state_refused(repo, wave, session, prev, e, out)
        if after["next"] == ran:
            out(render(after))
            out(f"closure fixed point: refused: step `{ran}` ran and still does not hold")
            why = next(x for x in after["steps"] if x["id"] == ran)["problems"]
            out("closure fixed point: " + record_stop(
                repo, after, session, "not_holding_after_run",
                "\n".join([f"step `{ran}` ran and still does not hold", *why[:5]])))
            return REFUSED


def _state_refused(repo, wave, session, prev, e, out) -> int:
    out(f"closure fixed point: refused\n{e}")
    s = state_read_stop(repo, wave, prev)
    out("closure fixed point: " + (
        "not a ledger row: the state could not be read and no step of this call had run"
        if s is None else record_stop(repo, s, session, "refused", (
            f"the state could not be read after step `{prev['next']}` of this call ran\n{e}"))))
    return REFUSED


def check(repo: Path = ROOT, wave: str = "w8", branch: str | None = None, checks=None,
          remote_head=rb.default_remote_head, out=print) -> int:
    """Exit 0 only at the fixed point. Reads only."""
    bad = wave_problems(repo, wave, branch)
    if not bad:
        try:
            s = state(repo, wave, branch, checks, remote_head)
            bad = fixed_point_problems(s)
        except Refused as e:
            bad = [str(e)]
    for x in bad:
        out(f"closure fixed point: check: {x}")
    if not bad:
        out(f"closure fixed point: check: ok; wave {wave}, walk {s['walk']}, {s['ledger_rows']} "
            f"ledger rows, HEAD {s['head'][:12]}, which origin holds as `{s['branch']}`; a further "
            "`run --apply` does nothing")
    return OPEN if bad else OK


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=("plan", "run", "check", "stanza", "lease", "release"))
    ap.add_argument("--wave", default=None, help="default: read from the branch name")
    ap.add_argument("--branch", default=None,
                    help="default: the closing branch closing_record.py gives the wave "
                         "(usually hillclimb/<wave>-integrated-malha); choosing another ref "
                         "changes what is inspected")
    ap.add_argument("--session", default=os.environ.get("MALHA_CLOSURE_SESSION"),
                    help="the name of this integrator session; required to write")
    ap.add_argument("--take-over", default=None, metavar="SESSION",
                    help="displace the named holder of the lease; recorded in the ledger")
    ap.add_argument("--apply", action="store_true", help="run, write and commit; default is a dry run")
    ap.add_argument("--push", action="store_true", help="let the push steps run git push")
    ap.add_argument("--found-journal", default=None, metavar="PATH",
                    help=f"run --apply: the {JOURNAL} a call that did not end left in the git "
                         "directory of another clone; recorded as a row, read and never written")
    a = ap.parse_args(argv)
    if a.cmd == "lease":
        cur = read_lease(ROOT)
        print("closure fixed point: lease free" if cur is None else
              f"closure fixed point: lease held by session `{cur.get('session')}` for wave "
              f"{cur.get('wave')} in worktree {cur.get('worktree')}, last seen head "
              f"{str(cur.get('head'))[:12]}")
        return OK
    if a.cmd == "release":
        done = bool(a.session) and release(ROOT, a.session)
        print("closure fixed point: lease released" if done else
              "closure fixed point: refused: the lease is not held by this session")
        return OK if done else REFUSED
    wave = a.wave
    if wave is None:
        here = ro.git("rev-parse", "--abbrev-ref", "HEAD")
        wave = rb.wave_of_branch(here)
        if wave is None:
            print(f"closure fixed point: refused: HEAD is on `{here}`, which does not name a wave; "
                  "integration branches are `hillclimb/<wave>-integrated-malha` unless "
                  "closing_record.CLOSING_BRANCH says otherwise. Pass --wave after checking out "
                  "the wave's exact branch; `--branch` chooses another ref to inspect and is not "
                  "a verifier workaround")
            return REFUSED
    if a.cmd == "stanza":
        print(stanza(wave))
        return OK
    if a.cmd == "check":
        return check(ROOT, wave, a.branch)
    return advance(ROOT, wave, a.branch, session=a.session, execute=a.apply and a.cmd == "run",
                   push=a.push, take_over=a.take_over, found_journal=a.found_journal)


if __name__ == "__main__":
    sys.exit(main())
