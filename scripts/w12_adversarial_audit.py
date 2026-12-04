"""The wave-12 integrated head read against its verifier's report (D199, post hoc).

    uv run python scripts/w12_adversarial_audit.py build --write   # the record and its rendering
    uv run python scripts/w12_adversarial_audit.py check           # write nothing; exit 1 on any failure

The verifier's verdict on AUDITED_HEAD is `ready`, with no blocking finding. This reads
what that verdict does not rest on. Three findings, each computed from git or from a
committed artifact, and one attack that did not land:

1. `docs/DECISIONS.md` at AUDITED_HEAD holds lines that are the base marker of a merge
   conflict (seven bars and a commit). They are in an append-only file and stay. They are
   listed from the blob of AUDITED_HEAD, with the entry each one closes and whether any
   text stands between it and the next heading; `check` refuses one more such line in the
   log, and any such line in the other prose and program files it names (FILES_HELD).
2. The first screen of `README.md` said the agent "is not cheaper" on the semantically
   reworded classes. The committed split (results/v22/h5_decomposition.json) reads the
   semantic classes for the agent; what is not for the agent is the slice without the
   date-format class. The sentence is held to the two fields.
3. The post hoc cross of the two repairs (results/v22_h5_interaction/h5_interaction.json)
   gives "the margin rests on the parser alone" the status `contradicted_under_reference_level`,
   and no first-read file said so beside "the whole margin is a date format, not wording".
   `README.md` and `llms.txt` carry sentences this script derives from the fields of that
   artifact; `check` fails when a sentence is absent or a field no longer says it.
4. Not landed: the semantic reference level takes the floor's recall under the original
   wording as it was counted, on a few defects per class. With every class at the lower
   end of an exact interval for its count the credited share falls, and the two statuses
   that rest on the level are read again on the sweep's grid on both sides of that share.
   The record holds whether they move.

What is typed: AUDITED_HEAD, FILES_HELD, the level of the exact interval, the sentences.
Every count and reading is read. Nothing is decided, adopted, tagged, uploaded or pushed,
no entry of the log is edited, and no registered reading or number changes.
"""
from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import re
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D199"            # the lane's number; the integration may renumber
LANE = "adversarial-w12-release-scientific-audit"
AUDITED_HEAD = "62cec51bc672fddd502334ccdcef64a147e90898"
OUT_DIR = "results/audit/w12_adversarial"
RECORD = f"{OUT_DIR}/AUDIT.json"
DOC = f"{OUT_DIR}/AUDIT.md"
SCHEMA = "malha-w12-adversarial-audit/1"
LOG = "docs/DECISIONS.md"
H5_SPLIT = "results/v22/h5_decomposition.json"
H5_CROSS = "results/v22_h5_interaction/h5_interaction.json"
README = "README.md"
LLMS = "llms.txt"
# a line git writes around a conflict: seven of one sign, then nothing or a space and a label
MARKER = re.compile(r"^(<{7}|\|{7}|={7}|>{7})(?: .*)?$")
HEADING = re.compile(r"^## (D\d{3})\b")
# tracked files, besides the log, in which such a line is refused outright
FILES_HELD = ("README.md", "llms.txt", "Makefile", "CONTRACTS.md", "AGENTS.md", "PRE-REGISTRATION*.md",
              "docs/*.md", "paper/*.tex", "paper/*.md", "scripts/*.py", "scripts/*.sh", "tests/*.py",
              "results/ci/*.py", "results/ci/*.md")
EXACT_LEVEL = Decimal("0.95")   # two-sided, for the lower end of a count that found every defect

# 2. the first screen of the README
UNSCOPED = "on the semantically reworded classes it finds {tp} of {n} defects and is not cheaper"
# wave 14 (the wave-13 verifier report, not blocking, 2): the sentence said "it is not cheaper"
# of a contrast whose field is `not_resolved`. It now says the field, and the side of the mean
SCOPED = ("on the semantically reworded classes it finds {tp} of {n} defects, without the date-format "
          "class the contrast is not resolved, with the mean against the agent (post hoc)")
# 3. sentences of the cross: text -> (file, what must hold for it to be written)
CROSS_HEAD = "**The parser is not the only thing that margin rests on (post hoc, D183).**"
CROSS_PATH = "results/v22_h5_interaction/SUMMARY.md"
LLMS_SENTENCE = ("that split is of the mean and is post hoc: credited with the recall it had on the "
                 "reworded semantic classes under the original wording, an assumed reference level and "
                 "not an arm, the frozen floor leaves the same margin unresolved with the date stamp as "
                 f"it ran (`{CROSS_PATH}`)")


