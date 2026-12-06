"""What can be shown about the Hugging Face release without a credential (D114, D129).

Nothing here uploads, and nothing here reads a token. Four things are measured:

  compare   two built folders (or a folder and a committed index), file by file:
            `identical`, `gzip_only` (only declared gzip-dependent files differ, the
            decompressed tar streams and the commit-invariant view are equal) or
            `content_differs`. Exit 0, 1, 2.
  audit     a built or downloaded folder with tools the builder does not share:
            `sha256sum -c`, `gzip -t`, the tar members read back and compared, blob
            by blob, with `git ls-tree` of the source commit. It calls neither
            `verify` of `build_hf_artifacts.py` nor of `build_release.py`.
  dry run   the real `upload` command in a child process under an audit hook, with a
            marked token in the environment: which sockets it opens, which requests
            it sends, which programs it starts, which files it writes, and whether
            the marked token reaches a file, an argument or the output.
  attacks   stale local, index and remote state, one row each, against a small
            fixture repository, a modelled hub and a stand-in CLI. A row states
            what it expects (`caught_before_write`, `caught_after_write`,
            `not_caught`, `control`) and what was observed. Rows that are not
            caught are kept; they are the residual risk an operator carries.

The hub is modelled at the HTTP layer: `remote_state` of the builder runs unchanged
and its requests are answered from a directory, with pagination. The CLI is a
stand-in that writes to the same directory. So the rows show what the planner and
the executor do given such answers. They do not show what the real hub answers or
accepts; only a publish with a credential shows that.

The receipt separates what follows from the builder scripts (the attack rows, on a
fixture with fixed commits; compared again by the test suite) from what was
measured once on the real folder of the index's commit (the package section) and
from what describes this machine (never compared). `check` re-derives each verdict
from the rows, requires the rendered note to match and fails when a builder script
is no longer the one measured.

D129 closed the two rows D114 left as `not_caught` (`stale_v21_tag`,
`truncated_listing`) in the builder, added rows for the checks that close them, and
put two other rows in the residual list: the states those checks cannot tell apart.

    uv run python scripts/hf_offline_proof.py measure [--index release/hf-v2.2] [--work dist/hf-offline-proof]
    uv run python scripts/hf_offline_proof.py check
    uv run python scripts/hf_offline_proof.py attacks            # the fixture rows only; writes nothing
    uv run python scripts/hf_offline_proof.py compare A B
    uv run python scripts/hf_offline_proof.py audit DIR [--no-git]
"""
from __future__ import annotations

import argparse
import contextlib
import gzip
import hashlib
import io
import json
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_hf_artifacts as hf
import release_ordering as ro

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "malha-hf-offline-proof/1"
DECISION = "D114, D129"
RECEIPT = "results/release/hf_offline_proof.json"
NOTE = "docs/HF_OFFLINE_PROOF.md"
INDEX = "release/hf-v2.2"
BUILT_DIR = "dist/hf/malha-v2.2"   # HF_OUT of the Makefile
# where the plan's last step downloads to: hf.ROUNDTRIP is relative to the built folder
ROUNDTRIP_DIR = os.path.normpath(os.path.join(BUILT_DIR, hf.ROUNDTRIP))
WORK = "dist/hf-offline-proof"
BUILDERS = ("scripts/build_release.py", "scripts/build_hf_artifacts.py",
            "scripts/release_ordering.py", "scripts/hf_offline_proof.py")
MARK = "malha-marked-token-not-a-credential"  # stands for a token; not key-shaped on purpose
V = hf.VERSION
PINNED_CLI = hf.HF_CLI  # the child points hf.HF_CLI at the stand-in
CLASSES = ("control", "caught_before_write", "caught_after_write", "not_caught")


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def blob_id(b: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(b) + b).hexdigest()


def dumps(obj) -> bytes:
    return (json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False) + "\n").encode()


def listing(d: Path) -> list[str]:
    return sorted(p.relative_to(d).as_posix() for p in d.rglob("*") if p.is_file())


# ------------------------------------------------------------------ compare
def _invariant(d: Path) -> str | None:
    try:
        return hf.commit_invariant_sha256(json.loads((d / "MANIFEST.json").read_text()))
    except (OSError, ValueError, KeyError, TypeError):
        return None


def compare(a: Path, b: Path) -> dict:
    """File-by-file comparison of two folders. If `b` has no v2.2/ directory it is a
    committed index and only the four root index files are compared."""
    la, lb = set(listing(a)), set(listing(b))
    index_only = not (b / V).is_dir()
    if index_only:
        la, lb = la & set(hf.ROOT_FILES), lb & set(hf.ROOT_FILES)
    both = sorted(la & lb)
    differ = [p for p in both if (a / p).read_bytes() != (b / p).read_bytes()]
    undeclared = [p for p in differ if not hf.compressor_dependent(p)]
    streams = [p for p in differ if p.endswith(".tar.gz")
               and sha256(gzip.decompress((a / p).read_bytes()))
               != sha256(gzip.decompress((b / p).read_bytes()))]
    ia, ib = _invariant(a), _invariant(b)
    only_a, only_b = sorted(la - lb), sorted(lb - la)
    if not (differ or only_a or only_b):
        verdict = "identical"
    elif not (undeclared or streams or only_a or only_b) and ia is not None and ia == ib:
        verdict = "gzip_only"
    else:
        verdict = "content_differs"
    return {"verdict": verdict, "scope": "the four root index files" if index_only else "every file",
            "n_compared": len(both), "n_differing": len(differ), "differing": differ[:40],
            "differing_not_declared_gzip_dependent": undeclared[:40],
            "archives_whose_tar_stream_differs": streams,
            "only_in_first": only_a[:40], "only_in_second": only_b[:40],
            "commit_invariant_equal": ia is not None and ia == ib}


COMPARE_EXIT = {"identical": 0, "gzip_only": 1, "content_differs": 2}


# -------------------------------------------------------------------- audit
def _run(cmd: list[str], cwd: Path | None = None, stdin: bytes | None = None):
    return subprocess.run(cmd, cwd=cwd, input=stdin, capture_output=True, check=False)


def _tree(repo: Path, commit: str) -> dict[str, tuple[str, str]]:
    out = _run(["git", "ls-tree", "-r", "-z", commit], cwd=repo)
    if out.returncode != 0:
        raise SystemExit(f"git ls-tree {commit}: {out.stderr.decode().strip()}")
    tree = {}
    for rec in out.stdout.split(b"\0"):
        if rec:
            meta, path = rec.split(b"\t", 1)
            mode, _, oid = meta.decode().split()
            tree[path.decode()] = (mode, oid)
    return tree


def _members(archive: Path) -> list[dict]:
    rows = []
    with tarfile.open(fileobj=io.BytesIO(gzip.decompress(archive.read_bytes()))) as tar:
        for m in tar:
            if m.isreg():
                data = tar.extractfile(m).read()
                mode = "100755" if m.mode & 0o111 else "100644"
            elif m.issym():
                data, mode = m.linkname.encode(), "120000"
            else:
                data, mode = b"", "other"
            rows.append({"name": m.name, "mode": mode, "blob": blob_id(data), "sha256": sha256(data),
                         "meta": (m.mtime, m.uid, m.gid, m.uname, m.gname)})
    return rows


