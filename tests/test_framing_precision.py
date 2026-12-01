"""Two wordings held to their artifacts (the wave-5 correction entry to D097 and D088).

D097 said "under no repricing is the hybrid ahead" and the paper said the H1 mean
favours the hybrid "only above a principal that no rate named here reaches"; the
D097 table has the mean on the hybrid's side, unresolved, at the ceiling priced as
tax and fine. The wave-4 integration report called D088 "a partial replicate"; its
report has episode 1 for every eligible pair. Both were wrong against the agent or
against the replicate, and both are corrected without touching a figure."""
from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "results/v22/posthoc_tax_base/tax_base_sensitivity.json"
REPL = REPO / "results/v3_overlay/replicate/ANALYSIS.json"
ENTRY = "(wave-5 lane `d097-framing-precision`)"


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


P = _load("posthoc_tax_base")


@pytest.fixture(scope="module")
def art() -> dict:
    return json.loads(ART.read_text())


def _flat(path: str) -> str:
    return " ".join((REPO / path).read_text().split())


def _macros() -> dict[str, str]:
    text = (REPO / "paper/tables/v22_tax_base_macros.tex").read_text()
    return dict(re.findall(r"\\newcommand\{\\vtb(\w+)\}\{(.*)\}", text))


def _alt(art: dict) -> list[dict]:
    return [r for r in art["readings"] if r["key"] != "registered"]


def test_side_of_the_mean_and_side_of_the_interval_are_recomputed_from_the_json(art):
    """Independent of `mean_sides`: straight from the readings."""
    sides = P.mean_sides(art)
    for h in P.HYPS:
        cs = {r["key"]: r["hypotheses"][h] for r in _alt(art)}
        assert sides[h]["mean_b"] == [k for k, c in cs.items() if c["point"] > 0]
        assert sides[h]["mean_a"] == [k for k, c in cs.items() if c["point"] < 0]
        assert sides[h]["excl_b"] == [k for k, c in cs.items() if c["ci95"][0] > 0]
        assert sides[h]["excl_a"] == [k for k, c in cs.items() if c["ci95"][1] < 0]
        assert len(sides[h]["mean_b"]) + len(sides[h]["mean_a"]) \
            + len(sides[h]["mean_zero"]) == len(cs)
        # a resolved interval is on the side of its mean
        assert set(sides[h]["excl_b"]) <= set(sides[h]["mean_b"])
        assert set(sides[h]["excl_a"]) <= set(sides[h]["mean_a"])
    m = _macros()
    assert int(m["HoneMeanHybrid"]) == len(sides["H1"]["mean_b"])
    assert int(m["HoneMeanFloor"]) == len(sides["H1"]["mean_a"])
    assert int(m["HfiveMeanAgent"]) == len(sides["H5"]["mean_b"])
    assert int(m["HfiveMeanFloor"]) == len(sides["H5"]["mean_a"])
    assert int(m["HoneMeanHybrid"]) + int(m["HoneMeanFloor"]) == int(m["NReadings"])
    # one-sided hypotheses: the verdict counts are the interval counts
    assert int(m["HoneSupported"]) == len(sides["H1"]["excl_b"])
    assert int(m["HoneOpposite"]) == len(sides["H1"]["excl_a"])
    assert int(m["HfiveSupported"]) == len(sides["H5"]["excl_b"])
    assert int(m["HfiveOpposite"]) == len(sides["H5"]["excl_a"])


def test_the_hybrid_is_ahead_on_the_mean_at_the_ceiling_and_resolved_ahead_nowhere(art):
    """The fact the superseded sentences denied, and the unfavourable ones kept."""
    by = {r["key"]: r for r in art["readings"]}
    sides = P.mean_sides(art)
    ceil = by["all_four.tax_and_fine"]["hypotheses"]["H1"]
    assert ceil["point"] > 0 and ceil["decision"] == "not_resolved"
    assert ceil["ci95"][0] < 0 < ceil["ci95"][1]
    assert sides["H1"]["mean_b"] == ["all_four.tax_and_fine"]
    assert sides["H1"]["excl_b"] == []                      # never resolved for the hybrid
    assert set(sides["H1"]["excl_a"]) == {"pis_cofins.tax_and_fine", "pis_cofins.fine_only"}
    assert by["registered"]["hypotheses"]["H1"]["decision"] == "not_resolved"
    # neither single rate reaches the sign change; only their sum does
    m1 = art["sign_change"]["H1"]["sign_change_multiplier"]
    t = art["taus"]
    assert t["pis_cofins"]["tau"] < t["irpj_csll"]["tau"] < m1 < t["all_four"]["tau"]
    assert t["all_four"]["tau"] == pytest.approx(t["pis_cofins"]["tau"] + t["irpj_csll"]["tau"])
    # H5: on the floor's side, unresolved, in exactly one repricing
    assert sides["H5"]["mean_a"] == ["pis_cofins.fine_only"] and sides["H5"]["excl_a"] == []
    assert by["pis_cofins.fine_only"]["hypotheses"]["H5"]["decision"] == "not_resolved"
    assert P.guards(art) == []


def test_guards_stop_a_build_whose_means_are_not_where_the_prose_puts_them(art):
    moved = json.loads(json.dumps(art))
    for r in moved["readings"]:
        if r["key"] == "all_four.tax_and_fine":
            r["hypotheses"]["H1"]["point"] = -1.0
    assert any("hybrid's side" in b for b in P.guards(moved))
    moved = json.loads(json.dumps(art))
    for r in moved["readings"]:
        if r["key"] == "irpj_csll.tax_and_fine":
            r["hypotheses"]["H1"]["point"] = 1.0
    assert any("hybrid's side" in b for b in P.guards(moved))
    moved = json.loads(json.dumps(art))
    for r in moved["readings"]:
        if r["key"] == "pis_cofins.fine_only":
            r["hypotheses"]["H5"]["point"] = 1.0
    assert any("floor's side" in b for b in P.guards(moved))


