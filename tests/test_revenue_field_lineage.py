"""Lane revenue-field-owner-decision-deepening: the lineage of the two revenue
fields, the census of committed priced rows and the staged draft.

No figure is typed: every expectation is a relation between generated values,
or between the report and the committed files it reads. Nothing here rebuilds
the report (`make revenue-field-lineage-check` does)."""
from __future__ import annotations

import importlib.util
import json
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
