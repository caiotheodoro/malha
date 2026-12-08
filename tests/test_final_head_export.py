"""Local final-head rows as a file a third party can read (results/ci/final_head_export.py).

Rows are made in scratch repositories by final_head_tests.run with a runner that writes
a JUnit report, exported, and read in a second clone that never ran anything. Every rule
of `verify` and of the tracked store gets a case that breaks it. The committed store and
its rehearsal record are read as they are. No network, no token, and no test is run.
"""
from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CI = ROOT / "results/ci"


def _load(name: str):
    key = f"_malha_test_final_head_export_{name}"
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, CI / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        spec.loader.exec_module(mod)
    return sys.modules[key]


fx = _load("final_head_export")
ft = fx.ft
ID = ["-c", "user.name=t", "-c", "user.email=t" + "@" + "example.invalid"]
JUNIT = '<testsuites><testsuite{}>{}</testsuite></testsuites>'
CASE = '<testcase classname="tests.t" name="{}">{}</testcase>'
SECRET = "at /somewhere/private"                # stands for a parameter a gate would refuse


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *ID, *args], cwd=repo, check=True, capture_output=True,
                          text=True).stdout.strip()


def _repo(tmp: Path) -> Path:
    repo = tmp / "repo"
    (repo / "results/ci").mkdir(parents=True)
    (repo / "a.txt").write_text("a\n")
    _git(repo, "init", "-q")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "one")
    return repo


def _runner(failed: int = 0, n: int = 3, stamp: str = ""):
    def runner(cmd, repo):
        junit = Path(next(a for a in cmd if a.startswith("--junitxml=")).split("=", 1)[1])
        cases = [CASE.format(f"t{i}[{SECRET}-{i}]", '<failure message="no"/>' if i < failed else "")
                 for i in range(n)]
        junit.write_text(JUNIT.format(f' timestamp="{stamp}"' if stamp else "", "".join(cases)))
        return 1 if failed else 0
    return runner


def _export(repo: Path, tmp: Path, **kw) -> tuple[int, Path, list[str]]:
    lines: list[str] = []
    dest = tmp / "bundle.json"
    return fx.export(repo=repo, dest=dest, out=lines.append, **kw), dest, lines


def _made(tmp: Path, **kw) -> tuple[Path, Path]:
    """(a repository with one run at HEAD, the exported bundle)."""
    repo = _repo(tmp)
    ft.run(repo, runner=_runner(**kw), out=lambda _: None)
    rc, dest, lines = _export(repo, tmp)
    assert rc == fx.OK, lines
    return repo, dest


def _third_party(repo: Path, tmp: Path) -> Path:
    other = tmp / "third-party"
    subprocess.run(["git", "clone", "-q", str(repo), str(other)], check=True, capture_output=True)
    return other


def _files(d: Path) -> list[str]:
    return sorted(p.relative_to(d).as_posix() for p in d.rglob("*")
                  if p.is_file() and ".git/" not in p.as_posix())


def test_a_bundle_is_read_in_a_clone_that_ran_nothing_and_opens_no_gate_there(tmp_path):
    repo, dest = _made(tmp_path)
    assert _files(repo) == ["a.txt"]                      # the export is outside the tree
    again = fx.build((ft.local_dir(repo) / f"{ft.head_of(repo)[0]}.jsonl").read_text(),
                     (ft.local_dir(repo) / f"{ft.head_of(repo)[0]}.junit.xml").read_bytes(),
                     ft.head_of(repo)[0], repo)
    assert again == dest.read_bytes()                     # same files, same bytes
    other = _third_party(repo, tmp_path)
    before = _files(other), sorted(p.name for p in (other / ".git").iterdir())
    lines: list[str] = []
    assert fx.verify_cmd(dest, other, out=lines.append) == fx.OK
    assert any("does not show that the run took place" in x for x in lines)
    assert (_files(other), sorted(p.name for p in (other / ".git").iterdir())) == before
    # the gate of that clone reads its own git directory, which holds no row
    assert ft.gate(other, out=lambda _: None) == ft.REFUSED
    assert ft.gate(repo, out=lambda _: None) == ft.OK


def test_a_red_run_is_exported_as_red_and_its_failing_names_are_masked(tmp_path):
    repo, dest = _made(tmp_path, failed=1)
    text = dest.read_text()
    b = json.loads(text)
    assert SECRET in b["rows_file"]["text"]               # the rows are the bytes that were written
    assert all(SECRET not in c for c in b["junit"]["cases"])
    assert all(re.fullmatch(r"(passed|failed)\ttests\.t::t\d\[#[0-9a-f]{12}\]", c)
               for c in b["junit"]["cases"])
    res = fx.verify(dest.read_bytes(), _third_party(repo, tmp_path))
    assert (res["state"], res["verdict"], fx.exit_of(res)) == ("consistent", "red", fx.RED)


