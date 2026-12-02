# Wave 10, lane `fp-blind-review-execution-infrastructure` — report

Decision entry: D155. Branch: `hillclimb/w10/malha-fp-blind-review-execution-infrastructure`,
from `hillclimb/w9-integrated-malha`. No human verdict or guess was created, and none from
a program is committed. Numbers are in `results/v22/fp_audit/execution/`.

The wave-9 verifier reported no blocking finding. Its open item "no human FP verdict" is
not closed here and cannot be closed by a program.

## What changed

| | |
|---|---|
| `scripts/fp_execution.py` | new: return and import, trail, analysis plan and its readings, adjudication count, owner's decision and preflight, dry run |
| `results/v22/fp_audit/execution/` | `OWNER_PACKET.md`, `OWNER_DECISION.template.json`, `ANALYSIS_PLAN.json`, `EXECUTION_DRY_RUN.*`, `README.md` |
| `tests/test_v22_fp_execution.py` | new, offline |
| `Makefile` | `fp-execution`, `fp-execution-check`, `fp-execution-preflight` |
| `docs/DECISIONS.md` | D155, appended |

Not changed: every issued file, every file of `fp_protocol.INSTRUMENT_FILES`, the protocol
hash, anything frozen or sealed.

## Checks run in the lane

Focused only, one process: `fp_execution.py`, `--check`, `preflight` (exit 2, `no_go`,
awaiting the owner), `tests/test_v22_fp_execution.py`, `ruff check` on the two new Python
files, `fp_protocol.py verify`, `fp_machine_dry_run.py verify`,
`fp_packet_completion.py verify`. Not run: the full suite, `make validate`, the provenance,
frozen and privacy gates, any release or closing step. The interpreter was a sibling
checkout's environment with this checkout's `src/` on the path; no environment was created.

## For the integrator

- Renumbering: set `DECISION` in `scripts/fp_execution.py`, run `make fp-execution`.
- A lane that edits an instrument file moves the protocol hash; run `make fp-execution`
  after it, or `fp-execution-check` and the test fail.
- The new directory is under a tree the release layers list: refresh them in the closing
  order. The decision-range macro is not rebuilt.
- `fp-execution-check` and `fp-execution-preflight` are in no CI tier; the test file runs
  the first one's comparison. `preflight` exits 2 by design until the owner decides.

## Left open

- The owner's decision (`OWNER_DECISION.json` is absent). No reviewer has a packet.
- `return-pack --packet` on a packet with real scan images was not exercised.
- The new commands are not steps of the protocol (that needs its own entry).
