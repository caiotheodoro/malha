"""Lane `h5-guard-sensitivity-hardening`: the guards of the D150 build under mutation.

What is refused, what requires a new entry, and what stays post hoc. The slow part (the
row mutations, each a full run of the D150 analysis) is committed in
`results/v22_h5_guard_sensitivity/guard_sensitivity.json` and rebuilt by `make
h5-guard-sensitivity-check`; here one row mutation of each outcome that is cheap to reach
is run again, and everything else reads the committed artifacts or mutates them in
memory."""
from __future__ import annotations

import copy
import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
LANE = "lane `h5-guard-sensitivity-hardening`"


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


G = _load("posthoc_h5_guard_sensitivity")
F = G.F
IDS = [g["id"] for g in F.GUARDS]


@pytest.fixture(scope="module")
def art() -> dict:
    return json.loads(F.OUT.read_text())


@pytest.fixture(scope="module")
def sens() -> dict:
    return json.loads(G.OUT.read_text())


# ------------------------------------------------------------------ the guards themselves
def test_every_guard_of_the_wave_9_build_is_still_there_and_one_was_added(art):
    """Not weakened: the sixteen messages the wave-9 build could print are all still
    guards, in the same order, and the only addition states a sentence D150 already had."""
    w9 = [
        "normalisation no longer takes the frozen rule from none to all reworded stamps",
        "the rule after normalisation no longer agrees with the tolerant floor",
        ("the normalisation changes an original stamp, or the rule as printed "
         "disagrees with the frozen floor there"),
        "the parser term no longer excludes zero",
        "the residual is no longer unresolved with a negative point",
        "the parser term is no longer larger than the registered margin",
        "the parser term's share interval no longer sits above one half",
        "recall on the semantic classes is no longer positive in the residual",
        "recall on the classes not reworded no longer goes against the agent",
        "the semantic recall term is no longer smaller than the parser term",
        "class exclusion and normalisation no longer agree in every world",
        "the date class is no longer the one class whose exclusion changes the reading",
        "the semantic slice no longer favours the agent",
        "the frozen floor recovers a reworded semantic defect",
        "the agent's semantic recall by exposure is no longer lower under rewording",
        "the agent's semantic recall by count is no longer lower under rewording",
    ]
    msgs = [g["message"] for g in F.GUARDS]
    assert [m for m in msgs if m in w9] == w9
    assert [m for m in msgs if m not in w9] == [
        "the semantic slice no longer favours the agent under each of the four intervals"]
    assert len(set(IDS)) == len(IDS)
    assert {g["kind"] for g in F.GUARDS} == set(F.GUARD_KINDS)
    assert F.guards(art) == [] and all(r["holds"] for r in F.guard_report(art))
    d150 = (REPO / "docs/DECISIONS.md").read_text()
    assert "under each of the four\n  intervals" in d150 or \
        "under each of the four intervals" in d150


def test_no_switch_turns_the_guards_off_in_a_build_that_writes(monkeypatch, capsys):
    src = Path(F.__file__).read_text()
    assert src.count("write_text") == 1 and src.count("raise SystemExit(") == 1
    main = src[src.index("def main("):]
    assert main.index("if a.no_guards:") < main.index("return 0") < main.index("outs = outputs()")
    # a build whose analysis gives another direction stops, with the id, the kind and the route
    broken = json.loads(F.OUT.read_text())
    broken["normalisation_only"]["decomposition"]["terms"]["residual"]["decision"] = \
        "supported_direction"
    monkeypatch.setattr(F, "analyse", lambda: broken)
    wrote = []
    monkeypatch.setattr(Path, "write_text", lambda self, *_a, **_k: wrote.append(self))
    for argv in ([], ["--check"]):
        with pytest.raises(SystemExit) as e:
            F.main(argv)
        text = str(e.value)
        assert text.startswith("prose guard: the residual is no longer unresolved")
        assert "residual_unresolved_negative [interval_reading:" in text
        assert "new dated entry" in text and "post hoc" in text
    assert F.main(["--no-guards"]) == 0
    assert "the residual is no longer unresolved" in capsys.readouterr().out
    assert wrote == []