def git(*args: str, root: Path = ROOT) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, check=False)


def blob(rev: str, path: str, root: Path = ROOT) -> bytes | None:
    p = git("show", f"{rev}:{path}", root=root)
    return p.stdout if p.returncode == 0 else None


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def load(rel: str, root: Path = ROOT):
    return json.loads((root / rel).read_text())


# --- 1. conflict markers ---------------------------------------------------------------------

def marker_rows(text: str) -> list[dict]:
    """Every marker line of a decision log: the entry above it and what stands below it."""
    lines = text.split("\n")
    rows, entry = [], None
    for i, line in enumerate(lines):
        h = HEADING.match(line)
        if h:
            entry = h.group(1)
        if not MARKER.match(line):
            continue
        j = i + 1
        while j < len(lines) and not lines[j].strip():
            j += 1
        nxt = HEADING.match(lines[j]) if j < len(lines) else None
        rows.append({"line": i + 1, "text": line, "closes_entry": entry,
                     "next_heading": nxt.group(1) if nxt else None,
                     "only_blank_lines_before_the_next_heading": bool(nxt),
                     "line_above_is_blank": i > 0 and not lines[i - 1].strip()})
    return rows


def marker_lines(text: str) -> list[str]:
    return [ln for ln in text.split("\n") if MARKER.match(ln)]


def held_files(root: Path = ROOT) -> list[str]:
    names = git("ls-files", "-z", root=root).stdout.decode("utf-8", "surrogateescape").split("\0")
    return sorted(n for n in names if n and n != LOG and any(fnmatch.fnmatch(n, p) for p in FILES_HELD))


def marker_problems(root: Path = ROOT, known: list[str] | None = None) -> list[str]:
    """The log holds no marker line that the audited head did not; the held files hold none."""
    if known is None:
        base = blob(AUDITED_HEAD, LOG, root)
        if base is None:
            return [f"{AUDITED_HEAD[:12]} is not in this clone: the marker lines of {LOG} cannot be read"]
        known = marker_lines(base.decode())
    bad = []
    left = list(known)
    for ln in marker_lines((root / LOG).read_text()):
        if ln in left:
            left.remove(ln)
        else:
            bad.append(f"{LOG}: a conflict marker line the audited head did not hold: `{ln}`")
    for rel in held_files(root):
        try:
            text = (root / rel).read_text()
        except (OSError, UnicodeDecodeError):
            continue
        for ln in marker_lines(text):
            bad.append(f"{rel}: conflict marker line `{ln}`")
    return bad


# --- 2. and 3. the H5 sentences --------------------------------------------------------------

def status_of(cross: dict, sid: str) -> str | None:
    return next((s.get("status") for s in cross.get("framing", {}).get("sentences", []) if s.get("id") == sid), None)


def cross_clauses(cross: dict) -> dict[str, bool]:
    """Each clause of the README paragraph and the field that must say it."""
    f = cross.get("factorial", {})
    cell = lambda k: (f.get("cells", {}).get(k) or {}).get("decision")
    return {
        "the two add up with no interaction": status_of(cross, "components_add_up_without_interaction") == "licensed",
        "With the date parser alone the registered margin is not resolved": cell("tolerant|as_run") == "not_resolved",
        "it is not resolved either": cell("frozen|credited") == "not_resolved",
        "with both it reads against the agent": cell("tolerant|credited") == "opposite_direction",
        "an assumed reference level, not an arm that ran":
            str((f.get("levels", {}).get("semantic") or {}).get("status", "")).startswith("assumed reference level"),
        "whether the agent has an advantage over one is not measured":
            status_of(cross, "agent_has_a_semantic_advantage_over_a_repaired_rule") == "not_measured",
        "Not a registered reading": cross.get("status") == "post_hoc",
        "one cell, one agent arm": (cross.get("cell") or {}).get("n_worlds") == 30,
    }


def cross_paragraph(readme: str) -> str | None:
    if CROSS_HEAD not in readme:
        return None
    start = readme.index(CROSS_HEAD)
    end = readme.find("\n", start)
    return readme[start:] if end < 0 else readme[start:end]


