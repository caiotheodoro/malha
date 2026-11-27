# METHOD — the measurement protocol, reusable

Adapted from assay's `docs/METHOD.md`. The unit of everything is the
**world** — intervals resample worlds, not findings, not episodes.

## Claims discipline

- A finding is not a result until you know what it is worth. The worth here
  is statutory exposure, priced per CONTRACTS.
- A measurement is not a result until you know its uncertainty. World-level
  paired bootstrap, 10,000 resamples, seed 11; Wilson intervals for
  proportions; training-seed spread for anything trained.

## The battery order (read arms in this order)

1. `file_as_is` — loss ceiling: misses every defect.
2. `flag_everything` — catches every defect, pays FP on every clean record.
   The arm that must be beaten; beating it is the *entry ticket*, not the win.
3. `stratified_random` — flags records at the class-prior rate.
4. `direct_prompt` — one-shot LLM over the filing text, no tools. Separates
   "the model knew" from "the agent loop earned it."
5. `malha_rules` — the deterministic engine as an arm. **This is the bar the
   agent must clear on `agent_judgment` classes** — and it sets the ceiling
   on rule classes. If nothing clears it, that is the result.
6. API/local agent arms (`deepseek`, `gemini-2.5-flash`, `qwen3-8b`).
7. Trained candidates (`inkling-2-mini-sft`, `-rl`), ≥3 seeds, mean − 1 SD.

## Evidence chain (every published number)

world signature → episode log (tool calls verbatim) → findings JSON →
scorer output (catch/FP map) → loss table (per world, per profile) →
intervals JSON → README row. Every link is a committed artifact; a number
without the chain is deleted, not footnoted.

## Self-attack protocol

`docs/RED-TEAM.md` runs the repo's own claims through the failure list:
oracle leaks, citation-anchor drift, FP-cost calibration, spec-subset
overclaim, generator unrealism, Tinker irreproducibility. A claim that
survives earns a `VERIFIED` line; a broken one is published broken — the
count is a README number, same as assay's 12.
