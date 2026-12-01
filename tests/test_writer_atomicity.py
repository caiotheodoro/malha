"""results/v22/SUMMARY.md has one writer, and generated files are replaced whole
(docs/DECISIONS.md D110).

D109 declared the summary `STAGED` in `scripts/audit_v22_writers.py`:
`scripts/build_v22_paper.py` wrote it without the post hoc section and
`scripts/build_v22_posthoc_digest.py` appended the section some steps later, so a
rebuild stopped in between left a short summary under the tracked name. These
tests hold what replaced that: the paper builder does not write the file, the
digest builds all of it from the artifacts, both put their text outputs in place
through `scripts/atomic_write.py`, and the declaration list is empty. Each
mutation below restores one piece of the old layout, or stops a write part way,
and must be seen.
"""
from __future__ import annotations

import copy
import importlib.util
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
V22 = REPO / "results" / "v22"
SUMMARY = "results/v22/SUMMARY.md"


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


AW = _load("atomic_write")
W = _load("build_v22_paper")
P = _load("build_v22_posthoc_digest")
A = _load("audit_v22_writers")


def _names(d: Path) -> list[str]:
    return sorted(p.name for p in d.iterdir())


# ------------------------------------------------------------ atomic_write
def test_commit_writes_text_and_bytes_and_keeps_the_mode(tmp_path):
    a, b, new = tmp_path / "a.md", tmp_path / "b.bin", tmp_path / "deep" / "n.txt"
    a.write_text("old\n")
    os.chmod(a, 0o640)
    b.write_bytes(b"\x00old")
    done = AW.commit({b: b"\x00\xffnew", a: "novo: a\u00e7\u00e3o\n", new: "x\n"})
    assert done == sorted([a, b, new], key=str)
    assert a.read_bytes() == "novo: a\u00e7\u00e3o\n".encode("utf-8")
    assert b.read_bytes() == b"\x00\xffnew" and new.read_text() == "x\n"
    assert os.stat(a).st_mode & 0o7777 == 0o640              # the replaced file's mode
    mask = os.umask(0)
    os.umask(mask)
    assert os.stat(new).st_mode & 0o7777 == 0o666 & ~mask    # a new file: what open() gives
    assert _names(tmp_path) == ["a.md", "b.bin", "deep"] and _names(new.parent) == ["n.txt"]


def test_commit_refuses_one_file_named_twice(tmp_path):
    (tmp_path / "a").write_text("old")
    with pytest.raises(ValueError, match="twice"):
        AW.commit({tmp_path / "a": "1", tmp_path / "x" / ".." / "a": "2"})
    assert (tmp_path / "a").read_text() == "old" and _names(tmp_path) == ["a"]


@pytest.mark.parametrize("fail_at", [0, 1, 2])
def test_a_failure_while_preparing_changes_no_file(tmp_path, monkeypatch, fail_at):
    """Mutation: the write of the n-th file fails (a full disk). No target has
    changed, whichever file it was, and no sibling is left."""
    files = {tmp_path / n: f"new {n}\n" for n in ("a", "b", "c")}
    for p in files:
        p.write_text(f"old {p.name}\n")
    real, calls = os.fsync, []

    def fsync(fd):
        calls.append(fd)
        if len(calls) == fail_at + 1:
            raise OSError(28, "No space left on device")
        return real(fd)

    monkeypatch.setattr(AW.os, "fsync", fsync)
    with pytest.raises(OSError):
        AW.commit(files)
    assert {p.name: p.read_text() for p in files} == {n: f"old {n}\n" for n in "abc"}
    assert _names(tmp_path) == ["a", "b", "c"]


