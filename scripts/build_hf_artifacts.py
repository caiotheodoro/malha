"""Assemble the v2.2 Hugging Face dataset folder: files, manifest, checksums, upload plan.

The folder is a pure function of one git commit (files come from the git object
store, as in `scripts/build_release.py`, which this script calls for the
bundles). It is laid out as the root of the dataset repository it is meant for:

    README.md                 dataset card, rendered from MANIFEST.json
    VERSIONS.json             which version is current, which is stale, and where each lives
    MANIFEST.json             schema `malha-hf/1`: commit, every file with size, sha256, git blob
    SHA256SUMS                sha256 of every other file of the folder, `sha256sum -c` format
    v2.2/<repository path>    verbatim copies of selected tracked files (viewer-readable)
    v2.2/release/             the six deterministic bundles of the whole commit + their index

Determinism (D079). The folder holds no description of the machine or clone that
built it: `BUILDINFO.json`, which `build_release.py` writes beside the bundles,
is moved out to `<folder>.BUILDINFO.json` (and, with `--index`, copied into the
committed index). So every byte of the folder is a function of the source
commit and of the bytes gzip produces for the tar streams, and of nothing else:
not the Python version, the zlib version string, the checked-out revision or
the tags of the building clone. `MANIFEST.json` carries
`commit_invariant_sha256`, the digest of the manifest with every
compressor-dependent field removed; it is the one value to compare across
machines whose gzip output differs. `verify` refuses a folder that holds a
`BUILDINFO.json`.

Everything of v2.2 is under `v2.2/`. Nothing of v2.1 is in the folder and no
remote v2.1 path is written, moved or deleted by the upload: the upload plan
first tags the remote head as `v2.1`, then adds `v2.2/` and replaces the four
root index files. The card states that every other path of the remote
repository is v2.1 and stale.

    uv run python scripts/build_hf_artifacts.py build  [--ref HEAD] [--out dist/hf/malha-v2.2] [--index release/hf-v2.2]
    uv run python scripts/build_hf_artifacts.py verify [--dir dist/hf/malha-v2.2] [--index release/hf-v2.2]
    uv run python scripts/build_hf_artifacts.py upload [--dir ...] [--index ...] [--offline] [--check-cli] [--execute]
    uv run python scripts/build_hf_artifacts.py fresh  [--index release/hf-v2.2]
    uv run python scripts/build_hf_artifacts.py publish [--index release/hf-v2.2] [--dry-run]

`upload` is a dry run unless `--execute` is given, and `--execute` refuses to
run without Hugging Face credentials already present on the machine. The dry
run reads the public state of the remote repository (no token) and of the
source repository on GitHub (`git ls-remote`, no token) and writes
`UPLOAD_PLAN.md` and `REMOTE_STATE.json` with the exact commands. `--check-cli`
also runs every planned command through the pinned CLI against an endpoint
that cannot answer, which shows that the CLI accepts the arguments and nothing
more. A token is never read into this process, printed or written.

`publish` is the one command for a machine that holds credentials (D095): it
rebuilds the folder from the commit the committed index names, using that
commit's own scripts in a detached worktree, requires the result to equal the
committed index, reads both remotes, and then runs the plan and writes
`UPLOAD_RECEIPT.json`. Without credentials it stops after the dry run and
exits 3. A rerun after a half-finished upload continues: paths that are
already on the remote with identical content are not a blocker.

Three checks added by D129, each a refusal that was absent before. The remote
is listed twice (the repository info and the paged tree) and the two listings
must name the same files, with the head unchanged between the reads: a tree
cut short reads as a blocker, not as an empty remote. A tag `v2.1` that is
not at the remote head blocks the plan while nothing of this release is on the
remote: the head moved after the freeze. And no command of this file uploads from a
head that `scripts/release_ordering.py check` does not call closed:
`publish` and `upload --execute` on the command line both ask
`closure_problems` first, so `--allow-stale` rehearses and cannot upload.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_release as br
import release_gate as G

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "malha-hf/2"  # /2 (D079): no build metadata in the folder; commit_invariant_sha256
VERSION = "v2.2"
RELEASE_LABEL = "v2.2"
REPO_ID = "caiotheodoro/malha-benchmark"  # the dataset repository of DECISIONS D022
REPO_TYPE = "dataset"
STALE_TAG = "v2.1"
NEW_TAG = "v2.2-exploratory"
HF_CLI = "uvx --from huggingface_hub==2.5.0 hf"  # the CLI version whose syntax was checked
ROOT_FILES = ("README.md", "VERSIONS.json", "MANIFEST.json", "SHA256SUMS")
INDEX_FILES = ROOT_FILES  # committed under release/hf-v2.2/; the data stays in dist/
BUILDINFO = "BUILDINFO.json"   # build machine and clone; never inside the folder (D079)
# Files under v2.2/release/ whose bytes follow from gzip's output, by name: the
# archives and the three index files that quote an archive's size or digest.
# Every other file of the folder is a function of the commit alone.
COMPRESSOR_DEPENDENT_INDEX = ("RELEASE.json", "README.md", "SHA256SUMS")
COMPRESSOR_DEPENDENT_ROOT = ("README.md", "MANIFEST.json", "SHA256SUMS")  # VERSIONS.json is not
RECEIPT = "UPLOAD_RECEIPT.json"
ROUNDTRIP = "../hf-roundtrip"  # beside the built folder, never inside it
INDEX_ONLY_PREFIX = "release/"  # a commit that changes only this is an index commit
# The paper preflight (D085) quotes the commit of each index, so it can only be written
# after them; with release/ these are the paths that may differ from an index's commit.
PREFLIGHT_REPORT = "paper/arxiv/PREFLIGHT.json"
INDEX_DERIVED_FILES = (PREFLIGHT_REPORT, "docs/PAPER_PREFLIGHT.md")
GITHUB_URL = "https://github.com/caiotheodoro/malha.git"
DEAD_ENDPOINT = "http://127.0.0.1:9"  # discard port; the CLI syntax check must not reach a hub

# Loose (viewer-readable) copies. Everything else of the commit is in v2.2/release/bundles.
LOOSE_PREFIX = "results/v22/"
LOOSE_SKIP = ("results/v22/floor_shards/", "results/v22/vlm_ocr_shards/",
              "results/v22/glm_agent_shards/", "results/v22/frontier_shards/",
              # rows measured after the freeze (D081): in the bundles, never a loose copy (D087)
              "results/v22/missing_cells/measured/")
LOOSE_EXACT = (
    "LICENSE", "CITATION.cff", "taxonomy.json", "CONTRACTS.md", "PRE-REGISTRATION-V3.md",
    "docs/DECISIONS.md", "docs/REPRODUCTION.md", "docs/PROVENANCE.md", "docs/V22_GENERATOR.md",
    "docs/V22_RUNNER.md", "docs/V22_MISSING_CELLS.md", "docs/FP_AUDIT.md",
)
CONFIGS = (  # dataset-viewer configs: name, repository path
    ("episodes_v22", "results/v22/episodes_v22.jsonl"),
    ("episodes_frontier", "results/v22/episodes_frontier.jsonl"),
)
SUMMARY = "results/v22/SUMMARY.md"
# What the card says about loading the configs is copied from this file of the commit
# (scripts/hf_viewer_loadability.py). A commit without it, or with a receipt that has no
# `card` section, gets the card as it was before: no block, no manifest entry.
VIEWER_RECEIPT = "results/release/hf_viewer_loadability.json"
SUMMARY_SECTIONS = ("Guards",)  # copied into the card after the summary's opening table


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def git_blob(b: bytes) -> str:
    """The git blob id of the bytes, which is what the hub lists for a file it stores in git."""
    return hashlib.sha1(b"blob %d\0" % len(b) + b).hexdigest()


def dumps(obj) -> bytes:
    return (json.dumps(obj, indent=1, sort_keys=True) + "\n").encode()


def compressor_dependent(path: str) -> bool:
    """Whether a folder path's bytes depend on the gzip implementation."""
    rel = f"{VERSION}/release/"
    return path in COMPRESSOR_DEPENDENT_ROOT or (
        path.startswith(rel) and (path.endswith(".tar.gz")
                                  or path[len(rel):] in COMPRESSOR_DEPENDENT_INDEX))


def commit_invariant(m: dict) -> dict:
    """The manifest without the fields that follow from gzip's output bytes.

    What is left is a function of the source commit alone: source, target,
    configs, summary, every loose file, the gates, the bundle partition with
    its uncompressed tar digests, and the size and digest of every release file
    that does not quote an archive. Two builds of one commit agree on this view
    on any machine; they agree on the whole manifest when gzip also agrees."""
    v = json.loads(json.dumps(m))
    v.pop("commit_invariant_sha256", None)
    rel = v["release"]
    for k in ("archive_bytes", "release_json_sha256"):
        rel.pop(k)
    rel["bundles"] = [{k: b[k] for k in b if k not in ("bytes", "sha256")} for b in rel["bundles"]]
    rel["files"] = [{"path": f["path"]} if compressor_dependent(f["path"]) else f
                    for f in rel["files"]]
    v["totals"].pop("bytes")
    return v


