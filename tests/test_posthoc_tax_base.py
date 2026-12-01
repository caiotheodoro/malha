"""D088: the registered contrasts with the substantive principal taken as a tax.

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
ART = REPO / "results/v22/posthoc_tax_base/tax_base_sensitivity.json"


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


def _by(art):
    return {r["key"]: r for r in art["readings"]}


def test_exposure_at_one_is_the_frozen_function_and_only_the_p_term_moves():
    rb = Decimal("5000000.00")
    for cls, basis in LOSS.CLASS_PRICING.items():
        d = {"defect_class": cls, "params": {"vl_doc": "12345.67"}}
        assert P.exposure_at(d, rb, Decimal(1)) == LOSS.defect_exposure(d, rb, "neutral")
        half = P.exposure_at(d, rb, Decimal("0.5"))
        if basis in P.SCALED_BASES:
            assert half < P.exposure_at(d, rb, Decimal(1))
        else:
            assert half == P.exposure_at(d, rb, Decimal(1))
    # the frozen module is read, never patched
    src = inspect.getsource(P)
    assert not re.search(r"LOSS\.\w+\s*(\[[^\]]*\])*\s*=[^=]", src)
    assert set(LOSS.PROFILES) == {"conservative", "neutral", "aggressive"}


def test_multipliers_come_from_the_rates_and_every_reading_lowers_the_price(art):
    by = _by(art)
    assert by["registered"]["multiplier"] == 1 and by["registered"]["status"] == "registered"
    for name in P.TAUS:
        t = float(P.tau(name))
        assert art["taus"][name]["tau"] == pytest.approx(t)
        assert by[f"{name}.tax_and_fine"]["multiplier"] == pytest.approx(t)
        assert by[f"{name}.fine_only"]["multiplier"] == pytest.approx(
            t * float(LOSS.MULTA_AUTUACAO) / (1 + float(LOSS.MULTA_AUTUACAO)))
    for k, r in by.items():
        if k != "registered":
            assert 0 < r["multiplier"] < 1 and r["status"] == "post_hoc"
    # the contract row the entry quotes is in the frozen contract
    assert art["inputs"]["contract"]["row"] in (REPO / "CONTRACTS.md").read_text()
    assert set(art["classes_repriced"]) == {c for c, b in LOSS.CLASS_PRICING.items()
                                            if b in P.SCALED_BASES}


def test_registered_readings_are_unchanged(art):
    reg = json.loads((REPO / "results/v22/registered_analysis.json").read_text())
    R = _load("build_v22_registered")
    hy = _by(art)["registered"]["hypotheses"]
    for h in P.HYPS:
        p = reg["hypotheses"][h]["primary"]
        assert hy[h]["point"] == pytest.approx(p["point"]) and hy[h]["ci95"] == p["ci95"]
        assert hy[h]["decision"] == R.decide(h, p)
    assert art["status"] == "post_hoc" and "D088" in art["decision_entry"]


def test_inputs_are_the_committed_files(art):
    for v in art["inputs"].values():
        assert P.sha256_file(REPO / v["path"]) == v["sha256"], v["path"]


def test_stated_directions_hold_and_both_kinds_of_reading_are_reported(art):
    assert P.guards(art) == []
    by = _by(art)
    pc = by["pis_cofins.tax_and_fine"]["hypotheses"]
    # unfavourable to the agent arms: reported
    assert pc["H1"]["decision"] == "opposite_direction"
    assert pc["H5"]["decision"] == "not_resolved"
    # favourable to them: reported too
    assert by["irpj_csll.tax_and_fine"]["hypotheses"]["H5"]["decision"] == "supported_direction"
    assert not by["pis_cofins.tax_and_fine"]["inside_registered_profile_range"]
    assert by["irpj_csll.tax_and_fine"]["inside_registered_profile_range"]
    assert any("Post hoc" in x for x in art["limits"])
    assert any("P(autuacao)" in x for x in art["limits"])


def test_paper_uses_generated_macros_and_labels_the_repricing_post_hoc(art):
    tex = (REPO / "paper/malha.tex").read_text()
    flat = " ".join(tex.split())
    assert "\\input{tables/v22_tax_base_macros}" in tex
    macros = (REPO / "paper/tables/v22_tax_base_macros.tex").read_text()
    assert macros == P.macros_tex(art)
    defined = set(re.findall(r"\\newcommand\{\\(vtb\w+)\}", macros))
    used = set(re.findall(r"\\(vtb[A-Za-z]+)", tex))
    assert used and used <= defined, used - defined
    assert "tab:v22taxbase" in tex and "D088" in tex
    abstract = flat.split("\\begin{abstract}")[1].split("\\end{abstract}")[0]
    assert "\\vtbNReadings{} repricings tried (post hoc)" in abstract
    lim = flat.split("\\section{Limitations}")[1].split("\\section{Conclusion}")[0]
    assert "Repriced post hoc with the principal as a tax (D088" in lim
    for doc in ("README.md", "docs/HANDOFF.md", "docs/RED-TEAM.md", "docs/DECISIONS.md"):
        assert "D088" in (REPO / doc).read_text(), doc
    assert "posthoc_tax_base.py" in (REPO / "scripts/rebuild_v22.sh").read_text()


def test_summary_and_table_are_rendered_from_the_artifact(art):
    assert (ART.parent / "SUMMARY.md").read_text() == P.summary_md(art)
    assert (REPO / "paper/tables/v22_posthoc_tax_base.tex").read_text() == P.table_tex(art)


def test_committed_artifact_equals_a_fresh_build():
    fresh = P.analyse()
    assert json.dumps(fresh, indent=2, sort_keys=True) + "\n" == ART.read_text()
