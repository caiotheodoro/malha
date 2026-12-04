---
title: "Priced, not passed: what accounting agents actually lose"
date: 2026-11-29
description: Corrected summary of malha, a SPED-native accounting audit environment priced in statutory expected loss. The v2.1 readings are on the legacy pool; the v2.2 rerun is exploratory.
---

# Priced, not passed: corrected summary (v2.1 legacy pool, v2.2 exploratory rerun)

`malha` generates a synthetic Brazilian company's fiscal year, injects audit defects, exposes statutory ECD/EFD-Contribuições artifacts plus scan evidence, and prices an audit in expected statutory loss. The central question is not whether an agent passes a task; it is how much money the agent loses relative to deterministic verification.

## Corrected headline

No part of this summary is a confirmatory result. The v2.1 architecture result is real but narrower than the earlier draft, and it is a reading of the legacy pool: deterministic-first hybrid agents improve substantially when `malha_rules` becomes a mandatory pre-pass, SQL replaces pagination, findings fail closed against a hash-chained Trust Ledger, and scan pixels are available. The best pixel-vision arm, `agent_v2_vlm+glm-flash`, beats the original `malha_rules` floor across clean/mild/noisy regimes. On that legacy pool it also beat that naive floor decisively on noisy scans, the naive floor being the Tesseract-regex `ocr_rules`; that reading did not replicate on the regenerated v2.2 pool and is withdrawn as a general claim (see "Scan modality").

The stronger deterministic floor changes the bottom line. `ocr_rules_book4` adds four auditor checks over visible artifacts: personal-expense narration, December transitory-account parking, document-versus-recognition-month cutoff, and PIS/COFINS credit on non-creditable input CFOPs. It prices at R$108/R$1,858/R$4,937 across clean/mild/noisy versus R$5,699/R$6,447/R$5,986 for the best agent. Those are means. The paired floor-minus-agent contrast is -5,591 [-8,453, -3,025] on clean, -4,589 [-7,360, -2,165] on mild and -1,048 [-5,437, +3,582] on noisy scans: the floor is decisively lower-loss on clean and mild scans and only numerically lower on noisy ones, so its lead is resolved on clean and mild scans and not resolved on noisy scans.

Therefore the corrected claim is **gap closure, not deterministic-floor reversal**. malha does not yet show agents beating strong deterministic automation; it measures how much architecture, modality, and evidence discipline close that gap.

## Leak correction

Before D042, the v1 filesystem exposed `world.json`, including defect-class metadata, so pre-patch v1 rows are exploratory measurement history. The completed post-patch leak-free `agent_v1_postd042+glm-flash` rerun (90/90 clean episodes) prices the legacy surface at R$35,155/world versus R$5,699 for `agent_v2_vlm+glm-flash` (v1-minus-v2 +R$29,456 [+22,907, +36,019]). Audited v2 `agent_v2_*` trajectories did not read `world.json`, and the patched environment now hides and blocks it with regression tests.

## Scan modality

On the legacy locked pool the naive OCR floor degraded sharply under physical scan noise, the pixel-vision agent beat that naive floor on noisy scans, and a same-model fixed-text versus pixel-vision contrast favoured pixels. Neither pixel reading replicated on the regenerated v2.2 pool, whose scan inventory no longer depends on the defects: both point estimates changed sign and both intervals include zero. Those two readings are retracted as general claims; the legacy numbers stay in the paper as measurements on that pool (paper section "v2.2", replication table).

## v2.2: exploratory

A third registration (`prereg-v3`) regenerated the worlds and added transcription floors and a rules-plus-agent hybrid. Its oracle guard failed, so nothing on the new pool is confirmatory, although every registered cell was eventually run in full. Within that limit: the hybrid is cheaper than the raw-OCR strong floor on the mean but dearer in most worlds, because it adds many false positives for each extra catch, and the result turns on the assumed price of a false positive. Deskewing before OCR, or using the vision model once per page as a transcriber in front of the same rules, is lower-loss than the hybrid. The one hypothesis about evidence the rules were not written against (a 30-world slice with reworded defects, clean scans) is supported as registered: the text agent is cheaper than every frozen floor there, while flagging many more false positives. Split by class, it is not a result about wording. The whole margin, on the mean, is one class whose rewording is a delivery-stamp date format that the rules' pattern does not parse; on the three classes whose meaning was reworded the agent finds fewer than half of the defects, and with the date-format class set aside (a post hoc reading) it is not cheaper than the floor. The same holds when the floor is given a parser for that date format and rerun, also post hoc: the registered direction is then not resolved. That split is of the mean, and it is not a finding that the wording did nothing to the floor: the rewording also took the frozen floor from finding every defect of the three semantically reworded classes to finding none. Credited with the recall it had on those classes under the original wording, an assumed reference level and not an arm that ran, the frozen floor leaves the same margin unresolved with the date stamp as it ran; with the date parser as well, the contrast reads against the agent (post hoc, `results/v22_h5_interaction/SUMMARY.md`). No rule repaired for the new wording exists in the tree, and whether the agent has an advantage over one is not measured. A rule written against the new wording would recover all of those defects. The numbers are in `results/v22/SUMMARY.md` and the generated tables of the paper.

## 8B training

Current qwen3-8b SFT/GRPO evidence is diagnostic only. Corrected shaped GRPO trains mechanically, but the locked-test policy emits zero model-origin findings in 30/30 episodes, exactly matches SFT priced loss, and fails the pre-registered shape gate. Seed overlap, oracle-assisted trace construction, truncation, evaluation asymmetry, and simplified local GRPO prevent a stronger conclusion.

## What remains

The leak-free `agent_v1` rerun and the same-model `agent_v2_fixed+glm-flash` control (90/90 episodes in each of clean, mild and noisy; D052) are complete and integrated. The scan pool has been regenerated defect-independently under the corrected renderer (v2.2), but its registered rerun is exploratory. Still owed: a new pool under a new registration with an oracle that passes its guard, a confirmatory test that isolates semantic wording from surface formats with the remaining agent cells on that slice, a non-flash model arm, a hand audit of agent false positives, and a human accountant baseline. The operational lesson, restated after v2.2: never replace deterministic verification with an LLM, repair the reading step before adding an auditor loop when physical documents degrade, and never claim agent capability against a floor that has not been maximized. Where the rules' vocabulary stops covering the evidence, the agent is worth measuring again.
