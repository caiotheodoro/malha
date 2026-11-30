# malha generator v2.2 — defect-independent scan inventory and the subtle slice

`GEN_VERSION = "2.2"` (`src/malha/forge/__init__.py`). This document is the
specification of what changed against 2.1, why, and the exact commands that
produce the two v2.2 pools. It carries no result: no pool world of seeds
601–660 or 701–730 had been generated when it was written.

## 1. What 2.2 fixes

| caveat | where it was recorded | 2.2 answer |
|---|---|---|
| Scan inventory cued defects: locked-pool worlds with 0 / 1 / 2 scan-class defects show 19.27 / 20.0 / 22.0 scan PNGs on average | `results/v2/scan_inventory_shape.json`, DECISIONS D049, D052 | every 12-month world has exactly 20 scans, planned before injection (§2) |
| Measured pool predates the SPED renderer corrections | DECISIONS D046, D051 | 2.2 worlds are rendered by the D046 renderer; `tests/test_generator_v22.py::test_d046_sped_semantics_on_v22_world` asserts the semantics on a 2.2 world (§4) |
| 3–6 worlds per scan class | locked pool drew `rng.sample` of 1–3 of 19 classes | stratified design, 15 worlds per scan class (§6) |
| Substantive evidence is keyword-shaped | `ocr_rules` regexes in `src/malha/eval/arms.py` | `lexical_profile="subtle"` stress slice (§5) |

## 2. The fixed scan inventory

`forge/generator.py::SCAN_INVENTORY = {"receipt": 4, "danfe": 8, "nfse": 4, "canhoto": 4}`
— 20 scans, a constant of the generator.

`plan_scans()` now runs **before** `inject()`, with RNG `random.Random(f"{seed}:scan-plan")`,
which never sees the defect list. The plan is therefore a function of the
seed's economy only: the defect-free and every defective variant of a seed
scan the same 20 documents.

| type | n | composition |
|---|---|---|
| receipt | 4 | 2 hospedagem travel docs + 2 other travel docs |
| danfe | 8 | 4 sales (2 dated December) + 4 purchases (2 creditable) |
| canhoto | 4 | one per scanned sale DANFE |
| nfse | 4 | service docs, layouts sp, rj, bh, sp |

The strata (hospedagem, December, creditable) are what make each scan-class
defect injectable *inside* the plan. They are present in every world, defect
or not, so they carry no signal about defect existence.

**Defects replace, never append.** The four scan-class injectors
(`forge/defects.py`) pick their target with `_planned()` from
`world["scan_plans"]` and write an override keyed by the planned `scan_id`.
`build_world` raises `ScanInventoryError` if any override falls outside the
plan. Additional rules:

- a scan that already carries a defect override is never chosen again (in
  2.0/2.1 two scan defects on one document silently overwrote each other);
- `inject()` runs book-side injectors first, then scan-class injectors, then
  the post-derive injectors; scan injectors prefer documents and lançamentos
  no earlier defect touched and fall back to touched ones only if nothing
  else is eligible;
- overrides are looked up by `scan_id` only, so a DANFE override no longer
  reaches the canhoto of the same NF-e.

**Feasibility by construction.** A full year always has ≥ 4 hospedagem
receipts (quarterly trips), ≥ 48 sales with ≥ 4 in December, and ≥ 36
purchases. Service documents are drawn 0–2 a month, so a year with fewer than
four is possible; `forge/economy.py::simulate` appends non-creditable service
top-ups at the very end of the RNG stream for such economies (12-month worlds
only), leaving every other world's draws untouched. If a plan still cannot be
filled, `plan_scans(strict=True)` raises instead of emitting a short
inventory. Worlds with `months < 12` are planned best-effort and are not
evidence.

**What is not equalised.** Within the overt profile a defective receipt still
has 2–3 leisure lines plus a guest line where a baseline receipt has one line
and none — that difference *is* the pixel evidence of the class, kept
identical to 2.0/2.1 so the confirmatory pool differs from the locked pool
only in inventory and renderer. The subtle profile removes it (§5).

Locks: `tests/test_generator_v22.py` —
`test_inventory_is_20_and_defect_independent` (same plan for six defect lists
on nine seeds), `test_scan_defects_replace_never_append` (same PNG/OCR file
set; exactly the defect-carrying scans differ in bytes),
`test_plan_strata_exist_in_defect_free_worlds`.
`scripts/generate_v22_pool.py inventory` re-measures the shape on the emitted
pool and fails unless every world reads 20 = 4/8/4/4.

## 3. Determinism

Same `(seed, defect_classes, lexical_profile, scan_noise)` → byte-identical
world directory (`world_hash`). RNG streams: economy `Random(seed)`, scan plan
`Random(f"{seed}:scan-plan")`, subtle texture `Random(f"{seed}:texture")`,
injection `Random(seed ^ 0xDEFE)`, per-scan degradation
`Random(f"{seed}:{scan_id}")`. Locks: `test_v22_byte_determinism`,
`test_subtle_determinism`, plus the pre-existing `tests/test_determinism.py`
and `tests/test_scans.py`. `generate` records every world's hash in
`results/v22/pool/<slice>/POOL_MANIFEST.json`; re-running `generate` on an
existing pool recomputes the hashes from disk.

