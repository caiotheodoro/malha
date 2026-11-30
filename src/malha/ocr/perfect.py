"""PerfectLayoutOcr — the control backend. Returns the exact spans emitted
at render time (1.00 confidence, 0% character error rate), isolating agent
reasoning from OCR noise. It is not a pixel algorithm: the truthful path is
from_layout() at generation time, when the renderer's span ground truth
exists. extract(image_path) therefore refuses — there is no layout to read.
"""

from __future__ import annotations

from pathlib import Path

from .base import OcrSpan


class PerfectLayoutOcr:
    name = "perfect_layout"
    version = "1.0"

    def extract(self, image_path: Path) -> list[OcrSpan]:
        raise RuntimeError(
            "PerfectLayoutOcr does not run on pixels — use from_layout() with "
            "the renderer's spans at generation time")

    def from_layout(self, spans: list[dict]) -> list[OcrSpan]:
        return [OcrSpan(span_id=s["span_id"], page=s.get("page", 1),
                        bbox=tuple(s["bbox"]), text=s["text"], conf=1.0)
                for s in spans]
