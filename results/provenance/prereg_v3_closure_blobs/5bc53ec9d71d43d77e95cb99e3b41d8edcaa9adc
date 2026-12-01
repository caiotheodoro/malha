"""Build the arXiv source package for paper/malha.tex and verify it compiles standalone."""
from __future__ import annotations

import shutil
import subprocess
import tarfile
from pathlib import Path

ROOT = Path("paper")
OUTDIR = Path("/tmp/malha-arxiv-src")
OUT = Path("/tmp/malha-arxiv-src.tar.gz")


def main() -> None:
    if OUTDIR.exists():
        shutil.rmtree(OUTDIR)
    OUTDIR.mkdir(parents=True)
    for rel in ["malha.tex", "refs.bib"]:
        shutil.copy2(ROOT / rel, OUTDIR / rel)
    for sub in ("tables", "figures"):
        shutil.copytree(ROOT / sub, OUTDIR / sub)
    with tarfile.open(OUT, "w:gz") as tar:
        for p in sorted(OUTDIR.rglob("*")):
            if p.is_file():
                tar.add(p, arcname=p.relative_to(OUTDIR).as_posix())
    r = subprocess.run(["tectonic", "malha.tex"], check=False, cwd=OUTDIR, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stdout[-2000:])
        print(r.stderr[-2000:])
        raise SystemExit("standalone arXiv source compile failed")
    print(f"wrote {OUT} ({OUT.stat().st_size/1024:.0f} KiB); standalone compile ok")


if __name__ == "__main__":
    main()
