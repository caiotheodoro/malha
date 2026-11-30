# GRPO stage — design (D-entry level, pre-implementation)

C3 stage 2. Subject: qwen3-8b + the SFT LoRA (`models/lora-qwen3-8b-v1`)
as init. Compute: Kaggle T4 free tier, 30 GPU-h/week. This document pins
the design before implementation; deviations go to DECISIONS.

## Objective

Maximize episode reward `R = -expected_loss` on `auditoria` worlds, where
expected_loss is the verifier-priced BRL figure (Lei 8.218/91 art. 12).
No reward shaping beyond the priced loss — shaping is a confession that
the instrument doesn't measure what we claim.

## Why GRPO fits the budget

Episodes are multi-turn tool-use, ~15k tokens average, ~27k max (measured
on the 14 SFT traces). GRPO needs no value model — group-relative
advantage over k samples of the SAME world, which is exactly the variance
structure D012/D016 measured: episode variance within a world is the
noise the advantage estimator must cancel.

## Budget math (T4, qwen3-8b 4-bit + LoRA)

- Generation: ~35 tok/s sustained on T4 for 8B 4-bit (unsloth) → one
  15k-token episode ≈ 7 min; k=4 group ≈ 28 min of pure generation.
- Training step: comparable to SFT step time at same token count.
- One GRPO iteration (k=4 on one world, train) ≈ 30–40 min.
- Weekly pool 30h → **~45 iterations/week** at k=4, 1 world/iter.
  That is a study-scale run, not a convergence claim — the pre-registered
  comparison is trained-arm vs base-arm on held-out seeds, not RL
  asymptotics.

## Design decisions

1. **k=4 group per world**, one world per iteration. Worlds drawn from
   the training split only (seeds disjoint from the C2 eval pool —
   eval seeds 201–230 are LOCKED, train on 301+).
2. **SFT-init, not base-init**: the base model can't emit valid tool
   calls reliably; spending iterations on syntax is waste.
3. **Reward = -expected_loss exactly as scored in eval.** Precision
   losses count — over-flagging (pro's failure mode) is priced, not
   advised away.
4. **Tool-call validity gate**: malformed episodes (no submit, parse
   failures) get the `file_as_is` loss for that world — the honest price
   of not finishing, not a penalty term.
5. **Max 40 tool calls** in training (vs 60 in eval) — cheaper rollouts;
   the eval budget stays frozen.
6. **On-policy importance clipping standard GRPO** (trl defaults),
   beta KL small (0.01) — the SFT init already speaks SPED.

## Risks named before the run

- **Reward hacking**: agent could learn to cite everything cheaply when
  precision cost < recall cost under some profiles. This is what the
  loss model prices — if it happens, it's a finding about the loss model,
  not a bug to patch out.
- **T4 throughput variance** (observed 10x swings in API-side throttling
  do not apply here, but Kaggle session caps do: 12h continuous).
  Iterations checkpoint every step; resume is trivial.
- **GRPO on 14-trace SFT init may degrade into mode collapse** — mitigated
  by small KL and eval-on-holdout every 10 iterations.

## Solve-rate band (added post-hoc, iron law)

Before any world enters the training rotation, measure the SFT-init
policy's solve rate on it (k=4 cheap rollouts). Worlds outside 10-80%
contribute noise: always-pass teaches nothing, always-fail yields zero
advantage variance. Band measurement is part of the smoke gate — it is
also the first published evidence of whether the SFT init can do the job
at all (iron law 4: if SFT never solves training tasks, GRPO has no
advantages to compute and the honest report is the negative).

## Stage gates

1. `scripts/grpo_standalone.py` runs one iteration end-to-end on Kaggle
   (the smoke — quota cost logged in DECISIONS like D014).
2. 10 iterations → eval on 5 held-out seeds (301–305 reserved from
   training) k=2 → compare to base qwen3-8b arm loss. If not better,
   stop and publish the negative.
3. Full week-scale run only if gate 2 separates.