def commit_invariant_sha256(m: dict) -> str:
    return sha256(dumps(commit_invariant(m)))


def is_loose(path: str) -> bool:
    return path in LOOSE_EXACT or (path.startswith(LOOSE_PREFIX)
                                   and not path.startswith(LOOSE_SKIP))


def summary_excerpt(text: str) -> str:
    """The generated summary's opening (title, convention, registered table) and
    the named sections, byte for byte. No number is typed here."""
    head, *sections = text.split("\n## ")
    by_title = {s.split("\n", 1)[0].strip(): s for s in sections}
    missing = [t for t in SUMMARY_SECTIONS if t not in by_title]
    if missing or "| H |" not in head:
        raise SystemExit(f"{SUMMARY}: expected an opening table and sections {SUMMARY_SECTIONS}")
    body = head.split("\n", 1)[1].strip("\n")  # drop the '# title' line
    return "\n\n".join([body] + ["### " + by_title[t].strip("\n") for t in SUMMARY_SECTIONS]) + "\n"


def gate(files: list[tuple[str, bytes]], repo: Path) -> dict:
    allow = G.load_allowlist(repo)
    out = {}
    for name, scanner in (("key_shape", G.scan_keys), ("privacy", G.scan_privacy)):
        bad, accepted, n = G.run_scan(files, scanner, allow)
        for f in bad:
            print(f"FOUND {f['path']}:{f['line']} rule={f['rule']} sha256_12={f['sha256_12']}")
        out[name] = {"files_scanned": n, "findings": len(bad), "allowlisted": len(accepted)}
    return out


def render_versions(m: dict) -> dict:
    src = m["source"]
    return {
        "schema": "malha-hf-versions/1",
        "repository": {"id": m["target"]["repo_id"], "type": m["target"]["repo_type"]},
        "current": VERSION,
        "versions": [
            {"version": VERSION, "state": "current", "evidence_status": "exploratory",
             "path": f"{VERSION}/", "tag_after_upload": NEW_TAG,
             "source_commit": src["commit"], "manifest": "MANIFEST.json"},
            {"version": "v2.1", "state": "stale", "evidence_status": "superseded, historical",
             "path": f"every path of the repository outside {VERSION}/ and the root index files "
                     f"({', '.join(ROOT_FILES)})",
             "tag": STALE_TAG,
             "note": "not rebuilt, not re-verified and not modified by this release; its own "
                     f"card is the README.md at tag {STALE_TAG}"},
        ],
    }


def viewer_loadability(receipt: bytes | None, configs: list) -> dict | None:
    """The manifest entry `viewer_loadability`: the `card` section of the loadability
    receipt of the commit, with the receipt's digest. No value is typed here.

    None when the commit has no receipt or the receipt has no `card` section. Refuses a
    receipt that measured other bytes than the config files being built: the card would
    then state a measurement of files it does not offer."""
    if receipt is None:
        return None
    r = json.loads(receipt)
    card = (r.get("verdict") or {}).get("card")
    if not isinstance(card, dict):
        return None
    measured = {c["name"]: c["sha256"] for c in (r.get("inputs") or {}).get("configs", [])}
    built = {c["name"]: c["sha256"] for c in configs}
    if measured != built:
        raise SystemExit(f"{VIEWER_RECEIPT} measured other config files than the ones of this "
                         "commit; run `make hf-viewer-loadability` and commit the receipt first")
    return {"receipt": VIEWER_RECEIPT, "receipt_sha256": sha256(receipt), **card}


def render_loadability(m: dict) -> str:
    """The block under the card's `load_dataset` line. Empty unless the manifest holds a
    `viewer_loadability` entry that needs a statement. Every version, config and path in
    it is read from that entry."""
    e = m.get("viewer_loadability")
    if not e or not e.get("statement_needed"):
        return ""
    tgt, cfg = m["target"], m["configs"][0]

    def ticks(xs):
        return ", ".join(f"`{x}`" for x in xs)

    L = ["### Which `datasets` version the line needs", ""]
    if e.get("datasets_min"):
        L.append(f"The line above needs `datasets>={e['datasets_min']}`.")
    else:
        L.append("No single lowest `datasets` version could be named from the loads that were "
                 "measured; read the rows line by line as shown below.")
    for c in e["configs_failing"]:
        L.append(f"`{c['name']}` did not load with {', '.join(c['versions_failing'])}; it loaded "
                 f"with {', '.join(c['versions_loading']) or 'none of the versions tried'}.")
    if e["configs_loading_under_every_version"]:
        L.append(f"{ticks(e['configs_loading_under_every_version'])} loaded with every version "
                 f"tried ({', '.join(e['datasets_measured'])}).")
    for t in e["type_conflicts"]:
        L.append(f"In `{t['config']}` the path `{t['path']}` holds more than one JSON type "
                 f"({', '.join(t['types'])}), and one column type cannot hold both.")
    if e["configs_whose_rows_differ_in_keys"]:
        L.append(f"The rows of {ticks(e['configs_whose_rows_differ_in_keys'])} do not all carry "
                 "the same keys.")
    if e["loaded_differently"]:
        L.append("Where a config loads, some values come back in another type or form than the "
                 "file holds: "
                 + "; ".join(f"`{d['path']}` of `{d['config']}` ({d['kind']})"
                             for d in e["loaded_differently"]) + ".")
    L += ["",
          ("These are loads of a local copy of the config files with this page's front matter, "
           f"made before upload with the hub switched off: `{e['receipt']}` of the source commit "
           f"(sha256 `{e['receipt_sha256']}`), which is inside the bundles. The dataset viewer of "
           "the hub was not observed, and a later `datasets` release was not tried."),
          "",
          ("With any version, the rows as the file stores them (the download was not run before "
           "upload; the second line is how every row was read for that file):"),
          "",
          "```python",
          "import json",
          "from huggingface_hub import hf_hub_download",
          (f'path = hf_hub_download("{tgt["repo_id"]}", "{cfg["path"]}", '
           f'repo_type="{tgt["repo_type"]}", revision="{tgt["new_tag"]}")'),
          'rows = [json.loads(line) for line in open(path, encoding="utf-8")]',
          "```", ""]
    return "\n".join(L) + "\n"


