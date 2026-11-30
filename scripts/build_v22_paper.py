"""Paper hooks for v2.2 that scripts/build_v22_tables.py does not write.

    uv run python scripts/build_v22_paper.py

Every value is read from a generated artifact under results/v22/ (named in the
first line of each output). Writes into paper/tables/ and paper/figures/:
v22_design, v22_scan_inventory, v22_contrasts, v22_verdicts, v22_frontier,
v22_api_costs, fig6_v22_ladder, fig7_v22_regime_boundary; the post hoc tables
v22_signs, v22_floor_matrix, v22_repl_v21, v22_completeness, v22_cost_detail
(from results/v22/analysis_posthoc.json, scripts/build_v22_posthoc.py); and
copies the builder's remaining v22_*.tex from results/v22/tables/.
"""
from __future__ import annotations

import importlib.util
import json
import shutil
import sys
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/build_v22_paper.py"
V22 = Path("results/v22")
PT = Path("paper/tables")
PF = Path("paper/figures")
COPY = ["v22_primary_grid.tex", "v22_scan_noise.tex", "v22_sensitivity.tex",
        "v22_strict_citation.tex", "v22_subtle.tex", "v22_legacy_new_arms.tex"]


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


T = _load("build_v22_tables")
esc, tt = T.esc, T.tt


def J(p: str | Path) -> dict:
    return json.loads(Path(p).read_text())


def tab(cols, head, body, src, note=""):
    return T.tabular(cols, head, body, src, note).replace(T.SCRIPT, SCRIPT, 1)


def money(x: float, sign: bool = False) -> str:
    if sign:  # math mode, so a negative value gets a real minus sign
        return "$" + f"{x:+,.0f}".replace(",", "{,}") + "$"
    return f"{x:,.0f}"


def ci(c: dict) -> str:
    return f"{money(c['point'], True)} [{money(c['ci95'][0], True)}, {money(c['ci95'][1], True)}]"


# ---------------------------------------------------------------------------
def design(an: dict, reg: dict) -> str:
    prov = J(V22 / "prereg_v3_provenance.json")
    rows = []
    spec = [("v22", "confirmatory pool", "confirmatory", "601--660"),
            ("v22_subtle", "subtle slice", "subtle", "701--730"),
            ("legacy_v2", "legacy locked pool", None, "501--530")]
    for pool, name, sl, seeds in spec:
        pa = an["pools"].get(pool)
        gen = ",".join(pa["provenance"]["gen_version"]).replace("None,", "").replace(",None", "")
        g = reg["guards"].get(pool, {})
        if sl:
            m = J(V22 / f"pool/{sl}/POOL_MANIFEST.json")
            gate = (f"{g['oracle_found_total']['noisy_scan'][0]}/"
                    f"{g['oracle_found_total']['noisy_scan'][1]} "
                    + ("pass" if g["oracle_pass"] else "\\textbf{fail}"))
            inv = "pass" if g["inventory_pass"] else "\\textbf{fail}"
            tess = ",".join(m["tesseract_versions"])
            status = ("registered; guard 6.1 failed, so exploratory" if not g["oracle_pass"]
                      else "registered")
        else:
            gate, inv, tess, status = "--", "--", "--", "exploratory (D049, D051)"
        agent_cells = sorted(k for k in pa["cells"] if "+" in k)
        done = "; ".join(
            f"{tt(k.split('|')[0].split('+')[0].replace('agent_v2_', ''))} {esc(k.split('|')[1])} "
            f"{pa['cells'][k]['n_worlds']}/{pa['cells'][k]['expected_worlds']}"
            for k in agent_cells if pool != "legacy_v2") or "none new"
        rows.append([name, seeds, str(len(T_expected(pool))), esc(gen), tess, gate, inv,
                     done, status])
    head = ["regime", "seeds", "worlds", tt("gen_version"), "Tesseract", "oracle gate",
            "inventory gate", "agent cells with rows (worlds done/planned, $k{=}1$)", "status"]
    rows.append(["\\midrule \\multicolumn{9}{l}{Registration: tag \\texttt{" + esc(prov["tag"])
                 + "} at commit \\texttt{" + prov["commit_sha"][:12] + "}, tagged "
                 + prov["tagger_date"].replace("T", " ").replace("Z", " UTC")
                 + "; local tag, not pushed at tagging.}"])
    note = (f"tag {prov['tag']} -> commit {prov['commit_sha'][:12]}, tagged "
            f"{prov['tagger_date']}; registration sha256 {prov['registration_sha256'][:16]}")
    body = tab("lllllllp{4.6cm}p{3.2cm}", head, rows,
               "results/v22/prereg_v3_provenance.json, results/v22/pool/*/POOL_MANIFEST.json, "
               "results/v22/registered_analysis.json, results/v22/analysis.json", note)
    return body


def T_expected(pool: str) -> set:
    return _load("build_v22_registered").EXPECTED[pool]


def scan_inventory(reg: dict) -> str:
    rows = []
    for sl, pool in (("confirmatory", "v22"), ("subtle", "v22_subtle")):
        inv = J(V22 / f"design/scan_inventory_shape_{sl}.json")
        des = J(next((V22 / "design").glob(f"{sl}_*.json")))
        g = reg["guards"][pool]
        for nz in ("clean", "mild_scan", "noisy_scan"):
            by = inv[nz]["by_scan_defect_count"]
            cnt = "; ".join(f"{k}: {v['mean_visible_scans']:.1f} ($n{{=}}{v['n_worlds']}$)"
                            for k, v in sorted(by.items()))
            types = {json.dumps(w["by_type"], sort_keys=True) for w in inv[nz]["worlds"]}
            mix = "/".join(str(json.loads(next(iter(types)))[t])
                           for t in ("receipt", "danfe", "nfse", "canhoto")) \
                if len(types) == 1 else "varies"
            f, t = g["oracle_found_total"][nz]
            rows.append([sl, esc(nz), cnt, mix, f"{f}/{t}"])
        wpc = des["summary"]["worlds_per_class"]
        rows.append([sl, "design", "worlds per scan class: " + ", ".join(
            f"{tt(c.replace('scan_', ''))} {wpc.get(c, 0)}" for c in T.SCAN_CLASSES),
            "", "pass" if g["oracle_pass"] else "\\textbf{fail}: seeds "
            + ", ".join(map(str, g["oracle_failed_seeds"]))])
    head = ["slice", "noise", "mean scan PNGs by number of scan-class defects (worlds)",
            "receipt/DANFE/NFS-e/canhoto", "oracle found/injected"]
    return tab("llp{7.2cm}ll", head, rows,
               "results/v22/design/scan_inventory_shape_*.json, oracle_gate_*.json, "
               "design files")


VERDICT_WORD = {
    "supported": "supported", "not_resolved": "not resolved",
    "opposite_direction": "interval excludes 0 in the opposite direction",
    "scorer_dependent": "scorer-dependent", "not_run": "not run",
    "not_supported_after_holm": "not supported after Holm",
    "half_tested": "half tested", "not_supported_companion_fails": "companion condition fails"}


