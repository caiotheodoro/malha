"""D167: the tests that can read results/ci/ are a tier, and the tier is a gate of a closed head.

The toy repository below is wave 10's fault in small: a rendering under results/ci/ that
lists what the slot holds, a test that holds the rendering fresh, and a closing commit
that replaces the slot. Nothing here runs a test of this repository or builds a clone of
it; the checks of this tree at the end read text and committed records only.
"""
from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


sg = _load("_slot_guard_under_test", "scripts/slot_guard.py")

RENDER = '''
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
SLOT = ROOT / "results/ci/validation_receipt.json"
OUT = ROOT / "results/ci/view/README.md"
text = "passed: %d\\n" % json.loads(SLOT.read_text())["passed"]
if "--check" in sys.argv:
    sys.exit(0 if OUT.is_file() and OUT.read_text() == text else 2)
OUT.parent.mkdir(exist_ok=True)
OUT.write_text(text)
'''
PLAIN = '''
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
json.loads((ROOT / "results/ci/w1/validation_receipt.json").read_text())
sys.exit(0)
'''
WALK = '''
from pathlib import Path
def every_file(root):
    return [p.read_bytes() for p in sorted(Path(root).rglob("*.json"))]
'''
TEST_VIEW = '''
import subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
def test_the_view_is_the_rendering():
    assert subprocess.run([sys.executable, "scripts/render.py", "--check"], cwd=ROOT).returncode == 0
'''
TEST_WALKER = '''
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import walk
def test_every_json_file_is_read():
    assert walk.every_file(ROOT)
'''
MAKEFILE = (
    "view-check:  ## the view is the rendering of the slot\n\tuv run python scripts/render.py --check\n\n"
    "plain-check:  ## reads an archive directory, never the slot\n\tuv run python scripts/plain.py --check\n\n"
    "slot-tier:  ## the tier\n\tuv run python scripts/slot_guard.py tier\n\n"
    "slot-guard-check:  ## the gate\n\t@uv run python scripts/slot_guard.py --check\n")
RUNBOOK = 'VERIFY = (["make", "ci-archive-check"],\n          ["make", "slot-tier"])\n\n\ndef verify():\n    pass\n'


def git(repo: Path, *args: str) -> str:
    ident = ["-c", "user.name=toy", "-c", "user.email=toy@" + "example.invalid"]
    return subprocess.run(["git", *ident, *args], cwd=repo, capture_output=True, text=True, check=True).stdout.strip()


def commit(repo: Path, msg: str) -> str:
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", msg)
    return git(repo, "rev-parse", "HEAD")


def receipt(repo: Path, passed: int) -> None:
    (repo / "results/ci/validation_receipt.json").write_text(json.dumps({"passed": passed}) + "\n")


@pytest.fixture
def toy(tmp_path):
    """Commit `before`: the slot holds one receipt and the view is its rendering.
    Commit `after`: a closing commit replaced the slot and changed nothing else."""
    repo = tmp_path / "toy"
    for rel, text in {"scripts/render.py": RENDER, "scripts/plain.py": PLAIN, "scripts/walk.py": WALK,
                      "tests/test_view.py": TEST_VIEW, "tests/test_walker.py": TEST_WALKER,
                      "tests/test_other.py": "def test_arithmetic():\n    assert 1 + 1 == 2\n",
                      "Makefile": MAKEFILE, "results/ci/closure_runbook.py": RUNBOOK,
                      "results/ci/w1/validation_receipt.json": '{"passed": 1}\n',
                      "src/keep.txt": "source\n"}.items():
        f = repo / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
    git(repo, "init", "-q", "-b", "main")
    receipt(repo, 9)
    subprocess.run([sys.executable, "scripts/render.py"], cwd=repo, check=True)
    before = commit(repo, "the receipts of wave 9 and their view")
    receipt(repo, 10)
    after = commit(repo, "closing commit: the receipts of wave 10 replace the slot")
    return repo, before, after


def quiet(*_a, **_k):
    pass


# ------------------------------------------------------------------ reach
def test_the_tier_is_the_test_whose_program_names_the_slot_directory(toy):
    repo, _, _ = toy
    tier = sg.tier(repo)
    assert list(tier) == ["tests/test_view.py"]
    assert tier["tests/test_view.py"] == ["tests/test_view.py", "scripts/render.py"]
    # the walker reaches results/ci/ without a line that names it: reported, not in the tier
    assert sg.tree_walkers(repo) == ["tests/test_walker.py"]


