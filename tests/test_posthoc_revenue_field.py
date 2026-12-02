"""D124 (lane anchor-revenue-field-rootcause): the two revenue fields of a world.

The instrument tests use hand-written worlds of a few entries. The artifact
tests read the committed report and type no figure: every expectation is a
relation between two generated values. The live tests rebuild one world (the
one the report names) with the frozen generator and price it through both
entry points; they need no pool, no scan engine and no network."""
from __future__ import annotations

import importlib.util
import json
import re
import sys
from decimal import Decimal as D
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "results/v22_revenue_field/revenue_field.json"
SUMMARY = REPO / "results/v22_revenue_field/SUMMARY.md"


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


P = _load("posthoc_revenue_field")


@pytest.fixture(scope="module")
def art() -> dict:
    return json.loads(ART.read_text())


@pytest.fixture(scope="module")
def targets(art) -> list[dict]:
    """The worlds the report prices through both entry points."""
    return art["D_entry_points"]["worlds"]


@pytest.fixture(scope="module")
def rebuilt(art, targets, tmp_path_factory) -> list[tuple[dict, dict, dict]]:
    """(committed entry, measure_world now, price_world now) for each target world."""
    from malha.forge.generator import build_world, emit
    out = []
    for t in targets:
        spec = next(s for s in P._designs()[t["design"]] if s["seed"] == t["seed"])
        d = tmp_path_factory.mktemp("revfield") / f"seed{t['seed']}"
        emit(build_world(spec["seed"], defect_classes=spec["defect_classes"],
                         lexical_profile=spec["lexical_profile"]), d, scan_noise="clean")
        out.append((t, P.measure_world(spec), P.price_world(d)))
    return out


# ------------------------------------------------------------ the instrument

def _world(lctos: list[dict]) -> dict:
    return {"coa": [{"cod_cta": "3.01", "cod_nat": "04", "cta": "Receita de Vendas"},
                    {"cod_cta": "3.02", "cod_nat": "04", "cta": "Custo das Vendas"},
                    {"cod_cta": "1.01", "cod_nat": "01", "cta": "Clientes"}],
            "lctos": lctos}


def _sale(num: str, doc: str, vl: str, credit: str | None = None) -> dict:
    return {"num_lcto": num, "doc_id": doc,
            "lines": [{"cod_cta": "1.01", "dc": "D", "vl": D(vl)},
                      {"cod_cta": "3.01", "dc": "C", "vl": D(credit or vl)}]}


def test_revenue_by_entry_counts_only_the_revenue_accounts_net_of_debits():
    w = _world([_sale("000001", "NFE-1", "100.00"),
                {"num_lcto": "000002", "doc_id": None,
                 "lines": [{"cod_cta": "3.02", "dc": "D", "vl": D("40.00")},
                           {"cod_cta": "1.01", "dc": "C", "vl": D("40.00")}]},
                {"num_lcto": "000003", "doc_id": "NFE-1",
                 "lines": [{"cod_cta": "3.01", "dc": "D", "vl": D("30.00")},
                           {"cod_cta": "1.01", "dc": "C", "vl": D("30.00")}]}])
    assert P._revenue_by_entry(w) == {("000001", "NFE-1"): D("100.00"),
                                      ("000003", "NFE-1"): D("-30.00")}


def test_a_moved_entry_is_attributed_only_when_one_class_names_it():
    by_entry = [{"defect_class": "unbalanced_entry", "params": {"num_lcto": "000007"}}]
    by_doc = [{"defect_class": "unrecorded_nfe", "params": {"doc_id": "NFE-9"}}]
    assert P._owner(by_entry, "000007", "NFE-1") == "unbalanced_entry"
    assert P._owner(by_doc, "000001", "NFE-9") == "unrecorded_nfe"
    assert P._owner(by_entry + by_doc, "000001", "NFE-1") is None
    two = by_entry + [{"defect_class": "nfe_value_mismatch", "params": {"doc_id": "NFE-1"}}]
    assert P._owner(two, "000007", "NFE-1") is None      # two classes: not attributed


