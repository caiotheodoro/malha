# Seed-521 draft: adopt, reject or defer

Status: **exploratory, post hoc, nothing adopted; the artifact was built at the wave-6 integration and its anchor does not hold** (§0); (`docs/DECISIONS.md`, lane
`seed521-adoption-decision`). Nothing under `src/` changed, no frozen or
sealed file was edited, no committed row was rewritten and no agent was run.
Seeds 601–660 and 701–730 are rebuilt and read here as a design check; that
confers nothing on them (D056).

Every reading below is a field of `results/v3x_seed521/ADOPTION.json`,
written by `scripts/v3x_adoption.py build` (`make seed521-adoption`, compared
by `make seed521-adoption-check`). Fields are cited by name; values are in the
artifact. The rule is `decide()` in the script and
`results/v3x_seed521/ADOPTION_PROTOCOL.json`, committed before the build
(`build` refuses otherwise).

## 0. State of this checkpoint

The rule, the protocol, the script and the tests are the lane's. The lane's
own full build was started on a machine shared with many other jobs and was
stopped before it finished; the lane committed no artifact and wrote
`PENDING` for two verdicts. The wave-6 integration ran the unchanged
`make seed521-adoption` build at the lane's commit and committed
`results/v3x_seed521/ADOPTION.json` (D110 as amended, D120). The verdicts in
§1 are the ones `decide()` returned.

**The anchor of §2 does not hold** (`retroactive_readings.X1_anchor` is
false): the frozen–frozen cell does not reproduce every committed clean row
(`registered_pool_designs.*.frozen_generator_worlds.committed_rows_reproduced_by_the_frozen_engine`
gives the count per arm). By the rule, `retroactive_use.on_evidence` is not
interpreted and the rejection rests on D056 alone. The rule does not tie the
other two verdicts to the anchor; read them with that in mind. The cause is
not established.

## 1. The verdicts

D084, D094 and D099 left the design "not adopted" without saying what would
change that. There are three different things "adopt" could mean, and they do
not get the same answer.

| Question | Verdict by rule | Field |
|---|---|---|
| `retroactive_use` | **REJECT** | `decision_by_rule.retroactive_use` |
| `src_adoption_now` | **DEFER** | `decision_by_rule.src_adoption_now` |
| `design_of_record` | **RETAIN** | `decision_by_rule.design_of_record` |

- `retroactive_use`: reading, gating or scoring a committed pool with the
  draft engine or the overlay oracle. Rejected on principle (D056, which
  nothing has reversed) and, separately, on what §3 measures
  (`on_evidence`).
- `src_adoption_now`: applying `migration/gen3_draft/src.patch` under `src/`
  as the generator of record. The rule is: reject if a design reading is
  false; adopt only if every reading is true and every precondition holds;
  otherwise defer. Two preconditions (`preconditions`) are an owner's dated
  entry and a registration with fresh seeds, which no lane can supply, so
  "adopt" was not reachable here and the protocol says so. The open outcomes
  were reject and defer.
- `design_of_record`: whether a later registration should start from this
  design. A recommendation; it binds nothing.

## 2. What was measured that was not measured before

The class draw decides which worlds D099 gated. The pools a registration
would actually name are **designed**: `results/v22/design/*.json` gives each
seed its class list. Both designs were built twice, with the frozen generator
and with the draft generator (same seeds, same class lists), and each world
was read by both engines, in child interpreters that run one code path over
two source trees.

| Generator | Engine | What it is | Section of `registered_pool_designs.*` |
|---|---|---|---|
| frozen | frozen | the committed pool | `frozen_generator_worlds.committed_rows_reproduced_by_the_frozen_engine` |
| frozen | draft | old pool, new engine | `frozen_generator_worlds.arms_frozen_engine_against_draft_engine` |
| draft | draft | the pool this design would write | `draft_generator_worlds.gate_draft_oracle`, `.arms_...` |
| draft | frozen | new pool, old engine | `draft_generator_worlds.gate_frozen_oracle`, `.arms_...` |

Six scripted arms are read in each cell (`arms`), clean scans, neutral loss.

**The anchor.** The frozen–frozen cell must be the committed pool, or the
other three cells are counterfactuals of nothing. It is compared with the
committed clean rows of `results/v22/episodes_v22.jsonl` on world signature,
tp, fp, fn and loss, arm by arm (`retroactive_readings.X1_anchor`).

