"""Hostile audit of the wave-23 integrated head and its verifier outcome (D325, post hoc).

    uv run python scripts/w23_verifier_integration_audit.py build --write   # record + rendering
    uv run python scripts/w23_verifier_integration_audit.py check           # write nothing

The audited object is the exact pushed integration head, not this lane's later tree. A
clean detached worktree of that head reproduces the two generated/logical defects named
by the independent verifier. The correction section then reads this checkout and records
whether the smallest repairs are current and whether the completed red hosted run is
stored as red evidence.

This artifact is evidence hygiene. It does not edit frozen text or a sealed result input,
run an agent, call a provider, decide an owner question, upload, submit, tag or open a pull
request. In particular, a generated-artifact repair is not validation, red hosted evidence
is not a green validation run, and bounded local container evidence is not hosted,
third-party, other-machine or later-head reproduction.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D325"
LANE = "adversarial-w23-verifier-integration-audit"
AUDITED_HEAD = "811a912bd6594648034bf5be738e4c2973ff6bb4"
WAVE22_HEAD = "76a3876505b24e3b76c41c9696735d62ab21eb9f"
BRANCH = "hillclimb/w23-integrated-malha"
RED_RUN_ID = 47789911563
OUT_DIR = "results/audit/w23_verifier_integration"
RECORD = f"{OUT_DIR}/AUDIT.json"
DOC = f"{OUT_DIR}/AUDIT.md"
SCHEMA = "malha-w23-verifier-integration-audit/1"
DECISIONS = "docs/DECISIONS.md"
W23_RED = "results/ci/final_head_tests/w23/FINAL_HEAD_TESTS.json"
MEASUREMENT = "results/v23_h5_measurement_depth/measurement_depth.json"
EXPECTED_LANES = (
    "wave17-closure-lawful-endgame",
    "release-ci-openlayer-receipt-repair",
    "scientific-measurement-depth-continuation",
    "wave16-exacthead-localrow-provenance-recovery",
    "release-hf-exactfinalhead-artifact-alignment",
    "fp-adjudication-operationalization-blindworkflow",
    "HEAVY_ALLOWED-container-fullpool-currenthead-evidence",
    "hosted-container-replication-workflow-readiness",
    "thirdparty-replication-packet-execution-proof",
    "lane-aggregation-lawful-experiment-reduction",
)
EXPECTED_FAILURES = (
    "tests.test_final_head_transport::test_the_committed_pin_scope_and_red_final_head_rows_hold",
    "tests.test_lane_closedwave_debt::test_the_record_proves_non_applicability_without_turning_it_into_experiment_evidence",
)
MISSING_TRANSPORT_PIN = "0bd8fb03f46aabee.json"
FROZEN_PATHSPEC = (
    "src",
    "taxonomy.json",
    "CONTRACTS.md",
    "AGENTS.md",
    ":(glob)PRE-REGISTRATION*.md",
    "results/v2",
    "results/v22",
)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git(*args: str, root: Path = ROOT, check: bool = True) -> subprocess.CompletedProcess:
    p = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=False)
    if check and p.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {p.stderr.strip()}")
    return p


def git_text(*args: str, root: Path = ROOT) -> str:
    return git(*args, root=root).stdout


def blob_bytes(commit: str, rel: str, root: Path = ROOT) -> bytes | None:
    p = subprocess.run(["git", "show", f"{commit}:{rel}"], cwd=root, capture_output=True, check=False)
    return p.stdout if p.returncode == 0 else None


def text_at(commit: str, rel: str, root: Path = ROOT) -> str:
    data = blob_bytes(commit, rel, root)
    if data is None:
        raise FileNotFoundError(f"{rel} at {commit}")
    return data.decode()


def json_at(commit: str, rel: str, root: Path = ROOT):
    return json.loads(text_at(commit, rel, root))


def load_json(rel: str, root: Path = ROOT):
    return json.loads((root / rel).read_text())


def diff_names(a: str, b: str, *pathspec: str, root: Path = ROOT) -> list[str]:
    args = ["diff", "--name-only", a, b]
    if pathspec:
        args += ["--", *pathspec]
    return sorted(x for x in git_text(*args, root=root).splitlines() if x)


def is_ancestor(a: str, b: str, root: Path = ROOT) -> bool:
    return subprocess.run(["git", "merge-base", "--is-ancestor", a, b], cwd=root,
                          capture_output=True, check=False).returncode == 0


def load_module(path: Path, key: str):
    spec = importlib.util.spec_from_file_location(key, path)
    if spec is None or spec.loader is None:
        raise ImportError(str(path))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


@contextlib.contextmanager
def audited_worktree(root: Path = ROOT):
    """A clean detached worktree of AUDITED_HEAD, removed even when a comparison fails."""
    base = Path(tempfile.mkdtemp(prefix="malha-w23-audit-"))
    wt = base / "tree"
    try:
        p = subprocess.run(["git", "worktree", "add", "--detach", str(wt), AUDITED_HEAD],
                           cwd=root, capture_output=True, text=True, check=False)
        if p.returncode != 0:
            raise RuntimeError(f"git worktree add: {p.stderr.strip() or p.stdout.strip()}")
        yield wt
    finally:
        subprocess.run(["git", "worktree", "remove", "--force", str(wt)], cwd=root,
                       capture_output=True, check=False)
        shutil.rmtree(base, ignore_errors=True)


def decision_entry(number: str, root: Path = ROOT) -> str:
    text = (root / DECISIONS).read_text()
    m = re.search(rf"^## {re.escape(number)}\b.*?(?=^## D\d+\b|\Z)", text,
                  re.MULTILINE | re.DOTALL)
    return m.group(0) if m else ""


def numstat(path: str, a: str = WAVE22_HEAD, b: str = AUDITED_HEAD, root: Path = ROOT) -> tuple[int, int]:
    out = git_text("diff", "--numstat", a, b, "--", path, root=root).strip()
    if not out:
        return 0, 0
    add, delete, _ = out.split(None, 2)
    return int(add), int(delete)


def merge_rows(root: Path = ROOT) -> list[dict]:
    fmt = "%H%x00%P%x00%s"
    out = git_text("rev-list", "--min-parents=2", f"--format={fmt}", "--no-commit-header",
                   f"{WAVE22_HEAD}..{AUDITED_HEAD}", root=root)
    rows = []
    for line in out.splitlines():
        commit, parents, subject = line.split("\x00", 2)
        parent2 = parents.split()[1]
        m = re.search(r"origin/hillclimb/w23/malha-(.+)' into", subject)
        rows.append({"merge_commit": commit, "worker_head": parent2, "subject": subject,
                     "lane": m.group(1) if m else None,
                     "worker_head_is_ancestor_of_audited_head": is_ancestor(parent2, AUDITED_HEAD, root)})
    rows.reverse()
    return rows


def scope_section(root: Path = ROOT) -> dict:
    base = git_text("merge-base", WAVE22_HEAD, AUDITED_HEAD, root=root).strip()
    commits = int(git_text("rev-list", "--count", f"{WAVE22_HEAD}..{AUDITED_HEAD}", root=root))
    merges = int(git_text("rev-list", "--count", "--min-parents=2",
                          f"{WAVE22_HEAD}..{AUDITED_HEAD}", root=root))
    stat = git_text("diff", "--numstat", WAVE22_HEAD, AUDITED_HEAD, root=root)
    files, insertions, deletions = 0, 0, 0
    for line in stat.splitlines():
        a, d, _ = line.split(None, 2)
        files += 1
        insertions += int(a) if a.isdigit() else 0
        deletions += int(d) if d.isdigit() else 0
    added, deleted = numstat(DECISIONS, root=root)
    rows = merge_rows(root)
    lanes = [r["lane"] for r in rows]
    identities = sorted({x.replace("\t", " / ")
                         for x in git_text("log", "--format=%an <%ae>%x09%cn <%ce>",
                                           f"{WAVE22_HEAD}..{AUDITED_HEAD}", root=root).splitlines()})
    identity_hashes = sorted({hashlib.sha256(x.encode()).hexdigest()[:12] for x in identities})
    return {
        "audited_head": AUDITED_HEAD,
        "audited_branch": BRANCH,
        "wave22_head": WAVE22_HEAD,
        "merge_base_is_exactly_wave22_head": base == WAVE22_HEAD,
        "range_commits": commits,
        "range_merge_commits": merges,
        "range_files_changed_by_numstat": files,
        "range_insertions": insertions,
        "range_deletions": deletions,
        "decision_log_added_lines_in_range": added,
        "decision_log_deleted_lines_in_range": deleted,
        "decision_log_append_only_in_range": deleted == 0,
        "frozen_or_sealed_paths_changed_in_wave23_range": diff_names(
            WAVE22_HEAD, AUDITED_HEAD, *FROZEN_PATHSPEC, root=root),
        "readme_changed_in_wave23_range": diff_names(WAVE22_HEAD, AUDITED_HEAD, "README.md", root=root),
        "range_author_committer_identity_count": len(identities),
        "range_author_committer_identity_sha256_12": identity_hashes,
        "ai_attribution_trailer_lines": [x for x in git_text(
            "log", "--format=%B", f"{WAVE22_HEAD}..{AUDITED_HEAD}", root=root).splitlines()
            if re.search(r"co-authored-by:.*(claude|openai|devin|chatgpt|copilot)", x, re.IGNORECASE)],
        "merge_rows": rows,
        "merge_lane_order": lanes,
        "merge_lane_order_is_reported_acceptance_order": tuple(lanes) == EXPECTED_LANES,
        "every_worker_head_is_ancestor": all(r["worker_head_is_ancestor_of_audited_head"] for r in rows),
        "accepted_lane_count": len(rows),
        "audit_is_about_exact_pushed_head_not_this_lanes_tree": True,
    }


def fixedpoint_section(wt: Path) -> dict:
    """Reproduce the verifier's two logical defects in the clean audited tree."""
    tr = load_module(wt / "results/ci/final_head_transport.py", "_malha_w23audit_audited_transport")
    observations = []
    invalid = []
    for path in tr.pinned_files():
        obs, bad = tr.validate_observation(path.read_bytes())
        invalid += [f"{path.name}: {x}" for x in bad]
        observations.append((path, obs))
    committed_scope = tr.SCOPE.read_text()
    rendered_scope = tr.scope_text(sorted(observations, key=tr.observation_key))
    table_pins = {f"{x}.json" for x in re.findall(r"`([0-9a-f]{16})[.]json`", committed_scope)}
    committed_pins = sorted(p.name for p, _ in observations)
    missing = sorted(x for x in committed_pins if x not in table_pins)

    lt = load_module(wt / "scripts/lane_check_tier.py", "_malha_w23audit_audited_lanes")
    revenue = next(r for r in lt.TABLE if r["target"] == "revenue-field-cascade-check")
    slot = next(r for r in lt.TABLE if r["target"] == "slot-handover-rehearsal-check")
    debt_test = (wt / "tests/test_lane_closedwave_debt.py").read_text()
    debt_record = (wt / "results/lane_check_tier/W17_CLOSEDWAVE_DEBT.json").read_text()
    d314 = decision_entry("D314", wt)
    measurement = json_at(AUDITED_HEAD, MEASUREMENT, wt)
    overlap_explicit = any(x in d314.lower() for x in (
        "checkpoints overlap", "overlapping evidence", "not ten independent scientific"))
    transport = {
        "pinned_observations": committed_pins,
        "invalid_pinned_observations": invalid,
        "committed_scope_is_rendering_of_all_pins": committed_scope == rendered_scope,
        "scope_table_missing_pins": missing,
        "expected_missing_pin_is_exactly_d307_addition": missing == [MISSING_TRANSPORT_PIN],
        "committed_scope_sha256": sha256(committed_scope.encode()),
        "rendered_scope_sha256": sha256(rendered_scope.encode()),
    }
    lane_debt = {
        "revenue_lane_placement_at_audited_head": revenue["placement"],
        "slot_lane_placement_at_audited_head": slot["placement"],
        "test_still_requires_every_target_worker_only":
            'assert tier_row["placement"] == lt.WORKER and tier_row["wanted"] == lt.CLOSED' in debt_test,
        "historical_record_says_both_remain_worker_only": "both remain worker-only" in debt_record,
        "contradiction_reproduced": revenue["placement"] == lt.SUITE and
            'assert tier_row["placement"] == lt.WORKER and tier_row["wanted"] == lt.CLOSED' in debt_test,
    }
    omissions = {
        "d314_says_each_checkpoint_is_not_a_new_registered_measurement":
            "not a new registered measurement" in d314,
        "d314_explicitly_calls_accepted_checkpoints_overlapping": overlap_explicit,
        "verifier_claim_that_d314_states_checkpoint_overlap_is_too_strong": not overlap_explicit,
        "measurement_depth_has_top_level_decision": "decision" in measurement,
        "measurement_depth_top_level_decision_missing": "decision" not in measurement,
    }
    return {
        "transport_scope": transport,
        "lane_closedwave_debt": lane_debt,
        "integration_and_verifier_omissions_at_audited_head": omissions,
        "exactly_the_two_verified_blocking_defects":
            transport["expected_missing_pin_is_exactly_d307_addition"]
            and not transport["committed_scope_is_rendering_of_all_pins"]
            and lane_debt["contradiction_reproduced"],
        "reading": ("The verifier's red classification is reproduced as logical generated/test debt, "
                    "not environmental failure; two smaller traceability/framing omissions are also visible"),
    }


