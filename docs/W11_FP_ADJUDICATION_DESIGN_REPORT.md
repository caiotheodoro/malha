# Wave 11, lane `fp-blind-adjudication-power-design` — report

Decision entry: D172. Branch: `hillclimb/w11/malha-fp-blind-adjudication-power-design`,
from `hillclimb/w10-integrated-malha`. No human verdict or guess was created, and none from
a program is committed. Numbers are in `results/v22/fp_audit/adjudication_design/`.

The wave-10 verifier's blocking finding (the skip-profile page) is outside this lane and is
not touched. Its open item "no human FP verdict" is not closed here and cannot be closed by
a program.

## What changed

| | |
|---|---|
| `scripts/fp_adjudication_design.py` | new: design reading, blind adjudication sheet with audit, import and trail, return reading, owner's next step, dry run |
| `results/v22/fp_audit/adjudication_design/` | `POWER_DESIGN.*`, `ADJUDICATION_DRY_RUN.*`, `OWNER_RUNBOOK.md`, `OWNER_PACKET.sh`, `README.md` |
| `tests/test_v22_fp_adjudication_design.py` | new, offline |
| `Makefile` | `fp-adjudication-design`, `-check`, `-verify`, `fp-owner-next` |
| `docs/DECISIONS.md` | D172, appended |

Not changed: every issued file, every file of `fp_protocol.INSTRUMENT_FILES`, every file of
D163, the protocol hash, anything frozen or sealed.

## What it says

`POWER_DESIGN.md` is the page. In words: under D064's uniform reading the hand audit can
move one of the four registered contrasts and not the other three; for that one there is a
band of shares the audit as sampled is not expected to place on either side; and the normal
interval built from D064's variance formula covers less often than its level in places.
The figures and the scenarios behind them are in the page and in `POWER_DESIGN.json`.

## Checks run in the lane

Focused only, one process at a time: `fp_adjudication_design.py`, `--check`, `verify`,
`owner-next` (exit 2, waits on the owner), `OWNER_PACKET.sh` (exit 2),
`tests/test_v22_fp_adjudication_design.py`, `ruff check` on the two new Python files,
`fp_execution.py --check` and `preflight` (exit 2, `no_go`), `fp_protocol.py verify`. Not
run: the full suite, `make validate`, the provenance, frozen and privacy gates, any release
or closing step. The interpreter was a sibling checkout's environment with this checkout's
`src/` on the path; no environment was created.

## For the integration

- The decision number (`DECISION` in the script; the generated files print it).
- The new directory under `results/v22/fp_audit/` in the release layers and in any listing
  of writers or provenance.
- `fp-adjudication-design-check` takes minutes (it recomputes one contrast on a finer grid
  and runs the dry run); `-verify` takes seconds.

## Remaining

- A person's verdicts. Nothing here replaces them.
- A contrast with the upheld items unpriced, item by item, once verdicts exist (limit b of
  D172).
- An interval with honest coverage for the share, if the audit's share is to be quoted with
  one (limit c).
- The single-rater path of `owner-next` is written and not rehearsed.
