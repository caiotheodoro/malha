"""The stored hosted run of the last commit of a closed wave (results/ci/final_head_evidence.py).

The committed observation and receipts are replayed through the same code that read
the API, once unchanged and once per way of being stale or mismatched. Unchanged, the
replay stores the bytes that are committed; changed, it is refused and writes nothing.
The offline check is run against a copy with one stored byte or field moved.

No network and no token. The pinned commits are ancestors of every head that holds
these files, so the tests ask for them and do not skip: a clone without history cannot
say anything about them, and that is reported as a failure of the check, not a pass.
"""
from __future__ import annotations

import copy
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from fixed_zip import fixed_zip

ROOT = Path(__file__).resolve().parents[1]
CI = ROOT / "results/ci"


def _load(name: str):
    key = f"_malha_final_head_{name}"
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, CI / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        spec.loader.exec_module(mod)
    return sys.modules[key]


fh = _load("final_head_evidence")
ci = fh.ci
WAVE = "w8"
PIN = fh.FINAL_HEADS[WAVE]
FINAL, RID = PIN["final_head"], PIN["run_id"]
OBS = json.loads((CI / fh.STORE / WAVE / fh.FINAL_OBS).read_text())
STORED = {Path(p).name: (CI / fh.STORE / WAVE / fh.FINAL_DIR / Path(p).name).read_bytes()
          for p in ci.ACTIONS_RECEIPTS.values()}
TIER_OF = {Path(p).name: t for t, p in ci.ACTIONS_RECEIPTS.items()}
NOW = "2000-01-01T00:00:00Z"
D = f"{fh.STORE}/{WAVE}"


def _zip(data: bytes) -> bytes:
    """The artifact of a receipt. The digest the API answers and the bytes a download
    returns are two calls of this: they must not depend on when each is made (D191)."""
    return fixed_zip({"results/ci/validation_receipt.json": data, "junit.xml": "<testsuites/>"})


class Hosted:
    """What the REST API answered, rebuilt from the committed observation; a test edits
    `runs`, `receipts` or `remote` before the replay."""

    def __init__(self):
        self.runs = copy.deepcopy(OBS["runs"])
        self.receipts = {name: json.loads(data) for name, data in STORED.items()}
        self.raw = dict(STORED)             # the bytes as stored, used when a receipt is unedited
        self.remote: str | None = FINAL
        self.calls: list[str] = []
        self.downloads: list[int] = []
        self.break_digest = False

    def run(self) -> dict:
        return next(r for r in self.runs if r["id"] == RID)

    def _bytes(self, name: str) -> bytes:
        same = self.receipts[name] == json.loads(STORED[name])
        return self.raw[name] if same else (json.dumps(self.receipts[name], indent=1) + "\n").encode()

    def _name_of(self, art: dict) -> str:
        full = art["name"].startswith(fh.ARTIFACT_PREFIX["full"])
        return Path(ci.ACTIONS_RECEIPTS["full" if full else "extended"]).name

    def api(self, path: str) -> dict:
        self.calls.append(path)
        tail = path.split(f"/repos/{ci.REPO}/actions/runs", 1)[1]
        if tail.startswith("?head_sha="):
            sha = tail.split("=", 1)[1].split("&")[0]
            return {"workflow_runs": [{k: r.get(k) for k in ci.RUN_KEYS}
                                      for r in self.runs if r["head_sha"] == sha]}
        run = next(r for r in self.runs if tail.startswith(f"/{r['id']}"))
        if tail.endswith("/jobs?per_page=100"):
            return {"jobs": [{**j, "labels": [j["runner_os_label"]]} for j in run["jobs"]]}
        if tail.endswith("/artifacts?per_page=100"):
            arts = []
            for a in run["artifacts"]:
                digest = "sha256:" + fh.sha256(_zip(self._bytes(self._name_of(a))))
                arts.append({**a, "digest": "sha256:" + "0" * 64 if self.break_digest else digest})
            return {"artifacts": arts}
        return {k: run.get(k) for k in ci.RUN_KEYS}

    def download(self, artifact_id: int) -> bytes:
        self.downloads.append(artifact_id)
        art = next(a for a in self.run()["artifacts"] if a["id"] == artifact_id)
        return _zip(self._bytes(self._name_of(art)))


def _fetch(h: Hosted, dest: Path) -> tuple[int, list[str]]:
    lines: list[str] = []
    rc = fh.fetch(WAVE, h.api, h.download, h.remote, ci_dir=dest, now=NOW, out=lines.append)
    return rc, lines


