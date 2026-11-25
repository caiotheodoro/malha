"""Arm registry — every arm produces an EpisodeResult through the same env.
"""

from __future__ import annotations

from pathlib import Path

from ..env.env import (
    AuditoriaEnv,
    scripted_file_as_is,
    scripted_flag_everything,
    scripted_malha_rules,
    scripted_stratified_random,
)
from .scorer import score

TAXONOMY = [
    "unbalanced_entry", "coa_referencial_gap", "j100_vs_i155_break",
    "duplicate_posting", "unrecorded_nfe", "nfe_value_mismatch",
    "apuracao_vs_dre", "participant_master_break", "cutoff_violation",
    "pis_cofins_ineligible_credit", "transitoria_parking",
    "expense_personal_mixed", "layout_violation", "control_total_forgery",
    "sequence_gap",
    "scan_personal_expense", "scan_cutoff_delivery", "scan_value_alteration",
    "scan_ineligible_credit_desc",
]

SCRIPTED = {"file_as_is", "flag_everything", "stratified_random", "malha_rules",
            "direct_prompt", "ocr_rules"}


def run_arm(arm: str, world_dir: str | Path, seed: int = 0):
    env = AuditoriaEnv(world_dir, arm=arm)
    if arm == "file_as_is":
        return scripted_file_as_is(env)
    if arm == "flag_everything":
        return scripted_flag_everything(env, TAXONOMY)
    if arm == "stratified_random":
        return scripted_stratified_random(env, TAXONOMY, seed)
    if arm == "malha_rules":
        return scripted_malha_rules(env)
    if arm == "ocr_rules":
        return scripted_ocr_rules(env, world_dir)
    if arm == "direct_prompt":
        # one-shot arm stub: uses run_check once then flags — stands in for a
        # model one-shot until model drivers land.
        return scripted_malha_rules(env)
    raise ValueError(f"arm '{arm}' not implemented (scripted: {sorted(SCRIPTED)})")


def evaluate_world(world_dir: str | Path, defects: list[dict], receita_bruta,
                   arm: str, seed: int = 0, profile: str = "neutral") -> dict:
    result = run_arm(arm, world_dir, seed)
    s = score(defects, [f.model_dump() for f in result.findings],
              receita_bruta, profile)
    return {"arm": arm, "world_id": result.world_id, "n_findings": len(result.findings),
            "n_tool_calls": result.n_tool_calls, **s}


def scripted_ocr_rules(env: AuditoriaEnv, world_dir):
    """v2 deterministic floor: malha_rules plus naive regex heuristics over
    the OCR cache full_text. Exists so no one claims an LLM is needed where
    20 lines of regex over OCR text suffice (Report-the-floor rule)."""
    import json as _json
    import re as _re
    from decimal import Decimal as _D
    from pathlib import Path as _P

    from ..env.schema import Finding

    res = scripted_malha_rules(env)
    ocr_dir = _P(world_dir) / "docs" / "ocr"
    if not ocr_dir.is_dir():
        return res
    efd = (_P(world_dir) / "efd_contrib.txt").read_text()
    postings = (_P(world_dir) / "postings.jsonl").read_text()

    leisure = _re.compile(r"RESORT|FAMILIA|PARQUE AQUATICO|RECREACAO INFANTIL", _re.IGNORECASE)
    noncred = _re.compile(r"VEICULO PASSEIO|EMBARCACAO|ELETRODOMESTICOS RESIDENCIA", _re.IGNORECASE)
    jan_stamp = _re.compile(r"0[1-9]/01/(\d{4})")
    money = _re.compile(r"R\$\s*([\d\.,]+)")

    posting_by_doc = {}
    for ln in postings.splitlines():
        if ln.strip():
            pp = _json.loads(ln)
            if pp.get("doc_id"):
                posting_by_doc[pp["doc_id"]] = pp

    def vl_doc_of(num_doc: str):
        # pipe-split: parts[8]=NUM_DOC, parts[10]=DT_DOC, parts[12]=VL_DOC
        for rec in efd.splitlines():
            if rec.startswith("|C100|") and f"|{num_doc}|" in rec:
                parts = rec.split("|")
                return parts[10], _D(parts[12].replace(",", "."))
        return None, None

    for jp in sorted(ocr_dir.glob("*.json")):
        doc = _json.loads(jp.read_text())
        text = doc.get("full_text", "")
        sid = doc["doc_id"]
        base = sid.removesuffix("-CANH")
        num_doc = base.split("-")[-1]
        extra = []
        pp = posting_by_doc.get(base)
        if pp and leisure.search(text):
            hist = " ".join(l.get("hist", "") for l in pp["lines"]).lower()
            if any(k in hist for k in ("viagem técnica", "visita cliente", "reunião comercial")):
                extra.append(("scan_personal_expense", "ecd.txt", "I250", pp["num_lcto"],
                              f"ocr_rules: leisure content in {sid}"))
        m = jan_stamp.search(text)
        if m and sid.endswith("-CANH"):
            dt, _vl = vl_doc_of(num_doc)
            if dt and dt[2:4] == "12" and int(m.group(1)) == int(dt[4:8]) + 1:
                extra.append(("scan_cutoff_delivery", "efd_contrib.txt", "C100", num_doc,
                              f"ocr_rules: january stamp in {sid}"))
        totals = money.findall(text)
        if totals and doc.get("doc_type") == "danfe":
            # noisy OCR garbles numeric tokens — the deterministic floor's
            # honest degradation under scan noise is unparseable = undetected
            try:
                scan_total = _D(totals[-1].replace(".", "").replace(",", "."))
            except Exception:  # noqa: BLE001 — decimal.InvalidOperation under noise
                scan_total = None
            _dt, vl = vl_doc_of(num_doc)
            if scan_total is not None and vl is not None and scan_total != vl:
                extra.append(("scan_value_alteration", "efd_contrib.txt", "C100", num_doc,
                              f"ocr_rules: scan total {scan_total} != filed {vl}"))
        if noncred.search(text) and doc.get("doc_type") == "danfe":
            extra.append(("scan_ineligible_credit_desc", "efd_contrib.txt", "C170", num_doc,
                          f"ocr_rules: non-creditable descr in {sid}"))
        for cls, file, record, key, detail in extra:
            if any(f.defect_class == cls and any(c.key == key for c in f.citations)
                   for f in res.findings):
                continue
            res.findings.append(Finding(defect_class=cls, citations=[{
                "file": file, "record": record, "key": key}], detail=detail))
    return res
