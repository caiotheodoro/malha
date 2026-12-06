"""Execution-packet infrastructure for the human false-positive adjudication (D276).

The sheet rows in temporary directories are positional fixtures. They are not verdicts,
not review data and not model output being treated as human truth.
"""
from __future__ import annotations

import csv
import importlib.util
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "results" / "v22_fp_adjudication_execution_packet"


def _load(name: str):
    key = f"_malha_test_{name}"
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load("fp_adjudication_execution_packet")
D = M._load("fp_adjudication_design")
A = M._load("build_v22_fp_audit")

NO_SCAN_FP = "3398210fd08c"      # sequence-gap evidence item with no scan image
SCAN_FP = "ad5b3b8c74d0"         # first sample item; its evidence names scan images


def test_committed_artifacts_are_byte_current_and_controls_hold():
    files, rep, consequences = M.build()
    assert rep["ok"] and consequences["ok"]
    for rel, text in files.items():
        assert (REPO / rel).read_text() == text, f"stale: {rel}"
    assert M.verify_committed() == []
    assert rep["decision"] == "D276" and rep["status"] == "post_hoc"
    assert rep["evidential_status"].startswith("readiness and conformance evidence")


def test_sampling_controls_recompute_the_issued_draw_without_transcribing_it():
    counts, controls = M.sampling_integrity()
    assert all(c["ok"] for c in controls)
    pop = M.population_rows()
    sample = A.draw_sample(pop)
    want = A.sheets(pop, sample)
    assert counts["n_population"] == len(pop)
    assert counts["n_sampled"] == len(sample)
    assert counts["n_primary_rows"] == sum(1 for _ in want["sheets/sheet_primary.csv"].splitlines()) - 1
    assert counts["n_reliability_rows"] == sum(1 for _ in want["sheets/sheet_reliability.csv"].splitlines()) - 1
    assert (REPO / "results/v22/fp_audit/sheets/key.csv").read_text() == want["sheets/key.csv"]


def test_boundary_report_keeps_the_absent_human_labels_absent():
    boundary, controls = M.boundary_audit()
    assert all(c["ok"] for c in controls)
    assert boundary["hand_audit_status"] == "not_done"
    assert boundary["n_verdicts_recorded"] == 0
    assert not boundary["owner_decision_present"]
    assert not (boundary["verdict_files_present"] or boundary["origin_guess_files_present"]
                or boundary["reconciliation_or_adjudication_files_present"])
    text = (OUT / "EXECUTION_INFRASTRUCTURE.json").read_text()
    assert '"n_verdicts_recorded": 0' in text
    assert "no human label exists" in text


def sheet_row(fp_id: str, *, order: int = 1, filled: bool = False) -> dict[str, str]:
    e = M.evidence_by_id()[fp_id]
    row = dict.fromkeys(D.SHEET_COLUMNS, "")
    row.update({
        "adj_order": str(order), "fp_id": fp_id, "audit_order": str(e["audit_order"]),
        "world_id": e["world_id"], "noise": e["noise"], "claimed_class": e["claimed_class"],
        "citations": "; ".join(f"{c.get('file')}#{c.get('record')}:{c.get('key')}" for c in e["citations"]),
        "code_x": "false_claim", "notes_x": "fixture note x",
        "code_y": "true_fact_defensible_flag", "notes_y": "fixture note y",
    })
    if filled:
        row["resolved_verdict"] = "undecidable"
        row["resolution_notes"] = "fixture answer; not a verdict"
    return row


def write_sheet(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=D.SHEET_COLUMNS)
        w.writeheader()
        w.writerows(rows)


@pytest.fixture
def verified_source(monkeypatch, tmp_path):
    source = tmp_path / "source_packet"
    source.mkdir()
    protocol = M._load("fp_protocol")
    monkeypatch.setattr(protocol, "packet_verify", lambda role, packet: {
        "ok": True, "sha256_of_listing": "0" * 64})
    return source


