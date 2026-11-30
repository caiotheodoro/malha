# Gen 3.0 design: the aggregate-row oracle check and per-injector streams

Status: **design, post hoc, not adopted** (`docs/DECISIONS.md` D078). Nothing
under `src/` changed. The oracle that gates every committed result is still
the frozen one, guard §6.1 still fails on seeds 601–660, and those results
stay exploratory (D054, D056). The prototype is `scripts/v3_seed521_design.py`;
every reading below is a field of `results/v3_design/seed521_design.json`
(rebuilt by `make seed521-design`, compared by `make seed521-design-check`).
Fields are cited by name; values are in the artifact.

Naming. "Gen 3.0" is a generator version that does not exist yet. The next
registration, if it is opened, is `prereg-v4` (D056); `PRE-REGISTRATION-V3.md`
is the registration of the 2.2 pools and is not touched.

## 1. What the diagnoses left open

- D054: on seeds 635 and 647 the `j100_vs_i155_break` defect sits on an
  aggregate J100 row; `INV-J100-I155` compares a J100 row only when its code
  is an analytic I050 account, so the defect is counted as not recovered.
- D069: the same thing happens on legacy seed 521 once the pool is rebuilt
  with gen 2.2, and it happens *there* because one injector started to take
  one more draw from the stream all injectors share.
- D056 requires the aggregate-row check to be fixed in a dated entry, with the
  gate at 100% on a smoke range, before any world of a new registration is
  generated. D069 adds: one stream per injector.

Two separate faults, then. The oracle reads fewer rows than the injector can
break (a coverage fault). The injectors are coupled through one stream (a
reproducibility fault). Either alone would have been harmless on seed 521.

## 2. Proposal A: `INV-J100-AGG`

**Rule.** For every J100 row whose `COD_AGL` is a synthetic I050 account
(`IND_CTA = S`): the row's value, debit-positive, equals the sum of the
December I155 closings, debit-positive, of the analytic accounts whose
`COD_CTA_SUP` chain reaches that account. A mismatch is one finding
`{rule_id: INV-J100-AGG, record: J100, key: COD_AGL}` mapped to
`j100_vs_i155_break`. It reads `ecd.txt` only (I050, I150/I155, J100).

**Why I155 and not the J100 rows below.** Comparing an aggregate with the sum
of its J100 children would fire on every ancestor of a broken analytic row.
An engine arm would then report one defect two or three times, and under the
scorer only the anchor-matching finding is not a false positive. With I155 as
the reference a broken row is cited once, whichever level it is on
(`aggregate_invariant.gates.*.j100_defects_cited_by_exactly_one_rule`,
`...j100_findings_in_pool`, `every_candidate_row_broken_in_turn.*.with_exactly_one_j100_finding`).

**What was measured** (`aggregate_invariant`):

| Question | Field |
|---|---|
| Does the frozen gate, rerun here, equal the committed one world by world? | `gates.confirmatory_601_660.frozen_gate_equals_committed_clean_gate_per_world`, same for `subtle_701_730` |
| Which worlds does the frozen oracle fail, and does frozen + proposed recover them? | `gates.<pool>.frozen_oracle.failing_seeds`, `gates.<pool>.proposed_oracle.failing_seeds` |
| Is the gap the proposed rule reports the injected amount? | `gates.<pool>.j100_defects_on_synthetic_rows[].aggregate_gap_equals_vl_doc` |
| Does it fire on a row nobody broke? | `gates.<pool>.j100_findings_not_on_an_injected_row`, `silence.defect_free_worlds`, `silence.each_other_class_alone` |
| Break every candidate row of a world in turn (the frozen injector, fed an index instead of a draw): who cites it? | `every_candidate_row_broken_in_turn.analytic_rows`, `.synthetic_rows` |
| How often does the injector's uniform draw land on a synthetic row? | `every_candidate_row_broken_in_turn.share_of_candidate_rows_that_are_synthetic` |
| Is any J100 row read by neither rule? | `gates.<pool>.worlds_with_unread_j100_rows`, `silence.defect_free_worlds.j100_rows_read` |

Pools: the three measured seed ranges rebuilt `clean` with the frozen
generator (501–530 with the class draw, 601–660 and 701–730 with their
committed designs), and a scratch range, 8001–8060, with the frozen streams
and with the proposed ones. The 501–530 worlds are gen 2.2 worlds, not the
legacy pool (D069).

