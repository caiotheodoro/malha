# How blind the blind sheet is (D092)

`BLINDING_AUDIT.md` and `.json` are written by `scripts/fp_blinding_audit.py`.
A program guessed the origin and the arm of each sampled false positive from
the columns a reviewer sees. It judged no claim, and the files name no cue.

No reviewer has recorded a guess. After the last verdict and the signed
attestation, a reviewer runs

```bash
uv run python scripts/fp_blinding_audit.py guess --auditor <id>
```

which writes `<id>.origin_guess.csv` here: for each judged item, whether the
reviewer believes it came from a rule pre-pass, from a model, or cannot tell.
The report then gives Bang's blinding index per true origin. A guess changes
no verdict, and the estimator never reads this directory.

Since D102 the claims are shown in the blind view (`../blind_view/`), and a
guess is recorded before `reconcile lock`, which freezes this file by hash;
after a lock that names the reviewer the command is refused. The report here
is about the sheet as issued and is kept; the same measurement on the view is
`../blind_view/BLIND_VIEW_AUDIT.md`.

A model's guess is not a reviewer's. Do not place program-produced guesses here.
