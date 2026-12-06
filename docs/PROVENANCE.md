# PROVENANCE — what a reader of this repository can and cannot verify

This file is about the release mechanics, not the results: which registration
tags exist where, how a release archive is cut, and which gates run before
anything leaves the tree. It was added after the freeze (`docs/DECISIONS.md`
D060) and edits no frozen file. The block between the `GENERATED` markers is
written by `scripts/release_gate.py tags --write` from
`results/provenance/tag_audit.json`; the rest is prose and makes no numeric
claim about results.

## 1. Tags: what was observed

<!-- BEGIN GENERATED: tag_audit -->

Observed at `6bc4a95c6a82` (1286 commits reachable, full clone), remote `github.com/caiotheodoro/malha`.

| Tag | In this clone | On the remote | Kind | Tagged commit | Ancestor of this revision | Frozen text identical at tag |
|---|---|---|---|---|---|---|
| `prereg-v1` | yes | yes | lightweight | `8a531f4d346e` (2026-11-23T21:16:39-03:00) | no | yes |
| `prereg-v2` | yes | yes | lightweight | `9de307d04462` (2026-11-25T18:21:21-03:00) | no | yes |
| `prereg-v3` | no | no | — | — | — | — |
| `v2.1-corrected-artifacts` | yes | yes | lightweight | `19ee3335f535` (2026-11-29T23:32:36-03:00) | no | — |

- `prereg-v1`: tag present, but its commit shares no ancestry with this revision: it dates a different history, not this one.
- `prereg-v2`: tag present, but its commit shares no ancestry with this revision: it dates a different history, not this one.
- `prereg-v3`: tag ABSENT; only the content hashes recorded in the tree can be checked, and they match.
  Recorded in `results/v22/prereg_v3_provenance.json`: commit `23e95a464fa9`, tagged 2026-11-30T06:19:23Z, `pushed: false`. That commit object is not present in this clone. Registration blob matches the record: yes; registration SHA-256: yes; contrasts blob: yes; design digests: 3 of 3.
- `v2.1-corrected-artifacts`: tag present, but its commit shares no ancestry with this revision: it dates a different history, not this one.

<!-- END GENERATED: tag_audit -->

## 2. Tags: what follows from that, and what does not

Read the table before any sentence elsewhere that names a tag.

- **A tag that is absent proves nothing here.** For `prereg-v3` this
  repository holds a *record* of a tag (`results/v22/prereg_v3_provenance.json`:
  tag object, commit, tagger time, `pushed: false`), not the tag. When the
  generated block says the tag and its commit object are absent, the tagging
  time is the authors' statement. It cannot be checked from a clone, and
  "frozen before the worlds were generated" rests on that statement plus the
  generator's refusal to run without the tag (`scripts/generate_v22_pool.py`),
  which is code, not a timestamp.
- **What an absent tag still leaves checkable is content, not time.** The
  record pins the registration text (git blob and SHA-256), the registered
  contrasts file and the three design digests. The audit recomputes all of
  them from the tree. A match means the text and designs in this revision are
  the ones the record describes. It says nothing about *when* they were
  written.
- **A tag outside history dates another history.** When a tag is present but
  its commit shares no ancestry with the revision being read, it cannot order
  that revision's files in time. It does allow one check, which the audit
  makes: the registration file at the tag is byte-identical (same git blob) to
  the one in this revision. That is evidence the frozen text was not edited
  between the two histories, and nothing more.
- **No tag here is an immutable public timestamp.** Lightweight tags can be
  moved, annotated tags can be deleted and recreated, and a private remote is
  not inspectable. D048, D052 and D056 already say this for `prereg-v2` and
  `prereg-v3`; this file only makes the state machine-checked.
- **Statements elsewhere are generated from the table, or superseded by it.**
  The tag paragraph and table in the paper appendix and the tag sentence in the
  `.zenodo.json` notes are written by `scripts/provenance_consistency.py build`
  from `results/provenance/tag_audit.json` (statement in
  `results/provenance/tag_statement.json`); `make provenance-gate` fails if they
  drift or if a scanned file asserts a tag state the audit contradicts. D058
  described the authors' working repository and said the opposite about which
  tags were present; it is an earlier decision entry and is left as written. The
  later entry of `docs/DECISIONS.md` whose heading names the lane
  `provenance-consistency` supersedes that one sentence. Where D058 or any
  frozen file differs from the generated block, the block is what a reader of
  the clone can verify.

- **For `prereg-v3` there is a second check that needs neither git nor the
  remote.** `scripts/prereg_v3_proof.py verify` recomputes the recorded hashes
  and the links between the record and the pool artifacts with the standard
  library, so it also runs on an extracted archive; the result is
  `results/provenance/prereg_v3_proof.json`. It fails if a tag of that name
  appears and is not the recorded object. `docs/PREREG_V3_TAG_RUNBOOK.md`
  holds the current evidence level, the steps only the owner can take, the
  steps nobody should take, and the sentences the wording gate refuses. None
  of this makes the tagging time something a reader can check.
