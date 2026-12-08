"""Machine-visible wave-17 candidate-push blocker and consequence evidence.

    uv run python scripts/w17_candidate_push_endgame.py write
    uv run python scripts/w17_candidate_push_endgame.py check
    uv run python scripts/w17_candidate_push_endgame.py scan

This artifact is post hoc operational evidence. It does not push the wave-17 branch,
resume the fixed point, replace a receipt, validate an exact head, observe hosted CI,
close a wave or perform a rollback. It sharpens the first unheld admission gate into a
machine-readable ref mismatch and prices the consequences of the candidate move and of
hypothetical rollback targets without treating wave-13 or wave-16 archive bytes as
current-byte evidence.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "results" / "closure_posthoc"
JSON_PATH = OUT_DIR / "w17_candidate_push_endgame.json"
MD_PATH = OUT_DIR / "w17_candidate_push_endgame.md"

DECISION = "D334"
SCHEMA = "malha-w17-candidate-push-endgame/4"
WAVE = "w17"
WAVE_BRANCH = "hillclimb/w17-integrated-malha"
WAVE_REF = f"refs/heads/{WAVE_BRANCH}"
CANDIDATE = "5afbd59db9a6447e36a65735417397c73a844b92"
RED_OPEN_HEAD = "f1caac4fde598019c4f8f1ccfe5b17b289c3f495"
BASE = "12434422b230c4c2fd244ee0775c91ddc9e9e42e"
W21_INTEGRATED_HEAD = "16671503b1ac61336ab27584fafa1973010d8dcc"
W22_INTEGRATED_HEAD = "76a3876505b24e3b76c41c9696735d62ab21eb9f"
W23_INTEGRATED_HEAD = "811a912bd6594648034bf5be738e4c2973ff6bb4"
W24_INTEGRATED_HEAD = "b19087098e62f84b787a640edf77c242f09b812b"
CONTROL_SURFACE_EXACT = ("Makefile", "docs/DECISIONS.md", "pyproject.toml", "uv.lock")
CONTROL_SURFACE_PREFIXES = (".github/", "scripts/", "tests/")
BLOCKING_PUSH_COMMAND = "git push origin HEAD:refs/heads/hillclimb/w17-integrated-malha"

def _load_script(module_name: str, relpath: str):
    spec = importlib.util.spec_from_file_location(module_name, ROOT / relpath)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


adm = _load_script("_w17_candidate_push_endgame_admission", "scripts/w17_closure_resume_admission.py")
release_gate = _load_script("_w17_candidate_push_endgame_release_gate", "scripts/release_gate.py")
FROZEN_PATHS = tuple(release_gate.FROZEN_PATHS)
SEALED_PATHS = tuple(release_gate.SEALED_PATHS)
FROZEN_OR_SEALED = FROZEN_PATHS + SEALED_PATHS


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def dumps(obj) -> str:
    return json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def git(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    p = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, check=False)
    if check and p.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} exited {p.returncode}: {p.stderr.decode()}")
    return p


def git_text(*args: str) -> str:
    return git(*args).stdout.decode("utf-8", "replace")


def blob(rev: str, path: str) -> bytes | None:
    p = git("show", f"{rev}:{path}", check=False)
    return p.stdout if p.returncode == 0 else None


def is_ancestor(old: str, new: str) -> bool:
    return git("merge-base", "--is-ancestor", old, new, check=False).returncode == 0


def rev_count(old: str, new: str, merges: bool = False) -> int:
    args = ["rev-list", "--count"]
    if merges:
        args.append("--merges")
    args.append(f"{old}..{new}")
    return int(git_text(*args).strip())


def name_status(old: str, new: str) -> list[dict]:
    rows = []
    for line in git_text("diff", "--name-status", old, new).splitlines():
        if not line:
            continue
        status, *paths = line.split("\t")
        path = paths[-1] if paths else ""
        rows.append({"status": status, "path": path})
    return rows


def frozen_path(path: str) -> bool:
    for item in FROZEN_OR_SEALED:
        item = item.rstrip("/")
        if path == item or path.startswith(item + "/"):
            return True
    return False


def diff_summary(old: str, new: str) -> dict:
    rows = name_status(old, new)
    top = Counter(x["path"].split("/", 1)[0] for x in rows)
    frozen = sorted(x["path"] for x in rows if frozen_path(x["path"]))
    return {
        "old": old,
        "new": new,
        "commits": rev_count(old, new),
        "merge_commits": rev_count(old, new, merges=True),
        "files": rows,
        "file_count": len(rows),
        "top_level_file_counts": dict(sorted(top.items())),
        "frozen_or_sealed_paths": frozen,
        "frozen_or_sealed_path_count": len(frozen),
        "name_status_sha256": sha256(canonical(rows).encode()),
    }


def ledger_summary(rev: str) -> dict:
    raw = blob(rev, adm.LEDGER)
    rows, problems = adm.parse_ledger(raw)
    return {
        "path": adm.LEDGER,
        "present": raw is not None,
        "sha256": sha256(raw) if raw is not None else None,
        "rows": len(rows),
        "chain_problems": problems,
        "step_failed_rows": sum(1 for r in rows if r.get("event") == "step_failed"),
        "interrupted_rows": sum(
            1 for r in rows if r.get("event") == "call_stopped" and r.get("kind") == "interrupted"
        ),
        "refused_rows": sum(
            1 for r in rows if r.get("event") == "call_stopped" and r.get("kind") == "refused"
        ),
        "receipts_closed_rows": sum(1 for r in rows if r.get("event") == "receipts_closed"),
        "terminal_event": rows[-1].get("event") if rows else None,
        "terminal_step": rows[-1].get("step") if rows else None,
    }


def compact_diff(summary: dict) -> dict:
    return {
        "commits": summary["commits"],
        "merge_commits": summary["merge_commits"],
        "file_count": summary["file_count"],
        "top_level_file_counts": summary["top_level_file_counts"],
        "frozen_or_sealed_paths": summary["frozen_or_sealed_paths"],
        "frozen_or_sealed_path_count": summary["frozen_or_sealed_path_count"],
        "name_status_sha256": summary["name_status_sha256"],
    }


def slot_archive_facts() -> list[dict]:
    rows = []
    for name in adm.SLOT_FILES:
        rel = f"results/ci/{name}"
        w16_rel = f"results/ci/w16/{name}"
        w13_rel = f"results/ci/w13/{name}"
        current = blob(CANDIDATE, rel)
        w16 = blob(CANDIDATE, w16_rel)
        w13 = blob(CANDIDATE, w13_rel)
        rows.append({
            "path": rel,
            "w16_archive_path": w16_rel,
            "w13_archive_path": w13_rel,
            "candidate_sha256": sha256(current) if current is not None else None,
            "bytes_are_wave16_archive_copy": current == w16 and current is not None,
            "bytes_are_wave13_archive_copy": current == w13 and current is not None,
            "may_be_used_as_wave17_current_byte_evidence": False,
            "reason_code": "archive_bytes_are_historical_not_wave17_tail_output",
        })
    return rows


def load_json(path: Path) -> tuple[dict | None, str | None]:
    try:
        raw = path.read_bytes()
    except OSError:
        return None, None
    try:
        return json.loads(raw), sha256(raw)
    except ValueError:
        return None, sha256(raw)


def admission_currency() -> tuple[bool, list[str]]:
    try:
        data, problems = adm.collect()
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        return False, [f"admission inputs could not be recomputed: {exc}"]
    try:
        actual = adm.JSON_PATH.read_text()
    except OSError:
        actual = None
    current = actual == adm.dumps(data)
    return current, list(problems)


def rollback_consequence(target: str, label: str, candidate_ledger: dict) -> dict:
    diff = diff_summary(target, CANDIDATE)
    ledger = ledger_summary(target)
    strict = target != CANDIDATE and is_ancestor(target, CANDIDATE)
    return {
        "label": label,
        "target": target,
        "target_is_strict_ancestor_of_candidate": strict,
        "hypothetical_reset_consequence": {
            "commits_no_longer_at_branch_tip": diff["commits"],
            "merge_commits_no_longer_at_branch_tip": diff["merge_commits"],
            "files_whose_tip_bytes_would_move_back": diff["file_count"],
            "frozen_or_sealed_paths_that_would_move": diff["frozen_or_sealed_paths"],
            "ledger_rows_at_target": ledger["rows"],
            "ledger_rows_removed_from_tip_view": candidate_ledger["rows"] - ledger["rows"],
            "step_failed_rows_removed_from_tip_view": (
                candidate_ledger["step_failed_rows"] - ledger["step_failed_rows"]
            ),
            "interrupted_rows_removed_from_tip_view": (
                candidate_ledger["interrupted_rows"] - ledger["interrupted_rows"]
            ),
            "refused_rows_removed_from_tip_view": (
                candidate_ledger["refused_rows"] - ledger["refused_rows"]
            ),
            "receipts_closed_rows_at_target": ledger["receipts_closed_rows"],
        },
        "diff": compact_diff(diff),
        "ledger_at_target": ledger,
        "worker_may_perform": False,
        "purpose": "consequence evidence only; not a rollback recommendation or instruction",
    }


def control_surface(path: str) -> bool:
    return (
        path in CONTROL_SURFACE_EXACT
        or any(path.startswith(prefix) for prefix in CONTROL_SURFACE_PREFIXES)
        or (path.startswith("results/ci/") and path.endswith(".py"))
    )


def certification_input_candidates() -> list[str]:
    """Tracked filenames that should make a human re-read this non-certification record.

    The filename scan is a conservative tripwire, not a positive certification rule:
    no file matching it is proof that certification cannot exist elsewhere, but a hit
    means this artifact must not silently keep saying no certification input is visible.
    """
    return sorted(
        path
        for path in git_text("ls-files").splitlines()
        if "w17" in path.lower() and "cert" in path.lower()
    )


def collect() -> tuple[dict, list[str]]:
    problems: list[str] = []
    observation, observation_problems = adm.load_observation()
    problems.extend(f"admission remote observation: {p}" for p in observation_problems)
    refs = (observation or {}).get("refs", {})
    observed_wave = (refs.get(WAVE_REF) or {}).get("sha")

    admission_doc, admission_sha = load_json(adm.JSON_PATH)
    handoff_path = ROOT / "results" / "closure_posthoc" / "w17_execution_prefix_handoff.json"
    handoff_doc, handoff_sha = load_json(handoff_path)
    admission_current, admission_problems = admission_currency()
    problems.extend(f"admission artifact: {p}" for p in admission_problems)
    if not admission_current:
        problems.append("the committed D285 admission JSON is not what its script builds now")
    if not isinstance(admission_doc, dict) or admission_doc.get("decision") != "D285":
        problems.append("the committed admission artifact is absent or is not D285")
    if not isinstance(handoff_doc, dict) or handoff_doc.get("decision") != "D270":
        problems.append("the committed execution-prefix handoff is absent or is not D270")

    object_facts = {
        "candidate_present": adm.has_commit(CANDIDATE),
        "red_open_head_present": adm.has_commit(RED_OPEN_HEAD),
        "base_present": adm.has_commit(BASE),
        "wave21_integrated_head_present": adm.has_commit(W21_INTEGRATED_HEAD),
        "wave22_integrated_head_present": adm.has_commit(W22_INTEGRATED_HEAD),
        "red_open_head_is_ancestor_of_base": is_ancestor(RED_OPEN_HEAD, BASE),
        "red_open_head_is_ancestor_of_candidate": is_ancestor(RED_OPEN_HEAD, CANDIDATE),
        "base_is_ancestor_of_candidate": is_ancestor(BASE, CANDIDATE),
        "candidate_is_fast_forward_from_red_open_head": is_ancestor(RED_OPEN_HEAD, CANDIDATE),
        "wave21_integrated_head_is_ancestor_of_this_worktree": is_ancestor(
            W21_INTEGRATED_HEAD, git_text("rev-parse", "HEAD").strip()
        ),
        "wave22_integrated_head_is_ancestor_of_this_worktree": is_ancestor(
            W22_INTEGRATED_HEAD, git_text("rev-parse", "HEAD").strip()
        ),
        "wave22_integrated_head_is_descendant_of_candidate": is_ancestor(
            CANDIDATE, W22_INTEGRATED_HEAD
        ),
        "wave23_integrated_head_present": adm.has_commit(W23_INTEGRATED_HEAD),
        "wave23_integrated_head_is_ancestor_of_this_worktree": is_ancestor(
            W23_INTEGRATED_HEAD, git_text("rev-parse", "HEAD").strip()
        ),
        "wave23_integrated_head_is_descendant_of_candidate": is_ancestor(
            CANDIDATE, W23_INTEGRATED_HEAD
        ),
        "wave24_integrated_head_present": adm.has_commit(W24_INTEGRATED_HEAD),
        "wave24_integrated_head_is_ancestor_of_this_worktree": is_ancestor(
            W24_INTEGRATED_HEAD, git_text("rev-parse", "HEAD").strip()
        ),
        "wave24_integrated_head_is_descendant_of_candidate": is_ancestor(
            CANDIDATE, W24_INTEGRATED_HEAD
        ),
    }
    for key in (
        "candidate_present",
        "red_open_head_present",
        "base_present",
        "wave21_integrated_head_present",
        "red_open_head_is_ancestor_of_base",
        "red_open_head_is_ancestor_of_candidate",
        "base_is_ancestor_of_candidate",
        "candidate_is_fast_forward_from_red_open_head",
        "wave21_integrated_head_is_ancestor_of_this_worktree",
        "wave22_integrated_head_present",
        "wave22_integrated_head_is_ancestor_of_this_worktree",
        "wave22_integrated_head_is_descendant_of_candidate",
        "wave23_integrated_head_present",
        "wave23_integrated_head_is_ancestor_of_this_worktree",
        "wave23_integrated_head_is_descendant_of_candidate",
        "wave24_integrated_head_present",
        "wave24_integrated_head_is_ancestor_of_this_worktree",
        "wave24_integrated_head_is_descendant_of_candidate",
    ):
        if not object_facts[key]:
            problems.append(f"{key} is false")

    full_move = diff_summary(RED_OPEN_HEAD, CANDIDATE)
    inherited_segment = diff_summary(RED_OPEN_HEAD, BASE)
    candidate_tail = diff_summary(BASE, CANDIDATE)
    candidate_ledger = ledger_summary(CANDIDATE)
    red_ledger = ledger_summary(RED_OPEN_HEAD)
    wave22_ledger = ledger_summary(W22_INTEGRATED_HEAD)
    wave22_move = diff_summary(CANDIDATE, W22_INTEGRATED_HEAD)
    control_surface_paths = sorted(
        x["path"] for x in wave22_move["files"] if control_surface(x["path"])
    )
    wave23_ledger = ledger_summary(W23_INTEGRATED_HEAD)
    wave23_move = diff_summary(CANDIDATE, W23_INTEGRATED_HEAD)
    wave23_control_surface_paths = sorted(
        x["path"] for x in wave23_move["files"] if control_surface(x["path"])
    )
    wave24_ledger = ledger_summary(W24_INTEGRATED_HEAD)
    wave24_move = diff_summary(CANDIDATE, W24_INTEGRATED_HEAD)
    wave24_control_surface_paths = sorted(
        x["path"] for x in wave24_move["files"] if control_surface(x["path"])
    )
    head = git_text("rev-parse", "HEAD").strip()
    head_is_candidate = head == CANDIDATE
    head_descends_from_candidate = is_ancestor(CANDIDATE, head)
    certification_candidates = certification_input_candidates()
    if certification_candidates:
        problems.append(
            "a tracked filename may be wave-17 descendant certification input: "
            + ", ".join(certification_candidates)
        )
    slots = slot_archive_facts()

    if full_move["frozen_or_sealed_paths"]:
        problems.append("the red-head-to-candidate move touches frozen or sealed paths")
    if candidate_tail["frozen_or_sealed_paths"]:
        problems.append("the candidate closure tail touches frozen or sealed paths")
    if candidate_ledger["chain_problems"] or red_ledger["chain_problems"]:
        problems.append("a ledger input does not parse as a chain")
    if candidate_ledger["receipts_closed_rows"]:
        problems.append("the candidate already contains receipts_closed")
    if any(not x["bytes_are_wave16_archive_copy"] for x in slots):
        problems.append("a slot file at the candidate is not the wave-16 archive copy")

    if observed_wave == RED_OPEN_HEAD:
        blocker_code = "wave17_branch_not_at_fixedpoint_candidate"
        branch_state = "red_open_head_still_advertised"
    elif observed_wave == CANDIDATE:
        blocker_code = "none_first_candidate_push_already_visible_in_pinned_observation"
        branch_state = "fixedpoint_candidate_advertised"
    elif observed_wave:
        blocker_code = "wave17_branch_advertises_unexpected_sha"
        branch_state = "unexpected_or_descendant_head_advertised"
    else:
        blocker_code = "wave17_branch_observation_missing"
        branch_state = "observation_missing"

    worker_next = "none_evidence_only"
    integration_next = "manual_review_then_merge_ff_only_inspect_plan_and_push_candidate_once"
    if blocker_code != "wave17_branch_not_at_fixedpoint_candidate":
        problems.append("this artifact is not a current blocked-before-first-push endgame record")
        worker_next = "none_until_regenerated_from_a_new_pinned_observation"
        integration_next = "re_evaluate_before_any_action"

    inherited_paths = {x["path"] for x in inherited_segment["files"]}
    tail_paths = {x["path"] for x in candidate_tail["files"]}
    overlap_paths = sorted(inherited_paths & tail_paths)
    full_paths = {x["path"] for x in full_move["files"]}
    union_paths = inherited_paths | tail_paths

    data = {
        "schema": SCHEMA,
        "decision": DECISION,
        "wave": WAVE,
        "wave_branch": WAVE_BRANCH,
        "boundary": {
            "post_hoc_operational_evidence": True,
            "pushes_wave17_branch": False,
            "resumes_fixedpoint": False,
            "replaces_a_receipt": False,
            "runs_exact_head_validation": False,
            "observes_hosted_ci_after_a_tail_push": False,
            "runs_closure_verify": False,
            "closes_wave17": False,
            "performs_or_recommends_rollback": False,
            "uses_wave13_or_wave16_archive_bytes_as_current_byte_evidence": False,
        },
        "inputs": {
            "remote_observation": {
                "path": str(adm.OBS_PATH.relative_to(ROOT)),
                "sha256": sha256(adm.OBS_PATH.read_bytes()) if adm.OBS_PATH.exists() else None,
                "observed_at_utc": (observation or {}).get("observed_at_utc"),
            },
            "d285_admission": {
                "path": str(adm.JSON_PATH.relative_to(ROOT)),
                "sha256": admission_sha,
                "current_by_owning_script": admission_current,
            },
            "d270_execution_prefix_handoff": {
                "path": str(handoff_path.relative_to(ROOT)),
                "sha256": handoff_sha,
                "authoritative_operator_commands": (handoff_doc or {}).get(
                    "authoritative_operator_commands"
                ),
            },
        },
        "wave21_reevaluation": {
            "wave21_integrated_head": W21_INTEGRATED_HEAD,
            "wave21_integrated_head_is_ancestor_of_this_worktree": object_facts[
                "wave21_integrated_head_is_ancestor_of_this_worktree"
            ],
            "wave21_verifier_finding_used_as_machine_input": False,
            "closure_gate_changed_by_wave21_evidence": False,
            "reason_code": "wave17_admission_depends_on_wave17_ref_and_fixedpoint_objects",
        },

        "wave22_reevaluation": {
            "wave22_integrated_head": W22_INTEGRATED_HEAD,
            "wave22_integrated_head_is_ancestor_of_this_worktree": object_facts[
                "wave22_integrated_head_is_ancestor_of_this_worktree"
            ],
            "wave22_integrated_head_is_descendant_of_candidate": object_facts[
                "wave22_integrated_head_is_descendant_of_candidate"
            ],
            "wave17_ledger_bytes_equal_candidate_at_wave22": (
                wave22_ledger["sha256"] == candidate_ledger["sha256"]
            ),
            "candidate_to_wave22_diff": compact_diff(wave22_move),
            "fixedpoint_control_surface_changes": {
                "exact_paths": list(CONTROL_SURFACE_EXACT),
                "prefixes": list(CONTROL_SURFACE_PREFIXES),
                "results_ci_python_files": True,
                "changed_count": len(control_surface_paths),
                "changed_paths": control_surface_paths,
            },
            "certified_descendant_input_filename_candidates": certification_candidates,
            "accepted_as_certified_fixedpoint_descendant_by_this_gate": False,
            "substitutes_for_exact_candidate_push": False,
            "exact_head_green_evidence_transfers_to_wave17_closure": False,
            "reason_code": (
                "candidate_descendant_changes_fixedpoint_control_surfaces_"
                "and_no_certification_input_exists"
            ),
        },
        "wave23_reevaluation": {
            "wave23_integrated_head": W23_INTEGRATED_HEAD,
            "wave23_integrated_head_is_ancestor_of_this_worktree": object_facts[
                "wave23_integrated_head_is_ancestor_of_this_worktree"
            ],
            "wave23_integrated_head_is_descendant_of_candidate": object_facts[
                "wave23_integrated_head_is_descendant_of_candidate"
            ],
            "wave17_ledger_bytes_equal_candidate_at_wave23": (
                wave23_ledger["sha256"] == candidate_ledger["sha256"]
            ),
            "candidate_to_wave23_diff": compact_diff(wave23_move),
            "fixedpoint_control_surface_changes": {
                "exact_paths": list(CONTROL_SURFACE_EXACT),
                "prefixes": list(CONTROL_SURFACE_PREFIXES),
                "results_ci_python_files": True,
                "changed_count": len(wave23_control_surface_paths),
                "changed_paths": wave23_control_surface_paths,
            },
            "certified_descendant_input_filename_candidates": certification_candidates,
            "accepted_as_certified_fixedpoint_descendant_by_this_gate": False,
            "substitutes_for_exact_candidate_push": False,
            "exact_head_green_evidence_transfers_to_wave17_closure": False,
            "reason_code": (
                "candidate_descendant_changes_fixedpoint_control_surfaces_"
                "and_no_certification_input_exists"
            ),
        },
        "wave24_reevaluation": {
            "wave24_integrated_head": W24_INTEGRATED_HEAD,
            "wave24_integrated_head_is_ancestor_of_this_worktree": object_facts[
                "wave24_integrated_head_is_ancestor_of_this_worktree"
            ],
            "wave24_integrated_head_is_descendant_of_candidate": object_facts[
                "wave24_integrated_head_is_descendant_of_candidate"
            ],
            "wave17_ledger_bytes_equal_candidate_at_wave24": (
                wave24_ledger["sha256"] == candidate_ledger["sha256"]
            ),
            "candidate_to_wave24_diff": compact_diff(wave24_move),
            "fixedpoint_control_surface_changes": {
                "exact_paths": list(CONTROL_SURFACE_EXACT),
                "prefixes": list(CONTROL_SURFACE_PREFIXES),
                "results_ci_python_files": True,
                "changed_count": len(wave24_control_surface_paths),
                "changed_paths": wave24_control_surface_paths,
            },
            "certified_descendant_input_filename_candidates": certification_candidates,
            "accepted_as_certified_fixedpoint_descendant_by_this_gate": False,
            "substitutes_for_exact_candidate_push": False,
            "exact_head_green_evidence_transfers_to_wave17_closure": False,
            "reason_code": (
                "candidate_descendant_changes_fixedpoint_control_surfaces_"
                "and_no_certification_input_exists"
            ),
        },
        "lawful_action_lattice": {
            "reobserve_remote_refs_and_regenerate_posthoc_evidence": {
                "worker_lawful": True,
                "performed_in_this_update": True,
                "closes_wave17": False,
            },
            "push_fixedpoint_candidate_once_after_manual_integration_review": {
                "worker_lawful": False,
                "integration_lawful_only_after_manual_review": True,
                "required_source_commit": CANDIDATE,
                "required_checkout_head_exactly_source_commit": True,
            },
            "push_this_worker_head_to_wave17": {
                "lawful": False,
                "reason_code": "worker_head_is_not_the_exact_fixedpoint_candidate",
            },
            "resume_fixedpoint": {
                "lawful_now": False,
                "requires_wave17_ref": CANDIDATE,
                "observed_wave17_ref": observed_wave,
            },
            "replace_receipts_or_use_archive_bytes": {
                "lawful": False,
                "reason_code": "historical_archive_bytes_are_not_wave17_tail_output",
            },
        },
        "facts": {
            "frozen_or_sealed_path_basis": {
                "source": "scripts/release_gate.py FROZEN_PATHS and SEALED_PATHS",
                "frozen_paths": list(FROZEN_PATHS),
                "sealed_paths": list(SEALED_PATHS),
            },
            "objects": object_facts,
            "remote_refs": {
                "wave_branch_ref": WAVE_REF,
                "wave_branch_sha": observed_wave,
                "wave_branch_state": branch_state,
            },
            "candidate_push_if_performed": {
                "fast_forward_from_red_open_head": object_facts[
                    "candidate_is_fast_forward_from_red_open_head"
                ],
                "moves_ref_from": RED_OPEN_HEAD,
                "moves_ref_to": CANDIDATE,
                "commits_added_to_tip_view": full_move["commits"],
                "merge_commits_added_to_tip_view": full_move["merge_commits"],
                "files_whose_tip_bytes_change": full_move["file_count"],
                "frozen_or_sealed_paths_in_full_move": full_move["frozen_or_sealed_paths"],
                "ledger_rows_at_red_open_head": red_ledger["rows"],
                "ledger_rows_at_candidate": candidate_ledger["rows"],
                "receipts_closed_rows_at_candidate": candidate_ledger["receipts_closed_rows"],
                "full_move_diff": compact_diff(full_move),
                "inherited_wave18_wave19_integration_segment": compact_diff(inherited_segment),
                "candidate_closure_tail_segment": compact_diff(candidate_tail),
                "segment_file_path_overlap": {
                    "paths": overlap_paths,
                    "count": len(overlap_paths),
                    "union_equals_full_move": union_paths == full_paths,
                    "file_counts_are_not_additive": True,
                },
            },
            "candidate_closure_tail_files": candidate_tail["files"],
            "candidate_ledger": candidate_ledger,
            "red_open_head_ledger": red_ledger,
            "slot_archive_bytes_at_candidate": slots,
        },
        "exact_machine_visible_blocker": {
            "code": blocker_code,
            "ref": WAVE_REF,
            "observed_sha": observed_wave,
            "required_sha_for_fixedpoint_resume": CANDIDATE,
            "sha_match": observed_wave == CANDIDATE,
            "admission_first_unheld_precondition": "wave17_branch_at_fixedpoint_candidate",
            "blocking_command_not_run": BLOCKING_PUSH_COMMAND,
            "worker_executable_next_step": worker_next,
            "integration_executable_next_step": integration_next,
            "worker_reason_code": "worker_branch_push_only_and_no_manual_integration_review",
            "literal_head_push_source_exactness": {
                "this_checkout_head_is_candidate": head_is_candidate,
                "this_checkout_head_descends_from_candidate": head_descends_from_candidate,
                "head_command_valid_only_when_reviewed_checkout_head_equals_candidate": True,
                "worker_checkout_head_command_lawful": False,
                "reason_code": (
                    "worker_head_is_not_candidate_and_worker_lacks_manual_integration_review"
                ),
            },
            "certified_descendant_input_present": bool(certification_candidates),
            "certified_descendant_input_filename_candidates": certification_candidates,
        },
        "hypothetical_rollback_consequences": [
            rollback_consequence(RED_OPEN_HEAD, "pre_candidate_red_open_head", candidate_ledger),
            rollback_consequence(BASE, "repaired_wave19_base_before_closure_tail", candidate_ledger),
        ],
        "non_claims": [
            "the pinned remote observation is a starting-state observation, not a live monitor",
            "the diff and rollback arithmetic is consequence evidence, not permission to move a ref",
            "wave-16 archive copies in the receipt slot are preserved stale bytes, not wave-17 validation",
            "wave-13 archive files remain historical evidence and are not current-byte evidence",
            "red, interrupted and refused ledger rows are preservation evidence, not validation",
            "the wave-21 verifier report is context for this reevaluation, not a machine input",
            "the wave-24 descendant analysis is non-substitution evidence, not a judgment that wave 24 is valid or green",
        ],
    }
    return data, problems


def render_md(data: dict, problems: list[str]) -> str:
    blocker = data["exact_machine_visible_blocker"]
    push = data["facts"]["candidate_push_if_performed"]
    inherited = push["inherited_wave18_wave19_integration_segment"]
    tail = push["candidate_closure_tail_segment"]
    obs = data["inputs"]["remote_observation"]
    slots = "\n".join(
        f"| `{x['path']}` | {x['bytes_are_wave16_archive_copy']} | "
        f"{x['bytes_are_wave13_archive_copy']} | "
        f"{x['may_be_used_as_wave17_current_byte_evidence']} |"
        for x in data["facts"]["slot_archive_bytes_at_candidate"]
    )
    wave22 = data["wave22_reevaluation"]
    wave24 = data["wave24_reevaluation"]
    lattice = data["lawful_action_lattice"]
    exactness = blocker["literal_head_push_source_exactness"]
    rollback_rows = "\n".join(
        f"| `{x['label']}` | `{x['target']}` | "
        f"{x['hypothetical_reset_consequence']['commits_no_longer_at_branch_tip']} | "
        f"{x['hypothetical_reset_consequence']['files_whose_tip_bytes_would_move_back']} | "
        f"{x['hypothetical_reset_consequence']['ledger_rows_removed_from_tip_view']} | "
        f"{x['hypothetical_reset_consequence']['step_failed_rows_removed_from_tip_view']} | "
        f"{x['hypothetical_reset_consequence']['interrupted_rows_removed_from_tip_view']} | "
        f"{x['hypothetical_reset_consequence']['refused_rows_removed_from_tip_view']} |"
        for x in data["hypothetical_rollback_consequences"]
    )
    tail_files = "\n".join(
        f"| `{x['path']}` | {x['status']} |" for x in data["facts"]["candidate_closure_tail_files"]
    )
    nonclaims = "\n".join(f"- {x}." for x in data["non_claims"])
    problem_text = "none" if not problems else "; ".join(problems)
    return f"""# Wave-17 candidate-push endgame admission evidence ({DECISION})

