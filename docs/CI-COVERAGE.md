# CI coverage and branch observability

What the hosted workflow runs, what was seen to run, and what is not covered.
This file carries no result number; the files under `results/ci/` do.

## What runs

`.github/workflows/repro.yml` runs on pushes to `main` and `hillclimb/**`, on
pull requests and on manual dispatch. It has two jobs on two machines. Each
checks out full history, restores the optional pinned micromamba archive cache,
bootstraps the locked environment with the pinned Tesseract, and — only when
bootstrap exits zero — calls `scripts/ci_validate.py run`. The cache and the
three pinned download endpoints are availability inputs only: the installer
accepts an archive or binary solely after the committed SHA-256 pins hold. When
bootstrap fails, the step writes `provisioning_receipt.json` beside the bootstrap log and
the job still fails. That file is uploaded in a `provisioning-receipt*` artifact,
not in the artifact name reserved for a validation receipt. The record says
project validation and project tests did not run; it is infrastructure-incomplete
evidence, neither a test failure nor green validation evidence. Once validation
starts, each step is the command a
person would type; a failing step does not stop the later ones; the receipt,
the JUnit report and the step logs are uploaded as an artifact, and the job
summary names every failing and skipped test.

| Job | Runner | Tier | Committed copy of its receipt |
|---|---|---|---|
| `fresh-clone` | `ubuntu-24.04`, no TeX | `extended` | `results/ci/github_actions_receipt.json` |
| `fresh-clone-tex` | `ubuntu-22.04`, TeX Live and poppler from the distribution | `full` | `results/ci/github_actions_full_receipt.json` |

| Tier | Steps |
|---|---|
| `validate` | the four prerequisites of `make validate`, in order (`tests/test_ci_validate.py` holds the equality) |
| `repro` | plus `make frozen-gate`, `make repro-v22`, `make repro-pool` |
| `extended` | plus `make export-check`, `make realism-check`, the two missing-cells `--check` commands, `make ci-final-head-check` (D157), `make lane-check-tier` (D202: the check targets added since the wave-12 head that open nothing under `results/ci/`; `docs/LANE_CHECK_TIER.md`) |
| `full` | plus `make arxiv-check` and `make paper-preflight-check` (both compile the paper) |

Why the second job is on another Ubuntu release: the arXiv package hash depends
on the installed `plainnat.bst` (D075), and the preflight report (D085) names
the pdfTeX and poppler builds that produced it. The committed manifest and
report were written with the TeX Live and poppler packages of Ubuntu 22.04, so
the job installs those packages on that release. A runner with another TeX
fails the two steps; it does not skip them. The two jobs also differ in the
Python build `uv` resolves, which is how the wave-2 rebuild failure was found.

`make ci-receipt` runs a tier locally and writes `results/ci/validation_receipt.json`.
`make ci-observe` records the Actions runs the GitHub API returns, with the
jobs and steps of each run at the branch head, in `results/ci/github_observation.json`.
`make ci-fetch` does the same, stores the receipt each job uploaded byte for
byte, and fails unless the head is green and both receipts were stored.
`make ci-receipt-check` fails unless every committed receipt is green and is
about the contents of HEAD (a hash of the tracked tree without `results/ci/`).
`make ci-receipt-check-all` also fails when one of the three receipts is absent.

## Closing a branch head

A receipt names the commit it ran on and can only be committed afterwards. The
content hash leaves `results/ci/` out, so a commit that changes nothing else
keeps the receipts current:

1. Commit and push everything except `results/ci/`. Call that commit C.
2. `make fresh-receipt` at C, on a machine with TeX (below). `make ci-receipt`
   writes the same file from the working tree instead of from a fresh clone.
3. Wait for both jobs of the workflow at C, then `make ci-fetch`.
4. Commit `results/ci/` alone and push. `make ci-receipt-check-all` passes at
   that commit and at no later one that changes another file.

When the head also carries release indexes, these four steps are step 4 of
`docs/RELEASE_ORDERING.md` (D107): the indexes, the paper preflight and the
cross-gzip receipt are committed before C, and `make release-order` says which
of them C is missing.

