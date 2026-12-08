"""Hostile audit of the wave-24 integrated head, its verifier and the smallest repairs (D328, post hoc).

    uv run python scripts/w24_verifier_integration_audit.py         # write AUDIT.json/md
    uv run python scripts/w24_verifier_integration_audit.py --check # write nothing; fail if stale

The audited object is the exact pushed wave-24 integration head
`b19087098e62f84b787a640edf77c242f09b812b`, not a claim that this later worker
head is validated. The external integration and verifier reports are committed
here only as privacy-normalized evidence copies; machine home paths and
e-mail-shaped strings are replaced. The artifact independently recomputes the
repository facts it can recompute, makes the report/mapping defects machine
visible, and checks whether the three smallest blocking repairs are present.

No episode, world, model, provider, network, container, owner decision, human
adjudication, upload, tag, publication, arXiv action or pull request is part of
this script. It edits no frozen file or sealed result input.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D328"
LANE = "adversarial-w24-verifier-integration-audit"
AUDITED_HEAD = "b19087098e62f84b787a640edf77c242f09b812b"
WAVE23_HEAD = "811a912bd6594648034bf5be738e4c2973ff6bb4"
BRANCH = "hillclimb/w24-integrated-malha"
RED_RUN_ID = 48014244814
SCHEMA = "malha-w24-verifier-integration-audit/1"
OUT_DIR = ROOT / "results" / "audit" / "w24_verifier_integration"
RECORD = OUT_DIR / "AUDIT.json"
DOC = OUT_DIR / "AUDIT.md"
SOURCE_DIR = OUT_DIR / "sources"
W24_INTEGRATION = SOURCE_DIR / "w24_integration.normalized.md"
W24_VERIFIER = SOURCE_DIR / "w24_verifier.normalized.md"
W23_VERIFIER = ROOT / "results" / "integration_report_traceability" / "sources" / "w23_verifier.normalized.md"
RECEIPT_EXTENDED = SOURCE_DIR / "validation_receipt_extended.json"
RECEIPT_FULL = SOURCE_DIR / "validation_receipt_full.json"
TRACE_SCRIPT = ROOT / "scripts" / "integration_report_traceability.py"
EXPORT_SCRIPT = ROOT / "results" / "ci" / "final_head_export.py"
PROOF_SCRIPT = ROOT / "scripts" / "thirdparty_execution_proof.py"
RED_BUNDLE = "results/ci/final_head_local/811a912bd6594648034bf5be738e4c2973ff6bb4/33991a48f14a3769.json"
REHEARSAL = ROOT / "results" / "ci" / "final_head_local" / "REHEARSAL.json"
READINESS = ROOT / "results" / "repro" / "thirdparty_readiness_w21" / "THIRD_PARTY_REPLICATION_READINESS.json"
PROOF = ROOT / "results" / "repro" / "thirdparty_execution_proof" / "THIRD_PARTY_EXECUTION_PROOF.json"
HOSTED_BINDING = ROOT / "results" / "repro" / "pool_env" / "hosted_container_w24_sample" / "HOSTED_CONTAINER_BINDING.json"
EXPECTED_FAILURES = (
    "tests/test_final_head_export.py::test_the_committed_store_holds_and_its_rehearsal_is_about_it",
    "tests/test_thirdparty_execution_proof.py::test_check_cli_is_offline_green",
    "tests/test_thirdparty_execution_proof.py::test_committed_proof_contract_is_deterministic_and_never_execution_evidence",
    "tests/test_thirdparty_execution_proof.py::test_stale_or_overclaiming_committed_artifact_is_rejected",
    "tests/test_v22_missing_cells_quota.py::test_wait_within_the_bound_sleeps_once_until_the_later_bound_then_asks_once",
)
EXPECTED_RECEIPT_FILES = {
    "extended": RECEIPT_EXTENDED,
    "full": RECEIPT_FULL,
}
FROZEN_PATHSPEC = (
    "src",
    "taxonomy.json",
    "CONTRACTS.md",
    "AGENTS.md",
    ":(glob)PRE-REGISTRATION*.md",
    "results/v2",
    "results/v22",
)
EMAIL = re.compile(r"(?<![A-Za-z0-9._%+\-/])[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}\b")
HOME_PATH = re.compile(r"(?:/Users/|/home/|[A-Za-z]:\\?Users\\?)[A-Za-z0-9._\-]+")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path: Path) -> str:
    return path.read_text()


def git_text(*args: str) -> str:
    p = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=False)
    if p.returncode:
        raise RuntimeError(f"git {' '.join(args)}: {p.stderr.strip()}")
    return p.stdout


def load_module(path: Path, key: str):
    spec = importlib.util.spec_from_file_location(key, path)
    if spec is None or spec.loader is None:
        raise ImportError(str(path))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


def decision_entry(number: str) -> str:
    text = read(ROOT / "docs" / "DECISIONS.md")
    m = re.search(rf"^## {re.escape(number)}\b.*?(?=^## D\d+\b|\Z)", text,
                  re.MULTILINE | re.DOTALL)
    return m.group(0) if m else ""


def source_rows() -> dict:
    rows = {}
    for name, path in {
        "wave24_integration_report_normalized_copy": W24_INTEGRATION,
        "wave24_verifier_report_normalized_copy": W24_VERIFIER,
        "wave23_verifier_report_normalized_copy": W23_VERIFIER,
        "wave24_extended_validation_receipt_exact_copy": RECEIPT_EXTENDED,
        "wave24_full_validation_receipt_exact_copy": RECEIPT_FULL,
    }.items():
        text = read(path)
        rows[name] = {
            "path": str(path.relative_to(ROOT)),
            "sha256": sha256_file(path),
            "lines": len(text.splitlines()),
            "email_shape_count": len(EMAIL.findall(text)),
            "machine_home_path_count": len(HOME_PATH.findall(text)),
        }
    return rows


def mapping_correction_rows(verifier_text: str) -> list[dict]:
    """The wave-24 verifier's own corrected wave-23 finding disposition table."""
    tr = load_module(TRACE_SCRIPT, "_malha_w24audit_trace")
    section = tr.heading_section(verifier_text, "wave-23 numbered nonblocking findings: actual disposition")
    rows = []
    for cells in tr.markdown_table_rows(section):
        if len(cells) >= 4:
            rows.append({
                "number": int(cells[0]),
                "wave23_finding": cells[1],
                "independently_verified_wave24_state": cells[2],
                "verifier_reading": cells[3],
            })
    return rows