## 3. The confirmatory boundary

What a swap of the engine would do to results that are already committed.

- **Which rows move.** `committed_rows_census.*.scripted_arms_whose_clean_reading_moves_under_the_draft_engine`
  and `.clean_world_arm_rows_that_move`. The rule that moves them is in
  `frozen_generator_worlds.malha_rules_under_the_draft_engine`: findings added
  by rule, and in how many worlds. `INV-J150-I355` maps to no defect class, so
  on a 2.2 world an engine arm files it as a finding no defect matches. D099
  §5.4 predicted this; here it is priced, in both pools, per arm
  (`tp_fp_fn_*`, `loss_brl_*`, `per_world_loss_change_brl_min_max`).
- **Both directions at once.** On the worlds whose J100 break is on a
  synthetic row (`frozen_generator_worlds.j100`) the draft engine recovers a
  defect the frozen one misses, and in every world it adds the J150 finding.
  The floor would move down in some worlds and up in the rest
  (`worlds_where_draft_loss_is_lower`, `_higher`). A retroactive swap is
  therefore not "the fix for the failed guard": it changes rows the guard
  never touched.
- **Agent rows cannot be re-read.** An agent arm receives a pre-pass from a
  scripted arm. `committed_rows_census.*.agent_rows_whose_prepass_is_such_an_arm`
  counts the committed agent rows whose pre-pass is an arm that moves. Their
  inputs came from the frozen engine; under another engine they are a
  different experiment and need a new run. Any contrast between an agent and
  a floor recomputed with the floor side alone swapped would compare arms
  that saw different engines. None was computed.
- **Arms not read here.** `rows_of_arms_not_read_under_the_draft_engine_here`:
  the external-transcript arms and the noisy cells. They call the same rules,
  so they are expected to move the same way; that is not measured.
- **The guard.** `frozen_generator_worlds.gate_frozen_oracle` is the D054
  reading again; `gate_draft_oracle` on the same worlds is D084's design
  check again. Neither changes the status of the pool.
- **The pool rotates.** `draft_generator_worlds.worlds_whose_hash_differs_from_the_frozen_generator`
  and `.worlds_whose_defect_file_differs_...`: with the same seeds and class
  lists the draft generator writes different worlds. No 2.2 row can be set
  beside a row of the draft generator as if the world were the same.
- **Seeds.** `seeds.spent_ranges`; nothing outside them was built
  (`seeds_built_outside_a_spent_range`). A later registration draws from none
  of them.

## 4. The design readings (`evidence`)

| Reading | What it asks | Where |
|---|---|---|
| `E1_d099_rules_hold` | D099's seven rules, and its report unchanged | `results/v3x_seed521/REPORT.json` |
| `E2_design_pools_pass_the_gate` | the draft generator builds both designs and its oracle recovers every defect | `draft_generator_worlds.gate_draft_oracle` |
| `E3_no_new_false_positive` | on draft worlds, no arm gains a false positive from the draft engine | `draft_generator_worlds.arms_...*.worlds_where_fp_differs` |
| `E4_floor_moves_only_where_predicted` | `malha_rules` is never worse, and better exactly where a synthetic row is broken | `...malha_rules.worlds_where_draft_loss_is_higher`, `.lower_exactly_where_a_synthetic_row_is_broken` |
| `E5_engine_blind_arms_unmoved` | `file_as_is` and `flag_everything` identical in all four cells | `...worlds_with_any_difference` |

How to read them, and how not to.

- **E2 is a design check on spent seeds.** It says the designed class lists,
  which include cells the class draw rarely reaches, go through the draft
  generator and its gate. It is not the smoke range D056 asks for: that needs
  the fix in `src/` and seeds nobody has read.
- **E4 depends on where the breaks land.** If no draft world of a design has
  a break on a synthetic row (`draft_generator_worlds.j100`), the reading
  holds with nothing to show; the reading that does not depend on the draw is
  D099's R3.
- **E3 and §3 are the same rule seen from two sides.** `INV-J150-I355` is
  silent on a world of the draft generator and fires once on every world of
  the frozen one. That is why the engine and the generator can only be
  adopted together, with the pool rotated, and never the engine alone.

## 5. Counterfactual tests

`tests/test_v3x_seed521_adoption.py`. One development seed is built; the
registered designs are read from the artifact, never built by a test.

