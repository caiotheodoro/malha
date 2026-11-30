"""Export one source/analysis snapshot archive of a commit: a front end to build_release.py.

All packaging logic lives in `scripts/build_release.py` (D074): reading the
commit from the git object store, the slim rules, the gates, the deterministic
tar and gzip writers and the archive check. This file only parses arguments,
calls them, and names the output. `build_release.py build` writes the same slim
snapshot into the public release layout next to the bundles; use this command
when a single archive of an arbitrary commit is wanted without the layout.

Profiles:

  slim  code, registrations, decision log, paper source, specs, tests, small
        result artifacts and generated tables. Excluded, and listed with size
        and SHA-256 in the manifest so a separately released archive can be
        checked against it: committed release indexes, provider transcript
        caches, per-lane shard logs, the duplicated trace file and built PDFs.
  full  every tracked file.

The manifest written here also records the registration tags as this clone
holds them, absent ones included. That observation depends on the clone, so two
clones with different tags write different manifests for the same commit; the
snapshot inside the release layout leaves it out and is a function of the
commit alone.

    uv run python scripts/export_release_snapshot.py --check          # plan only
    uv run python scripts/export_release_snapshot.py --out dist       # write
    uv run python scripts/export_release_snapshot.py --profile full --rev HEAD
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_release as B

ROOT = B.ROOT
MANIFEST_NAME = B.MANIFEST_NAME
SLIM_EXCLUDE = B.SLIM_EXCLUDE
sha256 = B.sha256


def tree_files(rev: str, root: Path = ROOT) -> list[dict]:
    """Every tracked entry of the revision, symlinks included."""
    return B.read_tree(rev, root, everything=True)


def plan(rev: str, profile: str, root: Path = ROOT) -> dict:
    commit = B.git("rev-parse", "--verify", f"{rev}^{{commit}}", repo=root).decode().strip()
    included, excluded = B.snapshot_plan(tree_files(commit, root), profile)
    return {"commit": commit, "included": included, "excluded": excluded,
            "tree": B.git("rev-parse", f"{commit}^{{tree}}", repo=root).decode().strip(),
            "commit_time": int(B.git("show", "-s", "--format=%ct", commit, repo=root).decode())}


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--rev", default="HEAD")
    ap.add_argument("--profile", choices=("slim", "full"), default="slim")
    ap.add_argument("--out", default="dist", help="output directory (dist/ is git-ignored)")
    ap.add_argument("--check", action="store_true", help="plan and gate, write nothing")
    a = ap.parse_args(argv)

    p = plan(a.rev, a.profile, root)
    bad, gates = B.gate(p["included"])
    tags = B.tags_observed(root)
    manifest = B.snapshot_manifest(p, a.profile, p["included"], p["excluded"], gates, tags)
    inc, exc = manifest["included"], manifest["excluded"]
    print(f"commit {p['commit'][:12]} profile {a.profile}: include {inc['files']} files "
          f"{inc['bytes'] / 2**20:.1f} MiB; exclude {exc['files']} files {exc['bytes'] / 2**20:.1f} MiB")
    for name, r in exc["by_rule"].items():
        print(f"  excluded {name}: {r['files']} files {r['bytes'] / 2**20:.1f} MiB — {r['why']}")
    for t in tags:
        print(f"  tag {t['tag']}: {t['status']}")
    if bad:
        print("\n".join(bad))
        print("export: FAIL (gate findings; nothing written)")
        return 1
    if a.check:
        print("export check: ok (nothing written)")
        return 0
    prefix = f"malha-{p['commit'][:12]}-{a.profile}"
    raw = B.snapshot_tar(p["included"], manifest, prefix)
    problems = B.verify_snapshot(raw, manifest, prefix)
    if problems:
        print("\n".join(problems))
        raise SystemExit("the archive does not match its manifest; nothing written")
    gz = B.gz_bytes(raw)
    outdir = Path(a.out)
    outdir.mkdir(parents=True, exist_ok=True)
    tarball = outdir / f"{prefix}.tar.gz"
    tarball.write_bytes(gz)
    side = outdir / f"{prefix}.manifest.json"
    side.write_bytes(B.manifest_bytes(manifest))
    (outdir / f"{prefix}.tar.gz.sha256").write_text(f"{sha256(gz)}  {tarball.name}\n")
    print(f"wrote {tarball} ({len(gz) / 2**20:.1f} MiB) sha256 {sha256(gz)}")
    print(f"wrote {side}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
