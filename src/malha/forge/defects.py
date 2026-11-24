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
    "cutoff_violation": {"implemented": False, "detectable_by": "L3_assist"},
    "pis_cofins_ineligible_credit": {"implemented": False, "detectable_by": "agent_judgment"},
    "transitoria_parking": {"implemented": False, "detectable_by": "agent_judgment"},
    "expense_personal_mixed": {"implemented": False, "detectable_by": "agent_judgment"},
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


INJECTORS = {
    "unbalanced_entry": _inj_unbalanced_entry,
    "unrecorded_nfe": _inj_unrecorded_nfe,
    "participant_master_break": _inj_participant_master_break,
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
