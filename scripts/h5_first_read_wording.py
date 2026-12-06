"""The H5 sentences of the first-read files say what the decision field says (D206, post hoc).

    uv run python scripts/h5_first_read_wording.py build --write   # the record
    uv run python scripts/h5_first_read_wording.py check           # write nothing; exit 1 on any failure

The wave-13 verifier's non-blocking finding 2: the first screen of `README.md` said that
without the date-format class the agent "is not cheaper". The field is `not_resolved`: the
mean is against the agent and the interval includes zero. "Not cheaper" is true of the
mean and reads as a direction; the registered rule gives none. This script writes each
clause from the `decision` of the contrast it is about, and holds the two files to it:

  clause_present      every clause this script derives from a field is in the passage of
                      the file that carries it (README first screen, the v2.2 line of
                      llms.txt), in these words;
  no_stray_direction  with the derived clauses taken out, the passage holds no word of
                      direction (DIRECTION). A clause that gives a direction to a contrast
                      whose field is `not_resolved`, or the reverse, is therefore refused:
                      the field would derive another clause and the old one is left over;
  figures             the two unresolved slices are quoted in the v2.2 section of the
                      README with the point, interval and world counts of the artifact,
                      formatted here.

A `not_resolved` contrast is worded the same in both directions: neither "the agent is
not cheaper" nor "the floor is not cheaper". The sign of the mean and the fact that the
interval includes zero are said beside it, from the fields, and are not a reading.

What is typed: the three clauses of VOCABULARY, the words around them, DIRECTION, the
passage anchors. Every count, sign, interval and decision is read. D215 extends the same
rule to the paper and the blog: each unresolved contrast there carries the same derived
words, with the paper's generated interval macros or the blog's artifact-formatted interval
beside them, and the anchored H5 windows are refused a stray word of direction in either
direction. D235 extends the same field-derived rule to the release-metadata abstract in
`CITATION.cff`, the deposit description in `.zenodo.json`, and the copy-ready arXiv
abstract field: each carries the exact unresolved-contrast clause or the clause another
decision derives, and neither `not cheaper` nor `not dearer` is accepted there while the
field is `not_resolved`. Nothing is decided, adopted, tagged, uploaded or submitted, and
no registered reading or number changes.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D235"            # the lane's number; the integration may renumber
EXTENDS = "D206"
LANE = "release-metadata-not-cheaper-wording-repair"
OUT_DIR = "results/audit/h5_first_read_wording"
RECORD = f"{OUT_DIR}/wording.json"
SCHEMA = "malha-h5-first-read-wording/3"
H5_SPLIT = "results/v22/h5_decomposition.json"
DATE_FLOOR = "results/v22/posthoc_date_floor/date_floor_counterfactual.json"
README = "README.md"
LLMS = "llms.txt"
PAPER = "paper/malha.tex"
BLOG = "paper/blog.md"
PAPER_BLOG = (PAPER, BLOG)
CITATION = "CITATION.cff"
ZENODO = ".zenodo.json"
ABSTRACT_FIELD = "paper/arxiv/ABSTRACT_FIELD.txt"
METADATA_FILES = (CITATION, ZENODO, ABSTRACT_FIELD)

# the decision of a floor-minus-agent contrast -> the only words used for it
VOCABULARY = {
    "supported_direction": "the agent is cheaper",
    "opposite_direction": "the floor is cheaper",
    "not_resolved": "the contrast is not resolved in either direction",
}
# a word that gives a contrast a direction; none may stand outside a derived clause
DIRECTION = re.compile(r"\b(?:cheaper|dearer|costlier|beats?|loses|wins|ahead|behind|better|worse)\b",
                       re.IGNORECASE)
# the wording this replaces (the sentence of D199), refused wherever the field is `not_resolved`
REPLACED = "without the date-format class it is not cheaper (post hoc)"
REFUSED_WHEN_UNRESOLVED = ("not cheaper", "not dearer")

README_BEGIN, README_END = "On the {n_worlds} reworded worlds (clean scans)", "That reading is exploratory."
LLMS_BEGIN = "on the subtle-wording slice (H5)"
V22_HEAD = "- **H5 (subtle-wording slice, clean scans):"


def load(rel: str, root: Path = ROOT):
    return json.loads((root / rel).read_text())


def flat(s: str) -> str:
    return " ".join(s.split())


def signed(x: float) -> str:
    return f"{round(x):+,}"


def interval(c: dict) -> str:
    return f"{signed(c['point'])} [{signed(c['ci95'][0])}, {signed(c['ci95'][1])}]"


# --- the fields ----------------------------------------------------------------------------------

def fields(split: dict, floor: dict) -> dict:
    c = split["contrasts"]
    return {
        "registered": {"source": H5_SPLIT, "path": "contrasts.registered_all_classes",
                       **_pick(c["registered_all_classes"])},
        "without_date_class": {"source": H5_SPLIT, "path": "contrasts.without_surface_form_class",
                               **_pick(c["without_surface_form_class"])},
        "worlds_without_date_defect": {"source": H5_SPLIT,
                                       "path": "contrasts.worlds_without_surface_form_defect",
                                       **_pick(c["worlds_without_surface_form_defect"])},
        "date_tolerant_floor": {"source": DATE_FLOOR,
                                "path": "d058_proxy_vs_measurement.measured_date_tolerant_floor",
                                **_pick(floor["d058_proxy_vs_measurement"]["measured_date_tolerant_floor"])},
    }


def _pick(c: dict) -> dict:
    keys = ("decision", "point", "ci95", "excludes_zero", "n_a_cheaper", "n_b_cheaper", "n_worlds", "status")
    return {k: c[k] for k in keys if k in c}


def reading(c: dict) -> str:
    """The words of one contrast. A decision this script has no words for is an error, not a guess."""
    d = c["decision"]
    if d not in VOCABULARY:
        raise ValueError(f"no wording for decision `{d}`")
    lo, hi = c["ci95"]
    includes_zero = lo <= 0 <= hi
    if (d == "not_resolved") != includes_zero or c.get("excludes_zero") == includes_zero:
        raise ValueError(f"decision `{d}` does not agree with the interval [{lo}, {hi}]")
    return VOCABULARY[d]


def beside(c: dict) -> str:
    """What is said beside an unresolved contrast: the sign of the mean, and that zero is inside."""
    if c["decision"] != "not_resolved":
        return ""
    if c["point"] == 0:
        return "; the mean is zero"
    side = "against" if c["point"] < 0 else "for"
    return f"; the mean is {side} the agent and its interval includes zero"


def clauses(split: dict, floor: dict) -> dict:
    """file -> {clause: the field it is derived from}. The text of each is a function of the fields."""
    f = fields(split, floor)
    sem = split["groups"]["semantic"]
    reg, wo, tol = f["registered"], f["without_date_class"], f["date_tolerant_floor"]
    readme, llms = {}, {}
    # the registered contrast: "the text agent is cheaper than ..." is written only when it is
    if reg["decision"] == "supported_direction":
        readme["the text agent is cheaper than the frozen rules"] = "registered"
        llms["the text agent is cheaper than the frozen floors"] = "registered"
    elif reg["decision"] == "opposite_direction":
        readme["the frozen rules are cheaper than the text agent"] = "registered"
        llms["the frozen floors are cheaper than the text agent"] = "registered"
    else:
        readme["the registered contrast is not resolved in either direction"] = "registered"
        llms["the registered contrast is not resolved in either direction"] = "registered"
    readme[(f"on the semantically reworded classes it finds {sem['tp_b']} of {sem['defects']} defects, "
            f"without the date-format class {reading(wo)} (post hoc{beside(wo)})")] = "without_date_class"
    llms[f"without the date-format class {reading(wo)} (post hoc, `{H5_SPLIT}`)"] = "without_date_class"
    if tol["decision"] == "not_resolved":
        readme["against the same rules given a parser for that format (post hoc) the registered direction "
               "is not resolved"] = "date_tolerant_floor"
        llms["the registered direction is not resolved"] = "date_tolerant_floor"
    else:
        tail = f"given a parser for that format (post hoc) {reading(tol)}"
        readme[f"against the same rules {tail}"] = "date_tolerant_floor"
        llms[f"against the same floor {tail}"] = "date_tolerant_floor"
    return {README: readme, LLMS: llms}


def figures(split: dict, floor: dict) -> dict:
    """Strings of the v2.2 section of the README about the two unresolved slices, from the fields."""
    f = fields(split, floor)
    wo, nd = f["without_date_class"], f["worlds_without_date_defect"]
    return {
        f"without the date-format class the contrast is {interval(wo)} (agent cheaper in "
        f"{wo['n_b_cheaper']} worlds, floor in {wo['n_a_cheaper']})": "without_date_class",
        f"in the {nd['n_worlds']} without, {interval(nd)}": "worlds_without_date_defect",
    }


# --- the paper and the blog -----------------------------------------------------------------------

def canon(s: str) -> str:
    return flat(s).lower()


def blog_interval(c: dict) -> str:
    """The contrast's own figures, in the units and sign convention of the split artifact."""
    return f"{interval(c)} BRL per world, floor loss minus agent loss"