def _files(d: Path) -> list[str]:
    return sorted(p.relative_to(d).as_posix() for p in d.rglob("*") if p.is_file())


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True,
                          check=True).stdout.strip()


# ------------------------------------------------------------ the committed evidence


def test_the_pinned_commits_are_in_this_clone():
    assert fh.in_clone(FINAL), "the pinned final head is not in this clone (shallow?)"
    facts, problems = fh.slot_facts(FINAL)
    assert problems == [] and fh.in_clone(facts["receipts_commit"])


def test_the_committed_evidence_passes_and_is_the_rendering():
    lines: list[str] = []
    assert fh.check(list(fh.FINAL_HEADS), out=lines.append) == 0, lines
    e, texts = fh.outputs(WAVE)
    assert e["problems"] == [] and e["depends_on_head"] is False
    assert e["verdict"] == "final_head_run_green_stored_and_reconciled"
    for path, text in texts.items():
        assert path.read_text() == text, path


def test_the_wave14_pin_is_the_final_head_the_verifier_read_and_check_accepts_its_state():
    pin = fh.FINAL_HEADS["w14"]
    assert pin["branch"] == "hillclimb/w14-integrated-malha"
    assert pin["final_head"] == "fb33f4917dcae57e57dde80903ae62dcb063365a"
    assert pin["run_id"] == 47319382552
    lines: list[str] = []
    assert fh.check(["w14"], out=lines.append) == 0, lines
    assert lines and lines[0].startswith("final head w14: ")
    assert "pending" in lines[0] or "ok" in lines[0]


def test_what_the_evidence_says_is_what_git_and_the_files_say():
    e = json.loads((CI / fh.STORE / WAVE / fh.EVIDENCE).read_text())
    run_on = e["receipts_commit"]
    assert run_on != FINAL                         # the finding: receipts of an earlier commit
    assert _git("merge-base", run_on, FINAL) == run_on
    changed = _git("diff", "--name-only", run_on, FINAL).splitlines()
    assert changed and all(p.startswith("results/ci/") for p in changed)
    assert e["paths_changed_outside_results_ci"] == []
    assert ci.content_tree_sha256(run_on) == ci.content_tree_sha256(FINAL) \
        == e["final_head_content_tree_sha256"]
    assert e["run"]["id"] == RID and e["run"]["head_sha"] == FINAL
    assert (e["run"]["status"], e["run"]["conclusion"]) == ("completed", "success")
    assert sorted(p["tier"] for p in e["pairs"]) == sorted(ci.ACTIONS_RECEIPTS)
    for p in e["pairs"]:
        hosted, slot = p["final_head_receipt"], p["slot_receipt"]
        assert p["reconciled"] and hosted["commit"] == FINAL and slot["commit"] == run_on
        assert hosted["content_tree_sha256"] == slot["content_tree_sha256"]
        name = Path(hosted["path"]).name
        assert fh.sha256(STORED[name]) == hosted["sha256"]
        # the slot receipt is read from the pinned commit, not from the working tree
        assert fh.sha256(subprocess.run(["git", "show", f"{FINAL}:{slot['path']}"], cwd=ROOT,
                                        capture_output=True, check=True).stdout) == slot["sha256"]


def test_no_historical_file_was_rewritten_to_store_it():
    """The commit that added the observation added files under results/ci/ and changed
    or removed none there: no receipt, record, index or archived file was rewritten."""
    added = _git("log", "--diff-filter=A", "--format=%H", "--", f"results/ci/{fh.STORE}/{WAVE}/{fh.FINAL_OBS}")
    assert added, "the observation is not committed"
    commit = added.splitlines()[-1]
    touched = [line.split("\t") for line in
               _git("show", "--name-status", "--format=", commit).splitlines()]
    under_ci = [(status, path) for status, path in touched if path.startswith("results/ci/")]
    assert under_ci and all(status == "A" for status, _ in under_ci), under_ci
    # and the slot, the records and the index at that commit are the blobs of the pinned commit
    for path in _git("ls-tree", "-r", "--name-only", FINAL, "--", "results/ci/").splitlines():
        assert _git("rev-parse", f"{commit}:{path}") == _git("rev-parse", f"{FINAL}:{path}"), path


