"""Fresh-clone reproduction tooling (D059): the pins exist, the pool check is
honest about its scope, and one registered world still hashes to its committed
manifest entry. No network, no Tesseract (the regenerated world is `clean`)."""
from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _verify(*args: str, **kw) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "verify_pool_repro.py"), *args],
                          capture_output=True, text=True, check=False, cwd=ROOT, **kw)


def test_tesseract_lock_is_fully_pinned():
    lines = [ln for ln in (ROOT / "tools" / "tesseract5-linux-64.lock").read_text().splitlines()
             if ln and not ln.startswith(("#", "@"))]
    assert lines
    for ln in lines:
        assert re.fullmatch(r"https://conda\.anaconda\.org/conda-forge/\S+\.conda#[0-9a-f]{32}", ln), ln
    tess = [ln for ln in lines if "/tesseract-" in ln]
    assert len(tess) == 1 and re.search(r"/tesseract-5\.\d+", tess[0])


def test_python_pin_satisfies_requires_python():
    pin = (ROOT / ".python-version").read_text().strip()
    major, minor = (int(x) for x in pin.split(".")[:2])
    assert (major, minor) >= (3, 12)  # pyproject: requires-python >= 3.12


def test_pool_check_refuses_the_committed_pool_dir():
    r = _verify("--noise", "clean", "--sample", "--pool", str(ROOT / "results" / "v22" / "pool"))
    assert r.returncode != 0 and "refusing" in r.stderr


def test_pool_check_refuses_noisy_worlds_without_tesseract5(tmp_path):
    env = {"PATH": "/nonexistent", "MALHA_TESSERACT_CMD": str(tmp_path / "absent")}
    r = _verify("--sample", "--pool", str(tmp_path / "pool"), env=env)
    assert r.returncode != 0 and "Tesseract 5.x" in r.stderr
    assert not (tmp_path / "pool").exists()


@pytest.mark.parametrize("slice_name,seed", [("confirmatory", 601), ("subtle", 701)])
def test_clean_world_matches_committed_manifest(tmp_path, slice_name, seed):
    out = tmp_path / "report.json"
    r = _verify("--slice", slice_name, "--noise", "clean", "--seeds", f"{seed}-{seed}",
                "--workers", "1", "--pool", str(tmp_path / "pool"), "--out", str(out))
    assert r.returncode == 0, r.stdout + r.stderr
    rep = json.loads(out.read_text())
    assert rep["worlds_regenerated"] == rep["worlds_matching"] == 1
    # a one-world run must not present itself as the whole slice
    assert rep["covers_all_selected_slices_in_full"] is False and "PARTIAL" in r.stdout
    assert not (tmp_path / "pool" / slice_name / "clean" / f"seed{seed}").exists()


def test_pool_check_reports_a_mismatch(tmp_path, monkeypatch):
    mod = _load("verify_pool_repro")
    real = mod._one
    monkeypatch.setattr(mod, "_one", lambda job: (*real(job)[:2], "0" * 64))
    monkeypatch.setattr(sys, "argv", ["verify_pool_repro.py", "--slice", "confirmatory",
                                      "--noise", "clean", "--seeds", "601-601", "--workers", "1",
                                      "--pool", str(tmp_path / "pool"),
                                      "--out", str(tmp_path / "r.json")])
    assert mod.main() == 1
    rep = json.loads((tmp_path / "r.json").read_text())
    assert rep["all_selected_match"] is False and len(rep["mismatches"]) == 1


def test_committed_pool_report_covers_every_world():
    rep = json.loads((ROOT / "results" / "repro" / "pool_repro_report.json").read_text())
    assert rep["all_selected_match"] and rep["covers_all_selected_slices_in_full"]
    for name in ("confirmatory", "subtle"):
        manifest = json.loads(
            (ROOT / "results" / "v22" / "pool" / name / "POOL_MANIFEST.json").read_text())
        s = rep["slices"][name]
        assert s["design_sha256"] == manifest["design_sha256"]
        assert s["worlds_matching"] == s["worlds_regenerated"] == len(manifest["world_hashes"])
