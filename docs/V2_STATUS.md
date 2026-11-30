# v2 execution status — resume point (updated 2026-11-25)

## DONE
- Phase 1: Trust Ledger + SQL + AuditoriaEnvV2 — committed `33543a9`, gate passed
- Phase 2: scan layer/OCR/4 scan classes/oracle/ocr_rules — committed `2d1474b`
  pilot gate 100% on 19 classes × 3 seeds; byte-identical PNGs; 90/90 pool worlds oracle gate
- Phase 3: PRE-REGISTRATION-V2.md frozen at tag `prereg-v2`; D025/D026/D027 in DECISIONS.md
- Surface frozen: compressed (~897 tok overhead), 2000-char driver cap, teachable
  citation rejections. Smoke-validated end-to-end.
- Kernels: scripts/sft_v2_kernel.py, scripts/grpo_v2_kernel.py, scripts/modal_v2.py
  (untested — need GPU); curated-traces pipeline scripts/curate_v2_traces.py
- Gate-4 tables builder: scripts/build_v2_tables.py

## UPDATE 2026-11-25 evening
- D028: scorer FP semantics fixed (redundant!=FP), adjacency backing for sequence_gap,
  expert synthesis replaced curation: 154 traces (139 defective + 15 clean-negative),
  mean 1622 tok, all<=2630. sft_traces_expert.jsonl
- D029: cost capture exact for post-fix episodes, estimated for early ones
- noise pools REGENERATED with real tesseract (por traineddata manually installed
  to /opt/homebrew/share/tessdata); oracle gate 90/90 100%
- ocr_rules noise-robustness fixed (InvalidOperation on garbled OCR numbers)
- build_v2_tables.py now uses canonical scorer module (not a replicated copy)
- qwen probe: base qwen3:8b engages (seed501: 3 findings/12 rejected) — GRPO viable
- Modal workspace PAUSED (billing state) — pivoted to local MLX training:
  mlx-lm 0.32.2, Qwen3-8B-4bit LoRA r16x16layers batch2x4accum 160 iters, running
- curation killed (superseded by expert synthesis)

## RUNNING (background, logs in /tmp/malha-*.log)
- flash matrix: `uv run python -u scripts/run_v2_ablation.py api --family gemini-flash --noises clean --workers 5`
- deepseek matrix: same with `--family deepseek --workers 2`
- curation: `MALHA_TOOL_BUDGET_V2=15 uv run python -u scripts/curate_v2_traces.py --target 160 --family gemini-flash`
- brew install tesseract-lang (por traineddata, 344MB)

## UPDATE 2 (2026-11-25 late)
- gemini-flash CLEAN MATRIX DONE (180/180); noise matrix auto-launched via chain,
  was at 112/180 at checkpoint time
- deepseek arm switched v4-pro -> v4.1-flash (D030, cost); 40 v4-pro rows purged;
  matrix relaunched 4 workers. NOTE: v4.1-flash is ALSO a reasoning model —
  episodes slow (reasoning burn per turn), first episodes land ~20-30min in.
  Billing detail: zen shows billing_source go-plus (subscription allowance).
- ollama killed (5GB freed); MLX SFT relaunched batch1/accum8/320iters — past
  data prep without OOM at checkpoint time

## UPDATE 3 (2026-11-25 night) — READ FIRST
- SFT v1 checkpoint was DEGENERATE (instant-submit, 2-call episodes, tp from
  baseline only) — D031. Expert traces regenerated with mandatory investigation
  depth (scan inspect + postings cross-check + transitoria probe every world;
  turns mean 6.8 min 4). SFT v2 retrain running -> training/mlx_adapter_v2,
  log /tmp/malha-mlx-sft2.log. WHEN DONE: uv run python -u training/mlx_gate_probe.py
  --adapter training/mlx_adapter_v2 (gate now requires flags on EACH probe world),
  then uv run python -u training/mlx_eval.py --variant sft --adapter training/mlx_adapter_v2
  AND --variant base (locked seeds, resumable into results/v2/episodes_8b.jsonl).
- GRPO: training/mlx_grpo.py is a SCAFFOLD — rollout+reward correct, PG step
  unimplemented. Validate generate_step API first. Modal path remains alternative.
- matrix coverage at checkpoint: deepseek clean 180/180 mild 90/90 noisy filling;
  gemini clean 176+holes mild 90/90 noisy 39+filling; v1 contrast blocked on
  gemini quota — retry chain armed (error rows auto-refill on rerun).
- cost measured exact: deepseek-flash $0.028/ep, ~$2.5 per 90-ep cell.

