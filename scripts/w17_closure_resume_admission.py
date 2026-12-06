"""Render and check admission evidence for resuming wave-17 closure execution.

    uv run python scripts/w17_closure_resume_admission.py observe
    uv run python scripts/w17_closure_resume_admission.py write
    uv run python scripts/w17_closure_resume_admission.py check

The artifact is post hoc operational evidence. It does not close wave 17, push the
wave branch, run exact-head validation, replace a receipt, observe hosted CI, or run
closure verification. It separates the fixed-point candidate's preserved evidence
from the one remote precondition that must hold before a fixed-point resume is even
admitted.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "results" / "closure_posthoc"
OBS_PATH = OUT_DIR / "w17_execution_resume_remote_observation.json"
JSON_PATH = OUT_DIR / "w17_execution_resume_admission.json"
MD_PATH = OUT_DIR / "w17_execution_resume_admission.md"
LOG_PATH = OUT_DIR / "w17_execution_prefix_fixedpoint.log"

SCHEMA = "malha-w17-execution-resume-admission/1"
OBS_SCHEMA = "malha-w17-execution-resume-remote-observation/1"
DECISION = "D285"
WAVE = "w17"
WAVE_BRANCH = "hillclimb/w17-integrated-malha"
W20_WORKER_BRANCH = "hillclimb/w20/malha-wave17-closure-fixedpoint-endgame"
CANDIDATE = "5afbd59db9a6447e36a65735417397c73a844b92"
SUPERSEDED = "175184548f24ce2d6c20fd2497a0d37478bc0ae4"
BASE = "12434422b230c4c2fd244ee0775c91ddc9e9e42e"
RED_OPEN_HEAD = "f1caac4fde598019c4f8f1ccfe5b17b289c3f495"
LEDGER = "results/ci/walks/w17.jsonl"
ZERO = "0" * 64
HEX40 = re.compile(r"^[0-9a-f]{40}$")
SLOT_FILES = (
    "validation_receipt.json",
    "github_actions_receipt.json",
    "github_actions_full_receipt.json",
    "github_observation.json",
    "fresh_clone_run.json",
)
CLOSING_FILES = ("results/ci/W17_CLOSING.md", "results/ci/W17_CLOSING_OUTCOME.md")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def dumps(obj) -> str:
    return json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def canonical(row: dict) -> str:
    return json.dumps(row, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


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


def has_commit(commit: str) -> bool:
    return bool(HEX40.match(commit)) and git(
        "cat-file", "-e", f"{commit}^{{commit}}", check=False
    ).returncode == 0


def is_ancestor(old: str, new: str) -> bool:
    return git("merge-base", "--is-ancestor", old, new, check=False).returncode == 0


def parse_ledger(raw: bytes | None) -> tuple[list[dict], list[str]]:
    if raw is None:
        return [], ["absent"]
    if raw and not raw.endswith(b"\n"):
        return [], ["the last row is not ended"]
    rows, problems, prev = [], [], ZERO
    for n, line in enumerate(raw.decode("utf-8", "replace").splitlines(), 1):
        try:
            row = json.loads(line)
        except ValueError:
            problems.append(f"row {n} is not JSON")
            break
        if not isinstance(row, dict) or canonical(row) != line:
            problems.append(f"row {n} is not canonical")
            break
        if row.get("seq") != n or row.get("prev") != prev or row.get("wave") != WAVE:
            problems.append(f"row {n} breaks seq/prev/wave")
            break
        rows.append(row)
        prev = sha256(line.encode())
    return rows, problems


def parse_fixedpoint_log() -> dict:
    try:
        text = LOG_PATH.read_text()
    except OSError:
        return {"path": str(LOG_PATH.relative_to(ROOT)), "missing": True}
    nexts = re.findall(r"^  next: ([a-z0-9_]+)$", text, re.MULTILINE)
    blocked = re.findall(r"closure fixed point: blocked at `([a-z0-9_]+)`", text)
    second_state = text.rsplit("closure fixed point: wave", 1)[-1]
    done = re.findall(r"^  \[done\] ([a-z0-9_]+)", second_state, re.MULTILINE)
    return {
        "path": str(LOG_PATH.relative_to(ROOT)),
        "sha256": sha256(text.encode()),
        "last_next_step": nexts[-1] if nexts else None,
        "blocked_at": blocked[-1] if blocked else None,
        "done_steps_in_final_state": done,
    }


def ref_observation(lines: list[str]) -> dict:
    refs = {}
    for line in lines:
        parts = line.split("\t")
        if len(parts) == 2 and HEX40.match(parts[0]):
            refs[parts[1]] = {"sha": parts[0], "line_sha256": sha256(line.encode())}
    return refs


def observe() -> int:
    refs = [f"refs/heads/{WAVE_BRANCH}", f"refs/heads/{W20_WORKER_BRANCH}"]
    cmd = ["git", "ls-remote", "origin", *refs]
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=False)
    if p.returncode != 0:
        print(p.stderr, file=sys.stderr, end="")
        return p.returncode
    lines = sorted(x for x in p.stdout.splitlines() if x)
    data = {
        "schema": OBS_SCHEMA,
        "wave": WAVE,
        "observed_at_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "command_without_local_machine_parts": cmd,
        "stdout_sha256": sha256("\n".join(lines).encode() + (b"\n" if lines else b"")),
        "refs": ref_observation(lines),
    }
    OBS_PATH.write_text(dumps(data))
    print(f"w17 resume remote observation: wrote {OBS_PATH.relative_to(ROOT)}")
    return 0


def load_observation() -> tuple[dict | None, list[str]]:
    problems = []
    try:
        data = json.loads(OBS_PATH.read_text())
    except (OSError, ValueError) as exc:
        return None, [f"the pinned remote observation is absent or invalid: {exc}"]
    if data.get("schema") != OBS_SCHEMA or data.get("wave") != WAVE:
        problems.append("the pinned remote observation has the wrong schema or wave")
    refs = data.get("refs")
    if not isinstance(refs, dict):
        problems.append("the pinned remote observation has no refs object")
        refs = {}
    lines = []
    for ref in (f"refs/heads/{WAVE_BRANCH}", f"refs/heads/{W20_WORKER_BRANCH}"):
        row = refs.get(ref)
        if not isinstance(row, dict) or not HEX40.match(str(row.get("sha"))):
            problems.append(f"the pinned remote observation lacks a 40-hex sha for {ref}")
            continue
        line = f"{row['sha']}\t{ref}"
        lines.append(line)
        if row.get("line_sha256") != sha256(line.encode()):
            problems.append(f"the pinned remote observation line hash does not bind {ref}")
    if lines and data.get("stdout_sha256") != sha256("\n".join(sorted(lines)).encode() + b"\n"):
        problems.append("the pinned remote observation stdout hash does not bind its refs")
    if not re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$", str(data.get("observed_at_utc"))):
        problems.append("the pinned remote observation timestamp is not UTC seconds")
    return data, problems


def slot_facts() -> list[dict]:
    rows = []
    for name in SLOT_FILES:
        rel = f"results/ci/{name}"
        archived_rel = f"results/ci/w16/{name}"
        current, archived = blob(CANDIDATE, rel), blob(CANDIDATE, archived_rel)
        rows.append({
            "path": rel,
            "archive_path": archived_rel,
            "candidate_sha256": sha256(current) if current is not None else None,
            "bytes_are_wave16_archive_copy": current == archived and current is not None,
        })
    return rows


def collect() -> tuple[dict, list[str]]:
    problems: list[str] = []
    observation, observation_problems = load_observation()
    problems.extend(observation_problems)
    refs = (observation or {}).get("refs", {})
    wave_ref = f"refs/heads/{WAVE_BRANCH}"
    worker_ref = f"refs/heads/{W20_WORKER_BRANCH}"
    remote_wave = (refs.get(wave_ref) or {}).get("sha")
    remote_worker = (refs.get(worker_ref) or {}).get("sha")

    worker_head_present = bool(remote_worker) and has_commit(remote_worker)
    commits = {
        "candidate_present": has_commit(CANDIDATE),
        "superseded_probe_present": has_commit(SUPERSEDED),
        "red_open_head_present": has_commit(RED_OPEN_HEAD),
        "base_present": has_commit(BASE),
        "w20_worker_head_present": worker_head_present,
        "candidate_is_ancestor_of_pinned_w20_worker_head": (
            worker_head_present and is_ancestor(CANDIDATE, remote_worker)
        ),
        "red_open_head_is_ancestor_of_candidate": is_ancestor(RED_OPEN_HEAD, CANDIDATE),
        "superseded_probe_is_ancestor_of_candidate": is_ancestor(SUPERSEDED, CANDIDATE),
        "candidate_is_ancestor_of_superseded_probe": is_ancestor(CANDIDATE, SUPERSEDED),
        "base_is_ancestor_of_candidate": is_ancestor(BASE, CANDIDATE),
    }
    for key in ("candidate_present", "superseded_probe_present", "red_open_head_present", "base_present"):
        if not commits[key]:
            problems.append(f"{key} is false")

    candidate_ledger = blob(CANDIDATE, LEDGER)
    rows, parse_problems = parse_ledger(candidate_ledger)
    events = [r.get("event") for r in rows]
    stopped = [r for r in rows if r.get("event") == "call_stopped"]
    failed = [r for r in rows if r.get("event") == "step_failed"]
    closed = [r for r in rows if r.get("event") == "receipts_closed"]
    last = rows[-1] if rows else {}
    ledger = {
        "path": LEDGER,
        "candidate_sha256": sha256(candidate_ledger) if candidate_ledger is not None else None,
        "rows": len(rows),
        "chain_problems": parse_problems,
        "events": events,
        "step_failed_rows": len(failed),
        "call_stopped_rows": len(stopped),
        "interrupted_rows": sum(1 for r in stopped if r.get("kind") == "interrupted"),
        "refused_rows": sum(1 for r in stopped if r.get("kind") == "refused"),
        "receipts_closed_rows": len(closed),
        "last_row": last,
    }

    slots = slot_facts()
    closing = {p: blob(CANDIDATE, p) is not None for p in CLOSING_FILES}
    local_rows = git_text(
        "ls-tree", "-r", "--name-only", CANDIDATE, "--", f"results/ci/final_head_local/{CANDIDATE}"
    ).splitlines()
    green_hosted_dir = blob(CANDIDATE, "results/ci/final_head/w17/FINAL_HEAD_EVIDENCE.json") is not None
    red_tests_dir = blob(CANDIDATE, "results/ci/final_head_tests/w17/FINAL_HEAD_TESTS.json") is not None
    log = parse_fixedpoint_log()

    if remote_wave == RED_OPEN_HEAD:
        branch_state = "red_open_head_still_advertised"
        verdict = "blocked_before_first_candidate_push"
        first_unheld = "wave17_branch_at_fixedpoint_candidate"
        resume_now = False
    elif remote_wave == CANDIDATE:
        branch_state = "fixedpoint_candidate_advertised"
        verdict = "admitted_for_fixedpoint_resume"
        first_unheld = None
        resume_now = True
    elif remote_wave and has_commit(remote_wave) and is_ancestor(CANDIDATE, remote_wave):
        branch_state = "descendant_of_candidate_advertised"
        verdict = "operator_inspection_required_before_resume"
        first_unheld = "exact_state_of_descendant_not_certified_by_this_artifact"
        resume_now = False
    elif remote_wave:
        branch_state = "unexpected_head_advertised"
        verdict = "refused_until_integration_inspects_branch"
        first_unheld = "wave17_branch_is_neither_red_open_head_nor_candidate_nor_known_descendant"
        resume_now = False
    else:
        branch_state = "observation_missing"
        verdict = "refused_without_pinned_remote_observation"
        first_unheld = "wave17_branch_observation"
        resume_now = False

    downstream = {
        "wave17_receipts_in_slot_at_candidate": {
            "status": "absent",
            "detail": "every slot file is still the wave-16 archive copy",
            "expected_before_candidate_push": False,
        },
        "closing_record_and_outcome_at_candidate": {
            "status": "absent",
            "detail": "neither W17 closing file exists",
            "expected_before_candidate_push": False,
        },
        "exact_head_validation_rows_for_candidate": {
            "status": "absent",
            "detail": "no committed final-head-local row directory names the pre-push fixedpoint candidate; exact validation belongs to the later tail step",
            "expected_before_candidate_push": False,
        },
        "green_hosted_final_head_evidence_for_w17": {
            "status": "absent",
            "detail": "no results/ci/final_head/w17 evidence exists at the candidate",
            "expected_before_candidate_push": False,
        },
        "red_hosted_final_head_evidence_for_w17": {
            "status": "present_as_failure_evidence" if red_tests_dir else "absent",
            "detail": "the stored w17 final-head-tests evidence is red evidence, not validation of the candidate",
            "expected_before_candidate_push": True,
        },
        "closure_verification": {
            "status": "not_run",
            "detail": "closure-verify is lawful only after the pushed tail and hosted observation exist",
            "expected_before_candidate_push": False,
        },
    }

    data = {
        "schema": SCHEMA,
        "decision": DECISION,
        "wave": WAVE,
        "wave_branch": WAVE_BRANCH,
        "candidate_commit": CANDIDATE,
        "superseded_probe_commit": SUPERSEDED,
        "base_commit": BASE,
        "red_open_head": RED_OPEN_HEAD,
        "boundary": {
            "post_hoc_operational_evidence": True,
            "closes_wave17": False,
            "pushes_wave17_branch": False,
            "replaces_a_receipt": False,
            "runs_exact_head_validation": False,
            "observes_hosted_ci_after_a_tail_push": False,
            "runs_closure_verify": False,
        },
        "inputs": {
            "remote_observation": {
                "path": str(OBS_PATH.relative_to(ROOT)),
                "sha256": sha256(OBS_PATH.read_bytes()) if OBS_PATH.exists() else None,
                "observed_at_utc": (observation or {}).get("observed_at_utc"),
            },
            "fixedpoint_log": log,
            "ledger_at_candidate_sha256": ledger["candidate_sha256"],
        },
        "facts": {
            "commits": commits,
            "remote_refs": {
                "wave_branch_ref": wave_ref,
                "wave_branch_sha": remote_wave,
                "wave_branch_state": branch_state,
                "w20_worker_branch_ref": worker_ref,
                "w20_worker_branch_sha": remote_worker,
            },
            "ledger": ledger,
            "slot_files_at_candidate": slots,
            "closing_files_at_candidate": closing,
            "downstream_closure_completion_evidence": downstream,
        },
        "admission": {
            "resume_now": resume_now,
            "verdict": verdict,
            "first_unheld_precondition": first_unheld,
            "ordered_lawful_gate": [
                "the wave-17 branch must first advertise exactly the fixed-point candidate or a certified fixed-point descendant",
                "only then may the same fixed point resume receipt production and receipt closure",
                "exact-head validation is owed at the later tail step, before the tail push",
                "hosted observation and closure-verify are owed only after that exact tail is pushed",
            ],
        },
        "non_claims": [
            "the red and interrupted ledger rows are preservation evidence, not validation",
            "absent downstream closure evidence is not backfilled or inferred",
            "stored red wave-17 hosted evidence remains failure evidence",
            "this artifact's pinned remote observation is a starting-state observation, not a live branch monitor",
        ],
    }

    if not commits["candidate_is_ancestor_of_pinned_w20_worker_head"]:
        problems.append("the pinned wave-20 worker head does not carry the candidate")
    if not commits["red_open_head_is_ancestor_of_candidate"]:
        problems.append("the red open head is not an ancestor of the candidate")
    if not commits["superseded_probe_is_ancestor_of_candidate"] or commits["candidate_is_ancestor_of_superseded_probe"]:
        problems.append("the superseded probe is not preserved as a strict ancestor of the candidate")
    if parse_problems:
        problems.append("the candidate ledger does not parse")
    if ledger["step_failed_rows"] < 1 or ledger["interrupted_rows"] < 1 or ledger["refused_rows"] < 1:
        problems.append("the candidate ledger does not preserve red, interrupted and refused rows")
    if ledger["receipts_closed_rows"]:
        problems.append("the candidate already contains a receipts_closed row")
    if any(not x["bytes_are_wave16_archive_copy"] for x in slots):
        problems.append("a candidate slot file is not the wave-16 archive copy")
    if any(closing.values()):
        problems.append("a closing file exists at the candidate")
    if log.get("missing") or log.get("blocked_at") != "pushed" or log.get("last_next_step") != "pushed":
        problems.append("the fixedpoint log does not end blocked at the first push")
    if local_rows:
        problems.append("an unexpected committed exact-head row names the pre-push candidate")
    if green_hosted_dir:
        problems.append("green-looking wave-17 final-head evidence exists before the tail machinery produced it")
    if verdict != "blocked_before_first_candidate_push":
        problems.append("this committed artifact is not a current blocked-before-first-push admission record")
    return data, problems


def render_md(data: dict, problems: list[str]) -> str:
    f = data["facts"]
    a = data["admission"]
    led = f["ledger"]
    obs = data["inputs"]["remote_observation"]
    log = data["inputs"]["fixedpoint_log"]
    problem_text = "none" if not problems else "; ".join(problems)
    downstream_rows = "\n".join(
        f"| `{k}` | {v['status']} | {v['expected_before_candidate_push']} | {v['detail']} |"
        for k, v in f["downstream_closure_completion_evidence"].items()
    )
    slot_rows = "\n".join(
        f"| `{x['path']}` | {x['bytes_are_wave16_archive_copy']} |"
        for x in f["slot_files_at_candidate"]
    )
    gates = "\n".join(f"- {x}" for x in a["ordered_lawful_gate"])
    nonclaims = "\n".join(f"- {x}." for x in data["non_claims"])
    return f"""# Wave-17 closure execution-resume admission ({DECISION})

