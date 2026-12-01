"""Review instrument for the false-positive hand audit. It asks, records and checks; it never judges.

    uv run python scripts/fp_review.py readiness [--check] [--pool <scratch>]
    uv run python scripts/fp_review.py readiness --pool <scratch> --receipt [--packet <dir>]
    uv run python scripts/fp_review.py checklist --item <audit_order|fp_id> [--set rehearsal]
    uv run python scripts/fp_review.py rehearse [--pool <scratch>]          # a person, practice items
    uv run python scripts/fp_review.py rehearse --auto [--set sample]       # a program walk, no person
    uv run python scripts/fp_review.py review --auditor <id> [--sheet reliability] [--pool <scratch>]
    uv run python scripts/fp_review.py attest --auditor <id>
    uv run python scripts/fp_review.py status
    uv run python scripts/fp_review.py reconcile lock|open|check --a <id> --b <id>

Why this exists (docs/DECISIONS.md D082). D064 fixed the sample and the
estimator, D071 gave each sampled item an evidence sheet and a checker for
returned CSVs. A reviewer still had to edit a 218-row CSV by hand, nothing said
whether the evidence was complete enough to judge from, there was no way to
practise without touching the sample, and two raters had a blank worksheet but
no rule for what happens to their independent verdicts once they talk.

What each command is:

  readiness  recomputes, from committed files only, whether every sampled item
             has what a reviewer needs (evidence record, sheet file, every
             citation looked up, image hashes) and what each item will require
             of the reviewer (open an image, search a file by hand, open a file
             because a block was cut). With --pool it also opens the regenerated
             worlds and compares every scan image with the recorded hash.
  checklist  the per-item list of things to open, derived from the evidence.
  rehearse   the review loop without a verdict: no verdict is asked, stored or
             accepted, and nothing is written under verdicts/. A person rehearses
             on practice items that share no world with the sample
             (scripts/build_v22_fp_rehearsal.py). --auto is a program walking
             every item through the same rendering to prove the instrument
             works; it reads no claim for meaning and answers no question.
  review     the same loop for the real sheet, at a terminal, in audit_order. The
             person types the code; the program writes it to their CSV with what
             they said they opened, and keeps a session log.
  attest     asks the person the three attestation questions and writes the file.
  reconcile  lock freezes the two raters' independent CSVs by hash; open writes
             the disagreement worksheet; check validates the filled worksheet and
             writes a reconciliation report. The CSVs under verdicts/ are never
             edited by reconciliation, so kappa and the D064 estimate stay on the
             independent verdicts.

This script never reads `sheets/key.csv`, `fp_population.jsonl` or a world's
truth files, never proposes, defaults, infers or changes a verdict, and has no
code path that writes a verdict without a line typed at a prompt. `review` and
`attest` refuse to run unless stdin is a terminal. That is a speed bump, not
proof that a person typed: an attestation is a statement by the person filing it.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import importlib.util
import io
import json
import os
import re
import sys
import textwrap
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/fp_review.py"
SCHEMA = "malha-v22-fp-instrument-1"
FP = REPO / "results" / "v22" / "fp_audit"
OUT_DIR = "results/v22/fp_audit/instrument"
RECON_DIR = FP / "reconciliation"
REHEARSAL_LOGS = REPO / "results" / "generated" / "fp_rehearsal"     # gitignored
SETS = {
    "sample": {"sheet": FP / "sheets" / "sheet_primary.csv", "evidence": FP / "evidence"},
    "rehearsal": {"sheet": FP / "rehearsal" / "sheet_rehearsal.csv",
                  "evidence": FP / "rehearsal"},
}
# a prompt to look twice at the image, not a result: below this mean OCR confidence the
# checklist says so. Fixed here before any verdict exists.
OCR_LOOK_TWICE = 0.80
TIERS = ["sheet_alone", "needs_scan_image", "needs_world_files"]
TIER_TEXT = {
    "sheet_alone": "every cited record is printed in full on the evidence sheet; no scan is cited",
    "needs_scan_image": ("a scan is cited; the image must be opened from the regenerated world "
                         "(the OCR text on the sheet is a program's reading)"),
    "needs_world_files": ("a citation was not found by the program, or a block or the linked "
                          "documents were cut; the world's files must be opened"),
}
# the decision order of docs/FP_AUDIT_REVIEWER.md, step -> code. The letters are how a person
# names the step they stopped at; the program maps the letter and echoes the code back.
DECISION_ORDER = [
    ("a", "undecidable",
     "The stated facts cannot be checked at all from the world's files."),
    ("b", "false_claim", "A stated fact is absent from, or contradicted by, the records."),
    ("c", "real_defect_mislabelled",
     "The facts hold and amount to an actual irregularity in the books."),
    ("d", "true_fact_defensible_flag",
     "No irregularity, but a competent reviewer would still raise it on these facts."),
    ("e", "true_fact_not_a_defect", "Otherwise."),
]
RECON_WARNINGS = {
    "R01": "the resolved code is neither rater's independent code; the note should say why",
    "R02": ("every resolved item went to the same rater's code; say in the report whether the "
            "two people discussed or one deferred"),
    "R03": "an item is left unresolved",
    "R04": ("this rater recorded no origin guess before the lock; how blind the sheet was to "
            "them is not measured and cannot be measured after reconciliation"),
}


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


C = _load("check_v22_fp_verdicts")      # codebook, columns, checker (D071)
E = _load("build_v22_fp_evidence")      # sheet reader, citation parser, world paths (D071)
V = _load("fp_blind_view")              # what a reviewer is shown of a claim (D099); opens no key
GUESS_DIR = FP / "blinding"             # reviewers' origin guesses (D092); only hashed here
CODES = C.CODES
assert sorted(CODES) == sorted(c for _l, c, _t in DECISION_ORDER), "decision order != codebook"


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _dump(o) -> str:
    return json.dumps(o, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


# ---------------------------------------------------------------------------
# items: the blind sheet joined with its evidence record
# ---------------------------------------------------------------------------
def load_items(which: str = "sample") -> list[dict]:
    """One dict per item of the set, in audit order: the sheet row and the evidence record.
    Only the blind sheet and the evidence are read."""
    s = SETS[which]
    rows = E.read_sheet(s["sheet"])
    ev_path = s["evidence"] / "evidence.jsonl"
    evs = {}
    if ev_path.is_file():
        evs = {e["fp_id"]: e for e in map(json.loads, ev_path.read_text().splitlines())}
    return [{"row": r, "ev": evs.get(r["fp_id"]), "set": which,
             "sheet_file": s["evidence"] / "sheets" / f"{r['audit_order']:03d}_{r['fp_id']}.md"}
            for r in rows]


def claim_sha256(row: dict) -> str:
    return hashlib.sha256(
        f"{row['claimed_class']}|{row['citations']}|{row['detail']}".encode()).hexdigest()


def images_of(ev: dict) -> list[dict]:
    """Every scan the evidence names, cited first, with the hash recorded when it was built."""
    out = [{"file": c["source"], "sha256": c["image_sha256"], "cited": True,
            "ocr_mean_conf": (c.get("ocr") or {}).get("mean_conf")}
           for c in ev["citations"] if c.get("image_sha256")]
    seen = {x["file"] for x in out}
    for lk in ev["linked"]:
        for s in lk["scans"]:
            if s["file"] not in seen:
                seen.add(s["file"])
                out.append({"file": s["file"], "sha256": s["image_sha256"], "cited": False,
                            "ocr_mean_conf": s.get("ocr_mean_conf")})
    return out


def world_path(pool: Path, ev_or_row: dict) -> Path:
    return E.world_dir(pool, ev_or_row["pool"], ev_or_row["noise"], int(ev_or_row["seed"]))


# ---------------------------------------------------------------------------
# readiness: is the evidence complete, and what will each item ask of the reviewer
# ---------------------------------------------------------------------------
def item_readiness(it: dict) -> dict:
    row, ev = it["row"], it["ev"]
    gaps: list[str] = []
    out = {"audit_order": row["audit_order"], "fp_id": row["fp_id"], "gaps": gaps}
    if ev is None:
        gaps.append("no evidence record")
        return {**out, "tier": None, "actions": []}
    if ev["claim_sha256"] != claim_sha256(row):
        gaps.append("the claim on the sheet is not the claim the evidence was built for")
    for k in ("audit_order", "pool", "seed", "world_id", "noise", "claimed_class"):
        if ev[k] != row[k]:
            gaps.append(f"evidence {k} differs from the sheet")
    if not it["sheet_file"].is_file():
        gaps.append("evidence sheet file missing")
    cited = [c["as_cited"] for c in E.parse_citations(row["citations"])]
    if [c["as_cited"] for c in ev["citations"]] != cited:
        gaps.append("the evidence does not cover the citations of the sheet one for one")
    if not cited:
        gaps.append("the claim cites nothing")
    actions = Counter()
    for c in ev["citations"]:
        if c["status"] != "resolved":
            actions["search_file_by_hand"] += 1
            continue
        if c["family"] == "scan":
            actions["open_cited_image"] += 1
            if not c.get("image_sha256"):
                gaps.append(f"{c['as_cited']}: scan resolved without an image hash")
            conf = (c.get("ocr") or {}).get("mean_conf")
            if conf is not None and conf < OCR_LOOK_TWICE:
                actions["cited_image_low_ocr_confidence"] += 1
        elif not c["lines"]:
            gaps.append(f"{c['as_cited']}: resolved but no line is shown")
        if c.get("lines_omitted"):
            actions["open_file_block_cut"] += 1
    for lk in ev["linked"]:
        actions["open_file_block_cut"] += sum(bool(b["lines_omitted"]) for b in lk["blocks"])
    if ev["linked_documents_omitted"]:
        actions["linked_documents_cut"] += 1
    n_linked_img = sum(not x["cited"] for x in images_of(ev))
    if n_linked_img:
        actions["linked_image_available"] += n_linked_img
    if not ev["claim_has_text"]:
        actions["judge_on_class_and_citations_alone"] += 1
    if ev["checks"]["tokens_by_where"]["not_in_world"]:
        actions["token_not_matched_anywhere"] += 1
    if (actions["search_file_by_hand"] or actions["open_file_block_cut"]
            or actions["linked_documents_cut"]):
        tier = "needs_world_files"
    elif actions["open_cited_image"]:
        tier = "needs_scan_image"
    else:
        tier = "sheet_alone"
    return {**out, "tier": tier, "actions": {k: v for k, v in sorted(actions.items()) if v},
            "n_citations": len(cited), "n_images": len(images_of(ev)),
            "evidence_sheet_sha256": sha256_file(it["sheet_file"])
            if it["sheet_file"].is_file() else None}


def _arm_tokens() -> list[str]:
    """Arm and model names, from the cell keys of the committed fp_audit.json (aggregates only;
    the key and the population are not opened)."""
    cells = json.loads((FP / "fp_audit.json").read_text())["cells"]
    toks = set()
    for c in cells:
        arm = c.split("|")[-1]
        toks.add(arm)
        toks.update(arm.split("+"))
    return sorted(t for t in toks if len(t) >= 4)


def readiness(which: str = "sample") -> dict:
    items = load_items(which)
    per = [item_readiness(it) for it in items]
    rel = [r["fp_id"] for r in E.read_sheet(E.RELIABILITY)] if which == "sample" else []
    ids = {p["fp_id"] for p in per}
    set_gaps = []
    if which == "sample":
        set_gaps += E.check_offline()
        set_gaps += [f"reliability item {i} is not on the primary sheet" for i in rel
                     if i not in ids]
    stray = sorted(p.name for p in (SETS[which]["evidence"] / "sheets").glob("*.md")
                   if p.name not in {it["sheet_file"].name for it in items})
    set_gaps += [f"stray evidence sheet {x}" for x in stray]
    toks = _arm_tokens()
    named = [it["row"]["fp_id"] for it in items
             if any(t.casefold() in it["row"]["detail"].casefold() for t in toks)]
    sig = Counter(it["ev"]["claim_signature"] for it in items if it["ev"])
    act = Counter()
    for p in per:
        for k in p["actions"]:
            act[k] += 1
    worlds = Counter((it["row"]["pool"], it["row"]["noise"], it["row"]["seed"]) for it in items)
    n_gap_items = sum(bool(p["gaps"]) for p in per)
    return {
        "schema": SCHEMA, "generated_by": SCRIPT, "status": "post_hoc", "set": which,
        "evidential_status": ("instrument check; holds no verdict and no result about any arm. "
                              "Counts are over all items together and describe what a reviewer "
                              "must open, not whether any claim is right"),
        "what": ("for every item of the blind sheet: whether its evidence is complete, and what "
                 "judging it will require of the reviewer"),
        "inputs": {str(p.relative_to(REPO)): sha256_file(p) for p in (
            SETS[which]["sheet"], SETS[which]["evidence"] / "evidence.jsonl",
            FP / "sheets" / "sheet_reliability.csv")},
        "never_read": ["sheets/key.csv", "fp_population.jsonl", "<world>/defects.json",
                       "<world>/truth/", "<world>/world.json", "verdicts/*.csv"],
        "constants": {"ocr_look_twice_below": OCR_LOOK_TWICE},
        "n_items": len(per), "n_items_with_a_gap": n_gap_items,
        "set_level_gaps": set_gaps,
        "ready": not n_gap_items and not set_gaps,
        "tiers": {t: {"n_items": sum(p["tier"] == t for p in per), "meaning": TIER_TEXT[t]}
                  for t in TIERS},
        "items_by_action": dict(sorted(act.items())),
        "n_images_to_open": {"cited": sum(p["actions"].get("open_cited_image", 0) for p in per),
                             "linked_not_cited": sum(p["actions"].get("linked_image_available", 0)
                                                     for p in per)},
        "worlds": {"n": len(worlds),
                   "by_noise": dict(sorted(Counter(k[1] for k in worlds).items()))},
        "reliability_subsample": {"n_items": len(rel),
                                  "n_with_complete_evidence": sum(
                                      1 for p in per if p["fp_id"] in set(rel) and not p["gaps"])},
        "repeated_claims": {"n_groups": sum(n > 1 for n in sig.values()),
                            "n_items_in_groups": sum(n for n in sig.values() if n > 1)},
        "blinding": {
            "what": ("claim text is shown verbatim; this counts the rows whose text contains an "
                     "arm or model name taken from the cell names of fp_audit.json. A reviewer "
                     "reading such a row is not blind to what it names"),
            "names_searched": toks, "n_rows_naming_an_arm_or_model": len(named),
            "fp_ids": named},
        "items": per,
    }


def readiness_md(r: dict) -> str:
    L = ["# False-positive hand audit: is the evidence ready to be judged", "",
         (f"Written by `{SCRIPT} readiness`; do not edit. A program checked that each sampled "
          "item has its evidence and counted what a reviewer will have to open. It judged "
          "nothing: no number here says whether a claim is right, and none is by arm. "
          "Decision entry: D082."), "",
         f"- items on the blind sheet: {r['n_items']}",
         f"- items with an evidence gap: {r['n_items_with_a_gap']}",
         f"- set-level gaps: {len(r['set_level_gaps'])}",
         f"- ready: {'yes' if r['ready'] else 'NO'}", "",
         "## What judging an item requires", "",
         "| tier | items | meaning |", "|---|---:|---|"]
    L += [f"| `{t}` | {v['n_items']} | {v['meaning']} |" for t, v in r["tiers"].items()]
    L += ["", "An item is counted once, in the highest tier that applies.", "",
          "| the reviewer must | items |", "|---|---:|"]
    text = {
        "open_cited_image": "open at least one cited scan image",
        "cited_image_low_ocr_confidence":
            f"open a cited image whose OCR mean confidence is below {OCR_LOOK_TWICE}",
        "search_file_by_hand": "search a file by hand for a citation the program did not find",
        "open_file_block_cut": "open a file because a printed block was cut",
        "linked_documents_cut": "search for linked documents beyond those printed",
        "linked_image_available": "(may) open a scan linked by document number, not cited",
        "judge_on_class_and_citations_alone": "judge on class and citations alone (no claim text)",
        "token_not_matched_anywhere":
            "check by eye a figure or name of the claim that no string match found in the world",
    }
    L += [f"| {text[k]} | {n} |" for k, n in r["items_by_action"].items()]
    n = r["n_images_to_open"]
    L += ["", (f"Images: {n['cited']} cited, {n['linked_not_cited']} linked and not cited. "
               f"Worlds to regenerate: {r['worlds']['n']} ("
               + ", ".join(f"{v} `{k}`" for k, v in r["worlds"]["by_noise"].items()) + ")."),
          "", "## Second rater", "",
          (f"{r['reliability_subsample']['n_items']} items on `sheet_reliability.csv`, "
           f"{r['reliability_subsample']['n_with_complete_evidence']} with complete evidence. "
           f"Repeated claims: {r['repeated_claims']['n_items_in_groups']} items in "
           f"{r['repeated_claims']['n_groups']} groups."),
          "", "## Blinding", "",
          (f"{r['blinding']['n_rows_naming_an_arm_or_model']} of {r['n_items']} rows carry claim "
           "text that contains an arm or model name ("
           + ", ".join(f"`{t}`" for t in r["blinding"]["names_searched"]) + "). "
           + r["blinding"]["what"].split(". ", 1)[1] + "."), ""]
    if r["set_level_gaps"] or r["n_items_with_a_gap"]:
        L += ["## Gaps", ""] + [f"- {g}" for g in r["set_level_gaps"]]
        L += [f"- {p['audit_order']} `{p['fp_id']}`: {g}" for p in r["items"] for g in p["gaps"]]
        L.append("")
    return "\n".join(L)


def live_check(pool: Path, which: str = "sample") -> dict:
    """With regenerated worlds at hand: every world directory exists and every scan image the
    evidence names is the file the evidence was built from (SHA-256)."""
    missing_world, missing_img, differs, n_img, n_ok = set(), [], [], 0, 0
    for it in load_items(which):
        ev = it["ev"]
        if ev is None:
            continue
        wd = world_path(pool, ev)
        if not wd.is_dir():
            missing_world.add(str(wd.relative_to(pool)))
            continue
        for im in images_of(ev):
            n_img += 1
            p = wd / im["file"]
            if not p.is_file():
                missing_img.append(f"{ev['fp_id']}:{im['file']}")
            elif sha256_file(p) != im["sha256"]:
                differs.append(f"{ev['fp_id']}:{im['file']}")
            else:
                n_ok += 1
    return {"schema": SCHEMA, "generated_by": f"{SCRIPT} readiness --pool", "set": which,
            "what": ("scan images named by the evidence, compared by SHA-256 with the files of "
                     "the regenerated worlds"),
            "n_image_references": n_img, "n_identical": n_ok,
            "worlds_missing": sorted(missing_world), "images_missing": missing_img,
            "images_differing": differs,
            "ok": not (missing_world or missing_img or differs)}


# ---------------------------------------------------------------------------
# receipt of one complete live check (D092): what was compared, not where or when
# ---------------------------------------------------------------------------
LIVE_RECEIPT = f"{OUT_DIR}/LIVE_IMAGE_CHECK.json"
LIVE_RECEIPT_MD = f"{OUT_DIR}/LIVE_IMAGE_CHECK.md"
LIVE_SCHEMA = "malha-v22-fp-live-check-1"
PACKET_FORBIDDEN = ("key.csv", "fp_population.jsonl", "defects.json", "world.json")


def image_list(which: str) -> list[tuple[str, str, str]]:
    """(world, file, sha256) for every distinct scan image the evidence of the set names."""
    out = set()
    for it in load_items(which):
        ev = it["ev"]
        if ev is None:
            continue
        w = f"{ev['pool']}/{ev['noise']}/seed{ev['seed']}"
        out.update((w, im["file"], im["sha256"]) for im in images_of(ev))
    return sorted(out)


def image_list_sha256(which: str) -> str:
    return hashlib.sha256("".join(f"{w}\t{f}\t{h}\n" for w, f, h in image_list(which))
                          .encode()).hexdigest()


def _set_fingerprint(which: str) -> dict:
    """What a receipt is about, recomputed from committed files only."""
    items = [it for it in load_items(which) if it["ev"]]
    imgs = image_list(which)
    return {"evidence_jsonl_sha256": sha256_file(SETS[which]["evidence"] / "evidence.jsonl"),
            "image_list_sha256": image_list_sha256(which),
            "n_items": len(items),
            "n_image_references": sum(len(images_of(it["ev"])) for it in items),
            "n_distinct_images": len(imgs),
            "n_worlds": len({(it["ev"]["pool"], it["ev"]["noise"], it["ev"]["seed"])
                             for it in items})}


def packet_check(packet: Path) -> dict:
    """The local reading packet of build_v22_fp_evidence.py --packet: one page per sampled
    item, every scan the evidence names present with the recorded hash, nothing that unblinds."""
    items = [it for it in load_items("sample") if it["ev"]]
    toks = _arm_tokens()
    no_page, no_img, differs, names_arm, n_img = [], [], [], [], 0
    seen: set[Path] = set()
    for it in items:
        ev = it["ev"]
        page = packet / (it["sheet_file"].name[:-3] + ".html")
        if not page.is_file():
            no_page.append(ev["fp_id"])
            continue
        text = page.read_text()
        low = text.casefold()
        if any(t.casefold() in low for t in toks):
            names_arm.append(ev["fp_id"])
        for im in images_of(ev):
            p = packet / "scans" / f"{ev['pool']}_{ev['noise']}_seed{ev['seed']}" / Path(
                im["file"]).name
            if not p.is_file():
                no_img.append(f"{ev['fp_id']}:{im['file']}")
            elif sha256_file(p) != im["sha256"]:
                differs.append(f"{ev['fp_id']}:{im['file']}")
            elif p not in seen:
                seen.add(p)
                n_img += 1
    files = sorted(p for p in packet.rglob("*") if p.is_file())
    forbidden = sorted(str(p.relative_to(packet)) for p in files
                       if p.name in PACKET_FORBIDDEN or "truth" in p.parts)
    extra = sorted(str(p.relative_to(packet)) for p in files
                   if p.suffix == ".png" and p not in seen)
    return {"what": ("the HTML reading packet written by build_v22_fp_evidence.py --packet: "
                     "a page per sampled item, each scan the evidence names present with the "
                     "recorded SHA-256, no key, population or truth file, no arm or model name "
                     "on any page"),
            "n_pages": len(items) - len(no_page), "n_images_identical": n_img,
            "n_files": len(files), "n_bytes": sum(p.stat().st_size for p in files),
            "items_without_a_page": no_page, "images_missing": no_img,
            "images_differing": differs, "images_not_named_by_the_evidence": extra,
            "forbidden_files": forbidden, "pages_naming_an_arm_or_model": names_arm,
            "index_present": (packet / "index.html").is_file(),
            "ok": not (no_page or no_img or differs or extra or forbidden or names_arm)
            and (packet / "index.html").is_file()}


def live_receipt(pool: Path, packet: Path | None = None, workers: int = 4) -> dict:
    """One complete live check as a committed record. Every world the two sets need is hashed
    and compared with the committed pool manifest (a missing one is generated first), then
    every scan image the evidence names is compared with the world's file."""
    import platform
    sets = {}
    tess = None
    for which in SETS:
        rows = E.read_sheet(SETS[which]["sheet"])
        worlds = E.ensure_worlds(pool, E.worlds_needed(rows), workers)   # stops on a mismatch
        tess = worlds["tesseract_version"]
        lv = live_check(pool, which)
        sets[which] = {**_set_fingerprint(which),
                       "n_worlds_equal_to_committed_manifest": len(worlds["world_hashes"]),
                       "n_image_references_identical": lv["n_identical"],
                       "worlds_missing": lv["worlds_missing"],
                       "images_missing": lv["images_missing"],
                       "images_differing": lv["images_differing"], "ok": lv["ok"]}
    rec = {
        "schema": LIVE_SCHEMA, "status": "post_hoc", "decision": "D092",
        "generated_by": f"{SCRIPT} readiness --pool <scratch> --receipt",
        "evidential_status": ("a record that one regeneration of the worlds reproduced the "
                              "committed world hashes and the scan images the evidence was "
                              "built from. It holds no verdict and no result about any arm"),
        "what": ("for the audit sample and the practice set: each world hashed and compared "
                 "with results/v22/pool/*/POOL_MANIFEST.json, each scan image named by the "
                 "evidence compared by SHA-256 with the file in the regenerated world"),
        "observed_on": {"tesseract_version": tess, "python": platform.python_version(),
                        "system": platform.system(), "machine": platform.machine()},
        "limits": ("one run on one machine; it does not show that another machine or another "
                   "Tesseract build produces the same images. Offline, `readiness --check` "
                   "only verifies that this record is about the evidence as committed now"),
        "sets": sets,
        "packet": packet_check(packet) if packet else None,
    }
    rec["ok"] = all(s["ok"] for s in sets.values()) and (rec["packet"] is None
                                                         or rec["packet"]["ok"])
    return rec


