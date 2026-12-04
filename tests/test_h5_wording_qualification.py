"""The "date format, not wording" sentences and their qualification (D201, post hoc):
scripts/h5_wording_qualification.py. Reads prose and two committed artifacts; no network, no build.
"""
from __future__ import annotations

import copy
import json
import shutil
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import h5_wording_qualification as hq

SPLIT = json.loads((REPO / hq.H5_SPLIT).read_text())
CROSS = json.loads((REPO / hq.H5_CROSS).read_text())
TEXTS = hq.read_surfaces()


def bad(texts=None, split=SPLIT, cross=CROSS):
    return hq.problems({**TEXTS, **(texts or {})}, split, cross)


def swap(file, old, new, count=1):
    text = TEXTS[file]
    assert text.count(old) == count, (file, old, text.count(old))
    return {file: text.replace(old, new)}


def test_every_listed_sentence_is_qualified_and_the_record_is_what_the_script_writes():
    assert bad() == []
    rec = hq.build()
    assert (REPO / hq.RECORD).read_text() == hq.dumps(rec)
    assert (REPO / hq.DOC).read_text() == hq.render(rec)
    assert all(rec["facts_read"].values())
    assert rec["status_of_margin_rests_on_the_parser_alone"] == "contradicted_under_reference_level"


def test_the_paper_and_the_blog_are_in_the_census_and_each_holds_a_qualifier():
    for f in (hq.PAPER, hq.BLOG, hq.HANDOFF):
        assert hq.ANCHORS[f] and hq.QUALIFIERS[f]
    regions = {q["region"] for q in hq.QUALIFIERS[hq.PAPER].values()}
    assert {"abstract", "introduction", "v22", "conclusion", "appendix"} <= regions


# the sentences as they stood at the wave-13 head, which the verifier's finding 3 names
OLD = [
    (hq.BLOG, "Split by class, it is not a result about wording. The whole margin, on the mean, is one class",
     "It is not a result about wording. The whole margin is one class"),
    (hq.PAPER, "and the margin, split by class, is a date format.}", "and the margin is a date format.}"),
    (hq.PAPER, "but the margin, split by\n  class on the mean, is a date format", "but the margin is a\n  date format"),
    (hq.PAPER, "Split by\nclass on the mean, the whole\nmargin is", "The whole\nmargin is"),
    (hq.PAPER, "its margin, split by class on the mean, comes\nfrom", "its margin comes\nfrom"),
    (hq.README, "and on the mean the whole margin is a delivery-stamp", "and the whole margin is a delivery-stamp"),
]


@pytest.mark.parametrize("file,new,old", OLD, ids=[f"{o[0]}:{i}" for i, o in enumerate(OLD)])
def test_negative_control_the_wording_of_the_wave_13_head_is_refused(file, new, old):
    out = bad(swap(file, new, old))
    assert any(file in b and "is not in the file" in b for b in out), out
    assert any(file in b and "is in no listed anchor" in b for b in out), out


def test_a_new_unqualified_sentence_is_refused_in_every_file():
    for f in hq.SURFACES:
        for extra in ("It is not a result about wording.", "The margin is only a date format.",
                      "The gap is a format, not wording."):
            out = bad({f: TEXTS[f] + "\n\n" + extra + "\n"})
            assert any(f in b and "is in no listed anchor" in b for b in out), (f, extra, out)


def test_a_qualifier_that_is_removed_or_reworded_is_refused():
    out = bad(swap(hq.PAPER, "with both it reads against the agent.\nThe credited level",
                   "with both it is unclear.\nThe credited level"))
    assert any("v22_cross" in b and "with both it reads against the agent" in b for b in out), out
    out = bad(swap(hq.BLOG, "an assumed reference level and not an arm that ran, the frozen floor",
                   "the frozen floor"))
    assert any("blog_cross" in b for b in out), out
    out = bad(swap(hq.HANDOFF, "an assumed reference level and not an arm,", "a measured arm,"))
    assert any("handoff_cross" in b for b in out), out
    out = bad(swap(hq.README, "the paper and the blog carry the same qualification in words",
                   "not in the paper"))
    assert any("readme_cross" in b for b in out), out


def test_the_papers_qualifier_stands_in_the_region_of_its_sentence_and_below_it():
    tex = TEXTS[hq.PAPER]
    head = "\\emph{The parser is not the only thing the margin rests on (post hoc, D183).}"
    a = tex.index(head)
    b = tex.index("\\path{scripts/posthoc_h5_interaction.py}.", a) + len("\\path{scripts/posthoc_h5_interaction.py}.")
    para = tex[a:b]
    # moved to the appendix: the results section no longer holds it
    out = bad({hq.PAPER: tex[:a] + tex[b:] + "\n" + para + "\n"})
    assert any("v22_cross" in b_ and "in region `v22`" in b_ for b_ in out), out
    # moved above the sentences it qualifies
    top = tex.index("\\paragraph{The subtle-wording slice")
    out = bad({hq.PAPER: tex[:top] + para + "\n\n" + tex[top:a] + tex[b:]})
    assert any("stands above" in b_ for b_ in out), out
    # the abstract's clause cannot be supplied by the conclusion or the body
    abstract_clause = "That split by class is of the mean\nand is not a finding that the wording did nothing to the floor"
    out = bad(swap(hq.PAPER, abstract_clause, "That split is post hoc"))
    assert any("abstract_cross" in b_ for b_ in out), out


