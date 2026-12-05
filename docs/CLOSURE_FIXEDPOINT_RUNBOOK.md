# The closing order as a fixed point (D148, wave-9 lane `closure-fixedpoint-hardening`)

`results/ci/closure_fixedpoint.py` wraps `results/ci/closure_runbook.py` (D133) and
changes nothing in it. It answers three non-blocking findings of the wave-8 verifier
report:

| finding | what the report said | what this adds |
|---|---|---|
| 7 | closure took three walks; no receipt of a failed walk is committed | a ledger of walks under `results/ci/walks/`; a failed command is a row, and what it left in the slot is copied and committed as failed evidence |
| 8 | two integrator sessions shared one clone and one ran `git stash`/`pop` in the other's worktree | a named lease in the git common directory, a kernel lock per call, and guards that refuse a stash, a rewound head and a diverged origin |
| 9 | the tracked integration report does not state the closing outcome | a fixed stanza the report must carry in its source commit, which names a generated outcome file that the step-5 record names by hash |

It also derives the pushed-head entry of `closing_record.py` (typed by hand once per
walk in wave 8) and refuses a second entry for one pushed head.

**What is and is not shown.** `tests/test_closure_fixedpoint.py` runs the script in
scratch repositories with every command of the order replaced by a function that
writes what the command writes. The tests are dry-run negative controls. No receipt
was run, fetched or committed for this lane, no wave was closed with this script, and
nothing here says that a real closing run passes at any head. The first real use is
the wave-9 integration, if the integrator chooses it; `closure_runbook.py` alone
still closes a head, and such a head fails `closure-fixedpoint-check` and says why.

## Commands

| command | does |
|---|---|
| `make closure-fixedpoint-stanza CLOSURE_WAVE=w9` | prints the stanza the wave's integration report must carry |
| `make closure-fixedpoint-plan CLOSURE_WAVE=w9` | prints every step and the first that does not hold; runs, writes and commits nothing, takes no lease |
| `make closure-fixedpoint-run CLOSURE_WAVE=w9 CLOSURE_SESSION=<name> CLOSURE_FLAGS=--push` | walks the order under the lease; exit 0 closed, 2 refused, 3 blocked |
| `make closure-fixedpoint-check CLOSURE_WAVE=w9` | exit 0 only when HEAD is the fixed point on the exact branch/ref the wave uses; reads only (and origin) |
| `uv run python results/ci/closure_fixedpoint.py lease` | says who holds the lease |
| `uv run python results/ci/closure_fixedpoint.py release --session <name>` | gives the lease back |

`CLOSURE_FLAGS="--take-over <holder>"` displaces a named holder; the take-over is a
ledger row.

## The order

Steps of this script are marked *own*; the others are the runbook's, run by
`closure_runbook.run_step` and judged by `closure_runbook.plan`, in the runbook's order.

1. `guards` (own, refuse only): no stash entry in the clone; origin's branch is in the
   history of HEAD.
2. `ledger` (own, refuse only): `results/ci/walks/<wave>.jsonl` is a chain and its
   committed rows are a prefix of the file.
3. `report` (own, refuse only): the committed `docs/<WAVE>_INTEGRATION_REPORT.md`
   carries the stanza.
4. `walk` (own): a walk is open over the source digest of HEAD; a source change opens
   the next walk and keeps the rows of the earlier one.
5. `index`, `preflight`, `cross_gzip`, `slot`, `pushed`: D107 steps 1 to 3 and the push.
6. `pushed_head_entry` (own): `PUSHED_HEAD[<wave>]` is the commit origin held after
   step 3, an ancestor of HEAD with HEAD's contents outside `results/ci/`, and the
   ledger says so.
7. `entry_pushed` (own): origin carries the entry (the hosted jobs are red without it,
   D141).
8. `local_receipt`, `hosted_receipts`, `closing_record`: D107 step 4.
9. `outcome` (own): a `receipts_closed` row names the slot files by hash;
   `results/ci/<WAVE>_CLOSING_OUTCOME.md` is rendered from the ledger.
