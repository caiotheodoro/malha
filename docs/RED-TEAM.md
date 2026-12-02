# RED-TEAM — attacks on malha's own claims

Run before any submission. Each attack names what it would break. Findings go
here unedited; broken claims are published broken.

## Attack list

1. **Oracle leak.** Search the codebase for a path where the oracle, a tool,
   or a prompt template reads `truth/defects.json` or generator internals.
   Breaks: every priced number.
2. **Citation-anchor drift.** Inject a defect, then check its anchor span
   actually resolves to the injected site after rendering — record + line
   inside the span. Off-by-one breaks G-c.
3. **FP-cost calibration.** If `rework_cost_per_fp` dominates all exposures,
   `flag_everything` still loses for arithmetic reasons — the G-e guard is
   doing the ranking, not detection. Report per-profile decomposition.
4. **Spec-subset overclaim.** A headline like "validates ECD" is false — we
   validate 26 records' declared fields. Any doc implying more is a finding.
5. **Generator unrealism.** Compare generated balancete/statement
   distributions vs SICONFI-MSC and CVM-DFP aggregates (data agent's
   calibration report). A world whose receita pattern a human auditor would
   reject is a world the agent may be shortcutting.
6. **Tinker irreproducibility.** If a trained result cannot name job ID,
   seed, renderer config and sampling params, it is not a result. Check the
   run log completeness before quoting any trained number.
7. **Leilâute drift.** `data/spec` is transcoded from python-sped, not from
   the Guia Prático PDF. `EXTRACTION.md` names the cross-check; if a v1
   record differs from the official table, D006's reversal clause fires.
8. **Contamination via texture.** CGU NF-e product descriptions are public —
   a model may have memorized vocabulary. Held-out surface-forms guard (§4.4)
   covers defect patterns; vocabulary memorization is named here as a
   residual threat, not covered.
9. **`malha_rules` floor gaming.** An agent could echo the engine's own
   output if tools expose it. `run_check` returns rule results *without*
   oracle knowledge — but verify no tool leaks `detectable_by` mappings.
10. **Currency/rounding.** Decimal vs float drift in loss aggregation. Test:
    hand-computed micro-case in `test_loss.py`.

## Findings log

