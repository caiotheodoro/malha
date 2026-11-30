import json
from decimal import Decimal

from malha.eval.arms import evaluate_world
from malha.forge.generator import build_world, emit


def _world(tmp_path, seed=23):
    w = build_world(seed, defect_classes=["unbalanced_entry", "unrecorded_nfe"])
    d = tmp_path / "w"
    emit(w, d)
    defects = json.loads((d / "defects.json").read_text())
    receita = Decimal(str(w["stats"]["receita_bruta"]))
    return d, defects, receita


def test_malha_rules_beats_flag_everything_on_loss(tmp_path):
    d, defects, receita = _world(tmp_path)
    rules = evaluate_world(d, defects, receita, "malha_rules")
    everything = evaluate_world(d, defects, receita, "flag_everything")
    nothing = evaluate_world(d, defects, receita, "file_as_is")
    assert Decimal(rules["expected_loss_brl"]) < Decimal(everything["expected_loss_brl"])
    # rules catches every injected defect the oracle can see
    assert rules["recall"] >= everything["recall"] or rules["recall"] == 1.0
    # flag_everything's FP bill is huge; file_as_is pays full exposure
    assert Decimal(nothing["expected_loss_brl"]) > Decimal(rules["expected_loss_brl"])
    assert everything["fp"] > rules["fp"]


def test_book4_floor_is_polarity_independent(tmp_path):
    # Direction is inferred from ledger postings, not IND_OPER, so the floor
    # works on both the legacy measured pool and the corrected renderer.
    w = build_world(601, defect_classes=["cutoff_violation", "pis_cofins_ineligible_credit"])
    d = tmp_path / "w"
    emit(w, d)
    defects = json.loads((d / "defects.json").read_text())
    receita = Decimal(str(w["stats"]["receita_bruta"]))
    res = evaluate_world(d, defects, receita, "ocr_rules_book4")
    assert res["tp"] == 2
    assert res["fp"] == 0
    assert res["fn"] == 0
