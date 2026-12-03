"""D158: a declared skip site is followed to the tests it can stop, and the kinds of clone
that skip different tests are built and asked (scripts/skip_profile.py).

The first block holds the reach on generated source. The second builds a small repository
with the shape that matters (a file only another branch holds), makes the three kinds of
clone from it and runs a real pytest in each. The third holds the committed records by
structure and by the gate, never by a count. No model call, no credential, no network."""
from __future__ import annotations

import copy
import importlib.util
import json
import random
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("skip_profile_under_test", ROOT / "scripts/skip_profile.py")
P = importlib.util.module_from_spec(_spec)
sys.modules["skip_profile_under_test"] = P
_spec.loader.exec_module(P)
S = P.S

SOURCE = '''
import pytest
HAVE = True
needs = pytest.mark.skipif(not HAVE, reason="no tool")
alias = needs

@pytest.fixture
def base():
    pytest.skip("base absent")

@pytest.fixture
def built(base):
    return 1

def helper():
    def inner():
        pytest.skip("inner")
    inner()

def test_direct():
    pytest.skip("here")

def test_fixture(built):
    pass

@alias
def test_marked():
    pass

def test_helper():
    helper()

def test_free():
    pass

class TestBox:
    def test_inside(self):
        pass
'''


# ------------------------------------------------------------------ reach
def test_a_site_is_followed_through_fixtures_markers_helpers_and_nested_functions():
    m = P.reach_in_source(SOURCE)
    assert P.reach_of(m, "test_direct") == ["test_direct"]
    assert P.reach_of(m, "base") == ["test_fixture"]            # through `built`
    assert P.reach_of(m, "built") == ["test_fixture"]
    assert P.reach_of(m, "needs") == ["test_marked"]            # through `alias`
    assert P.reach_of(m, "inner") == ["test_helper"]            # nested: its module-level owner
    assert P.reach_of(m, "nothing_by_that_name") == []
    assert P.reach_of(m, "HAVE") == ["test_marked"]             # through `needs`
    assert all("test_free" not in P.reach_of(m, s) for s in ("base", "needs", "inner", "HAVE", "helper"))
    assert m["tests_in_classes"] == ["TestBox::test_inside"]    # listed, not modelled


def test_pytestmark_and_autouse_fixtures_reach_every_test():
    m = P.reach_in_source("import pytest\npytestmark = pytest.mark.skipif(True, reason='x')\n"
                          "@pytest.fixture(autouse=True)\ndef env():\n    pytest.skip('y')\n"
                          "def test_a(): pass\ndef test_b(): pass\n")
    assert P.reach_of(m, "pytestmark") == ["test_a", "test_b"]
    assert P.reach_of(m, "env") == ["test_a", "test_b"]


def test_generated_chains_reach_exactly_the_tests_that_depend_on_the_site():
    rng = random.Random(155)
    for _ in range(200):
        n_fx, n_t = rng.randint(1, 5), rng.randint(1, 6)
        # fixture i may take one earlier fixture; test j may take one fixture
        parent = {i: rng.choice([None, *range(i)]) for i in range(n_fx)}
        takes = {j: rng.choice([None, *range(n_fx)]) for j in range(n_t)}
        src = "import pytest\n"
        for i in range(n_fx):
            arg = f"fx{parent[i]}" if parent[i] is not None else ""
            src += f"@pytest.fixture\ndef fx{i}({arg}):\n    return 1\n"
        for j in range(n_t):
            arg = f"fx{takes[j]}" if takes[j] is not None else ""
            src += f"def test_{j}({arg}):\n    pass\n"
        m = P.reach_in_source(src)

        def chain(i, parent=parent):
            out = set()
            while i is not None:
                out.add(i)
                i = parent[i]
            return out
        for i in range(n_fx):
            want = sorted(f"test_{j}" for j in range(n_t) if i in chain(takes[j]))
            assert P.reach_of(m, f"fx{i}") == want, src


def test_every_declared_site_reaches_a_test_and_a_dead_declaration_is_caught(tmp_path):
    assert P.reach_problems() == []
    (tmp_path / "tests").mkdir()
    file, _scope, reason, cause = S.SITES[0]
    (tmp_path / file).write_text("def test_other():\n    pass\n")
    got = P.site_reach(None, tmp_path, sites=[(file, "gone", reason, cause)])
    assert got[0]["file_present"] and got[0]["tests"] == []


