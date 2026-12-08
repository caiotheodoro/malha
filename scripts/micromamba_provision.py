"""Provision the pinned micromamba binary without trusting the network or a cache.

`scripts/install_tesseract5.sh` uses this before creating the Tesseract conda
environment. The micromamba artifact is availability input, not evidence: both
the archive and the extracted binary are held to committed SHA-256 pins, an
existing or cached copy is used only after those pins hold, and a bad copy is
never executed. The download is written to a temporary file and validated
before extraction, so a truncated HTTP response cannot be interpreted as a tar
or project-validation failure.

The first endpoint is the versioned micro.mamba.pm API used before D352. At
the time of the pin it redirects byte-for-byte to the conda-forge artifact of
the second endpoint; the third is the same pinned artifact published as a
micromamba-releases GitHub release asset. Keeping all three is a resilience
fallback, not a second trust root, because only bytes matching the committed
archive hash are accepted.
"""
from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import os
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path

VERSION = "2.10.0"
BUILD = "0"
ARCHIVE_NAME = f"micromamba-{VERSION}-{BUILD}.tar.bz2"
ENDPOINTS = (
    f"https://micro.mamba.pm/api/micromamba/linux-64/{VERSION}",
    f"https://conda.anaconda.org/conda-forge/linux-64/{ARCHIVE_NAME}",
    (f"https://github.com/mamba-org/micromamba-releases/releases/download/"
     f"{VERSION}-{BUILD}/micromamba-linux-64.tar.bz2"),
)
ARCHIVE_SHA256 = "9a97976244929bbae28fb1fae504e74a3e7e6d1932870e3a03321f01b7fbd07b"
BINARY_SHA256 = "701f39c06f8e6a670a0e186c8479b9e5c0502a2f0cda6cef65d83bdd2875e8bd"
CACHE_ENV = "MALHA_MICROMAMBA_CACHE"
ATTEMPTS_ENV = "MALHA_MICROMAMBA_ATTEMPTS"
TIMEOUT_ENV = "MALHA_MICROMAMBA_TIMEOUT_SECONDS"
BACKOFF_ENV = "MALHA_MICROMAMBA_BACKOFF_SECONDS"


class ProvisionError(RuntimeError):
    """All configured sources failed; the strings are diagnostics, not verdicts."""

    def __init__(self, attempts: list[str]):
        self.attempts = attempts
        super().__init__("micromamba provisioning failed: " + " | ".join(attempts[-6:]))


