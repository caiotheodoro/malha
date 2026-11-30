"""OCR backend protocol + shared cache format.

The cache rule (V2_PLAN §4.3): OCR runs once at generation time and the
result is written to docs/ocr/<doc_id>.json — episodes read the cache, so
rollouts are fast and byte-reproducible. The cache carries backend identity
because a cache is only valid for the (backend, version, image hash) triple
that produced it.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel


class OcrSpan(BaseModel):
    span_id: str
    page: int
    bbox: tuple[int, int, int, int]  # (x0, y0, x1, y1) in pixels
    text: str
    conf: float                      # 0.0..1.0


class OcrBackend(Protocol):
    name: str
    version: str

    def extract(self, image_path: Path) -> list[OcrSpan]: ...


def reading_order(spans: list[OcrSpan]) -> list[OcrSpan]:
    """Sort spans into reading order: top-to-bottom lines, left-to-right
    within a line (line grouping by y-overlap tolerance)."""
    def key(s: OcrSpan):
        x0, y0, _x1, y1 = s.bbox
        h = max(1, y1 - y0)
        line = round(y0 / max(h * 1.6, 12))
        return (s.page, line, y0, x0)
    return sorted(spans, key=key)


def full_text(spans: list[OcrSpan]) -> str:
    return "\n".join(s.text for s in reading_order(spans))


def cache_payload(doc_id: str, doc_type: str, rel_path: str, image_bytes: bytes,
                  backend_name: str, backend_version: str,
                  spans: list[OcrSpan]) -> dict:
    ordered = reading_order(spans)
    mean_conf = (sum(s.conf for s in ordered) / len(ordered)) if ordered else 0.0
    return {
        "doc_id": doc_id,
        "doc_type": doc_type,
        "rel_path": rel_path,
        "image_sha256": hashlib.sha256(image_bytes).hexdigest(),
        "backend_name": backend_name,
        "backend_version": backend_version,
        "page_count": max((s.page for s in ordered), default=1),
        "mean_conf": round(mean_conf, 4),
        "full_text": full_text(ordered),
        "spans": [{"span_id": s.span_id, "page": s.page,
                   "bbox": list(s.bbox), "text": s.text, "conf": s.conf}
                  for s in ordered],
    }


def write_cache(payload: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, sort_keys=True))