def _measured(seed: int, s: str, lf: str, exposure: list[dict]) -> dict:
    return {"seed": seed, "S": D(s), "L": D(lf), "signature": "x", "defects": [],
            "clean_build_fields_equal": True,
            "world_json_field_same_with_and_without_injection": True,
            "moves": [{"num_lcto": "000001", "doc_id": None,
                       "delta_brl": str(D(lf) - D(s)), "defect_class": "unbalanced_entry"}]
            if s != lf else [], "exposure": exposure}


def test_the_exposure_part_reports_exactly_the_defects_the_field_reaches():
    from malha.eval.loss import defect_exposure
    cases = []
    for cls, params in (("unbalanced_entry", {}), ("cutoff_violation", {"vl_doc": "900.00"})):
        d = {"defect_class": cls, "params": params}
        on_s, on_l = (defect_exposure(d, D(x), "neutral") for x in ("100000.00", "200000.00"))
        cases.append({"defect_class": cls, "basis": P_basis(cls), "on_world_json_field": str(on_s),
                      "on_company_json_field": str(on_l), "differs": on_s != on_l})
    worlds = {"confirmatory_601_660": [_measured(1, "100000.00", "200000.00", cases),
                                       _measured(2, "5.00", "5.00", cases[1:])]}
    out = P.part_exposure(worlds)["confirmatory_601_660"]
    hit = out["defects_whose_exposure_differs_between_the_fields"]
    assert [(h["seed"], h["defect_class"]) for h in hit] == [(1, "unbalanced_entry")]
    assert D(hit[0]["company_minus_world_brl"]) > 0
    assert out["differing_worlds_with_a_presentation_priced_defect"] == [1]
    assert P.target_worlds(worlds) == [("confirmatory_601_660", worlds["confirmatory_601_660"][0])]
    a = P.part_fields(worlds)["confirmatory_601_660"]
    assert a["worlds_where_the_fields_differ"] == 1
    assert a["differing_worlds_whose_difference_equals_the_moved_entries"] == 1


def P_basis(cls: str) -> str:
    from malha.eval.loss import CLASS_PRICING
    return CLASS_PRICING.get(cls, "presentation")


def test_rescoring_a_row_on_each_field_separates_rows_that_move_from_rows_that_do_not():
    defects = [{"defect_class": "unbalanced_entry", "params": {"num_lcto": "000001"},
                "anchors": [{"file": "ecd.txt", "record": "I250", "key": "000001"}]}]
    w = _measured(658, "100000.00", "200000.00", [])
    w["defects"] = defects
    from malha.eval.scorer import score
    stored = score(defects, [], D("100000.00"), "neutral")
    row = {"pool": "v22", "seed": 658, "noise": "clean", "arm": "file_as_is", "episode": 0,
           "_file": "x", "receita_bruta": "100000.00", "defects": defects, "findings": [],
           "neutral_loss": stored["expected_loss_brl"],
           **{k: stored[k] for k in ("tp", "fp", "fn")}}
    out = P.part_rows({"confirmatory_601_660": [w]}, [row])["confirmatory_601_660"]
    assert out["rows_whose_stored_loss_is_reproduced_on_the_world_json_field"] == 1
    assert out["rows_whose_stored_loss_is_reproduced_on_the_company_json_field"] == 0
    assert [m["missed_classes"] for m in out["moved_rows"]] == [["unbalanced_entry"]]
    assert out["of_those_rows_that_store_the_world_json_field"] == 1
    assert out["of_those_rows_that_store_the_company_json_field"] == 0


# ------------------------------------------------------------ the artifact

def test_summary_is_rendered_from_the_report_and_no_hashed_input_moved():
    assert P.check(recompute=False) == []
    assert SUMMARY.read_text() == P.render(json.loads(ART.read_text()))


