"""Measure the Hugging Face folder across gzip implementations (D089).

D079 states that the folder is a function of the source commit and of the bytes
gzip writes, and that the fields which follow from gzip are declared in
`MANIFEST.json`. Until this script that was exercised only by changing the
compression level of one zlib on a small test repository. Here the folder is
built from one commit once per compressor: the release call, other settings
of the standard library, and whatever other implementations the machine has
(the `gzip` program, zlib-ng, ISA-L, the zlib of another Python). For each
build the script records what moved and checks that:

  * `verify` accepts the folder (it decompresses every archive and compares the
    tar stream with `tar_sha256`);
  * the `gzip` program, where present, decompresses every archive to the same
    tar digest (a decompressor that is not the one that built it);
  * `commit_invariant_sha256` equals the reference build's;
  * no file outside the declared `compressor_dependent_files` differs from the
    reference build, and the declared files that quote an archive all differ
    exactly when an archive does (an implementation may write some archives
    with the reference's bytes and others not);
  * `v2.2/release/RELEASE.json` differs only in the fields listed in
    `RELEASE_GZIP_FIELDS`, and the text files that quote an archive differ
    only in digits and digests, on the same lines;
  * `verify --index` against the reference build still fails when a byte
    differs, and names the difference as gzip-only.

The receipt separates what is a function of the commit (compared on a rerun)
from what was observed on this machine (compressor versions, archive sizes and
digests; never compared). `check` re-derives every verdict from the recorded
rows, requires the rendered note to match, and fails when the two builder
scripts are no longer the ones measured. It does not fail when the committed
index is rebuilt from a later commit with the same builder: the property
measured belongs to the builder, and the receipt names its commit.

    uv run python scripts/hf_cross_gzip.py measure [--ref <index commit>] [--other-python /usr/bin/python3]
    uv run python scripts/hf_cross_gzip.py check
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import importlib
import io
import json
import multiprocessing
import platform
import re
import shutil
import subprocess
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_hf_artifacts as hf

br = hf.br
ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "malha-hf-cross-gzip/1"
RECEIPT = "results/release/hf_cross_gzip.json"
NOTE = "docs/HF_CROSS_GZIP.md"
INDEX = "release/hf-v2.2"
WORK = "dist/hf-cross-gzip"
BUILDERS = ("scripts/build_release.py", "scripts/build_hf_artifacts.py",
            "scripts/hf_cross_gzip.py")
REFERENCE = "release-call"
# The only fields of v2.2/release/RELEASE.json allowed to differ between two
# builds of one commit ([] stands for any list position).
RELEASE_GZIP_FIELDS = ("bundles[].bytes", "bundles[].sha256", "snapshot.bytes",
                       "snapshot.sha256", "totals.archive_bytes")
TEXT_FILES = ("README.md", "SHA256SUMS", f"{hf.VERSION}/release/README.md",
              f"{hf.VERSION}/release/SHA256SUMS")
_OTHER_PY = ("import sys,gzip,io\nraw=sys.stdin.buffer.read()\nb=io.BytesIO()\n"
             "g=gzip.GzipFile(fileobj=b,mode='wb',compresslevel=9,mtime=0,filename='')\n"
             "g.write(raw);g.close();sys.stdout.buffer.write(b.getvalue())\n")


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def dumps(obj) -> bytes:
    return (json.dumps(obj, indent=1, sort_keys=True) + "\n").encode()


# ------------------------------------------------------------------ compressors
def _stdlib(level: int):
    def f(raw: bytes) -> bytes:
        buf = io.BytesIO()
        with gzip.GzipFile(fileobj=buf, mode="wb", compresslevel=level, mtime=0,
                           filename="") as gz:
            gz.write(raw)
        return buf.getvalue()
    return f


def _stdlib_strategy(strategy: int):
    def f(raw: bytes) -> bytes:  # wbits 31: a gzip container with a zeroed header
        c = zlib.compressobj(9, zlib.DEFLATED, 31, 9, strategy)
        return c.compress(raw) + c.flush()
    return f


def _gnu_gzip(raw: bytes) -> bytes:
    return subprocess.run(["gzip", "-9", "-n", "-c"], input=raw, check=True,
                          capture_output=True).stdout


def _gnu_gzip_id() -> dict | None:
    if not shutil.which("gzip"):
        return None
    first = subprocess.run(["gzip", "--version"], check=False, capture_output=True,
                           text=True).stdout.splitlines()[:1]
    return {"program": first[0].strip() if first else "gzip"}


def _module(name: str):
    try:
        return importlib.import_module(name)
    except ImportError:
        return None


def _zlib_ng(raw: bytes) -> bytes:
    return _module("zlib_ng.gzip_ng").compress(raw, compresslevel=9, mtime=0)


def _zlib_ng_id() -> dict | None:
    m = _module("zlib_ng.zlib_ng")
    return m and {"package": "zlib-ng " + _module("zlib_ng").__version__,
                  "library": "zlib-ng " + m.ZLIBNG_VERSION}


def _isal(raw: bytes) -> bytes:
    return _module("isal.igzip").compress(raw, compresslevel=3, mtime=0)


def _isal_id() -> dict | None:
    m = _module("isal")
    return m and {"package": "isal " + m.__version__, "library": "ISA-L " + m.ISAL_VERSION}


def other_python(exe: str) -> tuple | None:
    """A compressor that runs the release call under another interpreter."""
    try:
        ident = subprocess.run(
            [exe, "-c", ("import zlib,platform;print(platform.python_version());"
                        "print(zlib.ZLIB_RUNTIME_VERSION)")],
            check=True, capture_output=True, text=True).stdout.split()
    except (OSError, subprocess.CalledProcessError):
        return None

    def f(raw: bytes) -> bytes:
        return subprocess.run([exe, "-c", _OTHER_PY], input=raw, check=True,
                              capture_output=True).stdout
    return ("other-python", "the release call (gzip.GzipFile, level 9) under another interpreter",
            lambda: {"python": ident[0], "zlib": ident[1]}, f)


def _here() -> dict:
    return {"python": platform.python_version(), "zlib": zlib.ZLIB_RUNTIME_VERSION}


# name, what it is, identity (None: not on this machine), compress. The first
# four need nothing but the standard library and are measured on every machine.
COMPRESSORS = [
    (REFERENCE, "build_release.gz_bytes unchanged: gzip.GzipFile, level 9", _here, None),
    ("stdlib-level-1", "standard library zlib, level 1", _here, _stdlib(1)),
    ("stdlib-stored", "standard library zlib, level 0 (stored blocks, no compression)",
     _here, _stdlib(0)),
    ("stdlib-huffman-only", "standard library zlib, level 9, strategy Z_HUFFMAN_ONLY",
     _here, _stdlib_strategy(zlib.Z_HUFFMAN_ONLY)),
    ("gnu-gzip", "the gzip program, `gzip -9 -n` (its own deflate, not zlib)",
     _gnu_gzip_id, _gnu_gzip),
    ("zlib-ng", "zlib-ng through the zlib-ng Python package, level 9", _zlib_ng_id, _zlib_ng),
    ("isa-l", "Intel ISA-L through the isal Python package, level 3 (its highest)",
     _isal_id, _isal),
]


# ------------------------------------------------------------------ comparison
def tree(d: Path) -> dict[str, bytes]:
    return {p.relative_to(d).as_posix(): p.read_bytes() for p in sorted(d.rglob("*"))
            if p.is_file()}


def json_diff_paths(a, b, at: str = "") -> set[str]:
    """Key paths at which two JSON values differ, list positions written []."""
    if isinstance(a, dict) and isinstance(b, dict):
        out: set[str] = set()
        for k in set(a) | set(b):
            p = f"{at}.{k}" if at else k
            out |= {p} if (k in a) != (k in b) else json_diff_paths(a[k], b[k], p)
        return out
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return set().union(*(json_diff_paths(x, y, at + "[]") for x, y in zip(a, b)))
    return set() if a == b else {at}


_DIGITS = re.compile(r"[0-9a-f]{64}|\d[\d,.]*")


def text_diff(a: bytes, b: bytes) -> dict:
    """Lines that differ, and whether they differ in digits and digests only."""
    la, lb = a.decode().splitlines(), b.decode().splitlines()
    if len(la) != len(lb):
        return {"lines_differing": None, "digits_and_digests_only": False}
    pairs = [(x, y) for x, y in zip(la, lb) if x != y]
    return {"lines_differing": len(pairs),
            "digits_and_digests_only": all(_DIGITS.sub("#", x) == _DIGITS.sub("#", y)
                                           for x, y in pairs)}


def archives_of(d: Path, m: dict) -> list[dict]:
    names = sorted(f["path"] for f in m["release"]["files"] if f["path"].endswith(".tar.gz"))
    return [{"path": p, "bytes": (d / p).stat().st_size, "sha256": sha256((d / p).read_bytes())}
            for p in names]


def tar_digests(d: Path) -> dict[str, str]:
    rel = json.loads((d / hf.VERSION / "release/RELEASE.json").read_text())
    pre = f"{hf.VERSION}/release/"
    return {pre + x["archive"]: x["tar_sha256"] for x in (*rel["bundles"], rel["snapshot"])}


def gzip_program_agrees(d: Path, want: dict[str, str]) -> bool | None:
    """Whether `gzip -dc` gives each archive's `tar_sha256`. None: no such program."""
    if not shutil.which("gzip"):
        return None
    for p, digest in want.items():
        h = hashlib.sha256()
        with subprocess.Popen(["gzip", "-dc", str(d / p)], stdout=subprocess.PIPE) as proc:
            for chunk in iter(lambda: proc.stdout.read(1 << 20), b""):
                h.update(chunk)
        if proc.returncode != 0 or h.hexdigest() != digest:
            return False
    return True


