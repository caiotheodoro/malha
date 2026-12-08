"""Exact wave-22-head bounded local full-pool container evidence, without promotion.

    uv run python scripts/repro_pool_w22_currenthead_evidence.py write-static-inputs
    uv run python scripts/repro_pool_w22_currenthead_evidence.py local-full --execute \
        --workdir results/generated/repro_pool_w22_full
    uv run python scripts/repro_pool_w22_currenthead_evidence.py check

D310 first harvests the wave-22 lane's exact wave-21-head local sample evidence as
what it is: exact evidence of the wave-21 reference and, only because the pool inputs
are unchanged, current-input sample evidence at the wave-22 reference. It is never
exact wave-22 execution and is never generalized from sample scope to the full pool.

The execution evidence of this lane is the preserved full-scope receipt, local binding
and operator report for the wave-22 integrated head
`76a3876505b24e3b76c41c9696735d62ab21eb9f`. `local-full` is explicit and bounded by
its `--cpus`/`--workers` arguments. It creates a scratch exact-checkout clone, builds
the exact labelled image when absent, runs the full pool in Docker with network none,
installs the resulting receipt, and writes the binding/report. A dry run contacts
nothing. `install-local-full` is the offline intake path for a receipt already produced
by those same harness commands.

`check` is offline. It recomputes the packet, matrix and prior-sample harvest
byte-for-byte, validates the full-scope receipt/binding/report relationships, and keeps
the boundaries narrow: one local machine, the exact wave-22 commit, full-pool container
scope only. It never claims that this local execution was hosted execution,
third-party execution, another machine, or any later commit. A separate wave-24
GitHub-hosted sample row is classified as later current-input hosted evidence only;
it is not exact wave-22 execution or third-party evidence. It runs no docker,
contacts no GitHub API, runs no Tesseract and regenerates no world.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import shlex
import stat
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D310"
LANE = "container-fullpool-currenthead-evidence"
W22_INTEGRATED_HEAD = "76a3876505b24e3b76c41c9696735d62ab21eb9f"
W22_LABEL = "wave-22 integrated head"
W22_DISPATCH_REF = "hillclimb/w22-integrated-malha"
W21_INTEGRATED_HEAD = "16671503b1ac61336ab27584fafa1973010d8dcc"
PACKET_ROOT = ROOT / "results" / "repro" / "pool_env" / "execution_packet_w22"
MATRIX = ROOT / "results" / "repro" / "pool_env" / "container_evidence_matrix_w22.json"
RECEIPT = ROOT / "results" / "repro" / "pool_env" / "container_receipt_w22_operator_full.json"
OPERATOR_ROOT = ROOT / "results" / "repro" / "pool_env" / "operator_execution_w22_full"
REPORT = OPERATOR_ROOT / "FULL_OPERATOR_EXECUTION.json"
BINDING = OPERATOR_ROOT / "LOCAL_BINDING.json"
HARVEST = OPERATOR_ROOT / "PRIOR_SAMPLE_HARVEST.json"
W21_RECEIPT = ROOT / "results" / "repro" / "pool_env" / "container_receipt_w21_operator_sample.json"
W21_REPORT = ROOT / "results" / "repro" / "pool_env" / "operator_execution_w21" / "OPERATOR_EXECUTION.json"
DEFAULT_WORKDIR = ROOT / "results" / "generated" / "repro_pool_w22_full"
SCHEMA_REPORT = "malha.repro_pool_w22_full_container_execution/1"
SCHEMA_HARVEST = "malha.repro_pool_w22_prior_sample_harvest/1"
EXIT_REFUSED = 3


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


P = _load("repro_pool_execution_packet_for_w22", ROOT / "scripts" / "repro_pool_execution_packet.py")
O = _load("repro_pool_operator_execution_for_w22", ROOT / "scripts" / "repro_pool_operator_execution.py")
V = _load("repro_pool_evidence_for_w22", ROOT / "scripts" / "repro_pool_evidence.py")
C = P.C


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _json_text(obj) -> str:
    return json.dumps(obj, indent=1, sort_keys=False) + "\n"


def write_packet() -> None:
    files = P.build_bundle(commit=W22_INTEGRATED_HEAD, label=W22_LABEL,
                           dispatch_ref=W22_DISPATCH_REF)
    for rel, text in sorted(files.items()):
        path = PACKET_ROOT / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        if rel.endswith(".sh"):
            path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def write_matrix() -> None:
    matrix = V.build_matrix(W22_INTEGRATED_HEAD, W22_LABEL)
    MATRIX.parent.mkdir(parents=True, exist_ok=True)
    MATRIX.write_text(V.render(matrix))


def build_prior_sample_harvest() -> dict:
    """The deterministic harvest of the wave-22 lane's prior exact w21 sample row."""
    receipt_bytes = W21_RECEIPT.read_bytes()
    report_bytes = W21_REPORT.read_bytes()
    receipt = json.loads(receipt_bytes.decode())
    json.loads(report_bytes.decode())  # parse now: a corrupt source report is not harvested
    inner = (receipt.get("inner_receipt") or {}).get("pool_check") or {}
    changes = V.input_changes(str(receipt.get("git_commit")), W22_INTEGRATED_HEAD)
    if changes is None:
        relation = "commit_missing_from_clone"
    elif changes:
        relation = "inputs_changed_since_receipt"
    else:
        relation = "same_inputs_as_reference"
    own_exact = receipt.get("git_commit") == W21_INTEGRATED_HEAD
    return {
        "schema": SCHEMA_HARVEST,
        "decision": DECISION,
        "what": "the prior wave-22 exact wave-21-head local sample evidence harvested before "
                "the wave-22 full-pool run; classified, never generalized",
        "reference": {"label": W22_LABEL, "commit": W22_INTEGRATED_HEAD},
        "prior_evidence": {
            "receipt_path": str(W21_RECEIPT.relative_to(ROOT)),
            "receipt_sha256": _sha256(receipt_bytes),
            "operator_report_path": str(W21_REPORT.relative_to(ROOT)),
            "operator_report_sha256": _sha256(report_bytes),
            "git_commit": receipt.get("git_commit"),
            "outcome": receipt.get("outcome"),
            "pool_scope": receipt.get("pool_scope"),
            "runner_kind": (receipt.get("runner") or {}).get("kind"),
            "worlds_regenerated": inner.get("worlds_regenerated", 0),
            "worlds_matching": inner.get("worlds_matching", 0),
            "exact_reference_at_wave21_target": own_exact,
            "input_changes_at_wave22_reference": changes,
            "relation_to_wave22_reference": relation,
        },
        "harvest_boundary": {
            "counts_as_exact_wave22_execution": False,
            "counts_as_wave22_full_pool_reproduction": False,
            "sample_evidence_generalized_to_full_pool": False,
            "counts_as_hosted_execution": False,
            "counts_as_third_party_execution": False,
            "extends_to_other_machines": False,
        },
        "reading": [
            "The harvested row is exact local sample evidence of the wave-21 integrated head, because that is the commit its receipt names.",
            "When input_changes_at_wave22_reference is empty it is current-input sample evidence at the wave-22 reference, not exact wave-22 execution.",
            "A matching sample never implies the full pool; this lane measures the full pool separately or not at all.",
        ],
    }


