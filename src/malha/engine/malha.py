"""L3 — malha rules: cross-filing consistency between ECD, EFD-Contribuições
and the document store. This is the Receita's own cross-check logic, mapped
rule-by-rule; every rule id is stable and citable in findings.

Implemented for v0 (per COVERAGE.md):
- MALHA-PART-0150: ECD 0150 vs EFD 0150 — same COD_PART must carry identical
  CNPJ, NOME and IE.
- MALHA-DOC-POST: every EFD C100 sale doc (IND_OPER=0) must have at least one
  I250 line citing it via NUM_ARQ; every purchase C100 must have a posting
  citing it. (The postings' doc-ids are also rendered into NF-e XML ids.)
- MALHA-DOC-VAL: when a C100 and its citing postings coexist, posted amount
  must equal the C100 VL_DOC.
- MALHA-APUR-BASE: M200/M600 total-contribuicao bases must equal the PIS/COFINS
  accrual postings (despesa accounts), i.e. apuração consistent with books.
"""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal, InvalidOperation

from ..records import parse_file

D = Decimal


def _dec(s: str) -> Decimal:
    try:
        return D(s.replace(",", "."))
    except (InvalidOperation, AttributeError, TypeError):
        return D(0)


def _index_0150(recs, fields_map):
    out = {}
    for rec in recs:
        if rec.reg != "0150":
            continue
        f = rec.fields
        cod_part = f[0]
        out[cod_part] = {k: (f[i] if i < len(f) else "") for k, i in fields_map.items()}
    return out