def pval(p: float | None) -> str:
    if p is None:
        return "--"
    if p >= 0.001:
        return f"{p:.3f}"
    m, e = f"{p:.0e}".split("e")
    return f"${m}\\times10^{{{int(e)}}}$"


def signs(c: dict) -> str:
    """Worlds where B is cheaper / A is cheaper / tied, and the exact sign test."""
    return (f"{c['n_positive']} / {c['n_negative']} / {c['n_worlds'] - c['n_nonzero']} "
            f"({pval(c['sign_test_p'])})")


def grid_sentence(e: dict) -> str:
    """Count the six enforcement x rework cells by decision, opposite ones named."""
    dec = [v["decision"] for v in e["grid"].values()]
    n_same = sum(d == e["decision_primary"] for d in dec)
    if n_same == len(dec):
        return " The decision is the same in every cell of the enforcement $\\times$ rework grid."
    others = [d for d in dec if d != e["decision_primary"]]
    word = {"supported_direction": "exclude zero with the second arm cheaper",
            "opposite_direction": "exclude zero with the first arm cheaper",
            "effect_detected": "exclude zero", "not_resolved": "include zero"}
    parts = [f"{sum(d == k for d in others)} {word[k]}" for k in word
             if any(d == k for d in others)]
    return (f" The decision holds in {n_same} of {len(dec)} cells of the enforcement "
            f"$\\times$ rework grid (of the other {len(others)}: " + ", ".join(parts)
            + "), so it is a cell claim.")


def world_sentence(c: dict) -> str:
    tied = c["n_worlds"] - c["n_nonzero"]
    s = (f" Per world: the second arm is cheaper in {c['n_positive']}, the first in "
         f"{c['n_negative']}, tied in {tied} (exact sign test $p=$\\,{pval(c['sign_test_p'])}).")
    lead = "second" if c["n_positive"] > c["n_negative"] else "first"
    mean = "second" if c["point"] > 0 else "first"
    if c["n_positive"] != c["n_negative"] and lead != mean:
        s += (f" The mean favours the {mean} arm and the count of worlds favours the {lead}:"
              " a few large worlds carry the mean.")
    return s


def contrasts(an: dict, reg: dict) -> str:
    rows = []
    for h, e in reg["hypotheses"].items():
        c = e["primary"]
        name = (f"{h}: {tt(c['a'])} $-$ {tt(c['b'])}, {esc(c['pool'])} {esc(c['noise'])}"
                + (", scan-class slice" if c["slice"] != "all" else ""))
        if c["status"] != "ok":
            rows.append([name, "not run", "--", "--", "--", "--", f"0/{c['expected_worlds']}",
                         "not run"])
            continue
        s3 = e["by_scorer_mode"]["strict_cap3"]
        hp = f"{e['holm']['perm_p_holm']:.4f}" if "holm" in e else "primary"
        rows.append([name, ci(c), f"[{money(c['ci95_bca'][0], True)}, "
                     f"{money(c['ci95_bca'][1], True)}]" if c.get("ci95_bca") else "--",
                     ci(s3), hp, signs(c), f"{c['n_worlds']}/{c['expected_worlds']}",
                     VERDICT_WORD[e["verdict"]] + "; " + e["evidential_status"]
                     + ("; fragile" if e["fragile"] else "")])
    rows.append([("\\midrule \\multicolumn{7}{l}{\\emph{Post hoc contrasts, confirmatory pool, "
                 "\\texttt{noisy\\_scan} (not registered)}}")])
    pa = an["pools"]["v22"]
    for k, c in pa["contrasts"].items():
        if c["noise"] != "noisy_scan" or c["registered"]:
            continue
        # a registered pair outside its registered cell or slice is post hoc here
        name = f"{tt(c['a'])} $-$ {tt(c['b'])}" + (
            f" ({c['hypothesis']} pair, outside its registered cell or slice)"
            if c.get("hypothesis") else "")
        if c["status"] not in ("ok", "incomplete_reported"):
            rows.append([name, "not run", "--", "--", "--", "--", f"--/{c['expected_worlds']}",
                         "post hoc"])
            continue
        s3 = pa["contrasts_by_scorer_mode"]["strict_cap3"][k]
        rows.append([name, ci(c), f"[{money(c['ci95_bca'][0], True)}, "
                     f"{money(c['ci95_bca'][1], True)}]" if c.get("ci95_bca") else "--",
                     ci(s3), "--", signs(c), f"{c['n_worlds']}/{c['expected_worlds']}",
                     "post hoc"])
    head = ["contrast $A-B$ (positive: $B$ cheaper)", "$\\Delta$EL [95\\% CI], BRL",
            "BCa 95\\%", "under \\texttt{strict\\_cap3}", "Holm $p$",
            "worlds $B$ / $A$ cheaper / tied (sign $p$)", "worlds", "reading"]
    return tab("lrrrrrrl", head, rows,
               "results/v22/registered_analysis.json, results/v22/analysis.json")


RETRY_CAUSE = {"ValidationError": "the model emitted an invalid action",
               "ModuleNotFoundError": ("a missing Python module in the runner environment, "
                                       "before any model call")}


def retry_views(e: dict):
    """(seed, arm, cause, view-without-that-world) for each retried world."""
    rs = e.get("retry_sensitivity")
    for r in (rs or {}).get("retried", []):
        kind = r["failed_attempts"][0]["error_type"]
        yield (r["seed"], r["arm"], RETRY_CAUSE.get(kind, f"a non-provider error ({kind})"),
               rs["without"][str(r["seed"])])


def retry_sentence_tex(e: dict) -> str:
    s = ""
    for seed, arm, cause, v in retry_views(e):
        s += (f" World {seed} of {tt(arm)} is a retry after a failed first attempt ({cause}); "
              f"without it (post hoc): {money(v['point'], True)} "
              f"[{money(v['ci95'][0], True)}, {money(v['ci95'][1], True)}], "
              f"$n={v['n_worlds']}$, "
              + ("same decision." if v["decision"] == e["decision_primary"]
                 else "\\emph{different decision}."))
    return s