Generated by `scripts/w17_candidate_push_endgame.py`. This is post hoc operational
evidence, not a close, not validation, not a push, not a rollback and not permission
for this worker to move the wave branch.

## Exact machine-visible blocker

- blocker code: **`{blocker['code']}`**
- ref: `{blocker['ref']}`
- observed SHA: `{blocker['observed_sha']}`
- SHA required for fixed-point resume: `{blocker['required_sha_for_fixedpoint_resume']}`
- SHA match: **{blocker['sha_match']}**
- admission precondition still unheld: `{blocker['admission_first_unheld_precondition']}`
- pinned remote observation: `{data['inputs']['remote_observation']['path']}`, observed at `{obs['observed_at_utc']}`
- worker-executable next step: **`{blocker['worker_executable_next_step']}`**
- integration-executable next step: `{blocker['integration_executable_next_step']}`

The blocking push command is recorded but was not run:

```sh
{blocker['blocking_command_not_run']}
```

That literal `HEAD` command is valid only inside the manually reviewed integration
checkout whose head is exactly the candidate. In this worker checkout, `HEAD` exactly
equals the candidate: **{exactness['this_checkout_head_is_candidate']}**; `HEAD`
descends from the candidate: **{exactness['this_checkout_head_descends_from_candidate']}**.
The worker form of the push is therefore not lawful here, even before the separate
worker-branch permission boundary.

