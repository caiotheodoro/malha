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


def test_committed_report_carries_the_static_checks_as_they_come_out_now():
    """D096: no TeX needed. The committed report went stale at the wave-3 head (its
    release-index row named files that no longer differed) and nothing in `make
    validate` noticed; every static row must now be in the report exactly as a
    static run writes it. An index commit absent from a shallow clone cannot be
    compared and is the one row left out in that case."""
    m = _load()
    c = m.Checks()
    m.static(c)
    committed = {(r["group"], r["check"]): r
                 for r in json.loads(m.REPORT.read_text())["checks"]}
    stale = []
    for r in c.rows:
        if isinstance(r["detail"], dict) and any(
                isinstance(v, dict) and v.get("why") == "commit not in this clone"
                for v in r["detail"].values()):
            continue
        if committed.get((r["group"], r["check"])) != r:
            stale.append(r["check"])
    assert stale == [], "run `make paper-preflight` and commit its two outputs"


def test_macro_files_are_the_ones_the_source_reads():
    """D096: a macro file the source reads is checked without being listed in the script."""
    m = _load()
    tex = m.uncommented(m.TEX.read_text())
    read = {f"{x}.tex" for x in m.MACRO_INPUT.findall(tex)}
    assert read == {f"tables/{p.name}" for p in (m.PAPER / "tables").glob("*_macros.tex")}
    c = m.Checks()
    m.check_macros(c, tex.replace("\\vppSlips", "\\vppNoSuchMacro").replace(
        "\\prvThreeEvidence", "\\prvThreeNoSuch"))
    bad = [r for r in c.failed() if "defined in a generated file" in r["check"]]
    assert bad and set(bad[0]["detail"]["undefined"]) == {"vppNoSuchMacro", "prvThreeNoSuch"}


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


def test_install_built_pdf_copies_one_build_byte_exactly_to_both_targets(tmp_path, monkeypatch):
    m = _load()
    monkeypatch.setattr(m, "REPO", tmp_path)
    data = b"%PDF-1.5\nbody\n%%EOF\n"
    built = tmp_path / "build" / "malha.pdf"
    built.parent.mkdir()
    built.write_bytes(data)
    targets = (tmp_path / "paper" / "malha.pdf", tmp_path / "paper" / "malha_v22_draft.pdf")
    targets[0].parent.mkdir()
    fact = m.install_built_pdf(built, targets)
    assert [p.read_bytes() for p in targets] == [data, data]
    assert fact == {"sha256": m.sha256(data), "bytes": len(data),
                    "targets": ["paper/malha.pdf", "paper/malha_v22_draft.pdf"]}
    assert not list((tmp_path / "paper").glob("*.part"))


def test_install_built_pdf_refuses_bytes_that_are_not_a_complete_pdf(tmp_path):
    m = _load()
    built = tmp_path / "malha.pdf"
    target = tmp_path / "paper" / "malha.pdf"
    target.parent.mkdir()
    target.write_bytes(b"old")
    built.write_bytes(b"not a pdf")
    try:
        m.install_built_pdf(built, (target,))
    except SystemExit as e:
        assert "nothing was written" in str(e)
    else:
        raise AssertionError("non-PDF bytes were installed")
    assert target.read_bytes() == b"old"


def test_generated_rendering_does_not_claim_a_fresh_human_page_read():
    m = _load()
    doc = " ".join(m.render_doc(json.loads(m.REPORT.read_text())).split())
    assert "regenerating this report does not re-attest them" in doc
    assert "by eye for this report" not in doc


def test_copy_ready_arxiv_abstract_field_is_exact_and_measured():
    m = _load()
    text = m.ABSTRACT_FIELD.read_text()
    abstract = m.citation_abstract()
    assert text == abstract + "\n"
    assert 0 < len(abstract) <= m.ARXIV_ABSTRACT_LIMIT
    c = m.Checks()
    m.check_metadata(c, m.uncommented(m.TEX.read_text()))
    row = next(r for r in c.rows if "ABSTRACT_FIELD.txt" in r["check"])
    assert row["status"] == "pass"
    assert row["detail"]["characters_exact"] == len(abstract)


