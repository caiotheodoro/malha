"""The arXiv package verifier rejects what it should, and its manifest is current."""
from __future__ import annotations

import importlib.util
import io
import sys
import tarfile
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


def _load():
    key = "verify_arxiv_package"
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{key}.py")
    m = importlib.util.module_from_spec(s)
    sys.modules[key] = m
    s.loader.exec_module(m)
    return m


def _tar(path: Path, name: str, **attrs) -> Path:
    with tarfile.open(path, "w") as tar:
        info = tarfile.TarInfo(name)
        info.size, info.mtime = 1, 0
        for k, v in attrs.items():
            setattr(info, k, v)
        tar.addfile(info, io.BytesIO(b"x") if info.isfile() else None)
    return path


def test_committed_manifest_matches_the_paper_sources():
    assert _load().static_check() == 0


def test_manifest_lists_only_tracked_sources_and_the_built_bbl():
    m = _load()
    import json
    import subprocess
    tracked = set(subprocess.run(["git", "ls-files", "paper"], cwd=REPO, capture_output=True,
                                 text=True, check=True).stdout.split())
    files = json.loads(m.MANIFEST.read_text())["package"]["files"]
    assert {f"paper/{rel}" for rel in files if rel != m.BUILT} <= tracked
    assert {m.MAIN, m.BUILT, "refs.bib"} <= set(files)


def test_plain_member_is_accepted(tmp_path):
    assert _load().members(_tar(tmp_path / "a.tar", "tables/a.tex")) == {"tables/a.tex": b"x"}


@pytest.mark.parametrize("name,attrs", [
    ("../a.tex", {}),
    ("/etc/a.tex", {}),
    ("tables/a b.tex", {}),
    ("tables/\u00e1.tex", {}),
    ("a.tex", {"mtime": 5}),
    ("a.tex", {"uname": "someone"}),
    ("a.tex", {"type": tarfile.SYMTYPE, "linkname": "b", "size": 0}),
])
def test_unsafe_or_stamped_member_is_rejected(tmp_path, name, attrs):
    m = _load()
    with pytest.raises(m.Failure):
        m.members(_tar(tmp_path / "a.tar", name, **attrs))


@pytest.mark.parametrize("line", [
    "! Undefined control sequence.",
    "LaTeX Warning: Reference `tab:x' on page 3 undefined on input line 9.",
    "Package natbib Warning: Citation `k' on page 2 undefined on input line 4.",
    "LaTeX Warning: There were undefined references.",
    "LaTeX Warning: Label `a' multiply defined.",
    "LaTeX Warning: Label(s) may have changed. Rerun to get cross-references right.",
    "Overfull \\hbox (3.0pt too wide) in paragraph at lines 1--2",
    "LaTeX Warning: File `figures/x.pdf' not found on input line 3.",
])
def test_bad_log_line_is_rejected(line):
    m = _load()
    with pytest.raises(m.Failure):
        m.check_log("This is pdfTeX\n" + line + "\n", "pdflatex")


def test_clean_log_and_text_pass_and_markers_fail():
    m = _load()
    m.check_log("Underfull \\hbox (badness 1000)\nOutput written on malha.pdf (2 pages).\n", "x")
    m.check_text("a clean page", "x")
    for text in ("PENDING --- not yet generated.", "see Table ??"):
        with pytest.raises(m.Failure):
            m.check_text(text, "x")


def test_static_check_reports_a_stale_manifest(tmp_path, monkeypatch, capsys):
    m = _load()
    (tmp_path / "arxiv").mkdir()
    (tmp_path / "malha.tex").write_text("changed")
    (tmp_path / "arxiv" / "MANIFEST.json").write_text(
        '{"package": {"files": {"malha.tex": {"sha256": "0", "bytes": 1}}}}')
    monkeypatch.setattr(m, "PAPER", tmp_path)
    monkeypatch.setattr(m, "MANIFEST", tmp_path / "arxiv" / "MANIFEST.json")
    assert m.static_check() == 1
    assert "malha.tex" in capsys.readouterr().out
