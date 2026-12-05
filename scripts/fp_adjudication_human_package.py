#!/usr/bin/env python3
"""The exact operator package for a human false-positive adjudication, deepened after D208.

POST HOC (docs/DECISIONS.md D212). Nobody has judged anything and this script judges nothing.
It edits no file of D116, D163, D172, D181, D196 or D208 and no frozen or sealed input. It
adds three things beside them:

1. `OPERATOR_PACKET.md` and `OPERATOR_PACKET.json`: the exact commands of the adjudication
   part of a real review, including the guarded closure/import of D208, the withdrawal,
   the two rollback routes, the seal order and the reveal. The placeholders are shell
   variables; no verdict, code, item id or owner decision is written here;
2. `MISSING_DATA_AUDIT.json`, `.md`: a read-only audit of what the review in this tree is
   missing now (the owner's decision, the raters' four-file returns, reconciliation and
   adjudication files), plus a file-level audit that says exactly which rows of an
   adjudicator's returned CSV lack required fields without printing what any answered row
   says;
3. `PACKAGE_REHEARSAL.json`, `.md`: synthetic reveal/import/rollback rehearsals on the
   scratch placeholder review of the earlier entries. Every filled cell there is a
   placeholder in a temporary directory; none is copied into a committed artifact.

    uv run python scripts/fp_adjudication_human_package.py            # write the directory
    uv run python scripts/fp_adjudication_human_package.py --check    # fail unless current
    uv run python scripts/fp_adjudication_human_package.py verify     # offline, seconds
    uv run python scripts/fp_adjudication_human_package.py audit-current
    uv run python scripts/fp_adjudication_human_package.py audit-data --sheet <csv> --filled <csv>

`audit-current` and `audit-data` read and write nothing. They are not steps of the protocol
of D116; they prepare the operator and change no protocol hash.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import shutil
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/fp_adjudication_human_package.py"
SCHEMA = "malha-v22-fp-adjudication-human-package-1"
DECISION = "D212"
OUT_DIR = "results/v22_fp_adjudication_human_package"
REHEARSAL = f"{OUT_DIR}/PACKAGE_REHEARSAL.json"
REHEARSAL_MD = f"{OUT_DIR}/PACKAGE_REHEARSAL.md"
MISSING = f"{OUT_DIR}/MISSING_DATA_AUDIT.json"
MISSING_MD = f"{OUT_DIR}/MISSING_DATA_AUDIT.md"
PACKET = f"{OUT_DIR}/OPERATOR_PACKET.md"
PACKET_JSON = f"{OUT_DIR}/OPERATOR_PACKET.json"
README = f"{OUT_DIR}/README.md"


def _load(name: str):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _dump(o) -> str:
    return json.dumps(o, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _sha_file(p: Path) -> str:
    return _sha(p.read_bytes())


def _A():
    return _load("fp_adjudication_absence")


def _G():
    return _load("fp_adjudication_guard")


def _H():
    return _load("fp_adjudication_rehearsal")


def _D():
    return _load("fp_adjudication_design")


# ---------------------------------------------------------------------------
# 1. the file-level missing-data audit
def _read_csv(p: Path) -> tuple[list[str], list[dict], str | None]:
    try:
        with p.open(newline="", encoding="utf-8") as f:
            rd = csv.DictReader(f)
            return list(rd.fieldnames or []), list(rd), None
    except (OSError, UnicodeDecodeError, csv.Error) as ex:
        return [], [], str(ex)


def audit_filled_file(sheet: Path, filled: Path) -> dict:
    """Compare an adjudicator's returned CSV with the issued sheet and say which rows lack
    required data. Read-only. A row with both answer fields empty is incomplete but is not
    malformed: the import of D172/D208 intentionally accepts partial abstention. Malformed
    means the import would refuse it. No answered value is copied into this report."""
    D, C = _D(), _load("check_v22_fp_verdicts")
    out = {"schema": SCHEMA, "kind": "adjudicator_file_missing_data_audit",
           "generated_by": SCRIPT, "decision": DECISION, "ok": False, "complete": False,
           "malformed": True, "sheet_present": sheet.is_file(), "filled_present": filled.is_file(),
           "structural_errors": [], "rows_with_issues": [], "counts": {}}
    if not sheet.is_file() or not filled.is_file():
        out["structural_errors"] += [f"{p.name} is absent" for p in (sheet, filled) if not p.is_file()]
        return out
    scols, srows, serr = _read_csv(sheet)
    fcols, frows, ferr = _read_csv(filled)
    if serr or ferr:
        out["structural_errors"] += [x for x in (serr, ferr) if x]
        return out
    if scols != D.SHEET_COLUMNS or fcols != D.SHEET_COLUMNS:
        out["structural_errors"].append("the columns are not the issued adjudication sheet's")
    if len(srows) != len(frows):
        out["structural_errors"].append("the row count is not the issued sheet's")
    fixed = [c for c in D.SHEET_COLUMNS if c not in D.FILL]
    changed = 0
    for s, f in zip(srows, frows, strict=False):
        changed += sum(s.get(c) != f.get(c) for c in fixed)
    if changed:
        out["structural_errors"].append("an issued cell outside the two answer fields changed")
    out.update(sheet_sha256=_sha_file(sheet), filled_sha256=_sha_file(filled),
               n_rows=len(frows))
    rows = []
    counts = {"answered": 0, "missing_verdict": 0, "verdict_missing_notes": 0,
              "notes_without_verdict": 0, "code_outside_codebook": 0,
              "complete_rows": 0}
    for n, r in enumerate(frows, 2):
        v = (r.get("resolved_verdict") or "").strip()
        note = (r.get("resolution_notes") or "").strip()
        missing, malformed = [], []
        if not v:
            missing.append("resolved_verdict")
            counts["missing_verdict"] += 1
        else:
            counts["answered"] += 1
            if not note:
                missing.append("resolution_notes")
                malformed.append("a filled verdict needs resolution_notes")
                counts["verdict_missing_notes"] += 1
            if v not in C.CODES:
                malformed.append("the verdict is outside the codebook")
                counts["code_outside_codebook"] += 1
        if note and not v:
            malformed.append("resolution_notes without a verdict")
            counts["notes_without_verdict"] += 1
        if not missing and not malformed:
            counts["complete_rows"] += 1
        if missing or malformed:
            rows.append({"csv_line": n, "adj_order": r.get("adj_order", ""),
                         "missing": missing, "malformed": malformed})
    out["rows_with_issues"] = rows
    out["counts"] = counts
    # Shape errors and consistency errors block an import. Empty answer pairs do not: they
    # are the partial-abstention case the operator must see before deciding what to do.
    blocking = bool(out["structural_errors"] or counts["verdict_missing_notes"]
                    or counts["notes_without_verdict"] or counts["code_outside_codebook"])
    complete = not blocking and not counts["missing_verdict"]
    reading = ("complete" if complete else
               "malformed: repair the file; do not edit issued cells" if blocking else
               "incomplete: the empty rows are partial abstention, not an import error")
    out.update(ok=True, malformed=blocking, complete=complete, reading=reading)
    return out


# ---------------------------------------------------------------------------
# 2. the review's missing data in this tree
def _file_row(path: Path, required: str, why: str) -> dict:
    return {"path": str(path.relative_to(REPO)) if path.is_absolute() and path.resolve().is_relative_to(REPO) else str(path),
            "required": required, "why": why, "present": path.is_file(),
            "sha256": _sha_file(path) if path.is_file() else None}


def current_audit(root: Path = REPO) -> dict:
    """What the real review in `root` is missing, without opening a verdict or a guess.
    File contents are hashed, never read into the audit. With no valid owner decision the
    per-rater paths cannot be known; that absence is itself the first missing input."""
    P, E, R, C = (_load("fp_protocol"), _load("fp_execution"), _load("fp_review"),
                  _load("check_v22_fp_verdicts"))
    vdir, gdir, rdir = C.VERDICTS, R.GUESS_DIR, R.RECON_DIR
    decision_path = root / E.OWNER_DECISION
    decision, problems = None, []
    if not decision_path.is_file():
        problems = [f"{E.OWNER_DECISION} is absent"]
    else:
        try:
            decision = json.loads(decision_path.read_text())
            problems = E.decision_problems(decision)
        except json.JSONDecodeError:
            problems = ["the decision file is not JSON"]
    rows = [_file_row(decision_path, "required_before_any_packet", "the owner's decision")]
    a = decision.get("first_rater_id") if decision and not problems else None
    b = decision.get("second_rater_id") if decision and not problems else None
    adj = decision.get("adjudicator_id") if decision and not problems else None
    single = decision and decision.get("design") == "single_rater"
    if a:
        for rel, why in ((f"verdicts/{a}.csv", "first rater's sheet"),
                         (f"verdicts/{a}.attest.json", "first rater's attestation"),
                         (f"verdicts/{a}.session.jsonl", "first rater's session log"),
                         (f"blinding/{a}.origin_guess.csv", "first rater's origin guesses")):
            rows.append(_file_row(root / "results/v22/fp_audit" / rel, "required", why))
    else:
        rows.append({"path": "verdicts/<first-id>.*", "required": "not_nameable_yet",
                     "why": "the first rater's four files; the id is in the absent or invalid owner decision",
                     "present": False, "sha256": None})
    if b:
        for rel, why in ((f"verdicts/{b}.csv", "second rater's sheet"),
                         (f"verdicts/{b}.attest.json", "second rater's attestation"),
                         (f"verdicts/{b}.session.jsonl", "second rater's session log"),
                         (f"blinding/{b}.origin_guess.csv", "second rater's origin guesses")):
            rows.append(_file_row(root / "results/v22/fp_audit" / rel, "required", why))
    elif not single:
        rows.append({"path": "verdicts/<second-id>.*", "required": "not_nameable_yet",
                     "why": "the second rater's four files; the id is in the absent or invalid owner decision",
                     "present": False, "sha256": None})
    if a and b:
        base = rdir / f"{a}__{b}"
        rows += [
            _file_row(Path(f"{base}.lock.json"), "required_before_adjudication", "the lock"),
            _file_row(Path(f"{base}.worksheet.csv"), "required_before_adjudication", "the reconciliation worksheet"),
            _file_row(Path(f"{base}.reconciliation.json"), "required_before_closure", "the reconciliation check"),
            _file_row(Path(f"{base}.closure.json"), "required_before_reveal", "the closure")]
        if adj:
            ap = _G().paths(rdir, a, b, adj)
            rows += [
                _file_row(ap["sheet"], "conditional", "the issued adjudication sheet"),
                _file_row(ap["key"], "conditional", "the adjudication draw key"),
                _file_row(ap["trail"], "conditional", "the adjudication trail"),
                _file_row(ap["filled"], "conditional", "the adjudicator's returned file in place"),
                _file_row(ap["noreturn"], "conditional", "the withdrawal record, if unreturned"),
                _file_row(ap["revert"], "conditional", "the ordinary rollback record, if reverted"),
                _file_row(ap["late"], "conditional", "the late-file take-back record, if taken back"),
                _file_row(ap["anchor"], "required_before_reveal", "the adjudication anchor")]
    # Facts about human files already present, by name and hash only. In the current tree
    # there are none; once there are, this says whether companion files are absent.
    present = []
    for csv_path in sorted(vdir.glob("*.csv")):
        who = csv_path.stem
        companions = [csv_path,
                      vdir / f"{who}.attest.json",
                      vdir / f"{who}.session.jsonl",
                      gdir / f"{who}.origin_guess.csv"]
        present.append({"auditor_file_stem": who,
                        "files": [_file_row(p, "observed", "a rater return companion") for p in companions]})
    pre = E.preflight(decision_path)
    machine_rows = [{"id": r["id"], "what": r["what"], "ok": r["ok"], "state": r.get("state"),
                     "problems": r["problems"]} for r in pre["rows"]]
    missing_required = [r["path"] for r in rows if r["required"].startswith("required") and not r["present"]]
    state = P.verify()["state"]
    return {"schema": SCHEMA, "kind": "review_missing_data_audit", "generated_by": SCRIPT,
            "decision": DECISION, "status": "post_hoc", "evidential_status":
                "read-only readiness audit; holds no verdict, no code and no item id",
            "review_state": state, "preflight_verdict": pre["verdict"], "preflight_reason": pre["reason"],
            "owner_decision": {"present": decision_path.is_file(), "valid": decision_path.is_file() and not problems,
                               "problems": problems},
            "inputs": rows, "observed_rater_file_sets": present, "machine_preflight_rows": machine_rows,
            "missing_required_now": missing_required,
            "ok": True,
            "reading": ("no review has started; every absent required row is input not yet supplied"
                        if state == "not_started" else
                        "read the rows: every absent required row is missing data")}


# ---------------------------------------------------------------------------
# 3. the exact operator packet
def operator_steps() -> list[dict]:
    """The exact commands, as data, so the Markdown cannot drift from the machine-readable
    packet. `<...>` values are shell variables the operator sets once. Writes are named."""
    py = "uv run python"
    return [
        {"phase": "0_owner_decision", "when": "before any packet is handed over",
         "command": "if test ! -e results/v22/fp_audit/execution/OWNER_DECISION.json; then cp results/v22/fp_audit/execution/OWNER_DECISION.template.json results/v22/fp_audit/execution/OWNER_DECISION.json; fi",
         "writes": "the owner's decision file only if absent", "gate": "the owner, not a program, replaces every null"},
        {"phase": "0_owner_decision", "when": "after the owner writes the decision",
         "command": f"{py} scripts/fp_execution.py preflight", "writes": "nothing",
         "gate": "exit 0 is go; exit 2 waits on the owner; exit 1 is a wrong record"},
        {"phase": "0_owner_decision", "when": "at the same point and before every later stage",
         "command": f"{py} scripts/fp_adjudication_human_package.py audit-current", "writes": "nothing",
         "gate": "prints exactly which decision, rater, reconciliation and adjudication files are absent"},
        {"phase": "1_lock", "when": "both raters' four files are in place",
         "command": f"{py} scripts/check_v22_fp_verdicts.py --strict", "writes": "nothing",
         "gate": "errors make a sheet unusable"},
        {"phase": "1_lock", "when": "intake has no errors",
         "command": f"{py} scripts/fp_review.py reconcile lock --a \"$A\" --b \"$B\"",
         "writes": "the lock", "gate": "never rewritten"},
        {"phase": "1_lock", "when": "after the lock",
         "command": f"{py} scripts/fp_review.py reconcile open --a \"$A\" --b \"$B\"",
         "writes": "the reconciliation worksheet", "gate": "the independent sheets are not edited"},
        {"phase": "2_issue", "when": "the raters leave an across-boundary disagreement open and the owner chose adjudication",
         "command": f"{py} scripts/fp_adjudication_design.py adj-issue --a \"$A\" --b \"$B\" --adjudicator \"$ADJ\"",
         "writes": "the blind adjudication sheet, key and first trail entry", "gate": "the draw is a function of the lock"},
        {"phase": "2_issue", "when": "immediately after issue",
         "command": f"{py} scripts/fp_adjudication_design.py adj-audit --a \"$A\" --b \"$B\" --adjudicator \"$ADJ\"",
         "writes": "nothing", "gate": "the sides and order are the draw's"},
        {"phase": "3_returned_file", "when": "a file comes back, before importing it",
         "command": f"{py} scripts/fp_adjudication_human_package.py audit-data --sheet \"$SHEET\" --filled \"$FILLED\"",
         "writes": "nothing", "gate": "exactly which rows lack required fields; answered values are not printed"},
        {"phase": "3_returned_file", "when": "the file is repairable or intentionally partial",
         "command": f"{py} scripts/fp_adjudication_guard.py apply --a \"$A\" --b \"$B\" --adjudicator \"$ADJ\" --filled \"$FILLED\" --dry-run",
         "writes": "nothing", "gate": "G04 refuses an all-empty file; N10 refuses a file after withdrawal"},
        {"phase": "3_returned_file", "when": "the dry run accepts",
         "command": f"{py} scripts/fp_adjudication_guard.py apply --a \"$A\" --b \"$B\" --adjudicator \"$ADJ\" --filled \"$FILLED\"",
         "writes": "the returned file in place and the worksheet answers it contains", "gate": "the import is atomic"},
        {"phase": "4_no_return", "when": "the adjudicator does not return the sheet",
         "command": f"{py} scripts/fp_adjudication_absence.py withdraw --a \"$A\" --b \"$B\" --adjudicator \"$ADJ\" --reason \"$REASON\" --dry-run",
         "writes": "nothing", "gate": "only an unreturned sheet can be withdrawn"},
        {"phase": "4_no_return", "when": "the dry run accepts",
         "command": f"{py} scripts/fp_adjudication_absence.py withdraw --a \"$A\" --b \"$B\" --adjudicator \"$ADJ\" --reason \"$REASON\"",
         "writes": "the withdrawal record and trail entry", "gate": "the sheet is void; what it listed returns to the two raters"},
        {"phase": "5_rollback_late", "when": "a late file was applied after withdrawal through the unguarded older tool",
         "command": f"{py} scripts/fp_adjudication_guard.py take-back --a \"$A\" --b \"$B\" --adjudicator \"$ADJ\" --dry-run",
         "writes": "nothing", "gate": "U-codes refuse a closure, a wrong file or a second take-back"},
        {"phase": "5_rollback_late", "when": "the dry run accepts and the review is still open",
         "command": f"{py} scripts/fp_adjudication_guard.py take-back --a \"$A\" --b \"$B\" --adjudicator \"$ADJ\"",
         "writes": "the late take-back record and trail entry; the worksheet returns to its withdrawal bytes",
         "gate": "the late file itself is left in place as evidence of what arrived"},
        {"phase": "5_rollback_ordinary", "when": "a non-late import was wrong and the review is still open",
         "command": f"{py} scripts/fp_adjudication_rehearsal.py revert --a \"$A\" --b \"$B\" --adjudicator \"$ADJ\" --reason wrong_file_applied --dry-run",
         "writes": "nothing", "gate": "X-codes refuse a closure, a changed file or a second reversal"},
        {"phase": "5_rollback_ordinary", "when": "the dry run accepts",
         "command": f"{py} scripts/fp_adjudication_rehearsal.py revert --a \"$A\" --b \"$B\" --adjudicator \"$ADJ\" --reason wrong_file_applied",
         "writes": "the reversal record and trail entry; the sheet is void", "gate": "the file itself is left in place"},
        {"phase": "6_before_closure", "when": "after the raters settle what remains",
         "command": f"{py} scripts/fp_review.py reconcile check --a \"$A\" --b \"$B\"",
         "writes": "the reconciliation report", "gate": "the sheets and guesses are still the locked ones"},
        {"phase": "6_before_closure", "when": "before closure",
         "command": f"{py} scripts/fp_adjudication_guard.py audit --a \"$A\" --b \"$B\"",
         "writes": "nothing", "gate": "names any open D196 gap"},
        {"phase": "7_closure", "when": "the audit refuses nothing",
         "command": f"{py} scripts/fp_adjudication_guard.py close --a \"$A\" --b \"$B\" --dry-run",
         "writes": "nothing", "gate": "the guarded closure of D208"},
        {"phase": "7_closure", "when": "the dry run accepts",
         "command": f"{py} scripts/fp_adjudication_guard.py close --a \"$A\" --b \"$B\"",
         "writes": "the closure", "gate": "never rewritten"},
        {"phase": "8_seal", "when": "immediately after closure",
         "command": f"{py} scripts/fp_execution.py trail-seal --a \"$A\" --b \"$B\"",
         "writes": "the review trail anchor", "gate": "commit it with the closure"},
        {"phase": "8_seal", "when": "after the review trail anchor, if an adjudication sheet was issued",
         "command": f"{py} scripts/fp_adjudication_design.py adj-seal --a \"$A\" --b \"$B\" --adjudicator \"$ADJ\"",
         "writes": "the adjudication close entry and anchor", "gate": "sealed against the same closure"},
        {"phase": "9_verify_reveal", "when": "after both seals",
         "command": f"{py} scripts/fp_execution.py trail-verify --a \"$A\" --b \"$B\"",
         "writes": "nothing", "gate": "the review trail verifies against its anchor"},
        {"phase": "9_verify_reveal", "when": "after both seals, if an adjudication sheet was issued",
         "command": f"{py} scripts/fp_adjudication_guard.py verify --a \"$A\" --b \"$B\" --adjudicator \"$ADJ\"",
         "writes": "nothing", "gate": "reads ordinary, withdrawn, reverted and late-taken-back trails"},
        {"phase": "9_verify_reveal", "when": "only after verification, if an adjudication sheet was issued",
         "command": f"{py} scripts/fp_adjudication_guard.py reveal --a \"$A\" --b \"$B\" --adjudicator \"$ADJ\"",
         "writes": "nothing", "gate": "reads the key after closure; refused before it"},
        {"phase": "10_estimate", "when": "only after closure",
         "command": f"{py} scripts/build_v22_fp_audit.py", "writes": "the audit estimate",
         "gate": "not before closure: it prints results by cell"},
        {"phase": "10_estimate", "when": "after the estimate",
         "command": f"{py} scripts/fp_execution.py sensitivity --a \"$A\" --b \"$B\"",
         "writes": "nothing", "gate": "the readings fixed in the analysis plan"},
    ]


def packet_md() -> str:
    steps = operator_steps()
    L = ["# Operator packet: the human false-positive adjudication (D212)", "",
         "Generated by `scripts/fp_adjudication_human_package.py`; do not edit. POST HOC and",
         "exploratory. Nobody has judged anything; this packet holds no verdict, no code, no",
         "item id and no owner decision. It does not replace the protocol handouts of D116 or",
         "the owner's decision package of D163; it makes the adjudication commands exact and",
         "uses the guarded closure/import of D208.", "",
         "## Set once", "",
         "```bash", "cd <repository-root>",
         "A='<first-rater-id>'", "B='<second-rater-id>'", "ADJ='<adjudicator-id>'",
         "FILLED='<path-to-returned-adjudication-csv>'",
         "REASON=adjudicator_did_not_return   # or adjudicator_declined, adjudicator_unavailable",
         "SHEET=\"results/v22/fp_audit/reconciliation/${A}__${B}.adjudication.${ADJ}.sheet.csv\"",
         "```", "",
         "Run commands from the repository root as written. A `--dry-run` step is not optional",
         "when one is listed: if it refuses, stop and repair the cause; do not repeat it with",
         "writing. Do not call `scripts/fp_protocol.py close` or `adj-apply` of D172 directly:",
         "D208 keeps those older entry points unchanged and the audit records what they cannot",
         "prevent. Do not open the key before the closure and seals.", "",
         "## Commands", "",
         "| phase | when | command | writes | gate |", "|---|---|---|---|---|"]
    for s in steps:
        L.append(f"| `{s['phase']}` | {s['when']} | `{s['command']}` | {s['writes']} | {s['gate']} |")
    L += ["", "## Branches", "",
          "- **Complete or partial returned file.** The missing-data audit says which rows are empty. Empty rows may be intentional abstention; a verdict without notes, notes without a verdict, a changed issued cell or a value outside the codebook is malformed and must be corrected by the adjudicator, never by editing the worksheet.",
          "- **Every row empty.** The guarded import refuses it. Ask for a corrected file or withdraw the sheet with the reason that fits; an empty file is not a withdrawal.",
          "- **No returned file.** Withdraw only after the operator's deadline or the adjudicator's decline/unavailability is known, and record the corresponding reason.",
          "- **Late file after withdrawal.** The guarded import refuses it. If the older unguarded importer already applied it, take it back before closure with the D208 `take-back` branch.",
          "- **Wrong non-late import.** Use the D181 reversal branch before closure. After either rollback the sheet is void; the two raters settle what remains on the worksheet.",
          "- **One rater only.** There is no lock, worksheet or adjudication sheet. The protocol's single-rater path closes with `--a` alone, and the report says there is no agreement statistic.", "",
          "The ordering invariant is strict: issue/audit -> import or withdrawal (and any rollback before closure) -> reconciliation check -> guarded audit and closure -> review-trail seal -> adjudication seal -> verification -> reveal -> estimate. The reveal and the estimate are post-closure steps because they read the key or print results by experimental cell.", ""]
    return "\n".join(L)


# ---------------------------------------------------------------------------
# 4. the synthetic rehearsals
def _copy(src: Path, dst: Path) -> Path:
    shutil.copytree(src, dst)
    return dst


def _rows_ok(rows: list[dict]) -> bool:
    return all(r["ok"] for r in rows)


def rehearsal() -> dict:
    G, H, A, D, P = _G(), _H(), _A(), _D(), _load("fp_protocol")
    E = _load("fp_execution")
    a, b, adj = H._ids()
    rows: list[dict] = []

    def row(group: str, i: str, what: str, holds: bool, **more) -> None:
        rows.append({"group": group, "id": i, "what": what, "ok": bool(holds), **more})

    def prep(t: Path) -> Path:
        H.scratch(t / "s")
        co = t / "s" / "review"
        shas = {r: (t / "s" / f"{r}.sha256").read_text().strip() for r in ("first", "second")}
        G.do(co, "import", role="first", archive=t / "s" / "first.tar", sha256=shas["first"])
        G.do(co, "import", role="second", archive=t / "s" / "second.tar", sha256=shas["second"])
        for name in ("lock", "open", "issue"):
            rep = G.do(co, name)
            if not rep["ok"]:
                raise SystemExit(f"scratch preparation failed at {name}")
        return co

    def finish(c: Path) -> dict:
        st = G.do(c, "settle")
        cl = G.do(c, "close")
        sl = G.do(c, "seal")
        vf = G.do(c, "verify")
        rv = G.do(c, "reveal")
        return {"settled": st["ok"], "closed": cl["ok"] and cl["written"], "sealed": sl["ok"],
                "verified": vf["ok"], "reveal": rv}

    with tempfile.TemporaryDirectory(prefix="fp_adj_human_package_") as td:
        t = Path(td)
        base = prep(t)
        issued = _copy(base, t / "issued")
        n_items = json.loads(G.paths(H._dirs(issued)[2], a, b, adj)["key"].read_text())["n_items"]
        full, partial, empty = t / "full.csv", t / "partial.csv", t / "empty.csv"
        G.do(issued, "fill", out=full)
        n_open = min(2, max(1, n_items - 1))
        G.do(issued, "fill", out=partial, leave_open=n_open)
        G.do(issued, "fill", out=empty, leave_open=n_items)

        # full import, pre-closure reveal refusal, closure, reveal
        c = _copy(issued, t / "full")
        sheet = G.paths(H._dirs(c)[2], a, b, adj)["sheet"]
        audit0 = audit_filled_file(sheet, full)
        before = H.receipt(*H._dirs(c))["tree_sha256"]
        dry = G.do(c, "apply", filled=full, dry_run=True)
        after_dry = H.receipt(*H._dirs(c))["tree_sha256"]
        ap = G.do(c, "apply", filled=full)
        early = G.do(c, "reveal")
        fin = finish(c)
        rv = fin["reveal"]
        row("import_reveal", "P01", "a complete file audits complete, a dry run writes nothing, the guarded import applies it, the reveal is refused before closure (L01), and after closure and seals it counts every placeholder answer",
            audit0["complete"] and not audit0["malformed"] and dry["ok"] and not dry["written"]
            and before == after_dry and ap["ok"] and ap["n_answered"] == n_items
            and not early["ok"] and any(x.startswith("L01") for x in early["refused"])
            and fin["closed"] and fin["verified"] and rv["ok"] and not rv.get("void")
            and rv.get("n_answered") == n_items,
            n_items=n_items, n_answered=rv.get("n_answered"))

        # partial abstention and its missing-data audit
        c = _copy(issued, t / "partial")
        sheet = G.paths(H._dirs(c)[2], a, b, adj)["sheet"]
        auditp = audit_filled_file(sheet, partial)
        ap = G.do(c, "apply", filled=partial)
        fin = finish(c)
        rv = fin["reveal"]
        row("missing_data", "P02", "a partial file is reported incomplete but not malformed: the audit names the exact rows with empty verdict fields, the guarded import accepts the partial abstention, and the reveal counts only the answered rows",
            auditp["ok"] and not auditp["complete"] and not auditp["malformed"]
            and auditp["counts"]["missing_verdict"] == n_open
            and len(auditp["rows_with_issues"]) == n_open
            and all(r["missing"] == ["resolved_verdict"] for r in auditp["rows_with_issues"])
            and ap["ok"] and ap["n_answered"] == n_items - n_open
            and fin["closed"] and fin["verified"] and rv["ok"] and rv.get("n_answered") == n_items - n_open,
            n_empty=n_open, n_answered=rv.get("n_answered"))

        # all-empty file: refused without using the sheet; corrected file then imports
        c = _copy(issued, t / "empty")
        sheet = G.paths(H._dirs(c)[2], a, b, adj)["sheet"]
        audite = audit_filled_file(sheet, empty)
        before = H.receipt(*H._dirs(c))["tree_sha256"]
        ref1 = G.do(c, "apply", filled=empty, dry_run=True)
        ref2 = G.do(c, "apply", filled=empty)
        unchanged = H.receipt(*H._dirs(c))["tree_sha256"] == before
        p = G.paths(H._dirs(c)[2], a, b, adj)
        no_filled_after_refusals = not p["filled"].exists()
        ap = G.do(c, "apply", filled=full)
        fin = finish(c)
        row("missing_data", "P03", "an all-empty file audits incomplete, the guarded import refuses it under G04 with and without writing and leaves the sheet usable, and a corrected file is then imported and revealed",
            audite["ok"] and not audite["complete"] and not audite["malformed"]
            and audite["counts"]["answered"] == 0
            and not ref1["ok"] and not ref2["ok"]
            and any(x.startswith("G04") for x in ref1["refused"] + ref2["refused"])
            and unchanged and no_filled_after_refusals and ap["ok"] and fin["closed"]
            and fin["verified"] and fin["reveal"].get("n_answered") == n_items,
            checks={"audit_empty": audite["ok"] and not audite["complete"] and not audite["malformed"]
                    and audite["counts"]["answered"] == 0,
                    "refused_g04": not ref1["ok"] and not ref2["ok"]
                    and any(x.startswith("G04") for x in ref1["refused"] + ref2["refused"]),
                    "unchanged": unchanged, "no_filled_file": no_filled_after_refusals,
                    "corrected_applied": ap["ok"], "closed": fin["closed"],
                    "verified": fin["verified"],
                    "revealed_all": fin["reveal"].get("n_answered") == n_items})

        # ordinary rollback: imported, then reverted before closure
        c = _copy(issued, t / "ordinary_rollback")
        ap = G.do(c, "apply", filled=full)
        before = H.receipt(*H._dirs(c))["tree_sha256"]
        rdry = G.do(c, "revert", reason=H.REASONS[1], dry_run=True)
        unchanged = H.receipt(*H._dirs(c))["tree_sha256"] == before
        rvrt = G.do(c, "revert", reason=H.REASONS[1])
        fin = finish(c)
        reveal = fin["reveal"]
        row("rollback", "P04", "a wrong ordinary import is taken back before closure with the D181 reversal: the dry run writes nothing, the worksheet returns to its issued bytes, the closed trail verifies, and the reveal is void",
            ap["ok"] and rdry["ok"] and not rdry["written"] and unchanged
            and rvrt["ok"] and rvrt["written"] and rvrt["worksheet_is_as_issued"]
            and fin["closed"] and fin["verified"] and reveal["ok"] and reveal.get("void") is True)

        # withdrawal, late direct import mistake, D208 take-back rollback
        c = _copy(issued, t / "late_rollback")
        wd = G.do(c, "withdraw", reason=A.REASONS[0])
        refused = G.do(c, "apply", filled=full)
        v, g, rc = H._dirs(c)
        raw = D.adj_apply(v, g, rc, a, b, adj, full, P.DRY_DATES["resolve"], False, adj, H.LABEL)
        audit_gap = G.do(c, "audit")
        before = H.receipt(v, g, rc)["tree_sha256"]
        tdry = G.do(c, "take-back", dry_run=True)
        unchanged = H.receipt(v, g, rc)["tree_sha256"] == before
        tb = G.do(c, "take-back")
        fin = finish(c)
        reveal = fin["reveal"]
        row("rollback", "P05", "after a withdrawal the guarded import refuses a late file; when the unguarded older importer is rehearsed as having applied one, the D208 take-back restores the withdrawal worksheet before closure and the reveal counts nothing",
            wd["ok"] and not refused["ok"] and any(x.startswith("N10") for x in refused["refused"])
            and raw["ok"] and raw["written"] and any(x.startswith("G02") for x in audit_gap["refused"])
            and tdry["ok"] and not tdry["written"] and unchanged
            and tb["ok"] and tb["written"] and tb["worksheet_is_as_at_the_withdrawal"]
            and fin["closed"] and fin["verified"] and reveal["ok"] and reveal.get("void") is True
            and reveal.get("late_file_taken_back") is True and reveal.get("n_answered") == 0)

        # withdrawal without any late file: the ordinary missing-adjudicator path still closes void
        c = _copy(issued, t / "withdrawn")
        wd = G.do(c, "withdraw", reason=A.REASONS[1])
        fin = finish(c)
        reveal = fin["reveal"]
        row("rollback", "P06", "a sheet withdrawn as unreturned and never applied closes through the guarded closure, verifies, and its reveal is void with zero answers",
            wd["ok"] and fin["closed"] and fin["verified"] and reveal["ok"]
            and reveal.get("void") is True and reveal.get("no_return") is True
            and reveal.get("n_answered") == 0)

    rec = {"schema": SCHEMA, "kind": "human_adjudication_package_rehearsal", "generated_by": SCRIPT,
           "decision": DECISION, "status": "post_hoc", "evidential_status":
               "synthetic rehearsal on placeholder codes; no human verdict and no model judgment",
           "protocol_sha256": P.protocol_sha256(), "issued_pin_sha256": E._pin_sha(),
           "placeholder_ids": [a, b, adj], "n_items_on_placeholder_sheet": n_items,
           "rows": rows, "holds_a_code_or_an_item": False,
           "ok": _rows_ok(rows)}
    return rec


# ---------------------------------------------------------------------------
# 5. renderings, files and verification
def rehearsal_md(rec: dict) -> str:
    L = ["# Synthetic import, reveal and rollback rehearsals (D212)", "",
         "Generated by `scripts/fp_adjudication_human_package.py` in a temporary directory; do not edit.",
         "Every filled cell was a placeholder. Nobody judged anything and no row here is about a claim,",
         "an arm or a model.", "",
         f"Overall: **{'yes' if rec['ok'] else 'no'}**. The placeholder sheet size is a property of the",
         "synthetic draw, not of a real adjudication.", "",
         "| id | what | holds |", "|---|---|---|"]
    for r in rec["rows"]:
        L.append(f"| {r['id']} | {r['what']} | {'yes' if r['ok'] else 'no'} |")
    L += ["", "The direct unguarded import in P05 is deliberately labelled as the mistake D208 guards",
          "against. It is not an instruction to use that importer.", ""]
    return "\n".join(L)


def missing_md(audit: dict) -> str:
    L = ["# Missing-data audit: human adjudication readiness (D212)", "",
         "Generated by `scripts/fp_adjudication_human_package.py`; do not edit. Read-only. No verdict,",
         "code or item id is copied here.", "",
         f"Review state: `{audit['review_state']}`. Preflight: `{audit['preflight_verdict']}`",
         f"({audit['preflight_reason']}).", "",
         "## Inputs", "", "| path | requirement | why | present |", "|---|---|---|---|"]
    for r in audit["inputs"]:
        L.append(f"| `{r['path']}` | {r['required']} | {r['why']} | {'yes' if r['present'] else 'no'} |")
    L += ["", "## Machine preflight rows", "", "| id | what | ok | state |", "|---|---|---|---|"]
    for r in audit["machine_preflight_rows"]:
        L.append(f"| {r['id']} | {r['what']} | {'yes' if r['ok'] else 'no'} | {r.get('state') or ''} |")
    L += ["", "The file-level command for a returned adjudication CSV is:", "",
          "```bash",
          "uv run python scripts/fp_adjudication_human_package.py audit-data --sheet \"$SHEET\" --filled \"$FILLED\"",
          "```", "",
          "It reports CSV line number and adjudication order for rows missing required fields. Empty",
          "answer pairs are partial abstention; they are distinguished from malformed rows that the",
          "import refuses.", ""]
    return "\n".join(L)


def readme_md(rec: dict, audit: dict) -> str:
    return "\n".join([
        "# Human false-positive adjudication package, deepened (D212)", "",
        "Generated by `scripts/fp_adjudication_human_package.py`. Nobody has judged anything; this",
        "directory holds no verdict, no guess, no reviewer file, no code and no item id.", "",
        "| file | what |", "|---|---|",
        "| `OPERATOR_PACKET.md`, `.json` | exact commands for issue, import, withdrawal, rollback, closure, seal, verification, reveal and estimate |",
        "| `MISSING_DATA_AUDIT.json`, `.md` | what the real review is missing now, plus the read-only returned-file audit contract |",
        "| `PACKAGE_REHEARSAL.json`, `.md` | synthetic import/reveal/rollback rehearsals on placeholder codes |", "",
        f"Rehearsal: {'yes' if rec['ok'] else 'no'}. Review state when generated: `{audit['review_state']}`.", "",
        "This package is not a step of the protocol of D116. It does not edit the earlier adjudication",
        "tools. In particular the unguarded closure/import remain unchanged for provenance, and the",
        "operator packet explicitly routes real use through the guarded D208 commands.", ""])


def files() -> tuple[dict[str, str], dict, dict]:
    audit = current_audit()
    rec = rehearsal()
    packet_json = {"schema": SCHEMA, "kind": "operator_packet", "generated_by": SCRIPT,
                   "decision": DECISION, "status": "post_hoc",
                   "evidential_status": "operator instructions; no verdict and no review data",
                   "variables": {"A": "first rater id", "B": "second rater id",
                                 "ADJ": "adjudicator id", "FILLED": "returned adjudication CSV",
                                 "SHEET": "issued adjudication sheet path derived from the ids"},
                   "ordering_invariant": "issue/audit -> import or withdrawal/rollback -> reconciliation check -> guarded close -> seals -> verification -> reveal -> estimate",
                   "steps": operator_steps()}
    fs = {REHEARSAL: _dump(rec), REHEARSAL_MD: rehearsal_md(rec),
          MISSING: _dump(audit), MISSING_MD: missing_md(audit),
          PACKET: packet_md(), PACKET_JSON: _dump(packet_json),
          README: readme_md(rec, audit)}
    return fs, rec, audit


def leaks(texts: dict[str, str] | None = None) -> list[str]:
    """No generated file holds a code of the codebook, an item id or an evidence sheet name."""
    d = REPO / OUT_DIR
    if texts is None:
        texts = {f"{OUT_DIR}/{q.name}": q.read_text() for q in sorted(d.iterdir())} if d.is_dir() else {}
    errs = _load("fp_execution").leaks(texts)
    return errs + [f"{rel} holds the code `undecidable`" for rel, text in texts.items()
                   if "undecidable" in text]


def verify_offline() -> list[str]:
    P, E = _load("fp_protocol"), _load("fp_execution")
    try:
        rec = json.loads((REPO / REHEARSAL).read_text())
        audit = json.loads((REPO / MISSING).read_text())
        pkt = json.loads((REPO / PACKET_JSON).read_text())
    except (OSError, json.JSONDecodeError):
        return ["a committed package artifact is absent or not JSON"]
    errs = []
    if not rec.get("ok") or any(not r.get("ok") for r in rec.get("rows", [])):
        errs.append("a synthetic rehearsal row does not hold")
    if (rec.get("protocol_sha256"), rec.get("issued_pin_sha256")) != (P.protocol_sha256(), E._pin_sha()):
        errs.append("the rehearsal is of another protocol hash or issued pin")
    if {r["id"] for r in rec.get("rows", [])} != {"P01", "P02", "P03", "P04", "P05", "P06"}:
        errs.append("the rehearsal rows are not the six package rows")
    if audit.get("review_state") != P.verify()["state"]:
        errs.append("the missing-data audit is of another review state")
    if pkt.get("steps") != operator_steps():
        errs.append("the machine-readable operator packet is not the step list")
    joined = "\n".join(s["command"] for s in pkt.get("steps", []))
    if "fp_protocol.py close" in joined or "adj-apply" in joined:
        errs.append("the operator packet names an unguarded closure or import as a command")
    for needed in ("take-back", "revert", "reveal", "fp_adjudication_guard.py close"):
        if needed not in joined:
            errs.append(f"the operator packet lacks {needed}")
    errs += leaks()
    # `verify` is the seconds-long read-only gate: it does not repeat the scratch rehearsal.
    # `--check` is the byte-for-byte rebuild gate and does repeat it.
    rendered = {REHEARSAL_MD: rehearsal_md(rec), MISSING_MD: missing_md(audit),
                PACKET: packet_md(), PACKET_JSON: _dump(pkt),
                README: readme_md(rec, audit)}
    for rel, text in rendered.items():
        if not (REPO / rel).is_file() or (REPO / rel).read_text() != text:
            errs.append(f"{rel} is not the rendering of the committed records")
    return errs


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("verify")
    sub.add_parser("audit-current")
    s = sub.add_parser("audit-data")
    s.add_argument("--sheet", type=Path, required=True)
    s.add_argument("--filled", type=Path, required=True)
    a = ap.parse_args(argv)
    if a.cmd == "verify":
        errs = verify_offline()
        print("\n".join(errs) if errs else "fp adjudication human package verify: ok")
        return 1 if errs else 0
    if a.cmd == "audit-current":
        print(_dump(current_audit()), end="")
        return 0
    if a.cmd == "audit-data":
        out = audit_filled_file(a.sheet, a.filled)
        print(_dump(out), end="")
        return 0 if out["ok"] and not out["malformed"] else 1
    fs, rec, _audit = files()
    leaked = leaks(fs)
    if leaked:
        print("\n".join(leaked))
        return 1
    bad = [rel for rel, text in fs.items()
           if not (REPO / rel).is_file() or (REPO / rel).read_text() != text]
    if a.check:
        for rel in bad:
            print(f"{rel}: not what {SCRIPT} produces")
    else:
        for rel, text in fs.items():
            (REPO / rel).parent.mkdir(parents=True, exist_ok=True)
            (REPO / rel).write_text(text)
        bad = []
    print(f"fp adjudication human package: {'ok' if rec['ok'] and not bad else 'NOT OK'}")
    return 0 if rec["ok"] and not bad else 1


if __name__ == "__main__":
    raise SystemExit(main())
