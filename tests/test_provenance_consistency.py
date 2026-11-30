"""The paper and the deposit metadata state the tag situation the audit recorded (D073)."""
from __future__ import annotations

import copy
import importlib.util
import json
import re
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def _load():
    key = "provenance_consistency"
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{key}.py")
    m = importlib.util.module_from_spec(s)
    sys.modules[key] = m
    s.loader.exec_module(m)
    return m


P = _load()


def _rows():
    return {r["tag"]: r for r in json.loads((REPO / P.AUDIT).read_text())["tags"]}


def _copy(tmp_path: Path) -> Path:
    for rel in [P.AUDIT, P.STATEMENT, P.MACROS, P.TABLE, P.PAPER, P.ZENODO, P.DECISIONS, *P.CLAIM_FILES]:
        if (REPO / rel).exists():
            (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(REPO / rel, tmp_path / rel)
    return tmp_path


def test_committed_tree_is_consistent_with_the_audit():
    assert P.problems(REPO) == []


def test_generated_files_are_a_function_of_the_audit_only():
    assert P.build_outputs(REPO) == P.build_outputs(REPO)
    out = P.build_outputs(REPO)
    stmt = json.loads(out[P.STATEMENT])
    rows = _rows()
    for r in stmt["tags"]:
        assert r["status"] == rows[r["tag"]]["status"]
        assert r["present_in_this_clone"] == rows[r["tag"]]["present_in_this_clone"]
    for t in P.REG_TAGS:                       # every registration tag is spoken for
        assert t in stmt["statement"] and f"\\texttt{{{t}}}" in out[P.TABLE]
    assert stmt["statement"] in json.loads((REPO / P.ZENODO).read_text())["notes"]


def test_statement_follows_the_audit_when_the_state_flips(tmp_path):
    root = _copy(tmp_path)
    audit = json.loads((root / P.AUDIT).read_text())
    before = P.build_outputs(root)[P.STATEMENT]
    for r in audit["tags"]:
        if r["tag"] == "prereg-v1":
            r.update(present_in_this_clone=False, present_on_remote=False, status="tag_absent")
            for k in ("tag_kind", "commit_sha", "ancestor_of_head", "frozen_text_identical_to_tag"):
                r.pop(k, None)
    (root / P.AUDIT).write_text(json.dumps(audit, indent=1) + "\n")
    after = json.loads(P.build_outputs(root)[P.STATEMENT])
    assert json.dumps(after) != before
    assert "prereg-v1 is absent from the audited clone and from the remote" in after["statement"]
    bad = P.problems(root)                     # committed text is now stale, and says so
    assert any("stale" in p for p in bad) and any(P.ZENODO in p for p in bad)


def test_the_sentences_d058_era_text_used_are_refused_under_the_recorded_audit(tmp_path):
    rows = _rows()
    pats = P.stale_patterns(rows)
    old = [
        "The repository this revision is built from carries one registration tag, \\texttt{prereg-v3}.",
        ("the working repository carries the tag prereg-v3 only, and the tags prereg-v1 and prereg-v2 "
         "belong to an earlier development repository"),
        ("The tags \\texttt{prereg-v1} and \\texttt{prereg-v2} named below were made in an earlier "
         "development repository and are not present in this one"),
        "\\texttt{PRE-REGISTRATION-V3.md} is frozen at tag \\texttt{prereg-v3}",
    ]
    for sentence in old:
        assert any(re.search(p.replace(r"\s+", " "), sentence) for p, _ in pats), sentence
    root = _copy(tmp_path)
    z = json.loads((root / P.ZENODO).read_text())
    z["notes"] += " " + old[1] + "."
    (root / P.ZENODO).write_text(json.dumps(z))
    assert any("contradicts" in p and P.ZENODO in p for p in P.problems(root))


def test_a_true_sentence_is_not_refused():
    rows = copy.deepcopy(_rows())
    for t in ("prereg-v1", "prereg-v2"):
        rows[t]["present_in_this_clone"] = False
    rows["prereg-v3"]["present_in_this_clone"] = True
    pats = P.stale_patterns(rows)              # the state D058 described
    s = "The repository this revision is built from carries one registration tag, \\texttt{prereg-v3}."
    assert not any(re.search(p.replace(r"\s+", " "), s) for p, _ in pats)


def test_hand_typed_range_or_missing_macro_fails(tmp_path):
    root = _copy(tmp_path)
    tex = (root / P.PAPER).read_text()
    (root / P.PAPER).write_text(tex.replace("D001--\\provDecisionLast", "D001--D058"))
    assert any("typed by hand" in p for p in P.problems(root))
    (root / P.PAPER).write_text(tex.replace("\\provTagState{}", "prose"))
    assert any("\\provTagState" in p for p in P.problems(root))


def test_d058_is_not_edited_and_a_later_entry_supersedes_it():
    text = (REPO / P.DECISIONS).read_text()
    last, mine = P.decisions_index(text)
    assert mine is not None and int(mine[1:]) > 58 and int(last[1:]) >= int(mine[1:])
    d058 = text[text.index("\n## D058 "):text.index("\n## D059 ")]
    assert "has one registration\n  tag, `prereg-v3`" in d058 or "one registration tag" in " ".join(d058.split())
    entry = text[text.index(f"\n## {mine} "):]
    assert "D058 is not edited" in entry and "superseded" in entry
