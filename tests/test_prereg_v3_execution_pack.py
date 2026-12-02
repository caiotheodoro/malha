"""The execution pack for the unpushed prereg-v3 tag: the recorded object verified by hand,
the owner's command and its shape, the guard that refuses anything else, where the records
stand, and the way back. Every push here goes to a scratch repository on disk, made by the
test; no test reads or writes a real remote, and no decision file is written into the tree."""
from __future__ import annotations

import base64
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

REPO = Path(__file__).resolve().parent.parent


def _load(key: str):
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{key}.py")
    m = importlib.util.module_from_spec(s)
    sys.modules[key] = m
    s.loader.exec_module(m)
    return m


E = _load("prereg_v3_execution_pack")
O, K, P = E.O, E.K, E.P
CLOSURE = json.loads((REPO / K.CLOSURE).read_text())
RECORD = json.loads((REPO / P.RECORD).read_text())
PACK = json.loads((REPO / E.PACK).read_text())
WANT = RECORD["tag_object_sha"]
URL = PACK["push"]["public_remote"]
HAVE_GIT = shutil.which("git") is not None and (REPO / ".git").exists()
needs_git = pytest.mark.skipif(not HAVE_GIT, reason="needs git and a clone")


def _git(cwd: Path, *args: str, env: dict | None = None, check: bool = True):
    e = {k: v for k, v in os.environ.items() if k not in O.DATE_ENV and k != E.ROLLBACK_ENV}
    e.update(env or {})
    return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, check=check, env=e)


