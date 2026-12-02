# Wave 8, lane `fp-blind-review-completion` — report

Decision entry: D137. Branch: `hillclimb/w8/malha-fp-blind-review-completion`, from
`hillclimb/w7-integrated-malha`. No human verdict or guess was created, and none from a
program is committed. Numbers are in `results/v22/fp_audit/machine_dry_run/`.

The wave-7 verifier's one blocking finding (the head is not closed under D107) is not this
lane's; nothing here touches `results/ci/` or a release layer.

## What changed

| | |
|---|---|
| `scripts/fp_machine_dry_run.py` | taken from the rejected wave-7 branch (`078fc37e`) and completed; see D137 |
| `results/v22/fp_audit/machine_dry_run/` | `MACHINE_DRY_RUN.json`, `.md`, `AUDIT_TRAIL.jsonl`, `README.md`, written by one run that passes |
| `tests/test_v22_fp_machine_dry_run.py` | new; one full run compared byte for byte, the rest offline |
| `Makefile` | `fp-machine-dry-run`, `fp-machine-dry-run-check`, `fp-machine-dry-run-verify`, `fp-packet-receipt` |
| `docs/DECISIONS.md` | D137 |

Not taken from the wave-7 branch: its record, page, trail and report. Not changed: every
issued file, every file of `fp_protocol.INSTRUMENT_FILES`, the D116 protocol files.

## The two wave-7 failures

- **T06.** A defect of the alteration helper, as the wave-7 report guessed and did not
  show. Fixed; every alteration must now change the trail or the run fails.
- **Key and population opened by the coordinator.** Confirmed by the trace: the closure
  only, from `fp_protocol.issued_now` only, which hashes the bytes. Counted apart from any
  other open; a rater's step may not do even that.

## What it shows, and what it does not

- Shown: the branches the D116 dry run never took (no disagreement, every item disagrees,
  one code, one rater) run end to end; each check has a control that fails when it should.
- Not shown: anything about a claim, an arm, or the instrument in a person's hands.
- Not done: a packet with real scan images. `PACKET_RECEIPT.json` is absent and the page
  says so. The pinned Tesseract is not on the shared machine.

## For the integrator

- Another wave-8 lane may also have taken D137. On merge, renumber one, set `DECISION` in
  `scripts/fp_machine_dry_run.py`, run `make fp-machine-dry-run`, and rebuild the
  decision-range macro and tag statement (`scripts/provenance_consistency.py build`).
- A lane that edits an instrument file moves the protocol hash: rerun `make fp-protocol`,
  then `make fp-machine-dry-run`. `make fp-machine-dry-run-verify` fails until then.
- The test file adds one run of the dry run to the suite (one pass of the estimator's
  bootstrap). It adds no skip.
- `scripts/fp_machine_dry_run.py` is not a step of `scripts/rebuild_v22.sh`.

## Left open

- No reviewer has used the instrument. No verdict, no guess, no closure.
- No role packet with real scan images (D116, D137).
- Whether a closure should refuse an unresolved disagreement is the owner's call.
