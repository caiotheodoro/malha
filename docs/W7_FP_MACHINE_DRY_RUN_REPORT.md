# Wave 7, lane `fp-blind-review-dryrun` — report (partial, not a checkpoint)

Branch: `hillclimb/w7/malha-fp-blind-review-dryrun`, from
`hillclimb/w6-integrated-malha`. No human verdict or guess was created, and none
from a program is committed. The lane was stopped before it finished; this page
says what is and is not in the tree.

## What is in the tree

| | |
|---|---|
| `scripts/fp_machine_dry_run.py` | new: six patterns of placeholder codes through every review step, a hash-chained trail with a verifier and alterations, a list of the files the steps open, and a `packets --pool` command that builds and damages both rater packets |
| `results/v22/fp_audit/machine_dry_run/` | the output of the one complete run of that script: `MACHINE_DRY_RUN.json`, `.md`, `AUDIT_TRAIL.jsonl`, `README.md` |

No instrument file is edited (`fp_protocol.INSTRUMENT_FILES`), so the D116
protocol hash is unchanged. No frozen file is touched.

## The committed record says FAIL, and why

`MACHINE_DRY_RUN.json` has `ok: false`. It is committed as produced. After the
run the script received lint-only edits (parentheses around joined strings,
`max`/`min` for `sorted()[..]` in the packet code, which the run did not
reach). Rendering the page again from the committed JSON gives the same
sections in another order (the JSON is key-sorted, the run was not), so the
offline `verify` would also fail on that until the page sorts its patterns.
Read the record for the counts.

- Every check of every pattern holds, and the repository was left as it was.
- **Trail alteration T06 is not caught.** This is a defect in the alteration,
  not shown to be one in the verifier: the helper that recomputes the hashes
  resets the first entry to the right starting hash, so the altered trail is
  the original. Not fixed and not rerun.
- **The coordinator phase opened `sheets/key.csv` and `fp_population.jsonl`.**
  The rater phase opened neither. The likely cause is the closure, which hashes
  every issued file against the pin (D116 says the key is hashed as bytes and
  not parsed). This was not confirmed: the trace does not yet split the closure
  from the earlier coordinator steps or record the open mode. Until it does,
  the record's failure stands as written.

One observation in the record is not a pass or a fail: a review with an
unresolved disagreement can be closed, and the closure records how many were
left. Whether that is wanted is the owner's call.

## Not done

- No `docs/DECISIONS.md` entry. The script names D121; that entry does not
  exist, and five sibling lanes also use D121. The integrator must number and
  write it (or drop this lane) before merging.
- `packets --pool` was never run: there is no `PACKET_RECEIPT.json`, so
  `fp_machine_dry_run.py verify` fails. The worlds of the first rater's packet
  were regenerated in a scratch directory with the pinned Tesseract and each
  equalled the committed manifest (the generator stops otherwise); no packet
  was built from them. The D116 "no role packet with real scan images" item is
  still open.
- No test file, no Makefile target (the generated README names three targets
  that do not exist yet), no second run to show the record is reproducible.
- The record lists opened file paths, which include evidence-sheet file names;
  it should hold counts per directory instead.
- The one full run took many minutes of wall time on the shared machine; it
  needs to be cut before it is a routine check.

## For the integrator

Nothing existing is modified, so merging adds files only. No existing test
reads the new directory. Do not cite the record as a passing dry run.
