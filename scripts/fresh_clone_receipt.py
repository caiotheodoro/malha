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

`run` clones the commit with its full history into an empty directory, with no
file of the working tree, no `.venv` and no `.tools`; runs
`scripts/bootstrap.sh --with-tesseract` there; then runs the tier of
`scripts/ci_validate.py` there once, with every step's temporary files in a
directory of this run. It never reruns a step and never merges two runs. The
receipt is the file `ci_validate.py` wrote in the clone, copied byte for byte;
beside it goes a record of the invocation (this script's own steps, the refs
fetched, the hash of the receipt).

`--install` copies both under `results/ci/` when the clone's contents equal
HEAD outside `results/ci/`, which is what `scripts/ci_validate.py check` asks
of a receipt. Without it they go to `results/generated/fresh_receipt/`.

`check` holds the committed record against the committed receipt: same bytes,
same commit, one invocation, bootstrap exit 0. Whether the receipt is green
and about HEAD stays `ci_validate.py check`'s question.

Without `--frozen-base` the clone's frozen gate uses its own committed list of bases
(`results/provenance/frozen_bases.json`, D110), all of them in the history fetched; a
commit from before that list is given the snapshot ref it used then.

Nothing here relaxes a gate: the steps are `ci_validate.py`'s, a missing tool
is a step that did not pass, and the exit code is the receipt's.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CI_DIR = "results/ci"
RECEIPT = f"{CI_DIR}/validation_receipt.json"
RECORD = f"{CI_DIR}/fresh_clone_run.json"
SCRATCH_OUT = "results/generated/fresh_receipt"
# None: the clone's own results/provenance/frozen_bases.json (D110). Every commit it lists
# is an ancestor of the commit being validated, so the fetch of that commit brings them
DEFAULT_FROZEN_BASE = None
# what a commit from before D110 is given: its ci_validate.py needs one ref
LEGACY_FROZEN_BASE = "origin/v22-exploratory-snapshot"
# what the caller's shell must not hand to the clone: its environment, its tool choices
SCRUBBED_ENV = ("VIRTUAL_ENV", "MALHA_TESSERACT_CMD", "UV_PROJECT_ENVIRONMENT", "PYTHONPATH")
# thread settings the caller chose are passed on and written down: on a machine shared
# with other jobs, Tesseract's OpenMP threads contend and one page can take minutes
RECORDED_ENV = ("OMP_THREAD_LIMIT", "OMP_NUM_THREADS")
CLONE_METHOD = ("git init in an empty directory, then a fetch of the commit with its full "
                "history, of the frozen base and of the tags from the object store of the "
                "source repository; no working-tree file, .venv or .tools is inherited")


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


def step(name: str, cmd: list[str], cwd: Path, env: dict, log: Path) -> dict:
    print(f"== {name}: {' '.join(cmd)}", flush=True)
    t0 = time.monotonic()
    with log.open("wb") as fh:
        rc = subprocess.run(cmd, cwd=cwd, env=env, stdout=fh, stderr=subprocess.STDOUT,
                            check=False).returncode
    # the record is committed: the run's directory is named, not located
    rec = {"step": name, "command": " ".join(cmd).replace(str(log.parent), "<run>"), "exit_code": rc,
           "seconds": round(time.monotonic() - t0)}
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
                 tracked_files: int, clean_after_checkout: bool, tmp_private: bool) -> dict:
    receipt = json.loads(receipt_bytes) if receipt_bytes else None
    return {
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
    return problems


def cmd_run(a: argparse.Namespace) -> int:
    ci = _ci()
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
    parent = Path(a.workdir).resolve() if a.workdir else Path(tempfile.gettempdir())
    parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="malha-fresh-receipt-", dir=parent))
    clone, tmpdir = work / "malha", work / "tmp"
    tmpdir.mkdir()
    print(f"fresh clone of {sha} in {clone}", flush=True)
    started = utc()
    make_clone(clone, sha, base_sha, branch)
    tracked = len(git("ls-files", cwd=clone).splitlines())
    clean = git("status", "--porcelain", "--untracked-files=all", cwd=clone) == ""
    env = clean_env(tmpdir)
    steps = [step("bootstrap", ["bash", "scripts/bootstrap.sh", "--with-tesseract"], clone, env,
                  work / "bootstrap.log")]
    rel = "results/generated/ci/validation_receipt.json"
    if steps[0]["exit_code"] == 0:
        cmd = ["uv", "run", "python", "scripts/ci_validate.py", "run", "--tier", a.tier,
               "--out", rel, "--logdir", "results/generated/ci/logs"]
        if base_ref:
            cmd += ["--frozen-base", base_sha or base_ref]
        # an older commit's ci_validate.py has no --tmpdir; TMPDIR in the environment covers it
        if "--tmpdir" in (clone / "scripts/ci_validate.py").read_text():
            cmd += ["--tmpdir", str(tmpdir)]
        steps.append(step("ci_validate", cmd, clone, env, work / "ci_validate.log"))
    receipt_bytes = (clone / rel).read_bytes() if (clone / rel).is_file() else None
    record = build_record(sha=sha, tier=a.tier, base_ref=base_ref, base_sha=base_sha,
                          steps=steps, receipt_bytes=receipt_bytes, started=started,
                          finished=utc(), tracked_files=tracked, clean_after_checkout=clean,
                          tmp_private=True)
    current = (receipt_bytes is not None and json.loads(receipt_bytes)["content_tree_sha256"]
               == ci.content_tree_sha256("HEAD"))
    install = a.install and current
    if a.install and not current:
        print(f"not installed under {CI_DIR}/: no receipt, or its tree is not HEAD's", flush=True)
    out_receipt = ROOT / (RECEIPT if install else f"{SCRATCH_OUT}/validation_receipt.json")
    out_record = ROOT / (RECORD if install else f"{SCRATCH_OUT}/fresh_clone_run.json")
    out_record.parent.mkdir(parents=True, exist_ok=True)
    if receipt_bytes is not None:
        out_receipt.write_bytes(receipt_bytes)
        print(f"wrote {out_receipt.relative_to(ROOT)}")
    out_record.write_text(json.dumps(record, indent=1) + "\n")
    print(f"wrote {out_record.relative_to(ROOT)}")
    print(json.dumps({k: record[k] for k in ("commit", "tier", "receipt_all_steps_passed",
                                             "receipt_steps_not_passed", "receipt_tests")}))
    ok = record["receipt_all_steps_passed"] and not record_problems(record, receipt_bytes)
    if ok and not a.keep:
        shutil.rmtree(work, ignore_errors=True)
    else:
        print(f"clone, logs and temporary files kept in {work}", flush=True)
    return 0 if ok else 1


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
                   help="parent of the run's directory (default: the temporary directory); "
                        "the clone with its history, its environment and Tesseract go there")
    r.add_argument("--install", action="store_true",
                   help=f"write under {CI_DIR}/ when the clone's contents equal HEAD's")
    r.add_argument("--keep", action="store_true", help="keep the clone after a green run")
    r.set_defaults(fn=cmd_run)
    c = sub.add_parser("check")
    c.add_argument("--receipt", default=RECEIPT)
    c.add_argument("--record", default=RECORD)
    c.set_defaults(fn=cmd_check)
    a = ap.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
