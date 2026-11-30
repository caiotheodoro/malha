"""Export a source/analysis snapshot of one commit for an immutable release.

The archive is built from the blobs of a git revision, never from the working
directory, so an untracked or ignored file (``.env``, ``docs/private``, a
trajectory store, adapter weights) cannot ride along, and an uncommitted edit
cannot differ from the commit the archive names. Two runs on the same revision
write byte-identical archives.

Profiles:

  slim  code, registrations, decision log, paper source, specs, tests, small
        result artifacts and generated tables. Excluded, and listed with size
        and SHA-256 in the manifest so a separately released archive can be
        checked against it: provider transcript caches, per-lane shard logs,
        the duplicated trace file and built PDFs.
  full  every tracked file.

Before writing, the key-shape and privacy gates of ``scripts/release_gate.py``
run over exactly the bytes that will be archived; a finding aborts the export.
After writing, the archive is re-read and every member is compared with the
manifest. The manifest records the tag audit as observed, including tags that
are absent.

    uv run python scripts/export_release_snapshot.py --check          # plan only
    uv run python scripts/export_release_snapshot.py --out dist       # write
    uv run python scripts/export_release_snapshot.py --profile full --rev HEAD
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import re
import subprocess
import sys
import tarfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import release_gate as G

ROOT = G.ROOT
MANIFEST_NAME = "RELEASE_MANIFEST.json"

# (rule name, pattern, why). First match wins; order is the documentation.
SLIM_EXCLUDE: list[tuple[str, re.Pattern[str], str]] = [
    ("transcript_cache", re.compile(r"^results/(v22/vlm_ocr_shards|v2/vlm_ocr)/cache/"),
     "provider transcripts; not regenerable, released as a separate archive"),
    ("lane_shard_logs", re.compile(r"^results/v22/[a-z_]+_shards/.*\.(log|out|err)$"),
     "per-lane run logs"),
    ("continuation_logs", re.compile(r"^results/v22/continuation/.*\.log$"), "orchestrator logs"),
    ("duplicate_traces", re.compile(r"^data/kaggle_traces/traces\.jsonl$"),
     "kernel-upload copy of data/traces.jsonl"),
    ("built_pdf", re.compile(r"^paper/malha[^/]*\.pdf$"), "built from the included source"),
    ("training_adapter", re.compile(r"^training/.*adapter"), "weights are released as artifacts"),
]


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def tree_files(rev: str, root: Path = ROOT) -> list[tuple[str, str, str]]:
    """(mode, blob, path) for every regular file of the revision."""
    raw = subprocess.run(["git", "ls-tree", "-r", "-z", rev], cwd=root, check=True,
                         capture_output=True).stdout.decode()
    out = []
    for entry in raw.split("\0"):
        if not entry:
            continue
        meta, path = entry.split("\t", 1)
        mode, kind, blob = meta.split()
        if kind == "blob" and mode in ("100644", "100755"):
            out.append((mode, blob, path))
    return sorted(out, key=lambda t: t[2])


def read_blobs(blobs: list[str], root: Path = ROOT) -> dict[str, bytes]:
    p = subprocess.Popen(["git", "cat-file", "--batch"], cwd=root, stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE)
    out: dict[str, bytes] = {}
    uniq = sorted(set(blobs))
    data, _ = p.communicate(("\n".join(uniq) + "\n").encode())
    buf = io.BytesIO(data)
    for b in uniq:
        header = buf.readline().split()
        if len(header) != 3 or header[1] != b"blob":
            raise SystemExit(f"cannot read blob {b}")
        out[b] = buf.read(int(header[2]))
        buf.read(1)
    return out


def exclusion(path: str, profile: str) -> tuple[str, str] | None:
    if profile == "full":
        return None
    for name, pat, why in SLIM_EXCLUDE:
        if pat.search(path):
            return name, why
    return None


def plan(rev: str, profile: str, root: Path = ROOT) -> dict:
    commit = G.git("rev-parse", f"{rev}^{{commit}}", root=root)
    files = tree_files(commit, root)
    blobs = read_blobs([b for _, b, _ in files], root)
    included, excluded = [], []
    for mode, blob, path in files:
        data = blobs[blob]
        rec = {"path": path, "bytes": len(data), "sha256": sha256(data)}
        ex = exclusion(path, profile)
        if ex:
            excluded.append({**rec, "rule": ex[0]})
        else:
            included.append({**rec, "mode": mode, "_data": data})
    return {"commit": commit, "included": included, "excluded": excluded}


def gate(included: list[dict], root: Path = ROOT) -> dict:
    allow = G.load_allowlist(root)
    files = [(f["path"], f["_data"]) for f in included]
    result = {}
    for name, scanner in (("key_shape", G.scan_keys), ("privacy", G.scan_privacy)):
        bad, accepted, n = G.run_scan(files, scanner, allow)
        for f in bad:
            print(f"FOUND {f['path']}:{f['line']} rule={f['rule']} len={f['length']} "
                  f"sha256_12={f['sha256_12']}")
        result[name] = {"files_scanned": n, "findings": len(bad), "allowlisted": len(accepted)}
    return result


def build_manifest(p: dict, profile: str, gates: dict, root: Path = ROOT) -> dict:
    commit = p["commit"]
    rules = {name: why for name, _, why in SLIM_EXCLUDE}
    by_rule: dict[str, dict] = {}
    for e in p["excluded"]:
        r = by_rule.setdefault(e["rule"], {"why": rules[e["rule"]], "files": 0, "bytes": 0})
        r["files"] += 1
        r["bytes"] += e["bytes"]
    audit = G.audit_tags(root)
    return {
        "what": "malha source/analysis snapshot; built by scripts/export_release_snapshot.py "
                "from git blobs of the commit below",
        "commit": commit,
        "tree": G.git("rev-parse", f"{commit}^{{tree}}", root=root),
        "commit_date": G.git("log", "-1", "--format=%cI", commit, root=root),
        "profile": profile,
        "gates": gates,
        "tags_as_observed_at_export": [
            {k: r[k] for k in ("tag", "present_in_this_clone", "status") if k in r}
            | ({"commit_sha": r["commit_sha"]} if "commit_sha" in r else {})
            for r in audit["tags"]],
        "tag_caveat": "A tag listed as absent was not available to the exporter; its date and "
                      "commit are a record in the tree, not something this archive proves. A tag "
                      "outside history dates another history, not this commit.",
        "included": {"files": len(p["included"]), "bytes": sum(f["bytes"] for f in p["included"])},
        "excluded": {"files": len(p["excluded"]), "bytes": sum(f["bytes"] for f in p["excluded"]),
                     "by_rule": dict(sorted(by_rule.items()))},
        "files": [{k: f[k] for k in ("path", "bytes", "sha256")} for f in p["included"]],
        "excluded_files": p["excluded"],
    }


def write_archive(p: dict, manifest: dict, out: Path, prefix: str, root: Path = ROOT) -> None:
    mtime = int(G.git("log", "-1", "--format=%ct", p["commit"], root=root))
    members = [(f["path"], f["_data"], 0o755 if f["mode"] == "100755" else 0o644)
               for f in p["included"]]
    members.append((MANIFEST_NAME, (json.dumps(manifest, indent=1) + "\n").encode(), 0o644))
    with out.open("wb") as raw, \
            gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0, compresslevel=9) as gz, \
            tarfile.open(fileobj=gz, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for path, data, mode in sorted(members):
            ti = tarfile.TarInfo(f"{prefix}/{path}")
            ti.size, ti.mtime, ti.mode = len(data), mtime, mode
            ti.uid = ti.gid = 0
            ti.uname = ti.gname = ""
            tar.addfile(ti, io.BytesIO(data))


def verify_archive(out: Path, manifest: dict, prefix: str) -> None:
    want = {f["path"]: f["sha256"] for f in manifest["files"]}
    got: dict[str, str] = {}
    with tarfile.open(out, "r:gz") as tar:
        for m in tar:
            if not m.isfile() or not m.name.startswith(prefix + "/"):
                raise SystemExit(f"unexpected archive member {m.name}")
            got[m.name[len(prefix) + 1:]] = sha256(tar.extractfile(m).read())
    got.pop(MANIFEST_NAME, None)
    if got != want:
        diff = sorted(set(got) ^ set(want)) or sorted(k for k in want if got[k] != want[k])
        raise SystemExit(f"archive does not match its manifest: {diff[:5]}")
    banned = [p for p in got if any(pat.search(p) for _, pat in G.FORBIDDEN_TRACKED)]
    if banned:
        raise SystemExit(f"archive holds forbidden paths: {banned[:5]}")


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--rev", default="HEAD")
    ap.add_argument("--profile", choices=("slim", "full"), default="slim")
    ap.add_argument("--out", default="dist", help="output directory (dist/ is git-ignored)")
    ap.add_argument("--check", action="store_true", help="plan and gate, write nothing")
    a = ap.parse_args(argv)

    p = plan(a.rev, a.profile, root)
    gates = gate(p["included"], root)
    manifest = build_manifest(p, a.profile, gates, root)
    inc, exc = manifest["included"], manifest["excluded"]
    print(f"commit {p['commit'][:12]} profile {a.profile}: include {inc['files']} files "
          f"{inc['bytes'] / 2**20:.1f} MiB; exclude {exc['files']} files {exc['bytes'] / 2**20:.1f} MiB")
    for name, r in exc["by_rule"].items():
        print(f"  excluded {name}: {r['files']} files {r['bytes'] / 2**20:.1f} MiB — {r['why']}")
    for t in manifest["tags_as_observed_at_export"]:
        print(f"  tag {t['tag']}: {t['status']}")
    if any(g["findings"] for g in gates.values()):
        print("export: FAIL (gate findings; nothing written)")
        return 1
    if a.check:
        print("export check: ok (nothing written)")
        return 0
    prefix = f"malha-{p['commit'][:12]}-{a.profile}"
    outdir = Path(a.out)
    outdir.mkdir(parents=True, exist_ok=True)
    tarball = outdir / f"{prefix}.tar.gz"
    write_archive(p, manifest, tarball, prefix, root)
    verify_archive(tarball, manifest, prefix)
    side = outdir / f"{prefix}.manifest.json"
    side.write_text(json.dumps(manifest, indent=1) + "\n")
    digest = sha256(tarball.read_bytes())
    (outdir / f"{prefix}.tar.gz.sha256").write_text(f"{digest}  {tarball.name}\n")
    print(f"wrote {tarball} ({tarball.stat().st_size / 2**20:.1f} MiB) sha256 {digest}")
    print(f"wrote {side}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