def write_harvest() -> None:
    HARVEST.parent.mkdir(parents=True, exist_ok=True)
    HARVEST.write_text(_json_text(build_prior_sample_harvest()))


def packet_problems() -> list[str]:
    return P.bundle_problems(PACKET_ROOT, commit=W22_INTEGRATED_HEAD,
                             label=W22_LABEL, dispatch_ref=W22_DISPATCH_REF)


def matrix_problems() -> list[str]:
    return V.check_matrix(MATRIX)


def harvest_problems() -> list[str]:
    if not HARVEST.is_file():
        return [f"missing prior-sample harvest at {HARVEST.relative_to(ROOT)}"]
    try:
        got = json.loads(HARVEST.read_text())
        expected = build_prior_sample_harvest()
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        return [f"the prior-sample harvest cannot be read or rebuilt: {exc}"]
    bad = [] if got == expected else ["the prior-sample harvest is not the deterministic rendering of the w21 artifacts and git inputs"]
    prior = got.get("prior_evidence") or {}
    boundary = got.get("harvest_boundary") or {}
    if prior.get("git_commit") != W21_INTEGRATED_HEAD:
        bad.append("the harvest does not name the wave-21 integrated head as its receipt commit")
    if prior.get("outcome") != "reproduced_sample" or prior.get("pool_scope") != "sample":
        bad.append("the harvest is not a reproduced local sample row")
    if prior.get("exact_reference_at_wave21_target") is not True:
        bad.append("the harvest does not preserve exactness at the wave-21 target")
    if prior.get("relation_to_wave22_reference") == "exact_reference_commit":
        bad.append("the harvest falsely makes the w21 sample exact wave-22 execution")
    for key in ("counts_as_exact_wave22_execution", "counts_as_wave22_full_pool_reproduction",
                "sample_evidence_generalized_to_full_pool", "counts_as_hosted_execution",
                "counts_as_third_party_execution", "extends_to_other_machines"):
        if boundary.get(key) is not False:
            bad.append(f"the harvest boundary does not keep {key} false")
    return bad


