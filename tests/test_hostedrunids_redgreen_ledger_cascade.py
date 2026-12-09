"""Lane `hostedrunids-redgreen-ledger-cascade` controls.

The tests pin the exact wave-27 hosted-run identities, red/green classifications,
artifact/receipt digest provenance and successor-document lint. They are offline and run
no validation tier, episode, world, model, provider or network operation.
"""
from __future__ import annotations

import importlib.util
import json
import sys
import zipfile
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


def _load():
    key = "_malha_test_hostedrunids_redgreen_ledger_cascade"
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(
        key, REPO / "scripts" / "hostedrunids_redgreen_ledger_cascade.py"
    )
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load()

HEADS = {
    48163460750: "8b65b8aefdb464fdc5a67b14a90f276346dd94b1",
    48176237659: "56bc0c2b0ab40c7c53351c6ce105836289689142",
    48192175921: "758b382ee96fedc8392300fed3824c673b568267",
}
JOB_IDS = {
    48163460750: {"fresh-clone-tex": 147821862950, "fresh-clone": 147821863434},
    48176237659: {"fresh-clone": 147866882029, "fresh-clone-tex": 147866882761},
    48192175921: {"fresh-clone-tex": 147922566992, "fresh-clone": 147922567322},
}
ARTIFACTS = {
    (48163460750, "extended"): (16222616246, "414fb474503e268cc8432f858f51b7d2e12eeb582aa074092dbe1f27b8cadc8d", "56ce6a48d65879fcfcb10993b180168b45ecf6d139b34c2397982683184f28c2"),
    (48163460750, "full"): (16221477277, "ec5ba0454bf5882e4c46ce1c6bf8d142beb2831c7155ed11a2d3193d453f7079", "6b1b9a9d5ee7874142c479eb35c2d761f5fde6f5fbc95d0a243f524ec1f7cc8d"),
    (48176237659, "extended"): (16229570028, "5dea2f8d51d303f1cfcb004c271714e633c19bdaa3997614c18641bc23a4b831", "7cba3b5b0d8055e1508209bf7389c999b464c306e1881f2fdec34e6de04d99c3"),
    (48176237659, "full"): (16227088333, "2ce09d19afcc11013a2cce1da849cf7700b6708a8aa13dd910b4c401548a3b4c", "a88c60392ac198a423a3989309f3a98774bca097de36bd72aea8fcf550b96e23"),
    (48192175921, "extended"): (16234337606, "6d0d795f685844770c716bb25adf683d91f2b3ce54cbda72e371cd29f987544d", "3565bbc0a825c9daf0871d26027d44112033280b1d891eb20aee06eeb5ec7834"),
    (48192175921, "full"): (16236296597, "f5c3c9eb51283c3bcd89cd016a775526703095d396adebaa094ba6adaa780e28", "d5d877b212b7e10d6d73524c93cf93ffebb7b154c1dc0b314393052ebff4dd72"),
}
TEST_COUNTS = {
    (48163460750, "extended"): (3367, 3328, 37, 0, 2),
    (48163460750, "full"): (3367, 3331, 36, 0, 0),
    (48176237659, "extended"): (3367, 3345, 17, 3, 2),
    (48176237659, "full"): (3367, 3348, 16, 3, 0),
    (48192175921, "extended"): (3367, 3364, 0, 0, 3),
    (48192175921, "full"): (3367, 3367, 0, 0, 0),
}


@pytest.fixture(scope="module")
def ledger() -> dict:
    return json.loads(M.LEDGER.read_text())


@pytest.fixture(scope="module")
def control() -> dict:
    return json.loads(M.CONTROL.read_text())


