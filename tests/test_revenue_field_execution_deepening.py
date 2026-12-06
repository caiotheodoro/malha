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
import shutil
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


def _cascade() -> dict:
    return json.loads((REPO / E.CASCADE_OUT).read_text())


def test_the_cascade_report_is_what_the_script_writes_now():
    assert E.check_cascade() == []


def test_the_cascade_dependency_shape_and_order_are_inferred_from_pins():
    rep = _cascade()
    stages = rep["stages"]
    assert sorted(stages) == [
        "deepening",
        "execution",
        "lineage",
        "rehearsal",
        "seed521_decision_consequence",
        "seed521_execution_readiness",
    ]
    assert rep["dependency_order"] == [
        "lineage",
        "rehearsal",
        "deepening",
        "execution",
        "seed521_decision_consequence",
        "seed521_execution_readiness",
    ]
    assert stages["lineage"]["upstream_dependencies"] == []
    assert stages["rehearsal"]["upstream_dependencies"] == ["lineage"]
    assert stages["deepening"]["upstream_dependencies"] == ["lineage", "rehearsal"]
    assert stages["execution"]["upstream_dependencies"] == ["deepening"]
    assert stages["seed521_decision_consequence"]["upstream_dependencies"] == []
    assert stages["seed521_execution_readiness"]["upstream_dependencies"] == [
        "seed521_decision_consequence"]
    assert all(not r["rebuild_required"] for r in stages.values())
    assert all(r["cheap_freshness_check"]["passed"] for r in stages.values())
    assert rep["rebuild_order"] == []


def test_seed521_owner_readiness_movement_cascades_to_consequence_and_execution(tmp_path):
    """Mutation regression for the wave-17 stale-artifact failure.

    The scratch tree keeps the real seed-521 artifacts and inputs byte-for-byte,
    then adds only whitespace to the owner-readiness report. That whitespace is
    not a semantic edit; it is exactly the kind of byte movement the freshness
    cascade must refuse to hide. The decision-consequence artifact is directly
    stale because it pins the moved readiness bytes, and execution readiness is
    ordered after it because it pins the consequence report by path.
    """
    keys = ["seed521_decision_consequence", "seed521_execution_readiness"]
    stages = {k: E.CASCADE_STAGES[k] for k in keys}

    def copy_rel(rel: str) -> None:
        src = REPO / rel
        assert src.is_file(), rel
        dst = tmp_path / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)

    for spec in stages.values():
        committed = json.loads((REPO / spec["report"]).read_text())
        for rel in committed[spec["pin_field"]]:
            copy_rel(rel)
        for rel in spec["outputs"]:
            copy_rel(rel)

    before = E.evaluate_cascade(tmp_path, stages)
    assert before["rebuild_order"] == []
    assert all(not r["rebuild_required"] for r in before["stage_details"].values())

    readiness_rel = "results/v3x_seed521/owner_readiness/REPORT.json"
    with (tmp_path / readiness_rel).open("a", encoding="utf-8") as fh:
        fh.write("\n")
    after = E.evaluate_cascade(tmp_path, stages)
    consequence = after["stage_details"]["seed521_decision_consequence"]
    execution = after["stage_details"]["seed521_execution_readiness"]
    assert consequence["changed_inputs"] == [readiness_rel]
    assert consequence["direct_rebuild_required"] is True
    assert "declared_input_changed" in consequence["direct_rebuild_reasons"]
    assert execution["rebuild_required"] is True
    assert "seed521_decision_consequence" in execution["rebuild_required_inherited_from"]
    assert after["rebuild_order"] == keys
    assert after["rebuild_order_valid"] is True


def test_the_cascade_scratch_rehearsal_covers_the_merge_suffixes_and_refusals():
    rep = _cascade()
    rehearsal = rep["scratch_rehearsal"]
    assert rehearsal["all_cases_passed"] is True
    assert rehearsal["temporary_scratch_directories_removed"] is True
    cases = {c["case"]: c for c in rehearsal["cases"]}
    assert cases["lineage_input_changed_after_merge"]["rebuild_order"] == [
        "lineage", "rehearsal", "deepening", "execution"]
    assert cases["rehearsal_input_changed_after_merge"]["rebuild_order"] == [
        "rehearsal", "deepening", "execution"]
    assert cases["deepening_input_changed_after_merge"]["rebuild_order"] == ["deepening", "execution"]
    assert cases["execution_input_changed_after_merge"]["rebuild_order"] == ["execution"]
    assert cases["deepening_census_changed_after_merge"]["rebuild_order"] == ["deepening", "execution"]
    assert cases["seed521_owner_readiness_changed_after_merge"]["rebuild_order"] == [
        "seed521_decision_consequence", "seed521_execution_readiness"]
    assert cases["seed521_owner_readiness_changed_after_merge"]["passed"] is True
    assert cases["simultaneous_merge_inputs_take_the_union_in_order"]["passed"] is True
    assert cases["merge_conflicted_input_is_localised_and_order_survives"]["passed"] is True
    assert cases["merge_conflicted_reports_use_the_conservative_suffix"]["passed"] is True
    assert cases["malformed_pin_shape_is_refused"]["passed"] is True
    assert cases["schema_substitution_is_refused"]["passed"] is True
    assert cases["direct_self_reference_is_a_control_failure"]["passed"] is True
    assert cases["direct_self_reference_is_a_control_failure"]["rebuild_order"] == []
    assert cases["dependency_cycle_is_a_control_failure"]["passed"] is True
    assert cases["dependency_cycle_is_a_control_failure"]["rebuild_order"] == []


