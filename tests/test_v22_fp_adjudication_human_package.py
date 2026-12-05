"""D219: exact operator package, missing-data audit, synthetic import/reveal/rollback rehearsals.
Offline; placeholder codes in temporary directories only."""
from __future__ import annotations

import csv
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


def _load(name: str):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


X = _load("fp_adjudication_human_package")
G = _load("fp_adjudication_guard")
D = _load("fp_adjudication_design")
P = _load("fp_protocol")


@pytest.fixture(scope="module")
def built():
    return X.files()


def test_committed_files_are_what_the_script_writes(built):
    files, rec, audit = built
    assert rec["ok"] and audit["ok"]
    for rel, text in files.items():
        assert (REPO / rel).read_text() == text, rel
    assert X.leaks(files) == []
    assert rec["protocol_sha256"] == P.protocol_sha256()
    assert audit["review_state"] == "not_started"


def test_the_rehearsal_rows_cover_import_reveal_missing_data_and_both_rollbacks(built):
    _files, rec, _audit = built
    rows = {r["id"]: r for r in rec["rows"]}
    assert list(rows) == ["P01", "P02", "P03", "P04", "P05", "P06"]
    assert all(r["ok"] for r in rows.values())
    assert "reveal is refused before closure" in rows["P01"]["what"]
    assert "partial abstention" in rows["P02"]["what"]
    assert "G04" in rows["P03"]["what"]
    assert "D181 reversal" in rows["P04"]["what"]
    assert "D208 take-back" in rows["P05"]["what"]
    assert "withdrawn as unreturned" in rows["P06"]["what"]
    assert not rec["holds_a_code_or_an_item"]


def test_verify_offline_and_stale_or_broken_records(monkeypatch):
    assert X.verify_offline() == []
    real = Path.read_text

    def read_altered(self, *args, **kwargs):
        text = real(self, *args, **kwargs)
        if self.resolve() == (REPO / X.REHEARSAL).resolve():
            d = json.loads(text)
            d["rows"][0]["ok"] = False
            return X._dump(d)
        return text

    with monkeypatch.context() as m:
        m.setattr(Path, "read_text", read_altered)
        assert X.verify_offline()


def _sheet_rows():
    base = {c: f"x{c}" for c in D.SHEET_COLUMNS}
    base.update(adj_order="1", resolved_verdict="", resolution_notes="")
    second = dict(base, adj_order="2")
    return [base, second]


def _write_sheet(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=D.SHEET_COLUMNS)
        w.writeheader()
        w.writerows(rows)


def test_file_level_missing_data_audit_distinguishes_incomplete_from_malformed(tmp_path):
    rows = _sheet_rows()
    sheet, filled = tmp_path / "sheet.csv", tmp_path / "filled.csv"
    _write_sheet(sheet, rows)
    _write_sheet(filled, rows)
    rep = X.audit_filled_file(sheet, filled)
    assert rep["ok"] and not rep["malformed"] and not rep["complete"]
    assert rep["counts"]["missing_verdict"] == 2
    assert [r["csv_line"] for r in rep["rows_with_issues"]] == [2, 3]
    assert all(r["missing"] == ["resolved_verdict"] for r in rep["rows_with_issues"])

    answered = [dict(rows[0], resolved_verdict="false_claim", resolution_notes="note"), rows[1]]
    _write_sheet(filled, answered)
    rep = X.audit_filled_file(sheet, filled)
    assert not rep["malformed"] and not rep["complete"] and rep["counts"]["answered"] == 1

    both = [dict(r, resolved_verdict="false_claim", resolution_notes="note") for r in rows]
    _write_sheet(filled, both)
    rep = X.audit_filled_file(sheet, filled)
    assert rep["complete"] and not rep["malformed"] and rep["reading"] == "complete"

    bad_note = [dict(rows[0], resolved_verdict="false_claim"), rows[1]]
    _write_sheet(filled, bad_note)
    rep = X.audit_filled_file(sheet, filled)
    assert rep["malformed"] and rep["counts"]["verdict_missing_notes"] == 1

    note_alone = [dict(rows[0], resolution_notes="note"), rows[1]]
    _write_sheet(filled, note_alone)
    rep = X.audit_filled_file(sheet, filled)
    assert rep["malformed"] and rep["counts"]["notes_without_verdict"] == 1

    wrong_code = [dict(rows[0], resolved_verdict="not-a-code", resolution_notes="note"), rows[1]]
    _write_sheet(filled, wrong_code)
    rep = X.audit_filled_file(sheet, filled)
    assert rep["malformed"] and rep["counts"]["code_outside_codebook"] == 1

    changed = [dict(rows[0], fp_id="changed"), rows[1]]
    _write_sheet(filled, changed)
    rep = X.audit_filled_file(sheet, filled)
    assert rep["malformed"] and rep["structural_errors"]
    assert not any("fp_id" in str(r) or "changed" in str(r) for r in rep["rows_with_issues"])


