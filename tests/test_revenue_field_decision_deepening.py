"""Lane revenue-field-migration-decision-deepening: consequences, attacks, rollback and
the executed no-adoption decision of the revenue-field choice.

No figure is typed: every expectation is a relation between generated values, or
between the report and the committed files it reads. Nothing here rebuilds the report
(`make revenue-field-deepening-check` does)."""
from __future__ import annotations

import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


G = _load("revenue_field_decision_deepening")
O = _load("revenue_field_owner_decision")


@pytest.fixture(scope="module")
def rep() -> dict:
    return json.loads((REPO / G.OUT).read_text())


@pytest.fixture(scope="module")
def pkg() -> dict:
    return json.loads((REPO / G.PKG).read_text())


def test_the_committed_files_are_the_renderings_and_the_inputs_are_unchanged():
    assert G.check(recompute=False) == []


def test_nothing_is_decided_or_applied(rep, pkg):
    assert rep["decided"] is False and rep["applied_to_this_tree"] is False
    assert pkg["decided_by_the_owner"] is False and pkg["decision_in_force"] == "no_adoption"
    assert not (REPO / O.OWNER_DECISION).exists()
    assert not (REPO / O.NEW_FILE).exists() and not (REPO / "tests" / O.GATE_TEST).exists()
    assert rep["the_conditions_hold"] and all(rep["conditions"].values())


def test_execute_on_the_tree_is_no_adoption_and_the_gate_stays_shut(pkg, capsys):
    got = G.execute(pkg)
    assert (got["outcome"], got["exit"], got["findings"]) == ("no_adoption", 0, [])
    assert G.main(["execute"]) == 0
    assert G.main(["adoption-gate"]) == 2
    assert "no_adoption" in capsys.readouterr().out


def test_execute_has_no_outcome_that_adopts_and_the_table_was_written_first(pkg):
    assert set(G.EXIT) == {"no_adoption", "refused", "owner_decision_on_file_not_executed"}
    assert {e[0] for e in G.EXPECTED.values()} <= set(G.EXIT)
    m = pkg["matrix"]
    assert sorted(s["state"] for s in m["scenarios"]) == sorted(G.EXPECTED)
    for s in m["scenarios"]:
        exp = G.EXPECTED[s["state"]]
        assert s["got"] == f"{exp[0]} ({exp[1]})" and s["exit"] == G.EXIT[exp[0]]
        assert s["as_expected"] and s["execute_wrote_nothing"]
    # every applied option is refused, and a filled-in adoption is reported, not executed
    by = {s["state"]: s for s in m["scenarios"]}
    assert all(by[f"option {o} applied"]["exit"] == 1 for o in "BWC")
    assert by["decision file: W, filled in, nothing applied"]["exit"] == 2


def test_execute_in_a_scratch_copy_refuses_an_applied_option_and_passes_after_rollback(pkg, tmp_path):
    root = G._copy(O, tmp_path, "copy")
    start = G._manifest(root)
    assert G.execute(pkg, root)["outcome"] == "no_adoption"
    assert G._adopt(O, root, "W")
    got = G.execute(pkg, root)
    assert got["outcome"] == "refused" and got["why"] == "draft_applied" and got["exit"] == 1
    assert G._take_back(O, root, "W")
    assert G._manifest(root) == start
    assert G.execute(pkg, root)["outcome"] == "no_adoption"
    # a worker-typed adoption in the copy is reported and stops the call; nothing is adopted
    dec = {**O.decision_template((REPO / G.D136_PACKAGE).read_text()), "option": "C",
           "decided_by": "placeholder", "date": "placeholder"}
    (root / O.OWNER_DECISION).write_text(json.dumps(dec))
    got = G.execute(pkg, root)
    assert got["outcome"] == "owner_decision_on_file_not_executed" and got["exit"] == 2
    assert not (root / O.NEW_FILE).exists()
    shutil.rmtree(root)


def test_the_manifest_sees_bytes_modes_and_names(tmp_path):
    (tmp_path / "a").write_bytes(b"x")
    m0 = G._manifest(tmp_path)
    (tmp_path / "a").write_bytes(b"y")
    assert G._manifest(tmp_path) != m0
    (tmp_path / "a").write_bytes(b"x")
    assert G._manifest(tmp_path) == m0
    (tmp_path / "a").chmod(0o755)
    assert G._manifest(tmp_path) != m0
    (tmp_path / "a").chmod(m0["a"][1])
    (tmp_path / "d").mkdir()
    assert G._manifest(tmp_path) != m0


