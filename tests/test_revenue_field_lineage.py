"""Lane revenue-field-owner-decision-deepening: the lineage of the two revenue
fields, the census of committed priced rows and the staged draft.

No figure is typed: every expectation is a relation between generated values,
or between the report and the committed files it reads. Nothing here rebuilds
the report (`make revenue-field-lineage-check` does)."""
from __future__ import annotations

import copy
import importlib.util
import json
import random
import sys
from decimal import Decimal as D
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


G = _load("revenue_field_lineage")


@pytest.fixture(scope="module")
def rep() -> dict:
    return json.loads((REPO / G.OUT).read_text())


def test_the_committed_files_are_the_renderings_and_the_inputs_are_unchanged():
    assert G.check(recompute=False) == []


def test_nothing_is_applied_or_decided(rep):
    assert not (REPO / G.NEW_FILE).exists()
    assert not (REPO / G.OWNER_DECISION).exists()
    assert not list((REPO / G.STAGED_DIR).glob("*.patch"))
    assert "DRAFT" in (REPO / G.STAGED).read_text().splitlines()[0]
    assert json.loads((REPO / G.LABELS).read_text())["status"] == "draft"
    assert rep["reading"]["decided"] is False
    assert rep["legal"]["reviewed_by_a_tax_professional"] is False


def test_the_script_is_not_a_reader_the_committed_reports_would_have_to_list():
    F = _load("posthoc_revenue_field")
    src = (REPO / G.SCRIPT).read_text()
    assert not F.READS_S.search(src) and not F.READS_L.search(src)


def test_the_statute_excerpt_is_the_page_the_d101_report_read(rep):
    ex = json.loads((REPO / G.STATUTE).read_text())
    d101 = json.loads((REPO / G.ART12).read_text())["statute"]
    assert ex["page_sha256"] == d101["page_sha256"]
    assert ex["art_12_item_I"] == d101["item_I"].rstrip(";")
    assert all(G.BASE_PHRASE in ex[f"art_12_item_{k}"] for k in ("I", "II", "III"))
    assert rep["legal"]["the_article_names_a_file_or_record_for_the_base"] is False


def test_the_filing_table_agrees_with_its_rows(rep):
    fl = rep["filings"]
    for w in fl["differing_worlds"]:
        assert D(w["world_json"]) != D(w["company_json"])
        assert D(w["company_minus_world"]) == D(w["company_json"]) - D(w["world_json"])
    for pool, c in fl["pools"].items():
        assert c["fields_differ"] == sum(w["pool"] == pool for w in fl["differing_worlds"])
        assert c["seeds_equal_the_d151_list_of_differing_worlds"]
    # a condition is the count it summarises, in both directions
    n = sum(c["worlds"] for c in fl["pools"].values())
    assert fl["conditions"]["every_ecd_revenue_figure_is_the_company_json_field_in_every_world"] == (
        sum(c["every_ecd_figure_equals_company_json"] for c in fl["pools"].values()) == n)


def test_one_differing_world_rendered_again_gives_the_report_row(rep):
    """A registered world is built and rendered here, outside the script's probe."""
    row = next(w for w in rep["filings"]["differing_worlds"] if w["pool"] == "v22")
    spec = next(s for s in G.registered_specs()["v22"] if s["seed"] == row["seed"])
    got = G._probe(REPO, {"worlds": [spec]})["worlds"][0]
    assert G._money(got["S"]) == row["world_json"] and G._money(got["L"]) == row["company_json"]
    for k in G.FIGURES:
        assert G._money(got["filings"][k]) == row[k]


def test_the_census_adds_up_and_contains_the_d151_rows(rep):
    cs = rep["census"]
    t = cs["totals"]
    assert t["priced_rows"] == sum(f["priced_rows"] for f in cs["files"])
    assert t["priced_rows"] == t["store_a_revenue"] + t["store_no_revenue"]
    assert set(cs["d151_files"]) <= {f["file"] for f in cs["files"]}
    an = json.loads((REPO / G.ANALYSIS).read_text())
    assert t["loss_moves_and_is_in_the_d151_list"] == len(an["rows"]["moved_rows"])
    new = [m for m in cs["moved_rows_outside_the_d151_files"] if m["a_line_no_d151_file_holds"]]
    assert len(new) == cs["moved_lines_no_d151_file_holds"]
    for m in new[:5]:                      # the line is where the report says, by hash
        line = (REPO / m["file"]).read_text().splitlines()[m["line"] - 1]
        assert G._sha(line.encode())[:12] == m["line_sha256"]