def paper_blog_clauses(split: dict, floor: dict) -> dict:
    """Anchored clauses of the paper and the blog, derived from the same decision fields.

    The paper's intervals are the generated macros already printed beside the sentences;
    the blog has no macro layer, so its interval string is derived here in the split's own
    sign convention. A moved field derives another clause and the committed one is refused.
    """
    f = fields(split, floor)
    wo, tol = f["without_date_class"], f["date_tolerant_floor"]
    return {
        "paper_introduction_without_date_class": {
            "file": PAPER, "field": "without_date_class",
            "clause": (f"without the date-format class {reading(wo)} "
                       f"(\\vttHfiveNoSurfDelta{{}} \\vttHfiveNoSurfCI{{}}, post hoc{beside(wo)})")},
        "paper_introduction_date_tolerant_floor": {
            "file": PAPER, "field": "date_tolerant_floor",
            "clause": (f"against a floor that parses that format, run post hoc, {reading(tol)} "
                       f"(\\vphDateTolDelta{{}} \\vphDateTolCI{{}}{beside(tol)})")},
        "paper_results_without_date_class": {
            "file": PAPER, "field": "without_date_class",
            "clause": (f"with the date-format class set aside, {reading(wo)} "
                       f"(\\vttHfiveNoSurfDelta{{}} \\vttHfiveNoSurfCI{{}}, post hoc{beside(wo)})")},
        "paper_results_date_tolerant_floor": {
            "file": PAPER, "field": "date_tolerant_floor",
            "clause": (f"for a floor given a parser for that format, {reading(tol)} "
                       f"(\\vphDateTolDelta{{}} \\vphDateTolCI{{}}, post hoc{beside(tol)})")},
        "blog_without_date_class": {
            "file": BLOG, "field": "without_date_class",
            "clause": (f"with the date-format class set aside (a post hoc reading), {reading(wo)} "
                       f"({blog_interval(wo)}{beside(wo)})")},
        "blog_date_tolerant_floor": {
            "file": BLOG, "field": "date_tolerant_floor",
            "clause": (f"when the floor is given a parser for that date format and rerun, also post hoc, "
                       f"{reading(tol)} ({blog_interval(tol)}{beside(tol)})")},
    }