_GZIP_ONLY = "differ only in gzip-dependent bytes"
_COMMIT_CONTENT = "differ in commit-determined content"


def verify_against(d: Path, ref: Path) -> tuple[list[str], str]:
    """One `verify --index` pass with the reference build standing in for the
    committed index: the problems of the folder by itself, and how the pass
    names the difference from the reference."""
    bad = hf.verify(d, ref)
    of_index = [p for p in bad if p.startswith(str(ref)) or _GZIP_ONLY in p or _COMMIT_CONTENT in p]
    own = [p for p in bad if p not in of_index]
    if not of_index:
        return own, "identical"
    return own, "gzip_only" if any(_GZIP_ONLY in p for p in of_index) else "commit_content"


def row_holds(r: dict) -> list[str]:
    """Why a recorded row does not support the D079 statement; empty means it does."""
    bad = []
    if r["verify_problems"]:
        bad.append("verify refused the folder")
    if not r["tar_sha256_equal_to_reference"]:
        bad.append("a tar digest differs from the reference build")
    if r["gzip_program_decompresses_to_tar_sha256"] is False:
        bad.append("the gzip program decompresses an archive to another tar digest")
    if not r["commit_invariant_equal_to_reference"]:
        bad.append("commit_invariant_sha256 differs from the reference build")
    declared, differing = set(r["declared_compressor_dependent_files"]), set(r["files_differing"])
    if not differing <= declared:
        bad.append("a file outside the declared gzip-dependent list differs")
    if r["n_archives_differing"] != sum(p.endswith(".tar.gz") for p in differing):
        bad.append("the archives counted as differing are not the archives listed as differing")
    quoting = {p for p in declared if not p.endswith(".tar.gz")}
    if (quoting <= differing) != bool(r["n_archives_differing"]) or \
            (differing and not r["n_archives_differing"]):
        bad.append("the files that quote an archive did not move with the archives")
    if not set(r["release_json_fields_differing"]) <= set(RELEASE_GZIP_FIELDS):
        bad.append("RELEASE.json differs outside the declared gzip fields")
    if not all(t["digits_and_digests_only"] for t in r["text_files"].values()):
        bad.append("a text file differs in more than digits and digests")
    want = "gzip_only" if r["files_differing"] else "identical"
    if r["index_comparison_with_reference"] != want:
        bad.append(f"verify --index against the reference build reports "
                   f"{r['index_comparison_with_reference']}, expected {want}")
    return bad


