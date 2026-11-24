# malha — Shared Contracts

Coordination contract for every parallel workstream. Frozen once committed;
changes require a dated `docs/DECISIONS.md` entry *and* measured evidence.
This file assigns per-directory ownership so parallel agents cannot collide.

## Repo layout (ownership boundaries — do not cross)

| Path | Owner | What it is |
|---|---|---|
| `src/malha/forge/` | forge agent | Company/economy/ledger generator, defect injector, signatures, contamination |
| `src/malha/oracle/` | oracle agent | Recompute-from-artifact gate; never reads `world.defects` |
| `src/malha/engine/` | engine agent | L1 layout validator, L2 invariants, L3 malha rules |
| `src/malha/env/` | env agent | Episode schema, tool surface, OpenEnv-shaped server |
| `src/malha/eval/` | eval agent | Arms, scorer, loss model, intervals, runner |
| `src/malha/model/` | model agent | Tinker SFT/RL drivers, trace curation (P3) |
| `src/malha/data/` | data agent | Spec tables, calibration pipelines (SICONFI/CGU/CVM/CNPJ) |
| `data/spec/` | data agent | Vendored spec sources + extracted JSON (provenance inside) |
| `docs/`, root files | shared | Doc spine; `docs/DECISIONS.md` append-only |
| `tests/` | shared | Each owner tests its own tree; `tests/test_contracts.py` is shared |

## World schema (every generator output)

A world is a directory:

```
world/
  world.json        # profile + signature (below)
  docs/             # source documents: nfe/*.xml, extrato/*.csv, policy.md
  ecd.txt           # pipe-delimited ECD, v1 record subset
  efd_contrib.txt   # pipe-delimited EFD-Contribuições, v1 record subset
  truth/postings.jsonl      # ground-truth journal entries (never shown to agents)
  truth/defects.json        # injected defect list — oracle ground truth (never shown)
```

```json
{
  "world_id": "malha-000001",
  "seed": 42,
  "signature": "sha256 over sorted truth fields — see forge/signatures.py",
  "company": {
    "cnpj": "synthetic, valid check digits, drawn from the reserved 99.xxx.xxx base declared in forge/company.py",
    "nome": "...", "uf": "SP", "cnae": "...",
    "regime": "lucro_real",
    "receita_bruta_periodo": "decimal BRL"
  },
  "periodo": {"dt_ini": "01012025", "dt_fin": "31122025"},
  "spec_versions": {"ecd": "v1-subset", "efd_contrib": "v1-subset"},
  "defects_injected": ["unrecorded_nfe", ...]
}
```

## Finding schema (every arm output)

```json
{
  "findings": [
    {
      "defect_class": "unrecorded_nfe",
      "severity_class": "incorrect_omission",
      "citations": [{"file": "efd_contrib.txt", "record": "C100", "line": 412}],
      "evidence": "CHV_NFE 3525... has no I200 within period",
      "confidence": 0.9
    }
  ]
}
```

