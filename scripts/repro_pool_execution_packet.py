"""Executable execution packets for exact-head container pool reproduction.

    uv run python scripts/repro_pool_execution_packet.py write
    uv run python scripts/repro_pool_execution_packet.py check
    uv run python scripts/repro_pool_execution_packet.py bind --packet <packet-dir> \
        --receipt <hosted_container_receipt.json> --run-id <id> --out <binding.json>

The committed packet is preparation, not evidence. It names one exact commit,
one immutable expected dispatch head, the manual hosted workflow inputs and the
exact receipt-binding checks. Its shell files are executable, but generating or
checking them dispatches nothing, downloads nothing, builds no image, starts no
container and regenerates no world. A full-pool packet is preparation for a
run that regenerates every selected world; it is not itself such a run.

The manual workflow is dispatched from a branch or tag ref, while the check
inside the job is of the exact commit input. The packet therefore pins the
dispatch ref to the same commit and its generated dispatch script refuses to
execute if `git ls-remote` sees any other head. Without that guard a moved ref
could supply other workflow bytes even though the job still checked out the
right commit.

`bind` is offline intake validation for a later downloaded receipt. It does
not fetch the run and does not commit the receipt. Without an Actions API
observation it types the result as self-reported and unobserved; even with one
it is GitHub-hosted evidence of the exact commit and scope only, never
third-party execution and not tracked repository evidence until separately
preserved.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import shlex
import stat
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PACKET = "malha.repro_pool_execution_packet/1"
SCHEMA_INDEX = "malha.repro_pool_execution_packet_index/1"
SCHEMA_BINDING = "malha.repro_pool_hosted_container_binding/1"
DECISION = "D264"
W18_INTEGRATED_HEAD = "911a404e1a251889a5eb555436d31235933eef99"
W18_LABEL = "wave-18 integrated head"
W18_DISPATCH_REF = "hillclimb/w18-integrated-malha"
DEFAULT_PACKET_ROOT = ROOT / "results" / "repro" / "pool_env" / "execution_packet_w18"
WORKFLOW_REL = ".github/workflows/repro-pool-container.yml"
WORKFLOW_NAME = "repro-pool-container.yml"
FULL_CONFIRMATION = "REGENERATE-EVERY-SELECTED-WORLD"
SCOPES = ("sample", "full")
PUBLIC_REMOTE = "https://github.com/caiotheodoro/malha.git"
GITHUB_REPOSITORY = PUBLIC_REMOTE.removeprefix("https://github.com/").removesuffix(".git")
HOSTED_JOB = "container-pool-reproduction"
HOSTED_RUNNER_OS = "Linux"
HOSTED_IMAGE_OS = "ubuntu24"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


C = _load("repro_pool_container_for_packet", ROOT / "scripts" / "repro_pool_container.py")


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _git(*args: str, binary: bool = False):
    r = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, check=False)
    if r.returncode != 0:
        return None
    return r.stdout if binary else r.stdout.decode().strip()


def _at_commit(commit: str, rel: str) -> bytes | None:
    return _git("show", f"{commit}:{rel}", binary=True)


def _hex40(x) -> bool:
    return bool(re.fullmatch(r"[0-9a-f]{40}", str(x)))


def _json_text(obj) -> str:
    return json.dumps(obj, indent=1, sort_keys=False) + "\n"


def _shell_join(argv: list[str]) -> str:
    return " ".join(shlex.quote(x) for x in argv)


def harness_facts_at(commit: str) -> dict:
    data = _at_commit(commit, "scripts/repro_pool_container.py")
    if data is None:
        raise ValueError(f"scripts/repro_pool_container.py is absent at {commit}")
    m = re.search(rb"^HARNESS_VERSION = (\d+)$", data, re.MULTILINE)
    version = int(m.group(1)) if m else None
    return {
        "path": "scripts/repro_pool_container.py",
        "sha256": _sha256(data),
        "harness_version": version,
    }


def _commit_facts(commit: str) -> dict:
    if not _hex40(commit) or _git("cat-file", "-e", f"{commit}^{{commit}}") is None:
        raise ValueError(f"exact commit {commit!r} is not in this clone")
    tree = _git("rev-parse", f"{commit}^{{tree}}")
    out = {"commit": commit, "tree": tree}
    for key, rel in (("dockerfile", C.DOCKERFILE_REL), ("tesseract_lock", C.LOCK_REL),
                     ("uv_lock", "uv.lock"), ("workflow", WORKFLOW_REL)):
        data = _at_commit(commit, rel)
        if data is None:
            raise ValueError(f"{rel} is absent at {commit}")
        out[key] = {"path": rel, "sha256": _sha256(data)}
    out["harness"] = harness_facts_at(commit)
    if (out["harness"]["harness_version"] or 0) < 3:
        raise ValueError("the target commit's harness predates v3 hosted-runner metadata")
    return out


def _dispatch_command(packet_commit: str, scope: str, dispatch_ref: str) -> list[str]:
    argv = ["gh", "workflow", "run", WORKFLOW_NAME, "--ref", dispatch_ref,
            "-f", f"commit={packet_commit}", "-f", f"scope={scope}"]
    if scope == "full":
        argv += ["-f", f"full_pool_confirmation={FULL_CONFIRMATION}"]
    return argv


def build_packet(scope: str, *, commit: str = W18_INTEGRATED_HEAD,
                 label: str = W18_LABEL, dispatch_ref: str = W18_DISPATCH_REF) -> dict:
    """The deterministic packet object. Raises ValueError before a packet could
    point at an absent commit or a pre-v3 harness."""
    if scope not in SCOPES:
        raise ValueError(f"unknown pool scope {scope!r}")
    if not dispatch_ref or any(ch.isspace() for ch in dispatch_ref):
        raise ValueError("the dispatch ref must be one non-empty ref without whitespace")
    facts = _commit_facts(commit)
    required = "reproduced_full" if scope == "full" else "reproduced_sample"
    artifact = f"container-pool-receipt-{scope}-{commit}-<run-id>"
    dispatch = _dispatch_command(commit, scope, dispatch_ref)
    receipt_name = "hosted_container_receipt.json"
    return {
        "schema": SCHEMA_PACKET,
        "decision": DECISION,
        "what": "an executable preparation packet for one manual GitHub-hosted container pool "
                "run at one exact commit; prepared only, with no execution or evidence claimed",
        "generator": {"path": "scripts/repro_pool_execution_packet.py",
                      "sha256": _sha256(Path(__file__).read_bytes())},
        "reference": {"label": label, **facts},
        "pool_scope": scope,
        "execution_state": "prepared_not_executed",
        "evidence_boundary": {
            "is_execution_evidence": False,
            "is_container_receipt": False,
            "is_hosted_execution": False,
            "is_full_pool_reproduction": False,
            "is_third_party_execution": False,
            "run_observed": False,
        },
        "manual_hosted_dispatch": {
            "workflow_path": WORKFLOW_REL,
            "workflow_name": WORKFLOW_NAME,
            "dispatch_ref": dispatch_ref,
            "expected_dispatch_head": commit,
            "dispatch_head_must_equal_target_commit": True,
            "inputs": {
                "commit": commit,
                "scope": scope,
                "full_pool_confirmation": FULL_CONFIRMATION if scope == "full" else "",
            },
            "command": dispatch,
            "command_shell": _shell_join(dispatch),
            "artifact_name": artifact,
            "uploaded_receipt_name": receipt_name,
        },
        "required_receipt": {
            "outcome": required,
            "git_commit": commit,
            "pool_scope": scope,
            "runner_kind": "github-actions",
            "inner_runner_kind": "local",
            "network": "none",
            "image_reference_must_be_inspected_image_id": True,
        },
        "local_container_route": {
            "status": "separate_route_not_executed",
            "public_clone": PUBLIC_REMOTE,
            "commands": [
                f"git clone {PUBLIC_REMOTE} malha-exact-head",
                "cd malha-exact-head",
                f"git checkout --detach {commit}",
                "make repro-pool-container-preflight",
                "make repro-pool-container-build",
                "make repro-pool-container-full-receipt" if scope == "full"
                else "make repro-pool-container-receipt",
            ],
            "boundary": "the local route needs Docker, a network once for the image build, and "
                        "minutes for the pool run; these commands are preparation text here",
        },
        "intake": {
            "offline_binding_command": [
                "uv", "run", "python", "scripts/repro_pool_execution_packet.py", "bind",
                "--packet", "<packet-directory>", "--receipt", "<downloaded-receipt>",
                "--run-id", "<github-run-id>", "--out", "<binding-json>",
            ],
            "optional_observation_command":
                "gh api repos/:owner/:repo/actions/runs/<github-run-id> > run.json",
            "unobserved_receipt_classification":
                "self_reported_github_hosted_container_receipt_unobserved_not_tracked",
            "observed_receipt_classification":
                "github_api_observed_github_hosted_container_receipt_not_tracked",
            "never_third_party_execution": True,
        },
        "reading": [
            "This packet is executable preparation, not execution evidence.",
            "The dispatch script prints its command unless called with --execute; with --execute it first requires the dispatch ref's remote head to equal the exact target commit.",
            "A downloaded receipt is not tracked evidence merely because it exists; it must be bound, preserved and classified without turning hosted execution into third-party execution.",
            "The sample packet can never prepare full-pool evidence. The full packet names every selected world through the harness's full scope but does not run it here.",
        ],
    }


def render_dispatch_script(p: dict) -> str:
    d = p["manual_hosted_dispatch"]
    scope = p["pool_scope"]
    command = d["command_shell"]
    confirmation = FULL_CONFIRMATION if scope == "full" else ""
    if scope == "full":
        execute_hint = ("run this file with --execute and the literal confirmation "
                        f"{FULL_CONFIRMATION} to dispatch")
        arity_check = f"""if [ "$#" -ne 2 ] || [ "$2" != {shlex.quote(FULL_CONFIRMATION)} ]; then
  echo 'usage: dispatch_manual_hosted.sh --execute {FULL_CONFIRMATION}' >&2
  echo 'the full scope regenerates every selected world; repeat the confirmation as argument 2' >&2
  exit 3