def verdicts(reg: dict, h5: dict | None = None) -> str:
    out = [(f"% auto-generated by {SCRIPT} from results/v22/registered_analysis.json — "
           "do not hand-edit"), "\\paragraph{Registered hypotheses, as measured.}",
           ("Each reading below is generated from \\texttt{results/v22/registered\\_analysis.json}. "
           "$\\Delta(A,B)=\\mathrm{EL}(A)-\\mathrm{EL}(B)$ in BRL per world; the interval is the "
           "registered 95\\% percentile paired bootstrap."), "\\begin{itemize}\\itemsep2pt"]
    for h, e in reg["hypotheses"].items():
        c = e["primary"]
        cell = f"{esc(c['pool'])}, {esc(c['noise'])}" + (
            ", scan-class slice" if c["slice"] != "all" else "")
        s = f"\\item \\textbf{{{h}}} ({tt(c['a'])} vs.\\ {tt(c['b'])}; {cell}): "
        if c["status"] != "ok":
            s += ("\\textbf{not run}. No successful episode exists for "
                  + ", ".join(tt(a) for a in c.get("missing_arms", []))
                  + " in this cell, so the hypothesis is untested and no branch is reported.")
            out.append(s)
            continue
        s += (f"\\textbf{{{VERDICT_WORD[e['verdict']]}}}, reported as "
              f"\\textbf{{{e['evidential_status']}}}. $\\Delta=$\\,{money(c['point'], True)} "
              f"[{money(c['ci95'][0], True)}, {money(c['ci95'][1], True)}] over "
              f"{c['n_worlds']} of {c['expected_worlds']} worlds "
              f"(lost: {e['completeness']['lost_a']} for the first arm, "
              f"{e['completeness']['lost_b']} for the second; limit "
              f"{e['completeness']['max_lost_allowed']}).")
        s3 = e["by_scorer_mode"]["strict_cap3"]
        s += (f" Under \\texttt{{strict\\_cap3}}: {money(s3['point'], True)} "
              f"[{money(s3['ci95'][0], True)}, {money(s3['ci95'][1], True)}], "
              + ("same decision" if e["decision_strict_cap3"] == e["decision_primary"]
                 else "\\emph{different decision}") + ".")
        if "holm" in e:
            s += (f" Holm-adjusted permutation $p={e['holm']['perm_p_holm']:.4f}$ "
                  f"(family of {e['holm']['family_size']}, "
                  f"{e['holm']['n_with_data']} with data).")
        if e["fragile"]:
            why = []
            if e["decision_bca"] != e["decision_primary"]:
                why.append(f"the BCa interval [{money(c['ci95_bca'][0], True)}, "
                           f"{money(c['ci95_bca'][1], True)}] gives a different decision")
            if e["loo_sign_change"]:
                why.append("the sign changes when one world is left out")
            s += " Fragile: " + " and ".join(why) + "."
        s += world_sentence(c)
        s += grid_sentence(e)
        x = e.get("excluding_oracle_failed_worlds")
        if x and x["point"] is not None:
            s += (f" Post hoc, without the oracle-failed worlds "
                  f"({', '.join(map(str, x['excluded_seeds']))}): {money(x['point'], True)} "
                  f"[{money(x['ci95'][0], True)}, {money(x['ci95'][1], True)}], $n={x['n_worlds']}$, "
                  + ("same decision." if x["decision"] == e["decision_primary"]
                     else "\\emph{different decision}."))
        comp = e.get("companion")
        if comp:
            cc = comp["contrast"]
            s += (" Companion condition (" + esc(comp["condition"]).replace("<=", "$\\le$") + f" on {esc(cc['pool'])}, "
                  f"{esc(cc['noise'])}): " + (
                      f"{money(cc['point'], True)} [{money(cc['ci95'][0], True)}, "
                      f"{money(cc['ci95'][1], True)}] over {cc['n_worlds']} of "
                      f"{cc['expected_worlds']} worlds, "
                      + ("holds." if comp["holds"] else "\\emph{fails}.")
                      if cc["status"] == "ok" else "not run."))
        s += retry_sentence_tex(e)
        if h == "H5" and h5:
            s += h5_sentence_tex(h5)
        if e["exploratory_reasons"]:
            s += " Why exploratory: " + "; ".join(esc(r) for r in e["exploratory_reasons"]) + "."
        out.append(s)
    out += ["\\end{itemize}", ""]
    return "\n".join(out)


# ---------------------------------------------------------------------------
# H5 by class (results/v22/h5_decomposition.json; docs/DECISIONS.md D058)
# ---------------------------------------------------------------------------
def _n(x: float) -> str:
    return f"{x:+,.0f}"


def _c(c: dict) -> str:
    return f"{_n(c['point'])} [{_n(c['ci95'][0])}, {_n(c['ci95'][1])}]"


def h5_sentence_tex(h5: dict) -> str:
    g, c = h5["groups"], h5["contrasts"]
    sem, wo = h5["semantic_recall"]["b"], c["without_surface_form_class"]
    sur = h5["class_kinds"]["surface_form"][0]
    return (f" By class (registration \\S9.1; Table~\\ref{{tab:v22h5classes}}): {tt(sur)}, "
            "whose rewording is a date format, accounts for "
            f"{money(g['surface_form']['contribution_to_delta_per_world'], True)} of the "
            f"difference and the three semantic classes for "
            f"{money(g['semantic']['contribution_to_delta_per_world'], True)}, with "
            f"{sem[0]} of {sem[1]} semantic defects found by the second arm. Post hoc, "
            f"without that class: {money(wo['point'], True)} [{money(wo['ci95'][0], True)}, "
            f"{money(wo['ci95'][1], True)}], second arm cheaper in {wo['n_b_cheaper']} "
            f"worlds, first in {wo['n_a_cheaper']}, tied in {wo['n_tied']}.")


DATE_FLOOR = V22 / "posthoc_date_floor" / "date_floor_counterfactual.json"


def summary_date_floor(df: dict) -> list[str]:
    """H5 against the post hoc format-tolerant date floor (D065), beside the registered row."""
    def f(c):
        return f"{c['point']:+,.0f} [{c['ci95'][0]:+,.0f}, {c['ci95'][1]:+,.0f}]"

    def counts(c):
        return f"{c['n_b_cheaper']} / {c['n_a_cheaper']} / {c['n_tied']}"
    cell, reg = df["cell"], df["registered_h5_frozen_floor_vs_agent"]
    arm = cell["primary_counterfactual_arm"]
    v = df["variants"][arm]
    dc, cv, gd = v["date_class"], v["contrasts_vs_agent"], v["grid_decisions"]["date_tolerant_floor"]
    orig = df["original_wording_pool_no_regression"]
    tx = df["texture_false_positives"][arm]
    return [
        "", "## H5 against a floor that parses the date format (POST HOC, D065)", "",
        (f"Source: `{DATE_FLOOR.as_posix()}` (`{df['generated_by']}`). Not a registered reading; "
         "H5 as registered is the first row and is unchanged. "
         f"`{arm}` is the frozen `{cell['frozen_floor']}` plus one rule, written outside "
         "`src/` after the registered result and the stamp format were known, that widens "
         f"how a delivery-stamp date is recognised. Cell: {cell['pool']} {cell['noise']}, "
         f"{cell['n_worlds']} worlds, agent `{cell['agent']}`. Delta = EL(floor) - EL(agent); "
         "positive = agent cheaper."), "",
        "| floor | status | date-format defects found | Delta [95% CI] | reading | agent / floor / tied |",
        "|---|---|---|---|---|---|",
        (f"| `{cell['frozen_floor']}` (frozen) | registered H5 | {dc['frozen_floor']['tp']}/"
         f"{dc['frozen_floor']['defects']} | {f(reg)} | {reg['decision'].replace('_', ' ')} | "
         f"{counts(reg)} |"),
        (f"| `{arm}` | post hoc | {dc['date_tolerant_floor']['tp']}/"
         f"{dc['date_tolerant_floor']['defects']} | {f(cv['all_classes'])} | "
         f"{cv['all_classes']['decision'].replace('_', ' ')} | {counts(cv['all_classes'])} |"),
        "",
        (f"- The wider floor raises {dc['date_tolerant_floor']['fp']} false positives of the class "
         f"and {tx['fp_on_benign_canhoto_stamp']} on benign stamps of the new format; on the "
         f"original wording ({orig['pool']} {orig['noise']}) its findings equal the frozen floor's in "
         f"{orig[arm]['worlds_with_identical_findings']} of {orig['n_worlds']} worlds."),
        (f"- Registered price cells against the wider floor: {gd.get('supported_direction', 0)} "
         f"favour the agent, {gd.get('not_resolved', 0)} not resolved, "
         f"{gd.get('opposite_direction', 0)} favour the floor. "
         f"Strict citation reading: {f(v['strict_cap3_vs_agent'])}."),
        (f"- Semantic classes only: {f(cv['semantic_classes_only'])}. Frozen floor minus wider "
         f"floor: {f(v['frozen_floor_minus_date_tolerant_floor'])}."),
        "- Limits, as the artifact states them: " + "; ".join(df["limits"]) + ".", ""]


