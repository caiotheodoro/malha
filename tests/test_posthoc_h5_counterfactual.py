"""D144 (wave-9 lane `h5-counterfactual-decomposition`): the registered H5 margin split
into a parser term and a residual; normalisation only, class excluded, semantic only.
Post hoc; committed rows only.

The slow part (a fresh build compared with the committed outputs) is one test; the
others read the committed artifact, or break one link of the rebuild chain in a
scratch repository."""
from __future__ import annotations

import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
LANE = "lane `h5-counterfactual-decomposition`"


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


F = _load("posthoc_h5_counterfactual")
C = _load("check_h5_depth_chain")
A = _load("audit_v22_writers")
P = F.P
ART = F.OUT


@pytest.fixture(scope="module")
def art() -> dict:
    return json.loads(ART.read_text())


# ------------------------------------------------------------- the artifact
def test_registered_h5_is_unchanged_and_everything_else_is_post_hoc(art):
    reg = json.loads((REPO / "results/v22/registered_analysis.json").read_text())
    p = reg["hypotheses"]["H5"]["primary"]
    r = art["registered_h5"]
    assert r["point"] == pytest.approx(p["point"]) and r["ci95"] == p["ci95"]
    assert r["decision"] == reg["hypotheses"]["H5"]["decision_primary"]
    assert art["status"] == "post_hoc" and F.DECISION in art["decision_entry"]
    assert "unchanged" in art["not_a_registered_reading"]
    assert any("post hoc" in x for x in art["limits"])
    assert any("not an arm" in x for x in art["limits"])
    assert any("not audited" in x for x in art["limits"])


def test_inputs_are_the_committed_files_and_none_is_written(art):
    T = _load("build_v22_tables")
    assert sorted(v["path"] for v in art["inputs"].values()) == \
        sorted(p.relative_to(REPO).as_posix() for _n, p in F.INPUTS)
    for v in art["inputs"].values():
        assert T.sha256_file(REPO / v["path"]) == v["sha256"], v["path"]
    written = {p.relative_to(REPO).as_posix() for p in (F.OUT, F.SUMMARY)}
    assert not written & {v["path"] for v in art["inputs"].values()}
    src = Path(F.__file__).read_text()
    assert not re.search(r"open\([^)]*['\"]w", src)
    assert src.count("write_text") == 1               # the one loop over its two outputs
    assert not re.search(r"anthropic|openai|requests|httpx|urllib", src)


def test_normalisation_is_only_the_month_and_the_frozen_pattern_is_the_frozen_one(art):
    n = art["normalisation_only"]
    assert n["frozen_pattern"]["pattern"] == P.frozen_pattern().pattern
    assert n["month_abbreviations_typed_here"] == F.MONTH_ABBR and len(F.MONTH_ABBR) == 12
    assert F.normalise("05 JAN 2026") == "05/01/2026"
    assert F.normalise("31 DEZ 2025") == "31/12/2025"
    for same in ("05/01/2026", "05 XYZ 2026", "5 JAN 2026", "105 JAN 2026", "05 JAN 20261",
                 "05 jan 2026", ""):
        assert F.normalise(same) == same, same
    pat = P.frozen_pattern()
    assert not F.frozen_rule_fires(pat, "05 JAN 2026", "2025-12-30")
    assert F.frozen_rule_fires(pat, F.normalise("05 JAN 2026"), "2025-12-30")
    # the rest of the frozen predicate still decides: month of the document, year, day
    assert not F.frozen_rule_fires(pat, F.normalise("05 JAN 2026"), "2025-11-30")
    assert not F.frozen_rule_fires(pat, F.normalise("05 JAN 2025"), "2025-12-30")
    assert not F.frozen_rule_fires(pat, F.normalise("15 JAN 2026"), "2025-12-30")
    assert not F.frozen_rule_fires(pat, F.normalise("05 FEV 2026"), "2025-12-30")
    sr, so = n["stamps"]["reworded"], n["stamps"]["original"]
    assert sr["frozen_rule_fires_as_printed"] == 0 == sr["frozen_floor_found"]
    assert sr["frozen_rule_fires_after_normalisation"] == sr["defects"] \
        == sr["tolerant_floor_found"] == sr["after_normalisation_agrees_with_tolerant_floor"]
    assert so["stamps_changed_by_normalisation"] == 0
    assert so["as_printed_agrees_with_frozen_floor"] == so["defects"]
    # the same defects as the D126 ledger counts
    depth = json.loads(P.OUT.read_text())
    assert sr["defects"] == depth["ledger"]["per_class"][P.SURFACE]["defects"]


