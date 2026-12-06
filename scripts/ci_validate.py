"""Validation receipt and GitHub Actions observation (D080).

`make validate` stops at its first failing step and prints the name of a
failing test only to the terminal. At the wave-2 integrated head a full run
ended "484 passed, 1 failed" and the name was lost (docs/W2_INTEGRATION_REPORT.md).
This script runs the same gates as separate steps, never stops at a failure,
and writes what happened to a file.

    uv run python scripts/ci_validate.py run [--tier validate|repro|extended|full]
    uv run python scripts/ci_validate.py check        # is the committed receipt about this tree?
    uv run python scripts/ci_validate.py observe      # what GitHub Actions was seen to run
    uv run python scripts/ci_validate.py summary      # markdown of the receipt (CI job summary)

Nothing here replaces or relaxes a gate. Every step is the command a person
would type (`make lint`, `make privacy-gate`, ...); the test step is the
`uv run pytest` of `make test` plus a JUnit report, which is where the names
of failing and skipped tests come from. A step that cannot run because a tool
is missing is recorded as `not_run` with the reason and counts against
`all_steps_passed`. The script exits non-zero unless every step of the tier
passed and the tracked tree is unchanged afterwards.

The receipt names the commit it was run on. One process-lifetime flock in the
git directory serializes writers in one clone; a second invocation exits 3
before it can merge steps with or overwrite the first. While the run executes,
a fsynced JSONL journal beside the step logs records validation start, every
step start/finish, the receipt hash and validation finish. A journal without
that terminal row is evidence of interruption, never of a partial pass. The
receipt itself is written by temporary-file rename. It is committed in a later
commit, so `check` compares content, not commit ids: the receipt holds a hash
of the tracked tree without `results/ci/`, and `check` recomputes it at HEAD.
A receipt for another tree is reported as stale, never as a pass. Three receipts
can be committed: `validation_receipt.json`, written by `run` on this machine,
and one per job of the workflow (`github_actions_receipt.json` for the extended
tier, `github_actions_full_receipt.json` for the full tier with TeX), each the
file that job uploaded, fetched byte for byte by `observe --fetch-receipt`.
`check` requires every one present to be green, current and not byte-identical to a
stored or archived receipt of another wave (a moved receipt is never a pass, however
current its content hash is); `check --require-all` also fails when one of the three
is absent. Each row is printed in a machine-readable `RECEIPT_STATUS` JSON line,
including red, stale and moved rows.

`observe` reads the Actions runs of this repository through the GitHub REST
API. The token is read from the environment, sent only in the request header,
and never written. Without a token the observation says so; it does not guess.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import importlib.util
import io
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CI_DIR = "results/ci"
RECEIPT = f"{CI_DIR}/validation_receipt.json"
OBSERVATION = f"{CI_DIR}/github_observation.json"
ACTIONS_RECEIPT = f"{CI_DIR}/github_actions_receipt.json"
REPO = "caiotheodoro/malha"
WORKFLOW_FILE = ".github/workflows/repro.yml"
# None: the bases listed in results/provenance/frozen_bases.json, whose last entry is the
# previous integrated head (scripts/frozen_base.py, D111). Before D111 the default was
# origin/v22-exploratory-snapshot; that commit is the first entry of the list
DEFAULT_FROZEN_BASE = None
TAIL_LINES = 15
MESSAGE_CHARS = 400


def utc_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def write_bytes_atomic(path: Path, data: bytes) -> None:
    """Write one file so a concurrent reader never sees a partial receipt."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp")
    try:
        with tmp.open("wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


class JsonlJournal:
    """One durable JSONL row per validation event, flushed before the next step."""

    def __init__(self, path: Path, run_id: str):
        self.path = path
        self.run_id = run_id
        path.parent.mkdir(parents=True, exist_ok=True)

    def event(self, event: str, **payload) -> None:
        row = {"schema": "malha-validation-journal/1", "run_id": self.run_id,
               "time_utc": utc_now(), "event": event, **payload}
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n")
            fh.flush()
            os.fsync(fh.fileno())


class ProcessLock:
    """Exclusive process-lifetime flock. Death releases it even when no cleanup runs."""

    def __init__(self, path: Path, what: str):
        self.path = path
        self.what = what
        self._fh = None

    def acquire(self) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fh = self.path.open("a+b")
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            fh.close()
            return False
        fh.seek(0)
        fh.truncate()
        fh.write((json.dumps({"what": self.what, "pid": os.getpid(), "started_utc": utc_now()},
                             sort_keys=True) + "\n").encode())
        fh.flush()
        os.fsync(fh.fileno())
        self._fh = fh
        return True

    def release(self) -> None:
        if self._fh is not None:
            fcntl.flock(self._fh.fileno(), fcntl.LOCK_UN)
            self._fh.close()
            self._fh = None

    def __enter__(self):
        if not self.acquire():
            raise BlockingIOError(str(self.path))
        return self

    def __exit__(self, *_exc):
        self.release()
        return False


def validation_lock_path(root: Path = ROOT) -> Path:
    p = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
                       cwd=root, capture_output=True, text=True, check=False)
    base = Path(p.stdout.strip()) if p.returncode == 0 and p.stdout.strip() else root / ".git"
    return base / "ci_validate.lock"

# name, command, tools the command needs beyond uv/make/git. The first four are
# exactly the prerequisites of `make validate`, in its order.
VALIDATE = [
    ("lint", ["make", "lint"], []),
    ("test", None, []),                       # built in run(): pytest + JUnit report
    ("privacy_gate", ["make", "privacy-gate"], []),
    ("provenance_gate", ["make", "provenance-gate"], []),
]
REPRO = [
    ("frozen_gate", None, []),                # built in run(): the recorded bases, or one more
    ("repro_v22", ["make", "repro-v22"], []),
    ("repro_pool_sample", ["make", "repro-pool"], []),
]
EXTENDED = [
    ("export_check", ["make", "export-check"], []),
    ("realism_check", ["make", "realism-check"], []),
    ("missing_cells_plan_check",
     ["uv", "run", "python", "scripts/v22_missing_cells.py", "plan", "--check"], []),
    ("missing_cells_backtest_check",
     ["uv", "run", "python", "scripts/v22_missing_cells_backtest.py", "--check"], []),
    # D157: the stored hosted run of the pushed head of each pinned wave, and that no
    # wave is archived without one. From stored files and git objects, no network, so it
    # needs the full history the frozen gate needs. It was reached only through
    # tests/test_final_head_evidence.py before; as a step, a receipt names it
    ("ci_final_head_check", ["make", "ci-final-head-check"], []),
    # D202: the check targets added since the wave-12 head whose programs open nothing under
    # results/ci/ (scripts/lane_check_tier.py holds the list and the probe behind it), each
    # run to its end and held to its expected exit code. They were reached by no step and,
    # where a test existed, it did not always run the command (wave-13 verifier, not blocking 7)
    ("lane_check_tier", ["make", "lane-check-tier"], []),
]
# needs a TeX installation, and the package hash depends on the installed plainnat.bst
# (D075), so it is its own tier. The workflow runs it in a second job on the Ubuntu
# release whose TeX packages wrote the committed manifest (docs/CI-COVERAGE.md)
TEX = [
    ("arxiv_check", ["make", "arxiv-check"], ["pdflatex", "bibtex", "pdftotext", "pdfinfo"]),
    # the committed preflight report (D085) names the engines that built it and lists the
    # paper files that differ from the commit each release index was built from, so it goes
    # stale when the paper, an index or the TeX installation changes
    ("paper_preflight_check", ["make", "paper-preflight-check"],
     ["pdflatex", "bibtex", "pdftotext", "pdfinfo", "pdftoppm", "pdffonts"]),
]
TIERS = {"validate": VALIDATE, "repro": VALIDATE + REPRO,
         "extended": VALIDATE + REPRO + EXTENDED,
         "full": VALIDATE + REPRO + EXTENDED + TEX}