| Test | Pins |
|---|---|
| `test_adopt_needs_every_evidence_item_and_every_precondition` | all readings and preconditions true gives adopt; any one precondition false gives defer |
| `test_one_false_reading_rejects_whatever_the_preconditions` | each reading alone, turned false, rejects and withdraws |
| `test_an_unmeasured_reading_defers_and_never_adopts` | a missing reading is not a pass |
| `test_preconditions_of_this_lane_make_adopt_unreachable` | what the protocol said before the build |
| `test_retroactive_use_is_rejected_on_principle_and_the_evidence_ground_is_separate` | the D056 ground does not lean on the measurement, and a lost anchor is not read |
| `test_draft_engine_on_a_frozen_world_and_on_a_draft_world` | old world, new engine: one added finding, one false positive in each engine arm, the rework cost and nothing else; new world, new engine: nothing added |
| `test_compare_reads_lower_exactly_on_the_synthetic_seeds` | the E4 reading fails when the sets differ either way |
| `test_verdict_is_what_the_rule_returns_on_the_readings` | the verdict in the artifact is recomputed from its own readings |
| `test_protocol_was_committed_before_the_artifact`, `test_no_file_hashed_by_the_protocol_has_changed_since` | the order, and that the code is the code the protocol hashed |
| `test_frozen_side_is_anchored_to_the_committed_rows`, `test_census_counts_are_counts_of_the_committed_file` | §2 and §3 against the committed file |
| `test_note_and_entry_state_the_verdicts_of_the_artifact_and_type_no_reading` | this note and the entry carry the artifact's verdicts and no typed amount |

## 6. What would change each verdict

- `src_adoption_now` becomes **adopt** when every item of `preconditions`
  holds and no reading is false: the owner's dated entry authorising the edit
  and naming the version; a registration with seeds outside
  `seeds.spent_ranges`; `mild_scan` and `noisy_scan` worlds of the draft
  generator gated; an agent arm measured on a draft world. It becomes
  **reject** if any reading of §4 is rebuilt false.
- `design_of_record` becomes **withdraw** on the same false reading.
- `retroactive_use` changes only if D056 is reversed by a dated entry, and
  then only for an analysis labelled exploratory: §3 shows the committed rows
  it would move.

## 7. Not done

- No file under `src/` was edited. Nothing here is in force.
- `mild_scan` and `noisy_scan`: not built. External-transcript arms: not read
  under the draft engine.
- No agent was run; no contrast was recomputed; no committed row was rescored
  in place.
- The gate-at-generation code for `src/` and the list of 2.2-pinned tests the
  patch breaks are the subject of the sibling lane
  `seed521-overlay-implementation`, which is not in this branch.
  `make seed521-adoption-status` prints whether the tree holds them; the
  artifact does not depend on them, and neither is a precondition that the
  rule counts, because the four it counts already hold the verdict.
- The rule was written after D099's report and the sibling lane's pushed
  report had been read (`what_was_known_when_this_was_written` in the
  protocol). It is a rule fixed before this build, not before the design.

## 8. The sibling lane, merged (wave 7)

§7 says the gate-at-generation code and the pinned-test list are in a branch
that is not in this one. Lane `seed521-adoption-postanchor` merged that
branch at its pushed head (`docs/DECISIONS.md`, lane
`seed521-overlay-implementation`, with a merge note). The tree now holds
`migration/gen3_draft/gate.patch`, `migration/gen3_draft/PINNED_TESTS.json`
and `results/v3x_seed521/migration/REPORT.json`, described in
`docs/V3X_SEED521_OVERLAY.md` §8.

This changes no verdict. The rule does not count those files
(`migration_files_in_this_tree.counted_by_the_rule` in
`results/v3x_seed521/ADOPTION_POSTANCHOR.json`); the four preconditions it
counts are still unmet. What an adopting entry would have to rerun at its
own head is in the merge note: the pinned list is one run of the suite as it
stood on the worker branch.

## 9. The rule read with the registered runner's revenue input (wave 7)

Status: **exploratory, post hoc, nothing adopted.** Lane
`seed521-adoption-postanchor`. This section supersedes two sentences of §0:
"the anchor does not hold" is true only of the input §0's artifact used, and
"the cause is not established" is no longer the case. §0 to §7 are left as
written; the artifact they cite is unchanged.