fi"""
    else:
        execute_hint = "run this file with --execute to dispatch"
        arity_check = """if [ "$#" -ne 1 ]; then
  echo 'usage: dispatch_manual_hosted.sh [--execute]' >&2
  exit 2
fi"""
    execute_message = (execute_hint + "; execution is still not evidence until the artifact "
                       "is bound and preserved")
    return f"""#!/bin/sh
# Generated by scripts/repro_pool_execution_packet.py. Do not edit by hand.
set -eu
ref={shlex.quote(d['dispatch_ref'])}
commit={shlex.quote(p['reference']['commit'])}
scope={shlex.quote(scope)}
remote=${{MALHA_GIT_REMOTE:-origin}}
packet_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_root=${{MALHA_REPO_ROOT:-$(CDPATH= cd -- "$packet_dir/../../../../.." && pwd)}}
if [ "${{1:-}}" != "--execute" ]; then
  printf '%s\\n' 'dry run only; no workflow was dispatched'
  printf '%s\\n' {shlex.quote(command)}
  printf '%s\\n' {shlex.quote(execute_message)}
  exit 0
fi
{arity_check}
cd "$repo_root"
actual=$(git ls-remote "$remote" "refs/heads/$ref" | awk '{{print $1}}')
if [ "$actual" != "$commit" ]; then
  echo "refusing: $ref is $actual, not the exact packet commit $commit" >&2
  exit 3
