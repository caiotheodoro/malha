# COVERAGE — what malha cannot see

Written so a reviewer does not have to guess the boundary. Every "cannot" is
deliberate scope, not an omission claim.

## Record coverage

The validator checks only the records in `data/spec/*/coverage`:

- **ECD v1 (26 records)**: `0000 0001 0150 0990 | I001 I010 I050 I051 I075
  I100 I150 I155 I200 I250 I350 I355 I990 | J001 J005 J100 J150 J990 | 9001
  9900 9990 9999`
- **EFD-Contrib v1 (33 records)**: `0000 0001 0110 0140 0150 0190 0200 0990 |
  A001 A100 A170 A990 | C001 C010 C100 C170 C190 C500 C501 C505 C990 | M001
  M100 M105 M200 M500 M505 M600 M990 | 9001 9900 9990 9999`

Everything else — bloco C full detail, I012–I555 parameterized books, J210
(DMPL), bloco K consolidation, EFD bloco D/F/I/P and the whole 1xxx bloco —
is unchecked. A defect that only exists in unchecked records is invisible by
design; the world generator never plants there.

## Obligation coverage

- **No EFD-ICMS/IPI** (state-level apuração, E100/E110) — v2 candidate.
- **No e-Social** (payroll events) — v2+ candidate.
- **No ECF** (tax bookkeeping — deprecated into ECD from 2023+ for most).
- **No DCTF, PGDAS, EFD-Reinf** — out of frame for v1.
- **Reforma Tributária (IBS/CBS)** — excluded until rules freeze; a moving
  oracle is not an oracle.

## Layout-check coverage

L1 validates field presence, kinds and fixed values per the vendored spec
tables. It does **not** check: full regex patterns per field, domain tables
(CFOP validity, NCM validity, município codes — checked only where an L3 rule
needs them), digital signature/hash fields (COD_HASH, ICP-Brasil), file
encoding, or the PVA's complete business-rule set (~hundreds of rules; ours
are the subset listed in `engine/`).

## Realism coverage

- Worlds are synthetic. Private-company ECDs are not public; texture is
  calibrated against adjacent public data (SICONFI MSC trial balances, CVM
  DFP statements, CGU NF-e line items). **Transfer to real filings is
  unmeasured** — stated as a limitation everywhere a number appears.
- `MALHA-REF` is a structural subset of the RFB referencial chart, not the
  official table; C051/I051 rules exercise the *mechanism*, not full taxonomy
  coverage.
- Companies are lucro_real, non-cumulative PIS/COFINS, single-establishment.
  Consolidated groups, SCP, imunes/isentas: out of scope.

## Defect-coverage honesty

`agent_judgment` classes have no deterministic oracle beyond the injection
log — which is exactly why they are the capability test. But it also means a
*non-injected* substantive error in a world cannot be found by construction.
The corpus measures planted-defect detection, not arbitrary-error discovery;
the claim language keeps that distinction.
