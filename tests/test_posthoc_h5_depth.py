"""D126 (wave-7 lane `h5-dateformat-semantic-decomposition`): the H5 cell by defect,
and the date-format reading stress-tested. Post hoc; committed rows only.

The slow part (a fresh build compared with the committed outputs) is one test;
the others read the committed artifact."""
from __future__ import annotations

import importlib.util
import json
import re
import sys
from decimal import Decimal
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "results/v22/posthoc_h5_depth/h5_depth.json"


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


P = _load("posthoc_h5_depth")


@pytest.fixture(scope="module")
def art() -> dict:
    return json.loads(ART.read_text())


def test_registered_h5_is_unchanged_and_everything_else_is_post_hoc(art):
    reg = json.loads((REPO / "results/v22/registered_analysis.json").read_text())
    p = reg["hypotheses"]["H5"]["primary"]
    r = art["registered_h5"]
    assert r["point"] == pytest.approx(p["point"]) and r["ci95"] == p["ci95"]
    assert r["decision"] == reg["hypotheses"]["H5"]["decision_primary"]
    assert art["status"] == "post_hoc" and P.DECISION in art["decision_entry"]
    assert "not_a_registered_reading" in art
    assert any("post hoc" in x for x in art["limits"])
    assert any("not audited" in x for x in art["limits"])


def test_inputs_are_the_committed_files_and_none_is_written(art):
    T = _load("build_v22_tables")
    for v in art["inputs"].values():
        assert T.sha256_file(REPO / v["path"]) == v["sha256"], v["path"]
    written = {str(p.relative_to(REPO)) for p in
               (P.OUT, P.SUMMARY, P.TABLE_LEDGER, P.TABLE_SWAP, P.MACROS)}
    assert not written & {v["path"] for v in art["inputs"].values()}
    # the script reads the frozen floor's source for one literal and never writes under src/
    src = Path(P.__file__).read_text()
    assert "write_text" in src and not re.search(r"ARMS_SRC\.write|open\([^)]*['\"]w", src)
    assert P.frozen_pattern().pattern == art["regex_reading_stress"]["frozen_pattern"]["pattern"]


def test_ledger_adds_up_to_the_registered_point_and_to_the_class_artifact(art):
    led, cp = art["ledger"], art["count_vs_price"]
    entries = led["entries"]
    assert len(entries) == led["n_defects"] == led["per_kind"]["all"]["defects"]
    floor, agent = art["cell"]["floor"], art["cell"]["agent"]
    n = art["cell"]["n_worlds"]
    gained = sum((Decimal(e["exposure"]) for e in entries
                  if e["found"][agent] and not e["found"][floor]), Decimal(0))
    lost = sum((Decimal(e["exposure"]) for e in entries
                if e["found"][floor] and not e["found"][agent]), Decimal(0))
    recall_term = (gained - lost) / n
    assert recall_term == Decimal(led["per_kind"]["all"]["net_exposure_agent_minus_floor_per_world"])
    fp_term = Decimal(cp["false_positive_term_per_world"])
    assert float(recall_term + fp_term) == pytest.approx(art["registered_h5"]["point"])
    # the kinds partition the defects, and the date-format class is not in the semantic total
    kinds = led["per_kind"]
    assert sum(kinds[k]["defects"] for k in P.KINDS) == kinds["all"]["defects"]
    assert kinds["semantic"]["defects"] == sum(led["per_class"][c]["defects"] for c in P.SEMANTIC)
    assert P.SURFACE not in P.SEMANTIC
    assert kinds["surface_form"]["defects"] == led["per_class"][P.SURFACE]["defects"]
    # class counts equal the D058 artifact
    hd = json.loads((REPO / "results/v22/h5_decomposition.json").read_text())
    for cls, v in hd["per_class"].items():
        if v["defects"]:
            t = led["per_class"][cls]
            assert (t["defects"], t["floor"]["found"], t["agent"]["found"]) == \
                (v["defects"], v["tp_a"], v["tp_b"]), cls


def test_swap_curve_ends_are_the_registered_reading_and_the_d065_measurement(art):
    sw = art["regex_reading_stress"]["swap_curve"]
    curve = sw["curve"]
    assert [c["k"] for c in curve] == list(range(sw["n_date_worlds"] + 1))
    reg = art["registered_h5"]
    da = json.loads((REPO / "results/v22/posthoc_date_floor/date_floor_counterfactual.json").read_text())
    tol = da["variants"][P.TOLERANT]["contrasts_vs_agent"]["all_classes"]
    for key in ("largest_exposure_first", "smallest_exposure_first"):
        assert curve[0][key]["ci95"] == reg["ci95"]
        assert curve[-1][key]["ci95"] == tol["ci95"]
        assert curve[-1][key]["point"] == pytest.approx(tol["point"])
        pts = [c[key]["point"] for c in curve]
        assert pts == sorted(pts, reverse=True)        # each parsed stamp helps the floor
    for c in curve:                                    # the two orders bracket every subset
        lo, hi = c["largest_exposure_first"]["point"], c["smallest_exposure_first"]["point"]
        assert lo - 1e-6 <= c["mean_point_over_all_subsets"] <= hi + 1e-6