def render_readme(m: dict) -> str:
    src, tgt, rel = m["source"], m["target"], m["release"]
    cfg_yaml = "".join(
        f"- config_name: {c['name']}\n  data_files:\n  - split: train\n    path: {c['path']}\n"
        + ("  default: true\n" if i == 0 else "") for i, c in enumerate(m["configs"]))
    cfg_rows = "\n".join(f"| `{c['name']}` | `{c['path']}` | {c['rows']:,} | `{c['sha256']}` |"
                         for c in m["configs"])
    bundle_rows = "\n".join(
        f"| `{VERSION}/release/{b['archive']}` | {b['n_files']} | {b['bytes']:,} | `{b['sha256']}` | "
        f"{b['description']} |" for b in rel["bundles"])
    skipped = "\n".join(f"| `{s['prefix']}` | {s['n_files']} | {s['bytes']:,} | `{s['bundle']}` |"
                        for s in m["loose"]["not_copied"])
    loose, g = m["loose"], m["gates"]
    load_note = render_loadability(m)
    return f"""---
license: apache-2.0
language:
- pt
- en
pretty_name: malha v2.2 (exploratory)
tags:
- synthetic
- accounting
- audit
- agents
- benchmark
- sped
- negative-result
configs:
{cfg_yaml}---

# malha — v2.2 artifacts (exploratory)

Generated by `scripts/build_hf_artifacts.py` from one git commit; do not edit by
hand. Every number on this page is read from `MANIFEST.json` or copied by the
script from a generated file of that commit.

| | |
|---|---|
| source repository | {src['repository']} |
| source commit | `{src['commit']}` |
| source tree | `{src['tree']}` |
| committer time (UTC epoch) | {src['commit_time']} |
| loose files under `{VERSION}/` | {loose['n_files']} ({loose['bytes']:,} bytes) |
| bundles under `{VERSION}/release/bundles/` | {len(rel['bundles'])} ({rel['archive_bytes']:,} bytes; {rel['n_files']} files + {rel['n_symlinks']} symlinks of the commit) |
| files in this folder | {m['totals']['n_files']} ({m['totals']['bytes']:,} bytes) |
| commit-invariant digest | `{m['commit_invariant_sha256']}` |

## Versions in this repository

| version | state | where | evidence status |
|---|---|---|---|
| **v2.2** | current | `{VERSION}/` (tag `{NEW_TAG}` once uploaded) | exploratory |
| v2.1 | **stale** | every path outside `{VERSION}/` and the root index files (tag `{STALE_TAG}`) | superseded, historical |

The v2.1 files of the earlier revisions are left in place so that links to them
keep working. They
were not rebuilt, re-verified or changed by this release, and their card is the
`README.md` at tag `{STALE_TAG}`, not this page. Do not quote a v2.1 number as a
v2.2 result. The viewer configs of this page read v2.2 files only.
`VERSIONS.json` says the same in machine-readable form.

## Status of v2.2

No v2.2 result is confirmatory. The text below is copied from
`{VERSION}/{SUMMARY}` (sha256 `{m['summary']['sha256']}`), which the repository
generates from its registered analysis; read that file, `{VERSION}/docs/DECISIONS.md`
and `{VERSION}/PRE-REGISTRATION-V3.md` before quoting anything. Negative and
unresolved results are in the files, not filtered out.

{m['summary']['excerpt']}
## Viewer configs

| config | file | rows | sha256 |
|---|---|---|---|
{cfg_rows}

```python
from datasets import load_dataset
ds = load_dataset("{tgt['repo_id']}", "{m['configs'][0]['name']}", revision="{NEW_TAG}")
```

{load_note}## Layout

`{VERSION}/<path>` is a verbatim copy of `<path>` of the source commit: all of
`{LOOSE_PREFIX}` except the shard directories listed below, plus the frozen
contract, the taxonomy, the v3 pre-registration, the decision log and the
reproduction notes. `MANIFEST.json` lists each copy with its size, sha256 and
git blob id.

Not copied loose, but inside a bundle:

| repository prefix | files | bytes | bundle |
|---|---|---|---|
{skipped}

Symlinks are never copied loose ({len(loose['symlinks_not_copied'])} under the loose rule in this commit); the
bundles keep them as symlinks.

`{VERSION}/release/` holds the whole commit as deterministic archives, built by
`scripts/build_release.py` (index: `{VERSION}/release/RELEASE.json`,
`FILES.sha256`, `SHA256SUMS`, `README.md`):

| archive | files | bytes | sha256 | contents |
|---|---|---|---|---|
{bundle_rows}

Not in this folder, because they are not tracked in git: the generated world
pools, agent trajectories, Tesseract caches and model weights. The clean worlds
regenerate from the code in the `source` bundle; `{VERSION}/docs/REPRODUCTION.md`
says how and what was checked.

## Verify

```bash
sha256sum -c --quiet SHA256SUMS                       # every file of this folder
(cd {VERSION}/release && sha256sum -c --quiet SHA256SUMS) # the archives and their index
```

From a checkout of the repository at the source commit:

```bash
uv run python scripts/build_hf_artifacts.py verify --dir <this directory>
uv run python scripts/build_hf_artifacts.py build --ref {src['commit']} --out /tmp/hf-rebuild
diff /tmp/hf-rebuild/MANIFEST.json <this directory>/MANIFEST.json
```

`verify` also checks that each loose copy has the digest the bundles carry for
the same path.

This folder is a function of the source commit and of the bytes gzip writes for
the archives, and of nothing else; it holds no description of the machine or
clone that built it (`{VERSION}/release/README.md` lists a `{BUILDINFO}`, which
is kept out of this folder). A rebuild on a machine whose gzip output differs
has other `.tar.gz` bytes, and with them other sizes and digests in
`{VERSION}/release/RELEASE.json`, `README.md` and `SHA256SUMS`, in the byte
totals above and in the root index files. The `tar_sha256` values, every other
file, and the commit-invariant digest above (`commit_invariant_sha256` in
`MANIFEST.json`: the manifest with the gzip-dependent fields removed) are the
same on every machine.

## Checks run at build time

Key-shape gate: {g['key_shape']['files_scanned']} files, {g['key_shape']['findings']} findings, {g['key_shape']['allowlisted']} allowlisted.
Privacy gate: {g['privacy']['files_scanned']} files, {g['privacy']['findings']} findings, {g['privacy']['allowlisted']} allowlisted.
The bundle build refuses `.env` files, weights, provider workspace ids, machine
paths and credential-shaped strings ({rel['privacy_files_scanned']} files scanned, {rel['privacy_problems']} problems).

## License

Code and synthetic data: Apache-2.0 (`{VERSION}/LICENSE`). All company identities
are synthetic.
"""


def build(ref: str, out: Path, repo: Path = ROOT, repo_id: str = REPO_ID) -> dict:
    commit = br.git("rev-parse", "--verify", f"{ref}^{{commit}}", repo=repo).decode().strip()
    entries = br.read_tree(commit, repo)
    by_path = {e["path"]: e for e in entries}
    need = [p for p in (SUMMARY, *(c[1] for c in CONFIGS)) if p not in by_path]
    if need:
        raise SystemExit(f"commit {commit[:12]} lacks {need}")
    links = [e["path"] for e in entries if is_loose(e["path"]) and e["mode"] == "120000"]
    loose = [e for e in entries if is_loose(e["path"]) and e["mode"] != "120000"]
    gates = gate([(e["path"], e["data"]) for e in loose], repo)
    if gates["key_shape"]["findings"] or gates["privacy"]["findings"]:
        raise SystemExit("release gate failed on the loose files; nothing written")

    tmp = out.with_name(out.name + ".building")
    if tmp.exists():
        shutil.rmtree(tmp)
    base = tmp / VERSION
    rel = br.build(commit, base / "release", RELEASE_LABEL, repo=repo)  # privacy-checks the tree
    bad = br.verify(base / "release")
    if bad:
        raise SystemExit("bundles do not verify:\n" + "\n".join(bad))
    # The machine and clone description leaves the folder before anything is
    # counted or hashed (D079); it is written beside the folder at the end.
    buildinfo = (base / "release" / BUILDINFO).read_bytes()
    (base / "release" / BUILDINFO).unlink()
    for e in loose:
        p = base / e["path"]
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(e["data"])

    files = [{"path": f"{VERSION}/{e['path']}", "source_path": e["path"], "git_blob": e["oid"],
              "bytes": len(e["data"]), "sha256": sha256(e["data"])} for e in loose]
    not_copied = []
    for prefix in LOOSE_SKIP:
        members = [e for e in entries if e["path"].startswith(prefix) and e["mode"] != "120000"]
        not_copied.append({"prefix": prefix, "n_files": len(members),
                           "bytes": sum(len(e["data"]) for e in members),
                           "bundle": br.bundle_of(prefix)})
    configs = []
    for name, path in CONFIGS:
        data = by_path[path]["data"]
        rows = [json.loads(ln) for ln in data.decode().splitlines() if ln.strip()]
        if not rows or not all(isinstance(r, dict) for r in rows):
            raise SystemExit(f"{path}: not a JSONL file of objects")
        configs.append({"name": name, "path": f"{VERSION}/{path}", "rows": len(rows),
                        "bytes": len(data), "sha256": sha256(data)})
    release_files = sorted(p.relative_to(tmp).as_posix() for p in (base / "release").rglob("*")
                           if p.is_file())
    summary = by_path[SUMMARY]["data"]
    manifest = {
        "schema": SCHEMA, "version": VERSION, "evidence_status": "exploratory",
        "source": rel["source"],
        "target": {"repo_id": repo_id, "repo_type": REPO_TYPE, "path_in_repo": ".",
                   "stale_tag": STALE_TAG, "new_tag": NEW_TAG},
        "configs": configs,
        "summary": {"path": f"{VERSION}/{SUMMARY}", "sha256": sha256(summary),
                    "excerpt": summary_excerpt(summary.decode())},
        "loose": {"n_files": len(files), "bytes": sum(f["bytes"] for f in files),
                  "rule": {"prefix": LOOSE_PREFIX, "skip": list(LOOSE_SKIP),
                           "exact": list(LOOSE_EXACT)},
                  "not_copied": not_copied, "symlinks_not_copied": links, "files": files},
        "release": {
            "path": f"{VERSION}/release/", "label": rel["label"],
            "release_json_sha256": sha256((base / "release/RELEASE.json").read_bytes()),
            "files_listing_sha256": rel["files_listing"]["sha256"],
            "n_files": rel["totals"]["n_files"], "n_symlinks": rel["totals"]["n_symlinks"],
            "archive_bytes": rel["totals"]["archive_bytes"],
            "privacy_files_scanned": rel["gates"]["builtin"]["files_scanned"],
            "privacy_problems": rel["gates"]["builtin"]["problems"],
            "bundles": [{k: b[k] for k in ("name", "archive", "description", "n_files", "bytes",
                                           "sha256", "tar_sha256")} for b in rel["bundles"]],
            "files": [{"path": p, "bytes": (tmp / p).stat().st_size,
                       "sha256": sha256((tmp / p).read_bytes())} for p in release_files],
        },
        "gates": gates,
        "stale": {"version": "v2.1", "tag": STALE_TAG, "in_this_folder": False,
                  "remote_paths_written": list(ROOT_FILES)},
        "determinism": {
            "function_of": ["source.commit", "gzip output bytes of the tar streams"],
            "build_metadata_in_this_folder": False,
            "compressor_dependent_files": sorted(
                p for p in (*release_files, *ROOT_FILES) if compressor_dependent(p)),
            "compressor_dependent_manifest_fields": [
                "release.archive_bytes", "release.release_json_sha256",
                "release.bundles[].bytes", "release.bundles[].sha256",
                "release.files[].bytes and .sha256 of the release files listed above",
                "totals.bytes"],
        },
    }
    receipt = by_path.get(VIEWER_RECEIPT)
    entry = viewer_loadability(receipt["data"] if receipt else None, configs)
    if entry is not None:  # absent in a commit without the receipt: the card is then as before
        manifest["viewer_loadability"] = entry
    manifest["totals"] = {
        "n_files": len(files) + len(release_files) + len(ROOT_FILES),
        "bytes": manifest["loose"]["bytes"] + sum(f["bytes"] for f in manifest["release"]["files"]),
        "bytes_note": "loose files and release files; the four root index files are not counted",
    }
    manifest["commit_invariant_sha256"] = commit_invariant_sha256(manifest)
    (tmp / "MANIFEST.json").write_bytes(dumps(manifest))
    (tmp / "VERSIONS.json").write_bytes(dumps(render_versions(manifest)))
    (tmp / "README.md").write_text(render_readme(manifest))
    generated = [(n, (tmp / n).read_bytes()) for n in ROOT_FILES[:3]]
    g2 = gate(generated, repo)
    if g2["key_shape"]["findings"] or g2["privacy"]["findings"]:
        raise SystemExit("release gate failed on the generated index files")
    paths = sorted((p.relative_to(tmp).as_posix() for p in tmp.rglob("*") if p.is_file()),
                   key=str.encode)
    (tmp / "SHA256SUMS").write_text(
        "".join(f"{sha256((tmp / p).read_bytes())}  {p}\n" for p in paths))
    if out.exists():
        shutil.rmtree(out)
    tmp.rename(out)
    buildinfo_path(out).write_bytes(buildinfo)
    return manifest


