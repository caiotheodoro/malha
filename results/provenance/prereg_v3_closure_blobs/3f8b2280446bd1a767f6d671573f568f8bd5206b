# Handoff — live state (2026-11-25 ~01:30)

## In flight right now

1. **GRPO smoke kernel** `caiotheodor/malha-grpo-smoke` — group-baseline
   REINFORCE on seeds 301-302, k=4. Cost measurement is the deliverable.
   Source: `scripts/grpo_kernel_train.py`. Iterate: edit, copy to
   /tmp/grpo_kaggle/kernel.py, `kaggle kernels push -p /tmp/grpo_kaggle`.
   Output: `kaggle kernels output caiotheodor/malha-grpo-smoke -p /tmp/kkg`.
2. **qwen eval kernel** `caiotheodor/malha-qwen-eval` — base qwen3-8b vs
   SFT-v2 adapter on C2 seeds 201-205, protocol-matched (budget 60, temp 0).
   Source: `scripts/qwen_eval_kernel.py`. Output rows land in
   /kaggle/working/qwen_eval/rows.json inside the kernel output tarball.
   When complete: download output, extract rows.json, commit to
   `results/qwen_eval_k1.json`, extend README table + DECISIONS entry.
3. **deepseek 30-world batch** — 3 patient workers (seeds split a/b/c),
   rate-window bound (OpenCode Go 5h windows). Reports:
   `results/rollout_c2_ds_k3_30{a,b,c}.json`. When all 30 worlds have
   deepseek rows: `uv run python /tmp/ds_finalize.py` merges + bootstraps
   into `results/rollout_c2_ds_k3_30_merged.json`. Commit, extend README.
4. **pro seeds 104-105** — patient retry loop (`/tmp/c2_pro2.log`), lowest
   value; kill it if it 429s past noon.

## Finished and committed

- C2 n=30 hydrogen verdict (D016) — beats floor/file_as_is, NOT separated
  from malha_rules (+3.2k, CI crosses zero). README carries the table.
- 15/15 defect classes; NF-e XML L3 checks (MALHA-NFE-VAL/CFOP).
- SFT v2 adapter (80 traces, loss 0.390) in models/lora-qwen3-8b-v2/
  (gitignored); dataset caiotheodor/malha-traces v2.
- Kaggle datasets: malha-pkg (wheel, v2 with spec tables inside),
  malha-c2pool, malha-sft-v2-adapter, malha-traces.

## Keys/env

- OPENCODE_API_KEY in .env = the working Go key (4th one). deepseek arms
  route opencode-go/ prefix + x-opencode-session header.
- GEMINI_API_KEY serves flash+hydrogen; pro is 429-cursed on this key.

## After the batches: the actual remaining research

- GRPO gate 2: 10 iterations + band measurement (10-80% solve-rate
  filter, iron law 5) — only if smoke cost is sane.
- Failure-mode table across 4 model families once deepseek lands.
- qwen-trained-arm vs base-arm comparison = the C3 headline.
