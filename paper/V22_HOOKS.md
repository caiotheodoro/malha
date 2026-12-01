# v2.2 hooks in `paper/malha.tex`

`paper/malha.tex` carries a v2.2 section (`sec:v22`) and appendix (`app:v22`) that
are compiled only when `\malhavtwotwo` is defined. They contain no hand-written
v2.2 number. Each table or figure is read from a generated file; while the file is
missing the PDF shows a framed **PENDING** box naming the expected file.

## Building

| Output | Command (from `paper/`) | v2.2 scaffold |
|---|---|---|
| `malha.pdf` | `tectonic malha.tex` | off |
| `malha_v22_draft.pdf` | `tectonic malha_v22_draft.tex` | on |

To switch the scaffold on in `malha.pdf` itself, uncomment `%\def\malhavtwotwo{1}`
near the top of `malha.tex`. Do that only when no PENDING box remains, or delete the
hook that will not be filled together with the sentence that references it.

`scripts/package_arxiv.py` copies `malha.tex`, `refs.bib` and the table and figure
files the uncommented source reads, plus the `.bbl`.
`malha_v22_draft.tex` and this file are not packaged.

## Rules for whoever fills a hook

1. A generator script writes the file from a committed artifact. Nobody types a
   value into `paper/tables/v22_*.tex` or into the prose of `sec:v22`.
2. The first line of each generated `.tex` is a comment naming the script and the
   artifact it read, as `paper/tables/v2_*.tex` already do.
3. A table file contains one `tabular` and nothing else: no `table` float, caption
   or label. Those stay in `malha.tex`. Tables wider than the text block are scaled
   down by the hook macro.
4. Rows on the legacy locked pool (seeds 501–530) are never mixed with regenerated
   pool rows in one cell, and are labelled exploratory (D049, D051).
5. If an arm or regime was not run, the generator writes a table that says so. It
   does not leave the hook pending and does not omit the row.
6. Captions in `malha.tex` are deliberately number-free. If a caption needs n, k,
   a seed range or an episode count, put it in the generated table instead.
7. Interpretive prose is written after the tables exist, and each number in it is
   checked against the generated file. The frozen registration decides which
   branch of each hypothesis is reported.

## Hook inventory

Paths are relative to `paper/`. The "source" column is a suggestion for the owner of
the generator; the paper only depends on the output path.

| Hook file | Label | Content the generator must produce | Suggested source |
|---|---|---|---|
| `tables/v22_design.tex` | `tab:v22design` | One row per regime: registration tag and commit, seed range, worlds, episodes per world, `gen_version`, arms, confirmatory/exploratory status | frozen v2.2 registration, pool manifests |
| `tables/v22_scan_inventory.tex` | `tab:v22inventory` | Scan PNG count and document-type mix by number of scan-class defects; instanced worlds per scan class; oracle-gate agreement | v2.2 analogue of `results/v2/scan_inventory_shape.json` and `results/v2/oracle_gate.json` |
| `tables/v22_primary_grid.tex` | `tab:v22grid` | Mean neutral-profile expected loss per world, arm × noise, episodes completed per cell | v2.2 `analysis.json`, key `grid` |
| `tables/v22_contrasts.tex` | `tab:v22contrasts` | Registered paired contrasts, 95% paired-bootstrap CI, n worlds, sign convention in the header | v2.2 `analysis.json`, key `contrasts` |
| `tables/v22_verdicts.tex` | (prose) | One generated sentence per registered hypothesis, choosing the pre-written branch and citing its contrast | registration + `contrasts` |
| `figures/fig6_v22_ladder.pdf` | `fig:v22ladder` | Architectural ladder: mean loss and CI per rung, regenerated pool, legacy pool shown separately | v2.2 `analysis.json` |
| `tables/v22_legacy_new_arms.tex` | `tab:v22legacy` | Arms added in v2.2 on the legacy locked pool, by noise, with contrasts against `ocr_rules_book4` and `agent_v2_vlm+glm-flash` | `results/v2/analysis.json` after the new arms are appended |
| `tables/v22_subtle.tex` | `tab:v22subtle` | Subtle slice: mean loss, per-class recall, floor-minus-agent contrasts | subtle-slice analysis artifact |
| `figures/fig7_v22_regime_boundary.pdf` | `fig:v22regimes` | Floor-minus-agent contrast with CI in each of the three regimes | the three analysis artifacts |
| `tables/v22_frontier.tex` | `tab:v22frontier` | Non-flash arm loss, FPs per episode, SQL-minus-ledger contrast; or an explicit "not run" row | v2.2 `analysis.json` |
| `tables/v22_scan_noise.tex` | `tab:v22scan` | Per-class scan recall by noise and arm, with instance counts | key `per_class_recall` |
| `tables/v22_sensitivity.tex` | `tab:v22sensitivity` | Floor-minus-agent deltas across enforcement × FP rework | key `sensitivity_contrasts` |
| `tables/v22_strict_citation.tex` | `tab:v22strict` | Primary vs strict vs citation-cap loss per arm and noise | keys `strict_grid_neutral_r250`, `citation_cap_grid_neutral_r250` |
| `tables/v22_api_costs.tex` | `tab:v22costs` | Usage-captured episodes, tokens, total and mean cost, price list | key `api_costs` |

