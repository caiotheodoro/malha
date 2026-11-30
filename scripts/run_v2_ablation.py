"""v2 / v2.2 ablation runner — generate pool, oracle gate, scripted + API arms.

Legacy usage (unchanged; defaults reproduce the v2.1 layout under results/v2):
  uv run python scripts/run_v2_ablation.py generate   # 30 seeds x 3 noises
  uv run python scripts/run_v2_ablation.py gate       # oracle agreement 100% or die
  uv run python scripts/run_v2_ablation.py scripted   # free arms everywhere
  uv run python scripts/run_v2_ablation.py api --family gemini-flash [--noises clean,mild_scan,noisy_scan]

Cloud-parallel usage (v2.2; every path explicit, one lane = one output file):
  uv run python scripts/run_v2_ablation.py api \
      --pool-root results/v22/pool --pool-label v22 --seeds 601-660 \
      --noises noisy_scan --family glm-flash --variants agent_v2_vlm_book4 \
      --episodes 1 --shard 0/4 --expect-gen-version 2.2 \
      --out results/v22/shards/v22/noisy_scan/agent_v2_vlm_book4+glm-flash/shard-00-of-04.jsonl

Guarantees (see docs/V22_RUNNER.md):
  * explicit pool root (--pool-root) and explicit episodes path (--out with a
    path separator or .jsonl absolute/relative path; a bare name keeps the
    legacy "<root>/<name>" meaning);
  * one writer per output file — a non-blocking lane lock (<out>.lock) makes a
    second concurrent runner on the same file exit with code 3 instead of
    interleaving; shards (--shard i/n) partition WORLDS, so lanes never overlap;
  * resume-safe JSONL — reruns skip completed cells; error rows are never
    treated as done and are retried on the next pass / invocation;
  * every row carries provenance: pool label, gen_version, scan_noise,
    ocr_backend, world signature, arm / variant / family / model, pre-pass,
    token usage and measured-token cost;
  * deterministic job order (noise, seed, variant, episode); scripted rows are
    written in that order, API rows are sorted by scripts/merge_v22_shards.py.

Raw findings + defects + receita are stored per episode so the table builders
re-score across the full sensitivity grid (Gate 4: single scoring path).
"""
from __future__ import annotations

import argparse
import fcntl
import importlib
import importlib.util
import inspect
import json
import os
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

from malha.eval.scorer import score
from malha.forge.generator import build_world, emit

RUNNER_VERSION = "v22-runner-1"
ROOT = Path("results/v2")

# exit codes the campaign orchestrator keys on
EXIT_OK = 0
EXIT_GATE_FAILED = 1
EXIT_USAGE = 2
EXIT_LANE_LOCKED = 3
EXIT_ERRORS_REMAIN = 4
EXIT_QUOTA = 75  # EX_TEMPFAIL — quota circuit breaker tripped, retry later


def load_local_env() -> None:
    """Load .env for unattended runs without printing or overriding shell env."""
    p = Path(".env")
    if not p.exists():
        return
    for line in p.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if key and key not in os.environ:
            os.environ[key] = value.strip().strip('"').strip("'")


load_local_env()
POOL = ROOT / "pool"
SEEDS = list(range(501, 531))
NOISES = ["clean", "mild_scan", "noisy_scan"]
SCRIPTED_ARMS = ["file_as_is", "flag_everything", "malha_rules", "ocr_rules",
                 "malha_rules_book4", "ocr_rules_book4"]

# ---------------------------------------------------------------------------
# Agent variant registry. `prepass` names the deterministic rule set that the
# env runs in the mandatory zero-budget pre-pass. "malha_rules" is what
# AuditoriaEnvV2 has always done; anything else needs env support (see
# _make_env) and fails CLOSED — an arm is never silently run with a weaker
# pre-pass than its name claims.
# ---------------------------------------------------------------------------
DEFAULT_PREPASS = "malha_rules"
VARIANT_SPECS: dict[str, dict] = {
    "agent_v1": {"env": "v1", "prepass": None, "enforce_ledger": False, "vision": False},
    "agent_v1_postd042": {"env": "v1", "prepass": None, "enforce_ledger": False,
                          "vision": False},
    "agent_v2_sql": {"env": "v2", "prepass": DEFAULT_PREPASS, "enforce_ledger": False,
                     "vision": False},
    "agent_v2_ledger": {"env": "v2", "prepass": DEFAULT_PREPASS, "enforce_ledger": True,
                        "vision": False},
    "agent_v2_fixed": {"env": "v2", "prepass": DEFAULT_PREPASS, "enforce_ledger": True,
                       "vision": False},
    "agent_v2_vlm": {"env": "v2", "prepass": DEFAULT_PREPASS, "enforce_ledger": True,
                     "vision": True},
    # maximized hybrid: book4 rules in the pre-pass, pixel-vision agent on the
    # residual. PRE-REGISTRATION-V3.md §3 registers ocr_rules_book4 as the
    # pre-pass; --prepass overrides it and is recorded per row (exploratory).
    "agent_v2_vlm_book4": {"env": "v2", "prepass": "ocr_rules_book4",
                           "enforce_ledger": True, "vision": True},
}


class InterfaceMissing(RuntimeError):
    """A cross-lane interface this arm needs is not available in the tree."""