def summary_h5(h5: dict) -> list[str]:
    cell, g, c = h5["cell"], h5["groups"], h5["contrasts"]
    pc, tx = h5["per_class"], h5["texture"]
    sur = h5["class_kinds"]["surface_form"][0]
    sem_a, sem_b = h5["semantic_recall"]["a"], h5["semantic_recall"]["b"]
    out = ["", "## H5 by defect class (registration s.8, s.9.1, s.9.3; contrasts on slices are post hoc)",
           "",
           (f"Source: `results/v22/h5_decomposition.json`. Cell: `{cell['a']}` (floor) vs "
            f"`{cell['b']}` (agent), {cell['pool']} {cell['noise']}, {cell['n_worlds']} worlds. "
            "BRL per world over all worlds of the slice. \"Share of Delta\" is exposure "
            "recovered by the agent over the floor minus the false-positive cost; the rows "
            "add up to the registered H5 point estimate. Per-class figures on this slice "
            "are descriptive (s.9.4)."), "",
           ("| class | kind | defects | exposure | floor TP | agent TP | floor FP | agent FP | "
            "share of Delta |"), "|---|---|---|---|---|---|---|---|---|"]

    def row(name, v, kind):
        return (f"| {name} | {kind} | {v['defects']} | {v['exposure_per_world']:,.0f} | "
                f"{v['tp_a']}/{v['defects']} | {v['tp_b']}/{v['defects']} | {v['fp_a']} | "
                f"{v['fp_b']} | {_n(v['contribution_to_delta_per_world'])} |")
    out.append(row(f"`{sur}`", pc[sur], "date format (surface form)"))
    for cls in h5["class_kinds"]["semantic"]:
        out.append(row(f"`{cls}`", pc[cls], "semantic"))
    out.append(row("semantic classes, total", g["semantic"], "s.9.1 aggregate"))
    out.append(row(f"{len(g['other']['classes'])} classes that were not reworded", g["other"],
                   "not reworded"))
    out.append(row("all classes (registered H5)", g["all"], ""))
    out += ["",
            (f"- Date-format class `{sur}`: floor {pc[sur]['tp_a']}/{pc[sur]['defects']}, agent "
             f"{pc[sur]['tp_b']}/{pc[sur]['defects']}; it accounts for "
             f"{_n(g['surface_form']['contribution_to_delta_per_world'])} of the "
             f"{_n(g['all']['contribution_to_delta_per_world'])} "
             f"({g['surface_form']['share_of_delta']:.0%} of the registered difference)."),
            (f"- Semantic classes (s.9.1 aggregate): floor {sem_a[0]}/{sem_a[1]}, agent "
             f"{sem_b[0]}/{sem_b[1]}; share {_n(g['semantic']['contribution_to_delta_per_world'])}. "
             f"Classes that were not reworded: share "
             f"{_n(g['other']['contribution_to_delta_per_world'])}."),
            "", "| slice of the H5 contrast | Delta [95% CI] | worlds | agent / floor cheaper / tied | status |",
            "|---|---|---|---|---|"]
    for k, name in (("registered_all_classes", "all classes"),
                    ("surface_form_class_only", f"`{sur}` only"),
                    ("without_surface_form_class", f"all classes but `{sur}`"),
                    ("semantic_classes_only", "the three semantic classes only"),
                    ("other_classes_only", "classes that were not reworded"),
                    ("worlds_with_surface_form_defect", f"worlds with a `{sur}` defect"),
                    ("worlds_without_surface_form_defect", "worlds without one")):
        v = c[k]
        out.append(f"| {name} | {_c(v)} | {v['n_worlds']} | {v['n_b_cheaper']} / "
                   f"{v['n_a_cheaper']} / {v['n_tied']} | {v['status'].replace('_', ' ')} |")
    s = h5["sensitivity_without_surface_form_class"]
    out += ["", f"Without `{sur}`, by registered price cell (post hoc):", ""]
    for key, v in s["price_grid"].items():
        prof, rw = key.split("_r")
        out.append(f"- {prof}, FP R${int(rw):,}: with {_c(v['with'])}; without "
                   f"{_c(v['without'])} ({v['without']['decision'].replace('_', ' ')}).")
    s3 = s["strict_cap3"]
    out.append(f"- strict_cap3 scorer: with {_c(s3['with'])}; without {_c(s3['without'])}.")
    comp = h5["companion_cell_per_class"]
    cs = comp["per_class"][sur]
    out += ["",
            (f"On the companion cell ({comp['pool']} {comp['noise']}, original wording) the same "
             f"class is found {cs['tp_a']}/{cs['defects']} by the floor and "
             f"{cs['tp_b']}/{cs['defects']} by the agent."), "",
            "### False positives on benign texture (s.9.3)", "",
            (f"Texture items in the slice: {tx['items_in_slice']['decoy_receipt']} decoy "
             f"receipts, {tx['items_in_slice']['paraphrased_purchase_danfe']} paraphrased "
             f"purchase DANFEs, {tx['items_in_slice']['benign_narration_suffix']} benign "
             f"narration suffixes, {tx['items_in_slice']['benign_canhoto_stamp']} benign "
             "canhoto stamps. \"Same class\": a false positive of the reworded class the item "
             "imitates, citing the item. \"Any class\": any false positive citing an item. "
             "The definition by cited item is post hoc; the count is the registered one."), "",
            "| arm | noise | worlds | FP, all | on texture, same class | citing texture, any class |",
            "|---|---|---|---|---|---|"]
    for key, v in tx["by_arm_noise"].items():
        arm, nz = key.split("|")
        out.append(f"| `{arm}` | {nz} | {v['worlds']} | {v['fp_total']} | "
                   f"{v['fp_on_texture_matched_class']} | {v['fp_on_texture_any_class']} |")
    return out + [""]


# ---------------------------------------------------------------------------
# post hoc tables, all from results/v22/analysis_posthoc.json
# ---------------------------------------------------------------------------
POST_SRC = "results/v22/analysis_posthoc.json (post hoc; not registered readings)"
REPL_WORD = {"replicated": "same direction, interval excludes 0",
             "reversed": "opposite direction, interval excludes 0",
             "not_resolved_same_sign": "same sign, not resolved",
             "not_resolved_sign_changed": "sign changed, not resolved",
             "regenerated_not_run": "not run on the regenerated pool",
             "legacy_not_run": "not run on the legacy pool"}


