# Wave 13, lane `fp-blind-adjudication-owner-packet` — report

Decision entry: D190 (the number is the integration's to settle). Branch:
`hillclimb/w13/malha-fp-blind-adjudication-owner-packet`, from
`hillclimb/w12-integrated-malha`. No human verdict or guess was created, and none from a
program is committed. Numbers are in `results/v22/fp_audit/adjudication_absence/`.

The wave-12 verifier reports no blocking finding. Its numbered non-blocking findings (flaky
zip test, the D184 caveat, the wave-12 closing record, and the rest) are outside this lane
and are not touched. "No human FP verdict" (finding 7) is not closed here and cannot be
closed by a program.

## What changed

| | |
|---|---|
| `scripts/fp_adjudication_absence.py` | new: `withdraw`, `apply`, `verify`, `reveal`, `chain-add`, `chain-check`, the scratch steps under `--root`, the rehearsal, the consequences |
| `results/v22/fp_audit/adjudication_absence/` | `OWNER_PACKET.md`, `ABSENCE_REHEARSAL.*`, `ABSENCE_CONSEQUENCES.*`, `OWNER_ABSENCE.sh`, `README.md` |
| `tests/test_v22_fp_adjudication_absence.py` | new, offline |
| `Makefile` | `fp-adjudication-absence`, `-check`, `-verify`, `-commands` |
| `docs/DECISIONS.md` | D190, appended |

Not changed: every issued file, every file of D116, D163, D172 and D181, the protocol hash,
anything frozen or sealed.

## What it says

`OWNER_PACKET.md` is the page to read: seven situations, what the files show in each, the
commands, and the rehearsal rows behind them. `ABSENCE_REHEARSAL.md` records four gaps of
the existing tools as findings and two things the ledger does not see; none is repaired in
the files of the earlier entries. `ABSENCE_CONSEQUENCES.md` says what items left unresolved
cost the one contrast the audit can move, and the reveal.

## What the owner runs

    make fp-adjudication-absence-commands     # the walk on a scratch directory
    make fp-adjudication-absence-verify       # offline, seconds

## Not done

No person judged anything. `make validate` and the whole suite were not run in the lane;
the lane ran its own test file, `ruff` on its two files, and the offline verifications of
D172, D181 and D190, the append-only, decision-metadata, hygiene and key-shape gates, and
`OWNER_ABSENCE.sh` once under a shell. `scripts/frozen_base.py gate` finds every frozen
path identical to the wave-12 integrated head and fails as STALE because
`results/provenance/frozen_bases.json` ends at wave 11; advancing it is the integration's.
The `-check` target is in no gate; the directory is in no release layer or provenance
listing. `docs/DECISIONS.md` carries stray merge-marker lines from earlier
waves (`||||||| bdb6ac6ef` and one other); the file is append-only and they are left.
