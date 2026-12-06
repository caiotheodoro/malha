"""Owner-decision execution dossier: consolidated, current, exact and still
undecided. Focused read-only tests; no remote, no owner file and no review data."""
from __future__ import annotations

import copy
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load():
    name = "owner_decision_execution_dossier"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


od = _load()


def test_read_only_check_and_verify_pass_on_the_committed_files():
    assert od.check() == []
    assert od.verify() == []


def test_committed_report_and_rendering_are_exactly_what_the_script_writes():
    rep = od.build()
    assert od.REPORT.read_text() == od.canon(rep)
    assert od.DOC.read_text() == od.render(rep)
    assert rep["_schema"] == od.SCHEMA
    assert rep["lane"] == "owner-decision-consolidated-execution-dossier"
    assert rep["owner_items_in_order"] == [
        "prereg_v3_push",
        "huggingface_upload",
        "arxiv_submission",
        "human_fp_adjudication",
        "revenue_field_choice",
        "seed521_choice",
        "guarded_close_choice",
    ]


def test_every_item_is_exact_and_not_decided():
    rep = od.build()
    assert set(rep["owner_items"]) == set(rep["owner_items_in_order"])
    for item_id, row in rep["owner_items"].items():
        assert row["not_decided"] is True, item_id
        assert row["exact_artifacts"], item_id
        assert row["pre_execution_commands"], item_id
        assert row["execution_commands"], item_id
        assert row["verification_commands"], item_id
        assert row["consequences"], item_id
        assert row["rollback"], item_id
        assert row["stop_conditions"], item_id
    assert rep["verdict"]["all_items_have_exact_artifacts_consequences_rollback_and_commands"] is True
    assert rep["verdict"]["no_decision_made_by_this_lane"] is True


def test_no_known_owner_decision_file_exists_and_the_report_says_so():
    rep = od.build()
    assert rep["global_state"]["no_owner_decision_file_exists"] is True
    for rel in od.OWNER_DECISION_FILES:
        assert not (ROOT / rel).exists(), rel
        assert rep["global_state"]["owner_decision_files"][rel]["exists"] is False


def test_artifact_hashes_and_packet_pins_resolve_to_the_current_tree():
    rep = od.build()
    stable_seen = 0
    volatile_seen = 0
    for item in rep["owner_items"].values():
        for row in item["exact_artifacts"]:
            path = ROOT / row["path"]
            if row["expected"].startswith("absent"):
                assert not path.exists(), row["path"]
                continue
            assert path.is_file(), row["path"]
            if row.get("self_generated"):
                assert "sha256" not in row
                assert "not pinned" in row["hashing"]
            elif od.volatile_artifact_phase(row["path"]):
                assert row["pinning"] == "not_byte_pinned", row["path"]
                assert row["dependency_phase"] == od.volatile_artifact_phase(row["path"])
                assert "sha256" not in row and "bytes" not in row, row["path"]
                volatile_seen += 1
            else:
                assert row["pinning"] == "byte_pinned_stable_input_or_upstream_artifact", row["path"]
                assert row["sha256"] == od.sha_path(path), row["path"]
                stable_seen += 1
            if "packet_manifest_sha256" in row:
                assert row["matches_packet_manifest"] is True
            if "owner_package_pin_sha256" in row:
                assert row["matches_owner_package_pin"] is True
    assert stable_seen >= 80
    assert volatile_seen >= len(od.VOLATILE_DEPENDENCIES)


def test_dependency_repair_does_not_byte_pin_or_transcribe_closure_phase_evidence():
    rep = od.build()
    assert not (set(rep["inputs_sha256"]) & set(od.VOLATILE_DEPENDENCIES))
    assert rep["dependency_repair"]["decision"] == od.DEPENDENCY_REPAIR_DECISION
    assert rep["dependency_repair"]["volatile_dependencies"] == od.VOLATILE_DEPENDENCIES
    hf = rep["owner_items"]["huggingface_upload"]
    assert hf["current_state"]["source_commit_carried"] is False
    assert hf["current_state"]["remote_observation_carried"] is False
    assert hf["consequences"]["package_file_inventory_carried"] is False
    rows = hf["execution_commands"] + hf["verification_commands"][:1]
    assert rows and all(r["kind"] == "closure_phase_command_reference" for r in rows)
    assert all(r["command"] is None and r["reference"].startswith(od.HF_PLAN) for r in rows)
    arx = rep["owner_items"]["arxiv_submission"]["current_state"]
    assert arx["package_hash_fields_carried"] is False
    assert arx["abstract_field_hash_carried"] is False
    assert "verification" not in arx and "verification_semantics" in arx


