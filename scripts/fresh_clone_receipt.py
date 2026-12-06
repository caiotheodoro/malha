"""One command from a commit to a validation receipt written in a fresh clone.

`scripts/ci_validate.py run` writes a receipt about the tree it is run in, and
that tree has whatever the machine left there: an environment synced earlier,
a `.tools/` directory, ignored directories earlier commands made. The verifier
of the wave-4 head found two things this hides. `make overlay-check` failed in
a clone that had no `results/generated/`, and the local test run was green only
as the union of two invocations, because the machine's shared temporary
directory filled up during the first.

    uv run python scripts/fresh_clone_receipt.py run [--ref HEAD] [--tier full]
        [--frozen-base <ref>] [--workdir <dir>] [--install] [--keep]
    uv run python scripts/fresh_clone_receipt.py check
    uv run python scripts/fresh_clone_receipt.py harvest [--parent <dir>] [--harvest-to <dir>]

`run` clones the commit with its full history into an empty directory, with no
file of the working tree, no `.venv` and no `.tools`; runs
`scripts/bootstrap.sh --with-tesseract` there; then runs the tier of
`scripts/ci_validate.py` there once, with every step's temporary files in a
directory of this run. It never reruns a step and never merges two runs. The
receipt is the file `ci_validate.py` wrote in the clone, copied byte for byte;
beside it goes a record of the invocation (this script's own steps, the refs
fetched, the hash of the receipt).

Each outer run holds a machine-wide fresh-validation flock (or the file named
by `MALHA_FRESH_VALIDATION_LOCK`), a source-repository flock and its own
process-lifetime `run.lock`, and appends fsynced JSONL progress rows before
and after the clone and each step. A directory with no terminal `run_finished`
row and a free lock is interrupted evidence, never a partial pass. `harvest` scans those durable
run directories, labels active, completed, interrupted and malformed states,
and copies a finished inner validation receipt only into an explicitly marked
harvest directory. It never installs or counts harvested evidence.

`--install` copies both under `results/ci/` when the clone's contents equal
HEAD outside `results/ci/`, which is what `scripts/ci_validate.py check` asks
of a receipt, and only when the source checkout's HEAD, committed-content hash
and dirty-status hash are the same after the run as before it. Without it they
go to `results/generated/fresh_receipt/`.

`check` holds the committed record against the committed receipt: same bytes,
same commit, one invocation, bootstrap exit 0. Whether the receipt is green
and about HEAD stays `ci_validate.py check`'s question.

Without `--frozen-base` the clone's frozen gate uses its own committed list of bases
(`results/provenance/frozen_bases.json`, D111), all of them in the history fetched; a
commit from before that list is given the snapshot ref it used then.

Nothing here relaxes a gate: the steps are `ci_validate.py`'s, a missing tool
is a step that did not pass, and the exit code is the receipt's.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CI_DIR = "results/ci"
RECEIPT = f"{CI_DIR}/validation_receipt.json"
RECORD = f"{CI_DIR}/fresh_clone_run.json"
SCRATCH_OUT = "results/generated/fresh_receipt"
# None: the clone's own results/provenance/frozen_bases.json (D111). Every commit it lists
# is an ancestor of the commit being validated, so the fetch of that commit brings them
DEFAULT_FROZEN_BASE = None
# what a commit from before D111 is given: its ci_validate.py needs one ref
LEGACY_FROZEN_BASE = "origin/v22-exploratory-snapshot"
# what the caller's shell must not hand to the clone: its environment, its tool choices
SCRUBBED_ENV = ("VIRTUAL_ENV", "MALHA_TESSERACT_CMD", "UV_PROJECT_ENVIRONMENT", "PYTHONPATH")
# thread settings the caller chose are passed on and written down: on a machine shared
# with other jobs, Tesseract's OpenMP threads contend and one page can take minutes
RECORDED_ENV = ("OMP_THREAD_LIMIT", "OMP_NUM_THREADS")
CLONE_METHOD = ("git init in an empty directory, then a fetch of the commit with its full "
                "history, of the frozen base and of the tags from the object store of the "
                "source repository; no working-tree file, .venv or .tools is inherited")
RUN_MANIFEST = "run.json"
RUN_EVENTS = "events.jsonl"
RUN_LOCK = "run.lock"
RUN_PREFIX = "malha-fresh-receipt-"


def _ci():
    spec = importlib.util.spec_from_file_location("_malha_ci_validate", ROOT / "scripts/ci_validate.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def git(*args: str, cwd: Path = ROOT, check: bool = True) -> str:
    p = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=False)
    if check and p.returncode != 0:
        raise SystemExit(f"git {' '.join(args)}: {p.stderr.strip()}")
    return p.stdout.strip()


def utc() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def clean_env(tmpdir: Path) -> dict:
    env = {k: v for k, v in os.environ.items() if k not in SCRUBBED_ENV}
    env["TMPDIR"] = str(tmpdir)
    return env


def step(name: str, cmd: list[str], cwd: Path, env: dict, log: Path,
         journal=None) -> dict:
    print(f"== {name}: {' '.join(cmd)}", flush=True)
    shown = " ".join(cmd).replace(str(log.parent), "<run>")
    if journal is not None:
        journal.event("step_started", step=name, command=shown)
    t0 = time.monotonic()
    with log.open("wb") as fh:
        rc = subprocess.run(cmd, cwd=cwd, env=env, stdout=fh, stderr=subprocess.STDOUT,
                            check=False).returncode
    # the record is committed: the run's directory is named, not located
    rec = {"step": name, "command": shown, "exit_code": rc,
           "seconds": round(time.monotonic() - t0)}
    if journal is not None:
        journal.event("step_finished", step=name, exit_code=rc, seconds=rec["seconds"])
    print(f"   exit {rc}, {rec['seconds']}s", flush=True)
    return rec


def make_clone(clone: Path, sha: str, base_sha: str | None, branch: str | None,
               source: Path = ROOT) -> None:
    """Full history of `sha`, the frozen base and the tags; nothing else."""
    src = "file://" + git("rev-parse", "--path-format=absolute", "--git-common-dir", cwd=source)
    # a commit that is no ref's tip can only be asked for by id if the serving side allows it
    serve = "git -c uploadpack.allowAnySHA1InWant=true upload-pack"
    git("init", "-q", str(clone))
    wanted = [sha] + ([base_sha] if base_sha and base_sha != sha else [])
    git("-c", "protocol.file.allow=always", "fetch", "-q", "--upload-pack", serve, src,
        *wanted, "refs/tags/*:refs/tags/*", cwd=clone)
    if branch:
        git("checkout", "-q", "-b", branch, sha, cwd=clone)
    else:
        git("checkout", "-q", "--detach", sha, cwd=clone)


def test_counts(receipt: dict) -> dict | None:
    t = next((s.get("tests") for s in receipt.get("steps", []) if s["step"] == "test"), None)
    if not t:
        return None
    return {"collected": t["collected"], "passed": t["passed"], "failed": len(t["failed"]),
            "errors": len(t["errors"]), "skipped": len(t["skipped"])}


def build_record(*, sha: str, tier: str, base_ref: str, base_sha: str | None, steps: list[dict],
                 receipt_bytes: bytes | None, started: str, finished: str,
                 tracked_files: int, clean_after_checkout: bool, tmp_private: bool,
                 run_control: dict | None = None, source_tree: dict | None = None) -> dict:
    receipt = json.loads(receipt_bytes) if receipt_bytes else None
    out = {
        "what": "one invocation of scripts/fresh_clone_receipt.py: fresh clone, bootstrap, "
                "one run of scripts/ci_validate.py; the receipt is the file that run wrote",
        "commit": sha,
        "tier": tier,
        # no base passed: the run used the clone's committed list, and the receipt names it
        "frozen_base": ({"ref": base_ref, "commit": base_sha} if base_ref
                        else (receipt or {}).get("frozen_base")),
        "clone": {"method": CLONE_METHOD, "tracked_files": tracked_files,
                  "clean_after_checkout": clean_after_checkout,
                  "environment_variables_removed": list(SCRUBBED_ENV)},
        "thread_settings_from_caller": {k: os.environ[k] for k in RECORDED_ENV
                                        if k in os.environ},
        "temporary_files": ("a directory of this run, beside the clone" if tmp_private
                            else "the caller's temporary directory"),
        "validation_invocations": sum(1 for s in steps if s["step"] == "ci_validate"),
        "steps": steps,
        "started_utc": started,
        "finished_utc": finished,
        "receipt_written": receipt is not None,
        "receipt_sha256": hashlib.sha256(receipt_bytes).hexdigest() if receipt_bytes else None,
        "receipt_content_tree_sha256": receipt.get("content_tree_sha256") if receipt else None,
        "receipt_all_steps_passed": bool(receipt and receipt.get("all_steps_passed")),
        "receipt_steps_not_passed": receipt.get("steps_not_passed") if receipt else None,
        "receipt_tests": test_counts(receipt) if receipt else None,
    }
    if receipt and receipt.get("validation_run_id"):
        out["receipt_validation_run_id"] = receipt["validation_run_id"]
    if run_control is not None:
        out["run_control"] = run_control
    if source_tree is not None:
        out["source_tree"] = source_tree
    return out


def source_state() -> dict:
    """HEAD, committed-content hash and a privacy-preserving hash of the dirty status."""
    ci = _ci()
    status = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"],
                            cwd=ROOT, capture_output=True, text=True, check=True).stdout
    dirty = ci.porcelain_outside_ci(status)
    all_dirty = [ln for ln in status.splitlines() if ln.strip()]
    return {"head": git("rev-parse", "HEAD"),
            "content_tree_sha256": ci.content_tree_sha256("HEAD"),
            "dirty_outside_results_ci_count": len(dirty),
            "dirty_status_sha256": hashlib.sha256("\n".join(dirty).encode()).hexdigest(),
            # results/ci is outside the validation content hash, but a concurrent write
            # there is still a collision with installing this run's receipt, so the
            # mutation detector hashes the whole status while keeping path names out
            "dirty_status_all_count": len(all_dirty),
            "dirty_status_all_sha256": hashlib.sha256("\n".join(all_dirty).encode()).hexdigest()}


def source_changes(before: dict, after: dict) -> dict:
    out = {"head_changed": before.get("head") != after.get("head"),
           "content_changed": before.get("content_tree_sha256") != after.get("content_tree_sha256"),
           "dirty_status_changed": ((before.get("dirty_status_all_count"),
                                      before.get("dirty_status_all_sha256"),
                                      before.get("dirty_outside_results_ci_count"),
                                      before.get("dirty_status_sha256")) !=
                                     (after.get("dirty_status_all_count"),
                                      after.get("dirty_status_all_sha256"),
                                      after.get("dirty_outside_results_ci_count"),
                                      after.get("dirty_status_sha256")))}
    out["changed_during_run"] = any(out.values())
    return out


def source_tree_record(before: dict, after: dict) -> dict:
    return {"before": before, "after": after, **source_changes(before, after)}


def install_allowed(requested: bool, current: bool, source_tree: dict) -> bool:
    """Installation is a property of the unchanged source checkout, not of a green receipt alone."""
    return bool(requested and current and not source_tree.get("changed_during_run", True))


def validation_outcome(record: dict, receipt_bytes: bytes | None, source_changed: bool) -> str:
    if receipt_bytes is None:
        base = "incomplete_no_receipt"
    elif record_problems(record, receipt_bytes):
        base = "inconsistent_record"
    elif not record["receipt_all_steps_passed"]:
        base = "red_receipt"
    else:
        base = "green_receipt"
    return base + ("_source_moved" if source_changed else "")


def record_problems(record: dict, receipt_bytes: bytes) -> list[str]:
    """Why a record is not the account of how this receipt was written."""
    problems = []
    receipt = json.loads(receipt_bytes)
    if record.get("receipt_sha256") != hashlib.sha256(receipt_bytes).hexdigest():
        problems.append("the record names a receipt with other bytes")
    if record.get("commit") != receipt.get("commit"):
        problems.append("the record and the receipt name different commits")
    if record.get("tier") != receipt.get("tier"):
        problems.append("the record and the receipt name different tiers")
    if (record.get("receipt_validation_run_id") != receipt.get("validation_run_id")
            and (record.get("receipt_validation_run_id") is not None
                 or receipt.get("validation_run_id") is not None)):
        problems.append("the record and the receipt name different validation run ids")
    if record.get("validation_invocations") != 1:
        problems.append(f"{record.get('validation_invocations')} validation invocations, not one")
    names = [s.get("step") for s in record.get("steps", [])]
    if names != ["bootstrap", "ci_validate"]:
        problems.append(f"steps are {names}, not bootstrap then ci_validate")
    boot = next((s for s in record.get("steps", []) if s.get("step") == "bootstrap"), None)
    if not boot or boot.get("exit_code") != 0:
        problems.append("bootstrap did not exit 0 in the clone")
    if not record.get("clone", {}).get("clean_after_checkout"):
        problems.append("the clone was not clean after checkout")
    if record.get("receipt_all_steps_passed") != bool(receipt.get("all_steps_passed")):
        problems.append("the record and the receipt disagree on all_steps_passed")
    tree = record.get("source_tree")
    if tree is not None:
        want = source_changes(tree.get("before", {}), tree.get("after", {}))
        for key, value in want.items():
            if tree.get(key) != value:
                problems.append(f"the record misstates source_tree.{key}")
    return problems


# ------------------------------------------------------------- durable run scanning
def lock_held(path: Path) -> bool:
    """Is the flock of `path` currently held? The probe does not write the file."""
    if not path.exists():
        return False
    with path.open("a+b") as fh:
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    return False


def read_jsonl(path: Path) -> tuple[list[dict], int]:
    rows, malformed = [], 0
    if not path.is_file():
        return rows, malformed
    for line in path.read_text(errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except ValueError:
            malformed += 1
    return rows, malformed


def display_path(path: Path) -> str:
    return str(path).replace(str(Path.home()), "<home>")


def inner_validation_complete(clone: Path) -> bool:
    for journal in sorted(clone.glob("results/generated/ci/logs/validation_run_*.jsonl")):
        rows, _malformed = read_jsonl(journal)
        if any(r.get("event") == "validation_finished" for r in rows):
            return True
    return False


def scan_run(work: Path) -> dict:
    """Classify one durable run directory without trusting its process to be alive."""
    work = Path(work)
    manifest = {}
    if (work / RUN_MANIFEST).is_file():
        try:
            manifest = json.loads((work / RUN_MANIFEST).read_text())
        except ValueError:
            manifest = {"manifest_malformed": True}
    else:
        return {"directory": display_path(work), "classification": "not_a_fresh_validation_run"}
    events, malformed = read_jsonl(work / RUN_EVENTS)
    terminal = next((r for r in reversed(events)
                     if r.get("event") in ("run_finished", "run_interrupted", "run_error")), None)
    held = lock_held(work / RUN_LOCK)
    ci_finished = any(r.get("event") == "step_finished" and r.get("step") == "ci_validate"
                      for r in events)
    if terminal is None:
        classification = "active" if held else "interrupted_no_terminal_event"
    elif terminal["event"] == "run_finished":
        classification = "completed_" + terminal.get("outcome", "unknown")
    elif terminal["event"] == "run_interrupted":
        classification = "interrupted_marked"
    else:
        classification = "error_marked"
    clone = work / "malha"
    receipt_path = clone / "results/generated/ci/validation_receipt.json"
    receipt = {"present": receipt_path.is_file(), "complete_for_harvest": False}
    if receipt_path.is_file():
        data = receipt_path.read_bytes()
        try:
            parsed = json.loads(data)
        except ValueError:
            parsed = None
        receipt.update(sha256=hashlib.sha256(data).hexdigest(), parses=parsed is not None)
        if parsed is not None:
            receipt.update(commit=parsed.get("commit"), tier=parsed.get("tier"),
                           validation_run_id=parsed.get("validation_run_id"),
                           all_steps_passed=parsed.get("all_steps_passed"))
            receipt["complete_for_harvest"] = ci_finished or inner_validation_complete(clone)
    last = events[-1] if events else {}
    return {"directory": display_path(work), "directory_name": work.name,
            "run_id": manifest.get("run_id"), "commit": manifest.get("commit"),
            "tier": manifest.get("tier"), "pid": manifest.get("pid"),
            "classification": classification, "run_lock_held": held,
            "terminal_event": terminal, "last_event": last.get("event"),
            "last_step": last.get("step"), "ci_validate_step_finished": ci_finished,
            "journal_malformed_rows": malformed, "receipt": receipt,
            "events": len(events)}


def atomic_copy(src: Path, dst: Path) -> None:
    ci = _ci()
    ci.write_bytes_atomic(dst, src.read_bytes())


def harvest_run(row: dict, work: Path, dest_root: Path) -> dict | None:
    """Copy the finished inner-validation evidence of an inactive run, labelled as harvest."""
    if row["classification"] == "active" or not row["receipt"].get("complete_for_harvest"):
        return None
    ci = _ci()
    work = Path(work)
    run_id = row.get("run_id") or work.name
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in run_id)
    dest = dest_root / safe
    dest.mkdir(parents=True, exist_ok=True)
    clone = work / "malha"
    copies = []
    for src, name in [(work / RUN_MANIFEST, RUN_MANIFEST), (work / RUN_EVENTS, RUN_EVENTS),
                      (work / "bootstrap.log", "bootstrap.log"),
                      (work / "ci_validate.log", "ci_validate.log"),
                      (clone / "results/generated/ci/validation_receipt.json", "validation_receipt.json")]:
        if src.is_file():
            atomic_copy(src, dest / name)
            copies.append(name)
    for src in sorted(clone.glob("results/generated/ci/logs/validation_run_*.jsonl")):
        atomic_copy(src, dest / src.name)
        copies.append(src.name)
    note = {"schema": "malha-fresh-validation-harvested-run/1", "harvested_utc": utc(),
            "classification": row["classification"],
            "boundary": ("the inner ci_validate process finished and its receipt is copied byte for byte; "
                         "the outer fresh-clone run did not finish installing it, so this is harvest "
                         "evidence, never a results/ci validation receipt"),
            "run_id": row.get("run_id"), "commit": row.get("commit"), "tier": row.get("tier"),
            "receipt_sha256": row["receipt"].get("sha256"), "copies": copies}
    ci.write_bytes_atomic(dest / "HARVEST.json", (json.dumps(note, indent=1) + "\n").encode())
    return {"directory": display_path(dest), "copies": copies,
            "receipt_sha256": row["receipt"].get("sha256")}


def candidate_run_dirs(parent: Path) -> list[Path]:
    parent = Path(parent)
    if (parent / RUN_MANIFEST).is_file():
        return [parent]
    if not parent.is_dir():
        return []
    return sorted(p for p in parent.iterdir() if p.is_dir() and p.name.startswith(RUN_PREFIX))


def cmd_harvest(a: argparse.Namespace) -> int:
    rows, harvested = [], []
    for parent in a.parent:
        for work in candidate_run_dirs(Path(parent)):
            row = scan_run(work)
            if row["classification"] == "not_a_fresh_validation_run":
                continue
            if a.harvest_to:
                got = harvest_run(row, work, Path(a.harvest_to))
                if got:
                    row["harvested"] = got
                    harvested.append(got)
            rows.append(row)
    counts = {}
    for row in rows:
        counts[row["classification"]] = counts.get(row["classification"], 0) + 1
    report = {"schema": "malha-fresh-validation-harvest/1", "generated_utc": utc(),
              "scan_parents": [display_path(Path(p)) for p in a.parent],
              "counts": counts, "runs": rows, "harvested": harvested,
              "boundary": ("active runs are never harvested; a complete receipt copied here is labelled "
                           "harvest evidence and is not installed or counted as a validation receipt")}
    text = json.dumps(report, indent=1) + "\n"
    if a.out:
        ci = _ci()
        out = Path(a.out)
        ci.write_bytes_atomic(out, text.encode())
        print(f"wrote {display_path(out)}")
    print(text, end="")
    return 0


def shared_fresh_lock_path() -> Path:
    """The machine-wide fresh-validation lock; override for tests or operating policy."""
    return Path(os.environ.get("MALHA_FRESH_VALIDATION_LOCK", "/tmp/malha-fresh-validation.lock"))


def run_control_record(run_id: str) -> dict:
    return {"run_id": run_id,
            "progress_journal": ("events.jsonl in the run directory: one fsynced JSON row before "
                                 "and after the clone and each outer step"),
            "serialization": ("exclusive process-lifetime flocks on the machine-wide fresh-validation "
                              "lock, fresh_clone_receipt.lock in the source git directory and run.lock "
                              "in the run directory"),
            "interruption_rule": ("a run directory whose run.lock is free and whose journal has no "
                                  "run_finished row is interrupted, never a validation pass"),
            "source_mutation_rule": ("--install is refused when the source HEAD, committed-content hash "
                                     "or dirty-status hash changed during the run")}


def cmd_run_locked(a: argparse.Namespace, ci) -> int:
    sha = git("rev-parse", f"{a.ref}^{{commit}}")
    has_record = subprocess.run(["git", "cat-file", "-e", f"{sha}:scripts/frozen_base.py"],
                                cwd=ROOT, capture_output=True, check=False).returncode == 0
    base_ref = a.frozen_base or (None if has_record else LEGACY_FROZEN_BASE)
    base_sha = (git("rev-parse", "--verify", "-q", f"{base_ref}^{{commit}}", check=False) or None
                if base_ref else None)
    head = git("rev-parse", "HEAD")
    branch = git("rev-parse", "--abbrev-ref", "HEAD") if sha == head else None
    if branch == "HEAD":
        branch = None
    before = source_state()
    parent = Path(a.workdir).resolve() if a.workdir else (ROOT / SCRATCH_OUT / "runs").resolve()
    parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=RUN_PREFIX, dir=parent))
    clone, tmpdir = work / "malha", work / "tmp"
    tmpdir.mkdir()
    run_id = f"fresh-{os.getpid()}-{uuid.uuid4().hex[:12]}"
    journal = ci.JsonlJournal(work / RUN_EVENTS, run_id)
    run_lock = ci.ProcessLock(work / RUN_LOCK, "scripts/fresh_clone_receipt.py run")
    run_lock.acquire()
    started = utc()
    manifest = {"schema": "malha-fresh-validation-run/1", "run_id": run_id, "pid": os.getpid(),
                "ref": a.ref, "commit": sha, "tier": a.tier, "install_requested": bool(a.install),
                "frozen_base_ref": base_ref, "frozen_base_commit": base_sha, "started_utc": started,
                "source_before": before,
                "layout": {"clone": "malha", "temporary": "tmp", "events": RUN_EVENTS,
                           "lock": RUN_LOCK}}
    ci.write_bytes_atomic(work / RUN_MANIFEST, (json.dumps(manifest, indent=1) + "\n").encode())
    journal.event("run_started", ref=a.ref, commit=sha, tier=a.tier,
                  install_requested=bool(a.install), source_before=before)
    try:
        print(f"fresh clone of {sha} in {clone}", flush=True)
        journal.event("clone_started")
        make_clone(clone, sha, base_sha, branch)
        tracked = len(git("ls-files", cwd=clone).splitlines())
        clean = git("status", "--porcelain", "--untracked-files=all", cwd=clone) == ""
        journal.event("clone_finished", tracked_files=tracked, clean_after_checkout=clean)
        env = clean_env(tmpdir)
        steps = [step("bootstrap", ["bash", "scripts/bootstrap.sh", "--with-tesseract"], clone, env,
                      work / "bootstrap.log", journal=journal)]
        rel = "results/generated/ci/validation_receipt.json"
        if steps[0]["exit_code"] == 0:
            cmd = ["uv", "run", "python", "scripts/ci_validate.py", "run", "--tier", a.tier,
                   "--out", rel, "--logdir", "results/generated/ci/logs"]
            if base_ref:
                cmd += ["--frozen-base", base_sha or base_ref]
            # an older commit's ci_validate.py has no --tmpdir; TMPDIR in the environment covers it
            if "--tmpdir" in (clone / "scripts/ci_validate.py").read_text():
                cmd += ["--tmpdir", str(tmpdir)]
            steps.append(step("ci_validate", cmd, clone, env, work / "ci_validate.log",
                              journal=journal))
        receipt_bytes = (clone / rel).read_bytes() if (clone / rel).is_file() else None
        after = source_state()
        tree = source_tree_record(before, after)
        journal.event("source_state_after", **{k: tree[k] for k in
                                               ("head_changed", "content_changed",
                                                "dirty_status_changed", "changed_during_run")})
        finished = utc()
        record = build_record(sha=sha, tier=a.tier, base_ref=base_ref, base_sha=base_sha,
                              steps=steps, receipt_bytes=receipt_bytes, started=started,
                              finished=finished, tracked_files=tracked, clean_after_checkout=clean,
                              tmp_private=True, run_control=run_control_record(run_id),
                              source_tree=tree)
        outcome = validation_outcome(record, receipt_bytes, tree["changed_during_run"])
        current = (receipt_bytes is not None and json.loads(receipt_bytes)["content_tree_sha256"]
                   == ci.content_tree_sha256("HEAD"))
        stable = not tree["changed_during_run"]
        install = install_allowed(a.install, current, tree)
        if a.install and not current:
            print(f"not installed under {CI_DIR}/: no receipt, or its tree is not HEAD's", flush=True)
        if a.install and current and not stable:
            print(f"not installed under {CI_DIR}/: the source tree moved while validation ran", flush=True)
        out_receipt = ROOT / (RECEIPT if install else f"{SCRATCH_OUT}/validation_receipt.json")
        out_record = ROOT / (RECORD if install else f"{SCRATCH_OUT}/fresh_clone_run.json")
        out_record.parent.mkdir(parents=True, exist_ok=True)
        if receipt_bytes is not None:
            ci.write_bytes_atomic(out_receipt, receipt_bytes)
            print(f"wrote {out_receipt.relative_to(ROOT)}")
        ci.write_bytes_atomic(out_record, (json.dumps(record, indent=1) + "\n").encode())
        print(f"wrote {out_record.relative_to(ROOT)}")
        print(json.dumps({k: record[k] for k in ("commit", "tier", "receipt_all_steps_passed",
                                                 "receipt_steps_not_passed", "receipt_tests")}))
        consistent = not record_problems(record, receipt_bytes) if receipt_bytes is not None else False
        ok = record["receipt_all_steps_passed"] and consistent and (not a.install or install)
        journal.event("outputs_written", installed=install, outcome=outcome,
                      consistent=consistent, receipt_written=record["receipt_written"])
        journal.event("run_finished", outcome=outcome, installed=install,
                      source_changed_during_run=tree["changed_during_run"],
                      receipt_all_steps_passed=record["receipt_all_steps_passed"])
        if ok and not a.keep:
            # the multi-gigabyte clone and its temporary files go; the small manifest,
            # journal and step logs stay, so even a successful run is distinguishable
            shutil.rmtree(clone, ignore_errors=True)
            shutil.rmtree(tmpdir, ignore_errors=True)
            print(f"heavy clone removed; manifest, journal and logs kept in {work}", flush=True)
        else:
            print(f"clone, logs and temporary files kept in {work}", flush=True)
        return 0 if ok else 1
    except BaseException as exc:
        journal.event("run_interrupted" if isinstance(exc, KeyboardInterrupt) else "run_error",
                      error_type=type(exc).__name__)
        raise
    finally:
        run_lock.release()


def cmd_run(a: argparse.Namespace) -> int:
    ci = _ci()
    shared = ci.ProcessLock(shared_fresh_lock_path(), "machine-wide fresh validation")
    if not shared.acquire():
        print(f"fresh-clone receipt: LOCKED ({shared.path} is held by another fresh validation)")
        return 3
    try:
        common = Path(git("rev-parse", "--path-format=absolute", "--git-common-dir"))
        lock = ci.ProcessLock(common / "fresh_clone_receipt.lock", "scripts/fresh_clone_receipt.py run")
        if not lock.acquire():
            print(f"fresh-clone receipt: LOCKED ({lock.path} is held by another fresh validation)")
            return 3
        try:
            return cmd_run_locked(a, ci)
        finally:
            lock.release()
    finally:
        shared.release()


def cmd_check(a: argparse.Namespace) -> int:
    rp, cp = ROOT / a.receipt, ROOT / a.record
    if not rp.is_file() or not cp.is_file():
        print(f"fresh-clone receipt: MISSING ({a.receipt} or {a.record})")
        return 1
    problems = record_problems(json.loads(cp.read_text()), rp.read_bytes())
    if problems:
        print(f"fresh-clone receipt: NOT CONSISTENT ({a.record})")
        for line in problems:
            print(f"  - {line}")
        return 1
    r = json.loads(cp.read_text())
    print(f"fresh-clone receipt: ok ({a.receipt} is the file one {r['tier']}-tier run wrote in a "
          f"fresh clone of {r['commit'][:12]}; whether it is green and current: make ci-receipt-check)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--ref", default="HEAD")
    r.add_argument("--tier", choices=("validate", "repro", "extended", "full"), default="full")
    r.add_argument("--frozen-base", default=DEFAULT_FROZEN_BASE,
                   help="one more base, on top of the committed list (default: the list alone)")
    r.add_argument("--workdir", default=None,
                   help="parent of the run's durable directory "
                        f"(default: {SCRATCH_OUT}/runs, ignored by git); the clone with its "
                        "history, its environment and Tesseract go there")
    r.add_argument("--install", action="store_true",
                   help=f"write under {CI_DIR}/ when the clone's contents equal HEAD's")
    r.add_argument("--keep", action="store_true", help="keep the clone after a green run")
    r.set_defaults(fn=cmd_run)
    c = sub.add_parser("check")
    c.add_argument("--receipt", default=RECEIPT)
    c.add_argument("--record", default=RECORD)
    c.set_defaults(fn=cmd_check)
    h = sub.add_parser("harvest")
    h.add_argument("--parent", action="append",
                   default=None,
                   help="a run directory or a parent of run directories; repeatable "
                        f"(default: {SCRATCH_OUT}/runs)")
    h.add_argument("--harvest-to", default=None,
                   help="copy finished inner-validation evidence of inactive runs here, "
                        "labelled as harvest evidence")
    h.add_argument("--out", default=None, help="write the scan report here as well as stdout")
    h.set_defaults(fn=cmd_harvest)
    a = ap.parse_args()
    if a.cmd == "harvest" and a.parent is None:
        a.parent = [str(ROOT / SCRATCH_OUT / "runs")]
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