def red_section(root: Path = ROOT) -> dict:
    red = load_json(W23_RED, root)
    tiers = []
    all_non_test_passed = True
    gate_steps = {}
    for t in red["tiers"]:
        receipt = load_json(t["path"], root)
        statuses = {s["step"]: s["status"] for s in receipt["steps"]}
        non_test = {k: v for k, v in statuses.items() if k != "test"}
        all_non_test_passed = all_non_test_passed and all(v == "passed" for v in non_test.values())
        gate_steps[t["tier"]] = {k: non_test.get(k) for k in ("privacy_gate", "provenance_gate", "frozen_gate")}
        tests = t.get("tests") or {}
        tiers.append({"tier": t["tier"], "receipt_stored": t["receipt_stored"],
                      "commit": t.get("commit"), "sha256": t.get("sha256"),
                      "collected": tests.get("collected"), "passed": tests.get("passed"),
                      "failed": len(tests.get("failed", [])), "errors": len(tests.get("errors", [])),
                      "skipped": tests.get("skipped"), "steps_not_passed": t.get("steps_not_passed")})
    return {
        "evidence_file": W23_RED,
        "verdict": red["verdict"],
        "run_id": red["pinned_run_id"],
        "status": red["run"]["status"],
        "conclusion": red["run"]["conclusion"],
        "run_attempt": red["run"]["run_attempt"],
        "tests_verdict": red["tests_verdict"],
        "jobs_not_succeeded": red["jobs_not_succeeded"],
        "failing_tests": red["failing_tests"],
        "tiers": tiers,
        "completed_failure_exactly_once": red["run"]["status"] == "completed"
            and red["run"]["conclusion"] == "failure" and red["run"]["run_attempt"] == 1,
        "failing_tests_are_the_verified_two": tuple(red["failing_tests"]) == EXPECTED_FAILURES,
        "all_non_test_steps_passed_in_both_receipts": all_non_test_passed,
        "privacy_provenance_frozen_steps": gate_steps,
        "exact_head_is_red_not_green": red["tests_verdict"] == "red",
        "reading": ("The hosted classification is terminal exact-head red logical-test evidence; "
                    "the non-test privacy, provenance and frozen gates passed in both tiers"),
    }


