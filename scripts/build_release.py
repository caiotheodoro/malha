"""Build the public artifact release: deterministic bundles, checksums, manifest, index.

The release is a pure function of one git commit. Files are read from the git
object store, never from the working tree, so an uncommitted edit or an ignored
file cannot ride along (AGENTS rule 10: `git ls-files`, not `ls`). Every tracked
file lands in exactly one bundle; the build fails if one is left over, if two
bundles claim the same file, or if a file trips the privacy checks below.

    uv run python scripts/build_release.py build  [--ref HEAD] [--out dist/release]
    uv run python scripts/build_release.py verify [--dir dist/release] [--index release/<label>]

Output directory:

    bundles/malha-<label>-<bundle>.tar.gz   one archive per bundle
    FILES.sha256                            sha256 of every file, `sha256sum -c` format
    RELEASE.json                            the manifest: commit, bundles, sizes, digests
    SHA256SUMS                              sha256 of the archives, FILES.sha256, RELEASE.json
    README.md                               index for the GitHub release / HF dataset repo

Determinism. Members are sorted by path, owner and group are zeroed, the mtime
of every member is the committer time of the source commit, modes are 0644 or
0755 as git records them, and the gzip header carries no name or timestamp. The
uncompressed tar stream is therefore byte-identical on any machine; `tar_sha256`
is the digest to compare across machines. The .tar.gz bytes also depend on the
zlib build, which is recorded in BUILDINFO.json and nowhere else.

Privacy checks (a hit is fatal, nothing is silently dropped): no `.env` file
other than `.env.template`, nothing under `docs/private/`, no weights file, no
provider workspace id or machine home path (the patterns of
`scripts/scrub_provider_ids.py`), and no string shaped like a credential.

Nothing is uploaded. The README lists the commands a holder of credentials
would run; this script never opens a network connection.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import platform
import re
import subprocess
import sys
import tarfile
import zlib
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parent))
from scrub_provider_ids import HOME_ANY, WRK

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "malha-release/1"
REPOSITORY = "https://github.com/caiotheodoro/malha"  # as in CITATION.cff
GZIP_LEVEL = 9
INDEX_FILES = ("RELEASE.json", "SHA256SUMS", "README.md", "BUILDINFO.json")  # small; committed under release/
# The committed index describes a commit, so it can never be inside that commit's bundles.
EXCLUDE_PREFIX = "release/"

# First match wins; the last rule catches the rest, so the partition is total.
BUNDLES: list[tuple[str, tuple[str, ...], str]] = [
    ("results-v22", ("results/v22/",),
     "v2.2 exploratory measurement: episodes, shards, manifests, analysis, VLM transcripts"),
    ("results-v2", ("results/v2/",),
     "v2 / v2.1 measurement: episodes, analysis, expert traces, generated tables"),
    ("results-v1", ("results/",),
     "v1 rollout and probe reports (legacy, exploratory)"),
    ("paper", ("paper/",),
     "LaTeX source of the paper with generated tables and figures"),
    ("training", ("training/",),
     "SFT/GRPO training scripts and diagnostic reports (no weights)"),
    ("source", ("",),
     "code, tests, scripts, specs, frozen contract and pre-registrations, docs, decision log"),
]

FORBIDDEN_PATH = re.compile(
    r"(^|/)\.env($|\.(?!template$))|^docs/private/|\.(safetensors|ckpt|pt|pth|gguf)$|"
    r"(^|/)(id_rsa|id_ed25519|credentials\.json|\.netrc|\.npmrc|\.pypirc)$")
CREDENTIAL = re.compile(
    rb"\bsk-(?:proj-|ant-)?[A-Za-z0-9_\-]{32,}|\bhf_[A-Za-z0-9]{30,}|\bgh[pousr]_[A-Za-z0-9]{36,}|"
    rb"\bgithub_pat_[A-Za-z0-9_]{40,}|\bAKIA[0-9A-Z]{16}\b|\bAIza[0-9A-Za-z_\-]{35}\b|"
    rb"\bxox[abprs]-[A-Za-z0-9\-]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----")


def git(*args: str, repo: Path = ROOT, stdin: bytes | None = None) -> bytes:
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True,
                          input=stdin).stdout


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def read_tree(ref: str, repo: Path) -> list[dict]:
    """Every blob of the commit: path, mode, bytes. Read from the object store."""
    entries = []
    for rec in git("ls-tree", "-r", "-z", ref, repo=repo).split(b"\0"):
        if not rec:
            continue
        meta, path = rec.split(b"\t", 1)
        mode, kind, oid = meta.decode().split()
        if kind != "blob":
            raise SystemExit(f"{path.decode()}: {kind} entries (submodules) are not packaged")
        entries.append({"path": path.decode(), "mode": mode, "oid": oid})
    out = git("cat-file", "--batch", repo=repo,
              stdin="".join(e["oid"] + "\n" for e in entries).encode())
    pos = 0
    for e in entries:
        nl = out.index(b"\n", pos)
        oid, kind, size = out[pos:nl].decode().split()
        if oid != e["oid"] or kind != "blob":
            raise SystemExit(f"git cat-file returned {oid} {kind} for {e['path']}")
        e["data"] = out[nl + 1: nl + 1 + int(size)]
        pos = nl + 1 + int(size) + 1
    return sorted((e for e in entries if not e["path"].startswith(EXCLUDE_PREFIX)),
                  key=lambda e: e["path"].encode())


def bundle_of(path: str) -> str:
    hits = [name for name, prefixes, _ in BUNDLES if path.startswith(prefixes)]
    return hits[0]


def privacy_problems(entries: list[dict]) -> list[str]:
    bad = []
    paths = {e["path"] for e in entries}
    for e in entries:
        p, b = e["path"], e["data"]
        if FORBIDDEN_PATH.search(p):
            bad.append(f"{p}: path is not releasable")
        if e["mode"] == "120000":
            target = PurePosixPath(p).parent / b.decode()
            parts: list[str] = []
            for part in target.parts:
                if part == "..":
                    if not parts:
                        bad.append(f"{p}: symlink leaves the tree ({b.decode()})")
                        break
                    parts.pop()
                elif part != ".":
                    parts.append(part)
            else:
                t = "/".join(parts)
                if b.startswith(b"/") or not (t in paths or any(q.startswith(t + "/")
                                                                for q in paths)):
                    bad.append(f"{p}: symlink target {b.decode()} is not a tracked path")
            continue
        if b"\0" in b[:8192]:
            continue
        n_wrk, n_home, n_cred = len(WRK.findall(b)), len(HOME_ANY.findall(b)), \
            len(CREDENTIAL.findall(b))
        if n_wrk or n_home or n_cred:
            bad.append(f"{p}: workspace_ids={n_wrk} machine_paths={n_home} "
                       f"credential_shaped={n_cred}")
    return bad


def tar_bytes(entries: list[dict], prefix: str, mtime: int) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for e in entries:
            info = tarfile.TarInfo(f"{prefix}/{e['path']}")
            info.mtime, info.uid, info.gid, info.uname, info.gname = mtime, 0, 0, "", ""
            if e["mode"] == "120000":
                info.type, info.linkname, info.mode = tarfile.SYMTYPE, e["data"].decode(), 0o777
                tar.addfile(info)
            else:
                info.size = len(e["data"])
                info.mode = 0o755 if e["mode"] == "100755" else 0o644
                tar.addfile(info, io.BytesIO(e["data"]))
    return buf.getvalue()


def gz_bytes(raw: bytes) -> bytes:
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", compresslevel=GZIP_LEVEL, mtime=0,
                       filename="") as gz:
        gz.write(raw)
    return buf.getvalue()


def human(n: int) -> str:
    return f"{n / 1024:.1f} KiB" if n < 1024 * 1024 else f"{n / 1024 / 1024:.2f} MiB"


def files_listing(entries: list[dict]) -> str:
    return "".join(f"{sha256(e['data'])}  {e['path']}\n" for e in entries
                   if e["mode"] != "120000")


def render_readme(m: dict) -> str:
    src, label = m["source"], m["label"]
    rows = "\n".join(
        f"| `{b['archive']}` | {b['n_files']} | {b['bytes']:,} | {b['uncompressed_bytes']:,} | "
        f"`{b['sha256']}` | {b['description']} |" for b in m["bundles"])
    tot = m["totals"]
    return f"""---
