"""ocr — pluggable OCR layer. PerfectLayoutOcr is the control backend (0%
CER, isolates agent reasoning); TesseractOcr is the open-source baseline with
real por error patterns. Caches are written once at generation time."""

from .base import OcrBackend, OcrSpan, cache_payload, full_text, write_cache
from .perfect import PerfectLayoutOcr
from .tesseract import TesseractOcr

BACKENDS = {
    "perfect": PerfectLayoutOcr,
    "tesseract": TesseractOcr,
}

__all__ = [
    "BACKENDS",
    "OcrBackend",
    "OcrSpan",
    "PerfectLayoutOcr",
    "TesseractOcr",
    "cache_payload",
    "full_text",
    "write_cache",
]
