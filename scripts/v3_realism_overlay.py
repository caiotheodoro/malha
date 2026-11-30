"""Proposed v3 generator texture corrections, as an overlay OUTSIDE `src/`.

Nothing here is the generator. `src/malha/forge/` is frozen at GEN_VERSION 2.2
(docs/DECISIONS.md D053) and is imported, never edited. This module holds the
candidate corrections for a future generator version as pure functions over the
`(docs, lctos)` stream that `forge.economy.simulate` returns, so that
`scripts/audit_generator_realism.py` can measure each texture diagnostic before
and after, and can run the frozen verifier stack, oracle and deterministic
floors on worlds built with the overlay. No pool world, no episode row and no
registered result is produced or changed by it. See docs/V3_GENERATOR_REALISM.md.

The five corrections (each one answers a texture mechanism of the audit):

  C1 net_of_credit   a credited purchase is booked net: stock/expense debit
                     = document value - credits, payable = document value.
                     2.2 books payable = value + credits, so every credited
                     document disagrees with its own ledger entry.
  C2 coherent_descr  the item description decides the tax treatment instead of
                     being drawn independently of it; service wording leaves
                     goods NF-e; one NCM heading per description.
  C3 travel_issuers  travel receipts are issued by hospitality / transport
                     participants, not by the goods suppliers.
  C4 period_bound    settlements dated after the period end stay open instead
                     of being booked in this year's ECD; lançamentos are
                     numbered in date order.
  C5 no_collateral   after an injector removes lançamentos, the survivors are
                     renumbered so the removal leaves no unlabelled gap.

The vocabulary split in C2 and the NCM headings are a PROPOSAL that needs a
fiscal reviewer (the input concept of Leis 10.637/2002 and 10.833/2003 is a
judgment call); the diagnostic they are measured by is consistency, not legal
correctness.
"""
from __future__ import annotations

import contextlib
import random
from decimal import Decimal

from malha.forge import generator as _generator
from malha.forge.company import Participant, gen_cnpj
from malha.forge.economy import PRODUCT_WORDS

D = Decimal
CORRECTIONS = ("net_of_credit", "coherent_descr", "travel_issuers", "period_bound")

# ---- C2 vocabulary (proposal; fiscal review required) ----
GOODS_INPUT = ["RESINA POLIETILENO", "PARAFUSO SEXTAVADO", "CABO FLEX 2.5MM",
               "EMBALAGEM PET 500ML", "CHAPA ACO 3MM", "TINTA EPOXI CINZA", "ROLAMENTO 6204"]
GOODS_CONSUMPTION = ["PAPEL A4 BRANCO", "OLEO LUBRIFICANTE", "GRAXA INDUSTRIAL",
                     "DISCO CORTE 7POL", "MOTOR ELETRICO 5CV"]
SERVICE_CREDITABLE = ["SERVICOS DE MANUTENCAO", "FRETE RODOVIARIO"]
SERVICE_NONCREDITABLE = ["CONSULTORIA TECNICA", "LICENCA SOFTWARE"]
SERVICE_WORDS = list(PRODUCT_WORDS[12:])
# 4-digit headings, to be checked against the TIPI by a reviewer before any use
NCM_BY_DESCR = {
    "RESINA POLIETILENO": "3901", "PARAFUSO SEXTAVADO": "7318", "PAPEL A4 BRANCO": "4802",
    "CABO FLEX 2.5MM": "8544", "OLEO LUBRIFICANTE": "2710", "EMBALAGEM PET 500ML": "3923",
    "MOTOR ELETRICO 5CV": "8501", "CHAPA ACO 3MM": "7208", "TINTA EPOXI CINZA": "3208",
    "ROLAMENTO 6204": "8482", "GRAXA INDUSTRIAL": "3403", "DISCO CORTE 7POL": "6804",
}
assert set(GOODS_INPUT + GOODS_CONSUMPTION) == set(PRODUCT_WORDS[:12]) == set(NCM_BY_DESCR)
assert set(SERVICE_CREDITABLE + SERVICE_NONCREDITABLE) == set(SERVICE_WORDS)

# ---- C3 participants ----
TRAVEL_ISSUERS = {
    "HOSPEDAGEM": ["Hotel Executivo Central Ltda", "Pousada Rota do Sol Ltda"],
    "PASSAGEM": ["Agência Voe Bem Viagens Ltda"],
    "REFEICAO": ["Restaurante Sabor da Praça Ltda", "Churrascaria Estrada Real Ltda"],
}


