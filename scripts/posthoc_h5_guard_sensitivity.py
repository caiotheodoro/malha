"""POST HOC: what the guards of the H5 counterfactual build refuse, what they send to a
new entry, and what they let through.

    uv run python scripts/posthoc_h5_guard_sensitivity.py            # artifact and summary
    uv run python scripts/posthoc_h5_guard_sensitivity.py --check    # write nothing; fail if stale

Why this exists (docs/DECISIONS.md, lane `h5-guard-sensitivity-hardening`). The build of
`scripts/posthoc_h5_counterfactual.py` (D150) stops unless the directions D150 states in
words hold. The wave-9 verifier noted that those guards "would need rewording if rows
ever changed" and nothing in the tree said which change does what. This script answers
with three outcomes and shows each one happening:

  refused             the inputs no longer agree with each other or with the registered
                      analysis: an assertion inside `analyse()` stops the build before any
                      guard is read. No entry can make this pass; the inputs have to be
                      made consistent first.
  requires_rewording  the analysis completes and a guard does not hold: D150 states a
                      direction the build no longer gives. Nothing is written; the route
                      is a new dated entry that states the new reading and changes the
                      guard with it.
  accepted            the analysis completes and every guard holds. If the outputs differ
                      from the committed bytes, `--check` reports them stale and they are
                      rebuilt; no sentence of D150 has to change.

In all three the readings stay post hoc and the registered H5 is not touched: a guard
that holds promotes nothing.

Two kinds of mutation, both in memory; no file is written except this script's two
outputs, and no committed row is edited:

  artifact mutations  the committed artifact is edited in one place and the guards are
                      read on the result. They test each guard in isolation: one edit per
                      clause of each guard (the reading flips), edits the guards are meant
                      to let through (magnitudes, counts, new classes, new limits), and
                      absent or malformed fields. An edit of this kind changes one field
                      where a change of rows would move several together.
  row mutations       the rows `analyse()` loads are edited and the whole analysis is run
                      again, assertions included.

It also writes, for every guard, how far the committed artifact is from the point at
which the guard stops holding (`margin`), computed from the fields the guard reads.

Each mutation declares the outcome it is expected to have. The declarations were written
after the first build was seen; they make this file a regression test of the guards, not
a prediction. The script exits non-zero when an observed outcome differs.

No number is typed here: a mutation moves a field to a threshold a guard names (zero,
one half, one) or by one unit, or scales it by a stated factor.
"""
from __future__ import annotations

import argparse
import copy
import importlib.util
import json
import sys
import traceback
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/posthoc_h5_guard_sensitivity.py"
SCHEMA = "malha-v22-posthoc-h5-guard-sensitivity-1"
LANE = "h5-guard-sensitivity-hardening"
OUT_DIR = REPO / "results" / "v22_h5_guard_sensitivity"
OUT = OUT_DIR / "guard_sensitivity.json"
SUMMARY = OUT_DIR / "SUMMARY.md"
OUTCOMES = {
    "refused": ("an assertion inside analyse() stops the build before any guard is read: the "
                "inputs disagree with each other or with the registered analysis. No entry "
                "makes it pass"),
    "requires_rewording": ("the analysis completes and at least one guard does not hold: "
                           "nothing is written until a new dated entry states the new "
                           "reading and changes the guard"),
    "accepted": ("the analysis completes and every guard holds; outputs that differ from the "
                 "committed bytes are stale and are rebuilt, and no sentence has to change"),
}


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
P, H, T = F.P, F.H, F.T
SURFACE, SEMANTIC = F.SURFACE, F.SEMANTIC

# ---------------------------------------------------------------------------
# paths into the artifact
# ---------------------------------------------------------------------------
_N = ("normalisation_only",)
_SR = (*_N, "stamps", "reworded")
_SO = (*_N, "stamps", "original")
_TM = (*_N, "decomposition", "terms")
_SH = (*_N, "decomposition", "shares")
_JR = (*_N, "decomposition", "joint_resamples")
_AN = ("class_excluded", "against_normalisation_only")
_LOO = ("class_excluded", "each_class_excluded_in_turn")
_ONLY = ("class_excluded", "classes_whose_exclusion_changes_the_registered_reading")
_DBI = ("semantic_only", "decision_by_interval")
_FLOOR = ("semantic_only", "accounting", "terms", "floor_recovered_exposure")
_RA = ("semantic_only", "recall_under_both_wordings", "agent")
_CH = "change_reworded_minus_original"


def get(h, path):
    for k in path:
        h = h[k]
    return h


def put(h, path, value):
    get(h, path[:-1])[path[-1]] = value


def drop(h, path):
    del get(h, path[:-1])[path[-1]]


# ---------------------------------------------------------------------------
# margins: how far the committed artifact is from the point a guard stops holding
# ---------------------------------------------------------------------------
def _width(ci) -> float:
    return ci[1] - ci[0]


def _iv(unit, basis, slack, ci) -> dict:
    w = _width(ci)
    return {"unit": unit, "basis": basis, "slack": slack,
            "slack_over_interval_width": slack / w if w else None}


def _exact(unit, basis, n) -> dict:
    return {"unit": unit, "basis": basis, "slack": 0, "counted": n,
            "slack_over_interval_width": None}


BRL = "BRL per world"


