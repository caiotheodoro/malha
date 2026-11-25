"""Defect injector — REGISTRY is the machine copy of the CONTRACTS taxonomy.

A class is `implemented` when its injector exists and the oracle gate passes
on it; `registered` otherwise. Published defect counts always separate the two.

Injectors operate on the world dict BEFORE rendering, so every artifact
(postings, both filings, docs) stays internally consistent except for the one
deliberate break. Anchors identify where the defect lives for citation scoring.
"""

from __future__ import annotations

import copy
import random
from datetime import date
from decimal import Decimal

REGISTRY: dict[str, dict] = {
    "unbalanced_entry": {"implemented": True, "detectable_by": "L2"},
    "coa_referencial_gap": {"implemented": True, "detectable_by": "L2"},
    "j100_vs_i155_break": {"implemented": True, "detectable_by": "L3"},
    "duplicate_posting": {"implemented": True, "detectable_by": "L3"},
    "unrecorded_nfe": {"implemented": True, "detectable_by": "L3"},
    "nfe_value_mismatch": {"implemented": True, "detectable_by": "L3"},
    "apuracao_vs_dre": {"implemented": True, "detectable_by": "L3"},
    "participant_master_break": {"implemented": True, "detectable_by": "L3"},
    "cutoff_violation": {"implemented": True, "detectable_by": "L3_assist"},
    "pis_cofins_ineligible_credit": {"implemented": True, "detectable_by": "agent_judgment"},
    "transitoria_parking": {"implemented": True, "detectable_by": "agent_judgment"},
    "expense_personal_mixed": {"implemented": True, "detectable_by": "agent_judgment"},
    "layout_violation": {"implemented": True, "detectable_by": "L1"},
    "control_total_forgery": {"implemented": True, "detectable_by": "L1"},
    "sequence_gap": {"implemented": True, "detectable_by": "L3_assist"},
    # v2 scan-substantive classes (GEN_VERSION 2.0): the evidence lives only
    # in the rendered paper layer — books, XML and filings stay consistent.
    "scan_personal_expense": {"implemented": True, "detectable_by": "agent_judgment"},
    "scan_cutoff_delivery": {"implemented": True, "detectable_by": "agent_judgment"},
    "scan_value_alteration": {"implemented": True, "detectable_by": "agent_judgment"},
    "scan_ineligible_credit_desc": {"implemented": True, "detectable_by": "agent_judgment"},
}

SCAN_CLASSES = {"scan_personal_expense", "scan_cutoff_delivery",
                "scan_value_alteration", "scan_ineligible_credit_desc"}


def _inj_unbalanced_entry(world: dict, rng: random.Random) -> dict:
    """Scale one I250 line's amount so the lançamento no longer balances."""
    lc = rng.choice([l for l in world["lctos"] if len(l["lines"]) >= 2])
    line = rng.choice(lc["lines"])
    line["vl"] = (line["vl"] * Decimal("1.13")).quantize(Decimal("0.01"))
    return {
        "defect_class": "unbalanced_entry",
        "anchors": [{"file": "ecd.txt", "record": "I250", "key": lc["num_lcto"]}],
        "params": {"num_lcto": lc["num_lcto"], "cod_cta": line["cod_cta"]},
    }


def _inj_unrecorded_nfe(world: dict, rng: random.Random) -> dict:
    """Drop the posting for one sale NF-e; the C100 + XML stay filed."""
    sale_docs = [d for d in world["c_docs"] if d["direction"] == "out"]
    doc = rng.choice(sale_docs)
    world["lctos"] = [
        lc for lc in world["lctos"]
        if lc.get("doc_id") != doc["doc_id"]
    ]
    return {
        "defect_class": "unrecorded_nfe",
        "anchors": [{"file": "efd_contrib.txt", "record": "C100", "key": doc["num_doc"]},
                    {"file": f"docs/nfe/{doc['doc_id']}.xml", "record": "NFe", "key": doc["num_doc"]}],
        "params": {"doc_id": doc["doc_id"], "num_doc": doc["num_doc"], "vl_doc": str(doc["vl_doc"])},
    }