def test_the_cross_is_typed_without_a_figure_in_the_paper_and_the_blog():
    out = bad(swap(hq.PAPER, "Crossed, the\ntwo add up with no interaction.",
                   "Crossed, the\ntwo add up with no interaction. The credited contrast is 545."))
    assert any("v22_cross" in b and "types a figure" in b for b in out), out
    out = bad(swap(hq.BLOG, "with the date parser as well, the contrast reads against the agent",
                   "with the date parser as well (-7,895), the contrast reads against the agent"))
    assert any("blog_cross" in b for b in out), out


def _cell(key, decision):
    def f(c):
        c["factorial"]["cells"][key]["decision"] = decision
    return f


def _status(sid, value):
    def f(c):
        next(s for s in c["framing"]["sentences"] if s["id"] == sid)["status"] = value
    return f


def _level(c):
    c["factorial"]["levels"]["semantic"]["status"] = "measured arm"


def _recall(c):
    c["factorial"]["levels"]["semantic"]["frozen_floor_recall_original_wording_by_class"]["scan_personal_expense"] = "0.8"


CROSS_MUTATIONS = {
    "credited_alone_not_resolved": _cell("frozen|credited", "supported_direction"),
    "parser_alone_not_resolved": _cell("tolerant|as_run", "supported_direction"),
    "both_against_the_agent": _cell("tolerant|credited", "not_resolved"),
    "no_interaction": _status("components_add_up_without_interaction", "not_licensed"),
    "advantage_not_measured": _status("agent_has_a_semantic_advantage_over_a_repaired_rule", "licensed"),
    "assumed_level_not_an_arm": _level,
    "floor_from_every_defect_to_none": _recall,
}


@pytest.mark.parametrize("key", sorted(CROSS_MUTATIONS))
def test_a_field_that_reads_otherwise_fails_the_clauses_that_rest_on_it(key):
    c = copy.deepcopy(CROSS)
    CROSS_MUTATIONS[key](c)
    out = bad(cross=c)
    assert any(f"(`{key}`)" in b and hq.PAPER in b for b in out), out
    if key not in ("no_interaction", "parser_alone_not_resolved"):   # clauses the blog does not carry
        assert any(f"(`{key}`)" in b and hq.BLOG in b for b in out), out


def test_the_split_is_read_too_and_a_moved_status_asks_for_a_new_entry():
    s = copy.deepcopy(SPLIT)
    s["groups"]["semantic"]["tp_a"] = 3
    assert any("(`floor_from_every_defect_to_none`)" in b for b in bad(split=s))
    c = copy.deepcopy(CROSS)
    _status("margin_rests_on_the_parser_alone", "licensed")(c)
    assert any("need a new dated entry" in b for b in bad(cross=c))


def test_every_fact_a_clause_names_is_computed_and_every_trigger_compiles():
    keys = set(hq.facts(SPLIT, CROSS))
    for f in hq.SURFACES:
        for q in hq.QUALIFIERS[f].values():
            assert {k for _, k in q["clauses"]} <= keys
        for a in hq.ANCHORS[f]:
            assert a["by"] in (hq.IN_PLACE, hq.CLASS_ROW) or a["by"] in hq.QUALIFIERS[f], a
    # each anchor is there for a reason: it holds at least one trigger
    import re
    for f in hq.SURFACES:
        for a in hq.ANCHORS[f]:
            assert any(re.search(p, hq.norm(a["text"]), re.IGNORECASE) for p in hq.TRIGGERS), a


def test_the_record_holds_nothing_an_unrelated_commit_moves():
    raw = (REPO / hq.RECORD).read_text()
    rec = json.loads(raw)
    assert "sha256" not in raw and "line" not in {k for s in rec["surfaces"].values() for a in s["anchors"] for k in a}
    assert set(rec["surfaces"]) == set(hq.SURFACES)


def test_the_committed_pdf_carries_the_qualification():
    if not shutil.which("pdftotext"):
        pytest.skip("pdftotext is not on this machine: the PDF is not read here; make arxiv-check compares "
                    "the committed PDF with the source")
    assert hq.pdf_problems() == []


def test_negative_control_a_pdf_phrase_that_is_not_in_the_pdf_is_reported(monkeypatch):
    if not shutil.which("pdftotext"):
        pytest.skip("pdftotext is not on this machine")
    monkeypatch.setattr(hq, "PDF_PHRASES", ("a sentence that no build of this paper has ever carried",))
    assert len(hq.pdf_problems()) == 1