def num(x: float | None, sign: bool = False) -> str:
    return "--" if x is None else money(x, sign)


def split(c: dict) -> str:
    return f"{c['n_b_cheaper']} / {c['n_a_cheaper']} / {c['n_tied']}"


def signs_table(post: dict) -> str:
    rows = []
    for h, c in post["registered_per_world"].items():
        name = f"{h}: {tt(c['a'])} $-$ {tt(c['b'])}" + (
            ", scan-class slice" if c["slice"] != "all" else "")
        if c["status"] != "ok":
            rows.append([name, "not run"] + ["--"] * 7)
            continue
        k, m = c["counts_shared_worlds"], c["missing_worlds"]
        bound = ("--" if m["point_upper_bound_all_planned"] is None
                 and m["point_lower_bound_all_planned"] is None else
                 (f"$\\le${money(m['point_upper_bound_all_planned'], True)}"
                  if m["point_upper_bound_all_planned"] is not None else
                  f"$\\ge${money(m['point_lower_bound_all_planned'], True)}"))
        rows.append([name, ci(c), f"{split(c)} of {c['n_worlds']}", pval(c["sign_test_p"]),
                     money(c["median_delta"], True), num(c["mean_without_top3_abs"], True),
                     f"{k['tp_a']:.0f}/{k['fp_a']:.0f} vs.\\ {k['tp_b']:.0f}/{k['fp_b']:.0f}",
                     num(c["breakeven_fp_rework_brl"]), bound])
    head = ["contrast $A-B$", "$\\Delta$EL [95\\% CI], BRL", "worlds $B$ / $A$ cheaper / tied",
            "sign $p$", "median $\\Delta$", "mean w/o 3 largest", "TP/FP: $A$ vs.\\ $B$",
            "break-even FP price", "mean if lost worlds were run"]
    return tab("lrrrrrrrr", head, rows, POST_SRC,
               "break-even: FP rework price at which the mean is zero; last column is a bound "
               "from the arm that ran (a loss is never negative), not an estimate")


def floor_matrix(post: dict, pool: str = "v22", noise: str = "noisy_scan") -> str:
    cells = {k: v for k, v in post["floor_vs_agent"].items()
             if v["pool"] == pool and v["noise"] == noise}
    agents = [v["agent"] for v in cells.values()]
    lad = post["ladder"].get(f"{pool}|{noise}", {"arms": {}})
    floors = [f for f in lad["arms"] if "+" not in f]
    rows = []
    for f in sorted(floors, key=lambda x: -lad["arms"][x]["mean_el"]):
        row = [tt(f), money(lad["arms"][f]["mean_el"])]
        for v in cells.values():
            c = v["by_floor"].get(f)
            if not c or c["status"] != "ok":
                row.append("not run")
                continue
            txt = f"{ci(c)}; {split(c)}"
            row.append(f"\\textbf{{{txt}}}" if c["excludes_zero"] else txt)
        rows.append(row)
    if not cells:
        rows = [[f"\\multicolumn{{2}}{{l}}{{no agent rows in {esc(pool)} {esc(noise)} — not run}}"]]
    head = ["floor (most expensive first)", "floor mean EL, all worlds"] + [
        f"floor $-$ {tt(a)}" for a in agents]
    return tab("lr" + "r" * len(agents), head, rows, POST_SRC,
               f"pool {pool}, {noise}; cell: Delta EL [95% CI]; worlds agent cheaper / floor "
               "cheaper / tied; bold: interval excludes 0; positive: agent cheaper")


def replication_table(post: dict) -> str:
    rows = []
    for e in post["replication_v21"].values():
        old, new = e["legacy_recomputed"], e["regenerated"]
        if old["status"] != "ok" and new["status"] != "ok":
            continue
        name = (f"{tt(e['a'])} $-$ {tt(e['b'])}, {esc(e['noise'])}"
                + (", scan-class slice" if e["slice"] != "all" else ""))
        diff = e.get("regenerated_minus_legacy")

        def half(c):
            return ([ci(c), f"{split(c)} of {c['n_worlds']}/{c['expected_worlds']}"]
                    if c["status"] == "ok" else ["not run", "--"])
        rows.append([name] + half(old) + half(new)
                    + [ci(diff) if diff else "--", REPL_WORD[e["status"]]])
    head = ["contrast $A-B$", "legacy pool (gen 2.0), $\\Delta$EL [95\\% CI]",
            "$B$ / $A$ cheaper / tied", "regenerated pool (gen 2.2), $\\Delta$EL [95\\% CI]",
            "$B$ / $A$ cheaper / tied", "regenerated $-$ legacy [95\\% CI]", "reading"]
    return tab("p{5.4cm}rrrrrp{3cm}", head, rows, POST_SRC,
               "pools have different worlds: last interval is a two-sample bootstrap")


def completeness_table(post: dict) -> str:
    comp = post["completeness"]
    rows = []
    for c in comp["cells"].values():
        if c["complete"] and "+" not in c["arm"]:
            continue
        why = ", ".join(f"{n} {esc(k)}" for k, n in c["missing_by_reason"].items()) or "--"
        seeds = ", ".join(map(str, c["missing_seeds"])) if len(c["missing_seeds"]) <= 8 \
            else f"{len(c['missing_seeds'])} worlds"
        rows.append([esc(c["pool"]), tt(c["arm"]), esc(c["noise"]),
                     f"{c['n_worlds']}/{c['expected_worlds']}", str(c["n_episodes"]), why,
                     seeds or "--"])
    for h, r in comp["registered_cells"].items():
        for c in r["cells"]:
            if c["n_worlds"] == 0:
                rows.append([esc(c["pool"]), tt(c["arm"]), esc(c["noise"]),
                             f"0/{c['expected_worlds']}", "0", f"not started ({h} cell)", "all"])
    for k, v in comp.get("vlm_transcript_cells", {}).items():
        if not v["complete"]:
            pool, nz = k.split("|")
            rows.append([esc(pool), "VLM transcripts for " + tt("ocr_rules*_vlm"), esc(nz),
                         f"{v['n_transcripts_ok']}/{v['n_scans']} scans", "0",
                         "cache incomplete, arm not scored", "--"])
    head = ["pool", "arm", "noise", "worlds done/planned", "episodes", "missing because",
            "missing seeds"]
    return tab("lllrrlp{4.5cm}", head, rows, POST_SRC,
               "agent cells and every incomplete cell; complete floor cells omitted")


