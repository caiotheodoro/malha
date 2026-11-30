"""Sensitivity of the benign-texture false-positive count (D059-texture-fp).

Committed rows and inventories only: no world, no model. The D058 reading is
the fixed point; every other reading must nest around it."""
from __future__ import annotations

import copy
import importlib.util
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
V22 = REPO / "results" / "v22"
AGENT = "agent_v2_fixed+glm-flash|clean"


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


X = _load("build_v22_texture_fp")
H = X.H

TEX = {"decoy_receipt": ["TRAVEL-000001"], "paraphrased_purchase_danfe": ["NFE-000010"],
       "benign_canhoto_stamp": ["NFE-000020-CANH"], "benign_narration_suffix": ["000077"]}


def _f(cls, *cits):
    return {"defect_class": cls, "citations": [dict(zip(("file", "key"), c)) for c in cits]}


@pytest.fixture(scope="module")
def built():
    return json.loads(json.dumps(X.analyse(), sort_keys=True))


@pytest.fixture(scope="module")
def inputs():
    rows = X.R.load_pool_rows(V22 / "episodes_v22.jsonl")[X.POOL]
    tex = json.loads(H.TEXTURE.read_text())["seeds"]
    scans = json.loads(X.SCANS.read_text())["cells"][f"{X.POOL}|mild_scan"]
    return rows, tex, scans


def test_artifact_markdown_and_table_are_current(built):
    assert built == json.loads(X.OUT.read_text())
    assert X.MD.read_text() == X.markdown(built)
    assert X.TABLE.read_text() == X.table(built)
    assert built["status"] == "post_hoc" and "post hoc" in X.MD.read_text().splitlines()[1]
    assert "post hoc" in X.TABLE.read_text().splitlines()[0]


def test_d058_reading_is_reproduced_for_every_arm(built):
    old = json.loads(X.H5.read_text())["texture"]
    assert set(built["by_arm_noise"]) == set(old["by_arm_noise"])
    for key, v in built["by_arm_noise"].items():
        o = old["by_arm_noise"][key]
        assert v["fp_total"] == o["fp_total"]
        assert v["d058_same_class"] == o["fp_on_texture_matched_class"]
        assert v["d058_any_class"] == o["fp_on_texture_any_class"]
    p = built["agent"]["primary"]
    o = old["by_arm_noise"][AGENT]
    assert (p["rule"], p["scope"], p["scorer_mode"]) == ("d058", "same_class", "permissive")
    assert p["findings"] == o["fp_on_texture_matched_class"]
    assert p["findings_by_kind"] == o["matched_class_by_kind"]
    assert built["items_in_slice"] == old["items_in_slice"]
    assert built["agent"]["grid"]["d058|same_class|permissive"]["findings"] == p["findings"]


def test_readings_nest(built):
    g, modes = built["agent"]["grid"], built["scorer_modes"]
    for mode in modes:
        fp = built["agent"]["fp_total_by_scorer_mode"][mode]
        for rule in X.RULES:
            n = {s: g[f"{rule}|{s}|{mode}"] for s in X.SCOPES}
            assert n["same_class"]["findings"] <= n["same_or_sibling_class"]["findings"] \
                <= n["any_class"]["findings"] <= fp
            assert n["same_class"]["findings"] <= n["any_reworded_class"]["findings"] \
                <= n["any_class"]["findings"]
            for v in n.values():
                assert v["false_positives_considered"] == fp
                assert sum(v["findings_by_kind"].values()) >= v["findings"] >= v["worlds_with_one"]
                assert v["items"] == sum(v["items_by_kind"].values())
        for s in X.SCOPES:
            base = g[f"d058|{s}|{mode}"]["findings"]
            for narrower in ("scan_file_only", "first_citation", "first_three_citations"):
                assert g[f"{narrower}|{s}|{mode}"]["findings"] <= base
            assert g[f"first_citation|{s}|{mode}"]["findings"] \
                <= g[f"first_three_citations|{s}|{mode}"]["findings"]
            assert g[f"linked_document|{s}|{mode}"]["findings"] >= base
            assert g[f"scan_file_only|{s}|{mode}"]["findings_by_kind"]["benign_narration_suffix"] == 0
    lo, hi = built["agent"]["range_same_class"]
    assert lo <= built["agent"]["primary"]["findings"] <= hi
    drop = built["agent"]["without_false_positives_citing_a_defect_anchor"]
    for key, v in drop.items():
        assert v["findings"] <= g[f"{key}|permissive"]["findings"]
        assert v["false_positives_considered"] == (
            built["agent"]["fp_total_by_scorer_mode"]["permissive"]
            - built["agent"]["false_positives_citing_a_defect_anchor"])


