# malha — Pre-Registration v3

Date: 2026-11-30.
Repo state at registration: the commit carrying the annotated git tag
`prereg-v3`. The tag object and commit hashes are recorded, after tagging, in
`results/v22/prereg_v3_provenance.json` (a later commit; this text cannot
contain its own hash).

This document fixes the v3 hypotheses, endpoints, decision rules and outcome
branches before the worlds that decide them exist. It extends — never edits —
`PRE-REGISTRATION.md` (`prereg-v1`) and `PRE-REGISTRATION-V2.md`
(`prereg-v2`). After the freeze, a change is a dated `docs/DECISIONS.md`
entry and the affected analysis is exploratory. No world of seeds 601–660 or
701–730 was generated before the tag (`scripts/generate_v22_pool.py` refuses
without it).

## 1. Why v3 exists

The v2.1 measurements on the locked pool (seeds 501–530, `gen_version` 2.0)
are exploratory, for reasons already on record:

1. **Scan-inventory confound** (D049, D052). Worlds with 0 / 1 / 2 scan-class
   defects show 19.27 / 20.0 / 22.0 scan PNGs on average
   (`results/v2/scan_inventory_shape.json`): the count cues defect existence
   without reading a pixel.
2. **Pre-D046 filings** (D046, D051). Every measured episode ran on SPED
   files rendered before the statutory-semantics corrections.
3. **Post-hoc contrasts** (D043, D049). The floor that beats the agents,
   `ocr_rules_book4`, and the scan-slice contrasts were specified after
   seeing data.
4. **Thin scan-class cells.** The locked pool drew 1–3 of 19 classes at
   random per world; half of its worlds carry no scan-class defect
   (`results/v2/scan_inventory_shape.json`, `by_scan_defect_count`).

v3 regenerates under `gen_version` 2.2 (`docs/V22_GENERATOR.md`): a fixed
20-scan inventory planned before injection, the D046 renderer, a stratified
defect design, and a second slice whose substantive evidence avoids every
keyword the committed floors match on.

## 2. Pools (locked here, before generation)

| slice | seeds | n | lexical_profile | design file |
|---|---|---|---|---|
| confirmatory | 601–660 | 60 | overt | `results/v22/design/confirmatory_601_660.json` |
| subtle | 701–730 | 30 | subtle | `results/v22/design/subtle_701_730.json` |

- The design files fix each seed's explicit defect list. They were produced
  by arithmetic on seed numbers and string-seeded shuffles
  (`scripts/generate_v22_pool.py design`); no world was built to produce
  them. Their SHA-256 is in each file (`design_sha256`) and in the pool
  manifest; `generate` refuses on drift.
- Stratification logic and the exact generation commands:
  `docs/V22_GENERATOR.md` §6. Per-class world counts: each design file's
  `summary` block.
- Smoke/debug seeds remain **101–105**; nothing measured there is evidence.
- Each world is generated at `clean`, `mild_scan`, `noisy_scan`; noise is
  part of the world, never of the arm.
- Under `mild_scan`/`noisy_scan` the agent-visible OCR is produced by a
  Tesseract 5.x binary (`por`, `--oem 1 --psm 6`); the exact build is written
  into every OCR cache row and into `POOL_MANIFEST.json`. `generate` refuses
  another major version for these slices and the generator raises instead of
  falling back to perfect-layout OCR (D053).
- No replacement seeds. A seed whose generation raises is reported as a
  failed world and counted in the denominator as missing, with the reason.

## 3. Arms

Deterministic: `file_as_is`, `flag_everything`, `malha_rules`, `ocr_rules`,
`malha_rules_book4`, `ocr_rules_book4`, `ocr_rules_book4_deskew`,
`ocr_rules_book4_vlm` (stateless VLM transcription feeding the same rules),
and the same-binary control `ocr_rules_book4_reocr`.
Agentic: `agent_v2_fixed+glm-flash`, `agent_v2_vlm+glm-flash`,
`agent_v2_vlm_book4+glm-flash`.

