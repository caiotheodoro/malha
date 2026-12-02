"""D131 (lane revenue-field-owner-decision): the owner's package for the
revenue-field choice.

No figure is typed: every expectation is a relation between generated values,
or between the package and the two committed reports it reads. One test
rebuilds the package (scratch copies of the source, one world, the draft gate
test under each option); it needs no pool, no scan engine and no network."""
from __future__ import annotations

import hashlib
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


P = _load("revenue_field_owner_decision")


@pytest.fixture(scope="module")
def pkg() -> dict:
    return json.loads((REPO / P.PACKAGE).read_text())


@pytest.fixture(scope="module")
def field() -> dict:
    return json.loads((REPO / P.FIELD_REPORT).read_text())


# ---- nothing is applied -----------------------------------------------------

def test_no_draft_patch_is_applied_to_the_tree(pkg, field):
    assert not (REPO / P.NEW_FILE).exists()
    assert not (REPO / "tests" / P.GATE_TEST).exists()
    pinned = {**field["frozen_sources_sha256"], **field["other_inputs_sha256"]}
    for rel in P.TOUCHED:
        now = hashlib.sha256((REPO / rel).read_bytes()).hexdigest()
        assert now == pkg["inputs_sha256"][rel] == pinned[rel], rel


def test_there_is_no_owner_decision_written_by_a_script():
    assert not (REPO / P.OWNER_DECISION).exists()
    assert P.check_owner_decision((REPO / P.PACKAGE).read_text()) == []


def test_the_template_is_not_a_valid_decision(tmp_path, monkeypatch):
    text = (REPO / P.PACKAGE).read_text()
    tpl = P.decision_template(text)
    (tmp_path / "migration/revenue_field_draft").mkdir(parents=True)
    monkeypatch.setattr(P, "REPO", tmp_path)
    path = tmp_path / P.OWNER_DECISION
    path.write_text(json.dumps(tpl))
    assert len(P.check_owner_decision(text)) == 3       # option, decided_by, date
    path.write_text(json.dumps({**tpl, "option": "W", "decided_by": "a person",
                                "date": "a date"}))
    assert P.check_owner_decision(text) == []
    assert P.check_owner_decision(text + " ") != []     # another package
    (tmp_path / "src/malha/eval").mkdir(parents=True)
    (tmp_path / P.NEW_FILE).write_text("")
    assert P.check_owner_decision(text) == []
    path.write_text(json.dumps({**tpl, "option": "K", "decided_by": "a person",
                                "date": "a date"}))
    assert P.check_owner_decision(text) != []           # applied, but K was chosen
    path.unlink()
    assert P.check_owner_decision(text) != []           # applied, nothing on file


# ---- the package against the committed reports -------------------------------

def test_document_is_the_rendering_and_inputs_are_current():
    assert P.check(recompute=False) == []


def test_affected_rows_are_the_reports_and_are_where_the_package_says(pkg, field):
    files = {rel: (REPO / rel).read_text().splitlines() for rel in P.ROW_FILES}
    for name, d in pkg["affected"]["designs"].items():
        c = field["C_committed_rows"][name]
        rows = d["rows_whose_loss_moves"]
        assert len(rows) == d["report_rows_whose_loss_moves"] == len(c["moved_rows"])
        assert d["committed_rows_located_here"] == d["committed_rows"] == c["committed_rows"]
        assert (d["rows_whose_stored_revenue_is_not_the_company_json_field"]
                == d["report_rows_of_worlds_where_the_fields_differ"])
        world = {w["seed"]: w for w in d["worlds_where_the_fields_differ"]}
        seen = set()
        for r in rows:
            line = files[r["file"]][r["line"] - 1]
            assert hashlib.sha256(line.encode()).hexdigest() == r["line_sha256"]
            row = json.loads(line)
            assert (row["pool"], row["seed"], row["noise"], row["arm"]) == (
                r["pool"], r["seed"], r["noise"], r["arm"])
            assert str(row["neutral_loss"]) == r["stored_neutral_loss_brl"] \
                == r["report_stored_loss_brl"]
            assert row["receita_bruta"] == world[r["seed"]]["world_json"]
            assert "receita_field" not in row and not r["row_names_its_field"]
            seen.add((r["file"], r["line"]))
        assert len(seen) == len(rows)
        differing = {e["seed"] for e in d["defects_whose_exposure_differs"]}
        assert {r["seed"] for r in rows} <= differing


def test_readers_split_by_what_the_mechanism_patch_touches(pkg):
    rd = pkg["readers"]
    routed = {x["file"] for k in ("read_world_json_field", "read_company_json_field")
              for x in rd[k] if x["routed_by_the_mechanism_patch"]}
    assert routed == set(pkg["patches"][P.MECHANISM]["paths"]) - {P.NEW_FILE}
    assert routed == set(P.TOUCHED) - {"CONTRACTS.md"}
    assert not routed & set(rd["readers_the_draft_does_not_route"])


def test_every_file_that_pins_a_touched_file_is_listed(pkg):
    for rel in (P.FIELD_REPORT, P.BASE_REPORT):
        text = (REPO / rel).read_text()
        for touched, files in pkg["pinned_by"].items():
            assert (pkg["inputs_sha256"][touched] in text) == (rel in files), (rel, touched)


# ---- the draft, as measured -------------------------------------------------

