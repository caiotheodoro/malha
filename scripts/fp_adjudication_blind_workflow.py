#!/usr/bin/env python3
"""Executable blind-labeling workflow layer for the absent human FP adjudication.

POST HOC (docs/DECISIONS.md D309). Nobody has judged anything and this script judges
nothing. It does not edit the D116 protocol, the D172 adjudication instruments, the
D208-D240 execution cascade, the D276 packet machinery or the D299 pre-label contract.
It makes that pre-label contract executable as one workflow layer:

* a machine-readable blinded-labeling state machine, from owner decision through two
  independent labeling passes, import, reconciliation lock/open/check and any later
  adjudication branch;
* a non-writing rater-return archive validator. `fp_execution.return_import` correctly
  imports a valid archive, but before this entry the operator had no separate command
  that validated the same archive and was guaranteed not to place it;
* a scratch lock rehearsal proving that the lock freezes the independent files, the
  worksheet is derived only after the lock, mutation after the lock is detected, and a
  lock is not rewritten;
* an executable consequence-cascade preview binding D240's refresh order to D299's
  future-state propagation plan; and
* an owner packet with the exact operational sequence, the validation commands and the
  refresh rules.

    uv run python scripts/fp_adjudication_blind_workflow.py             # write artifacts
    uv run python scripts/fp_adjudication_blind_workflow.py --check     # byte check
    uv run python scripts/fp_adjudication_blind_workflow.py verify      # read-only audit
    uv run python scripts/fp_adjudication_blind_workflow.py validate-rater-archive \
        --archive <return.tar> --role first --auditor <id> [--sha256 <hex>]
    uv run python scripts/fp_adjudication_blind_workflow.py validate-adjudication-csv \
        --sheet <issued.csv> --filled <returned.csv>
    uv run python scripts/fp_adjudication_blind_workflow.py cascade-preview
    uv run python scripts/fp_adjudication_blind_workflow.py owner-packet --out <new-dir>

The scratch rehearsal uses fixture ids and placeholder values in temporary directories.
The generated artifacts retain counts, hashes, refusal codes and stage names only. They
copy no fixture value, no item id, no verdict, no origin guess and no adjudication answer.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import io
import json
import shutil
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/fp_adjudication_blind_workflow.py"
SCHEMA = "malha-w23-fp-adjudication-blind-workflow-1"
DECISION = "D309"
OUT_DIR = "results/v23_fp_adjudication_blind_workflow"
WORKFLOW_JSON = f"{OUT_DIR}/BLIND_WORKFLOW.json"
WORKFLOW_MD = f"{OUT_DIR}/BLIND_WORKFLOW.md"
IMPORT_JSON = f"{OUT_DIR}/IMPORT_VALIDATION.json"
IMPORT_MD = f"{OUT_DIR}/IMPORT_VALIDATION.md"
LOCKS_JSON = f"{OUT_DIR}/RECONCILIATION_LOCKS.json"
LOCKS_MD = f"{OUT_DIR}/RECONCILIATION_LOCKS.md"
CASCADE_JSON = f"{OUT_DIR}/CONSEQUENCE_CASCADE.json"
CASCADE_MD = f"{OUT_DIR}/CONSEQUENCE_CASCADE.md"
OWNER_JSON = f"{OUT_DIR}/OWNER_PACKET.json"
OWNER_MD = f"{OUT_DIR}/OWNER_PACKET.md"
OWNER_SH = f"{OUT_DIR}/OWNER_PACKET.sh"
REHEARSAL_JSON = f"{OUT_DIR}/WORKFLOW_REHEARSAL.json"
REHEARSAL_MD = f"{OUT_DIR}/WORKFLOW_REHEARSAL.md"
README = f"{OUT_DIR}/README.md"

CONTRACT_DIR = Path("results/v22_fp_adjudication_protocol_contract")
OWNER_CASCADE = Path("results/v22_fp_adjudication_owner_cascade/DEPENDENCY_CASCADE.json")
EXECUTION_OWNER = Path("results/v22/fp_audit/execution/OWNER_DECISION.json")
FIXTURE_A = "wf_fixture_first"
FIXTURE_B = "wf_fixture_second"
FIXTURE_DATE = "2000-01-01"


def _load(name: str):
    key = f"_malha_blind_workflow_{name}"
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


def _dump(obj) -> str:
    return json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def _sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha_file(path: Path) -> str | None:
    return _sha_bytes(path.read_bytes()) if path.is_file() else None


def _source(path: str | Path, role: str) -> dict:
    p = REPO / path
    return {"path": str(path), "role": role, "sha256": _sha_file(p),
            "bytes": p.stat().st_size if p.is_file() else None,
            "present": p.is_file()}


def _read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(newline="", encoding="utf-8") as f:
        rd = csv.DictReader(f)
        return list(rd.fieldnames or []), list(rd)


def _csv_text(columns: list[str], rows: list[dict[str, str]]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=columns, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()


def _write_csv(path: Path, columns: list[str], rows: list[dict[str, str]]) -> None:
    path.write_text(_csv_text(columns, rows), encoding="utf-8")


# ---------------------------------------------------------------------------
# Validation primitives exposed to the operator
# ---------------------------------------------------------------------------
def validate_rater_archive(archive: Path, role: str, auditor: str,
                           sha256: str | None = None) -> dict:
    """Validate a rater return archive without placing any file.

    This is deliberately separate from `fp_execution.return_import`: a valid result here
    means only that the archive is import-shaped. The operator still runs the real import
    separately, and a refusal writes nothing either way.
    """
    E, P = _load("fp_execution"), _load("fp_protocol")
    rep = {"schema": SCHEMA, "kind": "rater_return_archive_validation", "decision": DECISION,
           "generated_by": SCRIPT, "status": "post_hoc", "archive": str(archive),
           "archive_present": archive.is_file(), "archive_sha256": _sha_file(archive),
           "stated_sha256": sha256, "role": role, "auditor": auditor,
           "writes": [], "problems": [], "ok": False, "exit_code": 1,
           "evidential_status": "non-writing import validation; no verdict or guess is copied"}
    if role not in P.PACKET_ROLES:
        rep["problems"].append({"code": "W00", "what": "role is not first or second"})
        return rep
    if not archive.is_file():
        rep["problems"].append({"code": "I01", "what": "no such archive"})
        return rep
    with tempfile.TemporaryDirectory(prefix="fp_blind_import_validation_") as td:
        stage = Path(td)
        why = E.return_extract(archive, stage, sha256)
        if why:
            code, _, text = why.partition(": ")
            rep["problems"].append({"code": code, "what": text or why})
        else:
            for code, text in E.return_problems(stage, role, auditor, as_repo=False):
                rep["problems"].append({"code": code, "what": text})
    rep["ok"] = not rep["problems"]
    rep["exit_code"] = 0 if rep["ok"] else 1
    rep["operator_disposition"] = (
        "archive is import-shaped; run the real guarded import only when the review stage calls for it"
        if rep["ok"] else
        "do not import; return the listed machine-shaped problem to the sender or repair the packaging process"
    )
    return rep


def validate_adjudication_csv(sheet: Path, filled: Path) -> dict:
    """The D228 adjudication-CSV validator, re-exposed in this workflow without copying answers."""
    X = _load("fp_adjudication_execution_automation")
    rep = X.validate_returned_csv(sheet, filled)
    return {**rep, "schema": SCHEMA, "kind": "workflow_adjudication_csv_validation",
            "generated_by": SCRIPT, "decision": DECISION,
            "writes": [], "evidential_status": "non-writing validation; no answered value is copied"}


# ---------------------------------------------------------------------------
# Scratch fixture rehearsal: executable proof, never review evidence
# ---------------------------------------------------------------------------
def _packet_digest(role: str) -> str:
    man = json.loads((REPO / "results/v22/fp_audit/protocol/PROTOCOL_MANIFEST.json").read_text())
    return man["packets"][role]["sha256_of_listing"]


def _placeholder_sheet(root: Path, sheet: str, who: str) -> tuple[Path, Path]:
    K = _load("fp_packet_completion")
    return K._placeholder(root, sheet, who)


def _guesses_csv(sheet_path: Path, who: str) -> str:
    B = _load("fp_blinding_audit")
    _cols, rows = _read_csv(sheet_path)
    out = []
    for row in rows:
        if not row["verdict"].strip():
            continue
        out.append({"audit_order": row["audit_order"], "fp_id": row["fp_id"],
                    "origin_guess": B.GUESS_LETTERS["d"], "auditor": who,
                    "date": FIXTURE_DATE})
    return _csv_text(B.GUESS_COLUMNS, out)


def _session_jsonl(sheet_path: Path) -> str:
    V = _load("fp_blind_view")
    _cols, rows = _read_csv(sheet_path)
    return "".join(json.dumps({"fp_id": r["fp_id"], "claim_view": V.VIEW,
                               "at": FIXTURE_DATE}, sort_keys=True) + "\n"
                   for r in rows if r["verdict"].strip())


def _archive_fixture(root: Path, who: str, role: str, sheet: str,
                     mutate_csv: bool = False) -> tuple[Path, dict[str, bytes]]:
    E = _load("fp_execution")
    plain = root / f"plain_{who}"
    plain.mkdir(parents=True)
    csv_path, att_path = _placeholder_sheet(plain, sheet, who)
    original_csv = csv_path.read_bytes()
    files = {
        f"verdicts/{who}.csv": original_csv,
        f"verdicts/{who}.attest.json": att_path.read_bytes(),
        f"verdicts/{who}.session.jsonl": _session_jsonl(csv_path).encode(),
        f"blinding/{who}.origin_guess.csv": _guesses_csv(csv_path, who).encode(),
    }
    packet_report = {"ok": True, "sha256_of_listing": _packet_digest(role)}
    man = E.return_manifest(who, role, files, packet_report)
    tar_files = dict(files)
    if mutate_csv:
        tar_files[f"verdicts/{who}.csv"] = original_csv + b" "
    archive = root / f"{who}.return.tar"
    E._tar({**tar_files, E.RETURN_MANIFEST: _dump(man).encode()}, archive)
    return archive, files


def _install_review_fixture(root: Path) -> dict[str, Path | bytes]:
    """Install two fixture sheets outside the repository. Values never leave scratch."""
    C = _load("check_v22_fp_verdicts")
    verdicts, guesses = root / "verdicts", root / "blinding"
    verdicts.mkdir(parents=True)
    guesses.mkdir(parents=True)
    originals = {}
    for who, sheet in ((FIXTURE_A, "primary"), (FIXTURE_B, "reliability")):
        plain = root / f"sheet_{who}"
        plain.mkdir()
        csv_path, att_path = _placeholder_sheet(plain, sheet, who)
        cols, rows = _read_csv(csv_path)
        if who == FIXTURE_B and rows:
            # Force one across-rater fixture disagreement without knowing or keeping any value here.
            rows[0]["verdict"] = next(c for c in C.CODES if c != rows[0]["verdict"])
            _write_csv(csv_path, cols, rows)
        shutil.copyfile(csv_path, verdicts / f"{who}.csv")
        shutil.copyfile(att_path, verdicts / f"{who}.attest.json")
        (guesses / f"{who}.origin_guess.csv").write_text(_guesses_csv(csv_path, who),
                                                          encoding="utf-8")
        originals[who] = (verdicts / f"{who}.csv").read_bytes()
    return {"verdicts": verdicts, "guesses": guesses, "recon": root / "reconciliation",
            "first_csv_bytes": originals[FIXTURE_A]}


def lock_rehearsal(root: Path) -> dict:
    R = _load("fp_review")
    fx = _install_review_fixture(root)
    verdicts, guesses, recon = fx["verdicts"], fx["guesses"], fx["recon"]
    lock = R.recon_lock(verdicts, FIXTURE_A, FIXTURE_B, recon,
                        today=lambda: "2000-01-03", guess_dir=guesses)
    worksheet = R.recon_open(verdicts, FIXTURE_A, FIXTURE_B, recon, guesses)
    report = R.recon_check(verdicts, FIXTURE_A, FIXTURE_B, recon, guesses)
    lock_obj = json.loads(lock.read_text())
    rewrite_refused = False
    try:
        R.recon_lock(verdicts, FIXTURE_A, FIXTURE_B, recon,
                     today=lambda: "2000-01-04", guess_dir=guesses)
    except SystemExit as ex:
        rewrite_refused = "not rewritten" in str(ex)
    target = verdicts / f"{FIXTURE_A}.csv"
    original = target.read_bytes()
    target.write_bytes(original + b" ")
    try:
        _lk, mutation_errors = R._lock_state(verdicts, FIXTURE_A, FIXTURE_B, recon, guesses)
    finally:
        target.write_bytes(original)
    _lk, clean_errors = R._lock_state(verdicts, FIXTURE_A, FIXTURE_B, recon, guesses)
    return {
        "lock_written": lock.is_file(),
        "worksheet_written": worksheet.is_file(),
        "n_shared": report.get("n_shared"),
        "n_disagreement_rows": report.get("n_disagree"),
        "n_resolved_rows": report.get("n_resolved"),
        "check_errors_after_open": len(report.get("errors", [])),
        "lock_file_sha256": _sha_file(lock),
        "lock_freezes_file_count": len(lock_obj.get("files", {})),
        "lock_records_origin_guess_file_count": len(lock_obj.get("origin_guess_files", {})),
        "rewrite_refused": rewrite_refused,
        "mutation_detected_after_lock": bool(mutation_errors),
        "mutation_error_count": len(mutation_errors),
        "clean_after_restore": not clean_errors,
        "all_values_remained_in_temporary_scratch": True,
    }


def workflow_rehearsal() -> dict:
    """Run the executable interface proof in temporary scratch and keep only counts."""
    rows = []
    with tempfile.TemporaryDirectory(prefix="fp_blind_workflow_rehearsal_") as td:
        root = Path(td)
        archive, _files = _archive_fixture(root, FIXTURE_A, "first", "primary")
        valid = validate_rater_archive(archive, "first", FIXTURE_A,
                                       sha256=_sha_file(archive))
        rows.append({"id": "W01_valid_rater_archive",
                     "ok": valid["ok"] and valid["exit_code"] == 0,
                     "what": "a well-formed fixture rater return archive passes non-writing validation",
                     "observed": {"exit_code": valid["exit_code"],
                                  "problem_count": len(valid["problems"]),
                                  "writes": valid["writes"]}})
        bad_archive, _bad_files = _archive_fixture(root, FIXTURE_B, "second", "reliability",
                                                   mutate_csv=True)
        invalid = validate_rater_archive(bad_archive, "second", FIXTURE_B)
        rows.append({"id": "W02_tampered_member_refused",
                     "ok": not invalid["ok"] and any(p["code"] == "I04" for p in invalid["problems"]),
                     "what": "a member differing from its manifest hash is refused before import",
                     "observed": {"exit_code": invalid["exit_code"],
                                  "problem_codes": sorted({p["code"] for p in invalid["problems"]}),
                                  "writes": invalid["writes"]}})
        lock = lock_rehearsal(root / "lockwalk")
        rows.append({"id": "W03_reconciliation_lock",
                     "ok": (lock["lock_written"] and lock["worksheet_written"]
                            and lock["check_errors_after_open"] == 0
                            and lock["n_disagreement_rows"] == 1),
                     "what": "the lock freezes two fixture sheets and the worksheet opens only after it",
                     "observed": {k: lock[k] for k in (
                         "n_shared", "n_disagreement_rows", "n_resolved_rows",
                         "check_errors_after_open", "lock_freezes_file_count",
                         "lock_records_origin_guess_file_count")}})
        rows.append({"id": "W04_lock_immutability",
                     "ok": (lock["rewrite_refused"] and lock["mutation_detected_after_lock"]
                            and lock["clean_after_restore"]),
                     "what": "the lock is not rewritten and a post-lock file mutation is detected",
                     "observed": {"rewrite_refused": lock["rewrite_refused"],
                                  "mutation_error_count": lock["mutation_error_count"],
                                  "clean_after_restore": lock["clean_after_restore"]}})
    contract_errors = _load("fp_adjudication_protocol_contract").verify_committed()
    rows.append({"id": "W05_wave22_contract_current",
                 "ok": not contract_errors,
                 "what": "the D299 pre-label contract pack remains byte-current before this layer builds on it",
                 "observed": {"error_count": len(contract_errors)}})
    cascade = cascade_preview()
    rows.append({"id": "W06_consequence_cascade_preview",
                 "ok": cascade["current_state"] == "no_human_review_started"
                 and cascade["n_present_triggers"] == 0,
                 "what": "the consequence cascade is executable and currently remains in the no-review state",
                 "observed": {"current_state": cascade["current_state"],
                              "n_present_triggers": cascade["n_present_triggers"],
                              "writes": cascade["writes"]}})
    return {"schema": SCHEMA, "kind": "blind_workflow_interface_rehearsal",
            "decision": DECISION, "generated_by": SCRIPT, "status": "post_hoc",
            "evidential_status": (
                "temporary fixture interface evidence; no person judged, no label or adjudication "
                "answer exists, and no fixture value is copied into this record"),
            "fixture_boundary": {
                "ids_used_only_in_temporary_scratch": True,
                "placeholder_values_never_committed": True,
                "item_ids_never_copied_to_this_record": True,
                "repository_review_files_written": 0,
            },
            "rows": rows, "ok": all(r["ok"] for r in rows)}


# ---------------------------------------------------------------------------
# Generated workflow, contracts, cascade and owner packet
# ---------------------------------------------------------------------------
def boundary() -> dict:
    return _load("fp_adjudication_protocol_contract").human_file_boundary()


def _workflow_spec(b: dict) -> dict:
    py = "uv run python"
    X = _load("fp_adjudication_human_package")
    phases: dict[str, list[str]] = {}
    for step in X.operator_steps():
        phases.setdefault(step["phase"], []).append(step["command"])

    def phase_commands(*names: str) -> str:
        return "; ".join(command for name in names for command in phases.get(name, []))

    return {
        "schema": SCHEMA, "kind": "executable_blinded_labeling_workflow",
        "decision": DECISION, "generated_by": SCRIPT, "status": "post_hoc",
        "evidential_status": (
            "executable operational workflow contract; it is not a review, holds no label and "
            "does not start or decide the owner item"),
        "source_inputs": [
            _source(CONTRACT_DIR / "RECONCILIATION_SCHEMA.json", "D299 reconciliation state machine"),
            _source(CONTRACT_DIR / "BLINDED_WORKSHEET_SCHEMA.json", "D299 blind adjudication form contract"),
            _source(CONTRACT_DIR / "CONSEQUENCE_PROPAGATION_PLAN.json", "D299 future-state propagation plan"),
            _source("scripts/fp_protocol.py", "pinned blind review protocol and packet verifier"),
            _source("scripts/fp_execution.py", "rater return pack/import implementation"),
            _source("scripts/fp_review.py", "reconciliation lock/open/check implementation"),
            _source("scripts/fp_adjudication_guard.py", "guarded apply/close/take-back implementation"),
        ],
        "current_tree_boundary": b,
        "stage_machine": [
            {"stage": "W00_no_review_started", "actor": "program", "executable_by_program": True,
             "command": f"{py} {SCRIPT} cascade-preview",
             "precondition": "no owner decision, rater return, lock, worksheet, adjudication or closure file",
             "writes": [], "gate": "the current tree boundary stays pre-label"},
            {"stage": "W01_owner_decision", "actor": "owner", "executable_by_program": False,
             "command": f"{py} scripts/fp_adjudication_execution_automation.py owner-preconditions",
             "precondition": "the owner alone fills the decision template",
             "writes": [str(EXECUTION_OWNER)],
             "gate": "machine rows and owner-decision schema pass; a program never fills the decision"},
            {"stage": "W02_packet_issue_and_verification", "actor": "coordinator_then_raters",
             "executable_by_program": "packet build/check only; reading and judging are human acts",
             "command": ("uv run python scripts/fp_protocol.py packet --role <role> --pool <scratch> --out <dir>; "
                         "uv run python scripts/fp_protocol.py packet-verify --role <role> --packet <dir>"),
             "precondition": "valid owner decision and regenerated evidence pool",
             "writes": ["uncommitted local packets only"],
             "gate": "packet digest, blind view and forbidden-file scan pass"},
            {"stage": "W03_independent_blind_labeling", "actor": "first_and_second_raters",
             "executable_by_program": False,
             "command": ("uv run python scripts/fp_review.py rehearse --pool <scratch>; "
                         "uv run python scripts/fp_review.py review --auditor <id> --pool <scratch>; "
                         "uv run python scripts/fp_review.py review --auditor <id2> --sheet reliability --pool <scratch>; "
                         "uv run python scripts/fp_review.py attest --auditor <id>; "
                         "uv run python scripts/fp_review.py attest --auditor <id2>; "
                         "uv run python scripts/fp_blinding_audit.py guess --auditor <id>; "
                         "uv run python scripts/fp_blinding_audit.py guess --auditor <id2>"),
             "precondition": "each rater has only that rater's packet and no key, truth or other rater sheet",
             "writes": ["verdicts/<rater>.csv", "verdicts/<rater>.attest.json",
                        "verdicts/<rater>.session.jsonl", "blinding/<rater>.origin_guess.csv"],
             "gate": "raters remain independent until the lock; no program supplies or inspects a code"},
            {"stage": "W04_rater_return_validation_before_import", "actor": "coordinator",
             "executable_by_program": True,
             "command": (f"{py} {SCRIPT} validate-rater-archive --archive <return.tar> "
                         "--role <role> --auditor <id> --sha256 <hex>"),
             "precondition": "a return archive arrived out of band",
             "writes": [],
             "gate": "exact members, manifest hashes, protocol/pin hashes, sheet schema, attestation, session log and origin guesses pass"},
            {"stage": "W05_guarded_import", "actor": "coordinator", "executable_by_program": True,
             "command": ("uv run python scripts/fp_execution.py return-import --archive <return.tar> "
                         "--role <role> --auditor <id> --sha256 <hex>"),
             "precondition": "W04 passed and no file/lock names this rater",
             "writes": ["the four-file rater return in the review directories"],
             "gate": "the importer itself re-runs the same refusals before placing anything"},
            {"stage": "W06_reconciliation_lock", "actor": "coordinator", "executable_by_program": True,
             "command": "uv run python scripts/fp_review.py reconcile lock --a $A --b $B",
             "precondition": "both independent filesets are complete and intake-clean before either rater sees the other's code",
             "writes": ["reconciliation/$A__$B.lock.json"],
             "gate": "the lock freezes both CSVs, attestations and origin guesses by hash and is never rewritten"},
            {"stage": "W07_worksheet_open_and_check", "actor": "coordinator_then_raters",
             "executable_by_program": "open/check only; reconciliation discussion is human",
             "command": ("uv run python scripts/fp_review.py reconcile open --a $A --b $B; "
                         "uv run python scripts/fp_review.py reconcile check --a $A --b $B"),
             "precondition": "the lock exists and every locked file still matches it",
             "writes": ["reconciliation/$A__$B.worksheet.csv"],
             "gate": "only resolution fields are writable; independent sheets are immutable"},
            {"stage": "W08_adjudication_branch_only_if_needed", "actor": "adjudicator",
             "executable_by_program": "issue/audit/packet/validate/apply machinery only",
             "command": (phase_commands("2_issue") + "; "
                         + f"{py} {SCRIPT} validate-adjudication-csv --sheet <issued> --filled <returned>"
                         + "; " + phase_commands("3_returned_file")),
             "precondition": "the locked worksheet leaves rows in the owner-selected unresolved scope",
             "writes": ["blinded sheet/key/trail, then only guarded return artifacts"],
             "gate": "x/y order and sides are functions of the lock seed; returned issued cells are unchanged"},
            {"stage": "W09_closure_and_seals", "actor": "coordinator", "executable_by_program": True,
             "command": phase_commands("6_before_closure", "7_closure", "8_seal", "9_verify_reveal"),
             "precondition": "all closure gates, withdrawal/take-back state and unresolved-policy state pass",
             "writes": ["closure and seal records"],
             "gate": "guarded closure refuses open sheets, late files and unresolved across-boundary rows"},
            {"stage": "W10_consequence_refresh", "actor": "coordinator", "executable_by_program": True,
             "command": "uv run python scripts/fp_adjudication_owner_cascade.py refresh",
             "precondition": "any owner/rater/review file appears or changes lawfully",
             "writes": ["owning generated readiness artifacts only"],
             "gate": "never hand-edit generated artifacts; registered inputs and prose do not move automatically"},
        ],
        "hard_boundaries": [
            "independent labels remain primary for agreement and the audit estimate",
            "no rater sees key.csv, truth files, another rater's sheet or the x/y adjudication key",
            "the validator never substitutes for the guarded import and neither command repairs malformed files",
            "the lock is append-only evidence: it is never rewritten, and locked inputs never change after it",
            "no consequence refresh writes a registered result, README/paper wording, a human answer or an owner decision",
        ],
    }


def _command_mode(command: str) -> str:
    if not command.startswith("uv run"):
        return "human_or_manual_instruction"
    if any(x in command for x in ("fp_review.py rehearse", "fp_review.py review",
                                  "fp_review.py attest", "fp_blinding_audit.py guess")):
        return "human_interactive_write"
    if "--dry-run" in command:
        return "dry_run"
    read_markers = ("validate-", "owner-preconditions", "reconcile check", "adj-audit",
                    "guard.py audit", "trail-verify", "guard.py verify", "cascade-preview",
                    "audit-data", "packet-verify")
    if any(x in command for x in read_markers):
        return "read_only_check"
    return "write_after_gate"


def workflow_spec(b: dict) -> dict:
    """The workflow with each semicolon-separated command exposed as machine-readable steps."""
    spec = _workflow_spec(b)
    for stage in spec["stage_machine"]:
        parts = [x.strip() for x in stage["command"].split(";") if x.strip()]
        steps = []
        for n, command in enumerate(parts, 1):
            mode = _command_mode(command)
            steps.append({"order": n, "command": command, "mode": mode,
                          "requires_operator_confirmation": mode == "write_after_gate"})
        stage["command_steps"] = steps
    return spec


def import_contract() -> dict:
    C, E, D, B, P = (_load("check_v22_fp_verdicts"), _load("fp_execution"),
                     _load("fp_adjudication_design"), _load("fp_blinding_audit"),
                     _load("fp_protocol"))
    return {
        "schema": SCHEMA, "kind": "blind_workflow_import_validation_contract",
        "decision": DECISION, "generated_by": SCRIPT, "status": "post_hoc",
        "evidential_status": "machine-readable validation contract; it contains no returned label",
        "source_inputs": [
            _source("scripts/fp_execution.py", "return archive extraction and import checks"),
            _source("scripts/check_v22_fp_verdicts.py", "rater sheet intake checks"),
            _source("scripts/fp_packet_completion.py", "strict answer-sheet schema"),
            _source("scripts/fp_adjudication_execution_automation.py", "returned adjudication CSV validation"),
        ],
        "rater_archive": {
            "validator_command": (f"uv run python {SCRIPT} validate-rater-archive --archive <return.tar> "
                                  "--role <first|second> --auditor <id> [--sha256 <hex>]"),
            "writes_nothing": True,
            "archive_format": "uncompressed tar under the fixed return root",
            "required_members": sorted([*E.return_names("<rater>"), E.RETURN_MANIFEST]),
            "manifest_schema": E.RETURN_SCHEMA,
            "roles": P.PACKET_ROLES,
            "refusal_families": {
                "I01": "archive shape, readability or member set",
                "I02": "the archive bytes do not match the stated SHA-256",
                "I03": "manifest schema, role, protocol hash, pin hash or packet verification",
                "I04": "member bytes differ from manifest hashes",
                "I05": "rater id shape or model/program-shaped id",
                "I06": "sheet schema, intake, role or no judged rows",
                "I07": "attestation JSON/date consistency",
                "I08": "session-log coverage and blind-view consistency",
                "I09": "origin-guess schema, coverage or answer alphabet",
                "I10": "real import only: overwrite or post-lock placement refusal",
            },
            "answer_sheet_columns": C.SHEET_COLUMNS,
            "rater_response_fields": C.FILLED,
            "attestation_keys": C.ATTEST_KEYS,
            "origin_guess_columns": B.GUESS_COLUMNS,
            "strict_validation_reads": [
                "the four returned files", "the return manifest", "the issued public sheets",
                "the evidence records needed by intake warnings",
            ],
            "never_reads": ["sheets/key.csv", "truth files", "another rater's return as a label source"],
        },
        "adjudication_csv": {
            "validator_command": (f"uv run python {SCRIPT} validate-adjudication-csv "
                                  "--sheet <issued.csv> --filled <returned.csv>"),
            "writes_nothing": True,
            "columns": D.SHEET_COLUMNS,
            "response_fields": D.FILL,
            "immutable_issued_fields": [c for c in D.SHEET_COLUMNS if c not in D.FILL],
            "dispositions": [
                "complete_ready_for_guarded_dry_run",
                "incomplete_partial_abstention_confirm_it_is_intentional_then_guarded_dry_run",
                "all_empty_do_not_import_ask_for_a_corrected_file_or_withdraw",
                "malformed_return_to_adjudicator_for_correction_do_not_import",
            ],
        },
        "output_rule": "validators output hashes, counts, line positions and refusal codes, never an answered value",
    }


def locks_contract(b: dict) -> dict:
    R, PC = _load("fp_review"), _load("fp_adjudication_protocol_contract")
    return {
        "schema": SCHEMA, "kind": "reconciliation_lock_operational_contract",
        "decision": DECISION, "generated_by": SCRIPT, "status": "post_hoc",
        "evidential_status": "executable lock contract; no lock or independent label exists in this tree",
        "source_inputs": [
            _source("scripts/fp_review.py", "lock/open/check implementation"),
            _source(CONTRACT_DIR / "RECONCILIATION_SCHEMA.json", "D299 state machine schema"),
            _source("results/v22/fp_audit/protocol/HANDOUT_coordinator.md", "coordinator instructions"),
        ],
        "current_tree_boundary": b,
        "commands": {
            "lock": "uv run python scripts/fp_review.py reconcile lock --a $A --b $B",
            "open": "uv run python scripts/fp_review.py reconcile open --a $A --b $B",
            "check": "uv run python scripts/fp_review.py reconcile check --a $A --b $B",
        },
        "lock_object_required_fields": [
            "schema", "kind", "a", "b", "locked_on", "files", "issued_sheets", "n_shared",
            "n_reliability_items_not_judged_by_both", "shared_ids", "disagree_ids",
            "origin_guess_files", "locked_without_an_origin_guess_by", "independent_table", "rule",
        ],
        "frozen_at_lock": [
            "verdicts/$A.csv", "verdicts/$A.attest.json", "verdicts/$B.csv",
            "verdicts/$B.attest.json", "blinding/$A.origin_guess.csv",
            "blinding/$B.origin_guess.csv",
        ],
        "worksheet_columns": PC.RECON_WORKSHEET_COLUMNS,
        "fill_fields_after_open": PC.RECON_FILL_FIELDS,
        "immutable_issued_fields": [c for c in PC.RECON_WORKSHEET_COLUMNS
                                    if c not in PC.RECON_FILL_FIELDS],
        "preconditions": [
            "both intake reports have zero errors",
            "both raters judge every reliability item unless --allow-partial is an explicit recorded choice",
            "origin guesses exist before the lock unless --allow-no-guess is an explicit recorded choice",
            "the lock happens before either rater sees the other's code",
        ],
        "postconditions_checked": [
            "a lock file is never rewritten",
            "any post-lock mutation of a locked CSV, attestation or origin guess fails lock-state validation",
            "the worksheet is derived from the locked independent files, not hand-selected",
            "resolution fields are blank when the worksheet opens",
        ],
        "checker_entry_points_present": all(callable(getattr(R, n, None))
                                            for n in ("recon_lock", "recon_open", "recon_check")),
    }


def cascade_preview() -> dict:
    """Read-only current consequence state plus the exact refresh cascade."""
    PC = _load("fp_adjudication_protocol_contract")
    b = PC.human_file_boundary()
    dep_path = REPO / OWNER_CASCADE
    dep = json.loads(dep_path.read_text()) if dep_path.is_file() else {}
    triggers = dep.get("triggers", [])
    present = [t["key"] for t in triggers if t.get("present_now")]
    refresh_order = dep.get("refresh_order", [])
    return {
        "schema": SCHEMA, "kind": "blind_workflow_consequence_cascade_preview",
        "decision": DECISION, "generated_by": SCRIPT, "status": "post_hoc",
        "evidential_status": "read-only preview; it refreshes nothing and copies no label",
        "current_tree_boundary": b,
        "current_state": b["state_label"],
        "n_present_triggers": len(present), "present_triggers": present,
        "refresh_command": dep.get("refresh_command"),
        "refresh_order": refresh_order,
        "then_rebuild_this_workflow": f"uv run python {SCRIPT}",
        "trigger_count": len(triggers),
        "triggers": [
            {"key": t.get("key"), "artifact": t.get("artifact"),
             "present_now": bool(t.get("present_now")),
             "appearance_requires_refresh": bool(t.get("appearance_requires_refresh")),
             "stage_effect": t.get("stage_effect"),
             "refresh_command": t.get("refresh_command"),
             "downstream_generated_count": len(t.get("downstream_generated", []))}
            for t in triggers
        ],
        "scientific_consequences_never_automatic": [
            "registered H5 or any registered input",
            "semantic/format recall accounting",
            "README, paper, release or preregistration wording",
            "the primary status of independent labels",
        ],
        "writes": [], "ok": dep.get("ok") is True and not present,
    }


def owner_packet(workflow: dict, imports: dict, cascade: dict) -> dict:
    stages = workflow["stage_machine"]
    return {
        "schema": SCHEMA, "kind": "owner_blind_workflow_packet", "decision": DECISION,
        "generated_by": SCRIPT, "status": "post_hoc",
        "evidential_status": (
            "owner/operator instruction packet; it does not make the owner decision, supply a person, "
            "label an item or adjudicate a disagreement"),
        "current_state": cascade["current_state"],
        "first_owner_action": (
            "The owner alone chooses design, participant ids and unresolved-disagreement policy in "
            f"{EXECUTION_OWNER}; no program may fill those fields"),
        "stage_sequence": [
            {"stage": s["stage"], "actor": s["actor"], "command": s["command"],
             "command_steps": s["command_steps"], "writes": s["writes"], "gate": s["gate"]}
            for s in stages
        ],
        "validation_commands": {
            "rater_archive": imports["rater_archive"]["validator_command"],
            "adjudication_csv": imports["adjudication_csv"]["validator_command"],
        },
        "refresh_rule": {
            "preview_before_acting": f"uv run python {SCRIPT} cascade-preview",
            "after lawful appearance": cascade["refresh_command"],
            "then_rebuild_this_packet": f"uv run python {SCRIPT}",
        },
        "explicit_non_actions": [
            "do not paste a model output into a rater or adjudicator sheet",
            "do not edit an independent CSV, attestation, origin guess, lock or generated artifact by hand",
            "do not import an archive that fails validation or apply a returned CSV before its dry run passes",
            "do not treat reconciliation or adjudication resolutions as primary agreement inputs",
            "do not move H5, prose, release or registered artifacts automatically after closure",
        ],
    }


# ---------------------------------------------------------------------------
# Renderings
# ---------------------------------------------------------------------------
def workflow_md(obj: dict) -> str:
    lines = [
        "# Executable blinded-labeling workflow (D309)", "",
        "Generated by `scripts/fp_adjudication_blind_workflow.py`; do not edit.", "",
        "Nobody has judged anything. This is an executable operational contract over the D299 pre-label contract, not a review artifact and not a label.", "",
        f"Current tree state: `{obj['current_tree_boundary']['state_label']}`.", "",
        "| stage | actor | writes | gate |", "|---|---|---|---|",
    ]
    for s in obj["stage_machine"]:
        writes = "; ".join(s["writes"]) if s["writes"] else "nothing"
        lines.append(f"| `{s['stage']}` | {s['actor']} | {writes} | {s['gate']} |")
    lines += ["", "## Hard boundaries", ""]
    lines += [f"- {x}" for x in obj["hard_boundaries"]]
    lines += ["", "Exact commands are in `BLIND_WORKFLOW.json` and `OWNER_PACKET.md`.", ""]
    return "\n".join(lines)


def import_md(obj: dict) -> str:
    rater = obj["rater_archive"]
    adj = obj["adjudication_csv"]
    lines = [
        "# Import validation contract (D309)", "",
        "Generated by `scripts/fp_adjudication_blind_workflow.py`; do not edit.", "",
        "Both validators are non-writing. They report hashes, counts, line positions and refusal codes, never an answered value.", "",
        "## Rater return archive", "",
        f"- command: `{rater['validator_command']}`",
        f"- required members: `{len(rater['required_members'])}`",
        f"- manifest schema: `{rater['manifest_schema']}`",
        f"- output rule: {obj['output_rule']}", "",
        "| refusal family | meaning |", "|---|---|",
    ]
    lines += [f"| `{k}` | {v} |" for k, v in sorted(rater["refusal_families"].items())]
    lines += [
        "", "## Returned adjudication CSV", "",
        f"- command: `{adj['validator_command']}`",
        f"- response fields: `{', '.join(adj['response_fields'])}`",
        f"- immutable issued fields: `{len(adj['immutable_issued_fields'])}`", "",
        "A validated file is not thereby imported. The guarded import/apply path remains a separate action.", "",
    ]
    return "\n".join(lines)


def locks_md(obj: dict) -> str:
    lines = [
        "# Reconciliation locks (D309)", "",
        "Generated by `scripts/fp_adjudication_blind_workflow.py`; do not edit.", "",
        "No reconciliation lock exists in this tree. These are the executable preconditions and postconditions for the future lock.", "",
        "## Commands", "",
    ]
    lines += [f"- `{k}`: `{v}`" for k, v in obj["commands"].items()]
    lines += ["", "## Preconditions", ""]
    lines += [f"- {x}" for x in obj["preconditions"]]
    lines += ["", "## Postconditions checked", ""]
    lines += [f"- {x}" for x in obj["postconditions_checked"]]
    lines += [
        "", f"Worksheet columns: `{len(obj['worksheet_columns'])}`; fields writable after open: `{', '.join(obj['fill_fields_after_open'])}`.", "",
    ]
    return "\n".join(lines)


def cascade_md(obj: dict) -> str:
    lines = [
        "# Consequence cascade preview (D309)", "",
        "Generated by `scripts/fp_adjudication_blind_workflow.py`; do not edit.", "",
        "This preview writes nothing. It binds observable review-file triggers to the owning refresh cascade and the scientific consequences that never move automatically.", "",
        f"- current state: `{obj['current_state']}`",
        f"- present triggers: `{obj['n_present_triggers']}`",
        f"- refresh command after a lawful appearance: `{obj['refresh_command']}`",
        f"- then rebuild this workflow: `{obj['then_rebuild_this_workflow']}`", "",
        "| trigger | artifact | present now | stage effect |", "|---|---|---|---|",
    ]
    for t in obj["triggers"]:
        lines.append(f"| `{t['key']}` | {t['artifact']} | `{t['present_now']}` | {t['stage_effect']} |")
    lines += ["", "## Never automatic", ""]
    lines += [f"- {x}" for x in obj["scientific_consequences_never_automatic"]]
    lines.append("")
    return "\n".join(lines)


def owner_md(obj: dict) -> str:
    lines = [
        "# Owner packet: blinded FP labeling workflow (D309)", "",
        "Generated by `scripts/fp_adjudication_blind_workflow.py`; do not edit.", "",
        "This packet does not make the owner decision, supply a person, label an item or adjudicate a disagreement. Current state is pre-label.", "",
        "## First owner action", "",
        obj["first_owner_action"], "",
        "## Operational sequence", "",
        "| order | stage | actor | command |", "|---:|---|---|---|",
    ]
    for n, s in enumerate(obj["stage_sequence"], 1):
        cmd = s["command"].replace("|", "\\|")
        lines.append(f"| {n} | `{s['stage']}` | {s['actor']} | `{cmd}` |")
    lines += [
        "", "## Non-writing validators", "",
        f"- rater archive: `{obj['validation_commands']['rater_archive']}`",
        f"- adjudication CSV: `{obj['validation_commands']['adjudication_csv']}`", "",
        "## Refresh rule", "",
        f"- preview before acting: `{obj['refresh_rule']['preview_before_acting']}`",
        f"- after a lawful owner/rater/review file appears: `{obj['refresh_rule']['after lawful appearance']}`",
        f"- then rebuild this packet: `{obj['refresh_rule']['then_rebuild_this_packet']}`", "",
        "## Explicit non-actions", "",
    ]
    lines += [f"- {x}" for x in obj["explicit_non_actions"]]
    lines.append("")
    return "\n".join(lines)


def owner_sh() -> str:
    return """#!/bin/sh