def margins(h: dict) -> dict[str, dict]:
    """guard id -> the distance to the nearest value at which it stops holding. A count
    guard has no slack: one defect, world or class reading otherwise moves it."""
    t, sh = get(h, _TM), get(h, _SH)
    sem = h["semantic_only"]
    res = t["residual"]
    p1, p3 = sh["parser_term_over_registered_margin"], sh["semantic_recall_over_parser_term"]
    lows = {"percentile": sem["contrast"]["ci95"],
            "bca": sem["contrast"]["ci95_bca"],
            "stratified_by_scan_class_signature": sem["contrast"]["ci95_stratified"],
            "stratified_by_date_defect_presence":
                sem["stratified_by_date_defect_presence"]["ci95_stratified"]}
    assert set(lows) == set(F.SEM_INTERVALS)
    nearest = min(lows, key=lambda k: lows[k][0])
    ex = get(h, _RA)["exposure"][_CH]
    cn = get(h, _RA)["count"][_CH]
    return {
        "stamps_none_to_all": _exact(
            "date defects, reworded", "every stamp must change reading", get(h, _SR)["defects"]),
        "normalised_rule_is_tolerant_floor": _exact(
            "date defects, reworded", "agreement on every defect", get(h, _SR)["defects"]),
        "original_stamps_untouched": _exact(
            "date defects, original wording", "no stamp changed, agreement on every defect",
            get(h, _SO)["defects"]),
        "parser_term_excludes_zero": _iv(
            BRL, "lower end of the interval above zero", t["parser_term"]["ci95"][0],
            t["parser_term"]["ci95"]),
        "residual_unresolved_negative": _iv(
            BRL, "the smaller of: upper end above zero, point below zero",
            min(res["ci95"][1], -res["point"]), res["ci95"]),
        "parser_share_point_above_one": _iv(
            "ratio", "point above one", p1["point"] - 1, p1["ci95"]),
        "parser_share_lower_end_above_half": _iv(
            "ratio", "lower end of the interval above one half", p1["ci95"][0] - 0.5,
            p1["ci95"]),
        "semantic_recall_term_positive": _iv(
            BRL, "lower end of the interval above zero",
            t["residual_recall_semantic"]["ci95"][0], t["residual_recall_semantic"]["ci95"]),
        "other_recall_term_against_agent": _iv(
            BRL, "upper end of the interval below zero",
            -t["residual_recall_other"]["ci95"][1], t["residual_recall_other"]["ci95"]),
        "semantic_over_parser_upper_end_below_one": _iv(
            "ratio", "upper end of the interval below one", 1 - p3["ci95"][1], p3["ci95"]),
        "exclusion_equals_normalisation_every_world": _exact(
            "worlds", "the two deltas equal in every world", get(h, _AN)["n_worlds"]),
        "date_class_only_class_that_changes_reading": _exact(
            "classes", "exactly one class changes the reading", len(get(h, _LOO))),
        "semantic_slice_favours_agent": _iv(
            BRL, "lower end of the percentile interval above zero", lows["percentile"][0],
            lows["percentile"]),
        "semantic_slice_every_interval": {
            **_iv(BRL, "the lowest lower end of the four intervals above zero",
                  lows[nearest][0], lows[nearest]),
            "nearest_interval": nearest},
        "floor_recovers_no_semantic_defect": _exact(
            "semantic defects, reworded", "the floor recovers none",
            sem["recall_under_both_wordings"]["pools"]["reworded"]["semantic_defects"]),
        "semantic_recall_by_exposure_lower": _iv(
            "recall (share)", "upper end of the change's interval below zero", -ex["ci95"][1],
            ex["ci95"]),
        "semantic_recall_by_count_point_lower": _iv(
            "recall (share)", "point of the change below zero", -cn["point"], cn["ci95"]),
    }


# ---------------------------------------------------------------------------
# artifact mutations
# ---------------------------------------------------------------------------
def _m(i, group, what, apply, guards=()):
    return {"id": i, "group": group, "what": what, "apply": apply,
            "expected_guards": sorted(guards)}


def _scale_terms(h, factor):
    for t in get(h, _TM).values():
        t["point"] *= factor
        for k in ("ci95", "ci95_bca", "ci95_stratified"):
            if t.get(k):
                t[k] = [v * factor for v in t[k]]


def _grow_slice(h, path, keys):
    s = get(h, path)
    for k in keys:
        s[k] += 1


def _other_class(h) -> str:
    return next(c for c in sorted(get(h, _LOO)) if c != SURFACE)


