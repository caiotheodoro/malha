# Wave 16, lane `fp-adjudication-execution-automation` — report

Decision entry: D223 (the number is the integration's to settle). Branch:
`hillclimb/w16/malha-fp-adjudication-execution-automation`, from
`hillclimb/w15-integrated-malha`. No human verdict or guess was created, and none from a
program is committed. Numbers are in `results/v22_fp_adjudication_execution_automation/`.

The wave-15 verifier intentionally preserved human false-positive adjudication as an owner
item. This lane does not close that item: no program can supply the owner decision or the
people. It deepens execution readiness by automating the state-dependent pieces the operator
would otherwise have to regenerate and assemble by hand.

## What changed

| | |
|---|---|
| `scripts/fp_adjudication_execution_automation.py` | new: owner-precondition report, corrected exact operator-next output, returned-CSV validation, rollback drill runner, missing-data audit refresh, byte check and read-only verify |
| `results/v22_fp_adjudication_execution_automation/` | `OPERATOR_NEXT.md/.json`, `OWNER_PRECONDITIONS.md/.json`, `RETURNED_CSV_DRILLS.md/.json`, `ROLLBACK_DRILLS.md/.json`, `AUDIT_REGENERATION.md/.json`, `README.md` |
| `tests/test_v22_fp_adjudication_execution_automation.py` | new, offline apart from deterministic scratch drills; no skip |
| `Makefile` | new execution-automation builder/check/verify and operator-facing state/validation/drill targets |
| `scripts/lane_check_tier.py`, `docs/LANE_CHECK_TIER.md`, `results/lane_check_tier/PROBE.json` | D223 rows; verify plus the two read-only state gates are receipt-tier rows, the rebuild and operator tools remain worker-only |
| `docs/DECISIONS.md` | D223, appended |

Not changed: every issued file, every file of D116, D163, D172, D181, D196 and D208,
anything under `results/v22/`, the protocol hash, anything frozen or sealed. The fixed
operator packet and rehearsal artifacts of D219 are not edited. The refresh command may
rewrite only D219's generated missing-data audit renderings and package README using D219's
own rendering functions.

## What the automation adds

`refresh-audit` regenerates the state-dependent artifacts after an owner decision or human
file appears: the D219 missing-data audit renderings, the owner preconditions, the exact
operator-next output and the README. Its dry run writes nothing. It does not rerun the
synthetic rehearsal; the byte-for-byte check does that.

`owner-preconditions` prints the machine rows and owner-decision row of the existing
preflight as machine-readable evidence, with the same go/no-go exit discipline.

`operator-next` inherits the review stage reading of D172 but corrects the adjudication
commands to the guarded D208 tools and the D219 returned-file audit. While an adjudication
sheet is out it prints separate branches for a returned file, no return, an ordinary rollback
and the late-file take-back. It takes none of them.

`validate-csv` wraps the D219 missing-data audit with an explicit operator disposition and a
field-count shape check. It distinguishes complete, intentionally partial, all-empty and
malformed returns without copying an answered value.

`drills` reruns the rollback rows of the D219 synthetic rehearsal on temporary placeholder
codes and holds the exact dry-run-then-write command pairs.

## Checks run in the lane

Focused checks only, as required for the shared machine:

- `python -m pytest tests/test_v22_fp_adjudication_execution_automation.py -q`
- `python scripts/fp_adjudication_execution_automation.py` and `verify`
- `python scripts/fp_adjudication_execution_automation.py --check`
- `python scripts/fp_adjudication_execution_automation.py refresh-audit --dry-run`
- `python scripts/lane_check_tier.py probe --only` for the new receipt-tier rows, `build`,
  and `--check`
- `ruff` on the lane's script and test, plus the touched lane-check file and Makefile
  inspection

`make validate` and the whole suite were not run. Integration owns broad validation.

## Not done

No person judged anything. The owner has not decided design, rater ids, adjudicator id or
the unresolved-disagreement policy. The automation does not edit the D172 runbook; it
supersedes the operational command list only where that list predates the guarded tools. It
cannot prove authorship of a human file. CSV validation does not decide whether a partial
return is acceptable. The artifacts are state-dependent and intentionally fail verification
when owner or review files change until `refresh-audit` is run.