def buildinfo_path(out: Path) -> Path:
    """Where the build machine and clone are described: beside the folder, never in it."""
    return out.with_name(out.name + "." + BUILDINFO)


def verify(d: Path, index: Path | None = None) -> list[str]:
    """Problems found in a built folder; an empty list means it holds."""
    bad: list[str] = []
    m = json.loads((d / "MANIFEST.json").read_text())
    if m.get("schema") != SCHEMA:
        return [f"MANIFEST.json schema is {m.get('schema')!r}, expected {SCHEMA!r}"]
    on_disk = {p.relative_to(d).as_posix() for p in d.rglob("*") if p.is_file()}
    if any(p.is_symlink() for p in d.rglob("*")):
        bad.append("the folder holds a symlink")
    sums = dict(reversed(ln.split("  ", 1)) for ln in (d / "SHA256SUMS").read_text().splitlines())
    if set(sums) != on_disk - {"SHA256SUMS"}:
        bad.append(f"SHA256SUMS and the folder differ on {sorted(set(sums) ^ (on_disk - {'SHA256SUMS'}))[:5]}")
    for p, h in sums.items():
        if (d / p).is_file() and sha256((d / p).read_bytes()) != h:
            bad.append(f"{p}: sha256 differs from SHA256SUMS")
    listed = {f["path"]: f for f in m["loose"]["files"] + m["release"]["files"]}
    if set(listed) | set(ROOT_FILES) != on_disk:
        bad.append(f"MANIFEST.json and the folder differ on "
                   f"{sorted((set(listed) | set(ROOT_FILES)) ^ on_disk)[:5]}")
    for p, f in listed.items():
        if (d / p).is_file() and (f["bytes"], f["sha256"]) != (
                (d / p).stat().st_size, sha256((d / p).read_bytes())):
            bad.append(f"{p}: size or sha256 differs from MANIFEST.json")
    meta = sorted(p for p in on_disk if p.rsplit("/", 1)[-1] == BUILDINFO)
    if meta or any(f["path"].rsplit("/", 1)[-1] == BUILDINFO for f in listed.values()):
        bad.append(f"build metadata inside the folder, which must be a function of the commit: "
                   f"{meta or [BUILDINFO]}")
    if m.get("commit_invariant_sha256") != commit_invariant_sha256(m):
        bad.append("commit_invariant_sha256 is not the digest of MANIFEST.json's commit-invariant view")
    want_dep = sorted(p for p in (*(f["path"] for f in m["release"]["files"]), *ROOT_FILES)
                      if compressor_dependent(p))
    if m.get("determinism", {}).get("compressor_dependent_files") != want_dep:
        bad.append("determinism.compressor_dependent_files is not what the naming rule gives")
    if m["totals"]["bytes"] != sum(f["bytes"] for f in listed.values()) or \
            m["totals"]["n_files"] != len(listed) + len(ROOT_FILES):
        bad.append("totals are not the sum of the listed files")
    outside = sorted(p for p in on_disk if p not in ROOT_FILES and not p.startswith(VERSION + "/"))
    if outside:
        bad.append(f"paths outside {VERSION}/: {outside[:5]}")
    for f in m["loose"]["files"]:
        if f["path"] != f"{VERSION}/{f['source_path']}" or not is_loose(f["source_path"]):
            bad.append(f"{f['path']}: not a loose copy the rule allows")

    rel_dir = d / VERSION / "release"
    if not (rel_dir / "RELEASE.json").is_file():
        return bad + ["v2.2/release/RELEASE.json is missing"]
    bad += [f"release: {p}" for p in br.verify(rel_dir)]
    rel = json.loads((rel_dir / "RELEASE.json").read_text())
    if rel["source"] != m["source"] or \
            sha256((rel_dir / "RELEASE.json").read_bytes()) != m["release"]["release_json_sha256"]:
        bad.append("MANIFEST.json and v2.2/release/RELEASE.json name different builds")
    in_bundles = dict(reversed(ln.split("  ", 1))
                      for ln in (rel_dir / "FILES.sha256").read_text().splitlines())
    for f in m["loose"]["files"]:
        on = d / f["path"]
        if on.is_file() and in_bundles.get(f["source_path"]) != sha256(on.read_bytes()):
            bad.append(f"{f['path']}: differs from the copy in the bundles")
    for c in m["configs"]:
        p = d / c["path"]
        if not p.is_file():
            bad.append(f"{c['path']}: config file missing")
            continue
        data = p.read_bytes()
        try:
            n = sum(isinstance(json.loads(ln), dict) for ln in data.decode().splitlines()
                    if ln.strip())
        except ValueError:
            n = -1
        if (n, sha256(data)) != (c["rows"], c["sha256"]):
            bad.append(f"{c['path']}: rows or sha256 differ from MANIFEST.json")
    sp = d / m["summary"]["path"]
    if not sp.is_file() or sha256(sp.read_bytes()) != m["summary"]["sha256"] or \
            summary_excerpt(sp.read_text()) != m["summary"]["excerpt"]:
        bad.append("the status excerpt is not what the copied SUMMARY.md gives")
    if (d / "README.md").read_text() != render_readme(m):
        bad.append("README.md is not what MANIFEST.json renders to")
    if (d / "VERSIONS.json").read_bytes() != dumps(render_versions(m)):
        bad.append("VERSIONS.json is not what MANIFEST.json renders to")
    if index is not None:
        differs = False
        for name in INDEX_FILES:
            if not (index / name).is_file():
                bad.append(f"{index / name} is missing")
            elif (index / name).read_bytes() != (d / name).read_bytes():
                bad.append(f"{index / name} differs from the built {name}")
                differs = True
        if differs:  # still a failure; say which kind, so a gzip difference is not read as drift
            try:
                theirs = json.loads((index / "MANIFEST.json").read_text())
                same = commit_invariant_sha256(theirs) == commit_invariant_sha256(m) \
                    == theirs.get("commit_invariant_sha256")
            except (OSError, ValueError, KeyError, TypeError):
                same = False
            bad.append("the index and the folder agree on the commit-invariant view and differ only "
                       "in gzip-dependent bytes (another gzip implementation built one of them)"
                       if same else
                       "the index and the folder differ in commit-determined content")
    return bad


