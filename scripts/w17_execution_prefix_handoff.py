"""Render and check the wave-20 handoff for the executed wave-17 closure prefix.

    uv run python scripts/w17_execution_prefix_handoff.py write
    uv run python scripts/w17_execution_prefix_handoff.py check

The artifact is post hoc operational evidence. It does not close wave 17, replace a
receipt, validate a head, observe hosted CI, or change a ledger row. It pins the exact
fixed-point-produced candidate commit that integration may fast-forward onto the
wave-17 branch before the first lawful push block.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "results" / "closure_posthoc"
LOG_PATH = OUT_DIR / "w17_execution_prefix_fixedpoint.log"
JSON_PATH = OUT_DIR / "w17_execution_prefix_handoff.json"
MD_PATH = OUT_DIR / "w17_execution_prefix_handoff.md"

SCHEMA = "malha-w17-execution-prefix-handoff/1"
DECISION = "D270"
WAVE = "w17"
WAVE_BRANCH = "hillclimb/w17-integrated-malha"
WORKER_BRANCH = "hillclimb/w20/malha-wave17-closure-fixedpoint-endgame"
CANDIDATE = "5afbd59db9a6447e36a65735417397c73a844b92"
BASE = "12434422b230c4c2fd244ee0775c91ddc9e9e42e"
RED_OPEN_HEAD = "f1caac4fde598019c4f8f1ccfe5b17b289c3f495"
LEDGER = "results/ci/walks/w17.jsonl"
ZERO = "0" * 64
SLOT_FILES = (
    "validation_receipt.json",
    "github_actions_receipt.json",
    "github_actions_full_receipt.json",
    "github_observation.json",
    "fresh_clone_run.json",
)
RED_EVIDENCE_PREFIXES = (
    "results/ci/final_head_tests/w17",
    "results/ci/run_attempts/w17",
    "results/ci/final_head_tests/w18",
    "results/ci/run_attempts/w18",
)
CLOSING_FILES = (
    "results/ci/W17_CLOSING.md",
    "results/ci/W17_CLOSING_OUTCOME.md",
)
# The corrected walk begins with the D270 source repair and ends at the fixed-point
# commit of the offline-proof layer. This list is not a relaxation: it is the exact
# delta integration is being asked to inspect, and any other path fails the handoff.
EXPECTED_DIFF = tuple(sorted((
    "docs/DECISIONS.md",
    "docs/HF_CROSS_GZIP.md",
    "docs/HF_OFFLINE_PROOF.md",
    "docs/PAPER_PREFLIGHT.md",
    "paper/arxiv/MANIFEST.json",
    "paper/arxiv/PREFLIGHT.json",
    "paper/malha.pdf",
    "paper/malha_v22_draft.pdf",
    "paper/tables/provenance_macros.tex",
    "release/hf-v2.2/BUILDINFO.json",
    "release/hf-v2.2/MANIFEST.json",
    "release/hf-v2.2/README.md",
    "release/hf-v2.2/REMOTE_STATE.json",
    "release/hf-v2.2/SHA256SUMS",
    "release/hf-v2.2/UPLOAD_PLAN.json",
    "release/hf-v2.2/UPLOAD_PLAN.md",
    "release/hf-v2.2/VERSIONS.json",
    "release/v22-exploratory/BUILDINFO.json",
    "release/v22-exploratory/README.md",
    "release/v22-exploratory/RELEASE.json",
    "release/v22-exploratory/SHA256SUMS",
    "results/ci/walks/w17.jsonl",
    "results/provenance/frozen_bases.json",
    "results/provenance/tag_statement.json",
    "results/release/hf_cross_gzip.json",
    "results/release/hf_offline_proof.json",
)))
FORBIDDEN_DIFF = {"CONTRACTS.md", "AGENTS.md", "taxonomy.json"}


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
    return git("cat-file", "-e", f"{commit}^{{commit}}", check=False).returncode == 0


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


def tree_files(rev: str, prefixes: tuple[str, ...]) -> list[str]:
    out = git_text("ls-tree", "-r", "--name-only", rev, "--", *prefixes)
    return sorted(x for x in out.splitlines() if x)


def parse_log(text: str) -> dict:
    heads = list(re.finditer(r"HEAD ([0-9a-f]{12}), walk (\d+), (\d+) ledger rows", text))
    nexts = re.findall(r"^  next: ([a-z0-9_]+)$", text, re.MULTILINE)
    blocked = re.findall(r"closure fixed point: blocked at `([a-z0-9_]+)`", text)
    second_state = text.rsplit("closure fixed point: wave", 1)[-1]
    done_steps = re.findall(r"^  \[done\] ([a-z0-9_]+)", second_state, re.MULTILINE)
    return {
        "path": str(LOG_PATH.relative_to(ROOT)),
        "sha256": sha256(text.encode()),
        "bytes": len(text.encode()),
        "states": [
            {"head_prefix": m.group(1), "walk": int(m.group(2)), "ledger_rows": int(m.group(3))}
            for m in heads
        ],
        "last_next_step": nexts[-1] if nexts else None,
        "blocked_at": blocked[-1] if blocked else None,
        "done_steps_in_final_state": done_steps,
        "apply_command_line": text.splitlines()[0] if text.splitlines() else "",
    }


def collect() -> tuple[dict, list[str]]:
    problems: list[str] = []
    for name, commit in (("candidate", CANDIDATE), ("base", BASE), ("red open head", RED_OPEN_HEAD)):
        if not has_commit(commit):
            problems.append(f"the {name} commit {commit} is absent")

    parent = git_text("rev-parse", f"{CANDIDATE}^").strip() if has_commit(CANDIDATE) else None
    diff_text = git_text("diff", "--name-only", BASE, CANDIDATE) if has_commit(CANDIDATE) else ""
    diff = sorted(x for x in diff_text.splitlines() if x)
    outside_ci = [x for x in diff if not x.startswith("results/ci/")]

    base_ledger = blob(BASE, LEDGER)
    candidate_ledger = blob(CANDIDATE, LEDGER)
    base_rows, base_parse = parse_ledger(base_ledger)
    candidate_rows, candidate_parse = parse_ledger(candidate_ledger)
    prefix = base_ledger is not None and candidate_ledger is not None and candidate_ledger.startswith(base_ledger)
    last = candidate_rows[-1] if candidate_rows else {}
    receipts_closed = [r for r in candidate_rows if r.get("event") == "receipts_closed"]

    red_files = []
    for rel in tree_files(BASE, RED_EVIDENCE_PREFIXES):
        before, after = blob(BASE, rel), blob(CANDIDATE, rel)
        red_files.append({
            "path": rel,
            "present_at_base": before is not None,
            "present_at_candidate": after is not None,
            "sha256_at_base": sha256(before) if before is not None else None,
            "sha256_at_candidate": sha256(after) if after is not None else None,
            "bytes_unchanged_at_candidate": before == after and before is not None,
        })

    slot_files = []
    for name in SLOT_FILES:
        rel = f"results/ci/{name}"
        archived_rel = f"results/ci/w16/{name}"
        current, archived = blob(CANDIDATE, rel), blob(CANDIDATE, archived_rel)
        slot_files.append({
            "path": rel,
            "archive_path": archived_rel,
            "present_at_candidate": current is not None,
            "archive_present": archived is not None,
            "candidate_sha256": sha256(current) if current is not None else None,
            "archive_sha256": sha256(archived) if archived is not None else None,
            "bytes_are_wave16_archive_copy": current == archived and current is not None,
            "replaced_for_wave17": not (current == archived and current is not None),
        })

    closing_files = {
        rel: {"present_at_candidate": blob(CANDIDATE, rel) is not None}
        for rel in CLOSING_FILES
    }

    try:
        log_text = LOG_PATH.read_text()
        log = parse_log(log_text)
    except OSError:
        log = {"path": str(LOG_PATH.relative_to(ROOT)), "missing": True}

    data = {
        "schema": SCHEMA,
        "decision": DECISION,
        "wave": WAVE,
        "wave_branch": WAVE_BRANCH,
        "worker_branch": WORKER_BRANCH,
        "candidate_commit": CANDIDATE,
        "base_commit": BASE,
        "red_open_head": RED_OPEN_HEAD,
        "boundary": {
            "candidate_is_the_only_fixedpoint_candidate": True,
            "worker_head_after_the_handoff_commit_is_not_a_closure_candidate": True,
            "worker_pushed_the_wave17_branch": False,
            "worker_replaced_a_receipt": False,
            "worker_ran_exact_head_validation": False,
            "worker_observed_hosted_ci_after_a_tail_push": False,
            "worker_verified_closure": False,
        },
        "facts": {
            "candidate_parent": parent,
            "red_open_head_is_ancestor_of_candidate": is_ancestor(RED_OPEN_HEAD, CANDIDATE),
            "base_is_ancestor_of_candidate": is_ancestor(BASE, CANDIDATE),
            "diff_from_base": diff,
            "diff_outside_results_ci": outside_ci,
            "ledger": {
                "path": LEDGER,
                "base_sha256": sha256(base_ledger) if base_ledger is not None else None,
                "candidate_sha256": sha256(candidate_ledger) if candidate_ledger is not None else None,
                "base_is_byte_prefix_of_candidate": prefix,
                "base_rows": len(base_rows),
                "candidate_rows": len(candidate_rows),
                "base_chain_problems": base_parse,
                "candidate_chain_problems": candidate_parse,
                "events": [r.get("event") for r in candidate_rows],
                "last_row": last,
                "receipts_closed_rows": len(receipts_closed),
            },
            "red_evidence_files": red_files,
            "slot_files": slot_files,
            "closing_files": closing_files,
            "fixedpoint_log": log,
        },
        "integration_recipe": [
            "git fetch origin hillclimb/w20/malha-wave17-closure-fixedpoint-endgame",
            "git switch hillclimb/w17-integrated-malha 2>/dev/null || \\",
            "  git switch -c hillclimb/w17-integrated-malha --track origin/hillclimb/w17-integrated-malha",
            f"git merge --ff-only {CANDIDATE}",
            "make closure-fixedpoint-plan CLOSURE_WAVE=w17",
            "# only after the plan names `pushed` as the next step and integration inspects HEAD:",
            "git push origin HEAD:refs/heads/hillclimb/w17-integrated-malha",
            "make closure-fixedpoint-run CLOSURE_WAVE=w17 CLOSURE_SESSION=<integration-session>",
        ],
        "remaining_fixedpoint_order": [
            "at the entry_pushed block, push only the derived pushed-head-entry commit once",
            "let the fixed point replace the local full-tier fresh-clone receipt",
            "let the fixed point fetch the green hosted receipts of the exact contents",
            "render the closing record, append receipts_closed, render the outcome and commit atomically",
            "run release-close only after that atomic receipt commit",
            "before tail_pushed, run and export a green exact-head full-suite row",
            "push the tail once, observe hosted CI at that exact final head",
            "only then run closure-verify and closure-fixedpoint-check for w17",
        ],
        "authoritative_operator_commands": "results/ci/closure_endgame/w17/OPERATOR_COMMANDS.md",
    }

    if not data["facts"]["red_open_head_is_ancestor_of_candidate"]:
        problems.append("the red open wave-17 head is not an ancestor of the candidate")
    if not data["facts"]["base_is_ancestor_of_candidate"]:
        problems.append("the repaired wave-19 base is not an ancestor of the candidate")
    if diff != list(EXPECTED_DIFF):
        problems.append("the candidate delta is not the exact disclosed source-and-layer repair set")
    if any(x in FORBIDDEN_DIFF or x.startswith(("src/", "PRE-REGISTRATION"))
           for x in diff):
        problems.append("the candidate changes a frozen file or source under src/")
    if not prefix:
        problems.append("the base ledger is not a byte prefix of the candidate ledger")
    if base_parse or candidate_parse:
        problems.append("a ledger chain does not parse")
    if len(candidate_rows) != len(base_rows) + 5:
        problems.append("the candidate does not append exactly the five disclosed ledger rows")
    suffix = [(r.get("event"), r.get("walk"), r.get("kind"), r.get("step"))
              for r in candidate_rows[len(base_rows):]]
    expected_suffix = [
        ("walk_open", 3, None, None),
        ("walk_open", 4, None, None),
        ("call_stopped", 4, "interrupted", "index"),
        ("walk_open", 5, None, None),
        ("call_stopped", 5, "refused", "index"),
    ]
    if suffix != expected_suffix:
        problems.append("the appended ledger suffix is not walks 3-5 with the disclosed stopped calls")
    if receipts_closed:
        problems.append("the candidate contains a receipts_closed row")
    if any(not r["bytes_unchanged_at_candidate"] for r in red_files):
        problems.append("a red-evidence file moved at the candidate")
    if any(not r["bytes_are_wave16_archive_copy"] for r in slot_files):
        problems.append("a slot file is not still the wave-16 archive copy at the candidate")
    if any(x["present_at_candidate"] for x in closing_files.values()):
        problems.append("a closing record or outcome exists at the candidate")
    if log.get("missing"):
        problems.append("the fixed-point execution log is absent")
    elif log.get("last_next_step") != "pushed" or log.get("blocked_at") != "pushed":
        problems.append("the fixed-point log does not end blocked at `pushed`")
    elif "slot" not in log.get("done_steps_in_final_state", []):
        problems.append("the fixed-point log does not show the pre-push slot step done")
    return data, problems


def render_md(data: dict, problems: list[str]) -> str:
    f = data["facts"]
    led = f["ledger"]
    log = f["fixedpoint_log"]
    slot_rows = "\n".join(
        f"| `{x['path']}` | `{x['archive_path']}` | {x['bytes_are_wave16_archive_copy']} |"
        for x in f["slot_files"]
    )
    red_rows = "\n".join(
        f"| `{x['path']}` | {x['bytes_unchanged_at_candidate']} |"
        for x in f["red_evidence_files"]
    )
    recipe = "\n".join(data["integration_recipe"])
    remaining = "\n".join(f"- {x}" for x in data["remaining_fixedpoint_order"])
    problem_text = "none" if not problems else "; ".join(problems)
    return f"""# Wave-17 closure execution-prefix handoff ({DECISION})