def audit(d: Path, repo: Path | None = ROOT) -> dict:
    """Checks on a folder that share no code with the builder's `verify`. With `repo`,
    the folder is compared with the git objects of the commit its manifest names."""
    checks: list[dict] = []

    def add(name: str, ok: bool, **detail) -> None:
        checks.append({"check": name, "ok": bool(ok), **detail})

    files = listing(d)
    m = json.loads((d / "MANIFEST.json").read_text())
    commit = m["source"]["commit"]
    rel = d / V / "release"
    release = json.loads((rel / "RELEASE.json").read_text())
    prefix, excluded = release["archive_prefix"] + "/", release["excluded_prefix"]

    r = _run(["sha256sum", "--check", "--strict", "--quiet", "SHA256SUMS"], cwd=d)
    lines = (d / "SHA256SUMS").read_text().splitlines()
    add("coreutils sha256sum accepts SHA256SUMS", r.returncode == 0, n_lines=len(lines))
    add("SHA256SUMS lists every other file of the folder and nothing else",
        sorted(ln.split("  ", 1)[1] for ln in lines) == sorted(set(files) - {"SHA256SUMS"}),
        n_files=len(files))
    # D129: order. The two lists of files are in byte order of path whatever the locale or
    # the directory order of the file system was; the list of archives follows the order of
    # the bundles in RELEASE.json (a fixed order of the builder, not a sort); each JSON
    # index has its keys sorted. Two builds of one commit cannot differ in order.
    lists = {"SHA256SUMS": lines,
             f"{V}/release/FILES.sha256": (rel / "FILES.sha256").read_text().splitlines()}
    paths = {k: [ln.split("  ", 1)[1] for ln in v] for k, v in lists.items()}
    add("SHA256SUMS and FILES.sha256 are in byte order of path and name no path twice",
        all(v == sorted(set(v), key=str.encode) for v in paths.values()),
        not_in_order=sorted(k for k, v in paths.items() if v != sorted(set(v), key=str.encode)),
        n_lines={k: len(v) for k, v in paths.items()})
    arch = [ln.split("  ", 1)[1] for ln in (rel / "SHA256SUMS").read_text().splitlines()]
    stated = [b["archive"] for b in release["bundles"]] + [release["snapshot"]["archive"]]
    add("release/SHA256SUMS names no path twice and lists the archives in the order of RELEASE.json",
        len(arch) == len(set(arch)) and arch[:len(stated)] == stated, n_lines=len(arch),
        order="as RELEASE.json states it; not sorted by path")
    docs = ("MANIFEST.json", "VERSIONS.json", f"{V}/release/RELEASE.json")
    loose_keys = [n for n in docs if (d / n).read_bytes() != (json.dumps(
        json.loads((d / n).read_text()), indent=1, sort_keys=True, ensure_ascii=False)
        + "\n").encode()]
    add("the JSON index files are their own sorted-key serialisation, byte for byte",
        not loose_keys, files=list(docs), differing=loose_keys)
    add("no symlink, no BUILDINFO.json, nothing outside v2.2/ but the four root files",
        not any(p.is_symlink() for p in d.rglob("*"))
        and not any(f.rsplit("/", 1)[-1] == hf.BUILDINFO for f in files)
        and all(f in hf.ROOT_FILES or f.startswith(V + "/") for f in files)
        and all((d / n).is_file() for n in hf.ROOT_FILES))

    archives = sorted(p for p in rel.rglob("*.tar.gz"))
    heads = [p.read_bytes()[:10] for p in archives]
    add("the gzip program accepts every archive", bool(archives)
        and all(_run(["gzip", "-t", str(p)]).returncode == 0 for p in archives),
        n_archives=len(archives))
    add("gzip headers carry no time and no file name",
        all(h[:3] == b"\x1f\x8b\x08" and h[3] == 0 and h[4:8] == b"\0\0\0\0" for h in heads))

    bundles = sorted(p for p in (rel / "bundles").glob("*.tar.gz"))
    members: dict[str, dict] = {}
    dup, unsorted_, outside = 0, 0, 0
    metas = set()
    for p in bundles:
        rows = _members(p)
        names = [x["name"] for x in rows]
        unsorted_ += names != sorted(names, key=str.encode)
        for x in rows:
            outside += not x["name"].startswith(prefix)
            path = x["name"][len(prefix):]
            dup += path in members
            members[path] = x
            metas.add(x["meta"])
    add("bundle members are sorted by path, each path is in one bundle, all under one prefix",
        not (dup or unsorted_ or outside), n_members=len(members), n_bundles=len(bundles))
    add("bundle members have one mtime and no owner",
        len(metas) == 1 and all(t[1:] == (0, 0, "", "") for t in metas),
        member_mtime=sorted(t[0] for t in metas)[:3])
    fl = dict(reversed(ln.split("  ", 1)) for ln in (rel / "FILES.sha256").read_text().splitlines())
    regular = {p: x["sha256"] for p, x in members.items() if x["mode"] != "120000"}
    add("FILES.sha256 is the sha256 of every regular bundle member", fl == regular,
        n_lines=len(fl))
    loose = [f for f in files if f.startswith(V + "/") and not f.startswith(f"{V}/release/")]
    loose_bad = [f for f in loose
                 if regular.get(f[len(V) + 1:]) != sha256((d / f).read_bytes())]
    add("every loose copy equals the bundle member of the same path", not loose_bad,
        n_loose=len(loose), differing=loose_bad[:10])

    if repo is None:
        add("compared with the git objects of the source commit", False, skipped=True,
            why="no repository given (--no-git): the folder is checked against itself only")
    else:
        tree = {p: v for p, v in _tree(repo, commit).items() if not p.startswith(excluded)}
        got = {p: (x["mode"], x["blob"]) for p, x in members.items()}
        missing, extra = sorted(set(tree) - set(got)), sorted(set(got) - set(tree))
        differing = sorted(p for p in set(tree) & set(got) if tree[p] != got[p])
        add("the bundles hold the tree of the source commit, blob for blob and mode for mode",
            not (missing or extra or differing), commit=commit, n_tracked=len(tree),
            excluded_prefix=excluded, missing=missing[:10], extra=extra[:10],
            differing=differing[:10])
        t = _run(["git", "show", "-s", "--format=%ct %T", commit], cwd=repo).stdout.decode().split()
        add("the member mtime is the committer time and the manifest names the commit's tree",
            len(metas) == 1 and t[:1] == [str(next(iter(metas))[0])]
            and t[1:] == [m["source"]["tree"]])
        lb = [f for f in loose if tree.get(f[len(V) + 1:], ("", ""))[1]
              != blob_id((d / f).read_bytes())]
        add("every loose copy is the git blob of its path at the source commit", not lb,
            n_loose=len(loose), differing=lb[:10])
        snaps = sorted((rel / "snapshot").glob("*.tar.gz"))
        sp = release["snapshot"]["archive_prefix"] + "/"
        sm = [x for p in snaps for x in _members(p)]
        foreign = [x["name"] for x in sm if x["name"].startswith(sp)
                   and x["name"][len(sp):] in tree
                   and tree[x["name"][len(sp):]] != (x["mode"], x["blob"])]
        not_tracked = [x["name"] for x in sm if x["name"][len(sp):] not in tree]
        add("snapshot members that are tracked paths equal the commit's blobs",
            bool(sm) and not foreign, n_members=len(sm), differing=foreign[:10],
            members_that_are_not_tracked_paths=not_tracked[:5])
    hard = [c for c in checks if not c.get("skipped")]
    return {"commit": commit, "compared_with_git": repo is not None, "checks": checks,
            "n_checks": len(hard), "n_failed": sum(not c["ok"] for c in hard),
            "ok": all(c["ok"] for c in hard)}


# ------------------------------------------------------------------ fixture
FIX_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t" + "@example.invalid",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t" + "@example.invalid",
           "GIT_AUTHOR_DATE": "2026-01-02T03:04:05Z", "GIT_COMMITTER_DATE": "2026-01-02T03:04:05Z",
           "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null",
           "PATH": "/usr/bin:/bin"}
FIX_SUMMARY = ("# v2.2 results summary (generated)\n\nconvention line\n\n"
               "| H | verdict |\n|---|---|\n| H1 | not resolved |\n\n"
               "## Means\n\nskipped\n\n## Guards\n\n- oracle gate FAIL\n\n## Later\n\nskipped\n")
FIX_FILES = {
    "README.md": "top\n", "LICENSE": "Apache\n", "taxonomy.json": "{}\n",
    "src/pkg/a.py": "x = 1\n", "scripts/run.sh": "#!/bin/sh\n",
    "paper/malha.tex": "\\documentclass{article}\n", "training/report.json": "{}\n",
    "docs/DECISIONS.md": "# log\n", "results/old.json": "{}\n",
    "results/v2/episodes.jsonl": '{"a": 1}\n',
    "results/v22/SUMMARY.md": FIX_SUMMARY,
    "results/v22/episodes_v22.jsonl": '{"arm": "a", "seed": 1}\n{"arm": "b", "seed": 2}\n',
    "results/v22/episodes_frontier.jsonl": '{"arm": "f"}\n',
    "results/v22/floor_shards/s.jsonl": '{"x": 1}\n',
}
# What a v2.1 remote looks like: enough paths before v2.2/ to fill the first page.
V21 = ("README.md", "corrected/a.json", "corrected/b.json", "taxonomy.json",
       "worlds/w1/ecd.txt", "worlds/w2/ecd.txt", "worlds/w3/ecd.txt")
PAGE = 3
SHA0 = "0" * 39 + "1"


def _g(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True,
                          env=FIX_ENV).stdout.strip()


def make_fixture(work: Path) -> dict:
    """A repository with two commits and the folder built from each."""
    repo = work / "repo"
    repo.mkdir(parents=True)
    _g(repo, "init", "-q", "-b", "main")
    for rel, content in FIX_FILES.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(content)
    (repo / "scripts/run.sh").chmod(0o755)
    (repo / "results/v22/link.jsonl").symlink_to("../v2/episodes.jsonl")
    _g(repo, "add", "-A", "-f")
    _g(repo, "commit", "-q", "-m", "a")
    a = _g(repo, "rev-parse", "HEAD")
    (repo / "results/v22/episodes_v22.jsonl").write_text('{"arm": "a", "seed": 9}\n')
    _g(repo, "commit", "-q", "-am", "b")
    b = _g(repo, "rev-parse", "HEAD")
    with contextlib.redirect_stdout(io.StringIO()):
        hf.build(a, work / "folder_a", repo=repo)
        hf.build(b, work / "folder_b", repo=repo)
    empty = work / "empty.git"
    empty.mkdir()
    _g(empty, "init", "-q", "--bare")
    return {"repo": str(repo), "a": a, "b": b, "folder_a": str(work / "folder_a"),
            "folder_b": str(work / "folder_b"), "empty": str(empty)}


STAND_IN_CLI = r'''
import fnmatch, json, os, shutil, sys
from pathlib import Path
hub = Path(os.environ["MALHA_MODEL_HUB"]); a = sys.argv[1:]
if os.environ.get("HF_ENDPOINT") == "http://127.0.0.1:9":   # the syntax check of the planner
    leak = any(k.startswith(("HF_TOKEN", "HUGGING_FACE")) or %(mark)r in v
               for k, v in os.environ.items())
    (hub / "syntax.jsonl").open("a").write(json.dumps({"argv": a[:1], "token_in_env": leak}) + "\n")
    sys.exit(0)
st = json.loads((hub / "state.json").read_text())
name = "tag:" + a[4] if a[:3] == ["repos", "tag", "create"] else a[0]
(hub / "calls.jsonl").open("a").write(json.dumps(name) + "\n")
act = (st.get("inject") or {}).get(a[0])
def opt(n, d=None):
    return a[a.index(n) + 1] if n in a else d
def bump():
    st["sha"] = "%%040x" %% (int(st["sha"], 16) + 1)
if act == "fail":
    sys.exit("model hub: refused")
if act == "foreign":    # someone else writes under v2.2/ while this run is under way
    (hub / "files/v2.2").mkdir(parents=True, exist_ok=True)
    (hub / "files/v2.2/foreign.txt").write_text("not ours\n"); bump()
if a[:2] == ["auth", "whoami"]:
    print("user=model")
elif a[:3] == ["repos", "tag", "create"]:
    if a[4] in st["tags"]:
        sys.exit("model hub: tag exists")
    st["tags"][a[4]] = opt("--revision", st["sha"])
elif a[0] == "upload":
    assert a[2:4] == [".", "."] and "--delete" not in a
    if act != "noop":
        for p in sorted(Path(".").rglob("*")):
            if p.is_file():
                (hub / "files" / p).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(p, hub / "files" / p)
        bump()
elif a[0] == "download":
    if opt("--revision") not in st["tags"]:
        sys.exit("model hub: no such revision")
    inc = [a[i + 1] for i, x in enumerate(a) if x == "--include"]
    for p in sorted((hub / "files").rglob("*")):
        r = p.relative_to(hub / "files").as_posix()
        if p.is_file() and any(fnmatch.fnmatch(r, pat) for pat in inc):
            (Path(opt("--local-dir")) / r).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, Path(opt("--local-dir")) / r)
else:
    sys.exit(2)
(hub / "state.json").write_text(json.dumps(st))
'''