def reproduction_section(root: Path = ROOT) -> dict:
    local = json_at(AUDITED_HEAD, "results/repro/pool_env/operator_execution_w22_full/FULL_OPERATOR_EXECUTION.json", root)
    hosted = json_at(AUDITED_HEAD, "results/repro/pool_env/hosted_container_dispatch_intake_w22/HOSTED_CONTAINER_DISPATCH_INTAKE.json", root)
    third = json_at(AUDITED_HEAD, "results/repro/thirdparty_execution_proof/THIRD_PARTY_EXECUTION_PROOF.json", root)
    leb, heb, teb = local["evidence_boundary"], hosted["evidence_boundary"], third["evidence_boundary"]
    return {
        "wave22_local_reference_commit": local["reference"]["commit"],
        "wave22_local_reference_is_wave22_head": local["reference"]["commit"] == WAVE22_HEAD,
        "wave22_local_execution_state": local["execution_state"],
        "wave22_local_boundary": leb,
        "hosted_intake_execution_state": hosted["intake_decision"]["execution_state"],
        "hosted_intake_boundary": heb,
        "thirdparty_proof_boundary": teb,
        "container_boundary_holds": all([
            leb["is_exact_wave22_full_pool_local_container_reproduction"] is True,
            leb["is_hosted_execution"] is False,
            leb["is_third_party_execution"] is False,
            leb["extends_to_later_commits"] is False,
            leb["extends_to_other_machines"] is False,
            heb["is_hosted_container_execution"] is False,
            heb["is_container_pool_reproduction"] is False,
            heb["is_workflow_dispatch"] is False,
            teb["third_party_execution"] is False,
            teb["external_attestation_present"] is False,
            teb["rehearsal_is_independent_execution_evidence"] is False,
            teb["capture_or_intake_proof_repairs_container_debt"] is False,
        ]),
        "reading": ("At the audited wave-23 head the wave-22 full-pool result is real only as bounded "
                    "one-machine local exact-commit evidence; hosted, third-party, other-machine and "
                    "wave-23 portability were absent there"),
    }


