"""The container route of the pool check: its preflight, its refusals and its
receipts (D201, extended in D216).

Everything here is offline: `docker` is a shell script written into tmp_path,
no image is built and no container is started. The tracked container receipt
is read as a file; the run that wrote it is not repeated."""
from __future__ import annotations

import copy
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "repro_pool_container.py"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


C = _load("repro_pool_container_t", SCRIPT)
E = C._env_module()


# ------------------------------------------------------------- the preflight

def test_every_host_verdict_has_a_control_and_gets_it(tmp_path):
    cases = C.control_cases(tmp_path)
    assert {want for *_x, want in cases} == set(C.VERDICTS)
    for name, env, state, want in cases:
        p = C.preflight(env, state)
        assert p["verdict"] == want, name
        assert p["ready"] is (want == "ready"), name


def test_a_build_needs_no_image_and_is_still_refused_without_docker(tmp_path):
    cases = {name: (env, state) for name, env, state, _w in C.control_cases(tmp_path)}
    env, state = cases["a daemon without an image of this commit"]
    assert C.preflight(env, state, for_build=True)["verdict"] == "ready"
    for name in ("no docker on PATH", "docker without a daemon", "a tracked file changed"):
        env, state = cases[name]
        p = C.preflight(env, state, for_build=True)
        assert p["verdict"] in C.BUILD_BLOCKERS and not p["ready"], name


def test_the_commands_name_the_commit_the_exact_image_and_cut_the_network():
    s = C.control_state()
    build = C.build_argv(s)
    assert build[:4] == ["docker", "build", "-f", C.DOCKERFILE_REL] and build[-1] == "-"
    for k, v in C.want_labels(s).items():
        assert f"{k}={v}" in build
    image_id = "sha256:" + "1" * 64
    run = C.run_argv(s, cpus=2, workers=2, image_id=image_id, shown=True)
    assert run[run.index("--network") + 1] == "none"
    assert any(x.endswith("/.git:ro") for x in run)  # the clone's .git, read-only
    assert f"MALHA_EXPECT_COMMIT={s['commit']}" in run
    assert image_id in run and C.image_tag(s["commit"]) not in run  # never the mutable tag
    assert "MALHA_POOL_SCOPE=sample" in run
    full = C.run_argv(s, cpus=2, workers=2, scope="full", image_id=image_id)
    assert "MALHA_POOL_SCOPE=full" in full and full[-1] == C.INNER_FULL
    shared = C.run_argv({**s, "alternates": ["/srv/store/objects"]}, cpus=2, workers=2)
    assert "/srv/store/objects:/srv/store/objects:ro" in shared
    # inside, the pool check runs only behind the exact comparison with the commit
    inner = C.INNER
    assert inner.index("MALHA_EXPECT_COMMIT") < inner.index("make repro-pool-receipt")
    assert "git ls-files --others --exclude-standard" in inner
    assert "make repro-pool-full-receipt" in C.INNER_FULL
    assert C.INNER_FULL != C.INNER and C.INNER_V1 != C.INNER
    assert "push" not in inner and "curl" not in inner


# ---------------------------------------------------------------- receipts

def _report(n=12, match=12, full=False):
    version = min({b for v in E.manifest_builds().values() for b in v})
    return {"worlds_regenerated": n, "worlds_matching": match, "all_selected_match": n == match,
            "covers_all_selected_slices_in_full": full,
            "mismatches": [] if n == match else [{"slice": "subtle", "world": "x"}],
            "tesseract_version": version}


def _inner(tmp_path, state, report=None, exit_code=0, full=False):
    case = next(c for c in E.control_cases(tmp_path) if c[2] == "manifest_build")
    env = {k: v for k, v in os.environ.items() if not k.startswith("GITHUB_")}
    args = [] if full else ["--sample"]
    r = E.build_receipt(E.probe(case[1]), args, exit_code,
                        _report(full=full) if report is None else report, env)
    r["git_commit"], r["git_dirty_generator"] = state["commit"], False
    r["probe"]["observation"]["source"] = "pinned_install"
    return r


