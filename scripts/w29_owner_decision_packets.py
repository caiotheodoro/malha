#!/usr/bin/env python3
"""Three owner decision packets: human FP adjudication, GitHub/HF publication, external replication.

POST HOC (docs/DECISIONS.md D372). This script decides nothing. It selects and
recommends no option, writes no owner decision file, supplies no attestation,
creates no label or adjudication answer, reads no credential, contacts no
network, uploads nothing, publishes nothing, tags nothing and opens no pull
request. For each of the three surfaces it puts side by side, from committed
bytes only:

  * the question that is the owner's, the options upstream records, and the
    fields of the owner's template that are still null;
  * the exact evidence a decision would be about: path, SHA-256 and byte count
    of primary files, hashed again from the working tree;
  * the current state read from files (what is absent, what is present);
  * the rollback and containment rows upstream already rehearsed or designed;
  * what remains open, each item with the machine reading it rests on.

    uv run python scripts/w29_owner_decision_packets.py          # write artifacts
    uv run python scripts/w29_owner_decision_packets.py --check  # byte check + guards
    uv run python scripts/w29_owner_decision_packets.py verify   # read-only audit

Two kinds of input are kept apart. Primary evidence (sealed audit files, release
indexes, container receipts, receipt slots, intake templates) is byte-pinned.
Generated upstream packets are read semantically and not byte-pinned, because
their bytes follow other generated files; every value taken from one names the
file and the field it came from. Nothing here depends on HEAD: `make
release-order` stays the only release verdict and is named, not copied.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

SCRIPT = "scripts/w29_owner_decision_packets.py"
SCHEMA = "malha-w29-owner-decision-packets/1"
DECISION = "D372"
LANE = "ownerfp-hf-publication-decision-packet"
OUT_DIR = "results/v29_owner_decision_packets"
REPORT_REL = f"{OUT_DIR}/DECISION_PACKETS.json"
README_REL = f"{OUT_DIR}/README.md"
DOC_REL = "docs/W29_OWNER_DECISION_PACKETS.md"
STATUS = "open_three_packets_no_owner_decision_no_upload_no_external_evidence"
PACKET_IDS = ("human_fp_adjudication", "github_hf_publication", "external_replication")

FP = "results/v22/fp_audit"
FP_DECISION = f"{FP}/execution/OWNER_DECISION.json"
FP_TEMPLATE = f"{FP}/execution/OWNER_DECISION.template.json"
FP_ISSUED_PIN = f"{FP}/protocol/ISSUED_PIN.json"
FP_AUDIT = f"{FP}/fp_audit.json"
FP_CONSEQ = "results/v22_h5_fp_consequences/h5_fp_consequences.json"
FP_ROLLBACK = "results/v22_fp_adjudication_execution_automation/ROLLBACK_DRILLS.json"
FP_PRIMARY = (
    FP_TEMPLATE, FP_ISSUED_PIN, f"{FP}/protocol/PROTOCOL_MANIFEST.json", FP_AUDIT,
    f"{FP}/fp_population.jsonl", f"{FP}/execution/ANALYSIS_PLAN.json",
    f"{FP}/execution/OWNER_PACKET.md", FP_CONSEQ, FP_ROLLBACK,
)
PRECONDITIONS = "results/v28_owner_fp_externaldecision_preconditions/EXTERNALDECISION_PRECONDITIONS.json"
PUB_PACKAGE = "results/release/publication_evidence_package.json"
HF_DIR = "release/hf-v2.2"
GH_DIR = "release/v22-exploratory"
HF_RECEIPT = f"{HF_DIR}/UPLOAD_RECEIPT.json"
HF_PLAN = f"{HF_DIR}/UPLOAD_PLAN.json"
CI_SLOTS = ("validation_receipt.json", "github_actions_receipt.json", "github_actions_full_receipt.json")
CI_ARCHIVE = "results/ci/w16"
ENDGAME_DIR = "results/repro/external_replication_endgame"
ENDGAME = f"{ENDGAME_DIR}/EXTERNAL_REPLICATION_ENDGAME.json"
RECEIPT_GLOB = "results/repro/pool_env/container_receipt*.json"
READINESS_DIR = "results/repro/thirdparty_readiness"
EXT_INTAKE = (
    f"{ENDGAME_DIR}/EXTERNAL_REPLICATION_PACKET.schema.json",
    f"{ENDGAME_DIR}/EXTERNAL_REPLICATION_PACKET.template.json",
    f"{ENDGAME_DIR}/CUSTODY_EVENT.schema.json",
    f"{ENDGAME_DIR}/OPERATOR_PROCEDURE.md",
    f"{READINESS_DIR}/EXTERNAL_ATTESTATION.schema.json",
    f"{READINESS_DIR}/EXTERNAL_ATTESTATION.template.json",
    f"{READINESS_DIR}/HARDWARE_ENVIRONMENT_MANIFEST.schema.json",
    f"{READINESS_DIR}/HARDWARE_ENVIRONMENT_MANIFEST.template.json",
    "scripts/thirdparty_capture.py",
)
SEMANTIC_INPUTS = (PRECONDITIONS, PUB_PACKAGE, ENDGAME)
EXTERNAL_RUNNER_KINDS = ("third_party", "independent_operator")
HEX64 = re.compile(r"[0-9a-f]{64}\Z")
SECRET_SHAPE = re.compile(
    r"\bhf_[A-Za-z0-9]{16,}\b|\bgh[pousr]_[A-Za-z0-9]{20,}\b|"
    r"\bgithub_pat_[A-Za-z0-9_]{20,}\b|\bsk-(?:proj-|ant-)?[A-Za-z0-9_\-]{20,}\b|"
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----"
)
NON_ACTIONS = [
    "no owner decision file was written and no option was selected or recommended",
    "no human label, rater sheet, reconciliation or adjudication answer was created",
    "no attestation was supplied and no external party was contacted or invented",
    "no credential was read, no network was contacted, nothing was uploaded, published or tagged",
    "no container, world, validation tier or reproduction was run",
    "no frozen, pre-registered or sealed input was edited",
]


def canon(obj: Any) -> str:
    return json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_bytes(rel: str) -> bytes:
    path = ROOT / rel
    if not path.is_file():
        raise SystemExit(f"missing committed input: {rel}")
    return path.read_bytes()


def read_json(rel: str) -> Any:
    return json.loads(read_bytes(rel))


def pin(rel: str) -> dict[str, Any]:
    raw = read_bytes(rel)
    return {"path": rel, "sha256": sha_bytes(raw), "bytes": len(raw)}


def tracked(pattern: str) -> list[str]:
    out = subprocess.run(
        ["git", "ls-files", "--", pattern], cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout
    return sorted(line for line in out.splitlines() if line)


def present(rel: str) -> dict[str, Any]:
    return {"path": rel, "on_disk": (ROOT / rel).exists(), "tracked": bool(tracked(rel))}


def null_leaves(obj: Any, prefix: str = "") -> list[str]:
    if isinstance(obj, dict):
        out: list[str] = []
        for key in sorted(obj):
            out += null_leaves(obj[key], f"{prefix}.{key}" if prefix else key)
        return out
    return [prefix] if obj is None else []


def upstream_options(pre: dict[str, Any], owner_item: str) -> list[str]:
    return sorted({row["option"] for row in pre["owner_precondition_packets"] if row["owner_item"] == owner_item})


def open_item(item_id: str, basis: dict[str, Any], waits_on: str) -> dict[str, Any]:
    return {"id": item_id, "state": "open", "waits_on": waits_on, "machine_basis": basis}


def fp_packet(pre: dict[str, Any]) -> dict[str, Any]:
    import fp_adjudication_design as design

    template = read_json(FP_TEMPLATE)
    issued = read_json(FP_ISSUED_PIN)
    audit = read_json(FP_AUDIT)
    conseq = read_json(FP_CONSEQ)
    rollback = read_json(FP_ROLLBACK)
    nxt = design.owner_next_here()
    issued_rows = []
    for rel in sorted(issued["files"]):
        want = issued["files"][rel]
        raw = read_bytes(rel)
        issued_rows.append({
            "path": rel, "sha256": sha_bytes(raw), "bytes": len(raw),
            "equals_issued_pin": sha_bytes(raw) == want["sha256"] and len(raw) == want["n_bytes"],
        })
    review_files = {
        name: [p for p in tracked(f"{FP}/{name}/") if not p.endswith("/README.md")]
        for name in ("verdicts", "reconciliation")
    }
    decision_file = present(FP_DECISION)
    robustness = conseq["scenario_lattice"]["partial_selection_robustness"]
    return {
        "id": "human_fp_adjudication",
        "question_for_the_owner": "whether, and under which design, people judge the sampled agent-originated false positives",
        "decides": "the owner only",
        "owner_template": {
            **pin(FP_TEMPLATE),
            "copy_to": FP_DECISION,
            "null_fields": null_leaves(template),
            "fixed_fields": {k: template[k] for k in ("decision_entry", "kind", "protocol_sha256", "schema")},
        },
        "options_recorded_upstream": {
            "source": f"{PRECONDITIONS}#owner_precondition_packets[owner_item=human_fp_adjudication].option",
            "options": upstream_options(pre, "human_fp_adjudication"),
            "selected": None,
            "recommended": None,
        },
        "current_state": {
            "decision_file": decision_file,
            "stage": {"source": "scripts/fp_adjudication_design.py owner_next_here()",
                      **{k: nxt[k] for k in ("stage", "waits_on", "what", "exit_code")},
                      "preflight": nxt["preflight"]},
            "hand_audit": {"source": f"{FP_AUDIT}#hand_audit",
                           **{k: audit["hand_audit"][k] for k in ("status", "n_verdicts", "auditors")}},
            "tracked_review_files_other_than_readme": review_files,
        },
        "what_a_decision_is_about": {
            "sample": {"source": f"{FP_AUDIT}#population,sampling",
                       **{k: audit["population"][k] for k in ("n_agent_cells", "n_agent_episodes", "n_false_positives", "n_agent_originated")},
                       **{k: audit["sampling"][k] for k in ("n_sampled", "n_reliability", "n_strata", "sample_fraction", "seed")},
                       "evidential_status": audit["evidential_status"]},
            "protocol_sha256": template["protocol_sha256"],
            "issued_files": {"source": FP_ISSUED_PIN, "count": len(issued_rows),
                             "all_equal_issued_pin": all(r["equals_issued_pin"] for r in issued_rows),
                             "rows": issued_rows},
        },
        "consequence_boundary": {
            "source": FP_CONSEQ,
            "evidential_status": conseq["evidential_status"],
            "status": conseq["status"],
            "not_a_registered_reading": conseq["not_a_registered_reading"],
            "cell": conseq["cell"],
            "registered_h5": conseq["registered_h5"],
            "partial_selection_robustness": {k: robustness[k] for k in (
                "decision_reversal_possible_within_frame", "maximum_total_uplift_brl_per_world",
                "minimum_total_uplift_brl_per_world")},
            "hand_audit_status": conseq["hand_audit"]["status"],
            "computed_here": False,
        },
        "primary_evidence": [pin(rel) for rel in FP_PRIMARY],
        "rollback": {
            "source": FP_ROLLBACK,
            "evidential_status": rollback["evidential_status"],
            "drills_ok": rollback["ok"],
            "controls": rollback["controls"],
            "rows": [{k: row[k] for k in ("id", "group", "ok", "what")} for row in rollback["rows"]],
            "commands": rollback["commands"],
            "rerun": rollback["rerun"],
            "review_files_to_roll_back_now": sum(len(v) for v in review_files.values()) + int(decision_file["on_disk"]),
            "rehearsed_on_placeholder_codes_only": True,
        },
        "open": [
            open_item("owner_decision_absent", {"decision_file_on_disk": decision_file["on_disk"],
                                                "stage": nxt["stage"]}, "owner"),
            open_item("no_person_has_judged_a_false_positive",
                      {"hand_audit_status": audit["hand_audit"]["status"],
                       "n_verdicts": audit["hand_audit"]["n_verdicts"]}, "raters named by the owner"),
            open_item("rater_independence_and_blindness_are_human_facts",
                      {"owner_template_field_null": "a_rater_has_seen_the_key_or_the_results_by_cell" in null_leaves(template)},
                      "owner attestation"),
            open_item("no_adjudicated_consequence_exists",
                      {"consequence_artifact_hand_audit_status": conseq["hand_audit"]["status"]},
                      "a closed review"),
        ],
        "verify_commands": [
            "make fp-owner-next",
            "make fp-adjudication-human-package-audit",
            "make fp-adjudication-execution-owner-preconditions",
            "make fp-protocol-check",
        ],
    }


def slot_rows() -> list[dict[str, Any]]:
    rows = []
    for name in CI_SLOTS:
        rel, arch = f"results/ci/{name}", f"{CI_ARCHIVE}/{name}"
        raw = read_bytes(rel)
        rows.append({**pin(rel), "names_commit": json.loads(raw)["commit"],
                     "archive_path": arch, "bytes_equal_archive": raw == read_bytes(arch)})
    return rows


def publication_packet(pre: dict[str, Any]) -> dict[str, Any]:
    pkg = read_json(PUB_PACKAGE)
    plan = read_json(HF_PLAN)
    auth = pkg["owner_authorization_path"]
    template = auth["template_not_a_decision"]
    index_pins = [pin(rel) for rel in tracked(f"{HF_DIR}/") + tracked(f"{GH_DIR}/")]
    recorded = pkg["inputs_sha256"]
    slots = slot_rows()
    receipt = present(HF_RECEIPT)
    matrix = pkg["rollback_consequence_matrix"]
    bind = pkg["checksum_binding"]
    return {
        "id": "github_hf_publication",
        "question_for_the_owner": "whether each target is published at all, under which GitHub tag, by whom, with which credential scope",
        "decides": "the owner only",
        "targets": pkg["scope"]["targets"],
        "excluded_targets": pkg["scope"]["excluded_targets"],
        "owner_template": {
            "source": f"{PUB_PACKAGE}#owner_authorization_path",
            "null_fields": null_leaves(template),
            "non_null_fields": sorted(k for k, v in template.items() if v is not None),
            "decision_record_written": auth["decision_record_written"],
            "required_before_any_execution": auth["required_before_any_execution"],
        },
        "options_recorded_upstream": {
            "source": f"{PRECONDITIONS}#owner_precondition_packets[owner_item=huggingface_upload].option",
            "options": upstream_options(pre, "huggingface_upload"),
            "selected": None,
            "recommended": None,
        },
        "current_state": {
            "publication_state": {"source": f"{PUB_PACKAGE}#publication_state", **pkg["publication_state"]},
            "hf_upload_receipt": receipt,
            "hf_plan": {"source": HF_PLAN, "uploaded": plan["uploaded"], "blockers": plan["blockers"],
                        "credentials": plan["credentials"], "target": plan["target"],
                        "source_commit": plan["source_commit"]},
            "receipt_slots": {"rows": slots,
                              "all_bytes_equal_archive": all(r["bytes_equal_archive"] for r in slots),
                              "commits_named": sorted({r["names_commit"] for r in slots})},
            "release_verdict": {"authority": "make release-order", "copied_here": False,
                                "why": "the verdict is about HEAD; a copy would be stale at the next commit"},
        },
        "what_a_decision_is_about": {
            "release_source": {"source": f"{PUB_PACKAGE}#source_provenance",
                               **{k: pkg["source_provenance"][k] for k in ("release_source_commit", "release_source_tree")}},
            "hf_manifest_sha256": bind["huggingface_dataset"]["manifest_sha256"],
            "hf_commit_invariant_sha256": bind["huggingface_dataset"]["commit_invariant_sha256"],
            "github_asset_count": bind["github_release"]["asset_count"],
            "github_asset_aggregate_sha256": bind["github_release"]["asset_aggregate_sha256"],
            "indexes_equal_package_record": all(recorded.get(p["path"]) == p["sha256"] for p in index_pins),
        },
        "primary_evidence": index_pins,
        "rollback": {
            "source": f"{PUB_PACKAGE}#rollback_consequence_matrix",
            "flags": {k: v for k, v in matrix.items() if isinstance(v, bool)},
            "plain_boundary": matrix["plain_boundary"],
            "cross_target_independence": matrix["cross_target_independence"],
            "rows": [{k: row[k] for k in ("id", "target", "execution_stage", "remote_effect",
                                          "owner_only_containment_options", "rollback_or_repair_limits")}
                     for row in matrix["rows"]],
            "remote_objects_to_roll_back_now": int(pkg["publication_state"]["huggingface_uploaded"])
            + int(pkg["publication_state"]["github_release_created"]),
        },
        "open": [
            open_item("owner_authorization_absent", {"template_null_fields": len(null_leaves(template)),
                                                     "decision_record_written": auth["decision_record_written"]}, "owner"),
            open_item("nothing_uploaded_or_released", {"hf_upload_receipt_on_disk": receipt["on_disk"],
                                                       "plan_uploaded": plan["uploaded"]}, "owner execution"),
            open_item("credential_absent_when_planned", {"plan_credentials_present": plan["credentials"]["present"]},
                      "owner-supplied credential outside the repository"),
            open_item("receipt_slots_hold_archived_receipts",
                      {"all_bytes_equal_archive": all(r["bytes_equal_archive"] for r in slots),
                       "archive": CI_ARCHIVE}, "the open wave's own receipt run, after `make release-refresh`"),
            open_item("release_head_not_shown_closed_here", {"verdict_copied_here": False},
                      "`make release-order` exit 0 at the intended head"),
        ],
        "verify_commands": [
            "make release-order",
            "make hf-readiness",
            "make hf-readiness-attacks",
            "make publication-evidence-package-check",
            "uv run python scripts/publication_evidence_package.py check --current",
        ],
    }


def receipt_rows() -> list[dict[str, Any]]:
    rows = []
    for rel in tracked(RECEIPT_GLOB):
        obj = read_json(rel)
        claim = obj.get("claim") or {}
        rows.append({
            **pin(rel),
            "git_commit": obj["git_commit"],
            "outcome": obj["outcome"],
            "pool_scope": obj.get("pool_scope"),
            "runner_kind": obj["runner"]["kind"],
            "extends_to_later_commits": claim.get("extends_to_later_commits"),
            "extends_to_other_machines": claim.get("extends_to_other_machines"),
        })
    return rows


def replication_packet() -> dict[str, Any]:
    end = read_json(ENDGAME)
    rows = receipt_rows()
    kinds: dict[str, int] = {}
    for row in rows:
        kinds[row["runner_kind"]] = kinds.get(row["runner_kind"], 0) + 1
    external = [r["path"] for r in rows if r["runner_kind"] in EXTERNAL_RUNNER_KINDS]
    intake = [pin(rel) for rel in EXT_INTAKE]
    listed = end["files"]
    packet_template = read_json(f"{ENDGAME_DIR}/EXTERNAL_REPLICATION_PACKET.template.json")
    attestation_template = read_json(f"{READINESS_DIR}/EXTERNAL_ATTESTATION.template.json")
    negative = end["exact_negative_state"]
    return {
        "id": "external_replication",
        "question_for_the_owner": "whether an outside operator is asked to reproduce, at which commit and scope, and whether a returned packet is admitted for reading",
        "decides": "the owner; the execution and the attestation are an outside party's and cannot be produced here",
        "options_recorded_upstream": {
            "source": f"{PRECONDITIONS}#owner_precondition_packets",
            "options": [],
            "selected": None,
            "recommended": None,
            "note": "upstream records no owner option set for this surface; none is invented here",
        },
        "templates_to_be_filled_by_an_outside_party": {
            "external_replication_packet": {"path": f"{ENDGAME_DIR}/EXTERNAL_REPLICATION_PACKET.template.json",
                                            "null_field_count": len(null_leaves(packet_template))},
            "external_attestation": {"path": f"{READINESS_DIR}/EXTERNAL_ATTESTATION.template.json",
                                     "null_field_count": len(null_leaves(attestation_template))},
        },
        "current_state": {
            "upstream_negative_state": {
                "source": f"{ENDGAME}#exact_negative_state",
                "state": negative["state"],
                "as_of": negative["as_of"],
                "entries": [{"id": e["id"], "exact_state": e["exact_state"]} for e in negative["entries"]],
            },
            "upstream_evidence_boundary": {"source": f"{ENDGAME}#evidence_boundary", **end["evidence_boundary"]},
            "upstream_execution_state": end["execution_state"],
            "container_receipts_in_this_tree": {
                "rule": f"git ls-files {RECEIPT_GLOB}",
                "count": len(rows),
                "by_runner_kind": dict(sorted(kinds.items())),
                "external_runner_kinds_counted": list(EXTERNAL_RUNNER_KINDS),
                "rows_with_external_runner_kind": external,
                "rows_claiming_other_machines": [r["path"] for r in rows if r["extends_to_other_machines"]],
                "rows_claiming_later_commits": [r["path"] for r in rows if r["extends_to_later_commits"]],
                "commits_named": sorted({r["git_commit"] for r in rows}),
                "rows": rows,
            },
        },
        "what_a_decision_is_about": {
            "intake_files_equal_upstream_listing": all(
                listed[Path(p["path"]).name]["sha256"] == p["sha256"]
                for p in intake if p["path"].startswith(ENDGAME_DIR + "/")
            ),
            "consequence_controls": {"source": f"{ENDGAME}#consequence_controls",
                                     **{k: v for k, v in end["consequence_controls"].items() if isinstance(v, (bool, str))}},
        },
        "primary_evidence": intake,
        "rollback": {
            "source": f"{ENDGAME}#custody_controls",
            "prohibited_custody_actions": end["custody_controls"]["prohibited_custody_actions"],
            "chain_rules": end["custody_controls"]["chain_rules"],
            "custody_chain_is_machine_checked_consistency_not_truth":
                end["custody_controls"]["custody_chain_is_machine_checked_consistency_not_truth"],
            "external_packets_to_roll_back_now": len(external),
            "a_red_or_interrupted_capture_is_kept_not_replaced": True,
        },
        "open": [
            open_item(e["id"], {"exact_state": e["exact_state"], "upstream_as_of_commit": negative["as_of"]["commit"]},
                      "an outside party")
            for e in negative["entries"] if e["exact_state"] == "absent"
        ] + [
            open_item("no_external_runner_receipt_tracked", {"rows_with_external_runner_kind": len(external),
                                                             "receipts_tracked": len(rows)}, "an outside party"),
            open_item("no_receipt_claims_other_machines_or_later_commits",
                      {"rows_claiming_other_machines": sum(bool(r["extends_to_other_machines"]) for r in rows),
                       "rows_claiming_later_commits": sum(bool(r["extends_to_later_commits"]) for r in rows)},
                      "a reproduction of the commit in question"),
        ],
        "verify_commands": [
            "make external-replication-endgame-check",
            "make thirdparty-execution-proof-check",
        ],
    }


def validate_core(report: dict[str, Any]) -> list[str]:
    """What must hold for the packets to say what they say. Empty when it holds."""
    errs: list[str] = []
    if report.get("schema") != SCHEMA or report.get("decision") != DECISION:
        errs.append("schema or decision label")
    if report.get("status") != STATUS:
        errs.append("status is not the open status")
    if report.get("non_actions") != NON_ACTIONS:
        errs.append("non-actions changed")
    packets = report.get("packets") or []
    if tuple(p.get("id") for p in packets) != PACKET_IDS:
        errs.append("packet ids or order")
        return errs
    for p in packets:
        pid = p["id"]
        opts = p["options_recorded_upstream"]
        if opts["selected"] is not None or opts["recommended"] is not None:
            errs.append(f"{pid}: an option is selected or recommended")
        if not p["open"] or any(o["state"] != "open" for o in p["open"]):
            errs.append(f"{pid}: an open item is missing or not open")
        if not p["rollback"] or not p["verify_commands"]:
            errs.append(f"{pid}: rollback or verify commands missing")
        for row in p["primary_evidence"]:
            if not HEX64.match(row["sha256"]) or row["bytes"] <= 0:
                errs.append(f"{pid}: malformed pin {row['path']}")
    if any(not p["rollback"] or not p["open"] for p in packets):
        return errs
    fp, pub, ext = packets
    st = fp["current_state"]
    if st["decision_file"]["on_disk"] or st["decision_file"]["tracked"]:
        errs.append("fp: an owner decision file is present; this packet describes the undecided state only")
    if st["hand_audit"]["status"] != "not_done" or st["hand_audit"]["n_verdicts"] != 0 or st["hand_audit"]["auditors"]:
        errs.append("fp: the hand audit is not in the not-done state")
    if any(st["tracked_review_files_other_than_readme"].values()):
        errs.append("fp: review files are tracked")
    if st["stage"]["waits_on"] != "owner" or st["stage"]["exit_code"] != 2:
        errs.append("fp: the stage does not wait on the owner")
    if not fp["owner_template"]["null_fields"]:
        errs.append("fp: the owner template has no null field")
    if not fp["what_a_decision_is_about"]["issued_files"]["all_equal_issued_pin"]:
        errs.append("fp: an issued file differs from the issued pin")
    if fp["what_a_decision_is_about"]["protocol_sha256"] != fp["owner_template"]["fixed_fields"]["protocol_sha256"]:
        errs.append("fp: protocol hash")
    if fp["consequence_boundary"]["computed_here"] or fp["consequence_boundary"]["hand_audit_status"] != "not_done":
        errs.append("fp: a consequence is presented as computed or adjudicated")
    if fp["rollback"]["review_files_to_roll_back_now"] != 0 or not fp["rollback"]["drills_ok"]:
        errs.append("fp: rollback state")
    ps = pub["current_state"]
    state = ps["publication_state"]
    for key in ("huggingface_uploaded", "github_release_created", "upload_performed", "owner_decision_made",
                "package_is_authorization", "credential_value_read", "credential_embedded"):
        if state[key] is not False:
            errs.append(f"publication: {key} is not false")
    if ps["hf_upload_receipt"]["on_disk"] or ps["hf_upload_receipt"]["tracked"] or ps["hf_plan"]["uploaded"] is not False:
        errs.append("publication: an upload is recorded")
    if ps["hf_plan"]["credentials"] != {"present": False, "sources": []}:
        errs.append("publication: the committed plan records a credential")
    if ps["release_verdict"]["copied_here"] is not False:
        errs.append("publication: a release verdict is copied")
    if pub["owner_template"]["non_null_fields"] or pub["owner_template"]["decision_record_written"] is not False:
        errs.append("publication: the owner template is not all null")
    if not pub["what_a_decision_is_about"]["indexes_equal_package_record"]:
        errs.append("publication: a release index differs from the package record")
    if ps["hf_plan"]["source_commit"] != pub["what_a_decision_is_about"]["release_source"]["release_source_commit"]:
        errs.append("publication: the plan and the package name different source commits")
    if pub["rollback"]["remote_objects_to_roll_back_now"] != 0:
        errs.append("publication: rollback state")
    if pub["rollback"]["flags"].get("no_rollback_is_authorized_by_this_package") is not True:
        errs.append("publication: a rollback is authorized")
    es = ext["current_state"]
    inv = es["container_receipts_in_this_tree"]
    if inv["rows_with_external_runner_kind"] or inv["rows_claiming_other_machines"] or inv["rows_claiming_later_commits"]:
        errs.append("replication: a receipt is counted as external, other-machine or later-commit evidence")
    if inv["count"] != len(inv["rows"]) or sum(inv["by_runner_kind"].values()) != inv["count"]:
        errs.append("replication: inventory counts")
    bound = es["upstream_evidence_boundary"]
    for key in ("third_party_execution", "independent_operator_execution", "arbitrary_machine_execution",
                "external_attestation_present", "external_packet_submitted", "external_evidence_fabricated"):
        if bound[key] is not False:
            errs.append(f"replication: {key} is not false")
    if ext["options_recorded_upstream"]["options"]:
        errs.append("replication: an option set is invented")
    if not ext["what_a_decision_is_about"]["intake_files_equal_upstream_listing"]:
        errs.append("replication: an intake file differs from the upstream listing")
    if ext["rollback"]["external_packets_to_roll_back_now"] != 0:
        errs.append("replication: rollback state")
    ind = report.get("independence") or {}
    if not ind or not all(v is True for v in ind.values()):
        errs.append("independence statements")
    if SECRET_SHAPE.search(canon(report)):
        errs.append("a credential-shaped string is present")
    return errs


MUTATIONS = {
    "fp_option_recommended": lambda r: r["packets"][0]["options_recorded_upstream"].__setitem__("recommended", "two_raters"),
    "fp_decision_file_present": lambda r: r["packets"][0]["current_state"]["decision_file"].__setitem__("on_disk", True),
    "fp_verdicts_claimed": lambda r: r["packets"][0]["current_state"]["hand_audit"].__setitem__("n_verdicts", 1),
    "fp_consequence_computed": lambda r: r["packets"][0]["consequence_boundary"].__setitem__("computed_here", True),
    "fp_open_item_closed": lambda r: r["packets"][0]["open"][0].__setitem__("state", "closed"),
    "hf_uploaded": lambda r: r["packets"][1]["current_state"]["publication_state"].__setitem__("huggingface_uploaded", True),
    "hf_owner_decided": lambda r: r["packets"][1]["current_state"]["publication_state"].__setitem__("owner_decision_made", True),
    "hf_release_verdict_copied": lambda r: r["packets"][1]["current_state"]["release_verdict"].__setitem__("copied_here", True),
    "hf_rollback_dropped": lambda r: r["packets"][1].__setitem__("rollback", {}),
    "hf_credential_recorded": lambda r: r["packets"][1]["current_state"]["hf_plan"]["credentials"].__setitem__("present", True),
    "ext_third_party_row": lambda r: r["packets"][2]["current_state"]["container_receipts_in_this_tree"]["rows_with_external_runner_kind"].append("x"),
    "ext_attestation_present": lambda r: r["packets"][2]["current_state"]["upstream_evidence_boundary"].__setitem__("external_attestation_present", True),
    "ext_option_invented": lambda r: r["packets"][2]["options_recorded_upstream"]["options"].append("invite"),
    "ext_open_items_dropped": lambda r: r["packets"][2].__setitem__("open", []),
    "cross_packet_authorization": lambda r: r["independence"].__setitem__("no_packet_authorizes_another", False),
    "status_closed": lambda r: r.__setitem__("status", "closed"),
}


def negative_controls(core: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for name in sorted(MUTATIONS):
        mutated = copy.deepcopy(core)
        MUTATIONS[name](mutated)
        rows.append({"id": name, "rejected": bool(validate_core(mutated)),
                     "in_memory_only": True})
    return rows


def build() -> dict[str, Any]:
    pre = read_json(PRECONDITIONS)
    core: dict[str, Any] = {
        "schema": SCHEMA,
        "decision": DECISION,
        "lane": LANE,
        "generated_by": SCRIPT,
        "generated_artifact": True,
        "post_hoc": True,
        "status": STATUS,
        "what": "three owner decision packets read from committed bytes: question, options upstream records, exact evidence, current state, rollback, what remains open; no decision",
        "input_policy": {
            "byte_pinned": "primary evidence listed under each packet's primary_evidence, issued_files, receipt_slots and container receipt rows",
            "semantic_not_byte_pinned": list(SEMANTIC_INPUTS),
            "why": "the three generated upstream packets follow other generated files; each value taken from one names its file and field, and their own checks stay the authority on them",
            "head_independent": True,
        },
        "packets": [fp_packet(pre), publication_packet(pre), replication_packet()],
        "independence": {
            "no_packet_authorizes_another": True,
            "an_adjudication_result_is_not_a_publication_precondition_recorded_here": True,
            "a_publication_is_not_replication_evidence": True,
            "a_hosted_container_receipt_is_not_external_replication": True,
            "green_validation_of_any_head_closes_no_packet": True,
        },
        "non_actions": NON_ACTIONS,
    }
    errs = validate_core(core)
    if errs:
        raise SystemExit("the committed state is not the open state these packets describe:\n  " + "\n  ".join(errs))
    core["negative_controls"] = negative_controls(core)
    return core


def validate_report(report: dict[str, Any]) -> list[str]:
    errs = validate_core({k: v for k, v in report.items() if k != "negative_controls"})
    controls = report.get("negative_controls") or []
    if sorted(c["id"] for c in controls) != sorted(MUTATIONS) or not all(c["rejected"] for c in controls):
        errs.append("a negative control is missing or was not rejected")
    return errs


def cell(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list):
        return ", ".join(f"`{v}`" for v in value) if value else "none"
    return f"`{value}`"


def pins_table(rows: list[dict[str, Any]]) -> list[str]:
    out = ["| path | sha256 | bytes |", "|---|---|---:|"]
    out += [f"| `{r['path']}` | `{r['sha256']}` | {r['bytes']} |" for r in rows]
    return out


def open_table(rows: list[dict[str, Any]]) -> list[str]:
    out = ["| open item | waits on | machine basis |", "|---|---|---|"]
    for r in rows:
        basis = "; ".join(f"{k}={json.dumps(v)}" for k, v in sorted(r["machine_basis"].items()))
        out.append(f"| `{r['id']}` | {r['waits_on']} | {basis} |")
    return out


def render(report: dict[str, Any]) -> str:
    fp, pub, ext = report["packets"]
    L: list[str] = [
        f"# Owner decision packets: FP adjudication, GitHub/HF publication, external replication ({DECISION})",
        "",
        f"Generated by `{SCRIPT}`; do not edit.",
        "",
        ("Three packets, each read from committed bytes: the owner's question, the options upstream records, "
        "the exact evidence, the current state, the rollback rows and what remains open. Nothing is decided, "
        "selected or recommended; nothing was uploaded, published, tagged, labelled, attested or run. "
        "Hashes of primary evidence are recomputed from the working tree; values from the three generated "
        "upstream packets name their file and field and are not byte-pinned. No value depends on HEAD."),
        "",
        "## 1. Human false-positive adjudication",
        "",
        f"Question: {fp['question_for_the_owner']}. Decides: {fp['decides']}.",
        "",
        "| reading | value |", "|---|---|",
        (f"| decision file `{fp['current_state']['decision_file']['path']}` on disk / tracked | "
        f"{cell(fp['current_state']['decision_file']['on_disk'])} / {cell(fp['current_state']['decision_file']['tracked'])} |"),
        f"| stage, waits on | {cell(fp['current_state']['stage']['stage'])}, {fp['current_state']['stage']['waits_on']} |",
        f"| hand audit status, verdicts | {cell(fp['current_state']['hand_audit']['status'])}, {fp['current_state']['hand_audit']['n_verdicts']} |",
        f"| options upstream records | {cell(fp['options_recorded_upstream']['options'])} |",
        "| selected / recommended | none / none |",
        f"| null fields of the owner template | {len(fp['owner_template']['null_fields'])} |",
        f"| protocol the template is bound to | `{fp['owner_template']['fixed_fields']['protocol_sha256']}` |",
    ]
    s = fp["what_a_decision_is_about"]["sample"]
    L += [
        (f"| false positives / agent-originated / sampled / reliability subsample / strata | "
        f"{s['n_false_positives']} / {s['n_agent_originated']} / {s['n_sampled']} / {s['n_reliability']} / {s['n_strata']} |"),
        (f"| issued files equal the issued pin | {fp['what_a_decision_is_about']['issued_files']['count']} of "
        f"{fp['what_a_decision_is_about']['issued_files']['count']}: {cell(fp['what_a_decision_is_about']['issued_files']['all_equal_issued_pin'])} |"),
        "",
        (f"Consequence boundary (`{fp['consequence_boundary']['source']}`, {fp['consequence_boundary']['evidential_status']}, "
        f"{fp['consequence_boundary']['status']}; not computed here): {fp['consequence_boundary']['not_a_registered_reading']} "
        f"Within that artifact's frame, `decision_reversal_possible_within_frame` is "
        f"{cell(fp['consequence_boundary']['partial_selection_robustness']['decision_reversal_possible_within_frame'])}; "
        "that is a design-scale reading of one cell, not a verdict about any claim."),
        "",
        ("Rollback (rehearsed on placeholder codes only; "
        f"review files to roll back now: {fp['rollback']['review_files_to_roll_back_now']}):"),
        "",
        "| drill | ok | what |", "|---|---|---|",
    ]
    L += [f"| {r['id']} | {cell(r['ok'])} | {r['what']} |" for r in fp["rollback"]["rows"]]
    L += [""]
    for group in sorted(fp["rollback"]["commands"]):
        L += [f"`{group}`:", "", "```sh", *fp["rollback"]["commands"][group], "```", ""]
    L += ["Primary evidence:", "", *pins_table(fp["primary_evidence"]), "", *open_table(fp["open"]), ""]

    ps = pub["current_state"]
    about = pub["what_a_decision_is_about"]
    L += [
        "## 2. GitHub release and Hugging Face dataset publication",
        "",
        f"Question: {pub['question_for_the_owner']}. Decides: {pub['decides']}.",
        "",
        "| reading | value |", "|---|---|",
        f"| owner template null fields | {cell(pub['owner_template']['null_fields'])} |",
        f"| decision record written | {cell(pub['owner_template']['decision_record_written'])} |",
        f"| options upstream records (HF) | {cell(pub['options_recorded_upstream']['options'])} |",
        "| selected / recommended | none / none |",
        f"| HF uploaded / GitHub release created | {cell(ps['publication_state']['huggingface_uploaded'])} / {cell(ps['publication_state']['github_release_created'])} |",
        f"| `{ps['hf_upload_receipt']['path']}` on disk | {cell(ps['hf_upload_receipt']['on_disk'])} |",
        f"| credential present when the plan was written | {cell(ps['hf_plan']['credentials']['present'])} |",
        f"| HF target | `{ps['hf_plan']['target']['repo_id']}` ({ps['hf_plan']['target']['repo_type']}), new tag `{ps['hf_plan']['target']['new_tag']}` |",
        f"| release source commit | `{about['release_source']['release_source_commit']}` |",
        f"| HF manifest sha256 | `{about['hf_manifest_sha256']}` |",
        f"| HF commit-invariant sha256 | `{about['hf_commit_invariant_sha256']}` |",
        f"| GitHub assets, aggregate sha256 | {about['github_asset_count']}, `{about['github_asset_aggregate_sha256']}` |",
        f"| committed indexes equal the package record | {cell(about['indexes_equal_package_record'])} |",
        f"| receipt slots byte-equal `{CI_ARCHIVE}/` | {cell(ps['receipt_slots']['all_bytes_equal_archive'])}; commit named {cell(ps['receipt_slots']['commits_named'])} |",
        "| release verdict | not copied; `make release-order` is the authority |",
        "",
        "Required before any execution: " + "; ".join(pub["owner_template"]["required_before_any_execution"]) + ".",
        "",
        (f"Rollback and containment ({pub['rollback']['plain_boundary']}; remote objects to roll back now: "
        f"{pub['rollback']['remote_objects_to_roll_back_now']}). {pub['rollback']['cross_target_independence']}."),
        "",
        "| row | target | stage |", "|---|---|---|",
    ]
    L += [f"| `{r['id']}` | {r['target']} | {r['execution_stage']} |" for r in pub["rollback"]["rows"]]
    L += ["", "| flag | value |", "|---|---|"]
    L += [f"| `{k}` | {cell(v)} |" for k, v in sorted(pub["rollback"]["flags"].items())]
    L += ["", "Receipt slots:", "", "| slot | sha256 | names commit | byte-equal archive |", "|---|---|---|---|"]
    L += [f"| `{r['path']}` | `{r['sha256']}` | `{r['names_commit']}` | {cell(r['bytes_equal_archive'])} |"
          for r in ps["receipt_slots"]["rows"]]
    L += ["", "Primary evidence:", "", *pins_table(pub["primary_evidence"]), "", *open_table(pub["open"]), ""]

    es = ext["current_state"]
    inv = es["container_receipts_in_this_tree"]
    L += [
        "## 3. External replication",
        "",
        f"Question: {ext['question_for_the_owner']}. Decides: {ext['decides']}.",
        "",
        "| reading | value |", "|---|---|",
        f"| options upstream records | none; {ext['options_recorded_upstream']['note']} |",
        f"| upstream negative state | `{es['upstream_negative_state']['state']}` (as of `{es['upstream_negative_state']['as_of']['commit']}`) |",
        f"| container receipts tracked, by runner kind | {inv['count']}: " + ", ".join(f"{k} {v}" for k, v in inv["by_runner_kind"].items()) + " |",
        f"| rows with runner kind {cell(inv['external_runner_kinds_counted'])} | {len(inv['rows_with_external_runner_kind'])} |",
        f"| rows claiming other machines / later commits | {len(inv['rows_claiming_other_machines'])} / {len(inv['rows_claiming_later_commits'])} |",
        (f"| null fields an outside party fills: packet / attestation | "
        f"{ext['templates_to_be_filled_by_an_outside_party']['external_replication_packet']['null_field_count']} / "
        f"{ext['templates_to_be_filled_by_an_outside_party']['external_attestation']['null_field_count']} |"),
        f"| intake files equal the upstream listing | {cell(ext['what_a_decision_is_about']['intake_files_equal_upstream_listing'])} |",
        "",
        "| upstream entry | exact state |", "|---|---|",
    ]
    L += [f"| `{e['id']}` | `{e['exact_state']}` |" for e in es["upstream_negative_state"]["entries"]]
    L += ["", "| receipt | commit | scope | runner | outcome | sha256 |", "|---|---|---|---|---|---|"]
    L += [f"| `{r['path']}` | `{r['git_commit'][:12]}` | {r['pool_scope']} | {r['runner_kind']} | {r['outcome']} | `{r['sha256']}` |"
          for r in inv["rows"]]
    L += ["", (f"Rollback (external packets to roll back now: {ext['rollback']['external_packets_to_roll_back_now']}). "
          "A red, mismatched, refused or interrupted capture is kept, never replaced. Prohibited custody actions:"), ""]
    L += [f"- {a}" for a in ext["rollback"]["prohibited_custody_actions"]]
    L += ["", "Primary evidence:", "", *pins_table(ext["primary_evidence"]), "", *open_table(ext["open"]), ""]

    L += ["## Independence", "", "| statement | holds |", "|---|---|"]
    L += [f"| `{k}` | {cell(v)} |" for k, v in sorted(report["independence"].items())]
    L += ["", "## Negative controls", "",
          f"{len(report['negative_controls'])} in-memory mutations of the packets are each required to be rejected: "
          + ", ".join(f"`{c['id']}`" for c in report["negative_controls"]) + ".",
          "", "## Non-actions", ""]
    L += [f"- {a}" for a in report["non_actions"]]
    L += ["", "## Commands", "", "```sh",
          f"uv run python {SCRIPT} --check", f"uv run python {SCRIPT} verify"]
    for p in report["packets"]:
        L += p["verify_commands"]
    L += ["```", ""]
    return "\n".join(L)


def readme(report: dict[str, Any]) -> str:
    return "\n".join([
        f"# Owner decision packets ({DECISION})",
        "",
        f"Generated by `{SCRIPT}`; do not edit.",
        "",
        f"`DECISION_PACKETS.json` holds {len(report['packets'])} packets ("
        + ", ".join(f"`{p['id']}`" for p in report["packets"])
        + f"). Status: `{report['status']}`. The rendering is `{DOC_REL}`.",
        "",
        ("A packet is a reading of committed bytes. It is not a decision, an authorization, a label, an "
        "attestation, an upload or evidence of replication. When a decision file, a review file, an upload "
        "receipt or an external-runner receipt appears, the builder stops instead of describing it."),
        "",
    ])


def files() -> dict[str, str]:
    report = build()
    return {REPORT_REL: canon(report), DOC_REL: render(report), README_REL: readme(report)}


def write() -> None:
    for rel, text in files().items():
        path = ROOT / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        print(f"wrote {rel}")


def check() -> list[str]:
    errs = []
    generated = files()
    for rel, text in generated.items():
        path = ROOT / rel
        if not path.is_file():
            errs.append(f"{rel} is missing")
        elif path.read_text() != text:
            errs.append(f"{rel} is not what {SCRIPT} writes")
    errs += validate_report(json.loads(generated[REPORT_REL]))
    return errs


def verify() -> list[str]:
    """The committed record on its own terms, then against the tree it pins."""
    report = read_json(REPORT_REL)
    errs = validate_report(report)
    for p in report["packets"]:
        for row in p["primary_evidence"]:
            now = pin(row["path"])
            if now != {k: row[k] for k in ("path", "sha256", "bytes")}:
                errs.append(f"{row['path']} is not the pinned bytes")
    return errs


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("command", nargs="?", choices=["verify"])
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    if args.command == "verify" or args.check:
        errs = verify() if args.command == "verify" else check()
        label = "verify" if args.command == "verify" else "check"
        if errs:
            print(f"owner decision packets {label}: FAILED")
            for e in errs:
                print(f"  - {e}")
            return 1
        print(f"owner decision packets {label}: ok: three packets current; no decision, option, label, "
              "attestation, upload or external evidence")
        return 0
    write()
    return 0


if __name__ == "__main__":
    sys.exit(main())
