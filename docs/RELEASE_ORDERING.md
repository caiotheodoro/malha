# Closing a release head: the order, and what each step may name

`docs/DECISIONS.md` D107, and D113 for which command decides what. The script is
`scripts/release_ordering.py`; its tests are `tests/test_release_ordering.py`. No
count, size or digest is typed here: they are in the generated files this page names.

## Which command decides what

D113. Before it, `make hf-fresh` printed `STALE` and failed at a head that
`make release-order` called `CLOSED`, and both were right about different questions.
One of them had to be named the verdict and the other made unable to contradict it.

| question | command | exit 0 means | it does not mean |
|---|---|---|---|
| **Is HEAD a release head?** (the verdict, and the only one) | `make release-order` | `closed`: every layer holds at this commit | that anything is on the hub |
| Is the committed closure record about HEAD? | `make release-closure-check` | `closed`, and `results/ci/RELEASE_CLOSURE.json` is about these contents | that the remotes are as the dry run found them |
| Do the committed indexes describe the source of HEAD? | `make hf-fresh` | `CURRENT`: both indexes name one commit, no source path differs from it, the preflight quotes it | that the cross-gzip receipt or the CI receipts hold: it lists their paths and does not check them |
| May this machine upload? | `make hf-publish` | an upload happened and `release/hf-v2.2/UPLOAD_RECEIPT.json` says so | exit 3 is not a failure of the head: it is a closed head on a machine without a credential |

Rules that follow, each held by a test named `test_negative_control_*` or one beside
them in `tests/test_release_ordering.py`:

- `make hf-fresh` is computed from the reading of the tree that gives the verdict. It
  says `STALE` when a source path changed since the indexes' commit, which is exactly
  when the verdict is `stale`, or when the preflight quotes another commit. It says
  `BROKEN` exactly when the verdict does. It never says `STALE` because of a path of a
  layer that is committed after the index.
- So the two cannot disagree in the direction that misled: a `closed` head is always
  `CURRENT`. The converse is false on purpose. `CURRENT` with a red CI receipt is an
  `open` head, and `make hf-fresh` prints the verdict and its next command under its
  own answer.
- D095's first reading of the question (HEAD is the indexes' commit plus `release/`
  and the preflight, nothing else) is still computed and printed beside the answer.
  It is true between steps 2 and 3 of the runbook and false at every closed head. It
  is labelled as not a verdict; `make hf-fresh HF_FRESH_FLAGS=--strict` exits by it
  for anyone who wants the old exit code.
- An upload starts from a closed head only. `--allow-stale`, which skips the closure
  check, is accepted together with `--dry-run` and refused without it. A credential
  on the machine does not change what is refused.
- `make release-order`, `make hf-fresh` and `make hf-publish` each print whether an
  upload receipt is committed and whether this machine holds a Hugging Face
  credential, with the name of where it would come from and never its value. No
  command here treats an absent credential as a pass. Whether the machine that
  closed a head held one is the `credentials_present` field of the dry run in
  `results/ci/RELEASE_CLOSURE.json`.

What was left by D113, and what D129 did about it. `scripts/build_hf_artifacts.py
publish --allow-stale`, called by hand with a token, bypassed the closure check,
because the builder is one of the scripts whose hash the cross-gzip receipt names and
D113 did not edit it. D129 edits it in a source commit: the builder's `publish` and
its `upload --execute` on the command line ask `check` of
`scripts/release_ordering.py` as the last thing before an upload, with or without
`--allow-stale` (`test_no_command_uploads_from_a_head_that_is_not_closed`). A dry run
is not gated. `scripts/build_hf_artifacts.py fresh` still exists with D095's first
reading; no Makefile target or workflow runs it or the builder's `publish` (tested).
What remains outside any check: a person who runs the pinned CLI by hand, or calls
`cmd_upload` from Python, is not stopped by anything in this repository.

## The problem this closes

Six kinds of committed file are written *about* a commit and so cannot be part of it
(the closure record is the sixth and sits in the last layer; the offline proof became
a layer in D156):

