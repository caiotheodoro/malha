# RUBRIC — self-score against the bar this workspace holds

Scored honestly at each milestone. A category is either evidenced or it is 0
— no partial credit for intent.

| Category | Weight | What earns it | Now |
|---|---|---|---|
| Frozen contract & pre-registration before src | 15 | tag `prereg-v1` precedes experiment code | 15 |
| Oracle independence | 15 | oracle recomputes from artifacts; 100% pilot gate; no read of `truth/defects.json` | 0 — pending P1 gate |
| Determinism | 10 | same seed → byte-identical; test enforces | pending test |
| Declared coverage | 10 | unchecked surface named in COVERAGE, not implied-checked | 10 |
| Statutory pricing | 10 | every exposure cites the law; P_aut quarantined + triple-profiled | 10 |
| Floors published | 15 | `file_as_is`, `flag_everything`, `malha_rules`, `stratified_random` with intervals | 0 — P1 |
| Capability comparison | 10 | agent arms vs engine, priced, intervals, guards | 0 — P2 |
| Trained result | 10 | ≥3 seeds, mean − 1 SD, or the honest underpowered report | 0 — P3 |
| Self-attack | 5 | RED-TEAM findings count, unedited | 0 — P1 |
| **Total** | 100 | | **35** |

The 35 is the correct score for a scaffold: the contract, coverage, and
pricing structure exist; nothing is yet measured.
