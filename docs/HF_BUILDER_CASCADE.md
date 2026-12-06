# Hugging Face builder regeneration cascade (generated)

Written by `scripts/hf_builder_cascade.py run` from `results/release/hf_builder_cascade.json`; do not edit by hand.
Post hoc engineering evidence (D268). It concerns release-proof regeneration only: no
episode, score or registered quantity is involved. Nothing was uploaded or submitted.

## Fixed point

Fixed point reached: **yes**. Manual hash edits: 0.

## Dependency graph and initial state

| node | upstream artifact dependencies | initially dirty because | regeneration command |
|---|---|---|---|
| `cross_gzip` | none | the real package measurement is not of the committed index's source commit | `python scripts/hf_cross_gzip.py measure --jobs 1` |
| `offline_proof` | `cross_gzip` | a pinned builder changed; the real package measurement is not of the committed index's source commit; downstream of `cross_gzip`, which is being regenerated | `python scripts/hf_offline_proof.py measure --jobs 2` |

## Actions

| pass | node | command | exit |
|---|---|---|---|
| 1 | `cross_gzip` | `python scripts/hf_cross_gzip.py measure --jobs 1` | 0 |
| 1 | `offline_proof` | `python scripts/hf_offline_proof.py measure --jobs 2` | 0 |

## Boundary

This cascade covers the cross-gzip receipt and the offline-proof receipt. It does not refresh
the release indexes, paper or arXiv evidence, CI receipts, or the wave-closing ledger, and it does
not weaken those gates. The fixed-point claim is the final scan recorded in the JSON receipt;
the artifact-specific measurement receipts remain the evidence for the artifacts themselves.