def _root(tmp: Path) -> Path:
    """What the pack and the guard read, in a directory with no git and no decision."""
    rels = [*O.evidence_files(CLOSURE), O.PACKAGE, O.DOC, O.PREFLIGHT, O.POSTFLIGHT, E.STATEMENT,
            E.DECISIONS_LOG]
    for rel in rels:
        if (REPO / rel).is_file():
            (tmp / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(REPO / rel, tmp / rel)
    for f in (REPO / "scripts").glob("*.py"):
        shutil.copy(f, tmp / "scripts" / f.name)
    return tmp


def _decide(root: Path, kind: str) -> None:
    d = O.decision_template(CLOSURE, kind)
    d.update({"decided_by": "A. Owner (test fixture, not a real decision)", "decided_on": "2026-12-02"})
    (root / O.DECISION).write_text(json.dumps(d, indent=1) + "\n")


# ------------------------------------------------------------------ the committed state
def test_committed_pack_and_document_are_what_the_tree_gives():
    assert E.problems(REPO) == []
    assert (REPO / E.DOC).read_text() == E.render(PACK)


def test_nothing_is_pushed_decided_or_ready():
    assert not (REPO / O.DECISION).exists()
    m = PACK["migration"]
    assert m["state"] == "not_started" and m["next"] == "owner_decision_on_file"
    assert [s["id"] for s in m["steps"] if s["writes_to_remote"]] == ["tag_on_remote"]
    assert not any(s["done"] for s in m["steps"])
    assert PACK["inputs"][O.DECISION] is None


def test_the_script_runs_no_push_and_writes_no_ref():
    src = (REPO / "scripts" / "prereg_v3_execution_pack.py").read_text()
    assert "subprocess" not in src
    own = [h for h in E.scan_tree(REPO)["hits"] if h["file"].endswith("prereg_v3_execution_pack.py")]
    assert own == []
    calls = re.findall(r"O\._git\(\w+, ([^)]*)\)", src)
    assert calls and {c.split(",")[0] for c in calls} <= {'"rev-parse"', '"cat-file"'}, calls


# ------------------------------------------------------------------------ the object
def test_recorded_object_is_recomputed_from_bytes():
    f = E.object_facts(CLOSURE, RECORD)
    assert f["ok"] and f["tag_object"] == WANT and f["commit"] == RECORD["commit_sha"]
    assert f["tree"] == RECORD["tree_sha"] and f["parents"] == [RECORD["parent_sha"]]
    assert f["objects_reachable"] == len(CLOSURE["objects"]) + len(CLOSURE["blobs"])
    assert PACK["object_verification"]["tag_object_sha256"] == f["tag_object_sha256"]


def test_one_changed_byte_is_another_object():
    c = copy.deepcopy(CLOSURE)
    body = bytearray(base64.b64decode(c["objects"][WANT]["b64"]))
    body[-2] ^= 1
    c["objects"][WANT]["b64"] = base64.b64encode(bytes(body)).decode()
    f = E.object_facts(c, RECORD)
    bad = {r["id"] for r in f["checks"] if not r["ok"]}
    assert not f["ok"] and "tag_bytes_hash_to_recorded_identifier" in bad
    assert f["tag_object_sha256"] != PACK["object_verification"]["tag_object_sha256"]


# ------------------------------------------------------------------- the command
def test_the_owners_command_has_one_remote_one_refspec_and_no_force():
    cmd = PACK["push"]["command"]
    assert URL == "https://" + json.loads((REPO / O.AUDIT).read_text())["remote"] + ".git"
    assert E.command_problems(cmd, URL) == [] and E.command_problems(PACK["push"]["dry_run"], URL) == []
    assert cmd.split()[-1] == f"{O.REF}:{O.REF}" and "--no-follow-tags" in cmd
    for alt in (cmd + " --force", cmd.replace("--porcelain", "--tags"), cmd + " --no-verify",
                cmd.replace(f" {O.REF}:", f" +{O.REF}:"), cmd + " refs/heads/main",
                cmd.replace(URL, "origin"), cmd.replace("push", "push --mirror"),
                cmd.replace(f"{O.REF}:{O.REF}", "prereg-v3"), "GIT_COMMITTER_DATE=x " + cmd,
                cmd.replace("git -C", "git -c push.followTags=true -C"), f"git push --tags {URL}"):
        assert E.command_problems(alt, URL), alt
    back = next(r for r in PACK["rollback"] if r["from"] == "pushed_records_pending")["undo"][0].split("   #")[0]
    assert E.command_problems(back, URL, delete=True) == [] and E.command_problems(back, URL)


# ------------------------------------------------------------------- the tree scan
def test_no_program_of_the_tree_sends_a_ref_or_makes_a_tag():
    s = E.scan_tree(REPO)
    assert s["undeclared"] == [] and s["files_read"] > 50
    assert [(h["file"], h["where"], h["kind"]) for h in s["hits"]] == list(E.DECLARED_SITES)


def test_the_scan_sees_a_push_a_tag_and_a_ref_write(tmp_path):
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "a.py").write_text(
        "import subprocess, os\n"
        "def f():\n    subprocess.run(['git', 'push', '--tags', 'origin'])\n"
        "def g():\n    subprocess.run(['git', 'tag', '-a', 'prereg-v3', '-m', 'x'])\n"
        "def h():\n    os.system('git push origin refs/tags/prereg-v3')\n"
        "def i():\n    _git(root, 'update-ref', 'refs/tags/prereg-v3', sha)\n"
        "def ok():\n    subprocess.run(['git', 'tag', '-l', 'prereg-v3'])\n    print('git push origin x')\n")
    (tmp_path / "scripts" / "b.sh").write_text("# git push --tags\ngit push --follow-tags origin main\n")
    (tmp_path / "Makefile").write_text("x:  ## git push in a help text\n\tgit tag -f prereg-v3\n")
    got = sorted((h["file"], h["where"], h["kind"]) for h in E.scan_tree(tmp_path)["undeclared"])
    assert got == [("Makefile", "<line>", "tag_write"), ("scripts/a.py", "f", "push"),
                   ("scripts/a.py", "g", "tag_write"), ("scripts/a.py", "h", "push"),
                   ("scripts/a.py", "i", "ref_write"), ("scripts/b.sh", "<line>", "push")]