def summarise(rows: list[dict]) -> dict:
    return {
        "n_builds": len(rows),
        "n_builds_with_other_archive_bytes": sum(bool(r["n_archives_differing"]) for r in rows),
        "builds_with_identical_archives": [r["name"] for r in rows
                                           if not r["n_archives_differing"]],
        "n_rows_not_holding": sum(bool(row_holds(r)) for r in rows),
        "statement_holds_on_every_build": all(not row_holds(r) for r in rows),
    }


# ------------------------------------------------------------------ measure
class _CommitStepsOnce:
    """Run the steps that read only the commit once per measurement.

    Reading the tree and the two gate passes (the packaging checks of
    `build_release.py`, the key-shape and privacy scanners) are functions of
    the commit's blobs and never see a compressed byte, so their results are
    reused for every compressor. The tar streams, the compression, the release
    index, the manifest, `verify` and every comparison run again per build."""

    def __enter__(self):
        self.saved = (br.read_tree, br.gate, hf.gate)
        memo: dict = {}
        read_tree, br_gate, hf_gate = self.saved

        def once(key, f):
            if key not in memo:
                memo[key] = f()
            return json.loads(json.dumps(memo[key])) if key[0] != "tree" else memo[key]

        def key_of(pairs):
            return sha256("\0".join(f"{p}\0{sha256(d)}" for p, d in pairs).encode())

        br.read_tree = lambda ref, repo, everything=False: [
            dict(e) for e in once(("tree", ref, str(repo), everything),
                                  lambda: read_tree(ref, repo, everything))]
        br.gate = lambda entries: tuple(once(
            ("br", key_of((e["path"] + e["mode"], e["data"]) for e in entries)),
            lambda: br_gate(entries)))
        hf.gate = lambda files, repo: once(("hf", str(repo), key_of(files)),
                                           lambda: hf_gate(files, repo))
        return self

    def __exit__(self, *exc):
        br.read_tree, br.gate, hf.gate = self.saved


