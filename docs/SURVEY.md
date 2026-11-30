# SURVEY — what exists, what is taken, what is open

Compiled 2026-11-23. The accounting-agent space moved fast this year; this
file is why `malha` is shaped the way it is. Re-check before any submission.

## Taken — accounting agent benchmarks/envs

| Artifact | What it is | What it does not do |
|---|---|---|
| FinBalance (arXiv:2606.15949) | multi-doc → journal entries → balance sheet; deterministic generator; 23 inconsistency codes; replay-ledger check | no regulatory filing artifact; US-generic; eval-only; no priced loss |
| APEX-Accounting (arXiv:2607.27189, Mercor×Ramp) | 160 expert tasks / 10 worlds; rubric-graded; closed set | closed; rubric graders not oracle-verified; no Brazil |
| Ramp Accounting Bench (labs.ramp.com) | 137 tasks / 22 QuickBooks worlds / 92 tools | proprietary; US GAAP; eval-only |
| CAB — Crypto Accounting Bench (arXiv:2609.14811) | 118 journal-entry reconstruction tasks, verified | narrow asset class; eval-only |
| closebench (PyPI) | seeded double-entry ledgers + planted close errors + grader | ~140-entry scale; month-end only; en/ru |
| LedgerGym, Ledgerline, Archytas LedgerOps, g-factor gyms | dev-tool/commercial envs: bookkeeping twins, close/rev-rec | commercial or small; no filings; no trained models |

## Taken — adjacent

- **XBRL auto-tagging**: FiNER-139, FNXL, FLAN-FinXC, XBRLTagRec, FinTagging
  (structure-aware full US-GAAP). Mature; a CVM-DFP variant would be
  incremental.
- **CARF corpus**: ~587k tax-appeal decisions public/commercial; the federal
  government already runs IARA on 500k+ decisions.
- **CFC Exame de Suficiência**: GPT-4/4o benchmarked ≥3 times (71–88% pass).
- **NCM classification**: CGU publishes 3M+ NF-e line items with declared
  NCMs; a published dataset exists.
- **SPED tooling**: `mcp-fiscal-brasil` (44 MCP tools incl. `analisar_sped`),
  `analise-sped-fiscal-efd` (browser cross-checks), **LTT NAXX** (commercial
  product cross-validating SPED-Fiscal/EFD-Contrib/ECD with audit rules).
  Products validate the pain — none ships an open env, oracle, benchmark or
  trained model.

## Open — the space malha claims

1. **Regulatory-filing artifacts** as the env object (not the books — the
   government-spec'd, cross-validated filing set).
2. **Brazilian/SPED-shaped** anything in agentic eval. Zero hits.
3. **Trained models**: every benchmark above is eval-only. SFT→RL against a
   spec oracle is unclaimed in this domain.
4. **Legally priced outcomes**: expected loss in statutory fines, not
   invented severity weights.
5. **Cross-obligation consistency** (ECD↔EFD↔docs) — the actual malha fina
   mechanism — as a defect layer.

## Competition watch

The risk is a US-jurisdiction equivalent or a Ramp/Mercor expansion, not a
second Brazilian one — the spec depth is the moat. Mitigation: P1 publishes
the priced floors table early (arXiv + HF dataset) before P4 polish.
