"""The owner's execution packet for the unpushed prereg-v3 tag (D180): the three records
read together, the decision matrix and the negative controls. No test makes, moves or
sends a tag, in the tree or in a scratch repository; the scratch copies are directories
with no git in them, and the owner decisions in them are fixtures that say so."""
from __future__ import annotations

import importlib.util
import json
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


K = _load("prereg_v3_owner_packet")
COMMITTED = json.loads((REPO / K.PACKET).read_text())
CELLS = {(c["owner_decision"], c["preflight"], c["remote_reading"]): c for c in COMMITTED["matrix"]["cells"]}


@pytest.fixture(scope="module")
def built() -> dict:
    return K.build(REPO)


def test_committed_packet_is_what_the_tree_gives(built):
    assert built == COMMITTED
    assert (REPO / K.DOC).read_text() == K.render(COMMITTED)
    assert K.packet_problems(COMMITTED, REPO) == []
    assert COMMITTED["verification_ok"] and COMMITTED["matrix"]["ok"] and COMMITTED["controls"]["ok"]


def test_no_decision_in_the_tree_means_no_push_and_no_command():
    st = COMMITTED["state"]
    assert (st["exit"] == 0) == (st["verdict"] == "push") == (st["permitted_command"] is not None)
    if not (REPO / K.O.DECISION).is_file():
        assert (st["verdict"], st["class"], st["exit"]) == ("no_push", "awaiting_owner_decision", 2)
        assert st["next_step"] == "owner_decision_on_file" and st["next_step_by"] == "owner"
        assert COMMITTED["manifest"][K.O.DECISION] is None


def test_matrix_covers_every_combination_and_one_cell_permits_a_push():
    assert len(CELLS) == len(K.DECISIONS) * len(K.PREFLIGHTS) * len(K.REMOTES) == COMMITTED["matrix"]["n_cells"]
    assert all(c["as_expected"] for c in CELLS.values())
    assert [k for k, c in CELLS.items() if c["exit"] == 0] == [("push", "go", "no_such_tag")]
    for k, c in CELLS.items():
        assert c["expected"] == K.expected(*k)
        assert c["certificate_prints_the_command"] == (c["certificate_verdict"] == "push")
        if k[2] == "another_object" or k[0] in ("template_not_completed", "names_another_object"):
            assert c["exit"] == 1, k
        if k[0] != "push":
            assert c["exit"] != 0 and not c["guard_lets_the_push_through"], k


def test_the_rule_is_written_without_the_records():
    assert K.expected("push", "go", "no_such_tag") == {
        "certificate_class": "push_permitted", "exit": 0, "guard_lets_the_push_through": True}
    assert K.expected("push", "go", "earlier_tag_moved")["exit"] == 1
    assert K.expected("push", "no_go", "no_such_tag")["exit"] == 2
    assert K.expected("none", "go", "no_such_tag")["exit"] == 1
    assert K.expected("decline", "no_go", "no_such_tag") == {
        "certificate_class": "declined_by_owner", "exit": 2, "guard_lets_the_push_through": False}
    assert K.expected("push", "go", "recorded_object")["certificate_class"] == "already_on_remote"


def test_every_negative_control_is_stopped_and_both_groups_are_there():
    ctl = COMMITTED["controls"]
    rows = ctl["on_the_records"] + ctl["by_stand_in"]
    assert ctl["baseline"]["exit"] == 0 and ctl["n"] == len(rows) == ctl["n_caught"]
    assert all(r["caught"] for r in rows)
    assert {r["group"] for r in rows} == {"moved_tag", "package_mismatch"}
    by = {r["id"]: r for r in ctl["on_the_records"]}
    assert by["prereg_v2_deleted"]["caught_by"] == ["packet"]
    assert by["prereg_v2_deleted"]["class"] == "registration_tag_moved"
    assert "certificate" in by["certificate_says_push_in_the_committed_tree"]["caught_by"]
    assert "package" in by["package_edited_not_rebuilt"]["caught_by"]
    assert by["recorded_object_already_there"]["exit"] == 2


def test_findings_are_counted_from_the_matrix_not_typed():
    f = {x["id"]: x for x in COMMITTED["findings"]}
    gap = [list(k) for k, c in CELLS.items() if c["guard_lets_the_push_through"] and c["exit"] != 0]
    assert f["the_guard_alone_is_not_the_gate"]["cells"] == gap
    cert = [list(k) for k, c in CELLS.items() if c["certificate_verdict"] == "push" and c["exit"] != 0]
    assert f["the_certificate_does_not_read_the_earlier_tags"]["cells"] == cert
    assert all(k[2] == "earlier_tag_moved" for k in map(tuple, cert))


def test_commands_are_quoted_from_the_pack_and_no_program_runs_them():
    pack = json.loads((REPO / K.E.PACK).read_text())
    cm = COMMITTED["commands"]
    assert cm["push"] == pack["push"]["command"] and cm["dry_run"] == pack["push"]["dry_run"]
    assert K.E.command_problems(cm["push"], pack["push"]["public_remote"]) == []
    hits = [h for h in K.E.scan_tree(REPO)["hits"] if h["file"].endswith("prereg_v3_owner_packet.py")]
    assert hits == []
    assert [s["id"] for s in COMMITTED["steps"]] == list(K.STEP_NOTES)
    assert [s["id"] for s in COMMITTED["steps"] if s["writes_to_remote"]] == ["tag_on_remote"]
    assert all(s["by"] == "owner" for s in COMMITTED["steps"] if s["writes_to_remote"])


def test_templates_are_not_decisions_and_fixtures_say_what_they_are():
    for t in COMMITTED["decision_templates"].values():
        assert t["decided_by"] is None and t["decided_on"] is None
    assert "not a person" in K.FIXTURE_BY
    assert not (REPO / K.O.DECISION).is_file() or "CONTROL FIXTURE" not in (REPO / K.O.DECISION).read_text()


def test_an_edited_or_stale_packet_is_not_valid(tmp_path):
    p = json.loads(json.dumps(COMMITTED))
    p["state"].update(verdict="push", exit=0)
    bad = K.packet_problems(p, REPO)
    assert any("edited" in b for b in bad) and any("do not fit" in b for b in bad)
    assert any("stale" in b for b in K.packet_problems(COMMITTED, tmp_path))


def test_scratch_copy_has_no_git_and_leaves_the_tree_alone(tmp_path):
    before = {rel: (REPO / rel).read_bytes() for rel in K.MUTABLE if (REPO / rel).is_file()}
    s = K.Scratch(REPO, tmp_path)
    assert not (tmp_path / ".git").exists()
    s.scenario("push", "go", "earlier_tag_moved")
    ev = K.evaluate(s.root)
    assert (ev["exit"], ev["class"], ev["certificate_verdict"]) == (1, "registration_tag_moved", "push")
    assert K.moved_tags(s.root) and not K.moved_tags(REPO)
    d = json.loads((tmp_path / K.O.DECISION).read_text())
    assert d["decided_by"] == K.FIXTURE_BY and d["what"].startswith("CONTROL FIXTURE")
    s.reset()
    assert not (tmp_path / K.O.DECISION).exists()
    assert before == {rel: (REPO / rel).read_bytes() for rel in K.MUTABLE if (REPO / rel).is_file()}
    assert not (REPO / K.O.DECISION).exists() or K.O.DECISION in before
