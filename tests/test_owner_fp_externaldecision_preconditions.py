"""D362: machine-visible owner/FP external-decision preconditions.

The tests read committed generated evidence and use synthetic in-memory hashes only.
They make no owner decision, create no label or attestation, capture no external
evidence, contact no network, read no credential and upload or publish nothing.
"""
from __future__ import annotations

import copy
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import owner_fp_execution_barrier_harness as barrier
import owner_fp_externaldecision_preconditions as pre

REPORT = json.loads((ROOT / pre.REPORT_REL).read_text())
DOC = (ROOT / pre.DOC_REL).read_text()
README = (ROOT / pre.README_REL).read_text()
CHECK_SH = (ROOT / pre.CHECK_SH_REL).read_text()


def fp_packet(gate: str = "execution_start") -> dict:
    return next(
        row for row in REPORT["owner_precondition_packets"]
        if row["owner_item"] == "human_fp_adjudication"
        and row["option"] == "two_raters"
        and row["gate"] == gate
    )


def fill_manifest(template: dict) -> dict:
    filled = copy.deepcopy(template)
    filled["decision_file_sha256"] = barrier.synthetic_hex("test-decision")
    for key in list(filled["slot_hashes"]):
        filled["slot_hashes"][key] = barrier.synthetic_hex(f"test-slot-{key}")
    for key in list(filled["attestation_hashes"]):
        filled["attestation_hashes"][key] = barrier.synthetic_hex(f"test-att-{key}")
    return filled


def test_committed_precondition_artifacts_are_current_and_machine_valid():
    generated = pre.files()
    assert generated[pre.REPORT_REL] == (ROOT / pre.REPORT_REL).read_text()
    assert generated[pre.DOC_REL] == DOC
    assert generated[pre.README_REL] == README
    assert generated[pre.CHECK_SH_REL] == CHECK_SH
    assert pre.validate_report(REPORT) == []
    assert pre.pin_problems(REPORT) == []
    assert pre.check() == []
    assert REPORT["schema"] == pre.SCHEMA
    assert REPORT["decision"] == "D362"
    assert REPORT["lane"] == "owner-fp-adjudication-externaldecision-endgame"
    assert REPORT["generated_artifact"] is True
    assert REPORT["post_hoc"] is True
    assert REPORT["status"] == "open_preconditions_machine_visible_no_owner_or_human_action"
    assert os.access(ROOT / pre.CHECK_SH_REL, os.X_OK)
    assert sorted(REPORT["input_pins"]) == sorted(pre.INPUTS)
    assert all(pin["sha256"] for pin in REPORT["input_pins"].values())


def test_owner_packets_are_null_hash_templates_and_expose_decision_path_classes():
    packets = REPORT["owner_precondition_packets"]
    assert len(packets) == 60
    assert sum(1 for row in packets if row["decision_file_path_class"] == "no_dedicated_file_owner_action_surface") == 12
    assert sum(1 for row in packets if row["decision_file_path_class"] == "committed_owner_decision_file_path") == 48
    for packet in packets:
        assert packet["selected"] is False
        assert packet["recommended"] is False
        assert packet["decision_file_exists_now"] is False
        assert packet["executable_owner_action"] is False
        assert packet["contains_no_owner_decision"] is True
        assert packet["contains_no_attestation"] is True
        assert packet["contains_no_external_evidence"] is True
        assert packet["contains_no_human_label_or_adjudication"] is True
        template = packet["hash_only_manifest_template"]
        assert template["schema"] == pre.MANIFEST_SCHEMA
        assert template["decision_file_sha256"] is None
        assert all(value is None for value in template["slot_hashes"].values())
        assert all(value is None for value in template["attestation_hashes"].values())
    hf = next(row for row in packets if row["owner_item"] == "huggingface_upload")
    assert hf["decision_file_path"] is None
    assert hf["decision_hash_graph_node"] == "owner_action_record_hash:huggingface_upload"
    assert "no dedicated decision file" in hf["decision_hash_input_meaning"]
    fp = fp_packet()
    assert fp["decision_file_path"] == "results/v22/fp_audit/execution/OWNER_DECISION.json"
    assert fp["required_slot_ids"] == ["fp_owner_decision_file_hash"]
    assert fp["required_attestation_ids"] == [
        "owner_choice_authorship",
        "rollback_boundary_acknowledgment",
    ]