# ------------------------------------------------------------------------ the guard
def test_guard_rules(tmp_path):
    root = _root(tmp_path)
    line = f"{O.REF} {WANT} {O.REF} {E.ZERO}"
    assert E.guard_problems([f"refs/heads/x {'1' * 40} refs/heads/x {'2' * 40}"], root, {}) == []
    assert E.guard_problems([(f"refs/tags/prereg-v3-attest-20261202 {'1' * 40} "
                             f"refs/tags/prereg-v3-attest-20261202 {E.ZERO}")], root, {}) == []
    assert any("no owner decision" in x for x in E.guard_problems([line], root, {}))
    _decide(root, "decline_push")
    assert any("decline_push" in x for x in E.guard_problems([line], root, {}))
    _decide(root, "push_with_waiver")
    assert E.guard_problems([line], root, {}) == []
    assert any("another object" in x for x in
               E.guard_problems([f"{O.REF} {'5' * 40} {O.REF} {E.ZERO}"], root, {}))
    assert any("not moved" in x for x in E.guard_problems([f"{O.REF} {WANT} {O.REF} {'6' * 40}"], root, {}))
    assert any("must go alone" in x for x in
               E.guard_problems([line, f"refs/heads/x {'1' * 40} refs/heads/x {E.ZERO}"], root, {}))
    assert any("date" in x for x in E.guard_problems([line], root, {"GIT_COMMITTER_DATE": "x"}))
    gone = f"(delete) {E.ZERO} {O.REF} {WANT}"
    assert any("rollback" in x for x in E.guard_problems([gone], root, {}))
    assert E.guard_problems([gone], root, {E.ROLLBACK_ENV: WANT}) == []
    assert E.guard_problems([f"(delete) {E.ZERO} {O.REF} {'7' * 40}"], root, {E.ROLLBACK_ENV: WANT})


# ---------------------------------------------------------------------- migration
def test_migration_states(tmp_path):
    root = _root(tmp_path)
    assert E.migration(root)["state"] == "not_started"
    _decide(root, "decline_push")
    m = E.migration(root)
    assert m["state"] == "declined" and m["pending"] == ["decision_entry_written", "owner_package_rebuilt"]
    _decide(root, "push_with_waiver")
    m = E.migration(root)
    assert m["state"] == "decided_preflight_pending" and m["next"] == "preflight_go"
    d = json.loads((root / O.DECISION).read_text())
    (root / O.DECISION).write_text(json.dumps(dict(d, decided_by=None)))
    assert E.migration(root)["state"] == "decision_invalid"
    (root / O.DECISION).unlink()
    post = json.loads((root / O.POSTFLIGHT).read_text())
    post["remote_tag_state"] = "pushed_recorded_object"
    (root / O.POSTFLIGHT).write_text(json.dumps(post))
    m = E.migration(root)
    assert m["state"] == "inconsistent" and m["next"] is None
    _decide(root, "push_with_waiver")
    m = E.migration(root)
    assert m["state"] == "pushed_records_pending"
    assert {"tag_audit_rewritten", "tag_statement_rebuilt", "decision_entry_written"} <= set(m["pending"])
    with (root / E.DECISIONS_LOG).open("a") as f:
        f.write(f"\ndecision file {m['decision_file_sha256']}\n")
    assert "decision_entry_written" not in E.migration(root)["pending"]
    post["remote_tag_state"] = "another_object_under_the_name"
    (root / O.POSTFLIGHT).write_text(json.dumps(post))
    assert E.migration(root)["state"] == "inconsistent"