def test_citation_rules_on_hand_built_findings():
    scan = _f("x", ("docs/scans/NFE-000010.png", "000010"))
    assert X.cited_items(scan, TEX) == {("paraphrased_purchase_danfe", "NFE-000010")}
    assert X.cited_items(scan, TEX) == X.cited_items(scan, TEX, "scan_file_only")
    # the EFD record of the same NF-e: not a citation under D058, one under linked_document
    efd = _f("x", ("efd_contrib.txt", "000010"))
    assert X.cited_items(efd, TEX) == set()
    assert X.cited_items(efd, TEX, "linked_document") == {("paraphrased_purchase_danfe", "NFE-000010")}
    assert X.cited_items(_f("x", ("efd_contrib.txt", "000020")), TEX, "linked_document") == {
        ("benign_canhoto_stamp", "NFE-000020-CANH")}
    assert X.cited_items(_f("x", ("docs/nfe/NFE-000010.xml", "")), TEX, "linked_document") == {
        ("paraphrased_purchase_danfe", "NFE-000010")}
    # an entry number is not an NF-e number: a ledger key never resolves to a scan
    assert X.cited_items(_f("x", ("ecd.txt", "000010")), TEX, "linked_document") == set()
    assert X.cited_items(_f("x", ("postings.txt", "000020")), TEX, "linked_document") == set()
    # narrations: ledger files only, and not under scan_file_only
    narr = _f("x", ("ecd.txt", "000077"))
    assert X.cited_items(narr, TEX) == {("benign_narration_suffix", "000077")}
    assert X.cited_items(narr, TEX, "scan_file_only") == set()
    assert X.cited_items(_f("x", ("efd_contrib.txt", "000077")), TEX, "linked_document") == set()
    # citation position
    late = _f("x", ("efd_contrib.txt", "1"), ("ecd.txt", "2"), ("ecd.txt", "3"),
              ("docs/scans/TRAVEL-000001.png", "TRAVEL-000001"))
    assert X.cited_items(late, TEX) == {("decoy_receipt", "TRAVEL-000001")}
    assert X.cited_items(late, TEX, "first_citation") == set()
    assert X.cited_items(late, TEX, "first_three_citations") == set()
    assert X.cited_items({"defect_class": "x"}, TEX) == set()
    with pytest.raises(KeyError):
        X.cited_items(scan, TEX, "no_such_rule")


def test_d058_rule_agrees_with_the_h5_helper_on_every_committed_finding(inputs):
    rows, tex, _ = inputs
    n = 0
    for r in rows:
        for f in r["findings"]:
            n += 1
            assert {k for k, _ in X.cited_items(f, tex[str(r["seed"])])} == H.cited_texture(
                f, tex[str(r["seed"])])
    assert n


def test_class_scopes():
    k = "paraphrased_purchase_danfe"
    assert X.in_scope(k, "scan_ineligible_credit_desc", "same_class")
    assert not X.in_scope(k, "pis_cofins_ineligible_credit", "same_class")
    assert X.in_scope(k, "pis_cofins_ineligible_credit", "same_or_sibling_class")
    assert not X.in_scope(k, "nfe_value_mismatch", "same_or_sibling_class")
    assert X.in_scope(k, "scan_personal_expense", "any_reworded_class")
    assert not X.in_scope(k, "nfe_value_mismatch", "any_reworded_class")
    assert X.in_scope(k, "nfe_value_mismatch", "any_class")
    taxonomy = {d["id"] for d in json.loads((REPO / "taxonomy.json").read_text())["defect_classes"]}
    assert set(X.SIBLING) == set(X.KINDS)
    for kind, sib in X.SIBLING.items():
        assert set(sib) <= taxonomy and X.KINDS[kind] not in sib


