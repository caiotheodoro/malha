"""Shared Tesseract environment observation for validation and pool probes.

This module deliberately knows nothing about `results/ci/`: importing it must not make
pytest's session-wide conftest a client of the CI receipt slot. `repro_pool_env.py` keeps
the pool-check meaning of the observation; `validation_environment.py` keeps the validation
meaning. Both read the binary the same way here.
"""

from __future__ import annotations

import os
import re
import shutil
import stat
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
POOL = ROOT / "results" / "v22" / "pool"
LOCK = ROOT / "tools" / "tesseract5-linux-64.lock"
PINNED_REL = ".tools/tesseract5/bin/tesseract"
TESSERACT_ENV = "MALHA_TESSERACT_CMD"
LANG = "por"
VERSION_RE = re.compile(r"tesseract\s+v?(\d+\.\d+(?:\.\d+)?)")  # as src/malha/ocr/tesseract.py
LEPT_RE = re.compile(r"leptonica-(\d+\.\d+(?:\.\d+)?)")
DEFAULT_SLICES = ("confirmatory", "subtle")


def resolve(env: dict[str, str]) -> tuple[str | None, str]:
    """(binary, where it came from) exactly as the generator resolves it: the
    variable if set (None when it is not a file), else `tesseract` on PATH."""
    cmd = env.get(TESSERACT_ENV)
    if cmd:
        if not Path(cmd).is_file():
            return None, "env_not_a_file"
        pinned = (ROOT / PINNED_REL).resolve()
        return cmd, "pinned_install" if Path(cmd).resolve() == pinned else "caller_env"
    found = shutil.which("tesseract", path=env.get("PATH", ""))
    return (found, "path") if found else (None, "absent")


def command_output(cmd: list[str], env: dict[str, str]) -> str:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, check=False, env=env, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return r.stdout + r.stderr


def manifest_builds(slices=DEFAULT_SLICES) -> dict[str, list[str]]:
    import json

    return {
        s: list(
            json.loads((POOL / s / "POOL_MANIFEST.json").read_text()).get("tesseract_versions", [])
        )
        for s in slices
    }


def lock_pin() -> str | None:
    m = re.search(r"/tesseract-(\d+\.\d+\.\d+)-", LOCK.read_text()) if LOCK.exists() else None
    return m.group(1) if m else None


def shown(path: str | None) -> str | None:
    """A path as it may be committed: relative to the clone, or to HOME."""
    if path is None:
        return None
    p = Path(path)
    for base, label in ((ROOT, "<clone>"), (Path.home(), "<home>")):
        try:
            return f"{label}/{p.resolve().relative_to(base.resolve())}"
        except ValueError:
            continue
    return str(p)


def observe(env: dict[str, str] | None = None, slices=DEFAULT_SLICES) -> dict:
    """Everything a Tesseract classifier reads, and nothing it does not."""
    import os

    env = dict(os.environ if env is None else env)
    cmd, source = resolve(env)
    banner = command_output([cmd, "--version"], env) if cmd else ""
    langs_out = command_output([cmd, "--list-langs"], env) if cmd else ""
    v = VERSION_RE.search(banner)
    lept = LEPT_RE.search(banner)
    return {
        "resolution": f"${TESSERACT_ENV} if set, else `tesseract` on PATH "
        "(src/malha/ocr/tesseract.py)",
        "source": source,
        "env_var_set": bool(env.get(TESSERACT_ENV)),
        "binary": shown(cmd),
        "version": v.group(1) if v else None,
        "leptonica": lept.group(1) if lept else None,
        "languages": sorted(ln.strip() for ln in langs_out.splitlines()[1:] if ln.strip()),
        "manifest_builds": manifest_builds(slices),
        "lock_pin": lock_pin(),
        "pinned_install_present": (ROOT / PINNED_REL).is_file(),
    }


def runner(env: dict[str, str] | None = None) -> dict:
    """Hosted or local, from the variables GitHub sets on its runners."""
    env = os.environ if env is None else env
    if env.get("GITHUB_ACTIONS") == "true":
        keys = (
            "GITHUB_RUN_ID",
            "GITHUB_RUN_ATTEMPT",
            "GITHUB_WORKFLOW",
            "GITHUB_JOB",
            "GITHUB_SHA",
            "GITHUB_REF",
            "GITHUB_REPOSITORY",
            "RUNNER_OS",
            "ImageOS",
        )
        return {"kind": "github-actions", "github": {k: env.get(k) for k in keys}}
    return {"kind": "local", "github": None}


def fake_tesseract(path: Path, banner: str, langs: tuple[str, ...] = (), tsv: bool = False) -> Path:
    """A shell script that answers --version and --list-langs as told."""
    listing = "".join(f"echo {x}\n" for x in ("List of available languages:", *langs))
    ocr = (
        (
            "if [ $# -ge 2 ]; then printf "
            "'level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth"
            '\theight\tconf\ttext\n5\t1\t1\t1\t1\t1\t0\t0\t9\t9\t90\tx\n\' > "$2.tsv"; exit 0; fi\n'
        )
        if tsv
        else ""
    )
    path.write_text(
        "#!/bin/sh\n"
        f'if [ "$1" = --version ]; then echo "{banner}"; exit 0; fi\n'
        f'if [ "$1" = --list-langs ]; then\n{listing}exit 0; fi\n'
        f"{ocr}exit 1\n"
    )
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path
