"""D223: adversarial tests of the closure-ledger step-failure migration reader.

The attacks are against the reader, not only its happy path: a missing or replaced evidence
copy, a hand-written `completion_evidence` claim, an unavailable byte copy, a tampered
artifact and a malformed row enum. Positive completed-red evidence must come from the red
receipt bytes the ledger row names, never from the bare event, the exit code or the claim.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import closure_step_semantics as sem
from test_release_ordering import commit, source, write  # noqa: F401  (source: fixture)

fx = sem.fx
WAVE = "w15"
LEDGER = fx.ledger_path(WAVE)
RECEIPT = fx.ci.RECEIPT


def row(seq: int, *, evidence=None, completion=None, walk=1) -> dict:
    out = {
        "schema": fx.SCHEMA,
        "seq": seq,
        "wave": WAVE,
        "event": "step_failed",
        "walk": walk,
        "session": "reader-test",
        "step": "local_receipt",
        "command": ["make", "fresh-receipt", "CI_TIER=full"],
        "exit_code": 2,
        "head": "a" * 40,
        "content_tree_sha256": "0" * 64,
        "hosted_runs": [],
        "evidence": evidence or [],
    }
    if completion is not None:
        out["completion_evidence"] = completion
    return out


def write_ledger(repo: Path, rows: list[dict]) -> None:
    opened = {
        "schema": fx.SCHEMA, "wave": WAVE, "event": "walk_open", "walk": 1,
        "session": "reader-test", "source_digest": "1" * 64, "head": "a" * 40,
        "previous_walk_state": None,
    }
    lines, prev = [], fx.ZERO
    for n, r in enumerate([opened, *rows], 1):
        r = {**r, "seq": n, "prev": prev}
        line = fx.canonical(r)
        prev = fx.sha256(line.encode())
        lines.append(line)
    write(repo, LEDGER, "\n".join(lines) + "\n")


def evidence_copy(repo: Path, raw: bytes, *, commit_it=True) -> dict:
    digest = sem.sha256(raw)
    rel = (fx.evidence_dir(WAVE, 1, "local_receipt")
           + f"{digest[:12]}-{Path(RECEIPT).name}")
    p = repo / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(raw)
    if commit_it:
        commit(repo, "evidence copy")
    return {"path": RECEIPT, "copy": rel, "sha256": digest, "bytes": len(raw)}


def derive(repo: Path, rows: list[dict]) -> dict:
    write_ledger(repo, rows)
    commit(repo, "ledger")
    return sem.derive(repo, WAVE)


def test_unit_completion_classification_is_positive_only_for_bytes_that_read_red():
    red = json.dumps({"all_steps_passed": False, "failing_tests": ["t"]}).encode()
    green = json.dumps({"all_steps_passed": True, "failing_tests": []}).encode()
    shapeless = json.dumps({"steps": []}).encode()
    assert fx.completion_evidence("local_receipt", {RECEIPT: red}) == "red_receipt_evidence"
    assert fx.completion_evidence("local_receipt", {RECEIPT: green}) == "receipt_evidence_not_read_red"
    assert fx.completion_evidence("local_receipt", {RECEIPT: shapeless}) == "receipt_evidence_not_read_red"
    assert fx.completion_evidence("local_receipt", {RECEIPT: b"not json"}) == "unparseable_receipt_evidence"
    assert fx.completion_evidence("local_receipt", {}) == "no_receipt_evidence"
    assert fx.completion_evidence("hosted_receipts", {}) == "not_a_receipt_step"


def test_legacy_rows_migrate_in_memory_and_never_from_the_bare_event(source):  # noqa: F811
    rec = derive(source[0], [row(1)])
    assert rec["problems"] == []
    [r] = rec["rows"]
    assert r["completion_evidence"] == "no_receipt_evidence"
    assert r["completion_evidence_in_row"] is None
    assert r["migration"]["legacy_row_migrated_in_memory"] is True
    assert r["migration"]["ledger_row_rewritten"] is False
    assert r["positive_completed_red_evidence"] is False
    assert r["reader_verdict"] == "no_positive_completed_red_evidence"
    assert r["stopped_or_interrupted_reading"] == "compatible_but_not_proven"


@pytest.mark.parametrize("obj,expected,positive", [
    ({"all_steps_passed": False, "failing_tests": ["t"]}, "red_receipt_evidence", True),
    ({"all_steps_passed": True, "failing_tests": []}, "receipt_evidence_not_read_red", False),
])
def test_legacy_evidence_bytes_decide_completed_red_not_the_event_or_exit_code(source, obj, expected, positive):  # noqa: F811
    raw = json.dumps(obj).encode()
    ev = evidence_copy(source[0], raw)
    rec = derive(source[0], [row(1, evidence=[ev])])
    assert rec["problems"] == []
    [r] = rec["rows"]
    assert r["completion_evidence"] == expected
    assert r["positive_completed_red_evidence"] is positive
    assert r["reader_verdict"] == ("completed_red_positive_evidence" if positive
                                   else "no_positive_completed_red_evidence")


def test_an_unparseable_receipt_copy_is_not_positive_evidence(source):  # noqa: F811
    ev = evidence_copy(source[0], b"{'not': json")
    rec = derive(source[0], [row(1, evidence=[ev])])
    assert rec["problems"] == []
    assert rec["rows"][0]["completion_evidence"] == "unparseable_receipt_evidence"
    assert rec["rows"][0]["positive_completed_red_evidence"] is False


def test_negative_control_a_hand_written_red_claim_is_recomputed_and_cannot_launder_a_row(source):  # noqa: F811
    # The strongest lie: no receipt bytes at all, but the row claims positive red evidence.
    rec = derive(source[0], [row(1, completion="red_receipt_evidence")])
    [r] = rec["rows"]
    assert r["positive_completed_red_evidence"] is False
    assert r["completion_evidence"] == "no_receipt_evidence"
    assert any("completion_evidence is `red_receipt_evidence`" in x for x in rec["problems"])
    # An accurate field is kept as a field, but the artifact still recomputes it.
    raw = json.dumps({"all_steps_passed": False}).encode()
    ev = evidence_copy(source[0], raw)
    rec = derive(source[0], [row(1, evidence=[ev], completion="red_receipt_evidence")])
    assert rec["problems"] == []
    [r] = rec["rows"]
    assert r["completion_evidence_in_row"] == "red_receipt_evidence"
    assert r["migration"]["legacy_row_migrated_in_memory"] is False
    assert r["completion_evidence_verification"] == "recomputed_from_evidence"
    assert r["positive_completed_red_evidence"] is True


def test_negative_control_unavailable_bytes_make_a_red_claim_unverified_never_positive(source):  # noqa: F811
    ev = {"path": RECEIPT, "copy": None, "sha256": "f" * 64, "bytes": 3_000_000}
    rec = derive(source[0], [row(1, evidence=[ev], completion="red_receipt_evidence")])
    [r] = rec["rows"]
    assert rec["problems"] == []
    assert r["completion_evidence"] == sem.UNAVAILABLE
    assert r["completion_evidence_verification"] == "row_claim_not_recomputable_evidence_unavailable"
    assert r["positive_completed_red_evidence"] is False
    assert r["reader_verdict"] == "no_positive_completed_red_evidence"


def test_negative_control_missing_or_replaced_evidence_bytes_fail_the_migration(source):  # noqa: F811
    repo = source[0]
    raw = json.dumps({"all_steps_passed": False}).encode()
    ev = evidence_copy(repo, raw)
    rec = derive(repo, [row(1, evidence=[ev])])
    assert rec["problems"] == []
    # Remove the byte copy after the row was written: the migration refuses to rely on the claim.
    (repo / ev["copy"]).unlink()
    commit(repo, "the evidence copy removed")
    rec = sem.derive(repo, WAVE)
    assert any("is not committed" in x for x in rec["problems"])
    assert rec["rows"][0]["positive_completed_red_evidence"] is False
    # Restore the path with green bytes under the red evidence name: both the ledger control
    # and the reader's digest comparison see it.
    (repo / ev["copy"]).write_bytes(json.dumps({"all_steps_passed": True}).encode())
    commit(repo, "the evidence copy replaced")
    rec = sem.derive(repo, WAVE)
    assert any("has other bytes" in x or "not the bytes the row names" in x for x in rec["problems"])
    assert rec["rows"][0]["positive_completed_red_evidence"] is False


def test_negative_control_an_unknown_completion_enum_breaks_the_ledger_reader(source):  # noqa: F811
    write_ledger(source[0], [row(1, completion="completed_red")])
    commit(source[0], "ledger with a completion claim outside the type")
    bad = fx.read_ledger(source[0], WAVE)[1]
    assert any("does not say what failed" in x for x in bad)
    assert sem.derive(source[0], WAVE)["problems"]


def test_artifact_shape_refuses_positive_flags_rewrites_and_counts_that_do_not_follow():
    rec = sem.derive(ROOT, WAVE)
    assert sem.artifact_problems(rec, WAVE) == []
    for mutate, said in (
        (lambda r: r["rows"][0].update(positive_completed_red_evidence=True),
         "positive-evidence flag"),
        (lambda r: r["rows"][0].update(migration=None),
         "claims a ledger row was rewritten"),
        (lambda r: r["rows"][0]["migration"].update(ledger_row_rewritten=True),
         "claims a ledger row was rewritten"),
        (lambda r: r.update(rows_with_positive_completed_red_evidence=99),
         "count is not the count"),
        (lambda r: r["rows"][0].update(completion_evidence="completed_red"),
         "unknown completion evidence"),
    ):
        tampered = json.loads(json.dumps(rec))
        mutate(tampered)
        assert any(said in x for x in sem.artifact_problems(tampered, WAVE)), said


def test_rendering_control_legacy_rows_keep_the_historical_outcome_shape_and_typed_rows_explain_themselves():
    legacy = row(1)
    typed = row(1, completion="no_receipt_evidence")
    opened = {"event": "walk_open", "walk": 1, "source_digest": "1" * 64, "head": "a" * 40,
              "session": "reader-test"}
    old_text = fx.render_outcome(WAVE, [opened, legacy])
    new_text = fx.render_outcome(WAVE, [opened, typed])
    assert "completion evidence" not in old_text
    assert "completion evidence `no_receipt_evidence`" in new_text
    assert "no positive evidence of a completed red validation run" in new_text


def test_committed_w15_migration_distinguishes_the_stopped_early_rows_without_rewriting_closure_evidence():
    rec = json.loads((ROOT / sem.out_json(WAVE)).read_text())
    assert sem.artifact_problems(rec, WAVE) == []
    assert rec["ledger"]["step_failed_rows"] == 2
    assert [(r["seq"], r["walk"]) for r in rec["rows"]] == [(4, 1), (7, 2)]
    for r in rec["rows"]:
        assert r["completion_evidence"] == "no_receipt_evidence"
        assert r["positive_completed_red_evidence"] is False
        assert r["reader_verdict"] == "no_positive_completed_red_evidence"
        assert r["stopped_or_interrupted_reading"] == "compatible_but_not_proven"
        assert r["migration"]["legacy_row_migrated_in_memory"] is True
        assert r["migration"]["ledger_row_rewritten"] is False
    lines = []
    assert sem.check(ROOT, WAVE, out=lines.append) == sem.OK, lines
    md = (ROOT / sem.out_md(WAVE)).read_text()
    assert "| 4 | 1 | `local_receipt` | `no_receipt_evidence` | no |" in md
    assert "completed red validation run; only `red_receipt_evidence` is" in md
    # The migration is beside the append-only closure evidence: it rewrites neither the ledger
    # nor the hash-named historical outcome.
    outcome = (ROOT / fx.outcome_path(WAVE)).read_text()
    assert "completion evidence" not in outcome
    assert sem.sha256((ROOT / fx.ledger_path(WAVE)).read_bytes()) == rec["ledger"]["sha256"]
