"""Lane `h5-semantic-decomposition-deepening`: the H5 margin as a date-format component,
a semantic component and an interaction, with controls, a framing table and guards.

The analysis itself (a few bootstrap streams) is committed in
`results/v22_h5_interaction/h5_interaction.json` and rebuilt by `make
h5-interaction-check`; these tests read the committed artifact, recompute the framing,
the guards and every mutation in memory, and hold the decision entry to the build."""
from __future__ import annotations

import copy
import importlib.util
import json
import re
import sys
from decimal import Decimal
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
LANE = "lane `h5-semantic-decomposition-deepening`"


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


I = _load("posthoc_h5_interaction")


@pytest.fixture(scope="module")
def art() -> dict:
    return json.loads(I.OUT.read_text())


def test_status_inputs_and_registered_h5_are_untouched(art):
    assert art["status"] == "post_hoc" and art["schema"] == I.SCHEMA
    assert "H5 as registered is unchanged" in art["not_a_registered_reading"]
    for v in art["inputs"].values():                      # the inputs are the committed files
        assert I.T.sha256_file(REPO / v["path"]) == v["sha256"], v["path"]
    reg = json.loads((REPO / "results/v22/registered_analysis.json").read_text())
    p = reg["hypotheses"]["H5"]["primary"]
    assert art["registered_h5"]["ci95"] == p["ci95"]
    assert abs(art["registered_h5"]["point"] - p["point"]) < 1e-6
    assert art["registered_h5"]["status"] == "registered (H5)"


def test_the_date_component_and_the_two_measured_cells_are_d150s(art):
    d150 = json.loads(I.CF_ART.read_text())["normalisation_only"]["decomposition"]["terms"]
    f = art["factorial"]
    assert f["components"]["terms"]["date_format"] == d150["parser_term"]
    assert f["cells"]["frozen|as_run"] == d150["registered_margin"]
    assert f["cells"]["tolerant|as_run"] == d150["residual"]
    assert f["components"]["terms"]["remainder"] == f["cells"]["tolerant|credited"]
    rp = f["components"]["remainder_parts"]
    assert rp["recall_date_class"] == d150["residual_recall_surface_form"]
    assert rp["recall_classes_not_reworded"] == d150["residual_recall_other"]
    assert rp["false_positives"] == d150["residual_false_positives"]


def test_the_components_sum_to_the_registered_margin(art):
    t = art["factorial"]["components"]["terms"]
    total = sum(Decimal(str(t[k]["point"])) for k in t)
    assert abs(total - Decimal(str(art["registered_h5"]["point"]))) < Decimal("1e-6")
    rp = art["factorial"]["components"]["remainder_parts"]
    assert abs(sum(v["point"] for v in rp.values()) - t["remainder"]["point"]) < 1e-6
    iw = art["factorial"]["components"]["interaction_by_world"]
    assert iw["n_worlds"] == art["cell"]["n_worlds"] > 0
    assert (iw["n_worlds_zero"] == iw["n_worlds"]) == (Decimal(iw["largest_absolute"]) == 0)


def test_the_semantic_level_is_declared_an_assumption_everywhere(art):
    lv = art["factorial"]["levels"]
    assert lv["date"]["status"].startswith("measured")
    assert lv["semantic"]["status"].startswith("assumed reference level")
    assert "not an arm" in art["factorial"]["what"]
    assert any("arithmetic on the ledger" in x for x in art["limits"])
    md = I.SUMMARY.read_text()
    assert md.count("assumed level") >= 3
    # no arm of the cell is a floor repaired for the reworded semantics: the arms with rows
    # are the registered ones and the date-floor variants, by name
    arms = lv["semantic"]["arms_with_rows_in_the_h5_cell"]
    assert art["cell"]["tolerant_floor"] in arms and art["cell"]["agent"] in arms
    assert not [a for a in arms if "semantic" in a or "lexicon" in a]


