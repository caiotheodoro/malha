---
title: "Priced, not passed: what accounting agents actually lose"
date: 2026-11-29
description: Corrected v2.1 summary of malha, a SPED-native accounting audit environment priced in statutory expected loss.
---

# Priced, not passed: corrected v2.1 summary

`malha` generates a synthetic Brazilian company's fiscal year, injects audit defects, exposes statutory ECD/EFD-Contribuições artifacts plus scan evidence, and prices an audit in expected statutory loss. The central question is not whether an agent passes a task; it is how much money the agent loses relative to deterministic verification.

## Corrected headline

The v2.1 architecture result is real but narrower than the earlier draft: deterministic-first hybrid agents improve substantially when `malha_rules` becomes a mandatory pre-pass, SQL replaces pagination, findings fail closed against a hash-chained Trust Ledger, and scan pixels are available. The best pixel-vision arm, `agent_v2_vlm+glm-flash`, beats the original `malha_rules` floor across clean/mild/noisy regimes and beats the naive Tesseract-regex `ocr_rules` floor decisively on noisy scans.

The stronger deterministic floor changes the bottom line. `ocr_rules_book4` adds four auditor checks over visible artifacts: personal-expense narration, December transitory-account parking, document-versus-recognition-month cutoff, and PIS/COFINS credit on non-creditable input CFOPs. It prices at R$108/R$1,858/R$4,937 across clean/mild/noisy versus R$5,699/R$6,447/R$5,986 for the best agent. It is decisively lower-loss on clean and mild scans and numerically lower on noisy scans.

Therefore the corrected claim is **gap closure, not deterministic-floor reversal**. malha does not yet show agents beating strong deterministic automation; it measures how much architecture, modality, and evidence discipline close that gap.

## Leak correction

Before D042, the v1 filesystem exposed `world.json`, including defect-class metadata, so pre-patch v1 rows are exploratory measurement history. The completed post-patch leak-free `agent_v1_postd042+glm-flash` rerun (90/90 clean episodes) prices the legacy surface at R$35,155/world versus R$5,699 for `agent_v2_vlm+glm-flash` (v1-minus-v2 +R$29,456 [+22,907, +36,019]). Audited v2 `agent_v2_*` trajectories did not read `world.json`, and the patched environment now hides and blocks it with regression tests.

## Scan modality

The naive OCR floor degrades sharply under physical scan noise. Pixel vision is much more robust and beats that naive floor on noisy scans. The same-model fixed-text versus pixel-vision contrast is evidence for the value of pixels, but it does not overcome the stronger book4 floor.

## 8B training

Current qwen3-8b SFT/GRPO evidence is diagnostic only. Corrected shaped GRPO trains mechanically, but the locked-test policy emits zero model-origin findings in 30/30 episodes, exactly matches SFT priced loss, and fails the pre-registered shape gate. Seed overlap, oracle-assisted trace construction, truncation, evaluation asymmetry, and simplified local GRPO prevent a stronger conclusion.

## What remains

Before arXiv submission: the leak-free `agent_v1` rerun is complete and integrated; remaining optional strengthening includes the missing same-model GLM clean/mild control cells, a slim source-artifact export, and eventual defect-independent scan-pool regeneration. The operational lesson survives: never replace deterministic verification with an LLM, never stop at text-only OCR when physical documents degrade, and never claim agent capability against a floor that has not been maximized.