def _receipt(test: str, reason: str, commit: str) -> dict:
    return {"file": "r.json", "commit": commit, "tests_recorded": True,
            "skipped": [{"test": test, "reason": reason, **S.classify(test, reason)}]}


def test_a_recorded_skip_must_be_a_test_its_site_reaches():
    head = P.git("rev-parse", "HEAD")
    file, scope, reason, _ = next(s for s in S.SITES if s[1] == "rebuilt")
    module = file[:-3].replace("/", ".")
    reached = P.reach_of(P.reach_in_source((ROOT / file).read_text()), scope)
    model = P.reach_in_source((ROOT / file).read_text())
    outside = sorted(set(model["tests"]) - set(reached))
    assert reached and outside
    bad, st = P.receipt_reach_problems([_receipt(f"{module}::{reached[0]}", reason, head)])
    assert bad == [] and st == {"skips": 1, "reached": 1, "commit_not_here": 0}
    # the same file and the same reason text, on a test the fixture does not serve: D127's
    # match by file and reason accepts it, the reach does not
    assert S.classify(f"{module}::{outside[0]}", reason)["cause"] == "closure_object_not_fetched"
    bad, st = P.receipt_reach_problems([_receipt(f"{module}::{outside[0]}", reason, head)])
    assert len(bad) == 1 and outside[0] in bad[0] and st["reached"] == 0
    # a parametrized id is read by its function
    assert P.receipt_reach_problems([_receipt(f"{module}::{reached[0]}[case-1]", reason, head)])[0] == []
    # a commit that is not here is not decided, and is counted
    bad, st = P.receipt_reach_problems([_receipt(f"{module}::{outside[0]}", reason, "0" * 40)])
    assert bad == [] and st["commit_not_here"] == 1


# ------------------------------------------------------------------ three clones of a small repository
TEST_FILE = '''
import json, subprocess
from pathlib import Path
import pytest
ROOT = Path(__file__).resolve().parents[1]
BLOB = json.loads((ROOT / "need.json").read_text())["blob"]

def test_needs_the_side_file():
    if subprocess.run(["git", "-C", str(ROOT), "cat-file", "-e", BLOB]).returncode != 0:
        pytest.skip("the side branch is not fetched here")
    assert True

def test_always():
    assert True
'''
REASON = "the side branch is not fetched here"


def _g(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(cwd), "-c", "user.name=t", "-c", "user.email=t" + "@example.invalid",
                           "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false", *args],
                          capture_output=True, text=True, check=True).stdout.strip()


@pytest.fixture(scope="module")
def small(tmp_path_factory):
    """`upstream.git` with main (base, then head) and a side branch from base holding one
    file main never had; `work`, a clone of it, is the repository the replay is run from."""
    top = tmp_path_factory.mktemp("small")
    seed = top / "seed"
    seed.mkdir()
    _g(seed, "init", "-q", "-b", "main")
    (seed / "src").mkdir()
    (seed / "src" / "keep.txt").write_text("x\n")
    _g(seed, "add", "-A")
    _g(seed, "commit", "-q", "-m", "base")
    base = _g(seed, "rev-parse", "HEAD")
    _g(seed, "tag", "-a", "t1", "-m", "t1")
    _g(seed, "checkout", "-q", "-b", "side")
    (seed / "only_on_side.txt").write_text("held by the side branch only\n")
    _g(seed, "add", "-A")
    _g(seed, "commit", "-q", "-m", "side")
    blob = _g(seed, "rev-parse", "HEAD:only_on_side.txt")
    _g(seed, "checkout", "-q", "main")
    (seed / "tests").mkdir()
    (seed / "tests" / "test_side.py").write_text(TEST_FILE)
    (seed / "need.json").write_text(json.dumps({"blob": blob}))
    _g(seed, "add", "-A")
    _g(seed, "commit", "-q", "-m", "head")
    head = _g(seed, "rev-parse", "HEAD")
    upstream = top / "upstream.git"
    subprocess.run(["git", "clone", "-q", "--bare", str(seed), str(upstream)], check=True, capture_output=True)
    work = top / "work"
    subprocess.run(["git", "clone", "-q", str(upstream), str(work)], check=True, capture_output=True)
    return {"top": top, "work": work, "head": head, "base": base, "blob": blob}


