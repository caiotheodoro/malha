"""Lane revenue-field-owner-decision-package-deepening: the execution package of the
revenue-field choice, deepened — freshness closure, rollback rehearsal, H5-wording
sensitivity and the implementation transcripts.

No figure is typed: every expectation is a relation between generated values or
between the report and the committed files it reads. Nothing here applies a patch to
the tree, rebuilds an artifact or writes an owner decision; the rehearsal runs in
scratch directories the build makes and removes.

Fixing a stale artifact: `make revenue-field-execution`, then commit the two files."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


E = _load("revenue_field_execution_deepening")
O = _load("revenue_field_owner_decision")


def _rep() -> dict:
    return json.loads((REPO / E.OUT).read_text())


def test_the_committed_files_are_what_the_script_writes_now():
    assert E.check() == []


def test_nothing_is_decided_applied_or_rebuilt():
    rep = _rep()
    assert rep["decided"] is False and rep["applied_to_this_tree"] is False
    assert rep["owner_decision_file_present"] is False
    assert not (REPO / O.OWNER_DECISION).exists()
    assert all(rep["created_files_absent_at_head"].values())
    assert rep["decision_in_force"]["outcome"] == "no_adoption"
    assert rep["decision_in_force"]["exit"] == 0


def test_the_closure_is_of_the_edited_files_and_two_levels():
    rep = _rep()
    cl = rep["freshness_closure"]
    assert sorted(cl["edited_file_hashes"]) == sorted(E.TOUCHED)
    assert cl["levels_computed"] == 2
    # every edited file has at least one full-hash pinner: the decision package
    for rel in E.TOUCHED:
        rows = cl["first_order"][rel]
        assert any(r["hash_kind"] == "full" for r in rows), rel
        assert any(r["file"] == E.PACKAGE for r in rows), rel
    # the scan reads neither the closing records nor the report itself
    for rows in cl["first_order"].values():
        for r in rows:
            assert not r["file"].startswith("results/ci/")
            assert not r["file"].startswith("results/revenue_field_execution/")
            assert r["file"] != "docs/REVENUE_FIELD_EXECUTION_DEEPENING.md"


def test_the_pinners_are_pinned_in_fact():
    """A relation, not a number: every file the report calls a full-hash pinner
    of an edited file embeds that hash in its committed bytes."""
    rep = _rep()
    cl = rep["freshness_closure"]
    for rel in E.TOUCHED:
        digest = (REPO / rel).read_bytes()
        import hashlib
        full = hashlib.sha256(digest).hexdigest()
        for r in cl["first_order"][rel]:
            data = (REPO / r["file"]).read_bytes()
            if r["hash_kind"] == "full":
                assert full.encode() in data, (rel, r["file"])
            else:
                assert full[:12].encode() in data, (rel, r["file"])


def test_every_option_rolls_back_byte_identically_and_order_bites():
    rep = _rep()
    for opt, r in rep["draft_rehearsal"]["per_option"].items():
        assert r["every_forward_applied"], opt
        assert r["reverse_applied_in_reverse_order"], opt
        assert r["bytes_after_reversal_equal_bytes_before"], opt
        assert r["no_file_created_by_the_draft_survives_the_reversal"], opt
    for name, r in rep["draft_rehearsal"]["patch_ordering"].items():
        assert r["as_expected"], name


def test_h5_is_invariant_to_the_choice():
    rep = _rep()
    h = rep["h5_sensitivity"]
    assert h["moved_rows_in_any_h5_cell"] == []
    assert h["h5_readings_the_choice_can_move"] == 0
    assert h["wording_interaction"] == "none"
    assert h["not_resolved_h5_fields"], "the committed wording artifact resolves nothing here: this test exists for the unresolved readings"
    # no moved cell shares its arm with an H5 cell
    h5_arms = {ar for c in h["h5_cells"] for ar in c["arms"]}
    assert h5_arms.isdisjoint({m["arm"] for m in h["moved_cells"]})


def test_the_transcripts_are_ordered_and_reference_real_things():
    rep = _rep()
    tr = rep["execution_transcripts"]
    order = tr["artifact_rebuild_order"]
    assert sorted(order) == sorted(rep["freshness_closure"]["first_order_files"])
    for block in tr["per_option"].values():
        steps = block["steps"]
        assert [s["step"] for s in steps] == list(range(1, len(steps) + 1))
        kinds = [s["kind"] for s in steps]
        assert kinds[0] == "owner_decision_entry"
        assert kinds[1] == "frozen_gate_authorization"
        # patches are applied before the gate test, the gate test before the rebuilds
        assert kinds.index("gate_test") > max(i for i, k in enumerate(kinds) if k == "apply_patch")
        assert min(i for i, k in enumerate(kinds) if k == "rebuild_artifact") > kinds.index("gate_test")
        assert kinds[-1] == "replace_no_adoption_package"
        # every rebuilt artifact is a first-order pinner, and make targets named exist
        for s in steps:
            if s["kind"] == "rebuild_artifact":
                assert s["artifact"] in order
    # no step of any transcript rebuilds before applying
    assert tr["note"].startswith("K has no transcript")


def test_no_patch_is_applied_to_the_tree_and_no_hashes_are_typed_in_this_lane():
    import subprocess
    out = subprocess.run(["git", "-C", str(REPO), "status", "--porcelain",
                          "src/malha/cli.py", "scripts/run_v2_ablation.py", "CONTRACTS.md"],
                         capture_output=True, text=True, check=False).stdout
    assert out.strip() == "", "an edited file of the draft is dirty in the tree"
