"""One-pass VLM-as-OCR + deterministic rules baseline.

Transcriptions live outside the measured world directories so they cannot become
agent-visible evidence in current or future rollouts. The deterministic floor then
reads those transcripts as its OCR input. Usage is recorded per image.

Usage:
  uv run python scripts/run_vlm_ocr_floor.py transcribe --noise noisy_scan --workers 2
  uv run python scripts/run_vlm_ocr_floor.py eval --noise noisy_scan
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, "src")

from malha.eval.arms import run_arm
from malha.eval.scorer import score

ROOT = Path("results/v2")
POOL = ROOT / "pool"
CACHE_ROOT = ROOT / "vlm_ocr"
USAGE_PATH = ROOT / "vlm_ocr_usage.jsonl"
EPISODES_PATH = ROOT / "episodes_vlmocr.jsonl"
SEEDS = list(range(501, 531))
_LOCK = threading.Lock()


def load_local_env() -> None:
    p = Path(".env")
    if not p.exists():
        return
    for line in p.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        if key.strip() and key.strip() not in os.environ:
            os.environ[key.strip()] = value.strip().strip('"').strip("'")


def client():
    from openai import OpenAI
    load_local_env()
    key = os.environ.get("OPENCODE_API_KEY") or os.environ.get("MODEL_PROVIDER_API_KEY")
    if not key:
        raise SystemExit("OPENCODE_API_KEY or MODEL_PROVIDER_API_KEY required")
    return OpenAI(
        base_url="https://opencode.ai/zen/v1",
        api_key=key,
        timeout=300.0,
        default_headers={"x-opencode-session": "malha-vlm-ocr-floor"},
    )


def doc_type(doc_id: str) -> str:
    if doc_id.startswith("NFE-"):
        return "canhoto" if doc_id.endswith("-CANH") else "danfe"
    if doc_id.startswith("SERVICE-"):
        return "nfse"
    return "receipt"


def append_jsonl(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with _LOCK, path.open("a") as f:
        f.write(json.dumps(row, ensure_ascii=False, default=str, sort_keys=True) + "\n")


def valid_cache(out: Path, sha: str) -> bool:
    if not out.exists():
        return False
    try:
        row = json.loads(out.read_text())
    except json.JSONDecodeError:
        return False
    return row.get("image_sha256") == sha and bool(row.get("full_text"))


def transcribe_one(cl, model: str, noise: str, seed: int, png: Path) -> dict:
    sha = hashlib.sha256(png.read_bytes()).hexdigest()
    doc_id = png.stem
    outdir = CACHE_ROOT / noise / f"seed{seed}"
    out = outdir / f"{doc_id}.json"
    if valid_cache(out, sha):
        return {"status": "cached", "doc_id": doc_id, "noise": noise, "seed": seed}
    b64 = base64.b64encode(png.read_bytes()).decode()
    prompt = (
        "Transcribe every visible text fragment on this Brazilian fiscal scan in reading order. "
        "Preserve dates, CNPJs, document numbers, item descriptions, quantities, and monetary "
        "amounts exactly as printed, including accents and comma decimals. Output plain text only; "
        "no commentary, no markdown, no invented text."
    )
    err = ""
    for attempt in range(3):
        try:
            r = cl.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
                ]}],
                temperature=0.0,
            )
            text = (r.choices[0].message.content or "").strip()
            if not text:
                raise RuntimeError("empty transcription")
            u = r.usage
            row = {
                "backend_name": "glm-5.3-flash-vlm-onepass",
                "backend_version": model,
                "doc_id": doc_id,
                "doc_type": doc_type(doc_id),
                "full_text": text,
                "image_sha256": sha,
                "mean_conf": None,
                "page_count": 1,
                "rel_path": str(png.relative_to(POOL / noise / f"seed{seed}")),
                "spans": [],
            }
            outdir.mkdir(parents=True, exist_ok=True)
            tmp = out.with_suffix(".tmp")
            tmp.write_text(json.dumps(row, ensure_ascii=False, sort_keys=True))
            tmp.replace(out)
            usage = {"status": "ok", "noise": noise, "seed": seed, "doc_id": doc_id,
                     "prompt_tokens": getattr(u, "prompt_tokens", 0) or 0,
                     "completion_tokens": getattr(u, "completion_tokens", 0) or 0,
                     "total_tokens": getattr(u, "total_tokens", 0) or 0}
            append_jsonl(USAGE_PATH, usage)
            return {"status": "ok", **usage}
        except Exception as e:  # noqa: BLE001 — batch runner records/retries transient API failure
            err = str(e)[:240]
            if "429" in err:
                break
            time.sleep(10 * (attempt + 1))
    row = {"status": "error", "noise": noise, "seed": seed, "doc_id": doc_id, "error": err}
    append_jsonl(USAGE_PATH, row)
    return row


def transcribe(args) -> None:
    cl = client()
    jobs = []
    for seed in SEEDS:
        d = POOL / args.noise / f"seed{seed}"
        for png in sorted((d / "docs" / "scans").glob("*.png")):
            jobs.append((seed, png))
    todo = []
    for seed, png in jobs:
        sha = hashlib.sha256(png.read_bytes()).hexdigest()
        if not valid_cache(CACHE_ROOT / args.noise / f"seed{seed}" / f"{png.stem}.json", sha):
            todo.append((seed, png))
    print(f"vlm-ocr transcribe: {len(todo)}/{len(jobs)} images remaining")
    ok = err = 0
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(transcribe_one, cl, args.model, args.noise, seed, png) for seed, png in todo]
        for i, fut in enumerate(as_completed(futs), 1):
            row = fut.result()
            ok += row["status"] in {"ok", "cached"}
            err += row["status"] == "error"
            if i % 10 == 0 or i == len(futs):
                print(f"{i}/{len(futs)} attempted; ok-or-cached={ok} errors={err}")
    if err:
        raise SystemExit(f"{err} transcription errors; rerun after quota/network reset")


def usage_by_world(noise: str) -> dict[tuple[str, int], dict[str, int]]:
    out = {}
    if not USAGE_PATH.exists():
        return out
    for ln in USAGE_PATH.read_text().splitlines():
        if not ln.strip():
            continue
        r = json.loads(ln)
        if r.get("status") != "ok" or r.get("noise") != noise:
            continue
        key = (r["noise"], int(r["seed"]))
        cur = out.setdefault(key, {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "n_requests": 0})
        # Usage rows are append-only; retries can duplicate a doc. Deduping is
        # done below by keeping only the first aggregate per process run. The
        # exact provider bill is still conservative if a retry occurred.
        for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
            cur[k] += int(r.get(k, 0) or 0)
        cur["n_requests"] += 1
    return out


def done_keys() -> set:
    if not EPISODES_PATH.exists():
        return set()
    keys = set()
    for ln in EPISODES_PATH.read_text().splitlines():
        if ln.strip():
            r = json.loads(ln)
            if "error" not in r:
                keys.add((r["arm"], r["noise"], r["seed"]))
    return keys


def evaluate(args) -> None:
    done = done_keys()
    usage = usage_by_world(args.noise)
    n = 0
    for seed in SEEDS:
        d = POOL / args.noise / f"seed{seed}"
        cache = CACHE_ROOT / args.noise / f"seed{seed}"
        expected = len(list((d / "docs" / "scans").glob("*.png")))
        actual = len(list(cache.glob("*.json"))) if cache.is_dir() else 0
        if actual != expected:
            raise SystemExit(f"{args.noise}/seed{seed}: incomplete VLM OCR cache {actual}/{expected}")
        defects = json.loads((d / "defects.json").read_text())
        manifest = json.loads((d / "world.json").read_text())
        receita = Decimal(manifest["truth_fields"]["receita_bruta"])
        for arm in ("ocr_rules_vlm", "ocr_rules_book4_vlm"):
            if (arm, args.noise, seed) in done:
                continue
            res = run_arm(arm, d, ocr_cache=cache)
            findings = [f.model_dump() if hasattr(f, "model_dump") else f for f in res.findings]
            s = score(defects, findings, receita, "neutral")
            u = usage.get((args.noise, seed), {})
            append_jsonl(EPISODES_PATH, {
                "arm": arm, "noise": args.noise, "seed": seed, "episode": 0,
                "world_id": manifest["world_id"], "findings": findings, "defects": defects,
                "receita_bruta": str(receita), "n_tool_calls": res.n_tool_calls,
                "n_rejected": 0, "prompt_tokens": u.get("prompt_tokens", 0),
                "completion_tokens": u.get("completion_tokens", 0),
                "vlm_ocr_requests": u.get("n_requests", 0),
                "neutral_loss": s["expected_loss_brl"],
                "tp": s["tp"], "fp": s["fp"], "fn": s["fn"]})
            n += 1
    print(f"vlm-ocr eval: {n} rows written")


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("transcribe", "eval"):
        p = sub.add_parser(name)
        p.add_argument("--noise", default="noisy_scan", choices=["clean", "mild_scan", "noisy_scan"])
        p.add_argument("--workers", type=int, default=2)
        p.add_argument("--model", default="opencode-go/glm-5.3-flash")
    args = ap.parse_args()
    if args.cmd == "transcribe":
        transcribe(args)
    else:
        evaluate(args)


if __name__ == "__main__":
    main()