@pytest.fixture(scope="module")
def clones(small):
    standin = small["top"] / "remote.git"
    P.build_remote(standin, small["work"])
    out = {}
    for name in P.PROFILES:
        clone = small["top"] / name / "repo"
        clone.parent.mkdir()
        P.make_profile(name, clone, standin, small["head"], small["base"])
        out[name] = clone
    return out


def test_the_stand_in_remote_has_the_branches_of_the_last_fetch_and_the_tags(small):
    view = P.remote_view(small["work"])
    assert sorted(view["heads"]) == ["main", "side"] and list(view["tags"]) == ["t1"]
    assert view["tags"]["t1"] == small["base"]          # peeled to the commit
    assert view["heads"]["main"] == small["head"]


def test_the_side_file_is_absent_from_the_commit_base_tags_clone_and_present_in_the_other_two(small, clones):
    held = {n: P.git_rc("cat-file", "-e", small["blob"], cwd=c) == 0 for n, c in clones.items()}
    assert held == {"commit_base_tags": False, "hosted_checkout": True, "plain_clone": True}
    for c in clones.values():
        assert P.git("rev-parse", "HEAD", cwd=c) == small["head"]
        assert P.git("status", "--porcelain", cwd=c) == ""
        assert P.git("rev-parse", "--is-shallow-repository", cwd=c) == "false"
        assert P.git("tag", "--list", cwd=c) == "t1"


def test_ancestry_predicts_what_the_object_store_holds(small, clones):
    view = P.remote_view(small["work"])
    side = view["heads"]["side"]
    for name, clone in clones.items():
        tips = P.profile_tips(name, small["head"], small["base"], view)
        anc = set(P.git("rev-list", *tips, cwd=small["work"]).split())
        assert (side in anc) == P.has_commit(side, clone)
        assert (side in anc) == (name != "commit_base_tags")


def test_a_real_pytest_in_each_clone_skips_exactly_where_the_file_is_absent(small, clones, tmp_path):
    ids = ["tests/test_side.py::test_needs_the_side_file", "tests/test_side.py::test_always"]
    got = {}
    for name, clone in clones.items():
        tmp = tmp_path / name
        tmp.mkdir()
        t = P.run_tests(clone, ids, sys.executable, tmp)
        assert t["exit_code"] == 0 and t["collected"] == 2 and not t["failed"] and not t["errors"]
        assert t["clean_after_tests"]
        got[name] = t["skipped"]
    assert got["hosted_checkout"] == [] and got["plain_clone"] == []
    assert got["commit_base_tags"] == [{"test": "tests.test_side::test_needs_the_side_file", "reason": REASON}]


# ------------------------------------------------------------------ the committed records
RECORDS = [json.loads(p.read_text()) for p in P.record_paths()]


def test_the_gate_holds_here():
    bad, st = P.check()
    assert bad == []
    assert st["records"] == len(RECORDS) >= 1
    assert st["reached"] + st["commit_not_here"] == st["skips"]      # every declared skip is decided or counted


def test_each_record_is_three_complete_clones_and_names_no_machine_path():
    for rec in RECORDS:
        assert set(rec["profiles"]) == set(P.PROFILES)
        for p in rec["profiles"].values():
            assert p["made"] and p["tests"]["junit_written"]
            assert p["tests"]["collected"] == len(rec["selected_tests"])
        text = json.dumps(rec)
        assert "/home/" not in text and "/tmp/" not in text and "@" not in text


def test_a_profile_skips_for_the_closure_exactly_when_its_object_store_lacks_the_files():
    for rec in RECORDS:
        for name, p in rec["profiles"].items():
            absent = p["probe"]["closure_files_in_object_store"] < p["probe"]["closure_files_needed"]
            by_cause = {S.classify(s["test"], s["reason"])["cause"] for s in p["tests"]["skipped"]}
            assert ("closure_object_not_fetched" in by_cause) == absent
            assert rec["prediction"][name]["closure_object_not_fetched"] == absent