license: apache-2.0
language:
- pt
- en
pretty_name: malha release artifacts ({label})
tags:
- synthetic
- accounting
- audit
- agents
- benchmark
---

# malha — release artifacts `{label}`

Generated by `scripts/build_release.py`; do not edit by hand. Every number on
this page is copied from `RELEASE.json`, which the script writes from the git
object store of one commit.

| | |
|---|---|
| source repository | {src['repository']} |
| source commit | `{src['commit']}` |
| source tree | `{src['tree']}` |
| committer time (UTC epoch, also every archive mtime) | {src['commit_time']} |
| files | {tot['n_files']} regular + {tot['n_symlinks']} symlinks |
| bytes, uncompressed | {tot['uncompressed_bytes']:,} |
| bytes, archives | {tot['archive_bytes']:,} |

## Status of what is inside

This is a packaging of the repository at the commit above, nothing more. It adds
no measurement and changes none. The scientific status of the contents is the
one the repository states: no result is confirmatory, the v2.2 pool is
exploratory because its oracle guard failed, v1 rows are legacy, and the 8B
SFT/GRPO reports are diagnostic. Read `README.md`, `docs/DECISIONS.md` and
`results/v22/SUMMARY.md` inside the `source` and `results-v22` bundles before
quoting anything. Negative results are in the bundles, not filtered out.

