# Seed-521 overlay x521.1: the gen 3.0 design as one executable, exploratory path

Status: **exploratory, post hoc, not adopted** (`docs/DECISIONS.md` D099).
Nothing under `src/` changed. The oracle that gates every committed result is
the frozen one, guard §6.1 still fails on seeds 601–660, and those results
stay exploratory (D054, D056). An overlay world is not a pool world and its
`gen_version` is a label (`overlay.gen_label` in the report), not a generator
version. No arm, floor or agent was run on any world built here.

Every reading below is a field of `results/v3x_seed521/REPORT.json`, written
by `scripts/v3x_overlay_report.py build` (`make seed521-overlay`, compared by
`make seed521-overlay-check`). Fields are cited by name; values are in the
artifact. The design it implements is `docs/V3_SEED521_DESIGN.md` (D084) and
`docs/V3_COVERAGE_DESIGN.md` (D094).

## 1. What D084 and D094 left, and what is here

D084 and D094 prototyped four changes one at a time, each measured through
its own in-memory swap, and named two more without prototyping them. Neither
gave a path that builds a world with all of them and gates it.

| Piece | Before | Here (`scripts/v3x_overlay.py`) |
|---|---|---|
| `INV-J100-AGG` | D084, measured alone | `recompute()`, switch `agg_rule` |
| one stream per injector | D084, measured alone | `overlay()`, switch `per_class_streams` |
| debit-positive `j100_rows` | D094, measured alone | switch `ledger_debit_positive` |
| J100 no-op guard | D094, on the stream | switch `j100_noop_guard`, on the injector |
| debit-positive `j150_rows` | named only | `j150_rows_debit_positive`, same switch as the ledger |
| a J150 rule | named only | `INV-J150-I355`, same switch as the rule |
| row coverage stated before generation | D084 §6, proposed | `precheck()` |
| gate at generation, failing world stops the run | D084 §6, proposed | `generate()` |
| the edit under `src/` | D084 §5, described | `migration/gen3_draft/src.patch`, applied only to a scratch copy |

`overlay(switches)` swaps module attributes of the frozen generator in memory
and restores them on exit, also after an error
(`tests/test_v3x_seed521_overlay.py::test_frozen_modules_are_restored_also_after_an_error`).
With no switch it is the frozen generator
(`development_range_8001_8060.each_switch_alone_against_the_frozen_generator.no_switch_is_the_frozen_generator`).

```
make seed521-overlay-world SEED=8002 OUT=results/generated/x8002   # one exploratory world
```

`generate(seed, out)`:

1. `precheck`: the seed's defect-free world is built; every J100 and J150 row
   must be read by a named rule and the overlay oracle must say nothing about
   it. Otherwise `CoverageError`, before any defect exists.
2. the world is built and emitted to `<out>.ungated`;
3. the gate the committed gates use (`oracle.agreement` over the book files
   and the perfect OCR text) is run with the overlay findings;
4. a miss raises `GateFailure` and the directory is removed; a pass renames
   it to `<out>` and returns a receipt with the world hash.

## 2. Found on the way: the J150 top row of every frozen world

`forge.ledger.j150_rows` has the fault D084 found in `j100_rows`, and here it
is not latent. The chart's row `4` (credit nature) stands over revenue
(credit) and cost and expense accounts (debit); adding nature-signed balances
makes the row revenue **plus** costs. Rebuilt defect-free with the frozen
generator, every world of the four ranges tried shows it
(`frozen_generator_j150.by_pool.*.worlds_where_row_4_is_revenue_plus_costs`
against `n_worlds`), and it is the only row `INV-J150-I355` cites there
(`rows_cited`).

What this does and does not touch:

- No frozen rule reads J150 and no injector targets it, so no gate, no defect
  and no deterministic floor depends on the row. No reported number changes.
- It is in the ECD every agent arm was given. Whether any agent flagged the
  row, and was therefore priced a false positive for a true observation, was
  **not examined**: no episode was read or rescored here. That is a question
  for the hand audit of false positives (D082, D092), and it is listed in §7.
- The 601–660 and 701–730 readings come from defect-free rebuilds in memory.
  Only J150 and I355 were read; this is a design check and confers nothing
  on those pools (D056).

