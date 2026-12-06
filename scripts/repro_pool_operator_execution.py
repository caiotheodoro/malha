"""One-command operator execution and artifact binding for exact-head container packets.

    uv run python scripts/repro_pool_operator_execution.py plan
    uv run python scripts/repro_pool_operator_execution.py local-sample \
        --execute --workdir results/generated/repro_pool_operator_w18
    uv run python scripts/repro_pool_operator_execution.py bind-local \
        --packet <sample-packet-dir> --receipt <container-receipt> --out <binding.json>
    uv run python scripts/repro_pool_operator_execution.py check

D264 made the packet executable preparation. This script makes the operator path one
explicit command while keeping the evidence boundary narrow:

* without `--execute` every execution subcommand is a dry run and contacts nothing;
* `local-sample` creates a scratch exact-checkout clone, builds the exact image when
  it is absent, runs only the sample scope in Docker with `--network none`, binds the
  resulting receipt to the wave-18 sample packet, and can preserve the receipt under
  `results/repro/pool_env/` for integration;
* `hosted` is the manual GitHub-hosted route. It dispatches nothing unless `--execute`
  is present, and the full scope additionally requires the literal confirmation. It
  waits for the run, downloads exactly the packet artifact, observes the Actions run,
  and writes the D264 binding. A hosted run is still never third-party execution;
* `check` is offline. It validates the committed local execution report, local binding
  and preserved sample receipt without Docker, GitHub, Tesseract or world regeneration.

Nothing here runs the full pool in the worker phase. A local sample receipt is one
machine's exact-commit sample evidence only; it is not full-pool, hosted or third-party
evidence and never extends to another commit or machine.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D273"
LANE = "fullpool-container-operator-execution"
SCHEMA_LOCAL_BINDING = "malha.repro_pool_local_container_binding/1"
SCHEMA_REPORT = "malha.repro_pool_operator_execution/1"
DEFAULT_OPERATOR_ROOT = ROOT / "results" / "repro" / "pool_env" / "operator_execution_w18"
DEFAULT_REPORT = DEFAULT_OPERATOR_ROOT / "OPERATOR_EXECUTION.json"
DEFAULT_BINDING = DEFAULT_OPERATOR_ROOT / "LOCAL_BINDING.json"
DEFAULT_RECEIPT = ROOT / "results" / "repro" / "pool_env" / "container_receipt_w18_operator_sample.json"
DEFAULT_WORKDIR = ROOT / "results" / "generated" / "repro_pool_operator_w18"
EXIT_REFUSED = 3


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


P = _load("repro_pool_execution_packet_for_operator", ROOT / "scripts" / "repro_pool_execution_packet.py")
C = P.C


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _json_text(obj) -> str:
    return json.dumps(obj, indent=1, sort_keys=False) + "\n"


def _utcnow() -> str:
    return dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _run(argv: list[str], *, cwd: Path | None = None, env: dict | None = None,
         timeout: int | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(argv, cwd=cwd, env=env, capture_output=True, text=True,
                          timeout=timeout, check=False)


def _write_bytes_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    finally:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass


def _write_json_atomic(path: Path, obj) -> str:
    text = _json_text(obj)
    _write_bytes_atomic(path, text.encode())
    return _sha256(text.encode())


def _git(*args: str, cwd: Path = ROOT) -> str | None:
    r = _run(["git", *args], cwd=cwd)
    return r.stdout.strip() if r.returncode == 0 else None


def _load_packet(packet_dir: Path) -> tuple[dict | None, list[str]]:
    try:
        packet = json.loads((packet_dir / "EXECUTION_PACKET.json").read_text())
    except (OSError, json.JSONDecodeError) as exc:
        return None, [f"packet cannot be read: {exc}"]
    return packet, P.packet_semantic_problems(packet)


def _path_for_report(path: Path) -> str:
    """A stable non-home path in a report. Absolute machine paths are never evidence."""
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return "<outside-repository>" + "/" + path.name


def _clean_machine_paths(text: str) -> str:
    text = text.replace(str(ROOT), "<repository>")
    return re.sub(r"(?:/home/|/Users/)[^\s'\"]+", "<machine-path>", text)


def _step(name: str, argv: list[str], r: subprocess.CompletedProcess, *,
          cwd: Path | None = None) -> dict:
    # argv/cwd and output tails can contain machine-local scratch paths. The durable
    # report records the logical command shape, not the absolute path, so the artifact
    # stays portable and privacy-clean while the ignored scratch keeps the full logs.
    shown = [_clean_machine_paths(str(x)) for x in argv]
    return {
        "name": name,
        "argv": shown,
        "cwd": "<scratch-checkout>" if cwd and "results/generated" in str(cwd) else (
            "<repository>" if cwd == ROOT else None),
        "exit_code": r.returncode,
        "stdout_tail": [_clean_machine_paths(x) for x in r.stdout.strip().splitlines()[-3:]],
        "stderr_tail": [_clean_machine_paths(x) for x in r.stderr.strip().splitlines()[-3:]],
    }


# ---------------------------------------------------------------- local binding

def local_binding_problems(packet: dict, receipt: dict) -> list[str]:
    """Why a local container receipt cannot bind to one execution packet."""
    bad = P.packet_semantic_problems(packet) if isinstance(packet, dict) else ["packet is not an object"]
    if not isinstance(receipt, dict):
        return bad + ["receipt is not an object"]
    try:
        commit = packet["reference"]["commit"]
        scope = packet["pool_scope"]
        required = packet["required_receipt"]["outcome"]
    except (KeyError, TypeError):
        return bad + ["the packet lacks the structure needed for local binding"]
    receipt_bad = C.receipt_problems(receipt)
    bad += [f"container receipt: {x}" for x in receipt_bad]
    if not receipt_bad:
        repo_bad, _notes = C.repository_problems(receipt)
        bad += [f"container receipt against the repository: {x}" for x in repo_bad]
    runner = receipt.get("runner") or {}
    packet_harness = ((packet.get("reference") or {}).get("harness") or {}).get("sha256")
    comparisons = {
        "receipt commit": (receipt.get("git_commit"), commit),
        "receipt scope": (receipt.get("pool_scope"), scope),
        "receipt outcome": (receipt.get("outcome"), required),
        "harness script": (receipt.get("harness_script_sha256"), packet_harness),
        "runner kind": (runner.get("kind"), "local"),
    }
    for name, (got, want) in comparisons.items():
        if got != want:
            bad.append(f"{name} is {got!r}, not {want!r}")
    if runner.get("github") is not None:
        bad.append("a local binding receipt carries GitHub runner metadata")
    inner_runner = ((receipt.get("inner_receipt") or {}).get("runner") or {}).get("kind")
    if inner_runner != "local":
        bad.append(f"inner runner kind is {inner_runner!r}, not 'local'")
    run = receipt.get("run") or {}
    image = receipt.get("image") or {}
    if run.get("network") != "none":
        bad.append("the receipt does not record network none")
    if not image.get("id") or run.get("image_reference") != image.get("id"):
        bad.append("the receipt does not use the exact inspected image id")
    if (receipt.get("claim") or {}).get("hosted_run") is not False:
        bad.append("the receipt claim does not exclude hosted execution")
    if (receipt.get("claim") or {}).get("full_pool_reproduction") and scope != "full":
        bad.append("a non-full packet receipt claims full-pool reproduction")
    return bad


def build_local_binding(packet_dir: Path, receipt_path: Path, *, tracked: bool = False) -> dict:
    packet_bytes = (packet_dir / "EXECUTION_PACKET.json").read_bytes()
    receipt_bytes = receipt_path.read_bytes()
    packet = json.loads(packet_bytes.decode())
    receipt = json.loads(receipt_bytes.decode())
    bad = local_binding_problems(packet, receipt)
    if bad:
        raise ValueError("; ".join(bad))
    outcome = receipt["outcome"]
    scope = packet["pool_scope"]
    full = outcome == "reproduced_full" and scope == "full"
    return {
        "schema": SCHEMA_LOCAL_BINDING,
        "decision": DECISION,
        "what": "offline binding of a local container receipt to one exact execution packet; "
                "scope and machine boundaries only, never hosted or third-party typing",
        "packet": {"file": "EXECUTION_PACKET.json", "sha256": _sha256(packet_bytes),
                   "commit": packet["reference"]["commit"], "scope": scope},
        "receipt": {"file": receipt_path.name, "sha256": _sha256(receipt_bytes),
                    "outcome": outcome, "harness_version": receipt.get("harness_version")},
        "classification": (
            "self_reported_local_exact_commit_container_receipt_"
            + ("tracked_not_third_party" if tracked else "not_tracked_not_third_party")),
        "self_reported_by_execution_machine": True,
        "counts_as": {
            "local_exact_commit_container_reproduction": True,
            "local_full_pool_container_reproduction": full,
            "hosted_execution": False,
            "third_party_execution": False,
            "tracked_repository_evidence": tracked,
        },
        "reading": [
            "The binding says the receipt matches the packet's exact commit, scope, outcome and harness bytes.",
            "The runner is local and self-reported by the machine that ran it; it is not GitHub-hosted and never third-party confirmation.",
            "A sample binding never counts as full-pool reproduction; binding alone neither commits nor promotes a receipt.",
        ],
    }


def cmd_bind_local(a) -> int:
    try:
        report = build_local_binding(Path(a.packet), Path(a.receipt), tracked=a.tracked)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"repro_pool_operator_execution bind-local: refused: {exc}", file=sys.stderr)
        return 1
    out = Path(a.out)
    _write_json_atomic(out, report)
    print(f"repro_pool_operator_execution bind-local: wrote {out}; classification "
          f"{report['classification']}; local scope only, never hosted or third-party")
    return 0


# ------------------------------------------------------------- execution reports

def _display_path(path: Path) -> str:
    """The command path as an operator run from the repository root writes it."""
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def local_command(workdir: Path, cpus: int, workers: int,
                  packet_dir: Path | None = None, install_receipt: Path | None = None,
                  binding_out: Path | None = None, report_out: Path | None = None) -> list[str]:
    cmd = ["uv", "run", "python", "scripts/repro_pool_operator_execution.py", "local-sample",
           "--execute", "--workdir", _display_path(workdir), "--cpus", str(cpus),
           "--workers", str(workers)]
    if packet_dir is not None and packet_dir.resolve() != (P.DEFAULT_PACKET_ROOT / "sample").resolve():
        cmd += ["--packet", _display_path(packet_dir)]
    for option, path, default in (
            ("--install-receipt", install_receipt, DEFAULT_RECEIPT),
            ("--binding-out", binding_out, DEFAULT_BINDING),
            ("--report-out", report_out, DEFAULT_REPORT)):
        if path is not None and Path(path).resolve() != default.resolve():
            cmd += [option, _display_path(Path(path).resolve())]
    return cmd


def hosted_command(scope: str, outdir: Path) -> list[str]:
    cmd = ["uv", "run", "python", "scripts/repro_pool_operator_execution.py", "hosted",
           "--scope", scope, "--execute", "--outdir", _display_path(outdir)]
    if scope == "full":
        cmd += ["--confirm-full", P.FULL_CONFIRMATION]
    return cmd


def print_plan() -> None:
    print("one-command local exact-wave-18-head sample rehearsal (never full pool):")
    print("  " + shlex.join(local_command(DEFAULT_WORKDIR, 2, 2)))
    print("one-command manual hosted sample execution and artifact binding:")
    print("  " + shlex.join(hosted_command("sample", ROOT / "results" / "generated" / "hosted_sample_w18")))
    print("one-command manual hosted full-pool execution and artifact binding (operator-only explicit confirmation):")
    print("  " + shlex.join(hosted_command("full", ROOT / "results" / "generated" / "hosted_full_w18")))
    print("dry-run only: nothing was dispatched, built, started, downloaded or regenerated by `plan`")


def evidence_boundary(executed: bool) -> dict:
    return {
        "is_container_execution": executed,
        "is_sample_scope": True,
        "is_full_pool_reproduction": False,
        "is_hosted_execution": False,
        "is_third_party_execution": False,
        "extends_to_later_commits": False,
        "extends_to_other_machines": False,
    }


def build_operator_report(*, mode: str, execution_state: str, packet: dict, steps: list[dict],
                          receipt_path: Path | None, binding_path: Path | None,
                          started: str, finished: str, cpus: int | None = None,
                          workers: int | None = None, hosted_run_id: str | None = None,
                          workdir: Path | None = None, packet_dir: Path | None = None,
                          report_out: Path | None = None) -> dict:
    receipt = json.loads(receipt_path.read_text()) if receipt_path and receipt_path.is_file() else None
    binding = json.loads(binding_path.read_text()) if binding_path and binding_path.is_file() else None
    inner = (receipt or {}).get("inner_receipt") or {}
    pc = inner.get("pool_check") or {}
    runner = (receipt or {}).get("runner") or {}
    local = mode == "local_sample"
    outcome = (receipt or {}).get("outcome")
    full = outcome == "reproduced_full" and packet.get("pool_scope") == "full"
    hosted = mode.startswith("hosted")
    boundary = evidence_boundary(bool(receipt))
    boundary["is_full_pool_reproduction"] = full
    boundary["is_hosted_execution"] = hosted and bool(receipt)
    boundary["is_sample_scope"] = packet.get("pool_scope") == "sample"
    counts = dict((binding or {}).get("counts_as") or {})
    if receipt is not None and not counts:
        counts = {
            "local_exact_commit_container_reproduction": local,
            "local_full_pool_container_reproduction": local and full,
            "hosted_execution": hosted,
            "third_party_execution": False,
            "tracked_repository_evidence": False,
        }
    packet_path = packet_dir or (P.DEFAULT_PACKET_ROOT / packet["pool_scope"])
    return {
        "schema": SCHEMA_REPORT,
        "decision": DECISION,
        "lane": LANE,
        "what": "operator execution report for one exact packet scope; the receipt and binding "
                "carry the evidence, while this report binds command, artifacts and boundaries",
        "mode": mode,
        "execution_state": execution_state,
        "reference": {"label": packet["reference"]["label"], "commit": packet["reference"]["commit"],
                      "tree": packet["reference"]["tree"]},
        "packet": {"path": _path_for_report(packet_path),
                   "scope": packet["pool_scope"]},
        "operator_command": {
            "one_command": shlex.join(local_command(workdir or DEFAULT_WORKDIR, cpus or 2, workers or 2,
                                                     packet_dir=packet_path, install_receipt=receipt_path,
                                                     binding_out=binding_path, report_out=report_out))
            if local else shlex.join(hosted_command(packet["pool_scope"], ROOT / "results" / "generated" / ("hosted_" + packet["pool_scope"] + "_w18"))),
            "required_explicit_execute": True,
            "worker_phase_executed_full_pool": False,
        },
        "execution": {"started_utc": started, "finished_utc": finished,
                      "scratch_policy": "the exact-checkout clone and harness logs stay in gitignored scratch; machine paths are not evidence",
                      "cpus": cpus, "workers": workers, "hosted_run_id": hosted_run_id,
                      "steps": steps},
        "artifacts": {
            "receipt": None if receipt_path is None or not receipt_path.is_file() else {
                "path": _path_for_report(receipt_path), "sha256": _sha256(receipt_path.read_bytes())},
            "binding": None if binding_path is None or not binding_path.is_file() else {
                "path": _path_for_report(binding_path), "sha256": _sha256(binding_path.read_bytes())},
        },
        "result": None if receipt is None else {
            "outcome": outcome,
            "pool_scope": receipt.get("pool_scope"),
            "runner_kind": runner.get("kind"),
            "worlds_regenerated": pc.get("worlds_regenerated", 0),
            "worlds_matching": pc.get("worlds_matching", 0),
            "image_id": ((receipt.get("image") or {}).get("id")),
            "container_network": ((receipt.get("run") or {}).get("network")),
        },
        "evidence_boundary": boundary,
        "counts_as": counts,
        "reading": [
            "The command executed the packet's sample scope only when the result says so; this report never turns a sample into full-pool evidence.",
            "A local receipt is self-reported by one machine; a hosted receipt is GitHub-hosted only after observation and is never third-party execution.",
            "The exact commit, exact inspected image, networkless run and artifact hashes are the evidence links; machine-local scratch paths are not.",
        ],
    }


def report_problems(report: dict) -> list[str]:
    bad = []
    if report.get("schema") != SCHEMA_REPORT:
        bad.append("operator report schema mismatch")
    if report.get("decision") != DECISION:
        bad.append("operator report decision mismatch")
    boundary = report.get("evidence_boundary") or {}
    if boundary.get("is_full_pool_reproduction") is not False:
        bad.append("the committed operator report claims full-pool reproduction")
    if boundary.get("is_third_party_execution") is not False:
        bad.append("the committed operator report claims third-party execution")
    if boundary.get("extends_to_later_commits") is not False or boundary.get("extends_to_other_machines") is not False:
        bad.append("the committed operator report extends beyond its commit or machine")
    counts = report.get("counts_as") or {}
    if counts.get("local_full_pool_container_reproduction") or counts.get("third_party_execution"):
        bad.append("the counts block overclaims full-pool or third-party evidence")
    command = (report.get("operator_command") or {}).get("one_command") or ""
    if "--execute" not in command:
        bad.append("the one-command path is not explicitly opt-in")
    if " --full" in command or "scope full" in command or "--scope full" in command:
        bad.append("the committed sample operator report names a full-scope execution command")
    result = report.get("result") or {}
    if report.get("mode") == "local_sample":
        if report.get("execution_state") != "executed_local_sample_reproduced":
            bad.append("the committed local report is not a reproduced sample execution")
        if result.get("outcome") != "reproduced_sample" or result.get("pool_scope") != "sample":
            bad.append("the local report outcome/scope is not reproduced_sample/sample")
        if result.get("runner_kind") != "local":
            bad.append("the local report runner is not local")
        if boundary.get("is_hosted_execution") is not False:
            bad.append("the local report claims hosted execution")
    return bad


# ------------------------------------------------------------- local execution

def _git_ok(argv: list[str], cwd: Path) -> subprocess.CompletedProcess:
    return _run(["git", *argv], cwd=cwd)


def ultimate_clone_source(root: Path = ROOT) -> Path:
    """The end of a local alternates chain, for a scratch clone the container can mount.

    `git clone --shared` of a shared clone otherwise nests alternates. The container
    harness mounts the first alternate only, so a nested chain makes git inside the
    container unable to read objects. Cloning the ultimate object-source repository
    keeps the scratch clone small without that nested chain. A normal clone has no
    alternates and is its own source.
    """
    current = root
    for _ in range(8):
        if (current / ".git").is_dir():
            objects = current / ".git" / "objects"
        else:
            objects = current / "objects"
        alternates = objects / "info" / "alternates"
        if not alternates.is_file():
            return current
        rows = [ln.strip() for ln in alternates.read_text().splitlines()
                if ln.strip() and not ln.startswith("#")]
        if not rows:
            return current
        target = Path(rows[0])
        if not target.is_absolute():
            target = (objects / target).resolve()
        if target.name != "objects":
            return current
        parent = target.parent
        current = parent.parent if parent.name == ".git" else parent
    return current


def prepare_exact_checkout(commit: str, checkout: Path, steps: list[dict]) -> bool:
    if checkout.exists():
        if not (checkout / ".git").is_dir():
            print(f"local-sample: refusing existing non-clone at {checkout}", file=sys.stderr)
            return False
        head = _git("rev-parse", "HEAD", cwd=checkout)
        dirty = _git("status", "--porcelain", "--untracked-files=no", cwd=checkout) or ""
        if head != commit or dirty:
            print("local-sample: refusing existing checkout that is not clean at the packet commit",
                  file=sys.stderr)
            return False
        return True
    checkout.parent.mkdir(parents=True, exist_ok=True)
    source = ultimate_clone_source()
    r = _git_ok(["clone", "--shared", "--no-checkout", str(source), str(checkout)], cwd=ROOT)
    steps.append(_step("clone_exact_objects", ["git", "clone", "--shared", "--no-checkout", "<object-source>", "<scratch-checkout>"], r, cwd=ROOT))
    if r.returncode != 0:
        return False
    r = _git_ok(["checkout", "--detach", commit], cwd=checkout)
    steps.append(_step("checkout_exact_commit", ["git", "checkout", "--detach", commit], r, cwd=checkout))
    return r.returncode == 0


def cmd_local_sample(a) -> int:
    packet_dir = Path(a.packet).resolve()
    packet, bad = _load_packet(packet_dir)
    if bad or packet is None:
        for x in bad:
            print(f"local-sample: packet refused: {x}", file=sys.stderr)
        return 1
    if packet.get("pool_scope") != "sample":
        print("local-sample: refusing a non-sample packet; the worker lane never executes full pool",
              file=sys.stderr)
        return EXIT_REFUSED
    if a.cpus < 1 or a.workers < 1:
        print("local-sample: cpus and workers must be positive", file=sys.stderr)
        return 2
    cmd = local_command(Path(a.workdir), a.cpus, a.workers, packet_dir=packet_dir,
                        install_receipt=Path(a.install_receipt), binding_out=Path(a.binding_out),
                        report_out=Path(a.report_out))
    if not a.execute:
        print("dry run only; no clone, image, container or world was created")
        print(shlex.join(cmd))
        print("run exactly that command to execute the sample-only local container rehearsal")
        return 0

    started = _utcnow()
    steps: list[dict] = []
    workdir = Path(a.workdir).resolve()
    checkout = workdir / "repo"
    commit = packet["reference"]["commit"]
    if _git("cat-file", "-e", f"{commit}^{{commit}}") is None:
        print(f"local-sample: exact packet commit {commit} is not in this clone", file=sys.stderr)
        return EXIT_REFUSED
    if not prepare_exact_checkout(commit, checkout, steps):
        print("local-sample: exact scratch checkout could not be prepared; no container was started",
              file=sys.stderr)
        return EXIT_REFUSED

    harness = checkout / "scripts" / "repro_pool_container.py"
    py = sys.executable
    r = _run([py, str(harness), "preflight", "--json"], cwd=checkout)
    steps.append(_step("container_run_preflight", ["<python-3.12>", "scripts/repro_pool_container.py", "preflight", "--json"], r, cwd=checkout))
    verdict = None
    try:
        verdict = json.loads(r.stdout).get("verdict")
    except json.JSONDecodeError:
        pass
    if r.returncode not in (0, EXIT_REFUSED):
        print("local-sample: preflight itself failed; no container was started", file=sys.stderr)
        return 1
    if verdict == "no_image":
        r = _run([py, str(harness), "build"], cwd=checkout)
        steps.append(_step("build_exact_image", ["<python-3.12>", "scripts/repro_pool_container.py", "build"], r, cwd=checkout))
        if r.returncode != 0:
            print("local-sample: exact image build failed or was refused; no container was started",
                  file=sys.stderr)
            return r.returncode
    elif verdict != "ready":
        print(f"local-sample: host preflight refused ({verdict}); no image build was attempted",
              file=sys.stderr)
        return EXIT_REFUSED

    scratch_receipt = workdir / "local_container_receipt.json"
    r = _run([py, str(harness), "run", "--cpus", str(a.cpus), "--workers", str(a.workers),
              "--out", str(scratch_receipt)], cwd=checkout)
    steps.append(_step("run_sample_container", ["<python-3.12>", "scripts/repro_pool_container.py", "run",
                                                "--cpus", str(a.cpus), "--workers", str(a.workers),
                                                "--out", "<scratch-receipt>"], r, cwd=checkout))
    finished = _utcnow()
    if not scratch_receipt.is_file():
        print("local-sample: the harness left no receipt; nothing is installed or claimed", file=sys.stderr)
        return 1
    receipt = json.loads(scratch_receipt.read_text())
    bad_receipt = local_binding_problems(packet, receipt)
    if bad_receipt:
        print("local-sample: receipt does not bind to the sample packet: " + "; ".join(bad_receipt),
              file=sys.stderr)
        return 1

    install_receipt = Path(a.install_receipt).resolve()
    _write_bytes_atomic(install_receipt, scratch_receipt.read_bytes())
    binding = build_local_binding(packet_dir, install_receipt, tracked=True)
    binding_out = Path(a.binding_out).resolve()
    _write_json_atomic(binding_out, binding)
    state = "executed_local_sample_reproduced" if receipt.get("outcome") == "reproduced_sample" else "executed_local_sample_not_reproduced"
    report = build_operator_report(mode="local_sample", execution_state=state, packet=packet,
                                   steps=steps, receipt_path=install_receipt,
                                   binding_path=binding_out, started=started, finished=finished,
                                   cpus=a.cpus, workers=a.workers, workdir=workdir,
                                   packet_dir=packet_dir, report_out=Path(a.report_out).resolve())
    report_out = Path(a.report_out).resolve()
    _write_json_atomic(report_out, report)
    print(f"local-sample: {receipt.get('outcome')}; receipt installed at {install_receipt}; "
          f"binding at {binding_out}; report at {report_out}")
    print("boundary: local exact-commit sample evidence only; not full-pool, hosted or third-party evidence")
    return 0 if receipt.get("outcome") == "reproduced_sample" else 1


# ------------------------------------------------------------- hosted execution

def _parse_gh_time(text: str) -> dt.datetime | None:
    try:
        return dt.datetime.fromisoformat(text)
    except (ValueError, AttributeError):
        return None


def _gh(argv: list[str], **kw) -> subprocess.CompletedProcess:
    return _run(["gh", *argv], **kw)


def discover_hosted_run(packet: dict, *, since: dt.datetime, attempts: int, delay: float) -> str | None:
    """Newest workflow_dispatch row for the exact commit/ref after `since`, using gh only."""
    d = packet["manual_hosted_dispatch"]
    for _ in range(max(1, attempts)):
        r = _gh(["run", "list", "--workflow", P.WORKFLOW_NAME, "--branch", d["dispatch_ref"],
                 "--event", "workflow_dispatch", "--limit", "30", "--json",
                 "databaseId,headSha,createdAt"])
        if r.returncode == 0:
            try:
                rows = json.loads(r.stdout)
            except json.JSONDecodeError:
                rows = []
            candidates = []
            for row in rows if isinstance(rows, list) else []:
                created = _parse_gh_time(str(row.get("createdAt")))
                if row.get("headSha") == packet["reference"]["commit"] and created and created >= since:
                    candidates.append((created, str(row.get("databaseId"))))
            if candidates:
                return max(candidates)[1]
        time.sleep(delay)
    return None


def cmd_hosted(a) -> int:
    packet_dir = P.DEFAULT_PACKET_ROOT / a.scope
    packet, bad = _load_packet(packet_dir)
    if bad or packet is None:
        for x in bad:
            print(f"hosted: packet refused: {x}", file=sys.stderr)
        return 1
    outdir = Path(a.outdir)
    shown = hosted_command(a.scope, outdir)
    if not a.execute:
        print("dry run only; no workflow was dispatched, watched, downloaded or bound")
        print(shlex.join(shown))
        return 0
    if a.scope == "full" and a.confirm_full != P.FULL_CONFIRMATION:
        print("hosted: refusing full pool without the literal confirmation "
              f"{P.FULL_CONFIRMATION}", file=sys.stderr)
        return EXIT_REFUSED
    if a.scope != "full" and a.confirm_full:
        print("hosted: a full-pool confirmation on the sample scope is refused", file=sys.stderr)
        return EXIT_REFUSED

    started = _utcnow()
    started_dt = dt.datetime.now(dt.UTC) - dt.timedelta(seconds=30)
    steps: list[dict] = []
    d = packet["manual_hosted_dispatch"]
    remote = a.remote
    r = _run(["git", "ls-remote", remote, f"refs/heads/{d['dispatch_ref']}"], cwd=ROOT)
    steps.append(_step("verify_dispatch_ref", ["git", "ls-remote", remote, f"refs/heads/{d['dispatch_ref']}"], r, cwd=ROOT))
    actual = r.stdout.split()[0] if r.returncode == 0 and r.stdout.split() else None
    if actual != packet["reference"]["commit"]:
        print(f"hosted: refusing: {d['dispatch_ref']} is {actual}, not the packet commit", file=sys.stderr)
        return EXIT_REFUSED
    if shutil.which("gh") is None:
        print("hosted: refusing: gh is not on PATH; nothing was dispatched", file=sys.stderr)
        return EXIT_REFUSED

    dispatch = list(d["command"])
    r = _gh(dispatch[1:], cwd=ROOT)  # d['command'] begins with executable `gh`
    steps.append(_step("dispatch_manual_workflow", dispatch, r, cwd=ROOT))
    if r.returncode != 0:
        print("hosted: dispatch failed; no artifact binding is possible", file=sys.stderr)
        return r.returncode
    run_id = discover_hosted_run(packet, since=started_dt, attempts=a.discovery_attempts,
                                 delay=a.discovery_delay)
    if run_id is None:
        print("hosted: dispatch returned but no exact-head workflow_dispatch run was found; "
              "nothing was downloaded or claimed", file=sys.stderr)
        return 1

    watch = _gh(["run", "watch", run_id, "--exit-status"], cwd=ROOT)
    steps.append(_step("watch_hosted_run", ["gh", "run", "watch", run_id, "--exit-status"], watch, cwd=ROOT))
    outdir.mkdir(parents=True, exist_ok=True)
    obs_path = outdir / "run.json"
    obs = _gh(["api", f"repos/{P.GITHUB_REPOSITORY}/actions/runs/{run_id}"], cwd=ROOT)
    steps.append(_step("observe_actions_run", ["gh", "api", f"repos/{P.GITHUB_REPOSITORY}/actions/runs/{run_id}"], obs, cwd=ROOT))
    if obs.returncode == 0:
        _write_bytes_atomic(obs_path, obs.stdout.encode())
    if watch.returncode != 0 or obs.returncode != 0:
        print("hosted: the run or observation is not a completed success; no receipt is bound",
              file=sys.stderr)
        return 1

    artifact_dir = outdir / "artifact"
    artifact = d["artifact_name"].replace("<run-id>", run_id)
    dl = _gh(["run", "download", run_id, "--name", artifact, "--dir", str(artifact_dir)], cwd=ROOT)
    steps.append(_step("download_exact_artifact", ["gh", "run", "download", run_id, "--name", artifact,
                                                   "--dir", "<outdir>"], dl, cwd=ROOT))
    if dl.returncode != 0:
        print("hosted: exact artifact download failed; no receipt is bound", file=sys.stderr)
        return dl.returncode
    receipts = sorted(artifact_dir.rglob("hosted_container_receipt.json"))
    if len(receipts) != 1:
        print(f"hosted: expected exactly one hosted_container_receipt.json, found {len(receipts)}",
              file=sys.stderr)
        return 1
    receipt_path = receipts[0]
    bad_one, _notes, _r = C.check_one(receipt_path)
    if bad_one:
        print("hosted: container receipt refused: " + "; ".join(bad_one), file=sys.stderr)
        return 1
    binding_out = outdir / "HOSTED_BINDING.json"
    try:
        binding = P.build_binding(packet_dir, receipt_path, run_id=run_id, observation_path=obs_path)
    except ValueError as exc:
        print(f"hosted: binding refused: {exc}", file=sys.stderr)
        return 1
    _write_json_atomic(binding_out, binding)
    receipt = json.loads(receipt_path.read_text())
    state = "executed_hosted_" + a.scope + "_reproduced" if receipt.get("outcome") == packet["required_receipt"]["outcome"] else "executed_hosted_not_reproduced"
    report = build_operator_report(mode="hosted_" + a.scope, execution_state=state, packet=packet,
                                   steps=steps, receipt_path=receipt_path, binding_path=binding_out,
                                   started=started, finished=_utcnow(), hosted_run_id=run_id)
    report_out = outdir / "HOSTED_OPERATOR_EXECUTION.json"
    _write_json_atomic(report_out, report)
    print(f"hosted: wrote {binding_out} and {report_out}; classification {binding['classification']}; "
          "GitHub-hosted exact-scope evidence only, never third-party")
    return 0


# ---------------------------------------------------------------- offline check

def artifact_problems(report_path: Path = DEFAULT_REPORT, binding_path: Path = DEFAULT_BINDING,
                      receipt_path: Path = DEFAULT_RECEIPT,
                      packet_dir: Path | None = None) -> list[str]:
    bad = []
    for path, name in ((report_path, "operator report"), (binding_path, "local binding"),
                       (receipt_path, "preserved receipt")):
        if not path.is_file():
            bad.append(f"missing {name} at {_path_for_report(path)}")
    if bad:
        return bad
    try:
        report = json.loads(report_path.read_text())
        binding = json.loads(binding_path.read_text())
        receipt = json.loads(receipt_path.read_text())
    except json.JSONDecodeError as exc:
        return [f"an operator artifact is not JSON: {exc}"]
    bad += report_problems(report)
    if packet_dir is None:
        report_packet = (report.get("packet") or {}).get("path")
        if isinstance(report_packet, str) and report_packet:
            candidate = (ROOT / report_packet).resolve()
            try:
                candidate.relative_to(ROOT)
            except ValueError:
                bad.append("the report packet path escapes the repository")
                candidate = None
            if candidate is not None:
                packet_dir = candidate
        if packet_dir is None:
            packet_dir = P.DEFAULT_PACKET_ROOT / "sample"
    packet, packet_bad = _load_packet(Path(packet_dir))
    if packet_bad or packet is None:
        bad += [f"sample packet: {x}" for x in packet_bad]
    else:
        bad += local_binding_problems(packet, receipt)
        try:
            expected = build_local_binding(Path(packet_dir), receipt_path, tracked=True)
            if expected != binding:
                bad.append("LOCAL_BINDING.json is not the deterministic local binding of the preserved receipt")
        except ValueError as exc:
            bad.append(f"local binding cannot be rebuilt: {exc}")
    bad += [f"preserved receipt: {x}" for x in C.receipt_problems(receipt)]
    repo_bad, _notes = C.repository_problems(receipt)
    bad += [f"preserved receipt against repository: {x}" for x in repo_bad]
    receipt_sha = _sha256(receipt_path.read_bytes())
    binding_sha = _sha256(binding_path.read_bytes())
    artifacts = report.get("artifacts") or {}
    if (artifacts.get("receipt") or {}).get("sha256") != receipt_sha:
        bad.append("the report does not bind the exact preserved receipt bytes")
    if (artifacts.get("binding") or {}).get("sha256") != binding_sha:
        bad.append("the report does not bind the exact local-binding bytes")
    if (report.get("reference") or {}).get("commit") != receipt.get("git_commit"):
        bad.append("report and receipt commits differ")
    result = report.get("result") or {}
    inner = (receipt.get("inner_receipt") or {}).get("pool_check") or {}
    if result.get("worlds_regenerated") != inner.get("worlds_regenerated"):
        bad.append("report worlds_regenerated does not come from the receipt")
    if result.get("worlds_matching") != inner.get("worlds_matching"):
        bad.append("report worlds_matching does not come from the receipt")
    combined = report_path.read_text() + binding_path.read_text() + receipt_path.read_text()
    if "/home/" in combined or "/Users/" in combined:
        bad.append("an operator artifact holds a home path")
    return bad


def cmd_plan(a) -> int:
    print_plan()
    return 0


def cmd_check(a) -> int:
    bad = artifact_problems(Path(a.report), Path(a.binding), Path(a.receipt),
                            Path(a.packet).resolve() if a.packet else None)
    for x in bad:
        print(f"repro_pool_operator_execution check: {x}", file=sys.stderr)
    if bad:
        return 1
    report = json.loads(Path(a.report).read_text())
    result = report["result"]
    label = (report.get("reference") or {}).get("label", "the packet reference")
    print(f"repro_pool_operator_execution check: ok: {label} local sample execution "
          f"report/binding/receipt agree ({result['worlds_matching']} of "
          f"{result['worlds_regenerated']} regenerated sample worlds match); never full-pool, "
          "hosted or third-party evidence")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    p.set_defaults(fn=cmd_plan)

    l = sub.add_parser("local-sample")
    l.add_argument("--packet", default=str(P.DEFAULT_PACKET_ROOT / "sample"))
    l.add_argument("--workdir", default=str(DEFAULT_WORKDIR))
    l.add_argument("--install-receipt", default=str(DEFAULT_RECEIPT))
    l.add_argument("--binding-out", default=str(DEFAULT_BINDING))
    l.add_argument("--report-out", default=str(DEFAULT_REPORT))
    l.add_argument("--cpus", type=int, default=2)
    l.add_argument("--workers", type=int, default=2)
    l.add_argument("--execute", action="store_true")
    l.set_defaults(fn=cmd_local_sample)

    h = sub.add_parser("hosted")
    h.add_argument("--scope", choices=P.SCOPES, required=True)
    h.add_argument("--confirm-full", default="")
    h.add_argument("--outdir", default=str(ROOT / "results" / "generated" / "hosted_operator_w18"))
    h.add_argument("--remote", default="origin")
    h.add_argument("--discovery-attempts", type=int, default=30)
    h.add_argument("--discovery-delay", type=float, default=5.0)
    h.add_argument("--execute", action="store_true")
    h.set_defaults(fn=cmd_hosted)

    b = sub.add_parser("bind-local")
    b.add_argument("--packet", required=True)
    b.add_argument("--receipt", required=True)
    b.add_argument("--out", required=True)
    b.add_argument("--tracked", action="store_true")
    b.set_defaults(fn=cmd_bind_local)

    c = sub.add_parser("check")
    c.add_argument("--report", default=str(DEFAULT_REPORT))
    c.add_argument("--binding", default=str(DEFAULT_BINDING))
    c.add_argument("--receipt", default=str(DEFAULT_RECEIPT))
    c.add_argument("--packet", help="packet directory; default is read from the report")
    c.set_defaults(fn=cmd_check)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