def report_audit() -> dict:
    tr = load_module(TRACE_SCRIPT, "_malha_w24audit_trace_validate")
    integration = read(W24_INTEGRATION)
    verifier = read(W24_VERIFIER)
    w23_verifier = read(W23_VERIFIER)
    validation = tr.validate_integration_report(integration, w23_verifier)
    count_m = re.search(r"append_only_gate\.py gate\s*\n# exit 0: [^;]+; (\d+) commits descending", integration)
    reported_count = int(count_m.group(1)) if count_m else None
    actual_count = int(git_text("rev-list", "--count", f"{WAVE23_HEAD}..{AUDITED_HEAD}").strip())
    correction = mapping_correction_rows(verifier)
    return {
        "d324_validator_against_wave24_integration_report": validation,
        "corrected_mapping_rows_from_wave24_verifier": correction,
        "corrected_mapping_row_count": len(correction),
        "integration_report_append_only_output": {
            "reported_commits_descending": reported_count,
            "recomputed_commits_descending": actual_count,
            "reported_count_is_wrong": reported_count != actual_count,
            "wave24_verifier_mentions_the_wrong_reported_count": "28 commits descending" in verifier,
            "verifier_omission_visible": reported_count != actual_count and "28 commits descending" not in verifier,
        },
        "integration_report_uses_stale_3140_test_count_wording": "3,140-test" in integration,
        "integration_report_terminal_validation_disclosure_was_conservative":
            "not yet available and is not claimed" in integration,
    }