# -------------------------------------------- push and rollback, on disk, by the test
@needs_git
def test_guarded_push_and_rollback_against_a_scratch_remote(tmp_path):
    root = _root(tmp_path / "root")
    staged, remote = tmp_path / "staged", tmp_path / "remote.git"
    rc, log = K.reconstruct(REPO, staged)
    if rc == 3:
        pytest.skip("the public ref that holds two files of the closure is not fetched here")
    assert rc == 0, log
    assert E.repo_problems(staged, CLOSURE, RECORD) == []
    assert E.install_hook(staged, root)[0] and E.install_hook(staged, root)[0]
    _git(tmp_path, "init", "--bare", "--quiet", str(remote))
    _git(staged, "push", "--quiet", str(remote), f"{RECORD['parent_sha']}:refs/heads/other")
    before = O.ls_remote(REPO, str(remote))
    assert list(before) == ["refs/heads/other"]
    push = [a if a != URL else str(remote) for a in E.push_argv(URL, str(staged))][3:]

    # no decision: the hook refuses the recorded object, and the remote is unchanged
    r = _git(staged, *push, check=False)
    assert r.returncode != 0 and "REFUSED" in r.stderr and "no owner decision" in r.stderr
    assert O.ls_remote(REPO, str(remote)) == before

    # a decision, and a tag made today under the name on the recorded commit: refused
    _decide(root, "push_with_waiver")
    fake = tmp_path / "fake"
    shutil.copytree(staged, fake)
    _git(fake, "update-ref", "-d", O.REF)
    _git(fake, "tag", "-a", O.TAG, "-m", "prereg-v3", RECORD["commit_sha"],
         env={"GIT_COMMITTER_NAME": "x", "GIT_COMMITTER_EMAIL": "x" + "@example.invalid"})
    assert E.repo_problems(fake, CLOSURE, RECORD)
    r = _git(fake, *push, check=False)
    assert r.returncode != 0 and "another object" in r.stderr
    # the recorded object together with another ref: refused
    r = _git(staged, *push, f"{RECORD['commit_sha']}:refs/heads/extra", check=False)
    assert r.returncode != 0 and "must go alone" in r.stderr
    assert O.ls_remote(REPO, str(remote)) == before

    # the rehearsal sends nothing; the owner's command, run by the test, sends one ref
    dry = [a if a != URL else str(remote) for a in E.push_argv(URL, str(staged), dry_run=True)][3:]
    assert _git(staged, *dry).returncode == 0 and O.ls_remote(REPO, str(remote)) == before
    r = _git(staged, *push)
    assert PACK["push"]["prints_on_success"] in r.stdout.splitlines()
    listed = O.ls_remote(REPO, str(remote))
    assert [f"{v}\t{k}" for k, v in sorted(listed.items()) if k.startswith(O.REF)] == \
        PACK["push"]["remote_then_lists"]
    # a scratch remote has none of the earlier registration tags; they are added to both readings
    reg = {f"refs/tags/{t['tag']}": t["commit_sha"]
           for t in json.loads((REPO / O.AUDIT).read_text())["tags"] if t.get("present_on_remote")}
    was = {**reg, **before}
    assert E.verify_rollback(REPO, str(remote), was, refs={**reg, **listed})["ok"] is False

    # the way back: refused without the variable, then the name is gone and nothing else moved
    back = [a if a != URL else str(remote) for a in E.push_argv(URL, str(staged), delete=True)][3:]
    r = _git(staged, *back, check=False)
    assert r.returncode != 0 and "rollback" in r.stderr and O.REF in O.ls_remote(REPO, str(remote))
    _git(staged, *back, env={E.ROLLBACK_ENV: WANT})
    assert O.ls_remote(REPO, str(remote)) == before
    now = {**reg, **O.ls_remote(REPO, str(remote))}
    res = E.verify_rollback(REPO, str(remote), was, refs=now)
    assert res["ok"] is True and res["remote_tag_state"] == "not_pushed"
    assert E.verify_rollback(REPO, str(remote), {**was, "refs/heads/gone": "1" * 40}, refs=now)["ok"] is False
    assert E.verify_rollback(REPO, str(remote), None, refs=now)["ok"] is False
    assert not (REPO / O.DECISION).exists()