def test_rollback_is_byte_for_byte_and_every_control_did_its_work(rep):
    rb = rep["rollback"]
    assert set(rb["options"]) == {"B", "W", "C"}
    for v in rb["options"].values():
        assert v["byte_for_byte_the_start"] and v["names_that_differ_after_the_rollback"] == []
        assert v["names_changed_or_added_by_the_adoption"]          # the adoption did something
        assert v["each_edited_file_is_the_object_git_holds_at_head"]
    assert rb["chain"]["byte_for_byte_the_start_at_the_end"]
    assert rb["refusals"] and all(r["refused"] and r["every_byte_as_before"] for r in rb["refusals"])
    assert rb["detection"] and all(d["seen"] and d["equal_again_after_undoing"] for d in rb["detection"])
    assert rb["partial_rollback"]["seen_as_not_the_start"] and rb["partial_rollback"]["names_left_differing"]


def test_the_attacks_report_what_they_found_and_hide_no_failure(rep):
    a = rep["attacks"]
    ids = [x["id"] for x in a["assumptions"]]
    assert len(ids) == len(set(ids))
    assert sorted(a["assumptions_that_survive"] + a["assumptions_that_do_not"]) == sorted(ids)
    assert a["assumptions_that_survive"] == [x["id"] for x in a["assumptions"] if x["survives"]]
    assert a["fresh_seeds_in_another_pool"] == []
    doc = (REPO / G.DOC).read_text()
    for i in a["assumptions_that_do_not"]:                       # a failed assumption is in the document
        assert f"| {i} |" in doc and f"`{i}`" in doc.split("## 6.")[1]
    # the relations the found values must satisfy, whatever they are
    by = {x["id"]: x["found"] for x in a["assumptions"]}
    assert by["A6"]["rows_scored"] == rep["registered_rows"]["rows_scored"]
    assert set(by["A2"]["classes_that_move_it_and_were_not_seen_moving_it"]) == (
        set(by["A2"]["classes_that_move_it_when_injected_alone"])
        - set(by["A2"]["classes_that_moved_it_in_a_registered_world"]))
    for s in a["fresh_by_lexical_profile"].values():
        assert s["worlds_with_a_defect_whose_miss_price_differs"] <= s["worlds_where_the_fields_differ"] <= s["worlds"]


def test_the_registered_rows_agree_with_the_committed_d124_report(rep):
    field = json.loads((REPO / G.FIELD_REPORT).read_text())["C_committed_rows"]
    assert rep["registered_rows"]["rows_scored"] == sum(v["committed_rows"] for v in field.values())


def test_this_script_is_not_a_reader_and_the_d124_reader_list_is_unchanged(rep):
    RF = _load("posthoc_revenue_field")
    src = (REPO / G.SCRIPT).read_text()
    assert not RF.READS_S.search(src) and not RF.READS_L.search(src)
    rd = rep["consequences"]["readers"]
    assert rd["this_script_is_a_reader"] is False
    assert rd["d136_readers_not_found_now"] == []
    assert all(not r["file"].startswith(("src/", "scripts/")) for r in rd["readers_outside_what_d136_scanned"])


def test_prose_and_training_consequences_are_internally_consistent(rep):
    c = rep["consequences"]
    pr, pa, tr = c["prose"], c["printed_amounts"], c["training"]
    assert sum(k["files"] for k in pr["by_kind"].values()) == pr["files_with_a_line_that_names_the_revenue"]
    assert G.DOC not in [f["file"] for f in pr["files"]]
    assert pa["of_them_would_read_differently_on_the_other_field"] == sum(
        h["would_read_differently"] for h in pa["places"]) <= pa["places_an_amount_is_printed"]
    for h in pa["places"][:40]:                                   # a place is where the file says it is
        assert h["printed"] in (REPO / h["file"]).read_text().splitlines()[h["line"] - 1]
    assert [p["file"] for p in tr["programs"]] == list(G.TRAINING_PROGRAMS)
    assert tr["the_training_pool_is_committed"] is False


def test_the_makefile_has_the_targets_and_the_gate_is_not_in_validate():
    mk = (REPO / "Makefile").read_text()
    for t in ("revenue-field-deepening:", "revenue-field-deepening-check:", "revenue-field-no-adoption:",
              "revenue-field-adoption-gate:"):
        assert f"\n{t}" in mk
    validate = next(ln for ln in mk.splitlines() if ln.startswith("validate:"))
    assert "revenue-field-adoption-gate" not in validate