def accepted_checkpoint_overlap_audit() -> dict:
    """Recomputable evidence behind the integration report's overlap qualification.

    The machine does not judge epistemic independence. It does check that every
    accepted checkpoint commit is present, that none moved the scientific source
    or sealed result inputs, and that the worker diffs share evidence-control
    surfaces rather than forming ten unrelated measurements.
    """
    integration = read(W24_INTEGRATION)
    pat = re.compile(r"^\| (\d+) \| `([^`]+)` at `([0-9a-f]{40})` \| (D\d+(?:-D\d+)?) \|",
                     re.MULTILINE)
    rows = []
    lane_files = {}
    for number, lane, commit, decisions in pat.findall(integration):
        merge_base = git_text("merge-base", WAVE23_HEAD, commit).strip()
        files = sorted(x for x in git_text("diff", "--name-only", WAVE23_HEAD, commit).splitlines() if x)
        scientific = [p for p in files if p == "taxonomy.json"
                      or p.startswith(("src/", "results/v2/", "results/v22/"))]
        lane_files[number] = files
        rows.append({
            "number": int(number),
            "lane": lane,
            "commit": commit,
            "decisions": decisions,
            "commit_present": bool(git_text("cat-file", "-t", commit).strip() == "commit"),
            "merge_base_is_wave23_head": merge_base == WAVE23_HEAD,
            "files_changed_count": len(files),
            "files_changed": files,
            "scientific_source_or_sealed_result_paths_changed": scientific,
            "evidence_engineering_or_posthoc_paths_only": not scientific,
        })
    shared = []
    paths = sorted({p for files in lane_files.values() for p in files} - {"docs/DECISIONS.md"})
    for path in paths:
        nums = [int(n) for n, files in sorted(lane_files.items(), key=lambda kv: int(kv[0])) if path in files]
        if len(nums) > 1:
            shared.append({"path": path, "checkpoint_numbers": nums})
    return {
        "accepted_checkpoint_rows": rows,
        "accepted_checkpoint_row_count": len(rows),
        "no_branch_was_rejected_is_disclosed": "No branch was rejected." in integration,
        "integration_report_explicitly_admits_overlap":
            "overlapping evidence-engineering and\npost-hoc analysis work, not ten independent scientific measurements"
            in integration,
        "shared_evidence_control_paths_excluding_decision_log": shared,
        "shared_evidence_control_path_count": len(shared),
        "all_accepted_commits_present": bool(rows) and all(r["commit_present"] for r in rows),
        "all_accepted_commits_merge_at_wave23_head": bool(rows) and all(r["merge_base_is_wave23_head"] for r in rows),
        "no_accepted_checkpoint_moved_scientific_source_or_sealed_results":
            bool(rows) and all(not r["scientific_source_or_sealed_result_paths_changed"] for r in rows),
        "machine_assessment_boundary":
            "shared infrastructure-only diffs corroborate the overlap qualification; the machine does not prove epistemic independence or dependence",
    }


def scope_audit() -> dict:
    base = git_text("merge-base", WAVE23_HEAD, AUDITED_HEAD).strip()
    merges = int(git_text("rev-list", "--count", "--min-parents=2", f"{WAVE23_HEAD}..{AUDITED_HEAD}").strip())
    commits = int(git_text("rev-list", "--count", f"{WAVE23_HEAD}..{AUDITED_HEAD}").strip())
    frozen = sorted(x for x in git_text(
        "diff", "--name-only", WAVE23_HEAD, AUDITED_HEAD, "--", *FROZEN_PATHSPEC).splitlines() if x)
    decisions_numstat = git_text("diff", "--numstat", WAVE23_HEAD, AUDITED_HEAD, "--", "docs/DECISIONS.md").strip()
    added = deleted = 0
    if decisions_numstat:
        a, d, _ = decisions_numstat.split(None, 2)
        added, deleted = int(a), int(d)
    return {
        "audited_head": AUDITED_HEAD,
        "audited_branch": BRANCH,
        "wave23_base": WAVE23_HEAD,
        "merge_base_is_exactly_wave23_head": base == WAVE23_HEAD,
        "range_commits": commits,
        "range_merge_commits": merges,
        "frozen_or_sealed_paths_changed_in_wave24_range": frozen,
        "readme_changed_in_wave24_range": sorted(x for x in git_text(
            "diff", "--name-only", WAVE23_HEAD, AUDITED_HEAD, "--", "README.md").splitlines() if x),
        "decision_log_added_lines_in_range": added,
        "decision_log_deleted_lines_in_range": deleted,
        "decision_log_append_only_in_range": deleted == 0,
    }