- The rule text of every deterministic arm, the prompts (`SYSTEM_V2`,
  `SYSTEM_V2_BOOK4`, the VLM transcription prompt), the tool surface and
  `TOOL_BUDGET_V2` are those of the `prereg-v3` commit. All arms named above
  exist and pass their unit tests at that commit (`tests/test_floors_ocr.py`,
  `tests/test_floors_vlm.py`, `tests/test_prereg_v3_integration.py`,
  `tests/test_v22_runner.py`).
- **Hybrid.** `agent_v2_vlm_book4` is `agent_v2_vlm` with two differences:
  the zero-budget pre-pass is `ocr_rules_book4` (`AuditoriaEnvV2(prepass=…)`),
  and the system prompt is `SYSTEM_V2` plus one paragraph stating what the
  pre-pass has locked. Its locked baseline therefore contains every finding
  of the `ocr_rules_book4` floor except assist-rule warnings
  (`MALHA-SEQ-GAP`), which stay open for adjudication as in every v2 arm.
  Consequence, stated before the data: against `ocr_rules_book4` the hybrid
  can differ only by what the agent adds (catches, false positives) and by
  its handling of those warnings. A run with any other pre-pass
  (`--prepass`) is exploratory.
- **External-transcript floors.** `_deskew`, `_vlm` and `_reocr` read an OCR
  cache outside the world (`scripts/run_vlm_ocr_floor.py`); rule bodies are
  those of `ocr_rules_book4`. The deskew effect is reported as `_deskew`
  minus `_reocr` (same binary), and `_reocr` minus `ocr_rules_book4` is
  reported beside it as binary drift.
- k = 1 episode per world per agentic arm; the world is the bootstrap unit.
- **Cells run for agentic arms** (unrun cells are absent, never imputed):

  | slice | noise | agentic arms |
  |---|---|---|
  | confirmatory | `noisy_scan` | fixed, vlm, vlm_book4 |
  | confirmatory | `clean` | fixed |
  | subtle | `clean` | fixed |
  | subtle | `noisy_scan` | fixed, vlm, vlm_book4 (secondary, §8) |

  Deterministic in-world floors run on every slice × noise cell.
  External-transcript floors run on confirmatory `noisy_scan`; other cells
  are optional and secondary. The lane list is `DEFAULT_CAMPAIGN` in
  `scripts/run_v22_campaign.py` at the tagged commit.

## 4. Disclosures made before the freeze

- `tests/test_floors.py` builds seed 601 with an explicit two-class defect
  list for a floor regression test. No agent arm was run on it and the
  registered world 601 has the design's defect list, not that one.
- `src/malha/forge/lexicon.py` (the subtle bank) is public in the repository.
  No v3 arm's rule text, prompt or few-shot example may quote it; §9.2.
- The overt oracle checks are keyword-based and return no finding on subtle
  lexical defects. The subtle gate (§6.1) is a lookup in the same bank the
  injector writes from: it certifies that the evidence was rendered into the
  artifacts, not that it is hard to find. The overt checks share their
  keyword list with the injector in the same way.
- Image resolution differs between arms: the agent driver attaches scans
  downscaled to at most 1200 px on the long side (`env.scan_image_b64`),
  while the stateless transcription floor sends the scan as stored. The
  stateless floor also spends one request per scan outside any tool budget,
  against the agent's 25 calls. H2 compares these two systems as built; it
  is not a controlled test of "loop vs no loop" at equal pixels and calls.
- The v2 scorer's default mode accepts a key-only citation match and the
  rework price of a false positive is R$250; `results/v2/citation_stuffing.json`
  shows what a citation-stuffing policy gains under it. §7 therefore requires
  every decision to be read under strict scoring with a citation cap as well.
- `SYSTEM_V2` tells the agent that a rejected finding costs nothing. It is
  kept unchanged so the v2.2 agent arms are the v2.1 arms.
