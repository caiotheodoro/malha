# malha

**A SPED-native, loss-priced audit environment for accounting agents.** `malha` generates a synthetic Brazilian company's fiscal year, injects defects, exposes statutory ECD/EFD-Contribuições artifacts and scan evidence, and prices audit quality in expected statutory loss rather than pass/fail.

The name is the adversary: *cair na malha fina* is to be caught by the Receita Federal's cross-validation. The project asks a narrower question than “can an LLM do accounting?”: **what money does an agent lose or save relative to deterministic verification floors?**

## Current corrected result

No measured agent beats strong deterministic automation where the floor's rules can read the evidence, on either pool. On the 30 reworded worlds (clean scans) the text agent is cheaper than the frozen rules, and on the mean the whole margin is a delivery-stamp date format the rules' pattern does not parse; on the semantically reworded classes it finds 20 of 45 defects, without the date-format class the contrast is not resolved in either direction (post hoc; the mean is against the agent and its interval includes zero), and against the same rules given a parser for that format (post hoc) the registered direction is not resolved. That reading is exploratory. Read the two blocks below in this order: the v2.1 block is the legacy locked pool (30 worlds, generator 2.0); the v2.2 block further down is a rerun on a regenerated pool, and it **did not replicate two of the v2.1 scan readings**. Neither block is a confirmatory result.

### v2.1, legacy pool only

The v2.1 evidence does **not** show agents beating strong deterministic automation. On the legacy pool, architecture and modality close much of the gap:

- moving `malha_rules` into a mandatory pre-pass, adding a read-only SQL index, a fail-closed Trust Ledger, and real scan pixels substantially improves hybrid agents;
- `agent_v2_vlm+glm-flash` beats the original `malha_rules` floor across clean/mild/noisy scan regimes and, on the legacy pool, beats the naive Tesseract-regex `ocr_rules` floor on noisy scans — **this reading changed sign on the regenerated v2.2 pool and is withdrawn as a general claim** (see the v2.2 section);
- the corrected `ocr_rules_book4` floor — four auditor checks implemented only over agent-visible artifacts — prices at **R$108 / R$1,858 / R$4,937** across clean/mild/noisy versus **R$5,699 / R$6,447 / R$5,986** for the best pixel-vision agent. Those are means; the paired floor-minus-agent contrast is -5,591 [-8,453, -3,025] on clean, -4,589 [-7,360, -2,165] on mild and -1,048 [-5,437, +3,582] on noisy scans, so the floor's lead is resolved on clean and mild scans and not resolved on noisy scans (`results/v2/analysis.json`; `docs/CLAIM_READABILITY_AUDIT.md` holds this sentence to that file);
- therefore the honest headline is **gap closure, not deterministic-floor reversal**.

The pre-D042 v1 filesystem exposed `world.json`, including defect-class metadata. Those legacy v1 rows remain exploratory measurement history. A completed post-D042 leak-free `agent_v1_postd042+glm-flash` rerun (90/90 clean episodes) prices the legacy surface at **R$35,155/world** versus **R$5,699** for `agent_v2_vlm+glm-flash` (v1-minus-v2 **+R$29,456 [+22,907, +36,019]**). Audited v2 `agent_v2_*` trajectories did not read `world.json`; the patched environment now hides and blocks it, with regression tests.

## What is measured

- v2.1: 30 locked v2 worlds (seeds 501–530), 3 noise regimes, repeated API episodes, paired bootstrap over worlds.
- 19 defect classes: deterministic filing/journal defects, book-side judgment defects, and physical scan-substantive defects.
- Raw findings, defects, revenue, trajectories, scoring inputs, generated tables, sensitivity grids, exact captured API token usage, and decision-log deviations.
- Current Gate-4 analysis: **2,329 scored episodes** in `results/v2/analysis.json`.
- v2.2: 60 regenerated worlds (seeds 601–660) and a 30-world subtle-wording slice (701–730) under `prereg-v3`, with a fixed scan inventory. Floors are complete on every pool and noise level. Every registered agent cell is complete: three agent arms under `noisy_scan` and the text agent under `clean` on the 60 worlds, and the text agent under `clean` on the subtle slice. Agent cells outside the registered contrasts were not run. Counts per cell: `results/v22/tables/v22_completeness.tex`.

## Deterministic floors matter

`malha_rules` is the original deterministic engine floor. `ocr_rules` adds simple Tesseract-regex scan checks. `ocr_rules_book4` adds four visible-artifact auditor checks:

