"""Regenerate v2.2 pool worlds in a scratch directory and compare their hashes
with the committed POOL_MANIFEST.json files.

The pool worlds are not in git (about 9 MB each); what is committed is one
SHA-256 per world over every file of that world (`forge.generator.world_hash`:
ledgers, SPED files, scan PNGs, OCR caches). This script answers one question
on a fresh clone: does this machine regenerate the worlds the committed rows
were measured on, byte for byte?

It never writes inside results/v22/pool and never touches a committed manifest;
the scratch worlds are not evidence and are deleted after hashing unless --keep.
Noisy worlds need a Tesseract 5.x binary with `por` (PRE-REGISTRATION-V3 §6.5).
A binary that is absent, not 5.x or without `por` is refused before any world
is written, with exit 3 and the reason by name (scripts/repro_pool_env.py,
D193); a 5.x build other than the one the manifests name is compared, and the
report says it is another build.

  uv run python scripts/verify_pool_repro.py --sample          # 2 seeds per slice, ~2 min
  uv run python scripts/verify_pool_repro.py --workers 8       # all 270 worlds
  uv run python scripts/verify_pool_repro.py --slice subtle --seeds 701-705

Exit 0 only if every regenerated world matches, 1 on a mismatch, 3 when the
environment is refused (nothing was compared). The report records what was
compared, so a partial run cannot be read as a full one.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
COMMITTED_POOL = ROOT / "results" / "v22" / "pool"
SLICES = ("confirmatory", "subtle")
NOISES = ("clean", "mild_scan", "noisy_scan")


def _pool_module():
    spec = importlib.util.spec_from_file_location(
        "generate_v22_pool", ROOT / "scripts" / "generate_v22_pool.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _env_module():
    name = "repro_pool_env"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return sys.modules[name]


def _one(job: tuple) -> tuple[str, str, str]:
    """(slice, key, hash) for one regenerated world; removes it unless keep."""
    slice_name, seed, classes, profile, noise, out, keep = job
    gp = _pool_module()
    shutil.rmtree(out, ignore_errors=True)  # never trust a leftover scratch world
    _seed, _noise, _status, h = gp._emit_one((seed, classes, profile, noise, out))
    if not keep:
        shutil.rmtree(out, ignore_errors=True)
    return slice_name, f"{noise}/seed{seed}", h


def _git(*a: str) -> str:
    r = subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True, check=False)
    return r.stdout.strip()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--slice", nargs="+", default=list(SLICES), choices=SLICES)
    ap.add_argument("--noise", nargs="+", default=list(NOISES), choices=NOISES)
    ap.add_argument("--seeds", help="inclusive range, e.g. 601-610 (applies to every chosen slice)")
    ap.add_argument("--sample", action="store_true",
                    help="first two seeds of each chosen slice (a smoke check, reported as partial)")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--pool", default=str(ROOT / "results" / "generated" / "repro_pool"),
                    help="scratch directory (default is gitignored)")
    ap.add_argument("--keep", action="store_true", help="keep the regenerated worlds")
    ap.add_argument("--out", help="write the JSON report here")
    args = ap.parse_args()

    pool = Path(args.pool).resolve()
    if pool == COMMITTED_POOL or COMMITTED_POOL in pool.parents:
        raise SystemExit("refusing to regenerate into results/v22/pool: use a scratch --pool")

    # An OpenMP build of Tesseract starts one thread per core in every worker and
    # stalls under oversubscription; one thread each is faster and, as the hash
    # comparison itself shows, changes no byte. An explicit setting wins.
    os.environ.setdefault("OMP_THREAD_LIMIT", "1")
    gp = _pool_module()
    from malha.forge import GEN_VERSION
    from malha.ocr.tesseract import binary_version
    tess = binary_version()
    env_probe = _env_module().probe(noises=tuple(args.noise), slices=tuple(args.slice))
    if not env_probe["can_run"]:
        # an environment refusal is not a mismatch: its own exit code, and no
        # scratch directory is created
        print(_env_module().refusal_message(env_probe), file=sys.stderr)
        return _env_module().EXIT_REFUSED

    jobs, expected, manifests = [], {}, {}
    for name in args.slice:
        design = gp.load_design(name)
        manifest = json.loads((COMMITTED_POOL / name / "POOL_MANIFEST.json").read_text())
        if manifest["design_sha256"] != design["design_sha256"]:
            raise SystemExit(f"{name}: committed manifest and committed design disagree")
        manifests[name] = manifest
        rows = design["worlds"]
        if args.sample:
            rows = rows[:2]
        if args.seeds:
            lo, hi = (int(x) for x in args.seeds.split("-"))
            rows = [r for r in rows if lo <= r["seed"] <= hi]
        for noise in args.noise:
            for r in rows:
                key = f"{noise}/seed{r['seed']}"
                if key not in manifest["world_hashes"]:
                    raise SystemExit(f"{name}: committed manifest has no hash for {key}")
                expected[(name, key)] = manifest["world_hashes"][key]
                jobs.append((name, r["seed"], r["defect_classes"], r["lexical_profile"], noise,
                             str(gp.world_dir(pool, name, noise, r["seed"])), args.keep))
    if not jobs:
        raise SystemExit("nothing selected")

    t0 = time.time()
    print(f"regenerating {len(jobs)} worlds with {args.workers} workers "
          f"(tesseract {tess}, python {platform.python_version()})", flush=True)
    if args.workers > 1:
        with ProcessPoolExecutor(max_workers=args.workers) as ex:
            results = list(ex.map(_one, jobs))
    else:
        results = [_one(j) for j in jobs]

    mismatches = [{"slice": s, "world": k, "committed": expected[(s, k)], "regenerated": h}
                  for s, k, h in results if h != expected[(s, k)]]
    per_slice = {}
    for name in args.slice:
        got = [(k, h) for s, k, h in results if s == name]
        total = len(manifests[name]["world_hashes"])
        per_slice[name] = {
            "design_sha256": manifests[name]["design_sha256"],
            "committed_tesseract_versions": manifests[name].get("tesseract_versions", []),
            "worlds_in_committed_manifest": total,
            "worlds_regenerated": len(got),
            "worlds_matching": sum(1 for k, h in got if h == expected[(name, k)]),
            "covers_whole_slice": len(got) == total,
        }
    report = {
        "what": "regenerated world_hash vs committed results/v22/pool/<slice>/POOL_MANIFEST.json",
        "evidence_status": "reproduction check only; regenerated worlds are scratch, not evidence",
        "git_commit": _git("rev-parse", "HEAD"),
        "git_dirty_src": bool(_git("status", "--porcelain", "--", "src", "taxonomy.json",
                                   "results/v22/design")),
        "gen_version": GEN_VERSION,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "tesseract_version": tess,
        "tesseract_probe_verdict": env_probe["verdict"],
        "tesseract_source": env_probe["observation"]["source"],
        "omp_thread_limit": os.environ.get("OMP_THREAD_LIMIT"),
        "noises": list(args.noise),
        "slices": per_slice,
        "worlds_regenerated": len(results),
        "worlds_matching": len(results) - len(mismatches),
        "all_selected_match": not mismatches,
        "covers_all_selected_slices_in_full": all(v["covers_whole_slice"]
                                                  for v in per_slice.values()),
        "mismatches": mismatches,
        "seconds": round(time.time() - t0),
    }
    text = json.dumps(report, indent=1) + "\n"
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text)
    for name, v in per_slice.items():
        print(f"{name}: {v['worlds_matching']}/{v['worlds_regenerated']} regenerated worlds match "
              f"({v['worlds_regenerated']}/{v['worlds_in_committed_manifest']} of the slice)")
    if mismatches:
        for m in mismatches[:10]:
            print(f"MISMATCH {m['slice']} {m['world']}", file=sys.stderr)
        print("verify_pool_repro: FAIL", file=sys.stderr)
        return 1
    scope = "full" if report["covers_all_selected_slices_in_full"] else "PARTIAL"
    print(f"verify_pool_repro: ok ({scope}) in {report['seconds']}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
