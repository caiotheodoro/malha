"""Build the public artifact release: deterministic bundles, slim snapshot, checksums, index.

This is the one packaging engine (D074). `scripts/export_release_snapshot.py` is
a command-line front end to the snapshot half of this module and holds no
packaging logic of its own.

The release is a pure function of one git commit. Files are read from the git
object store, never from the working tree, so an uncommitted edit or an ignored
file cannot ride along (AGENTS rule 10: `git ls-files`, not `ls`). Every tracked
file lands in exactly one bundle; the build fails if one is left over, if two
bundles claim the same file, or if a file trips the gates below.

    uv run python scripts/build_release.py build  [--ref HEAD] [--out dist/release]
    uv run python scripts/build_release.py verify [--dir dist/release] [--index release/<label>]

Output directory:

    bundles/malha-<label>-<bundle>.tar.gz     one archive per bundle; together, every file
    snapshot/malha-<label>-slim.tar.gz        one reading/audit archive: the bundles minus
                                              the files the slim rules exclude
    snapshot/malha-<label>-slim.manifest.json what the snapshot holds and what it leaves out
    FILES.sha256                              sha256 of every file, `sha256sum -c` format
    RELEASE.json                              the manifest: commit, bundles, snapshot, digests
    SHA256SUMS                                sha256 of every archive and index file above
    README.md                                 index for the GitHub release / HF dataset repo
    BUILDINFO.json                            build machine and tag observation; the only
                                              file that is not a function of the commit

Determinism. Members are sorted by path, owner and group are zeroed, the mtime
of every member is the committer time of the source commit, modes are 0644 or
0755 as git records them, and the gzip header carries no name or timestamp. The
uncompressed tar stream is therefore byte-identical on any machine; `tar_sha256`
is the digest to compare across machines. The .tar.gz bytes also depend on the
zlib build, which is recorded in BUILDINFO.json and nowhere else.

Gates (a hit is fatal, nothing is silently dropped). Two sets run over exactly
the bytes to be archived, and both must pass: the checks of this file (no `.env`
other than `.env.template`, nothing under `docs/private/`, no weights file, no
provider workspace id or machine home path, no credential-shaped string, no
symlink that leaves the tree) and the key-shape and privacy scanners of
`scripts/release_gate.py` (D060). The allowlist of the latter is read from the
commit being packaged, not from the working tree.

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
import release_gate as G
from scrub_provider_ids import HOME_ANY, WRK

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "malha-release/2"
REPOSITORY = "https://github.com/caiotheodoro/malha"  # as in CITATION.cff
GZIP_LEVEL = 9
INDEX_FILES = ("RELEASE.json", "SHA256SUMS", "README.md", "BUILDINFO.json")  # small; committed under release/
# The committed index describes a commit, so it can never be inside that commit's bundles.
EXCLUDE_PREFIX = "release/"
MANIFEST_NAME = "RELEASE_MANIFEST.json"  # member written into every snapshot archive
SNAPSHOT_PROFILE = "slim"                # the profile the release layout carries
BUILDER_FILES = ("build_release.py", "release_gate.py", "scrub_provider_ids.py")

# (rule name, pattern, why). First match wins; order is the documentation.
# `full` applies none of them. A file excluded here is still in a bundle, except
# under `release_index`, which no bundle holds either.
SLIM_EXCLUDE: list[tuple[str, re.Pattern[str], str]] = [
    ("release_index", re.compile(r"^release/"),
     "committed indexes of earlier builds; an index is not part of what it describes"),
    ("transcript_cache", re.compile(r"^results/(v22/vlm_ocr_shards|v2/vlm_ocr)/cache/"),
     "provider transcripts; not regenerable, carried by the results bundles"),
    ("lane_shard_logs", re.compile(r"^results/v22/[a-z_]+_shards/.*\.(log|out|err)$"),
     "per-lane run logs"),
    ("continuation_logs", re.compile(r"^results/v22/continuation/.*\.log$"), "orchestrator logs"),
    ("duplicate_traces", re.compile(r"^data/kaggle_traces/traces\.jsonl$"),
     "kernel-upload copy of data/traces.jsonl"),
    ("built_pdf", re.compile(r"^paper/malha[^/]*\.pdf$"), "built from the included source"),
    ("training_adapter", re.compile(r"^training/.*adapter"), "weights are released as artifacts"),
]
DANGLING = ("dangling_symlink", "symlink whose target is excluded by another rule")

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


def read_tree(ref: str, repo: Path, everything: bool = False) -> list[dict]:
    """Every blob of the commit: path, mode, bytes. Read from the object store.
    `release/` is left out unless `everything` is set."""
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
    return sorted((e for e in entries if everything or not e["path"].startswith(EXCLUDE_PREFIX)),
                  key=lambda e: e["path"].encode())


def bundle_of(path: str) -> str:
    hits = [name for name, prefixes, _ in BUNDLES if path.startswith(prefixes)]
    return hits[0]


def link_target(path: str, link: bytes) -> str | None:
    """Tree path a symlink resolves to; None if it climbs out of the tree."""
    parts: list[str] = []
    for part in (PurePosixPath(path).parent / link.decode()).parts:
        if part == "..":
            if not parts:
                return None
            parts.pop()
        elif part != ".":
            parts.append(part)
    return "/".join(parts)


def points_into(target: str, paths: set[str]) -> bool:
    return target in paths or any(q.startswith(target + "/") for q in paths)


def privacy_problems(entries: list[dict]) -> list[str]:
    bad = []
    paths = {e["path"] for e in entries}
    for e in entries:
        p, b = e["path"], e["data"]
        if FORBIDDEN_PATH.search(p):
            bad.append(f"{p}: path is not releasable")
        if e["mode"] == "120000":
            t = link_target(p, b)
            if t is None:
                bad.append(f"{p}: symlink leaves the tree ({b.decode()})")
            elif b.startswith(b"/") or not points_into(t, paths):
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


def allowlist_of(entries: list[dict]) -> dict[tuple[str, str, str], str]:
    """The accepted findings recorded in the commit itself (never the working tree)."""
    for e in entries:
        if e["path"] == G.ALLOWLIST:
            return {(a["path"], a["rule"], a["sha256_12"]): a["reason"]
                    for a in json.loads(e["data"])["allow"]}
    return {}


def gate(entries: list[dict]) -> tuple[list[str], dict]:
    """Both gate sets over the bytes to be archived: (problems, counts). A problem
    line names path, rule, length and a short digest, never the matched text."""
    bad = privacy_problems(entries)
    counts = {"builtin": {"files_scanned": len(entries), "problems": len(bad)}}
    allow = allowlist_of(entries)
    files = [(e["path"], b"" if e["mode"] == "120000" else e["data"]) for e in entries]
    for name, scanner in (("key_shape", G.scan_keys), ("privacy", G.scan_privacy)):
        found, accepted, n = G.run_scan(files, scanner, allow)
        bad += [f"FOUND {f['path']}:{f['line']} rule={f['rule']} len={f['length']} "
                f"sha256_12={f['sha256_12']}" for f in found]
        counts[name] = {"files_scanned": n, "findings": len(found), "allowlisted": len(accepted)}
    return bad, counts


# ------------------------------------------------------------------ snapshot
def snapshot_plan(entries: list[dict], profile: str) -> tuple[list[dict], list[dict]]:
    """Split a tree into (included, excluded) for a profile. Excluded records carry
    path, bytes, sha256 and the rule; a symlink left pointing at nothing included
    is excluded too, so the archive never holds a dangling link."""
    if profile not in ("slim", "full"):
        raise SystemExit(f"profile {profile!r}: use slim or full")
    included, excluded = [], []
    for e in entries:
        rule = None if profile == "full" else next(
            (name for name, pat, _ in SLIM_EXCLUDE if pat.search(e["path"])), None)
        (excluded if rule else included).append((e, rule))
    kept = {e["path"] for e, _ in included}
    for e, _ in list(included):
        if e["mode"] == "120000":
            t = link_target(e["path"], e["data"])
            if t is None or not points_into(t, kept - {e["path"]}):
                included.remove((e, None))
                excluded.append((e, DANGLING[0]))
    def rec(e, rule):
        r = {"path": e["path"], "bytes": len(e["data"]), "sha256": sha256(e["data"]), "rule": rule}
        return r | ({"symlink_target": e["data"].decode()} if e["mode"] == "120000" else {})
    return ([e for e, _ in included],
            sorted((rec(e, r) for e, r in excluded), key=lambda r: r["path"].encode()))


def snapshot_manifest(source: dict, profile: str, included: list[dict], excluded: list[dict],
                      gates: dict, tags: list[dict] | None = None) -> dict:
    """What a snapshot archive holds and leaves out. A function of the commit unless
    `tags` is given: the tag observation depends on the clone that made it."""
    why = {name: text for name, _, text in SLIM_EXCLUDE} | dict([DANGLING])
    by_rule: dict[str, dict] = {}
    for e in excluded:
        r = by_rule.setdefault(e["rule"], {"why": why[e["rule"]], "files": 0, "bytes": 0})
        r["files"] += 1
        r["bytes"] += e["bytes"]
    regular = [e for e in included if e["mode"] != "120000"]
    m = {
        "what": "malha source/analysis snapshot; built by scripts/build_release.py from git "
                "blobs of the commit below",
        "commit": source["commit"], "tree": source["tree"], "commit_time": source["commit_time"],
        "profile": profile,
        "gates": gates,
        "included": {"files": len(regular), "symlinks": len(included) - len(regular),
                     "bytes": sum(len(e["data"]) for e in regular)},
        "excluded": {"files": len(excluded), "bytes": sum(e["bytes"] for e in excluded),
                     "by_rule": dict(sorted(by_rule.items()))},
        "files": [{"path": e["path"], "bytes": len(e["data"]), "sha256": sha256(e["data"])}
                  for e in regular],
        "symlinks": [{"path": e["path"], "target": e["data"].decode()}
                     for e in included if e["mode"] == "120000"],
        "excluded_files": excluded,
    }
    if tags is not None:
        m["tags_as_observed_at_export"] = tags
        m["tag_caveat"] = ("A tag listed as absent was not available to the exporter; its date "
                           "and commit are a record in the tree, not something this archive "
                           "proves. A tag outside history dates another history, not this commit.")
    return m


def manifest_bytes(manifest: dict) -> bytes:
    return (json.dumps(manifest, indent=1) + "\n").encode()


def snapshot_tar(included: list[dict], manifest: dict, prefix: str) -> bytes:
    """The uncompressed snapshot archive: the included files plus the manifest."""
    if any(e["path"] == MANIFEST_NAME for e in included):
        raise SystemExit(f"the tree tracks a file named {MANIFEST_NAME}")
    members = [*included, {"path": MANIFEST_NAME, "mode": "100644",
                           "data": manifest_bytes(manifest)}]
    return tar_bytes(sorted(members, key=lambda e: e["path"].encode()), prefix,
                     manifest["commit_time"])


def verify_snapshot(raw: bytes, manifest: dict, prefix: str) -> list[str]:
    """Problems in a snapshot tar stream against its manifest; empty means it holds."""
    bad: list[str] = []
    want = {f["path"]: f["sha256"] for f in manifest["files"]}
    want_links = {s["path"]: s["target"] for s in manifest["symlinks"]}
    got: dict[str, str] = {}
    links: dict[str, str] = {}
    inner = None
    order: list[bytes] = []
    with tarfile.open(fileobj=io.BytesIO(raw)) as tar:
        for info in tar:
            if not info.name.startswith(prefix + "/"):
                bad.append(f"snapshot member {info.name} outside {prefix}/")
                continue
            rel = info.name[len(prefix) + 1:]
            order.append(rel.encode())
            if (info.mtime, info.uid, info.gid, info.uname, info.gname) != \
                    (manifest["commit_time"], 0, 0, "", ""):
                bad.append(f"snapshot {rel}: mtime/owner not normalised")
            if info.issym():
                links[rel] = info.linkname
            elif info.isreg():
                data = tar.extractfile(info).read()
                if rel == MANIFEST_NAME:
                    inner = data
                else:
                    got[rel] = sha256(data)
            else:
                bad.append(f"snapshot {rel}: unexpected member type")
    if order != sorted(order):
        bad.append("snapshot members not in path order")
    if inner != manifest_bytes(manifest):
        bad.append(f"{MANIFEST_NAME} inside the snapshot is not the manifest beside it")
    if got != want or links != want_links:
        diff = sorted(set(got.items()) ^ set(want.items())) + \
            sorted(set(links.items()) ^ set(want_links.items()))
        bad.append(f"snapshot does not match its manifest on {len(diff)} entries, e.g. {diff[:3]}")
    held = set(got) | set(links)
    banned = sorted(p for p in held if FORBIDDEN_PATH.search(p)
                    or any(pat.search(p) for _, pat in G.FORBIDDEN_TRACKED))
    if banned:
        bad.append(f"snapshot holds forbidden paths: {banned[:5]}")
    if held & {e["path"] for e in manifest["excluded_files"]}:
        bad.append("snapshot holds a file its manifest lists as excluded")
    return bad


def tags_observed(repo: Path) -> list[dict]:
    """Which registration tags this clone holds (release_gate.py tags), reduced to
    tag, presence, status and commit. An observation of the clone, not of the commit."""
    return [{k: r[k] for k in ("tag", "present_in_this_clone", "status", "commit_sha") if k in r}
            for r in G.audit_tags(repo)["tags"]]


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
    snap, gates = m["snapshot"], m["gates"]
    ex_rows = "\n".join(f"| `{name}` | {r['files']} | {r['bytes']:,} | {r['why']} |"
                        for name, r in snap["excluded"]["by_rule"].items())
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

Gates run over the bytes of the bundles before anything was written, all with
zero problems or the build would not exist: the packaging checks of
`scripts/build_release.py` ({gates['builtin']['files_scanned']} entries), the key-shape scanner
({gates['key_shape']['files_scanned']} files, {gates['key_shape']['allowlisted']} allowlisted findings) and the privacy scanner
({gates['privacy']['files_scanned']} files, {gates['privacy']['allowlisted']} allowlisted findings) of `scripts/release_gate.py`.
The gates match shapes; `docs/PROVENANCE.md` states what they cannot see.

## Bundles

Every tracked file of the commit is in exactly one bundle. Archives unpack under
`malha-{label}/` and can be unpacked on top of each other to recover the tree.

| archive | files | bytes | uncompressed bytes | sha256 | contents |
|---|---|---|---|---|---|
{rows}

## Snapshot

One archive for reading and audit: the files of the bundles minus the ones the
`{snap['profile']}` rules exclude. It adds no file that is not in a bundle. It unpacks
under `{snap['archive_prefix']}/` and carries its manifest as `{snap['manifest']['member']}`.

| archive | files | symlinks | bytes | uncompressed bytes | sha256 |
|---|---|---|---|---|---|
| `{snap['archive']}` | {snap['n_files']} | {snap['n_symlinks']} | {snap['bytes']:,} | {snap['uncompressed_bytes']:,} | `{snap['sha256']}` |

Left out of the snapshot ({snap['excluded']['files']} files, {snap['excluded']['bytes']:,} bytes), each listed
with size and sha256 in `{snap['manifest']['path']}`:

| rule | files | bytes | why |
|---|---|---|---|
{ex_rows}

## Index files

| file | what |
|---|---|
| `RELEASE.json` | manifest: commit, bundle sizes and digests, symlinks, schema `{m['schema']}` |
| `FILES.sha256` | sha256 of each of the {tot['n_files']} regular files; sha256 of this list: `{m['files_listing']['sha256']}` |
| `{snap['manifest']['path']}` | the snapshot's included and excluded files; sha256 `{snap['manifest']['sha256']}` |
| `SHA256SUMS` | sha256 of every archive, of the snapshot manifest, of `FILES.sha256` and of `RELEASE.json` |
| `BUILDINFO.json` | Python and zlib of the build machine and the registration tags its clone held (not part of the deterministic output) |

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
    --notes-file README.md bundles/*.tar.gz snapshot/* RELEASE.json FILES.sha256 SHA256SUMS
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
    everything = read_tree(commit, repo, everything=True)
    entries = [e for e in everything if not e["path"].startswith(EXCLUDE_PREFIX)]
    bad, gates = gate(entries)
    if bad:
        print("\n".join(bad))
        raise SystemExit(f"privacy check failed: {len(bad)} problems; nothing written")
    names = [e["path"] for e in entries]
    if len(set(names)) != len(names):
        raise SystemExit("duplicate paths in tree")

    for sub in ("bundles", "snapshot"):
        (out / sub).mkdir(parents=True, exist_ok=True)
        for p in list((out / sub).iterdir()):
            p.unlink()
    prefix = f"malha-{label}"
    source = {"repository": REPOSITORY, "commit": commit, "tree": tree, "commit_time": mtime}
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

    # The snapshot is planned over the whole tree so its manifest also names the
    # release/ files it leaves out; what it includes is a subset of the bundles.
    snap_prefix = f"{prefix}-{SNAPSHOT_PROFILE}"
    included, excluded = snapshot_plan(everything, SNAPSHOT_PROFILE)
    snap_manifest = snapshot_manifest(source, SNAPSHOT_PROFILE, included, excluded,
                                      gate(included)[1])
    snap_raw = snapshot_tar(included, snap_manifest, snap_prefix)
    snap_gz, snap_side = gz_bytes(snap_raw), manifest_bytes(snap_manifest)
    snap_archive = f"snapshot/{snap_prefix}.tar.gz"
    snap_manifest_path = f"snapshot/{snap_prefix}.manifest.json"
    (out / snap_archive).write_bytes(snap_gz)
    (out / snap_manifest_path).write_bytes(snap_side)
    snapshot = {
        "profile": SNAPSHOT_PROFILE, "archive": snap_archive, "archive_prefix": snap_prefix,
        "bytes": len(snap_gz), "sha256": sha256(snap_gz),
        "tar_bytes": len(snap_raw), "tar_sha256": sha256(snap_raw),
        "n_files": snap_manifest["included"]["files"],
        "n_symlinks": snap_manifest["included"]["symlinks"],
        "uncompressed_bytes": snap_manifest["included"]["bytes"],
        "manifest": {"path": snap_manifest_path, "member": MANIFEST_NAME,
                     "bytes": len(snap_side), "sha256": sha256(snap_side)},
        "excluded": snap_manifest["excluded"],
    }
    manifest = {
        "schema": SCHEMA,
        "label": label,
        "source": source,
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
        "gates": gates,
        "bundles": bundles,
        "snapshot": snapshot,
    }
    rel = (json.dumps(manifest, indent=1, sort_keys=True) + "\n").encode()
    (out / "RELEASE.json").write_bytes(rel)
    (out / "README.md").write_text(render_readme(manifest))
    sums = [(b["sha256"], b["archive"]) for b in bundles]
    sums += [(snapshot["sha256"], snap_archive), (sha256(snap_side), snap_manifest_path),
             (sha256(listing), "FILES.sha256"), (sha256(rel), "RELEASE.json")]
    (out / "SHA256SUMS").write_text("".join(f"{h}  {p}\n" for h, p in sums))
    (out / "BUILDINFO.json").write_text(json.dumps({
        "python": platform.python_version(), "zlib": zlib.ZLIB_RUNTIME_VERSION,
        "platform": platform.system().lower() + "-" + platform.machine(),
        "builder_sha256": {n: sha256((Path(__file__).parent / n).read_bytes())
                           for n in BUILDER_FILES},
        "tags_observed_in_build_clone": tags_observed(repo),
        "tags_observed_at_head": G.git("rev-parse", "HEAD", root=repo),
        "note": "This file describes the machine and clone that built the release. It is the "
                "only index file that is not a function of the source commit. The tag rows "
                "are release_gate.py's audit of the clone's checked-out revision, which may "
                "differ from the source commit.",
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
    snap = manifest["snapshot"]
    want = {b["archive"] for b in manifest["bundles"]} | {
        "FILES.sha256", "RELEASE.json", snap["archive"], snap["manifest"]["path"]}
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
    bad += verify_layout_snapshot(d, manifest, seen, links)
    if (d / "README.md").read_text() != render_readme(manifest):
        bad.append("README.md is not what RELEASE.json renders to")
    if index is not None:
        for name in INDEX_FILES[:3]:
            if not (index / name).is_file():
                bad.append(f"{index / name} is missing")
            elif (index / name).read_bytes() != (d / name).read_bytes():
                bad.append(f"{index / name} differs from the built {name}")
    return bad


def verify_layout_snapshot(d: Path, manifest: dict, files: dict[str, str],
                           links: dict[str, str]) -> list[str]:
    """The snapshot of a release directory against RELEASE.json and against the
    bundles: `files` and `links` are what the bundles were found to hold."""
    bad: list[str] = []
    snap = manifest["snapshot"]
    on_disk = {f"snapshot/{p.name}" for p in (d / "snapshot").iterdir()}
    if on_disk != {snap["archive"], snap["manifest"]["path"]}:
        bad.append("snapshot/ does not hold exactly the archive and manifest of RELEASE.json")
    arc, side = d / snap["archive"], d / snap["manifest"]["path"]
    if not (arc.is_file() and side.is_file()):
        return bad
    gz, sm_bytes = arc.read_bytes(), side.read_bytes()
    raw = gzip.decompress(gz)
    if (len(gz), sha256(gz)) != (snap["bytes"], snap["sha256"]):
        bad.append(f"{snap['archive']}: size or sha256 differs from RELEASE.json")
    if (len(raw), sha256(raw)) != (snap["tar_bytes"], snap["tar_sha256"]):
        bad.append(f"{snap['archive']}: tar stream differs from RELEASE.json")
    if gz[4:8] != b"\0\0\0\0" or gz[3] & 0x08:
        bad.append(f"{snap['archive']}: gzip header carries a timestamp or a name")
    if (len(sm_bytes), sha256(sm_bytes)) != (snap["manifest"]["bytes"], snap["manifest"]["sha256"]):
        bad.append(f"{snap['manifest']['path']}: size or sha256 differs from RELEASE.json")
    sm = json.loads(sm_bytes)
    bad += verify_snapshot(raw, sm, snap["archive_prefix"])
    src = manifest["source"]
    if (sm["commit"], sm["tree"], sm["commit_time"], sm["profile"]) != (
            src["commit"], src["tree"], src["commit_time"], snap["profile"]):
        bad.append("snapshot manifest names another commit or profile than RELEASE.json")
    if "tags_as_observed_at_export" in sm:
        bad.append("snapshot manifest carries a tag observation, which is not a function of "
                   "the commit")
    if (sm["included"]["files"], sm["included"]["symlinks"], sm["included"]["bytes"],
            sm["excluded"]) != (snap["n_files"], snap["n_symlinks"], snap["uncompressed_bytes"],
                                snap["excluded"]):
        bad.append("snapshot counts in RELEASE.json differ from the snapshot manifest")
    kept = {f["path"]: f["sha256"] for f in sm["files"]}
    kept_links = {s["path"]: s["target"] for s in sm["symlinks"]}
    if not (kept.items() <= files.items() and kept_links.items() <= links.items()):
        bad.append("snapshot holds a file that is not in a bundle with the same content")
    out_of_bundles = {e["path"] for e in sm["excluded_files"]
                      if e["path"].startswith(manifest["excluded_prefix"])}
    left = {e["path"] for e in sm["excluded_files"]} - out_of_bundles
    if (set(kept) | set(kept_links)) & left or \
            (set(kept) | set(kept_links) | left) != (set(files) | set(links)):
        bad.append("snapshot included + excluded files are not exactly the files of the bundles")
    for e in sm["excluded_files"]:
        if e["path"] in files and files[e["path"]] != e["sha256"]:
            bad.append(f"{e['path']}: excluded-file digest differs from the bundles")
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
        for bn in [*m["bundles"], m["snapshot"]]:
            print(f"  {bn['sha256']}  {bn['archive']}  {bn['n_files']} files  {human(bn['bytes'])}")
        return 0
    bad = verify(Path(a.dir), Path(a.index) if a.index else None)
    print("\n".join(bad) if bad else f"release in {a.dir} verifies")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
