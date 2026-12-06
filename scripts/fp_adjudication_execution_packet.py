#!/usr/bin/env python3
"""Execution packet and conformance binder for the human false-positive adjudication.

POST HOC (docs/DECISIONS.md D270). Nobody has judged anything and this script judges
nothing. It edits no frozen file, no sealed input and no file of the earlier review or
adjudication entries. Earlier entries built the review packets, the blind adjudication
sheet, the owner automation and the consequence calculations separately. This entry binds
those pieces into an execution contract and adds the missing adjudicator-facing packet:

* a sampling integrity control recomputes the D064 draw from the committed population and
  compares the issued primary, reliability and key sheets byte for byte;
* an audit-form control compares the response-sheet, attestation, owner-decision and
  adjudication-sheet schemas with the programs that intake them;
* a blinded-packet control reads the D102/D116 packet manifests and checks that the blind
  display sheets carry no response columns or wrapper words;
* a machine-readable decision-consequence map states what each adjudication outcome does
  operationally and scientifically, without supplying or predicting a verdict;
* `packet` writes a new adjudicator packet in adjudication-sheet order from a verified
  first-rater packet and the committed blind evidence sheets. It never reads the
  adjudication key, the sampling key, truth files or a verdict as truth, and it refuses a
  sheet whose response cells are already filled.

    uv run python scripts/fp_adjudication_execution_packet.py            # write artifacts
    uv run python scripts/fp_adjudication_execution_packet.py --check    # byte check
    uv run python scripts/fp_adjudication_execution_packet.py verify     # read-only check
    uv run python scripts/fp_adjudication_execution_packet.py packet \
        --sheet <issued-adjudication.csv> --source-packet <verified-first-packet> --out <new-dir>
    uv run python scripts/fp_adjudication_execution_packet.py packet-verify --packet <dir>

The generated repository artifacts are readiness evidence only. They contain counts,
hashes, schemas and procedural consequences, never a human label. In particular, the
absence of human labels is reported as absence, not filled by a program or a model.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import importlib.util
import io
import json
import re
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/fp_adjudication_execution_packet.py"
SCHEMA = "malha-v22-fp-adjudication-execution-packet-1"
DECISION = "D270"
OUT_DIR = "results/v22_fp_adjudication_execution_packet"
INFRA = f"{OUT_DIR}/EXECUTION_INFRASTRUCTURE.json"
INFRA_MD = f"{OUT_DIR}/EXECUTION_INFRASTRUCTURE.md"
CONSEQ = f"{OUT_DIR}/DECISION_CONSEQUENCES.json"
CONSEQ_MD = f"{OUT_DIR}/DECISION_CONSEQUENCES.md"
README = f"{OUT_DIR}/README.md"
PACKET_FILE = "PACKET_MANIFEST.json"
FP_DIR = Path("results/v22/fp_audit")

FORBIDDEN_PACKET_NAMES = {
    "key.csv", "fp_population.jsonl", "defects.json", "world.json", "OWNER_DECISION.json",
    "OWNER_DECISION.template.json",
}
FP_ID = re.compile(r"[0-9a-f]{12}")


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


def _dump(o) -> str:
    return json.dumps(o, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def _sha_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _sha_file(p: Path) -> str | None:
    return _sha_bytes(p.read_bytes()) if p.is_file() else None


def _read_json(rel: str) -> dict:
    return json.loads((REPO / rel).read_text())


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


def _ctl(rows: list[dict], cid: str, ok: bool, what: str) -> None:
    rows.append({"id": cid, "ok": bool(ok), "what": what})


def _artifact(path: str, what: str) -> dict:
    p = REPO / path
    return {"path": path, "present": p.is_file(), "sha256": _sha_file(p), "what": what}


# ---------------------------------------------------------------------------
# 1. committed execution-infrastructure conformance
# ---------------------------------------------------------------------------
def population_rows() -> list[dict]:
    return [json.loads(x) for x in (REPO / FP_DIR / "fp_population.jsonl").read_text().splitlines()]


def sampling_integrity() -> tuple[dict, list[dict]]:
    """Recompute the D064 draw from committed population rows and compare issued bytes."""
    A = _load("build_v22_fp_audit")
    controls: list[dict] = []
    pop = population_rows()
    sample = A.draw_sample(pop)
    want = A.sheets(pop, sample)
    base = REPO / FP_DIR
    pin = _read_json("results/v22/fp_audit/protocol/ISSUED_PIN.json")
    for rel, text in sorted(want.items()):
        path = base / rel
        _ctl(controls, f"S-{rel}", path.is_file() and path.read_text() == text,
             f"{rel} is byte-for-byte the deterministic recompute from fp_population.jsonl")
    pop_sha = _sha_file(REPO / FP_DIR / "fp_population.jsonl")
    key_sha = _sha_file(REPO / FP_DIR / "sheets" / "key.csv")
    pin_files = pin.get("files", {})
    _ctl(controls, "S-PIN-POP",
         pin_files.get("results/v22/fp_audit/fp_population.jsonl", {}).get("sha256") == pop_sha,
         "the issued pin's population hash is the committed population hash")
    _ctl(controls, "S-PIN-KEY",
         pin_files.get("results/v22/fp_audit/sheets/key.csv", {}).get("sha256") == key_sha,
         "the issued pin's sampling-key hash is the committed key hash")
    _ctl(controls, "S-FLAGS", sum(bool(x.get("sampled")) for x in pop) == len(sample),
         "the population's sampled flags count the recomputed sample exactly")
    primary_cols, primary_rows = _read_csv(base / "sheets" / "sheet_primary.csv")
    rel_cols, rel_rows = _read_csv(base / "sheets" / "sheet_reliability.csv")
    primary_ids = [r["fp_id"] for r in primary_rows]
    rel_ids = [r["fp_id"] for r in rel_rows]
    _ctl(controls, "S-SUBSET", set(rel_ids) <= set(primary_ids),
         "every reliability item is a primary-sheet item")
    _ctl(controls, "S-ORDER", primary_ids == sorted(sample, key=lambda i: sample[i]["audit_order"]),
         "the primary sheet order is the seeded audit order")
    counts = {
        "n_population": len(pop), "n_sampled": len(sample), "n_primary_rows": len(primary_rows),
        "n_reliability_rows": len(rel_rows), "n_strata": len({v["stratum"] for v in sample.values()}),
        "population_sha256": pop_sha, "key_sha256": key_sha,
        "sheet_columns_primary": primary_cols, "sheet_columns_reliability": rel_cols,
    }
    return counts, controls


def blinded_packet_integrity() -> tuple[dict, list[dict]]:
    V, P = _load("fp_blind_view"), _load("fp_protocol")
    controls: list[dict] = []
    blind = _read_json("results/v22/fp_audit/blind_view/BLIND_VIEW_MANIFEST.json")
    man = _read_json("results/v22/fp_audit/protocol/PROTOCOL_MANIFEST.json")
    _ctl(controls, "B-MANIFEST", blind.get("ok") is True and blind.get("view") == V.VIEW,
         "the committed blind-view manifest is current and clean")
    for sheet in ("sheet_primary.csv", "sheet_reliability.csv", "sheet_rehearsal.csv"):
        cols, rows = _read_csv(REPO / FP_DIR / "blind_view" / sheet)
        _ctl(controls, f"B-COLUMNS-{sheet}", cols == V.ISSUED,
             f"{sheet} is a display sheet with only the issued claim columns")
        _ctl(controls, f"B-WRAPPER-{sheet}", not any(V.scan(r["detail"]) for r in rows),
             f"{sheet} carries no pipeline wrapper word in any claim detail")
    packets = man.get("packets", {})
    _ctl(controls, "B-ROLE-DIGESTS",
         all(packets.get(r, {}).get("sha256_of_listing") for r in ("first", "second")),
         "the protocol manifest pins one expected packet digest for each rater role")
    _ctl(controls, "B-ROLE-VERIFY", callable(getattr(P, "packet_verify", None))
         and callable(getattr(P, "write_packet", None)),
         "the protocol has executable packet writer and verifier entry points")
    artifacts = [
        _artifact("results/v22/fp_audit/blind_view/BLIND_VIEW_MANIFEST.json", "blind display-view manifest"),
        _artifact("results/v22/fp_audit/protocol/PROTOCOL_MANIFEST.json", "pinned role-packet digests"),
        _artifact("results/v22/fp_audit/protocol/HANDOUT_adjudicator.md", "adjudicator handout"),
    ]
    return {"artifacts": artifacts, "packet_roles": sorted(packets)}, controls


def audit_form_integrity() -> tuple[dict, list[dict]]:
    A, C, D, E, P = (_load("build_v22_fp_audit"), _load("check_v22_fp_verdicts"),
                     _load("fp_adjudication_design"), _load("fp_execution"), _load("fp_protocol"))
    controls: list[dict] = []
    base = REPO / FP_DIR
    primary_cols, primary_rows = _read_csv(base / "sheets" / "sheet_primary.csv")
    rel_cols, _rel_rows = _read_csv(base / "sheets" / "sheet_reliability.csv")
    _ctl(controls, "F-RATER-SCHEMA", primary_cols == A.SHEET_COLUMNS and rel_cols == A.SHEET_COLUMNS,
         "both rater response sheets use the intake schema exactly")
    _ctl(controls, "F-RATER-BLANK",
         all(not (r[c] or "").strip() for r in primary_rows for c in
             ("verdict", "evidence_checked", "auditor", "date", "notes")),
         "the committed primary response sheet starts with blank response cells")
    _ctl(controls, "F-ATTESTATION", C.ATTEST_KEYS == [
        "auditor", "sheet", "sheet_sha256", "judged_by_a_person",
        "opened_key_or_truth_before_finishing", "model_assistance",
        "read_a_claim_outside_the_blind_view", "signed_on"],
        "the attestation schema names personhood, key/truth exposure, model assistance and blind-view exposure")
    _ctl(controls, "F-MODEL-GUARD", C.looks_like_a_model("gpt-assistant")
         and not C.looks_like_a_model("rater_a"),
         "the intake guard refuses model/program-shaped rater ids and admits an ordinary pseudonym fixture")
    _ctl(controls, "F-ADJ-SCHEMA", D.SHEET_COLUMNS[-2:] == D.FILL
         and "code_x" in D.SHEET_COLUMNS and "code_y" in D.SHEET_COLUMNS
         and "detail" not in D.SHEET_COLUMNS,
         "the adjudication sheet schema carries blind sides x/y and terminal response fields")
    template = _read_json(E.TEMPLATE)
    null_fields = ["decided_by", "decided_on", "design", "first_rater_id", "second_rater_id",
                   "adjudicator_id", "unresolved_across_the_defensible_boundary",
                   "every_rater_is_a_person", "a_rater_has_seen_the_key_or_the_results_by_cell"]
    null_fields += [f"acknowledged.{k}" for k in template.get("acknowledged", {})]

    def null_at(dotted: str) -> bool:
        cur = template
        for part in dotted.split("."):
            cur = cur.get(part, "missing") if isinstance(cur, dict) else "missing"
        return cur is None

    _ctl(controls, "F-OWNER-TEMPLATE", all(null_at(x) for x in null_fields)
         and template.get("protocol_sha256") == P.protocol_sha256(),
         "the owner-decision template is undecided and bound to the current protocol hash")
    artifacts = [
        _artifact(E.TEMPLATE, "blank owner-decision form"),
        _artifact("results/v22/fp_audit/protocol/HANDOUT_first.md", "first-rater instructions"),
        _artifact("results/v22/fp_audit/protocol/HANDOUT_second.md", "second-rater instructions"),
        _artifact("results/v22/fp_audit/protocol/HANDOUT_adjudicator.md", "adjudicator instructions"),
        _artifact("results/v22/fp_audit/instrument/checklists.jsonl", "per-item audit checklists"),
    ]
    return {"artifacts": artifacts, "adjudication_sheet_columns": D.SHEET_COLUMNS}, controls


def boundary_audit() -> tuple[dict, list[dict]]:
    controls: list[dict] = []
    verdict_dir = REPO / FP_DIR / "verdicts"
    recon_dir = REPO / FP_DIR / "reconciliation"
    blinding_dir = REPO / FP_DIR / "blinding"
    verdict_files = sorted(p.name for p in verdict_dir.glob("*") if p.is_file() and p.name != "README.md")
    guess_files = sorted(p.name for p in blinding_dir.glob("*.origin_guess.csv"))
    review_files = sorted(p.name for p in recon_dir.glob("*") if p.is_file() and p.name != "README.md")
    owner = REPO / _load("fp_execution").OWNER_DECISION
    audit = _read_json("results/v22/fp_audit/fp_audit.json")
    hand = audit.get("hand_audit", {})
    C = _load("check_v22_fp_verdicts")
    fixture_files = sorted(n for n in verdict_files + guess_files + review_files
                           if n.startswith(C.REHEARSAL_PREFIXES))
    model_shaped = sorted(p.name for p in verdict_dir.glob("*.csv")
                          if C.looks_like_a_model(p.name[:-4]))
    _ctl(controls, "X-NO-FIXTURE-FILES", not fixture_files,
         "no dry-run or fixture id is present as a real review file")
    _ctl(controls, "X-NO-MODEL-SHAPED-RATER", not model_shaped,
         "no filed verdict CSV has a model/program-shaped rater id")
    _ctl(controls, "X-EMPTY-STATE-HONEST",
         bool(verdict_files) or (hand.get("status") == "not_done" and hand.get("n_verdicts") == 0),
         "while no rater verdict file exists, the committed hand-audit status says not_done with zero verdicts")
    no_files = not (verdict_files or guess_files or review_files)
    return {
        "verdict_files_present": verdict_files, "origin_guess_files_present": guess_files,
        "reconciliation_or_adjudication_files_present": review_files,
        "fixture_or_dry_run_files_present": fixture_files,
        "model_shaped_rater_files_present": model_shaped,
        "owner_decision_present": owner.is_file(), "hand_audit_status": hand.get("status"),
        "n_verdicts_recorded": hand.get("n_verdicts"),
        "reading": ("no human label exists in the repository; this is a boundary audit, "
                    "not evidence about what any person will find" if no_files else
                    "human review files are present; this is a boundary audit of filenames "
                    "and machine state, not a judgment of their contents"),
    }, controls


def consequence_map() -> dict:
    rows = [
        {"outcome": "no_across_boundary_disagreement",
         "trigger": "the reconciliation worksheet leaves no unresolved item across the defensible boundary",
         "operational_consequence": "no adjudication sheet is issued; the closure path remains the D116/D163 path",
         "scientific_consequence": "no adjudicated verdict enters the estimate; the locked independent verdicts remain the human evidence",
         "evidence_artifacts": ["results/v22/fp_audit/execution/ANALYSIS_PLAN.json",
                                "results/v22/fp_audit/adjudication_design/POWER_DESIGN.json"]},
        {"outcome": "adjudication_issued",
         "trigger": "the owner's policy requires adjudication and open unresolved items exist",
         "operational_consequence": "the blind sheet, coordinator key and trail are issued; the adjudicator packet may be built only from the blind sheet and a verified rater packet",
         "scientific_consequence": "the affected items remain unresolved until a person returns the form or the sheet is withdrawn",
         "evidence_artifacts": ["results/v22/fp_audit/adjudication_design/ADJUDICATION_DRY_RUN.json"]},
        {"outcome": "complete_return_ready",
         "trigger": "the returned CSV is structurally valid and every row has a resolution",
         "operational_consequence": "the guarded dry run may run; only if it accepts does the guarded import copy answered cells",
         "scientific_consequence": "the resolutions are human adjudicator input, still post hoc and never model output",
         "evidence_artifacts": ["results/v22_fp_adjudication_execution_automation/RETURNED_CSV_DRILLS.json",
                                "results/v22_fp_adjudication_human_package/PACKAGE_REHEARSAL.json"]},
        {"outcome": "partial_abstention",
         "trigger": "the returned CSV is structurally valid but one or more response cells are blank",
         "operational_consequence": "the operator must confirm intentional abstention; blank rows are not silently filled and the missing-data audit names them by position",
         "scientific_consequence": "unresolved rows stay open and are priced through the unresolved-item consequence analysis rather than imputed",
         "evidence_artifacts": ["results/v22/fp_audit/adjudication_absence/ABSENCE_CONSEQUENCES.json",
                                "results/v22_fp_adjudication_human_package/MISSING_DATA_AUDIT.json"]},
        {"outcome": "adjudicator_absent_or_withdrawn",
         "trigger": "the sheet does not come back, or the coordinator withdraws it under the recorded reasons",
         "operational_consequence": "withdrawal is recorded; a later file is late and cannot enter silently",
         "scientific_consequence": "the review either leaves the unresolved items open under the owner's policy or remains incomplete; neither branch is hidden",
         "evidence_artifacts": ["results/v22/fp_audit/adjudication_absence/ABSENCE_REHEARSAL.json",
                                "results/v22_fp_adjudication_owner_cascade/DEPENDENCY_CASCADE.json"]},
        {"outcome": "late_file_after_withdrawal",
         "trigger": "a file arrives after the withdrawal record",
         "operational_consequence": "the guarded path refuses silent use; before closure it must be taken back with a record, and after closure the audit names the gap",
         "scientific_consequence": "a closed review over such a gap is disclosed as defective rather than rewritten",
         "evidence_artifacts": ["results/v22/fp_audit/adjudication_absence/ABSENCE_CONSEQUENCES.json",
                                "results/v22_fp_adjudication_owner_cascade/CASCADE_DRILLS.json"]},
        {"outcome": "malformed_return",
         "trigger": "the returned CSV changes an issued cell, has a bad field count, an unknown code or a verdict without required notes",
         "operational_consequence": "the file goes back to the adjudicator for correction; neither the operator nor a program repairs answers",
         "scientific_consequence": "no verdict enters the review from the malformed file",
         "evidence_artifacts": ["results/v22_fp_adjudication_execution_automation/RETURNED_CSV_DRILLS.json"]},
        {"outcome": "post_closure_reveal_and_estimate",
         "trigger": "the guarded closure, trail seal and verification all hold",
         "operational_consequence": "the coordinator key may be compared with the answers only after the seal; the estimate and readiness artifacts are then refreshed",
         "scientific_consequence": "the hand-audit estimate leaves not_done only through real filed human sheets covered by closure; all outputs remain post hoc and exploratory",
         "evidence_artifacts": ["results/v22/fp_audit/execution/ANALYSIS_PLAN.json",
                                "results/v22_fp_adjudication_owner_cascade/OPERATOR_AGENDA.json"]},
    ]
    artifacts = []
    for row in rows:
        row["does_not"] = ("supply a label, predict a label, treat a model or program output as human truth, "
                           "or change a registered result")
        for rel in row["evidence_artifacts"]:
            artifacts.append(_artifact(rel, f"evidence for {row['outcome']}"))
    return {"schema": SCHEMA, "kind": "fp_adjudication_decision_consequence_map",
            "generated_by": SCRIPT, "decision": DECISION, "status": "post_hoc",
            "evidential_status": "execution-readiness consequence map; no verdict and no scientific re-estimate",
            "outcomes": rows, "evidence_artifact_hashes": artifacts,
            "ok": all(a["present"] for a in artifacts)}


def infrastructure_report() -> dict:
    sampling_counts, sampling_controls = sampling_integrity()
    packet_info, packet_controls = blinded_packet_integrity()
    form_info, form_controls = audit_form_integrity()
    boundary, boundary_controls = boundary_audit()
    controls = sampling_controls + packet_controls + form_controls + boundary_controls
    return {
        "schema": SCHEMA, "kind": "fp_adjudication_execution_infrastructure", "generated_by": SCRIPT,
        "decision": DECISION, "status": "post_hoc",
        "evidential_status": "readiness and conformance evidence; no verdict, no label, no scientific re-estimate",
        "components": {
            "sampling": {"counts": counts_public(sampling_counts), "controls": sampling_controls},
            "blinded_packets": {**packet_info, "controls": packet_controls},
            "audit_forms": {**form_info, "controls": form_controls},
            "decision_consequence_map": {"artifact": CONSEQ, "control": "generated separately and byte-checked"},
        },
        "human_boundary": {"audit": boundary, "controls": boundary_controls},
        "packet_builder": {
            "command": ("uv run python scripts/fp_adjudication_execution_packet.py packet --sheet "
                        "<issued-adjudication.csv> --source-packet <verified-first-packet> --out <new-dir>"),
            "requires": ["a blank issued adjudication sheet", "a verified first-rater packet"],
            "never_reads": ["the adjudication key", "the sampling key for packet content", "truth files",
                             "a verdict as truth", "model output as human truth"],
            "writes": ["index.html", "item pages in adjudication order", "only scans named by those items",
                        "the blank response form", "an adjudicator README", PACKET_FILE],
        },
        "ok": all(c["ok"] for c in controls),
    }


def counts_public(counts: dict) -> dict:
    """Counts and hashes are reportable; stratum/arm/category composition stays in the pinned key."""
    return {k: counts[k] for k in ("n_population", "n_sampled", "n_primary_rows", "n_reliability_rows",
                                   "n_strata", "population_sha256", "key_sha256")}


# ---------------------------------------------------------------------------
# 2. adjudicator packet writer and verifier
# ---------------------------------------------------------------------------
def evidence_by_id() -> dict[str, dict]:
    rows = [json.loads(x) for x in (REPO / FP_DIR / "evidence" / "evidence.jsonl").read_text().splitlines()]
    return {e["fp_id"]: e for e in rows}


def scan_refs(e: dict) -> dict[str, dict]:
    """packet-relative scan path -> evidence record for one evidence item."""
    out = {}
    raw = [(r["source"], r.get("image_sha256")) for r in e["citations"] if r.get("image_sha256")]
    raw += [(s["file"], s.get("image_sha256")) for lk in e["linked"] for s in lk.get("scans", [])]
    for rel, sha in raw:
        dst = f"scans/{e['pool']}_{e['noise']}_seed{e['seed']}/{Path(rel).name}"
        if dst in out and out[dst]["image_sha256"] != sha:
            raise ValueError(f"{e['fp_id']}: two evidence rows disagree about {dst}")
        out[dst] = {"source": rel, "image_sha256": sha}
    return out


def read_issued_adjudication_sheet(path: Path) -> tuple[list[str], list[dict[str, str]], list[str]]:
    D, A = _load("fp_adjudication_design"), _load("build_v22_fp_audit")
    errors: list[str] = []
    try:
        cols, rows = _read_csv(path)
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        return [], [], [f"the adjudication sheet cannot be read: {exc}"]
    if cols != D.SHEET_COLUMNS:
        errors.append("the adjudication sheet columns are not the issued schema")
    ids = [r.get("fp_id", "") for r in rows]
    if len(ids) != len(set(ids)):
        errors.append("the adjudication sheet repeats an fp_id")
    bad_ids = [i for i in ids if not FP_ID.fullmatch(i)]
    if bad_ids:
        errors.append("an fp_id is not the issued twelve-hex identifier shape")
    for n, r in enumerate(rows, 2):
        if (r.get("resolved_verdict") or "").strip() or (r.get("resolution_notes") or "").strip():
            errors.append(f"line {n}: response cells are filled; a packet is issued before adjudication")
        for side in ("x", "y"):
            if (r.get(f"code_{side}") or "").strip() not in A.VERDICTS_CODEBOOK:
                errors.append(f"line {n}: code_{side} is blank or outside the verdict codebook")
        try:
            adj_order = int(r.get("adj_order", ""))
        except ValueError:
            adj_order = -1
        if adj_order != n - 1:
            errors.append(f"line {n}: adj_order is not the row's one-based packet order")
    return cols, rows, errors


def adjudicator_readme() -> str:
    return """# Adjudicator packet — blind false-positive review