Generated by `scripts/w17_closure_resume_admission.py`. This is post hoc operational
evidence, not a close, not validation and not permission for this worker to push the
wave branch.

## Admission verdict

- verdict: **`{a['verdict']}`**
- resume now: **{a['resume_now']}**
- first unheld precondition: `{a['first_unheld_precondition']}`
- pinned remote observation: `{obs['path']}`, SHA-256 `{obs['sha256']}`, observed at `{obs['observed_at_utc']}`
- wave branch `{data['wave_branch']}` then advertised `{f['remote_refs']['wave_branch_sha']}` (**{f['remote_refs']['wave_branch_state']}**)
- fixed-point candidate: `{data['candidate_commit']}`
- superseded pre-bookkeeping probe preserved as a strict ancestor: **{f['commits']['superseded_probe_is_ancestor_of_candidate'] and not f['commits']['candidate_is_ancestor_of_superseded_probe']}**

The fixed-point execution log `{log['path']}` has SHA-256 `{log['sha256']}` and ends
with next/blocked step `{log.get('last_next_step')}`/`{log.get('blocked_at')}`. Thus
the first missing gate is the manually reviewed candidate push already named by D270;
no later closure evidence can lawfully be manufactured before it.

## Preserved failure evidence at the candidate

- ledger rows: **{led['rows']}**; `step_failed` rows **{led['step_failed_rows']}**;
  interrupted rows **{led['interrupted_rows']}**; refused rows **{led['refused_rows']}**
