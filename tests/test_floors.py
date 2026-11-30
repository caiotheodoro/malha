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
