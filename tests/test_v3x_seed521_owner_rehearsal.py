"""Lane `seed521-rootcause-owner-rehearsal`: the lineage ledger, `run` and
`execute` on the same cases, and the P_patch journey. No figure is typed here:
each expectation is a relation between generated values, or between the
artifact and another committed file. No world is built and no clone is made;
`make seed521-rehearsal` rebuilds the artifact."""
from __future__ import annotations

import copy
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str):
    mod = sys.modules.get(name)
    if mod is None:
        spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def rh():
    return _load("v3x_seed521_owner_rehearsal")


@pytest.fixture(scope="module")
def doc(rh):
    return json.loads(rh.OUT.read_text())


def test_read_only_check_passes_and_nothing_is_decided_or_applied(rh, doc):
    assert rh.check() == []
    assert not any(rh.nothing_applied().values())
    assert doc["in_this_tree"] == rh.nothing_applied()
    assert doc["owner"]["state_now"] == "awaiting_owner_decision"
    assert not (ROOT / rh.CORRECTED).exists() and not (ROOT / rh.CORRECTED_PROTOCOL).exists()


def test_every_closure_check_holds(doc):
    assert doc["closure"]["all_hold"] and all(doc["closure"]["checks"].values())


def test_the_ledger_is_what_the_committed_files_give_and_every_link_has_a_live_control(rh, doc):
    led = rh.ledger_part()
    assert led == doc["L_lineage_ledger"]
    assert len(led["links"]) == len(rh.LINKS) > 0
    for row in led["links"]:
        assert row["holds"], row["link"]
        assert row["control"]["the_link_stops_holding_when_it_is_changed"], row["link"]
    assert [a["file"] for a in led["artifacts"]] == rh.CHAIN
    assert {f for row in led["links"] for f in row["reads"]} == set(rh.CHAIN)


def test_a_link_fails_closed_on_a_missing_field(rh):
    docs = {f: json.loads((ROOT / f).read_text()) for f in rh.CHAIN}
    for _name, _what, files, fn, _control in rh.LINKS:
        broken = copy.deepcopy(docs)
        broken[files[0]] = {}
        assert rh._held(fn, docs) and not rh._held(fn, broken)


def test_execute_refuses_every_attack_and_completes_every_control(doc):
    s = doc["E_run_and_execute"]["summary"]["execute"]
    assert s["attacks_refused"] == s["attacks"] > 0
    assert s["controls_accepted"] == s["controls"] > 0
    assert not s["attacks_survived"] and not s["attacks_stopped_without_a_refusal"]
    for row in doc["E_run_and_execute"]["rows"]:
        if row["kind"] == "attack":
            e = row["execute"]
            assert e["exit"] == 2 and not e["the_command_changed_the_tree"] and e["reasons"]
            assert e["differs_from_head_before"] == e["differs_from_head_after"]


def test_what_run_lets_through_is_recorded_and_not_softened(doc):
    rows = doc["E_run_and_execute"]["rows"]
    s = doc["E_run_and_execute"]["summary"]["run"]
    att = [r for r in rows if r["kind"] == "attack"]
    assert sorted(s["attacks_survived"]) == sorted(
        r["case"] for r in att if r["run"]["outcome"] == "survived")
    assert s["attacks_survived"] and all(
        r["run"]["exit"] == 0 for r in att if r["run"]["outcome"] == "survived")
    assert s["attacks_refused"] + len(s["attacks_survived"]) \
        + len(s["attacks_stopped_without_a_refusal"]) == s["attacks"] == len(att)
    assert s["controls_accepted"] + len(s["controls_that_did_not_go_through"]) == s["controls"]
    assert doc["owner"]["controls_run_does_not_complete"] == s["controls_that_did_not_go_through"]


def test_the_cases_in_the_artifact_are_the_cases_of_the_script(rh, doc):
    assert [(r["case"], r["kind"], r["option"], r["rollback"])
            for r in doc["E_run_and_execute"]["rows"]] == \
        [(name, kind, option, rollback) for name, kind, _setup, option, rollback in rh.CASES]
    assert {r["option"] for r in doc["E_run_and_execute"]["rows"]
            if r["kind"] == "control"} == set(rh.pk.OPTIONS)


def test_the_journey_build_is_the_registered_reading_and_is_not_in_this_tree(rh, doc):
    steps = {s["step"]: s for s in doc["J_p_patch_journey"]["steps"]}
    assert all(s["holds"] for s in steps.values())
    b = steps["J3_build_of_record"]["observed"]
    post = json.loads((ROOT / rh.pk.POSTANCHOR).read_text())
    adopt = json.loads((ROOT / rh.pk.ADOPTION).read_text())
    assert set(b["blocks_equal_to_ADOPTION_POSTANCHOR"]) == set(rh.ln.BLOCKS)
    assert all(b["blocks_equal_to_ADOPTION_POSTANCHOR"].values())
    assert b["verdicts"] == {k: v["verdict"] for k, v in post["decision_by_rule"].items()} \
        == {k: v["verdict"] for k, v in adopt["decision_by_rule"].items()}
    assert b["the_artifact_of_record_is_untouched"]
    p = steps["J4_which_protocol_the_build_names"]["observed"]
    assert p["protocol_file_named_by_the_build"] == rh.pk.ADOPTION_PROTOCOL
    assert p["hashed_files_changed_since_the_protocol"] == [rh.SCRIPT]


