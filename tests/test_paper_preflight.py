"""The paper's static preflight holds, and the committed report describes this paper."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


def _load():
    key = "paper_preflight"
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{key}.py")
    m = importlib.util.module_from_spec(s)
    sys.modules[key] = m
    s.loader.exec_module(m)
    return m


def test_static_preflight_has_no_failure():
    m = _load()
    c = m.Checks()
    m.static(c)
    assert c.failed() == []


def test_committed_report_is_of_this_source_and_pdf_and_has_no_failure():
    m = _load()
    report = json.loads(m.REPORT.read_text())
    assert [r for r in report["checks"] if r["status"] == "FAIL"] == []
    pkg = report["facts"]["package"]
    assert pkg["malha_tex_sha256"] == m.sha256(m.TEX.read_bytes())
    assert pkg["committed_pdf_sha256"] == m.sha256(m.PDF.read_bytes())
    manifest = json.loads(m.MANIFEST.read_text())
    assert pkg["arxiv_tarball_sha256"] == manifest["package"]["tarball_sha256"]
    assert report["facts"]["built"]["pages"] == manifest["verification"]["pages_pdflatex"]
    assert m.DOC.read_text() == m.render_doc(report)


def test_committed_report_carries_the_static_rows_this_tree_produces():
    """The checks that need no TeX, recomputed, are the rows the committed report holds.
    One of them lists the paper files that differ from the commit each release index was
    built from; that list moves when an index is rebuilt, and at the wave-3 head the
    committed report still held the list from before the rebuild while no CI tier and no
    test compared it (`make paper-preflight-check` does, and needs TeX)."""
    m = _load()
    c = m.Checks()
    m.static(c)
    absent = [r["detail"] for r in c.rows if r["check"].startswith("release indexes")
              and any(v.get("why") for v in r["detail"].values())]
    if absent:
        pytest.skip("shallow clone: a release index's source commit is not in this clone")
    committed = {(r["group"], r["check"]): r for r in json.loads(m.REPORT.read_text())["checks"]}
    differing = [r["check"] for r in c.rows if committed.get((r["group"], r["check"])) != r]
    assert differing == [], "run `make paper-preflight` and commit the report"


def test_a_float_missing_from_the_appendix_guide_is_reported():
    m = _load()
    tex = m.uncommented(m.TEX.read_text())
    row = "Table~\\ref{tab:v22fpbound}"
    assert row in m.guide_block(tex)
    c = m.Checks()
    m.check_guide_static(c, tex.replace(row, "Table"))
    assert any("tab:v22fpbound" in json.dumps(r["detail"]) for r in c.failed())


def test_zenodo_references_are_written_from_refs_bib():
    m = _load()
    refs, arxiv = m.zenodo_references()
    assert len(refs) == len(m.bib_entries()) and all(r.endswith(".") for r in refs)
    assert not any(".." in r for r in refs)
    assert len(arxiv) == len(set(arxiv)) > 0


def test_cff_reader_reads_the_fields_the_checks_use():
    cff = _load().simple_yaml(REPO / "CITATION.cff")
    assert len(cff["authors"]) == 2 and all("orcid" in a for a in cff["authors"])
    assert isinstance(cff["abstract"], str) and "\n" not in cff["abstract"]
    assert isinstance(cff["keywords"], list) and cff["keywords"]


def test_the_printed_tally_does_not_count_an_observation_as_a_check_that_holds():
    m = _load()
    rows = [{"status": "pass"}, {"status": "note"}, {"status": "note"}, {"status": "FAIL"}]
    assert m.tally(rows) == "1 pass, 1 fail, 2 observations that gate nothing"
