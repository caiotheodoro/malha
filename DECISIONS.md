
## D031 — 2026-11-26 — GRPO initialization reversed to base after reversal-clause firing

Stage-2 smoke (seeds 301-302, 2 samples, temp 0.9) initialized from the SFT
checkpoint produced reward_std=0.0 on every group: the reward moves only when
the policy flags, and the SFT policy never flags at any sampled temperature —
consistent with zero model-origin findings across the entire 30-episode
locked-seed eval. Group-relative advantage is identically zero; there is no
gradient signal; GRPO-from-SFT is not a training run but a no-op with GPU cost.

Salvage: initialize GRPO from BASE qwen3-8b with fresh LoRA (`--adapter none`).
Justification: the base model demonstrably emits flag attempts (12 rejections
in the pre-training probe), so flag variance — and therefore reward variance —
exists to amplify. This inverts the standard SFT-then-RL ordering for this
task; the inversion is itself the finding (imitation suppressed the behavior
RL needed to reinforce). Reversal clause: if base-init groups also show
reward_std=0 on >80% of screened worlds, Stage 2 is declared unviable on this
task at 8B and H4 resolves as reversed with the training curves as evidence.