# -------------------------------------------------------- the child process
class Ctx:
    """One scenario's scratch directory: a folder, an index, a modelled hub, a stand-in CLI."""

    def __init__(self, spec: dict):
        self.spec = spec
        self.work = Path(spec["work"])
        self.folder, self.index, self.hub = (self.work / n for n in ("hf", "index", "hub"))
        self.cli = self.work / "bin" / "hf"
        self.requests: list[dict] = []
        self.connects: list[str] = []
        self.children: list[str] = []
        self.writes: set[str] = set()
        self.exits: list = []
        self.github = spec.get("github") or spec["repo"]

    # -- the modelled hub
    def state(self) -> dict:
        return json.loads((self.hub / "state.json").read_text())

    def hub_set(self, **kw) -> None:
        (self.hub / "state.json").write_text(json.dumps({**self.state(), **kw}))

    def hub_put(self, rel: str, data: bytes, bump: bool = True) -> None:
        (self.hub / "files" / rel).parent.mkdir(parents=True, exist_ok=True)
        (self.hub / "files" / rel).write_bytes(data)
        if bump:
            self.hub_set(sha="%040x" % (int(self.state()["sha"], 16) + 1))

    def hub_publish(self, tag: bool) -> None:
        """The hub as an earlier run of the plan would have left it."""
        st = self.state()
        tags = {**st["tags"], hf.STALE_TAG: st["sha"]}
        shutil.copytree(self.folder, self.hub / "files", dirs_exist_ok=True)
        sha = "%040x" % (int(st["sha"], 16) + 1)
        self.hub_set(sha=sha, tags={**tags, **({hf.NEW_TAG: sha} if tag else {})})

    def hub_digest(self) -> str:
        files = {p: sha256((self.hub / "files" / p).read_bytes())
                 for p in listing(self.hub / "files")}
        st = self.state()
        return sha256(dumps([files, st["sha"], st["tags"]]))

    def calls(self) -> list[str]:
        p = self.hub / "calls.jsonl"
        return [json.loads(ln) for ln in p.read_text().splitlines()] if p.is_file() else []

    def answer(self, req):
        import email.message
        import urllib.error
        import urllib.parse
        import urllib.response
        u = urllib.parse.urlsplit(req.full_url)
        self.requests.append({"method": req.get_method(), "host": u.netloc,
                              "authorization": any(k.lower() == "authorization"
                                                   for k, _ in req.header_items()),
                              "body": req.data is not None})
        st, head = self.state(), email.message.Message()
        parts = u.path.split("/")
        if u.netloc != "huggingface.co" or parts[1:3] != ["api", "datasets"] or st.get("missing"):
            raise urllib.error.HTTPError(req.full_url, 404, "Not Found", head, None)
        rid, rest = "/".join(parts[3:5]), parts[5:]
        files = {p: (self.hub / "files" / p).read_bytes() for p in listing(self.hub / "files")}
        virtual = st.get("virtual") or []
        names = sorted({*files, *virtual} - set(st.get("hide") or []))   # hide: in no listing
        if not rest:
            body = {"id": rid, "sha": st["sha"], "lastModified": "modelled", "private": False,
                    "siblings": [{"rfilename": p} for p in names]}
            if st.get("no_siblings"):
                del body["siblings"]
        elif rest == ["refs"]:
            body = {"tags": [{"name": n, "targetCommit": s} for n, s in sorted(st["tags"].items())],
                    "branches": [{"name": "main",
                                  "targetCommit": st.get("head_at_refs") or st["sha"]}]}
        elif rest[0] == "tree":
            rows = [{"type": "directory", "path": t, "oid": "0" * 40, "size": 0}
                    for t in sorted({p.split("/")[0] for p in names if "/" in p})]
            for p in names:
                b = files.get(p)
                row = {"type": "file", "path": p, "size": len(b or b""),
                       "oid": blob_id(b) if b is not None else "0" * 40}
                if b is not None and p.endswith((".gz", ".jsonl")):   # the hub keeps these in LFS
                    row["lfs"] = {"oid": sha256(b), "size": len(b)}
                rows.append(row)
            rows.sort(key=lambda x: x["path"])
            page, at = st.get("page", PAGE), int(dict(urllib.parse.parse_qsl(u.query))
                                                  .get("cursor", 0))
            body = rows[at:at + page]
            if at + page < len(rows) and not st.get("drop_link"):
                head["Link"] = (f"<https://huggingface.co{u.path}?recursive=true&cursor={at + page}>"
                                '; rel="next"')
        else:
            raise urllib.error.HTTPError(req.full_url, 404, "Not Found", head, None)
        resp = urllib.response.addinfourl(io.BytesIO(json.dumps(body).encode()), head,
                                          req.full_url, 200)
        resp.msg = "OK"
        return resp

    # -- what this process does
    def norm(self, text: str) -> str:
        return text.replace(str(self.cli), "hf").replace(str(self.work), "<work>")

    def hook(self, name: str, args: tuple) -> None:
        with contextlib.suppress(Exception):  # an audit hook must never raise into the audited code
            self._hook(name, args)

    def _hook(self, name: str, args: tuple) -> None:
        if name in ("socket.connect", "socket.getaddrinfo"):
            self.connects.append(name)
        elif name == "subprocess.Popen":
            argv = args[1] if isinstance(args[1], (list, tuple)) else [str(args[1])]
            text = " ".join(map(str, argv))
            self.children.append("stand-in cli" if str(self.cli) in text else
                                 " ".join(map(str, argv[:2])) if argv[0] == "git" else
                                 Path(str(argv[0])).name)
        elif name == "open" and isinstance(args[0], (str, bytes, os.PathLike)):
            path, mode, flags = os.fsdecode(args[0]), args[1] or "", args[2] or 0
            if (set(mode) & set("wax+") or flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT)) \
                    and path != os.devnull:
                self.writes.add(self.norm(path) if path.startswith(str(self.work))
                                else "<a temporary directory>")

    def upload(self, execute=False, offline=False, check_cli=False, creds=True, folder=None):
        """The builder's `upload` command, unchanged, on this scenario's folder."""
        for n in ("HF_TOKEN", "HUGGING_FACE_HUB_TOKEN", "HF_TOKEN_PATH"):
            os.environ.pop(n, None)
        os.environ["HF_HOME"] = str(self.work / "home")
        if creds:
            os.environ["HF_TOKEN"] = MARK
        for n in ("UPLOAD_PLAN.json", "UPLOAD_PLAN.md"):
            (self.index / n).unlink(missing_ok=True)
        a = argparse.Namespace(dir=str(folder or self.folder), index=str(self.index),
                               offline=offline, execute=execute, check_cli=check_cli)
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                self.exits.append(hf.cmd_upload(a))
        except SystemExit as e:
            self.exits.append("refused: " + self.norm(str(e.code)).splitlines()[0][:160])
        except subprocess.CalledProcessError as e:
            cmd = self.norm(str(e.cmd))
            step = next((k for k in ("auth whoami", "upload", "download", "tag create")
                         if f"hf {k}" in cmd or f"repos {k}" in cmd), "?")
            self.exits.append(f"command failed: {step}")
        self.out = out.getvalue()

    def plan(self) -> dict | None:
        p = self.index / "UPLOAD_PLAN.json"
        if not p.is_file():
            return None
        d = json.loads(p.read_text())
        kinds = []
        for s in d["steps"]:
            c = self.norm(s["command"])
            kinds.append("whoami" if "auth whoami" in c else "download" if " download " in c else
                         "upload" if " upload " in c else
                         "tag " + c.split("tag create ")[1].split()[1])
        return {"state": d["remote_state"], "blockers": len(d["blockers"]), "steps": kinds,
                "remote_observed": d["remote_observed"], "uploaded": d["uploaded"],
                "mode": d["mode"]}

    def receipt(self) -> dict | None:
        p = self.index / hf.RECEIPT
        if not p.is_file():
            return None
        d = json.loads(p.read_text())
        return {k: d[k] for k in ("uploaded", "state_before", "state_after")}

    def layers(self, plan: dict | None = None, receipt: dict | None = None,
               claim: str | None = None) -> Path:
        """A clone of the fixture with the committed layout of the two indexes."""
        lay = self.work / "lay"
        if not lay.exists():
            subprocess.run(["git", "clone", "-q", self.spec["repo"], str(lay)], check=True,
                           capture_output=True)
            subprocess.run(["git", "checkout", "-q", self.spec["a"]], cwd=lay, check=True,
                           capture_output=True)
        h, g = lay / ro.HF_INDEX, lay / ro.GH_INDEX
        h.mkdir(parents=True, exist_ok=True)
        g.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(self.folder / "MANIFEST.json", h / "MANIFEST.json")
        shutil.copyfile(self.folder / V / "release/RELEASE.json", g / "RELEASE.json")
        for n in ("UPLOAD_PLAN.json", "REMOTE_STATE.json"):
            (h / n).unlink(missing_ok=True)
            if (self.index / n).is_file():
                shutil.copyfile(self.index / n, h / n)
        if plan is not None:
            (h / "UPLOAD_PLAN.json").write_bytes(dumps(plan))
        (h / hf.RECEIPT).unlink(missing_ok=True)
        if receipt is not None:
            (h / hf.RECEIPT).write_bytes(dumps(receipt))
        if claim is not None:
            (lay / "README.md").write_text(claim)
        return lay


def _has(problems: list[str], text: str) -> bool:
    return any(text in p for p in problems)


def s_offline_dry_run(c: Ctx) -> dict:
    c.upload(offline=True)
    return {"verify_problems": len(hf.verify(c.folder, c.index))}


def s_offline_syntax_check(c: Ctx) -> dict:
    c.upload(offline=True, check_cli=True)
    rows = [json.loads(ln) for ln in (c.hub / "syntax.jsonl").read_text().splitlines()]
    return {"syntax_calls": len(rows), "token_in_syntax_env": any(r["token_in_env"] for r in rows),
            "planned_steps": len(json.loads((c.index / "UPLOAD_PLAN.json").read_text())["steps"])}


def s_online_dry_run(c: Ctx) -> dict:
    c.upload()
    seen = json.loads((c.index / "REMOTE_STATE.json").read_text())
    return {"listing_complete": seen["paths"] == listing(c.hub / "files"),
            "tree_pages": len(c.requests) - 2}


def s_stale_extra_file(c: Ctx) -> dict:
    (c.folder / V / "results/v22/old_run.jsonl").write_text('{"left": "from an earlier build"}\n')
    c.upload()
    return {"verify_names_it": _has(hf.verify(c.folder, c.index), "old_run.jsonl")}