def live_receipt_md(rec: dict) -> str:
    o = rec["observed_on"]
    L = ["# False-positive hand audit: the scan images of a regenerated pool", "",
         (f"Written by `{SCRIPT} readiness --pool <scratch> --receipt`; do not edit. A program "
         "regenerated the worlds, compared their hashes with the committed pool manifests and "
         "compared every scan image the evidence names with the regenerated file. It judged "
         f"nothing. Decision entry: {rec['decision']}."), "",
         f"- result: {'every world and every image identical' if rec['ok'] else 'FAIL'}",
         (f"- observed with Tesseract {o['tesseract_version']}, Python {o['python']}, "
         f"{o['system']} {o['machine']}"),
         f"- {rec['limits']}", "",
         ("| set | items | worlds | worlds equal to the committed manifest | image references | "
         "identical | distinct images |"), "|---|---:|---:|---:|---:|---:|---:|"]
    for which, s in sorted(rec["sets"].items(), key=lambda kv: list(SETS).index(kv[0])):
        L.append(f"| `{which}` | {s['n_items']} | {s['n_worlds']} | "
                 f"{s['n_worlds_equal_to_committed_manifest']} | {s['n_image_references']} | "
                 f"{s['n_image_references_identical']} | {s['n_distinct_images']} |")
    L.append("")
    pk = rec["packet"]
    if pk:
        L += ["## Reading packet", "",
              f"{pk['what']}.", "",
              (f"- pages: {pk['n_pages']}; scan images, each identical to the evidence hash: "
              f"{pk['n_images_identical']}"),
              f"- files: {pk['n_files']}; bytes: {pk['n_bytes']}",
              f"- key, population or truth files in the packet: {len(pk['forbidden_files'])}",
              (f"- pages naming an arm or model: "
              f"{len(pk['pages_naming_an_arm_or_model'])}"),
              f"- result: {'ok' if pk['ok'] else 'FAIL'}", "",
              ("The packet is a local copy and is not committed; this is a record that the "
              "one built here was complete."), ""]
    else:
        L += ["No reading packet was checked in this run.", ""]
    return "\n".join(L)


