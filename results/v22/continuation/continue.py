#!/usr/bin/env python3
"""measurement-continuation orchestrator (v2.2), written 2026-11-30 after commit e7e1aa5.

Priority order (one phase at a time, so an early phase never competes for the
shared provider usage window with a later one):

  P1  v22 / noisy_scan / agent_v2_{vlm,fixed,vlm_book4}+glm-flash   13 missing episodes (H1-H3)
  P4  v22_subtle / clean / agent_v2_fixed+glm-flash                 30 episodes (H5)
  P3  v22 / clean / agent_v2_fixed+glm-flash                        60 episodes (H5 companion)
  V1  legacy_v21 / noisy_scan VLM transcripts (593 images), then the lane's finalize.sh

Runner arguments are those of results/v22/glm_agent_shards/run_lane.sh (same shard
files, same trajectory dirs, same provenance expectations); the only differences
are `.venv/bin/python` instead of `uv run` (no venv re-sync mid-run) and
`--quota-breaker 2`.

Rules it enforces:
  * No model call is made until a 1-token probe returns HTTP 200.
  * A provider usage-window 429 sends the run back to waiting; it never loops on 429s.
  * A cell whose latest row is a non-provider error (error_kind not quota/transient)
    is NOT retried again by this orchestrator: it is left as a lost world and listed
    in STATUS.json (DECISIONS D054: seed 621 vlm gets the one retry that resuming
    the shard implies, and is disclosed as a retry after a model-caused failure).
  * Nothing is merged, analysed or written to the paper. Scores are whatever the
    runner writes; this file computes none.
Never prints or stores the credential. Run from anywhere:
  nohup .venv/bin/python results/v22/continuation/continue.py >/dev/null 2>&1 &
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
os.chdir(REPO)
HERE = Path("results/v22/continuation")
LOG = HERE / "logs" / "continue.log"
PROBES = HERE / "logs" / "quota_probes.jsonl"
PY = ".venv/bin/python"
GLM = Path("results/v22/glm_agent_shards")
DEADLINE = time.time() + float(os.environ.get("CONT_HOURS", "14")) * 3600
PROVIDER_KINDS = {"quota", "transient"}
MAX_TRIES = 6

POOLS = {
    "v22": ("results/v22/pool/confirmatory", "601-660", 1,
            ["--expect-gen-version", "2.2", "--expect-ocr-backend", "tesseract"]),
    "v22_subtle": ("results/v22/pool/subtle", "701-730", 1,
                   ["--expect-gen-version", "2.2", "--expect-ocr-backend", "tesseract"]),
}
PHASES = [
    ("P1_v22_noisy", "v22", "noisy_scan", 4,
     ["agent_v2_vlm", "agent_v2_fixed", "agent_v2_vlm_book4"]),
    ("P4_subtle_clean", "v22_subtle", "clean", 2, ["agent_v2_fixed"]),
    ("P3_v22_clean", "v22", "clean", 4, ["agent_v2_fixed"]),
]


def say(msg: str) -> None:
    line = f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} {msg}"
    with LOG.open("a") as f:
        f.write(line + "\n")


def scrub(txt: str) -> str:
    return re.sub(r"wrk_[A-Za-z0-9]+", "wrk_REDACTED", txt)


def probe() -> tuple[bool, str]:
    """One 1-token request. Returns (available, scrubbed provider message)."""
    body = json.dumps({"model": "opencode-go/glm-5.3-flash", "max_tokens": 1,
                       "messages": [{"role": "user", "content": "ok"}]}).encode()
    req = urllib.request.Request(
        "https://opencode.ai/zen/v1/chat/completions", data=body,
        headers={"Authorization": f"Bearer {os.environ['OPENCODE_API_KEY']}",
                 "x-opencode-session": "malha-eval", "content-type": "application/json",
                 "user-agent": "curl/8.5.0"})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            code, txt = r.status, ""
    except urllib.error.HTTPError as e:
        code, txt = e.code, scrub(e.read().decode("utf-8", "replace"))[:400]
    except Exception as e:  # noqa: BLE001
        code, txt = 0, scrub(f"{type(e).__name__}: {e}")[:400]
    with PROBES.open("a") as f:
        f.write(json.dumps({"ts_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                            "http": code, "body": txt}) + "\n")
    return code == 200, f"HTTP {code} {txt}"


def wait_quota(why: str) -> bool:
    while time.time() < DEADLINE:
        ok, msg = probe()
        if ok:
            say(f"quota probe OK ({why})")
            return True
        m = re.search(r"resets in (?:(\d+)h)? ?(?:(\d+)m)?", msg)
        secs = 600
        if m and (m.group(1) or m.group(2)):
            secs = int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + 45
        secs = max(60, min(secs, 900))
        say(f"quota probe blocked ({why}): {msg[:200]} -> sleep {secs}s")
        time.sleep(secs)
    say(f"DEADLINE reached while waiting for quota ({why})")
    return False


def shard_path(pool, noise, variant, i, n) -> Path:
    return GLM / pool / noise / f"{variant}+glm-flash" / f"shard-{i:02d}-of-{n:02d}.jsonl"


def lane_cmd(pool, noise, variant, i, n, dry=False) -> list[str]:
    root, seeds, k, exp = POOLS[pool]
    sh = f"shard-{i:02d}-of-{n:02d}"
    arm = f"{variant}+glm-flash"
    traj = f"results/v22/traj/{pool}/{noise}/{arm}/{sh}"
    cmd = [PY, "scripts/run_v2_ablation.py", "api", "--pool-root", root, "--pool-label", pool,
           "--seeds", seeds, "--shard", f"{i}/{n}", "--noises", noise,
           "--out", str(shard_path(pool, noise, variant, i, n)), "--traj-dir", traj,
           "--workers", os.environ.get("WORKERS", "3"), *exp,
           "--family", "glm-flash", "--variants", variant, "--episodes", str(k),
           "--all-noises", "--quota-breaker", "2"]
    return cmd + (["--dry-run"] if dry else [])


def pending(pool, noise, variant, i, n) -> list[dict]:
    out = subprocess.run(lane_cmd(pool, noise, variant, i, n, dry=True),
                         check=False, capture_output=True, text=True)
    try:
        return json.loads(out.stdout)["jobs"]
    except Exception:  # noqa: BLE001
        say(f"dry-run unreadable for {pool}/{noise}/{variant} {i}/{n}: rc={out.returncode} "
            f"{out.stderr[-200:]}")
        return []


def latest_rows(path: Path) -> dict:
    last = {}
    if path.exists():
        for line in path.open():
            try:
                r = json.loads(line)
            except Exception:  # noqa: BLE001, S112 — torn line, skip
                continue
            last[(r.get("seed"), r.get("episode"))] = r
    return last


def lane(pool, noise, variant, i, n) -> str:
    tag = f"{pool}/{noise}/{variant} {i}/{n}"
    path = shard_path(pool, noise, variant, i, n)
    log = GLM / "logs" / pool / noise / f"{variant}+glm-flash" / f"shard-{i:02d}-of-{n:02d}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    for t in range(1, MAX_TRIES + 1):
        jobs = pending(pool, noise, variant, i, n)
        if not jobs:
            return "complete"
        if t > 1:
            last = latest_rows(path)
            kinds = {(j["seed"], j["episode"]): (last.get((j["seed"], j["episode"])) or {})
                     .get("error_kind") for j in jobs}
            nonprov = {k: v for k, v in kinds.items() if v and v not in PROVIDER_KINDS}
            if nonprov and len(nonprov) == len(kinds):
                say(f"lane {tag}: only non-provider errors pending {nonprov} -> not retried "
                    "(lost worlds, see STATUS.json)")
                return "nonprovider_pending"
            if nonprov:
                say(f"lane {tag}: NOTE retry of provider-error cells will also re-draw "
                    f"non-provider cells {nonprov}; disclosed in STATUS.json")
            if any("usage limit" in str((last.get(k) or {}).get("error", "")) for k in kinds):
                if not wait_quota(f"lane {tag}"):
                    return "deadline"
            else:
                time.sleep(60)
        with log.open("a") as lf:
            lf.write(f"\n=== continuation try {t} "
                     f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} "
                     f"pending={[(j['seed'], j['episode']) for j in jobs]}\n")
            lf.flush()
            rc = subprocess.run(lane_cmd(pool, noise, variant, i, n), stdout=lf,
                                check=False, stderr=subprocess.STDOUT).returncode
        say(f"lane {tag} try={t} rc={rc} pending_before={len(jobs)}")
    return "complete" if not pending(pool, noise, variant, i, n) else "max_tries"


def status() -> None:
    subprocess.run([sys.executable, str(HERE / "status.py")], check=False, capture_output=True)


def phase(name, pool, noise, n, variants) -> bool:
    lanes = [(pool, noise, v, i, n) for v in variants for i in range(n)]
    todo = sum(len(pending(*ln)) for ln in lanes)
    say(f"PHASE {name} start: {todo} episodes pending")
    if todo and not wait_quota(name):
        return False
    with ThreadPoolExecutor(max_workers=len(lanes)) as ex:
        res = list(ex.map(lambda ln: lane(*ln), lanes))
    left = sum(len(pending(*ln)) for ln in lanes)
    outcome = {r: res.count(r) for r in set(res)}
    say(f"PHASE {name} end: lanes={outcome} still_pending={left}")
    status()
    return "deadline" not in res


def vlm_legacy() -> None:
    base = [PY, "-u", "scripts/run_vlm_ocr_floor.py", "transcribe", "--noise", "noisy_scan",
            "--seeds", "501-530"]
    vlog = HERE / "logs" / "vlm_legacy_noisy.log"
    say("PHASE V1_legacy_vlm_noisy start")
    done = False
    while time.time() < DEADLINE and not done:
        if not wait_quota("V1 legacy noisy_scan VLM transcripts"):
            break
        with vlog.open("a") as lf:
            lf.write(f"\n=== pass {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}\n")
            lf.flush()
            rc = subprocess.run([*base, "--workers", os.environ.get("VLM_WORKERS", "3")],
                                check=False, stdout=lf, stderr=subprocess.STDOUT).returncode
        say(f"V1 transcribe pass rc={rc}")
        done = rc == 0
        if not done:
            time.sleep(120)
    say(f"PHASE V1_legacy_vlm_noisy end: complete={done}")
    with (HERE / "logs" / "finalize.log").open("a") as lf:
        rc = subprocess.run(["bash", "results/v22/vlm_ocr_shards/logs/finalize.sh"],
                            check=False, stdout=lf, stderr=subprocess.STDOUT).returncode
    say(f"vlm finalize.sh (re-score from caches, no model call) rc={rc}")
    status()


def main() -> None:
    if not os.environ.get("OPENCODE_API_KEY"):
        say("OPENCODE_API_KEY not set -> exit")
        sys.exit(2)
    (HERE / "logs" / "continue.pid").write_text(str(os.getpid()))
    head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], check=False,
                          capture_output=True, text=True).stdout.strip()
    say(f"continuation start pid={os.getpid()} head={head}"
        f" deadline={time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(DEADLINE))}")
    status()
    for ph in PHASES:
        if not phase(*ph):
            say("stopped at deadline; rerun this script to resume")
            status()
            return
    vlm_legacy()
    say("continuation DONE (see STATUS.json)")


if __name__ == "__main__":
    main()