10. `commit_receipts`, `release_close`: `results/ci/` committed as one set; D107 step 5.
11. `tail_pushed` (own, D155): origin holds HEAD itself. With `--push` the commits made
    after the entry was pushed are pushed and origin is read back; without it the call
    exits 3 and names the commits origin lacks.

## Why the outcome is not typed into the report

Two places cannot hold it, and a test holds each. The report is outside `results/ci/`,
so it is source: an edit after the receipts restarts the order at step 1. And
`RELEASE_CLOSURE.json` names the hash of every file under `results/ci/` but itself, so
a file written after step 5 makes that record be about another tree. The outcome file
is therefore written before the receipts are committed and states steps 1 to 4 and
every walk; step 5 is the record that names it. The report carries a stanza that names
the file and the check, and claims no outcome of its own.

## One integrator

A writing call needs a session name. The lease is a file created exclusively in the
git common directory, which every worktree of a clone shares; a second name, or the
same name from another worktree, is refused. While a call runs it holds a kernel lock,
so two processes of one session do not interleave. The lease is released when the
order closes and is kept across a refusal or a block, so that the session that stopped
is the one that continues.

Limits. The lease is cooperative: it stops a second call of this script, not a person
typing git, and not a second clone on another machine. Across clones the only guard is
the read of origin (`guards`), which refuses a branch this checkout does not contain
and never forces a push.

## Failed walks

A command of the order that exits non-zero is a row `step_failed` with the command,
the exit code and the contents it ran on. For `local_receipt`, the receipt and the
fresh-clone record the command left in the slot are copied byte for byte to
`results/ci/walks/<wave>/walk-<n>/failed-local_receipt/<sha12>-<name>` and committed
there. The copy is named by its hash, so a later failed run never overwrites an
earlier copy. It is never committed in the slot and nothing is reverted: the slot file
is put back by hand (`git checkout -- <path>` or delete it) before the next walk. A
hosted run at the pushed head that completed with `failure`, `timed_out` or
`startup_failure` is recorded by its run id; a run that is pending only blocks. A
repeated call that finds the same failure with the same bytes adds no row.

Since D223 a row also carries `completion_evidence`, derived from the bytes the failed
command left rather than from the exit code. `red_receipt_evidence` is the only value
that is positive evidence of a completed red validation run. In particular
`no_receipt_evidence` means the row names no differing local-receipt bytes; it is
compatible with a stopped or interrupted command, and also with other causes, so it is
not a claim about why the command stopped. Rows written before the field existed are
not rewritten. `make closure-step-semantics-check` reads them through the additive
migration artifact `results/closure_semantics/w15_step_failed_semantics.json`; rows
that carry the field are explained in the outcome rendering, while legacy rows keep
their historical outcome bytes.

Limits. The hosted jobs' own receipts of a red run are not fetched (`make ci-fetch`
stores green ones only); the row holds the run ids. A copy above 2 MB is recorded by
hash and not copied. The ledger carries no clock time; rows are in the order of events.

## After the first real use (D155, wave-10 lane `closure-fixedpoint-refusal-ledger`)

The wave-9 closing run was the first real use. Its verifier report lists three faults
of the script; `tests/test_closure_fixedpoint_refusals.py` reproduces each in a scratch
repository with the repair switched off, and shows it gone with the repair on.

**The stale read.** The runbook judges the closing record with the module
`closing_record` it imported when the process started. This script rewrites
`PUSHED_HEAD` in that file during the walk. The command, a new process, rendered the
record with the entry; the judge rendered it without and said "ran and still does not
hold". A read of the state now (a) reloads `closing_record.py` when its bytes on disk
are not the bytes the loaded module was made from, (b) refuses at `guards` when any
other file of the program (`closure_fixedpoint.py`, `closure_runbook.py`,
`release_ordering.py`, `ci_validate.py`, `fresh_clone_receipt.py`) differs on disk from
what the process loaded, (c) asks origin once, so every step of one state is judged
against one answer, and (d) is made again when HEAD, the status, the registry or the
ledger moved while it was made, and refused after three such reads. A scratch
repository that only stands in for the registry cannot show this, because the runbook
compares the record with the rendering only in the repository it runs from; the
reproduction therefore copies both scripts into the scratch repository, loads them
from there, and runs the closing-record command as a real second process.