Every reading in this section is a field of
`results/v3x_seed521/ADOPTION_POSTANCHOR.json`, written by
`scripts/v3x_adoption_postanchor.py build` (`make seed521-postanchor`,
compared by `make seed521-postanchor-check`). The checks were committed in
`results/v3x_seed521/ADOPTION_POSTANCHOR_PROTOCOL.json` before the build.

**The cause.** `scripts/v3x_adoption.py` prices a world with
`truth/company.json` `receita_bruta_periodo`. The registered runner prices it
with `world.json` `truth_fields.receita_bruta`. The two differ in some worlds
(`revenue_input.by_design`). The wave-6 verifier found this on one seed; the
build here covers both designs, both generators and both engines.

**What was done.** The adoption script and its protocol are hashed and are
not edited. The new script imports the old one, replaces the revenue line in
its child source, and calls the same `decide()`. The child prices each arm
with both inputs, so one build gives the registered view and the lane's view.

| Check | Reading | Field |
|---|---|---|
| `A1` anchor holds with the registered input | holds | `checks.A1_anchor_holds_with_the_registered_input`, `retroactive_readings.X1_anchor` |
| `A2` the input is the only difference from §0's artifact | holds | `against_the_committed_artifact.lane_input_view_of_this_build` |
| `A3` design readings unchanged | holds | `evidence` |
| `A4` a loss moves only where the two fields differ | holds | `revenue_input.by_design.*.*.every_such_world_has_differing_fields` |

**The verdicts.** The table of §1 stands: reject, defer, retain
(`decision_by_rule`; `...registered_input_against_committed.verdicts_changed`
is empty). One field under it changes. `retroactive_use.on_evidence` was not
interpreted in §0's artifact because the anchor failed. With the anchor
holding the rule reads the census of §3 and returns reject on evidence too.
So the rejection of retroactive use now has two grounds, D056 and the
measured rows, where §0 had one.

**What the reader should take from it.**

- `src_adoption_now` stays deferred for the reason §1 gives: the
  preconditions, two of which only the owner can supply. The corrected
  anchor removes the one doubt §0 attached to the design readings; it does
  not make adoption reachable.
- The loss totals of `file_as_is` and `flag_everything` differ between this
  artifact and §0's on the confirmatory design. The fields are listed in
  `...registered_input_against_committed.paths_that_differ`, with the
  anchor's reproduced-row counts for those arms and the two fields the
  anchor decides. No gate reading differs.
- The seeds whose two revenue fields differ are not the same under the draft
  generator as under the frozen one
  (`seeds_whose_two_revenue_fields_differ`). A later registration should name
  the revenue field its scorer reads.

**Tests** (`tests/test_v3x_seed521_postanchor.py`): the child differs from
the lane's in the revenue input only; the adoption script and protocol are
unedited; the protocol precedes the artifact in history; the verdicts are
what the unchanged rule returns on the artifact's readings; one world the
artifact names is rebuilt and priced with both inputs against its committed
rows; the merged branch's hashed files are the branch's blobs.

**Not done.** `ADOPTION.json` is not rebuilt or replaced. Why the generator
writes two different revenue figures is not established. The overlay ranges
were not compared on this input. Nothing else of §7 changed.

## 10. Correction: why the anchor reads false

Added by the lane `d110-anchor-contradiction-correction` (`docs/DECISIONS.md`),
after the wave-6 independent verifier report. Post hoc. Nothing above is
edited; where this section and §0–§7 disagree, this section is the later
statement.

- §0 says the cause is not established. It is now:
  `scripts/v3x_adoption.py` prices a world with `truth/company.json`
  `receita_bruta_periodo`, and the committed rows were priced by the
  registered runner with `world.json` `truth_fields.receita_bruta`.
  `results/v3x_seed521/ANCHOR_CAUSE.json`
  (`scripts/v3x_adoption_anchor.py build`, `make seed521-anchor-cause`,
  compared by `make seed521-anchor-cause-check`) rebuilds the frozen worlds
  of both designs and counts the anchor under each field (`anchor.as_built`,
  `anchor.registered`, `cause_established_as_the_revenue_field`).
- §1 says retroactive use is rejected "separately, on what §3 measures".
  On the artifact of record the evidence ground is not interpreted; the
  rejection rests on D056 alone. §3 describes fields of the artifact and is
  not a ground of the verdict.