def test_the_receipts_of_a_replayed_commit_skip_what_their_profile_skips():
    receipts = P.all_receipts()
    for rec in RECORDS:
        rs = P.receipts_of(rec, receipts)
        kinds = {r["clone"]["profile"] for r in rs}
        # the record was made to explain a local receipt against hosted ones
        assert {"local_fresh_clone", "hosted"} <= kinds
        sel = set(rec["selected_tests"])
        for r in rs:
            ours = rec["profiles"][P.RECEIPT_PROFILE[r["clone"]["profile"]]]["tests"]["skipped"]
            theirs = [s for s in r["skipped"] if s["test"] in sel]
            assert [(s["test"], s["reason"]) for s in theirs] == [(s["test"], s["reason"]) for s in ours]
            assert len(theirs) == r["n_skipped"]         # no skip of that receipt is left outside the replay
        # the clone with no receipt behaves as the hosted checkout does
        assert rec["profiles"]["plain_clone"]["tests"]["skipped"] == rec["profiles"]["hosted_checkout"]["tests"]["skipped"]


def _problems(rec: dict) -> list[str]:
    return P.record_problems(rec, P.all_receipts(), recompute=False)


@pytest.mark.parametrize("attack", ["drop_a_skip", "add_a_skip", "flip_the_probe", "flip_the_prediction",
                                    "a_failure", "another_reason", "drop_a_selected_test", "shallow"])
def test_an_altered_record_is_refused(attack):
    rec = copy.deepcopy(RECORDS[0])
    assert _problems(rec) == []
    local, hosted = rec["profiles"]["commit_base_tags"], rec["profiles"]["hosted_checkout"]
    if attack == "drop_a_skip":
        s = local["tests"]["skipped"].pop()
        local["tests"]["passed"] += 1
        assert s
    elif attack == "add_a_skip":
        s = local["tests"]["skipped"][0]
        hosted["tests"]["skipped"].append(dict(s))
        hosted["tests"]["passed"] -= 1
    elif attack == "flip_the_probe":
        local["probe"]["closure_files_in_object_store"] = local["probe"]["closure_files_needed"]
    elif attack == "flip_the_prediction":
        rec["prediction"]["hosted_checkout"]["closure_object_not_fetched"] = True
    elif attack == "a_failure":
        hosted["tests"]["failed"].append(rec["selected_tests"][0])
        hosted["tests"]["passed"] -= 1
    elif attack == "another_reason":
        local["tests"]["skipped"][0]["reason"] = "needs git and a clone"
    elif attack == "drop_a_selected_test":
        rec["selected_tests"].pop()
    elif attack == "shallow":
        rec["profiles"]["plain_clone"]["probe"]["shallow"] = True
    assert _problems(rec) != []


def test_the_rendering_is_generated_and_types_no_figure():
    text = (ROOT / P.RENDERING).read_text()
    assert text == P.render(RECORDS, P.rendered_receipts())
    assert "NO |" not in text


# ------------------------------------------------------------------ the slot (D166)
# The wave-10 head was pushed with the rendering stale: it listed the receipts of the top-level
# slot, and the closing order replaced them after the receipts of that head were written. These
# tests move the slot the way the order does, in a copy of results/ci/, and hold the file still.
CI_DIR = S.CI_DIR
SLOT_STALE = "not the rendering of the records and the archived receipts"


def _ci_copy(tmp_path: Path) -> Path:
    """A root holding a copy of results/ci/ and nothing else. It is not a git repository, so
    the gate there decides what the files decide and counts the rest as not decidable."""
    import shutil
    shutil.copytree(ROOT / CI_DIR, tmp_path / CI_DIR)
    return tmp_path


def _archive_of(rec: dict) -> Path:
    """The archive directory that holds the receipts run on the record's commit."""
    dirs = {(ROOT / r["file"]).parent for r in P.rendered_receipts() if r["commit"] == rec["commit"]}
    assert len(dirs) == 1
    return dirs.pop()


def _slot_as_before_the_walk(root: Path, rec: dict) -> None:
    """The slot holds byte copies of the archived receipts of the replayed commit: what the
    tree held when the record was made, before a closing order ran."""
    for name in (*S.RECEIPT_NAMES, S.FRESH_RECORD):
        (root / CI_DIR / name).write_bytes((_archive_of(rec) / name).read_bytes())


def _slot_stale_lines(root: Path) -> list[str]:
    return [b for b in P.check(root)[0] if SLOT_STALE in b]