def artifact_mutations() -> list[dict]:
    flip, tol, bad = "reading_flips", "tolerated", "absent_or_malformed"
    dec = lambda term, value: lambda h: put(h, (*_TM, term, "decision"), value)
    rew_keys = ("defects", "frozen_rule_fires_after_normalisation", "tolerant_floor_found",
                "after_normalisation_agrees_with_tolerant_floor")
    orig_keys = ("defects", "frozen_rule_fires_as_printed", "frozen_floor_found",
                 "as_printed_agrees_with_frozen_floor")
    p1 = (*_SH, "parser_term_over_registered_margin")
    p3 = (*_SH, "semantic_recall_over_parser_term")

    def unresolved(k):
        return lambda h: put(h, (*_DBI, k), "not_resolved")

    def halfway(h, path, target):
        put(h, path, (get(h, path) + target) / 2)

    def new_class(h):
        loo = get(h, _LOO)
        loo["a_class_added_later"] = copy.deepcopy(loo[_other_class(h)])

    def per_class_unresolved(h):
        for k, v in get(h, _RA).items():
            if k not in ("count", "exposure"):
                v[_CH]["reading"] = "not_resolved"

    def new_recall_row(h):
        ra = get(h, _RA)
        ra["count|a_class_added_later"] = copy.deepcopy(ra[f"count|{SEMANTIC[0]}"])

    def joint_shares(h):
        j = get(h, _JR)
        for k, v in j.items():
            if k != "n":
                j[k] = 1 - v

    def texts(h):
        h["limits"].append("a limit added later")
        h["normalisation_only"]["what"] = "reworded"

    def empty_reworded(h):
        for k in (*rew_keys, "frozen_rule_fires_as_printed", "frozen_floor_found",
                  "stamps_changed_by_normalisation"):
            put(h, (*_SR, k), 0)

    def empty_original(h):
        for k in (*orig_keys, "stamps_changed_by_normalisation"):
            put(h, (*_SO, k), 0)

    def no_worlds(h):
        put(h, (*_AN, "n_worlds"), 0)
        put(h, (*_AN, "n_worlds_equal"), 0)

    every = [g["id"] for g in F.GUARDS]
    return [
        # ---- one clause of one guard reads otherwise ---------------------------------------
        _m("a_reworded_stamp_fires_as_printed", flip,
           "the frozen rule fires on one reworded stamp as printed",
           lambda h: put(h, (*_SR, "frozen_rule_fires_as_printed"), 1), ["stamps_none_to_all"]),
        _m("a_reworded_stamp_does_not_fire_after_normalisation", flip,
           "the frozen rule misses one reworded stamp after the month is rewritten",
           lambda h: put(h, (*_SR, "frozen_rule_fires_after_normalisation"),
                         get(h, _SR)["defects"] - 1), ["stamps_none_to_all"]),
        _m("normalised_rule_disagrees_with_tolerant_floor_once", flip,
           "the rule after normalisation and the D065 floor disagree on one defect",
           lambda h: put(h, (*_SR, "after_normalisation_agrees_with_tolerant_floor"),
                         get(h, _SR)["defects"] - 1), ["normalised_rule_is_tolerant_floor"]),
        _m("an_original_stamp_is_changed", flip,
           "the normalisation changes one stamp of the original wording",
           lambda h: put(h, (*_SO, "stamps_changed_by_normalisation"), 1),
           ["original_stamps_untouched"]),
        _m("rule_as_printed_disagrees_with_frozen_floor_once", flip,
           "on the original wording the rule as printed and the frozen floor disagree once",
           lambda h: put(h, (*_SO, "as_printed_agrees_with_frozen_floor"),
                         get(h, _SO)["defects"] - 1), ["original_stamps_untouched"]),
        _m("parser_term_not_resolved", flip, "the parser term's interval includes zero",
           dec("parser_term", "not_resolved"), ["parser_term_excludes_zero"]),
        _m("residual_against_the_agent", flip,
           "the residual's interval is wholly below zero (the agent is resolved worse than "
           "the tolerant floor)", dec("residual", "opposite_direction"),
           ["residual_unresolved_negative"]),
        _m("residual_for_the_agent", flip,
           "the residual's interval is wholly above zero (an agent advantage over the "
           "tolerant floor)", dec("residual", "supported_direction"),
           ["residual_unresolved_negative"]),
        _m("residual_point_not_negative", flip, "the residual's point is zero, still unresolved",
           lambda h: put(h, (*_TM, "residual", "point"), 0.0), ["residual_unresolved_negative"]),
        _m("parser_share_point_at_one", flip,
           "the parser term equals the registered margin instead of exceeding it",
           lambda h: put(h, (*p1, "point"), 1.0), ["parser_share_point_above_one"]),
        _m("parser_share_lower_end_at_half", flip,
           "the lower end of the parser term's share of the margin is one half",
           lambda h: put(h, (*p1, "ci95"), [0.5, get(h, p1)["ci95"][1]]),
           ["parser_share_lower_end_above_half"]),
        _m("semantic_recall_term_not_resolved", flip,
           "the semantic recall term's interval includes zero",
           dec("residual_recall_semantic", "not_resolved"), ["semantic_recall_term_positive"]),
        _m("other_recall_term_not_resolved", flip,
           "the term for the classes not reworded no longer excludes zero",
           dec("residual_recall_other", "not_resolved"), ["other_recall_term_against_agent"]),
        _m("semantic_over_parser_upper_end_at_one", flip,
           "the upper end of the semantic term's ratio to the parser term is one",
           lambda h: put(h, (*p3, "ci95"), [get(h, p3)["ci95"][0], 1.0]),
           ["semantic_over_parser_upper_end_below_one"]),
        _m("exclusion_differs_in_one_world", flip,
           "class exclusion and normalisation differ in one world",
           lambda h: put(h, (*_AN, "n_worlds_equal"), get(h, _AN)["n_worlds"] - 1),
           ["exclusion_equals_normalisation_every_world"]),
        _m("no_class_changes_the_reading", flip,
           "excluding the date class no longer changes the registered reading",
           lambda h: put(h, _ONLY, []), ["date_class_only_class_that_changes_reading"]),
        _m("a_second_class_changes_the_reading", flip,
           "excluding another class changes the registered reading too",
           lambda h: put(h, _ONLY, sorted([SURFACE, _other_class(h)])),
           ["date_class_only_class_that_changes_reading"]),
        _m("another_class_changes_the_reading_instead", flip,
           "another class, and not the date class, changes the registered reading",
           lambda h: put(h, _ONLY, [_other_class(h)]),
           ["date_class_only_class_that_changes_reading"]),
        _m("semantic_slice_percentile_not_resolved", flip,
           "the semantic slice's percentile interval includes zero",
           lambda h: put(h, (*_DBI, "percentile"), "not_resolved"),
           ["semantic_slice_favours_agent", "semantic_slice_every_interval"]),
        *[_m(f"semantic_slice_{k}_not_resolved", flip,
             f"the semantic slice's `{k}` interval includes zero, the percentile one does not",
             unresolved(k),
             ["semantic_slice_every_interval"])
          for k in F.SEM_INTERVALS if k != "percentile"],
        _m("floor_recovers_a_semantic_defect", flip,
           "the frozen floor recovers some exposure on the reworded semantic classes",
           lambda h: put(h, (*_FLOOR, "point"), 1.0), ["floor_recovers_no_semantic_defect"]),
        _m("recall_by_exposure_not_resolved", flip,
           "the change of the agent's semantic recall by exposure is not resolved",
           lambda h: put(h, (*_RA, "exposure", _CH, "reading"), "not_resolved"),
           ["semantic_recall_by_exposure_lower"]),
        _m("recall_by_count_point_at_zero", flip,
           "the agent's semantic recall by count does not change under the rewording",
           lambda h: put(h, (*_RA, "count", _CH, "point"), 0.0),
           ["semantic_recall_by_count_point_lower"]),
        # ---- evolution the guards are meant to let through ---------------------------------
        _m("every_term_halved", tol,
           "every term of the decomposition, point and intervals, at half its size; readings "
           "against zero unchanged", lambda h: _scale_terms(h, 0.5)),
        _m("every_term_doubled", tol,
           "every term of the decomposition at twice its size; readings unchanged",
           lambda h: _scale_terms(h, 2.0)),
        _m("one_more_reworded_date_defect", tol,
           "one more reworded date defect, read like the others (none as printed, found after "
           "the rewrite, agreeing with the tolerant floor)",
           lambda h: _grow_slice(h, _SR, rew_keys)),
        _m("one_more_original_date_defect", tol,
           "one more date defect under the original wording, read like the others",
           lambda h: _grow_slice(h, _SO, orig_keys)),
        _m("one_more_world", tol,
           "one more world in the cell, the two deltas equal there too",
           lambda h: _grow_slice(h, _AN, ("n_worlds", "n_worlds_equal"))),
        _m("a_new_class_that_does_not_change_the_reading", tol,
           "a class added to the taxonomy later, whose exclusion leaves the reading as it is",
           new_class),
        _m("per_class_recall_readings_unresolved", tol,
           "every per-class and equal-weight recall change reads not resolved (D150: the "
           "per-class readings are fields and are not all resolved)", per_class_unresolved),
        _m("a_new_per_class_recall_row", tol,
           "a recall row for a semantic class added later", new_recall_row),
        _m("parser_share_point_halfway_to_one", tol,
           "the parser term's share of the margin half as far above one",
           lambda h: halfway(h, (*p1, "point"), 1.0)),
        _m("parser_share_lower_end_halfway_to_half", tol,
           "the lower end of that share's interval half as far above one half",
           lambda h: put(h, (*p1, "ci95"),
                         [(get(h, p1)["ci95"][0] + 0.5) / 2, get(h, p1)["ci95"][1]])),
        _m("parser_share_reaches_one_in_half_the_resamples", tol,
           "the share of resamples in which the parser term reaches the margin is one half "
           "(D150: a field to be read, with no guard)",
           lambda h: put(h, (*p1, "share_of_resamples_at_least_one"), 0.5)),
        _m("joint_resample_shares_reversed", tol,
           "every share under `joint_resamples` replaced by its complement (reported, not "
           "guarded)", joint_shares),
        _m("residual_point_halfway_to_zero", tol,
           "the residual's point half as far below zero, interval unchanged",
           lambda h: halfway(h, (*_TM, "residual", "point"), 0.0)),
        _m("one_more_agent_false_positive", tol,
           "the agent's false-positive count one higher",
           lambda h: put(h, (*_N, "decomposition", "false_positives", "agent"),
                         get(h, (*_N, "decomposition", "false_positives"))["agent"] + 1)),
        _m("texts_and_limits_edited", tol,
           "a limit appended and a description reworded", texts),
        # ---- absent, empty or malformed ----------------------------------------------------
        _m("empty_artifact", bad, "an artifact with no field at all",
           lambda h: h.clear(), every),
        _m("class_excluded_section_absent", bad, "the `class_excluded` section is absent",
           lambda h: drop(h, ("class_excluded",)),
           ["exclusion_equals_normalisation_every_world",
            "date_class_only_class_that_changes_reading"]),
        _m("parser_share_interval_undefined", bad,
           "the parser term's share has no interval (what `ratio_stats` writes when no "
           "resample has a positive margin)", lambda h: put(h, (*p1, "ci95"), None),
           ["parser_share_lower_end_above_half"]),
        _m("semantic_over_parser_interval_undefined", bad,
           "the semantic term's ratio to the parser term has no interval",
           lambda h: put(h, (*p3, "ci95"), None), ["semantic_over_parser_upper_end_below_one"]),
        _m("no_reworded_date_defect", bad,
           "the reworded slice holds no date defect: every count is zero, so 'none to all' "
           "and 'agrees on every defect' would hold over nothing", empty_reworded,
           ["stamps_none_to_all", "normalised_rule_is_tolerant_floor"]),
        _m("no_original_date_defect", bad,
           "the original-wording control holds no date defect", empty_original,
           ["original_stamps_untouched"]),
        _m("no_world", bad, "the world-by-world comparison counts no world", no_worlds,
           ["exclusion_equals_normalisation_every_world"]),
        _m("a_count_written_as_text", bad,
           "the count of stamps firing after normalisation is a string of the same digits",
           lambda h: put(h, (*_SR, "frozen_rule_fires_after_normalisation"),
                         str(get(h, _SR)["defects"])), ["stamps_none_to_all"]),
        _m("a_decision_in_another_case", bad,
           "the parser term's reading is spelt with a capital",
           dec("parser_term", "Supported_direction"), ["parser_term_excludes_zero"]),
        _m("residual_point_absent", bad, "the residual has no point",
           lambda h: put(h, (*_TM, "residual", "point"), None), ["residual_unresolved_negative"]),
        _m("an_interval_reading_absent", bad,
           "one of the four readings of the semantic slice is absent",
           lambda h: drop(h, (*_DBI, "bca")), ["semantic_slice_every_interval"]),
        _m("recall_table_absent", bad, "the recall table of the agent is absent",
           lambda h: drop(h, _RA),
           ["semantic_recall_by_exposure_lower", "semantic_recall_by_count_point_lower"]),
    ]