`world.json` gains `lexical_profile` and `scan_inventory`; neither is a
function of the defect list within a slice.

## 4. D046 SPED semantics

No renderer change was needed in 2.2 — `forge/render.py` already carries the
D046 corrections since 2.1. What 2.2 adds is that a measured pool will be
generated under them, and one regression test that reads a 2.2 world's files:
block openers `0` for blocks with data; `0110` `COD_INC_TRIB=1` with blank
`IND_REG_CUM`; `C100`/`A100` `IND_OPER` `0` entrada / `1` saída checked
against each document's direction; outbound `C170` CST `01` with non-zero
base and 1.65 rate, inbound `50`/`70`; `9900` counts including the control
records and `9999` equal to the line count; NF-e XML emitter following
direction; comma decimals. The approximations D046 lists (annual single-file
EFD-Contribuições, layout-version selection, non-schema-valid NF-e XML)
remain.

## 5. The subtle lexical stress slice

`build_world(..., lexical_profile="subtle")`. Bank: `src/malha/forge/lexicon.py`.

Unchanged: the 19 classes, `taxonomy.json`, anchors' record types, the
`params` keys the loss model prices (`vl_doc`, credits), severity classes,
the fine table, the scan inventory. For a given seed and defect list the
overt and subtle worlds have the same signature and the same priced
quantities (`test_subtle_pricing_inputs_match_overt`).

Changed — only the wording of the evidence, for the four classes whose
evidence is wording:

| class | overt (legacy) evidence | subtle evidence | kind |
|---|---|---|---|
| `scan_personal_expense` | receipt lines `RESORT ALL-INCLUSIVE FAMILIA 4 PESSOAS` … | one of 6 leisure-stay scenarios, e.g. `DIARIA APTO DUPLO VISTA MAR` / `2 ADULTOS + 2 CRIANCAS (SAB/DOM)`; guest `R. ALMEIDA E ACOMPANHANTES` | semantic |
| `scan_ineligible_credit_desc` | DANFE item `VEICULO PASSEIO SEDAN — USO DIRETORIA` … | one of 12 non-input goods, e.g. `LANCHA DE LAZER 22 PES C/ MOTOR POPA` | semantic |
| `expense_personal_mixed` | narration suffix `— DESPESA PESSOAL SOCIO VIAGEM FAMILIA` | one of 8 private-spend suffixes, e.g. `— mensalidade Colégio Santa Clara (2 dependentes)` | semantic |
| `scan_cutoff_delivery` | stamp `05/01/2026` | stamp `05 JAN 2026` | surface form |

`scan_cutoff_delivery` is a surface-form change (a date format), not a
semantic one; it must be reported separately from the three semantic classes
and never pooled into a "semantic" headline.

No string in the bank contains a legacy keyword (`lexicon.LEGACY_KEYWORDS`:
every literal the frozen oracle and the committed floors match on) —
`test_bank_has_no_legacy_keyword`.

**Benign texture (decoys).** In the subtle profile, before injection and from
`Random(f"{seed}:texture")`:

- all 4 receipts get 2–3 realistic business lines and a guest line
  (`DIARIA APTO SINGLE EXECUTIVO` / `1 HOSPEDE (TER/QUA)` …);
- the first item of each of the 4 purchase DANFEs is printed in the
  supplier's commercial wording (`RESINA POLIETILENO` → `RESINA PEAD GRANULADA SACO 25KG`);
- all 4 canhoto stamps use the `DD MMM YYYY` format;
- 8 expense narrations get operational suffixes
  (`— plano de saúde coletivo colaboradores`).

A defect replaces one of these benign surface forms with a personal or
non-creditable one of the same shape. Without the texture, "receipt has three
lines", "scan description ≠ booked description" or "narration has a suffix"
would each find the defects without reading them
(`test_subtle_texture_removes_structural_cues`).

**Limits, stated before any result.**

1. *The bank is finite and public.* A regex written after reading
   `lexicon.py` recovers every subtle defect. The slice supports claims only
   about floors whose rule text was fixed before the bank existed
   (`ocr_rules`, `ocr_rules_book4` and derivatives at the `prereg-v3` commit).
   "Deterministic rules collapse" means *those* rules, not rules in general.
2. *The oracle is keyword-based and does not see subtle evidence.* By design,
   `oracle_check` / `oracle_check_scan` return `None` on the subtle lexical
   classes (asserted in `test_subtle_defects_evade_keywords_and_are_recomputable`).
   `lexicon.subtle_evidence_check()` is a reference recomputation from
   artifacts (EFD, postings, perfect-OCR text) with the same book-side
   conditions and a bank lookup in place of the keyword test. **The oracle
   gate for the subtle slice does not exist until the oracle owner wires it
   in** (`src/malha/oracle/` is outside this workstream). Until then AGENTS
   rule 5 applies: no subtle-slice run counts.
