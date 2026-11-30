"""gen_version=2.2 pools: deterministic design + generation + inventory check.

Three subcommands, in the order they are meant to run:

  design    Write the stratified defect assignment for both pools to
            results/v22/design/. Pure arithmetic over seed numbers and string-
            seeded shuffles — builds NO world, touches no pool seed's economy.
  generate  Emit the worlds of one slice from the committed design. Refuses
            the registered seeds (601-660, 701-730) unless the git tag
            `prereg-v3` exists; `--slice smoke` (seeds 101-105) is always
            allowed and is never evidence.
  inventory Measure the emitted pool's scan-inventory shape and check it
            against the design (the v2.2 analogue of
            scripts/measure_scan_inventory.py).

Slices
  confirmatory  seeds 601-660, lexical_profile=overt
  subtle        seeds 701-730, lexical_profile=subtle
  smoke         seeds 101-105, first five design rows of `confirmatory`
                re-keyed (overt) — pipeline debugging only

  oracle    PRE-REGISTRATION-V3 §6.1 gate over an emitted slice: every
            injected defect recomputed from artifacts, 100% or exit 1.

Usage (see docs/V22_GENERATOR.md §6 for the full registered command list):
  uv run python scripts/generate_v22_pool.py design
  uv run python scripts/generate_v22_pool.py generate --slice confirmatory \
      --noise clean mild_scan noisy_scan --workers 8
  uv run python scripts/generate_v22_pool.py inventory --slice confirmatory
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

DESIGN_DIR = ROOT / "results" / "v22" / "design"
POOL_DIR = ROOT / "results" / "v22" / "pool"
NOISES = ["clean", "mild_scan", "noisy_scan"]
PREREG_TAG = "prereg-v3"
DESIGN_VERSION = "v22-design-1"

SCAN_CLASSES = ["scan_personal_expense", "scan_cutoff_delivery",
                "scan_value_alteration", "scan_ineligible_credit_desc"]
# the 15 v1 classes, CONTRACTS.md order
BOOK_CLASSES = [
    "unbalanced_entry", "coa_referencial_gap", "j100_vs_i155_break",
    "duplicate_posting", "unrecorded_nfe", "nfe_value_mismatch",
    "apuracao_vs_dre", "participant_master_break", "cutoff_violation",
    "pis_cofins_ineligible_credit", "transitoria_parking",
    "expense_personal_mixed", "layout_violation", "control_total_forgery",
    "sequence_gap",
]
# classes whose evidence is wording; the subtle bank re-words exactly these
SUBTLE_LEXICAL = ["scan_personal_expense", "scan_ineligible_credit_desc",
                  "expense_personal_mixed", "scan_cutoff_delivery"]

SLICES = {
    "confirmatory": {"seeds": list(range(601, 661)), "lexical_profile": "overt"},
    "subtle": {"seeds": list(range(701, 731)), "lexical_profile": "subtle"},
    "smoke": {"seeds": list(range(101, 106)), "lexical_profile": "overt"},
}
REGISTERED = {"confirmatory", "subtle"}


# ---------------------------------------------------------------------------
# design — no world is built here
# ---------------------------------------------------------------------------

def _deal(deck_classes: list[str], counts: list[int], forbidden: list[set[str]],
          rng: random.Random) -> list[list[str]]:
    """Deal `counts[i]` distinct classes to row i from a balanced deck: the
    deck is `deck_classes` shuffled, re-shuffled each time it runs out, so
    every class is used floor/ceil(total/len) times. A card that would
    duplicate a class already in the row (or in `forbidden[i]`) is put back
    at the bottom and the next one is taken."""
    deck: list[str] = []
    out = []
    for n, forb in zip(counts, forbidden):
        row: list[str] = []
        while len(row) < n:
            if not deck:
                deck = list(deck_classes)
                rng.shuffle(deck)
            card = deck.pop(0)
            if card in row or card in forb:
                if all(c in row or c in forb for c in deck):
                    more = list(deck_classes)
                    rng.shuffle(more)
                    deck.extend(more)
                deck.append(card)
                continue
            row.append(card)
        out.append(row)
    return out


def design_confirmatory() -> list[dict]:
    """Seeds 601-660. Cells, by number of scan-class defects in the world:

      40 worlds  exactly one scan class        (10 per class)
      10 worlds  exactly two scan classes      (each class in 5 of them)
      10 worlds  no scan class                 (book defects only)

    => every scan class is injected in 10 + 5 = 15 worlds. The cell list is
    shuffled onto the seeds with a fixed string-seeded RNG. Book-side classes
    are then dealt from a balanced deck so a world holds 1-3 defects in
    total, as in the legacy pool (rng.sample of 1..3)."""
    seeds = SLICES["confirmatory"]["seeds"]
    cells: list[list[str]] = []
    for c in SCAN_CLASSES:
        cells += [[c]] * 10
    pairs = [(0, 1), (2, 3), (0, 2), (1, 3), (0, 3), (1, 2), (0, 1), (2, 3), (0, 2), (1, 3)]
    cells += [[SCAN_CLASSES[a], SCAN_CLASSES[b]] for a, b in pairs]
    cells += [[]] * 10
    rng = random.Random("malha-v22-design:confirmatory:cells")
    rng.shuffle(cells)
    # book-defect counts: total defects per world in 1..3, cycled within cell type
    cyc = {0: [1, 2, 3], 1: [0, 1, 2], 2: [0, 1]}
    seen = Counter()
    n_book = []
    for cell in cells:
        k = len(cell)
        n_book.append(cyc[k][seen[k] % len(cyc[k])])
        seen[k] += 1
    book = _deal(BOOK_CLASSES, n_book, [set()] * len(cells),
                 random.Random("malha-v22-design:confirmatory:book"))
    return [{"seed": s, "lexical_profile": "overt",
             "defect_classes": b + c, "scan_classes": c, "book_classes": b}
            for s, c, b in zip(seeds, cells, book)]


def design_subtle() -> list[dict]:
    """Seeds 701-730. Every world carries exactly two of the four lexical
    classes: the 6 unordered pairs x 5 worlds, so each lexical class is
    injected in 15 worlds and is absent (decoys only) in the other 15. On top,
    0 or 1 non-lexical class (alternating) from a balanced deck, so a world
    holds 2-3 defects."""
    seeds = SLICES["subtle"]["seeds"]
    L = SUBTLE_LEXICAL
    pairs = [(a, b) for i, a in enumerate(L) for b in L[i + 1:]]
    cells = [list(p) for p in pairs for _ in range(5)]
    rng = random.Random("malha-v22-design:subtle:cells")
    rng.shuffle(cells)
    n_other = [i % 2 for i in range(len(cells))]
    non_lex = [c for c in BOOK_CLASSES + SCAN_CLASSES if c not in L]
    other = _deal(non_lex, n_other, [set()] * len(cells),
                  random.Random("malha-v22-design:subtle:other"))
    return [{"seed": s, "lexical_profile": "subtle",
             "defect_classes": o + c, "lexical_classes": c, "other_classes": o,
             "scan_classes": [x for x in o + c if x in SCAN_CLASSES],
             "book_classes": [x for x in o + c if x not in SCAN_CLASSES]}
            for s, c, o in zip(seeds, cells, other)]


def design_smoke() -> list[dict]:
    rows = design_confirmatory()[:5]
    return [{**r, "seed": s} for r, s in zip(rows, SLICES["smoke"]["seeds"])]


DESIGNERS = {"confirmatory": design_confirmatory, "subtle": design_subtle,
             "smoke": design_smoke}


def _summary(rows: list[dict]) -> dict:
    per_class = Counter(c for r in rows for c in r["defect_classes"])
    return {
        "n_worlds": len(rows),
        "seed_min": rows[0]["seed"], "seed_max": rows[-1]["seed"],
        "n_defects_total": sum(len(r["defect_classes"]) for r in rows),
        "defects_per_world_distribution": dict(sorted(Counter(
            str(len(r["defect_classes"])) for r in rows).items())),
        "scan_defects_per_world_distribution": dict(sorted(Counter(
            str(len(r["scan_classes"])) for r in rows).items())),
        "worlds_per_class": {c: per_class.get(c, 0) for c in BOOK_CLASSES + SCAN_CLASSES},
    }


def design_payload(slice_name: str) -> dict:
    rows = DESIGNERS[slice_name]()
    body = {
        "design_version": DESIGN_VERSION,
        "slice": slice_name,
        "gen_version_required": "2.2",
        "lexical_profile": SLICES[slice_name]["lexical_profile"],
        "evidence": slice_name in REGISTERED,
        "worlds": rows,
        "summary": _summary(rows),
    }
    canon = json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
    body["design_sha256"] = hashlib.sha256(canon).hexdigest()
    return body


def design_path(slice_name: str) -> Path:
    s = SLICES[slice_name]["seeds"]
    return DESIGN_DIR / f"{slice_name}_{s[0]}_{s[-1]}.json"


def cmd_design(args) -> None:
    DESIGN_DIR.mkdir(parents=True, exist_ok=True)
    for name in SLICES:
        payload = design_payload(name)
        p = design_path(name)
        text = json.dumps(payload, indent=1) + "\n"
        if args.check:
            if not p.exists() or p.read_text() != text:
                raise SystemExit(f"DESIGN DRIFT: {p} does not match the script")
            print(f"ok {p.relative_to(ROOT)} sha256={payload['design_sha256'][:16]}")
            continue
        p.write_text(text)
        print(f"wrote {p.relative_to(ROOT)} sha256={payload['design_sha256'][:16]} "
              f"{json.dumps(payload['summary']['worlds_per_class'])}")


def load_design(slice_name: str) -> dict:
    """The committed design file, verified byte-for-byte against the script."""
    p = design_path(slice_name)
    if not p.exists():
        raise SystemExit(f"missing {p}; run `generate_v22_pool.py design` and commit it")
    committed = json.loads(p.read_text())
    if committed != design_payload(slice_name):
        raise SystemExit(f"DESIGN DRIFT: {p} does not match the script — refusing to generate")
    return committed


# ---------------------------------------------------------------------------
# generate
# ---------------------------------------------------------------------------

def _prereg_tag_exists() -> bool:
    r = subprocess.run(["git", "-C", str(ROOT), "tag", "-l", PREREG_TAG],
                       capture_output=True, text=True, check=False)
    return PREREG_TAG in r.stdout.split()


def world_dir(pool: Path, slice_name: str, noise: str, seed: int) -> Path:
    return pool / slice_name / noise / f"seed{seed}"


def _emit_one(job: tuple) -> tuple:
    seed, classes, profile, noise, out = job
    from malha.forge import GEN_VERSION
    from malha.forge.generator import build_world, emit, world_hash
    if GEN_VERSION != "2.2":
        raise RuntimeError(f"GEN_VERSION is {GEN_VERSION}, the design requires 2.2")
    out = Path(out)
    if (out / "world.json").exists():
        return seed, noise, "skipped", world_hash(out)
    world = build_world(seed, defect_classes=classes, lexical_profile=profile)
    emit(world, out, scan_noise=noise)
    return seed, noise, "generated", world_hash(out)


def cmd_generate(args) -> None:
    name = args.slice
    if name in REGISTERED and not _prereg_tag_exists() and not args.allow_unfrozen:
        raise SystemExit(
            f"refusing to generate registered slice '{name}': git tag '{PREREG_TAG}' "
            "does not exist. Freeze PRE-REGISTRATION-V3.md first. (`--slice smoke` "
            "is always allowed.)")
    design = load_design(name)
    tess = None
    if any(n != "clean" for n in args.noise):
        from malha.ocr.tesseract import binary_version, tesseract_cmd
        tess = binary_version()
        if name in REGISTERED and (tess is None or not tess.startswith("5.")):
            raise SystemExit(
                f"refusing noisy generation of '{name}': Tesseract 5.x required "
                f"(PRE-REGISTRATION-V3 §6.5), found {tess!r} at {tesseract_cmd()!r}. "
                "Set MALHA_TESSERACT_CMD to a 5.x binary with por traineddata.")
    rows = design["worlds"]
    if args.seeds:
        lo, hi = (int(x) for x in args.seeds.split("-"))
        rows = [r for r in rows if lo <= r["seed"] <= hi]
    pool = Path(args.pool)
    jobs = [(r["seed"], r["defect_classes"], r["lexical_profile"], noise,
             str(world_dir(pool, name, noise, r["seed"])))
            for noise in args.noise for r in rows]
    t0 = time.time()
    if args.workers > 1:
        with ProcessPoolExecutor(max_workers=args.workers) as ex:
            results = list(ex.map(_emit_one, jobs))
    else:
        results = [_emit_one(j) for j in jobs]
    hashes = {f"{noise}/seed{seed}": h for seed, noise, _st, h in results}
    n_gen = sum(1 for r in results if r[2] == "generated")
    manifest_p = pool / name / "POOL_MANIFEST.json"
    manifest = json.loads(manifest_p.read_text()) if manifest_p.exists() else {
        "slice": name, "design_sha256": design["design_sha256"],
        "gen_version": "2.2", "lexical_profile": design["lexical_profile"],
        "world_hashes": {}}
    if manifest["design_sha256"] != design["design_sha256"]:
        raise SystemExit("pool manifest was written under a different design")
    if tess:
        seen = manifest.setdefault("tesseract_versions", [])
        if tess not in seen:
            seen.append(tess)
    manifest["world_hashes"].update(hashes)
    manifest["world_hashes"] = dict(sorted(manifest["world_hashes"].items()))
    manifest_p.write_text(json.dumps(manifest, indent=1) + "\n")
    print(f"{name}: generated {n_gen}, skipped {len(results) - n_gen} "
          f"in {time.time() - t0:.0f}s -> {manifest_p}")


# ---------------------------------------------------------------------------
# inventory — measured from the emitted pool, checked against the design
# ---------------------------------------------------------------------------

def cmd_inventory(args) -> None:
    from malha.forge.generator import N_SCANS, SCAN_INVENTORY
    name = args.slice
    design = load_design(name)
    by_seed = {r["seed"]: r for r in design["worlds"]}
    pool = Path(args.pool)
    result = {"slice": name, "design_sha256": design["design_sha256"],
              "expected_inventory": SCAN_INVENTORY, "expected_n_scans": N_SCANS}
    problems: list[str] = []
    for noise in NOISES:
        nd = pool / name / noise
        if not nd.is_dir():
            continue
        rows = []
        for d in sorted(nd.glob("seed*"), key=lambda p: int(p.name.removeprefix("seed"))):
            seed = int(d.name.removeprefix("seed"))
            man = json.loads((d / "world.json").read_text())
            defects = json.loads((d / "defects.json").read_text())
            types = Counter(json.loads(p.read_text())["doc_type"]
                            for p in (d / "docs" / "ocr").glob("*.json"))
            n_png = len(list((d / "docs" / "scans").glob("*.png")))
            n_scan_def = sum(1 for x in defects if x["defect_class"].startswith("scan_"))
            rows.append({"seed": seed, "visible_scan_count": n_png,
                         "by_type": dict(sorted(types.items())),
                         "scan_defect_count": n_scan_def})
            tag = f"{noise}/seed{seed}"
            if n_png != N_SCANS or dict(types) != SCAN_INVENTORY:
                problems.append(f"{tag}: inventory {n_png} {dict(types)}")
            if man.get("gen_version") != "2.2":
                problems.append(f"{tag}: gen_version {man.get('gen_version')}")
            if man.get("lexical_profile") != design["lexical_profile"]:
                problems.append(f"{tag}: lexical_profile {man.get('lexical_profile')}")
            if sorted(x["defect_class"] for x in defects) != sorted(by_seed[seed]["defect_classes"]):
                problems.append(f"{tag}: defects differ from design")
            scan_ids = {p.stem for p in (d / "docs" / "scans").glob("*.png")}
            for x in defects:
                sid = x["params"].get("scan_id")
                if x["defect_class"].startswith("scan_") and sid not in scan_ids:
                    problems.append(f"{tag}: defect scan {sid} not in inventory")
        by_count = {}
        for k in sorted({r["scan_defect_count"] for r in rows}):
            vals = [r["visible_scan_count"] for r in rows if r["scan_defect_count"] == k]
            by_count[str(k)] = {"n_worlds": len(vals),
                                "mean_visible_scans": sum(vals) / len(vals),
                                "min_visible_scans": min(vals),
                                "max_visible_scans": max(vals)}
        missing = sorted(set(by_seed) - {r["seed"] for r in rows})
        if missing:
            problems.append(f"{noise}: missing seeds {missing}")
        result[noise] = {"n_worlds": len(rows), "by_scan_defect_count": by_count,
                         "visible_scan_count_distribution": dict(sorted(Counter(
                             str(r["visible_scan_count"]) for r in rows).items())),
                         "worlds": rows}
    result["problems"] = problems
    result["pass"] = not problems
    out = Path(args.out) if args.out else DESIGN_DIR / f"scan_inventory_shape_{name}.json"
    out.write_text(json.dumps(result, indent=1) + "\n")
    print(f"wrote {out} pass={result['pass']}")
    for p in problems[:20]:
        print("  PROBLEM", p)
    if problems:
        raise SystemExit(1)


# ---------------------------------------------------------------------------
# oracle — PRE-REGISTRATION-V3 §6.1: recompute every injected defect from
# artifacts (defects.json supplies only the list to be checked and its params)
# ---------------------------------------------------------------------------

def cmd_oracle(args) -> None:
    from malha.oracle.oracle import agreement, recompute
    name = args.slice
    design = load_design(name)
    pool = Path(args.pool)
    result = {"slice": name, "design_sha256": design["design_sha256"],
              "lexical_profile": design["lexical_profile"]}
    ok = True
    for noise in NOISES:
        nd = pool / name / noise
        if not nd.is_dir():
            continue
        rows = []
        for d in sorted(nd.glob("seed*"), key=lambda p: int(p.name.removeprefix("seed"))):
            man = json.loads((d / "world.json").read_text())
            efd = (d / "efd_contrib.txt").read_text()
            post = (d / "postings.jsonl").read_text()
            findings = recompute((d / "ecd.txt").read_text(), efd, post)
            defects = json.loads((d / "defects.json").read_text())
            ocr = {p.stem: json.loads(p.read_text()).get("full_text", "")
                   for p in sorted((d / "truth" / "ocr_perfect").glob("*.json"))}
            gate = agreement(defects, findings, efd, post, ocr,
                             lexical_profile=man.get("lexical_profile", "overt"))
            missed = [p["defect_class"] for p in gate["per_defect"] if not p["found"]]
            rows.append({"seed": int(d.name.removeprefix("seed")), "total": gate["total"],
                         "found": gate["found"], "missed": missed})
        total = sum(r["total"] for r in rows)
        found = sum(r["found"] for r in rows)
        seeds_missing = sorted({r["seed"] for r in design["worlds"]} - {r["seed"] for r in rows})
        result[noise] = {"n_worlds": len(rows), "defects_total": total,
                         "defects_found": found,
                         "agreement": (found / total) if total else None,
                         "missing_seeds": seeds_missing, "worlds": rows}
        ok = ok and total > 0 and found == total and not seeds_missing
    result["pass"] = ok and any(n in result for n in NOISES)
    out = Path(args.out) if args.out else DESIGN_DIR / f"oracle_gate_{name}.json"
    out.write_text(json.dumps(result, indent=1) + "\n")
    print(f"wrote {out} pass={result['pass']}")
    if not result["pass"]:
        raise SystemExit(1)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("design")
    d.add_argument("--check", action="store_true",
                   help="verify the committed design files instead of writing them")
    d.set_defaults(fn=cmd_design)
    g = sub.add_parser("generate")
    g.add_argument("--slice", required=True, choices=sorted(SLICES))
    g.add_argument("--noise", nargs="+", default=NOISES, choices=NOISES)
    g.add_argument("--pool", default=str(POOL_DIR))
    g.add_argument("--workers", type=int, default=1)
    g.add_argument("--seeds", help="inclusive sub-range, e.g. 601-615 (sharding)")
    g.add_argument("--allow-unfrozen", action="store_true",
                   help="DANGER: bypass the prereg-v3 tag guard; any world so "
                        "generated is burned as evidence")
    g.set_defaults(fn=cmd_generate)
    i = sub.add_parser("inventory")
    i.add_argument("--slice", required=True, choices=sorted(SLICES))
    i.add_argument("--pool", default=str(POOL_DIR))
    i.add_argument("--out")
    i.set_defaults(fn=cmd_inventory)
    o = sub.add_parser("oracle")
    o.add_argument("--slice", required=True, choices=sorted(SLICES))
    o.add_argument("--pool", default=str(POOL_DIR))
    o.add_argument("--out")
    o.set_defaults(fn=cmd_oracle)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