def run_artifact_mutations(h: dict) -> list[dict]:
    out = []
    for m in artifact_mutations():
        x = copy.deepcopy(h)
        m["apply"](x)
        rep = F.guard_report(x)
        fired = sorted(r["id"] for r in rep if not r["holds"])
        out.append({
            "id": m["id"], "group": m["group"], "what": m["what"],
            "expected_outcome": "requires_rewording" if m["expected_guards"] else "accepted",
            "expected_guards": m["expected_guards"],
            "observed_outcome": "requires_rewording" if fired else "accepted",
            "guards_not_holding": fired,
            "unreadable": sorted(r["id"] for r in rep if r["unreadable"]),
            "as_expected": fired == m["expected_guards"]})
    return out


# ---------------------------------------------------------------------------
# row mutations: the rows analyse() loads are edited and the whole analysis runs again
# ---------------------------------------------------------------------------
class _Rows:
    """Stands where the path of the date-floor rows stands inside `analyse()`."""

    def __init__(self, rows: list[dict]):
        self._rows = rows

    def read_text(self) -> str:
        return "".join(json.dumps(r) + "\n" for r in self._rows)


def _cellspec() -> dict:
    reg = json.loads(F.REGISTERED.read_text())
    p = reg["hypotheses"]["H5"]["primary"]
    c = reg["hypotheses"]["H5"]["companion"]["contrast"]
    return {"floor": p["a"], "agent": p["b"], "pool": p["pool"], "noise": p["noise"],
            "cpool": c["pool"], "cnoise": c["noise"], "registered": p}