def test_a_make_target_named_by_a_test_puts_it_in_the_tier(toy):
    repo, _, _ = toy
    (repo / "tests/test_by_make.py").write_text(
        'import subprocess\ndef test_gate():\n    subprocess.run(["make", "view-check"], check=True)\n')
    git(repo, "add", "-A")
    assert sg.tier(repo)["tests/test_by_make.py"] == ["tests/test_by_make.py", "make:view-check", "scripts/render.py"]


def test_a_conftest_that_reaches_the_slot_puts_every_test_in_the_tier(toy):
    repo, _, _ = toy
    (repo / "tests/conftest.py").write_text("import render\n")
    git(repo, "add", "-A")
    assert set(sg.tier(repo)) == {"tests/test_view.py", "tests/test_walker.py", "tests/test_other.py"}


# ------------------------------------------------------------------ the fault, and the gate
def test_both_commits_have_one_content_hash_so_a_receipt_of_the_first_reads_as_about_the_second(toy):
    repo, before, after = toy
    assert sg.content_digest(before, repo) == sg.content_digest(after, repo)
    assert git(repo, "diff", "--name-only", before, after) == "results/ci/validation_receipt.json"


def test_the_tier_is_green_before_the_closing_commit_red_after_it_and_green_once_rendered(toy):
    repo, before, _ = toy
    said = []
    assert sg.run_tier(repo, out=said.append) != 0, "the stale view must fail the tier at the closing commit"
    assert "RED" in said[-1] and "not verified" in said[-1]
    assert git(repo, "status", "--porcelain") == "", "the tier writes nothing in the tree"
    git(repo, "checkout", "-q", before)
    assert sg.run_tier(repo, out=quiet) == 0
    git(repo, "checkout", "-q", "main")
    subprocess.run([sys.executable, "scripts/render.py"], cwd=repo, check=True)
    commit(repo, "render the view again, results/ci/ only")
    assert sg.content_digest("HEAD", repo) == sg.content_digest(before, repo)
    assert sg.run_tier(repo, out=said.append) == 0
    assert "green" in said[-1]


def test_the_tier_runs_only_its_files_and_refuses_a_file_outside_it(toy):
    repo, _, _ = toy
    said = []
    assert sg.run_tier(repo, only=["tests/test_other.py"], out=said.append) == 2
    assert "not in the tier" in said[-1]


def test_a_tree_with_no_reader_has_an_empty_tier_and_says_so(toy):
    repo, _, _ = toy
    (repo / "tests/test_view.py").unlink()
    said = []
    assert sg.run_tier(repo, out=said.append) == 0
    assert "nothing to run" in said[-1]


# ------------------------------------------------------------------ the experiment
def test_the_experiment_finds_the_gate_the_replacement_breaks_and_only_that_one(toy):
    repo, before, after = toy
    rec = sg.experiment(before, after, root=repo)
    assert rec["same_contents_outside_results_ci"] is True
    assert [s["file"] for s in rec["slot"] if s["replaced"]] == ["results/ci/validation_receipt.json"]
    by = {r["target"]: r for r in rec["gates"]}
    assert set(by) == {"view-check", "plain-check"}  # slot-tier and slot-guard-check have no `check` program here
    assert by["view-check"]["verdict"] == "flips_to_fail"
    assert by["view-check"]["tier_tests_that_reach_it"] == ["tests/test_view.py"]
    assert by["plain-check"]["verdict"] == "passes_in_both"
    assert rec["tier_at_commit"] == ["tests/test_view.py"]
    assert git(repo, "status", "--porcelain") == "" and git(repo, "rev-parse", "HEAD") == after
    # the reverse replacement is the reverse verdict: the record follows the slot, not the order
    back = sg.experiment(after, before, root=repo)
    assert {r["target"]: r["verdict"] for r in back["gates"]}["view-check"] == "flips_to_pass"
    text = sg.render([rec], [])
    assert "`view-check`" in text and "flips_to_fail" in text and "NO TIER TEST" not in text


def test_no_record_carries_a_path_of_the_machine(toy, tmp_path):
    repo, before, after = toy
    rec = sg.experiment(before, after, root=repo)
    assert str(tmp_path) not in json.dumps(rec) and sys.executable not in json.dumps(rec)