TIER_ORDER = ("validate", "repro", "extended", "full")
# the workflow has one job per entry: the tier it runs and the committed copy of its receipt
ACTIONS_RECEIPTS = {"extended": ACTIONS_RECEIPT,
                    "full": f"{CI_DIR}/github_actions_full_receipt.json"}
RECEIPTS = (RECEIPT, *ACTIONS_RECEIPTS.values())
# D272: the exact closure fetch binds a tier to the workflow job that runs it and
# to the artifact name that job uploads. The extended tier is `fresh-clone`; the
# full tier is `fresh-clone-tex` (a pairing the wave-19 verifier found easy to
# reverse in prose). tests/test_ci_validate.py reads the workflow against these rows.
HOSTED_JOB_BY_TIER = {"extended": "fresh-clone", "full": "fresh-clone-tex"}
HOSTED_ARTIFACT_TEMPLATE = {"extended": "validation-receipt-{head}",
                            "full": "validation-receipt-full-{head}"}
STRICT_FETCH_SCHEMA = "malha-exact-ci-receipt-fetch/1"


def git(*args: str, check: bool = True) -> str:
    p = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=False)
    if check and p.returncode != 0:
        raise SystemExit(f"git {' '.join(args)}: {p.stderr.strip()}")
    return p.stdout.strip()


def content_tree_sha256(ref: str = "HEAD") -> str:
    """SHA-256 over `git ls-tree -r` of the ref without results/ci/: mode, blob id
    and path of every other tracked file. Equal hashes mean equal file contents."""
    out = subprocess.run(["git", "ls-tree", "-r", "-z", ref], cwd=ROOT, capture_output=True,
                         check=True).stdout
    keep = [e for e in out.split(b"\0")
            if e and not e.split(b"\t", 1)[1].startswith(CI_DIR.encode() + b"/")]
    return hashlib.sha256(b"\0".join(keep)).hexdigest()


def dirty() -> list[str]:
    """Tracked or untracked-unignored changes outside results/ci/."""
    # not through git(): it strips the output, and the status of the first line can
    # begin with a space (" M path"), which shifted that line's path by one character
    out = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"], cwd=ROOT,
                         capture_output=True, text=True, check=True).stdout
    return porcelain_outside_ci(out)


def porcelain_outside_ci(out: str) -> list[str]:
    """Lines of `git status --porcelain` whose path is not under results/ci/. A line
    is two status characters, a space, then the path."""
    return [ln for ln in out.splitlines()
            if ln.strip() and not ln[3:].strip('"').startswith(CI_DIR + "/")]


# ------------------------------------------------------------- receipt provenance
# A receipt's content hash deliberately ignores results/ci/. That is correct for the
# hash question and insufficient for the slot question: an archived receipt left or
# copied in the top-level slot can be green and current by hash while still being the
# run of an earlier wave. These helpers are self-contained so closing_record.py can
# import this one script in a sparse checkout, and so `check` itself never promotes
# such a byte copy to a pass.


def archive_blobs(repo: Path = ROOT, ci_dir: str = CI_DIR, rev: str | None = None) -> dict[str, str]:
    """Tracked path under results/ci/<directory>/ -> blob id.

    With `rev` the tree of that commit is read; without it the index of `repo` is read,
    matching the historical rule of closing_record.py. The top-level files of
    results/ci/ (the slot, records and programs) are not in the answer. A directory
    that is not a git repository has no tracked archive here, not an error.
    """
    if rev is None:
        p = subprocess.run(["git", "ls-files", "-s", "-z", "--", ci_dir + "/"], cwd=repo,
                           capture_output=True, check=False)
    else:
        p = subprocess.run(["git", "ls-tree", "-r", "-z", rev, "--", ci_dir + "/"], cwd=repo,
                           capture_output=True, check=False)
    if p.returncode != 0:
        return {}
    out = {}
    for row in p.stdout.split(b"\0"):
        if b"\t" not in row:
            continue
        meta, path_b = row.split(b"\t", 1)
        path = path_b.decode("utf-8", "surrogateescape")
        parts = meta.split()
        blob_id = parts[2] if len(parts) >= 3 and parts[1] == b"blob" else parts[1] if len(parts) >= 2 else b""
        if blob_id and path.count("/") >= 3:
            out[path] = blob_id.decode()
    return out


def last_archived_files(repo: Path = ROOT, ci_dir: str = CI_DIR,
                        blobs: dict[str, str] | None = None) -> tuple[str | None, dict[str, str]]:
    """The results/ci/w<N>/ directory with the largest N that holds a receipt, and its
    own files (path -> blob id)."""
    names = {Path(p).name for p in RECEIPTS}
    blobs = archive_blobs(repo, ci_dir) if blobs is None else blobs
    waves = {}
    for path in blobs:
        parts = path.split("/")
        if len(parts) == 4 and parts[3] in names and parts[2][:1] == "w" and parts[2][1:].isdigit():
            waves[int(parts[2][1:])] = parts[2]
    if not waves:
        return None, {}
    wave = waves[max(waves)]
    prefix = f"{ci_dir}/{wave}/"
    return wave, {p: b for p, b in blobs.items()
                  if p.startswith(prefix) and "/" not in p[len(prefix):] and p != prefix + "README.md"}


MOVED_ACTION = ("do not cite, copy, delete or rewrite these bytes as evidence of the open wave; "
                "leave the stale/moved row visible, and replace the slot only by running that "
                "wave's receipt commands at its current pushed-head entry")
CURRENT_ACTION = ("no cross-wave reuse is detected; the ordinary content-hash, cleanliness and "
                  "step-status gates still decide whether this receipt is evidence")


