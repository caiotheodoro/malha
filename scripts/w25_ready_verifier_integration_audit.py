"""Hostile audit of the wave-25 integrated ready verdict and verifier (D346, post hoc).

    uv run python scripts/w25_ready_verifier_integration_audit.py         # write AUDIT.json/md
    uv run python scripts/w25_ready_verifier_integration_audit.py --check # write nothing; fail if stale

The audited object is the exact pushed wave-25 integration head
`888beb69f653aeb1b3b4a30112df14af17df563c`, not a claim that this later worker
head is validated. The external integration and verifier reports are committed
here only as privacy-normalized evidence copies. The terminal hosted-run API
observation and the two receipt files are committed audit inputs harvested
once from GitHub; this script's build and check paths are offline.

The artifact independently recomputes the repository facts it can recompute,
challenges the terminal green evidence rather than repeating the integration
report's cutoff-pending state, makes the accepted-lane overlap and open
release/container/owner boundaries machine-visible, and records the smallest
job-aware correction of the wave-25 trigger-run misclassification.

No episode, world, model, provider, network, container, owner decision, human
adjudication, upload, tag, publication, arXiv action or pull request is part of
this script. It edits no frozen file or sealed result input.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D346"
LANE = "adversarial-w25-ready-verifier-integration-audit"
AUDITED_HEAD = "888beb69f653aeb1b3b4a30112df14af17df563c"
WAVE24_HEAD = "b19087098e62f84b787a640edf77c242f09b812b"
BRANCH = "hillclimb/w25-integrated-malha"
TERMINAL_RUN_ID = 48049938119
CONTAINER_RUN_ID = 48030398149
TRIGGER_RED_RUN_ID = 48030397970
SCHEMA = "malha-w25-ready-verifier-integration-audit/1"
OUT_DIR = ROOT / "results" / "audit" / "w25_ready_verifier_integration"
RECORD = OUT_DIR / "AUDIT.json"
DOC = OUT_DIR / "AUDIT.md"
SOURCE_DIR = OUT_DIR / "sources"
W25_INTEGRATION = SOURCE_DIR / "w25_integration.normalized.md"
W25_VERIFIER = SOURCE_DIR / "w25_verifier.normalized.md"
TERMINAL_OBS = SOURCE_DIR / "terminal_green_observation.json"
RECEIPT_EXTENDED = SOURCE_DIR / "validation_receipt_extended.json"
RECEIPT_FULL = SOURCE_DIR / "validation_receipt_full.json"
TRIGGER_BINDING = ROOT / "results" / "repro" / "hosted_validation_w25_trigger_red" / "TRIGGER_RED_VALIDATION_BINDING.json"
CONTAINER_BINDING = ROOT / "results" / "repro" / "pool_env" / "hosted_container_w25_exactw24_full" / "HOSTED_CONTAINER_EXACTW24_FULL_BINDING.json"
OWNER_BINDER = ROOT / "results" / "v25_owner_fp_hf_endgame" / "ENDGAME_BINDER.json"
OPENLAYER_MODEL = ROOT / "results" / "ci" / "release_ci_openlayer" / "MODEL.json"
RELEASE_CLOSURE = ROOT / "results" / "ci" / "RELEASE_CLOSURE.json"
ACTIVE_CI_RECEIPTS = (
    ROOT / "results" / "ci" / "validation_receipt.json",
    ROOT / "results" / "ci" / "github_actions_receipt.json",
    ROOT / "results" / "ci" / "github_actions_full_receipt.json",
)
REHEARSAL = ROOT / "results" / "ci" / "final_head_local" / "REHEARSAL.json"
READINESS = ROOT / "results" / "repro" / "thirdparty_readiness_w21" / "THIRD_PARTY_REPLICATION_READINESS.json"
PROOF = ROOT / "results" / "repro" / "thirdparty_execution_proof" / "THIRD_PARTY_EXECUTION_PROOF.json"
EXPECTED_REPAIRED_NODES = (
    "tests/test_final_head_export.py::test_the_committed_store_holds_and_its_rehearsal_is_about_it",
    "tests/test_thirdparty_execution_proof.py::test_check_cli_is_offline_green",
    "tests/test_thirdparty_execution_proof.py::test_committed_proof_contract_is_deterministic_and_never_execution_evidence",
    "tests/test_thirdparty_execution_proof.py::test_stale_or_overclaiming_committed_artifact_is_rejected",
    "tests/test_v22_missing_cells_quota.py::test_wait_within_the_bound_sleeps_once_until_the_later_bound_then_asks_once",
)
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
HOME_PATH = re.compile(r"(?<![A-Za-z0-9$])/(?:home|Users)/[A-Za-z0-9._\-]+")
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


def integration_checkpoint_rows() -> list[tuple[str, str, str]]:
    """The accepted-lane rows of the normalized wave-25 integration report."""
    pat = re.compile(r"^\| `([^`]+)` \| `([0-9a-f]{40})` \| (D\d+) \|", re.MULTILINE)
    return pat.findall(read(W25_INTEGRATION))


def audit_history_commits() -> list[str]:
    """Every commit object and connecting ancestry this offline audit can ask git about."""
    commits = {WAVE24_HEAD, AUDITED_HEAD}
    commits.update(commit for _, commit, _ in integration_checkpoint_rows())
    for path in ACTIVE_CI_RECEIPTS:
        if path.exists():
            commit = load_json(path).get("commit")
            if commit:
                commits.add(commit)
    if RELEASE_CLOSURE.exists():
        commit = load_json(RELEASE_CLOSURE).get("source_commit")
        if commit:
            commits.add(commit)
    return sorted(commits)


def audit_history_missing() -> list[str]:
    """Clone-shape inputs missing for the rebuild, or an empty list.

    This is deliberately a precondition, not part of the audited evidence: absence of the
    remote-tracking ref or of commit objects says what this clone fetched, as does broken
    ancestry in a clone git itself marks shallow. A ref that is present but names another
    head is not missing history and must fail the stale-artifact comparison rather than
    skip it; non-ancestry in an unshallowed clone is left for the same comparison."""
    missing = []
    commits = audit_history_commits()
    for commit in commits:
        if not git_ok("cat-file", "-e", f"{commit}^{{commit}}"):
            missing.append(f"commit {commit}")
    ref = f"origin/{BRANCH}"
    if not git_ok("rev-parse", "--verify", f"{ref}^{{commit}}"):
        missing.append(f"remote-tracking ref {ref}")
    if missing:
        return missing
    shallow_probe = subprocess.run(["git", "rev-parse", "--is-shallow-repository"], cwd=ROOT,
                                   capture_output=True, text=True, check=False)
    shallow = shallow_probe.returncode == 0 and shallow_probe.stdout.strip() == "true"
    if not shallow:
        return []
    base = subprocess.run(["git", "merge-base", WAVE24_HEAD, AUDITED_HEAD], cwd=ROOT,
                          capture_output=True, text=True, check=False)
    if base.returncode or base.stdout.strip() != WAVE24_HEAD:
        missing.append(f"shallow-clone ancestry of the audited range {WAVE24_HEAD}..{AUDITED_HEAD}")
    for commit in commits:
        if commit != AUDITED_HEAD and not git_ok("merge-base", "--is-ancestor", commit, AUDITED_HEAD):
            missing.append(f"shallow-clone ancestry from {commit} to the audited head")
    return missing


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
        "wave25_integration_report_normalized_copy": W25_INTEGRATION,
        "wave25_verifier_report_normalized_copy": W25_VERIFIER,
        "terminal_green_actions_observation_exact_copy": TERMINAL_OBS,
        "wave25_extended_validation_receipt_exact_copy": RECEIPT_EXTENDED,
        "wave25_full_validation_receipt_exact_copy": RECEIPT_FULL,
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
    base = git_text("merge-base", WAVE24_HEAD, AUDITED_HEAD).strip()
    merges = int(git_text("rev-list", "--count", "--min-parents=2", f"{WAVE24_HEAD}..{AUDITED_HEAD}").strip())
    commits = int(git_text("rev-list", "--count", f"{WAVE24_HEAD}..{AUDITED_HEAD}").strip())
    stat = git_text("diff", "--shortstat", WAVE24_HEAD, AUDITED_HEAD).strip()
    frozen = sorted(x for x in git_text(
        "diff", "--name-only", WAVE24_HEAD, AUDITED_HEAD, "--", *FROZEN_PATHSPEC).splitlines() if x)
    numstat = git_text("diff", "--numstat", WAVE24_HEAD, AUDITED_HEAD, "--", "docs/DECISIONS.md").strip()
    added = deleted = 0
    if numstat:
        a, d, _ = numstat.split(None, 2)
        added, deleted = int(a), int(d)
    diff_check = git_text("diff", "--check", WAVE24_HEAD, AUDITED_HEAD)
    local_remote = git_text("rev-parse", f"origin/{BRANCH}").strip() if git_ok("rev-parse", "--verify", f"origin/{BRANCH}") else None
    added_lines = git_text("diff", "--unified=0", WAVE24_HEAD, AUDITED_HEAD)
    token_hits = {}
    for name, rx in TOKEN_SHAPES.items():
        token_hits[name] = sum(1 for line in added_lines.splitlines()
                               if line.startswith("+") and not line.startswith("+++") and rx.search(line))
    return {
        "audited_head": AUDITED_HEAD,
        "audited_branch": BRANCH,
        "wave24_base": WAVE24_HEAD,
        "merge_base_is_exactly_wave24_head": base == WAVE24_HEAD,
        "range_commits": commits,
        "range_merge_commits": merges,
        "diff_shortstat": stat,
        "local_origin_branch_names_audited_head": local_remote == AUDITED_HEAD,
        "frozen_or_sealed_paths_changed_in_wave25_range": frozen,
        "readme_changed_in_wave25_range": sorted(x for x in git_text(
            "diff", "--name-only", WAVE24_HEAD, AUDITED_HEAD, "--", "README.md").splitlines() if x),
        "decision_log_added_lines_in_range": added,
        "decision_log_deleted_lines_in_range": deleted,
        "decision_log_append_only_in_range": deleted == 0,
        "git_diff_check_output": diff_check,
        "git_diff_check_clean": not diff_check.strip(),
        "token_shape_hits_in_added_range_lines": token_hits,
        "privacy_scan_of_added_range_lines_clean": not any(token_hits.values()),
    }


def terminal_green_audit() -> dict:
    ci = load_module(ROOT / "scripts" / "ci_validate.py", "_malha_w25audit_ci_validate")
    obs = load_json(TERMINAL_OBS)
    run = obs.get("run") or {}
    content = ci.content_tree_sha256(AUDITED_HEAD)
    jobs = obs.get("jobs") or []
    artifacts = obs.get("artifacts") or []
    receipt_rows = []
    expected_artifacts = {
        "extended": "validation-receipt-" + AUDITED_HEAD,
        "full": "validation-receipt-full-" + AUDITED_HEAD,
    }
    for tier, path in (("extended", RECEIPT_EXTENDED), ("full", RECEIPT_FULL)):
        data = path.read_bytes()
        receipt = json.loads(data)
        meta = next((a for a in artifacts if a.get("tier") == tier), {})
        test_step = next((s for s in receipt.get("steps", []) if s.get("step") == "test"), {})
        tests = test_step.get("tests") or {}
        skipped = tests.get("skipped") or []
        receipt_rows.append({
            "tier": tier,
            "path": str(path.relative_to(ROOT)),
            "sha256": hashlib.sha256(data).hexdigest(),
            "observation_receipt_sha256": meta.get("receipt_sha256"),
            "hash_matches_observation": hashlib.sha256(data).hexdigest() == meta.get("receipt_sha256"),
            "artifact_name": meta.get("artifact_name"),
            "artifact_name_expected": meta.get("artifact_name") == expected_artifacts[tier],
            "artifact_api_digest_matches_harvested_zip_bytes": meta.get("api_digest_matches_zip_bytes") is True,
            "artifact_unexpired_at_harvest": meta.get("expired") is False,
            "commit": receipt.get("commit"),
            "commit_is_audited_head": receipt.get("commit") == AUDITED_HEAD,
            "content_tree_sha256": receipt.get("content_tree_sha256"),
            "content_tree_matches_recomputed_audited_head": receipt.get("content_tree_sha256") == content,
            "ci_receipt_problems_against_audited_content": ci.receipt_problems(receipt, content),
            "all_steps_passed": receipt.get("all_steps_passed") is True,
            "steps_not_passed": receipt.get("steps_not_passed"),
            "tree_clean_before_and_after": receipt.get("tree_clean_before") is True and receipt.get("tree_clean_after") is True,
            "changed_by_validation": receipt.get("changed_by_validation"),
            "failing_tests": receipt.get("failing_tests"),
            "test_step_command": test_step.get("command"),
            "test_step_command_is_unfiltered_pytest": test_step.get("command") == "uv run pytest --junitxml=results/generated/ci/logs/junit.xml",
            "test_counts": {
                "collected": tests.get("collected"),
                "passed": tests.get("passed"),
                "failed": len(tests.get("failed") or []),
                "errors": len(tests.get("errors") or []),
                "skipped": len(skipped),
            },
            "extended_skips_are_only_known_pdftotext_h5_tests": (
                tier != "extended" or bool(skipped) and all(
                    str(x.get("test", "")).startswith("tests.test_h5_wording_qualification::")
                    and "pdftotext" in str(x.get("reason", "")) for x in skipped)),
        })
    other_runs = [r for r in obs.get("runs_listed_for_head_sha") or [] if r.get("id") != TERMINAL_RUN_ID]
    return {
        "audited_head_content_tree_sha256_recomputed": content,
        "run": run,
        "run_is_exact_terminal_success": run.get("id") == TERMINAL_RUN_ID
            and run.get("head_sha") == AUDITED_HEAD and run.get("head_branch") == BRANCH
            and run.get("path") == ".github/workflows/repro.yml"
            and run.get("status") == "completed" and run.get("conclusion") == "success",
        "jobs": [{"name": j.get("name"), "status": j.get("status"), "conclusion": j.get("conclusion")}
                 for j in jobs],
        "both_expected_jobs_completed_success": sorted(j.get("name") for j in jobs) == ["fresh-clone", "fresh-clone-tex"]
            and all(j.get("status") == "completed" and j.get("conclusion") == "success" for j in jobs),
        "other_runs_listed_at_exact_head": other_runs,
        "no_other_run_listed_at_exact_head": not other_runs,
        "remote_branch_head_at_harvest": obs.get("remote_branch_head_at_harvest"),
        "remote_branch_head_was_audited_head_at_harvest": obs.get("remote_branch_head_at_harvest") == AUDITED_HEAD,
        "receipts": receipt_rows,
        "exact_terminal_green_corroborated": bool(receipt_rows) and all(
            r["hash_matches_observation"] and r["artifact_name_expected"]
            and r["artifact_api_digest_matches_harvested_zip_bytes"] and r["artifact_unexpired_at_harvest"]
            and r["commit_is_audited_head"] and r["content_tree_matches_recomputed_audited_head"]
            and r["ci_receipt_problems_against_audited_content"] == []
            and r["all_steps_passed"] and r["steps_not_passed"] == []
            and r["tree_clean_before_and_after"] and r["changed_by_validation"] == []
            and r["failing_tests"] == [] and r["test_step_command_is_unfiltered_pytest"]
            and r["test_counts"]["failed"] == 0 and r["test_counts"]["errors"] == 0
            and r["extended_skips_are_only_known_pdftotext_h5_tests"]
            for r in receipt_rows),
        "boundary": {
            "github_hosted_success_is_not_third_party_execution": True,
            "not_independent_operator_or_arbitrary_machine_evidence": True,
            "not_release_closure_wave17_closure_or_publication": True,
            "not_container_reproduction_evidence": True,
        },
    }


def cutoff_report_audit(terminal: dict) -> dict:
    integration = read(W25_INTEGRATION)
    verifier = read(W25_VERIFIER)
    cutoff_m = re.search(r"report cutoff of \*\*([0-9T:.-]+Z)\*\*", integration)
    cutoff_text = cutoff_m.group(1) if cutoff_m else None
    cutoff = dt.datetime.fromisoformat(cutoff_text) if cutoff_text else None
    updated_text = (terminal.get("run") or {}).get("updated_at")
    updated = dt.datetime.fromisoformat(updated_text) if updated_text else None
    return {
        "integration_report_cutoff_utc": cutoff_text,
        "terminal_run_updated_utc": updated_text,
        "integration_report_was_cutoff_pending": "No terminal green or red claim is made" in integration
            and "still in progress" in integration,
        "terminal_success_postdates_cutoff": bool(cutoff and updated and updated > cutoff),
        "terminal_state_is_now_success_not_pending": terminal.get("run", {}).get("conclusion") == "success",
        "successor_must_not_repeat_pending_state": True,
        "this_successor_uses_terminal_green_run": str(TERMINAL_RUN_ID) in read(TERMINAL_OBS),
        "integration_top_level_terminal_wording_was_overforward":
            "its terminal state is reported in the validation section below" in integration
            and "No terminal green or red claim is made" in integration,
        "verifier_identifies_cutoff_stale_not_misreporting":
            "temporally stale" in verifier and "not evidence of misreporting" in verifier,
        "verifier_identifies_wording_blemish": "minor wording blemish" in verifier,
    }


def accepted_checkpoint_overlap_audit() -> dict:
    integration = read(W25_INTEGRATION)
    verifier = read(W25_VERIFIER)
    rows = []
    lane_files = {}
    for n, (lane, commit, decision) in enumerate(integration_checkpoint_rows(), 1):
        files = sorted(x for x in git_text("diff", "--name-only", WAVE24_HEAD, commit).splitlines() if x)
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
    count_m = re.search(r"found (\d+) shared paths beyond", verifier)
    verifier_count = int(count_m.group(1)) if count_m else None
    return {
        "accepted_checkpoint_rows": rows,
        "accepted_checkpoint_row_count": len(rows),
        "all_accepted_commits_present": bool(rows) and all(r["commit_present"] for r in rows),
        "all_accepted_commits_are_ancestors_of_audited_head": bool(rows) and all(r["ancestor_of_audited_head"] for r in rows),
        "no_accepted_checkpoint_moved_scientific_source_or_sealed_results":
            bool(rows) and all(not r["scientific_source_or_sealed_result_paths_changed"] for r in rows),
        "shared_evidence_control_paths_excluding_decision_log": shared,
        "shared_evidence_control_path_count": len(shared),
        "verifier_reported_shared_path_count": verifier_count,
        "shared_path_count_matches_verifier": verifier_count == len(shared),
        "verifier_count_differs_from_this_net_diff_recomputation": verifier_count is not None and verifier_count != len(shared),
        "counting_method_boundary": "this audit counts a path when the net git diff from the wave-24 base to each accepted worker head changes it in more than one lane; the verifier report does not state a different method",
        "integration_report_explicitly_admits_overlap": "does **not** mean ten independent scientific measurements" in integration,
        "verifier_bounds_acceptance_as_not_independent_science": "not independent scientific measurements" in verifier,
        "machine_assessment_boundary": "shared paths corroborate overlap; this machine audit does not prove epistemic independence or dependence",
    }


def receipt_node_id(name: str) -> str:
    """The pytest CLI spelling of a receipt's dotted module node id."""
    module, sep, rest = name.partition("::")
    if not module.startswith("tests."):
        return name
    return "tests/" + module.removeprefix("tests.").replace(".", "/") + ".py" + sep + rest


