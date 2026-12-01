# Wave-5 integration report — malha

Branch `hillclimb/w5-integrated-malha`, from `hillclimb/w4-integrated-malha`
(`ea90a709`). Decision entry: `docs/DECISIONS.md` D109. Nothing was tagged,
uploaded, deposited, submitted to arXiv or opened as a pull request.

This file is part of the tree the receipts are about, so it cannot quote
them. What ran at the closed head, with its outcome, is in
`results/ci/W5_CLOSING.md` and the receipts next to it; `make
ci-receipt-check-all` says whether they describe the commit you are reading.
If `results/ci/W5_CLOSING.md` is absent, the closing procedure was not
completed and the head is not closed. (The wave-4 report made the same
deferral to a file that was then never committed; that was the wave-4
verifier's second blocking finding.)

## Checkpoints

Ten lanes were evaluated: diff against the base, evidence committed, wording,
frozen paths, gate and test changes. Ten were merged; none was rejected.
Every lane had submitted itself as *not* a checkpoint, for one shared reason:
the full test suite or `make validate` had not finished on a machine shared
with the other lanes. That is a missing validation, not a defect of the
change, so each lane was judged on its diff and its targeted checks, merged,
and the suite was then run on the merged tree (below). Had a lane's merge
failed there in a way its own content caused and a small wiring fix could not
close, the merge would have been reverted.

Every lane leaves `src/`, `taxonomy.json`, `CONTRACTS.md`, `AGENTS.md`,
`PRE-REGISTRATION*.md` and the sealed inputs untouched (`make frozen-gate
BASE=origin/hillclimb/w4-integrated-malha` at the integrated head), every
lane only appends to `docs/DECISIONS.md`, and no lane removes or loosens an
existing test.

| Entry | Lane | Head | What it adds | What it does not show |
|---|---|---|---|---|
| none (D090 procedure) | `ci-receipt-close` | `f1696499` | `results/ci/W4_CLOSING.md`, its renderer, and the two hosted receipts of the wave-4 head fetched byte for byte. Changes `results/ci/` only. | A local receipt for the wave-4 head: its local full-tier run had not finished, and the record says "no" for that reason. |
| D099 | `seed521-overlay-implementation` | `4adf7525` | The D084/D094 seed-521 design composed as an overlay outside `src/`, a protocol committed before the report, a patch kept as a draft under `migration/`. | Any agent measurement. The patch is not applied to `src/`. |
| D100 | `d097-framing-precision` | `cb1b2898` | The D097 paragraph and the D088 cell of the wave-4 report reworded to what their own tables say; new macros from the same artifact. | No new measurement. Closes wave-4 residuals 1 and 2. |
| D101 | `adversarial-statutory-frame` | `5c6b73e4` | A post hoc reading of how the art. 12 pieces are charged (unreduced, per defect), from the frozen contract and loss code, with macros. | The reduced-factor profile was not run; it is defined in the frozen code and used by no committed result. |
| D102 | `fp-blinding-correction` | `2500b326` | A blind view of the false-positive packet that withholds the labels the D092 audit found legible, and an audit of that view. | No reviewer has read it. No verdict exists. |
| D103 | `preregv3-provenance-close` | `69f157a9` | The whole closure of the recorded `prereg-v3` tag embedded and checked without git; the push preflight run over it. | The tag is not pushed. The verdict is that an owner waiver is required. The registration is still not dated by a public ref. |
| D104, D105 | `missing-cells-measurement` | `edf60ea1` | More transcripts of one missing cell, a bounded runner (`--max-wall-min`, `--stop-file`), the post hoc reports rebuilt. | The cell is not complete; every row is labelled post hoc and outside the registered analysis. |
| D106 | `generated-builder-unification` | `1963d1c1` | One writer per generated v2.2 table; the arXiv packager's default leaves `/tmp`; a writers audit script. | A completed audit in the lane; the integration ran it (below). |
| D107 | `hf-ordering-release` | `e1f98af6` | The order in which a head is closed (index, preflight, cross-gzip receipt, CI receipts), a verdict that can hold at one commit, `make hf-publish` asking for it. | Any upload. No command of the plan has been accepted by the hub. |
| D108 | `fresh-repro-single-receipt` | `215480e3` | `make fresh-receipt`: one validation run in a fresh clone; three fixes it met. Entry written by the integration. | A finished fresh-clone run in the lane. Closes wave-4 residuals 4 and 5 as tooling. |

## Renumbering

Eight lanes numbered their entry D099 and one of them a second D100. They are
numbered in merge order (D067). `seed521-overlay-implementation` keeps D099:
`results/v3x_seed521/PROTOCOL.json` carries the number, hashes the scripts,
and was committed before the report. For each other lane the number was
replaced in the files the lane added or changed (never in a generated file
that several lanes rebuild, and never in an embedded blob of D103), as one
commit on top of the lane head before its merge. Generated records that
carry the label were then held to their generators on the merged tree:
`scripts/posthoc_art12_reading.py --check`, `scripts/posthoc_tax_base.py
--check`, `scripts/fp_blind_view.py --check`, `scripts/fp_blind_view_audit.py
--check`, `scripts/v22_missing_cells.py plan --check` and `journal --check`,
`scripts/build_v22_missing_cells_measured.py --check`. Each passed without a
rebuild.

## Conflicts and wiring

- `docs/DECISIONS.md`: appends only, kept in merge order.
- `Makefile`: one conflict in the `.PHONY` list (D099 and D106); both kept.
- `scripts/package_arxiv.py`: D106 and D108 both moved the default output out
  of `/tmp`. D106's path (`results/generated/arxiv/`) and atomic write are
  kept; the D108 test and one sentence of `docs/CI-COVERAGE.md` were changed
  to name it. The property the test holds (inside the clone, ignored by git,
  no `/tmp` literal) is the same.
- `tests/test_framing_precision.py` (D100) against `paper/malha.tex` (D101):
  the test forbids a typed digit in two sentences; D101 put a decision
  reference in parentheses into one. The test now drops a reference of that
  form before looking, as it did for `H1`–`H5`.
- `tests/test_prereg_v3_proof.py` against the D103 heading: the test counted
  headings containing the wave-3/4 lane name, of which the D103 lane's name
  is an extension. It now matches the name with its quotes.
- D103 against D106: the `prereg-v3` closure resolved
  `tests/test_v22_runner.py` from the tree, and D106 changes that file. The
  closure was re-exported from a repository that holds the tag; it embeds
  that one file more. `tests/test_prereg_v3_closure.py` (the without-git
  test) failed before the re-export and found this.
- D106's writers audit had never finished. It was run on the merged tree
  (`make writers-audit`): nothing differs after the last step; one file,
  `results/v22/SUMMARY.md`, is short of the committed bytes between the step
  that writes it and the later step that appends the post hoc section
  (D072's design). The audit reported that as an undeclared divergence and
  failed. D109 declares it in the script's `STAGED` list, the observation
  was reclassified without rerunning a step, and `results/v22/WRITERS.json`
  is committed. This is a decision of the integration and is the one place
  where it did more than wire lanes together; it is reversible by emptying
  the list.
- Generated files that more than one lane rebuilt (PDFs, arXiv manifest,
  paper preflight, decision-range macro, tag statement, release indexes)
  were taken from no lane and rebuilt at the integrated head, in the order
  of `docs/RELEASE_ORDERING.md`.

## Wave-4 verifier findings

| Finding | Status |
|---|---|
| Blocking 1: `make ci-receipt-check` red at the integrated head, local receipt missing | The D090 procedure is repeated at this head. Outcome: `results/ci/W5_CLOSING.md`. |
| Blocking 2: the wave-4 report points to a missing `results/ci/W4_CLOSING.md` | The file exists (`ci-receipt-close`). It records the hosted receipts of the wave-4 head and that no local receipt was written for it. |
| 1, 2: wording of D097 and of the D088 cell | D100. |
| 3: `make hf-fresh` stale, `make hf-publish` needs `--allow-stale` | D107: `make release-order` is the verdict that can hold; `make hf-fresh` is unchanged and still answers its narrower question. |
| 4: `make overlay-check` fails in a clone without `results/generated/` | D108. |
| 5: no single-invocation local receipt | D108 adds the command. Whether such a receipt exists for this head: `results/ci/`. |
| 6: hosted frozen gate compares with the default snapshot | Unchanged. The local receipt names the base it used. |

## Validation

Run on the merged tree before this file was committed, on a machine shared
with other jobs (so durations mean nothing):

- The full test suite once on the merge of all ten lanes. It failed in eleven
  tests. Seven read a generated file that is rebuilt after the merges
  (decision-range macro, tag statement, arXiv manifest, paper preflight,
  cross-gzip receipt against the index). Two were the cross-lane test
  conflicts above. One was the closure test above. One
  (`tests/test_prereg_v3_remote_anchor.py`, the "tree without git" test)
  failed because that run's temporary directory had been placed inside the
  checkout, so the copy it makes was inside a git work tree; this was the
  integration's choice of `TMPDIR`, not the lane's code. The suite's
  next full run is the closing run, recorded in the receipts.
- `make lint`, the frozen gate with sealed inputs against the wave-4 head,
  and the generator checks listed under Renumbering.

What the closed head passed is not stated here; see the first paragraph.

## Not done, and limits

- The `prereg-v3` tag is not pushed and no file says it is.
- Nothing is on the Hugging Face hub; `make hf-publish` was not run with a
  credential.
- No reviewer has read the false-positive packet; no verdict file exists.
- D099 measures no agent; the seed-521 confirmatory design remains a design.
- The D101 reading is post hoc and changes no registered number.
- The hosted jobs have no `tectonic`, and compare frozen paths with the
  workflow's default base.
- The fresh-clone command with a `--workdir` or `--tmpdir` inside a git work
  tree would meet the "tree without git" failure described above;
  its default is the machine's temporary directory.