def receipt_node_id(name: str) -> str:
    """The pytest CLI spelling of a receipt's dotted module node id."""
    module, sep, rest = name.partition("::")
    if not module.startswith("tests."):
        return name
    return "tests/" + module.removeprefix("tests.").replace(".", "/") + ".py" + sep + rest


def red_evidence_audit() -> dict:
    verifier = read(W24_VERIFIER)
    content_m = re.search(r"content-tree hash `([0-9a-f]{64})`", verifier)
    verifier_content_tree = content_m.group(1) if content_m else None
    receipts = []
    for tier, path in EXPECTED_RECEIPT_FILES.items():
        data = path.read_bytes()
        receipt = json.loads(data)
        test_step = next((s for s in receipt.get("steps", []) if s.get("step") == "test"), {})
        tests = test_step.get("tests") or {}
        hash_m = re.search(
            rf"{re.escape(tier)}-tier artifact[^\n]*?inner receipt SHA-256 `([0-9a-f]{{64}})`",
            verifier,
        )
        verifier_hash = hash_m.group(1) if hash_m else None
        actual_hash = hashlib.sha256(data).hexdigest()
        receipts.append({
            "tier": tier,
            "path": str(path.relative_to(ROOT)),
            "sha256": actual_hash,
            "verifier_reported_inner_receipt_sha256": verifier_hash,
            "hash_matches_verifier_report": actual_hash == verifier_hash,
            "commit": receipt.get("commit"),
            "commit_is_audited_head": receipt.get("commit") == AUDITED_HEAD,
            "content_tree_sha256": receipt.get("content_tree_sha256"),
            "content_tree_matches_verifier_report": receipt.get("content_tree_sha256") == verifier_content_tree,
            "failing_tests": receipt.get("failing_tests"),
            "failing_tests_as_pytest_cli_nodes": [receipt_node_id(x) for x in receipt.get("failing_tests") or []],
            "failing_tests_are_exactly_the_verifier_five":
                [receipt_node_id(x) for x in receipt.get("failing_tests") or []] == list(EXPECTED_FAILURES),
            "test_counts": {
                "collected": tests.get("collected"),
                "passed": tests.get("passed"),
                "failed": len(tests.get("failed") or []),
                "errors": len(tests.get("errors") or []),
                "skipped": len(tests.get("skipped") or []),
            },
            "steps_not_passed": receipt.get("steps_not_passed"),
            "tree_clean_before_and_after": receipt.get("tree_clean_before") is True
                and receipt.get("tree_clean_after") is True,
        })
    return {
        "hosted_run_id": RED_RUN_ID,
        "run_id_present_in_verifier": str(RED_RUN_ID) in verifier,
        "audited_head_present_in_verifier": AUDITED_HEAD in verifier,
        "all_five_exact_failures_present_in_verifier": all(x in verifier for x in EXPECTED_FAILURES),
        "expected_failures": list(EXPECTED_FAILURES),
        "verifier_states_all_five_reproduced": "5 failed" in verifier and "reran exactly the five" in verifier,
        "exact_receipt_copies": receipts,
        "exact_receipts_corroborate_terminal_red_evidence": bool(receipts) and all(
            r["hash_matches_verifier_report"] and r["commit_is_audited_head"]
            and r["content_tree_matches_verifier_report"]
            and r["failing_tests_are_exactly_the_verifier_five"]
            and r["tree_clean_before_and_after"]
            and r["test_counts"]["failed"] == len(EXPECTED_FAILURES)
            and "test" in (r["steps_not_passed"] or [])
            and "lane_check_tier" in (r["steps_not_passed"] or [])
            for r in receipts),
        "terminal_red_wave24_run_has_no_final_head_export_bundle_in_this_tree": not any(
            AUDITED_HEAD in p for p in git_text("ls-files", "results/ci/final_head_local").splitlines()),
    }