def test_a_stop_between_renames_leaves_every_file_whole_and_a_rerun_finishes(tmp_path,
                                                                             monkeypatch):
    """Mutation: the process is interrupted inside phase 2. This is the window the
    module says it does not close: the set is mixed, but no file is short."""
    files = {tmp_path / n: f"new {n}\n" * 1000 for n in ("a", "b", "c")}
    for p in files:
        p.write_text(f"old {p.name}\n")
    real, n = os.replace, []

    def replace(src, dst):
        n.append(dst)
        if len(n) == 2:
            raise KeyboardInterrupt
        return real(src, dst)

    monkeypatch.setattr(AW.os, "replace", replace)
    with pytest.raises(KeyboardInterrupt):
        AW.commit(files)
    got = {p.name: p.read_text() for p in files}
    assert got == {"a": "new a\n" * 1000, "b": "old b\n", "c": "old c\n"}
    assert _names(tmp_path) == ["a", "b", "c"]               # the siblings are removed
    monkeypatch.setattr(AW.os, "replace", real)
    AW.commit(files)
    assert all(p.read_text() == t for p, t in files.items())


def test_a_killed_writer_never_leaves_a_short_file(tmp_path):
    """A writer process is killed with SIGKILL at an arbitrary moment, several
    times. The target is always one of the two complete versions."""
    target = tmp_path / "SUMMARY.md"
    one, two = "A" * 3_000_000 + "\n", "B" * 3_000_000 + "\n"
    target.write_text(one)
    code = (
        "import importlib.util\n"
        f"s = importlib.util.spec_from_file_location('aw', {str(REPO / 'scripts/atomic_write.py')!r})\n"
        "m = importlib.util.module_from_spec(s); s.loader.exec_module(m)\n"
        f"one, two, t = 'A' * 3_000_000 + '\\n', 'B' * 3_000_000 + '\\n', {str(target)!r}\n"
        "print('go', flush=True)\n"
        "while True:\n"
        "    m.write_atomic(t, two); m.write_atomic(t, one)\n")
    for i in range(8):
        proc = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE)
        assert proc.stdout.readline().strip() == b"go"
        time.sleep(0.01 + 0.013 * i)
        proc.send_signal(signal.SIGKILL)
        proc.wait()
        proc.stdout.close()
        assert target.read_text() in (one, two), f"short file after kill {i}"
        for part in tmp_path.glob(".*" + AW.SUFFIX):         # what SIGKILL may leave: a
            assert part.name.startswith(".SUMMARY.md.")      # sibling, never the target
            part.unlink()
    assert _names(tmp_path) == ["SUMMARY.md"]


# ------------------------------------------------- one writer of SUMMARY.md
def test_the_staged_list_is_empty_and_the_committed_report_declares_nothing():
    assert A.STAGED == {}
    rep = json.loads((REPO / A.OUT).read_text())
    assert rep["verdict"] == "ok"
    assert rep["staged_files_declared"] == {} and rep["transient_divergence_not_declared"] == {}
    assert rep["writers"][SUMMARY] == [P.SCRIPT]
    assert SUMMARY not in rep["files_with_more_than_one_writing_script"]
    for rec in rep["steps"]:                    # no step of the rebuild leaves a file different
        assert rec["differs_from_committed_after"] == [], rec["command"]


def test_the_paper_builder_does_not_write_the_summary(monkeypatch):
    """`main` run on the committed artifacts, with the commit and the figures
    captured: what it would put in place is the tables and the cost summary."""
    monkeypatch.chdir(REPO)
    seen: dict[Path, str | bytes] = {}
    monkeypatch.setattr(W, "commit", lambda files: seen.update(files))
    monkeypatch.setattr(W, "figures", lambda an, reg: None)
    assert W.main() == 0
    names = {str(p) for p in seen}
    assert SUMMARY not in names and not any(n.endswith(".md") for n in names)
    want = ({f"results/v22/tables/{n}" for n in W.TABLES}
            | {f"paper/tables/{n}" for n in (*W.TABLES, *W.COPY)}
            | {"results/v22/cost_summary.json"})
    assert names == want
    for p, data in seen.items():                # and it is the committed bytes
        got = data.encode() if isinstance(data, str) else data
        assert (REPO / p).read_bytes() == got, p
    src = (REPO / W.SCRIPT).read_text()
    assert "write_text(" not in src and "copyfile" not in src