def _ready(tmp_path):
    name, env, state, _w = C.control_cases(tmp_path)[-1]
    assert name == "an image of this commit"
    return state, C.preflight(env, state)


def _left(state, inner, **inside):
    return {"created": True, "container_exit_code": 0, "inner_receipt": inner,
            "in_container": {"commit": state["commit"], "tracked_status": "",
                             "status_exit": "0", "untracked_before": "", "untracked_exit": "0",
                             "git_stderr": "", "uv": "uv 0", "os": "x",
                             "text_layout": {"pillow": "0", "raqm": True, "fribidi": "1"},
                             "pool_check_refused_by_image": False,
                             "make_exit": 0 if inner else None, **inside}}


def _reproduced(tmp_path):
    state, p = _ready(tmp_path)
    return C.build_receipt(state, p, _left(state, _inner(tmp_path, state)), cpus=2, workers=2)


def test_a_reproduction_in_the_container_reads_as_a_local_sample(tmp_path):
    r = _reproduced(tmp_path)
    assert r["outcome"] == "reproduced_sample" and not C.receipt_problems(r)
    assert r["runner"] == {"kind": "local", "container": "docker", "github": None}
    assert "runner block says whether" in r["reading"] and "not all of" in r["reading"]
    assert "not third-party confirmation" in r["reading"]
    assert r["run"]["network"] == "none" and r["image"]["base_pinned_by_digest"] is True
    assert r["harness_version"] == 3 and r["pool_scope"] == "sample"
    assert r["claim"] == C.claim_for("reproduced_sample", "local")
    assert r["claim"]["full_pool_reproduction"] is False
    assert r["run"]["image_reference"] == r["image"]["id"]
    assert r["run"]["image_reference"] in r["run"]["argv"]
    assert r["image"]["tag"] not in r["run"]["argv"]
    text = json.dumps(r)
    assert "/home/" not in text and "/Users/" not in text


def test_a_full_reproduction_is_possible_only_under_the_full_program(tmp_path):
    state, p = _ready(tmp_path)
    inner = _inner(tmp_path, state, full=True)
    r = C.build_receipt(state, p, _left(state, inner), cpus=2, workers=2, scope="full")
    assert r["outcome"] == "reproduced_full" and not C.receipt_problems(r)
    assert r["pool_scope"] == "full" and r["claim"]["full_pool_reproduction"] is True
    assert r["run"]["make_target"] == "repro-pool-full-receipt"
    assert r["run"]["inner_program_sha256"] == C._sha256(C.INNER_FULL.encode())
    as_sample = C.build_receipt(state, p, _left(state, inner), cpus=2, workers=2, scope="sample")
    assert C.receipt_problems(as_sample)


def test_a_v3_receipt_can_carry_self_reported_github_hosted_runner_metadata(tmp_path):
    state, p = _ready(tmp_path)
    inner = _inner(tmp_path, state)
    github = {"GITHUB_RUN_ID": "12345", "GITHUB_RUN_ATTEMPT": "1",
              "GITHUB_WORKFLOW": "repro-pool-container", "GITHUB_JOB": "container-pool-reproduction",
              "GITHUB_SHA": state["commit"], "GITHUB_REF": "refs/heads/x",
              "GITHUB_REPOSITORY": "o/r", "RUNNER_OS": "Linux", "ImageOS": "ubuntu24"}
    runner = {"kind": "github-actions", "github": github}
    r = C.build_receipt(state, p, _left(state, inner), cpus=2, workers=2, runner=runner)
    assert r["harness_version"] == 3 and r["outcome"] == "reproduced_sample"
    assert not C.receipt_problems(r)
    assert r["runner"]["kind"] == "github-actions"
    assert r["claim"]["hosted_run"] is True
    assert r["claim"]["full_pool_reproduction"] is False
    assert "not third-party confirmation" in r["reading"]
    assert r["inner_receipt"]["runner"]["kind"] == "local"  # no GitHub variable crosses into the container

    missing = copy.deepcopy(r)
    missing["runner"]["github"].pop("GITHUB_RUN_ID")
    assert C.receipt_problems(missing)
    wrong_claim = copy.deepcopy(r)
    wrong_claim["claim"]["hosted_run"] = False
    assert C.receipt_problems(wrong_claim)
    forged_local = copy.deepcopy(r)
    forged_local["runner"] = {"kind": "local", "container": "docker", "github": github}
    assert C.receipt_problems(forged_local)
    unknown = copy.deepcopy(r)
    unknown["runner"]["kind"] = "self-hosted-mystery"
    assert C.receipt_problems(unknown)
    not_object = copy.deepcopy(r)
    not_object["runner"] = "github-actions"
    assert C.receipt_problems(not_object)