def test_the_sweep_starts_at_the_measured_series_and_is_monotone(art):
    sw = art["semantic_repair_sweep"]
    assert len(sw["series"]["registered_margin"]["grid"]) == sw["rho_grid_steps"] + 1
    f = art["factorial"]["cells"]
    for name, cell in (("registered_margin", "frozen|as_run"), ("residual", "tolerant|as_run")):
        g = sw["series"][name]["grid"]
        assert g[0]["rho"] == "0" and g[0]["ci95"] == f[cell]["ci95"]
        assert g[0]["decision"] == f[cell]["decision"]
        pts = [q["point"] for q in g]
        assert pts == sorted(pts, reverse=True)           # more credit never helps the agent
    last = sw["series"]["registered_margin"]["grid"][-1]
    assert last["rho"] == "1"                             # full credit is the factorial's cell
    assert all(abs(x - y) < 1e-6
               for x, y in zip(last["ci95"], f["frozen|credited"]["ci95"], strict=True))
    d150 = json.loads(I.CF_ART.read_text())["semantic_only"]["contrast"]
    assert sw["series"]["semantic_slice"]["grid"][0]["ci95"] == d150["ci95"]


def test_world_level_controls_and_family(art):
    wl = art["world_level_interaction"]
    assert (wl["n_worlds_with_date_defect"] + wl["n_worlds_without_date_defect"]
            == art["cell"]["n_worlds"])
    fam = wl["family"]
    mech = set(fam["excluded_as_mechanical"])
    assert mech == {"terms|parser_term", "terms|registered_margin"}
    keys = {f"{sec}|{k}" for sec in ("terms", "agent_recall", "balance_of_the_halves")
            for k in wl[sec]}
    assert set(fam["p"]) == keys - mech and fam["n_comparisons"] == len(fam["p"])
    for k, p in fam["p"].items():                         # Holm never lowers a p
        assert fam["p_holm"][k] >= p - 1e-12
    assert fam["smallest_p_holm"] == min(fam["p_holm"].values())
    # the excluded comparisons are excluded because they are fixed, and say so in the table
    assert "by construction" in I.SUMMARY.read_text()


def test_wording_by_kind_has_the_control_and_agrees_with_d150(art):
    wk = art["wording_by_kind"]
    assert set(wk["agent"]["recall"]) == set(I.KINDS)
    for pool in ("original", "reworded"):
        assert wk["pools"][pool]["defects_by_kind"]["other"] > 0     # the control is not empty
    d150 = json.loads(I.CF_ART.read_text())["semantic_only"]["recall_under_both_wordings"]
    for by in ("count", "exposure"):
        mine = wk["agent"]["recall"]["semantic"][by]
        for w in ("original", "reworded"):
            assert abs(mine[w]["point"] - d150["agent"][by][w]["point"]) < 1e-12
        for w in ("original", "reworded"):
            assert wk["frozen_floor_points"]["semantic"][by][w] == d150["frozen_floor"][w][by]
    did = wk["agent"]["change_less_the_change_of_the_classes_not_reworded"]
    for k in ("surface_form", "semantic"):
        for by in ("count", "exposure"):
            ch = lambda kind, by=by: wk["agent"]["recall"][kind][by][
                "change_reworded_minus_original"]["point"]
            assert abs(did[k][by]["point"] - (ch(k) - ch("other"))) < 1e-12


def test_framing_is_recomputed_from_the_fields_and_equals_the_declared_statuses(art):
    again = I.framing(art)
    assert again == art["framing"]["sentences"]
    assert {f["id"] for f in again} == set(I.DECLARED)
    for f in again:
        assert f["status"] in I.STATUSES and f["status"] == f["declared"], f["id"]
    # nothing is promoted: no sentence about a repaired rule or the assumed level is `licensed`
    by = {f["id"]: f["status"] for f in again}
    assert by["agent_has_a_semantic_advantage_over_a_repaired_rule"] == "not_measured"
    assert by["margin_rests_on_the_parser_alone"] != "licensed"
    assert by["agent_beats_the_floor_with_both_repairs"] != "licensed"


def test_every_guard_holds_and_an_unreadable_field_is_a_guard_that_does_not_hold(art):
    rep = I.guard_report(art)
    assert [r["id"] for r in rep] == [r["id"] for r in art["guards"]["report"]]
    assert all(r["holds"] for r in rep)
    assert {r["kind"] for r in rep} <= set(I.GUARD_KINDS)
    empty = I.guard_report({})
    assert not any(r["holds"] for r in empty)
    assert all(r["unreadable"] for r in empty if r["id"] != I.FD)
    assert all(f["status"] == "unreadable" for f in I.framing({})
               if f["id"] != "agent_has_a_semantic_advantage_over_a_repaired_rule")
    text = I.guard_failure_text(empty)
    assert text.startswith("prose guard: ") and "new dated entry" in text