Generated by `scripts/w17_execution_prefix_handoff.py`. This is post hoc operational
handoff evidence, not a close, not a validation receipt and not permission for a worker
to push the wave branch.

## Candidate and boundary

- candidate commit `{data['candidate_commit']}`; repaired wave-19 base `{data['base_commit']}`
- wave branch `{data['wave_branch']}`; worker branch `{data['worker_branch']}`
- red open head `{data['red_open_head']}` is an ancestor of the candidate: **{f['red_open_head_is_ancestor_of_candidate']}**
- repaired wave-19 base is an ancestor of the candidate: **{f['base_is_ancestor_of_candidate']}**
- candidate delta from that base is the exact disclosed set of **{len(f['diff_from_base'])} paths**
- candidate paths outside `results/ci/`: **{len(f['diff_outside_results_ci'])}** (source repair plus release-layer artifacts; every one is enumerated in the JSON)

The candidate commit is the only commit this handoff offers to the wave-17 branch. The
worker branch head after the handoff commit is **not** a closure candidate: the handoff
commit is source documentation outside the executed fixed-point walk. Integration must
use the named candidate commit, not merely the tip of the worker branch.

## Ledger and red-evidence preservation

- ledger rows at base / candidate: **{led['base_rows']} / {led['candidate_rows']}**
- base ledger is a byte prefix of the candidate ledger: **{led['base_is_byte_prefix_of_candidate']}**
- ledger SHA-256 at base: `{led['base_sha256']}`
- ledger SHA-256 at candidate: `{led['candidate_sha256']}`
- last ledger row: `{led['last_row'].get('event')}` at `{led['last_row'].get('step')}`, walk **{led['last_row'].get('walk')}** (failure evidence preserved before the successful corrected prefix)
- `receipts_closed` rows: **{led['receipts_closed_rows']}**
- closing record present at candidate: **{f['closing_files']['results/ci/W17_CLOSING.md']['present_at_candidate']}**
- closing outcome present at candidate: **{f['closing_files']['results/ci/W17_CLOSING_OUTCOME.md']['present_at_candidate']}**

