"""Exact-head execution packets for manual hosted container reproduction (D258).

Offline tests: no docker, no GitHub API, no workflow dispatch, no Tesseract and no
world regeneration. The only shell scripts executed are the generated dispatch files
in their no-network dry-run mode.
"""
from __future__ import annotations

import copy
import importlib.util
import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


P = _load("repro_pool_execution_packet_t", ROOT / "scripts" / "repro_pool_execution_packet.py")
C = P.C
E = C._env_module()
W18 = P.W18_INTEGRATED_HEAD
RUN_ID = "123456789"


def _packet(scope="sample"):
    return json.loads((P.DEFAULT_PACKET_ROOT / scope / "EXECUTION_PACKET.json").read_text())


def test_the_committed_packet_tree_is_the_deterministic_rendering_and_not_evidence():
    assert P.bundle_problems() == []
    index = json.loads((P.DEFAULT_PACKET_ROOT / "EXECUTION_PACKETS.json").read_text())
    assert index["schema"] == P.SCHEMA_INDEX
    assert index["execution_state"] == "prepared_not_executed"
    assert index["reference"]["commit"] == W18
    assert index["dispatch_ref"] == P.W18_DISPATCH_REF
    assert index["evidence_boundary"] == {
        "generation_started_no_container": True,
        "generation_dispatched_no_workflow": True,
        "generation_regenerated_no_world": True,
        "no_receipt_is_included": True,
        "third_party_execution": False,
    }
    assert [x["scope"] for x in index["packets"]] == ["sample", "full"]
    for scope in P.SCOPES:
        p = _packet(scope)
        assert P.packet_semantic_problems(p) == []
        assert p["reference"]["harness"]["harness_version"] == 3
        assert p["execution_state"] == "prepared_not_executed"
        assert not any(p["evidence_boundary"].values())


def test_the_packet_pins_the_dispatch_ref_to_the_exact_target_commit_and_scope():
    sample = _packet("sample")
    full = _packet("full")
    for p in (sample, full):
        d = p["manual_hosted_dispatch"]
        assert d["expected_dispatch_head"] == W18
        assert d["inputs"]["commit"] == W18
        assert f"commit={W18}" in d["command"]
        assert d["artifact_name"].endswith("-<run-id>")
        assert p["required_receipt"]["runner_kind"] == "github-actions"
        assert p["required_receipt"]["inner_runner_kind"] == "local"
    assert sample["required_receipt"]["outcome"] == "reproduced_sample"
    assert sample["manual_hosted_dispatch"]["inputs"]["full_pool_confirmation"] == ""
    assert full["required_receipt"]["outcome"] == "reproduced_full"
    assert full["manual_hosted_dispatch"]["inputs"]["full_pool_confirmation"] == (
        P.FULL_CONFIRMATION)
    assert "full_pool_confirmation=" + P.FULL_CONFIRMATION in (
        full["manual_hosted_dispatch"]["command_shell"])
    assert "full_pool_confirmation=" not in sample["manual_hosted_dispatch"]["command_shell"]


def test_generated_shell_parses_and_dispatch_dry_run_contacts_nothing(tmp_path):
    for scope in P.SCOPES:
        for name in ("dispatch_manual_hosted.sh", "collect_manual_hosted_receipt.sh"):
            path = P.DEFAULT_PACKET_ROOT / scope / name
            assert os.access(path, os.X_OK)
            text = path.read_text()
            assert subprocess.run(["bash", "-n"], input=text, text=True,
                                  capture_output=True, check=False).returncode == 0
        dispatch = P.DEFAULT_PACKET_ROOT / scope / "dispatch_manual_hosted.sh"
        r = subprocess.run([str(dispatch)], cwd=tmp_path, capture_output=True, text=True,
                           check=False)
        assert r.returncode == 0, r.stderr
        assert "dry run only; no workflow was dispatched" in r.stdout
        assert "gh workflow run repro-pool-container.yml" in r.stdout
        assert "--execute" in r.stdout
        # The dry run exits before the exact-head ls-remote and before gh. It can
        # therefore be run outside a clone and with neither program on PATH.
        assert r.stderr == ""