# narrow H5 passages in which no direction may stand outside the derived clauses. The
# registered H5 direction is outside these windows; these are only the two post-hoc contrasts.
PB_WINDOWS = {
    "paper_introduction": {
        "file": PAPER,
        "start": "on the semantically reworded classes the agent finds",
        "end": "The oracle guard of this study failed",
        "clauses": ("paper_introduction_without_date_class", "paper_introduction_date_tolerant_floor"),
    },
    "paper_results": {
        "file": PAPER,
        "start": "classes whose meaning was reworded it finds",
        "end": "The objection therefore",
        "clauses": ("paper_results_without_date_class", "paper_results_date_tolerant_floor"),
    },
    "blog_v22": {
        "file": BLOG,
        "start": "with the date-format class set aside",
        "end": "That split is of the mean",
        "clauses": ("blog_without_date_class", "blog_date_tolerant_floor"),
    },
}


def scan_paper_blog(rows: dict, texts: dict[str, str]) -> tuple[list[str], dict]:
    """(problems, audit) of the exact clauses and the narrow windows around them."""
    bad, audit = [], {}
    for key, row in rows.items():
        present = canon(row["clause"]) in texts[row["file"]]
        if not present:
            bad.append(f"{row['file']}: the anchored H5 clause `{row['clause']}` is absent "
                       f"(`{row['field']}`; the decision field derives another wording)")
        audit[key] = {**row, "present": present}
    windows = {}
    for name, w in PB_WINDOWS.items():
        text = texts[w["file"]]
        start, end = canon(w["start"]), canon(w["end"])
        si = text.find(start)
        ei = text.find(end, si + len(start)) if si >= 0 else -1
        row = {"file": w["file"], "start": w["start"], "end": w["end"], "present": si >= 0 and ei >= 0,
               "clauses": list(w["clauses"]), "words_of_direction_outside_a_derived_clause": []}
        if not row["present"]:
            bad.append(f"{w['file']}: the anchored H5 window `{name}` is missing its start or end")
        else:
            segment = text[si:ei]
            for ck in w["clauses"]:
                segment = segment.replace(canon(rows[ck]["clause"]), " ")
            row["words_of_direction_outside_a_derived_clause"] = [
                f"{m.group(0)} (…{segment[max(0, m.start() - 40):m.end() + 20].strip()}…)"
                for m in DIRECTION.finditer(segment)]
            for word in row["words_of_direction_outside_a_derived_clause"]:
                bad.append(f"{w['file']}: the anchored H5 window `{name}` gives a direction outside "
                           f"a clause derived from a field: {word}")
        windows[name] = row
    return bad, {"clauses": audit, "windows": windows}