def test_the_archive_index_reads_the_stored_files_as_they_are(monkeypatch):
    """The names and keys are those `receipt_index.py observe-final` writes: once the wave
    is archived with this commit as its integrated head, the index derives its own state
    from a byte copy of the observation, and reads the receipts where they are."""
    ri = _load("receipt_index")
    monkeypatch.setattr(ri, "HERE", CI / fh.STORE)      # where the copy would be: <dir>/<wave>/
    problems: list[str] = []
    fo = ri.final_observation(WAVE, {"integrated_head": FINAL},
                              ci.content_tree_sha256(FINAL), problems)
    assert problems == []
    assert fo["state"] == "green_with_both_receipts"
    assert [r["id"] for r in fo["runs"]] == [RID]
    assert all(r["about_the_wave_contents"] and r["run_on_the_integrated_head"]
               and not r["problems"] for r in fo["receipts"])


def test_the_open_wave_has_no_archive_directory_and_no_archive_entry():
    """Storing the run archives nothing: results/ci/<wave>/ is the archive's."""
    ri = _load("receipt_index")
    if WAVE in ri.ARCHIVE:                        # a later integration archived it
        assert ri.ARCHIVE[WAVE]["integrated_head"] == FINAL
    else:
        assert not (CI / WAVE).exists()
    assert (CI / fh.STORE / WAVE).is_dir()


# ------------------------------------------------------------ the replay


def test_the_unchanged_replay_stores_the_committed_bytes(tmp_path):
    h = Hosted()
    rc, lines = _fetch(h, tmp_path)
    assert rc == fh.OK, lines
    assert _files(tmp_path) == sorted(
        [f"{D}/{fh.FINAL_OBS}", f"{D}/{fh.EVIDENCE}", f"{D}/{fh.EVIDENCE_NOTE}",
         *(f"{D}/{fh.FINAL_DIR}/{n}" for n in STORED)])
    for name, data in STORED.items():
        assert (tmp_path / fh.STORE / WAVE / fh.FINAL_DIR / name).read_bytes() == data
    obs = json.loads((tmp_path / fh.STORE / WAVE / fh.FINAL_OBS).read_text())
    strip = lambda o: {**o, "observed_at_utc": None,
                       "receipts": [{**r, "artifact_zip_digest": None} for r in o["receipts"]],
                       "runs": [{**r, "artifacts": [{**a, "digest": None} for a in r["artifacts"]]}
                                for r in o["runs"]]}
    assert strip(obs) == strip(OBS)                # all but the time and the digests of the test zips
    assert fh.check([WAVE], ci_dir=tmp_path, out=lambda _: None) == 0
    assert len(h.downloads) == len(STORED)


def test_an_observation_is_made_once(tmp_path):
    assert _fetch(Hosted(), tmp_path)[0] == fh.OK
    before = {p: (tmp_path / p).read_bytes() for p in _files(tmp_path)}
    h = Hosted()
    rc, lines = _fetch(h, tmp_path)
    assert rc == fh.REFUSED and "not replaced" in lines[0]
    assert h.calls == [] and h.downloads == []
    assert {p: (tmp_path / p).read_bytes() for p in _files(tmp_path)} == before


def _stale_commit(h):
    h.run()["head_sha"] = fh.slot_facts(FINAL)[0]["receipts_commit"]


def _other_branch(h):
    h.run()["head_branch"] = "hillclimb/w7-integrated-malha"


def _in_progress(h):
    h.run().update(status="in_progress", conclusion=None)


def _failed(h):
    h.run()["conclusion"] = "failure"


def _cancelled(h):
    h.run()["conclusion"] = "cancelled"


def _job_failed(h):
    h.run()["jobs"][0]["conclusion"] = "failure"


def _job_missing(h):
    del h.run()["jobs"][0]


def _workflow_step_failed(h):
    h.run()["jobs"][1]["steps"][-1]["conclusion"] = "failure"


def _other_workflow(h):
    h.run()["path"] = ".github/workflows/other.yml"


def _second_run_failed(h):
    h.runs.append({**copy.deepcopy(h.run()), "id": RID + 1, "conclusion": "failure"})


def _second_run_in_progress(h):
    h.runs.append({**copy.deepcopy(h.run()), "id": RID + 1, "status": "queued", "conclusion": None})


def _branch_moved(h):
    h.remote = "0" * 40


def _branch_gone(h):
    h.remote = None


def _artifact_expired(h):
    h.run()["artifacts"][0]["expired"] = True


def _artifact_of_another_commit(h):
    a = h.run()["artifacts"][0]
    a["name"] = a["name"].replace(FINAL, "0" * 40)


def _artifact_absent(h):
    del h.run()["artifacts"][1]


def _digest(h):
    h.break_digest = True


def _first(h) -> dict:
    return h.receipts[next(iter(h.receipts))]