**The tail.** `entry_pushed` held at the entry commit and nothing after it asked
origin again, so the run ended, with `--push` given, with the receipts commit and the
step-5 commit on one machine. `tail_pushed` is now the last step; `check` fails until
origin holds HEAD and its `ok` line names the branch origin holds it as. A push is
still never forced.

**Stops are rows.** A call that entered a walk and stopped with no command of the order
exiting non-zero is a row `call_stopped` (`kind`: `refused`, or
`not_holding_after_run`), with the step, the lines of the reason (paths of the clone
removed), the head and the contents, committed alone like a `step_failed` row. The same
stop on the same contents is one row: the key is the reason with commit ids, digests
and counts removed. The outcome file gains a count on its first line and a section
`Stopped calls`, and only when such a row exists: a ledger without one renders to the
bytes it rendered to before, which a test holds against the committed wave-9 files.

What is not a row, by choice: a stop before a walk is entered (the lease, `guards`,
`ledger`, `report`, opening the walk), where the script writes nothing; and a blocked
call (exit 3), which is waiting and not a failure. A row's commit moves HEAD (under
`results/ci/` only); the message says so, because a refusal of the runbook may name HEAD
as the commit to push. A row written after `receipts_closed` reopens `outcome`: the
outcome is rendered again and `commit_receipts` and `release_close` are redone. No
receipt is run again or rewritten; a test compares their hashes.

**Wave 9, post hoc.** The wave-9 ledger is closed and is not appended to. The calls of
that run that stopped are recorded beside it, outside `results/ci/`, in
`results/closure_posthoc/w9_stopped_calls.json`, derived by
`scripts/closure_stopped_calls_posthoc.py` from the integrator's captures and named by
their hashes. The captures are outside the repository, so the committed record cannot
be re-derived from the tree; `make closure-stopped-calls-posthoc-check` says which of
the two it did. `results/ci/W9_CLOSING_OUTCOME.md` is unchanged and still does not
mention them.

**Limits.** Scratch repositories and stand-in commands, as before: no closing run was
made with the changed script. The reload covers the one file this script writes; a
program file changed by something else is refused, not reloaded. The consistency mark
does not cover origin moving between two reads. A stop row needs the lease, so a
refused second session leaves no trace.

## What a later commit or a dead call cannot take back (D169, wave-11 lane `closure-stopped-calls-ledger-hardening`)

Post hoc, and shown in scratch repositories only (`tests/test_closure_fixedpoint_stopped_calls.py`);
no closing run was made with it. Each line is an attack the script as D155 left it let
through, and what it does now.

- **A stop row dropped by a commit.** `read_ledger` holds the file to the commit under
  it. A commit made by hand that takes the `call_stopped` row out and chains the rest
  again was a whole ledger, and the head closed with an outcome that named no stop. Now
  the `ledger` step reads every version of the ledger in the history of HEAD: one that
  is not a prefix of the committed ledger, or a commit that removed the file, is refused
  before anything runs (`... is not a prefix of the committed ledger`, `... removed the
  ledger`). An edited reason is refused the same way.
- **Failed evidence removed or replaced by a commit.** Every copy a `step_failed` row
  names must be committed, under the directory of its walk and step, with the bytes the
  row names.
- **A row nothing reads.** A row whose event is not one of `walk_open`, `step_failed`,
  `call_stopped`, `pushed_head_entry`, `receipts_closed`, `lease_taken_over`, or a
  `step_failed` or `receipts_closed` row without its fields, breaks the ledger.
