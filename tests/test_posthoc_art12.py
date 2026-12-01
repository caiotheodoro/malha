"""D099: the registered contrasts with the art. 12 pieces read as the article states them.

The slow part (a fresh build compared with the committed artifact) is one test;
the others read the committed artifact."""
from __future__ import annotations

import importlib.util
import inspect
import json
import re
import sys
from decimal import Decimal
from pathlib import Path

import pytest

from malha.eval import loss as LOSS

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "results/v22/posthoc_art12/art12_reading.json"
D = Decimal


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


P = _load("posthoc_art12_reading")


@pytest.fixture(scope="module")
def art() -> dict:
    return json.loads(ART.read_text())


def _by(art):
    return {r["key"]: r for r in art["readings"]}


def _d(cls: str, v: str = "12345.67") -> dict:
    return {"defect_class": cls, "params": {"vl_doc": v}}


def test_at_factor_one_it_is_the_frozen_function_and_only_the_art12_piece_moves():
    rb = D("5000000.00")
    for cls, basis in LOSS.CLASS_PRICING.items():
        d = _d(cls)
        assert P.exposure_per_defect(d, rb, D(1)) == LOSS.defect_exposure(d, rb, "neutral")
        half = P.exposure_per_defect(d, rb, LOSS.PRE_PROCEDURE_FACTOR)
        if basis in P.ART12_BASES:
            assert half < P.exposure_per_defect(d, rb, D(1))
        else:
            assert half == P.exposure_per_defect(d, rb, D(1))
        # one defect: per world is per defect
        assert P.exposure_missed([d], rb, D(1), "per_world") == \
            P.exposure_missed([d], rb, D(1), "per_defect")
    # the frozen module is read, never patched
    src = inspect.getsource(P)
    assert not re.search(r"LOSS\.\w+\s*(\[[^\]]*\])*\s*=[^=]", src)


def test_once_per_world_charges_one_presentation_fine_and_caps_the_sum():
    rb = D("1000000.00")
    pres = [_d("layout_violation"), _d("sequence_gap"), _d("unbalanced_entry")]
    one = P.exposure_missed(pres[:1], rb, D(1), "per_defect")
    assert P.exposure_missed(pres, rb, D(1), "per_defect") == 3 * one
    assert P.exposure_missed(pres, rb, D(1), "per_world") == one
    assert P.exposure_missed(pres, rb, LOSS.PRE_PROCEDURE_FACTOR, "per_world") == \
        one * LOSS.PRE_PROCEDURE_FACTOR
    # three operations, each under the cap alone, over it together
    cap = rb * LOSS.INCORRECT_CAP_RATE
    v = (cap / LOSS.INCORRECT_RATE * D("0.4")).quantize(D("0.01"))
    ops = [_d("duplicate_posting", str(v))] * 3
    assert P.exposure_missed(ops, rb, D(1), "per_defect") > cap
    assert P.exposure_missed(ops, rb, D(1), "per_world") == cap
    # the P_aut piece is never aggregated
    sub = [_d("cutoff_violation")] * 2
    assert P.exposure_missed(sub, rb, D(1), "per_world") == \
        P.exposure_missed(sub, rb, D(1), "per_defect")


def test_contract_code_and_article_are_what_the_entry_says(art):
    contract = (REPO / "CONTRACTS.md").read_text()
    for s in (P.CONTRACT_DEFAULT, P.CONTRACT_INTIMACAO, P.CONTRACT_PRESENTATION):
        assert s in contract
    c = art["contract_versus_code_versus_statute"]
    # the frozen loss names the factor once: its definition
    src = (REPO / "src/malha/eval/loss.py").read_text()
    assert src.count("PRE_PROCEDURE_FACTOR") == 1
    assert c["the_constant_is_applied_by_the_frozen_loss"] is False
    assert c["frozen_constant_value"] == float(LOSS.PRE_PROCEDURE_FACTOR)
    # the article reduces TO 75%; the contract's figure is another
    assert "II - a 75% (setenta e cinco por cento)" in art["statute"]["paragrafo_unico"]
    assert "I - à metade" in art["statute"]["paragrafo_unico"]
    assert "no período a que se refere a escrituração" in art["statute"]["item_I"]
    assert c["statute_intimacao_factor"] == float(P.INTIMACAO_FACTOR)
    assert c["contract_intimacao_factor_matches_statute"] is False
    assert re.fullmatch(r"[0-9a-f]{64}", art["statute"]["page_sha256"])
    assert art["statute"]["source_url"].startswith("https://")
    assert {v["factor"] for v in art["factors"].values()} == {
        1.0, float(P.INTIMACAO_FACTOR), float(LOSS.PRE_PROCEDURE_FACTOR)}