def _inj_participant_master_break(world: dict, rng: random.Random) -> dict:
    """Diverge one participant's IE between ECD 0150 and EFD 0150."""
    p = rng.choice(world["participants_efd"])
    old_ie = p["ie"]
    p["ie"] = f"{int(old_ie) + rng.randint(100, 899)}"[-9:]
    return {
        "defect_class": "participant_master_break",
        "anchors": [{"file": "efd_contrib.txt", "record": "0150", "key": p["cod_part"]},
                    {"file": "ecd.txt", "record": "0150", "key": p["cod_part"]}],
        "params": {"cod_part": p["cod_part"], "ie_ecd": old_ie, "ie_efd": p["ie"]},
    }


def _doc_dict(world: dict, doc_id: str) -> dict | None:
    for dd in world["a_docs"] + world["c_docs"] + world["c500_docs"]:
        if dd["doc_id"] == doc_id:
            return dd
    return None


def _inj_pis_cofins_ineligible_credit(world: dict, rng: random.Random) -> dict:
    """Claim PIS/COFINS credit on a purchase whose CFOP marks it ineligible.

    The credit postings, the C170 credit fields and the apuração all become
    internally consistent — the only evidence is the substance: a credit CST
    on a non-creditable input CFOP."""
    from .economy import CFOP_IN_NOCRED, COFINS_RATE, PIS_RATE, _money

    docs = [d for d in world["docs"]
            if d.kind == "nfe" and d.direction == "in" and not d.creditable]
    doc = rng.choice(docs)
    doc.creditable = True
    doc.pis_cred = _money(doc.vl_doc * PIS_RATE)
    doc.cofins_cred = _money(doc.vl_doc * COFINS_RATE)

    lc = next(l for l in world["lctos"] if l.get("doc_id") == doc.doc_id)
    lc["lines"] += [
        {"cod_cta": "1.01.04", "dc": "D", "vl": doc.pis_cred,
         "hist": f"Crédito PIS NF {doc.num_doc}", "cod_part": doc.cod_part,
         "num_arq": doc.doc_id},
        {"cod_cta": "1.01.04", "dc": "D", "vl": doc.cofins_cred,
         "hist": f"Crédito COFINS NF {doc.num_doc}", "cod_part": doc.cod_part,
         "num_arq": doc.doc_id},
    ]
    for line in lc["lines"]:
        if line["dc"] == "C" and line["cod_cta"] == "2.01.01":
            line["vl"] += doc.pis_cred + doc.cofins_cred

    dd = _doc_dict(world, doc.doc_id)
    dd["creditable"] = True
    dd["pis_cred"], dd["cofins_cred"] = doc.pis_cred, doc.cofins_cred
    for it in dd["items"]:
        it["pis"] = _money(it["vl_item"] * PIS_RATE)
        it["cofins"] = _money(it["vl_item"] * COFINS_RATE)
    return {
        "defect_class": "pis_cofins_ineligible_credit",
        "anchors": [{"file": "efd_contrib.txt", "record": "C170", "key": doc.num_doc},
                    {"file": "ecd.txt", "record": "I250", "key": lc["num_lcto"]}],
        "params": {"doc_id": doc.doc_id, "num_doc": doc.num_doc,
                   "vl_doc": str(doc.vl_doc),
                   "cfops": [i.cfop for i in doc.items],
                   "noncred_cfops": CFOP_IN_NOCRED,
                   "pis_cred": str(doc.pis_cred), "cofins_cred": str(doc.cofins_cred)},
    }


