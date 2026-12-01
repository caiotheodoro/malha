# Gen 3.0 design, second part: target coverage per class, ledger aggregates, the no-op guard

Status: **design, post hoc, not adopted** (`docs/DECISIONS.md` D088). Nothing
under `src/` changed. This continues `docs/V3_SEED521_DESIGN.md` (D084) and
prototypes the three things that note named without building. The prototype is
`scripts/v3_coverage_design.py`; every reading below is a field of
`results/v3_design/coverage_sweep.json` (rebuilt by `make coverage-design`,
compared by `make coverage-design-check`). Fields are cited by name; values
are in the artifact.

No new seed is spent: the worlds are scratch worlds on 8001–8060, the range
D084 already marked as spent (`inputs.new_seeds_spent`).

## 1. Target-coverage sweep

**Question.** D084 found one class (`j100_vs_i155_break`) whose injector can
pick a target the frozen oracle does not read, and asked a later registration
to state, for every class, that every target an injector may pick is read by a
named rule. Is the J100 case the only one?

**Method** (`target_coverage_sweep.method`). For each implemented class, on a
defect-free scratch world, the frozen injector is run alone through D084's
orchestrator with a stream whose *first* `choice` or `shuffle` is forced to a
given candidate; every later draw is the stream's own. All candidates are
tried when there are few, an evenly spaced subset otherwise
(`forced_targets_cap_per_world`). An injector that draws no target gets several
streams per world instead. Each run is put through the gate the committed
results use (`oracle.agreement` over `oracle.recompute`), with the book files
as `emit` writes them and, for the four scan classes, the perfect OCR text of
a world emitted `clean`.

**Readings** (`target_coverage_sweep`):

| Question | Field |
|---|---|
| Which classes have a target the frozen gate does not recover? | `classes_with_a_target_the_frozen_gate_misses`, per class `by_class.<class>.missed_by_frozen_gate`, `missed_examples` |
| Are those closed by D084's `INV-J100-AGG`? | `classes_still_missed_with_inv_j100_agg` |
| Did any injection change nothing the gate reads? | `classes_with_an_injection_that_changed_nothing` |
| Did an injector refuse a forced target? | `classes_whose_injector_refused_a_target` |
| With one class injected alone, does the engine cite another class? | `classes_whose_injection_makes_the_engine_cite_another_class`, per class `classes_cited_without_being_injected` |
| How much was tried? | `runs`, per class `runs`, `candidates_per_world`, `distinct_defects_by_anchor_and_params` |

What the artifact says, in words: on the targets tried, the J100 class is the
only one with a miss, its misses are the aggregate rows, and frozen plus
`INV-J100-AGG` recovers all of them. That is a statement about a sample.

**Cross-class citations.** Three classes, injected alone, make the frozen
engine emit a finding mapped to a class that was not injected. The largest is
`unrecorded_nfe`: deleting the lançamento leaves a numbering hole that
`MALHA-SEQ-GAP` reports. D068 (C5) and D078 already knew this one. The other
two (`nfe_value_mismatch` and `unbalanced_entry`, each citing the other in a
minority of runs) were not recorded before. The gate is not affected: it asks
only whether the injected defect is recovered. An engine arm is: its extra
finding is a claim about a class the world does not contain. How the frozen
scorer prices such a finding was not examined here, and no arm was run.

**Limits.**

- *A sample of targets, on few worlds.* Counts are in `by_class.*`. For the
  scan classes the candidate lists are short and the worlds few
  (`method.scan_seeds`), so "no miss" there is weak.
- *Only the first target draw is forced.* Later draws (a line within the
  entry, a magnitude, a wording) take one stream value per run. A blind spot
  that depends on a second draw is sampled, not enumerated.
  `transitoria_parking` shuffles and then keeps the first entry that
  satisfies a condition, so many forced indexes give the same defect
  (`by_class.transitoria_parking.distinct_defects_by_anchor_and_params`
  against `runs`).
- *One defect per world, `overt` profile, `clean` scans.* Interactions between
  defects, the `subtle` profile and scan noise are not covered.
- *For eight classes the gate is not an engine rule.* `method.gate_path_by_class`
  says which classes the gate recovers through `oracle_check` or
  `oracle_check_scan`, which read the injected defect's own parameters. A pass
  there says the defect is present in the artifacts where its label says, not
  that some rule would find it unprompted
  (`by_class.*.runs_with_no_engine_finding_of_the_injected_class`).

## 2. Proposed ledger aggregates

**Fault** (D084 §2, first limit). `forge.ledger.j100_rows` adds the
nature-signed balances below an aggregate, so a contra account (`1.02.02`,
credit nature under a debit aggregate) is added where it should be subtracted.

**Proposal** (`ledger_debit_positive_aggregates.proposal`,
`j100_rows_debit_positive` in the script). An aggregate adds the
debit-positive balances of the analytic accounts below it and states the sum
in its own nature. Analytic rows are as frozen.

**Readings.**

