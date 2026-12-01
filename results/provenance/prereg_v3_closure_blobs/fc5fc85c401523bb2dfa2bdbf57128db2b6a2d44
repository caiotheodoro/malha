# malha

**A SPED-native, loss-priced audit environment for accounting agents.** `malha` generates a synthetic Brazilian company's fiscal year, injects defects, exposes statutory ECD/EFD-Contribuições artifacts and scan evidence, and prices audit quality in expected statutory loss rather than pass/fail.

The name is the adversary: *cair na malha fina* is to be caught by the Receita Federal's cross-validation. The project asks a narrower question than “can an LLM do accounting?”: **what money does an agent lose or save relative to deterministic verification floors?**

## Current corrected result

The current v2.1 evidence does **not** show agents beating strong deterministic automation. It shows that architecture and modality close much of the gap:

- moving `malha_rules` into a mandatory pre-pass, adding a read-only SQL index, a fail-closed Trust Ledger, and real scan pixels substantially improves hybrid agents;
- `agent_v2_vlm+glm-flash` beats the original `malha_rules` floor across clean/mild/noisy scan regimes and beats the naive Tesseract-regex `ocr_rules` floor decisively on noisy scans;
- the corrected `ocr_rules_book4` floor — four auditor checks implemented only over agent-visible artifacts — prices at **R$108 / R$1,858 / R$4,937** across clean/mild/noisy versus **R$5,699 / R$6,447 / R$5,986** for the best pixel-vision agent;
- therefore the honest headline is **gap closure, not deterministic-floor reversal**.

The pre-D042 v1 filesystem exposed `world.json`, including defect-class metadata. Those legacy v1 rows remain exploratory measurement history. A completed post-D042 leak-free `agent_v1_postd042+glm-flash` rerun (90/90 clean episodes) prices the legacy surface at **R$35,155/world** versus **R$5,699** for `agent_v2_vlm+glm-flash` (v1-minus-v2 **+R$29,456 [+22,907, +36,019]**). Audited v2 `agent_v2_*` trajectories did not read `world.json`; the patched environment now hides and blocks it, with regression tests.

## What is measured

- 30 locked v2 worlds (seeds 501–530), 3 noise regimes, repeated API episodes, paired bootstrap over worlds.
- 19 defect classes: deterministic filing/journal defects, book-side judgment defects, and physical scan-substantive defects.
- Raw findings, defects, revenue, trajectories, scoring inputs, generated tables, sensitivity grids, exact captured API token usage, and decision-log deviations.
- Current Gate-4 analysis: **2,329 scored episodes** in `results/v2/analysis.json`.

## Deterministic floors matter

`malha_rules` is the original deterministic engine floor. `ocr_rules` adds simple Tesseract-regex scan checks. `ocr_rules_book4` adds four visible-artifact auditor checks:

1. personal-expense narration markers;
2. December expense parking in a transitory account;
3. document competence versus recognition-posting month;
4. PIS/COFINS credit claimed on non-creditable input CFOPs.

These floors are part of the scientific result: an agent claim is meaningless unless the strongest deterministic floor is measured.

## Release hygiene

The canonical PDF is `paper/malha.pdf`. The stale duplicate previously kept under `docs/article/` is removed; historical duplicates and large training weights may remain in git history, but new release artifacts should be published through immutable artifact releases rather than committed binaries.

## Reproduce

```bash
uv sync --extra dev
make validate
uv run python scripts/run_v2_ablation.py generate
uv run python scripts/run_v2_ablation.py gate
uv run python scripts/run_v2_ablation.py scripted
uv run python scripts/build_v2_tables.py
```

`make validate` is the exit condition: lint, tests, and the privacy gate.

## Training evidence

The 8B SFT/GRPO section is diagnostic, not confirmatory. Corrected shaped GRPO trains mechanically after harness fixes, but the locked-test policy emits zero model-origin findings in 30/30 episodes, exactly matches SFT priced loss, and fails the pre-registered shape gate. Known training limitations include seed overlap in v1 traces, oracle-telepathy trace synthesis, sequence truncation, eval asymmetry, and simplified local GRPO. See `docs/DECISIONS.md` and the paper limitation section.

## Repository notes

- `paper/malha.pdf` is the current corrected preprint draft.
- `docs/DECISIONS.md` is the experiment decision log; frozen text is not edited.
- `results/v2/` contains canonical v2/v2.1 measurement artifacts.
- Some local training checkpoints and invalid pre-correction GRPO artifacts are intentionally not release artifacts.
- The repository history is large because experiment artifacts and binary training outputs were committed during development; a slim release export is still needed.

## License

Code is Apache-2.0. The paper text is CC BY 4.0 unless otherwise stated.
