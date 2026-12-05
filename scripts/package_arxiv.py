"""Build the arXiv source package for paper/malha.tex and verify it compiles standalone.

The package holds malha.tex, refs.bib, a pre-built malha.bbl and only the table
and figure files the source actually reads (commented lines are ignored), so a
stale or unused generated file cannot ride along. Inside those files, generated
macro definitions the source cannot use are omitted only in the staged package;
the independent verifier recomputes that rewrite and compares the compiled PDF
with the committed paper. A file the source names but the
tree lacks is fatal: the paper would print a PENDING box. The tarball is
extracted into an empty directory and compiled there with every engine found
(pdflatex + bibtex, which is what arXiv runs, and tectonic); a compile that
leaves an undefined reference or a PENDING box fails.

    uv run python scripts/package_arxiv.py [--out <file>]

Without --out the tarball goes to results/generated/arxiv/malha-arxiv-src.tar.gz
inside this checkout (ignored by git), not to a fixed path under /tmp that every
checkout and every user of the machine would share (docs/DECISIONS.md D106). The
file is written under a unique temporary name next to its destination and
renamed into place, so two runs at once cannot leave a mixed or truncated file.
"""
from __future__ import annotations

import argparse
import gzip
import io
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

import arxiv_macro_prune

REPO = Path(__file__).resolve().parent.parent
ROOT = REPO / "paper"
MAIN = "malha.tex"
DEFAULT_OUT = REPO / "results" / "generated" / "arxiv" / "malha-arxiv-src.tar.gz"
REF = re.compile(r"\{((?:tables|figures)/[A-Za-z0-9_.\-]+)\}")
EXT = {"tables": (".tex",), "figures": (".pdf", ".png", ".jpg")}


def uncommented(text: str) -> str:
    return "\n".join(re.sub(r"(?<!\\)%.*", "", line) for line in text.splitlines())


def referenced(tex: Path) -> list[str]:
    """Table and figure files named by the source, as paths relative to paper/."""
    out: set[str] = set()
    for ref in REF.findall(uncommented(tex.read_text())):
        if "#" in ref or ref.endswith("_x"):
            continue
        p = ROOT / ref
        if p.suffix and p.exists():
            out.add(ref)
            continue
        hits = [ref + e for e in EXT[ref.split("/")[0]] if (ROOT / (ref + e)).exists()]
        if not hits:
            raise SystemExit(f"{MAIN} names {ref} but paper/ has no such file")
        out.add(hits[0])
    return sorted(out)


def run(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd, check=False, cwd=cwd, capture_output=True, text=True, errors="replace"
    )


def pdflatex_build(d: Path, with_bibtex: bool) -> str:
    """Compile in d; returns the final log. Raises SystemExit on failure."""
    tex = ["pdflatex", "-interaction=nonstopmode", "-halt-on-error", MAIN]
    steps = [tex, ["bibtex", "malha"], tex, tex, tex] if with_bibtex else [tex, tex, tex]
    for cmd in steps:
        r = run(cmd, d)
        if r.returncode != 0:
            print(r.stdout[-3000:])
            raise SystemExit(f"{' '.join(cmd)} failed in {d}")
    return (d / "malha.log").read_text(errors="replace")


def check_log(log: str, engine: str) -> None:
    bad = [ln for ln in log.splitlines()
           if "undefined" in ln and ("Reference" in ln or "Citation" in ln)]
    if bad or "There were undefined references" in log:
        raise SystemExit(f"{engine}: undefined references/citations: {bad[:5]}")


def pdflatex_usable(tex: Path) -> tuple[bool, str]:
    """pdflatex + bibtex on PATH and every package the source loads installed."""
    if not (shutil.which("pdflatex") and shutil.which("bibtex") and shutil.which("kpsewhich")):
        return False, "pdflatex, bibtex or kpsewhich not on PATH"
    pkgs = sorted({n.strip() for m in re.findall(r"\\usepackage(?:\[[^\]]*\])?\{([^}]*)\}",
                                                 uncommented(tex.read_text()))
                   for n in m.split(",")})
    missing = [n for n in pkgs if not run(["kpsewhich", n + ".sty"], tex.parent).stdout.strip()]
    return (not missing), (f"this TeX installation lacks {', '.join(missing)}" if missing else "")


def tectonic_bbl(stage: Path) -> None:
    r = run(["tectonic", "--keep-intermediates", MAIN], stage)
    if r.returncode != 0 or not (stage / "malha.bbl").exists():
        print(r.stdout[-2000:], r.stderr[-2000:])
        raise SystemExit("tectonic could not build malha.bbl")