def moved_receipt_report(data: bytes, repo: Path = ROOT, ci_dir: str = CI_DIR,
                         blobs: dict[str, str] | None = None,
                         open_wave: str | None = None) -> dict:
    """Structured provenance of bytes found in the top-level receipt slot.

    Two independent facts are reported as machine-readable codes: the blob is byte-identical
    to stored evidence under results/ci/ (`byte_identical_to_stored_receipt`), or the commit
    the receipt names did not contain the latest wave archive as this tree does
    (`run_before_last_archive`). Either fact means the bytes are not a fresh receipt of the
    open wave, however green their content hash is. The human-readable `problems` preserve
    the wording the D190 gates print.
    """
    blobs = archive_blobs(repo, ci_dir) if blobs is None else blobs
    wave, files = last_archived_files(repo, ci_dir, blobs)
    try:
        parsed_commit = json.loads(data).get("commit")
    except ValueError:
        parsed_commit = None
    report = {"schema": "malha-receipt-provenance/1", "open_wave": open_wave,
              "last_archive": wave, "run_commit": parsed_commit if isinstance(parsed_commit, str) else None,
              "stored_sources": [],
              "stored_waves": [], "codes": [], "problems": [], "moved": False,
              "status": "open_wave_candidate", "action": CURRENT_ACTION,
              "run_before_last_archive": False, "missing_last_archive_files": 0,
              "first_missing_last_archive_file": None}
    if not blobs:
        return report
    mine_p = subprocess.run(["git", "hash-object", "--no-filters", "--stdin"], cwd=repo, input=data,
                            capture_output=True, check=False)
    mine = mine_p.stdout.decode().strip() if mine_p.returncode == 0 else ""
    # Copies of the open wave's own interrupted/failed walks are this wave's evidence, not
    # cross-wave reuse. Waves after the last archived one are therefore excluded here.
    last = int(wave[1:]) if wave else -1
    own = re.compile(re.escape(ci_dir) + r"/walks/w(\d+)/")
    same = sorted(p for p, b in blobs.items() if b == mine and mine
                  and not ((m := own.match(p)) and int(m.group(1)) > last))
    problems = []
    if same:
        report["codes"].append("byte_identical_to_stored_receipt")
        report["stored_sources"] = same
        report["stored_waves"] = sorted({"w" + m.group(1) for p in same
                                         if (m := re.search(r"/w(\d+)(?:/|$)", p))},
                                        key=lambda w: int(w[1:]))
        problems.append("its bytes are those of " + ", ".join(f"`{p}`" for p in same[:3])
                        + (" and others" if len(same) > 3 else "")
                        + ": a stored receipt moved or left in the slot, not a run of the open wave")
    if wave is not None and isinstance(parsed_commit, str):
        missing = [p for p, b in sorted(files.items())
                   if subprocess.run(["git", "rev-parse", "--verify", "--quiet", f"{parsed_commit}:{p}"],
                                     cwd=repo, capture_output=True, check=False
                                     ).stdout.decode().strip() != b]
        if missing:
            report["codes"].append("run_before_last_archive")
            report["run_before_last_archive"] = True
            report["missing_last_archive_files"] = len(missing)
            report["first_missing_last_archive_file"] = missing[0]
            problems.append(f"the commit it names, `{parsed_commit[:12]}`, does not hold the archive "
                            f"of {wave} as this tree does ({len(missing)} of {len(files)} file(s), first "
                            f"`{missing[0]}`): the run was not made after that wave was archived")
    report["problems"] = problems
    report["moved"] = bool(problems)
    if problems:
        report["status"] = ("moved_archived_receipt" if same else "pre_archive_receipt")
        report["action"] = MOVED_ACTION
    return report


def moved_receipt_problems(data: bytes, repo: Path = ROOT, ci_dir: str = CI_DIR,
                           blobs: dict[str, str] | None = None) -> list[str]:
    """The D190 refusal strings of `moved_receipt_report`."""
    return moved_receipt_report(data, repo, ci_dir, blobs)["problems"]


def tool_version(*cmd: str) -> str | None:
    if shutil.which(cmd[0]) is None and not Path(cmd[0]).exists():
        return None
    p = subprocess.run(cmd, capture_output=True, text=True, check=False, cwd=ROOT)
    lines = (p.stdout or p.stderr).strip().splitlines()
    return lines[0].strip() if lines else None


def tesseract_cmd() -> str | None:
    """Same resolution order as the Makefile."""
    if os.environ.get("MALHA_TESSERACT_CMD"):
        return os.environ["MALHA_TESSERACT_CMD"]
    local = ROOT / ".tools/tesseract5/bin/tesseract"
    return str(local) if local.exists() else shutil.which("tesseract")


def parse_junit(path: Path) -> dict:
    """Counts and names from a pytest JUnit file. Names are test ids, not messages."""
    root = ET.parse(path).getroot()
    out = {"collected": 0, "passed": 0, "failed": [], "errors": [], "skipped": [], "messages": {}}
    for case in root.iter("testcase"):
        out["collected"] += 1
        tid = f"{case.get('classname', '')}::{case.get('name', '')}"
        kinds = {child.tag for child in case}
        if kinds & {"failure", "error"}:
            out["failed" if "failure" in kinds else "errors"].append(tid)
            bad = next(c for c in case if c.tag in ("failure", "error"))
            # the head of the assertion, enough to tell failures apart; the full
            # text is in the step log and the JUnit file
            out["messages"][tid] = scrub(bad.get("message", ""))[:MESSAGE_CHARS]
        elif "skipped" in kinds:
            reason = next(c.get("message", "") for c in case if c.tag == "skipped")
            out["skipped"].append({"test": tid, "reason": reason[:200]})
        else:
            out["passed"] += 1
    for key in ("failed", "errors"):
        out[key].sort()
    out["skipped"].sort(key=lambda s: s["test"])
    return out


def scrub(text: str) -> str:
    """Log tails go into a committed file: no machine home path in them."""
    return text.replace(str(ROOT), "<repo>").replace(str(Path.home()), "<home>")


def run_step(name: str, cmd: list[str], needs: list[str], env: dict, logdir: Path) -> dict:
    missing = [t for t in needs if shutil.which(t) is None]
    rec: dict = {"step": name, "command": " ".join(cmd)}
    if missing:
        rec.update(status="not_run", exit_code=None, seconds=0,
                   reason="missing tool(s): " + ", ".join(missing))
        print(f"== {name}: NOT RUN ({rec['reason']})", flush=True)
        return rec
    print(f"== {name}: {rec['command']}", flush=True)
    t0 = time.monotonic()
    log = logdir / f"{name}.log"
    with log.open("wb") as fh:
        rc = subprocess.run(cmd, cwd=ROOT, env=env, stdout=fh, stderr=subprocess.STDOUT,
                            check=False).returncode
    tail = scrub(log.read_text(errors="replace")).splitlines()[-TAIL_LINES:]
    rec.update(status="passed" if rc == 0 else "failed", exit_code=rc,
               seconds=round(time.monotonic() - t0))
    if rc != 0:
        rec["log_tail"] = tail
    print(f"   {rec['status']} (exit {rc}, {rec['seconds']}s)", flush=True)
    return rec