def test_a_moved_row_outside_d151_moves_under_the_frozen_scorer(rep):
    from malha.eval.scorer import score
    new = [m for m in rep["census"]["moved_rows_outside_the_d151_files"] if m["a_line_no_d151_file_holds"]]
    assert len(new) == rep["census"]["moved_lines_no_d151_file_holds"]
    for m in new[:1]:
        _rescore(rep, m, score)


def _rescore(rep, m, score):
    r = json.loads((REPO / m["file"]).read_text().splitlines()[m["line"] - 1])
    w = next(x for x in rep["filings"]["differing_worlds"] if (x["pool"], x["seed"]) == (m["pool"], m["seed"]))
    a = score(r["defects"], r["findings"], D(w["world_json"]))
    b = score(r["defects"], r["findings"], D(w["company_json"]))
    assert G._money(D(str(b["expected_loss_brl"])) - D(str(a["expected_loss_brl"]))) == m["difference_brl"]


def test_the_reading_withdraws_when_a_condition_fails(rep):
    f = json.loads(json.dumps(rep["filings"]))
    f["conditions"]["every_ecd_revenue_figure_is_the_company_json_field_in_every_world"] = False
    out = G.part_insufficient(rep["legal"], f, rep["census"], rep["v1"], rep["reversibility"])
    assert out["the_two_fields_are_the_two_filings"] is False and out["decided"] is False
    v1 = {**rep["v1"], "any_world_identified": True}
    out = G.part_insufficient(rep["legal"], rep["filings"], rep["census"], v1, rep["reversibility"])
    assert not any(x.startswith("The v1 tables") for x in out["evidence_that_is_insufficient"])


def test_reversibility_conditions_are_what_the_options_say(rep):
    rv = rep["reversibility"]
    assert rv["conditions"]["every_option_reverses_to_a_byte_identical_tree"] == all(
        o["tree_after_reversal_is_byte_identical_to_the_start"] and o["every_patch_reverses"]
        for o in rv["options"].values())
    assert all(G.NEW_FILE in o["files_created"] for o in rv["options"].values())


# ---------------------------------------------------------------------------
# the row census and the closing order (wave-15 lane revenue-field-lineage-rebuild-tier-repair)
# ---------------------------------------------------------------------------


def _load_ci(name: str):
    key = f"_malha_test_rf_lineage_ci_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "results" / "ci" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


EA = _load_ci("evidence_atomicity")
REAL_GIT, REAL_RECORDS = G._git, G._records


def _closing_records(wave: str) -> dict[str, list[dict]]:
    """JSON files a closing order of `wave` may write (its own exact list, plus rows under
    the walk prefix), with no priced row in them."""
    exact, prefixes = EA.closing_writes(wave)
    names = [x for x in exact if x.endswith((".json", ".jsonl"))]
    for pre in prefixes:
        names += [f"{pre}walk-1/superseded-slot/validation_receipt.json",
                  f"{pre}walk-2/failed-local_receipt/rows.jsonl"]
    return {n: [] for n in names}


def _tree(monkeypatch, add: dict[str, list[dict]] | None = None, drop=(), order=None):
    """The tree the census sees, without writing a file: files added as parsed rows,
    dropped, or returned by git in another order. Each call starts from the real tree."""
    add = add or {}
    real = REAL_GIT("ls-files", G.ROW_ROOT).split()
    names = [f for f in real if f not in drop] + [f for f in add if f not in real]
    if order:
        names = order(names)

    def git(*args):
        if args == ("ls-files", G.ROW_ROOT):
            return "\n".join(names) + "\n"
        return REAL_GIT(*args)

    def records(rel):
        if rel in add:
            for i, r in enumerate(add[rel], 1):
                yield i, json.dumps(r, separators=(",", ":")) if rel.endswith(".jsonl") else None, r
        else:
            yield from REAL_RECORDS(rel)

    monkeypatch.setattr(G, "_git", git)
    monkeypatch.setattr(G, "_records", records)


def test_the_census_of_the_report_is_this_trees(rep):
    """Tier 1. What `make revenue-field-lineage-census-check` runs; fails on a stale row census."""
    assert G.check_census(rep) == []


def test_the_closing_slot_left_out_is_the_slot_the_closing_order_writes(rep):
    assert G.CLOSING_SLOT == EA.CI
    for wave in ("w14", "w15", "w99"):
        exact, prefixes = EA.closing_writes(wave)
        assert all(x.startswith(G.CLOSING_SLOT) for x in (*exact, *prefixes))
    cs = rep["census"]
    assert cs["closing_slot"]["prefix"] == cs["closing_slot"]["prefix"] == G.CLOSING_SLOT
    assert cs["closing_slot"]["read_not_counted"] is True
    assert not [f for f in G._row_files() if f.startswith(G.CLOSING_SLOT)]
    assert G._closing_slot_files()                          # the exclusion is doing something here
    assert rep["census"]["conditions"][G.SLOT_CONDITION] is True


