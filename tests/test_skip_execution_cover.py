"""D144: a skip that differs between receipts is explained by its cause (D127); a skip that
no receipt differs in was run by nobody. `execution_cover` says, per content hash, which
receipts ran each test some receipt skipped, and the gate fails on an archived test that
every receipt of its content skipped for a cause another clone or machine would not have.

The generated cases come from a seeded `random`. Receipts are built in memory; the last
block reads the committed receipts and holds structure only, never a count."""
from __future__ import annotations

import importlib.util
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("skip_reconciliation_cover",
                                               ROOT / "scripts/skip_reconciliation.py")
S = importlib.util.module_from_spec(_spec)
sys.modules["skip_reconciliation_cover"] = S
_spec.loader.exec_module(S)

RECORD = ("tests.test_fresh_clone_receipt::test_committed_record_matches_the_committed_local_receipt",
          "no fresh-clone record is committed")                                    # ci_layer
CLOSURE = ("tests.test_prereg_v3_closure::test_dropping_a_finding_is_caught_when_the_file_is_resolvable",
           "the public ref that holds the gate-refused files is not fetched here")  # clone
WRITERS = ("tests.test_v22_table_writers::test_committed_writers_report_is_about_this_rebuild_script_and_is_clean",
           "results/v22/WRITERS.json is not committed: run `make writers-audit` (D106)")  # content
UNDECLARED = ("tests.test_new::test_x", "because")
POOL = (RECORD, CLOSURE, WRITERS, UNDECLARED)


def _receipt(file, skipped, content="c" * 64, recorded=True):
    sk = [{"test": t, "reason": r, **S.classify(t, r)} for t, r in skipped]
    return {"file": file, "sha256": "", "runner": "github-actions", "tier": "full", "commit": None,
            "content_tree_sha256": content, "frozen_base_commit": None, "tests_recorded": recorded,
            "collected": 10, "passed": 10 - len(sk), "not_passed": 0, "n_skipped": len(sk),
            "skipped": sk, "clone": {"profile": "hosted", "workflow_read": False}}


def _random_receipts(rng: random.Random) -> list[dict]:
    return [_receipt(f"r{i}.json", rng.sample(POOL, rng.randint(0, len(POOL))),
                     content=rng.choice("cd") * 64)
            for i in range(rng.randint(1, 5))]


def test_the_pool_covers_each_kind_of_axis():
    assert [S.classify(*x)["axis"] for x in POOL] == ["ci_layer", "clone", "content", None]


def test_every_receipt_of_a_content_either_skipped_a_test_or_ran_it():
    rng = random.Random(1447)
    unexecuted = covered = 0
    for _ in range(300):
        receipts = _random_receipts(rng)
        by_content: dict[str, set] = {}
        for r in receipts:
            by_content.setdefault(r["content_tree_sha256"], set()).add(r["file"])
        cover = S.execution_cover(receipts)
        assert len({(c["content_tree_sha256"], c["test"]) for c in cover}) == len(cover)
        assert {(c["content_tree_sha256"], c["test"]) for c in cover} == {
            (r["content_tree_sha256"], s["test"]) for r in receipts for s in r["skipped"]}
        for c in cover:
            files = by_content[c["content_tree_sha256"]]
            assert set(c["skipped_in"]) | set(c["ran_in"]) == files
            assert not set(c["skipped_in"]) & set(c["ran_in"])
            assert c["receipts"] == len(files) and c["skipped_in"]
            assert c["unexecuted"] == (not c["ran_in"])
            unexecuted += c["unexecuted"]
            covered += not c["unexecuted"]
    assert unexecuted and covered


def test_the_cover_does_not_depend_on_the_order_of_the_receipts():
    rng = random.Random(1448)
    for _ in range(100):
        receipts = _random_receipts(rng)
        other = receipts[:]
        rng.shuffle(other)
        assert S.execution_cover(other) == S.execution_cover(receipts)
        assert S.cover_problems(other) == S.cover_problems(receipts)


