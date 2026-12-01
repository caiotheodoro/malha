"""Write generated files so that a reader, or a stopped build, never finds half of one.

docs/DECISIONS.md D115. `Path.write_text` truncates the file and then writes; a
build stopped in between leaves an empty or short file under a tracked name. The
two functions here write the new bytes to a sibling file first and put it in place
with `os.replace`, which on one filesystem is a single rename.

    write_atomic(path, data)     one file
    commit(files)                several files: every one is written in full next
                                 to its target before the first target is replaced

What `commit` gives, and what it does not:

  * A failure while the new bytes are prepared (phase 1: disk full, an error, a
    signal that raises) leaves every target as it was, and removes the siblings.
  * Each target is at every moment either its old bytes or its new bytes.
  * It is not one transaction over several files. Phase 2 is one rename per file,
    in sorted order; a process killed inside that loop leaves the first files new
    and the rest old. Running the build again converges, since every writer is a
    function of its inputs. The window is the renames, not the computation.
  * A process killed outright (SIGKILL, power) can leave a sibling
    `.<name>.<random>.part` behind. It is not ignored by git, so
    `scripts/repro_check.sh` reports it as an untracked file; delete it.

Standard library only; no dependency on the package.
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

SUFFIX = ".part"


def _encode(data: str | bytes) -> bytes:
    return data.encode("utf-8") if isinstance(data, str) else data


def _mode(path: Path) -> int:
    """The mode of the file being replaced; for a new file, what `open` would give."""
    try:
        return os.stat(path).st_mode & 0o7777
    except FileNotFoundError:
        mask = os.umask(0)
        os.umask(mask)
        return 0o666 & ~mask


def _prepare(path: Path, data: bytes) -> str:
    """`data`, complete and flushed to disk, in a sibling of `path`. Returns its name."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, part = tempfile.mkstemp(prefix=f".{path.name}.", suffix=SUFFIX, dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(part, _mode(path))
    except BaseException:
        _discard(part)
        raise
    return part


def _discard(part: str) -> None:
    try:
        os.unlink(part)
    except FileNotFoundError:
        pass


def write_atomic(path: str | Path, data: str | bytes) -> None:
    commit({Path(path): data})


def commit(files: dict[Path, str | bytes]) -> list[Path]:
    """Write every file of `files`; see the module docstring. Returns the targets in
    the order they were put in place."""
    todo = sorted(((Path(p), _encode(d)) for p, d in files.items()), key=lambda x: str(x[0]))
    if len({os.path.abspath(p) for p, _ in todo}) != len(todo):
        raise ValueError("atomic_write.commit: the same file is named twice")
    parts: list[tuple[Path, str]] = []
    try:
        for path, data in todo:                       # phase 1: nothing visible changes
            parts.append((path, _prepare(path, data)))
        for path, part in parts:                      # phase 2: one rename per file
            os.replace(part, path)
    finally:
        for _, part in parts:                         # whatever was not put in place
            _discard(part)
    return [p for p, _ in parts]
