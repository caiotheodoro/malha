"""Exact-head hosted-receipt preservation cascade for the wave-27 integrated head.

    python3 results/ci/w27_exacthead_receipts_cascade/exacthead_receipts_cascade.py collect
    python3 results/ci/w27_exacthead_receipts_cascade/exacthead_receipts_cascade.py write
    python3 results/ci/w27_exacthead_receipts_cascade/exacthead_receipts_cascade.py check

`collect` is the only network command. It reads the GitHub API and downloads the six
artifact zips byte for byte. `write` is offline and renders the machine binding and
README from those bytes. `check` is offline except for git object reads and recomputes
both outputs byte for byte.

The ordering rule is explicit: run 48192175921 validated exact commit
758b382ee96fedc8392300fed3824c673b568267 before any preservation commit existed. The
strict fetch that installed the two top-level hosted receipt slots was run while local
HEAD still was that exact commit. The preservation commit may change only results/ci/,
the one path excluded from the receipt content hash. It is evidence preservation, not a
new validation claim. A later source-moving head needs its own exact validation.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
ARTIFACTS = HERE / "artifact_zips"
API_DIR = HERE / "api"
CASCADE = HERE / "CASCADE.json"
README = HERE / "README.md"
REPO = "caiotheodoro/malha"
WORKFLOW = ".github/workflows/repro.yml"
GREEN_HEAD = "758b382ee96fedc8392300fed3824c673b568267"
GREEN_RUN = 48192175921
GREEN_BRANCH = "hillclimb/w27-integrated-malha"
CONTENT_HASH = "a763af285307212c702ee3261eeef9eeaf3bce6ecaeb567a24511090e666f427"
SCHEMA = "malha-w27-exacthead-receipts-cascade/1"

# The artifact ids are inputs to collection, not measurements. Every digest, receipt
# hash, test count and status in the generated output is recomputed from the stored
# bytes or read from the API response stored beside them.
RUNS = [
    {
        "run_id": 48163460750,
        "head": "8b65b8aefdb464fdc5a67b14a90f276346dd94b1",
        "classification": "terminal_red_intermediate",
        "artifacts": {
            "extended": 16222616246,
            "full": 16221477277,
        },
    },
    {
        "run_id": 48176237659,
        "head": "56bc0c2b0ab40c7c53351c6ce105836289689142",
        "classification": "terminal_red_intermediate",
        "artifacts": {
            "extended": 16229570028,
            "full": 16227088333,
        },
    },
    {
        "run_id": GREEN_RUN,
        "head": GREEN_HEAD,
        "classification": "terminal_green_exact_wave27_integrated_head",
        "artifacts": {
            "extended": 16234337606,
            "full": 16236296597,
        },
    },
]

SLOT_BY_TIER = {
    "extended": "results/ci/github_actions_receipt.json",
    "full": "results/ci/github_actions_full_receipt.json",
}
JOB_BY_TIER = {"extended": "fresh-clone", "full": "fresh-clone-tex"}
SECRET_PATTERNS = [
    rb"ghp_[A-Za-z0-9_]{20,}",
    rb"github_pat_[A-Za-z0-9_]{20,}",
    rb"ghs_[A-Za-z0-9_]{20,}",
    rb"gho_[A-Za-z0-9_]{20,}",
    rb"ghu_[A-Za-z0-9_]{20,}",
    rb"BEGIN [A-Z ]*PRIVATE KEY",
]

# API metadata is stored in privacy-normalized form. Artifact zips remain byte-for-byte
# downloads; JSON metadata is evidence of run/job/artifact state, not a byte-preservation
# substitute for the zip, so mailbox-shaped strings are redacted before writing.
API_EMAIL_RE = re.compile(rb"(?<![A-Za-z0-9._%+\-/])[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}\b")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256(path.read_bytes())


def json_bytes(obj) -> bytes:
    return (json.dumps(obj, indent=1, sort_keys=False) + "\n").encode()


def load_json(path: Path):
    return json.loads(path.read_text())


def rel(path: Path) -> str:
    return str(path.relative_to(ROOT))


def write_bytes_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def normalized_api_bytes(data: bytes) -> bytes:
    return API_EMAIL_RE.sub(b"[email-redacted]", data)


def gh_api_bytes(endpoint: str) -> bytes:
    if not (os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")):
        raise RuntimeError("GITHUB_TOKEN or GH_TOKEN is required for collect and is never written")
    r = subprocess.run(["gh", "api", endpoint], capture_output=True, check=False)
    if r.returncode:
        raise RuntimeError("gh api failed for " + endpoint + ": " + r.stderr.decode(errors="replace").strip())
    return r.stdout


def gh_api_json(endpoint: str):
    return json.loads(gh_api_bytes(endpoint).decode())


def artifact_filename(run_id: int, tier: str, artifact_id: int) -> str:
    return f"run{run_id}-{tier}-{artifact_id}.zip"


def artifact_path(run_id: int, tier: str, artifact_id: int) -> Path:
    return ARTIFACTS / artifact_filename(run_id, tier, artifact_id)


def collect() -> int:
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    API_DIR.mkdir(parents=True, exist_ok=True)
    for row in RUNS:
        rid = row["run_id"]
        run = gh_api_json(f"repos/{REPO}/actions/runs/{rid}")
        jobs = gh_api_json(f"repos/{REPO}/actions/runs/{rid}/jobs")
        arts = gh_api_json(f"repos/{REPO}/actions/runs/{rid}/artifacts")
        write_bytes_atomic(API_DIR / f"run{rid}.json", normalized_api_bytes(json_bytes(run)))
        write_bytes_atomic(API_DIR / f"run{rid}_jobs.json", normalized_api_bytes(json_bytes(jobs)))
        write_bytes_atomic(API_DIR / f"run{rid}_artifacts.json", normalized_api_bytes(json_bytes(arts)))
        for tier, aid in sorted(row["artifacts"].items()):
            data = gh_api_bytes(f"repos/{REPO}/actions/artifacts/{aid}/zip")
            if not data.startswith(b"PK"):
                raise RuntimeError(f"artifact {aid} did not download as a zip")
            write_bytes_atomic(artifact_path(rid, tier, aid), data)
    print(f"collected {len(RUNS)} runs and {sum(len(r['artifacts']) for r in RUNS)} artifact zips")
    return 0


def one_receipt(zip_path: Path) -> bytes:
    with zipfile.ZipFile(zip_path) as z:
        names = [n for n in z.namelist() if n.endswith("validation_receipt.json")]
        if len(names) != 1:
            raise ValueError(f"{zip_path.name}: expected one validation receipt, found {len(names)}")
        return z.read(names[0])


def zip_member_bytes(zip_path: Path) -> list[bytes]:
    with zipfile.ZipFile(zip_path) as z:
        return [z.read(n) for n in z.namelist() if not n.endswith("/")]


def test_summary(receipt: dict) -> dict:
    tests = next((s.get("tests") for s in receipt.get("steps", []) if s.get("step") == "test"), {}) or {}
    return {
        "collected": tests.get("collected"),
        "passed": tests.get("passed"),
        "failed": len(tests.get("failed") or []),
        "errors": len(tests.get("errors") or []),
        "skipped": len(tests.get("skipped") or []),
    }


def content_tree_sha256(ref: str) -> str:
    out = subprocess.run(["git", "ls-tree", "-r", "-z", ref], cwd=ROOT, capture_output=True,
                         check=True).stdout
    keep = []
    for entry in out.split(b"\0"):
        if not entry or b"\t" not in entry:
            continue
        path = entry.split(b"\t", 1)[1]
        if not path.startswith(b"results/ci/"):
            keep.append(entry)
    return hashlib.sha256(b"\0".join(keep)).hexdigest()


def git_out(args: list[str]) -> str:
    return subprocess.run(["git"] + args, cwd=ROOT, capture_output=True, text=True,
                          check=True).stdout.strip()


def changed_since_green() -> list[str]:
    """Paths changed after the green subject, including uncommitted/untracked ci files.

    Before the preservation commit HEAD is still the green subject, so `git diff` alone
    would miss staged and untracked evidence files. After the commit the same set is the
    commit-range diff. Keeping both forms explicit is what makes the ordering auditable
    without pretending the preservation commit was itself validated.
    """
    head = git_out(["rev-parse", "HEAD"])
    if head != GREEN_HEAD:
        out = git_out(["diff", "--name-only", f"{GREEN_HEAD}..HEAD"])
        return sorted(x for x in out.splitlines() if x)
    raw = subprocess.run(["git", "status", "--porcelain", "-z", "--untracked-files=all"], cwd=ROOT, capture_output=True,
                         check=True).stdout
    rows = raw.split(b"\0")
    paths = []
    i = 0
    while i < len(rows):
        row = rows[i]
        i += 1
        if not row:
            continue
        xy = row[:2]
        path = row[3:].decode("utf-8", "surrogateescape")
        # In rename/copy records the second NUL-separated path is the source. The
        # destination already read above is the path that exists after the change.
        if xy[:1] in (b"R", b"C") or xy[1:2] in (b"R", b"C"):
            i += 1
        paths.append(path)
    return sorted(set(paths))


def local_receipt_boundary() -> dict:
    """The local slot's unresolved state, disclosed rather than repaired by copying.

    Only `make fresh-receipt`/`ci_validate.py run` may write this slot. The hosted
    artifact must never be copied into it, so a mixed-commit slot set is a boundary of
    this preservation checkpoint, not something this cascade is allowed to hide.
    """
    path = ROOT / "results" / "ci" / "validation_receipt.json"
    if not path.is_file():
        return {"path": "results/ci/validation_receipt.json", "present": False,
                "boundary": "absent; only a real fresh local full-tier validation may write it"}
    data = path.read_bytes()
    receipt = json.loads(data)
    archive = ROOT / "results" / "ci" / "w16" / "validation_receipt.json"
    same_archive = archive.is_file() and archive.read_bytes() == data
    content_matches = receipt.get("content_tree_sha256") == CONTENT_HASH
    return {
        "path": "results/ci/validation_receipt.json",
        "present": True,
        "sha256": sha256(data),
        "commit": receipt.get("commit"),
        "tier": receipt.get("tier"),
        "runner": receipt.get("runner"),
        "content_tree_sha256": receipt.get("content_tree_sha256"),
        "all_steps_passed": receipt.get("all_steps_passed"),
        "content_matches_green_subject": content_matches,
        "byte_identical_to_wave16_archive": same_archive,
        "hosted_artifact_copied_here": False,
        "boundary": ("stale/moved prior-wave local evidence remains visible; only a real fresh "
                     "local full-tier validation at a lawful closure entry may replace it"),
        "consequence": ("the three top-level slots do not name one commit, so the D175 final-head "
                        "tier refuses instead of pretending a focused suite is sufficient"),
    }


def artifact_api_row(api_artifacts: dict, artifact_id: int) -> dict:
    rows = [a for a in api_artifacts.get("artifacts", []) if a.get("id") == artifact_id]
    if len(rows) != 1:
        raise ValueError(f"artifact id {artifact_id} appears {len(rows)} times in stored API metadata")
    return rows[0]


def job_summary(api_jobs: dict, tier: str) -> dict:
    want = JOB_BY_TIER[tier]
    rows = [j for j in api_jobs.get("jobs", []) if j.get("name") == want]
    if len(rows) != 1:
        return {"name": want, "problem": f"job appears {len(rows)} times"}
    job = rows[0]
    return {
        "id": job.get("id"),
        "name": want,
        "status": job.get("status"),
        "conclusion": job.get("conclusion"),
        "started_at": job.get("started_at"),
        "completed_at": job.get("completed_at"),
        "runner_os_label": (job.get("labels") or [None])[0] if job.get("labels") else job.get("runner_os_label"),
    }


def build() -> dict:
    run_rows = []
    secret_hits = []
    for spec in RUNS:
        rid = spec["run_id"]
        run_api_path = API_DIR / f"run{rid}.json"
        jobs_api_path = API_DIR / f"run{rid}_jobs.json"
        arts_api_path = API_DIR / f"run{rid}_artifacts.json"
        if not (run_api_path.is_file() and jobs_api_path.is_file() and arts_api_path.is_file()):
            raise ValueError(f"stored API metadata for run {rid} is incomplete; run collect first")
        run_api = load_json(run_api_path)
        jobs_api = load_json(jobs_api_path)
        arts_api = load_json(arts_api_path)
        tiers = []
        for tier, aid in sorted(spec["artifacts"].items()):
            zpath = artifact_path(rid, tier, aid)
            zbytes = zpath.read_bytes()
            zsha = sha256(zbytes)
            api_art = artifact_api_row(arts_api, aid)
            receipt_bytes = one_receipt(zpath)
            receipt = json.loads(receipt_bytes)
            members = zip_member_bytes(zpath)
            hits = []
            for member in members:
                for pat in SECRET_PATTERNS:
                    if re.search(pat, member):
                        hits.append(pat.decode(errors="replace"))
            secret_hits += [{"run_id": rid, "tier": tier, "pattern": p} for p in hits]
            slot_path = SLOT_BY_TIER[tier] if rid == GREEN_RUN else None
            slot_bytes = (ROOT / slot_path).read_bytes() if slot_path and (ROOT / slot_path).is_file() else None
            tiers.append({
                "tier": tier,
                "job": job_summary(jobs_api, tier),
                "artifact": {
                    "id": aid,
                    "name": api_art.get("name"),
                    "path": rel(zpath),
                    "size_in_bytes_api": api_art.get("size_in_bytes"),
                    "size_in_bytes_stored": len(zbytes),
                    "api_digest": api_art.get("digest"),
                    "stored_zip_sha256": zsha,
                    "digest_matches_stored_zip": api_art.get("digest") == "sha256:" + zsha,
                    "expired_at_collection": api_art.get("expired"),
                },
                "receipt": {
                    "sha256": sha256(receipt_bytes),
                    "bytes": len(receipt_bytes),
                    "commit": receipt.get("commit"),
                    "tier": receipt.get("tier"),
                    "runner": receipt.get("runner"),
                    "content_tree_sha256": receipt.get("content_tree_sha256"),
                    "tree_clean_before": receipt.get("tree_clean_before"),
                    "tree_clean_after": receipt.get("tree_clean_after"),
                    "all_steps_passed": receipt.get("all_steps_passed"),
                    "steps_not_passed": receipt.get("steps_not_passed"),
                    "failing_tests": len(receipt.get("failing_tests") or []),
                    "skipped_tests": len(receipt.get("skipped_tests") or []),
                    "test_summary": test_summary(receipt),
                    "commit_matches_run_head": receipt.get("commit") == spec["head"],
                    "tier_matches_artifact_tier": receipt.get("tier") == tier,
                },
                "canonical_slot": {
                    "path": slot_path,
                    "present": slot_bytes is not None,
                    "byte_identical_to_artifact_receipt": slot_bytes == receipt_bytes if slot_bytes is not None else False,
                    "sha256": sha256(slot_bytes) if slot_bytes is not None else None,
                } if slot_path else None,
            })
        run_rows.append({
            "run_id": rid,
            "classification": spec["classification"],
            "head": spec["head"],
            "api": {
                "run": {"path": rel(run_api_path), "sha256": sha256_file(run_api_path)},
                "jobs": {"path": rel(jobs_api_path), "sha256": sha256_file(jobs_api_path)},
                "artifacts": {"path": rel(arts_api_path), "sha256": sha256_file(arts_api_path)},
            },
            "observed": {
                "workflow_path": run_api.get("path"),
                "status": run_api.get("status"),
                "conclusion": run_api.get("conclusion"),
                "head_sha": run_api.get("head_sha"),
                "head_branch": run_api.get("head_branch"),
                "created_at": run_api.get("created_at"),
                "updated_at": run_api.get("updated_at"),
                "html_url": run_api.get("html_url"),
            },
            "head_matches_spec": run_api.get("head_sha") == spec["head"],
            "workflow_matches": run_api.get("path") == WORKFLOW,
            "terminal": run_api.get("status") == "completed",
            "tiers": tiers,
        })

    green = next(r for r in run_rows if r["run_id"] == GREEN_RUN)
    red = [r for r in run_rows if r["classification"] == "terminal_red_intermediate"]
    changed = changed_since_green()
    outside_ci = [p for p in changed if not p.startswith("results/ci/")]
    green_slot_rows = [t["canonical_slot"] for t in green["tiers"]]
    cascade = {
        "schema": SCHEMA,
        "lane": "ci-fetch-exacthead-receipts-cascade",
        "wave": "w27",
        "generator": {
            "path": rel(Path(__file__).resolve()),
            "sha256": sha256_file(Path(__file__).resolve()),
        },
        "exact_green_subject": {
            "commit": GREEN_HEAD,
            "branch": GREEN_BRANCH,
            "run_id": GREEN_RUN,
            "content_tree_sha256": CONTENT_HASH,
            "content_tree_sha256_recomputed": content_tree_sha256(GREEN_HEAD),
            "content_hash_matches": content_tree_sha256(GREEN_HEAD) == CONTENT_HASH,
        },
        "ordering_contract": {
            "step_1": "all non-results/ci content was committed and pushed at the exact green subject before validation",
            "step_2": "the hosted repro workflow ran at that exact pushed commit and both jobs completed successfully",
            "step_3": "the strict exact-closure fetch ran while local HEAD still equalled the validated commit; it verified one run, both artifact names, both zip digests, both green receipt payloads and the exact content hash before transactionally replacing stale/moved slot bytes",
            "step_4": "this preservation commit is restricted to results/ci/, the only path excluded from the receipt content hash",
            "step_5": "no validation claim is transferred to the preservation commit; any later source-moving head requires its own exact hosted validation before new slot evidence is fetched",
            "step_6": "a later hosted run of the preservation commit is distinct evidence at that commit, never a retroactive validation of it by run 48192175921; the cascade does not chase an infinite regress of receipt-preservation commits",
        },
        "cascade_state": {
            "changed_paths_since_green_subject": changed,
            "outside_results_ci_since_green_subject": outside_ci,
            "preservation_commit_restricted_to_results_ci": not outside_ci,
            "evidence_commit_is_independently_validated_here": False,
            "cascade_terminal_for_preservation_purpose": True,
            "terminal_reason": "the artifact zips and exact slot receipts are preserved without stamping the preservation commit green; successor validation is a separate obligation",
        },
        "green_slot_binding": {
            "both_slots_present": all(x["present"] for x in green_slot_rows),
            "both_slots_byte_identical_to_artifact_receipts": all(x["byte_identical_to_artifact_receipt"] for x in green_slot_rows),
            "slots": green_slot_rows,
        },
        "local_receipt_boundary": local_receipt_boundary(),
        "runs": run_rows,
        "red_run_names_made_durable": [r["run_id"] for r in red],
        "secret_shaped_scan": {
            "patterns": [p.decode() for p in SECRET_PATTERNS],
            "hits": secret_hits,
            "clean": not secret_hits,
        },
        "counts_as": {
            "exact_head_hosted_green_validation_evidence_for_758b382ee": True,
            "terminal_red_intermediate_evidence_for_8b65b8aef_and_56bc0c2b0": True,
            "evidence_for_this_preservation_commit_as_a_validation_run": False,
            "wave27_closure_evidence": False,
            "release_ordering_or_receipt_slot_transfer_evidence": False,
            "container_reproduction_evidence": False,
            "third_party_or_independent_operator_evidence": False,
            "owner_adjudication_publication_tag_or_upload_evidence": False,
        },
    }
    return cascade


def render(cascade: dict) -> str:
    rows = []
    for run in cascade["runs"]:
        for tier in run["tiers"]:
            ts = tier["receipt"]["test_summary"]
            rows.append(
                f"| {run['run_id']} | `{run['head'][:12]}` | {run['classification']} | "
                f"{run['observed']['status']}/{run['observed']['conclusion']} | {tier['tier']} | "
                f"`{tier['artifact']['stored_zip_sha256']}` | `{tier['receipt']['sha256']}` | "
                f"{ts['collected']} | {ts['passed']} | {ts['failed']} | {ts['errors']} | {ts['skipped']} |"
            )
    red_ids = ", ".join(str(x) for x in cascade["red_run_names_made_durable"])
    green_slots = cascade["green_slot_binding"]["slots"]
    slot_lines = "\n".join(
        f"| {tier} | `{row['path']}` | `{row['sha256']}` | {row['byte_identical_to_artifact_receipt']} |"
        for tier, row in zip(["extended", "full"], green_slots)
    )
    return f"""# Wave-27 exact-head hosted receipt cascade

