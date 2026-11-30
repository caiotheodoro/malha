# LINEAGE — what predates malha, and from where

## Internal lineage

| From | What malha takes |
|---|---|
| `reconforge` | The forge recipe verbatim: seeded generator → deterministic oracle → signature-disjoint contamination → trained vs frontier arms → across-seed spread. CONTRACTS/PRE-REGISTRATION structure. The retraction lesson: claims at mean − 1 SD or not at all. |
| `assay` | Priced-defect evaluation: expected loss against `flag_everything` as the floor, env-resampled intervals, the semantic-gate lesson (model observes, code decides). `malha_rules`-as-arm is the assay question applied inside the domain. |
| `lossbench`/`substrate` | Expected-loss objective + the record→calibrate→decide→escalate→replay control plane shape for the eval harness. |
| `proctor` | Oracle-priced agent actions — the reward-side pricing pattern. |
| `specula`/`suture`/`plumb`/`habeas` | The verifier-as-oracle fine-tune recipe (QLoRA SFT → GRPO/RLVR → ReST-EM), here mapped onto Tinker instead of local/Modal/AWS GPU. |
| `nfse-canvas` | Brazilian fiscal-document generation care (pinned templates, check-digit-valid synthetic identifiers). |

## External lineage (prior art, credited)

| Source | What it contributes to malha |
|---|---|
| `sped-br/python-sped` (vendored in `data/spec/src/`, sha256 recorded) | The field-level encodings of the ECD and EFD-PIS/COFINS leiautes that seed `data/spec/*.json`. Apache-style OSS; provenance in each JSON. |
| `akretion/sped-extractor` | Proof that official spec PDFs are machine-extractable; the cross-check path in `data/spec/EXTRACTION.md`. |
| FinBalance, APEX-Accounting, Ramp Bench, CAB, closebench, LedgerGym, Ledgerline | The crowded bookkeeping-benchmark line malha deliberately differs from — see `docs/SURVEY.md`. |
| CGU Portal da Transparência NF-e corpus; `rafabueno`/`fredguth` derivatives | Document-texture statistics for the NF-e generator (public, ODbL/CC-BY). |
| SICONFI MSC API (Tesouro Nacional) | Real trial-balance distributions for calibration sanity (public-sector caveat in COVERAGE). |
| CVM dados abertos (DFP/ITR) | Private-sector statement aggregates for scale calibration. |
| Lei 8.218/1991 art. 12; IN RFB 2.003/2021; IN RFB 1.252/2012 | The statutory fine table — number provenance for the loss model. |
| Thinking Machines `Inkling-2-Mini` + Tinker | Trained-candidate stack (D004). |

## What is NOT lineage (checked, not used)

- No real ECD/EFD files exist in this repo — private data, never touched.
- No CARF/jurisprudence corpus — a different project axis (outcome prediction),
  not needed for artifact verification.
