# Wave 23, lane `fp-adjudication-operationalization-blindworkflow` — report

Decision entry: D304 (the number is the integration's to settle). Branch:
`hillclimb/w23/malha-fp-adjudication-operationalization-blindworkflow`, from
`hillclimb/w22-integrated-malha`. No human verdict, origin guess, adjudication answer,
owner decision or model verdict was created. Fixture values existed only in temporary
scratch and are not copied into the committed artifacts.

The wave-22 verifier intentionally preserved human false-positive adjudication as an owner
item. This lane does not close that item: no program can supply the owner, the raters or
the adjudicator. It operationalizes the D299 pre-label contract as one executable blind
workflow layer.

## What changed

| | |
|---|---|
| `scripts/fp_adjudication_blind_workflow.py` | new: executable workflow binder, non-writing rater-archive validator, adjudication-CSV validation wrapper, scratch lock rehearsal, cascade preview, owner-packet writer, byte check and verifier |
| `results/v23_fp_adjudication_blind_workflow/` | generated workflow, import-validation, reconciliation-lock, consequence-cascade, owner-packet and rehearsal artifacts |
| `tests/test_fp_adjudication_blind_workflow.py` | new focused offline tests |
| `Makefile` | builder/check/verify, validation, cascade-preview and owner-packet convenience targets |
| `scripts/lane_check_tier.py`, `docs/LANE_CHECK_TIER.md`, `results/lane_check_tier/` | D304 rows; the verify target is receipt-tier after a focused probe showed no `results/ci/` reads |
| `docs/DECISIONS.md` | D304, appended |
| `results/provenance/frozen_bases.json` | wave-22 integrated head appended as the lane's previous integrated head |

Not changed: `src/`, `taxonomy.json`, `CONTRACTS.md`, `AGENTS.md`, any pre-registration,
any sealed result input, anything under `results/v2/` or `results/v22/`, any issued sheet
or key, the D116 protocol, and every human-review path. No review file exists after the
lane, exactly as before it.

## What the workflow adds

The D299 contract stated the pre-label schema, reconciliation state machine and consequence
plan. This layer binds those to an executable stage machine: owner decision, packet issue
and verification, independent blind labeling, non-writing return validation, guarded
import, reconciliation lock/open/check, the adjudication branch only if needed, closure and
seals, then cascade refresh. Every semicolon-separated operational command is exposed in
machine-readable `command_steps` with read-only, dry-run, write-after-gate or human/manual
mode.

`validate-rater-archive` is the missing non-writing import gate. It unpacks a rater return
into temporary scratch and applies the same archive/manifest/sheet/attestation/session-log/
origin-guess checks as the real importer, while placing nothing. The real
`fp_execution.py return-import` remains the only import action. `validate-adjudication-csv`
re-exposes the D228 returned-file validator in the same workflow boundary.

The scratch rehearsal proves interface behavior without review evidence: a well-formed
fixture archive passes validation; a member whose bytes differ from its manifest is refused;
a fixture lock freezes the independent files; the worksheet opens after the lock; a lock is
not rewritten; a post-lock mutation is detected; and restoration makes the lock state clean
again. The record keeps counts, hashes, refusal codes and outcomes only.

The consequence cascade preview is read-only. It binds the D240 trigger scan and refresh
command to the D299 rule that registered H5, recall accounting, prose, release artifacts
and the primacy of independent labels never move automatically. `OWNER_PACKET.md/.json/.sh`
give the owner and operator the exact sequence and non-actions without making the owner
decision.

## Checks run in the lane

Focused checks only, as required for the shared machine:

- `python scripts/fp_adjudication_blind_workflow.py`
- `python scripts/fp_adjudication_blind_workflow.py --check`
- `python scripts/fp_adjudication_blind_workflow.py verify`
- `python -m pytest -q tests/test_fp_adjudication_blind_workflow.py` — all tests passed
- `ruff check scripts/fp_adjudication_blind_workflow.py tests/test_fp_adjudication_blind_workflow.py scripts/lane_check_tier.py`
- `python scripts/frozen_base.py gate`
- `python scripts/append_only_gate.py gate`
- `python scripts/decision_metadata.py gate` and `check`
- `python scripts/lane_check_tier.py probe --only fp-adjudication-blind-workflow-verify --write` with `UV_NO_SYNC=1` and the existing project virtualenv
- `python scripts/lane_check_tier.py build` and `--check`
- `python scripts/scrub_provider_ids.py --check`, `python scripts/release_gate.py keys` and `python scripts/release_gate.py privacy`

`make validate` and the whole suite were not run. Integration owns broad validation.

## Not done

No person judged anything. The owner has not chosen the design, rater ids, adjudicator id
or unresolved-disagreement policy. The validator cannot prove who wrote a file or what a
person read. The scratch rehearsal is interface evidence only; it is not a pilot label and
must not be counted as one. The workflow does not regenerate worlds or build rater packets;
those remain explicit owner/coordinator steps. No registered result, H5 reading, release
state, wave closure or owner decision moved.
