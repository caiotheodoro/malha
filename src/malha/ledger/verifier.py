"""Fail-closed citation verification.

When the agent calls flag_finding, every citation must be backed by evidence
the episode actually minted: a receipt whose payload contains the cited
record+key (or the key as an observed token, for OCR/document receipts where
the anchor is a doc_id / num_doc / extracted span rather than a SPED row).

A finding that fails verification is logged as `rejected_finding` — visible
in diagnostics, never passed to the scorer, never priced as a false positive.
"""

from __future__ import annotations

from .ledger import TrustLedger, token_variants


def _citation_backed(ledger: TrustLedger, citation: dict,
                     receipt_ids: list[str]) -> bool:
    """A citation is backed when at least one referenced receipt either
    (a) observed the exact (record, key) in a file-compatible row, or
    (b) observed the key as a token — entity identity is what binds, since
    the same num_doc/num_lcto surfaces across postings, ECD and XML with
    different record labels. Anchorless citations (empty key) need only a
    receipt over the cited file."""
    cfile = citation.get("file", "")
    crec = citation.get("record", "")
    ckey = citation.get("key", "") or ""
    key_vars = token_variants(ckey) if ckey else set()

    for rid in receipt_ids:
        r = ledger.receipts.get(rid)
        if r is None:
            continue
        file_ok = any(cfile == ap or ap.endswith(cfile) or cfile.endswith(ap)
                      for ap in r.artifact_paths)
        for obs in r.observed_records:
            key_match = not ckey or obs.key == ckey or obs.key in key_vars
            # D028: absence evidence is inherently adjacency evidence — a
            # citation of a MISSING sequence number (e.g. sequence_gap's
            # vacated num_lcto) can never be observed directly; what a query
            # observes is the neighbours. Numeric-key citations are backed
            # when the same record type surfaced the key or its immediate
            # numeric neighbours.
            if not key_match and ckey.isdigit() and obs.key.isdigit():
                try:
                    if abs(int(obs.key) - int(ckey)) == 1 and obs.record == crec:
                        key_match = True
                except ValueError:
                    pass
            if obs.record == crec and key_match and (file_ok or obs.file == cfile):
                return True
        if ckey and key_vars & set(r.observed_tokens):
            return True
        if not ckey and file_ok:
            return True
    return False


def verify_flag(ledger: TrustLedger, defect_class: str, citations: list[dict],
                receipt_ids: list[str]) -> tuple[bool, str]:
    """The fail-closed gate. Returns (ok, reason)."""
    if not receipt_ids:
        return False, ("UNBACKED_CITATION: no receipt_ids given — cite a receipt_id "
                       "from sql_query/read_document/inspect_scan that contains "
                       "the cited record+key")
    missing = [rid for rid in receipt_ids if rid not in ledger.receipts]
    if missing:
        return False, (f"UNBACKED_CITATION: receipt(s) {missing} do not exist — "
                       f"mint one via sql_query/read_document/inspect_scan first")
    for c in citations:
        if not _citation_backed(ledger, c, receipt_ids):
            return False, (f"UNBACKED_CITATION: no given receipt covers "
                           f"record={c.get('record')} key={c.get('key')}. "
                           f"FORMAT: record is the SPED record type or OCR — "
                           f'e.g. {{"file": "efd_contrib.txt", "record": "C100", "key": "000212"}} '
                           f'or scan evidence {{"file": "docs/scans/NFE-000212-CANH.png", "record": "OCR", "key": "000212"}}. '
                           f"key is the VALUE (num_doc/num_lcto/scan id), never a column name. "
                           f"Re-query the evidence with sql_query/inspect_scan citing these values, "
                           f"then pass the new receipt ids.")
    return True, ""


def is_duplicate(ledger: TrustLedger, defect_class: str,
                 citations: list[dict]) -> bool:
    """True when every citation of this finding is already committed under the
    same defect class — re-flagging must not double-count nor cost a FP."""
    keys = {(defect_class, c.get("record", ""), c.get("key", "") or "")
            for c in citations}
    return bool(keys) and keys <= ledger.committed