## Why the wave-22 descendant does not substitute

The wave-22 integrated head this lane descends from is a descendant of the fixed-point
candidate: **{wave22['wave22_integrated_head_is_descendant_of_candidate']}**. The
wave-17 ledger bytes there still equal the candidate ledger:
**{wave22['wave17_ledger_bytes_equal_candidate_at_wave22']}**. Neither fact certifies
it as a fixed-point descendant. The candidate-to-wave-22 move changes
**{wave22['fixedpoint_control_surface_changes']['changed_count']}** fixed-point control
or validation surfaces under the artifact's conservative `.github/`, `scripts/`,
`tests/`, `results/ci/*.py`, `Makefile`, `pyproject.toml`, `uv.lock` and
decision-file rule, and the certification-input filename tripwire finds
**{len(wave22['certified_descendant_input_filename_candidates'])}** candidates. Exact-head
green evidence for a later integration does not transfer into wave-17 closure:
**{wave22['exact_head_green_evidence_transfers_to_wave17_closure']}**.

## Why the wave-23 descendant does not substitute either

The wave-23 integrated head this lane descends from is also a descendant of the
fixed-point candidate: **{data['wave23_reevaluation']['wave23_integrated_head_is_descendant_of_candidate']}**.
The wave-17 ledger bytes there still equal the candidate ledger:
**{data['wave23_reevaluation']['wave17_ledger_bytes_equal_candidate_at_wave23']}**.
Those facts again are lineage and preservation facts, not certification. The
candidate-to-wave-23 move changes
**{data['wave23_reevaluation']['fixedpoint_control_surface_changes']['changed_count']}**
fixed-point control or validation surfaces under the same conservative rule, and
the certification-input filename tripwire finds
**{len(data['wave23_reevaluation']['certified_descendant_input_filename_candidates'])}**
candidates. The wave-23 descendant is not a substitute for the exact candidate
push: **{data['wave23_reevaluation']['substitutes_for_exact_candidate_push']}**.

