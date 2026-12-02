"""Lane `seed521-adoption-rootcause`: the revenue input of the adoption build,
traced end to end. No figure is typed here: each expectation is a relation
between generated values, or between the artifact and another committed file.
No world is built; `make seed521-lineage-check` rebuilds the artifact."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
from decimal import Decimal as D
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str):
    mod = sys.modules.get(name)
    if mod is None:
        spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def ln():
    return _load("v3x_adoption_lineage")


@pytest.fixture(scope="module")
def doc(ln):
    return json.loads(ln.OUT.read_text())


def test_read_only_check_passes(ln):
    assert ln.check() == []


def test_every_closure_check_holds_and_none_is_vacuous(doc):
    assert doc["closure"]["all_hold"] and all(doc["closure"]["checks"].values())
    p = doc["P_reached_worlds_through_the_adoption_child"]
    assert p["world_arm_engine_cells"] > 0
    assert any(D(c["committed_minus_draft_brl"]) != 0
               for by_gen in p["worlds"].values() for ws in by_gen.values()
               for w in ws.values() for by_eng in w["arms"].values() for c in by_eng.values())
    assert doc["X_leaves_of_ADOPTION_against_the_registered_input"]["leaves_that_differ"] > 0


def test_nothing_is_adopted_and_the_hashed_script_is_untouched(ln, doc):
    proto = json.loads((ROOT / ln.PROTOCOL).read_text())
    assert doc["adopted_here"] == []
    assert hashlib.sha256((ROOT / ln.SCRIPT).read_bytes()).hexdigest() == proto["sha256"][ln.SCRIPT]
    assert doc["C_correction_draft"]["applied_in_this_tree"] is False
    assert doc["artifact_of_record"]["rebuilt_here"] is False
    adopt = json.loads((ROOT / ln.ADOPTION).read_text())
    assert doc["artifact_of_record"]["decision_by_rule"] == adopt["decision_by_rule"]
    assert adopt["retroactive_readings"]["X1_anchor"] is False      # the record keeps it


def test_the_lineage_hops_are_lines_of_this_tree(ln, doc):
    for h in doc["L_lineage"]["hops"]:
        (line,) = h["lines"]
        assert h["text"] in (ROOT / h["file"]).read_text().splitlines()[line - 1]
    assert ln.lineage() == doc["L_lineage"]
    # the adoption child has one scorer call and it takes the name the hop assigns
    (call,) = doc["L_lineage"]["calls_that_take_the_revenue_to_the_loss"][ln.SCRIPT]
    assert call["arguments"][2] == "receita"


def test_the_draft_patch_is_one_line_and_applies_to_a_copy_only(ln, tmp_path):
    patch = ln.patch_text()
    assert ln.PATCH.read_text() == patch
    plus = [x for x in patch.splitlines() if x.startswith("+") and not x.startswith("+++")]
    minus = [x for x in patch.splitlines() if x.startswith("-") and not x.startswith("---")]
    assert plus == ["+" + ln.DRAFT_LINE.rstrip("\n")] and minus == ["-" + ln.LANE_LINE.rstrip("\n")]
    (tmp_path / "scripts").mkdir()
    (tmp_path / ln.SCRIPT).write_bytes((ROOT / ln.SCRIPT).read_bytes())
    subprocess.run(["git", "apply", "-p1", str(ln.PATCH)], cwd=tmp_path, check=True)
    assert (tmp_path / ln.SCRIPT).read_text() == ln.patched_script_text()
    # the draft line is the registered runner's expression on the child's names
    runner = (ROOT / "scripts/run_v2_ablation.py").read_text()
    assert ln.DRAFT_LINE.strip().replace("man[", "manifest[") in runner


def test_the_draft_child_is_the_measured_child_without_its_second_view(ln):
    pa = _load("v3x_adoption_postanchor")
    draft, _ = ln.child_source(ln.patched_script_text())
    committed, _ = ln.child_source((ROOT / ln.SCRIPT).read_text())
    assert committed == pa.LANE_CHILD and draft != committed
    post = json.loads((ROOT / ln.POSTANCHOR).read_text())
    assert hashlib.sha256(pa.registered_child().encode()).hexdigest() == \
        post["revenue_input"]["child_source_sha256"]["registered"]
    kept = [x for x in pa.registered_child().splitlines() if "lane" not in x]
    assert kept == draft.splitlines()


def test_a_field_dependent_loss_needs_a_field_dependent_exposure(doc):
    """Per generator: the worlds ADOPTION_POSTANCHOR records as having an
    input-dependent arm loss are the worlds holding a defect whose exposure
    differs, and every such defect is priced on revenue and sits in a world
    whose fields differ."""
    for p in doc["G_fields_by_generator"].values():
        for g in ("frozen_generator_worlds", "draft_generator_worlds"):
            q = p[g]
            hit = q["seeds_with_a_defect_whose_exposure_depends_on_the_field"]
            assert hit == q["worlds_recorded_in_ADOPTION_POSTANCHOR_as_having_an_input_dependent_arm_loss"]
            assert set(hit) <= set(q["seeds_where_the_fields_differ"])
            for h in q["exposure"]["defects_whose_exposure_differs_between_the_fields"]:
                assert h["basis"] == "presentation"
            for r in q["fields"]["differing_worlds"]:
                assert r["company_minus_world_brl"] == r["sum_of_those_moves_brl"]
        assert p["worlds_whose_world_json_field_is_the_same_under_both_generators"] == p["worlds"]


def test_each_differing_leaf_is_a_reached_cell_or_follows_from_one(doc):
    x = doc["X_leaves_of_ADOPTION_against_the_registered_input"]
    assert x["leaves_not_explained"] == [] and x["leaves_explained"] == x["leaves_that_differ"]
    seeds = doc["P_reached_worlds_through_the_adoption_child"]["seeds"]
    for r in x["leaves"]:
        assert r["kind"] != "other"
        if r["kind"] == "summed loss of an arm":
            assert seeds[r["path"].split(".")[1]]       # only a design with a reached world


def test_the_rejection_reads_the_same_under_both_inputs(doc):
    inv = doc["R_committed_artifacts"]["the_rejection_does_not_depend_on_the_field"]
    assert inv["X2_and_X3_equal_under_both_inputs"] and inv["census_equal_under_both_inputs"]
    assert inv["design_readings_equal_under_both_inputs"]
    assert all(v["in_ADOPTION"] == v["with_the_registered_input"] for v in inv["verdicts"].values())
    assert inv["verdicts"]["retroactive_use"]["in_ADOPTION"] == "reject"
    assert inv["verdicts"]["src_adoption_now"]["in_ADOPTION"] != "adopt"


def test_committed_rows_that_move_are_scripted_rows_of_a_reached_world(doc):
    for r in doc["R_committed_artifacts"]["committed_rows"].values():
        assert r["every_moved_row_is_in_a_world_with_such_a_defect"]
        assert r["every_moved_row_stores_the_loss_on_the_world_json_field"]
        assert r["moved_rows_equal_those_of_the_committed_D124_report"]
        kinds = r["of_the_rows_of_differing_worlds_by_arm_kind"]
        assert sum(k["rows_that_move"] for k in kinds.values()) == r["rows_that_move"]
        assert all(k["rows_that_move"] == 0 for name, k in kinds.items() if name != "scripted")


def test_check_can_fail(ln, monkeypatch):
    """Controls: a note that is not the rendering, a patch that is not the
    generated one, and an applied draft are each named."""
    monkeypatch.setattr(ln, "render", lambda doc: "x")
    assert any("rendering" in b for b in ln.check())
    monkeypatch.undo()
    monkeypatch.setattr(ln, "patch_text", lambda: "x")
    assert any("patch" in b for b in ln.check())
    monkeypatch.undo()
    monkeypatch.setattr(ln, "_sha", lambda rel: "0" * 64)
    bad = ln.check()
    assert any("hashed file changed" in b for b in bad) and any("was applied" in b for b in bad)
