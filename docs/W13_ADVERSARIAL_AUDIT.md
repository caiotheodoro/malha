# Wave-13 integrated head: adversarial audit (wave-14 lane `adversarial-w13-closure-release-audit`)

POST HOC. Decision entry: `docs/DECISIONS.md` D210 (the lane's number; an integration
may renumber). Audited head: `AUDITED_HEAD` of `scripts/w13_adversarial_audit.py`, the
head the wave-13 verifier reported on with the verdict ready. Every count and reading
is in `results/audit/w13_adversarial/AUDIT.md` (generated; `make w13-adversarial-audit`,
`make w13-adversarial-audit-check`). This note types none.

## Findings, and what was done

| # | finding | done |
|---|---|---|
| 1 | The hosted run of the final head is a success on a second attempt. The list of runs of a commit gives the last attempt only, and no program under `results/ci/` reads an earlier one. The re-run started one job; the other job's result, and its receipt, are the first attempt's. The first attempt left an artifact with the name of the full-tier receipt and no receipt in it; `final_head_evidence.py` takes the first artifact the listing gives for a name. The default listing of jobs gives steps without a conclusion in a job it calls a success, which `run_problems` refuses. No file of the audited head names the run (the verifier, not blocking, 4). | The run is stored with every attempt, its jobs and its artifacts (`scripts/w13_adversarial_audit.py observe`, one answer of the API, no receipt bytes). `check` refuses a stored final-push observation of a re-run run without such a file. No program under `results/ci/` is changed. |
| 2 | A closed head is a fixed point of the order's own steps, not of every generated record: the census of D197 read prose under `results/ci/`, which the order writes last (the verifier, not blocking, 1). | The census does not read `results/ci/`; record, package and document rebuilt. `check` fails if it reads the layer again. |
| 3 | README first screen: "is not cheaper" where the field is `not_resolved` (the verifier, not blocking, 2). | Sentence says the field and the side of the mean; `scripts/w12_adversarial_audit.py` holds it to both. |
| 4 | Check targets of five lanes are in no aggregate (the verifier, not blocking, 7); finding 2 is what that cost. | `make w13-unaggregated-checks` runs them. In no tier. |
| 5 | The tracked pool receipt was held to forty hex digits for its commit: a receipt typed about a commit no clone holds read as well as a written one. | `scripts/repro_pool_env.py check` requires the tracked receipt's commit in the history of HEAD. |

## Attacked, declared and left

- **A local final-head bundle** (`results/ci/final_head_export.py verify`): a bundle whose
  case ids are all invented, and one with no case list, are consistent without
  `--collected`. The program says each time that consistent does not show a run took
  place; the probes show the distance. Not changed: the program is the closing layer's.
- **A pool receipt typed about a real commit** fits every rule. The header of
  `scripts/repro_pool_env.py` says what a probe cannot do; this is the same for the
  report. The tier receipts under `results/ci/` hold a passed sample step
  (`make repro-pool-status` lists them), so the tracked refusal is not the only tracked
  statement about the pool.
- **The fixed-point check** was read step by step against commits it might pass. Apart
  from finding 2, which is outside what it claims, nothing found. Not tried in a scratch
  repository.
- **Receipt ordering.** The three tracked receipts of the audited head name an earlier
  commit, the one that carries the pushed-head entry; the order commits them after the
  run they report. The record lists, from git, the paths changed between that commit and
  the audited head: none outside `results/ci/` and no program. So the receipted run read
  the programs of the closed head. It did not read the same receipts, ledger and records
  under the layer, which tests read; the hosted run of the audited head itself (finding
  1) is the run that did, and it is in no tracked receipt.

## Left open, for the integration or the owner

- Storing the run of the audited head under `results/ci/final_head/` (the archive of wave
  13) needs `fetch` to pass on a listing with unfinished steps and two artifacts under one
  name. Whether to read jobs per attempt, or wait for the listing, is a change to a
  program of the closing layer and is not made here.
- The verifier's bundle of the audited head was in a directory that no longer existed
  when this lane ran; this lane ran no suite and exports none.
- `CITATION.cff`, `.zenodo.json`, `paper/blog.md` and `paper/malha.tex` keep "is not
  cheaper" for the same slice (the verifier, not blocking, 3).
- Any lane that adds a prose file outside `results/ci/` moves the census count: the
  integration rebuilds `make revenue-field-deepening` once on the merged tree, and
  `make w13-adversarial-audit` after it if a probed program changed.

## Run in the lane

`tests/test_w13_adversarial_audit.py`, `tests/test_w12_adversarial_audit.py`,
`tests/test_repro_pool_env.py`, `tests/test_claim_readability_audit.py`,
`tests/test_revenue_field_decision_deepening.py`; `scripts/revenue_field_decision_deepening.py
build`, then `check` (a rebuild) with every file of the lane in the index;
`scripts/claim_readability_audit.py` and `--check`; `check` of both audit scripts and of
`scripts/repro_pool_env.py`; `ruff` on `scripts/` and the two audit tests. One test did
not pass in the lane: `test_a_binary_that_lies_about_its_build_passes_the_probe_and_fails_the_hashes`
of `tests/test_repro_pool_env.py` regenerates a world, and the interpreter the lane borrowed
(another checkout's environment, to install nothing on a shared machine) has no `numpy`.
It is not a test of anything this lane changed; the integration runs it in the project's
environment. Not run: the whole suite, `make validate`, any tier, the D107 order, any PDF
build.
