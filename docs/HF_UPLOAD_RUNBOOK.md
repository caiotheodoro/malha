# Hugging Face upload: the operator's runbook

`docs/DECISIONS.md` D140, D146. For the person who holds the token. The script is
`scripts/hf_readiness.py`; its tests are `tests/test_hf_readiness.py`. This page
types no digest, commit or count: each command below prints them from the committed
files. Nothing has been uploaded, and no command on this page before step 7 can
upload.

It does not replace `docs/RELEASE_ORDERING.md` (which head is a release head) or
`docs/HF_OFFLINE_PROOF.md` (what the dry run and the stale-state rows show). It adds
what neither had: one reading of the four committed records together, the credential
each planned command needs, and one go / no-go command.

## What was missing

Four things are committed about the folder, by four commands: the index
(`make release-refresh`), the plan and the listing of the remote beside it
(`make hf-plan`), the cross-gzip receipt (`make hf-cross-gzip`) and the offline
proof (`make hf-offline-proof`). Each has a check. No check read another record, so
a head could pass all of them while the records were about different releases.
`make hf-offline-proof-check` compares the hashes of the builder scripts and not the
commit the package section was measured from, and the offline proof is not a layer
of the closing order, so `make release-order` does not read it either.

`make hf-readiness` reads them together. Its rows:

| status | meaning | what to do |
|---|---|---|
| `holds` | the two records agree | nothing |
| `lagging` | the package section of the offline proof is about an ancestor of the index's commit, and the two builder scripts are the same at both | `make release-order` names the step: since D156 a head with this row is not closed, and step 3b of the closing order (`make hf-offline-proof`) measures the section again |
| `stale` | a record is about another commit or another builder | the command the row names |
| `fails` | two committed files cannot both be true, or a planned command leaves the plan's target | stop; do not publish from this head |
| `not_checked` | git does not hold a commit the row needs | fetch the history |

Why `lagging` existed at every closed head, and where it can still be read (D156).
Until D156 `results/release/hf_offline_proof.json` was a source path under D107: it
was in the tree of the commit the index names, so it could not have been measured
from that commit. D156 makes the receipt and its note a layer of the closing order,
written at step 3b after the cross-gzip receipt (`docs/RELEASE_ORDERING.md`). A
commit that carries a measurement of the index's commit no longer changes the
source, and `make release-order` does not call a head closed while the package
section is about another commit, was not found identical to the committed index, or
names other builders than the tree has. The row is therefore `lagging` only between
`make release-refresh` and step 3b, on a head that is open. The paragraphs below
describe that state. Its stale-state rows use a fixture repository and do not
depend on the commit. Its package section (two builds agree, the independent audit
passes, the dry run sends no credential) is about the commit the index named when it
was measured. The reading accepts that as `lagging` only while the builder did not
change in between, and the gate then requires the same audit on the folder built
from the index's commit. When the builder changed in between, the row is `stale`
and `make hf-offline-proof` is the next command.

How far it lags (D146). `make hf-offline-proof` builds the folder from the commit
the committed index names at that moment, not from HEAD. Run before
`make release-refresh`, as D140 advised, it measures the commit of the previous
index: the section then lags by every source path the wave changed, and the folder
it audited is not the folder the new index names. A `lagging` row now says which of
two cases it is:

- `lag minimal`: no source path differs between the proof's commit and the index's
  (the two files `make hf-offline-proof` writes are a layer since D156 and are not
  counted). Under D146 this was the closest a receipt could be, reached by
  `make release-refresh`, commit, `make hf-offline-proof`, commit,
  `make release-refresh` again; that order is no longer needed, because the commit
  that carries the measurement keeps the index's source.
- `lag not minimal`: other source paths moved; the row counts them, names the first
  ones, and says whether the audited folder and the index's have one
  commit-invariant digest.

Either case is `lagging` and exits 0 from `make hf-readiness`, whose verdict D140
fixed and D156 does not change. The gate is the closing order: `make release-order`
and `make release-closure-check` refuse the head until step 3b has been walked.

## The order

Every command is run from the repository root. Steps 1 to 6 write to no remote.

1. `make release-order` and `make release-closure-check`: both exit 0. Otherwise
   the head is not a release head; `docs/RELEASE_ORDERING.md` names the next step.
2. `make hf-readiness`: exit 0. Exit 1 names the command that renews a record.
   Exit 2 is a contradiction between committed files; nothing below is safe.
3. `make hf-readiness-attacks`, `make hf-offline-proof-check` and
   `make hf-cross-gzip-check`: all exit 0. The first shows, on this machine, that
   each stale-release state in its list moves a row of step 2. Its list has two
   kinds of line (D146). An attack starts from the committed files and its row must
   refuse it. A control starts from a state it sets up itself, in which its row has
   another status than the one the control ends in (`stale` for the first, `lagging`
   for the second), removes the cause, and its row must accept it. A line marked `vacuous` shows nothing (the row
   had the expected status before the change) and makes the command exit 1, as a
   line that is `NOT SEEN` does.
4. `make hf-remote-compare`: the public remotes are as the committed plan recorded
   them (exit 0), or it says what moved. Then the two states no check can tell apart,
   by eye on the dataset page (`docs/HF_OFFLINE_PROOF.md`, "Not caught").
