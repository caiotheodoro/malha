"""The base of the frozen gate, read from a committed record (D111).

`make frozen-gate BASE=<ref>` compares the frozen files and the sealed inputs at HEAD
with one ref. The hosted workflow never passed a ref, so it compared with the default,
`origin/v22-exploratory-snapshot`, at every integrated head since wave 1. That pass
says the files are what they were at the snapshot. It does not name the previous
integrated head, and a remote branch name is not something a receipt can be held to.

`results/provenance/frozen_bases.json` lists the bases by commit id, oldest first: the
snapshot, then every integrated head. The last entry is the previous integrated head.
This script is the gate over that list, and the default of `make frozen-gate`, of
`scripts/ci_validate.py run` and of `scripts/fresh_clone_receipt.py run`.

    uv run python scripts/frozen_base.py gate                # the gate; exit 1 on any failure
    uv run python scripts/frozen_base.py gate --base <ref>   # one explicit base on top of the list
    uv run python scripts/frozen_base.py show                # JSON: what a receipt records
    uv run python scripts/frozen_base.py advance --ref <ref> # append an integrated head; writes the record

What `gate` requires, and it skips nothing:

1. every listed commit is in the clone and is an ancestor of HEAD;
2. the list is a chain: each entry is an ancestor of the next;
3. the frozen files and the sealed inputs at HEAD are identical to every listed commit,
   and have no uncommitted change. The snapshot comparison that ran before is entry 0;
4. no commit after the previous integrated head touches one of those paths, also when
   a later commit restored the bytes;
5. the record is not stale: no remote or local ref named like an integrated head of a
   later wave is a proper ancestor of HEAD, and a listed ref that the clone holds has
   not moved to another ancestor of HEAD. The ref of the branch being built is left
   out (it is the head under construction, not a previous one). A clone that holds no
   such ref can show nothing here, and the output says how many refs were looked at.

The paths are `FROZEN_PATHS` and `SEALED_PATHS` of `scripts/release_gate.py`, imported
and not repeated. `advance` appends and never rewrites an entry; it refuses a ref that
is not a descendant of the last entry and an ancestor of HEAD.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RECORD = "results/provenance/frozen_bases.json"
ROLE_PREVIOUS = "previous_integrated_head"


def _gate_module():
    spec = importlib.util.spec_from_file_location("_malha_release_gate", ROOT / "scripts/release_gate.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def gated_paths() -> list[str]:
    g = _gate_module()
    return list(g.FROZEN_PATHS) + list(g.SEALED_PATHS)


def git(*args: str, root: Path = ROOT) -> tuple[int, str]:
    p = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=False)
    return p.returncode, p.stdout.strip()


def resolve(ref: str, root: Path = ROOT) -> str | None:
    rc, out = git("rev-parse", "--verify", "-q", f"{ref}^{{commit}}", root=root)
    return out if rc == 0 and out else None


def is_ancestor(a: str, b: str, root: Path = ROOT) -> bool:
    return git("merge-base", "--is-ancestor", a, b, root=root)[0] == 0


def load(root: Path = ROOT) -> dict:
    return json.loads((root / RECORD).read_text())


def record_sha256(root: Path = ROOT) -> str:
    return hashlib.sha256((root / RECORD).read_bytes()).hexdigest()


def record_problems(rec: dict) -> list[str]:
    """Shape of the record; nothing here needs git."""
    problems = []
    bases = rec.get("bases") or []
    if not bases:
        return ["the record lists no base"]
    pattern = rec.get("integrated_ref_pattern", "")
    if "{wave}" not in pattern:
        problems.append("integrated_ref_pattern has no {wave}")
    seen: set[str] = set()
    waves = []
    for i, b in enumerate(bases):
        if not re.fullmatch(r"[0-9a-f]{40}", str(b.get("commit", ""))):
            problems.append(f"entry {i}: commit is not a full commit id")
        if not b.get("ref"):
            problems.append(f"entry {i}: no ref")
        if b.get("commit") in seen:
            problems.append(f"entry {i}: commit listed twice")
        seen.add(b.get("commit"))
        if b.get("wave") is not None:
            waves.append(b["wave"])
            if "{wave}" in pattern and b.get("ref") != pattern.format(wave=b["wave"]):
                problems.append(f"entry {i}: ref is not the pattern for wave {b['wave']}")
        elif i != 0:
            problems.append(f"entry {i}: only the first entry may be outside the waves")
    if waves != sorted(set(waves)):
        problems.append("waves are not strictly increasing")
    if not waves:
        problems.append("the record names no integrated head")
    return problems


def previous(rec: dict) -> dict:
    return rec["bases"][-1]


def describe(rec: dict, root: Path = ROOT) -> dict:
    """What a receipt records about the base. `ref` and `commit` are the previous
    integrated head, so a reader of the older single-base receipts finds the same keys."""
    prev = previous(rec)
    return {"ref": prev["ref"], "commit": prev["commit"], "role": ROLE_PREVIOUS,
            "source": RECORD, "source_sha256": record_sha256(root),
            "chain": [{"ref": b["ref"], "wave": b.get("wave"), "commit": b["commit"]}
                      for b in rec["bases"]]}


def excluded_ref_names(root: Path = ROOT) -> set[str]:
    """The branch being built: its own ref is not a previous head."""
    names = {os.environ.get(k) for k in ("GITHUB_REF_NAME", "GITHUB_HEAD_REF", "GITHUB_BASE_REF")}
    rc, out = git("rev-parse", "--abbrev-ref", "HEAD", root=root)
    if rc == 0 and out != "HEAD":
        names.add(out)
    return {n for n in names if n}


def integrated_refs(rec: dict, root: Path = ROOT) -> list[tuple[int, str, str]]:
    """(wave, full ref name, commit) of every ref this clone holds that is named like an
    integrated head, whichever remote it came from."""
    pat = re.escape(rec["integrated_ref_pattern"]).replace(re.escape("{wave}"), r"(\d+)")
    rx = re.compile(rf"refs/(?:heads|remotes/[^/]+)/({pat})")
    rc, out = git("for-each-ref", "--format=%(refname) %(objectname)", "refs/heads", "refs/remotes",
                  root=root)
    found = []
    for line in out.splitlines() if rc == 0 else []:
        name, sha = line.split()
        m = rx.fullmatch(name)
        if m:
            found.append((int(m.group(2)), name, sha))
    return sorted(found)


def staleness(rec: dict, root: Path = ROOT) -> tuple[list[str], int]:
    """Problems, and how many integrated-head refs the clone let us look at."""
    problems = []
    by_wave = {b["wave"]: b for b in rec["bases"] if b.get("wave") is not None}
    last = max(by_wave)
    skip = excluded_ref_names(root)
    head = resolve("HEAD", root)
    refs = integrated_refs(rec, root)
    for wave, name, sha in refs:
        short = rec["integrated_ref_pattern"].format(wave=wave)
        if short in skip:
            continue
        if wave in by_wave:
            listed = by_wave[wave]["commit"]
            if sha == listed:
                continue
            if not is_ancestor(listed, sha, root):
                problems.append(f"{name} is at {sha[:12]}, which does not contain the listed "
                                f"{listed[:12]}")
            elif wave == last and sha != head and is_ancestor(sha, head, root):
                problems.append(f"STALE: {name} moved to {sha[:12]}, an ancestor of HEAD, after "
                                f"{listed[:12]} was listed")
        elif wave > last and sha != head and is_ancestor(sha, head, root):
            problems.append(f"STALE: {name} ({sha[:12]}) is an integrated head of wave {wave} in "
                            f"HEAD's history and the record ends at wave {last}; run "
                            f"`scripts/frozen_base.py advance --ref <ref>`")
    return problems, len(refs)


def compare(base: str, paths: list[str], root: Path = ROOT) -> list[str]:
    rc, out = git("diff", "--name-only", base, "HEAD", "--", *paths, root=root)
    if rc != 0:
        return [f"git diff against {base} failed"]
    return out.splitlines()


def gate(rec: dict, root: Path = ROOT, extra_base: str | None = None,
         paths: list[str] | None = None, out=print) -> int:
    paths = paths or gated_paths()
    problems = record_problems(rec)
    for p in problems:
        out(f"RECORD: {p}")
    if problems:
        out(f"frozen gate: FAIL ({RECORD} is malformed)")
        return 1
    bad = False
    bases = [(b["ref"], b["commit"]) for b in rec["bases"]]
    if extra_base:
        sha = resolve(extra_base, root)
        if sha is None:
            out(f"ABSENT: explicit base {extra_base} is not in this clone")
            bad = True
        else:
            bases.append((extra_base, sha))
    prev_sha = None
    for label, sha in bases:
        if resolve(sha, root) is None:
            out(f"ABSENT: {label} ({sha[:12]}) is not in this clone; the gate needs full history")
            bad = True
            continue
        if not is_ancestor(sha, "HEAD", root):
            out(f"NOT AN ANCESTOR: {label} ({sha[:12]}) is not in HEAD's history")
            bad = True
        listed = (label, sha) in [(b["ref"], b["commit"]) for b in rec["bases"]]
        if listed and prev_sha and resolve(prev_sha, root) and not is_ancestor(prev_sha, sha, root):
            out(f"NOT A CHAIN: {label} ({sha[:12]}) does not contain the entry before it")
            bad = True
        if listed:
            prev_sha = sha
        changed = compare(sha, paths, root)
        for p in changed:
            out(f"CHANGED since {label} ({sha[:12]}): {p}")
        bad = bad or bool(changed)
        if not changed:
            out(f"identical to {label} ({sha[:12]})")
    rc, dirty = git("status", "--porcelain", "--", *paths, root=root)
    for line in dirty.splitlines():
        out(f"UNCOMMITTED: {line}")
    bad = bad or bool(dirty)
    prev = previous(rec)
    if resolve(prev["commit"], root) is not None:
        rc, touching = git("log", "--full-history", "--format=%H", f"{prev['commit']}..HEAD",
                           "--", *paths, root=root)
        for sha in touching.splitlines():
            out(f"TOUCHED after {prev['ref']}: commit {sha[:12]} changes a gated path")
        bad = bad or rc != 0 or bool(touching)
    stale, looked_at = staleness(rec, root)
    for p in stale:
        out(p)
    bad = bad or bool(stale)
    out(f"frozen gate: {'FAIL' if bad else 'ok'} (previous integrated head {prev['ref']} at "
        f"{prev['commit'][:12]}; {len(bases)} bases from {RECORD}"
        f"{' and --base' if extra_base else ''}; {len(paths)} paths, sealed inputs included; "
        f"{looked_at} integrated-head refs in this clone checked for a later head)")
    return 1 if bad else 0


def advance(rec: dict, ref: str, root: Path = ROOT) -> dict:
    sha = resolve(ref, root)
    if sha is None:
        raise SystemExit(f"{ref} is not in this clone")
    short = re.sub(r"^(refs/)?(remotes/)?origin/", "", ref)
    pat = re.escape(rec["integrated_ref_pattern"]).replace(re.escape("{wave}"), r"(\d+)")
    m = re.fullmatch(pat, short)
    if not m:
        raise SystemExit(f"{short} is not named like {rec['integrated_ref_pattern']}")
    wave = int(m.group(1))
    prev = previous(rec)
    if wave <= prev["wave"]:
        raise SystemExit(f"wave {wave} is not after the last listed wave {prev['wave']}")
    if not is_ancestor(prev["commit"], sha, root) or sha == prev["commit"]:
        raise SystemExit(f"{short} does not descend from the last listed head {prev['commit'][:12]}")
    if not is_ancestor(sha, "HEAD", root):
        raise SystemExit(f"{short} ({sha[:12]}) is not in HEAD's history")
    new = json.loads(json.dumps(rec))
    new["bases"].append({"ref": short, "wave": wave, "commit": sha})
    return new


def dump(rec: dict) -> str:
    return json.dumps(rec, indent=1) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("gate")
    g.add_argument("--base", default=None, help="one more base, compared on top of the list")
    sub.add_parser("show")
    a = sub.add_parser("advance")
    a.add_argument("--ref", required=True)
    args = ap.parse_args(argv)
    rec = load()
    if args.cmd == "gate":
        return gate(rec, extra_base=args.base or None)
    if args.cmd == "show":
        print(json.dumps(describe(rec), indent=1))
        return 0
    (ROOT / RECORD).write_text(dump(advance(rec, args.ref)))
    print(f"wrote {RECORD}: previous integrated head is now {previous(load())['ref']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