def _facts(rh, option, **kw):
    """Facts of a tree where `option` is decided, committed and nothing is applied."""
    sha = {p: "a" * 64 for p in (rh.PATCH, rh.SRC_PATCH, rh.GATE_PATCH)}
    body = "\n\n".join(rh.entry_lines(option, "b" * 64, "c" * 64, sha))
    applied = {k: False for k in rh.pk.applied_now()}
    f = {"d162_state": {"state": f"decided_{option}_not_yet_applied", "option": option,
                        "problems": []},
         "applied": applied, "owner_file_sha256": "c" * 64, "owner_file_differs_from_head": False,
         "decisions_differ_from_head": False, "entry_body": body, "package_sha256": "b" * 64,
         "package_differs_from_head": False, "patch_sha256": sha,
         "patch_sha256_pinned_by_the_package": dict(sha),
         "apply_check_exit": {p: 0 for p in sha}, "script_status": [],
         "head_script_is_the_hashed_file": True,
         "head_has_the_corrected_protocol_or_artifact": False, "src_status": [],
         "files_the_generator_drafts_name": ["src/malha/forge/gate.py", "src/malha/cli.py"],
         "head_src_is_the_hashed_src": True}
    f.update(kw)
    return f


@pytest.mark.parametrize("option", ["K_keep", "P_patch", "G_adopt_gen3", "W_withdraw"])
def test_judge_goes_on_a_committed_decision_and_stops_on_each_fault(rh, option):
    assert rh.judge(_facts(rh, option), option, False) == []
    faults = [
        {"owner_file_differs_from_head": True},
        {"decisions_differ_from_head": True},
        {"package_differs_from_head": True},
        {"entry_body": None},
        {"entry_body": "an entry about something else"},
        {"owner_file_sha256": "d" * 64},
        {"package_sha256": "e" * 64},
        {"d162_state": {"state": "invalid", "option": option, "problems": ["x"]}},
    ]
    for fault in faults:
        assert rh.judge(_facts(rh, option, **fault), option, False), fault
    other = next(o for o in rh.pk.OPTIONS if o != option)
    assert rh.judge(_facts(rh, option), other, False)


def test_judge_on_the_two_paths_that_change_files(rh):
    p, g = "P_patch", "G_adopt_gen3"
    one = lambda rel: [f" M {rel}"]
    assert rh.judge(_facts(rh, p, script_status=one(rh.SCRIPT)), p, False)
    assert rh.judge(_facts(rh, p, apply_check_exit={rh.PATCH: 1, rh.SRC_PATCH: 0,
                                                    rh.GATE_PATCH: 0}), p, False)
    assert rh.judge(_facts(rh, p), p, True)                      # nothing to roll back
    assert rh.judge(_facts(rh, p, script_status=one(rh.SCRIPT)), p, True) == []
    assert rh.judge(_facts(rh, p, head_script_is_the_hashed_file=False), p, True)
    assert rh.judge(_facts(rh, p, head_script_is_the_hashed_file=False), p, False)
    assert rh.judge(_facts(rh, p, patch_sha256_pinned_by_the_package={
        rh.PATCH: "f" * 64, rh.SRC_PATCH: "a" * 64, rh.GATE_PATCH: "a" * 64}), p, False)
    named = one("src/malha/cli.py")
    assert rh.judge(_facts(rh, g, src_status=named), g, False)
    assert rh.judge(_facts(rh, g, src_status=named), g, True) == []
    assert rh.judge(_facts(rh, g), g, True)
    assert rh.judge(_facts(rh, g, src_status=named + one("src/malha/eval/scorer.py")), g, True)
    assert rh.judge(_facts(rh, g, head_src_is_the_hashed_src=False), g, True)
    for keep in ("K_keep", "W_withdraw"):
        assert rh.judge(_facts(rh, keep), keep, True)


def test_the_entry_lines_bind_the_option_the_package_the_owner_file_and_the_patches(rh):
    sha = {p: h * 64 for p, h in zip((rh.PATCH, rh.SRC_PATCH, rh.GATE_PATCH), "123")}
    for option in rh.pk.OPTIONS:
        lines = rh.entry_lines(option, "b" * 64, "c" * 64, sha)
        assert option in lines[0] and "b" * 64 in lines[0] and "c" * 64 in lines[0]
    assert sha[rh.PATCH] in rh.entry_lines("P_patch", "b", "c", sha)[1]
    g = rh.entry_lines("G_adopt_gen3", "b", "c", sha)[1]
    assert sha[rh.SRC_PATCH] in g and sha[rh.GATE_PATCH] in g
    text = (ROOT / rh.DECISIONS).read_text()
    assert "Seed-521 owner decision: " not in "\n".join(
        x for x in text.splitlines() if x.startswith("Seed-521 owner decision: "))
    assert f"({rh.SCRATCH_DATE})" not in text


def test_entry_body_reads_one_entry_and_only_one(rh):
    text = "## D900 a (2031-01-02)\n\nfirst\n\n## D901 b (2031-01-03)\n\nsecond\n"
    assert "first" in rh.entry_body(text, "D900") and "second" not in rh.entry_body(text, "D900")
    assert "second" in rh.entry_body(text, "D901")
    assert rh.entry_body(text, "D902") is None
    assert rh.entry_body(text + "\n## D900 again (2031-01-04)\n", "D900") is None


def test_the_d162_package_and_the_frozen_scripts_are_untouched(rh, doc):
    pkg = json.loads((ROOT / rh.PACKAGE).read_text())
    for rel, h in pkg["sha256"].items():
        assert rh._sha(rel) == h, rel
    assert doc["sha256"][rh.PACKAGE] == rh._sha(rh.PACKAGE)
    assert rh.pk.check() == []