- **The recorded objects are in the tree; the tag is still not on the remote.**
  The entry of `docs/DECISIONS.md` whose heading names the wave-4 lane
  `preregv3-provenance` committed the raw tag, commit and tree objects of the
  record as `results/provenance/prereg_v3_objects.json`, read from the
  development checkout that still held them. The proof recomputes the recorded
  identifiers from those bytes, so the identifiers are shown to name the
  registration text, the contrasts and the designs in this tree, and the
  committed content of that commit is shown to hold no pool directory. The tag
  audit above is unchanged by this: no ref named `prereg-v3` exists in a clone
  or on the remote, and none was created.
- **One clock here is not the authors'.**
  `scripts/prereg_v3_remote_anchor.py` reads the hosting service's ref log
  and records in `results/provenance/prereg_v3_remote_anchor.json` the first
  entry whose commit holds the registration text. That entry is an upper
  bound on when the text existed. The commit it names also holds pool
  manifests and result shards, so the service's clock does not order the
  registration ahead of any measurement, and the file says so.

- **The whole closure of the recorded tag is in the tree, and a program has
  decided whether it may be pushed.** `scripts/prereg_v3_closure.py` holds
  every commit and tree object the tag reaches in
  `results/provenance/prereg_v3_closure.json` and resolves every file from
  this tree, from `results/provenance/prereg_v3_closure_blobs/` or from a
  public ref; `reconstruct` rebuilds the recorded tag object in an empty
  repository and git verifies it, so the object no longer depends on the
  machine that made it. `check` (in `make provenance-gate`) reruns the
  release key-shape and privacy gates over the tagged history and re-derives
  the push verdict. The verdict and its reasons are in the generated block of
  `docs/PREREG_V3_TAG_RUNBOOK.md`, section A2. The tag has not been pushed;
  the tag audit above is unchanged. None of this is a date.

- **The owner's decision has one page, and the checks around a push are
  programs.** `scripts/prereg_v3_owner_package.py` writes
  `results/provenance/prereg_v3_owner_package.json` and
  `docs/PREREG_V3_OWNER_PACKAGE.md`: the recorded identifiers, one SHA-256
  list over the evidence files, the choices (push the recorded object,
  decline, an attestation under another name) with what each adds and does
  not add, and the limitation on order in time. A push needs
  `results/provenance/prereg_v3_owner_decision.json`, which the script
  prints as a template and only a person can complete; no such file is in
  the tree. `preflight` and `postflight` read the remote and write nothing
  to it; the script has no command that pushes or makes a tag. Both were
  run once and their observations are committed: the tag is not on the
  remote, and preflight says no-go because no owner decision is on file.
  `check` (in `make provenance-gate`) fails if the package is stale or if a
  tag is reported on the remote with no valid decision behind it. No
  choice on that page gives the registration a date.
- **Carrying the decision out has its own generated page.**
  `scripts/prereg_v3_execution_pack.py` writes
  `results/provenance/prereg_v3_execution_pack.json` and
  `docs/PREREG_V3_EXECUTION_PACK.md`: the recorded tag object recomputed
  from its bytes without git, the owner's command in full, a `pre-push`
  guard, the state of the records before and after a push, and a rollback
  with what it does not undo. Its `check` (in `make provenance-gate`) also
  fails if a program of the tree runs a push or makes a tag outside a
  declared scratch site. The remote was read again for that entry: the tag
  is not there. Nothing on that page gives the registration a date either.

To re-observe, with the remote queried:

```bash
git fetch --tags origin
uv run python scripts/release_gate.py tags --remote origin          # print
uv run python scripts/release_gate.py tags --remote origin --write  # record
uv run python scripts/provenance_consistency.py build               # paper fragments, deposit statement
```

`make provenance-gate` (part of `make validate`) fails if the registration
text differs from a tag that is present, if the recorded hashes do not match
the tree, or if the generated block is not the rendering of the committed
audit. A clone fetched without tags sees fewer tags than the record; the gate
prints that as a note and does not fail (`--strict` makes it fail).

## 3. Gates

All are programs with an exit code. None prints matched text: a finding is
`path:line`, rule name, length and the first 12 hex digits of its SHA-256.

