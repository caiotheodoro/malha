"""Machine-visible wave-17 candidate-push blocker and consequence evidence (D292).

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

DECISION = "D292"
SCHEMA = "malha-w17-candidate-push-endgame/1"
WAVE = "w17"
WAVE_BRANCH = "hillclimb/w17-integrated-malha"
WAVE_REF = f"refs/heads/{WAVE_BRANCH}"
CANDIDATE = "5afbd59db9a6447e36a65735417397c73a844b92"
RED_OPEN_HEAD = "f1caac4fde598019c4f8f1ccfe5b17b289c3f495"
BASE = "12434422b230c4c2fd244ee0775c91ddc9e9e42e"
W21_INTEGRATED_HEAD = "16671503b1ac61336ab27584fafa1973010d8dcc"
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
        "red_open_head_is_ancestor_of_base": is_ancestor(RED_OPEN_HEAD, BASE),
        "red_open_head_is_ancestor_of_candidate": is_ancestor(RED_OPEN_HEAD, CANDIDATE),
        "base_is_ancestor_of_candidate": is_ancestor(BASE, CANDIDATE),
        "candidate_is_fast_forward_from_red_open_head": is_ancestor(RED_OPEN_HEAD, CANDIDATE),
        "wave21_integrated_head_is_ancestor_of_this_worktree": is_ancestor(
            W21_INTEGRATED_HEAD, git_text("rev-parse", "HEAD").strip()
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
    ):
        if not object_facts[key]:
            problems.append(f"{key} is false")

    full_move = diff_summary(RED_OPEN_HEAD, CANDIDATE)
    inherited_segment = diff_summary(RED_OPEN_HEAD, BASE)
    candidate_tail = diff_summary(BASE, CANDIDATE)
    candidate_ledger = ledger_summary(CANDIDATE)
    red_ledger = ledger_summary(RED_OPEN_HEAD)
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