def test_hash_manifest_evaluator_refuses_empty_content_channels_and_malformed_hashes():
    objects, _pins = pre.load_inputs()
    contract = objects["execution_barrier"]
    template = fp_packet()["hash_only_manifest_template"]

    empty = pre.evaluate_hash_manifest(contract, template)
    assert empty["shape_complete"] is False
    assert empty["exit_code"] == 1
    assert empty["missing_preconditions"]["decision_file_hash"] is True
    assert empty["missing_preconditions"]["slot_ids"] == ["fp_owner_decision_file_hash"]
    assert empty["missing_preconditions"]["attestation_ids"] == [
        "owner_choice_authorship",
        "rollback_boundary_acknowledgment",
    ]
    assert empty["execution_authorized"] is False
    assert empty["writes"] == []

    content = fill_manifest(template)
    content["decision_content"] = "owner chose this"
    rejected = pre.evaluate_hash_manifest(contract, content)
    assert rejected["shape_complete"] is False
    assert "PM01" in {row["code"] for row in rejected["problems"]}

    malformed = fill_manifest(template)
    malformed["decision_file_sha256"] = malformed["decision_file_sha256"].upper()
    rejected = pre.evaluate_hash_manifest(contract, malformed)
    assert rejected["shape_complete"] is False
    assert "PM06" in {row["code"] for row in rejected["problems"]}

    extra_slot = fill_manifest(template)
    extra_slot["slot_hashes"]["not_a_slot"] = barrier.synthetic_hex("extra")
    rejected = pre.evaluate_hash_manifest(contract, extra_slot)
    assert rejected["shape_complete"] is False
    assert "PM10" in {row["code"] for row in rejected["problems"]}


def test_hash_manifest_evaluator_accepts_only_synthetic_shape_and_never_authorizes(tmp_path):
    objects, _pins = pre.load_inputs()
    contract = objects["execution_barrier"]
    filled = fill_manifest(fp_packet()["hash_only_manifest_template"])
    result = pre.evaluate_hash_manifest(contract, filled)
    assert result["shape_complete"] is True
    assert result["exit_code"] == 0
    assert result["shape_state"] == "hash_shape_complete_not_execution_evidence"
    assert result["execution_authorized"] is False
    assert result["evidence_reliance_authorized"] is False
    assert result["review_or_external_action_performed"] is False
    assert result["semantic_facts_proved"] == []
    assert result["writes"] == []

    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(filled))
    assert pre.main(["evaluate-manifest", "--manifest", str(path)]) == 0
    missing = tmp_path / "missing.json"
    missing.write_text(json.dumps(fp_packet()["hash_only_manifest_template"]))
    assert pre.main(["evaluate-manifest", "--manifest", str(missing)]) == 1


def test_blind_access_and_custody_instruments_keep_machine_and_human_facts_separate():
    blind = REPORT["blind_adjudication_instrument"]
    assert blind["current_state"] == "no_human_review_started"
    assert blind["pre_label_state"] is True
    assert len(blind["stage_precondition_index"]) == 11
    assert len(blind["transition_precondition_rows"]) == 11
    assert blind["conditional_adjudication_rule"]["only_branchless_skip"] == [
        "W07_worksheet_open_and_check",
        "W09_closure_and_seals",
    ]
    for stage in blind["stage_precondition_index"]:
        assert stage["semantic_facts_machine_proved"] is False
        assert stage["human_or_external_facts_not_machine_proved"]
    access = blind["access_instrument"]
    assert access["roles"] == ["adjudicator", "first", "second"]
    assert access["scan_is_before_not_instead_of_semantic_verification"] is True
    assert all(count > 0 for count in access["must_not_receive_counts"].values())
    custody = blind["custody_instrument"]
    assert custody["event_types"] == ["issue", "acknowledge", "return", "revoke", "retire"]
    assert "record_contains_no_labels" in custody["required_keys"]
    assert custody["machine_checkable_part"] == "event shape and hash-chain ordering only"