The overlay's ledger states the row as revenue minus costs in the row's own
nature and flips the flag on a loss
(`test_ledger_switch_alone_changes_only_the_j150_top_row`,
`test_j150_flag_follows_the_sign`). This is why
`each_switch_alone_against_the_frozen_generator.ledger_debit_positive.worlds_whose_books_differ_from_frozen`
is every world while D094 found no difference: D094 swapped `j100_rows` only.

## 3. The held-out range

D084 spent 8001–8060 shaping the design. The overlay was developed on that
range and on the D054/D069 seeds. `results/v3x_seed521/PROTOCOL.json` names a
second range, 8101–8160, the readings and seven pass rules, and was committed
before any script built a world of it (`build` refuses otherwise;
`test_protocol_was_committed_before_the_report`). The verdict per rule is
`protocol.verdict`; files hashed in the protocol that changed afterwards are
`protocol.hashed_files_changed_since_the_protocol`.

| Rule | Reading under `held_out_range_8101_8160` |
|---|---|
| R1 every world passes precheck and gate | `generation.overt`, `generation.subtle`: `worlds_generated`, `refused_by_precheck`, `refused_by_gate`, `defects_recovered_by_overlay_gate` against `defects_total` |
| R2 nothing extra | `j100_findings_not_on_an_injected_row`, `j150_findings`, `j100_breaks_that_changed_nothing` |
| R3 every candidate row cited once | `every_candidate_row_broken_in_turn` |
| R4 silence | `silence.defect_free_worlds`, `.each_other_class_alone`, `.contra_account_world` |
| R5 draw isolation | `isolation.one_injector_takes_one_more_draw_after_its_work` |
| R6 determinism | `generated_twice` |
| R7 the draft patch writes the same worlds | `patched_src` |

Reported with no rule, whatever they read: the frozen oracle on the same
overlay worlds (`generation.*.frozen_oracle_on_the_same_worlds`), how many
breaks landed on a synthetic row (`j100_breaks_on_synthetic_rows`), and the
two state-coupling counterfactuals (`isolation.one_injector_takes_one_more_draw_before_its_work`,
`.one_class_removed_from_the_list`).

How to read it, and how not to.

- **A pass is a smoke result for an overlay.** D056 asks for the gate at 100%
  on a smoke range *with the fix in a dated entry*. The fix is an edit under
  `src/`; this is not it. R7 narrows the distance (the patch, applied to a
  copy, writes the same bytes on the seeds tried) and does not close it.
- **R1 alone says little about `INV-J100-AGG`.** Where the class draw puts no
  break on a synthetic row, the frozen oracle passes the same worlds; read
  `j100_breaks_on_synthetic_rows` next to R1. The reading that does not
  depend on the draw is R3.
- **The range is spent.** A later registration must not draw confirmatory
  seeds from 8101–8160, as from 8001–8060.
- **Clean scans only.** The gate reads the book files and the perfect OCR
  text. `mild_scan` and `noisy_scan` were not built.

## 4. Counterfactual tests

`tests/test_v3x_seed521_overlay.py`. Development seeds only; the held-out
range is read from the report, never built by a test.

| Test | Pins |
|---|---|
| `test_frozen_modules_are_restored_also_after_an_error`, `test_no_switch_is_the_frozen_generator` | the overlay leaves the frozen tree as found |
| `test_overlay_world_never_carries_a_generator_version` | an overlay world cannot pass for a 2.2 world |
| `test_noop_guard_alone_...`, `test_ledger_switch_alone_...`, `test_streams_switch_is_d084s_scheme` | each switch does what §1 says and nothing else |
| `test_frozen_j150_top_row_is_caught_and_overlay_row_is_not` | §2 |
| `test_every_candidate_row_of_one_overlay_world_is_cited_once` | frozen cites a broken row iff analytic; the overlay cites every row once |
| `test_contra_account_world_is_silent_under_the_overlay_and_not_without_the_ledger` | D084's first limit is met by the ledger switch, and only by it |
| `test_coverage_names_a_row_no_rule_reads` | the precheck's coverage reading can fail |
| `test_noop_guard_never_picks_a_row_the_break_would_not_move` | a planted centavo row: frozen breaks nothing, guarded picks another, refuses when none is left |
| `test_a_trailing_draw_...`, `test_a_leading_draw_...`, `test_second_injection_of_a_class_has_its_own_stream` | draw isolation, and its limit |
| `test_generate_refuses_and_leaves_nothing_when_the_gate_misses` | the overlay generator with the **frozen** oracle as gate reproduces the D054/D069 miss and the world does not survive it; with the overlay oracle it is recovered |
| `test_precheck_refuses_a_seed_whose_defect_free_world_is_not_silent` | the rule without the ledger fix stops every seed before injection |
| `test_patch_applies_to_a_scratch_copy_and_src_is_untouched`, `test_patched_src_writes_the_overlay_world` | §5 |
| `test_held_out_range_is_disjoint_...`, `test_protocol_was_committed_before_the_report`, `test_report_...` | §3 and the readings this note cites |