def live_receipt_problems() -> list[str]:
    """Offline: the committed receipt exists, says ok, and is about the evidence as it is now."""
    p = REPO / LIVE_RECEIPT
    if not p.is_file():
        return [f"{LIVE_RECEIPT} is missing (run readiness --pool <scratch> --receipt)"]
    rec = json.loads(p.read_text())
    errs = []
    if rec.get("schema") != LIVE_SCHEMA:
        errs.append("live receipt: unknown schema")
    if not rec.get("ok"):
        errs.append("live receipt: the recorded run did not pass")
    if sorted(rec.get("sets", {})) != sorted(SETS):
        errs.append("live receipt: does not cover both sets")
    for which in SETS:
        s = rec.get("sets", {}).get(which, {})
        for k, v in _set_fingerprint(which).items():
            if s.get(k) != v:
                errs.append(f"live receipt: {which}.{k} is not what the committed evidence "
                            "gives now; the receipt is stale")
        if s.get("n_image_references_identical") != s.get("n_image_references") \
                or s.get("n_worlds_equal_to_committed_manifest") != s.get("n_worlds"):
            errs.append(f"live receipt: {which} is not complete")
    pk = rec.get("packet")
    if pk is not None:
        fp = _set_fingerprint("sample")
        if not pk.get("ok") or pk.get("n_pages") != fp["n_items"] \
                or pk.get("n_images_identical") != fp["n_distinct_images"]:
            errs.append("live receipt: the packet record is not complete for the sample")
    md = REPO / LIVE_RECEIPT_MD
    if not md.is_file() or md.read_text() != live_receipt_md(rec):
        errs.append(f"{LIVE_RECEIPT_MD} is not the rendering of the receipt")
    return errs