# D309 read-only owner packet checks. This script makes no owner decision and writes no review file.
set -eu
cd "$(dirname "$0")/../.."
echo "== D299 pre-label contract"
uv run python scripts/fp_adjudication_protocol_contract.py --check
echo "== D309 workflow artifacts"
uv run python scripts/fp_adjudication_blind_workflow.py verify
echo "== current consequence preview"
uv run python scripts/fp_adjudication_blind_workflow.py cascade-preview >/dev/null
echo "owner packet checks: ok (no label, adjudication or decision created)"
"""


def rehearsal_md(obj: dict) -> str:
    lines = [
        "# Blind workflow interface rehearsal (D309)", "",
        "Generated by `scripts/fp_adjudication_blind_workflow.py`; do not edit.", "",
        "Temporary fixture ids and placeholder values were used only in scratch. This record keeps counts, hashes, refusal codes and outcomes only; it is not a human label or adjudication.", "",
        "| row | ok | what |", "|---|---|---|",
    ]
    for row in obj["rows"]:
        lines.append(f"| `{row['id']}` | `{'ok' if row['ok'] else 'FAIL'}` | {row['what']} |")
    lines += [
        "", f"Overall: `{'ok' if obj['ok'] else 'FAIL'}`; repository review files written: `0`.", "",
    ]
    return "\n".join(lines)


def readme_md(workflow: dict, rehearsal: dict) -> str:
    return "\n".join([
        "# Blinded FP adjudication workflow operationalization (D309)", "",
        "Generated by `scripts/fp_adjudication_blind_workflow.py`. Nobody has judged anything; this directory holds no verdict, origin guess, adjudication answer or item-level human label.", "",
        "| file | what |", "|---|---|",
        "| `BLIND_WORKFLOW.json`, `.md` | executable blinded-labeling stage machine built on the D299 contract |",
        "| `IMPORT_VALIDATION.json`, `.md` | non-writing rater-archive and adjudication-CSV validation contract |",
        "| `RECONCILIATION_LOCKS.json`, `.md` | executable reconciliation lock pre/postconditions |",
        "| `CONSEQUENCE_CASCADE.json`, `.md` | read-only trigger/refresh cascade and scientific non-movement boundary |",
        "| `OWNER_PACKET.json`, `.md`, `.sh` | owner/operator packet and read-only checks |",
        "| `WORKFLOW_REHEARSAL.json`, `.md` | temporary-scratch interface proof: archive validation and lock immutability |", "",
        f"Current state: `{workflow['current_tree_boundary']['state_label']}`; rehearsal rows: `{len(rehearsal['rows'])}`; rehearsal: `{'ok' if rehearsal['ok'] else 'FAIL'}`.", "",
    ])


def build_objects() -> dict[str, object]:
    b = boundary()
    workflow = workflow_spec(b)
    imports = import_contract()
    locks = locks_contract(b)
    cascade = cascade_preview()
    owner = owner_packet(workflow, imports, cascade)
    rehearsal = workflow_rehearsal()
    return {"boundary": b, "workflow": workflow, "imports": imports, "locks": locks,
            "cascade": cascade, "owner": owner, "rehearsal": rehearsal}


def files() -> tuple[dict[str, str], dict[str, object]]:
    obj = build_objects()
    fs = {
        WORKFLOW_JSON: _dump(obj["workflow"]),
        WORKFLOW_MD: workflow_md(obj["workflow"]),
        IMPORT_JSON: _dump(obj["imports"]),
        IMPORT_MD: import_md(obj["imports"]),
        LOCKS_JSON: _dump(obj["locks"]),
        LOCKS_MD: locks_md(obj["locks"]),
        CASCADE_JSON: _dump(obj["cascade"]),
        CASCADE_MD: cascade_md(obj["cascade"]),
        OWNER_JSON: _dump(obj["owner"]),
        OWNER_MD: owner_md(obj["owner"]),
        OWNER_SH: owner_sh(),
        REHEARSAL_JSON: _dump(obj["rehearsal"]),
        REHEARSAL_MD: rehearsal_md(obj["rehearsal"]),
        README: readme_md(obj["workflow"], obj["rehearsal"]),
    }
    return fs, obj


def write_files(fs: dict[str, str]) -> None:
    for rel, text in fs.items():
        p = REPO / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")


def leaks(texts: dict[str, str] | None = None) -> list[str]:
    """Item-id and fixture-value leak scan over this pack's own artifacts."""
    if texts is None:
        root = REPO / OUT_DIR
        texts = {f"{OUT_DIR}/{p.name}": p.read_text(encoding="utf-8")
                 for p in sorted(root.iterdir()) if p.is_file()} if root.is_dir() else {}
    own = {k: v for k, v in texts.items() if k.startswith(OUT_DIR)}
    sample = REPO / "results/v22/fp_audit/sheets/sheet_primary.csv"
    _cols, rows = _read_csv(sample)
    ids = [r["fp_id"] for r in rows]
    problems = []
    for rel, text in sorted(own.items()):
        for forbidden in (FIXTURE_A, FIXTURE_B, "dryrun_packet_completion",
                          "DRY RUN placeholder written by scripts/fp_packet_completion.py"):
            if forbidden in text:
                problems.append(f"{rel}: fixture identifier or placeholder text copied")
        hits = [x for x in ids if x in text]
        if hits:
            problems.append(f"{rel}: {len(hits)} sampled item id(s) copied")
    return sorted(set(problems))