- `receipts_closed` rows: **{led['receipts_closed_rows']}**
- last row: `{led['last_row'].get('event')}` at `{led['last_row'].get('step')}`, walk **{led['last_row'].get('walk')}**
- closing record present: **{f['closing_files_at_candidate']['results/ci/W17_CLOSING.md']}**;
  closing outcome present: **{f['closing_files_at_candidate']['results/ci/W17_CLOSING_OUTCOME.md']}**

Slot files at the candidate:

| file | still wave-16 archive bytes |
|---|---:|
{slot_rows}

## Downstream completion evidence, without backfilling

| evidence | status | expected before candidate push | reading |
|---|---|---:|---|
{downstream_rows}

## Ordered lawful gate

{gates}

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
        print("w17 closure-resume admission: inconsistent\n  - " + "\n  - ".join(problems))
        return 2
    print(f"w17 closure-resume admission: wrote {JSON_PATH.relative_to(ROOT)} and {MD_PATH.relative_to(ROOT)}")
    return 0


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
        print("w17 closure-resume admission: failed\n  - " + "\n  - ".join(x for x in parts if x))
        return 2
    print("w17 closure-resume admission: ok")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("observe", "write", "check"))
    args = ap.parse_args(argv)
    if args.cmd == "observe":
        return observe()
    if args.cmd == "write":
        return write()
    return check()


if __name__ == "__main__":
    raise SystemExit(main())
