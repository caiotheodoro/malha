# Wave 9, lane `fp-blind-packet-completion` — report

Decision entry: D144. Branch: `hillclimb/w9/malha-fp-blind-packet-completion`, from
`hillclimb/w8-integrated-malha`. No human verdict or guess was created, and none from a
program is committed. Numbers are in `results/v22/fp_audit/packet_completion/` and
`results/v22/fp_audit/machine_dry_run/PACKET_RECEIPT.json`.

The wave-8 verifier reported no blocking finding. Its open item "no human FP verdict" is
not closed here and cannot be closed by a program.

## What changed

| | |
|---|---|
| `results/v22/fp_audit/machine_dry_run/PACKET_RECEIPT.json`, `.md` | new: the D137 receipt, written by one run of `make fp-packet-receipt` with real scan images |
| `scripts/fp_machine_dry_run.py` | `readme_md` only: the page says whether the receipt is absent or present |
| `tests/test_v22_fp_machine_dry_run.py` | the test of the receipt's absence now tests its presence; one new test of the absent wording |
| `scripts/fp_packet_completion.py` | new: answer-sheet schema, order, redaction consistency, image and text content, one archive per packet |
| `results/v22/fp_audit/packet_completion/` | `ANSWER_SHEET_SCHEMA.json`, `OFFLINE_CHECKS.*` (recomputed by `--check`), `LIVE_PACKET_CHECKS.*` (record of one run), `README.md` |
| `tests/test_v22_fp_packet_completion.py` | new, offline |
| `Makefile` | four `fp-packet-completion*` targets; `fp-packet-receipt` takes `OUT=` |
| `docs/DECISIONS.md` | D144, appended |

Not changed: every issued file, every file of `fp_protocol.INSTRUMENT_FILES`, the D116
protocol files, anything frozen or sealed.

## What it shows, and what it does not

- Shown: both rater packets can be built from regenerated worlds with real scan images,
  equal the digest the protocol manifest expects, hold no metadata chunk, arm name, key
  value or local path that the checks look for, and survive a round trip through one
  archive file; each check reports the damage made on purpose and accepts the undamaged
  packet.
- Shown: the answer sheet's form as a schema agrees with the intake check on a blank
  sheet, a placeholder sheet and every listed defect.
- Reported, not gated: the association of item position with each column. One column of
  the key has a p below the usual threshold in `OFFLINE_CHECKS.md`; the page says how many
  columns were tested. The order is issued and is not redrawn.
- Not shown: anything about a claim or an arm, the instrument in a person's hands, that a
  reviewer cannot tell origins apart, or that another machine produces the same images.

## Checks run in the lane

Focused only, one process: `fp_packet_completion.py --check` and `verify`,
`fp_machine_dry_run.py verify`, the two test files above, `ruff check` on the four changed
Python files, the append-only gate. Not run: the full suite, `make validate`, the
provenance gate, any release or closing step.

## For the integrator

- Another wave-9 lane may also have taken D144. On renumbering, set `DECISION` in
  `scripts/fp_packet_completion.py`, run `make fp-packet-completion`, and either repeat
  the live run or expect `verify` to refuse the live record's `decision`. The live run
  needs the two packets: `make fp-packet-receipt POOL=<scratch> OUT=<new dir>` with the
  pinned Tesseract, then `make fp-packet-completion-live PACKETS=<that dir>`.
- `results/v22/fp_audit/machine_dry_run/README.md` changed and the release layers list
  that directory: refresh them in the closing order.
- The decision-range macro and tag statement are not rebuilt
  (`scripts/provenance_consistency.py build`); the provenance gate is expected to say so.
- A lane that edits an instrument file moves the protocol hash; both live records then
  fail `verify` until repeated.
- The new test file is offline and adds no skip. `scripts/fp_packet_completion.py` is not
  a step of `scripts/rebuild_v22.sh`.

## Left open

- No reviewer has a packet. No verdict, no guess, no closure.
- The schema and the archive are not steps of the protocol (that needs its own entry).
- Whether the reported order association matters is the owner's reading.
