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

Before D042, the v1 filesystem exposed `world.json`, including defect-class metadata. Legacy v1 and `agent_v1` rows are exploratory. Audited v2 `agent_v2_*` trajectories did not read that file, and the patched environment now hides and blocks it with regression tests. A post-patch leak-free `agent_v1` rerun is required before the v1/v2 surface contrast can be used confirmatory.

## Scan modality

The naive OCR floor degrades sharply under physical scan noise. Pixel vision is much more robust and beats that naive floor on noisy scans. The same-model fixed-text versus pixel-vision contrast is evidence for the value of pixels, but it does not overcome the stronger book4 floor.

## 8B training

Current qwen3-8b SFT/GRPO evidence is diagnostic only. Corrected shaped GRPO trains mechanically, but the locked-test policy emits zero model-origin findings in 30/30 episodes, exactly matches SFT priced loss, and fails the pre-registered shape gate. Seed overlap, oracle-assisted trace construction, truncation, evaluation asymmetry, and simplified local GRPO prevent a stronger conclusion.

## What remains

Before arXiv submission: finish the leak-free `agent_v1` rerun and missing same-model GLM control cells, regenerate every table from artifacts, validate strict-citation sensitivity, compile the PDF, and archive a slim reproducible release. The operational lesson survives: never replace deterministic verification with an LLM, never stop at text-only OCR when physical documents degrade, and never claim agent capability against a floor that has not been maximized.
