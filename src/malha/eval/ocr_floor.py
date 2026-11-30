"""External OCR caches for the transcription-substitution floors.

Two families of floor arms re-read the scan pixels of an already-generated
world and feed the SAME frozen deterministic rules (`ocr_rules`, `book4`):

  * `*_reocr` / `*_deskew` — local Tesseract, without / with the deterministic
    preprocessing of `eval.preprocess`. No model calls. `*_reocr` is the
    same-binary control: it separates "deskew helped" from "this host's
    Tesseract build differs from the one that wrote the pool cache".
  * `*_vlm` — a stateless one-request-per-image VLM transcription (no tools,
    no history, no ledger, no SQL). The VLM is a sensor, never a judge: its
    output is text that programs then score.

Isolation contract (enforced here, tested in tests/test_floors_ocr.py):

  * A cache directory is never inside a world directory. Measured worlds are
    read-only inputs; a transcript written into `docs/` would become
    agent-visible evidence in every later rollout.
  * A cache row is valid only for the exact image bytes it was read from
    (`image_sha256`) and the exact reader (`backend_name`/`backend_version`,
    plus `preprocess.version`/`variant` or `prompt_sha256`).
  * Nothing here reads `truth/` or `defects.json`. `transcript_fidelity` does
    read `truth/ocr_perfect`, but it is telemetry ABOUT a cache and is never an
    input to any arm.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import unicodedata
from collections import Counter
from collections.abc import Callable
from pathlib import Path

from .preprocess import PREPROCESS_VERSION, VARIANTS, preprocess

TESSERACT_CONFIG = "--oem 1 --psm 6"      # identical to malha.ocr.tesseract.CONFIG
TESSERACT_LANG = "por"
TESSERACT_ENV = "MALHA_TESSERACT_CMD"

# cache backend key -> preprocessing variant
TESS_BACKENDS = {"tess_raw": "raw", "tess_deskew": "deskew"}

VLM_MODEL = "opencode-go/glm-5.3-flash"   # same weights/route as agent_v2_vlm+glm-flash
VLM_BASE_URL = "https://opencode.ai/zen/v1"
VLM_SESSION_HEADER = {"x-opencode-session": "malha-vlm-ocr-floor"}
VLM_KEY_ENVS = ("OPENCODE_API_KEY", "MODEL_PROVIDER_API_KEY")
VLM_MAX_TOKENS = 8192

# Frozen transcription prompt. It asks for text and nothing else: no audit
# question, no defect vocabulary, no taxonomy. Its hash is stored in every
# cache row, so a prompt edit invalidates old transcripts instead of mixing.
VLM_PROMPT = (
    "Transcribe every visible text fragment on this Brazilian fiscal scan in reading order. "
    "Preserve dates, CNPJs, document numbers, item descriptions, quantities, and monetary "
    "amounts exactly as printed, including accents and comma decimals. Output plain text only; "
    "no commentary, no markdown, no invented text."
)
VLM_PROMPT_SHA256 = hashlib.sha256(VLM_PROMPT.encode()).hexdigest()


class CacheError(ValueError):
    """An external OCR cache is missing, stale, misplaced, or incomplete."""


# ----------------------------------------------------------------- world I/O

def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def scan_paths(world_dir: str | Path) -> list[Path]:
    return sorted((Path(world_dir) / "docs" / "scans").glob("*.png"))


def scan_doc_type(doc_id: str, world_dir: str | Path | None = None) -> str:
    """Document type of a scan. Prefers the world's own agent-visible OCR
    metadata (a label, not transcript content); falls back to the id scheme."""
    if world_dir is not None:
        meta = Path(world_dir) / "docs" / "ocr" / f"{doc_id}.json"
        if meta.is_file():
            try:
                t = json.loads(meta.read_text()).get("doc_type")
            except json.JSONDecodeError:
                t = None
            if t:
                return t
    if doc_id.startswith("NFE-"):
        return "canhoto" if doc_id.endswith("-CANH") else "danfe"
    if doc_id.startswith("SERVICE-"):
        return "nfse"
    return "receipt"


def assert_external(cache_dir: str | Path, world_dir: str | Path) -> Path:
    """Refuse a cache location inside the world (or a world inside the cache).
    Returns the resolved cache path."""
    c, w = Path(cache_dir).resolve(), Path(world_dir).resolve()
    if c == w or w in c.parents or c in w.parents:
        raise CacheError(
            f"OCR cache {c} must live outside the measured world {w}: "
            "transcripts written into a world become agent-visible evidence")
    return c


def _atomic_write_json(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(row, ensure_ascii=False, sort_keys=True))
    tmp.replace(path)


def read_row(path: Path) -> dict | None:
    try:
        row = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return None
    return row if isinstance(row, dict) else None


def cache_report(world_dir: str | Path, cache_dir: str | Path,
                 expect: dict | None = None) -> dict:
    """Compare a cache against the world's current scan pixels.

    `expect` optionally pins reader identity, e.g.
    {"backend_name": "tesseract", "preprocess.variant": "deskew"}.
    """
    world_dir = Path(world_dir)
    cache = assert_external(cache_dir, world_dir)
    scans = scan_paths(world_dir)
    ok, missing, stale, failed = [], [], [], []
    for png in scans:
        row = read_row(cache / f"{png.stem}.json")
        if row is None:
            missing.append(png.stem)
            continue
        good = (row.get("image_sha256") == sha256_file(png)
                and row.get("doc_id") == png.stem)
        for k, v in (expect or {}).items():
            cur = row
            for part in k.split("."):
                cur = cur.get(part) if isinstance(cur, dict) else None
            good = good and cur == v
        if not good:
            stale.append(png.stem)
        elif row.get("status") == "failed":
            failed.append(png.stem)
        else:
            ok.append(png.stem)
    extra = sorted({p.stem for p in cache.glob("*.json")} - {p.stem for p in scans}) \
        if cache.is_dir() else []
    return {"n_scans": len(scans), "n_ok": len(ok), "missing": missing,
            "stale": stale, "failed": failed, "extra": extra}


def require_cache(world_dir: str | Path, cache_dir: str | Path,
                  expect: dict | None = None, allow_failed: bool = True) -> dict:
    """Raise CacheError unless every scan in the world has a valid cache row.

    `failed` rows are an explicit, recorded reader failure (empty transcript):
    the floor then simply cannot see that document — honest degradation — so
    they are allowed by default. Missing or stale rows never are.
    """
    rep = cache_report(world_dir, cache_dir, expect)
    problems = []
    if rep["missing"]:
        problems.append(f"{len(rep['missing'])} missing (e.g. {rep['missing'][0]})")
    if rep["stale"]:
        problems.append(f"{len(rep['stale'])} stale/mismatched (e.g. {rep['stale'][0]})")
    if rep["extra"]:
        problems.append(f"{len(rep['extra'])} rows for scans not in this world "
                        f"(e.g. {rep['extra'][0]})")
    if rep["failed"] and not allow_failed:
        problems.append(f"{len(rep['failed'])} failed transcriptions")
    if problems:
        raise CacheError(f"OCR cache {cache_dir} invalid for {world_dir}: " + "; ".join(problems))
    return rep


# ----------------------------------------------------------------- tesseract

def tesseract_cmd() -> str | None:
    """Binary used for the local floors: $MALHA_TESSERACT_CMD, else PATH."""
    cmd = os.environ.get(TESSERACT_ENV)
    if cmd:
        return cmd if (Path(cmd).is_file() or shutil.which(cmd)) else None
    return shutil.which("tesseract")


def tesseract_version(cmd: str | None = None) -> str:
    """Exact version string of the binary, e.g. '5.5.5+por+oem1+psm6'. The pool
    cache only says '5.x'; the external caches name the real build."""
    cmd = cmd or tesseract_cmd()
    if not cmd:
        raise CacheError("tesseract binary not found (PATH or $MALHA_TESSERACT_CMD)")
    out = subprocess.run([cmd, "--version"], capture_output=True, text=True, check=False)
    first = (out.stdout or out.stderr).splitlines()[0] if (out.stdout or out.stderr) else ""
    m = re.search(r"tesseract\s+v?([\w.\-]+)", first)
    ver = m.group(1) if m else "unknown"
    return f"{ver}+{TESSERACT_LANG}+oem1+psm6"


def tesseract_spans(image, cmd: str | None = None):
    """Run Tesseract on a PIL image; return malha.ocr OcrSpan list (same span
    construction as malha.ocr.tesseract.TesseractOcr.extract)."""
    import pytesseract

    from ..ocr.base import OcrSpan

    cmd = cmd or tesseract_cmd()
    if not cmd:
        raise CacheError("tesseract binary not found (PATH or $MALHA_TESSERACT_CMD)")
    pytesseract.pytesseract.tesseract_cmd = cmd
    # one thread per tesseract process: callers parallelize over worlds, and
    # OpenMP oversubscription makes multi-process OCR slower, not faster
    os.environ.setdefault("OMP_THREAD_LIMIT", "1")
    data = pytesseract.image_to_data(image, lang=TESSERACT_LANG, config=TESSERACT_CONFIG,
                                     output_type=pytesseract.Output.DICT)
    spans, seq = [], 0
    for i in range(len(data["text"])):
        text = (data["text"][i] or "").strip()
        if not text:
            continue
        try:
            conf = max(0.0, float(data["conf"][i]) / 100.0)
        except (TypeError, ValueError):
            conf = 0.0
        x, y = int(data["left"][i]), int(data["top"][i])
        w, h = int(data["width"][i]), int(data["height"][i])
        seq += 1
        spans.append(OcrSpan(span_id=f"t{seq:04d}", page=1, bbox=(x, y, x + w, y + h),
                             text=text, conf=round(conf, 4)))
    return spans


def tesseract_row(world_dir: str | Path, png: Path, variant: str,
                  version: str, cmd: str | None = None, keep_spans: bool = False) -> dict:
    """OCR one scan with one preprocessing variant; return the cache row. The
    row uses the pool's own cache_payload, so `full_text` goes through the
    same reading-order code as the in-world Tesseract cache."""
    from PIL import Image

    from ..ocr.base import cache_payload

    world_dir = Path(world_dir)
    raw = png.read_bytes()
    with Image.open(png) as im:
        im.load()
        img, meta = preprocess(im, variant)
    spans = tesseract_spans(img, cmd)
    row = cache_payload(png.stem, scan_doc_type(png.stem, world_dir),
                        str(png.relative_to(world_dir)), raw, "tesseract", version, spans)
    row["n_spans"] = len(row["spans"])
    if not keep_spans:
        row["spans"] = []       # rules read full_text only; keeps the cache small
    row["preprocess"] = meta
    row["status"] = "ok"
    return row


def build_tesseract_cache(world_dir: str | Path, cache_dir: str | Path,
                          variant: str = "deskew", keep_spans: bool = False,
                          force: bool = False) -> dict:
    """Write one row per scan of `world_dir` into the external `cache_dir`.
    Idempotent: a row valid for the current pixels, binary version, and
    preprocessing recipe is left untouched."""
    if variant not in VARIANTS:
        raise CacheError(f"unknown preprocessing variant {variant!r}")
    world_dir = Path(world_dir)
    cache = assert_external(cache_dir, world_dir)
    cmd = tesseract_cmd()
    version = tesseract_version(cmd)
    written = kept = 0
    for png in scan_paths(world_dir):
        out = cache / f"{png.stem}.json"
        row = None if force else read_row(out)
        if (row and row.get("image_sha256") == sha256_file(png)
                and row.get("backend_version") == version
                and (row.get("preprocess") or {}).get("version") == PREPROCESS_VERSION
                and (row.get("preprocess") or {}).get("variant") == variant):
            kept += 1
            continue
        _atomic_write_json(out, tesseract_row(world_dir, png, variant, version, cmd, keep_spans))
        written += 1
    return {"world": str(world_dir), "cache": str(cache), "variant": variant,
            "backend_version": version, "written": written, "kept": kept}


# ----------------------------------------------------------------------- VLM

def vlm_request_body(model: str, png_bytes: bytes) -> dict:
    """The complete, stateless request for one image: one user turn, the frozen
    prompt, one image. No system prompt, no tools, no prior turns."""
    b64 = base64.b64encode(png_bytes).decode()
    return {
        "model": model,
        "temperature": 0.0,
        "max_tokens": VLM_MAX_TOKENS,
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": VLM_PROMPT},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
        ]}],
    }


_FENCE = re.compile(r"^\s*```[\w-]*\s*\n(.*?)\n?```\s*$", re.DOTALL)


def clean_transcript(text: str) -> str:
    """Deterministic, content-preserving cleanup: strip one wrapping markdown
    code fence and surrounding whitespace. Never rewrites characters."""
    text = (text or "").strip()
    m = _FENCE.match(text)
    return (m.group(1) if m else text).strip()


def parse_vlm_response(resp: dict) -> tuple[str, dict]:
    """(transcript, usage+finish) from an OpenAI-compatible chat response."""
    choices = resp.get("choices") or [{}]
    msg = choices[0].get("message") or {}
    content = msg.get("content")
    if isinstance(content, list):   # some gateways return content parts
        content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
    u = resp.get("usage") or {}
    usage = {"prompt_tokens": int(u.get("prompt_tokens") or 0),
             "completion_tokens": int(u.get("completion_tokens") or 0),
             "total_tokens": int(u.get("total_tokens") or 0),
             "finish_reason": choices[0].get("finish_reason")}
    return clean_transcript(content or ""), usage


def vlm_backend_version(model: str) -> str:
    return f"{model}+onepass+prompt:{VLM_PROMPT_SHA256[:12]}"


def vlm_row_valid(row: dict | None, sha: str, model: str) -> bool:
    return bool(row and row.get("image_sha256") == sha
                and row.get("backend_version") == vlm_backend_version(model)
                and row.get("prompt_sha256") == VLM_PROMPT_SHA256
                and (row.get("full_text") or row.get("status") == "failed"))


def transcribe_scan(post: Callable[[dict], dict], world_dir: str | Path, png: Path,
                    cache_dir: str | Path, model: str = VLM_MODEL,
                    record_failure: bool = False) -> dict:
    """One stateless VLM call for one scan -> one external cache row.

    `post(body) -> response dict` is injected so tests never touch a network.
    Returns a usage record (status ok | cached | empty | failed). An empty
    transcript is NOT cached unless `record_failure` — the caller decides,
    after retries, to pin the document as unread (`status: failed`).
    """
    world_dir = Path(world_dir)
    cache = assert_external(cache_dir, world_dir)
    out = cache / f"{png.stem}.json"
    raw = png.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    base = {"doc_id": png.stem, "image_sha256": sha, "model": model}
    row = read_row(out)
    if vlm_row_valid(row, sha, model) and not (record_failure and row.get("status") == "failed"):
        return {**base, "status": "cached", "prompt_tokens": 0, "completion_tokens": 0,
                "total_tokens": 0}
    text, usage = parse_vlm_response(post(vlm_request_body(model, raw)))
    status = "ok" if text else ("failed" if record_failure else "empty")
    if text or record_failure:
        _atomic_write_json(out, {
            "backend_name": "vlm_onepass",
            "backend_version": vlm_backend_version(model),
            "doc_id": png.stem,
            "doc_type": scan_doc_type(png.stem, world_dir),
            "finish_reason": usage["finish_reason"],
            "full_text": text,
            "image_sha256": sha,
            "mean_conf": None,
            "model": model,
            "page_count": 1,
            "prompt_sha256": VLM_PROMPT_SHA256,
            "rel_path": str(png.relative_to(world_dir)),
            "spans": [],
            "status": status,
        })
    return {**base, "status": status, **usage}


# ------------------------------------------------------------------ telemetry

_MONEY_TOKEN = re.compile(r"^\d{1,3}(\.\d{3})*,\d{2}$")
_DATE_TOKEN = re.compile(r"^\d{2}/\d{2}/\d{4}$")


def _tokens(text: str) -> list[str]:
    return unicodedata.normalize("NFC", text or "").split()


def _recall(ref: Counter, hyp: Counter) -> tuple[int, int]:
    return sum(min(n, hyp.get(t, 0)) for t, n in ref.items()), sum(ref.values())


def transcript_fidelity(world_dir: str | Path, cache_dir: str | Path) -> dict:
    """Order-insensitive token recall of a cache against truth/ocr_perfect.

    Reading order differs by backend (the Tesseract cache is word-level, a VLM
    emits lines), so a multiset recall is the comparable statistic; an
    edit-distance CER would mostly measure ordering. Counts, not ratios, are
    returned so a pool-level figure is a ratio of sums.

    TELEMETRY ONLY: this reads `truth/` and must never feed an arm.
    """
    world_dir = Path(world_dir)
    cache = Path(cache_dir)
    tot = {"all": [0, 0], "money": [0, 0], "date": [0, 0]}
    n_docs = n_missing = 0
    for ref_p in sorted((world_dir / "truth" / "ocr_perfect").glob("*.json")):
        ref = _tokens(json.loads(ref_p.read_text()).get("full_text", ""))
        row = read_row(cache / ref_p.name)
        n_docs += 1
        if row is None:
            n_missing += 1
        hyp = Counter(_tokens((row or {}).get("full_text", "")))
        for name, pred in (("all", lambda t: True), ("money", _MONEY_TOKEN.match),
                           ("date", _DATE_TOKEN.match)):
            hit, n = _recall(Counter(t for t in ref if pred(t)), hyp)
            tot[name][0] += hit
            tot[name][1] += n
    return {"n_docs": n_docs, "n_missing": n_missing,
            **{f"{k}_hit": v[0] for k, v in tot.items()},
            **{f"{k}_ref": v[1] for k, v in tot.items()}}
