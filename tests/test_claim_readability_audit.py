"""The claim and readability audit (D185, post hoc): the tree passes its own rules, the
committed record is current, and each rule fails on the edit it is there to catch.

Reads committed files and copies of them in a scratch directory; no episode, no TeX.
"""
from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location(
    "claim_readability_audit", REPO / "scripts/claim_readability_audit.py")
cra = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cra)

COPIED = (*cra.PROSE, cra.TEX, cra.ANALYSIS, cra.STUFFING, "paper/V22_HOOKS.md", *cra.DRAFTS)


@pytest.fixture()
def tree(tmp_path: Path) -> Path:
    for rel in COPIED:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / rel, tmp_path / rel)
    shutil.copytree(REPO / "paper/figures", tmp_path / "paper/figures")
    shutil.copytree(REPO / "paper/tables", tmp_path / "paper/tables")
    for d in cra.GENERATOR_DIRS:
        (tmp_path / d).mkdir(parents=True, exist_ok=True)
        for p in (REPO / d).glob("*.py"):
            shutil.copy(p, tmp_path / d / p.name)
    for name in cra.V1_COPIES:
        shutil.copy(REPO / "docs/article" / name, tmp_path / "docs/article" / name)
    return tmp_path


def edit(root: Path, rel: str, old: str, new: str) -> None:
    text = (root / rel).read_text()
    assert text.count(old) == 1, (rel, old)
    (root / rel).write_text(text.replace(old, new))


def failed(root: Path) -> dict[str, list[str]]:
    return {c["id"]: c["findings"] for c in cra.build(root)["checks"] if not c["ok"]}


def test_the_tree_holds_every_rule_and_the_committed_record_is_current():
    report = cra.build()
    assert [c["id"] for c in report["checks"] if not c["ok"]] == []
    assert (REPO / cra.OUT_JSON).read_text() == cra.dumps(report)
    assert (REPO / cra.OUT_MD).read_text() == cra.render(report)
    assert cra.main(["--check"]) == 0


def test_a_scratch_copy_reads_as_the_tree_does(tree):
    assert failed(tree) == {}
    assert cra.build(tree)["legacy_strong_floor"] == cra.build()["legacy_strong_floor"]


def test_the_clause_is_derived_from_the_intervals_of_the_analysis_file(tree):
    a = json.loads((REPO / cra.ANALYSIS).read_text())["contrasts"]
    lg = cra.legacy(REPO)
    for (key, word), row in zip(cra.NOISES, lg["rows"]):
        c = a[f"book4_minus_{cra.AGENT}|{key}"]
        lo, hi = c["ci95"]
        assert row["noise"] == word and row["resolved"] == (lo > 0 or hi < 0) == c["excludes_zero"]
    # an analysis file in which the noisy contrast were resolved asks for other words
    p = tree / cra.ANALYSIS
    data = json.loads(p.read_text())
    k = f"book4_minus_{cra.AGENT}|noisy_scan"
    data["contrasts"][k].update(ci95=[-5437.2, -3.0], excludes_zero=True)
    p.write_text(json.dumps(data))
    assert cra.legacy(tree)["clause"] == "resolved on clean, mild and noisy scans"
    assert "strong_floor_reading" in failed(tree)


@pytest.mark.parametrize("rel, old, new", [
    ("README.md", "-1,048 [-5,437, +3,582] on noisy", "-1,048 [-5,437, -3,582] on noisy"),
    ("README.md", "resolved on clean and mild scans and not resolved on noisy scans",
     "resolved on every regime"),
    ("paper/blog.md", "-4,589 [-7,360, -2,165] on mild", "-4,598 [-7,360, -2,165] on mild"),
    ("paper/malha.tex", ("means: the paired floor-minus-agent contrast is resolved on clean and "
     "mild scans and\nnot resolved on noisy scans."), "means."),
    ("paper/malha.tex", ("on the mean in every noise regime of the legacy pool\n(the paired "
     "contrast is resolved on clean and mild scans and not resolved on noisy\nscans)."),
     "on every noise regime of the legacy pool."),
])
def test_quoting_the_floor_means_without_the_paired_reading_fails(tree, rel, old, new):
    edit(tree, rel, old, new)
    assert "strong_floor_reading" in failed(tree)