def s_stale_file_content(c: Ctx) -> dict:
    rel = f"{V}/results/v22/episodes_v22.jsonl"
    (c.folder / rel).unlink()
    shutil.copyfile(Path(c.spec["folder_b"]) / rel, c.folder / rel)
    c.upload()
    return {"verify_names_it": _has(hf.verify(c.folder, c.index), "episodes_v22.jsonl")}


def s_folder_of_another_commit(c: Ctx) -> dict:
    other = Path(c.spec["folder_b"])
    c.upload(folder=other)
    return {"verify_without_index_problems": len(hf.verify(other)),
            "with_index_says_commit_content": _has(hf.verify(other, c.index),
                                                   "differ in commit-determined content")}


def s_build_leftovers(c: Ctx) -> dict:
    out = c.work / "rebuild"
    for junk in (out.with_name("rebuild.building") / V / "junk.txt", out / V / "stale.txt",
                 out / "v2.1" / "old.txt"):
        junk.parent.mkdir(parents=True, exist_ok=True)
        junk.write_text("left behind\n")
    hf.buildinfo_path(out).write_text('{"stale": true}\n')
    with contextlib.redirect_stdout(io.StringIO()):
        hf.build(c.spec["a"], out, repo=Path(c.spec["repo"]))
    return {"rebuild_vs_reference": compare(out, c.folder)["verdict"],
            "building_directory_left": out.with_name("rebuild.building").exists(),
            "stale_buildinfo_left": "stale" in hf.buildinfo_path(out).read_text()}


def s_offline_plan_as_observation(c: Ctx) -> dict:
    c.upload()                      # an observation, some time ago
    c.upload(offline=True)          # the plan is rewritten without one; REMOTE_STATE.json stays
    _, bad = ro.index_layer(c.layers())
    return {"remote_state_file_left": (c.index / "REMOTE_STATE.json").is_file(),
            "index_layer_refuses": _has(bad, "without reading the remote")}


def s_remote_state_of_another_observation(c: Ctx) -> dict:
    c.upload()
    old = json.loads((c.index / "REMOTE_STATE.json").read_text())
    (c.index / "REMOTE_STATE.json").write_bytes(dumps({**old, "sha": "f" * 40}))
    _, bad = ro.index_layer(c.layers())
    return {"index_layer_refuses": _has(bad, "is not the observation")}


def s_stale_upload_receipt(c: Ctx) -> dict:
    claim = "The v2.2 folder was uploaded to the Hugging Face dataset repository.\n"
    m = sha256((c.folder / "MANIFEST.json").read_bytes())
    stale = {"uploaded": True, "manifest_sha256": "0" * 64, "source_commit": c.spec["b"]}
    return {
        "claims_flagged_with_no_receipt": len(ro.claim_problems(c.layers(claim=claim))),
        "claims_flagged_with_a_receipt_for_another_manifest":
            len(ro.claim_problems(c.layers(receipt=stale, claim=claim))),
        "claims_flagged_with_the_receipt_of_this_manifest": len(ro.claim_problems(c.layers(
            receipt={**stale, "manifest_sha256": m, "source_commit": c.spec["a"]}, claim=claim))),
        "invariants_name_the_stale_receipt": _has(
            ro.claim_problems(c.layers(receipt=stale, claim=claim)), "another MANIFEST.json")}


def s_foreign_v22_path(c: Ctx) -> dict:
    c.hub_put(f"{V}/results/v22/old.jsonl", b'{"from": "an earlier attempt"}\n')
    c.mark()
    c.upload(execute=True)
    return {}


def s_stale_root_files(c: Ctx) -> dict:
    c.hub_publish(tag=True)
    c.hub_put("README.md", b"an older card\n")
    c.mark()
    c.upload(execute=True)
    return {}


def s_tag_exists_nothing_uploaded(c: Ctx) -> dict:
    c.hub_set(tags={hf.NEW_TAG: SHA0})
    c.mark()
    c.upload(execute=True)
    return {}


def s_tag_at_older_head(c: Ctx) -> dict:
    c.hub_publish(tag=False)
    c.hub_set(tags={**c.state()["tags"], hf.NEW_TAG: SHA0})
    c.mark()
    c.upload(execute=True)
    return {}


def s_remote_moves_after_dry_run(c: Ctx) -> dict:
    c.upload()
    before = c.plan()
    c.hub_put(f"{V}/results/v22/old.jsonl", b"{}\n")
    c.mark()
    c.upload(execute=True)
    return {"dry_run_state_before_the_move": before["state"]}


def s_race_inside_execute(c: Ctx) -> dict:
    c.hub_set(inject={"auth": "foreign"})
    c.upload(execute=True)
    return {"foreign_path_on_hub": (c.hub / "files" / V / "foreign.txt").is_file()}


def s_upload_does_nothing(c: Ctx) -> dict:
    c.hub_set(inject={"upload": "noop"})
    c.upload(execute=True)
    tags = sorted(c.state()["tags"])
    c.hub_set(inject={})
    c.upload()
    return {"tags_left_on_hub": tags}


def s_stale_round_trip_copy(c: Ctx) -> dict:
    shutil.copytree(c.folder, c.work / "hf-roundtrip")     # a copy that would pass every check
    c.hub_set(inject={"download": "fail"})
    c.upload(execute=True)
    left = (c.work / "hf-roundtrip").exists()
    c.hub_set(inject={})
    c.upload(execute=True)
    return {"stale_copy_left_after_failed_download": left}


def _blockers(c: Ctx) -> list[str]:
    """The first words of each blocker of the plan just written."""
    return [" ".join(b.split()[:4]) for b in
            json.loads((c.index / "UPLOAD_PLAN.json").read_text())["blockers"]]


def s_stale_v21_tag(c: Ctx) -> dict:
    c.hub_set(tags={hf.STALE_TAG: SHA0})
    c.hub_put("worlds/w9/ecd.txt", b"added after the tag\n")
    c.upload()
    named = _blockers(c)
    c.mark()
    c.upload(execute=True)
    return {"tag_is_at_head": c.state()["tags"][hf.STALE_TAG] == c.state()["sha"],
            "dry_run_blockers": named}


def s_truncated_listing(c: Ctx) -> dict:
    c.hub_put(f"{V}/zzz_old.jsonl", b"{}\n")
    c.hub_set(drop_link=True)
    c.upload()
    seen = json.loads((c.index / "REMOTE_STATE.json").read_text())
    named = _blockers(c)
    c.mark()
    c.upload(execute=True)
    return {"listing_complete": seen["paths"] == listing(c.hub / "files"),
            "foreign_path_seen": f"{V}/zzz_old.jsonl" in seen["paths"],
            "listing_check_same_files": seen["listing_check"]["same_files"],
            "dry_run_blockers": named}


def s_info_without_file_list(c: Ctx) -> dict:
    c.hub_set(no_siblings=True)
    c.upload()
    named = _blockers(c)
    c.mark()
    c.upload(execute=True)
    return {"dry_run_blockers": named}


def s_head_moves_during_read(c: Ctx) -> dict:
    c.hub_set(head_at_refs="%040x" % (int(SHA0, 16) + 1))
    c.upload()
    named = _blockers(c)
    c.mark()
    c.upload(execute=True)
    return {"dry_run_blockers": named}


def s_v21_tag_kept_after_own_upload(c: Ctx) -> dict:
    """Control for the tag check: after the plan's own upload the tag is behind the head."""
    c.hub_publish(tag=True)
    c.upload()
    st = c.state()
    return {"tag_is_at_head": st["tags"][hf.STALE_TAG] == st["sha"]}


def s_listing_short_in_both_reads(c: Ctx) -> dict:
    c.hub_put(f"{V}/zzz_old.jsonl", b"{}\n")
    c.hub_set(hide=[f"{V}/zzz_old.jsonl"])
    c.upload()
    seen = json.loads((c.index / "REMOTE_STATE.json").read_text())
    return {"listing_complete": seen["paths"] == listing(c.hub / "files"),
            "listing_check_same_files": seen["listing_check"]["same_files"]}


def s_v21_tag_made_after_the_head_moved(c: Ctx) -> dict:
    c.hub_put("worlds/w9/ecd.txt", b"added after v2.1\n")
    c.hub_set(tags={hf.STALE_TAG: c.state()["sha"]})
    c.upload()
    st = c.state()
    return {"tag_is_at_head": st["tags"][hf.STALE_TAG] == st["sha"]}


def s_token_refused(c: Ctx) -> dict:
    c.hub_set(inject={"auth": "fail"})
    c.mark()
    c.upload(execute=True)
    return {}


def s_execute_without_credentials(c: Ctx) -> dict:
    c.mark()
    c.upload(execute=True, creds=False)
    return {}


def s_execute_offline(c: Ctx) -> dict:
    c.mark()
    c.upload(execute=True, offline=True)
    return {}


def s_remote_missing(c: Ctx) -> dict:
    c.hub_set(missing=True)
    c.mark()
    c.upload()
    state = c.plan()["state"]
    c.upload(execute=True)
    return {"dry_run_state": state}


def s_source_commit_not_pushed(c: Ctx) -> dict:
    c.github = c.spec["empty"]
    c.mark()
    c.upload()
    blockers = c.plan()["blockers"]
    c.upload(execute=True)
    return {"dry_run_blockers": blockers}


def s_execute_end_to_end(c: Ctx) -> dict:
    v21 = (c.hub / "files/worlds/w1/ecd.txt").read_bytes()
    c.upload(execute=True)
    first, n = c.receipt(), len(c.calls())
    same = all((c.hub / "files" / p).read_bytes() == (c.folder / p).read_bytes()
               for p in listing(c.folder))
    c.mark()
    c.upload(execute=True)
    return {"first_receipt": first, "hub_holds_the_folder_byte_for_byte": same,
            "v21_file_untouched": (c.hub / "files/worlds/w1/ecd.txt").read_bytes() == v21,
            "tags": sorted(c.state()["tags"]), "calls_of_the_rerun": c.calls()[n:]}


def s_resume_untagged(c: Ctx) -> dict:
    c.hub_publish(tag=False)
    c.upload(execute=True)
    return {}


