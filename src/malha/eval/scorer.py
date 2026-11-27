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
    n_fn = len(defects) - n_tp
    # D028: a finding is a false positive only when it matches NO defect in
    # class+anchor. Correct-but-redundant findings (e.g. the deterministic
    # pre-pass emitting one finding per anchor key of a multi-anchor defect)
    # are true statements about real defects — counted as telemetry, never
    # as false accusations. v1 scored these as FP; episodes store raw
    # findings+defects so all arms rescore uniformly offline.
    redundant = 0
    n_fp = 0
    for j, f in enumerate(findings):
        hits_any = False
        for i, d in enumerate(defects):
            if f.get("defect_class") != d["defect_class"]:
                continue
            for c in f.get("citations", []):
                for a in d.get("anchors", []):
                    rec_ok = c.get("record") == a["record"]
                    key_ok = a.get("key") and a["key"] in (c.get("key") or "")
                    if (rec_ok and (not a.get("key") or key_ok)) or key_ok:
                        hits_any = True
                        break
                if hits_any:
                    break
            if hits_any:
                break
        if hits_any:
            if j not in used_findings:
                redundant += 1
        else:
            n_fp += 1
    loss = expected_loss(defects, findings, matched, receita_bruta, profile,
                         n_fp=n_fp)
    return {
        "tp": n_tp, "fp": n_fp, "fn": n_fn,
        "redundant": redundant,
        "precision": n_tp / len(findings) if findings else 1.0,
        "recall": n_tp / len(defects) if defects else 1.0,
        "expected_loss_brl": str(loss),
        "matched_defects": sorted(matched),
    }
