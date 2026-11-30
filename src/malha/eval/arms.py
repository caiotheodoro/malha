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
            "direct_prompt", "ocr_rules", "malha_rules_book4", "ocr_rules_book4",
            "ocr_rules_reocr", "ocr_rules_book4_reocr",
            "ocr_rules_deskew", "ocr_rules_book4_deskew",
            "ocr_rules_vlm", "ocr_rules_book4_vlm"}

# Transcription-substitution floors: the frozen `ocr_rules` / `book4` rules,
# reading an EXTERNAL OCR cache instead of the world's docs/ocr. The rules are
# byte-for-byte the same function; only the transcript source changes.
#   arm -> (adds book4 rules?, cache reader identity pinned at load time)
EXTERNAL_OCR_ARMS: dict[str, tuple[bool, dict]] = {
    # same local Tesseract binary, pixels untouched — control for binary drift
    "ocr_rules_reocr": (False, {"backend_name": "tesseract", "preprocess.variant": "raw"}),
    "ocr_rules_book4_reocr": (True, {"backend_name": "tesseract", "preprocess.variant": "raw"}),
    # deterministic deskew + clean-up, then Tesseract — no model calls
    "ocr_rules_deskew": (False, {"backend_name": "tesseract", "preprocess.variant": "deskew"}),
    "ocr_rules_book4_deskew": (True, {"backend_name": "tesseract",
                                      "preprocess.variant": "deskew"}),
    # stateless one-pass VLM transcription
    "ocr_rules_vlm": (False, {"backend_name": "vlm_onepass"}),
    "ocr_rules_book4_vlm": (True, {"backend_name": "vlm_onepass"}),
}


def run_arm(arm: str, world_dir: str | Path, seed: int = 0, ocr_cache: str | Path | None = None):
    if arm in EXTERNAL_OCR_ARMS:
        # validate before the env is touched: a floor that silently fell back
        # to "no scans readable" would be reported as a result
        from .ocr_floor import CacheError, require_cache
        if ocr_cache is None:
            raise CacheError(
                f"arm '{arm}' needs ocr_cache=<external dir>; build it with "
                "scripts/run_vlm_ocr_floor.py (caches never live inside a world)")
        book4, expect = EXTERNAL_OCR_ARMS[arm]
        require_cache(world_dir, ocr_cache, expect)
        res = scripted_ocr_rules(AuditoriaEnv(world_dir, arm=arm), world_dir,
                                 ocr_dir=Path(ocr_cache).resolve())
        if book4:
            res.findings.extend(_book4_findings(world_dir))
        return res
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
    if arm == "malha_rules_book4":
        res = scripted_malha_rules(env)
        res.findings.extend(_book4_findings(world_dir))
        return res
    if arm == "ocr_rules_book4":
        res = scripted_ocr_rules(env, world_dir)
        res.findings.extend(_book4_findings(world_dir))
        return res
    if arm == "direct_prompt":
        # one-shot arm stub: uses run_check once then flags — stands in for a
        # model one-shot until model drivers land.
        return scripted_malha_rules(env)
    raise ValueError(f"arm '{arm}' not implemented (scripted: {sorted(SCRIPTED)})")


def evaluate_world(world_dir: str | Path, defects: list[dict], receita_bruta,
                   arm: str, seed: int = 0, profile: str = "neutral",
                   ocr_cache: str | Path | None = None) -> dict:
    result = run_arm(arm, world_dir, seed, ocr_cache=ocr_cache)
    s = score(defects, [f.model_dump() for f in result.findings],
              receita_bruta, profile)
    return {"arm": arm, "world_id": result.world_id, "n_findings": len(result.findings),
            "n_tool_calls": result.n_tool_calls, **s}


def _money_nonzero(x: str) -> bool:
    try:
        return float((x or "0").replace(",", ".")) != 0.0
    except ValueError:
        return False