def prose_problems(readme: str, llms: str, split: dict, cross: dict) -> list[str]:
    bad = []
    sem = (split.get("groups") or {}).get("semantic") or {}
    c = split.get("contrasts") or {}
    fill = {"tp": sem.get("tp_b"), "n": sem.get("defects")}
    sem_for_agent = (c.get("semantic_classes_only") or {}).get("decision") == "supported_direction"
    without = c.get("without_surface_form_class") or {}
    point = without.get("point")
    without_as_said = (without.get("decision") == "not_resolved"
                       and isinstance(point, (int, float)) and point < 0)
    if sem_for_agent and UNSCOPED.format(**fill) in readme:
        bad.append(f"{README}: says the agent is not cheaper on the semantically reworded classes; "
                   f"`contrasts.semantic_classes_only` of {H5_SPLIT} reads them for the agent")
    if SCOPED.format(**fill) not in readme:
        bad.append(f"{README}: the first screen does not carry `{SCOPED.format(**fill)}`")
    elif not without_as_said:
        bad.append(f"{README}: says that without the date-format class the contrast is not resolved, "
                   f"with the mean against the agent; `contrasts.without_surface_form_class` of "
                   f"{H5_SPLIT} holds decision {without.get('decision')} and point {point}")
    if status_of(cross, "margin_rests_on_the_parser_alone") == "contradicted_under_reference_level":
        para = cross_paragraph(readme)
        if para is None:
            bad.append(f"{README}: no paragraph `{CROSS_HEAD}`")
        else:
            for clause, holds in cross_clauses(cross).items():
                if clause not in para:
                    bad.append(f"{README}: the paragraph of the cross does not say `{clause}`")
                elif not holds:
                    bad.append(f"{README}: `{clause}` is not what {H5_CROSS} holds")
            if CROSS_PATH not in para:
                bad.append(f"{README}: the paragraph of the cross does not name {CROSS_PATH}")
            if re.search(r"\d", re.sub(r"D183|v22|[Hh]5", "", para)):
                bad.append(f"{README}: the paragraph of the cross types a figure")
        if LLMS_SENTENCE not in llms:
            bad.append(f"{LLMS}: does not carry the sentence of the cross beside `not wording`")
        elif (cross.get("factorial", {}).get("cells", {}).get("frozen|credited") or {}).get("decision") != "not_resolved":
            bad.append(f"{LLMS}: the sentence of the cross is not what {H5_CROSS} holds")
    else:
        bad.append(f"{H5_CROSS}: `margin_rests_on_the_parser_alone` is no longer contradicted under the "
                   "reference level; the sentences this script holds need a new dated entry")
    return bad


# --- 4. the reference level at the lower end of its counts ------------------------------------

def reference_level(split: dict, cross: dict) -> dict:
    """The credited share with each class's recall at the lower end of an exact interval for its
    count, and the readings of the sweep on the grid values on either side of that share."""
    alpha = (Decimal(1) - EXACT_LEVEL) / 2
    comp = split["companion_cell_per_class"]["per_class"]
    per = split["per_class"]
    classes, credited, total = [], Decimal(0), Decimal(0)
    for name in sorted(k for k, v in per.items() if v.get("kind") == "semantic"):
        n, x = comp[name]["defects"], comp[name]["tp_a"]
        if x != n or n <= 0:
            raise SystemExit(f"w12 audit: the floor did not find every `{name}` defect under the original "
                             "wording; the closed form used here does not apply")
        low = Decimal(str(round(float(alpha) ** (1.0 / n), 6)))   # exact lower end when x == n
        exposure = Decimal(str(per[name]["exposure_per_world"]))
        credited += low * exposure
        total += exposure
        classes.append({"class": name, "original_wording_defects": n, "found_by_the_frozen_floor": x,
                        "recall_lower_end": str(low), "exposure_per_world": str(exposure)})
    share = credited / total
    out = {"exact_interval_level_two_sided": str(EXACT_LEVEL), "classes": classes,
           "credited_share_at_the_lower_ends": str(share.quantize(Decimal("0.0001"))), "series": {}}
    moved = []
    for series, sid, at_full in (("registered_margin", "margin_rests_on_the_parser_alone", "not_resolved"),
                                 ("residual", "agent_beats_the_floor_with_both_repairs", "opposite_direction")):
        grid = [(Decimal(g["rho"]), g["decision"]) for g in cross["semantic_repair_sweep"]["series"][series]["grid"]]
        below = max((g for g in grid if g[0] <= share), key=lambda g: g[0])
        above = min((g for g in grid if g[0] >= share), key=lambda g: g[0])
        full = next(d for r, d in grid if r == 1)
        same = below[1] == above[1] == full == at_full
        out["series"][series] = {"status_that_rests_on_it": sid, "reading_at_full_credit": full,
                                 "grid_value_below": str(below[0]), "reading_below": below[1],
                                 "grid_value_above": str(above[0]), "reading_above": above[1],
                                 "reading_unchanged": same}
        if not same:
            moved.append(sid)
    out["statuses_that_move"] = moved
    out["what"] = ("the share is exact for the mean, which is linear in the credit; the readings are the "
                   "sweep's, whose credit is uniform over the defects, on the two grid values that bracket "
                   "the share: an approximation of the interval, not a new resampling")
    return out


