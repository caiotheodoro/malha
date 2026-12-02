"""D131: `scripts/posthoc_h5_depth.py` (D126) is a governed step of the v2.2 rebuild.

The first tests hold the committed tree to that. The rest copy the handful of files
the chain check reads into a scratch repository, break one link at a time, and require
the check to say so. No rebuild step is run here; the fresh build of the step itself
is `tests/test_posthoc_h5_depth.py`."""
from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


C = _load("check_h5_depth_chain")
A = _load("audit_v22_writers")
P = _load("posthoc_h5_depth")
UPSTREAM = ["scripts/build_v22_registered.py", "scripts/build_v22_h5.py",
            "scripts/posthoc_date_floor.py"]


# ------------------------------------------------------------- the committed tree
def test_the_committed_chain_holds():
    res = C.check()
    assert res["problems"] == [], res["problems"]
    assert res["step"] == "scripts/posthoc_h5_depth.py" and res["step_number"]
    assert len(res["outputs"]) == 5 and len(res["inputs"]) == 5


def test_the_step_runs_after_every_step_whose_output_it_reads():
    steps = A.parse_steps((REPO / A.REBUILD).read_text())
    scripts = [s[0] for s in steps]
    assert scripts.count(C.STEP) == 1
    at = scripts.index(C.STEP)
    assert steps[at] == [C.STEP]                       # it writes: no --check
    for up in UPSTREAM:
        assert scripts.index(up) < at, up
    # the digest and the prose builder close the rebuild; this step is before both
    assert at < scripts.index("scripts/build_v22_posthoc_digest.py")
    assert at < scripts.index("paper/build_v22_prose.py")


def test_the_writers_report_gives_each_output_to_this_step_alone():
    rep = json.loads((REPO / A.OUT).read_text())
    res = C.check()
    for n in res["outputs"]:
        assert rep["writers"][n] == [C.STEP], n
        assert all(w["leaves_committed_bytes"] for w in rep["writes"][n]), n
    step = next(s for s in rep["steps"] if s["script"] == C.STEP)
    assert step["step"] == res["step_number"]
    assert step["n_files_written"] == len(res["outputs"])
    assert step["files_changed_by_this_step"] == [] and step["differs_from_committed_after"] == []
    # nothing else in the rebuild writes an output of this step, and it writes no other file
    assert sorted(n for n, w in rep["writers"].items() if C.STEP in w) == sorted(res["outputs"])


def test_inputs_are_the_declared_ones_and_the_rows_no_step_writes_are_named():
    res = C.check()
    by_path = {e["path"]: e for e in res["inputs"]}
    art = json.loads(P.OUT.read_text())
    assert sorted(by_path) == sorted(e["path"] for e in art["inputs"].values())
    unwritten = sorted(n for n, e in by_path.items() if not e["written_by"])
    assert unwritten == sorted(C.COMMITTED_ROWS)
    for e in by_path.values():
        assert all(w["step"] < res["step_number"] for w in e["written_by"]), e


def test_the_entry_and_the_docs_say_what_the_tree_does():
    dec = (REPO / "docs/DECISIONS.md").read_text()
    entry = dec.split("lane `h5-depth-rebuild-integration`")[1].split("\n## D")[0]
    assert "POST HOC" in entry[:300] and "Reversal clause" in entry
    assert "No frozen file is edited" in entry
    for name in ("scripts/rebuild_v22.sh", "results/v22/WRITERS.json",
                 "scripts/check_h5_depth_chain.py"):
        assert name in entry, name
    handoff = (REPO / "docs/HANDOFF.md").read_text()
    assert "not yet a step" not in handoff
    assert "h5-depth-chain-check" in (REPO / "Makefile").read_text()
    assert "h5-depth-chain-check" in (REPO / "docs/REPRODUCTION.md").read_text()


# ------------------------------------------------------------- one link broken at a time
@pytest.fixture()
def tree(tmp_path) -> Path:
    res = C.check()
    names = [A.REBUILD, A.OUT, "paper/malha.tex", res["outputs"][0],
             *[e["path"] for e in res["inputs"]]]
    for n in names:
        (tmp_path / n).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO / n, tmp_path / n)
    for args in (["init", "-q"], ["add", "-A"]):
        subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)
    assert C.check(tmp_path)["problems"] == []
    return tmp_path


def _one(problems: list[str], needle: str) -> str:
    hit = [p for p in problems if needle in p]
    assert hit, (needle, problems)
    return hit[0]


def test_fails_when_the_step_is_taken_out_of_the_rebuild(tree):
    sh = tree / A.REBUILD
    sh.write_text("".join(ln for ln in sh.read_text().splitlines(keepends=True)
                          if "posthoc_h5_depth.py" not in ln))
    problems = C.check(tree)["problems"]
    _one(problems, "0 times")
    _one(problems, "is about another")


def test_fails_when_the_step_only_checks(tree):
    sh = tree / A.REBUILD
    sh.write_text(sh.read_text().replace("scripts/posthoc_h5_depth.py >",
                                         "scripts/posthoc_h5_depth.py --check >"))
    _one(C.check(tree)["problems"], "it must write")


def test_fails_when_an_input_is_not_the_one_the_artifact_was_built_from(tree):
    f = tree / "results/v22/h5_decomposition.json"
    f.write_text(f.read_text() + "\n")
    _one(C.check(tree)["problems"], "h5_decomposition.json is not the file the artifact")


def test_fails_when_an_input_is_written_after_the_step_reads_it(tree):
    rep = json.loads((tree / A.OUT).read_text())
    for w in rep["writes"]["results/v22/h5_decomposition.json"]:
        w["step"] = rep["n_steps"]
    (tree / A.OUT).write_text(json.dumps(rep))
    _one(C.check(tree)["problems"], "not before step")


def test_fails_when_another_step_writes_an_output(tree):
    rep = json.loads((tree / A.OUT).read_text())
    n = "paper/tables/v22_h5_depth_macros.tex"
    rep["writes"][n].append({"step": rep["n_steps"], "script": "paper/build_v22_prose.py",
                             "leaves_committed_bytes": True})
    (tree / A.OUT).write_text(json.dumps(rep))
    _one(C.check(tree)["problems"], "is not written once")


def test_fails_when_the_writers_report_is_not_ok_or_is_missing(tree):
    rep = json.loads((tree / A.OUT).read_text())
    rep["verdict"] = "fail"
    (tree / A.OUT).write_text(json.dumps(rep))
    _one(C.check(tree)["problems"], "verdict is 'fail'")
    (tree / A.OUT).unlink()
    _one(C.check(tree)["problems"], "run `make writers-audit`")


def test_fails_when_rows_no_step_writes_are_not_declared_or_not_tracked(tree):
    _one(C.check(tree, committed_rows={})["problems"], "not declared in COMMITTED_ROWS")
    extra = {**C.COMMITTED_ROWS, "results/v22/registered_analysis.json": "x",
             "results/gone.jsonl": "x"}
    problems = C.check(tree, committed_rows=extra)["problems"]
    _one(problems, "is declared committed rows but step")
    _one(problems, "does not read")
    subprocess.run(["git", "rm", "-q", "--cached", next(iter(C.COMMITTED_ROWS))],
                   cwd=tree, check=True, capture_output=True)
    _one(C.check(tree)["problems"], "not tracked by git")


def test_fails_when_the_paper_stops_reading_a_table(tree):
    tex = tree / "paper/malha.tex"
    tex.write_text(tex.read_text().replace("{tables/v22_h5_depth_swap}", "{tables/other}"))
    _one(C.check(tree)["problems"], "does not read tables/v22_h5_depth_swap")
