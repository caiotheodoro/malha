# Wave-2 integration report — malha

Branch: `hillclimb/w2-integrated-malha`, from `hillclimb/w1-integrated-malha`
(`3b2df2f7`). Date: 2026-11-30. Decision record: D077 in `docs/DECISIONS.md`.

Accepted checkpoints: **9 of 10 merged whole**; the tenth
(`adversarial-readiness`) was **ported in part**, not merged. Nothing was
tagged, uploaded, deposited, submitted to arXiv or opened as a pull request.
No episode was run and no registered point, interval, decision or status
changed. This file repeats no result number; results are in the artifacts.

## Checkpoints

| Lane | Worker head | Entry | Verdict | What it adds |
|---|---|---|---|---|
| generator-integration | `797f2086` | D068 | merged | generator-realism audit and v3 overlay diagnostics, `make realism-audit` / `realism-check` |
| seed521 | `cac85350` | D069 | merged | diagnosis of the legacy v2 seed-521 gate failure; `src/` not patched |
| missing-cells-measure | `43bf4a18` | D070 | merged | backtest of the cost estimator and guard; no cell measured |
| fp-adjudication | `036c9220` | D071 | merged | evidence sheets and verdict checker; no verdict entered |
| h5-prose-integration | `67943efd` | D072 | merged | generated digest carries D062–D065 into paper, README, SUMMARY |
| provenance-consistency | `73eab232` | D073 | merged | tag statements generated from the tag audit, checked by `make validate` |
| release-index | `64759456` | D074 | merged | one packaging engine; index regenerated from this branch |
| arxiv-package | `7c5efd6a` | D075 | merged | independent verifier of the arXiv source package; nothing submitted |
| hf-v22-artifacts | `40a618c2` | D076 | merged | Hugging Face v2.2 folder builder, index, dry-run plan; nothing uploaded |
| adversarial-readiness | `f92c5993` | — | ported in part | corrected stale sentences and a regression test |

For every lane: the diff against the base touches nothing under `src/`,
`taxonomy.json`, `CONTRACTS.md`, `AGENTS.md`, `PRE-REGISTRATION*` or the sealed
result inputs; each lane's `docs/DECISIONS.md` begins with the wave-1 file byte
for byte and only appends.

### Why `adversarial-readiness` was not merged whole

It and `h5-prose-integration` both carry the D065 date-tolerant-floor
measurement into the paper, each with its own macros, table, paragraph and
SUMMARY section. Merging both would print one measurement twice from two
generators. D072 is kept because it also carries D062, D063 and D064. Taken
from `adversarial-readiness`: corrected sentences in `docs/HANDOFF.md`,
`llms.txt`, `paper/blog.md` and the README lead, a clause in the paper's
contribution list and discussion, and its regression test in reduced form
(`tests/test_h5_date_floor_disclosure.py`). Not taken: its generator changes,
its table and macros, its PDFs, its decision entry.

## Decision numbers

All ten lanes appended an entry numbered D068. D001–D067 are unchanged. The
appended entries are numbered in merge order (table above) and D077 is the
integration entry. Each lane's scripts, tests and docs were changed with its
heading and its generators rerun, so generated files carry the number their
generator writes.

## Edits made by the integration

- `Makefile`: targets of four lanes combined; `validate` keeps every gate.
- `paper/malha.tex`, `paper/V22_HOOKS.md`: D072 and D073 both kept; the
  decision range in the paper is the generated macro.
- `scripts/build_hf_artifacts.py`: reads the built-in gate counts from the key
  D074 moved them to. Before this, `make hf-artifacts` failed on the merged
  tree.
- `tests/test_hf_artifacts.py`: the rebuilt manifest is compared in full except
  the size and hash of `BUILDINFO.json`, which D074 made depend on the building
  clone's checked-out revision. The entry must still be listed.
- `tests/test_v22_posthoc_digest.py`: requires the generated decision range
  and no typed one (D072 required a typed range; D073 forbids it).
- `tests/test_h5_date_floor_disclosure.py`: reduced port, see above.
- Regenerated: tag audit and statement, PDFs, arXiv manifest, release index,
  Hugging Face index.

No gate was removed or loosened. Two test assertions changed by lanes are kept
and are listed in D077 (D073: an assertion that required a sentence the tag
audit contradicts; D072: SUMMARY equality split into two tests).

## Validation on the integrated tree

Run on this branch with the pinned Tesseract 5.5.5 (`make tesseract5`),
Python 3.12, 8 cores:

- `make validate`: **not green at the pushed head.** Three full runs:
  (1) on the merged tree before the wiring edits: 483 passed, 2 failed (both
  between lanes; they are the two test edits listed above). (2) at `93d8cc60`:
  exit 0, ruff clean, 485 passed, hygiene, key-shape and privacy gates with 0
  findings, tag audit ok, provenance consistency ok; that tree held the three
  half-rebuilt tables described below. (3) at `952a3153`, after the tables
  were restored and the indexes regenerated: ruff clean, **484 passed, 1
  failed**; `make` stopped at the test step, so the privacy and provenance
  gates did not run in that invocation. The name of the failing test was not
  captured (the log was overwritten). At that commit the committed Hugging
  Face upload plan named an older source commit than the regenerated index;
  the plan was regenerated in the following commit. Whether that was the
  failing test is an inference and was not confirmed: no full run was
  completed after it.
- `make frozen-gate BASE=origin/hillclimb/w1-integrated-malha` and
  `BASE=origin/v22-exploratory-snapshot`: ok, 14 paths, sealed inputs included.
- `make repro-v22` at `952a3153`: rebuild byte-identical to the committed artifacts.
- `make realism-check` (full audit rebuild): current.
- `make export-check`, `make release-check`: ok.
- `make arxiv-check`: package equals the committed manifest; compiles
  standalone with pdfLaTeX and tectonic 0.15.0.
- `make hf-check`: folder holds against manifest and index. `make hf-plan`:
  dry run, credentials absent, nothing uploaded.
- `scripts/v22_missing_cells.py plan --check`: current at `952a3153`.
  `scripts/v22_missing_cells_backtest.py --check`,
  `scripts/build_v22_fp_evidence.py --check` (offline),
  `scripts/build_v22_fp_audit.py --check`: current when run after each
  lane's merge; the last two also run inside `rebuild_v22.sh`.
  `scripts/check_v22_fp_verdicts.py` reports the hand audit is not done.
- The packaging, frozen, export and realism checks above were last run at
  `952a3153` (realism at `154071a8`). Commits after `952a3153` change only
  `release/hf-v2.2/` plan files and this report.
- `latexmk -pdf` on `malha.tex` and `malha_v22_draft.tex`: exit 0;
  `scripts/check_paper_layout.py --log`: 0 layout problems, no overfull box or
  undefined reference in the log.

One integration mistake, corrected: a commit was made while a rebuild was
still running and stored three half-rebuilt tables under `results/v22/tables/`.
The next commit restores them; they are byte-identical to the wave-1 base.

Not run: the full 270-world `make repro-pool`; the GitHub Actions workflow
(not observed running); any provider-backed episode; compilation on arXiv's
TeX Live; the Hugging Face `--execute` path.

## Wave-1 findings

| Finding | State | Where |
|---|---|---|
| D062, D063, D065 not cited from paper/README/SUMMARY | closed | D072 |
| Documents denied that a second date floor was run | closed | D072, port from adversarial-readiness |
| Tag statements contradicted by the tag audit | closed | D073 (D058 not edited; one sentence superseded) |
| Release index built from an old commit, two release tools | closed | D074 |
| Legacy seed-521 gate failure not explained | diagnosed, not fixed (`src/` frozen) | D069 |
| Generator-realism lane not merged | closed | D068 |
| Hand audit of sampled false positives | **open**: needs a person and a second rater | D064, D071 |
| Eight missing cells | **open**: no provider credential, none measured | D066, D070 |
| `prereg-v3` absent from the remote | **open**: freeze checkable by content hash only | D073 |
| CI workflow not observed running | **open** | — |

## Limits that stay visible

- The v2.2 oracle guard failed; everything is exploratory.
- The date-tolerant floor is post hoc. The registered H5 is unchanged; against
  the tolerant floor the contrast is not resolved.
- No agent was run on v3 overlay worlds; any effect on agent false positives
  is unmeasured (D068).
- The legacy pool is not reproducible from the current tree (D069).
- The cost guard can be overshot with a short reference (D070).
- Some sampled citations in the evidence sheets do not resolve by program;
  the reviewer has to look by hand (D071).
- The stale-claim check matches sentence shapes; a differently worded false
  tag claim would pass (D073).
- The previous D061 release index is not rebuildable under the stricter gate
  and was replaced (D074).
- The arXiv tarball hash depends on the installed `plainnat.bst`; arXiv
  metadata is not prepared (D075).
- The release, Hugging Face and tag-audit indexes name the commit they were
  built from, which is an ancestor of the commit that stores them.
- The reduced H5 disclosure test and the three wiring edits above are the
  integration's own work and were checked only by the runs listed here.