def test_every_changed_copy_of_a_bundle_is_refused(tmp_path):
    repo, dest = _made(tmp_path)
    (repo / "a.txt").write_text("b\n")
    _git(repo, "commit", "-qam", "two")
    other = _third_party(repo, tmp_path)
    b = json.loads(dest.read_bytes())
    assert fx.exit_of(fx.verify(dest.read_bytes(), other)) == fx.OK
    controls = fx._mutations(b, ft.head_of(repo)[0])
    assert len(controls) == 10
    for name, x in controls:
        res = fx.verify(fx._dump(x), other)
        want = fx.BLOCKED if x["commit"] == "0" * 40 else fx.REFUSED
        assert fx.exit_of(res) == want and res["problems"], name
    assert fx.exit_of(fx.verify(b"{}", other)) == fx.REFUSED


def test_the_exit_code_control_still_changes_a_row_that_is_already_red(tmp_path):
    repo, dest = _made(tmp_path, failed=1)
    other = _third_party(repo, tmp_path)
    b = json.loads(dest.read_bytes())
    controls = dict(fx._mutations(b, ft.head_of(repo)[0]))
    changed = controls["a local row exited 1 and still says green, rows re-hashed"]
    res = fx.verify(fx._dump(changed), other)
    assert fx.exit_of(res) == fx.REFUSED
    assert any("says green and its fields give red" in p for p in res["problems"])


def test_the_case_ids_are_held_to_the_ids_collected(tmp_path):
    repo, dest = _made(tmp_path)
    ids = "".join(f"tests/t.py::t{i}[{SECRET}-{i}]\n" for i in range(3)) + "\n3 tests collected\n"
    res = fx.verify(dest.read_bytes(), repo, collected=ids)
    assert res["state"] == "consistent" and any("ids collected" in n for n in res["notes"])
    res = fx.verify(dest.read_bytes(), repo, collected=ids + "tests/t.py::Cls::extra\n")
    assert res["state"] == "inconsistent" and "tests.t.Cls::extra" in res["problems"][0]


@pytest.mark.parametrize("damage, said", [
    (lambda f: f.write_text(f.read_text()[:40]), "did not end"),
    (lambda f: f.write_text(f.read_text().replace('"tree": "', '"tree": "0')), "names commit"),
    (lambda f: f.unlink(), "no rows"),
])
def test_rows_that_are_not_whole_rows_of_the_commit_are_not_exported(tmp_path, damage, said):
    repo = _repo(tmp_path)
    ft.run(repo, runner=_runner(), out=lambda _: None)
    damage(ft.local_dir(repo) / f"{ft.head_of(repo)[0]}.jsonl")
    rc, dest, lines = _export(repo, tmp_path)
    assert rc == fx.REFUSED and not dest.exists() and said in " ".join(lines)


def test_a_report_of_a_run_that_recorded_no_row_is_left_out_and_the_tree_is_not_a_place(tmp_path):
    repo = _repo(tmp_path)
    ft.run(repo, runner=_runner(stamp="2000-01-01T00:00:00+00:00"), out=lambda _: None)
    rc, dest, lines = _export(repo, tmp_path)
    assert rc == fx.OK and "left_out" in json.loads(dest.read_bytes())["junit"]
    res = fx.verify(dest.read_bytes(), repo)
    assert res["state"] == "consistent" and any("left out" in n for n in res["notes"])
    lines = []
    assert fx.export(repo=repo, dest=repo / "bundle.json", out=lines.append) == fx.REFUSED
    assert not (repo / "bundle.json").exists()


def _check(repo: Path) -> tuple[int, str]:
    lines: list[str] = []
    return fx.check(repo, out=lines.append), "\n".join(lines)


def _store(dest: Path, repo: Path) -> tuple[int, str]:
    lines: list[str] = []
    return fx.store(dest, repo, out=lines.append), "\n".join(lines)


def test_the_store_takes_a_bundle_once_under_the_name_of_its_bytes(tmp_path):
    repo, dest = _made(tmp_path)
    commit = ft.head_of(repo)[0]
    rel = fx.stored_path(dest.read_bytes(), commit)
    assert fx.BUNDLE_PATH.match(rel)
    assert _store(dest, repo)[0] == fx.OK and (repo / rel).read_bytes() == dest.read_bytes()
    rc, said = _store(dest, repo)
    assert rc == fx.OK and "already holds these bytes" in said
    rc, said = _check(repo)
    assert rc == fx.OK and "not in a commit yet" in said
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "the rows of the parent")
    rc, said = _check(repo)
    assert rc == fx.OK and f"consistent, green at {commit[:12]}" in said
    # the child that carries the file is another head: no row speaks for it
    assert ft.gate(repo, out=lambda _: None) == ft.REFUSED
    assert ft.rows_of(ft.head_of(repo)[0], repo) == []