## UPDATE 4 — retry bug fixed, GRPO implemented
- genesis-must-be-first errors on noisy fill were the retry loop reusing envs
  (double genesis). Fixed: fresh env per attempt. Relaunched; verify new rows
  land clean before trusting the noisy fill.
- GRPO fully implemented in training/mlx_grpo.py (generate_step API validated
  against mlx_lm 0.32.2). UNVALIDATED end-to-end — smoke with --worlds 301-302
  --samples 2 --iters 2 once memory frees. KNOWN RISK marked in code: adapter
  weight persistence when re-wrapping with linear_to_lora_layers needs checking.
- chain_sft_eval.sh armed: training exit -> gate probe -> if pass -> sft eval +
  base eval, unattended. Watch /tmp/malha-chain.log.

## RESUME CHECKLIST (in order)
0. READ FIRST: chain watchers are armed — when flash/deepseek clean matrices finish,
   noise matrices + v1 contrast auto-launch (scripts/chain_*.sh, logs /tmp/malha-chain.log).
   MLX SFT launches itself when the model finishes downloading.
   WHEN MLX TRAINING FINISHES: uv run python training/mlx_gate_probe.py — pre-reg §8 gate.
   If gate passes: adapt scripts/qwen_eval_kernel.py to MLX (load adapter, same probe loop
   as mlx_gate_probe.py but on locked seeds 501-530, score with scorer.py). GRPO port to MLX
   is unwritten — scripts/grpo_v2_kernel.py is the unsloth reference; Modal paused.
1. Wait for tesseract por → regenerate mild/noisy pools: DELETE results/v2/pool/{mild_scan,noisy_scan}
   then `uv run python scripts/run_v2_ablation.py generate` (dual-cache: truth/ocr_perfect +
   tesseract agent-visible). Re-run oracle gate. Purge mild/noisy rows in episodes_scripted.jsonl
   and rerun `scripted` for those cells.
2. When flash clean matrix finishes: run `api --family gemini-flash --noises mild_scan,noisy_scan`
   (ledger variant only, per cost control in the runner) and `--with-v1` for the agent_v1 contrast.
3. `uv run python scripts/build_v2_tables.py` — primary endpoint + grid + bootstrap.
4. Curation at 160 traces → modal run scripts/modal_v2.py::sft then ::grpo (T4, free credits).
   NOTE: modal image needs malha installable — build wheel first (`uv build`) and adjust
   modal_v2.py to pip-install the wheel instead of the src-copy hack.
5. qwen eval on locked seeds 501-530: scripts/qwen_eval_kernel.py needs v2 adaptation
   (AuditoriaEnvV2, TOOLS_V2) — see grpo kernel rollout() for the pattern.
6. Paper: results into paper/ — v1 uncommitted edits exist, do not discard.

## KEY MEASUREMENT FACTS
- scripted floor clean/neutral: file_as_is R$39.1k, flag_everything R$43.8k,
  malha_rules R$15.8k, ocr_rules R$6.3k mean loss (n=30)
- pool: 71 defect instances per noise level, 17 scan-class instances per level
- smoke lessons: agents default to full 25-call budget; citation schema was the
  biggest flag blocker (fixed D027); scan_* vs book class confusion fixed in prompt

## KEYS/INFRA
- .env has GEMINI_API_KEY, OPENCODE_API_KEY (deepseek needs x-opencode-session header — already in api.py)
- Modal creds at ~/.modal.toml (T4 free credits); no kaggle creds


## 2026-11-26 — imitation ceiling confirmatory; grpo smoke in flight

- SFT locked-seed eval COMPLETE (30/30): zero model-origin findings; tp34/fn37 all baseline;
  mean loss R$19,645 (worse than malha_rules floor 15,761). wf 24.9/25, rej 0. Confirms
  imitation ceiling as the paper's central trainability negative result.
- GRPO smoke auto-fired by chain_eval_then_grpo.sh after eval completion. Fixed before firing:
  zero-variance skip bug (was dead code, advantages inflated 1e6x), per-span grad accumulation
  (batched graph would OOM). Chain guards full-grpo launch on nonzero reward_std.
- gemini noisy fill progressing under persistent 1-worker chain; v1 queued behind.
- NEXT: smoke verdict decides branch — nonzero variance → full grpo (20 iters, seeds 301-308);
  zero variance → data/init repair needed (consider base-init GRPO: base DID flag in probe).

## 2026-11-26 late — reversal clause forming; resume checklist

STATE: base-init grpo smoke in flight (/tmp/malha-grpo-base-smoke.log). iter0 zero-variance.
Samplers verified working. If iters 1-2 also zero → D031 reversal fires: declare Stage 2
unviable, H4 reversed, write training curves into paper §trainability. If any nonzero →
chain logic already handles full-grpo launch (guarded on nonzero variance).