def test_the_margin_is_the_sum_of_its_terms_and_the_residual_is_d065(art):
    d = art["normalisation_only"]["decomposition"]
    t = d["terms"]
    pt = lambda k: t[k]["point"]
    assert pt("registered_margin") == pytest.approx(art["registered_h5"]["point"])
    assert t["registered_margin"]["ci95"] == art["registered_h5"]["ci95"]
    assert pt("parser_term") + pt("residual") == pytest.approx(pt("registered_margin"))
    parts = ["residual_recall_surface_form", "residual_recall_semantic",
             "residual_recall_other", "residual_false_positives"]
    assert sum(pt(k) for k in parts) == pytest.approx(pt("residual"))
    da = json.loads(P.DATE_ART.read_text())
    tol = da["variants"][P.TOLERANT]["contrasts_vs_agent"]["all_classes"]
    assert t["residual"]["ci95"] == tol["ci95"]
    assert pt("residual") == pytest.approx(tol["point"])
    assert t["residual"]["decision"] == tol["decision"]
    # the tolerant floor adds no false positive, so the parser term is recall alone
    fp = d["false_positives"]
    assert fp["frozen_floor"] == fp["tolerant_floor"]
    # a share is the ratio of the two points, its interval contains it, and the count of
    # resamples left out is stated
    for num, den, key in (("parser_term", "registered_margin",
                           "parser_term_over_registered_margin"),
                          ("residual_recall_semantic", "registered_margin",
                           "semantic_recall_over_registered_margin"),
                          ("residual_recall_semantic", "parser_term",
                           "semantic_recall_over_parser_term")):
        s = d["shares"][key]
        assert s["point"] == pytest.approx(pt(num) / pt(den))
        assert s["ci95"][0] <= s["point"] <= s["ci95"][1]
        assert s["n_resamples"] == art["cell"]["bootstrap"]["n_resamples"] == d["joint_resamples"]["n"]
        assert 0 <= s["n_resamples_denominator_not_positive"] < s["n_resamples"]
        assert 0 <= s["share_of_resamples_at_least_one"] <= 1


def test_ratio_stats_leaves_out_and_counts_resamples_without_a_positive_denominator():
    n = F.B.N_RESAMPLES
    r = F.ratio_stats([1.0] * n, [2.0] * (n - 2) + [0.0, -1.0], 0.5)
    assert r["n_resamples_denominator_not_positive"] == 2 and r["ci95"] == [0.5, 0.5]
    assert r["share_of_resamples_at_least_one"] == 0
    r = F.ratio_stats([1.0] * n, [0.0] * n, None)
    assert r["ci95"] is None and r["n_resamples_denominator_not_positive"] == n


