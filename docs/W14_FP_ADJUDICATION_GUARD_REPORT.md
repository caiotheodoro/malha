# Wave 14, lane `fp-adjudication-tool-gap-repair` — report

Decision entry: D201 (the number is the integration's to settle). Branch:
`hillclimb/w14/malha-fp-adjudication-tool-gap-repair`, from
`hillclimb/w13-integrated-malha`. No human verdict or guess was created, and none from a
program is committed. Numbers are in `results/v22_fp_adjudication_guard/`.

The wave-13 verifier reports no blocking finding. This lane answers its non-blocking
finding 8 in the part that names "D196's four tool gaps unrepaired". The rest of finding 8
(no human FP verdict, the owner's choices) is not closed here and cannot be closed by a
program. Findings 1 to 7 are other lanes'.

## What changed

| | |
|---|---|
| `scripts/fp_adjudication_guard.py` | new: `close`, `apply`, `take-back`, `verify`, `reveal`, `audit`, the scratch steps under `--root`, the rehearsal |
| `results/v22_fp_adjudication_guard/` | `GUARD_REHEARSAL.json`, `.md`, `OWNER_GUARD.sh`, `README.md` |
| `tests/test_v22_fp_adjudication_guard.py` | new, offline, no skip |
| `Makefile` | `fp-close` calls the guarded `close`; new `fp-close-audit`, `fp-adjudication-guard`, `-check`, `-verify`, `-commands` |
| `docs/DECISIONS.md` | D201, appended |

Not changed: every issued file, every file of D116, D163, D172, D181 and D196, anything
under `results/v22/`, the protocol hash, anything frozen or sealed.

## The four gaps

`GUARD_REHEARSAL.md` has the table: per finding of D196, the check that answers it, the
rows that hold it, and what a direct call of an earlier tool still does. In words:

- M02, closure over an unreturned sheet: the guarded `close` refuses (G01).
- M08, late file after a withdrawal: the guarded `apply` refuses (N10); one applied through
  D172 all the same is taken back with a record before the closure, and `close` refuses
  (G02) until it is.
- M11, closure blind to the owner's policy: the guarded `close` reads it and refuses (G03).
- B02, file with every cell empty: the guarded `apply` refuses (G04) and the sheet is not
  used up.

Each has a row headed NOT PREVENTED: `scripts/fp_protocol.py close` and `adj-apply` of D172
are not edited and, called directly, still do what D196 found. `audit` reads what they
left, and says whether a command still repairs it.

## What the owner runs

    make fp-adjudication-guard-commands     # the walk on a scratch directory
    make fp-adjudication-guard-verify       # offline, seconds
    make fp-close A=<id> B=<id2> DRY=1      # on a real review: what the closure would refuse

## Not done

No person judged anything. `make validate` and the whole suite were not run in the lane;
the lane ran its own test file, the test file of D196, `ruff` on its two files, the offline
verifications of D172, D181, D196 and D201, the append-only and decision-metadata gates,
and `OWNER_GUARD.sh` once under a shell. The `-check` target is in no gate; the directory
is in no release layer or provenance listing. Records of other lanes that count tracked
files (the census of D197, verifier finding 1) are not rebuilt here.