def run(ecd_text: str, efd_text: str, postings_text: str) -> list[dict]:
    ecd = parse_file(ecd_text)
    efd = parse_file(efd_text)
    findings: list[dict] = []

    # ---- MALHA-PART-0150 ----
    # ECD 0150: COD_PART,NOME,COD_PAIS,CNPJ,CPF,NIT,UF,IE,IE_ST,COD_MUN,IM,SUFRAMA
    # EFD 0150: COD_PART,NOME,COD_PAIS,CNPJ,CPF,IE,COD_MUN,SUFRAMA,END,NUM,COMPL,BAIRRO
    ecd_parts = _index_0150(ecd, {"nome": 1, "cnpj": 3, "ie": 7})
    efd_parts = _index_0150(efd, {"nome": 1, "cnpj": 3, "ie": 5})
    for cod, ep in efd_parts.items():
        cp = ecd_parts.get(cod)
        if cp is None:
            findings.append({"rule_id": "MALHA-PART-0150", "file": "efd_contrib.txt",
                             "record": "0150", "key": cod,
                             "detail": f"participant {cod} in EFD but missing in ECD"})
            continue
        for fld in ("nome", "cnpj", "ie"):
            if ep[fld] != cp[fld]:
                findings.append({"rule_id": "MALHA-PART-0150", "file": "efd_contrib.txt",
                                 "record": "0150", "key": cod,
                                 "detail": f"{cod}.{fld}: EFD {ep[fld]!r} != ECD {cp[fld]!r}"})

    # ---- postings index: doc_id -> posted debit total on revenue/estoque ----
    # postings.jsonl lines are the agent-visible ledger; a doc with no citing
    # posting is unrecorded.
    import json
    doc_lines: dict[str, list[dict]] = defaultdict(list)
    for ln in postings_text.splitlines():
        if not ln.strip():
            continue
        p = json.loads(ln)
        did = p.get("doc_id")
        if did:
            for line in p["lines"]:
                doc_lines[did].append({**line, "num_lcto": p["num_lcto"]})

    # ---- MALHA-DOC-POST / MALHA-DOC-VAL ----
    for rec in efd:
        if rec.reg != "C100":
            continue
        num_doc, vl_doc = rec.fields[6], _dec(rec.fields[10])
        citing = [l for did, lines in doc_lines.items() for l in lines
                  if l.get("num_arq", "").endswith(num_doc) or did.endswith(num_doc)]
        if not citing:
            findings.append({"rule_id": "MALHA-DOC-POST", "file": "efd_contrib.txt",
                             "line": rec.line, "record": "C100", "key": num_doc,
                             "detail": f"doc {num_doc} has no posting citing it"})
            continue
        # the debit side equals vl_doc + credits for purchases; for sales the
        # clientes debit equals vl_doc. Compare against min posted debit line
        # equal to vl_doc OR sum of the doc-linked debits — v0: flag when no
        # citing line carries vl_doc exactly.
        if not any(_dec(str(l["vl"])) == vl_doc for l in citing):
            findings.append({"rule_id": "MALHA-DOC-VAL", "file": "efd_contrib.txt",
                             "line": rec.line, "record": "C100", "key": num_doc,
                             "detail": f"doc {num_doc} VL_DOC {vl_doc} has no posting line of equal value"})

    # ---- MALHA-DOC-DUP: same doc re-posted under an identical lançamento ----
    # aux postings (payment, CMV) legitimately share doc_id but differ in
    # content — the signal is two lançamentos with the SAME line multiset.
    by_sig: dict[tuple, list[str]] = defaultdict(list)
    for ln in postings_text.splitlines():
        if not ln.strip():
            continue
        p = json.loads(ln)
        if not p.get("doc_id"):
            continue
        sig = (p["doc_id"], frozenset(
            (l["cod_cta"], l["dc"], str(l["vl"])) for l in p["lines"]))
        by_sig[sig].append(p["num_lcto"])
    for (did, _), nums in by_sig.items():
        if len(nums) > 1:
            findings.append({"rule_id": "MALHA-DOC-DUP", "file": "postings.jsonl",
                             "record": "LCTO", "key": did,
                             "detail": f"doc {did} posted by identical lançamentos {sorted(nums)}"})

    # ---- MALHA-APUR-BASE: M200/M600 totals vs accrual postings ----
    m200 = next((r for r in efd if r.reg == "M200"), None)
    m600 = next((r for r in efd if r.reg == "M600"), None)
    accr = defaultdict(lambda: D(0))
    for ln in postings_text.splitlines():
        if not ln.strip():
            continue
        p = json.loads(ln)
        for line in p["lines"]:
            if line["cod_cta"].startswith("4.02.06") and line["dc"] == "D":
                accr["pis"] += _dec(str(line["vl"]))
            if line["cod_cta"].startswith("4.02.07") and line["dc"] == "D":
                accr["cof"] += _dec(str(line["vl"]))
    if m200:
        declared = _dec(m200.fields[0])
        if declared != accr["pis"]:
            findings.append({"rule_id": "MALHA-APUR-BASE", "file": "efd_contrib.txt",
                             "line": m200.line, "record": "M200", "key": "pis",
                             "detail": f"M200 contribuição {declared} != PIS accruals {accr['pis']}"})
    if m600:
        declared = _dec(m600.fields[0])
        if declared != accr["cof"]:
            findings.append({"rule_id": "MALHA-APUR-BASE", "file": "efd_contrib.txt",
                             "line": m600.line, "record": "M600", "key": "cofins",
                             "detail": f"M600 contribuição {declared} != COFINS accruals {accr['cof']}"})

    # ---- MALHA-SEQ-GAP: NUM_LCTO sequence must be contiguous ----
    nums = sorted(int(r.fields[0]) for r in ecd
                  if r.reg == "I200" and r.fields and r.fields[0].isdigit())
    if nums:
        present = set(nums)
        missing = [n for n in range(nums[0], nums[-1] + 1) if n not in present]
        for n in missing:
            findings.append({"rule_id": "MALHA-SEQ-GAP", "file": "ecd.txt",
                             "record": "I200", "key": str(n),
                             "detail": f"num_lcto {n} ausente na sequência "
                                       f"{nums[0]}..{nums[-1]}"})
    return findings
