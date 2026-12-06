"""The H5 wording of README.md, llms.txt, the paper, the blog, release metadata and the
copy-ready submission abstract is derived from the decision fields (D206/D215/D233, post hoc).

scripts/h5_first_read_wording.py. Committed files only: no world, no episode, no network, no git.
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import h5_first_read_wording as hw

SPLIT = json.loads((REPO / hw.H5_SPLIT).read_text())
FLOOR = json.loads((REPO / hw.DATE_FLOOR).read_text())
README = (REPO / hw.README).read_text()
LLMS = (REPO / hw.LLMS).read_text()
PAPER = (REPO / hw.PAPER).read_text()
BLOG = (REPO / hw.BLOG).read_text()
METADATA_TEXTS = hw.metadata_surface_texts()
WITHOUT = "without_surface_form_class"


def _clause(name: str, key: str, split=SPLIT, floor=FLOOR) -> str:
    (text,) = [c for c, k in hw.clauses(split, floor)[name].items() if k == key]
    return text


def _split(decision: str, point: float, ci: list[float]) -> dict:
    s = copy.deepcopy(SPLIT)
    s["contrasts"][WITHOUT].update(decision=decision, point=point, ci95=ci, excludes_zero=decision != "not_resolved")
    return s


def test_the_record_is_current_and_every_rule_holds_here():
    assert hw.check() == []
    rec = json.loads((REPO / hw.RECORD).read_text())
    assert all(row["present"] for rows in rec["clauses_held"].values() for row in rows)
    assert all(row["present"] for row in rec["figures_held_in_the_v22_section"])
    assert rec["words_of_direction_outside_a_derived_clause"] == {hw.README: [], hw.LLMS: []}
    assert all(row["present"] for row in rec["paper_blog"]["clauses"].values())
    assert all(row["present"] for row in rec["paper_blog"]["windows"].values())
    assert not [w for row in rec["paper_blog"]["windows"].values()
                for w in row["words_of_direction_outside_a_derived_clause"]]
    assert rec["not_cheaper_occurrences_in_the_paper_and_blog"] == {hw.PAPER: 0, hw.BLOG: 0}
    assert sorted(rec["release_metadata"]["files"]) == sorted(hw.METADATA_FILES)
    assert all(row["present"] for row in rec["release_metadata"]["files"].values())
    assert all(row["not_cheaper_occurrences"] == row["not_dearer_occurrences"] == 0
               for row in rec["release_metadata"]["files"].values())
    assert rec["wording_replaced"]["in_the_readme_now"] is False


def test_the_committed_field_is_not_resolved_and_is_worded_so_in_both_files():
    c = SPLIT["contrasts"][WITHOUT]
    assert c["decision"] == "not_resolved" and c["ci95"][0] < 0 < c["ci95"][1]
    for name, text in ((hw.README, README), (hw.LLMS, LLMS)):
        clause = _clause(name, "without_date_class")
        assert hw.VOCABULARY["not_resolved"] in clause and "post hoc" in clause
        assert clause in hw.flat(text)
    # the sign of the mean is said beside the reading, from the field, and is not the reading
    side = "against" if c["point"] < 0 else "for"
    assert f"the mean is {side} the agent and its interval includes zero" in _clause(hw.README, "without_date_class")


def test_release_metadata_and_the_submission_abstract_carry_the_derived_clause():
    assert sorted(METADATA_TEXTS) == sorted(hw.METADATA_FILES)
    clause = hw.metadata_clause(SPLIT, FLOOR)
    assert hw.VOCABULARY["not_resolved"] in clause and "post hoc" in clause
    assert "the mean is against the agent and its interval includes zero" in clause
    for rel, text in METADATA_TEXTS.items():
        assert hw.canon(clause) in hw.canon(text), rel
    assert hw.metadata_problems(METADATA_TEXTS, SPLIT, FLOOR) == []


@pytest.mark.parametrize("rel", list(hw.METADATA_FILES))
@pytest.mark.parametrize("phrase", ["not cheaper", "not dearer"])
def test_release_metadata_refuses_directional_wording_in_either_direction(rel, phrase):
    texts = dict(METADATA_TEXTS)
    texts[rel] = texts[rel].replace(hw.VOCABULARY["not_resolved"], phrase, 1)
    assert texts[rel] != METADATA_TEXTS[rel]
    bad = hw.metadata_problems(texts, SPLIT, FLOOR)
    assert any(b.startswith(rel) and "does not carry" in b for b in bad), bad
    assert any(b.startswith(rel) and "where the field is not_resolved" in b for b in bad), bad


def test_release_metadata_clause_moves_with_the_decision_field():
    s = _split("supported_direction", 900.0, [100.0, 1700.0])
    assert "the agent is cheaper" in hw.metadata_clause(s, FLOOR)
    bad = hw.metadata_problems(METADATA_TEXTS, s, FLOOR)
    assert len([b for b in bad if "does not carry" in b]) == len(hw.METADATA_FILES), bad


def test_the_paper_and_blog_clauses_are_the_derived_ones_and_carry_the_intervals():
    rows = hw.paper_blog_clauses(SPLIT, FLOOR)
    texts = {hw.PAPER: hw.canon(PAPER), hw.BLOG: hw.canon(BLOG)}
    assert len(rows) == 6
    for key, row in rows.items():
        assert hw.VOCABULARY["not_resolved"] in row["clause"], key
        assert hw.canon(row["clause"]) in texts[row["file"]], key
        assert "post hoc" in row["clause"], key
    for key in ("paper_introduction_without_date_class", "paper_results_without_date_class"):
        assert r"\vttHfiveNoSurfDelta{} \vttHfiveNoSurfCI{}" in rows[key]["clause"]
    for key in ("paper_introduction_date_tolerant_floor", "paper_results_date_tolerant_floor"):
        assert r"\vphDateTolDelta{} \vphDateTolCI{}" in rows[key]["clause"]
    for key in ("blog_without_date_class", "blog_date_tolerant_floor"):
        field = rows[key]["field"]
        c = hw.fields(SPLIT, FLOOR)[field]
        assert hw.blog_interval(c) in rows[key]["clause"]
        assert hw.blog_interval(c) in BLOG


@pytest.mark.parametrize("phrase", ["the floor is cheaper", "the agent is cheaper", "not cheaper",
                                    "not dearer", "the floor wins", "the agent is behind"])
def test_neither_direction_can_be_written_in_the_paper_or_blog_windows(phrase):
    """Overstating against the agent and overstating for it are refused alike there too."""
    for name, text in ((hw.PAPER, PAPER), (hw.BLOG, BLOG)):
        mutated = text.replace(hw.VOCABULARY["not_resolved"], phrase, 1)
        assert mutated != text
        pair = (mutated, BLOG) if name == hw.PAPER else (PAPER, mutated)
        bad = hw.paper_blog_problems(*pair, SPLIT, FLOOR)
        assert any(b.startswith(name) and "anchored H5 clause" in b for b in bad), bad
        assert any(b.startswith(name) and ("gives a direction outside" in b or "where the field is not_resolved" in b)
                   for b in bad), bad


def test_the_paper_and_blog_clauses_move_with_the_decision_and_the_figures():
    s = _split("supported_direction", 900.0, [100.0, 1700.0])
    bad = hw.paper_blog_problems(PAPER, BLOG, s, FLOOR)
    assert any(hw.PAPER in b and "anchored H5 clause" in b for b in bad), bad
    assert any(hw.BLOG in b and "anchored H5 clause" in b for b in bad), bad
    s = copy.deepcopy(SPLIT)
    s["contrasts"][WITHOUT]["point"] += 1.0
    assert any(hw.BLOG in b and "anchored H5 clause" in b
               for b in hw.paper_blog_problems(PAPER, BLOG, s, FLOOR))


def test_a_missing_paper_or_blog_anchor_fails_instead_of_passing_unread():
    paper = PAPER.replace("on the semantically reworded\n  classes the agent finds", "on the classes the agent finds", 1)
    assert any("paper_introduction" in b and "missing its start or end" in b
               for b in hw.paper_blog_problems(paper, BLOG, SPLIT, FLOOR))
    blog = BLOG.replace("That split is of the mean", "That reading is of the mean", 1)
    assert any("blog_v22" in b and "missing its start or end" in b
               for b in hw.paper_blog_problems(PAPER, blog, SPLIT, FLOOR))


def test_the_wording_of_d199_is_refused_while_the_field_is_not_resolved():
    old = README.replace(_clause(hw.README, "without_date_class"),
                         _clause(hw.README, "without_date_class").split(", without")[0] + ", " + hw.REPLACED)
    assert old != README
    bad = hw.prose_problems(old, LLMS, SPLIT, FLOOR)
    assert any("does not carry" in b for b in bad)
    assert any("gives a direction outside a clause derived from a field: cheaper" in b for b in bad)
    assert any("`not cheaper` where the field is not_resolved" in b for b in bad)


@pytest.mark.parametrize("phrase", ["the floor is cheaper", "the agent is not cheaper", "the agent is dearer",
                                    "the floor is not cheaper", "the floor wins", "the agent is behind"])
def test_neither_direction_can_be_written_over_the_unresolved_slice(phrase):
    """Overstating against the agent and overstating for it are refused alike."""
    for name, text in ((hw.README, README), (hw.LLMS, LLMS)):
        mutated = text.replace(hw.VOCABULARY["not_resolved"], phrase, 1)
        assert mutated != text
        pair = (mutated, LLMS) if name == hw.README else (README, mutated)
        bad = hw.prose_problems(*pair, SPLIT, FLOOR)
        assert any(b.startswith(name) and "does not carry" in b for b in bad), bad
        assert any(b.startswith(name) and "gives a direction outside" in b for b in bad), bad


@pytest.mark.parametrize("decision,point,ci,words", [
    ("supported_direction", 900.0, [100.0, 1700.0], "the agent is cheaper (post hoc)"),
    ("opposite_direction", -900.0, [-1700.0, -100.0], "the floor is cheaper (post hoc)"),
    ("not_resolved", 900.0, [-100.0, 1700.0],
     ("the contrast is not resolved in either direction (post hoc; the mean is for the agent and its "
      "interval includes zero)")),
])
def test_another_field_derives_another_clause_and_refuses_the_committed_one(decision, point, ci, words):
    s = _split(decision, point, ci)
    assert _clause(hw.README, "without_date_class", split=s).endswith("without the date-format class " + words)
    bad = hw.prose_problems(README, LLMS, s, FLOOR)
    assert any(b.startswith(hw.README) and "does not carry" in b for b in bad), bad
    # llms.txt carries the reading without the sign of the mean: it moves only with the decision
    assert any(b.startswith(hw.LLMS) and "does not carry" in b for b in bad) == (decision != "not_resolved"), bad
    # and a README rewritten to the derived clause passes the clause rule for that field
    rewritten = README.replace(_clause(hw.README, "without_date_class"), _clause(hw.README, "without_date_class", split=s))
    assert not [b for b in hw.prose_problems(rewritten, LLMS, s, FLOOR)
                if b.startswith(hw.README) and "first screen" in b]


def test_a_decision_that_contradicts_its_interval_or_has_no_words_is_an_error_not_a_guess():
    s = copy.deepcopy(SPLIT)
    s["contrasts"][WITHOUT]["decision"] = "supported_direction"       # the interval still includes zero
    assert any("does not agree with the interval" in b for b in hw.prose_problems(README, LLMS, s, FLOOR))
    s["contrasts"][WITHOUT]["decision"] = "inconclusive"
    assert any("no wording for decision" in b for b in hw.prose_problems(README, LLMS, s, FLOOR))


def test_the_registered_direction_is_written_only_while_the_registered_field_gives_it():
    s = copy.deepcopy(SPLIT)
    s["contrasts"]["registered_all_classes"]["decision"] = "not_resolved"
    bad = hw.prose_problems(README, LLMS, s, FLOOR)
    for name in (hw.README, hw.LLMS):
        assert any(b.startswith(name) and "gives a direction outside" in b and "cheaper" in b for b in bad), bad


def test_the_date_floor_clause_follows_the_measured_counterfactual():
    f = copy.deepcopy(FLOOR)
    f["d058_proxy_vs_measurement"]["measured_date_tolerant_floor"].update(
        decision="opposite_direction", ci95=[-3000.0, -100.0])
    bad = hw.prose_problems(README, LLMS, SPLIT, f)
    assert any(b.startswith(hw.README) and "the floor is cheaper" in b for b in bad), bad
    assert any(b.startswith(hw.LLMS) and "the floor is cheaper" in b for b in bad), bad


def test_the_figures_of_the_two_unresolved_slices_are_the_artifacts():
    figs = hw.figures(SPLIT, FLOOR)
    v22 = hw.v22_passage(README)
    assert v22 and all(t in v22 for t in figs)
    for key, delta in (("point", 1.0), ("n_a_cheaper", 1)):
        s = copy.deepcopy(SPLIT)
        s["contrasts"][WITHOUT][key] += delta
        assert any("v2.2 H5 line does not carry" in b for b in hw.prose_problems(README, LLMS, s, FLOOR))
    s = copy.deepcopy(SPLIT)
    s["contrasts"]["worlds_without_surface_form_defect"]["ci95"][1] += 1.0
    assert any("v2.2 H5 line does not carry" in b for b in hw.prose_problems(README, LLMS, s, FLOOR))


def test_a_passage_without_its_anchors_fails_instead_of_passing_unread():
    bad = hw.prose_problems(README.replace(hw.README_END, "That reading is not confirmatory."), LLMS, SPLIT, FLOOR)
    assert any("no H5 passage" in b for b in bad)
    bad = hw.prose_problems(README, LLMS.replace(hw.LLMS_BEGIN, "on the slice"), SPLIT, FLOOR)
    assert any(b.startswith(hw.LLMS) and "no H5 passage" in b for b in bad)


def test_the_record_holds_the_repaired_paper_and_blog_census():
    rec = json.loads((REPO / hw.RECORD).read_text())
    assert sorted(rec["paper_blog"]["clauses"]) == sorted(hw.paper_blog_clauses(SPLIT, FLOOR))
    assert sorted(rec["paper_blog"]["windows"]) == sorted(hw.PB_WINDOWS)
    assert sorted(rec["release_metadata"]["files"]) == sorted(hw.METADATA_FILES)
    assert rec["not_cheaper_occurrences_in_the_paper_and_blog"] == {
        rel: hw.canon((REPO / rel).read_text()).count("not cheaper") for rel in hw.PAPER_BLOG}
    assert rec["status"] == "post_hoc" and rec["extends"] == "D206"


def test_the_audit_of_d199_holds_the_same_sentence():
    import w12_adversarial_audit as au
    fill = {"tp": SPLIT["groups"]["semantic"]["tp_b"], "n": SPLIT["groups"]["semantic"]["defects"]}
    assert _clause(hw.README, "without_date_class").startswith(au.SCOPED.format(**fill))
    assert "not cheaper" not in au.SCOPED