def test_operator_packet_routes_real_use_through_d208_and_never_unguarded_entries(built):
    files, _rec, _audit = built
    pkt = json.loads(files[X.PACKET_JSON])
    commands = [s["command"] for s in pkt["steps"]]
    assert commands == [s["command"] for s in X.operator_steps()]
    joined = "\n".join(commands)
    assert "scripts/fp_adjudication_guard.py close" in joined
    assert "scripts/fp_adjudication_guard.py apply" in joined
    assert "scripts/fp_adjudication_guard.py take-back" in joined
    assert "scripts/fp_adjudication_rehearsal.py revert" in joined
    assert "scripts/fp_adjudication_guard.py reveal" in joined
    assert "scripts/fp_adjudication_human_package.py audit-data" in joined
    assert "scripts/fp_protocol.py close" not in joined
    assert "adj-apply" not in joined
    assert "$REASON" in joined
    text = files[X.PACKET]
    assert "Do not call `scripts/fp_protocol.py close`" in text
    assert "ordering invariant" in text


def test_current_audit_reports_the_owner_decision_missing_and_no_human_files(built):
    _files, _rec, audit = built
    assert audit["preflight_verdict"] == "no_go"
    assert audit["preflight_reason"] == "awaiting_owner_decision"
    assert audit["owner_decision"] == {
        "present": False, "valid": False,
        "problems": ["results/v22/fp_audit/execution/OWNER_DECISION.json is absent"]}
    assert audit["observed_rater_file_sets"] == []
    assert audit["missing_required_now"] == ["results/v22/fp_audit/execution/OWNER_DECISION.json"]
    rows = {r["path"]: r for r in audit["inputs"]}
    assert rows["verdicts/<first-id>.*"]["required"] == "not_nameable_yet"
    assert rows["verdicts/<second-id>.*"]["required"] == "not_nameable_yet"


def test_audit_data_cli_is_read_only_and_refuses_a_missing_file(tmp_path):
    before = sorted(str(p) for p in tmp_path.rglob("*"))
    code = X.main(["audit-data", "--sheet", str(tmp_path / "none.csv"), "--filled",
                   str(tmp_path / "none2.csv")])
    assert code == 1
    assert sorted(str(p) for p in tmp_path.rglob("*")) == before


def test_the_repository_still_holds_no_human_or_model_verdict():
    verdicts = Path("results/v22/fp_audit/verdicts")
    assert sorted(p.name for p in (REPO / verdicts).iterdir()) == ["README.md"]
    assert P.verify()["state"] == "not_started"
    assert X.leaks() == []


def test_nothing_of_d116_d163_d172_d181_d196_or_d208_is_edited():
    assert D.verify_offline() == [] and G.verify_offline() == []
    base = "origin/hillclimb/w14-integrated-malha"
    if subprocess.run(["git", "rev-parse", "--verify", "-q", base], cwd=REPO, check=False,
                      capture_output=True).returncode:
        return
    kept = ["scripts/fp_protocol.py", "scripts/fp_review.py", "scripts/fp_execution.py",
            "scripts/fp_machine_dry_run.py", "scripts/fp_adjudication_design.py",
            "scripts/fp_adjudication_rehearsal.py", "scripts/fp_adjudication_absence.py",
            "scripts/fp_adjudication_guard.py", "results/v22", "src", "taxonomy.json",
            "CONTRACTS.md", "AGENTS.md"]
    out = subprocess.run(["git", "diff", "--name-only", base, "--", *kept], cwd=REPO,
                         capture_output=True, text=True, check=True).stdout
    assert out == ""
