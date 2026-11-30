# Architecture

## Pipeline

```
seed ──> company ──> economy ──> ledger ──> render ──> world/
   │        │           │          │          │         ├─ docs/ (nfe xml, extrato, policy)
   │        │           │          │          │         ├─ ecd.txt
   │        │           │          │          │         ├─ efd_contrib.txt
   │        │           │          │          │         └─ truth/{postings,defects}
   │        │           │          │          │
   │        │           │          │          └─ pipe-delimited records, comma decimals,
   │        │           │          │            bloco-9 control totals computed last
   │        │           │          │
   │        │           │          └─ postings → monthly I150/I155 → J100 (patrimonial)
   │        │           │             → J150 (result) → M200/M600 apuração
   │        │           │
   │        │           └─ document-level transactions (nf-e, energy, payroll, services)
   │        │
   │        └─ profile: cnpj (synthetic, unassigned), sector, receita, CoA (~60–120 leaves),
   │            MALHA-REF referencial subset
   │
   └─ numpy Generator(PCG64), seeded; Decimal money everywhere

defect injector (forge/defects.py)
   reads a clean world → applies seeded draws from REGISTRY → writes the defective
   variant + truth/defects.json. Injectors operate on the *artifacts* (files +
   postings), not on rendered text, so both render paths stay consistent.

verifier stack (engine/)
   L1 layout      ── spec-table field checks (kinds, required, fixed values)
   L2 invariants  ── Dr=Cr per I200; I150/I155 reconciliations; J100/J150 ties;
                     9900/9990/9999 totals; referencial completeness
   L3 malha       ── cross-filing rules, each registered with a legal citation:
                     MALHA-PART (0150 masters), MALHA-DOC (C100 ↔ postings),
                     MALHA-APUR (M200/M600 ↔ J150), …
   L4 oracle      ── recomputes defects from artifacts; gate = 100% agreement
                     with truth/defects.json on the pilot set

episode (env/)
   reset(world) → observation {virtual fs: ecd.txt, efd_contrib.txt, docs/, policy.md}
   step(tool_call) → tool result + cost meter
   scoring → eval/scorer.py matches findings → eval/loss.py prices → intervals.py
```

## Invariants the design must keep (tests enforce)

- The generator never reads `truth/defects.json`; the oracle never reads the
  generator's internals — the contract is the rendered artifact.
- A clean world produces **zero** L1/L2/L3 findings. `test_clean_world` holds
  this; if the engine flags a clean world, the engine is wrong, not the world.
- Every injected defect lands inside a declared anchor span (file + record +
  line range) that citations are scored against.
- Record render is spec-driven: `records.py` renders field-by-field from
  `data/spec/*.json`; there is one place where "the leiaute" lives.

## Known seams (stated, not hidden)

- **Referencial.** The real RFB referencial chart is a published table we do
  not yet vendor; `MALHA-REF` is our structural subset. C051/I051 mapping is
  exercised, but coverage of the official referencial is declared in COVERAGE.
- **Encoding.** We emit UTF-8. Real-world SPED files vary; encoding quirks are
  out of L1 scope for v1 (COVERAGE).
- **EFD-Contrib non-cumulative only.** Regime is fixed `lucro_real` +
  non-cumulative PIS/COFINS for v1; cumulative regime is a later scope
  decision (DECISIONS).
- **e-Social / EFD-ICMS absent.** Cross-obligation surface v1 is ECD↔EFD-C.
  Payroll and ICMS are expansion classes, documented in COVERAGE.