def write_tar(src: Path, files: list[str], out: Path) -> None:
    """Deterministic tar.gz: sorted names, fixed mtime/owner, no gzip timestamp."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for rel in sorted(files):
            info = tarfile.TarInfo(rel)
            data = (src / rel).read_bytes()
            info.size, info.mtime, info.mode = len(data), 0, 0o644
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            tar.addfile(info, io.BytesIO(data))
    out.parent.mkdir(parents=True, exist_ok=True)
    fd, part = tempfile.mkstemp(prefix=out.name + ".", suffix=".part", dir=out.parent)
    try:
        with os.fdopen(fd, "wb") as fh, \
                gzip.GzipFile(fileobj=fh, mode="wb", mtime=0, filename="") as gz:
            gz.write(buf.getvalue())
        os.chmod(part, 0o644)
        os.replace(part, out)                     # atomic on one filesystem
    finally:
        if os.path.exists(part):
            os.unlink(part)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default=str(DEFAULT_OUT),
                    help="default: results/generated/arxiv/ in this checkout")
    ap.add_argument("--keep", default=None, help="directory to leave the verified compile in")
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    files = [MAIN, "refs.bib"] + referenced(ROOT / MAIN)
    unused = sorted(p.relative_to(ROOT).as_posix()
                    for sub in ("tables", "figures") for p in (ROOT / sub).iterdir()
                    if p.is_file() and p.relative_to(ROOT).as_posix() not in files)
    have_pdflatex, why_not = pdflatex_usable(ROOT / MAIN)
    have_tectonic = bool(shutil.which("tectonic"))
    if not (have_pdflatex or have_tectonic):
        raise SystemExit("no TeX engine found (pdflatex+bibtex or tectonic)")

    with tempfile.TemporaryDirectory(prefix="malha-arxiv-") as tmp:
        stage = Path(tmp) / "stage"
        for rel in files:
            (stage / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / rel, stage / rel)
        # Packaging-only, output-invariant cleanup: generated macro files in the
        # paper are complete families, while the arXiv source carries only the
        # definitions this source can use.  The independent verifier recomputes
        # the rewrite and the compile compares the PDF with the committed one.
        prune_report = arxiv_macro_prune.prune_staged_tree(stage, main=MAIN)
        # the .bbl arXiv will use, built from the staged files only
        if have_pdflatex:
            pdflatex_build(stage, with_bibtex=True)
        else:
            tectonic_bbl(stage)
        files.append("malha.bbl")
        write_tar(stage, files, out)

        engines = []
        if have_pdflatex:
            d = Path(tmp) / "pdflatex"
            d.mkdir()
            with tarfile.open(out) as tar:
                tar.extractall(d, filter="data")
            (d / "refs.bib").unlink()            # the shipped .bbl must be enough
            log = pdflatex_build(d, with_bibtex=False)
            check_log(log, "pdflatex")
            pages = re.search(r"Output written on malha\.pdf \((\d+) pages", log)
            engines.append(f"pdflatex from .bbl ({pages.group(1) if pages else '?'} pages)")
            if a.keep:
                shutil.copytree(d, a.keep, dirs_exist_ok=True)
        if have_tectonic:
            d = Path(tmp) / "tectonic"
            d.mkdir()
            with tarfile.open(out) as tar:
                tar.extractall(d, filter="data")
            r = run(["tectonic", "--keep-logs", MAIN], d)
            if r.returncode != 0:
                print(r.stdout[-2000:], r.stderr[-2000:])
                raise SystemExit("standalone tectonic compile failed")
            check_log((d / "malha.log").read_text(errors="replace"), "tectonic")
            pages = (run(["pdfinfo", "malha.pdf"], d).stdout if shutil.which("pdfinfo") else "")
            pages = re.search(r"Pages:\s+(\d+)", pages)
            engines.append(f"tectonic ({pages.group(1) if pages else '?'} pages)")
        for d in (Path(tmp) / "pdflatex", Path(tmp) / "tectonic"):
            if d.exists() and shutil.which("pdftotext"):
                txt = run(["pdftotext", "malha.pdf", "-"], d).stdout
                if "PENDING" in txt or "??" in txt:
                    raise SystemExit(f"{d.name}: PDF contains a PENDING box or '??'")

    print(f"wrote {out} ({out.stat().st_size / 1024:.0f} KiB, {len(files)} files); "
          f"standalone compile ok: {', '.join(engines)}")
    if not have_pdflatex:
        print(f"NOT verified with pdflatex: {why_not}")
    print(f"left out, not read by {MAIN}: {unused or 'nothing'}")
    print(f"generated macro definitions in the package: {prune_report['retained']} retained, "
          f"{prune_report['pruned']} unused omitted")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