def full_packet() -> tuple[dict | None, list[str]]:
    return O._load_packet(PACKET_ROOT / "full")


def binding_problems() -> list[str]:
    packet, bad = full_packet()
    if bad or packet is None:
        return [f"full packet: {x}" for x in bad]
    if not RECEIPT.is_file() or not BINDING.is_file():
        return ["the full receipt or local binding is missing"]
    try:
        receipt = json.loads(RECEIPT.read_text())
        binding = json.loads(BINDING.read_text())
    except json.JSONDecodeError as exc:
        return [f"the full receipt or binding is not JSON: {exc}"]
    bad = [f"receipt binding: {x}" for x in O.local_binding_problems(packet, receipt)]
    try:
        expected = O.build_local_binding(PACKET_ROOT / "full", RECEIPT, tracked=True)
        if binding != expected:
            bad.append("LOCAL_BINDING.json is not the deterministic binding of the full receipt")
    except ValueError as exc:
        bad.append(f"the full local binding cannot be rebuilt: {exc}")
    return bad


def full_command(workdir: Path, cpus: int, workers: int,
                 install_receipt: Path | None = None,
                 binding_out: Path | None = None,
                 report_out: Path | None = None) -> list[str]:
    cmd = ["uv", "run", "python", "scripts/repro_pool_w22_currenthead_evidence.py", "local-full",
           "--execute", "--workdir", str(workdir), "--cpus", str(cpus), "--workers", str(workers)]
    if install_receipt is not None:
        cmd += ["--install-receipt", str(install_receipt)]
    if binding_out is not None:
        cmd += ["--binding-out", str(binding_out)]
    if report_out is not None:
        cmd += ["--report-out", str(report_out)]
    return cmd


