"""The audit of the wave-12 integrated head (D199, post hoc): scripts/w12_adversarial_audit.py.

Nothing is rebuilt but the record, from git and committed artifacts; no network.
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import w12_adversarial_audit as au

SPLIT = json.loads((REPO / au.H5_SPLIT).read_text())
CROSS = json.loads((REPO / au.H5_CROSS).read_text())
README = (REPO / au.README).read_text()
LLMS = (REPO / au.LLMS).read_text()
BAR = "|" * 7


def test_the_record_is_current_and_every_rule_holds_here():
    assert au.check() == []


def test_the_marker_lines_of_the_audited_head_are_listed_from_git_and_none_hides_text():
    rec = json.loads((REPO / au.RECORD).read_text())
    m = rec["conflict_markers"]
    base = au.blob(au.AUDITED_HEAD, au.LOG).decode()
    assert m["count"] == len(au.marker_lines(base)) > 0
    assert m["every_marker_is_followed_by_blank_lines_and_a_heading"]
    # the log is append-only: every line the audited head held is still in the working tree
    assert (REPO / au.LOG).read_text().startswith(base)
    # each closes one entry and is followed by the next number
    for row in m["lines"]:
        assert int(row["next_heading"][1:]) == int(row["closes_entry"][1:]) + 1, row


@pytest.mark.parametrize("line", [BAR + " 62cec51bc", "<" * 7 + " HEAD", "=" * 7, ">" * 7 + " lane"])
def test_one_more_marker_line_in_the_log_is_refused(tmp_path, line):
    base = au.blob(au.AUDITED_HEAD, au.LOG).decode()
    known = au.marker_lines(base)
    (tmp_path / "docs").mkdir()
    (tmp_path / au.LOG).write_text(base + "\n## D999 — an entry (2026-12-03)\n\ntext\n" + line + "\n")
    bad = au.marker_problems(tmp_path, known=known)
    assert len(bad) == 1 and line in bad[0], bad
    # control: the same log without the line
    (tmp_path / au.LOG).write_text(base + "\n## D999 — an entry (2026-12-03)\n\ntext\n")
    assert au.marker_problems(tmp_path, known=known) == []


def test_a_copy_of_a_known_marker_line_is_one_more_line():
    base = au.blob(au.AUDITED_HEAD, au.LOG).decode()
    known = au.marker_lines(base)
    assert au.marker_lines(base + known[-1] + "\n") != known


def test_lines_that_are_not_markers_are_not_taken_for_one():
    text = "\n".join(["=" * 8, "=" * 6, BAR + "x", "| a | b |", "    " + "=" * 7, "<" * 7 + "HEAD"])
    assert au.marker_lines(text) == []


def test_a_marker_line_in_a_held_file_is_refused(tmp_path):
    import subprocess
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    for rel, body in ((au.LOG, "## D001 — x (2026-01-01)\n"), ("README.md", "ok\n" + "<" * 7 + " HEAD\n"),
                      ("scripts/a.py", "x = 1\n" + "=" * 7 + "\n"), ("data/free.txt", ">" * 7 + " not held\n")):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(body)
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    bad = au.marker_problems(tmp_path, known=[])
    assert sorted(b.split(":")[0] for b in bad) == ["README.md", "scripts/a.py"], bad


def test_the_readme_sentence_about_the_semantic_classes_is_held_to_the_split():
    assert au.prose_problems(README, LLMS, SPLIT, CROSS) == []
    fill = {"tp": SPLIT["groups"]["semantic"]["tp_b"], "n": SPLIT["groups"]["semantic"]["defects"]}
    # the sentence of the audited head, put back
    old = README.replace(au.SCOPED.format(**fill), au.UNSCOPED.format(**fill))
    bad = au.prose_problems(old, LLMS, SPLIT, CROSS)
    assert len(bad) == 2 and "reads them for the agent" in bad[0], bad
    assert au.UNSCOPED.format(**fill) in au.blob(au.AUDITED_HEAD, au.README).decode()
    # a split in which the slice without the date class reads for the agent refuses the new sentence
    s = copy.deepcopy(SPLIT)
    s["contrasts"]["without_surface_form_class"]["decision"] = "supported_direction"
    assert any("without the date-format class" in b for b in au.prose_problems(README, LLMS, s, CROSS))
    # wave 14: the sentence says "not resolved, with the mean against the agent"; a mean on the
    # agent's side, or a slice resolved against the agent, is another sentence too
    s = copy.deepcopy(SPLIT)
    s["contrasts"]["without_surface_form_class"]["point"] = 1.0
    assert any("without the date-format class" in b for b in au.prose_problems(README, LLMS, s, CROSS))
    s = copy.deepcopy(SPLIT)
    s["contrasts"]["without_surface_form_class"]["decision"] = "opposite_direction"
    assert any("without the date-format class" in b for b in au.prose_problems(README, LLMS, s, CROSS))
    assert "is not cheaper" not in au.SCOPED
    # another count is another sentence
    s = copy.deepcopy(SPLIT)
    s["groups"]["semantic"]["tp_b"] += 1
    assert any("first screen" in b for b in au.prose_problems(README, LLMS, s, CROSS))


CLAUSE_MUTATIONS = {
    "the two add up with no interaction":
        lambda c: _status(c, "components_add_up_without_interaction", "not_licensed"),
    "With the date parser alone the registered margin is not resolved":
        lambda c: c["factorial"]["cells"]["tolerant|as_run"].__setitem__("decision", "supported_direction"),
    "it is not resolved either":
        lambda c: c["factorial"]["cells"]["frozen|credited"].__setitem__("decision", "supported_direction"),
    "with both it reads against the agent":
        lambda c: c["factorial"]["cells"]["tolerant|credited"].__setitem__("decision", "not_resolved"),
    "an assumed reference level, not an arm that ran":
        lambda c: c["factorial"]["levels"]["semantic"].__setitem__("status", "measured"),
    "whether the agent has an advantage over one is not measured":
        lambda c: _status(c, "agent_has_a_semantic_advantage_over_a_repaired_rule", "licensed"),
    "Not a registered reading": lambda c: c.__setitem__("status", "registered"),
    "one cell, one agent arm": lambda c: c["cell"].__setitem__("n_worlds", 60),
}


def _status(cross: dict, sid: str, value: str) -> None:
    next(s for s in cross["framing"]["sentences"] if s["id"] == sid)["status"] = value


def test_every_clause_of_the_cross_paragraph_has_a_mutation():
    assert set(CLAUSE_MUTATIONS) == set(au.cross_clauses(CROSS))
    assert all(au.cross_clauses(CROSS).values())


@pytest.mark.parametrize("clause", sorted(CLAUSE_MUTATIONS))
def test_a_field_that_reads_otherwise_fails_its_clause(clause):
    c = copy.deepcopy(CROSS)
    CLAUSE_MUTATIONS[clause](c)
    bad = au.prose_problems(README, LLMS, SPLIT, c)
    assert any(clause in b for b in bad), bad


def test_the_cross_paragraph_types_no_figure_and_the_files_must_carry_it():
    para = au.cross_paragraph(README)
    assert para and au.CROSS_PATH in para and "post hoc" in para
    # D207: the paper and the blog carry the qualification, so "not in the paper" is no longer what the
    # paragraph says; scripts/h5_wording_qualification.py holds the clause that replaced it
    assert "not in the paper" not in para and "the paper and the blog carry the same qualification" in para
    without = README.replace(para, "")
    assert any("no paragraph" in b for b in au.prose_problems(without, LLMS, SPLIT, CROSS))
    assert any(au.LLMS in b for b in au.prose_problems(README, LLMS.replace(au.LLMS_SENTENCE, ""), SPLIT, CROSS))
    typed = README.replace(para, para + " The share is 0.5.")
    assert any("types a figure" in b for b in au.prose_problems(typed, LLMS, SPLIT, CROSS))
    # the D150 paragraph is left as it was at the audited head
    old = au.blob(au.AUDITED_HEAD, au.README).decode()
    head = '**"The whole margin" is a reading of the mean (post hoc, D150).**'
    line = lambda t: t[t.index(head):t.index("\n", t.index(head))]
    assert line(README) == line(old)


def test_a_status_that_is_no_longer_contradicted_asks_for_a_new_entry():
    c = copy.deepcopy(CROSS)
    _status(c, "margin_rests_on_the_parser_alone", "licensed")
    assert any("new dated entry" in b for b in au.prose_problems(README, LLMS, SPLIT, c))


def test_the_reference_level_at_the_lower_ends_is_recomputed_and_moves_no_status():
    lv = au.reference_level(SPLIT, CROSS)
    assert lv["statuses_that_move"] == []
    assert 0 < float(lv["credited_share_at_the_lower_ends"]) < 1
    for c in lv["classes"]:
        n = c["original_wording_defects"]
        # the lower end of the exact interval when every defect was found: P(all n found | p) = alpha / 2
        assert abs(float(c["recall_lower_end"]) ** n - 0.025) < 1e-4, c
    # control: a sweep that still reads for the agent at the bracketing grid values moves the status
    c = copy.deepcopy(CROSS)
    for g in c["semantic_repair_sweep"]["series"]["registered_margin"]["grid"]:
        if g["rho"] != "1":
            g["decision"] = "supported_direction"
    assert au.reference_level(SPLIT, c)["statuses_that_move"] == ["margin_rests_on_the_parser_alone"]
    # a floor that missed a defect under the original wording is outside the closed form: refused, not guessed
    s = copy.deepcopy(SPLIT)
    s["companion_cell_per_class"]["per_class"]["expense_personal_mixed"]["tp_a"] -= 1
    with pytest.raises(SystemExit):
        au.reference_level(s, CROSS)


def test_the_entry_and_the_makefile_name_the_audit():
    log = (REPO / au.LOG).read_text()
    assert f"## {au.DECISION} (wave-13 lane `{au.LANE}`)" in log
    entry = log[log.index(f"## {au.DECISION} (wave-13 lane"):]
    assert "POST HOC" in entry.split("\n")[0] and "Reversal clause" in entry and au.RECORD in entry
    mk = (REPO / "Makefile").read_text()
    assert "w12-adversarial-audit-check:" in mk and "scripts/w12_adversarial_audit.py check" in mk