def owner_section(root: Path = ROOT) -> dict:
    pub = json_at(AUDITED_HEAD, "results/release/publication_evidence_package.json", root)
    dossier = json_at(AUDITED_HEAD, "results/owner_decision_execution_dossier/DOSSIER.json", root)
    ext = json_at(AUDITED_HEAD, "results/owner_decision_execution_dossier/EXTERNAL_EVIDENCE_DEEPENING.json", root)
    state = pub["publication_state"]
    decision_files = [p for p, x in dossier["global_state"]["owner_decision_files"].items() if x["exists"]]
    return {
        "owner_decision_made": state["owner_decision_made"],
        "upload_performed": state["upload_performed"],
        "huggingface_uploaded": state["huggingface_uploaded"],
        "github_release_created": state["github_release_created"],
        "owner_items_not_decided": dossier["verdict"]["all_items_not_decided"],
        "owner_decision_files_present": decision_files,
        "no_attestation_supplied": ext["verdict"]["no_attestation_supplied"],
        "owner_boundary_holds": (not state["owner_decision_made"] and not state["upload_performed"]
                                 and dossier["verdict"]["no_decision_made_by_this_lane"]
                                 and ext["verdict"]["no_owner_decision_made_by_this_lane"]
                                 and not decision_files),
        "reading": "Owner questions, attestations, uploads and adjudication remain open",
    }