def build_full_report(receipt_path: Path = RECEIPT, binding_path: Path = BINDING,
                      harvest_path: Path = HARVEST, *,
                      cpus: int | None = None, workers: int | None = None) -> dict:
    receipt_bytes = receipt_path.read_bytes()
    binding_bytes = binding_path.read_bytes()
    harvest_bytes = harvest_path.read_bytes()
    receipt = json.loads(receipt_bytes.decode())
    inner = (receipt.get("inner_receipt") or {}).get("pool_check") or {}
    report = inner.get("report") or {}
    run = receipt.get("run") or {}
    outcome = receipt.get("outcome")
    full = outcome == "reproduced_full" and receipt.get("pool_scope") == "full"
    local = (receipt.get("runner") or {}).get("kind") == "local"
    cpus = cpus if cpus is not None else run.get("cpus")
    workers = workers if workers is not None else run.get("workers")
    return {
        "schema": SCHEMA_REPORT,
        "decision": DECISION,
        "lane": LANE,
        "what": "bounded local operator execution report for exact wave-22-head full-pool "
                "container reproduction; the receipt and binding carry the measurement",
        "mode": "local_full",
        "execution_state": "executed_local_full_reproduced" if full else "executed_local_full_not_reproduced",
        "reference": {"label": W22_LABEL, "commit": W22_INTEGRATED_HEAD,
                      "tree": receipt.get("git_tree")},
        "packet": {"path": str((PACKET_ROOT / "full").relative_to(ROOT)), "scope": "full"},
        "operator_command": {
            "equivalent_one_command": shlex.join(full_command(
                Path("results/generated/repro_pool_w22_full"), cpus or 2, workers or 2,
                install_receipt=Path(str(RECEIPT.relative_to(ROOT))),
                binding_out=Path(str(BINDING.relative_to(ROOT))),
                report_out=Path(str(REPORT.relative_to(ROOT))))),
            "required_explicit_execute": True,
            "actual_execution_method": ("exact-checkout harness commands in gitignored scratch; "
                                        "the equivalent one-command wrapper is recorded for repetition"),
            "actual_command_lines": [
                "git clone --shared --no-checkout <object-source> <scratch-checkout>",
                f"git checkout --detach {W22_INTEGRATED_HEAD}",
                "python3 scripts/repro_pool_container.py preflight --for-build --json",
                "python3 scripts/repro_pool_container.py build",
                "python3 scripts/repro_pool_container.py preflight --json",
                f"python3 scripts/repro_pool_container.py run --full --cpus {cpus} --workers {workers} --out <scratch-receipt>",
            ],
            "resource_bound": {"cpus": cpus, "workers": workers},
        },
        "execution": {
            "scratch_policy": "the exact-checkout clone and harness logs stay in gitignored scratch; machine paths are not evidence",
            "receipt_recorded_utc": receipt.get("recorded_utc"),
            "container_network": run.get("network"),
            "image_id": (receipt.get("image") or {}).get("id"),
            "exact_inspected_image_reference": run.get("image_reference") == (receipt.get("image") or {}).get("id"),
            "in_container_files_exact_commit": ((run.get("in_container") or {}).get("commit") == W22_INTEGRATED_HEAD
                                                and (run.get("in_container") or {}).get("tracked_status") == ""
                                                and (run.get("in_container") or {}).get("untracked_before") == ""),
        },
        "artifacts": {
            "receipt": {"path": str(receipt_path.relative_to(ROOT)), "sha256": _sha256(receipt_bytes)},
            "binding": {"path": str(binding_path.relative_to(ROOT)), "sha256": _sha256(binding_bytes)},
            "prior_sample_harvest": {"path": str(harvest_path.relative_to(ROOT)), "sha256": _sha256(harvest_bytes)},
        },
        "result": {
            "outcome": outcome,
            "pool_scope": receipt.get("pool_scope"),
            "runner_kind": (receipt.get("runner") or {}).get("kind"),
            "worlds_regenerated": inner.get("worlds_regenerated", 0),
            "worlds_matching": inner.get("worlds_matching", 0),
            "covers_all_selected_slices_in_full": report.get("covers_all_selected_slices_in_full"),
            "pool_check_seconds": report.get("seconds"),
        },
        "prior_sample_harvested_first": True,
        "evidence_boundary": {
            "is_exact_wave22_full_pool_local_container_reproduction": bool(full and local),
            "is_hosted_execution": False,
            "is_third_party_execution": False,
            "extends_to_later_commits": False,
            "extends_to_other_machines": False,
            "sample_evidence_generalized_to_full_pool": False,
        },
        "counts_as": {
            "local_exact_commit_container_reproduction": bool(local),
            "local_full_pool_container_reproduction": bool(full and local),
            "hosted_execution": False,
            "third_party_execution": False,
            "tracked_repository_evidence": True,
        },
        "reading": [
            "This is one local machine's bounded full-pool container measurement of the exact wave-22 integrated head.",
            "The prior wave-21 sample evidence was harvested first as prior sample evidence only; it did not authorize or substitute for this full-pool run.",
            "The exact inspected image, networkless container run, in-container git equality and pool counts are read from the receipt, not transcribed here.",
            "This receipt is not hosted execution, third-party reproduction, evidence on another machine, or evidence of any later commit.",
        ],
    }


