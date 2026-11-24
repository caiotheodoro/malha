"""Ledger math: postings -> monthly balancetes (I150/I155) -> J100/J150 ->
apuração inputs for the EFD. Pure Decimal arithmetic; the invariants these
produce are exactly what engine/invariants.py re-checks.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from .company import Account
from .economy import Lancamento

D = Decimal


@dataclass
class MonthBalance:
    """One I155 row. Balances are stored signed in the account's natural
    direction (positive = nature side); IND flags derive from the sign."""

    cod_cta: str
    nature: str          # 'D' | 'C' — account's natural direction
    sld_ini: Decimal     # signed: >0 means natural-side balance
    deb: Decimal         # absolute debits in the month
    cred: Decimal        # absolute credits in the month
    sld_fin: Decimal     # signed

    @staticmethod
    def _flag(nature: str, signed: Decimal) -> str:
        opp = "C" if nature == "D" else "D"
        return nature if signed >= 0 else opp

    @property
    def ind_ini(self) -> str:
        return self._flag(self.nature, self.sld_ini)

    @property
    def ind_fin(self) -> str:
        return self._flag(self.nature, self.sld_fin)


def monthly_balances(
    lctos: list[Lancamento], accounts: list[Account], months: int, year: int
) -> list[tuple[tuple[date, date], list[MonthBalance]]]:
    """I150/I155 content: per month, per leaf account, opening/mov/closing."""
    from datetime import timedelta

    leaves = [a for a in accounts if a.ind_cta == "A"]
    nature = {a.cod_cta: a.ind_dc_default for a in leaves}
    bal: dict[str, Decimal] = {a.cod_cta: D(0) for a in leaves}
    out: list[tuple[tuple[date, date], list[MonthBalance]]] = []

    for m in range(1, months + 1):
        d_ini = date(year, m, 1)
        d_fin = date(year, m + 1, 1) - timedelta(days=1) if m < 12 else date(year, 12, 31)
        deb_tot = defaultdict(lambda: D(0))
        cred_tot = defaultdict(lambda: D(0))
        for lc in lctos:
            if lc.dt_lcto.year != year or lc.dt_lcto.month != m:
                continue
            for line in lc.lines:
                if line.dc == "D":
                    deb_tot[line.cod_cta] += line.vl
                else:
                    cred_tot[line.cod_cta] += line.vl
        rows: list[MonthBalance] = []
        for a in leaves:
            nat = nature[a.cod_cta]
            d_mov, c_mov = deb_tot[a.cod_cta], cred_tot[a.cod_cta]
            s0 = bal[a.cod_cta]
            delta = (d_mov - c_mov) if nat == "D" else (c_mov - d_mov)
            s1 = s0 + delta
            bal[a.cod_cta] = s1
            if s0 != 0 or d_mov != 0 or c_mov != 0:
                rows.append(MonthBalance(
                    cod_cta=a.cod_cta, nature=nat,
                    sld_ini=s0, deb=d_mov, cred=c_mov, sld_fin=s1,
                ))
        out.append(((d_ini, d_fin), rows))
    return out


def closing_balances(lctos: list[Lancamento], accounts: list[Account], year: int) -> dict[str, Decimal]:
    """Year-end signed balance per leaf account (D-nature positive)."""
    nature = {a.cod_cta: a.ind_dc_default for a in accounts if a.ind_cta == "A"}
    bal: dict[str, Decimal] = defaultdict(lambda: D(0))
    for lc in lctos:
        if lc.dt_lcto.year != year:
            continue
        for line in lc.lines:
            nat = nature.get(line.cod_cta, "D")
            bal[line.cod_cta] += line.vl if (line.dc == "D") == (nat == "D") else -line.vl
    return dict(bal)


def j100_rows(accounts: list[Account], closing: dict[str, Decimal]) -> list[dict]:
    """Balanço patrimonial: 2-level aglutinação over patrimonial accounts."""
    rows = []
    for a in accounts:
        if a.cod_nat not in ("01", "02", "03"):
            continue
        if a.ind_cta == "A":
            vl = closing.get(a.cod_cta, D(0))
            rows.append({
                "cod_agl": a.cod_cta, "nivel": a.nivel, "ind_grp": "A" if a.cod_nat == "01" else "D",
                "descr": a.cta, "vl": abs(vl),
                "ind_dc": a.ind_dc_default if vl >= 0 else ("C" if a.ind_dc_default == "D" else "D"),
            })
        else:
            leaves = [x for x in accounts if x.ind_cta == "A" and x.cod_cta.startswith(a.cod_cta + ".")]
            vl = sum((closing.get(x.cod_cta, D(0)) for x in leaves), D(0))
            rows.append({
                "cod_agl": a.cod_cta, "nivel": a.nivel, "ind_grp": "A" if a.cod_nat == "01" else "D",
                "descr": a.cta, "vl": abs(vl),
                "ind_dc": a.ind_dc_default if vl >= 0 else ("C" if a.ind_dc_default == "D" else "D"),
            })
    return rows


def j150_rows(accounts: list[Account], closing: dict[str, Decimal]) -> list[dict]:
    """DRE: result accounts (cod_nat 04)."""
    rows = []
    for a in accounts:
        if a.cod_nat != "04":
            continue
        if a.ind_cta == "A":
            vl = closing.get(a.cod_cta, D(0))
            rows.append({
                "cod_agl": a.cod_cta, "nivel": a.nivel, "descr": a.cta,
                "vl": abs(vl), "ind_vl": "R" if a.ind_dc_default == "C" else "D",
            })
        else:
            leaves = [x for x in accounts if x.ind_cta == "A" and x.cod_cta.startswith(a.cod_cta + ".")]
            vl = sum((closing.get(x.cod_cta, D(0)) for x in leaves), D(0))
            rows.append({
                "cod_agl": a.cod_cta, "nivel": a.nivel, "descr": a.cta,
                "vl": abs(vl), "ind_vl": "R" if a.ind_dc_default == "C" else "D",
            })
    return rows


def derive(lctos: list[Lancamento], docs: list[Doc],
           accounts: list[Account], year: int, months: int = 12) -> dict:
    """Derived structures from the (possibly mutated) ledger + docs.

    Called once on the clean world and again after defect injection so every
    artifact stays self-consistent except the intended break.
    """
    monthly = monthly_balances(lctos, accounts, months, year)
    closing = closing_balances(lctos, accounts, year)

    rev_ctas = {a.cod_cta for a in accounts if a.cod_nat == "04" and "Receita" in a.cta}
    receita = sum(
        (l.vl for lc in lctos for l in lc.lines
         if l.cod_cta in rev_ctas and l.dc == "C"), D(0))
    receita -= sum(
        (l.vl for lc in lctos for l in lc.lines
         if l.cod_cta in rev_ctas and l.dc == "D"), D(0))
    pis_dev = sum((l.vl for lc in lctos for l in lc.lines
                   if l.cod_cta.startswith("4.02.06") and l.dc == "D"), D(0))
    cof_dev = sum((l.vl for lc in lctos for l in lc.lines
                   if l.cod_cta.startswith("4.02.07") and l.dc == "D"), D(0))
    pis_bc = sum((d.vl_doc for d in docs if d.creditable), D(0))
    pis_cred = sum((d.pis_cred for d in docs if d.creditable), D(0))
    cof_cred = sum((d.cofins_cred for d in docs if d.creditable), D(0))
    apuracao = {
        "pis_bc_cred": pis_bc, "pis_cred_tot": pis_cred,
        "pis_cred_usado": min(pis_cred, pis_dev), "pis_devido": pis_dev,
        "cof_bc_cred": pis_bc, "cof_cred_tot": cof_cred,
        "cof_cred_usado": min(cof_cred, cof_dev), "cof_devido": cof_dev,
    }
    i355 = [
        {"cod_cta": a.cod_cta, "vl": closing.get(a.cod_cta, D(0)),
         "ind_dc": a.ind_dc_default}
        for a in accounts if a.cod_nat == "04" and a.ind_cta == "A"
    ]
    return {
        "balancetes": [
            ((p_ini, p_fin), [
                {"cod_cta": r.cod_cta, "sld_ini": r.sld_ini, "ind_ini": r.ind_ini,
                 "deb": r.deb, "cred": r.cred, "sld_fin": r.sld_fin,
                 "ind_fin": r.ind_fin, "nature": r.nature}
                for r in rows])
            for (p_ini, p_fin), rows in monthly],
        "closing": closing,
        "i355": i355,
        "j100": j100_rows(accounts, closing),
        "j150": j150_rows(accounts, closing),
        "apuracao": apuracao,
        "receita": receita,
    }
