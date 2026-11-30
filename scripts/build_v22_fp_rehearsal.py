"""Practice items for the false-positive hand audit: out of the sample, from other worlds.

    uv run python scripts/build_v22_fp_rehearsal.py --pool <scratch>          # write
    uv run python scripts/build_v22_fp_rehearsal.py --pool <scratch> --check  # regenerate and compare
    uv run python scripts/build_v22_fp_rehearsal.py --check                   # offline consistency

Why this exists (docs/DECISIONS.md D078). A reviewer should be able to try the
evidence sheets, the checklist and the decision order before the first verdict
counts. Practising on sampled items would mean reading a claim, forming a view
and judging it later; so the practice items are false positives that are NOT
in the D064 sample and come from worlds (pool, seed) that no sampled item uses.
They are the first N_PRACTICE such items by SHA-256 rank over a fixed seed
string. Their evidence is built by the same functions as the D071 sheets.

The practice sheet has the issued columns only. It has no verdict column, no
verdict is ever recorded for a practice item (`scripts/fp_review.py rehearse`
stores none), and the D064 sample, sheets, key and estimate are not touched:
practice items stay in the population as unsampled members of their strata,
exactly as before.

Blinding. This script opens `fp_population.jsonl` (the D071 evidence builder
does not) and copies eight fields from it: fp_id, pool, seed, world_id, noise,
claimed_class, citations, detail. It reads `sampled` to exclude the sample.
Arm, cell, category and injected classes are not read into any output; a test
checks the outputs for them.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import io
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/build_v22_fp_rehearsal.py"
SCHEMA = "malha-v22-fp-rehearsal-1"
FP_DIR = "results/v22/fp_audit"
OUT_DIR = f"{FP_DIR}/rehearsal"
POPULATION = REPO / FP_DIR / "fp_population.jsonl"
SEED = "malha-v22-fp-rehearsal-1"
N_PRACTICE = 8
COLUMNS = ["audit_order", "fp_id", "pool", "seed", "world_id", "noise", "claimed_class",
           "citations", "detail"]
BANNER = ("> **PRACTICE ITEM.** Not in the audit sample and from a world no sampled item uses. "
          "No verdict is recorded for it, by anyone.")


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


E = _load("build_v22_fp_evidence")


def _cite_text(cits: list[dict]) -> str:      # as build_v22_fp_audit._cite_text
    return "; ".join(f"{c.get('file')}#{c.get('record')}:{c.get('key')}" for c in cits)


def draw() -> tuple[list[dict], dict]:
    """The practice rows (blind columns only) and the description of the draw."""
    sample_rows = E.read_sheet()
    sample_ids = {r["fp_id"] for r in sample_rows}
    sample_worlds = {(r["pool"], r["seed"]) for r in sample_rows}
    pop = [json.loads(x) for x in POPULATION.read_text().splitlines()]
    out_of_sample = [x for x in pop if not x["sampled"] and x["fp_id"] not in sample_ids]
    cand = [x for x in out_of_sample if (x["pool"], x["seed"]) not in sample_worlds]
    cand.sort(key=lambda x: hashlib.sha256(f"{SEED}|{x['fp_id']}".encode()).hexdigest())
    rows = [{"audit_order": n, "fp_id": x["fp_id"], "pool": x["pool"], "seed": x["seed"],
             "world_id": x["world_id"], "noise": x["noise"], "claimed_class": x["claimed_class"],
             "citations": _cite_text(x["citations"]), "detail": x["detail"]}
            for n, x in enumerate(cand[:N_PRACTICE], 1)]
    return rows, {"seed": SEED, "n_practice": len(rows), "n_population": len(pop),
                  "n_out_of_sample": len(out_of_sample),
                  "n_out_of_sample_in_worlds_no_sampled_item_uses": len(cand),
                  "rule": ("out of the D064 sample, world (pool, seed) used by no sampled item, "
                           f"first {N_PRACTICE} by SHA-256 of seed string and fp_id")}


def sheet_csv(rows: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=COLUMNS, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()


def practice_md(e: dict, row: dict, defs: dict) -> str:
    md = E.sheet_md(e, row, defs).replace("# Evidence sheet", "# Practice evidence sheet", 1)
    md = md.replace(f"Written by `{E.SCRIPT}`", f"Written by `{SCRIPT}`", 1)
    head, sep, rest = md.partition("\n\n")
    lines = [x for x in rest.split("\n") if not x.startswith("- Enter the verdict")]
    return (head + sep + BANNER + "\n\n" + "\n".join(lines)).replace(
        "## Before you enter a verdict", "## Before you would decide (practice: no verdict)")


def build(pool: Path, workers: int = 2) -> dict[str, str]:
    rows, design = draw()
    worlds = E.ensure_worlds(pool, E.worlds_needed(rows), workers)
    defs = E.class_definitions()
    evs = []
    for row in rows:
        k = (row["pool"], row["noise"], row["seed"])
        h = worlds["world_hashes"][f"{row['pool']}/{row['noise']}/seed{row['seed']}"]
        evs.append(E.evidence_for(E.World(E.world_dir(pool, *k)), row, h))
    files = {f"{OUT_DIR}/sheet_rehearsal.csv": sheet_csv(rows),
             f"{OUT_DIR}/evidence.jsonl": "".join(
                 json.dumps(e, sort_keys=True, ensure_ascii=False) + "\n" for e in evs)}
    for e, row in zip(evs, rows, strict=True):
        files[f"{OUT_DIR}/sheets/{E.sheet_name(e)}"] = practice_md(e, row, defs)
    files[f"{OUT_DIR}/REHEARSAL_MANIFEST.json"] = json.dumps({
        "schema": SCHEMA, "generated_by": SCRIPT, "status": "post_hoc",
        "evidential_status": ("practice material; holds no verdict, is not part of the audit "
                              "sample and supports no statement about any arm"),
        "design": design,
        "inputs": {f"{FP_DIR}/fp_population.jsonl": E.sha256_file(POPULATION),
                   f"{FP_DIR}/sheets/sheet_primary.csv": E.sha256_file(E.SHEET)},
        "fields_copied_from_the_population": COLUMNS[1:],
        "not_copied": ["arm", "cell", "category", "episode", "injected_classes_in_world",
                       "texture_kinds", "prepass_arm", "recurs_in_other_agent_cells"],
        "tesseract_version": worlds["tesseract_version"],
        "world_hashes": worlds["world_hashes"],
        "n_items": len(evs),
        "n_items_citing_a_scan": sum(e["checks"]["scan_cited"] for e in evs),
        "n_items_without_claim_text": sum(not e["claim_has_text"] for e in evs),
        "by_noise": {n: sum(e["noise"] == n for e in evs)
                     for n in sorted({e["noise"] for e in evs})},
    }, indent=1, sort_keys=True) + "\n"
    return files


def check_offline() -> list[str]:
    errs = []
    root = REPO / OUT_DIR
    rows, design = draw()
    try:
        sheet = (root / "sheet_rehearsal.csv").read_text()
        evs = [json.loads(x) for x in (root / "evidence.jsonl").read_text().splitlines()]
        man = json.loads((root / "REHEARSAL_MANIFEST.json").read_text())
    except FileNotFoundError as ex:
        return [f"missing {ex.filename}"]
    if sheet != sheet_csv(rows):
        errs.append("sheet_rehearsal.csv is not the draw this script makes now")
    if man["design"] != design:
        errs.append("the manifest's design is not the draw this script makes now")
    if [e["fp_id"] for e in evs] != [r["fp_id"] for r in rows]:
        errs.append("evidence.jsonl and the practice sheet differ in items or order")
    for e, r in zip(evs, rows, strict=False):
        want = hashlib.sha256(
            f"{r['claimed_class']}|{r['citations']}|{r['detail']}".encode()).hexdigest()
        if e["claim_sha256"] != want:
            errs.append(f"{e['fp_id']}: claim changed since the evidence was built")
        if not (root / "sheets" / E.sheet_name(e)).is_file():
            errs.append(f"{e['fp_id']}: sheet file missing")
    sample = E.read_sheet()
    if {r["fp_id"] for r in rows} & {r["fp_id"] for r in sample}:
        errs.append("a practice item is in the audit sample")
    if {(r["pool"], r["seed"]) for r in rows} & {(r["pool"], r["seed"]) for r in sample}:
        errs.append("a practice item shares a world with the audit sample")
    for name, sl in E.POOL_SLICE.items():
        committed = json.loads((E.COMMITTED_POOL / sl / "POOL_MANIFEST.json").read_text())
        for k, h in man["world_hashes"].items():
            p, noise, seed = k.split("/")
            if p == name and committed["world_hashes"].get(f"{noise}/{seed}") != h:
                errs.append(f"{k}: recorded world hash is not the committed one")
    return errs


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--pool", help="scratch directory for the regenerated worlds (kept)")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    if a.check and not a.pool:
        errs = check_offline()
        for e in errs:
            print(f"rehearsal: {e}")
        print("fp rehearsal set (offline): " + ("FAIL" if errs else "ok"))
        return 1 if errs else 0
    if not a.pool:
        ap.error("--pool <scratch> is needed to build (the worlds are regenerated there)")
    files = build(Path(a.pool), a.workers)
    root = REPO / OUT_DIR
    stale = [p for p, t in files.items() if not (REPO / p).is_file() or (REPO / p).read_text() != t]
    stray = sorted(str(p.relative_to(REPO)) for p in (root / "sheets").glob("*.md")
                   if str(p.relative_to(REPO)) not in files) if root.is_dir() else []
    if a.check:
        for p in stale + stray:
            print(f"stale: {p}")
        print("fp rehearsal set (regenerated): " + ("FAIL" if stale or stray else "ok"))
        return 1 if stale or stray else 0
    for p in stray:
        (REPO / p).unlink()
    for p, t in files.items():
        (REPO / p).parent.mkdir(parents=True, exist_ok=True)
        (REPO / p).write_text(t)
    print(f"wrote {len(files)} files ({len(stale)} changed) under {OUT_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
