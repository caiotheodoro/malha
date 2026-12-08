# Wave 24, lane `fp-adjudication-humanpacket-operationalization` — report

Decision entry: D315 (the number is the integration's to settle). Branch:
`hillclimb/w24/malha-fp-adjudication-humanpacket-operationalization`, from
`hillclimb/w23-integrated-malha` at `811a912bd6594648034bf5be738e4c2973ff6bb4`.
No human verdict, origin guess, adjudication answer, owner decision, model verdict,
review file, pull request, upload or external publication action was created.

The wave-23 independent verifier was treated as authoritative. Its blocking findings are
the two exact-head validation defects in final-head transport scope and lane-closedwave
classification; this lane does not repair either because it is not the closure/repair lane
and worker-phase broad validation is forbidden. The lane addresses the explicitly preserved
nonblocking boundary that owner decisions and human false-positive adjudication remain open
by deepening the pre-label operational machinery. It does not close that human item: no
program can supply the owner, the raters or the adjudicator.

## What changed

|||
|---|---|
| `scripts/fp_adjudication_humanpacket_ops.py` | new executable custody-event validator, custody-chain control, role-specific packet path preflight, monotonic consequence-cascade controls, scratch rehearsal, export writer, byte check and verifier |
| `results/v24_fp_adjudication_humanpacket_ops/` | generated custody contract, access matrix, rehearsal controls, cascade controls, runbook and read-only check shell |
| `tests/test_fp_adjudication_humanpacket_ops.py` | new focused offline tests |
| `Makefile` | builder/check/verify, custody validation, packet scan and export targets |
| `scripts/lane_check_tier.py`, `tests/test_lane_check_tier.py`, `docs/LANE_CHECK_TIER.md`, `results/lane_check_tier/` | D315 rows; the verify target is receipt-tier after a focused probe opened nothing under `results/ci/` |
| `docs/DECISIONS.md` | D315, appended |
| `results/provenance/frozen_bases.json` | wave-23 integrated head appended as this lane's previous integrated head |

Not changed: `src/`, `taxonomy.json`, `CONTRACTS.md`, `AGENTS.md`, any pre-registration,
any sealed result input, anything under `results/v2/` or `results/v22/`, any issued sheet
or key, the D116 protocol, the D276 semantic packet builder/verifier, the D299 contract or
the D309 workflow. No review path exists after the lane, exactly as before it.

## What the layer adds

D309 made the blind workflow executable. This layer deepens the human-packet operational
surface around it rather than replacing it:

- **Custody.** A future packet handoff can now be represented as hash-only custody events
  for issue, acknowledgment, return, revocation and retirement. The validator refuses raw
  recipient/coordinator identifiers, item identifiers, judgment-shaped fields, invalid
  dates, missing chain links, mixed packet roles/digests and post-revocation use. The
  contract is explicit that a hash chain is tamper-evident ordering of records, not proof
  of authorship or proof of what a person read.
- **Rater/adjudicator packet access.** A path-only preflight scans a handoff tree before
  the semantic packet verifier. It refuses key, population, truth, world, owner-decision,
  independent-verdict, origin-guess, lock, worksheet, closure and cross-role adjudication
  material according to role. It reads no item content and is not a substitute for the
  D116/D276 packet verifiers.
- **Rehearsal controls.** Temporary scratch fixtures exercise a valid custody chain,
  raw-alias refusal, judgment-field refusal, broken hash-chain ordering, clean adjudicator
  handoff shape, truth/reconciliation contamination and cross-role contamination. The
  committed artifact keeps outcomes, counts and refusal codes only.
- **Consequence cascade.** The D240/D309 triggers are grouped into owner, rater-return,
  lock, worksheet, adjudication, closure, seal and estimate families. Fixture-state
  simulations make generated-artifact refresh obligations monotonic as the review deepens.
  Registered science, prose, independent-label primacy, labels, adjudications and owner
  decisions remain explicitly non-automatic.
- **Runbook.** The owner/coordinator card gives the exact sequence, validators, stop
  conditions and non-actions. Its first action remains the owner alone writing the owner
  decision; the card does not supply one.

## Checks run in the lane

Focused checks only, reusing the existing shared malha virtual environment read-only
without installing anything, and at most single-file tests:

- `python scripts/fp_adjudication_humanpacket_ops.py` — wrote the generated artifacts
- `python scripts/fp_adjudication_humanpacket_ops.py --check` — passed
- `python scripts/fp_adjudication_humanpacket_ops.py verify` — passed
- `python -m pytest -q tests/test_fp_adjudication_humanpacket_ops.py` — all tests passed
- `python scripts/lane_check_tier.py probe --only fp-adjudication-humanpacket-ops-verify --write` — exit 0, zero opens under `results/ci/`
- `python scripts/lane_check_tier.py build` — regenerated lane-tier artifacts
- `python scripts/lane_check_tier.py --check` — passed
- `python scripts/frozen_base.py advance --ref origin/hillclimb/w23-integrated-malha` — appended the previous integrated head
- `ruff check scripts/fp_adjudication_humanpacket_ops.py tests/test_fp_adjudication_humanpacket_ops.py scripts/lane_check_tier.py` — passed
- `python scripts/frozen_base.py gate`, `python scripts/append_only_gate.py gate`, `python scripts/decision_metadata.py gate` and `python scripts/decision_metadata.py check` — passed
- `python -m pytest -q tests/test_lane_check_tier.py::test_no_member_of_the_receipt_tier_opened_the_directory_a_receipt_does_not_hash tests/test_lane_check_tier.py::test_the_coverage_artifact_distinguishes_worker_checks_from_builders_and_tools tests/test_lane_check_tier.py::test_the_document_and_the_makefile_name_what_the_script_holds` — passed
- `python scripts/scrub_provider_ids.py --check`, `python scripts/release_gate.py keys`, `python scripts/release_gate.py privacy` and `git diff --check` — passed

The exact command lines and outputs are also in durable untracked logs under this clone's
`.git/w24-*.log`. `make validate`, the full suite, dataset mutation tests, repro-fresh,
SDE/torch work and broad validation were not run, as required for the shared worker phase.
Integration owns broad validation. During lane integration the worker-check coverage
census initially refused the new covered check because `tests/test_lane_check_tier.py`
still hard-coded the older set; that integration omission was repaired and the final
focused selection above passed. The obsolete red intermediate log is retained with the
other `.git/w24-*.log` lane logs rather than edited.

## Not done

No person judged anything. The owner has not chosen the design, rater ids, adjudicator id
or unresolved-disagreement policy. No real custody event exists. The path scanner cannot
prove content semantics, authorship, attention or physical custody; the semantic packet
verifier, return validator, guarded import and review protocol remain mandatory. The
scratch rehearsal is interface/control evidence only, not a pilot label. The consequence
cascade is an obligation map, not an automatic refresh and not a scientific consequence.
No registered result, H5 reading, release state, wave closure, reproduction debt, owner
decision or human adjudication moved. The wave-23 exact-head hosted red evidence remains
red evidence for that commit and is not hidden or reclassified here.