# ------------------------------------------------------------------ upload plan
def credentials_present(env=os.environ) -> dict:
    """Whether a token is available, and from where. The token itself is never read."""
    home = Path(env.get("HF_HOME") or Path.home() / ".cache" / "huggingface")
    token_file = Path(env.get("HF_TOKEN_PATH") or home / "token")
    sources = [n for n in ("HF_TOKEN", "HUGGING_FACE_HUB_TOKEN") if env.get(n)]
    if token_file.is_file() and token_file.stat().st_size:
        sources.append("token file")
    return {"present": bool(sources), "sources": sources}


def _get(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "malha-build-hf-artifacts"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read()), r.headers.get("Link", "")


def remote_state(repo_id: str, repo_type: str = REPO_TYPE) -> dict:
    """Public, unauthenticated read of the target repository as it is now."""
    api = f"https://huggingface.co/api/{repo_type}s/{repo_id}"
    try:
        info, _ = _get(api)
    except urllib.error.HTTPError as e:
        return {"observed": True, "exists": False, "http_status": e.code}
    refs, _ = _get(api + "/refs")
    paths: dict[str, int] = {}
    ours: dict[str, dict] = {}
    url = api + f"/tree/{info['sha']}?recursive=true"
    while url:
        page, link = _get(url)
        paths.update({x["path"]: x.get("size", 0) for x in page if x["type"] == "file"})
        ours.update({x["path"]: ({"sha256": x["lfs"]["oid"]} if x.get("lfs") else
                                 {"git_blob": x["oid"]})
                     for x in page if x["type"] == "file"
                     and (x["path"] in ROOT_FILES or x["path"].startswith(VERSION + "/"))})
        url = next((part.split(";")[0].strip(" <>") for part in link.split(",")
                    if 'rel="next"' in part), None)
    top: dict[str, int] = {}
    for p in paths:
        top[p.split("/")[0]] = top.get(p.split("/")[0], 0) + 1
    # D129: a second listing and a second reading of the head, from other requests. The
    # paged tree is complete only if it names the files the repository info names, and
    # the observation is of one state only if the head did not move between the reads.
    sib = info.get("siblings")
    names = {x.get("rfilename") for x in sib} if isinstance(sib, list) else None
    main = next((b.get("targetCommit") for b in refs.get("branches", [])
                 if b.get("name") == "main"), None)
    check = {"tree_files": len(paths), "info_files": None if names is None else len(names),
             "same_files": names is not None and names == set(paths),
             "head_at_info": info["sha"], "head_at_refs": main,
             "head_unchanged": main == info["sha"]}
    return {"observed": True, "exists": True, "repo_id": repo_id, "repo_type": repo_type,
            "listing_check": check,
            "sha": info["sha"], "last_modified": info.get("lastModified"),
            "private": info.get("private"), "tags": sorted(t["name"] for t in refs.get("tags", [])),
            "tag_targets": {t["name"]: t.get("targetCommit") for t in refs.get("tags", [])},
            "release_entries": dict(sorted(ours.items())),
            "n_files": len(paths), "top_level": dict(sorted(top.items())), "paths": sorted(paths)}