Red evidence files unchanged at the candidate:

| file | unchanged |
|---|---:|
{red_rows}

The slot is still unreplaced wave-16 evidence at the candidate; no red row is stamped
over and no archived receipt is represented as wave-17 evidence:

| slot file | archive copy | still archive bytes |
|---|---|---:|
{slot_rows}

## Fixed-point execution evidence

The committed execution log `{log['path']}` has SHA-256 `{log['sha256']}`.
It is the fixed-point stdout/stderr copy with machine-local worktree paths redacted as
`<worktree>` for the privacy gate; no command outcome, hash or verdict is altered.
Its final state records next step `{log.get('last_next_step')}` and blocked step
`{log.get('blocked_at')}`; the pre-push steps shown done in that final state are:
{', '.join(log.get('done_steps_in_final_state', []))}.

Artifact consistency problems at generation: **{problem_text}**.

## Integration recipe

```sh
{recipe}
```

After that first manual push, the same fixed point—not this handoff—owns the remaining
order. The authoritative executable command list remains
`{data['authoritative_operator_commands']}`. In milestone form, integration still owes:

{remaining}

The exact-head suite and hosted observation are deliberately later integration steps;
this worker neither ran them nor counts any existing red artifact as green evidence.

## Non-claims

- the worker did not push `{data['wave_branch']}`.
- no receipt was replaced, hidden or manually written.
- no ledger row was rewritten or deleted; the earlier ledger is preserved as a byte prefix.
- no exact-head validation run, hosted tail observation, closure verification or close is claimed.
- red wave-17 and wave-18 evidence remains failure evidence.
"""


def write() -> int:
    data, problems = collect()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    JSON_PATH.write_text(dumps(data))
    MD_PATH.write_text(render_md(data, problems))
    if problems:
        print("w17 execution-prefix handoff: inconsistent\n  - " + "\n  - ".join(problems))
        return 2
    print(f"w17 execution-prefix handoff: wrote {JSON_PATH.relative_to(ROOT)} and {MD_PATH.relative_to(ROOT)}")
    return 0


def check() -> int:
    data, problems = collect()
    expected = {JSON_PATH: dumps(data), MD_PATH: render_md(data, problems)}
    bad = []
    for path, text in expected.items():
        if not path.is_file():
            bad.append(f"{path.relative_to(ROOT)} is absent")
        elif path.read_text() != text:
            bad.append(f"{path.relative_to(ROOT)} is stale")
    if bad or problems:
        lines = bad + [f"inconsistent input: {x}" for x in problems]
        print("w17 execution-prefix handoff: FAIL\n  - " + "\n  - ".join(lines))
        return 2
    print("w17 execution-prefix handoff: ok")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=("write", "check"))
    a = ap.parse_args(argv)
    return write() if a.command == "write" else check()


if __name__ == "__main__":
    sys.exit(main())