## Why the wave-24 descendant does not substitute either

The wave-24 integrated head this lane descends from is also a descendant of the
fixed-point candidate: **{wave24['wave24_integrated_head_is_descendant_of_candidate']}**.
The wave-17 ledger bytes there still equal the candidate ledger:
**{wave24['wave17_ledger_bytes_equal_candidate_at_wave24']}**.
Those facts again are lineage and preservation facts, not certification. The
candidate-to-wave-24 move changes
**{wave24['fixedpoint_control_surface_changes']['changed_count']}**
fixed-point control or validation surfaces under the same conservative rule, and
the certification-input filename tripwire finds
**{len(wave24['certified_descendant_input_filename_candidates'])}**
candidates. The wave-24 descendant is not a substitute for the exact candidate
push: **{wave24['substitutes_for_exact_candidate_push']}**, and later exact-head
green evidence would not transfer into wave-17 closure:
**{wave24['exact_head_green_evidence_transfers_to_wave17_closure']}**.

## Lawful action lattice

- reobserve remote refs and regenerate this post hoc evidence: worker lawful **{lattice['reobserve_remote_refs_and_regenerate_posthoc_evidence']['worker_lawful']}**; closes wave 17 **{lattice['reobserve_remote_refs_and_regenerate_posthoc_evidence']['closes_wave17']}**
- push the candidate once after manual integration review: worker lawful **{lattice['push_fixedpoint_candidate_once_after_manual_integration_review']['worker_lawful']}**; required source `{lattice['push_fixedpoint_candidate_once_after_manual_integration_review']['required_source_commit']}`
- push this worker head to wave 17: lawful **{lattice['push_this_worker_head_to_wave17']['lawful']}**
- resume the fixed point now: lawful **{lattice['resume_fixedpoint']['lawful_now']}**
- replace receipts or use archive bytes: lawful **{lattice['replace_receipts_or_use_archive_bytes']['lawful']}**

