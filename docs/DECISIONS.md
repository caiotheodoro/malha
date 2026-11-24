# DECISIONS — append-only

Format: **Dxxx — date — decision / rationale / evidence / alternatives rejected /
reversal clause.**

---

**D001 — 2026-11-23 — Name: `malha`.**
The Receita's cross-validation net turned into a training ground. Names the
adversary, is one word, is Brazilian, fits the single-word-instrument
convention. Alternatives rejected: `partida` (mechanism, weaker frame),
`balancete` (artifact, narrower), `apuracao` (outcome, ambiguous).
Reversal: rename before first public push only; after that, never.

**D002 — 2026-11-23 — Lead task mode: `auditoria`.**
Cleanest oracle, well-defined trivial floors, direct descendant of the
assay/proctor pattern; fastest path to a priced number. `escrituracao` and
`retificacao` ship later on the same worlds. Alternatives rejected:
escrituracao-first (novel vs FinBalance but months of doc→entry semantics
before a result); all-three-parallel (violates vertical-slice discipline).
Reversal: none needed — ordering only.

**D003 — 2026-11-23 — v1 scope: ECD + EFD-Contribuições, lucro_real only.**
Both federal RFB, same penalty law (Lei 8.218 art. 12), PIS/COFINS credit
chains are the highest-value real audit target, and cross-filing consistency
is already the malha mechanism. Rejected: ECD-only (loses the cross-obligation
novelty); +EFD-ICMS (state rules triple spec surface); +e-Social (later).
Reversal: additive only — scope can grow, never shrink silently.

**D004 — 2026-11-23 — Trained candidate on Tinker / Inkling-2-Mini; arms = deepseek + gemini + local qwen3-8b.**
User decision. Inkling-2-Mini (26B MoE, Apache-2.0, agent/tool-use oriented)
trains via Thinking Machines' Tinker LoRA/RL API — replaces the AWS lane from
the plumb precedent; VMs orchestrate, never train. Rejected: frontier-API-only
(weaker trained-story), open-weights-only (weak comparison row), Anthropic
(no arm). Fallback: `Qwen3-8B` if the Tinker gate fails — trigger documented
in HANDOFF Q1. Reversal: a DECISIONS entry + evidence if Inkling proves
unusable for RL.

**D005 — 2026-11-24 — Repo private until first priced results.**
Matches the published-repo pattern: open at the floors table, not before.
Reversal: none.

**D006 — 2026-11-24 — Spec tables seeded from `sped-br/python-sped` encodings, not camelot re-extraction.**
The vendored `registros.py` files encode the official leiaute field orders
and are machine-readable now; re-extracting from the Guia Prático PDFs is
duplicate work deferred to the verification task in `data/spec/EXTRACTION.md`.
Rejected: hand-transcription (unverifiable), akretion extractor (correct
approach but heavier; may still run as the cross-check). Reversal: if the
cross-check shows drift >0 on any v1 record, the affected record is corrected
and GEN_VERSION bumps — the test pool rotates.
