# 8B training diagnostic status

The current qwen3-8b SFT/GRPO evidence is **diagnostic only** and must not be
used as a confirmatory trainability result.

Verified contamination and measurement limitations:

- v1 SFT traces overlap locked v1 test seeds, including eval seeds 201–205.
- v2 trace synthesis used oracle/answer-key information to choose tool order
  and anchors; those traces are expert demonstrations, not behavior discoverable
  from the agent-visible surface alone.
- The v2 SFT training window truncates long episodes before the behavioral
  target: audit measurements found zero `flag_finding` and zero `submit` turns
  inside the training window.
- Historical eval rows are asymmetric: SFT was evaluated without tool use while
  base/GRPO rows were evaluated with tools.
- Local shaped GRPO is a compute-constrained approximation: no reference-model
  KL term, no clipping, reduced turn/token budgets, fixed training seeds, and a
  fresh optimizer state after the iter14 crash resume.
- The completed corrected GRPO run is one local training run, not the
  pre-registered three-independent-training-seed H4 experiment.

Accordingly, the paper may report the result only as a negative diagnostic:
the corrected loop is mechanically alive, but the evaluated policy emits zero
model-origin findings in 30/30 locked episodes, exactly matches SFT priced
loss, and fails the shape gate. A future confirmatory version requires clean
traces without locked-seed overlap or oracle telepathy, training-window
validation, symmetric evaluation, and at least the pre-registered independent
training seeds.

## Correction-pass note (2026-11-29)

The main paper now quarantines this material as a diagnostic appendix. It must not be
cited as evidence for a general 8B imitation ceiling.