def correction_audit() -> dict:
    proof_mod = load_module(PROOF_SCRIPT, "_malha_w24audit_thirdparty_proof")
    export_mod = load_module(EXPORT_SCRIPT, "_malha_w24audit_final_head_export")
    proof = json.loads(read(PROOF))
    readiness_hash = sha256_file(READINESS)
    rehearsal = json.loads(read(REHEARSAL))
    files = [p for p in export_mod.stored_files() if export_mod.BUNDLE_PATH.match(p)]
    red_rec = next((r for r in rehearsal["bundles"] if r["bundle"] == RED_BUNDLE), None)
    negative = {"control_present": False}
    if red_rec:
        bundle = json.loads(read(ROOT / RED_BUNDLE))
        parent = git_text("rev-parse", f"{WAVE23_HEAD}^").strip()
        for name, mutated in export_mod._mutations(bundle, parent):
            if name.startswith("a hosted row is green in every verdict input"):
                res = export_mod.verify(export_mod._dump(mutated), ROOT)
                negative = {
                    "control_present": True,
                    "control": name,
                    "exit": export_mod.exit_of(res),
                    "expected_exit": export_mod.REFUSED,
                    "refused_as_expected": export_mod.exit_of(res) == export_mod.REFUSED,
                    "first_problem": (res["problems"] or [None])[0],
                    "committed_rehearsal_control_as_expected": any(
                        c["control"] == name and c["as_expected"] for c in red_rec["import_controls"]),
                }
                break
    missing_src = read(ROOT / "scripts" / "v22_missing_cells.py")
    missing_test = read(ROOT / "tests" / "test_v22_missing_cells_quota.py")
    return {
        "thirdparty_execution_proof": {
            "artifact_problems": proof_mod.artifact_problems(),
            "committed_readiness_sha256": (proof.get("readiness_packet") or {}).get("sha256"),
            "recomputed_readiness_sha256": readiness_hash,
            "hash_binding_current": (proof.get("readiness_packet") or {}).get("sha256") == readiness_hash,
        },
        "final_head_export_rehearsal": {
            "sha256": sha256_file(REHEARSAL),
            "all_as_expected": rehearsal.get("all_as_expected"),
            "bundle_list_matches_store": [r["bundle"] for r in rehearsal.get("bundles", [])] == files,
            "red_wave23_bundle_present": red_rec is not None,
            "red_wave23_bundle_all_as_expected": bool(red_rec and red_rec.get("all_as_expected")),
            "hosted_red_negative_control": negative,
        },
        "missing_cells_clock_isolation": {
            "journal_accepts_caller_clock": "def journal(row: dict, ts_epoch: float | None = None)" in missing_src,
            "window_probe_uses_invocation_clock": "ts_epoch=clock()" in missing_src,
            "regression_test_pins_logical_probe_timestamp":
                'row["ts_utc"] == "2026-12-07T00:01:00Z"' in missing_test,
        },
        "lane_tier_consequence": lane_tier_consequence_state(),
    }


def lane_tier_consequence_state() -> dict:
    """Machine-visible lane-tier consequence of changing the export entry program."""
    lane_mod = load_module(ROOT / "scripts" / "lane_check_tier.py", "w24_lane_check_tier")
    rows = {r["target"]: r for r in lane_mod.TABLE}
    probe = json.loads(read(ROOT / "results" / "lane_check_tier" / "PROBE.json"))
    probe_rows = {r["target"]: r for r in probe.get("targets", [])}
    program = str(EXPORT_SCRIPT.relative_to(ROOT))
    current_blob = git_text("hash-object", "--", program).strip()
    audited_blob = git_text("rev-parse", f"{AUDITED_HEAD}:{program}").strip()
    local_probe = probe_rows.get("final-head-local-check") or {}
    justification = lane_mod.WORKER_JUSTIFICATIONS.get("final-head-export-rehearsal-check") or {}
    coverage = json.loads(read(ROOT / "results" / "lane_check_tier" / "COVERAGE.json"))
    doc = read(ROOT / "docs" / "LANE_CHECK_TIER.md")
    return {
        "entry_program_blob_differs_from_audited_head": current_blob != audited_blob,
        "final_head_local_check_placement": rows["final-head-local-check"]["placement"],
        "final_head_local_check_suite_test": rows["final-head-local-check"].get("test"),
        "final_head_export_rehearsal_check_placement": rows["final-head-export-rehearsal-check"]["placement"],
        "final_head_export_rehearsal_check_worker_justification": justification,
        "local_check_probe_names_current_program_blob":
            (local_probe.get("program_blobs") or {}).get(program) == current_blob,
        "coverage_is_derived_from_the_same_table": coverage.get("targets") == len(lane_mod.TABLE),
        "lane_doc_records_covered_strong_check":
            "`final-head-export-rehearsal-check` (covered_strong_check, covered by `final-head-local-check`)" in doc,
    }