def test_an_unreadable_field_is_a_guard_that_does_not_hold_not_a_traceback(art):
    assert len(F.guards({})) == len(IDS)
    assert all(r["unreadable"] for r in F.guard_report({}))
    for junk in (None, [], "x", 0):
        x = copy.deepcopy(art)
        x["normalisation_only"]["decomposition"]["shares"] = junk
        rep = {r["id"]: r for r in F.guard_report(x)}
        hit = sorted(i for i, r in rep.items() if not r["holds"])
        assert hit == sorted(["parser_share_point_above_one",
                              "parser_share_lower_end_above_half",
                              "semantic_over_parser_upper_end_below_one"]), junk
        assert all(rep[i]["unreadable"] for i in hit)
        assert all("unreadable" in m for m in F.guards(x))


def test_a_count_guard_does_not_hold_over_nothing(art):
    """In the wave-9 form 'none to all' and 'agrees on every defect' held when the slice
    had no date defect, and 'every world' when there was no world."""
    x = copy.deepcopy(art)
    sr = x["normalisation_only"]["stamps"]["reworded"]
    for k in ("defects", "frozen_rule_fires_as_printed", "frozen_rule_fires_after_normalisation",
              "after_normalisation_agrees_with_tolerant_floor"):
        sr[k] = 0
    so = x["normalisation_only"]["stamps"]["original"]
    for k in ("defects", "stamps_changed_by_normalisation", "as_printed_agrees_with_frozen_floor"):
        so[k] = 0
    an = x["class_excluded"]["against_normalisation_only"]
    an["n_worlds"] = an["n_worlds_equal"] = 0
    assert sorted(r["id"] for r in F.guard_report(x) if not r["holds"]) == sorted([
        "stamps_none_to_all", "normalised_rule_is_tolerant_floor", "original_stamps_untouched",
        "exclusion_equals_normalisation_every_world"])


def test_true_is_not_a_count_and_nan_is_not_a_direction(art):
    x = copy.deepcopy(art)
    t = x["normalisation_only"]["decomposition"]
    t["terms"]["residual"]["point"] = float("nan")
    t["shares"]["parser_term_over_registered_margin"]["point"] = float("nan")
    x["semantic_only"]["recall_under_both_wordings"]["agent"]["count"][
        "change_reworded_minus_original"]["point"] = float("nan")
    assert sorted(r["id"] for r in F.guard_report(x) if not r["holds"]) == sorted([
        "residual_unresolved_negative", "parser_share_point_above_one",
        "semantic_recall_by_count_point_lower"])


# ------------------------------------------------------------------ artifact mutations
def test_artifact_mutations_are_the_committed_ones_and_each_is_as_declared(art, sens):
    fresh = json.loads(G.P._json({"m": G.run_artifact_mutations(art)}))["m"]
    assert fresh == sens["artifact_mutations"]["mutations"]
    assert all(m["as_expected"] for m in fresh)
    assert len({m["id"] for m in fresh}) == len(fresh)


def test_every_guard_is_stopped_by_a_single_field_mutation_and_by_no_tolerated_one(sens):
    am = sens["artifact_mutations"]
    flips = [m for m in am["mutations"] if m["group"] == "reading_flips"]
    assert {g for m in flips for g in m["guards_not_holding"]} == set(IDS)
    assert am["guards_without_one"] == []
    # a flip stops the guard of that sentence and no other; the one exception is the
    # percentile interval, which two sentences of D150 read
    for m in flips:
        assert m["observed_outcome"] == "requires_rewording" and not m["unreadable"], m["id"]
        if m["id"] != "semantic_slice_percentile_not_resolved":
            assert len(m["guards_not_holding"]) == 1, m["id"]
    tol = [m for m in am["mutations"] if m["group"] == "tolerated"]
    assert len(tol) >= 10
    for m in tol:
        assert m["observed_outcome"] == "accepted" and m["guards_not_holding"] == [], m["id"]
    bad = [m for m in am["mutations"] if m["group"] == "absent_or_malformed"]
    for m in bad:
        assert m["observed_outcome"] == "requires_rewording", m["id"]
    assert any(len(m["guards_not_holding"]) == len(IDS) for m in bad)
    assert any(m["unreadable"] for m in bad) and any(not m["unreadable"] for m in bad)


def test_every_clause_of_every_guard_has_its_own_flip(art):
    """Mutation testing of the guard table itself: each comparison in each `holds` is
    reached by a mutation that leaves the other clauses true."""
    clauses = {
        "stamps_none_to_all": 2, "original_stamps_untouched": 2,
        "residual_unresolved_negative": 3, "date_class_only_class_that_changes_reading": 3,
        "semantic_slice_every_interval": 4}
    n = {i: 0 for i in IDS}
    for m in G.artifact_mutations():
        if m["group"] == "reading_flips":
            for g in m["expected_guards"]:
                n[g] += 1
    for i in IDS:
        assert n[i] >= clauses.get(i, 1), i