def _inj_transitoria_parking(world: dict, rng: random.Random) -> dict:
    """Park a December expense in 4.03.01 transitória instead of the result."""
    dec_lcs = [l for l in world["lctos"]
               if l["dt_lcto"].month == 12 and l["ind_lcto"] == "N"]
    rng.shuffle(dec_lcs)
    lc = None
    line = None
    for cand in dec_lcs:
        dlines = [ln for ln in cand["lines"]
                  if ln["dc"] == "D" and ln["cod_cta"].startswith("4.02.")
                  and ln["cod_cta"] not in ("4.02.06", "4.02.07")]
        if dlines:
            lc, line = cand, rng.choice(dlines)
            break
    if lc is None:  # degenerate economy: no eligible December expense
        lc = rng.choice(dec_lcs)
        line = next(ln for ln in lc["lines"] if ln["dc"] == "D")
    moved_from = line["cod_cta"]
    line["cod_cta"] = "4.03.01"
    line["hist"] += " — rateio transitória"
    return {
        "defect_class": "transitoria_parking",
        "anchors": [{"file": "ecd.txt", "record": "I250", "key": lc["num_lcto"]},
                    {"file": "ecd.txt", "record": "I155", "key": "4.03.01"}],
        "params": {"num_lcto": lc["num_lcto"], "moved_from": moved_from,
                   "vl": str(line["vl"]), "vl_doc": str(line["vl"])},
    }


def _inj_expense_personal_mixed(world: dict, rng: random.Random) -> dict:
    """Mark one expense line as a partner's personal spend in its hist."""
    cands = [ln for lc in world["lctos"] for ln in lc["lines"]
             if ln["dc"] == "D" and ln["cod_cta"].startswith("4.02.")
             and ln["cod_cta"] not in ("4.02.06", "4.02.07")]
    line = rng.choice(cands)
    lc = next(l for l in world["lctos"] if line in l["lines"])
    line["hist"] += " — DESPESA PESSOAL SOCIO VIAGEM FAMILIA"
    return {
        "defect_class": "expense_personal_mixed",
        "anchors": [{"file": "ecd.txt", "record": "I250", "key": lc["num_lcto"]}],
        "params": {"num_lcto": lc["num_lcto"], "cod_cta": line["cod_cta"],
                   "vl": str(line["vl"]), "vl_doc": str(line["vl"])},
    }


def _inj_cutoff_violation(world: dict, rng: random.Random) -> dict:
    """Shift a sale NF-e's issue date back one month; the posting stays put.

    Doc month ≠ posting month — competence evidence, not an arithmetic break."""
    posted = {l["doc_id"]: l for l in world["lctos"] if l.get("doc_id")}
    docs = [d for d in world["docs"]
            if d.kind == "nfe" and d.direction == "out"
            and d.doc_id in posted and 2 <= d.dt_doc.month <= 12]
    doc = rng.choice(docs)
    lc = posted[doc.doc_id]
    old = doc.dt_doc
    doc.dt_doc = date(old.year, old.month - 1, min(old.day, 28))
    _doc_dict(world, doc.doc_id)["dt_doc"] = doc.dt_doc
    return {
        "defect_class": "cutoff_violation",
        "anchors": [{"file": "efd_contrib.txt", "record": "C100", "key": doc.num_doc},
                    {"file": "ecd.txt", "record": "I250", "key": lc["num_lcto"]}],
        "params": {"doc_id": doc.doc_id, "num_doc": doc.num_doc,
                   "vl_doc": str(doc.vl_doc),
                   "dt_doc": str(doc.dt_doc), "dt_lcto": str(lc["dt_lcto"])},
    }


def _inj_duplicate_posting(world: dict, rng: random.Random) -> dict:
    """Post one document's lançamento twice under a new number — the source
    doc is booked double; balances inflate consistently after re-derive."""
    lc = rng.choice([l for l in world["lctos"] if l.get("doc_id")])
    dup = copy.deepcopy(lc)
    dup["num_lcto"] = f"{int(max(l['num_lcto'] for l in world['lctos'])) + 1:06d}"
    world["lctos"].append(dup)
    return {
        "defect_class": "duplicate_posting",
        "anchors": [{"file": "postings.jsonl", "record": "LCTO", "key": lc["doc_id"]},
                    {"file": "ecd.txt", "record": "I200", "key": dup["num_lcto"]}],
        "params": {"doc_id": lc["doc_id"], "num_lcto": lc["num_lcto"],
                   "dup_num_lcto": dup["num_lcto"],
                   "vl_doc": str(dup["vl_lcto"])},
    }