## Consequence of the candidate move, if integration later performs it

The move from the red open head to the fixed-point candidate is a fast-forward:
**{push['fast_forward_from_red_open_head']}**. It would put
**{push['commits_added_to_tip_view']}** commits at the branch tip, including
**{push['merge_commits_added_to_tip_view']}** merge commits, and move the tip bytes of
**{push['files_whose_tip_bytes_change']}** files. Frozen or sealed paths in that full
move: **{len(push['frozen_or_sealed_paths_in_full_move'])}**.

| segment | commits | merge commits | files | frozen/sealed |
|---|---:|---:|---:|---:|
| inherited wave-18/wave-19 integration segment | {inherited['commits']} | {inherited['merge_commits']} | {inherited['file_count']} | {inherited['frozen_or_sealed_path_count']} |
| candidate closure-tail segment | {tail['commits']} | {tail['merge_commits']} | {tail['file_count']} | {tail['frozen_or_sealed_path_count']} |

The two segments overlap in **{push['segment_file_path_overlap']['count']}** file paths, so
their file counts are not additive; their union is exactly the full move:
**{push['segment_file_path_overlap']['union_equals_full_move']}**. The commit segments are
partitioned by the repaired wave-19 base and do not overlap.

The ledger visible at the tip moves from **{push['ledger_rows_at_red_open_head']}** rows
at the red open head to **{push['ledger_rows_at_candidate']}** rows at the candidate;
`receipts_closed` rows at the candidate remain **{push['receipts_closed_rows_at_candidate']}**.
Thus the push would admit the fixed point to continue, but would not itself close wave 17.