1. personal-expense narration markers;
2. December expense parking in a transitory account;
3. document competence versus recognition-posting month;
4. PIS/COFINS credit claimed on non-creditable input CFOPs.

These floors are part of the scientific result: an agent claim is meaningless unless the strongest deterministic floor is measured.

## Release hygiene

The canonical PDF is `paper/malha.pdf`. The stale duplicate PDF previously kept under `docs/article/` is removed; the sources of that draft are still under `docs/article/`, each marked superseded, and say nothing about the current results; historical duplicates and large training weights may remain in git history, but new release artifacts should be published through immutable artifact releases rather than committed binaries.

## Reproduce

```bash
bash scripts/bootstrap.sh --with-tesseract   # locked uv env + pinned Tesseract 5 (linux-64, no sudo)
make repro                                   # validate + v2.2 rebuild byte-identity + pool hash sample
```

`make validate` is the exit condition: lint, tests, and the privacy gate. It needs Tesseract with `por` traineddata; `make doctor` says what this machine has. `make repro-v22` reruns `scripts/rebuild_v22.sh` (v2.2 analysis, tables, figures, prose macros; no API call, no Tesseract) and fails unless the tracked tree is byte-identical afterwards. `make repro-pool` regenerates pool worlds in a scratch directory and compares their hashes with the committed manifests; `make repro-pool-full` does every world, and `results/repro/pool_repro_report.json` is the report of one such run. Model-arm rows are provider output and are not regenerated. Tiers, platforms and known gaps: `docs/REPRODUCTION.md`.

The legacy v2 tables are rebuilt from committed rows with `uv run python scripts/build_v2_tables.py`. The legacy pool itself (`scripts/run_v2_ablation.py generate`, then `gate`) has no committed hashes to check against, and the legacy scripted floors are not rerun into `results/v2/` (D053).

## Training evidence

The 8B SFT/GRPO section is diagnostic, not confirmatory. Corrected shaped GRPO trains mechanically after harness fixes, but the locked-test policy emits zero model-origin findings in 30/30 episodes, exactly matches SFT priced loss, and fails the pre-registered shape gate. Known training limitations include seed overlap in v1 traces, oracle-telepathy trace synthesis, sequence truncation, eval asymmetry, and simplified local GRPO. See `docs/DECISIONS.md` and the paper limitation section.

## Repository notes

- `paper/malha.pdf` is the current corrected preprint draft.
- `docs/DECISIONS.md` is the experiment decision log; frozen text is not edited.
- `results/v2/` contains canonical v2/v2.1 measurement artifacts.
- `results/v22/` contains the v2.2 study registered as `prereg-v3` (`PRE-REGISTRATION-V3.md`). Its generated summary is `results/v22/SUMMARY.md`; rebuild with `scripts/rebuild_v22.sh`.
- Some local training checkpoints and invalid pre-correction GRPO artifacts are intentionally not release artifacts.
- The repository history is large because experiment artifacts and binary training outputs were committed during development; a slim release export is still needed.

## v2.2 status: exploratory, measurement complete

v2.2 (`PRE-REGISTRATION-V3.md`, registered as `prereg-v3`; which tags a clone holds is in `docs/PROVENANCE.md`) regenerated the worlds with a fixed, defect-independent scan inventory and added a deskewed-OCR floor, a VLM-transcript floor and a hybrid agent whose pre-pass is the strong floor. It did not deliver a confirmatory result, and it will not: `docs/DECISIONS.md` D056 closes the status of this pool. D057 records the completed measurement.

**Why nothing here is confirmatory**