def cost_detail(post: dict) -> str:
    rows = []
    for e in post["cost"]["agents"].values():
        if e["pool"] == "legacy_v2" or e["usd_per_world"] is None:
            continue
        af = e.get("against_floors", {})
        for f in (T.FLOOR, T.DESKEW_FLOOR, T.VLM_FLOOR):
            v = af.get(f)
            rows.append([esc(e["pool"]), tt(e["arm"]), esc(e["noise"]),
                         f"{e['n_worlds']}", f"{e['usd_per_world']:.3f}",
                         (f"{e['prompt_tokens_per_episode'] / 1e3:.0f}k / "
                         f"{e['completion_tokens_per_episode'] / 1e3:.0f}k"),
                         f"{e['requests_per_episode']:.1f} / {e['tool_calls_per_episode']:.1f}",
                         num(e["wall_s_per_episode"]), tt(f)]
                        + ([(f"{v['extra_true_positives']:+.0f} / "
                            f"{v['extra_false_positives']:+.0f}"),
                            money(v["delta_el_brl_per_world"], True)] if v else ["--", "--"]))
    for k, t in post["cost"]["transcription"].items():
        pool, nz = k.split("|")
        rows.append([esc(pool), "VLM transcription" + ("" if t["complete"] else " (incomplete)"),
                     esc(nz), "--", f"{t['usd_per_world']:.3f}" if t["usd_per_world"] else "--",
                     (f"{(t['prompt_tokens'] or 0) / 1e6:.2f}M / "
                     f"{(t['completion_tokens'] or 0) / 1e6:.2f}M total"),
                     f"{t['billed_requests']} requests total", "--", "--", "--", "--"])
    head = ["pool", "arm", "noise", "worlds", "USD/world", "tokens in / out per episode",
            "requests / tool calls per episode", "wall s/episode", "against floor",
            "extra TP / FP", "$\\Delta$EL BRL/world (positive: agent cheaper)"]
    return tab("lllrrrrrlrr", head, rows, POST_SRC,
               "measured tokens x list price; subscription key, not an invoice")


def summary_posthoc(post: dict) -> list[str]:
    out = ["", "## Per-world picture of the registered contrasts (post hoc)", "",
           ("Source: `results/v22/analysis_posthoc.json`. B cheaper / A cheaper / tied counts "
           "worlds; the break-even is the FP rework price at which the mean is zero."), "",
           ("| H | Delta | B / A / tied | sign p | median | mean w/o 3 largest | TP/FP A | "
           "TP/FP B | break-even FP price | bound if lost worlds were run |"),
           "|---|---|---|---|---|---|---|---|---|---|"]
    for h, c in post["registered_per_world"].items():
        if c["status"] != "ok":
            out.append(f"| {h} | not run | | | | | | | | |")
            continue
        k, m = c["counts_shared_worlds"], c["missing_worlds"]
        ub, lb = m["point_upper_bound_all_planned"], m["point_lower_bound_all_planned"]
        bound = f"<= {ub:+,.0f}" if ub is not None else f">= {lb:+,.0f}" if lb is not None \
            else "-"
        be = c["breakeven_fp_rework_brl"]
        tw = c["mean_without_top3_abs"]
        out.append(f"| {h} | {c['point']:+,.0f} | {c['n_b_cheaper']} / {c['n_a_cheaper']} / "
                   f"{c['n_tied']} | {c['sign_test_p']:.2g} | {c['median_delta']:+,.0f} | "
                   f"{'-' if tw is None else f'{tw:+,.0f}'} | {k['tp_a']:.0f}/{k['fp_a']:.0f} | "
                   f"{k['tp_b']:.0f}/{k['fp_b']:.0f} | "
                   f"{'-' if be is None else f'R${be:,.0f}'} | {bound} |")
    out += ["", "## Each agent against every floor, confirmatory pool, `noisy_scan` (post hoc)",
            "", ("Delta = EL(floor) - EL(agent); positive = agent cheaper. Counts are worlds "
            "agent cheaper / floor cheaper / tied."), "",
            "| agent | floor | Delta [95% CI] | worlds | agent / floor / tied |",
            "|---|---|---|---|---|"]
    for v in post["floor_vs_agent"].values():
        if v["pool"] != "v22" or v["noise"] != "noisy_scan":
            continue
        for f, c in v["by_floor"].items():
            if c["status"] == "ok":
                out.append(f"| `{v['agent']}` | `{f}` | {c['point']:+,.0f} [{c['ci95'][0]:+,.0f}, "
                           f"{c['ci95'][1]:+,.0f}] | {c['n_worlds']} | {split(c)} |")
    out += ["", "## v2.1 contrasts on the regenerated pool (post hoc)", "",
            ("| contrast | noise | legacy pool | regenerated pool | worlds | B / A / tied | "
            "regenerated - legacy | reading |"), "|---|---|---|---|---|---|---|---|"]
    for e in post["replication_v21"].values():
        old, new = e["legacy_recomputed"], e["regenerated"]
        if new["status"] != "ok" or old["status"] != "ok":
            continue
        d = e["regenerated_minus_legacy"]

        def f3(c):
            return f"{c['point']:+,.0f} [{c['ci95'][0]:+,.0f}, {c['ci95'][1]:+,.0f}]"
        out.append(f"| `{e['a']}` - `{e['b']}`{' (scan slice)' if e['slice'] != 'all' else ''} "
                   f"| {e['noise']} | {f3(old)} | {f3(new)} | {new['n_worlds']}/"
                   f"{new['expected_worlds']} | {split(new)} | {f3(d)} | "
                   f"{REPL_WORD[e['status']]} |")
    return out + [""]


def frontier() -> tuple[str, dict]:
    p = V22 / "episodes_frontier.jsonl"
    rows = [json.loads(x) for x in p.read_text().splitlines() if x.strip()]
    man = J(str(p) + ".manifest.json")
    body, summary = [], {}
    arms = sorted({r["arm"] for r in rows})
    for arm in arms:
        sel = [r for r in rows if r["arm"] == arm]
        wm = T.B.world_means(sel, "neutral", Decimal(250))
        for key, sm in sorted(wm.items()):
            nz = key.split("|")[1]
            fp = sum(T.B._score_row(r, "neutral", Decimal(250))[1]["fp"] for r in sel
                     if r["noise"] == nz)
            mean = float(sum(sm.values()) / len(sm))
            summary[key] = {"n_worlds": len(sm), "planned_worlds": 30, "mean_loss": mean,
                            "fp_per_episode": fp / len(sel),
                            "prompt_tokens": sum(int(r.get("prompt_tokens") or 0) for r in sel),
                            "completion_tokens": sum(int(r.get("completion_tokens") or 0)
                                                     for r in sel),
                            "unresolved_error_cells": len(man["unresolved_errors"])}
            body.append([tt(arm), esc(nz), f"{len(sm)}/30", money(mean),
                         f"{fp / len(sel):.2f}",
                         "incomplete: below the lane's own 27-world rule, no reading drawn"])
    body.append([tt("agent_v2_sql+deepseek"), "noisy\\_scan", "0/30", "not run", "--",
                 "not run: no SQL-minus-ledger contrast, H2 of prereg-v2 untested"])
    body.append(["closed-lab frontier models", "--", "0", "not run", "--",
                 "not run: no credential (results/v22/frontier\\_shards/STATUS.md)"])
    head = ["arm", "noise", "worlds", "mean EL (BRL)", "FP/episode", "status"]
    return tab("lllrrp{6cm}", head, body,
               "results/v22/episodes_frontier.jsonl (exploratory lane, not registered)"), summary