def frozen_base_of(explicit: str | None, have_base: bool) -> dict:
    """What the receipt says the frozen gate compared with. `ref` and `commit` are the
    previous integrated head named by the committed record, with the whole list beside
    them; an explicit --frozen-base is recorded as `also`, since it is compared as well."""
    spec = importlib.util.spec_from_file_location("_malha_frozen_base", ROOT / "scripts/frozen_base.py")
    fb = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fb)
    out = fb.describe(fb.load(ROOT), ROOT)
    if explicit:
        out["also"] = {"ref": explicit,
                       "commit": git("rev-parse", f"{explicit}^{{commit}}") if have_base else None}
    return out


def cmd_run_locked(a: argparse.Namespace) -> int:
    start_dirty = dirty()
    head = git("rev-parse", "HEAD")
    logdir = Path(a.logdir) if a.logdir else ROOT / "results/generated/ci_logs"
    logdir.mkdir(parents=True, exist_ok=True)
    run_id = f"ci-{os.getpid()}-{uuid.uuid4().hex[:12]}"
    journal = JsonlJournal(logdir / f"validation_run_{run_id}.jsonl", run_id)
    journal.event("validation_started", tier=a.tier, commit=head, pid=os.getpid(),
                  tree_clean_before=not start_dirty)
    env = dict(os.environ)
    if a.tmpdir:
        # every step's temporary files under one directory of this run, so that runs
        # of several clones on one machine share neither names nor a pytest base
        tmpdir = Path(a.tmpdir).resolve()
        tmpdir.mkdir(parents=True, exist_ok=True)
        env["TMPDIR"] = str(tmpdir)
    tess = tesseract_cmd()
    if tess:
        env["MALHA_TESSERACT_CMD"] = tess
    junit = logdir / "junit.xml"
    junit.unlink(missing_ok=True)
    # no --frozen-base: every base of the committed record (D111). With one, that ref is
    # compared on top of the record, never instead of it
    explicit = getattr(a, "frozen_base", None)
    have_base = explicit is None or subprocess.run(
        ["git", "rev-parse", "--verify", "-q", f"{explicit}^{{commit}}"],
        cwd=ROOT, capture_output=True, check=False).returncode == 0
    steps = []
    for name, cmd, needs in TIERS[a.tier]:
        if name == "test":
            cmd = ["uv", "run", "pytest", f"--junitxml={junit}"]
        if name == "frozen_gate":
            cmd = ["make", "frozen-gate"] + ([f"BASE={explicit}"] if explicit else [])
            if not have_base:
                rec = {"step": name, "command": " ".join(cmd), "status": "not_run",
                       "exit_code": None, "seconds": 0,
                       "reason": f"base ref {explicit} is not in this clone"}
                print(f"== {name}: NOT RUN (no {explicit})", flush=True)
                journal.event("step_finished", step=name, status=rec["status"], exit_code=None,
                              seconds=0, reason=rec["reason"])
                steps.append(rec)
                continue
        journal.event("step_started", step=name, command=" ".join(cmd))
        rec = run_step(name, cmd, needs, env, logdir)
        if name == "test":
            if junit.is_file():
                rec["tests"] = parse_junit(junit)
            else:
                rec["tests"] = None
                rec["status"] = "failed"
                rec["reason"] = "pytest wrote no JUnit report"
        steps.append(rec)
        journal.event("step_finished", step=name, status=rec["status"],
                      exit_code=rec.get("exit_code"), seconds=rec.get("seconds"),
                      reason=rec.get("reason"))
    end_dirty = dirty()
    tests = next((s.get("tests") for s in steps if s["step"] == "test"), None)
    receipt = {
        "what": "every validation step run separately at one commit; see scripts/ci_validate.py",
        "decision": "D080",
        "tier": a.tier,
        "commit": head,
        "validation_run_id": run_id,
        "content_tree_sha256": content_tree_sha256("HEAD"),
        "content_tree_excludes": CI_DIR + "/",
        "tree_clean_before": not start_dirty,
        "tree_clean_after": not end_dirty,
        "changed_by_validation": sorted(set(end_dirty) - set(start_dirty))[:40],
        "runner": "github-actions" if os.environ.get("GITHUB_ACTIONS") == "true" else "local",
        "platform": scrub(platform.platform()),
        "cpu_count": os.cpu_count(),
        "tmpdir": "private to this run (--tmpdir)" if a.tmpdir else "inherited",
        # None on a machine that set nothing; a caller on a shared machine may limit
        # Tesseract's OpenMP threads, and the pool hash steps say whether output moved
        "omp_thread_limit": os.environ.get("OMP_THREAD_LIMIT"),
        "tools": {
            "uv": tool_version("uv", "--version"),
            "python": tool_version(str(ROOT / ".venv/bin/python"), "-V"),
            "tesseract": tool_version(tess, "--version") if tess else None,
            "pdflatex": tool_version("pdflatex", "--version"),
            "tectonic": tool_version("tectonic", "--version"),
        },
        "frozen_base": frozen_base_of(explicit, have_base),
        "steps": steps,
        "failing_tests": (tests["failed"] + tests["errors"]) if tests else None,
        "skipped_tests": tests["skipped"] if tests else None,
        "steps_not_passed": [s["step"] for s in steps if s["status"] != "passed"],
        "all_steps_passed": all(s["status"] == "passed" for s in steps)
        and not start_dirty and not end_dirty,
    }
    out = ROOT / a.out
    body = (json.dumps(receipt, indent=1) + "\n").encode()
    write_bytes_atomic(out, body)
    journal.event("receipt_written", output=out.name, sha256=hashlib.sha256(body).hexdigest())
    journal.event("validation_finished", all_steps_passed=receipt["all_steps_passed"],
                  steps_not_passed=receipt["steps_not_passed"])
    print(render_summary(receipt))
    return 0 if receipt["all_steps_passed"] else 1


def cmd_run(a: argparse.Namespace) -> int:
    """Serialize validation in one clone, then run it. A killed holder releases the flock."""
    lock = ProcessLock(validation_lock_path(ROOT), "scripts/ci_validate.py run")
    if not lock.acquire():
        print(f"ci_validate: LOCKED ({lock.path} is held by another validation run)")
        return 3
    try:
        return cmd_run_locked(a)
    finally:
        lock.release()


def render_summary(r: dict) -> str:
    lines = [f"### malha validation receipt ({r['tier']} tier)", "",
             (f"commit `{r['commit']}`, runner `{r['runner']}`, "
             f"all steps passed: **{str(r['all_steps_passed']).lower()}**"), "",
             "| step | status | exit | seconds |", "|---|---|---|---|"]
    for s in r["steps"]:
        code = "" if s["exit_code"] is None else s["exit_code"]
        lines.append(f"| `{s['step']}` | {s['status']} | {code} | {s['seconds']} |")
    t = next((s.get("tests") for s in r["steps"] if s["step"] == "test"), None)
    if t:
        lines += ["", (f"tests: {t['collected']} collected, {t['passed']} passed, "
                      f"{len(t['failed'])} failed, {len(t['errors'])} errors, "
                      f"{len(t['skipped'])} skipped")]
        lines += [f"- FAILED `{name}`" for name in t["failed"] + t["errors"]]
        lines += [f"- skipped `{s['test']}`: {s['reason']}" for s in t["skipped"]]
    for s in r["steps"]:
        if s["status"] == "not_run":
            lines.append(f"- not run `{s['step']}`: {s['reason']}")
    if not r["tree_clean_before"]:
        lines.append("- the tree was not clean when the run started")
    if not r["tree_clean_after"]:
        lines.append("- tracked tree not clean after the run: "
                     + ", ".join(f"`{c}`" for c in r["changed_by_validation"][:10]))
    return "\n".join(lines) + "\n"


