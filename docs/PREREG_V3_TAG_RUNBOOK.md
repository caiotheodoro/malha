# prereg-v3 — owner runbook: what can be done about the missing tag, and what must not

`PRE-REGISTRATION-V3.md` was registered under a local annotated tag that was
never pushed. The tree holds a record of that tag
(`results/v22/prereg_v3_provenance.json`) and, since the wave-4 entry named
below, the raw objects of the tag, not a ref. This file is for the repository
owner. It was added after the freeze (the wave-3 entry of `docs/DECISIONS.md`
whose heading names the lane `preregv3-provenance`) and edits no frozen file.

**What has been executed, and what has not.** One step: case A1 (section 3).
The development checkout on the machine the measurements were run from still
held the recorded tag object, and the wave-4 entry of `docs/DECISIONS.md`
whose heading names the lane `preregv3-provenance` exported its objects into
`results/provenance/prereg_v3_objects.json`. That step reads; it writes
nothing into any repository but this tree. Nothing else in this file has been
executed. No tag was created, signed, moved or pushed, no date was set by
hand, and nothing was sent to a timestamping service or a deposit. The same
entry added a reading of the hosting service's ref log (section 4a), which is
an observation and not an action on the remote.

The wave-5 entry of `docs/DECISIONS.md` whose heading names the lane
`preregv3-provenance-close` ran the inspection that case A2 (section 3) asks
for before a push, as a program: `scripts/prereg_v3_closure.py export` read
every object the tag reaches from the same checkout, again with reading
commands only. The tag was **not** pushed. The release privacy gate fails on
the tagged history, and the generated block in A2 says on what.

## 1. Where the evidence stands

The block below is written by `scripts/prereg_v3_proof.py verify --write` from
`results/provenance/prereg_v3_proof.json`. The proof is recomputed with the
Python standard library only: no git binary, no network, no remote. It gives
the same answer on a clone, on a clone fetched without tags and on an
extracted archive.

<!-- BEGIN GENERATED: prereg_v3_proof -->

Evidence level: **`recorded_objects_verified`** (levels: `record_mismatch`, `content_hash_only`, `objects_mismatch`, `recorded_objects_verified`).

Record `results/v22/prereg_v3_provenance.json` (SHA-256 `230fa32bb292353d…`): tag object `301e2b3118b1b9a5cff44b753081c7b0c6efa9b4`, commit `23e95a464fa9e5dc2cddcd1c0f0b367af9085a6e`, tree `9d4b161e034aac5e81302fe9f5d85a08dfde4630`, recorded tagger time 2026-11-30T06:19:23Z, `pushed: false`.