| Gate | Command | Scope | Fails on |
|---|---|---|---|
| key shapes | `release_gate.py keys` | tracked files and untracked files git would add; binary files included for prefixed shapes | provider-key prefixes, AWS/GitHub/Hugging Face/Google/Slack/Modal/Kaggle shapes, JWTs, private-key blocks, bearer literals, credentials in URLs, and credential-named assignments whose value looks random |
| privacy | `release_gate.py privacy` | same file set | e-mail addresses, machine home paths, provider workspace ids, and tracked paths that must never be tracked (`.env*`, `docs/private/`, key and credential files, model weights, trajectory and pool stores) |
| provider ids | `scrub_provider_ids.py --check` | tracked files | D055 workspace ids and lane-machine paths |
| tag audit | `release_gate.py tags --check` | git objects, registrations, design files | see section 2 |
| prereg-v3 proof | `prereg_v3_proof.py verify --check` | the record, the registration, contrasts, designs, pool manifests; an object bundle if supplied; prose that names the v3 registration | a recorded hash that does not match, a bundle that does not hash to the recorded identifiers, a `prereg-v3` tag that is not the recorded object, a stale generated file, a sentence that dates the registration without attribution |
| prereg-v3 closure | `prereg_v3_closure.py check` | every commit, tree and file the recorded tag reaches; the embedded copies; the runbook block | an object that does not hash to its identifier, an object the tag reaches that is missing, an embedded file that is absent, altered or has a gate finding, gate findings or a push verdict that differ from what the bytes give, a stale block |
| prereg-v3 owner package | `prereg_v3_owner_package.py check` | the package, its document, the owner decision file and the preflight and postflight observations, where present | a stale package or document, an evidence file that is missing, a decision file that is incomplete or was written for other findings, an observation whose verdict is not what its checks give, a tag reported on the remote without a valid owner decision, a tag of that name on the remote that is not the recorded object |
| frozen files | `release_gate.py frozen --base <ref> [--sealed]` | `src/`, `taxonomy.json`, `CONTRACTS.md`, `AGENTS.md`, `PRE-REGISTRATION*.md`; with `--sealed` also the registered contrasts, designs and episode files | any committed or uncommitted change against the base |

`make privacy-gate` runs the first three; `make validate` adds the tag audit
and the prereg-v3 proof.
`make frozen-gate BASE=<ref>` is separate because the base is the caller's
choice; it reports `SKIPPED` when the ref is not in the clone.

An accepted finding goes in `scripts/release_gate_allowlist.json` as
`{path, rule, sha256_12, reason}`. The file does not exist while there are no
accepted findings.

Limits, stated: the gates match shapes. A credential with no recognised
prefix, not assigned to a credential-like name, passes. They read the current
tree, not history, so a secret committed and later removed is still in git
history and still needs rotation. Synthetic CNPJs and names are not scanned
here; `CONTRACTS.md` and the generator own that property.

## 4. Release archive

One engine, `scripts/build_release.py`, cuts every archive (D074).
`scripts/export_release_snapshot.py` is a command-line front end to its
snapshot half and holds no packaging logic.

```bash
make release RELEASE_LABEL=<label>                                   # full layout in dist/release
make release-check                                                  # verify it against itself
uv run python scripts/export_release_snapshot.py --check            # plan and gate one snapshot
uv run python scripts/export_release_snapshot.py --out dist         # one slim archive, no layout
uv run python scripts/export_release_snapshot.py --profile full
```

- Built from the git blobs of one commit (`--ref` / `--rev`, default `HEAD`).
  The working directory is never read, so untracked, ignored or uncommitted
  content cannot enter an archive. The gate allowlist is read from that commit
  too.
- Deterministic: members sorted by path, the commit time as every mtime, no
  owner, a zeroed gzip header. The same commit and label give the same bytes.
- Two gate sets run over exactly the bytes to be archived and both must pass:
  the packaging checks of `build_release.py` (D061) and the key-shape and
  privacy scanners of section 3 (D060). Any finding aborts before a file is
  written.
- The layout holds the bundles (every tracked file outside `release/`, each in
  exactly one), one `slim` snapshot archive, and the index: `RELEASE.json`,
  `FILES.sha256`, `SHA256SUMS`, `README.md`, `BUILDINFO.json`.
- `RELEASE_MANIFEST.json` inside a snapshot archive (and beside it) lists
  commit, tree, every included file with size and SHA-256, every excluded file
  with size, SHA-256 and the rule that excluded it, and the gate counts.
- The tags as observed (section 2) depend on the clone, not on the commit. In
  the layout they are written to `BUILDINFO.json`, the one file outside the
  deterministic output; the standalone exporter writes them into its manifest,
  so its archive is byte-stable per clone, not across clones with different
  tags.
- After writing, every archive is re-read and compared member by member with
  its manifest, and the snapshot is checked to be the bundles minus its
  excluded files.

The `slim` profile drops committed release indexes, provider transcript
caches, per-lane logs, the duplicate trace file, the built paper PDFs and any
symlink left without a target. It is a reading and audit copy. Rebuild steps
that read the transcript caches need the results bundles or the `full`
profile; the files can be checked against the `excluded_files` hashes.

The committed index under `release/<label>/` is the small part of a layout
(`RELEASE.json`, `SHA256SUMS`, `README.md`, `BUILDINFO.json`). It names the
commit it was built from, which is always an ancestor of the commit that
carries it. `tests/test_release_packaging.py` rebuilds it from that commit.

The exporter writes a local file. It does not tag, push, upload or deposit.
