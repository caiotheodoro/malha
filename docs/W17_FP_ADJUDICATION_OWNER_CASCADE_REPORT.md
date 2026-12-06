# Wave 17, lane `fp-adjudication-owner-cascade-deepening` — report

Decision entry: D233 (the number is the integration's to settle). Branch:
`hillclimb/w17/malha-fp-adjudication-owner-cascade-deepening`, from
`hillclimb/w16-integrated-malha`. No human verdict or model verdict was created, and none
from a program is committed. Numbers are in `results/v22_fp_adjudication_owner_cascade/`.

The wave-16 verifier reported no blocking finding and intentionally preserved human
false-positive adjudication as an owner item. This lane does not close that item: no program
can supply the owner decision or the people. It deepens readiness after D228 by making the
artifact dependency cascade executable and observable.

## What changed

| | |
|---|---|
| `scripts/fp_adjudication_owner_cascade.py` | new: dependency scanner and cascade, cross-artifact controls, synthetic cascade/rollback drills, state refresh and exact operator agenda |
| `results/v22_fp_adjudication_owner_cascade/` | `DEPENDENCY_CASCADE`, `CASCADE_DRILLS`, `CROSS_ARTIFACT_CONTROLS`, `OPERATOR_AGENDA` and README, each as JSON and/or Markdown |
| `tests/test_v22_fp_adjudication_owner_cascade.py` | new, offline apart from deterministic temporary scratch drills; no skip |
| `Makefile` | new owner-cascade builder/check/verify/refresh/agenda/drills targets |
| `scripts/lane_check_tier.py`, `docs/LANE_CHECK_TIER.md`, `results/lane_check_tier/` | D233 rows and regenerated probe/coverage renderings |
| `docs/DECISIONS.md` | D233, appended |

Not changed: every issued file, every file of D116, D163, D172, D181, D196, D208, D219 or
D228, anything under `results/v22/` apart from reading the committed estimate status,
anything frozen or sealed, and every human-review path. The drill's owner-decision-shaped
file is an invalid fixture in a temporary directory, not a decision.

## What the deepening adds

`DEPENDENCY_CASCADE` names the observable artifact triggers: the owner decision, rater
filesets, lock, worksheet, adjudication issue set, returned CSV supplied to the operator,
file in place, withdrawal, ordinary reversal, late take-back, reconciliation report,
closure, seals and the post-closure estimate state. Each trigger names the generated
readiness artifacts it invalidates, the controls to read and the one refresh command.

`CASCADE_DRILLS` observes those dependencies in a scratch review. Dry runs and guarded
refusals are negative space: because they write nothing, they fire no cascade. The ordinary
reversal and late take-back rows check the rollback cascades and independently compare the
worksheet bytes across key, trail and rollback records.

`CROSS_ARTIFACT_CONTROLS` compares the live D219/D228 records, owner-decision state, review
stage, refresh write lists, scanner/trigger agreement, rollback command discipline,
protocol and issued-pin hashes, agenda stage discipline and absence of unguarded operator
instructions. Conditional controls compare scan triggers with adjudication trail states and
lock hashes once a valid owner decision exists.

`OPERATOR_AGENDA` prints the exact ordered operator agenda from the current stage. Every
artifact-appearance step carries `audit-current` and the cascade refresh; import, closure
and rollback write commands remain behind their dry runs; the unguarded older importer is
present only as a labelled negative control in scratch drills, never as an instruction.

## Checks run in the lane

Focused checks only, as required for the shared machine:

- `python -m pytest tests/test_v22_fp_adjudication_owner_cascade.py -q`
- `python scripts/fp_adjudication_owner_cascade.py`, `--check`, `verify` and `refresh --dry-run`
- `python scripts/lane_check_tier.py probe --only fp-adjudication-owner-cascade-verify fp-adjudication-owner-cascade-agenda --write`
- `python scripts/lane_check_tier.py build` and `python scripts/lane_check_tier.py --check`
- `ruff` on the lane's script and test and on the touched lane-check file

`make validate` and the whole suite were not run. Integration owns broad validation.

## Not done

No person judged anything. The owner has not decided design, rater ids, adjudicator id or
the unresolved-disagreement policy. The cascade cannot prove who wrote a file. It scans
presence, hashes and machine records; semantic validation remains with the protocol's own
checkers. An externally supplied returned CSV is visible to the cascade only when the
operator names it. The artifacts are state-dependent and intentionally fail verification
when owner or review files change until the refresh runs.