Writers (`docs/DECISIONS.md` D106): `v22_contrasts`, `v22_frontier` and
`v22_api_costs` are written only by `scripts/build_v22_paper.py`, which also
reads the registered analysis, the frontier lane's rows and the transcription
usage report; the first line of each file lists what it read.
`scripts/build_v22_tables.py` no longer writes a file of any of these names.

The figure file names continue the on-disk sequence (`fig5_v21_noise_crossover`).
LaTeX numbers figures by order of appearance, so the printed numbers differ.

## Text that must be revisited when v2.2 lands

These passages in `malha.tex` describe the v2.1 state and will be stale or
incomplete once v2.2 results exist. None should be edited before then.

- Abstract: "Across two registered studies", the scan-inventory caveat, and "does
  *not* yet show agents exceeding strong deterministic automation".
- Introduction: "three registered acts" and the list of tags.
- `sec:limitations`: the paragraphs "Legacy generator and renderer",
  "Scan-inventory confound", "Post-hoc status of v2.1", and the flash-only and H2
  sentences under "Untested hypotheses and missing comparators".
- Conclusion: both paragraphs.
- Appendix A: add the v2.2 registration provenance and any decision entries after
  D052.
- `figures/fig1_pipeline.pdf` still draws the v1 surface. Its generator is
  `docs/article/fig14.py`, outside `paper/`.

## State after the v2.2 prose pass (2026-11-30)

- `\malhavtwotwo` is now required: the abstract, introduction, limitations and
  conclusion use v2.2 numbers, so `malha.tex` stops with an error if it is undefined.
  The "off" build in the table above no longer exists; `malha.pdf` and
  `malha_v22_draft.pdf` are the same document.
- Prose numbers are `\vtt...` macros from `tables/v22_prose_macros.tex`. That file,
  `tables/v22_perworld.tex`, `tables/v22_replication.tex` and
  `tables/v22_prose_numbers.json` are written by `paper/build_v22_prose.py`
  (run from the repository root: `uv run python paper/build_v22_prose.py`). It reads
  `results/v22/episodes_v22.jsonl`, `results/v22/registered_analysis.json` and
  `results/v2/analysis.json`, and reuses `scripts/build_v22_registered.py::contrast`
  so the scorer and bootstrap are the registered ones. Rerun it after every
  `scripts/rebuild_v22.sh`, then rebuild the PDF.
- After a rerun, reread the paragraphs of `sec:v22` that describe direction in words
  ("dearer in most worlds", "did not replicate", "kept its sign", "not ahead"). The
  macros update the numbers; they do not update the wording around them.
- `figures/fig7_v22_regime_boundary.pdf` is no longer included. It has agent data in
  one cell and "not run" elsewhere, so it drew no boundary. The generator still
  writes the file; the hook row above is historical.
- The "text that must be revisited" list above has been worked through, except
  `figures/fig1_pipeline.pdf`, which still draws the v1 surface.

## State after integration (2026-11-30, D056)

- `scripts/rebuild_v22.sh` now runs `paper/build_v22_prose.py` as its last step, so
  one command refreshes every generated file the paper reads. The PDF is still
  built by hand: `cd paper && tectonic malha.tex && cp malha.pdf malha_v22_draft.pdf`.
- Generated tables and where they are used:

  | File in `tables/` | Generator | In the paper |
  |---|---|---|
  | `v22_perworld`, `v22_replication`, `v22_prose_macros` | `paper/build_v22_prose.py` | `sec:v22` |
  | `v22_floor_matrix`, `v22_completeness`, `v22_cost_detail` | `scripts/build_v22_paper.py` (from `analysis_posthoc.json`) | Appendix `app:v22` |
  | `v22_signs`, `v22_repl_v21` | `scripts/build_v22_paper.py` | not `\input`; they overlap `v22_perworld` and `v22_replication` and are printed in `results/v22/SUMMARY.md` |

- The two generators compute the per-world splits independently.
  `tests/test_v22_analysis_scripts.py::test_paper_prose_numbers_agree_with_the_post_hoc_artifact`
  fails if they disagree.
- `v22_floor_matrix` and `v22_cost_detail` are set in `sidewaystable` (package
  `rotating`) through `\vtwotwowidetable`; the other wide tables are still scaled
  to the line width and small.