def test_patches_apply_and_touch_only_what_they_say(pkg):
    allowed = {*P.TOUCHED, P.NEW_FILE}
    for name, p in pkg["patches"].items():
        assert p["applies_to_a_copy_of_the_tree"], name
        assert set(p["paths"]) <= allowed, name
        assert p["sha256"] == pkg["inputs_sha256"][f"{P.DRAFT}/{name}"]
    assert pkg["patches"][P.MECHANISM]["creates"] == [P.NEW_FILE]
    contract = [n for n in pkg["patches"] if n.startswith("contracts_")]
    assert all(pkg["patches"][n]["paths"] == ["CONTRACTS.md"] for n in contract)
    assert sorted(contract) == sorted(o["contract_patch"] for o in P.OPTIONS.values()
                                      if o["contract_patch"])


def test_the_world_is_the_committed_one_and_the_frozen_source_is_as_reported(pkg, field):
    m = pkg["measured"]
    assert m["world"]["world_hash_equals_committed_pool_manifest"]
    t = next(w for w in field["D_entry_points"]["worlds"] if w["seed"] == m["world"]["seed"])
    fz = m["variants"]["frozen"]
    assert fz["malha_imported_from_the_variant"] and not fz["accepts_revenue_field"]
    for arm, v in t["arms"].items():
        assert fz["malha_eval"]["default"]["loss_brl"][arm] == v["malha_eval_loss_brl"]
        assert fz["registered_runner"]["default"]["loss_brl"][arm] == \
            v["registered_runner_loss_brl"]
        assert m["committed_clean_loss_brl"][arm] == v["committed_loss_brl"]


def test_the_mechanism_alone_changes_no_default_output(pkg):
    v = pkg["measured"]["variants"]["B"]
    assert v["malha_imported_from_the_variant"] and v["accepts_revenue_field"]
    c = v["compared"]
    assert c["malha_eval_default_output_identical_to_frozen"]
    assert c["runner_default_rows_identical_to_frozen"]
    assert not c["entry_points_agree_by_default"]
    assert v["draft_gate_test"]["failed"] == ["test_defaults_agree"]


@pytest.mark.parametrize("name", ["B", "W", "C"])
def test_one_field_gives_one_price_through_both_entry_points(pkg, name):
    v = pkg["measured"]["variants"][name]
    assert v["compared"]["same_field_same_price_through_both_entry_points"]
    com = pkg["measured"]["committed_clean_loss_brl"]
    for ep in ("malha_eval", "registered_runner"):
        assert {a: [x] for a, x in v[ep]["world_json"]["loss_brl"].items()} == com
        assert v[ep]["world_json"]["loss_brl"] != v[ep]["company_json"]["loss_brl"]
    g = v["draft_gate_test"]
    assert g["could_be_collected"] and g["errors"] == 0 and not g["skipped"]
    assert set(g["failed"]) <= {"test_defaults_agree"}


def test_w_and_c_close_the_gap_from_opposite_sides(pkg):
    vs = pkg["measured"]["variants"]
    w, c = vs["W"]["compared"], vs["C"]["compared"]
    assert w["entry_points_agree_by_default"] and c["entry_points_agree_by_default"]
    assert not vs["W"]["draft_gate_test"]["failed"] and not vs["C"]["draft_gate_test"]["failed"]
    # W: every default is the committed loss; the runner's rows are byte-identical
    assert not w["malha_eval_default_arms_not_equal_to_committed"]
    assert not w["runner_default_arms_not_equal_to_committed"]
    assert w["runner_default_rows_identical_to_frozen"]
    assert not w["malha_eval_default_output_identical_to_frozen"]
    # C: `malha eval` is byte-identical; the runner stops reproducing the moving arms
    assert c["malha_eval_default_output_identical_to_frozen"]
    assert not c["runner_default_rows_identical_to_frozen"]
    moving = {r["arm"] for d in pkg["affected"]["designs"].values()
              for r in d["rows_whose_loss_moves"] if r["noise"] == "clean"
              and r["seed"] == pkg["measured"]["world"]["seed"]}
    assert set(c["runner_default_arms_not_equal_to_committed"]) == moving
    assert set(vs["frozen"]["compared"]["malha_eval_default_arms_not_equal_to_committed"]) \
        == moving


def test_a_row_names_its_field_exactly_off_the_historical_one(pkg):
    hist = {"malha_eval": "company_json", "registered_runner": "world_json"}
    default = {"B": hist, "W": dict.fromkeys(hist, "world_json"),
               "C": dict.fromkeys(hist, "company_json")}
    for name, by_ep in default.items():
        v = pkg["measured"]["variants"][name]
        for ep, d in by_ep.items():
            for asked, p in v[ep].items():
                f = d if asked == "default" else asked
                assert p["receita_field_in_rows"] == (["None"] if f == hist[ep] else [f])


def test_options_table_follows_from_the_measurement(pkg):
    o, a = pkg["options"], pkg["affected"]
    assert set(o) == set(P.OPTIONS) and not o["K"]["edits_frozen_files"]
    assert all(x["committed_rows_repriced"] == 0 for x in o.values())
    moving = sum(len(d["rows_whose_loss_moves"]) for d in a["designs"].values())
    for k in ("K", "B", "W"):
        assert o[k]["committed_rows_a_default_runner_rerun_would_not_reproduce"] == 0
    assert o["C"]["committed_rows_a_default_runner_rerun_would_not_reproduce"] == moving
    assert all(x["a_flag_reproduces_the_committed_rows"] for x in o.values())
    assert not o["K"]["draft_gate_test_collects"]
    r = pkg["lane_recommendation"]
    assert r["now"] in o and r["at_the_next_edit_of_src"] in o and r["against"]


# ---- live: the package is what the script writes now -----------------------------

def test_package_is_rebuilt_identically(tmp_path):
    assert (REPO / P.PACKAGE).read_text() == P._dump(P.build())
