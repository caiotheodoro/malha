# Wave 12, lane `fp-blind-adjudication-execution-rehearsal` — report

Decision entry: D181 (the number is the integration's to settle). Branch:
`hillclimb/w12/malha-fp-blind-adjudication-execution-rehearsal`, from
`hillclimb/w11-integrated-malha`. No human verdict or guess was created, and none from a
program is committed. Numbers are in `results/v22/fp_audit/adjudication_rehearsal/`.

The wave-11 verifier's blocking finding (the closing order of the integrated head) is
outside this lane and is not touched. "No human FP verdict" is not closed here and cannot
be closed by a program.

## What changed

| | |
|---|---|
| `scripts/fp_adjudication_rehearsal.py` | new: `revert`, `verify`, `reveal`, `receipt`, `next`, the scratch steps under `--root`, the rehearsal, the separation limits |
| `results/v22/fp_audit/adjudication_rehearsal/` | `REHEARSAL.*`, `SEPARATION_LIMITS.*`, `OWNER_REHEARSAL.sh`, `README.md` |
| `tests/test_v22_fp_adjudication_rehearsal.py` | new, offline |
| `Makefile` | `fp-adjudication-rehearsal`, `-check`, `-verify`, `-commands` |
| `docs/DECISIONS.md` | D181, appended |

Not changed: every issued file, every file of `fp_protocol.INSTRUMENT_FILES`, every file of
D163 and D172, the protocol hash, anything frozen or sealed.

## What it says

`REHEARSAL.md`: what each step of the review writes; which committed check notices each
step undone inside a closed review; that a review returned whole to an earlier state, with
its closure and anchors removed, cannot be told from that earlier state by its files, and
that a receipt or a commit per step kept outside them can; that an import can be taken back
with a record, leaving the worksheet as it was at issue and the sheet void; that the reveal
is refused until the review is closed and sealed and counts what was planted; and that the
single-rater reading runs.

Two things found about D172, neither edited there: after an import that left an item open,
its `owner-next` names an import that is refused; and its `adj-verify` does not pass a trail
that holds a reversal. `next` and `verify` of this script cover both.

`SEPARATION_LIMITS.md`: the normal interval of D172 covers less often when the share
differs by stratum than under one share everywhere; an interval from exact per-stratum
bounds holds its level on every scenario computed and leaves a wider band of shares the
audit as sampled does not place on either side of the one contrast it can move; and the
reveal cannot tell any preference from a coin below a small number of answered items, which
the page gives with the power for larger ones.

## What the owner runs

    make fp-adjudication-rehearsal-commands     # the walk on a scratch directory
    make fp-adjudication-rehearsal-verify       # offline, seconds

On a real review, after each step: `uv run python scripts/fp_adjudication_rehearsal.py
receipt`, and the hash written into the commit message of that step.

## Not done

No person judged anything. `make validate` and the whole suite were not run in the lane.
The directory is in no release layer or provenance listing, and the `-check` target is in
no gate. The limits of the entry are listed in D181.
