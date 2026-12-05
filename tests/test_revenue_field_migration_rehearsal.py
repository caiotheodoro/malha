"""Lane revenue-field-migration-rehearsal: the draft of D136 rehearsed as
commits in a scratch repository.

No figure is typed: every expectation is a relation between generated values,
or between the report and the committed files it reads. Nothing here rebuilds
the report (`make revenue-field-rehearsal-check` does)."""
from __future__ import annotations

import importlib.util
import json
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


G = _load("revenue_field_migration_rehearsal")


@pytest.fixture(scope="module")
def rep() -> dict:
    return json.loads((REPO / G.OUT).read_text())


def test_the_committed_files_are_the_renderings_and_the_inputs_are_unchanged():
    assert G.check(recompute=False) == []


def test_nothing_is_applied_or_decided(rep):
    assert not (REPO / G.NEW_FILE).exists()
    assert not (REPO / G.OWNER_DECISION).exists()
    assert rep["reading"]["decided"] is False
    assert rep["reading"]["applied_to_this_tree"] is False


def test_the_script_is_not_a_reader_the_committed_reports_would_have_to_list():
    F = _load("posthoc_revenue_field")
    src = (REPO / G.SCRIPT).read_text()
    assert not F.READS_S.search(src) and not F.READS_L.search(src)


def test_the_report_holds_no_commit_id_of_the_scratch_repository(rep):
    """Only the identifiers the pin search looks for may be forty hex characters."""
    import re
    wanted = set(rep["inputs_git_blob"].values())
    text = json.dumps({k: v for k, v in rep.items() if k not in ("inputs_git_blob", "pins")})
    assert not [h for h in re.findall(r"\b[0-9a-f]{40}\b", text) if h not in wanted]
    for g in _gates(rep):
        assert not [ln for ln in g["other_lines"] if re.search(r"\b[0-9a-f]{12,40}\b", ln)]


def _gates(rep):
    yield rep["commits"]["at_the_start"]
    for o in rep["commits"]["options"].values():
        yield o["applied_not_committed"]
        yield o["migrated"]
        for k in ("migrated_then_listed", "reverted", "reverted_then_listed",
                  "listed_then_reverted", "listed_then_reverted_then_listed", "commit_dropped"):
            yield o[k]["gate"]


def test_a_gate_passes_only_with_nothing_to_report(rep):
    for g in _gates(rep):
        clean = not (g["changed_paths"] or g["commits_reported_as_touching_a_gated_path"]
                     or g["uncommitted_paths"] or g["other_lines"])
        assert g["passes"] == (g["exit_code"] == 0) == clean


def test_the_gate_reader_reads_the_gate_s_own_lines():
    """`read_gate` on the lines `scripts/frozen_base.py gate` prints, written here."""
    rec = {"bases": [{"ref": "a", "wave": None}, {"ref": "b", "wave": 1}, {"ref": "c", "wave": 2}]}
    sha = "0123456789ab"
    out = "\n".join([f"CHANGED since a ({sha}): src/x.py", f"CHANGED since b ({sha}): src/x.py",
                     f"identical to c ({sha})", f"TOUCHED after c: commit {sha} changes a gated path",
                     "UNCOMMITTED:  M src/y.py", f"STALE: something at {sha}",
                     "frozen gate: FAIL (previous integrated head c)"])
    g = G.read_gate(1, out, rec, {"c"})
    assert g["passes"] is False and g["changed_paths"] == ["src/x.py"]
    assert g["bases_that_report_a_change"] == "every base listed before the rehearsal"
    assert g["bases_that_report_identical_files"] == "only a base the rehearsal listed"
    assert g["commits_reported_as_touching_a_gated_path"] == 1
    assert g["uncommitted_paths"] == ["src/y.py"]
    assert g["other_lines"] == ["STALE: something at <commit>"]
    ok = G.read_gate(0, "identical to a (0)\nidentical to b (0)\nidentical to c (0)\n"
                        "frozen gate: ok (x)", rec, set())
    assert ok["passes"] and ok["bases_that_report_identical_files"] == "every listed base"
    assert G.read_gate(0, "frozen gate: FAIL (x)", rec, set())["passes"] is False


