"""POST HOC: what a rule that opens no scan earns on the delivery-cutoff class.

    uv run python scripts/posthoc_positional_guess.py            # write the artifact
    uv run python scripts/posthoc_positional_guess.py --check    # fail if stale

Why this exists (docs/DECISIONS.md D086). The paper's limitations named a
positional prior and left it untested: in the regenerated worlds the
`scan_cutoff_delivery` defect always sits on one of the later delivery slips by
document number. The prior comes from the scan plan
(src/malha/forge/generator.py::plan_scans): four delivery slips per world, two of
them drawn from December sales, and the injector picks a December slip. A
reviewer's question is therefore open: how much of a priced result on this class
can be had without reading anything, and did any measured arm behave that way.

The rule here reads one thing: the list of scan file names of a world
(results/v22/merged/SCAN_INVENTORY.json, i.e. docs/scans/*.png). It sorts the
delivery slips (`*-CANH`) by name and raises a `scan_cutoff_delivery` finding on
the last one (`last1`) or the last two (`last2`). It opens no scan, no OCR text,
no filing and no ledger, and it does the same thing in every world.

What it is NOT. It is not a registered arm, not a proposal for an auditor, and
not a floor frozen before the pools were seen: it was written after the prior
was found by inspecting the pools, and both variants were looked at before this
file was committed. The counterfactual arm `<floor>+last<k>` is the committed
findings of a frozen floor plus the guesses that floor did not already raise.
Scoring goes through `build_v2_tables._score_row` and
`build_v22_tables.paired_stats` (the registered scoring path), from committed
rows only; no world is read, so any clone can rebuild every number.

No number is typed here.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/posthoc_positional_guess.py"
SCHEMA = "malha-v22-posthoc-positional-guess-1"
V22 = REPO / "results" / "v22"
OUT_DIR = V22 / "posthoc_positional"
OUT = OUT_DIR / "positional_guess.json"
SUMMARY = OUT_DIR / "SUMMARY.md"
PT = REPO / "paper" / "tables"
TABLE = PT / "v22_posthoc_positional.tex"
MACROS = PT / "v22_positional_macros.tex"
EPISODES = V22 / "episodes_v22.jsonl"
REGISTERED = V22 / "registered_analysis.json"
INVENTORY = V22 / "merged" / "SCAN_INVENTORY.json"
DATE_FLOOR = V22 / "posthoc_date_floor" / "date_floor_counterfactual.json"
ZERO = Decimal(0)

CLASS = "scan_cutoff_delivery"
SLIP_SUFFIX = "-CANH"
VARIANTS = {"last1": 1, "last2": 2}
STRONG = "ocr_rules_book4"            # reads the stamp where its pattern parses it
NO_SCAN = "malha_rules_book4"         # same rules, never reads a scan
BASES = [STRONG, NO_SCAN]


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------------------------
# the rule: file names in, findings out
# ---------------------------------------------------------------------------
def slips(scan_ids: list[str]) -> list[str]:
    """Delivery slips of one world, in file-name order."""
    return sorted(s for s in scan_ids if s.endswith(SLIP_SUFFIX))


def num_doc(scan_id: str) -> str:
    return scan_id.removesuffix(SLIP_SUFFIX).split("-")[-1]


def positional_guess(scan_ids: list[str], k: int) -> list[dict]:
    """`scan_cutoff_delivery` on the last `k` delivery slips by file name.

    The argument is the world's scan file names and nothing else. The citations
    are the two anchors any finding of this class names (the filed C100 row and
    the slip image), so the strict citation reading accepts a hit as well."""
    out = []
    for sid in slips(scan_ids)[-k:]:
        key = num_doc(sid)
        out.append({"defect_class": CLASS, "claim": None, "confidence": None,
                    "citations": [{"file": "efd_contrib.txt", "record": "C100", "key": key},
                                  {"file": f"docs/scans/{sid}.png", "record": "OCR",
                                   "key": key}],
                    "detail": f"posthoc positional guess: slip {sid} not opened"})
    return out


def merge(frozen_findings: list[dict], extra: list[dict]) -> list[dict]:
    """Frozen findings first, then the guesses the frozen floor did not already
    raise (same key as scripts/posthoc_date_floor.py: class + cited key)."""
    out = list(frozen_findings)
    for f in extra:
        keys = {c["key"] for c in f["citations"]}
        if not any(g["defect_class"] == f["defect_class"]
                   and any(c.get("key") in keys for c in g.get("citations", []))
                   for g in out):
            out.append(f)
    return out


def load_inventory(path: Path = INVENTORY) -> dict[str, dict[str, list[str]]]:
    """pool -> seed -> scan ids. The inventory is stored per scan-noise cell; the
    file names of a world do not depend on the noise, which is asserted."""
    cells = json.loads(path.read_text())["cells"]
    out: dict[str, dict[str, list[str]]] = {}
    for key, worlds in sorted(cells.items()):
        pool = key.split("|")[0]
        if pool in out:
            assert out[pool] == worlds, f"scan inventory differs across noise cells: {pool}"
        out[pool] = worlds
    return out


# ---------------------------------------------------------------------------
# analysis
# ---------------------------------------------------------------------------
def _slim(c: dict) -> dict:
    return {k: c[k] for k in ("point", "ci95", "ci95_bca", "n_worlds", "n_b_cheaper",
                              "n_a_cheaper", "n_tied", "sign_test_p", "excludes_zero",
                              "mean_a", "mean_b")}


def _mean(wm: dict[int, Decimal]) -> Decimal:
    return sum(wm.values(), ZERO) / len(wm)


def analyse(episodes: Path = EPISODES, registered: Path = REGISTERED,
            inventory: Path = INVENTORY, date_floor: Path = DATE_FLOOR) -> dict:
    H = _load("build_v22_h5")
    R, T, B = H.R, H.T, H.B
    by_pool = R.load_pool_rows(episodes)
    inv = load_inventory(inventory)
    reg = json.loads(registered.read_text())
    h5 = reg["hypotheses"]["H5"]["primary"]
    agent_h5 = h5["b"]
    assert h5["a"] == STRONG and h5["pool"] == "v22_subtle" and h5["noise"] == "clean"

    def cell(rows, arm, noise):
        return sorted((r for r in rows if r["arm"] == arm and r["noise"] == noise),
                      key=lambda r: r["seed"])

    def with_guesses(pool: str, noise: str) -> list[dict]:
        rows = [r for r in by_pool[pool] if r["noise"] == noise]
        new = []
        for base in BASES:
            for name, k in VARIANTS.items():
                for r in cell(rows, base, noise):
                    g = positional_guess(inv[pool][str(r["seed"])], k)
                    f = merge(r["findings"], g)
                    new.append({**r, "arm": f"{base}+{name}", "findings": f,
                                "n_added_findings": len(f) - len(r["findings"])})
        return rows + new

    def con(rows, a, b, noise, **kw):
        c = H.sliced_contrast(rows, a, b, noise, kw.pop("classes", None), **kw)
        return {**_slim(c), "decision": c["decision"]}

    def tally(rows, arm, noise):
        t = H.class_tally(cell(rows, arm, noise), CLASS)
        return {"defects": t["defects"], "tp": t["tp"], "fn": t["fn"], "fp": t["fp"]}

    def break_even(rows, base, arm, noise):
        """FP price at which adding the guesses to `base` is worth nothing on the
        mean: the mean is linear in the price, so two evaluations fix it."""
        sel = [r for r in rows if r["arm"] in (base, arm)]
        at = {}
        for rw in (ZERO, T.PRIMARY_REWORK):
            wm = B.world_means(sel, T.PRIMARY_PROFILE, rw, **T.SCORER_MODES["permissive"])
            at[rw] = _mean(wm[f"{base}|{noise}"]) - _mean(wm[f"{arm}|{noise}"])
        slope = (at[ZERO] - at[T.PRIMARY_REWORK]) / T.PRIMARY_REWORK
        if slope <= 0:
            return None
        return float(at[ZERO] / slope)

    # ---- the prior itself ------------------------------------------------
    def prior(pool: str) -> dict:
        first = {}
        for r in by_pool[pool]:
            first.setdefault(r["seed"], r)
        n_slips: Counter = Counter()
        rank: Counter = Counter()
        by_count: dict[str, dict[str, int]] = {}
        for seed, r in sorted(first.items()):
            sl = slips(inv[pool][str(seed)])
            n_slips[len(sl)] += 1
            ds = [d for d in r["defects"] if d["defect_class"] == CLASS]
            c = by_count.setdefault(str(len(sl)), {"worlds": 0, "with_defect": 0})
            c["worlds"] += 1
            c["with_defect"] += bool(ds)
            for d in ds:
                rank[f"{sl.index(d['params']['scan_id']) + 1} of {len(sl)}"] += 1
        n_def = sum(rank.values())
        last = sum(v for k, v in rank.items() if k.split(" of ")[0] == k.split(" of ")[1])
        return {"worlds": len(first), "defects": n_def,
                "slips_per_world": {str(k): v for k, v in sorted(n_slips.items())},
                "defect_rank_among_slips": dict(sorted(rank.items())),
                "defect_on_last_slip": last,
                "worlds_by_slip_count": dict(sorted(by_count.items()))}

    priors = {p: prior(p) for p in ("v22", "v22_subtle", "legacy_v2") if p in by_pool}

    # ---- cells -------------------------------------------------------------
    cells_spec = [("v22_subtle", "clean", [agent_h5]),
                  ("v22", "clean", [T.FIXED]),
                  ("v22", "noisy_scan", [T.FIXED, T.VLM, T.HYBRID])]
    cells = {}
    for pool, noise, agents in cells_spec:
        rows = with_guesses(pool, noise)
        is_h5 = (pool, noise) == (h5["pool"], h5["noise"])
        seeds = [r["seed"] for r in cell(rows, STRONG, noise)]
        no_defect = {r["seed"] for r in cell(rows, STRONG, noise)
                     if not any(d["defect_class"] == CLASS for d in r["defects"])}
        block = {"pool": pool, "noise": noise, "n_worlds": len(seeds),
                 "worlds_without_class_defect": len(no_defect),
                 "frozen": {b: tally(rows, b, noise) for b in BASES}, "guess": {},
                 "agents": {}}
        for name in VARIANTS:
            vb = {}
            for base in BASES:
                arm = f"{base}+{name}"
                vb[base] = {
                    "arm": arm, "status": "post_hoc",
                    "class_tally": tally(rows, arm, noise),
                    "n_added_findings": sum(r["n_added_findings"]
                                            for r in cell(rows, arm, noise)),
                    # positive: the guesses make the floor cheaper
                    "value_of_guess": con(rows, base, arm, noise),
                    "value_of_guess_fp1500": con(rows, base, arm, noise,
                                                 rework=T.REWORKS[1]),
                    "break_even_fp_price_brl": break_even(rows, base, arm, noise)}
            arm = f"{STRONG}+{name}"
            vs = {}
            for a in agents:
                v = {"all_classes": con(rows, arm, a, noise),
                     "fp1500": con(rows, arm, a, noise, rework=T.REWORKS[1])}
                if is_h5:
                    v["strict_cap3"] = con(rows, arm, a, noise,
                                           mode=reg["robustness_scorer_mode"])
                    grid = {f"{prof}_r{rw}": con(rows, arm, a, noise, profile=prof, rework=rw)
                            for prof in T.PROFILES for rw in T.REWORKS}
                    v["price_grid"] = grid
                    v["grid_decisions"] = dict(sorted(Counter(
                        g["decision"] for g in grid.values()).items()))
                vs[a] = v
            vb["strong_floor_with_guess_vs_agent"] = vs
            block["guess"][name] = vb
        for a in agents:
            ar = cell(rows, a, noise)
            t = tally(rows, a, noise)
            fp_nodef = 0
            by_rank: dict[str, dict[str, int]] = {}
            for r in ar:
                _, s = B._score_row(r, T.PRIMARY_PROFILE, ZERO, class_filter={CLASS})
                if r["seed"] in no_defect:
                    fp_nodef += s["fp"]
                sl = slips(inv[pool][str(r["seed"])])
                for d in r["defects"]:
                    if d["defect_class"] == CLASS:
                        k = f"{sl.index(d['params']['scan_id']) + 1} of {len(sl)}"
                        e = by_rank.setdefault(k, {"defects": 0, "tp": 0})
                        e["defects"] += 1
                        e["tp"] += s["tp"]
            block["agents"][a] = {**t, "fp_in_worlds_without_class_defect": fp_nodef,
                                  "tp_by_defect_rank": dict(sorted(by_rank.items()))}
        if is_h5:
            again = con(rows, STRONG, agent_h5, noise)
            assert abs(again["point"] - h5["point"]) < 1e-6 and again["ci95"] == h5["ci95"]
            block["registered_h5_frozen_floor_vs_agent"] = {**again,
                                                            "status": "registered (H5)"}
        cells[f"{pool}|{noise}"] = block

    # every guess arm only ever adds findings of the one class
    for pool, noise, _a in cells_spec:
        rows = with_guesses(pool, noise)
        for base in BASES:
            for name in VARIANTS:
                for fr, gr in zip(cell(rows, base, noise),
                                  cell(rows, f"{base}+{name}", noise), strict=True):
                    n = len(fr["findings"])
                    assert gr["findings"][:n] == fr["findings"] and fr["seed"] == gr["seed"]
                    assert all(f["defect_class"] == CLASS for f in gr["findings"][n:])

    dfl = json.loads(date_floor.read_text())
    dv = dfl["variants"][dfl["cell"]["primary_counterfactual_arm"]]
    date_ref = {"arm": dfl["cell"]["primary_counterfactual_arm"],
                "source": H.rel(date_floor),
                "vs_agent": {k: dv["contrasts_vs_agent"]["all_classes"][k]
                             for k in ("point", "ci95", "decision")},
                "value_of_parser": {k: dv["frozen_floor_minus_date_tolerant_floor"][k]
                                    for k in ("point", "ci95")}}

    return {
        "schema": SCHEMA, "generated_by": SCRIPT, "status": "post_hoc",
        "decision_entry": "docs/DECISIONS.md D086",
        "not_a_registered_reading": (
            "No registered point, interval or decision is changed "
            "(registered_analysis.json). The rule was written after the positional "
            "prior was found by inspecting the pools, and both variants were looked at "
            "before this artifact was committed."),
        "inputs": {
            "episodes": {"path": H.rel(episodes), "sha256": T.sha256_file(episodes)},
            "registered_analysis": {"path": H.rel(registered),
                                    "sha256": T.sha256_file(registered)},
            "scan_inventory": {"path": H.rel(inventory), "sha256": T.sha256_file(inventory)},
            "date_floor": {"path": H.rel(date_floor), "sha256": T.sha256_file(date_floor)}},
        "rule": {
            "class": CLASS,
            "reads": ["the scan file names of the world (docs/scans/*.png)"],
            "does_not_read": ["any scan image", "docs/ocr", "efd_contrib.txt", "ecd.txt",
                              "truth/"],
            "variants": {"last1": "the delivery slip with the highest file name",
                         "last2": "the two delivery slips with the highest file names"},
            "source_of_the_prior": "src/malha/forge/generator.py::plan_scans and "
                                   "src/malha/forge/defects.py::_inj_scan_cutoff_delivery"},
        "scoring": {"profile": T.PRIMARY_PROFILE, "fp_rework_brl": str(T.PRIMARY_REWORK),
                    "fp_rework_high_brl": str(T.REWORKS[1]), "scorer_mode": "permissive",
                    "bootstrap": {"seed": B.BOOTSTRAP_SEED, "n_resamples": B.N_RESAMPLES}},
        "convention": ("value_of_guess = EL(frozen floor) - EL(frozen floor + guesses), BRL "
                       "per world, positive when guessing pays. In *_vs_agent blocks Delta = "
                       "EL(floor + guesses) - EL(agent), positive when the agent is cheaper "
                       "(the H5 convention)."),
        "strong_floor": STRONG, "no_scan_floor": NO_SCAN, "h5_agent": agent_h5,
        "prior": priors,
        "cells": cells,
        "date_tolerant_floor_for_reference": date_ref,
        "limits": [
            "post hoc: written after the prior was found in the pools; both variants seen",
            "one class; the candidate sets of the other scan classes were not examined",
            "the guesses are scored without the Trust Ledger an agent arm runs under",
            ("no agent trajectory is committed, so which slips an agent opened is unknown; "
            "the comparison with the agents is by their findings only"),
            "one episode per world, one flash-class model, 15 defects of the class per pool"],
    }


# ---------------------------------------------------------------------------
# rendering
# ---------------------------------------------------------------------------
def _f(x: float) -> str:
    return f"{x:+,.0f}"


def _ci(c: dict) -> str:
    return f"{_f(c['point'])} [{_f(c['ci95'][0])}, {_f(c['ci95'][1])}]"


def _dec(s: str) -> str:
    return s.replace("_", " ")


def _tn(x: float, sign: bool = True) -> str:
    s = f"{x:+,.0f}" if sign else f"{x:,.0f}"
    return s.replace("-", "$-$").replace(",", "{,}")


def _tci(c: dict) -> str:
    return f"[{_tn(c['ci95'][0])}, {_tn(c['ci95'][1])}]"


def _rank_last(p: dict) -> str:
    return f"{p['defect_on_last_slip']} of {p['defects']}"


def summary_md(h: dict) -> str:
    c5 = h["cells"]["v22_subtle|clean"]
    reg = c5["registered_h5_frozen_floor_vs_agent"]
    agent = h["h5_agent"]
    S, N = h["strong_floor"], h["no_scan_floor"]
    L = [
        "# Post hoc: a rule that opens no scan, on the delivery-cutoff class (D086)",
        "",
        (f"Generated by `{SCRIPT}` from committed rows and the committed scan inventory; "
        "no world is read. Nothing here is a registered reading."),
        "",
        ("The rule sorts the delivery slips of a world by file name and raises "
        f"`{CLASS}` on the last one (`last1`) or the last two (`last2`). It opens no "
        "scan, no OCR text and no filing."),
        "",
        "## The prior",
        "",
        "| pool | worlds | slips per world | defects of the class | rank of the defect slip | on the last slip |",
        "|---|---|---|---|---|---|",
    ]
    for pool in sorted(h["prior"], key=lambda q: (q == "legacy_v2", q)):
        p = h["prior"][pool]
        L.append(f"| `{pool}` | {p['worlds']} | "
                 + ", ".join(f"{k} slips: {v} worlds" for k, v in p["slips_per_world"].items())
                 + f" | {p['defects']} | "
                 + ", ".join(f"{k}: {v}" for k, v in p["defect_rank_among_slips"].items())
                 + f" | {_rank_last(p)} |")
    if "legacy_v2" in h["prior"]:
        bc = h["prior"]["legacy_v2"]["worlds_by_slip_count"]
        L += ["", "Legacy pool, worlds by number of delivery slips: "
              + "; ".join(f"{k} slips: {v['with_defect']} of {v['worlds']} worlds carry the "
                          "defect" for k, v in bc.items())
              + ". The legacy guess was not priced here."]
    L += ["", "## What the guesses are worth to a floor", "",
          "value = EL(floor) - EL(floor + guesses), BRL per world; positive means guessing pays.",
          "",
          "| cell | floor | variant | class TP before -> after | class FP added | value at FP R$250 | value at FP R$1,500 | break-even FP price |",
          "|---|---|---|---|---|---|---|---|"]
    for key, c in h["cells"].items():
        for base in (S, N):
            for name in VARIANTS:
                g = c["guess"][name][base]
                t0, t1 = c["frozen"][base], g["class_tally"]
                be = g["break_even_fp_price_brl"]
                L.append(f"| {key.replace('|', ' ')} | `{base}` | `{name}` | "
                         f"{t0['tp']}/{t0['defects']} -> {t1['tp']}/{t1['defects']} | "
                         f"{t1['fp'] - t0['fp']} | {_ci(g['value_of_guess'])} | "
                         f"{_ci(g['value_of_guess_fp1500'])} | "
                         + ("never pays" if g["value_of_guess_fp1500"]["point"] < 0
                            and g["value_of_guess"]["point"] < 0
                            else f"R${be:,.0f}") + " |")
    L += ["", "## The strong floor with the guesses, against the agents", "",
          "Delta = EL(floor + guesses) - EL(agent); positive means the agent is cheaper.",
          "",
          "| cell | floor arm | agent | Delta at FP R$250 | reading | agent / floor cheaper / tied | Delta at FP R$1,500 |",
          "|---|---|---|---|---|---|---|"]
    L.append(f"| v22_subtle clean | `{S}` (frozen) | `{agent}` | {_ci(reg)} | "
             f"{_dec(reg['decision'])} (registered H5) | {reg['n_b_cheaper']} / "
             f"{reg['n_a_cheaper']} / {reg['n_tied']} | - |")
    for key, c in h["cells"].items():
        for name in VARIANTS:
            for a, v in c["guess"][name]["strong_floor_with_guess_vs_agent"].items():
                m = v["all_classes"]
                L.append(f"| {key.replace('|', ' ')} | `{S}+{name}` | `{a}` | {_ci(m)} | "
                         f"{_dec(m['decision'])} | {m['n_b_cheaper']} / {m['n_a_cheaper']} / "
                         f"{m['n_tied']} | {_ci(v['fp1500'])} |")
    d = h["date_tolerant_floor_for_reference"]
    L += ["", (f"For reference, the floor that parses the date (`{d['arm']}`, D065, "
          f"`{d['source']}`): {_ci(d['vs_agent'])} against the agent; the parser alone "
          f"{_ci(d['value_of_parser'])}."), ""]
    g2 = c5["guess"]["last2"]["strong_floor_with_guess_vs_agent"][agent]
    L += ["Registered price cells, H5 cell, `last2`: "
          + ", ".join(f"{_dec(k)} in {v}" for k, v in g2["grid_decisions"].items())
          + f". Strict citation reading: {_ci(g2['strict_cap3'])} "
          f"({_dec(g2['strict_cap3']['decision'])}).", "",
          "## Did an agent arm behave like the guess", "",
          ("A rule that opens nothing and still finds every defect of the class has to flag "
          "two slips in every world; its false positives of the class are in the table above."),
          "",
          "| cell | arm | defects | found | class FP | class FP in worlds without the defect | found by rank of the defect slip |",
          "|---|---|---|---|---|---|---|"]
    for key, c in h["cells"].items():
        for a, t in c["agents"].items():
            L.append(f"| {key.replace('|', ' ')} | `{a}` | {t['defects']} | {t['tp']} | "
                     f"{t['fp']} | {t['fp_in_worlds_without_class_defect']} | "
                     + ", ".join(f"{k}: {v['tp']}/{v['defects']}"
                                 for k, v in t["tp_by_defect_rank"].items()) + " |")
        for name in VARIANTS:
            t = c["guess"][name][N]["class_tally"]
            L.append(f"| {key.replace('|', ' ')} | guess `{name}` alone | {t['defects']} | "
                     f"{t['tp']} | {t['fp'] - c['frozen'][N]['fp']} | - | - |")
    L += ["", "## Limits", ""] + [f"- {x}" for x in h["limits"]] + [""]
    return "\n".join(L)


def table_tex(h: dict) -> str:
    T = _load("build_v22_tables")
    c5 = h["cells"]["v22_subtle|clean"]
    reg = c5["registered_h5_frozen_floor_vs_agent"]
    S = h["strong_floor"]
    label = {"v22_subtle|clean": "subtle, clean", "v22|clean": "regenerated, clean",
             "v22|noisy_scan": "regenerated, noisy"}
    short = {T.FIXED: "text agent", T.VLM: "pixel agent", T.HYBRID: "hybrid"}

    def cnt(m):
        return f"{m['n_b_cheaper']} / {m['n_a_cheaper']} / {m['n_tied']}"

    def cid(m):
        return f"{_tn(m['point'])} {_tci(m)}"

    body = [["subtle, clean", "frozen (registered H5)",
             f"{c5['frozen'][S]['tp']}/{c5['frozen'][S]['defects']}", "0", "--",
             "text agent", cid(reg), cnt(reg)]]
    for key, c in h["cells"].items():
        for name in VARIANTS:
            g = c["guess"][name][S]
            t0, t1 = c["frozen"][S], g["class_tally"]
            first = True
            for a, v in c["guess"][name]["strong_floor_with_guess_vs_agent"].items():
                m = v["all_classes"]
                body.append([label[key] if first else "",
                             (T.tt(f"+{name}") if first else ""),
                             f"{t1['tp']}/{t1['defects']}" if first else "",
                             str(t1["fp"] - t0["fp"]) if first else "",
                             cid(g["value_of_guess"]) if first else "",
                             short[a], cid(m), cnt(m)])
                first = False
    out = T.tabular(
        "llrrrlrl",
        ["cell", "strong floor", "class found", "class FP added",
         "value of the guesses [95\\% CI], BRL", "agent",
         "$\\Delta$EL vs agent [95\\% CI], BRL", "agent / floor cheaper / tied"],
        body, str(OUT.relative_to(REPO)),
        "value = EL(floor) - EL(floor + guesses); Delta = EL(floor arm) - EL(agent); "
        "every row but the first is post hoc, D086")
    return out.replace(T.SCRIPT, SCRIPT, 1)


def macros_tex(h: dict) -> str:
    c5 = h["cells"]["v22_subtle|clean"]
    cn = h["cells"]["v22|noisy_scan"]
    cc = h["cells"]["v22|clean"]
    S, N, agent = h["strong_floor"], h["no_scan_floor"], h["h5_agent"]
    T = _load("build_v22_tables")
    g1, g2 = c5["guess"]["last1"], c5["guess"]["last2"]
    v2 = g2["strong_floor_with_guess_vs_agent"][agent]
    v1 = g1["strong_floor_with_guess_vs_agent"][agent]
    m2, m1 = v2["all_classes"], v1["all_classes"]
    pv, ps = h["prior"]["v22"], h["prior"]["v22_subtle"]
    grid = v2["grid_decisions"]
    assert set(pv["slips_per_world"]) == set(ps["slips_per_world"]) and \
        len(pv["slips_per_world"]) == 1
    n_slips = int(next(iter(pv["slips_per_world"])))
    ranks = set(pv["defect_rank_among_slips"]) | set(ps["defect_rank_among_slips"])
    assert ranks <= {f"{n_slips - 1} of {n_slips}", f"{n_slips} of {n_slips}"}, ranks
    agents_fp = {a: t for c in h["cells"].values() for a, t in c["agents"].items()}
    noisy = cn["agents"]
    mm = {
        "Slips": n_slips,
        "PriorDefects": pv["defects"] + ps["defects"],
        "PriorLast": pv["defect_on_last_slip"] + ps["defect_on_last_slip"],
        "N": c5["n_worlds"],
        "Defects": c5["frozen"][S]["defects"],
        "TwoTP": g2[S]["class_tally"]["tp"],
        "TwoFP": g2[S]["class_tally"]["fp"] - c5["frozen"][S]["fp"],
        "OneTP": g1[S]["class_tally"]["tp"],
        "OneFP": g1[S]["class_tally"]["fp"] - c5["frozen"][S]["fp"],
        "TwoValue": _tn(g2[S]["value_of_guess"]["point"]),
        "TwoValueCI": _tci(g2[S]["value_of_guess"]),
        "TwoValueHigh": _tn(g2[S]["value_of_guess_fp1500"]["point"]),
        "TwoValueHighCI": _tci(g2[S]["value_of_guess_fp1500"]),
        "TwoBreakEven": _tn(g2[S]["break_even_fp_price_brl"], sign=False),
        "TwoDelta": _tn(m2["point"]), "TwoCI": _tci(m2),
        "TwoVerdict": _dec(m2["decision"]),
        "TwoFloorCheaper": m2["n_a_cheaper"], "TwoAgentCheaper": m2["n_b_cheaper"],
        "TwoTied": m2["n_tied"],
        "TwoGridSupported": grid.get("supported_direction", 0),
        "TwoGridUnresolved": grid.get("not_resolved", 0),
        "TwoGridOpposite": grid.get("opposite_direction", 0),
        "TwoStrictDelta": _tn(v2["strict_cap3"]["point"]),
        "TwoStrictCI": _tci(v2["strict_cap3"]),
        "OneDelta": _tn(m1["point"]), "OneCI": _tci(m1), "OneVerdict": _dec(m1["decision"]),
        "RegenN": cn["n_worlds"],
        "RegenNoScanValue": _tn(cn["guess"]["last2"][N]["value_of_guess"]["point"]),
        "RegenNoScanValueCI": _tci(cn["guess"]["last2"][N]["value_of_guess"]),
        "RegenNoScanFP": cn["guess"]["last2"][N]["class_tally"]["fp"] - cn["frozen"][N]["fp"],
        "RegenStrongValue": _tn(cn["guess"]["last2"][S]["value_of_guess"]["point"]),
        "RegenStrongValueCI": _tci(cn["guess"]["last2"][S]["value_of_guess"]),
        "RegenStrongFound": cn["frozen"][S]["tp"],
        "RegenCleanStrongFound": cc["frozen"][S]["tp"],
        "RegenDefects": cn["frozen"][S]["defects"],
        "AgentHfiveTP": c5["agents"][agent]["tp"],
        "AgentHfiveFP": c5["agents"][agent]["fp"],
        "AgentNoisyTextTP": noisy[T.FIXED]["tp"], "AgentNoisyTextFP": noisy[T.FIXED]["fp"],
        "AgentNoisyPixelTP": noisy[T.VLM]["tp"], "AgentNoisyPixelFP": noisy[T.VLM]["fp"],
        "AgentNoisyHybridTP": noisy[T.HYBRID]["tp"],
        "AgentNoisyHybridFP": noisy[T.HYBRID]["fp"],
        "AgentMaxFP": max(t["fp"] for t in agents_fp.values()),
    }
    lines = [(f"% auto-generated by {SCRIPT} from {OUT.relative_to(REPO)} — do not hand-edit "
             "(one macro per figure; all post hoc, D086)")]
    lines += [f"\\newcommand{{\\vpp{k}}}{{{v}}}" for k, v in mm.items()]
    return "\n".join(lines) + "\n"


def guards(h: dict) -> list[str]:
    """The sentences in the paper state directions. If a rebuild changes one, stop
    instead of printing prose the numbers no longer support."""
    c5 = h["cells"]["v22_subtle|clean"]
    cn = h["cells"]["v22|noisy_scan"]
    S, N, agent = h["strong_floor"], h["no_scan_floor"], h["h5_agent"]
    g2 = c5["guess"]["last2"]
    m2 = g2["strong_floor_with_guess_vs_agent"][agent]["all_classes"]
    bad = []
    if g2[S]["class_tally"]["tp"] != c5["frozen"][S]["defects"]:
        bad.append("last2 no longer finds every defect of the class on the H5 cell")
    if c5["frozen"][S]["tp"] != 0:
        bad.append("the frozen floor now finds date defects on the H5 cell")
    if not g2[S]["value_of_guess"]["ci95"][0] > 0:
        bad.append("the value of last2 on the H5 cell no longer excludes zero")
    if not g2[S]["value_of_guess_fp1500"]["ci95"][0] > 0:
        bad.append("the value of last2 at the high FP price no longer excludes zero")
    if m2["decision"] != "not_resolved":
        bad.append(f"H5 against the floor with last2 reads {m2['decision']}")
    if g2["strong_floor_with_guess_vs_agent"][agent]["grid_decisions"].get(
            "supported_direction", 0):
        bad.append("a registered price cell favours the agent against the floor with last2")
    if not cn["guess"]["last2"][S]["value_of_guess"]["ci95"][1] < 0:
        bad.append("guessing no longer costs the strong floor where it reads the stamp")
    if not cn["guess"]["last2"][N]["value_of_guess"]["ci95"][0] > 0:
        bad.append("guessing no longer pays for the floor that reads no scan")
    worst = max(t["fp"] for c in h["cells"].values() for t in c["agents"].values())
    least = min(c["guess"]["last2"][N]["class_tally"]["fp"] - c["frozen"][N]["fp"]
                for c in h["cells"].values())
    if not worst < least:
        bad.append("an agent arm has as many class false positives as the guess")
    return bad


def outputs() -> dict[Path, str]:
    h = analyse()
    bad = guards(h)
    if bad:
        raise SystemExit("prose guard: " + "; ".join(bad))
    return {OUT: json.dumps(h, indent=2, sort_keys=True) + "\n", SUMMARY: summary_md(h),
            TABLE: table_tex(h), MACROS: macros_tex(h)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true",
                    help="write nothing; fail if a committed output differs")
    a = ap.parse_args(argv)
    outs = outputs()
    if a.check:
        stale = [str(p.relative_to(REPO)) for p, s in outs.items()
                 if not p.exists() or p.read_text() != s]
        if stale:
            print("stale: " + ", ".join(stale))
            return 1
        print("posthoc positional guess: committed outputs are current")
        return 0
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for p, s in outs.items():
        p.write_text(s)
        print(f"wrote {p.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