| Check | Result |
|---|---|
| SHA-256 of PRE-REGISTRATION-V3.md | ok |
| git blob identifier of PRE-REGISTRATION-V3.md | ok |
| git blob identifier of results/v22/prereg_v3_contrasts.json | ok |
| digest written inside results/v22/design/confirmatory_601_660.json | ok |
| canonical digest recomputed over results/v22/design/confirmatory_601_660.json | ok |
| digest written inside results/v22/design/smoke_101_105.json | ok |
| canonical digest recomputed over results/v22/design/smoke_101_105.json | ok |
| digest written inside results/v22/design/subtle_701_730.json | ok |
| canonical digest recomputed over results/v22/design/subtle_701_730.json | ok |
| design digest named by results/v22/pool/confirmatory/POOL_MANIFEST.json is the recorded digest of confirmatory_601_660.json | ok |
| seeds with a world hash in results/v22/pool/confirmatory/POOL_MANIFEST.json are the seeds of the design | ok |
| design digest named by results/v22/pool/subtle/POOL_MANIFEST.json is the recorded digest of subtle_701_730.json | ok |
| seeds with a world hash in results/v22/pool/subtle/POOL_MANIFEST.json are the seeds of the design | ok |
| results/v22/generation_reports/determinism_regen.json: committed report of an independent regeneration of the pool worlds against the manifests; read here, not rerun (`make repro-pool` reruns a sample) | ok |
| results/v22/generation_reports/git_state_at_generation.txt (a text file the authors wrote when the pool was generated) names the recorded commit | ok |
| every object in the bundle hashes to the identifier it is filed under | ok |
| the recorded tag object is in the bundle and hashes to its identifier | ok |
| the tag object names the recorded commit | ok |
| the tag object carries the tag name | ok |
| tagger time written in the tag object (set by the tagger's clock; not an independent time) | ok |
| the recorded commit object is in the bundle and hashes to its identifier | ok |
| the commit names the recorded tree | ok |
| the commit names the recorded parent | ok |
| committer time written in the commit object (set by the committer's clock; not an independent time) | ok |
| the recorded tree holds PRE-REGISTRATION-V3.md with the bytes that are in this tree | ok |
| the recorded tree holds results/v22/prereg_v3_contrasts.json with the bytes that are in this tree | ok |
| the recorded tree holds results/v22/design/confirmatory_601_660.json with the bytes that are in this tree | ok |
| the recorded tree holds results/v22/design/smoke_101_105.json with the bytes that are in this tree | ok |
| the recorded tree holds results/v22/design/subtle_701_730.json with the bytes that are in this tree | ok |
| the recorded tree has no results/v22/pool and no results/v22/episodes_* entry (committed content only; a working directory is not in a tree) | ok |

Content hashes: 9 of 9. Links to the pools: 6 of 6. Object bundle: verified, 6 objects.

Shown:

- the registration text, the registered contrasts and the designs in the tree are the ones the record describes
- the pool manifests name the recorded design digests
- the recorded tag and commit identifiers are hashes over that content, the recorded parent and the recorded times
- the committed content of the recorded tree has no pool directory and no episode file

Not shown:

- when the registration was written, tagged or committed (object times are the authors' clock)
- that it preceded the generation of any world or the run of any arm
- what was in the authors' working directory outside the commit

<!-- END GENERATED: prereg_v3_proof -->

The links to the pools bind content. The generator is deterministic, so the
measured pools are the ones the registered designs define; that says nothing
about which was written first.

## 2. What must not be done

Each of these would make the provenance worse than it is now, and the gate
refuses the ones a program can see.

1. **Do not create a tag named `prereg-v3`.** A tag made today has a different
   object identifier from the recorded one, whatever date is written into it.
   `verify --check` fails when a tag of that name exists and is not the recorded
   object. This holds for `git tag -f` as well.
2. **Do not set a date by hand.** No `GIT_COMMITTER_DATE`, `GIT_AUTHOR_DATE`,
   `--date`, altered system clock or similar for any tag or commit that speaks
   about a registration.
3. **Do not sign the old tag.** A signature is part of the tag object; adding
   one produces a new object with a new identifier, which is case 1.
4. **Do not rewrite this history** to make the recorded commit an ancestor.
5. **Do not edit the record, the registration text, the contrasts or the
   designs.** They are sealed; `make frozen-gate` and the proof both fail.
6. **Do not write that the registration was tagged, timestamped or frozen
   before the pools without saying it is the authors' statement.** The wording
   gate (section 6) refuses those sentences at every evidence level this
   repository can reach.

## 3. Case A — the development repository still holds the tag

Check first. Nothing here writes.

```bash
DEV=<path to the development repository>
git -C "$DEV" rev-parse refs/tags/prereg-v3        # must print the recorded tag object
git -C "$DEV" cat-file -p prereg-v3                # object, type, tag, tagger, message
python3 scripts/prereg_v3_proof.py export --repo "$DEV"
```

`export` refuses when the tag in `$DEV` is not the recorded object, and
refuses when the objects do not verify against the record and this tree. With
no flag it prints the result and writes nothing.

### A1. Commit the objects (smallest disclosure) — done

Executed once, by the wave-4 entry named at the top; the block in section 1
shows the result. The commands are kept so that the step can be repeated and
compared: a second export from the same repository writes the same bytes.
Before the bundle was committed, its two disclosures (below) were compared
with what the public branch already shows: the identity line is the author
line of commits already on the public remote, and every file and directory
name in the bundle is a path component of the tracked tree
(`tests/test_prereg_v3_proof.py` holds the second comparison as a test).

```bash
python3 scripts/prereg_v3_proof.py export --repo "$DEV" --list-names   # read what would be disclosed
python3 scripts/prereg_v3_proof.py export --repo "$DEV" --ack-identity
uv run python scripts/prereg_v3_proof.py verify --write
uv run python scripts/provenance_consistency.py build
(cd paper && pdflatex malha && bibtex malha && pdflatex malha && pdflatex malha)
make arxiv-package && make validate
```

The bundle (`results/provenance/prereg_v3_objects.json`) holds the tag object,
the commit object and the tree objects on the paths to the registration, the
contrasts and the designs. No file content is in it.

It discloses two things, and the owner decides whether to publish them: the
author and tagger lines of that commit (name and address), and the file and
directory names at the top of the tagged commit, in `results/` and in
`results/v22/`. Those lines sit inside base64, where the privacy gate does not
read; `export` prints them so that the decision is made by a person.

What it adds: the recorded tag and commit identifiers stop being bare numbers.
Anyone can recompute them from the bundle and see that they are hashes over
this registration text, these contrasts, these designs, the recorded parent
and the recorded times, and that the committed content of that tree has no
pool directory and no episode file. The level becomes
`recorded_objects_verified`.

What it does not add: a date. The times in a git object are written by the
machine that makes it.

### A2. Push the original tag object (larger disclosure)

<!-- BEGIN GENERATED: prereg_v3_closure -->

Written by `scripts/prereg_v3_closure.py export --write` from `results/provenance/prereg_v3_closure.json`.

Push verdict: **`owner_waiver_required`** (one of: `gate_clean`, `owner_waiver_required`, `blocked_new_disclosure`).

- The tag reaches 2 commits and 52 trees; with the tag object, all are in the closure file and each hashes to its identifier.
- The tagged commit `23e95a464fa9` holds 262 files; it added 27, changed 19 and deleted 0 against its parent.
- Files of generator-2.2 pools, shards, trajectories or episodes in either commit: 0.
- The two commits hold 264 distinct files: 221 were tracked files of this tree at the same path when the closure was written, 41 are under `results/provenance/prereg_v3_closure_blobs/` (1597181 bytes), and 2 are resolved only from a commit on the public remote.
- Files that were on no public ref before this package: 10 (919877 bytes); gate findings in them: 0.
- Gate findings over every file of both commits: 2; in messages: 0; identity lines are the hosting service's no-reply address: yes.
  - `results/v2/episodes_v21.jsonl`: rule `workspace_id`, 90 occurrences of one value (digest prefix `07972bae97d4`); already public on `v21-corrected-snapshot-20261129`.
  - `results/v2/episodes_v21_leakfree.jsonl`: rule `workspace_id`, 1174 occurrences of one value (digest prefix `07972bae97d4`); already public on `v21-corrected-snapshot-20261129`.
- Not tracked here because the privacy gate refuses them; `reconstruct` reads them from the public ref: `results/v2/episodes_v21.jsonl`, `results/v2/episodes_v21_leakfree.jsonl`.

Reason: the release privacy and key-shape gates fail on the tagged history: 2 distinct findings (rules: workspace_id) in 2 files (results/v2/episodes_v21.jsonl, results/v2/episodes_v21_leakfree.jsonl).
Reason: every one of those files is already on the public remote under another ref, so the push would publish no new match; it would add a tag that keeps them reachable.

<!-- END GENERATED: prereg_v3_closure -->

```bash
git -C "$DEV" push <public remote> refs/tags/prereg-v3:refs/tags/prereg-v3
git fetch --tags origin
uv run python scripts/release_gate.py tags --remote origin --write
uv run python scripts/provenance_consistency.py build
uv run python scripts/prereg_v3_proof.py verify --check
```

Read this before running it: pushing the tag pushes the tagged commit **and
every ancestor of it**, with all their files. That is the development
history. The generated block above is the release gates run over all of it
(`scripts/release_gate.py` key shapes and privacy, on every file of every
commit, on the messages and on the identity lines). Act on its verdict:

- `gate_clean`: the push publishes nothing the gates object to.
- `owner_waiver_required`: the gates fail on the tagged history, and every
  finding is in a file that another public ref already holds. The push
  publishes no match that is not already public, and it adds a tag that keeps
  those files reachable for as long as the tag exists. That is the owner's
  decision and nobody else's. If the owner accepts it, the decision entry that
  reports the push (section 7) names the findings by rule and file, as the
  block does, and says they were accepted.
- `blocked_new_disclosure`: do not push. Use A1 and stop.

The push does not need the development checkout any more. Every commit and
tree object of the tag is in `results/provenance/prereg_v3_closure.json`,
and every file is in this tree, under
`results/provenance/prereg_v3_closure_blobs/`, or (the files the privacy gate
refuses to track) on the public ref the block names:

```bash
git fetch origin <the ref the block names>        # only if `check` reports unresolved files
uv run python scripts/prereg_v3_closure.py reconstruct --into /tmp/prereg-v3-rebuilt
```

`reconstruct` writes the objects into an empty bare repository, points
`refs/tags/prereg-v3` there at the **recorded** object, and has git verify
the result (`fsck --strict`, the object count, the identifiers). That is not
case 1 of section 2: no object is made, the bytes are the recorded ones and
the identifier is the recorded one. It pushes nothing and the script has no
command that does. It prints the push command for the owner.

What it adds: the remote holds the recorded object, and the tag audit reports
the tag as present. The time the remote received it is the time of the push,
which is after the measurements. The audit will report the tag as outside this
history, because it is.

## 4. Case B — a present-day anchor (in addition to A, or alone)

This makes a new, honestly dated statement. It does not replace the
registration tag and is not named like it.

```bash
uv run python scripts/prereg_v3_proof.py attest-message > /tmp/attest.txt
git tag -s "prereg-v3-attest-$(date -u +%Y%m%d)" -F /tmp/attest.txt HEAD
git verify-tag "prereg-v3-attest-$(date -u +%Y%m%d)"
git push origin "refs/tags/prereg-v3-attest-$(date -u +%Y%m%d)"
```

The message is printed by the script from the record, so no identifier is
typed by hand, and its first line says the attestation carries its own date
and not the registration's. `verify` lists attestation tags it finds, whether
each names the registration hash and the recorded tag object, and whether the
signature verifies with the keys on the machine that runs it.

An independent timestamp of `results/provenance/prereg_v3_proof.json` (a
deposit with a DOI, or a public timestamping service) does the same thing
with a third party's clock. Either gives an upper bound from that day on: the
content existed no later than the anchor. Neither reaches back before the
measurements, and prose must not use them as if they did.

## 4a. The hosting service's clock (read, not written)

```bash
GITHUB_TOKEN=<a token that can read the repository> \
  uv run python scripts/prereg_v3_remote_anchor.py observe --write
uv run python scripts/prereg_v3_remote_anchor.py check     # offline; part of make provenance-gate
```

`observe` reads the service's own log of ref creations and pushes and writes
the first entry whose commit holds the registration text as the recorded blob
(`results/provenance/prereg_v3_remote_anchor.json`), with the paper sentence
`\prvAnchorThree`. It changes nothing on the remote. That entry is the one
time in this repository that the authors' machine did not write, and it is an
upper bound: the commit it names also carries pool manifests and result
shards, so it places the text no earlier than the measurements. `check`
re-derives from the clone what git can re-derive (the blob at that commit,
the measurement files in it, the absence of the registration from the refs
that are older in the log); the timestamps themselves can only be re-read
from the service. Rerun `observe` only to refresh the observation; a later
anchor from case B does not replace it.

## 5. Case C — the tag object is gone

This case no longer applies to the objects: they are in the tree (A1), and
since the wave-5 entry the whole closure of the tag is. If no repository
holds `refs/tags/prereg-v3` any more, do not make a new tag (section 2).
`scripts/prereg_v3_closure.py reconstruct` rebuilds the recorded object
itself from this tree, byte for byte, and a present-day anchor (case B) is
still available. A rebuilt object says what the original said and no more:
its times are the ones the authors' machine wrote.

## 6. What prose may say

`verify --check` is part of `make provenance-gate`, and so of `make validate`.
Besides recomputing the proof it reads the paper, the deposit metadata,
`CITATION.cff`, `llms.txt`, `README.md`, `docs/PROVENANCE.md`, the blog and
the dataset, environment and reproduction documents, sentence by sentence. In
a sentence that names the v3 registration it refuses:

- a statement of order in time (frozen, registered, tagged, written or made
  *before* the pools, worlds or runs; *predates*) unless the same sentence says
  whose statement it is or that it cannot be checked;
- *immutable*, *timestamp*, *public registration*, *signed*, *the tag proves*
  and *independently verifiable*, unless the sentence negates them.

The paper carries the generated sentence `\prvThreeEvidence`
(`paper/tables/prereg_v3_proof_macros.tex`), which changes with the level; the
gate fails if the paper does not use it. The "Shown" and "Not shown" lists in
section 1 are the limit of what any sentence may assert at the current level.

Limits of the gate, stated: it matches sentence shapes. A claim worded
differently, or spread over two sentences so that the registration is named
in one and the date in the other, passes. Frozen files, earlier decision
entries, dated reports and this runbook are not read.

## 7. After any step

1. `uv run python scripts/prereg_v3_proof.py verify --write`
   (and `scripts/prereg_v3_remote_anchor.py observe --write` if the remote changed)
   (and `scripts/prereg_v3_closure.py check`; rerun its `export --write` only from a
   repository that holds the tag)
2. `uv run python scripts/release_gate.py tags --remote origin --write`
3. `uv run python scripts/provenance_consistency.py build`
4. rebuild the PDFs, then `make arxiv-package`, `make validate`
5. a dated entry in `docs/DECISIONS.md`: which case, which command, the
   evidence level before and after as the proof file states them, and the
   sentence that no date was set by hand.