def test_every_mutation_is_the_committed_one_and_as_declared(art):
    base = {k: v for k, v in art.items() if k != "guard_sensitivity"}
    again = json.loads(I.P._json(I.sensitivity(copy.deepcopy(base))))
    assert again == art["guard_sensitivity"]
    gs = art["guard_sensitivity"]
    assert gs["every_mutation_as_declared"] and gs["expectations_declared_after_the_first_build"]
    assert gs["guards_without_a_single_field_mutation_that_stops_them"] == []
    assert (gs["sentences_without_a_mutation_that_moves_their_status"]
            == gs["sentences_whose_status_no_field_can_move"])
    for r in gs["mutations"]:
        if r["group"] == "tolerated":
            assert r["outcome"] == "accepted" and not r["sentences_whose_status_changes"]
        else:
            assert r["outcome"] == "requires_rewording", r["id"]
    assert copy.deepcopy(base) == base                    # the mutations edit copies only


def test_no_count_guard_holds_over_nothing(art):
    for path in ("factorial.components.interaction_by_world",
                 "world_level_interaction.controls.parser_term_zero_without_date_defect",
                 "factorial.controls.tolerant_floor_differs_on_date_defects_only"):
        x = copy.deepcopy(art)
        d = I._get(x, path)
        for k in d:
            if isinstance(d[k], int):
                d[k] = 0
        bad = {r["id"] for r in I.guard_report(x) if not r["holds"]}
        assert bad & {"no_interaction_in_any_world", "parser_term_zero_without_date_defect",
                      "tolerant_floor_differs_on_date_defects_only"}, path


def test_summary_is_the_artifact_rendered(art):
    assert I.SUMMARY.read_text() == I.summary_md(art)
    assert I.SUMMARY.read_text().startswith("# POST HOC")


def test_script_types_no_result_figure():
    src = (REPO / "scripts/posthoc_h5_interaction.py").read_text()
    code = re.sub(r'"""(?s:.*?)"""', "", src, count=1)
    # the only decimals in the code are the design thresholds and interval levels
    allowed = {"0.5", "0.025", "0.975", "0.75", "0.0", "1.0", "1e-9", "1e-12"}
    found = set(re.findall(r"(?<![\w.])\d+\.\d+(?![\w.])|\d+e-\d+", code))
    assert found <= allowed, found - allowed


def test_decision_entry_is_post_hoc_and_carries_no_result_figure():
    text = (REPO / "docs/DECISIONS.md").read_text()
    heads = [ln for ln in text.splitlines() if ln.startswith("## D") and LANE in ln]
    assert len(heads) == 1 and "POST HOC" in heads[0]
    body = text[text.index(heads[0]):]
    nxt = re.search(r"\n## D\d+", body[10:])
    body = body[:nxt.start() + 10] if nxt else body
    for needle in ("post hoc", "Reversal clause", "No frozen", "not an arm",
                   "results/v22_h5_interaction/h5_interaction.json",
                   "scripts/posthoc_h5_interaction.py", "not measured",
                   "registered H5", "requires rewording"):
        assert needle in body, needle
    # every sentence id and every guard id the build has is named in the entry
    for f in I.FRAMING:
        assert f"`{f['id']}`" in body, f["id"]
    for g in I.GUARDS:
        assert f"`{g['id']}`" in body, g["id"]
    # the artifact is cited instead of the value: no decimal, percentage or BRL amount
    prose = re.sub(r"`[^`]*`", "", body)
    assert not re.search(r"\d+[.,]\d+|\d\s?%|BRL\s?\d", prose)


def test_makefile_and_handoff_name_the_targets():
    mk = (REPO / "Makefile").read_text()
    assert "\nh5-interaction:" in mk and "\nh5-interaction-check:" in mk
    assert "scripts/posthoc_h5_interaction.py --check" in mk
    assert "h5-interaction-check" in (REPO / "docs/HANDOFF.md").read_text()