# ------------------------------------------------------------------ the probe
def test_the_probe_sees_a_child_process_and_catches_the_reader_the_static_rule_misses(toy):
    repo, _, _ = toy
    said = []
    rec = sg.probe(["tests/test_view.py", "tests/test_walker.py", "tests/test_other.py"], root=repo,
                   out=said.append)
    by = {f["file"]: f for f in rec["files"]}
    # test_view reads the slot only through a Python child: the hook is in the child too
    assert by["tests/test_view.py"]["opened_under_results_ci"] == ["results/ci/validation_receipt.json",
                                                                  "results/ci/view/README.md"]
    assert by["tests/test_view.py"]["tests_that_opened"] == ["tests/test_view.py::test_the_view_is_the_rendering"]
    assert by["tests/test_view.py"]["static_rule_unsound_here"] is False
    assert "results/ci/validation_receipt.json" in by["tests/test_walker.py"]["opened_under_results_ci"]
    assert by["tests/test_walker.py"]["in_static_tier"] is False
    assert by["tests/test_walker.py"]["static_rule_unsound_here"] is True
    assert by["tests/test_other.py"]["opened_under_results_ci"] == []
    assert any("READS IT WITHOUT NAMING IT" in ln and "test_walker" in ln for ln in said)
    assert git(repo, "status", "--porcelain") == ""


# ------------------------------------------------------------------ the static gate, in the toy
@pytest.fixture
def recorded(toy):
    repo, before, after = toy
    rec = sg.experiment(before, after, root=repo)
    out = repo / sg.OUT_DIR
    out.mkdir(parents=True)
    (out / sg.experiment_name(rec)).write_text(sg.dumps(rec))
    (repo / sg.RENDERING).write_text(sg.render(*sg.load_records(repo)))
    assert sg.check(repo)[0] == []
    return repo


def test_the_gate_does_not_move_when_the_slot_or_the_head_moves(recorded):
    """The fault of D158's rendering must not be this lane's: a closing commit changes
    nothing the gate reads."""
    repo = recorded
    commit(repo, "the records")
    receipt(repo, 11)
    commit(repo, "another closing commit")
    (repo / "results/ci/validation_receipt.json").unlink()
    assert sg.check(repo)[0] == []


def test_the_gate_fails_when_the_tier_is_no_gate_of_a_closed_head(recorded):
    repo = recorded
    f = repo / sg.RUNBOOK
    f.write_text(f.read_text().replace(',\n          ["make", "slot-tier"]', ""))
    assert any("VERIFY does not hold" in b for b in sg.check(repo)[0])


def test_the_gate_fails_when_the_make_target_runs_something_else(recorded):
    repo = recorded
    f = repo / "Makefile"
    f.write_text(f.read_text().replace("slot_guard.py tier", "slot_guard.py reach"))
    assert any("target `slot-tier`" in b for b in sg.check(repo)[0])


def test_the_gate_fails_when_no_tier_test_reaches_a_slot_dependent_gate(recorded):
    repo = recorded
    (repo / "tests/test_view.py").unlink()
    git(repo, "add", "-A")
    bad = sg.check(repo)[0]
    assert any("`view-check` depends on the slot and no test file of the tier reaches it" in b for b in bad)


def test_a_recorded_probe_puts_the_reader_the_names_miss_in_the_tier(recorded):
    repo = recorded
    commit(repo, "the records")
    assert "tests/test_walker.py" not in sg.tier(repo)
    rec = sg.probe(["tests/test_walker.py", "tests/test_other.py"], root=repo, out=quiet)
    assert rec["uncommitted_paths"] == 0
    name = f"probe_{rec['commit'][:12]}.json"
    (repo / sg.OUT_DIR / name).write_text(sg.dumps(rec))
    (repo / sg.RENDERING).write_text(sg.render(*sg.load_records(repo)))
    assert sg.tier(repo)["tests/test_walker.py"] == ["tests/test_walker.py", f"{sg.OUT_DIR}/{name}"]
    assert "tests/test_other.py" not in sg.tier(repo)  # probed, opened nothing: stays out
    assert sg.check(repo)[0] == []
    said = []
    assert sg.run_tier(repo, only=["tests/test_walker.py"], out=said.append) == 0
    # a record that is about no commit, or misnamed, is refused
    (repo / sg.OUT_DIR / name).write_text(sg.dumps(dict(rec, uncommitted_paths=1)))
    assert any("about no commit" in b for b in sg.check(repo)[0])
    (repo / sg.OUT_DIR / name).write_text(sg.dumps(rec))
    shutil.move(repo / sg.OUT_DIR / name, repo / sg.OUT_DIR / "probe_000000000000.json")
    (repo / sg.RENDERING).write_text(sg.render(*sg.load_records(repo)))
    assert any("not named after its commit" in b for b in sg.check(repo)[0])