# ---------------------------------------------------------------------------
# checklist
# ---------------------------------------------------------------------------
def checklist(it: dict, repeats: list[int] | None = None) -> list[dict]:
    """The steps for one item, from its evidence. `required` steps are asked one by one."""
    ev = it["ev"]
    S: list[dict] = []

    def add(sid, text, required=True, names=()):
        S.append({"id": sid, "text": text, "required": required, "names": list(names)})

    add("claim", "Read the claim: the class, its two descriptions, the citations"
        + (" and the text." if ev["claim_has_text"] else
           ". There is no claim text: judge on class and citations alone."))
    for n, c in enumerate(ev["citations"], 1):
        key = c["as_cited"].rpartition(":")[2]
        src = c.get("source") or c["as_cited"].partition("#")[0]
        if c["status"] != "resolved":
            add(f"lookup:{n}", (f"Citation {n} `{c['as_cited']}` was NOT found by the program. "
                                f"Search `{src}` yourself. A claim about an absent record cites "
                                "something that is rightly not there; not found is not false."),
                names=(src, key))
        elif c["family"] == "scan":
            conf = (c.get("ocr") or {}).get("mean_conf")
            low = (f" OCR mean confidence {conf}: do not rely on the OCR text."
                   if conf is not None and conf < OCR_LOOK_TWICE else "")
            add(f"image:{n}", (f"Citation {n}: open the image `{src}` (SHA-256 "
                               f"{c['image_sha256'][:12]}…). The PNG is the evidence.{low}"),
                names=(src, key, "image"))
        else:
            cut = (f" {c['lines_omitted']} more lines are not printed: open `{src}`."
                   if c.get("lines_omitted") else "")
            add(f"record:{n}", (f"Citation {n} `{c['as_cited']}`: read the {len(c['lines'])} "
                                f"lines printed on the evidence sheet.{cut}"), names=(src, key))
    if ev["linked"]:
        docs = [lk["doc_id"] for lk in ev["linked"]]
        cut = (f" {ev['linked_documents_omitted']} more linked documents are not printed: "
               "search their numbers in the world." if ev["linked_documents_omitted"] else "")
        add("linked", ("Read the linked records (same document number, not cited): "
                       + ", ".join(docs) + "." + cut), names=docs)
    for n, im in enumerate([x for x in images_of(ev) if not x["cited"]], 1):
        add(f"linked_image:{n}", (f"Linked scan `{im['file']}` (SHA-256 {im['sha256'][:12]}…): "
                                  "open it if the decision turns on the paper."),
            required=False, names=(im["file"], "image"))
    lost = [t["text"] for t in ev["tokens"] if t["where"] == "not_in_world"]
    if lost:
        add("tokens", ("No string match found these parts of the claim anywhere in the world: "
                       + "; ".join(lost[:8]) + (" …" if len(lost) > 8 else "")
                       + ". A string match can miss a format difference; check them by eye."))
    if repeats:
        add("repeat", ("The same world, class and citations recur at audit order "
                       + ", ".join(map(str, repeats))
                       + ". Judge this item on its own text."), required=False)
    add("decide", "Go down the decision order a–e of the reviewer guide and stop at the first "
        "question you answer yes.")
    return S


def repeats_of(items: list[dict]) -> dict[str, list[int]]:
    by = {}
    for it in items:
        if it["ev"]:
            by.setdefault(it["ev"]["claim_signature"], []).append(it["row"]["audit_order"])
    return {it["row"]["fp_id"]: [o for o in by[it["ev"]["claim_signature"]]
                                 if o != it["row"]["audit_order"]]
            for it in items if it["ev"]}