def verify_committed() -> list[str]:
    fs, obj = files()
    errs = []
    for rel, text in fs.items():
        p = REPO / rel
        if not p.is_file():
            errs.append(f"{rel}: missing")
        elif p.read_text(encoding="utf-8") != text:
            errs.append(f"{rel}: not the rendering of {SCRIPT}")
    if not obj["rehearsal"]["ok"]:
        errs.append("the scratch workflow rehearsal does not hold")
    if obj["cascade"]["current_state"] != "no_human_review_started":
        errs.append("the current tree is not in the pre-label no-review state")
    if not obj["locks"]["checker_entry_points_present"]:
        errs.append("an operational reconciliation entry point is absent")
    errs += leaks(fs)
    return errs


def write_owner_packet(out: Path) -> dict:
    """Write a local owner packet copy; never writes inside the repository review tree."""
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"{out} is not empty; a packet is written to a new or empty directory")
    fs, obj = files()
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for rel in (OWNER_MD, OWNER_JSON, OWNER_SH, WORKFLOW_JSON, IMPORT_JSON, LOCKS_JSON,
                CASCADE_JSON):
        dst = out / Path(rel).name
        dst.write_text(fs[rel], encoding="utf-8")
        written.append({"path": dst.name, "sha256": _sha_file(dst)})
    manifest = {"schema": SCHEMA, "kind": "local_owner_blind_workflow_packet",
                "decision": DECISION, "generated_by": SCRIPT, "status": "post_hoc",
                "current_state": obj["cascade"]["current_state"], "files": written,
                "contains_no_label_or_adjudication": True}
    (out / "OWNER_PACKET_MANIFEST.json").write_text(_dump(manifest), encoding="utf-8")
    return {**manifest, "out": str(out), "ok": True}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="write nothing; fail unless committed bytes are current")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("verify")
    sub.add_parser("cascade-preview")
    v = sub.add_parser("validate-rater-archive")
    v.add_argument("--archive", type=Path, required=True)
    v.add_argument("--role", choices=["first", "second"], required=True)
    v.add_argument("--auditor", required=True)
    v.add_argument("--sha256")
    a = sub.add_parser("validate-adjudication-csv")
    a.add_argument("--sheet", type=Path, required=True)
    a.add_argument("--filled", type=Path, required=True)
    o = sub.add_parser("owner-packet")
    o.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)

    if args.cmd == "verify":
        errs = verify_committed()
        for e in errs:
            print(f"ERROR {e}")
        print("fp adjudication blind workflow verify: " + ("FAIL" if errs else "ok"))
        return 1 if errs else 0
    if args.cmd == "cascade-preview":
        out = cascade_preview()
        print(_dump(out), end="")
        print(f"fp adjudication blind workflow cascade: {out['current_state']}")
        return 0 if out["ok"] else 2
    if args.cmd == "validate-rater-archive":
        out = validate_rater_archive(args.archive, args.role, args.auditor, args.sha256)
        print(_dump(out), end="")
        return out["exit_code"]
    if args.cmd == "validate-adjudication-csv":
        out = validate_adjudication_csv(args.sheet, args.filled)
        print(_dump(out), end="")
        return out["exit_code"]
    if args.cmd == "owner-packet":
        out = write_owner_packet(args.out)
        print(_dump(out), end="")
        return 0

    fs, obj = files()
    leaked = leaks(fs)
    if leaked:
        print("\n".join(leaked))
        return 1
    stale = [rel for rel, text in fs.items()
             if not (REPO / rel).is_file() or (REPO / rel).read_text(encoding="utf-8") != text]
    if args.check:
        for rel in stale:
            print(f"{rel}: not what {SCRIPT} produces")
        print("fp adjudication blind workflow: " + ("FAIL" if stale or not obj["rehearsal"]["ok"] else "ok"))
        return 1 if stale or not obj["rehearsal"]["ok"] else 0
    if not obj["rehearsal"]["ok"]:
        print("fp adjudication blind workflow: rehearsal FAIL; nothing written")
        return 1
    write_files(fs)
    print(f"wrote {len(fs)} files under {OUT_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