fi
if ! command -v gh >/dev/null 2>&1; then
  echo 'refusing: gh is not on PATH' >&2
  exit 3
fi
if [ "$scope" = full ]; then
  exec gh workflow run {shlex.quote(WORKFLOW_NAME)} --ref "$ref" \\
    -f "commit=$commit" -f "scope=$scope" \\
    -f "full_pool_confirmation={confirmation}"
else
  exec gh workflow run {shlex.quote(WORKFLOW_NAME)} --ref "$ref" \\
    -f "commit=$commit" -f "scope=$scope"
fi
"""


def render_collect_script(p: dict) -> str:
    d = p["manual_hosted_dispatch"]
    artifact_prefix = d["artifact_name"].replace("<run-id>", "")
    return f"""#!/bin/sh
# Generated by scripts/repro_pool_execution_packet.py. Do not edit by hand.
set -eu
if [ "$#" -lt 2 ] || [ "$#" -gt 3 ]; then
  echo 'usage: collect_manual_hosted_receipt.sh RUN_ID OUTDIR [RUN_JSON]' >&2
  exit 2
fi
run_id=$1
outdir=$(python3 -c 'import os, sys; print(os.path.abspath(sys.argv[1]))' "$2")
if [ "$#" -eq 3 ]; then
  observation=$(python3 -c 'import os, sys; print(os.path.abspath(sys.argv[1]))' "$3")
