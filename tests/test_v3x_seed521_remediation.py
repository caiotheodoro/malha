"""Lane seed521-rootcause-remediation-prototype (D177): the committed report,
its rule and its rendering agree, the swaps leave the frozen modules as they
were, and seed 521 built now reads as the report says. Seconds; no pool is
rebuilt here (`make seed521-remediation-build-check` does that)."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import v3x_seed521_remediation as rem

DOC = json.loads(rem.REPORT.read_text())


def test_check_is_clean():
    assert rem.check() == []


def test_verdicts_are_what_the_rule_returns():
    for name, c in DOC["candidates"].items():
        assert rem.decide(c["retroactive"], c["prospective"]) == c["verdict"], name
    assert rem.overall(DOC["candidates"]) == DOC["overall"]


def test_the_negative_result_is_kept():
    o = DOC["overall"]
    assert o["honest_retroactive_fixes"] == [] and o["negative_result_stands"]
    assert o["the_frozen_tree_reproduces_the_failure"]
    k0 = DOC["candidates"]["K0_frozen"]
    assert k0["seed_521"]["gate"][2] == [rem.J100]
    assert k0["seed_521"]["row_kind"] == ["S"]


def test_no_candidate_is_measured_without_the_anchor():
    for a in DOC["anchor_frozen_worlds_reproduce_the_committed_clean_rows"].values():
        assert a["committed_clean_rows"] == a["reproduced"] > 0 and not a["not_reproduced"]


def test_frozen_modules_are_restored_also_after_an_error():
    import malha.engine.invariants as inv
    import malha.forge.defects as fx
    import malha.forge.generator as gen
    import malha.oracle.oracle as orc
    before = (fx.POST_INJECTORS[rem.J100], fx.INJECTORS[rem.CUTOFF], gen.inject, inv.run)
    for g in rem.GENERATORS:
        try:
            with rem.generator(g, force_row="1"), rem.agg_in_engine():
                assert rem.RULE_AGG in orc.FINDING_TO_CLASS
                raise RuntimeError("inside")
        except RuntimeError:
            pass
    assert before == (fx.POST_INJECTORS[rem.J100], fx.INJECTORS[rem.CUTOFF], gen.inject,
                      inv.run)
    assert rem.RULE_AGG not in orc.FINDING_TO_CLASS


def test_the_arms_do_not_read_the_gate():
    """C1a moves no arm because no arm calls the oracle's `recompute`."""
    for rel in ("src/malha/env/env.py", "src/malha/eval/arms.py"):
        assert "recompute" not in (ROOT / rel).read_text(), rel


def test_relocate_keeps_the_amount_rule_and_touches_two_rows():
    frozen = rem.build(rem.FOCUS, None, "overt", "G0_frozen")
    moved = rem.build(rem.FOCUS, None, "overt", "G4_relocate_break_transform")
    diff = [a["cod_agl"] for a, b in zip(frozen["j100"], moved["j100"]) if a != b]
    assert len(diff) == 2 and moved["_relocated"][0]["from"] in diff
    assert moved["_relocated"][0]["to"] in diff


def test_nothing_is_adopted_under_src():
    changed = DOC["protocol"]["hashed_files_changed_since_the_protocol"]
    assert not [p for p in changed if not p.startswith("scripts/")]
    assert rem.RULE_AGG not in (ROOT / "src/malha/engine/invariants.py").read_text()