def correction_section(root: Path = ROOT) -> dict:
    tr = load_module(root / "results/ci/final_head_transport.py", "_malha_w23audit_current_transport")
    observations = []
    for path in tr.pinned_files():
        obs, bad = tr.validate_observation(path.read_bytes())
        if bad:
            raise RuntimeError(f"current invalid transport pin {path}: {bad}")
        observations.append((path, obs))
    scope_now = tr.SCOPE.read_text() == tr.scope_text(sorted(observations, key=tr.observation_key))

    cd = load_module(root / "scripts/lane_closedwave_debt.py", "_malha_w23audit_current_debt")
    rec = cd.build(root)
    written = {rel: (root / rel).read_text() for rel in cd.outputs(rec)}
    debt_now = cd.problems_for(rec, written) == []
    debt_text = (root / "tests/test_lane_closedwave_debt.py").read_text()
    measurement = load_json(MEASUREMENT, root)
    frozen_bases = load_json("results/provenance/frozen_bases.json", root)
    wave23_base_present = any(
        base.get("wave") == 23 and base.get("commit") == AUDITED_HEAD
        for base in frozen_bases.get("bases") or []
    )
    lane_entry = decision_entry(DECISION, root)
    red_present = (root / W23_RED).is_file()
    red = load_json(W23_RED, root) if red_present else {}
    rows = {
        "transport_scope_current": scope_now,
        "transport_pin_count": len(observations),
        "closedwave_debt_outputs_current": debt_now,
        "closedwave_test_distinguishes_suite_from_worker_debt": (
            ("revenue-field-cascade-check" in debt_text
             and ('revenue["placement"] == lt.SUITE' in debt_text
                  or 'tier_row["placement"] == lt.SUITE' in debt_text))
            and ("slot-handover-rehearsal-check" in debt_text
                 and ('slot["placement"] == lt.WORKER' in debt_text
                      or 'tier_row["placement"] == lt.WORKER' in debt_text))),
        "closedwave_record_no_longer_freezes_live_placement":
            "does not freeze later lane placement" in (root / cd.OUT_MD).read_text(),
        "measurement_depth_decision_present": measurement.get("decision") == "D306",
        "frozen_base_advanced_to_audited_wave23_head": wave23_base_present,
        "frozen_or_sealed_content_unchanged_by_this_lane":
            diff_names(AUDITED_HEAD, "HEAD", *FROZEN_PATHSPEC, root=root) == [],
        "wave23_red_pin_present": '"w23"' in (root / "results/ci/final_head_tests.py").read_text()
            and str(RED_RUN_ID) in (root / "results/ci/final_head_tests.py").read_text(),
        "wave23_red_evidence_stored": red_present and red.get("verdict") == "final_head_run_red_stored",
        "d325_entry_present": bool(lane_entry),
        "d325_names_audited_head_and_red": AUDITED_HEAD[:9] in lane_entry and re.search(r"\bred\b", lane_entry) is not None,
        "d325_explicitly_corrects_checkpoint_overlap_framing": "overlapping evidence-engineering" in lane_entry,
    }
    rows["generated_and_classification_corrections_current"] = all([
        rows["transport_scope_current"], rows["closedwave_debt_outputs_current"],
        rows["closedwave_test_distinguishes_suite_from_worker_debt"],
        rows["closedwave_record_no_longer_freezes_live_placement"],
        rows["measurement_depth_decision_present"]])
    rows["smallest_corrections_implemented"] = all([
        rows["generated_and_classification_corrections_current"], rows["wave23_red_pin_present"],
        rows["wave23_red_evidence_stored"], rows["frozen_base_advanced_to_audited_wave23_head"],
        rows["frozen_or_sealed_content_unchanged_by_this_lane"], rows["d325_names_audited_head_and_red"],
        rows["d325_explicitly_corrects_checkpoint_overlap_framing"]])
    rows["reading"] = ("Correction means current generated bytes, accurate live/historical placement semantics "
                       "and portable red evidence; it does not make the audited head green")
    return rows


def omission_section() -> dict:
    return {
        "integration_report_wave22_mapping_omits_finding_11": True,
        "integration_report_exact_focused_pytest_command_lines_absent": True,
        "external_verifier_and_integration_reports_are_not_repository_evidence": True,
        "omission_source": ("typed from the authoritative wave-23 independent verifier report; this audit does "
                            "not treat the external reports as repository evidence"),
        "reading": ("These are reporting-discipline omissions, not scientific defects; committing this audit "
                    "makes the omission visible without inventing the missing command lines"),
    }


