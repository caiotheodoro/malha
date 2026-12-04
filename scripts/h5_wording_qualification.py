"""The "date format, not wording" sentences of the first-read files, held to their qualification
(D207, post hoc; closes non-blocking finding 3 of the wave-13 verifier).

    uv run python scripts/h5_wording_qualification.py build --write   # the record and its rendering
    uv run python scripts/h5_wording_qualification.py check           # write nothing; exit 1 on any failure

D183 crossed the date repair of the H5 cell with a semantic reference level and gave "the
registered margin rests on the date parser alone" the status `contradicted_under_reference_level`.
D199 carried that into README.md and llms.txt and left the paper, the blog and the heading
as written. Read by class, "the margin is a date format, not wording" is the split of the
mean. Read as "the wording did nothing to the floor" it is what the fields do not give. This
script holds every such sentence of SURFACES to one of three states:

  qualified in place     the sentence itself says the split is by class or of the mean;
  about the class        the sentence says what the rewording of one class is (the
                         registration's own row), and says nothing about the margin;
  qualified beside       a qualifier in the same file and, for the paper, the same region
                         (abstract, introduction, results section, conclusion, appendix),
                         whose every clause is read from a field of the committed artifacts.

What it refuses: a sentence matching TRIGGERS that is not inside a listed anchor (a new
unqualified sentence, or a listed one reworded without its anchor moving with it); a listed
anchor that is no longer in its file; a qualifier that is absent, outside its region, above
a sentence it is said to stand below, or that types a figure; a clause whose field no
longer says it; a status of D183 that moved. Where `pdftotext` is on the machine it also
reads paper/malha.pdf for PDF_PHRASES, so a PDF built before the paragraph was written fails;
without it `check` says the PDF was not read and `make arxiv-check` remains the gate that
compares the committed PDF with the source.

What is typed: SURFACES, TRIGGERS, the anchors, the clauses. No count or reading is typed;
the record holds no line number, hash or census of other files, so an unrelated commit does
not stale it. Nothing is decided, adopted, tagged, uploaded or pushed, and no registered
reading or number changes.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D207"            # the lane's number; the integration may renumber
LANE = "paper-blog-not-wording-qualification"
OUT_DIR = "results/audit/h5_wording_qualification"
RECORD = f"{OUT_DIR}/AUDIT.json"
DOC = f"{OUT_DIR}/AUDIT.md"
SCHEMA = "malha-h5-wording-qualification/1"
H5_SPLIT = "results/v22/h5_decomposition.json"
H5_CROSS = "results/v22_h5_interaction/h5_interaction.json"
CROSS_PATH = "results/v22_h5_interaction/SUMMARY.md"
PAPER, BLOG, README, LLMS, HANDOFF = "paper/malha.tex", "paper/blog.md", "README.md", "llms.txt", "docs/HANDOFF.md"
PDF = "paper/malha.pdf"
SURFACES = (PAPER, BLOG, README, LLMS, HANDOFF)

# what a "not wording" sentence looks like, on whitespace-collapsed text, case-insensitive
TRIGGERS = (
    r"not wording",
    r"about wording",
    r"not a meaning",
    r"margin\b[^.;]{0,80}\bdate[- ]format",
    r"pattern (?:stops matching|failed)",
    r"whole margin",
    r"more than all of",
)
# words by which a sentence qualifies itself
SELF_MARKS = ("split by class", "split of the mean", "on the mean", "of the mean")
IN_PLACE, CLASS_ROW = "in place", "about the class"

# the paper's regions: (name, start marker, end marker); a qualifier stands in the region of its anchors
PAPER_REGIONS = (
    ("abstract", r"\begin{abstract}", r"\end{abstract}"),
    ("introduction", r"\section{Introduction}", r"\section{Related work}"),
    ("v22", r"\label{sec:v22}", r"\section{Preliminary 8B trainability diagnostics}"),
    ("limitations", r"\section{Limitations}", r"\section{Conclusion}"),
    ("conclusion", r"\section{Conclusion}", r"\section*{Disclosures and availability}"),
    ("appendix", r"\appendix", None),
)

# clause id -> what must hold in the artifacts for the words to be written
def facts(split: dict, cross: dict) -> dict[str, bool]:
    f = cross.get("factorial", {})
    cell = lambda k: (f.get("cells", {}).get(k) or {}).get("decision")
    sem_level = f.get("levels", {}).get("semantic") or {}
    by_class = sem_level.get("frozen_floor_recall_original_wording_by_class") or {}
    sem = (split.get("groups") or {}).get("semantic") or {}
    return {
        "split_is_post_hoc": "contrasts on class slices" in ((split.get("status") or {}).get("post_hoc") or [])
            and cross.get("status") == "post_hoc",
        "no_interaction": status_of(cross, "components_add_up_without_interaction") == "licensed",
        "parser_alone_not_resolved": cell("tolerant|as_run") == "not_resolved",
        "credited_alone_not_resolved": cell("frozen|credited") == "not_resolved",
        "both_against_the_agent": cell("tolerant|credited") == "opposite_direction",
        "assumed_level_not_an_arm": str(sem_level.get("status", "")).startswith("assumed reference level"),
        "no_repaired_rule": "no rule repaired for the rewording exists" in str(sem_level.get("status", "")),
        "advantage_not_measured":
            status_of(cross, "agent_has_a_semantic_advantage_over_a_repaired_rule") == "not_measured",
        "floor_from_every_defect_to_none":
            bool(by_class) and all(v == "1" for v in by_class.values())
            and sorted(by_class) == sorted(sem.get("classes") or []) and sem.get("tp_a") == 0
            and (sem.get("defects") or 0) > 0,
        "three_semantic_classes": len(sem.get("classes") or []) == 3,
        "one_cell_one_arm": (cross.get("cell") or {}).get("n_worlds") == 30
            and isinstance((cross.get("cell") or {}).get("agent"), str),
        "always": True,
    }


# file -> qualifier id -> {region, below (must stand after its anchors), no_figure, clauses [(words, fact)]}
QUALIFIERS: dict[str, dict[str, dict]] = {
    PAPER: {
        "abstract_cross": {"region": "abstract", "below": True, "no_figure": True, "clauses": [
            ("That split by class is of the mean and is not a finding that the wording did nothing to the floor",
             "always"),
            ("credited with the recall it had on the semantic classes under the original wording",
             "floor_from_every_defect_to_none"),
            ("an assumed reference level and not an arm that ran", "assumed_level_not_an_arm"),
            (r"the floor leaves the registered margin unresolved with the stamp as it ran (post hoc, \S\ref{sec:v22})",
             "credited_alone_not_resolved"),
        ]},
        "introduction_cross": {"region": "introduction", "below": True, "no_figure": True, "clauses": [
            (("and neither is it against the frozen floor credited with the semantic recall it had before the "
             "rewording"), "credited_alone_not_resolved"),
            ("an assumed reference level and not an arm that ran", "assumed_level_not_an_arm"),
        ]},
        "v22_cross": {"region": "v22", "below": True, "no_figure": True, "clauses": [
            (r"\emph{The parser is not the only thing the margin rests on (post hoc, D183).}", "split_is_post_hoc"),
            ("the wording of the three semantic classes", "three_semantic_classes"),
            ("on which the floor found every defect under the original wording and finds none here",
             "floor_from_every_defect_to_none"),
            ("Crossed, the two add up with no interaction", "no_interaction"),
            ("With the date parser alone the registered margin is not resolved", "parser_alone_not_resolved"),
            ("no false positive added, it is not resolved either", "credited_alone_not_resolved"),
            ("with both it reads against the agent", "both_against_the_agent"),
            ("The credited level is an assumed reference level, not an arm that ran", "assumed_level_not_an_arm"),
            ("no rule repaired for the new wording exists in the tree", "no_repaired_rule"),
            ("whether the agent has an advantage over one is not measured", "advantage_not_measured"),
            ("are the split of the mean by class, not a finding that the wording did nothing to the floor", "always"),
            ("Not a registered reading, one cell, one agent arm", "one_cell_one_arm"),
            (r"\path{results/v22_h5_interaction/SUMMARY.md}", "always"),
        ]},
        "conclusion_cross": {"region": "conclusion", "below": True, "no_figure": True, "clauses": [
            ("The rewording also took the floor's recall on the semantic classes from every defect to none",
             "floor_from_every_defect_to_none"),
            ("an assumed reference level and not an arm that ran", "assumed_level_not_an_arm"),
            ("the floor leaves the margin unresolved with the stamp as it ran (post hoc)",
             "credited_alone_not_resolved"),
        ]},
        "appendix_cross": {"region": "appendix", "below": True, "no_figure": False, "clauses": [
            (("D183 is post hoc: the date repair of D065 crossed with a semantic reference level that is assumed "
             "and is not an arm"), "assumed_level_not_an_arm"),
            (r"which makes ``a date format, not a meaning'' a split of the mean by class (\S\ref{sec:v22})",
             "split_is_post_hoc"),
        ]},
    },
    BLOG: {
        "blog_cross": {"region": None, "below": True, "no_figure": True, "clauses": [
            ("That split is of the mean, and it is not a finding that the wording did nothing to the floor",
             "split_is_post_hoc"),
            (("the rewording also took the frozen floor from finding every defect of the three semantically "
             "reworded classes to finding none"), "floor_from_every_defect_to_none"),
            ("an assumed reference level and not an arm that ran", "assumed_level_not_an_arm"),
            ("the frozen floor leaves the same margin unresolved with the date stamp as it ran",
             "credited_alone_not_resolved"),
            ("with the date parser as well, the contrast reads against the agent", "both_against_the_agent"),
            (f"(post hoc, `{CROSS_PATH}`)", "split_is_post_hoc"),
            ("No rule repaired for the new wording exists in the tree", "no_repaired_rule"),
            ("whether the agent has an advantage over one is not measured", "advantage_not_measured"),
        ]},
    },
    README: {
        # the paragraph of D199; its clauses are held by scripts/w12_adversarial_audit.py, its place here
        "readme_cross": {"region": None, "below": True, "no_figure": False, "clauses": [
            ("**The parser is not the only thing that margin rests on (post hoc, D183).**", "split_is_post_hoc"),
            ("is the split of the mean by class, not a finding that the wording did nothing to the floor", "always"),
            ("the paper and the blog carry the same qualification in words, with no figure of the cross", "always"),
        ]},
    },
    LLMS: {},
    HANDOFF: {
        "handoff_cross": {"region": None, "below": True, "no_figure": False, "clauses": [
            (('"Not wording" is the split of the mean by class, post hoc, and not a finding that the wording did '
             "nothing to the floor"), "split_is_post_hoc"),
            ("an assumed reference level and not an arm", "assumed_level_not_an_arm"),
            ("the frozen floor leaves the same margin unresolved with the date stamp as it ran",
             "credited_alone_not_resolved"),
            (f"(D183, `{CROSS_PATH}`)", "always"),
        ]},
    },
}

# file -> anchors: the words around every trigger, and how each is qualified
ANCHORS: dict[str, list[dict]] = {
    PAPER: [
        {"text": "That margin is one class, and its rewording is a date format, not a meaning",
         "by": "abstract_cross"},
        {"text": "but the margin, split by class on the mean, is a date format the floor's stamp pattern does "
                 "not parse", "by": IN_PLACE},
        {"text": r"\paragraph{The subtle-wording slice: H5 is supported as registered, and the margin, split by "
                 "class, is a date format.}", "by": IN_PLACE},
        {"text": "more than all of it, because the other classes taken together are against the agent",
         "by": "v22_cross"},
        {"text": "The ranking inverts because the floor's pattern stops matching.", "by": "v22_cross"},
        {"text": "the registered margin is the price of one unparsed date format", "by": "v22_cross"},
        {"text": "Third, the reading ``the floor's pattern stops matching'' was put against the checks",
         "by": "v22_cross"},
        {"text": "the ranking inverts because of the one class where the agent lost nothing and the floor's "
                 "pattern failed", "by": "v22_cross"},
        {"text": "So ``the margin is a date format'', ``the floor's pattern stops matching'' and ``more than all "
                 "of it'' in the paragraphs above are the split of the mean by class", "by": IN_PLACE},
        {"text": "for one of the four the change is a date format, not a meaning", "by": CLASS_ROW},
        {"text": "its margin, split by class on the mean, comes from the date-format class", "by": IN_PLACE},
        {"text": "Split by class on the mean, the whole margin is a delivery-stamp date format",
         "by": IN_PLACE},
        {"text": "the prose no longer describes the H5 margin as a result about wording or meaning",
         "by": "appendix_cross"},
        {"text": "which makes ``a date format, not a meaning'' a split of the mean by class", "by": IN_PLACE},
    ],
    BLOG: [
        {"text": "Split by class, it is not a result about wording. The whole margin, on the mean, is one class "
                 "whose rewording is a delivery-stamp date format", "by": IN_PLACE},
    ],
    README: [
        {"text": "and on the mean the whole margin is a delivery-stamp date format", "by": IN_PLACE},
        {"text": "supported as registered, and the margin is a date format, not wording.**", "by": "readme_cross"},
        {"text": "changes a date format and not a meaning, and must be its own row", "by": CLASS_ROW},
        {"text": "more than all of it. On the three semantic classes", "by": "readme_cross"},
        {"text": "Four checks that could have contradicted \"the floor's pattern stops matching\" do not",
         "by": "readme_cross"},
        {"text": "**\"The whole margin\" is a reading of the mean (post hoc, D150).**", "by": IN_PLACE},
        {"text": "So \"a date format, not wording\" is the split of the mean by class", "by": IN_PLACE},
    ],
    LLMS: [
        {"text": "the whole margin is a delivery-stamp date format the floors do not parse, not wording "
                 "(`results/v22/h5_decomposition.json`); that split is of the mean and is post hoc",
         "by": IN_PLACE},
    ],
    HANDOFF: [
        {"text": "its margin is the date-format class `scan_cutoff_delivery`, not wording", "by": "handoff_cross"},
        {"text": "\"Not wording\" is the split of the mean by class", "by": IN_PLACE},
        {"text": "Read the share's interval there before saying the whole margin is the parser", "by": IN_PLACE,
         "marks": ("Read the share's interval there before saying",)},
    ],
}

# read in the text of the committed PDF with spaces and hyphens removed
PDF_PHRASES = (
    "The parser is not the only thing the margin rests on",
    "That split by class is of the mean and is not a finding that the wording did nothing to the floor",
    "are the split of the mean by class, not a finding that the wording did nothing to the floor",
    "The rewording also took the floor's recall on the semantic classes from every defect to none",
)


def load(rel: str, root: Path = ROOT):
    return json.loads((root / rel).read_text())


def status_of(cross: dict, sid: str) -> str | None:
    return next((s.get("status") for s in cross.get("framing", {}).get("sentences", []) if s.get("id") == sid), None)


def norm(text: str) -> str:
    """One line: quote prefixes of a markdown block dropped, every run of blank space one space."""
    return re.sub(r"\s+", " ", re.sub(r"(?m)^>[ \t]?", "", text)).strip()


def spans(text: str, needle: str) -> list[tuple[int, int]]:
    out, i = [], text.find(needle)
    while i >= 0:
        out.append((i, i + len(needle)))
        i = text.find(needle, i + 1)
    return out


def regions(file: str, text: str) -> dict[str, tuple[int, int]]:
    if file != PAPER:
        return {}
    out = {}
    for name, start, end in PAPER_REGIONS:
        a = text.find(start)
        b = text.find(end, a + 1) if (end and a >= 0) else len(text)
        if a >= 0 and b >= 0:
            out[name] = (a, b)
    return out


def region_of(regs: dict[str, tuple[int, int]], pos: int) -> str | None:
    return next((n for n, (a, b) in regs.items() if a <= pos < b), None)


def typed_figure(words: str) -> bool:
    return bool(re.search(r"\d", re.sub(r"D\d{3}|v22|[Hh]5", "", words)))


def file_problems(file: str, raw: str, fact: dict[str, bool]) -> tuple[list[str], dict]:
    """Problems of one file, and what was found in it (for the record)."""
    text, bad = norm(raw), []
    regs = regions(file, text)
    if file == PAPER:
        bad += [f"{file}: region `{n}` not found" for n, _, _ in PAPER_REGIONS if n not in regs]
    # qualifiers: every clause present, inside the region, its field still saying it
    q_span: dict[str, tuple[int, int] | None] = {}
    q_rows = []
    for qid, q in QUALIFIERS[file].items():
        lo, hi = regs.get(q["region"], (0, len(text))) if q["region"] else (0, len(text))
        found, ok = [], True
        for words, key in q["clauses"]:
            at = [s for s in spans(text, norm(words)) if lo <= s[0] < hi]
            if not at:
                where = f" in region `{q['region']}`" if q["region"] else ""
                bad.append(f"{file}: qualifier `{qid}` does not say `{words}`{where}")
                ok = False
                continue
            found.append(at[0])
            if not fact.get(key, False):
                bad.append(f"{file}: qualifier `{qid}`: `{words}` is not what the artifacts hold (`{key}`)")
            if q["no_figure"] and typed_figure(words):
                bad.append(f"{file}: qualifier `{qid}`: the clause `{words}` types a figure")
        q_span[qid] = (min(a for a, _ in found), max(b for _, b in found)) if ok and found else None
        whole = q["no_figure"] and q_span[qid] and qid in ("v22_cross", "blog_cross")
        if whole and typed_figure(re.sub(r"\\(?:path|ref)\{[^}]*\}|`[^`]*`", "",
                                         text[q_span[qid][0]:q_span[qid][1]])):
            bad.append(f"{file}: qualifier `{qid}` types a figure")
        q_rows.append({"id": qid, "region": q["region"], "present": q_span[qid] is not None,
                       "clauses": [{"words": w, "holds_when": k, "holds": bool(fact.get(k, False))}
                                   for w, k in q["clauses"]]})
    # anchors: present, and qualified as listed
    covered: list[tuple[int, int]] = []
    a_rows = []
    for a in ANCHORS[file]:
        words, by = norm(a["text"]), a["by"]
        at = spans(text, words)
        row = {"words": a["text"], "qualified": by, "occurrences": len(at),
               "regions": sorted({region_of(regs, s[0]) or "" for s in at} - {""})}
        a_rows.append(row)
        if not at:
            bad.append(f"{file}: the listed sentence `{a['text']}` is not in the file; if it was reworded, "
                       "its anchor and its qualification move with it")
            continue
        covered += at
        if by == IN_PLACE:
            if not any(m in words for m in a.get("marks", SELF_MARKS)):
                bad.append(f"{file}: `{a['text']}` is listed as qualified in place and carries none of "
                           f"{', '.join(SELF_MARKS)}")
        elif by == CLASS_ROW:
            if "margin" in words.lower():
                bad.append(f"{file}: `{a['text']}` is listed as a sentence about the class and names the margin")
        elif by not in QUALIFIERS[file]:
            bad.append(f"{file}: `{a['text']}` names a qualifier `{by}` this file does not have")
        elif q_span.get(by) is not None:
            q = QUALIFIERS[file][by]
            for s in at:
                if q["region"] and region_of(regs, s[0]) != q["region"]:
                    bad.append(f"{file}: `{a['text']}` stands in region `{region_of(regs, s[0])}`, its "
                               f"qualifier `{by}` in `{q['region']}`")
                if q["below"] and q_span[by][0] < s[0]:
                    bad.append(f"{file}: qualifier `{by}` stands above `{a['text']}`, which it is said to "
                               "stand below")
    # triggers: every match inside a listed anchor
    counts = {}
    for pat in TRIGGERS:
        hits = list(re.finditer(pat, text, re.IGNORECASE))
        counts[pat] = len(hits)
        for m in hits:
            if not any(a <= m.start() and m.end() <= b for a, b in covered):
                ctx = text[max(0, m.start() - 60):m.end() + 40]
                bad.append(f"{file}: a sentence that matches `{pat}` is in no listed anchor: `…{ctx}…`")
    return bad, {"anchors": a_rows, "qualifiers": q_rows, "trigger_matches": counts}


def read_surfaces(root: Path = ROOT) -> dict[str, str]:
    return {f: (root / f).read_text() for f in SURFACES}


def problems(texts: dict[str, str], split: dict, cross: dict) -> list[str]:
    bad = []
    if status_of(cross, "margin_rests_on_the_parser_alone") != "contradicted_under_reference_level":
        bad.append(f"{H5_CROSS}: `margin_rests_on_the_parser_alone` is no longer contradicted under the "
                   "reference level; the sentences this script holds need a new dated entry")
    fact = facts(split, cross)
    for f in SURFACES:
        bad += file_problems(f, texts[f], fact)[0]
    return bad


def squeeze(s: str) -> str:
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    s = s.replace("ﬁ", "fi").replace("ﬂ", "fl").replace("ﬀ", "ff").replace("ﬃ", "ffi").replace("ﬄ", "ffl")
    return re.sub(r"[\s\-\u00ad\u2010\u2011]+", "", s)


def pdf_problems(root: Path = ROOT) -> list[str] | None:
    """None when the PDF cannot be read on this machine (no pdftotext)."""
    if not shutil.which("pdftotext"):
        return None
    r = subprocess.run(["pdftotext", str(root / PDF), "-"], capture_output=True, text=True, check=False)
    if r.returncode != 0:
        return [f"{PDF}: pdftotext exited {r.returncode}"]
    have = squeeze(r.stdout)
    return [f"{PDF}: does not carry `{p}`; it was built from a source without the qualification"
            for p in PDF_PHRASES if squeeze(p) not in have]


def build(root: Path = ROOT) -> dict:
    split, cross = load(H5_SPLIT, root), load(H5_CROSS, root)
    fact = facts(split, cross)
    texts = read_surfaces(root)
    return {
        "schema": SCHEMA, "decision": DECISION, "lane": LANE, "status": "post_hoc",
        "closes": "non-blocking finding 3 of the wave-13 verifier: the paper and the blog carried the "
                  "`not wording` sentences that D199 qualified only in README.md and llms.txt",
        "sources": {"split": H5_SPLIT, "cross": H5_CROSS, "figures_generated_in": CROSS_PATH},
        "status_of_margin_rests_on_the_parser_alone": status_of(cross, "margin_rests_on_the_parser_alone"),
        "facts_read": {k: v for k, v in sorted(fact.items()) if k != "always"},
        "triggers": list(TRIGGERS),
        "states": {IN_PLACE: "the sentence carries one of: " + ", ".join(SELF_MARKS),
                   CLASS_ROW: "the sentence says what the rewording of one class is and does not name the margin",
                   "<qualifier id>": "a qualifier of the same file (and, in the paper, the same region), "
                                     "every clause read from a field"},
        "surfaces": {f: file_problems(f, texts[f], fact)[1] for f in SURFACES},
        "pdf": {"file": PDF, "phrases_read_when_pdftotext_is_present": list(PDF_PHRASES),
                "not_in_this_record": "whether the PDF was read: that depends on the machine, and `check` "
                                      "prints it"},
        "not_done": [
            "no figure of the cross is typed into the paper or the blog; they stay in the generated summary",
            "no registered reading, number, table or macro changes; no episode is run or rescored",
            ("the README heading `the margin is a date format, not wording` is left as written and is "
            "listed as qualified by the paragraph below it"),
            "nothing is deposited, submitted, uploaded or tagged",
        ],
    }


def dumps(rec: dict) -> str:
    return json.dumps(rec, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def render(rec: dict) -> str:
    out = [(f"# POST HOC — the \"date format, not wording\" sentences and what qualifies each "
           f"({rec['decision']}, lane `{rec['lane']}`)"), "",
           "Generated by `scripts/h5_wording_qualification.py` from the files named and the committed "
           f"artifacts `{rec['sources']['split']}` and `{rec['sources']['cross']}`. No registered reading or "
           "number changes. Closes " + rec["closes"] + ".", "",
           (f"Status of \"the registered margin rests on the date parser alone\" in the cross: "
           f"`{rec['status_of_margin_rests_on_the_parser_alone']}`."), "",
           "## What the clauses rest on", "", "| fact | holds |", "|---|---|"]
    out += [f"| `{k}` | {'yes' if v else 'no'} |" for k, v in rec["facts_read"].items()]
    for f, s in rec["surfaces"].items():
        out += ["", f"## `{f}`", "", "| sentence | occurrences | where | qualified |", "|---|---|---|---|"]
        out += [f"| {a['words'].replace('|', chr(92) + '|')} | {a['occurrences']} | "
                f"{', '.join(a['regions']) or '-'} | {a['qualified']} |" for a in s["anchors"]]
        for q in s["qualifiers"]:
            out += ["", f"Qualifier `{q['id']}`" + (f" (region `{q['region']}`)" if q["region"] else "") +
                    f", present: {'yes' if q['present'] else 'no'}.", ""]
            out += [f"- `{c['words']}` — `{c['holds_when']}`: {'holds' if c['holds'] else 'does not hold'}"
                    for c in q["clauses"]]
    out += ["", "## Not done", ""] + [f"- {n}" for n in rec["not_done"]]
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--write", action="store_true")
    sub.add_parser("check")
    args = ap.parse_args(argv)
    rec = build()
    bad = problems(read_surfaces(), load(H5_SPLIT), load(H5_CROSS))
    pdf = pdf_problems()
    bad += pdf or []
    if args.cmd == "build":
        if args.write:
            (ROOT / OUT_DIR).mkdir(parents=True, exist_ok=True)
            (ROOT / RECORD).write_text(dumps(rec))
            (ROOT / DOC).write_text(render(rec))
            print(f"h5 wording qualification: wrote {RECORD} and {DOC}")
        else:
            sys.stdout.write(dumps(rec))
    else:
        for rel, want in ((RECORD, dumps(rec)), (DOC, render(rec))):
            p = ROOT / rel
            if not p.is_file() or p.read_text() != want:
                bad.append(f"{rel}: not what `build --write` writes")
    for line in bad:
        print(f"h5 wording qualification: FAIL {line}", file=sys.stderr)
    print("h5 wording qualification: " + ("the PDF was not read (no pdftotext on this machine); "
          "`make arxiv-check` compares it with the source" if pdf is None else f"{PDF} read"))
    if not bad:
        print(f"h5 wording qualification: ok ({sum(len(ANCHORS[f]) for f in SURFACES)} listed sentences in "
              f"{len(SURFACES)} files)")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