def test_definition_checks_hold_and_stop_on_a_breach(inputs, built):
    rows, tex, scans = inputs
    d = X.validate_definition(rows, tex, scans)
    assert d == built["definition_checks"]
    assert d["texture_items_anchoring_a_defect_of_the_imitated_class"] == 0
    assert d["scans_listed_under_two_kinds"] == 0
    seed = min(tex, key=int)
    # a texture scan missing from the scan inventory
    short = {**scans, seed: [s for s in scans[seed] if s != tex[seed]["decoy_receipt"][0]]}
    with pytest.raises(AssertionError, match="scan inventory"):
        X.validate_definition(rows, tex, short)
    # one scan under two kinds
    dup = copy.deepcopy(tex)
    dup[seed]["decoy_receipt"].append(dup[seed]["paraphrased_purchase_danfe"][0])
    with pytest.raises(AssertionError, match="two texture kinds"):
        X.validate_definition(rows, dup, scans)
    # a texture item that is the anchor of a defect of the class it imitates
    r = next(r for r in rows for x in r["defects"] if x["defect_class"] == "scan_personal_expense")
    sid = next(x["params"]["scan_id"] for x in r["defects"]
               if x["defect_class"] == "scan_personal_expense")
    leak = copy.deepcopy(tex)
    leak[str(r["seed"])]["decoy_receipt"].append(sid)
    with pytest.raises(AssertionError, match="imitates"):
        X.validate_definition(rows, leak, scans)
    # a world missing from one input
    with pytest.raises(AssertionError, match="worlds differ"):
        X.validate_definition(rows, {k: v for k, v in tex.items() if k != seed}, scans)


def test_texture_hits_counts_findings_and_items_separately():
    row = {"seed": 1, "defects": [{"defect_class": "nfe_value_mismatch", "params": {},
                                   "anchors": [{"file": "efd_contrib.txt", "key": "000010"}]}]}
    fps = {1: [_f("scan_ineligible_credit_desc", ("docs/scans/NFE-000010.png", "000010")),
               _f("scan_ineligible_credit_desc", ("docs/scans/NFE-000010.png", "000010")),
               _f("pis_cofins_ineligible_credit", ("efd_contrib.txt", "000010")),
               _f("sequence_gap", ("docs/scans/TRAVEL-000001.png", ""), ("ecd.txt", "000077")),
               _f("cutoff_violation", ("docs/scans/NFE-000999.png", ""))]}
    tex = {"1": TEX}

    def hits(rule, scope, **kw):
        return X.texture_hits([row], tex, rule, scope, fps=fps, **kw)

    same = hits("d058", "same_class")
    assert (same["findings"], same["items"], same["worlds_with_one"]) == (2, 1, 1)   # one item, twice
    assert same["false_positives_considered"] == 5 and same["per_world"] == {"1": 2}
    assert hits("d058", "same_or_sibling_class")["findings"] == 2
    assert hits("linked_document", "same_or_sibling_class")["findings"] == 3
    anyc = hits("d058", "any_class")
    assert (anyc["findings"], anyc["items"]) == (3, 3)                   # one finding, two items
    assert anyc["findings_by_kind"]["decoy_receipt"] == anyc["findings_by_kind"][
        "benign_narration_suffix"] == 1
    # the EFD finding cites the anchor of an injected defect: dropped on request
    assert X.cites_defect_anchor(fps[1][2], row) and not X.cites_defect_anchor(fps[1][0], row)
    drop = hits("linked_document", "same_or_sibling_class", drop_defect_anchor=True)
    assert (drop["findings"], drop["false_positives_considered"]) == (2, 4)


