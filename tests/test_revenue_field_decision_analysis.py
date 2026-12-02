"""Lane revenue-field-decision-analysis: the revenue-field choice measured on
the legacy pool, under every loss profile and on every registered world where
the fields differ.

No figure is typed: every expectation is a relation between generated values,
or between the report and the committed files it reads. Nothing here rebuilds
the report (`make revenue-field-decision-check` does); the tests read the
committed files and score committed rows with the frozen scorer."""
from __future__ import annotations

import hashlib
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


A = _load("revenue_field_decision_analysis")


@pytest.fixture(scope="module")
def rep() -> dict:
    return json.loads((REPO / A.OUT).read_text())


def test_the_committed_files_are_the_renderings_and_the_inputs_are_unchanged():
    assert A.check(recompute=False) == []


def test_nothing_is_applied_or_decided():
    assert not (REPO / "src/malha/eval/revenue.py").exists()
    assert not (REPO / "migration/revenue_field_draft/OWNER_DECISION.json").exists()
    for name in ("W", "C"):
        text = (REPO / A.PATHS_DIR / f"PATH_{name}.md").read_text()
        assert "DRAFT" in text.splitlines()[0]
    assert not list((REPO / A.PATHS_DIR).glob("*.patch"))      # the patches stay the D136 draft's


def test_the_script_is_not_a_reader_the_committed_reports_would_have_to_list():
    """D124 lists every script that reads a field by literal key, and D136 hashes
    that list. This script reads the fields through the D124 script's function."""
    F = _load("posthoc_revenue_field")
    src = (REPO / A.SCRIPT).read_text()
    assert not F.READS_S.search(src) and not F.READS_L.search(src)
    assert "measure_world" in src


def test_the_registered_designs_agree_with_the_committed_report(rep):
    a = rep["agreement_with_the_committed_report"]
    assert a["the_same_rows_and_differences"] and a["the_same_worlds_and_fields"]
    assert a["moved_rows_of_the_registered_designs_here"] == a["moved_rows_in_the_report"]


def test_every_moved_row_is_the_committed_line_and_moves_under_the_frozen_scorer(rep):
    from malha.eval.scorer import score
    worlds = {(pool, w["seed"]): w for pool, p in rep["worlds"].items() for w in p["differing_worlds"]}
    lines = {}
    moved = rep["rows"]["moved_rows"]
    assert moved
    for m in moved:
        if m["file"] not in lines:
            lines[m["file"]] = (REPO / m["file"]).read_text().splitlines()
        ln = lines[m["file"]][m["line"] - 1]
        assert hashlib.sha256(ln.encode()).hexdigest() == m["line_sha256"]
        r = json.loads(ln)
        assert (r["seed"], r["arm"], r["noise"]) == (m["seed"], m["arm"], m["noise"])
        w = worlds[(m["pool"], m["seed"])]
        assert D(r["receita_bruta"]) == D(w["world_json_field"])
        s = score(r["defects"], r["findings"], D(w["world_json_field"]), "neutral")
        lf = score(r["defects"], r["findings"], D(w["company_json_field"]), "neutral")
        delta = D(str(lf["expected_loss_brl"])) - D(str(s["expected_loss_brl"]))
        assert delta == D(m["company_minus_world_brl"]) != 0
        assert m["missed_presentation_classes"]


def test_group_counts_are_consistent(rep):
    moved = rep["rows"]["moved_rows"]
    for g in rep["rows"]["by_file_and_pool"]:
        mine = [m for m in moved if (m["file"], m["pool"]) == (g["file"], g["pool"])]
        assert len(mine) == g["rows_whose_loss_moves"] <= g["rows_of_a_differing_world"] <= g["rows"]
        assert g["rows"] + g["lines_without_defects_findings_and_revenue"] \
            + g["rows_whose_world_is_not_rebuilt"] == g["lines"]
        assert sum((D(m["company_minus_world_brl"]) for m in mine), D(0)) == D(g["sum_of_moves_brl"])
        assert g["stored_loss_reproduced_on_the_world_json_field"] \
            + g["stored_loss_not_given_on_the_world_json_field"] == g["carry_a_stored_loss"]
    by_world = rep["rows"]["moved_rows_by_world"]
    assert sum(x["rows_that_move"] for x in by_world) == len(moved)


def test_a_row_moves_only_in_a_world_with_a_differing_miss_price(rep):
    ok = {(pool, w["seed"]) for pool, p in rep["worlds"].items() for w in p["differing_worlds"]
          if w["defects_whose_miss_price_differs"]}
    assert {(m["pool"], m["seed"]) for m in rep["rows"]["moved_rows"]} <= ok
    for p in rep["worlds"].values():
        assert set(p["seeds_with_a_defect_whose_miss_price_differs"]) \
            <= set(p["seeds_where_the_fields_differ"])


def test_the_legacy_contrasts_are_the_committed_block(rep):
    c = rep["legacy_contrasts"]
    committed = json.loads((REPO / c["analysis"]).read_text())[c["block"]]
    assert c["contrasts_in_the_block"] == len(committed)
    assert c["contrasts_recomputed"] + c["contrasts_not_recomputed"] == len(committed)
    for x in c["contrasts_that_move"]:
        assert committed[x["contrast"]]["point"] == x["committed_point"]
        assert committed[x["contrast"]]["ci95"] == x["committed_ci95"]


def test_the_recommendation_is_computed_from_the_conditions(rep, monkeypatch):
    da = rep["decision_analysis"]
    cond, rec = da["conditions"], da["recommendation"]
    assert da["the_checks_hold"] == all(cond[k] for k in da["the_checks_the_analysis_rests_on"])
    if rec["state"] == "recommendation":
        assert da["the_checks_hold"]
        assert cond["path_W_default_reproduces_every_committed_row_priced"]
        assert not cond["path_C_default_reproduces_every_committed_row_priced"]
    else:
        assert rec["at_the_next_authorised_edit_of_src"] is None
    # a condition that fails is reported, not dropped
    assert "every_stored_loss_is_reproduced_on_the_world_json_field" in cond
    assert da["evidence_that_is_insufficient"]
    # the reading turns when a check it rests on fails
    monkeypatch.setattr(A, "_json", lambda rel: json.loads((REPO / rel).read_text()))
    groups = json.loads(json.dumps(rep["rows"]["by_file_and_pool"]))
    groups[0]["stored_loss_given_on_the_company_json_field_only"] = 1
    turned = A.part_decision(rep["worlds"], {**rep["rows"], "by_file_and_pool": groups},
                             rep["legacy_pool"], rep["legacy_contrasts"], rep["paths"])
    assert turned["recommendation"]["state"] == "insufficient"


def test_the_paths_were_priced_on_every_registered_world_where_the_fields_differ(rep):
    p = rep["paths"]
    want = {(pool, s) for pool, x in rep["worlds"].items() if pool != A.LEGACY_POOL
            for s in x["seeds_where_the_fields_differ"]}
    assert {(x["pool"], x["seed"]) for x in p["worlds"]} == want
    assert p["emitted_world_hash_equals_the_committed_pool_manifest"] == len(want)
    for v in p["variants"].values():
        assert v["rows"] == len(want) * len(p["arms"])
        assert len(v["rows_the_runner_default_does_not_reproduce"]) \
            == v["rows"] - v["runner_default_gives_the_committed_loss"]