- Development evidence seen before the freeze: dev seeds 7/13/42 and smoke
  seeds 101–105 under gen 2.2 (inventory, oracle, OCR recipe selection in
  `results/v2/vlm_ocr/dev_selection.json`), about 23 VLM transcription
  requests on dev scans, and the legacy-pool results. No arm was run on any
  world of 601–660 or 701–730, because none exists.
- The registration is a lightweight git tag in a private development
  repository, as for `prereg-v2` (D048, D052). It is not an immutable
  timestamp.

## 5. Hypotheses

Loss is neutral-profile expected loss per world, FP rework R$250, as in v2.
Δ(A, B) = EL(A) − EL(B); positive means B is cheaper.

- **H1 (primary — does any agent beat the strongest deterministic floor on
  degraded scans?).** On the confirmatory pool under `noisy_scan`,
  Δ(`ocr_rules_book4`, `agent_v2_vlm_book4+glm-flash`) > 0 with a 95% paired
  bootstrap CI excluding 0.
- **H2 (stateless transduction vs agentic loop).** On the confirmatory pool
  under `noisy_scan`, Δ(`agent_v2_vlm+glm-flash`, `ocr_rules_book4_vlm`) > 0
  with CI excluding 0 — the same weights are worth more as a transcriber
  feeding rules than as an agent.
- **H3 (pixels add value once the inventory cue is gone).** On the
  confirmatory pool under `noisy_scan`, scan-class slice,
  Δ(`agent_v2_fixed+glm-flash`, `agent_v2_vlm+glm-flash`) > 0 with CI
  excluding 0.
- **H4 (is preprocessing the gap?).** On the confirmatory pool under
  `noisy_scan`, Δ(`ocr_rules_book4_reocr`, `ocr_rules_book4_deskew`) ≠ 0,
  two-sided, 95% CI excluding 0. No equivalence margin is registered: none
  could be derived from an artifact before the freeze. A CI that includes 0
  is reported as "no detected effect at this n", with the interval, never as
  equivalence.
- **H5 (subtle semantics invert the ranking).** On the subtle pool under
  `clean`, Δ(`ocr_rules_book4`, `agent_v2_fixed+glm-flash`) > 0 with CI
  excluding 0, **and** on the confirmatory pool under `clean` the same Δ is
  ≤ 0 (point estimate). Both halves are required for the word "invert".

Each is publishable in either direction. In particular H1 false with H2 true
reads "use the VLM as a sensor, not as an auditor"; H5 false reads "the
agents did not read the semantics either".

## 6. Guards (all must hold; otherwise the affected claim is exploratory)

1. **Oracle agreement 100%**, every injected defect of every world
   recomputed from artifacts (`defects.json` supplies the list to check and
   locating params, never the verdict). Confirmatory slice: the oracle's
   overt checks, unchanged. Subtle slice: `agreement(…,
   lexical_profile="subtle")`, which routes the four lexical classes through
   `oracle_check_subtle` and everything else through the unchanged paths.
   Command: `scripts/generate_v22_pool.py oracle --slice <slice>`; output
   `results/v22/design/oracle_gate_<slice>.json`.
2. **Inventory shape.** `scripts/generate_v22_pool.py inventory` passes for
   both slices: every world 20 scans = 4 receipts / 8 DANFEs / 4 NFS-e /
   4 canhotos; mean visible scans identical across scan-defect counts.
3. **Determinism.** Regenerating any world reproduces the `world_hash` in
   `POOL_MANIFEST.json`.
4. **Manifest provenance.** Every scored episode row carries
   `gen_version = 2.2`, the slice, `scan_noise`, `ocr_backend`. Rows from the
   legacy pool are never pooled with v3 rows.
5. **Real OCR under noise.** `mild_scan`/`noisy_scan` OCR caches report the
   Tesseract backend at major version 5, read from the cache rows and
   `world.json::ocr_backend_used`, not from the requested backend.
6. **Scorer recomputation, floors in the main table, cost per episode** — as
   `prereg-v2` §5.3–5.5.

## 7. Analysis