## 5. Migration notes

`migration/gen3_draft/src.patch` is the edit D084 §5 describes, written out.
It is **not applied**. `scripts/v3x_overlay_report.py::patched_tree` copies
`src/` to a scratch directory and applies it there; a child interpreter that
imports only that copy builds and gates worlds, and the report compares them
with the overlay's (`patched_src`: files changed, byte equality of every file
but `world.json`, `world.json` equal but for `gen_version`, same gate, same
engine findings).

What the patch changes, file by file:

| File | Change | Overlay counterpart |
|---|---|---|
| `forge/__init__.py` | `GEN_VERSION = "3.0-draft"` (a placeholder; the adopting entry picks the name) | `gen_label()` |
| `forge/defects.py` | `class_stream`, `class_draw_stream`; `inject(world, classes, seed, …)` takes the seed, not a stream; `_post_j100_break` excludes rows the scaling would not move and raises when none is left | `per_class_streams`, `j100_noop_guard` |
| `forge/generator.py` | `build_world` passes the seed to `inject`; the shared `Random(seed ^ 0xDEFE)` is gone | `per_class_streams` |
| `forge/ledger.py` | `_row_balance`: J100 and J150 aggregates from debit-positive balances; J150 flag follows the sign | `ledger_debit_positive` |
| `engine/invariants.py` | `INV-J100-AGG`, `INV-J150-I355`; the docstring's `INV-J150-RESULT`, which never had code, is replaced | `agg_rule` |
| `oracle/oracle.py` | `FINDING_TO_CLASS["INV-J100-AGG"]` | `agg_rule` |

What adoption needs beyond applying it (D084 §5 stands; additions only):

1. **A dated entry that authorises the edit under `src/`** and names the
   generator version. This note and D099 do not.
