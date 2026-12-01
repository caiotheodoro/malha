"""POST HOC: the registered contrasts with the substantive principal taken as a tax.

    uv run python scripts/posthoc_tax_base.py            # write the artifact
    uv run python scripts/posthoc_tax_base.py --check    # fail if stale

Why this exists (docs/DECISIONS.md D097). The loss prices a missed defect of a
"substantive" class at P(autuacao) x (1 + 0.75) x v_d, where v_d is the value of
the document or posting (src/malha/eval/loss.py::defect_exposure). The 0.75 is
the multa de oficio, which the statute charges on the tax not paid (Lei
9.430/1996, art. 44, I), and the frozen contract's own row for these classes
reads "P_aut x (0.75 x evaded_tax + SELIC_accrual)" (CONTRACTS.md). The code
uses the whole document value where the contract says evaded tax, and adds the
principal itself. No federal rate named below reaches the full value of a
document, so the registered price of a miss in these classes is a multiple of
any statutory reading. Every scan class is priced through this term, and the
scan classes carry the v2.2 contrasts.

What is varied. One scalar m multiplies the P(autuacao) term and nothing else:
the art. 12 pieces (presentation, 5% of the operation with its 1% cap) and the
price of a false positive stay as registered. m = 1 is the registered loss.
The named readings set m from statutory rates applied to the document value:

  tax and fine:  m = tau                    (principal = tau x v_d, plus 75% of it)
  fine only:     m = tau x 0.75 / 1.75      (the contract row without SELIC: the
                                             tax is owed whether or not the defect
                                             is found; the fine is what a miss adds)

with tau the non-cumulative PIS+COFINS rate, the IRPJ (with surcharge) + CSLL
rate, or their sum as a ceiling. Which rate belongs to which class is a legal
judgment this script does not make: it applies each tau to every repriced class.

What it is NOT. Not a registered reading, not a corrected loss model, and not
separable from the enforcement profile: m multiplies the same term as
P(autuacao), so neutral at m = 1/3 is the registered conservative profile. The
readings were chosen after the registered results were seen.

The frozen module is imported and never patched. `exposure_at` restates its
formula with the multiplier, and the build asserts that at m = 1 it equals
`malha.eval.loss.defect_exposure` on every defect of every row and reproduces
each registered point and interval. Scoring (which findings match) goes through
`build_v2_tables._score_row`; statistics through `build_v22_tables.paired_stats`.
Committed rows only; no world is read. No number is typed here except the
statutory rates, each with its article.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

from malha.eval import loss as LOSS

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/posthoc_tax_base.py"
SCHEMA = "malha-v22-posthoc-tax-base-1"
V22 = REPO / "results" / "v22"
OUT_DIR = V22 / "posthoc_tax_base"
OUT = OUT_DIR / "tax_base_sensitivity.json"
SUMMARY = OUT_DIR / "SUMMARY.md"
PT = REPO / "paper" / "tables"
TABLE = PT / "v22_posthoc_tax_base.tex"
MACROS = PT / "v22_tax_base_macros.tex"
EPISODES = V22 / "episodes_v22.jsonl"
REGISTERED = V22 / "registered_analysis.json"
CONTRACTS = REPO / "CONTRACTS.md"
CONTRACT_ROW = "| autuacao_principal | P_aut × (0.75 × evaded_tax + SELIC_accrual) |"
D = Decimal
ZERO, ONE = D(0), D(1)
CENT = D("0.01")

# Statutory rates. These are the only typed figures in this file.
RATES = {
    "pis": (D("0.0165"), "Lei 10.637/2002, art. 2 (non-cumulative PIS)"),
    "cofins": (D("0.076"), "Lei 10.833/2003, art. 2 (non-cumulative COFINS)"),
    "irpj": (D("0.15"), "Lei 9.249/1995, art. 3 (IRPJ)"),
    "irpj_surcharge": (D("0.10"), "Lei 9.249/1995, art. 3, par. 1 (IRPJ surcharge)"),
    "csll": (D("0.09"), "Lei 7.689/1988, art. 3, III (CSLL)"),
}
FINE_SOURCE = "Lei 9.430/1996, art. 44, I (75% of the tax not paid)"
TAUS = {
    "all_four": ("IRPJ+CSLL+PIS+COFINS", ["irpj", "irpj_surcharge", "csll", "pis", "cofins"]),
    "irpj_csll": ("IRPJ+CSLL", ["irpj", "irpj_surcharge", "csll"]),
    "pis_cofins": ("PIS+COFINS", ["pis", "cofins"]),
}
BASES = {"tax_and_fine": "tax and fine", "fine_only": "fine only"}
SCALED_BASES = ("substantive", "operation_plus_autuacao")
HYPS = ["H1", "H2", "H3", "H4", "H5"]
PROFILE = "neutral"


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


def rel(p: Path) -> str:
    return str(p.relative_to(REPO))


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


# ---------------------------------------------------------------------------
# the one thing that changes: a multiplier on the P(autuacao) term
# ---------------------------------------------------------------------------
def tau(name: str) -> Decimal:
    return sum((RATES[k][0] for k in TAUS[name][1]), ZERO)


def multiplier(tau_name: str, basis: str) -> Decimal:
    t = tau(tau_name)
    if basis == "tax_and_fine":
        return t
    assert basis == "fine_only", basis
    return t * LOSS.MULTA_AUTUACAO / (ONE + LOSS.MULTA_AUTUACAO)


def exposure_at(defect: dict, receita_bruta: Decimal, m: Decimal) -> Decimal:
    """`malha.eval.loss.defect_exposure` under the neutral profile, with the
    P(autuacao) term multiplied by `m`. At m = 1 it is that function."""
    basis = LOSS.CLASS_PRICING.get(defect["defect_class"], "presentation")
    op = D(defect.get("params", {}).get("vl_doc", "0"))
    p = LOSS.PROFILES[PROFILE]["p_autuacao_substantive"] * m
    if basis == "presentation":
        return (receita_bruta * LOSS.PRESENTATION_RATE).quantize(CENT)
    if basis == "operation":
        return min(op * LOSS.INCORRECT_RATE,
                   receita_bruta * LOSS.INCORRECT_CAP_RATE).quantize(CENT)
    if basis == "operation_plus_autuacao":
        stat = min(op * LOSS.INCORRECT_RATE, receita_bruta * LOSS.INCORRECT_CAP_RATE)
        return (stat + p * op * (ONE + LOSS.MULTA_AUTUACAO)).quantize(CENT)
    return (p * op * (ONE + LOSS.MULTA_AUTUACAO)).quantize(CENT)


def readings() -> list[dict]:
    out = [{"key": "registered", "label": "document value (registered)", "tau": None,
            "tau_name": None, "basis": None, "multiplier": ONE}]
    for basis, blabel in BASES.items():
        for name, (lab, _parts) in TAUS.items():
            out.append({"key": f"{name}.{basis}", "label": f"{lab}, {blabel}",
                        "tau": tau(name), "tau_name": name, "basis": basis,
                        "multiplier": multiplier(name, basis)})
    return out


# ---------------------------------------------------------------------------
# scoring: matches from the registered path, prices from exposure_at
# ---------------------------------------------------------------------------
class Scored:
    """Per row and slice: the missed defects and the false-positive count, as the
    registered scorer decides them. Pricing is applied afterwards."""

    def __init__(self, B, T):
        self.B, self.T = B, T
        self._cache: dict[tuple, tuple] = {}

    def parts(self, row: dict, classes: frozenset | None) -> tuple[list[dict], int, Decimal]:
        key = (id(row), classes)
        if key not in self._cache:
            reg_loss, s = self.B._score_row(
                row, PROFILE, self.T.PRIMARY_REWORK,
                class_filter=set(classes) if classes is not None else None,
                **self.T.SCORER_MODES["permissive"])
            defects = [d for d in row["defects"]
                       if classes is None or d["defect_class"] in classes]
            matched = set(s["matched_defects"])
            missed = [d for i, d in enumerate(defects) if i not in matched]
            self._cache[key] = (missed, s["fp"], reg_loss)
        return self._cache[key]

    def loss(self, row: dict, classes: frozenset | None, m: Decimal,
             rework: Decimal) -> Decimal:
        missed, fp, _ = self.parts(row, classes)
        rb = D(row["receita_bruta"])
        return sum((exposure_at(d, rb, m) for d in missed), ZERO) + rework * fp

    def world_means(self, rows: list[dict], arm: str, noise: str,
                    classes: frozenset | None, m: Decimal,
                    rework: Decimal) -> dict[int, Decimal]:
        cells: dict[int, list[Decimal]] = defaultdict(list)
        for r in rows:
            if r["arm"] == arm and r["noise"] == noise:
                cells[r["seed"]].append(self.loss(r, classes, m, rework))
        return {s: sum(v, ZERO) / len(v) for s, v in cells.items()}


def _mean_diff(a: dict[int, Decimal], b: dict[int, Decimal]) -> Decimal:
    shared = sorted(set(a) & set(b))
    return sum((a[s] - b[s] for s in shared), ZERO) / len(shared)


def analyse(episodes: Path = EPISODES, registered: Path = REGISTERED) -> dict:
    R = _load("build_v22_registered")
    T, B = R.T, R.B
    by_pool = R.load_pool_rows(episodes)
    reg = json.loads(registered.read_text())
    sc = Scored(B, T)
    rework = T.PRIMARY_REWORK
    assert CONTRACT_ROW in CONTRACTS.read_text(), "CONTRACTS.md row not found"

    # exposure_at(m=1) is the frozen function, on every defect of every row
    n_checked = 0
    for rows in by_pool.values():
        for r in rows:
            rb = D(r["receita_bruta"])
            for d in r["defects"]:
                assert exposure_at(d, rb, ONE) == LOSS.defect_exposure(d, rb, PROFILE)
                n_checked += 1

    specs = {}
    for h in HYPS:
        p = reg["hypotheses"][h]["primary"]
        classes = frozenset(T.SCAN_CLASSES) if p["slice"] == "scan_classes" else None
        assert p["slice"] in ("all", "scan_classes") and p["mode"] == "permissive", (h, p)
        specs[h] = {"a": p["a"], "b": p["b"], "pool": p["pool"], "noise": p["noise"],
                    "slice": p["slice"], "classes": classes}

    def means(h: str, m: Decimal, rw: Decimal = rework):
        s = specs[h]
        rows = by_pool[s["pool"]]
        return (sc.world_means(rows, s["a"], s["noise"], s["classes"], m, rw),
                sc.world_means(rows, s["b"], s["noise"], s["classes"], m, rw))

    def contrast(h: str, m: Decimal) -> dict:
        s = specs[h]
        am, bm = means(h, m)
        strata = {sd: v for (nz, sd), v in T.world_strata(by_pool[s["pool"]]).items()
                  if nz == s["noise"]}
        st = T.paired_stats(am, bm, strata)
        assert st is not None, h
        n = st["n_worlds"]
        return {"point": st["point"], "ci95": st["ci95"], "ci95_bca": st["ci95_bca"],
                "n_worlds": n, "n_b_cheaper": st["n_positive"],
                "n_a_cheaper": st["n_negative"], "n_tied": n - st["n_nonzero"],
                "excludes_zero": st["excludes_zero"],
                "mean_a": float(sum(am.values(), ZERO) / len(am)),
                "mean_b": float(sum(bm.values(), ZERO) / len(bm)),
                "decision": R.decide(h, st)}

    def h1_break_even(m: Decimal) -> float | None:
        """FP price at which floor and hybrid tie on the mean (linear in the price)."""
        at0 = _mean_diff(*means("H1", m, ZERO))
        at1 = _mean_diff(*means("H1", m, rework))
        slope = (at0 - at1) / rework
        if slope <= 0 or at0 <= 0:
            return None
        return float(at0 / slope)

    out_readings = []
    for rd in readings():
        m = rd["multiplier"]
        hyp = {}
        for h in HYPS:
            c = contrast(h, m)
            p = reg["hypotheses"][h]["primary"]
            reg_dec = R.decide(h, p)
            if rd["key"] == "registered":
                assert abs(c["point"] - p["point"]) < 1e-6 and c["ci95"] == p["ci95"], h
                assert c["decision"] == reg_dec
            hyp[h] = {**c, "same_reading_as_registered": c["decision"] == reg_dec}
        out_readings.append({
            "key": rd["key"], "label": rd["label"], "tau_name": rd["tau_name"],
            "basis": rd["basis"],
            "tau": None if rd["tau"] is None else float(rd["tau"]),
            "multiplier": float(m),
            "status": "registered" if rd["key"] == "registered" else "post_hoc",
            "hypotheses": hyp,
            "h1_break_even_fp_price_brl": h1_break_even(m)})

    # where the mean changes sign: Delta(m) is linear in m up to cent rounding
    sign = {}
    for h in HYPS:
        d0 = float(_mean_diff(*means(h, ZERO)))
        d1 = float(_mean_diff(*means(h, ONE)))
        sign[h] = {"delta_at_multiplier_0": d0, "delta_at_multiplier_1": d1,
                   "sign_change_multiplier":
                       d0 / (d0 - d1) if (d0 > 0) != (d1 > 0) and d0 != d1 else None}

    # what share of the priced exposure sits in the scaled term
    comp = {}
    for pool, rows in sorted(by_pool.items()):
        first: dict[int, dict] = {}
        for r in rows:
            first.setdefault(r["seed"], r)
        tot = scaled = ZERO
        n_basis: Counter = Counter()
        multi_pres = 0
        for _seed, r in sorted(first.items()):
            rb = D(r["receita_bruta"])
            pres = 0
            for d in r["defects"]:
                basis = LOSS.CLASS_PRICING.get(d["defect_class"], "presentation")
                n_basis[basis] += 1
                pres += basis == "presentation"
                e1 = exposure_at(d, rb, ONE)
                tot += e1
                scaled += e1 - exposure_at(d, rb, ZERO)
            multi_pres += pres > 1
        comp[pool] = {"worlds": len(first), "defects": sum(n_basis.values()),
                      "defects_by_pricing_basis": dict(sorted(n_basis.items())),
                      "exposure_registered_brl": float(tot),
                      "exposure_in_scaled_term_brl": float(scaled),
                      "share_in_scaled_term": round(float(scaled / tot), 4),
                      "worlds_with_more_than_one_presentation_defect": multi_pres}

    p_neutral = LOSS.PROFILES[PROFILE]["p_autuacao_substantive"]
    prof_mult = {k: float(v["p_autuacao_substantive"] / p_neutral)
                 for k, v in LOSS.PROFILES.items()}
    lo_reg = min(prof_mult.values())
    for rd in out_readings:
        rd["inside_registered_profile_range"] = rd["multiplier"] >= lo_reg - 1e-12

    return {
        "schema": SCHEMA, "generated_by": SCRIPT, "status": "post_hoc",
        "decision_entry": "docs/DECISIONS.md D097",
        "not_a_registered_reading": (
            "No registered point, interval or decision is changed "
            "(registered_analysis.json). The readings were chosen after the registered "
            "results were seen; they reprice committed rows and run no episode."),
        "inputs": {
            "episodes": {"path": rel(episodes), "sha256": sha256_file(episodes)},
            "registered_analysis": {"path": rel(registered),
                                    "sha256": sha256_file(registered)},
            "contract": {"path": rel(CONTRACTS), "sha256": sha256_file(CONTRACTS),
                         "row": CONTRACT_ROW}},
        "frozen_formula": {
            "source": "src/malha/eval/loss.py::defect_exposure",
            "substantive": "P_aut x (1 + 0.75) x vl_doc",
            "operation_plus_autuacao":
                "min(5% x vl_doc, 1% x receita) + P_aut x (1 + 0.75) x vl_doc",
            "fine_rate": float(LOSS.MULTA_AUTUACAO), "fine_source": FINE_SOURCE,
            "p_aut_neutral": float(p_neutral),
            "defects_checked_equal_at_multiplier_1": n_checked},
        "what_is_varied": (
            "One multiplier m on the P_aut term of the two bases above; presentation and "
            "operation pieces and the false-positive price are as registered. m = tau for "
            "'tax and fine', m = tau x 0.75 / 1.75 for 'fine only'. Each tau is applied to "
            "every repriced class."),
        "classes_repriced": {c: b for c, b in sorted(LOSS.CLASS_PRICING.items())
                             if b in SCALED_BASES},
        "rates": {k: {"rate": float(v), "source": s} for k, (v, s) in RATES.items()},
        "taus": {k: {"label": lab, "parts": parts, "tau": float(tau(k))}
                 for k, (lab, parts) in TAUS.items()},
        "registered_profiles_as_multipliers": prof_mult,
        "hypotheses": {h: {k: v for k, v in specs[h].items() if k != "classes"}
                       for h in HYPS},
        "readings": out_readings,
        "sign_change": sign,
        "exposure_composition": comp,
        "limits": [
            "Post hoc: the readings were chosen after the registered results were seen.",
            ("The multiplier acts on the same term as P(autuacao). A lower tax base and a "
             "lower enforcement probability cannot be told apart here; the registered "
             "conservative profile is the neutral profile at m = 1/3."),
            ("Each rate is applied to every repriced class. Which tax a class evades, and "
             "on what base, is a legal judgment not made here; the ceiling adds the four "
             "rates on the full document value."),
            ("SELIC accrual, which the contract row names, is not priced by the frozen "
             "loss and is not added here. State taxes are outside the loss model."),
            ("The price of a false positive is held at the registered R$250. It is a "
             "declared assumption; the ratio of the two prices is what the readings move."),
            ("The art. 12 pieces are untouched: the presentation fine is still charged "
             "per missed defect, and the 1% cap is applied per defect, not per filing "
             "period. The number of worlds with more than one presentation defect is "
             "reported, not repriced."),
            ("Only the five registered primary contrasts are repriced. The legacy-pool "
             "(v1, v2, v2.1) tables use the same substantive term and were not."),
        ],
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


def _pct(x: float) -> str:
    return f"{x * 100:.4g}"


def _by_key(h: dict) -> dict[str, dict]:
    return {r["key"]: r for r in h["readings"]}


def mean_sides(h: dict) -> dict[str, dict]:
    """Per hypothesis, over the post hoc repricings only: on which side the mean
    falls, and on which side the percentile interval excludes zero. The two are
    different statements, and prose that says "ahead" has to say which it means
    (the correction entry to D097 in docs/DECISIONS.md). Derived from the
    readings; nothing is added to the artifact."""
    alt = [r for r in h["readings"] if r["key"] != "registered"]
    out = {}
    for x in HYPS:
        cs = [(r, r["hypotheses"][x]) for r in alt]
        out[x] = {
            "mean_b": [r["key"] for r, c in cs if c["point"] > 0],
            "mean_a": [r["key"] for r, c in cs if c["point"] < 0],
            "mean_zero": [r["key"] for r, c in cs if c["point"] == 0],
            "excl_b": [r["key"] for r, c in cs if c["ci95"][0] > 0],
            "excl_a": [r["key"] for r, c in cs if c["ci95"][1] < 0],
        }
    return out


def summary_md(h: dict) -> str:
    L = [
        "# Post hoc: the registered contrasts with the substantive principal taken as a tax (D097)",
        "",
        (f"Generated by `{SCRIPT}` from committed rows; no world is read and no episode "
         "is run. Nothing here is a registered reading."),
        "",
        ("The frozen loss prices a missed defect of a substantive class at "
         f"`{h['frozen_formula']['substantive']}`: the document value stands where the "
         f"frozen contract row says evaded tax (`{h['inputs']['contract']['row']}`). "
         "One multiplier m on that term is varied; m = 1 is the registered loss."),
        "",
        "## Rates",
        "",
        "| rate | value | source |",
        "|---|---|---|",
    ]
    for k in RATES:
        v = h["rates"][k]
        L.append(f"| {k} | {_pct(v['rate'])}% | {v['source']} |")
    L.append(f"| fine | {_pct(h['frozen_formula']['fine_rate'])}% of the tax | "
             f"{h['frozen_formula']['fine_source']} |")
    L += ["", "Classes repriced: "
          + ", ".join(f"`{c}`" for c in sorted(h["classes_repriced"])) + ".", "",
          "Registered profiles on the same axis (neutral = 1): "
          + ", ".join(f"{k} m = {v:.3f}"
                      for k, v in sorted(h["registered_profiles_as_multipliers"].items(),
                                         key=lambda kv: kv[1])) + ".",
          "", "## The registered contrasts under each reading", "",
          "Delta = EL(a) - EL(b), BRL per world, FP price R$250; positive means b is cheaper.",
          "",
          "| reading | m | in registered profile range | "
          + " | ".join(f"{x} ({h['hypotheses'][x]['a']} - {h['hypotheses'][x]['b']})"
                       for x in HYPS) + " | H1 break-even FP price |",
          "|---|---|---|" + "---|" * (len(HYPS) + 1)]
    for r in h["readings"]:
        be = r["h1_break_even_fp_price_brl"]
        L.append(f"| {r['label']} | {r['multiplier']:.4f} | "
                 f"{'yes' if r['inside_registered_profile_range'] else 'no'} | "
                 + " | ".join(f"{_ci(r['hypotheses'][x])} {_dec(r['hypotheses'][x]['decision'])}"
                              for x in HYPS)
                 + f" | {'none: floor ahead at any price' if be is None else f'R${be:,.0f}'} |")
    L += ["", "## Per world", "",
          "| reading | " + " | ".join(f"{x}: b / a cheaper / tied" for x in HYPS) + " |",
          "|---|" + "---|" * len(HYPS)]
    for r in h["readings"]:
        L.append(f"| {r['label']} | "
                 + " | ".join(f"{c['n_b_cheaper']} / {c['n_a_cheaper']} / {c['n_tied']}"
                              for c in (r["hypotheses"][x] for x in HYPS)) + " |")
    L += ["", "## Where the mean changes sign", "",
          "The mean is linear in m up to cent rounding, so two evaluations fix the crossing.",
          "", "| hypothesis | Delta at m = 0 | Delta at m = 1 | m at which the mean is zero |",
          "|---|---|---|---|"]
    for x in HYPS:
        s = h["sign_change"][x]
        mm = s["sign_change_multiplier"]
        L.append(f"| {x} | {_f(s['delta_at_multiplier_0'])} | "
                 f"{_f(s['delta_at_multiplier_1'])} | "
                 f"{'no crossing' if mm is None else f'{mm:.3f}'} |")
    sides = mean_sides(h)
    labels = {r["key"]: r["label"] for r in h["readings"]}
    n_alt = len(h["readings"]) - 1

    def named(keys: list[str]) -> str:
        return "; ".join(labels[k] for k in keys) if keys else "none"

    L += ["", "## Which side the mean is on, and where the interval excludes zero", "",
          (f"Over the {n_alt} post hoc repricings only (the registered row is not counted). "
           "A mean on one side with an interval that includes zero is not a resolved "
           "reading; the two pairs of columns are separate statements."),
          "",
          ("| hypothesis | b (a) | mean favours b | mean favours a | interval excludes "
           "zero in favour of b | interval excludes zero in favour of a |"),
          "|---|---|---|---|---|---|"]
    for x in HYPS:
        s = sides[x]
        L.append(f"| {x} | `{h['hypotheses'][x]['b']}` (`{h['hypotheses'][x]['a']}`) | "
                 f"{len(s['mean_b'])} | {len(s['mean_a'])} | "
                 f"{len(s['excl_b'])} | {len(s['excl_a'])} |")
    for x in ("H1", "H5"):
        s = sides[x]
        L += ["", (f"{x}: the mean favours b under: {named(s['mean_b'])}. "
                  f"The mean favours a under: {named(s['mean_a'])}. "
                  f"The interval excludes zero in favour of b under: {named(s['excl_b'])}. "
                  f"The interval excludes zero in favour of a under: {named(s['excl_a'])}.")]
    L += ["", "## How much of the priced exposure is in the repriced term", "",
          ("| pool | worlds | defects | exposure at the registered price, BRL | in the "
           "P_aut term | share | worlds with more than one presentation defect |"),
          "|---|---|---|---|---|---|---|"]
    for pool, c in sorted(h["exposure_composition"].items()):
        L.append(f"| `{pool}` | {c['worlds']} | {c['defects']} | "
                 f"{c['exposure_registered_brl']:,.0f} | "
                 f"{c['exposure_in_scaled_term_brl']:,.0f} | "
                 f"{c['share_in_scaled_term'] * 100:.1f}% | "
                 f"{c['worlds_with_more_than_one_presentation_defect']} |")
    L += ["", "## Limits", ""] + [f"- {x}" for x in h["limits"]] + [""]
    return "\n".join(L)


def table_tex(h: dict) -> str:
    T = _load("build_v22_tables")

    def cell(c: dict) -> str:
        star = "*" if c["excludes_zero"] else ""
        return f"{_tn(c['point'])}{star} {_tci(c)}"

    body = []
    for r in h["readings"]:
        body.append([T.esc(r["label"]), f"{r['multiplier']:.3f}"]
                    + [cell(r["hypotheses"][x]) for x in HYPS])
    out = T.tabular(
        "lr" + "r" * len(HYPS),
        ["principal in the substantive term", "$m$"]
        + [f"{x} $\\Delta$EL [95\\% CI]" for x in HYPS],
        body, rel(OUT),
        "Delta = EL(a) - EL(b), BRL per world, FP price R$250; * interval excludes zero; "
        "first row registered, the others post hoc, D097")
    return out.replace(T.SCRIPT, SCRIPT, 1)


def macros_tex(h: dict) -> str:
    by = _by_key(h)
    alt = [r for r in h["readings"] if r["key"] != "registered"]
    pc, ic, al = by["pis_cofins.tax_and_fine"], by["irpj_csll.tax_and_fine"], \
        by["all_four.tax_and_fine"]
    pcf = by["pis_cofins.fine_only"]

    def count(hyp: str, decision: str) -> int:
        return sum(1 for r in alt if r["hypotheses"][hyp]["decision"] == decision)

    def be(r: dict) -> str:
        return _tn(r["h1_break_even_fp_price_brl"], sign=False)

    comp = h["exposure_composition"]
    mm: dict[str, object] = {
        "NReadings": len(alt),
        "RatePisCofins": _pct(h["taus"]["pis_cofins"]["tau"]),
        "RateIrpjCsll": _pct(h["taus"]["irpj_csll"]["tau"]),
        "RateCeiling": _pct(h["taus"]["all_four"]["tau"]),
        "ShareRegen": f"{comp['v22']['share_in_scaled_term'] * 100:.0f}",
        "ShareSubtle": f"{comp['v22_subtle']['share_in_scaled_term'] * 100:.0f}",
        "NRepriced": len(h["classes_repriced"]),
        "HoneSignPct": f"{h['sign_change']['H1']['sign_change_multiplier'] * 100:.0f}",
        "HfiveSignPct": f"{h['sign_change']['H5']['sign_change_multiplier'] * 100:.0f}",
        "HoneOpposite": count("H1", "opposite_direction"),
        "HoneUnresolved": count("H1", "not_resolved"),
        "HoneSupported": count("H1", "supported_direction"),
        "HfiveSupported": count("H5", "supported_direction"),
        "HfiveUnresolved": count("H5", "not_resolved"),
        "HfiveOpposite": count("H5", "opposite_direction"),
        "HtwoKept": count("H2", by["registered"]["hypotheses"]["H2"]["decision"]),
        "HfourKept": count("H4", by["registered"]["hypotheses"]["H4"]["decision"]),
        "HthreeKept": count("H3", by["registered"]["hypotheses"]["H3"]["decision"]),
        "HoneBreakEvenCeil": be(al), "HoneBreakEvenIrpj": be(ic),
        "HoneBreakEvenPis": be(pc),
    }
    sides = mean_sides(h)
    mm["HoneMeanHybrid"] = len(sides["H1"]["mean_b"])
    mm["HoneMeanFloor"] = len(sides["H1"]["mean_a"])
    mm["HfiveMeanAgent"] = len(sides["H5"]["mean_b"])
    mm["HfiveMeanFloor"] = len(sides["H5"]["mean_a"])
    for tag, r in (("Ceil", al), ("Irpj", ic), ("Pis", pc), ("PisFine", pcf)):
        for hyp, hn in (("H1", "Hone"), ("H2", "Htwo"), ("H4", "Hfour"), ("H5", "Hfive")):
            c = r["hypotheses"][hyp]
            mm[f"{hn}{tag}Delta"] = _tn(c["point"])
            mm[f"{hn}{tag}CI"] = _tci(c)
            mm[f"{hn}{tag}Verdict"] = _dec(c["decision"])
            mm[f"{hn}{tag}ACheaper"] = c["n_a_cheaper"]
            mm[f"{hn}{tag}BCheaper"] = c["n_b_cheaper"]
    lines = [(f"% auto-generated by {SCRIPT} from {rel(OUT)} — do not hand-edit "
              "(one macro per figure; all post hoc, D097)")]
    lines += [f"\\newcommand{{\\vtb{k}}}{{{v}}}" for k, v in mm.items()]
    return "\n".join(lines) + "\n"


def guards(h: dict) -> list[str]:
    """The paper states directions. If a rebuild changes one, stop instead of
    printing prose the numbers no longer support."""
    by = _by_key(h)
    reg = by["registered"]["hypotheses"]
    alt = [r for r in h["readings"] if r["key"] != "registered"]
    bad = []
    for r in alt:
        hy = r["hypotheses"]
        for x in ("H2", "H3", "H4"):
            if hy[x]["decision"] != reg[x]["decision"]:
                bad.append(f"{x} changes reading under {r['key']}")
        if hy["H1"]["decision"] == "supported_direction":
            bad.append(f"H1 favours the hybrid under {r['key']}")
        if hy["H5"]["decision"] == "opposite_direction":
            bad.append(f"H5 favours the floor under {r['key']}")
        if r["multiplier"] >= 1:
            bad.append(f"{r['key']} does not lower the substantive price")
    pc = by["pis_cofins.tax_and_fine"]["hypotheses"]
    if pc["H1"]["decision"] != "opposite_direction":
        bad.append("H1 at the PIS+COFINS rate no longer favours the floor")
    if pc["H5"]["decision"] != "not_resolved":
        bad.append("H5 at the PIS+COFINS rate is no longer unresolved")
    for k in ("all_four.tax_and_fine", "irpj_csll.tax_and_fine"):
        if by[k]["hypotheses"]["H5"]["decision"] != "supported_direction":
            bad.append(f"H5 under {k} no longer keeps the registered reading")
        if by[k]["hypotheses"]["H1"]["decision"] != "not_resolved":
            bad.append(f"H1 under {k} is no longer unresolved")
    if reg["H5"]["decision"] != "supported_direction" or reg["H1"]["decision"] != "not_resolved":
        bad.append("the registered H1/H5 readings are not the ones the prose names")
    for x in ("H1", "H5"):
        m = h["sign_change"][x]["sign_change_multiplier"]
        if m is None or not 0 < m < 1:
            bad.append(f"{x} has no sign change between m = 0 and m = 1")
    # The prose names the one repricing whose H1 mean is on the hybrid's side and
    # the one whose H5 mean is on the floor's side. If either set moves, stop.
    sides = mean_sides(h)
    if sides["H1"]["mean_b"] != ["all_four.tax_and_fine"]:
        bad.append("the repricings with the H1 mean on the hybrid's side are not "
                   "exactly the ceiling priced as tax and fine")
    if sides["H1"]["excl_b"]:
        bad.append("an H1 interval excludes zero in the hybrid's favour")
    if sides["H5"]["mean_a"] != ["pis_cofins.fine_only"]:
        bad.append("the repricings with the H5 mean on the floor's side are not "
                   "exactly PIS and COFINS priced as the fine alone")
    if sides["H5"]["excl_a"]:
        bad.append("an H5 interval excludes zero in the floor's favour")
    if any(sides[x]["mean_zero"] for x in ("H1", "H5")):
        bad.append("an H1 or H5 mean is exactly zero under a repricing")
    m1 = h["sign_change"]["H1"]["sign_change_multiplier"]
    if m1 is not None:
        for r in alt:
            if (r["hypotheses"]["H1"]["point"] > 0) != (r["multiplier"] > m1):
                bad.append(f"H1 mean under {r['key']} is not on the side its "
                           "multiplier puts it relative to the sign change")
    if any(r["h1_break_even_fp_price_brl"] is None
           for k, r in by.items() if k.endswith("tax_and_fine")):
        bad.append("H1 has no break-even false-positive price under a tax-and-fine reading")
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
        stale = [rel(p) for p, s in outs.items() if not p.exists() or p.read_text() != s]
        if stale:
            print("stale: " + ", ".join(stale))
            return 1
        print("posthoc tax base: committed outputs are current")
        return 0
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for p, s in outs.items():
        p.write_text(s)
        print(f"wrote {rel(p)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
