# The closing order as a fixed point (D144, wave-9 lane `closure-fixedpoint-hardening`)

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
| `make closure-fixedpoint-check CLOSURE_WAVE=w9` | exit 0 only when HEAD is the fixed point; reads only (and origin) |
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

Limits. The hosted jobs' own receipts of a red run are not fetched (`make ci-fetch`
stores green ones only); the row holds the run ids. A copy above 2 MB is recorded by
hash and not copied. The ledger carries no clock time; rows are in the order of events.

## One pushed-head entry

Refused: a `PUSHED_HEAD` literal that is not exactly one one-line literal of full
commit ids, that holds a wave twice, or in which two waves name one commit; a commit
the ledger entered before; an origin head that itself carries an entry for these
contents (entering it would be a second entry for one pushed head). An entry typed by
hand that holds is adopted with a ledger row and not written again. A second call at a
head whose entry holds makes no commit.

## Fixed point

`check` exits 0 when every step holds, the ledger is a chain, the outcome file is the
rendering of the ledger and is about HEAD's contents, the report carries the stanza
and nothing is uncommitted. At that head `run --apply` runs no command, appends no
row and makes no commit.

## For the integrator of a wave

1. Add `closing_record.py`'s entry for the wave as before (a person's edit).
2. Put the output of `make closure-fixedpoint-stanza CLOSURE_WAVE=<wave>` into
   `docs/<WAVE>_INTEGRATION_REPORT.md` in the source commit.
3. `make closure-fixedpoint-plan`, then `make closure-fixedpoint-run` with a session
   name, from one worktree. On exit 3 call again later. On exit 2 read the message.
4. `make closure-fixedpoint-check`, `make closure-verify`, push.
