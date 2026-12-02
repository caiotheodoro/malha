"""The training paragraph's episode count is the count of the committed rows (D155).

README.md ("Training evidence") and the last paragraph of the paper's abstract say in how
many locked episodes the corrected GRPO policy emits no finding of its own. D149 and the
wave-9 verifier (non-blocking item 7) recorded that no test read that figure. It is read
here through scripts/training_claim_gate.py: the committed artifact is the one the rows
build, every registered span carries the artifact's sentence, no span types a number the
artifact does not hold, no other swept file restates the count, and the committed PDF is
the one compiled from the source that was read. Every negative control changes a copy in
memory or in tmp_path; no test here compiles, runs an episode or writes into the tree.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import shutil
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("training_claim_gate", REPO / "scripts/training_claim_gate.py")
G = importlib.util.module_from_spec(spec)
spec.loader.exec_module(G)

ARTIFACT = G.build(REPO)
CLAIM = G.Claim(ARTIFACT)
PROSE = G.read_prose(REPO)


def swapped(digit_string: str) -> str:
    """Another count of the same shape: the numerator one lower. Derived, not typed."""
    zero, n = digit_string.split("/")
    return f"{int(zero) - 1}/{n}"


# ------------------------------------------------------------------ the tree as committed

def test_the_committed_artifact_is_the_one_the_rows_build():
    assert (REPO / G.OUT).read_text() == G.render(ARTIFACT)
    assert ARTIFACT["inputs"] == {p: hashlib.sha256((REPO / p).read_bytes()).hexdigest() for p in G.INPUTS}


def test_the_words_of_the_sentence_hold_on_the_rows():
    assert CLAIM.unsupported == []
    grpo = ARTIFACT["arms"][G.GRPO]
    assert grpo["episodes_with_zero_model_origin_findings"] == grpo["episodes"]
    assert ARTIFACT["grpo_vs_sft"]["worlds_with_equal_neutral_loss"] == grpo["episodes"]
    assert ARTIFACT["shape_gate"]["verdict"] == "fail"
    assert grpo["median_tool_calls"] > ARTIFACT["shape_gate"]["median_tool_calls_at_most"]


def test_the_build_reproduces_the_committed_decomposition_on_the_arms_it_covers():
    post = json.loads((REPO / G.POSTFIX).read_text())["arms"]
    assert set(post) == {G.BASE, G.SFT}  # the GRPO arm is in no committed decomposition: the gap D155 fills
    for arm, theirs in post.items():
        assert ARTIFACT["arms"][arm]["episodes_with_zero_model_origin_findings"] == theirs["zero_model_origin_rows"]
        assert ARTIFACT["arms"][arm]["model_origin_findings"] == theirs["model_origin_findings"]


def test_readme_and_abstract_and_every_other_span_carry_the_artifact_count():
    assert G.prose_findings(ARTIFACT, PROSE) == []
    ids = {s.id for s in G.SPANS}
    assert {"readme_training_evidence", "abstract_trainability"} <= ids
    for span in G.SPANS:
        a, b = G.locate(PROSE[span.file], span)
        assert CLAIM.count in PROSE[span.file][a:b] or span.id in {"paper_appendix_sft", "paper_appendix_grpo_shape"}
    assert ARTIFACT["spans"] == [{"id": s.id, "file": s.file} for s in G.SPANS]


def test_the_committed_pdf_is_compiled_from_the_source_that_was_read():
    bad, note = G.paper_findings(ARTIFACT, REPO)
    assert bad == [], note


def test_the_whole_check_passes_on_the_tree():
    assert G.check(REPO) == []


# ------------------------------------------------------------------ prose -> artifact

@pytest.mark.parametrize("span_id", ["readme_training_evidence", "abstract_trainability", "blog_8b_training",
                                     "paper_limitations_h4", "training_diagnostic", "v2_status_behavior"])
def test_negative_control_a_changed_count_in_a_span_is_refused(span_id):
    span = next(s for s in G.SPANS if s.id == span_id)
    a, b = G.locate(PROSE[span.file], span)
    text = PROSE[span.file]
    wrong = {**PROSE, span.file: text[:a] + text[a:b].replace(CLAIM.count, swapped(CLAIM.count)) + text[b:]}
    assert wrong != PROSE
    bad = G.prose_findings(ARTIFACT, wrong)
    assert any(x.startswith(f"{span_id}: ") and "does not carry" in x for x in bad)
    assert any(x.startswith(f"{span_id}: ") and "types" in x for x in bad)


def test_negative_control_a_number_added_to_a_span_is_refused():
    span = next(s for s in G.SPANS if s.id == "readme_training_evidence")
    text = PROSE["README.md"]
    a, _ = G.locate(text, span)
    extra = str(CLAIM.n + 1)
    wrong = {**PROSE, "README.md": text[:a] + text[a:].replace("Known training limitations", f"On {extra} runs, known training limitations", 1)}
    assert wrong != PROSE
    assert [x for x in G.prose_findings(ARTIFACT, wrong) if "types" in x and extra in x]


def test_negative_control_a_changed_shape_figure_in_the_paper_is_refused():
    typed = rf"$\leq {CLAIM.threshold}$"
    assert PROSE[G.TEX].count(typed) >= 2
    wrong = {**PROSE, G.TEX: PROSE[G.TEX].replace(typed, rf"$\leq {int(CLAIM.threshold) + 1}$")}
    bad = G.prose_findings(ARTIFACT, wrong)
    assert any(x.startswith("paper_trainability_summary: ") for x in bad)
    assert any(x.startswith("paper_appendix_grpo_shape: ") for x in bad)


def test_negative_control_a_removed_paragraph_is_refused():
    span = next(s for s in G.SPANS if s.id == "readme_training_evidence")
    a, b = G.locate(PROSE["README.md"], span)
    wrong = {**PROSE, "README.md": PROSE["README.md"][:a] + PROSE["README.md"][b:]}
    assert any("readme_training_evidence: the span is not in README.md" in x for x in G.prose_findings(ARTIFACT, wrong))


def test_negative_control_a_restatement_outside_a_registered_span_is_refused():
    line = f" The policy emits zero model-origin findings in {CLAIM.count} episodes."
    for file in ("CITATION.cff", "docs/HANDOFF.md", "README.md"):
        assert file in PROSE
        bad = G.prose_findings(ARTIFACT, {**PROSE, file: PROSE[file] + line})
        assert any(x.startswith(f"{file}: restates the count") for x in bad), file


# ------------------------------------------------------------------ artifact -> prose

def scratch(tmp_path: Path) -> Path:
    for rel in G.INPUTS:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / rel, tmp_path / rel)
    return tmp_path


def rewrite_rows(root: Path, change) -> None:
    rows = [json.loads(line) for line in (root / G.ROWS).read_text().splitlines()]
    change(rows)
    (root / G.ROWS).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))


def test_negative_control_rows_with_one_model_finding_move_the_artifact_and_the_prose_fails(tmp_path):
    root = scratch(tmp_path)

    def one_receipt(rows):
        row = next(r for r in rows if r["arm"] == G.GRPO and r["findings"])
        row["findings"][0]["receipt_ids"] = ["rcpt_0001"]
    rewrite_rows(root, one_receipt)
    moved = G.build(root)
    assert G.render(moved) != (REPO / G.OUT).read_text()
    claim = G.Claim(moved)
    assert claim.count == swapped(CLAIM.count)
    assert "zero model-origin findings (GRPO)" in claim.unsupported
    bad = G.prose_findings(moved, PROSE)
    assert any("no longer supports the words 'zero model-origin findings (GRPO)'" in x for x in bad)


def test_negative_control_a_loss_that_differs_from_sft_is_refused_before_any_figure_is_used(tmp_path):
    root = scratch(tmp_path)

    def one_loss(rows):
        row = next(r for r in rows if r["arm"] == G.GRPO)
        row["neutral_loss"] = str(G.Decimal(row["neutral_loss"]) + 1)
    rewrite_rows(root, one_loss)
    with pytest.raises(G.Stale):  # the rows no longer answer to results/v2/analysis.json
        G.build(root)


def test_negative_control_a_shorter_median_passes_the_shape_gate_and_the_words_fall(tmp_path):
    root = scratch(tmp_path)

    def short(rows):
        for r in rows:
            if r["arm"] == G.GRPO:
                r["n_tool_calls"] = 1
    rewrite_rows(root, short)
    moved = G.build(root)
    assert moved["shape_gate"]["verdict"] == "pass"
    assert any("fails the shape gate" in x for x in G.prose_findings(moved, PROSE))


def test_negative_control_a_dropped_episode_changes_the_denominator(tmp_path):
    root = scratch(tmp_path)

    def drop(rows):
        rows.remove(next(r for r in rows if r["arm"] == G.BASE))
    rewrite_rows(root, drop)
    with pytest.raises(G.Stale):  # the base arm no longer reproduces the committed decomposition
        G.build(root)


def test_negative_control_the_threshold_is_read_from_the_registration(tmp_path):
    root = scratch(tmp_path)
    text = (root / G.PREREG).read_text()
    m = G.SHAPE_TARGET.search(text)
    raised = str(int(ARTIFACT["arms"][G.GRPO]["median_tool_calls"]) + 1)
    (root / G.PREREG).write_text(text[:m.start(1)] + raised + text[m.end(1):])
    moved = G.build(root)
    assert moved["shape_gate"]["verdict"] == "pass" and G.Claim(moved).unsupported == ["fails the shape gate"]


# ------------------------------------------------------------------ stale paper

def paper_tree(tmp_path: Path) -> Path:
    for rel in (G.MANIFEST, G.TEX, G.PDF):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / rel, tmp_path / rel)
    return tmp_path


def test_negative_control_a_source_edited_after_the_pdf_was_built_is_stale(tmp_path):
    root = paper_tree(tmp_path)
    tex = (root / G.TEX).read_text()
    (root / G.TEX).write_text(tex.replace(f"in {CLAIM.count} episodes", f"in {swapped(CLAIM.count)} episodes", 1))
    bad, _ = G.paper_findings(ARTIFACT, root, text=None)
    assert any("the committed PDF may be stale" in x for x in bad)


def test_negative_control_a_pdf_that_is_not_the_recorded_one_is_refused(tmp_path):
    root = paper_tree(tmp_path)
    with (root / G.PDF).open("ab") as f:
        f.write(b"\n")
    bad, _ = G.paper_findings(ARTIFACT, root, text=None)
    assert bad == [f"{G.PDF} is not the PDF {G.MANIFEST} records"]


def test_negative_control_pdf_text_with_another_count_or_a_missing_sentence_is_refused():
    in_source = len(G.RESTATEMENT.findall(PROSE[G.TEX]))
    good = " ".join([f"model-origin findings in {CLAIM.count} episodes"] * in_source)
    assert G.paper_findings(ARTIFACT, REPO, text=good)[0] == []
    other = good.replace(CLAIM.count, swapped(CLAIM.count), 1)
    assert any("prints" in x for x in G.paper_findings(ARTIFACT, REPO, text=other)[0])
    fewer = " ".join([f"model-origin findings in {CLAIM.count} episodes"] * (in_source - 1))
    assert any("times" in x for x in G.paper_findings(ARTIFACT, REPO, text=fewer)[0])
    # a line break inside the hyphenated word, as pdftotext prints it
    assert G.PDF_COUNT.findall(f"model- origin findings in {CLAIM.count}") == [CLAIM.count]


def test_without_pdftotext_the_hashes_are_still_read(monkeypatch):
    monkeypatch.setattr(G.shutil, "which", lambda name: None)
    bad, note = G.paper_findings(ARTIFACT, REPO)
    assert bad == [] and "not installed" in note
