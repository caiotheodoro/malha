# Reconciliation between two raters

Empty on purpose: no false positive of an agent arm has been judged by a person,
so there is nothing to reconcile.

When two people have each filed an independent sheet under `../verdicts/`:

```bash
uv run python scripts/fp_review.py reconcile lock  --a <first> --b <second>   # before they talk
uv run python scripts/fp_review.py reconcile open  --a <first> --b <second>
#   the two people fill <first>__<second>.worksheet.csv together
uv run python scripts/fp_review.py reconcile check --a <first> --b <second>
```

`lock` records the SHA-256 of both sheets and both attestations, and of each
rater's origin-guess file under `../blinding/` (D102); it refuses if one is
missing unless `--allow-no-guess` is given, which it records and which closes
the guess for both. `check` fails if a guess file changed after the lock. From then on
the sheets under `../verdicts/` are not edited: κ and the estimate of D064 are
computed from them as locked, and `check` fails if either hash has changed.
The worksheet lives here, not under `../verdicts/`, so the estimator never
reads it. Resolved codes are reported beside the independent ones; using them
in an estimate needs a dated `docs/DECISIONS.md` entry.

Do not place a worksheet filled by a model here (AGENTS.md rule 7).
Workflow and rules: `docs/FP_AUDIT_INSTRUMENT.md` (D082).

Closing (D116): after `reconcile check`, `uv run python scripts/fp_protocol.py
close --a <first> --b <second>` rechecks every gate and writes
`<first>__<second>.closure.json` here, with the hash of every file of the
review. It is never rewritten, and `scripts/fp_protocol.py verify` fails if a
named file changes afterwards. One rater: `close --a <id>`.
