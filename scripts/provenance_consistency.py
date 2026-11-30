"""Make the paper and the deposit metadata say what the tag audit observed.

`results/provenance/tag_audit.json` (scripts/release_gate.py tags --write) is the
only source. This script writes nothing a person may edit:

  results/provenance/tag_statement.json   the statement in plain text, per-tag facts
  paper/tables/provenance_macros.tex      \\prov... macros used by paper/malha.tex
  paper/tables/provenance_tags.tex        the appendix table

and `check` fails when a generated file is stale, when `.zenodo.json` does not
carry the generated statement, when the paper does not use the generated
fragments, or when a scanned file asserts a tag state the audit contradicts.
Frozen files and earlier DECISIONS entries are not read for claims and never
written. No result number is read or written here.

    uv run python scripts/provenance_consistency.py build
    uv run python scripts/provenance_consistency.py check
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AUDIT = "results/provenance/tag_audit.json"
STATEMENT = "results/provenance/tag_statement.json"
MACROS = "paper/tables/provenance_macros.tex"
TABLE = "paper/tables/provenance_tags.tex"
PAPER = "paper/malha.tex"
ZENODO = ".zenodo.json"
DECISIONS = "docs/DECISIONS.md"
LANE_MARK = "provenance-consistency"
# Files whose prose may name a tag state. Frozen files, docs/DECISIONS.md (earlier
# entries are never edited) and dated reports are deliberately not in this list.
CLAIM_FILES = [PAPER, ZENODO, "CITATION.cff", "llms.txt", "README.md", "docs/PROVENANCE.md",
               "paper/blog.md", "release/v22-exploratory/README.md"]
REG_TAGS = ("prereg-v1", "prereg-v2", "prereg-v3")
T = r"(?:\\texttt\{|`)?"          # optional markup before a tag name
E = r"(?:\}|`)?"


def stale_patterns(rows: dict[str, dict]) -> list[tuple[str, str]]:
    """(regex, why) pairs that the audit contradicts. Built from the audit, so a
    sentence is only forbidden while the observation it contradicts stands."""
    out: list[tuple[str, str]] = []
    present = [t for t in REG_TAGS if rows[t]["present_in_this_clone"]]
    absent = [t for t in REG_TAGS if not rows[t]["present_in_this_clone"]]
    if len(present) != 1:
        out.append((r"carries one registration tag", f"{len(present)} registration tags are present"))
    for t in absent:
        out += [(rf"carries the tag {T}{t}{E} only", f"{t} is absent"),
                (rf"frozen at\s+tag {T}{t}{E}", f"{t} is absent; the tree holds a record of it, not the tag"),
                (r"check the \S+ freeze against a tag", f"{t} is absent")]
    for t in present:
        out += [(rf"{T}{t}{E}[^.;]{{0,160}}(?:is|are) not\s+present", f"{t} is present"),
                (rf"{T}{t}{E}[^.;]{{0,80}}belong to an earlier development repository[^.;]{{0,40}}not",
                 f"{t} is present")]
        if rows[t].get("present_on_remote"):
            out.append((rf"{T}{t}{E}[^.]{{0,200}}neither the tag\s+nor that commit is in the repository",
                        f"{t} is present here and on the remote"))
    return out


def _join(xs: list[str]) -> str:
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]


def _fmt(names: list[str], tex: bool) -> str:
    return _join([f"\\texttt{{{n}}}" if tex else n for n in names])


def _be(names: list[str]) -> str:
    return "is" if len(names) == 1 else "are"


def sentences(rows: dict[str, dict], tex: bool = False) -> list[str]:
    """The tag state, one sentence per status group, in audit order."""
    groups: dict[tuple, list[str]] = {}
    for t in REG_TAGS:
        r = rows[t]
        key = (r["status"], r.get("tag_kind"), r.get("present_on_remote"))
        groups.setdefault(key, []).append(t)
    out = []
    for (status, kind, remote), names in groups.items():
        n, be = _fmt(names, tex), _be(names)
        rem = {True: " and on the remote", False: " but not on the remote", None: ""}[remote]
        plural = len(names) > 1
        if status == "tag_present_in_history":
            s = (f"{n} {be} present in the audited clone{rem} ({kind}), and "
                 f"{'their commits are ancestors' if plural else 'its commit is an ancestor'} of the audited revision")
        elif status in ("tag_present_outside_history", "tag_present_not_ancestor"):
            rel = ("share no history with" if status == "tag_present_outside_history"
                   else "are related to but not ancestors of")
            if not plural:
                rel = rel.replace("share ", "shares ").replace("are related", "is related").replace(
                    "ancestors", "an ancestor")
            s = (f"{n} {be} present in the audited clone{rem} as {kind} "
                 f"tag{'s' if plural else ''} whose commit{'s' if plural else ''} {rel} the audited "
                 f"revision; the registration text at {'each tag' if plural else 'the tag'} is "
                 f"byte-identical to the text in the tree, which shows the text was not edited and "
                 f"does not date the other files of this revision")
        elif status == "tag_present_text_differs":
            s = f"{n} {be} present, and the registration text at the tag DIFFERS from the tree"
        else:
            where = {True: "present on the remote but not in the audited clone",
                     False: "absent from the audited clone and from the remote",
                     None: "absent from the audited clone"}[remote]
            rec = rows[names[0]].get("recorded_provenance")
            if status == "tag_absent_content_hash_only" and rec:
                f = f"\\path{{{rec['file']}}}" if tex else rec["file"]
                s = (f"{n} {be} {where}: the tree holds a record of a local tag "
                     f"({f}, not pushed when made) and the content hashes in that record match the "
                     f"registration text, the registered contrasts and the designs in the tree, so its "
                     f"content can be checked and its date cannot")
            elif status == "tag_absent_record_mismatch":
                s = f"{n} {be} {where}, and the recorded content hashes DO NOT match the tree"
            else:
                s = f"{n} {be} {where}; nothing about it can be checked"
        out.append(s[0].upper() + s[1:] if not s.startswith("\\") else s)
    out.append("No tag is an immutable public timestamp")
    return out


def decisions_index(text: str) -> tuple[str, str | None]:
    """(last entry id, id of the entry written by this lane or None)."""
    heads = re.findall(r"^## (D\d{3})\b(.*)$", text, re.MULTILINE)
    last = max(h[0] for h in heads)
    mine = [h[0] for h in heads if LANE_MARK in h[1]]
    return last, (mine[-1] if mine else None)


def build_outputs(root: Path = ROOT) -> dict[str, str]:
    raw = (root / AUDIT).read_bytes()
    audit = json.loads(raw)
    rows = {r["tag"]: r for r in audit["tags"]}
    last, mine = decisions_index((root / DECISIONS).read_text())
    plain = sentences(rows)
    statement = (f"Registration tags as observed by the committed tag audit ({AUDIT}, "
                 f"scripts/release_gate.py): " + "; ".join(s[0].lower() + s[1:] if i else s
                                                             for i, s in enumerate(plain)) + ".")
    statement = statement.replace(": Prereg", ": prereg")
    facts = [{k: r.get(k) for k in ("tag", "status", "present_in_this_clone", "present_on_remote",
                                    "tag_kind", "commit_sha", "ancestor_of_head",
                                    "shares_history_with_head", "frozen_text_identical_to_tag")}
             for r in audit["tags"]]
    stmt = {
        "what": "Plain-text statement of the tag state, generated by scripts/provenance_consistency.py "
                "build from the tag audit; not edited by hand. .zenodo.json notes must contain "
                "`statement` verbatim and paper/malha.tex must use the generated macros and table.",
        "source": AUDIT,
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "audit_observed_at_head": audit["observed_at_head"],
        "audit_remote": audit.get("remote"),
        "decision_log_last_entry": last,
        "decision_entry_for_this_statement": mine,
        "statement": statement,
        "tags": facts,
    }
    hdr = (f"% auto-generated by scripts/provenance_consistency.py build from {AUDIT} "
           f"(sha256 {stmt['source_sha256'][:16]}) and {DECISIONS} -- do not hand-edit\n")

    def cmd(name: str, body: str) -> str:
        return f"\\newcommand{{\\{name}}}{{{body}}}\n"

    macros = hdr
    macros += cmd("provAuditHead", f"\\texttt{{{audit['observed_at_head'][:12]}}}")
    macros += cmd("provAuditRemote", f"\\path{{{audit['remote']}}}" if audit.get("remote") else "not queried")
    macros += cmd("provDecisionLast", last)
    macros += cmd("provDecisionThis", mine or "\\textbf{[no entry]}")
    macros += cmd("provTagState", ". ".join(sentences(rows, tex=True)) + ".")
    names = {"prereg-v1": "One", "prereg-v2": "Two", "prereg-v3": "Three"}
    for t, suffix in names.items():
        r = rows[t]
        sha = r.get("commit_sha") or (r.get("recorded_provenance") or {}).get("recorded_commit_sha")
        macros += cmd(f"provCommit{suffix}", f"\\texttt{{{sha[:8]}}}" if sha else "--")
        macros += cmd(f"provKind{suffix}", r.get("tag_kind", "recorded, absent"))

    def yn(v) -> str:
        return {True: "yes", False: "no", None: "--"}[v]

    table = hdr + "\\begin{tabular}{lllllll}\n\\toprule\n"
    table += ("tag & in the clone & on the remote & kind & tagged commit & ancestor of the revision "
              "& frozen text identical at tag \\\\\n\\midrule\n")
    for r in audit["tags"]:
        table += " & ".join([
            f"\\texttt{{{r['tag']}}}", yn(r["present_in_this_clone"]), yn(r.get("present_on_remote")),
            r.get("tag_kind", "--"),
            f"\\texttt{{{r['commit_sha'][:12]}}}" if r.get("commit_sha") else "--",
            yn(r.get("ancestor_of_head")), yn(r.get("frozen_text_identical_to_tag"))]) + " \\\\\n"
    table += "\\bottomrule\n\\end{tabular}\n"
    return {STATEMENT: json.dumps(stmt, indent=1) + "\n", MACROS: macros, TABLE: table}


def _flat(s: str) -> str:
    return " ".join(s.split())


def problems(root: Path = ROOT) -> list[str]:
    out: list[str] = []
    want = build_outputs(root)
    for rel, body in want.items():
        f = root / rel
        if not f.exists():
            out.append(f"{rel}: missing (run build)")
        elif f.read_text() != body:
            out.append(f"{rel}: stale against {AUDIT} or {DECISIONS} (run build)")
    stmt = json.loads(want[STATEMENT])
    notes = json.loads((root / ZENODO).read_text()).get("notes", "")
    if stmt["statement"] not in notes:
        out.append(f"{ZENODO}: notes do not carry the generated tag statement verbatim")
    if stmt["decision_entry_for_this_statement"] is None:
        out.append(f"{DECISIONS}: no entry whose heading names the lane `{LANE_MARK}`")
    tex = "\n".join(re.sub(r"(?<!\\)%.*", "", ln) for ln in (root / PAPER).read_text().splitlines())
    for needle in ("\\input{tables/provenance_macros}", "{tables/provenance_tags}", "\\provTagState",
                   "\\provDecisionLast", "\\provDecisionThis", "\\provAuditHead"):
        if needle not in tex:
            out.append(f"{PAPER}: does not use {needle}")
    for m in re.findall(r"D001--(D\d{3})", tex):
        out.append(f"{PAPER}: decision range typed by hand (D001--{m}); use \\provDecisionLast")
    defined = set(re.findall(r"\\newcommand\{(\\prov[A-Za-z]+)\}", want[MACROS]))
    for name in sorted(set(re.findall(r"\\prov[A-Za-z]+", tex)) - defined):
        out.append(f"{PAPER}: uses {name}, which the generator does not define")
    rows = {r["tag"]: r for r in json.loads((root / AUDIT).read_text())["tags"]}
    for rel in CLAIM_FILES:
        f = root / rel
        if not f.exists():
            continue
        text = _flat(f.read_text())
        for pat, why in stale_patterns(rows):
            m = re.search(pat.replace(r"\s+", " "), text)
            if m:
                out.append(f"{rel}: asserts a tag state the audit contradicts ({why}): "
                           f"'{m.group(0)[:90]}'")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=("build", "check"))
    a = ap.parse_args(argv)
    if a.cmd == "build":
        for rel, body in build_outputs().items():
            (ROOT / rel).parent.mkdir(parents=True, exist_ok=True)
            (ROOT / rel).write_text(body)
            print("wrote", rel)
        return 0
    bad = problems()
    for p in bad:
        print("FAIL", p)
    print("provenance consistency:", "FAIL" if bad else "ok", f"({len(bad)} problem(s))")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
