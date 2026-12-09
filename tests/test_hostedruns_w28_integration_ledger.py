"""Lane `hostedruns-five-integration-ledger` controls (D373).

The tests pin the five wave-28 integration-branch hosted-run identities, their classes
(one green, two red, two cancelled), artifact/receipt digest provenance and the
successor-document lint. They are offline and run no validation tier, episode, world,
model, provider or network operation.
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
    key = "_malha_test_hostedruns_w28_integration_ledger"
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(
        key, REPO / "scripts" / "hostedruns_w28_integration_ledger.py"
    )
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load()

# The lane's assignment: run id -> (API conclusion, class). Heads are not pinned here;
# they are read from the stored observations and cross-checked against artifact names.
ASSIGNED = {
    48270023031: ("success", "terminal_green_exact_head"),
    48255326583: ("failure", "terminal_red"),
    48244666374: ("failure", "terminal_red"),
    48240811599: ("cancelled", "cancelled_incomplete"),
    48234984319: ("cancelled", "cancelled_incomplete"),
}
FINAL_HEAD = "a7066b25c494e364eba3c0190b08c62b2af612f7"


@pytest.fixture(scope="module")
def ledger() -> dict:
    return json.loads(M.LEDGER.read_text())


@pytest.fixture(scope="module")
def control() -> dict:
    return json.loads(M.CONTROL.read_text())


def test_generated_outputs_are_current():
    assert M.check_outputs() == []


def test_five_exact_runs_keep_their_assigned_classes(ledger):
    assert ledger["schema"] == M.LEDGER_SCHEMA
    assert ledger["decision"] == "D373"
    runs = {row["run_id"]: row for row in ledger["runs"]}
    assert set(runs) == set(ASSIGNED) == set(M.RUN_IDS)
    for run_id, (conclusion, state) in ASSIGNED.items():
        row = runs[run_id]
        assert row["api_id_matches"] is True
        assert row["branch"] == "hillclimb/w28-integrated-malha"
        assert row["event"] == "push"
        assert row["workflow"]["name"] == "repro"
        assert row["workflow"]["run_attempt"] == 1
        assert row["status"] == "completed"
        assert row["conclusion"] == conclusion
        assert row["classification"]["state"] == state
        assert row["classification"]["green_validation_evidence"] is (state == M.GREEN)
        assert row["classification"]["red_validation_evidence"] is (state == M.RED)
        assert row["classification"]["incomplete_neither_red_nor_green"] is (state == M.CANCELLED)
        assert sorted(job["name"] for job in row["jobs"]) == ["fresh-clone", "fresh-clone-tex"]
        assert all(job["conclusion"] == conclusion for job in row["jobs"])
        assert all(job["head_sha"] == row["exact_head"] for job in row["jobs"])
    classes = ledger["classes"]
    assert classes["terminal_green_exact_head"] == [48270023031]
    assert sorted(classes["terminal_red"]) == [48244666374, 48255326583]
    assert sorted(classes["cancelled_incomplete"]) == [48234984319, 48240811599]
    assert classes["not_classified"] == []
    assert runs[48270023031]["exact_head"] == FINAL_HEAD
    assert classes["last_run_id"] == 48270023031
    assert len({row["exact_head"] for row in runs.values()}) == 5


def test_class_is_derived_from_the_observation_not_from_a_list():
    assert M.classify("completed", "success") == M.GREEN
    assert M.classify("completed", "failure") == M.RED
    assert M.classify("completed", "cancelled") == M.CANCELLED
    for status, conclusion in (("in_progress", None), ("queued", None), ("completed", "timed_out"), ("completed", None), ("in_progress", "success")):
        assert M.classify(status, conclusion) == M.OTHER


def test_stored_observations_agree_with_the_ledger_and_carry_no_email():
    for run_id, (conclusion, _state) in ASSIGNED.items():
        run = M.source_body(run_id, "run")
        assert run["id"] == run_id
        assert (run["status"], run["conclusion"]) == ("completed", conclusion)
        for kind in ("run", "jobs", "artifacts"):
            assert M.unredacted_email_fields(M.source_body(run_id, kind)) == []
    assert M.unredacted_email_fields({"a": [{"email": "x" + "@" + "example.invalid"}]}) == ["a[0].email"]


def test_every_artifact_zip_is_byte_exact_against_the_api_digest(ledger):
    zips = set()
    for run in ledger["runs"]:
        assert len(run["artifacts"]) == 2
        assert sorted(a["tier"] for a in run["artifacts"]) == ["extended", "full"]
        prov = run["receipt_provenance"]
        assert prov["every_api_artifact_digest_matches_stored_zip"] is True
        assert prov["every_api_artifact_head_matches_run_head"] is True
        for artifact in run["artifacts"]:
            assert artifact["artifact_name"].endswith(run["exact_head"])
            path = REPO / artifact["zip"]["path"]
            data = path.read_bytes()
            assert "sha256:" + M.sha256(data) == artifact["api_digest"]
            assert len(data) == artifact["size_in_bytes_at_api"]
            with zipfile.ZipFile(path) as zf:
                assert sorted(zf.namelist()) == [m["name"] for m in artifact["zip"]["members"]]
                assert (M.RECEIPT_MEMBER in zf.namelist()) is artifact["validation_receipt_present"]
            zips.add(path.name)
    assert zips == {p.name for p in M.ZIP_DIR.iterdir()}
    assert len(zips) == 10


def test_receipts_keep_red_red_and_green_exact(ledger):
    receipt_files = set()
    for run in ledger["runs"]:
        state = run["classification"]["state"]
        prov = run["receipt_provenance"]
        if state == M.CANCELLED:
            continue
        assert prov["receipt_count"] == 2
        assert prov["tiers_with_receipt"] == ["extended", "full"]
        assert prov["every_receipt_commit_matches_run_head"] is True
        assert prov["every_receipt_stored_copy_matches_zip_member"] is True
        assert prov["content_tree_sha256_consistent_across_tiers"] is True
        for artifact in run["artifacts"]:
            receipt = artifact["validation_receipt"]
            path = REPO / receipt["path"]
            receipt_files.add(path.name)
            with zipfile.ZipFile(REPO / artifact["zip"]["path"]) as zf:
                raw = zf.read(M.RECEIPT_MEMBER)
            assert raw == path.read_bytes()
            stored = json.loads(raw)
            assert stored["commit"] == run["exact_head"]
            assert stored["tier"] == artifact["tier"]
            tests = receipt["tests"]
            assert tests == M.test_summary(stored)
            assert tests["passed"] + tests["failed_count"] + tests["error_count"] + tests["skipped_count"] == tests["collected"]
            if state == M.GREEN:
                assert receipt["all_steps_passed"] is True
                assert receipt["steps_not_passed"] == []
                assert tests["failed_or_errored_count"] == 0
            else:
                assert receipt["all_steps_passed"] is False
                assert "test" in receipt["steps_not_passed"]
                assert tests["failed_or_errored_count"] > 0
    assert receipt_files == {p.name for p in M.RECEIPT_DIR.iterdir()}
    assert len(receipt_files) == 6


def test_cancelled_runs_have_no_receipt_and_no_counts(ledger):
    for run in ledger["runs"]:
        if run["classification"]["state"] != M.CANCELLED:
            continue
        assert run["classification"]["receipt_count"] == 0
        assert run["classification"]["any_receipt_all_steps_passed"] is False
        assert run["receipt_provenance"]["receipt_count"] == 0
        for artifact in run["artifacts"]:
            assert artifact["validation_receipt_present"] is False
            assert artifact["validation_receipt"] is None
            assert artifact["test_counts_read_from_this_artifact"] is False
            assert not list(M.RECEIPT_DIR.glob(f"{run['run_id']}_*"))
        for job in run["jobs"]:
            assert any(step["conclusion"] == "cancelled" for step in job["steps_not_success_or_skipped"])
    document = M.DOCUMENT.read_text()
    counts = document.split("## Validation counts rendered from stored receipts")[1].split("## ")[0]
    assert "48240811599" not in counts and "48234984319" not in counts


def test_boundaries_and_consecutive_runs(ledger):
    boundaries = ledger["boundaries"]
    for key in (
        "red_runs_remain_red_evidence_about_their_exact_heads",
        "cancelled_runs_are_incomplete_neither_red_nor_green",
        "green_run_is_exact_head_evidence_only",
    ):
        assert boundaries[key] is True
    assert all(value is False for key, value in boundaries.items() if key.endswith("_evidence") or "validates" in key or key.startswith("test_counts"))
    rows = ledger["consecutive_runs"]
    assert [row["earlier_run_id"] for row in rows] == ledger["classes"]["chronological_run_order"][:-1]
    for row in rows:
        if row["earlier_head_is_ancestor_of_later_head"] is not None:
            assert row["earlier_head_is_ancestor_of_later_head"] is True
    assert ledger["source_redaction"]["holds"] is True


def test_verifier_finding_and_decision_entry_are_machine_visible(control):
    verifier = control["wave28_verifier_reading"]
    finding = verifier["nonblocking_finding_2_exact_text"]
    assert "48255326583" in finding and "48244666374" in finding
    assert "two cancelled" in finding
    assert "artifacts expire" in finding
    assert verifier["finding_2_asks_successor_to_ledger"] is True
    assert verifier["normalization"]["marker_occurrences"] == 1
    assert verifier["normalization"]["machine_home_path_occurrences"] == 0
    assert sorted(verifier["run_ids_named_anywhere_in_report"]) == sorted(ASSIGNED)
    assert control["earlier_decisions_reading"]["run_ids_named_in_decisions_before_this_entry"] == []
    assert control["own_decision_entry"] == {
        "decision": "D373",
        "present": True,
        "post_hoc_marked": True,
        "names_every_run_id": True,
    }


def test_positive_and_negative_document_controls(control, ledger):
    assert control["generated_document_positive_control"]["problems"] == []
    assert control["synthetic_successor_positive_control"]["problems"] == []
    rows = control["negative_controls"]["rows"]
    assert len(rows) == 15
    for name, row in rows.items():
        assert row["refused_for_expected_reason"] is True, name
    assert control["negative_controls"]["holds"] is True
    own = M.decision_entry(M.DECISIONS.read_text(), "D373")
    assert M.validate_successor_document(own, ledger)["problems"] == []


@pytest.mark.parametrize(
    "extra, problem",
    [
        ("Run 48244666374 completed with conclusion success.", "run_48244666374_reclassified_green"),
        ("Run 48255326583 was cancelled.", "red_run_48255326583_reclassified_cancelled"),
        ("Run 48240811599 is terminal green.", "run_48240811599_reclassified_green"),
        ("Run 48234984319 completed with conclusion failure.", "cancelled_run_48234984319_reclassified_red"),
    ],
)
def test_reclassification_is_refused_but_negated_wording_is_not(ledger, extra, problem):
    positive = M.synthetic_successor_document(ledger)
    assert M.validate_successor_document(positive, ledger)["holds"] is True
    result = M.validate_successor_document(positive + "\n" + extra + "\n", ledger)
    assert problem in result["problems"] and result["holds"] is False
    negated = positive + "\nRun 48240811599 is not terminal green and not terminal red.\n"
    assert M.validate_successor_document(negated, ledger)["holds"] is True