def repaired_defects_audit(terminal: dict) -> dict:
    proof_mod = load_module(ROOT / "scripts" / "thirdparty_execution_proof.py", "_malha_w25audit_thirdparty")
    ft = load_module(ROOT / "results" / "ci" / "final_head_tests.py", "_malha_w25audit_final_head_tests")
    proof = load_json(PROOF)
    rehearsal = load_json(REHEARSAL)
    missing_src = read(ROOT / "scripts" / "v22_missing_cells.py")
    node_rows = []
    for node in EXPECTED_REPAIRED_NODES:
        file_part, test_name = node.split("::", 1)
        text = read(ROOT / file_part)
        node_rows.append({"node": node, "file": file_part, "test_function_present": f"def {test_name}(" in text})
    try:
        red = ft.evidence("w24")
        red_problems = red.get("problems")
        red_failing = red.get("failing_tests")
        red_failing_cli = [receipt_node_id(x) for x in red_failing or []]
        red_verdict = red.get("verdict")
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, AttributeError, subprocess.SubprocessError) as exc:  # defensive: the audit records rather than hides the failure
        red_problems, red_failing, red_failing_cli, red_verdict = [f"{type(exc).__name__}: {exc}"], None, None, None
    return {
        "exact_regression_nodes": node_rows,
        "all_exact_regression_node_functions_present": all(r["test_function_present"] for r in node_rows),
        "wave24_red_evidence": {
            "verdict": red_verdict,
            "problems": red_problems,
            "failing_tests": red_failing,
            "failing_tests_as_pytest_cli_nodes": red_failing_cli,
            "archived_red_evidence_current": red_problems == [] and red_verdict == "final_head_run_red_stored",
            "failing_tests_are_the_wave24_five": red_failing_cli == list(EXPECTED_REPAIRED_NODES),
        },
        "thirdparty_execution_proof": {
            "artifact_problems": proof_mod.artifact_problems(),
            "committed_readiness_sha256": (proof.get("readiness_packet") or {}).get("sha256"),
            "recomputed_readiness_sha256": sha256_file(READINESS),
            "hash_binding_current": (proof.get("readiness_packet") or {}).get("sha256") == sha256_file(READINESS),
        },
        "final_head_export_rehearsal": {
            "all_as_expected": rehearsal.get("all_as_expected"),
            "bundle_count": len(rehearsal.get("bundles") or []),
            "hosted_red_control_present": any(
                "hosted row is green in every verdict input" in c.get("control", "") and c.get("as_expected")
                for b in rehearsal.get("bundles", []) for c in b.get("import_controls", [])),
        },
        "missing_cells_clock_isolation": {
            "journal_accepts_caller_clock": "def journal(row: dict, ts_epoch: float | None = None)" in missing_src,
            "window_probe_uses_invocation_clock": "ts_epoch=clock()" in missing_src,
        },
        "hosted_terminal_receipts_show_no_failure_in_unfiltered_suite":
            terminal["exact_terminal_green_corroborated"] is True
            and all(r["test_step_command_is_unfiltered_pytest"] and r["test_counts"]["failed"] == 0
                    and r["test_counts"]["errors"] == 0 for r in terminal["receipts"]),
        "scientific_boundary": "these are evidence-engineering defect repairs and exact hosted validation facts, not new scientific measurements",
    }


