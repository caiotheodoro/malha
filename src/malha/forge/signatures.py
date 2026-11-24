"""Task signatures and split helpers (CONTRACTS §splits).

signature = SHA-256 over sorted ground-truth fields. Pools are
signature-disjoint; a MinHash-style near-dup probe guards texture reuse.
"""

from __future__ import annotations

import hashlib
import json


def world_signature(truth_fields: dict) -> str:
    """SHA-256 over the canonical serialization of sorted ground-truth fields."""
    canon = json.dumps(truth_fields, sort_keys=True, default=str, ensure_ascii=False)
    return hashlib.sha256(canon.encode()).hexdigest()


def shingles(text: str, n: int = 8) -> set[str]:
    toks = text.split()
    return {" ".join(toks[i:i + n]) for i in range(max(1, len(toks) - n + 1))}


def jaccard(a: set, b: set) -> float:
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def split_pools(signatures: list[str], n_pools: int = 3) -> list[list[str]]:
    """Deterministic round-robin split by signature order — disjoint by
    construction since signatures are unique per world."""
    pools: list[list[str]] = [[] for _ in range(n_pools)]
    for i, sig in enumerate(sorted(signatures)):
        pools[i % n_pools].append(sig)
    return pools