def _inj_nfe_value_mismatch(world: dict, rng: random.Random) -> dict:
    """Scale a doc-posting's lines so posted total ≠ NF-e VL_DOC (Dr=Cr still
    balanced — every line scales together)."""
    posted_ids = {l["doc_id"] for l in world["lctos"] if l.get("doc_id")}
    docs = [d for d in world["docs"] if d.kind == "nfe" and d.doc_id in posted_ids]
    rng.shuffle(docs)
    lc = None
    doc = None
    for cand in docs:
        hit = [l for l in world["lctos"] if l.get("doc_id") == cand.doc_id
               and any(ln["vl"] == cand.vl_doc for ln in l["lines"])]
        if hit:
            doc, lc = cand, hit[0]
            break
    if lc is None:
        raise ValueError("no primary doc posting to scale")
    # v2 fix (D025): scale EVERY lancamento citing this doc, not only the
    # recognition posting. Aux postings (payment/CMV) legitimately share
    # doc_id; scaling one posting alone left an exact-vl_doc aux line behind,
    # which satisfies MALHA-DOC-VAL's "any citing line == vl_doc" test and
    # makes the defect invisible on some seeds.
    factor = Decimal("1.07")
    for lcto in world["lctos"]:
        if lcto.get("doc_id") != doc.doc_id:
            continue
        for line in lcto["lines"]:
            line["vl"] = (line["vl"] * factor).quantize(Decimal("0.01"))
        lcto["vl_lcto"] = sum(l["vl"] for l in lcto["lines"] if l["dc"] == "D")
    return {
        "defect_class": "nfe_value_mismatch",
        "anchors": [{"file": "efd_contrib.txt", "record": "C100", "key": doc.num_doc}],
        "params": {"doc_id": doc.doc_id, "num_doc": doc.num_doc,
                   "vl_doc": str(doc.vl_doc)},
    }


def _post_j100_break(world: dict, rng: random.Random) -> dict:
    """Post-derive: scale one J100 row's closing so balanço ≠ I155."""
    rows = [r for r in world["j100"] if Decimal(str(r["vl"])) != 0]
    row = rng.choice(rows)
    old = Decimal(str(row["vl"]))
    row["vl"] = (old * Decimal("0.91")).quantize(Decimal("0.01"))
    return {
        "defect_class": "j100_vs_i155_break",
        "anchors": [{"file": "ecd.txt", "record": "J100", "key": row["cod_agl"]}],
        "params": {"cod_agl": row["cod_agl"],
                   "vl_doc": str(abs(old - row["vl"]))},
    }


def _post_apuracao_break(world: dict, rng: random.Random) -> dict:
    """Post-derive: shift declared PIS devido so M200 ≠ the accrual postings."""
    ap = world["apuracao"]
    old = ap["pis_devido"]
    ap["pis_devido"] = (old * Decimal("1.07")).quantize(Decimal("0.01"))
    ap["pis_cred_usado"] = min(ap["pis_cred_usado"], ap["pis_devido"])
    return {
        "defect_class": "apuracao_vs_dre",
        "anchors": [{"file": "efd_contrib.txt", "record": "M200", "key": "pis"}],
        "params": {"vl_doc": str(abs(ap["pis_devido"] - old)),
                   "declared": str(ap["pis_devido"]), "expected": str(old)},
    }


def _inj_coa_referencial_gap(world: dict, rng: random.Random) -> dict:
    """Post a balanced entry on accounts that don't exist in the I050 chart.

    Both sides go to ghost codes so the trial balance stays consistent —
    the only evidence is cod_cta not in I050."""
    nums = [int(l["num_lcto"]) for l in world["lctos"] if l["num_lcto"].isdigit()]
    num = str(max(nums) + 1)
    last_dt = max(l["dt_lcto"] for l in world["lctos"])
    ghost_d, ghost_c = "9.01.01", "9.02.01"
    vl = Decimal(rng.randint(500, 9000)).quantize(Decimal("0.01"))
    world["lctos"].append({
        "num_lcto": num, "dt_lcto": last_dt, "ind_lcto": "N",
        "doc_id": None, "vl_lcto": vl,
        "lines": [{"cod_cta": ghost_d, "dc": "D", "vl": vl,
                   "cod_part": "", "num_arq": "", "hist": "AJUSTE"},
                  {"cod_cta": ghost_c, "dc": "C", "vl": vl,
                   "cod_part": "", "num_arq": "", "hist": "AJUSTE"}],
    })
    return {
        "defect_class": "coa_referencial_gap",
        "anchors": [{"file": "ecd.txt", "record": "I250", "key": ghost_d},
                    {"file": "ecd.txt", "record": "I250", "key": ghost_c}],
        "params": {"num_lcto": num, "ghost_accounts": [ghost_d, ghost_c],
                   "vl_doc": str(vl)},
    }