def boundary_audit() -> dict:
    container_mod = load_module(ROOT / "scripts" / "hosted_container_exactw24_full_execution.py", "_malha_w25audit_container")
    owner_mod = load_module(ROOT / "scripts" / "owner_fp_hf_endgame.py", "_malha_w25audit_owner")
    verifier = read(W25_VERIFIER)
    container = load_json(CONTAINER_BINDING)
    owner = load_json(OWNER_BINDER)
    counts = container.get("counts_as") or {}
    owner_summary = owner.get("owner_decision_vacuum_summary") or {}
    owner_non_actions = owner.get("non_actions") or {}
    upload_receipt = ROOT / "release" / "hf-v2.2" / "UPLOAD_RECEIPT.json"
    ci = load_module(ROOT / "scripts" / "ci_validate.py", "_malha_w25audit_boundary_ci_validate")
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
    return {
        "container": {
            "artifact_problems": container_mod.artifact_problems(),
            "counts_as": counts,
            "worlds_regenerated": (container.get("receipt_facts") or {}).get("worlds_regenerated"),
            "worlds_matching": (container.get("receipt_facts") or {}).get("worlds_matching"),
            "narrow_boundaries_held": counts.get("exact_wave24_integrated_head_full_pool_container_reproduction") is True
                and counts.get("full_pool_reproduction") is True
                and counts.get("third_party_execution") is False
                and counts.get("independent_operator_execution") is False
                and counts.get("arbitrary_machine_execution") is False
                and counts.get("exact_wave23_integrated_head_execution") is False
                and counts.get("evidence_for_later_commits") is False
                and counts.get("whole_repository_validation") is False,
        },
        "owner_fp_hf": {
            "check_problems": owner_mod.check(),
            "status": owner.get("status"),
            "summary": owner_summary,
            "open_state_preserved": owner_summary.get("state") == "all_owner_items_open_all_external_slots_unfilled_all_attestations_unsupplied",
            "no_action_flags_all_false": all(v is False for v in owner_non_actions.values()),
        },
        "release_wave17_publication": {
            "verifier_says_release_ordering_stale_open": "Release ordering remains STALE/OPEN" in verifier,
            "verifier_says_wave17_open": "Wave 17 remains open" in verifier,
            "upload_receipt_absent": not upload_receipt.exists(),
            "ancestor_source_hash_present_in_verifier": "ff47424db0b703f8fad47f864426ba9cdaf36010" in verifier,
            "active_ci_receipts_are_historical_not_audited_head": all(
                not row["names_audited_head"] and not row["content_matches_audited_head"]
                for row in active_receipts),
            "release_closure_record_is_historical_not_audited_head": closure.get("source_commit") != AUDITED_HEAD,
            "openlayer_model_asserts_no_release_closed_claim": closed_claim.get("currently_asserted_by_this_model") is False,
            "historical_receipt_and_closure_commits_are_ancestors": all(
                git_ok("merge-base", "--is-ancestor", commit, AUDITED_HEAD)
                for commit in {row["commit"] for row in active_receipts} | {closure.get("source_commit")}),
        },
        "release_ordering_facts": {
            "audited_head_content_tree_sha256": audited_content,
            "active_ci_receipts": active_receipts,
            "release_closure_source_commit": closure.get("source_commit"),
            "release_closure_verdict_at_its_historical_source": closure.get("verdict"),
            "openlayer_release_closed_claim_authority": closed_claim.get("authority"),
            "openlayer_required_terminal_artifacts": closed_claim.get("requires_terminal_artifacts"),
        },
        "boundary_reading": "green hosted validation at the wave-25 head does not close release ordering, wave 17, owner/adjudication debt, reproduction debt or publication readiness",
    }