def test_v1_and_v2_receipts_cannot_be_relabelled_as_hosted(tmp_path):
    r = _reproduced(tmp_path)
    for version in (1, 2):
        old = copy.deepcopy(r)
        old["harness_version"] = version
        old["reading"] = C.OUTCOMES_V1_2[old["outcome"]]
        if version == 1:
            old.pop("claim", None)
        else:
            old["claim"] = C.claim_for(old["outcome"])
        old["runner"] = {"kind": "github-actions", "container": "docker",
                         "github": {"GITHUB_RUN_ID": "1", "GITHUB_WORKFLOW": "x",
                                    "GITHUB_SHA": old["git_commit"]}}
        assert C.receipt_problems(old), version


def test_refusals_are_receipts_and_none_is_a_reproduction(tmp_path):
    cases = C.control_cases(tmp_path)
    for name, env, state, want in cases:
        if want in ("ready", "no_commit"):
            continue
        r = C.build_receipt(state, C.preflight(env, state), None, cpus=2, workers=2)
        assert r["outcome"] == "refused_host" and r["run"] is None, name
        assert r["inner_receipt"] is None and "not a reproduction" in r["reading"], name
        forged = {**r, "outcome": "reproduced_sample",
                  "reading": C.OUTCOMES["reproduced_sample"]}
        assert C.receipt_problems(forged), name
    state, p = _ready(tmp_path)
    left = _left(state, None, tracked_status="M Makefile", pool_check_refused_by_image=True)
    r = C.build_receipt(state, p, left, cpus=2, workers=2)
    assert r["outcome"] == "refused_image" and not C.receipt_problems(r)
    r["inner_receipt"] = _inner(tmp_path, state)
    assert C.receipt_problems(r)
    # the Tesseract inside refused, a hash differed, the container left nothing
    refused = E.build_receipt(E.probe(E.control_cases(tmp_path)[3][1]), ["--sample"], None, None,
                              {})
    refused["git_commit"], refused["git_dirty_generator"] = state["commit"], False
    r = C.build_receipt(state, p, _left(state, refused, make_exit=2), cpus=2, workers=2)
    assert r["outcome"] == "refused_environment" and not C.receipt_problems(r)
    bad = _inner(tmp_path, state, report=_report(12, 11), exit_code=1)
    r = C.build_receipt(state, p, _left(state, bad, make_exit=2), cpus=2, workers=2)
    assert r["outcome"] == "mismatch" and not C.receipt_problems(r)
    r = C.build_receipt(state, p, _left(state, None), cpus=2, workers=2)
    assert r["outcome"] == "error" and not C.receipt_problems(r)