def test_fixedpoint_rehearsal_is_present_passing_and_byte_current():
    rep = od.fixedpoint_rehearsal()
    assert rep["status"] == "pass"
    assert od.validate_fixedpoint(rep) == []
    rows = {r["id"]: r for r in rep["rows"]}
    assert rows["closure_volatile_bytes_regenerated"]["holds"] is True
    assert rows["stable_input_negative_control"]["holds"] is True
    assert rep["digests"]["before_volatile_mutation_sha256"] == rep["digests"]["after_volatile_mutation_sha256"]
    assert rep["digests"]["before_volatile_mutation_sha256"] != rep["digests"]["after_stable_control_sha256"]
    assert od.FIXEDPOINT.read_text() == od.canon(rep)
    assert od.FIXEDPOINT_DOC.read_text() == od.render_fixedpoint(rep)
    assert rep["scratch"]["committed_tree_mutated"] is False
    assert rep["verdict"]["no_owner_decision_written"] is True


def test_source_specific_open_states_are_preserved():
    rep = od.build()
    items = rep["owner_items"]
    assert items["prereg_v3_push"]["current_state"]["verdict"] == "no_push"
    assert items["prereg_v3_push"]["current_state"]["class"] == "awaiting_owner_decision"
    assert items["huggingface_upload"]["current_state"]["uploaded"] is False
    assert items["huggingface_upload"]["current_state"]["offline_proof_uploaded"] is False
    assert items["human_fp_adjudication"]["current_state"]["preflight"]["verdict"] == "no_go"
    assert items["human_fp_adjudication"]["current_state"]["decision_present"] is False
    assert items["revenue_field_choice"]["current_state"]["decision_in_force"]["outcome"] == "no_adoption"
    assert items["revenue_field_choice"]["current_state"]["applied_to_this_tree"] is False
    assert items["seed521_choice"]["current_state"]["no_adoption_decision"] is True
    assert items["seed521_choice"]["current_state"]["negative_result_preservation"]["preserved"] is True
    assert items["guarded_close_choice"]["current_state"]["wired_to_guarded_close"] is True
    assert items["guarded_close_choice"]["current_state"]["direct_protocol_close_in_recipe"] is False


def test_arxiv_scientific_wording_stop_is_computed_from_current_files():
    rep = od.build()
    row = rep["owner_items"]["arxiv_submission"]
    counts = od._phrase_counts()
    h5 = json.loads((ROOT / od.H5_DECOMPOSITION).read_text())["contrasts"]["without_surface_form_class"]
    directional = sorted(rel for rel, c in counts.items() if c["not cheaper"] or c["not dearer"])
    assert row["current_state"]["directional_phrase_counts_by_file"] == counts
    assert row["current_state"]["files_holding_directional_phrase"] == directional
    assert row["current_state"]["h5_without_surface_form_class_decision"] == h5["decision"]
    assert row["current_state"]["metadata_wording_gap_present"] is (
        h5["decision"] == "not_resolved" and bool(directional)
    )
    assert any("not cheaper" in x for x in row["stop_conditions"])


def test_public_uploads_do_not_invent_rollback_evidence():
    rep = od.build()
    hf = rep["owner_items"]["huggingface_upload"]
    arx = rep["owner_items"]["arxiv_submission"]
    assert hf["rollback"]["in_envelope_post_publish_commands"] == []
    assert "not covered by rollback evidence" in hf["rollback"]["honest_boundary"]
    assert set(hf["rollback"]["scope_control_evidence"]) == {
        "upload_that_deletes", "repository_deletion_step", "tag_deletion_step"
    }
    assert arx["rollback"]["in_envelope_post_submission_commands"] == []
    assert "outside rollback evidence" in arx["rollback"]["honest_boundary"]


def test_negative_and_guarded_consequences_are_not_softened():
    rep = od.build()
    seed = rep["owner_items"]["seed521_choice"]
    assert seed["rollback"]["rollback_restores_the_work_tree"] is True
    assert seed["rollback"]["rollback_restores_the_battery"] is False
    assert "rather than calling rollback clean" in seed["rollback"]["honest_boundary"]
    close = rep["owner_items"]["guarded_close_choice"]
    assert close["consequences"]["guards"]["G05"] == "a written closure is not rewritten"
    assert "post-close repair is audit/disclosure" in close["rollback"]["honest_boundary"]


def test_validate_refuses_a_tampered_or_decided_dossier():
    rep = od.build()
    bad = copy.deepcopy(rep)
    bad["owner_items"]["seed521_choice"]["not_decided"] = False
    assert any("seed521_choice" in x and "not_decided" in x for x in od.validate_report(bad))
    bad = copy.deepcopy(rep)
    del bad["owner_items"]["huggingface_upload"]["rollback"]
    assert any("huggingface_upload" in x and "missing keys" in x for x in od.validate_report(bad))