| Date | Attack | Result | Disposition |
|---|---|---|---|
| — | — | none run yet — P0 | — |
| 2026-11-30 | 3 (FP-cost calibration), extended to a position-only guess | On the regenerated pools the `scan_cutoff_delivery` defect is always on one of the last two delivery slips by file name. A rule that opens no scan and flags those slips is profitable at the registered prices and, added to the strong floor, leaves the registered H5 contrast unresolved. No agent arm scored that way. Figures: `results/v22/posthoc_positional/SUMMARY.md` (generated). | Published broken: `docs/DECISIONS.md` D086, paper Table `tab:v22positional`. Not fixed: the generator is frozen; a new pool must remove the prior or register the guess as a floor. The first row of this log is left as it was: the other attacks have no entry here. |
| 2026-11-30 | 3 (FP-cost calibration), turned on the price of a miss | In the substantive classes, which include every scan class, the loss prices a miss at `P_aut x 1.75 x vl_doc`: the document value stands as the principal, where the `CONTRACTS.md` row names evaded tax and the fine applies to the tax. Repriced with the principal as a tax on the document value, the two transcription readings (H2, H4) hold, the H1 mean changes sign, and H5 is not resolved at the PIS and COFINS rate. Figures: `results/v22/posthoc_tax_base/SUMMARY.md` (generated). | Published broken: `docs/DECISIONS.md` D097, paper Table `tab:v22taxbase`. Not fixed: `src/` and the contract are frozen; a later registration must fix the principal per class before its pool is seen. |
| 2026-12-01 | 3 (FP-cost calibration), turned on the art. 12 pieces | The loss charges the art. 12 fines unreduced and once per missed defect. `CONTRACTS.md` makes the halved amount its default and `loss.py` defines the factor without applying it; the article's item I is a fine on the period's revenue; the contract's factor for a correction inside a notice deadline is not the article's. Repriced with the article's two reductions, per defect or once per world, all five registered v2.2 contrasts keep their readings, alone and in the same way as D097 with its principal on top. The attack breaks a sentence ("the art. 12 amounts are the statute") and no result. Figures: `results/v22/posthoc_art12/SUMMARY.md` (generated). | Published: `docs/DECISIONS.md` D101, paper loss-model paragraph and pricing limitation. Not fixed: `src/` and the contract are frozen; loss levels in the tables are priced at the unreduced amount per defect and were not repriced; a later registration must apply the reduction it states and charge the period. Not reviewed by a tax professional. |
| 2026-12-01 | 1 (oracle leak) and 9 (floor gaming), turned on the gate itself | The oracle gate checks one direction and, for the substantive classes, only at the site the injection log names. Asked the other way with the frozen checks unchanged: no site outside the log satisfies a sited check on either regenerated pool (the answer key is complete with respect to the oracle's own predicates). Two engine classes are injected with keyless anchors, so the gate certifies for them that the engine fired on the record type, not that it cited the injected line; the engine emits sequence-gap findings in worlds with no injected gap, which the gate does not count. The gate's full agreement on the scan classes holds on the lossless transcript under `truth/`; on the OCR text an arm is given under scan noise the same predicate recomputes fewer, and on the reworded slice almost none. Figures: `results/v22_oracle_converse/SUMMARY.md` (generated). | Published: `docs/DECISIONS.md` D119, `docs/COVERAGE.md`. The converse holds; the keyless anchors and the transcript the gate reads are stated, not fixed: `src/` is frozen, and a later registration must key every anchor and say on which text the agreement is asserted. Attacks 2, 4–8 and 10 still have no entry here. |
| 2026-12-02 | 3 (FP-cost calibration), turned on the revenue the fines are taken on | A world states its gross revenue twice: in `world.json` before injection and in `truth/company.json` after it. `CONTRACTS.md` names the second as the fine base; the registered runner priced every committed row on the first; `malha eval` prices on the second. Rebuilt with the frozen generator, the fields differ only where an injected defect touched a revenue entry. On the registered pools one injected defect has a different exposure on the two fields, and the committed rows that move are those of that one confirmatory world in the arms that miss it. They are the rows a post hoc adoption check reported as not reproduced. Figures: `results/v22_revenue_field/SUMMARY.md` (generated). | Published broken: `docs/DECISIONS.md` D124. The attack breaks a sentence (the loss is taken on the contract's `receita_bruta_periodo`) and an anchor reading (the rows do reproduce, on the runner's field); it changes no registered number. Not fixed: `src/`, the contract and the rows are frozen; a later registration must carry one field and gate it across entry points. `make revenue-field-check` recomputes the report. |
| 2026-12-01 | 3 (FP-cost calibration), turned on the revenue under the art. 12 pieces | The paper and `CONTRACTS.md` name the revenue of the fine table `receita_bruta_periodo`. The registered runner prices on another field: the sales simulated before injection, not the revenue re-derived from the defective books, which is what `malha eval` reads. On the two regenerated pools the figures differ on some worlds; one class basis (presentation) carries the difference into a miss price; the committed rows that move belong to the two floors that miss everything; all five registered contrasts keep their readings. The same mismatch accounts, by count, for the anchor rows the seed-521 adoption build did not reproduce. Legacy pool and v1 tables not checked. Figures: `results/v22/posthoc_revenue_base/SUMMARY.md`. | The attack changes a description and no result. Paper, README and D125 now say which field prices the rows; neither figure is called correct; one sentence of D110 is withdrawn in D125. |
| 2026-12-02 | 9 (floor gaming) and 3 (FP-cost calibration), turned on the H5 explanation itself | The reading "the registered H5 margin is a stamp pattern that stops matching" was put against four checks that could contradict it: the injected stamps against the frozen pattern, recall of both arms under both wordings, the tolerant floor of D065 against the agent by world split, and a swap curve over the date-defect worlds. None contradicts it. The attack breaks two softer sentences instead: the agent's semantic gain is larger in defects than in BRL (it reads the cheapest class and mostly misses the expensive ones), and the semantic slice in its favour is not resolved once every false positive of each arm is charged to it. Figures: `results/v22/posthoc_h5_depth/SUMMARY.md` (generated by `scripts/posthoc_h5_depth.py`). | Published: `docs/DECISIONS.md` D126 (lane `h5-dateformat-semantic-decomposition`), paper Tables `tab:v22h5ledger` and `tab:v22h5swap`. Not fixed: one cell, clean scans, one episode per world, every cut chosen after the result, no false positive audited by hand; a registered tolerant floor on a new slice is still not built. |