Not in any bundle, because they are not tracked in git: the generated world
pools, agent trajectories, Tesseract caches and model weights.

## Bundles

Every tracked file of the commit is in exactly one bundle. Archives unpack under
`malha-{label}/` and can be unpacked on top of each other to recover the tree.

| archive | files | bytes | uncompressed bytes | sha256 | contents |
|---|---|---|---|---|---|
{rows}

## Index files

| file | what |
|---|---|
| `RELEASE.json` | manifest: commit, bundle sizes and digests, symlinks, schema `{m['schema']}` |
| `FILES.sha256` | sha256 of each of the {tot['n_files']} regular files; sha256 of this list: `{m['files_listing']['sha256']}` |
| `SHA256SUMS` | sha256 of every archive, of `FILES.sha256` and of `RELEASE.json` |
| `BUILDINFO.json` | Python and zlib of the build machine (not part of the deterministic output) |

## Verify

```bash
sha256sum -c SHA256SUMS                         # archives and index intact
for a in bundles/*.tar.gz; do tar -xzf "$a"; done
(cd malha-{label} && sha256sum -c --quiet ../FILES.sha256)   # every file intact
```

From a checkout of the repository at the source commit:

```bash
uv run python scripts/build_release.py verify --dir <this directory>
uv run python scripts/build_release.py build --ref {src['commit']} --out /tmp/rebuild
diff /tmp/rebuild/RELEASE.json <this directory>/RELEASE.json
```

`tar_sha256` in `RELEASE.json` is the digest of the uncompressed tar stream and
is the same on every machine. The `.tar.gz` digest also depends on the zlib
build; if only that one differs, compare `gzip -dc archive | sha256sum` with
`tar_sha256`.

## Publishing (not done by the build)

The build uploads nothing. With credentials, from this directory:

```bash
gh release create <tag> --target {src['commit']} --title "malha {label}" \\
    --notes-file README.md bundles/*.tar.gz RELEASE.json FILES.sha256 SHA256SUMS
hf upload <namespace>/<dataset-repo> . . --repo-type dataset
```

## License