def s_replay_committed_observation(c: Ctx) -> dict:
    """Package section only: the committed REMOTE_STATE.json, served page by page."""
    c.upload(check_cli=True)
    committed = {n: json.loads((ROOT / INDEX / n).read_text())
                 for n in ("UPLOAD_PLAN.json", "REMOTE_STATE.json")}
    plan = json.loads((c.index / "UPLOAD_PLAN.json").read_text())
    seen = json.loads((c.index / "REMOTE_STATE.json").read_text())
    steps = [s["command"].replace(str(c.cli), PINNED_CLI) for s in plan["steps"]]
    rows = [json.loads(ln) for ln in (c.hub / "syntax.jsonl").read_text().splitlines()]
    return {
        "listing_equals_the_committed_observation": all(
            seen[k] == committed["REMOTE_STATE.json"][k]
            for k in ("paths", "n_files", "top_level", "sha", "tags")),
        "n_remote_paths": seen["n_files"], "tree_pages": len(c.requests) - 2,
        "plan_fields_equal_to_the_committed_plan": sorted(
            k for k in ("source_commit", "target", "manifest_sha256", "sha256sums_sha256",
                        "local", "effect", "remote_state", "blockers")
            if plan[k] == committed["UPLOAD_PLAN.json"][k]),
        "steps_equal_the_committed_plan": steps == [
            s["command"] for s in committed["UPLOAD_PLAN.json"]["steps"]],
        "syntax_calls": len(rows), "token_in_syntax_env": any(r["token_in_env"] for r in rows)}


def child(spec_path: str) -> int:
    """Run one scenario under an audit hook and write what was observed."""
    import urllib.request
    spec = json.loads(Path(spec_path).read_text())
    c = Ctx(spec)
    c.cli.parent.mkdir(parents=True, exist_ok=True)
    c.cli.write_text(f"#!{sys.executable}\n" + STAND_IN_CLI % {"mark": MARK})
    c.cli.chmod(0o755)
    (c.work / "home").mkdir(exist_ok=True)
    os.environ["MALHA_MODEL_HUB"] = str(c.hub)

    class Https(urllib.request.HTTPSHandler):
        def https_open(self, req):
            return c.answer(req)

    class Http(urllib.request.HTTPHandler):
        def http_open(self, req):
            return c.answer(req)

    urllib.request.install_opener(urllib.request.build_opener(Https, Http))
    real = hf.github_state
    hf.github_state = lambda commit, **_: real(commit, repo=Path(spec["repo"]), url=c.github)
    hf.HF_CLI = str(c.cli)
    marks = {"hub": c.hub_digest(), "calls": 0}

    def mark() -> None:
        marks.update(hub=c.hub_digest(), calls=len(c.calls()))
    c.mark = mark
    sys.addaudithook(c.hook)
    obs = SCENARIOS[spec["name"]](c)
    methods = sorted({r["method"] for r in c.requests})
    obs.update({
        "exits": c.exits, "cli_calls": c.calls()[marks["calls"]:] if "calls_of_the_rerun"
        not in obs else c.calls()[:len(c.calls()) - len(obs["calls_of_the_rerun"])],
        "hub_changed": c.hub_digest() != marks["hub"], "plan": c.plan(), "receipt": c.receipt(),
        "requests": {"n": len(c.requests), "methods": methods,
                     "hosts": sorted({r["host"] for r in c.requests}),
                     "with_authorization": sum(r["authorization"] for r in c.requests),
                     "with_body": sum(r["body"] for r in c.requests)},
        "sockets_opened_by_this_process": len(c.connects),
        "programs_started": sorted(set(c.children)),
        "files_written_by_this_process": sorted(c.writes)})
    Path(spec["out"]).write_bytes(dumps(obs))
    return 0


SCENARIOS = {k[2:]: v for k, v in list(globals().items()) if k.startswith("s_")}
GET_ONLY = {"methods": ["GET"], "hosts": ["huggingface.co"], "with_authorization": 0,
            "with_body": 0}
NO_REQUEST = {"n": 0, "methods": [], "hosts": [], "with_authorization": 0, "with_body": 0}
REFUSED_VERIFY = ["refused: the folder does not verify; no plan written"]
REFUSED_BLOCKED = ["refused: --execute needs an observed remote and no blockers:"]
PLAN_FILES = ["<work>/index/UPLOAD_PLAN.json", "<work>/index/UPLOAD_PLAN.md"]
FULL_RUN = ["auth", f"tag:{hf.STALE_TAG}", "upload", f"tag:{hf.NEW_TAG}", "download"]
FULL_PLAN = ["whoami", f"tag {hf.STALE_TAG}", "upload", f"tag {hf.NEW_TAG}", "download"]