def _first(rows, pred):
    return next(r for r in sorted((r for r in rows if pred(r)), key=lambda r: r["seed"]))


def row_mutations() -> list[dict]:
    S = _cellspec()
    in_cell = lambda r, arm: (r["arm"] == arm and r["noise"] == S["noise"])
    in_comp = lambda r, arm: (r["arm"] == arm and r["noise"] == S["cnoise"])
    sem = lambda f: f["defect_class"] in SEMANTIC

    def new_pool(bp, cf):
        bp["a_slice_run_later"] = [{**copy.deepcopy(r), "pool": "a_slice_run_later"}
                                   for r in bp[S["pool"]]]

    def new_arm(bp, cf):
        bp[S["pool"]] += [{**copy.deepcopy(r), "arm": "an_arm_run_later"}
                          for r in bp[S["pool"]] if in_cell(r, S["agent"])]

    def other_noise(bp, cf):
        for r in bp[S["pool"]]:
            if r["noise"] != S["noise"]:
                r["findings"] = []

    def agent_loses(bp, cf):
        _first(bp[S["pool"]], lambda r: in_cell(r, S["agent"]) and r["findings"])["findings"] = []

    def world_dropped(bp, cf):
        seed = _first(bp[S["pool"]], lambda r: in_cell(r, S["agent"]))["seed"]
        bp[S["pool"]] = [r for r in bp[S["pool"]]
                         if not (r["noise"] == S["noise"] and r["seed"] == seed)]
        cf[:] = [r for r in cf if not (r["noise"] == S["noise"] and r["seed"] == seed)]

    def duplicated(bp, cf):
        bp[S["pool"]].append(copy.deepcopy(_first(bp[S["pool"]],
                                                  lambda r: in_cell(r, S["agent"]))))

    def tolerant_loses(bp, cf):
        _first(cf, lambda r: r["pool"] == S["pool"] and in_cell(r, F.TOLERANT)
               and r["findings"])["findings"] = []

    def comp_agent_loses_one(bp, cf):
        def matched_semantic(r):
            return sorted({r["defects"][i]["defect_class"]
                           for i in P.score(r)[1]["matched_defects"]} & set(SEMANTIC))
        r = _first(bp[S["cpool"]], lambda r: in_comp(r, S["agent"]) and matched_semantic(r))
        cls = matched_semantic(r)[0]
        r["findings"] = [f for f in r["findings"] if f["defect_class"] != cls]

    def comp_agent_loses_all(bp, cf):
        for r in bp[S["cpool"]]:
            if in_comp(r, S["agent"]):
                r["findings"] = [f for f in r["findings"] if not sem(f)]

    def comp_floor_loses_dates(bp, cf):
        for r in bp[S["cpool"]]:
            if in_comp(r, S["floor"]):
                r["findings"] = [f for f in r["findings"] if f["defect_class"] != SURFACE]

    R = lambda i, what, apply, outcome, guards=(): {
        "id": i, "what": what, "apply": apply, "expected_outcome": outcome,
        "expected_guards": sorted(guards)}
    return [
        R("no_change", "the committed rows as they are (control)", lambda bp, cf: None,
          "accepted"),
        R("a_new_pool_is_appended",
          "rows of a slice run later, under a pool name of its own", new_pool, "accepted"),
        R("a_new_arm_is_appended_to_the_cell",
          "rows of an arm run later on the worlds of the H5 cell", new_arm, "accepted"),
        R("rows_of_the_other_scan_conditions_change",
          "every finding removed from the H5 pool's rows of the other scan conditions",
          other_noise, "accepted"),
        R("an_agent_row_of_the_cell_loses_its_findings",
          "one agent episode of the H5 cell with its findings removed", agent_loses, "refused"),
        R("a_world_of_the_cell_is_dropped",
          "every row of one world of the H5 cell removed, in both row files", world_dropped,
          "refused"),
        R("an_episode_of_the_cell_is_duplicated",
          "one agent episode of the H5 cell appended a second time", duplicated, "refused"),
        R("a_tolerant_floor_row_loses_its_findings",
          "one D065 tolerant-floor episode of the cell with its findings removed",
          tolerant_loses, "refused"),
        R("companion_agent_misses_one_semantic_class_in_one_world",
          "in one agent episode of the companion cell (original wording), the findings of "
          "one semantic class it had matched are removed", comp_agent_loses_one, "accepted"),
        R("companion_agent_loses_every_semantic_finding",
          "every finding of a semantic class removed from the agent's episodes of the "
          "companion cell", comp_agent_loses_all, "requires_rewording",
          ["semantic_recall_by_exposure_lower", "semantic_recall_by_count_point_lower"]),
        R("companion_floor_loses_its_date_findings",
          "every finding of the date class removed from the frozen floor's episodes of the "
          "companion cell", comp_floor_loses_dates, "requires_rewording",
          ["original_stamps_untouched"]),
    ]