| layer | paths | written by | may name |
|---|---|---|---|
| index | `release/` | `make release-refresh` | the source commit |
| preflight | `paper/arxiv/PREFLIGHT.json`, `docs/PAPER_PREFLIGHT.md` | `make paper-preflight` | the source commit, as each index quotes it |
| cross_gzip | `results/release/hf_cross_gzip.json`, `docs/HF_CROSS_GZIP.md` | `make hf-cross-gzip` | the source commit and the hashes of the builder scripts |
| offline_proof | `results/release/hf_offline_proof.json`, `docs/HF_OFFLINE_PROOF.md` | `make hf-offline-proof` | the source commit and the hashes of the builder scripts |
| ci | `results/ci/` | `make ci-receipt`, `make ci-fetch`, `make release-close` | the hash of the tree without `results/ci/` |

Every other tracked path is *source*, with one exactly named kind of exception. The
owner/publication evidence files listed as `PROOF_DOWNSTREAM` in
`scripts/release_ordering.py` are *release-derived evidence*: they are renderings or
bindings of the release/proof evidence, are regenerated after the proof layer and
before the CI receipts, and are checked by their own byte gates. They are not a D107
layer, because no closure receipt is what writes them, and they are not source,
because treating their regeneration as source movement makes the order circular.
`make release-order` reports them separately as release-derived evidence. They are
outside `results/ci/`, so the CI content hash and the closure record still cover
them: moving one after the receipts reopens the `ci` layer even though it never
makes the index `stale`. This exception is closed. The lane-tier probe and its
renderings are not in it; they remain source evidence and must be current before
the source commit is chosen.

Apart from that named exception, every other tracked path is *source*. D098 recorded
that at the wave-4 head no two of
the checks on these files held together: `make hf-fresh` (D095) counts every path
outside `release/` and the preflight, so the cross-gzip receipt and the CI receipts,
which must be committed after the index, made the index read as stale; and
`make hf-publish` then needed `--allow-stale`, which checks nothing about the head.
D113 changed both ends of that sentence (above).

The rule that removes the circle: **a layer file names the source commit, or a hash of
the tree without its own layer and the ones after it; it never names the commit that
carries it.** Then every check is a comparison of contents, and all of them can hold
at one commit. `make release-order` says whether they do:

| verdict | meaning | what to do |
|---|---|---|
| `closed` | both indexes name one commit S that HEAD descends from; HEAD differs from S only in layer paths and the exactly named release-derived evidence paths; the preflight quotes S; the cross-gzip receipt was measured from S with the builders HEAD has; the three CI receipts are green and about the contents of HEAD | step 5, then publish |
| `open` | no source path changed since S, and a layer does not hold | run the command printed after `next:` |
| `stale` | a source path changed since S | start again at step 1 |
| `broken` | the indexes name different commits, or a commit that is not in the history of HEAD (a shallow clone reads as this) | step 1, in a full clone |

The order is not enforced by looking at commit dates. It is enforced by what each
check reads: rebuild a layer and the receipts written after it are about other
contents, so they stop holding until they are redone
(`test_redoing_a_layer_reopens_the_receipts_written_after_it`).

## The diagnosis (D370)

A bare `stale` or `open` is not precise enough to act on, and the imprecision has a
cost: a reader can believe that a green validation run — hosted or local, of this
head or of any other — somehow credits the receipt slot. It does not. Since D370 the
verdict carries a machine-generated `diagnosis` block, printed under it and written
into the `--json` output, derived from the same reading of the tree as the verdict so
the two cannot disagree:

- **the verdict basis** in the closing order's own terms: `source_movement`,
  `layer_open:<name>`, `uncommitted_paths`, `index_broken` or `all_layers_hold`;
- **which failures are derivative.** At a `stale` head every layer was measured
  against the source commit the tree has left, so each is re-evaluated after the
  index is refreshed and repairing one before the refresh repairs nothing. At an
  `open` head only the first open layer is actionable, because redoing it changes
  what the later layers are about;
- **the ordered repair sequence** from the current state — a suffix of the closing
  order, never a reordering — with what each step does and what it does not do. The
  non-effects are machine-fixed strings: a repair sequence entry that drops or
  rewrites them fails `diagnosis_shape_problems`, which `make release-order-check`
  (the invariants) runs on every branch;
