"""L4 — the oracle. Recomputes findings from artifacts only (never reads
truth/), then the gate asserts agreement with the injected defect list.

agreement(defects, findings) maps each engine finding back to a defect class:
the injected anchor {file, record, key} must be matched by a finding citing
the same record and key.
"""

from __future__ import annotations

from ..engine import invariants, layout, malha

FINDING_TO_CLASS = {
    "INV-LCTO-BAL": "unbalanced_entry",
    "MALHA-DOC-POST": "unrecorded_nfe",
    "MALHA-PART-0150": "participant_master_break",
    "MALHA-DOC-VAL": "nfe_value_mismatch",
    "MALHA-APUR-BASE": "apuracao_vs_dre",
    "INV-J100-I155": "j100_vs_i155_break",
    "L1-FIELD-COUNT": "layout_violation",
    "L1-REQ": "layout_violation",
    "L1-TYPE": "layout_violation",
    "L1-9900-MISMATCH": "control_total_forgery",
    "L1-BLOCK-COUNT": "control_total_forgery",
    "L1-9999-MISMATCH": "control_total_forgery",
}


def recompute(ecd_text: str, efd_text: str, postings_text: str) -> list[dict]:
    """All engine findings, each tagged with its defect class when mappable."""
    out = []
    for f in layout.run(ecd_text, efd_text):
        out.append({**f, "layer": "L1", "defect_class": _class_of(f["rule_id"])})
    for f in invariants.run(ecd_text):
        out.append({**f, "layer": "L2", "defect_class": _class_of(f["rule_id"])})
    for f in malha.run(ecd_text, efd_text, postings_text):
        out.append({**f, "layer": "L3", "defect_class": _class_of(f["rule_id"])})
    return out


def _class_of(rule_id: str) -> str | None:
    if rule_id in FINDING_TO_CLASS:
        return FINDING_TO_CLASS[rule_id]
    for pref, cls in FINDING_TO_CLASS.items():
        if rule_id.startswith(pref):
            return cls
    return None


def agreement(defects: list[dict], findings: list[dict]) -> dict:
    """Gate: every injected defect must be recovered by ≥1 matching finding
    citing the same record + key. Returns per-defect verdict."""
    per = []
    for d in defects:
        anchors = d.get("anchors", [])
        hit = None
        for f in findings:
            if f.get("defect_class") != d["defect_class"]:
                continue
            for a in anchors:
                if f.get("record") == a["record"]:
                    if not a.get("key") or f.get("key") == a["key"]:
                        hit = f
                        break
                elif a.get("key") and f.get("key") == a["key"]:
                    hit = f  # same entity cited at a different record level
                    break
            if hit:
                break
        per.append({"defect_class": d["defect_class"], "found": hit is not None,
                    "finding": hit})
    n_found = sum(1 for p in per if p["found"])
    return {
        "total": len(defects), "found": n_found,
        "agreement": n_found / len(defects) if defects else 1.0,
        "per_defect": per,
    }
