"""The reviewer's view of a false-positive claim, without the wrapper the pipeline put on it.

    uv run python scripts/fp_blind_view.py                      # write blind_view/
    uv run python scripts/fp_blind_view.py --check              # fail if stale or a wrapper is left
    uv run python scripts/fp_blind_view.py packet --pool <scratch> --out <dir>   # local packet
    uv run python scripts/fp_blind_view.py packet-check --packet <dir>

Why this exists (docs/DECISIONS.md D102). D092 measured that the origin of a
sampled false positive can be guessed from the blind sheet. Part of what gives
it away is not the claim. When the environment hands a finding over it writes
a wrapper in front of the finding's text: a rule identifier, the name of the
rule set, or the word that marks a confirmed warning with its number. A
wrapper states where a finding came from and no fact about the world, so a
reviewer does not need it and should not see it.

This script removes the wrapper for the reader and changes nothing else.

  - The issued sheets, the key, the population, the evidence records and the
    committed evidence sheets are not written. A verdict is still filed on the
    issued row, with the claim text as issued; the checker and the estimator
    are unchanged.
  - The same function is applied to every row of every set. It reads the claim
    text only: not the key, not the population, not a category. A row without
    a wrapper comes out byte for byte as it went in.
  - What the view is made of is committed (`blind_view/`): the three sheets
    with the nine issued columns, and a manifest with the hash of each source
    and each output. Per-item hashes of the issued claim are not written here;
    a list that says which rows changed would be a list of origins.
  - `scan` looks for wrapper words anywhere in a text. The view must come out
    with none, in the sheets, in every evidence sheet as a reviewer is shown
    it, and in the checklists.

What it does not do: it does not rewrite, shorten, translate or normalise a
claim. What a claim says and how it says it still differ by origin; how much
that leaves is measured by the audit script beside this one, which opens the
answer key. This script never does, and `fp_review.py` imports only this one.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import importlib.util
import io
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/fp_blind_view.py"
SCHEMA = "malha-v22-fp-blind-view-1"
DECISION = "D102"
VIEW = "blind-1"
FP = REPO / "results" / "v22" / "fp_audit"
OUT_DIR = "results/v22/fp_audit/blind_view"
ISSUED = ["audit_order", "fp_id", "pool", "seed", "world_id", "noise", "claimed_class",
          "citations", "detail"]
SOURCES = {
    "sheet_primary.csv": FP / "sheets" / "sheet_primary.csv",
    "sheet_reliability.csv": FP / "sheets" / "sheet_reliability.csv",
    "sheet_rehearsal.csv": FP / "rehearsal" / "sheet_rehearsal.csv",
}
EVIDENCE_SHEETS = {"sample": FP / "evidence" / "sheets", "rehearsal": FP / "rehearsal" / "sheets"}
CHECKLISTS = FP / "instrument" / "checklists.jsonl"

# Fixed by D102 before any verdict or guess exists. The wrappers are the ones the environment
# writes (src/malha/env/env.py, `result`): "<rule id>: ", "adjudicated <warning id>: ", and
# the rule-set tag the pre-pass puts first in its own text. Rule ids are the families the
# engine and the pre-pass use. Each pattern is anchored at the start of what is left.
RULE_ID = r"(?:INV|L1|L2|L3|MALHA|PREPASS)-[A-Z0-9]+(?:-[A-Z0-9]+)*"
WRAPPERS = [
    ("confirmed_warning", re.compile(r"adjudicated\s+warn_\d+\s*:\s*")),
    ("rule_id", re.compile(RULE_ID + r"\s*:\s*")),
    ("rule_set", re.compile(r"(?:ocr_rules|book4|malha_rules(?:_book4)?)\s*:\s*")),
]
# anywhere in a text (rule ids in capitals, the words in any case): what must not be left for a reader
MARKER = re.compile(
    r"(?i:adjudicated\s+warn_\d+|\bwarn_\d+\b|\bocr_rules\b|\bmalha_rules\w*|\bpr[eé]-?pass\w*)"
    r"|\b" + RULE_ID + r"\b")
NO_TEXT = ("The finding carries no explanatory text: the claim is the class and the "
           "citations alone.")


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _dump(o) -> str:
    return json.dumps(o, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


# ---------------------------------------------------------------------------
# the view
# ---------------------------------------------------------------------------
def blind_detail(detail: str) -> str:
    """The claim text without the pipeline's wrapper. Wrappers are taken off the front until
    none is left; text without one is returned unchanged, byte for byte."""
    rest = detail
    while True:
        for _name, pat in WRAPPERS:
            m = pat.match(rest)
            if m:
                rest = rest[m.end():]
                break
        else:
            return rest


def scan(text: str) -> bool:
    """Does the text carry a wrapper word anywhere?"""
    return MARKER.search(text) is not None


def blind_row(row: dict) -> dict:
    return {**{k: row[k] for k in ISSUED}, "detail": blind_detail(row["detail"])}


def _quote(detail: str) -> str:
    return "> " + detail.replace("\n", "\n> ")


def blind_sheet_md(md: str, detail: str) -> str:
    """An evidence sheet as the reviewer is shown it: the claim's quoted text replaced by the
    view, everything else as committed. `detail` is the claim text as issued."""
    view = blind_detail(detail)
    if view == detail:
        return md
    q = _quote(detail)
    if md.count(q) != 1:
        raise SystemExit("an evidence sheet does not quote its issued claim exactly once; "
                         "rebuild the evidence before using the blind view")
    return md.replace(q, _quote(view) if view.strip() else NO_TEXT)


def read_issued(path: Path) -> list[dict]:
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def _csv(rows: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=ISSUED, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()


def shown_sheets(which: str) -> dict[str, str]:
    """Every evidence sheet of a set as a reviewer is shown it, by file name."""
    src = SOURCES["sheet_primary.csv" if which == "sample" else "sheet_rehearsal.csv"]
    out = {}
    for r in read_issued(src):
        name = f"{int(r['audit_order']):03d}_{r['fp_id']}.md"
        p = EVIDENCE_SHEETS[which] / name
        if p.is_file():
            out[name] = blind_sheet_md(p.read_text(), r["detail"])
    return out


def build() -> tuple[dict[str, str], list[str]]:
    """The committed files of the view, and what is wrong with it (a wrapper word left
    somewhere a reviewer reads)."""
    files, problems, sets = {}, [], {}
    for name, src in SOURCES.items():
        rows = [blind_row(r) for r in read_issued(src)]
        text = _csv(rows)
        files[f"{OUT_DIR}/{name}"] = text
        left = sum(scan(r["detail"]) for r in rows)
        if left:
            problems.append(f"{name}: {left} rows still carry a wrapper word")
        sets[name] = {"source": str(src.relative_to(REPO)), "source_sha256": sha256_file(src),
                      "sha256": hashlib.sha256(text.encode()).hexdigest(), "n_rows": len(rows),
                      "n_rows_with_a_wrapper_word_left": left}
    shown = {}
    for which in EVIDENCE_SHEETS:
        pages = shown_sheets(which)
        left = sum(scan(t) for t in pages.values())
        if left:
            problems.append(f"{which}: {left} evidence sheets still carry a wrapper word "
                            "as shown")
        shown[which] = {"n_sheets": len(pages), "n_with_a_wrapper_word_left": left}
    n_steps = sum(scan(line) for line in CHECKLISTS.read_text().splitlines())
    if n_steps:
        problems.append(f"checklists.jsonl: {n_steps} items carry a wrapper word")
    files[f"{OUT_DIR}/BLIND_VIEW_MANIFEST.json"] = _dump({
        "schema": SCHEMA, "generated_by": SCRIPT, "status": "post_hoc", "decision": DECISION,
        "view": VIEW,
        "evidential_status": ("a presentation of the issued claims for the reviewer. It holds "
                              "no verdict, changes no issued file and is not a result about "
                              "any arm"),
        "what": ("the sheets with the wrapper the pipeline writes in front of a handed-over "
                 "finding removed from the claim text; one function, applied to every row, "
                 "reading the claim text only"),
        "rule": {"wrappers_removed_from_the_front": [n for n, _p in WRAPPERS],
                 "applied_to": "every row of every set",
                 "rule_sha256": hashlib.sha256("\n".join(
                     [p.pattern for _n, p in WRAPPERS] + [MARKER.pattern]).encode()).hexdigest()},
        "never_read": ["sheets/key.csv", "fp_population.jsonl", "verdicts/", "a world's files"],
        "not_written": ["which rows changed", "a per-item hash of the issued claim",
                        "an arm, a category or an origin"],
        "sheets": sets, "evidence_sheets_as_shown": shown,
        "checklist_items_with_a_wrapper_word": n_steps,
        "verdicts_are_filed_on": ("the issued sheet (sheets/sheet_*.csv), claim text as "
                                  "issued; scripts/fp_review.py writes it"),
        "ok": not problems,
    })
    return files, problems


# ---------------------------------------------------------------------------
# the local reading packet, in the view
# ---------------------------------------------------------------------------
def write_packet(out: Path, pool: Path) -> int:
    """The HTML reading packet of D071 with every page in the view. Reads the committed
    evidence; needs the regenerated worlds for the scan images, like the D071 packet."""
    E = _load("build_v22_fp_evidence")
    evs = [json.loads(x) for x in (FP / "evidence" / "evidence.jsonl").read_text().splitlines()]
    pages = shown_sheets("sample")
    files = {f"{E.OUT_DIR}/sheets/{E.sheet_name(e)}": pages[E.sheet_name(e)] for e in evs}
    return E.write_packet(out, pool, evs, files)


def packet_check(packet: Path) -> dict:
    """The D092 packet check, and: every page is the sheet as shown in the view, and no page
    carries a wrapper word."""
    R = _load("fp_review")
    base = R.packet_check(packet)
    pages = shown_sheets("sample")
    not_view, wrapper = [], []
    for name, md in sorted(pages.items()):
        p = packet / (name[:-3] + ".html")
        if not p.is_file():
            continue
        text = p.read_text()
        if html.escape(md) not in text:
            not_view.append(name[:-3])
        if scan(html.unescape(text)):
            wrapper.append(name[:-3])
    idx = packet / "index.html"
    index_wrapper = idx.is_file() and scan(html.unescape(idx.read_text()))
    return {**base, "view": VIEW,
            "what": base["what"] + "; and every page is the sheet as shown in the blind view, "
                                   "with no wrapper word on any page",
            "n_pages_not_in_the_view": len(not_view), "n_pages_with_a_wrapper_word": len(wrapper),
            "index_has_a_wrapper_word": bool(index_wrapper),
            "ok": base["ok"] and not (not_view or wrapper or index_wrapper)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", nargs="?", choices=["build", "packet", "packet-check"],
                    default="build")
    ap.add_argument("--check", action="store_true", help="fail if the committed view is stale")
    ap.add_argument("--pool", help="packet: the regenerated worlds")
    ap.add_argument("--out", help="packet: where to write it")
    ap.add_argument("--packet", help="packet-check: the packet to check")
    a = ap.parse_args(argv)
    if a.cmd == "packet":
        if not (a.pool and a.out):
            ap.error("packet needs --pool <scratch> --out <dir>")
        n = write_packet(Path(a.out), Path(a.pool))
        print(f"blind packet: {a.out} ({n} scans copied)")
        a.cmd, a.packet = "packet-check", a.out
    if a.cmd == "packet-check":
        if not a.packet:
            ap.error("packet-check needs --packet <dir>")
        rep = packet_check(Path(a.packet))
        print(json.dumps({k: (len(v) if isinstance(v, list) else v) for k, v in rep.items()
                          if k != "what"}, indent=1, sort_keys=True))
        print("fp blind packet: " + ("ok" if rep["ok"] else "FAIL"))
        return 0 if rep["ok"] else 1
    files, problems = build()
    stale = [p for p, t in files.items() if not (REPO / p).is_file() or (REPO / p).read_text() != t]
    for p in problems:
        print(f"wrapper left: {p}")
    if a.check:
        for p in stale:
            print(f"stale: {p}")
        print("fp blind view: " + ("FAIL" if stale or problems else "ok"))
        return 1 if stale or problems else 0
    if problems:
        print("fp blind view: FAIL; nothing written")
        return 1
    for p, t in files.items():
        (REPO / p).parent.mkdir(parents=True, exist_ok=True)
        (REPO / p).write_text(t)
    print(f"wrote {len(files)} files ({len(stale)} changed) under {OUT_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