def test_the_digest_builds_the_whole_summary_and_the_committed_file_is_it():
    d, files = P.outputs(REPO)
    text = files[V22 / "SUMMARY.md"]
    assert (V22 / "SUMMARY.md").read_text() == text
    registered = W.registered_summary(REPO)
    assert text.startswith(registered) and text.count(P.SUMMARY_HEAD) == 1
    assert text == registered + "\n".join(P.summary_lines(d))
    assert P.SUMMARY_HEAD not in registered
    for p, t in files.items():                  # every output of the step is current
        assert p.read_text() == t, p
    src = (REPO / P.SCRIPT).read_text()
    assert "write_text(" not in src and "SUMMARY.read_text" not in src


def _digest_tree(tmp: Path) -> Path:
    """The files the digest reads, and the targets it replaces, in a scratch root."""
    root = tmp / "root"
    need = [rel for rel, _ in P.SOURCES.values()]
    need += [f"results/v22/{n}" for n in ("analysis.json", "registered_analysis.json",
                                          "analysis_posthoc.json", "h5_decomposition.json")]
    need += [f"results/v22/tables/{n}" for n in P.COPY]
    need += ["README.md", SUMMARY]
    for rel in need:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO / rel, root / rel)
    (root / "paper" / "tables").mkdir(parents=True)
    return root


@pytest.mark.parametrize("state", ["absent", "empty", "registered_only", "edited",
                                   "section_twice"])
def test_whatever_the_summary_on_disk_is_the_digest_writes_the_committed_one(tmp_path, state):
    """Mutation: the states an interrupted or hand-edited tree can be in, among them
    the one D109 declared (the registered part without the section). The old digest
    read the file and kept what it found before its heading."""
    root = _digest_tree(tmp_path)
    target, committed = root / SUMMARY, (REPO / SUMMARY).read_text()
    if state == "absent":
        target.unlink()
    elif state == "empty":
        target.write_text("")
    elif state == "registered_only":
        target.write_text(W.registered_summary(REPO))
    elif state == "edited":
        target.write_text("# not the summary\n" + committed)
    else:
        target.write_text(committed + P.SUMMARY_HEAD + "again\n")
    _, files = P.outputs(root)
    P.commit(files)
    assert target.read_text() == committed
    assert (root / "results/v22/posthoc_digest.json").read_text() == (
        V22 / "posthoc_digest.json").read_text()
    assert (root / "README.md").read_text() == (REPO / "README.md").read_text()
    assert not list(root.rglob(".*" + AW.SUFFIX))


def test_a_digest_that_fails_part_way_changes_nothing(tmp_path, monkeypatch):
    """Mutation: the last output cannot be rendered (the README has lost its
    generated block). Before D110 the digest, the tables and the summary had
    already been written when the build stopped there."""
    root = _digest_tree(tmp_path)
    (root / SUMMARY).write_text("stale summary\n")
    readme = root / "README.md"
    readme.write_text(readme.read_text().replace(P.BEGIN, "<!-- removed -->"))

    def snap():
        return {p.relative_to(root).as_posix(): p.read_bytes()
                for p in sorted(root.rglob("*")) if p.is_file()}

    before = snap()
    monkeypatch.setattr(P, "REPO", root)
    monkeypatch.setattr(P, "OUT", root / "results/v22/posthoc_digest.json")
    with pytest.raises(SystemExit, match="generated block"):
        P.main()
    assert snap() == before