Generated by `results/ci/w27_exacthead_receipts_cascade/exacthead_receipts_cascade.py`; do not edit by hand.

## Validation ordering

1. All content outside `results/ci/` was already committed and pushed at exact wave-27 integrated head `{GREEN_HEAD}`.
2. Hosted `repro` run `{GREEN_RUN}` then ran at that exact commit. Both jobs completed successfully.
3. The strict exact-closure fetch ran while local HEAD still equalled `{GREEN_HEAD}`. It required one completed successful run of `{WORKFLOW}`, the exact job/artifact names, matching API zip digests and downloaded zip bytes, green clean receipts for the same commit and content hash, and transactionally replaced only stale or moved slot bytes.
4. Only then was this preservation evidence committed. The preservation change is restricted to `results/ci/`, the path the receipt content hash excludes.
5. The preservation commit is **not** stamped green. It preserves exact-head evidence; it is not itself a validation run. Any later source-moving head requires its own exact validation before new receipt slots can lawfully be fetched.
6. If the pushed preservation commit later has its own hosted run, that run is distinct evidence at that distinct commit. It never retroactively makes run `48192175921` evidence about the preservation commit. The cascade intentionally stops at evidence preservation rather than chasing an infinite regress of receipt-preservation commits.

No `docs/DECISIONS.md` entry is added inside this preservation commit: that file is outside `results/ci/`, so adding it here would move the content hash whose validation this commit preserves. This cascade applies the existing exact-fetch mechanism and evidence boundary; a later integration or successor source-moving commit can record post-hoc acceptance in the decision log, and that later commit will carry its own validation obligation.