- With the proposed function swapped in memory, the books and defect lists of
  the 2.2 worlds rebuilt here are byte-identical to the frozen ones
  (`books_under_proposed_ledger_vs_frozen.*`, `no_world_changes`): the three
  measured seed ranges defect-free, and the scratch range defect-free and with
  the class draw. This is D084's "changes no 2.2 world's bytes" measured
  rather than argued. It covers `clean` book files, not scans.
- D084's counterfactual entry, under each ledger
  (`contra_account_counterfactual.frozen_ledger`, `.proposed_ledger`):
  `INV-J100-AGG` fires under the frozen ledger and is silent under the
  proposed one; the frozen engine is silent under both.

**Limits.** `j150_rows` has the same shape and was not prototyped: the chart
has no contra account under a result aggregate to test it with. The proposal
keeps the frozen function's leaf selection by code prefix; `INV-J100-AGG`
follows `COD_CTA_SUP`. The two agree on this chart; nothing here checks a
chart where they would not.

## 3. Proposed no-op guard for the J100 break

**Fault** (D084 §2, third limit). `_post_j100_break` scales a row by 0.91 and
rounds; a row of a few centavos would not move, and the defect would exist in
`defects.json` and nowhere else.

**Proposal** (`GuardedChoice`). The candidate list excludes rows the scaling
would not move. It is expressed on the stream, so the frozen injector runs
unchanged; in `src/` it would be one more condition in the list comprehension.

**Readings** (`j100_noop_guard`). How many candidate rows on the scratch range
the break would not move (`candidate_rows_the_break_would_not_move`,
`worlds_with_such_a_row`); with the guard, every remaining candidate broken in
turn (`guarded_every_candidate_broken_in_turn`); and whether, on worlds where
the guard excludes nothing, the same stream gives the same pick
(`same_stream_same_pick.worlds_without_such_a_row`).

The scratch range holds no such row, which agrees with D084's
`breaks_that_change_nothing`. So the guard is exercised here only by a test
that plants one (`test_guard_removes_a_row_the_break_would_not_move`); its
effect on a generated world is unmeasured because no generated world needed
it. The same reading for all classes is
`target_coverage_sweep.classes_with_an_injection_that_changed_nothing`.

## 4. Tests

`tests/test_v3_coverage_design.py`.

| Test | Pins |
|---|---|
| `test_frozen_modules_are_left_as_found` | the in-memory swaps are undone, also on an exception |
| `test_forcing_stream_forces_only_the_first_target_draw` | the forcing stream is `random.Random` except for the first target draw |
| `test_sweep_gate_inputs_for_book_classes_are_what_emit_writes` | the book-only path reads what `emit` writes |
| `test_j100_sweep_of_one_world_misses_exactly_the_synthetic_rows` | the sweep rediscovers D084's fault, row by row |
| `test_an_injector_without_a_target_draw_gets_replica_streams` | the fallback for injectors with no target draw |
| `test_sweep_spends_no_new_seed` | scratch range only |
| `test_proposed_ledger_changes_no_22_world`, `test_proposed_ledger_subtracts_a_contra_account` | identity on 2.2 worlds; the contra account subtracts |
| `test_contra_counterfactual_is_silent_only_under_the_proposed_ledger` | §2, and equality with D084's reading for the frozen ledger |
| `test_guard_removes_a_row_the_break_would_not_move`, `test_guard_is_the_frozen_draw_when_no_row_is_excluded` | §3 |
| `test_artifact_*` | the artifact is internally consistent and carries the readings cited here |

## 5. What this adds to the migration and to a `prereg-v4`

Additions to §5 and §6 of `docs/V3_SEED521_DESIGN.md`. Nothing here authorises
an edit under `src/`.

- **Migration step 2 has a candidate body** (§2) and evidence that it rotates
  no 2.2 book file by itself. The version bump is still required: the
  per-class streams change every world.
- **Migration step 3 has a candidate guard** (§3), unexercised by generated
  worlds.
- **The coverage statement D084 asked for has an instrument.** A registration
  can require the sweep, run inside `src/` against the registered oracle on
  seeds disjoint from the registered pool, to report no miss for every class
  before any pool world is generated, and say what the sweep does not
  enumerate (§1 limits). It should not word that as "every target is read":
  the sweep forces one draw and samples the rest.
- **Cross-class citations should be decided before the race, not after.** A
  registration that scores an engine arm has to say whether a `MALHA-SEQ-GAP`
  finding on the hole an `unrecorded_nfe` leaves is a false positive, a
  duplicate or a hit. D078's harness closes those holes for the overlay
  worlds; the generator does not.
- **The gate's two paths should be named in the guard.** For the classes
  recovered through `oracle_check*` the gate confirms presence, not
  detectability; a guard that says "recovered" for both hides the difference.

## 6. Not done

- No file under `src/` was edited; nothing here is in force.
- No arm, floor or agent was run; no episode was scored.
- `mild_scan`, `noisy_scan` and the `subtle` profile were not swept.
- Multi-defect worlds were not swept; D084's state-coupling readings stand.
- `j150_rows` and a J150 rule are still only named.
- The scorer's treatment of cross-class findings was not examined.