def github_state(commit: str, repo: Path = ROOT, url: str = GITHUB_URL) -> dict:
    """Is the source commit on the public source repository? `git ls-remote`, no token.
    Reachability is decided with the objects of this clone, so a remote tip this clone
    does not hold counts as unknown, not as absent."""
    r = subprocess.run(["git", "ls-remote", url], cwd=repo, capture_output=True, text=True,
                       check=False, timeout=120,
                       env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    if r.returncode != 0:
        return {"observed": False, "url": url}
    refs = dict(reversed(ln.split("\t", 1)) for ln in r.stdout.splitlines() if "\t" in ln)
    reach, unknown = [], []
    for name, sha in sorted(refs.items()):
        if not name.startswith(("refs/heads/", "refs/tags/")) or name.endswith("^{}"):
            continue
        a = subprocess.run(["git", "merge-base", "--is-ancestor", commit, sha], cwd=repo,
                           capture_output=True, check=False).returncode
        (reach if a == 0 else unknown if a not in (0, 1) else []).append(name)
    return {"observed": True, "url": url, "source_commit": commit,
            "n_branches": sum(n.startswith("refs/heads/") for n in refs),
            "tags": sorted(n[len("refs/tags/"):] for n in refs
                           if n.startswith("refs/tags/") and not n.endswith("^{}")),
            "source_commit_reachable_from": reach, "refs_not_in_this_clone": unknown}


def check_cli(steps: list[dict], cli: str | None = None) -> dict:
    """Run each planned command through the CLI with no token, an empty home and an
    endpoint nothing listens on. A usage error (exit 2) means the CLI rejects the
    arguments; any other outcome means they were parsed. Nothing can be written."""
    import tempfile
    cli = cli or HF_CLI
    out = []
    with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as cwd:
        env = {k: v for k, v in os.environ.items()
               if not k.startswith(("HF_", "HUGGING_FACE_", "HUGGINGFACE_"))}
        env.update(HF_HOME=home, HF_ENDPOINT=DEAD_ENDPOINT, HF_HUB_DISABLE_TELEMETRY="1",
                   HF_HUB_DISABLE_PROGRESS_BARS="1", NO_COLOR="1")
        (Path(cwd) / "probe.txt").write_text("syntax probe\n")
        v = subprocess.run(f"{cli} version", shell=True, cwd=cwd, env=env, capture_output=True,
                           text=True, check=False, timeout=600)
        for s in steps:
            one = next(c for c in s["command"].split(" && ") if c.startswith(cli))
            r = subprocess.run(one, shell=True, cwd=cwd, env=env, capture_output=True, text=True,
                               check=False, timeout=600)
            out.append({"command": one, "exit": r.returncode,
                        "arguments_accepted": r.returncode != 2 and "Usage:" not in r.stderr})
    return {"checked": True, "cli": cli, "endpoint": DEAD_ENDPOINT,
            "cli_version": v.stdout.strip() if v.returncode == 0 else None,
            "all_accepted": v.returncode == 0 and all(c["arguments_accepted"] for c in out),
            "commands": out,
            "note": "shows that the CLI parses each command; no hub was contacted, so it does "
                    "not show that the hub accepts it"}


def same_on_remote(d: Path, path: str, entry: dict | None) -> bool:
    """Does the remote hold exactly the local bytes at this path?"""
    if not entry:
        return False
    data = (d / path).read_bytes()
    return entry.get("sha256") == sha256(data) if "sha256" in entry else \
        entry.get("git_blob") == git_blob(data)


def plan(d: Path, remote: dict | None, creds: dict, github: dict | None = None,
         cli: dict | None = None) -> dict:
    m = json.loads((d / "MANIFEST.json").read_text())
    tgt, commit = m["target"], m["source"]["commit"]
    ours = {p.relative_to(d).as_posix() for p in d.rglob("*") if p.is_file()}
    known = bool(remote and remote.get("exists"))
    theirs = set(remote["paths"]) if known else set()
    overwritten = sorted(ours & theirs)
    entries = (remote.get("release_entries") or {}) if known else {}
    theirs_v = {p for p in theirs if p.startswith(VERSION + "/")}
    # the folder is already there, byte for byte: a rerun after an interrupted publish
    published = bool(known and theirs_v and theirs_v == {p for p in ours if p not in ROOT_FILES}
                     and all(same_on_remote(d, p, entries.get(p)) for p in ours))
    tag_at = (remote.get("tag_targets") or {}).get(NEW_TAG) if known else None
    blockers = []
    if theirs_v and not published:
        blockers.append(f"the remote already has paths under {VERSION}/ that are not this folder; "
                        "decide what to do with them first")
    unexpected = [p for p in overwritten if p not in ROOT_FILES and not published]
    if unexpected:
        blockers.append(f"the upload would overwrite remote paths that are not root index files: {unexpected[:5]}")
    if known and NEW_TAG in remote["tags"] and not (published and tag_at == remote["sha"]):
        blockers.append(f"the remote tag {NEW_TAG} already exists"
                        + (" and is not at the head that holds this folder" if published else ""))
    lc = remote.get("listing_check") if known else None
    if lc is not None and not lc.get("same_files"):
        blockers.append(
            f"the paged listing names {lc.get('tree_files')} files and the repository info "
            + ("gave no file list" if lc.get("info_files") is None else
               f"names {lc.get('info_files')}" if lc.get("info_files") != lc.get("tree_files")
               else "names other files")
            + ": the listing is cut short or the remote changed during the read; read it again")
    if lc is not None and not lc.get("head_unchanged"):
        blockers.append(f"the remote head was {str(lc.get('head_at_info'))[:12]} when the files "
                        f"were listed and {str(lc.get('head_at_refs'))[:12]} when the tags were "
                        "read: not one observation; read it again")
    stale_at = (remote.get("tag_targets") or {}).get(STALE_TAG) if known else None
    # asked only while nothing of this release is on the remote: after the plan's own
    # upload the tag is behind the head by design, and a foreign v2.2/ is the first blocker
    if known and STALE_TAG in remote["tags"] and stale_at != remote["sha"] and not theirs_v:
        blockers.append(
            f"the tag {STALE_TAG} is at {str(stale_at)[:12]} and the remote head is "
            f"{remote['sha'][:12]}: the head moved after the freeze, so the upload would replace "
            "a state no tag holds. Compare the two revisions on the hub; delete the tag there if "
            "the present head is the one to freeze, then plan again")
    if github and github.get("observed") and not github["source_commit_reachable_from"]:
        blockers.append(f"source commit {commit[:12]} is not reachable from any branch or tag of "
                        f"{github['url']} that this clone holds; push it first, the card links to it")
    if cli and not cli["all_accepted"]:
        blockers.append("the pinned CLI rejects a planned command: " + "; ".join(
            c["command"] for c in cli["commands"] if not c["arguments_accepted"])[:300])
    state = ("not_observed" if not known else
             "complete" if published and tag_at == remote["sha"] else
             "uploaded_untagged" if published else
             "blocked" if blockers else "not_started")
    rid, typ = tgt["repo_id"], f"--repo-type {tgt['repo_type']}"
    steps = [("confirm the account that will write", f"{HF_CLI} auth whoami")]
    if not known:
        steps.append((f"IF the repository has a history: freeze its head as tag {STALE_TAG} first",
                      f"{HF_CLI} repos tag create {rid} {STALE_TAG} {typ} -m "
                      + shlex.quote(f"v2.1 artifacts, stale since {VERSION}")))
    elif STALE_TAG not in remote["tags"]:
        steps.append((f"freeze the present v2.1 head as tag {STALE_TAG} (its card stays readable there)",
                      f"{HF_CLI} repos tag create {rid} {STALE_TAG} {typ} --revision {remote['sha']} -m "
                      + shlex.quote(f"v2.1 artifacts, stale since {VERSION}")))
    if not published:
        steps.append((f"add {VERSION}/ and replace the root index files; no remote path is deleted",
                      f"{HF_CLI} upload {rid} . . {typ} --commit-message "
                      + shlex.quote(f"{VERSION} exploratory artifacts from malha@{commit[:12]}")))
    if state != "complete":
        steps.append(("tag the new head", f"{HF_CLI} repos tag create {rid} {NEW_TAG} {typ} -m "
                      + shlex.quote(f"malha {VERSION} exploratory artifacts, source commit {commit}")))
    steps.append(
        ("download what was published and check it against the local checksums",
         f"rm -rf {ROUNDTRIP} && {HF_CLI} download {rid} {typ} --revision {NEW_TAG} "
         f"--include '{VERSION}/*' " + " ".join(f"--include {n}" for n in ROOT_FILES)
         + f" --local-dir {ROUNDTRIP} && cmp SHA256SUMS {ROUNDTRIP}/SHA256SUMS"
         + f" && (cd {ROUNDTRIP} && sha256sum -c --quiet SHA256SUMS)"))
    return {
        "schema": "malha-hf-upload-plan/2", "mode": "dry-run", "uploaded": False,
        "remote_state": state, "github": github, "cli_check": cli,
        "source_commit": commit, "target": tgt,
        "manifest_sha256": sha256((d / "MANIFEST.json").read_bytes()),
        "sha256sums_sha256": sha256((d / "SHA256SUMS").read_bytes()),
        "local": {"n_files": len(ours), "bytes": sum((d / p).stat().st_size for p in ours)},
        "credentials": creds, "remote_observed": known,
        "remote": ({k: v for k, v in remote.items() if k not in ("paths", "release_entries")}
                   if remote else None),
        "effect": {"added": len(ours - theirs), "overwritten": overwritten, "deleted": 0,
                   "already_identical": sum(same_on_remote(d, p, entries.get(p))
                                            for p in overwritten),
                   "remote_paths_left_untouched": len(theirs - ours)} if known else None,
        "blockers": blockers,
        "run_from": "the built folder (the directory that holds MANIFEST.json)",
        "steps": [{"what": w, "command": c} for w, c in steps],
    }


STATES = {
    "not_observed": "the remote was not read",
    "not_started": "nothing of this release is on the remote",
    "uploaded_untagged": "the folder is on the remote byte for byte; the tag is missing",
    "complete": "the folder is on the remote byte for byte and the tag is at that head",
    "blocked": "see the blockers",
}


def render_plan(p: dict) -> str:
    r, e, t = p["remote"], p["effect"], p["target"]
    cred = ("present (" + ", ".join(p["credentials"]["sources"]) + ")"
            if p["credentials"]["present"] else "none on this machine")
    lines = [
        "# Upload plan — malha v2.2 Hugging Face artifacts", "",
        "Generated by `scripts/build_hf_artifacts.py upload`; do not edit by hand.", "",
        f"**Nothing was uploaded.** Mode: {p['mode']}. Hugging Face credentials: {cred}.", "",
        "| | |", "|---|---|",
        f"| target | `{t['repo_type']}s/{t['repo_id']}` |",
        f"| source commit | `{p['source_commit']}` |",
        f"| local folder | {p['local']['n_files']} files, {p['local']['bytes']:,} bytes |",
        f"| `MANIFEST.json` sha256 | `{p['manifest_sha256']}` |",
        f"| `SHA256SUMS` sha256 | `{p['sha256sums_sha256']}` |", "",
    ]
    if p["remote_observed"]:
        lines += [
            f"## Remote as observed (public API, no token) at {r['observed_at']}", "",
            "| | |", "|---|---|",
            f"| head | `{r['sha']}` (last modified {r['last_modified']}) |",
            f"| files | {r['n_files']} |",
            f"| top level | {', '.join(f'`{k}` ({v})' for k, v in r['top_level'].items())} |",
            f"| tags | {', '.join(f'`{x}`' for x in r['tags']) or 'none'} |", "",
            "## Effect of the upload", "",
            (f"State of the release on the remote: **{p['remote_state']}** "
            f"({STATES[p['remote_state']]})."), "",
            f"- added: {e['added']} paths",
            (f"- overwritten: {len(e['overwritten'])} "
            + (f"({', '.join(f'`{x}`' for x in e['overwritten']) or 'none'})"
               if len(e['overwritten']) <= len(ROOT_FILES) else "(the folder itself)")),
            f"- of those, already identical on the remote: {e['already_identical']}",
            f"- deleted: {e['deleted']}",
            f"- remote paths left untouched (v2.1, stale): {e['remote_paths_left_untouched']}", "",
        ]
    else:
        lines += ["## Remote", "", ("The remote repository was not read (offline run or it does "
                  "not exist); rerun without `--offline` before uploading."), ""]
    g, c = p["github"], p["cli_check"]
    lines += ["## Source repository", ""]
    if g and g["observed"]:
        reach = g["source_commit_reachable_from"]
        lines += [f"`git ls-remote {g['url']}` (no token): {g['n_branches']} branches, tags "
                  f"{', '.join(f'`{x}`' for x in g['tags']) or 'none'}. The source commit is "
                  + (f"reachable from {', '.join(f'`{x}`' for x in reach)}." if reach else
                     "**not reachable** from any ref this clone holds.")
                  + (f" {len(g['refs_not_in_this_clone'])} remote refs point at commits this clone "
                     "does not hold and were not checked." if g["refs_not_in_this_clone"] else ""), ""]
    else:
        lines += ["Not read in this run.", ""]
    lines += ["## CLI syntax check", ""]
    if c:
        lines += [f"Each command below was run through `{c['cli']}` (reported version: "
                  f"{c['cli_version']}) with no token, an empty home and the endpoint "
                  f"`{c['endpoint']}`, where nothing listens. "
                  + ("The CLI accepted the arguments of every command."
                     if c["all_accepted"] else "**The CLI rejected at least one command.**")
                  + " This shows the commands parse; it does not show that the hub accepts them.", "",
                  "| command | exit | arguments accepted |", "|---|---|---|"]
        lines += [f"| `{x['command'].split(' hf ', 1)[-1][:60]}` | {x['exit']} | "
                  f"{'yes' if x['arguments_accepted'] else '**no**'} |" for x in c["commands"]]
        lines += [""]
    else:
        lines += ["Not run (`--check-cli` not given).", ""]
    lines += ["## Blockers", ""] + ([f"- {b}" for b in p["blockers"]] or ["None found."]) + [""]
    lines += ["## Commands", "", (f"Run from {p['run_from']}, after "
              "`uv run python scripts/build_hf_artifacts.py verify --dir <folder> --index release/hf-v2.2`"
              " passes. `hf auth login` once if step 1 fails."), ""]
    for i, s in enumerate(p["steps"], 1):
        lines += [f"{i}. {s['what']}", "", "```bash", s["command"], "```", ""]
    lines += [
        ("Or, on a machine that has credentials, everything in one call (rebuild from the "
        "source commit, compare with this index, read the remotes, run the steps above, write "
        f"`{RECEIPT}`):"), "", "```bash",
        "make hf-publish", "```", "",
        ("It exits 3 and uploads nothing when it finds no credentials. A rerun after an "
        "interruption continues from the state the remote is in."), "",
        "## Not covered", "",
        ("- The other repositories of the D022 collection (`malha-traces`, the 8B adapter) are "
        "v2.1 and get no v2.2 content; they are not touched."),
        "- The collection page and its description are edited by hand on the website.",
        f"- After the upload, `README.md` at `main` is the v2.2 card; the v2.1 card is at tag `{t['stale_tag']}`.",
        "",
    ]
    return "\n".join(lines)


def observe(d: Path, a) -> tuple[dict, dict | None]:
    """Read both remotes (unless offline), and return the plan and the remote listing."""
    creds = credentials_present()
    remote = github = None
    m = json.loads((d / "MANIFEST.json").read_text())
    if not a.offline:
        remote = remote_state(m["target"]["repo_id"])
        remote["observed_at"] = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        github = github_state(m["source"]["commit"])
    p = plan(d, remote, creds, github)
    if getattr(a, "check_cli", False):
        p = plan(d, remote, creds, github, check_cli(p["steps"]))
    return p, remote


def cmd_upload(a) -> int:
    d = Path(a.dir)
    bad = verify(d, Path(a.index) if a.index else None)
    if bad:
        print("\n".join(bad))
        raise SystemExit("the folder does not verify; no plan written")
    p, remote = observe(d, a)
    creds = p["credentials"]
    dest = Path(a.index) if a.index else d.parent
    if not a.execute:
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "UPLOAD_PLAN.md").write_text(render_plan(p))
        (dest / "UPLOAD_PLAN.json").write_bytes(dumps(p))
        if remote:
            (dest / "REMOTE_STATE.json").write_bytes(dumps(remote))
        print(f"dry run: nothing uploaded; credentials {'present' if creds['present'] else 'absent'}; "
              f"remote state {p['remote_state']}; {len(p['blockers'])} blockers; "
              f"plan in {dest / 'UPLOAD_PLAN.md'}")
        return 0
    if not creds["present"]:
        raise SystemExit("--execute needs Hugging Face credentials already on this machine "
                         "(HF_TOKEN or `hf auth login`); none found, nothing uploaded")
    if not p["remote_observed"] or p["blockers"]:
        raise SystemExit("--execute needs an observed remote and no blockers:\n"
                         + "\n".join(p["blockers"]))
    ran = []
    for s in p["steps"]:
        print("+ " + s["command"], flush=True)
        subprocess.run(s["command"], shell=True, check=True, cwd=d)
        ran.append(s["command"])
    # the receipt is what the remote says afterwards, not what the commands printed
    after = remote_state(p["target"]["repo_id"])
    after["observed_at"] = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    final = plan(d, after, creds, p["github"])
    receipt = {
        "schema": "malha-hf-upload-receipt/1", "source_commit": p["source_commit"],
        "target": p["target"], "manifest_sha256": p["manifest_sha256"],
        "sha256sums_sha256": p["sha256sums_sha256"], "local": p["local"],
        "state_before": p["remote_state"], "remote_before": p["remote"],
        "commands_run": ran, "round_trip_checked": True,
        "state_after": final["remote_state"], "remote_after": final["remote"],
        "uploaded": final["remote_state"] == "complete",
    }
    dest.mkdir(parents=True, exist_ok=True)
    (dest / RECEIPT).write_bytes(dumps(receipt))
    if not receipt["uploaded"]:
        raise SystemExit(f"the commands ran but the remote reads as {final['remote_state']}, "
                         f"not complete; see {dest / RECEIPT}")
    print(f"published {p['local']['n_files']} files to {p['target']['repo_id']} at "
          f"{after['sha']}, tag {NEW_TAG}; round trip verified; receipt in {dest / RECEIPT}")
    return 0