# ------------------------------------------------------------------ margins
def test_margins_are_read_off_the_artifact_and_positive_while_the_guard_holds(art, sens):
    fresh = json.loads(G.P._json(G.margins(art)))
    assert {g["id"]: g["margin"] for g in sens["guards"]} == fresh
    assert [g["id"] for g in sens["guards"]] == IDS
    kind = {g["id"]: g["kind"] for g in F.GUARDS}
    for i, m in fresh.items():
        if kind[i] == "cell_fact":
            assert m["slack"] == 0 and m["counted"] > 0 and \
                m["slack_over_interval_width"] is None, i
        else:
            assert m["slack"] > 0 and m["slack_over_interval_width"] > 0, i
    near = sens["guards_nearest_their_threshold"]
    rel = [fresh[i]["slack_over_interval_width"] for i in near]
    assert rel == sorted(rel) and set(near) == {i for i in IDS if kind[i] != "cell_fact"}


def test_a_margin_of_zero_is_where_the_guard_stops_holding(art):
    """Moving a field by exactly its slack reaches the threshold, and the guard is strict
    there."""
    m = G.margins(art)
    x = copy.deepcopy(art)
    sh = x["normalisation_only"]["decomposition"]["shares"]
    sh["parser_term_over_registered_margin"]["point"] -= m["parser_share_point_above_one"]["slack"]
    sh["parser_term_over_registered_margin"]["ci95"][0] = 0.5
    sh["semantic_recall_over_parser_term"]["ci95"][1] = 1
    assert sorted(r["id"] for r in F.guard_report(x) if not r["holds"]) == sorted([
        "parser_share_point_above_one", "parser_share_lower_end_above_half",
        "semantic_over_parser_upper_end_below_one"])
    y = copy.deepcopy(art)
    sh = y["normalisation_only"]["decomposition"]["shares"]
    sh["parser_term_over_registered_margin"]["point"] -= \
        m["parser_share_point_above_one"]["slack"] / 2
    assert F.guards(y) == []


# ------------------------------------------------------------------ row mutations
def test_row_mutations_cover_the_three_outcomes_and_each_is_as_declared(sens):
    rm = sens["row_mutations"]
    assert [m["id"] for m in rm["mutations"]] == [m["id"] for m in G.row_mutations()]
    assert rm["all_as_expected"] and all(m["as_expected"] for m in rm["mutations"])
    by = rm["by_outcome"]
    assert set(by) == set(G.OUTCOMES) and all(v > 0 for v in by.values())
    assert sum(by.values()) == rm["n"] == len(rm["mutations"])
    got = {m["id"]: m["observed"] for m in rm["mutations"]}
    # rows that are not the H5 cell or its companion cell change nothing at all
    for i in ("no_change", "a_new_pool_is_appended", "a_new_arm_is_appended_to_the_cell",
              "rows_of_the_other_scan_conditions_change"):
        assert got[i]["outcome"] == "accepted" and got[i]["outputs_equal_committed_bytes"], i
    # a row of the H5 cell cannot move without the registered analysis: refused by an
    # assertion, never handed to a guard
    for i in ("an_agent_row_of_the_cell_loses_its_findings", "a_world_of_the_cell_is_dropped",
              "an_episode_of_the_cell_is_duplicated", "a_tolerant_floor_row_loses_its_findings"):
        assert got[i]["outcome"] == "refused" and "guards_not_holding" not in got[i], i
        assert got[i]["assertion"]["statement"].startswith("assert "), i
        assert got[i]["assertion"]["script"].startswith("scripts/"), i
    # the companion cell reaches the guards: a small change is accepted and makes the
    # outputs stale; a change of direction requires rewording
    one = got["companion_agent_misses_one_semantic_class_in_one_world"]
    assert one["outcome"] == "accepted" and not one["outputs_equal_committed_bytes"]
    assert got["companion_agent_loses_every_semantic_finding"]["outcome"] == "requires_rewording"
    assert got["companion_floor_loses_its_date_findings"]["guards_not_holding"] == \
        ["original_stamps_untouched"]


