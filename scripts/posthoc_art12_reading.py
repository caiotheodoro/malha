"""POST HOC: the registered contrasts with the art. 12 fines read as the article states them.

    uv run python scripts/posthoc_art12_reading.py            # write the artifact
    uv run python scripts/posthoc_art12_reading.py --check    # fail if stale

Why this exists (docs/DECISIONS.md D099). D097 repriced the substantive term and
left the art. 12 pieces alone, calling them the statute. Three things in them
are not the article, and one is not the frozen contract either:

  1. Reduction. The frozen contract says the art. 12 reduction for a defect
     regularised before an official procedure is the default profile
     (CONTRACTS.md, "the 0.5 factor is the default profile"). The frozen loss
     defines that factor (`PRE_PROCEDURE_FACTOR`) and never applies it: every
     art. 12 piece is charged at the unreduced amount.
  2. The other reduction. The contract gives 0.25 for a defect corrected inside
     the deadline of a notice. The article says the fine is reduced TO 75%
     (Lei 8.218/1991, art. 12, paragrafo unico, II, as amended by Lei
     13.670/2018). The contract's figure is not used by any code.
  3. Period. Item I is 0.5% of the gross revenue of the period the bookkeeping
     refers to, for not meeting the presentation requirements; item II caps the
     5% at 1% of that revenue. The frozen loss charges item I once per missed
     defect and applies the cap per defect.

What is varied. A factor f on the art. 12 pieces (1 as registered, the two
factors of the paragrafo unico), and whether they are charged per missed defect
(as registered) or once per world: one presentation fine if any presentation
defect is missed, and the sum of the 5% pieces capped once. The P(autuacao)
term and the price of a false positive stay as registered, except in the joint
rows, which add the D097 tax-and-fine multipliers (imported, not retyped).

What it is NOT. Not a registered reading and not a corrected loss model. The
factor is not separable from a probability that the art. 12 fine is assessed at
all, which the frozen loss sets to one. "Per world" treats the ECD and the
EFD-Contribuicoes of a world as one filing with the annual revenue as its base;
the monthly EFD-Contribuicoes base is not in the committed rows. Which reading
of the article applies to which class is a legal judgment not made here and not
reviewed by a tax professional.

The frozen module is imported and never patched. At f = 1, per defect, m = 1 the
build asserts equality with `malha.eval.loss.defect_exposure` on every defect of
every row and reproduces each registered point and interval. Matching goes
through the registered scoring path (via `posthoc_tax_base.Scored`); statistics
through `build_v22_tables.paired_stats`. Committed rows only; no world is read.
The only typed figure is the 75% of the paragrafo unico, with its article.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from malha.eval import loss as LOSS

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/posthoc_art12_reading.py"
SCHEMA = "malha-v22-posthoc-art12-reading-1"
V22 = REPO / "results" / "v22"
OUT_DIR = V22 / "posthoc_art12"
OUT = OUT_DIR / "art12_reading.json"
SUMMARY = OUT_DIR / "SUMMARY.md"
PT = REPO / "paper" / "tables"
MACROS = PT / "v22_art12_macros.tex"
EPISODES = V22 / "episodes_v22.jsonl"
REGISTERED = V22 / "registered_analysis.json"
CONTRACTS = REPO / "CONTRACTS.md"
LOSS_SRC = REPO / "src" / "malha" / "eval" / "loss.py"
D = Decimal
ZERO, ONE = D(0), D(1)
CENT = D("0.01")
HYPS = ["H1", "H2", "H3", "H4", "H5"]
PROFILE = "neutral"

# What the frozen contract says, as substrings that must be present in it.
CONTRACT_DEFAULT = "so the **0.5 factor\nis the default profile**"
CONTRACT_INTIMACAO = "×0.25 when inside the intimação\ndeadline"
CONTRACT_PRESENTATION = "| presentation | 0.5% × receita_bruta_periodo |"

# The article. The one typed figure is INTIMACAO_FACTOR; the other factor is the
# frozen constant LOSS.PRE_PROCEDURE_FACTOR.
INTIMACAO_FACTOR = D("0.75")
STATUTE = {
    "article": "Lei 8.218/1991, art. 12 (wording of Lei 13.670/2018)",
    "source_url": ("https://www2.camara.leg.br/legin/fed/lei/1991/"
                   "lei-8218-29-agosto-1991-372129-normaatualizada-pl.html"),
    "source": "Camara dos Deputados, texto atualizado",
    "retrieved": "2026-12-01",
    "page_sha256": "ef63741afba81431acaeddaf7f70da151669de3146f3491bbdad99e74c67a7dd",
    "item_I": ("multa equivalente a 0,5% (meio por cento) do valor da receita bruta da "
               "pessoa jurídica no período a que se refere a escrituração aos que não "
               "atenderem aos requisitos para a apresentação dos registros e respectivos "
               "arquivos"),
    "item_II": ("multa equivalente a 5% (cinco por cento) sobre o valor da operação "
                "correspondente, limitada a 1% (um por cento) do valor da receita bruta da "
                "pessoa jurídica no período a que se refere a escrituração, aos que "
                "omitirem ou prestarem incorretamente as informações referentes aos "
                "registros e respectivos arquivos"),
    "paragrafo_unico": ("Para as pessoas jurídicas que utilizarem o Sistema Público de "
                        "Escrituração Digital, as multas de que tratam o caput deste artigo "
                        "serão reduzidas: I - à metade, quando a obrigação for cumprida após "
                        "o prazo, mas antes de qualquer procedimento de ofício; e II - a 75% "
                        "(setenta e cinco por cento), se a obrigação for cumprida no prazo "
                        "fixado em intimação."),
}
FACTORS = {
    "f100": (ONE, "unreduced"),
    "f075": (INTIMACAO_FACTOR, "reduced to 75% (par. un., II)"),
    "f050": (LOSS.PRE_PROCEDURE_FACTOR, "halved (par. un., I)"),
}
AGGS = {"per_defect": "per missed defect", "per_world": "once per world"}
ART12_BASES = ("presentation", "operation", "operation_plus_autuacao")
JOINT_TAUS = ("all_four", "irpj_csll", "pis_cofins")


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
# the frozen formula, split into its art. 12 piece and its P(autuacao) piece
# ---------------------------------------------------------------------------
def pieces(defect: dict, receita_bruta: Decimal, m: Decimal = ONE) -> tuple[str, Decimal, Decimal]:
    """(pricing basis, art. 12 piece, P(autuacao) piece), unrounded, neutral
    profile, with the D097 multiplier `m` on the second."""
    basis = LOSS.CLASS_PRICING.get(defect["defect_class"], "presentation")
    op = D(defect.get("params", {}).get("vl_doc", "0"))
    paut = LOSS.PROFILES[PROFILE]["p_autuacao_substantive"] * m * op * (ONE + LOSS.MULTA_AUTUACAO)
    if basis == "presentation":
        return basis, receita_bruta * LOSS.PRESENTATION_RATE, ZERO
    stat = min(op * LOSS.INCORRECT_RATE, receita_bruta * LOSS.INCORRECT_CAP_RATE)
    if basis == "operation":
        return basis, stat, ZERO
    if basis == "operation_plus_autuacao":
        return basis, stat, paut
    return basis, ZERO, paut


def exposure_per_defect(defect: dict, receita_bruta: Decimal, f: Decimal,
                        m: Decimal = ONE) -> Decimal:
    """The frozen `defect_exposure` with the art. 12 piece multiplied by `f`.
    At f = 1 and m = 1 it is that function."""
    _, a12, paut = pieces(defect, receita_bruta, m)
    return (f * a12 + paut).quantize(CENT)


def exposure_missed(missed: list[dict], receita_bruta: Decimal, f: Decimal, agg: str,
                    m: Decimal = ONE) -> Decimal:
    """Exposure of a set of missed defects of one world."""
    if agg == "per_defect":
        return sum((exposure_per_defect(d, receita_bruta, f, m) for d in missed), ZERO)
    assert agg == "per_world", agg
    any_pres = False
    op_sum = paut_sum = ZERO
    for d in missed:
        basis, _a12, paut = pieces(d, receita_bruta, m)
        paut_sum += paut
        if basis == "presentation":
            any_pres = True
        elif basis in ("operation", "operation_plus_autuacao"):
            op_sum += D(d.get("params", {}).get("vl_doc", "0")) * LOSS.INCORRECT_RATE
    a12 = min(op_sum, receita_bruta * LOSS.INCORRECT_CAP_RATE)
    if any_pres:
        a12 += receita_bruta * LOSS.PRESENTATION_RATE
    return (f * a12 + paut_sum).quantize(CENT)


def readings(TB) -> list[dict]:
    out = []
    for agg, alab in AGGS.items():
        for fk, (f, flab) in FACTORS.items():
            reg = fk == "f100" and agg == "per_defect"
            out.append({"key": "registered" if reg else f"{fk}.{agg}",
                        "label": ("as registered: unreduced, per missed defect" if reg
                                  else f"{flab}, {alab}"),
                        "factor": f, "aggregation": agg, "multiplier": ONE,
                        "tau_name": None})
    f, flab = FACTORS["f050"]
    for name in JOINT_TAUS:
        out.append({"key": f"f050.per_world.{name}",
                    "label": f"{flab}, once per world; principal {TB.TAUS[name][0]} (D097)",
                    "factor": f, "aggregation": "per_world",
                    "multiplier": TB.multiplier(name, "tax_and_fine"), "tau_name": name})
    return out


def analyse(episodes: Path = EPISODES, registered: Path = REGISTERED) -> dict:
    TB = _load("posthoc_tax_base")
    R = _load("build_v22_registered")
    T, B = R.T, R.B
    by_pool = R.load_pool_rows(episodes)
    reg = json.loads(registered.read_text())
    sc = TB.Scored(B, T)
    rework = T.PRIMARY_REWORK
    contract = CONTRACTS.read_text()
    for s in (CONTRACT_DEFAULT, CONTRACT_INTIMACAO, CONTRACT_PRESENTATION):
        assert s in contract, f"CONTRACTS.md no longer says: {s!r}"
    loss_src = LOSS_SRC.read_text()
    n_factor_uses = loss_src.count("PRE_PROCEDURE_FACTOR")
    assert n_factor_uses == 1, "the frozen loss now uses PRE_PROCEDURE_FACTOR"

    # identity with the frozen function at f = 1, per defect, m = 1
    n_checked = 0
    for rows in by_pool.values():
        for r in rows:
            rb = D(r["receita_bruta"])
            for d in r["defects"]:
                assert exposure_per_defect(d, rb, ONE) == LOSS.defect_exposure(d, rb, PROFILE)
                n_checked += 1

    specs = {}
    for h in HYPS:
        p = reg["hypotheses"][h]["primary"]
        classes = frozenset(T.SCAN_CLASSES) if p["slice"] == "scan_classes" else None
        assert p["slice"] in ("all", "scan_classes") and p["mode"] == "permissive", (h, p)
        specs[h] = {"a": p["a"], "b": p["b"], "pool": p["pool"], "noise": p["noise"],
                    "slice": p["slice"], "classes": classes}

    def world_means(rows, arm, noise, classes, f, agg, m, rw):
        cells: dict[int, list[Decimal]] = defaultdict(list)
        for r in rows:
            if r["arm"] == arm and r["noise"] == noise:
                missed, fp, _ = sc.parts(r, classes)
                cells[r["seed"]].append(
                    exposure_missed(missed, D(r["receita_bruta"]), f, agg, m) + rw * fp)
        return {s: sum(v, ZERO) / len(v) for s, v in cells.items()}

    def means(h, f, agg, m=ONE, rw=rework):
        s = specs[h]
        rows = by_pool[s["pool"]]
        return (world_means(rows, s["a"], s["noise"], s["classes"], f, agg, m, rw),
                world_means(rows, s["b"], s["noise"], s["classes"], f, agg, m, rw))

    def contrast(h, f, agg, m):
        s = specs[h]
        am, bm = means(h, f, agg, m)
        strata = {sd: v for (nz, sd), v in T.world_strata(by_pool[s["pool"]]).items()
                  if nz == s["noise"]}
        st = T.paired_stats(am, bm, strata)
        assert st is not None, h
        n = st["n_worlds"]
        return {"point": st["point"], "ci95": st["ci95"], "n_worlds": n,
                "n_b_cheaper": st["n_positive"], "n_a_cheaper": st["n_negative"],
                "n_tied": n - st["n_nonzero"], "excludes_zero": st["excludes_zero"],
                "mean_a": float(sum(am.values(), ZERO) / len(am)),
                "mean_b": float(sum(bm.values(), ZERO) / len(bm)),
                "decision": R.decide(h, st)}

    out_readings = []
    for rd in readings(TB):
        hyp = {}
        for h in HYPS:
            c = contrast(h, rd["factor"], rd["aggregation"], rd["multiplier"])
            p = reg["hypotheses"][h]["primary"]
            reg_dec = R.decide(h, p)
            if rd["key"] == "registered":
                assert abs(c["point"] - p["point"]) < 1e-6 and c["ci95"] == p["ci95"], h
                assert c["decision"] == reg_dec
            hyp[h] = {**c, "same_reading_as_registered": c["decision"] == reg_dec}
        out_readings.append({
            "key": rd["key"], "label": rd["label"], "factor": float(rd["factor"]),
            "aggregation": rd["aggregation"], "multiplier": float(rd["multiplier"]),
            "tau_name": rd["tau_name"],
            "status": "registered" if rd["key"] == "registered" else "post_hoc",
            "hypotheses": hyp})

    # the mean as a function of f, per defect: linear up to cent rounding
    sign = {}
    for h in HYPS:
        d0 = float(TB._mean_diff(*means(h, ZERO, "per_defect")))
        d1 = float(TB._mean_diff(*means(h, ONE, "per_defect")))
        sign[h] = {"delta_at_factor_0": d0, "delta_at_factor_1": d1,
                   "sign_change_factor":
                       d0 / (d0 - d1) if (d0 > 0) != (d1 > 0) and d0 != d1 else None}

    # what the art. 12 pieces are in the injected exposure, and where the period binds
    comp = {}
    for pool, rows in sorted(by_pool.items()):
        first: dict[int, dict] = {}
        for r in rows:
            first.setdefault(r["seed"], r)
        tot = a12_tot = pres_tot = per_world_tot = ZERO
        n_pres = n_a12 = n_cap = 0
        multi_pres = agg_changes = 0
        for _seed, r in sorted(first.items()):
            rb = D(r["receita_bruta"])
            pres = 0
            for d in r["defects"]:
                basis, a12, _ = pieces(d, rb)
                tot += exposure_per_defect(d, rb, ONE)
                a12_tot += a12
                if basis == "presentation":
                    pres += 1
                    pres_tot += a12
                elif basis in ART12_BASES:
                    n_cap += a12 == rb * LOSS.INCORRECT_CAP_RATE
                n_a12 += basis in ART12_BASES
            n_pres += pres
            multi_pres += pres > 1
            pw = exposure_missed(r["defects"], rb, ONE, "per_world")
            pd = exposure_missed(r["defects"], rb, ONE, "per_defect")
            assert pw <= pd + CENT * len(r["defects"])
            agg_changes += (pd - pw) > CENT * len(r["defects"])
            per_world_tot += pw
        comp[pool] = {
            "worlds": len(first),
            "defects": sum(len(r["defects"]) for r in first.values()),
            "defects_with_an_art12_piece": n_a12,
            "presentation_defects": n_pres,
            "defects_where_the_1pct_cap_binds": n_cap,
            "exposure_registered_brl": float(tot),
            "exposure_in_art12_pieces_brl": float(a12_tot),
            "share_in_art12_pieces": round(float(a12_tot / tot), 4),
            "exposure_in_presentation_fines_brl": float(pres_tot),
            "share_in_presentation_fines": round(float(pres_tot / tot), 4),
            "worlds_with_more_than_one_presentation_defect": multi_pres,
            "worlds_where_once_per_world_lowers_the_injected_exposure": agg_changes,
            "exposure_once_per_world_brl": float(per_world_tot)}

    return {
        "schema": SCHEMA, "generated_by": SCRIPT, "status": "post_hoc",
        "decision_entry": "docs/DECISIONS.md D099",
        "not_a_registered_reading": (
            "No registered point, interval or decision is changed "
            "(registered_analysis.json). The readings were chosen after the registered "
            "results and the D097 repricing were seen; they reprice committed rows and "
            "run no episode."),
        "inputs": {
            "episodes": {"path": rel(episodes), "sha256": sha256_file(episodes)},
            "registered_analysis": {"path": rel(registered),
                                    "sha256": sha256_file(registered)},
            "contract": {"path": rel(CONTRACTS), "sha256": sha256_file(CONTRACTS)},
            "frozen_loss": {"path": rel(LOSS_SRC), "sha256": sha256_file(LOSS_SRC)}},
        "statute": STATUTE,
        "contract_versus_code_versus_statute": {
            "contract_default": " ".join(CONTRACT_DEFAULT.split()),
            "contract_intimacao": " ".join(CONTRACT_INTIMACAO.split()),
            "contract_presentation_row": CONTRACT_PRESENTATION,
            "frozen_constant": "PRE_PROCEDURE_FACTOR",
            "frozen_constant_value": float(LOSS.PRE_PROCEDURE_FACTOR),
            "occurrences_of_the_constant_in_the_frozen_loss": n_factor_uses,
            "the_constant_is_applied_by_the_frozen_loss": n_factor_uses > 1,
            "statute_intimacao_factor": float(INTIMACAO_FACTOR),
            "contract_intimacao_factor_matches_statute":
                CONTRACT_INTIMACAO.startswith(f"×{INTIMACAO_FACTOR} "),
            "defects_checked_equal_at_factor_1": n_checked},
        "what_is_varied": (
            "A factor f on the art. 12 pieces (presentation; the 5% of the operation with "
            "its 1% cap, alone or inside operation_plus_autuacao) and whether they are "
            "charged per missed defect or once per world. The P_aut term and the "
            "false-positive price are as registered; the joint rows multiply the P_aut "
            "term by the D097 tax-and-fine multiplier."),
        "classes_with_an_art12_piece": {c: b for c, b in sorted(LOSS.CLASS_PRICING.items())
                                        if b in ART12_BASES},
        "factors": {k: {"factor": float(f), "label": lab} for k, (f, lab) in FACTORS.items()},
        "hypotheses": {h: {k: v for k, v in specs[h].items() if k != "classes"}
                       for h in HYPS},
        "readings": out_readings,
        "sign_change": sign,
        "exposure_composition": comp,
        "limits": [
            ("Post hoc: the readings were chosen after the registered results and the D097 "
             "repricing were seen."),
            ("The factor is not separable from a probability that the art. 12 fine is "
             "assessed. The frozen loss prices that probability at one and P(autuacao) at "
             "0.05 to 0.40; no reading here changes that asymmetry except through f."),
            ("Which reduction applies to a defect that was filed and then found is a "
             "legal judgment not made here: both factors of the paragrafo unico are "
             "applied to every class with an art. 12 piece."),
            ("'Once per world' treats the ECD and the EFD-Contribuicoes of a world as one "
             "filing with the annual revenue as base. Two filings would give up to two "
             "presentation fines; a monthly EFD-Contribuicoes base, which the committed "
             "rows do not carry, would lower the fine on that file."),
            ("Whether the art. 12, II fine is charged together with the 75% fine on the "
             "same operation is not examined."),
            ("The price of a false positive is held at the registered R$250."),
            ("Only the five registered primary contrasts of v2.2 are repriced. The "
             "legacy-pool (v1, v2, v2.1) tables use the same art. 12 pieces and were not."),
            ("Not reviewed by a tax professional."),
        ],
    }


# ---------------------------------------------------------------------------
# rendering
# ---------------------------------------------------------------------------
def _by_key(h: dict) -> dict[str, dict]:
    return {r["key"]: r for r in h["readings"]}


def summary_md(h: dict) -> str:
    TB = _load("posthoc_tax_base")
    c = h["contract_versus_code_versus_statute"]
    st = h["statute"]
    L = [
        "# Post hoc: the registered contrasts with the art. 12 fines read as the article states them (D099)",
        "",
        (f"Generated by `{SCRIPT}` from committed rows; no world is read and no episode "
         "is run. Nothing here is a registered reading."),
        "",
        "## Contract, code and article",
        "",
        "| | says |",
        "|---|---|",
        f"| frozen contract, default | \"{c['contract_default']}\" |",
        (f"| frozen loss | defines `{c['frozen_constant']}` = {c['frozen_constant_value']:g}; "
         f"the name occurs {c['occurrences_of_the_constant_in_the_frozen_loss']} time(s) in "
         f"`{h['inputs']['frozen_loss']['path']}`, so it is "
         f"{'applied' if c['the_constant_is_applied_by_the_frozen_loss'] else 'never applied'} |"),
        f"| frozen contract, notice deadline | \"{c['contract_intimacao']}\" |",
        f"| article, notice deadline | \"II - a 75% (setenta e cinco por cento), se a obrigação for cumprida no prazo fixado em intimação\": factor {c['statute_intimacao_factor']:g} |",
        f"| frozen contract, presentation | `{c['contract_presentation_row']}` |",
        f"| article, item I | \"{st['item_I']}\" |",
        f"| article, item II | \"{st['item_II']}\" |",
        "",
        (f"Article text: {st['article']}; {st['source']}, <{st['source_url']}>, retrieved "
         f"{st['retrieved']}, page SHA-256 `{st['page_sha256']}`."),
        "",
        "Classes with an art. 12 piece: "
        + ", ".join(f"`{k}`" for k in sorted(h["classes_with_an_art12_piece"])) + ".",
        "",
        "## The registered contrasts under each reading",
        "",
        ("Delta = EL(a) - EL(b), BRL per world, FP price R$250; positive means b is cheaper. "
         "m is the D097 multiplier on the P_aut term (1 = registered)."),
        "",
        "| reading | f | m | "
        + " | ".join(f"{x} ({h['hypotheses'][x]['a']} - {h['hypotheses'][x]['b']})"
                     for x in HYPS) + " |",
        "|---|---|---|" + "---|" * len(HYPS)]
    for r in h["readings"]:
        L.append(f"| {r['label']} | {r['factor']:g} | {r['multiplier']:.4f} | "
                 + " | ".join(f"{TB._ci(r['hypotheses'][x])} "
                              f"{TB._dec(r['hypotheses'][x]['decision'])}" for x in HYPS)
                 + " |")
    L += ["", "## Per world", "",
          "| reading | " + " | ".join(f"{x}: b / a cheaper / tied" for x in HYPS) + " |",
          "|---|" + "---|" * len(HYPS)]
    for r in h["readings"]:
        L.append(f"| {r['label']} | "
                 + " | ".join(f"{c['n_b_cheaper']} / {c['n_a_cheaper']} / {c['n_tied']}"
                              for c in (r["hypotheses"][x] for x in HYPS)) + " |")
    L += ["", "## The mean as the art. 12 factor goes to zero (per missed defect)", "",
          "The mean is linear in f up to cent rounding, so two evaluations fix a crossing.",
          "", "| hypothesis | Delta at f = 0 | Delta at f = 1 | f at which the mean is zero |",
          "|---|---|---|---|"]
    for x in HYPS:
        s = h["sign_change"][x]
        ff = s["sign_change_factor"]
        L.append(f"| {x} | {TB._f(s['delta_at_factor_0'])} | {TB._f(s['delta_at_factor_1'])} | "
                 f"{'no crossing' if ff is None else f'{ff:.3f}'} |")
    L += ["", "## What the art. 12 pieces are in the injected exposure", "",
          ("| pool | worlds | defects | with an art. 12 piece | presentation | 1% cap binds "
           "| exposure as registered, BRL | in art. 12 pieces | in presentation fines "
           "| worlds with more than one presentation defect | worlds where once per world "
           "is lower | exposure once per world, BRL |"),
          "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for pool, c in sorted(h["exposure_composition"].items()):
        L.append(f"| `{pool}` | {c['worlds']} | {c['defects']} | "
                 f"{c['defects_with_an_art12_piece']} | {c['presentation_defects']} | "
                 f"{c['defects_where_the_1pct_cap_binds']} | "
                 f"{c['exposure_registered_brl']:,.0f} | "
                 f"{c['share_in_art12_pieces'] * 100:.1f}% | "
                 f"{c['share_in_presentation_fines'] * 100:.1f}% | "
                 f"{c['worlds_with_more_than_one_presentation_defect']} | "
                 f"{c['worlds_where_once_per_world_lowers_the_injected_exposure']} | "
                 f"{c['exposure_once_per_world_brl']:,.0f} |")
    L += ["", "## Limits", ""] + [f"- {x}" for x in h["limits"]] + [""]
    return "\n".join(L)


def art12_only(h: dict) -> list[dict]:
    """The post hoc readings that change the art. 12 pieces and nothing else."""
    return [r for r in h["readings"] if r["key"] != "registered" and r["tau_name"] is None]


def macros_tex(h: dict) -> str:
    TB = _load("posthoc_tax_base")
    by = _by_key(h)
    only = art12_only(h)
    comp = h["exposure_composition"]
    pis = by["f050.per_world.pis_cofins"]["hypotheses"]
    half = by["f050.per_world"]["hypotheses"]
    mm: dict[str, object] = {
        "NArtOnly": len(only),
        "NKeptAll": sum(all(c["same_reading_as_registered"] for c in r["hypotheses"].values())
                        for r in only),
        "ShareRegen": f"{comp['v22']['share_in_art12_pieces'] * 100:.0f}",
        "SharePresRegen": f"{comp['v22']['share_in_presentation_fines'] * 100:.0f}",
        "HoneHalfDelta": TB._tn(half["H1"]["point"]), "HoneHalfCI": TB._tci(half["H1"]),
        "HfiveHalfDelta": TB._tn(half["H5"]["point"]), "HfiveHalfCI": TB._tci(half["H5"]),
        "HonePisDelta": TB._tn(pis["H1"]["point"]), "HonePisCI": TB._tci(pis["H1"]),
        "HonePisVerdict": TB._dec(pis["H1"]["decision"]),
        "HfivePisDelta": TB._tn(pis["H5"]["point"]), "HfivePisCI": TB._tci(pis["H5"]),
        "HfivePisVerdict": TB._dec(pis["H5"]["decision"]),
    }
    lines = [(f"% auto-generated by {SCRIPT} from {rel(OUT)} — do not hand-edit "
              "(one macro per figure; all post hoc, D099)")]
    lines += [f"\\newcommand{{\\vat{k}}}{{{v}}}" for k, v in mm.items()]
    return "\n".join(lines) + "\n"


def guards(h: dict) -> list[str]:
    """The paper states directions. If a rebuild changes one, stop instead of
    printing prose the numbers no longer support."""
    by = _by_key(h)
    bad = []
    c = h["contract_versus_code_versus_statute"]
    if c["the_constant_is_applied_by_the_frozen_loss"]:
        bad.append("the frozen loss applies the reduction factor")
    if c["contract_intimacao_factor_matches_statute"]:
        bad.append("the contract's notice-deadline factor is the article's")
    for r in art12_only(h):
        for x, cell in r["hypotheses"].items():
            if not cell["same_reading_as_registered"]:
                bad.append(f"{x} changes reading under {r['key']}")
    pis = by["f050.per_world.pis_cofins"]["hypotheses"]
    if pis["H1"]["decision"] != "opposite_direction":
        bad.append("H1 at the PIS+COFINS principal, halved once per world, no longer "
                   "favours the floor")
    if pis["H5"]["decision"] != "not_resolved":
        bad.append("H5 at the PIS+COFINS principal, halved once per world, is no longer "
                   "unresolved")
    for k in ("f050.per_world.all_four", "f050.per_world.irpj_csll"):
        if by[k]["hypotheses"]["H1"]["decision"] != "not_resolved":
            bad.append(f"H1 under {k} is no longer unresolved")
        if by[k]["hypotheses"]["H5"]["decision"] != "supported_direction":
            bad.append(f"H5 under {k} no longer keeps the registered reading")
    for r in h["readings"]:
        if r["tau_name"] is not None:
            for x in ("H2", "H3", "H4"):
                if not r["hypotheses"][x]["same_reading_as_registered"]:
                    bad.append(f"{x} changes reading under {r['key']}")
    if not any(v["worlds_where_once_per_world_lowers_the_injected_exposure"]
               for v in h["exposure_composition"].values()):
        bad.append("once per world never differs from per defect on the injected defects")
    return bad


def outputs() -> dict[Path, str]:
    h = analyse()
    bad = guards(h)
    if bad:
        raise SystemExit("prose guard: " + "; ".join(bad))
    return {OUT: json.dumps(h, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
            SUMMARY: summary_md(h), MACROS: macros_tex(h)}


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
        print("posthoc art. 12 reading: committed outputs are current")
        return 0
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for p, s in outs.items():
        p.write_text(s)
        print(f"wrote {rel(p)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