def index_derived(path: str) -> bool:
    """Is this a path that is written from an index, and so may differ from its commit?"""
    return path.startswith(INDEX_ONLY_PREFIX) or path in INDEX_DERIVED_FILES


def freshness(index: Path, repo: Path = ROOT, key: str = "MANIFEST.json") -> dict:
    """How far HEAD has moved from the commit the committed index describes. An index
    describes its parent at best, so commits that change only release/ and the reports
    written from the index (INDEX_DERIVED_FILES) do not count."""
    src = json.loads((index / key).read_text())["source"]["commit"]
    head = br.git("rev-parse", "HEAD", repo=repo).decode().strip()
    known = subprocess.run(["git", "cat-file", "-e", f"{src}^{{commit}}"], cwd=repo,
                           check=False, capture_output=True).returncode == 0
    anc = known and subprocess.run(["git", "merge-base", "--is-ancestor", src, head], cwd=repo,
                                   check=False, capture_output=True).returncode == 0
    changed = (br.git("diff", "--name-only", src, head, repo=repo).decode().splitlines()
               if anc else [])
    outside = [p for p in changed if not index_derived(p)]
    return {"index": index.as_posix(), "source_commit": src, "head": head,
            "source_commit_in_this_clone": bool(known),
            "source_is_ancestor_of_head": bool(anc), "paths_changed_since": len(changed),
            "paths_changed_outside_release": outside,
            "fresh": bool(anc) and not outside}


def preflight_agreement(indexes: dict[str, str], repo: Path = ROOT) -> dict:
    """Does the committed paper preflight report (D085) describe the committed indexes?

    The report quotes the source commit of each index and the files under paper/
    that differ from it. It is written after the indexes, so it goes stale
    whenever they are rebuilt and it is not. This reads the report and git; it
    builds nothing and needs no TeX. `indexes` maps an index directory to the
    name of its manifest."""
    report = repo / PREFLIGHT_REPORT
    if not report.is_file():
        return {"checked": False, "why": f"{PREFLIGHT_REPORT} is absent"}
    rows = [c for c in json.loads(report.read_text())["checks"]
            if str(c.get("check", "")).startswith("release indexes:")]
    if len(rows) != 1 or not isinstance(rows[0].get("detail"), dict):
        return {"checked": False, "why": f"{PREFLIGHT_REPORT} has no release-index row"}
    quoted, bad = rows[0]["detail"], []
    for name, key in indexes.items():
        rel = Path(name).as_posix()
        src = json.loads((repo / name / key).read_text())["source"]["commit"]
        q = quoted.get(rel)
        if not q:
            bad.append(f"{PREFLIGHT_REPORT} does not mention {rel}")
            continue
        if q["source_commit"] != src:
            bad.append(f"{PREFLIGHT_REPORT} quotes {q['source_commit'][:12]} for {rel}; the "
                       f"committed index describes {src[:12]}")
            continue
        r = subprocess.run(["git", "diff", "--name-only", src, "HEAD", "--", "paper"], cwd=repo,
                           check=False, capture_output=True, text=True)
        if r.returncode != 0:
            bad.append(f"{rel}: commit {src[:12]} is not in this clone; paper files not compared")
            continue
        now = sorted(set(r.stdout.split()) - {PREFLIGHT_REPORT})
        if q["paper_changed_since"] != now:
            bad.append(f"{PREFLIGHT_REPORT} lists {len(q['paper_changed_since'] or [])} paper files "
                       f"changed since {rel}'s commit; git lists {len(now)}")
    return {"checked": True, "report": PREFLIGHT_REPORT, "agrees": not bad, "problems": bad}


def cmd_fresh(a) -> int:
    rows = [freshness(Path(a.index))]
    indexes = {a.index: "MANIFEST.json"}
    if a.release_index:
        rows.append(freshness(Path(a.release_index), key="RELEASE.json"))
        indexes[a.release_index] = "RELEASE.json"
    for r in rows:
        if r["fresh"]:
            print(f"{r['index']}: fresh; describes {r['source_commit'][:12]}, and HEAD "
                  f"{r['head'][:12]} differs from it only in index-derived paths "
                  f"({INDEX_ONLY_PREFIX}, {', '.join(INDEX_DERIVED_FILES)})")
        elif not r["source_is_ancestor_of_head"]:
            print(f"{r['index']}: STALE; its commit {r['source_commit'][:12]} is "
                  + ("not an ancestor of HEAD" if r["source_commit_in_this_clone"]
                     else "not in this clone (a shallow clone cannot tell)"))
        else:
            out = r["paths_changed_outside_release"]
            print(f"{r['index']}: STALE; {len(out)} paths that are not index-derived changed since "
                  f"{r['source_commit'][:12]}: {', '.join(out[:5])}{' ...' if len(out) > 5 else ''}")
    pf = preflight_agreement(indexes)
    if not pf["checked"]:
        print(f"paper preflight report: not checked ({pf['why']})")
    elif pf["agrees"]:
        print(f"{pf['report']}: describes the committed indexes")
    else:
        print("\n".join(f"STALE; {b}; run `make paper-preflight` and commit" for b in pf["problems"]))
    if a.json:
        Path(a.json).write_bytes(dumps({"schema": "malha-index-freshness/1", "indexes": rows,
                                        "paper_preflight": pf}))
    return 0 if all(r["fresh"] for r in rows) and pf.get("agrees", True) else 1