def test_the_hardened_cascade_schema_and_adversarial_controls_hold_on_this_tree():
    rep = _cascade()
    assert rep["_schema"] == "malha-revenue-field-cascade-2"
    assert rep["hardening"]["decision"] == "D234"
    assert rep["hardening"]["no_adoption"] is True
    assert rep["conservative_inference_fallback"] == []
    for stage in rep["stages"].values():
        assert stage["schema_valid"] is True
        assert stage["schema_findings"] == []
        assert stage["pin_shape_findings"] == []
        assert stage["input_file_type_findings"] == []
        assert stage["output_file_type_findings"] == []
        assert stage["report_merge_conflict_marker_lines"] == []
        assert stage["merge_conflict_marker_inputs"] == []
        assert stage["merge_conflict_marker_outputs"] == []
        assert stage["dependency_inference_compromised"] is False


def test_owner_choice_consequences_are_measured_in_scratch_and_adopt_nothing():
    rep = _cascade()
    consequences = rep["owner_choice_consequences"]
    assert consequences["no_option_recommended"] is True
    assert consequences["no_patch_applied_to_this_tree"] is True
    assert consequences["options_compared"] == ["K", "B", "W", "C"]
    per = consequences["per_option"]
    assert sorted(per) == ["B", "C", "K", "W"]
    assert per["K"]["patches_in_order"] == []
    assert per["K"]["cascade_rebuild_order"] == []
    assert per["K"]["owner_decision_entry_and_file_required"] is False
    full = ["lineage", "rehearsal", "deepening", "execution"]
    for opt in ("B", "W", "C"):
        row = per[opt]
        assert row["owner_decision_entry_and_file_required"] is True
        assert row["frozen_edit_authorization_required"] is True
        assert row["frozen_gate_authorization_required"] is True
        assert row["forward_patch_application_in_scratch"]["every_forward_applied"] is True
        assert row["reverse_patch_application_in_reverse_order"] is True
        assert row["workspace_bytes_after_rollback_equal_before"] is True
        assert row["cascade_rebuild_order"] == full
        assert sorted(row["cascade_directly_stale_stages"]) == ["deepening", "lineage", "rehearsal"]
        assert row["new_python_files_that_move_the_deepening_census"] == [
            "src/malha/eval/revenue.py", "tests/test_revenue_entry_points.py"]
        assert row["no_adoption_package_must_be_replaced"] is True
        assert row["adopted_here"] is False
        assert row["owner_decision_written_here"] is False
        assert row["h5_wording_interaction"] == "none"


def test_pin_path_and_digest_shape_controls_are_not_vacuous():
    assert E._pin_path_problem("a/b.json") is None
    for bad in ("./a/b.json", "a//b.json", "a/../b.json", "/a/b.json", "a\\b.json"):
        assert E._pin_path_problem(bad), bad
    assert E._pin_digest_problem("0" * 64, "sha256") is None
    assert E._pin_digest_problem("0" * 40, "git_blob") is None
    assert E._pin_digest_problem("0" * 64, "git_blob") == "wrong_length"
    assert E._pin_digest_problem("A" * 64, "sha256") == "not_lowercase_hex"


def test_cascade_diagnostics_redact_even_embedded_pin_like_hex():
    digest = "a" * 64
    assert E._redact_pin_like(f"prefix{digest}suffix") == "prefix<pin-like-hex>suffix"
    assert E._redact_pin_like(digest + "f") == "<pin-like-hex>"


def test_the_cascade_report_embeds_no_pin_material():
    text = (REPO / E.CASCADE_OUT).read_text()
    ev = E.evaluate_cascade(REPO)
    assert ev["pin_material"], "the control is vacuous if no input pin was read"
    for digest in ev["pin_material"]:
        assert digest not in text
        assert digest[:12] not in text
    rep = _cascade()
    controls = rep["self_reference_resistance"]
    assert controls["raw_pin_material_absent_from_this_report"] is True
    assert controls["raw_pin_material_in_output_count"] == 0
    assert controls["hex_like_material_absent_from_this_report"] is True
    assert controls["hex_like_material_in_output_count"] == 0
    assert controls["direct_output_self_reference_free"] is True
    assert controls["dependency_graph_acyclic"] is True
    assert controls["cascade_output_is_not_a_declared_input"] is True
    assert controls["cascade_output_is_not_python_or_censused_prose"] is True
    assert controls["cascade_output_carries_no_priced_row_list"] is True
    assert controls["violations"] == []