- The adoption script is hashed by the protocol and is not corrected;
  `results/v3x_seed521/ADOPTION.json` is not rebuilt and stays the artifact
  of record with `X1_anchor` false. The entry gives the reasons and what a
  corrected build would need.
- With the anchor read on the registered field, the unchanged `decide()`
  returns the same three verdicts
  (`rule_on_the_registered_field_reading`). The table of §1 is unchanged.
- The loss amounts of the three other cells of §2 were priced with the same
  field as the anchor and are not repriced (`not_measured_here`).

## 11. The input traced end to end (wave 9)

Lane `seed521-adoption-rootcause` (`docs/DECISIONS.md`, the entry of that
lane) adds `results/v3x_seed521/ADOPTION_LINEAGE.json`
(`scripts/v3x_adoption_lineage.py build`, `make seed521-lineage`), rendered
as `docs/V3X_SEED521_LINEAGE.md`. Nothing above is edited and nothing is
adopted.

- The two revenue fields are followed as lines of source from the generator
  to each scorer call (`L_lineage`).
- §9 found the fields differing in other seeds under the draft generator.
  The cause is attributed there as D124 attributed it on the frozen side:
  under each generator one injected class moves the ledger revenue, and one
  defect's exposure depends on the field
  (`G_fields_by_generator`).
- Every field at which `ADOPTION.json` differs from the reading of §9 is
  predicted from those defects (`X_leaves_of_ADOPTION_against_the_registered_input`),
  and the readings behind the rejection of retroactive use are the same
  under both inputs (`R_committed_artifacts`).
- A one-line correction of `scripts/v3x_adoption.py` is drafted under
  `migration/adoption_revenue_draft/` and not applied; §10 says what
  applying it would take (`C_correction_draft`).

## 12. The owner's package (wave 10)

Lane `seed521-lineage-migration-package` (`docs/DECISIONS.md`, the entry of
that lane) adds `results/v3x_seed521/OWNER_PACKAGE.json`
(`scripts/v3x_seed521_owner_package.py build`, `make seed521-owner-package`),
rendered as `docs/V3X_SEED521_OWNER_PACKAGE.md`. Nothing above is edited and
nothing is adopted.

- §11 left a build of the correction draft over the whole designs as an
  expectation. It was run, in memory, beside a build with the committed
  child: the first is `ADOPTION.json` byte for byte, the second equals the
  reading of §9 in every block, and the cells that differ between them are
  the ones §11 predicted (`W_whole_designs`).
- Both migration paths, the correction draft and the generator drafts, are
  walked forward and back in a scratch clone, with what each guard said
  (`M_migration_rehearsal`). Reverse-applying the generator drafts is not a
  clean rollback; the package gives the one that is.
- The rule, the artifact and the owner's file are attacked with controls
  (`A_attacks`).
- The options, their commands and their rollbacks are in `O_options`. The
  owner's file is `migration/seed521_owner/OWNER_DECISION.json`;
  `make seed521-owner-check` reports `awaiting_owner_decision` until a person
  writes it.

## 13. The owner's command rehearsed and attacked (wave 11)

Lane `seed521-rootcause-owner-rehearsal` (`docs/DECISIONS.md`, the entry of
that lane) adds `results/v3x_seed521/OWNER_REHEARSAL.json`
(`scripts/v3x_seed521_owner_rehearsal.py build`, `make seed521-rehearsal`),
rendered as `docs/V3X_SEED521_OWNER_REHEARSAL.md`. Nothing above is edited,
no file of §12 is edited, and nothing is adopted.

- The artifacts of §§1–12, with the legacy diagnosis and the design before
  them, are read as one chain with a control per link (`L_lineage_ledger`).
- `run` of §12 is executed with an owner file for the first time, in a
  scratch clone, beside `execute` of this lane, on the same controls and
  attacks (`E_run_and_execute`). `run` does not complete the correction
  path and goes through on several attacks; the rendering lists each.
  `execute` refuses each and completes every control.
- The correction path is walked to a build on disk in the clone and back by
  `git revert` (`J_p_patch_journey`). The build equals the reading of §9.
- The owner's command is `make seed521-owner-execute OPTION=<option>`,
  after `make seed521-owner-preflight OPTION=<option>` says go.
  `make seed521-rehearsal-check` reports `awaiting_owner_decision` until a
  person writes the owner file.
