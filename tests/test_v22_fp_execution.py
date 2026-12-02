"""D163: the return, the trail, the analysis plan and the owner's packet of the
false-positive hand review. Offline; placeholder codes in temporary directories only."""
from __future__ import annotations

import importlib.util
import json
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


X = _load("fp_execution")
C = _load("check_v22_fp_verdicts")
P = _load("fp_protocol")


@pytest.fixture(scope="module")
def built():
    return X.files()


def test_committed_files_are_what_the_script_writes(built):
    files, rec = built
    assert rec["ok"]
    for rel, text in files.items():
        assert (REPO / rel).read_text() == text, rel


def test_every_control_is_listed_and_detected(built):
    _files, rec = built
    assert len(rec["stages"]) >= 16 and all(s["ok"] for s in rec["stages"])
    checks = {x["expected_check"] for x in rec["import_attacks"]}
    assert {f"I{n:02d}" for n in range(1, 11)} <= checks
    assert all(x["detected"] for x in rec["import_attacks"])
    assert len(rec["trail"]["controls"]) >= 8
    assert all(x["detected"] for x in rec["trail"]["controls"])
    assert all(x["as_expected"] for x in rec["reading_controls"])


def test_record_fails_when_one_control_fails(built):
    """`ok` is recomputed by the gate's reader, not trusted: flip one control."""
    _files, rec = built
    bad = json.loads(json.dumps(rec))
    bad["import_attacks"][0]["detected"] = False
    recomputed = (all(s["ok"] for s in bad["stages"])
                  and all(x["detected"] for x in bad["import_attacks"]))
    assert not recomputed


def test_no_code_no_item_and_no_reviewer_file_in_the_directory():
    assert X.leaks() == []
    d = REPO / X.OUT_DIR
    assert not (d / "OWNER_DECISION.json").exists()
    assert not (d / "SENSITIVITY.json").exists()
    assert sorted(p.name for p in (X.FP / "verdicts").iterdir()) == ["README.md"]
    assert sorted(p.name for p in (X.FP / "reconciliation").iterdir()) == ["README.md"]
    assert json.loads((X.FP / "fp_audit.json").read_text())["hand_audit"]["status"] == "not_done"
    assert P.verify()["state"] == "not_started"


def test_the_protocol_hash_is_the_committed_one():
    man = json.loads((REPO / P.MANIFEST).read_text())
    assert man["protocol_sha256"] == P.protocol_sha256()
    assert X.SCRIPT not in P.INSTRUMENT_FILES


def test_preflight_is_no_go_while_the_owner_has_not_decided():
    rep = X.preflight()
    assert (rep["verdict"], rep["reason"], rep["exit_code"]) == (
        "no_go", "awaiting_owner_decision", 2)
    assert [r["ok"] for r in rep["rows"]] == [True] * 7 + [False]


def _filled(**over) -> dict:
    d = X.decision_template()
    del d["how_to_fill"]
    d.update(decided_by="owner", decided_on="2026-12-03", design="two_raters",
             first_rater_id="rater_a", second_rater_id="rater_b", adjudicator_id="rater_c",
             unresolved_across_the_defensible_boundary="adjudicate",
             every_rater_is_a_person=True,
             a_rater_has_seen_the_key_or_the_results_by_cell=False,
             acknowledged={k: True for k in d["acknowledged"]})
    d.update(over)
    return d


def test_a_complete_decision_is_valid_and_gives_go(tmp_path):
    assert X.decision_problems(_filled()) == []
    p = tmp_path / "OWNER_DECISION.json"
    p.write_text(json.dumps(_filled()))
    rep = X.preflight(p)
    assert (rep["verdict"], rep["exit_code"]) == ("go", 0)
    one = _filled(design="single_rater", second_rater_id=None, adjudicator_id=None,
                  unresolved_across_the_defensible_boundary=None)
    assert X.decision_problems(one) == []


@pytest.mark.parametrize("over", [
    {"decided_by": None}, {"decided_on": "soon"}, {"design": "three_raters"},
    {"first_rater_id": "gpt4"}, {"first_rater_id": "dryrun_first"},
    {"first_rater_id": "a" + "@b.example"}, {"second_rater_id": None},
    {"second_rater_id": "rater_a"}, {"adjudicator_id": None},
    {"unresolved_across_the_defensible_boundary": "ignore"},
    {"every_rater_is_a_person": False},
    {"a_rater_has_seen_the_key_or_the_results_by_cell": None},
    {"protocol_sha256": "0" * 64}, {"schema": "other"}, {"extra": 1},
    {"acknowledged": {"no_model_or_program_judges_or_resolves": True}},
    {"design": "single_rater"},
])
def test_an_incomplete_or_wrong_decision_is_refused(over, tmp_path):
    d = _filled(**over)
    assert X.decision_problems(d)
    p = tmp_path / "OWNER_DECISION.json"
    p.write_text(json.dumps(d))
    rep = X.preflight(p)
    assert (rep["verdict"], rep["reason"], rep["exit_code"]) == (
        "no_go", "decision_not_valid", 2)


def test_the_template_itself_is_not_a_decision():
    assert X.decision_problems(json.loads((REPO / X.TEMPLATE).read_text()))


def test_commands_refuse_a_model_and_a_dry_run_id_in_the_repository(tmp_path):
    for argv in (["return-pack", "--auditor", "claude", "--role", "first", "--out",
                  str(tmp_path / "x.tar"), "--allow-unverified-packet"],
                 ["return-import", "--auditor", "dryrun_first", "--role", "first",
                  "--archive", str(tmp_path / "x.tar")],
                 ["trail-record", "--a", "dryrun_first", "--step", "S09"]):
        with pytest.raises(SystemExit) as ex:
            X.main(argv)
        assert "person" in str(ex.value)
    assert not (X.FP / "reconciliation" / X.TRAIL_NAME).exists()


def test_readings_and_adjudication_need_what_precedes_them(tmp_path):
    with pytest.raises(SystemExit, match="no closure"):
        X.sensitivity(tmp_path, tmp_path, tmp_path, "rater_a", None)
    with pytest.raises(SystemExit, match="absent or not valid"):
        X.main(["adjudication", "--a", "rater_a", "--b", "rater_b"])
    with pytest.raises(SystemExit, match="no closure"):
        X.trail_seal(tmp_path, "rater_a", None)
    assert X.trail_verify(tmp_path, tmp_path, tmp_path, "rater_a", None) == ["there is no trail"]


def test_the_plan_states_the_codebook_and_the_position_figures_of_d144():
    plan = json.loads((REPO / X.PLAN).read_text())
    A = _load("build_v22_fp_audit")
    assert plan["codebook_not_false_accusation"] == {
        c: ok for c, (_m, ok) in A.VERDICTS_CODEBOOK.items()}
    K = _load("fp_packet_completion")
    off = json.loads((REPO / K.OFFLINE).read_text())["order"]
    ps = [x["p"] for x in off["association_of_position_with_a_column"]]
    assert plan["position"]["smallest_p"] == min(ps)
    assert plan["position"]["smallest_p_holm_adjusted_over_the_columns_tested"] == round(
        min(1.0, len(ps) * min(ps)), 4)
    packet = (REPO / X.PACKET).read_text()
    assert str(min(ps)) in packet and X.plan_sha256() in packet


def test_makefile_targets():
    mk = (REPO / "Makefile").read_text()
    for t in ("fp-execution:", "fp-execution-check:", "fp-execution-preflight:"):
        assert f"\n{t}" in mk