def job_aware_correction_audit() -> dict:
    ft = load_module(ROOT / "results" / "ci" / "final_head_tests.py", "_malha_w25audit_jobaware_final_head_tests")
    trigger_mod = load_module(ROOT / "scripts" / "hosted_validation_w25_trigger_red_evidence.py", "_malha_w25audit_trigger")
    binding = load_json(TRIGGER_BINDING)
    legacy_success = {"id": CONTAINER_RUN_ID, "head_sha": "x", "status": "completed", "conclusion": "success", "jobs": []}
    pinned = {"id": TRIGGER_RED_RUN_ID, "head_sha": "x", "status": "completed", "conclusion": "failure",
              "jobs": [{"name": "fresh-clone", "conclusion": "failure"}]}
    pin = {"run_id": TRIGGER_RED_RUN_ID, "final_head": "x"}
    j = ft.judge([pinned, legacy_success], {}, pin, "0" * 64)
    other_block = binding.get("other_runs_of_the_commit") or {}
    schema2 = binding.get("schema") == "malha-hosted-validation-w25-trigger-red/2"
    observed_not_green = (other_block.get("observed_not_green") if schema2
                          else binding.get("other_runs_of_the_commit_not_green"))
    jobs_unobserved = (other_block.get("success_with_job_detail_not_stored") if schema2
                       else binding.get("other_runs_of_the_commit_jobs_unobserved"))
    not_shown_green = (other_block.get("not_proven_green_at_job_detail_standard") if schema2
                       else binding.get("other_runs_of_the_commit_not_shown_green"))
    return {
        "trigger_binding_artifact_problems": trigger_mod.artifact_problems(),
        "trigger_binding_schema": binding.get("schema"),
        "trigger_binding_legacy_field_replaced": schema2 and "other_runs_of_the_commit_not_green" not in binding,
        "binding_other_runs_not_green": observed_not_green,
        "binding_other_runs_jobs_unobserved": jobs_unobserved,
        "binding_other_runs_not_shown_green": not_shown_green,
        "successful_container_run_not_misnamed_not_green": CONTAINER_RUN_ID not in (observed_not_green or []),
        "legacy_success_classification_in_memory": {
            "not_green": j.get("other_runs_of_the_commit_not_green"),
            "jobs_unobserved": j.get("other_runs_of_the_commit_jobs_unobserved"),
            "not_shown_green": j.get("other_runs_of_the_commit_not_shown_green"),
        },
        "fresh_intake_reads_other_run_jobs": "fe._detail(r.get(\"id\"), api)" in read(ROOT / "results" / "ci" / "final_head_tests.py"),
        "ordinary_validation_red_verdict_preserved": binding.get("verdict") == "red" and binding.get("tests_verdict") == "red",
        "boundary": "the correction is classificatory only; it does not make the container run validation evidence or the ordinary red run green",
    }