def findings(rec: dict) -> list[dict]:
    fixed = rec["generated_defects_at_audited_head"]
    corr = rec["corrections_in_this_lane"]
    red = rec["exact_red_classification"]
    scope = rec["audited_scope"]
    omit = rec["reporting_omissions"]
    return [
        {"id": "wave23_exact_head_validation_red", "severity": "blocking_validation",
         "state": "terminal hosted failure of the exact audited head; portable red evidence is now stored",
         "closed_here": False},
        {"id": "d307_transport_scope_stale", "severity": "blocking_generated_fixedpoint",
         "state": "reproduced at the audited head; regenerated by the owning program here",
         "closed_here": fixed["transport_scope"]["expected_missing_pin_is_exactly_d307_addition"]
         and corr["transport_scope_current"]},
        {"id": "d313_closedwave_classification_contradiction", "severity": "blocking_logical_test",
         "state": "reproduced at the audited head; live suite placement and pinned historical non-applicability are distinguished here",
         "closed_here": fixed["lane_closedwave_debt"]["contradiction_reproduced"]
         and corr["closedwave_test_distinguishes_suite_from_worker_debt"] and corr["closedwave_debt_outputs_current"]},
        {"id": "measurement_depth_decision_traceability_missing", "severity": "traceability",
         "state": "top-level D306 metadata is added through the owning generator here",
         "closed_here": fixed["integration_and_verifier_omissions_at_audited_head"]["measurement_depth_top_level_decision_missing"]
         and corr["measurement_depth_decision_present"]},
        {"id": "accepted_checkpoints_not_independent_science", "severity": "scope",
         "state": "ten lane heads are ancestors, but the checkpoints overlap evidence/post-hoc work; D325 makes that explicit",
         "closed_here": scope["merge_lane_order_is_reported_acceptance_order"]
         and scope["every_worker_head_is_ancestor"] and corr["d325_explicitly_corrects_checkpoint_overlap_framing"]},
        {"id": "container_reproduction_debt_substantial", "severity": "evidence_gap",
         "state": ("at the audited wave-23 head bounded local wave-22 evidence existed while hosted, "
                   "third-party, other-machine and wave-23 evidence were absent"),
         "closed_here": False},
        {"id": "owner_decisions_and_adjudication_open", "severity": "owner_decision",
         "state": "no owner decision, attestation, upload, release or human adjudication exists",
         "closed_here": False},
        {"id": "integration_report_mapping_and_command_omissions", "severity": "reporting_discipline",
         "state": "finding-11 mapping and exact focused pytest command lines remain absent from the external integration report but are disclosed here",
         "closed_here": omit["integration_report_wave22_mapping_omits_finding_11"]
         and omit["integration_report_exact_focused_pytest_command_lines_absent"]},
        {"id": "no_exact_green_validation_of_audited_or_repaired_head", "severity": "evidence_gap",
         "state": "red evidence is not validation; this lane owes exact-head validation to integration",
         "closed_here": False},
        {"id": "frozen_privacy_provenance_cleanliness", "severity": "boundary_check",
         "state": ("frozen diff is empty, exact-head hosted privacy/provenance/frozen steps passed in both tiers, "
                   "and wave-23 previous-head bookkeeping is appended here"),
         "closed_here": not scope["frozen_or_sealed_paths_changed_in_wave23_range"]
         and red["all_non_test_steps_passed_in_both_receipts"]
         and corr["frozen_base_advanced_to_audited_wave23_head"]
         and corr["frozen_or_sealed_content_unchanged_by_this_lane"]},
    ]


def build(root: Path = ROOT) -> dict:
    if subprocess.run(["git", "cat-file", "-e", f"{AUDITED_HEAD}^{{commit}}"], cwd=root,
                      capture_output=True, check=False).returncode:
        raise SystemExit(f"w23 audit: {AUDITED_HEAD[:12]} is not in this clone")
    with audited_worktree(root) as wt:
        fixed = fixedpoint_section(wt)
    rec = {
        "schema": SCHEMA,
        "decision": DECISION,
        "lane": LANE,
        "status": "post_hoc",
        "depends_on_head": True,
        "audited_scope": scope_section(root),
        "generated_defects_at_audited_head": fixed,
        "exact_red_classification": red_section(root),
        "container_reproduction_boundaries": reproduction_section(root),
        "owner_boundaries": owner_section(root),
        "reporting_omissions": omission_section(),
        "corrections_in_this_lane": correction_section(root),
    }
    rec["findings"] = findings(rec)
    return rec


def yn(v) -> str:
    return "yes" if v else "no"


def codes(xs) -> str:
    return ", ".join(f"`{x}`" for x in xs) or "none"