This local packet is generated by `scripts/fp_adjudication_execution_packet.py`. It is a
reading copy, not evidence of a verdict. It contains only the items on the issued blind
adjudication sheet, in that sheet's order.

- `x` and `y` are randomized sides, not rater identities. Do not try to infer who they are.
- Read the claim and evidence for one item, then enter `resolved_verdict` and
  `resolution_notes` only in your copy of `adjudication_sheet.csv`.
- You may leave a row blank as an abstention; do not invent a fact to fill it.
- Do not open a key, worksheet, rater sheet, truth directory, injected-defect file or any
  result by experimental cell before the coordinator closes the review.
- Do not ask a model or program to judge, summarise or pre-screen an item. A program copied
  records into these pages; it did not judge them, and its OCR or string matches are not a
  verdict.
- Return the CSV to the coordinator unchanged except for the two response columns.
"""


def _item_page(row: dict, evidence_md: str, scans: dict[str, dict]) -> str:
    def esc(x):
        return html.escape(x or "")

    links = "".join(
        f"<li><a href='../{html.escape(dst)}'>{html.escape(v['source'])}</a></li>"
        for dst, v in sorted(scans.items()))
    return ("<!doctype html><meta charset='utf-8'><title>adjudication item "
            f"{esc(row['adj_order'])}</title><body style='font-family:sans-serif;max-width:1100px;margin:2em auto'>"
            "<p><a href='../index.html'>index</a></p>"
            f"<h1>Adjudication item {esc(row['adj_order'])}</h1>"
            "<p>The sides below are x/y only. They are not rater identities.</p>"
            "<table border='1' cellspacing='0' cellpadding='5'><tr><th>side</th><th>code</th><th>notes as written</th></tr>"
            f"<tr><td>x</td><td>{esc(row['code_x'])}</td><td><pre style='white-space:pre-wrap'>{esc(row['notes_x'])}</pre></td></tr>"
            f"<tr><td>y</td><td>{esc(row['code_y'])}</td><td><pre style='white-space:pre-wrap'>{esc(row['notes_y'])}</pre></td></tr>"
            "</table><h2>Evidence sheet in the blind view</h2>"
            f"<pre style='white-space:pre-wrap'>{esc(evidence_md)}</pre>"
            f"<h2>Scan images copied with this packet</h2><ul>{links or '<li>none</li>'}</ul>"
            "</body>\n")


def write_adjudication_packet(sheet: Path, source_packet: Path, out: Path) -> dict:
    P = _load("fp_protocol")
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"{out} is not empty; an adjudication packet is written to a new directory")
    _cols, rows, errors = read_issued_adjudication_sheet(sheet)
    source_report = P.packet_verify("first", source_packet)
    if not source_report.get("ok"):
        errors.append("the source packet is not a verified first-rater packet")
    evs = evidence_by_id()
    missing_population = sorted({r["fp_id"] for r in rows if r["fp_id"] not in evs})
    if missing_population:
        errors.append("the sheet names an item outside the committed evidence population")
    if errors:
        return {"schema": SCHEMA, "kind": "adjudication_packet_build", "ok": False, "written": False,
                    "errors": sorted(set(errors)), "source_packet_ok": bool(source_report.get("ok"))}

    shown = _load("fp_blind_view").shown_sheets("sample")
    out.mkdir(parents=True)
    files: dict[str, str] = {}
    item_links = []
    n_scans = 0
    for row in rows:
        fp_id = row["fp_id"]
        e = evs[fp_id]
        scans = scan_refs(e)
        for dst, ref in sorted(scans.items()):
            src = source_packet / dst
            target = out / dst
            if not src.is_file():
                raise SystemExit(f"{src}: scan named by the evidence is absent from the verified packet")
            if _sha_file(src) != ref["image_sha256"]:
                raise SystemExit(f"{src}: scan bytes differ from the evidence-recorded SHA-256")
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                shutil.copyfile(src, target)
                n_scans += 1
        sheet_name = f"{int(e['audit_order']):03d}_{fp_id}.md"
        evidence_md = shown.get(sheet_name)
        if evidence_md is None:
            raise SystemExit(f"{sheet_name}: no blind evidence sheet as shown")
        item_rel = f"items/{int(row['adj_order']):03d}_{fp_id}.html"
        text = _item_page(row, evidence_md, scans)
        (out / item_rel).parent.mkdir(parents=True, exist_ok=True)
        (out / item_rel).write_text(text)
        item_links.append(f"<li><a href='{item_rel}'>item {int(row['adj_order']):03d}</a> "
                          f"{html.escape(row['claimed_class'])}</li>")
    (out / "index.html").write_text(
        "<!doctype html><meta charset='utf-8'><title>blind adjudication packet</title><body "
        "style='font-family:sans-serif'><h1>Blind adjudication packet</h1>"
        "<p>Local reading copy, not evidence and not committed. Enter answers only in "
        "adjudication_sheet.csv.</p><ol>" + "".join(item_links) + "</ol></body>\n")
    (out / "ADJUDICATOR_README.md").write_text(adjudicator_readme())
    shutil.copyfile(sheet, out / "adjudication_sheet.csv")
    files = {str(p.relative_to(out)): _sha_file(p) for p in sorted(out.rglob("*")) if p.is_file()}
    manifest = {
        "schema": SCHEMA, "kind": "blind_adjudication_packet", "generated_by": SCRIPT,
        "decision": DECISION, "status": "post_hoc",
        "sheet_sha256": _sha_file(sheet), "n_items": len(rows),
        "n_scan_images": sum(k.startswith("scans/") for k in files),
        "source_packet": {"role": "first", "sha256_of_listing": source_report.get("sha256_of_listing"),
                          "verified": True},
        "protocol_sha256": P.protocol_sha256(),
        "never_read": ["the adjudication key", "the sampling key for packet content", "truth files",
                       "a verdict as truth", "model output as human truth"],
        "files": files,
        "note": "local adjudicator reading copy; not evidence, not committed, holds no resolved verdict",
    }
    (out / PACKET_FILE).write_text(_dump(manifest))
    return {**manifest, "files": files, "ok": True, "written": True, "errors": [],
            "n_scan_images_copied": n_scans}


def verify_adjudication_packet(packet: Path) -> dict:
    errors: list[str] = []
    if not packet.is_dir():
        return {"ok": False, "errors": ["the packet directory is absent"]}
    rec = packet / PACKET_FILE
    if not rec.is_file():
        return {"ok": False, "errors": [f"{PACKET_FILE} is absent"]}
    try:
        man = json.loads(rec.read_text())
    except json.JSONDecodeError:
        return {"ok": False, "errors": [f"{PACKET_FILE} is not JSON"]}
    have = {str(p.relative_to(packet)): p for p in sorted(packet.rglob("*"))
            if p.is_file() and p.name != PACKET_FILE}
    want = man.get("files", {}) if isinstance(man.get("files"), dict) else {}
    missing = sorted(set(want) - set(have))
    extra = sorted(set(have) - set(want))
    differs = sorted(k for k in set(want) & set(have) if _sha_file(have[k]) != want[k])
    forbidden = sorted(k for k, p in have.items()
                       if p.name in FORBIDDEN_PACKET_NAMES or "truth" in p.parts
                       or p.name.endswith(".key.json") or p.name.endswith(".lock.json")
                       or p.name.endswith(".worksheet.csv"))
    if missing or extra or differs or forbidden:
        errors.append("the packet files do not match its manifest or hold a forbidden file")
    sheet = packet / "adjudication_sheet.csv"
    if sheet.is_file():
        _cols, rows, sheet_errors = read_issued_adjudication_sheet(sheet)
        errors += sheet_errors
    else:
        rows = []
        errors.append("adjudication_sheet.csv is absent")
    evs = evidence_by_id()
    expected_scans = {}
    for row in rows:
        if row.get("fp_id") in evs:
            expected_scans.update(scan_refs(evs[row["fp_id"]]))
    scan_files = sorted(k for k in have if k.startswith("scans/"))
    if sorted(expected_scans) != scan_files:
        errors.append("the copied scan set is not exactly the scan set named by the sheet's evidence")
    else:
        for k in scan_files:
            if _sha_file(have[k]) != expected_scans[k]["image_sha256"]:
                errors.append(f"{k}: bytes differ from the evidence-recorded SHA-256")
    item_files = sorted(k for k in have if k.startswith("items/") and k.endswith(".html"))
    if len(item_files) != len(rows) or len(rows) != man.get("n_items"):
        errors.append("the item-page count is not the adjudication-sheet row count")
    if man.get("never_read") != ["the adjudication key", "the sampling key for packet content", "truth files",
                                  "a verdict as truth", "model output as human truth"]:
        errors.append("the manifest's never_read boundary changed")
    return {"schema": SCHEMA, "kind": "blind_adjudication_packet_verify", "ok": not errors,
            "errors": errors, "n_items": len(rows), "n_files": len(have),
            "files_missing": missing, "files_not_expected": extra, "files_differing": differs,
            "forbidden_files": forbidden,
            "reading": "bytes, schema and boundary only; no judgment is validated"}


# ---------------------------------------------------------------------------
# 3. generated repository artifacts
# ---------------------------------------------------------------------------
def infra_md(rep: dict) -> str:
    L = ["# False-positive adjudication execution infrastructure (D270)", "",
         "Generated by `scripts/fp_adjudication_execution_packet.py`. This is readiness and",
         "conformance evidence only: no person has judged anything, no label is supplied, and",
         "no scientific result is re-estimated.", "",
         "## Component controls", "", "| component | control | holds | what |", "|---|---|---|---|"]
    for comp, body in rep["components"].items():
        if comp == "decision_consequence_map":
            continue
        for c in body["controls"]:
            L.append(f"| {comp} | {c['id']} | {'yes' if c['ok'] else 'NO'} | {c['what']} |")
    boundary = rep["human_boundary"]["audit"]
    L += ["", "## Human-data boundary", "",
          f"- rater verdict/session/attestation files present: `{len(boundary['verdict_files_present'])}`",
          f"- origin-guess files present: `{len(boundary['origin_guess_files_present'])}`",
          f"- reconciliation/adjudication files present: `{len(boundary['reconciliation_or_adjudication_files_present'])}`",
          f"- owner decision present: `{'yes' if boundary['owner_decision_present'] else 'no'}`",
          f"- committed hand-audit status: `{boundary['hand_audit_status']}`", "",
          boundary["reading"] + ". It does not prove what a person did outside the repository,",
          "and it does not create or infer a label.", "",
          "## Adjudicator packet contract", "",
          rep["packet_builder"]["command"], "",
          "The packet writer requires a blank issued adjudication sheet and a verified first-rater packet.",
          "It writes only the sheet's items in adjudication order, their evidence pages and scans, the blank",
          "response form, the adjudicator README and a byte manifest. It never reads the adjudication key,",
          "uses the sampling key for packet content, opens truth files, or treats model output as human truth.", "",
          f"Overall: `{'ok' if rep['ok'] else 'FAIL'}`.", ""]
    return "\n".join(L)


def consequences_md(rep: dict) -> str:
    L = ["# False-positive adjudication decision consequence map (D270)", "",
         "Generated by `scripts/fp_adjudication_execution_packet.py`. The map is procedural and",
         "evidentiary. It supplies no label, predicts none, and changes no registered result.", "",
         "| outcome | trigger | operational consequence | scientific consequence |", "|---|---|---|---|"]
    for row in rep["outcomes"]:
        L.append(f"| `{row['outcome']}` | {row['trigger']} | {row['operational_consequence']} | "
                 f"{row['scientific_consequence']} |")
    missing = [a["path"] for a in rep["evidence_artifact_hashes"] if not a["present"]]
    L += ["", f"Evidence artifacts present: `{'yes' if not missing else 'no'}`.",
          "Every row remains subject to the guarded closure/import and owner-decision preconditions.", ""]
    return "\n".join(L)


def readme_md(rep: dict, consequences: dict) -> str:
    return f"""# False-positive adjudication execution packet infrastructure (D270)