def build_as_of(commit: str, out: Path, repo: Path = ROOT) -> None:
    """Build the folder with the scripts of the commit itself, in a detached worktree: the
    committed index was written by that commit's builder, so a later builder is not allowed
    to stand in for it, and the result does not depend on where HEAD is."""
    wt = out.with_name(out.name + ".src")
    subprocess.run(["git", "worktree", "remove", "--force", str(wt)], cwd=repo, check=False,
                   capture_output=True)
    if wt.exists():
        shutil.rmtree(wt)
    wt.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "worktree", "add", "--detach", str(wt.resolve()), commit], cwd=repo,
                   check=True, capture_output=True)
    try:
        subprocess.run([sys.executable, "scripts/build_hf_artifacts.py", "build", "--ref", commit,
                        "--out", str(out.resolve())], cwd=wt, check=True)
    finally:
        subprocess.run(["git", "worktree", "remove", "--force", str(wt)], cwd=repo, check=False,
                       capture_output=True)
        subprocess.run(["git", "worktree", "prune"], cwd=repo, check=False, capture_output=True)


PUBLISH_EXIT = {"published": 0, "dry_run": 0, "no_credentials": 3}


def closure_problems(repo: Path = ROOT) -> list[str]:
    """Why HEAD of `repo` is not a closed release head with a record about it (D107).
    Asked before every upload this file can start from the command line (D129). The
    import is here because scripts/release_ordering.py imports this module."""
    import release_ordering as ro
    return ro.check(repo)


def refuse_unless_closed(repo: Path, what: str) -> None:
    bad = closure_problems(repo)
    if bad:
        print("\n".join(bad))
        raise SystemExit(
            f"{what}: HEAD is not a closed release head (D107), so nothing was uploaded "
            "(D129). Follow docs/RELEASE_ORDERING.md from the step named above, then "
            "`make hf-publish`. `publish --dry-run` rehearses without this check.")


def cmd_publish(a, repo: Path = ROOT) -> int:
    """Rebuild, compare, read the remotes, plan; upload only with credentials (D095).

    The gate is D079's, unrelaxed: the rebuilt folder must equal the committed
    index byte for byte. A machine whose gzip writes other archive bytes is
    told so and stops; nothing here rewrites a committed file."""
    index, d = Path(a.index), Path(a.dir)
    fr = freshness(index, repo=repo)
    if not fr["source_commit_in_this_clone"]:
        raise SystemExit(f"{index} describes {fr['source_commit'][:12]}, which is not in this "
                         "clone; fetch the full history first. Nothing uploaded.")
    if not fr["fresh"] and not a.allow_stale:
        raise SystemExit(
            f"{index} describes {fr['source_commit'][:12]} and HEAD is not that commit plus "
            f"index-derived paths ({len(fr['paths_changed_outside_release'])} other paths changed"
            f"{'' if fr['source_is_ancestor_of_head'] else '; not an ancestor of HEAD'}). "
            "Follow docs/RELEASE_ORDERING.md from `make release-refresh` and publish with "
            "`make hf-publish`; `--allow-stale --dry-run` rehearses the publish of the commit "
            "the index names and cannot upload (D129). Nothing uploaded.")
    build_as_of(fr["source_commit"], d, repo=repo)
    bad = verify(d, index)
    if bad:
        print("\n".join(bad))
        if any("differ only in gzip-dependent bytes" in b for b in bad):
            raise SystemExit(
                "the rebuilt folder has the commit-determined content of the committed index "
                "(equal commit_invariant_sha256) but other archive bytes: this machine's gzip "
                f"is not the one that wrote the index ({index / BUILDINFO} names it). The "
                "published bytes must be the indexed ones (D079), so either publish from a "
                "machine whose build equals the index, or run `make release-refresh` here, "
                "commit the rebuilt index, and rerun. Nothing uploaded and no file rewritten.")
        raise SystemExit("the rebuilt folder is not the one the committed index describes; "
                         "nothing uploaded")
    args = argparse.Namespace(dir=str(d), index=str(index), offline=False, check_cli=True,
                              execute=False)
    cmd_upload(args)  # always leaves the plan and the remote listing behind
    p = json.loads((index / "UPLOAD_PLAN.json").read_text())
    if p["blockers"]:
        print("\n".join("blocker: " + b for b in p["blockers"]))
        raise SystemExit("blocked; nothing uploaded")
    if a.dry_run:
        print("--dry-run: stopped before the upload")
        return PUBLISH_EXIT["dry_run"]
    if not p["credentials"]["present"]:
        print("No Hugging Face credentials on this machine, so nothing was uploaded. Everything "
              "else passed. To publish:\n\n    export HF_TOKEN=<a token with write access to "
              f"{p['target']['repo_id']}>   # or: {HF_CLI} auth login\n    make hf-publish\n")
        return PUBLISH_EXIT["no_credentials"]
    # D129: the last thing before a command can reach the hub. `--allow-stale` skips the
    # first reading of freshness above and never this.
    refuse_unless_closed(repo, "publish")
    args.execute = True
    return cmd_upload(args)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="assemble the folder from a git commit")
    b.add_argument("--ref", default="HEAD")
    b.add_argument("--out", default="dist/hf/malha-v2.2")
    b.add_argument("--repo-id", default=REPO_ID)
    b.add_argument("--index", default=None, help="also copy the four root index files here (to commit)")
    v = sub.add_parser("verify", help="check a built folder against itself")
    u = sub.add_parser("upload", help="dry-run upload plan; --execute only with credentials present")
    u.add_argument("--offline", action="store_true", help="do not read the public remote state")
    u.add_argument("--execute", action="store_true")
    u.add_argument("--check-cli", action="store_true",
                   help="run each planned command through the pinned CLI against a dead endpoint")
    f = sub.add_parser("fresh", help="does the committed index describe HEAD (release/ aside)?")
    f.add_argument("--index", default="release/hf-v2.2")
    f.add_argument("--release-index", default=None, help="also check this build_release.py index")
    f.add_argument("--json", default=None, help="also write the answer here")
    pb = sub.add_parser("publish", help="rebuild from the index's commit, check, plan, upload if "
                                        "credentials are present")
    pb.add_argument("--index", default="release/hf-v2.2")
    pb.add_argument("--dir", default="dist/hf/malha-v2.2")
    pb.add_argument("--dry-run", action="store_true", help="stop before the upload")
    pb.add_argument("--allow-stale", action="store_true",
                    help="go on although HEAD moved outside release/; an upload still needs "
                         "a closed head (D129), so this rehearses")
    for s in (v, u):
        s.add_argument("--dir", default="dist/hf/malha-v2.2")
        s.add_argument("--index", default=None, help="committed index that must match the folder")
    a = ap.parse_args(argv)
    if a.cmd == "build":
        out = Path(a.out)
        m = build(a.ref, out, repo_id=a.repo_id)
        bad = verify(out)
        if bad:
            print("\n".join(bad))
            raise SystemExit("the folder just built does not verify")
        if a.index:
            Path(a.index).mkdir(parents=True, exist_ok=True)
            for name in INDEX_FILES:
                (Path(a.index) / name).write_bytes((out / name).read_bytes())
            # which machine and clone produced the committed gzip-dependent bytes; not compared
            (Path(a.index) / BUILDINFO).write_bytes(buildinfo_path(out).read_bytes())
        print(f"hf folder {VERSION} of {m['source']['commit'][:12]}: {m['totals']['n_files']} files, "
              f"{m['totals']['bytes']:,} bytes -> {out}")
        return 0
    if a.cmd == "verify":
        bad = verify(Path(a.dir), Path(a.index) if a.index else None)
        print("\n".join(bad) if bad else f"{a.dir}: holds")
        return 1 if bad else 0
    if a.cmd == "fresh":
        return cmd_fresh(a)
    if a.cmd == "publish":
        return cmd_publish(a)
    if a.execute:  # D129: from the command line, --execute is an upload like any other
        refuse_unless_closed(ROOT, "upload --execute")
    return cmd_upload(a)


if __name__ == "__main__":
    raise SystemExit(main())
