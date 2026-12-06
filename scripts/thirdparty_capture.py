"""Durable capture wrapper for an independent replication command.

    uv run python scripts/thirdparty_capture.py environment OUT.json
    python3 scripts/thirdparty_capture.py run RUN_DIR [--heartbeat SECONDS] [--cwd DIR] -- COMMAND [ARG...]
    uv run python scripts/thirdparty_capture.py scan RUN_DIR

The wrapper is not a reproduction and does not decide what a command means. It
writes a hardware/environment observation before the command, captures stdout
and stderr to one log, holds a process-lifetime lock, and appends fsynced JSONL
progress rows while the command runs. Heartbeat rows are the quiet-period
evidence: long silences in `command.log` can be compared with a journal that
continued or stopped. If the wrapper is killed, a free lock and the absence of
a terminal row are interruption evidence, never a partial pass.

The environment observation deliberately records no hostname, user name,
network identity or absolute home path. It is raw material for the operator's
reviewed hardware/environment manifest; it is not itself third-party evidence.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW_ENV_SCHEMA = "malha.thirdparty_capture_environment/1"
RUN_SCHEMA = "malha.thirdparty_capture_run/1"
EVENT_SCHEMA = "malha.thirdparty_capture_event/1"
RUN_MANIFEST = "run.json"
RUN_EVENTS = "events.jsonl"
RUN_LOCK = "run.lock"
COMMAND_LOG = "command.log"
RAW_ENVIRONMENT = "capture_environment.raw.json"
OUTCOME = "outcome.json"


def utc() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def write_bytes_atomic(path: Path, data: bytes) -> None:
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


def write_json_atomic(path: Path, obj: dict) -> None:
    write_bytes_atomic(path, (json.dumps(obj, indent=1, sort_keys=False) + "\n").encode())


def first_line(cmd: list[str]) -> str | None:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=5, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    text = (r.stdout or r.stderr).strip().splitlines()
    return text[0] if r.returncode == 0 and text else None


def memory_total_bytes() -> int | None:
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal:"):
                return int(line.split()[1]) * 1024
    except (OSError, ValueError, IndexError):
        pass
    return None


def capture_environment(cwd: Path) -> dict:
    """Facts observable without contacting a network or running a reproduction."""
    usage = shutil.disk_usage(cwd)
    return {
        "schema": RAW_ENV_SCHEMA,
        "what": "one operator-machine environment observation made before one capture; "
                "raw input to a reviewed manifest, not reproduction evidence",
        "captured_at_utc": utc(),
        "machine": {
            "os_name": platform.system(),
            "os_release": platform.release(),
            "machine_arch": platform.machine(),
            "cpu_logical_count": os.cpu_count(),
            "memory_total_bytes": memory_total_bytes(),
        },
        "software": {
            "python_version": platform.python_version(),
            "python_implementation": platform.python_implementation(),
            "git_version": first_line(["git", "--version"]),
            "uv_version": first_line(["uv", "--version"]),
            "docker_version": first_line(["docker", "--version"]),
            "tesseract_version": first_line(["tesseract", "--version"]),
        },
        "resources": {
            "filesystem_free_bytes_at_capture_start": usage.free,
            "filesystem_total_bytes_at_capture_start": usage.total,
        },
        "privacy": {
            "hostname_recorded": False,
            "username_recorded": False,
            "network_identity_recorded": False,
            "absolute_home_path_recorded": False,
        },
        "operator_declarations_still_required": [
            "independence and conflicts of interest",
            "which setup steps used the network",
            "whether the container run had networking disabled",
            "CPU and worker limits actually chosen",
        ],
    }


class Journal:
    def __init__(self, path: Path, run_id: str):
        self.path = path
        self.run_id = run_id
        self._lock = threading.Lock()
        path.parent.mkdir(parents=True, exist_ok=True)

    def event(self, event: str, **payload) -> None:
        row = {"schema": EVENT_SCHEMA, "run_id": self.run_id, "time_utc": utc(),
               "event": event, **payload}
        data = json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n"
        with self._lock, self.path.open("a", encoding="utf-8") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())


class FileLock:
    def __init__(self, path: Path):
        self.path = path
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
        fh.write((json.dumps({"schema": RUN_SCHEMA, "pid": os.getpid(),
                              "started_utc": utc()}, sort_keys=True) + "\n").encode())
        fh.flush()
        os.fsync(fh.fileno())
        self._fh = fh
        return True

    def release(self) -> None:
        if self._fh is not None:
            fcntl.flock(self._fh.fileno(), fcntl.LOCK_UN)
            self._fh.close()
            self._fh = None


def lock_held(path: Path) -> bool:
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


def scan_run(run_dir: Path) -> dict:
    run_dir = Path(run_dir)
    events, malformed = read_jsonl(run_dir / RUN_EVENTS)
    terminal = next((r for r in reversed(events)
                     if r.get("event") in ("run_finished", "run_interrupted", "run_error")), None)
    held = lock_held(run_dir / RUN_LOCK)
    if terminal is None:
        classification = "active" if held else "interrupted_no_terminal_event"
    elif terminal["event"] == "run_finished":
        classification = f"completed_exit_{terminal.get('command_exit_code')}"
    elif terminal["event"] == "run_interrupted":
        classification = "interrupted_marked"
    else:
        classification = "error_marked"
    out = {
        "schema": "malha.thirdparty_capture_scan/1",
        "classification": classification,
        "run_lock_held": held,
        "terminal_event": terminal,
        "events": len(events),
        "journal_malformed_rows": malformed,
        "files": {},
    }
    for name in (RUN_MANIFEST, RUN_EVENTS, COMMAND_LOG, RAW_ENVIRONMENT, OUTCOME):
        p = run_dir / name
        if p.is_file():
            out["files"][name] = {"sha256": sha256_file(p), "bytes": p.stat().st_size}
    if (run_dir / OUTCOME).is_file():
        try:
            out["outcome"] = json.loads((run_dir / OUTCOME).read_text())
        except ValueError:
            out["outcome"] = {"malformed": True}
    return out


def _heartbeat(stop: threading.Event, journal: Journal, seconds: float) -> None:
    while not stop.wait(seconds):
        journal.event("heartbeat", note="the capture wrapper was alive; command output may still be quiet")


def run_capture(run_dir: Path, argv: list[str], heartbeat: float, cwd: Path | None = None) -> int:
    if not argv:
        print("thirdparty_capture run: no command after --", file=sys.stderr)
        return 2
    if heartbeat <= 0:
        print("thirdparty_capture run: heartbeat must be positive", file=sys.stderr)
        return 2
    run_dir = Path(run_dir)
    cwd = Path(cwd) if cwd is not None else Path.cwd()
    if not cwd.is_dir():
        print("thirdparty_capture run: --cwd is not a directory", file=sys.stderr)
        return 3
    if run_dir.exists() and any(run_dir.iterdir()):
        print(f"thirdparty_capture run: {run_dir} is not empty; refusing to merge runs", file=sys.stderr)
        return 3
    run_dir.mkdir(parents=True, exist_ok=True)
    env_obj = capture_environment(cwd)
    write_json_atomic(run_dir / RAW_ENVIRONMENT, env_obj)
    lock = FileLock(run_dir / RUN_LOCK)
    if not lock.acquire():
        print("thirdparty_capture run: run.lock is held; refusing a second writer", file=sys.stderr)
        return 3
    run_id = uuid.uuid4().hex
    journal = Journal(run_dir / RUN_EVENTS, run_id)
    manifest = {
        "schema": RUN_SCHEMA,
        "run_id": run_id,
        "started_utc": utc(),
        "argv": argv,
        "heartbeat_seconds": heartbeat,
        "capture_wrapper": "scripts/thirdparty_capture.py",
        "boundary": "a durable capture of one command; not itself reproduction or third-party evidence",
    }
    write_json_atomic(run_dir / RUN_MANIFEST, manifest)
    journal.event("run_started", argv=argv, heartbeat_seconds=heartbeat)
    stop = threading.Event()
    pulse = threading.Thread(target=_heartbeat, args=(stop, journal, heartbeat), daemon=True)
    interrupted = False
    rc = None
    try:
        with (run_dir / COMMAND_LOG).open("wb") as log:
            journal.event("command_started", argv=argv)
            pulse.start()
            proc = subprocess.Popen(argv, stdout=log, stderr=subprocess.STDOUT, cwd=cwd)
            try:
                rc = proc.wait()
            except KeyboardInterrupt:
                interrupted = True
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                rc = proc.returncode
            finally:
                stop.set()
                pulse.join(timeout=2)
        journal.event("command_finished", exit_code=rc)
    except (OSError, ValueError, subprocess.SubprocessError, RuntimeError) as exc:
        # durable evidence of the wrapper's own failure
        stop.set()
        journal.event("run_error", error_type=type(exc).__name__)
        lock.release()
        return 1
    if interrupted:
        journal.event("run_interrupted", command_exit_code=rc,
                      note="the operator interrupted the capture; no partial pass is claimed")
        terminal = "run_interrupted"
    else:
        journal.event("run_finished", command_exit_code=rc)
        terminal = "run_finished"
    outcome = {
        "schema": "malha.thirdparty_capture_outcome/1",
        "run_id": run_id,
        "terminal_event": terminal,
        "command_exit_code": rc,
        "files": {name: {"sha256": sha256_file(run_dir / name), "bytes": (run_dir / name).stat().st_size}
                  for name in (RUN_MANIFEST, RUN_EVENTS, COMMAND_LOG, RAW_ENVIRONMENT)
                  if (run_dir / name).is_file()},
        "boundary": "capture metadata only; classify the command's own receipt separately",
    }
    write_json_atomic(run_dir / OUTCOME, outcome)
    lock.release()
    return int(rc if rc is not None else 1)


def cmd_environment(a) -> int:
    out = Path(a.out)
    write_json_atomic(out, capture_environment(Path.cwd()))
    print(f"thirdparty_capture environment: wrote {out}; raw observation only, not evidence")
    return 0


def cmd_run(a) -> int:
    return run_capture(Path(a.run_dir), a.command, a.heartbeat, Path(a.cwd) if a.cwd else None)


def cmd_scan(a) -> int:
    print(json.dumps(scan_run(Path(a.run_dir)), indent=1, sort_keys=False))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("environment")
    e.add_argument("out")
    e.set_defaults(fn=cmd_environment)
    r = sub.add_parser("run")
    r.add_argument("run_dir")
    r.add_argument("--heartbeat", type=float, default=30.0,
                   help="seconds between durable liveness rows; use a small value only in tests")
    r.add_argument("--cwd", help="directory the captured command runs in; default is the caller's working directory")
    r.add_argument("command", nargs="+",
                   help="use -- before the command; the command is run once")
    r.set_defaults(fn=cmd_run)
    s = sub.add_parser("scan")
    s.add_argument("run_dir")
    s.set_defaults(fn=cmd_scan)
    a = ap.parse_args()
    if getattr(a, "command", None) and a.command and a.command[0] == "--":
        a.command = a.command[1:]
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
