"""Lane revenue-field-migration-decision-deepening: consequences, attacks, rollback and
the executed no-adoption decision of the revenue-field choice.

No figure is typed: every expectation is a relation between generated values, or
between the report and the committed files it reads. Nothing here builds a world or
scores a row (`make revenue-field-deepening-check` does). The census of the report
(readers, prose, printed amounts) is taken again on this tree, which takes seconds, and
the last part of this file changes the tree that census sees: records of a later closing
order, a lane document, a record that names the revenue.

Fixing a stale census: `make revenue-field-deepening`, then commit the three files."""
from __future__ import annotations

import copy
import importlib.util
import json
import os
import random
import shutil
import subprocess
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


def _git_file_modes(*pathspec: str) -> dict[str, int]:
    """The permission shape git tracks for these files: the executable bit, nothing else."""
    p = subprocess.run(["git", "ls-files", "-s", "-z", "--", *pathspec], cwd=REPO,
                       capture_output=True, check=True)
    out = {}
    for row in p.stdout.decode().split("\0"):
        if not row:
            continue
        meta, rel = row.split("\t", 1)
        out[rel] = 0o755 if meta.split(None, 1)[0] == "100755" else 0o644
    return out


def _canonicalize_copy_modes(root: Path, modes: dict[str, int]) -> None:
    """Put a scratch copy in git's permission shape; bytes are not touched.

    A checkout can carry group-write or other umask bits that git neither records nor
    restores, and `git apply` writes the files it touches in git's shape. The rollback
    manifest compares modes, so a copy that inherits the checkout's incidental bits cannot
    be restored to them. This is done in the test, not in the program: the bytes of
    `scripts/revenue_field_decision_deepening.py` are the ones the closed-head experiment
    of `scripts/lane_check_tier.py` saw hold (D371)."""
    for dirpath, dirs, files in os.walk(root, followlinks=False):
        for n in dirs:
            p = Path(dirpath) / n
            if not p.is_symlink():
                p.chmod(0o755)
        for n in files:
            p = Path(dirpath) / n
            if not p.is_symlink():
                p.chmod(modes.get(p.relative_to(root).as_posix(), 0o644))


def _scratch_copy(scratch: Path, name: str) -> Path:
    root = G._copy(O, scratch, name)
    _canonicalize_copy_modes(
        root, _git_file_modes("src", "scripts/run_v2_ablation.py", "CONTRACTS.md", O.DRAFT))
    return root