def test_a_blog_amount_the_analysis_file_does_not_hold_fails(tree):
    edit(tree, "paper/blog.md", "R$35,155/world", "R$35,515/world")
    found = failed(tree)["blog_amounts"]
    assert any("R$35,515 is not a figure" in f for f in found)
    assert any("R$35,155 of" in f and "is not quoted" in f for f in found)


def test_the_withdrawn_pixel_reading_without_its_qualifier_fails(tree):
    edit(tree, "paper/blog.md",
         "On that legacy pool it also beat that naive floor decisively on noisy scans, the naive "
         "floor being the Tesseract-regex `ocr_rules`; that reading did not replicate on the "
         "regenerated v2.2 pool and is withdrawn as a general claim (see \"Scan modality\").",
         "It also beats the naive Tesseract-regex `ocr_rules` floor on noisy scans.")
    edit(tree, "paper/blog.md", "and it is a reading of the legacy pool:", ":")
    assert any(f.startswith("paper/blog.md:") for f in failed(tree)["retracted_in_place"])


def test_decisive_over_an_unresolved_contrast_or_with_no_interval_fails(tree):
    edit(tree, "README.md", "- therefore the honest headline is",
         "- the floor is decisively cheaper on noisy scans;\n- therefore the honest headline is")
    assert any("README.md" in f for f in failed(tree)["strength_words"])
    p = tree / cra.ANALYSIS
    data = json.loads(p.read_text())
    data["contrasts"][f"ocr_minus_{cra.AGENT}|noisy_scan"]["excludes_zero"] = False
    p.write_text(json.dumps(data))
    assert any("includes zero" in f for f in failed(tree)["strength_words"])


def test_a_result_caption_without_its_status_fails_and_exemptions_are_floats(tree):
    edit(tree, "paper/malha.tex", "\nExploratory: the v1 filesystem exposed defect-class "
         "metadata to the agents (D042), so\nthese are leak-exposed measurements.}\n"
         "\\label{fig:regime}", "}\n\\label{fig:regime}")
    assert any("fig:regime" in f for f in failed(tree)["caption_status"])
    labels = {f["label"] for f in cra.floats(REPO)}
    assert set(cra.NO_READING) <= labels
    # no exempt float is one that prints a contrast
    assert not {"tab:v22contrasts", "tab:v2contrasts", "tab:headline", "tab:v22grid"} \
        & set(cra.NO_READING)


def test_an_old_draft_without_its_notice_fails(tree):
    p = tree / "docs/article/malha-paper.md"
    p.write_text("\n".join(p.read_text().splitlines()[2:]))
    assert any("malha-paper.md" in f for f in failed(tree)["stale_drafts"])


def test_the_notice_leaves_the_old_drafts_otherwise_as_they_were():
    """Against the wave-11 integrated head where the clone holds it; a clone that does not
    hold it (a shallow one) is asked for the notice only."""
    base = "bdb6ac6ef2b273ad3c5ab32e63bef57b4aecd80c"
    for rel in cra.DRAFTS:
        new = (REPO / rel).read_text()
        assert cra.DRAFT_NOTICE in "\n".join(new.splitlines()[:12])
        shown = subprocess.run(["git", "show", f"{base}:{rel}"], cwd=REPO,
                               capture_output=True, text=True, check=False)
        if shown.returncode == 0:
            old = shown.stdout
            assert new.endswith(old) and cra.DRAFT_NOTICE in new[:len(new) - len(old)]


def test_a_mistyped_digit_in_the_v21_results_section_fails(tree):
    edit(tree, "paper/malha.tex", "pre-ledger interface prices at R\\$35{,}155/world",
         "pre-ledger interface prices at R\\$35{,}551/world")
    assert any("35,551" in f for f in failed(tree)["typed_figures_v21"])


def test_figure_files_are_included_or_declared_and_the_v1_copies_are_byte_copies(tree):
    (tree / "paper/figures/fig9_new.pdf").write_bytes(b"%PDF-1.4\n")
    (tree / "paper/figures/fig2_regime_map.pdf").write_bytes(b"%PDF-1.4 other\n")
    found = failed(tree)["figures"]
    assert any("fig9_new.pdf is in no float" in f for f in found)
    assert any("fig2_regime_map.pdf is not the file" in f for f in found)
