#!/usr/bin/env python3
"""Human-packet custody and operational controls for blind FP adjudication.

POST HOC (docs/DECISIONS.md D323). Nobody has judged anything and this script judges
nothing. It does not edit the D116 protocol, the D276 packet builder, the D299 contract,
the D309 workflow, any frozen file or any sealed input. It deepens those layers where the
verifier still found the human item open:

* a machine-readable custody-event contract for issuing, acknowledging, returning,
  revoking and retiring rater/adjudicator packets. Events carry role, hashes, channel
  class and date only: no person's name, raw identifier, verdict, origin guess,
  adjudication answer or owner decision;
* a non-writing packet-tree scanner. It checks role-specific path boundaries before a
  coordinator uses the semantic verifier of D116/D276, and refuses key/truth/review files
  in a handoff tree without opening item content;
* rehearsal controls in temporary scratch: valid and invalid custody chains, cross-role
  contamination, forbidden-file insertion and out-of-order custody events;
* consequence-cascade controls which make refresh obligations monotonic and explicit for
  owner/rater/review-file appearances while keeping registered science, prose and human
  facts outside every automatic write; and
* an owner/coordinator human-packet operations card with exact commands, stop conditions
  and non-actions.

    uv run python scripts/fp_adjudication_humanpacket_ops.py             # write artifacts
    uv run python scripts/fp_adjudication_humanpacket_ops.py --check     # byte check
    uv run python scripts/fp_adjudication_humanpacket_ops.py verify      # read-only audit
    uv run python scripts/fp_adjudication_humanpacket_ops.py validate-custody-event \
        --event <event-or-chain.json>
    uv run python scripts/fp_adjudication_humanpacket_ops.py scan-packet-tree \
        --role <first|second|adjudicator> --root <dir>
    uv run python scripts/fp_adjudication_humanpacket_ops.py export-packet --out <new-dir>

The scratch fixture labels are aliases only and are hashed before use. Generated artifacts
retain counts, hashes, refusal codes, stage names and control outcomes only. No label,
adjudication, owner decision or review file is created.
"""
from __future__ import annotations

import argparse
import csv
import datetime as _datetime
import hashlib
import importlib.util
import json
import re
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/fp_adjudication_humanpacket_ops.py"
SCHEMA = "malha-w24-fp-adjudication-humanpacket-ops-1"
DECISION = "D323"
OUT_DIR = "results/v24_fp_adjudication_humanpacket_ops"
CUSTODY_JSON = f"{OUT_DIR}/PACKET_CUSTODY_CONTRACT.json"
CUSTODY_MD = f"{OUT_DIR}/PACKET_CUSTODY_CONTRACT.md"
ACCESS_JSON = f"{OUT_DIR}/PACKET_ACCESS_MATRIX.json"
ACCESS_MD = f"{OUT_DIR}/PACKET_ACCESS_MATRIX.md"
REHEARSAL_JSON = f"{OUT_DIR}/REHEARSAL_CONTROLS.json"
REHEARSAL_MD = f"{OUT_DIR}/REHEARSAL_CONTROLS.md"
CASCADE_JSON = f"{OUT_DIR}/CASCADE_CONTROLS.json"
CASCADE_MD = f"{OUT_DIR}/CASCADE_CONTROLS.md"
RUNBOOK_JSON = f"{OUT_DIR}/HUMAN_PACKET_RUNBOOK.json"
RUNBOOK_MD = f"{OUT_DIR}/HUMAN_PACKET_RUNBOOK.md"
RUNBOOK_SH = f"{OUT_DIR}/HUMAN_PACKET_CHECKS.sh"
README = f"{OUT_DIR}/README.md"

HEX64 = re.compile(r"[0-9a-f]{64}\Z")
DATE = re.compile(r"20[0-9]{2}-[01][0-9]-[0-3][0-9]\Z")
ROLES = ("first", "second", "adjudicator")
EVENT_TYPES = ("issue", "acknowledge", "return", "revoke", "retire")
EVENT_KEYS = {
    "schema", "kind", "custody_event_type", "packet_role", "packet_digest",
    "recipient_alias_sha256", "coordinator_alias_sha256", "occurred_on",
    "handoff_channel_class", "record_contains_no_labels", "notes_sha256",
    "prior_event_sha256",
}
REQUIRED_EVENT_KEYS = EVENT_KEYS - {"notes_sha256", "prior_event_sha256"}
CHANNEL_CLASSES = ("in_person_sealed", "encrypted_owner_channel", "read_only_workspace", "return_sealed")
FORBIDDEN_EVENT_KEY_PARTS = (
    "name", "email", "phone", "person", "label", "verdict", "origin", "answer",
    "owner_decision", "adjudication_answer", "world_id", "fp_id", "item",
)
UNIVERSAL_FORBIDDEN_BASENAMES = {
    "key.csv", "fp_population.jsonl", "defects.json", "world.json", "OWNER_DECISION.json",
    "OWNER_DECISION.template.json",
}
RATER_FORBIDDEN_BASENAMES = {
    "adjudication_sheet.csv", "adjudication.key.json", "adjudication.trail.json",
}
ADJUDICATOR_FORBIDDEN_PARTS = {"verdicts", "blinding", "reconciliation"}
RATER_FORBIDDEN_PARTS = {"reconciliation", "truth"}
SCIENTIFIC_NEVER_AUTOMATIC = [
    "registered H5, any registered input or any registered point/interval",
    "README, paper prose, release wording or a publication artifact",
    "an independent label, origin guess, adjudication answer or owner decision",
    "the primacy of independent labels over reconciliation or adjudication",
]
TRIGGER_GROUPS = {
    "owner_decision_present": "owner",
    "first_rater_fileset": "rater_return",
    "second_rater_fileset": "rater_return",
    "reconciliation_lock": "lock",
    "reconciliation_worksheet": "worksheet",
    "adjudication_issue_set": "adjudication_issue",
    "adjudication_returned_csv_supplied": "adjudication_return",
    "adjudication_filled_in_place": "adjudication_return",
    "withdrawal_record": "adjudication_return",
    "ordinary_revert_record": "adjudication_return",
    "late_takeback_record": "adjudication_return",
    "reconciliation_report": "worksheet",
    "closure_record": "closure",
    "review_trail_anchor": "seal",
    "adjudication_anchor": "seal",
    "hand_audit_estimate_recorded": "estimate",
}
GROUP_ORDER = ("owner", "rater_return", "lock", "worksheet", "adjudication_issue",
               "adjudication_return", "closure", "seal", "estimate")