# --- the record --------------------------------------------------------------------------------

def build(root: Path = ROOT) -> dict:
    base = blob(AUDITED_HEAD, LOG, root)
    if base is None:
        raise SystemExit(f"w12 audit: {AUDITED_HEAD[:12]} is not in this clone")
    rows = marker_rows(base.decode())
    split, cross = load(H5_SPLIT, root), load(H5_CROSS, root)
    old_readme = (blob(AUDITED_HEAD, README, root) or b"").decode()
    old_llms = (blob(AUDITED_HEAD, LLMS, root) or b"").decode()
    sem = split["groups"]["semantic"]
    c = split["contrasts"]
    return {
        "schema": SCHEMA, "decision": DECISION, "lane": LANE, "status": "post_hoc",
        "audited_head": AUDITED_HEAD,
        "conflict_markers": {
            "file": LOG, "sha256_at_the_audited_head": sha256(base),
            "lines": rows, "count": len(rows),
            "entries_closed_by_a_marker": [r["closes_entry"] for r in rows],
            "every_marker_is_followed_by_blank_lines_and_a_heading":
                all(r["only_blank_lines_before_the_next_heading"] for r in rows),
            "left_in_place": "the log is append-only (D135): a line of a listed base is not removed",
            "files_held_to_none": list(FILES_HELD),
        },
        "readme_first_screen": {
            "fields": {
                "groups.semantic.tp_b": sem["tp_b"], "groups.semantic.defects": sem["defects"],
                "contrasts.semantic_classes_only.decision": c["semantic_classes_only"]["decision"],
                "contrasts.without_surface_form_class.decision": c["without_surface_form_class"]["decision"],
                "contrasts.without_surface_form_class.point is below zero (against the agent)":
                    c["without_surface_form_class"]["point"] < 0,
            },
            "source": H5_SPLIT,
            "sentence_at_the_audited_head": UNSCOPED.format(tp=sem["tp_b"], n=sem["defects"]),
            "at_the_audited_head": UNSCOPED.format(tp=sem["tp_b"], n=sem["defects"]) in old_readme,
            "sentence_held": SCOPED.format(tp=sem["tp_b"], n=sem["defects"]),
        },
        "h5_cross_in_first_read_files": {
            "source": H5_CROSS,
            "status_of_margin_rests_on_the_parser_alone": status_of(cross, "margin_rests_on_the_parser_alone"),
            "named_at_the_audited_head": {README: "v22_h5_interaction" in old_readme,
                                          LLMS: "v22_h5_interaction" in old_llms},
            "readme_paragraph": CROSS_HEAD, "readme_clauses": cross_clauses(cross),
            "llms_sentence": LLMS_SENTENCE,
            "left_as_written": "the heading `the margin is a date format, not wording` of the v2.2 README "
                               "section, the blog and the paper; the paragraph added here stands beside them",
        },
        "reference_level_at_the_lower_ends": reference_level(split, cross),
        "not_done": [
            "no entry of the decision log is edited and no marker line is removed",
            "the paper and the blog are not edited; the PDFs are not rebuilt",
            "no closing step, receipt, tier or gate of the release order is run or changed",
        ],
    }