- **the slot machine's own row for each CI receipt** (`receipt_status_payload` of
  `scripts/ci_validate.py`), so the ordering verdict and `make ci-receipt-check`
  classify the same bytes the same way. Bytes that are byte-identical to a stored
  or archived receipt, or whose run predates the last archived wave, are named as
  what they are: they can never become current — no index refresh, no green
  validation run and no edit credits them; they are replaced only by the receipts
  of a fresh open-wave run written at this tree.

The ci step's non-effect is the answer to the verifier finding this precision work
continues: green validation evidence never transfers stored or archived bytes into
the slot and never credits it, and repairing the layer does not by itself close the
ordering or make a release or wave claim.

## Runbook

Each step is one commit that touches only the paths named. Run `make release-order`
between steps; it prints the next command.

0. **Source.** Commit everything that is not in the table above: code, text, decision
   entry, and what a decision entry regenerates (`scripts/provenance_consistency.py
   build`, the PDFs, `make arxiv-package`). The provenance/PDF/arXiv-manifest part has
   its own byte order: once the provenance outputs are current and committed,
   `uv run python scripts/arxiv_manifest_fixedpoint.py refresh` rebuilds the two PDFs
   and then the independent arXiv package manifest; those downstream bytes are the next
   source commit, and `uv run python scripts/arxiv_manifest_fixedpoint.py build-report`
   records the mutation rehearsal. The lane-tier evidence is source evidence in the
   same sense: when a row or entry program changes, refresh the probe/build products
   as `make lane-check-tier-check` directs and commit them before choosing S. If
   `docs/LANE_CHECK_TIER.md` or `results/lane_check_tier/PROBE.json` lands after S,
   the verdict is correctly `stale` and the order starts again here; those files are
   not release-derived evidence. `make lint`, the privacy gate and the provenance gate pass; the
   test suite may fail here only in tests that read a layer file steps 1 to 3 rewrite
   (a new decision entry, for one, makes the committed preflight's decision-range row
   stale), and step 4 is where the whole suite is run and recorded. Push: the upload
   plan blocks on a source commit that no branch or tag of the public source repository
   reaches. Call the last source commit S.
1. **Index.** `make release-refresh` at S. The target first runs the static
   lane-check-tier gate and refuses to choose S while that generated source evidence
   is stale; repair that evidence back at step 0 rather than indexing around it.
   Commit `release/` alone.
2. **Preflight.** `make paper-preflight` (needs TeX). Commit the two preflight files.
3. **Cross-gzip receipt.** `make hf-cross-gzip`. Commit the receipt and its note.

   3b. **Offline proof (D156).** `make hf-offline-proof`. Commit the receipt and its
   note. It builds the folder twice from S, audits it against git without the
   builder's `verify`, replays the dry run and runs the stale-state rows; it uploads
   nothing and reads no token. The layer holds when the package section was measured
   from S, the audited folder was found identical to the committed index, and the
   receipt's own check passes with the builders HEAD has. The later steps keep their
   numbers.

   3c. **Release-derived evidence (not a D107 layer).** Run
   `make publication-evidence-package` and `make owner-decision-dossier`, then commit
   the generated owner/publication evidence files named in `PROOF_DOWNSTREAM`.
   This ordering is required because their contents are outside `results/ci/` and
   therefore inside the content hash the step-4 receipts name. Their own byte gates
   decide whether they are current; `make release-order` reports their paths
   separately and never mistakes them for source movement. Do not put lane-tier
   probe files in this step: they are source evidence and belong to step 0.
4. **CI receipts.** Push. `make ci-receipt CI_TIER=full` on a machine with TeX (in the
   fixed-point order this is `make fresh-receipt CI_TIER=full` at the exact pushed-head
   entry); wait for both jobs of the workflow at the pushed head; `make ci-fetch`.
   Since D272 the fetch is exact and transactional: one completed successful run of
   `.github/workflows/repro.yml` at the exact local HEAD must supply both
   commit-suffixed artifacts, `fresh-clone` for the extended tier and
   `fresh-clone-tex` for the full tier; each API artifact zip digest
   must match the downloaded zip bytes; each extracted receipt must be green, clean, for
   that commit and for this content hash; and every download and validation succeeds
   before any slot byte is written. Only absent, stale or moved slot bytes are replaced;
   current red evidence is never overwritten, and no hosted artifact writes the local
   receipt. Commit `results/ci/` alone (`docs/CI-COVERAGE.md`, "Closing a branch head").
   `make release-order` now says `closed`.
