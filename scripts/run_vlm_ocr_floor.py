"""Transcription-substitution floors: deskewed Tesseract and one-pass VLM-as-OCR.

Both floors keep the deterministic rules frozen (`ocr_rules` + `book4`) and
swap only where the transcript comes from:

  ocr_rules[_book4]          the world's own docs/ocr cache (generation-time Tesseract)
  ocr_rules[_book4]_reocr    this host's Tesseract on untouched pixels   (control, $0)
  ocr_rules[_book4]_deskew   deterministic deskew/clean-up + Tesseract   ($0, no model)
  ocr_rules[_book4]_vlm      stateless one-request-per-image VLM transcript

Every transcript lives OUTSIDE the measured world directories, under
results/v2/vlm_ocr/cache/<pool-tag>/<backend>/<noise>/seed<N>/<doc_id>.json,
so it can never become agent-visible evidence in a current or future rollout.
Worlds are read-only inputs to this script.

Usage (run from the repo root):

  # $0 local floors — build caches, then score
  uv run python scripts/run_vlm_ocr_floor.py ocr-cache --backend tess_raw    --noise noisy_scan
  uv run python scripts/run_vlm_ocr_floor.py ocr-cache --backend tess_deskew --noise noisy_scan

  # VLM transcription (needs OPENCODE_API_KEY in the environment; resumable)
  uv run python scripts/run_vlm_ocr_floor.py transcribe --noise noisy_scan --workers 4

  # score every floor whose cache is complete; rewrite the episodes file
  uv run python scripts/run_vlm_ocr_floor.py eval --noise noisy_scan

  uv run python scripts/run_vlm_ocr_floor.py status      # cache completeness
  uv run python scripts/run_vlm_ocr_floor.py fidelity    # token recall vs truth (telemetry)
  uv run python scripts/run_vlm_ocr_floor.py summary     # pool means + paired bootstrap

A different pool (e.g. the gen 2.2 confirmatory pool) is selected with
`--pool-root <dir> --pool-tag <name>`; outputs are kept apart per tag.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from malha.eval import ocr_floor as of
from malha.eval.arms import EXTERNAL_OCR_ARMS, run_arm
from malha.eval.scorer import score

OUT_ROOT = REPO / "results" / "v2" / "vlm_ocr"
DEFAULT_POOL = REPO / "results" / "v2" / "pool"
DEFAULT_TAG = "legacy_v21"
NOISES = ("clean", "mild_scan", "noisy_scan")
VLM_BACKEND = "vlm_glm-5.3-flash"
# arm -> cache backend directory
ARM_BACKEND = {
    "ocr_rules_reocr": "tess_raw", "ocr_rules_book4_reocr": "tess_raw",
    "ocr_rules_deskew": "tess_deskew", "ocr_rules_book4_deskew": "tess_deskew",
    "ocr_rules_vlm": VLM_BACKEND, "ocr_rules_book4_vlm": VLM_BACKEND,
}
# in-world reference arms, re-scored here so every row of a paired contrast
# comes from the same code revision and the same world bytes
REFERENCE_ARMS = ("malha_rules_book4", "ocr_rules", "ocr_rules_book4")
_LOCK = threading.Lock()


# ------------------------------------------------------------------- layout

def parse_seeds(spec: str | None) -> list[int] | None:
    """'501-530' | '501,502,510-512' | None (= every seed dir present)."""
    if not spec:
        return None
    out: list[int] = []
    for part in spec.split(","):
        part = part.strip()
        if "-" in part:
            a, b = part.split("-", 1)
            out.extend(range(int(a), int(b) + 1))
        elif part:
            out.append(int(part))
    return sorted(set(out))


def worlds(pool_root: Path, noise: str, seeds: list[int] | None) -> list[tuple[int, Path]]:
    base = pool_root / noise
    found = {int(p.name[4:]): p for p in base.glob("seed*")
             if p.name[4:].isdigit() and (p / "world.json").exists()}
    if seeds is None:
        return sorted(found.items())
    missing = [s for s in seeds if s not in found]
    if missing:
        raise SystemExit(f"{base}: missing worlds for seeds {missing[:10]}")
    return [(s, found[s]) for s in seeds]


def cache_dir(out_root: Path, tag: str, backend: str, noise: str, seed: int) -> Path:
    return out_root / "cache" / tag / backend / noise / f"seed{seed}"


def usage_path(out_root: Path, tag: str) -> Path:
    return out_root / f"usage_{tag}.jsonl"


def episodes_path(out_root: Path, tag: str) -> Path:
    return out_root / f"episodes_{tag}.jsonl"


def append_jsonl(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with _LOCK, path.open("a") as f:
        f.write(json.dumps(row, ensure_ascii=False, default=str, sort_keys=True) + "\n")


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(ln) for ln in path.read_text().splitlines() if ln.strip()]


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
    tmp.replace(path)


def _selected_noises(args) -> list[str]:
    return list(NOISES) if args.noise == "all" else [args.noise]


# ------------------------------------------------------------ local OCR cache

def _ocr_cache_job(job: tuple[str, str, str, bool, bool]) -> dict:
    world, cache, variant, keep_spans, force = job
    return of.build_tesseract_cache(world, cache, variant, keep_spans=keep_spans, force=force)


def cmd_ocr_cache(args) -> None:
    variant = of.TESS_BACKENDS[args.backend]
    version = of.tesseract_version()
    print(f"tesseract: {of.tesseract_cmd()} -> {version}; variant={variant}")
    jobs = []
    for noise in _selected_noises(args):
        for seed, d in worlds(args.pool_root, noise, args.seeds):
            jobs.append((str(d), str(cache_dir(args.out_root, args.pool_tag, args.backend,
                                               noise, seed)),
                         variant, args.keep_spans, args.force))
    written = kept = 0
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        for i, rep in enumerate(ex.map(_ocr_cache_job, jobs), 1):
            written += rep["written"]
            kept += rep["kept"]
            if i % 10 == 0 or i == len(jobs):
                print(f"{i}/{len(jobs)} worlds; rows written={written} kept={kept}")


# ------------------------------------------------------------- VLM transcribe

def api_key() -> str:
    for name in of.VLM_KEY_ENVS:
        if os.environ.get(name):
            return os.environ[name]
    raise SystemExit(f"one of {of.VLM_KEY_ENVS} must be set in the environment")


def make_post(key: str, base_url: str = of.VLM_BASE_URL, timeout: float = 300.0):
    """OpenAI-compatible chat/completions over stdlib urllib — the same
    endpoint, model route, and session-header requirement as the agent arm
    (`malha.model.api`), without needing the optional `api` extra."""
    url = base_url.rstrip("/") + "/chat/completions"
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json",
               "User-Agent": "malha-vlm-ocr-floor/1", **of.VLM_SESSION_HEADER}

    def post(body: dict) -> dict:
        req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="replace")[:200]
            raise RuntimeError(f"HTTP {e.code}: {detail}") from None
    return post


def transcribe_with_retries(post, world: Path, png: Path, cache: Path, model: str,
                            attempts: int = 3, sleep=time.sleep) -> dict:
    """<= `attempts` stateless calls. Every billed call is returned in
    `calls` (cost accounting counts retries). A document whose every attempt
    came back empty is pinned as `failed` — unread, not silently dropped; a
    transport error leaves no row, so a rerun retries it."""
    calls, err = [], ""
    for attempt in range(attempts):
        last = attempt == attempts - 1
        try:
            rec = of.transcribe_scan(post, world, png, cache, model, record_failure=False)
        except Exception as e:  # noqa: BLE001 — batch runner records transient API failure
            err = str(e)[:240]
            if "429" in err or "401" in err or "403" in err:
                break
            if not last:
                sleep(5 * (attempt + 1))
            continue
        calls.append(rec)
        if rec["status"] in ("ok", "cached"):
            return {"status": rec["status"], "calls": calls}
        if last:    # empty every time: pin as unread
            rec = of.transcribe_scan(post, world, png, cache, model, record_failure=True)
            calls.append(rec)
            return {"status": rec["status"], "calls": calls}
    return {"status": "error", "calls": calls, "error": err}


def cmd_transcribe(args) -> None:
    post = make_post(api_key())
    jobs = []
    for noise in _selected_noises(args):
        for seed, d in worlds(args.pool_root, noise, args.seeds):
            cache = cache_dir(args.out_root, args.pool_tag, VLM_BACKEND, noise, seed)
            for png in of.scan_paths(d):
                row = of.read_row(cache / f"{png.stem}.json")
                if not of.vlm_row_valid(row, of.sha256_file(png), args.model):
                    jobs.append((noise, seed, d, png, cache))
    if args.limit:
        jobs = jobs[:args.limit]
    print(f"vlm-ocr transcribe [{args.pool_tag}]: {len(jobs)} images to request")
    upath = usage_path(args.out_root, args.pool_tag)
    counts = {"ok": 0, "failed": 0, "error": 0, "cached": 0}

    def one(job):
        noise, seed, d, png, cache = job
        t0 = time.time()
        res = transcribe_with_retries(post, d, png, cache, args.model)
        for c in res["calls"]:
            if c["status"] != "cached":
                append_jsonl(upath, {"noise": noise, "seed": seed, **c})
        if res["status"] == "error":
            append_jsonl(upath, {"noise": noise, "seed": seed, "doc_id": png.stem,
                                 "status": "error", "error": res.get("error", "")})
        return res["status"], round(time.time() - t0, 1)

    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(one, j) for j in jobs]
        for i, fut in enumerate(as_completed(futs), 1):
            status, _dt = fut.result()
            counts[status] = counts.get(status, 0) + 1
            if i % 20 == 0 or i == len(futs):
                print(f"{i}/{len(futs)} {counts}")
    if counts["error"]:
        raise SystemExit(f"{counts['error']} transport/quota errors; rerun to resume "
                         "(completed images are cached)")


def usage_by_world(out_root: Path, tag: str) -> dict[tuple[str, int], dict[str, int]]:
    """Billed tokens per (noise, seed): every request that returned usage,
    including empty-transcript retries."""
    out: dict[tuple[str, int], dict[str, int]] = {}
    for r in read_jsonl(usage_path(out_root, tag)):
        if r.get("status") not in ("ok", "empty", "failed"):
            continue
        cur = out.setdefault((r["noise"], int(r["seed"])), {
            "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "n_requests": 0})
        for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
            cur[k] += int(r.get(k, 0) or 0)
        cur["n_requests"] += 1
    return out


# ----------------------------------------------------------------------- eval

def _cache_ready(world: Path, cache: Path, arm: str) -> tuple[bool, dict | str]:
    try:
        return True, of.require_cache(world, cache, EXTERNAL_OCR_ARMS[arm][1])
    except of.CacheError as e:
        return False, str(e)


def episode_row(arm: str, noise: str, seed: int, world: Path, cache: Path | None,
                usage: dict, pool_tag: str) -> dict:
    defects = json.loads((world / "defects.json").read_text())
    manifest = json.loads((world / "world.json").read_text())
    receita = Decimal(manifest["truth_fields"]["receita_bruta"])
    res = run_arm(arm, world, ocr_cache=cache)
    findings = [f.model_dump() if hasattr(f, "model_dump") else f for f in res.findings]
    s = score(defects, findings, receita, "neutral")
    row = {
        "arm": arm, "noise": noise, "seed": seed, "episode": 0,
        "world_id": manifest["world_id"], "findings": findings, "defects": defects,
        "receita_bruta": str(receita), "n_tool_calls": res.n_tool_calls, "n_rejected": 0,
        "neutral_loss": s["expected_loss_brl"], "tp": s["tp"], "fp": s["fp"], "fn": s["fn"],
        "pool_tag": pool_tag,
        "prompt_tokens": usage.get("prompt_tokens", 0),
        "completion_tokens": usage.get("completion_tokens", 0),
        "vlm_ocr_requests": usage.get("n_requests", 0),
    }
    if cache is not None:
        rep = of.cache_report(world, cache)
        sample = of.read_row(next(iter(sorted(cache.glob("*.json"))), Path("/nonexistent"))) or {}
        row["ocr_backend"] = {"name": sample.get("backend_name"),
                              "version": sample.get("backend_version"),
                              "preprocess": sample.get("preprocess"),
                              "n_scans": rep["n_scans"], "n_unread": len(rep["failed"])}
    return row


def cmd_eval(args) -> None:
    arms = args.arms.split(",") if args.arms else [*REFERENCE_ARMS, *ARM_BACKEND]
    unknown = [a for a in arms if a not in ARM_BACKEND and a not in REFERENCE_ARMS]
    if unknown:
        raise SystemExit(f"unknown arms {unknown}")
    usage = usage_by_world(args.out_root, args.pool_tag)
    path = episodes_path(args.out_root, args.pool_tag)
    rows = {(r["arm"], r["noise"], r["seed"]): r for r in read_jsonl(path)}
    n = 0
    skipped: dict[str, str] = {}
    for noise in _selected_noises(args):
        ws = worlds(args.pool_root, noise, args.seeds)
        for arm in arms:
            backend = ARM_BACKEND.get(arm)
            caches = {s: cache_dir(args.out_root, args.pool_tag, backend, noise, s)
                      for s, _ in ws} if backend else {}
            if backend:
                # all-or-nothing per (arm, noise): a pool mean over only the
                # worlds whose cache happened to finish is not a pool mean
                bad = [(s, m) for s, d in ws
                       for ok, m in [_cache_ready(d, caches[s], arm)] if not ok]
                if bad:
                    skipped[f"{arm}|{noise}"] = f"{len(bad)}/{len(ws)} worlds: {bad[0][1]}"
                    continue
            for seed, d in ws:
                u = usage.get((noise, seed), {}) if arm.endswith("_vlm") else {}
                rows[(arm, noise, seed)] = episode_row(arm, noise, seed, d, caches.get(seed),
                                                       u, args.pool_tag)
                n += 1
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("w") as f:
        for key in sorted(rows):
            f.write(json.dumps(rows[key], ensure_ascii=False, default=str, sort_keys=True) + "\n")
    tmp.replace(path)
    print(f"eval [{args.pool_tag}]: {n} rows scored; {len(rows)} rows in {path}")
    for k, why in sorted(skipped.items()):
        print(f"  SKIPPED {k}: {why}")
    if skipped and args.strict:
        raise SystemExit("incomplete caches (see SKIPPED above)")


# ------------------------------------------------------------ status/fidelity

def cmd_status(args) -> None:
    for noise in _selected_noises(args):
        ws = worlds(args.pool_root, noise, args.seeds)
        for backend in (*of.TESS_BACKENDS, VLM_BACKEND):
            tot = {"n_scans": 0, "n_ok": 0, "missing": 0, "stale": 0, "failed": 0}
            for seed, d in ws:
                rep = of.cache_report(d, cache_dir(args.out_root, args.pool_tag, backend,
                                                   noise, seed))
                tot["n_scans"] += rep["n_scans"]
                tot["n_ok"] += rep["n_ok"]
                for k in ("missing", "stale", "failed"):
                    tot[k] += len(rep[k])
            print(f"{args.pool_tag} {noise:11s} {backend:18s} worlds={len(ws)} {tot}")


def cmd_fidelity(args) -> None:
    """Transcript token recall against truth/ocr_perfect, per backend.
    Telemetry about the transcripts — never an input to an arm."""
    out = {}
    for noise in _selected_noises(args):
        ws = worlds(args.pool_root, noise, args.seeds)
        sources = {"pool_docs_ocr": lambda s, d: d / "docs" / "ocr"}
        for backend in (*of.TESS_BACKENDS, VLM_BACKEND):
            sources[backend] = (lambda s, d, b=backend, nz=noise:
                                cache_dir(args.out_root, args.pool_tag, b, nz, s))
        for name, loc in sources.items():
            agg: dict[str, int] = {}
            for seed, d in ws:
                for k, v in of.transcript_fidelity(d, loc(seed, d)).items():
                    agg[k] = agg.get(k, 0) + v
            if agg.get("n_docs", 0) == agg.get("n_missing", 0):
                continue    # backend not built for this slice
            for kind in ("all", "money", "date"):
                ref = agg[f"{kind}_ref"]
                agg[f"{kind}_recall"] = round(agg[f"{kind}_hit"] / ref, 4) if ref else None
            agg["n_worlds"] = len(ws)
            out[f"{name}|{noise}"] = agg
            print(f"{noise:11s} {name:18s} docs={agg['n_docs']} missing={agg['n_missing']} "
                  f"token={agg['all_recall']} money={agg['money_recall']} "
                  f"date={agg['date_recall']}")
    write_json(args.out_root / f"fidelity_{args.pool_tag}.json", {
        "pool_tag": args.pool_tag,
        "metric": "order-insensitive token recall vs truth/ocr_perfect (ratio of sums)",
        "why": "telemetry about transcripts; reads truth/, never feeds an arm",
        "by_source_noise": out})


# -------------------------------------------------------------------- summary

def paired_bootstrap(a: list[Decimal], b: list[Decimal], n_resamples: int = 10_000,
                     seed: int = 11) -> dict:
    """Mean(a - b) over paired worlds with a 95% percentile interval. Worlds
    are resampled — the world is the unit of randomness."""
    diffs = [float(x - y) for x, y in zip(a, b, strict=True)]
    rng = random.Random(seed)
    n = len(diffs)
    boots = sorted(sum(diffs[rng.randrange(n)] for _ in range(n)) / n
                   for _ in range(n_resamples))
    return {"n_worlds": n, "mean_diff_brl": round(sum(diffs) / n, 2),
            "ci95_brl": [round(boots[int(0.025 * n_resamples)], 2),
                         round(boots[int(0.975 * n_resamples)], 2)]}


SCAN_CLASSES = ("scan_personal_expense", "scan_cutoff_delivery", "scan_value_alteration",
                "scan_ineligible_credit_desc")
CONTRASTS = [
    ("ocr_rules_book4_reocr", "ocr_rules_book4"),          # binary drift (should be ~0)
    ("ocr_rules_book4_deskew", "ocr_rules_book4_reocr"),   # the deskew effect, same binary
    ("ocr_rules_book4_deskew", "ocr_rules_book4"),
    ("ocr_rules_book4_vlm", "ocr_rules_book4"),
    ("ocr_rules_book4_vlm", "ocr_rules_book4_deskew"),
    ("ocr_rules_book4_vlm", "malha_rules_book4"),
]


def summarize(rows: list[dict]) -> dict:
    by: dict[tuple[str, str], dict[int, dict]] = {}
    for r in rows:
        by.setdefault((r["arm"], r["noise"]), {})[r["seed"]] = r
    arms_out = {}
    for (arm, noise), per in sorted(by.items()):
        losses = [Decimal(per[s]["neutral_loss"]) for s in sorted(per)]
        cls = {c: [0, 0] for c in SCAN_CLASSES}
        for r in per.values():
            s = score(r["defects"], r["findings"], Decimal(r["receita_bruta"]), "neutral")
            for i, d in enumerate(r["defects"]):
                if d["defect_class"] in cls:
                    cls[d["defect_class"]][1] += 1
                    cls[d["defect_class"]][0] += i in s["matched_defects"]
        arms_out[f"{arm}|{noise}"] = {
            "n_worlds": len(per),
            "mean_neutral_loss_brl": str((sum(losses) / len(losses)).quantize(Decimal("0.01"))),
            "tp": sum(r["tp"] for r in per.values()),
            "fp": sum(r["fp"] for r in per.values()),
            "fn": sum(r["fn"] for r in per.values()),
            "scan_class_recall": {c: {"caught": v[0], "n": v[1]} for c, v in cls.items()},
            "prompt_tokens": sum(r.get("prompt_tokens", 0) for r in per.values()),
            "completion_tokens": sum(r.get("completion_tokens", 0) for r in per.values()),
            "vlm_ocr_requests": sum(r.get("vlm_ocr_requests", 0) for r in per.values()),
            "n_unread_scans": sum((r.get("ocr_backend") or {}).get("n_unread", 0)
                                  for r in per.values()),
        }
    contrasts = {}
    for noise in sorted({n for _, n in by}):
        for a, b in CONTRASTS:
            pa, pb = by.get((a, noise)), by.get((b, noise))
            if not pa or not pb:
                continue
            seeds = sorted(set(pa) & set(pb))
            if not seeds:
                continue
            contrasts[f"{a}_minus_{b}|{noise}"] = paired_bootstrap(
                [Decimal(pa[s]["neutral_loss"]) for s in seeds],
                [Decimal(pb[s]["neutral_loss"]) for s in seeds])
    return {"arms": arms_out, "paired_contrasts": contrasts,
            "why": "intervals resample worlds, not findings; loss profile = neutral; "
                   "negative difference = first arm loses fewer reais"}


def cmd_summary(args) -> None:
    rows = read_jsonl(episodes_path(args.out_root, args.pool_tag))
    if not rows:
        raise SystemExit("no episodes; run `eval` first")
    out = summarize(rows)
    out["pool_tag"] = args.pool_tag
    out["source"] = str(episodes_path(args.out_root, args.pool_tag).relative_to(REPO)) \
        if episodes_path(args.out_root, args.pool_tag).is_relative_to(REPO) \
        else str(episodes_path(args.out_root, args.pool_tag))
    write_json(args.out_root / f"summary_{args.pool_tag}.json", out)
    for k, v in out["arms"].items():
        print(f"{k:38s} n={v['n_worlds']:3d} loss={v['mean_neutral_loss_brl']:>10s} "
              f"tp={v['tp']} fp={v['fp']} fn={v['fn']}")
    for k, v in out["paired_contrasts"].items():
        print(f"{k}: {v['mean_diff_brl']} CI95 {v['ci95_brl']} (n={v['n_worlds']})")


# ----------------------------------------------------------------------- main

def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    cmds = {"ocr-cache": cmd_ocr_cache, "transcribe": cmd_transcribe, "eval": cmd_eval,
            "status": cmd_status, "fidelity": cmd_fidelity, "summary": cmd_summary}
    for name in cmds:
        p = sub.add_parser(name)
        p.add_argument("--pool-root", type=Path, default=DEFAULT_POOL)
        p.add_argument("--pool-tag", default=DEFAULT_TAG,
                       help="label keeping caches/episodes of different pools apart")
        p.add_argument("--out-root", type=Path, default=OUT_ROOT)
        p.add_argument("--noise", default="noisy_scan", choices=[*NOISES, "all"])
        p.add_argument("--seeds", type=parse_seeds, default=None,
                       help="e.g. 501-530 (default: every seed dir in the pool)")
        p.add_argument("--workers", type=int, default=4)
        if name == "ocr-cache":
            p.add_argument("--backend", required=True, choices=sorted(of.TESS_BACKENDS))
            p.add_argument("--keep-spans", action="store_true")
            p.add_argument("--force", action="store_true")
        if name == "transcribe":
            p.add_argument("--model", default=of.VLM_MODEL)
            p.add_argument("--limit", type=int, default=0, help="smoke: cap requests")
        if name == "eval":
            p.add_argument("--arms", default="", help="comma list (default: all floors)")
            p.add_argument("--strict", action="store_true",
                           help="exit non-zero if any arm was skipped for an incomplete cache")
    args = ap.parse_args(argv)
    args.pool_root = args.pool_root.resolve()
    args.out_root = args.out_root.resolve()
    cmds[args.cmd](args)


if __name__ == "__main__":
    main()