def _receipt_of_the_earlier_commit(h):
    """The stale case of the finding itself: the slot receipts offered as the run of the
    final head. Same contents, green, another commit."""
    for name, p in ((Path(p).name, p) for p in ci.ACTIONS_RECEIPTS.values()):
        blob = subprocess.run(["git", "show", f"{FINAL}:{p}"], cwd=ROOT, capture_output=True,
                              check=True).stdout
        h.receipts[name] = json.loads(blob)


def _receipt_other_contents(h):
    _first(h)["content_tree_sha256"] = "0" * 64


def _receipt_step_failed(h):
    _first(h)["steps"][1]["status"] = "failed"


def _receipt_failing_test(h):
    _first(h)["failing_tests"] = ["tests.test_x::test_y"]


def _receipt_dirty_tree(h):
    _first(h)["tree_clean_after"] = False


def _receipt_tiers_swapped(h):
    a, b = list(h.receipts)
    h.receipts[a], h.receipts[b] = h.receipts[b], h.receipts[a]


def _receipt_one_step_fewer(h):
    r = _first(h)
    assert r["steps"][-1]["step"] != "test"
    del r["steps"][-1]


def _receipt_other_test_count(h):
    t = next(s["tests"] for s in _first(h)["steps"] if s["step"] == "test")
    t["collected"] += 1


def _receipt_other_base(h):
    _first(h)["frozen_base"]["commit"] = "0" * 40


REFUSALS = [
    (_stale_commit, "stale: run", False),
    (_other_branch, "is of branch", False),
    (_in_progress, "not completed", False),
    (_failed, "concluded failure", False),
    (_cancelled, "concluded cancelled", False),
    (_job_failed, "job ", False),
    (_job_missing, "one per hosted tier", False),
    (_workflow_step_failed, "workflow step that did not succeed", False),
    (_other_workflow, "was started by", False),
    (_second_run_failed, "of the same commit is completed/failure", False),
    (_second_run_in_progress, "of the same commit is queued/None", False),
    (_branch_moved, "stale: the remote head", False),
    (_branch_gone, "stale: the remote head", False),
    (_artifact_expired, "no unexpired artifact", True),
    (_artifact_of_another_commit, "no unexpired artifact", True),
    (_artifact_absent, "no unexpired artifact", True),
    (_digest, "not the digest the API gives", True),
    (_receipt_of_the_earlier_commit, "receipt names commit", True),
    (_receipt_other_contents, "stale: the receipt was written for a tree with different contents", True),
    (_receipt_step_failed, "step test is failed", True),
    (_receipt_failing_test, "failing test(s) recorded", True),
    (_receipt_dirty_tree, "tree was not clean", True),
    (_receipt_tiers_swapped, "holds a receipt of tier", True),
    (_receipt_one_step_fewer, "do not record the same steps", True),
    (_receipt_other_test_count, "different number of tests", True),
    (_receipt_other_base, "different frozen bases", True),
]


@pytest.mark.parametrize("edit,expected,reads_artifacts", REFUSALS,
                         ids=[e.__name__.lstrip("_") for e, _, _ in REFUSALS])
def test_a_stale_or_mismatched_run_is_refused_and_nothing_is_written(tmp_path, edit, expected,
                                                                    reads_artifacts):
    h = Hosted()
    edit(h)
    rc, lines = _fetch(h, tmp_path)
    assert rc == fh.REFUSED, lines
    assert any(expected in line for line in lines), lines
    assert lines[-1] == "final head: nothing was written"
    assert _files(tmp_path) == []
    # a refused run's artifacts are not downloaded at all
    assert bool(h.downloads) == reads_artifacts or not reads_artifacts and h.downloads == []


def test_every_refusal_is_a_change_of_one_thing_from_a_replay_that_passes(tmp_path):
    """The control of the table above: unedited, the same Hosted object is accepted."""
    assert _fetch(Hosted(), tmp_path / "a")[0] == fh.OK
    assert len({e for e, _, _ in REFUSALS}) == len(REFUSALS)


def test_without_a_token_nothing_is_queried_or_written(monkeypatch, capsys):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("GH_TOKEN", raising=False)
    monkeypatch.setattr(sys, "argv", ["final_head_evidence.py", "fetch", "--wave", WAVE])
    monkeypatch.setattr(ci, "api", lambda *a, **k: pytest.fail("the API was called"))
    assert fh.main() == fh.BLOCKED
    assert "nothing was queried" in capsys.readouterr().out


def test_a_wave_without_a_pin_is_refused(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["final_head_evidence.py", "fetch", "--wave", "w7"])
    assert fh.main() == fh.REFUSED
    assert "--wave must be one of" in capsys.readouterr().out


