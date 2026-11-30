"""Hygiene scrub for committed logs and error strings (D055).

Two things are removed from tracked files, and nothing else:

1. Provider workspace identifiers. Quota errors returned by the provider embed
   a console URL carrying the account's workspace id (``wrk_<id>``); the runner
   stored the error string verbatim. The id is an account identifier, not a
   credential, but it has no business in a public artifact. It is replaced by
   ``wrk_REDACTED`` (a truncated id is redacted the same way).
2. Absolute paths of the machine the lanes ran on, in committed logs. The repo
   root becomes a repo-relative path; the Tesseract environment prefix becomes
   ``<tess5-env>``.

Several committed manifests pin the SHA-256 of files this touches. After the
substitution every tracked reference to an old digest is replaced by the new
one, to a fixpoint, so the pins stay true. The old -> new digests are written
to ``results/v22/hygiene/scrub_manifest.json`` so the edit is auditable: the
only bytes that changed are the redacted substrings and the digests that
follow from them. No score, finding, token count or row is added or removed.

  python scripts/scrub_provider_ids.py            # scrub in place, write manifest
  python scripts/scrub_provider_ids.py --check    # exit 1 if anything is left
  python scripts/scrub_provider_ids.py --repin    # re-apply recorded digest pins

``--repin`` exists because a build that was reading its inputs while the scrub
ran can write the pre-scrub digest back; it replaces any recorded "before"
digest still present in a tracked file with its "after" digest.

``--check`` is part of ``make privacy-gate``.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "results/v22/hygiene/scrub_manifest.json"
PLACEHOLDER = b"wrk_REDACTED"
WRK = re.compile(rb"wrk_(?!REDACTED\b|X\b)[A-Za-z0-9]+")  # wrk_X: continuation lane placeholder
_HOME = b"/home/" + b"ubuntu"  # split so this file does not match itself
PATH_SUBS: list[tuple[re.Pattern[bytes], bytes]] = [
    (re.compile(re.escape(_HOME) + rb"/repos/[A-Za-z0-9._-]+/"), b""),
    (re.compile(re.escape(_HOME) + rb"/\.local/malha-tess5/env/"), b"<tess5-env>/"),
]
HOME_ANY = re.compile(re.escape(_HOME) + rb"\b")


def tracked() -> list[str]:
    out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, check=True,
                         capture_output=True).stdout
    return sorted(p for p in out.decode().split("\0") if p and (ROOT / p).is_file()
                  and not (ROOT / p).is_symlink())


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def is_text(b: bytes) -> bool:
    return b"\0" not in b[:8192]


def scrub() -> int:
    files = tracked()
    changed: dict[str, dict] = {}
    for p in files:
        if p == MANIFEST:
            continue
        old = (ROOT / p).read_bytes()
        if not is_text(old):
            continue
        new, n_wrk = WRK.subn(PLACEHOLDER, old)
        n_path = 0
        for pat, rep in PATH_SUBS:
            new, k = pat.subn(rep, new)
            n_path += k
        if new != old:
            (ROOT / p).write_bytes(new)
            changed[p] = {"sha256_before": sha(old), "sha256_after": sha(new),
                          "workspace_ids_redacted": n_wrk, "paths_rewritten": n_path,
                          "digest_pins_updated": 0}
    # re-pin digests of the files that changed, to a fixpoint
    pending = {v["sha256_before"]: v["sha256_after"] for v in changed.values()}
    rounds = 0
    while pending:
        rounds += 1
        if rounds > 10:
            raise SystemExit("digest re-pinning did not converge")
        nxt: dict[str, str] = {}
        for p in files:
            if p == MANIFEST:
                continue
            old = (ROOT / p).read_bytes()
            if not is_text(old):
                continue
            new, k = old, 0
            for a, b in pending.items():
                c = new.count(a.encode())
                if c:
                    new, k = new.replace(a.encode(), b.encode()), k + c
            if not k:
                continue
            (ROOT / p).write_bytes(new)
            rec = changed.setdefault(p, {"sha256_before": sha(old), "sha256_after": "",
                                         "workspace_ids_redacted": 0, "paths_rewritten": 0,
                                         "digest_pins_updated": 0})
            prev_after = rec["sha256_after"] or rec["sha256_before"]
            rec["sha256_after"] = sha(new)
            rec["digest_pins_updated"] += k
            nxt[prev_after] = rec["sha256_after"]
        pending = nxt
    if changed:
        mp = ROOT / MANIFEST
        prior = json.loads(mp.read_text()) if mp.exists() else {"runs": []}
        prior["runs"].append({
            "what": "provider workspace ids -> wrk_REDACTED; machine paths -> relative; "
                    "dependent sha256 pins updated",
            "n_files": len(changed),
            "workspace_ids_redacted": sum(v["workspace_ids_redacted"] for v in changed.values()),
            "paths_rewritten": sum(v["paths_rewritten"] for v in changed.values()),
            "digest_pins_updated": sum(v["digest_pins_updated"] for v in changed.values()),
            "files": dict(sorted(changed.items())),
        })
        mp.parent.mkdir(parents=True, exist_ok=True)
        mp.write_text(json.dumps(prior, indent=1, sort_keys=True) + "\n")
    print(f"scrubbed {len(changed)} files")
    return check()


def repin() -> int:
    runs = json.loads((ROOT / MANIFEST).read_text())["runs"]
    pins: dict[str, str] = {}
    for run in runs:
        for rec in run["files"].values():
            if rec["sha256_before"] != rec["sha256_after"]:
                pins[rec["sha256_before"]] = rec["sha256_after"]
    done: dict[str, dict] = {}
    for p in tracked():
        if p == MANIFEST:
            continue
        old = (ROOT / p).read_bytes()
        if not is_text(old):
            continue
        new, k = old, 0
        for a, b in pins.items():
            c = new.count(a.encode())
            if c:
                new, k = new.replace(a.encode(), b.encode()), k + c
        if k:
            (ROOT / p).write_bytes(new)
            done[p] = {"sha256_before": sha(old), "sha256_after": sha(new),
                       "workspace_ids_redacted": 0, "paths_rewritten": 0,
                       "digest_pins_updated": k}
    if done:
        runs.append({"what": "repin: stale pre-scrub digests replaced by recorded post-scrub digests",
                     "n_files": len(done), "workspace_ids_redacted": 0, "paths_rewritten": 0,
                     "digest_pins_updated": sum(v["digest_pins_updated"] for v in done.values()),
                     "files": dict(sorted(done.items()))})
        (ROOT / MANIFEST).write_text(json.dumps({"runs": runs}, indent=1, sort_keys=True) + "\n")
    print(f"repinned {len(done)} files")
    return check()


def check() -> int:
    bad = []
    for p in tracked():
        b = (ROOT / p).read_bytes()
        if not is_text(b):
            continue
        n_wrk, n_home = len(WRK.findall(b)), len(HOME_ANY.findall(b))
        if n_wrk or n_home:
            bad.append((p, n_wrk, n_home))
    for p, a, b in bad:
        print(f"LEFT {p}: workspace_ids={a} machine_paths={b}")
    print("hygiene check:", "FAIL" if bad else "ok")
    return 1 if bad else 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--repin", action="store_true")
    a = ap.parse_args()
    sys.exit(check() if a.check else repin() if a.repin else scrub())