def cmd_summary(a: argparse.Namespace) -> int:
    print(render_summary(json.loads((ROOT / a.receipt).read_text())), end="")
    return 0


def receipt_problems(r: dict, head_content: str) -> list[str]:
    """Why a receipt is not evidence that the tree at HEAD validates."""
    problems = []
    if r.get("content_tree_sha256") != head_content:
        problems.append("stale: the receipt was written for a tree with different contents")
    if not r.get("tree_clean_before") or not r.get("tree_clean_after"):
        problems.append("the tree was not clean before or after the recorded run")
    for s in r.get("steps", []):
        if s.get("status") != "passed":
            problems.append(f"step {s.get('step')} is {s.get('status')}")
    if r.get("failing_tests"):
        problems.append(f"{len(r['failing_tests'])} failing test(s) recorded")
    if not problems and not r.get("all_steps_passed"):
        problems.append("the receipt records all_steps_passed false")
    return problems


def receipt_status_payload(path: str, r: dict, problems: list[str], provenance: dict) -> dict:
    """One machine-readable row for a slot receipt: freshness, greenness and provenance.

    The row is printed for passes as well as refusals so a red, stale or moved receipt is
    reported in the same shape as a current one and never silently disappears.
    """
    stale = any(p.startswith("stale:") for p in problems)
    red = any(not p.startswith("stale:") for p in problems)
    codes = list(provenance["codes"])
    if stale:
        codes.append("stale_content")
    if red:
        codes.append("not_green_or_not_clean")
    if provenance["moved"] and stale:
        status = "stale_" + provenance["status"]
    elif provenance["moved"]:
        status = provenance["status"]
    elif stale:
        status = "stale_receipt"
    elif red:
        status = "red_or_incomplete_receipt"
    else:
        status = "current_green_candidate"
    if provenance["moved"]:
        action = provenance["action"]
    elif stale:
        action = ("run the validation receipt command at the current head; never edit the "
                  "content hash or copy an archived receipt to make this row current")
    elif red:
        action = ("keep the red row visible, repair the failing step or tree, and run the "
                  "receipt command again; do not delete or rewrite the row")
    else:
        action = provenance["action"]
    return {"schema": "malha-slot-receipt-status/1", "path": path, "status": status,
            "codes": codes, "run_commit": r.get("commit"), "tier": r.get("tier"),
            "stale_content": stale, "red_or_incomplete": red,
            "provenance_status": provenance["status"], "last_archive": provenance["last_archive"],
            "stored_sources": provenance["stored_sources"], "stored_waves": provenance["stored_waves"],
            "run_before_last_archive": provenance["run_before_last_archive"],
            "missing_last_archive_files": provenance["missing_last_archive_files"],
            "action": action}


def cmd_check(a: argparse.Namespace) -> int:
    """Every committed receipt must be green, current and a run of the open wave."""
    paths = [a.receipt] if a.receipt else [p for p in RECEIPTS if (ROOT / p).is_file()]
    if not paths or not all((ROOT / p).is_file() for p in paths):
        print(f"ci receipt: MISSING ({a.receipt or ' and '.join(RECEIPTS)})")
        return 1
    head_content, is_dirty, rc = content_tree_sha256("HEAD"), bool(dirty()), 0
    blobs = archive_blobs(ROOT)
    if a.require_all and not a.receipt:
        for p in RECEIPTS:
            if p not in paths:
                rc = 1
                print(f"ci receipt: MISSING ({p})")
    for p in paths:
        data = (ROOT / p).read_bytes()
        r = json.loads(data)
        problems = receipt_problems(r, head_content)
        if is_dirty:
            problems.append("the working tree has uncommitted changes; a receipt is about HEAD")
        provenance = moved_receipt_report(data, ROOT, blobs=blobs)
        row = receipt_status_payload(p, r, problems, provenance)
        print("ci receipt: RECEIPT_STATUS " + json.dumps(row, sort_keys=True))
        what = f"{p}: {r.get('tier')} tier on {r.get('runner')}, run at {str(r.get('commit'))[:12]}"
        if provenance["problems"]:
            rc = 1
            print(f"ci receipt: MOVED ({what})")
            for line in provenance["problems"] + problems:
                print(f"  - {line}")
        elif problems:
            rc = 1
            print(f"ci receipt: NOT CURRENT/GREEN ({what})")
            for line in problems:
                print(f"  - {line}")
        else:
            print(f"ci receipt: ok ({what}; {len(r['steps'])} steps passed; contents equal "
                  f"HEAD outside {CI_DIR}/ and no stored or archived receipt has these bytes)")
    return rc


# ------------------------------------------------------------- observation
def api(path: str, token: str) -> dict:
    req = urllib.request.Request(
        f"https://api.github.com{path}",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                 "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "malha-ci-observe"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read())


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def download_artifact(artifact_id: int, token: str) -> bytes:
    """The zip of one artifact. The API answers with a redirect to a signed URL;
    the token goes to api.github.com only, the redirect is followed without it."""
    req = urllib.request.Request(
        f"https://api.github.com/repos/{REPO}/actions/artifacts/{artifact_id}/zip",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                 "User-Agent": "malha-ci-observe"})
    try:
        with urllib.request.build_opener(_NoRedirect).open(req, timeout=60) as resp:
            return resp.read()
    except urllib.error.HTTPError as exc:
        if exc.code not in (301, 302, 303, 307) or not exc.headers.get("Location"):
            raise
        with urllib.request.urlopen(exc.headers["Location"], timeout=120) as resp:
            return resp.read()


def run_detail(run_id: int, token: str) -> dict:
    """Jobs with their steps, and the artifacts, of one run."""
    jobs = api(f"/repos/{REPO}/actions/runs/{run_id}/jobs?per_page=100", token)["jobs"]
    arts = api(f"/repos/{REPO}/actions/runs/{run_id}/artifacts?per_page=100", token)["artifacts"]
    return {
        "jobs": [{"name": j["name"], "status": j["status"], "conclusion": j["conclusion"],
                  "started_at": j.get("started_at"), "completed_at": j.get("completed_at"),
                  "runner_os_label": (j.get("labels") or [None])[0],
                  "steps": [{"name": st["name"], "status": st["status"],
                             "conclusion": st["conclusion"]} for st in j.get("steps", [])]}
                 for j in jobs],
        "artifacts": [{"id": x["id"], "name": x["name"], "size_in_bytes": x["size_in_bytes"],
                       "expired": x["expired"], "digest": x.get("digest")} for x in arts]}