def test_the_rendering_lists_no_receipt_of_the_slot():
    slot = {r["file"] for r in (S.load_receipt(p) for p in S.slot_receipts())}
    listed = {r["file"] for r in P.rendered_receipts()}
    assert slot and listed and not slot & listed
    assert all(f.count("/") >= 3 for f in listed)                   # results/ci/<wave>/...
    assert {r["file"] for r in P.all_receipts()} == slot | listed    # the gate reads both
    text = (ROOT / P.RENDERING).read_text()
    for f in slot:
        assert f"`{f}`" not in text
    assert P.SLOT_DECISION in text


def test_the_committed_rendering_holds_before_and_after_the_closing_order_moves_the_slot(tmp_path):
    root, rec = _ci_copy(tmp_path), RECORDS[0]
    committed = (ROOT / P.RENDERING).read_bytes()
    # after the order: the slot of this tree, whatever it is about
    assert P.check(root)[0] == []
    # before the order: the slot is the replayed commit's receipts
    _slot_as_before_the_walk(root, rec)
    slot_then = [r for r in P.all_receipts(root) if r["file"].count("/") == 2]
    assert slot_then and all(r["commit"] == rec["commit"] for r in slot_then)
    assert P.check(root)[0] == []
    # no slot at all
    for name in S.RECEIPT_NAMES:
        (root / CI_DIR / name).unlink()
    assert _slot_stale_lines(root) == []
    assert (root / P.RENDERING).read_bytes() == committed          # the same bytes in all three


def test_a_rendering_that_lists_the_slot_is_refused_whatever_the_slot_holds(tmp_path):
    """The negative control: the file as it was first written, which is what went stale."""
    root, rec = _ci_copy(tmp_path), RECORDS[0]
    _slot_as_before_the_walk(root, rec)
    with_slot = P.render(RECORDS, P.all_receipts(root))
    assert with_slot != P.render(RECORDS, P.rendered_receipts(root))
    slot_rows = [ln for ln in with_slot.splitlines()
                 if any(ln.startswith(f"| `{CI_DIR}/{n}`") for n in S.RECEIPT_NAMES)]
    assert len(slot_rows) == len(S.RECEIPT_NAMES)
    (root / P.RENDERING).write_text(with_slot)
    assert len(_slot_stale_lines(root)) == 1                        # with the slot it was rendered from
    # the closing order replaces the slot: the rows are now of no receipt, and it is refused still
    for name in (*S.RECEIPT_NAMES, S.FRESH_RECORD):
        (root / CI_DIR / name).write_bytes((ROOT / CI_DIR / name).read_bytes())
    assert len(_slot_stale_lines(root)) == 1
    # rendered again, the head passes, and the file is the committed one
    P.write_rendering(root)
    assert P.check(root)[0] == []
    assert (root / P.RENDERING).read_bytes() == (ROOT / P.RENDERING).read_bytes()


@pytest.mark.parametrize("attack", ["drop_a_row", "add_a_slot_row", "drop_the_slot_sentence", "empty", "absent"])
def test_a_stale_rendering_is_refused_and_rendering_it_again_passes(tmp_path, attack):
    root = _ci_copy(tmp_path)
    f = root / P.RENDERING
    lines = f.read_text().splitlines(keepends=True)
    rows = [i for i, ln in enumerate(lines) if ln.startswith(f"| `{CI_DIR}/")]
    assert rows and P.check(root)[0] == []
    if attack == "drop_a_row":
        del lines[rows[0]]
    elif attack == "add_a_slot_row":
        archived = lines[rows[0]].split("`")[1]
        lines.insert(rows[0], lines[rows[0]].replace(archived, f"{CI_DIR}/{Path(archived).name}"))
    elif attack == "drop_the_slot_sentence":
        lines = [ln for ln in lines if not ln.startswith("- The top-level slot")]
    elif attack == "empty":
        lines = []
    if attack == "absent":
        f.unlink()
    else:
        f.write_text("".join(lines))
    assert len(_slot_stale_lines(root)) == 1
    P.write_rendering(root)
    assert P.check(root)[0] == []