RESUME CHECKLIST:
1. cat training/grpo_report.json — check iters for reward_std > 0
2. tr '\r' '\n' < /tmp/malha-grpo-base-smoke.log | grep iter
3. gemini noisy/v1 coverage: python3 -c "import json; rows=[json.loads(l) for l in open('results/v2/episodes_api.jsonl')]; print(sum(1 for r in rows if 'gemini' in r['arm'] and r.get('noise')=='noisy_scan' and 'error' not in r), sum(1 for r in rows if r['arm'].startswith('agent_v1') and 'error' not in r))"
4. when matrix complete: uv run python scripts/build_v2_tables.py → update paper tables
5. base-model eval for H4 comparison NOT YET RUN — needed regardless of reversal:
   uv run python -u training/mlx_eval.py --variant base --noise clean (training seeds per H4: mean-1SD comparison)
6. noise interaction measured (diagnostic): floor +76% / gemini +26% / deepseek +8% clean→noisy loss degradation; gemini model-origin findings 85/196 clean → 55/153 noisy

## 2026-11-26 v2.1 execution — post-audit resume state

EXTERNAL AUDIT (pasted by user) found: adjudicate_warning schema bug confounded v2.0 matrix
(sequence_gap structurally unflaggable for agents; paper claim was wrong and has been removed);
multimodality was text-only in v2.0; all v2.0 hypothesis reads confounded. v2.1 fixes committed.

RUNNING NOW (all chained, no babysitting):
- GPU: base eval 3/30 done (~2-3h left) → chain_v21_gpu.sh auto-fires shaped GRPO (16 iters,
  seeds 301-308, adapter none) → conditional locked-seed grpo eval → build_v2_tables.py
- API: chain_v21_api.sh retrying VLM smoke (gemini quota EXHAUSTED account-wide as of ~07:30 -03;
  even minimal calls 429 — waits for reset, up to 200 retries/16h) → vlm matrix 3 noises → fixed arm
  → episodes_v21.jsonl (never touches frozen v2.0 rows)

KEY EARLY FINDING: base qwen3 flags eagerly (fp2 rej2-8 per episode, seeds 501-503) unlike SFT's
zero attempts — shaped GRPO reward variance should exist. Validates D031 salvage.

RESUME: check /tmp/malha-chain.log for milestones; grpo_report.json 'validated' flag gates eval.
KNOWN DEVIATION: shape anneal floors at 0.2 vs plan's 0 — needs DECISIONS entry when run completes.

## 2026-11-26 final — template-prefill bug found+fixed; everything relaunched

ROOT CAUSE (both GRPO zero-variance AND corrupted evals): qwen3 chat template pre-fills
<tool_call> in the PROMPT; completions start with bare JSON. Regex never matched call #1.
GRPO stopped at first close-tag → wf 0 → zero reward variance (NOT a capability wall!).
Eval executed the SECOND emitted call per turn — all prior 8B numbers (sft ceiling incl.)
are corrupted by this and need rerun with the fixed harness.

FIXED+COMMITTED: prepend "<tool_call>" before regex in both mlx_grpo.py and mlx_eval.py;
shaping no longer excludes baseline anchors.

RUNNING: fixed shaped grpo (/tmp/malha-v21-grpo2.log). WATCH training/grpo_report.json —
validated=True means nonzero variance finally. Then: rerun base+sft evals with fixed harness
(numbers will change), finish vlm matrix cells, rebuild tables, paper.

## 2026-11-27 late — validated analysis backed up; corrected GRPO restarting

DONE:
- Corrected post-prefill 8B decomposition committed (`results/v2/qwen8b_postfix_analysis.json`).
- Complete v2.1 VLM matrix and same-model `fixed+glm` noisy control committed; all remaining
  VLM/fixed+glm trajectories committed.
- Final tables regenerated: scan-class recall, exact measured-token API costs, paired H1
  sensitivity grid. Important correction: H1 mean advantage is positive in all 6 sensitivity
  cells but bootstrap-separated in only 5/6; conservative + R$1500 FP crosses zero.
- Paper/blog/Zenodo/PDF corrected for that caveat; exact cost table included.
- `make validate` green: 85 passed, ruff green.
- Filtered backup branch pushed: `v21-backup-snapshot` commit `9d8d88f8` (excludes regenerable
  world pools and all safetensors weights).
- D037 model-substitution confounds, D038 reward-scaling flag-spam hack, D039 residual local
  GRPO simplifications recorded.