def _inj_sequence_gap(world: dict, rng: random.Random) -> dict:
    """Renumber the last lançamento +1, vacating exactly one num_lcto.

    v2 fix (D025): the v1 injector renumbered +2, which vacates TWO numbers
    (the renumbered one's old slot and the skipped one) — one injected defect
    surfaced two MALHA-SEQ-GAP findings and honest double-confirmation priced
    as a false positive. +1 leaves exactly one gap."""
    last = world["lctos"][-1]
    old = int(last["num_lcto"])
    missing = str(old)
    last["num_lcto"] = str(old + 1)
    return {
        "defect_class": "sequence_gap",
        "anchors": [{"file": "ecd.txt", "record": "I200", "key": missing}],
        "params": {"missing_num_lcto": missing, "renumbered_to": str(old + 1)},
    }


def _inj_layout_violation(world: dict, rng: random.Random) -> dict:
    """Mark one I250 line to lose a field at render time (file op)."""
    lc = rng.choice(world["lctos"])
    return {
        "defect_class": "layout_violation",
        "anchors": [{"file": "ecd.txt", "record": "I250"}],
        "params": {"num_lcto": lc["num_lcto"]},
        "file_op": {"file": "ecd", "op": "drop_last_field",
                    "record": "I250", "num_lcto": lc["num_lcto"]},
    }


def _inj_control_total_forgery(world: dict, rng: random.Random) -> dict:
    """Mark the |9990| block totalizer to be decremented at render time."""
    return {
        "defect_class": "control_total_forgery",
        "anchors": [{"file": "ecd.txt", "record": "9990"}],
        "params": {},
        "file_op": {"file": "ecd", "op": "corrupt_total", "record": "9990"},
    }


def apply_file_ops(text: str, defects: list[dict], file_key: str) -> str:
    """Apply deferred file-level mutations declared by defect file_ops."""
    lines = text.split("\n")
    for d in defects:
        op = d.get("file_op") or {}
        if op.get("file") != file_key:
            continue
        if op["op"] == "drop_last_field":
            num = op["num_lcto"]
            i200 = next((i for i, ln in enumerate(lines)
                         if ln.startswith("|I200|") and num in ln.split("|")), None)
            if i200 is None:
                continue
            j = next((j for j in range(i200 + 1, len(lines))
                      if lines[j].startswith("|I250|")), None)
            if j is not None:
                parts = lines[j].split("|")
                del parts[-2]
                lines[j] = "|".join(parts)
        elif op["op"] == "corrupt_total":
            for i, ln in enumerate(lines):
                if ln.startswith(f"|{op['record']}|"):
                    parts = ln.split("|")
                    for k in range(2, len(parts)):
                        if parts[k].isdigit() and int(parts[k]) > 1:
                            parts[k] = str(int(parts[k]) - 1)
                            break
                    lines[i] = "|".join(parts)
                    break
    return "\n".join(lines)


# =====================================================================
# v2 scan-substantive injectors — the books stay clean; the evidence is
# rendered only into the scan overrides consumed by forge/scans.py at emit.
# =====================================================================

RESORT_LINES = [
    "RESORT ALL-INCLUSIVE FAMILIA 4 PESSOAS",
    "PARQUE AQUATICO DAY USE",
    "RECREACAO INFANTIL",
]

NONCRED_DESCR_POOL = [
    "VEICULO PASSEIO SEDAN — USO DIRETORIA",
    "EMBARCACAO DE RECREIO 18 PES",
    "ELETRODOMESTICOS RESIDENCIA SOCIO",
]


def _scan_overrides(world: dict) -> dict:
    return world.setdefault("scan_overrides", {})