def checklists_jsonl(which: str = "sample") -> str:
    items = load_items(which)
    rep = repeats_of(items)
    return "".join(json.dumps({"audit_order": it["row"]["audit_order"],
                               "fp_id": it["row"]["fp_id"],
                               "steps": checklist(it, rep[it["row"]["fp_id"]])},
                              sort_keys=True, ensure_ascii=False) + "\n"
                   for it in items if it["ev"])


def build_outputs() -> dict[str, str]:
    files = {}
    r = readiness("sample")
    files[f"{OUT_DIR}/READINESS.json"] = _dump(r)
    files[f"{OUT_DIR}/READINESS.md"] = readiness_md(r)
    files[f"{OUT_DIR}/checklists.jsonl"] = checklists_jsonl("sample")
    return files


# ---------------------------------------------------------------------------
# the loop a person works through (shared by review and rehearse)
# ---------------------------------------------------------------------------
class Terminal:
    def say(self, text: str = "") -> None:
        print(text)

    def ask(self, prompt: str) -> str:
        return input(prompt)

    def page(self, text: str) -> None:
        pager = os.environ.get("PAGER")
        if pager and sys.stdout.isatty():
            import subprocess
            subprocess.run([pager], input=text.encode(), check=False)
        else:
            print(text)


class Quit(Exception):
    pass


def render_item(it: dict, pos: str, pool: Path | None) -> str:
    row, ev = it["row"], it["ev"]
    L = ["=" * 78, (f"Item {pos}   id {row['fp_id']}   world {row['world_id']}   "
                    f"noise {row['noise']}"), "=" * 78,
         f"claimed class : {row['claimed_class']}", "citations     :"]
    L += [f"   {n}. {c['as_cited']}" + ("" if c["status"] == "resolved" else "   [not found]")
          for n, c in enumerate(ev["citations"], 1)]
    shown = V.blind_detail(row["detail"])          # D099: never the text as issued
    L += ["claim text    :" + ("" if shown else " (none)")]
    L += ["   " + x for x in textwrap.wrap(shown, 74)]
    L += ["", (f"evidence sheet: {it['sheet_file'].name} (press s at a step to read it here; "
               "read it in this tool or in the blind packet, not from the repository)")]
    if pool is not None:
        wd = world_path(pool, ev)
        L.append(f"world files   : {wd}" + ("" if wd.is_dir() else "   [NOT REGENERATED]"))
        for im in images_of(ev):
            p = wd / im["file"]
            state = ("missing" if not p.is_file() else
                     "identical to the evidence" if sha256_file(p) == im["sha256"]
                     else "DIFFERS from the evidence; do not judge from it")
            L.append(f"   image {p}   [{state}]")
    else:
        L.append("world files   : no --pool given; images must be opened from a regenerated "
                 "world")
    return "\n".join(L)


def shown_sheet(it: dict) -> str:
    """The evidence sheet as a reviewer is shown it (D099)."""
    return V.blind_sheet_md(it["sheet_file"].read_text(), it["row"]["detail"])


def decision_table() -> str:
    return "\n".join(["Decision order (docs/FP_AUDIT_REVIEWER.md); stop at the first yes:"]
                     + [f"   {letter}  {text}  ->  {code}" for letter, code, text in DECISION_ORDER])


def walk_checklist(io_: Terminal, it: dict, steps: list[dict]) -> dict[str, bool]:
    """Ask each required step. Commands: s = show the evidence sheet, g = decision table,
    q = save and stop. Returns step id -> whether the person said it was done."""
    done: dict[str, bool] = {}
    for st in steps:
        tag = "" if st["required"] else " (optional)"
        while True:
            a = io_.ask(f"  [{st['id']}]{tag} {st['text']}\n      done? y/n  (s sheet, g guide, "
                        "q stop) > ").strip().casefold()
            if a == "s":
                io_.page(shown_sheet(it))
            elif a == "g":
                io_.say(decision_table())
            elif a == "q":
                raise Quit
            elif a in ("y", "n"):
                done[st["id"]] = a == "y"
                break
            else:
                io_.say("      answer y or n")
    return done


def evidence_checked_from(steps: list[dict], done: dict[str, bool]) -> str:
    """The files and keys of the steps the person said they did; shown to them to confirm or
    replace. Nothing is listed for a step answered n."""
    names: list[str] = []
    for st in steps:
        if done.get(st["id"]):
            names += [n for n in st["names"] if n not in names]
    return "; ".join(names)


# ---------------------------------------------------------------------------
# rehearse: the loop without a verdict
# ---------------------------------------------------------------------------
def _has_code(text: str) -> bool:
    return any(c in text.casefold() for c in CODES)


def rehearse(io_: Terminal, pool: Path | None, log: Path | None, which: str = "rehearsal",
             now=lambda: dt.datetime.now(dt.UTC).isoformat(timespec="seconds")) -> dict:
    """A person practises on the practice items. No verdict is asked for; feedback text that
    contains a verdict code is refused. Only the log is written, outside verdicts/."""
    if which != "rehearsal":
        raise SystemExit("a person rehearses on the practice items only: reading a sampled item "
                         "before judging it is not practice. Use --auto for a program walk.")
    items = load_items(which)
    if not items or any(it["ev"] is None for it in items):
        raise SystemExit("no practice items: run scripts/build_v22_fp_rehearsal.py first")
    rep = repeats_of(items)
    events = []
    io_.say("REHEARSAL. Practice items, none of them in the audit sample. No verdict is asked, "
            "none is stored, and nothing you do here is an audit result.\n")
    try:
        for k, it in enumerate(items, 1):
            io_.say(render_item(it, f"{k} of {len(items)} (practice)", pool))
            steps = checklist(it, rep[it["row"]["fp_id"]])
            t0 = now()
            done = walk_checklist(io_, it, steps)
            fb = {}
            for q, text in (("missing", ("Was anything you needed missing from the evidence "
                                         "sheet? (blank if not) > ")),
                            ("unclear", "Was any step or instruction unclear? (blank if not) > ")):
                while True:
                    a = io_.ask("  " + text).strip()
                    if not _has_code(a):
                        break
                    io_.say("      that text names a verdict code; rehearsal stores no verdict. "
                            "Describe the instrument, not the claim.")
                fb[q] = a
            events.append({"fp_id": it["row"]["fp_id"], "started": t0, "finished": now(),
                           "steps_done": done, "feedback": fb})
    except Quit:
        io_.say("stopped.")
    rec = {"schema": SCHEMA, "kind": "rehearsal", "set": which, "holds_verdicts": False,
           "n_items_walked": len(events), "events": events}
    if log is not None and events:
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text(_dump(rec))
        io_.say(f"rehearsal log: {log} (not an audit result; not committed)")
    return rec


def auto_walk(which: str, pool: Path | None) -> dict:
    """A program takes every item through the rendering a person would see. No question is
    answered, no claim is read for meaning, nothing is written."""
    items = load_items(which)
    rep = repeats_of(items)
    problems = []
    n_steps = Counter()
    for k, it in enumerate(items, 1):
        if it["ev"] is None or not it["sheet_file"].is_file():
            problems.append(f"{it['row']['fp_id']}: evidence missing")
            continue
        text = render_item(it, f"{k} of {len(items)}", pool)
        steps = checklist(it, rep[it["row"]["fp_id"]])
        for st in steps:
            n_steps[st["id"].partition(":")[0]] += 1
        if "DIFFERS" in text or "[missing]" in text or "NOT REGENERATED" in text:
            problems.append(f"{it['row']['fp_id']}: a world file is missing or differs")
        ids = [s["id"] for s in steps]
        if ids[0] != "claim" or ids[-1] != "decide" or len(set(ids)) != len(ids):
            problems.append(f"{it['row']['fp_id']}: malformed checklist")
    return {"set": which, "n_items": len(items), "steps_by_kind": dict(sorted(n_steps.items())),
            "with_world_files": pool is not None, "problems": problems, "ok": not problems}


# ---------------------------------------------------------------------------
# review: the same loop, and the person's code goes to their CSV
# ---------------------------------------------------------------------------
def _write_csv(path: Path, rows: list[dict]) -> None:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=C.SHEET_COLUMNS, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    tmp = path.with_suffix(".csv.tmp")
    tmp.write_text(buf.getvalue())
    os.replace(tmp, path)