3. *The DANFE wording differs from the XML/C170 description on every scanned
   purchase.* The reading is "ERP short name vs supplier commercial
   description". The NF-e XML in `docs/nfe/` still carries the booked
   wording, which a real XML would not; this is a declared approximation.
4. *Scenario-level realism is the author's judgment*, not a sampled corpus of
   real receipts; no claim about frequency of such wording in practice.
5. *An explicitly listed non-lexical class in a subtle world* (the design
   deals 0–1 per world) is injected exactly as in the overt profile.

## 6. Pools, stratification and commands

Design files (committed; built by arithmetic on seed numbers and
string-seeded shuffles — no world is built to produce them):

- `results/v22/design/confirmatory_601_660.json`
- `results/v22/design/subtle_701_730.json`
- `results/v22/design/smoke_101_105.json` (debugging; never evidence)

Each row fixes the explicit `defect_classes` list of one seed; `generate`
passes it to `build_world`, so the legacy `rng.sample` draw is not used.

**Confirmatory, seeds 601–660, overt** (`design_confirmatory()`):

1. Build 60 cells: 10 single-class cells for each of the 4 scan classes (40);
   10 two-class cells over the pair sequence (0,1),(2,3),(0,2),(1,3),(0,3),(1,2),(0,1),(2,3),(0,2),(1,3)
   of class indices, which uses every class 5 times; 10 cells with no scan
   class.
2. Shuffle the cells with `random.Random("malha-v22-design:confirmatory:cells")`
   and assign them to seeds 601…660 in order.
3. Book-side count per world, cycled within cell type so every world has 1–3
   defects: no-scan cells 1,2,3,…; one-scan cells 0,1,2,…; two-scan cells 0,1,….
4. Deal that many distinct classes from a balanced deck of the 15 v1 classes
   (`random.Random("malha-v22-design:confirmatory:book")`; deck reshuffled when empty).

**Subtle, seeds 701–730** (`design_subtle()`):

1. The 6 unordered pairs of the 4 lexical classes × 5 worlds = 30 cells.
2. Shuffle with `random.Random("malha-v22-design:subtle:cells")`, assign to 701…730.
3. Worlds at odd positions additionally get 1 non-lexical class dealt from a
   balanced deck of the other 15 classes
   (`random.Random("malha-v22-design:subtle:other")`).

The resulting counts (worlds per class, defects per world) are in each design
file's `summary` block and are locked by `tests/test_generator_v22_design.py`;
they are deliberately not repeated here.

**Guards in `scripts/generate_v22_pool.py`:** `generate` refuses the
`confirmatory` and `subtle` slices unless the git tag `prereg-v3` exists;
refuses if the committed design file differs from what the script computes;
refuses if `GEN_VERSION != "2.2"`; skips worlds that already exist (never
overwrites).

**Commands, in order** (from the repo root):

```bash
# 0. design is already committed; verify it has not drifted
uv run python scripts/generate_v22_pool.py design --check

# 1. pipeline smoke on seeds 101-105 (allowed before the freeze; not evidence)
uv run python scripts/generate_v22_pool.py generate --slice smoke --pool /tmp/v22smoke --workers 5
uv run python scripts/generate_v22_pool.py inventory --slice smoke --pool /tmp/v22smoke --out /tmp/v22smoke/inventory.json

# 2. ONLY after `git tag prereg-v3` exists on the commit that freezes PRE-REGISTRATION-V3.md
uv run python scripts/generate_v22_pool.py generate --slice confirmatory \
    --noise clean mild_scan noisy_scan --workers 8
uv run python scripts/generate_v22_pool.py generate --slice subtle \
    --noise clean mild_scan noisy_scan --workers 8

# 3. inventory shape + design conformance (writes results/v22/design/scan_inventory_shape_<slice>.json)
uv run python scripts/generate_v22_pool.py inventory --slice confirmatory
uv run python scripts/generate_v22_pool.py inventory --slice subtle

# sharding across machines: --seeds 601-630 / --seeds 631-660 (same --pool)
```

Output layout: `results/v22/pool/<slice>/<noise>/seed<N>/` plus
`results/v22/pool/<slice>/POOL_MANIFEST.json` (design hash + per-world
`world_hash`). `mild_scan`/`noisy_scan` worlds need Tesseract on the
generating machine, as in v2 (`forge/generator.py::render_scan_layer`); a
machine without it silently writes perfect-layout OCR under noise, so check
`backend_name` in `docs/ocr/*.json` before trusting a noisy pool.

## 7. Compatibility

- `build_world(seed, defect_classes=...)` keeps its signature;
  `lexical_profile` is a new keyword defaulting to `"overt"`.
- Any 2.1 world differs from its 2.2 counterpart (scan plan, injector target
  choice, defect order: scan-class defects now come after book-side ones in
  `defects.json`). The committed 2.0 locked pool is not regenerated.
- `tests/test_floors.py` builds seed 601 (with an explicit two-class list, at
  whatever `GEN_VERSION` is current) for a floor regression test. That
  predates this work; it scores no arm on the registered world, whose defect
  list is the design's, but it is disclosed in PRE-REGISTRATION-V3 §4.