- Layout hooks (2026-11-30). None of them reads or writes a number; the generated
  files are `\input` unchanged.
  - `\vtwotwotable[spec]{file}{desc}` and `\vtwotwowidetable[spec]{file}{desc}`:
    the optional `spec` replaces the column specification of the generated
    `tabular` (`L{w}`/`R{w}` are ragged wrapped columns), so a dense table wraps
    instead of being shrunk. The table is scaled only if it is still wider than
    the line, and underscores in `\texttt` identifiers may break.
  - `\vtwotwolongtable{file}{spec}{caption}{label}{desc}` sets a generated table
    as a `longtable` that breaks across pages with a repeated header
    (`v22_sensitivity`). It is used outside a float.
  - Every hook writes `MALHA-TABLE <file> natural=<w> avail=<w>` to the log.
    `scripts/check_paper_layout.py --log <build>/malha.log` fails on an overfull
    box, an undefined or duplicate reference, a table scaled below 0.8, an
    unreferenced label, or a `spec` whose column count differs from the generated
    file. The static part runs in `tests/test_paper_layout.py`.
  - The appendix opens with a guide (`app:guide`) listing each appendix table and
    figure with the section that reads it and its page; add a row when a table is
    added.
- Status wording is fixed by D056: seeds 601–660 are "the regenerated pool" and
  exploratory in every case. Do not write "confirmatory" for them except as the
  pool's registered name in a generated table.
- If the missing agent episodes are ever merged: rerun `scripts/rebuild_v22.sh`,
  rebuild the PDF, then reread every direction word listed above, the README's
  v2.2 section (a test pins its figures to `SUMMARY.md`), `CITATION.cff` and
  `.zenodo.json`. Two tests pin the current missing-world counts and must be
  updated with the data.

## State after the completed measurement (2026-11-30, D057)

- Every registered cell is complete, so no table carries a "not run" row for a
  registered contrast. H5 has numbers: `paper/build_v22_prose.py` writes the
  `\vttHfive...` macros, and `tables/v22_floor_matrix_subtle.tex`
  (`tab:v22floormatrixsubtle`) lists every floor against the text agent on the
  subtle slice.
- Retried worlds: `\vttHoneRetrySeed`, `\vttHtwoRetrySeed`, `\vttHthreeRetrySeed` and
  the matching `NoRetryDelta` / `NoRetryCI` / `NoRetryN` macros. The prose generator
  stops if a decision differs without the retried world; in that case the wording
  in `sec:v22` and the limitations paragraph has to be rewritten, not just rebuilt.
- H5 by class (D058): `scripts/build_v22_h5.py` writes `tables/v22_h5_classes.tex`
  (`tab:v22h5classes`), `tables/v22_h5_contrasts.tex` (`tab:v22h5contrasts`) and
  `tables/v22_h5_texture_fp.tex` (`tab:v22h5texture`) from
  `results/v22/h5_decomposition.json`; the `\vttHfiveSurface...`, `Sem...`,
  `NoSurf...`, `With...`, `Without...` and `Texture...` macros come from the same
  file. The prose generator stops if the date-format class no longer carries most
  of the difference; the H5 prose then has to be rewritten, not rebuilt.
- The H5 paragraph must keep the registered caveat (PRE-REGISTRATION-V3 section 9.2):
  the claim is about rules frozen before the wording bank was written.


## Post hoc checks carried into the text (2026-11-30, D072)

- `scripts/build_v22_posthoc_digest.py` (run by `scripts/rebuild_v22.sh` after the
  robustness build) reads the four post hoc artifacts of D062–D065 and writes
  `results/v22/posthoc_digest.json`, `tables/v22_posthoc_macros.tex` (`\vph...`
  macros, input once in the preamble after `v22_prose_macros`),
  `tables/v22_posthoc_date_floor.tex`, `tables/v22_posthoc_robustness.tex`, a copy of
  `tables/v22_texture_fp_sensitivity.tex`, the last section of
  `results/v22/SUMMARY.md` and the block of `README.md` between the
  `v22-posthoc` markers. It computes nothing.
- Every `\vph` macro is post hoc. Use one only in a sentence that says so and names
  its decision entry.
- The words around the macros (`not resolved`, "the same numbers", "in none does it
  favour the agent", "H1 is the one cell where the two intervals disagree", ...) are
  hand-written. `guards()` in the script lists each such statement and stops the
  build if one no longer holds; the prose then has to be rewritten, not rebuilt.
- "No floor with a second date pattern was run" is no longer true and must not come
  back. What stays true: no such floor was *registered or frozen before the wording*.

## Tag state and decision range (2026-11-30, D073)

- `tables/provenance_macros.tex` (`\prov...`) and `tables/provenance_tags.tex`
  (`tab:provtags`) are written by `scripts/provenance_consistency.py build` from
  `results/provenance/tag_audit.json`. The appendix paragraph "Tags: what was
  observed", the tagged commits and the upper end of `D001--` in the introduction
  are these macros. Do not type a tag's presence, a tagged commit or the last
  decision number by hand; `make provenance-gate` fails if you do.