Code and synthetic data: Apache-2.0 (`LICENSE` in the `source` bundle). All
company identities are synthetic (`docs/ETHICS.md`).
"""


def build(ref: str, out: Path, label: str | None, repo: Path = ROOT) -> dict:
    commit = git("rev-parse", "--verify", f"{ref}^{{commit}}", repo=repo).decode().strip()
    tree = git("rev-parse", f"{commit}^{{tree}}", repo=repo).decode().strip()
    mtime = int(git("show", "-s", "--format=%ct", commit, repo=repo).decode())
    label = label or commit[:12]
    if not re.fullmatch(r"[A-Za-z0-9._-]+", label):
        raise SystemExit(f"label {label!r}: use letters, digits, dot, dash, underscore")
    entries = read_tree(commit, repo)
    bad = privacy_problems(entries)
    if bad:
        print("\n".join(bad))
        raise SystemExit(f"privacy check failed on {len(bad)} files; nothing written")
    names = [e["path"] for e in entries]
    if len(set(names)) != len(names):
        raise SystemExit("duplicate paths in tree")

    (out / "bundles").mkdir(parents=True, exist_ok=True)
    stale = [p for p in (out / "bundles").iterdir()]
    for p in stale:
        p.unlink()
    prefix = f"malha-{label}"
    bundles, assigned = [], 0
    for name, _, desc in BUNDLES:
        members = [e for e in entries if bundle_of(e["path"]) == name]
        if not members:
            continue
        assigned += len(members)
        raw = tar_bytes(members, prefix, mtime)
        gz = gz_bytes(raw)
        archive = f"bundles/{prefix}-{name}.tar.gz"
        (out / archive).write_bytes(gz)
        regular = [e for e in members if e["mode"] != "120000"]
        bundles.append({
            "name": name, "archive": archive, "description": desc,
            "n_files": len(regular), "n_symlinks": len(members) - len(regular),
            "uncompressed_bytes": sum(len(e["data"]) for e in regular),
            "bytes": len(gz), "sha256": sha256(gz),
            "tar_bytes": len(raw), "tar_sha256": sha256(raw),
            "files_sha256": sha256(files_listing(members).encode()),
        })
    if assigned != len(entries):
        raise SystemExit(f"partition broken: {assigned} assigned of {len(entries)}")

    listing = files_listing(entries).encode()
    (out / "FILES.sha256").write_bytes(listing)
    manifest = {
        "schema": SCHEMA,
        "label": label,
        "source": {
            "repository": REPOSITORY,
            "commit": commit, "tree": tree, "commit_time": mtime,
        },
        "archive_prefix": prefix,
        "format": {"tar": "pax", "gzip_level": GZIP_LEVEL, "member_mtime": mtime,
                   "owner": "0:0", "order": "path bytes ascending"},
        "excluded_prefix": EXCLUDE_PREFIX,
        "totals": {
            "n_files": sum(b["n_files"] for b in bundles),
            "n_symlinks": sum(b["n_symlinks"] for b in bundles),
            "uncompressed_bytes": sum(b["uncompressed_bytes"] for b in bundles),
            "archive_bytes": sum(b["bytes"] for b in bundles),
        },
        "files_listing": {"path": "FILES.sha256", "bytes": len(listing),
                          "sha256": sha256(listing)},
        "symlinks": [{"path": e["path"], "target": e["data"].decode()}
                     for e in entries if e["mode"] == "120000"],
        "privacy_checks": {"files_scanned": len(entries), "problems": 0},
        "bundles": bundles,
    }
    rel = (json.dumps(manifest, indent=1, sort_keys=True) + "\n").encode()
    (out / "RELEASE.json").write_bytes(rel)
    (out / "README.md").write_text(render_readme(manifest))
    sums = [(b["sha256"], b["archive"]) for b in bundles]
    sums += [(sha256(listing), "FILES.sha256"), (sha256(rel), "RELEASE.json")]
    (out / "SHA256SUMS").write_text("".join(f"{h}  {p}\n" for h, p in sums))
    (out / "BUILDINFO.json").write_text(json.dumps({
        "python": platform.python_version(), "zlib": zlib.ZLIB_RUNTIME_VERSION,
        "platform": platform.system().lower() + "-" + platform.machine(),
        "builder_sha256": sha256(Path(__file__).read_bytes()),
    }, indent=1, sort_keys=True) + "\n")
    return manifest


def verify(d: Path, index: Path | None = None) -> list[str]:
    """Problems found in a built release directory; an empty list means it holds."""
    bad: list[str] = []
    manifest = json.loads((d / "RELEASE.json").read_text())
    if manifest.get("schema") != SCHEMA:
        return [f"RELEASE.json schema is {manifest.get('schema')!r}, expected {SCHEMA!r}"]
    for line in (d / "SHA256SUMS").read_text().splitlines():
        h, p = line.split("  ", 1)
        if not (d / p).is_file():
            bad.append(f"SHA256SUMS names {p}, which is missing")
        elif sha256((d / p).read_bytes()) != h:
            bad.append(f"{p}: sha256 differs from SHA256SUMS")
    summed = {ln.split("  ", 1)[1] for ln in (d / "SHA256SUMS").read_text().splitlines()}
    want = {b["archive"] for b in manifest["bundles"]} | {"FILES.sha256", "RELEASE.json"}
    if summed != want:
        bad.append(f"SHA256SUMS covers {sorted(summed ^ want)} differently from RELEASE.json")
    on_disk = {f"bundles/{p.name}" for p in (d / "bundles").iterdir()}
    if on_disk != {b["archive"] for b in manifest["bundles"]}:
        bad.append("bundles/ does not hold exactly the archives of RELEASE.json")

    listing = (d / "FILES.sha256").read_bytes()
    if sha256(listing) != manifest["files_listing"]["sha256"]:
        bad.append("FILES.sha256 differs from the digest in RELEASE.json")
    expected = dict(reversed(ln.split("  ", 1)) for ln in listing.decode().splitlines())
    prefix = manifest["archive_prefix"] + "/"
    mtime = manifest["source"]["commit_time"]
    seen: dict[str, str] = {}
    links: dict[str, str] = {}
    for b in manifest["bundles"]:
        path = d / b["archive"]
        if not path.is_file():
            continue
        gz = path.read_bytes()
        raw = gzip.decompress(gz)
        if (len(gz), sha256(gz)) != (b["bytes"], b["sha256"]):
            bad.append(f"{b['archive']}: size or sha256 differs from RELEASE.json")
        if (len(raw), sha256(raw)) != (b["tar_bytes"], b["tar_sha256"]):
            bad.append(f"{b['archive']}: tar stream differs from RELEASE.json")
        if gz[4:8] != b"\0\0\0\0" or gz[3] & 0x08:
            bad.append(f"{b['archive']}: gzip header carries a timestamp or a name")
        n_files = n_links = n_bytes = 0
        order: list[bytes] = []
        with tarfile.open(fileobj=io.BytesIO(raw)) as tar:
            for info in tar:
                if not info.name.startswith(prefix):
                    bad.append(f"{b['archive']}: member {info.name} outside {prefix}")
                    continue
                rel = info.name[len(prefix):]
                order.append(rel.encode())
                if rel in seen or rel in links:
                    bad.append(f"{rel}: in more than one bundle")
                if bundle_of(rel) != b["name"]:
                    bad.append(f"{rel}: belongs to {bundle_of(rel)}, found in {b['name']}")
                if (info.mtime, info.uid, info.gid, info.uname, info.gname) != \
                        (mtime, 0, 0, "", ""):
                    bad.append(f"{rel}: mtime/owner not normalised")
                if info.issym():
                    links[rel], n_links = info.linkname, n_links + 1
                elif info.isreg():
                    data = tar.extractfile(info).read()
                    seen[rel] = sha256(data)
                    n_files, n_bytes = n_files + 1, n_bytes + len(data)
                    if info.mode not in (0o644, 0o755):
                        bad.append(f"{rel}: mode {info.mode:o}")
                else:
                    bad.append(f"{rel}: unexpected member type")
        if order != sorted(order):
            bad.append(f"{b['archive']}: members not in path order")
        if (n_files, n_links, n_bytes) != (b["n_files"], b["n_symlinks"],
                                           b["uncompressed_bytes"]):
            bad.append(f"{b['archive']}: file count or bytes differ from RELEASE.json")
    if seen != expected:
        diff = sorted(set(seen.items()) ^ set(expected.items()))
        bad.append(f"archives and FILES.sha256 disagree on {len(diff)} entries, "
                   f"e.g. {diff[:3]}")
    if links != {s["path"]: s["target"] for s in manifest["symlinks"]}:
        bad.append("symlinks in archives differ from RELEASE.json")
    t = manifest["totals"]
    bs = manifest["bundles"]
    if (t["n_files"], t["n_symlinks"], t["uncompressed_bytes"], t["archive_bytes"]) != (
            len(seen), len(links), sum(b["uncompressed_bytes"] for b in bs),
            sum(b["bytes"] for b in bs)):
        bad.append("totals in RELEASE.json do not add up")
    if (d / "README.md").read_text() != render_readme(manifest):
        bad.append("README.md is not what RELEASE.json renders to")
    if index is not None:
        for name in INDEX_FILES[:3]:
            if not (index / name).is_file():
                bad.append(f"{index / name} is missing")
            elif (index / name).read_bytes() != (d / name).read_bytes():
                bad.append(f"{index / name} differs from the built {name}")
    return bad


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="build the release from a git commit")
    b.add_argument("--ref", default="HEAD")
    b.add_argument("--out", default="dist/release")
    b.add_argument("--label", default=None, help="release name (default: short commit)")
    b.add_argument("--index", default=None,
                   help="also copy the small index files here (to commit); archives stay in --out")
    v = sub.add_parser("verify", help="check a built release directory against itself")
    v.add_argument("--dir", default="dist/release")
    v.add_argument("--index", default=None,
                   help="also require this committed index to match the build byte for byte")
    a = ap.parse_args(argv)
    if a.cmd == "build":
        out = Path(a.out)
        m = build(a.ref, out, a.label)
        bad = verify(out)
        if bad:
            print("\n".join(bad))
            raise SystemExit("the release just built does not verify")
        if a.index:
            Path(a.index).mkdir(parents=True, exist_ok=True)
            for name in INDEX_FILES:
                (Path(a.index) / name).write_bytes((out / name).read_bytes())
        t = m["totals"]
        print(f"release {m['label']} of {m['source']['commit'][:12]}: {len(m['bundles'])} bundles, "
              f"{t['n_files']} files, {human(t['uncompressed_bytes'])} -> "
              f"{human(t['archive_bytes'])}; wrote {out}")
        for bn in m["bundles"]:
            print(f"  {bn['sha256']}  {bn['archive']}  {bn['n_files']} files  {human(bn['bytes'])}")
        return 0
    bad = verify(Path(a.dir), Path(a.index) if a.index else None)
    print("\n".join(bad) if bad else f"release in {a.dir} verifies")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