def test_class_exclusion_and_normalisation_are_one_measurement_here(art):
    x = art["class_excluded"]
    an = x["against_normalisation_only"]
    assert an["n_worlds_equal"] == an["n_worlds"] == art["cell"]["n_worlds"]
    assert an["agent_date_defects_found"] == an["date_defects"]
    res = art["normalisation_only"]["decomposition"]["terms"]["residual"]
    assert x["without_date_class"]["ci95"] == res["ci95"]
    hd = json.loads((REPO / "results/v22/h5_decomposition.json").read_text())
    ref = hd["contrasts"]["without_surface_form_class"]
    assert x["without_date_class"]["ci95"] == ref["ci95"]
    assert x["without_date_class"]["decision"] == ref["decision"]
    loo = x["each_class_excluded_in_turn"]
    assert loo[P.SURFACE]["ci95"] == x["without_date_class"]["ci95"]
    assert x["classes_whose_exclusion_changes_the_registered_reading"] == sorted(
        c for c, v in loo.items() if v["decision"] != art["registered_h5"]["decision"])
    assert {c for c, v in loo.items() if v["kind"] == "semantic"} == set(P.SEMANTIC)


def test_semantic_slice_is_d058_with_every_interval_and_its_accounting(art):
    s = art["semantic_only"]
    hd = json.loads((REPO / "results/v22/h5_decomposition.json").read_text())
    ref = hd["contrasts"]["semantic_classes_only"]
    assert s["contrast"]["ci95"] == ref["ci95"] and s["contrast"]["decision"] == ref["decision"]
    assert set(s["decision_by_interval"]) == {
        "percentile", "bca", "stratified_by_scan_class_signature",
        "stratified_by_date_defect_presence"}
    st = s["stratified_by_date_defect_presence"]
    assert st["n_strata"] == 2
    assert st["worlds_with_date_defect"]["n_worlds"] + \
        st["worlds_without_date_defect"]["n_worlds"] == art["cell"]["n_worlds"]
    ac = s["accounting"]["terms"]
    pt = lambda k: ac[k]["point"]
    assert pt("agent_recovered_exposure") - pt("floor_recovered_exposure") \
        - pt("agent_false_positive_charge") + pt("floor_false_positive_charge") \
        == pytest.approx(s["contrast"]["point"])
    # the exposure the agent recovers on the semantic classes is the residual's semantic
    # term plus what the floor recovers there
    t = art["normalisation_only"]["decomposition"]["terms"]
    assert pt("agent_recovered_exposure") - pt("floor_recovered_exposure") == \
        pytest.approx(t["residual_recall_semantic"]["point"])


def test_recall_under_both_wordings_is_reported_whichever_way_it_reads(art):
    rw = art["semantic_only"]["recall_under_both_wordings"]
    depth = json.loads(P.OUT.read_text())
    assert rw["pools"]["reworded"]["semantic_defects"] == \
        depth["ledger"]["per_kind"]["semantic"]["defects"]
    assert set(rw["agent"]) == {"count", "exposure", "count_equal_class_weights",
                                *[f"count|{c}" for c in P.SEMANTIC]}
    for k, v in rw["agent"].items():
        ch = v["change_reworded_minus_original"]
        assert ch["point"] == pytest.approx(v["reworded"]["point"] - v["original"]["point"]), k
        assert ch["ci95"][0] <= ch["ci95"][1]
        assert ch["reading"] in ("lower_under_rewording", "higher_under_rewording",
                                 "not_resolved"), k
        resolved = ch["ci95"][1] < 0 or ch["ci95"][0] > 0
        assert (ch["reading"] != "not_resolved") == resolved, k
        assert v["n_resamples_undefined"] >= 0
    # the per-class rows that are not resolved are kept, in the artifact and the summary
    summary = F.SUMMARY.read_text()
    for c in P.SEMANTIC:
        assert f"`{c}`, by count" in summary
    assert "unpaired" in summary


def test_stated_directions_hold_and_a_reversed_one_stops_the_build(art):
    assert F.guards(art) == []
    broken = json.loads(json.dumps(art))
    n = broken["normalisation_only"]
    n["stamps"]["reworded"]["frozen_rule_fires_as_printed"] = 1
    n["decomposition"]["terms"]["residual"]["decision"] = "supported_direction"
    n["decomposition"]["shares"]["semantic_recall_over_parser_term"]["ci95"][1] = 1.5
    broken["class_excluded"]["against_normalisation_only"]["n_worlds_equal"] -= 1
    broken["semantic_only"]["recall_under_both_wordings"]["agent"]["exposure"][
        "change_reworded_minus_original"]["reading"] = "not_resolved"
    assert len(F.guards(broken)) == 5