def test_the_gate_fails_on_a_stale_or_edited_rendering_and_on_a_misnamed_record(recorded):
    repo = recorded
    f = repo / sg.RENDERING
    f.write_text(f.read_text().replace("flips_to_fail", "passes_in_both"))
    assert any("not the rendering" in b for b in sg.check(repo)[0])
    f.write_text(sg.render(*sg.load_records(repo)))
    p = sg.record_paths(repo)[0]
    shutil.move(p, p.with_name("experiment_000000000000_111111111111.json"))
    assert any("not named after its commits" in b for b in sg.check(repo)[0])


# ------------------------------------------------------------------ this tree: text and records only
def test_the_slot_names_and_the_content_hash_are_the_ones_the_receipts_use():
    ci = _load("_slot_guard_ci_validate", "scripts/ci_validate.py")
    fc = _load("_slot_guard_fresh_clone", "scripts/fresh_clone_receipt.py")
    assert sg.CI_DIR == ci.CI_DIR
    assert {f"{sg.CI_DIR}/{n}" for n in sg.SLOT} == {*ci.RECEIPTS, ci.OBSERVATION, fc.RECORD}
    assert sg.content_digest("HEAD") == ci.content_tree_sha256("HEAD")


def test_the_tier_of_this_tree_holds_the_file_that_failed_at_the_wave_10_head_and_this_one():
    tier = sg.tier()
    # found by the probe, not by the names: the privacy scan reads every tracked file
    assert tier["tests/test_release_gate.py"][-1].startswith(f"{sg.OUT_DIR}/probe_")
    assert "tests/test_release_gate.py" not in sg.static_tier()
    assert "tests/test_skip_profile.py" in tier  # B1 of the wave-10 verifier report
    assert "tests/test_slot_guard.py" in tier
    # the chain ends where results/ci/ is named: the script, or since D166 the test file itself,
    # whose controls copy the directory (merged tree of wave 11)
    assert tier["tests/test_skip_profile.py"][-1] in ("scripts/skip_profile.py", "tests/test_skip_profile.py")


def test_the_gate_holds_here():
    bad, stats = sg.check()
    assert bad == []
    assert stats["experiments"] >= 1


def test_the_committed_experiment_shows_the_fault_and_names_a_tier_test_for_it():
    """Read from the record, not typed: at least one gate passed with the slot of the
    receipt commit and failed with the slot of the pushed head, on equal contents."""
    recs, _ = sg.load_records()
    flipped = [(rec, r) for rec in recs for r in rec["gates"] if r["verdict"] == "flips_to_fail"]
    assert flipped
    for rec, r in flipped:
        assert rec["same_contents_outside_results_ci"] is True
        assert r["committed"]["exit_code"] == 0 and r["replaced"]["exit_code"] != 0
        assert r["tier_tests_that_reach_it"]


def test_the_rendering_types_no_figure_and_reads_neither_head_nor_slot(tmp_path):
    """Rendered from the records alone: the same bytes in a directory with no git and no slot."""
    out = tmp_path / sg.OUT_DIR
    out.mkdir(parents=True)
    for p in (*sg.record_paths(), *sg.record_paths(kind="probe")):
        shutil.copy(p, out / p.name)
    assert sg.render(*sg.load_records(tmp_path)) == (ROOT / sg.RENDERING).read_text()


def test_closure_verify_runs_the_tier_last_and_fails_when_it_is_red():
    spec = importlib.util.spec_from_file_location("_slot_guard_runbook", ROOT / sg.RUNBOOK)
    rb = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rb)
    assert list(rb.VERIFY[-1]) == sg.TIER_GATE
    ran, said = [], []

    def runner(cmd, repo):
        ran.append(cmd)
        return 1 if cmd == sg.TIER_GATE else 0

    assert rb.verify(ROOT, "w10", runner=runner, out=said.append) == rb.REFUSED
    assert sg.TIER_GATE in ran and said == ["closure runbook: verify: FAILED `make slot-tier`"]
    assert rb.verify(ROOT, "w10", runner=lambda cmd, repo: 0, out=said.append) == rb.OK