# ------------------------------------------------------------ the pin against git


def test_a_pin_on_a_commit_whose_slot_is_about_other_contents_is_refused(tmp_path, monkeypatch):
    """The parent of the commit the receipts were run on is the pushed head before its
    closing run: the slot there still held the files of the wave before."""
    run_on = fh.slot_facts(FINAL)[0]["receipts_commit"]
    before = _git("rev-parse", f"{run_on}^")
    facts, problems = fh.slot_facts(before)
    assert any("stale" in p for p in problems), problems
    assert any("outside results/ci/" in p for p in problems), problems
    assert facts["paths_changed_outside_results_ci"]
    monkeypatch.setitem(fh.FINAL_HEADS, WAVE, {**PIN, "final_head": before})
    h = Hosted()
    h.run()["head_sha"] = before
    h.remote = before
    rc, lines = _fetch(h, tmp_path)
    assert rc == fh.REFUSED and _files(tmp_path) == [] and h.downloads == []
    assert any("stale" in line for line in lines), lines


def test_a_pinned_commit_that_is_not_in_the_clone_is_refused(tmp_path, monkeypatch):
    monkeypatch.setitem(fh.FINAL_HEADS, WAVE, {**PIN, "final_head": "1" * 40})
    h = Hosted()
    rc, lines = _fetch(h, tmp_path)
    assert rc == fh.REFUSED and "not in this clone" in lines[0]
    assert h.calls == [] and _files(tmp_path) == []
    e = fh.evidence(WAVE, tmp_path)
    assert e["verdict"] == "unverifiable_in_this_clone" and e["problems"]


# ------------------------------------------------------------ the offline check


@pytest.fixture()
def copy_of_the_evidence(tmp_path) -> Path:
    shutil.copytree(CI / fh.STORE / WAVE, tmp_path / fh.STORE / WAVE)
    assert fh.check([WAVE], ci_dir=tmp_path, out=lambda _: None) == 0
    return tmp_path


def _recheck(d: Path) -> list[str]:
    lines: list[str] = []
    assert fh.check([WAVE], ci_dir=d, out=lines.append) == 1, lines
    return lines


def _edit_obs(d: Path, fn) -> None:
    f = d / fh.STORE / WAVE / fh.FINAL_OBS
    obs = json.loads(f.read_text())
    fn(obs)
    f.write_text(json.dumps(obs, indent=1) + "\n")


def test_the_check_fails_when_a_stored_receipt_byte_moves(copy_of_the_evidence):
    f = copy_of_the_evidence / fh.STORE / WAVE / fh.FINAL_DIR / next(iter(STORED))
    f.write_bytes(f.read_bytes() + b"\n")
    assert any("not the bytes the observation stored" in x for x in _recheck(copy_of_the_evidence))


def test_the_check_fails_when_a_stored_receipt_is_removed(copy_of_the_evidence):
    (copy_of_the_evidence / fh.STORE / WAVE / fh.FINAL_DIR / next(iter(STORED))).unlink()
    assert any("is absent or is not listed" in x for x in _recheck(copy_of_the_evidence))


def test_the_check_fails_when_the_observation_is_absent(copy_of_the_evidence):
    (copy_of_the_evidence / fh.STORE / WAVE / fh.FINAL_OBS).unlink()
    assert any("the run was not stored" in x for x in _recheck(copy_of_the_evidence))
    assert fh.evidence(WAVE, copy_of_the_evidence)["verdict"] == "not_stored"


@pytest.mark.parametrize("fn,expected", [
    (lambda o: o.update(commit="0" * 40), "the observation is about"),
    (lambda o: o.update(remote_head_of_branch_at_observation="0" * 40), "stale: the branch"),
    (lambda o: o["runs"][0].update(conclusion="failure"), "concluded failure"),
    (lambda o: o["runs"][0].update(head_sha="0" * 40), "stale: run"),
    (lambda o: o["runs"][0].update(id=RID + 1), "is not among the runs observed"),
    (lambda o: o["runs"][0]["jobs"][0].update(conclusion="failure"), "job "),
    (lambda o: o["receipts"][0].update(run_id=RID + 1), "not as the pinned run's artifact"),
    (lambda o: o["receipts"][0].update(sha256="0" * 64), "not the bytes the observation stored"),
    (lambda o: o["receipts"].pop(), "is absent or is not listed"),
], ids=["commit", "remote_head", "conclusion", "head_sha", "run_id", "job", "receipt_run",
        "receipt_hash", "receipt_unlisted"])