RUN_KEYS = ("id", "name", "path", "event", "status", "conclusion", "head_branch", "head_sha",
            "run_number", "run_attempt", "created_at", "updated_at", "html_url")


def observe(token: str | None, branches: list[str], now: str) -> dict:
    obs: dict = {"what": "GitHub Actions runs of this repository as returned by the REST API",
                 "decision": "D080", "repository": REPO, "observed_at_utc": now,
                 "workflow_file": WORKFLOW_FILE}
    if not token:
        obs.update(observed=False, reason="no GITHUB_TOKEN/GH_TOKEN in the environment; "
                                          "nothing was queried and nothing is claimed")
        return obs
    try:
        runs = api(f"/repos/{REPO}/actions/runs?per_page=100", token)
        obs["observed"] = True
        obs["total_runs_in_repository"] = runs["total_count"]
        listed = [{k: r.get(k) for k in RUN_KEYS} for r in runs["workflow_runs"]]
        obs["runs_listed"] = len(listed)
        obs["runs"] = listed
        obs["branches"] = []
        for b in branches:
            ref = subprocess.run(["git", "ls-remote", "origin", f"refs/heads/{b}"], cwd=ROOT,
                                 capture_output=True, text=True, check=False).stdout.split()
            head = ref[0] if ref else None
            mine = [r for r in listed if r["head_branch"] == b]
            at_head = [r for r in mine if r["head_sha"] == head]
            obs["branches"].append({
                "branch": b, "remote_head": head, "runs_on_branch": len(mine),
                "runs_at_remote_head": [{**{k: r[k] for k in ("id", "name", "path", "event", "status",
                                                              "conclusion", "html_url")},
                                         **run_detail(r["id"], token)} for r in at_head],
                "verdict": ("branch_absent_on_remote" if head is None
                            else "no_run_observed_at_head" if not at_head
                            else "green_at_head" if all(r["conclusion"] == "success"
                                                        for r in at_head)
                            else "run_in_progress_at_head" if any(r["status"] != "completed"
                                                                  for r in at_head)
                            else "not_green_at_head")})
    except (urllib.error.URLError, OSError, KeyError, ValueError) as exc:
        obs.update(observed=False, reason=f"query failed: {type(exc).__name__}")
    return obs


def expected_hosted_artifacts(head: str) -> dict:
    """The exact artifact each hosted tier must upload for one commit."""
    return {tier: {"job": HOSTED_JOB_BY_TIER[tier],
                   "artifact": HOSTED_ARTIFACT_TEMPLATE[tier].format(head=head),
                   "path": ACTIONS_RECEIPTS[tier]}
            for tier in ACTIONS_RECEIPTS}


def one_uploaded_receipt(zip_bytes: bytes) -> bytes:
    """The bytes of the one validation receipt in an artifact zip, or a ValueError.

    The bytes are returned exactly as the artifact holds them. This function never
    constructs, repairs or normalizes receipt JSON.
    """
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
        names = [n for n in z.namelist() if n.endswith("validation_receipt.json")]
        if len(names) != 1:
            raise ValueError(f"artifact holds {len(names)} validation_receipt.json files")
        return z.read(names[0])


def strict_run_candidate(run: dict, head: str) -> tuple[dict | None, list[str]]:
    """One run that may supply both hosted closure receipts, or why it may not."""
    problems = []
    if run.get("path") != WORKFLOW_FILE:
        problems.append(f"run workflow path is {run.get('path')!r}, not {WORKFLOW_FILE!r}")
    if run.get("status") != "completed":
        problems.append(f"run status is {run.get('status')}")
    if run.get("conclusion") != "success":
        problems.append(f"run conclusion is {run.get('conclusion')}")
    jobs = {j.get("name"): j for j in run.get("jobs", [])}
    artifacts = run.get("artifacts", [])
    by_name: dict[str, list[dict]] = {}
    for art in artifacts:
        by_name.setdefault(art.get("name"), []).append(art)
    chosen = {"run_id": run.get("id"), "workflow_path": run.get("path"), "tiers": {}}
    for tier, exp in expected_hosted_artifacts(head).items():
        job = jobs.get(exp["job"])
        if job is None:
            problems.append(f"job {exp['job']} is absent")
        elif job.get("status") != "completed" or job.get("conclusion") != "success":
            problems.append(f"job {exp['job']} is {job.get('status')}/{job.get('conclusion')}")
        same = by_name.get(exp["artifact"], [])
        if len(same) != 1:
            problems.append(f"artifact {exp['artifact']} appears {len(same)} times")
        elif same[0].get("expired"):
            problems.append(f"artifact {exp['artifact']} is expired")
        else:
            chosen["tiers"][tier] = {**exp, "artifact_entry": same[0]}
    return (None if problems else chosen), problems


def strict_slot_action(repo: Path, rel: str, new_bytes: bytes, head_content: str,
                       blobs: dict[str, str] | None = None) -> dict:
    """Whether exact fetched bytes may occupy one top-level receipt slot.

    A stale or moved slot byte string may be replaced. A current red/incomplete receipt
    is failure evidence and is never overwritten by this fetch; a current green receipt is
    kept, because replacing one valid green row with another adds no evidence.
    """
    path = repo / rel
    if not path.exists():
        return {"path": rel, "action": "install", "write": True, "problems": []}
    old_bytes = path.read_bytes()
    if old_bytes == new_bytes:
        return {"path": rel, "action": "already_installed", "write": False, "problems": []}
    try:
        old = json.loads(old_bytes)
    except ValueError:
        return {"path": rel, "action": "refuse_overwrite_unparseable_slot", "write": False,
                "problems": [("the existing slot file is not parseable JSON; preserve it for the "
                              "closure ledger instead of overwriting it outside the fixed point")]}
    provenance = moved_receipt_report(old_bytes, repo, blobs=blobs)
    old_problems = receipt_problems(old, head_content)
    stale = any(p.startswith("stale:") for p in old_problems)
    if provenance["moved"] or stale:
        return {"path": rel, "action": "replace_stale_or_moved", "write": True, "problems": [],
                "replaced": {"status": provenance["status"], "codes": provenance["codes"],
                             "stale_content": stale,
                             "stored_sources": provenance["stored_sources"]}}
    if old_problems:
        return {"path": rel, "action": "refuse_overwrite_current_red_or_incomplete", "write": False,
                "problems": ["the existing slot receipt is current but red or incomplete: " + p
                             for p in old_problems]}
    return {"path": rel, "action": "keep_existing_current_green", "write": False, "problems": []}