def verifier_omission_audit(cutoff: dict, jobaware: dict, overlap: dict) -> dict:
    verifier = read(W25_VERIFIER)
    findings = re.findall(r"^\d+\. ", verifier, re.MULTILINE)
    return {
        "verifier_numbered_item_count": len(findings),
        "verifier_names_job_aware_misclassification": "job-aware" in verifier and str(CONTAINER_RUN_ID) in verifier,
        "verifier_names_cutoff_stale_report_handling": "cutoff report" in verifier and str(TERMINAL_RUN_ID) in verifier,
        "job_aware_correction_now_implemented": jobaware["successful_container_run_not_misnamed_not_green"] is True
            and jobaware["trigger_binding_artifact_problems"] == [],
        "cutoff_correction_now_implemented_in_successor_artifact": cutoff["this_successor_uses_terminal_green_run"] is True
            and cutoff["terminal_state_is_now_success_not_pending"] is True,
        "shared_path_count_discrepancy_visible": overlap["verifier_count_differs_from_this_net_diff_recomputation"] is True,
        "shared_path_count_discrepancy_reading": "the verifier says 14 shared non-decision paths; this audit's stated net-diff method recomputes 13, so the exact count/method is a reporting blemish while the overlap qualification itself remains corroborated",
        "additional_focused_omission_found": "durable in-repository terminal-green audit artifact was absent before this lane",
        "omission_is_reporting_evidence_hygiene_not_a_verifier_falsehood": True,
        "owning_d338_entry_present": bool(decision_entry(DECISION)),
    }