5. **Closure record.** `make release-close`. It rebuilds the folder from S with S's own
   builder, requires it to equal the committed index byte for byte (D079), reads the
   dataset repository and the source repository without a token, runs the planned
   commands through the pinned CLI against an endpoint where nothing listens, and
   stops. It uploads nothing, with or without credentials, and it plans into a scratch
   copy of the index under `dist/`, so no committed file is rewritten and the receipts
   of step 4 stay current. It writes `results/ci/RELEASE_CLOSURE.json` and its
   rendering `results/ci/RELEASE_CLOSURE.md`. Commit those two and push.
   `make release-closure-check` passes at that commit, and at any later commit with
   the same contents outside `results/ci/` and the files of step 6.
6. **Publish (needs a credential; not done here).** `make hf-publish` refuses a head
   that `make release-closure-check` does not pass, then does what D095 describes.
   With a token it writes `release/hf-v2.2/UPLOAD_RECEIPT.json` and rewrites the plan
   and the remote listing from what the hub says afterwards. Commit those files
   alone. They are under `release/`, which the CI receipts cover; a commit that
   changes only those four files after the receipts were written is read as the
   record of a publish and leaves the head `closed` and the closure record current
   (`test_a_publish_record_after_the_receipts_keeps_them_and_any_other_path_does_not`).
   `make ci-receipt-check` itself is not relaxed and reports the receipts stale at
   that commit.

Steps 2 and 3 do not read each other and may be swapped. Nothing else may.

### Step 6, command by command (D129)

For the person with the token. Every command is run from the repository root at the
closed head. Nothing in steps a to d writes to a remote.

a. `make release-order` and `make release-closure-check`: both exit 0. If not, the
   head is not a release head and the output names the next command of the runbook.
b. `make hf-offline-proof-check` and `make hf-cross-gzip-check`: both exit 0, so the
   two receipts are about the builder scripts of this head.
c. `make hf-remote-compare`: reads the dataset repository and the source repository
   again, without a token. Exit 0: both are as `release/hf-v2.2/UPLOAD_PLAN.json`
   recorded them. Exit 1: something moved, and the output says what; the publish
   observes again in any case and refuses what the plan refuses, so this is a reason
   to read the difference first, not a failure of the head. Exit 2: a remote could
   not be read, or the listing did not pass its own check; run it again.