def test_the_check_fails_when_the_stored_observation_is_edited(copy_of_the_evidence, fn, expected):
    _edit_obs(copy_of_the_evidence, fn)
    lines = _recheck(copy_of_the_evidence)
    assert any(expected in x for x in lines), lines


def test_a_run_of_the_earlier_commit_in_the_observation_is_named_stale(copy_of_the_evidence):
    """The finding's own stale case, offline: the run recorded as a run of the commit the
    slot receipts were run on. Same contents, and still not a run of the pinned commit."""
    run_on = fh.slot_facts(FINAL)[0]["receipts_commit"]
    _edit_obs(copy_of_the_evidence, lambda o: o["runs"][0].update(head_sha=run_on))
    lines = _recheck(copy_of_the_evidence)
    assert any(f"stale: run {RID} is of commit {run_on}" in x for x in lines), lines


def test_the_check_fails_when_the_rendering_is_edited(copy_of_the_evidence):
    for name in (fh.EVIDENCE, fh.EVIDENCE_NOTE):
        f = copy_of_the_evidence / fh.STORE / WAVE / name
        text = f.read_text()
        f.write_text(text.replace("reconciled", "reconciled ", 1))
        assert any(f"STALE ({name}" in x for x in _recheck(copy_of_the_evidence))
        f.write_text(text)
    assert fh.check([WAVE], ci_dir=copy_of_the_evidence, out=lambda _: None) == 0


def test_the_check_reads_nothing_from_the_slot_in_the_working_tree(copy_of_the_evidence, monkeypatch):
    """The slot receipts are read from the pinned commit: a later closing run that
    overwrites results/ci/*.json does not move the evidence."""
    real = Path.read_bytes
    slot = {(ROOT / p).resolve() for p in ci.RECEIPTS}

    def guarded(self):
        assert self.resolve() not in slot, f"{self} was read from the working tree"
        return real(self)

    monkeypatch.setattr(Path, "read_bytes", guarded)
    monkeypatch.setattr(Path, "read_text", lambda self, *a, **k: guarded(self).decode())
    assert fh.check([WAVE], ci_dir=copy_of_the_evidence, out=lambda _: None) == 0


# ------------------------------------------------------------ where a pin stands (D157)


ARCHIVED = {WAVE: {"branch": PIN["branch"], "integrated_head": FINAL}}


def _check(waves, d: Path, **kw) -> tuple[int, list[str]]:
    lines: list[str] = []
    return fh.check(waves, ci_dir=d, out=lines.append, **kw), lines


def test_every_pin_in_this_tree_is_stored_or_is_pending_on_an_open_wave():
    """The committed state, whichever wave a later integration has stored or archived:
    no pin is misplaced, and a pin without a stored run is of a wave that is not archived."""
    archive = fh.archived_waves()
    assert fh.coverage_problems() == []
    for wave in fh.FINAL_HEADS:
        where, problems = fh.placement(wave)
        assert problems == [], problems
        assert where["stored"] or wave not in archive
        if not where["stored"]:
            line, bad = fh.pending(wave)
            assert bad == [] and "NOT stored" in line
            assert not (CI / fh.STORE / wave).exists() or not any((CI / fh.STORE / wave).iterdir())
    lines: list[str] = []
    assert fh.check(list(fh.FINAL_HEADS), out=lines.append, coverage=True) == 0, lines


def test_a_pin_that_is_not_stored_is_pending_only_while_the_wave_is_open(tmp_path):
    rc, lines = _check([WAVE], tmp_path, archive={})
    assert rc == 0 and len(lines) == 1, lines
    assert "pending" in lines[0] and "NOT stored" in lines[0] and f"run {RID}" in lines[0]
    assert "ok" not in lines[0].split("(")[0]
    assert _files(tmp_path) == []                     # pending writes nothing
    rc, lines = _check([WAVE], tmp_path, archive={}, require_stored=True)
    assert rc == fh.REFUSED and any("--require-stored" in x for x in lines), lines
    rc, lines = _check([WAVE], tmp_path, archive=ARCHIVED)
    assert rc == 1, lines
    assert any("is archived and the run of its pushed head is not stored" in x for x in lines)
    assert _files(tmp_path) == []


def test_a_partly_stored_wave_is_never_pending(copy_of_the_evidence):
    (copy_of_the_evidence / fh.STORE / WAVE / fh.FINAL_OBS).unlink()
    rc, lines = _check([WAVE], copy_of_the_evidence, archive={})
    assert rc == 1 and any("the run was not stored" in x for x in lines), lines
    assert not any("pending" in x for x in lines)


