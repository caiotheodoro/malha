"""D127: a skip count in a receipt is read through declared causes, not compared as a number.

The first block holds the declaration against tests/ itself. The second holds the committed
reconciliation of the archived receipts against a rebuild. The third feeds the reconciler
receipts that must not pass."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("skip_reconciliation", ROOT / "scripts/skip_reconciliation.py")
S = importlib.util.module_from_spec(_spec)
sys.modules["skip_reconciliation"] = S
_spec.loader.exec_module(S)

RECORD_TEST = "tests.test_fresh_clone_receipt::test_committed_record_matches_the_committed_local_receipt"
RECORD_REASON = "no fresh-clone record is committed"
CLOSURE_TEST = "tests.test_prereg_v3_closure::test_dropping_a_finding_is_caught_when_the_file_is_resolvable"


# ------------------------------------------------------------------ the declaration
def test_every_skip_site_under_tests_is_declared_with_a_cause_and_no_declared_site_is_gone():
    assert S.site_problems() == []


def test_every_cause_has_a_known_axis_and_only_the_content_axis_is_fixed_by_the_hash():
    assert {c["axis"] for c in S.CAUSES.values()} <= set(S.AXES)
    assert [a for a, (_, may) in S.AXES.items() if not may] == ["content"]
    assert {s[3] for s in S.SITES} == set(S.CAUSES)        # no cause without a site


def test_the_scan_finds_each_way_of_not_running_a_test(tmp_path):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_x.py").write_text(
        "import pytest, unittest\n"
        "needs = pytest.mark.skipif(True, reason='no tool')\n"
        "@pytest.mark.skipif(1 > 0, reason='decorated')\n"
        "def test_a():\n"
        "    pytest.skip(f'commit {1} is absent')\n"
        "@pytest.fixture\n"
        "def fx():\n"
        "    def inner():\n"
        "        pytest.importorskip('nothing')\n"
        "    pytest.xfail('known')\n"
        "@pytest.mark.skip\n"
        "def test_b(): pass\n"
        "@pytest.mark.skip(reason='never')\n"
        "def test_c(): pass\n"
        "@unittest.skipIf(True, 'old style')\n"
        "def test_d(): pass\n")
    got = {(s["scope"], s["kind"], s["reason"]) for s in S.scan_sites(tmp_path)}
    assert got == {("needs", "skipif", "no tool"), ("test_a", "skipif", "decorated"),
                   ("test_a", "skip", "commit * is absent"), ("inner", "importorskip", "*"),
                   ("fx", "xfail", "known"), ("test_b", "mark.skip", "*"),
                   ("test_c", "mark.skip", "never"), ("test_d", "unittest.skipIf", "old style")}
    bad = S.site_problems(tmp_path)
    assert any("test_x.py" in b and "declare the cause" in b for b in bad)
    assert any("does not find" in b for b in bad)          # the real sites are not in this tree


def test_a_bare_skip_mark_is_a_site_too(tmp_path):
    """`@pytest.mark.skip` without a call is an attribute, not a call: it must still be seen."""
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_y.py").write_text(
        "import pytest\n"
        "@pytest.mark.skip\n"
        "def test_b(): pass\n"
        "@pytest.mark.xfail\n"
        "def test_e(): pass\n")
    assert {(s["scope"], s["kind"]) for s in S.scan_sites(tmp_path)} == {("test_b", "mark.skip"),
                                                                        ("test_e", "mark.xfail")}


@pytest.mark.parametrize(("source", "kind", "reason"), [
    ("import pytest as pt\ndef test_x():\n    pt.skip('hidden module alias')\n",
     "skip", "hidden module alias"),
    ("from pytest import skip\ndef test_x():\n    skip('hidden direct import')\n",
     "skip", "hidden direct import"),
    ("import pytest\nskip_it = pytest.skip\ndef test_x():\n    skip_it('hidden assignment alias')\n",
     "skip", "hidden assignment alias"),
    ("import pytest\ndef test_x():\n    getattr(pytest, 'skip')('hidden literal getattr')\n",
     "skip", "hidden literal getattr"),
    ("import pytest as pt\n" + "@" + "pt.mark.skip\ndef test_x(): pass\n",
     "mark.skip", "*"),
    ("import unittest as ut\n" + "@" + "ut.skipIf(True, 'hidden unittest alias')\ndef test_x(): pass\n",
     "unittest.skipIf", "hidden unittest alias"),
])
def test_a_hidden_undeclared_skip_mutation_is_seen_and_refused(tmp_path, monkeypatch, source, kind, reason):
    """The declaration scan is static, but the ordinary ways of renaming pytest's skip
    machinery must not make an undeclared skip invisible to it."""
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_hidden.py").write_text(source)
    monkeypatch.setattr(S, "SITES", ())
    found = S.scan_sites(tmp_path)
    assert len(found) == 1
    assert (found[0]["kind"], found[0]["reason"], found[0]["scope"]) == (kind, reason, "test_x")
    bad = S.site_problems(tmp_path)
    assert len(bad) == 1 and "test_hidden.py" in bad[0] and "not in SITES" in bad[0]


def test_a_hidden_duplicate_of_a_declared_skip_is_not_absorbed(tmp_path, monkeypatch):
    """A second call with the same scope and reason is not the declared site: collapsing the
    scan to a set would hide exactly that mutation."""
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_hidden.py").write_text(
        "import pytest\n"
        "def test_x():\n"
        "    if len([]) == 0:\n"
        "        pytest.skip('same declared words')\n"
        "    if len(()) == 0:\n"
        "        pytest.skip('same declared words')\n")
    monkeypatch.setattr(S, "SITES", (
        ("tests/test_hidden.py", "test_x", "same declared words", "history_absent"),))
    found = S.scan_sites(tmp_path)
    assert len(found) == 2
    bad = S.site_problems(tmp_path)
    assert len(bad) == 1 and "hidden duplicate" in bad[0] and "test_hidden.py" in bad[0]


def test_simple_alias_chains_and_module_marks_keep_their_skip_semantics(tmp_path):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_alias.py").write_text(
        "import pytest as pt\n"
        "import unittest as ut\n"
        "from pytest import importorskip as ios\n"
        "from pytest import mark\n"
        "pytestmark = [pt.mark.skipif(True, reason='renamed module mark')]\n"
        "skipper = pt.skip\n"
        "getter = getattr(pt, 'skip')\n"
        "def test_direct():\n"
        "    skipper('renamed call')\n"
        "def test_getattr():\n"
        "    getter('renamed getattr')\n"
        "def test_imported():\n"
        "    ios('not_a_module', reason='renamed importorskip')\n"
        "@" "mark.skip(reason='renamed mark')\n"
        "def test_mark(): pass\n"
        "@" "ut.skipIf(True, 'renamed unittest')\n"
        "def test_ut(): pass\n")
    got = {(s["scope"], s["kind"], s["reason"]) for s in S.scan_sites(tmp_path)}
    assert got == {("pytestmark", "skipif", "renamed module mark"),
                   ("test_direct", "skip", "renamed call"),
                   ("test_getattr", "skip", "renamed getattr"),
                   ("test_imported", "importorskip", "renamed importorskip"),
                   ("test_mark", "mark.skip", "renamed mark"),
                   ("test_ut", "unittest.skipIf", "renamed unittest")}


def test_a_receipt_skip_is_filed_by_its_file_and_reason_or_not_at_all():
    c = S.classify(RECORD_TEST, RECORD_REASON)
    assert (c["cause"], c["axis"]) == ("fresh_clone_record_absent", "ci_layer")
    c = S.classify("tests.test_hf_artifacts::test_x[a-b]", "commit 0123456789ab is not in this clone (shallow?)")
    assert (c["cause"], c["axis"]) == ("history_absent", "clone")
    assert S.classify(RECORD_TEST, "some other reason")["cause"] is None
    assert S.classify("tests.test_nowhere::test_x", RECORD_REASON)["cause"] is None
    assert S.classify(RECORD_TEST, RECORD_REASON + " and more")["cause"] is None   # whole reason, not a prefix


# ------------------------------------------------------------------ the committed files
@pytest.fixture(scope="module")
def committed():
    f = ROOT / S.OUT_JSON
    assert f.is_file(), f"{S.OUT_JSON} is missing: run `make skip-reconcile`"
    idx = json.loads(f.read_text())
    if not all(S.has_commit(c) for c in idx["commits_needed"]):
        pytest.skip("a commit the reconciliation names is not in this clone")
    return idx


def test_the_committed_reconciliation_is_the_rendering_and_has_no_problem(committed):
    idx = S.build()
    assert idx["problems"] == []
    for rel, text in S.outputs(idx).items():
        assert (ROOT / rel).read_text() == text, f"{rel}: run `make skip-reconcile`"
    assert committed == json.loads(S.dumps(idx))


def test_the_gate_holds_here_slot_included(committed):
    assert S.check() == []


def test_the_reconciliation_reads_only_the_archive(committed):
    files = [r["file"] for r in committed["receipts"]]
    assert files and all(f.count("/") >= 3 for f in files)             # results/ci/<wave>/...
    assert not {f"{S.CI_DIR}/{n}" for n in S.RECEIPT_NAMES} & set(files)
    text = (ROOT / S.OUT_JSON).read_text() + (ROOT / S.OUT_MD).read_text()
    assert str(Path.home()) not in text and "/tmp/" not in text


def test_wave_5_local_and_hosted_differ_for_two_causes_on_two_axes_and_git_agrees(committed):
    """Residual 5 of the wave-5 report. The counts are read from the receipts; what is
    held here is the structure: which test, which axis, and that git agrees with each row."""
    g = next(g for g in committed["groups"]
             if any(r["file"] == "results/ci/w5/validation_receipt.json" for r in g["receipts"]))
    assert g["skip_counts_differ"] and g["every_difference_explained"]
    assert g["skips_the_content_decides_are_equal"]
    d = {x["test"]: x for x in g["differences"]}
    assert set(d) == {RECORD_TEST, CLOSURE_TEST}
    assert (d[RECORD_TEST]["cause"], d[RECORD_TEST]["axis"]) == ("fresh_clone_record_absent", "ci_layer")
    assert (d[CLOSURE_TEST]["cause"], d[CLOSURE_TEST]["axis"]) == ("closure_object_not_fetched", "clone")
    assert all(p["evidence"]["agrees"] is True for x in d.values() for p in x["receipts"])
    rows = {r["file"]: r for r in g["receipts"]}
    local = rows["results/ci/w5/validation_receipt.json"]
    hosted = rows["results/ci/w5/github_actions_full_receipt.json"]
    final = rows["results/ci/w5/final_push/github_actions_full_receipt.json"]
    assert local["commit"] == hosted["commit"] != final["commit"]
    # same commit, two clones: the whole difference is on the clone axis
    assert local["n_skipped"] - hosted["n_skipped"] == local["skipped_by_axis"]["clone"] == 1
    assert local["skipped_by_axis"]["ci_layer"] == hosted["skipped_by_axis"]["ci_layer"]
    # same runner, two commits with one content hash: the whole difference is under results/ci/
    assert hosted["n_skipped"] - final["n_skipped"] == hosted["skipped_by_axis"]["ci_layer"] == 1
    assert [p["skipped"] for p in d[CLOSURE_TEST]["receipts"] if p["receipt"] == local["file"]] == [True]
    assert all(r["collected"] == r["passed"] + r["n_skipped"] for r in g["receipts"])


# ------------------------------------------------------------------ what must not pass
def _receipt(file, skipped, content="c" * 64, commit=None, runner="github-actions"):
    sk = [{"test": t, "reason": r, **S.classify(t, r)} for t, r in skipped]
    return {"file": file, "sha256": "", "runner": runner, "tier": "full", "commit": commit,
            "content_tree_sha256": content, "frozen_base_commit": None, "tests_recorded": True,
            "collected": 10, "passed": 10 - len(sk), "not_passed": 0, "n_skipped": len(sk), "skipped": sk,
            "clone": {"profile": "hosted", "workflow_read": False}}


WRITERS = ("tests.test_v22_table_writers::test_committed_writers_report_is_about_this_rebuild_script_and_is_clean",
           "results/v22/WRITERS.json is not committed: run `make writers-audit` (D106)")


def test_an_undeclared_skip_in_a_receipt_is_a_problem():
    rec = S.reconcile([_receipt("a.json", [("tests.test_new::test_x", "because")])])
    assert len(rec["problems"]) == 1 and "no declared site" in rec["problems"][0]


def test_a_difference_the_content_decides_is_never_explained():
    assert S.classify(*WRITERS)["axis"] == "content"
    rec = S.reconcile([_receipt("a.json", [WRITERS]), _receipt("b.json", [])])
    assert [d["verdict"] for d in rec["groups"][0]["differences"]] == ["unexplained"]
    assert not rec["groups"][0]["skips_the_content_decides_are_equal"]
    assert rec["problems"]
    # under two content hashes the same pair is no difference at all
    rec = S.reconcile([_receipt("a.json", [WRITERS]), _receipt("b.json", [], content="d" * 64)])
    assert rec["problems"] == [] and all(g["differences"] == [] for g in rec["groups"])


def test_a_difference_on_another_axis_is_explained_but_not_claimed_as_checked_without_the_commit():
    rec = S.reconcile([_receipt("a.json", [(RECORD_TEST, RECORD_REASON)]), _receipt("b.json", [])])
    (d,) = rec["groups"][0]["differences"]
    assert d["verdict"] == "explained_by_declared_cause" and rec["problems"] == []
    assert all(p["evidence"]["agrees"] is None for p in d["receipts"])


def test_a_receipt_that_git_contradicts_is_a_problem(committed):
    """A receipt that says the record test skipped at a commit whose tree holds the record."""
    with_record = next(r["commit"] for r in committed["receipts"] if "final_push" in r["file"])
    without = next(r["commit"] for r in committed["receipts"]
                   if r["file"] == "results/ci/w5/validation_receipt.json")
    rec = S.reconcile([_receipt("a.json", [(RECORD_TEST, RECORD_REASON)], commit=with_record),
                       _receipt("b.json", [], commit=with_record)])
    assert [d["verdict"] for d in rec["groups"][0]["differences"]] == ["contradicted"]
    assert any("a.json" in p for p in rec["problems"])
    rec = S.reconcile([_receipt("a.json", [(RECORD_TEST, RECORD_REASON)], commit=without),
                       _receipt("b.json", [], commit=with_record)])
    assert [d["verdict"] for d in rec["groups"][0]["differences"]] == ["explained_and_every_receipt_agrees_with_git"]


def test_a_local_receipt_without_its_fresh_clone_record_is_not_given_the_fresh_clone_reading(tmp_path):
    src = ROOT / "results/ci/w5/validation_receipt.json"
    (tmp_path / src.name).write_bytes(src.read_bytes())
    alone = S.load_receipt(tmp_path / src.name)
    assert alone["clone"] == {"profile": "local_unrecorded_clone"}
    (tmp_path / S.FRESH_RECORD).write_text(json.dumps({"receipt_sha256": "0" * 64, "clone": {"method": "x"}}))
    assert S.load_receipt(tmp_path / src.name)["clone"]["profile"] == "local_unrecorded_clone"
    assert S.load_receipt(src)["clone"]["profile"] == "local_fresh_clone"


def test_a_stale_or_missing_rendering_fails_the_check(committed, monkeypatch):
    real = S.outputs
    monkeypatch.setattr(S, "outputs", lambda idx: {k: v + "x" for k, v in real(idx).items()})
    bad = S.check()
    assert len(bad) == 2 and all("make skip-reconcile" in b for b in bad)
    monkeypatch.setattr(S, "outputs", lambda idx: {"results/ci/NOT_THERE.json": ""})
    assert any("missing" in b for b in S.check())
