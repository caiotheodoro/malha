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
    "coa_referencial_gap": {"implemented": False, "detectable_by": "L2"},
    "j100_vs_i155_break": {"implemented": False, "detectable_by": "L3"},
    "duplicate_posting": {"implemented": False, "detectable_by": "L3"},
    "unrecorded_nfe": {"implemented": True, "detectable_by": "L3"},
    "nfe_value_mismatch": {"implemented": False, "detectable_by": "L3"},
    "apuracao_vs_dre": {"implemented": False, "detectable_by": "L3"},
    "participant_master_break": {"implemented": True, "detectable_by": "L3"},
    "cutoff_violation": {"implemented": True, "detectable_by": "L3_assist"},
    "pis_cofins_ineligible_credit": {"implemented": True, "detectable_by": "agent_judgment"},
    "transitoria_parking": {"implemented": True, "detectable_by": "agent_judgment"},
    "expense_personal_mixed": {"implemented": True, "detectable_by": "agent_judgment"},
    "layout_violation": {"implemented": False, "detectable_by": "L1"},
    "control_total_forgery": {"implemented": False, "detectable_by": "L1"},
    "sequence_gap": {"implemented": False, "detectable_by": "L3_assist"},
}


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


INJECTORS = {
    "unbalanced_entry": _inj_unbalanced_entry,
    "unrecorded_nfe": _inj_unrecorded_nfe,
    "participant_master_break": _inj_participant_master_break,
    "pis_cofins_ineligible_credit": _inj_pis_cofins_ineligible_credit,
    "transitoria_parking": _inj_transitoria_parking,
    "expense_personal_mixed": _inj_expense_personal_mixed,
    "cutoff_violation": _inj_cutoff_violation,
}


def inject(world: dict, classes: list[str] | None, rng: random.Random) -> tuple[dict, list[dict]]:
    """Return (defective_world, defects). Applies each requested (or drawn)
    implemented injector once."""
    w = copy.deepcopy(world)
    if classes is None:
        impl = [k for k, v in REGISTRY.items() if v["implemented"]]
        classes = rng.sample(impl, k=rng.randint(1, min(3, len(impl))))
    defects = []
    for cls in classes:
        if cls not in INJECTORS:
            raise ValueError(f"defect class '{cls}' is registered but not implemented")
        defects.append(INJECTORS[cls](w, rng))
    return w, defects