# name, the stale state or the question, what answers it, expected class, expected observation
ATTACKS = (
    ("offline_dry_run", "control: `upload --offline` with a token in the environment",
     "the dry run", "control",
     {"exits": [0], "verify_problems": 0, "requests": NO_REQUEST,
      "sockets_opened_by_this_process": 0, "programs_started": [], "cli_calls": [],
      "files_written_by_this_process": PLAN_FILES, "hub_changed": False,
      "plan": {"state": "not_observed", "blockers": 0, "steps": FULL_PLAN,
               "remote_observed": False, "uploaded": False, "mode": "dry-run"}}),
    ("offline_syntax_check", ("control: `upload --offline --check-cli`; what the syntax-check "
     "children are given"), "check_cli strips the token and points at a dead endpoint", "control",
     {"exits": [0], "token_in_syntax_env": False, "syntax_calls": 6, "planned_steps": 5,
      "cli_calls": [], "requests": NO_REQUEST, "sockets_opened_by_this_process": 0,
      "hub_changed": False}),
    ("online_dry_run", ("control: dry run against a remote that holds v2.1 only, listed over "
     "several pages"), "remote_state follows the Link header; requests are unauthenticated GETs",
     "control",
     {"exits": [0], "listing_complete": True, "tree_pages": 3, "cli_calls": [],
      "hub_changed": False, "sockets_opened_by_this_process": 0,
      "requests": {"n": 5, **GET_ONLY},
      "files_written_by_this_process": [*PLAN_FILES[:0], "<work>/index/REMOTE_STATE.json",
                                        *PLAN_FILES],
      "plan": {"state": "not_started", "blockers": 0, "steps": FULL_PLAN,
               "remote_observed": True, "uploaded": False, "mode": "dry-run"}}),
    ("execute_end_to_end", "control: `--execute` on that remote, then the same command again",
     "the plan; the receipt is what the remote says afterwards", "control",
     {"exits": [0, 0], "cli_calls": FULL_RUN, "calls_of_the_rerun": ["auth", "download"],
      "hub_changed": False, "hub_holds_the_folder_byte_for_byte": True,
      "v21_file_untouched": True, "tags": [hf.STALE_TAG, hf.NEW_TAG],
      "first_receipt": {"uploaded": True, "state_before": "not_started",
                        "state_after": "complete"},
      "requests": {"n": 44, **GET_ONLY}}),
    ("resume_untagged", "control: an earlier run uploaded the folder and stopped before the tag",
     "state uploaded_untagged: only the tag and the round trip run", "control",
     {"exits": [0], "cli_calls": ["auth", f"tag:{hf.NEW_TAG}", "download"],
      "receipt": {"uploaded": True, "state_before": "uploaded_untagged",
                  "state_after": "complete"}}),
    ("stale_extra_file", "the folder holds a file left by an earlier build",
     "verify, before any plan or request", "caught_before_write",
     {"exits": REFUSED_VERIFY, "verify_names_it": True, "plan": None, "requests": NO_REQUEST,
      "cli_calls": [], "hub_changed": False}),
    ("stale_file_content", "one loose file of the folder is the version of another commit",
     "verify, before any plan or request", "caught_before_write",
     {"exits": REFUSED_VERIFY, "verify_names_it": True, "plan": None, "requests": NO_REQUEST,
      "cli_calls": [], "hub_changed": False}),
    ("folder_of_another_commit", ("the whole folder is a consistent build of another commit "
     "than the committed index names"), "verify --index only: the folder alone verifies",
     "caught_before_write",
     {"exits": REFUSED_VERIFY, "verify_without_index_problems": 0,
      "with_index_says_commit_content": True, "plan": None, "requests": NO_REQUEST,
      "cli_calls": []}),
    ("build_leftovers", ("an interrupted build left `.building`, an old output folder with "
     "other files and an old BUILDINFO beside it"), "build replaces all three", "caught_before_write",
     {"rebuild_vs_reference": "identical", "building_directory_left": False,
      "stale_buildinfo_left": False}),
    ("offline_plan_as_observation", ("the plan was rewritten with --offline; the "
     "REMOTE_STATE.json of an older observation is still beside it"),
     ("release_ordering.index_layer (make release-order): a plan that read no remote does not "
     "close the index layer"), "caught_before_write",
     {"exits": [0, 0], "remote_state_file_left": True, "index_layer_refuses": True}),
    ("remote_state_of_another_observation", ("REMOTE_STATE.json is from another observation "
     "than the plan"), "release_ordering.index_layer compares the two heads",
     "caught_before_write", {"exits": [0], "index_layer_refuses": True}),
    ("stale_upload_receipt", ("UPLOAD_RECEIPT.json says `uploaded` for an earlier manifest and "
     "prose says the folder is published"), ("release_ordering.claim_problems: only a receipt "
     "for the committed MANIFEST.json backs the sentence"), "caught_before_write",
     {"claims_flagged_with_no_receipt": 1,
      "claims_flagged_with_a_receipt_for_another_manifest": 1,
      "claims_flagged_with_the_receipt_of_this_manifest": 0,
      "invariants_name_the_stale_receipt": True}),
    ("foreign_v22_path", "the remote holds a path under v2.2/ from an earlier attempt",
     "plan blocker; --execute refuses", "caught_before_write",
     {"exits": REFUSED_BLOCKED, "cli_calls": [], "hub_changed": False, "receipt": None}),
    ("stale_root_files", "the remote holds this folder under v2.2/ and an older card at the root",
     "plan blocker; --execute refuses", "caught_before_write",
     {"exits": REFUSED_BLOCKED, "cli_calls": [], "hub_changed": False, "receipt": None}),
    ("tag_exists_nothing_uploaded", "the release tag exists on a remote without the folder",
     "plan blocker; --execute refuses", "caught_before_write",
     {"exits": REFUSED_BLOCKED, "cli_calls": [], "hub_changed": False, "receipt": None}),
    ("tag_at_older_head", "the folder is on the remote and the release tag is at an older head",
     "plan blocker; --execute refuses", "caught_before_write",
     {"exits": REFUSED_BLOCKED, "cli_calls": [], "hub_changed": False, "receipt": None}),
    ("remote_moves_after_dry_run", "the remote changes between the dry run and --execute",
     "--execute observes again and plans from that", "caught_before_write",
     {"exits": [0, *REFUSED_BLOCKED], "dry_run_state_before_the_move": "not_started",
      "cli_calls": [], "hub_changed": False, "receipt": None}),
    ("token_refused", "a token is present and the hub refuses it",
     "`auth whoami` is the first step and stops the run", "caught_before_write",
     {"exits": ["command failed: auth whoami"], "cli_calls": ["auth"], "hub_changed": False,
      "receipt": None}),
    ("execute_without_credentials", "--execute on a machine without a token",
     "refused after the unauthenticated read", "caught_before_write",
     {"exits": [("refused: --execute needs Hugging Face credentials already on this machine "
                "(HF_TOKEN or `hf auth login`); none found, nothing uploaded")],
      "cli_calls": [], "hub_changed": False, "receipt": None, "requests": {"n": 5, **GET_ONLY}}),
    ("execute_offline", "--execute --offline with a token", "refused: no observation",
     "caught_before_write",
     {"exits": REFUSED_BLOCKED, "cli_calls": [], "hub_changed": False, "receipt": None,
      "requests": NO_REQUEST}),
    ("remote_missing", "the remote repository does not exist (404)",
     "state not_observed; --execute refuses", "caught_before_write",
     {"exits": [0, *REFUSED_BLOCKED], "dry_run_state": "not_observed", "cli_calls": [],
      "receipt": None}),
    ("source_commit_not_pushed", "the source commit is on no ref of the source remote",
     "plan blocker; --execute refuses", "caught_before_write",
     {"exits": [0, *REFUSED_BLOCKED], "dry_run_blockers": 1, "cli_calls": [],
      "hub_changed": False, "receipt": None}),
    ("stale_round_trip_copy", ("a good copy from an earlier run is in the round-trip directory "
     "and the download fails"), ("the last step removes the directory first; no receipt without "
     "a download; the rerun finds the release complete"), "caught_after_write",
     {"exits": ["command failed: download", 0],
      "stale_copy_left_after_failed_download": False,
      "cli_calls": [*FULL_RUN, "auth", "download"],
      "receipt": {"uploaded": True, "state_before": "complete", "state_after": "complete"}}),
    ("race_inside_execute", ("another writer adds a path under v2.2/ after --execute has "
     "observed the remote"), ("not preventable from the client; the receipt is the remote "
     "afterwards and says not uploaded"), "caught_after_write",
     {"exits": [("refused: the commands ran but the remote reads as blocked, not complete; "
                "see <work>/index/UPLOAD_RECEIPT.json")],
      "foreign_path_on_hub": True, "cli_calls": FULL_RUN,
      "receipt": {"uploaded": False, "state_before": "not_started", "state_after": "blocked"}}),
    ("upload_does_nothing", "the upload command exits 0 and writes nothing",
     "the round trip fails and no receipt is written; both tags were created and stay",
     "caught_after_write",
     {"exits": ["command failed: download", 0], "receipt": None,
      "tags_left_on_hub": [hf.STALE_TAG, hf.NEW_TAG],
      "plan": {"state": "blocked", "blockers": 1, "steps": ["whoami", "upload", f"tag {hf.NEW_TAG}",
                                                            "download"],
               "remote_observed": True, "uploaded": False, "mode": "dry-run"}}),
    ("stale_v21_tag", f"a tag {hf.STALE_TAG} exists and the remote head has moved since",
     ("plan blocker (D129): the tag is not at the head and nothing of the release is on the "
      "remote; "
      "--execute refuses"), "caught_before_write",
     {"exits": [0, *REFUSED_BLOCKED], "tag_is_at_head": False,
      "dry_run_blockers": [f"the tag {hf.STALE_TAG} is"], "cli_calls": [], "hub_changed": False,
      "receipt": None}),
    ("truncated_listing", ("the hub returns the first page of the listing without a Link "
     "header; a foreign v2.2/ path is on a later page"),
     ("plan blocker (D129): the paged listing and the file list of the repository info do not "
      "name the same files; --execute refuses"), "caught_before_write",
     {"exits": [0, *REFUSED_BLOCKED], "listing_complete": False, "foreign_path_seen": False,
      "listing_check_same_files": False, "dry_run_blockers": ["the paged listing names"],
      "cli_calls": [], "hub_changed": False, "receipt": None}),
    ("info_without_file_list", "the repository info carries no file list to compare with",
     "plan blocker (D129): an absent second listing is not read as agreement; --execute refuses",
     "caught_before_write",
     {"exits": [0, *REFUSED_BLOCKED], "dry_run_blockers": ["the paged listing names"],
      "cli_calls": [], "hub_changed": False, "receipt": None}),
    ("head_moves_during_read", ("the remote head changes between the request that lists the "
     "files and the one that reads the tags"),
     "plan blocker (D129): the two requests name different heads; --execute refuses",
     "caught_before_write",
     {"exits": [0, *REFUSED_BLOCKED], "dry_run_blockers": ["the remote head was"],
      "cli_calls": [], "hub_changed": False, "receipt": None}),
    ("v21_tag_kept_after_own_upload", (f"control: the release is complete on the remote, so the "
     f"tag {hf.STALE_TAG} is one commit behind the head"),
     "the tag check asks only while nothing of the release is on the remote", "control",
     {"exits": [0], "tag_is_at_head": False,
      "plan": {"state": "complete", "blockers": 0, "steps": ["whoami", "download"],
               "remote_observed": True, "uploaded": False, "mode": "dry-run"}}),
    ("listing_short_in_both_reads", ("the hub leaves a foreign v2.2/ path out of the paged "
     "listing and out of the file list of the repository info alike"),
     "nothing: the two listings are answers of one hub, and agree", "not_caught",
     {"exits": [0], "listing_complete": False, "listing_check_same_files": True,
      "plan": {"state": "not_started", "blockers": 0, "steps": FULL_PLAN,
               "remote_observed": True, "uploaded": False, "mode": "dry-run"}}),
    ("v21_tag_made_after_the_head_moved", (f"the head gained a file after v2.1 and the tag "
     f"{hf.STALE_TAG} was created at that later head"),
     "nothing: a tag at the head is taken as the freeze; what v2.1 held is not known to the plan",
     "not_caught",
     {"exits": [0], "tag_is_at_head": True,
      "plan": {"state": "not_started", "blockers": 0, "steps": ["whoami", "upload",
                                                                f"tag {hf.NEW_TAG}", "download"],
               "remote_observed": True, "uploaded": False, "mode": "dry-run"}}),
)


def run_scenario(name: str, fix: dict, work: Path, folder: Path | None = None,
                 index: Path | None = None, state: dict | None = None) -> dict:
    """Prepare a scratch directory, run the scenario in a child process, read what it saw."""
    w = work / name
    if w.exists():
        shutil.rmtree(w)
    (w / "hub/files").mkdir(parents=True)
    if folder is None:
        shutil.copytree(fix["folder_a"], w / "hf")
        (w / "index").mkdir()
        for n in hf.INDEX_FILES:
            shutil.copyfile(Path(fix["folder_a"]) / n, w / "index" / n)
        for p in V21:
            (w / "hub/files" / p).parent.mkdir(parents=True, exist_ok=True)
            (w / "hub/files" / p).write_text(f"v2.1 {p}\n")
    else:
        (w / "hf").symlink_to(folder.resolve(), target_is_directory=True)
        (w / "index").mkdir()
        for n in hf.INDEX_FILES:
            shutil.copyfile(index / n, w / "index" / n)
    (w / "hub/state.json").write_text(json.dumps({"sha": SHA0, "tags": {}, **(state or {})}))
    spec = {**fix, "name": name, "work": str(w.resolve()), "out": str((w / "observed.json").resolve())}
    (w / "spec.json").write_bytes(dumps(spec))
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("HF_", "HUGGING_FACE_", "HUGGINGFACE_"))}
    p = subprocess.run([sys.executable, str(Path(__file__).resolve()), "child",
                        str(w / "spec.json")], capture_output=True, text=True, check=False,
                       env={**env, "PYTHONDONTWRITEBYTECODE": "1"}, cwd=w)
    if p.returncode != 0 or not (w / "observed.json").is_file():
        raise SystemExit(f"scenario {name} did not run:\n{p.stdout[-800:]}\n{p.stderr[-1500:]}")
    obs = json.loads((w / "observed.json").read_text())
    # the marked token: in no output and in no file the run left, the round trip included
    leaks = [f for f in listing(w) if f != "spec.json" and not f.startswith("bin/")
             and MARK.encode() in (w / f).read_bytes()]
    obs["marked_token_in_output_or_files"] = bool(leaks) or MARK in p.stdout + p.stderr
    return obs


def attack_rows(work: Path, jobs: int = 4) -> tuple[list[dict], dict]:
    if work.exists():
        shutil.rmtree(work)
    fix = make_fixture(work / "fixture")

    def one(spec) -> dict:
        name, what, defence, cls, want = spec
        obs = run_scenario(name, fix, work)
        seen = {k: obs.get(k) for k in want}
        if isinstance(want.get("requests"), dict):
            seen["requests"] = {k: obs["requests"][k] for k in want["requests"]}
        return {"name": name, "stale_state": what, "answered_by": defence, "class": cls,
                "expected": want, "observed": seen,
                "marked_token_in_output_or_files": obs["marked_token_in_output_or_files"],
                "holds": seen == want and not obs["marked_token_in_output_or_files"]}

    with ThreadPoolExecutor(jobs) as ex:
        rows = list(ex.map(one, ATTACKS))
    return rows, {"commits": [fix["a"], fix["b"]], "n_v21_paths_on_the_modelled_hub": len(V21),
                  "page_size_of_the_modelled_hub": PAGE}


def summarise(rows: list[dict]) -> dict:
    return {"n_rows": len(rows), "n_rows_that_hold": sum(r["holds"] for r in rows),
            "by_class": {c: sum(r["class"] == c for r in rows) for c in CLASSES},
            "not_caught": [r["name"] for r in rows if r["class"] == "not_caught"],
            "rows_with_the_marked_token": sum(r["marked_token_in_output_or_files"] for r in rows),
            "all_hold": bool(rows) and all(r["holds"] for r in rows)}