def test_exact_run_identities_and_terminal_classifications_are_preserved(ledger):
    assert ledger["schema"] == M.LEDGER_SCHEMA
    assert ledger["decision"] == "D362"
    assert [row["run_id"] for row in ledger["runs"]] == M.RUN_ORDER
    for row in ledger["runs"]:
        run_id = row["run_id"]
        assert row["exact_head"] == HEADS[run_id]
        assert row["branch"] == "hillclimb/w27-integrated-malha"
        assert row["status"] == "completed"
        assert row["workflow"]["name"] == "repro"
        assert row["workflow"]["run_attempt"] == 1
        jobs = {job["name"]: job for job in row["jobs"]}
        assert sorted(jobs) == ["fresh-clone", "fresh-clone-tex"]
        for name, job in jobs.items():
            assert job["job_id"] == JOB_IDS[run_id][name]
            assert job["status"] == "completed"
        if run_id in M.RED_RUNS:
            assert row["conclusion"] == "failure"
            assert row["classification"]["state"] == "terminal_red"
            assert row["classification"]["red_validation_evidence"] is True
            assert row["classification"]["green_validation_evidence"] is False
            assert all(job["conclusion"] == "failure" for job in jobs.values())
        else:
            assert row["conclusion"] == "success"
            assert row["classification"]["state"] == "terminal_green_exact_head"
            assert row["classification"]["green_validation_evidence"] is True
            assert row["classification"]["both_jobs_successful"] is True
            assert all(job["conclusion"] == "success" for job in jobs.values())


def test_artifact_zip_and_receipt_digest_provenance_is_byte_exact(ledger):
    seen = set()
    for run in ledger["runs"]:
        assert run["receipt_provenance"]["every_api_artifact_digest_matches_stored_zip"] is True
        assert run["receipt_provenance"]["every_receipt_stored_copy_matches_zip_member"] is True
        assert run["receipt_provenance"]["every_receipt_commit_matches_run_head"] is True
        assert run["receipt_provenance"]["content_tree_sha256_consistent_across_tiers"] is True
        for artifact in run["artifacts"]:
            key = (run["run_id"], artifact["tier"])
            seen.add(key)
            artifact_id, zip_sha, receipt_sha = ARTIFACTS[key]
            assert artifact["artifact_id"] == artifact_id
            assert artifact["api_digest"] == "sha256:" + zip_sha
            assert artifact["zip"]["sha256"] == zip_sha
            assert artifact["zip"]["api_digest_matches_stored_bytes"] is True
            receipt = artifact["validation_receipt"]
            assert receipt["sha256"] == receipt_sha
            assert receipt["zip_member_sha256"] == receipt_sha
            assert receipt["stored_copy_matches_zip_member"] is True
            zip_path = REPO / artifact["zip"]["path"]
            receipt_path = REPO / receipt["path"]
            assert zip_path.is_file() and receipt_path.is_file()
            with zipfile.ZipFile(zip_path) as zf:
                assert zf.read("validation_receipt.json") == receipt_path.read_bytes()
    assert seen == set(ARTIFACTS)


def test_receipt_counts_keep_red_red_and_green_scope_exact(ledger):
    for run in ledger["runs"]:
        for artifact in run["artifacts"]:
            key = (run["run_id"], artifact["tier"])
            collected, passed, failed, errors, skipped = TEST_COUNTS[key]
            tests = artifact["validation_receipt"]["tests"]
            assert tests["collected"] == collected
            assert tests["passed"] == passed
            assert tests["failed_count"] == failed
            assert tests["error_count"] == errors
            assert tests["skipped_count"] == skipped
            assert tests["failed_or_errored_count"] == failed + errors
            receipt = artifact["validation_receipt"]
            if run["run_id"] in M.RED_RUNS:
                assert receipt["all_steps_passed"] is False
                assert receipt["steps_not_passed"] == ["test", "lane_check_tier"]
            else:
                assert receipt["all_steps_passed"] is True
                assert receipt["steps_not_passed"] == []
    boundaries = ledger["boundaries"]
    assert boundaries["red_runs_remain_red_evidence_about_their_exact_heads"] is True
    assert boundaries["green_run_is_exact_head_evidence_only"] is True
    for key in (
        "green_run_validates_this_later_preservation_commit",
        "wave17_closure_evidence",
        "wave26_closure_evidence",
        "wave27_closure_evidence",
        "release_ordering_or_receipt_slot_transfer_evidence",
        "container_reproduction_evidence",
        "third_party_or_independent_operator_evidence",
        "owner_decision_or_adjudication_evidence",
        "publication_upload_or_release_evidence",
    ):
        assert boundaries[key] is False