def test_stated_directions_hold_and_unfavourable_ones_are_reported(art):
    assert P.guards(art) == []
    ss, rx = art["semantic_slice_stress"], art["regex_reading_stress"]
    # the readings that are bad for the agent are in the artifact and in the summary
    af = ss["with_every_false_positive_charged"]
    assert {k for k in af if k != "what"} == {"r250", "r1500"}
    sp = rx["tolerant_floor_vs_agent_by_world_split"]
    summary = (ART.parent / "SUMMARY.md").read_text()
    for needle in ("With every false positive of each arm charged",
                   "Tolerant floor against the agent, worlds with a date defect",
                   "Limits:", "Not a registered reading"):
        assert needle in summary, needle
    assert sp["worlds_with_date_defect"]["n_worlds"] + \
        sp["worlds_without_date_defect"]["n_worlds"] == art["cell"]["n_worlds"]
    # the reading that is good for the agent stays: the semantic slice favours it as in D058
    hd = json.loads((REPO / "results/v22/h5_decomposition.json").read_text())
    ref = hd["contrasts"]["semantic_classes_only"]
    assert ss["base"]["ci95"] == ref["ci95"] and ss["base"]["decision"] == ref["decision"]
    # a guard fires when a direction the paper states is reversed
    broken = json.loads(json.dumps(art))
    broken["semantic_slice_stress"]["leave_one_world_out"][
        "worlds_whose_removal_changes_the_reading"] = [701]
    broken["regex_reading_stress"]["stamps_of_the_injected_defects"]["reworded"][
        "stamps_the_frozen_pattern_matches"] = 1
    assert len(P.guards(broken)) == 2


def test_paper_and_docs_use_generated_figures_and_keep_the_label(art):
    tex = (REPO / "paper/malha.tex").read_text()
    flat = " ".join(tex.split())
    assert "\\input{tables/v22_h5_depth_macros}" in tex
    for label in ("tab:v22h5ledger", "tab:v22h5swap"):
        assert f"\\label{{{label}}}" in tex and f"\\ref{{{label}}}" in tex
    macros = (REPO / "paper/tables/v22_h5_depth_macros.tex").read_text()
    defined = set(re.findall(r"\\newcommand\{\\(vhd\w+)\}", macros))
    used = set(re.findall(r"\\(vhd[A-Za-z]+)", tex))
    assert used and used <= defined, used - defined
    # the paragraph carries the label, the registered reading and the limits
    para = flat.split("\\emph{Counts against prices,")[1].split("\\begin{table}")[0]
    assert f"(post hoc, {P.DECISION})" in flat.split("\\emph{Counts against prices,")[1][:200]
    assert "None of this is a registered reading" in para
    assert "no false positive was audited by hand" in para
    # no figure is typed in that paragraph: digits appear only in price labels and in `k`
    # (a file name in \\path{} is not a figure: D207 put a paragraph that names two files before the table)
    bare = re.sub(r"R\\\$[0-9{},]+|\\S[0-9.]+|D0?[0-9]+|\\ref\{[^}]*\}|\\path\{[^}]*\}", "", para)
    assert not re.search(r"\d", bare), re.findall(r".{20}\d.{20}", bare)
    # the registered H5 sentence above it is untouched
    assert "That result stands as registered." in flat
    for doc in ("README.md", "docs/HANDOFF.md", "docs/RED-TEAM.md", "docs/DECISIONS.md"):
        text = (REPO / doc).read_text()
        assert "posthoc_h5_depth" in text, doc
    dec = (REPO / "docs/DECISIONS.md").read_text()
    entry = dec.split("lane `h5-dateformat-semantic-decomposition`")[1]
    assert "POST HOC" in entry[:200] and "Reversal" in entry
    assert "No frozen file is edited" in entry


def test_outputs_are_rendered_from_the_artifact(art):
    assert (ART.parent / "SUMMARY.md").read_text() == P.summary_md(art)
    assert (REPO / "paper/tables/v22_h5_depth_ledger.tex").read_text() == P.ledger_tex(art)
    assert (REPO / "paper/tables/v22_h5_depth_swap.tex").read_text() == P.swap_tex(art)
    assert (REPO / "paper/tables/v22_h5_depth_macros.tex").read_text() == P.macros_tex(art)


def test_committed_outputs_equal_a_fresh_build():
    assert P.main(["--check"]) == 0