def measure(ref: str, work: Path, repo: Path = ROOT, extra: list[tuple] = (),
            index: Path | None = None, only: set[str] | None = None, jobs: int = 1) -> dict:
    """Build the folder once per compressor and compare each with the release
    call's. With `jobs` above one the builds run in forked workers; the rows
    are the same and in the same order."""
    with _CommitStepsOnce():
        return _measure(ref, work, repo, list(extra), index, only, jobs)


_JOBS: list[tuple] = []  # filled before the workers fork; compressors are not picklable


def _build_one(i: int) -> str | None:
    """Build one folder. Returns why the build stopped, or None."""
    _, _, _, compress, commit, d, repo, _ = _JOBS[i]
    original = br.gz_bytes
    br.gz_bytes = compress or original
    try:
        hf.build(commit, d, repo=repo)
    except SystemExit as e:  # a worker must return, not exit
        return str(e)
    finally:
        br.gz_bytes = original
    hf.buildinfo_path(d).unlink()  # machine description; not part of the measurement
    return None


def _row_one(i: int) -> dict:
    name, what, ident, _, _, d, _, ref_dir = _JOBS[i]
    t, ref_tree = tree(d), tree(ref_dir)
    m, ref_m = json.loads(t["MANIFEST.json"]), json.loads(ref_tree["MANIFEST.json"])
    rel_path = f"{hf.VERSION}/release/RELEASE.json"
    arch = archives_of(d, m)
    ref_arch = {a["path"]: a["sha256"] for a in archives_of(ref_dir, ref_m)}
    own_problems, against_reference = verify_against(d, ref_dir)
    return {
        "name": name, "what": what, "observed_identity": ident,
        "verify_problems": own_problems,
        "observed_archives": arch,
        "n_archives": len(arch),
        "n_archives_differing": sum(a["sha256"] != ref_arch[a["path"]] for a in arch),
        "tar_sha256_equal_to_reference": tar_digests(d) == tar_digests(ref_dir),
        "gzip_program_decompresses_to_tar_sha256": gzip_program_agrees(d, tar_digests(d)),
        "commit_invariant_sha256": m["commit_invariant_sha256"],
        "commit_invariant_equal_to_reference":
            m["commit_invariant_sha256"] == ref_m["commit_invariant_sha256"]
            and hf.commit_invariant(m) == hf.commit_invariant(ref_m),
        "declared_compressor_dependent_files": m["determinism"]["compressor_dependent_files"],
        "files_differing": sorted(p for p in set(t) | set(ref_tree)
                                  if t.get(p) != ref_tree.get(p)),
        "release_json_fields_differing": sorted(json_diff_paths(
            json.loads(t[rel_path]), json.loads(ref_tree[rel_path]))),
        "text_files": {p: text_diff(t[p], ref_tree[p]) for p in TEXT_FILES},
        "index_comparison_with_reference": against_reference,
    }