TAMPERINGS = [
    ("a hosted runner", lambda r: r["runner"].update(kind="github-actions")),
    ("the network left on", lambda r: r["run"].update(network="bridge")),
    ("a command without --network none",
     lambda r: r["run"].update(argv=[x for x in r["run"]["argv"] if x != "none"])),
    ("an image of another commit", lambda r: r["image"]["labels"].update(
        {"malha.commit": "a" * 40})),
    ("an image of another Dockerfile", lambda r: r["image"].update(dockerfile_sha256="a" * 64)),
    ("a base said to be pinned and named by tag", lambda r: r["image"].update(
        base_image="ubuntu:24.04")),
    ("no image", lambda r: r.update(image=None)),
    ("another commit inside", lambda r: r["run"]["in_container"].update(commit="a" * 40)),
    ("changed files inside", lambda r: r["run"]["in_container"].update(
        tracked_status="M src/malha/forge/scans.py")),
    ("an in-container refusal left in", lambda r: r["run"]["in_container"].update(
        pool_check_refused_by_image=True)),
    ("an unignored extra source file inside", lambda r: r["run"]["in_container"].update(
        untracked_before="src/malha/added.py\n")),
    ("the mutable image tag instead of the image id", lambda r: (
        r["run"].update(image_reference=r["image"]["tag"]),
        r["run"].update(argv=[r["image"]["tag"] if x == r["image"]["id"] else x
                              for x in r["run"]["argv"]]))),
    ("the exact image reference removed", lambda r: r["run"].update(image_reference=None)),
    ("the scope rewritten to full", lambda r: r["run"].update(scope="full")),
    ("the make target rewritten to full", lambda r: r["run"].update(
        make_target="repro-pool-full-receipt")),
    ("the claim calling the sample full-pool evidence", lambda r: r["claim"].update(
        full_pool_reproduction=True)),
    ("the claim extending to later commits", lambda r: r["claim"].update(
        extends_to_later_commits=True)),
    ("Pillow without Raqm", lambda r: r["run"]["in_container"]["text_layout"].update(raqm=False)),
    ("no reading of the text layout", lambda r: r["run"]["in_container"].update(
        text_layout=None)),
    ("make did not exit 0", lambda r: r["run"]["in_container"].update(make_exit=2)),
    ("another program inside", lambda r: r["run"].update(inner_program_sha256="a" * 64)),
    ("no inner receipt", lambda r: r.update(inner_receipt=None)),
    ("the inner receipt of another commit", lambda r: r["inner_receipt"].update(
        git_commit="a" * 40)),
    ("the inner receipt with changed generator files", lambda r: r["inner_receipt"].update(
        git_dirty_generator=True)),
    ("the inner receipt's worlds rewritten", lambda r: r["inner_receipt"]["pool_check"][
        "report"].update(worlds_matching=11)),
    ("a Tesseract from PATH", lambda r: r["inner_receipt"]["probe"]["observation"].update(
        source="path")),
    ("an inner mismatch under a reproduction", lambda r: r["inner_receipt"].update(
        outcome="mismatch", reading=E.OUTCOMES["mismatch"])),
    ("a sample presented as the whole pool", lambda r: r.update(outcome="reproduced_full")),
    ("the reading of another outcome", lambda r: r.update(reading=C.OUTCOMES["mismatch"])),
    ("a host refusal with a run", lambda r: r["preflight"].update(
        verdict="no_image", ready=False)),
    ("no commit", lambda r: r.update(git_commit="")),
]


@pytest.mark.parametrize("name,change", TAMPERINGS, ids=[n for n, _ in TAMPERINGS])
def test_a_tampered_reproduction_is_rejected(tmp_path, name, change):
    r = _reproduced(tmp_path)
    assert not C.receipt_problems(r)
    change(r)
    assert C.receipt_problems(r), name


# ----------------------------------------------------- the commands, end to end

def _cli(args, env, tmp_path):
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True,
                          check=False, cwd=ROOT, env={**env, "HOME": str(tmp_path)})


def _logged_docker(tmp_path, **kw):
    calls = tmp_path / "calls.log"
    C.fake_docker(tmp_path / "bin" / "docker", calls=calls, **kw)
    return {"PATH": f"{tmp_path / 'bin'}:/usr/bin:/bin"}, calls


def _started(calls: Path) -> list[str]:
    seen = calls.read_text().splitlines() if calls.exists() else []
    return [c for c in seen if c.split(" ")[0] in ("build", "create", "start", "run", "cp", "rm")]


def test_plan_calls_no_docker_and_writes_nothing(tmp_path):
    env, calls = _logged_docker(tmp_path)
    r = _cli(["plan"], env, tmp_path)
    assert r.returncode == 0, r.stderr
    assert "--network none" in r.stdout and "git archive --format=tar" in r.stdout
    assert "plan only" in r.stdout and not calls.exists()
    f = _cli(["plan", "--full"], env, tmp_path)
    assert f.returncode == 0 and "make repro-pool-full-receipt" in f.stdout
    assert "every selected world" in f.stdout and not calls.exists()