def test_rows_of_a_commit_head_does_not_descend_from_are_not_stored(tmp_path):
    repo, dest = _made(tmp_path)
    first = ft.head_of(repo)[0]
    _git(repo, "checkout", "-q", "--orphan", "side")
    _git(repo, "commit", "-qm", "unrelated")
    rc, said = _store(dest, repo)
    assert rc == fx.REFUSED and "neither HEAD nor an ancestor" in said
    assert _files(repo) == ["a.txt"]
    placed = repo / fx.stored_path(dest.read_bytes(), first)
    placed.parent.mkdir(parents=True)
    placed.write_bytes(dest.read_bytes())
    rc, said = _check(repo)
    assert rc == fx.RED and "neither HEAD nor an ancestor" in said
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "placed by hand")
    rc, said = _check(repo)
    assert rc == fx.RED and "not a descendant of the commit the rows are about" in said


def test_a_stored_file_is_not_edited_replaced_or_removed(tmp_path):
    repo, dest = _made(tmp_path)
    data = dest.read_bytes()
    stored = repo / fx.stored_path(data, ft.head_of(repo)[0])
    _store(dest, repo)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "stored")
    kept = ft.head_of(repo)[0]
    stored.write_bytes(data.replace(b"green", b"red", 1))
    rc, said = _check(repo)
    assert rc == fx.RED and "not the bytes its name is the hash of" in said
    _git(repo, "commit", "-qam", "edited")
    stored.write_bytes(data)
    _git(repo, "commit", "-qam", "put back")
    rc, said = _check(repo)                               # the bytes are back; the history is not
    assert rc == fx.RED and "not one addition" in said
    _git(repo, "reset", "-q", "--hard", kept)
    assert _check(repo)[0] == fx.OK
    _git(repo, "rm", "-q", "-r", "results/ci/final_head_local")
    _git(repo, "commit", "-qm", "removed")
    rc, said = _check(repo)
    assert rc == fx.RED and "is not removed" in said


def test_the_gate_reads_no_store_and_this_script_writes_no_row():
    gate = (CI / "final_head_tests.py").read_text()
    assert fx.STORE not in gate and fx.EXPORT_DIR not in gate and "final_head_export" not in gate
    mine = (CI / "final_head_export.py").read_text()
    assert "append_row" not in mine and "LOCAL_DIR" not in mine
    make = (ROOT / "Makefile").read_text()
    for target in ("final-head-export", "final-head-export-verify", "final-head-export-store",
                   "final-head-local-check", "final-head-export-rehearsal",
                   "final-head-export-rehearsal-check"):
        assert re.search(rf"^{target}:", make, re.MULTILINE), target


def test_the_committed_store_holds_and_its_rehearsal_is_about_it():
    lines: list[str] = []
    assert fx.check(out=lines.append) == fx.OK, lines
    files = [p for p in fx.stored_files() if fx.BUNDLE_PATH.match(p)]
    assert files and fx.stored_files() == files
    rec = json.loads((CI / fx.STORE / fx.REHEARSAL).read_text())
    assert rec["schema"] == fx.REHEARSAL_SCHEMA and rec["all_as_expected"] is True
    assert [r["bundle"] for r in rec["bundles"]] == files
    for r in rec["bundles"]:
        data = (ROOT / r["bundle"]).read_bytes()
        b = json.loads(data)
        assert r["sha256"] == fx.sha256(data) and r["commit"] == b["commit"]
        assert r["import"]["as_expected"] and r["gate_after_import"]["refuses"]
        assert r["gate_after_import"]["rows_in_the_git_directory"] == 0
        # one control per rule that can be asked of the bundle: four of any bundle, three
        # of a local row, three of a hosted row (D203), three of a case list
        sources = {x["source"] for x in fx.parse_rows(b["rows_file"]["text"])}
        listed = isinstance(b["junit"], dict) and "cases" in b["junit"]
        want = 4 + 3 * ("local" in sources) + 3 * ("hosted" in sources) + 3 * listed
        assert len(r["import_controls"]) == want and len(r["tracked_path"]) == 9
        for s in r["import_controls"] + r["tracked_path"]:
            assert s["as_expected"] and (s["exit"] == 0) == (s["first_refusal"] is None), s
        if not listed:                       # hosted rows only: no case list, and it says so
            assert r["case_ids_sha256"] is None and r["cases_are_the_ids_collected"] is None
            continue
        ids = [c.partition("\t")[2] for c in b["junit"]["cases"]]
        assert r["case_ids_sha256"] == fx.ids_sha256(ids)
        assert all("[" not in i or re.search(r"\[#[0-9a-f]{12}\]$", i) for i in ids)
    block = rec["collected_ids"]
    compared = [f for f in files if f not in block["not_compared"]]
    assert compared and block["equal_to_the_case_ids_of"] == compared
    assert {r["case_ids_sha256"] for r in rec["bundles"]
            if r["bundle"] in compared} == {block["ids_sha256"]}
    # D203: a bundle is left out of the comparison only for a reason that can be read
    # from it: no case list, or rows of another commit than the ids were collected at
    for r in rec["bundles"]:
        if r["bundle"] in block["not_compared"]:
            assert r["case_ids_sha256"] is None or r["commit"] not in block["commit"]