The workflow runs again on the commit of step 4. Its job summary prints the
output of `ci_validate.py check` against the committed receipts, so the Actions
page of a closed head shows them as current. That print is informational: at
C itself the committed receipts are necessarily about an older tree, so the
workflow cannot require them.

## The local receipt comes from a fresh clone

`make ci-receipt` validates the directory it is run in, which holds whatever
earlier commands left: a synced environment, `.tools/`, ignored scratch
directories. The verifier of the wave-4 head (`ea90a709`) met two consequences.
`make overlay-check` failed in a clone without `results/generated/`. And the
local test run was green only as the union of two invocations, because the
machine's shared temporary directory filled during the first.

`make fresh-receipt` (`scripts/fresh_clone_receipt.py run --install`) is one
command from a commit to a receipt:

1. `git init` in an empty directory, then a fetch of HEAD with its full
   history, of the frozen base and of the tags. No working-tree file, `.venv`
   or `.tools` is inherited; `VIRTUAL_ENV` and `MALHA_TESSERACT_CMD` are
   removed from the environment.
2. `bash scripts/bootstrap.sh --with-tesseract` in the clone.
3. `scripts/ci_validate.py run --tier $(CI_TIER)` in the clone, once, with
   `--tmpdir` set to a directory of this run, so the steps share no temporary
   name and no pytest base directory with another clone on the machine.

Nothing is rerun and no two runs are merged. Cooperating fresh validations on
one machine exclude one another with a process-lifetime flock, and a second
writer in the source checkout is refused before cloning. The outer run writes
a manifest and an fsynced JSONL progress journal in its durable run directory;
the inner validation writes its own step journal beside its logs, and the
receipt is written by atomic rename. A run directory whose lock is free and
whose journal has no terminal row is interrupted evidence, never a partial
pass. `scripts/fresh_clone_receipt.py harvest` classifies those directories
and can copy a finished inner receipt only as explicitly uncounted harvest
evidence.

`results/ci/validation_receipt.json` is the file step 3 wrote, byte for byte;
`results/ci/fresh_clone_run.json` records the invocation: commit, frozen base,
the two steps with their exit codes, the hash of the receipt and privacy-
preserving before/after source-tree state. Both are written only when the
clone's contents equal HEAD's outside `results/ci/` and that source state did
not move during the run. `make fresh-receipt-check` holds the record against
the receipt (same bytes, same commit, one validation invocation, bootstrap
exit 0); `tests/test_fresh_clone_receipt.py` does the same in `make validate`
whenever a record is committed. Whether the receipt is green and current is
still `make ci-receipt-check`.

`FROZEN_BASE=<ref>` adds one base to the frozen gate's committed list (D111; the
default is the list alone) and `FRESH_WORKDIR=<dir>` chooses
the parent of the run's durable directory (default: the ignored
`results/generated/fresh_receipt/runs/`). On a machine whose default disk is
shared with other jobs, point `FRESH_WORKDIR` at a disk with room: the clone
carries full history, an environment and Tesseract. The machine-wide lock file
defaults to `/tmp/malha-fresh-validation.lock` and can be directed with
`MALHA_FRESH_VALIDATION_LOCK`; it excludes cooperating writers, and does not
ration CPU or stop a writer that bypasses it.

On a machine shared with other jobs, Tesseract's OpenMP threads contend with
them and a single page can take minutes. `OMP_THREAD_LIMIT=1 make fresh-receipt`
passes the limit to the clone; the record (`thread_settings_from_caller`) and
the receipt (`omp_thread_limit`) say that it was set. The scan tests and the
pool sample compare regenerated world hashes with the committed ones, so a
limit that moved the OCR output would be a failing step.

Three defects were fixed with it, each with a test in
`tests/test_fresh_clone_receipt.py`:

- `scripts/v3_overlay_harness.py generate --check` creates the ignored parent
  of its scratch pool instead of requiring it.
- `dirty()` in `scripts/ci_validate.py` read `git status --porcelain` through a
  helper that strips its output, so a first line beginning with a space lost
  one character of its path. A lone change under `results/ci/` was then counted
  as a change outside it (a red receipt, never a false green).