def guards(h: dict) -> list[dict]:
    term = h["terminal_green_evidence"]
    cutoff = h["cutoff_stale_report_handling"]
    repairs = h["five_repaired_defects_challenge"]
    overlap = h["accepted_lane_overlap"]
    bounds = h["release_container_owner_boundaries"]
    jobaware = h["job_aware_misclassification_correction"]
    omissions = h["verifier_omissions_and_dispositions"]
    rows = [
        ("terminal_green_exactly_corroborated",
         term["run_is_exact_terminal_success"] and term["both_expected_jobs_completed_success"]
         and term["no_other_run_listed_at_exact_head"] and term["remote_branch_head_was_audited_head_at_harvest"]
         and term["exact_terminal_green_corroborated"],
         "the exact hosted run, both jobs, artifact digests and both receipts agree on the audited head/content and are green"),
        ("terminal_green_not_overread",
         all(term["boundary"].values()),
         "the green result remains hosted validation evidence only, not third-party/container/release/wave-17/publication evidence"),
        ("cutoff_pending_report_is_superseded_not_repeated",
         cutoff["integration_report_was_cutoff_pending"] and cutoff["terminal_success_postdates_cutoff"]
         and cutoff["terminal_state_is_now_success_not_pending"] and cutoff["verifier_identifies_cutoff_stale_not_misreporting"],
         "the integration cutoff was honest then, but this successor artifact uses terminal success rather than repeating pending state"),
        ("five_repaired_defects_visible_without_erasing_red",
         repairs["all_exact_regression_node_functions_present"]
         and repairs["wave24_red_evidence"]["archived_red_evidence_current"]
         and repairs["wave24_red_evidence"]["failing_tests_are_the_wave24_five"]
         and repairs["thirdparty_execution_proof"]["artifact_problems"] == []
         and repairs["thirdparty_execution_proof"]["hash_binding_current"] is True
         and repairs["final_head_export_rehearsal"]["all_as_expected"] is True
         and repairs["final_head_export_rehearsal"]["hosted_red_control_present"] is True
         and all(repairs["missing_cells_clock_isolation"].values())
         and repairs["hosted_terminal_receipts_show_no_failure_in_unfiltered_suite"],
         "the wave-24 red evidence remains archived while the repair controls and terminal green unfiltered receipts hold"),
        ("accepted_lane_overlap_recomputed",
         overlap["accepted_checkpoint_row_count"] == 10 and overlap["all_accepted_commits_present"]
         and overlap["all_accepted_commits_are_ancestors_of_audited_head"]
         and overlap["no_accepted_checkpoint_moved_scientific_source_or_sealed_results"]
         and overlap["shared_evidence_control_path_count"] > 0
         and overlap["verifier_count_differs_from_this_net_diff_recomputation"] is True
         and overlap["integration_report_explicitly_admits_overlap"]
         and overlap["verifier_bounds_acceptance_as_not_independent_science"],
         "ten accepted lanes are real ancestors but share evidence-engineering surfaces; the net-diff recount exposes a one-path count discrepancy in the verifier without rescuing independent-science claims"),
        ("release_container_owner_boundaries_preserved",
         bounds["container"]["artifact_problems"] == [] and bounds["container"]["narrow_boundaries_held"] is True
         and bounds["owner_fp_hf"]["check_problems"] == [] and bounds["owner_fp_hf"]["open_state_preserved"] is True
         and bounds["owner_fp_hf"]["no_action_flags_all_false"] is True
         and all(bounds["release_wave17_publication"].values()),
         "container progress remains narrow; owner/external/adjudication state remains open; release/wave-17/publication boundaries remain explicit"),
        ("job_aware_misclassification_corrected_conservatively",
         jobaware["trigger_binding_artifact_problems"] == []
         and jobaware["successful_container_run_not_misnamed_not_green"] is True
         and jobaware["binding_other_runs_jobs_unobserved"] == [CONTAINER_RUN_ID]
         and jobaware["ordinary_validation_red_verdict_preserved"] is True
         and jobaware["fresh_intake_reads_other_run_jobs"] is True,
         "the successful container workflow is no longer misnamed not-green, while the ordinary validation run remains red"),
        ("frozen_privacy_and_append_only_compliance",
         h["scope"]["frozen_or_sealed_paths_changed_in_wave25_range"] == []
         and h["scope"]["decision_log_append_only_in_range"] is True
         and h["scope"]["git_diff_check_clean"] is True
         and h["scope"]["privacy_scan_of_added_range_lines_clean"] is True
         and all(row["email_shape_count"] == 0 and row["machine_home_path_count"] == 0
                 for row in h["sources"].values()),
         "the audited range moved no frozen/sealed input, append-only shape holds, and committed evidence copies carry no privacy-shaped strings"),
        ("verifier_omissions_are_visible_and_bounded",
         omissions["verifier_names_job_aware_misclassification"] is True
         and omissions["verifier_names_cutoff_stale_report_handling"] is True
         and omissions["job_aware_correction_now_implemented"] is True
         and omissions["cutoff_correction_now_implemented_in_successor_artifact"] is True
         and omissions["owning_d338_entry_present"] is True,
         "the two numbered successor items are corrected here; the durable-artifact omission is evidence hygiene, not a verifier falsehood"),
    ]
    return [{"id": rid, "holds": bool(ok), "what": what} for rid, ok, what in rows]


