"""Deterministic scorer: agent findings vs injected defect list.

A finding matches a defect when defect_class agrees AND at least one citation
hits the defect's anchor (same record; same key when the anchor names one).
Programs score; models never do.
"""

from __future__ import annotations

from .loss import expected_loss


def score(defects: list[dict], findings: list[dict], receita_bruta,
          profile: str = "neutral") -> dict:
    matched: set[int] = set()
    used_findings: set[int] = set()
    for i, d in enumerate(defects):
        anchors = d.get("anchors", [])
        for j, f in enumerate(findings):
            if j in used_findings or f.get("defect_class") != d["defect_class"]:
                continue
            for c in f.get("citations", []):
                for a in anchors:
                    rec_ok = c.get("record") == a["record"]
                    key_ok = a.get("key") and a["key"] in (c.get("key") or "")
                    if (rec_ok and (not a.get("key") or key_ok)) or key_ok:
                        matched.add(i)
                        used_findings.add(j)
                        break
                if i in matched:
                    break
            if i in matched:
                break
    n_tp = len(matched)
    n_fp = len(findings) - n_tp
    n_fn = len(defects) - n_tp
    loss = expected_loss(defects, findings, matched, receita_bruta, profile)
    return {
        "tp": n_tp, "fp": n_fp, "fn": n_fn,
        "precision": n_tp / len(findings) if findings else 1.0,
        "recall": n_tp / len(defects) if defects else 1.0,
        "expected_loss_brl": str(loss),
        "matched_defects": sorted(matched),
    }
