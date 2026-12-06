"""One-command operator execution and local artifact binding (D273).

Offline tests except for reading the committed execution artifacts: no docker command is
run, no GitHub API is contacted, no workflow is dispatched, no Tesseract is run and no
world is regenerated. Synthetic receipts are built in memory with the same controls as
the packet tests.
"""
from __future__ import annotations

import copy
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


O = _load("repro_pool_operator_execution_t", ROOT / "scripts" / "repro_pool_operator_execution.py")
P = O.P
C = O.C
E = C._env_module()
W18 = P.W18_INTEGRATED_HEAD


def _git(*args):
    r = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True,
                       check=False)
    return r.stdout.strip()


def _state():
    dockerfile = P._at_commit(W18, C.DOCKERFILE_REL)
    lock = P._at_commit(W18, C.LOCK_REL)
    return {
        "is_clone": True,
        "commit": W18,
        "tree": _git("rev-parse", f"{W18}^{{tree}}"),
        "tracked_changes": [],
        "alternates": [],
        "dockerfile_sha256": C._sha256(dockerfile),
        "lock_sha256": C._sha256(lock),
        "base_image": C.base_image(dockerfile.decode()),
    }


def _report():
    version = min({b for v in E.manifest_builds().values() for b in v})
    return {"worlds_regenerated": 12, "worlds_matching": 12, "all_selected_match": True,
            "covers_all_selected_slices_in_full": False, "mismatches": [],
            "tesseract_version": version}


def _inner(tmp_path, state):
    case = next(c for c in E.control_cases(tmp_path) if c[2] == "manifest_build")
    env = {k: v for k, v in os.environ.items() if not k.startswith("GITHUB_")}
    r = E.build_receipt(E.probe(case[1]), ["--sample"], 0, _report(), env)
    r["git_commit"], r["git_dirty_generator"] = state["commit"], False
    r["probe"]["observation"]["source"] = "pinned_install"
    return r


def _left(state, inner):
    return {"created": True, "container_exit_code": 0, "inner_receipt": inner,
            "in_container": {"commit": state["commit"], "tracked_status": "",
                             "status_exit": "0", "untracked_before": "", "untracked_exit": "0",
                             "git_stderr": "", "uv": "uv 0", "os": "x",
                             "text_layout": {"pillow": "0", "raqm": True, "fribidi": "1"},
                             "pool_check_refused_by_image": False, "make_exit": 0}}


def _local_receipt(tmp_path):
    state = _state()
    C.fake_docker(tmp_path / "bin" / "docker", image=C.control_image(state))
    env = {"PATH": f"{tmp_path / 'bin'}:/usr/bin:/bin"}
    p = C.preflight(env, state)
    assert p["ready"] is True
    inner = _inner(tmp_path, state)
    return C.build_receipt(state, p, _left(state, inner), cpus=2, workers=2, scope="sample")


def _packet(scope="sample"):
    return json.loads((P.DEFAULT_PACKET_ROOT / scope / "EXECUTION_PACKET.json").read_text())


def test_plan_and_dry_runs_print_one_commands_without_creating_or_contacting_anything(tmp_path):
    script = ROOT / "scripts" / "repro_pool_operator_execution.py"
    workdir = tmp_path / "scratch"
    for argv, marker in (
        (["plan"], "one-command local exact-wave-18-head sample rehearsal"),
        (["local-sample", "--workdir", str(workdir)], "dry run only"),
        (["hosted", "--scope", "sample"], "dry run only"),
        (["hosted", "--scope", "full"], "--confirm-full"),
    ):
        r = subprocess.run([sys.executable, str(script), *argv], cwd=tmp_path,
                           capture_output=True, text=True, check=False)
        assert r.returncode == 0, (argv, r.stderr)
        assert marker in r.stdout
    assert not workdir.exists()
    local = subprocess.run([sys.executable, str(script), "local-sample", "--workdir", str(workdir)],
                           cwd=tmp_path, capture_output=True, text=True, check=False)
    assert "--execute" in local.stdout
    assert "--workers 2" in local.stdout
    assert "--full" not in local.stdout


def test_local_binding_types_a_valid_sample_as_local_exact_commit_and_never_hosted(tmp_path):
    packet = _packet("sample")
    receipt = _local_receipt(tmp_path)
    assert C.receipt_problems(receipt) == []
    assert O.local_binding_problems(packet, receipt) == []
    receipt_path = tmp_path / "container_receipt.json"
    receipt_path.write_text(json.dumps(receipt, indent=1) + "\n")
    binding = O.build_local_binding(P.DEFAULT_PACKET_ROOT / "sample", receipt_path, tracked=True)
    assert binding["schema"] == O.SCHEMA_LOCAL_BINDING
    assert binding["classification"] == (
        "self_reported_local_exact_commit_container_receipt_tracked_not_third_party")
    assert binding["counts_as"]["local_exact_commit_container_reproduction"] is True
    assert binding["counts_as"]["local_full_pool_container_reproduction"] is False
    assert binding["counts_as"]["hosted_execution"] is False
    assert binding["counts_as"]["third_party_execution"] is False
    assert binding["counts_as"]["tracked_repository_evidence"] is True
    untracked = O.build_local_binding(P.DEFAULT_PACKET_ROOT / "sample", receipt_path, tracked=False)
    assert untracked["counts_as"]["tracked_repository_evidence"] is False


