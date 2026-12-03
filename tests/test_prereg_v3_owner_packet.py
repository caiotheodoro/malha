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
    assert {r["group"] for r in rows} == {"moved_tag", "package_mismatch", "reading", "decision_file"}
    assert ctl["by_group"] == {g: sum(r["group"] == g for r in rows) for g in ctl["by_group"]}
    by = {r["id"]: r for r in ctl["on_the_records"]}
    # D190: the certificate reads the earlier tags, so a moved tag stops it and the packet
    assert by["prereg_v2_deleted"]["caught_by"] == ["certificate", "packet"]
    assert by["prereg_v2_deleted"]["class"] == "registration_tag_moved"
    assert "certificate" in by["certificate_says_push_in_the_committed_tree"]["caught_by"]
    assert "package" in by["package_edited_not_rebuilt"]["caught_by"]
    assert by["recorded_object_already_there"]["exit"] == 2


def test_findings_are_counted_from_the_matrix_not_typed():
    f = {x["id"]: x for x in COMMITTED["findings"]}
    gap = [list(k) for k, c in CELLS.items() if c["guard_lets_the_push_through"] and c["exit"] != 0]
    assert f["the_guard_alone_is_not_the_gate"]["cells"] == gap
    cert = [list(k) for k, c in CELLS.items() if c["certificate_verdict"] == "push" and c["exit"] != 0]
    assert f["the_certificate_does_not_read_the_earlier_tags"]["cells"] == cert == []
    assert f["controls_stopped_by_the_packet_condition_only"]["controls"] == []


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
    assert (ev["exit"], ev["class"], ev["certificate_verdict"]) == (1, "registration_tag_moved", "no_push")
    assert "migration_state.earlier_tags_are_where_the_audit_saw_them" in ev["certificate_blocking"]
    assert K.moved_tags(s.root) and not K.moved_tags(REPO)
    d = json.loads((tmp_path / K.O.DECISION).read_text())
    assert d["decided_by"] == K.FIXTURE_BY and d["what"].startswith("CONTROL FIXTURE")
    s.reset()
    assert not (tmp_path / K.O.DECISION).exists()
    assert before == {rel: (REPO / rel).read_bytes() for rel in K.MUTABLE if (REPO / rel).is_file()}
    assert not (REPO / K.O.DECISION).exists() or K.O.DECISION in before


# ------------------------------------------------------------------ D190: completion
def test_the_ordered_table_is_the_matrix():
    rules = COMMITTED["matrix"]["ordered_rules"]
    assert [r["id"] for r in rules] == [r["id"] for r in K.ORDERED_RULES]
    assert sum(r["n_cells"] for r in rules) == len(CELLS) and all(r["n_cells"] > 0 for r in rules)
    for k, c in CELLS.items():
        r = K.table_row(*k)
        assert r is not None and r["exit"] == c["exit"] == K.expected(*k)["exit"], k
        assert c["table_rule"] == r["id"]
    assert [r["id"] for r in rules if r["exit"] == 0] == ["R11"]


def test_the_controls_d190_names_were_run_and_are_stopped():
    ctl = COMMITTED["controls"]
    by = {r["id"]: r for r in ctl["on_the_records"] + ctl["by_stand_in"]}
    assert set(K.D190_CONTROLS) | set(K.GATE_ONLY) <= set(by)
    assert all(by[c]["caught"] for c in (*K.D190_CONTROLS, *K.GATE_ONLY))
    assert ctl["gate_baseline"]["exit"] == 0
    assert by["prereg_v2_reissued_as_a_tag_object_of_the_same_commit"]["class"] == "registration_tag_moved"
    assert by["registration_name_the_audit_has_not_seen"]["class"] == "unaudited_registration_name"
    assert by["postflight_without_a_tag_listing"]["exit"] == 2
    assert by["decision_key_twice"]["exit"] == 1 and by["decision_key_not_in_the_template"]["exit"] == 1
    assert by["packet_says_push_and_calls_itself_not_valid"]["class"] == "packet_not_valid"
    assert {by[c]["exit"] for c in K.GATE_ONLY} == {1, 2}
    f = {x["id"]: x for x in COMMITTED["findings"]}
    assert f["controls_the_certificate_let_through_before_d190"]["controls"] == list(K.D190_CONTROLS)