def dumps(rec: dict) -> str:
    return json.dumps(rec, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def render(rec: dict) -> str:
    m, r, x, lv = (rec["conflict_markers"], rec["readme_first_screen"], rec["h5_cross_in_first_read_files"],
                   rec["reference_level_at_the_lower_ends"])
    out = [f"# POST HOC — the wave-12 integrated head read as an opponent would ({rec['decision']}, lane `{rec['lane']}`)", "",
           (f"Generated by `scripts/w12_adversarial_audit.py` from git and committed artifacts; audited head "
           f"`{rec['audited_head'][:12]}`. No registered reading or number changes."), "",
           "## 1. Conflict marker lines in the decision log", "",
           (f"`{m['file']}` at the audited head holds {m['count']} line(s) git writes around a merge conflict. "
           f"They stay: {m['left_in_place']}. Every one is followed by blank lines and the next heading: "
           f"{'yes' if m['every_marker_is_followed_by_blank_lines_and_a_heading'] else 'no'}."), "",
           "| line | text | closes entry | next heading |", "|---|---|---|---|"]
    out += [f"| {w['line']} | `{w['text'].replace('|', chr(92) + '|')}` | {w['closes_entry']} | {w['next_heading']} |"
            for w in m["lines"]]
    out += ["", "## 2. The first screen of the README, semantic classes", "",
            f"Fields of `{r['source']}`:", ""]
    out += [f"- `{k}`: {v}" for k, v in r["fields"].items()]
    out += ["", f"- at the audited head ({'present' if r['at_the_audited_head'] else 'absent'}): \"{r['sentence_at_the_audited_head']}\"",
            f"- held now: \"{r['sentence_held']}\"", "",
            "## 3. The cross of the two repairs in the first-read files", "",
            f"`margin_rests_on_the_parser_alone` in `{x['source']}`: `{x['status_of_margin_rests_on_the_parser_alone']}`. "
            "Named at the audited head: " + ", ".join(f"`{k}` {'yes' if v else 'no'}" for k, v in x["named_at_the_audited_head"].items()) + ".", "",
            "| clause of the README paragraph | the field says so |", "|---|---|"]
    out += [f"| {k} | {'yes' if v else 'no'} |" for k, v in x["readme_clauses"].items()]
    out += ["", f"Left as written: {x['left_as_written']}.", "",
            "## 4. The semantic reference level at the lower end of its counts (attack not landed)", "",
            f"Exact interval, two-sided level {lv['exact_interval_level_two_sided']}. {lv['what']}.", "",
            "| class | defects under the original wording | found by the frozen floor | recall, lower end | exposure per world, BRL |",
            "|---|---|---|---|---|"]
    out += [f"| `{c['class']}` | {c['original_wording_defects']} | {c['found_by_the_frozen_floor']} | {c['recall_lower_end']} | {c['exposure_per_world']} |"
            for c in lv["classes"]]
    out += ["", f"Credited share at the lower ends: {lv['credited_share_at_the_lower_ends']} (the reference level is 1).", "",
            "| series | status that rests on it | at full credit | grid value below, reading | grid value above, reading | unchanged |",
            "|---|---|---|---|---|---|"]
    out += [f"| {k} | `{s['status_that_rests_on_it']}` | {s['reading_at_full_credit']} | {s['grid_value_below']}, {s['reading_below']} | "
            f"{s['grid_value_above']}, {s['reading_above']} | {'yes' if s['reading_unchanged'] else 'no'} |"
            for k, s in lv["series"].items()]
    out += ["", "Statuses that move: " + (", ".join(f"`{s}`" for s in lv["statuses_that_move"]) or "none") + ".", "",
            "## Not done", ""] + [f"- {n}" for n in rec["not_done"]]
    return "\n".join(out) + "\n"


def check(root: Path = ROOT) -> list[str]:
    bad = marker_problems(root)
    rec = build(root)
    bad += prose_problems((root / README).read_text(), (root / LLMS).read_text(),
                          load(H5_SPLIT, root), load(H5_CROSS, root))
    if rec["reference_level_at_the_lower_ends"]["statuses_that_move"]:
        bad.append("a status of the cross moves at the lower end of the reference level; the record and the "
                   "decision entry say it does not")
    for rel, want in ((RECORD, dumps(rec)), (DOC, render(rec))):
        p = root / rel
        if not p.exists() or p.read_text() != want:
            bad.append(f"{rel} is not what this script writes; run `make w12-adversarial-audit`")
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
            (ROOT / DOC).write_text(render(rec))
            print(f"w12 adversarial audit: wrote {RECORD}, {DOC}")
        else:
            sys.stdout.write(dumps(rec))
        return 0
    bad = check()
    for b in bad:
        print(f"w12 adversarial audit: {b}")
    if not bad:
        print(f"w12 adversarial audit ({DECISION}): ok: the log holds no conflict marker line beyond those of "
              f"{AUDITED_HEAD[:12]}, the held files hold none, the H5 sentences are what the artifacts hold, "
              "the record is current")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