def paper_blog_problems(paper: str, blog: str, split: dict, floor: dict) -> list[str]:
    try:
        rows = paper_blog_clauses(split, floor)
    except ValueError as e:
        return [f"{H5_SPLIT}: {e}"]
    texts = {PAPER: canon(paper), BLOG: canon(blog)}
    bad, _ = scan_paper_blog(rows, texts)
    f = fields(split, floor)
    if f["without_date_class"]["decision"] == "not_resolved":
        for file, text in texts.items():
            for phrase in REFUSED_WHEN_UNRESOLVED:
                if phrase in text:
                    bad.append(f"{file}: says `{phrase}` where the field is not_resolved")
    return bad


# --- release metadata and the copy-ready abstract field -------------------------------------------

def cff_abstract(text: str) -> str:
    """The folded abstract scalar of this repository's simple CITATION.cff."""
    lines, inside = [], False
    for line in text.splitlines():
        if line.startswith("abstract:"):
            inside = line.partition(":")[2].strip() == ">-"
            if not inside:
                return flat(line.partition(":")[2])
            continue
        if inside:
            if line.startswith("  "):
                lines.append(line.strip())
            elif line.strip():
                break
    return flat(" ".join(lines))


def metadata_surface_texts(root: Path = ROOT) -> dict[str, str]:
    """Only the fields a reader or submission form would read as the abstract/summary."""
    zenodo = json.loads((root / ZENODO).read_text())
    return {
        CITATION: cff_abstract((root / CITATION).read_text()),
        ZENODO: flat(str(zenodo.get("description", ""))),
        ABSTRACT_FIELD: flat((root / ABSTRACT_FIELD).read_text()),
    }


def metadata_clause(split: dict, floor: dict) -> str:
    """The exact H5 sentence release metadata may carry, derived from the decision field."""
    c = fields(split, floor)["without_date_class"]
    return f"with the date-format class set aside, {reading(c)} (post hoc{beside(c)})"