- Paired bootstrap over worlds, 10,000 resamples, bootstrap seed 11, same
  resampled indices for both arms, percentile interval — as v2. This is the
  deciding interval. BCa, design-stratified and leave-one-world-out results
  are reported beside it (`scripts/build_v22_tables.py`); a hypothesis whose
  decision differs under BCa or that rests on a single world (sign change
  when one world is left out) is reported as fragile.
- Primary scoring: the v2 default scorer (`permissive` in
  `build_v22_tables.py`), neutral profile, FP rework R$250 — unchanged from
  `prereg-v2` so the legacy rows stay comparable. **Robustness condition:** a
  hypothesis is called supported only if its decision is the same under
  `strict_cap3` (strict citations, at most three per finding). Supported
  under the default and not under `strict_cap3` is reported as
  "scorer-dependent", not as supported. `strict` and `strict_cap1` are
  reported as sensitivity.
- One primary endpoint: H1, tested at α = 0.05. H2–H5 are secondary
  confirmatory hypotheses with Holm correction across the four at family
  α = 0.05, using two-sided paired sign-flip permutation p-values on world
  differences (H5: the subtle-pool contrast supplies the p-value; the
  confirmatory-pool half is a required point-estimate condition).
  Uncorrected intervals are reported beside the corrected decision.
- Completeness: a confirmatory cell is the registered seed list × arm with
  one successful episode per world. Provider-error episodes are retried, not
  imputed. A world with no successful episode for an arm is dropped from
  that arm's paired contrasts and counted; if more than 3 of 60 (2 of 30)
  worlds are lost for an arm in a cell, that cell's contrasts are
  exploratory.
- Grid reported for every headline: P(autuação) ∈ {0.05, 0.15, 0.40} × FP
  rework ∈ {R$250, R$1,500}, for each noise regime in which both arms of the
  contrast were run (§3). A claim that holds in one cell is a cell claim.
- The registered contrasts, machine-readable:
  `results/v22/prereg_v3_contrasts.json` (input to
  `build_v22_tables.py --contrasts-json`). Any other contrast is post hoc.
- Power, stated before the data: per-world loss differences on the legacy
  pool were heavy-tailed, and n = 60 may not resolve a difference of the
  size seen there. A CI that includes 0 is "not resolved at n = 60".

## 8. Secondary, reported in full, never used to declare support

Per-class recall and loss; scan vs non-scan slices; precision and FP counts;
rejected-finding rates; tokens and BRL per episode; within-world spread where
k > 1; the legacy-pool rows for the same arms, side by side and labelled
`gen 2.0, exploratory`.

## 9. Subtle-slice reporting rules

1. `scan_cutoff_delivery` in the subtle profile is a date-format change, not
   a semantic one. It is reported as its own row; "semantic" aggregates cover
   only `scan_personal_expense`, `scan_ineligible_credit_desc`,
   `expense_personal_mixed`.
2. The claim licensed by H5 is about deterministic rules **frozen before the
   bank was written**. The paper must say that a rule written against
   `lexicon.py` recovers the subtle defects, and must not say that rules
   "cannot" handle such wording.
3. False positives on benign texture (decoy receipts, paraphrased purchase
   descriptions, benign narration suffixes) are priced as any false positive
   and reported as a separate count per arm.
4. n = 30 with 15 worlds per lexical class: per-class contrasts on this slice
   are descriptive.

## 10. What would falsify the v3 premise

- Agents match or lose to `ocr_rules_book4` on the confirmatory pool in every
  noise regime **and** on the subtle pool → on this benchmark no measured
  LLM arm pays for itself; reported as the headline.
- The v2.1 noisy-scan advantage of pixel vision over the fixed agent
  disappears under the fixed inventory → that advantage was the inventory
  cue; reported as a retraction of the exploratory v2.1 reading.
- Any regenerated contrast changing sign against the legacy pool fires D046's
  reversal clause: v3 rows are primary, legacy rows historical.

## 11. Amendments

None at registration time.
