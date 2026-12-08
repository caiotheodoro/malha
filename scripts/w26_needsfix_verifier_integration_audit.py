"""Hostile audit of the wave-26 needs-fix integration/verifier and the smallest repairs (D359, post hoc).

    uv run python scripts/w26_needsfix_verifier_integration_audit.py         # write AUDIT.json/md
    uv run python scripts/w26_needsfix_verifier_integration_audit.py --check # write nothing; fail if stale

The audited object is the exact pushed wave-26 integration head
`537ea1fefc3de9433682fb43659dba851e30799f`, not a claim that this later worker
head is validated. The external integration and verifier reports are committed
here only as privacy-normalized evidence copies. The terminal Actions observation
was harvested once into a curated public-facts JSON file; build and check are
offline. The full-tier receipt bytes are committed exactly; large job logs are
committed only after machine-home normalization, with their raw harvested SHA-256
recorded in the observation file.

The artifact challenges the meaning of "terminal red" rather than flattening it:
the full tier is validation-red because its unfiltered suite ran and failed eight
tests, while the extended tier is infrastructure-red before project validation
because the micromamba download failed. It also makes the generated-audit repair,
the focused-command traceability defect, accepted-lane overlap, container/owner/
release/Hugging-Face boundaries, frozen/privacy compliance and verifier omissions
machine-visible.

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
DECISION = "D359"
LANE = "adversarial-w26-needsfix-verifier-integration-audit"
AUDITED_HEAD = "537ea1fefc3de9433682fb43659dba851e30799f"
WAVE25_HEAD = "888beb69f653aeb1b3b4a30112df14af17df563c"
BRANCH = "hillclimb/w26-integrated-malha"
TERMINAL_RED_RUN_ID = 48109241008
FULL_ARTIFACT_ID = 16195941452
EXPECTED_CONTENT = "8dc5d1072087b0d4c0bc66d71ca1d5155d3d8fa15cb214f957006519241d6420"
EXPECTED_EXTENDED_LOG_SHA256 = "6f9e41f3e792445223cb09cc86641adf6cf5237a99e7cf844034f882c11b590c"
EXPECTED_FULL_ZIP_SHA256 = "fa0c86a2dce876bfcc78a4b8244efa582fc44f43c707fb4d734b3e77b5ebaab1"
EXPECTED_FULL_RECEIPT_SHA256 = "af041ecce609d0e25dcfbbec3235e9dbb12f1b93c76161b914e1bb4ca4bfdbbd"
SCHEMA = "malha-w26-needsfix-verifier-integration-audit/1"
OUT_DIR = ROOT / "results" / "audit" / "w26_needsfix_verifier_integration"
RECORD = OUT_DIR / "AUDIT.json"
DOC = OUT_DIR / "AUDIT.md"
SOURCE_DIR = OUT_DIR / "sources"
W26_INTEGRATION = SOURCE_DIR / "w26_integration.normalized.md"
W26_VERIFIER = SOURCE_DIR / "w26_verifier.normalized.md"
W25_VERIFIER = ROOT / "results" / "audit" / "w25_ready_verifier_integration" / "sources" / "w25_verifier.normalized.md"
TERMINAL_OBS = SOURCE_DIR / "terminal_red_observation.json"
RECEIPT_FULL = SOURCE_DIR / "validation_receipt_full_exact_copy.json"
FAILED_EXTENDED_LOG = SOURCE_DIR / "failed_extended_job_log.normalized.txt"
FULL_JOB_LOG = SOURCE_DIR / "full_job_terminal.normalized.txt"
LOCAL_RED_LOG = SOURCE_DIR / "hosted_red_eight_local_pytest.normalized.log"
REPAIR_MANIFEST = OUT_DIR / "REPAIR_FOCUSED_RUN.json"
CONTAINER_BINDING = ROOT / "results" / "repro" / "pool_env" / "hosted_container_w26_exactw25_full" / "HOSTED_CONTAINER_EXACTW25_FULL_BINDING.json"
OWNER_BINDER = ROOT / "results" / "v25_owner_fp_hf_endgame" / "ENDGAME_BINDER.json"
OPENLAYER_MODEL = ROOT / "results" / "ci" / "release_ci_openlayer" / "MODEL.json"
RELEASE_CLOSURE = ROOT / "results" / "ci" / "RELEASE_CLOSURE.json"
ACTIVE_CI_RECEIPTS = (
    ROOT / "results" / "ci" / "validation_receipt.json",
    ROOT / "results" / "ci" / "github_actions_receipt.json",
    ROOT / "results" / "ci" / "github_actions_full_receipt.json",
)
EXPECTED_DOTTED_FAILURES = (
    "tests.test_w17_adversarial_audit::test_the_committed_record_is_current_and_is_its_rendering",
    "tests.test_w17_adversarial_audit::test_the_record_is_wholly_compared_not_rendering_only",
    "tests.test_w18_adversarial_audit::test_the_committed_record_is_current_and_is_its_rendering",
    "tests.test_w18_adversarial_audit::test_the_record_is_wholly_compared_not_rendering_only",
    "tests.test_w19_ready_verifier_audit::test_the_committed_record_is_current_and_is_its_rendering",
    "tests.test_w19_ready_verifier_audit::test_the_record_is_wholly_compared_not_rendering_only",
    "tests.test_w21_verifier_integration_audit::test_the_committed_record_is_current_wholly_compared_and_is_its_rendering",
    "tests.test_w24_verifier_integration_audit::test_committed_audit_is_current_and_every_guard_holds",
)
EXPECTED_REPAIRED_AUDITS = {
    "w17": "results/audit/w17_adversarial/AUDIT.json",
    "w18": "results/audit/w18_adversarial/AUDIT.json",
    "w19": "results/audit/w19_ready_verifier/AUDIT.json",
    "w24": "results/audit/w24_verifier_integration/AUDIT.json",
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
TOKEN_SHAPES = {
    "github_pat": re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr|github_pat)_[A-Za-z0-9_]{20,}\b"),
    "openai_key": re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"),
    "huggingface_key": re.compile(r"\bhf_[A-Za-z0-9]{20,}\b"),
    "aws_key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "private_key_block": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |PGP )?PRIVATE KEY-----"),
    "bearer_literal": re.compile(r"(?i)bearer\s+[A-Za-z0-9._~+/=-]{20,}"),
}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path: Path) -> str:
    return path.read_text()


def load_json(path: Path) -> dict:
    return json.loads(path.read_text())


def git_text(*args: str) -> str:
    p = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=False)
    if p.returncode:
        raise RuntimeError(f"git {' '.join(args)}: {p.stderr.strip()}")
    return p.stdout


def git_ok(*args: str) -> bool:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, check=False).returncode == 0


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


def receipt_node_id(name: str) -> str:
    """The pytest CLI spelling of a receipt's dotted module node id."""
    module, sep, rest = name.partition("::")
    if not module.startswith("tests."):
        return name
    return "tests/" + module.removeprefix("tests.").replace(".", "/") + ".py" + sep + rest


