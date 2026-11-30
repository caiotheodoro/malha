"""Trust Ledger schema — every artifact digest, receipt, finding and
rejection in one hash-chained, append-only structure.

The ledger is the episode's proof chain: root_hash -> agent_finding ->
receipt_id(s) -> artifact_sha256 + (SPED line | OCR bbox). Programs write
it; models only ever contribute payloads.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ArtifactDigest(BaseModel):
    rel_path: str          # e.g., "ecd.txt", "docs/scans/RCPT-00014.png"
    sha256: str            # hex digest of raw bytes
    byte_len: int


class ObservedRecord(BaseModel):
    file: str
    record: str            # SPED record id — "I250", "C100", "LCTO", "NFe", "OCR"
    key: str = ""
    line: int | None = None


class EvidenceReceipt(BaseModel):
    receipt_id: str        # deterministic monotonic id: "rcpt_0001", ...
    tool: Literal["malha_rules", "sql_query", "read_document", "inspect_scan"]
    query_summary: str     # SQL text, file path + slice, or doc_id + bbox
    artifact_paths: list[str]
    payload_sha256: str    # SHA-256 of canonical JSON payload returned to agent
    observed_records: list[ObservedRecord] = Field(default_factory=list)
    observed_tokens: list[str] = Field(default_factory=list)


class LedgerEntry(BaseModel):
    seq: int
    prev_hash: str         # "0" * 64 for genesis
    entry_hash: str        # sha256(prev_hash || canonical_json(kind, payload))
    kind: Literal["genesis", "baseline_finding", "warning", "receipt",
                  "agent_finding", "rejected_finding", "adjudication", "seal"]
    payload: dict


def canonical_json(obj) -> bytes:
    """Deterministic byte encoding — sorted keys, tight separators, UTF-8."""
    import json
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, default=str).encode("utf-8")