def test_the_gate_conditions_are_what_the_states_say(rep):
    cm = rep["commits"]
    opts = list(cm["options"].values())
    c = cm["conditions"]
    assert c["the_gate_fails_on_every_migrated_head"] == all(not o["migrated"]["passes"] for o in opts)
    assert c["listing_the_migrated_head_makes_the_gate_pass"] == any(
        o["migrated_then_listed"]["gate"]["passes"] for o in opts)
    assert c["a_revert_restores_the_starting_tree"] == all(
        o["reverted"]["tree_is_the_starting_tree"] for o in opts)
    for k, v in c.items():
        assert rep["reading"]["conditions"][f"gate: {k}"] == v
    # a migration commit is the option's patches and the gate test, and edits gated paths
    O = _load("revenue_field_owner_decision")
    for key, o in cm["options"].items():
        assert o["patches_in_order"] == G.option_patches(key)
        touched = {p for name in o["patches_in_order"] for p in O.patch_paths(name)}
        assert set(o["migration_commit"]["files"]) == touched | {f"tests/{O.GATE_TEST}"}
        assert set(o["migration_commit"]["files_under_a_gated_path"]) == set(o["migrated"]["changed_paths"])
        assert G.NEW_FILE in o["migration_commit"]["files_under_a_gated_path"]


def test_the_reading_names_the_gate_only_while_the_gate_refuses(rep):
    def reading(**flip):
        cm = json.loads(json.dumps(rep["commits"]))
        cm["conditions"].update(flip)
        return G.part_reading(cm, rep["pool"], rep["tests"], rep["pins"])["evidence_that_is_insufficient"]
    listed = [x for x in reading(listing_the_migrated_head_makes_the_gate_pass=False)
              if x.startswith("How an adopted tree passes the frozen gate")]
    assert listed
    assert not [x for x in reading(listing_the_migrated_head_makes_the_gate_pass=True)
                if x.startswith("How an adopted tree passes the frozen gate")]
    assert not [x for x in reading(the_gate_passes_after_a_revert_of_a_listed_migrated_head=True)
                if x.startswith("A way back once a migrated head is listed")]


def test_the_pool_part_adds_up(rep):
    pl = rep["pool"]
    designs = {n: json.loads((REPO / f"results/v22/design/{n}.json").read_text()) for n in G.DESIGNS}
    assert pl["worlds_emitted"] == sum(len(d["worlds"]) for d in designs.values())
    arms = len(pl["arms"])
    for t in pl["trees"].values():
        assert t["worlds"] == pl["worlds_emitted"] and t["runner_rows"] == t["worlds"] * arms
        v = t["runner_default_against_the_committed_rows"]
        assert v["committed_rows_compared"] - v["same_loss"] == len(
            v["rows_whose_loss_a_default_rerun_does_not_reproduce"])
        differing = [tuple(x) for x in pl["worlds_where_the_fields_differ"]]
        for k in ("worlds_whose_malha_eval_default_loss_differs_from_the_frozen_source",
                  "worlds_whose_runner_default_loss_differs_from_the_frozen_source",
                  "worlds_where_the_entry_points_disagree_by_default"):
            assert {tuple(x) for x in t[k]} <= set(differing)
        if "flags" in t:
            assert t["flags"]["worlds_priced_with_each_flag"] == len(differing)
    fz = pl["trees"]["frozen"]
    assert fz["accepts_revenue_field"] is False and "flags" not in fz
    assert fz["worlds_whose_runner_default_rows_differ_from_the_frozen_source"] == 0


def test_the_differing_worlds_are_the_ones_the_committed_lineage_lists(rep):
    lin = json.loads((REPO / G.LINEAGE).read_text())["filings"]["differing_worlds"]
    want = sorted((w["pool"], w["seed"]) for w in lin if w["pool"] in G.DESIGNS.values())
    assert sorted(tuple(x) for x in rep["pool"]["worlds_where_the_fields_differ"]) == want


def test_a_row_the_report_says_is_not_reproduced_is_a_committed_row(rep):
    rows = G.committed_rows(rep["pool"]["arms"])
    for t in rep["pool"]["trees"].values():
        for x in t["runner_default_against_the_committed_rows"][
                "rows_whose_loss_a_default_rerun_does_not_reproduce"]:
            got = {str(r["neutral_loss"]) for r in rows[(x["pool"], x["seed"], x["arm"])]}
            assert x["committed"] in got and x["rerun"] not in got