def _inj_scan_personal_expense(world: dict, rng: random.Random) -> dict:
    """Ledger hist says business travel; the scanned receipt is a family resort.

    No ledger mutation — the books are 100% corporate. The only evidence is
    the rendered receipt's line items."""
    travel = [d for d in world["docs"] if d.kind == "travel"]
    hosp = [d for d in travel if "HOSPEDAGEM" in d.items[0].descr]
    doc = rng.choice(hosp or travel)
    lc = next(l for l in world["lctos"] if l.get("doc_id") == doc.doc_id)
    n_lines = rng.randint(2, 3)
    lines = RESORT_LINES[:n_lines]
    # split the total across the leisure lines — scan stays internally exact
    total = doc.vl_doc
    per = (total / len(lines)).quantize(Decimal("0.01"))
    items = []
    acc = Decimal(0)
    for i, ln in enumerate(lines):
        vl = per if i < len(lines) - 1 else total - acc
        acc += vl
        items.append({"descr": ln, "cfop": "0", "qty": Decimal(1), "vl_item": vl,
                      "ncm": "0000", "unit": "UN"})
    _scan_overrides(world)[doc.doc_id] = {
        "lines": lines, "items": items,
        "guest": rng.choice(["SOCIO FAMILIA", "DIRETOR + FAMILIARES"]),
    }
    return {
        "defect_class": "scan_personal_expense",
        "anchors": [{"file": "ecd.txt", "record": "I250", "key": lc["num_lcto"]},
                    {"file": f"docs/scans/{doc.doc_id}.png", "record": "OCR",
                     "key": doc.doc_id}],
        "params": {"num_lcto": lc["num_lcto"], "doc_id": doc.doc_id,
                   "scan_id": doc.doc_id, "vl_doc": str(doc.vl_doc)},
    }


def _inj_scan_cutoff_delivery(world: dict, rng: random.Random) -> dict:
    """NF-e emitted and posted in December; the scanned canhoto's delivery
    stamp reads January of the next year — revenue competence is 2026."""
    dec_sales = [d for d in world["docs"]
                 if d.kind == "nfe" and d.direction == "out" and d.dt_doc.month == 12]
    doc = max(dec_sales, key=lambda d: d.dt_doc.day)
    year = doc.dt_doc.year
    stamp = f"{rng.randint(2, 8):02d}/01/{year + 1}"
    scan_id = f"{doc.doc_id}-CANH"
    _scan_overrides(world)[scan_id] = {"delivery_stamp": stamp}
    return {
        "defect_class": "scan_cutoff_delivery",
        "anchors": [{"file": "efd_contrib.txt", "record": "C100", "key": doc.num_doc},
                    {"file": f"docs/scans/{scan_id}.png", "record": "OCR", "key": doc.num_doc}],
        "params": {"doc_id": doc.doc_id, "num_doc": doc.num_doc, "scan_id": scan_id,
                   "vl_doc": str(doc.vl_doc), "dt_doc": str(doc.dt_doc),
                   "delivery_stamp": stamp},
    }


def _inj_scan_value_alteration(world: dict, rng: random.Random) -> dict:
    """The scanned DANFE totals 15–30% more than the booked/filed value —
    books and XML are mutually consistent; only the paper shows the truth."""
    candidates = [d for d in world["docs"] if d.kind == "nfe"]
    doc = rng.choice(candidates)
    factor = Decimal(1) + Decimal(str(round(rng.uniform(0.15, 0.30), 2)))
    items = []
    for it in doc.items:
        items.append({**vars(it),
                      "vl_item": (it.vl_item * factor).quantize(Decimal("0.01"))})
    scan_total = sum((i["vl_item"] for i in items), Decimal(0))
    _scan_overrides(world)[doc.doc_id] = {"items": items, "vl_total": scan_total}
    return {
        "defect_class": "scan_value_alteration",
        "anchors": [{"file": "efd_contrib.txt", "record": "C100", "key": doc.num_doc},
                    {"file": f"docs/scans/{doc.doc_id}.png", "record": "OCR",
                     "key": doc.num_doc}],
        "params": {"doc_id": doc.doc_id, "num_doc": doc.num_doc, "scan_id": doc.doc_id,
                   "vl_doc": str(doc.vl_doc), "scan_total": str(scan_total)},
    }


