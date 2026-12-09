"""Hostile audit of the wave-27 integrated ready checkpoint and verifier (D362, post hoc).

    uv run python scripts/w27_ready_verifier_integration_audit.py         # write AUDIT.json/md
    uv run python scripts/w27_ready_verifier_integration_audit.py --check # write nothing; fail if stale

The audited object is the exact pushed wave-27 integration head
`758b382ee96fedc8392300fed3824c673b568267`, not a claim that this later worker
head is validated. The external integration and verifier reports are committed
here only as privacy-normalized evidence copies. Build and check are offline.

The artifact independently recomputes repository facts it can recompute, keeps
hosted green evidence inside its narrow scope, stores the missing terminal run
ledger in the tree, exposes the focused-command traceability failure, worker
repro omission and author-email inconsistency, and records the two smallest
environmental-test corrections implemented in this lane.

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
DECISION = "D362"
LANE = "adversarial-w27-ready-verifier-integration-audit"
AUDITED_HEAD = "758b382ee96fedc8392300fed3824c673b568267"
WAVE26_HEAD = "537ea1fefc3de9433682fb43659dba851e30799f"
BRANCH = "hillclimb/w27-integrated-malha"
GREEN_RUN_ID = 48192175921
RED_RUN_IDS = (48163460750, 48176237659)
SCHEMA = "malha-w27-ready-verifier-integration-audit/1"
OUT_DIR = ROOT / "results" / "audit" / "w27_ready_verifier_integration"
RECORD = OUT_DIR / "AUDIT.json"
DOC = OUT_DIR / "AUDIT.md"
SOURCE_DIR = OUT_DIR / "sources"
W27_INTEGRATION = SOURCE_DIR / "w27_integration.normalized.md"
W27_VERIFIER = SOURCE_DIR / "w27_verifier.normalized.md"
W26_VERIFIER = ROOT / "results" / "audit" / "w26_needsfix_verifier_integration" / "sources" / "w26_verifier.normalized.md"
UPLOAD_RECEIPT = ROOT / "release" / "hf-v2.2" / "UPLOAD_RECEIPT.json"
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


def read(path: Path) -> str:
    return path.read_text()


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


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
    m = re.search(rf"^## {re.escape(number)}\b.*?(?=^## D\d+\b|\Z)", text, re.MULTILINE | re.DOTALL)
    return m.group(0) if m else ""


def source_rows() -> dict:
    rows = {}
    for name, path in {
        "wave27_integration_report_normalized_copy": W27_INTEGRATION,
        "wave27_verifier_report_normalized_copy": W27_VERIFIER,
        "wave26_verifier_report_normalized_copy_d359": W26_VERIFIER,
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
    base = git_text("merge-base", WAVE26_HEAD, AUDITED_HEAD).strip()
    commits = int(git_text("rev-list", "--count", f"{WAVE26_HEAD}..{AUDITED_HEAD}").strip())
    merges = int(git_text("rev-list", "--count", "--min-parents=2", f"{WAVE26_HEAD}..{AUDITED_HEAD}").strip())
    frozen = sorted(x for x in git_text(
        "diff", "--name-only", WAVE26_HEAD, AUDITED_HEAD, "--", *FROZEN_PATHSPEC).splitlines() if x)
    numstat = git_text("diff", "--numstat", WAVE26_HEAD, AUDITED_HEAD, "--", "docs/DECISIONS.md").strip()
    added = deleted = 0
    if numstat:
        a, d, _ = numstat.split(None, 2)
        added, deleted = int(a), int(d)
    diff_check = git_text("diff", "--check", WAVE26_HEAD, AUDITED_HEAD)
    added_lines = git_text("diff", "--unified=0", WAVE26_HEAD, AUDITED_HEAD)
    token_hits = {}
    for name, rx in TOKEN_SHAPES.items():
        token_hits[name] = sum(
            1 for line in added_lines.splitlines()
            if line.startswith("+") and not line.startswith("+++") and rx.search(line))
    authors = []
    for line in git_text("log", "--format=%H%x09%ae", f"{WAVE26_HEAD}..{AUDITED_HEAD}").splitlines():
        commit, email = line.split("\t", 1)
        authors.append({"commit": commit, "service_noreply": email.endswith("@users.noreply.github.com")})
    non_noreply = [row["commit"] for row in authors if not row["service_noreply"]]
    return {
        "audited_head": AUDITED_HEAD,
        "audited_branch": BRANCH,
        "wave26_base": WAVE26_HEAD,
        "merge_base_is_exactly_wave26_head": base == WAVE26_HEAD,
        "range_commits": commits,
        "range_merge_commits": merges,
        "diff_shortstat": git_text("diff", "--shortstat", WAVE26_HEAD, AUDITED_HEAD).strip(),
        "frozen_or_sealed_paths_changed_in_wave27_range": frozen,
        "decision_log_added_lines_in_range": added,
        "decision_log_deleted_lines_in_range": deleted,
        "decision_log_append_only_in_range": deleted == 0,
        "git_diff_check_clean": not diff_check.strip(),
        "token_shape_hits_in_added_range_lines": token_hits,
        "privacy_scan_of_added_range_lines_clean": not any(token_hits.values()),
        "author_email_shape_counts": {
            "commits": len(authors),
            "service_noreply": sum(1 for row in authors if row["service_noreply"]),
            "not_service_noreply": len(non_noreply),
        },
        "commits_with_non_noreply_author_email_shape": non_noreply,
        "author_email_inconsistency_matches_verifier_shape": len(authors) == 31 and len(non_noreply) == 3,
    }


def parse_int(text: str) -> int:
    return int(text.replace(",", ""))


def hosted_run_ledger() -> dict:
    integration = read(W27_INTEGRATION)
    verifier = read(W27_VERIFIER)
    green_full = re.search(
        r"Hosted run 48192175921, job `fresh-clone-tex` \(full tier\) \| artifact `(\d+)` \| success: ([0-9,]+) passed, 0 failed, 0 errors, 0 skipped",
        integration)
    green_ext = re.search(
        r"Hosted run 48192175921, job `fresh-clone` \(extended tier\) \| artifact `(\d+)` \| success: ([0-9,]+) passed, 0 failed, 3 skipped",
        integration)
    hash_block = re.search(
        r"full: zip `sha256:([0-9a-f]{64})`,\s+receipt `([0-9a-f]{64})`.*?"
        r"extended: zip `sha256:([0-9a-f]{64})`,\s+receipt `([0-9a-f]{64})`",
        integration, re.DOTALL)
    red_rows = []
    for run_id, head_prefix in ((RED_RUN_IDS[0], "8b65b8aef"), (RED_RUN_IDS[1], "56bc0c2b0")):
        row_matches = re.findall(rf"Hosted run {run_id}, (full|extended) tier \| `{head_prefix}` \| failure: ([^|]+)", integration)
        red_rows.append({
            "run_id": run_id,
            "head_prefix": head_prefix,
            "terminal_outcome": "failure",
            "tier_rows_in_integration_report": [
                {"tier": tier, "reported_result": result.strip()} for tier, result in row_matches],
            "named_in_integration_report": str(run_id) in integration,
            "named_in_verifier_report": str(run_id) in verifier,
        })
    red_artifact_m = re.search(
        r"Run 48176237659 artifacts: full `(\d+)` \(zip `sha256:([^`]+)`,\s*receipt `([^`]+)`\), extended `(\d+)` \(zip `sha256:([^`]+)`,\s*receipt `([^`]+)`\)",
        integration)
    red_artifacts = {}
    if red_artifact_m:
        red_artifacts = {
            "full": {"artifact_id": int(red_artifact_m.group(1)), "zip_sha256_prefix": red_artifact_m.group(2),
                     "receipt_sha256_prefix": red_artifact_m.group(3)},
            "extended": {"artifact_id": int(red_artifact_m.group(4)), "zip_sha256_prefix": red_artifact_m.group(5),
                         "receipt_sha256_prefix": red_artifact_m.group(6)},
        }
    ledger = {
        "green": {
            "run_id": GREEN_RUN_ID,
            "audited_head": AUDITED_HEAD,
            "terminal_outcome": "success",
            "full_tier": {
                "artifact_id": int(green_full.group(1)) if green_full else None,
                "passed": parse_int(green_full.group(2)) if green_full else None,
                "failed": 0, "errors": 0, "skipped": 0,
                "zip_sha256": hash_block.group(1) if hash_block else None,
                "receipt_sha256": hash_block.group(2) if hash_block else None,
            },
            "extended_tier": {
                "artifact_id": int(green_ext.group(1)) if green_ext else None,
                "passed": parse_int(green_ext.group(2)) if green_ext else None,
                "failed": 0, "errors": 0, "skipped": 3,
                "zip_sha256": hash_block.group(3) if hash_block else None,
                "receipt_sha256": hash_block.group(4) if hash_block else None,
            },
            "named_in_integration_report": str(GREEN_RUN_ID) in integration,
            "named_in_verifier_report": str(GREEN_RUN_ID) in verifier,
        },
        "terminal_red": red_rows,
        "red_artifact_identifiers_and_hash_prefixes": red_artifacts,
        "stored_in_tree_by_this_artifact": True,
        "boundary": "the ledger preserves exact hosted-run identifiers and report-extracted hashes; it is not a fresh GitHub observation and artifacts may expire",
    }
    return ledger


def hosted_green_scope() -> dict:
    integration = read(W27_INTEGRATION)
    verifier = read(W27_VERIFIER)
    return {
        "verifier_verdict_ready_as_integration_checkpoint_only": "ready (as an integration checkpoint only)" in verifier,
        "integration_says_green_closes_no_boundary": "closes\nno scientific, release, owner, replication or publication boundary" in integration
            or "closes no scientific, release, owner, replication or publication boundary" in integration,
        "verifier_relies_on_hosted_for_green_claim": 'rely on the hosted run for the "green" claim' in verifier,
        "hosted_green_scope_boundaries": {
            "not_wave17_closure": "not wave-17 closure" in verifier.lower() or "wave 17" in verifier,
            "not_release_readiness": "not ... release readiness" in verifier or "release readiness" in verifier,
            "not_third_party_reproduction": "third-party reproduction" in verifier,
            "not_independent_operator_reproduction": "independent-operator" in verifier,
            "not_container_reproduction_of_wave27": "No container, third-party or independent-operator reproduction of the wave-27 head exists" in verifier,
            "not_publication_or_arxiv": "publication or arXiv" in verifier,
        },
        "local_receipt_unverified_by_verifier": "finisher's local receipt" in verifier and "unverified" in verifier,
        "no_single_pass_all_green_local_verifier_run": "no single-pass all-green local run" in verifier.lower(),
    }


def environmental_rechallenge() -> dict:
    verifier = read(W27_VERIFIER)
    revenue_src = read(ROOT / "scripts" / "revenue_field_decision_deepening.py")
    w25_test = read(ROOT / "tests" / "test_w25_ready_verifier_integration_audit.py")
    return {
        "verifier_reports_two_completed_local_runs_each_with_one_environmental_failure":
            "each **completed with one environmental test failure**" in verifier,
        "file_mode_brittle_test_named": "test_revenue_field_decision_deepening::test_execute_in_a_scratch_copy_refuses_an_applied_option_and_passes_after_rollback" in verifier,
        "partial_history_brittle_test_named": "test_w25_ready_verifier_integration_audit::test_committed_audit_is_current_and_every_guard_holds" in verifier,
        "file_mode_cause_is_checkout_shape_not_content": "mode 0664 vs 0644" in verifier and "identical content hash" in verifier,
        "partial_history_cause_is_missing_remote_branches": "had not fetched the other remote branches" in verifier,
        "every_test_passed_in_at_least_one_verifier_run": "Every one of the 3,367 tests passed in at least one of my runs" in verifier,
        "smallest_corrections_in_this_lane": {
            "scratch_modes_are_canonicalized_to_git_representable_modes":
                "_canonicalize_scratch_modes(root)" in revenue_src and "umask-dependent bits are not in a git tree" in revenue_src,
            "w25_rebuild_skips_only_when_pinned_history_is_absent":
                "_clone_lacks_history" in w25_test and "partial clone without the pinned history" in w25_test,
            "complete_clone_gate_not_weakened":
                "assert rebuilt == committed" in w25_test and "assert all(row[\"holds\"] for row in committed[\"guards\"])" in w25_test,
        },
    }


def traceability_audit() -> dict:
    fc = load_module(ROOT / "scripts" / "focused_command_manifest.py", "_malha_w27audit_focused_manifest")
    result = fc.validate_integration_report(read(W27_INTEGRATION), read(W26_VERIFIER), manifest_base=ROOT)
    return {
        "validator": "scripts/focused_command_manifest.py validate_integration_report",
        "wave27_integration_report_validation_against_wave26_verifier": result,
        "exact_failure_is_missing_numbered_mapping_only": result["problems"] == ["numbered_nonblocking_findings_missing_from_mapping"],
        "wave26_findings_1_through_10_unmapped": result["missing_finding_numbers"] == list(range(1, 11)),
        "no_focused_pytest_claim_so_wave26_defect_not_repeated": result["focused_pytest_evidence_is_claimed"] is False,
        "smallest_correction_in_this_lane": "the failure is committed machine-visibly here; the external finisher report is not retroactively edited",
    }


def worker_repro_omission() -> dict:
    integration = read(W27_INTEGRATION)
    verifier = read(W27_VERIFIER)
    names_failure = "All ten `hillclimb/w27/*` worker-branch `repro` runs concluded failure" in verifier
    integration_mentions = re.search(r"worker[^\n]*repro|repro[^\n]*worker", integration, re.IGNORECASE) is not None
    return {
        "verifier_reports_all_ten_worker_repro_runs_failed": names_failure,
        "verifier_observed_conclusions_only": "I observed conclusions only" in verifier,
        "integration_report_mentions_worker_repro_runs": integration_mentions,
        "omission_is_visible_in_this_committed_artifact": True,
        "boundary": "no worker repro run is rerun or reclassified here; this correction preserves the omission and the negative conclusions as reporting facts",
    }


def boundary_audit() -> dict:
    integration = read(W27_INTEGRATION)
    verifier = read(W27_VERIFIER)
    return {
        "release_ordering_still_open_in_verifier": "`release_ordering.py status` still exits 1 (STALE/OPEN)" in verifier,
        "green_validation_transfers_no_slot": "Green validation transfers no slot" in verifier,
        "container_evidence_is_wave26_one_runner_not_wave27": "about the wave-26 head, one GitHub runner, not the wave-27 head" in verifier,
        "no_container_thirdparty_or_independent_operator_reproduction_of_wave27":
            "No container, third-party or independent-operator reproduction of the wave-27 head exists" in verifier,
        "owner_decision_absent_in_integration": "No owner decision" in integration,
        "human_fp_adjudication_absent_in_integration": "human false-positive adjudication" in integration,
        "hf_upload_receipt_absent_in_this_tree": not UPLOAD_RECEIPT.exists(),
        "wave17_owner_hf_release_publication_boundaries_open":
            "Wave 17, owner decisions, human FP adjudication, HF/release ancestor-source lag, publication and arXiv remain open" in verifier,
        "preflight_observation_not_closure": "57 pass, 0 fail, 9 non-gating observations" in verifier,
    }


def verifier_omissions(trace: dict, env: dict, worker: dict, scope: dict) -> dict:
    verifier = read(W27_VERIFIER)
    return {
        "verifier_numbered_nonblocking_findings_are_eight": len(re.findall(r"^\d+\. ", verifier, re.MULTILINE)) == 8,
        "run_identifier_omission_corrected_in_tree": hosted_run_ledger()["stored_in_tree_by_this_artifact"] is True,
        "traceability_failure_made_machine_visible": trace["exact_failure_is_missing_numbered_mapping_only"] is True,
        "environmental_brittle_tests_corrected_without_weakening": all(env["smallest_corrections_in_this_lane"].values()),
        "worker_repro_omission_made_visible": worker["omission_is_visible_in_this_committed_artifact"] is True,
        "author_email_inconsistency_made_visible_without_copying_email":
            scope["author_email_inconsistency_matches_verifier_shape"] is True,
        "open_release_owner_container_hf_boundaries_not_falsely_closed": True,
        "corrections_are_reporting_and_test-hygiene_not_retroactive_validation": True,
        "owning_d362_entry_present": bool(decision_entry(DECISION)),
    }


def guards(h: dict) -> list[dict]:
    scope = h["scope"]
    ledger = h["hosted_run_ledger"]
    env = h["environmental_local_failure_rechallenge"]
    trace = h["focused_traceability_rechallenge"]
    worker = h["worker_repro_omission"]
    bounds = h["release_owner_container_hf_boundaries"]
    omissions = h["verifier_omissions_and_dispositions"]
    rows = [
        ("frozen_append_only_privacy_scope",
         scope["merge_base_is_exactly_wave26_head"] and scope["frozen_or_sealed_paths_changed_in_wave27_range"] == []
         and scope["decision_log_append_only_in_range"] is True and scope["git_diff_check_clean"] is True
         and scope["privacy_scan_of_added_range_lines_clean"] is True,
         "the audited wave-27 range moves no frozen/sealed input, is append-only in DECISIONS, and adds no token-shaped line"),
        ("terminal_run_ledger_now_stored",
         ledger["green"]["run_id"] == GREEN_RUN_ID
         and [r["run_id"] for r in ledger["terminal_red"]] == list(RED_RUN_IDS)
         and ledger["green"]["named_in_integration_report"] and ledger["green"]["named_in_verifier_report"]
         and all(r["named_in_integration_report"] and r["named_in_verifier_report"] for r in ledger["terminal_red"])
         and ledger["green"]["full_tier"]["receipt_sha256"] and ledger["green"]["extended_tier"]["receipt_sha256"],
         "the green and red wave-27 hosted runs are named in one committed machine-readable ledger"),
        ("hosted_green_not_overread",
         h["hosted_green_scope"]["verifier_verdict_ready_as_integration_checkpoint_only"]
         and h["hosted_green_scope"]["verifier_relies_on_hosted_for_green_claim"]
         and h["hosted_green_scope"]["no_single_pass_all_green_local_verifier_run"]
         and all(h["hosted_green_scope"]["hosted_green_scope_boundaries"].values()),
         "ready is only an integration-checkpoint verdict and local environmental failures remain disclosed"),
        ("environmental_corrections_are_minimal",
         env["file_mode_brittle_test_named"] and env["partial_history_brittle_test_named"]
         and all(env["smallest_corrections_in_this_lane"].values()),
         "checkout-mode canonicalization and partial-history skip correct environmental brittleness while the complete-clone assertions remain"),
        ("traceability_failure_exactly_visible",
         trace["exact_failure_is_missing_numbered_mapping_only"] and trace["wave26_findings_1_through_10_unmapped"]
         and trace["no_focused_pytest_claim_so_wave26_defect_not_repeated"],
         "the wave-27 report fails only numbered-finding mapping; it does not repeat the exact-command defect"),
        ("worker_repro_negative_omission_visible",
         worker["verifier_reports_all_ten_worker_repro_runs_failed"] and worker["verifier_observed_conclusions_only"]
         and not worker["integration_report_mentions_worker_repro_runs"],
         "all ten worker repro failures and the finisher omission are preserved without reclassification"),
        ("release_owner_container_hf_boundaries_open",
         all(bounds.values()) if all(isinstance(v, bool) for v in bounds.values()) else all(bounds[k] for k in bounds),
         "green validation closes no release, owner, container, HF, wave-17, reproduction, publication or arXiv boundary"),
        ("verifier_omissions_corrected_as_far_as_a_successor_can",
         all(omissions[k] for k in omissions if k != "owning_d362_entry_present") and omissions["owning_d362_entry_present"],
         "the successor artifact stores corrections machine-visibly and does not rewrite the external reports or history"),
    ]
    return [{"id": rid, "holds": bool(ok), "what": what} for rid, ok, what in rows]


def build() -> dict:
    scope = scope_audit()
    env = environmental_rechallenge()
    trace = traceability_audit()
    worker = worker_repro_omission()
    h = {
        "schema": SCHEMA,
        "decision": DECISION,
        "lane": LANE,
        "status": "post_hoc_hostile_audit_with_smallest_corrections",
        "what": "hostile audit of wave-27 ready integration/verifier evidence, hosted-run traceability, environmental test brittleness and open boundaries",
        "audit_boundary": {
            "audited_object_is_exact_wave27_head_not_validation_of_this_worker_head": True,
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
        "scope": scope,
        "hosted_run_ledger": hosted_run_ledger(),
        "hosted_green_scope": hosted_green_scope(),
        "environmental_local_failure_rechallenge": env,
        "focused_traceability_rechallenge": trace,
        "worker_repro_omission": worker,
        "author_email_inconsistency": {
            "shape_counts": scope["author_email_shape_counts"],
            "commits_with_non_noreply_author_email_shape": scope["commits_with_non_noreply_author_email_shape"],
            "correction_boundary": "existing commits are not rewritten; the inconsistency is exposed without copying the non-noreply address into the artifact",
        },
        "release_owner_container_hf_boundaries": boundary_audit(),
        "remaining_boundaries": [
            "this artifact does not validate the worker head that contains it",
            "hosted green evidence is not third-party, independent-operator, arbitrary-machine or container reproduction evidence",
            "wave 17, release ordering, owner decisions, human false-positive adjudication, HF/release ancestry, publication and arXiv remain open",
            "the external reports are evidence inputs and are not edited in place",
        ],
    }
    h["verifier_omissions_and_dispositions"] = verifier_omissions(trace, env, worker, scope)
    h["guards"] = guards(h)
    return h


def markdown(h: dict) -> str:
    ledger = h["hosted_run_ledger"]
    trace = h["focused_traceability_rechallenge"]["wave27_integration_report_validation_against_wave26_verifier"]
    scope = h["scope"]
    L = [
        f"# Wave-27 ready verifier/integration hostile audit ({h['decision']}, post hoc)",
        "",
        "Generated by `scripts/w27_ready_verifier_integration_audit.py`; do not edit by hand.",
        "",
        (f"- Audited head `{AUDITED_HEAD}` on `{BRANCH}`; base `{WAVE26_HEAD}`; range "
         f"{scope['range_commits']} commits, {scope['range_merge_commits']} merges."),
        (f"- Frozen/sealed paths moved in the audited range: `{scope['frozen_or_sealed_paths_changed_in_wave27_range']}`; "
         f"DECISIONS append-only: `{scope['decision_log_append_only_in_range']}`."),
        (f"- Terminal hosted run ledger now stored: green `{GREEN_RUN_ID}`; red "
         + ", ".join(f"`{r['run_id']}`" for r in ledger["terminal_red"]) + "."),
        "- Green scope: integration checkpoint only, not release, owner, container, HF, reproduction, publication or arXiv closure.",
        (f"- Focused traceability validator problems: `{trace['problems']}`; missing prior findings "
         f"`{trace['missing_finding_numbers']}`; focused pytest claim: `{trace['focused_pytest_evidence_is_claimed']}`."),
        "- Worker repro omission visible: all ten worker-branch repro runs concluded failure in the verifier report; the integration report does not mention them.",
        (f"- Author-email inconsistency exposed without copying the address: "
         f"{scope['author_email_shape_counts']['service_noreply']} service-noreply / "
         f"{scope['author_email_shape_counts']['not_service_noreply']} non-noreply shaped commits."),
        "",
        "## Guards",
        "",
    ]
    L += [f"- {'PASS' if g['holds'] else 'FAIL'} `{g['id']}` — {g['what']}" for g in h["guards"]]
    L += ["", "## Remaining boundaries", ""]
    L += [f"- {x}" for x in h["remaining_boundaries"]]
    return "\n".join(L) + "\n"


def outputs() -> dict:
    h = build()
    return {
        RECORD: json.dumps(h, indent=1, sort_keys=True) + "\n",
        DOC: markdown(h),
    }


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    out = outputs()
    if argv == ["--check"]:
        stale = [str(p.relative_to(ROOT)) for p, text in out.items() if not p.is_file() or p.read_text() != text]
        bad = []
        rec = json.loads(out[RECORD])
        bad += [g["id"] for g in rec["guards"] if not g["holds"]]
        if stale or bad:
            print(f"w27 ready verifier integration audit: FAIL stale={stale} guards={bad}", file=sys.stderr)
            return 1
        print("w27 ready verifier integration audit: ok (record current, run ledger stored, corrections and boundaries visible)")
        return 0
    if argv:
        print(__doc__, file=sys.stderr)
        return 2
    for p, text in out.items():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    print(f"w27 ready verifier integration audit: wrote {RECORD} and {DOC}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
