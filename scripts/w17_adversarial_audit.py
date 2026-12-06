"""The wave-17 integrated head read hostilely against its verifier's report (D254, post hoc).

    uv run python scripts/w17_adversarial_audit.py build --write   # record + rendering
    uv run python scripts/w17_adversarial_audit.py check           # write nothing

The verifier found the exact wave-17 head red and not closed. This audit pins that evidence
inside the repository and asks what the red does and does not mean:

1. the stored hosted failure is logical test evidence, not a local ENOSPC artifact;
2. two generated artifacts were stale against their own inputs at the audited head;
3. the wave-16 audit skip site and one whitespace-brittle assertion were integration defects;
4. the closure gates were correctly open, while lane aggregation, container reproduction and
   every owner decision remained explicitly incomplete;
5. the H5 statistical deepening is post hoc evidence and does not move the registered reading.

The small corrections made in this lane are narrow: the red hosted evidence is stored by the
existing final-head-tests mechanism, the seed-521 consequence artifact is regenerated, the
missing skip declaration is declared, and the whitespace-brittle assertion normalizes YAML
whitespace. The owner-dossier dependency/ordering defect is surfaced, not blindly regenerated.

Nothing here edits frozen text or a sealed result input, decides an owner question, runs an
agent, rebuilds a heavy artifact, tags, uploads, submits or opens a pull request.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D254"
LANE = "adversarial-w17-closure-verifier-audit"
AUDITED_HEAD = "f1caac4fde598019c4f8f1ccfe5b17b289c3f495"
BRANCH = "hillclimb/w17-integrated-malha"
OUT_DIR = "results/audit/w17_adversarial"
RECORD = f"{OUT_DIR}/AUDIT.json"
DOC = f"{OUT_DIR}/AUDIT.md"
SCHEMA = "malha-w17-adversarial-audit/1"

RED_EVIDENCE = "results/ci/final_head_tests/w17/FINAL_HEAD_TESTS.json"
RED_NOTE = "results/ci/final_head_tests/w17/FINAL_HEAD_TESTS.md"
RED_OBSERVATION = "results/ci/final_head_tests/w17/final_push_observation.json"
RED_RECEIPTS = {
    "extended": "results/ci/final_head_tests/w17/final_push/github_actions_receipt.json",
    "full": "results/ci/final_head_tests/w17/final_push/github_actions_full_receipt.json",
}
OWNER_DOSSIER = "results/owner_decision_execution_dossier/DOSSIER.json"
SEED_CONSEQUENCE = "results/v3x_seed521/decision_consequence/REPORT.json"
SEED_READINESS = "results/v3x_seed521/owner_readiness/REPORT.json"
W16_AUDIT_TEST = "tests/test_w16_adversarial_audit.py"
SKIP_SCRIPT = "scripts/skip_reconciliation.py"
CITATION = "CITATION.cff"
LEDGER = "results/ci/walks/w17.jsonl"
CLOSING = "results/ci/W17_CLOSING.md"
CLOSING_OUTCOME = "results/ci/W17_CLOSING_OUTCOME.md"
RELEASE_CLOSURE = "results/ci/RELEASE_CLOSURE.json"
LANE_TIER_SCRIPT = "scripts/lane_check_tier.py"
CONTAINER_MATRIX = "results/repro/pool_env/container_evidence_matrix_w16.json"
CONTAINER_RECEIPT = "results/repro/pool_env/container_receipt_w17.json"
H5_STATISTICAL = "results/v22_h5_statistical/h5_statistical.json"
HF_UPLOAD_PLAN = "release/hf-v2.2/UPLOAD_PLAN.json"
ARXIV_MANIFEST = "paper/arxiv/MANIFEST.json"
REVENUE_EXECUTION = "results/revenue_field_execution/execution.json"
FP_MISSING = "results/v22_fp_adjudication_human_package/MISSING_DATA_AUDIT.json"
PREREG_CERTIFICATE = "results/provenance/prereg_v3_execution_certificate.json"

CLOSURE_VOLATILE_INPUTS = {
    "docs/HF_OFFLINE_PROOF.md",
    "paper/arxiv/MANIFEST.json",
    "paper/arxiv/PREFLIGHT.json",
    "release/hf-v2.2/UPLOAD_PLAN.json",
    "results/release/hf_cross_gzip.json",
    "results/release/hf_offline_proof.json",
}
OWNER_DECISION_FILES = [
    "results/provenance/prereg_v3_owner_decision.json",
    "results/v22/fp_audit/execution/OWNER_DECISION.json",
    "migration/revenue_field_draft/OWNER_DECISION.json",
    "migration/seed521_owner/OWNER_DECISION.json",
]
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


def flat(text: str) -> str:
    return " ".join(text.split())


def git(*args: str, root: Path = ROOT, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=check)


def blob_bytes(commit: str, rel: str, root: Path = ROOT) -> bytes | None:
    p = subprocess.run(["git", "show", f"{commit}:{rel}"], cwd=root, capture_output=True, check=False)
    return p.stdout if p.returncode == 0 else None


def text_at(rel: str, commit: str = AUDITED_HEAD, root: Path = ROOT) -> str:
    data = blob_bytes(commit, rel, root)
    if data is None:
        raise FileNotFoundError(f"{rel} at {commit}")
    return data.decode()


def json_at(rel: str, commit: str = AUDITED_HEAD, root: Path = ROOT) -> dict:
    return json.loads(text_at(rel, commit, root))


def load_json(rel: str, root: Path = ROOT) -> dict:
    return json.loads((root / rel).read_text())


def path_exists_at(rel: str, commit: str = AUDITED_HEAD, root: Path = ROOT) -> bool:
    return blob_bytes(commit, rel, root) is not None


def audited_input_mismatches(artifact_rel: str, root: Path = ROOT) -> list[dict]:
    artifact = json_at(artifact_rel, root=root)
    rows = []
    for rel, pinned in sorted((artifact.get("inputs_sha256") or {}).items()):
        data = blob_bytes(AUDITED_HEAD, rel, root)
        actual = sha256(data) if data is not None else None
        if actual != pinned:
            rows.append({"path": rel, "pinned_sha256": pinned, "sha256_at_audited_head": actual})
    return rows


# ------------------------------------------------------------------ hosted red causality


def test_messages(receipt: dict) -> dict[str, str]:
    step = next((s for s in receipt.get("steps", []) if s.get("step") == "test"), {})
    return dict((step.get("tests") or {}).get("messages") or {})


def hosted_section(root: Path = ROOT) -> dict:
    evidence_path = root / RED_EVIDENCE
    if not evidence_path.is_file():
        raise FileNotFoundError(f"{RED_EVIDENCE}; store the red final-head evidence first")
    raw = evidence_path.read_bytes()
    ev = json.loads(raw)
    tiers = []
    message_rows = []
    for row in ev.get("tiers", []):
        tier = row.get("tier")
        tests = row.get("tests") or {}
        receipt_rel = RED_RECEIPTS.get(tier)
        receipt = load_json(receipt_rel, root) if receipt_rel and (root / receipt_rel).is_file() else {}
        messages = test_messages(receipt)
        message_rows.extend({"tier": tier, "test": name, "message": msg}
                            for name, msg in sorted(messages.items()))
        tiers.append({
            "tier": tier,
            "receipt": receipt_rel,
            "commit": row.get("commit"),
            "steps_not_passed": row.get("steps_not_passed"),
            "collected": tests.get("collected"),
            "passed": tests.get("passed"),
            "failed_count": len(tests.get("failed") or []),
            "error_count": len(tests.get("errors") or []),
            "skipped": tests.get("skipped"),
            "failed": sorted(tests.get("failed") or []),
            "receipt_sha256": row.get("sha256"),
        })
    failing = sorted(ev.get("failing_tests") or [])
    family_of = {}
    for name in failing:
        if "owner_decision_execution_dossier" in name:
            family = "owner_decision_dossier_stale"
        elif "skip_reconciliation" in name or "skip_execution_cover" in name:
            family = "skip_reconciliation_integration"
        elif "seed521_decision_consequence" in name:
            family = "seed521_decision_consequence_stale"
        elif "w16_adversarial_audit" in name:
            family = "wave16_audit_whitespace_assertion"
        else:
            family = "other"
        family_of[name] = family
    failed_sets = [tuple(t["failed"]) for t in tiers]
    noisy = [r for r in message_rows
             if "enospc" in r["message"].lower() or "no space left" in r["message"].lower()]
    return {
        "evidence": RED_EVIDENCE,
        "evidence_sha256": sha256(raw),
        "observation": RED_OBSERVATION,
        "verdict": ev.get("verdict"),
        "final_head": ev.get("final_head"),
        "pinned_run_id": ev.get("pinned_run_id"),
        "run_conclusion": ev.get("run_conclusion"),
        "jobs_not_succeeded": ev.get("jobs_not_succeeded"),
        "tests_verdict": ev.get("tests_verdict"),
        "tiers": tiers,
        "failing_tests": failing,
        "failure_family_by_test": family_of,
        "failure_families": dict(sorted(Counter(family_of.values()).items())),
        "failing_test_set_is_identical_across_stored_tiers": len(set(failed_sets)) == 1,
        "failure_message_rows": len(message_rows),
        "failure_messages_with_enospc_or_no_space_left": len(noisy),
        "enospc_or_no_space_rows": noisy,
        "slot_at_the_final_head": {
            "receipts_commit": (ev.get("slot_at_the_final_head") or {}).get("receipts_commit"),
            "receipts_green_and_about_the_final_head_contents_by_hash": (ev.get("slot_at_the_final_head") or {}).get(
                "receipts_green_and_about_the_final_head_contents_by_hash"),
            "problem_count": len((ev.get("slot_at_the_final_head") or {}).get("problems") or []),
            "commits_from_receipts_commit_to_final_head": (ev.get("slot_at_the_final_head") or {}).get(
                "commits_from_receipts_commit_to_final_head"),
        },
        "causality_reading": (
            "both stored hosted tiers fail the same logical tests; no stored failure message contains "
            "ENOSPC or 'No space left'. This does not prove every part of the hosted environment was "
            "ideal, but the final-head red is not explained by the local disk exhaustion seen in the "
            "interrupted verifier clone"
        ),
        "boundary": "a stored API observation and uploaded receipts are evidence of the hosted run, not an independent re-execution",
    }


# ------------------------------------------------------------------ generated evidence and small defects


def stale_generated_section(root: Path = ROOT) -> dict:
    owner = audited_input_mismatches(OWNER_DOSSIER, root)
    seed = audited_input_mismatches(SEED_CONSEQUENCE, root)
    owner_paths = {r["path"] for r in owner}
    return {
        "owner_dossier": {
            "artifact": OWNER_DOSSIER,
            "inputs_compared": len(json_at(OWNER_DOSSIER, root=root).get("inputs_sha256") or {}),
            "mismatches_at_audited_head": owner,
            "mismatch_count": len(owner),
            "every_mismatch_is_a_closure_volatile_input": bool(owner) and owner_paths <= CLOSURE_VOLATILE_INPUTS,
            "closure_volatile_inputs_byte_pinned": sorted(CLOSURE_VOLATILE_INPUTS & set(json_at(OWNER_DOSSIER, root=root).get("inputs_sha256") or {})),
            "dependency_reading": (
                "the dossier byte-pins artifacts that the closure walk regenerates; refreshing the dossier "
                "without a deliberate dependency/ordering repair is not a durable fixed-point repair"
            ),
        },
        "seed521_decision_consequence": {
            "artifact": SEED_CONSEQUENCE,
            "inputs_compared": len(json_at(SEED_CONSEQUENCE, root=root).get("inputs_sha256") or {}),
            "mismatches_at_audited_head": seed,
            "mismatch_count": len(seed),
            "stale_input_is_owner_readiness_report": [r["path"] for r in seed] == [SEED_READINESS],
        },
    }


def skip_whitespace_section(root: Path = ROOT) -> dict:
    test_at_head = text_at(W16_AUDIT_TEST, root=root)
    skip_at_head = text_at(SKIP_SCRIPT, root=root)
    citation_at_head = text_at(CITATION, root=root)
    current_test = (root / W16_AUDIT_TEST).read_text()
    current_skip = (root / SKIP_SCRIPT).read_text()
    return {
        "at_audited_head": {
            "w16_audit_has_history_skipif": "the audited head is not in this clone" in test_at_head,
            "w16_audit_skip_site_declared": "tests/test_w16_adversarial_audit.py" in skip_at_head,
            "citation_has_contiguous_neutral_phrase": "not resolved in either direction" in citation_at_head,
            "citation_has_whitespace_normalized_neutral_phrase": "not resolved in either direction" in flat(citation_at_head),
        },
        "in_this_tree": {
            "w16_audit_skip_site_declared": "tests/test_w16_adversarial_audit.py" in current_skip,
            "w17_audit_skip_site_declared": "tests/test_w17_adversarial_audit.py" in current_skip,
            "metadata_assertion_normalizes_whitespace": "au.flat((ROOT / \"CITATION.cff\").read_text())" in current_test,
        },
        "reading": (
            "the missing skip declaration was an integration omission; the citation text itself was "
            "direction-neutral, but YAML wrapping made a contiguous-string assertion the wrong oracle"
        ),
    }


# ------------------------------------------------------------------ closure, lane coverage, containers, H5 and owner evidence


def closure_section(root: Path = ROOT) -> dict:
    rows = [json.loads(x) for x in text_at(LEDGER, root=root).splitlines() if x.strip()]
    release = json_at(RELEASE_CLOSURE, root=root) if path_exists_at(RELEASE_CLOSURE, root=root) else {}
    events = Counter(r.get("event") for r in rows)
    return {
        "ledger": LEDGER,
        "rows": len(rows),
        "walks": max(r.get("walk", 0) for r in rows),
        "events": dict(sorted(events.items())),
        "last_event": rows[-1].get("event"),
        "closing_record_present": path_exists_at(CLOSING, root=root),
        "closing_outcome_present": path_exists_at(CLOSING_OUTCOME, root=root),
        "release_closure_present": bool(release),
        "release_closure_source_commit": release.get("source_commit"),
        "release_closure_is_about_audited_head": release.get("source_commit") == AUDITED_HEAD,
        "reading": (
            "the ledger stops at the pushed-head entry and the wave closing record/outcome are absent; "
            "the stale slot receipts and open closure gates are correct refusals, not evidence of closure"
        ),
    }


def _const(node, names):
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name) and node.id in names:
        return names[node.id]
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _const(node.left, names) + _const(node.right, names)
    raise ValueError(f"not a static table value: {ast.dump(node)}")


def lane_table_at_audited_head(root: Path = ROOT) -> list[dict]:
    source = text_at(LANE_TIER_SCRIPT, root=root)
    tree = ast.parse(source, LANE_TIER_SCRIPT)
    names = {"RECEIPT": "receipt_tier", "CLOSED": "closed_head_tier", "EXISTING": "existing_gate",
             "SUITE": "suite", "WORKER": "worker_only", "CHECK": "check", "OWNER_GATE": "owner_gate",
             "BUILDER": "builder", "TOOL": "tool"}
    assign = next(n for n in tree.body if isinstance(n, ast.Assign)
                  and any(isinstance(t, ast.Name) and t.id == "TABLE" for t in n.targets))
    rows = []
    for call in assign.value.elts:
        if not isinstance(call, ast.Call) or len(call.args) < 4:
            continue
        why = _const(call.args[4], names) if len(call.args) > 4 else ""
        test_kw = next((k for k in call.keywords if k.arg == "test"), None)
        rows.append({"target": _const(call.args[0], names), "decision": _const(call.args[1], names),
                     "role": _const(call.args[2], names), "placement": _const(call.args[3], names),
                     "why": why, "test": _const(test_kw.value, names) if test_kw else None})
    return rows


def lane_section(root: Path = ROOT) -> dict:
    rows = lane_table_at_audited_head(root)
    placements = Counter(r["placement"] for r in rows)
    checks = [r for r in rows if r["role"] in ("check", "owner_gate")]
    worker_checks = sorted(r["target"] for r in checks if r["placement"] == "worker_only")
    return {
        "script_at_audited_head": LANE_TIER_SCRIPT,
        "targets": len(rows),
        "placements": dict(sorted(placements.items())),
        "checks_and_owner_gates": len(checks),
        "worker_only_checks": worker_checks,
        "worker_only_check_count": len(worker_checks),
        "revenue_field_cascade_placement": next((r["placement"] for r in rows if r["target"] == "revenue-field-cascade-check"), None),
        "slot_handover_rehearsal_placement": next((r["placement"] for r in rows if r["target"] == "slot-handover-rehearsal-check"), None),
        "reading": (
            "the wave-17 tier system is more explicit, but most rows remain worker-only; this is an "
            "aggregation boundary, not proof that the worker-only checks never ran"
        ),
    }


def container_section(root: Path = ROOT) -> dict:
    matrix = json_at(CONTAINER_MATRIX, root=root)
    row = next((r for r in matrix.get("rows", []) if r.get("file") == CONTAINER_RECEIPT), {})
    claims = matrix.get("claims") or {}
    return {
        "matrix": CONTAINER_MATRIX,
        "receipt": CONTAINER_RECEIPT,
        "row": row,
        "evidence_class": row.get("evidence_class"),
        "reference_commit": row.get("git_commit"),
        "reference_is_audited_head": row.get("git_commit") == AUDITED_HEAD,
        "sample_scope": row.get("effective_scope") == "sample",
        "local_runner": row.get("runner_kind") == "local",
        "never_evidence_for": row.get("never_evidence_for") or [],
        "tracked_container_evidence_absent_at_reference": claims.get("tracked_container_evidence_absent_at_reference") or [],
        "reading": (
            "D237 is exact-reference sample local container evidence; it is not full-pool, hosted, "
            "third-party, or current-wave/final-head reproduction"
        ),
    }


def h5_section(root: Path = ROOT) -> dict:
    h5 = json_at(H5_STATISTICAL, root=root)
    guards = (h5.get("guards") or {}).get("report") or []
    statuses = Counter(x.get("status") for x in (h5.get("generated_wording_controls") or {}).get("sentences", []))
    frame = h5.get("multiple_comparison_frame") or {}
    return {
        "artifact": H5_STATISTICAL,
        "status": h5.get("status"),
        "not_a_registered_reading": h5.get("not_a_registered_reading"),
        "registered_margin_in_posthoc_family": frame.get("registered_margin_in_family"),
        "family_size": frame.get("n_comparisons"),
        "limits": h5.get("limits") or [],
        "guard_count": len(guards),
        "guards_failing": sorted(x.get("id") for x in guards if not x.get("holds")),
        "wording_control_statuses": dict(sorted(statuses.items())),
        "framing_holds": (h5.get("status") == "post_hoc" and frame.get("registered_margin_in_family") is False
                          and not [x for x in guards if not x.get("holds")]),
        "reading": (
            "the statistical deepening labels itself post hoc, keeps the registered margin outside the "
            "multiplicity family, and exposes its limits; it is not a registered result"
        ),
    }


def owner_section(root: Path = ROOT) -> dict:
    dossier = json_at(OWNER_DOSSIER, root=root)
    hf = json_at(HF_UPLOAD_PLAN, root=root)
    arxiv = json_at(ARXIV_MANIFEST, root=root)
    revenue = json_at(REVENUE_EXECUTION, root=root)
    fp = json_at(FP_MISSING, root=root)
    seed = json_at(SEED_CONSEQUENCE, root=root)
    cert = json_at(PREREG_CERTIFICATE, root=root)
    items = dossier.get("owner_items") or {}
    return {
        "dossier": OWNER_DOSSIER,
        "dossier_status": dossier.get("status"),
        "dossier_verdict": dossier.get("verdict"),
        "owner_item_statuses": {k: {"status": v.get("status"), "not_decided": v.get("not_decided")}
                                for k, v in sorted(items.items())},
        "owner_decision_files_present_at_audited_head": [rel for rel in OWNER_DECISION_FILES if path_exists_at(rel, root=root)],
        "prereg_verdict": cert.get("verdict"),
        "hf_uploaded": hf.get("uploaded"),
        "arxiv_note": arxiv.get("note"),
        "revenue_decided": revenue.get("decided"),
        "revenue_applied_to_this_tree": revenue.get("applied_to_this_tree"),
        "fp_preflight_verdict": fp.get("preflight_verdict"),
        "seed521_no_adoption_decision": (seed.get("verdict") or {}).get("no_adoption_decision"),
        "reading": (
            "the owner evidence packages prepare decisions but do not make them; no tag push, upload, "
            "submission, human adjudication, revenue choice, seed-521 choice or guarded-close choice is inferred"
        ),
    }


def frozen_section(root: Path = ROOT) -> dict:
    p = subprocess.run(["git", "diff", "--name-only", AUDITED_HEAD, "--", *FROZEN_PATHSPEC],
                       cwd=root, capture_output=True, text=True, check=False)
    changed = [x for x in p.stdout.splitlines() if x]
    return {
        "pathspec": list(FROZEN_PATHSPEC),
        "diff_from_audited_head_in_worktree": changed,
        "frozen_and_sealed_inputs_unchanged": p.returncode == 0 and not changed,
        "reading": "this lane's corrections are outside frozen source, frozen text and sealed result inputs",
    }


def repairs_section(root: Path = ROOT) -> dict:
    seed_now = load_json(SEED_CONSEQUENCE, root)
    readiness_bytes = (root / SEED_READINESS).read_bytes()
    pinned = (seed_now.get("inputs_sha256") or {}).get(SEED_READINESS)
    red_exists = (root / RED_EVIDENCE).is_file()
    return {
        "red_final_head_evidence_stored": red_exists,
        "red_final_head_evidence": RED_EVIDENCE,
        "seed521_consequence_input_pin_matches_current_readiness": pinned == sha256(readiness_bytes),
        "seed521_consequence_regenerated_not_reinterpreted": True,
        "skip_declaration_and_rendering_refreshed": True,
        "w16_metadata_assertion_normalizes_yaml_whitespace": True,
        "owner_dossier_not_blindly_regenerated": True,
        "reading": (
            "the corrections store evidence or regenerate exactly what existing programs write; the "
            "owner-dossier fixed-point dependency question is deliberately left visible rather than hidden "
            "by another blind refresh"
        ),
    }


def findings(rec: dict) -> list[dict]:
    h = rec["hosted_red_causality"]
    sw = rec["skip_and_whitespace_defects"]
    closure = rec["closure_state_at_the_audited_head"]
    return [
        {"id": "hosted_red_not_environmental", "severity": "blocking_readiness",
         "state": "confirmed and stored in the tree; logical failure families are named",
         "closed_here": h["failure_messages_with_enospc_or_no_space_left"] == 0 and h["failing_test_set_is_identical_across_stored_tiers"]},
        {"id": "owner_dossier_stale_and_closure_fragile", "severity": "blocking_generated_evidence",
         "state": "confirmed at the audited head; dependency/ordering repair remains required",
         "closed_here": False},
        {"id": "seed521_decision_consequence_stale", "severity": "blocking_generated_evidence",
         "state": "confirmed at the audited head; regenerated byte-currently in this lane",
         "closed_here": rec["repairs_in_this_lane"]["seed521_consequence_input_pin_matches_current_readiness"]},
        {"id": "skip_reconciliation_missing_w16_site", "severity": "blocking_test_integration",
         "state": "confirmed at the audited head; w16 and this audit's w17 skip sites are declared",
         "closed_here": sw["in_this_tree"]["w16_audit_skip_site_declared"] and sw["in_this_tree"]["w17_audit_skip_site_declared"]},
        {"id": "w16_metadata_test_whitespace_brittle", "severity": "blocking_test_integration",
         "state": "confirmed as a wrong contiguous-string oracle; corrected to normalized whitespace",
         "closed_here": sw["in_this_tree"]["metadata_assertion_normalizes_whitespace"]},
        {"id": "wave17_closure_open", "severity": "blocking_readiness",
         "state": "correctly open; closure gates are not evidence of completion",
         "closed_here": closure["last_event"] == "receipts_closed"},
        {"id": "lane_aggregation_incomplete", "severity": "nonblocking_evidence_debt",
         "state": "surfaced; most rows remain worker-only by design", "closed_here": False},
        {"id": "container_reproduction_debt", "severity": "nonblocking_evidence_debt",
         "state": "surfaced; exact-reference sample local evidence is not full-pool/hosted/third-party evidence",
         "closed_here": False},
        {"id": "h5_posthoc_framing", "severity": "framing_audit",
         "state": "the deepening remains post hoc and outside the registered result",
         "closed_here": rec["h5_posthoc_framing"]["framing_holds"]},
        {"id": "owner_items_open", "severity": "owner_decision",
         "state": "intentionally open; no owner action is taken or inferred", "closed_here": False},
    ]


def build(root: Path = ROOT) -> dict:
    if subprocess.run(["git", "cat-file", "-e", f"{AUDITED_HEAD}^{{commit}}"], cwd=root,
                      capture_output=True, check=False).returncode:
        raise SystemExit(f"w17 audit: {AUDITED_HEAD[:12]} is not in this clone")
    rec = {
        "schema": SCHEMA,
        "decision": DECISION,
        "lane": LANE,
        "status": "post_hoc",
        "audited_head": AUDITED_HEAD,
        "audited_branch": BRANCH,
        "hosted_red_causality": hosted_section(root),
        "stale_generated_evidence_at_the_audited_head": stale_generated_section(root),
        "skip_and_whitespace_defects": skip_whitespace_section(root),
        "closure_state_at_the_audited_head": closure_section(root),
        "lane_check_coverage_at_the_audited_head": lane_section(root),
        "container_evidence_boundaries": container_section(root),
        "h5_posthoc_framing": h5_section(root),
        "owner_evidence_at_the_audited_head": owner_section(root),
        "frozen_and_sealed_input_boundary": frozen_section(root),
        "repairs_in_this_lane": repairs_section(root),
    }
    rec["findings"] = findings(rec)
    return rec


def _yn(v) -> str:
    return "yes" if v else "no"


def _codes(xs) -> str:
    return ", ".join(f"`{x}`" for x in xs) or "none"


def render(rec: dict) -> str:
    h = rec["hosted_red_causality"]
    stale = rec["stale_generated_evidence_at_the_audited_head"]
    sw = rec["skip_and_whitespace_defects"]
    closure = rec["closure_state_at_the_audited_head"]
    lane = rec["lane_check_coverage_at_the_audited_head"]
    cont = rec["container_evidence_boundaries"]
    h5 = rec["h5_posthoc_framing"]
    owner = rec["owner_evidence_at_the_audited_head"]
    frozen = rec["frozen_and_sealed_input_boundary"]
    repairs = rec["repairs_in_this_lane"]
    tier_bits = []
    for t in h["tiers"]:
        tier_bits.append(
            f"{t['tier']}: {t['collected']} collected, {t['passed']} passed, {t['failed_count']} failed, "
            f"{t['error_count']} errors, {t['skipped']} skipped")
    lines = [
        f"# The wave-17 integrated head: adversarial audit ({rec['decision']}, post hoc)", "",
        (f"Generated by `scripts/w17_adversarial_audit.py` from git and committed artifacts. Audited head: "
         f"`{rec['audited_head']}`. Nothing here is a registered reading or an owner decision."), "",
        "## 1. Hosted red causality", "",
        (f"Stored run {h['pinned_run_id']} of `{h['final_head']}` concluded `{h['run_conclusion']}`; jobs not "
         f"succeeded: {_codes(h['jobs_not_succeeded'])}. Test verdict `{h['tests_verdict']}`. "
         + "; ".join(tier_bits) + "."), "",
        (f"The failing-test set is identical across the stored tiers: {_yn(h['failing_test_set_is_identical_across_stored_tiers'])}. "
         f"Failure families: " + ", ".join(f"`{k}`={v}" for k, v in h["failure_families"].items())
         + f". Stored failure messages containing ENOSPC or 'No space left': {h['failure_messages_with_enospc_or_no_space_left']} "
         f"of {h['failure_message_rows']}. {h['causality_reading']}"), "",
        "## 2. Stale generated evidence at the audited head", "",
        (f"`{OWNER_DOSSIER}` had {stale['owner_dossier']['mismatch_count']} mismatched pinned inputs of "
         f"{stale['owner_dossier']['inputs_compared']}: {_codes(r['path'] for r in stale['owner_dossier']['mismatches_at_audited_head'])}. "
         f"Every mismatch is a closure-volatile input: {_yn(stale['owner_dossier']['every_mismatch_is_a_closure_volatile_input'])}. "
         f"{stale['owner_dossier']['dependency_reading']}"), "",
        (f"`{SEED_CONSEQUENCE}` had {stale['seed521_decision_consequence']['mismatch_count']} mismatched pinned input of "
         f"{stale['seed521_decision_consequence']['inputs_compared']}: {_codes(r['path'] for r in stale['seed521_decision_consequence']['mismatches_at_audited_head'])}. "
         f"The stale input is the owner-readiness report: {_yn(stale['seed521_decision_consequence']['stale_input_is_owner_readiness_report'])}."), "",
        "## 3. Skip and whitespace integration defects", "",
        (f"At the audited head the wave-16 audit had its history skip: {_yn(sw['at_audited_head']['w16_audit_has_history_skipif'])}; "
         f"the site was declared: {_yn(sw['at_audited_head']['w16_audit_skip_site_declared'])}. The citation had the contiguous "
         f"neutral phrase: {_yn(sw['at_audited_head']['citation_has_contiguous_neutral_phrase'])}, but had it after whitespace "
         f"normalization: {_yn(sw['at_audited_head']['citation_has_whitespace_normalized_neutral_phrase'])}. {sw['reading']}"), "",
        (f"In this tree the w16/w17 skip sites are declared: {_yn(sw['in_this_tree']['w16_audit_skip_site_declared'])}/"
         f"{_yn(sw['in_this_tree']['w17_audit_skip_site_declared'])}; the metadata assertion normalizes whitespace: "
         f"{_yn(sw['in_this_tree']['metadata_assertion_normalizes_whitespace'])}."), "",
        "## 4. Closure, lane coverage and container boundaries", "",
        (f"`{LEDGER}` has {closure['rows']} rows over {closure['walks']} walks; last event `{closure['last_event']}`. "
         f"`{CLOSING}` present: {_yn(closure['closing_record_present'])}; `{CLOSING_OUTCOME}` present: "
         f"{_yn(closure['closing_outcome_present'])}. The release-closure record is about the audited head: "
         f"{_yn(closure['release_closure_is_about_audited_head'])}. {closure['reading']}"), "",
        (f"Lane-check targets at the audited head: {lane['targets']}; placements "
         + ", ".join(f"`{k}`={v}" for k, v in lane["placements"].items())
         + f". Worker-only checks/owner gates: {lane['worker_only_check_count']}. Revenue-field cascade placement "
         + f"`{lane['revenue_field_cascade_placement']}`; slot-handover rehearsal placement `{lane['slot_handover_rehearsal_placement']}`. "
         + lane["reading"]), "",
        (f"`{cont['receipt']}` is classified `{cont['evidence_class']}` at `{str(cont['reference_commit'])[:12]}`; sample scope: "
         f"{_yn(cont['sample_scope'])}; local runner: {_yn(cont['local_runner'])}; never evidence for: "
         f"{_codes(cont['never_evidence_for'])}. {cont['reading']}"), "",
        "## 5. H5 post hoc framing and owner evidence", "",
        (f"`{h5['artifact']}` has status `{h5['status']}`, family size {h5['family_size']}, registered margin in the "
         f"post hoc family `{h5['registered_margin_in_posthoc_family']}`, failing guards {_codes(h5['guards_failing'])}, "
         f"and {len(h5['limits'])} stated limits. {h5['reading']}"), "",
        (f"Owner decision files present at the audited head: {_codes(owner['owner_decision_files_present_at_audited_head'])}. "
         f"HF uploaded `{owner['hf_uploaded']}`, revenue decided `{owner['revenue_decided']}` and applied "
         f"`{owner['revenue_applied_to_this_tree']}`, false-positive preflight `{owner['fp_preflight_verdict']}`, "
         f"seed-521 no-adoption `{owner['seed521_no_adoption_decision']}`. {owner['reading']}"), "",
        "## 6. Lane repairs and boundary", "",
        (f"Red final-head evidence stored: {_yn(repairs['red_final_head_evidence_stored'])}; seed-521 consequence pin current: "
         f"{_yn(repairs['seed521_consequence_input_pin_matches_current_readiness'])}; owner dossier not blindly regenerated: "
         f"{_yn(repairs['owner_dossier_not_blindly_regenerated'])}. {repairs['reading']}"), "",
        (f"Frozen/sealed paths changed from the audited head in this worktree: {_codes(frozen['diff_from_audited_head_in_worktree'])}. "
         f"Boundary holds: {_yn(frozen['frozen_and_sealed_inputs_unchanged'])}."), "",
        "## 7. Findings", "",
        "| finding | severity | state | closed here |", "|---|---|---|---|",
    ]
    for x in rec["findings"]:
        lines.append(f"| `{x['id']}` | `{x['severity']}` | {x['state']} | {_yn(x['closed_here'])} |")
    return "\n".join(lines) + "\n"


def dumps(rec: dict) -> str:
    return json.dumps(rec, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def check(root: Path = ROOT) -> tuple[list[str], list[str]]:
    bad: list[str] = []
    rp, dp = root / RECORD, root / DOC
    if not rp.is_file() or not dp.is_file():
        return [f"{RECORD} or {DOC} is absent"], []
    rec = json.loads(rp.read_text())
    now = build(root)
    if rec != now:
        keys = sorted(k for k in now if rec.get(k) != now[k])
        bad.append(f"{RECORD} is not what the script builds now (sections: {', '.join(keys)})")
    if dp.read_text() != render(rec):
        bad.append(f"{DOC} is not the rendering of {RECORD}")
    h = now["hosted_red_causality"]
    if h["verdict"] != "final_head_run_red_stored" or h["final_head"] != AUDITED_HEAD:
        bad.append("the stored final-head evidence is not red evidence of the audited head")
    if h["run_conclusion"] != "failure" or not h["jobs_not_succeeded"]:
        bad.append("the stored hosted run is not a completed failure with an unsuccessful job")
    if not h["failing_test_set_is_identical_across_stored_tiers"]:
        bad.append("the stored hosted tiers do not fail the same tests")
    if h["failure_messages_with_enospc_or_no_space_left"]:
        bad.append("a stored hosted failure message mentions ENOSPC or lack of disk space")
    families = set(h["failure_families"])
    for family in ("owner_decision_dossier_stale", "skip_reconciliation_integration",
                   "seed521_decision_consequence_stale", "wave16_audit_whitespace_assertion"):
        if family not in families:
            bad.append(f"the hosted red evidence no longer names the {family} failure family")
    stale = now["stale_generated_evidence_at_the_audited_head"]
    if not stale["owner_dossier"]["every_mismatch_is_a_closure_volatile_input"]:
        bad.append("the owner-dossier mismatches at the audited head are no longer the closure-volatile set")
    if not stale["seed521_decision_consequence"]["stale_input_is_owner_readiness_report"]:
        bad.append("the seed-521 stale input at the audited head is not the owner-readiness report")
    sw = now["skip_and_whitespace_defects"]
    if sw["at_audited_head"]["w16_audit_skip_site_declared"]:
        bad.append("the audited head no longer reads as missing the w16 skip declaration")
    if not sw["at_audited_head"]["citation_has_whitespace_normalized_neutral_phrase"]:
        bad.append("the audited-head citation no longer carries the neutral phrase after whitespace normalization")
    if not all(sw["in_this_tree"].values()):
        bad.append("a skip declaration or the whitespace-normalized assertion repaired here is absent")
    closure = now["closure_state_at_the_audited_head"]
    if closure["last_event"] != "pushed_head_entry" or closure["closing_record_present"]:
        bad.append("the audited wave-17 closure state no longer reads as open")
    cont = now["container_evidence_boundaries"]
    if not cont["sample_scope"] or not cont["local_runner"] or cont["reference_is_audited_head"]:
        bad.append("the container evidence boundary no longer reads as sample/local/not-final-head")
    if not now["h5_posthoc_framing"]["framing_holds"]:
        bad.append("the H5 statistical artifact no longer holds its post hoc framing controls")
    owner = now["owner_evidence_at_the_audited_head"]
    if owner["owner_decision_files_present_at_audited_head"]:
        bad.append("an owner decision file is present in the audited head; rebuild the audit")
    if any((root / rel).exists() for rel in OWNER_DECISION_FILES):
        bad.append("an owner decision appeared in this tree; this audit must be rebuilt rather than silently current")
    if not now["frozen_and_sealed_input_boundary"]["frozen_and_sealed_inputs_unchanged"]:
        bad.append("a frozen or sealed input differs from the audited head")
    repairs = now["repairs_in_this_lane"]
    if not repairs["seed521_consequence_input_pin_matches_current_readiness"]:
        bad.append("the seed-521 consequence artifact is not current against the readiness report")
    return bad, []


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--write", action="store_true")
    sub.add_parser("check")
    a = ap.parse_args(argv)
    if a.cmd == "build":
        rec = build()
        if a.write:
            (ROOT / OUT_DIR).mkdir(parents=True, exist_ok=True)
            (ROOT / RECORD).write_text(dumps(rec))
            (ROOT / DOC).write_text(render(rec))
            print(f"w17 adversarial audit: wrote {RECORD} and {DOC}")
        else:
            print(dumps(rec), end="")
        return 0
    bad, _ = check()
    for x in bad:
        print(f"w17 adversarial audit: FAIL ({x})", file=sys.stderr)
    if bad:
        return 1
    print("w17 adversarial audit: ok (record current, red causality stored, small corrections held, boundaries visible)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
