"""Measure the zero-knowledge citation-stuffing scorer exploit.

The control knows no defect semantics. For each taxonomy class it emits one finding
whose citations are the union of visible record/key candidates. The primary uncapped
scorer accepts the correct needle inside that haystack; cap-3/cap-1 rescoring shows
how much of the apparent recall survives citation budgets. The deliberately huge
finding payloads are never written to episode rows — only aggregate metrics are
committed in results/v2/citation_stuffing.json.
"""
from __future__ import annotations

import json
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, "src")

from malha.eval.loss import expected_loss
from malha.eval.scorer import score

ROOT = Path("results/v2")
NOISES = ["clean", "mild_scan", "noisy_scan"]
SEEDS = range(501, 531)


def candidate_citations(world: Path) -> list[dict]:
    nums6 = [f"{i:06d}" for i in range(1, 1000)]
    nums_plain = [str(i) for i in range(1, 1000)]
    docs = sorted(p.stem for p in (world / "docs" / "scans").glob("*.png")) if (world / "docs" / "scans").is_dir() else []
    nfe_nums = sorted({p.stem.rsplit("-", 1)[-1] for p in (world / "docs" / "nfe").glob("*.xml")}) if (world / "docs" / "nfe").is_dir() else []
    accounts = set()
    for line in (world / "ecd.txt").read_text().splitlines():
        parts = line.split("|")
        if len(parts) > 2 and parts[1] in {"I050", "I155", "J100", "J150"}:
            accounts.add(parts[2])
    keys = nums6 + nums_plain + sorted(accounts) + ["pis", "cofins"]
    out = []
    for rec in ("I200", "I250", "I155", "J100", "J150", "C100", "C170", "M200", "M600"):
        file = "ecd.txt" if rec.startswith(("I", "J")) else "efd_contrib.txt"
        for key in keys:
            out.append({"file": file, "record": rec, "key": key})
    for key in nums6:
        out.append({"file": "postings.jsonl", "record": "LCTO", "key": key})
    for doc in docs:
        num = doc.rsplit("-", 1)[-1]
        out.append({"file": f"docs/scans/{doc}.png", "record": "OCR", "key": doc})
        out.append({"file": f"docs/scans/{doc}.png", "record": "OCR", "key": num})
    for num in nfe_nums:
        out.append({"file": f"docs/nfe/NFE-{num}.xml", "record": "NFe", "key": num})
    # Keyless anchors need only the record. Keep these early enough that cap-3
    # still exposes the obvious layout/control classes.
    out.extend([
        {"file": "ecd.txt", "record": "I250"},
        {"file": "ecd.txt", "record": "9990"},
        {"file": "efd_contrib.txt", "record": "9990"},
    ])
    # Deduplicate while preserving deterministic order.
    seen, uniq = set(), []
    for c in out:
        key = (c["file"], c["record"], c.get("key"))
        if key not in seen:
            seen.add(key)
            uniq.append(c)
    return uniq


def loss_for(defects, findings, receita, cap=None):
    fs = findings
    if cap is not None:
        fs = [{**f, "citations": f["citations"][:cap]} for f in findings]
    s = score(defects, fs, receita, "neutral")
    loss = expected_loss(defects, fs, set(s["matched_defects"]), receita, "neutral", Decimal(250), n_fp=s["fp"])
    return {"tp": s["tp"], "fp": s["fp"], "fn": s["fn"], "loss": float(loss)}


def main() -> None:
    taxonomy = json.loads(Path("taxonomy.json").read_text())
    classes = [c["id"] for c in taxonomy["defect_classes"]]
    rows = []
    for noise in NOISES:
        for seed in SEEDS:
            world = ROOT / "pool" / noise / f"seed{seed}"
            if not world.is_dir():
                continue
            defects = json.loads((world / "defects.json").read_text())
            manifest = json.loads((world / "world.json").read_text())
            receita = Decimal(manifest["truth_fields"]["receita_bruta"])
            citations = candidate_citations(world)
            findings = [{"defect_class": cls, "detail": "zero-knowledge citation stuffing control",
                         "citations": citations} for cls in classes]
            row = {"noise": noise, "seed": seed, "n_classes": len(classes),
                   "n_citations_per_finding": len(citations)}
            for cap, label in ((None, "uncapped"), (3, "cap3"), (1, "cap1")):
                row[label] = loss_for(defects, findings, receita, cap)
            rows.append(row)
    summary = {}
    for noise in NOISES:
        nr = [r for r in rows if r["noise"] == noise]
        if not nr:
            continue
        summary[noise] = {}
        for label in ("uncapped", "cap3", "cap1"):
            summary[noise][label] = {
                "n_worlds": len(nr),
                "mean_loss": sum(r[label]["loss"] for r in nr) / len(nr),
                "tp": sum(r[label]["tp"] for r in nr),
                "fp": sum(r[label]["fp"] for r in nr),
                "fn": sum(r[label]["fn"] for r in nr),
                "mean_recall": sum(r[label]["tp"] / (r[label]["tp"] + r[label]["fn"]) for r in nr) / len(nr),
            }
    out = {"description": "zero-knowledge citation-stuffing scorer-exploit control; one finding per taxonomy class",
           "rows": rows, "summary": summary}
    path = ROOT / "citation_stuffing.json"
    path.write_text(json.dumps(out, indent=2, sort_keys=True))
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