- **A call that does not end.** Before it acts on a step, a call writes the step, the
  head and the contents to `closure-fixedpoint.call.json` in the git common directory,
  and removes it at every exit it makes itself (closed, refused, blocked). A call that
  is killed, or dies of something that is neither, leaves the file. The next writing
  call finds it and, before anything else, writes one `call_stopped` row of kind
  `interrupted` with the step the dead call was about to act on and the paths found
  uncommitted, and commits the ledger, a row the dead call appended and did not commit
  included. The outcome file names it.
- **A state that cannot be read.** A refusal raised while the state is read after a
  step of the same call ran is a `call_stopped` row at `state_read`. When no step of
  the call had run, nothing is written, as for any stop before a walk.
- **A receipt replaced after `receipts_closed`.** The ledger then holds a second such
  row, and the outcome showed the last only. An outcome rendered from more than one
  `receipts_closed` row has a section `Earlier receipt sets`: each superseded row and
  the SHA-256 each replaced file had. A ledger with one such row renders to the bytes it
  rendered to before.

Controls that held already and are now tests: a `git push` that exits 0 and leaves
origin one commit short of HEAD (a partial push, or a stale answer about origin) is a
`not_holding_after_run` row and no fixed point, and no receipt is run again.

Not held, by choice or by reach: the file of a dead call is outside the tree, so
removing it by hand removes the trace; a history rewritten before it was pushed (an
amend, a rebase) is seen only by the lease, which `release` drops; a stop before a walk
is entered is still no row; a call that dies inside `pushed_head_entry` after the
registry was written leaves the registry uncommitted, the next call says so in the row
and stops at the next step that needs a clean tree, and a person commits or restores
the file; the history is read as far as the clone holds it, so a shallow clone shows
less.

## What a call that resumes after a killed call inherits (D177, wave-12 lane `closure-resume-negative-controls`)

Post hoc, and shown in scratch repositories only (`tests/test_closure_fixedpoint_resume.py`);
no closing run was made with it. The wave-11 closing run was killed inside `local_receipt`
(the wave-11 verifier report, B1), and the call that resumes it was attacked at that step,
with the call ended by SIGKILL before the receipt was written, after the receipt and its
record were written, between the two, and with the receipt cut short.

- **The bytes a dead call left.** The `interrupted` row named the paths found
  uncommitted, in a sentence. A receipt the dead call left went on to be the closing
  receipt, or was overwritten when the step ran again, and the outcome said neither.
  The row now carries `left_in_slot`: each of the three receipts, the fresh-clone record
  and the hosted observation that differs from HEAD, with its SHA-256 and size, and a
  byte copy committed under `results/ci/walks/<wave>/walk-<n>/interrupted-<step>/`. The
  `ledger` step holds each copy to the bytes its row names, as it does failed evidence.
  The outcome says for each file whether the receipt set recorded as holding names those
  bytes (the file was kept) or other bytes (it was replaced, and the copy is a receipt of
  no head). The row judges nothing: a receipt left by a dead call holds or not by what
  the runbook's step says about its bytes, as before.
- **A resume in another clone.** The file of a dead call is in the git directory of the
  clone it ran in. A resume in a second clone found nothing and closed the walk with no
  row. `run --apply --session NAME --found-journal PATH`
  (`make closure-fixedpoint-run CLOSURE_SESSION=NAME CLOSURE_FLAGS="--found-journal PATH"`)
  reads that file and writes one `call_stopped` row marked `carried`. It is refused, and
  nothing is run, unless the file has exactly the keys a call leaves, names this wave, a
  step inside a walk, a commit in the history of HEAD, the contents of that commit and
  the walk that is open; when this clone holds the file of a call of its own; when the
  tree has an uncommitted change; and in a dry run. The row says the file was carried by
  hand and that what the call left in that clone's slot is not known. The file is read
  and never written. One row per dead call: carrying it twice adds nothing.