def costs(an: dict, fr: dict) -> tuple[str, dict]:
    body, total = [], 0.0
    out: dict = {"agents": {}, "vlm_ocr": {}, "frontier": fr}
    for pool, pa in an["pools"].items():
        if pool == "legacy_v2":
            continue  # legacy agent costs are in results/v2/analysis.json (Table v2 costs)
        for key, c in pa["api_costs"].items():
            if "+" not in key or "total_cost_usd" not in c:
                continue
            arm, nz = key.split("|")
            total += c["total_cost_usd"]
            out["agents"][f"{pool}|{key}"] = c
            body.append([esc(pool), tt(arm), esc(nz), f"{c['usage_rows']}",
                         f"{c['prompt_tokens'] / 1e6:.2f}", f"{c['completion_tokens'] / 1e6:.2f}",
                         f"{c['total_cost_usd']:.2f}", f"{c['mean_cost_per_world_usd']:.3f}"])
    up = V22 / "vlm_ocr_shards/USAGE_REPORT.json"
    u = J(up)
    tagmap = {"confirmatory": "v22", "subtle": "v22_subtle", "legacy_v21": "legacy_v2"}
    for key, c in sorted(u["cells"].items()):
        tag, nz = key.split("|")
        total += c["list_price_cost_usd"]
        out["vlm_ocr"][key] = {k: c[k] for k in ("billed_requests", "prompt_tokens",
                                                 "completion_tokens", "list_price_cost_usd",
                                                 "complete", "transport_error_rows")}
        nw = c["cache"].get("n_worlds") if c["complete"] else None
        body.append([esc(tagmap[tag]), "VLM transcription (" + tt("ocr_rules*_vlm") + ")"
                     + ("" if c["complete"] else ", cache incomplete, arm not scored"),
                     esc(nz), f"{c['billed_requests']}", f"{c['prompt_tokens'] / 1e6:.2f}",
                     f"{c['completion_tokens'] / 1e6:.2f}", f"{c['list_price_cost_usd']:.2f}",
                     f"{c['list_price_cost_usd'] / nw:.3f}" if nw else "--"])
    for key, c in fr.items():
        arm, nz = key.split("|")
        body.append(["v22", tt(arm), esc(nz), f"{c['n_worlds']}",
                     f"{c['prompt_tokens'] / 1e6:.2f}", f"{c['completion_tokens'] / 1e6:.2f}",
                     "no list price", "--"])
    body.append(["\\midrule \\multicolumn{6}{l}{total at list price, priced rows only}",
                 f"{total:.2f}", ""])
    out["total_list_price_usd_priced_rows"] = round(total, 4)
    out["price_usd_per_1m_in_out_glm_flash"] = list(T.B.TOKEN_PRICES["glm-flash"])
    head = ["pool", "arm", "noise", "billed rows", "in (M tok)", "out (M tok)", "USD", "USD/world"]
    note = ("measured tokens x list price (glm-flash "
            f"{T.B.TOKEN_PRICES['glm-flash'][0]}/{T.B.TOKEN_PRICES['glm-flash'][1]} USD per 1M "
            "in/out); subscription key, so this is not an invoice; quota-error rows carry no usage")
    return tab("lp{5.2cm}lrrrrr", head, body,
               f"results/v22/analysis.json (api_costs), {up.as_posix()}, "
               "results/v22/episodes_frontier.jsonl", note), out


# ---------------------------------------------------------------------------
def figures(an: dict, reg: dict) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 8, "pdf.fonttype": 42, "svg.hashsalt": "malha"})
    meta = {"Creator": SCRIPT, "CreationDate": None, "ModDate": None, "Producer": None}

    # fig6: ladder, one panel per pool, noisy_scan
    rungs = ["file_as_is", "malha_rules", "malha_rules_book4", "agent_v2_fixed+glm-flash",
             "agent_v2_vlm+glm-flash", "ocr_rules_book4", "agent_v2_vlm_book4+glm-flash",
             "ocr_rules_book4_deskew", "ocr_rules_book4_vlm"]
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.0), sharey=True)
    for ax, (pool, title) in zip(axes, (("v22", "regenerated pool (gen 2.2, seeds 601-660)"),
                                        ("legacy_v2", "legacy pool (gen 2.0, exploratory)")),
                                 strict=True):
        pa = an["pools"][pool]
        g = pa["grid"][T.PRIMARY_KEY]
        for i, arm in enumerate(rungs):
            e = g.get(f"{arm}|noisy_scan")
            y = len(rungs) - 1 - i
            if not e:
                ax.text(50, y, "not run", va="center", color="0.4")
                continue
            c = pa["cells"][f"{arm}|noisy_scan"]
            col = "tab:orange" if "+" in arm else "tab:blue"
            lo, hi = e["ci95"] if e.get("ci95") else (e["mean_loss"], e["mean_loss"])
            ax.errorbar(e["mean_loss"], y, xerr=[[e["mean_loss"] - lo], [hi - e["mean_loss"]]],
                        fmt="o", color=col, capsize=2, ms=4,
                        mfc=col if c["complete"] else "white")
            ax.text(hi, y + 0.12, f" {e['mean_loss']:,.0f} (n={c['n_worlds']})", va="bottom",
                    fontsize=6)
        ax.set_yticks(range(len(rungs)))
        ax.set_yticklabels(list(reversed(rungs)), fontsize=6.5)
        ax.set_title(title, fontsize=8)
        ax.set_xlabel("mean expected loss per world, BRL (noisy_scan)")
        ax.grid(axis="x", lw=0.3)
    fig.text(0.01, 0.01, "bars: 95% bootstrap CI of the arm mean; hollow marker: cell missing "
             "worlds; orange: agent arm", fontsize=6)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(PF / "fig6_v22_ladder.pdf", metadata=meta)
    plt.close(fig)

    # fig7: strong floor minus agent arm, by regime
    F = T.FLOOR
    cells = [("legacy_v2", "clean"), ("legacy_v2", "noisy_scan"), ("v22", "clean"),
             ("v22", "noisy_scan"), ("v22_subtle", "clean"), ("v22_subtle", "noisy_scan")]
    agents = [T.FIXED, T.VLM, T.HYBRID]
    fig, ax = plt.subplots(figsize=(7.2, 3.2))
    yt, yl, y = [], [], 0
    for pool, nz in cells:
        for arm in agents:
            c = an["pools"][pool]["contrasts"].get(f"{F}_minus_{arm}|{nz}")
            lab = f"{pool} {nz}: {arm.split('+')[0].replace('agent_v2_', '')}"
            yt.append(y)
            yl.append(lab)
            if not c or c["status"] not in ("ok", "incomplete_reported"):
                ax.text(0, y, "  not run", va="center", color="0.4", fontsize=6)
            else:
                full = c["status"] == "ok"
                ax.errorbar(c["point"], y, xerr=[[c["point"] - c["ci95"][0]],
                                                 [c["ci95"][1] - c["point"]]],
                            fmt="s", ms=3.5, capsize=2,
                            color="tab:green" if c["point"] > 0 else "tab:red",
                            mfc=None if full else "white")
                ax.text(c["ci95"][1], y, f"  {c['point']:+,.0f} (n={c['n_worlds']})",
                        va="center", fontsize=6)
            y -= 1
        y -= 0.5
    ax.axvline(0, color="k", lw=0.6)
    ax.set_yticks(yt)
    ax.set_yticklabels(yl, fontsize=6)
    ax.set_xlabel("EL(ocr_rules_book4) - EL(agent), BRL per world; positive = agent cheaper; "
                  "95% paired bootstrap")
    ax.grid(axis="x", lw=0.3)
    fig.tight_layout()
    fig.savefig(PF / "fig7_v22_regime_boundary.pdf", metadata=meta)
    plt.close(fig)