def claim_boundary_audit() -> dict:
    hosted_mod = load_module(ROOT / "scripts" / "hosted_container_push_execution.py",
                             "_malha_w24audit_hosted_container")
    binding = json.loads(read(HOSTED_BINDING))
    counts = binding.get("counts_as") or {}
    boundary = binding.get("evidence_boundary") or {}
    expected_false = ("full_pool_reproduction", "independent_operator_execution",
                      "third_party_execution", "evidence_for_later_commits")
    expected_true = ("exact_receipt_commit_sample_container_reproduction",
                     "github_hosted_container_execution",
                     "one_machine_other_than_the_prior_shared_vm_execution")
    d326 = decision_entry("D326")
    return {
        "hosted_container_artifact_problems": hosted_mod.artifact_problems(),
        "hosted_container_counts_as": counts,
        "hosted_container_boundary": boundary,
        "hosted_container_claims_remain_bounded": all(counts.get(k) is False for k in expected_false)
            and all(counts.get(k) is True for k in expected_true)
            and boundary.get("sample_is_not_full_pool") is True
            and boundary.get("github_hosted_is_not_third_party") is True,
        "d326_explicitly_admits_checkpoint_overlap": "overlap" in d326.lower()
            and "not ten independent scientific measurements" in d326,
        "owning_d327_entry_present": bool(decision_entry("D328")),
    }


def guards(h: dict) -> list[dict]:
    report = h["integration_report_accuracy"]
    validation = report["d324_validator_against_wave24_integration_report"]
    corrections = h["smallest_repair_state"]
    hosted = corrections["final_head_export_rehearsal"]["hosted_red_negative_control"]
    lane_tier = corrections["lane_tier_consequence"]
    overlap = h["accepted_checkpoint_overlap"]
    rows = [
        ("exact_red_evidence_is_visible",
         h["red_exact_head_evidence"]["run_id_present_in_verifier"]
         and h["red_exact_head_evidence"]["all_five_exact_failures_present_in_verifier"]
         and h["red_exact_head_evidence"]["exact_receipts_corroborate_terminal_red_evidence"],
         "the verifier copy names the terminal red run and both exact receipt copies corroborate the five failures"),
        ("frozen_and_append_only_scope_verified",
         h["scope"]["frozen_or_sealed_paths_changed_in_wave24_range"] == []
         and h["scope"]["decision_log_append_only_in_range"] is True,
         "the recomputed wave-24 range moves no frozen/sealed path and only appends decisions"),
        ("integration_mapping_defect_is_machine_visible",
         validation["holds"] is False
         and validation["unknown_finding_numbers"] == [11]
         and "numbered_nonblocking_mapping_lacks_prior_finding_column" in validation["problems"],
         "the enhanced D324 validator now refuses the state-only/misnumbered wave-24 mapping"),
        ("correct_mapping_is_available_from_verifier",
         report["corrected_mapping_row_count"] == 10,
         "the corrected disposition table maps exactly the ten wave-23 nonblocking findings"),
        ("verifier_count_omission_is_visible",
         report["integration_report_append_only_output"]["verifier_omission_visible"] is True,
         "the integration report's 28-commit gate transcription is wrong; the verifier did not mention it"),
        ("accepted_checkpoint_overlap_is_independently_visible",
         overlap["accepted_checkpoint_row_count"] == 10
         and overlap["all_accepted_commits_present"] is True
         and overlap["all_accepted_commits_merge_at_wave23_head"] is True
         and overlap["no_accepted_checkpoint_moved_scientific_source_or_sealed_results"] is True
         and overlap["shared_evidence_control_path_count"] > 0
         and overlap["integration_report_explicitly_admits_overlap"] is True
         and overlap["no_branch_was_rejected_is_disclosed"] is True,
         "the accepted lanes are recomputable infrastructure/posthoc commits with shared evidence-control surfaces, corroborating the no-independent-measurements qualification"),
        ("thirdparty_proof_cascade_current",
         corrections["thirdparty_execution_proof"]["artifact_problems"] == []
         and corrections["thirdparty_execution_proof"]["hash_binding_current"] is True,
         "the execution-proof artifact embeds the actual readiness-file hash and byte-compares clean"),
        ("export_rehearsal_and_hosted_red_control_current",
         corrections["final_head_export_rehearsal"]["all_as_expected"] is True
         and corrections["final_head_export_rehearsal"]["bundle_list_matches_store"] is True
         and corrections["final_head_export_rehearsal"]["red_wave23_bundle_all_as_expected"] is True
         and hosted.get("refused_as_expected") is True,
         "the regenerated rehearsal covers all eight bundles and the red hosted negative control really refuses"),
        ("missing_cells_clock_isolated",
         all(corrections["missing_cells_clock_isolation"].values()),
         "the journalled window probe uses the injected invocation clock rather than wall time"),
        ("lane_tier_consequence_is_explicit_and_current",
         lane_tier["entry_program_blob_differs_from_audited_head"] is True
         and lane_tier["final_head_local_check_placement"] == "suite"
         and lane_tier["final_head_export_rehearsal_check_placement"] == "worker_only"
         and lane_tier["final_head_export_rehearsal_check_worker_justification"].get("kind")
             == "covered_strong_check"
         and lane_tier["final_head_export_rehearsal_check_worker_justification"].get("covered_by")
             == "final-head-local-check"
         and lane_tier["local_check_probe_names_current_program_blob"] is True
         and lane_tier["coverage_is_derived_from_the_same_table"] is True
         and lane_tier["lane_doc_records_covered_strong_check"] is True,
         "superseded closed-head experiment bytes are not reused; suite coverage and the covered strong check are explicit"),
        ("container_and_checkpoint_claims_remain_bounded",
         h["claim_boundaries"]["hosted_container_artifact_problems"] == []
         and h["claim_boundaries"]["hosted_container_claims_remain_bounded"] is True
         and h["claim_boundaries"]["d326_explicitly_admits_checkpoint_overlap"] is True
         and h["claim_boundaries"]["owning_d327_entry_present"] is True,
         "sample container evidence is not upgraded, checkpoint overlap remains explicit, and D328 owns this audit"),
        ("normalized_sources_have_no_email_or_machine_home_shapes",
         all(row["email_shape_count"] == 0 and row["machine_home_path_count"] == 0
             for row in h["sources"].values()),
         "the committed report copies do not reintroduce privacy-shaped strings"),
    ]
    return [{"id": rid, "holds": bool(ok), "what": what} for rid, ok, what in rows]


