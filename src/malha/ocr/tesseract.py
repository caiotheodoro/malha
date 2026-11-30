"""TesseractOcr — open-source baseline OCR (pytesseract, lang=por, pinned
config --oem 1 --psm 6). Optional: requires the tesseract binary with por
traineddata on the host. The backend never ships its own model; if the
binary is missing the error says so plainly.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

from .base import OcrSpan

CONFIG = "--oem 1 --psm 6"
LANG = "por"


TESSERACT_ENV = "MALHA_TESSERACT_CMD"


def tesseract_cmd() -> str | None:
    """The binary: $MALHA_TESSERACT_CMD if set, else `tesseract` on PATH."""
    cmd = os.environ.get(TESSERACT_ENV)
    if cmd:
        return cmd if Path(cmd).is_file() else None
    return shutil.which("tesseract")


def binary_version(cmd: str | None = None) -> str | None:
    """Exact build of the binary, e.g. '5.5.5' — None when it cannot be read."""
    cmd = cmd or tesseract_cmd()
    if not cmd:
        return None
    out = subprocess.run([cmd, "--version"], capture_output=True, text=True, check=False)
    m = re.search(r"tesseract\s+v?(\d+\.\d+(?:\.\d+)?)", out.stdout + out.stderr)
    return m.group(1) if m else None


class TesseractOcr:
    name = "tesseract"
    # legacy label, written by gen <= 2.1 whatever binary actually ran
    version = f"5.x+{LANG}+oem1+psm6"

    def __init__(self, lang: str = LANG):
        self.lang = lang
        # gen 2.2: the OCR cache names the build that produced it
        real = binary_version()
        if real:
            self.version = f"{real}+{LANG}+oem1+psm6"

    @staticmethod
    def available() -> bool:
        return tesseract_cmd() is not None

    def extract(self, image_path: Path) -> list[OcrSpan]:
        if not self.available():
            raise RuntimeError(
                "tesseract binary not found on PATH — install tesseract with "
                "por traineddata, or use the perfect_layout backend")
        try:
            import pytesseract
        except ImportError as e:
            raise RuntimeError(
                "pytesseract not installed — uv sync --extra ocr") from e
        pytesseract.pytesseract.tesseract_cmd = tesseract_cmd()
        data = pytesseract.image_to_data(
            str(image_path), lang=self.lang, config=CONFIG,
            output_type=pytesseract.Output.DICT)
        spans: list[OcrSpan] = []
        seq = 0
        n = len(data["text"])
        for i in range(n):
            text = (data["text"][i] or "").strip()
            if not text:
                continue
            try:
                conf = float(data["conf"][i]) / 100.0
            except (TypeError, ValueError):
                conf = 0.0
            if conf < 0:
                conf = 0.0
            x, y = int(data["left"][i]), int(data["top"][i])
            w, h = int(data["width"][i]), int(data["height"][i])
            seq += 1
            spans.append(OcrSpan(span_id=f"t{seq:04d}", page=1,
                                 bbox=(x, y, x + w, y + h),
                                 text=text, conf=round(conf, 4)))
        return spans