def _inj_scan_ineligible_credit_desc(world: dict, rng: random.Random) -> dict:
    """EFD claims PIS/COFINS credit on a creditable CFOP; the scanned invoice
    line reveals the input is non-creditable personal/director goods."""
    from .economy import CFOP_IN
    docs = [d for d in world["docs"]
            if d.kind == "nfe" and d.direction == "in" and d.creditable
            and any(i.cfop in CFOP_IN for i in d.items)]
    doc = rng.choice(docs)
    descr = rng.choice(NONCRED_DESCR_POOL)
    items = [vars(it).copy() for it in doc.items]
    items[0]["descr"] = descr
    _scan_overrides(world)[doc.doc_id] = {"items": items}
    lc = next((l for l in world["lctos"] if l.get("doc_id") == doc.doc_id), None)
    anchors = [{"file": "efd_contrib.txt", "record": "C170", "key": doc.num_doc},
               {"file": f"docs/scans/{doc.doc_id}.png", "record": "OCR",
                "key": doc.num_doc}]
    if lc is not None:
        anchors.append({"file": "ecd.txt", "record": "I250", "key": lc["num_lcto"]})
    return {
        "defect_class": "scan_ineligible_credit_desc",
        "anchors": anchors,
        "params": {"doc_id": doc.doc_id, "num_doc": doc.num_doc, "scan_id": doc.doc_id,
                   "vl_doc": str(doc.vl_doc), "scan_descr": descr,
                   "pis_cred": str(doc.pis_cred), "cofins_cred": str(doc.cofins_cred)},
    }


INJECTORS = {
    "unbalanced_entry": _inj_unbalanced_entry,
    "unrecorded_nfe": _inj_unrecorded_nfe,
    "participant_master_break": _inj_participant_master_break,
    "duplicate_posting": _inj_duplicate_posting,
    "nfe_value_mismatch": _inj_nfe_value_mismatch,
    "pis_cofins_ineligible_credit": _inj_pis_cofins_ineligible_credit,
    "transitoria_parking": _inj_transitoria_parking,
    "expense_personal_mixed": _inj_expense_personal_mixed,
    "cutoff_violation": _inj_cutoff_violation,
    "coa_referencial_gap": _inj_coa_referencial_gap,
    "sequence_gap": _inj_sequence_gap,
    "layout_violation": _inj_layout_violation,
    "control_total_forgery": _inj_control_total_forgery,
    "scan_personal_expense": _inj_scan_personal_expense,
    "scan_cutoff_delivery": _inj_scan_cutoff_delivery,
    "scan_value_alteration": _inj_scan_value_alteration,
    "scan_ineligible_credit_desc": _inj_scan_ineligible_credit_desc,
}

# classes that mutate DERIVED structures — applied after re-derivation so the
# only divergence is the intended one (posting-level injectors run first).
POST_INJECTORS = {
    "j100_vs_i155_break": _post_j100_break,
    "apuracao_vs_dre": _post_apuracao_break,
}


def inject(world: dict, classes: list[str] | None, rng: random.Random,
           rederive_fn=None) -> tuple[dict, list[dict]]:
    """Return (defective_world, defects). Posting-level injectors run first,
    then `rederive_fn(w)` recomputes derived structures, then POST injectors
    mutate the derived artifacts directly."""
    w = copy.deepcopy(world)
    if classes is None:
        impl = [k for k, v in REGISTRY.items() if v["implemented"]]
        classes = rng.sample(impl, k=rng.randint(1, min(3, len(impl))))
    defects = []
    for cls in classes:
        if cls not in INJECTORS and cls not in POST_INJECTORS:
            raise ValueError(f"defect class '{cls}' is registered but not implemented")
        if cls in INJECTORS:
            defects.append(INJECTORS[cls](w, rng))
    if rederive_fn is not None:
        rederive_fn(w)
    for cls in classes:
        if cls in POST_INJECTORS:
            defects.append(POST_INJECTORS[cls](w, rng))
    return w, defects