def test_every_class_has_a_line_and_the_checklist_is_generated():
    used = {c["class"] for c in CELLS.values()} | {
        r["class"] for r in COMMITTED["controls"]["on_the_records"] + COMMITTED["controls"]["by_stand_in"]
        if "class" in r}
    assert used <= set(K.CLASSES) and set(COMMITTED["classes"]) == set(K.CLASSES)
    assert all(v["exit"] in (0, 1, 2) for v in COMMITTED["classes"].values())
    assert [k for k, v in COMMITTED["classes"].items() if v["exit"] == 0] == ["push_permitted"]
    text = (REPO / K.CHECKLIST).read_text()
    assert text == K.render_checklist(COMMITTED)
    cm = COMMITTED["commands"]
    for cmd in (cm["stage"], cm["dry_run"], cm["push"], cm["rollback"]):
        assert f"- [ ] `{cmd}`" in text
    assert [ph["phase"] for ph in COMMITTED["checklist"]] == list("ABCDEF")
    owners = [ph["phase"] for ph in COMMITTED["checklist"] if "nobody else" in ph["by"]]
    assert owners == ["B", "D"]
    # the push command is in the owner's phase and in no other
    assert [ph["phase"] for ph in COMMITTED["checklist"]
            if any(cm["push"] in it["do"] for it in ph["items"])] == ["D"]


def test_the_decision_keys_are_the_templates():
    for t in COMMITTED["decision_templates"].values():
        assert tuple(t) == K.C.DECISION_KEYS
    assert K.C._pairs('{"a": 1, "b": {"c": 1, "c": 2}, "a": 3}') == (["a", "b", "a"], ["c", "a"])


def test_the_gate_does_not_take_a_packet_at_its_word():
    cmd = json.loads((REPO / K.E.PACK).read_text())["push"]["command"]
    for cls in ("packet_not_valid", "push_permitted"):
        forged = K._stand_in_packet(REPO, {"verdict": "push", "class": cls, "exit": 0,
                                            "permitted_command": cmd})
        assert K.packet_problems(forged, REPO) == []
        g = K.gate_decision(REPO, forged, run=None)
        assert (g["exit"], g["class"], g["command"]) == (1, "packet_not_valid", None), cls
    g = K.gate_decision(REPO, COMMITTED, run=None)
    st = COMMITTED["state"]
    assert (g["exit"], g["class"]) == (st["exit"], st["class"])
    assert K.gate_decision(REPO, None)["exit"] == 1


def test_live_conditions_need_a_clock_and_git(tmp_path):
    import datetime as dt
    for rel in (K.O.PREFLIGHT, K.O.POSTFLIGHT, K.C.OBSERVATION):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_bytes((REPO / rel).read_bytes())
    last = K._when(json.loads((REPO / K.C.OBSERVATION).read_text())["observed_at_utc"])
    asked = []

    def git(cwd, *a, data=None):
        asked.append(a[0])
        return (0, "")
    assert K.live_conditions(tmp_path, last + dt.timedelta(hours=1), git) == []
    assert asked == ["merge-base", "status"]
    cls = lambda now, run: [c[1] for c in K.live_conditions(tmp_path, now, run)]
    assert cls(last + dt.timedelta(hours=1), None) == ["no_git_to_ask"]
    assert "go_is_stale" in cls(last + dt.timedelta(hours=K.MAX_GO_AGE_HOURS + 12), git)
    assert "reading_dated_after_now" in cls(last - dt.timedelta(days=2), git)
    assert cls(last + dt.timedelta(hours=1), lambda cwd, *a, data=None: (1, "")) == [
        "go_from_another_history", "records_not_committed"]