def summary_md(an: dict, reg: dict, post: dict | None = None,
               h5: dict | None = None, date_floor: dict | None = None) -> str:
    if date_floor is None and h5 and (REPO / DATE_FLOOR).exists():
        date_floor = J(REPO / DATE_FLOOR)       # committed post hoc artifact (D065)
    out = ["# v2.2 results summary (generated)", "",
           (f"Generated by `{SCRIPT}` from `results/v22/registered_analysis.json` and "
           "`results/v22/analysis.json`. Do not hand-edit; rerun `scripts/rebuild_v22.sh`."), "",
           ("Delta(A, B) = EL(A) - EL(B), BRL per world, neutral profile, FP rework R$250; "
           "95% percentile paired bootstrap over worlds."), "",
           "| H | A | B | cell | Delta [95% CI] | worlds | verdict | status | why exploratory |",
           "|---|---|---|---|---|---|---|---|---|"]
    for h, e in reg["hypotheses"].items():
        c = e["primary"]
        cell = f"{c['pool']} {c['noise']}" + (" scan slice" if c["slice"] != "all" else "")
        d = (f"{c['point']:+,.0f} [{c['ci95'][0]:+,.0f}, {c['ci95'][1]:+,.0f}]"
             if c["status"] == "ok" else "not run")
        n = f"{c.get('n_worlds', 0)}/{c['expected_worlds']}"
        out.append(f"| {h} | `{c['a']}` | `{c['b']}` | {cell} | {d} | {n} | "
                   f"{VERDICT_WORD[e['verdict']]}{' (fragile)' if e['fragile'] else ''} | "
                   f"{e['evidential_status']} | {'; '.join(e['exploratory_reasons'])} |")
    out += ["", "## Mean expected loss per world, confirmatory pool, `noisy_scan`", "",
            "| arm | mean EL (BRL) | worlds |", "|---|---|---|"]
    pa = an["pools"]["v22"]
    for arm in T.pool_arm_order(pa):
        e = pa["grid"][T.PRIMARY_KEY].get(f"{arm}|noisy_scan")
        out.append(f"| `{arm}` | {e['mean_loss']:,.0f} | {e['n_worlds']}/"
                   f"{pa['cells'][arm + '|noisy_scan']['expected_worlds']} |" if e
                   else f"| `{arm}` | not run | 0 |")
    g = reg["guards"]
    out += ["", "## Guards", ""]
    for pool, gs in g.items():
        f, t = gs["oracle_found_total"]["noisy_scan"]
        out.append(f"- `{pool}`: oracle gate {'pass' if gs['oracle_pass'] else 'FAIL'} "
                   f"({f}/{t} injected defects recovered; failed seeds "
                   f"{gs['oracle_failed_seeds'] or 'none'}); inventory gate "
                   f"{'pass' if gs['inventory_pass'] else 'FAIL'}.")
    out += ["", "## Completeness and retries", ""]
    for h, e in reg["hypotheses"].items():
        c, k = e["primary"], e["completeness"]
        if c["status"] != "ok":
            out.append(f"- {h}: not run (no episode for "
                       f"{', '.join('`' + a + '`' for a in c.get('missing_arms', []))}).")
            continue
        line = (f"- {h}: {c['n_worlds']}/{c['expected_worlds']} worlds; lost {k['lost_a']} / "
                f"{k['lost_b']} (limit {k['max_lost_allowed']}), "
                f"{'within' if k['within_limit'] else 'over'} the registered limit.")
        comp = e.get("companion")
        if comp:
            cc = comp["contrast"]
            line += (" Companion cell " + (
                f"{cc['pool']} {cc['noise']}: {cc['point']:+,.0f} "
                f"[{cc['ci95'][0]:+,.0f}, {cc['ci95'][1]:+,.0f}], "
                f"{cc['n_worlds']}/{cc['expected_worlds']} worlds; condition "
                f"\"{comp['condition']}\" {'holds' if comp['holds'] else 'fails'}."
                if cc["status"] == "ok" else "not run."))
        out.append(line)
    any_retry = False
    for h, e in reg["hypotheses"].items():
        for seed, arm, cause, v in retry_views(e):
            any_retry = True
            c = e["primary"]
            out.append(
                f"- {h}, world {seed}, `{arm}`: retry after a failed first attempt ({cause}). "
                f"With the world: {c['point']:+,.0f} [{c['ci95'][0]:+,.0f}, "
                f"{c['ci95'][1]:+,.0f}], n={c['n_worlds']}. Without it (post hoc): "
                f"{v['point']:+,.0f} [{v['ci95'][0]:+,.0f}, {v['ci95'][1]:+,.0f}], "
                f"n={v['n_worlds']}; "
                + ("same decision." if v["decision"] == e["decision_primary"]
                   else "DIFFERENT decision."))
    if not any_retry:
        out.append("- No registered contrast contains a world retried after a non-provider "
                   "error.")
    out += ["", ("Retry rule: `docs/DECISIONS.md` D054 (seed 621) and D057. A complete cell "
            "does not lift the exploratory status; that comes from the failed oracle guard."),
            ""]
    return "\n".join(out + (summary_posthoc(post) if post else [])
                     + (summary_h5(h5) if h5 else [])
                     + (summary_date_floor(date_floor) if date_floor else []))


def main() -> int:
    an = J(V22 / "analysis.json")
    reg = J(V22 / "registered_analysis.json")
    post = J(V22 / "analysis_posthoc.json")
    h5 = J(V22 / "h5_decomposition.json")
    PT.mkdir(parents=True, exist_ok=True)
    fr_tex, fr = frontier()
    cost_tex, cost = costs(an, fr)
    files = {"v22_design.tex": design(an, reg), "v22_scan_inventory.tex": scan_inventory(reg),
             "v22_contrasts.tex": contrasts(an, reg), "v22_verdicts.tex": verdicts(reg, h5),
             "v22_frontier.tex": fr_tex, "v22_api_costs.tex": cost_tex,
             "v22_signs.tex": signs_table(post), "v22_floor_matrix.tex": floor_matrix(post),
             "v22_floor_matrix_subtle.tex": floor_matrix(post, "v22_subtle", "clean"),
             "v22_repl_v21.tex": replication_table(post),
             "v22_completeness.tex": completeness_table(post),
             "v22_cost_detail.tex": cost_detail(post)}
    for name, text in files.items():
        (PT / name).write_text(text)
        (V22 / "tables" / name).write_text(text)
    for name in COPY:
        shutil.copyfile(V22 / "tables" / name, PT / name)
    (V22 / "cost_summary.json").write_text(json.dumps(cost, indent=1, sort_keys=True) + "\n")
    (V22 / "SUMMARY.md").write_text(summary_md(an, reg, post, h5))
    figures(an, reg)
    print(f"wrote {len(files) + len(COPY)} tables, 2 figures, results/v22/cost_summary.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
