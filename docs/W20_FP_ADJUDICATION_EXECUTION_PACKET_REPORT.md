# Wave 20, lane `falsepositive-adjudication-protocol-infrastructure` — report

Decision entry: D276 (the number is the integration's to settle). Branch:
`hillclimb/w20/malha-falsepositive-adjudication-protocol-infrastructure`, from
`hillclimb/w19-integrated-malha`. No human verdict or model verdict was created, and none
from a program is committed. Counts, hashes and control rows are in
`results/v22_fp_adjudication_execution_packet/`.

The wave-19 verifier reported no blocking finding. It intentionally preserved every owner
decision, including human false-positive adjudication. This lane does not close that item:
no program can supply the owner, the raters or the adjudicator. It builds missing execution
infrastructure around the already issued blind review design.

## What changed

| | |
|---|---|
| `scripts/fp_adjudication_execution_packet.py` | new: execution-infrastructure binder, consequence-map writer, blind adjudicator packet writer and packet verifier |
| `results/v22_fp_adjudication_execution_packet/` | generated execution-infrastructure controls, decision consequence map and README |
| `tests/test_v22_fp_adjudication_execution_packet.py` | new offline tests with positional fixture sheets only |
| `Makefile` | builder/check/verify targets plus local packet build/verify convenience targets |
| `scripts/lane_check_tier.py`, `docs/LANE_CHECK_TIER.md`, `results/lane_check_tier/` | D276 rows and regenerated probe/coverage renderings |
| `docs/DECISIONS.md` | D276, appended |

Not changed: `src/`, `taxonomy.json`, `CONTRACTS.md`, `AGENTS.md`, any pre-registration,
any sealed input, any committed episode/result under `results/v22/`, any issued sheet or
key, any earlier adjudication script or artifact, and every human-review path. No verdict,
origin guess, worksheet, closure, adjudication answer or owner decision exists after the
lane, exactly as before it.

## What the infrastructure adds

The committed binder recomputes the deterministic stratified sample from the committed
population and compares the issued primary sheet, reliability sheet and key byte for byte.
It checks the blinded display sheets and role-packet digest machinery, the rater response
schema, attestation schema, owner-decision form and adjudication-sheet schema, and records
the present absence of human review files. The consequence map binds each adjudication
outcome to its operational and scientific consequence without deciding or predicting one.

The new local packet command is for the adjudicator after a real sheet is issued. It uses
a blank adjudication CSV and a verified first-rater packet, then writes only the sheet's
items in adjudication order. Each item page carries x/y without rater identities and the
blind evidence sheet. Only the scans those items name are copied, each checked against the
evidence-recorded hash. The adjudication key, sampling key, truth files, owner decision,
worksheet, lock and model output are outside the packet boundary. A packet with a filled
response cell is refused at issue time; verification is byte/schema/boundary checking, not
judgment validation.

## Checks run in the lane

Focused checks only, as required for the shared machine:

- `python -m pytest tests/test_v22_fp_adjudication_execution_packet.py -q` using the reused
  project virtualenv
- `python scripts/fp_adjudication_execution_packet.py verify` and `--check`
- `ruff` on the lane's script and test
- focused lane-tier probe/build/check commands named in the lane log

`make validate` and the whole suite were not run. Integration owns broad validation.

## Not done

No person judged anything. The owner has not chosen the design, rater ids, adjudicator id
or unresolved-disagreement policy. The packet writer does not regenerate worlds or create
the source rater packet; it subsets an already verified packet. It cannot prove what a
person read or wrote. The decision consequence map is procedural readiness evidence, not
a scientific re-estimate and not a decision.