d. The two states no check can tell apart (`docs/HF_OFFLINE_PROOF.md`, "Not
   caught"), by eye on the dataset page: the file count of the page equals `n_files`
   of `release/hf-v2.2/REMOTE_STATE.json`; and, if a tag `v2.1` exists, its revision
   is the v2.1 state.
e. `export HF_TOKEN=...` (write access to the dataset repository the plan names), or
   log in once with the pinned CLI the plan names. The token is read by the CLI only;
   no file of this repository stores it.
f. `make hf-publish HF_PUBLISH_FLAGS=--dry-run`: the rehearsal. It rebuilds the folder
   from the index's commit, compares it with the committed index, reads both remotes
   and prints the plan. Exit 0 and "Blockers: None found" in
   `release/hf-v2.2/UPLOAD_PLAN.md`, or stop here.
g. `make hf-publish`. Exit 0 only with `release/hf-v2.2/UPLOAD_RECEIPT.json` saying
   `uploaded`. Exit 3: no credential was found; nothing was written.
h. Audit the copy that came back, with code that is not the builder's:
   the two commands under "With a credential" in `docs/HF_OFFLINE_PROOF.md`.
i. `git add release/hf-v2.2 && git commit`, those files alone, and push. `make
   release-order` still says `closed`. Only now may prose say the folder is on the
   hub; `make release-order-check` fails on such a sentence without the receipt.

If a command stops, the list "If the run stops" in `docs/HF_OFFLINE_PROOF.md` gives
the state of the remote and the next command for each message. No step deletes a
remote path, and a rerun after a half-finished upload continues.

### The same order as one resumable command (D133)

The wave-6 and wave-7 integrated heads were pushed with steps 1 to 3 walked and
steps 4 and 5 not. `results/ci/closure_runbook.py` is the runbook above as a program,
so that the closing sequence is one command that can be interrupted and called again.
It adds no check and relaxes none: each step is "done" when the scripts above say so,
the verdict is still `make release-order`, and the gate is still
`make release-closure-check`.

| command | does |
|---|---|
| `make closure-plan CLOSURE_WAVE=w8` | prints every step, which hold, the next command and the paths its commit may contain; runs, writes and commits nothing |
| `make closure-run CLOSURE_WAVE=w8 CLOSURE_FLAGS=--push` | runs the steps from where HEAD stands, one commit per step of that step's paths only; stops at the first refusal or block |
| `make closure-verify CLOSURE_WAVE=w8` | runs the gates of a closed head; with them `make skip-profile-check`, the one file under `results/ci/` that a test compares with the receipts (D166), and, last, the tests that can read `results/ci/` on that head (`make slot-tier`, D167); writes nothing in the tree |
| `make evidence-atomicity-gate` | inside `closure-verify` (D178): reads the objects of HEAD and fails unless each receipt names HEAD or an ancestor, states that commit's own content hash, and every commit after it has one parent and changes only the closing writes of the wave (the slot, the closing record, the outcome, the ledger, the step-5 record); anything else under `results/ci/` is committed before the commit the receipts are run on |

Its steps, in order: `index`, `preflight`, `cross_gzip`, `offline_proof` (steps 1 to 3b); `slot` (the
committed top-level receipts are archived byte for byte or already about HEAD, so
nothing is lost when they are overwritten); `pushed` (origin holds these contents, so
the hosted jobs run on them); `local_receipt` (`make fresh-receipt CI_TIER=full`);
`hosted_receipts` (`make ci-fetch`); `closing_record`
(`results/ci/closing_record.py --wave <wave>`); `commit_receipts` (`results/ci/`
alone); `release_close` (step 5).

There is no state file. Each call derives the state from git and the files, so a call
that was killed, or that stopped because the hosted run was still in progress, is
continued by calling again; a step whose files are written and only lack their commit
is committed without being run again. Exit 0: every step holds. Exit 1: a dry run
found an open step. Exit 2: refused, and calling again will not help. Exit 3: blocked
on something outside the machine (a push not allowed with `--push`, no `GITHUB_TOKEN`
for `make ci-fetch`, a hosted run that is not green or has not uploaded its receipts).

What it refuses, each held by a `test_negative_control_*` in
`tests/test_closure_runbook.py`: a wave `closing_record.py` does not hold as open, or
another branch than the wave's; a change in the working tree outside the next step's
paths; a committed slot receipt that is in no archive directory and is not about HEAD;
a command that fails, or that leaves a change outside its step's paths (nothing is
committed and nothing is reverted); a closing record whose verdict line is not yes
(left in the working tree, not committed); receipts that are red, stale or absent;
and a source change, which sends the order back to step 1 whatever receipts exist.

Since D149 it also refuses to commit step `index` when the index just written does not
hold (a plan with a blocker is the case met: the source commit was not on the remote).
Before that, the step was committed and then reported as not holding; the next call
indexed the new commit, so the source commit moved onto an index commit with every
call. Three consecutive `index` commits of the second walk of wave 8 are that
(`docs/W9_ADVERSARIAL_AUDIT.md`, finding 1). Push the source commit before step 1.

What it does not do. It does not archive a slot: that is typed commit ids in
`closing_record.py` and `receipt_index.py` and stays a person's edit
(`results/ci/README.md`, "Rules for a later wave"). It does not observe the run the
last push starts (`receipt_index.py observe-final`). It does not publish. Its tests
replace every command by a function that writes what the command writes, in a scratch
repository; they show the order, the refusals and the resumption, and they are not
evidence that a closing run passes at any head. That evidence is the receipts.

