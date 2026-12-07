"""Hostile audit of the wave-21 integrated head and its verifier outcome (D297, post hoc).

    uv run python scripts/w21_verifier_integration_audit.py build --write   # record + rendering
    uv run python scripts/w21_verifier_integration_audit.py check           # write nothing

The audited object is the exact pushed integration head, not this lane's later tree. A
temporary detached worktree of that head is used for the two generated fixed-point
comparisons and for the release-ordering verdict, so uncommitted lane files cannot change
the answer. The correction section then reads this checkout and records whether the two
stale artifacts were repaired and whether the completed red final hosted run is stored as
red evidence.

This artifact is evidence hygiene. It does not edit frozen text or a sealed result input,
run an agent, call a provider, decide an owner question, upload, submit, tag or open a pull
request. In particular, a generated-artifact repair is not validation, an open release
layer is not a failed upload, and red hosted evidence is not a green validation run.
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
DECISION = "D297"
LANE = "adversarial-w21-verifier-integration-audit"
AUDITED_HEAD = "16671503b1ac61336ab27584fafa1973010d8dcc"
WAVE20_HEAD = "d05f21e5daa9a988e6922c06ee51b2946735e984"
BRANCH = "hillclimb/w21-integrated-malha"
RED_RUN_ID = 47710382492
OUT_DIR = "results/audit/w21_verifier_integration"
RECORD = f"{OUT_DIR}/AUDIT.json"
DOC = f"{OUT_DIR}/AUDIT.md"
SCHEMA = "malha-w21-verifier-integration-audit/1"
DECISIONS = "docs/DECISIONS.md"
W21_RED = "results/ci/final_head_tests/w21/FINAL_HEAD_TESTS.json"
RUN_ATTEMPTS = "results/ci/run_attempts/{wave}/RUN_ATTEMPTS.json"
EXPECTED_LANES = (
    "revenue-field-generated-cascade-fixedpoint",
    "release-ordering-stale-finalhead-repair",
    "exact-finalhead-hosted-validation-completion",
    "wave17-closure-execution-resume",
    "container-fullpool-currenthead-evidence",
    "closedwave-currentbyte-experiment-activation",
    "owner-external-evidence-consequence-deepening",
    "h5-falsepositive-scientific-deepening",
    "hf-release-upload-readiness-finalization",
)
REJECTED_LANE = "adversarial-w20-verifier-integration-audit"
EXPECTED_FAILURES = (
    "tests.test_skip_reconciliation::test_the_committed_reconciliation_is_the_rendering_and_has_no_problem",
    "tests.test_skip_reconciliation::test_the_gate_holds_here_slot_included",
    "tests.test_w19_ready_verifier_audit::test_the_committed_record_is_current_and_is_its_rendering",
    "tests.test_w19_ready_verifier_audit::test_the_record_is_wholly_compared_not_rendering_only",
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
    base = Path(tempfile.mkdtemp(prefix="malha-w21-audit-"))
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


def merge_rows(root: Path = ROOT) -> list[dict]:
    fmt = "%H%x00%P%x00%s"
    out = git_text("rev-list", "--min-parents=2", f"--format={fmt}", "--no-commit-header",
                   f"{WAVE20_HEAD}..{AUDITED_HEAD}", root=root)
    rows = []
    for line in out.splitlines():
        commit, parents, subject = line.split("\x00", 2)
        parent2 = parents.split()[1]
        m = re.search(r"origin/hillclimb/w21/malha-([^']+)' into", subject)
        rows.append({"merge_commit": commit, "worker_head": parent2, "subject": subject,
                     "lane": m.group(1) if m else None,
                     "worker_head_is_ancestor_of_audited_head": is_ancestor(parent2, AUDITED_HEAD, root)})
    rows.reverse()      # integration order, oldest first
    return rows


def decision_entry(number: str, root: Path = ROOT) -> str:
    text = (root / DECISIONS).read_text()
    m = re.search(rf"^## {re.escape(number)}\b.*?(?=^## D\d+\b|\Z)", text,
                  re.MULTILINE | re.DOTALL)
    return m.group(0) if m else ""


def numstat(path: str, a: str = WAVE20_HEAD, b: str = AUDITED_HEAD, root: Path = ROOT) -> tuple[int, int]:
    out = git_text("diff", "--numstat", a, b, "--", path, root=root).strip()
    if not out:
        return 0, 0
    add, delete, _ = out.split(None, 2)
    return int(add), int(delete)


def scope_section(root: Path = ROOT) -> dict:
    base = git_text("merge-base", WAVE20_HEAD, AUDITED_HEAD, root=root).strip()
    commits = int(git_text("rev-list", "--count", f"{WAVE20_HEAD}..{AUDITED_HEAD}", root=root))
    merges = int(git_text("rev-list", "--count", "--min-parents=2",
                          f"{WAVE20_HEAD}..{AUDITED_HEAD}", root=root))
    stat = git_text("diff", "--numstat", WAVE20_HEAD, AUDITED_HEAD, root=root)
    files, insertions, deletions = 0, 0, 0
    for line in stat.splitlines():
        a, d, _ = line.split(None, 2)
        files += 1
        insertions += int(a) if a.isdigit() else 0
        deletions += int(d) if d.isdigit() else 0
    return {
        "audited_head": AUDITED_HEAD,
        "audited_branch": BRANCH,
        "wave20_head": WAVE20_HEAD,
        "merge_base_is_exactly_wave20_head": base == WAVE20_HEAD,
        "range_commits": commits,
        "range_merge_commits": merges,
        "range_files_changed_by_numstat": files,
        "range_insertions": insertions,
        "range_deletions": deletions,
        "audit_is_about_exact_pushed_head_not_this_lanes_tree": True,
    }


def fixedpoint_section(wt: Path) -> dict:
    """Compare the audited bytes with what their owning programs build in that clean tree."""
    skip = load_module(wt / "scripts/skip_reconciliation.py", "_malha_w21audit_audited_skip")
    idx = skip.build(wt)
    skip_rows = []
    for rel, rebuilt in skip.outputs(idx).items():
        committed = (wt / rel).read_text() if (wt / rel).is_file() else None
        skip_rows.append({"file": rel, "committed_is_rebuilt_bytes": committed == rebuilt,
                          "committed_sha256": None if committed is None else sha256(committed.encode()),
                          "rebuilt_sha256": sha256(rebuilt.encode())})
    w19 = load_module(wt / "scripts/w19_ready_verifier_audit.py", "_malha_w21audit_audited_w19")
    rebuilt = w19.build(wt)
    committed = json.loads((wt / w19.RECORD).read_text())
    changed = sorted(k for k in rebuilt if committed.get(k) != rebuilt.get(k))
    old_fr = committed.get("scientific_and_frozen_boundary", {})
    new_fr = rebuilt.get("scientific_and_frozen_boundary", {})
    misses = [r["file"] for r in skip_rows if not r["committed_is_rebuilt_bytes"]]
    if changed:
        misses.append(w19.RECORD)
    return {
        "skip_reconciliation": {
            "rows": skip_rows,
            "receipt_rows_in_rebuild": len(idx["receipts"]),
            "groups_in_rebuild": len(idx["groups"]),
            "logical_problems_in_rebuild": len(idx["problems"]),
            "commits_needed_in_rebuild": idx["commits_needed"],
        },
        "w19_ready_verifier_audit": {
            "record": w19.RECORD,
            "doc": w19.DOC,
            "committed_record_is_rebuild": committed == rebuilt,
            "changed_top_level_sections": changed,
            "last_decision_committed": old_fr.get("last_decision_in_this_tree"),
            "last_decision_rebuilt": new_fr.get("last_decision_in_this_tree"),
            "committed_doc_is_rendering_of_committed_record":
                (wt / w19.DOC).read_text() == w19.render(committed),
        },
        "stale_generated_outputs_at_audited_head": sorted(misses),
        "exactly_the_two_verified_families": sorted(misses) == sorted((
            "results/ci/SKIP_RECONCILIATION.json",
            "results/ci/SKIP_RECONCILIATION.md",
            w19.RECORD,
        )),
        "reading": ("The verifier's generated-fixedpoint objection is reproduced at the exact "
                    "audited head; the logical rebuilds themselves have no skip-reconciliation problem"),
    }


def release_section(wt: Path) -> dict:
    out = wt.parent / "release-status.json"
    p = subprocess.run([sys.executable, "scripts/release_ordering.py", "status", "--json", str(out)],
                       cwd=wt, capture_output=True, text=True, check=False)
    if not out.is_file():
        raise RuntimeError("release_ordering.py status wrote no JSON: " + p.stdout[-500:] + p.stderr[-500:])
    s = json.loads(out.read_text())
    layers = [{"layer": r["layer"], "holds": r["holds"], "problem_count": len(r["problems"]),
               "first_problems": r["problems"][:3], "step": r["step"]} for r in s["layers"]]
    first_open = next((r["layer"] for r in layers if not r["holds"]), None)
    return {
        "command_exit_code": p.returncode,
        "verdict": s["verdict"],
        "next_step": s["next_step"],
        "source_commit": s["source_commit"],
        "source_commit_is_ancestor_of_audited_head": is_ancestor(str(s["source_commit"]), AUDITED_HEAD, wt),
        "layers": layers,
        "first_open_layer": first_open,
        "pre_ci_layers_hold": all(r["holds"] for r in layers if r["layer"] in
                                  ("index", "preflight", "cross_gzip", "offline_proof")),
        "ci_layer_open": first_open == "ci",
        "verdict_is_open_not_stale": s["verdict"] == "open",
        "open_means": "the first unheld closing-order layer is open; here it is the CI receipt layer",
        "open_does_not_mean": "an upload failed, a release was attempted, or source movement made the index stale",
        "reading": ("The wave-20 final-head STALE defect is repaired in the narrow ordering sense, "
                    "while lawful CI closure debt remains open"),
    }


def red_run_section(root: Path = ROOT) -> dict:
    red = load_json(W21_RED, root)
    tiers = []
    for t in red["tiers"]:
        tests = t.get("tests") or {}
        tiers.append({"tier": t["tier"], "receipt_stored": t["receipt_stored"],
                      "commit": t.get("commit"), "collected": tests.get("collected"),
                      "passed": tests.get("passed"), "failed": len(tests.get("failed", [])),
                      "errors": len(tests.get("errors", [])), "skipped": tests.get("skipped")})
    attempts = {}
    for wave in ("w13", "w17", "w18"):
        rec = json_at(AUDITED_HEAD, RUN_ATTEMPTS.format(wave=wave), root)
        attempts[wave] = {
            "run_id": rec["run_id"],
            "verdict": rec["verdict"],
            "attempts_counted_as_validation_runs": rec["attempts_counted_as_validation_runs"],
            "attempts_not_counted": rec["attempts_not_counted"],
            "last_attempt_ran_every_job": rec["last_attempt_ran_every_job"],
        }
    cancelled_counted = [a["attempt"] for rec in attempts.values()
                         for a in rec["attempts_not_counted"]
                         if a["conclusion"] == "cancelled"
                         and a["attempt"] in rec["attempts_counted_as_validation_runs"]]
    return {
        "w21_final_run": {
            "evidence_file": W21_RED,
            "verdict": red["verdict"],
            "run_id": red["pinned_run_id"],
            "status": red["run"]["status"],
            "conclusion": red["run"]["conclusion"],
            "run_attempt": red["run"]["run_attempt"],
            "tests_verdict": red["tests_verdict"],
            "runs_listed_for_the_commit": red["runs_listed_for_the_commit"],
            "jobs_not_succeeded": red["jobs_not_succeeded"],
            "failing_tests": red["failing_tests"],
            "tiers": tiers,
        },
        "w21_is_completed_failure_not_cancelled": red["run"]["status"] == "completed" and
            red["run"]["conclusion"] == "failure",
        "w21_is_one_attempt_so_no_hidden_cancelled_retry": red["run"]["run_attempt"] == 1,
        "w21_failing_tests_are_the_verified_four": tuple(red["failing_tests"]) == EXPECTED_FAILURES,
        "w21_is_not_validation": red["tests_verdict"] != "green",
        "archived_attempt_accounting": attempts,
        "cancelled_attempts_counted_as_validation_anywhere": cancelled_counted,
        "w13_cancelled_attempt_is_not_counted":
            {"attempt": 1, "conclusion": "cancelled"} in attempts["w13"]["attempts_not_counted"]
            and 1 not in attempts["w13"]["attempts_counted_as_validation_runs"],
        "red_w17_w18_attempts_are_not_counted":
            not attempts["w17"]["attempts_counted_as_validation_runs"]
            and not attempts["w18"]["attempts_counted_as_validation_runs"],
        "reading": ("Failure and cancellation are evidence of what did not validate; neither is "
                    "rewritten as a validation run"),
    }


def lane_section(root: Path = ROOT) -> dict:
    rows = merge_rows(root)
    entry = decision_entry("D291", root)
    lanes = [r["lane"] for r in rows]
    return {
        "merge_rows": rows,
        "merge_lane_order": lanes,
        "merge_lane_order_is_d291_acceptance_order": tuple(lanes) == EXPECTED_LANES,
        "every_worker_head_is_ancestor": all(r["worker_head_is_ancestor_of_audited_head"] for r in rows),
        "accepted_lane_count": len(rows),
        "rejected_lane_disclosed_in_d291": REJECTED_LANE in entry and "no inspectable" in entry,
        "rejected_lane": REJECTED_LANE,
        "d291_says_not_independent_scientific_results":
            "not nine independent scientific results" in entry,
        "reading": ("The accepted lanes are real integrated evidence-engineering/post-hoc checkpoints; "
                    "their overlap means acceptance is not nine independent scientific measurements"),
    }


def scientific_section(root: Path = ROOT) -> dict:
    frozen = diff_names(WAVE20_HEAD, AUDITED_HEAD, *FROZEN_PATHSPEC, root=root)
    readme = diff_names(WAVE20_HEAD, AUDITED_HEAD, "README.md", root=root)
    added, deleted = numstat(DECISIONS, root=root)
    entry = decision_entry("D291", root)
    h5 = text_at(AUDITED_HEAD, "results/v22_h5_fp_consequences/SUMMARY.md", root)
    entry_flat = " ".join(entry.split())
    return {
        "frozen_or_sealed_paths_changed_in_wave21_range": frozen,
        "readme_changed_in_wave21_range": readme,
        "decision_log_added_lines_in_range": added,
        "decision_log_deleted_lines_in_range": deleted,
        "decision_log_append_only_in_range": deleted == 0,
        "d291_discloses_evidence_engineering_not_science":
            "overlapping evidence-system and post-hoc-analysis checkpoints" in entry_flat,
        "d291_discloses_red_not_validation": "remains red evidence" in entry,
        "h5_false_positive_artifact_is_post_hoc": "post hoc" in h5.lower(),
        "h5_false_positive_artifact_has_no_verdict": "no false-positive verdict exists" in h5.lower(),
        "h5_confirmatory_interpretation_forbidden":
            "this false-positive consequence analysis is confirmatory" in h5.lower()
            and "| forbidden |" in h5.lower(),
        "reading": ("The committed scientific framing is conservative where it is machine-checkable; "
                    "this scan is a boundary check, not proof that no prose anywhere can be overread"),
    }


def owner_section(root: Path = ROOT) -> dict:
    pub = json_at(AUDITED_HEAD, "results/release/publication_evidence_package.json", root)
    dossier = json_at(AUDITED_HEAD, "results/owner_decision_execution_dossier/DOSSIER.json", root)
    ext = json_at(AUDITED_HEAD, "results/owner_decision_execution_dossier/EXTERNAL_EVIDENCE_DEEPENING.json", root)
    state = pub["publication_state"]
    verdict = dossier["verdict"]
    everdict = ext["verdict"]
    att_states = sorted({a["status"] for a in ext["exact_human_attestations"]})
    decision_files = [p for p, x in dossier["global_state"]["owner_decision_files"].items() if x["exists"]]
    return {
        "publication_state": state,
        "owner_template_nulls_mean_not_decided":
            pub["owner_authorization_path"]["nulls_mean_not_decided"],
        "owner_items_not_decided": verdict["all_items_not_decided"],
        "owner_item_count": len(dossier["owner_items_in_order"]),
        "owner_decision_files_present": decision_files,
        "external_evidence_verdict": everdict,
        "attestation_states": att_states,
        "no_attestation_supplied": everdict["no_attestation_supplied"],
        "hf_uploaded": state["huggingface_uploaded"],
        "github_release_created": state["github_release_created"],
        "owner_boundary_holds": (not state["owner_decision_made"] and not state["upload_performed"]
                                 and verdict["no_decision_made_by_this_lane"]
                                 and everdict["no_owner_decision_made_by_this_lane"]
                                 and not decision_files),
        "reading": "Owner questions remain open; preparation and refusal evidence is not authorization",
    }


def correction_section(root: Path = ROOT) -> dict:
    skip = load_module(root / "scripts/skip_reconciliation.py", "_malha_w21audit_current_skip")
    idx = skip.build(root)
    skip_rows = []
    for rel, rebuilt in skip.outputs(idx).items():
        f = root / rel
        skip_rows.append({"file": rel, "exists": f.is_file(),
                          "committed_is_rebuilt_bytes": f.is_file() and f.read_text() == rebuilt})
    w19 = load_module(root / "scripts/w19_ready_verifier_audit.py", "_malha_w21audit_current_w19")
    rec = json.loads((root / w19.RECORD).read_text())
    now = w19.build(root)
    sections = sorted(k for k in now if rec.get(k) != now.get(k))
    pin_text = (root / "results/ci/final_head_tests.py").read_text()
    red_present = (root / W21_RED).is_file()
    red = load_json(W21_RED, root) if red_present else {}
    d292 = decision_entry(DECISION, root)
    rows = {
        "skip_reconciliation_current": all(r["committed_is_rebuilt_bytes"] for r in skip_rows),
        "skip_reconciliation_rows": skip_rows,
        "skip_reconciliation_logical_problems": len(idx["problems"]),
        "w19_audit_record_current": not sections,
        "w19_audit_changed_sections": sections,
        "w19_audit_doc_is_rendering": (root / w19.DOC).read_text() == w19.render(rec),
        "wave21_red_pin_present": '"w21"' in pin_text and str(RED_RUN_ID) in pin_text and AUDITED_HEAD in pin_text,
        "wave21_red_evidence_stored": red_present and red.get("verdict") == "final_head_run_red_stored",
        "d292_entry_present": bool(d292),
        "d292_names_audited_head_and_red": AUDITED_HEAD[:9] in d292 and re.search(r"\bred\b", d292) is not None,
    }
    rows["generated_fixedpoint_corrections_current"] = (
        rows["skip_reconciliation_current"] and rows["skip_reconciliation_logical_problems"] == 0
        and rows["w19_audit_record_current"] and rows["w19_audit_doc_is_rendering"])
    rows["smallest_corrections_implemented"] = (
        rows["generated_fixedpoint_corrections_current"] and rows["wave21_red_pin_present"]
        and rows["wave21_red_evidence_stored"] and rows["d292_names_audited_head_and_red"])
    rows["reading"] = ("Correction means current bytes of the owning generated artifacts and portable "
                       "red evidence; it does not mean the audited head became green")
    return rows


def omission_section(root: Path = ROOT) -> dict:
    green_dir = root / "results/ci/final_head/w21"
    red = load_json(W21_RED, root)
    fe = load_module(root / "results/ci/final_head_evidence.py", "_malha_w21audit_final_head_evidence")
    pin = fe.FINAL_HEADS.get("w21")
    green_exact = bool(pin and pin.get("final_head") == AUDITED_HEAD
                       and fe.is_stored("w21", root / "results/ci"))
    return {
        "green_final_head_evidence_directory_present": green_dir.is_dir(),
        "red_final_head_evidence_present": (root / W21_RED).is_file(),
        "red_failure_is_now_portable_in_repository": red.get("verdict") == "final_head_run_red_stored",
        "exact_audited_head_green_validation_present": green_exact,
        "why_green_validation_is_absent": ("The only listed hosted run of the audited head completed failure; "
                                           "no later local or hosted green run of that exact head is stored"),
        "external_verifier_report_is_not_repository_evidence": True,
        "verifier_boundary": ("The external verifier correctly harvested and interpreted the red run but did not "
                              "write repository evidence; this lane stores the portable bytes and implements the "
                              "smallest generated-artifact corrections"),
        "no_independent_broad_green_receipt_is_claimed": True,
    }


def findings(rec: dict) -> list[dict]:
    fixed = rec["generated_fixedpoint_misses_at_audited_head"]
    corr = rec["corrections_in_this_lane"]
    red = rec["red_and_cancelled_run_accounting"]
    rel = rec["release_open_semantics"]
    lane = rec["lane_acceptance"]
    omit = rec["verifier_omissions_and_correction"]
    return [
        {"id": "generated_fixedpoint_misses_at_exact_head", "severity": "blocking_at_audited_head",
         "state": "reproduced at the audited head and corrected only in this later lane tree",
         "closed_here": fixed["exactly_the_two_verified_families"]
         and corr["generated_fixedpoint_corrections_current"]},
        {"id": "wave21_final_head_validation_absent", "severity": "blocking_validation",
         "state": "the exact head's hosted run is red; no green exact-head validation exists",
         "closed_here": False},
        {"id": "wave21_red_run_not_portable_before_this_lane", "severity": "evidence_continuity",
         "state": "corrected here by byte-stored hosted failure evidence, still red evidence",
         "closed_here": omit["red_failure_is_now_portable_in_repository"]},
        {"id": "release_ordering_ci_layer_open", "severity": "blocking_release_closure",
         "state": "OPEN because the CI layer does not hold; not STALE and not a failed upload",
         "closed_here": not rel["ci_layer_open"]},
        {"id": "red_and_cancelled_attempts_could_be_misread", "severity": "accounting_risk",
         "state": "bounded: cancelled/failed attempts do not count as validation runs",
         "closed_here": red["w13_cancelled_attempt_is_not_counted"]
         and red["red_w17_w18_attempts_are_not_counted"]
         and red["w21_is_completed_failure_not_cancelled"]},
        {"id": "lane_acceptance_is_overlapping_evidence_work", "severity": "scope",
         "state": "nine lane heads are ancestors, but acceptance is not independent scientific measurement",
         "closed_here": lane["merge_lane_order_is_d291_acceptance_order"]
         and lane["every_worker_head_is_ancestor"]
         and lane["d291_says_not_independent_scientific_results"]},
        {"id": "owner_decisions_open", "severity": "owner_decision",
         "state": "owner boundary holds precisely because no decision, attestation, release or upload is present",
         "closed_here": False},
        {"id": "adversarial_w21_audit_missing", "severity": "audit_gap",
         "state": "corrected here as a machine-checked post hoc audit",
         "closed_here": corr["smallest_corrections_implemented"]},
        {"id": "no_independent_broad_green_receipt", "severity": "evidence_gap",
         "state": "still true; the repaired tree owes its own exact-head validation",
         "closed_here": omit["exact_audited_head_green_validation_present"]},
    ]


def build(root: Path = ROOT) -> dict:
    if subprocess.run(["git", "cat-file", "-e", f"{AUDITED_HEAD}^{{commit}}"], cwd=root,
                      capture_output=True, check=False).returncode:
        raise SystemExit(f"w21 audit: {AUDITED_HEAD[:12]} is not in this clone")
    with audited_worktree(root) as wt:
        fixed = fixedpoint_section(wt)
        release = release_section(wt)
    rec = {
        "schema": SCHEMA,
        "decision": DECISION,
        "lane": LANE,
        "status": "post_hoc",
        "depends_on_head": True,
        "audited_scope": scope_section(root),
        "generated_fixedpoint_misses_at_audited_head": fixed,
        "release_open_semantics": release,
        "red_and_cancelled_run_accounting": red_run_section(root),
        "lane_acceptance": lane_section(root),
        "scientific_framing": scientific_section(root),
        "owner_boundaries": owner_section(root),
        "verifier_omissions_and_correction": omission_section(root),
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
    fixed = rec["generated_fixedpoint_misses_at_audited_head"]
    release = rec["release_open_semantics"]
    red = rec["red_and_cancelled_run_accounting"]
    lanes = rec["lane_acceptance"]
    sci = rec["scientific_framing"]
    owner = rec["owner_boundaries"]
    omit = rec["verifier_omissions_and_correction"]
    corr = rec["corrections_in_this_lane"]
    w21 = red["w21_final_run"]
    full = next((t for t in w21["tiers"] if t["tier"] == "full"), {})
    ext = next((t for t in w21["tiers"] if t["tier"] == "extended"), {})
    skip = fixed["skip_reconciliation"]
    w19 = fixed["w19_ready_verifier_audit"]
    lines = [
        f"# Wave-21 integration and verifier: hostile audit ({rec['decision']}, post hoc)", "",
        (f"Generated by `scripts/w21_verifier_integration_audit.py`. Audited head: `{scope['audited_head']}` "
         f"on `{scope['audited_branch']}`. The audit is evidence engineering, not a registered reading, not "
         f"validation of the audited or current head, and not an owner decision."), "",
        "## 1. Scope and lane acceptance", "",
        (f"The merge base with wave 20 is exactly the wave-20 head: {yn(scope['merge_base_is_exactly_wave20_head'])}. "
         f"The range has {scope['range_commits']} commits, {scope['range_merge_commits']} merges, "
         f"{scope['range_files_changed_by_numstat']} files changed, {scope['range_insertions']} insertions and "
         f"{scope['range_deletions']} deletions. The merge lane order matches D291: "
         f"{yn(lanes['merge_lane_order_is_d291_acceptance_order'])}; every worker head is an ancestor: "
         f"{yn(lanes['every_worker_head_is_ancestor'])}. Rejected lane `{lanes['rejected_lane']}` is disclosed "
         f"as having no inspectable checkpoint: {yn(lanes['rejected_lane_disclosed_in_d291'])}. "
         f"{lanes['reading']}"), "",
        "## 2. Generated fixed-point misses, reproduced hostilely", "",
        (f"In a clean worktree of the audited head the skip reconciliation rebuild sees "
         f"{skip['receipt_rows_in_rebuild']} receipt rows in {skip['groups_in_rebuild']} content groups and "
         f"{skip['logical_problems_in_rebuild']} logical problems, yet the committed JSON and Markdown are not "
         f"the rebuilt bytes: " + ", ".join(f"`{r['file']}`={yn(r['committed_is_rebuilt_bytes'])}" for r in skip["rows"])
         + f". The wave-19 audit record is its rebuild: {yn(w19['committed_record_is_rebuild'])}; changed sections: "
         f"{codes(w19['changed_top_level_sections'])}; committed last decision `{w19['last_decision_committed']}` "
         f"versus rebuilt `{w19['last_decision_rebuilt']}`. Stale outputs: "
         f"{codes(fixed['stale_generated_outputs_at_audited_head'])}. {fixed['reading']}"), "",
        "## 3. Corrections implemented in this lane", "",
        (f"Current skip reconciliation is the owning rebuild: {yn(corr['skip_reconciliation_current'])} with "
         f"{corr['skip_reconciliation_logical_problems']} logical problems. The wave-19 audit record is current: "
         f"{yn(corr['w19_audit_record_current'])} and its document is the rendering: {yn(corr['w19_audit_doc_is_rendering'])}. "
         f"The wave-21 red pin is present: {yn(corr['wave21_red_pin_present'])}; byte-stored red evidence is present: "
         f"{yn(corr['wave21_red_evidence_stored'])}. {corr['reading']}"), "",
        "## 4. Red and cancelled run accounting", "",
        (f"Run {w21['run_id']} of the audited head is `{w21['status']}`/`{w21['conclusion']}`, attempt "
         f"{w21['run_attempt']}, with {w21['runs_listed_for_the_commit']} run(s) listed for the commit. Test verdict: "
         f"`{w21['tests_verdict']}`; jobs not succeeded: {codes(w21['jobs_not_succeeded'])}. Full tier: "
         f"{full.get('collected')} collected, {full.get('passed')} passed, {full.get('failed')} failed, "
         f"{full.get('errors')} errors, {full.get('skipped')} skipped. Extended tier: {ext.get('collected')} collected, "
         f"{ext.get('passed')} passed, {ext.get('failed')} failed, {ext.get('skipped')} skipped. "
         f"The four failing tests are exactly the verified generated-artifact gates: "
         f"{yn(red['w21_failing_tests_are_the_verified_four'])}."), "",
        (f"Wave 13's cancelled first attempt is not counted: {yn(red['w13_cancelled_attempt_is_not_counted'])}. "
         f"The red wave-17 and wave-18 attempts are not counted: {yn(red['red_w17_w18_attempts_are_not_counted'])}. "
         f"Cancelled attempts counted as validation anywhere in the archived records: "
         f"{codes(red['cancelled_attempts_counted_as_validation_anywhere'])}. {red['reading']}"), "",
        "## 5. Release-open semantics", "",
        (f"At the audited head the release-ordering verdict is `{release['verdict']}` with first open layer "
         f"`{release['first_open_layer']}` and next step `{release['next_step']}`. Pre-CI layers hold: "
         f"{yn(release['pre_ci_layers_hold'])}; source commit `{release['source_commit']}` is an ancestor of the "
         f"audited head: {yn(release['source_commit_is_ancestor_of_audited_head'])}. OPEN means: "
         f"{release['open_means']}. It does not mean: {release['open_does_not_mean']}. {release['reading']}"), "",
        "## 6. Scientific framing, frozen inputs and owner boundaries", "",
        (f"Frozen or sealed paths changed in the wave-21 range: {codes(sci['frozen_or_sealed_paths_changed_in_wave21_range'])}. "
         f"README changed: {codes(sci['readme_changed_in_wave21_range'])}. The decision log numstat is "
         f"+{sci['decision_log_added_lines_in_range']}/-{sci['decision_log_deleted_lines_in_range']} and append-only: "
         f"{yn(sci['decision_log_append_only_in_range'])}. D291 discloses overlapping evidence/post-hoc work: "
         f"{yn(sci['d291_discloses_evidence_engineering_not_science'])}. The H5 artifact is post hoc: "
         f"{yn(sci['h5_false_positive_artifact_is_post_hoc'])}, has no false-positive verdict: "
         f"{yn(sci['h5_false_positive_artifact_has_no_verdict'])}, and forbids confirmatory interpretation: "
         f"{yn(sci['h5_confirmatory_interpretation_forbidden'])}. {sci['reading']}"), "",
        (f"Owner decision made: {yn(owner['publication_state']['owner_decision_made'])}; upload performed: "
         f"{yn(owner['publication_state']['upload_performed'])}; HF uploaded: {yn(owner['hf_uploaded'])}; GitHub release "
         f"created: {yn(owner['github_release_created'])}. Owner decision files present: "
         f"{codes(owner['owner_decision_files_present'])}; attestation states: {codes(owner['attestation_states'])}. "
         f"Owner boundary holds: {yn(owner['owner_boundary_holds'])}. {owner['reading']}"), "",
        "## 7. Verifier omissions and what this audit does not close", "",
        (f"Portable red failure evidence is now in the repository: {yn(omit['red_failure_is_now_portable_in_repository'])}. "
         f"Green exact-audited-head validation is present: {yn(omit['exact_audited_head_green_validation_present'])}. "
         f"{omit['why_green_validation_is_absent']}. {omit['verifier_boundary']}"), "",
        "## 8. Findings", "",
        "| finding | severity | state | closed here |", "|---|---|---|---|",
    ]
    for x in rec["findings"]:
        lines.append(f"| `{x['id']}` | `{x['severity']}` | {x['state']} | {yn(x['closed_here'])} |")
    lines += ["", "## What this is not", "",
              "- Not a green validation receipt for the audited head or for this lane's later tree.",
              "- Not a close of wave 17, wave 21, release ordering, container reproduction or lane aggregation.",
              "- Not an owner decision, attestation, upload, release, tag, publication, arXiv submission or pull request.",
              "- Not a scientific measurement; it is hostile evidence-system accounting with negative results visible.",
              ""]
    return "\n".join(lines)


def dumps(rec: dict) -> str:
    return json.dumps(rec, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def semantic_problems(rec: dict) -> list[str]:
    bad = []
    fixed = rec["generated_fixedpoint_misses_at_audited_head"]
    if not fixed["exactly_the_two_verified_families"]:
        bad.append("the audited-head fixed-point misses are not exactly the two verified families")
    corr = rec["corrections_in_this_lane"]
    if not corr["smallest_corrections_implemented"]:
        bad.append("the smallest corrections are not all current in this checkout")
    rel = rec["release_open_semantics"]
    if not (rel["verdict_is_open_not_stale"] and rel["ci_layer_open"] and rel["pre_ci_layers_hold"]):
        bad.append("release semantics are not OPEN-on-CI with pre-CI layers holding")
    red = rec["red_and_cancelled_run_accounting"]
    if not (red["w21_is_completed_failure_not_cancelled"] and red["w21_failing_tests_are_the_verified_four"]
            and red["w21_is_not_validation"]):
        bad.append("the wave-21 final run is not completed red failure evidence with the verified four failures")
    if red["cancelled_attempts_counted_as_validation_anywhere"]:
        bad.append("a cancelled attempt is counted as validation")
    lane = rec["lane_acceptance"]
    if not (lane["merge_lane_order_is_d291_acceptance_order"] and lane["every_worker_head_is_ancestor"]
            and lane["rejected_lane_disclosed_in_d291"]):
        bad.append("lane acceptance or the rejected-lane disclosure does not hold")
    sci = rec["scientific_framing"]
    if sci["frozen_or_sealed_paths_changed_in_wave21_range"] or not sci["decision_log_append_only_in_range"]:
        bad.append("the frozen/sealed or append-only scientific boundary does not hold")
    if not rec["owner_boundaries"]["owner_boundary_holds"]:
        bad.append("the owner boundary does not hold")
    omit = rec["verifier_omissions_and_correction"]
    if omit["exact_audited_head_green_validation_present"]:
        bad.append("green exact-head validation is claimed")
    required = {x["id"] for x in rec["findings"]}
    want = {"generated_fixedpoint_misses_at_exact_head", "wave21_final_head_validation_absent",
            "release_ordering_ci_layer_open", "owner_decisions_open",
            "no_independent_broad_green_receipt", "adversarial_w21_audit_missing"}
    if not want <= required:
        bad.append("a required finding is absent")
    state = {x["id"]: x["closed_here"] for x in rec["findings"]}
    for key in ("wave21_final_head_validation_absent", "release_ordering_ci_layer_open",
                "owner_decisions_open", "no_independent_broad_green_receipt"):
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
            print(f"w21 audit: wrote {RECORD} and {DOC}")
        else:
            print(dumps(rec), end="")
        return 0
    bad, _ = check()
    if bad:
        print("\n".join(bad))
        return 1
    print(f"w21 audit: ok ({RECORD} is current; hostile boundaries hold)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
