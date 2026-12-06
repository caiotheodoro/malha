#!/usr/bin/env python3
"""Owner/artifact dependency cascades for the human false-positive adjudication.

POST HOC (docs/DECISIONS.md D240). Nobody has judged anything and this script judges
nothing. It edits no frozen or sealed input and no file of the earlier adjudication
entries. D228 automated regeneration once the operator remembered that it was needed;
this script makes the dependency explicit:

* which owner, rater, reconciliation and adjudicator artifacts invalidate which generated
  readiness artifacts when they appear or change;
* cross-artifact consistency controls that compare hashes, stage records and command
  discipline without copying a verdict, code or item id;
* scratch rollback drills in which synthetic artifact cascades are observed after an
  ordinary reversal, a withdrawal, a negative-control late application and a take-back;
* an exact operator agenda from the present state, with the refresh step after each
  artifact appearance and the guarded dry-run/write pairs.

    uv run python scripts/fp_adjudication_owner_cascade.py            # write artifacts
    uv run python scripts/fp_adjudication_owner_cascade.py --check    # byte check
    uv run python scripts/fp_adjudication_owner_cascade.py verify     # read-only
    uv run python scripts/fp_adjudication_owner_cascade.py refresh [--dry-run]
    uv run python scripts/fp_adjudication_owner_cascade.py agenda
    uv run python scripts/fp_adjudication_owner_cascade.py drills

`refresh` first runs D228's state-dependent refresh, then rewrites only generated cascade
artifacts. It never writes a review file. The drills use the dry-run ids and placeholder
files of the earlier entries in temporary directories only; nothing written there is a
human or model judgment.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import shutil
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/fp_adjudication_owner_cascade.py"
SCHEMA = "malha-v22-fp-adjudication-owner-cascade-1"
DECISION = "D240"
OUT_DIR = "results/v22_fp_adjudication_owner_cascade"
CASCADE = f"{OUT_DIR}/DEPENDENCY_CASCADE.json"
CASCADE_MD = f"{OUT_DIR}/DEPENDENCY_CASCADE.md"
DRILLS = f"{OUT_DIR}/CASCADE_DRILLS.json"
DRILLS_MD = f"{OUT_DIR}/CASCADE_DRILLS.md"
CONTROLS = f"{OUT_DIR}/CROSS_ARTIFACT_CONTROLS.json"
CONTROLS_MD = f"{OUT_DIR}/CROSS_ARTIFACT_CONTROLS.md"
AGENDA = f"{OUT_DIR}/OPERATOR_AGENDA.json"
AGENDA_MD = f"{OUT_DIR}/OPERATOR_AGENDA.md"
README = f"{OUT_DIR}/README.md"

# Generated artifacts whose bytes depend on the review state. The first eight are D219/D228
# artifacts regenerated through D228's own renderer; the rest are this entry's.
DYNAMIC_ARTIFACTS = [
    "results/v22_fp_adjudication_human_package/MISSING_DATA_AUDIT.json",
    "results/v22_fp_adjudication_human_package/MISSING_DATA_AUDIT.md",
    "results/v22_fp_adjudication_human_package/README.md",
    "results/v22_fp_adjudication_execution_automation/OPERATOR_NEXT.json",
    "results/v22_fp_adjudication_execution_automation/OPERATOR_NEXT.md",
    "results/v22_fp_adjudication_execution_automation/OWNER_PRECONDITIONS.json",
    "results/v22_fp_adjudication_execution_automation/OWNER_PRECONDITIONS.md",
    "results/v22_fp_adjudication_execution_automation/README.md",
    CASCADE, CASCADE_MD, CONTROLS, CONTROLS_MD, AGENDA, AGENDA_MD, README,
]
REFRESH_COMMAND = "uv run python scripts/fp_adjudication_owner_cascade.py refresh"

TRIGGERS = [
    {"key": "owner_decision_present", "artifact": "owner decision file",
     "appears_when": "the owner writes the decision file",
     "operator_controls": ["owner-preconditions", "audit-current", "refresh"],
     "stage_effect": "the review leaves the waiting-for-owner stage only when the file is valid"},
    {"key": "first_rater_fileset", "artifact": "first rater's four-file return",
     "appears_when": "the first rater's sheet, attestation, session log and origin guesses are all in place",
     "operator_controls": ["audit-current", "refresh"],
     "stage_effect": "the review waits on the other rater or advances toward the lock"},
    {"key": "second_rater_fileset", "artifact": "second rater's four-file return",
     "appears_when": "the second rater's sheet, attestation, session log and origin guesses are all in place",
     "operator_controls": ["audit-current", "strict-intake", "refresh"],
     "stage_effect": "the lock can be taken when both independent returns are complete"},
    {"key": "reconciliation_lock", "artifact": "independent-verdict lock",
     "appears_when": "the coordinator locks the two independent returns",
     "operator_controls": ["audit-current", "refresh"],
     "stage_effect": "the worksheet can be opened; independent files must not change afterwards"},
    {"key": "reconciliation_worksheet", "artifact": "reconciliation worksheet",
     "appears_when": "the coordinator opens the worksheet",
     "operator_controls": ["audit-current", "refresh"],
     "stage_effect": "open across-boundary rows decide whether adjudication is issued"},
    {"key": "adjudication_issue_set", "artifact": "adjudication sheet, key and trail",
     "appears_when": "the coordinator issues the blind adjudication sheet",
     "operator_controls": ["adjudication-audit", "audit-current", "refresh"],
     "stage_effect": "the review waits on the adjudicator or on withdrawal"},
    {"key": "adjudication_returned_csv_supplied", "artifact": "returned adjudication CSV supplied to the operator",
     "appears_when": "the adjudicator hands a file back, before it is imported",
     "operator_controls": ["validate-csv", "refresh"],
     "stage_effect": "the file is validated; validation alone writes nothing"},
    {"key": "adjudication_filled_in_place", "artifact": "adjudicator's file in place",
     "appears_when": "the guarded import accepts a returned file",
     "operator_controls": ["guarded-audit", "audit-current", "refresh"],
     "stage_effect": "the worksheet carries the imported answers until closure or a rollback"},
    {"key": "withdrawal_record", "artifact": "adjudication no-return record",
     "appears_when": "the coordinator withdraws an unreturned sheet",
     "operator_controls": ["guarded-audit", "audit-current", "refresh"],
     "stage_effect": "the sheet is void and a late guarded import is refused"},
    {"key": "ordinary_revert_record", "artifact": "ordinary adjudication reversal record",
     "appears_when": "a non-late import is taken back before closure",
     "operator_controls": ["guarded-audit", "audit-current", "refresh"],
     "stage_effect": "the worksheet returns to its issued bytes and the sheet is void"},
    {"key": "late_takeback_record", "artifact": "late-file take-back record",
     "appears_when": "a file applied after withdrawal through the unguarded older importer is taken back",
     "operator_controls": ["guarded-audit", "audit-current", "refresh"],
     "stage_effect": "the withdrawal state is restored before closure"},
    {"key": "reconciliation_report", "artifact": "reconciliation check report",
     "appears_when": "the raters settle what remains and the worksheet checks",
     "operator_controls": ["guarded-audit", "audit-current", "refresh"],
     "stage_effect": "the guarded closure audit is next"},
    {"key": "closure_record", "artifact": "review closure",
     "appears_when": "the guarded closure is written",
     "operator_controls": ["seal", "verify", "refresh"],
     "stage_effect": "rollback is no longer available; seals precede reveal"},
    {"key": "review_trail_anchor", "artifact": "review trail anchor",
     "appears_when": "the review trail is sealed against the closure",
     "operator_controls": ["trail-verify", "refresh"],
     "stage_effect": "the review trail must verify against immutable bytes"},
    {"key": "adjudication_anchor", "artifact": "adjudication trail anchor",
     "appears_when": "the adjudication trail is sealed against the same closure",
     "operator_controls": ["guarded-verify", "reveal-after-verification", "refresh"],
     "stage_effect": "the post-closure reveal can run only after verification"},
    {"key": "hand_audit_estimate_recorded", "artifact": "post-closure hand-audit estimate",
     "appears_when": "the post-closure estimate is rebuilt and its status is no longer not_done",
     "operator_controls": ["protocol-verify", "audit-current", "refresh"],
     "stage_effect": "the review can move from estimate outstanding to complete"},
]

for _trigger in TRIGGERS:
    _trigger["appearance_requires_refresh"] = True

BOOLEAN_KEYS = [t["key"] for t in TRIGGERS]


def _load(name: str):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _X():
    return _load("fp_adjudication_execution_automation")


def _H():
    return _load("fp_adjudication_human_package")


def _G():
    return _load("fp_adjudication_guard")


def _R():
    return _load("fp_adjudication_rehearsal")


def _dump(o) -> str:
    return json.dumps(o, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _sha_file(p: Path) -> str | None:
    return _sha(p.read_bytes()) if p.is_file() else None


def _read_json(rel: str) -> dict:
    return json.loads((REPO / rel).read_text())


# ---------------------------------------------------------------------------
# 1. artifact scans. They hash files and count presence; they never copy a cell.
def _audit_json_status(path: Path | None) -> str | None:
    if not path or not path.is_file():
        return None
    try:
        return json.loads(path.read_text()).get("hand_audit", {}).get("status")
    except (json.JSONDecodeError, UnicodeDecodeError, AttributeError):
        return "unreadable"


def scan_review(verdicts: Path, guess_dir: Path, recon: Path, a: str, b: str | None,
                adj: str | None, *, owner_file: Path | None = None,
                external_csv: Path | None = None, audit_json: Path | None = None) -> dict:
    """A presence/hash scan of one review, real or scratch. Parameterized ids mean the same
    code scans the real tree after a valid owner decision and the dry-run tree in drills."""
    G, P, E = _G(), _load("fp_protocol"), _load("fp_execution")

    def fileset(who: str) -> bool:
        return all((({"verdicts": verdicts, "blinding": guess_dir}[kind] / name)).is_file()
                   for kind, name in E.return_names(who).values())

    paths = G.paths(recon, a, b, adj) if b and adj else {}
    trig = {k: False for k in BOOLEAN_KEYS}
    trig["owner_decision_present"] = bool(owner_file and owner_file.is_file())
    trig["first_rater_fileset"] = fileset(a)
    trig["second_rater_fileset"] = bool(b and fileset(b))
    if b:
        trig["reconciliation_lock"] = (recon / f"{a}__{b}.lock.json").is_file()
        trig["reconciliation_worksheet"] = (recon / f"{a}__{b}.worksheet.csv").is_file()
        trig["reconciliation_report"] = (recon / f"{a}__{b}.reconciliation.json").is_file()
    trig["closure_record"] = (recon / P._closure_name(a, b)).is_file()
    trig["review_trail_anchor"] = E._anchor_path(recon, a, b).is_file()
    if paths:
        trig["adjudication_issue_set"] = all(paths[k].is_file() for k in ("sheet", "key", "trail"))
        trig["adjudication_returned_csv_supplied"] = bool(external_csv and external_csv.is_file())
        trig["adjudication_filled_in_place"] = paths["filled"].is_file()
        trig["withdrawal_record"] = paths["noreturn"].is_file()
        trig["ordinary_revert_record"] = paths["revert"].is_file()
        trig["late_takeback_record"] = paths["late"].is_file()
        trig["adjudication_anchor"] = paths["anchor"].is_file()
    audit_status = _audit_json_status(audit_json)
    trig["hand_audit_estimate_recorded"] = audit_status not in (None, "not_done", "unreadable")
    hashes = {}
    for name, path in (("owner_decision", owner_file), ("external_csv", external_csv),
                       ("lock", recon / f"{a}__{b}.lock.json" if b else ""),
                       ("worksheet", paths.get("worksheet") if paths else None),
                       ("sheet", paths.get("sheet") if paths else None),
                       ("key", paths.get("key") if paths else None),
                       ("filled", paths.get("filled") if paths else None),
                       ("closure", recon / P._closure_name(a, b)),
                       ("hand_audit_estimate", audit_json)):
        if isinstance(path, Path) and path.is_file():
            hashes[name] = _sha_file(path)
    return {"triggers": trig, "sha256": hashes, "hand_audit_status": audit_status,
            "n_files": sum(1 for d in (verdicts, guess_dir, recon) if d.is_dir()
                           for q in d.rglob("*") if q.is_file())}


def real_scan() -> dict:
    """The current real tree. With no valid owner decision the per-person paths cannot be
    named; the scan says so rather than inventing ids."""
    H, E, R, C = _H(), _load("fp_execution"), _load("fp_review"), _load("check_v22_fp_verdicts")
    audit = H.current_audit()
    dp = REPO / E.OWNER_DECISION
    decision, problems = None, []
    if not dp.is_file():
        problems = [f"{E.OWNER_DECISION} is absent"]
    else:
        try:
            decision = json.loads(dp.read_text())
            problems = E.decision_problems(decision)
        except json.JSONDecodeError:
            problems = ["the decision file is not JSON"]
    empty = {"triggers": {k: False for k in BOOLEAN_KEYS}, "sha256": {}, "hand_audit_status": None,
             "n_files": 0}
    if decision and not problems:
        a = decision["first_rater_id"]
        b = decision.get("second_rater_id")
        adj = decision.get("adjudicator_id")
        scan = scan_review(C.VERDICTS, R.GUESS_DIR, R.RECON_DIR, a, b, adj, owner_file=dp,
                           audit_json=REPO / "results/v22/fp_audit/fp_audit.json")
    else:
        scan = empty
    audit_json = REPO / "results/v22/fp_audit/fp_audit.json"
    audit_status = _audit_json_status(audit_json)
    scan["hand_audit_status"] = audit_status
    scan["triggers"]["hand_audit_estimate_recorded"] = audit_status not in (None, "not_done", "unreadable")
    if audit_json.is_file():
        scan["sha256"]["hand_audit_estimate"] = _sha_file(audit_json)
    scan.update(owner_decision_valid=bool(decision and not problems), owner_decision_problems=problems,
                review_state=audit["review_state"], preflight_verdict=audit["preflight_verdict"],
                observed_rater_filesets=len(audit.get("observed_rater_file_sets", [])),
                missing_required_now=list(audit.get("missing_required_now", [])))
    return scan


def transition(before: dict, after: dict) -> dict:
    bt, at = before["triggers"], after["triggers"]
    bh, ah = before["sha256"], after["sha256"]
    return {"appeared": sorted(k for k in BOOLEAN_KEYS if not bt.get(k) and at.get(k)),
            "disappeared": sorted(k for k in BOOLEAN_KEYS if bt.get(k) and not at.get(k)),
            "hash_changed": sorted(k for k in sorted(set(bh) & set(ah)) if bh[k] != ah[k]),
            "hash_appeared": sorted(k for k in sorted(set(ah) - set(bh)))}


def dependency_cascade() -> dict:
    scan = real_scan()
    x_errors = _X().verify_offline()
    rows = []
    for t in TRIGGERS:
        present = scan["triggers"].get(t["key"], False)
        rows.append({**t, "present_now": present,
                     "state_now": "present" if present else "absent",
                     "downstream_generated": DYNAMIC_ARTIFACTS,
                     "refresh_command": REFRESH_COMMAND,
                     "appearance_requires_refresh": True,
                     "post_appearance_controls": list(t["operator_controls"])})
    return {"schema": SCHEMA, "kind": "fp_adjudication_dependency_cascade",
            "generated_by": SCRIPT, "decision": DECISION, "status": "post_hoc",
            "evidential_status": "read-only dependency evidence; no verdict, code or item id",
            "refresh_command": REFRESH_COMMAND,
            "refresh_order": [
                "1. run the D228 refresh so the earlier state-dependent artifacts are current",
                "2. render this entry's cascade, controls, agenda and README from the refreshed state",
                "3. read the controls before taking any review action"],
            "scan": scan, "triggers": rows,
            "d228_verify_error_count": len(x_errors),
            "d228_artifacts_current": not x_errors,
            "d228_stale_until_refresh": bool(x_errors),
            "holds_a_code_or_an_item": False,
            "ok": not x_errors}


# ---------------------------------------------------------------------------
# 2. scratch cascade and rollback drills
def _copy(src: Path, dst: Path) -> Path:
    shutil.copytree(src, dst)
    return dst


def _scan_scratch(root: Path, owner_file: Path | None = None,
                  external_csv: Path | None = None) -> dict:
    R = _R()
    a, b, adj = R._ids()
    v, g, r = R._dirs(root)
    return scan_review(v, g, r, a, b, adj, owner_file=owner_file, external_csv=external_csv)


def _scratch_cross_controls(root: Path) -> dict:
    """Independent consistency facts of a scratch review. Output is booleans/counts only."""
    R, G, M, D = _R(), _G(), _load("fp_machine_dry_run"), _load("fp_adjudication_design")
    a, b, adj = R._ids()
    v, _g, r = R._dirs(root)
    p = G.paths(r, a, b, adj)
    out = {}
    if p["lock"].is_file():
        lk = json.loads(p["lock"].read_text())
        pair_files = R._load("fp_review")._pair_files(v, a, b)
        out["lock_file_hashes_match"] = all(q.is_file() and lk["files"].get(n) == _sha_file(q)
                                            for n, q in pair_files.items())
    if p["key"].is_file():
        key = json.loads(p["key"].read_text())
        out["key_names_current_lock_sheet_and_issued_hashes"] = (
            key.get("lock_sha256") == _sha_file(p["lock"])
            and key.get("sheet_sha256") == _sha_file(p["sheet"])
            and key.get("worksheet_sha256_at_issue") == _sha_file(p["worksheet"]))
        if p["trail"].is_file():
            entries = M.trail_read(p["trail"])
            out["adjudication_trail_chain_ok"] = not M.trail_problems(
                entries, D._adj_genesis(key["seed"], R.LABEL))
            out["adjudication_trail_entries"] = len(entries)
        if p["revert"].is_file() or p["late"].is_file():
            out["worksheet_is_as_issued_after_rollback"] = (
                _sha_file(p["worksheet"]) == key.get("worksheet_sha256_at_issue"))
        elif p["filled"].is_file():
            out["worksheet_differs_after_import"] = (
                _sha_file(p["worksheet"]) != key.get("worksheet_sha256_at_issue"))
    return out


def cascade_drills() -> dict:
    """Observe the cascade as synthetic artifacts appear. The owner file in this drill is an
    invalid fixture by design: the drill is about file appearance, not about a decision."""
    R, G, H, D = _R(), _G(), _H(), _load("fp_adjudication_design")
    a, b, adj = R._ids()
    rows: list[dict] = []

    def row(i: str, what: str, holds: bool, **more) -> None:
        rows.append({"id": i, "what": what, "ok": bool(holds), **more})

    with tempfile.TemporaryDirectory(prefix="fp_adj_owner_cascade_") as td:
        t = Path(td)
        R.scratch(t / "s")
        co = t / "s" / "review"
        snaps: list[tuple[str, dict]] = []

        def capture(name: str, owner: Path | None = None, external: Path | None = None,
                    root: Path = co) -> dict:
            scan = _scan_scratch(root, owner, external)
            scan["cross_controls"] = _scratch_cross_controls(root)
            snaps.append((name, scan))
            return scan

        def diff_row(i: str, what: str, expect_added: list[str], before: dict, after: dict,
                     *, expect_hash_changed: list[str] | None = None,
                     no_disappearance: bool = True, controls: list[str] | None = None,
                     extra: bool = True) -> dict:
            d = transition(before, after)
            want_hash = expect_hash_changed or []
            ok = (d["appeared"] == sorted(expect_added)
                  and sorted(d["hash_changed"]) == sorted(want_hash)
                  and (not d["disappeared"] or not no_disappearance) and extra)
            if controls:
                ok = ok and all(after["cross_controls"].get(c) for c in controls)
            row(i, what, ok, transition=d,
                controls={k: after["cross_controls"].get(k) for k in (controls or [])})
            return d

        owner_fixture = t / "OWNER_DECISION.fixture.json"
        s0 = capture("S00_empty_review")
        owner_fixture.write_text('{"fixture":"not an owner decision; cascade drill only"}\n')
        s1 = capture("S01_owner_fixture", owner=owner_fixture)
        diff_row("C01", "the appearance of an owner-decision-shaped file is a cascade trigger even before validity is decided",
                 ["owner_decision_present"], s0, s1)

        shas = {r: (t / "s" / f"{r}.sha256").read_text().strip() for r in ("first", "second")}
        rep = G.do(co, "import", role="first", archive=t / "s" / "first.tar", sha256=shas["first"])
        s2 = capture("S02_first_rater", owner=owner_fixture)
        diff_row("C02", "the first complete rater fileset appears and invalidates the readiness artifacts",
                 ["first_rater_fileset"], s1, s2, extra=rep["ok"])
        rep = G.do(co, "import", role="second", archive=t / "s" / "second.tar", sha256=shas["second"])
        s3 = capture("S03_second_rater", owner=owner_fixture)
        diff_row("C03", "the second complete rater fileset appears",
                 ["second_rater_fileset"], s2, s3, extra=rep["ok"])

        rep = G.do(co, "lock")
        s4 = capture("S04_lock", owner=owner_fixture)
        diff_row("C04", "the lock appears and its file hashes independently match the locked files",
                 ["reconciliation_lock"], s3, s4, extra=rep["ok"],
                 controls=["lock_file_hashes_match"])
        rep = G.do(co, "open")
        s5 = capture("S05_worksheet", owner=owner_fixture)
        diff_row("C05", "the worksheet appears",
                 ["reconciliation_worksheet"], s4, s5, extra=rep["ok"])
        rep = G.do(co, "issue")
        s6 = capture("S06_issue", owner=owner_fixture)
        diff_row("C06", "the adjudication sheet, key and trail appear as one issue set and agree across artifacts",
                 ["adjudication_issue_set"], s5, s6, extra=rep["ok"],
                 controls=["key_names_current_lock_sheet_and_issued_hashes", "adjudication_trail_chain_ok"])
        issued = _copy(co, t / "issued")

        # Ordinary import and reversal branch.
        normal = _copy(issued, t / "normal")
        full = t / "full.csv"
        G.do(normal, "fill", out=full)
        before = _scan_scratch(normal, owner_fixture)
        supplied = _scan_scratch(normal, owner_fixture, full)
        diff_row("C07", "a returned CSV supplied to the operator is itself an appearance trigger before import",
                 ["adjudication_returned_csv_supplied"], before, supplied)
        dry = G.do(normal, "apply", filled=full, dry_run=True)
        after_dry = _scan_scratch(normal, owner_fixture, full)
        row("C08", "the guarded import dry run writes nothing and therefore triggers no new cascade",
            dry["ok"] and not dry["written"] and transition(supplied, after_dry) == {
                "appeared": [], "disappeared": [], "hash_changed": [], "hash_appeared": []},
            transition=transition(supplied, after_dry))
        ap = G.do(normal, "apply", filled=full)
        applied = _scan_scratch(normal, owner_fixture, full)
        applied["cross_controls"] = _scratch_cross_controls(normal)
        diff_row("C09", "the writing guarded import makes the file-in-place trigger appear and changes only expected artifact hashes",
                 ["adjudication_filled_in_place"], supplied, applied,
                 expect_hash_changed=["worksheet"], extra=ap["ok"] and ap["written"],
                 controls=["worksheet_differs_after_import"])
        rdry = G.do(normal, "revert", reason=R.REASONS[1], dry_run=True)
        after_rdry = _scan_scratch(normal, owner_fixture, full)
        row("C10", "the ordinary-rollback dry run writes nothing",
            rdry["ok"] and not rdry["written"] and transition(applied, after_rdry) == {
                "appeared": [], "disappeared": [], "hash_changed": [], "hash_appeared": []},
            transition=transition(applied, after_rdry))
        rv = G.do(normal, "revert", reason=R.REASONS[1])
        reverted = _scan_scratch(normal, owner_fixture, full)
        reverted["cross_controls"] = _scratch_cross_controls(normal)
        diff_row("C11", "the ordinary reversal appears as a rollback trigger and the worksheet is again the issued worksheet",
                 ["ordinary_revert_record"], applied, reverted,
                 expect_hash_changed=["worksheet"], extra=rv["ok"] and rv["written"] and rv["worksheet_is_as_issued"],
                 controls=["worksheet_is_as_issued_after_rollback"])

        # Withdrawal and late-file take-back branch.
        late = _copy(issued, t / "late")
        base = _scan_scratch(late, owner_fixture)
        wd = G.do(late, "withdraw", reason=_load("fp_adjudication_absence").REASONS[0])
        withdrawn = _scan_scratch(late, owner_fixture)
        withdrawn["cross_controls"] = _scratch_cross_controls(late)
        diff_row("C12", "the withdrawal record appears without touching the worksheet",
                 ["withdrawal_record"], base, withdrawn,
                 extra=wd["ok"] and wd["written"])
        w_hash = _sha_file(G.paths(R._dirs(late)[2], a, b, adj)["worksheet"])
        before_refusal = _scan_scratch(late, owner_fixture, full)
        refused = G.do(late, "apply", filled=full)
        after_refusal = _scan_scratch(late, owner_fixture, full)
        row("C13", "the guarded import refuses a late file and the refusal writes nothing",
            (not refused["ok"] and not refused["written"]
             and any(x.startswith("N10") for x in refused["refused"])
             and transition(before_refusal, after_refusal) == {
                 "appeared": [], "disappeared": [], "hash_changed": [], "hash_appeared": []}),
            transition=transition(before_refusal, after_refusal))
        raw = D.adj_apply(*R._dirs(late), a, b, adj, full, _load("fp_protocol").DRY_DATES["resolve"],
                          False, adj, R.LABEL)
        late_applied = _scan_scratch(late, owner_fixture, full)
        late_applied["cross_controls"] = _scratch_cross_controls(late)
        diff_row("C14", "the negative-control unguarded late application is visible as the file-in-place trigger and worksheet movement",
                 ["adjudication_filled_in_place"], after_refusal, late_applied,
                 expect_hash_changed=["worksheet"], extra=raw["ok"] and raw["written"],
                 controls=["worksheet_differs_after_import"])
        tdry = G.do(late, "take-back", dry_run=True)
        after_tdry = _scan_scratch(late, owner_fixture, full)
        row("C15", "the late-file take-back dry run writes nothing",
            tdry["ok"] and not tdry["written"] and transition(late_applied, after_tdry) == {
                "appeared": [], "disappeared": [], "hash_changed": [], "hash_appeared": []},
            transition=transition(late_applied, after_tdry))
        tb = G.do(late, "take-back")
        taken = _scan_scratch(late, owner_fixture, full)
        taken["cross_controls"] = _scratch_cross_controls(late)
        new_w_hash = _sha_file(G.paths(R._dirs(late)[2], a, b, adj)["worksheet"])
        diff_row("C16", "the late take-back record appears and the worksheet returns to the withdrawal bytes",
                 ["late_takeback_record"], late_applied, taken,
                 expect_hash_changed=["worksheet"],
                 extra=tb["ok"] and tb["written"] and new_w_hash == w_hash,
                 controls=["worksheet_is_as_issued_after_rollback"])

    rec = {"schema": SCHEMA, "kind": "fp_adjudication_owner_cascade_drills",
           "generated_by": SCRIPT, "decision": DECISION, "status": "post_hoc",
           "evidential_status": "synthetic artifact-appearance and rollback drills; no human or model judgment",
           "protocol_sha256": _load("fp_protocol").protocol_sha256(),
           "issued_pin_sha256": _load("fp_execution")._pin_sha(),
           "source_rehearsal_protocol_sha256": json.loads((REPO / H.REHEARSAL).read_text())["protocol_sha256"],
           "owner_fixture_was_valid": False,
           "negative_control": "one late application uses the unguarded older importer in scratch only",
           "rows": rows, "holds_a_code_or_an_item": False,
           "ok": all(r["ok"] for r in rows)}
    return rec


# ---------------------------------------------------------------------------
# 3. exact operator agenda
def _phase(*phases: str) -> list[str]:
    return [s["command"] for s in _H().operator_steps() if s["phase"] in phases]


def operator_agenda() -> dict:
    X = _X()
    nxt = X.operator_next_here()
    scan = real_scan()
    trig = scan["triggers"]
    refresh = [REFRESH_COMMAND]
    audit = ["uv run python scripts/fp_adjudication_human_package.py audit-current", *refresh]

    def step(i: str, title: str, trigger: str, commands: list[str], branch: str = "main",
             gate: str = "") -> dict:
        return {"id": i, "title": title, "branch": branch, "trigger_key": trigger,
                "trigger_present_now": bool(trig.get(trigger)),
                "state": "complete_or_present" if trig.get(trigger) else "waiting",
                "commands": commands, "gate": gate,
                "after_any_artifact_appears": audit}

    steps = [
        step("A00", "owner decision", "owner_decision_present",
             ["if test ! -e results/v22/fp_audit/execution/OWNER_DECISION.json; then cp results/v22/fp_audit/execution/OWNER_DECISION.template.json results/v22/fp_audit/execution/OWNER_DECISION.json; fi",
              "# the owner, not a program, replaces every null in the decision file",
              "uv run python scripts/fp_adjudication_execution_automation.py owner-preconditions",
              *audit],
             gate="exit 0 of owner-preconditions is go; exit 2 still waits on the owner; exit 1 is a wrong record"),
        step("A01", "first rater return complete", "first_rater_fileset", audit,
             gate="all four companion files are present by hash; do not open answered cells for the cascade"),
        step("A02", "second rater return complete", "second_rater_fileset",
             ["uv run python scripts/check_v22_fp_verdicts.py --strict", *audit],
             gate="strict intake has no errors before the lock"),
        step("A03", "independent-verdict lock", "reconciliation_lock", _phase("1_lock")[:2] + audit,
             gate="the lock is never rewritten"),
        step("A04", "reconciliation worksheet", "reconciliation_worksheet", _phase("1_lock")[2:] + audit,
             gate="the independent sheets are not edited"),
        step("A05", "adjudication issue set", "adjudication_issue_set", _phase("2_issue") + audit,
             gate="the draw is a function of the lock and the audit refuses nothing"),
        step("A06", "returned adjudication CSV", "adjudication_returned_csv_supplied",
             ["uv run python scripts/fp_adjudication_execution_automation.py validate-csv --sheet \"$SHEET\" --filled \"$FILLED\"",
              *_phase("3_returned_file")[1:], *audit],
             branch="returned file", gate="validate first; dry-run import; write only if the dry run accepts"),
        step("A07", "withdrawal record", "withdrawal_record", _phase("4_no_return") + audit,
             branch="no return", gate="only an unreturned sheet can be withdrawn"),
        step("A08", "ordinary reversal record", "ordinary_revert_record", _phase("5_rollback_ordinary") + audit,
             branch="wrong non-late import", gate="before closure only; dry run first"),
        step("A09", "late-file take-back record", "late_takeback_record", _phase("5_rollback_late") + audit,
             branch="late file already applied by the unguarded older tool", gate="before closure only; dry run first"),
        step("A10", "reconciliation report and closure", "closure_record",
             _phase("6_before_closure", "7_closure") + audit,
             gate="the D208 audit refuses nothing before the guarded closure"),
        step("A11", "seals, verification and reveal", "adjudication_anchor",
             _phase("8_seal", "9_verify_reveal") + audit,
             gate="reveal only after both seals and verification"),
        step("A12", "post-closure estimate", "hand_audit_estimate_recorded",
             _phase("10_estimate") + ["uv run python scripts/fp_protocol.py verify"] + audit,
             gate="the estimate is post-closure because it reads results by cell"),
    ]
    return {"schema": SCHEMA, "kind": "fp_adjudication_exact_operator_agenda",
            "generated_by": SCRIPT, "decision": DECISION, "status": "post_hoc",
            "evidential_status": "operator agenda; no verdict, code or item id",
            "active_stage": nxt["stage"], "waits_on": nxt["waits_on"], "exit_code": nxt["exit_code"],
            "shell_setup": X.shell_setup(), "current_next_step": nxt,
            "universal_refresh_command": REFRESH_COMMAND,
            "steps": steps,
            "ordering_invariant": "artifact appearance -> audit-current and refresh -> stage gate -> dry run -> writing command -> audit-current and refresh",
            "says": "the agenda names the steps and takes none"}


# ---------------------------------------------------------------------------
# 4. cross-artifact controls
def real_review_consistency(dep: dict) -> dict:
    """Conditional consistency between real review artifacts, once a valid owner decision
    names the ids. Read-only; output is booleans, states and error counts, never cell data."""
    E, R, C, G, D = (_load("fp_execution"), _load("fp_review"), _load("check_v22_fp_verdicts"),
                     _G(), _load("fp_adjudication_design"))
    dp = REPO / E.OWNER_DECISION
    decision, problems = None, []
    if dp.is_file():
        try:
            decision = json.loads(dp.read_text())
            problems = E.decision_problems(decision)
        except json.JSONDecodeError:
            problems = ["the decision file is not JSON"]
    else:
        problems = [f"{E.OWNER_DECISION} is absent"]
    if not decision or problems:
        return {"evaluated": False, "reason": "owner decision absent or invalid",
                "gap_consistency_ok": True, "lock_consistency_ok": True,
                "sheet_states": [], "lock_error_count": 0}
    a = decision["first_rater_id"]
    b = decision.get("second_rater_id")
    trig = dep["scan"]["triggers"]
    out = {"evaluated": bool(b), "reason": "two-rater review" if b else "single-rater review",
           "gap_consistency_ok": True, "lock_consistency_ok": True,
           "sheet_states": [], "lock_error_count": 0}
    if not b:
        return out
    policy = decision.get("unresolved_across_the_defensible_boundary")
    gaps = G.gaps(C.VERDICTS, R.GUESS_DIR, R.RECON_DIR, a, b, policy, D.ADJ_LABEL)
    states = sorted(s["state"] for s in gaps.get("sheets", []))
    withdrawn = {"withdrawn_unreturned", "late_file_applied", "late_file_taken_back"}
    filled = {"returned", "empty_file_applied", "late_file_applied", "late_file_taken_back"}
    comparisons = {
        "issue_set_matches_sheet_inventory": trig["adjudication_issue_set"] == bool(states),
        "withdrawal_record_matches_trail_state": trig["withdrawal_record"] == bool(withdrawn & set(states)),
        "ordinary_revert_matches_trail_state": trig["ordinary_revert_record"] == ("reverted" in states),
        "late_takeback_matches_trail_state": trig["late_takeback_record"] == ("late_file_taken_back" in states),
        "filled_file_matches_trail_state": trig["adjudication_filled_in_place"] == bool(filled & set(states)),
    }
    out["sheet_states"] = states
    out["gap_comparisons"] = comparisons
    out["gap_consistency_ok"] = all(comparisons.values())
    if trig["reconciliation_lock"]:
        try:
            _lk, lock_errors = R._lock_state(C.VERDICTS, a, b, R.RECON_DIR, R.GUESS_DIR)
        except SystemExit:
            lock_errors = ["lock state could not be read"]
        out["lock_error_count"] = len(lock_errors)
        out["lock_consistency_ok"] = not lock_errors
    return out


def cross_artifact_controls(dep: dict | None = None, drills: dict | None = None,
                            agenda: dict | None = None) -> dict:
    X, H = _X(), _H()
    dep = dep or dependency_cascade()
    agenda = agenda or operator_agenda()
    if drills is None and (REPO / DRILLS).is_file():
        drills = _read_json(DRILLS)
    pre = X.owner_preconditions()
    nxt = X.operator_next_here()
    audit = H.current_audit()
    rows = []

    def ctl(i: str, what: str, ok: bool, **more) -> None:
        rows.append({"id": i, "what": what, "ok": bool(ok), **more})

    xerrs = X.verify_offline()
    ctl("X01", "the D228 execution-automation artifacts are current before this cascade is read",
        not xerrs, error_count=len(xerrs))
    ctl("X02", "owner-decision presence and validity agree across the missing-data audit and precondition record",
        pre["decision_present"] == audit["owner_decision"]["present"]
        and pre["decision_valid"] == audit["owner_decision"]["valid"]
        and pre["review_state"] == audit["review_state"])
    ctl("X03", "the agenda's active stage is the corrected operator-next stage and carries the same exit discipline",
        agenda["active_stage"] == nxt["stage"] and agenda["waits_on"] == nxt["waits_on"]
        and agenda["exit_code"] == nxt["exit_code"])
    ctl("X04", "every dependency trigger names every state-dependent generated artifact and the one refresh command",
        all(r["downstream_generated"] == DYNAMIC_ARTIFACTS and r["refresh_command"] == REFRESH_COMMAND
            for r in dep["triggers"]))
    ctl("X05", "the trigger keys of the graph are exactly the keys the scanner can observe",
        sorted(r["key"] for r in dep["triggers"]) == sorted(BOOLEAN_KEYS)
        and set(dep["scan"]["triggers"]) == set(BOOLEAN_KEYS))
    ctl("X06", "the refresh contract is the D228 write list followed by exactly this entry's dynamic files, with no review-file write",
        X.audit_regeneration_spec()["writes"] == DYNAMIC_ARTIFACTS[:8]
        and sorted((CASCADE, CASCADE_MD, CONTROLS, CONTROLS_MD, AGENDA, AGENDA_MD, README))
        == sorted(DYNAMIC_ARTIFACTS[8:]))
    rb = _read_json(X.ROLLBACK) if (REPO / X.ROLLBACK).is_file() else {"commands": {}}
    cmds = rb.get("commands", {})
    ctl("X07", "every rollback route in the D228 artifact is a dry-run/write pair and uses guarded tools",
        bool(cmds) and all(len(v) == 2 and v[0].endswith("--dry-run") and not v[1].endswith("--dry-run")
                           for v in cmds.values())
        and "fp_protocol.py close" not in json.dumps(cmds) and "adj-apply" not in json.dumps(cmds))
    ctl("X08", "the drill record is the sixteen-row synthetic cascade record and every row holds",
        bool(drills) and drills.get("ok") and len(drills.get("rows", [])) == 16)
    ctl("X09", "the drill record is of the same protocol and issued-pin hashes as the committed review artifacts",
        bool(drills) and drills.get("protocol_sha256") == _load("fp_protocol").protocol_sha256()
        and drills.get("issued_pin_sha256") == _load("fp_execution")._pin_sha())
    ctl("X10", "the agenda carries the rollback branches and every writing rollback command follows its dry run",
        {"A08", "A09"} <= {s["id"] for s in agenda["steps"]}
        and all(any(c.endswith("--dry-run") for c in s["commands"]) for s in agenda["steps"]
                if s["id"] in {"A08", "A09"}))
    joined = json.dumps(agenda) + json.dumps(dep)
    ctl("X11", "no agenda or cascade command names the unguarded closure/import as an operator instruction",
        "fp_protocol.py close" not in joined and "adj-apply" not in joined)
    ctl("X12", "the scan does not invent per-person paths while the owner decision is absent or invalid",
        dep["scan"]["owner_decision_valid"] or not any(
            dep["scan"]["triggers"][k] for k in ("first_rater_fileset", "second_rater_fileset",
                                                "adjudication_issue_set")))
    rr = real_review_consistency(dep)
    ctl("X13", "when a valid two-rater decision exists, rollback/withdrawal/file-in-place scan triggers agree with the adjudication trail states",
        rr["gap_consistency_ok"], evaluated=rr["evaluated"], reason=rr["reason"])
    ctl("X14", "when the independent-verdict lock exists, the locked rater and origin-guess files still have the locked bytes",
        rr["lock_consistency_ok"], evaluated=rr["evaluated"], error_count=rr["lock_error_count"])
    ok = all(r["ok"] for r in rows)
    return {"schema": SCHEMA, "kind": "fp_adjudication_cross_artifact_controls",
            "generated_by": SCRIPT, "decision": DECISION, "status": "post_hoc",
            "evidential_status": "machine consistency controls; no verdict, code or item id",
            "rows": rows, "ok": ok, "holds_a_code_or_an_item": False}


# ---------------------------------------------------------------------------
# 5. renderings
def cascade_md(rec: dict) -> str:
    L = ["# Dependency cascade for the adjudication readiness artifacts (D240)", "",
         "Generated by `scripts/fp_adjudication_owner_cascade.py`; do not edit. It hashes files",
         "and records presence only: no verdict, code or item id is copied here.", "",
         f"Refresh command: `{rec['refresh_command']}`.", "",
         "| trigger | artifact | now | operator controls |", "|---|---|---|---|"]
    for r in rec["triggers"]:
        L.append(f"| `{r['key']}` | {r['artifact']} | {r['state_now']} | {', '.join(r['operator_controls'])} |")
    L += ["", "## Refresh order", "", *[f"- {x}" for x in rec["refresh_order"]], "",
          "A trigger appearance is not permission to take the next review step. It first makes",
          "the generated readiness artifacts stale; refresh and read the controls, then use the",
          "stage-specific command.", ""]
    return "\n".join(L)


def drills_md(rec: dict) -> str:
    L = ["# Cascade and rollback drills (D240)", "",
         "Generated by `scripts/fp_adjudication_owner_cascade.py`; do not edit. Every artifact was",
         "a temporary dry-run placeholder. The owner-decision-shaped file was deliberately only",
         "a fixture and was not a valid decision.", "",
         "| row | holds | what |", "|---|---|---|"]
    for r in rec["rows"]:
        L.append(f"| {r['id']} | {'yes' if r['ok'] else 'no'} | {r['what']} |")
    L += ["", "Rows C08, C10, C13 and C15 are the negative space of the cascade: a dry run or a",
          "guarded refusal writes nothing, so no artifact dependency fires. Rows C11 and C16 are",
          "the rollback cascades.", ""]
    return "\n".join(L)


def controls_md(rec: dict) -> str:
    L = ["# Cross-artifact consistency controls (D240)", "",
         "Generated by `scripts/fp_adjudication_owner_cascade.py`; do not edit.", "",
         "| control | holds | what |", "|---|---|---|"]
    for r in rec["rows"]:
        L.append(f"| {r['id']} | {'yes' if r['ok'] else 'no'} | {r['what']} |")
    L += ["", "A failed control is a stop sign for the operator, not a defect verdict about a person.", ""]
    return "\n".join(L)


def agenda_md(rec: dict) -> str:
    L = ["# Exact operator agenda (D240)", "",
         "Generated by `scripts/fp_adjudication_owner_cascade.py`; do not edit. It names steps and",
         "takes none. No verdict, code or item id is copied here.", "",
         f"Current stage: `{rec['active_stage']}`, waiting on `{rec['waits_on']}`.", "",
         "## Shell setup", "", "```bash", *rec["shell_setup"], "```", "",
         "## Universal cascade rule", "", "```text", rec["ordering_invariant"], "```", "",
         "| step | branch | trigger now | gate |", "|---|---|---|---|"]
    for s in rec["steps"]:
        L.append(f"| {s['id']} {s['title']} | {s['branch']} | {s['state']} | {s['gate']} |")
    L += ["", "## Commands", ""]
    for s in rec["steps"]:
        L += [f"### {s['id']} — {s['title']}", "", "```bash", *s["commands"], "```", ""]
    return "\n".join(L)


def readme_md(dep: dict, drills: dict, controls: dict, agenda: dict) -> str:
    return "\n".join([
        "# False-positive adjudication owner/artifact cascade (D240)", "",
        "Generated by `scripts/fp_adjudication_owner_cascade.py`. Nobody has judged anything;",
        "this directory holds no verdict, no guess, no reviewer file, no code and no item id.", "",
        "| file | what |", "|---|---|",
        "| `DEPENDENCY_CASCADE.md`, `.json` | which owner/rater/adjudicator artifacts invalidate which generated readiness artifacts |",
        "| `CASCADE_DRILLS.md`, `.json` | synthetic appearance and rollback cascades, including dry-run and refusal negative space |",
        "| `CROSS_ARTIFACT_CONTROLS.md`, `.json` | machine controls across the earlier artifacts, this cascade and the agenda |",
        "| `OPERATOR_AGENDA.md`, `.json` | exact operator agenda with the refresh after every artifact appearance |", "",
        f"Current stage when generated: `{agenda['active_stage']}` waiting on `{agenda['waits_on']}`.",
        f"D228 dependency artifacts current: {'yes' if dep['d228_artifacts_current'] else 'no'}.",
        f"Drills: {'ok' if drills.get('ok') else 'NOT OK'}; controls: {'ok' if controls.get('ok') else 'NOT OK'}.", "",
        "The cascade starts or imports nothing. It says what must be regenerated and checked after",
        "an artifact appears; the review acts remain explicit operator commands.", ""])


# ---------------------------------------------------------------------------
# 6. files, refresh, verification and commands
def files() -> tuple[dict[str, str], dict]:
    drills = cascade_drills()
    dep = dependency_cascade()
    agenda = operator_agenda()
    controls = cross_artifact_controls(dep, drills, agenda)
    fs = {CASCADE: _dump(dep), CASCADE_MD: cascade_md(dep),
          DRILLS: _dump(drills), DRILLS_MD: drills_md(drills),
          CONTROLS: _dump(controls), CONTROLS_MD: controls_md(controls),
          AGENDA: _dump(agenda), AGENDA_MD: agenda_md(agenda),
          README: readme_md(dep, drills, controls, agenda)}
    return fs, {"dependency": dep, "drills": drills, "controls": controls, "agenda": agenda}


def dynamic_files(drills: dict | None = None) -> dict[str, str]:
    if drills is None:
        drills = _read_json(DRILLS)
    dep = dependency_cascade()
    agenda = operator_agenda()
    controls = cross_artifact_controls(dep, drills, agenda)
    return {CASCADE: _dump(dep), CASCADE_MD: cascade_md(dep),
            CONTROLS: _dump(controls), CONTROLS_MD: controls_md(controls),
            AGENDA: _dump(agenda), AGENDA_MD: agenda_md(agenda),
            README: readme_md(dep, drills, controls, agenda)}


def refresh(write: bool = True) -> dict:
    """Run the D228 refresh, then rewrite only this entry's state-dependent generated files."""
    X = _X()
    xrep = X.refresh_audit(write=write)
    fs = dynamic_files()
    rows = []
    for rel, text in sorted(fs.items()):
        p = REPO / rel
        before = hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None
        after = hashlib.sha256(text.encode()).hexdigest()
        changed = before != after
        if write and changed:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)
        rows.append({"path": rel, "would_change" if not write else "changed": changed,
                     "sha256_before": before, "sha256_after": after})
    return {"schema": SCHEMA, "kind": "owner_cascade_refresh_receipt", "generated_by": SCRIPT,
            "decision": DECISION, "dry_run": not write,
            "d228_refresh_files": xrep["files"], "files": rows,
            "holds_a_code_or_an_item": False,
            "says": "regenerated readiness artifacts only; no review file"}