def write_receipt_slots_transactionally(writes: list[tuple[Path, bytes]]) -> str | None:
    """Write several receipt slots after validation, restoring prior bytes on a write error.

    This cannot make two independent files one kernel transaction, and a power loss can
    still interrupt it. It does make the programmable failure mode all-or-nothing: if any
    validated write raises, every slot touched by this call is restored to its prior byte
    string (or removed if it was absent) before the error is reported.
    """
    backups: dict[Path, bytes | None] = {}
    try:
        for path, _data in writes:
            if path in backups:
                raise ValueError(f"duplicate receipt slot write {path}")
            backups[path] = path.read_bytes() if path.exists() else None
        for path, data in writes:
            write_bytes_atomic(path, data)
    except (OSError, ValueError) as exc:
        rollback_errors = []
        for path, old in reversed(list(backups.items())):
            try:
                if old is None:
                    path.unlink(missing_ok=True)
                else:
                    write_bytes_atomic(path, old)
            except OSError as rollback_exc:
                rollback_errors.append(f"{path}: {type(rollback_exc).__name__}")
        detail = f"; rollback also failed for {', '.join(rollback_errors)}" if rollback_errors else ""
        return f"transactional receipt write failed ({type(exc).__name__}: {exc}){detail}"
    return None


def strict_fetch_actions_receipt(obs: dict, token: str, repo: Path = ROOT, *,
                                 local_head: str | None = None,
                                 head_content: str | None = None,
                                 write: bool = True) -> tuple[str, dict]:
    """Fetch both hosted receipts of one exact green head, transactionally and byte for byte.

    This is stricter than the observational legacy fetch: both tiers must come from one
    completed successful run at the remote branch head; that head must be the local HEAD
    when `local_head` is given; the artifact names must be the exact workflow artifact
    names; the API zip digest must match the downloaded zip bytes; each extracted receipt
    must be green, clean, for that commit and for the exact content hash supplied; and no
    slot byte is written until every download and validation has succeeded. A red,
    unparseable or current-green existing slot file is never overwritten as a side effect.

    The function writes nothing when `write` is false. It never creates receipt bytes:
    the only installable bytes are the exact `validation_receipt.json` members downloaded
    from the two artifacts.
    """
    b = (obs.get("branches") or [{}])[0]
    head = b.get("remote_head")
    # A caller printing the observation must be able to report the missing slots even
    # when validation refuses before the download phase.
    obs["actions_receipts_expected"] = sorted(ACTIONS_RECEIPTS.values())
    obs["actions_receipts_missing"] = sorted(ACTIONS_RECEIPTS.values())
    result: dict = {"schema": STRICT_FETCH_SCHEMA, "branch": b.get("branch"),
                    "remote_head": head, "local_head": local_head, "write": write,
                    "exact_head_bound": bool(head and local_head and head == local_head),
                    "run_id": None, "tiers": {}, "slot_actions": [], "problems": []}
    problems = result["problems"]
    if not head:
        problems.append("the branch is absent on the remote or its head was not read")
    if local_head and head and head != local_head:
        problems.append(f"remote head {head[:12]} is not local HEAD {local_head[:12]}")
    if head_content is None and repo == ROOT:
        head_content = content_tree_sha256("HEAD")
    if problems:
        obs["exact_closure_fetch"] = result
        return "; ".join(problems), result

    candidates, rejections = [], []
    for run in b.get("runs_at_remote_head", []):
        chosen, why = strict_run_candidate(run, head)
        if chosen:
            candidates.append(chosen)
        else:
            rejections.append({"run_id": run.get("id"), "problems": why})
    result["candidate_rejections"] = rejections
    if not candidates:
        problems.append("no one completed successful run at the exact head supplies both "
                        "expected job artifacts")
        obs["exact_closure_fetch"] = result
        return "; ".join(problems), result
    chosen = candidates[0]
    result["run_id"] = chosen["run_id"]
    result["workflow_path"] = chosen["workflow_path"]
    result["candidate_runs"] = [c["run_id"] for c in candidates]

    downloads: dict[str, dict] = {}
    for tier, row in chosen["tiers"].items():
        art = row["artifact_entry"]
        try:
            blob = download_artifact(art["id"], token)
        except (urllib.error.URLError, OSError, ValueError) as exc:
            problems.append(f"{row['artifact']}: download failed ({type(exc).__name__})")
            continue
        zip_sha = hashlib.sha256(blob).hexdigest()
        digest = art.get("digest")
        if digest != "sha256:" + zip_sha:
            problems.append(f"{row['artifact']}: API artifact digest {digest!r} is not the "
                            "SHA-256 of the downloaded zip bytes")
        try:
            data = one_uploaded_receipt(blob)
            receipt = json.loads(data)
        except (ValueError, zipfile.BadZipFile) as exc:
            problems.append(f"{row['artifact']}: no single parseable validation receipt "
                            f"in the zip ({type(exc).__name__})")
            continue
        receipt_problems_strict = receipt_problems(receipt, head_content)
        if receipt.get("commit") != head:
            receipt_problems_strict.append(
                f"receipt commit {str(receipt.get('commit'))[:12]} is not the exact head {head[:12]}")
        if receipt.get("tier") != tier:
            receipt_problems_strict.append(
                f"artifact for job {row['job']} holds tier {receipt.get('tier')!r}, not {tier!r}")
        if receipt.get("runner") != "github-actions":
            receipt_problems_strict.append(
                f"receipt runner is {receipt.get('runner')!r}, not 'github-actions'")
        downloads[tier] = {**row, "artifact_id": art["id"], "artifact_zip_digest": digest,
                           "artifact_zip_sha256": zip_sha, "receipt_bytes": data,
                           "receipt": receipt, "receipt_sha256": hashlib.sha256(data).hexdigest(),
                           "receipt_problems": receipt_problems_strict}
        problems += [f"{row['artifact']}: {p}" for p in receipt_problems_strict]
    missing_tiers = sorted(set(ACTIONS_RECEIPTS) - set(downloads))
    problems += [f"no receipt was extracted for tier {t}" for t in missing_tiers]
    result["tiers"] = {t: {k: v for k, v in row.items() if k not in ("receipt_bytes", "receipt", "artifact_entry")}
                       for t, row in downloads.items()}
    if problems:
        obs["exact_closure_fetch"] = result
        return "; ".join(problems), result

    blobs = archive_blobs(repo)
    actions = [strict_slot_action(repo, downloads[t]["path"], downloads[t]["receipt_bytes"],
                                  head_content, blobs=blobs)
               for t in sorted(downloads)]
    result["slot_actions"] = actions
    refused = [x for x in actions if x["problems"]]
    problems += [p for x in refused for p in x["problems"]]
    if problems:
        obs["exact_closure_fetch"] = result
        return "; ".join(problems), result

    stored = []
    if write:
        write_error = write_receipt_slots_transactionally(
            [(repo / downloads[tier]["path"], downloads[tier]["receipt_bytes"])
             for tier in sorted(downloads)
             if next(x for x in actions if x["path"] == downloads[tier]["path"])["write"]])
        if write_error:
            problems.append(write_error)
            obs["exact_closure_fetch"] = result
            return "; ".join(problems), result
        for tier in sorted(downloads):
            action = next(x for x in actions if x["path"] == downloads[tier]["path"])
            if action["action"] in ("install", "replace_stale_or_moved", "already_installed"):
                stored.append({"path": downloads[tier]["path"], "run_id": chosen["run_id"],
                               "artifact": downloads[tier]["artifact"],
                               "artifact_zip_digest": downloads[tier]["artifact_zip_digest"],
                               "sha256": downloads[tier]["receipt_sha256"],
                               "disposition": action["action"]})
    else:
        for tier in sorted(downloads):
            action = next(x for x in actions if x["path"] == downloads[tier]["path"])
            stored.append({"path": downloads[tier]["path"], "run_id": chosen["run_id"],
                           "artifact": downloads[tier]["artifact"],
                           "artifact_zip_digest": downloads[tier]["artifact_zip_digest"],
                           "sha256": downloads[tier]["receipt_sha256"],
                           "disposition": "would_" + action["action"]})
    result["stored"] = stored
    obs["actions_receipts"] = stored
    # Every action that reached this point is satisfiable: exact bytes were written (or
    # would be written on a dry run), already occupied the slot, or a current green receipt
    # was deliberately kept. `stored` above keeps the installed/dry-run distinction explicit.
    satisfied = {x["path"] for x in actions}
    obs["actions_receipts_expected"] = sorted(ACTIONS_RECEIPTS.values())
    obs["actions_receipts_missing"] = sorted(set(ACTIONS_RECEIPTS.values()) - satisfied)
    obs["exact_closure_fetch"] = result
    verb = "validated; nothing written" if not write else "installed/verified"
    return f"{verb} both exact hosted receipts from run {chosen['run_id']}", result