def report_problems() -> list[str]:
    if not REPORT.is_file():
        return [f"missing full operator report at {REPORT.relative_to(ROOT)}"]
    try:
        report = json.loads(REPORT.read_text())
        expected = build_full_report()
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        return [f"the full operator report cannot be read or rebuilt: {exc}"]
    bad = [] if report == expected else ["FULL_OPERATOR_EXECUTION.json is not the deterministic report of the preserved artifacts"]
    if report.get("schema") != SCHEMA_REPORT or report.get("decision") != DECISION:
        bad.append("the full operator report schema or decision is wrong")
    boundary = report.get("evidence_boundary") or {}
    if boundary.get("is_exact_wave22_full_pool_local_container_reproduction") is not True:
        bad.append("the full operator report does not record exact wave-22 local full-pool reproduction")
    for key in ("is_hosted_execution", "is_third_party_execution", "extends_to_later_commits",
                "extends_to_other_machines", "sample_evidence_generalized_to_full_pool"):
        if boundary.get(key) is not False:
            bad.append(f"the full report boundary does not keep {key} false")
    counts = report.get("counts_as") or {}
    if counts.get("local_full_pool_container_reproduction") is not True:
        bad.append("the counts block does not record local full-pool reproduction")
    if counts.get("hosted_execution") is not False or counts.get("third_party_execution") is not False:
        bad.append("the counts block overclaims hosted or third-party evidence")
    command = (report.get("operator_command") or {}).get("equivalent_one_command") or ""
    if "--execute" not in command or "local-full" not in command:
        bad.append("the equivalent one-command path is not explicitly opt-in local-full")
    result = report.get("result") or {}
    if result.get("outcome") != "reproduced_full" or result.get("pool_scope") != "full":
        bad.append("the full report outcome/scope is not reproduced_full/full")
    if result.get("runner_kind") != "local":
        bad.append("the full report runner is not local")
    if result.get("worlds_regenerated", 0) < 1 or result.get("worlds_regenerated") != result.get("worlds_matching"):
        bad.append("the full report does not show every regenerated world matching")
    if result.get("covers_all_selected_slices_in_full") is not True:
        bad.append("the full report does not cover every selected slice in full")
    return bad