def build() -> dict:
    terminal = terminal_green_audit()
    cutoff = cutoff_report_audit(terminal)
    jobaware = job_aware_correction_audit()
    overlap = accepted_checkpoint_overlap_audit()
    h = {
        "schema": SCHEMA,
        "decision": DECISION,
        "lane": LANE,
        "status": "post_hoc_hostile_audit_with_smallest_corrections",
        "what": "hostile audit of wave-25 ready integration/verifier evidence, terminal-green cutoff handling, overlap, boundaries and job-aware run classification",
        "audit_boundary": {
            "audited_object_is_exact_wave25_head_not_validation_of_this_worker_head": True,
            "episode_run": False,
            "world_built": False,
            "model_or_provider_called": False,
            "network_contacted_by_build_or_check": False,
            "container_started": False,
            "owner_decision_made": False,
            "external_report_edited_in_place": False,
            "frozen_file_or_sealed_input_edited": False,
        },
        "sources": source_rows(),
        "scope": scope_audit(),
        "terminal_green_evidence": terminal,
        "cutoff_stale_report_handling": cutoff,
        "five_repaired_defects_challenge": repaired_defects_audit(terminal),
        "accepted_lane_overlap": overlap,
        "release_container_owner_boundaries": boundary_audit(),
        "job_aware_misclassification_correction": jobaware,
        "verifier_omissions_and_dispositions": verifier_omission_audit(cutoff, jobaware, overlap),
        "remaining_boundaries": [
            "this artifact does not close wave 17, release ordering, owner/adjudication/external-evidence debt or publication debt",
            "terminal green hosted validation is not third-party, independent-operator, arbitrary-machine or container reproduction evidence",
            "exact wave-24 container reproduction remains narrow one-runner evidence and is not later-commit validation",
            "the accepted wave-25 checkpoints overlap evidence engineering and are not independent scientific measurements",
            "this worker head itself is not validated by the audited wave-25 receipts",
        ],
    }
    h["guards"] = guards(h)
    return h