def net_of_credit(docs, lctos) -> None:
    """C1. Rebook every credited inbound document net of its credits."""
    by_id = {d.doc_id: d for d in docs}
    for lc in lctos:
        d = by_id.get(lc.doc_id)
        if d is None or not (d.pis_cred + d.cofins_cred):
            continue
        cred = d.pis_cred + d.cofins_cred
        gross, net = d.vl_doc + cred, d.vl_doc - cred
        accounts = {ln.cod_cta for ln in lc.lines}
        if "1.01.04" in accounts:                      # recognition entry
            for ln in lc.lines:
                if ln.cod_cta == "1.01.04":
                    continue
                if ln.dc == "D" and ln.vl == d.vl_doc:
                    ln.vl = net
                elif ln.dc == "C" and ln.vl == gross:
                    ln.vl = d.vl_doc
        elif accounts == {"4.02.01", "1.01.03"}:       # CMV pass-through, same ratio
            vl = (lc.lines[0].vl * net / d.vl_doc).quantize(D("0.01"))
            for ln in lc.lines:
                ln.vl = vl
        else:                                          # payment
            for ln in lc.lines:
                if ln.vl == gross:
                    ln.vl = d.vl_doc


def coherent_descr(docs, rng: random.Random) -> None:
    """C2. Description decides treatment; one NCM heading per description."""
    for d in docs:
        if d.kind == "nfe":
            allowed = (GOODS_INPUT + GOODS_CONSUMPTION if d.direction == "out"
                       else GOODS_INPUT if d.creditable else GOODS_CONSUMPTION)
        elif d.kind == "service":
            allowed = SERVICE_CREDITABLE if d.creditable else SERVICE_NONCREDITABLE
        else:
            continue
        for it in d.items:
            if it.descr not in allowed:
                it.descr = rng.choice(allowed)
            if d.kind == "nfe":
                it.ncm = NCM_BY_DESCR[it.descr]


def travel_issuers(docs, lctos, suppliers: list, rng: random.Random) -> None:
    """C3. Hospitality participants issue the travel receipts. Appends the new
    participants to `suppliers` in place (the caller's master-data list)."""
    pool: dict[str, list[str]] = {}
    n = len(suppliers)
    for word, names in TRAVEL_ISSUERS.items():
        for name in names:
            n += 1
            p = Participant(f"F{n:03d}", name, gen_cnpj(rng), "SP",
                            f"{rng.randrange(100_000_000, 999_999_999)}", "3550308")
            suppliers.append(p)
            pool.setdefault(word, []).append(p.cod_part)
    new_part: dict[str, str] = {}
    for d in docs:
        if d.kind != "travel":
            continue
        word = next(w for w in TRAVEL_ISSUERS if w in d.items[0].descr)
        d.cod_part = new_part[d.doc_id] = rng.choice(pool[word])
    for lc in lctos:
        if lc.doc_id in new_part:
            for ln in lc.lines:
                ln.cod_part = new_part[lc.doc_id]


def renumber(lctos) -> None:
    for i, lc in enumerate(lctos, 1):
        lc.num_lcto = f"{i:06d}"


def period_bound(lctos, year: int, months: int) -> list:
    """C4. Drop settlements dated after the period (the balance stays open),
    order by date, renumber. Returns the new list."""
    from datetime import date
    end = date(year, 12, 31) if months == 12 else date(year, months, 28)
    kept = sorted((lc for lc in lctos if lc.dt_lcto <= end), key=lambda lc: lc.dt_lcto)
    renumber(kept)
    return kept


def apply(docs, lctos, suppliers, year: int, months: int, seed_key: str,
          corrections=CORRECTIONS) -> list:
    """Apply the selected corrections in place; returns the lançamento list.
    Own RNG stream: the economy's draws are untouched."""
    rng = random.Random(f"{seed_key}:v3-realism")
    if "coherent_descr" in corrections:
        coherent_descr(docs, rng)
    if "travel_issuers" in corrections:
        travel_issuers(docs, lctos, suppliers, rng)
    if "net_of_credit" in corrections:
        net_of_credit(docs, lctos)
    if "period_bound" in corrections:
        lctos = period_bound(lctos, year, months)
    return lctos


def renumber_world(world: dict) -> None:
    """C5, on a built world dict: close the numbering after removals."""
    for i, lc in enumerate(world["lctos"], 1):
        lc["num_lcto"] = f"{i:06d}"


@contextlib.contextmanager
def overlay(corrections=CORRECTIONS):
    """Inside the block, `forge.generator.build_world` builds worlds whose
    economy went through `apply`. The frozen module object is patched for the
    duration of the block only and restored on exit."""
    original = _generator.simulate

    def simulate(rng, profile, customers, suppliers, year, months=12):
        docs, lctos, stats = original(rng, profile, customers, suppliers, year, months)
        lctos = apply(docs, lctos, suppliers, year, months, profile.cnpj, corrections)
        stats["n_lctos"] = len(lctos)
        return docs, lctos, stats

    _generator.simulate = simulate
    try:
        yield
    finally:
        _generator.simulate = original