Matching rule (scored in `eval/scorer.py`): a finding is a **catch** if
`defect_class` matches the oracle entry AND at least one citation resolves to
the injected site (record + line within the defect's anchor span). Otherwise
it is a **false positive**.

## Defect taxonomy (frozen — taxonomy.json is the machine copy)

15 classes across four detection layers. `detectable_by` declares which
verifier layer can find the class *deterministically*; `agent_judgment`
classes are where C2 is decided.

| id | layer | detectable_by | severity_class |
|---|---|---|---|
| unbalanced_entry | intra_ledger | L2 | presentation |
| coa_referencial_gap | intra_filing | L2 | presentation |
| j100_vs_i155_break | intra_filing | L3 | incorrect |
| duplicate_posting | intra_ledger | L3 | incorrect |
| unrecorded_nfe | cross_filing | L3 | incorrect_omission |
| nfe_value_mismatch | cross_filing | L3 | incorrect |
| apuracao_vs_dre | cross_filing | L3 | incorrect |
| participant_master_break | cross_filing | L3 | presentation |
| cutoff_violation | substantive | L3_assist | autuacao_parameter |
| pis_cofins_ineligible_credit | substantive | agent_judgment | autuacao_principal |
| transitoria_parking | substantive | agent_judgment | autuacao_parameter |
| expense_personal_mixed | substantive | agent_judgment | autuacao_principal |
| layout_violation | syntactic | L1 | presentation |
| control_total_forgery | syntactic | L1 | presentation |
| sequence_gap | intra_filing | L3_assist | state_parameter |

Implemented status lives in `forge/defects.py::REGISTRY`; a class is either
`implemented` (injector exists, oracle gate passes) or `registered` — and the
published defect count always separates the two.

## Statutory fine table (number provenance — cite the article, never paraphrase)

| severity_class | exposure rule | citation |
|---|---|---|
| presentation | 0.5% × receita_bruta_periodo | Lei 8.218/1991 art. 12, I; IN RFB 2.003/2021 art. 11 |
| incorrect | min(5% × operation_value, 1% × receita_bruta_periodo) | Lei 8.218/1991 art. 12, II |
| incorrect_omission | min(5% × omitted_value, 1% × receita_bruta_periodo) | Lei 8.218/1991 art. 12, II |
| late_delivery (reserved) | 0.02%/day × receita_bruta, cap 1% | Lei 8.218/1991 art. 12, III |
| autuacao_parameter | P_aut × (0.75 × principal + SELIC_accrual) | **parameter** — profiles below |
| autuacao_principal | P_aut × (0.75 × evaded_tax + SELIC_accrual) | **parameter** — profiles below |
| state_parameter | state ICMS schedule | **parameter** — profiles below |

Reductions (art. 12 parágrafo único; IN RFB 2.003/2021 arts. 11–12): ×0.5 when
regularized before procedimento de ofício; ×0.25 when inside the intimação
deadline. `auditoria` mode evaluates a pre-filing review, so the **0.5 factor
is the default profile** — the defect is found before the fisco sees it only
if the agent misses it.

## Loss profiles (P_aut is the one judgment parameter — three profiles, all reported)

| profile | P_aut | rework_cost_per_fp (BRL) | use |
|---|---|---|---|
| conservative | 0.05 | 500 | floor for claims |
| neutral | 0.15 | 1,500 | default headline |
| aggressive | 0.40 | 4,000 | stress arm |

Expected loss per arm: `Σ_missed exposure(class, world) + n_fp × rework_cost`.
Any headline must hold in all three profiles or the divergence is the result.

## Splits and the single-use rule

- **signature** = SHA-256 over sorted ground-truth fields
  (`forge/signatures.py`). Train/dev/test pools are signature-disjoint; a
  MinHash near-duplicate probe (Jaccard threshold 0.8) must read ~0 across
  splits and ~1 on an intentional leak.
- **dev** pools: seeds 7, 13, 42 — used for every choice.
- **test** pool: seed **999** — signatures committed before any scoring;
  scored at most once per published claim; burned if used for selection.
- The generator is **versioned**: `GEN_VERSION` in `forge/__init__.py`; a
  version bump re-derives signatures and rotates the test seed.

## Base models and arms (fixed — revisable with evidence in DECISIONS)

- API arms: `deepseek` (api.deepseek.com, current chat model),
  `gemini-2.5-flash` + `gemini-2.5-pro` where budget allows.
- Local arm: `qwen3:8b` via llama.cpp/Ollama on CPU — smoke scale only.
- Trained candidate: `thinkingmachines/Inkling-2-Mini` via Tinker LoRA;
  fallback `Qwen/Qwen3-8B` if the Tinker gate fails (`docs/HANDOFF.md` Q1).
- Scripted floors: `file_as_is`, `flag_everything`, `stratified_random`,
  `malha_rules`, `direct_prompt`.

## Cross-cutting rules

- **Secrets**: never in code/tests/logs; env vars only (`DEEPSEEK_API_KEY`,
  `GEMINI_API_KEY`, `TINKER_API_KEY`).
- **Determinism**: every entrypoint takes `--seed`; same seed → byte-identical
  artifacts. `tests/test_determinism.py` enforces it.
- **Determinism of money**: all amounts are `Decimal`, cents-exact, rendered
  with comma decimals per SPED convention.
- **Synthetic identity**: generated CNPJs must pass check-digit validation and
  are drawn from the `99.xxx.xxx` base convention declared in
  `forge/company.py`. Absolute certainty of unassignment is impossible; the
  convention plus clearly-synthetic names is the control. Never emit a
  real-sourced CNPJ.
- **No model ever scores**: verifier layers and the oracle are programs. Model
  output is evidence, never verdict.
- **Compute etiquette**: the 4 VMs run generation/eval/data pipelines; model
  training is Tinker-side orchestration from `farm-local`.