def test_packet_semantic_controls_reject_execution_or_evidence_overclaiming():
    p = _packet("sample")
    for change in (
        lambda x: x.update(execution_state="executed"),
        lambda x: x["evidence_boundary"].update(is_hosted_execution=True),
        lambda x: x["evidence_boundary"].pop("run_observed"),
        lambda x: x["manual_hosted_dispatch"]["inputs"].update(scope="full"),
        lambda x: x["manual_hosted_dispatch"].update(expected_dispatch_head="0" * 40),
        lambda x: x["required_receipt"].update(outcome="reproduced_full"),
        lambda x: x["intake"].update(never_third_party_execution=False),
    ):
        bad = copy.deepcopy(p)
        change(bad)
        assert P.packet_semantic_problems(bad)


def test_stale_or_missing_packet_files_are_rejected(tmp_path):
    import shutil
    shutil.copytree(P.DEFAULT_PACKET_ROOT, tmp_path / "packet")
    root = tmp_path / "packet"
    assert P.bundle_problems(root) == []
    stale = root / "sample" / "EXECUTION_PACKET.json"
    data = json.loads(stale.read_text())
    data["execution_state"] = "executed"
    stale.write_text(json.dumps(data, indent=1) + "\n")
    assert any("sample" in x or "stale" in x for x in P.bundle_problems(root))
    (root / "full" / "dispatch_manual_hosted.sh").unlink()
    assert any("missing generated packet file" in x for x in P.bundle_problems(root))


# ---------------------------------------------------------------------
# offline binding of a synthetic but self-consistent hosted receipt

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


def _report(full=False):
    version = min({b for v in E.manifest_builds().values() for b in v})
    return {"worlds_regenerated": 12, "worlds_matching": 12, "all_selected_match": True,
            "covers_all_selected_slices_in_full": full, "mismatches": [],
            "tesseract_version": version}


def _inner(tmp_path, state, full=False):
    case = next(c for c in E.control_cases(tmp_path) if c[2] == "manifest_build")
    env = {k: v for k, v in os.environ.items() if not k.startswith("GITHUB_")}
    args = [] if full else ["--sample"]
    r = E.build_receipt(E.probe(case[1]), args, 0, _report(full), env)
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


def _hosted_receipt(tmp_path, scope="sample"):
    state = _state()
    C.fake_docker(tmp_path / "bin" / "docker", image=C.control_image(state))
    env = {"PATH": f"{tmp_path / 'bin'}:/usr/bin:/bin"}
    p = C.preflight(env, state)
    assert p["ready"] is True
    github = {"GITHUB_RUN_ID": RUN_ID, "GITHUB_RUN_ATTEMPT": "1",
              "GITHUB_WORKFLOW": "repro-pool-container", "GITHUB_JOB": "container-pool-reproduction",
              "GITHUB_SHA": state["commit"], "GITHUB_REF": "refs/heads/" + P.W18_DISPATCH_REF,
              "GITHUB_REPOSITORY": "caiotheodoro/malha", "RUNNER_OS": "Linux",
              "ImageOS": "ubuntu24"}
    inner = _inner(tmp_path, state, full=scope == "full")
    return C.build_receipt(state, p, _left(state, inner), cpus=2, workers=2, scope=scope,
                           runner={"kind": "github-actions", "github": github})


def _write_binding(tmp_path, receipt, scope="sample", run_id=RUN_ID, observation=None):
    packet_dir = tmp_path / f"packet_{scope}"
    packet_dir.mkdir(exist_ok=True)
    (packet_dir / "EXECUTION_PACKET.json").write_text(
        (P.DEFAULT_PACKET_ROOT / scope / "EXECUTION_PACKET.json").read_text())
    receipt_path = tmp_path / "hosted_container_receipt.json"
    receipt_path.write_text(json.dumps(receipt, indent=1) + "\n")
    obs_path = None
    if observation is not None:
        obs_path = tmp_path / "run.json"
        obs_path.write_text(json.dumps(observation) + "\n")
    out = tmp_path / "HOSTED_BINDING.json"
    return P.build_binding(packet_dir, receipt_path, run_id=run_id,
                           observation_path=obs_path), out


