"""D351 micromamba provisioning controls.

No network is used. The tests generate tiny tar.bz2 fixtures whose pinned
hashes are passed explicitly, then force HTTP 500s, corrupt caches and checksum
mismatches through the same code path the installer uses.
"""
from __future__ import annotations

import hashlib
import importlib.util
import io
import os
import sys
import tarfile
import urllib.error
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "micromamba_provision", ROOT / "scripts" / "micromamba_provision.py")
mm = importlib.util.module_from_spec(spec)
sys.modules["micromamba_provision"] = mm
spec.loader.exec_module(mm)


def archive_bytes(binary: bytes) -> bytes:
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:bz2") as tf:
        info = tarfile.TarInfo("bin/micromamba")
        info.size = len(binary)
        info.mode = 0o755
        tf.addfile(info, io.BytesIO(binary))
    return out.getvalue()


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def pins(binary: bytes, archive: bytes) -> dict:
    return {"archive_sha256": sha(archive), "binary_sha256": sha(binary)}


def test_http_500_on_the_api_falls_back_to_the_direct_pinned_artifact(monkeypatch, tmp_path):
    binary = b"fake micromamba binary"
    archive = archive_bytes(binary)
    calls = []

    def download(url, dest, timeout):
        calls.append(url)
        if url == "api":
            raise urllib.error.HTTPError(url, 500, "server error", {}, None)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(archive)

    monkeypatch.setattr(mm, "download_url", download)
    result = mm.ensure_micromamba(
        tmp_path / "tools", tmp_path / "cache", attempts=1, backoff=0,
        endpoints=("api", "direct"), **pins(binary, archive))
    assert calls == ["api", "direct"]
    assert result.source == "downloaded-validated-archive:direct"
    assert (tmp_path / "tools/micromamba/bin/micromamba").read_bytes() == binary
    assert (tmp_path / "cache" / mm.ARCHIVE_NAME).read_bytes() == archive
    assert os.access(result.path, os.X_OK)


def test_a_valid_cache_archive_is_used_without_network(monkeypatch, tmp_path):
    binary = b"cached fake micromamba"
    archive = archive_bytes(binary)
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / mm.ARCHIVE_NAME).write_bytes(archive)
    monkeypatch.setattr(mm, "download_url",
                        lambda *_: (_ for _ in ()).throw(AssertionError("network used")))
    result = mm.ensure_micromamba(
        tmp_path / "tools", cache, attempts=1, endpoints=("never",), **pins(binary, archive))
    assert result.source == "cache-validated-archive" and result.network_used is False
    assert Path(result.path).read_bytes() == binary


def test_a_corrupt_cache_is_not_used_and_is_replaced_by_validated_bytes(monkeypatch, tmp_path):
    binary = b"replacement fake micromamba"
    archive = archive_bytes(binary)
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / mm.ARCHIVE_NAME).write_bytes(b"corrupt")

    def download(url, dest, timeout):
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(archive)

    monkeypatch.setattr(mm, "download_url", download)
    result = mm.ensure_micromamba(
        tmp_path / "tools", cache, attempts=1, endpoints=("direct",), **pins(binary, archive))
    assert result.source == "downloaded-validated-archive:direct"
    assert (cache / mm.ARCHIVE_NAME).read_bytes() == archive
    assert any("fails the pinned archive hash" in row for row in result.attempts)


def test_wrong_archive_bytes_are_never_extracted(monkeypatch, tmp_path):
    binary = b"wanted"
    good_archive = archive_bytes(binary)
    def download(url, dest, timeout):
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(b"wrong")

    monkeypatch.setattr(mm, "download_url", download)
    with pytest.raises(mm.ProvisionError) as excinfo:
        mm.ensure_micromamba(
            tmp_path / "tools", tmp_path / "cache", attempts=1, backoff=0,
            endpoints=("one", "two"), **pins(binary, good_archive))
    assert not (tmp_path / "tools/micromamba/bin/micromamba").exists()
    assert sum("archive sha256" in row for row in excinfo.value.attempts) == 2


def test_an_existing_binary_is_reused_only_when_the_binary_pin_holds(monkeypatch, tmp_path):
    binary = b"already provisioned"
    archive = archive_bytes(binary)
    target = tmp_path / "tools/micromamba/bin/micromamba"
    target.parent.mkdir(parents=True)
    target.write_bytes(binary)
    target.chmod(0o755)
    monkeypatch.setattr(mm, "download_url",
                        lambda *_: (_ for _ in ()).throw(AssertionError("network used")))
    result = mm.ensure_micromamba(
        tmp_path / "tools", tmp_path / "cache", attempts=1, endpoints=("never",),
        **pins(binary, archive))
    assert result.source == "existing-validated-binary" and result.network_used is False

    target.write_bytes(binary + b" corrupted")
    with pytest.raises(mm.ProvisionError):
        mm.ensure_micromamba(
            tmp_path / "tools", tmp_path / "cache", attempts=0, endpoints=(),
            **pins(binary, archive))


def test_the_installer_no_longer_pipes_an_unvalidated_download_into_tar():
    script = (ROOT / "scripts/install_tesseract5.sh").read_text()
    assert "scripts/micromamba_provision.py" in script
    assert f"MAMBA_VERSION={mm.VERSION}" in script
    assert f"MAMBA_SHA256={mm.BINARY_SHA256}" in script
    assert "curl -fsSL" not in script
    assert "| tar -xj" not in script
    assert "checksum mismatch after validated provisioning" in script


def test_the_container_build_copies_the_provisioner_and_installs_python3():
    docker = (ROOT / "tools/repro-pool.Dockerfile").read_text()
    assert "COPY scripts/micromamba_provision.py /malha/scripts/micromamba_provision.py" in docker
    assert "libfribidi0 python3" in docker
    assert "python3" in docker.split("Not pinned:", 1)[1].split("(.python-version)", 1)[0]


def test_committed_pins_match_the_independently_fetched_endpoint_shape():
    """Static pin shape: fallback endpoints are present, but only the archive hash is trust."""
    assert mm.ENDPOINTS[0] == "https://micro.mamba.pm/api/micromamba/linux-64/2.10.0"
    assert mm.ENDPOINTS[1] == (
        "https://conda.anaconda.org/conda-forge/linux-64/micromamba-2.10.0-0.tar.bz2")
    assert mm.ENDPOINTS[2] == (
        "https://github.com/mamba-org/micromamba-releases/releases/download/"
        "2.10.0-0/micromamba-linux-64.tar.bz2")
    assert len(mm.ENDPOINTS) == 3
    assert len(mm.ARCHIVE_SHA256) == len(mm.BINARY_SHA256) == 64
    assert mm.ARCHIVE_SHA256 != mm.BINARY_SHA256
