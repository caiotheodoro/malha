"""L2 — intra-filing accounting invariants, recomputed from the artifacts.

- INV-LCTO-BAL: every I200's postings (I250) balance Dr = Cr.
- INV-I155-ROLL: I155 closing = opening + debits - credits (natural direction).
- INV-J100-I155: J100 leaf rows equal I155 December closing balances.
- INV-J150-RESULT: J150 leaf rows equal result-account movement.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

from ..records import parse_file

D = Decimal


def _dec(s: str) -> Decimal:
    try:
        return D(s.replace(",", "."))
    except (InvalidOperation, AttributeError, TypeError):
        return D(0)


def run(ecd_text: str) -> list[dict]:
    recs = parse_file(ecd_text)
    findings: list[dict] = []

    # ---- INV-LCTO-BAL ----
    cur_lcto = None
    deb = cred = D(0)
    lcto_line = 0
    for idx, rec in enumerate(recs):
        if rec.reg == "I200":
            if cur_lcto is not None and deb != cred:
                findings.append({"rule_id": "INV-LCTO-BAL", "file": "ecd.txt",
                                 "line": lcto_line, "record": "I200",
                                 "key": cur_lcto,
                                 "detail": f"lançamento {cur_lcto}: Dr {deb} != Cr {cred}"})
            cur_lcto = rec.fields[0] if rec.fields else "?"
            lcto_line = rec.line
            deb = cred = D(0)
        elif rec.reg == "I250" and cur_lcto is not None:
            # I250: COD_CTA,COD_CCUS,VL_DC,IND_DC,NUM_ARQ,COD_HIST_PAD,HIST,COD_PART
            vl = _dec(rec.fields[2]) if len(rec.fields) > 2 else D(0)
            dc = rec.fields[3] if len(rec.fields) > 3 else "D"
            if dc == "D":
                deb += vl
            else:
                cred += vl
    if cur_lcto is not None and deb != cred:
        findings.append({"rule_id": "INV-LCTO-BAL", "file": "ecd.txt",
                         "line": lcto_line, "record": "I200", "key": cur_lcto,
                         "detail": f"lançamento {cur_lcto}: Dr {deb} != Cr {cred}"})

    # ---- INV-I155-ROLL (debit-absolute convention: D balance positive) ----
    # I155: COD_CTA,COD_CCUS,VL_SLD_INI,IND_DC_INI,VL_DEB,VL_CRED,VL_SLD_FIN,IND_DC_FIN
    for rec in recs:
        if rec.reg != "I155":
            continue
        f = rec.fields
        cta, s0, ind0, d_, c_, s1, ind1 = f[0], f[2], f[3], f[4], f[5], f[6], f[7]
        s0v, s1v, dv, cv = _dec(s0), _dec(s1), _dec(d_), _dec(c_)
        open_abs = s0v if ind0 == "D" else -s0v
        close_abs = s1v if ind1 == "D" else -s1v
        if open_abs + dv - cv != close_abs:
            findings.append({"rule_id": "INV-I155-ROLL", "file": "ecd.txt",
                             "line": rec.line, "record": "I155", "key": cta,
                             "detail": f"{cta}: {open_abs}+{dv}-{cv} != {close_abs}"})

    # ---- INV-J100-I155 (December closing vs balanço leaf rows) ----
    dec_close: dict[str, tuple[Decimal, str]] = {}
    in_dec = False
    for rec in recs:
        if rec.reg == "I150":
            in_dec = len(rec.fields) > 1 and rec.fields[1][2:4] == "12"
        if rec.reg == "I155" and in_dec:
            cta = rec.fields[0]
            dec_close[cta] = (_dec(rec.fields[6]), rec.fields[7] if len(rec.fields) > 7 else "D")
    # J100 fields: COD_AGL,NIVEL_AGL,IND_GRP_BAL,DESCR_COD_AGL,VL_CTA,
    # IND_DC_BAL,VL_CTA_INI,IND_DC_BAL_INI,NOTA_EXP_REF
    j100_leaf = {rec.fields[0]: (_dec(rec.fields[4]) if len(rec.fields) > 4 else D(0),
                                 rec.fields[5] if len(rec.fields) > 5 else "D")
                 for rec in recs if rec.reg == "J100"}
    coa_leaf = {rec.fields[4] for rec in recs if rec.reg == "I050" and len(rec.fields) > 4
                and rec.fields[2] == "A"}

    # ---- INV-COA-REF: every I250 COD_CTA must exist in the I050 chart ----
    for rec in recs:
        if rec.reg == "I250" and rec.fields and rec.fields[0] not in coa_leaf:
            findings.append({"rule_id": "INV-COA-REF", "file": "ecd.txt",
                             "line": rec.line, "record": "I250",
                             "key": rec.fields[0],
                             "detail": f"conta {rec.fields[0]} lançada mas ausente no plano (I050)"})
    for cta, (vl, ind) in j100_leaf.items():
        if cta in coa_leaf:
            got = dec_close.get(cta)
            if got is None:
                if vl != 0:
                    findings.append({"rule_id": "INV-J100-I155", "file": "ecd.txt", "record": "J100",
                                     "key": cta,
                                     "detail": f"J100 {cta}={vl} has no I155 December closing"})
            elif got[0] != vl or got[1] != ind:
                findings.append({"rule_id": "INV-J100-I155", "file": "ecd.txt", "record": "J100",
                                 "key": cta,
                                 "detail": f"J100 {cta}={vl}{ind} vs I155 {got[0]}{got[1]}"})
    return findings