def test_the_report_hashes_every_frozen_file_it_calls_and_reads(art):
    assert set(art["frozen_sources_sha256"]) == set(P.FROZEN_SOURCES)
    assert set(art["other_inputs_sha256"]) == set(P.OTHER_INPUTS)
    for p in ("src/malha/cli.py", "src/malha/eval/loss.py", "src/malha/eval/scorer.py",
              "src/malha/forge/generator.py"):
        assert p in art["frozen_sources_sha256"]
    for p in ("scripts/run_v2_ablation.py", "scripts/v3x_adoption.py", "CONTRACTS.md",
              P.ADOPTION, *P.ROW_FILES):
        assert p in art["other_inputs_sha256"]


def test_injection_is_the_only_source_of_the_difference(art):
    for v in art["A_fields"].values():
        assert v["worlds_where_a_build_without_injection_has_equal_fields"] == v["worlds"]
        assert v["worlds_where_injection_leaves_the_world_json_field_unchanged"] == v["worlds"]
        assert 0 < v["worlds_where_the_fields_differ"] < v["worlds"]
        assert (v["differing_worlds_whose_difference_equals_the_moved_entries"]
                == v["worlds_where_the_fields_differ"] == len(v["differing_worlds"]))
        for w in v["differing_worlds"]:
            assert "unattributed" not in w["moved_by_classes"]
            assert set(w["moved_by_classes"]) <= set(w["defect_classes_in_the_world"])


def test_every_committed_row_was_priced_on_the_world_json_field(art):
    for v in art["C_committed_rows"].values():
        n = v["committed_rows"]
        assert n > 0
        assert v["rows_that_store_the_world_json_field"] == n
        assert v["rows_whose_stored_loss_is_reproduced_on_the_world_json_field"] == n
        assert v["rows_whose_defects_are_the_rebuilt_world"] == n
        assert v["rows_whose_signature_is_the_rebuilt_world"] == v["rows_that_carry_a_world_signature"]
        assert (v["of_those_rows_that_store_the_world_json_field"]
                == v["rows_of_worlds_where_the_fields_differ"] > 0)
        assert v["of_those_rows_that_store_the_company_json_field"] == 0
        assert (v["rows_whose_stored_loss_is_reproduced_on_the_company_json_field"]
                == n - v["rows_whose_loss_moves_on_the_company_json_field"])


def test_the_rows_that_move_are_the_rows_that_miss_a_defect_the_field_reaches(art):
    for name, v in art["C_committed_rows"].items():
        reach = {(h["seed"], h["defect_class"]): D(h["company_minus_world_brl"])
                 for h in art["B_exposure"][name]["defects_whose_exposure_differs_between_the_fields"]}
        assert sorted({s for s, _ in reach}) == v["seeds_of_those_rows"]
        for m in v["moved_rows"]:
            missed = [reach[(m["seed"], c)] for c in m["missed_classes"] if (m["seed"], c) in reach]
            assert missed and sum(missed) == D(m["company_minus_world_brl"])
            assert D(m["stored_loss_brl"]) == D(m["on_world_json_field"])
        assert sum(D(c["company_minus_world_brl"])
                   for c in v["noise_arm_cells_whose_summed_loss_moves"]) == sum(
                       D(m["company_minus_world_brl"]) for m in v["moved_rows"])
    assert any(v["moved_rows"] for v in art["C_committed_rows"].values())


def test_the_registered_runner_reproduces_the_committed_rows_and_malha_eval_does_not(art, targets):
    assert targets, "the report names no world where the field reaches a loss"
    for t in targets:
        assert t["world_hash_equals_committed_pool_manifest"] is True
        reach = [h for h in art["B_exposure"][t["design"]]
                 ["defects_whose_exposure_differs_between_the_fields"] if h["seed"] == t["seed"]]
        gap = sum(D(h["company_minus_world_brl"]) for h in reach)
        differ = 0
        for v in t["arms"].values():
            assert v["counts_equal"] is True
            assert v["committed_clean_rows"] > 0
            assert v["registered_runner_equals_committed"] is True
            d = D(v["malha_eval_minus_registered_runner_brl"])
            assert d in (D(0), gap)
            assert v["malha_eval_equals_committed"] is (d == 0)
            differ += d != 0
        assert 0 < differ < len(t["arms"])   # the arms that miss the defect, and not the one that finds it


