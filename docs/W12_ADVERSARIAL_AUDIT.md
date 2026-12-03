# Wave-12 integrated head: adversarial audit (wave-13 lane `adversarial-w12-release-scientific-audit`)

POST HOC. Decision entry: `docs/DECISIONS.md` D199 (the lane's number; an integration
may renumber). Audited head: the commit `AUDITED_HEAD` of
`scripts/w12_adversarial_audit.py`, the head the wave-12 verifier reported on with the
verdict ready. Every count and reading is in `results/audit/w12_adversarial/AUDIT.md`
(generated; `make w12-adversarial-audit`, `make w12-adversarial-audit-check`). This
note types none.

## What was read

- The verifier's report, then the head itself: `docs/DECISIONS.md` D177 to D189,
  `results/ci/evidence_atomicity.py`, `docs/W12_INTEGRATION_REPORT.md`,
  `results/v22_h5_interaction/` and `results/v22/h5_decomposition.json`, `README.md`,
  `llms.txt`, `paper/blog.md`, the H5 passages of `paper/malha.tex`,
  `scripts/claim_readability_audit.py`.

## Findings, and what was done

| # | finding | done |
|---|---|---|
| 1 | The decision log holds conflict marker lines left by two integrations (section 1 of the record). No entry text is inside a conflict section. | Left in place (append-only). Listed from git. `check` refuses one more in the log and any in the files it names. |
| 2 | The README's first screen said the agent "is not cheaper" on the semantically reworded classes. The committed split reads those classes for the agent; the slice without the date-format class is the one that is not for the agent. | Sentence corrected to carry the condition and "post hoc"; held to two fields of the split (section 2). |
| 3 | D183's cross (the margin does not rest on the parser alone, under an assumed reference level) was in no first-read file, while the README heading and `llms.txt` say "not wording". | One paragraph in the README, no figure, each clause held to a field; one clause in `llms.txt` (section 3). Heading, blog and paper left as written. |

## Attacked, not landed

- **The reference level of D183 at the lower end of its counts** (section 4 of the
  record): the two statuses that rest on it do not move. An approximation on the
  sweep's grid, not a resampling; the margin's reading changes at a grid value not far
  below the share, which the record shows.
- **The atomicity gate of D178**, by reading `read()` rule by rule against commits it
  might let through, and by running `evidence_atomicity.py gate` at the audited head
  (prints ok). No loophole found. Not tried in a scratch repository beyond what
  `tests/test_evidence_atomicity.py` already holds.
- **Typed figures** in D177 to D189 and in the wave-12 report: searched, none found.
- **The arithmetic of D183's summary**: the four cells, the components and the split of
  the remainder add up as the summary says, read from the rendered table.

## Left open, for the integration or the owner

- The blog's "It is not a result about wording" and the paper's "not a meaning" take no
  qualification here: the paper needs its PDFs and the arXiv manifest rebuilt.
- The README's v2.2 heading "the margin is a date format, not wording" and its "does not
  show an agent reading meaning the rules miss" stand beside the committed reading of
  the semantic classes for the agent; the new paragraph qualifies them, it does not
  replace them.
- The two targets are in no tier and not in `make validate`.
- The verifier's non-blocking findings 1 to 7 belong to other lanes and were not touched.

## Run in the lane

`tests/test_w12_adversarial_audit.py`, `tests/test_w10_adversarial_audit.py`,
`tests/test_h5_date_floor_disclosure.py`, `tests/test_claim_readability_audit.py`;
`scripts/claim_readability_audit.py` (record rewritten: the hashes of the two prose
files); `scripts/append_only_gate.py gate`; `ruff` on the new script and test. Not run:
the whole suite, `make validate`, any tier, the D107 order, any PDF build.