def test_a_pending_pin_whose_slot_does_not_reconcile_fails(tmp_path, monkeypatch):
    run_on = fh.slot_facts(FINAL)[0]["receipts_commit"]
    monkeypatch.setitem(fh.FINAL_HEADS, WAVE, {**PIN, "final_head": _git("rev-parse", f"{run_on}^")})
    rc, lines = _check([WAVE], tmp_path, archive={})
    assert rc == 1 and any("stale" in x for x in lines), lines
    assert not any("pending" in x for x in lines)
    monkeypatch.setitem(fh.FINAL_HEADS, WAVE, {**PIN, "final_head": "1" * 40})
    rc, lines = _check([WAVE], tmp_path, archive={})
    assert rc == 1 and any("not in this clone" in x for x in lines), lines


def test_an_archived_wave_without_a_pin_fails(tmp_path, monkeypatch):
    # past every pin: a wave pinned as a red pushed head has a pin too (D168), and
    # final_head_tests.py holds it to being stored as red
    later = f"w{max(fh.wave_number(w) for w in {**fh.FINAL_HEADS, **fh.red_pins()}) + 1}"
    archive = {**fh.archived_waves(), later: {"branch": "b", "integrated_head": "2" * 40}}
    found = fh.coverage_problems(archive)
    assert len(found) == 1 and found[0].startswith(f"{later} is archived and has no pinned")
    rc, lines = _check([], tmp_path, archive=archive, coverage=True)
    assert rc == 1 and later in lines[0]
    # waves archived before the first stored run are not asked for one
    early = {w: a for w, a in fh.archived_waves().items()
             if fh.wave_number(w) < fh.REQUIRED_FROM}
    assert early and fh.coverage_problems(early) == []
    # and removing a pin of an archived wave is found
    monkeypatch.delitem(fh.FINAL_HEADS, WAVE)
    assert any(WAVE in p for p in fh.coverage_problems())


@pytest.mark.parametrize("kw,expected", [
    ({"archive": {WAVE: {**ARCHIVED[WAVE], "integrated_head": "3" * 40}}},
     "the archive holds"),
    ({"archive": {WAVE: {**ARCHIVED[WAVE], "branch": "hillclimb/other"}}}, "the archive names"),
    ({"archive": ARCHIVED, "frozen": "4" * 40}, "frozen_bases.json names"),
], ids=["archive_head", "archive_branch", "frozen_base"])
def test_a_pin_that_is_not_the_commit_the_tree_names_for_the_wave_fails(copy_of_the_evidence,
                                                                       kw, expected):
    assert fh.placement(WAVE, copy_of_the_evidence, archive=ARCHIVED)[1] == []
    problems = fh.placement(WAVE, copy_of_the_evidence, **kw)[1]
    assert any(expected in p for p in problems), problems
    if "frozen" not in kw:
        rc, lines = _check([WAVE], copy_of_the_evidence, archive=kw["archive"])
        assert rc == 1 and any(expected in x for x in lines), lines


def test_the_frozen_base_record_names_the_pinned_commit_where_it_names_the_wave():
    # D190: the entry read is the one of the branch the pin is on (wave 11 was ended on the wave-12 branch)
    named = {w: fh.frozen_base_of_wave(w, branch=fh.FINAL_HEADS[w]["branch"]) for w in fh.FINAL_HEADS}
    assert named[WAVE] == FINAL
    assert all(c in (None, fh.FINAL_HEADS[w]["final_head"]) for w, c in named.items()), named


def test_the_archive_copy_must_be_the_stored_bytes(copy_of_the_evidence):
    d = copy_of_the_evidence
    assert fh.archive_copy_problems(WAVE, d) == []            # no archive directory: nothing asked
    (d / WAVE / fh.FINAL_DIR).mkdir(parents=True)
    assert any("holds no copy of the stored observation" in p
               for p in fh.archive_copy_problems(WAVE, d))
    shutil.copy(d / fh.STORE / WAVE / fh.FINAL_OBS, d / WAVE / fh.FINAL_OBS)
    name = next(iter(STORED))
    shutil.copy(d / fh.STORE / WAVE / fh.FINAL_DIR / name, d / WAVE / fh.FINAL_DIR / name)
    assert fh.archive_copy_problems(WAVE, d) == []
    assert _check([WAVE], d, archive=ARCHIVED)[0] == 0
    for f in (d / WAVE / fh.FINAL_OBS, d / WAVE / fh.FINAL_DIR / name):
        data = f.read_bytes()
        f.write_bytes(data + b"\n")
        rc, lines = _check([WAVE], d, archive=ARCHIVED)
        assert rc == 1 and any("is not the bytes stored under" in x for x in lines), lines
        f.write_bytes(data)
    # the committed archive of every stored and archived wave holds the stored bytes
    for wave in fh.FINAL_HEADS:
        assert fh.archive_copy_problems(wave) == []
    assert (CI / WAVE / fh.FINAL_OBS).read_bytes() == (CI / fh.STORE / WAVE / fh.FINAL_OBS).read_bytes()


