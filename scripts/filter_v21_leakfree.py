"""Curate the post-D042 leak-free agent_v1 rerun for analysis.

Drops provider/error rows, renames the measurement arm so pre-D042 leak-contaminated
rows can never be averaged with post-D042 rows, and refuses incomplete coverage.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default="results/v2/episodes_v21_leakfree.jsonl")
    ap.add_argument("--out", default="results/v2/episodes_v21_leakfree_curated.jsonl")
    ap.add_argument("--expected", type=int, default=90)
    args = ap.parse_args()

    raw = Path(args.raw)
    rows = [json.loads(ln) for ln in raw.read_text().splitlines() if ln.strip()]
    good = [r for r in rows if not r.get("error")]
    for r in good:
        if r.get("arm") == "agent_v1+glm-flash":
            r["arm"] = "agent_v1_postd042+glm-flash"
        r["measurement_note"] = "post-D042 leak-free v1 filesystem"

    if len(good) != args.expected:
        raise SystemExit(f"incomplete curated rerun: {len(good)}/{args.expected} good rows")
    bad = [r for r in good if r.get("noise") != "clean"
           or "findings" not in r or "defects" not in r or "receita_bruta" not in r]
    if bad:
        raise SystemExit(f"malformed curated rows: {len(bad)}")
    coverage = Counter((r["seed"], r["episode"]) for r in good)
    if len(coverage) != args.expected or any(n != 1 for n in coverage.values()):
        raise SystemExit("curated rows are not exactly one row per seed/episode cell")

    out = Path(args.out)
    out.write_text("".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in good))
    print(f"wrote {len(good)} curated rows to {out}; dropped {len(rows)-len(good)} error rows")


if __name__ == "__main__":
    main()