2. **The gate is not in the patch.** `generate()`'s precheck and
   gate-or-delete live in the overlay. In `src/` they belong in the pool
   generator (`scripts/generate_v22_pool.py`'s successor) and in
   `malha generate`; that code is not drafted.
3. **`inject`'s signature changes.** `build_world` is the only caller under
   `src/`, `scripts/` and `tests/`; the D084/D094/D099 prototypes patch
   `generator.inject` by name and must be retired with the edit, not ported.
4. **`INV-J150-I355` maps to no class.** In the engine it is a finding with
   `defect_class: None`. On worlds of the patched generator it does not fire
   (`silence`, R2). On a committed 2.2 world read by the patched engine it
   fires once per world (§2): engine arms rerun on old pools with the new
   engine would cite a row no defect list contains. Old pools must be read
   with their own source.
5. **Every pool rotates, now for two reasons.** Per-class streams move the
   defects (`each_switch_alone_against_the_frozen_generator.per_class_streams`),
   and the ledger moves a book row in every world
   (`...ledger_debit_positive`). D094's "no 2.2 world's books change" is true
   of `j100_rows` only.
6. **Tests that pin 2.2.** `tests/test_determinism.py`, the pool tests and
   `scripts/verify_pool_repro.py` carry 2.2 hashes; D084 §5 lists them. Run in
   the patched copy they are expected to fail there; that was **not run** and
   the failing set is not enumerated here.
7. **Docs.** `docs/COVERAGE.md` gains the two rules and the statement that
   J100/J150 codes are I050 codes in this chart (D084, second limit).
8. **Seeds.** A `prereg-v4` must draw confirmatory seeds disjoint from
   501–530, 601–660, 701–730, 801–860, 8001–8060 and 8101–8160.

## 6. What a `prereg-v4` can now point to

D084 §6 asked that the oracle guard name its coverage, that the gate run at
generation and stop the run, and that the stream scheme be part of the
registered generator identity. Each now has code that can be cited and
exercised: `precheck`, `generate`, and the stream names in the patch. None is
in force.

## 7. Not done

- No file under `src/` was edited; nothing here is in force.
- No arm, floor or agent was run on an overlay world; the change in the
  `malha_rules` floor that D084 predicts is still unmeasured.
- No committed episode was read for flags on the J150 top row (§2).
- `mild_scan`, `noisy_scan`: not built. Multi-month or non-12-month worlds:
  not built.
- The frozen test suite was not run against the patched copy (§5.6).
- I052 aggregation codes (D084, second limit) are still outside the
  generator; both rules remain checks of this chart.
- State coupling between injectors remains; the report gives its size on the
  held-out range and the overlay does not reduce it.

## 8. Wave 6 additions (D121, exploratory, post hoc)

Four items of §7 are now measured. Nothing in §1–§7 is edited and nothing is
adopted. The artifact is `results/v3x_seed521/migration/REPORT.json`
(`make seed521-migration-check` rebuilds it and fails on drift); its protocol,
committed first, is `results/v3x_seed521/migration/PROTOCOL.json`.

**8.1 Floors.** `file_as_is`, `flag_everything` and `malha_rules` on overlay
worlds, each run by the frozen engine and by the engine of the patched copy.
Rules M2–M5 of the protocol state what D084 predicted: the two engine-blind
floors do not move; `malha_rules` is never worse, is better exactly where a
J100 break is on a synthetic row, and gains no false positive. The verdict is
`protocol.verdict`; the counts and priced totals are
`held_out_range_8101_8160.all_pools.floors` and `.j100`, per pool under
`class_draw_overt`, `class_draw_subtle` and `j100_alone_overt`. The
J100-alone pool exists because the class draw alone gives few synthetic-row
breaks; it is not a pool design anyone registered. These are scripted arms;
the readings say nothing about an agent.

**8.2 The gate, as a patch.** §5 item 2 is drafted:
`migration/gen3_draft/gate.patch`, applied after `src.patch`.

| File | Change | Overlay counterpart |
|---|---|---|
| `forge/gate.py` (new) | `coverage`, `precheck` (raises `CoverageError` before any defect), `gate_dir`, `generate_gated` (writes to `<out>.ungated`, removes it and raises `GateFailure` on a miss, renames on a pass) | `coverage`, `precheck`, `gate_dir`, `generate` |
| `cli.py` | `malha generate` calls `generate_gated`; a refusal exits 1 and prints the gate reading | `v3x_overlay.py generate` |
| `eval/runner.py` | `generate_pool` calls `generate_gated` | none |

`gate_dir` reads `defects.json` only to compare, after `recompute` has been
given the three books (AGENTS rule 5; a test pins it). Worlds written through
the patched `generate_gated` are byte-equal to the overlay's but for
`world.json` (`M1`, `<pool>.worlds_byte_equal_but_for_world_json`), and the
counterfactuals of §4 are repeated inside the patched copy
(`gate_patch.counterfactuals`, `M6`).

**8.3 Old pools under the new engine.** §5 item 4 is measured:
`development_range_8001_8060.frozen_generator_worlds_read_by_the_patched_engine`
(`worlds_with_an_extra_false_positive`,
`malha_rules_extra_false_positives_per_world`, `floors.malha_rules`) and
`d054_d069_seeds_design_check.per_seed`. The patched engine both recovers a
synthetic-row break and charges the J150 top row of every 2.2 world. A
`malha_rules` number from a 2.2 pool read by the patched engine is therefore
neither the frozen floor nor the floor of a regenerated pool.

**8.4 Tests that pin 2.2.** §5 item 6 is enumerated:
`migration/gen3_draft/PINNED_TESTS.json`
(`tests_that_fail_only_on_the_patched_copy`, `by_file`), from
`make seed521-pinned-tests`. One run, one machine, not in `make validate`.
Tests of the D084/D094/D099/D121 prototypes are in the list where they
import the patched copy; §5 item 3 says they are retired, not ported.

**8.5 J150 in committed rows.** The open question of §2 is counted, not
judged: `episodes_j150` (`citations_of_record_J150`,
`other_findings_whose_text_names_J150`, `files_with_a_hit`).

**Still not done:** everything in D121's "Not done" list. In particular no
agent has been run on an overlay world and `src/` is unchanged.