def variant_spec(variant: str) -> dict:
    """Longest-prefix lookup so e.g. agent_v2_vlm_book4 does not resolve to
    agent_v2_vlm. Unknown v2 names keep the historical defaults."""
    for name in sorted(VARIANT_SPECS, key=len, reverse=True):
        if variant == name:
            return dict(VARIANT_SPECS[name], variant=name)
    if variant.startswith("agent_v1"):
        return dict(VARIANT_SPECS["agent_v1"], variant=variant)
    return {"env": "v2", "prepass": DEFAULT_PREPASS,
            "enforce_ledger": not variant.startswith("agent_v2_sql"),
            "vision": variant.startswith("agent_v2_vlm"), "variant": variant}


def parse_seeds(spec: str) -> list[int]:
    """'601-660', '501,503,510-512' -> sorted unique ints."""
    out: set[int] = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            lo, hi = part.split("-", 1)
            out.update(range(int(lo), int(hi) + 1))
        else:
            out.add(int(part))
    if not out:
        raise ValueError(f"empty seed spec: {spec!r}")
    return sorted(out)


def parse_shard(spec: str | None) -> tuple[int, int]:
    if not spec:
        return (0, 1)
    i, n = spec.split("/", 1)
    i, n = int(i), int(n)
    if n < 1 or not 0 <= i < n:
        raise ValueError(f"bad shard {spec!r}: need 0 <= i < n")
    return (i, n)


def shard_seeds(seeds: list[int], shard: tuple[int, int]) -> list[int]:
    """Partition WORLDS by position in the sorted seed list. Every world lands
    in exactly one shard regardless of what is already done."""
    i, n = shard
    return [s for k, s in enumerate(sorted(seeds)) if k % n == i]


@dataclass
class RunConfig:
    root: Path = ROOT
    pool_root: Path = POOL
    pool_label: str = "legacy_v2"
    seeds: list[int] = field(default_factory=lambda: list(SEEDS))
    noises: list[str] = field(default_factory=lambda: list(NOISES))
    shard: tuple[int, int] = (0, 1)
    out: Path | None = None
    traj_dir: Path | None = None
    expect_gen_version: str | None = None
    expect_ocr_backend: str | None = None  # checked on non-clean worlds
    prepass_override: str | None = None
    env_factory: str | None = None
    arm_factory: str | None = None
    ocr_cache_root: Path | None = None
    quota_breaker: int = 8
    max_jobs: int | None = None
    noise_cost_control: bool = True  # legacy: sql / v1 variants on clean only
    extended: bool = False  # explicit v2.2 lane: extended provenance + run log

    def world_dir(self, seed: int, noise: str) -> Path:
        return Path(self.pool_root) / noise / f"seed{seed}"

    def lane_seeds(self) -> list[int]:
        return shard_seeds(self.seeds, self.shard)


def _default_cfg() -> RunConfig:
    # read module globals at call time so legacy monkeypatching of ROOT/POOL/SEEDS works
    return RunConfig(root=ROOT, pool_root=POOL, seeds=list(SEEDS), noises=list(NOISES))


def resolve_out(root: Path, out: str | None, default_name: str) -> Path:
    """A bare file name keeps the legacy '<root>/<name>' meaning; anything with
    a directory component is an explicit path."""
    if not out:
        return Path(root) / default_name
    p = Path(out)
    if p.is_absolute() or len(p.parts) > 1:
        return p
    return Path(root) / p


def world_dir(seed: int, noise: str) -> Path:
    return POOL / noise / f"seed{seed}"


# ---------------------------------------------------------------------------
# generate / gate
# ---------------------------------------------------------------------------
def _generate_one(args: tuple[str, int, str]) -> int:
    d_s, seed, noise = args
    d = Path(d_s)
    if (d / "world.json").exists():
        return 0
    # emit into a private temp dir and rename: a crashed or concurrent
    # generator can never leave a half-written world that looks complete
    tmp = d.with_name(f".{d.name}.tmp-{os.getpid()}")
    emit(build_world(seed, defect_classes=None), tmp, scan_noise=noise)
    d.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.rename(tmp, d)
    except OSError:
        # another lane finished the same world first — keep theirs (identical
        # bytes by determinism), leave ours for inspection, never delete
        if not (d / "world.json").exists():
            raise
        return 0
    return 1


def generate(cfg: RunConfig | None = None, workers: int = 1) -> None:
    cfg = cfg or _default_cfg()
    t0 = time.time()
    todo = [(str(cfg.world_dir(seed, noise)), seed, noise)
            for noise in cfg.noises for seed in cfg.lane_seeds()]
    if workers > 1:
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(max_workers=workers) as ex:
            n = sum(ex.map(_generate_one, todo))
    else:
        n = sum(_generate_one(t) for t in todo)
    print(f"generated {n} worlds in {time.time() - t0:.0f}s under {cfg.pool_root}")


