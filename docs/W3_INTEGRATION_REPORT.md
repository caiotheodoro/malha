# Wave-3 integration report — malha

Branch `hillclimb/w3-integrated-malha`, from `hillclimb/w2-integrated-malha`
at `228bb9ba`. Date of the entries: 2026-11-30. Decision entry: D087.

**Accepted checkpoints: 9 of 10.** Nothing was tagged, uploaded, deposited or
submitted, and no pull request was opened. No frozen file and no sealed result
input is edited (`make frozen-gate`, below). The integration ran no episode
and rescored none. Result numbers are not repeated in this report; each line
names the file that holds them.

## Checkpoints

Each lane was read as one checkpoint: the diff against the wave-2 head, the
evidence it committed, what it says it did not do, whether it touches a
frozen path, and what it does to the gates. Worker heads are the remote
branch heads `hillclimb/w3/malha-<lane>` at the time of the merge.

| # | Lane | Head | Verdict | Entry | What it adds | What it does not show |
|---|---|---|---|---|---|---|
| 1 | `overlay-agent-harness` | `7c195a01` | merged | D078 | Paired control/overlay harness outside `src/`; protocol, pool manifest and plan committed before any agent row (`b1573542`); a pilot on one agent variant and one model. `results/v3_overlay/`, `docs/V3_OVERLAY_HARNESS.md` | Post hoc, one model family, a pilot. Not a registered contrast. The protocol's stated minimum of pairs and its exclusions are in `results/v3_overlay/ANALYSIS.json` |
| 2 | `hf-determinism-fix` | `c5eac3d1` | merged | D079 | Build metadata leaves the Hugging Face folder; a commit-invariant digest; `verify` refuses the old layout; mutation tests. Removes the cause of the wave-2 failing test | Compressed archive bytes still depend on the zlib build; the index says so (`COMPRESSOR_DEPENDENT_*`) |
| 3 | `full-green-ci` | `9844ae50` | merged | D080 (entry written by the integration) | `scripts/ci_validate.py`: every validation step run separately, failing tests named; workflow on `hillclimb/**`; one hosted run observed and its receipt stored | The lane had no green run. Its hosted receipt is red by design of the record |
| 4 | `missing-cells-depth` | `d9ab26cc` | merged | D081 | Budget guard hardened; four of the eight open cells measured, rows written only under `results/v22/missing_cells/measured/`; `MEASURED.json`, run journal | Post hoc. Not merged into the sealed lane files, the registered tables or the paper's numbers. Four cells remain open. The lane's head failed two tests of the D070 backtest (fixed here, see below) |
| 5 | `fp-audit-instrument` | `8de7981a` | merged | D082 | Blind review program, readiness check, practice set, reconciliation lock. `scripts/fp_review.py`, `results/v22/fp_audit/` | **No human verdict.** The hand audit is still not done. The lane did not finish a full suite or a complete live image check |
| 6 | `preregv3-provenance` | `143b3781` | merged | D083 | `prereg-v3` content-hash proof checkable without git or a remote; wording gate inside `make provenance-gate`; owner runbook | The tag is still absent from the remote. The registration **date** remains uncheckable. Nothing was tagged |
| 7 | `seed521-v3-design` | `edc48a86` | merged | D084 | Design prototype outside `src/` for the legacy seed-521 gate failure, with measured counterfactuals. `results/v3_design/seed521_design.json` | Not adopted. `src/` is unchanged; the legacy failure stands |
| 8 | `paper-final-read` | `62972110` | merged | D085 | Generated paper preflight (`paper/arxiv/PREFLIGHT.json`), navigation corrections, deposit references regenerated from `refs.bib` | No claim changes. Not compiled on arXiv's TeX Live |
| 9 | `adversarial-v22` | `cc555d6b` | merged | D086 | A rule that opens no scan is scored on the delivery-cutoff class and matches the registered H5 margin. Carried into abstract, limitations and conclusion. `results/v22/posthoc_positional/` | Post hoc. The registered H5 reading is unchanged; the paper now states both. This weakens what H5 can be read as showing, and is merged for that reason |
| 10 | `hf-release-execute` | `cd3ccb56` | **not merged** | none | Index freshness check, one-command publish with a stand-in hub | See below |

### Why `hf-release-execute` was not merged