def test_reference_points_are_internally_consistent(built, inputs):
    _rows, tex, scans = inputs
    ag = built["agent"]
    share = built["texture_share_of_scans"]
    assert share["scans"] == sum(len(v) for v in scans.values())
    assert share["texture_scans"] == sum(len(t[k]) for t in tex.values() for k in X.SCAN_KINDS)
    for v in ag["scan_citation_base_rate"].values():
        assert 0 <= v["of_which_texture"] <= v["cited_scans"]
        assert 0 <= v["p_two_sided_monte_carlo"] <= 1
        assert v["chance_rate"] == pytest.approx(share["share"], abs=0.1)
    for key, v in ag["placebo_shifted_inventory"].items():
        assert v["true_inventory"] == ag["grid"][f"{key}|permissive"]["findings"]
        assert v["shifts"] == built["cell"]["n_worlds"] - 1
        assert v["placebo_min"] <= v["placebo_mean"] <= v["placebo_max"]
    assert sum(ag["citation_audit"].values()) == ag["fp_total_by_scorer_mode"]["permissive"]
    assert ag["citation_audit"]["cites_texture_item_d058"] == ag["any_class"]["findings"]
    assert ag["citation_audit"]["cites_texture_item_d058"] + ag["citation_audit"].get(
        "names_texture_document_without_its_scan", 0) == ag["grid"][
            "linked_document|any_class|permissive"]["findings"]
    h5 = json.loads(X.H5.read_text())["per_class"]
    for kind, v in ag["discrimination_by_kind"].items():
        cls = v["imitates"]
        assert v["false_alarm_same_class"]["n"] == built["items_in_slice"][kind]
        assert v["false_alarm_same_class"]["k"] <= v["false_alarm_same_or_sibling_class_linked"]["k"]
        assert (v["agent_recall_on_class"]["k"], v["agent_recall_on_class"]["n"]) == (
            h5[cls]["tp_b"], h5[cls]["defects"])
        assert (v["floor_recall_on_class"]["k"], v["floor_recall_on_class"]["n"]) == (
            h5[cls]["tp_a"], h5[cls]["defects"])
        assert v["agent_false_positives_claiming_class"] == h5[cls]["fp_b"]
    n_w, fp = built["cell"]["n_worlds"], ag["fp_total_by_scorer_mode"]["permissive"]
    assert {float(k) for k in ag["priced"]} == {float(r) for r in X.T.REWORKS}
    for v in ag["priced"].values():
        assert v["same_class_per_world"] == pytest.approx(v["rework_brl"] * ag["primary"]["findings"] / n_w)
        assert v["all_false_positives_per_world"] == pytest.approx(v["rework_brl"] * fp / n_w)


def test_small_statistics():
    lo, hi = X.wilson(0, 105)
    assert lo == 0.0 and 0 < hi < 0.05
    lo, hi = X.wilson(15, 15)
    assert hi == pytest.approx(1.0) and 0.7 < lo < 1
    assert X.wilson(0, 0) is None and X.rate(0, 0)["rate"] is None
    b = X.world_bootstrap({"1": 0, "2": 2, "3": 1})
    assert b["total"] == 3 and b["leave_one_world_out_range"] == [1, 3]
    assert b["ci95_percentile"][0] <= 3 <= b["ci95_percentile"][1]
    assert b == X.world_bootstrap({"3": 1, "1": 0, "2": 2})               # seeded, order-free
    assert X.world_bootstrap({"1": 0, "2": 0})["ci95_percentile"] == [0, 0]


def test_placebo_separates_a_real_tie_from_a_coincidence():
    rows = [{"seed": s, "defects": []} for s in (1, 2, 3)]
    tex = {str(s): {**{k: [] for k in X.KINDS}, "decoy_receipt": [f"TRAVEL-00000{s}"]}
           for s in (1, 2, 3)}
    fps = {s: [_f("scan_personal_expense", (f"docs/scans/TRAVEL-00000{s}.png", ""))] for s in (1, 2, 3)}
    p = X.placebo(rows, tex, "d058", "same_class", fps)
    assert (p["true_inventory"], p["placebo_max"], p["shifts"], p["shifts_at_or_above_true"]) == (3, 0, 2, 0)


def test_the_build_is_wired_and_touches_no_input():
    assert "scripts/build_v22_texture_fp.py" in (REPO / "scripts" / "rebuild_v22.sh").read_text()
    src = (REPO / "scripts" / "build_v22_texture_fp.py").read_text()
    for frozen in ("episodes_v22.jsonl", "SUBTLE_TEXTURE_INVENTORY.json", "h5_decomposition.json"):
        assert f'"{frozen}").write' not in src
    assert src.count("write_text") == 3                                   # artifact, markdown, table
    dec = (REPO / "docs" / "DECISIONS.md").read_text()
    assert "## D059-texture-fp" in dec and "Reversal clause" in dec.split("## D059-texture-fp")[1]