5. `make hf-publish HF_PUBLISH_FLAGS=--dry-run`: rebuilds the folder from the
   index's commit, compares it with the index, reads both remotes, writes the plan.
   Then `make hf-commands`: each planned command, what it writes and the credential
   it needs, printed and not run.
6. `make hf-upload-gate`. It reads no remote and runs no planned command. It is
   `READY` only if step 2 is consistent, the head is closed with a record about it,
   the committed plan observed the remote and has no blocker, and the folder built
   in step 5 passes the independent audit, equals the index and was built from the
   index's commit. Exit 0: ready, and a credential is already on this machine.
   Exit 3: ready, and there is none. Exit 2: not ready, with the reasons; a
   credential does not change that.
7. `make hf-publish`, then steps h and i of `docs/RELEASE_ORDERING.md` (audit the
   copy that came back, commit the publish record).

## The credential

- One token is needed: one that can write to the dataset repository the plan names.
  A fine-grained token limited to that repository is enough for every step;
  `make hf-commands` prints, per step, whether it needs that token, any valid token
  (the first step, which names the account) or none (the round trip: the repository
  is public).
- No command of this repository creates a token, logs in, stores a token or prints
  one. The gate and the publish command ask whether a credential exists (an
  environment variable or the CLI's token file) and report where it would come from,
  never its value. Without one, the gate exits 3, the publish command exits 3, and
  nothing is uploaded.
- To give the token to one process instead of the shell or the CLI's token file:

      HF_TOKEN="$(cat "$MALHA_HF_TOKEN_FILE")" make hf-upload-gate
      HF_TOKEN="$(cat "$MALHA_HF_TOKEN_FILE")" make hf-publish

  `MALHA_HF_TOKEN_FILE` is a path the operator chooses, outside the repository. The
  planned commands run as children of the publish command and inherit the variable,
  as the CLI needs; nothing writes it to a file.
- A token on a command line, a login step or a token-shaped string in a planned
  command makes `make hf-readiness` fail.

## What the command check allows

`make hf-readiness` and `make hf-commands` read the planned commands of
`release/hf-v2.2/UPLOAD_PLAN.json` against a grammar: the pinned CLI only; the
account check first and the round trip last; tag creation and one upload, each on
the plan's repository and repository type; the tag that freezes the old state pinned
to the remote head the plan observed; the release tag unpinned; the upload from the
folder it is run in, with a commit message that names the plan's source commit, and
with no option that deletes, redirects to a branch, opens a pull request or carries a
token; no other hub command and no shell beyond the round trip's own. A plan the
builder writes for a resumed release (fewer steps) passes the same grammar.

## Not shown

- The grammar is written from the plan the builder writes today. It shows the
  commands stay inside the plan's target. It does not show that the hub accepts
  them, and no command has been accepted by the real hub.
- Whether a given token has the scope a step needs is known to the hub only. The
  first step names the account; a token without the scope fails at the first write,
  which is the tag that freezes the old state, before the upload.
- Fine-grained scoping is a property of the token the operator creates. Nothing
  here can check it without sending the token, and nothing here sends it.
- The attack list is the one in `scripts/hf_readiness.py`. A stale state it does not
  name is not covered. It mutates copies of the committed files in memory and does
  not rebuild a folder.
- The gate's audit is of the folder built in step 5. `make hf-publish` builds the
  folder again and requires it to equal the index byte for byte (D079); the audit is
  about the first of the two.
- A person who runs the pinned CLI by hand is not stopped by anything in this
  repository (`docs/RELEASE_ORDERING.md`).

## Before step 7: what a reader of the card will meet (D184, D194)

The steps above are about bytes. `docs/HF_VIEWER_LOADABILITY.md` is about rows: it
loads the two configs the card offers, the way the card's own line does, under
several `datasets` versions, on this machine, with the hub off and no token. It
also loads derived copies of the file a version stops on, as controls.

- `make hf-viewer-loadability-check`: the committed reading is the tree's. It
  installs and contacts nothing.
- `make hf-viewer-loadability-gate`: reads the card of the committed index. Exit 0
  when the card carries, word for word, the block the builder writes from the
  receipt (the lowest `datasets` version that loads, the versions that failed, a
  way to read the rows with any version) and the receipt's controls hold. Exit 1
  with `INDEX PENDING` at a head whose index was built before the receipt or the
  builder last changed: `make release-refresh` (step `index` of the order) puts
  the block on the card. It is not a step of the order and not in `make validate`.
- `make hf-upload-gate` runs that gate first, and so does `make hf-publish` unless
  `HF_PUBLISH_FLAGS` holds `--dry-run`. A rehearsal is not stopped by it; an
  upload is.
- The builder changed with D194 (`scripts/build_hf_artifacts.py` writes the block),
  so the cross-gzip receipt and the offline proof name an older builder until
  steps 3 and 3b of the order are run again; `make hf-readiness` says so.
- After step 7, open the dataset page and look at the viewer of the default config.
  No command here can stand in for that: the viewer's `datasets` version is the
  hub's. The note's "Not shown" lists this and the other limits.