RUNNING/BLOCKED:
- Corrected GRPO: PID wrapper 67220 / real 67221, log `/tmp/malha-v21-grpo6.log`, report
  `training/grpo_report_corrected.json`, output `training/mlx_adapter_grpo_corrected`.
  After the invalid run was stopped it advanced through iter0 and entered iter1.
- INVALID contaminated GRPO was stopped by user decision after reaching iter5; its log is
  `/tmp/malha-v21-grpo5.log`. Do not use `training/grpo_report.json` or
  `training/mlx_adapter_grpo` as H4 evidence; they are contaminated by D038's reward-scaling bug.
- Corrected GRPO iter0 completed after the stop: technically nonzero but very small reward
  variance on seed301 (baseline-only world), then iter1 seed302 showed a larger negative reward
  signal. Telemetry precision has been raised to 8 decimals in the report for future iterations;
  the running process itself still prints/writes with the older loaded code.
- `agent_v1` contrast is quota-blocked on both routes: Gemini 429; GLM/OpenCode Go weekly quota
  429, reset approximately 2d 6h from 2026-11-27 13:50 -03. Error rows are committed and resume-safe.
  Retry when quota resets:
  `uv run python -u scripts/run_v2_ablation.py api --family glm-flash --variants agent_v1 --noises clean --episodes 3 --workers 2 --out episodes_v21.jsonl`
  or the original Gemini command in the issue.

## 2026-11-28 afternoon — corrected GRPO crash fixed and resumed

- First corrected run reached iter13/16, then crashed at iter14 on invalid model tool name
  `ocr_spans`. Harness fixed to return invalid-tool feedback instead of crashing; D040 records
  the resume caveat.
- Resumed from iter13 LoRA checkpoint with fresh Adam state:
  `uv run python -u training/mlx_grpo.py --adapter training/mlx_adapter_grpo_corrected --worlds 301-308 --samples 4 --iters 16 --span-batch 8 --start-iter 14 --out-adapter training/mlx_adapter_grpo_corrected --report training/grpo_report_corrected.json`
  log `/tmp/malha-v21-grpo7.log`, wrapper PID 99356, real Python PID 99357 at restart.
- Remaining work: iterations 14–15, then locked-seed eval on seeds 501–530 using
  `training/mlx_adapter_grpo_corrected`.

## 2026-11-29 early — corrected GRPO locked eval complete; negative single-run pilot

DONE:
- Corrected GRPO completed all 16 iterations (`training/grpo_report_corrected.json`) and the
  locked-seed eval completed 30/30 rows in `results/v2/episodes_8b.jsonl`.
- Canonical artifact: `results/v2/analysis.json` key `h4`.
- Result: GRPO mean loss R$19,645, exactly SFT loss/findings on all 30 worlds;
  base R$17,787, malha_rules R$15,719. `rules_minus_grpo` is -R$3,926
  [-8,064, -772], so the deterministic rules arm is decisively better. `base_minus_grpo`
  is -R$1,857 [-4,883, +142], crossing zero but certainly not a GRPO win.
- Behavior: zero ledger-receipted model-origin findings in 30/30 GRPO episodes, zero rejected
  flags, median 26 tool calls (shape gate requires <=10), 3 rows with <=1 well-formed call.
- Interpretation committed in paper/blog: strong negative single-run pilot, not full
  three-training-seed H4 reversal; shape gate alone rules out any positive H4 claim.
- `agent_v1` remains quota-blocked; retry after OpenCode/Gemini resets.

## 2026-11-29 afternoon — agent_v1 same-model contrast complete

DONE:
- `agent_v1+glm-flash` completed 90/90 clean locked episodes on seeds 501–530 after the
  user supplied a fresh OpenCode key. Execution moved to the Devin VM so the session-scoped
  key could be injected securely; the exact clean pool archive (12 MB compressed) was copied
  from the local checkout.
- Canonical rows are in `results/v2/episodes_v21.jsonl`; tables rebuilt (`analysis.json`
  now 1,879 rows). Result: mean R$23,986.62/world vs R$5,699.12 for
  `agent_v2_vlm+glm-flash`; paired v1-minus-v2 +R$18,287.50 [+12,020.21, +24,946.99].
  `malha_rules` beats v1 by R$8,267.70 [+2,135.40, +14,987.27].
- D041 records the same-model surface interpretation and the missing v1 API usage telemetry.
  The cost table omits v1 rather than reporting a false zero cost; future v1 runs now collect usage.
- Paper/blog counts updated to 1,879 scored episodes and the v1 surface contrast added.

OPEN:
- Frontier-reasoning arm remains owed separately.
- Full pre-registered H4 remains a three-independent-training-seed experiment; current GRPO
  result is a negative single-run pilot.
