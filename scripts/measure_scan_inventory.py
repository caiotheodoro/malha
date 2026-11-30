"""Measure the locked-pool scan-inventory shape confound from committed worlds."""
from __future__ import annotations

import json
import statistics
from collections import Counter
from pathlib import Path

POOL = Path("results/v2/pool")
OUT = Path("results/v2/scan_inventory_shape.json")
NOISES = ["clean", "mild_scan", "noisy_scan"]


def main() -> None:
    result = {}
    for noise in NOISES:
        rows = []
        for d in sorted((POOL / noise).glob("seed*")):
            defects = json.loads((d / "defects.json").read_text())
            n_scan_defects = sum(1 for x in defects if x["defect_class"].startswith("scan_"))
            rows.append({
                "seed": int(d.name.removeprefix("seed")),
                "visible_scan_count": len(list((d / "docs" / "scans").glob("*.png"))),
                "scan_defect_count": n_scan_defects,
            })
        by_count = {}
        for k in sorted({r["scan_defect_count"] for r in rows}):
            vals = [r["visible_scan_count"] for r in rows if r["scan_defect_count"] == k]
            by_count[str(k)] = {"n_worlds": len(vals), "mean_visible_scans": statistics.mean(vals)}
        counts = [r["visible_scan_count"] for r in rows]
        result[noise] = {
            "n_worlds": len(rows),
            "mean_visible_scans": statistics.mean(counts),
            "min_visible_scans": min(counts),
            "max_visible_scans": max(counts),
            "visible_scan_count_distribution": dict(sorted(Counter(counts).items())),
            "by_scan_defect_count": by_count,
            "worlds": rows,
        }
    OUT.write_text(json.dumps(result, indent=1))
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
