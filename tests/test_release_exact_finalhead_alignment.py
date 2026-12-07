"""D304: exact-final-head alignment evidence for the release/HF artifacts.

The tests read and mutate committed evidence in memory. They do not rebuild a
release, contact a network, read a credential, upload anything or make an owner
decision.
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import release_exact_finalhead_alignment as aln
import release_ordering as ro

REPORT = json.loads((ROOT / aln.REPORT_REL).read_text())
DOC = (ROOT / aln.DOC_REL).read_text()
HEAD = "76a3876505b24e3b76c41c9696735d62ab21eb9f"
SOURCE = "cc53a855bb9bd58675a3c1ce9643f65ff1a71541"


def test_committed_alignment_is_current_generated_and_rendered():
    assert aln.validate_report(REPORT) == []
    assert aln.build(HEAD) == REPORT
    assert aln.render(REPORT) == DOC
    assert REPORT["schema"] == aln.SCHEMA
    assert REPORT["decision"] == "D304"
    assert REPORT["generated_artifact"] is True
    assert REPORT["post_hoc"] is True


def test_wave22_head_and_indexes_are_read_as_immutable_git_objects():
    assert REPORT["exact_final_head"]["commit"] == HEAD
    reading = REPORT["artifact_source_reading"]
    assert reading["source_commit"] == SOURCE
    assert reading["github_and_hf_indexes_name_same_source"] is True
    assert reading["github_and_hf_indexes_name_same_tree"] is True
    assert reading["indexes_are_read_from_the_exact_final_head_git_object"] is True
    assert reading["not_the_working_tree_index_after_later_commits"] is True


def test_measured_relation_is_source_aligned_but_not_byte_exact_final_head_evidence():
    rel = REPORT["relation"]
    assert rel["source_is_ancestor_of_exact_final_head"] is True
    assert rel["same_commit"] is False
    assert rel["same_tree"] is False
    assert rel["commit_count_from_source_to_exact_final_head"] == 4
    assert rel["d107_source_digest"]["equal"] is True
    assert rel["packaged_tree_digest"]["equal"] is False
    assert rel["changed_path_count"] == 21
    assert rel["changed_packaged_path_count"] == 9
    assert rel["changed_release_index_path_count"] == 12
    assert rel["unclassified_source_movements"] == []
    assert rel["all_changes_are_release_layers_or_downstream_evidence"] is True
    assert rel["alignment_state"] == "d107_source_aligned_but_not_exact_final_head_bytes"
    assert rel["changed_path_count_by_release_order_class"] == {
        "cross_gzip": 2,
        "downstream_evidence": 2,
        "index": 12,
        "offline_proof": 3,
        "preflight": 2,
    }


def test_every_changed_packaged_path_is_layer_or_downstream_evidence_and_in_a_bundle():
    rows = REPORT["changed_paths"]
    packaged = [row for row in rows if row["packaged_by_build_release"]]
    assert len(packaged) == 9
    assert {row["release_order_class"] for row in packaged} == {
        "cross_gzip",
        "downstream_evidence",
        "offline_proof",
        "preflight",
    }
    assert not any(row["release_order_class"] == "source" for row in rows)
    assert all(row["bundle_if_packaged"] for row in packaged)
    assert "paper/arxiv/PREFLIGHT.json" in {row["path"] for row in packaged}
    assert "results/release/publication_evidence_package.json" in {
        row["path"] for row in packaged
    }
    index_rows = [row for row in rows if not row["packaged_by_build_release"]]
    assert len(index_rows) == 12
    assert all(row["path"].startswith("release/") for row in index_rows)
    assert all(row["bundle_if_packaged"] is None for row in index_rows)


def test_claim_boundary_keeps_alignment_publication_validation_and_owner_action_separate():
    claims = REPORT["claim_boundary"]
    assert claims["release_input_is_d107_source_aligned_with_the_exact_final_head"][
        "status"
    ] == "supported"
    assert claims["release_artifacts_are_exact_final_head_publication_evidence"][
        "status"
    ] == "contradicted"
    assert claims["packaged_input_tree_is_byte_identical_at_source_and_final_head"][
        "status"
    ] == "contradicted"
    assert claims["a_hypothetical_exact_final_head_rebuild_would_have_the_same_bytes"][
        "status"
    ] == "contradicted"
    assert claims["alignment_evidence_closes_the_release_order"]["status"] == "contradicted"
    assert claims["alignment_evidence_validates_the_exact_final_head"]["status"] == (
        "not_measured_here"
    )
    assert claims["owner_action_or_upload_is_authorized"]["status"] == "contradicted"
    meaning = REPORT["evidence_meaning"]
    assert meaning["exact_final_head_publication_evidence"] is False
    assert meaning["hypothetical_exact_head_rebuild_byte_equality"] is False
    assert "release-order closure" in meaning["does_not_support"]
    assert "validation of the final head" in meaning["does_not_support"]


def test_owner_upload_network_and_procedure_boundaries_are_explicit():
    assert all(value is False for value in REPORT["owner_and_upload_boundary"].values())
    assert all(value is False for value in REPORT["network_and_credential_boundary"].values())
    procedure = REPORT["operator_alignment_procedure"]
    assert procedure["procedure_is_design_not_execution_or_authorization"] is True
    assert procedure["not_executed_here"] is True
    joined = " ".join(procedure["steps"])
    assert "make release-order" in joined
    assert "owning builders" in joined
    assert "owner authorization" in joined
    assert aln.scan_secrets(REPORT) == []
    assert aln.scan_secrets(DOC) == []


def test_generated_alignment_outputs_are_downstream_evidence_not_source_inputs():
    assert ro.layer_of(aln.REPORT_REL) == ro.DOWNSTREAM_EVIDENCE
    assert ro.layer_of(aln.DOC_REL) == ro.DOWNSTREAM_EVIDENCE


def test_validate_refuses_publication_owner_or_closure_overclaims():
    bad = copy.deepcopy(REPORT)
    bad["evidence_meaning"]["exact_final_head_publication_evidence"] = True
    assert any("exact-final-head publication evidence" in e for e in aln.validate_report(bad))

    bad = copy.deepcopy(REPORT)
    bad["owner_and_upload_boundary"]["owner_action_authorized"] = True
    assert any("owner_action_authorized" in e for e in aln.validate_report(bad))

    bad = copy.deepcopy(REPORT)
    bad["claim_boundary"]["alignment_evidence_closes_the_release_order"]["status"] = "supported"
    assert any("alignment_evidence_closes_the_release_order" in e for e in aln.validate_report(bad))

    bad = copy.deepcopy(REPORT)
    bad["claim_boundary"]["release_artifacts_are_exact_final_head_publication_evidence"][
        "status"
    ] = "supported"
    assert any("publication_evidence" in e for e in aln.validate_report(bad))


def test_validate_can_represent_negative_alignment_and_refuses_inconsistent_rows():
    negative = copy.deepcopy(REPORT)
    old_class = negative["changed_paths"][0]["release_order_class"]
    negative["changed_paths"][0]["release_order_class"] = "source"
    negative["relation"]["unclassified_source_movements"] = [negative["changed_paths"][0]["path"]]
    counts = dict(negative["relation"]["changed_path_count_by_release_order_class"])
    counts[old_class] -= 1
    counts["source"] = 1
    negative["relation"]["changed_path_count_by_release_order_class"] = counts
    negative["relation"]["all_changes_are_release_layers_or_downstream_evidence"] = False
    negative["relation"]["alignment_state"] = "not_aligned_as_measured_here"
    negative["claim_boundary"]["release_input_is_d107_source_aligned_with_the_exact_final_head"][
        "status"
    ] = "contradicted"
    negative["claim_boundary"]["ancestor_source_label_is_a_defect_by_itself"]["status"] = (
        "not_measured_here"
    )
    assert aln.validate_report(negative) == []

    bad = copy.deepcopy(REPORT)
    bad["changed_paths"][0]["release_order_class"] = "source"
    assert any("layer/downstream-change summary" in e for e in aln.validate_report(bad))


def test_validate_refuses_packaged_equality_and_count_substitution():
    bad = copy.deepcopy(REPORT)
    bad["relation"]["packaged_tree_digest"]["equal"] = True
    assert any("does not follow" in e for e in aln.validate_report(bad))

    bad = copy.deepcopy(REPORT)
    same = "0" * 64
    bad["relation"]["packaged_tree_digest"]["at_artifact_source"] = same
    bad["relation"]["packaged_tree_digest"]["at_exact_final_head"] = same
    bad["relation"]["packaged_tree_digest"]["equal"] = True
    assert any("despite changed packaged paths" in e for e in aln.validate_report(bad))

    bad = copy.deepcopy(REPORT)
    bad["relation"]["changed_packaged_path_count"] += 1
    assert any("packaged path count" in e for e in aln.validate_report(bad))


def test_validate_is_static_and_does_not_read_git_or_files(monkeypatch):
    def boom(*args, **kwargs):
        raise AssertionError("static validation read git or a file")

    monkeypatch.setattr(aln, "git", boom)
    monkeypatch.setattr(aln, "git_bytes", boom)
    monkeypatch.setattr(aln, "input_hashes", boom)
    assert aln.validate_report(REPORT) == []


def test_check_command_is_read_only_and_current(capsys):
    assert aln.main(["check"]) == 0
    out = capsys.readouterr().out
    assert "no upload" in out
    assert "owner action" in out