**What it does not settle.**

- *The generator's own aggregates are only right by omission.*
  `forge.ledger.j100_rows` adds the nature-signed balances of the accounts
  below an aggregate. A contra account (`1.02.02`, credit nature under a debit
  aggregate) is therefore added where it should be subtracted. The 2.2 economy
  never posts to `1.02.*`, so no world shows it. One legitimate depreciation
  entry does: the frozen engine stays silent and the proposed rule fires on
  the two aggregates above the contra account
  (`contra_account_counterfactual`). Adopting the rule without fixing
  `j100_rows` would be safe only as long as the economy stays as poor as it
  is; D068's overlay is the place where that stops being true.
- *It is tied to this chart.* J100 codes here are I050 account codes. A real
  ECD links accounts to aggregation codes through I052, which is not among
  the records the generator renders (`docs/COVERAGE.md`, record coverage). The rule is a check of this
  environment's balanço, not of an arbitrary filing.
- *A break that changes nothing.* `_post_j100_break` multiplies by 0.91 and
  rounds; on a row of a few centavos the value would not move and the defect
  would be unrecoverable by any rule. Count on the scratch range:
  `every_candidate_row_broken_in_turn.breaks_that_change_nothing`.
- *J150.* The module docstring of `engine/invariants.py` names
  `INV-J150-RESULT`; the module has no code for it. No injector targets J150,
  so no gate depends on it. It is listed here so it is not rediscovered as a
  third instance of this fault.
- *The `malha_rules` floor changes.* The engine arms read the same findings.
  With the rule in the engine, a floor run on a world like 635 recovers a
  defect it is currently priced as missing. No arm was rerun here.

## 3. Proposal B: one stream per injector

**Scheme** (`per_class_streams.scheme`). The class draw uses
`Random(f"{seed}:inject:classes")`; the k-th injection of a class uses
`Random(f"{seed}:inject:{class}:{k}")`. String seeds, as the 2.2 scan plan and
texture streams already are. The prototype's orchestrator is the frozen
`inject` with the stream made a parameter; fed the single shared stream it
returns the frozen function's defects and books on every seed tried
(`orchestrator_fed_the_shared_stream_equals_frozen_inject`).

**What it guarantees: draw isolation.** If an injector is edited so that it
takes more or fewer draws *without changing what it does to the world*, no
other class's defect moves. Counterfactual: each injector in turn takes one
more draw after its work
(`one_injector_takes_one_more_draw_after_its_work`: `per_class_streams.moved`
against `shared_stream.moved`).

**What it does not guarantee: state isolation.** Injectors also talk through
the world. An earlier injector that picks a different document changes the
candidate list and the "already touched" sets of a later one, and the later
one's same draw then indexes a different list. Two counterfactuals measure
what is left: the extra draw taken *before* the injector's work, which changes
its own pick (`one_injector_takes_one_more_draw_before_its_work`), and one
class removed from the list (`one_class_removed_from_the_list`). Both are
reported for both schemes, whatever they read.

A property of the shared stream seen while building this: one extra draw does
not always shift what follows. Python's bounded draws reject and retry, so the
stream often falls back into step. That is why the 2.2 change moved defects on
some legacy seeds and not on others (D069), and why `shared_stream.moved` is a
count and not "all".

**Seed 521** (`per_class_streams.focus_seed_521`): the row the J100 break
lands on under each scheme, before and after a one-draw edit of
`scan_cutoff_delivery`. Under the shared stream the single edit used here is
one sample of the effect; D069's artifact holds the historical one.

**Not proposed.** Splitting a class's stream further (target, magnitude,
wording). It would isolate edits *inside* an injector, which is not the fault
observed, and it multiplies the names a registration has to fix.

## 4. Counterfactual tests

`tests/test_v3_seed521_design.py`. Each recomputes on a few worlds and, where
there is one, compares with the artifact.