def gate(cfg: RunConfig | None = None, gate_out: Path | None = None) -> None:
    """Guard §5.1: oracle recomputation must recover every injected defect in
    every pool world, from artifacts only."""
    from malha.oracle.oracle import agreement, recompute
    cfg = cfg or _default_cfg()
    bad = []
    total = 0
    gen_versions: dict[str, int] = {}
    for noise in cfg.noises:
        for seed in cfg.lane_seeds():
            d = cfg.world_dir(seed, noise)
            if not (d / "world.json").exists():
                bad.append((noise, seed, "missing"))
                continue
            gv = str(json.loads((d / "world.json").read_text()).get("gen_version"))
            gen_versions[gv] = gen_versions.get(gv, 0) + 1
            if cfg.expect_gen_version and gv != cfg.expect_gen_version:
                bad.append((noise, seed, f"gen_version {gv} != {cfg.expect_gen_version}"))
            findings = recompute((d / "ecd.txt").read_text(),
                                 (d / "efd_contrib.txt").read_text(),
                                 (d / "postings.jsonl").read_text())
            defects = json.loads((d / "defects.json").read_text())
            ocr_texts = {}
            # oracle evidence base: the perfect cache (truth/), never the
            # degraded agent-visible one — the gate judges the WORLD, not the OCR
            ocr_dir = d / "truth" / "ocr_perfect"
            if not ocr_dir.is_dir():
                ocr_dir = d / "docs" / "ocr"
            if ocr_dir.is_dir():
                for jp in ocr_dir.glob("*.json"):
                    ocr_texts[jp.stem] = json.loads(jp.read_text()).get("full_text", "")
            g = agreement(defects, findings, (d / "efd_contrib.txt").read_text(),
                          (d / "postings.jsonl").read_text(), ocr_texts)
            total += 1
            if g["agreement"] != 1.0:
                bad.append((noise, seed, f"agreement {g['agreement']:.2f}"))
    report = {"n_worlds": total, "n_fail": len(bad), "failures": bad}
    if gate_out is not None or cfg.extended:
        # explicit-pool runs record what was gated; the legacy report keeps
        # its historical three-key shape byte-for-byte
        report.update({"pool_root": str(cfg.pool_root), "pool_label": cfg.pool_label,
                       "seeds": cfg.lane_seeds(), "noises": cfg.noises,
                       "gen_versions": gen_versions,
                       "expect_gen_version": cfg.expect_gen_version})
    gate_out = gate_out or (Path(cfg.root) / "oracle_gate.json")
    gate_out.parent.mkdir(parents=True, exist_ok=True)
    gate_out.write_text(json.dumps(report, indent=1))
    if bad:
        print(f"ORACLE GATE FAILED: {len(bad)}/{total}")
        for b in bad[:10]:
            print(" ", b)
        sys.exit(EXIT_GATE_FAILED)
    print(f"ORACLE GATE: {total}/{total} worlds 100%")


# ---------------------------------------------------------------------------
# JSONL plumbing: lane lock, repair, done keys, locked append
# ---------------------------------------------------------------------------
def _world_ctx(d: Path):
    defects = json.loads((d / "defects.json").read_text())
    manifest = json.loads((d / "world.json").read_text())
    receita = Decimal(manifest["truth_fields"]["receita_bruta"])
    return defects, receita, manifest["world_id"], manifest


def read_rows(path: Path) -> tuple[list[dict], int]:
    """Parse a JSONL shard. Returns (rows, n_corrupt). A torn line (crash
    mid-write) is counted and skipped — its cell is simply not done."""
    rows, corrupt = [], 0
    if not Path(path).exists():
        return rows, corrupt
    with Path(path).open() as f:
        for ln in f:
            if not ln.strip():
                continue
            try:
                r = json.loads(ln)
            except json.JSONDecodeError:
                corrupt += 1
                continue
            if isinstance(r, dict):
                rows.append(r)
            else:
                corrupt += 1
    return rows, corrupt


def row_key(r: dict) -> tuple:
    return (r["arm"], r["noise"], r["seed"], r.get("episode", 0))


def _done_keys(path: Path) -> set:
    rows, _ = read_rows(path)
    # errors are retried, never treated as done
    return {row_key(r) for r in rows if "error" not in r}