def test_summary_keeps_the_label_the_limits_and_the_unfavourable_rows(art):
    summary = F.SUMMARY.read_text()
    assert summary == F.summary_md(art)
    assert summary.startswith("# POST HOC")
    for needle in ("Not a registered reading", "Limits:", "residual (tolerant floor - agent)",
                   "residual: recall, classes not reworded", "residual: false positives",
                   "at least 1 in", "not against a rule repaired for the new wording"):
        assert needle in summary, needle


def test_a_fresh_build_writes_the_committed_outputs():
    outs = F.outputs()
    assert sorted(outs) == sorted([F.OUT, F.SUMMARY])
    for path, text in outs.items():
        assert path.read_text() == text, path.name


# ------------------------------------------------------------- the entry and the docs
def test_the_entry_cites_the_artifact_and_types_no_result_figure():
    dec = (REPO / "docs/DECISIONS.md").read_text()
    assert dec.count(LANE) == 1
    head, body = dec.split(LANE)
    title = head.rsplit("\n## ", 1)[1] + LANE + body.split("\n", 1)[0]
    entry = body.split("\n## D")[0]
    assert title.startswith(F.DECISION + " ") and "POST HOC" in title
    assert "Reversal clause" in entry and "No frozen" in entry and "exploratory" in entry
    for name in ("scripts/posthoc_h5_counterfactual.py", "scripts/rebuild_v22.sh",
                 "results/v22/posthoc_h5_counterfactual/h5_counterfactual.json",
                 "results/v22/WRITERS.json", "scripts/check_h5_depth_chain.py",
                 "tests/test_posthoc_h5_counterfactual.py"):
        assert name in entry, name
    # no result figure: the only digits are decision and hypothesis ids, the date of the
    # entry, and what is inside code spans (file names)
    prose = re.sub(r"`[^`]*`", "", entry)
    prose = re.sub(r"\b[DH]\d+\b|\bsha256\b|\(\d{4}-\d{2}-\d{2}\)", "", prose)
    assert not re.search(r"\d", prose), re.findall(r"[^\n]*\d[^\n]*", prose)[:3]
    assert C.SPECS["counterfactual"]["decision"] == F.DECISION
    mk = (REPO / "Makefile").read_text()
    assert "h5-counterfactual-check:" in mk and "h5-counterfactual:" in mk
    assert "h5-counterfactual-check" in (REPO / "docs/HANDOFF.md").read_text()


def test_no_frozen_or_sealed_file_is_a_target_of_the_script():
    src = Path(F.__file__).read_text()
    for frozen in ("taxonomy.json", "CONTRACTS.md", "PRE-REGISTRATION.md", "AGENTS.md"):
        assert frozen not in src, frozen
    assert {F.OUT.parent, F.SUMMARY.parent} == {F.OUT_DIR}
    assert F.OUT_DIR.relative_to(REPO).as_posix() == "results/v22/posthoc_h5_counterfactual"


# ------------------------------------------------------------- the rebuild chain
def test_the_committed_chain_holds_for_this_step_and_still_for_d126():
    res = C.check(spec="counterfactual")
    assert res["problems"] == [], res["problems"]
    assert res["step"] == F.SCRIPT and res["decision"] == F.DECISION
    assert len(res["outputs"]) == 2 and len(res["inputs"]) == len(F.INPUTS)
    depth = C.check()
    assert depth["problems"] == [] and depth["step"] == C.STEP
    assert res["step_number"] == depth["step_number"] + 1      # right after what it reads
    steps = [s[0] for s in A.parse_steps((REPO / A.REBUILD).read_text())]
    at = steps.index(F.SCRIPT)
    assert at < steps.index("scripts/build_v22_posthoc_digest.py")
    assert at < steps.index("paper/build_v22_prose.py")