def _each(f, n: int, jobs: int) -> list:
    if jobs <= 1 or n <= 1:
        return [f(i) for i in range(n)]
    with multiprocessing.get_context("fork").Pool(min(jobs, n)) as pool:
        return pool.map(f, range(n), chunksize=1)


def _measure(ref: str, work: Path, repo: Path, extra: list[tuple],
             index: Path | None, only: set[str] | None, jobs: int) -> dict:
    commit = br.git("rev-parse", "--verify", f"{ref}^{{commit}}", repo=repo).decode().strip()
    work.mkdir(parents=True, exist_ok=True)
    absent = []
    ref_dir = work / REFERENCE
    del _JOBS[:]
    for name, what, identity, compress in [*COMPRESSORS, *extra]:
        if only is not None and name not in only and name != REFERENCE:
            absent.append({"name": name, "what": what, "reason": "not selected for this run"})
            continue
        ident = identity()
        if ident is None:
            absent.append({"name": name, "what": what, "reason": "not on this machine"})
            continue
        _JOBS.append((name, what, ident, compress, commit, work / name, repo, ref_dir))
    try:
        stopped = [f"{j[0]}: {why}" for j, why in
                   zip(_JOBS, _each(_build_one, len(_JOBS), jobs)) if why]
        if stopped:
            raise SystemExit("; ".join(stopped))
        rows = _each(_row_one, len(_JOBS), jobs)
        ref_tree = tree(ref_dir)
        ref_m = json.loads(ref_tree["MANIFEST.json"])
        commit_determined = {
            "commit_invariant_sha256": ref_m["commit_invariant_sha256"],
            "tar_sha256": tar_digests(ref_dir),
            "compressor_dependent_files": ref_m["determinism"]["compressor_dependent_files"],
            "n_folder_files": len(ref_tree),
        }
    finally:
        for j in _JOBS:
            for d in (j[5], j[5].with_name(j[5].name + ".building")):
                shutil.rmtree(d, ignore_errors=True)
            hf.buildinfo_path(j[5]).unlink(missing_ok=True)
        del _JOBS[:]
    out = {
        "schema": SCHEMA,
        "decision": "D089",
        "source": ref_m["source"],
        "builders_sha256": {p: sha256((ROOT / p).read_bytes()) for p in BUILDERS},
        "commit_determined": commit_determined,
        "release_gzip_fields_allowed": list(RELEASE_GZIP_FIELDS),
        "builds": rows,
        "not_measured": absent,
        "summary": summarise(rows),
    }
    if index is not None and (index / "MANIFEST.json").is_file():
        im = json.loads((index / "MANIFEST.json").read_text())
        out["committed_index_when_measured"] = {
            "path": index.as_posix() if not index.is_absolute() else index.name,
            "source_commit": im["source"]["commit"],
            "same_commit": im["source"]["commit"] == commit,
            "commit_invariant_equal": im.get("commit_invariant_sha256")
            == ref_m["commit_invariant_sha256"],
            "reference_build_reproduces_index_bytes": all(
                (index / n).read_bytes() == ref_tree[n] for n in hf.INDEX_FILES),
        }
    return out


