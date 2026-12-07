#!/usr/bin/env python3
"""Pre-label contract pack for the human false-positive adjudication.

POST HOC (docs/DECISIONS.md D292). Nobody has judged anything and this script judges
nothing. It does not replace the operational instruments of D082, D102, D116, D172,
D208, D219, D228, D240 or D276. It binds their pre-label contract into four exact,
checkable artifacts:

1. `SAMPLE_MANIFEST.json`: row-level provenance for every sampled false positive, with
   hashes of the key row, blind sheet row, evidence JSONL line and evidence sheet;
2. `BLINDED_WORKSHEET_TEMPLATE.csv` plus its schema: the exact adjudication columns and
   blinding rule, with zero item rows because no human disagreement set exists yet;
3. `RECONCILIATION_SCHEMA.json`: the lock/open/check state machine and the immutable
   fields of the reconciliation worksheet;
4. `CONSEQUENCE_PROPAGATION_PLAN.json`: what each future human-review state would make
   stale, what it may move scientifically, and what it must never move automatically.

    uv run python scripts/fp_adjudication_protocol_contract.py          # write artifacts
    uv run python scripts/fp_adjudication_protocol_contract.py --check  # fail unless current
    uv run python scripts/fp_adjudication_protocol_contract.py verify   # offline audit

The zero-row worksheet is deliberate. The operational disagreement rows cannot be known
before two people file independent labels and those labels are locked. Writing rows now
would invent the very adjudication set this protocol is meant to derive.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import io
import json
import sys
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/fp_adjudication_protocol_contract.py"
SCHEMA = "malha-v22-fp-adjudication-protocol-contract-1"
DECISION = "D292"
OUT_DIR = "results/v22_fp_adjudication_protocol_contract"
SAMPLE_JSON = f"{OUT_DIR}/SAMPLE_MANIFEST.json"
SAMPLE_MD = f"{OUT_DIR}/SAMPLE_MANIFEST.md"
WORKSHEET_SCHEMA = f"{OUT_DIR}/BLINDED_WORKSHEET_SCHEMA.json"
WORKSHEET_TEMPLATE = f"{OUT_DIR}/BLINDED_WORKSHEET_TEMPLATE.csv"
WORKSHEET_MD = f"{OUT_DIR}/BLINDED_WORKSHEET.md"
RECON_SCHEMA = f"{OUT_DIR}/RECONCILIATION_SCHEMA.json"
RECON_MD = f"{OUT_DIR}/RECONCILIATION_SCHEMA.md"
PLAN_JSON = f"{OUT_DIR}/CONSEQUENCE_PROPAGATION_PLAN.json"
PLAN_MD = f"{OUT_DIR}/CONSEQUENCE_PROPAGATION_PLAN.md"
README = f"{OUT_DIR}/README.md"

FP = Path("results/v22/fp_audit")
KEY = FP / "sheets/key.csv"
PRIMARY = FP / "sheets/sheet_primary.csv"
RELIABILITY = FP / "sheets/sheet_reliability.csv"
EVIDENCE_JSONL = FP / "evidence/evidence.jsonl"
EVIDENCE_MANIFEST = FP / "evidence/EVIDENCE_MANIFEST.json"
FP_POPULATION = FP / "fp_population.jsonl"
FP_AUDIT = FP / "fp_audit.json"
PROTOCOL_MANIFEST = FP / "protocol/PROTOCOL_MANIFEST.json"
H5_FP_CONSEQUENCES = Path("results/v22_h5_fp_consequences/h5_fp_consequences.json")
OWNER_CASCADE = Path("results/v22_fp_adjudication_owner_cascade/DEPENDENCY_CASCADE.json")
EXECUTION_INFRA = Path("results/v22_fp_adjudication_execution_packet/EXECUTION_INFRASTRUCTURE.json")
DECISION_CONSEQUENCES = Path("results/v22_fp_adjudication_execution_packet/DECISION_CONSEQUENCES.json")
INPUTS = [KEY, PRIMARY, RELIABILITY, EVIDENCE_JSONL, EVIDENCE_MANIFEST, FP_POPULATION,
          FP_AUDIT, PROTOCOL_MANIFEST, H5_FP_CONSEQUENCES, OWNER_CASCADE, EXECUTION_INFRA,
          DECISION_CONSEQUENCES]

RATER_RESPONSE_FIELDS = ["verdict", "evidence_checked", "auditor", "date", "notes"]
RECON_WORKSHEET_COLUMNS = [
    "fp_id", "audit_order", "world_id", "noise", "claimed_class", "citations",
    "auditor_a", "verdict_a", "notes_a", "auditor_b", "verdict_b", "notes_b",
    "resolved_verdict", "resolved_by", "resolved_on", "resolution_notes",
]
RECON_FILL_FIELDS = ["resolved_verdict", "resolved_by", "resolved_on", "resolution_notes"]


def _load(name: str):
    key = f"_malha_contract_{name}"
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


def _sha_file(path: Path) -> str:
    return _sha_bytes((REPO / path).read_bytes())


def _sha_json(obj) -> str:
    return _sha_bytes(json.dumps(obj, sort_keys=True, separators=(",", ":"),
                                 ensure_ascii=False).encode())


def _read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with (REPO / path).open(newline="", encoding="utf-8") as f:
        rd = csv.DictReader(f)
        return list(rd.fieldnames or []), list(rd)


def _source(path: Path, role: str) -> dict:
    return {"path": str(path), "role": role, "sha256": _sha_file(path),
            "bytes": (REPO / path).stat().st_size}


def _sheet_file(row: dict[str, str]) -> Path:
    return FP / "evidence/sheets" / f"{int(row['audit_order']):03d}_{row['fp_id']}.md"


def load_sample() -> dict:
    key_cols, key_rows = _read_csv(KEY)
    primary_cols, primary_rows = _read_csv(PRIMARY)
    rel_cols, rel_rows = _read_csv(RELIABILITY)
    evidence_lines = (REPO / EVIDENCE_JSONL).read_bytes().splitlines()
    evidence = [json.loads(line) for line in evidence_lines]
    audit = json.loads((REPO / FP_AUDIT).read_text())
    by_primary = {r["fp_id"]: r for r in primary_rows}
    by_key = {r["fp_id"]: r for r in key_rows}
    by_ev = {e["fp_id"]: (n, e) for n, e in enumerate(evidence)}
    rel_ids = {r["fp_id"] for r in rel_rows}
    problems = []
    if len(by_key) != len(key_rows):
        problems.append("key.csv has a duplicate fp_id")
    if len(by_primary) != len(primary_rows):
        problems.append("sheet_primary.csv has a duplicate fp_id")
    if set(by_key) != set(by_primary):
        problems.append("key.csv and sheet_primary.csv do not name the same fp_id set")
    if not rel_ids <= set(by_primary):
        problems.append("sheet_reliability.csv is not a subset of sheet_primary.csv")
    if len(evidence) != len(primary_rows) or set(by_ev) != set(by_primary):
        problems.append("evidence.jsonl does not cover the primary sample one for one")
    blank_counts = {c: sum(bool(r[c].strip()) for r in primary_rows + rel_rows)
                    for c in RATER_RESPONSE_FIELDS}
    if any(blank_counts.values()):
        problems.append("a committed blind sheet response field is filled before review")
    items = []
    missing_sheet_files = []
    for row in sorted(primary_rows, key=lambda r: int(r["audit_order"])):
        fp_id = row["fp_id"]
        key_row = by_key.get(fp_id, {})
        ev_pos, ev = by_ev.get(fp_id, (None, {}))
        sheet_path = _sheet_file(row)
        sheet_sha = None
        if (REPO / sheet_path).is_file():
            sheet_sha = _sha_file(sheet_path)
        else:
            missing_sheet_files.append(str(sheet_path))
        items.append({
            "fp_id": fp_id,
            "audit_order": int(row["audit_order"]),
            "reliability_subsample": fp_id in rel_ids,
            "pool": row["pool"],
            "seed": int(row["seed"]),
            "world_id": row["world_id"],
            "noise": row["noise"],
            "cell": key_row.get("cell"),
            "arm": key_row.get("arm"),
            "category": key_row.get("category"),
            "stratum": key_row.get("stratum"),
            "stratum_size": int(key_row.get("stratum_size") or 0),
            "stratum_sampled": int(key_row.get("stratum_sampled") or 0),
            "key_row_sha256": _sha_json(key_row),
            "primary_sheet_row_sha256": _sha_json(row),
            "reliability_sheet_row_sha256": (
                _sha_json(next(r for r in rel_rows if r["fp_id"] == fp_id))
                if fp_id in rel_ids else None
            ),
            "evidence_jsonl_line": None if ev_pos is None else ev_pos + 1,
            "evidence_jsonl_line_sha256": None if ev_pos is None else _sha_bytes(
                evidence_lines[ev_pos]),
            "evidence_claim_sha256": ev.get("claim_sha256"),
            "evidence_sheet": str(sheet_path),
            "evidence_sheet_sha256": sheet_sha,
        })
    if missing_sheet_files:
        problems.append("evidence sheet files are missing")
    strata = defaultdict(list)
    for item in items:
        strata[item["stratum"]].append(item["fp_id"])
    stratum_rows = []
    for name, ids in sorted(strata.items()):
        first = next(i for i in items if i["stratum"] == name)
        stratum_rows.append({
            "stratum": name,
            "sampled": len(ids),
            "population": first["stratum_size"],
            "sampled_in_key": first["stratum_sampled"],
            "n_reliability": sum(i["reliability_subsample"] for i in items
                                 if i["stratum"] == name),
            "fp_ids_sha256": _sha_bytes("".join(f"{x}\n" for x in sorted(ids)).encode()),
        })
    return {
        "key_cols": key_cols, "primary_cols": primary_cols, "rel_cols": rel_cols,
        "key_rows": key_rows, "primary_rows": primary_rows, "rel_rows": rel_rows,
        "evidence": evidence, "audit": audit, "items": items, "strata": stratum_rows,
        "blank_counts": blank_counts, "problems": problems,
        "reliability_ids": sorted(rel_ids),
    }


def sampling_recomputation(data: dict) -> dict:
    """Recompute the deterministic draw and issued sheet bytes from the committed population.

    The comparison copies no claim text into the manifest: only shape, mismatch counts and
    SHA-256 hashes are emitted. This is the same draw rule held by D064/D276, recomputed here
    so the row-level manifest is not merely a restatement of the committed CSVs.
    """
    audit_builder = _load("build_v22_fp_audit")
    pop_lines = (REPO / FP_POPULATION).read_text().splitlines()
    pop = [json.loads(line) for line in pop_lines]
    drawn = audit_builder.draw_sample(pop)
    key_by_id = {r["fp_id"]: r for r in data["key_rows"]}
    primary_order = [r["fp_id"] for r in sorted(data["primary_rows"],
                                                key=lambda r: int(r["audit_order"]))]
    mismatches = []
    if set(drawn) != set(key_by_id):
        mismatches.append("the recomputed draw and key.csv do not name the same fp_id set")
    for fp_id in sorted(set(drawn) & set(key_by_id)):
        got = drawn[fp_id]
        key = key_by_id[fp_id]
        comparisons = {
            "stratum": key["stratum"] == got["stratum"],
            "stratum_size": int(key["stratum_size"]) == got["stratum_size"],
            "stratum_sampled": int(key["stratum_sampled"]) == got["stratum_sampled"],
            "reliability_subsample": ((key["reliability_subsample"] == "True")
                                      == bool(got["reliability_subsample"])),
        }
        if not all(comparisons.values()):
            mismatches.append(f"{fp_id}: key row does not match the recomputed draw")
    want_order = sorted(drawn, key=lambda i: drawn[i]["audit_order"])
    if primary_order != want_order:
        mismatches.append("sheet_primary.csv is not in the recomputed audit order")
    generated = audit_builder.sheets(pop, drawn)
    sheet_hashes = {}
    sheet_hash_mismatches = []
    for rel, path in (("sheets/key.csv", KEY), ("sheets/sheet_primary.csv", PRIMARY),
                      ("sheets/sheet_reliability.csv", RELIABILITY)):
        digest = _sha_bytes(generated[rel].encode())
        committed = _sha_file(path)
        sheet_hashes[str(path)] = {"recomputed_sha256": digest, "committed_sha256": committed,
                                   "matches_committed": digest == committed}
        if digest != committed:
            sheet_hash_mismatches.append(str(path))
    return {
        "population_rows": len(pop),
        "drawn_items": len(drawn),
        "draw_rule": "scripts/build_v22_fp_audit.py draw_sample, hash-ordered within strata",
        "key_mismatches": mismatches,
        "sheet_hash_mismatches": sheet_hash_mismatches,
        "sheet_hashes": sheet_hashes,
        "ok": not mismatches and not sheet_hash_mismatches,
    }


def sample_manifest(data: dict) -> dict:
    sampling = data["audit"]["sampling"]
    hand = data["audit"]["hand_audit"]
    draw_check = sampling_recomputation(data)
    sensitive_key_fields = {"cell", "arm", "category", "stratum", "stratum_size",
                            "stratum_sampled"}
    public_items = [{k: v for k, v in item.items() if k not in sensitive_key_fields}
                    for item in data["items"]]
    return {
        "schema": SCHEMA,
        "kind": "exact_false_positive_sample_manifest",
        "decision": DECISION,
        "generated_by": SCRIPT,
        "status": "post_hoc",
        "evidential_status": (
            "coordinator-facing provenance for the committed sample; it holds no verdict, "
            "resolution, origin guess, human label or result about any arm"
        ),
        "distribution": (
            "coordinator/owner infrastructure only; not part of a rater or adjudicator packet"
        ),
        "source_inputs": [
            _source(KEY, "sampling key and stratum assignment"),
            _source(PRIMARY, "blank primary blind sheet"),
            _source(RELIABILITY, "blank reliability blind sheet"),
            _source(EVIDENCE_JSONL, "per-item blind evidence records"),
            _source(EVIDENCE_MANIFEST, "evidence build manifest"),
            _source(FP_POPULATION, "false-positive population used to recompute the draw"),
            _source(FP_AUDIT, "false-positive audit aggregate"),
        ],
        "sample_identity": {
            "seed": sampling["seed"],
            "sample_fraction": sampling["sample_fraction"],
            "census_up_to": sampling["census_up_to"],
            "min_per_stratum": sampling["min_per_stratum"],
            "reliability_divisor": sampling["reliability_divisor"],
            "n_strata": sampling["n_strata"],
            "n_sampled": len(data["items"]),
            "n_reliability": len(data["reliability_ids"]),
        },
        "hash_conventions": {
            "csv_row_sha256": (
                "SHA-256 of UTF-8 canonical JSON of the CSV row: sorted keys, compact "
                "separators, no ASCII escaping"
            ),
            "evidence_jsonl_line_sha256": "SHA-256 of the JSONL record bytes excluding the LF",
            "fp_id_list_sha256": "SHA-256 of the sorted fp ids concatenated as '<fp_id>\\n'",
        },
        "counts": {
            "key_rows": len(data["key_rows"]),
            "primary_rows": len(data["primary_rows"]),
            "reliability_rows": len(data["rel_rows"]),
            "evidence_lines": len(data["evidence"]),
            "distinct_fp_ids": len({i["fp_id"] for i in data["items"]}),
            "response_cells_filled_in_committed_sheets": sum(data["blank_counts"].values()),
            "hand_audit_status": hand["status"],
            "hand_audit_n_verdicts": hand["n_verdicts"],
        },
        "sampling_recomputation": draw_check,
        "strata": data["strata"],
        "reliability_membership": {
            "fp_ids_sha256": _sha_bytes(
                "".join(f"{x}\n" for x in data["reliability_ids"]).encode()),
            "is_subset_of_primary": set(data["reliability_ids"]) <= {
                i["fp_id"] for i in data["items"]},
        },
        "items": public_items,
        "key_metadata_minimization": {
            "per_item_key_fields_copied": [],
            "stratum_assignment_bound_only_through_key_row_sha256": True,
            "why": (
                "the committed key already separates rater material from arm/category metadata; "
                "this coordinator manifest proves exact bytes by hash without copying that metadata "
                "onto another row-level artifact"
            ),
        },
        "integrity": {
            "problems": data["problems"],
            "blank_response_counts": data["blank_counts"],
            "sampling_recomputation_ok": draw_check["ok"],
            "ok": not data["problems"] and draw_check["ok"],
        },
        "never_created": [
            "a verdict or adjudication answer",
            "a disagreement set before independent labels exist",
            "an estimate, interval or movement of H5",
        ],
    }


def worksheet_schema() -> tuple[dict, str]:
    D = _load("fp_adjudication_design")
    template = io.StringIO()
    writer = csv.writer(template, lineterminator="\n")
    writer.writerow(D.SHEET_COLUMNS)
    template_text = template.getvalue()
    obj = {
        "schema": SCHEMA,
        "kind": "blinded_adjudication_worksheet_contract",
        "decision": DECISION,
        "generated_by": SCRIPT,
        "status": "post_hoc",
        "evidential_status": (
            "a blank form and machine-readable blinding contract; it holds no rater code, "
            "adjudication answer, human label or disagreement row"
        ),
        "source_inputs": [
            _source(PROTOCOL_MANIFEST, "protocol manifest, handouts, packet digests and issued pin"),
            _source(Path("scripts/fp_adjudication_design.py"),
                    "operational blinded adjudication sheet builder whose constants this contract quotes"),
        ],
        "columns": [
            {"name": c, "role": role}
            for c, role in [
                ("adj_order", "blinded presentation order, assigned at issue"),
                ("fp_id", "sample item identifier"),
                ("audit_order", "original blind audit order"),
                ("world_id", "world shown in evidence"),
                ("noise", "world noise condition shown in evidence"),
                ("claimed_class", "defect class claimed by the agent"),
                ("citations", "citations exactly as issued"),
                ("code_x", "first blinded side's independent code"),
                ("notes_x", "first blinded side's independent notes"),
                ("code_y", "second blinded side's independent code"),
                ("notes_y", "second blinded side's independent notes"),
                ("resolved_verdict", "adjudicator response field; blank at issue"),
                ("resolution_notes", "adjudicator response field; blank at issue"),
            ]
        ],
        "response_fields": list(D.FILL),
        "non_editable_fields": [c for c in D.SHEET_COLUMNS if c not in D.FILL],
        "row_selection_rule": {
            "source": "the locked two-rater reconciliation worksheet",
            "include": (
                "only rows unresolved after reconciliation and selected by the explicit scope "
                "of scripts/fp_adjudication_design.py adj-issue"
            ),
            "scopes": list(D.SCOPES),
            "current_committed_item_rows": 0,
            "why_zero_rows_are_correct": (
                "no owner decision, independent human sheet, reconciliation lock or disagreement "
                "set exists in this tree; the operational adjudication rows are not identifiable yet"
            ),
        },
        "blinding_rule": {
            "order": "rows are sorted by sha256(seed, 'order', fp_id)",
            "x_side": "x is rater a when the low bit of sha256(seed, 'side', fp_id) is 0, else b",
            "seed": (
                "sha256 of canonical JSON containing the adjudication schema, protocol hash, "
                "issued pin hash, reconciliation lock hash, rater ids, adjudicator id and scope"
            ),
            "key_file": (
                "the coordinator-only key records x_is per fp_id and no code; it is not shown "
                "to the adjudicator before closure"
            ),
            "independent_labels_remain_named_only_in_reconciliation": True,
        },
        "template": {
            "path": WORKSHEET_TEMPLATE,
            "sha256": _sha_bytes(template_text.encode()),
            "header_only": True,
            "valid_for_operational_import": False,
            "reason_not_importable": (
                "it is a pre-label schema artifact, not an issued adjudication sheet; only "
                "adj-issue can issue the operational sheet after a real lock"
            ),
        },
        "hard_invariants": [
            "the adjudicator never sees which side is rater a or b",
            "the sheet is never rewritten after issue",
            "a returned file must preserve every issued cell outside the two response fields",
            "a model or program id is not a rater or adjudicator",
            "no row may be written before a real reconciliation lock exists",
        ],
    }
    return obj, template_text


def human_file_boundary() -> dict:
    """File-existence boundary of the human review. This scans names only; it never opens a
    verdict, origin guess, worksheet, adjudication return or owner decision."""
    fp = REPO / FP
    verdicts = fp / "verdicts"
    recon = fp / "reconciliation"
    blinding = fp / "blinding"
    execution = fp / "execution"
    names = {
        "owner_decision_files": sorted(p.name for p in execution.glob("OWNER_DECISION.json")),
        "verdict_csv_files": sorted(p.name for p in verdicts.glob("*.csv")),
        "attestation_files": sorted(p.name for p in verdicts.glob("*.attest.json")),
        "session_log_files": sorted(p.name for p in verdicts.glob("*.session.jsonl")),
        "origin_guess_files": sorted(p.name for p in blinding.glob("*.origin_guess.csv")),
        "reconciliation_lock_files": sorted(p.name for p in recon.glob("*.lock.json")),
        "reconciliation_worksheet_files": sorted(p.name for p in recon.glob("*.worksheet.csv")),
        "adjudication_files": sorted(p.name for p in recon.glob("*.adjudication.*")),
        "closure_files": sorted(p.name for p in recon.glob("*.closure.json")),
    }
    present = {k: len(v) for k, v in names.items()}
    any_human_file = any(present.values())
    return {
        "scan_reads_file_names_only": True,
        "counts": present,
        "names": names,
        "any_owner_or_human_review_file_present": any_human_file,
        "pre_label_state": (not any_human_file),
        "state_label": ("no_human_review_started" if not any_human_file
                        else "human_review_file_present_contract_refresh_required"),
    }


def reconciliation_schema(boundary: dict) -> dict:
    return {
        "schema": SCHEMA,
        "kind": "false_positive_reconciliation_state_machine_schema",
        "decision": DECISION,
        "generated_by": SCRIPT,
        "status": "post_hoc",
        "evidential_status": (
            "a machine-readable protocol schema; it contains no human verdict, resolution, "
            "origin guess or adjudication label"
        ),
        "source_inputs": [
            _source(Path("scripts/fp_review.py"),
                    "operational reconciliation lock/open/check implementation"),
            _source(Path("scripts/check_v22_fp_verdicts.py"),
                    "verdict intake checker and disagreement worksheet writer"),
            _source(FP / "protocol/HANDOUT_coordinator.md", "coordinator instructions"),
            _source(FP / "protocol/HANDOUT_adjudicator.md", "adjudicator instructions"),
        ],
        "states": [
            {"state": "not_started", "current": boundary["pre_label_state"],
             "enter_when": "no valid owner decision and no rater fileset exists",
             "writes": []},
            {"state": "independent_labeling", "current": False,
             "enter_when": "the owner decision names the design and participants",
             "writes": ["verdicts/<rater>.csv", "verdicts/<rater>.attest.json",
                        "verdicts/<rater>.session.jsonl"]},
            {"state": "locked", "current": False,
             "enter_when": "reconcile lock succeeds before raters see each other's codes",
             "writes": ["reconciliation/<a>__<b>.lock.json"]},
            {"state": "worksheet_open", "current": False,
             "enter_when": "reconcile open derives the disagreement worksheet from locked sheets",
             "writes": ["reconciliation/<a>__<b>.worksheet.csv"]},
            {"state": "reconciled_or_adjudicated", "current": False,
             "enter_when": "the worksheet is filled by the two people or a third adjudicator",
             "writes": ["the same worksheet, then closure evidence"]},
        ],
        "role_separation": {
            "owner": [
                "chooses the review design and participant ids in the owner-decision file",
                "supplies or withholds owner attestations and external evidence as owner actions",
                "is never impersonated by this contract or by a program",
            ],
            "coordinator": [
                "runs instrument checks, packet builds, lock/open/check and closure commands",
                "edits no verdict, attestation, origin guess or lock",
                "does not tell one rater what another entered before the lock",
            ],
            "rater": [
                "judges independently at a terminal before reconciliation",
                "files an attestation and origin guess before the lock",
                "may revise only before the lock through the logging review instrument",
            ],
            "adjudicator": [
                "is needed only for unresolved disagreements under the owner's chosen design",
                "sees blinded x/y sides, not rater identities, when the blinded adjudication path is used",
                "writes only worksheet/adjudication response fields and may leave an item unresolved",
            ],
            "program": [
                "builds evidence, checks shape and hashes, recomputes arithmetic and reports gaps",
                "never judges, resolves, imputes or converts model output into human truth",
            ],
        },
        "objects": {
            "independent_verdict_lock": {
                "file_pattern": "results/v22/fp_audit/reconciliation/<a>__<b>.lock.json",
                "required_fields": [
                    "schema", "kind", "a", "b", "locked_on", "files", "issued_sheets",
                    "n_shared", "n_reliability_items_not_judged_by_both", "shared_ids",
                    "disagree_ids", "origin_guess_files", "locked_without_an_origin_guess_by",
                    "independent_table", "rule",
                ],
                "immutable_after_write": True,
                "hash_locked_inputs": [
                    "<a>.csv", "<a>.attest.json", "<b>.csv", "<b>.attest.json",
                    "<a>.origin_guess.csv", "<b>.origin_guess.csv",
                ],
            },
            "reconciliation_worksheet": {
                "file_pattern": "results/v22/fp_audit/reconciliation/<a>__<b>.worksheet.csv",
                "columns": RECON_WORKSHEET_COLUMNS,
                "blank_at_open": RECON_FILL_FIELDS,
                "immutable_issued_fields": [c for c in RECON_WORKSHEET_COLUMNS
                                            if c not in RECON_FILL_FIELDS],
                "resolution_rules": [
                    "resolved_verdict must be in the verdict codebook when present",
                    "resolved_on must be an ISO date not before the lock",
                    "a resolution requires resolution_notes",
                    "resolved_by must name both raters or a third person, never a model",
                    "an empty resolved_verdict with any other resolution text is malformed",
                ],
            },
            "reconciliation_report": {
                "producer": "scripts/fp_review.py reconcile check",
                "counts_only_at_print_time": True,
                "primary_use": (
                    "validate hashes, worksheet shape, resolution completeness and warnings; "
                    "independent CSVs remain the kappa and primary-estimate inputs"
                ),
            },
        },
        "forbidden_transitions": [
            "editing an independent CSV or origin guess after its lock",
            "opening a disagreement worksheet before a lock exists",
            "treating a worksheet resolution as an independent label",
            "feeding resolved labels into the registered estimator without a dated decision entry",
            "using a model-written worksheet or model output as a human label",
        ],
        "current_tree_boundary": {
            "hand_audit_status": "not_done",
            "committed_human_verdicts": 0,
            "owner_or_human_review_file_counts": boundary["counts"],
            "pre_label_state": boundary["pre_label_state"],
            "state_label": boundary["state_label"],
            "meaning": ("the schema is ready; no state transition has occurred"
                        if boundary["pre_label_state"] else
                        "a human-review file exists, so this pre-label contract must be refreshed"),
        },
    }


def consequence_plan(boundary: dict) -> dict:
    h5 = json.loads((REPO / H5_FP_CONSEQUENCES).read_text())
    outcomes = [
        {
            "state": "no_human_review_started",
            "current": True,
            "trigger": "present tree: no owner decision, rater fileset, lock or adjudication file",
            "may_move": ["nothing"],
            "must_not_move": ["H5", "any registered estimate", "semantic/format recall accounting"],
            "required_regeneration": [
                "scripts/fp_adjudication_human_package.py",
                "scripts/fp_adjudication_execution_automation.py",
                "scripts/fp_adjudication_owner_cascade.py",
                "scripts/fp_adjudication_execution_packet.py",
                SCRIPT,
            ],
        },
        {
            "state": "owner_decision_written",
            "current": False,
            "trigger": "a valid OWNER_DECISION.json appears",
            "may_move": ["operational readiness state only"],
            "must_not_move": ["H5", "any estimate", "any scientific verdict"],
            "required_regeneration": [
                "scripts/fp_adjudication_human_package.py",
                "scripts/fp_adjudication_execution_automation.py",
                "scripts/fp_adjudication_owner_cascade.py",
                "scripts/fp_adjudication_execution_packet.py",
                SCRIPT,
            ],
        },
        {
            "state": "independent_labels_locked",
            "current": False,
            "trigger": "reconcile lock succeeds",
            "may_move": [
                "post-hoc human-label audit state",
                "inter-rater/descriptive agreement evidence after its owning checks run",
            ],
            "must_not_move": [
                "independent CSV bytes after lock",
                "registered H5 without its registered decision procedure",
                "origin guesses after lock",
            ],
            "required_regeneration": [
                "the false-positive audit estimate by its owning builder only",
                "scripts/fp_adjudication_human_package.py",
                "scripts/fp_adjudication_execution_automation.py",
                "scripts/fp_adjudication_owner_cascade.py",
                "scripts/fp_adjudication_execution_packet.py",
                SCRIPT,
            ],
        },
        {
            "state": "no_across_boundary_disagreement",
            "current": False,
            "trigger": "locked labels leave no unresolved pair across the defensible boundary",
            "may_move": ["adjudication need: no adjudicator packet is needed"],
            "must_not_move": ["truth by unanimity", "H5 by implication"],
            "required_regeneration": [
                "the owning analysis and cascade artifacts",
                SCRIPT,
            ],
        },
        {
            "state": "adjudication_required",
            "current": False,
            "trigger": "unresolved across-boundary rows exist after reconciliation",
            "may_move": ["the adjudicator may receive exactly the derived blinded rows"],
            "must_not_move": [
                "the row set beyond the lock-derived scope",
                "side assignment outside the sealed seed rule",
                "any label before a person writes one",
            ],
            "required_regeneration": [
                "the operational adjudication sheet through adj-issue only",
                "the D276 adjudicator packet through its packet builder only",
                "cascade, operator-next and precondition artifacts",
                SCRIPT,
            ],
        },
        {
            "state": "partial_or_malformed_return",
            "current": False,
            "trigger": "an adjudication return is partial, malformed, withdrawn or late",
            "may_move": ["missing-data and rollback state"],
            "must_not_move": [
                "empty answers by imputation",
                "a late file into a closed review",
                "a malformed CSV into the worksheet",
            ],
            "required_regeneration": [
                "missing-data audit",
                "owner cascade",
                "rollback/withdrawal evidence",
                SCRIPT,
            ],
        },
        {
            "state": "closure_completed",
            "current": False,
            "trigger": "all protocol closure gates pass",
            "may_move": [
                "post-hoc sensitivity readings that a dated decision entry explicitly licenses",
                "the human-audit status from not_done",
            ],
            "must_not_move": [
                "registered H5 automatically",
                "semantic/format recall accounting",
                "the independent labels used for agreement statistics",
                "README, paper, release or preregistration wording automatically",
            ],
            "required_regeneration": [
                "the owning estimate builder and every downstream cascade artifact in dependency order",
                "H5 consequence/post-hoc artifacts if their inputs move",
                "README/paper/prose gates only after their owning artifacts move lawfully",
                SCRIPT,
            ],
        },
    ]
    for row in outcomes:
        row["current"] = (row["state"] == "no_human_review_started"
                          and boundary["pre_label_state"])
    return {
        "schema": SCHEMA,
        "kind": "false_positive_adjudication_consequence_propagation_plan",
        "decision": DECISION,
        "generated_by": SCRIPT,
        "status": "post_hoc",
        "evidential_status": (
            "a propagation plan over future review states; it adjudicates nothing, predicts no "
            "human answer and moves no registered result"
        ),
        "source_inputs": [
            _source(H5_FP_CONSEQUENCES, "post-hoc H5 false-positive consequence lattice"),
            _source(OWNER_CASCADE, "existing owner/review dependency cascade"),
            _source(EXECUTION_INFRA, "execution-infrastructure conformance evidence"),
            _source(DECISION_CONSEQUENCES, "existing adjudication operational outcome map"),
        ],
        "current_tree_boundary": boundary,
        "scientific_frame": {
            "h5_fp_consequences_schema": h5.get("schema"),
            "lattice_is_scenario_arithmetic": True,
            "no_categorical_forgiveness_vertex_reverses_h5": True,
            "false_positive_forgiveness_moves_rework_not_recall": True,
            "these_are_not_human_verdicts": True,
        },
        "outcomes": outcomes,
        "global_rules": [
            "independent labels remain primary for agreement and the audit estimate",
            "resolved or adjudicated labels are a second discussed reading unless a dated decision says otherwise",
            "no human-label file is created, edited, imported or interpreted by this contract",
            "no generated downstream artifact may be hand-edited to look current",
            "owner decisions, attestations and external evidence remain owner actions",
        ],
        "propagation_matrix": {
            "human_state_changes_make_this_contract_stale": True,
            "registered_inputs_never_written_by_this_contract": [
                "results/v22/registered_analysis.json",
                "results/v22/episodes_v22.jsonl",
                "results/v22/fp_audit/fp_population.jsonl",
                "results/v22/fp_audit/sheets/key.csv",
                "README.md",
                "PRE-REGISTRATION.md",
                "PRE-REGISTRATION-V2.md",
                "PRE-REGISTRATION-V3.md",
            ],
        },
    }


def sample_md(manifest: dict) -> str:
    c = manifest["counts"]
    lines = [
        "# Exact false-positive sample manifest (D292)", "",
        "Generated by `scripts/fp_adjudication_protocol_contract.py`; do not edit.", "",
        "This is coordinator-facing provenance, not rater or adjudicator material. It contains no verdict, resolution, origin guess or human label.", "",
        "| quantity | value |", "|---|---:|",
        f"| key rows | {c['key_rows']} |",
        f"| primary rows | {c['primary_rows']} |",
        f"| reliability rows | {c['reliability_rows']} |",
        f"| evidence JSONL lines | {c['evidence_lines']} |",
        f"| distinct sampled fp ids | {c['distinct_fp_ids']} |",
        f"| committed response cells filled | {c['response_cells_filled_in_committed_sheets']} |",
        f"| hand-audit status | `{c['hand_audit_status']}` |", "",
        "Every item row in the JSON binds the fp id to hashes of its key row, blind sheet row, evidence JSONL line and evidence sheet. The row text is not copied here.", "",
        "## Strata", "", "| stratum | population | sampled | reliability | fp-id-list SHA-256 |",
        "|---|---:|---:|---:|---|",
    ]
    lines += [
        f"| `{s['stratum']}` | {s['population']} | {s['sampled']} | {s['n_reliability']} | `{s['fp_ids_sha256'][:16]}…` |"
        for s in manifest["strata"]
    ]
    lines += ["", f"Integrity: `{'ok' if manifest['integrity']['ok'] else 'FAIL'}`.", ""]
    return "\n".join(lines)


def worksheet_md(schema: dict) -> str:
    lines = [
        "# Blinded adjudication worksheet contract (D292)", "",
        "Generated by `scripts/fp_adjudication_protocol_contract.py`; do not edit.", "",
        "The committed CSV beside this file is header-only. That is the only honest pre-label worksheet: no independent human labels exist, so no disagreement rows exist from which an operational adjudication sheet could be derived.", "",
        f"- columns: {len(schema['columns'])}",
        f"- response fields: `{', '.join(schema['response_fields'])}`",
        f"- committed item rows: {schema['row_selection_rule']['current_committed_item_rows']}",
        f"- valid for operational import: `{schema['template']['valid_for_operational_import']}`", "",
        "The operational sheet is issued only by `scripts/fp_adjudication_design.py adj-issue` after a real reconciliation lock. Its order and x/y side assignment are deterministic functions of the lock-derived seed; the coordinator-only key does not reveal codes.", "",
        "## Hard invariants", "",
    ]
    lines += [f"- {x}" for x in schema["hard_invariants"]]
    lines.append("")
    return "\n".join(lines)


def recon_md(schema: dict) -> str:
    lines = [
        "# Reconciliation schema (D292)", "",
        "Generated by `scripts/fp_adjudication_protocol_contract.py`; do not edit.", "",
        "The schema fixes the state machine before any human label exists. It contains no label and does not open one.", "",
        "## States", "", "| state | current | entry condition |", "|---|---|---|",
    ]
    lines += [
        f"| `{s['state']}` | `{s['current']}` | {s['enter_when']} |" for s in schema["states"]
    ]
    ws = schema["objects"]["reconciliation_worksheet"]
    lines += [
        "", "## Worksheet fields", "",
        f"- blank at open: `{', '.join(ws['blank_at_open'])}`",
        f"- immutable issued fields: `{', '.join(ws['immutable_issued_fields'])}`", "",
        "## Role separation", "",
    ]
    for role, duties in schema["role_separation"].items():
        lines.append(f"- **{role}**: " + "; ".join(duties))
    lines += ["", "## Forbidden transitions", ""]
    lines += [f"- {x}" for x in schema["forbidden_transitions"]]
    lines.append("")
    return "\n".join(lines)


def plan_md(plan: dict) -> str:
    lines = [
        "# Consequence propagation plan (D292)", "",
        "Generated by `scripts/fp_adjudication_protocol_contract.py`; do not edit.", "",
        "This plan says what future human-review states would make stale and what they may or must never move. It adjudicates nothing and predicts no human answer.", "",
        "| state | current | may move | must never move automatically |", "|---|---|---|---|",
    ]
    for row in plan["outcomes"]:
        lines.append(
            f"| `{row['state']}` | `{row['current']}` | {'; '.join(row['may_move'])} | "
            f"{'; '.join(row['must_not_move'])} |"
        )
    lines += ["", "## Global rules", ""]
    lines += [f"- {x}" for x in plan["global_rules"]]
    lines.append("")
    return "\n".join(lines)


def readme(manifest: dict, worksheet: dict, recon: dict, plan: dict) -> str:
    return "\n".join([
        "# False-positive adjudication protocol contract pack (D292)", "",
        "Generated by `scripts/fp_adjudication_protocol_contract.py`. Nobody has judged anything; this directory holds no verdict, origin guess, adjudication answer or item-level human label.", "",
        "| file | what |", "|---|---|",
        "| `SAMPLE_MANIFEST.json`, `.md` | exact row-level sample provenance and integrity hashes |",
        "| `BLINDED_WORKSHEET_SCHEMA.json`, `BLINDED_WORKSHEET_TEMPLATE.csv`, `.md` | the exact blinded adjudication form; zero rows because no disagreement set exists |",
        "| `RECONCILIATION_SCHEMA.json`, `.md` | lock/open/check state machine and immutable worksheet contract |",
        "| `CONSEQUENCE_PROPAGATION_PLAN.json`, `.md` | future-state propagation, scientific boundaries and forbidden automatic moves |", "",
        f"Sample integrity: `{'ok' if manifest['integrity']['ok'] else 'FAIL'}`; worksheet rows: `{worksheet['row_selection_rule']['current_committed_item_rows']}`; current reconciliation state: `{next(s['state'] for s in recon['states'] if s['current'])}`; plan outcomes: `{len(plan['outcomes'])}`.", "",
        "Operational actions remain in the pre-existing instruments (`fp_review.py`, `fp_adjudication_design.py`, the D208-D240 cascade and the D276 packet builder). This pack is a contract and audit layer, not a substitute operator and not a human label.", "",
    ])


def build() -> tuple[dict[str, str], dict, dict, dict, dict]:
    data = load_sample()
    boundary = human_file_boundary()
    manifest = sample_manifest(data)
    worksheet, template_text = worksheet_schema()
    recon = reconciliation_schema(boundary)
    plan = consequence_plan(boundary)
    files = {
        SAMPLE_JSON: _dump(manifest),
        SAMPLE_MD: sample_md(manifest),
        WORKSHEET_SCHEMA: _dump(worksheet),
        WORKSHEET_TEMPLATE: template_text,
        WORKSHEET_MD: worksheet_md(worksheet),
        RECON_SCHEMA: _dump(recon),
        RECON_MD: recon_md(recon),
        PLAN_JSON: _dump(plan),
        PLAN_MD: plan_md(plan),
        README: readme(manifest, worksheet, recon, plan),
    }
    return files, manifest, worksheet, recon, plan


def write_files(files: dict[str, str]) -> None:
    for rel, text in files.items():
        path = REPO / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def verify_committed() -> list[str]:
    files, manifest, worksheet, _recon, plan = build()
    errors = []
    for rel, text in files.items():
        path = REPO / rel
        if not path.is_file():
            errors.append(f"{rel}: missing")
        elif path.read_text(encoding="utf-8") != text:
            errors.append(f"{rel}: not the rendering of {SCRIPT}")
    if not manifest["integrity"]["ok"]:
        errors += [f"sample integrity: {p}" for p in manifest["integrity"]["problems"]]
    if worksheet["row_selection_rule"]["current_committed_item_rows"] != 0:
        errors.append("the pre-label worksheet contract is not zero-row")
    if not any(row["current"] for row in plan["outcomes"] if row["state"] == "no_human_review_started"):
        errors.append("the current-tree propagation state is not no_human_review_started")
    return errors


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="write nothing; fail unless committed bytes are current")
    ap.add_argument("command", nargs="?", choices=["verify"], default=None)
    args = ap.parse_args(argv)
    if args.check or args.command == "verify":
        errors = verify_committed()
        for e in errors:
            print(f"ERROR {e}")
        print("fp adjudication protocol contract: " + ("FAIL" if errors else "ok"))
        return 1 if errors else 0
    files, *_ = build()
    write_files(files)
    print(f"wrote {len(files)} files under {OUT_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