def test_run_and_build_on_a_host_without_an_image_start_nothing(tmp_path):
    env, calls = _logged_docker(tmp_path)  # a daemon, no image
    out = tmp_path / "receipt.json"
    r = _cli(["run", "--out", str(out)], env, tmp_path)
    assert r.returncode == C.EXIT_REFUSED and "REFUSED" in r.stderr
    receipt = json.loads(out.read_text())
    # a clone with uncommitted work is refused one step earlier; both are host refusals
    assert receipt["preflight"]["verdict"] in ("no_image", "tracked_files_differ")
    assert receipt["outcome"] == "refused_host" and receipt["inner_receipt"] is None
    assert not _started(calls)
    c = _cli(["check", "--receipt", str(out)], env, tmp_path)
    assert c.returncode == 0 and "outcome refused_host" in c.stdout
    receipt["outcome"], receipt["reading"] = "reproduced_sample", C.OUTCOMES["reproduced_sample"]
    out.write_text(json.dumps(receipt))
    c = _cli(["check", "--receipt", str(out)], env, tmp_path)
    assert c.returncode == 1 and "the host was refused" in c.stderr
    # a PATH with git and no docker: on a host whose /usr/bin holds docker, /usr/bin on the
    # PATH would build an image here (it did, at the wave-14 integration, D211)
    tools = tmp_path / "tools"
    tools.mkdir()
    (tools / "git").symlink_to(shutil.which("git"))
    nodocker = {"PATH": f"{tmp_path / 'none'}:{tools}"}
    b = _cli(["build"], nodocker, tmp_path)
    assert b.returncode == C.EXIT_REFUSED and "Nothing was built" in b.stderr
    assert _cli(["preflight"], nodocker, tmp_path).returncode == C.EXIT_REFUSED