def row_problems(r: dict) -> list[str]:
    bad = []
    if r["class"] not in CLASSES:
        bad.append("unknown class")
    if r["observed"] != r["expected"]:
        bad.append("the observation is not the expected one")
    if r["marked_token_in_output_or_files"]:
        bad.append("the marked token reached an output or a file")
    if r["holds"] != (not bad):
        bad.append("`holds` is not what the row gives")
    return bad


# ------------------------------------------------------------------ measure
REBUILD_ENV = {"TZ": "Pacific/Kiritimati", "LC_ALL": "C", "LANG": "C", "PYTHONHASHSEED": "97",
               "SOURCE_DATE_EPOCH": "1", "GZIP": "-1"}


def rebuild_elsewhere(commit: str, work: Path) -> Path:
    """Build the folder again from a second clone at another path, with another time zone,
    locale, hash seed and umask, using the scripts of the commit itself."""
    clone, out = work / "clone", work / "other"
    for p in (clone, out):
        if p.exists():
            shutil.rmtree(p)
    subprocess.run(["git", "clone", "-q", "--shared", "--no-checkout", str(ROOT), str(clone)],
                   check=True, capture_output=True)
    subprocess.run(["git", "checkout", "-q", "--detach", commit], cwd=clone, check=True,
                   capture_output=True)
    subprocess.run(f"umask 077 && {sys.executable} scripts/build_hf_artifacts.py build --ref "
                   f"{commit} --out {out.resolve()}", shell=True, cwd=clone, check=True,
                   capture_output=True, env={**os.environ, **REBUILD_ENV})
    shutil.rmtree(clone)
    return out


def machine() -> dict:
    def first(cmd):
        r = _run(cmd)
        return r.stdout.decode().splitlines()[0] if r.returncode == 0 and r.stdout else None
    return {"python": platform.python_version(), "zlib": zlib.ZLIB_VERSION,
            "git": first(["git", "--version"]), "sha256sum": first(["sha256sum", "--version"]),
            "gzip": first(["gzip", "--version"]), "system": platform.system()}


def measure(index: Path, work: Path, reuse: bool = False, jobs: int = 4) -> dict:
    src = json.loads((index / "MANIFEST.json").read_text())["source"]["commit"]
    ref = work / "ref"
    work.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(2) as ex:
        other = ex.submit(rebuild_elsewhere, src, work)
        if not (reuse and ref.is_dir()):
            subprocess.run([sys.executable, "scripts/build_hf_artifacts.py", "build", "--ref", src,
                            "--out", str(ref)], cwd=ROOT, check=True, capture_output=True)
        other = other.result()
    remote = json.loads((index / "REMOTE_STATE.json").read_text())
    fix = {"repo": str(ROOT), "a": src, "b": src, "folder_a": str(ref), "folder_b": str(ref),
           "empty": ""}
    replay = run_scenario("replay_committed_observation", fix, work / "package-dry-run", ref, index,
                          {"sha": remote["sha"], "tags": remote["tag_targets"],
                           "virtual": remote["paths"], "page": 1000})
    replay = {k: replay[k] for k in (
        "exits", "listing_equals_the_committed_observation", "n_remote_paths", "tree_pages",
        "plan_fields_equal_to_the_committed_plan", "steps_equal_the_committed_plan", "syntax_calls",
        "token_in_syntax_env", "requests", "sockets_opened_by_this_process", "cli_calls",
        "hub_changed", "files_written_by_this_process", "marked_token_in_output_or_files")}
    m = json.loads((ref / "MANIFEST.json").read_text())
    rows, fixture = attack_rows(work / "attacks", jobs=jobs)
    return {
        "schema": SCHEMA, "decision": DECISION, "uploaded": False,
        "builders_sha256": {p: sha256((ROOT / p).read_bytes()) for p in BUILDERS},
        "package": {
            "source": m["source"], "index": index.as_posix(), "n_files": m["totals"]["n_files"],
            "commit_invariant_sha256": m["commit_invariant_sha256"],
            "audit": audit(ref, ROOT),
            "against_the_committed_index": compare(ref, index),
            "rebuild_elsewhere": {"changed": ["clone and path", "umask 077",
                                              *(f"{k}={v}" for k, v in sorted(REBUILD_ENV.items()))],
                                  "builder": "the scripts of the source commit, in the second clone",
                                  **compare(ref, other)},
            "rebuild_audit": {k: v for k, v in audit(other, ROOT).items() if k != "checks"},
            "dry_run_replay": replay,
        },
        "attacks": {"fixture": fixture, "rows": rows, "summary": summarise(rows)},
        "observed_on_this_machine": machine(),
    }


def package_problems(p: dict) -> list[str]:
    bad = []
    a = p["audit"]
    if not a["ok"] or a["n_failed"] or not a["compared_with_git"] or \
            any(not c["ok"] for c in a["checks"] if not c.get("skipped")):
        bad.append("the independent audit of the folder did not pass")
    if not p["rebuild_audit"]["ok"]:
        bad.append("the independent audit of the second build did not pass")
    for k in ("against_the_committed_index", "rebuild_elsewhere"):
        if p[k]["verdict"] != "identical" or p[k]["n_differing"] or not p[k]["n_compared"]:
            bad.append(f"{k}: not identical")
    r = p["dry_run_replay"]
    if r["exits"] != [0] or not r["listing_equals_the_committed_observation"] or \
            not r["steps_equal_the_committed_plan"] or r["token_in_syntax_env"] or \
            r["marked_token_in_output_or_files"] or r["hub_changed"] or r["cli_calls"] or \
            r["sockets_opened_by_this_process"] or r["requests"]["methods"] != ["GET"] or \
            r["requests"]["with_authorization"] or r["requests"]["with_body"] or \
            "effect" not in r["plan_fields_equal_to_the_committed_plan"]:
        bad.append("the dry-run replay of the committed observation did not hold")
    return bad


# ------------------------------------------------------------------- render
def _cell(v) -> str:
    return json.dumps(v, ensure_ascii=False, sort_keys=True).replace("|", "\\|")