- `scripts/package_arxiv.py` wrote, by default, to one fixed name in `/tmp`
  that every clone on a machine shares. The default is now under the clone's
  ignored `results/generated/arxiv/` (D106; this lane had chosen `dist/`, and
  the integration kept one of the two). `make arxiv-check` always passed its own path and is
  unchanged.

`ci_validate.py run` records in the receipt whether `--tmpdir` was used
(`tmpdir`). The hosted jobs do not pass it; each has its own machine.

## What the wave-3 verifier found, and what changed

The verifier's report on `hillclimb/w3-integrated-malha` listed these as not
blocking. Each is taken up here.

- `make paper-preflight-check` failed at the wave-3 head: the committed report
  listed paper files as changed since the release indexes' commit, from before
  the indexes were rebuilt. No tier ran the check and no test compared the row.
  The report is regenerated. `make paper-preflight-check` is now a step of the
  `full` tier, and `tests/test_paper_preflight.py` compares every static row of
  the committed report with the tree, without TeX, so `make validate` and both
  hosted jobs catch a stale row. The new test failed on the old report before
  it was regenerated.
- `make ci-receipt-check` failed at the wave-3 head: the only committed receipt
  was the red one of an earlier lane commit. The hosted run at the wave-3 head
  was green (re-read through the API from this branch; that receipt is about
  the wave-3 tree and is not committed here). The receipts under `results/ci/`
  on this branch are replaced by the procedure above; `make ci-receipt-check-all`
  says whether that holds at the commit you are reading.
- The integration report's statement that every preflight check holds was the
  script's own wording for a report made of passes and observations with no
  failure. The script now prints the three counts separately.
- `arxiv-check` was verified only locally. The second job now runs it.
- The hosted frozen gate compares with `origin/v22-exploratory-snapshot`, the
  default. `make frozen-gate` fails on any frozen or sealed path whose content
  at HEAD differs from the base, including a path the base lacks, so a pass
  against the older snapshot says those files are what they were there. It does
  not look at commits in between. A gate against the previous integrated head
  is `make frozen-gate BASE=<ref>` or `ci_validate.py run --frozen-base <ref>`;
  the receipt records which base was used.
  Since D111 this is no longer the case: see "The base of the frozen gate"
  below.

## The base of the frozen gate (D111)

Until wave 6 the `frozen_gate` step of both hosted jobs compared with
`origin/v22-exploratory-snapshot`, because the workflow passed no base and that
was the default. Two verifier reports listed it. The step now runs
`scripts/frozen_base.py gate`, which reads
`results/provenance/frozen_bases.json`: the snapshot and every integrated head,
by commit id, oldest first. The last entry is the previous integrated head.

| the gate requires | before D111 |
|---|---|
| every listed commit is in the clone and an ancestor of HEAD | an absent base was a step not run (`ci_validate.py`) or a skip with exit 0 (`release_gate.py frozen`) |
| frozen files and sealed inputs identical to every listed commit, the snapshot included | identical to one ref, the snapshot unless one was passed |
| no commit after the previous integrated head touches a gated path | not looked at: a change put back later passed |
| the record does not end before an integrated head that the clone's refs show in HEAD's history | no record |
| `BASE=<ref>` / `--frozen-base <ref>` adds a base | replaced the default |

The paths are `FROZEN_PATHS` and `SEALED_PATHS` of `scripts/release_gate.py`;
`tests/test_frozen_base.py` fails if the list loses one it held at D111. The
receipt's `frozen_base` names the previous integrated head (`ref`, `commit`,
`role`), the record and its hash, and the whole chain.

After an integration, the first commit built on the new head appends it:

```bash
uv run python scripts/frozen_base.py advance --ref origin/hillclimb/w<N>-integrated-malha
```

What this does not show. The staleness rule reads the clone's refs: both hosted
jobs fetch every branch, a `make fresh-receipt` clone fetches none and can show
nothing there. The gate compares file contents at HEAD with each listed commit
and looks at the commits after the last one; it does not walk the commits
between two older entries. The record's commit ids were read from the remote
branches when each was appended; that a listed commit was the pushed head of
its wave is checked against the remote branch only where a clone holds it.

## Receipts of earlier waves

