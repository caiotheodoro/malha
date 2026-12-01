"""D086: the post hoc positional guess on the delivery-cutoff class.

The slow part (a fresh build compared with the committed outputs) is one test;
the others read the committed artifact."""
from __future__ import annotations

import importlib.util
import inspect
import json
import re
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "results/v22/posthoc_positional/positional_guess.json"


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


P = _load("posthoc_positional_guess")


@pytest.fixture(scope="module")
def art() -> dict:
    return json.loads(ART.read_text())


def test_rule_takes_file_names_only_and_is_the_same_in_every_world():
    ids = ["NFE-000010", "NFE-000010-CANH", "TRAVEL-000003", "NFE-000200-CANH",
           "NFE-000031-CANH", "SERVICE-000009", "NFE-000150-CANH"]
    assert list(inspect.signature(P.positional_guess).parameters) == ["scan_ids", "k"]
    one, two = P.positional_guess(ids, 1), P.positional_guess(ids, 2)
    assert [c["key"] for f in one for c in f["citations"]] == ["000200", "000200"]
    assert [f["citations"][1]["file"] for f in two] == [
        "docs/scans/NFE-000150-CANH.png", "docs/scans/NFE-000200-CANH.png"]
    assert {f["defect_class"] for f in two} == {P.CLASS}
    assert P.positional_guess(list(reversed(ids)), 2) == two
    # the rule's source names no world file, OCR cache or truth
    src = inspect.getsource(P.positional_guess) + inspect.getsource(P.slips)
    assert not re.search(r"open\(|read_text|truth|defects|ocr/", src)


def test_merge_only_adds_guesses_the_floor_did_not_raise():
    g = P.positional_guess(["NFE-000001-CANH", "NFE-000002-CANH"], 2)
    assert P.merge([g[0]], g) == [g[0], g[1]]
    other = {**g[0], "defect_class": "scan_value_alteration"}
    assert P.merge([other], g) == [other, *g]


def test_registered_h5_is_unchanged_and_everything_else_is_post_hoc(art):
    reg = json.loads((REPO / "results/v22/registered_analysis.json").read_text())
    p = reg["hypotheses"]["H5"]["primary"]
    r = art["cells"]["v22_subtle|clean"]["registered_h5_frozen_floor_vs_agent"]
    assert r["point"] == pytest.approx(p["point"]) and r["ci95"] == p["ci95"]
    assert art["status"] == "post_hoc" and "D086" in art["decision_entry"]
    for c in art["cells"].values():
        for v in c["guess"].values():
            for base in (art["strong_floor"], art["no_scan_floor"]):
                assert v[base]["status"] == "post_hoc"


def test_inputs_are_the_committed_files(art):
    T = _load("build_v22_tables")
    for v in art["inputs"].values():
        assert T.sha256_file(REPO / v["path"]) == v["sha256"], v["path"]


def test_stated_directions_hold_and_unfavourable_ones_are_reported(art):
    assert P.guards(art) == []
    c5 = art["cells"]["v22_subtle|clean"]
    S, N, agent = art["strong_floor"], art["no_scan_floor"], art["h5_agent"]
    g2 = c5["guess"]["last2"]
    # every defect of the class is on one of the last two slips of the regenerated pools
    for pool in ("v22", "v22_subtle"):
        pr = art["prior"][pool]
        (n,) = pr["slips_per_world"]
        assert set(pr["defect_rank_among_slips"]) <= {f"{int(n) - 1} of {n}", f"{n} of {n}"}
        assert sum(pr["defect_rank_among_slips"].values()) == pr["defects"]
    # the guess finds what the frozen floor misses, and is charged for its false positives
    t = g2[S]["class_tally"]
    assert c5["frozen"][S]["tp"] == 0 and t["tp"] == t["defects"]
    assert t["fp"] - c5["frozen"][S]["fp"] == 2 * c5["n_worlds"] - t["tp"]
    assert g2[S]["value_of_guess_fp1500"]["point"] < g2[S]["value_of_guess"]["point"]
    # against the agent: not resolved; no price cell favours the agent
    v = g2["strong_floor_with_guess_vs_agent"][agent]
    assert v["all_classes"]["decision"] == "not_resolved"
    assert "supported_direction" not in v["grid_decisions"]
    assert sum(v["grid_decisions"].values()) == 6
    # the reading that is good for the agent stays: its findings are not the guess's
    assert c5["agents"][agent]["fp"] == 0 and c5["agents"][agent]["tp"] == t["defects"]
    # and the reading that is bad for the guess stays: it costs a floor that reads the stamp
    for key in ("v22|clean", "v22|noisy_scan"):
        c = art["cells"][key]
        assert c["guess"]["last2"][S]["value_of_guess"]["point"] < 0
        assert c["guess"]["last2"][N]["value_of_guess"]["point"] > 0
    assert any("post hoc" in x for x in art["limits"])


def test_paper_uses_generated_macros_and_no_longer_says_untested(art):
    tex = (REPO / "paper/malha.tex").read_text()
    flat = " ".join(tex.split())
    assert "\\input{tables/v22_positional_macros}" in tex
    assert "whether any arm does was not tested" not in flat
    assert "tab:v22positional" in tex and "D086" in tex
    macros = (REPO / "paper/tables/v22_positional_macros.tex").read_text()
    assert macros == P.macros_tex(art)
    defined = set(re.findall(r"\\newcommand\{\\(vpp\w+)\}", macros))
    used = set(re.findall(r"\\(vpp[A-Za-z]+)", tex))
    assert used and used <= defined, used - defined
    # the abstract and the limitations both carry the post hoc label next to the reading
    abstract = flat.split("\\begin{abstract}")[1].split("\\end{abstract}")[0]
    assert "\\vppTwoDelta{} \\vppTwoCI{} against the agent (post hoc" in abstract
    lim = flat.split("\\section{Limitations}")[1].split("\\section{Conclusion}")[0]
    assert "Tested post hoc (D086" in lim
    for doc in ("README.md", "docs/HANDOFF.md", "docs/RED-TEAM.md", "docs/DECISIONS.md"):
        assert "D086" in (REPO / doc).read_text(), doc
    assert "posthoc_positional_guess.py" in (REPO / "scripts/rebuild_v22.sh").read_text()


def test_summary_and_table_are_rendered_from_the_artifact(art):
    assert (ART.parent / "SUMMARY.md").read_text() == P.summary_md(art)
    assert (REPO / "paper/tables/v22_posthoc_positional.tex").read_text() == P.table_tex(art)


def test_committed_artifact_equals_a_fresh_build():
    fresh = P.analyse()
    assert json.dumps(fresh, indent=2, sort_keys=True) + "\n" == ART.read_text()