def _assert_site(e: BaseException) -> dict:
    """Where the assertion was raised: function and source line text (no line number)."""
    tb = [f for f in traceback.extract_tb(e.__traceback__)
          if Path(f.filename).resolve().is_relative_to(REPO / "scripts")]
    f = tb[-1]
    return {"script": Path(f.filename).resolve().relative_to(REPO).as_posix(),
            "function": f.name, "statement": " ".join((f.line or "").rstrip("\\").split()),
            "message": str(e)}


def run_row_mutation(m: dict, base_rows: dict, base_cf: list, committed: str) -> dict:
    S = _cellspec()
    bp, cf = copy.deepcopy(base_rows), copy.deepcopy(base_cf)
    m["apply"](bp, cf)
    keep = (F.R.load_pool_rows, F.DATE_ROWS)
    F.R.load_pool_rows = lambda _path: bp
    F.DATE_ROWS = _Rows(cf)
    obs: dict = {}
    try:
        text = P._json(F.analyse())
    except AssertionError as e:
        obs = {"outcome": "refused", "assertion": _assert_site(e)}
    else:
        h = json.loads(text)
        rep = F.guard_report(h)
        fired = sorted(r["id"] for r in rep if not r["holds"])
        obs = {"outcome": "requires_rewording" if fired else "accepted",
               "guards_not_holding": fired,
               "outputs_equal_committed_bytes": text == committed,
               "status": h["status"],
               "registered_h5_unchanged": (
                   h["registered_h5"]["ci95"] == S["registered"]["ci95"]
                   and abs(h["registered_h5"]["point"] - S["registered"]["point"]) < 1e-6)}
    finally:
        F.R.load_pool_rows, F.DATE_ROWS = keep
    ok = obs["outcome"] == m["expected_outcome"] and \
        obs.get("guards_not_holding", []) == m["expected_guards"]
    return {"id": m["id"], "what": m["what"], "expected_outcome": m["expected_outcome"],
            "expected_guards": m["expected_guards"], "observed": obs, "as_expected": ok}


