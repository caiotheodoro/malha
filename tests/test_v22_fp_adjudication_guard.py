"""D208: the four adjudication tool gaps D196 recorded (M02, M08, M11, B02), guarded.
Offline; placeholder codes in temporary directories only."""
from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


def _load(name: str):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


G = _load("fp_adjudication_guard")
A = _load("fp_adjudication_absence")
H = _load("fp_adjudication_rehearsal")
D = _load("fp_adjudication_design")
P = _load("fp_protocol")


@pytest.fixture(scope="module")
def built():
    return G.files()


def test_committed_files_are_what_the_script_writes(built):
    files, rec = built
    assert rec["ok"]
    for rel, text in files.items():
        assert (REPO / rel).read_text() == text, rel
    assert G.leaks(files) == []
    assert os.access(REPO / G.STEPS_SH, os.X_OK)


def test_every_finding_of_d196_is_answered_and_the_limits_are_named(built):
    _files, rec = built
    absence = json.loads((REPO / G.ABSENCE_RECORD).read_text())
    assert rec["findings_of_d196"] == absence["findings"] == ["M02", "M08", "M11", "B02"]
    assert sorted(G.ANSWERS.values()) == sorted(absence["findings"])
    assert {r["group"] for r in rec["rows"]} == {g for g, _t in G.GROUPS}
    by = {r["id"]: r for r in rec["rows"]}
    for f in absence["findings"]:
        rows = [by[i] for i in rec["answered"][f]]
        # a refusal that holds, and the direct call that is still possible, for each
        assert any(r["what"].startswith("NOT PREVENTED") for r in rows), f
        assert any(not r["what"].startswith("NOT PREVENTED") for r in rows), f
        assert f in [x[0] for x in G.REPAIRS]
    assert rec["not_prevented"] == ["R04", "R06", "R13", "R19", "R23"]
    assert not rec["holds_a_code_or_an_item"]
    assert rec["protocol_sha256"] == P.protocol_sha256()
    assert rec["placeholder_ids"] == [P.DRY_A, P.DRY_B, P.DRY_C]


def test_verify_offline_and_what_it_refuses(monkeypatch):
    assert G.verify_offline() == []
    real = Path.read_text

    def altered(edit):
        def read(self, *a, **k):
            text = real(self, *a, **k)
            if self.resolve() == (REPO / G.RECORD).resolve():
                d = json.loads(text)
                edit(d)
                return G._dump(d)
            return text
        return read

    for edit in (lambda d: d.update(ok=False), lambda d: d["rows"][0].update(ok=False),
                 lambda d: d.update(protocol_sha256="0" * 64),
                 lambda d: d["commands"].pop(),
                 lambda d: d["answered"].update(M11=[]),
                 lambda d: d["answered"].update(B02=["R99"]),
                 lambda d: d["findings_of_d196"].pop()):
        with monkeypatch.context() as m:
            m.setattr(Path, "read_text", altered(edit))
            assert G.verify_offline(), edit


def test_the_repository_holds_no_review_to_close_or_take_back(tmp_path):
    for words in (["take-back", "--a", "x1", "--b", "x2", "--adjudicator", "x3", "--dry-run"],
                  ["reveal", "--a", "x1", "--b", "x2", "--adjudicator", "x3"],
                  ["close", "--a", "x1", "--b", "x2"],
                  ["close", "--a", "x1", "--b", "x2", "--policy", "leave"],
                  ["apply", "--a", "x1", "--b", "x2", "--adjudicator", "x3", "--filled",
                   str(tmp_path / "none.csv"), "--dry-run"]):
        try:
            code = G.main(words)
        except SystemExit as ex:
            code = ex.code
        assert code not in (0, None), words
    with pytest.raises(SystemExit):
        G.do(REPO / "results", "close")
    assert G.sheet_ids(REPO / "results/v22/fp_audit/reconciliation", "x1", "x2") == []
    assert P.verify()["state"] == "not_started"


def test_an_empty_file_is_told_from_one_with_an_answer(tmp_path):
    f = tmp_path / "f.csv"
    f.write_text("fp_id,code_x,code_y,resolved_verdict\np1,u,v,\np2,u,v,  \n")
    assert G._answered(f) == 0
    f.write_text("fp_id,code_x,code_y,resolved_verdict\np1,u,v,\np2,u,v,u\n")
    assert G._answered(f) == 1
    # not read as a sheet: left to the import of D172, which says why
    f.write_text("fp_id,code_x\np1,u\n")
    assert G._answered(f) is None
    f.write_text("fp_id,code_x,code_y,resolved_verdict\n")
    assert G._answered(f) is None
    assert G._answered(tmp_path / "absent.csv") is None


def test_one_rater_has_no_sheet_and_the_guard_refuses_nothing(tmp_path):
    for d in H._dirs(tmp_path):
        d.mkdir()
    rep = G.gaps(*H._dirs(tmp_path), "x1", None, "adjudicate", H.LABEL)
    assert rep["ok"] and rep["refused"] == [] and rep["sheets"] == []
    dry = G.close(*H._dirs(tmp_path), "x1", None, None, H.LABEL, dry_run=True)
    assert dry["ok"] and not dry["written"]


def test_the_commands_file_is_the_list_and_make_closes_through_the_guard(built):
    files, rec = built
    sh = files[G.STEPS_SH]
    assert sum(ln.startswith("step ") for ln in sh.splitlines()) == len(G.CLI)
    assert [c["command"] for c in rec["commands"]] == [c[0].lstrip("!") for c in G.CLI]
    assert subprocess.run(["bash", "-n", str(REPO / G.STEPS_SH)], check=False).returncode == 0
    mk = (REPO / "Makefile").read_text()
    body = re.search(r"^fp-close:.*\n\t(.*)$", mk, re.MULTILINE).group(1)
    assert f"{G.SCRIPT} close" in body and "fp_protocol.py close" not in body
    for f, _how, _limit in G.REPAIRS:
        assert f"| {f} |" in files[G.RECORD_MD]
    assert all(i in files[G.README] for i in rec["not_prevented"])


def test_nothing_of_d116_d163_d172_d181_or_d196_is_edited():
    """The records of the earlier entries verify under the protocol hash in force, which
    covers `scripts/fp_protocol.py`; where the wave-13 integrated head is in the clone,
    the files are also compared with it. No skip: a fresh clone runs the first half."""
    assert D.verify_offline() == [] and H.verify_offline() == [] and A.verify_offline() == []
    base = "origin/hillclimb/w13-integrated-malha"
    if subprocess.run(["git", "rev-parse", "--verify", "-q", base], cwd=REPO, check=False,
                      capture_output=True).returncode:
        return
    kept = ["scripts/fp_protocol.py", "scripts/fp_review.py", "scripts/fp_execution.py",
            "scripts/fp_machine_dry_run.py", "scripts/fp_adjudication_design.py",
            "scripts/fp_adjudication_rehearsal.py", "scripts/fp_adjudication_absence.py",
            "results/v22", "src", "taxonomy.json", "CONTRACTS.md", "AGENTS.md"]
    out = subprocess.run(["git", "diff", "--name-only", base, "--", *kept], cwd=REPO,
                         capture_output=True, text=True, check=True).stdout
    assert out == ""