def scan_metadata(texts: dict[str, str], split: dict, floor: dict) -> tuple[list[str], dict]:
    try:
        clause = metadata_clause(split, floor)
    except ValueError as e:
        return [f"{H5_SPLIT}: {e}"], {}
    bad, rows = [], {}
    for rel in METADATA_FILES:
        text = canon(texts.get(rel, ""))
        present = canon(clause) in text
        rows[rel] = {"clause": clause, "field": "without_date_class", "present": present,
                     "not_cheaper_occurrences": len(re.findall(r"\bnot cheaper\b", text)),
                     "not_dearer_occurrences": len(re.findall(r"\bnot dearer\b", text))}
        if not present:
            bad.append(f"{rel}: does not carry `{clause}` (`without_surface_form_class` of "
                       f"{H5_SPLIT}: {split['contrasts']['without_surface_form_class']['decision']})")
    if split["contrasts"]["without_surface_form_class"]["decision"] == "not_resolved":
        for rel, row in rows.items():
            if row["not_cheaper_occurrences"] or row["not_dearer_occurrences"]:
                bad.append(f"{rel}: says `not cheaper` or `not dearer` where the field is not_resolved")
    return bad, {"clause": clause, "files": rows}


def metadata_problems(texts: dict[str, str], split: dict, floor: dict) -> list[str]:
    return scan_metadata(texts, split, floor)[0]


# --- the passages --------------------------------------------------------------------------------

def readme_passage(readme: str, split: dict) -> str | None:
    text = flat(readme)
    begin = README_BEGIN.format(n_worlds=split["contrasts"]["registered_all_classes"]["n_worlds"])
    if begin not in text:
        return None
    start = text.index(begin)
    end = text.find(README_END, start)
    return None if end < 0 else text[start:end]


def llms_passage(llms: str) -> str | None:
    for line in llms.split("\n"):
        if LLMS_BEGIN in line:
            return flat(line[line.index(LLMS_BEGIN):])
    return None


def v22_passage(readme: str) -> str | None:
    for line in readme.split("\n"):
        if line.startswith(V22_HEAD):
            return flat(line)
    return None


def stray(passage: str, held: list[str]) -> list[str]:
    """Words of direction left in a passage once every derived clause is taken out."""
    rest = passage
    for clause in sorted(held, key=len, reverse=True):
        rest = rest.replace(clause, " ")
    return [f"{m.group(0)} (…{rest[max(0, m.start() - 40):m.end() + 20].strip()}…)"
            for m in DIRECTION.finditer(rest)]


def prose_problems(readme: str, llms: str, split: dict, floor: dict) -> list[str]:
    bad = []
    try:
        want = clauses(split, floor)
        figs = figures(split, floor)
    except ValueError as e:
        return [f"{H5_SPLIT}: {e}"]
    f = fields(split, floor)
    for name, passage, where in ((README, readme_passage(readme, split), "the first screen"),
                                 (LLMS, llms_passage(llms), "the v2.2 line")):
        if passage is None:
            bad.append(f"{name}: {where} has no H5 passage between the anchors this script knows")
            continue
        for clause, key in want[name].items():
            if clause not in passage:
                bad.append(f"{name}: {where} does not carry `{clause}` (`{f[key]['path']}` of "
                           f"{f[key]['source']}: {f[key]['decision']})")
        for word in stray(passage, list(want[name])):
            bad.append(f"{name}: {where} gives a direction outside a clause derived from a field: {word}")
        if f["without_date_class"]["decision"] == "not_resolved":
            for phrase in REFUSED_WHEN_UNRESOLVED:
                if phrase in passage:
                    bad.append(f"{name}: {where} says `{phrase}` where the field is not_resolved")
    v22 = v22_passage(readme)
    if v22 is None:
        bad.append(f"{README}: no line `{V22_HEAD}`")
    else:
        for text, key in figs.items():
            if text not in v22:
                bad.append(f"{README}: the v2.2 H5 line does not carry `{text}` (`{f[key]['path']}`)")
    return bad


# --- the record ----------------------------------------------------------------------------------