def test_binding_types_a_valid_hosted_receipt_as_unobserved_and_never_third_party(tmp_path):
    receipt = _hosted_receipt(tmp_path)
    assert C.receipt_problems(receipt) == []
    report, _out = _write_binding(tmp_path, receipt)
    assert report["schema"] == P.SCHEMA_BINDING
    assert report["classification"] == (
        "self_reported_github_hosted_container_receipt_unobserved_not_tracked")
    assert report["self_reported_until_api_observed"] is True
    assert report["counts_as"]["self_reported_exact_commit_container_reproduction"] is True
    assert report["counts_as"]["self_reported_full_pool_container_reproduction"] is False
    assert report["counts_as"]["github_api_observed_full_pool_container_reproduction"] is False
    assert report["counts_as"]["github_api_observed_hosted_execution"] is False
    assert report["counts_as"]["third_party_execution"] is False
    assert report["counts_as"]["tracked_repository_evidence"] is False


def test_binding_with_a_consistent_actions_observation_is_observed_but_not_third_party(tmp_path):
    receipt = _hosted_receipt(tmp_path)
    observation = {"id": int(RUN_ID), "head_sha": W18, "head_branch": P.W18_DISPATCH_REF,
                   "event": "workflow_dispatch", "status": "completed", "conclusion": "success",
                   "run_attempt": 1, "name": "repro-pool-container", "path": P.WORKFLOW_REL}
    report, _out = _write_binding(tmp_path, receipt, observation=observation)
    assert report["classification"] == (
        "github_api_observed_github_hosted_container_receipt_not_tracked")
    assert report["self_reported_until_api_observed"] is False
    assert report["counts_as"]["github_api_observed_hosted_execution"] is True
    assert report["counts_as"]["third_party_execution"] is False
    assert report["counts_as"]["tracked_repository_evidence"] is False


def test_binding_refuses_scope_outcome_runner_or_run_id_substitution(tmp_path):
    packet = _packet("sample")
    good = _hosted_receipt(tmp_path)
    variants = []
    wrong_run = copy.deepcopy(good)
    wrong_run["runner"]["github"]["GITHUB_RUN_ID"] = "98765"
    variants.append(wrong_run)
    local = copy.deepcopy(good)
    local["runner"]["kind"] = "local"
    variants.append(local)
    wrong_harness = copy.deepcopy(good)
    wrong_harness["harness_script_sha256"] = "0" * 64
    variants.append(wrong_harness)
    wrong_repository = copy.deepcopy(good)
    wrong_repository["runner"]["github"]["GITHUB_REPOSITORY"] = "example/not-malha"
    variants.append(wrong_repository)
    wrong_image = copy.deepcopy(good)
    wrong_image["runner"]["github"]["ImageOS"] = "ubuntu22"
    variants.append(wrong_image)
    wrong_commit = copy.deepcopy(good)
    wrong_commit["git_commit"] = "0" * 40
    variants.append(wrong_commit)
    for receipt in variants:
        assert P.binding_problems(packet, receipt, run_id=RUN_ID)
    full_receipt = _hosted_receipt(tmp_path / "fullcase", scope="full")
    assert P.binding_problems(packet, full_receipt, run_id=RUN_ID)


def test_binding_refuses_an_inconsistent_actions_observation(tmp_path):
    packet = _packet("sample")
    receipt = _hosted_receipt(tmp_path)
    observation = {"id": int(RUN_ID) + 1, "head_sha": W18, "head_branch": P.W18_DISPATCH_REF,
                   "event": "workflow_dispatch", "status": "completed", "conclusion": "success",
                   "run_attempt": 1, "name": "repro-pool-container", "path": P.WORKFLOW_REL}
    assert P.binding_problems(packet, receipt, run_id=RUN_ID, observation=observation)
    observation["id"] = int(RUN_ID)
    observation["conclusion"] = "failure"
    assert P.binding_problems(packet, receipt, run_id=RUN_ID, observation=observation)
    observation["conclusion"] = "success"
    observation["path"] = ".github/workflows/repro.yml"
    assert P.binding_problems(packet, receipt, run_id=RUN_ID, observation=observation)
