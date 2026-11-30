# prereg-v3 — owner runbook: what can be done about the missing tag, and what must not

`PRE-REGISTRATION-V3.md` was registered under a local annotated tag that was
never pushed. The tree holds a record of that tag
(`results/v22/prereg_v3_provenance.json`), not the tag. This file is for the
repository owner, who is the only person who may still hold the tag object. It
was added after the freeze (the entry of `docs/DECISIONS.md` whose heading
names the lane `preregv3-provenance`) and edits no frozen file.

Nothing in this file has been executed. No tag was created, signed, moved or
pushed, and nothing was sent to a timestamping service or a deposit.

## 1. Where the evidence stands

The block below is written by `scripts/prereg_v3_proof.py verify --write` from
`results/provenance/prereg_v3_proof.json`. The proof is recomputed with the
Python standard library only: no git binary, no network, no remote. It gives
the same answer on a clone, on a clone fetched without tags and on an
extracted archive.

<!-- BEGIN GENERATED: prereg_v3_proof -->

Evidence level: **`content_hash_only`** (levels: `record_mismatch`, `content_hash_only`, `objects_mismatch`, `recorded_objects_verified`).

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

Content hashes: 9 of 9. Links to the pools: 6 of 6. Object bundle: not supplied.

Shown:

- the registration text, the registered contrasts and the designs in the tree are the ones the record describes
- the pool manifests name the recorded design digests

Not shown:

- that the recorded commit or tag identifier names this content
- when the registration was written, tagged or committed
- that it preceded the generation of any world or the run of any arm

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

### A1. Commit the objects (smallest disclosure)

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

```bash
git -C "$DEV" push <public remote> refs/tags/prereg-v3:refs/tags/prereg-v3
git fetch --tags origin
uv run python scripts/release_gate.py tags --remote origin --write
uv run python scripts/provenance_consistency.py build
uv run python scripts/prereg_v3_proof.py verify --check
```

Read this before running it: pushing the tag pushes the tagged commit **and
every ancestor of it**, with all their files. That is the development
history, which has not been through the release gates. Run
`scripts/release_gate.py keys` and `privacy` on a checkout of that commit and
inspect its history first. If that cannot be done, use A1 and stop.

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

## 5. Case C — the tag object is gone

Then nothing can be added, and nothing should be. Do not recreate the tag
(section 2). The level stays `content_hash_only`; write a dated entry in
`docs/DECISIONS.md` saying the object is lost, and leave the record as it is.
A present-day anchor (case B) is still available.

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
2. `uv run python scripts/release_gate.py tags --remote origin --write`
3. `uv run python scripts/provenance_consistency.py build`
4. rebuild the PDFs, then `make arxiv-package`, `make validate`
5. a dated entry in `docs/DECISIONS.md`: which case, which command, the
   evidence level before and after as the proof file states them, and the
   sentence that no date was set by hand.