def bullet_rows(rows: list[dict]) -> list[str]:
    return [f"- `{r['id']}`: **{'holds' if r['holds'] else 'FAILS'}** — {r['what']}" for r in rows]


def render(h: dict) -> str:
    term = h["terminal_green_evidence"]
    overlap = h["accepted_lane_overlap"]
    jobaware = h["job_aware_misclassification_correction"]
    lines = [
        "# Wave-25 ready verifier/integration hostile audit",
        "",
        "Generated by `scripts/w25_ready_verifier_integration_audit.py`; do not edit by hand.",
        "",
        f"Audited head: `{AUDITED_HEAD}` on `{BRANCH}`. This artifact is post hoc evidence hygiene, not validation of the later worker head.",
        "",
        "## Hostile readings made machine-visible",
        "",
        f"- Terminal hosted run `{TERMINAL_RUN_ID}` is exactly at the audited head, completed success in both expected jobs, with no other run listed at that head; receipt-level corroboration: `{term['exact_terminal_green_corroborated']}`.",
        "- The integration report was honestly cutoff-pending, but terminal success postdates the cutoff; this successor artifact does not repeat the pending state.",
        f"- Accepted lanes: `{overlap['accepted_checkpoint_row_count']}`; net-diff shared evidence-control paths excluding the decision log: `{overlap['shared_evidence_control_path_count']}` (verifier report count `{overlap['verifier_reported_shared_path_count']}`, a visible one-path count/method discrepancy); scientific/sealed paths moved by accepted lanes: `{sum(len(r['scientific_source_or_sealed_result_paths_changed']) for r in overlap['accepted_checkpoint_rows'])}`.",
        f"- Job-aware correction: container run `{CONTAINER_RUN_ID}` is observed-not-green list `{jobaware['binding_other_runs_not_green']}`, job-detail-unstored/not-proven-green list `{jobaware['binding_other_runs_jobs_unobserved']}` under binding schema `{jobaware['trigger_binding_schema']}`; ordinary validation remains red.",
        "",
        "## Guards",
        "",
        *bullet_rows(h["guards"]),
        "",
        "## Boundary",
        "",
        "This audit does not close wave 17, release ordering, owner decisions, human adjudication, external evidence, reproduction debt, publication or arXiv readiness. Terminal green hosted validation is exact and strong for the audited wave-25 head, but it is not third-party, independent-operator, arbitrary-machine or container reproduction evidence. Exact wave-24 hosted full-pool container evidence remains narrow one-runner evidence. The normalized report copies replace machine home paths and e-mail-shaped strings only. The committed terminal observation and receipts are audit evidence inputs harvested once; build and check perform no network access.",
    ]
    return "\n".join(lines) + "\n"


def outputs() -> dict[Path, str]:
    h = build()
    bad = [g["id"] for g in h["guards"] if not g["holds"]]
    if bad:
        raise SystemExit("w25 ready verifier/integration audit guard failure: " + ", ".join(bad))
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
        print("w25 ready verifier/integration audit: committed outputs are current")
        return 0
    for path, text in outs.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        print(f"wrote {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