Candidate closure-tail files:

| path | status |
|---|---:|
{tail_files}

## Hypothetical rollback consequences, without recommending rollback

| target | commit | commits no longer at tip | files moved back | ledger rows removed from tip view | step-failed rows removed | interrupted rows removed | refused rows removed |
|---|---|---:|---:|---:|---:|---:|---:|
{rollback_rows}

These rows price what a backward ref move would hide from the branch-tip view. They are
not instructions, and this worker performs neither rollback nor forward ref movement.

## Historical archive-byte boundary

| slot file at candidate | equals wave-16 archive bytes | equals wave-13 archive bytes | may be wave-17 current-byte evidence |
|---|---:|---:|---:|
{slots}

Artifact consistency problems at generation: **{problem_text}**.

## Non-claims

{nonclaims}
"""


def write() -> int:
    data, problems = collect()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    JSON_PATH.write_text(dumps(data))
    MD_PATH.write_text(render_md(data, problems))
    if problems:
        print("w17 candidate-push endgame: inconsistent\n  - " + "\n  - ".join(problems))
        return 2
    print(f"w17 candidate-push endgame: wrote {JSON_PATH.relative_to(ROOT)} and {MD_PATH.relative_to(ROOT)}")
    return 0


def scan() -> int:
    data, problems = collect()
    print(dumps({"blocker": data["exact_machine_visible_blocker"], "problems": problems}), end="")
    return 2 if problems else 0


def check() -> int:
    data, problems = collect()
    expected = {JSON_PATH: dumps(data), MD_PATH: render_md(data, problems)}
    bad = []
    for path, text in expected.items():
        try:
            actual = path.read_text()
        except OSError:
            actual = None
        if actual != text:
            bad.append(str(path.relative_to(ROOT)))
    if bad or problems:
        parts = [f"stale or missing: {', '.join(bad)}" if bad else "", *problems]
        print("w17 candidate-push endgame: failed\n  - " + "\n  - ".join(x for x in parts if x))
        return 2
    print("w17 candidate-push endgame: ok")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("write", "check", "scan"))
    args = ap.parse_args(argv)
    if args.cmd == "write":
        return write()
    if args.cmd == "scan":
        return scan()
    return check()


if __name__ == "__main__":
    raise SystemExit(main())