- The oracle guard failed on the pool registered as confirmatory (`results/v22/design/oracle_gate_confirmatory.json`). By the registration's own rule every claim on that pool is exploratory. No amended guard is applied after the fact; a confirmatory result needs a new pool under a new registration, which has not been opened. H5 is measured on the subtle slice, whose own guards pass, but its companion condition is measured on the failed pool, so H5 is exploratory too.
- The provider's usage limit interrupted the agent runs; they were resumed in a later usage window. Every registered cell now has one successful episode per world (60 of 60; 30 of 30 for H5), so the registered completeness rule is met. That does not lift the exploratory status.
- Two worlds entered after a retry that was not a provider error: world 621 of the pixel agent (the model's first attempt ended on an invalid action) and world 601 of the hybrid (a missing Python module in the runner environment, before any model call). Each affected contrast is printed with and without that world in `results/v22/SUMMARY.md`; no decision changes.
- No closed-lab frontier model was run; the one non-flash lane stopped below its completeness rule and no reading is drawn from it.

**What the numbers say** — BRL per world, neutral profile, FP rework R$250, 95% paired bootstrap over worlds; `noisy_scan` on the regenerated pool unless a line says otherwise; every figure below is printed in `results/v22/SUMMARY.md` and `tests/test_v22_analysis_scripts.py` fails if this section and that file disagree.

- **Two v2.1 scan readings did not replicate.** `ocr_rules` minus the pixel agent is -888 [-3,896, +1,824] on the regenerated pool against +5,084 [+1,476, +9,531] on the legacy pool; the same-model text-minus-pixel contrast on the scan slice (H3) is -3 [-1,904, +2,051] against the legacy reading, and -10 [-1,960, +1,980] without the retried world 621. Both changed sign and neither is resolved, so this is a failure to replicate, not a demonstrated reversal. Under the registration's §10 the regenerated rows are primary and the legacy rows are history.
- **H1 (strong floor minus hybrid agent): not resolved, and the mean is misleading alone.** +679 [-95, +1,609] over 60 of 60 worlds, but per world the hybrid is cheaper in 9, dearer in 45 and tied in 6. It adds a handful of true positives and many more false positives to its own pre-pass, and its mean advantage disappears once a false positive costs more than about R$581. Without the retried world 601: +703 [-84, +1,650].
- **The registered H1 floor was not the strongest floor.** Two pipelines with no agent loop are cheaper than the hybrid: deskewed OCR plus the same rules (-1,776 [-3,728, -227]) and one VLM transcription call per page plus the same rules (-3,153 [-5,167, -1,513]).
- **H2 and H4 are about reading the page, not auditing.** The VLM used once per page as a transcriber, feeding the rules, is cheaper than the same model run as an agent (+6,777 [+4,155, +9,851]; +6,883 [+4,269, +10,084] without the retried world 621); deskewing before OCR lowers the floor's loss (+2,456 [+919, +4,370]). The floor's rules and the defect injector share a keyword list, so this ceiling is partly the generator agreeing with itself.
- **H5 (subtle-wording slice, clean scans): supported as registered, and the margin is a date format, not wording.** +7,514 [+3,481, +11,841] over 30 of 30 worlds, registered reading "supported", reported as exploratory. On the 60 worlds with the original wording the same contrast is -6,452 [-9,470, -3,918]: there the floor is cheaper. The registration (section 9.1) says one of the four reworded classes, `scan_cutoff_delivery`, changes a date format and not a meaning, and must be its own row. That row is the result: the floor's stamp pattern does not parse the new format (0/15), the agent reads it (15/15), and the class contributes +8,441 of the +7,514, more than all of it. On the three semantic classes the agent finds 20/45 (floor 0/45), worth +1,194, and on the classes that were not reworded it loses 2,121. Post hoc, without the date-format class the contrast is -927 [-3,455, +1,190] (agent cheaper in 11 worlds, floor in 18); in the 15 worlds with a date-format defect it is +14,985 [+8,999, +20,831], in the 15 without, +43 [-2,005, +2,180]. So this slice does not show an agent reading meaning the rules miss. Other qualifications: the agent is cheaper in 18 worlds and the floor in 12; the agent's true/false positive counts are 46/47 against the floor's 15/2, and the false positives were not audited by hand (4 of the 47 take a benign texture item for the defect it imitates, 13 cite one; no floor has any); the mean advantage holds until a false positive costs about R$5,259; it is one model, one prompt, one episode per world. The claim is about rules whose patterns and keyword lists were frozen before the subtle wording was written. A rule written against the new lexicon recovers all 75 injected defects (the oracle does), so this does not show that rules cannot handle such wording; no floor with a second date pattern was registered or frozen in advance, and the one written afterwards is post hoc (D065, next block). The agent arms were not run on the subtle slice under scan noise. Per-class table, slices and texture counts: `results/v22/h5_decomposition.json`, `results/v22/SUMMARY.md` (`scripts/build_v22_h5.py`; `docs/DECISIONS.md` D058).
- **The floors stay in every table.** `malha_rules`, `flag_everything`, `file_as_is` and the `ocr_rules*` ladder are arms, not footnotes; each agent against every floor is in `results/v22/tables/v22_floor_matrix.tex`, and for the subtle slice in `results/v22/tables/v22_floor_matrix_subtle.tex`.

<!-- BEGIN GENERATED: v22-posthoc (scripts/build_v22_posthoc_digest.py; do not hand-edit) -->
**Post hoc checks on those readings** (none is registered; none changes a registered number; generated from `results/v22/posthoc_digest.json`, printed in full in `results/v22/SUMMARY.md`):

- **H5 does not survive a floor that parses the date (D065).** A format-tolerant date rule, written outside `src/` after the result and the stamp format were known, finds 15/15 date-format defects with 0 false positives of the class. Against that floor the contrast is -927 [-3,455, +1,190]: not resolved, floor cheaper in 18 worlds, agent in 11; across the registered price cells not resolved in 4, opposite direction in 2. On the semantic classes alone the agent keeps +1,194 [+298, +2,326]. The registered H5 stands as registered; this is what it is worth once the parser is widened, and a rule written knowing the format is not evidence about a floor frozen beforehand.
- **The texture count is stable; the any-class count says little (D063).** Same class: 3 to 4 of 47 false positives across every citation rule and scorer mode, above every placebo inventory; widest reading 9 of 47. Scans cited by false positives are texture at the chance rate (52.2% against 53.0%).
- **H1 depends on the interval method (D062).** Percentile [-95, +1,609] (not resolved, the registered rule) against BCa [+8, +1,829] (supported). H3's sign flips when one world is left out. H5 keeps its reading with any one world out and loses it after 7 of 30 worlds are removed. No single world changes a registered decision.
- **The false positives are still not audited by hand (D064).** 483 agent false positives are listed, 218 are sampled on blind sheets, 0 have been judged. As a bound only: if an auditor upheld every agent-originated one, H1 would read +1,192 [+438, +2,101] and H5 +7,889 [+3,885, +12,175].
<!-- END GENERATED: v22-posthoc -->

**H5 is also matched by a guess (post hoc, D086).** In the regenerated worlds the delivery-cutoff defect is always on one of the last two delivery slips by file name. A rule that opens no scan and flags those slips, added to the strong floor, leaves the H5 contrast unresolved, and at the registered prices the guess pays. No agent arm scored that way; the finding is about the instrument. Figures, generated: `results/v22/posthoc_positional/SUMMARY.md`.

**On the semantic classes the agent's gain is larger in defects than in money (post hoc, D126).** A ledger with one entry per injected defect of the H5 cell adds up to the registered contrast. By count the agent gains more semantic defects than date-format defects over the frozen floor; by exposure the semantic gain is a small fraction of the date-format gain, because the class it reads almost completely is the cheapest and the expensive semantic defects are mostly missed. The semantic slice, the one cut in the agent's favour, keeps its reading with any one world left out and is not resolved once every false positive of each arm is charged to it. Four checks that could have contradicted "the floor's pattern stops matching" do not, and the registered reading is already lost before the date parser is applied in every date-defect world. None of it is a registered reading. Figures, generated: `results/v22/posthoc_h5_depth/SUMMARY.md` (`scripts/posthoc_h5_depth.py`).

**"The whole margin" is a reading of the mean (post hoc, D150).** The registered H5 margin splits, world by world and exactly, into a parser term (frozen floor against the same floor with the date parser) and a residual (that floor against the agent). On the mean the parser term is larger than the margin, which is what the sentences above say. Under the registered resampling of worlds the ratio of the two has an interval whose lower end is below one, so in a minority of resamples a part of the margin is not the parser; the residual is not resolved in either direction. Nothing in this moves towards the agent: on the semantic classes its recall is lower under the rewording than under the original wording, and the slice where it is ahead is measured against a rule that recovers nothing there. Not a registered reading, one cell, one agent arm, not in the paper. Figures, generated: `results/v22/posthoc_h5_counterfactual/SUMMARY.md` (`scripts/posthoc_h5_counterfactual.py`).

**The parser is not the only thing that margin rests on (post hoc, D183).** The rewording changed two things for the frozen rules at once: the date stamp and the wording of the semantic classes. Crossed, the two add up with no interaction. With the date parser alone the registered margin is not resolved; with the stamp as it ran and the floor credited with the semantic recall it had under the original wording, no false positive added, it is not resolved either; with both it reads against the agent. The credited level is an assumed reference level, not an arm that ran: no rule repaired for the new wording exists in the tree, and whether the agent has an advantage over one is not measured. So "a date format, not wording" is the split of the mean by class, not a finding that the wording did nothing to the floor. Not a registered reading, one cell, one agent arm; the paper and the blog carry the same qualification in words, with no figure of the cross. Figures, generated: `results/v22_h5_interaction/SUMMARY.md` (`scripts/posthoc_h5_interaction.py`).

**The price of a miss in the scan classes is not a statutory amount (post hoc, D097).** The loss takes the whole document value as the principal in the substantive classes, where `CONTRACTS.md` names evaded tax. Repriced with the principal as a tax on that value, H2 and H4 keep their readings; the H1 mean, which favours the hybrid as registered, changes sign, and H5 is not resolved at the lowest rate tried. No registered reading changes. Figures, generated: `results/v22/posthoc_tax_base/SUMMARY.md`.

**The art. 12 fines are the article's rates, not its amounts (post hoc, D101).** The loss charges them unreduced and once per missed defect. `CONTRACTS.md` makes the halved amount its default and the loss does not apply it; the article's first fine is on the period's revenue, not on each defect; and the contract's factor for a correction inside a notice deadline is not the article's. Repriced with the article's reductions, per defect or once per world, all five registered contrasts keep their readings: this attack changes a description and no result. Loss levels in every table do scale with the factor and were not repriced. Figures, generated: `results/v22/posthoc_art12/SUMMARY.md`.

**The revenue in the fine table is not the field the contract names (post hoc).** A world carries two revenue figures: the sales simulated before injection (`world.json`) and the revenue re-derived from the defective books (`truth/company.json`, the `receita_bruta_periodo` of `CONTRACTS.md`). The registered runner prices on the first; `malha eval` and `malha rollout` price on the second, so the 60-second commands above can return a loss that is not the table's for the same world. The two figures differ on some registered worlds and the committed rows that move are few and move by little; no registered contrast changes its reading. This is also why two anchor rows of the seed-521 adoption build did not reproduce. Neither figure is called the correct one here. Figures, generated: `results/v22/posthoc_revenue_base/SUMMARY.md` (`make revenue-base-check`).

**The oracle gate checks one direction (post hoc, D119).** It asks whether each injected defect can be recomputed, at the site the injection log names and, for scans, from a lossless transcript no arm reads. Asked the other way with the frozen checks unchanged, no site outside the log satisfies one on either regenerated pool: the answer key is complete with respect to the oracle's own predicates. Two engine classes are matched without a key, so for them the gate shows that the engine fired, not that it cited the injected line; engine findings that match no injected defect are not counted by the gate; and on the OCR text an arm is handed under scan noise the same checks recompute fewer of the scan defects, on the reworded slice almost none. No registered reading changes. Figures, generated: `results/v22_oracle_converse/SUMMARY.md`.

**A world carries its gross revenue twice, and the registered rows and `malha eval` read different ones (post hoc, D124).** `world.json` holds the simulated sales, fixed before defects are injected; `truth/company.json` holds the revenue of the ledger after injection, and `CONTRACTS.md` names that one as the fine base. Every committed v2.2 row was priced on the first by the registered runner; `malha eval` prices on the second. The two differ only where an injected defect touched a revenue entry, and on the registered pools the difference reaches a loss in one confirmatory world, for the arms that miss one defect there. Those are the rows a post hoc adoption check reported as not reproduced; they reproduce on the field the runner read. The runner's departure from the contract's wording is declared, not fixed, and which field the statute means is not decided here. No registered number changes. Figures, generated: `results/v22_revenue_field/SUMMARY.md`.

**What is and is not reproducible from the repository**

- `scripts/rebuild_v22.sh` regenerates every v2.2 analysis artifact, table, figure and prose macro from the committed shards with no API call and without the pool worlds: the scan lists the transcript completeness check needs are committed in `results/v22/merged/SCAN_INVENTORY.json` (D057).
- The VLM floor's *scoring* is reproducible from committed transcripts of the complete cells; the *transcription* is one run of a hosted model and is not (D055). Two transcript cells are still partial and feed no arm.
- Agent trajectories and the pool worlds are not committed; the worlds are regenerable and hash-checked against `results/v22/pool/*/POOL_MANIFEST.json`.
- Provider workspace ids are redacted in the tree but remain in this repository's git history (D055). A public release must be a tree export.

`docs/DECISIONS.md` D054–D057 record how the failed guard, the interrupted and resumed cells, the retried worlds, the hygiene scrub and the post hoc analysis are handled. D058 corrects how H5 is reported; D062–D065 are the post hoc checks quoted above, D066 lists the cells that were not measured, and D072 records how the checks were carried into this file, the summary and the paper.

## License

Code is Apache-2.0. The paper text is CC BY 4.0 unless otherwise stated.