def test_records_of_later_closing_orders_do_not_move_the_census(rep, monkeypatch):
    """Mutation/ordering control: wave-14 records, then two later orders, one after another."""
    add = {}
    for wave in ("w14", "w15", "w16"):
        add.update(_closing_records(wave))
        _tree(monkeypatch, add=add)
        assert G.check_census(rep) == []
    for wave in ("w14", "w15", "w16"):
        assert any(f"walks/{wave}" in name for name in add)


def test_removing_the_actual_wave14_closing_files_does_not_move_the_census(rep, monkeypatch):
    """The order runs after the lane checks either way: presence or absence of its slot files
    is not the row census."""
    drop = set(G._closing_slot_files())
    assert drop
    _tree(monkeypatch, drop=drop)
    assert G.check_census(rep) == []


def test_no_row_artifacts_and_file_order_do_not_move_the_census(rep, monkeypatch):
    """The wave-14 failure mode was a count of JSON files. A no-row artifact is not a row
    census change, in either insertion order and in reverse or shuffled git order."""
    lane = {"results/w15_lane/no_rows.json": []}
    records = _closing_records("w14")
    orders = (None, lambda xs: list(reversed(xs)), lambda xs: random.Random(14).sample(xs, len(xs)))
    seen = []
    for add in ({**lane, **records}, {**records, **lane}):
        for order in orders:
            _tree(monkeypatch, add=add, order=order)
            seen.append(json.loads(G._dump(G.part_census(G.worlds_from_report(rep)))))
    assert all(x == seen[0] for x in seen)
    assert seen[0] == rep["census"]
    assert G.check_census(rep) == []


def test_a_priced_row_outside_the_slot_stales_tier_one(rep, monkeypatch):
    row = {"expected_loss_brl": "1.00"}
    _tree(monkeypatch, add={"results/w15_lane/priced.jsonl": [row]})
    bad = G.check_census(rep)
    assert bad and any("the row census" in b and "make revenue-field-lineage" in b for b in bad)
    assert not any("under results/ci/" in b for b in bad)


def test_a_priced_row_under_the_slot_is_not_hidden_and_no_rebuild_makes_it_pass(rep, monkeypatch):
    row = {"expected_loss_brl": "1.00"}
    name = "results/ci/walks/w14/walk-9/priced.jsonl"
    _tree(monkeypatch, add={name: [row]})
    assert name not in G._row_files() and name in G._closing_slot_files()
    bad = G.check_census(rep)
    assert any(b.startswith(f"{name}:1 is a priced row under {G.CLOSING_SLOT}") for b in bad)
    # What a rebuild on that tree writes: the row and a false condition. It still fails,
    # because the point of the guard is that the exclusion must not hide it.
    rebuilt = copy.deepcopy(rep)
    rebuilt["census"] = json.loads(G._dump(G.part_census(G.worlds_from_report(rep))))
    assert rebuilt["census"]["conditions"][G.SLOT_CONDITION] is False
    assert any("is a priced row under" in b for b in G.check_census(rebuilt))


def test_a_report_before_the_two_tiers_is_refused_not_passed(rep):
    old = copy.deepcopy(rep)
    old["_schema"] = "malha-revenue-field-lineage-1"
    assert G.check_census(old) and "two-tier census" in G.check_census(old)[0]
    old = copy.deepcopy(rep)
    del old["filings"]["world_fields"]
    assert G.check_census(old) and "two tiers" in G.check_census(old)[0]


def test_the_artifact_says_when_it_is_current_and_when_it_is_historical(rep):
    st = rep["evidence_status"]
    assert st["registered"] is False and st["repair_lane"] == G.CENSUS_LANE
    assert "current reproducible exploratory evidence" in st["status"]
    assert "historical support" in st["historical_when"]
    doc = (REPO / G.DOC).read_text()
    assert "**Current or historical.**" in doc
    assert "not current evidence" in doc and "Priced rows found there" in doc


def test_the_makefile_has_the_census_tier_and_both_tiers_call_the_same_script():
    mk = (REPO / "Makefile").read_text()
    assert "\nrevenue-field-lineage-census-check:" in mk
    body = mk.split("\nrevenue-field-lineage-census-check:")[1].split("\n\n")[0]
    assert f"{G.SCRIPT} check --no-recompute" in body
    phony = mk.split(".PHONY:")[1].split("\n\n")[0]
    assert "revenue-field-lineage-census-check" in phony