def test_the_tests_part_and_the_pins_are_what_the_tree_says(rep):
    ts = rep["tests"]
    assert all((REPO / f).exists() for f in ts["files"])
    assert set(ts["of_those_not_run_here"]) == set(ts["test_files_that_name_an_edited_file"]) - set(ts["files"])
    assert "draft_gate_test" not in ts["trees"]["frozen"]
    for v in ts["trees"].values():
        e = v["existing_files"]
        assert e["tests"] == e["passed"] + len(e["failed"]) + len(e["errors"]) + len(e["skipped"])
    pn = rep["pins"]
    for r in pn["identifiers"]:
        assert set(r["holders"]) <= set(pn["holders"])
        assert all((REPO / h).exists() for h in r["holders"])
    d136 = json.loads((REPO / G.PACKAGE).read_text())["pinned_by"]
    assert not [r for r in pn["identifiers"] if r["d136_holders_not_found"]]
    assert {h for hs in d136.values() for h in hs} <= set(pn["holders"])


def test_the_pin_scope_keeps_operational_code_and_excludes_closing_evidence():
    """Adversarial ordering control: a normal closing record must not move this
    artifact, while an operational validation program remains in the census."""
    assert G.holder_in_scope("docs/REPRODUCTION.md")
    assert G.holder_in_scope("results/revenue_field_lineage/lineage.json")
    assert G.holder_in_scope("results/ci/closure_runbook.py")
    assert not G.holder_in_scope("results/ci/walks/w99.jsonl")
    assert not G.holder_in_scope("results/ci/W99_CLOSING.md")
    assert not G.holder_in_scope("results/ci/github_actions_receipt.json")


def test_input_drift_controls_name_added_removed_and_changed_inputs(rep):
    current = dict(rep["inputs_git_blob"])
    assert G.input_problems(rep, current) == []
    added = {**current, "tests/test_adversarial_ordering_added.py": "0" * 40}
    assert any("tests/test_adversarial_ordering_added.py is an input of the script" in p
               for p in G.input_problems(rep, added))
    removed_key = G.BASES
    removed = {k: v for k, v in current.items() if k != removed_key}
    assert any(f"{removed_key} is an input of the report" in p for p in G.input_problems(rep, removed))
    changed = dict(current)
    changed[removed_key] = "0" * 40 if current[removed_key] != "0" * 40 else "1" * 40
    assert any(f"{removed_key} changed since the report was built" in p
               for p in G.input_problems(rep, changed))


def test_census_drift_controls_catch_a_new_holder_and_a_new_test(rep):
    same_census = {k: rep["tests"][k] for k in
                   ("test_files_that_name_an_edited_file", "of_those_not_run_here")}
    assert G.census_problems(rep, pins=rep["pins"], census=same_census) == []

    pins = json.loads(json.dumps(rep["pins"]))
    pins["holders"] = sorted({*pins["holders"], "migration/adversarial_holder.json"})
    assert any("pin-holder census" in p
               for p in G.census_problems(rep, pins=pins, census=same_census))

    census = json.loads(json.dumps(same_census))
    census["test_files_that_name_an_edited_file"] = sorted(
        {*census["test_files_that_name_an_edited_file"], "tests/test_adversarial_ordering_added.py"})
    assert any("test census" in p and "test_files_that_name_an_edited_file" in p
               for p in G.census_problems(rep, pins=rep["pins"], census=census))


def test_a_pytest_run_that_collects_nothing_is_refused(monkeypatch, tmp_path):
    """Adversarial environment control: missing dev dependencies may not become
    a plausible-looking artifact with zero tests."""
    class Result:
        returncode = 0
        stdout = "no tests ran"
        stderr = ""

    monkeypatch.setattr(G.subprocess, "run", lambda *a, **k: Result())
    with pytest.raises(RuntimeError, match="collected no test"):
        G.run_tests(tmp_path, ["tests/test_v22_runner.py"])


def test_the_two_tier_order_is_explicit_and_the_strong_check_is_not_weakened(rep):
    od = rep["ordering"]
    assert od["strong_tier_placement"].startswith("worker-only")
    assert "before validation receipts and the closing order" in od["repair_order"]
    assert "not pin holders" in od["evidence_scope"]
    assert "not holders" in rep["pins"]["closing_slot_evidence"]
    assert "Python program" in rep["pins"]["searched"]
    mk = (REPO / "Makefile").read_text()
    strong = mk.split("revenue-field-rehearsal-check:", 1)[1].split("\n\n", 1)[0]
    recipes = [ln.strip().lstrip("@") for ln in strong.splitlines() if ln.startswith("\t")]
    assert recipes == ["uv run python scripts/revenue_field_migration_rehearsal.py check"]
    # It must not be silently promoted to a receipt step while its pin census
    # still covers operational Python programs under results/ci/.
    assert "revenue-field-rehearsal-check" not in (REPO / "scripts/ci_validate.py").read_text()