def run_row_mutations(only: list[str] | None = None) -> list[dict]:
    base_rows = F.R.load_pool_rows(F.EPISODES)
    base_cf = [json.loads(ln) for ln in F.DATE_ROWS.read_text().splitlines() if ln.strip()]
    committed = F.OUT.read_text()
    return [run_row_mutation(m, base_rows, base_cf, committed) for m in row_mutations()
            if only is None or m["id"] in only]


# ---------------------------------------------------------------------------
def analyse(rows: bool = True) -> dict:
    h = json.loads(F.OUT.read_text())
    rep = F.guard_report(h)
    mg = margins(h)
    assert set(mg) == {g["id"] for g in F.GUARDS}, "a guard without a margin"
    guards = [{**r, "margin": mg[r["id"]]} for r in rep]
    am = run_artifact_mutations(h)
    rm = run_row_mutations() if rows else []
    covered = {g for m in am if m["group"] == "reading_flips" for g in m["guards_not_holding"]}
    interval = [g for g in guards if g["margin"]["slack_over_interval_width"] is not None]

    def tally(ms, key):
        out: dict[str, int] = {k: 0 for k in OUTCOMES}
        for m in ms:
            out[key(m)] += 1
        return out

    return {
        "schema": SCHEMA, "generated_by": SCRIPT, "status": "post_hoc",
        "decision_entry": f"docs/DECISIONS.md, lane `{LANE}`",
        "about": {"script": F.SCRIPT, "decision": F.DECISION,
                  "artifact": H.rel(F.OUT), "sha256": T.sha256_file(F.OUT)},
        "not_a_registered_reading": (
            "Nothing here is a result about the agent or the floor. It describes when the "
            "build of a post hoc artifact stops. H5 as registered is unchanged, and no "
            "outcome below makes a reading of D150 anything other than post hoc."),
        "inputs": {name: {"path": H.rel(path), "sha256": T.sha256_file(path)}
                   for name, path in F.INPUTS},
        "outcomes": OUTCOMES,
        "guard_kinds": F.GUARD_KINDS,
        "route_when_a_guard_does_not_hold": F.GUARD_ROUTE,
        "guards": guards,
        "all_guards_hold_on_the_committed_artifact": all(g["holds"] for g in guards),
        "guards_nearest_their_threshold": [
            g["id"] for g in sorted(interval,
                                    key=lambda g: g["margin"]["slack_over_interval_width"])],
        "artifact_mutations": {
            "what": ("the committed artifact edited in one place, guards read on the result; "
                     "one field moves where a change of rows would move several"),
            "mutations": am,
            "n": len(am),
            "by_group": {grp: {"n": sum(m["group"] == grp for m in am),
                               **tally([m for m in am if m["group"] == grp],
                                       lambda m: m["observed_outcome"])}
                         for grp in ("reading_flips", "tolerated", "absent_or_malformed")},
            "guards_with_a_mutation_that_stops_them": sorted(covered),
            "guards_without_one": sorted({g["id"] for g in F.GUARDS} - covered),
            "all_as_expected": all(m["as_expected"] for m in am)},
        "row_mutations": {
            "what": ("the rows analyse() loads edited in memory and the whole analysis run "
                     "again, assertions included; no file is edited"),
            "mutations": rm,
            "n": len(rm),
            "by_outcome": tally(rm, lambda m: m["observed"]["outcome"]),
            "completed_runs_still_post_hoc_with_registered_h5_unchanged": all(
                m["observed"]["status"] == "post_hoc" and m["observed"]["registered_h5_unchanged"]
                for m in rm if m["observed"]["outcome"] != "refused"),
            "all_as_expected": all(m["as_expected"] for m in rm)},
        "limits": [
            "post hoc, and about a post hoc build: no reading of D150 is strengthened by it",
            ("an artifact mutation edits one field; it shows that a guard reads that field, "
             "not what a change of rows would do to the other fields"),
            ("every row of the H5 cell is held by the registered analysis and by the D065 and "
             "D126 artifacts, so a row mutation there is refused before any guard is read; "
             "the guards are reached through the rows only from the companion cell. What the "
             "guards would say about an H5 cell that changed together with those artifacts "
             "is covered by artifact mutations alone"),
            ("the committed episode files are sealed: none of these edits is a change the "
             "repository allows to be committed. They are counterfactuals in memory"),
            ("a margin is the distance of the committed interval from a threshold, in the "
             "units of the field; it is not a probability that the guard would fail on new "
             "data"),
            "the expected outcomes were declared after the first build was seen",
        ],
    }


# ---------------------------------------------------------------------------
def _num(x) -> str:
    return f"{x:,.2f}" if abs(x) < 10 else f"{x:,.0f}"