def leaks(texts: dict[str, str] | None = None) -> list[str]:
    d = REPO / OUT_DIR
    if texts is None:
        texts = {f"{OUT_DIR}/{q.name}": q.read_text() for q in sorted(d.iterdir())} \
            if d.is_dir() else {}
    return _H().leaks(texts)


def verify_offline() -> list[str]:
    errs = []
    try:
        dep = _read_json(CASCADE)
        drills = _read_json(DRILLS)
        controls = _read_json(CONTROLS)
        agenda = _read_json(AGENDA)
    except (OSError, json.JSONDecodeError):
        return ["a committed owner-cascade artifact is absent or not JSON"]
    live_dep = dependency_cascade()
    live_agenda = operator_agenda()
    live_controls = cross_artifact_controls(live_dep, drills, live_agenda)
    if dep != live_dep:
        errs.append("DEPENDENCY_CASCADE.json is not the current dependency scan")
    if agenda != live_agenda:
        errs.append("OPERATOR_AGENDA.json is not the current operator agenda")
    if controls != live_controls:
        errs.append("CROSS_ARTIFACT_CONTROLS.json is not the current controls record")
    if not controls.get("ok"):
        bad = [r["id"] for r in controls.get("rows", []) if not r.get("ok")]
        errs.append(f"a cross-artifact control does not hold: {', '.join(bad)}")
    want = {f"C{k:02d}" for k in range(1, 17)}
    if {r.get("id") for r in drills.get("rows", [])} != want or not drills.get("ok"):
        errs.append("a cascade drill row is absent or does not hold")
    if drills.get("protocol_sha256") != _load("fp_protocol").protocol_sha256():
        errs.append("the cascade drills are of another protocol hash")
    for rel, text in ((CASCADE_MD, cascade_md(dep)), (DRILLS_MD, drills_md(drills)),
                      (CONTROLS_MD, controls_md(controls)), (AGENDA_MD, agenda_md(agenda)),
                      (README, readme_md(dep, drills, controls, agenda))):
        if not (REPO / rel).is_file() or (REPO / rel).read_text() != text:
            errs.append(f"{rel} is not the rendering of the committed records")
    joined = json.dumps(agenda) + json.dumps(dep)
    if "fp_protocol.py close" in joined or "adj-apply" in joined:
        errs.append("an operator command uses the unguarded closure or import")
    errs += leaks()
    return errs


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("verify")
    sub.add_parser("agenda")
    sub.add_parser("drills")
    r = sub.add_parser("refresh")
    r.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)

    if a.cmd == "verify":
        errs = verify_offline()
        print("\n".join(errs) if errs else "fp adjudication owner cascade verify: ok")
        return 1 if errs else 0
    if a.cmd == "agenda":
        out = operator_agenda()
        print(_dump(out), end="")
        print(f"fp adjudication operator agenda: {out['active_stage']} (waits on {out['waits_on']})")
        return out["exit_code"]
    if a.cmd == "drills":
        out = cascade_drills()
        print(_dump(out), end="")
        return 0 if out["ok"] else 1
    if a.cmd == "refresh":
        out = refresh(write=not a.dry_run)
        print(_dump(out), end="")
        return 0

    fs, rec = files()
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
    ok = rec["drills"]["ok"] and rec["controls"]["ok"]
    print(f"fp adjudication owner cascade: {'ok' if ok and not bad else 'NOT OK'}")
    return 0 if ok and not bad else 1


if __name__ == "__main__":
    raise SystemExit(main())