Machine state at generation/check time: `outside_results_ci_since_green_subject` is `{cascade['cascade_state']['outside_results_ci_since_green_subject']}` and `preservation_commit_restricted_to_results_ci` is `{cascade['cascade_state']['preservation_commit_restricted_to_results_ci']}`.

Local-slot boundary: `results/ci/validation_receipt.json` remains prior local evidence at commit `{cascade['local_receipt_boundary'].get('commit')}` with content hash `{cascade['local_receipt_boundary'].get('content_tree_sha256')}`; `content_matches_green_subject` is `{cascade['local_receipt_boundary'].get('content_matches_green_subject')}` and `byte_identical_to_wave16_archive` is `{cascade['local_receipt_boundary'].get('byte_identical_to_wave16_archive')}`. It was not overwritten because copying a hosted artifact into the local slot is fabrication; only a real fresh local full-tier validation at a lawful closure entry may write it. Consequently the D175 final-head tier refuses the mixed-commit slot set instead of pretending a focused suite is sufficient.

## Exact green subject

- commit: `{GREEN_HEAD}`
- content tree hash excluding `results/ci/`: `{CONTENT_HASH}`
- recomputed content hash matches: `{cascade['exact_green_subject']['content_hash_matches']}`
- green hosted run: `{GREEN_RUN}`