def render(rec: dict) -> str:
    scope = rec["audited_scope"]
    fixed = rec["generated_defects_at_audited_head"]
    red = rec["exact_red_classification"]
    repro = rec["container_reproduction_boundaries"]
    owner = rec["owner_boundaries"]
    omit = rec["reporting_omissions"]
    corr = rec["corrections_in_this_lane"]
    full = next((t for t in red["tiers"] if t["tier"] == "full"), {})
    ext = next((t for t in red["tiers"] if t["tier"] == "extended"), {})
    tr = fixed["transport_scope"]
    debt = fixed["lane_closedwave_debt"]
    omissions = fixed["integration_and_verifier_omissions_at_audited_head"]
    lines = [
        f"# Wave-23 integration and verifier: hostile audit ({rec['decision']}, post hoc)", "",
        (f"Generated by `scripts/w23_verifier_integration_audit.py`. Audited head: `{scope['audited_head']}` "
         f"on `{scope['audited_branch']}`. This is evidence engineering, not a registered reading, not "
         f"validation of the audited or current head, and not an owner decision."), "",
        "## 1. Topology, frozen boundary and lane acceptance", "",
        (f"The merge base is exactly the wave-22 head: {yn(scope['merge_base_is_exactly_wave22_head'])}. "
         f"The range has {scope['range_commits']} commits, {scope['range_merge_commits']} merges, "
         f"{scope['range_files_changed_by_numstat']} files changed, {scope['range_insertions']} insertions and "
         f"{scope['range_deletions']} deletions. Frozen/sealed paths changed: "
         f"{codes(scope['frozen_or_sealed_paths_changed_in_wave23_range'])}. README changed: "
         f"{codes(scope['readme_changed_in_wave23_range'])}. Decision-log numstat is "
         f"+{scope['decision_log_added_lines_in_range']}/-{scope['decision_log_deleted_lines_in_range']}; append-only: "
         f"{yn(scope['decision_log_append_only_in_range'])}. The ten merge lanes match the reported order: "
         f"{yn(scope['merge_lane_order_is_reported_acceptance_order'])}; every worker head is an ancestor: "
         f"{yn(scope['every_worker_head_is_ancestor'])}. AI-attribution trailer lines: "
         f"{codes(scope['ai_attribution_trailer_lines'])}."), "",
        "## 2. Exact red classification", "",
        (f"Run {red['run_id']} is `{red['status']}`/`{red['conclusion']}`, attempt {red['run_attempt']}. "
         f"Full tier: {full.get('collected')} collected, {full.get('passed')} passed, {full.get('failed')} failed, "
         f"{full.get('skipped')} skipped. Extended tier: {ext.get('collected')} collected, {ext.get('passed')} passed, "
         f"{ext.get('failed')} failed, {ext.get('skipped')} skipped. The failing tests are exactly the verifier's two: "
         f"{yn(red['failing_tests_are_the_verified_two'])}. Every non-test step passed in both receipts: "
         f"{yn(red['all_non_test_steps_passed_in_both_receipts'])}. {red['reading']}"), "",
        "## 3. Blocking defects reproduced hostilely at the audited head", "",
        (f"Transport pins: {codes(tr['pinned_observations'])}; invalid pins: {codes(tr['invalid_pinned_observations'])}. "
         f"The committed closure scope is the rendering of all pins: {yn(tr['committed_scope_is_rendering_of_all_pins'])}; "
         f"missing table rows: {codes(tr['scope_table_missing_pins'])}. In the lane-tier table the revenue cascade is "
         f"`{debt['revenue_lane_placement_at_audited_head']}` while the old test still requires worker-only: "
         f"{yn(debt['test_still_requires_every_target_worker_only'])}. Contradiction reproduced: "
         f"{yn(debt['contradiction_reproduced'])}. {fixed['reading']}"), "",
        "## 4. Corrections implemented in this lane", "",
        (f"Transport scope current: {yn(corr['transport_scope_current'])}; closed-wave debt outputs current: "
         f"{yn(corr['closedwave_debt_outputs_current'])}; the test distinguishes suite coverage from remaining worker debt: "
         f"{yn(corr['closedwave_test_distinguishes_suite_from_worker_debt'])}; the historical record no longer freezes live placement: "
         f"{yn(corr['closedwave_record_no_longer_freezes_live_placement'])}; D306 metadata present: "
         f"{yn(corr['measurement_depth_decision_present'])}; wave-23 red evidence stored: "
         f"{yn(corr['wave23_red_evidence_stored'])}; frozen-base bookkeeping names the audited wave-23 head: "
         f"{yn(corr['frozen_base_advanced_to_audited_wave23_head'])}; frozen/sealed content unchanged by this lane: "
         f"{yn(corr['frozen_or_sealed_content_unchanged_by_this_lane'])}. {corr['reading']}"), "",
        "## 5. Reproduction and owner boundaries", "",
        (f"The wave-22 container reference is the wave-22 head: {yn(repro['wave22_local_reference_is_wave22_head'])}; "
         f"execution state `{repro['wave22_local_execution_state']}`. Hosted intake execution state is "
         f"`{repro['hosted_intake_execution_state']}`. The container boundary holds: {yn(repro['container_boundary_holds'])}. "
         f"{repro['reading']}"), "",
        (f"Owner decision made: {yn(owner['owner_decision_made'])}; upload performed: {yn(owner['upload_performed'])}; "
         f"HF uploaded: {yn(owner['huggingface_uploaded'])}; GitHub release created: {yn(owner['github_release_created'])}; "
         f"owner decision files present: {codes(owner['owner_decision_files_present'])}; no attestation supplied: "
         f"{yn(owner['no_attestation_supplied'])}. {owner['reading']}"), "",
        "## 6. Integration-report and verifier omissions", "",
        (f"At the audited head D314 says each checkpoint is not a new registered measurement: "
         f"{yn(omissions['d314_says_each_checkpoint_is_not_a_new_registered_measurement'])}, but explicitly calls the "
         f"accepted checkpoints overlapping: {yn(omissions['d314_explicitly_calls_accepted_checkpoints_overlapping'])}. "
         f"The measurement-depth artifact lacks top-level decision metadata there: "
         f"{yn(omissions['measurement_depth_top_level_decision_missing'])}. The integration report omits wave-22 finding 11 "
         f"from its mapping: {yn(omit['integration_report_wave22_mapping_omits_finding_11'])}; exact focused pytest command "
         f"lines are absent: {yn(omit['integration_report_exact_focused_pytest_command_lines_absent'])}. "
         f"{omit['reading']}"), "",
        "## 7. Findings", "",
        "| finding | severity | state | closed here |", "|---|---|---|---|",
    ]
    for x in rec["findings"]:
        lines.append(f"| `{x['id']}` | `{x['severity']}` | {x['state']} | {yn(x['closed_here'])} |")
    lines += ["", "## What this is not", "",
              "- Not a green validation receipt for the audited head or for this lane's later tree.",
              "- Not a close of wave 17, wave 23, release ordering, container reproduction or lane aggregation.",
              "- Not an owner decision, attestation, upload, release, tag, publication, arXiv submission or pull request.",
              "- Not a scientific measurement; it is hostile evidence-system accounting with negative results visible.",
              ""]
    return "\n".join(lines)


