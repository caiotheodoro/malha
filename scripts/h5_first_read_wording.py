"""The H5 sentences of the first-read files say what the decision field says (D201, post hoc).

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
passage anchors. Every count, sign and decision is read. The paper and the blog are not
edited (the PDFs and the arXiv manifest would need rebuilding); the record counts the
places where they still say "not cheaper". Nothing is decided, adopted, tagged or
uploaded, and no registered reading or number changes.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D201"            # the lane's number; the integration may renumber
LANE = "readme-not-resolved-wording-correction"
OUT_DIR = "results/audit/h5_first_read_wording"
RECORD = f"{OUT_DIR}/wording.json"
SCHEMA = "malha-h5-first-read-wording/1"
H5_SPLIT = "results/v22/h5_decomposition.json"
DATE_FLOOR = "results/v22/posthoc_date_floor/date_floor_counterfactual.json"
README = "README.md"
LLMS = "llms.txt"
LEFT_AS_WRITTEN = ("paper/malha.tex", "paper/blog.md")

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
    want = clauses(split, floor)
    passages = {README: readme_passage(readme, split), LLMS: llms_passage(llms)}
    left = {}
    for rel in LEFT_AS_WRITTEN:
        text = flat((root / rel).read_text())
        left[rel] = {"says_not_cheaper": len(re.findall(r"\bnot cheaper\b", text))}
    return {
        "schema": SCHEMA, "decision": DECISION, "lane": LANE, "status": "post_hoc",
        "finding": "wave-13 verifier, non-blocking 2",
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
        "wording_replaced": {"text": REPLACED, "in_the_readme_now": REPLACED in flat(readme),
                             "why": "the field is not_resolved; `not cheaper` reads as a direction"},
        "left_as_written": {
            "files": left,
            "why": "the paper prints the interval beside the words; editing it needs the PDFs and the arXiv "
                   "manifest rebuilt, which is the integration's. The count is of the words, not a verdict "
                   "on each place",
        },
        "not_held_here": [
            ("the sentence that opens the README's first screen (`No measured agent beats ...`): it is about "
             "both pools and is no single field"),
            "the v2.1 block and the other hypotheses of the v2.2 section",
        ],
        "not_done": [
            "no registered reading, number or interval changes; no episode is run or rescored",
            "the paper and the blog are not edited; the PDFs are not rebuilt",
            "no entry of the decision log is edited",
        ],
    }


def dumps(rec: dict) -> str:
    return json.dumps(rec, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def check(root: Path = ROOT) -> list[str]:
    split, floor = load(H5_SPLIT, root), load(DATE_FLOOR, root)
    bad = prose_problems((root / README).read_text(), (root / LLMS).read_text(), split, floor)
    if bad:
        return bad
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
        print(f"h5 first-read wording ({DECISION}): ok: the H5 clauses of {README} and {LLMS} are the ones the "
              "decision fields derive, no word of direction stands outside them, the record is current")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