Generated by `scripts/fp_adjudication_execution_packet.py`. Nobody has judged anything;
this directory holds no verdict, no origin guess, no adjudication answer and no item-level label.

| file | what |
|---|---|
| `EXECUTION_INFRASTRUCTURE.json`, `.md` | conformance controls for blinded packets, deterministic sampling, audit forms and the current human-data boundary |
| `DECISION_CONSEQUENCES.json`, `.md` | machine-readable operational/scientific consequence map for adjudication outcomes |

Current infrastructure status: `{'ok' if rep['ok'] else 'FAIL'}`; consequence evidence complete:
`{'yes' if consequences['ok'] else 'no'}`; hand-audit status:
`{rep['human_boundary']['audit']['hand_audit_status']}`.

The local adjudicator packet is not committed. Build it only after a real adjudication sheet is
issued, with `packet --sheet <issued csv> --source-packet <verified first packet> --out <new dir>`.
The command refuses a non-empty output directory and a sheet with filled response cells.
"""


def build() -> tuple[dict[str, str], dict, dict]:
    rep = infrastructure_report()
    consequences = consequence_map()
    files = {
        INFRA: _dump(rep), INFRA_MD: infra_md(rep),
        CONSEQ: _dump(consequences), CONSEQ_MD: consequences_md(consequences),
        README: readme_md(rep, consequences),
    }
    return files, rep, consequences


def verify_committed() -> list[str]:
    files, rep, consequences = build()
    errors = []
    for rel, text in files.items():
        p = REPO / rel
        if not p.is_file():
            errors.append(f"missing: {rel}")
        elif p.read_text() != text:
            errors.append(f"stale: {rel}")
    if not rep["ok"]:
        errors += [f"infrastructure control failed: {c['id']}" for comp in rep["components"].values()
                   if isinstance(comp, dict) for c in comp.get("controls", []) if not c.get("ok", True)]
    if not consequences["ok"]:
        errors.append("a consequence-map evidence artifact is absent")
    return errors


def write_committed() -> int:
    files, rep, consequences = build()
    stale = [p for p, text in files.items() if not (REPO / p).is_file() or (REPO / p).read_text() != text]
    if not rep["ok"] or not consequences["ok"]:
        print("fp adjudication execution packet: control failure; nothing written")
        return 1
    for rel, text in files.items():
        (REPO / rel).parent.mkdir(parents=True, exist_ok=True)
        (REPO / rel).write_text(text)
    print(f"wrote {len(files)} files ({len(stale)} changed) under {OUT_DIR}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", nargs="?", choices=["build", "verify", "packet", "packet-verify"], default="build")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--sheet")
    ap.add_argument("--source-packet")
    ap.add_argument("--out")
    ap.add_argument("--packet")
    a = ap.parse_args(argv)
    if a.cmd == "packet":
        if not (a.sheet and a.source_packet and a.out):
            ap.error("packet needs --sheet, --source-packet and --out")
        rep = write_adjudication_packet(Path(a.sheet), Path(a.source_packet), Path(a.out))
        print(json.dumps({k: v for k, v in rep.items() if k != "files"}, indent=1, sort_keys=True))
        print("adjudication packet: " + ("ok" if rep.get("ok") else "FAIL"))
        return 0 if rep.get("ok") else 1
    if a.cmd == "packet-verify":
        if not a.packet:
            ap.error("packet-verify needs --packet")
        rep = verify_adjudication_packet(Path(a.packet))
        print(json.dumps(rep, indent=1, sort_keys=True))
        print("adjudication packet verify: " + ("ok" if rep["ok"] else "FAIL"))
        return 0 if rep["ok"] else 1
    if a.cmd == "verify" or a.check:
        errors = verify_committed()
        for e in errors:
            print(e)
        print("fp adjudication execution packet: " + ("FAIL" if errors else "ok"))
        return 1 if errors else 0
    return write_committed()


if __name__ == "__main__":
    raise SystemExit(main())
