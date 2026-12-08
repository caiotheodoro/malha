<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/caiotheodoro/malha/main/docs/assets/mark-dark.svg">
    <img src="https://raw.githubusercontent.com/caiotheodoro/malha/main/docs/assets/mark-light.svg" alt="" width="107" height="72" align="absmiddle">
  </picture>
  &nbsp;malha
</h1>

<p align="center"><strong>Prices an accounting agent's audit in statutory fines, not pass/fail.</strong><br>
Expected loss per world across three scan-noise regimes: R$108 to R$4,937 for the strongest deterministic floor, R$5,699 to R$6,447 for the best agent measured.</p>

<p align="center">
  <a href="https://github.com/caiotheodoro/malha/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-666660?style=flat-square&labelColor=111111" alt="license Apache-2.0"></a>
  <img src="https://img.shields.io/badge/python-3.12%2B-666660?style=flat-square&labelColor=111111" alt="python 3.12 or newer">
  <a href="https://github.com/caiotheodoro/malha/blob/main/paper/malha.pdf"><img src="https://img.shields.io/badge/paper-preprint%20draft-666660?style=flat-square&labelColor=111111" alt="paper: preprint draft"></a>
</p>

<p align="center"><a href="#reproduce"><strong>Reproduce</strong></a> · <a href="#current-corrected-result">Result</a> · <a href="#what-is-measured">What is measured</a> · <a href="#deterministic-floors-matter">Floors</a> · <a href="#training-evidence">Training evidence</a> · <a href="https://github.com/caiotheodoro/malha/blob/main/paper/malha.pdf">Paper</a></p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/caiotheodoro/malha/main/docs/assets/hero-dark.svg">
    <img src="https://raw.githubusercontent.com/caiotheodoro/malha/main/docs/assets/hero-light.svg" alt="Three labelled rows. Defects: seven dots of different sizes. Audit: a band of diagonal net whose mesh doubles twice from left to right. Fines: six of the dots, fallen through the openings above them, in ink at the same sizes. The seventh is caught, in green, on the finest mesh. A drawing, not data." width="880">
  </picture>
</p>

**A SPED-native, loss-priced audit environment for accounting agents.** `malha` generates a synthetic Brazilian company's fiscal year, injects defects, exposes statutory ECD/EFD-Contribuições artifacts and scan evidence, and prices audit quality in expected statutory loss rather than pass/fail.

The name is the adversary: *cair na malha fina* is to be caught by the Receita Federal's cross-validation. The project asks a narrower question than “can an LLM do accounting?”: **what money does an agent lose or save relative to deterministic verification floors?**

In plain terms: a world is one synthetic company's fiscal year, written in the filing formats Brazilian companies submit to the Receita Federal. An auditor, agent or program, reads the filings and the scans and reports findings. Its score is the expected loss in reais: the statutory exposure of every defect it missed, plus a rework cost for every false finding.

## Current corrected result

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/caiotheodoro/malha/main/docs/assets/fig-floors-dark.svg">
    <img src="https://raw.githubusercontent.com/caiotheodoro/malha/main/docs/assets/fig-floors-light.svg" alt="Line chart over clean, mild and noisy scans, one line per arm. The strongest floor is the lowest line in every regime and rises toward the agent's line as noise grows. The table below carries the same numbers." width="880">
  </picture>
</p>

<p align="center"><sub>Mean expected loss per world in R$, grid <code>neutral_r250</code> of <code>results/v2/analysis.json</code>. The strongest floor is below the best agent in every regime; on noisy scans the paired interval of the difference crosses zero. Regenerate with <code>python scripts/make_readme_figure.py</code>.</sub></p>

| Arm | clean | mild scan | noisy scan |
|---|---:|---:|---:|
| `malha_rules` | 15,719 | 15,719 | 15,719 |
| `ocr_rules` | 6,241 | 7,991 | 11,070 |
| `agent_v2_vlm+glm-flash` | 5,699 | 6,447 | 5,986 |
| `ocr_rules_book4` | 108 | 1,858 | 4,937 |

The current v2.1 evidence does **not** show agents beating strong deterministic automation. It shows that architecture and modality close much of the gap:

- moving `malha_rules` into a mandatory pre-pass, adding a read-only SQL index, a fail-closed Trust Ledger, and real scan pixels substantially improves hybrid agents;
- `agent_v2_vlm+glm-flash` beats the original `malha_rules` floor across clean/mild/noisy scan regimes and beats the naive Tesseract-regex `ocr_rules` floor decisively on noisy scans;
- the corrected `ocr_rules_book4` floor — four auditor checks implemented only over agent-visible artifacts — prices at **R$108 / R$1,858 / R$4,937** across clean/mild/noisy versus **R$5,699 / R$6,447 / R$5,986** for the best pixel-vision agent;
- therefore the honest headline is **gap closure, not deterministic-floor reversal**.

The pre-D042 v1 filesystem exposed `world.json`, including defect-class metadata. Those legacy v1 rows remain exploratory measurement history. A completed post-D042 leak-free `agent_v1_postd042+glm-flash` rerun (90/90 clean episodes) prices the legacy surface at **R$35,155/world** versus **R$5,699** for `agent_v2_vlm+glm-flash` (v1-minus-v2 **+R$29,456 [+22,907, +36,019]**). Audited v2 `agent_v2_*` trajectories did not read `world.json`; the patched environment now hides and blocks it, with regression tests.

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

## Training evidence

The 8B SFT/GRPO section is diagnostic, not confirmatory. Corrected shaped GRPO trains mechanically after harness fixes, but the locked-test policy emits zero model-origin findings in 30/30 episodes, exactly matches SFT priced loss, and fails the pre-registered shape gate. Known training limitations include seed overlap in v1 traces, oracle-telepathy trace synthesis, sequence truncation, eval asymmetry, and simplified local GRPO. See `docs/DECISIONS.md` and the paper limitation section.

## Release hygiene

The canonical PDF is `paper/malha.pdf`. The stale duplicate previously kept under `docs/article/` is removed; historical duplicates and large training weights may remain in git history, but new release artifacts should be published through immutable artifact releases rather than committed binaries.

## Repository notes

- `paper/malha.pdf` is the current corrected preprint draft.
- `docs/DECISIONS.md` is the experiment decision log; frozen text is not edited.
- `results/v2/` contains canonical v2/v2.1 measurement artifacts.
- Some local training checkpoints and invalid pre-correction GRPO artifacts are intentionally not release artifacts.
- The repository history is large because experiment artifacts and binary training outputs were committed during development; a slim release export is still needed.

## Citation

If you use this work, cite the paper, *Priced, not passed: what accounting agents actually lose in a SPED-native audit environment*. The entry is in [`CITATION.cff`](https://github.com/caiotheodoro/malha/blob/main/CITATION.cff).

## License

Code is Apache-2.0. The paper text is CC BY 4.0 unless otherwise stated.