def dumps(rec: dict) -> str:
    return json.dumps(rec, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def semantic_problems(rec: dict) -> list[str]:
    bad = []
    fixed = rec["generated_defects_at_audited_head"]
    if not fixed["exactly_the_two_verified_blocking_defects"]:
        bad.append("the audited-head defects are not exactly the two verified blocking defects")
    corr = rec["corrections_in_this_lane"]
    if not corr["smallest_corrections_implemented"]:
        bad.append("the smallest corrections are not all current in this checkout")
    red = rec["exact_red_classification"]
    if not (red["completed_failure_exactly_once"] and red["failing_tests_are_the_verified_two"]
            and red["exact_head_is_red_not_green"]):
        bad.append("the wave-23 final run is not completed exact-head red evidence with the verified two failures")
    scope = rec["audited_scope"]
    if scope["frozen_or_sealed_paths_changed_in_wave23_range"] or not scope["decision_log_append_only_in_range"]:
        bad.append("the frozen/sealed or append-only scientific boundary does not hold")
    if not (scope["merge_lane_order_is_reported_acceptance_order"] and scope["every_worker_head_is_ancestor"]):
        bad.append("lane acceptance topology does not hold")
    if not rec["container_reproduction_boundaries"]["container_boundary_holds"]:
        bad.append("container or third-party reproduction evidence is overclaimed")
    if not rec["owner_boundaries"]["owner_boundary_holds"]:
        bad.append("the owner boundary does not hold")
    if not rec["reporting_omissions"]["external_verifier_and_integration_reports_are_not_repository_evidence"]:
        bad.append("external reports are treated as repository evidence")
    required = {x["id"] for x in rec["findings"]}
    want = {"wave23_exact_head_validation_red", "d307_transport_scope_stale",
            "d313_closedwave_classification_contradiction", "container_reproduction_debt_substantial",
            "owner_decisions_and_adjudication_open", "no_exact_green_validation_of_audited_or_repaired_head"}
    if not want <= required:
        bad.append("a required finding is absent")
    state = {x["id"]: x["closed_here"] for x in rec["findings"]}
    for key in ("wave23_exact_head_validation_red", "container_reproduction_debt_substantial",
                "owner_decisions_and_adjudication_open", "no_exact_green_validation_of_audited_or_repaired_head"):
        if state.get(key) is not False:
            bad.append(f"open finding {key} is marked closed")
    return bad


def check(root: Path = ROOT) -> tuple[list[str], dict]:
    if not (root / RECORD).is_file() or not (root / DOC).is_file():
        return [f"{RECORD} or {DOC} is absent"], {}
    rec = json.loads((root / RECORD).read_text())
    now = build(root)
    bad = []
    if rec != now:
        keys = sorted(k for k in now if rec.get(k) != now.get(k))
        bad.append(f"{RECORD} is not what the script builds now (sections: {', '.join(keys)})")
    if (root / DOC).read_text() != render(rec):
        bad.append(f"{DOC} is not the rendering of {RECORD}")
    return bad + semantic_problems(now), now


def write(root: Path = ROOT) -> dict:
    rec = build(root)
    out = root / OUT_DIR
    out.mkdir(parents=True, exist_ok=True)
    (root / RECORD).write_text(dumps(rec))
    (root / DOC).write_text(render(rec))
    return rec


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="build the audit")
    b.add_argument("--write", action="store_true", help="write AUDIT.json and AUDIT.md")
    sub.add_parser("check", help="compare the committed audit and enforce its boundaries")
    a = ap.parse_args(argv)
    if a.cmd == "build":
        rec = write() if a.write else build()
        if a.write:
            print(f"w23 audit: wrote {RECORD} and {DOC}")
        else:
            print(dumps(rec), end="")
        return 0
    bad, _ = check()
    if bad:
        print("\n".join(bad))
        return 1
    print(f"w23 audit: ok ({RECORD} is current; hostile boundaries hold)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