@dataclass(frozen=True)
class ProvisionResult:
    schema: str
    version: str
    path: str
    source: str
    archive_sha256: str
    binary_sha256: str
    cache_path: str
    network_used: bool
    attempts: list[str]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _atomic_replace_bytes(path: Path, data: bytes, mode: int = 0o755) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def _atomic_copy(path: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{dest.name}.", suffix=".tmp", dir=dest.parent)
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as out, path.open("rb") as src:
            for chunk in iter(lambda: src.read(1024 * 1024), b""):
                out.write(chunk)
            out.flush()
            os.fsync(out.fileno())
        os.replace(tmp, dest)
    finally:
        tmp.unlink(missing_ok=True)


def download_url(url: str, dest: Path, timeout: float) -> None:
    """Download to a temporary sibling and rename only after the response ends."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{dest.name}.", suffix=".download", dir=dest.parent)
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as out:
            req = urllib.request.Request(url, headers={"User-Agent": "malha-micromamba-provision/1"})
            with urllib.request.urlopen(req, timeout=timeout) as response:
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    out.write(chunk)
            out.flush()
            os.fsync(out.fileno())
        os.replace(tmp, dest)
    finally:
        tmp.unlink(missing_ok=True)


def _read_archive_member(archive: Path, member_name: str = "bin/micromamba") -> tuple[bytes, int]:
    with tarfile.open(archive, "r:bz2") as tf:
        try:
            member = tf.getmember(member_name)
        except KeyError as exc:
            raise ProvisionError([f"{archive}: archive has no `{member_name}` member"]) from exc
        if not member.isreg():
            raise ProvisionError([f"{archive}: `{member_name}` is not a regular file"])
        src = tf.extractfile(member)
        if src is None:
            raise ProvisionError([f"{archive}: `{member_name}` cannot be read"])
        data = src.read()
    mode = member.mode & 0o777
    return data, mode or 0o755


def _install_validated_archive(archive: Path, target: Path, binary_sha256: str) -> None:
    data, mode = _read_archive_member(archive)
    digest = hashlib.sha256(data).hexdigest()
    if digest != binary_sha256:
        raise ProvisionError([f"{archive}: extracted micromamba sha256 {digest} != pinned {binary_sha256}"])
    _atomic_replace_bytes(target, data, mode)


def _validate_archive(path: Path, expected_sha256: str) -> str | None:
    if not path.is_file():
        return None
    digest = sha256_file(path)
    return digest if digest == expected_sha256 else None


def ensure_micromamba(prefix: Path | str,
                      cache_dir: Path | str | None = None,
                      *,
                      attempts: int = 3,
                      timeout: float = 180.0,
                      backoff: float = 2.0,
                      endpoints: tuple[str, ...] = ENDPOINTS,
                      archive_sha256: str = ARCHIVE_SHA256,
                      binary_sha256: str = BINARY_SHA256) -> ProvisionResult:
    """Return a pinned-valid micromamba binary, using cache/network only as availability.

    `prefix` is the tools prefix (normally `.tools`), not the conda root. The
    target is `<prefix>/micromamba/bin/micromamba`. `attempts` counts full
    rounds across the endpoint list. A checksum mismatch is treated as a failed
    availability source
    and is never executed; it does not mutate any project or validation state.
    """
    prefix = Path(prefix)
    target = prefix / "micromamba" / "bin" / "micromamba"
    cache_base = Path(cache_dir) if cache_dir is not None else prefix / "micromamba" / "cache"
    cache_path = cache_base / ARCHIVE_NAME
    errors: list[str] = []

    if target.is_file() and os.access(target, os.X_OK) and sha256_file(target) == binary_sha256:
        return ProvisionResult("malha-micromamba-provision/1", VERSION, str(target), "existing-validated-binary",
                               archive_sha256, binary_sha256, str(cache_path), False, [])
    if target.exists():
        errors.append(f"existing `{target}` is unusable or fails the pinned binary hash; not used")

    if _validate_archive(cache_path, archive_sha256):
        try:
            _install_validated_archive(cache_path, target, binary_sha256)
            return ProvisionResult("malha-micromamba-provision/1", VERSION, str(target), "cache-validated-archive",
                                   archive_sha256, binary_sha256, str(cache_path), False, [])
        except ProvisionError as exc:
            errors.extend(f"cache: {row}" for row in exc.attempts)
    elif cache_path.exists():
        errors.append(f"cached `{cache_path}` fails the pinned archive hash; not used")

    if attempts < 1 or not endpoints:
        raise ProvisionError(errors + ["no network attempt configured and no validated cache exists"])

    download_path = cache_base / f".{ARCHIVE_NAME}.download"
    for round_number in range(1, attempts + 1):
        for endpoint in endpoints:
            try:
                download_url(endpoint, download_path, timeout)
            except (OSError, urllib.error.URLError, http.client.HTTPException) as exc:
                errors.append(f"round {round_number} `{endpoint}`: download failed: {exc}")
                continue
            digest = sha256_file(download_path)
            if digest != archive_sha256:
                errors.append(f"round {round_number} `{endpoint}`: archive sha256 {digest} != pinned "
                              f"{archive_sha256}; bytes not used")
                download_path.unlink(missing_ok=True)
                continue
            _atomic_copy(download_path, cache_path)
            download_path.unlink(missing_ok=True)
            try:
                _install_validated_archive(cache_path, target, binary_sha256)
            except ProvisionError as exc:
                errors.extend(f"round {round_number} `{endpoint}`: {row}" for row in exc.attempts)
                continue
            return ProvisionResult("malha-micromamba-provision/1", VERSION, str(target),
                                   f"downloaded-validated-archive:{endpoint}", archive_sha256,
                                   binary_sha256, str(cache_path), True, list(errors))
        if round_number != attempts:
            time.sleep(backoff * round_number)
    download_path.unlink(missing_ok=True)
    raise ProvisionError(errors or ["no endpoint produced pinned bytes"])


def _positive_float_env(name: str, default: float) -> float:
    try:
        value = float(os.environ.get(name, default))
    except ValueError:
        return default
    return value if value > 0 else default


def _positive_int_env(name: str, default: int) -> int:
    try:
        value = int(os.environ.get(name, default))
    except ValueError:
        return default
    return value if value > 0 else default


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", type=Path, required=True,
                        help="tools prefix whose micromamba/bin/micromamba is provisioned")
    parser.add_argument("--cache-dir", type=Path,
                        default=Path(os.environ[CACHE_ENV]).expanduser() if os.environ.get(CACHE_ENV) else None,
                        help=f"archive cache directory (default: <prefix>/micromamba/cache; env: {CACHE_ENV})")
    parser.add_argument("--attempts", type=int,
                        default=_positive_int_env(ATTEMPTS_ENV, 3),
                        help="full rounds across the pinned endpoints")
    parser.add_argument("--timeout", type=float, default=_positive_float_env(TIMEOUT_ENV, 180.0))
    parser.add_argument("--backoff", type=float, default=_positive_float_env(BACKOFF_ENV, 2.0))
    parser.add_argument("--json", action="store_true", help="print the provision record as JSON")
    args = parser.parse_args(argv)
    try:
        result = ensure_micromamba(args.prefix, args.cache_dir, attempts=args.attempts,
                                   timeout=args.timeout, backoff=args.backoff)
    except ProvisionError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(asdict(result), sort_keys=True))
    else:
        print(result.path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