fi
case $run_id in ''|*[!0-9]*)
  echo 'RUN_ID must be decimal digits' >&2
  exit 3
esac
packet_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_root=${{MALHA_REPO_ROOT:-$(CDPATH= cd -- "$packet_dir/../../../../.." && pwd)}}
artifact={shlex.quote(artifact_prefix)}$run_id
mkdir -p "$outdir"
cd "$repo_root"
gh run download "$run_id" --name "$artifact" --dir "$outdir"
receipt=$(python3 - "$outdir" <<'PY'
import pathlib
import sys
paths = sorted(pathlib.Path(sys.argv[1]).rglob('hosted_container_receipt.json'))
if len(paths) != 1:
    raise SystemExit(f'expected exactly one hosted_container_receipt.json, found {{len(paths)}}')
print(paths[0])
PY
)
python3 "$repo_root/scripts/repro_pool_container.py" check --receipt "$receipt"
if [ "$#" -eq 3 ]; then
  python3 "$repo_root/scripts/repro_pool_execution_packet.py" bind \\
    --packet "$packet_dir" --receipt "$receipt" --run-id "$run_id" \\
    --observation "$observation" --out "$outdir/HOSTED_BINDING.json"
else
  python3 "$repo_root/scripts/repro_pool_execution_packet.py" bind \\
    --packet "$packet_dir" --receipt "$receipt" --run-id "$run_id" \\
    --out "$outdir/HOSTED_BINDING.json"