- **A slot file cut short.** The runbook reads each slot file with `json.loads`; one that
  is not a JSON object ended every call in a traceback. It is now a refusal of `plan`,
  `run` and `check` that names the file (`... is not a JSON object`), names the copy
  when a row keeps one, and says how to restore it. The script restores nothing.
- **The test run of the last commit.** The row of a dead call is a commit under
  `results/ci/`, so the head moves and the contents do not: a run recorded for the head
  before it is not read for the head after it (held already, now a test). A row of
  `<git dir>/final-head-tests/<commit>.jsonl` that was cut short ended
  `make final-head-tests-gate` in a traceback; the gate now refuses the file as a whole,
  because leaving the line out would let the green row before it speak for a run that
  came after it.

Not held: the file of a dead call that nobody carries is still no row, and nothing in
the tree shows that a clone was changed; a carried file is a file a person passes, held
to git and not to the process that wrote it; a command of the order that outlives the
call that started it (the kill ends the script, not the `make` below it) can still write
the slot later, so look for one before resuming; copies under `results/ci/walks/` were
never yet made by a real closing run.

## One pushed-head entry

Refused: a `PUSHED_HEAD` literal that is not exactly one one-line literal of full
commit ids, that holds a wave twice, or in which two waves name one commit; a commit
the ledger entered before; an origin head that itself carries an entry for these
contents (entering it would be a second entry for one pushed head). An entry typed by
hand that holds is adopted with a ledger row and not written again. A second call at a
head whose entry holds makes no commit.

## Fixed point

`check` exits 0 when every step holds, the ledger is a chain, the outcome file is the
rendering of the ledger and is about HEAD's contents, the report carries the stanza,
origin holds HEAD itself (D155) and nothing is uncommitted. At that head `run --apply` runs no command, appends no
row and makes no commit.

## For a fresh-clone verifier

`closure-fixedpoint-check` is branch/ref exact on purpose. The branch the wave uses is
`closing_record.py`'s `branch_of(<wave>)`: normally
`hillclimb/<wave>-integrated-malha`, or the branch `CLOSING_BRANCH` names for an
exceptional wave. A passing check means all of these together:

- the local checkout is on that exact branch name;
- origin's `refs/heads/<branch>` is the ref being read;
- that origin ref holds HEAD itself (`tail_pushed`), not merely a commit with the same
  contents or an ancestor of HEAD.

A detached HEAD, or the same commit checked out as `verify-<wave>` or another local
name, is therefore refused. That refusal is about the verifier's checkout, not a red receipt
of the integrated head. `CLOSURE_WAVE=<wave>` selects the wave but does not
relax the branch rule. `--branch` selects a different origin ref to inspect, so it is
a tool for an integrator's non-default invocation and not a verifier workaround: a
check run with it is not the canonical fixed-point verification of the wave's recorded
closing branch.

In a clean fresh clone, the checkout is:

```sh
git fetch origin refs/heads/<branch>:refs/remotes/origin/<branch>
# when the branch already exists locally:
git switch <branch>
# when it does not:
git switch -c <branch> --track origin/<branch>
make closure-fixedpoint-check CLOSURE_WAVE=<wave>
```

The refusal itself prints the current branch, the required local branch,
the required `refs/heads/<branch>`, and these commands for the wave being checked. If
they disagree with this document, the refusal is the one to follow: it is computed
from the tree being verified.

## For the integrator of a wave

1. Add `closing_record.py`'s entry for the wave as before (a person's edit).
2. Put the output of `make closure-fixedpoint-stanza CLOSURE_WAVE=<wave>` into
   `docs/<WAVE>_INTEGRATION_REPORT.md` in the source commit.
3. `make closure-fixedpoint-plan`, then `make closure-fixedpoint-run` with a session
   name, from one worktree. On exit 3 call again later. On exit 2 read the message.
4. `make closure-fixedpoint-check`, `make closure-verify`. With `CLOSURE_FLAGS=--push`
   the run has pushed HEAD; without it the run exits 3 at `tail_pushed` and the check
   fails until HEAD is pushed.