def test_local_binding_rejects_scope_runner_network_image_or_full_overclaim(tmp_path):
    packet = _packet("sample")
    good = _local_receipt(tmp_path)
    variants = []
    hosted = copy.deepcopy(good)
    hosted["runner"]["kind"] = "github-actions"
    variants.append(hosted)
    github_metadata = copy.deepcopy(good)
    github_metadata["runner"]["github"] = {"GITHUB_RUN_ID": "1"}
    variants.append(github_metadata)
    wrong_commit = copy.deepcopy(good)
    wrong_commit["git_commit"] = "0" * 40
    variants.append(wrong_commit)
    wrong_outcome = copy.deepcopy(good)
    wrong_outcome["outcome"] = "reproduced_full"
    variants.append(wrong_outcome)
    wrong_network = copy.deepcopy(good)
    wrong_network["run"]["network"] = "bridge"
    variants.append(wrong_network)
    mutable_tag = copy.deepcopy(good)
    mutable_tag["run"]["image_reference"] = mutable_tag["image"]["tag"]
    variants.append(mutable_tag)
    wrong_harness = copy.deepcopy(good)
    wrong_harness["harness_script_sha256"] = "0" * 64
    variants.append(wrong_harness)
    for receipt in variants:
        assert O.local_binding_problems(packet, receipt)


def test_hosted_full_execution_requires_the_literal_confirmation_before_dispatch(tmp_path):
    script = ROOT / "scripts" / "repro_pool_operator_execution.py"
    r = subprocess.run([sys.executable, str(script), "hosted", "--scope", "full", "--execute"],
                       cwd=tmp_path, capture_output=True, text=True, check=False)
    assert r.returncode == O.EXIT_REFUSED
    assert "refusing full pool" in r.stderr
    assert not list(tmp_path.iterdir())
    sample = subprocess.run([sys.executable, str(script), "hosted", "--scope", "sample",
                             "--execute", "--confirm-full", P.FULL_CONFIRMATION],
                            cwd=tmp_path, capture_output=True, text=True, check=False)
    assert sample.returncode == O.EXIT_REFUSED
    assert "sample scope is refused" in sample.stderr


def test_committed_operator_execution_artifacts_are_bound_and_not_overclaimed():
    bad = O.artifact_problems()
    assert bad == []
    report = json.loads(O.DEFAULT_REPORT.read_text())
    receipt = json.loads(O.DEFAULT_RECEIPT.read_text())
    binding = json.loads(O.DEFAULT_BINDING.read_text())
    assert report["schema"] == O.SCHEMA_REPORT
    assert report["decision"] == "D273"
    assert report["execution_state"] == "executed_local_sample_reproduced"
    assert report["reference"]["commit"] == W18
    assert report["evidence_boundary"]["is_full_pool_reproduction"] is False
    assert report["evidence_boundary"]["is_hosted_execution"] is False
    assert report["evidence_boundary"]["is_third_party_execution"] is False
    assert report["counts_as"]["tracked_repository_evidence"] is True
    assert receipt["git_commit"] == W18
    assert receipt["pool_scope"] == "sample"
    assert receipt["outcome"] == "reproduced_sample"
    assert binding["receipt"]["sha256"] == O._sha256(O.DEFAULT_RECEIPT.read_bytes())
    for text in (O.DEFAULT_REPORT.read_text(), O.DEFAULT_BINDING.read_text(),
                 O.DEFAULT_RECEIPT.read_text()):
        assert "/home/" not in text and "/Users/" not in text


def test_operator_report_tamperings_are_rejected():
    report = json.loads(O.DEFAULT_REPORT.read_text())
    for change in (
        lambda x: x["evidence_boundary"].update(is_full_pool_reproduction=True),
        lambda x: x["evidence_boundary"].update(is_third_party_execution=True),
        lambda x: x["evidence_boundary"].update(extends_to_other_machines=True),
        lambda x: x["counts_as"].update(local_full_pool_container_reproduction=True),
        lambda x: x["result"].update(outcome="reproduced_full"),
        lambda x: x.update(execution_state="prepared_not_executed"),
    ):
        bad = copy.deepcopy(report)
        change(bad)
        assert O.report_problems(bad)
