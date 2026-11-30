# gen 2.2 registered pools — generation report (pool-generation lane)

Generated after the freeze: HEAD `6cf4d05`, tag `prereg-v3` → `23e95a4`
(`git_state_at_generation.txt`). Every number below is read from the named
artifact; nothing is transcribed from a terminal.

## Verdict

| gate (PRE-REGISTRATION-V3 §6) | confirmatory 601–660 | subtle 701–730 | artifact |
|---|---|---|---|
| §6.1 oracle agreement 100% | **FAIL — 121/123 at each noise** | pass — 75/75 at each noise | `results/v22/design/oracle_gate_<slice>.json` |
| §6.2 inventory shape (20 = 4/8/4/4) | pass | pass | `results/v22/design/scan_inventory_shape_<slice>.json` |
| §6.3 determinism | pass (180/180 worlds, 41271 files byte-identical) | pass (90/90 worlds, 20649 files) | `determinism_regen.json` |
| §6.5 real OCR under noise (Tesseract 5) | pass (5.5.5, 1200 rows per noisy level) | pass (5.5.5, 600 rows per noisy level) | `pool_gates_static.json::<slice>.ocr_backend` |

No seed failed to generate; no seed was replaced or regenerated with other
inputs (`generate.log`: 180 + 90 generated, 0 skipped).

## The oracle failure (needs a decision, not made here)

`oracle_gate_confirmatory.json` misses `j100_vs_i155_break` in seeds **635**
and **647**, identically at clean / mild_scan / noisy_scan.

Cause: `forge/defects.py::_post_j100_break` picks any non-zero J100 row; in
these two worlds it picked a synthetic aggregate row (`1` in 635, `1.01` in
647). The frozen engine invariant `INV-J100-I155`
(`src/malha/engine/invariants.py`) compares only analytic (leaf) J100 rows
with the I155 December closing, so a scaled aggregate row produces no
finding. The other three `j100_vs_i155_break` worlds (604, 616, and 730 in
the subtle slice) hit leaf rows and are recovered.

The defect is present in the emitted artifacts: a parent-equals-sum-of-children
recomputation on `ecd.txt` (diagnostic in `pool_gates.py`, **not** the frozen
oracle) flags all five worlds with an injected J100 break and none of the 85
worlds without one (`pool_gates_static.json::<slice>.j100_diagnostic`). So this
is an oracle coverage gap, not a phantom defect.

Consequence under §6 as frozen ("all must hold; otherwise the affected claim
is exploratory"): the confirmatory slice does not meet guard 1. Nothing was
changed to make it pass — no oracle edit, no seed swap, no design edit. Options
for the owner of `docs/DECISIONS.md` are listed in the lane report
(`malha-v22-swarm-notes/pool-generation.md`).

## Scan count / shape is defect-independent

- Every one of the 270 worlds has 20 scans with the mix canhoto 4 / danfe 8 /
  nfse 4 / receipt 4, at every scan-defect count (confirmatory 0/1/2 → 10/40/10
  worlds; subtle 1/2/3 → 15/14/1) and for each scan class present vs absent
  (`pool_gates_static.json::<slice>.scan_shape`).
- PNG pixel dimensions per document type are a single value and identical for
  defect-bearing and baseline scans
  (`…scan_shape.<noise>.png_dimensions_by_type_and_defect_status`).
- Counterfactual (`scan_inventory_counterfactual.json`): each of the 90 seeds
  rebuilt with no defect at all, in a temp dir, at clean and noisy_scan. The
  scan-ID set and type map equal the registered world's in 60/60 and 30/30
  worlds; every scan defect (60 confirmatory, 46 subtle) sits on a scan that
  exists in the defect-free plan; all baseline scans (1140 and 554) are
  byte-identical PNGs; defect scans keep their pixel dimensions.

## Stratification as emitted

Confirmatory: each of the four scan classes in 15 worlds; 123 defects.
Subtle: `scan_personal_expense`, `scan_cutoff_delivery`,
`scan_ineligible_credit_desc`, `expense_personal_mixed` in 15 worlds each;
75 defects. Emitted defect lists equal the design in every world
(`pool_gates_static.json::<slice>.emitted_worlds_per_class`,
`emitted_matches_design`).

## Other checks (`pool_gates_static.json`)

- In-place `world_hash` of every world equals `POOL_MANIFEST.json`.
- Book-side artifacts (`ecd.txt`, `efd_contrib.txt`, `postings.jsonl`,
  `defects.json`, `docs/nfe`, `truth/*`) are byte-identical across the three
  noise levels of a seed. `truth/ocr_perfect` differs in geometry fields
  (spans, reading order, image hash); its `full_text` token multiset is
  identical across noise.
- `gen_version` 2.2 and the slice's `lexical_profile` in every `world.json`.
- CNPJs: check digits valid, unique within each slice. (Not checked here:
  "verifiably unassigned" — no external lookup was made.)
- Every OCR row's `image_sha256` matches its PNG.

## What is and is not committed

Committed: `results/v22/pool/<slice>/POOL_MANIFEST.json`, the four gate files
under `results/v22/design/`, this directory. Not committed: the worlds
themselves (2.4 GB, about 62k files; `results/v22/pool/.gitignore`). They
regenerate byte-identically from the tagged commit with the commands in
`docs/V22_GENERATOR.md` §6 and Tesseract 5.5.5.

The subtle slice lives at `results/v22/pool/subtle/` (the path the frozen
generator and runner use), not at `results/v22/subtle_pool/`.

## Operational note

Set `OMP_THREAD_LIMIT=1` when generating with several workers. Without it
Tesseract's OpenMP threads oversubscribe the shared VM: a 6-worker run
completed no mild_scan world in about 15 minutes and was stopped; with it,
270 worlds took 281 s + 185 s (`generate.log`). Output is unaffected by the
worker count (regeneration used the same setting; byte-identical).