def test_the_writers_report_gives_each_output_to_this_step_alone():
    rep = json.loads((REPO / A.OUT).read_text())
    res = C.check(spec="counterfactual")
    for n in res["outputs"]:
        assert rep["writers"][n] == [F.SCRIPT], n
        assert all(w["leaves_committed_bytes"] for w in rep["writes"][n]), n
    step = next(s for s in rep["steps"] if s["script"] == F.SCRIPT)
    assert step["step"] == res["step_number"]
    assert step["n_files_written"] == len(res["outputs"])
    assert step["files_changed_by_this_step"] == [] and step["differs_from_committed_after"] == []
    assert sorted(n for n, w in rep["writers"].items() if F.SCRIPT in w) == sorted(res["outputs"])
    # the D126 artifact it reads is written by the step before it and by no later one
    by_path = {e["path"]: e for e in res["inputs"]}
    d126 = by_path[P.OUT.relative_to(REPO).as_posix()]
    assert [w["script"] for w in d126["written_by"]] == [C.STEP]
    assert sorted(n for n, e in by_path.items() if not e["written_by"]) == sorted(C.COMMITTED_ROWS)


@pytest.fixture()
def tree(tmp_path) -> Path:
    res = C.check(spec="counterfactual")
    names = [A.REBUILD, A.OUT, res["outputs"][0], *[e["path"] for e in res["inputs"]]]
    for n in names:
        (tmp_path / n).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO / n, tmp_path / n)
    for args in (["init", "-q"], ["add", "-A"]):
        subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)
    assert C.check(tmp_path, spec="counterfactual")["problems"] == []
    return tmp_path


def _one(problems: list[str], needle: str) -> str:
    hit = [p for p in problems if needle in p]
    assert hit, (needle, problems)
    return hit[0]


def test_fails_when_the_step_is_taken_out_of_the_rebuild_or_only_checks(tree):
    sh = tree / A.REBUILD
    text = sh.read_text()
    sh.write_text("".join(ln for ln in text.splitlines(keepends=True)
                          if "posthoc_h5_counterfactual.py" not in ln))
    problems = C.check(tree, spec="counterfactual")["problems"]
    _one(problems, "0 times")
    _one(problems, "is about another")
    sh.write_text(text.replace("scripts/posthoc_h5_counterfactual.py >",
                               "scripts/posthoc_h5_counterfactual.py --check >"))
    _one(C.check(tree, spec="counterfactual")["problems"], "it must write")


def test_fails_when_the_d126_artifact_is_not_the_one_it_was_built_from(tree):
    f = tree / "results/v22/posthoc_h5_depth/h5_depth.json"
    f.write_text(f.read_text() + "\n")
    p = _one(C.check(tree, spec="counterfactual")["problems"],
             "h5_depth.json is not the file the artifact")
    assert "make h5-counterfactual" in p


def test_fails_when_the_d126_artifact_is_written_after_the_step_reads_it(tree):
    rep = json.loads((tree / A.OUT).read_text())
    for w in rep["writes"]["results/v22/posthoc_h5_depth/h5_depth.json"]:
        w["step"] = rep["n_steps"]
    (tree / A.OUT).write_text(json.dumps(rep))
    _one(C.check(tree, spec="counterfactual")["problems"], "not before step")


def test_fails_when_another_step_writes_an_output(tree):
    rep = json.loads((tree / A.OUT).read_text())
    n = "results/v22/posthoc_h5_counterfactual/h5_counterfactual.json"
    rep["writes"][n].append({"step": rep["n_steps"], "script": "paper/build_v22_prose.py",
                             "leaves_committed_bytes": True})
    (tree / A.OUT).write_text(json.dumps(rep))
    _one(C.check(tree, spec="counterfactual")["problems"], "is not written once")
