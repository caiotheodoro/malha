# DATASET-CARD — malha worlds (draft until first pool publication)

| Field | Value |
|---|---|
| artifact | `caiotheodoro/malha-worlds` (planned; unpublished) |
| composition | seeded synthetic companies: docs + postings + ECD + EFD-Contrib + truth |
| size | open question — resolved by the P1 pilot-gate run, not before |
| defects | 15-class taxonomy (`taxonomy.json`); implemented vs registered separated in `forge/defects.py::REGISTRY` |
| ground truth | `truth/postings.jsonl` + `truth/defects.json` — never shipped inside eval observations |
| provenance | 100% generated; calibration inputs public (SICONFI/CGU/CVM/CNPJ) — LINEAGE.md |
| license | Apache-2.0 (code); worlds inherit the same |
| contamination | signature file per pool; MinHash probe results committed |
| limitations | synthetic texture; private-ECD transfer unmeasured; `agent_judgment` classes only exist as injected defects (COVERAGE.md) |
