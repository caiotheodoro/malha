"""TrustLedger — append-only, SHA-256 hash-chained episode ledger.

Determinism rule: identical world + identical action sequence must produce
byte-identical ledger jsonl and identical root_hash. Everything monotonic:
seq, receipt ids, warning ids.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from .schema import (
    ArtifactDigest,
    EvidenceReceipt,
    LedgerEntry,
    ObservedRecord,
    canonical_json,
)

ZERO_HASH = "0" * 64

# token shapes worth indexing: money (either decimal convention), CNPJ,
# NF-e access keys, ISO + BR dates, zero-padded document/lançamento numbers.
_TOKEN_RE = re.compile(
    r"\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}"          # CNPJ formatted
    r"|\d{14}"                                   # CNPJ raw
    r"|\d{44}"                                   # chave NF-e
    r"|\d{4}-\d{2}-\d{2}"                        # ISO date
    r"|\d{2}/\d{2}/\d{4}"                        # BR date
    r"|\d{8}"                                    # DDMMYYYY
    r"|-?\d{1,3}(?:\.\d{3})*,\d{2}"              # money, comma decimal
    r"|-?\d+\.\d{2}"                             # money, dot decimal
    r"|\b\d{4,6}\b"                              # zero-padded doc/lançamento numbers
)


def extract_tokens(text: str) -> list[str]:
    """Normalized searchable tokens from any text payload, order-stable."""
    seen: list[str] = []
    for m in _TOKEN_RE.finditer(text):
        for tok in (m.group(0),):
            variants = {tok}
            if tok.isdigit():
                variants.add(str(int(tok)))      # leading-zero-free form
            for v in variants:
                if v not in seen:
                    seen.append(v)
    return seen


def token_variants(key: str) -> set[str]:
    """The citation-side normalizations a receipt lookup accepts."""
    out = {key}
    if key.isdigit():
        out.add(str(int(key)))
    return out


class TrustLedger:
    def __init__(self) -> None:
        self.entries: list[LedgerEntry] = []
        self.receipts: dict[str, EvidenceReceipt] = {}
        self.warnings: dict[str, dict] = {}
        self._receipt_seq = 0
        self._warning_seq = 0
        # (defect_class, record, key) already committed — dedup index
        self.committed: set[tuple[str, str, str]] = set()

    # ---- chain core ----
    def _append(self, kind: str, payload: dict) -> LedgerEntry:
        prev = self.entries[-1].entry_hash if self.entries else ZERO_HASH
        body = canonical_json({"kind": kind, "payload": payload})
        entry_hash = hashlib.sha256(prev.encode() + body).hexdigest()
        e = LedgerEntry(seq=len(self.entries), prev_hash=prev,
                        entry_hash=entry_hash, kind=kind, payload=payload)  # type: ignore[arg-type]
        self.entries.append(e)
        return e

    def verify_chain(self) -> bool:
        prev = ZERO_HASH
        for e in self.entries:
            body = canonical_json({"kind": e.kind, "payload": e.payload})
            if hashlib.sha256(prev.encode() + body).hexdigest() != e.entry_hash:
                return False
            if e.prev_hash != prev:
                return False
            prev = e.entry_hash
        return True

    # ---- episode lifecycle ----
    def genesis(self, digests: list[ArtifactDigest]) -> LedgerEntry:
        assert not self.entries, "genesis must be the first entry"
        return self._append("genesis", {
            "artifacts": [d.model_dump() for d in
                          sorted(digests, key=lambda d: d.rel_path)],
        })

    def commit_baseline(self, findings: list[dict]) -> None:
        """Lock deterministic pre-pass findings. Each carries its engine
        provenance; duplicates collapse in the committed index."""
        for f in findings:
            key = (f.get("defect_class") or "", f.get("record") or "",
                   f.get("key") or "")
            self._append("baseline_finding", {**f, "locked": True,
                                              "source": f.get("source", "malha_rules")})
            self.committed.add(key)

    def add_warning(self, finding: dict) -> str:
        self._warning_seq += 1
        wid = f"warn_{self._warning_seq:04d}"
        self.warnings[wid] = {**finding, "warning_id": wid, "status": "open"}
        self._append("warning", self.warnings[wid])
        return wid

    # ---- receipts ----
    def mint_receipt(self, tool: str, query_summary: str,
                     artifact_paths: list[str], payload,
                     observed_records: list[dict] | None = None,
                     extra_tokens: list[str] | None = None) -> EvidenceReceipt:
        self._receipt_seq += 1
        rid = f"rcpt_{self._receipt_seq:04d}"
        canon = canonical_json(payload)
        tokens = extract_tokens(canon.decode("utf-8", errors="replace"))
        for t in extra_tokens or []:
            if t not in tokens:
                tokens.append(t)
        rcpt = EvidenceReceipt(
            receipt_id=rid, tool=tool, query_summary=query_summary,  # type: ignore[arg-type]
            artifact_paths=sorted(artifact_paths),
            payload_sha256=hashlib.sha256(canon).hexdigest(),
            observed_records=[ObservedRecord(**r) for r in (observed_records or [])],
            observed_tokens=tokens,
        )
        self._append("receipt", rcpt.model_dump())
        self.receipts[rid] = rcpt
        return rcpt

    # ---- findings ----
    def commit_agent_finding(self, finding: dict, receipt_ids: list[str]) -> None:
        self._append("agent_finding", {**finding, "receipt_ids": receipt_ids})
        for c in finding.get("citations", []):
            self.committed.add((finding.get("defect_class", ""),
                                c.get("record", ""), c.get("key", "")))

    def commit_rejected(self, finding: dict, receipt_ids: list[str],
                        reason: str) -> None:
        self._append("rejected_finding", {**finding, "receipt_ids": receipt_ids,
                                          "reason": reason})

    def adjudicate(self, warning_id: str, verdict: str,
                   receipt_ids: list[str], rationale: str) -> dict | None:
        w = self.warnings.get(warning_id)
        if w is None or w["status"] != "open":
            return None
        w["status"] = "confirmed" if verdict == "confirm" else "dismissed"
        self._append("adjudication", {"warning_id": warning_id, "verdict": verdict,
                                      "receipt_ids": receipt_ids, "rationale": rationale})
        if verdict == "confirm":
            self.committed.add((w.get("defect_class") or "",
                                w.get("record") or "", w.get("key") or ""))
        return w

    def seal(self) -> str:
        self._append("seal", {"n_entries": len(self.entries)})
        return self.entries[-1].entry_hash

    @property
    def root_hash(self) -> str:
        return self.entries[-1].entry_hash if self.entries else ZERO_HASH

    def to_jsonl(self) -> str:
        import json
        return "".join(json.dumps(e.model_dump(), ensure_ascii=False,
                                  sort_keys=True, default=str) + "\n"
                       for e in self.entries)

    def n_rejected(self) -> int:
        return sum(1 for e in self.entries if e.kind == "rejected_finding")


def digest_visible_files(world_dir: Path, rel_paths: list[str]) -> list[ArtifactDigest]:
    out = []
    for rel in sorted(rel_paths):
        data = (world_dir / rel).read_bytes()
        out.append(ArtifactDigest(rel_path=rel, sha256=hashlib.sha256(data).hexdigest(),
                                  byte_len=len(data)))
    return out