def semantic_problems() -> list[str]:
    bad = []
    try:
        matrix = json.loads(MATRIX.read_text())
        receipt = json.loads(RECEIPT.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        return [f"a wave-22 evidence artifact cannot be read: {exc}"]
    claims = matrix.get("claims") or {}
    if claims.get("exact_reference_full_pool_local_container_reproduction") is not True:
        bad.append("the wave-22 matrix does not record exact-reference local full-pool evidence")
    if claims.get("any_tracked_full_pool_container_reproduction") is not True:
        bad.append("the wave-22 matrix does not record the tracked full-pool reproduction")
    absent = claims.get("tracked_container_evidence_absent_at_reference") or []
    if "full_pool_container_reproduction" in absent:
        bad.append("the wave-22 matrix keeps full-pool evidence absent despite the exact full receipt")
    if "third_party_execution" not in absent:
        bad.append("the wave-22 matrix does not keep third_party_execution absent")
    if claims.get("hosted_container_reproduction_in_tracked_container_receipts") is not True:
        bad.append("the wave-22 matrix does not record the separate tracked hosted sample evidence")
    rows = matrix.get("rows") or []
    receipt_rel = str(RECEIPT.relative_to(ROOT))
    row = next((r for r in rows if r.get("file") == receipt_rel), None)
    if row is None:
        bad.append("the wave-22 full receipt has no matrix row")
    else:
        if row.get("reference_relation") != "exact_reference_commit":
            bad.append("the wave-22 full receipt row is not exact-reference evidence")
        if row.get("evidence_class") != "exact_reference_full_local_container":
            bad.append("the wave-22 full receipt row is not classified as exact local full container evidence")
        if row.get("counts_as_full_pool_reproduction") is not True:
            bad.append("the wave-22 full row does not count as full-pool evidence")
        if row.get("runner_kind") != "local" or row.get("effective_scope") != "full":
            bad.append("the wave-22 row is not a local full row")
    prior_rel = str(W21_RECEIPT.relative_to(ROOT))
    prior = next((r for r in rows if r.get("file") == prior_rel), None)
    if prior is None:
        bad.append("the harvested wave-21 sample receipt has no wave-22 matrix row")
    else:
        if prior.get("reference_relation") == "exact_reference_commit":
            bad.append("the harvested wave-21 sample is falsely exact at the wave-22 reference")
        if prior.get("counts_as_full_pool_reproduction") is not False:
            bad.append("the harvested wave-21 sample counts as full-pool evidence")
        if prior.get("effective_scope") != "sample":
            bad.append("the harvested wave-21 row is not a sample row")
    hosted_rel = "results/repro/pool_env/container_receipt_w24_hosted_sample.json"
    hosted = next((r for r in rows if r.get("file") == hosted_rel), None)
    if hosted is None:
        bad.append("the separate wave-24 hosted sample receipt has no wave-22 matrix row")
    else:
        if hosted.get("runner_kind") != "github-actions" or hosted.get("effective_scope") != "sample":
            bad.append("the wave-24 hosted row is not a GitHub-hosted sample row")
        if hosted.get("reference_relation") != "same_inputs_as_reference":
            bad.append("the wave-24 hosted row is not classified as current-input non-exact evidence at wave 22")
        if hosted.get("counts_as_full_pool_reproduction") is not False:
            bad.append("the wave-24 hosted sample row counts as full-pool evidence")
    if receipt.get("git_commit") != W22_INTEGRATED_HEAD:
        bad.append("the wave-22 receipt commit is not the wave-22 integrated head")
    if receipt.get("outcome") != "reproduced_full" or receipt.get("pool_scope") != "full":
        bad.append("the wave-22 receipt is not a reproduced full-pool run")
    if (receipt.get("run") or {}).get("network") != "none":
        bad.append("the wave-22 full receipt does not record network none")
    if (receipt.get("run") or {}).get("cpus") != 2 or (receipt.get("run") or {}).get("workers") != 2:
        bad.append("the wave-22 full receipt does not record the bounded two-CPU/two-worker local run")
    return bad


def artifact_file_problems() -> list[str]:
    combined = ""
    for path in (RECEIPT, REPORT, BINDING, HARVEST, MATRIX):
        if path.is_file():
            combined += path.read_text()
    return ["a wave-22 evidence artifact holds a home path"] if "/home/" in combined or "/Users/" in combined else []


def all_problems() -> list[str]:
    bad = []
    bad += [f"packet: {x}" for x in packet_problems()]
    bad += [f"harvest: {x}" for x in harvest_problems()]
    bad += [f"binding: {x}" for x in binding_problems()]
    bad += [f"matrix: {x}" for x in V.check_matrix(MATRIX)]
    bad += [f"report: {x}" for x in report_problems()]
    bad += semantic_problems()
    bad += artifact_file_problems()
    return bad


def install_receipt(scratch_receipt: Path) -> int:
    packet, bad = full_packet()
    if bad or packet is None:
        for x in bad:
            print(f"install-local-full: packet refused: {x}", file=sys.stderr)
        return 1
    try:
        receipt = json.loads(scratch_receipt.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        print(f"install-local-full: receipt cannot be read: {exc}", file=sys.stderr)
        return 1
    bad = O.local_binding_problems(packet, receipt)
    if bad:
        print("install-local-full: receipt does not bind to the full packet: " + "; ".join(bad),
              file=sys.stderr)
        return 1
    RECEIPT.parent.mkdir(parents=True, exist_ok=True)
    RECEIPT.write_bytes(scratch_receipt.read_bytes())
    write_harvest()
    binding = O.build_local_binding(PACKET_ROOT / "full", RECEIPT, tracked=True)
    BINDING.parent.mkdir(parents=True, exist_ok=True)
    BINDING.write_text(_json_text(binding))
    report = build_full_report()
    REPORT.write_text(_json_text(report))
    print(f"install-local-full: installed {RECEIPT}, {BINDING}, {REPORT}; "
          "exact local full-pool evidence only, never hosted or third-party")
    return 0


def cmd_write_static_inputs(a) -> int:
    write_packet()
    write_harvest()
    write_matrix()
    print("repro_pool_w22_currenthead_evidence: wrote the execution packet, prior-sample harvest "
          "and wave-22 matrix; no container, workflow or world was run")
    return 0


def cmd_install_local_full(a) -> int:
    return install_receipt(Path(a.receipt).resolve())


def cmd_local_full(a) -> int:
    packet, bad = full_packet()
    if bad or packet is None:
        for x in bad:
            print(f"local-full: packet refused: {x}", file=sys.stderr)
        return 1
    if packet.get("pool_scope") != "full":
        print("local-full: refusing a non-full packet", file=sys.stderr)
        return EXIT_REFUSED
    if a.cpus < 1 or a.workers < 1 or a.cpus > 2 or a.workers > 2:
        print("local-full: this worker-lane command is bounded to positive cpus/workers no greater than 2",
              file=sys.stderr)
        return 2
    shown = full_command(Path(a.workdir), a.cpus, a.workers,
                         install_receipt=Path(a.install_receipt),
                         binding_out=Path(a.binding_out), report_out=Path(a.report_out))
    if not a.execute:
        print("dry run only; no clone, image, container or world was created")
        print(shlex.join(shown))
        print("run exactly that command to execute the bounded local full-pool container measurement")
        return 0

    steps: list[dict] = []
    workdir = Path(a.workdir).resolve()
    checkout = workdir / "repo"
    commit = packet["reference"]["commit"]
    if O._git("cat-file", "-e", f"{commit}^{{commit}}") is None:
        print(f"local-full: exact packet commit {commit} is not in this clone", file=sys.stderr)
        return EXIT_REFUSED
    if not O.prepare_exact_checkout(commit, checkout, steps):
        print("local-full: exact scratch checkout could not be prepared; no container was started",
              file=sys.stderr)
        return EXIT_REFUSED
    harness = checkout / "scripts" / "repro_pool_container.py"
    py = sys.executable
    r = O._run([py, str(harness), "preflight", "--json"], cwd=checkout)
    verdict = None
    try:
        verdict = json.loads(r.stdout).get("verdict")
    except json.JSONDecodeError:
        pass
    if r.returncode not in (0, EXIT_REFUSED):
        print("local-full: preflight itself failed; no container was started", file=sys.stderr)
        return 1
    if verdict == "no_image":
        r = O._run([py, str(harness), "build"], cwd=checkout)
        if r.returncode != 0:
            print("local-full: exact image build failed or was refused; no container was started",
                  file=sys.stderr)
            return r.returncode
    elif verdict != "ready":
        print(f"local-full: host preflight refused ({verdict}); no image build was attempted",
              file=sys.stderr)
        return EXIT_REFUSED
    scratch_receipt = workdir / "local_container_full_receipt.json"
    r = O._run([py, str(harness), "run", "--full", "--cpus", str(a.cpus), "--workers", str(a.workers),
                "--out", str(scratch_receipt)], cwd=checkout)
    if not scratch_receipt.is_file():
        print("local-full: the harness left no receipt; nothing is installed or claimed", file=sys.stderr)
        return 1
    rc = install_receipt(scratch_receipt)
    if rc == 0:
        print("boundary: exact local full-pool evidence only; not hosted, third-party, later-commit or other-machine evidence")
    return rc


def cmd_check(a) -> int:
    bad = all_problems()
    for x in bad:
        print(f"repro_pool_w22_currenthead_evidence check: {x}", file=sys.stderr)
    if bad:
        return 1
    matrix = json.loads(MATRIX.read_text())
    row = next(r for r in matrix["rows"] if r["file"] == str(RECEIPT.relative_to(ROOT)))
    print("repro_pool_w22_currenthead_evidence check: ok: exact wave-22-head bounded local "
          f"full-pool container evidence is bound ({row['worlds_matching']} of {row['worlds_regenerated']} "
          "regenerated worlds match); the prior wave-21 sample remains sample-only, third-party "
          "evidence remains absent, and the separate wave-24 hosted sample stays current-input non-exact")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("write-static-inputs")
    w.set_defaults(fn=cmd_write_static_inputs)
    i = sub.add_parser("install-local-full")
    i.add_argument("--receipt", required=True)
    i.set_defaults(fn=cmd_install_local_full)
    l = sub.add_parser("local-full")
    l.add_argument("--execute", action="store_true")
    l.add_argument("--workdir", default=str(DEFAULT_WORKDIR))
    l.add_argument("--cpus", type=int, default=2)
    l.add_argument("--workers", type=int, default=2)
    l.add_argument("--install-receipt", default=str(RECEIPT))
    l.add_argument("--binding-out", default=str(BINDING))
    l.add_argument("--report-out", default=str(REPORT))
    l.set_defaults(fn=cmd_local_full)
    c = sub.add_parser("check")
    c.set_defaults(fn=cmd_check)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
