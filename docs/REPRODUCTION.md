# REPRODUCTION

What a fresh clone can check, in the order it should be checked, and what it
cannot. Every command below was run from an empty directory by
`scripts/fresh_clone_check.sh`; its report is `results/repro/fresh_clone_check.json`
and the full pool comparison is `results/repro/pool_repro_report.json`. If a
command here stops working, those two files are the claim that broke.

## Quick start

```bash
git clone https://github.com/caiotheodoro/malha && cd malha
bash scripts/bootstrap.sh --with-tesseract   # locked uv env + pinned Tesseract 5 (linux-64, no sudo)
make repro                                   # validate + rebuild byte-identity + pool hash sample
```

`make bootstrap` is the same without the Tesseract install; `make doctor`
reports the toolchain and installs nothing. Requirements: `git`, `curl`, and
[uv](https://docs.astral.sh/uv/). uv downloads the interpreter named in
`.python-version`; no system Python is used.

## The four tiers

| Tier | Command | Needs | Passes when |
|---|---|---|---|
| 1. Analysis rebuild | `make repro-v22` | uv | `scripts/rebuild_v22.sh` exits 0 **and** `git status` shows no change under `results/`, `paper/`, `docs/`, `README.md` |
| 2. Exit condition | `make validate` | uv, Tesseract + `por` | lint, the test suite and the privacy gate pass; no test is skipped for a missing binary |
| 3. Pool regeneration | `make repro-pool` (sample) / `make repro-pool-full` (all 270 worlds) | uv, Tesseract **5.x** + `por` | every regenerated `world_hash` equals the one in `results/v22/pool/<slice>/POOL_MANIFEST.json` |
| 4. Model arms | not reproducible bit for bit | provider API keys | — the committed rows under `results/v22/` and `results/v2/` are the record |

Tier 1 needs no Tesseract, no pool worlds and no API key: the rebuild reads the
committed shards, the committed scan lists (`results/v22/merged/SCAN_INVENTORY.json`,
D057) and nothing else. It regenerates every v2.2 table, figure, summary and
prose macro. "Exits 0" is not the gate; byte identity of the tracked tree is.

Tier 2 fails on a machine without Tesseract: six scan tests generate
`mild_scan`/`noisy_scan` worlds, and the generator refuses to write
perfect-layout OCR under a noisy label (D053). That refusal is deliberate and
is not relaxed here; `scripts/bootstrap.sh` exits non-zero and says what to
install instead.

Tier 3 regenerates worlds into `results/generated/repro_pool/` (gitignored),
hashes every file of each world, compares with the committed manifest and
deletes the world. It refuses to write into `results/v22/pool/`, refuses a
Tesseract that is not 5.x, and its report states how much of each slice it
covered, so the two-seed sample cannot be mistaken for the full check. The
regenerated worlds are scratch, never evidence.

Tier 4: provider sampling is not deterministic. The runner is resume-safe
(`docs/V22_RUNNER.md`), so the campaign can be re-run with keys, but new rows
would be a new measurement, not a reproduction of the committed one.

## Tesseract

| Platform | Command | Notes |
|---|---|---|
| linux-64 | `bash scripts/install_tesseract5.sh` | conda-forge packages pinned by URL and md5 in `tools/tesseract5-linux-64.lock`, installed under `.tools/` (gitignored); `make` targets use it automatically. The micromamba bootstrap archive is fetched with retries from the versioned API, its direct conda-forge artifact, or the matching micromamba-releases asset, is accepted only by committed archive and binary SHA-256 pins, and may come from the local/hosted cache only after those same pins hold; the downloader uses system `python3` (standard library only) |
| Ubuntu ≥ 24.04 | `sudo apt-get install tesseract-ocr tesseract-ocr-por` | 5.x; not exercised by the fresh-clone check |
| Ubuntu 22.04 | apt ships 4.1.1 | passes nothing registered: the pool generator refuses it; use the first row |
| macOS | `brew install tesseract tesseract-lang` | not exercised by the fresh-clone check |

Resolution order is `$MALHA_TESSERACT_CMD`, then (inside `make` only)
`.tools/tesseract5/bin/tesseract`, then `tesseract` on `PATH`. Outside `make`:

```bash
export MALHA_TESSERACT_CMD=$(bash scripts/install_tesseract5.sh --print)
```

### Which build a validation ran on (D372)

`make validate` passes on any Tesseract with `por`, so a green local run says
nothing about the pinned build unless the run was on it. Every pytest session
now ends with one line and writes a gitignored receipt
(`results/generated/validation_environment/receipt.json`):

| `environment_class` | Meaning | Pinned-version evidence |
|---|---|---|
| `locked_install` | the install of `scripts/install_tesseract5.sh`, reporting the locked version, with `por` | yes |
| `pinned_version_other_install` | another binary whose banner is the locked version | version only, not the locked package set |
| `other_version` | any other Tesseract with `por` (the apt build of Ubuntu 22.04) | **no** |
| `unusable` | no binary, no version or no `por` | **no** |

`uv run pytest` outside `make` does not pick up `.tools/`; with the apt build on
`PATH` it runs on that build even when the locked install is present, and the
line says so.

```bash
uv run python scripts/validation_environment.py probe --require-pinned   # exit 3 unless the locked install
uv run python scripts/validation_environment.py check --require-pinned   # the receipt of the last pytest session
uv run python scripts/validation_environment.py classify-receipt --receipt results/ci/validation_receipt.json
uv run python scripts/validation_environment.py ledger                   # every tracked validation receipt, by runner and build
uv run python scripts/validation_environment.py controls                 # offline negative controls
```

A report that cites a local validation as evidence about the pinned build should
carry the `check --require-pinned` exit code, or the `classify-receipt` reading
of its `scripts/ci_validate.py` receipt. The environment receipt is never
validation evidence and never hosted evidence; it reads a binary's own banner.

The committed pool manifests record the Tesseract build that wrote the pools
(`tesseract_versions`); `results/repro/pool_repro_report.json` records the
build that regenerated them and the count of matching worlds. A different 5.x
build is allowed by the registration but is not known to reproduce the hashes;
`make repro-pool` is the test.

When several generator processes run at once, an OpenMP build of Tesseract
oversubscribes the machine. `scripts/verify_pool_repro.py` sets
`OMP_THREAD_LIMIT=1` unless the caller set it; for other parallel generation
(`generate_v22_pool.py --workers`, `run_v2_ablation.py generate --workers`)
export it yourself.

## One world by hand

```bash
uv run malha generate --seed 42 --out results/generated/seed42
uv run malha verify results/generated/seed42
uv run malha eval results/generated/seed42 --arms file_as_is,flag_everything,malha_rules
```

`AGENTS.md` and earlier versions of this file spell the last command
`malha eval --arm <arm> --world <dir>`. The CLI does not accept that form
(`uv run malha eval --help`); `AGENTS.md` is frozen and keeps the old spelling
(D059).

`malha eval` on one world is not a reproduction of a registered row (D124).
The command takes the revenue the fines are computed on from
`truth/company.json`; the registered runner (`scripts/run_v2_ablation.py`)
took it from `world.json`, and every committed row stores that value. The
two differ in the worlds where an injected defect touched a revenue entry.
To see one world priced through both:

```bash
uv run python scripts/posthoc_revenue_field.py price results/generated/seed42
make revenue-field-check    # the committed report, recomputed (under a minute, no pool)
```

Where the difference reaches a committed loss:
`results/v22_revenue_field/SUMMARY.md`.

What to do about the two fields is the owner's choice and is not made
(D136). `docs/REVENUE_FIELD_OWNER_DECISION.md` lists the affected rows by
file and line, four options, and a migration draft under
`migration/revenue_field_draft/` that is measured on scratch copies and not
applied; `make revenue-field-owner-check` rebuilds it.

The legacy pool, the other loss profiles and both paths on every registered
world where the fields differ (D151):
`docs/REVENUE_FIELD_DECISION_ANALYSIS.md`; `make revenue-field-decision-check`
rebuilds it (about two minutes; it needs the tags `prereg-v2` and
`v2.1-corrected-artifacts` in the clone, `git fetch origin 'refs/tags/*:refs/tags/*'`).
The two fields in the filings of every world, every committed priced row, the
v1 worlds looked for, and the D136 draft applied and reversed (D161):
`docs/REVENUE_FIELD_LINEAGE.md`; `make revenue-field-lineage-check` rebuilds it
(a few minutes, one process; it needs the tag `prereg-v2` in the clone and no
network). `make revenue-field-lineage-census-check` is the seconds tier: it
takes the row census again without building a world, and the suite runs the
same function. The census counts no file under `results/ci/` (the closing
order writes there after the lane checks) but scans that slot for priced rows;
one priced row there fails the check rather than silently staling the report.
`scripts/revenue_field_lineage.py fetch-statute` is the one command
that reads the statute page again; the check does not run it.
The draft committed, gated, listed and taken back in a scratch repository, and
every registered clean world priced on each migrated tree (D173):
`docs/REVENUE_FIELD_MIGRATION_REHEARSAL.md`; `make revenue-field-rehearsal-check`
rebuilds it (several minutes, two processes, no network; nothing is applied to
the tree and the scratch repository is deleted). That full rebuild is the
strong worker-only tier. The cheap tier is
`uv run python scripts/revenue_field_migration_rehearsal.py check --no-recompute`,
also run inside the suite: it compares inputs, rendering, the pin census and
the test census without emitting a world. Records of the closing slot are not
pin holders unless they are operational Python programs, so ordinary closing
evidence does not stale the artifact; a repair outside `results/ci/` still has
to be made before validation receipts and the closing order.
Readers, prose and training consequences of the choice, the equivalence
assumptions run against worlds built in memory, the rollback of each option
byte for byte on a scratch copy, and the executed decision that nothing is
adopted (D197): `docs/REVENUE_FIELD_DECISION_DEEPENING.md`;
`make revenue-field-deepening-check` rebuilds it (a few minutes, one process,
no network; nothing is applied to the tree and the scratch copies are
deleted). `make revenue-field-no-adoption` reads the tree and exits 0 while
nothing of the draft is adopted; `make revenue-field-adoption-gate` exits 2
by design; since D202 it is a member of `make lane-check-tier`, which
expects that exit code.
Where each check target added since the wave-12 head runs (D202):
`docs/LANE_CHECK_TIER.md`. `make lane-check-tier` runs the ones that open
nothing under `results/ci/` and is a step of the `extended` tier;
`make lane-check-tier-closed` runs the ones that read it and is a gate of
`make closure-verify`; `make lane-check-tier-check` holds the table and runs
no member; `make lane-check-tier-controls` runs the negative controls.
`make revenue-field-deepening-check` is in neither tier, and that document
says why.
The counts of files in that document
do not include prose under `results/ci/`, which the closing order writes
last; that prose is still read, and fails the check if it names the revenue
or prints an amount (D205). `make revenue-field-deepening-census-check`
takes the counts again on the tree in seconds, builds no world, and is the
function the suite runs; it fails when a lane has added a document, and
`make revenue-field-deepening` is the repair.

Determinism, as a property rather than a promise:

```bash
uv run malha generate --seed 42 --out /tmp/w_a
uv run malha generate --seed 42 --out /tmp/w_b
diff -r /tmp/w_a /tmp/w_b    # must print nothing
```

## One command to a receipt

`make fresh-receipt` clones HEAD with its history into an empty directory,
bootstraps there and runs every step of a tier of `scripts/ci_validate.py`
once (`CI_TIER`, default `full`, which needs TeX; `extended` does not). It
writes `results/ci/validation_receipt.json` and the record of the invocation,
`results/ci/fresh_clone_run.json`. `docs/CI-COVERAGE.md` says what the receipt
covers and what it does not. The older `make fresh-clone-check` stops at its
first failing step, fetches one commit without history and writes no receipt
that `make ci-receipt-check` reads.

For an independent operator rather than this repository's own fresh-validation
writer, `results/repro/thirdparty_readiness/INDEPENDENT_CLONE.md` is the D271
procedure packet: exact-clone steps, a hardware/environment manifest schema, a
durable quiet/interruption capture wrapper and an external attestation intake
schema. It is procedure readiness only. It was not executed by being written,
no external attestation exists in the repository, and a schema-valid future
attestation is still unverified and untracked until independent review.

## What reproduces what

| Artifact | Command | Gate |
|---|---|---|
| spec tables `data/spec/*.json` | `make spec` | extraction exits 0; `git diff data/spec` empty |
| one world | `malha generate --seed N [--defects ids]` | `tests/test_determinism.py`; `malha verify` |
| v2.2 pool design | `uv run python scripts/generate_v22_pool.py design --check` | committed design files re-derived |
| v2.2 pool worlds | `make repro-pool-full` | all world hashes equal the committed manifests |
| v2.2 analysis, tables, figures, `results/v22/SUMMARY.md`, prose macros | `make repro-v22` | byte-identical tracked tree |
| README v2.2 figures | `uv run pytest tests/test_v22_analysis_scripts.py` | README and `SUMMARY.md` agree |
| paper PDF | `cd paper && tectonic malha.tex` | needs `tectonic`; not part of any gate above |
| one writer per generated v2.2 file (D106) | `make writers-check` | each step of `scripts/rebuild_v22.sh` run alone in a scratch copy; no file is left differing from the committed bytes after any step, and the report equals `results/v22/WRITERS.json`; takes as long as `make repro-v22`; not part of `make validate`, whose tests check the committed report against the current step list. `results/v22/SUMMARY.md` has one writer since D115 and the staged list is empty; the committed report is the audit run to its end at the wave-6 integration (D120). |
| the post hoc H5 decomposition as a rebuild step (D126, D131) | `make h5-depth-chain-check` | `scripts/posthoc_h5_depth.py` is one step of `scripts/rebuild_v22.sh`, after every step that writes a file it reads; each input the committed artifact names has the recorded sha256; the one input no step writes is declared; `results/v22/WRITERS.json` names the script the one writer of its five outputs; writes nothing and runs no step; `REBUILD=1` adds the script's own `--check`; also in the test suite (`tests/test_h5_depth_rebuild_chain.py`) |
| arXiv source package | `uv run python scripts/package_arxiv.py` | standalone compile with each engine found; the tarball goes to `results/generated/arxiv/` in the checkout unless `--out` names a file (D106) |
| arXiv package, independent check | `make arxiv-check` | needs `pdflatex`, `bibtex`, `lmodern`, `pdftotext`, `pdfinfo`; two builds byte-identical, sources equal HEAD, files read equal files shipped, no undefined reference or PENDING box, hashes equal `paper/arxiv/MANIFEST.json` |
| Paper preflight (D085) | `make paper-preflight-check` | needs `pdflatex`, `bibtex`, `lmodern`, `pdftotext`, `pdfinfo`, `pdffonts`, `pdftoppm`; metadata, macros, appendix guide, package hashes and layout hold, and the report equals `paper/arxiv/PREFLIGHT.json`; the static part runs in `make validate`, which also fails when a static row of the committed report is not what a static run writes now (D096); the whole check is a step of the `full` tier of `scripts/ci_validate.py` |
| release index `release/v22-exploratory/`, Hugging Face index `release/hf-v2.2/` (D095) | `make release-refresh`, then `make paper-preflight`, then commit `release/` and the preflight | built from HEAD's git objects; `make hf-fresh` says whether the committed indexes and the preflight still describe the source of HEAD, without counting the receipts committed after them, and prints the verdict of `make release-order`, which is the authority (D113; not part of `make validate`); `tests/test_release_packaging.py` and `tests/test_hf_artifacts.py` rebuild each index from the commit it names |
| closing a release head (D107) | `make release-order`, then the command it prints; `make release-close` at a head it calls `closed`; `make release-closure-check` | `docs/RELEASE_ORDERING.md` is the runbook: index, preflight, cross-gzip receipt, CI receipts, closure record, one commit each; `release-close` rebuilds from the index's commit, reads the public remotes without a token and uploads nothing; the record is `results/ci/RELEASE_CLOSURE.json`; none of these is part of `make validate`, whose test suite holds the branch-independent part (`make release-order-check`) |
| Hugging Face upload (D095, D107, D113) | `make hf-publish` | refuses a head that `make release-closure-check` does not pass, with or without a token; `--allow-stale` is accepted with `--dry-run` only; needs a token already on the machine (`HF_TOKEN` or `hf auth login`), otherwise exits 3 after the dry run; rebuilds from the index's commit and requires byte equality with the index (D079), no blocker in `release/hf-v2.2/UPLOAD_PLAN.md`; writes `release/hf-v2.2/UPLOAD_RECEIPT.json`. Never run against the real hub |

## Known gaps

- **Legacy v2 pool (seeds 501–530).** `scripts/run_v2_ablation.py generate`
  rebuilds it under `results/v2/pool/` (gitignored), but no committed manifest
  carries its world hashes, its manifests record the requested OCR backend
  rather than the one used, and D053 records a scripted row on seed 501 that
  did not reproduce. There is no byte-level check for this pool. Do not rerun
  the legacy scripted arms into `results/v2/` (D053).
  On the current tree `generate` emits gen 2.2 worlds for these seeds, which
  are **not** the legacy worlds: an injector change moved defects on the
  seeds the diagnosis artifact lists, and on seed 521 onto a J100 aggregate row the oracle does not
  read, so `gate` fails there (D059, traced in D069). The legacy defect lists
  and the passing `clean` gate do reproduce from the source at the
  `prereg-v2` and `v2.1-corrected-artifacts` tags:
  `uv run python scripts/diagnose_legacy_seed521.py build --check` reruns the
  comparison against `results/repro/legacy_v2_seed521_diagnosis.json`.
  The two changes that diagnosis asks of a future generator are prototyped
  outside `src/` and measured, not adopted (D084,
  `docs/V3_SEED521_DESIGN.md`): `make seed521-design-check` rebuilds
  `results/v3_design/seed521_design.json` and fails on drift.
  A sweep of every class's injector targets against the frozen gate, and
  prototypes of the ledger and no-op changes that entry named, are in
  `docs/V3_COVERAGE_DESIGN.md` (D094, post hoc, not adopted):
  `make coverage-design-check` rebuilds
  `results/v3_design/coverage_sweep.json` and fails on drift.
  Both designs composed into one exploratory generation path outside
  `src/`, with the gate inside generation and a draft patch checked against
  a scratch copy of `src/`, are in `docs/V3X_SEED521_OVERLAY.md` (D099, post
  hoc, not adopted): `make seed521-overlay-check` rebuilds
  `results/v3x_seed521/REPORT.json` and fails on drift (minutes).
  The scripted floors on those worlds under the frozen and the patched
  engine, and the gate as a second draft patch (D121, post hoc, not
  adopted): `make seed521-migration-check` rebuilds
  `results/v3x_seed521/migration/REPORT.json` and fails on drift (minutes).
  The adoption rule read with the registered runner's revenue input (D122,
  post hoc, not adopted): `make seed521-postanchor-check` rebuilds
  `results/v3x_seed521/ADOPTION_POSTANCHOR.json` and fails on drift (minutes).
- **Model arms** — tier 4 above.
- **Training runs** (`training/`, SFT/GRPO) are diagnostic, GPU-bound and not
  covered by any command here.
- **Platforms.** The fresh-clone check has been run on linux-64 only.
- **Registration tags.** A shallow or fresh clone may not carry `prereg-v3`;
  `generate_v22_pool.py generate` then refuses the registered slices. Tier 3
  does not need the tag because it never writes a registered pool.

## Version pins

- `uv.lock` — Python dependencies; `scripts/bootstrap.sh` syncs with `--locked`
  and fails on a stale lock.
- `.python-version` — the interpreter uv selects.
- `tools/tesseract5-linux-64.lock` — Tesseract, Leptonica and traineddata.
- `GEN_VERSION` in `src/malha/forge/__init__.py` — cite it with any number.
- Spec tables carry `source_sha256`.