The receipts named above are a slot: the last closing run wrote them. The
receipts of an earlier integrated head are kept, unchanged, under
`results/ci/<wave>/`, and its closing record `results/ci/<WAVE>_CLOSING.md` is
rendered against the commit those receipts were run on, not against HEAD
(D112). A record's verdict is therefore a fact about that commit. It does not
say whether the tree it is read in validates; `make ci-receipt-check-all` does.
`results/ci/README.md` is generated and says, for each wave, what state it is
in and how to read its verdict: an absent receipt is reported as absent,
neither as a failed run nor as a pass. `make ci-archive-check` re-renders it
and compares every archived file with the blob history has;
`make ci-archive-status` prints which wave the slot holds at HEAD. The check is
in the test suite (`tests/test_receipt_archive.py`) and is no step of a tier.

A wave that committed no closing run has no receipts and no record, and gets
neither afterwards. Wave 6 is that case (D130, D134). The same generated file
lists it under the state `not_closed_no_closing_run`, labelled retrospective:
what the tree of its integrated head held, and what the hosted run of its
pushed head recorded, read later by commit id and stored under
`results/ci/w6/final_push/` with the time of the reading. It is not a closing
record and no state is derived from it. `make ci-archive-check` fails if a
record or a receipt is added to that wave afterwards.

## The run of the last pushed commit

