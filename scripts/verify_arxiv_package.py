"""Verify the arXiv source package independently of the script that builds it.

`scripts/package_arxiv.py` chooses the files and checks its own output. This
script trusts none of that. It builds the package twice in separate processes,
then inspects the tarball with its own code:

  * the two builds are byte-identical;
  * every member is a regular file with a plain relative ASCII name, and every
    member except the built `malha.bbl` is byte-identical to the file tracked
    under `paper/` at HEAD, with a clean working tree for those paths;
  * extracted into an empty directory with `refs.bib` removed, pdfLaTeX
    (`-recorder`, the shipped `.bbl`, no bibtex) exits 0; the set of files it
    read from that directory is exactly the package minus `refs.bib`, so nothing
    is missing and nothing unused rides along;
  * the log has no error, no undefined or multiply-defined reference or
    citation, no rerun request and no overfull box; the PDF text has no PENDING
    box and no `??`;
  * a second extraction, with `refs.bib` and bibtex, reproduces the shipped
    `malha.bbl` byte for byte;
  * tectonic, when present, compiles the same extraction to the same page count;
  * the text of the standalone PDF equals the text of the committed
    `paper/malha.pdf`.

No number of the paper is read, written or compared here; nothing is uploaded.

    uv run python scripts/verify_arxiv_package.py            # verify, write the manifest
    uv run python scripts/verify_arxiv_package.py --check    # verify, fail if the manifest differs
    uv run python scripts/verify_arxiv_package.py --static   # no TeX: manifest vs tracked files only
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PAPER = REPO / "paper"
MANIFEST = PAPER / "arxiv" / "MANIFEST.json"
MAIN = "malha.tex"
BUILT = "malha.bbl"
NAME = re.compile(r"[A-Za-z0-9_.\-]+(/[A-Za-z0-9_.\-]+)*")
BAD_LOG = (
    ("LaTeX error", re.compile(r"^! ", re.MULTILINE)),
    ("undefined reference or citation", re.compile(r"(Reference|Citation) `[^']*'.*undefined")),
    ("undefined references", re.compile(r"There were undefined (references|citations)")),
    ("multiply-defined label", re.compile(r"multiply[- ]defined")),
    ("rerun request", re.compile(r"Rerun to get|Label\(s\) may have changed")),
    ("overfull box", re.compile(r"^Overfull \\[hv]box", re.MULTILINE)),
    ("missing file", re.compile(r"File `[^']*' not found")),
)


class Failure(Exception):
    pass


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def run(cmd: list[str], cwd: Path, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=False, cwd=cwd, env=env, capture_output=True,
                          text=True, errors="replace")


def git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], check=False, cwd=REPO, capture_output=True)


def tracked_bytes(rel: str) -> bytes:
    r = git("show", f"HEAD:paper/{rel}")
    if r.returncode != 0:
        raise Failure(f"paper/{rel} is in the package but not tracked at HEAD")
    return r.stdout


def members(tarball: Path) -> dict[str, bytes]:
    out: dict[str, bytes] = {}
    with tarfile.open(tarball) as tar:
        for m in tar.getmembers():
            if not m.isfile():
                raise Failure(f"{m.name}: not a regular file")
            if not NAME.fullmatch(m.name) or ".." in m.name.split("/"):
                raise Failure(f"{m.name}: not a plain relative ASCII name")
            if m.name in out:
                raise Failure(f"{m.name}: listed twice")
            if (m.mtime, m.uid, m.gid, m.uname, m.gname) != (0, 0, 0, "", ""):
                raise Failure(f"{m.name}: carries a timestamp or an owner")
            out[m.name] = tar.extractfile(m).read()
    return out


def extract(files: dict[str, bytes], d: Path, skip: tuple[str, ...] = ()) -> None:
    for rel, data in files.items():
        if rel in skip:
            continue
        (d / rel).parent.mkdir(parents=True, exist_ok=True)
        (d / rel).write_bytes(data)


def pdflatex(d: Path, passes: int) -> None:
    for _ in range(passes):
        r = run(["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "-recorder", MAIN], d)
        if r.returncode != 0:
            raise Failure(f"pdflatex exited {r.returncode} in a clean directory:\n{r.stdout[-1500:]}")


def read_from_cwd(d: Path) -> set[str]:
    """Files pdfLaTeX opened for reading under d, from the -recorder file list."""
    pwd, seen = None, set()
    for line in (d / "malha.fls").read_text(errors="replace").splitlines():
        kind, _, path = line.partition(" ")
        if kind == "PWD":
            pwd = Path(path)
        elif kind == "INPUT":
            p = Path(path)
            p = p if p.is_absolute() else (pwd or d) / p
            try:
                seen.add(p.resolve().relative_to(d.resolve()).as_posix())
            except ValueError:
                continue
    return seen


def check_log(log: str, engine: str) -> None:
    for what, pat in BAD_LOG:
        if pat.search(log):
            raise Failure(f"{engine} log: {what}")


def pdf_text(pdf: Path) -> str:
    r = run(["pdftotext", str(pdf), "-"], pdf.parent)
    if r.returncode != 0:
        raise Failure(f"pdftotext failed on {pdf}")
    return r.stdout


def pages(pdf: Path) -> int:
    m = re.search(r"Pages:\s+(\d+)", run(["pdfinfo", str(pdf)], pdf.parent).stdout)
    if not m:
        raise Failure(f"pdfinfo gave no page count for {pdf}")
    return int(m.group(1))


def check_text(text: str, engine: str) -> None:
    if "PENDING" in text:
        raise Failure(f"{engine} PDF contains a PENDING box")
    if "??" in text:
        raise Failure(f"{engine} PDF contains '??'")


def version(cmd: list[str]) -> str:
    out = run(cmd, REPO).stdout.strip().splitlines()
    return out[0].strip() if out else "unknown"


def package_section(files: dict[str, bytes], tarball: bytes) -> dict:
    return {
        "main": MAIN,
        "built_member": BUILT,
        "tarball_sha256": sha256(tarball),
        "tarball_bytes": len(tarball),
        "files": {rel: {"sha256": sha256(data), "bytes": len(data)}
                  for rel, data in sorted(files.items())},
    }


def static_check() -> int:
    """No TeX: the committed manifest still describes the tracked paper sources."""
    if not MANIFEST.exists():
        print(f"{MANIFEST.relative_to(REPO)} is missing; run scripts/verify_arxiv_package.py")
        return 1
    stale = []
    for rel, rec in json.loads(MANIFEST.read_text())["package"]["files"].items():
        if rel == BUILT:
            continue
        p = PAPER / rel
        if not p.exists() or sha256(p.read_bytes()) != rec["sha256"]:
            stale.append(rel)
    if stale:
        print("paper/arxiv/MANIFEST.json is stale for: " + ", ".join(stale)
              + "\nrerun: uv run python scripts/verify_arxiv_package.py")
        return 1
    print("arxiv manifest matches the paper sources in the tree")
    return 0


def verify(tmp: Path) -> dict:
    need = [t for t in ("pdflatex", "bibtex", "pdftotext", "pdfinfo") if not shutil.which(t)]
    if need:
        raise Failure("cannot verify without " + ", ".join(need))

    builds = []
    for i in (1, 2):
        out = tmp / f"build{i}.tar.gz"
        r = run([sys.executable, str(REPO / "scripts" / "package_arxiv.py"), "--out", str(out)], REPO)
        if r.returncode != 0:
            raise Failure(f"package_arxiv.py failed:\n{r.stdout[-1500:]}{r.stderr[-1500:]}")
        builds.append(out.read_bytes())
    if builds[0] != builds[1]:
        raise Failure("two builds of the package differ")
    files = members(tmp / "build1.tar.gz")

    if MAIN not in files or BUILT not in files or "refs.bib" not in files:
        raise Failure("package lacks malha.tex, malha.bbl or refs.bib")
    dirty = git("status", "--porcelain", "--", *[f"paper/{rel}" for rel in files if rel != BUILT])
    if dirty.stdout.strip():
        raise Failure("paper sources differ from HEAD:\n" + dirty.stdout.decode())
    for rel, data in files.items():
        if rel != BUILT and data != tracked_bytes(rel):
            raise Failure(f"{rel}: package bytes differ from paper/{rel} at HEAD")

    # 1. what arXiv does with a shipped .bbl: pdfLaTeX only, nothing but the package
    a = tmp / "from_bbl"
    a.mkdir()
    extract(files, a, skip=("refs.bib",))
    pdflatex(a, 3)
    log = (a / "malha.log").read_text(errors="replace")
    check_log(log, "pdflatex")
    text = pdf_text(a / "malha.pdf")
    check_text(text, "pdflatex")
    read = read_from_cwd(a) & set(files)
    expected = set(files) - {"refs.bib"}
    if read != expected:
        raise Failure(f"files shipped but never read: {sorted(expected - read)}; "
                      f"read but not shipped: {sorted(read - expected)}")
    stray = sorted(p.relative_to(a).as_posix() for p in a.rglob("*")
                   if p.is_file() and p.relative_to(a).as_posix() not in files
                   and p.suffix not in {".aux", ".log", ".out", ".fls", ".pdf", ".toc"})
    if stray:
        raise Failure(f"compile wrote unexpected files: {stray}")
    n_pdflatex = pages(a / "malha.pdf")

    # 2. the shipped .bbl is what bibtex makes of the shipped refs.bib
    b = tmp / "from_bib"
    b.mkdir()
    extract(files, b, skip=(BUILT,))
    pdflatex(b, 1)
    r = run(["bibtex", "malha"], b)
    if r.returncode != 0:
        raise Failure(f"bibtex failed:\n{r.stdout[-1500:]}")
    if (b / BUILT).read_bytes() != files[BUILT]:
        raise Failure("bibtex on the shipped refs.bib does not reproduce the shipped malha.bbl")
    pdflatex(b, 3)
    check_log((b / "malha.log").read_text(errors="replace"), "pdflatex+bibtex")
    if pdf_text(b / "malha.pdf") != text:
        raise Failure("PDF text differs between the .bbl build and the bibtex build")

    # 3. a second engine
    n_tectonic = None
    if shutil.which("tectonic"):
        c = tmp / "tectonic"
        c.mkdir()
        extract(files, c)
        r = run(["tectonic", "--keep-logs", MAIN], c)
        if r.returncode != 0:
            raise Failure(f"tectonic failed:\n{r.stderr[-1500:]}")
        tlog = (c / "malha.log").read_text(errors="replace")
        for what, pat in BAD_LOG[:5]:
            if pat.search(tlog):
                raise Failure(f"tectonic log: {what}")
        check_text(pdf_text(c / "malha.pdf"), "tectonic")
        n_tectonic = pages(c / "malha.pdf")
        if n_tectonic != n_pdflatex:
            raise Failure(f"page counts differ: pdflatex {n_pdflatex}, tectonic {n_tectonic}")

    # 4. the committed PDF is this source
    committed = PAPER / "malha.pdf"
    same_text = pdf_text(committed) == text
    if not same_text or pages(committed) != n_pdflatex:
        raise Failure("paper/malha.pdf is not the PDF this package compiles to "
                      "(text or page count differs); rebuild it")

    return {
        "schema": 1,
        "note": "Generated by scripts/verify_arxiv_package.py. Hashes of a source package "
                "that was built and compiled locally; nothing was submitted anywhere.",
        "package": package_section(files, builds[0]),
        "verification": {
            "deterministic_rebuild": True,
            "sources_equal_head": True,
            "files_read_equal_files_shipped": True,
            "bbl_reproduced_by_bibtex": True,
            "undefined_references": 0,
            "pending_boxes": 0,
            "pages_pdflatex": n_pdflatex,
            "pages_tectonic": n_tectonic,
            "committed_pdf_text_equal": same_text,
            "committed_pdf_sha256": sha256(committed.read_bytes()),
            "engines": {
                "pdflatex": version(["pdflatex", "--version"]),
                "bibtex": version(["bibtex", "--version"]),
                "tectonic": ("tectonic " + re.search(
                    r"\d+(\.\d+)+", version(["tectonic", "--version"])).group(0))
                if n_tectonic else None,
            },
        },
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="fail if the committed manifest differs")
    ap.add_argument("--static", action="store_true", help="no TeX: manifest vs tracked files")
    a = ap.parse_args(argv)
    if a.static:
        return static_check()
    try:
        with tempfile.TemporaryDirectory(prefix="malha-arxiv-verify-") as tmp:
            manifest = verify(Path(tmp))
    except Failure as e:
        print(f"FAIL: {e}")
        return 1
    text = json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    v = manifest["verification"]
    summary = (f"{len(manifest['package']['files'])} files, "
               f"sha256 {manifest['package']['tarball_sha256']}, "
               f"pdflatex {v['pages_pdflatex']} pages, tectonic {v['pages_tectonic']} pages")
    if a.check:
        if not MANIFEST.exists() or json.loads(MANIFEST.read_text())["package"] != manifest["package"]:
            print(f"FAIL: package differs from {MANIFEST.relative_to(REPO)} ({summary})")
            return 1
        print(f"ok, package equals the committed manifest: {summary}")
        return 0
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(text)
    print(f"ok, wrote {MANIFEST.relative_to(REPO)}: {summary}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
