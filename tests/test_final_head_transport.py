"""Pinned observations of mutable final-head transport refs (results/ci/final_head_transport.py).

The scratch cases use file-path remotes only. They show the three bindings the lane adds:
ref advertisement -> immutable git object -> archived bundle bytes. Movement and deletion
controls are written as rows, never dropped. No network, token, or test suite run.
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CI = ROOT / "results/ci"


def _load(name: str):
    key = f"_malha_test_final_head_transport_{name}"
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, CI / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        spec.loader.exec_module(mod)
    return sys.modules[key]


tr = _load("final_head_transport")
fx, ft = tr.fx, tr.ft
ID = ["-c", "user.name=t", "-c", "user.email=t" + "@" + "example.invalid"]


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *ID, *args], cwd=repo, check=True, capture_output=True,
                          text=True).stdout.strip()


def _made(tmp: Path) -> tuple[Path, Path]:
    """A scratch repository with one green local row at HEAD, and its exported bundle."""
    repo = tmp / "repo"
    (repo / "results/ci").mkdir(parents=True)
    (repo / "a.txt").write_text("a\n")
    _git(repo, "init", "-q")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "one")

    def runner(cmd, _repo):
        junit = Path(next(a for a in cmd if a.startswith("--junitxml=")).split("=", 1)[1])
        junit.write_text('<testsuites><testsuite><testcase classname="tests.t" name="t0"/>'
                         "</testsuite></testsuites>")
        return 0

    ft.run(repo, runner=runner, out=lambda _: None)
    dest = tmp / "bundle.json"
    assert fx.export(repo=repo, dest=dest, out=lambda _: None) == fx.OK
    return repo, dest


def _slot_handover():
    key = "_malha_test_transport_slot_handover"
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, CI / "slot_handover.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        spec.loader.exec_module(mod)
    return sys.modules[key]


def _remote_with_ref(tmp: Path, repo: Path, bundle: Path) -> tuple[Path, str]:
    head = _git(repo, "rev-parse", "HEAD")
    lines: list[str] = []
    sh = _slot_handover()
    assert sh.carry_out(bundle, repo, out=lines.append) == sh.OK, lines
    ref = sh.ref_of(bundle.read_bytes(), head)
    remote = tmp / "remote.git"
    _git(tmp, "init", "-q", "--bare", str(remote))
    _git(repo, "push", "-q", str(remote), ref)
    return remote, ref


def test_an_observation_binds_the_ref_to_the_blob_and_the_tracked_archive(tmp_path):
    repo, bundle = _made(tmp_path)
    remote, ref = _remote_with_ref(tmp_path, repo, bundle)
    data = bundle.read_bytes()
    obs = tr.observe(str(remote), repo, now="2000-01-01T00:00:00Z")
    assert obs["schema"] == tr.SCHEMA and len(obs["refs"]) == 1
    row = obs["refs"][0]
    want_obj = subprocess.run(["git", "hash-object", "--no-filters", "--stdin"], cwd=repo,
                              input=data, capture_output=True, check=True).stdout.decode().strip()
    assert row["ref"] == ref and row["object"] == want_obj
    assert row["blob_sha256"] == tr.sha256(data) and row["verification_state"] == "consistent"
    assert row["verdict"] == "green" and row["problems"] == []
    assert row["archived_in_tree"] is False           # transport alone is not durable evidence
    _, bad = tr.validate_observation(tr.dump(obs), repo)
    assert any("not archived in the tracked store" in p for p in bad)
    assert fx.store(bundle, repo, out=lambda _: None) == fx.OK
    obs = tr.observe(str(remote), repo, now="2000-01-01T00:00:01Z")
    assert obs["refs"][0]["archived_in_tree"] is True
    assert obs["refs"][0]["stored_path"].endswith(f"/{tr.sha256(data)[:16]}.json")
    assert tr.validate_observation(tr.dump(obs), repo)[1] == []
    assert obs["summary"]["archived_in_tree"] == 1


def _write_remote_blob(remote: Path, data: bytes) -> str:
    return subprocess.run(["git", "hash-object", "-w", "--stdin"], cwd=remote, input=data,
                          capture_output=True, check=True).stdout.decode().strip()


def test_moved_and_deleted_refs_are_detected_and_bad_rows_are_kept(tmp_path):
    repo, bundle = _made(tmp_path)
    remote, ref = _remote_with_ref(tmp_path, repo, bundle)
    data = bundle.read_bytes()
    assert fx.store(bundle, repo, out=lambda _: None) == fx.OK
    first = tr.observe(str(remote), repo, now="2000-01-01T00:00:00Z")

    # The ref is mutable even though its name is content-derived: move it to other bytes.
    other = _write_remote_blob(remote, data + b"x")
    _git(remote, "update-ref", ref, other)
    second = tr.observe(str(remote), repo, now="2000-01-01T00:00:01Z")
    snaps = [(x["observed_utc"], tr.snapshot(x)) for x in (first, second)]
    problems, _ = tr.movement(snaps)
    assert any(ref in p and "moved from" in p for p in problems)

    # A row whose ref name does not hash to its blob is red evidence, and stays a row.
    bad_ref = f"{tr.REF_PREFIX}/{json.loads(data)['commit']}/{'0' * 16}"
    blob = _write_remote_blob(remote, data)
    _git(remote, "update-ref", bad_ref, blob)
    third = tr.observe(str(remote), repo, now="2000-01-01T00:00:02Z")
    bad = next(r for r in third["refs"] if r["ref"] == bad_ref)
    assert any("not the bytes the ref name hashes" in p for p in bad["problems"])
    # the moved ref now points at bytes that are not a bundle, so it is a second red row
    assert third["summary"]["red_rows_kept"] == 2 and len(third["refs"]) == 2
    assert tr.validate_observation(tr.dump(third), repo)[1] == []

    # Deletion is distinguishable from a clean snapshot only because the pin exists.
    _git(remote, "update-ref", "-d", ref)
    fourth = tr.observe(str(remote), repo, now="2000-01-01T00:00:03Z")
    snaps = [(x["observed_utc"], tr.snapshot(x)) for x in (first, second, third, fourth)]
    problems, _ = tr.movement(snaps)
    assert any(ref in p and "not advertised" in p for p in problems)


def test_pinning_is_content_addressed_and_a_red_observation_is_not_dropped(tmp_path):
    repo, bundle = _made(tmp_path)
    remote, _ref = _remote_with_ref(tmp_path, repo, bundle)
    assert fx.store(bundle, repo, out=lambda _: None) == fx.OK
    obs = tr.observe(str(remote), repo, now="2000-01-01T00:00:00Z")
    data = tr.dump(obs)
    f = tmp_path / "observation.json"
    f.write_bytes(data)
    lines: list[str] = []
    assert tr.pin(f, repo, out=lines.append) == tr.OK
    dest = repo / tr.STORE_REL / tr.pinned_name(data)
    assert dest.read_bytes() == data
    assert tr.pin(f, repo, out=lines.append) == tr.OK
    assert "already holds these bytes" in lines[-1]
    edited = tmp_path / "edited.json"
    x = json.loads(data)
    x["refs"][0]["problems"] = []                     # hide a red row by hand, if there is one
    x["refs"][0]["object"] = "0" * 40
    edited.write_bytes(tr.dump(x))
    assert tr.pin(edited, repo, out=lines.append) == tr.OK   # red evidence may be pinned
    pinned = repo / tr.STORE_REL / tr.pinned_name(edited.read_bytes())
    assert pinned.read_bytes() == edited.read_bytes() and pinned != dest


def test_pinning_cascades_scope_and_check_refuses_a_stale_rendering(tmp_path):
    repo, bundle = _made(tmp_path)
    remote, _ref = _remote_with_ref(tmp_path, repo, bundle)
    assert fx.store(bundle, repo, out=lambda _: None) == fx.OK
    obs = tr.observe(str(remote), repo, now="2000-01-01T00:00:00Z")
    data = tr.dump(obs)
    f = tmp_path / "observation.json"
    f.write_bytes(data)

    lines: list[str] = []
    assert tr.pin(f, repo, out=lines.append) == tr.OK
    scope = repo / tr.SCOPE_REL
    assert scope.is_file(), "pinning did not regenerate the owned closure-scope cascade"
    observations = []
    for path in tr.pinned_files(repo):
        pinned = json.loads(path.read_text())
        observations.append((path, pinned))
    assert scope.read_text() == tr.scope_text(sorted(observations, key=tr.observation_key))
    assert tr.pinned_name(data) in scope.read_text()
    current = scope.read_text()

    lines = []
    assert tr.check(repo=repo, out=lines.append) == tr.OK, lines
    scope.write_text("# a stale hand-written rendering\n")
    lines = []
    assert tr.check(repo=repo, out=lines.append) == tr.RED
    assert any("CLOSURE_SCOPE.md" in line and "render" in line for line in lines)

    lines = []
    assert tr.pin(f, repo, out=lines.append) == tr.OK
    assert scope.read_text() == current, "re-pinning the same bytes did not repair the cascade"


def test_the_committed_pin_scope_and_red_final_head_rows_hold():
    files = tr.pinned_files()
    assert files, "no pinned transport observation is committed"
    lines: list[str] = []
    assert tr.check(out=lines.append) == tr.OK, lines
    observations = []
    for path in files:
        obs, bad = tr.validate_observation(path.read_bytes())
        assert bad == [], (path, bad)
        observations.append((path, obs))
        for row in obs["refs"]:
            if row["verification_state"] == "consistent":
                assert row["archived_in_tree"] is True
                assert (ROOT / row["stored_path"]).is_file()
    assert sum((obs.get("summary") or {}).get("red_verdict_rows", 0) for _, obs in observations) >= 1
    assert tr.SCOPE.read_text() == tr.scope_text(sorted(observations, key=tr.observation_key))
    scope_lines: list[str] = []
    assert tr.scope_cmd("--check", out=scope_lines.append) == tr.OK, scope_lines
    text = tr.SCOPE.read_text()
    assert "mutable transport refs" in text and "cannot prove" in text
    assert "not read by `closure-fixedpoint-check`" in text
    # The fixed-point program itself still does not read this transport namespace.
    closure = (CI / "closure_fixedpoint.py").read_text()
    assert "final-head-local" not in closure and "final_head_transport" not in closure
    # A consistent red final-head bundle is evidence too: it remains archived, not hidden.
    verdicts = []
    for p in fx.stored_files():
        if not fx.BUNDLE_PATH.match(p):
            continue
        b = json.loads((ROOT / p).read_text())
        verdicts += [r.get("verdict") for r in fx.parse_rows(b["rows_file"]["text"])]
    assert "red" in verdicts


def test_this_layer_writes_no_final_head_row_and_is_not_part_of_the_fixed_point():
    mine = (CI / "final_head_transport.py").read_text()
    assert "append_row" not in mine and "update-ref" not in mine
    for name in ("final_head_tests.py", "closure_fixedpoint.py", "closure_runbook.py"):
        assert "final_head_transport" not in (CI / name).read_text()
    make = (ROOT / "Makefile").read_text()
    for target in ("final-head-transport-observe", "final-head-transport-pin",
                   "final-head-transport-check", "final-head-transport-scope-check"):
        assert f"{target}:" in make