def _log(path: Path, event: dict) -> None:
    with path.open("a") as f:
        f.write(json.dumps(event, sort_keys=True, ensure_ascii=False) + "\n")


def ask_code(io_: Terminal) -> str:
    """The person names the step of the decision order they stopped at, or types the code.
    The mapped code is echoed and must be confirmed. There is no default."""
    by_letter = {letter: code for letter, code, _t in DECISION_ORDER}
    while True:
        a = io_.ask("  your verdict: a/b/c/d/e or the code (g guide, q stop) > ").strip().casefold()
        if a == "q":
            raise Quit
        if a == "g":
            io_.say(decision_table())
            continue
        code = by_letter.get(a, a if a in CODES else None)
        if code is None:
            io_.say("      not a code; nothing recorded")
            continue
        if io_.ask(f"      record `{code}`? y/n > ").strip().casefold() == "y":
            return code


def review(io_: Terminal, auditor: str, sheet: str, verdicts: Path, pool: Path | None,
           only: str | None = None, today=lambda: dt.date.today().isoformat(),
           now=lambda: dt.datetime.now(dt.UTC).isoformat(timespec="seconds")) -> dict:
    csv_path = verdicts / f"{auditor}.csv"
    if not csv_path.is_file():
        C.write_template(auditor, sheet, verdicts)
        io_.say(f"started {csv_path} and {auditor}.attest.json")
    _cols, rows = C.read_csv(csv_path)
    issued = C.issued_sheets()[sheet]
    if [r["fp_id"] for r in rows] != issued["order"]:
        raise SystemExit(f"{csv_path.name} is not the issued {sheet} sheet; run "
                         "scripts/check_v22_fp_verdicts.py")
    by_id = {it["row"]["fp_id"]: it for it in load_items("sample")}
    rep = repeats_of(list(by_id.values()))
    log = verdicts / f"{auditor}.session.jsonl"
    todo = [r for r in rows if not r["verdict"].strip()] if only is None else \
        [r for r in rows if only in (r["fp_id"], r["audit_order"])]
    if only is not None and not todo:
        raise SystemExit(f"{only!r} is not on the {sheet} sheet")
    io_.say(f"{sheet} sheet: {len(rows) - sum(not r['verdict'].strip() for r in rows)} of "
            f"{len(rows)} judged. Work in order; q stops and keeps what is saved.\n")
    n = 0
    try:
        for r in todo:
            it = by_id[r["fp_id"]]
            k = issued["order"].index(r["fp_id"]) + 1
            if it["ev"] is None:
                raise SystemExit(f"{r['fp_id']}: no evidence record; run readiness")
            io_.say(render_item(it, f"{k} of {len(rows)} (audit order {r['audit_order']})", pool))
            steps = checklist(it, rep[r["fp_id"]])
            t0 = now()
            done = walk_checklist(io_, it, steps)
            code = ask_code(io_)
            prop = evidence_checked_from(steps, done)
            io_.say("  evidence_checked, from the steps you said you did:\n      "
                    + (prop or "(none)"))
            typed = io_.ask("  Enter to keep it, or type what you opened > ").strip()
            checked = typed or prop
            while not checked:
                checked = io_.ask("  a verdict needs evidence_checked; what did you open? > "
                                  ).strip()
            need = C.NEEDS_NOTE.get(code)
            notes = io_.ask(f"  notes{' (' + need + ')' if need else ''} > ").strip()
            previous = r["verdict"].strip()
            r.update(verdict=code, evidence_checked=checked, auditor=auditor, date=today(),
                     notes=notes)
            _write_csv(csv_path, rows)
            ev = {"fp_id": r["fp_id"], "started": t0, "finished": now(), "steps_done": done,
                  "world_files_at_hand": pool is not None, "claim_view": V.VIEW}
            if previous:
                ev["revised_from"] = previous
            _log(log, ev)
            n += 1
            io_.say("  saved.\n")
    except Quit:
        io_.say("stopped; saved rows are kept.")
    rep_ = C.check_file(csv_path, C.issued_sheets(), C.load_evidence())
    io_.say(f"{csv_path.name}: {rep_['n_judged']} of {rep_['n_rows']} judged, "
            f"{len(rep_['errors'])} errors, {len(rep_['warnings'])} warnings "
            "(scripts/check_v22_fp_verdicts.py lists them)")
    if any("attest" in e for e in rep_["errors"]):
        io_.say(f"the attestation is unanswered: scripts/fp_review.py attest --auditor {auditor}")
    return {"n_recorded": n, "check": rep_}


def attest(io_: Terminal, auditor: str, verdicts: Path,
           today=lambda: dt.date.today().isoformat()) -> Path:
    p = verdicts / f"{auditor}.attest.json"
    if not p.is_file():
        raise SystemExit(f"{p.name} does not exist; start with review")
    a = json.loads(p.read_text())

    def yn(q):
        while True:
            x = io_.ask(q + " y/n > ").strip().casefold()
            if x in ("y", "n"):
                return x == "y"

    a["judged_by_a_person"] = yn("Did you, a person, read the records and choose every code "
                                 "yourself?")
    a["opened_key_or_truth_before_finishing"] = yn(
        "Did you open sheets/key.csv, fp_population.jsonl, a world's defects.json, truth/ or "
        "world.json before your last verdict?")
    m = ""
    while not m:
        m = io_.ask('Model assistance while judging: "none", or one sentence on what a model '
                    "was used for > ").strip()
    a["model_assistance"] = m
    a["read_a_claim_outside_the_blind_view"] = yn(
        "Did you read any claim other than as this tool or the blind packet showed it (your "
        "CSV, sheets/sheet_*.csv, the committed evidence sheets, the D071 packet)?")
    a["signed_on"] = today()
    p.write_text(json.dumps(a, indent=1) + "\n")
    io_.say(f"wrote {p}")
    return p


def status(verdicts: Path) -> dict:
    """Progress per filed sheet. Counts only: no code is printed, so the second rater can run
    this without seeing the first rater's verdicts."""
    rep = C.check_dir(verdicts)
    out = []
    for f in rep["files"]:
        att = verdicts / f"{f['auditor']}.attest.json"
        signed = att.is_file() and json.loads(att.read_text()).get("signed_on") is not None
        out.append({"auditor": f["auditor"], "sheet": f["sheet"], "n_judged": f["n_judged"],
                    "n_rows": f["n_rows"], "n_errors": len(f["errors"]),
                    "n_warnings": len(f["warnings"]), "attested": signed})
    locks = sorted(p.name for p in RECON_DIR.glob("*.lock.json")) if RECON_DIR.is_dir() else []
    return {"hand_audit": "not_done" if not out else "sheets_filed", "sheets": out,
            "locks": locks}


# ---------------------------------------------------------------------------
# reconciliation: independent verdicts are frozen first and never edited
# ---------------------------------------------------------------------------
def _pair_files(verdicts: Path, a: str, b: str) -> dict[str, Path]:
    return {f"{who}.{ext}": verdicts / f"{who}.{ext}"
            for who in (a, b) for ext in ("csv", "attest.json")}


def _pair_report(verdicts: Path, a: str, b: str) -> tuple[dict, dict, dict]:
    if a == b:
        raise SystemExit("two different raters are needed")
    rep = C.check_dir(verdicts)
    files = {f["auditor"]: f for f in rep["files"]}
    for who in (a, b):
        if who not in files:
            raise SystemExit(f"no sheet {who}.csv under {verdicts}")
    return rep, files[a], files[b]


def _guess_files(guess_dir: Path | None, a: str, b: str) -> dict[str, str | None]:
    """SHA-256 of each rater's origin-guess sheet (D092), or None. The file is hashed, never
    parsed: this script does not score a guess and does not open the key."""
    out = {}
    for who in (a, b):
        p = (guess_dir or GUESS_DIR) / f"{who}.origin_guess.csv"
        out[who] = sha256_file(p) if p.is_file() else None
    return out