def test_one_receipt_that_skips_nothing_covers_its_content_and_no_other():
    rng = random.Random(1449)
    for _ in range(100):
        receipts = _random_receipts(rng)
        full = _receipt("full.json", [], content="c" * 64)
        cover = S.execution_cover(receipts + [full])
        assert not [c for c in cover if c["content_tree_sha256"] == "c" * 64 and c["unexecuted"]]
        before = [c for c in S.execution_cover(receipts) if c["content_tree_sha256"] == "d" * 64]
        assert [c for c in cover if c["content_tree_sha256"] == "d" * 64] == before


def test_the_gate_names_a_test_nobody_ran_unless_the_content_decides_the_skip():
    both = [_receipt("local.json", [CLOSURE, WRITERS]), _receipt("hosted.json", [CLOSURE, WRITERS])]
    assert S.reconcile(both)["problems"] == []          # no difference: D127 alone sees nothing
    (p,) = S.cover_problems(both)
    assert CLOSURE[0] in p and "closure_object_not_fetched" in p and "no receipt ran it" in p
    # a skip the content decides is the same in every clone: reported, not a failure
    (w,) = [c for c in S.execution_cover(both) if c["test"] == WRITERS[0]]
    assert w["unexecuted"] and not w["avoidable"]
    # an undeclared skip is avoidable until a cause says otherwise
    assert len(S.cover_problems([_receipt("a.json", [UNDECLARED])])) == 1
    # the wave-8 shape: the local clone skips, a hosted job of the same content runs
    assert S.cover_problems([_receipt("local.json", [CLOSURE]), _receipt("hosted.json", [])]) == []
    # a receipt of other contents covers nothing here, and one without a test step neither
    assert S.cover_problems([_receipt("local.json", [CLOSURE]),
                             _receipt("hosted.json", [], content="d" * 64)])
    assert S.cover_problems([_receipt("local.json", [CLOSURE]),
                             _receipt("hosted.json", [], recorded=False)])


def test_the_archive_gate_carries_the_cover_and_the_slot_is_not_held_to_it(monkeypatch, tmp_path):
    fake = {"a.json": _receipt("a.json", [CLOSURE]), "b.json": _receipt("b.json", [CLOSURE])}
    monkeypatch.setattr(S, "load_receipt", lambda p, root=S.ROOT: fake[Path(p).name])
    monkeypatch.setattr(S, "archived_receipts", lambda root=S.ROOT: [Path("a.json"), Path("b.json")])
    assert any("no receipt ran it" in p for p in S.build()["problems"])
    monkeypatch.setattr(S, "archived_receipts", lambda root=S.ROOT: [])
    monkeypatch.setattr(S, "slot_receipts", lambda root=S.ROOT: [Path("a.json")])
    monkeypatch.setattr(S, "outputs", lambda idx: {})
    assert S.check() == []       # a local receipt alone in the slot: the hosted ones come later


# ------------------------------------------------------------------ the committed receipts
def test_no_archived_test_was_skipped_by_every_receipt_of_its_content_for_an_avoidable_cause():
    receipts = [S.load_receipt(p) for p in S.archived_receipts()]
    assert receipts
    assert S.cover_problems(receipts) == []
    for c in S.execution_cover(receipts):
        assert c["ran_in"] or not c["avoidable"], c


def test_where_the_slot_holds_a_local_and_a_hosted_receipt_of_one_content_the_hosted_ran_the_rest():
    """Verifier note 6 of wave 8: the local fresh clone skips tests the hosted jobs run. Held
    as structure, for whatever the slot holds: when a content has receipts of both runners,
    each test the local one skipped on an axis that may differ ran in a hosted one. Between
    the local and the hosted step of a closing order the slot has no such pair and nothing
    is asserted."""
    receipts = [S.load_receipt(p) for p in S.slot_receipts()]
    by_content: dict[str, list[dict]] = {}
    for r in receipts:
        if r["tests_recorded"]:
            by_content.setdefault(r["content_tree_sha256"], []).append(r)
    for rs in by_content.values():
        runners = {r["runner"] for r in rs}
        if not ({"local", "github-actions"} <= runners):
            continue
        hosted = {r["file"] for r in rs if r["runner"] == "github-actions"}
        for c in S.execution_cover(rs):
            if c["avoidable"]:
                assert set(c["ran_in"]) & hosted, c