def test_paper_states_the_ceiling_and_keeps_the_unfavourable_readings():
    tex = _flat("paper/malha.tex")
    assert "no rate named here reaches" not in tex
    para = tex.split("\\paragraph{The price of a miss is not a statutory rate")[1] \
              .split("\\begin{sidewaystable}")[0]
    # the corrected statement, with generated figures only
    assert ("on the hybrid's side in \\vtbHoneMeanHybrid{}, the ceiling priced as tax "
            "and fine (\\vtbHoneCeilDelta{} \\vtbHoneCeilCI{}, \\vtbHoneCeilVerdict{}") in para
    assert "on the floor's side in \\vtbHoneMeanFloor{} of the \\vtbNReadings{}" in para
    assert ("Under no repricing does the H1 interval exclude zero in the hybrid's "
            "favour.") in para
    assert "Neither rate named here reaches that; only their sum does" in para
    assert "the hybrid's lead on the mean is \\vtbHoneCeilVerdict{}" in para
    assert ("on the floor's side in \\vtbHfiveMeanFloor{} of the \\vtbNReadings{} "
            "repricings") in para
    # no digit typed into the new sentences: every figure in them is a macro
    for a, b in (("Across the \\vtbNReadings{} repricings the H1 interval", "H5 keeps"),
                 ("What the repricing withdraws", "favour.")):
        seg = para.split(a)[1].split(b)[0]
        assert not re.search(r"\d", re.sub(r"H[1-5]|art\.~12|\(D\d{3}\)", "", seg)), seg
    # the unfavourable readings D097 put in the abstract, limitations and conclusion stay
    abstract = tex.split("\\begin{abstract}")[1].split("\\end{abstract}")[0]
    assert "(ii) reads in the floor's favour (\\vtbHonePisDelta{} \\vtbHonePisCI{})" in abstract
    assert "(iv) is \\vtbHfivePisVerdict{}" in abstract
    lim = tex.split("\\section{Limitations}")[1].split("\\section{Conclusion}")[0]
    assert "the H1 mean changes sign below about \\vtbHoneSignPct{}\\%" in lim
    concl = tex.split("\\section{Conclusion}")[1]
    assert "Both means in an agent arm's favour also lean on a price that is not the statute's" \
        in concl
    assert "where the floor is cheaper with the interval excluding zero" in para
    m = _macros()
    assert m["HonePisVerdict"] == "opposite direction"
    assert m["HfivePisVerdict"] == "not resolved"
    assert m["HoneCeilVerdict"] == "not resolved"


def test_summary_names_the_repricings_on_each_side(art):
    md = (ART.parent / "SUMMARY.md").read_text()
    assert md == P.summary_md(art)
    sec = md.split("## Which side the mean is on, and where the interval excludes zero")[1] \
            .split("\n## ")[0]
    labels = {r["key"]: r["label"] for r in art["readings"]}
    assert f"H1: the mean favours b under: {labels['all_four.tax_and_fine']}." in sec
    assert "The interval excludes zero in favour of b under: none." in sec
    assert "registered row is not counted" in sec


def test_decisions_are_appended_not_edited():
    dec = (REPO / "docs/DECISIONS.md").read_text()
    flat = " ".join(dec.split())
    # D097 and D088 as written
    assert "and under no repricing is the hybrid ahead." in flat
    d088 = dec.split("\n## D088 ")[1].split("\n## ")[0]
    assert "partial" not in d088
    heads = [h for h in re.findall(r"^## (D\d+[^\n]*)", dec, flags=re.MULTILINE) if ENTRY in h]
    assert len(heads) == 1 and "POST HOC" in heads[0]
    entry = dec.split(heads[0])[1].split("\n## ")[0]
    assert "Reversal clause:" in entry and "No frozen file is edited" in entry
    assert "Why this does not soften D097" in entry
    assert not re.search(r"\d[\d,.]*%|R\$|\[[-+]", entry)   # no result figure typed
    # the correction comes after both entries it corrects
    assert dec.index(heads[0]) > dec.index("\n## D097 ") > dec.index("\n## D088 ")


def test_w4_report_describes_the_replicate_as_its_analysis_does():
    a = json.loads(REPL.read_text())
    s = a["seeds"]
    complete = (s["episode_1_pairs"] == s["eligible"] == s["all_four_rows"]
                and not s["interim"] and not s["episode_1_incomplete"] and not a["problems"])
    row = next(ln for ln in (REPO / "docs/W4_INTEGRATION_REPORT.md").read_text().splitlines()
               if ln.startswith("| D088 |"))
    cell = row.split("|")[-2]
    assert complete, "the replicate is incomplete: the report cell must say so"
    assert "episode 1 exists for every eligible pair" in cell
    assert "results/v3_overlay/replicate/REPORT.md" in cell
    assert not cell.strip().startswith("A partial replicate")
    assert "one cell, one model family and one noise level" in cell
    assert "not evidence about a registered hypothesis" in cell
    assert not re.search(r"\d", cell.replace("episode 1", "").replace("wave-4", "")
                         .replace("D097", "").replace("D088", "").replace("v3_overlay", ""))
    report = (REPL.parent / "REPORT.md").read_text()
    assert (f"- Eligible pairs: {s['eligible']}; pairs with episode 1 in both conditions: "
            f"{s['episode_1_pairs']}") in report and "**interim**" not in report
    assert len(a["cell"]["episodes"]) == 2 and a["cell"]["noise"] == "clean"