def test_the_hosted_tests_green_control_is_real_when_the_original_row_is_red(tmp_path):
    """A red hosted bundle must not make the `tests_green = False` mutation a no-op."""
    repo = _repo(tmp_path)
    commit, tree = ft.head_of(repo)
    tier = {"tier": "extended", "commit": commit, "green": False, "tests_green": False,
            "receipt_stored": True, "sha256": "0" * 64,
            "tests": {"collected": 3, "passed": 2, "failed": ["tests/t.py::t0"],
                      "errors": [], "skipped": 0}}
    ft.append_row({"schema": ft.RUN_SCHEMA, "source": "hosted", "commit": commit, "tree": tree,
                   "full": True, "run_id": 1, "verdict": "red", "finished_utc": "2000-01-01T00:00:00Z",
                   "hosted": {"verdict": "red", "run_conclusion": "failure", "tiers": [tier],
                              "jobs_not_succeeded": ["job"], "failing_tests": ["tests/t.py::t0"],
                              "other_runs_of_the_commit_not_green": []}}, repo)
    rc, dest, lines = _export(repo, tmp_path)
    assert rc == fx.OK, lines
    assert fx.verify(dest.read_bytes(), repo)["verdict"] == "red"
    other = _git(repo, "commit-tree", f"{commit}^{{tree}}", "-m", "another")
    controls = dict(fx._mutations(json.loads(dest.read_bytes()), other))
    name = next(n for n in controls if n.startswith("a hosted row is green in every verdict input"))
    changed = controls[name]
    row = next(r for r in fx.parse_rows(changed["rows_file"]["text"]) if r["source"] == "hosted")
    h = row["hosted"]
    assert row["verdict"] == h["verdict"] == "green"
    assert h["run_conclusion"] == "success" and not h["jobs_not_succeeded"]
    assert not h["failing_tests"] and not h["other_runs_of_the_commit_not_green"]
    assert h["tiers"][0]["green"] is True and h["tiers"][0]["tests_green"] is False
    res = fx.verify(fx._dump(changed), repo)
    assert fx.exit_of(res) == fx.REFUSED
    assert any("hosted block says green" in p and "give red" in p for p in res["problems"])


def test_a_bundle_of_hosted_rows_only_has_controls_of_its_own_and_is_rehearsed(tmp_path):
    """D203: the rehearsal raised on a bundle with no local row, which is what is left of
    a head whose local rows went with their clones."""
    repo = _repo(tmp_path)
    commit, tree = ft.head_of(repo)
    tier = {"tier": "extended", "commit": commit, "green": True, "tests_green": True,
            "receipt_stored": True, "sha256": "0" * 64,
            "tests": {"collected": 3, "passed": 3, "failed": [], "errors": [], "skipped": 0}}
    ft.append_row({"schema": ft.RUN_SCHEMA, "source": "hosted", "commit": commit, "tree": tree,
                   "full": True, "run_id": 1, "verdict": "green", "finished_utc": "2000-01-01T00:00:00Z",
                   "hosted": {"verdict": "green", "run_conclusion": "success", "tiers": [tier],
                              "jobs_not_succeeded": [], "failing_tests": [],
                              "other_runs_of_the_commit_not_green": []}}, repo)
    rc, dest, lines = _export(repo, tmp_path)
    assert rc == fx.OK, lines
    b = json.loads(dest.read_bytes())
    assert b["junit"] is None and fx.verify(dest.read_bytes(), repo)["state"] == "consistent"
    other = _git(repo, "commit-tree", f"{commit}^{{tree}}", "-m", "another")
    muts = fx._mutations(b, other)
    names = [n for n, _ in muts]
    assert len(muts) == 7 and sum("hosted row" in n for n in names) == 3
    assert not any("local row" in n or "case" in n for n in names)
    for name, x in muts:
        res = fx.verify(fx._dump(x), repo)
        assert res["state"] != "consistent", name