The closing order ends with commits that change `results/ci/` only, so the
receipts in the slot name an earlier commit than the last one pushed, and the
workflow run that the last push starts is in no file of that commit: it
begins after the push. `results/ci/final_head_evidence.py` (D145) stores that
run for a wave whose last commit and run id are pinned in the script:
`make ci-final-head` reads the run, the uploaded receipts and the remote head
of the branch once, and writes everything or nothing under
`results/ci/final_head/<wave>/` (the directory `results/ci/<wave>/` is the
archive's and does not exist while a wave is open). It refuses a run of another commit or branch, a branch
that has moved, a run, job or receipt that is not green, an artifact whose
bytes are not the digest the API gives, and a receipt that does not agree
with the slot receipt of the same tier on contents, steps, tests collected
and frozen base. `make ci-final-head-check` repeats those rules from the
stored files and from git objects of the pinned commits, with no network;
`results/ci/final_head/<wave>/FINAL_HEAD_EVIDENCE.md` is its rendering. The check is in
the test suite (`tests/test_final_head_evidence.py`) and, since D157, is the
last step of the `extended` tier, so both hosted jobs run it and a receipt
names it. The stored run is reported beside the closing record: it is not a
receipt of the wave, the record is not rendered from it, and it does not
archive the wave.

What the step holds for a wave after the first stored one (D157). A pin can
be in the script before its run is stored: `make ci-final-head-check` then
prints the wave as `pending`, says the run is not stored, checks the pinned
commit and the slot at it from git, and exits 0 only while
`results/ci/receipt_index.py` does not hold the wave as archived
(`STRICT=1` fails while pending too). Once the wave is archived the same
command fails until the run is stored, and an archived wave from wave 8 on
that has no pin fails as well: a wave is not archived without the run of its
pushed head. The pinned commit must be the one the archive table and
`results/provenance/frozen_bases.json` name for the wave where they name
one, and the copies under `results/ci/<wave>/` must be the stored bytes.
This part reads the tree it runs in and is in no stored file; the stored
evidence stays a statement about the pinned commits. A pending line is not
evidence. `make ci-final-head-dry-run FINAL_HEAD_WAVE=<wave>` makes the
requests of `make ci-final-head` and applies its rules, prints what would be
stored, and writes nothing.

A tier that gains a step leaves the receipts in the slot one step short
until the next closing run replaces them. `tests/test_ci_validate.py` holds
each committed receipt to the step list `scripts/ci_validate.py` had at the
commit the receipt names, and to the list of this tree when the receipt is
about this tree's contents; whether a receipt is current is still
`make ci-receipt-check`, which compares contents and is unchanged.

Order for the integration that archives a wave: `make ci-final-head-dry-run
FINAL_HEAD_WAVE=<wave>`, then `make ci-final-head FINAL_HEAD_WAVE=<wave>`
(one observation, all or nothing), commit `results/ci/final_head/<wave>/`,
archive the wave with byte copies of the observation and receipts as wave 8
was, then `make ci-final-head-check`.

## The test tier on the last commit itself (D168)

A green receipt in the slot is a run of the commit it names. The closing
order then adds commits that change `results/ci/` only, and every closing
gate compares the content hash without that directory. The suite reads
files under it, so the hash being equal does not make the last commit
green: the wave-10 pushed head `4a2db80b6` passed every closing gate and
its own hosted run is red. `results/ci/final_head_tests.py` holds one rule:
the test tier of a commit is known from a run that names that commit.

| when | command | what it does |
|---|---|---|
| after the last commit of the closing order | `make final-head-tests-run` | the whole suite at a tree that is HEAD in every path; a row in `<git dir>/final-head-tests/<commit>.jsonl`; exit 0 green, 1 red, 2 refused |
| after the hosted run of the pushed head ends | `make final-head-tests-observe` | the same kind of row from the run and its uploaded receipts (needs `GITHUB_TOKEN`; 3 while the run has not ended) |
| inside `make closure-verify`, before it | `make evidence-atomicity-gate` (D178) | exit 0 only when each receipt at HEAD names HEAD or an ancestor of it, states the hash of the commit it names, and every commit after that commit has one parent and changes only the files the closing order writes; read from the objects of HEAD |
| inside `make closure-verify` | `make final-head-tests-gate` | exit 0 only when the last full row of exactly HEAD is green, the tree is HEAD, and the run collected what the slot receipts about these contents collected |
| when a wave whose pushed head ran red is archived | `make final-head-tests-dry-run`, `make final-head-tests` (`FINAL_HEAD_WAVE=<wave>`) | stores the pinned red run and its receipts once, all or nothing, under `results/ci/final_head_tests/<wave>/`; refuses a green run, which is D145's |
| every hosted tier | `make ci-final-head-check` (second command), `make final-head-tests-check` | each archived wave from wave 8 on is green and stored by D145 with receipts of the pinned commit itself, or red, stored and named in a decision entry; never both, never neither |

The rows of the first two commands are in the git directory and in no
tree: a row about a commit cannot be in that commit. They gate the clone
that closes the head. The evidence a later reader holds is the stored
hosted run of the pushed head, green under `results/ci/final_head/` or red
under `results/ci/final_head_tests/`. A red pin that is not stored is
`pending` while its wave is open and fails once the wave is archived. A
pending line is not evidence. A row of a selection of tests, or of another
command than the `test` step's, is recorded and never opens the gate.

### Reading local rows from outside the clone (D192)

The wave-12 verifier noted that the local rows can be read by nobody but
the owner of the clone that made them. `results/ci/final_head_export.py`
gives them a way out and leaves the gate as it is.

| who | command | what it does |
|---|---|---|
| the clone that ran the suite | `make final-head-export` (`COMMIT=`, `OUT=`, `SAID_BY=`) | the rows file byte for byte and the id and outcome of every case of the JUnit report, as one file outside the tree; parameter text of an id is replaced by a hash of it |
| anyone with a clone that holds the commit | `make final-head-export-verify BUNDLE=<file>` (`COLLECTED=<file>`) | recomputes from the file and git what can be recomputed without running a test; writes nothing; exit 0 consistent and green, 1 consistent and red, 2 not consistent, 3 the commit is not in the clone |
| a later commit | `make final-head-export-store BUNDLE=<file>` | copies a consistent bundle to `results/ci/final_head_local/<commit>/<16 hex>.json`, once; only rows of HEAD or of an ancestor |
| any clone | `make final-head-local-check` | each stored file is the bytes its name hashes, is consistent, was added by a strict descendant of its commit and was never modified or removed |
| any clone | `make final-head-export-rehearsal-check` | the import and the tracked path of every stored bundle, run again in scratch clones with one changed copy or step per rule, give `results/ci/final_head_local/REHEARSAL.json` |

A consistent bundle fits its commit in every part that can be recomputed.
It does not show that the run took place: a local row is a statement by
whoever ran the suite, and `verify` prints that each time. A stored bundle
is about an ancestor of the commit that carries it and says nothing about
that commit. `make final-head-tests-gate` reads the git directory of its
own clone and neither the store nor a bundle; no command above writes a
row. The six Makefile targets are in no aggregate gate; `tests/test_final_head_export.py`
holds the committed store.

### Handing a closed wave over (D203, D217)

Two things about a closed head need a later commit: its slot is archived before the
next wave has a record (D190), and the rows about it are stored (D192).
`results/ci/slot_handover.py` does neither in the tree.

- `make slot-handover-plan` prints the steps in the order they are committed, which of
  them hold in the tree read, the entry for `receipt_index.ARCHIVE` as git gives it, and
  the bundles that were named and are held by no file. It writes nothing.
- `make slot-handover-rehearsal` walks the archive in scratch clones at the pushed head,
  with each wrong order, exercises the hosted-row byte-copy path with a fixture marked as
  one, and writes `results/ci/slot_handover/<wave>/` (wave 13 keeps the two files written
  before the record became wave-specific); `-check` reruns it.
- `make final-head-carry-out BUNDLE=<file>` puts a bundle under
  `refs/malha/final-head-local/` of the clone, so it can be pushed with no commit and no
  branch moved; `make final-head-carry-in FETCH=1` fetches such refs from origin without
  moving a branch and reads them, and `STORE=1` stores every consistent one. A ref is
  transport, not evidence: the tracked store is the durable hand-over, and a bundle still
  does not show that the run it reports took place.

The local rows of the wave-13 head were in two git directories that were removed before
a commit stored them; the generated note under `results/ci/slot_handover/` names them.
What is stored for that head is its hosted run, read again through the API. None of the
five targets is in an aggregate gate.

### Transport pins and local-row tracking (D227, D238)

A ref under `refs/malha/final-head-local/` is mutable transport even when its
name is derived from a commit and a bundle hash. `make final-head-transport-observe`
binds one remote advertisement to immutable object ids and bundle digests without
moving a branch or ref, `make final-head-transport-pin` stores that observation
under the hash of its own bytes and regenerates the owned closure-scope rendering
in the same cascade, and `make final-head-transport-check` holds the pin directory
append-only, requires that rendering current, and detects movement or disappearance
across pins. Malformed, inconsistent and red rows stay rows. The pin proves what
was observed; it cannot prove that a host never moved a ref and later restored it.

`make final-head-export-tracking-check` reruns the append-only bundle-store and
transport-pin checks, then holds
`results/ci/final_head_export_tracking/W16_EXPORT_TRACKING.json` and its Markdown
rendering current. It counts local and hosted rows separately. At D238 the
wave-16 tracked exact-head bundle was hosted-only: the original local row was
not present to the lane and was not reconstructed, so the record said the
verifier finding was open. The generated record, not this paragraph, is the
current state. `REQUIRE_LOCAL=1` turns that evidence requirement into a
refusing gate. The ordinary check passes when this negative state is accurately
and visibly tracked; it does not mean the missing local row exists.

D307 adds committed provenance-recovery inputs under
`results/ci/final_head_export_tracking/provenance/`: redacted contemporaneous
witness excerpts and one machine-local recovery scan. They let the tracking
record close the recovery question as non-evidence while keeping exact-head
local evidence absent. They are not row bytes, do not prove that any run took
place, and do not make `REQUIRE_LOCAL=1` pass.

## Reading a skip count (D127)

Two receipts of one content hash can record different numbers of skipped
tests. The number alone is not comparable. `scripts/skip_reconciliation.py`
declares every place under `tests/` that can skip, each with a cause, and
each cause with what it depends on:

| Axis | A skip under it depends on | May differ between receipts of one content hash |
|---|---|---|
| `content` | a tracked file the content hash covers | no |
| `ci_layer` | a file under `results/ci/` | yes |
| `clone` | which commits, tags and objects the clone fetched | yes |
| `machine` | a tool installed on the machine | yes |

`make skip-reconcile-check` (also in the test suite) fails on a skip site
without a declared cause, on a receipt skip no declared site explains, on a
difference under the `content` axis, on a receipt that git contradicts, and
on a stale rendering. `make skip-explain RECEIPTS="a.json b.json"` prints
the same reading for any receipts. `results/ci/SKIP_RECONCILIATION.md` is
the rendering for the archived receipts, with the wave-5 local and hosted
difference test by test. A skip is still a check that did not run.

`scripts/skip_profile.py` (D158) adds two things. It follows each declared
site to the tests it can stop, and `make skip-profile-check` (also in the
test suite) fails on a recorded skip of a test its site does not reach.
And `make skip-profile-replay COMMIT=<sha>` builds the three kinds of clone
of one commit from the objects of the repository (the local fresh clone,
the hosted checkout, an ordinary `git clone`), asks each what its object
store holds, and runs only the tests reached by the sites of
`closure_object_not_fetched`. `results/ci/skip_profile/README.md` is the
rendering, with the receipts run on the replayed commit beside the profile
that stands for their clone. It is not a validation run, the hosted jobs
are not rerun, and the other clone-axis causes are not replayed. The rendering
names each archived receipt by its path, so archiving a wave whose commit
was replayed adds its rows: run `make skip-profile-render` after the archive
step, or the gate reports the rendering as stale. It does not list the three
receipts of the top-level slot (D175). The closing order replaces them in
step `commit_receipts`, after the run they record; while the rendering
listed them it was stale at the head the order closed, and the suite failed
there with green receipts of the commit before (wave-10 verifier, B1).

A receipt is about the tree without `results/ci/`, so the commits that close
a wave leave it valid. A test that reads `results/ci/` is not covered by
that: its result can differ between the receipt commit and the closed head.
`make final-head-tier-plan` lists the test files that can read the
directory, selected by text, with the paths changed since the receipt
commit; `make final-head-tier` runs only those files. It is a command for
the moment between `release_close` and the push. It writes nothing, is no
receipt, can miss a path assembled at run time, and says nothing about the
tests it did not select; the hosted run of the pushed head is the evidence
(`make ci-final-head-check`, D157).

The rendering lists the archived receipts and not the top-level slot (D166).
As first written it listed the slot too. The closing order rewrites the slot
after the receipts of a head are written, the rows of the slot dropped out,
and the wave-10 head was pushed with the file stale: its suite failed on the
two tests that compare the file, in the hosted run of that head and in the
independent verifier's clone, while the receipts, which are of the commit
before, were green. The gate still reads the slot: a slot receipt run on a
replayed commit is held to the record. `make closure-verify` now runs
`make skip-profile-check` at the closed head. That is one file, not a suite:
no step of the closing order runs the tests at the head it pushes, and the
hosted run of that head is still what says whether they pass (D157).

## Limits

- A receipt is about a tree, not a commit: `check` accepts a receipt written at
  an ancestor whose files outside `results/ci/` are identical, and nothing else.
- `results/ci/github_observation.json` is what the API returned when it was
  written. Runs started later are not in it.
  The run a closing push starts is one of those; it is read afterwards into
  `results/ci/<wave>/final_push_observation.json` and reported beside the
  record, never merged into it.
- The hosted TeX job reproduces the package hash and the preflight report only
  while Ubuntu 22.04 runners exist and the distribution's TeX packages stay at
  the versions the receipt's job log lists. When either changes the job goes
  red and the manifest and report have to be rebuilt on the new TeX, by a
  decision entry.
- Neither hosted job has `tectonic`; `make arxiv-check` uses it when present,
  so the tectonic page-count comparison is local only.
- The fresh-clone receipt is fresh in its files, not in its machine: `uv`,
  `git`, TeX and poppler are the machine's, and `uv` reads its shared download
  cache. The clone is made from the local object store, not from GitHub; that
  the pushed branch has the same commit is what the hosted jobs show.
- `make repro-pool` is a sample of the pool. `make repro-pool-full`, the
  overlay, false-positive and seed-521 `--check` targets, and every
  provider-backed arm are in no tier.
- The hosted runners resolve `.python-version` to the interpreter they find;
  each receipt records which (`tools.python`).
- The lane wrote no decision entry, so that its hosted receipts stayed about
  its own tree. The integration wrote it: `docs/DECISIONS.md` D090, with the
  reversal clause. D080 is the entry for the receipt mechanism.