def build() -> dict:
    h = {
        "schema": SCHEMA,
        "decision": DECISION,
        "lane": LANE,
        "status": "post_hoc_hostile_audit_with_smallest_corrections",
        "what": "hostile audit of wave-24 integration/verifier evidence and the smallest repairs to its three blocking defects",
        "audit_boundary": {
            "audited_object_is_exact_wave24_head_not_validation_of_this_worker_head": True,
            "episode_run": False,
            "world_built": False,
            "model_or_provider_called": False,
            "network_contacted": False,
            "container_started": False,
            "owner_decision_made": False,
            "external_report_edited_in_place": False,
            "frozen_file_or_sealed_input_edited": False,
        },
        "sources": source_rows(),
        "scope": scope_audit(),
        "red_exact_head_evidence": red_evidence_audit(),
        "integration_report_accuracy": report_audit(),
        "accepted_checkpoint_overlap": accepted_checkpoint_overlap_audit(),
        "smallest_repair_state": correction_audit(),
        "claim_boundaries": claim_boundary_audit(),
        "remaining_boundaries": [
            "the terminal red wave-24 hosted run is visible in the normalized verifier evidence but is not yet archived as a final-head export bundle in this tree",
            "no exact later head is validated by this artifact",
            "full-pool hosted, third-party, independent-operator, arbitrary-machine and exact wave-23/24 container reproduction remain absent",
            "owner decisions, attestations, human adjudication, release closure, upload, publication and arXiv submission remain open",
        ],
    }
    h["guards"] = guards(h)
    return h


def bullet_rows(rows: list[dict]) -> list[str]:
    return [f"- `{r['id']}`: **{'holds' if r['holds'] else 'FAILS'}** — {r['what']}" for r in rows]


