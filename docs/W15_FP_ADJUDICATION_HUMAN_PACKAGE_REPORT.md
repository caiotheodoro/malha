# Wave 15, lane `fp-adjudication-human-package-deepening` — report

Decision entry: D212 (the number is the integration's to settle). Branch:
`hillclimb/w15/malha-fp-adjudication-human-package-deepening`, from
`hillclimb/w14-integrated-malha`. No human verdict or guess was created, and none from a
program is committed. Numbers are in `results/v22_fp_adjudication_human_package/`.

The wave-14 verifier's owner-item list kept human false-positive adjudication open by
design. This lane does not close that owner item: no program can supply the person or the
owner's decision. It deepens readiness so the remaining human act has exact guarded
commands, a missing-data audit, and rehearsed rollback paths.

## What changed

| | |
|---|---|
| `scripts/fp_adjudication_human_package.py` | new: exact operator packet builder, current missing-data audit, returned-file audit, synthetic rehearsal, byte check and read-only verify |
| `results/v22_fp_adjudication_human_package/` | `OPERATOR_PACKET.md/.json`, `MISSING_DATA_AUDIT.md/.json`, `PACKAGE_REHEARSAL.md/.json`, `README.md` |
| `tests/test_v22_fp_adjudication_human_package.py` | new, offline apart from the deterministic scratch rehearsal; no skip |
| `Makefile` | new `fp-adjudication-human-package`, `-check`, `-verify`, `-audit` targets |
| `scripts/lane_check_tier.py`, `docs/LANE_CHECK_TIER.md`, `results/lane_check_tier/PROBE.json` | D212 rows; the read-only verify target is in the receipt tier, the rebuild is worker-only |
| `docs/DECISIONS.md` | D212, appended |

Not changed: every issued file, every file of D116, D163, D172, D181, D196 and D208,
anything under `results/v22/`, the protocol hash, anything frozen or sealed.

## What the package adds

`OPERATOR_PACKET.md` is the exact sequence for a real adjudication: owner decision,
preflight, intake, lock, worksheet, blind issue, returned-file audit, guarded import,
withdrawal, late-file take-back, ordinary reversal, reconciliation check, guarded audit
and closure, seals, verification, reveal and estimate. It names the unguarded older
closure/import only as paths not to call directly.

`MISSING_DATA_AUDIT.json` reports the current state without opening human answers: the
owner decision is absent, no per-rater files can yet be named, and the machine-side
preflight rows are otherwise read from the committed records. `audit-data` is the local
read-only command for a returned adjudication CSV; it reports line and adjudication order
for missing fields while copying no answered value.

`PACKAGE_REHEARSAL.md` holds the synthetic matrix: complete and partial imports, an
all-empty refused import that leaves the sheet usable, reveal refused before closure, an
ordinary rollback, a withdrawal, a rehearsed late unguarded import treated as the mistake,
the D208 take-back, closure, verification and void reveals. Every cell was a placeholder.

## Checks run in the lane

Focused checks only, as required for the shared machine:

- `python -m pytest tests/test_v22_fp_adjudication_human_package.py -q`
- `python scripts/fp_adjudication_human_package.py` and `verify`
- `python scripts/fp_adjudication_human_package.py --check` is the same byte-for-byte
  rebuild the committed artifacts were produced by; the make target is present for it
- `python scripts/lane_check_tier.py probe --only fp-adjudication-human-package-verify --write`,
  `build`, and `--check`
- `ruff` on the lane's script and test, plus the touched lane-check files

`make validate` and the whole suite were not run. Integration owns broad validation.

## Not done

No person judged anything. The owner has not decided design, rater ids, adjudicator id or
the unresolved-disagreement policy. The packet does not repair the older runbook text of
D172, because that file is part of an earlier post hoc record; it supersedes the operational
sequence without editing it. The current missing-data audit is a snapshot and must be
regenerated once owner or human files exist. It hashes files and cannot prove authorship.