| Test | Pins |
|---|---|
| `test_frozen_modules_are_left_as_found` | the in-memory swaps are undone |
| `test_orchestrator_fed_the_shared_stream_is_the_frozen_inject` | the orchestrator differs from `inject` only in the stream |
| `test_book_texts_are_what_emit_writes` | the book-only measurements read the files `emit` writes |
| `test_seed_521_...`, `test_the_two_confirmatory_misses_of_d054` | frozen misses, proposed recovers, one finding, gap = injected amount |
| `test_every_candidate_row_of_one_world` | frozen cites a broken row iff analytic; the pair cites every row once |
| `test_silent_on_a_defect_free_world_and_on_other_classes`, `test_leaf_break_is_not_reported_twice` | no finding without a broken aggregate |
| `test_contra_account_counterfactual_...` | the ledger problem of §2 stays visible |
| `test_a_trailing_draw_in_one_injector_moves_no_other_class` | draw isolation |
| `test_artifact_gates`, `test_artifact_rows_and_silence`, `test_artifact_streams` | the artifact carries the readings this note cites |
| `test_design_seed_range_is_disjoint_from_every_measured_pool` | 8001–8060 overlaps no measured pool |

## 5. Migration, if adopted

Adoption is an edit under `src/` and therefore needs its own dated entry and a
generator version bump. This note does not authorise it.

1. `engine/invariants.py`: add `INV-J100-AGG` (§2). `oracle/oracle.py`: map it
   in `FINDING_TO_CLASS`. `docs/COVERAGE.md`: list it.
2. `forge/ledger.py`: aggregate rows from debit-positive balances, so a contra
   account subtracts (§2, first limit). Same for `j150_rows`.
3. `forge/defects.py::inject` and `forge/generator.py::build_world`: streams of
   §3. `_post_j100_break`: refuse a row whose value would not change.
4. `GEN_VERSION = "3.0"`. Every seed yields a different world: per-class
   streams change every injected defect, and step 2 changes no 2.2 world's
   bytes only because none has a contra balance.
5. Consequences of the bump.
   - The committed pools (501–530 at their tags; 601–660, 701–730 at gen 2.2)
     are reproducible from their own source only. `verify_pool_repro.py` and
     the committed world hashes are gen 2.2 statements and must be pinned to
     it, as D069 did for the legacy pool.
   - `tests/test_determinism.py` and the pool tests need new expected values;
     that is a rotation (CONTRACTS, splits), not a repair.
   - No 2.2 number can be compared with a 3.0 number as if the worlds were the
     same. The deterministic floors change too (§2, last limit).
   - `scripts/v3_seed521_design.py` becomes redundant; its tests move to the
     engine's and generator's own.
6. The status of seeds 601–660 does not change. D056 rejected re-gating the
   same pool with an amended oracle, and this prototype is exactly such an
   amended oracle: its 100% on 601–660 is a design check, not a gate result.

## 6. What a `prereg-v4` would have to say because of this

Additions to D056's list, for whoever writes that registration.

- **Seeds.** Disjoint from 501–530, 601–660, 701–730 *and from 8001–8060*
  (`inputs.design_seed_range_spent`): that range shaped this design.
- **The oracle guard names its coverage.** Not only "every injected defect is
  recovered" but "every row an injector may break is read by a named rule",
  checked on defect-free worlds before generation (the
  `worlds_with_unread_j100_rows` reading, generalised per class). The 2.2
  guard could only fail after the pool existed.
- **The gate runs at generation, per world, and a failing world stops the
  run** before any arm sees the pool, so the choice between "fix" and "report
  as exploratory" is never made with outcomes in hand.
- **The stream scheme is part of the registered generator identity.** A later
  edit to one injector is then a visible version bump with a bounded blast
  radius (draw isolation), and the registration should say that state
  coupling remains (§3).
- **The smoke evidence D056 asks for** is, for the rule as prototyped:
  `gates.design_8001_8060_per_class_streams_class_draw` and
  `gates.design_8001_8060_frozen_streams_class_draw`. Read
  `j100_defects_on_synthetic_rows` next to each: a pool in which no break
  landed on a synthetic row passes under the frozen oracle too and says
  nothing about the rule. The evidence that does not depend on where the draw
  lands is `every_candidate_row_broken_in_turn`. All of it has to be repeated
  with the rule inside `src/`; a prototype's pass is not the engine's.

## 7. Not done

- No file under `src/` was edited; the proposals are not in force.
- No arm, floor or agent was run on any world built here.
- Worlds were built `clean` only. The gate reads the book files and the
  perfect OCR cache, which do not depend on scan noise (D069 makes the same
  inference).
- The contra-account fix, the no-op guard and a J150 rule are named, not
  prototyped.
- Seeds 635 and 647 were examined here for the first time since D054; only
  their gate rows, not their episodes.