fi
printf '%s\\n' 'binding written; this intake does not commit or promote the receipt'
"""


def render_packet_md(p: dict) -> str:
    d = p["manual_hosted_dispatch"]
    scope = p["pool_scope"]
    lines = [
        f"# {scope} manual hosted container execution packet",
        "",
        "Generated by `scripts/repro_pool_execution_packet.py`; do not edit by hand.",
        "This packet is executable preparation only. It is not a container receipt, not",
        "hosted evidence, and never itself full-pool or third-party evidence. Only a later",
        "exact full receipt could be full-pool evidence; even then it is not third-party evidence.",
        "",
        f"Target commit: `{p['reference']['commit']}` ({p['reference']['label']}).",
        f"Pool scope: `{scope}`. Required receipt outcome: `{p['required_receipt']['outcome']}`.",
        f"Dispatch ref: `{d['dispatch_ref']}`; its remote head must still equal the target commit.",
        "",
        "## Files",
        "",
        "- `dispatch_manual_hosted.sh`: prints the exact `gh workflow run` command when called",
        "  without arguments; called with `--execute` (plus the literal confirmation for the",
        "  full scope), it first refuses a moved dispatch ref and only then dispatches the",
        "  manual workflow.",
        "- `collect_manual_hosted_receipt.sh`: downloads the artifact of a supplied run id,",
        "  checks the container receipt, and writes an offline binding report. It does not",
        "  commit or promote the receipt.",
        "- `EXECUTION_PACKET.json`: the machine-readable packet and its evidence boundary.",
        "",
        "Dry-run dispatch command:",
        "",
        "```sh",
        d["command_shell"],
        "```",
        "",
    ]
    lines += [f"- {x}" for x in p["reading"]]
    return "\n".join(lines) + "\n"


def build_bundle(*, commit: str = W18_INTEGRATED_HEAD, label: str = W18_LABEL,
                 dispatch_ref: str = W18_DISPATCH_REF) -> dict[str, str]:
    packets = {scope: build_packet(scope, commit=commit, label=label, dispatch_ref=dispatch_ref)
               for scope in SCOPES}
    files: dict[str, str] = {}
    rows = []
    for scope, p in packets.items():
        scope_files = {
            f"{scope}/EXECUTION_PACKET.json": _json_text(p),
            f"{scope}/dispatch_manual_hosted.sh": render_dispatch_script(p),
            f"{scope}/collect_manual_hosted_receipt.sh": render_collect_script(p),
            f"{scope}/README.md": render_packet_md(p),
        }
        files.update(scope_files)
        rows.append({
            "scope": scope,
            "directory": scope,
            "required_receipt_outcome": p["required_receipt"]["outcome"],
            "files": {rel: {"sha256": _sha256(text.encode()), "bytes": len(text.encode())}
                      for rel, text in sorted(scope_files.items())},
        })
    index = {
        "schema": SCHEMA_INDEX,
        "decision": DECISION,
        "what": "the committed exact-head execution packets for manual hosted and local container "
                f"pool reproduction at the {label}; preparation only",
        "reference": {"label": label, "commit": commit,
                      "tree": _git("rev-parse", f"{commit}^{{tree}}")},
        "dispatch_ref": dispatch_ref,
        "execution_state": "prepared_not_executed",
        "packets": rows,
        "evidence_boundary": {
            "generation_started_no_container": True,
            "generation_dispatched_no_workflow": True,
            "generation_regenerated_no_world": True,
            "no_receipt_is_included": True,
            "third_party_execution": False,
        },
        "reading": [
            "The packet is executable preparation, not a run.",
            "The sample and full scopes are separate so a sample can never be renamed full-pool evidence.",
            "A later artifact must be bound to the packet and independently observed before even GitHub-hosted evidence is claimed; it is never third-party evidence.",
        ],
    }
    files["EXECUTION_PACKETS.json"] = _json_text(index)
    files["README.md"] = "\n".join([
        f"# Exact-head container execution packets ({label})",
        "",
        "Generated by `scripts/repro_pool_execution_packet.py`; do not edit by hand.",
        "These files prepare exact-head sample and full-pool manual hosted executions. They",
        "are not execution evidence: no workflow was dispatched, no image was built, no",
        "container was started and no world was regenerated by writing or checking them.",
        "",
        f"Target commit: `{commit}` ({label}).",
        f"Dispatch ref pinned to that commit: `{dispatch_ref}`.",
        "",
        "- `sample/`: preparation for the sample scope; it can never count as full-pool evidence.",
        "- `full/`: preparation for every selected world; the workflow still requires the",
        "  literal full-pool confirmation and the run is not executed here.",
        "- `EXECUTION_PACKETS.json`: generated index, hashes and evidence boundary.",
        "",
    ]) + "\n"
    return files


def packet_semantic_problems(p: dict) -> list[str]:
    bad = []
    if p.get("schema") != SCHEMA_PACKET:
        bad.append("packet schema mismatch")
    if p.get("execution_state") != "prepared_not_executed":
        bad.append("the packet is not typed as prepared-not-executed")
    boundary = p.get("evidence_boundary") or {}
    want_boundary = {
        "is_execution_evidence": False,
        "is_container_receipt": False,
        "is_hosted_execution": False,
        "is_full_pool_reproduction": False,
        "is_third_party_execution": False,
        "run_observed": False,
    }
    if boundary != want_boundary:
        bad.append("the packet evidence boundary is not exactly the six false negative claims")
    scope = p.get("pool_scope")
    if scope not in SCOPES:
        bad.append("unknown packet scope")
    commit = (p.get("reference") or {}).get("commit")
    d = p.get("manual_hosted_dispatch") or {}
    inputs = d.get("inputs") or {}
    if not _hex40(commit):
        bad.append("the packet target is not an exact 40-hex commit")
    if d.get("expected_dispatch_head") != commit or inputs.get("commit") != commit:
        bad.append("the dispatch head/input is not pinned to the target commit")
    if inputs.get("scope") != scope:
        bad.append("the workflow input scope differs from the packet scope")
    want_confirm = FULL_CONFIRMATION if scope == "full" else ""
    if inputs.get("full_pool_confirmation") != want_confirm:
        bad.append("the full-pool confirmation input is wrong for the scope")
    if d.get("command") != _dispatch_command(str(commit), str(scope), str(d.get("dispatch_ref"))):
        bad.append("the dispatch command is not the rendering of the pinned inputs")
    harness = ((p.get("reference") or {}).get("harness") or {})
    if (harness.get("harness_version") or 0) < 3:
        bad.append("the target harness predates v3 hosted-runner metadata")
    want_outcome = "reproduced_full" if scope == "full" else "reproduced_sample"
    if (p.get("required_receipt") or {}).get("outcome") != want_outcome:
        bad.append("the required receipt outcome does not follow from the scope")
    if (p.get("intake") or {}).get("never_third_party_execution") is not True:
        bad.append("the intake does not exclude third-party execution")
    return bad


def bundle_problems(packet_root: Path = DEFAULT_PACKET_ROOT, *,
                    commit: str = W18_INTEGRATED_HEAD, label: str = W18_LABEL,
                    dispatch_ref: str = W18_DISPATCH_REF) -> list[str]:
    try:
        expected = build_bundle(commit=commit, label=label, dispatch_ref=dispatch_ref)
    except ValueError as exc:
        return [str(exc)]
    bad = []
    for rel, text in sorted(expected.items()):
        path = packet_root / rel
        if not path.is_file():
            bad.append(f"missing generated packet file {rel}")
        elif path.read_text() != text:
            bad.append(f"generated packet file {rel} is stale")
        if rel.endswith(".sh") and path.is_file():
            if not path.stat().st_mode & stat.S_IXUSR:
                bad.append(f"generated packet script {rel} is not executable")
            r = subprocess.run(["bash", "-n"], input=text, text=True,
                               capture_output=True, check=False)
            if r.returncode:
                bad.append(f"generated packet script {rel} does not parse")
    expected_names = set(expected)
    if packet_root.is_dir():
        for path in sorted(packet_root.rglob("*")):
            if path.is_file() and str(path.relative_to(packet_root)) not in expected_names:
                bad.append(f"unexpected file in the packet tree: {path.relative_to(packet_root)}")
    for scope in SCOPES:
        path = packet_root / scope / "EXECUTION_PACKET.json"
        if path.is_file():
            try:
                packet = json.loads(path.read_text())
            except json.JSONDecodeError as exc:
                bad.append(f"{scope}/EXECUTION_PACKET.json does not parse: {exc}")
            else:
                bad += [f"{scope}: {x}" for x in packet_semantic_problems(packet)]
    combined = "".join(text for text in expected.values())
    if "/home/" in combined or "/Users/" in combined:
        bad.append("the packet rendering holds a home path")
    return bad


def binding_problems(packet: dict, receipt: dict, *, run_id: str,
                     observation: dict | None = None) -> list[str]:
    bad = packet_semantic_problems(packet) if isinstance(packet, dict) else ["packet is not an object"]
    if not isinstance(receipt, dict):
        return bad + ["receipt is not an object"]
    if observation is not None and not isinstance(observation, dict):
        return bad + ["the Actions observation is not an object"]
    if not re.fullmatch(r"[0-9]+", str(run_id)):
        bad.append("the run id is not decimal digits")
    try:
        commit = packet["reference"]["commit"]
        scope = packet["pool_scope"]
        required = packet["required_receipt"]
        dispatch_ref = packet["manual_hosted_dispatch"]["dispatch_ref"]
    except (KeyError, TypeError):
        return bad + ["the packet lacks the structure needed for binding"]
    receipt_bad = C.receipt_problems(receipt)
    for x in receipt_bad:
        bad.append(f"container receipt: {x}")
    repo_bad, _notes = C.repository_problems(receipt) if not receipt_bad else ([], [])
    for x in repo_bad:
        bad.append(f"container receipt against the repository: {x}")
    runner = receipt.get("runner") or {}
    github = runner.get("github") or {}
    packet_harness = ((packet.get("reference") or {}).get("harness") or {}).get("sha256")
    comparisons = {
        "receipt commit": (receipt.get("git_commit"), commit),
        "receipt scope": (receipt.get("pool_scope"), scope),
        "receipt outcome": (receipt.get("outcome"), required["outcome"]),
        "harness script": (receipt.get("harness_script_sha256"), packet_harness),
        "runner kind": (runner.get("kind"), "github-actions"),
        "GitHub run id": (str(github.get("GITHUB_RUN_ID")), str(run_id)),
        "GitHub sha": (github.get("GITHUB_SHA"), commit),
        "GitHub ref": (github.get("GITHUB_REF"), "refs/heads/" + dispatch_ref),
        "GitHub repository": (github.get("GITHUB_REPOSITORY"), GITHUB_REPOSITORY),
        "GitHub job": (github.get("GITHUB_JOB"), HOSTED_JOB),
        "hosted runner OS": (github.get("RUNNER_OS"), HOSTED_RUNNER_OS),
        "hosted runner image": (github.get("ImageOS"), HOSTED_IMAGE_OS),
    }
    for name, (got, want) in comparisons.items():
        if got != want:
            bad.append(f"{name} is {got!r}, not {want!r}")
    inner_runner = ((receipt.get("inner_receipt") or {}).get("runner") or {}).get("kind")
    if inner_runner != "local":
        bad.append(f"inner runner kind is {inner_runner!r}, not 'local'")
    if github.get("GITHUB_WORKFLOW") not in ("repro-pool-container", WORKFLOW_NAME):
        bad.append(f"GitHub workflow is {github.get('GITHUB_WORKFLOW')!r}")
    run = receipt.get("run") or {}
    image = receipt.get("image") or {}
    if run.get("network") != "none":
        bad.append("the receipt does not record network none")
    if not image.get("id") or run.get("image_reference") != image.get("id"):
        bad.append("the receipt does not use the exact inspected image id")
    if observation is not None:
        try:
            observed_id = int(observation.get("id") or 0)
            wanted_id = int(run_id)
        except (TypeError, ValueError):
            observed_id, wanted_id = None, None
            bad.append("the Actions observation id or requested run id is not numeric")
        if observed_id is not None and observed_id != wanted_id:
            bad.append("the Actions observation is of another run id")
        if observation.get("head_sha") != commit:
            bad.append("the Actions observation head sha is not the packet commit")
        if observation.get("head_branch") != dispatch_ref:
            bad.append("the Actions observation head branch is not the pinned dispatch ref")
        if observation.get("event") != "workflow_dispatch":
            bad.append("the Actions observation is not workflow_dispatch")
        if observation.get("name") != "repro-pool-container" or observation.get("path") != WORKFLOW_REL:
            bad.append("the Actions observation is not of the pinned container workflow")
        if observation.get("status") != "completed" or observation.get("conclusion") != "success":
            bad.append("the Actions observation is not a completed success")
        if str(observation.get("run_attempt")) != str(github.get("GITHUB_RUN_ATTEMPT")):
            bad.append("the Actions observation attempt differs from the receipt")
    return bad


def build_binding(packet_dir: Path, receipt_path: Path, *, run_id: str,
                  observation_path: Path | None = None) -> dict:
    packet_file = packet_dir / "EXECUTION_PACKET.json"
    packet_bytes = packet_file.read_bytes()
    receipt_bytes = receipt_path.read_bytes()
    packet = json.loads(packet_bytes.decode())
    receipt = json.loads(receipt_bytes.decode())
    observation = None
    observation_sha = None
    if observation_path is not None:
        obs_bytes = observation_path.read_bytes()
        observation_sha = _sha256(obs_bytes)
        observation = json.loads(obs_bytes.decode())
    bad = binding_problems(packet, receipt, run_id=run_id, observation=observation)
    if bad:
        raise ValueError("; ".join(bad))
    outcome = receipt["outcome"]
    scope = packet["pool_scope"]
    observed = observation is not None
    classification = (packet["intake"]["observed_receipt_classification"] if observed else
                      packet["intake"]["unobserved_receipt_classification"])
    return {
        "schema": SCHEMA_BINDING,
        "decision": DECISION,
        "what": "offline binding of a downloaded manual-hosted container receipt to one exact "
                "execution packet; intake typing only, not commit or promotion",
        "packet": {"file": "EXECUTION_PACKET.json", "sha256": _sha256(packet_bytes),
                   "commit": packet["reference"]["commit"], "scope": scope},
        "receipt": {"file": receipt_path.name, "sha256": _sha256(receipt_bytes),
                    "outcome": outcome, "harness_version": receipt.get("harness_version")},
        "actions_run": {"run_id": str(run_id), "api_observation_sha256": observation_sha,
                        "api_observation_present": observed},
        "classification": classification,
        "self_reported_until_api_observed": not observed,
        "counts_as": {
            "self_reported_exact_commit_container_reproduction": True,
            "self_reported_full_pool_container_reproduction": (
                outcome == "reproduced_full" and scope == "full"),
            "github_api_observed_hosted_execution": observed,
            "github_api_observed_full_pool_container_reproduction": (
                observed and outcome == "reproduced_full" and scope == "full"),
            "third_party_execution": False,
            "tracked_repository_evidence": False,
        },
        "reading": [
            "The binding says the receipt matches the packet's exact commit, scope, outcome and GitHub runner metadata.",
            "Without the Actions API observation the hosted runner remains self-reported; with it, the evidence is GitHub-hosted but still not third-party confirmation.",
            "Nothing in this file commits the receipt, edits a matrix or promotes sample evidence to full-pool evidence.",
        ],
    }


def cmd_write(a) -> int:
    files = build_bundle(commit=a.commit, label=a.label, dispatch_ref=a.dispatch_ref)
    root = Path(a.out)
    for rel, text in sorted(files.items()):
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        if rel.endswith(".sh"):
            path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    print(f"repro_pool_execution_packet: wrote {len(files)} generated files under {root}; "
          "prepared_not_executed: no workflow, image, container or world was run")
    return 0


def cmd_check(a) -> int:
    root = Path(a.packet_root)
    bad = bundle_problems(root, commit=a.commit, label=a.label, dispatch_ref=a.dispatch_ref)
    for x in bad:
        print(f"repro_pool_execution_packet check: {x}", file=sys.stderr)
    if bad:
        return 1
    print("repro_pool_execution_packet check: ok: exact-head sample/full execution packets are "
          "current, executable and typed prepared_not_executed; no execution is claimed")
    return 0


def cmd_bind(a) -> int:
    try:
        report = build_binding(Path(a.packet), Path(a.receipt), run_id=a.run_id,
                               observation_path=Path(a.observation) if a.observation else None)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"repro_pool_execution_packet bind: refused: {exc}", file=sys.stderr)
        return 1
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(_json_text(report))
    print(f"repro_pool_execution_packet bind: wrote {out}; classification "
          f"{report['classification']}; not tracked evidence and never third-party")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("write")
    w.add_argument("--commit", default=W18_INTEGRATED_HEAD)
    w.add_argument("--label", default=W18_LABEL)
    w.add_argument("--dispatch-ref", default=W18_DISPATCH_REF)
    w.add_argument("--out", default=str(DEFAULT_PACKET_ROOT))
    w.set_defaults(fn=cmd_write)
    c = sub.add_parser("check")
    c.add_argument("--packet-root", default=str(DEFAULT_PACKET_ROOT))
    c.add_argument("--commit", default=W18_INTEGRATED_HEAD)
    c.add_argument("--label", default=W18_LABEL)
    c.add_argument("--dispatch-ref", default=W18_DISPATCH_REF)
    c.set_defaults(fn=cmd_check)
    b = sub.add_parser("bind")
    b.add_argument("--packet", required=True)
    b.add_argument("--receipt", required=True)
    b.add_argument("--run-id", required=True)
    b.add_argument("--observation")
    b.add_argument("--out", required=True)
    b.set_defaults(fn=cmd_bind)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