def test_scratch_copy_permissions_are_gits_shape_not_the_checkouts(tmp_path, monkeypatch):
    """A group-writable checkout must not make rollback impossible to validate."""
    fake = tmp_path / "checkout"
    shutil.copytree(REPO / "src", fake / "src",
                    ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"))
    (fake / "scripts").mkdir()
    shutil.copy2(REPO / "scripts/run_v2_ablation.py", fake / "scripts/run_v2_ablation.py")
    shutil.copy2(REPO / "CONTRACTS.md", fake / "CONTRACTS.md")
    shutil.copytree(REPO / O.DRAFT, fake / O.DRAFT)
    for p in fake.rglob("*"):
        if p.is_symlink():
            continue
        p.chmod(0o775 if p.is_dir() else 0o664)
    monkeypatch.setattr(G, "REPO", fake)
    monkeypatch.setattr(O, "REPO", fake)
    root = G._copy(O, tmp_path, "copy")
    assert any(p.stat().st_mode & 0o020 for p in root.rglob("*") if p.is_file() and not p.is_symlink())
    _canonicalize_copy_modes(root, {})
    for p in root.rglob("*"):
        if p.is_symlink():
            continue
        assert p.stat().st_mode & 0o777 == (0o755 if p.is_dir() else 0o644)
    start = G._manifest(root)
    assert G._adopt(O, root, "W")
    assert G._take_back(O, root, "W")
    assert G._manifest(root) == start


def test_execute_in_a_scratch_copy_refuses_an_applied_option_and_passes_after_rollback(pkg, tmp_path):
    root = _scratch_copy(tmp_path, "copy")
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


# ---------------------------------------------------------------------------
# the census and the closing order (wave-14 lane revenue-field-deepening-census-fix)
# ---------------------------------------------------------------------------

def _load_ci(name: str):
    key = f"_malha_test_rf_deepening_ci_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "results" / "ci" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


EA = _load_ci("evidence_atomicity")
PLAIN = "# a record\n\nNothing here is about the two figures.\n"


REAL_TRACKED, REAL_TEXT = G._tracked, G._text


def _tree(monkeypatch, add: dict | None = None, drop=(), order=None):
    """The tree the census sees, with files added (name -> text), dropped, or listed in another
    order. Each call starts from the real tree, not from an earlier call's."""
    add = add or {}
    real = REAL_TRACKED()
    here = set(real)
    names = [f for f in real if f not in drop] + [f for f in add if f not in here]
    if order:
        names = order(names)

    def tracked(*pathspec):
        # the readers and the training part ask by pathspec
        return REAL_TRACKED(*pathspec) if pathspec else list(names)

    monkeypatch.setattr(G, "_tracked", tracked)
    monkeypatch.setattr(G, "_text", lambda rel: add[rel] if rel in add else REAL_TEXT(rel))


def _records_of(wave: str) -> dict:
    """Every prose file a closing order of `wave` may write (the order's own list), and the
    prose the earlier waves left in their slot directories."""
    exact, prefixes = EA.closing_writes(wave)
    names = [x for x in exact if x.endswith(G.PROSE_SUFFIXES)]
    names += [f"{pre}walk-1/NOTE.md" for pre in prefixes]
    names += [f"{EA.CI}{wave}/README.md", f"{EA.CI}final_head/{wave}/FINAL_HEAD_EVIDENCE.md",
              f"{EA.CI}final_head_tests/{wave}/FINAL_HEAD_TESTS.md"]
    return {n: PLAIN for n in names}


@pytest.fixture(scope="module")
def amounts(rep) -> list:
    return rep["consequences"]["printed_amounts"]["amounts"]


def test_the_census_of_the_report_is_this_trees(rep):
    """Tier 1. What `make revenue-field-deepening-census-check` runs; fails on a stale census."""
    assert G.check_census(rep) == []


def test_the_prefix_left_out_is_the_slot_the_closing_order_writes(rep):
    assert G.CLOSING_SLOT == EA.CI
    for wave in ("w13", "w14", "w99"):
        exact, prefixes = EA.closing_writes(wave)
        assert all(x.startswith(G.CLOSING_SLOT) for x in (*exact, *prefixes))
    pr, pa = rep["consequences"]["prose"], rep["consequences"]["printed_amounts"]
    assert pr["not_counted"]["prefix"] == pa["not_counted_prefix"] == G.CLOSING_SLOT
    assert f"`{G.CLOSING_SLOT}`" in (REPO / G.DOC).read_text().split("### 2.2")[1].split("### 2.3")[0]
    # nothing of the census is under it, and the amounts searched for are the ones counted
    assert not [f for f in G._prose_files() if f.startswith(G.CLOSING_SLOT)]
    assert not [f["file"] for f in pr["files"] if f["file"].startswith(G.CLOSING_SLOT)]
    assert not [h["file"] for h in pa["places"] if h["file"].startswith(G.CLOSING_SLOT)]
    assert len(pa["amounts"]) == pa["amounts_looked_for"]
    # the slot is not empty on this tree, so the exclusion is doing something
    assert G._slot_prose() and set(G._slot_prose()) | set(G._prose_files()) == set(G._all_prose())


def test_programs_under_the_slot_are_still_read(rep):
    """Only prose is left out. A program under results/ci/ is a program."""
    py = G._tracked("*.py")
    assert any(f.startswith(G.CLOSING_SLOT) for f in py)
    assert rep["consequences"]["readers"]["python_files_read"] == len(py)


def test_the_closing_order_of_wave_13_did_not_move_the_census(rep, monkeypatch):
    """What staled the report at the wave-13 head: the two records its order added."""
    added = [f"{EA.CI}W13_CLOSING.md", f"{EA.CI}W13_CLOSING_OUTCOME.md"]
    assert set(added) <= set(G._tracked())
    _tree(monkeypatch, drop=set(added))
    assert G.part_prose() == rep["consequences"]["prose"]
    assert len(G._slot_prose()) == len([f for f in G._all_prose() if f.startswith(EA.CI)])


def test_records_of_later_closing_orders_do_not_move_the_census(rep, monkeypatch):
    add = {}
    for wave in ("w14", "w15", "w16"):                            # one order after another
        add.update(_records_of(wave))
        _tree(monkeypatch, add=add)
        assert G.part_prose() == rep["consequences"]["prose"]
        assert G.slot_findings([]) == []
    assert len(add) >= 3 * 5
    assert G.check_census(rep) == []                              # and the whole of tier 1, once


def test_the_census_does_not_depend_on_the_order_files_are_listed_or_added(rep, monkeypatch):
    lane = {"docs/W14_A_LANE_DOCUMENT.md": PLAIN}
    records = _records_of("w14")
    seen = []
    for add in ({**lane, **records}, {**records, **lane}):        # lane first, order first
        for order in (None, lambda xs: list(reversed(xs)), lambda xs: random.Random(14).sample(xs, len(xs))):
            _tree(monkeypatch, add=add, order=order)
            seen.append((G._prose_files(), G._slot_prose(), G.part_prose()))
    assert all(x == seen[0] for x in seen)
    # the records changed nothing; the lane document did, by one file
    _tree(monkeypatch, add=lane)
    assert G.part_prose() == seen[0][2]
    assert seen[0][2]["prose_files_read"] == rep["consequences"]["prose"]["prose_files_read"] + len(lane)


def test_a_file_outside_the_slot_stales_tier_one_and_is_named(rep, monkeypatch):
    """The exclusion is the slot and nothing else: a lane document moves the census, and
    tier 1 says so, also when it comes with the records of an order."""
    for add in ({"docs/W14_A_LANE_DOCUMENT.md": PLAIN},
                {"docs/W14_A_LANE_DOCUMENT.md": PLAIN, **_records_of("w14")}):
        _tree(monkeypatch, add=add)
        bad = G.check_census(rep)
        assert bad and all("make revenue-field-deepening" in b for b in bad)
        assert any("prose.prose_files_read" in b for b in bad)
        assert any("printed_amounts.prose_files_searched" in b for b in bad)


@pytest.mark.parametrize("name", ["results/ci.md", "results/ci_notes/W14_CLOSING.md", "docs/results/ci/W14_CLOSING.md",
                                  "results/CI/W14_CLOSING.md", "results/release/W14_CLOSING.md", "W14_CLOSING.md"])
def test_a_path_that_only_looks_like_the_slot_is_counted(name, rep, monkeypatch):
    _tree(monkeypatch, add={name: PLAIN})
    assert name in G._prose_files() and name not in G._slot_prose()
    assert G.part_prose()["prose_files_read"] == rep["consequences"]["prose"]["prose_files_read"] + 1


def test_a_file_outside_the_slot_that_names_the_revenue_or_prints_an_amount_is_seen(rep, amounts, monkeypatch):
    printed = min(G._renderings(G.D(amounts[0]["committed"])).values())
    _tree(monkeypatch, add={"docs/W14_A_LANE_DOCUMENT.md": f"# x\n\nThe gross revenue is one of two figures.\n\n{printed} BRL\n"})
    bad = " ".join(G.check_census(rep))
    assert "prose.files_with_a_line_that_names_the_revenue" in bad
    assert "printed_amounts.places_an_amount_is_printed" in bad


def _naming_lines() -> list[str]:
    return [f"the key {G.TF} of a world", f"the key {G.RBP} of a company", f"the key {G.RB} alone",
            "the flag --revenue-field of the draft", "A receita bruta do período.", "the Gross Revenue",
            "which revenue field is meant"]


@pytest.mark.parametrize("i", range(7))
def test_a_closing_record_that_names_the_revenue_fails_and_is_listed(i, rep, amounts, monkeypatch):
    line = _naming_lines()[i]
    name = f"{EA.CI}W14_CLOSING.md"
    _tree(monkeypatch, add={**_records_of("w14"), name: f"# record\n\n{line}\n"})
    found = G.slot_findings(amounts)
    assert found == [f"{name}:3 names the revenue and is under {G.CLOSING_SLOT}, which the census does not count"]
    assert G.part_prose() == rep["consequences"]["prose"]         # it is not counted
    bad = G.check_census(rep)                                     # and it is not hidden
    assert found[0] in bad
    assert any("does not say what is found" in b for b in bad)


def test_every_expression_of_the_census_has_a_line_in_the_test_above():
    pats = G._revenue_patterns()
    assert len(_naming_lines()) >= len(pats)
    assert all(any(p.search(ln) for ln in _naming_lines()) for p in pats.values())
    assert not any(p.search(PLAIN) for p in pats.values())


def test_a_closing_record_that_prints_an_amount_fails_and_is_listed(rep, amounts, monkeypatch):
    name = f"{EA.CI}W14_CLOSING_OUTCOME.md"
    for kind, printed in sorted(G._renderings(G.D(amounts[0]["committed"])).items())[:3]:
        _tree(monkeypatch, add={name: f"# record\n| loss | {printed} |\n"})
        found = G.slot_findings(amounts)
        assert len(found) == 1 and found[0].startswith(f"{name}:2 prints `{printed}`")
        assert found[0] in G.check_census(rep)
    _tree(monkeypatch, add={name: f"# record\n| loss | {printed} |\n"})
    assert G.slot_findings([]) == []                              # no amount looked for, none found


def test_no_rebuild_and_no_edit_of_the_report_makes_such_a_record_pass(rep, amounts, monkeypatch):
    name = f"{EA.CI}W14_CLOSING.md"
    _tree(monkeypatch, add={name: "# record\n\nthe gross revenue\n"})
    found = G.slot_findings(amounts)
    # what a build on that tree writes: the finding and a condition that does not hold
    rebuilt = copy.deepcopy(rep)
    rebuilt["found_under_the_closing_slot"] = found
    rebuilt["conditions"][G.SLOT_CONDITION] = False
    assert G.check_census(rebuilt) == found
    # a report edited to say nothing was found
    assert found[0] in G.check_census(rep)
    # a report that says the record is fine because it was counted somewhere else
    moved = copy.deepcopy(rep)
    moved["consequences"]["prose"]["not_counted"]["prefix"] = "results/"
    assert G.check_census(moved) != []
    # and on the tree as it is, a report that says something was found is not the tree's
    monkeypatch.undo()
    assert any("does not say what is found" in b for b in G.check_census(rebuilt))


def test_the_condition_is_in_the_report_and_the_build_derives_it_from_the_findings(rep):
    assert rep["found_under_the_closing_slot"] == [] and rep["conditions"][G.SLOT_CONDITION] is True
    src = (REPO / G.SCRIPT).read_text()
    assert "in_slot = slot_findings(cands)" in src and "SLOT_CONDITION: not in_slot" in src
    assert '"found_under_the_closing_slot": in_slot' in src
    assert f"| {G.SLOT_CONDITION} | yes |" in (REPO / G.DOC).read_text()


def test_a_report_with_the_census_of_the_wave_13_head_is_stale(rep):
    """The numbers the verifier saw differ by: the files of the slot counted in."""
    old = copy.deepcopy(rep)
    n = len(G._slot_prose())
    old["consequences"]["prose"]["prose_files_read"] += n
    old["consequences"]["printed_amounts"]["prose_files_searched"] += n
    bad = " ".join(G.check_census(old))
    assert "prose.prose_files_read" in bad and "printed_amounts.prose_files_searched" in bad


def test_a_report_built_before_the_two_tiers_is_refused_not_passed(rep, tmp_path, monkeypatch):
    old = copy.deepcopy(rep)
    del old["consequences"]["prose"]["not_counted"]
    assert G.check_census(old) and "before the census had two tiers" in G.check_census(old)[0]
    del old["consequences"]["printed_amounts"]["amounts"]
    assert "before the census had two tiers" in G.check_census(old)[0]


def test_the_makefile_has_the_census_tier_and_both_tiers_call_the_same_script():
    mk = (REPO / "Makefile").read_text()
    assert "\nrevenue-field-deepening-census-check:" in mk
    body = mk.split("\nrevenue-field-deepening-census-check:")[1].split("\n\n")[0]
    assert f"{G.SCRIPT} check --no-recompute" in body
    phony = mk.split(".PHONY:")[1].split("\n\n")[0]
    assert "revenue-field-deepening-census-check" in phony