def render(h: dict) -> str:
    val = h["integration_report_accuracy"]["d324_validator_against_wave24_integration_report"]
    count = h["integration_report_accuracy"]["integration_report_append_only_output"]
    overlap = h["accepted_checkpoint_overlap"]
    lines = [
        "# Wave-24 verifier/integration hostile audit",
        "",
        "Generated by `scripts/w24_verifier_integration_audit.py`; do not edit by hand.",
        "",
        f"Audited head: `{AUDITED_HEAD}` on `{BRANCH}`. This artifact is post hoc evidence hygiene, not validation of the later worker head.",
        "",
        "## Findings made machine-visible",
        "",
        f"- Exact hosted run `{RED_RUN_ID}` is terminal red evidence; all five verifier-named failures are present in the normalized report and corroborated by both exact receipt copies: `{h['red_exact_head_evidence']['exact_receipts_corroborate_terminal_red_evidence']}`.",
        f"- The D324 validator now parses the wave-24 mapping heading and refuses it for `{val['problems']}`; unknown rows `{val['unknown_finding_numbers']}` and prior-finding column present `{val['mapping_has_prior_finding_column']}`.",
        f"- The integration report transcribed `{count['reported_commits_descending']}` commits descending in the append-only gate output, while recomputation gives `{count['recomputed_commits_descending']}`. The wave-24 verifier did not mention that narrower reporting error.",
        f"- The wave-24 verifier's own corrected table supplies `{h['integration_report_accuracy']['corrected_mapping_row_count']}` wave-23 finding rows; those rows are embedded in `AUDIT.json` for the successor integration report.",
        f"- Accepted-checkpoint overlap is recomputed rather than merely trusted: `{overlap['accepted_checkpoint_row_count']}` rows, shared evidence-control paths `{overlap['shared_evidence_control_path_count']}`, scientific/sealed paths moved `{sum(len(r['scientific_source_or_sealed_result_paths_changed']) for r in overlap['accepted_checkpoint_rows'])}`.",
        "",
        "## Smallest corrections now present",
        "",
        f"- Third-party execution proof problems: `{h['smallest_repair_state']['thirdparty_execution_proof']['artifact_problems']}`; readiness hash binding current: `{h['smallest_repair_state']['thirdparty_execution_proof']['hash_binding_current']}`.",
        f"- Final-head rehearsal covers the committed store and is all-as-expected: `{h['smallest_repair_state']['final_head_export_rehearsal']['all_as_expected']}`.",
        f"- Hosted-red negative control first refusal: `{h['smallest_repair_state']['final_head_export_rehearsal']['hosted_red_negative_control'].get('first_problem')}`.",
        f"- Missing-cells clock isolation controls: `{h['smallest_repair_state']['missing_cells_clock_isolation']}`.",
        f"- Lane-tier consequence: `{h['smallest_repair_state']['lane_tier_consequence']}`.",
        "",
        "## Guards",
        "",
        *bullet_rows(h["guards"]),
        "",
        "## Boundary",
        "",
        "This audit does not make the audited head green, does not validate this worker head, does not archive the wave-24 hosted red run as a final-head export bundle, and does not close reproduction, release, owner, adjudication, publication or wave-17 debt. The two validation receipts are exact audit evidence copies, not a canonical final-head export bundle and not green evidence. Full-pool hosted, third-party, independent-operator, arbitrary-machine and exact wave-23/24 container evidence remain absent. The normalized report copies replace machine home paths and e-mail-shaped strings only.",
    ]
    return "\n".join(lines) + "\n"


def outputs() -> dict[Path, str]:
    h = build()
    bad = [g["id"] for g in h["guards"] if not g["holds"]]
    if bad:
        raise SystemExit("w24 verifier/integration audit guard failure: " + ", ".join(bad))
    return {RECORD: json.dumps(h, indent=1, sort_keys=True) + "\n", DOC: render(h)}


def main() -> int:
    check = "--check" in sys.argv[1:]
    outs = outputs()
    if check:
        stale = [str(p.relative_to(ROOT)) for p, text in outs.items()
                 if not p.exists() or p.read_text() != text]
        if stale:
            print("stale: " + ", ".join(stale), file=sys.stderr)
            return 1
        print("w24 verifier/integration audit: committed outputs are current")
        return 0
    for path, text in outs.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        print(f"wrote {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