def build(root: Path = ROOT) -> dict:
    split, floor = load(H5_SPLIT, root), load(DATE_FLOOR, root)
    readme, llms = (root / README).read_text(), (root / LLMS).read_text()
    paper, blog = (root / PAPER).read_text(), (root / BLOG).read_text()
    want = clauses(split, floor)
    passages = {README: readme_passage(readme, split), LLMS: llms_passage(llms)}
    pb_rows = paper_blog_clauses(split, floor)
    pb_texts = {PAPER: canon(paper), BLOG: canon(blog)}
    _, pb_scan = scan_paper_blog(pb_rows, pb_texts)
    metadata_texts = metadata_surface_texts(root)
    _, metadata_scan = scan_metadata(metadata_texts, split, floor)
    return {
        "schema": SCHEMA, "decision": DECISION, "extends": EXTENDS, "lane": LANE, "status": "post_hoc",
        "finding": ("wave-13 verifier, non-blocking 2, left by D206 in the paper and the blog; "
                    "wave-14 verifier, non-blocking 2; wave-16 verifier, non-blocking 3"),
        "convention": split["convention"],
        "fields": fields(split, floor),
        "vocabulary": VOCABULARY,
        "clauses_held": {name: [{"clause": c, "field": k, "present": bool(passages[name]) and c in passages[name]}
                                for c, k in cl.items()] for name, cl in want.items()},
        "words_of_direction_outside_a_derived_clause": {
            name: (stray(p, list(want[name])) if p else None) for name, p in passages.items()},
        "figures_held_in_the_v22_section": [
            {"text": t, "field": k, "present": t in (v22_passage(readme) or "")}
            for t, k in figures(split, floor).items()],
        "paper_blog": pb_scan,
        "release_metadata": metadata_scan,
        "not_cheaper_occurrences_in_the_paper_and_blog": {
            f: len(re.findall(r"\bnot cheaper\b", text)) for f, text in pb_texts.items()},
        "wording_replaced": {"text": REPLACED, "in_the_readme_now": REPLACED in flat(readme),
                             "why": "the field is not_resolved; `not cheaper` reads as a direction"},
        "not_held_here": [
            ("the sentence that opens the README's first screen (`No measured agent beats ...`): it is about "
             "both pools and is no single field"),
            "the v2.1 block and the other hypotheses of the v2.2 section",
            ("uses of a word of direction outside the narrow H5 windows of the paper and the blog, "
             "including the registered H5 direction and contrasts that are not these two post-hoc slices"),
        ],
        "not_done": [
            "no registered reading, number or interval changes; no episode is run or rescored",
            "no entry of the decision log is edited",
            "nothing is tagged, uploaded, deposited, submitted or opened as a pull request",
        ],
    }


def dumps(rec: dict) -> str:
    return json.dumps(rec, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def check(root: Path = ROOT) -> list[str]:
    split, floor = load(H5_SPLIT, root), load(DATE_FLOOR, root)
    bad = prose_problems((root / README).read_text(), (root / LLMS).read_text(), split, floor)
    bad += paper_blog_problems((root / PAPER).read_text(), (root / BLOG).read_text(), split, floor)
    bad += metadata_problems(metadata_surface_texts(root), split, floor)
    p = root / RECORD
    if not p.exists() or p.read_text() != dumps(build(root)):
        bad.append(f"{RECORD} is not what this script writes; run `make h5-first-read-wording`")
    return bad


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=("build", "check"))
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "build":
        rec = build()
        if a.write:
            (ROOT / OUT_DIR).mkdir(parents=True, exist_ok=True)
            (ROOT / RECORD).write_text(dumps(rec))
            print(f"h5 first-read wording: wrote {RECORD}")
        else:
            sys.stdout.write(dumps(rec))
        return 0
    bad = check()
    for b in bad:
        print(f"h5 first-read wording: {b}")
    if not bad:
        print(f"h5 first-read wording ({DECISION}): ok: the H5 clauses of {README}, {LLMS}, {PAPER}, {BLOG} "
              f"and {', '.join(METADATA_FILES)} are the ones the decision fields derive, no word of "
              "direction stands outside the anchored windows, the record is current")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
