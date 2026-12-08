"""D308: exact-final-head alignment evidence for the release/HF artifacts.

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
W23_HEAD = "811a912bd6594648034bf5be738e4c2973ff6bb4"
W23_SOURCE = "ff47424db0b703f8fad47f864426ba9cdaf36010"
CASCADE = REPORT["wave24_exact_finalhead_cascade"]


def test_committed_alignment_is_current_generated_and_rendered():
    assert aln.validate_report(REPORT) == []
    assert aln.build(HEAD) == REPORT
    assert aln.render(REPORT) == DOC
    assert REPORT["schema"] == aln.SCHEMA
    assert REPORT["decision"] == "D308"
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


def test_wave24_cascade_measures_the_wave23_ff474_alignment_without_publication_evidence():
    assert CASCADE["decision"] == "D322"
    assert CASCADE["lane"] == "release-hf-source-ff474-exactfinalhead-alignment"
    assert CASCADE["exact_final_head"]["commit"] == W23_HEAD
    assert CASCADE["artifact_source_reading"]["source_commit"] == W23_SOURCE
    assert CASCADE["artifact_source_reading"]["github_and_hf_indexes_name_same_source"] is True
    assert CASCADE["artifact_source_reading"]["indexes_are_read_from_the_exact_final_head_git_object"] is True

    rel = CASCADE["relation"]
    assert rel["source_is_ancestor_of_exact_final_head"] is True
    assert rel["same_commit"] is False
    assert rel["same_tree"] is False
    assert rel["commit_count_from_source_to_exact_final_head"] == 5
    assert rel["d107_source_digest"]["equal"] is True
    assert rel["packaged_tree_digest"]["equal"] is False
    assert rel["changed_path_count"] == 26
    assert rel["changed_packaged_path_count"] == 14
    assert rel["changed_release_index_path_count"] == 12
    assert rel["unclassified_source_movements"] == []
    assert rel["changed_path_count_by_release_order_class"] == {
        "cross_gzip": 2,
        "downstream_evidence": 6,
        "index": 12,
        "offline_proof": 4,
        "preflight": 2,
    }
    assert rel["alignment_state"] == "d107_source_aligned_but_not_exact_final_head_bytes"
    assert CASCADE["evidence_meaning"]["exact_final_head_publication_evidence"] is False
    assert CASCADE["evidence_meaning"]["hypothetical_exact_head_rebuild_byte_equality"] is False


def test_wave24_per_commit_cascade_is_explicit_and_exposes_the_index_revisit():
    chain = CASCADE["commit_cascade"]
    assert chain["commits_are_read_from_immutable_git_objects"] is True
    assert chain["forms_single_parent_chain_from_source_to_exact_final_head"] is True
    assert chain["index_layer_commit_positions"] == [1, 4]
    assert chain["proof_layer_commit_positions"] == [3]
    assert chain["index_layer_revisitation_after_first_proof_commit"] is True

    rows = chain["rows"]
    assert [row["commit"] for row in rows] == [
        "398e737e522a2004d06cf06625ef26e6105553ad",
        "16d9ff64b4a98ad42d10660b6637c3e42fb3c0b9",
        "b41c03a288c3acd080fccf3f10bb3298bc74ce40",
        "cae42a77d138c84e66828bd3c7438b3005c27287",
        W23_HEAD,
    ]
    assert [row["changed_path_count_by_release_order_class"] for row in rows] == [
        {"index": 12},
        {"preflight": 2},
        {"cross_gzip": 2, "offline_proof": 4},
        {"index": 3},
        {"downstream_evidence": 6},
    ]
    assert all(row["parent_is_previous_cascade_commit"] is True for row in rows)
    assert all(row["touches_source_path_under_d107"] is False for row in rows)
    assert rows[-1]["parents"] == ["cae42a77d138c84e66828bd3c7438b3005c27287"]


def test_wave24_cross_artifact_agreement_preserves_owner_and_upload_boundaries():
    hf = CASCADE["hf_builder_cascade_at_exact_final_head"]
    assert hf["fixed_point"] is True
    assert hf["manual_hash_edits"] == 0
    assert hf["uploaded"] is False
    assert {node["name"] for node in hf["nodes"]} == {"cross_gzip", "offline_proof"}
    assert all(
        node["index_source_commit"] == W23_SOURCE
        and node["measured_source_commit"] == W23_SOURCE
        and node["stale_builders"] == []
        and node["native_bad"] == []
        for node in hf["nodes"]
    )

    publication = CASCADE["publication_package_at_exact_final_head"]
    prov = publication["source_provenance"]
    assert prov["release_source_commit"] == W23_SOURCE
    assert prov["generation_head_descends_from_source_commit"] is True
    assert prov["hf_manifest_names_same_commit"] is True
    assert prov["hf_plan_names_same_commit"] is True
    assert "exact-final-head upload plan" in prov["finding_10_clarification"]
    assert all(value is False for value in publication["publication_state"].values())
    assert all(value is True for value in CASCADE["cross_artifact_agreement"].values())
    assert all(value is False for value in CASCADE["owner_and_upload_boundary"].values())


def test_wave24_markdown_discloses_cascade_and_nonpublication_boundary():
    assert "## Wave-23 ff474 cascade deepening (D322)" in DOC
    assert W23_HEAD in DOC
    assert W23_SOURCE in DOC
    assert "index-layer revisit" in DOC
    assert "not itself a release-order verdict" in DOC
    assert "None of that makes the committed release/HF bytes exact-final-head publication evidence" in DOC


def test_wave24_validate_refuses_cascade_overclaims_and_inconsistent_derivations():
    bad = copy.deepcopy(CASCADE)
    bad["evidence_meaning"]["exact_final_head_publication_evidence"] = True
    assert any("publication evidence" in e for e in aln.validate_wave24_cascade(bad))

    bad = copy.deepcopy(CASCADE)
    bad["owner_and_upload_boundary"]["huggingface_uploaded"] = True
    assert any("huggingface_uploaded" in e for e in aln.validate_wave24_cascade(bad))

    bad = copy.deepcopy(CASCADE)
    bad["commit_cascade"]["index_layer_revisitation_after_first_proof_commit"] = False
    assert any("index-revisit" in e for e in aln.validate_wave24_cascade(bad))

    bad = copy.deepcopy(CASCADE)
    bad["hf_builder_cascade_at_exact_final_head"]["nodes"][0]["measured_source_commit"] = "0" * 40
    assert any("indexes_and_hf_builder_nodes" in e for e in aln.validate_wave24_cascade(bad))

    bad = copy.deepcopy(CASCADE)
    bad["publication_package_at_exact_final_head"]["publication_state"]["upload_performed"] = True
    assert any("no_owner_action_or_publication_state" in e for e in aln.validate_wave24_cascade(bad))

    bad = copy.deepcopy(CASCADE)
    bad["relation"]["d107_source_digest"]["equal"] = False
    assert any("D107 digest equality" in e for e in aln.validate_wave24_cascade(bad))

    bad = copy.deepcopy(CASCADE)
    bad["claim_boundary"]["release_input_is_d107_source_aligned_with_the_exact_final_head"][
        "status"
    ] = "contradicted"
    assert any("release_input_is_d107_source_aligned" in e for e in aln.validate_wave24_cascade(bad))


W25_HEAD = "888beb69f653aeb1b3b4a30112df14af17df563c"
W25_SOURCE = "ff47424db0b703f8fad47f864426ba9cdaf36010"
CASCADE25 = REPORT["wave25_exact_finalhead_green_cascade"]


def test_wave25_cascade_measures_the_ff474_relation_honestly_without_publication_evidence():
    assert CASCADE25["decision"] == "D341"
    assert CASCADE25["lane"] == "hf-exactfinalhead-releasealignment-endgame"
    assert CASCADE25["exact_final_head"]["commit"] == W25_HEAD
    assert CASCADE25["artifact_source_reading"]["source_commit"] == W25_SOURCE
    assert CASCADE25["artifact_source_reading"]["github_and_hf_indexes_name_same_source"] is True
    assert CASCADE25["artifact_source_reading"]["indexes_are_read_from_the_exact_final_head_git_object"] is True

    rel = CASCADE25["relation"]
    assert rel["source_is_ancestor_of_exact_final_head"] is True
    assert rel["same_commit"] is False
    assert rel["same_tree"] is False
    assert rel["commit_count_from_source_to_exact_final_head"] == len(
        rel["commits_from_source_to_exact_final_head"]
    )
    # The wave-25 measurement is honestly negative: many non-release paths
    # moved between ff474 and the integrated head, so the release input is
    # not D107-source-aligned with it.  The negative state stays visible.
    assert rel["d107_source_digest"]["equal"] is False
    assert rel["packaged_tree_digest"]["equal"] is False
    assert rel["alignment_state"] == "not_aligned_as_measured_here"
    assert rel["unclassified_source_movements"]
    assert rel["all_changes_are_release_layers_or_downstream_evidence"] is False
    assert CASCADE25["evidence_meaning"]["exact_final_head_publication_evidence"] is False
    assert CASCADE25["evidence_meaning"]["hypothetical_exact_head_rebuild_byte_equality"] is False
    claims = CASCADE25["claim_boundary"]
    assert claims["release_artifacts_are_exact_final_head_publication_evidence"]["status"] == "contradicted"
    assert claims["alignment_evidence_closes_the_release_order"]["status"] == "contradicted"
    assert claims["owner_action_or_upload_is_authorized"]["status"] == "contradicted"


def test_wave25_green_binding_is_terminal_exact_head_and_never_publication_or_owner_evidence():
    green = CASCADE25["green_validation_binding"]
    assert green["schema"] == "malha-hosted-validation-w25-exactfinalhead-green/1"
    assert green["decision"] == "D341"
    assert green["run"]["id"] == 48049938119
    assert green["run"]["commit"] == W25_HEAD
    assert green["run"]["conclusion"] == "success"
    assert green["verdict"] == "green"
    assert green["tests_verdict"] == "green"
    assert green["failing_test_count"] == 0
    assert green["steps_not_passed"] == []
    assert green["jobs_not_succeeded"] == []
    assert len(green["tiers"]) == 2
    assert all(t["receipt_stored"] and t["green"] and t["tests_green"] for t in green["tiers"])
    assert all(isinstance(t["tests_passed"], int) for t in green["tiers"])
    counts = green["counts_as"]
    assert counts["green_validation_evidence"] is True
    assert counts["red_validation_evidence"] is False
    assert counts["container_reproduction_evidence"] is False
    assert counts["exact_final_head_publication_evidence_for_release_artifacts"] is False
    assert counts["evidence_for_any_other_commit"] is False
    assert counts["independent_or_third_party_execution"] is False
    assert counts["release_order_closure"] is False
    assert counts["upload_tag_publication_or_owner_decision"] is False
    assert green["binding_is_post_head_intake_evidence_not_a_head_object"] is True

    agreement = CASCADE25["cross_artifact_agreement"]
    assert agreement["green_binding_is_for_the_exact_final_head"] is True
    assert agreement["green_binding_run_is_the_terminal_hosted_run"] is True
    assert agreement["green_binding_verdict_is_green_in_both_tiers"] is True
    assert agreement["green_binding_content_tree_matches_the_exact_final_head"] is True
    assert agreement["green_evidence_is_not_publication_container_closure_or_owner_evidence"] is True
    assert agreement["no_owner_action_or_publication_state_is_true"] is True
    assert agreement["publication_package_names_the_same_ancestor_source"] is True


def test_wave25_per_commit_cascade_is_explicit_and_owner_boundary_is_false():
    chain = CASCADE25["commit_cascade"]
    assert chain["commits_are_read_from_immutable_git_objects"] is True
    rows = chain["rows"]
    assert len(rows) == CASCADE25["relation"]["commit_count_from_source_to_exact_final_head"]
    assert rows[-1]["commit"] == W25_HEAD
    assert all(value is False for value in CASCADE25["owner_and_upload_boundary"].values())
    reading = CASCADE25["reading"]
    joined = " ".join(reading["does_not_support"])
    assert "exact-final-head publication evidence" in joined
    assert "release-order closure" in joined
    assert "owner authorization" in joined
    assert "container reproduction" in joined


def test_wave25_validate_refuses_green_or_publication_overclaims():
    bad = copy.deepcopy(REPORT)
    bad["wave25_exact_finalhead_green_cascade"]["green_validation_binding"]["verdict"] = "red"
    assert aln.validate_report(bad)

    bad = copy.deepcopy(REPORT)
    bad["wave25_exact_finalhead_green_cascade"]["green_validation_binding"]["counts_as"][
        "exact_final_head_publication_evidence_for_release_artifacts"
    ] = True
    assert aln.validate_report(bad)

    bad = copy.deepcopy(REPORT)
    bad["wave25_exact_finalhead_green_cascade"]["green_validation_binding"]["counts_as"][
        "release_order_closure"
    ] = True
    assert aln.validate_report(bad)

    bad = copy.deepcopy(REPORT)
    bad["wave25_exact_finalhead_green_cascade"]["owner_and_upload_boundary"]["huggingface_uploaded"] = True
    assert aln.validate_report(bad)

    bad = copy.deepcopy(REPORT)
    del bad["wave25_exact_finalhead_green_cascade"]
    assert any("wave-25" in e for e in aln.validate_report(bad))