- It is written against the `malha-hf/1` folder that still holds
  `BUILDINFO.json`. It tolerates machine-dependent bytes by comparing a list
  of manifest keys and offers `--accept-machine-bytes`, which rewrites the
  committed index. D079 removes that file from the folder and compares the
  whole folder. The two lanes change the same functions of
  `scripts/build_hf_artifacts.py` and `tests/test_hf_artifacts.py` in opposite
  directions. Reconciling them means rewriting the publish check against the
  D079 digest. That is new work with new tests, not conflict resolution, and
  doing it here would have meant choosing how strict the publish gate is.
- By its own decision entry: `make hf-fresh` fails at its head, one committed
  index test fails, the index refresh did not complete, and no command of the
  plan was accepted by the real hub (no credential on the machine).
- Worth porting in a later wave, on top of D079: the freshness check, the
  round trip against the local `SHA256SUMS` (a real defect of the D076 plan),
  and the blocker that the source commit be reachable on GitHub.

## Decision numbers

Nine lanes appended `D078`; `full-green-ci` wrote no entry but labelled its
files `D078`. None edited an earlier entry. By the D067 rule the entries are
numbered in merge order (table above). `overlay-agent-harness` keeps D078:
`results/v3_overlay/PROTOCOL.json` carries the number and was committed
before the agent rows, and the run journal names that commit, so its bytes
were left alone.

For every other lane the number was changed in the files the lane added or
changed, in one commit on top of the lane head (local branches `int/<lane>`,
commits titled "Integration: lane … renumbered D078 -> D0NN"), and then
merged. Worker commit messages in the history still say D078; they are not
rewritten. `results/ci/github_actions_receipt.json` and
`results/ci/github_observation.json` are records of a hosted run: the
renumbering commit changed their `decision` label, and the integration
restored the lane's bytes (`bc08c7cc`).

## Edits made by the integration

- `docs/DECISIONS.md`: D080 written for `full-green-ci` from the lane's own
  files; D087 for the integration. Conflicts were appends, kept in merge
  order.
- `Makefile`: targets of six lanes combined. `validate` keeps all four
  prerequisites; `provenance-gate` gains the D083 proof check. No gate was
  removed or loosened.
- `scripts/build_hf_artifacts.py`: `results/v22/missing_cells/measured/`
  added to the prefixes that get no loose copy. D081 says the post hoc rows
  are not added to the Hugging Face package; without this the D076 rule
  (`results/v22/` loose) would have copied them. They are still inside the
  commit bundles, as every tracked file is. D081's sentence therefore holds
  for the loose copies only; D087 says so.
- `scripts/v22_missing_cells_backtest.py`: the D070 backtest read its prefix
  shares from the plan's current counts. With a cell completed by D081 a
  share became one, the target was empty and the script raised. Two tests
  failed, on the merged tree and on the lane head (checked in a scratch
  worktree of `d9ab26cc`). The shares now come from the sealed lane files.
  The backtest rows are byte-identical to before; the list of open cells
  loses the four cells that are no longer open. Dropping the completed
  cell's share was tried first and rejected: it narrowed the range reported
  for the cell still open.
- `docs/CI-COVERAGE.md`: the sentence that no decision entry exists now
  points to D080.
- Regenerated at the integrated head, not taken from any lane: the decision
  range macro and tag statement (D073), `paper/malha.pdf` (pdfLaTeX via
  latexmk) and its copy `paper/malha_v22_draft.pdf`,
  `paper/arxiv/MANIFEST.json`, `paper/arxiv/PREFLIGHT.json` and
  `docs/PAPER_PREFLIGHT.md`, `release/v22-exploratory/`, `release/hf-v2.2/`
  including the dry-run plan and the public remote state.
  `scripts/rebuild_v22.sh` on the merged tree changed no tracked file.

## Validation on the integrated tree

Pinned Tesseract 5.5.5, Python 3.12, pdfLaTeX and tectonic 0.15.0 on the
integration machine.

**No green receipt is committed for the pushed head.** A second full pass
(`scripts/ci_validate.py run --tier full
--frozen-base origin/hillclimb/w2-integrated-malha`) was started at
`bddc0f80`, the commit before this paragraph was corrected, and was stopped
at the integration deadline during `repro-v22`. Before it was stopped: lint
passed; the test step passed with no failure (the count is in the run log,
which is not committed); privacy gate, provenance gate and the frozen gate
against the wave-2 head passed. `repro-v22`, the pool sample, the export,
realism, missing-cells and arXiv checks were **not** completed in that pass,
so `results/ci/validation_receipt.json` does not exist and
`make ci-receipt-check` fails. `make validate` is the first four of those
steps; it was not run as one command. What was seen earlier:

- First full pass, at `28a34ce2` (all nine lanes merged, PDFs, manifest and
  preflight regenerated; indexes not yet rebuilt). Lint passed. Tests: three
  failed, each named in the log:
  `tests/test_hf_artifacts.py::test_committed_index_rebuilds_from_its_commit`
  (expected: the builder's skip list had changed and the index had not yet
  been rebuilt) and the two D070 backtest tests described above. Privacy
  gate, provenance gate, frozen gate against the wave-2 head, the pool
  sample and the export check passed. `repro-v22` in that pass is not
  evidence: files were edited under it while it ran. The pass was stopped
  during the realism check.
- `scripts/rebuild_v22.sh` alone, on the clean merged tree before that pass:
  no tracked file changed.
- `scripts/verify_arxiv_package.py`: the package compiles standalone with
  both engines; manifest written.
- `scripts/paper_preflight.py`: every check holds; the notes it prints
  (underfull boxes, Type 3 fonts from figures, hyphens for minus in
  generated tables) are in `docs/PAPER_PREFLIGHT.md`.
- `make hf-check`: the folder built from `d1fa7c52` holds against manifest
  and index. `make hf-plan`: dry run, credentials absent, no blocker,
  nothing uploaded.

A hosted run: the workflow now triggers on this branch. Whether GitHub
Actions ran it, and with what result, is recorded in
`results/ci/github_observation.json` and
`results/ci/github_actions_receipt.json` if the observation was made after
the push; `docs/CI-COVERAGE.md` explains the files. Until a hosted receipt
for this branch replaces the lane's, `make ci-receipt-check` reports the
hosted receipt as stale and red. That is the check working, not a regression.

Not run: the full 270-world `make repro-pool-full`; any provider-backed
episode; compilation on arXiv's TeX Live; any Hugging Face upload; the
overlay pool rebuild beyond its sample check; `fp_review.py readiness` with
a live pool.

## Wave-2 open items

| Wave-2 item | State after wave 3 | Where |
|---|---|---|
| `make validate` not green at the pushed head; failing test not named | Named (`test_committed_index_rebuilds_from_its_commit`) and its cause removed. Whether the wave-3 head is green: the committed receipt | D079, D080, `results/ci/` |
| GitHub Actions workflow not observed running | Observed on the lane branch (red, the test above). A run on this branch: see `results/ci/github_observation.json` | D080 |
| Hand audit of sampled false positives | **Open.** Instrument added; no person has judged; a second rater is still needed | D082, `scripts/check_v22_fp_verdicts.py` |
| Eight unmeasured cells | Four measured post hoc outside the sealed inputs; **four open** | D081, `results/v22/missing_cells/MEASURED.json`, `PLAN.json` |
| `prereg-v3` absent from the remote | **Still absent.** Content-hash proof without git; date uncheckable; owner runbook; the tag must not be recreated by anyone but the owner from the original object | D083, `docs/PREREG_V3_TAG_RUNBOOK.md` |
| Legacy seed-521 gate failure | **Stands.** A design with measurements exists outside `src/`; not adopted | D084 |
| Overlay question left by D068 | Pilot answer on one model family, post hoc | D078 |
| Hugging Face upload | Not done; no credential. The publish path of lane 10 is not merged | D087 |

## Limits that stay visible

- Every wave-3 result is post hoc. No registered point, interval or decision
  moves. D086 is unfavourable to the reading of H5 and is in the abstract.
- The four cells measured under D081 are outside the registered analysis and
  are not pooled with it.
- D078's pilot covers one agent variant and one model; its own report gives
  the exclusions.
- The integration judged the lanes by their diffs, their committed evidence
  and the gates. It did not rerun any provider call, so rows measured by
  D078 and D081 are taken as the lanes committed them. For D078 the
  protocol file was checked to be unchanged since the commit made before the
  first agent row; the rows themselves were not reproduced.
- The lane's hosted CI record keeps the label `D078` inside its JSON; the
  entry is D080.