def test_a_slot_receipt_of_a_replayed_commit_is_still_held_to_the_record(tmp_path):
    """Not listing the slot is not leaving it unread: a hosted receipt in the slot, run on the
    replayed commit, that records a skip its profile did not is refused, and the file is current."""
    root, rec = _ci_copy(tmp_path), RECORDS[0]
    _slot_as_before_the_walk(root, rec)
    assert P.check(root)[0] == []
    local = json.loads((root / CI_DIR / "validation_receipt.json").read_text())
    extra = next(s for s in local["steps"] if s.get("step") == "test")["tests"]["skipped"][0]
    f = root / CI_DIR / "github_actions_receipt.json"
    hosted = json.loads(f.read_text())
    next(s for s in hosted["steps"] if s.get("step") == "test")["tests"]["skipped"].append(extra)
    f.write_text(json.dumps(hosted))
    bad = P.check(root)[0]
    assert len(bad) == 1 and f"`{CI_DIR}/github_actions_receipt.json`" in bad[0] and SLOT_STALE not in bad[0]


def test_the_gates_of_a_closed_head_include_this_one_and_a_stale_rendering_refuses_the_head():
    spec = importlib.util.spec_from_file_location("closure_runbook_for_skip_profile",
                                                  ROOT / "results/ci/closure_runbook.py")
    rb = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rb)
    gate = ["make", "skip-profile-check"]
    assert gate in [list(c) for c in rb.VERIFY]
    ran, said = [], []
    assert rb.verify(ROOT, "w0", runner=lambda cmd, repo: ran.append(cmd) or 0, out=said.append) == rb.OK
    assert gate in ran and "FAILED" not in " ".join(said)
    said.clear()
    assert rb.verify(ROOT, "w0", runner=lambda cmd, repo: int(cmd == gate), out=said.append) == rb.REFUSED
    assert said == ["closure runbook: verify: FAILED `make skip-profile-check`"]


def _slot_names() -> set[str]:
    return {f"{S.CI_DIR}/{name}" for name in S.RECEIPT_NAMES}


def test_the_rendering_names_no_receipt_of_the_slot():
    """D175: the closing order rewrites the slot after the run its receipts record, so a
    committed file that lists the slot is stale at the head the order closes."""
    assert all(r["file"] not in _slot_names() for r in P.rendered_receipts())
    text = (ROOT / P.RENDERING).read_text()
    for name in _slot_names():
        assert f"`{name}`" not in text
    # the gate still holds a record against the slot: the slot is in what it reads
    assert {r["file"] for r in P.all_receipts()} >= {r["file"] for r in P.rendered_receipts()}


@pytest.mark.parametrize("slot", ["empty", "of_the_replayed_commit", "of_another_commit"])
def test_the_gate_does_not_move_with_what_the_slot_holds(slot, monkeypatch):
    """The three states a closing walk puts the slot in. `of_the_replayed_commit` is the
    state the rendering was first made in (wave-10 lane), `of_another_commit` the state
    after `commit_receipts` (the wave-10 final head, where the gate failed)."""
    rec = RECORDS[0]
    archived = [r for r in P.rendered_receipts() if r["commit"] == rec["commit"] and r["tests_recorded"]]
    assert archived
    names = sorted(_slot_names())
    fake = []
    if slot != "empty":
        for i, r in enumerate(archived[:len(names)]):
            c = copy.deepcopy(r)
            c["file"] = names[i]
            if slot == "of_another_commit":
                c["commit"] = "0" * 40
            fake.append(c)
        assert fake
    rendered = P.rendered_receipts()
    monkeypatch.setattr(P, "all_receipts", lambda root=ROOT: rendered + fake)
    bad, _ = P.check()
    assert bad == []
    # control: the rendering the wave-10 head carried (slot rows included) is refused as stale
    if slot == "of_the_replayed_commit":
        assert P.render(RECORDS, rendered + fake) != (ROOT / P.RENDERING).read_text()


def test_the_makefile_has_the_targets_and_the_script_changes_no_receipt():
    mk = (ROOT / "Makefile").read_text()
    for target in ("skip-profile-replay", "skip-profile-check", "skip-profile-reach", "skip-profile-render"):
        assert target in mk.split("\n\n")[0] and f"\n{target}:" in mk
    src = (ROOT / "scripts/skip_profile.py").read_text()
    assert src.count(".write_text(") == 3            # the record, the rendering, the pytest log of a scratch clone
    assert "requests" not in src and "urllib" not in src
