"""Export a slim source/analysis snapshot for immutable artifact release.

Large mutable evidence stores are intentionally excluded because they are released
separately as compressed archives: results/v2/pool, results/v2/traj, generated world
copies, and local training weights. The snapshot still contains code, paper source,
schemas/specs, decision logs, small result JSONLs, generated tables, and training
scripts/reports needed to audit the analysis pipeline.
"""
from __future__ import annotations

import tarfile
from pathlib import Path

OUT = Path("/tmp/malha-v21-source-snapshot.tar.gz")
TOP_FILES = {
    "AGENTS.md", "CITATION.cff", "CONTRACTS.md", "LICENSE", "Makefile",
    "PRE-REGISTRATION.md", "PRE-REGISTRATION-V2.md", "README.md", "llms.txt",
    "pyproject.toml", "taxonomy.json", "uv.lock", ".zenodo.json", ".gitignore",
}
INCLUDE_DIRS = ("src", "scripts", "tests", "paper", "docs", "data")
SKIP_PARTS = {".git", ".venv", "__pycache__", ".pytest_cache", ".ruff_cache"}


def keep(p: Path) -> bool:
    s = p.as_posix()
    parts = set(p.parts)
    if parts & SKIP_PARTS or not p.is_file():
        return False
    if s in TOP_FILES:
        return True
    if p.parts[0] in INCLUDE_DIRS:
        return True
    if s.startswith("training/"):
        return p.suffix in {".py", ".json", ".md"} and "adapter" not in s
    if s.startswith("results/"):
        if "/pool/" in s or s.startswith(("results/v2/traj/", "results/v2/train_pool/", "results/generated")):
            return False
        if s.startswith("results/v2/"):
            return p.suffix in {".json", ".jsonl", ".tex", ".png", ".pdf"}
        return p.suffix == ".json"
    return False


def main() -> None:
    files = sorted(p for p in Path(".").rglob("*") if keep(p))
    with tarfile.open(OUT, "w:gz") as tar:
        for p in files:
            tar.add(p, arcname=f"malha-v21-corrected/{p.as_posix()}")
    size = OUT.stat().st_size
    print(f"wrote {OUT} with {len(files)} files, {size/1024/1024:.1f} MiB")


if __name__ == "__main__":
    main()