def recon_lock(verdicts: Path, a: str, b: str, out: Path, allow_partial: bool = False,
               today=lambda: dt.date.today().isoformat(), guess_dir: Path | None = None,
               allow_no_guess: bool = False) -> Path:
    """Freeze the two independent sheets by hash. Refuses a sheet with checker errors, and,
    unless allowed, a pair that has not both judged every item of the reliability sheet.
    D099: the raters' origin guesses are frozen with the sheets, because a guess made after
    two people have talked no longer says what the sheet gave away."""
    guesses = _guess_files(guess_dir, a, b)
    absent = sorted(w for w, h in guesses.items() if h is None)
    if absent and not allow_no_guess:
        raise SystemExit(f"no origin guess recorded by {', '.join(absent)}: guess before the "
                         "lock (the `guess` command in docs/FP_AUDIT_REVIEWER.md), or lock "
                         "with --allow-no-guess, which the lock records and which closes the "
                         "guess for good")
    _rep, fa, fb = _pair_report(verdicts, a, b)
    for f in (fa, fb):
        if f["errors"]:
            raise SystemExit(f"{f['file']} has {len(f['errors'])} checker errors; fix them "
                             "before locking")
    rel = set(C.issued_sheets()["reliability"]["order"])
    shared = sorted(set(fa["verdicts"]) & set(fb["verdicts"]))
    unjudged = sorted(rel - set(shared))
    if unjudged and not allow_partial:
        raise SystemExit(f"{len(unjudged)} items of the reliability sheet are not judged by "
                         "both; finish them or lock with --allow-partial")
    lock = out / f"{a}__{b}.lock.json"
    if lock.exists():
        raise SystemExit(f"{lock.name} exists; a lock is not rewritten")
    conf = Counter((fa["verdicts"][i], fb["verdicts"][i]) for i in shared)
    out.mkdir(parents=True, exist_ok=True)
    lock.write_text(_dump({
        "schema": SCHEMA, "kind": "independent_verdict_lock", "a": a, "b": b,
        "locked_on": today(),
        "files": {n: sha256_file(p) for n, p in sorted(_pair_files(verdicts, a, b).items())},
        "issued_sheets": {n: s["sha256"] for n, s in sorted(C.issued_sheets().items())},
        "n_shared": len(shared),
        "n_reliability_items_not_judged_by_both": len(unjudged),
        "shared_ids": shared,
        "disagree_ids": [i for i in shared if fa["verdicts"][i] != fb["verdicts"][i]],
        "origin_guess_files": guesses,
        "locked_without_an_origin_guess_by": absent,
        "independent_table": [{"a": x, "b": y, "n": n} for (x, y), n in sorted(conf.items())],
        "rule": ("kappa and the D064 estimate are computed from the two CSVs as they are at "
                 "this lock. Reconciliation happens in a worksheet beside this file and never "
                 "edits them; a CSV whose hash differs from this lock fails `reconcile check`."),
    }))
    return lock


def _lock_state(verdicts: Path, a: str, b: str, out: Path,
                guess_dir: Path | None = None) -> tuple[dict, list[str]]:
    lock = out / f"{a}__{b}.lock.json"
    if not lock.is_file():
        raise SystemExit(f"no lock {lock.name}: run `reconcile lock --a {a} --b {b}` first, "
                         "before the two raters see each other's codes")
    lk = json.loads(lock.read_text())
    errs = [f"{n} changed after the lock of {lk['locked_on']}: independent verdicts must not "
            "be edited during or after reconciliation"
            for n, p in sorted(_pair_files(verdicts, a, b).items())
            if not p.is_file() or sha256_file(p) != lk["files"][n]]
    if "origin_guess_files" in lk:
        now = _guess_files(guess_dir, a, b)
        errs += [f"{who}.origin_guess.csv was " + ("added" if was is None else "changed or removed")
                 + f" after the lock of {lk['locked_on']}: a guess made after the two raters "
                 "may have talked is not a measurement of the sheet"
                 for who, was in sorted(lk["origin_guess_files"].items()) if now[who] != was]
    return lk, errs


def _worksheet(verdicts: Path, a: str, b: str, lk: dict) -> str:
    _rep, fa, fb = _pair_report(verdicts, a, b)
    pair = {"a": a, "b": b, "disagree": lk["disagree_ids"]}
    return C.disagreements_csv({"files": [fa, fb], "pairs": [pair]}, verdicts)


def recon_open(verdicts: Path, a: str, b: str, out: Path,
               guess_dir: Path | None = None) -> Path:
    lk, errs = _lock_state(verdicts, a, b, out, guess_dir)
    if errs:
        raise SystemExit("\n".join(errs))
    ws = out / f"{a}__{b}.worksheet.csv"
    if ws.exists():
        raise SystemExit(f"{ws.name} exists; not overwritten")
    ws.write_text(_worksheet(verdicts, a, b, lk))
    return ws


def recon_check(verdicts: Path, a: str, b: str, out: Path,
                guess_dir: Path | None = None) -> dict:
    """Validate the filled worksheet against the lock and summarise it. Counts only; the
    resolved codes are the two people's (or an adjudicator's), read from the worksheet."""
    lk, errs = _lock_state(verdicts, a, b, out, guess_dir)
    warns: list[tuple[str, str]] = []
    ws = out / f"{a}__{b}.worksheet.csv"
    res = {"schema": SCHEMA, "kind": "reconciliation_report", "a": a, "b": b,
           "locked_on": lk["locked_on"], "n_shared": lk["n_shared"],
           "n_disagree": len(lk["disagree_ids"]), "errors": errs, "warnings": warns}
    for who in lk.get("locked_without_an_origin_guess_by", []):
        warns.append(("R04", who))
    if errs:
        return res
    if not ws.is_file():
        errs.append(f"{ws.name} is missing: run `reconcile open`")
        return res
    rd = csv.DictReader(io.StringIO(_worksheet(verdicts, a, b, lk), newline=""))
    want = list(rd)
    want_cols = list(rd.fieldnames or [])
    cols, rows = C.read_csv(ws)
    fill = ["resolved_verdict", "resolved_by", "resolved_on", "resolution_notes"]
    if cols != want_cols or [r["fp_id"] for r in rows] != [r["fp_id"] for r in want]:
        errs.append("the worksheet's columns or rows are not the issued ones")
        return res
    defensible = {c for c, (_m, ok) in _load("build_v22_fp_audit").VERDICTS_CODEBOOK.items()
                  if ok}
    toward = Counter()
    n_res = moved = 0
    for n, (r, w) in enumerate(zip(rows, want, strict=True), 2):
        where = f"line {n} ({r['fp_id']})"
        changed = [c for c in want_cols if c not in fill and r[c] != w[c]]
        if changed:
            errs.append(f"{where}: issued column(s) altered: {', '.join(changed)}")
            continue
        v = r["resolved_verdict"].strip()
        if not v:
            if any(r[c].strip() for c in fill):
                errs.append(f"{where}: resolution text without a resolved_verdict")
            else:
                warns.append(("R03", where))
            continue
        if v not in CODES:
            errs.append(f"{where}: resolved_verdict {v!r} is not in the codebook")
            continue
        who = [x for x in re.split(r"[+,;&\s]+", r["resolved_by"].strip()) if x]
        if not who:
            errs.append(f"{where}: resolved_by is empty")
        elif any(C.looks_like_a_model(x) for x in who):
            errs.append(f"{where}: resolved_by names a model or a program")
        elif not ({a, b} <= set(who) or set(who) - {a, b}):
            errs.append(f"{where}: resolved_by must name both raters, or a third person who "
                        "adjudicated; one rater alone cannot resolve")
        d = r["resolved_on"].strip()
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", d):
            errs.append(f"{where}: resolved_on must be YYYY-MM-DD")
        elif d < lk["locked_on"]:
            errs.append(f"{where}: resolved before the lock of {lk['locked_on']}")
        if not r["resolution_notes"].strip():
            errs.append(f"{where}: a resolution needs resolution_notes")
        n_res += 1
        side = "a" if v == r["verdict_a"] else "b" if v == r["verdict_b"] else "neither"
        toward[side] += 1
        if side == "neither":
            warns.append(("R01", where))
        if (r["verdict_a"] in defensible) != (r["verdict_b"] in defensible):
            moved += 1
    if n_res >= 3 and len([s for s in ("a", "b") if toward[s]]) == 1 and not toward["neither"]:
        warns.append(("R02", "a" if toward["a"] else "b"))
    res.update({
        "worksheet_sha256": sha256_file(ws), "n_resolved": n_res,
        "n_unresolved": len(rows) - n_res,
        "resolved_toward": {k: toward[k] for k in ("a", "b", "neither")},
        "n_resolved_items_where_raters_differed_on_defensible": moved,
        "n_disagreements_across_the_defensible_boundary": sum(
            (w["verdict_a"] in defensible) != (w["verdict_b"] in defensible) for w in want),
        "reading": ("kappa and the stratum-weighted estimate of D064 are computed from the "
                    "independent CSVs, which this report shows unchanged since the lock. The "
                    "resolved codes are a second, discussed reading of the disagreements only; "
                    "they are not fed to scripts/build_v22_fp_audit.py, and using them in an "
                    "estimate needs a dated DECISIONS entry."),
    })
    return res