def test_the_anchor_rows_adoption_json_did_not_reproduce_are_exactly_the_rows_that_move(art):
    e = art["E_adoption_anchor"]
    adoption = json.loads((REPO / P.ADOPTION).read_text())
    assert e["X1_anchor_in_that_file"] is adoption["retroactive_readings"]["X1_anchor"] is False
    assert e["every_unreproduced_row_is_a_row_that_moves_on_the_company_json_field"] is True
    assert sum(d["not_reproduced_in_that_file"] for d in e["designs"].values()) > 0
    for d in e["designs"].values():
        assert d["not_reproduced_in_that_file"] == d["clean_rows_that_move_on_the_company_json_field"]
        # that file's frozen-side totals are the committed rows summed on the company.json field
        assert d["arms_whose_total_in_that_file_equals_the_company_json_sum"] == len(e["arms"])
        moved_arms = {t["arm"] for t in d["those_rows"]}
        for arm, t in d["pool_totals_clean"].items():
            assert t["that_file_equals_world_json_sum"] is (arm not in moved_arms)


def test_the_reader_list_is_the_tree_and_the_two_entry_points_are_on_opposite_sides(art):
    f = art["F_readers"]
    assert f == P.part_readers()
    s = {r["file"] for r in f["read_world_json_truth_fields_receita_bruta"]}
    lf = {r["file"] for r in f["read_company_json_receita_bruta_periodo"]}
    assert "scripts/run_v2_ablation.py" in s and "scripts/run_v2_ablation.py" not in lf
    assert {"src/malha/cli.py", "scripts/v3x_adoption.py"} <= lf
    assert not ({"src/malha/cli.py", "scripts/v3x_adoption.py"} & s)
    assert f["contracts_md_lines_naming_receita_bruta_periodo"]
    assert f["contracts_md_lines_naming_truth_fields"] == []


def test_the_prose_that_cites_the_report_types_no_count_and_says_what_the_report_says(art, targets):
    """README, COVERAGE and RED-TEAM point at the generated summary; the figures stay there.
    Each says the field reaches a loss in one confirmatory world; the report must say so too."""
    paras = []
    for rel, start in (("README.md", "**A world carries its gross revenue twice"),
                       ("docs/COVERAGE.md", "## Fine-base coverage")):
        text = (REPO / rel).read_text()
        assert start in text, rel
        assert "results/v22_revenue_field/SUMMARY.md" in text[text.index(start):]
        paras.append((rel, text[text.index(start):].split("\n\n")[0 if rel == "README.md" else 1]))
    row = [ln for ln in (REPO / "docs/RED-TEAM.md").read_text().splitlines()
           if "v22_revenue_field" in ln]
    assert len(row) == 1 and P.DECISION in row[0]
    paras.append(("docs/RED-TEAM.md", row[0].split("|", 3)[3]))     # without the date and attack cells
    for rel, para in paras:
        assert P.DECISION in para, rel
        stripped = re.sub(r"`[^`]*`|D\d{3}|v2\.2", "", para)
        assert not re.search(r"\d", stripped), (rel, re.findall(r"\S*\d\S*", stripped))
    # "one confirmatory world", "one injected defect", "no registered number changes"
    assert [t["design"] for t in targets] == ["confirmatory_601_660"]
    hits = [h for v in art["B_exposure"].values()
            for h in v["defects_whose_exposure_differs_between_the_fields"]]
    assert len(hits) == 1 and hits[0]["seed"] == targets[0]["seed"]
    for v in art["C_committed_rows"].values():
        assert set(v["seeds_of_those_rows"]) <= {targets[0]["seed"]}
        assert v["rows_whose_stored_loss_is_reproduced_on_the_world_json_field"] == v["committed_rows"]


