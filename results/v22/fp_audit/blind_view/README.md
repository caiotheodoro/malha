# The blind view (D099)

Written by `scripts/fp_blind_view.py` and `scripts/fp_blind_view_audit.py`,
except this page.

When the pipeline hands a finding over it writes a wrapper in front of the
finding's text. The wrapper says where the finding came from and states no
fact about the world. The view is the issued claim without it: one function,
applied to every row, reading the claim text and nothing else.

| file | what it is |
|---|---|
| `sheet_primary.csv`, `sheet_reliability.csv`, `sheet_rehearsal.csv` | the issued sheets in the view: the nine issued columns, no verdict columns, so none of them can be filed |
| `BLIND_VIEW_MANIFEST.json` | hashes of each source and each output; that no wrapper word is left in a sheet, an evidence sheet as shown, or a checklist |
| `BLIND_VIEW_AUDIT.{json,md}` | what the view removes and what a program can still guess from it, with the guesser D092 fixed |

A reviewer reads claims through `scripts/fp_review.py` or the blind packet
(`scripts/fp_blind_view.py packet --pool <scratch> --out <dir>`). Verdicts are
filed on the issued sheet, which the tool writes; the issued sheets, the
evidence and the D092 report are unchanged.

Read `BLIND_VIEW_AUDIT.md` before relying on the view. It removes a label. It
does not make the origins look alike, and the report says how little the
program's guess moves.

No verdict, guess or reviewer file belongs here.
