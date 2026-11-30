"""Deterministic scan preprocessing for the `*_deskew` OCR floors.

Answers one reviewer question with a program instead of an argument: did
Tesseract collapse on `noisy_scan` only because nobody deskewed a +-3 degree
page? Everything here is numpy + Pillow (already core dependencies) — no
OpenCV, no learned model, no randomness. Same pixels in -> same pixels out.

Pipeline (`preprocess`), each stage individually switchable so the variant
that ships is chosen on DEV worlds, never on a measured pool:

  1. despeckle   3x3 median — removes salt-and-pepper without touching strokes
  2. deskew      projection-profile skew estimate, rotate back (bicubic)
  3. flatten     divide by a coarse background estimate — undoes the uneven
                 "thermal fade" illumination gradient
  4. stretch     percentile contrast stretch to full 0..255
  5. binarize    optional global Otsu threshold

The skew estimator is the classic projection-profile method: for a candidate
angle, project the dark pixels onto the axis perpendicular to the text lines
and score the sharpness (sum of squared bin counts) of that row histogram.
Text lines aligned with the bins give a spiky histogram; skewed lines smear
it. Search is coarse-to-fine over a bounded range, with ties broken toward 0
so the function is a deterministic pure function of the pixels.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageFilter

# /1 had the skew sign inverted (caught by tests before any measured cache was built)
PREPROCESS_VERSION = "deskew-pp/2"

# Search bounds for the skew estimate. The generator's worst regime rotates by
# +-3.0 degrees; the bound is wider so the estimator is not tuned to the
# generator's exact range (a real scanner feed can be worse).
MAX_SKEW_DEG = 6.0
_COARSE_STEP = 0.5
_FINE_STEP = 0.05
_ESTIMATE_WIDTH = 620          # estimator works on a downsampled copy


@dataclass(frozen=True)
class Variant:
    """One fixed preprocessing recipe. `name` is recorded in every cache row."""
    name: str
    despeckle: bool = True
    deskew: bool = True
    flatten: bool = True
    stretch: bool = True
    binarize: bool = False


VARIANTS: dict[str, Variant] = {
    # control: pixels untouched — re-OCR with the local binary only
    "raw": Variant("raw", despeckle=False, deskew=False, flatten=False,
                   stretch=False, binarize=False),
    # rotation only — isolates the deskew effect from denoising
    "deskew_only": Variant("deskew_only", despeckle=False, deskew=True,
                           flatten=False, stretch=False, binarize=False),
    # full greyscale clean-up
    "deskew": Variant("deskew"),
    # full clean-up + Otsu binarization
    "deskew_bin": Variant("deskew_bin", binarize=True),
}


def _to_gray(img: Image.Image) -> Image.Image:
    return img if img.mode == "L" else img.convert("L")


def despeckle(img: Image.Image) -> Image.Image:
    return _to_gray(img).filter(ImageFilter.MedianFilter(size=3))


def otsu_threshold(arr: np.ndarray) -> int:
    """Global Otsu threshold on a uint8 array (max between-class variance)."""
    hist = np.bincount(arr.ravel(), minlength=256).astype(np.float64)
    total = hist.sum()
    if total == 0:
        return 128
    w0 = np.cumsum(hist)
    w1 = total - w0
    cum = np.cumsum(hist * np.arange(256))
    with np.errstate(divide="ignore", invalid="ignore"):
        mu0 = cum / w0
        mu1 = (cum[-1] - cum) / w1
        between = w0 * w1 * (mu0 - mu1) ** 2
    between = np.nan_to_num(between, nan=0.0, posinf=0.0, neginf=0.0)
    return int(np.argmax(between))      # argmax returns the first max — deterministic


def _profile_score(xs: np.ndarray, ys: np.ndarray, angle_deg: float, n_bins: int) -> float:
    """Row-histogram sharpness after a candidate correction by `angle_deg`
    (counter-clockwise, PIL convention). Pure integer binning."""
    th = np.deg2rad(angle_deg)
    # A page skewed by +a degrees (PIL convention: counter-clockwise on
    # screen, y-down) has text lines y = y0 - x*tan(a). Rotating it by the
    # candidate correction c sends an ink pixel to row y*cos(c) - x*sin(c)
    # (centred coordinates), which is constant along a line exactly when
    # c = -a. tests/test_floors_ocr.py pins this sign against forge.scans.
    rows = ys * np.cos(th) - xs * np.sin(th)
    idx = np.floor(rows + n_bins / 2.0).astype(np.int64)
    idx = idx[(idx >= 0) & (idx < n_bins)]
    hist = np.bincount(idx, minlength=n_bins).astype(np.float64)
    return float(np.sum(hist * hist))


def estimate_skew(img: Image.Image, max_deg: float = MAX_SKEW_DEG) -> float:
    """Return the correction angle in degrees: `img.rotate(angle)` (PIL,
    counter-clockwise) makes the text lines horizontal. 0.0 for blank pages."""
    g = _to_gray(img)
    if g.width > _ESTIMATE_WIDTH:
        h = max(1, round(g.height * _ESTIMATE_WIDTH / g.width))
        g = g.resize((_ESTIMATE_WIDTH, h), Image.BILINEAR)
    g = g.filter(ImageFilter.MedianFilter(size=3))
    arr = np.asarray(g)
    ink = arr < min(otsu_threshold(arr), 200)
    ys, xs = np.nonzero(ink)
    if ys.size < 50:
        return 0.0
    cy, cx = (arr.shape[0] - 1) / 2.0, (arr.shape[1] - 1) / 2.0
    ysf, xsf = ys - cy, xs - cx
    n_bins = int(np.ceil(np.hypot(*arr.shape))) + 2

    def best(cands: list[float]) -> float:
        scored = [(_profile_score(xsf, ysf, a, n_bins), a) for a in cands]
        top = max(s for s, _ in scored)
        # tie-break toward the smallest |angle|, then the smaller angle
        return min((a for s, a in scored if s >= top * (1 - 1e-12)),
                   key=lambda a: (abs(a), a))

    n = round(max_deg / _COARSE_STEP)
    coarse = best([round(i * _COARSE_STEP, 4) for i in range(-n, n + 1)])
    m = round(_COARSE_STEP / _FINE_STEP)
    fine = best([round(coarse + i * _FINE_STEP, 4) for i in range(-m, m + 1)])
    return float(max(-max_deg, min(max_deg, fine)))


def rotate(img: Image.Image, angle_deg: float) -> Image.Image:
    if angle_deg == 0.0:
        return _to_gray(img)
    return _to_gray(img).rotate(angle_deg, resample=Image.BICUBIC, fillcolor=255)


def flatten_background(img: Image.Image) -> Image.Image:
    """Divide by a coarse paper-brightness estimate (grey dilation to erase
    ink, then a wide blur), so faded regions regain uniform paper white."""
    g = _to_gray(img)
    small = g.resize((max(1, g.width // 4), max(1, g.height // 4)), Image.BILINEAR)
    bg = small.filter(ImageFilter.MaxFilter(size=9)).filter(
        ImageFilter.GaussianBlur(radius=12)).resize(g.size, Image.BILINEAR)
    a = np.asarray(g).astype(np.float32)
    b = np.maximum(np.asarray(bg).astype(np.float32), 1.0)
    out = np.clip(a / b * 255.0, 0, 255)
    return Image.fromarray(np.rint(out).astype(np.uint8), mode="L")


def stretch_contrast(img: Image.Image, lo_pct: float = 1.0, hi_pct: float = 70.0) -> Image.Image:
    """Map the `lo_pct` percentile to 0 and the `hi_pct` percentile (paper —
    most of a document is background) to 255."""
    a = np.asarray(_to_gray(img)).astype(np.float32)
    lo, hi = np.percentile(a, [lo_pct, hi_pct])
    if hi - lo < 1.0:
        return _to_gray(img)
    out = np.clip((a - lo) / (hi - lo) * 255.0, 0, 255)
    return Image.fromarray(np.rint(out).astype(np.uint8), mode="L")


def binarize(img: Image.Image) -> Image.Image:
    a = np.asarray(_to_gray(img))
    t = otsu_threshold(a)
    return Image.fromarray(np.where(a > t, 255, 0).astype(np.uint8), mode="L")


def preprocess(img: Image.Image, variant: str | Variant = "deskew") -> tuple[Image.Image, dict]:
    """Apply one fixed recipe. Returns (image, meta); meta is written into the
    OCR cache row so every transcript names the exact pixels it was read from."""
    v = VARIANTS[variant] if isinstance(variant, str) else variant
    out = _to_gray(img)
    skew = 0.0
    if v.despeckle:
        out = despeckle(out)
    if v.deskew:
        skew = estimate_skew(out)
        out = rotate(out, skew)
    if v.flatten:
        out = flatten_background(out)
    if v.stretch:
        out = stretch_contrast(out)
    if v.binarize:
        out = binarize(out)
    return out, {"version": PREPROCESS_VERSION, "variant": v.name,
                 "skew_correction_deg": round(skew, 2)}