# ---------------------------------------------------------------------------
def _need_tty(what: str) -> None:
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise SystemExit(f"`{what}` is for a person at a terminal: stdin and stdout must be a "
                         "terminal. A program must not fill a verdict sheet (AGENTS.md rule 7).")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("readiness")
    p.add_argument("--check", action="store_true", help="fail if the committed files are stale")
    p.add_argument("--pool", help="regenerated worlds: also compare every scan image by hash")
    p.add_argument("--live-out", help="with --pool: write the image comparison here")
    p.add_argument("--receipt", action="store_true",
                   help="with --pool: verify every world and image of both sets and write "
                        "the committed record instrument/LIVE_IMAGE_CHECK.{json,md}")
    p.add_argument("--packet", help="with --receipt: also check this reading packet")
    p.add_argument("--workers", type=int, default=4)
    p = sub.add_parser("checklist")
    p.add_argument("--item", required=True)
    p.add_argument("--set", choices=sorted(SETS), default="sample")
    p = sub.add_parser("rehearse")
    p.add_argument("--auto", action="store_true", help="program walk; no person, no question")
    p.add_argument("--set", choices=sorted(SETS), default="rehearsal")
    p.add_argument("--pool")
    p.add_argument("--log")
    p = sub.add_parser("review")
    p.add_argument("--auditor", required=True)
    p.add_argument("--sheet", choices=sorted(C.SHEETS), default="primary")
    p.add_argument("--item", help="judge (or re-judge) one item; a revision is logged")
    p.add_argument("--pool")
    p.add_argument("--verdicts", default=str(C.VERDICTS))
    p = sub.add_parser("attest")
    p.add_argument("--auditor", required=True)
    p.add_argument("--verdicts", default=str(C.VERDICTS))
    p = sub.add_parser("status")
    p.add_argument("--verdicts", default=str(C.VERDICTS))
    p = sub.add_parser("reconcile")
    p.add_argument("step", choices=["lock", "open", "check"])
    p.add_argument("--a", required=True, help="first rater (primary sheet)")
    p.add_argument("--b", required=True, help="second rater (reliability sheet)")
    p.add_argument("--verdicts", default=str(C.VERDICTS))
    p.add_argument("--dir", default=str(RECON_DIR))
    p.add_argument("--allow-partial", action="store_true")
    p.add_argument("--allow-no-guess", action="store_true",
                   help="lock although a rater recorded no origin guess; the lock says so")
    p.add_argument("--guesses", default=str(GUESS_DIR))
    p.add_argument("--strict", action="store_true", help="warnings fail too")
    a = ap.parse_args(argv)
    pool = Path(a.pool).resolve() if getattr(a, "pool", None) else None

    if a.cmd == "readiness":
        files = build_outputs()
        r = json.loads(files[f"{OUT_DIR}/READINESS.json"])
        rc = 0
        if a.check:
            stale = [p for p, t in files.items()
                     if not (REPO / p).is_file() or (REPO / p).read_text() != t]
            for s in stale:
                print(f"stale: {s}")
            rc = 1 if stale else 0
        else:
            for rel, text in files.items():
                (REPO / rel).parent.mkdir(parents=True, exist_ok=True)
                (REPO / rel).write_text(text)
            print(f"wrote {len(files)} files under {OUT_DIR}")
        print(f"fp readiness: {r['n_items']} items, {r['n_items_with_a_gap']} with a gap, "
              f"{len(r['set_level_gaps'])} set-level gaps: " + ("ready" if r["ready"] else "NOT READY"))
        if not a.receipt:          # the committed record of a live run must still be current
            for e in live_receipt_problems():
                print(e)
                rc = 1
        if pool:
            lv = live_check(pool)
            print(f"images: {lv['n_identical']} of {lv['n_image_references']} identical to the "
                  f"evidence; {len(lv['worlds_missing'])} worlds missing: "
                  + ("ok" if lv["ok"] else "FAIL"))
            if a.live_out:
                Path(a.live_out).write_text(_dump(lv))
            rc = rc or (0 if lv["ok"] else 1)
            if a.receipt:
                rec = live_receipt(pool, Path(a.packet).resolve() if a.packet else None,
                                   a.workers)
                if not rec["ok"]:
                    print("live receipt: FAIL; nothing written")
                    return 1
                (REPO / LIVE_RECEIPT).write_text(_dump(rec))
                (REPO / LIVE_RECEIPT_MD).write_text(live_receipt_md(rec))
                print(f"wrote {LIVE_RECEIPT} and {LIVE_RECEIPT_MD}")
        elif a.receipt or a.packet:
            raise SystemExit("--receipt needs --pool <scratch>")
        return rc or (0 if r["ready"] else 1)
    if a.cmd == "checklist":
        items = load_items(a.set)
        it = next((x for x in items if a.item in (x["row"]["fp_id"],
                                                  str(x["row"]["audit_order"]))), None)
        if it is None or it["ev"] is None:
            raise SystemExit(f"{a.item!r}: no such item with evidence in the {a.set} set")
        print(render_item(it, str(it["row"]["audit_order"]), pool))
        for st in checklist(it, repeats_of(items)[it["row"]["fp_id"]]):
            print(f"  [ ] {st['id']}{'' if st['required'] else ' (optional)'}: {st['text']}")
        print(decision_table())
        return 0
    if a.cmd == "rehearse":
        if a.auto:
            w = auto_walk(a.set, pool)
            print(json.dumps(w, indent=1, sort_keys=True))
            return 0 if w["ok"] else 1
        _need_tty("rehearse")
        log = Path(a.log) if a.log else REHEARSAL_LOGS / (
            dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%SZ") + ".json")
        rehearse(Terminal(), pool, log, a.set)
        return 0
    if a.cmd == "review":
        _need_tty("review")
        review(Terminal(), a.auditor, a.sheet, Path(a.verdicts), pool, a.item)
        return 0
    if a.cmd == "attest":
        _need_tty("attest")
        attest(Terminal(), a.auditor, Path(a.verdicts))
        return 0
    if a.cmd == "status":
        print(json.dumps(status(Path(a.verdicts)), indent=1, sort_keys=True))
        return 0
    out, vd = Path(a.dir), Path(a.verdicts)
    if a.step == "lock":
        print(f"wrote {recon_lock(vd, a.a, a.b, out, a.allow_partial,
                                  guess_dir=Path(a.guesses), allow_no_guess=a.allow_no_guess)}")
        return 0
    if a.step == "open":
        print(f"wrote {recon_open(vd, a.a, a.b, out, Path(a.guesses))}")
        return 0
    rep = recon_check(vd, a.a, a.b, out, Path(a.guesses))
    for e in rep["errors"]:
        print(f"ERROR {e}")
    for code, where in rep["warnings"]:
        print(f"{code} {where}: {RECON_WARNINGS[code]}")
    if not rep["errors"]:
        (out / f"{a.a}__{a.b}.reconciliation.json").write_text(_dump(rep))
        print(f"{rep['n_resolved']} of {rep['n_disagree']} disagreements resolved")
    bad = rep["errors"] or (a.strict and rep["warnings"])
    print("fp reconciliation: " + ("FAIL" if bad else "ok"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
