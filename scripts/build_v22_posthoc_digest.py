"""POST HOC digest: carries the four wave-1 post hoc artifacts into the paper,
the README and results/v22/SUMMARY.md (docs/DECISIONS.md D072).

Reads, and never writes:
  results/v22/posthoc_date_floor/date_floor_counterfactual.json   (D065)
  results/v22/texture_fp_sensitivity.json                         (D063)
  results/v22/robustness/robustness.json                          (D062)
  results/v22/fp_audit/fp_audit.json                              (D064)

Writes results/v22/posthoc_digest.json, three generated tables and a macro file
(results/v22/tables and paper/tables), results/v22/SUMMARY.md and the generated
block of README.md. It is the one writer of SUMMARY.md (docs/DECISIONS.md D110):
the text of the registered readings comes from `registered_summary` of
scripts/build_v22_paper.py, which no longer writes the file, and this script's
section follows it. All outputs are built in memory and then put in place by
scripts/atomic_write.py, so a stopped build leaves each file whole.
It computes nothing: every figure is copied from one of the four artifacts, whose
SHA-256 is recorded. `guards` stops the build when a direction word used in the
hand-written prose around the macros no longer holds.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
V22 = REPO / "results" / "v22"
PT = REPO / "paper" / "tables"
SCRIPT = "scripts/build_v22_posthoc_digest.py"
SCHEMA = "malha-v22-posthoc-digest-1"
DECISION = "docs/DECISIONS.md D072"
SOURCES = {
    "date_floor": ("results/v22/posthoc_date_floor/date_floor_counterfactual.json", "D065"),
    "texture": ("results/v22/texture_fp_sensitivity.json", "D063"),
    "robustness": ("results/v22/robustness/robustness.json", "D062"),
    "fp_audit": ("results/v22/fp_audit/fp_audit.json", "D064"),
}
OUT = V22 / "posthoc_digest.json"
TABLES = ("v22_posthoc_macros.tex", "v22_posthoc_date_floor.tex", "v22_posthoc_robustness.tex")
COPY = ("v22_texture_fp_sensitivity.tex",)
README = REPO / "README.md"
SUMMARY = V22 / "SUMMARY.md"
SUMMARY_HEAD = "\n## Post hoc checks on the registered readings (D062-D065)\n"
BEGIN = "<!-- BEGIN GENERATED: v22-posthoc (scripts/build_v22_posthoc_digest.py; do not hand-edit) -->"
END = "<!-- END GENERATED: v22-posthoc -->"
HYPS = ("H1", "H2", "H3", "H4", "H5")
TOL, ANYDAY = "ocr_rules_book4_datetol", "ocr_rules_book4_datetol_anyday"
WORD = {"not_resolved": "not resolved", "supported_direction": "supported",
        "opposite_direction": "opposite direction", "effect_detected": "effect detected"}


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


commit = _load("atomic_write").commit


def _contrast(c: dict) -> dict:
    keep = ("point", "ci95", "decision", "n_worlds", "n_a_cheaper", "n_b_cheaper", "n_tied")
    return {k: c[k] for k in keep if k in c}


def digest(root: Path = REPO) -> dict:
    src, inputs = {}, {}
    for key, (rel, entry) in SOURCES.items():
        raw = (root / rel).read_bytes()
        src[key] = json.loads(raw)
        inputs[key] = {"path": rel, "sha256": hashlib.sha256(raw).hexdigest(), "decision": entry}
    df, tx, rb, fa = src["date_floor"], src["texture"]["agent"], src["robustness"], src["fp_audit"]

    v, any_ = df["variants"][TOL], df["variants"][ANYDAY]
    grid = v["price_grid_vs_agent"]
    date_floor = {
        "cell": df["cell"], "status": df["status"], "limits": df["limits"],
        "registered": _contrast(df["registered_h5_frozen_floor_vs_agent"]),
        "tolerant": _contrast(v["contrasts_vs_agent"]["all_classes"]),
        "tolerant_anyday": _contrast(any_["contrasts_vs_agent"]["all_classes"]),
        "semantic_only": _contrast(v["contrasts_vs_agent"]["semantic_classes_only"]),
        "frozen_minus_tolerant": _contrast(v["frozen_floor_minus_date_tolerant_floor"]),
        "strict_cap3": _contrast(v["strict_cap3_vs_agent"]),
        "date_class": v["date_class"], "n_added_findings": v["n_added_findings"],
        "grid_decisions": v["grid_decisions"],
        "price_grid": {k: {"tolerant": _contrast(g["date_tolerant_floor"]),
                           "frozen": _contrast(g["frozen_floor"])} for k, g in sorted(grid.items())},
        "proxy_point_difference": df["d058_proxy_vs_measurement"]["point_difference"],
        "fp_on_benign_stamp": df["texture_false_positives"][TOL]["fp_on_benign_canhoto_stamp"],
        "original_pool": {"n_worlds": df["original_wording_pool_no_regression"]["n_worlds"],
                          "identical": df["original_wording_pool_no_regression"][TOL]
                          ["worlds_with_identical_findings"]},
    }

    def tex_reading(r: dict) -> dict:
        return {"findings": r["findings"], "fp": r["false_positives_considered"],
                "share": r["share_of_false_positives"]["rate"],
                "wilson95": r["share_of_false_positives"]["wilson95"],
                "worlds": r["worlds_with_one"], "by_kind": r["findings_by_kind"],
                "world_bootstrap": r["world_bootstrap"]["ci95_percentile"]}

    base = tx["scan_citation_base_rate"]["false_positives"]
    texture = {
        "cell": src["texture"]["cell"], "status": src["texture"]["status"],
        "limits": src["texture"]["limits"],
        "primary": tex_reading(tx["primary"]), "widest": tex_reading(tx["widest_same_error"]),
        "any_class": tx["any_class"]["findings"],
        "range_same_class": tx["range_same_class"],
        "range_same_or_sibling_class": tx["range_same_or_sibling_class"],
        "placebo": {k: {x: p[x] for x in ("true_inventory", "placebo_max", "shifts",
                                          "shifts_at_or_above_true")}
                    for k, p in sorted(tx["placebo_shifted_inventory"].items())},
        "base_rate": {x: base[x] for x in ("cited_scans", "of_which_texture", "rate",
                                           "chance_rate", "p_two_sided_monte_carlo")},
        "citation_audit": tx["citation_audit"],
        "texture_share_of_scans": src["texture"]["texture_share_of_scans"],
    }

    robustness = {}
    for h in (*HYPS, "H5_companion"):
        c = rb["contrasts"][h]
        if not c["matches_registered_artifact"]:
            raise SystemExit(f"{h}: robustness artifact does not match the registered analysis")
        reg, jk, tr, iv = c["registered"], c["jackknife"], c["trimming"], c["intervals"]
        robustness[h] = {
            "a": c["a"], "b": c["b"], "n_worlds": c["n_worlds"], "point": reg["point"],
            "percentile": reg["ci95"], "decision_percentile": reg["decision_percentile"],
            "bca": reg["ci95_bca"], "decision_bca": reg["decision_bca"],
            "percentile_bca_agree": iv["percentile_vs_bca_registered_agree"],
            "bca_seed_share": iv["seed_spread"]["bca"]["decision_share"],
            "percentile_seed_share": iv["seed_spread"]["percentile"]["decision_share"],
            "loo_point_range": jk["loo_point_range"], "loo_sign_change": jk["loo_sign_change"],
            "loo_decision_changes": jk["n_loo_decision_changes_percentile"],
            "trim_flip_sign": tr["against"]["k_to_flip_sign"],
            "trim_change_decision_against": tr["against"]["k_to_change_percentile_decision"],
            "trim_change_decision_toward": tr["toward"]["k_to_change_percentile_decision"],
            "trim_searched": tr["against"]["k_searched_for_decision"],
            "break_even_rework_neutral":
                c["price"]["by_mode_profile"]["permissive|neutral"]["break_even_rework"],
            "price_grid_decision_share": c["price"]["p_autuacao_map"]["decision_share"],
        }

    fp_audit = {
        "status": fa["status"], "hand_audit": {k: fa["hand_audit"][k]
                                               for k in ("status", "n_verdicts")},
        "population": {k: fa["population"][k] for k in
                       ("n_false_positives", "n_agent_originated", "n_agent_episodes",
                        "n_agent_cells", "by_category")},
        "sampling": {k: fa["sampling"][k] for k in ("n_sampled", "n_reliability", "n_strata")},
        "bound": {h: {"registered_decision": f["registered_decision"],
                      "decision_changes_at_q": f["decision_changes_at_q"],
                      "point_sign_changes_at_q": f["point_sign_changes_at_q"],
                      "q0": _contrast(f["steps"][0]), "q1": _contrast(f["steps"][-1])}
                  for h, f in sorted(fa["forgiven_contrasts"].items())},
    }
    d = {"schema": SCHEMA, "generated_by": SCRIPT, "status": "post_hoc", "decision": DECISION,
         "what": ("figures copied from four post hoc artifacts for the paper, README and "
                  "SUMMARY; nothing is computed here and no registered reading is changed"),
         "inputs": inputs, "date_floor": date_floor, "texture": texture,
         "robustness": robustness, "fp_audit": fp_audit}
    d["prose_guards"] = guards(d)
    return json.loads(json.dumps(d, sort_keys=True))


def guards(d: dict) -> list[str]:
    """Each line is a statement the hand-written prose makes in words. If one stops
    holding, the prose has to be rewritten, not rebuilt."""
    df, tx, rb, fa = d["date_floor"], d["texture"], d["robustness"], d["fp_audit"]
    t, dc = df["tolerant"], df["date_class"]
    checks = [
        ("registered H5 is supported and unchanged", df["registered"]["decision"] == "supported_direction"),
        ("tolerant floor vs agent is not resolved", t["decision"] == "not_resolved"),
        ("its point is on the floor's side", t["point"] < 0),
        ("the tolerant floor is cheaper in more worlds than the agent",
         t["n_a_cheaper"] > t["n_b_cheaper"]),
        ("the tolerant floor finds every date-format defect with no false positive of the class",
         dc["date_tolerant_floor"]["fn"] == 0 and dc["date_tolerant_floor"]["fp"] == 0
         and dc["frozen_floor"]["tp"] == 0 and df["fp_on_benign_stamp"] == 0),
        ("no registered price cell favours the agent against the tolerant floor",
         "supported_direction" not in df["grid_decisions"]["date_tolerant_floor"]),
        ("the measurement equals the D058 proxy", abs(df["proxy_point_difference"]) < 0.005),
        ("the day-window sensitivity gives the same reading",
         df["tolerant_anyday"]["decision"] == t["decision"]),
        ("the agent keeps an advantage on the semantic classes",
         df["semantic_only"]["decision"] == "supported_direction"),
        ("the original-wording pool is unchanged by the wider parser",
         df["original_pool"]["identical"] == df["original_pool"]["n_worlds"]),
        ("the same-class texture count moves by at most one finding across the grid",
         tx["range_same_class"][1] - tx["range_same_class"][0] <= 1
         and tx["range_same_class"][1] == tx["primary"]["findings"]),
        ("no placebo inventory reaches the same-class count",
         all(p["shifts_at_or_above_true"] == 0 for p in tx["placebo"].values())),
        ("the any-class citations land on texture at the chance rate",
         tx["base_rate"]["p_two_sided_monte_carlo"] > 0.05),
        ("the widest reading is a minority of the false positives", tx["widest"]["share"] < 0.5),
        ("most of the widest reading is the paraphrased purchase DANFE",
         2 * tx["widest"]["by_kind"]["paraphrased_purchase_danfe"] > tx["widest"]["findings"]),
        ("H1 is the only registered cell where percentile and BCa disagree",
         [h for h in HYPS if not rb[h]["percentile_bca_agree"]] == ["H1"]
         and rb["H1"]["decision_percentile"] == "not_resolved"
         and rb["H1"]["decision_bca"] == "supported_direction"),
        ("no single world changes a registered decision",
         all(rb[h]["loo_decision_changes"] == 0 for h in HYPS)),
        ("H3 is the only registered cell whose sign changes when one world is left out",
         [h for h in HYPS if rb[h]["loo_sign_change"]] == ["H3"]),
        ("H1, H3 and H5 change decision within the searched removals; H2 and H4 do not",
         all(rb[h]["trim_change_decision_against"] is not None for h in ("H1", "H3", "H5"))
         and all(rb[h]["trim_change_decision_against"] is None for h in ("H2", "H4"))),
        ("the hand audit of false positives is not done",
         fa["hand_audit"]["status"] == "not_done" and fa["hand_audit"]["n_verdicts"] == 0),
        ("the audit bound moves H1 and leaves H5 supported at every q",
         fa["bound"]["H1"]["decision_changes_at_q"] is not None
         and fa["bound"]["H5"]["decision_changes_at_q"] is None),
    ]
    bad = [name for name, ok in checks if not ok]
    if bad:
        raise SystemExit("post hoc prose guard failed; the prose in paper/malha.tex and the "
                         "sentences in this script must be rewritten: " + "; ".join(bad))
    return [name for name, _ in checks]


# ---- formatting -----------------------------------------------------------
def n(x: float) -> str:
    return f"{x:+,.0f}"


def ci(c: dict | list) -> str:
    lo, hi = c["ci95"] if isinstance(c, dict) else c
    return f"[{lo:+,.0f}, {hi:+,.0f}]"


def dci(c: dict) -> str:
    return f"{n(c['point'])} {ci(c)}"


def pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def tn(x: float, sign: bool = True) -> str:
    s = f"{abs(x):,.0f}".replace(",", "{,}")
    return ("$-$" if x < 0 else "+" if sign else "") + s


def tci(c: dict | list) -> str:
    lo, hi = c["ci95"] if isinstance(c, dict) else c
    return f"[{tn(lo)}, {tn(hi)}]"


def esc(s: str) -> str:
    return s.replace("_", "\\_").replace("%", "\\%")


def k_removed(x: int | None, searched: int | None = None) -> str:
    return str(x) if x is not None else (f"> {searched}" if searched else "never")


def share(sh: dict) -> str:
    return ", ".join(f"{WORD[k]} {pct(v)}" for k, v in sorted(sh.items()))


# ---- markdown -------------------------------------------------------------
def summary_lines(d: dict) -> list[str]:
    df, tx, rb, fa = d["date_floor"], d["texture"], d["robustness"], d["fp_audit"]
    t, dc, g = df["tolerant"], df["date_class"], df["grid_decisions"]
    src = d["inputs"]
    out = ["", SUMMARY_HEAD.strip(), "",
           (f"Generated by `{SCRIPT}` ({DECISION}); every figure is copied from the artifact "
            "named in its paragraph. Nothing here is a registered reading and no registered "
            "point, interval or decision is changed."), "",
           "### H5 against a floor with a format-tolerant date rule (post hoc, D065)", "",
           (f"Source: `{src['date_floor']['path']}`. The rule was written after the registered "
            "result, the by-class review and the stamp format of the slice were known; it "
            "widens the date parser of the strong floor and nothing else. Delta = EL(floor) - "
            "EL(agent), BRL per world; positive means the agent is cheaper."), "",
           "| floor | status | date-format defects found | Delta vs agent | reading | agent / floor / tied worlds |",
           "|---|---|---|---|---|---|"]
    r = df["registered"]
    out.append(f"| `{df['cell']['frozen_floor']}` (frozen) | registered (H5) | "
               f"{dc['frozen_floor']['tp']}/{dc['frozen_floor']['defects']} | {dci(r)} | "
               f"{WORD[r['decision']]} | {r['n_b_cheaper']} / {r['n_a_cheaper']} / {r['n_tied']} |")
    for arm, c, note in ((TOL, t, "post hoc"), (ANYDAY, df["tolerant_anyday"], "post hoc, sensitivity")):
        out.append(f"| `{arm}` | {note} | {dc['date_tolerant_floor']['tp']}/"
                   f"{dc['date_tolerant_floor']['defects']} | {dci(c)} | {WORD[c['decision']]} | "
                   f"{c['n_b_cheaper']} / {c['n_a_cheaper']} / {c['n_tied']} |")
    out += ["",
            (f"- Against the tolerant floor the registered direction is not kept: {dci(t)}, "
             f"floor cheaper in {t['n_a_cheaper']} worlds, agent in {t['n_b_cheaper']}, "
             f"{t['n_tied']} tied. Registered price cells: frozen floor "
             f"{share_counts(g['frozen_floor'])}; tolerant floor {share_counts(g['date_tolerant_floor'])}."),
            (f"- The parser alone (frozen floor minus tolerant floor): {dci(df['frozen_minus_tolerant'])}. "
             f"Findings added: {df['n_added_findings']}; false positives of the class: "
             f"{dc['date_tolerant_floor']['fp']}; on benign new-format stamps: {df['fp_on_benign_stamp']}."),
            (f"- Semantic classes only, agent against the tolerant floor: {dci(df['semantic_only'])} "
             f"({WORD[df['semantic_only']['decision']]}). Strict citation reading (`strict_cap3`): "
             f"{dci(df['strict_cap3'])} ({WORD[df['strict_cap3']['decision']]})."),
            (f"- Original-wording pool (`v22`, clean): the tolerant floor's findings equal the frozen "
             f"floor's in {df['original_pool']['identical']} of {df['original_pool']['n_worlds']} worlds."),
            "- Limits: " + "; ".join(df["limits"]) + ".", "",
            "### Texture false positives: how much is the definition (post hoc, D063)", "",
            f"Source: `{src['texture']['path']}`; full grid in `results/v22/TEXTURE_FP_SENSITIVITY.md`.", ""]
    p, w, b = tx["primary"], tx["widest"], tx["base_rate"]
    pl = tx["placebo"]["d058|same_class"]
    out += [(f"- Same class (the reported reading): {p['findings']} of {p['fp']} false positives "
             f"({pct(p['share'])}; Wilson 95% {pct(p['wilson95'][0])} to {pct(p['wilson95'][1])}), in "
             f"{p['worlds']} worlds; {tx['range_same_class'][0]} to {tx['range_same_class'][1]} across "
             f"every citation rule and scorer mode; placebo inventories at or above it: "
             f"{pl['shifts_at_or_above_true']} of {pl['shifts']}."),
            (f"- Widest reading (linked document, same or sibling class): {w['findings']} of {w['fp']} "
             f"({pct(w['share'])}; {pct(w['wilson95'][0])} to {pct(w['wilson95'][1])}), in {w['worlds']} "
             f"worlds; {w['by_kind']['paraphrased_purchase_danfe']} of them on paraphrased purchase "
             f"DANFEs. The same-class count is a lower bound."),
            (f"- Any class ({tx['any_class']} findings) is not informative alone: "
             f"{tx['texture_share_of_scans']['texture_scans']} of {tx['texture_share_of_scans']['scans']} "
             f"scans in the slice are texture, and of {b['cited_scans']} scans cited by false positives "
             f"{b['of_which_texture']} are texture ({pct(b['rate'])}) against {pct(b['chance_rate'])} by "
             f"chance (Monte Carlo p = {b['p_two_sided_monte_carlo']:.3f})."),
            (f"- {tx['citation_audit']['cites_no_scan']} of the {p['fp']} false positives cite no scan "
             "at all. No false positive was read by hand; a citation is taken as what the finding is about."),
            "", "### How much the registered readings lean on the interval method and on few worlds (post hoc, D062)", "",
            (f"Source: `{src['robustness']['path']}`; more in `results/v22/robustness/ROBUSTNESS.md`. "
             "The percentile interval is the registered decision rule; BCa is the registered companion. "
             "\"Removed\" counts worlds taken out most-supporting first (searched up to "
             f"{rb['H1']['trim_searched']})."), "",
            "| H | Delta [percentile] | reading | BCa | BCa reading | leave-one-out mean | sign flips, one world out | worlds removed to flip sign | to change the reading | FP price x P(autuacao) grid |",
            "|---|---|---|---|---|---|---|---|---|---|"]
    for h in HYPS:
        c = rb[h]
        out.append(
            f"| {h} | {n(c['point'])} {ci(c['percentile'])} | {WORD[c['decision_percentile']]} | "
            f"{ci(c['bca'])} | {WORD[c['decision_bca']]} | {ci(c['loo_point_range'])} | "
            f"{'yes' if c['loo_sign_change'] else 'no'} | {k_removed(c['trim_flip_sign'])} | "
            f"{k_removed(c['trim_change_decision_against'], c['trim_searched'])} | "
            f"{share(c['price_grid_decision_share'])} |")
    h1, h3, h5 = rb["H1"], rb["H3"], rb["H5"]
    out += ["",
            (f"- H1 is the fragile one: percentile {ci(h1['percentile'])} ({WORD[h1['decision_percentile']]}) "
             f"against BCa {ci(h1['bca'])} ({WORD[h1['decision_bca']]}); over 200 bootstrap seeds the BCa "
             f"reading is {share(h1['bca_seed_share'])}. The registered rule is the percentile interval, so "
             "H1 stays not resolved."),
            (f"- H3 has no stable sign: leaving one world out moves the mean over {ci(h3['loo_point_range'])}."),
            (f"- H5 keeps its reading with any one world left out, and changes it after "
             f"{h5['trim_change_decision_against']} of {h5['n_worlds']} worlds are removed."),
            "- No single world changes any registered decision.", "",
            "### False positives: audit frame and bound; the hand audit is not done (post hoc, D064)", "",
            f"Source: `{src['fp_audit']['path']}`; method `docs/FP_AUDIT.md`.", ""]
    pop, sm = fa["population"], fa["sampling"]
    out += [(f"- Population: {pop['n_false_positives']} false positives in {pop['n_agent_episodes']} "
             f"agent episodes ({pop['n_agent_cells']} cells), {pop['n_agent_originated']} originated by "
             f"the agent. Sampled for audit: {sm['n_sampled']} in {sm['n_strata']} strata "
             f"({sm['n_reliability']} for a second rater). Judged by a person: "
             f"{fa['hand_audit']['n_verdicts']}."),
            ("- Bound: each registered contrast with every agent-originated false positive unpriced "
            "(q = 1; would require an auditor to uphold all of them):"), ""]
    out += ["| H | registered (q = 0) | reading | q = 1 | reading | reading changes at q |",
            "|---|---|---|---|---|---|"]
    for h, f in fa["bound"].items():
        q = f["decision_changes_at_q"]
        out.append(f"| {h} | {dci(f['q0'])} | {WORD[f['q0']['decision']]} | {dci(f['q1'])} | "
                   f"{WORD[f['q1']['decision']]} | {'never' if q is None else f'{q:g}'} |")
    out += ["", "The q > 0 column is a bound, not a measurement, and not evidence about the agent.", ""]
    return out


def share_counts(g: dict) -> str:
    return ", ".join(f"{WORD[k]} in {v}" for k, v in sorted(g.items()))


def readme_block(d: dict) -> str:
    df, tx, rb, fa = d["date_floor"], d["texture"], d["robustness"], d["fp_audit"]
    t, p, w, h1, h5 = df["tolerant"], tx["primary"], tx["widest"], rb["H1"], rb["H5"]
    g = df["grid_decisions"]["date_tolerant_floor"]
    lines = [
        BEGIN,
        ("**Post hoc checks on those readings** (none is registered; none changes a registered "
         "number; generated from `results/v22/posthoc_digest.json`, printed in full in "
         "`results/v22/SUMMARY.md`):"), "",
        (f"- **H5 does not survive a floor that parses the date (D065).** A format-tolerant date "
         f"rule, written outside `src/` after the result and the stamp format were known, finds "
         f"{df['date_class']['date_tolerant_floor']['tp']}/{df['date_class']['date_tolerant_floor']['defects']} "
         f"date-format defects with {df['date_class']['date_tolerant_floor']['fp']} false positives of "
         f"the class. Against that floor the contrast is {dci(t)}: {WORD[t['decision']]}, floor cheaper "
         f"in {t['n_a_cheaper']} worlds, agent in {t['n_b_cheaper']}; across the registered price cells "
         f"{share_counts(g)}. On the semantic classes alone the agent keeps {dci(df['semantic_only'])}. "
         f"The registered H5 stands as registered; this is what it is worth once the parser is widened, "
         f"and a rule written knowing the format is not evidence about a floor frozen beforehand."),
        (f"- **The texture count is stable; the any-class count says little (D063).** Same class: "
         f"{tx['range_same_class'][0]} to {tx['range_same_class'][1]} of {p['fp']} false positives "
         f"across every citation rule and scorer mode, above every placebo inventory; widest reading "
         f"{w['findings']} of {w['fp']}. Scans cited by false positives are texture at the chance rate "
         f"({pct(tx['base_rate']['rate'])} against {pct(tx['base_rate']['chance_rate'])})."),
        (f"- **H1 depends on the interval method (D062).** Percentile {ci(h1['percentile'])} "
         f"({WORD[h1['decision_percentile']]}, the registered rule) against BCa {ci(h1['bca'])} "
         f"({WORD[h1['decision_bca']]}). H3's sign flips when one world is left out. H5 keeps its "
         f"reading with any one world out and loses it after {h5['trim_change_decision_against']} of "
         f"{h5['n_worlds']} worlds are removed. No single world changes a registered decision."),
        (f"- **The false positives are still not audited by hand (D064).** "
         f"{fa['population']['n_false_positives']} agent false positives are listed, "
         f"{fa['sampling']['n_sampled']} are sampled on blind sheets, {fa['hand_audit']['n_verdicts']} "
         f"have been judged. As a bound only: if an auditor upheld every agent-originated one, H1 would "
         f"read {dci(fa['bound']['H1']['q1'])} and H5 {dci(fa['bound']['H5']['q1'])}."),
        END]
    return "\n".join(lines)


# ---- LaTeX ----------------------------------------------------------------
def _head(what: str) -> str:
    return (f"% auto-generated by {SCRIPT} from results/v22/posthoc_digest.json — do not "
            f"hand-edit ({what})\n")


def macros(d: dict) -> str:
    df, tx, rb, fa = d["date_floor"], d["texture"], d["robustness"], d["fp_audit"]
    t, dc, g = df["tolerant"], df["date_class"], df["grid_decisions"]["date_tolerant_floor"]
    p, w, b = tx["primary"], tx["widest"], tx["base_rate"]
    hi = df["price_grid"]["neutral_r1500"]["tolerant"]
    m = {
        "DateTolDelta": tn(t["point"]), "DateTolCI": tci(t), "DateTolVerdict": WORD[t["decision"]],
        "DateTolFloorCheaper": t["n_a_cheaper"], "DateTolAgentCheaper": t["n_b_cheaper"],
        "DateTolTied": t["n_tied"], "DateTolN": t["n_worlds"],
        "DateTolTP": dc["date_tolerant_floor"]["tp"], "DateTolDefects": dc["date_tolerant_floor"]["defects"],
        "DateTolFP": dc["date_tolerant_floor"]["fp"], "DateTolStampFP": df["fp_on_benign_stamp"],
        "DateTolGridUnresolved": g.get("not_resolved", 0), "DateTolGridOpposite": g.get("opposite_direction", 0),
        "DateTolHighFPDelta": tn(hi["point"]), "DateTolHighFPCI": tci(hi),
        "DateTolParserDelta": tn(df["frozen_minus_tolerant"]["point"]),
        "DateTolParserCI": tci(df["frozen_minus_tolerant"]),
        "DateTolSemDelta": tn(df["semantic_only"]["point"]), "DateTolSemCI": tci(df["semantic_only"]),
        "DateTolStrictDelta": tn(df["strict_cap3"]["point"]), "DateTolStrictCI": tci(df["strict_cap3"]),
        "DateTolOrigSame": df["original_pool"]["identical"], "DateTolOrigN": df["original_pool"]["n_worlds"],
        "TexSameMin": tx["range_same_class"][0], "TexSameMax": tx["range_same_class"][1],
        "TexWidest": w["findings"], "TexWidestWorlds": w["worlds"], "TexFP": p["fp"],
        "TexWidestPct": f"{100 * w['share']:.1f}", "TexWidestDanfe": w["by_kind"]["paraphrased_purchase_danfe"],
        "TexPlaceboShifts": tx["placebo"]["d058|same_class"]["shifts"],
        "TexCitedScans": b["cited_scans"], "TexCitedTexture": b["of_which_texture"],
        "TexCitedPct": f"{100 * b['rate']:.1f}", "TexChancePct": f"{100 * b['chance_rate']:.1f}",
        "TexNoScan": tx["citation_audit"]["cites_no_scan"],
        "TexScans": tx["texture_share_of_scans"]["scans"],
        "TexTextureScans": tx["texture_share_of_scans"]["texture_scans"],
        "HoneBCaSupportedPct": f"{100 * rb['H1']['bca_seed_share'].get('supported_direction', 0):.0f}",
        "HoneTrimSign": rb["H1"]["trim_flip_sign"], "HoneTrimDecision": rb["H1"]["trim_change_decision_against"],
        "HthreeLooLo": tn(rb["H3"]["loo_point_range"][0]), "HthreeLooHi": tn(rb["H3"]["loo_point_range"][1]),
        "HfiveTrimDecision": rb["H5"]["trim_change_decision_against"],
        "HfiveTrimSign": rb["H5"]["trim_flip_sign"],
        "HfiveLooLo": tn(rb["H5"]["loo_point_range"][0]), "HfiveLooHi": tn(rb["H5"]["loo_point_range"][1]),
        "HfiveGridSupportedPct": f"{100 * rb['H5']['price_grid_decision_share'].get('supported_direction', 0):.0f}",
        "FPAuditPopulation": fa["population"]["n_false_positives"],
        "FPAuditSampled": fa["sampling"]["n_sampled"], "FPAuditJudged": fa["hand_audit"]["n_verdicts"],
    }
    body = "".join(f"\\newcommand{{\\vph{k}}}{{{v}}}\n" for k, v in m.items())
    return _head("one macro per figure; all post hoc, D062-D065") + body


def date_floor_table(d: dict) -> str:
    df = d["date_floor"]
    dc = df["date_class"]

    def row(label, status, tp, c):
        return (f"{label} & {status} & {tp} & {tn(c['point'])} {tci(c)} & {WORD[c['decision']]} & "
                f"{c['n_b_cheaper']} / {c['n_a_cheaper']} / {c['n_tied']} \\\\\n")
    fz = f"{dc['frozen_floor']['tp']}/{dc['frozen_floor']['defects']}"
    tl = f"{dc['date_tolerant_floor']['tp']}/{dc['date_tolerant_floor']['defects']}"
    s = _head("Delta = EL(floor) - EL(agent), BRL per world; every row but the first is post hoc, D065")
    s += ("\\begin{tabular}{llrrll}\n\\toprule\n"
          "floor, price cell & status & date defects found & $\\Delta$EL [95\\% CI], BRL & reading & "
          "agent / floor cheaper / tied \\\\\n\\midrule\n")
    s += row(f"\\texttt{{{esc(df['cell']['frozen_floor'])}}} (frozen)", "registered (H5)", fz, df["registered"])
    s += row(f"\\texttt{{{esc(TOL)}}}", "post hoc", tl, df["tolerant"])
    s += row(f"\\texttt{{{esc(ANYDAY)}}}", "post hoc", tl, df["tolerant_anyday"])
    s += "\\midrule\n"
    for cell, g in df["price_grid"].items():
        prof, rw = cell.rsplit("_r", 1)
        s += row(f"tolerant floor, {prof}, FP R\\${tn(int(rw), sign=False)}",
                 "post hoc", tl, g["tolerant"])
    s += row("tolerant floor, \\texttt{strict\\_cap3} scorer", "post hoc", tl, df["strict_cap3"])
    s += row("tolerant floor, semantic classes only", "post hoc", "--", df["semantic_only"])
    return s + "\\bottomrule\n\\end{tabular}\n"


def robustness_table(d: dict) -> str:
    rb = d["robustness"]
    s = _head("registered percentile and BCa intervals beside leave-one-out and trimming; post hoc, D062")
    s += ("\\begin{tabular}{lrllllrrl}\n\\toprule\n"
          "H & $\\Delta$EL & percentile 95\\% CI, reading & BCa 95\\% CI, reading & leave-one-out mean & "
          "sign flips, one world out & removed to flip sign & removed to change reading & "
          "price grid by reading \\\\\n\\midrule\n")
    for h in (*HYPS, "H5_companion"):
        c = rb[h]
        s += (f"{esc(h.replace('_companion', ' companion'))} & {tn(c['point'])} & "
              f"{tci(c['percentile'])} {WORD[c['decision_percentile']]} & "
              f"{tci(c['bca'])} {WORD[c['decision_bca']]} & {tci(c['loo_point_range'])} & "
              f"{'yes' if c['loo_sign_change'] else 'no'} & {k_removed(c['trim_flip_sign'])} & "
              f"{k_removed(c['trim_change_decision_against'], c['trim_searched']).replace('> ', '$>$')} & "
              f"{esc(share(c['price_grid_decision_share']))} \\\\\n")
    return s + "\\bottomrule\n\\end{tabular}\n"


def readme_with_block(text: str, block: str) -> str:
    if text.count(BEGIN) != 1 or text.count(END) != 1:
        raise SystemExit("README.md must hold exactly one v22-posthoc generated block")
    a, b = text.index(BEGIN), text.index(END) + len(END)
    return text[:a] + block + text[b:]


def summary_with_section(text: str, d: dict) -> str:
    """`text` up to this script's section, then the section. `text` is the registered
    part, or a whole summary (the section it already has is dropped)."""
    base = text.split(SUMMARY_HEAD)[0]
    return base + "\n".join(summary_lines(d))


def outputs(root: Path = REPO) -> tuple[dict, dict[Path, str]]:
    """The digest and every file this script writes, as text, for the tree at `root`.
    Nothing is written. The summary is built from the artifacts, never from the
    summary on disk, so a missing, short or edited SUMMARY.md cannot survive a build."""
    v22, pt = root / "results" / "v22", root / "paper" / "tables"
    d = digest(root)
    made = {"v22_posthoc_macros.tex": macros(d), "v22_posthoc_date_floor.tex": date_floor_table(d),
            "v22_posthoc_robustness.tex": robustness_table(d)}
    if set(made) != set(TABLES):
        raise SystemExit(f"{SCRIPT}: tables built {sorted(made)} do not match TABLES")
    files: dict[Path, str] = {v22 / "posthoc_digest.json":
                              json.dumps(d, indent=1, sort_keys=True) + "\n"}
    for name, text in made.items():
        files[v22 / "tables" / name] = text
        files[pt / name] = text
    for name in COPY:
        files[pt / name] = (v22 / "tables" / name).read_text()
    registered = _load("build_v22_paper").registered_summary(root)
    if SUMMARY_HEAD in registered:
        raise SystemExit(f"{SCRIPT}: the registered summary already holds this script's section")
    files[v22 / "SUMMARY.md"] = summary_with_section(registered, d)
    readme = root / "README.md"
    files[readme] = readme_with_block(readme.read_text(), readme_block(d))
    return d, files


def main() -> int:
    d, files = outputs(REPO)
    commit(files)        # each file complete next to its target, then one rename each
    print(f"wrote {OUT.relative_to(REPO)}, {len(TABLES) + len(COPY)} tables, SUMMARY.md, "
          f"README block; {len(d['prose_guards'])} prose guards hold")
    return 0


if __name__ == "__main__":
    sys.exit(main())