Canonical hosted receipt slots installed by the strict fetch:

| tier | canonical slot | receipt SHA-256 | byte-identical to artifact receipt |
|---|---|---|---|
{slot_lines}

## Hosted evidence made durable

Red intermediate runs {red_ids} and green run `{GREEN_RUN}` are named here with their stored artifact zips. The zips are byte-for-byte GitHub artifact downloads; their API digests match the stored zip SHA-256 values in `CASCADE.json`. API JSON metadata is privacy-normalized for mailbox-shaped strings before storage; the zips are the byte-preservation evidence. The green receipt bytes are not duplicated as loose JSON in this directory because the two canonical slot files are the receipt-byte copies; duplicating them here would make the slot provenance gate read the slots as moved evidence.

| run | head | classification | run status/conclusion | tier | zip SHA-256 | receipt SHA-256 | collected | passed | failed | errors | skipped |
|---|---|---|---|---|---|---|---:|---:|---:|---:|---:|
{chr(10).join(rows)}

## Boundary

This is exact-head hosted validation evidence for `{GREEN_HEAD}` and terminal-red intermediate evidence for `8b65b8aefdb464fdc5a67b14a90f276346dd94b1` and `56bc0c2b0ab40c7c53351c6ce105836289689142`. It is not validation of the preservation commit as a run, not wave-27 closure, not release ordering or receipt-slot transfer evidence, not container reproduction, not third-party or independent-operator evidence, and not owner adjudication, publication, tag or upload evidence. Red evidence remains red. No external report was edited in place.
"""


def write() -> int:
    cascade = build()
    write_bytes_atomic(CASCADE, json_bytes(cascade))
    write_bytes_atomic(README, render(cascade).encode())
    print("wrote CASCADE.json and README.md")
    return 0


def problems(cascade: dict) -> list[str]:
    out = []
    if not cascade["exact_green_subject"]["content_hash_matches"]:
        out.append("green-subject content hash does not recompute")
    if not cascade["cascade_state"]["preservation_commit_restricted_to_results_ci"]:
        out.append("a path outside results/ci changed since the green subject: " +
                   ", ".join(cascade["cascade_state"]["outside_results_ci_since_green_subject"][:5]))
    if not cascade["green_slot_binding"]["both_slots_present"]:
        out.append("one canonical hosted receipt slot is absent")
    if not cascade["green_slot_binding"]["both_slots_byte_identical_to_artifact_receipts"]:
        out.append("one canonical slot is not byte-identical to its artifact receipt")
    if not cascade["secret_shaped_scan"]["clean"]:
        out.append("a secret-shaped string appears inside a stored artifact")
    if cascade["red_run_names_made_durable"] != [48163460750, 48176237659]:
        out.append("the two red intermediate runs are not both named")
    for run in cascade["runs"]:
        if not run["head_matches_spec"]:
            out.append(f"run {run['run_id']} head mismatch")
        if not run["workflow_matches"]:
            out.append(f"run {run['run_id']} workflow mismatch")
        if not run["terminal"]:
            out.append(f"run {run['run_id']} is not terminal")
        for tier in run["tiers"]:
            art = tier["artifact"]
            rec = tier["receipt"]
            if not art["digest_matches_stored_zip"]:
                out.append(f"run {run['run_id']} {tier['tier']} zip digest mismatch")
            if art["size_in_bytes_api"] != art["size_in_bytes_stored"]:
                out.append(f"run {run['run_id']} {tier['tier']} zip size mismatch")
            if not rec["commit_matches_run_head"]:
                out.append(f"run {run['run_id']} {tier['tier']} receipt commit mismatch")
            if not rec["tier_matches_artifact_tier"]:
                out.append(f"run {run['run_id']} {tier['tier']} receipt tier mismatch")
            if run["classification"] == "terminal_green_exact_wave27_integrated_head":
                if run["observed"]["conclusion"] != "success" or not rec["all_steps_passed"]:
                    out.append(f"green run {run['run_id']} {tier['tier']} is not green")
            elif run["observed"]["conclusion"] != "failure" or rec["all_steps_passed"]:
                out.append(f"red run {run['run_id']} {tier['tier']} is not terminal red evidence")
    return out


def check() -> int:
    cascade = build()
    expected_cascade = json_bytes(cascade)
    expected_readme = render(cascade).encode()
    bad = []
    if not CASCADE.is_file() or CASCADE.read_bytes() != expected_cascade:
        bad.append("CASCADE.json is absent or stale")
    if not README.is_file() or README.read_bytes() != expected_readme:
        bad.append("README.md is absent or stale")
    bad += problems(cascade)
    if bad:
        for p in bad:
            print("exacthead cascade check:", p)
        return 1
    print("exacthead cascade check: ok")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in [("collect", collect), ("write", write), ("check", check)]:
        p = sub.add_parser(name)
        p.set_defaults(fn=fn)
    a = ap.parse_args()
    return a.fn()


if __name__ == "__main__":
    sys.exit(main())