def test_whatever_the_outcome_the_reading_stays_post_hoc(sens):
    rm = sens["row_mutations"]
    assert rm["completed_runs_still_post_hoc_with_registered_h5_unchanged"] is True
    done = [m["observed"] for m in rm["mutations"] if m["observed"]["outcome"] != "refused"]
    assert done and all(o["status"] == "post_hoc" and o["registered_h5_unchanged"] for o in done)
    assert sens["status"] == "post_hoc" and "unchanged" in sens["not_a_registered_reading"]
    assert "post hoc" in F.GUARD_ROUTE and "registered H5 is not touched" in F.GUARD_ROUTE
    # no guard reads the status or the registered contrast: holding promotes nothing
    table = Path(F.__file__).read_text()
    table = table[table.index("def _guard_table"):table.index("GUARDS = _guard_table()")]
    assert "registered_h5" not in table and '"status"' not in table


def test_one_refused_row_mutation_is_reproduced_here(sens):
    """The cheapest full run: the assertion fires before the resampling."""
    i = "an_episode_of_the_cell_is_duplicated"
    (fresh,) = G.run_row_mutations(only=[i])
    committed = next(m for m in sens["row_mutations"]["mutations"] if m["id"] == i)
    assert json.loads(G.P._json(fresh)) == committed
    assert fresh["observed"]["outcome"] == "refused"
    # the patched loaders were put back
    assert F.R.load_pool_rows.__name__ == "load_pool_rows" and isinstance(F.DATE_ROWS, Path)


# ------------------------------------------------------------------ the artifact and the entry
def test_artifact_names_its_inputs_and_carries_its_limits(sens):
    T = _load("build_v22_tables")
    assert sens["about"]["sha256"] == T.sha256_file(F.OUT)
    for v in sens["inputs"].values():
        assert T.sha256_file(REPO / v["path"]) == v["sha256"], v["path"]
    assert sens["all_guards_hold_on_the_committed_artifact"] is True
    assert set(sens["outcomes"]) == {"refused", "requires_rewording", "accepted"}
    lim = " ".join(sens["limits"])
    for needle in ("post hoc", "one field", "sealed", "not a probability",
                   "after the first build was seen"):
        assert needle in lim, needle
    src = Path(G.__file__).read_text()
    assert src.count("write_text") == 1
    assert not re.search(r"anthropic|openai|requests|httpx|urllib", src)
    written = {p.relative_to(REPO).as_posix() for p in (G.OUT, G.SUMMARY)}
    assert not written & {v["path"] for v in sens["inputs"].values()}
    assert not any(w.startswith("results/v22/") for w in written)


def test_summary_is_the_artifact_rendered(sens):
    s = G.SUMMARY.read_text()
    assert s == G.summary_md(sens)
    assert s.startswith("# POST HOC")
    for i in IDS:
        assert f"`{i}`" in s
    for needle in ("refused", "requires rewording", "accepted", "Limits:"):
        assert needle in s


def test_decision_entry_states_the_three_outcomes_and_carries_no_result_figure():
    text = (REPO / "docs/DECISIONS.md").read_text()
    heads = [ln for ln in text.splitlines() if ln.startswith("## D") and LANE in ln]
    assert len(heads) == 1 and "POST HOC" in heads[0]
    body = text[text.index(heads[0]):]
    nxt = re.search(r"\n## D\d+", body[10:])
    body = body[:nxt.start() + 10] if nxt else body
    for needle in ("refused", "requires rewording", "post hoc", "Reversal clause",
                   "results/v22_h5_guard_sensitivity/guard_sensitivity.json",
                   "scripts/posthoc_h5_guard_sensitivity.py", "No frozen", "not weakened"):
        assert needle in body, needle
    # the artifact is cited instead of the value: no decimal, percentage or BRL amount
    prose = re.sub(r"`[^`]*`", "", body)
    assert not re.search(r"\d+[.,]\d+|\d\s?%|BRL\s?\d", prose)


def test_makefile_has_the_two_targets():
    mk = (REPO / "Makefile").read_text()
    assert re.search(r"^h5-guard-sensitivity:.*\n\tuv run python "
                     r"scripts/posthoc_h5_guard_sensitivity.py$", mk, re.MULTILINE)
    assert re.search(r"^h5-guard-sensitivity-check:.*\n\tuv run python "
                     r"scripts/posthoc_h5_guard_sensitivity.py --check$", mk, re.MULTILINE)