# ------------------------------------------------------------- the audit
def test_audit_fails_if_the_paper_builder_writes_a_short_summary_again():
    """Mutation on the committed observation, no step run: put back what D109
    recorded (the paper step leaves the summary without the section, the digest
    completes it). With the list empty that is an undeclared divergence."""
    rep = json.loads((REPO / A.OUT).read_text())
    assert A.classify(copy.deepcopy(rep), A.STAGED)["verdict"] == "ok"
    obs = copy.deepcopy(rep)
    i = next(k for k, s in enumerate(obs["steps"]) if s["script"] == W.SCRIPT)
    j = next(k for k, s in enumerate(obs["steps"]) if s["script"] == P.SCRIPT)
    assert i < j
    for s in obs["steps"][i:j]:
        s["differs_from_committed_after"] = [SUMMARY]
    obs["steps"][i]["files_changed_by_this_step"].append(SUMMARY)
    obs["writes"][SUMMARY] = [
        {"step": i + 1, "script": W.SCRIPT, "leaves_committed_bytes": False},
        {"step": j + 1, "script": P.SCRIPT, "leaves_committed_bytes": True}]
    bad = A.classify(obs, A.STAGED)
    assert bad["verdict"] == "fail"
    assert bad["transient_divergence_not_declared"] == {
        SUMMARY: {"steps": list(range(i + 1, j + 1)), "scripts": [W.SCRIPT]}}
    # the declaration D109 made is the only thing that would turn that green
    d109 = {SUMMARY: {"writers_before_last": [W.SCRIPT], "reason": "D109"}}
    assert A.classify(obs, d109)["verdict"] == "ok"
    # and the real observation no longer supports it: kept, it would be stale
    stale = A.classify(copy.deepcopy(rep), d109)
    assert stale["verdict"] == "fail" and stale["staged_declarations_not_observed"] == [SUMMARY]


def test_audit_sees_a_two_step_summary_and_passes_the_one_writer_layout(tmp_path):
    """Both layouts as toy rebuilds run by the real audit: the old one (step 1 writes
    the short file, step 3 completes it) fails; the new one (step 1 writes nothing
    to it, step 3 writes all of it, atomically) passes with nothing declared."""
    def toy(name: str, bodies: list[str]) -> Path:
        repo = tmp_path / name
        (repo / "scripts").mkdir(parents=True)
        (repo / "results").mkdir()
        shutil.copyfile(REPO / "scripts/atomic_write.py", repo / "scripts/atomic_write.py")
        lines = ["#!/usr/bin/env bash", "PY=${PY:-python}"]
        for k, body in enumerate(bodies):
            (repo / "scripts" / f"s{k}.py").write_text(
                "import sys\nsys.dont_write_bytecode = True\nsys.path.insert(0, 'scripts')\n"
                "from pathlib import Path\nimport atomic_write\n" + body + "\n")
            lines.append(f"$PY scripts/s{k}.py")
        (repo / "scripts" / "rebuild.sh").write_text("\n".join(lines) + "\n")
        (repo / ".gitignore").write_text("results/generated/\n__pycache__/\n")
        (repo / "results" / "S.md").write_text("registered\nsection\n")
        (repo / "results" / "other.json").write_text("{}\n")
        for cmd in (["init", "-q"], ["add", "-A"],
                    ["-c", "user.name=t", "-c", "user.email=t",
                     "-c", "commit.gpgsign=false", "commit", "-q", "-m", "toy"]):
            subprocess.run(["git", *cmd], cwd=repo, check=True, capture_output=True)
        return repo

    def run(repo: Path) -> dict:
        return A.audit(repo, "scripts/rebuild.sh", ("results",), sys.executable, {})

    mid = "atomic_write.write_atomic('results/other.json', '{}\\n')"
    old = toy("old", ["Path('results/S.md').write_text('registered\\n')", mid,
                      "p = Path('results/S.md'); p.write_text(p.read_text() + 'section\\n')"])
    new = toy("new", ["print('registered part: computed, not written')", mid,
                      "atomic_write.write_atomic('results/S.md', 'registered\\nsection\\n')"])
    bad, good = run(old), run(new)
    assert bad["verdict"] == "fail"
    assert bad["transient_divergence_not_declared"] == {
        "results/S.md": {"steps": [1, 2], "scripts": ["scripts/s0.py"]}}
    assert good["verdict"] == "ok" and good["staged_files_declared"] == {}
    assert good["writers"]["results/S.md"] == ["scripts/s2.py"]
    assert all(s["differs_from_committed_after"] == [] for s in good["steps"])


def test_no_part_file_is_tracked_or_left_in_the_generated_directories():
    r = subprocess.run(["git", "ls-files", "--", "*" + AW.SUFFIX], cwd=REPO, check=True,
                       capture_output=True, text=True)
    assert r.stdout == ""
    for d in (V22, V22 / "tables", REPO / "paper" / "tables"):
        assert not list(d.glob(".*" + AW.SUFFIX)), d