def test_copy_ready_arxiv_abstract_field_missing_is_a_failure(tmp_path, monkeypatch):
    m = _load()
    monkeypatch.setattr(m, "ABSTRACT_FIELD", tmp_path / "ABSENT.txt")
    c = m.Checks()
    m.check_metadata(c, m.uncommented(m.TEX.read_text()))
    row = next(r for r in c.rows if "ABSTRACT_FIELD.txt" in r["check"])
    assert row["status"] == "FAIL"
    assert row["detail"]["file_present"] is False


def test_static_preflight_has_a_passing_v1_rederivation_row():
    m = _load()
    c = m.Checks()
    m.static(c)
    row = next(r for r in c.rows if "five v1 tables" in r["check"])
    assert row["status"] == "pass"


def test_observation_triage_is_generated_for_every_known_row_and_keeps_the_real_defects_distinct():
    m = _load()
    report = json.loads(m.REPORT.read_text())
    rows = {r["check"]: r for r in report["checks"]}
    triage = report["facts"]["observation_triage"]
    assert len(triage) == len(m.OBSERVATION_TRIAGE) == 11
    assert all(t["check"] in rows for t in triage)
    assert all(t["current_status"] == rows[t["check"]]["status"] for t in triage)

    by_class = {t["classification"]: t for t in triage}
    macros = by_class["intentional_generated_bytes"]
    assert "generated macros defined and not used" in macros["check"]
    assert macros["defect"] == "no"

    type3 = by_class["genuine_package_defect_when_present"]
    assert type3["current_status"] == "pass"
    assert rows[type3["check"]]["detail"] == []

    links = by_class["machine_measurement_repaired"]
    assert links["current_status"] == "pass"
    assert links["defect"] == "yes_machine_measurement_defect_repaired"
    assert rows[links["check"]]["detail"]["link_annotations"] > 0
    assert rows[links["check"]]["detail"]["object_stream_errors"] == []

    hyphen = by_class["real_cosmetic_defect_unrepaired"]
    assert hyphen["current_status"] == "note"
    assert hyphen["defect"] == "yes_cosmetic_not_scientific"
    assert rows[hyphen["check"]]["detail"]["hyphen"] > 0


def test_pdf_link_scanner_reads_flate_object_streams_and_fails_closed_on_bad_streams(tmp_path):
    import zlib

    m = _load()
    first_object = b"<</Type/Annot/Subtype/Link/A<</S/URI>>>>"
    second_object = b"<</Type/Annot/Subtype/URI>>"
    offsets = [0, len(first_object)]
    header = f"11 0 12 {offsets[1]} ".encode()
    decoded = header + first_object + second_object
    payload = zlib.compress(decoded)
    data = (b"%PDF-1.5\n1 0 obj\n"
            + f"<</Type/ObjStm/N 2/First {len(header)}/Length {len(payload)}/Filter/FlateDecode>>\n".encode()
            + b"stream\n" + payload + b"\nendstream\nendobj\n%%EOF\n")
    pdf = tmp_path / "links.pdf"
    pdf.write_bytes(data)
    scan = m.pdf_link_annotation_scan(pdf)
    assert scan["object_stream_errors"] == []
    assert scan["compressed_objects_scanned"] == 2
    assert scan["annotation_objects"] == 2
    assert scan["link_annotations"] == 1

    bad = tmp_path / "bad.pdf"
    bad.write_bytes(data.replace(payload, b"not-zlib"))
    scan = m.pdf_link_annotation_scan(bad)
    assert scan["object_stream_errors"]
    assert scan["link_annotations"] == 0


def test_figure_5_pdf_has_embedded_truetype_outlines_and_no_type3_font():
    import shutil
    import subprocess

    if not shutil.which("pdffonts"):
        pytest.skip("pdffonts is not on this machine: the figure fonts are not read here; "
                    "make paper-preflight-check reads them where poppler-utils is installed")
    out = subprocess.run(["pdffonts", str(REPO / "paper/figures/fig5_v21_noise_crossover.pdf")],
                         check=True, capture_output=True, text=True).stdout
    assert "Type 3" not in out
    assert "TrueType" in out