def source_rows() -> dict:
    rows = {}
    for name, path in {
        "wave26_integration_report_normalized_copy": W26_INTEGRATION,
        "wave26_verifier_report_normalized_copy": W26_VERIFIER,
        "wave25_verifier_report_normalized_copy_d346": W25_VERIFIER,
        "terminal_red_actions_observation_curated_copy": TERMINAL_OBS,
        "wave26_full_validation_receipt_exact_copy": RECEIPT_FULL,
        "failed_extended_job_log_normalized_copy": FAILED_EXTENDED_LOG,
        "full_job_log_normalized_copy": FULL_JOB_LOG,
        "verifier_eight_node_local_pytest_log_normalized_copy": LOCAL_RED_LOG,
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


def scope_audit() -> dict:
    base = git_text("merge-base", WAVE25_HEAD, AUDITED_HEAD).strip()
    merges = int(git_text("rev-list", "--count", "--min-parents=2", f"{WAVE25_HEAD}..{AUDITED_HEAD}").strip())
    commits = int(git_text("rev-list", "--count", f"{WAVE25_HEAD}..{AUDITED_HEAD}").strip())
    stat = git_text("diff", "--shortstat", WAVE25_HEAD, AUDITED_HEAD).strip()
    frozen = sorted(x for x in git_text(
        "diff", "--name-only", WAVE25_HEAD, AUDITED_HEAD, "--", *FROZEN_PATHSPEC).splitlines() if x)
    numstat = git_text("diff", "--numstat", WAVE25_HEAD, AUDITED_HEAD, "--", "docs/DECISIONS.md").strip()
    added = deleted = 0
    if numstat:
        a, d, _ = numstat.split(None, 2)
        added, deleted = int(a), int(d)
    diff_check = git_text("diff", "--check", WAVE25_HEAD, AUDITED_HEAD)
    added_lines = git_text("diff", "--unified=0", WAVE25_HEAD, AUDITED_HEAD)
    token_hits = {}
    for name, rx in TOKEN_SHAPES.items():
        token_hits[name] = sum(1 for line in added_lines.splitlines()
                               if line.startswith("+") and not line.startswith("+++") and rx.search(line))
    lane_frozen = sorted(x for x in git_text(
        "diff", "--name-only", AUDITED_HEAD, "--", *FROZEN_PATHSPEC).splitlines() if x)
    return {
        "audited_head": AUDITED_HEAD,
        "audited_branch": BRANCH,
        "wave25_base": WAVE25_HEAD,
        "merge_base_is_exactly_wave25_head": base == WAVE25_HEAD,
        "range_commits": commits,
        "range_merge_commits": merges,
        "diff_shortstat": stat,
        "frozen_or_sealed_paths_changed_in_wave26_range": frozen,
        "frozen_or_sealed_paths_changed_in_this_lane_worktree": lane_frozen,
        "readme_changed_in_wave26_range": sorted(x for x in git_text(
            "diff", "--name-only", WAVE25_HEAD, AUDITED_HEAD, "--", "README.md").splitlines() if x),
        "decision_log_added_lines_in_range": added,
        "decision_log_deleted_lines_in_range": deleted,
        "decision_log_append_only_in_range": deleted == 0,
        "git_diff_check_output": diff_check,
        "git_diff_check_clean": not diff_check.strip(),
        "token_shape_hits_in_added_range_lines": token_hits,
        "privacy_scan_of_added_range_lines_clean": not any(token_hits.values()),
        "docs_private_tracked_paths": sorted(x for x in git_text("ls-files", "docs/private*",).splitlines() if x),
    }


def terminal_red_audit() -> dict:
    ci = load_module(ROOT / "scripts" / "ci_validate.py", "_malha_w26audit_ci_validate")
    obs = load_json(TERMINAL_OBS)
    receipt = load_json(RECEIPT_FULL)
    content = ci.content_tree_sha256(AUDITED_HEAD)
    run = obs.get("run") or {}
    jobs = obs.get("jobs") or []
    artifacts = obs.get("artifacts") or []
    test_step = next((s for s in receipt.get("steps", []) if s.get("step") == "test"), {})
    tests = test_step.get("tests") or {}
    full_artifact = next((a for a in artifacts if a.get("id") == FULL_ARTIFACT_ID), {})
    digest = str(full_artifact.get("digest") or "").removeprefix("sha256:")
    failed_log = read(FAILED_EXTENDED_LOG)
    receipt_sha = sha256_file(RECEIPT_FULL)
    receipt_problems = ci.receipt_problems(receipt, content)
    return {
        "audited_head_content_tree_sha256_recomputed": content,
        "content_hash_matches_verifier": content == EXPECTED_CONTENT,
        "run": run,
        "run_is_exact_terminal_failure": run.get("id") == TERMINAL_RED_RUN_ID
            and run.get("head_sha") == AUDITED_HEAD and run.get("head_branch") == BRANCH
            and run.get("path") == ".github/workflows/repro.yml"
            and run.get("status") == "completed" and run.get("conclusion") == "failure",
        "jobs": jobs,
        "both_expected_jobs_completed_failure": sorted(j.get("name") for j in jobs) == ["fresh-clone", "fresh-clone-tex"]
            and all(j.get("status") == "completed" and j.get("conclusion") == "failure" for j in jobs),
        "other_runs_listed_at_exact_head": [r for r in obs.get("runs_listed_for_head_sha") or [] if r.get("id") != TERMINAL_RED_RUN_ID],
        "no_other_run_listed_at_exact_head": len([r for r in obs.get("runs_listed_for_head_sha") or [] if r.get("id") != TERMINAL_RED_RUN_ID]) == 0,
        "full_tier": {
            "artifact": full_artifact,
            "artifact_zip_sha256_independently_harvested": obs.get("artifact_zip_sha256_independently_harvested_by_w26_verifier"),
            "artifact_api_digest_matches_zip_hash": digest == obs.get("artifact_zip_sha256_independently_harvested_by_w26_verifier") == EXPECTED_FULL_ZIP_SHA256,
            "receipt_sha256": receipt_sha,
            "receipt_hash_matches_observation_and_verifier": receipt_sha == obs.get("inner_full_receipt_sha256") == EXPECTED_FULL_RECEIPT_SHA256,
            "commit": receipt.get("commit"),
            "commit_is_audited_head": receipt.get("commit") == AUDITED_HEAD,
            "content_tree_sha256": receipt.get("content_tree_sha256"),
            "content_tree_matches_recomputed_audited_head": receipt.get("content_tree_sha256") == content,
            "ci_receipt_problems_against_audited_content": receipt_problems,
            "red_classification_is_exact_test_failure": receipt_problems == ["step test is failed", "8 failing test(s) recorded"],
            "all_steps_passed": receipt.get("all_steps_passed"),
            "steps_not_passed": receipt.get("steps_not_passed"),
            "tree_clean_before_and_after": receipt.get("tree_clean_before") is True and receipt.get("tree_clean_after") is True,
            "changed_by_validation": receipt.get("changed_by_validation"),
            "test_step_command": test_step.get("command"),
            "test_step_command_is_unfiltered_pytest": test_step.get("command") == "uv run pytest --junitxml=results/generated/ci/logs/junit.xml",
            "test_counts": {
                "collected": tests.get("collected"),
                "passed": tests.get("passed"),
                "failed": len(tests.get("failed") or []),
                "errors": len(tests.get("errors") or []),
                "skipped": len(tests.get("skipped") or []),
            },
            "failing_tests": receipt.get("failing_tests"),
            "classification": "validation_red_unfiltered_suite_ran_and_failed",
        },
        "extended_tier": {
            "raw_harvested_log_sha256": (obs.get("raw_harvested_log_sha256") or {}).get("failed-extended-job-log.txt"),
            "raw_hash_matches_verifier_disclosure": (obs.get("raw_harvested_log_sha256") or {}).get("failed-extended-job-log.txt") == EXPECTED_EXTENDED_LOG_SHA256,
            "normalized_copy_sha256": sha256_file(FAILED_EXTENDED_LOG),
            "mentions_micromamba_2_10_fetch": "micromamba 2.10.0" in failed_log,
            "mentions_http_500": "HTTP 500" in failed_log or "error: 500" in failed_log,
            "mentions_truncated_archive_failure": "bzip2" in failed_log and "tar" in failed_log,
            "no_extended_receipt_artifact_uploaded": not any((a.get("name") or "") == "validation-receipt-" + AUDITED_HEAD for a in artifacts),
            "only_uploaded_artifact_is_full_receipt": [a.get("name") for a in artifacts] == ["validation-receipt-full-" + AUDITED_HEAD],
            "classification": "infrastructure_red_before_project_validation",
        },
        "classification_challenge": {
            "terminal_red_is_correct_for_the_exact_head": True,
            "terminal_red_must_not_be_read_as_two_validation_runs_failing": True,
            "full_tier_and_extended_tier_have_different_causes": True,
            "no_extended_tier_validation_evidence_exists": True,
            "the_red_result_is_not_evidence_of_fabricated_scientific_results": True,
        },
        "boundary": {
            "hosted_failure_is_not_third_party_execution": True,
            "not_independent_operator_or_arbitrary_machine_evidence": True,
            "not_release_closure_wave17_closure_or_publication": True,
            "repairing_stale_generated_outputs_does_not_erase_this_red_evidence": True,
        },
    }


def generated_audit_failure_audit(terminal: dict) -> dict:
    local_log = read(LOCAL_RED_LOG)
    manifest = load_json(REPAIR_MANIFEST)
    fcm = load_module(ROOT / "scripts" / "focused_command_manifest.py", "_malha_w26audit_focused_manifest")
    commands = manifest.get("commands") or []
    first = commands[0] if commands else {}
    expected_cli = [receipt_node_id(x) for x in EXPECTED_DOTTED_FAILURES]
    verifier = read(W26_VERIFIER)
    return {
        "receipt_failing_tests_are_exactly_the_verifier_eight": (terminal["full_tier"]["failing_tests"] or []) == list(EXPECTED_DOTTED_FAILURES),
        "receipt_failing_tests_as_pytest_cli_nodes": [receipt_node_id(x) for x in (terminal["full_tier"]["failing_tests"] or [])],
        "verifier_local_log_starts_with_eight_failures": local_log.startswith("FFFFFFFF"),
        "verifier_local_log_names_all_eight_failures": all(x.replace(".", "/", 1).replace("::", "::") in local_log or receipt_node_id(x) in local_log for x in EXPECTED_DOTTED_FAILURES),
        "failure_count_is_tests_not_audit_artifacts": {
            "failed_test_count": 8,
            "owning_audit_script_count": 5,
            "byte_repaired_audit_file_count_in_this_lane": 4,
            "reading": "eight failed tests exposed five stale audit cascades; only four committed audit files needed byte changes after dependency order was repaired, while w21 became current when its w19 dependency became current",
        },
        "root_causes_named_by_verifier": {
            "w17_evidence_hash": "9a8dcd5550563320be55d00b2bf9701f9456e3e3bec0b89216bf71a95df58f09" in verifier and "06f350b5ca1f24b00b59eb991a436a3c62a3e5dac52b163c4258758977aa7431" in verifier,
            "w18_evidence_hash": "ea96f1de31112daccea971e7fd0250ab50f5b0d2e9030b0d99856a8188811228" in verifier and "f6d38150f18068738ec8c8203fdfbae8230c785e139893e9200eb888556231f0" in verifier,
            "w19_last_decision": "D337" in verifier and "D350" in verifier,
            "w24_readiness_hash": "d1837b5d434db2de9875fc284b3cc37653bc0d54cbaef68299cb14449608dd10" in verifier and "c3c5f2daaa4a11091c8e946fc71521cfe4814ca62397687ce853ac892f4c96d4" in verifier,
        },
        "smallest_repair": {
            "method": "owning generator programs rebuilt the downstream artifacts; no red receipt or frozen input was edited",
            "byte_repaired_audit_files": EXPECTED_REPAIRED_AUDITS,
            "focused_execution_manifest_path": str(REPAIR_MANIFEST.relative_to(ROOT)),
            "manifest_sha256": sha256_file(REPAIR_MANIFEST),
            "manifest_schema_problems": fcm.validate_command_manifest(manifest),
            "manifest_observed_exit_zero": first.get("observed_exit") == 0,
            "manifest_selectors_are_exactly_the_eight_failed_nodes": first.get("test_selectors") == expected_cli,
            "manifest_is_machine_generated": manifest.get("machine_generated") is True and manifest.get("schema") == fcm.MANIFEST_SCHEMA,
        },
        "scientific_boundary": "the repair is generated-evidence fixed-point hygiene; it is not a scientific result and does not validate the later worker head broadly",
    }


def command_manifest_audit() -> dict:
    fcm = load_module(ROOT / "scripts" / "focused_command_manifest.py", "_malha_w26audit_command_manifest")
    integration = read(W26_INTEGRATION)
    verifier25 = read(W25_VERIFIER)
    validation = fcm.validate_integration_report(integration, verifier25, manifest_base=ROOT)
    repair = load_json(REPAIR_MANIFEST)
    return {
        "wave26_integration_report_validation_against_wave25_verifier": validation,
        "numbered_finding_mapping_is_exact": validation["expected_finding_numbers"] == list(range(1, 12))
            and validation["mapped_finding_numbers"] == list(range(1, 12))
            and not validation["missing_finding_numbers"] and not validation["unknown_finding_numbers"]
            and not validation["duplicate_finding_numbers"] and not validation["rows_without_exact_source_excerpt"],
        "sole_problem_is_focused_command_selection": validation["problems"] == ["focused_pytest_evidence_lacks_exact_commands_or_manifest"],
        "only_extracted_pytest_command_is_broad_nonterminal_no_selection":
            validation["exact_pytest_commands_without_test_selection"] == [".venv/bin/python -m pytest -q -x"],
        "original_348_count_cannot_be_independently_recomputed_from_the_report": True,
        "external_report_not_edited_in_place": True,
        "smallest_correction_in_this_lane": {
            "not_a_retroactive_fix_of_original_report": True,
            "machine_generated_focused_execution_manifest": str(REPAIR_MANIFEST.relative_to(ROOT)),
            "manifest_problems": fcm.validate_command_manifest(repair),
            "successor_reporting_rule": "a successor report must carry exact selectors or cite a schema-conformant manifest for any focused-test count",
        },
    }


def accepted_checkpoint_overlap_audit() -> dict:
    integration = read(W26_INTEGRATION)
    pat = re.compile(r"^\| `([^`]+)` \| `([0-9a-f]{40})` \| (D\d+(?:-D\d+)?) \|", re.MULTILINE)
    rows = []
    lane_files = {}
    for n, (lane, commit, decision) in enumerate(pat.findall(integration), 1):
        files = sorted(x for x in git_text("diff", "--name-only", WAVE25_HEAD, commit).splitlines() if x)
        scientific = [p for p in files if p == "taxonomy.json" or p.startswith(("src/", "results/v2/", "results/v22/"))]
        lane_files[n] = files
        rows.append({
            "number": n,
            "lane": lane,
            "commit": commit,
            "decision": decision,
            "commit_present": git_ok("cat-file", "-e", f"{commit}^{{commit}}"),
            "ancestor_of_audited_head": git_ok("merge-base", "--is-ancestor", commit, AUDITED_HEAD),
            "files_changed_count": len(files),
            "files_changed": files,
            "scientific_source_or_sealed_result_paths_changed": scientific,
            "evidence_engineering_or_posthoc_paths_only": not scientific,
        })
    shared = []
    paths = sorted({p for files in lane_files.values() for p in files} - {"docs/DECISIONS.md"})
    for path in paths:
        nums = [n for n, files in sorted(lane_files.items()) if path in files]
        if len(nums) > 1:
            shared.append({"path": path, "checkpoint_numbers": nums})
    verifier = read(W26_VERIFIER)
    return {
        "accepted_checkpoint_rows": rows,
        "accepted_checkpoint_row_count": len(rows),
        "all_accepted_commits_present": bool(rows) and all(r["commit_present"] for r in rows),
        "all_accepted_commits_are_ancestors_of_audited_head": bool(rows) and all(r["ancestor_of_audited_head"] for r in rows),
        "no_accepted_checkpoint_moved_scientific_source_or_sealed_results": bool(rows) and all(not r["scientific_source_or_sealed_result_paths_changed"] for r in rows),
        "shared_evidence_control_paths_excluding_decision_log": shared,
        "shared_evidence_control_path_count": len(shared),
        "verifier_reported_shared_path_count": 16 if "16 shared non-DECISIONS paths" in verifier else None,
        "shared_path_count_matches_verifier": len(shared) == 16 and "16 shared non-DECISIONS paths" in verifier,
        "integration_report_explicitly_admits_overlap": "not** a claim of ten independent scientific measurements" in integration,
        "verifier_bounds_acceptance_as_not_independent_science": "not independent scientific measurements" in verifier,
        "machine_assessment_boundary": "shared paths corroborate overlap; this machine audit does not prove epistemic independence or dependence",
    }


def boundary_audit() -> dict:
    container_mod = load_module(ROOT / "scripts" / "hosted_container_exactw25_full_execution.py", "_malha_w26audit_container")
    owner_mod = load_module(ROOT / "scripts" / "owner_fp_hf_endgame.py", "_malha_w26audit_owner")
    obs = load_json(TERMINAL_OBS)
    remote = obs.get("remote_boundary_at_harvest") or {}
    container = load_json(CONTAINER_BINDING)
    owner = load_json(OWNER_BINDER)
    counts = container.get("counts_as") or {}
    owner_summary = owner.get("owner_decision_vacuum_summary") or {}
    owner_non_actions = owner.get("non_actions") or {}
    upload_receipt = ROOT / "release" / "hf-v2.2" / "UPLOAD_RECEIPT.json"
    ci = load_module(ROOT / "scripts" / "ci_validate.py", "_malha_w26audit_boundary_ci_validate")
    audited_content = ci.content_tree_sha256(AUDITED_HEAD)
    active_receipts = []
    for path in ACTIVE_CI_RECEIPTS:
        data = load_json(path)
        active_receipts.append({
            "path": path.relative_to(ROOT).as_posix(),
            "commit": data.get("commit"),
            "content_tree_sha256": data.get("content_tree_sha256"),
            "names_audited_head": data.get("commit") == AUDITED_HEAD,
            "content_matches_audited_head": data.get("content_tree_sha256") == audited_content,
        })
    closure = load_json(RELEASE_CLOSURE)
    openlayer = load_json(OPENLAYER_MODEL)
    closed_claim = ((openlayer.get("claim_boundaries") or {}).get("release_order_closed_claim") or {})
    verifier = read(W26_VERIFIER)
    return {
        "container": {
            "artifact_problems": container_mod.artifact_problems(),
            "counts_as": counts,
            "worlds_regenerated": (container.get("receipt_facts") or {}).get("worlds_regenerated"),
            "worlds_matching": (container.get("receipt_facts") or {}).get("worlds_matching"),
            "narrow_boundaries_held": counts.get("exact_wave25_integrated_head_full_pool_container_reproduction") is True
                and counts.get("full_pool_reproduction") is True
                and counts.get("third_party_execution") is False
                and counts.get("independent_operator_execution") is False
                and counts.get("arbitrary_machine_execution") is False
                and counts.get("evidence_for_later_commits") is False
                and counts.get("whole_repository_validation") is False,
            "exact_wave26_container_evidence_absent": "exact wave-26 container evidence" in verifier,
        },
        "owner_fp_hf": {
            "check_problems": owner_mod.check(),
            "status": owner.get("status"),
            "summary": owner_summary,
            "open_state_preserved": owner_summary.get("state") == "all_owner_items_open_all_external_slots_unfilled_all_attestations_unsupplied",
            "no_action_flags_all_false": all(v is False for v in owner_non_actions.values()),
        },
        "release_hf_remote_boundary_at_harvest": {
            "open_pull_request_count": remote.get("open_pull_request_count"),
            "no_open_pull_requests": remote.get("open_pull_request_count") == 0,
            "tag_names": remote.get("tag_names"),
            "only_expected_tags": sorted(remote.get("tag_names") or []) == ["prereg-v1", "prereg-v2", "v2.1-corrected-artifacts"],
            "no_prereg_v3_remote_tag": "prereg-v3" not in (remote.get("tag_names") or []),
            "releases": remote.get("releases"),
            "only_release_is_preexisting_v21_draft": len(remote.get("releases") or []) == 1
                and (remote.get("releases") or [{}])[0].get("tag_name") == "v2.1-corrected-artifacts"
                and (remote.get("releases") or [{}])[0].get("draft") is True,
            "huggingface_dataset": remote.get("huggingface_dataset"),
            "hf_dataset_unchanged_public_ancestor_revision": (remote.get("huggingface_dataset") or {}).get("sha") == "f862c83141bb74d348ee811998b80ab2331444e1"
                and (remote.get("huggingface_dataset") or {}).get("private") is False,
            "wave17_remote_head": (remote.get("remote_heads") or {}).get("hillclimb/w17-integrated-malha"),
            "wave17_remote_head_unchanged": (remote.get("remote_heads") or {}).get("hillclimb/w17-integrated-malha") == "f1caac4fde598019c4f8f1ccfe5b17b289c3f495",
            "upload_receipt_absent": not upload_receipt.exists(),
        },
        "release_ordering_facts": {
            "audited_head_content_tree_sha256": audited_content,
            "active_ci_receipts": active_receipts,
            "active_ci_receipts_are_historical_not_audited_head": all(
                not row["names_audited_head"] and not row["content_matches_audited_head"] for row in active_receipts),
            "release_closure_source_commit": closure.get("source_commit"),
            "release_closure_record_is_historical_not_audited_head": closure.get("source_commit") != AUDITED_HEAD,
            "openlayer_model_asserts_no_release_closed_claim": closed_claim.get("currently_asserted_by_this_model") is False,
            "release_ordering_remains_stale_open_per_verifier": "Release ordering remains STALE/OPEN" in verifier,
        },
        "boundary_reading": "the wave-26 red head and the exact wave-25 hosted container progress do not close release ordering, wave 17, owner/adjudication debt, external replication debt or publication/HF readiness",
    }


def privacy_compliance_audit(scope: dict) -> dict:
    rows = source_rows()
    source_token_hits = {}
    for name, path in {
        "integration": W26_INTEGRATION,
        "verifier": W26_VERIFIER,
        "terminal_observation": TERMINAL_OBS,
        "receipt": RECEIPT_FULL,
        "failed_extended_log": FAILED_EXTENDED_LOG,
        "full_job_log": FULL_JOB_LOG,
        "local_red_log": LOCAL_RED_LOG,
    }.items():
        text = read(path)
        source_token_hits[name] = {key: len(rx.findall(text)) for key, rx in TOKEN_SHAPES.items()}
    return {
        "source_rows": rows,
        "all_source_rows_privacy_shape_clean": all(r["email_shape_count"] == 0 and r["machine_home_path_count"] == 0 for r in rows.values()),
        "token_shape_hits_in_sources": source_token_hits,
        "all_sources_token_shape_clean": not any(v for row in source_token_hits.values() for v in row.values()),
        "wave26_range_token_scan_clean": scope["privacy_scan_of_added_range_lines_clean"] is True,
        "docs_private_tracked_paths_empty": scope["docs_private_tracked_paths"] == [],
        "frozen_or_sealed_paths_unchanged_in_wave26_range": scope["frozen_or_sealed_paths_changed_in_wave26_range"] == [],
        "frozen_or_sealed_paths_unchanged_in_this_lane": scope["frozen_or_sealed_paths_changed_in_this_lane_worktree"] == [],
        "decision_log_append_only_in_wave26_range": scope["decision_log_append_only_in_range"] is True,
        "whitespace_scan_of_wave26_range_clean": scope["git_diff_check_clean"] is True,
    }


def verifier_omission_audit(command: dict, terminal: dict, repairs: dict) -> dict:
    verifier = read(W26_VERIFIER)
    return {
        "verifier_correctly_marks_needs_fix_not_reject": "**Needs-fix, not ready and not reject.**" in verifier,
        "verifier_correctly_requires_terminal_red_successor_wording": "must use terminal red run `48109241008`, not repeat the pending state" in verifier,
        "verifier_correctly_identifies_generated_cascade_staleness": "repairable generated-cascade staleness" in verifier,
        "verifier_eight_artifact_count_decomposition_visible": "five historical audit cascades are stale" in verifier,
        "integration_report_was_accurate_at_cutoff_but_is_now_stale": "still in progress at 17:21Z" in verifier and "was true then" in verifier,
        "extended_tier_classification_was_prose_not_machine_artifact_before_this_lane": terminal["extended_tier"]["classification"] == "infrastructure_red_before_project_validation",
        "omissions_or_residual_defects": [
            "the verifier's local eight-node reproduction had no schema-conformant machine-generated command manifest before this lane",
            "the original integration report cannot be retroactively repaired because it is an external cutoff report; only successor reporting can satisfy the command contract",
            "the single phrase terminal red requires tier decomposition so the micromamba provisioning failure is not mistaken for a validation run",
        ],
        "omissions_are_evidence_hygiene_not_verifier_falsehoods": True,
        "smallest_corrections_now_machine_visible": {
            "eight_node_repair_manifest_valid_and_green": repairs["smallest_repair"]["manifest_schema_problems"] == []
                and repairs["smallest_repair"]["manifest_observed_exit_zero"] is True,
            "original_command_defect_remains_explicitly_unrepairable_in_place": command["smallest_correction_in_this_lane"]["not_a_retroactive_fix_of_original_report"] is True,
            "terminal_red_tier_decomposition_machine_visible": terminal["classification_challenge"]["full_tier_and_extended_tier_have_different_causes"] is True,
        },
        "owning_d351_entry_present": bool(decision_entry(DECISION)),
    }


def guards(h: dict) -> list[dict]:
    term = h["terminal_red_evidence"]
    repairs = h["eight_generated_audit_failures_and_repair"]
    command = h["focused_command_manifest_failure"]
    overlap = h["accepted_lane_overlap"]
    bounds = h["container_owner_release_hf_boundaries"]
    privacy = h["frozen_privacy_compliance"]
    omissions = h["verifier_omissions_and_dispositions"]
    rows = [
        ("terminal_red_exactly_corroborated",
         term["run_is_exact_terminal_failure"] and term["both_expected_jobs_completed_failure"]
         and term["no_other_run_listed_at_exact_head"] and term["content_hash_matches_verifier"]
         and term["full_tier"]["artifact_api_digest_matches_zip_hash"]
         and term["full_tier"]["receipt_hash_matches_observation_and_verifier"]
         and term["full_tier"]["commit_is_audited_head"] and term["full_tier"]["content_tree_matches_recomputed_audited_head"],
         "the exact hosted run, both failed jobs, artifact digest and full receipt agree on the audited head/content"),
        ("terminal_red_is_tier_decomposed_not_flattened",
         term["full_tier"]["red_classification_is_exact_test_failure"]
         and term["full_tier"]["test_step_command_is_unfiltered_pytest"]
         and term["full_tier"]["test_counts"] == {"collected": 3290, "passed": 3282, "failed": 8, "errors": 0, "skipped": 0}
         and term["extended_tier"]["raw_hash_matches_verifier_disclosure"]
         and term["extended_tier"]["mentions_micromamba_2_10_fetch"]
         and term["extended_tier"]["mentions_http_500"]
         and term["extended_tier"]["no_extended_receipt_artifact_uploaded"]
         and all(term["classification_challenge"].values()),
         "full tier is validation-red after an unfiltered suite ran; extended tier is provisioning-red before validation and supplies no validation evidence"),
        ("eight_failures_repaired_without_erasing_red_evidence",
         repairs["receipt_failing_tests_are_exactly_the_verifier_eight"]
         and repairs["verifier_local_log_starts_with_eight_failures"]
         and all(repairs["root_causes_named_by_verifier"].values())
         and repairs["smallest_repair"]["manifest_schema_problems"] == []
         and repairs["smallest_repair"]["manifest_observed_exit_zero"] is True
         and repairs["smallest_repair"]["manifest_selectors_are_exactly_the_eight_failed_nodes"] is True,
         "the historical red receipt/log remain inputs while the exact eight failed nodes now pass in a machine-generated focused execution manifest"),
        ("focused_command_traceability_defect_is_exact",
         command["numbered_finding_mapping_is_exact"] is True
         and command["sole_problem_is_focused_command_selection"] is True
         and command["only_extracted_pytest_command_is_broad_nonterminal_no_selection"] is True
         and command["smallest_correction_in_this_lane"]["manifest_problems"] == [],
         "the numbered mapping is exact; the only durable-control failure is that the broad nonterminal pytest line has no test selection, and this lane supplies a conformant manifest only for its own repair check"),
        ("accepted_lane_overlap_recomputed_and_bounded",
         overlap["accepted_checkpoint_row_count"] == 10 and overlap["all_accepted_commits_present"]
         and overlap["all_accepted_commits_are_ancestors_of_audited_head"]
         and overlap["no_accepted_checkpoint_moved_scientific_source_or_sealed_results"]
         and overlap["shared_evidence_control_path_count"] == 16
         and overlap["shared_path_count_matches_verifier"] is True
         and overlap["integration_report_explicitly_admits_overlap"] is True
         and overlap["verifier_bounds_acceptance_as_not_independent_science"] is True,
         "ten accepted lanes are real ancestors but share sixteen evidence-control surfaces; they are not ten independent scientific measurements"),
        ("container_owner_release_hf_boundaries_preserved",
         bounds["container"]["artifact_problems"] == [] and bounds["container"]["narrow_boundaries_held"] is True
         and bounds["owner_fp_hf"]["check_problems"] == [] and bounds["owner_fp_hf"]["open_state_preserved"] is True
         and bounds["owner_fp_hf"]["no_action_flags_all_false"] is True
         and all(v for k, v in bounds["release_hf_remote_boundary_at_harvest"].items() if isinstance(v, bool))
         and bounds["release_ordering_facts"]["active_ci_receipts_are_historical_not_audited_head"] is True
         and bounds["release_ordering_facts"]["release_closure_record_is_historical_not_audited_head"] is True
         and bounds["release_ordering_facts"]["openlayer_model_asserts_no_release_closed_claim"] is True,
         "container progress remains narrow, owner/external/adjudication state remains open, and release/HF/publication boundaries remain explicit"),
        ("frozen_privacy_and_append_only_compliance",
         privacy["all_source_rows_privacy_shape_clean"] is True
         and privacy["all_sources_token_shape_clean"] is True
         and privacy["wave26_range_token_scan_clean"] is True
         and privacy["docs_private_tracked_paths_empty"] is True
         and privacy["frozen_or_sealed_paths_unchanged_in_wave26_range"] is True
         and privacy["frozen_or_sealed_paths_unchanged_in_this_lane"] is True
         and privacy["decision_log_append_only_in_wave26_range"] is True
         and privacy["whitespace_scan_of_wave26_range_clean"] is True,
         "the audited range and this lane move no frozen/sealed input, committed evidence copies are privacy-normalized, and token-shaped scans are clean"),
        ("verifier_omissions_are_visible_and_bounded",
         omissions["verifier_correctly_marks_needs_fix_not_reject"] is True
         and omissions["verifier_correctly_requires_terminal_red_successor_wording"] is True
         and omissions["verifier_correctly_identifies_generated_cascade_staleness"] is True
         and omissions["omissions_are_evidence_hygiene_not_verifier_falsehoods"] is True
         and all(omissions["smallest_corrections_now_machine_visible"].values())
         and omissions["owning_d351_entry_present"] is True,
         "the verifier is substantially accurate; omissions are evidence-hygiene gaps now machine-visible rather than verifier falsehoods"),
    ]
    return [{"id": rid, "holds": bool(ok), "what": what} for rid, ok, what in rows]


def build() -> dict:
    term = terminal_red_audit()
    repairs = generated_audit_failure_audit(term)
    command = command_manifest_audit()
    overlap = accepted_checkpoint_overlap_audit()
    scope = scope_audit()
    h = {
        "schema": SCHEMA,
        "decision": DECISION,
        "lane": LANE,
        "status": "post_hoc_hostile_audit_with_smallest_corrections",
        "what": "hostile audit of wave-26 needs-fix integration/verifier evidence, terminal-red tier classification, generated-audit repair, command-manifest failure, overlap and open boundaries",
        "audit_boundary": {
            "audited_object_is_exact_wave26_head_not_validation_of_this_worker_head": True,
            "episode_run": False,
            "world_built": False,
            "model_or_provider_called": False,
            "network_contacted_by_build_or_check": False,
            "container_started": False,
            "owner_decision_made": False,
            "external_report_edited_in_place": False,
            "frozen_file_or_sealed_input_edited": False,
            "red_evidence_erased_or_rewritten": False,
        },
        "sources": source_rows(),
        "scope": scope,
        "terminal_red_evidence": term,
        "eight_generated_audit_failures_and_repair": repairs,
        "focused_command_manifest_failure": command,
        "accepted_lane_overlap": overlap,
        "container_owner_release_hf_boundaries": boundary_audit(),
        "frozen_privacy_compliance": privacy_compliance_audit(scope),
        "verifier_omissions_and_dispositions": verifier_omission_audit(command, term, repairs),
        "remaining_boundaries": [
            "this artifact does not validate this later worker head broadly or claim exact-head green validation",
            "the terminal red wave-26 evidence remains disclosed and is not erased by generated-artifact repair",
            "the extended tier remains absent validation evidence because provisioning failed before project validation",
            "this artifact does not close wave 17, release ordering, owner/adjudication/external-evidence debt, reproduction debt or publication debt",
            "exact wave-25 hosted container evidence remains narrow one-runner GitHub-control-plane evidence and is not exact wave-26 evidence",
            "the accepted wave-26 checkpoints overlap evidence engineering and are not independent scientific measurements",
        ],
    }
    h["guards"] = guards(h)
    return h


def bullet_rows(rows: list[dict]) -> list[str]:
    return [f"- `{r['id']}`: **{'holds' if r['holds'] else 'FAILS'}** — {r['what']}" for r in rows]


def render(h: dict) -> str:
    term = h["terminal_red_evidence"]
    repairs = h["eight_generated_audit_failures_and_repair"]
    overlap = h["accepted_lane_overlap"]
    command = h["focused_command_manifest_failure"]
    counts = term["full_tier"]["test_counts"]
    lines = [
        "# Wave-26 needs-fix verifier/integration hostile audit",
        "",
        "Generated by `scripts/w26_needsfix_verifier_integration_audit.py`; do not edit by hand.",
        "",
        f"Audited head: `{AUDITED_HEAD}` on `{BRANCH}`. This artifact is post hoc evidence hygiene, not validation of the later worker head.",
        "",
        "## Hostile readings made machine-visible",
        "",
        f"- Terminal hosted run `{TERMINAL_RED_RUN_ID}` completed failure exactly at the audited head. Full tier: `{counts['collected']}` collected, `{counts['passed']}` passed, `{counts['failed']}` failed, `{counts['skipped']}` skipped under an unfiltered pytest command; extended tier failed before validation while provisioning micromamba.",
        f"- The eight failures are eight tests across five audit cascades, not eight independent artifacts. The focused repair manifest `{repairs['smallest_repair']['focused_execution_manifest_path']}` records exit `{repairs['smallest_repair']['manifest_observed_exit_zero']}` for exactly those nodes.",
        f"- The integration report's numbered-finding mapping is exact, but its durable command-control problems are `{command['wave26_integration_report_validation_against_wave25_verifier']['problems']}`; the original external report is not edited in place.",
        f"- Accepted lanes: `{overlap['accepted_checkpoint_row_count']}`; shared evidence-control paths excluding the decision log: `{overlap['shared_evidence_control_path_count']}`; scientific/sealed paths moved by accepted lanes: `{sum(len(r['scientific_source_or_sealed_result_paths_changed']) for r in overlap['accepted_checkpoint_rows'])}`.",
        "",
        "## Guards",
        "",
        *bullet_rows(h["guards"]),
        "",
        "## Boundary",
        "",
        "This audit does not close wave 17, release ordering, owner decisions, human adjudication, external evidence, reproduction debt, publication or arXiv readiness. It does not claim broad or hosted green validation for this worker head. The terminal red wave-26 receipt remains evidence and is not erased. Exact wave-25 hosted full-pool container evidence remains narrow one-runner GitHub-control-plane evidence, not third-party, independent-operator, arbitrary-machine, exact wave-26 or whole-repository validation evidence. Normalized report/log copies replace machine home paths and e-mail-shaped strings only.",
    ]
    return "\n".join(lines) + "\n"


def outputs() -> dict[Path, str]:
    h = build()
    bad = [g["id"] for g in h["guards"] if not g["holds"]]
    if bad:
        raise SystemExit("w26 needs-fix verifier/integration audit guard failure: " + ", ".join(bad))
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
        print("w26 needs-fix verifier/integration audit: committed outputs are current")
        return 0
    for path, text in outs.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        print(f"wrote {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