def test_successor_cascade_commit_chain_is_derived_and_exact(ledger):
    chain = ledger["successor_cascade"]["commit_chain"]
    assert chain["48163460750_head"] == HEADS[48163460750]
    assert chain["48176237659_head"] == HEADS[48176237659]
    assert chain["48192175921_head"] == HEADS[48192175921]
    assert chain["red1_head_is_ancestor_of_red2_head"] is True
    assert chain["red2_head_is_ancestor_of_green_head"] is True
    assert chain["red1_subject"] == "w27 integration: repair cross-lane evidence fixed points"
    assert chain["red2_subject"] == "w27 integration: preserve interrupted cascade repairs"
    assert chain["green_subject"] == (
        "w27 integration: refresh preflight, residual binding and dossier rehearsal at the arXiv fixed point"
    )


def test_verifier_finding_and_d361_omission_are_machine_visible(control):
    verifier = control["wave27_verifier_reading"]
    finding = verifier["nonblocking_finding_1_exact_text"]
    assert "48163460750" in finding
    assert "48176237659" in finding
    assert "48192175921" in finding
    assert "not named anywhere in the tree" in finding
    assert "artifacts expire" in finding
    assert verifier["finding_1_requires_successor_storage"] is True
    d361 = control["d361_historical_reading"]
    assert d361["section_present"] is True
    assert d361["contains_unnamed_plural_reference"] is True
    assert d361["contains_any_exact_run_id"] is False
    assert d361["edited_in_place"] is False
    assert control["own_decision_entry"] == {
        "decision": "D362",
        "present": True,
        "post_hoc_marked": True,
    }


def test_generated_outputs_are_current_and_positive_controls_pass(control):
    assert M.check_outputs() == []
    assert control["generated_document_positive_control"]["holds"] is True
    assert control["generated_document_positive_control"]["problems"] == []
    assert control["synthetic_successor_positive_control"]["holds"] is True
    assert control["synthetic_successor_positive_control"]["problems"] == []
    assert control["negative_controls"]["holds"] is True


def test_negative_successor_document_mutations_fail_for_the_named_reason(control):
    rows = control["negative_controls"]["rows"]
    assert "hosted_redgreen_ledger_not_cited" in rows["missing_ledger_citation_is_refused"]["problems"]
    assert "run_48176237659_id_missing" in rows["missing_run_id_is_refused"]["problems"]
    assert "run_48176237659_exact_head_missing" in rows["missing_exact_head_is_refused"]["problems"]
    assert "red_run_48163460750_reclassified_green" in rows["red_reclassified_green_is_refused"]["problems"]
    assert "unnamed_red_run_plural_repeated" in rows["unnamed_plural_is_refused"]["problems"]
    assert "wave27_closure_overclaim" in rows["wave27_closure_is_refused"]["problems"]
    assert "release_closure_overclaim" in rows["release_overclaim_is_refused"]["problems"]
    assert "later_commit_validation_overclaim" in rows["later_commit_overclaim_is_refused"]["problems"]


def test_validate_doc_accepts_historical_negated_boundary_but_refuses_current_overclaim(ledger):
    positive = M.synthetic_successor_document(ledger)
    historical = positive + (
        "\nThis successor does not repeat D361's historical phrase "
        "two further terminal red hosted runs as a substitute for the exact ids.\n"
    )
    assert M.validate_successor_document(historical)["holds"] is True
    overclaim = positive + "\nRun 48176237659 completed with conclusion success.\n"
    result = M.validate_successor_document(overclaim)
    assert "red_run_48176237659_reclassified_green" in result["problems"]
    assert result["holds"] is False