def test_controls_command_passes_on_any_machine(tmp_path):
    r = _cli(["controls"], {"PATH": "/usr/bin:/bin"}, tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "FAIL" not in r.stdout and "nothing reproduced" in r.stdout


# ------------------------------------------------------- the tracked records

def test_the_tracked_container_receipt_reads_as_what_it_recorded():
    """Whatever the receipt says (a reproduction of the sample, or a refusal),
    it must follow from what it recorded, be local, and hold no home path."""
    text = C.CONTAINER_RECEIPT.read_text()
    r = json.loads(text)
    assert not C.receipt_problems(r)
    assert r["runner"]["kind"] == "local" and "/home/" not in text and "/Users/" not in text
    assert r["outcome"] != "reproduced_full"  # the harness runs the sample only
    if r["outcome"] == "reproduced_sample":
        rep = r["inner_receipt"]["pool_check"]["report"]
        assert rep["covers_all_selected_slices_in_full"] is False
        assert rep["worlds_regenerated"] == rep["worlds_matching"] > 0
        for name, sl in rep["slices"].items():
            assert sl["worlds_regenerated"] < sl["worlds_in_committed_manifest"], name
        assert r["run"]["network"] == "none"
    c = subprocess.run([sys.executable, str(SCRIPT), "check"], capture_output=True, text=True,
                       check=False, cwd=ROOT)
    assert c.returncode == 0, c.stderr
    assert "not a hosted run; not the whole pool" in c.stdout
    row = {x["file"]: x for x in E.status_rows()}["results/repro/pool_env/container_receipt.json"]
    assert row["counts_as_full_pool_reproduction"] is False
    assert row["runner"] == "local" and row["commit"] == r["git_commit"]
    assert row["outcome"] == r["outcome"]


def test_the_w15_container_receipt_is_exact_image_current_input_sample_evidence():
    """The wave-15 receipt is a stronger local sample: exact image reference,
    exact in-container source comparison, no input of the run changed at the
    commit that adds it. It is still not full-pool or exact final-head evidence."""
    path = ROOT / "results" / "repro" / "pool_env" / "container_receipt_w15.json"
    r = json.loads(path.read_text())
    assert not C.receipt_problems(r)
    assert r["harness_version"] == 2 and r["outcome"] == "reproduced_sample"
    assert r["pool_scope"] == "sample" and r["claim"]["full_pool_reproduction"] is False
    assert r["claim"]["extends_to_later_commits"] is False
    assert r["run"]["image_reference"] == r["image"]["id"]
    assert r["run"]["image_reference"] in r["run"]["argv"]
    assert r["image"]["tag"] not in r["run"]["argv"]
    inside = r["run"]["in_container"]
    assert inside["untracked_before"] == "" and inside["untracked_exit"] == "0"
    rep = r["inner_receipt"]["pool_check"]["report"]
    assert rep["covers_all_selected_slices_in_full"] is False
    row = {x["file"]: x for x in E.status_rows()}[str(path.relative_to(ROOT))]
    assert row["scope"] == "sample" and row["counts_as_full_pool_reproduction"] is False


W15_INTEGRATED_HEAD = "00df87dc626cf1664900e883d12614b96ff67a0e"
W16_INTEGRATED_HEAD = "b881778410975b6e172cf2c6d17b8ab668ac1cb4"


def test_the_w16_container_receipt_is_exact_integrated_head_sample_evidence():
    """The wave-16 refresh names the wave-15 integrated head itself. It is a
    local sample in the exact image, never full-pool evidence, and not evidence
    of the later lane or integration head."""
    path = ROOT / "results" / "repro" / "pool_env" / "container_receipt_w16.json"
    r = json.loads(path.read_text())
    assert not C.receipt_problems(r)
    assert r["git_commit"] == W15_INTEGRATED_HEAD
    assert r["harness_version"] == 2 and r["outcome"] == "reproduced_sample"
    assert r["pool_scope"] == "sample" and r["claim"] == C.claim_for("reproduced_sample")
    assert r["claim"]["scope_of_reproduction"] == "sample"
    assert r["claim"]["full_pool_reproduction"] is False
    assert r["claim"]["extends_to_later_commits"] is False
    assert r["claim"]["hosted_run"] is False
    assert r["run"]["image_reference"] == r["image"]["id"]
    assert r["run"]["image_reference"] in r["run"]["argv"]
    assert r["image"]["tag"] not in r["run"]["argv"]
    inside = r["run"]["in_container"]
    assert inside["commit"] == W15_INTEGRATED_HEAD
    assert inside["tracked_status"] == "" and inside["untracked_before"] == ""
    rep = r["inner_receipt"]["pool_check"]["report"]
    assert rep["covers_all_selected_slices_in_full"] is False
    row = {x["file"]: x for x in E.status_rows()}[str(path.relative_to(ROOT))]
    assert row["commit"] == W15_INTEGRATED_HEAD
    assert row["scope"] == "sample" and row["counts_as_full_pool_reproduction"] is False


def test_the_w17_container_receipt_is_exact_wave16_final_head_sample_evidence():
    """The wave-17 refresh names the wave-16 integrated final head itself. It
    closes exact-head local sample container evidence for that commit without
    closing full-pool, hosted or third-party evidence."""
    path = ROOT / "results" / "repro" / "pool_env" / "container_receipt_w17.json"
    r = json.loads(path.read_text())
    assert not C.receipt_problems(r)
    assert r["git_commit"] == W16_INTEGRATED_HEAD
    assert r["git_tree"] == "695632ea190c5b66e49346ac496e07d21b80e816"
    assert r["harness_version"] == 2 and r["outcome"] == "reproduced_sample"
    assert r["pool_scope"] == "sample" and r["claim"] == C.claim_for("reproduced_sample")
    assert r["claim"]["scope_of_reproduction"] == "sample"
    assert r["claim"]["full_pool_reproduction"] is False
    assert r["claim"]["extends_to_later_commits"] is False
    assert r["claim"]["extends_to_other_machines"] is False
    assert r["claim"]["hosted_run"] is False
    assert r["image"]["labels"]["malha.commit"] == W16_INTEGRATED_HEAD
    assert r["run"]["image_reference"] == r["image"]["id"]
    assert r["run"]["image_reference"] in r["run"]["argv"]
    assert r["image"]["tag"] not in r["run"]["argv"]
    inside = r["run"]["in_container"]
    assert inside["commit"] == W16_INTEGRATED_HEAD
    assert inside["tracked_status"] == "" and inside["untracked_before"] == ""
    assert inside["make_exit"] == 0 and inside["text_layout"]["raqm"] is True
    rep = r["inner_receipt"]["pool_check"]["report"]
    assert rep["covers_all_selected_slices_in_full"] is False
    row = {x["file"]: x for x in E.status_rows()}[str(path.relative_to(ROOT))]
    assert row["commit"] == W16_INTEGRATED_HEAD
    assert row["scope"] == "sample" and row["counts_as_full_pool_reproduction"] is False


def test_every_tracked_container_receipt_keeps_the_machine_readable_scope_boundary():
    """The committed claims are machine-readable in both directions: a sample
    never carries the full-pool bit, and only the full program's outcome may."""
    rows = {x["file"]: x for x in E.status_rows()}
    for path in sorted((ROOT / "results" / "repro" / "pool_env").glob("container_receipt*.json")):
        r = json.loads(path.read_text())
        assert not C.receipt_problems(r), path.name
        version = r.get("harness_version", 1)
        if version == 1:
            assert r["outcome"] != "reproduced_full", path.name
            continue
        runner_kind = (r.get("runner") or {}).get("kind", "local")
        assert r["claim"] == C.claim_for(r["outcome"], runner_kind), path.name
        assert r["claim"]["hosted_run"] is (runner_kind == "github-actions")
        assert r["claim"]["scope_of_reproduction"] in ("none", "sample", "full")
        assert r["claim"]["full_pool_reproduction"] is (r["outcome"] == "reproduced_full")
        row = rows[str(path.relative_to(ROOT))]
        assert row["counts_as_full_pool_reproduction"] is (
            row["scope"] == "full" and row["outcome"] == "reproduced_full")
        if r["outcome"] == "reproduced_sample":
            assert row["scope"] == "sample" and row["counts_as_full_pool_reproduction"] is False


def test_the_log_of_the_image_without_fribidi_is_kept_and_is_not_a_receipt():
    log = (ROOT / "results" / "repro" / "pool_env" / "container_trial_no_fribidi.log").read_text()
    assert "not a\n# receipt" in log and "receipt not written: no commit" in log
    assert "verify_pool_repro: FAIL" in log and "MISMATCH confirmatory clean/" in log


def test_runbook_makefile_and_container_file_agree_with_the_script():
    mk = (ROOT / "Makefile").read_text()
    for target in ("plan", "full-plan", "preflight", "build", "receipt", "full-receipt",
                   "check", "controls"):
        t = f"repro-pool-container-{target}"
        assert re.search(rf"^\.PHONY:.*(?:\\\n.*)*\b{t}\b", mk, re.MULTILINE), t
        assert re.search(rf"^{t}:", mk, re.MULTILINE), t
    book = (ROOT / "docs" / "REPRO_POOL_RUNBOOK.md").read_text()
    for word in (*C.VERDICTS, *C.OUTCOMES):
        assert f"`{word}`" in book, word
    docker = (ROOT / C.DOCKERFILE_REL).read_text()
    assert "@sha256:" in (C.base_image(docker) or "")  # the base by digest
    assert re.search(r"astral\.sh/uv/\d+\.\d+\.\d+/install\.sh", docker)  # uv by version
    assert re.search(r"apt-get install[^\n]*\n\s+libfribidi0", docker)  # Raqm needs it
    assert not re.search(r"apt-get install(?:[^\n]*\\\n)*[^\n]*tesseract", docker)
    assert "repro-pool-full-receipt" in mk and "repro-pool-evidence-check" in mk
    assert "repro-pool-container-readiness-check" in mk
    assert "container_receipt_w15.json" in book and "container_receipt_w16.json" in book
    assert "container_receipt_w17.json" in book
    assert "container_evidence_matrix_w16.json" in book and "container_evidence_matrix_w17.json" in book
    assert "container_evidence_readiness_w17.json" in book and "workflow_dispatch" in book
    assert "exact inspected image" in book and "never evidence of the whole pool" in book
    assert "no full-pool container reproduction is claimed" in book
    assert "tracked_container_evidence_absent_at_reference" in book
    assert copy.deepcopy(C.LABELS) == tuple(C.want_labels(C.control_state()))