def fetch_actions_receipt(obs: dict, token: str) -> str:
    """Store every receipt the workflow uploaded for the first listed branch's head, byte for
    byte, under the name ACTIONS_RECEIPTS gives its tier. Only a completed run is read. A
    receipt that names another commit, or a tier no job runs, is not stored."""
    b = obs["branches"][0]
    stored: list[dict] = []
    notes: list[str] = []
    for run in b["runs_at_remote_head"]:
        if run["status"] != "completed":
            continue
        for art in run["artifacts"]:
            if not art["name"].startswith("validation-receipt-") or art["expired"]:
                continue
            blob = download_artifact(art["id"], token)
            with zipfile.ZipFile(io.BytesIO(blob)) as z:
                name = next((n for n in z.namelist()
                             if n.endswith("validation_receipt.json")), None)
                if name is None:
                    continue
                data = z.read(name)
            path = receipt_destination(json.loads(data), b["remote_head"])
            if path is None:
                notes.append(f"{art['name']}: names another commit or an unknown tier; not stored")
                continue
            if any(s["path"] == path for s in stored):
                continue                      # an earlier run at this head already gave this tier
            (ROOT / path).write_bytes(data)
            stored.append({"path": path, "run_id": run["id"], "artifact": art["name"],
                           "artifact_zip_digest": art["digest"],
                           "sha256": hashlib.sha256(data).hexdigest()})
    if stored:
        obs["actions_receipts"] = stored
    obs["actions_receipts_expected"] = sorted(ACTIONS_RECEIPTS.values())
    obs["actions_receipts_missing"] = sorted(set(ACTIONS_RECEIPTS.values())
                                             - {s["path"] for s in stored})
    notes += [f"stored {s['path']} from run {s['run_id']}" for s in stored]
    if not stored and not notes:
        notes.append("no completed run with a receipt artifact at the branch head; nothing stored")
    return "; ".join(notes)


def receipt_destination(receipt: dict, remote_head: str | None) -> str | None:
    """Where an uploaded receipt is committed, or None when it must not be."""
    if receipt.get("commit") != remote_head:
        return None
    return ACTIONS_RECEIPTS.get(receipt.get("tier"))


def cmd_observe(a: argparse.Namespace) -> int:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    branches = a.branch or [git("rev-parse", "--abbrev-ref", "HEAD")]
    obs = observe(token, branches, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    out = ROOT / a.out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(obs, indent=1) + "\n")
    if not obs["observed"]:
        print(f"ci observe: not observed ({obs['reason']})")
        return 0 if not a.require_green else 1
    print(f"ci observe: {obs['total_runs_in_repository']} run(s) in {REPO}")
    for b in obs["branches"]:
        print(f"  {b['branch']} @ {str(b['remote_head'])[:12]}: {b['verdict']}")
    green = all(b["verdict"] == "green_at_head" for b in obs["branches"])
    missing: list[str] = []
    exact_bad = False
    if a.fetch_receipt:
        if a.exact_closure:
            fetched, exact = strict_fetch_actions_receipt(
                obs, token, ROOT, local_head=git("rev-parse", "HEAD"), write=True)
            exact_bad = bool(exact["problems"])
        else:
            fetched = fetch_actions_receipt(obs, token)
        missing = obs["actions_receipts_missing"]
        (ROOT / a.out).write_text(json.dumps(obs, indent=1) + "\n")
        print(f"ci observe: receipts of the Actions run: {fetched}")
        for path in missing:
            print(f"ci observe: no receipt for {path} at the branch head")
    return 1 if exact_bad or (a.require_green and (not green or missing)) else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--tier", choices=TIER_ORDER, default="validate")
    r.add_argument("--out", default=RECEIPT)
    r.add_argument("--logdir", default=None, help="default results/generated/ci_logs (gitignored)")
    r.add_argument("--frozen-base", default=DEFAULT_FROZEN_BASE,
                   help="one more base, compared on top of results/provenance/frozen_bases.json "
                        "(default: the bases of that record; its last entry is the previous "
                        "integrated head)")
    r.add_argument("--tmpdir", default=None,
                   help="run every step with TMPDIR set to this directory (created if absent); "
                        "default: the caller's temporary directory")
    r.set_defaults(fn=cmd_run)
    c = sub.add_parser("check")
    c.add_argument("--receipt", default=None, help="default: every receipt under results/ci/")
    c.add_argument("--require-all", action="store_true",
                   help="also fail when the local receipt or a hosted job's receipt is absent")
    c.set_defaults(fn=cmd_check)
    s = sub.add_parser("summary")
    s.add_argument("--receipt", default=RECEIPT)
    s.set_defaults(fn=cmd_summary)
    o = sub.add_parser("observe")
    o.add_argument("--branch", action="append", help="repeatable; default: current branch")
    o.add_argument("--out", default=OBSERVATION)
    o.add_argument("--require-green", action="store_true")
    o.add_argument("--fetch-receipt", action="store_true",
                   help="also store the receipts uploaded by the run at the first branch's head; "
                        "with --require-green, fail unless every job's receipt was stored")
    o.add_argument("--exact-closure", action="store_true",
                   help="with --fetch-receipt: require one successful run at the exact local "
                        "HEAD, exact workflow job/artifact names, matching artifact zip digests, "
                        "green receipt contents, and a transactional stale/moved-only slot "
                        "replacement; never overwrite current red evidence")
    o.set_defaults(fn=cmd_observe)
    a = ap.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