def test_decision_entry_exists_is_dated_post_hoc_and_has_a_reversal_clause(art):
    assert art["decision"] == P.DECISION and art["lane"] == P.LANE
    text = (REPO / "docs/DECISIONS.md").read_text()
    heads = [m for m in re.finditer(r"^## (D\d{3}) .*$", text, re.MULTILINE) if P.LANE in m.group(0)]
    assert len(heads) == 1
    m = heads[0]
    assert m.group(1) == P.DECISION and "POST HOC" in m.group(0)
    assert re.search(r"\(\d{4}-\d{2}-\d{2}\)$", m.group(0))
    body = text[m.end():]
    nxt = re.search(r"^## D\d{3}", body, re.MULTILINE)
    body = body[:nxt.start()] if nxt else body
    for needle in ("**Reversal.**", "**What it does not show.**", "scripts/posthoc_revenue_field.py",
                   "results/v22_revenue_field/SUMMARY.md", "Figures are generated"):
        assert needle in body, needle
    # the entry carries no amount: a decimal figure in it would be a transcribed number
    assert not re.search(r"\d+\.\d{2}\b", re.sub(r"`[^`]*`", "", body))


def test_the_make_targets_run_this_script():
    mk = (REPO / "Makefile").read_text()
    for target, arg in (("revenue-field", "run"), ("revenue-field-check", "--check")):
        m = re.search(rf"^{target}:.*\n\t(.*)$", mk, re.MULTILINE)
        assert m and m.group(1).endswith(f"scripts/posthoc_revenue_field.py {arg}")
        assert target in mk.split("\n\n")[0]            # .PHONY


# ------------------------------------------------------------ live, one world

def test_the_rebuilt_world_has_the_committed_fields_moves_and_exposure(art, rebuilt):
    for t, m, _ in rebuilt:
        assert str(m["S"]) == t["world_json_truth_fields_receita_bruta"]
        assert str(m["L"]) == t["company_json_receita_bruta_periodo"]
        assert m["clean_build_fields_equal"] and m["world_json_field_same_with_and_without_injection"]
        com = next(w for w in art["A_fields"][t["design"]]["differing_worlds"]
                   if w["seed"] == t["seed"])
        assert m["moves"] == com["ledger_entries_that_moved_the_revenue_accounts"]
        assert sum(D(x["delta_brl"]) for x in m["moves"]) == m["L"] - m["S"]
        hit = [e for e in m["exposure"] if e["differs"]]
        com_hit = [h for h in art["B_exposure"][t["design"]]
                   ["defects_whose_exposure_differs_between_the_fields"] if h["seed"] == t["seed"]]
        assert [(e["defect_class"], e["on_world_json_field"], e["on_company_json_field"])
                for e in hit] == [(h["defect_class"], h["on_world_json_field"],
                                   h["on_company_json_field"]) for h in com_hit]


def test_malha_eval_and_the_registered_runner_price_the_same_world_as_the_report_says(rebuilt):
    for t, _, p in rebuilt:
        assert p["world_json_truth_fields_receita_bruta"] == t["world_json_truth_fields_receita_bruta"]
        assert p["company_json_receita_bruta_periodo"] == t["company_json_receita_bruta_periodo"]
        for arm, v in p["arms"].items():
            com = t["arms"][arm]
            assert v["malha_eval_loss_brl"] == com["malha_eval_loss_brl"]
            assert v["registered_runner_loss_brl"] == com["registered_runner_loss_brl"]
            assert v["tp_fp_fn"] == com["tp_fp_fn"]
            assert [v["registered_runner_loss_brl"]] == com["committed_loss_brl"]