def summary_md(a: dict) -> str:
    L = [
        f"# POST HOC — the guards of the H5 counterfactual build under mutation (lane `{LANE}`)",
        "",
        (f"Generated by `{SCRIPT}` from `{a['about']['artifact']}` "
         f"({a['about']['decision']}) and the rows it is built from. "
         f"{a['not_a_registered_reading']}"),
        "",
        "## Outcomes",
        "",
        *[f"- **{k}**: {v}." for k, v in a["outcomes"].items()],
        "",
        f"When a guard does not hold: {a['route_when_a_guard_does_not_hold']}",
        "",
        "## Guards and their margins on the committed artifact",
        "",
        "| guard | kind | holds | what must stay true | slack | unit | slack / interval width |",
        "|---|---|---|---|---|---|---|",
    ]
    for g in a["guards"]:
        m = g["margin"]
        rel = m["slack_over_interval_width"]
        slack = f"none ({m['counted']} counted)" if "counted" in m else _num(m["slack"])
        L.append(f"| `{g['id']}` | {g['kind'].replace('_', ' ')} | "
                 f"{'yes' if g['holds'] else 'NO'} | {m['basis']} | {slack} | {m['unit']} | "
                 f"{'-' if rel is None else f'{rel:.2f}'} |")
    L += ["",
          ("Nearest their threshold first, by slack over interval width: "
           + ", ".join(f"`{i}`" for i in a["guards_nearest_their_threshold"]) + "."),
          "",
          "Kinds: " + "; ".join(f"*{k.replace('_', ' ')}* = {v}"
                                for k, v in a["guard_kinds"].items()) + ".",
          "",
          "## Artifact mutations",
          "",
          a["artifact_mutations"]["what"].capitalize() + ".",
          "",
          "| group | mutations | accepted | requires rewording |",
          "|---|---|---|---|"]
    for grp, v in a["artifact_mutations"]["by_group"].items():
        L.append(f"| {grp.replace('_', ' ')} | {v['n']} | {v['accepted']} | "
                 f"{v['requires_rewording']} |")
    am = a["artifact_mutations"]
    L += ["",
          (f"Guards stopped by at least one single-field mutation: "
           f"{len(am['guards_with_a_mutation_that_stops_them'])} of {len(a['guards'])}; "
           f"without one: {am['guards_without_one']}. Every mutation as declared: "
           f"{'yes' if am['all_as_expected'] else 'NO'}."),
          "",
          "| mutation | group | what | outcome | guards that do not hold | unreadable field |",
          "|---|---|---|---|---|---|"]
    for m in am["mutations"]:
        fired = m["guards_not_holding"]
        shown = (f"all {len(fired)}" if len(fired) == len(a["guards"]) else
                 ", ".join(f"`{g}`" for g in fired) or "-")
        L.append(f"| `{m['id']}` | {m['group'].replace('_', ' ')} | {m['what']} | "
                 f"{m['observed_outcome'].replace('_', ' ')} | {shown} | "
                 f"{'yes' if m['unreadable'] else '-'} |")
    rm = a["row_mutations"]
    L += ["",
          "## Row mutations",
          "",
          rm["what"].capitalize() + ".",
          "",
          ("| mutation | what | outcome | stopped by | outputs equal the committed bytes |"),
          "|---|---|---|---|---|"]
    for m in rm["mutations"]:
        o = m["observed"]
        if o["outcome"] == "refused":
            s = o["assertion"]
            by = f"assertion in `{s['function']}`: `{s['statement']}`"
            eq = "-"
        else:
            by = ", ".join(f"`{g}`" for g in o["guards_not_holding"]) or "-"
            eq = "yes" if o["outputs_equal_committed_bytes"] else "no (stale; rebuild)"
        L.append(f"| `{m['id']}` | {m['what']} | {o['outcome'].replace('_', ' ')} | {by} | "
                 f"{eq} |")
    L += ["",
          ("By outcome: " + ", ".join(f"{k.replace('_', ' ')} {v}"
                                       for k, v in rm["by_outcome"].items())
           + f". Every run that completed is still post hoc with the registered H5 unchanged: "
           f"{'yes' if rm['completed_runs_still_post_hoc_with_registered_h5_unchanged'] else 'NO'}."
           f" Every mutation as declared: {'yes' if rm['all_as_expected'] else 'NO'}."),
          "",
          "Limits:",
          *[f"- {x}" for x in a["limits"]]]
    return "\n".join(L) + "\n"


def outputs() -> dict[Path, str]:
    a = json.loads(P._json(analyse()))
    bad = []
    if not a["all_guards_hold_on_the_committed_artifact"]:
        bad.append("a guard does not hold on the committed artifact")
    bad += [f"artifact mutation {m['id']}: guards {m['guards_not_holding']}, declared "
            f"{m['expected_guards']}" for m in a["artifact_mutations"]["mutations"]
            if not m["as_expected"]]
    bad += [f"row mutation {m['id']}: observed {m['observed']}, declared "
            f"{m['expected_outcome']} {m['expected_guards']}"
            for m in a["row_mutations"]["mutations"] if not m["as_expected"]]
    if a["artifact_mutations"]["guards_without_one"]:
        bad.append(f"guards no mutation stops: {a['artifact_mutations']['guards_without_one']}")
    if not a["row_mutations"]["completed_runs_still_post_hoc_with_registered_h5_unchanged"]:
        bad.append("a completed run is not post hoc, or moved the registered H5")
    if bad:
        raise SystemExit("guard sensitivity: " + "\n  ".join(bad))
    return {OUT: P._json(a), SUMMARY: summary_md(a)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true",
                    help="write nothing; fail if a committed output differs")
    a = ap.parse_args(argv)
    outs = outputs()
    if a.check:
        stale = [H.rel(p) for p, s in outs.items() if not p.exists() or p.read_text() != s]
        if stale:
            print("stale: " + ", ".join(stale))
            return 1
        print("posthoc h5 guard sensitivity: committed outputs are current")
        return 0
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for p, s in outs.items():
        p.write_text(s)
        print(f"wrote {H.rel(p)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