def test_script_is_a_writer_of_only_the_dossier_documents_and_fixedpoint_rehearsal():
    text = (ROOT / od.SCRIPT).read_text()
    assert "REPORT.write_text" in text and "DOC.write_text" in text
    assert "FIXEDPOINT.write_text" in text and "FIXEDPOINT_DOC.write_text" in text
    for forbidden in (
        "push --porcelain",
        "hf upload caiotheodoro",
        "OWNER_DECISION.json\", \"w\"",
        "subprocess.run",
    ):
        assert forbidden not in text
    assert "It makes none of the decisions" in od.DOC.read_text()


def test_compiled_paper_pdf_is_a_source_derived_volatile_follower_not_a_byte_pin():
    row = next(
        r for r in od.build()["owner_items"]["arxiv_submission"]["exact_artifacts"]
        if r["path"] == "paper/malha.pdf"
    )
    assert od.volatile_artifact_phase("paper/malha.pdf") == "source_derived_package"
    assert row["pinning"] == "not_byte_pinned"
    assert row["dependency_phase"] == "source_derived_package"
    assert "sha256" not in row and "bytes" not in row


def test_every_byte_pinned_artifact_is_explicitly_classified():
    for item in od.build()["owner_items"].values():
        for row in item["exact_artifacts"]:
            if row.get("pinning") == "byte_pinned_stable_input_or_upstream_artifact":
                assert row["path"] in od.PINNED_STABLE_ARTIFACTS, row["path"]
            elif row.get("self_generated") or row.get("expected", "present").startswith("absent"):
                continue
            else:
                assert row["pinning"] == "not_byte_pinned", row
                assert od.volatile_artifact_phase(row["path"]) == row["dependency_phase"]


def test_unclassified_future_follower_is_unpinned_and_a_forged_pin_is_refused():
    rel = "results/future_downstream/follower.json"
    row = od.artifact(rel, "synthetic future downstream follower")
    assert row["pinning"] == "unclassified_not_byte_pinned"
    assert row["dependency_phase"] == "unclassified"
    assert "sha256" not in row and "bytes" not in row

    forged = dict(row)
    forged["pinning"] = "byte_pinned_stable_input_or_upstream_artifact"
    forged["sha256"] = "0" * 64
    forged["bytes"] = 1
    rep = copy.deepcopy(od.build())
    rep["owner_items"]["huggingface_upload"]["exact_artifacts"].append(forged)
    errors = od.validate_report(rep)
    assert any("not classified as a stable pin or volatile follower" in e for e in errors)


def test_volatile_command_hash_and_size_injections_are_refused():
    plan = json.loads((ROOT / od.HF_PLAN).read_text())
    planned_command = next(s["command"] for s in plan["steps"] if s.get("command"))
    rep = copy.deepcopy(od.build())
    rep["owner_items"]["huggingface_upload"]["consequences"]["adversarial_copied_command"] = planned_command
    assert any("transcribes" in e or "volatile transcription" in e for e in od.validate_report(rep))

    manifest = json.loads((ROOT / od.ARXIV_MANIFEST).read_text())
    rep = copy.deepcopy(od.build())
    rep["owner_items"]["arxiv_submission"]["consequences"]["adversarial_copied_tarball_hash"] = manifest["package"]["tarball_sha256"]
    assert any("transcribes" in e or "volatile transcription" in e for e in od.validate_report(rep))

    rep = copy.deepcopy(od.build())
    rep["owner_items"]["arxiv_submission"]["consequences"]["adversarial_copied_tarball_bytes"] = manifest["package"]["tarball_bytes"]
    assert any("transcribes" in e or "volatile transcription" in e for e in od.validate_report(rep))


def test_fixedpoint_rehearsal_has_adversarial_future_follower_and_semantic_controls():
    fp = od.fixedpoint_rehearsal()
    rows = {r["id"]: r for r in fp["rows"]}
    for row_id in (
        "future_follower_forged_pin_refused",
        "volatile_command_transcription_refused",
        "volatile_hash_transcription_refused",
        "semantic_state_mutation_moves_or_fails",
    ):
        assert rows[row_id]["holds"] is True, row_id
    assert fp["digests"]["after_semantic_mutation_sha256"] != fp["digests"]["after_stable_control_sha256"]
    assert fp["mutations"]["adversarial"]["future_follower_unpinned_by_default"] is True
    assert fp["verdict"]["future_follower_forged_pin_refused"] is True


def test_d107_layer_paths_are_classified_as_volatile_followers():
    spec = importlib.util.spec_from_file_location("release_ordering_for_owner_dossier_test", ROOT / "scripts" / "release_ordering.py")
    ro = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = ro
    spec.loader.exec_module(ro)
    for layer_name, prefixes, exact, _command, _may_name in ro.LAYERS:
        for prefix in prefixes:
            assert od.volatile_artifact_phase(prefix + "future-follower.json") == layer_name
        for rel in exact:
            assert od.volatile_artifact_phase(rel) == layer_name, rel