def build_fixture_packet(tmp_path: Path, source: Path, fp_id: str = NO_SCAN_FP) -> tuple[Path, dict]:
    sheet = tmp_path / "adjudication.csv"
    write_sheet(sheet, [sheet_row(fp_id)])
    out = tmp_path / "packet"
    return out, M.write_adjudication_packet(sheet, source, out)


def test_adjudication_packet_roundtrip_in_blind_sheet_order(verified_source, tmp_path):
    out, rep = build_fixture_packet(tmp_path, verified_source)
    assert rep["ok"] and rep["written"] and rep["n_items"] == 1
    names = sorted(rep["files"])
    assert names == ["ADJUDICATOR_README.md", "adjudication_sheet.csv", "index.html",
                     f"items/001_{NO_SCAN_FP}.html"]
    assert not any("key" in n or "truth" in n for n in names)
    page = (out / f"items/001_{NO_SCAN_FP}.html").read_text()
    assert "fixture note x" in page and "fixture note y" in page
    assert "not rater identities" in page
    assert "num_lcto 251 ausente" in page          # blind evidence text, without the wrapper
    assert "adjudicated warn_0001" not in page
    check = M.verify_adjudication_packet(out)
    assert check["ok"] and check["errors"] == []


def test_packet_builder_refuses_an_already_answered_sheet(verified_source, tmp_path):
    sheet = tmp_path / "adjudication.csv"
    write_sheet(sheet, [sheet_row(NO_SCAN_FP, filled=True)])
    rep = M.write_adjudication_packet(sheet, verified_source, tmp_path / "packet")
    assert not rep["ok"] and not rep["written"]
    assert any("response cells are filled" in e for e in rep["errors"])
    assert not (tmp_path / "packet").exists()


def test_packet_builder_refuses_an_item_outside_the_committed_evidence(verified_source, tmp_path):
    sheet = tmp_path / "adjudication.csv"
    row = sheet_row(NO_SCAN_FP)
    row["fp_id"] = "0" * 12
    write_sheet(sheet, [row])
    rep = M.write_adjudication_packet(sheet, verified_source, tmp_path / "packet")
    assert not rep["ok"]
    assert "the sheet names an item outside the committed evidence population" in rep["errors"]


def test_scan_item_requires_the_verified_packet_scan_bytes(verified_source, tmp_path):
    sheet = tmp_path / "adjudication.csv"
    write_sheet(sheet, [sheet_row(SCAN_FP)])
    with pytest.raises(SystemExit, match="scan named by the evidence is absent"):
        M.write_adjudication_packet(sheet, verified_source, tmp_path / "packet")
    out = tmp_path / "packet"
    assert out.exists() and not (out / M.PACKET_FILE).exists()
    refs = M.scan_refs(M.evidence_by_id()[SCAN_FP])
    assert refs and all(k.startswith("scans/") for k in refs)
    assert all(len(v["image_sha256"]) == 64 for v in refs.values())


def test_packet_verifier_names_forbidden_or_altered_files(verified_source, tmp_path):
    out, rep = build_fixture_packet(tmp_path, verified_source)
    assert rep["ok"]
    (out / "key.csv").write_text("fp_id,arm\n", encoding="utf-8")
    bad = M.verify_adjudication_packet(out)
    assert not bad["ok"]
    assert "key.csv" in bad["forbidden_files"]


def test_consequence_map_covers_execution_branches_without_deciding_them():
    rep = M.consequence_map()
    outcomes = {r["outcome"] for r in rep["outcomes"]}
    assert {"adjudication_issued", "complete_return_ready", "partial_abstention",
            "adjudicator_absent_or_withdrawn", "late_file_after_withdrawal",
            "malformed_return", "post_closure_reveal_and_estimate"} <= outcomes
    assert rep["ok"]
    for row in rep["outcomes"]:
        assert "model or program output as human truth" in row["does_not"]
        assert row["evidence_artifacts"]
