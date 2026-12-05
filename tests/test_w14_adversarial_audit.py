"""D212 (post hoc): the audit of the wave-14 integrated head. No network, no pool, no test tier."""
from __future__ import annotations

import copy
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(rel: str, key: str):
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, ROOT / rel)
        sys.modules[key] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sys.modules[key])
    return sys.modules[key]


au = _load("scripts/w14_adversarial_audit.py", "_test_w14_adversarial_audit")
pytestmark = pytest.mark.skipif(
    __import__("subprocess").run(["git", "cat-file", "-e", f"{au.AUDITED_HEAD}^{{commit}}"], cwd=ROOT,
                                 capture_output=True).returncode != 0,
    reason="the audited head is not in this clone")
REC = json.loads((ROOT / au.RECORD).read_text())


def test_the_committed_record_is_current_and_is_its_rendering():
    bad, _ = au.check()
    assert bad == []
    assert (ROOT / au.DOC).read_text() == au.render(REC)


def test_both_export_blobs_are_committed_self_certifying_and_verify_as_their_verdicts():
    rows = {r["commit"]: r for r in au.export_rows()}
    assert set(rows) == set(au.EXPORT_REFS)
    for commit, meta in au.EXPORT_REFS.items():
        row = rows[commit]
        assert row["present"] and row["git_blob_id_matches_ref_object"]
        assert row["sha256_prefix_matches_file"]
        assert row["verify_state"] == "consistent"
        assert row["verify_verdict"] == meta["expected_verdict"]
        assert row["verify_problems"] == 0
    assert rows["bed9eee6739e15a77d45b280147f4d1a6108af48"]["row_summaries"][0]["verdict"] == "red"
    green = rows[au.AUDITED_HEAD]
    assert [r["verdict"] for r in green["row_summaries"]] == ["green", "green"]
    assert any(r["source"] == "hosted" and r["run_id"] == au.RUN_ID for r in green["rows"])


def test_red_intermediate_hosted_runs_are_not_hidden_by_the_green_fixed_point():
    red = au.red_accounting_section()
    missing = red["red_run_ids_absent_from_the_ledger_and_outcome"]
    assert missing == [47291031525, 47301717225]
    rows = {r["id"]: r for r in red["runs"]}
    assert rows[47291031525]["head_sha"] == "bed9eee6739e15a77d45b280147f4d1a6108af48"
    assert rows[47301717225]["head_sha"] == "9b18807d391fe6586c6a72b66da3c2c17b4c76d0"
    assert all(not rows[i]["in_the_ledger_text"] and not rows[i]["in_the_outcome_text"] for i in missing)
    # the correction is visibility in the audit, not a rewrite of the append-only ledger
    assert REC["red_intermediate_accounting"]["red_runs"] == red["red_runs"]


def test_the_fixed_point_does_not_close_over_final_head_export_refs():
    c = au.closure_section()
    assert c["last_event"] == "receipts_closed"
    assert c["fixedpoint_program_mentions_final_head_exports"] is False
    assert c["red_final_head_export_in_tracked_audit_evidence"] is True
    assert c["step_failed_rows"] and c["hosted_run_ids_in_step_failed_rows"] == []


def test_the_final_hosted_observation_and_the_green_export_row_read_the_same_receipts():
    h = au.hosted_section(json.loads((ROOT / au.obs_path(au.AUDITED_HEAD)).read_text()), au.exports_index(au.export_rows()))
    assert h["run_as_listed"] == {"status": "completed", "conclusion": "success", "run_attempt": 1}
    assert h["attempt_count_stored"] == 1
    assert h["steps_listed_unfinished_in_a_job_that_concluded"] == []
    assert h["names_held_by_more_than_one_artifact"] == []
    assert h["artifact_receipts_match_the_final_export_row"] is True
    assert sorted(h["artifact_receipt_sha256_by_tier"]) == ["extended", "full"]


def test_container_evidence_is_local_sample_and_not_the_final_head():
    c = au.container_section()
    assert c["outcome"] == "reproduced_sample"
    assert c["commit"] != au.AUDITED_HEAD and c["in_the_history_of_the_audited_head"] is True
    assert c["runner_kind"] == "local" and c["network"] == "none"
    assert c["covers_all_selected_slices_in_full"] is False
    assert "scripts/repro_pool_env.py" in c["programs_or_generator_inputs_changed_up_to_the_audited_head"]


def test_generated_artifact_staleness_is_cheap_evidence_not_a_rerun_claim():
    st = au.staleness_section()["checks"]
    lin = st["revenue-field-lineage-check"]
    assert lin["declared_input_blob_mismatches"] == []
    assert lin["candidate_file_count_moved"] is True
    assert st["revenue-field-rehearsal-check"]["staleness_inherited_when_lineage_census_moves"] is True
    seed = st["seed521-owner-readiness-build-check"]
    assert seed["protocol_hashed_file_mismatches_now"] == []
    assert seed["audited_branch_matches_the_integrated_ref_pattern"] is True


def test_the_wording_gate_boundary_is_the_loophole_the_verifier_named():
    w = au.wording_section()
    assert w["decision"] == "not_resolved" and w["interval_includes_zero"] is True
    assert w["files_holding_a_directional_phrase"] == [
        ".zenodo.json", "CITATION.cff", "paper/blog.md", "paper/malha.tex"]
    assert w["gate_boundary_at_the_audited_head"]["hard_gated_files"] == ["README.md", "llms.txt"]
    assert w["gate_boundary_at_the_audited_head"]["outside_the_count"] == ["CITATION.cff", ".zenodo.json"]


def test_check_refuses_an_altered_or_inconsistent_export_bundle(tmp_path):
    rec = copy.deepcopy(REC)
    now = au.build()
    assert au.check()[0] == []
    rows = au.export_rows()
    assert all(r["verify_state"] == "consistent" for r in rows)
    # a one-byte mutation is no longer the blob the ref named, independently of the verifier's verdict
    for row in rows:
        data = (ROOT / row["file"]).read_bytes()
        assert au.git_blob_id(data) == row["object"]
        assert au.git_blob_id(data + b" ") != row["object"]
    # the record is compared whole: changing a loophole state is not a rendering-only change
    rec["accepted_checkpoint_loopholes"][0]["state"] = "closed everywhere"
    assert rec != now