def test_registered_readings_are_unchanged(art):
    reg = json.loads((REPO / "results/v22/registered_analysis.json").read_text())
    R = _load("build_v22_registered")
    hy = _by(art)["registered"]["hypotheses"]
    for h in P.HYPS:
        p = reg["hypotheses"][h]["primary"]
        assert hy[h]["point"] == pytest.approx(p["point"]) and hy[h]["ci95"] == p["ci95"]
        assert hy[h]["decision"] == R.decide(h, p)
    assert art["status"] == "post_hoc" and "D099" in art["decision_entry"]
    assert [r["status"] for r in art["readings"]].count("registered") == 1


def test_inputs_are_the_committed_files(art):
    for v in art["inputs"].values():
        assert P.sha256_file(REPO / v["path"]) == v["sha256"], v["path"]


def test_stated_directions_hold_and_the_null_is_reported_as_a_null(art):
    assert P.guards(art) == []
    by = _by(art)
    only = P.art12_only(art)
    assert len(only) == len(P.FACTORS) * len(P.AGGS) - 1
    # the attack changes no reading: reported as such
    for r in only:
        assert all(c["same_reading_as_registered"] for c in r["hypotheses"].values())
    # the joint rows agree with D097 at the same rates
    tb = {r["key"]: r for r in json.loads(
        (REPO / "results/v22/posthoc_tax_base/tax_base_sensitivity.json").read_text())["readings"]}
    for name in P.JOINT_TAUS:
        j = by[f"f050.per_world.{name}"]
        t = tb[f"{name}.tax_and_fine"]
        assert j["multiplier"] == pytest.approx(t["multiplier"])
        for h in P.HYPS:
            assert j["hypotheses"][h]["decision"] == t["hypotheses"][h]["decision"], (name, h)
    # once per world is a different price on the injected defects, not a no-op
    comp = art["exposure_composition"]
    assert any(c["worlds_where_once_per_world_lowers_the_injected_exposure"]
               for c in comp.values())
    for c in comp.values():
        # the registered sum rounds each defect to the cent, the per-world sum rounds once:
        # a pool with no aggregation effect can differ by cents, never by a real
        assert c["exposure_once_per_world_brl"] <= c["exposure_registered_brl"] + 1
        assert 0 < c["share_in_presentation_fines"] <= c["share_in_art12_pieces"] < 1
    assert any("Post hoc" in x for x in art["limits"])
    assert any("probability that the art. 12 fine is assessed" in x for x in art["limits"])
    assert any("tax professional" in x for x in art["limits"])


def test_paper_uses_generated_macros_and_withdraws_the_sentence(art):
    tex = (REPO / "paper/malha.tex").read_text()
    flat = " ".join(tex.split())
    assert "\\input{tables/v22_art12_macros}" in tex
    macros = (REPO / "paper/tables/v22_art12_macros.tex").read_text()
    assert macros == P.macros_tex(art)
    defined = set(re.findall(r"\\newcommand\{\\(vat\w+)\}", macros))
    used = set(re.findall(r"\\(vat[A-Za-z]+)", tex))
    assert used and used <= defined, used - defined
    assert "the art.~12 amounts are the statute" not in flat
    assert "the art.~12 pieces use the article's rates, unreduced and per defect (D099)" in flat
    lim = flat.split("\\section{Limitations}")[1].split("\\section{Conclusion}")[0]
    assert "neither the frozen contract's default nor the article's period" in lim
    assert "(post hoc, D099)" in flat
    for doc in ("README.md", "docs/HANDOFF.md", "docs/RED-TEAM.md", "docs/DECISIONS.md"):
        assert "D099" in (REPO / doc).read_text(), doc
    assert "posthoc_art12_reading.py" in (REPO / "scripts/rebuild_v22.sh").read_text()


def test_summary_is_rendered_from_the_artifact(art):
    assert (ART.parent / "SUMMARY.md").read_text() == P.summary_md(art)


def test_committed_artifact_equals_a_fresh_build():
    fresh = P.analyse()
    assert json.dumps(fresh, indent=2, sort_keys=True, ensure_ascii=False) + "\n" == \
        ART.read_text()
