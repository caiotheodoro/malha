# Handoff — live state (2026-11-25 ~01:30)

> **v2.2 resume point (2026-11-30, supersedes everything below for v2.x).**
> Status: exploratory, registered measurement complete (`docs/DECISIONS.md` D057);
> the pool's status was closed by D056.
> - Readings: `results/v22/SUMMARY.md` (generated). Rebuild all analysis, tables,
>   figures and paper macros with `bash scripts/rebuild_v22.sh` (no API call), then
>   `cd paper && tectonic malha.tex`.
> - Every registered agent cell is complete (`results/v22/continuation/STATUS.json`,
>   `results/v22/tables/v22_completeness.tex`). Two worlds entered after a retry
>   that was not a provider error (621 pixel agent, 601 hybrid); the with/without
>   readings are in `results/v22/SUMMARY.md` and `registered_analysis.json`
>   (`retry_sensitivity`).
> - H5 is supported as registered and its margin is the date-format class
>   `scan_cutoff_delivery`, not wording: `results/v22/h5_decomposition.json`
>   (`scripts/build_v22_h5.py`, D058). A floor with a second date pattern was written outside
>   `src/` and run post hoc (D065, `results/v22/posthoc_date_floor/`): against it the
>   registered direction is not resolved. It is not registered. "Not wording" is the
>   split of the mean by class, post hoc, and not a finding that the wording did
>   nothing to the floor: credited with the recall it had on the reworded semantic
>   classes under the original wording, an assumed reference level and not an arm,
>   the frozen floor leaves the same margin unresolved with the date stamp as it ran
>   (D183, `results/v22_h5_interaction/SUMMARY.md`). A slice whose margin
>   cannot come from a surface format, and a floor frozen before that slice is seen,
>   were not built.
>   A rule that opens no scan and flags the last two delivery slips by file name
>   also leaves that contrast unresolved (post hoc, D086,
>   `results/v22/posthoc_positional/SUMMARY.md`): the generator's scan plan gives the
>   class a positional prior, and at the registered prices a guess on it pays. No
>   agent arm scored that way. A new pool must remove the prior or register the guess
>   as a floor.
>   The same cell by defect (post hoc, D126, `results/v22/posthoc_h5_depth/SUMMARY.md`,
>   `scripts/posthoc_h5_depth.py`): the agent's semantic gain is larger in defects than
>   in BRL, the semantic slice is not resolved once every false positive is charged to
>   it, and the registered reading is lost before every stamp is parsed. The script is
>   a step of `scripts/rebuild_v22.sh` since D131, after the three steps whose output it
>   reads; `make h5-depth-chain-check` holds that order, its inputs and its one-writer
>   rows in `results/v22/WRITERS.json`.
>   The two explanations of that margin are in one account since D150 (post hoc,
>   `results/v22/posthoc_h5_counterfactual/SUMMARY.md`, `make h5-counterfactual-check`):
>   the margin is split per world into a parser term and a residual on shared resamples,
>   stamp normalisation alone, class exclusion and the D065 floor give one residual, and
>   the agent's recall on the semantic classes is put against the original wording.
>   Read the share's interval there before saying the whole margin is the parser.
>   What the guards of that build refuse, what requires a new entry and what they let
>   through is in `results/v22_h5_guard_sensitivity/SUMMARY.md` (post hoc, D159, lane
>   `h5-guard-sensitivity-hardening`, `make h5-guard-sensitivity-check`), with the
>   distance of each guard from its threshold; a guard that stops the build means a new
>   dated entry, not a switch.
>   The date repair of D150 is crossed with a semantic reference level, the split is
>   checked for an interaction, and the wording change is put against the classes that
>   were not reworded in `results/v22_h5_interaction/SUMMARY.md` (post hoc, lane
>   `h5-semantic-decomposition-deepening`, `make h5-interaction-check`). Section 5 there
>   lists the sentences about H5 with the status the fields give each; read it before
>   writing that the margin rests on the parser alone or that the agent has a semantic
>   advantage over a rule. The semantic level is an assumption, not an arm.
>   The statistical robustness and wording frame of that decomposition are deepened in
>   `results/v22_h5_statistical/SUMMARY.md` (post hoc, lane
>   `h5-semantic-statistical-deepening-retry`, `make h5-statistical-check`): the direct
>   comparison does not resolve which component is larger, the cost-weighted semantic
>   recovery survives the artifact's named post hoc multiplicity frame, the
>   false-positive break-even ratio is accounting rather than a causal price, and the
>   interval, permutation and sign-test columns answer different questions. Read that
>   summary before turning any component into a one-sentence explanation.
>   The share and utility-boundary questions left open by that build are separated in
>   `results/v22_h5_semantic_utility/SUMMARY.md` (post hoc, lane
>   `h5-semantic-statistical-deepening`, check with `uv run python
>   scripts/posthoc_h5_semantic_utility.py --check`): reference-component share is not
>   observed utility, neither ratio is a causal margin share, and the robustness ledger
>   is mixed rather than a blanket semantic result.
>   The false-positive consequence boundary of that account is deepened in
>   `results/v22_h5_fp_consequences/SUMMARY.md` (post hoc, lane
>   `h5-falsepositive-scientific-deepening`, check with `uv run python
>   scripts/posthoc_h5_fp_consequences.py --check`): no mechanical-category
>   forgiveness vertex or partial selection can reverse H5 inside the one-sided
>   frame, the semantic/format recall split is invariant to rework-only forgiveness,
>   and the audit sample still supplies design scale rather than an uphold rate.
>   The cross-domain scientific boundary of those accounts is joined in
>   `results/v22_scientific_boundary/SUMMARY.md` (post hoc, lane
>   `scientific-depth-negative-result-continuation`, check with `uv run python
>   scripts/posthoc_scientific_boundary.py --check`): oracle-seed exclusion leaves
>   the H5 companion point condition in force but does not repair the companion-pool oracle guard;
>   committed revenue-field movement follows an exact scorer-credit
>   mechanism outside the registered contrast rows; and the positive semantic term
>   remains bounded by the share, stress and false-positive negative results.
>   The machine-only measurement depth of those boundaries is continued in
>   `results/v23_h5_measurement_depth/SUMMARY.md` (post hoc, lane
>   `scientific-measurement-depth-continuation`, check with `uv run python
>   scripts/posthoc_h5_measurement_depth.py --check`): the semantic exposure term
>   decomposes exactly into count, class-composition and within-class selection
>   arithmetic; high-value targeting is not supported as its mechanism while
>   adverse selection is not established; and uniform revenue scaling leaves the
>   tested upper H5 plateau invariant but moves both halves under extreme
>   down-scaling through `scan_value_alteration` cap arithmetic. Read the negative
>   and unresolved rows before using either result in prose.
>   The H1 mean and the H5 reading also depend on a price that is not statutory
>   (post hoc, D097, `results/v22/posthoc_tax_base/SUMMARY.md`): the substantive
>   term of the loss takes the document value as the principal where `CONTRACTS.md`
>   names evaded tax. With the principal taken as a tax, H2 and H4 keep their
>   readings and H1 and H5 do not at every rate. A later registration must fix the
>   principal per class before a pool is seen.
>   The art. 12 pieces are not the article's amounts either (post hoc, D101,
>   `results/v22/posthoc_art12/SUMMARY.md`): they are charged unreduced and per
>   missed defect, where `CONTRACTS.md` makes the halved amount the default and the
>   article fines the period. Repriced, all five registered contrasts keep their
>   readings; loss levels scale with the factor and were not repriced. A later
>   registration must apply the reduction it states and charge the period.
> - Still not run, and outside the registered contrasts: agent arms on the subtle
>   slice under scan noise, the hybrid on the legacy pool, the non-flash lane, and
>   the VLM transcripts of two cells (`confirmatory/mild_scan`, `subtle/noisy_scan`;
>   `bash results/v22/vlm_ocr_shards/logs/run_resume.sh`).
> - The rebuild needs no pool worlds: scan lists come from
>   `results/v22/merged/SCAN_INVENTORY.json`. With the worlds on disk, refresh it
>   with `scripts/integrate_v22.py inventory`.
> - After any new rows: `scripts/scrub_provider_ids.py` (the frozen runner stores
>   provider error strings with the workspace id), then the rebuild, then the
>   checklist at the end of `paper/V22_HOOKS.md`. D054's seed-621 rule applies.
> - A confirmatory result needs a new pool under a new registration; conditions in
>   D056. Seeds 601–660 stay exploratory in every case.
> - Not pushed, not deposited. Workspace ids remain in git history (D055): release
>   by tree export.