def _append(path: Path, row: dict) -> None:
    """One row = one write() on an O_APPEND fd under an exclusive flock, so
    even two processes that bypass the lane lock cannot interleave bytes."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = (json.dumps(row, default=str) + "\n").encode()
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        os.write(fd, data)
    finally:
        os.close(fd)


def _repair_tail(path: Path) -> bool:
    """If a previous run died mid-write the file does not end in a newline;
    terminate the torn line so the next row starts clean. Never truncates."""
    path = Path(path)
    if not path.exists() or path.stat().st_size == 0:
        return False
    with path.open("rb") as f:
        f.seek(-1, os.SEEK_END)
        if f.read(1) == b"\n":
            return False
    fd = os.open(path, os.O_WRONLY | os.O_APPEND)
    try:
        os.write(fd, b"\n")
    finally:
        os.close(fd)
    return True


class LaneLock:
    """Exclusive, non-blocking, process-lifetime lock on <out>.lock. The
    kernel drops it when the process dies, so a crashed lane never wedges."""

    def __init__(self, out: Path):
        self.path = Path(str(out) + ".lock")
        self.fd: int | None = None

    def acquire(self) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT, 0o644)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            return False
        self.fd = fd
        return True

    def release(self) -> None:
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None

    def __enter__(self):
        if not self.acquire():
            print(f"LANE LOCKED: another runner owns {self.path.with_suffix('')} — "
                  f"give each concurrent lane its own --out", file=sys.stderr)
            sys.exit(EXIT_LANE_LOCKED)
        return self

    def __exit__(self, *exc):
        self.release()


def _git_state() -> dict:
    def run(*a: str) -> str:
        try:
            return subprocess.run(["git", *a], cwd=REPO, capture_output=True,
                                  text=True, timeout=20, check=False).stdout.strip()
        except Exception:  # noqa: BLE001 — provenance is best-effort, never fatal
            return ""
    return {"commit": run("rev-parse", "HEAD"),
            "dirty": bool(run("status", "--porcelain", "--untracked-files=no"))}


def _log_run(out: Path, cmd: str, cfg: RunConfig, extra: dict) -> None:
    """Sidecar <out>.runs.jsonl: one record per invocation (code commit, argv
    sans secrets, config). Keeps volatile provenance out of scripted rows so
    those stay byte-deterministic."""
    rec = {"runner_version": RUNNER_VERSION, "cmd": cmd,
           "ts_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "git": _git_state(), "pool_root": str(cfg.pool_root),
           "pool_label": cfg.pool_label, "seeds": cfg.lane_seeds(),
           "noises": cfg.noises, "shard": f"{cfg.shard[0]}/{cfg.shard[1]}",
           "expect_gen_version": cfg.expect_gen_version,
           "expect_ocr_backend": cfg.expect_ocr_backend, **extra}
    _append(Path(str(out) + ".runs.jsonl"), rec)


def observed_ocr_backends(d: Path) -> list[str]:
    """Backends that ACTUALLY produced the agent-visible OCR cache. The world
    manifest records the requested backend, which is not the same thing when
    the generator falls back (e.g. Tesseract absent -> perfect text under a
    'noisy' label). Reads only docs/ocr/, never truth/."""
    ocr = Path(d) / "docs" / "ocr"
    if not ocr.is_dir():
        return []
    seen = set()
    for jp in ocr.glob("*.json"):
        try:
            seen.add(str(json.loads(jp.read_text()).get("backend_name")))
        except (OSError, json.JSONDecodeError):
            seen.add("unreadable")
    return sorted(seen)


def _world_prov(manifest: dict, cfg: RunConfig, d: Path | None = None) -> dict:
    return {"gen_version": manifest.get("gen_version"),
            "scan_noise": manifest.get("scan_noise"),
            "ocr_backend": manifest.get("ocr_backend"),
            "ocr_backend_observed": observed_ocr_backends(d) if d is not None else None,
            "world_signature": manifest.get("signature"),
            "n_scans": manifest.get("n_scans"),
            "pool": cfg.pool_label,
            "runner_version": RUNNER_VERSION}


def _check_world(d: Path, manifest: dict, noise: str, cfg: RunConfig) -> str | None:
    """Fail closed on a world that is not what the lane says it is."""
    gv = manifest.get("gen_version")
    if cfg.expect_gen_version and str(gv) != cfg.expect_gen_version:
        return f"gen_version {gv!r} != expected {cfg.expect_gen_version!r} at {d}"
    sn = manifest.get("scan_noise")
    if sn is not None and sn != noise:
        return f"scan_noise {sn!r} != lane noise {noise!r} at {d}"
    if cfg.expect_ocr_backend and noise != "clean":
        got = observed_ocr_backends(d)
        if got != [cfg.expect_ocr_backend]:
            return (f"agent-visible OCR cache backend {got} != expected "
                    f"['{cfg.expect_ocr_backend}'] at {d}")
    return None


# ---------------------------------------------------------------------------
# scripted arms
# ---------------------------------------------------------------------------
def _scripted_one(job: dict) -> dict:
    cfg: RunConfig = job["cfg"]
    arm, noise, seed = job["arm"], job["noise"], job["seed"]
    base = {"arm": arm, "noise": noise, "seed": seed, "episode": 0}
    d = cfg.world_dir(seed, noise)
    if not (d / "world.json").exists():
        return {**base, "pool": cfg.pool_label, "runner_version": RUNNER_VERSION,
                "error": f"world missing: {d}", "error_kind": "world_missing"}
    defects, receita, wid, manifest = _world_ctx(d)
    prov = _world_prov(manifest, cfg, d)
    bad = _check_world(d, manifest, noise, cfg)
    if bad:
        return {**base, "world_id": wid, **prov, "error": bad,
                "error_kind": "provenance_mismatch"}
    from malha.eval.arms import run_arm
    kwargs = {}
    ocr_cache = None
    if cfg.ocr_cache_root is not None and arm.endswith("_vlm"):
        ocr_cache = Path(cfg.ocr_cache_root) / noise / f"seed{seed}"
        n_png = len(list((d / "docs" / "scans").glob("*.png")))
        n_json = len(list(ocr_cache.glob("*.json"))) if ocr_cache.is_dir() else 0
        if n_json != n_png:
            return {**base, "world_id": wid, **prov,
                    "error": f"incomplete VLM-OCR cache {n_json}/{n_png} at {ocr_cache}",
                    "error_kind": "ocr_cache_incomplete"}
        kwargs["ocr_cache"] = ocr_cache
    try:
        res = run_arm(arm, d, **kwargs)
    except Exception as e:  # noqa: BLE001 — one bad cell must not kill the lane
        kind = "interface_missing" if isinstance(e, ValueError) else "arm_failed"
        return {**base, "world_id": wid, **prov,
                "error": f"{type(e).__name__}: {str(e)[:300]}", "error_kind": kind}
    findings = [f.model_dump() if hasattr(f, "model_dump") else f for f in res.findings]
    s = score(defects, findings, receita, "neutral")
    row = {**base, "world_id": wid, "findings": findings, "defects": defects,
           "receita_bruta": str(receita),
           "gen_version": prov["gen_version"], "scan_noise": prov["scan_noise"],
           "ocr_backend": prov["ocr_backend"],
           "n_tool_calls": res.n_tool_calls, "n_rejected": 0,
           "neutral_loss": s["expected_loss_brl"],
           "tp": s["tp"], "fp": s["fp"], "fn": s["fn"]}
    if cfg.extended:
        # explicit-lane rows carry the extended provenance block; the legacy
        # default keeps the historical row shape byte-for-byte
        row.update({"world_signature": prov["world_signature"], "n_scans": prov["n_scans"],
                    "ocr_backend_observed": prov["ocr_backend_observed"],
                    "pool": prov["pool"], "runner_version": RUNNER_VERSION,
                    "arm_kind": "scripted", "variant": arm, "family": None, "model": None,
                    "prepass": None,
                    "ocr_cache": str(ocr_cache) if ocr_cache is not None else None,
                    "prompt_tokens": 0, "completion_tokens": 0, "cost_usd": 0.0})
    return row


def scripted(cfg: RunConfig | None = None, arms: list[str] | None = None,
             workers: int = 1) -> int:
    cfg = cfg or _default_cfg()
    arms = arms or list(SCRIPTED_ARMS)
    out = cfg.out or (Path(cfg.root) / "episodes_scripted.jsonl")
    n = n_err = 0
    with LaneLock(out):
        _repair_tail(out)
        done = _done_keys(out)
        jobs = [{"arm": arm, "noise": noise, "seed": seed, "cfg": cfg}
                for noise in cfg.noises for seed in cfg.lane_seeds() for arm in arms
                if (arm, noise, seed, 0) not in done]
        if cfg.max_jobs is not None:
            jobs = jobs[:cfg.max_jobs]
        if cfg.extended:
            _log_run(out, "scripted", cfg, {"arms": arms, "n_jobs": len(jobs)})
        if workers > 1 and len(jobs) > 1:
            from concurrent.futures import ProcessPoolExecutor
            with ProcessPoolExecutor(max_workers=workers) as ex:
                results = ex.map(_scripted_one, jobs)  # map preserves job order
                for row in results:
                    _append(out, row)
                    n += 1
                    n_err += "error" in row
        else:
            for job in jobs:
                row = _scripted_one(job)
                _append(out, row)
                n += 1
                n_err += "error" in row
    print(f"scripted: {n} episodes written ({n_err} errors) -> {out}")
    return n_err


# ---------------------------------------------------------------------------
# API arms
# ---------------------------------------------------------------------------
def _load_hook(spec: str):
    """'package.module:function' or 'path/to/file.py:function'."""
    mod_name, _, fn_name = spec.partition(":")
    if not fn_name:
        raise ValueError(f"hook must be 'module:function', got {spec!r}")
    if mod_name.endswith(".py"):
        p = Path(mod_name)
        s = importlib.util.spec_from_file_location(f"_malha_hook_{p.stem}", p)
        mod = importlib.util.module_from_spec(s)
        s.loader.exec_module(mod)
    else:
        mod = importlib.import_module(mod_name)
    return getattr(mod, fn_name)


def token_prices() -> dict:
    """Per-1M-token (input, output) USD prices. Single source of truth is
    scripts/build_v2_tables.py::TOKEN_PRICES — imported, never transcribed."""
    try:
        s = importlib.util.spec_from_file_location(
            "_malha_build_v2_tables", REPO / "scripts" / "build_v2_tables.py")
        mod = importlib.util.module_from_spec(s)
        s.loader.exec_module(mod)
        return dict(mod.TOKEN_PRICES)
    except Exception:  # noqa: BLE001 — cost is derived; tokens are the record
        return {}


_PRICES: dict | None = None


def episode_cost_usd(family: str | None, prompt_tokens: int, completion_tokens: int):
    """Measured-token list-price cost, or None when the family has no entry
    (never estimated). Cache discounts / free tiers are not modelled."""
    global _PRICES
    if _PRICES is None:
        _PRICES = token_prices()
    if not family or family not in _PRICES:
        return None, None
    p_in, p_out = _PRICES[family]
    cost = (prompt_tokens * p_in + completion_tokens * p_out) / 1_000_000
    return round(cost, 6), [p_in, p_out]


def _model_info(family: str | None) -> dict:
    try:
        from malha.model.api import ARMS
        cfg = ARMS.get(family) or {}
    except Exception:  # noqa: BLE001
        cfg = {}
    return {"model": cfg.get("model"), "api_base_url": cfg.get("base_url")}


def _make_env(d: Path, arm_name: str, spec: dict, cfg: RunConfig):
    """Build a FRESH env for one attempt. Cross-lane contract for non-default
    pre-passes (docs/V22_RUNNER.md §Hybrid arm):

      1. --env-factory module:function -> factory(world_dir, arm_name, spec)
      2. AuditoriaEnvV2(..., prepass="<rule set>") keyword, or
      3. AuditoriaEnvV2 picks the pre-pass from the arm name and exposes it
         as the attribute `env.prepass`.

    If none is available the arm fails closed BEFORE any API call."""
    from malha.env.env import AuditoriaEnv, AuditoriaEnvV2
    if cfg.env_factory:
        env = _load_hook(cfg.env_factory)(d, arm_name, dict(spec))
    elif spec["env"] == "v1":
        return AuditoriaEnv(d, arm=arm_name)
    else:
        want = spec["prepass"]
        params = inspect.signature(AuditoriaEnvV2.__init__).parameters
        if "prepass" in params:
            env = AuditoriaEnvV2(d, arm=arm_name, enforce_ledger=spec["enforce_ledger"],
                                 prepass=want)
        else:
            env = AuditoriaEnvV2(d, arm=arm_name, enforce_ledger=spec["enforce_ledger"])
    want = spec.get("prepass")
    if want and want != DEFAULT_PREPASS:
        got = getattr(env, "prepass", None)
        if got != want:
            raise InterfaceMissing(
                f"arm {arm_name} needs pre-pass '{want}' but the env reports "
                f"prepass={got!r}; AuditoriaEnvV2 must accept prepass= (or expose "
                f"env.prepass), or pass --env-factory. No API call was made.")
    return env


def _make_driver(arm_name: str, spec: dict, cfg: RunConfig):
    from malha.model.api import make_arm, make_arm_v2
    family = arm_name.split("+", 1)[1] if "+" in arm_name else "gemini-flash"
    if cfg.arm_factory:
        return _load_hook(cfg.arm_factory)(arm_name, dict(spec))
    if spec["env"] == "v1":
        # v1 architecture contrast: v1 env (voluntary run_check, pagination
        # tools, no ledger) driven by the v1 driver — same underlying model
        return make_arm(family)
    drv = make_arm_v2(arm_name)
    if hasattr(drv, "vision") and bool(drv.vision) != bool(spec["vision"]):
        raise InterfaceMissing(
            f"arm {arm_name}: driver vision={drv.vision} but variant spec says "
            f"{spec['vision']}")
    return drv


def _classify_error(e: Exception) -> str:
    if isinstance(e, InterfaceMissing):
        return "interface_missing"
    txt = str(e)
    if "429" in txt:
        return "quota"
    if "Connection" in txt or "rate" in txt.lower() or "timeout" in txt.lower() \
            or "timed out" in txt.lower():
        return "transient"
    return "fatal"


def _traj_dir(cfg: RunConfig) -> Path:
    if cfg.traj_dir is not None:
        return Path(cfg.traj_dir)
    if cfg.out is not None and cfg.extended:
        return cfg.out.parent / "traj" / cfg.out.stem
    return Path(cfg.root) / "traj"


def _one_episode(job: dict, cfg: RunConfig | None = None,
                 stop: threading.Event | None = None) -> dict | None:
    """Run one API episode — worker fn, threads are IO-bound on the API.
    Returns None (nothing written, cell stays pending) when the quota
    circuit breaker has already tripped."""
    if stop is not None and stop.is_set():
        return None
    cfg = cfg or _default_cfg()
    arm_name = job["arm"]
    variant, _, family = arm_name.partition("+")
    family = family or "gemini-flash"
    spec = variant_spec(variant)
    if cfg.prepass_override and spec["env"] == "v2":
        spec["prepass"] = cfg.prepass_override
    base = {"arm": arm_name, "noise": job["noise"], "seed": job["seed"],
            "episode": job["episode"]}
    arm_prov = {"arm_kind": "api", "variant": variant, "family": family,
                **_model_info(family), "prepass": spec["prepass"],
                "enforce_ledger": spec["enforce_ledger"], "vision": spec["vision"]}
    d = cfg.world_dir(job["seed"], job["noise"])
    if not (d / "world.json").exists():
        return {**base, "pool": cfg.pool_label, "runner_version": RUNNER_VERSION,
                **arm_prov, "error": f"world missing: {d}", "error_kind": "world_missing"}
    defects, receita, wid, manifest = _world_ctx(d)
    prov = _world_prov(manifest, cfg, d)
    bad = _check_world(d, manifest, job["noise"], cfg)
    if bad:
        return {**base, "world_id": wid, **prov, **arm_prov, "error": bad,
                "error_kind": "provenance_mismatch"}
    traj = _traj_dir(cfg) / f"{job['seed']}_{job['noise']}_{arm_name}_ep{job['episode']}.jsonl"

    # env construction lives inside the runner closure: retry attempts must
    # get a FRESH env — reusing one re-runs reset() on a non-empty ledger and
    # the genesis assertion (correctly) fires. Fresh env per attempt.
    def runner():
        env = _make_env(d, arm_name, spec, cfg)  # fails closed before any API call
        return _make_driver(arm_name, spec, cfg).run(env, traj)

    t0 = time.time()
    res = None
    err_txt, err_kind, attempts = "", "fatal", 0
    for attempt in range(5):
        attempts = attempt + 1
        try:
            res = runner()
            break
        except Exception as e:  # noqa: BLE001 — batch loop must survive transient API failures
            err_txt = f"{type(e).__name__}: {str(e)[:300]}"
            err_kind = _classify_error(e)
            if err_kind == "transient" and not (stop is not None and stop.is_set()):
                time.sleep(min(30 * (2 ** attempt), 240))
                continue
            # quota: outer batch/orchestrator retries after quota reset; do
            # not burn hours per episode. interface/fatal: retrying is useless.
            break
    ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    if res is None:
        return {**base, "world_id": wid, **prov, **arm_prov,
                "error": err_txt, "error_kind": err_kind, "attempts": attempts,
                "wall_s": round(time.time() - t0, 1), "ts_utc": ts}
    s = score(defects, res["findings"], receita, "neutral")
    u = res.get("api_usage") or {}
    pt, ct = int(u.get("prompt_tokens", 0) or 0), int(u.get("completion_tokens", 0) or 0)
    cost, price = episode_cost_usd(family, pt, ct)
    return {
        **base, "world_id": wid, "findings": res["findings"],
        "defects": defects, "receita_bruta": str(receita),
        **prov, **arm_prov,
        "n_tool_calls": res["n_tool_calls"], "n_rejected": res.get("n_rejected", 0),
        "wall_s": round(time.time() - t0, 1),
        "prompt_tokens": pt, "completion_tokens": ct,
        "n_requests": int(u.get("n_requests", 0) or 0),
        # provider-reported model strings, when the driver captures them
        # (forward-compatible: None until malha.model.api records response.model)
        "response_models": u.get("response_models"),
        "cost_usd": cost, "price_usd_per_1m": price,
        "attempts": attempts, "ts_utc": ts,
        "neutral_loss": s["expected_loss_brl"],
        "tp": s["tp"], "fp": s["fp"], "fn": s["fn"]}


def build_api_jobs(cfg: RunConfig, family: str, variants: list[str], episodes: int,
                   done: set) -> list[dict]:
    """Deterministic job list: noise -> seed -> variant -> episode."""
    jobs = []
    for noise in cfg.noises:
        for seed in cfg.lane_seeds():
            for variant in variants:
                if cfg.noise_cost_control:
                    # cost control: noise sensitivity measured on ledger/vlm/fixed variants
                    if noise != "clean" and variant == "agent_v2_sql":
                        continue
                    if variant == "agent_v1" and noise != "clean":
                        continue
                arm_name = f"{variant}+{family}"
                for ep in range(episodes):
                    if (arm_name, noise, seed, ep) not in done:
                        jobs.append({"arm": arm_name, "noise": noise,
                                     "seed": seed, "episode": ep})
    if cfg.max_jobs is not None:
        jobs = jobs[:cfg.max_jobs]
    return jobs


def api(family: str, noises: list[str], episodes: int = 3, workers: int = 8,
        variants: list[str] | None = None, out_name: str = "episodes_api.jsonl",
        cfg: RunConfig | None = None, passes: int = 1, retry_sleep: float = 60.0,
        dry_run: bool = False) -> int:
    """Returns a process exit code (EXIT_OK / EXIT_ERRORS_REMAIN / EXIT_QUOTA)."""
    from concurrent.futures import ThreadPoolExecutor, as_completed
    cfg = cfg or _default_cfg()
    cfg.noises = list(noises)
    if cfg.out is None:
        cfg.out = resolve_out(cfg.root, out_name, "episodes_api.jsonl")
    out = cfg.out
    if variants is None:
        variants = ["agent_v2_sql", "agent_v2_ledger"]
        if "--with-v1" in sys.argv:
            variants.append("agent_v1")
    if dry_run:
        jobs = build_api_jobs(cfg, family, variants, episodes, _done_keys(out))
        print(json.dumps({"out": str(out), "n_jobs": len(jobs), "jobs": jobs[:5],
                          "traj_dir": str(_traj_dir(cfg))}, indent=1))
        return EXIT_OK
    n_total = n_err_last = 0
    tripped = False
    with LaneLock(out):
        if _repair_tail(out):
            print(f"api: repaired torn final line in {out}")
        if cfg.extended:
            _log_run(out, "api", cfg, {"family": family, "variants": variants,
                                       "episodes": episodes, "workers": workers,
                                       "prepass_override": cfg.prepass_override,
                                       "env_factory": cfg.env_factory,
                                       "arm_factory": cfg.arm_factory})
        for p in range(max(1, passes)):
            jobs = build_api_jobs(cfg, family, variants, episodes, _done_keys(out))
            if not jobs:
                n_err_last = 0
                break
            if p > 0:
                print(f"api: pass {p + 1}/{passes} — retrying {len(jobs)} cells "
                      f"after {retry_sleep:.0f}s")
                time.sleep(retry_sleep)
            print(f"api: {len(jobs)} episodes to run with {workers} workers -> {out}")
            stop = threading.Event()
            lock = threading.Lock()
            n = n_err = quota_streak = 0
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futs = {pool.submit(_one_episode, j, cfg, stop): j for j in jobs}
                for fut in as_completed(futs):
                    row = fut.result()
                    if row is None:
                        continue  # breaker tripped: cell left pending, nothing written
                    with lock:
                        _append(out, row)
                        n += 1
                        if "error" in row:
                            n_err += 1
                            quota_streak = quota_streak + 1 \
                                if row.get("error_kind") == "quota" else 0
                            if cfg.quota_breaker and quota_streak >= cfg.quota_breaker:
                                stop.set()
                            print(f"  [{n}/{len(jobs)}] ERROR[{row.get('error_kind')}] "
                                  f"{row['arm']} {row['noise']} "
                                  f"seed{row['seed']}: {row['error'][:80]}", flush=True)
                        else:
                            quota_streak = 0
                            print(f"  [{n}/{len(jobs)}] {row['arm']} {row['noise']} "
                                  f"seed{row['seed']} ep{row['episode']}: "
                                  f"loss {row['neutral_loss']} tp{row['tp']} fp{row['fp']} "
                                  f"calls{row['n_tool_calls']}", flush=True)
            n_total += n
            n_err_last = n_err
            if stop.is_set():
                tripped = True
                print(f"api: quota circuit breaker tripped after {cfg.quota_breaker} "
                      f"consecutive 429s — exiting {EXIT_QUOTA}; rerun to resume")
                break
            if n_err == 0:
                break
    print(f"api: {n_total} episodes written")
    if tripped:
        return EXIT_QUOTA
    return EXIT_ERRORS_REMAIN if n_err_last else EXIT_OK


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", nargs="?", default="generate",
                    choices=["generate", "gate", "scripted", "api"])
    ap.add_argument("--root", default=None, help="results root (default results/v2)")
    ap.add_argument("--pool-root", default=None,
                    help="world pool root holding <noise>/seed<N>/ (default <root>/pool)")
    ap.add_argument("--pool-label", default=None,
                    help="provenance label written to every row (e.g. v22, v22_subtle)")
    ap.add_argument("--seeds", default=None, help="e.g. 601-660 or 501,503,510-512")
    ap.add_argument("--noises", default=None, help="comma list")
    ap.add_argument("--shard", default=None, help="i/n — world-partitioned lane")
    ap.add_argument("--out", default=None,
                    help="episodes JSONL: bare name -> <root>/<name>; a path is used as-is")
    ap.add_argument("--traj-dir", default=None)
    ap.add_argument("--expect-gen-version", default=None,
                    help="fail closed (error row) on any world with another gen_version")
    ap.add_argument("--expect-ocr-backend", default=None,
                    help="fail closed on non-clean worlds whose docs/ocr cache was "
                         "produced by any other backend (e.g. tesseract)")
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--max-jobs", type=int, default=None, help="smoke limit")
    # scripted
    ap.add_argument("--arms", default=None, help="scripted arms, comma list")
    ap.add_argument("--ocr-cache-root", default=None,
                    help="VLM-OCR cache root (<root>/<noise>/seed<N>/*.json) for *_vlm arms")
    # gate
    ap.add_argument("--gate-out", default=None)
    # api
    ap.add_argument("--family", default="gemini-flash")
    ap.add_argument("--variants", default=None, help="comma list of agent variants")
    ap.add_argument("--episodes", type=int, default=3)
    ap.add_argument("--with-v1", action="store_true")
    ap.add_argument("--all-noises", action="store_true",
                    help="disable the legacy sql/v1 clean-only cost control")
    ap.add_argument("--prepass", default=None,
                    help="override the variant's pre-pass rule set (recorded per row)")
    ap.add_argument("--env-factory", default=None,
                    help="module:function(world_dir, arm_name, spec) -> env")
    ap.add_argument("--arm-factory", default=None,
                    help="module:function(arm_name, spec) -> driver with .run(env, traj)")
    ap.add_argument("--passes", type=int, default=1,
                    help="in-process retry passes over error cells")
    ap.add_argument("--retry-sleep", type=float, default=60.0)
    ap.add_argument("--quota-breaker", type=int, default=8,
                    help="consecutive 429 rows before the lane stops (0 = never)")
    ap.add_argument("--dry-run", action="store_true")
    return ap


def config_from_args(a: argparse.Namespace) -> RunConfig:
    """cfg.extended is True when any explicit v2.2 lane flag was given; that
    switches scripted rows to the extended provenance shape and turns on the
    <out>.runs.jsonl sidecar. Without them the legacy v2.1 behaviour holds."""
    explicit = any(v is not None for v in (a.root, a.pool_root, a.pool_label, a.seeds,
                                           a.shard, a.traj_dir, a.expect_gen_version,
                                           a.expect_ocr_backend)) \
        or (a.out is not None and (Path(a.out).is_absolute() or len(Path(a.out).parts) > 1))
    root = Path(a.root) if a.root else ROOT
    pool_root = Path(a.pool_root) if a.pool_root else \
        (root / "pool" if a.root else POOL)
    label = a.pool_label or ("legacy_v2" if not explicit else pool_root.parent.name)
    cfg = RunConfig(
        root=root, pool_root=pool_root, pool_label=label,
        seeds=parse_seeds(a.seeds) if a.seeds else list(SEEDS),
        noises=a.noises.split(",") if a.noises else list(NOISES),
        shard=parse_shard(a.shard),
        traj_dir=Path(a.traj_dir) if a.traj_dir else None,
        expect_gen_version=a.expect_gen_version,
        expect_ocr_backend=a.expect_ocr_backend,
        prepass_override=a.prepass, env_factory=a.env_factory, arm_factory=a.arm_factory,
        ocr_cache_root=Path(a.ocr_cache_root) if a.ocr_cache_root else None,
        quota_breaker=a.quota_breaker, max_jobs=a.max_jobs,
        noise_cost_control=not a.all_noises, extended=explicit)
    return cfg


def main(argv: list[str] | None = None) -> int:
    a = _parser().parse_args(argv)
    try:
        cfg = config_from_args(a)
    except ValueError as e:
        print(f"usage error: {e}", file=sys.stderr)
        return EXIT_USAGE
    if a.cmd == "generate":
        generate(cfg, workers=a.workers or 1)
        return EXIT_OK
    if a.cmd == "gate":
        gate(cfg, gate_out=Path(a.gate_out) if a.gate_out else None)
        return EXIT_OK
    if a.cmd == "scripted":
        cfg.out = resolve_out(cfg.root, a.out, "episodes_scripted.jsonl")
        n_err = scripted(cfg, arms=a.arms.split(",") if a.arms else None,
                         workers=a.workers or 1)
        return EXIT_ERRORS_REMAIN if n_err else EXIT_OK
    # api
    variants = a.variants.split(",") if a.variants else None
    if variants is None:
        variants = ["agent_v2_sql", "agent_v2_ledger"] + (["agent_v1"] if a.with_v1 else [])
    cfg.out = resolve_out(cfg.root, a.out, "episodes_api.jsonl")
    return api(a.family, cfg.noises, episodes=a.episodes, workers=a.workers or 8,
               variants=variants, cfg=cfg, passes=a.passes, retry_sleep=a.retry_sleep,
               dry_run=a.dry_run)


if __name__ == "__main__":
    sys.exit(main())