FIXTURE_ALIASES = {
    "first": "w24-fixture-first-rater",
    "second": "w24-fixture-second-rater",
    "adjudicator": "w24-fixture-adjudicator",
    "coordinator": "w24-fixture-coordinator",
}


def _load(name: str):
    key = f"_malha_humanpacket_ops_{name}"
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


def _sha_text(text: str) -> str:
    return _sha_bytes(text.encode())


def _source(path: str | Path, role: str) -> dict:
    p = REPO / path
    return {"path": str(path), "role": role, "present": p.is_file(),
            "sha256": _sha_file(p), "bytes": p.stat().st_size if p.is_file() else None}


def _canon(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def boundary() -> dict:
    return _load("fp_adjudication_protocol_contract").human_file_boundary()


# ---------------------------------------------------------------------------
# Custody-event validation: machine shape only, never authorship or judgment truth.
# ---------------------------------------------------------------------------
def validate_custody_event(event: dict) -> dict:
    problems: list[dict] = []

    def bad(code: str, what: str) -> None:
        problems.append({"code": code, "what": what})

    if not isinstance(event, dict):
        bad("C01", "the event is not a JSON object")
    else:
        for key in sorted(event):
            lowered = key.lower()
            if key not in EVENT_KEYS and any(part in lowered for part in FORBIDDEN_EVENT_KEY_PARTS):
                bad("C02", f"key `{key}` may carry a person, item or judgment fact and is outside the contract")
        missing = sorted(REQUIRED_EVENT_KEYS - set(event))
        extra = sorted(set(event) - EVENT_KEYS)
        if missing:
            bad("C03", "required key(s) absent: " + ", ".join(missing))
        if extra:
            bad("C04", "key(s) outside the contract: " + ", ".join(extra))
        if event.get("schema") != SCHEMA:
            bad("C05", "schema is not this human-packet custody schema")
        if event.get("kind") != "packet_custody_event":
            bad("C06", "kind is not packet_custody_event")
        if event.get("custody_event_type") not in EVENT_TYPES:
            bad("C07", "custody event type is not issue/acknowledge/return/revoke/retire")
        if event.get("packet_role") not in ROLES:
            bad("C08", "packet role is not first, second or adjudicator")
        for key in ("packet_digest", "recipient_alias_sha256", "coordinator_alias_sha256"):
            if not isinstance(event.get(key), str) or not HEX64.fullmatch(event.get(key, "")):
                bad("C09", f"{key} is not one lowercase SHA-256 hex digest")
        for key in ("notes_sha256", "prior_event_sha256"):
            if key in event and (not isinstance(event.get(key), str)
                                 or not HEX64.fullmatch(event.get(key, ""))):
                bad("C10", f"{key} is present but is not one lowercase SHA-256 hex digest")
        occurred = event.get("occurred_on")
        date_ok = bool(isinstance(occurred, str) and DATE.fullmatch(occurred))
        if date_ok:
            try:
                _datetime.date.fromisoformat(occurred)
            except ValueError:
                date_ok = False
        if not date_ok:
            bad("C11", "occurred_on is not an ISO calendar date")
        if event.get("handoff_channel_class") not in CHANNEL_CLASSES:
            bad("C12", "handoff channel is not one of the declared channel classes")
        if event.get("record_contains_no_labels") is not True:
            bad("C13", "the custody record itself must affirmatively contain no labels or answers")
        if event.get("custody_event_type") == "issue" and event.get("prior_event_sha256"):
            bad("C14", "an issue event starts a packet chain and cannot cite a prior event")
        if event.get("custody_event_type") != "issue" and not event.get("prior_event_sha256"):
            bad("C15", "a non-issue custody event must cite the prior event hash")
    digest = _sha_bytes(_canon(event)) if isinstance(event, dict) else None
    return {
        "schema": SCHEMA, "kind": "packet_custody_event_validation", "decision": DECISION,
        "generated_by": SCRIPT, "status": "post_hoc", "event_sha256": digest,
        "ok": not problems, "exit_code": 0 if not problems else 1, "problems": problems,
        "writes": [],
        "evidential_status": "machine custody-shape validation only; it proves neither authorship nor what a person read",
    }


def custody_chain_problems(events: list[dict]) -> list[dict]:
    problems: list[dict] = []
    reports = [validate_custody_event(e) for e in events]
    for n, rep in enumerate(reports):
        if not rep["ok"]:
            problems.append({"code": "H01", "what": f"event {n + 1} is not valid"})
    if not events:
        problems.append({"code": "H02", "what": "the chain is empty"})
        return problems
    types = [e.get("custody_event_type") if isinstance(e, dict) else None for e in events]
    positions = {x: n for n, x in enumerate(types)}
    if types[0] != "issue":
        problems.append({"code": "H03", "what": "the first event is not issue"})
    for earlier, later in (("issue", "acknowledge"), ("acknowledge", "return"),
                           ("return", "retire")):
        if earlier in positions and later in positions and positions[earlier] > positions[later]:
            problems.append({"code": "H04", "what": f"{earlier} occurs after {later}"})
    if "revoke" in positions and any(t in positions and positions[t] > positions["revoke"]
                                     for t in ("acknowledge", "return")):
        problems.append({"code": "H05", "what": "a post-revoke acknowledgment or return appears in the same chain"})
    digests = {e.get("packet_digest") if isinstance(e, dict) else None for e in events}
    roles = {e.get("packet_role") if isinstance(e, dict) else None for e in events}
    if len(digests) != 1 or len(roles) != 1:
        problems.append({"code": "H06", "what": "one custody chain cannot mix packet digests or roles"})
    if len(set(types)) != len(types):
        problems.append({"code": "H08", "what": "one custody chain cannot repeat an event type"})
    if "retire" in positions and positions["retire"] != len(events) - 1:
        problems.append({"code": "H09", "what": "retirement is terminal; no custody event may follow it"})
    recipients = {e.get("recipient_alias_sha256") if isinstance(e, dict) else None for e in events}
    coordinators = {e.get("coordinator_alias_sha256") if isinstance(e, dict) else None for e in events}
    if len(recipients) != 1 or len(coordinators) != 1:
        problems.append({"code": "H10", "what": "one custody chain cannot mix recipient or coordinator aliases"})
    for n in range(1, len(events)):
        prior = _sha_bytes(_canon(events[n - 1]))
        if not isinstance(events[n], dict) or events[n].get("prior_event_sha256") != prior:
            problems.append({"code": "H07", "what": f"event {n + 1} does not hash-chain to event {n}"})
    return problems


def validate_custody_chain(events: list[dict]) -> dict:
    problems = custody_chain_problems(events)
    return {"schema": SCHEMA, "kind": "packet_custody_chain_validation", "decision": DECISION,
            "generated_by": SCRIPT, "status": "post_hoc", "n_events": len(events),
            "ok": not problems, "exit_code": 0 if not problems else 1,
            "problems": problems, "writes": [],
            "evidential_status": "ordering and hash-chain control only; no human act or label is judged"}


def custody_contract() -> dict:
    return {
        "schema": SCHEMA, "kind": "packet_custody_contract", "decision": DECISION,
        "generated_by": SCRIPT, "status": "post_hoc",
        "evidential_status": "operational custody contract; no custody event exists for the real review",
        "event_schema": {
            "required_keys": sorted(REQUIRED_EVENT_KEYS), "optional_keys": ["notes_sha256", "prior_event_sha256"],
            "event_types": list(EVENT_TYPES), "packet_roles": list(ROLES),
            "channel_classes": list(CHANNEL_CLASSES),
            "digest_fields": ["packet_digest", "recipient_alias_sha256", "coordinator_alias_sha256"],
        },
        "commands": {
            "validate_event": (f"uv run python {SCRIPT} validate-custody-event --event <event-or-chain.json>"),
        },
        "chain_rules": [
            "issue starts the chain; acknowledge, return and retire cite the exact prior event hash",
            "one chain has one packet role and one packet digest",
            "revocation terminates lawful use; later acknowledgment or return is invalid",
            "retirement is terminal and no custody event may follow it",
            "one chain cannot repeat an event type or mix recipient/coordinator aliases",
            "a custody record carries aliases as hashes and never a label, answer or owner decision",
        ],
        "limits": [
            "a hash-chain proves tamper-evident ordering of records, not who physically held a packet",
            "the coordinator must still run the semantic packet verifier and the return validator",
            "no event is written by this program for the real review",
        ],
    }


# ---------------------------------------------------------------------------
# Packet access matrix and path scanner.
# ---------------------------------------------------------------------------
def access_matrix() -> dict:
    common_forbidden = sorted(UNIVERSAL_FORBIDDEN_BASENAMES)
    return {
        "schema": SCHEMA, "kind": "human_packet_access_matrix", "decision": DECISION,
        "generated_by": SCRIPT, "status": "post_hoc",
        "evidential_status": "operational access contract over packet paths; it is not a semantic packet verification",
        "roles": {
            "first": {
                "may_receive": ["first-rater blind packet", "blank primary response form", "own attestation/session/origin forms"],
                "must_not_receive": common_forbidden + sorted(RATER_FORBIDDEN_BASENAMES) +
                                   ["the second rater packet", "any other rater sheet", "post-lock adjudication material"],
                "semantic_verifier": "uv run python scripts/fp_protocol.py packet-verify --role first --packet <dir>",
            },
            "second": {
                "may_receive": ["second-rater blind packet", "blank reliability response form", "own attestation/session/origin forms"],
                "must_not_receive": common_forbidden + sorted(RATER_FORBIDDEN_BASENAMES) +
                                   ["the first rater packet", "any other rater sheet", "post-lock adjudication material"],
                "semantic_verifier": "uv run python scripts/fp_protocol.py packet-verify --role second --packet <dir>",
            },
            "adjudicator": {
                "may_receive": ["blank blind adjudication sheet", "adjudicator item pages and scan images", "disagreement notes after the lock"],
                "must_not_receive": common_forbidden + ["independent verdict CSVs", "origin guesses", "reconciliation lock/key/trail files",
                                                         "closure or reveal output", "owner-decision file"],
                "semantic_verifier": "uv run python scripts/fp_adjudication_execution_packet.py packet-verify --packet <dir>",
            },
        },
        "scan_command": f"uv run python {SCRIPT} scan-packet-tree --role <role> --root <dir>",
        "scan_is_before_not_instead_of_semantic_verification": True,
    }


def scan_packet_tree(root: Path, role: str) -> dict:
    problems: list[dict] = []

    def bad(code: str, rel: str, what: str) -> None:
        problems.append({"code": code, "path": rel, "what": what})

    if role not in ROLES:
        problems.append({"code": "P00", "path": None, "what": "role is not first, second or adjudicator"})
    elif not root.is_dir():
        problems.append({"code": "P01", "path": None, "what": "packet root is absent"})
    else:
        paths = sorted(p for p in root.rglob("*") if p.is_file())
        for path in paths:
            rel = str(path.relative_to(root))
            parts = {x.lower() for x in path.relative_to(root).parts[:-1]}
            name = path.name
            lower = name.lower()
            if name in UNIVERSAL_FORBIDDEN_BASENAMES:
                bad("P02", rel, "a key, population, truth, world or owner-decision file cannot be in a blind handoff")
            if "truth" in parts:
                bad("P03", rel, "a truth directory cannot be in a blind handoff")
            if role in ("first", "second"):
                if parts & RATER_FORBIDDEN_PARTS or name in RATER_FORBIDDEN_BASENAMES:
                    bad("P04", rel, "post-lock or adjudication material cannot be in a rater packet handoff")
                if lower.endswith((".key.json", ".lock.json", ".worksheet.csv", ".closure.json")):
                    bad("P05", rel, "a key, lock, worksheet or closure cannot be in a rater packet handoff")
            if role == "adjudicator":
                if parts & ADJUDICATOR_FORBIDDEN_PARTS:
                    bad("P06", rel, "independent rater or reconciliation files cannot be in an adjudicator packet")
                if lower.endswith((".key.json", ".lock.json", ".closure.json", ".origin_guess.csv")):
                    bad("P07", rel, "key, lock, closure or origin-guess material cannot be in an adjudicator packet")
                if lower.startswith(("verdicts", "session", "attest")):
                    bad("P08", rel, "independent response or attestation material cannot be in an adjudicator packet")
    return {
        "schema": SCHEMA, "kind": "packet_tree_boundary_scan", "decision": DECISION,
        "generated_by": SCRIPT, "status": "post_hoc", "role": role, "root": str(root),
        "n_files": len(sorted(p for p in root.rglob("*") if p.is_file())) if root.is_dir() else 0,
        "ok": not problems, "exit_code": 0 if not problems else 1, "problems": problems,
        "writes": [], "reads_file_content": False,
        "evidential_status": "path-boundary preflight only; use the role's semantic packet verifier next",
    }


# ---------------------------------------------------------------------------
# Cascade controls. These are obligations, not automatic actions.
# ---------------------------------------------------------------------------
def simulated_refresh_obligations(active_groups: set[str]) -> list[str]:
    if not active_groups:
        return []
    out = ["D228_missing_data_and_operator_preconditions", "D240_dependency_cascade",
           "D309_blind_workflow_owner_packet", "D323_humanpacket_operations"]
    if active_groups & {"lock", "worksheet", "adjudication_issue", "adjudication_return"}:
        out.append("D309_reconciliation_lock_contract")
    if active_groups & {"closure", "seal", "estimate"}:
        out.append("post_closure_seal_and_reveal_readiness")
    return out


def cascade_controls() -> dict:
    W, C = _load("fp_adjudication_blind_workflow"), _load("fp_adjudication_owner_cascade")
    preview = W.cascade_preview()
    trigger_rows = []
    for row in preview["triggers"]:
        key = row["key"]
        trigger_rows.append({"key": key, "group": TRIGGER_GROUPS.get(key, "ungrouped"),
                             "artifact": row["artifact"], "present_now": row["present_now"],
                             "stage_effect": row["stage_effect"]})
    unknown = sorted({r["key"] for r in trigger_rows if r["group"] == "ungrouped"})
    simulations = []
    scenarios = [
        ("C00_no_review_file", set()),
        ("C01_owner_file_only", {"owner"}),
        ("C02_one_rater_return", {"owner", "rater_return"}),
        ("C03_lock_and_worksheet", {"owner", "rater_return", "lock", "worksheet"}),
        ("C04_adjudication_branch", {"owner", "rater_return", "lock", "worksheet", "adjudication_issue", "adjudication_return"}),
        ("C05_closure_and_seals", set(GROUP_ORDER)),
    ]
    prior_len = -1
    monotonic = True
    for name, groups in scenarios:
        obligations = simulated_refresh_obligations(groups)
        monotonic = monotonic and len(obligations) >= prior_len
        prior_len = len(obligations)
        simulations.append({"id": name, "active_groups": sorted(groups), "obligations": obligations,
                            "n_obligations": len(obligations)})
    controls = [
        {"id": "K01_current_state_pre_label", "ok": preview["current_state"] == "no_human_review_started",
         "what": "the live tree remains before owner/rater/review files"},
        {"id": "K02_every_trigger_mapped", "ok": not unknown,
         "what": "every D309/D240 trigger has one human-packet cascade group"},
        {"id": "K03_appearance_requires_refresh", "ok": all(t.get("appearance_requires_refresh") is True for t in C.TRIGGERS),
         "what": "every owner-cascade trigger remains refresh-obligating"},
        {"id": "K04_obligations_monotonic", "ok": monotonic,
         "what": "deeper fixture states never drop an earlier generated-artifact refresh obligation"},
        {"id": "K05_never_automatic_science", "ok": bool(SCIENTIFIC_NEVER_AUTOMATIC),
         "what": "scientific and human facts are explicit non-automatic consequences"},
        {"id": "K06_no_write_in_preview", "ok": preview.get("writes") == [],
         "what": "the live consequence preview itself writes nothing"},
    ]
    return {
        "schema": SCHEMA, "kind": "humanpacket_consequence_cascade_controls", "decision": DECISION,
        "generated_by": SCRIPT, "status": "post_hoc",
        "evidential_status": "operational refresh-control evidence; it neither refreshes nor decides anything",
        "current_state": preview["current_state"], "n_present_triggers": preview["n_present_triggers"],
        "refresh_command": preview["refresh_command"],
        "then_rebuild_blind_workflow": preview["then_rebuild_this_workflow"],
        "then_rebuild_this_layer": f"uv run python {SCRIPT}",
        "trigger_rows": trigger_rows, "ungrouped_trigger_keys": unknown,
        "fixture_state_simulations": simulations,
        "scientific_consequences_never_automatic": SCIENTIFIC_NEVER_AUTOMATIC,
        "controls": controls, "ok": all(c["ok"] for c in controls), "writes": [],
    }


# ---------------------------------------------------------------------------
# Scratch rehearsal controls.
# ---------------------------------------------------------------------------
def _digest(text: str) -> str:
    return _sha_text(text)


def _event(event_type: str, role: str, packet_digest: str, prior: str | None = None,
           channel: str = "encrypted_owner_channel") -> dict:
    event = {
        "schema": SCHEMA, "kind": "packet_custody_event", "custody_event_type": event_type,
        "packet_role": role, "packet_digest": packet_digest,
        "recipient_alias_sha256": _digest(FIXTURE_ALIASES[role]),
        "coordinator_alias_sha256": _digest(FIXTURE_ALIASES["coordinator"]),
        "occurred_on": "2000-01-01", "handoff_channel_class": channel,
        "record_contains_no_labels": True,
    }
    if prior:
        event["prior_event_sha256"] = prior
    return event


def _valid_chain(role: str = "first") -> list[dict]:
    packet = _digest(f"fixture packet bytes for {role}")
    issue = _event("issue", role, packet, channel="in_person_sealed")
    acknowledge = _event("acknowledge", role, packet, prior=_sha_bytes(_canon(issue)))
    returned = _event("return", role, packet, prior=_sha_bytes(_canon(acknowledge)),
                      channel="return_sealed")
    retire = _event("retire", role, packet, prior=_sha_bytes(_canon(returned)),
                    channel="in_person_sealed")
    return [issue, acknowledge, returned, retire]


def _touch(root: Path, rel: str) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("temporary boundary fixture\n", encoding="utf-8")


def rehearsal_controls() -> dict:
    rows = []
    b = boundary()
    with tempfile.TemporaryDirectory(prefix="fp_humanpacket_ops_rehearsal_") as td:
        root = Path(td)
        chain = _valid_chain()
        valid_chain = validate_custody_chain(chain)
        rows.append({"id": "R01_valid_custody_chain", "ok": valid_chain["ok"],
                     "what": "a fixture issue/acknowledge/return/retire chain validates by hash order",
                     "observed": {"n_events": valid_chain["n_events"], "problem_count": len(valid_chain["problems"]),
                                  "writes": valid_chain["writes"]}})
        raw = dict(chain[0])
        raw["recipient_alias_sha256"] = "fixture-first-rater"
        raw_report = validate_custody_event(raw)
        rows.append({"id": "R02_raw_recipient_alias_refused", "ok": not raw_report["ok"] and any(p["code"] == "C09" for p in raw_report["problems"]),
                     "what": "a non-digest recipient identifier is refused before custody use",
                     "observed": {"problem_codes": sorted({p["code"] for p in raw_report["problems"]})}})
        labelled = dict(chain[0])
        labelled["verdict"] = "temporary placeholder"
        label_report = validate_custody_event(labelled)
        rows.append({"id": "R03_judgment_field_refused", "ok": any(p["code"] in {"C02", "C04"} for p in label_report["problems"]),
                     "what": "a custody event carrying a judgment-shaped field is outside the contract",
                     "observed": {"problem_codes": sorted({p["code"] for p in label_report["problems"]})}})
        reordered = [chain[1], chain[0], chain[2], chain[3]]
        order_report = validate_custody_chain(reordered)
        rows.append({"id": "R04_out_of_order_chain_refused", "ok": any(p["code"] in {"H03", "H07"} for p in order_report["problems"]),
                     "what": "swapping issue and acknowledgment breaks the custody hash chain",
                     "observed": {"problem_codes": sorted({p["code"] for p in order_report["problems"]})}})
        clean_adj = root / "clean_adjudicator"
        for rel in ("index.html", "adjudication_sheet.csv", "items/001_fixture.html", "scans/fixture.png"):
            _touch(clean_adj, rel)
        clean_scan = scan_packet_tree(clean_adj, "adjudicator")
        rows.append({"id": "R05_clean_adjudicator_tree_shape", "ok": clean_scan["ok"],
                     "what": "a path-only adjudicator handoff shape with no key/truth/review file passes preflight",
                     "observed": {"n_files": clean_scan["n_files"], "problem_count": len(clean_scan["problems"]),
                                  "reads_file_content": clean_scan["reads_file_content"]}})
        dirty_adj = root / "dirty_adjudicator"
        for rel in ("index.html", "adjudication_sheet.csv", "truth/defects.json", "reconciliation/a__b.lock.json"):
            _touch(dirty_adj, rel)
        dirty_scan = scan_packet_tree(dirty_adj, "adjudicator")
        rows.append({"id": "R06_contaminated_adjudicator_tree_refused", "ok": not dirty_scan["ok"] and len(dirty_scan["problems"]) >= 3,
                     "what": "truth and reconciliation contamination is refused by the adjudicator preflight",
                     "observed": {"problem_codes": sorted({p["code"] for p in dirty_scan["problems"]})}})
        dirty_rater = root / "dirty_rater"
        for rel in ("index.html", "adjudication.key.json", "reconciliation/a__b.worksheet.csv"):
            _touch(dirty_rater, rel)
        rater_scan = scan_packet_tree(dirty_rater, "first")
        rows.append({"id": "R07_cross_role_material_refused", "ok": not rater_scan["ok"],
                     "what": "adjudication key/worksheet material cannot ride in a first-rater packet handoff",
                     "observed": {"problem_codes": sorted({p["code"] for p in rater_scan["problems"]})}})
    cascade = cascade_controls()
    rows.append({"id": "R08_live_tree_remains_pre_label", "ok": bool(b["pre_label_state"]) and cascade["current_state"] == "no_human_review_started",
                 "what": "the rehearsal leaves and finds the real tree without owner/rater/review files",
                 "observed": {"pre_label_state": bool(b["pre_label_state"]), "current_state": cascade["current_state"],
                              "n_present_triggers": cascade["n_present_triggers"]}})
    rows.append({"id": "R09_cascade_control_matrix_holds", "ok": cascade["ok"],
                 "what": "trigger mapping, monotonic refresh obligations and never-automatic boundaries hold",
                 "observed": {"control_count": len(cascade["controls"]),
                              "failed_control_count": sum(not c["ok"] for c in cascade["controls"])}})
    return {
        "schema": SCHEMA, "kind": "humanpacket_operational_rehearsal_controls", "decision": DECISION,
        "generated_by": SCRIPT, "status": "post_hoc",
        "evidential_status": "temporary fixture control evidence; no human label, adjudication or owner decision exists",
        "fixture_boundary": {
            "aliases_hashed_before_use": True,
            "no_real_item_id_used": True,
            "no_file_content_read_by_path_scanner": True,
            "repository_review_files_written": 0,
        },
        "rows": rows, "ok": all(r["ok"] for r in rows),
    }


# ---------------------------------------------------------------------------
# Owner/coordinator runbook and generated files.
# ---------------------------------------------------------------------------
def runbook(custody: dict, access: dict, cascade: dict, rehearsal: dict) -> dict:
    return {
        "schema": SCHEMA, "kind": "humanpacket_operations_runbook", "decision": DECISION,
        "generated_by": SCRIPT, "status": "post_hoc", "current_state": cascade["current_state"],
        "evidential_status": "operator readiness card only; it does not issue a packet or make the owner decision",
        "first_owner_action": ("The owner alone chooses the design, rater ids, adjudicator id and unresolved-disagreement "
                               "policy and writes the owner decision. This runbook supplies none of those facts."),
        "operational_sequence": [
            {"order": 1, "actor": "owner", "step": "write the owner decision by hand", "program_gate": "owner-preconditions passes"},
            {"order": 2, "actor": "coordinator", "step": "build and semantically verify one blind packet for each rater role", "program_gate": "D116 packet verify passes"},
            {"order": 3, "actor": "coordinator", "step": "run this layer's path preflight on the exact handoff tree", "program_gate": "scan-packet-tree exits 0"},
            {"order": 4, "actor": "coordinator", "step": "record issue and acknowledgment as hash-only custody events", "program_gate": "validate-custody-event exits 0"},
            {"order": 5, "actor": "raters", "step": "judge independently; no program supplies or inspects a code", "program_gate": "D309 stage W03 boundaries"},
            {"order": 6, "actor": "coordinator", "step": "validate the sealed return archive without writing, then import only through the guarded importer", "program_gate": "D309 validate-rater-archive exits 0 first"},
            {"order": 7, "actor": "coordinator", "step": "lock, open, check and only then issue adjudication if needed", "program_gate": "D116/D228/D276 gates in the D309 order"},
            {"order": 8, "actor": "adjudicator", "step": "use only a blank adjudicator packet and post-lock disagreement notes", "program_gate": "adjudicator packet verify plus path preflight pass"},
            {"order": 9, "actor": "coordinator", "step": "after any lawful artifact appearance, refresh owning generated artifacts", "program_gate": cascade["refresh_command"]},
        ],
        "validation_commands": {
            "custody_event": custody["commands"]["validate_event"],
            "packet_path_scan": access["scan_command"],
            "rater_archive": "uv run python scripts/fp_adjudication_blind_workflow.py validate-rater-archive --archive <return.tar> --role <role> --auditor <id> --sha256 <hex>",
            "adjudicator_packet": "uv run python scripts/fp_adjudication_execution_packet.py packet-verify --packet <dir>",
        },
        "stop_conditions": [
            "any key, truth, owner decision, verdict, origin guess, lock, closure or cross-role file in the wrong handoff",
            "any custody event with a raw person identifier, item identifier, label-shaped field or broken hash chain",
            "any semantic packet or return-archive validation failure",
            "any post-lock mutation, open unresolved row, withdrawal/rollback inconsistency or failed seal",
        ],
        "explicit_non_actions": [
            "do not fill the owner decision template programmatically",
            "do not paste model output into a human sheet or treat it as human truth",
            "do not copy key.csv, truth files, population rows, other-rater sheets or closure output into a blind packet",
            "do not treat custody shape as proof of authorship or of what a person read",
            "do not edit generated artifacts; refresh them with their owning programs",
        ],
        "rehearsal_rows": [{"id": r["id"], "ok": r["ok"], "what": r["what"]} for r in rehearsal["rows"]],
        "ok": rehearsal["ok"] and cascade["ok"],
    }


def custody_md(obj: dict) -> str:
    lines = ["# Packet custody contract (D323)", "",
             "Generated by `scripts/fp_adjudication_humanpacket_ops.py`; do not edit.", "",
             "No real custody event exists. This is the machine contract for future local records; it contains no person, label or decision.", "",
             f"- validator: `{obj['commands']['validate_event']}`",
             f"- event types: `{', '.join(obj['event_schema']['event_types'])}`",
             f"- packet roles: `{', '.join(obj['event_schema']['packet_roles'])}`",
             f"- channel classes: `{', '.join(obj['event_schema']['channel_classes'])}`", "",
             "## Chain rules", ""]
    lines += [f"- {x}" for x in obj["chain_rules"]]
    lines += ["", "## Limits", ""]
    lines += [f"- {x}" for x in obj["limits"]]
    lines.append("")
    return "\n".join(lines)


def access_md(obj: dict) -> str:
    lines = ["# Packet access matrix (D323)", "",
             "Generated by `scripts/fp_adjudication_humanpacket_ops.py`; do not edit.", "",
             "The scanner is a path-only preflight before the semantic verifier, never a substitute for it.", "",
             "| role | may receive | must not receive | semantic verifier |", "|---|---|---|---|"]
    for role, row in sorted(obj["roles"].items()):
        lines.append(f"| `{role}` | {'; '.join(row['may_receive'])} | {'; '.join(row['must_not_receive'])} | `{row['semantic_verifier']}` |")
    lines += ["", f"Path preflight: `{obj['scan_command']}`.", ""]
    return "\n".join(lines)


def rehearsal_md(obj: dict) -> str:
    lines = ["# Human-packet rehearsal controls (D323)", "",
             "Generated by `scripts/fp_adjudication_humanpacket_ops.py`; do not edit.", "",
             "Fixture aliases and files existed only in temporary scratch. This record keeps outcomes, counts and refusal codes; it is not a pilot label.", "",
             "| row | ok | what |", "|---|---|---|"]
    for row in obj["rows"]:
        lines.append(f"| `{row['id']}` | `{'ok' if row['ok'] else 'FAIL'}` | {row['what']} |")
    lines += ["", f"Overall: `{'ok' if obj['ok'] else 'FAIL'}`; repository review files written: `0`.", ""]
    return "\n".join(lines)


def cascade_md(obj: dict) -> str:
    lines = ["# Human-packet consequence-cascade controls (D323)", "",
             "Generated by `scripts/fp_adjudication_humanpacket_ops.py`; do not edit.", "",
             "These are obligations after a lawful artifact appearance, not automatic writes and not science movement.", "",
             f"- current state: `{obj['current_state']}`",
             f"- present triggers: `{obj['n_present_triggers']}`",
             f"- owner-cascade refresh: `{obj['refresh_command']}`",
             f"- rebuild this layer after refresh: `{obj['then_rebuild_this_layer']}`", "",
             "| simulation | active groups | obligations |", "|---|---|---:|"]
    for row in obj["fixture_state_simulations"]:
        lines.append(f"| `{row['id']}` | `{', '.join(row['active_groups']) or 'none'}` | {row['n_obligations']} |")
    lines += ["", "## Controls", "", "| control | holds | what |", "|---|---|---|"]
    for c in obj["controls"]:
        lines.append(f"| `{c['id']}` | `{'yes' if c['ok'] else 'NO'}` | {c['what']} |")
    lines += ["", "## Never automatic", ""]
    lines += [f"- {x}" for x in obj["scientific_consequences_never_automatic"]]
    lines.append("")
    return "\n".join(lines)


def runbook_md(obj: dict) -> str:
    lines = ["# Human-packet operations runbook (D323)", "",
             "Generated by `scripts/fp_adjudication_humanpacket_ops.py`; do not edit.", "",
             "This card does not make the owner decision, issue a packet, label an item or adjudicate a disagreement.", "",
             "## First owner action", "", obj["first_owner_action"], "",
             "## Sequence", "", "| order | actor | step | program gate |", "|---:|---|---|---|"]
    for row in obj["operational_sequence"]:
        lines.append(f"| {row['order']} | {row['actor']} | {row['step']} | `{row['program_gate']}` |")
    lines += ["", "## Validators", ""]
    lines += [f"- {k}: `{v}`" for k, v in sorted(obj["validation_commands"].items())]
    lines += ["", "## Stop conditions", ""]
    lines += [f"- {x}" for x in obj["stop_conditions"]]
    lines += ["", "## Explicit non-actions", ""]
    lines += [f"- {x}" for x in obj["explicit_non_actions"]]
    lines.append("")
    return "\n".join(lines)


def runbook_sh() -> str:
    return """#!/bin/sh
# D323 read-only human-packet checks. No label, adjudication or owner decision is created.
# In the repository this file locates the root through git; an exported copy needs MALHA_REPO.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
if root=$(git -C "$here" rev-parse --show-toplevel 2>/dev/null); then
    cd "$root"
elif [ "${MALHA_REPO:-}" ]; then
    cd "$MALHA_REPO"
else
    echo "set MALHA_REPO to the malha repository root for an exported copy" >&2
    exit 2
fi
echo "== D309 executable blind workflow"
uv run python scripts/fp_adjudication_blind_workflow.py verify
echo "== D323 human-packet operations"
uv run python scripts/fp_adjudication_humanpacket_ops.py verify
echo "human-packet checks: ok (no label, adjudication or decision created)"
"""


def readme_md(cascade: dict, rehearsal: dict) -> str:
    return "\n".join([
        "# Human-packet operationalization controls (D323)", "",
        "Generated by `scripts/fp_adjudication_humanpacket_ops.py`. Nobody has judged anything; this directory holds no verdict, origin guess, adjudication answer or owner decision.", "",
        "| file | what |", "|---|---|",
        "| `PACKET_CUSTODY_CONTRACT.json`, `.md` | hash-only custody event and chain contract for rater/adjudicator packet handoff |",
        "| `PACKET_ACCESS_MATRIX.json`, `.md` | role-specific allowed/forbidden packet material and path-preflight command |",
        "| `REHEARSAL_CONTROLS.json`, `.md` | temporary-scratch positive and negative custody/access/cascade controls |",
        "| `CASCADE_CONTROLS.json`, `.md` | monotonic refresh obligations and scientific non-automatic consequences |",
        "| `HUMAN_PACKET_RUNBOOK.json`, `.md`, `.sh` | owner/coordinator sequence, stop conditions and read-only checks |", "",
        f"Current state: `{cascade['current_state']}`; rehearsal rows: `{len(rehearsal['rows'])}`; rehearsal: `{'ok' if rehearsal['ok'] else 'FAIL'}`.", "",
    ])


def build_objects() -> dict[str, object]:
    custody = custody_contract()
    access = access_matrix()
    cascade = cascade_controls()
    rehearsal = rehearsal_controls()
    # Recompute once with rehearsal available to the runbook; cascade/rehearsal themselves
    # do not depend on the runbook, so this is a finite fixed point.
    ops_runbook = runbook(custody, access, cascade, rehearsal)
    return {"custody": custody, "access": access, "cascade": cascade,
            "rehearsal": rehearsal, "runbook": ops_runbook}


def files() -> tuple[dict[str, str], dict[str, object]]:
    obj = build_objects()
    fs = {
        CUSTODY_JSON: _dump(obj["custody"]), CUSTODY_MD: custody_md(obj["custody"]),
        ACCESS_JSON: _dump(obj["access"]), ACCESS_MD: access_md(obj["access"]),
        REHEARSAL_JSON: _dump(obj["rehearsal"]), REHEARSAL_MD: rehearsal_md(obj["rehearsal"]),
        CASCADE_JSON: _dump(obj["cascade"]), CASCADE_MD: cascade_md(obj["cascade"]),
        RUNBOOK_JSON: _dump(obj["runbook"]), RUNBOOK_MD: runbook_md(obj["runbook"]),
        RUNBOOK_SH: runbook_sh(), README: readme_md(obj["cascade"], obj["rehearsal"]),
    }
    return fs, obj


def write_files(fs: dict[str, str]) -> None:
    for rel, text in fs.items():
        path = REPO / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def leaks(texts: dict[str, str] | None = None) -> list[str]:
    if texts is None:
        root = REPO / OUT_DIR
        texts = {f"{OUT_DIR}/{p.name}": p.read_text(encoding="utf-8")
                 for p in sorted(root.iterdir()) if p.is_file()} if root.is_dir() else {}
    own = {k: v for k, v in texts.items() if k.startswith(OUT_DIR)}
    problems = []
    sample = REPO / "results/v22/fp_audit/sheets/sheet_primary.csv"
    if sample.is_file():
        with sample.open(newline="", encoding="utf-8") as f:
            ids = [r["fp_id"] for r in csv.DictReader(f)]
    else:
        ids = []
    forbidden_literals = list(FIXTURE_ALIASES.values()) + [
        "temporary placeholder", "fixture packet bytes for", "w24-fixture",
    ]
    for rel, text in sorted(own.items()):
        hits = [x for x in ids if x in text]
        if hits:
            problems.append(f"{rel}: {len(hits)} sampled item id(s) copied")
        for lit in forbidden_literals:
            if lit in text:
                problems.append(f"{rel}: fixture alias or placeholder copied")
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
        errs.append("the scratch human-packet rehearsal controls do not hold")
    if not obj["cascade"]["ok"]:
        errs.append("the consequence-cascade controls do not hold")
    if obj["cascade"]["current_state"] != "no_human_review_started":
        errs.append("the live tree is not in the pre-label no-review state")
    errs += leaks(fs)
    return errs


def export_packet(out: Path) -> dict:
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"{out} is not empty; export requires a new or empty directory")
    fs, obj = files()
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for rel in (RUNBOOK_MD, RUNBOOK_JSON, RUNBOOK_SH, CUSTODY_JSON, ACCESS_JSON, CASCADE_JSON,
                REHEARSAL_JSON):
        dst = out / Path(rel).name
        dst.write_text(fs[rel], encoding="utf-8")
        written.append({"path": dst.name, "sha256": _sha_file(dst)})
    manifest = {"schema": SCHEMA, "kind": "local_humanpacket_operations_export",
                "decision": DECISION, "generated_by": SCRIPT, "status": "post_hoc",
                "current_state": obj["cascade"]["current_state"], "files": written,
                "contains_no_label_adjudication_or_owner_decision": True}
    (out / "HUMANPACKET_EXPORT_MANIFEST.json").write_text(_dump(manifest), encoding="utf-8")
    return {**manifest, "out": str(out), "ok": True}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="write nothing; fail unless committed bytes are current")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("verify")
    v = sub.add_parser("validate-custody-event")
    v.add_argument("--event", type=Path, required=True)
    s = sub.add_parser("scan-packet-tree")
    s.add_argument("--role", choices=ROLES, required=True)
    s.add_argument("--root", type=Path, required=True)
    x = sub.add_parser("export-packet")
    x.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)

    if args.cmd == "verify":
        errs = verify_committed()
        for e in errs:
            print(f"ERROR {e}")
        print("fp adjudication humanpacket ops verify: " + ("FAIL" if errs else "ok"))
        return 1 if errs else 0
    if args.cmd == "validate-custody-event":
        try:
            event = json.loads(args.event.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(_dump({"ok": False, "exit_code": 2, "problems": [{"code": "C00", "what": str(exc)}], "writes": []}), end="")
            return 2
        if isinstance(event, list):
            out = validate_custody_chain(event)
        elif isinstance(event, dict):
            out = validate_custody_event(event)
        else:
            out = {"schema": SCHEMA, "kind": "packet_custody_event_validation", "ok": False,
                   "exit_code": 1, "problems": [{"code": "C01", "what": "the JSON is neither one event object nor a chain array"}],
                   "writes": []}
        print(_dump(out), end="")
        return out["exit_code"]
    if args.cmd == "scan-packet-tree":
        out = scan_packet_tree(args.root, args.role)
        print(_dump(out), end="")
        return out["exit_code"]
    if args.cmd == "export-packet":
        out = export_packet(args.out)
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
        good = not stale and obj["rehearsal"]["ok"] and obj["cascade"]["ok"]
        print("fp adjudication humanpacket ops: " + ("ok" if good else "FAIL"))
        return 0 if good else 1
    if not obj["rehearsal"]["ok"] or not obj["cascade"]["ok"]:
        print("fp adjudication humanpacket ops: rehearsal/cascade FAIL; nothing written")
        return 1
    write_files(fs)
    print(f"wrote {len(fs)} files under {OUT_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