## In flight right now

1. **GRPO smoke kernel** `caiotheodor/malha-grpo-smoke` — group-baseline
   REINFORCE on seeds 301-302, k=4. Cost measurement is the deliverable.
   Source: `scripts/grpo_kernel_train.py`. Iterate: edit, copy to
   /tmp/grpo_kaggle/kernel.py, `kaggle kernels push -p /tmp/grpo_kaggle`.
   Output: `kaggle kernels output caiotheodor/malha-grpo-smoke -p /tmp/kkg`.
2. **qwen eval kernel** `caiotheodor/malha-qwen-eval` — base qwen3-8b vs
   SFT-v2 adapter on C2 seeds 201-205, protocol-matched (budget 60, temp 0).
   Source: `scripts/qwen_eval_kernel.py`. Output rows land in
   /kaggle/working/qwen_eval/rows.json inside the kernel output tarball.
   When complete: download output, extract rows.json, commit to
   `results/qwen_eval_k1.json`, extend README table + DECISIONS entry.
3. **deepseek 30-world batch** — 3 patient workers (seeds split a/b/c),
   rate-window bound (OpenCode Go 5h windows). Reports:
   `results/rollout_c2_ds_k3_30{a,b,c}.json`. When all 30 worlds have
   deepseek rows: `uv run python /tmp/ds_finalize.py` merges + bootstraps
   into `results/rollout_c2_ds_k3_30_merged.json`. Commit, extend README.
4. **pro seeds 104-105** — patient retry loop (`/tmp/c2_pro2.log`), lowest
   value; kill it if it 429s past noon.

## Finished and committed

- C2 n=30 hydrogen verdict (D016) — beats floor/file_as_is, NOT separated
  from malha_rules (+3.2k, CI crosses zero). README carries the table.
- 15/15 defect classes; NF-e XML L3 checks (MALHA-NFE-VAL/CFOP).
- SFT v2 adapter (80 traces, loss 0.390) in models/lora-qwen3-8b-v2/
  (gitignored); dataset caiotheodor/malha-traces v2.
- Kaggle datasets: malha-pkg (wheel, v2 with spec tables inside),
  malha-c2pool, malha-sft-v2-adapter, malha-traces.

## Keys/env

- OPENCODE_API_KEY in .env = the working Go key (4th one). deepseek arms
  route opencode-go/ prefix + x-opencode-session header.
- GEMINI_API_KEY serves flash+hydrogen; pro is 429-cursed on this key.

## After the batches: the actual remaining research

- GRPO gate 2: 10 iterations + band measurement (10-80% solve-rate
  filter, iron law 5) — only if smoke cost is sane.
- Failure-mode table across 4 model families once deepseek lands.
- qwen-trained-arm vs base-arm comparison = the C3 headline.