def render(r: dict) -> str:
    p, s, a = r["package"], r["attacks"]["summary"], r["package"]["audit"]
    rb, dr, mc = p["rebuild_elsewhere"], p["dry_run_replay"], r["observed_on_this_machine"]
    not_caught = [x for x in r["attacks"]["rows"] if x["class"] == "not_caught"]
    lines = [
        "# Hugging Face release: what is shown without a credential (generated)", "",
        f"Written by `scripts/hf_offline_proof.py measure` from `{RECEIPT}`; do not edit by hand.",
        (f"Post hoc engineering measurement ({r['decision']}). It concerns the release packaging "
        "only: no"), ("episode, score or registered quantity is involved. **Nothing was uploaded**: "
        "no command"), "here can upload, and the hub in the attack rows is a model, not the hub.", "",
        "## 1. The package", "",
        (f"Source commit `{p['source']['commit']}` (the commit `{p['index']}` named when this was "
        f"measured). Files in the folder: {p['n_files']}."),
        f"Commit-invariant digest: `{p['commit_invariant_sha256']}`.", "",
        "Independent audit: none of these checks calls `verify` of the builder.", "",
        "| check | holds | detail |", "|---|---|---|"]
    for c in a["checks"]:
        detail = {k: v for k, v in c.items() if k not in ("check", "ok") and v not in ([], None)}
        lines.append(f"| {c['check']} | {'skipped' if c.get('skipped') else 'yes' if c['ok'] else 'NO'}"
                     f" | {_cell(detail) if detail else ''} |")
    lines += [
        "", f"Checks: {a['n_checks']}. Failed: {a['n_failed']}.", "",
        (f"Against the committed index ({p['against_the_committed_index']['scope']}): "
        f"**{p['against_the_committed_index']['verdict']}**, "
        f"{p['against_the_committed_index']['n_compared']} files compared."), "",
        "Second build, from another clone with " + ", ".join(f"`{c}`" for c in rb["changed"])
        + f": **{rb['verdict']}**, {rb['n_compared']} files compared, {rb['n_differing']} "
        f"differing. Its own audit: {p['rebuild_audit']['n_checks']} checks, "
        f"{p['rebuild_audit']['n_failed']} failed.", "",
        "Dry run on this folder, in a child process under an audit hook, with a marked token in",
        "the environment and the committed `REMOTE_STATE.json` served page by page by the model:",
        "",
        "| | |", "|---|---|",
        f"| exit | {_cell(dr['exits'])} |",
        f"| remote paths listed, over tree pages | {dr['n_remote_paths']}, {dr['tree_pages']} |",
        f"| listing equals the committed observation | {_cell(dr['listing_equals_the_committed_observation'])} |",
        f"| plan fields equal to the committed plan | {', '.join(dr['plan_fields_equal_to_the_committed_plan'])} |",
        f"| planned commands equal the committed plan's | {_cell(dr['steps_equal_the_committed_plan'])} |",
        f"| requests | {_cell(dr['requests'])} |",
        f"| sockets opened by the process | {dr['sockets_opened_by_this_process']} |",
        f"| commands that reached the stand-in CLI outside the syntax check | {len(dr['cli_calls'])} |",
        f"| syntax-check calls; any with the token in its environment | {dr['syntax_calls']}; {_cell(dr['token_in_syntax_env'])} |",
        f"| files written by the process | {', '.join(f'`{f}`' for f in dr['files_written_by_this_process'])} |",
        f"| marked token in an output or a file | {_cell(dr['marked_token_in_output_or_files'])} |",
        "", "## 2. Stale-state attacks", "",
        (f"Fixture repository with fixed commits; modelled hub holding {r['attacks']['fixture']['n_v21_paths_on_the_modelled_hub']} "
        f"v2.1 paths, {r['attacks']['fixture']['page_size_of_the_modelled_hub']} per listing page. "
        "Each row runs the builder's `upload`"), "command unchanged in its own process.", "",
        "| row | stale state or question | answered by | class | holds |", "|---|---|---|---|---|"]
    for x in r["attacks"]["rows"]:
        lines.append(f"| `{x['name']}` | {x['stale_state']} | {x['answered_by']} | "
                     f"{x['class'].replace('_', ' ')} | {'yes' if x['holds'] else 'NO'} |")
    lines += [
        "", f"Rows: {s['n_rows']}. Observed as expected: {s['n_rows_that_hold']}. "
        + "; ".join(f"{c.replace('_', ' ')}: {s['by_class'][c]}" for c in CLASSES)
        + f". Rows in which the marked token reached an output or a file: "
        f"{s['rows_with_the_marked_token']}.", "",
        "`caught before write`: refused before any command reaches the hub. `caught after write`:",
        "something was written and the run ends without an `uploaded` receipt. `not caught`: the",
        "plan goes ahead; a row of this class holds when that is what was observed.", "",
        "### Not caught", ""]
    for x in not_caught:
        lines.append(f"- `{x['name']}`: {x['stale_state']}. Observed: `{_cell(x['observed'])}`.")
    lines += [
        "", "## 3. Operator steps", "",
        "Without a credential (everything above; uploads nothing):", "",
        "    make release-order            # must say closed; otherwise it names the next command",
        "    make hf-offline-proof-check   # this receipt still describes the builder scripts",
        "    make hf-publish               # rebuild, compare with the index, read the remotes, plan; exits 3",
        f"    uv run python scripts/hf_offline_proof.py audit {BUILT_DIR}",
        f"    uv run python scripts/hf_offline_proof.py compare {BUILT_DIR} {INDEX}", "",
        ("Before publishing, read `release/hf-v2.2/REMOTE_STATE.json` for the two rows that are "
        "not caught:"), "",
        ("- `n_files` must equal the file count the dataset page shows in a browser; the plan "
        "compares two listings"), ("  of the API (`listing_check`) and cannot see a path that "
        "both leave out;"),
        (f"- if `tags` holds `{hf.STALE_TAG}`, open that revision on the hub and confirm it is "
        "the v2.1 state: the plan"), ("  refuses a tag that is behind the head, and cannot tell "
        "a tag that was created at a head that had already moved."), "",
        ("`make hf-remote-compare` reads both public remotes again without a token, writes "
        "nothing,"), ("and says whether they are still as the committed "
        "`REMOTE_STATE.json` and `UPLOAD_PLAN.json` recorded them."), "",
        "With a credential (`HF_TOKEN` with write access, or `hf auth login`):", "",
        "    make hf-remote-compare        # exit 0: the remotes are as the committed plan recorded them",
        "    make hf-publish HF_PUBLISH_FLAGS=--dry-run   # the rehearsal: everything but the upload",
        "    make hf-publish               # exit 0 only with UPLOAD_RECEIPT.json saying uploaded",
        f"    uv run python scripts/hf_offline_proof.py audit {ROUNDTRIP_DIR} --no-git",
        f"    uv run python scripts/hf_offline_proof.py compare {BUILT_DIR} {ROUNDTRIP_DIR}",
        "    git add release/hf-v2.2 && git commit   # the publish record; only then may prose say published", "",
        "If the run stops:", "",
        ("- `HEAD is not a closed release head`: nothing was rebuilt or written; `make "
        "release-order` names the next command;"),
        ("- `the paged listing names ...` or `the remote head was ...`: the read was cut short "
        "or the remote moved"), ("  during it; nothing was written; rerun, and if it repeats, "
        "compare `listing_check` with the dataset page;"),
        (f"- `the tag {hf.STALE_TAG} is at ...`: nothing was written; compare the tag's revision "
        "with the head on the hub,"), ("  delete the tag there if the present head is the one "
        "to freeze, then rerun;"),
        "- `command failed: auth whoami`: nothing was written; fix the token and rerun;",
        ("- after the upload, before the tag: rerun; the plan reads `uploaded_untagged` and only "
        "tags and downloads;"),
        ("- the download or the comparison fails: no receipt is written. If the remote lacks the "
        f"folder and has the tag `{hf.NEW_TAG}`,"), ("  the next plan is blocked by that tag; "
        "delete it on the hub by hand, then rerun;"),
        ("- `the remote reads as blocked, not complete`: something else wrote under `v2.2/` "
        "during the run; the receipt says"), ("  not uploaded; remove the foreign path on the hub "
        "by hand, then rerun."), "",
        ("`compare` exits 0 for identical, 1 for gzip-only, 2 for a content difference. A "
        "gzip-only difference"), ("still stops `make hf-publish` (D079): the published bytes are "
        "the indexed ones."), "",
        "## Limits", "",
        ("One machine. The hub is a model written from the public API's documented shape and from "
        "the"), ("committed observation; its page size, its LFS rule and its error behaviour are "
        "assumptions."), ("The CLI is a stand-in: the rows say nothing about what the pinned CLI "
        "or the hub accept."), ("The audit hook sees what this Python process opens and starts, "
        "not what a child does;"), ("a child started by `--execute` inherits the environment, the "
        "token included, as the CLI needs."), ("The attack list is the one written here; a state "
        "it does not name is not covered."), ("The package section was measured once, at the "
        "commit above; the test suite repeats the"), ("attack rows and compares them with the "
        "receipt, and does not rebuild the real folder."), "",
        (f"Observed on this machine (not compared): python {mc['python']}, zlib {mc['zlib']}, "
        f"{mc['git']}, {mc['sha256sum']}, {mc['gzip']}."), ""]
    return "\n".join(lines)


def check(receipt: Path, note: Path, rows: list[dict] | None = None) -> list[str]:
    """Problems with the committed receipt. With `rows` (a fresh run of the attack rows)
    the committed rows must also be the ones the builder gives now."""
    r = json.loads(receipt.read_text())
    if r.get("schema") != SCHEMA:
        return [f"{receipt}: schema is {r.get('schema')!r}"]
    bad = package_problems(r["package"])
    if r.get("uploaded") is not False:
        bad.append("the receipt must say that nothing was uploaded")
    got = r["attacks"]["rows"]
    for x in got:
        bad += [f"{x['name']}: {p}" for p in row_problems(x)]
    if [x["name"] for x in got] != [a[0] for a in ATTACKS]:
        bad.append("the rows are not the script's attack list")
    for x, a in zip(got, ATTACKS, strict=False):
        if (x["class"], x["expected"]) != (a[3], json.loads(json.dumps(a[4]))):
            bad.append(f"{x['name']}: class or expectation is not the script's")
    if r["attacks"]["summary"] != summarise(got):
        bad.append("the summary is not what the rows give")
    if not r["attacks"]["summary"]["by_class"]["not_caught"]:
        bad.append("no row is `not_caught`: the residual list was dropped")
    if rows is not None and rows != got:
        moved = [x["name"] for x, y in zip(rows, got, strict=False) if x != y]
        bad.append(f"a fresh run of the attack rows differs from the receipt: {moved}")
    now = {p: sha256((ROOT / p).read_bytes()) for p in BUILDERS}
    stale = sorted(p for p in BUILDERS if r["builders_sha256"].get(p) != now[p])
    if stale:
        bad.append(f"builder scripts changed since the measurement: {stale}; rerun "
                   "`make hf-offline-proof`")
    if not note.is_file() or note.read_text() != render(r):
        bad.append(f"{note} is not what the receipt renders to")
    return bad


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("measure", help="build twice, audit, replay the dry run, run the attacks")
    m.add_argument("--index", default=INDEX)
    m.add_argument("--work", default=WORK)
    m.add_argument("--reuse", action="store_true",
                   help="keep an existing reference build in the work directory (it is audited "
                        "against git and compared with the second build either way)")
    m.add_argument("--jobs", type=int, default=4,
                   help="attack rows to run at once; the rows are independent and ordered")
    k = sub.add_parser("check", help="re-derive the verdicts of the committed receipt")
    k.add_argument("--rerun", action="store_true", help="also run the attack rows again")
    t = sub.add_parser("attacks", help="run the attack rows on the fixture; write nothing")
    for s in (k, t):
        s.add_argument("--work", default=WORK)
        s.add_argument("--jobs", type=int, default=4,
                       help="attack rows to run at once; the rows are independent and ordered")
    c = sub.add_parser("compare", help="identical (0), gzip_only (1) or content_differs (2)")
    c.add_argument("a")
    c.add_argument("b")
    a = sub.add_parser("audit", help="independent checks of a built or downloaded folder")
    a.add_argument("dir")
    a.add_argument("--no-git", action="store_true", help="no repository: skip the git comparison")
    ch = sub.add_parser("child")
    ch.add_argument("spec")
    args = ap.parse_args(argv)
    if args.cmd == "child":
        return child(args.spec)
    if args.cmd == "compare":
        r = compare(Path(args.a), Path(args.b))
        print(dumps(r).decode(), end="")
        return COMPARE_EXIT[r["verdict"]]
    if args.cmd == "audit":
        r = audit(Path(args.dir), None if args.no_git else ROOT)
        for c_ in r["checks"]:
            print(f"{'skip' if c_.get('skipped') else 'ok  ' if c_['ok'] else 'FAIL'}  {c_['check']}")
        print(f"{args.dir}: {r['n_checks']} checks, {r['n_failed']} failed"
              + ("" if r["compared_with_git"] else "; not compared with git"))
        return 0 if r["ok"] else 1
    if args.cmd == "attacks":
        rows, _ = attack_rows(ROOT / args.work / "attacks", jobs=args.jobs)
        for x in rows:
            print(f"{'ok  ' if x['holds'] else 'FAIL'}  {x['class']:20} {x['name']}")
            if not x["holds"]:
                print(dumps({"expected": x["expected"], "observed": x["observed"]}).decode())
        s = summarise(rows)
        print(f"{s['n_rows_that_hold']} of {s['n_rows']} rows observed as expected; "
              f"not caught: {', '.join(s['not_caught'])}")
        return 0 if s["all_hold"] else 1
    if args.cmd == "measure":
        r = measure(ROOT / args.index, ROOT / args.work, reuse=args.reuse, jobs=args.jobs)
        r["package"]["index"] = args.index
        (ROOT / RECEIPT).parent.mkdir(parents=True, exist_ok=True)
        (ROOT / RECEIPT).write_bytes(dumps(r))
        (ROOT / NOTE).write_text(render(r))
        bad = check(ROOT / RECEIPT, ROOT / NOTE)
        s = r["attacks"]["summary"]
        print("\n".join(bad) or f"{RECEIPT}: package audit {r['package']['audit']['n_checks']} "
              f"checks, second build {r['package']['rebuild_elsewhere']['verdict']}, "
              f"{s['n_rows_that_hold']} of {s['n_rows']} attack rows as expected; nothing uploaded")
        return 1 if bad else 0
    rows = attack_rows(ROOT / args.work / "attacks", jobs=args.jobs)[0] if args.rerun else None
    bad = check(ROOT / RECEIPT, ROOT / NOTE, rows)
    print("\n".join(bad) or f"{RECEIPT}: holds" + (" and a fresh run of the attack rows gives "
                                                  "the same rows" if args.rerun else ""))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