Closing the wave-7 head after the fact. The script and the two-wave entry of
`closing_record.py` are under `results/ci/`, which no content hash and no source
digest reads. Taken onto `hillclimb/w7-integrated-malha` by a commit that changes
`results/ci/` only, they leave steps 1 to 3 of that head as they are, and
`closure_runbook.py run --wave w7 --apply` continues at `local_receipt`. If that is
done, wave 7 is archived before wave 8 overwrites the slot, and the runbook refuses
wave 8 until it is. If it is not done, wave 7 stays without a record, as wave 6 did,
and the wave-8 record says so.

### One integrator, failed walks kept, the outcome written (D148)

`results/ci/closure_fixedpoint.py` wraps the command above and changes nothing in it:
a lease so that one session walks the order, a ledger of walks in which a failed
command is a row with what it left in the slot, a pushed-head entry that is derived
and entered once, and a generated outcome file that the integration report names.
`docs/CLOSURE_FIXEDPOINT_RUNBOOK.md` is its runbook. Its tests are dry-run negative
controls in scratch repositories; no closing run was made with it.

The wave-9 closing run was made with it and showed three faults (D155): a step judged
with a module older than the file the script had rewritten, the last commits left
unpushed with `--push` given, and refused calls in no ledger row. The repairs, their
reproductions and their limits are in the same runbook, section "After the first real
use".

D169 attacks the rows themselves in scratch repositories: a stop row dropped by a
commit, failed evidence removed, a call that is killed, a receipt replaced after it was
recorded. What is now refused or recorded, and what is not, is in the runbook's section
"What a later commit or a dead call cannot take back".

## What the closure record says, and what it cannot

`results/ci/RELEASE_CLOSURE.json` has a part that is a function of HEAD's contents
(`make release-closure-check` re-derives it and compares) and an observation
(`publish_dry_run`: what the two public remotes said at `observed_at`).

- It names the source commit and two content hashes (the tree without every layer,
  and the tree without `results/ci/` and the four files a publish run writes). It does not name the commit
  that carries it, and a record that does is refused.
- `paths_that_differ_from_the_published_commit` lists, by layer, every path HEAD has
  that the bundles do not, or that the bundles hold as it was at S. The bundles are
  the tree of S: they carry the receipts of the head *before* S, not the ones that
  close S. That regress is not removable; the record states it instead of hiding it.
- A record about another tree is reported as such, never as a pass. On a branch that
  has moved on, the committed record is stale in the same way the CI receipts are
  (D080), and `make release-order` says `stale` or `open`.
- `fields_that_differ_from_the_committed_plan` is the comparison of the dry run with
  `release/hf-v2.2/UPLOAD_PLAN.json` on the fields that do not depend on the clock. A
  non-empty list means a remote moved after step 1.

## What stays as it was

- `make hf-fresh` kept D095's wording until D113 and now reads the question by
  layers; see "Which command decides what". The function D095 added (`freshness` in
  `scripts/build_hf_artifacts.py`) is not edited and gives the first reading.
- The publish gate of D079 is unchanged: byte equality between the rebuild and the
  committed index. `make hf-publish` does not need `--allow-stale` at a closed head,
  and since D113 the flag cannot reach an upload through the Makefile; since D129 it
  cannot through the builder's own command line either.
- `make ci-receipt-check` (D080) is unchanged.
- None of these is part of `make validate`, for D095's reason: a branch that changes
  any source file would fail until it is closed again. The test suite holds what is
  true on every branch (`make release-order-check`): each derived path is in exactly
  one layer, the scripts agree on which paths are derived, both indexes and the
  cross-gzip receipt name one commit in the history of HEAD, a committed closure
  record does not claim more than it can, and no sentence in the README, the handoff,
  the cards or the index says the folder is on the hub while no committed upload
  receipt says so. The last check is a pattern match and catches only the phrasings
  listed in the script.

## Not shown by any of this

No command of the plan has been accepted by the real hub. The dry run shows that the
folder rebuilt from S equals the committed index on this machine, what the public
remotes held when they were read, and that the pinned CLI parses each planned
command. Whether the upload, the tag or the round trip succeed is unknown until a
person with a token runs step 6.