def render(r: dict) -> str:
    s, c = r["summary"], r["commit_determined"]
    lines = [
        "# Hugging Face folder across gzip implementations (generated)", "",
        f"Written by `scripts/hf_cross_gzip.py measure` from `{RECEIPT}`; do not edit by hand.",
        "Post hoc engineering measurement (D089). It concerns the release packaging only: no",
        "episode, score or registered quantity is involved.", "",
        f"Source commit `{r['source']['commit']}`. The folder was built once per compressor from",
        "that commit; the first row is the release call and the reference for the others.", "",
        f"Commit-invariant digest of the reference build: `{c['commit_invariant_sha256']}`.",
        (f"Files in the folder: {c['n_folder_files']}; declared gzip-dependent: "
        f"{len(c['compressor_dependent_files'])}."), "",
        ("| build | observed on this machine | archives with other bytes | files differing | "
        "`verify` | tar digests | `gzip -dc` gives `tar_sha256` | invariant digest | "
        "RELEASE.json fields differing | against the reference as index |"),
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    yes = {True: "equal", False: "DIFFERS", None: "not run"}
    for b in r["builds"]:
        ident = ", ".join(f"{k} {v}" for k, v in sorted(b["observed_identity"].items()))
        lines.append(
            f"| `{b['name']}`: {b['what']} | {ident} | {b['n_archives_differing']} of "
            f"{b['n_archives']} | {len(b['files_differing'])} | "
            f"{'accepts' if not b['verify_problems'] else 'REFUSES'} | "
            f"{yes[b['tar_sha256_equal_to_reference']]} | "
            f"{yes[b['gzip_program_decompresses_to_tar_sha256']]} | "
            f"{yes[b['commit_invariant_equal_to_reference']]} | "
            f"{len(b['release_json_fields_differing'])} | "
            f"{b['index_comparison_with_reference'].replace('_', ' ')} |")
    lines += ["", (f"Builds: {s['n_builds']}. With archive bytes other than the reference: "
              f"{s['n_builds_with_other_archive_bytes']}. Rows on which a check failed: "
              f"{s['n_rows_not_holding']}.")]
    if s["builds_with_identical_archives"][1:]:
        lines += ["", "Same archive bytes as the reference, so no evidence about a differing gzip: "
                  + ", ".join(f"`{n}`" for n in s["builds_with_identical_archives"][1:]) + "."]
    if r["not_measured"]:
        lines += ["", "Not measured: "
                  + ", ".join(f"`{a['name']}` ({a['reason']})" for a in r["not_measured"]) + "."]
    ci = r.get("committed_index_when_measured")
    if ci:
        lines += ["", (f"Committed index `{ci['path']}` at measurement time: source commit "
                  f"`{ci['source_commit']}` ({'the commit measured' if ci['same_commit'] else 'another commit'}); "
                  f"invariant digest {yes[ci['commit_invariant_equal']]}; reference build "
                  f"{'reproduces' if ci['reference_build_reproduces_index_bytes'] else 'DOES NOT reproduce'} "
                  "its four files byte for byte.")]
    lines += [
        "", "## What a row checks", "",
        "A row holds when `verify` accepts the folder, every tar digest and the invariant digest",
        "equal the reference's, no file outside the declared gzip-dependent list differs, the",
        "declared files that quote an archive all differ exactly when an archive does,",
        "`RELEASE.json` differs only in "
        + ", ".join(f"`{f}`" for f in r["release_gzip_fields_allowed"]) + ",",
        "the text files that quote an archive differ only in digits and digests on the same",
        "lines, and `verify --index` against the reference build fails with the gzip-only",
        "message whenever a byte differs.", "",
        "## Limits", "",
        "One machine. Within one process the steps that read only the commit (reading the",
        "tree, the packaging, key-shape and privacy gates) run once and are reused; everything",
        "that touches a compressed byte runs per build. The compressors are the ones this machine had; the identity column is",
        "what each reported and is not compared on a rerun, and neither are the archive sizes",
        "and digests in the receipt. Agreement of archive bytes between two zlib builds is an",
        "observation about those two builds, not a guarantee. Nothing here was uploaded.",
        "`make hf-cross-gzip-check` re-derives the verdicts from the receipt and fails when",
        "the builder scripts are not the ones measured; it does not rebuild.", ""]
    return "\n".join(lines)


def check(receipt: Path, note: Path) -> list[str]:
    bad = []
    r = json.loads(receipt.read_text())
    if r.get("schema") != SCHEMA:
        return [f"{receipt}: schema is {r.get('schema')!r}"]
    for b in r["builds"]:
        bad += [f"{b['name']}: {p}" for p in row_holds(b)]
    if r["summary"] != summarise(r["builds"]):
        bad.append("summary is not what the rows give")
    if not r["builds"] or r["builds"][0]["name"] != REFERENCE:
        bad.append("the first build is not the release call")
    if r["summary"]["n_builds_with_other_archive_bytes"] == 0:
        bad.append("no build has archive bytes other than the reference: nothing was measured")
    c = r["commit_determined"]
    for b in r["builds"]:
        if b["commit_invariant_sha256"] != c["commit_invariant_sha256"] or \
                b["declared_compressor_dependent_files"] != c["compressor_dependent_files"]:
            bad.append(f"{b['name']}: commit-determined values differ from the receipt's")
    if r["release_gzip_fields_allowed"] != list(RELEASE_GZIP_FIELDS):
        bad.append("the allowed RELEASE.json fields are not the script's")
    now = {p: sha256((ROOT / p).read_bytes()) for p in BUILDERS}
    stale = sorted(p for p in BUILDERS if r["builders_sha256"].get(p) != now[p])
    if stale:
        bad.append(f"builder scripts changed since the measurement: {stale}; rerun `make hf-cross-gzip`")
    if not note.is_file() or note.read_text() != render(r):
        bad.append(f"{note} is not what the receipt renders to")
    return bad


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("measure")
    m.add_argument("--ref", help="commit to build; default: the committed index's source commit")
    m.add_argument("--index", default=INDEX)
    m.add_argument("--work", default=WORK)
    m.add_argument("--only", action="append", default=None,
                   help="measure only these compressors beside the reference (default: all)")
    m.add_argument("--jobs", type=int, default=1, help="builds to run at once")
    m.add_argument("--other-python", action="append", default=[],
                   help="another interpreter whose zlib compresses the same streams")
    for p in (m, sub.add_parser("check")):
        p.add_argument("--receipt", default=RECEIPT)
        p.add_argument("--note", default=NOTE)
    a = ap.parse_args()
    receipt, note = ROOT / a.receipt, ROOT / a.note
    if a.cmd == "measure":
        index = ROOT / a.index
        ref = a.ref or json.loads((index / "MANIFEST.json").read_text())["source"]["commit"]
        extra = []
        for exe in a.other_python:
            o = other_python(exe)
            if o is None:
                raise SystemExit(f"{exe}: not a runnable Python")
            extra.append(o)
        r = measure(ref, ROOT / a.work, extra=extra, index=Path(a.index),
                    only=set(a.only) if a.only else None, jobs=a.jobs)
        receipt.parent.mkdir(parents=True, exist_ok=True)
        receipt.write_bytes(dumps(r))
        note.write_text(render(r))
        print(f"wrote {a.receipt} and {a.note}: {json.dumps(r['summary'])}")
    bad = check(receipt, note)
    for p in bad:
        print("FAIL", p)
    if not bad:
        print(f"hf-cross-gzip: {a.receipt} holds")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