def _book4_findings(world_dir):
    """Deterministic book-side judgment floor over agent-visible artifacts.

    These rules encode auditor checks for the four book defect classes without
    reading defects.json, world truth, or generated answer keys.
    """
    import json as _json
    from pathlib import Path as _P

    from ..env.schema import Finding

    d = _P(world_dir)
    postings = [_json.loads(ln) for ln in (d / "postings.jsonl").read_text().splitlines() if ln.strip()]
    efd_lines = (d / "efd_contrib.txt").read_text().splitlines()
    out = []

    for lc in postings:
        num = lc["num_lcto"]
        for ln in lc.get("lines", []):
            hist = ln.get("hist", "").upper()
            cta = ln.get("cod_cta", "")
            if (ln.get("dc") == "D" and cta.startswith("4.02.")
                    and cta not in {"4.02.06", "4.02.07"}
                    and ("PESSOAL" in hist or "SOCIO" in hist and "FAMILIA" in hist)):
                out.append(Finding(defect_class="expense_personal_mixed", detail="book4: personal spend marker", citations=[{"file": "ecd.txt", "record": "I250", "key": num}]))
            if (ln.get("dc") == "D" and cta == "4.03.01"
                    and lc.get("dt_lcto", "")[5:7] == "12" and "TRANSIT" in hist):
                out.append(Finding(defect_class="transitoria_parking", detail="book4: December expense parked in transitory account", citations=[{"file": "ecd.txt", "record": "I250", "key": num}]))

    # Document issue month differs from posting month for posted sale NF-es.
    c100 = {}
    cur = None
    c170_by_doc = {}
    for rec in efd_lines:
        parts = rec.split("|")
        if len(parts) < 12:
            continue
        if parts[1] == "C100":
            cur = parts[8]
            c100[cur] = {"dt": parts[10], "ind": parts[2]}
        elif parts[1] == "C170" and cur:
            c170_by_doc.setdefault(cur, []).append(parts)

    posted = {lc.get("doc_id"): lc for lc in postings if lc.get("doc_id")}
    seen_cutoff = set()
    for lc in postings:
        doc_id = lc.get("doc_id")
        hist_join = " ".join(ln.get("hist", "") for ln in lc.get("lines", []))
        # Compare competence against the sale recognition posting, not the
        # later receipt settlement posting for the same NF.
        if not doc_id or not doc_id.startswith("NFE-") or "Venda NF" not in hist_join:
            continue
        num_doc = doc_id.rsplit("-", 1)[-1]
        head = c100.get(num_doc)
        if not head or num_doc in seen_cutoff:
            continue
        dt = head["dt"]
        if len(dt) == 8 and int(dt[2:4]) != int(lc.get("dt_lcto", "0000-00")[5:7]):
            seen_cutoff.add(num_doc)
            out.append(Finding(defect_class="cutoff_violation", detail="book4: document competence differs from posting month", citations=[{"file": "efd_contrib.txt", "record": "C100", "key": num_doc}]))

    # PIS/COFINS credit claimed on non-creditable input CFOP. Infer the
    # purchase direction from the ledger posting rather than IND_OPER: the
    # legacy measured pool rendered that field with reversed polarity, while
    # the corrected renderer uses the statutory encoding.
    noncred = {"1556", "2556"}
    purchase_nums = {
        (lc.get("doc_id") or "").rsplit("-", 1)[-1]
        for lc in postings
        if (lc.get("doc_id") or "").startswith("NFE-")
        and any("Compra NF" in ln.get("hist", "") for ln in lc.get("lines", []))
    }
    for num_doc, rows in c170_by_doc.items():
        if num_doc not in purchase_nums:
            continue
        hit = False
        for parts in rows:
            cfop = parts[11] if len(parts) > 11 else ""
            pis = parts[30] if len(parts) > 30 else ""
            cof = parts[36] if len(parts) > 36 else ""
            if cfop in noncred and (_money_nonzero(pis) or _money_nonzero(cof)):
                hit = True
        if hit:
            doc_id = f"NFE-{num_doc}"
            lc = posted.get(doc_id, {})
            out.append(Finding(defect_class="pis_cofins_ineligible_credit", detail="book4: credit claimed on non-creditable input CFOP", citations=[{"file": "efd_contrib.txt", "record": "C170", "key": num_doc}]))
    # de-duplicate exact class/key pairs
    seen = set(); uniq = []
    for f in out:
        key = (f.defect_class, tuple((c.record, c.key) for c in f.citations))
        if key not in seen:
            seen.add(key); uniq.append(f)
    return uniq


def scripted_ocr_rules(env: AuditoriaEnv, world_dir, ocr_dir: str | Path | None = None):
    """v2 deterministic floor: malha_rules plus naive regex heuristics over
    the OCR cache full_text. Exists so no one claims an LLM is needed where
    20 lines of regex over OCR text suffice (Report-the-floor rule)."""
    import json as _json
    import re as _re
    from decimal import Decimal as _D
    from pathlib import Path as _P

    from ..env.schema import Finding

    res = scripted_malha_rules(env)
    ocr_dir = _P(ocr_dir) if ocr_dir and _P(ocr_dir).is_absolute() else _P(world_dir) / "docs" / (ocr_dir or "ocr")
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