# ------------------------------------------------------------ the dry run (D157)


def _dry(h: Hosted, d: Path) -> tuple[int, list[str]]:
    lines: list[str] = []
    return fh.dry_run(WAVE, h.api, h.download, h.remote, ci_dir=d, now=NOW, out=lines.append), lines


def test_the_dry_run_applies_the_rules_of_fetch_and_writes_nothing(tmp_path, copy_of_the_evidence):
    rc, lines = _dry(Hosted(), tmp_path / "empty")
    assert rc == fh.OK and not (tmp_path / "empty").exists(), lines
    assert sum("not stored" in x for x in lines) == len(STORED)
    assert "nothing was written" in lines[-1]
    # on a stored wave it says whether the bytes read are the stored ones, and replaces none
    before = {f: (copy_of_the_evidence / f).read_bytes() for f in _files(copy_of_the_evidence)}
    rc, lines = _dry(Hosted(), copy_of_the_evidence)
    assert rc == fh.OK and sum("equal to the stored bytes" in x for x in lines) == len(STORED)
    h = Hosted()
    h.raw = {n: json.dumps(json.loads(b), indent=2).encode() for n, b in STORED.items()}
    rc, lines = _dry(h, copy_of_the_evidence)
    assert rc == fh.OK and sum("NOT the stored bytes" in x for x in lines) == len(STORED)
    assert before == {f: (copy_of_the_evidence / f).read_bytes()
                      for f in _files(copy_of_the_evidence)}


@pytest.mark.parametrize("edit,expected,reads_artifacts", REFUSALS,
                         ids=[e.__name__.lstrip("_") for e, _, _ in REFUSALS])
def test_the_dry_run_refuses_what_fetch_refuses(tmp_path, edit, expected, reads_artifacts):
    h = Hosted()
    edit(h)
    rc, lines = _dry(h, tmp_path)
    assert rc == fh.REFUSED and _files(tmp_path) == [], lines
    assert any(expected in x for x in lines), lines
    assert bool(h.downloads) == reads_artifacts


def test_the_dry_run_without_a_token_queries_nothing(monkeypatch, capsys):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("GH_TOKEN", raising=False)
    monkeypatch.setattr(sys, "argv", ["final_head_evidence.py", "fetch", "--wave", WAVE, "--dry-run"])
    monkeypatch.setattr(ci, "api", lambda *a, **k: pytest.fail("the API was called"))
    assert fh.main() == fh.BLOCKED
    assert "nothing was queried" in capsys.readouterr().out


# ------------------------------------------------------------ the tier (D157)


def test_the_check_is_a_step_of_every_hosted_tier_and_of_no_narrower_one():
    step = ("ci_final_head_check", ["make", "ci-final-head-check"], [])
    for tier in ci.ACTIONS_RECEIPTS:
        assert step in ci.TIERS[tier], tier
    wf = (ROOT / ".github/workflows/repro.yml").read_text()
    assert sorted(re.findall(r"ci_validate\.py run --tier (\w+)", wf)) == sorted(ci.ACTIONS_RECEIPTS)
    assert "fetch-depth: 0" in wf                  # the pinned commits are read from history
    mk = (ROOT / "Makefile").read_text()
    recipe = re.search(r"^ci-final-head-check:.*\n\t(.*)$", mk, re.MULTILINE).group(1)
    assert "results/ci/final_head_evidence.py check" in recipe and "|| true" not in recipe
    assert "--require-stored" in recipe            # STRICT=1 only adds a refusal
    # `make validate` is unchanged: it is the local exit condition and needs no history
    assert step not in ci.TIERS["validate"]


def test_the_step_as_the_tier_runs_it_exits_zero_on_this_tree():
    p = subprocess.run([sys.executable, str(CI / "final_head_evidence.py"), "check"], cwd=ROOT,
                       capture_output=True, text=True, check=False)
    assert p.returncode == 0, p.stdout + p.stderr
    for wave in fh.FINAL_HEADS:
        assert f"final head {wave}: " in p.stdout