def test_external_dependency_matrix_preserves_wave17_hf_arxiv_and_fp_open_boundaries():
    rows = {row["id"]: row for row in REPORT["external_decision_dependency_matrix"]}
    assert sorted(rows) == [
        "arxiv_submission",
        "github_release_publish",
        "huggingface_dataset_publish",
        "human_fp_adjudication",
        "prereg_v3_tag_push",
        "wave17_candidate_push",
    ]
    wave17 = rows["wave17_candidate_push"]
    assert wave17["blocking_code"] == "wave17_branch_not_at_fixedpoint_candidate"
    assert wave17["admission_first_unheld_precondition"] == "wave17_branch_at_fixedpoint_candidate"
    assert wave17["closes_wave17"] is False
    assert wave17["pushes_wave17_branch"] is False
    assert wave17["blocking_command_not_run"].startswith("git push origin HEAD:")
    hf = rows["huggingface_dataset_publish"]
    assert hf["required_gate_ancestors_topological_order"] == [
        "owner_authorization",
        "release_order_closed",
        "package_freshness",
        "hf_upload_gate",
        "hf_credential_scope_gate",
    ]
    assert hf["owner_action_authorized"] is False
    assert hf["upload_performed_in_input"] is False
    assert hf["ancestor_source_lag_evidence_from_d358"]["release_hf_artifacts_still_name_ancestor_source"] is True
    assert hf["ancestor_source_lag_evidence_from_d358"]["release_hf_artifacts_are_exact_wave26_finalhead_publication_evidence"] is False
    arxiv = rows["arxiv_submission"]
    assert arxiv["state"] == "open_owner_inputs_and_submission_absent"
    assert arxiv["submission_occurred_in_input"] is False
    fp = rows["human_fp_adjudication"]
    assert fp["state"] == "open_review_not_started_owner_inputs_absent"
    assert fp["no_label_or_adjudication_exists_here"] is True


def test_cascade_single_omission_matrix_and_precondition_graph_hold():
    cascade = REPORT["cascade_single_omission_matrix"]
    assert cascade["row_count"] == 30
    assert cascade["single_omission_row_count"] == 24
    assert cascade["scientific_consequence_computed_count"] == 0
    assert cascade["write_count"] == 0
    for row in cascade["rows"]:
        assert row["scientific_consequence_computed"] is False
        assert row["execution_authorized"] is False
        if row["case_kind"] == "single_obligation_omitted":
            assert row["shape_complete"] is False
            assert "CC02" in row["problem_codes"]
    graph = REPORT["precondition_graph"]
    assert graph["acyclic"] is True
    assert graph["missing_endpoint_ids"] == []
    assert graph["cyclic_node_ids"] == []
    assert graph["node_count"] == len(graph["nodes"])
    assert graph["edge_count"] == len(graph["edges"])
    node_ids = {row["id"] for row in graph["nodes"]}
    assert "owner_action_record_hash:huggingface_upload" in node_ids
    assert "owner_action_record_hash:arxiv_submission" in node_ids
    assert "blind_stage:W08_adjudication_branch_only_if_needed" in node_ids
    assert "publication:hf_execute" in node_ids
    assert "wave17:fixedpoint_candidate_precondition" in node_ids


def test_export_packets_is_nonpromoting_and_refuses_overwrite(tmp_path):
    out = tmp_path / "packets"
    exported = pre.export_packets(out)
    assert exported["exit_code"] == 0
    assert exported["executed_owner_review_or_external_action"] is False
    assert sorted(p.name for p in out.iterdir()) == [
        "BLIND_INSTRUMENT_INDEX.json",
        "EXTERNAL_DEPENDENCY_MATRIX.json",
        "OPERATOR_PRECONDITION_CHECKS.sh",
        "OWNER_HASH_MANIFEST_PACKETS.json",
        "README.md",
    ]
    owner = json.loads((out / "OWNER_HASH_MANIFEST_PACKETS.json").read_text())
    assert len(owner["packets"]) == 60
    assert os.access(out / "OPERATOR_PRECONDITION_CHECKS.sh", os.X_OK)
    try:
        pre.export_packets(out)
    except SystemExit as exc:
        assert "refuses an existing path" in str(exc)
    else:
        raise AssertionError("export over an existing path was not refused")


def test_every_negative_control_is_rejected_and_generated_text_is_secret_clean(capsys):
    controls = {row["id"]: row for row in REPORT["negative_controls"]}
    assert sorted(controls) == sorted(pre.CONTROL_WHAT)
    base = copy.deepcopy(REPORT)
    base.pop("negative_controls", None)
    for kind, row in controls.items():
        assert row["synthetic_in_memory_only"] is True
        assert row["rejected"] is True
        assert pre.validate_core(pre.mutation_report(base, kind)), kind
    assert all(value is False for value in REPORT["non_actions"].values())
    assert pre.scan_secrets(REPORT) == []
    assert pre.scan_secrets(DOC) == []
    assert pre.scan_secrets(README) == []
    assert pre.scan_secrets(CHECK_SH) == []
    assert pre.main(["check"]) == 0
    out = capsys.readouterr().out
    assert "no decision" in out
    assert "external evidence" in out
    assert pre.main(["verify"]) == 0
    out = capsys.readouterr().out
    assert "nothing executed" in out
