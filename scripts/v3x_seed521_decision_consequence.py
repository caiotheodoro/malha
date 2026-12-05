"""Seed 521: the decision-consequence science of the owner's package.

    python scripts/v3x_seed521_decision_consequence.py build
    python scripts/v3x_seed521_decision_consequence.py check

Post hoc, exploratory, and not an adoption. This script reads the committed
seed-521 artifacts — the remediation prototype, the priced blast radius, the
owner package, the owner rehearsal and the implementation-readiness walk —
and writes one generated consequence ledger:

  * the mechanism of the blast radius, as a chain of evidence pointers;
  * what the counterfactual row transforms and adoption paths do and do not
    show;
  * the implementation consequences of each owner option, including the
    guards that move merely because a valid owner decision exists;
  * the preservation of the negative result; and
  * the exact artifacts, patches, templates and commands an owner needs.

It runs no agent, builds no world, applies no patch, edits no frozen file,
writes no owner decision, calls no network and rebuilds no input artifact.
Every figure in the JSON and the Markdown is read or derived at build time
from the committed artifacts named in `inputs_sha256`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = "scripts/v3x_seed521_decision_consequence.py"
SCHEMA = "malha-seed521-decision-consequence-1"
LANE = "seed521-decision-consequence-science"
DECISION = "D230"  # the lane's number; the integration may renumber it
OUT_DIR = ROOT / "results" / "v3x_seed521" / "decision_consequence"
REPORT = OUT_DIR / "REPORT.json"
DOC = ROOT / "docs" / "V3X_SEED521_DECISION_CONSEQUENCE.md"
REPORT_REL = "results/v3x_seed521/decision_consequence/REPORT.json"
DOC_REL = "docs/V3X_SEED521_DECISION_CONSEQUENCE.md"

BLAST = "results/v3x_seed521/blast_radius/REPORT.json"
BLAST_PROTOCOL = "results/v3x_seed521/blast_radius/PROTOCOL.json"
REMEDIATION = "results/v3x_seed521/remediation/REPORT.json"
REMEDIATION_PROTOCOL = "results/v3x_seed521/remediation/PROTOCOL.json"
PACKAGE = "results/v3x_seed521/OWNER_PACKAGE.json"
REHEARSAL = "results/v3x_seed521/OWNER_REHEARSAL.json"
READINESS = "results/v3x_seed521/owner_readiness/REPORT.json"
READINESS_PROTOCOL = "results/v3x_seed521/owner_readiness/PROTOCOL.json"
ADOPTION = "results/v3x_seed521/ADOPTION.json"
ADOPTION_POSTANCHOR = "results/v3x_seed521/ADOPTION_POSTANCHOR.json"
ADOPTION_LINEAGE = "results/v3x_seed521/ADOPTION_LINEAGE.json"
ADOPTION_PROTOCOL = "results/v3x_seed521/ADOPTION_PROTOCOL.json"
ADOPTION_POSTANCHOR_PROTOCOL = "results/v3x_seed521/ADOPTION_POSTANCHOR_PROTOCOL.json"

INPUTS = {
    "blast_report": BLAST,
    "blast_protocol": BLAST_PROTOCOL,
    "remediation_report": REMEDIATION,
    "remediation_protocol": REMEDIATION_PROTOCOL,
    "owner_package": PACKAGE,
    "owner_rehearsal": REHEARSAL,
    "owner_readiness_report": READINESS,
    "owner_readiness_protocol": READINESS_PROTOCOL,
    "adoption_artifact_of_record": ADOPTION,
    "adoption_postanchor_reading": ADOPTION_POSTANCHOR,
    "adoption_lineage": ADOPTION_LINEAGE,
    "adoption_protocol": ADOPTION_PROTOCOL,
    "adoption_postanchor_protocol": ADOPTION_POSTANCHOR_PROTOCOL,
}

OWNER_DECISION = "migration/seed521_owner/OWNER_DECISION.json"
DRAFT_GATE = "src/malha/forge/gate.py"

# The exact packet is a list of artifacts, not a recommendation. `use` says
# what the owner can do with the file; only the decision file is to be written,
# and only by a person.
OWNER_PACKET = [
    {
        "path": "docs/V3X_SEED521_OWNER_PACKAGE.md",
        "role": "human rendering of the owner package: closure, whole-design measurements, migration rehearsal, attacks, options and lane reading",
        "use": "read; do not edit by hand",
        "expected": "present",
    },
    {
        "path": PACKAGE,
        "role": "machine-readable owner package and decision rule evidence",
        "use": "read and cite; its sha256 is bound in the owner decision template",
        "expected": "present",
    },
    {
        "path": DOC_REL,
        "role": "this consequence ledger in prose",
        "use": "read; do not edit by hand",
        "expected": "present",
        "self_generated": True,
    },
    {
        "path": REPORT_REL,
        "role": "machine-readable consequence ledger",
        "use": "read and diff; regenerate only with the lane script",
        "expected": "present",
        "self_generated": True,
    },
    {
        "path": "docs/V3X_SEED521_OWNER_READINESS.md",
        "role": "human rendering of the implementation-readiness walk",
        "use": "read; do not edit by hand",
        "expected": "present",
    },
    {
        "path": READINESS,
        "role": "state-by-state implementation consequences of deciding, executing, committing, rolling back and reverting each option",
        "use": "read before writing any owner decision",
        "expected": "present",
    },
    {
        "path": "docs/V3X_SEED521_OWNER_REHEARSAL.md",
        "role": "human rendering of the guarded owner rehearsal",
        "use": "read; do not edit by hand",
        "expected": "present",
    },
    {
        "path": REHEARSAL,
        "role": "machine-readable rehearsal of decision templates, preflight, execute and rollback controls",
        "use": "read before executing an option",
        "expected": "present",
    },
    {
        "path": "docs/V3X_SEED521_BLAST_RADIUS.md",
        "role": "human rendering of the priced engine-level blast radius",
        "use": "read; do not edit by hand",
        "expected": "present",
    },
    {
        "path": BLAST,
        "role": "machine-readable priced blast radius and counterfactual registered analyses",
        "use": "read; its scenarios are brackets, not agent reruns",
        "expected": "present",
    },
    {
        "path": "docs/V3X_SEED521_REMEDIATION.md",
        "role": "human rendering of the root-cause remediation candidates",
        "use": "read; do not edit by hand",
        "expected": "present",
    },
    {
        "path": REMEDIATION,
        "role": "machine-readable candidate outcomes and negative-result verdict",
        "use": "read before treating any candidate as prospective or retroactive",
        "expected": "present",
    },
    {
        "path": "docs/V3X_SEED521_ADOPTION.md",
        "role": "human reading of the first adoption artifact and its status",
        "use": "read as context; the machine-readable artifact of record governs",
        "expected": "present",
    },
    {
        "path": "docs/V3X_SEED521_LINEAGE.md",
        "role": "human rendering of the revenue-input lineage and post-anchor correction context",
        "use": "read before P_patch; the machine-readable lineage artifact governs",
        "expected": "present",
    },
    {
        "path": ADOPTION,
        "role": "artifact of record of the first adoption protocol",
        "use": "preserve byte-for-byte as the artifact of record",
        "expected": "present",
    },
    {
        "path": ADOPTION_POSTANCHOR,
        "role": "post-anchor reading with the registered input",
        "use": "read beside the artifact of record; it is not a replacement here",
        "expected": "present",
    },
    {
        "path": ADOPTION_LINEAGE,
        "role": "lineage artifact tying the first and post-anchor readings together",
        "use": "read before P_patch; the patch trips its guards by design",
        "expected": "present",
    },
    {
        "path": ADOPTION_PROTOCOL,
        "role": "protocol of the artifact of record",
        "use": "preserve; do not edit after the fact",
        "expected": "present",
    },
    {
        "path": ADOPTION_POSTANCHOR_PROTOCOL,
        "role": "protocol of the post-anchor reading",
        "use": "preserve; do not edit after the fact",
        "expected": "present",
    },
    {
        "path": "migration/adoption_revenue_draft/v3x_adoption.patch",
        "role": "the one-line correction-script draft of option P_patch",
        "use": "apply only through the guarded owner execution path",
        "expected": "present",
    },
    {
        "path": "migration/seed521_owner/ADOPTION_CORRECTED_PROTOCOL.draft.json",
        "role": "draft protocol for the corrected adoption artifact, written before any such build",
        "use": "copy to the committed protocol name only inside the P_patch transcript",
        "expected": "present",
    },
    {
        "path": "migration/gen3_draft/src.patch",
        "role": "generator draft of option G_adopt_gen3",
        "use": "apply only through the guarded owner execution path",
        "expected": "present",
    },
    {
        "path": "migration/gen3_draft/gate.patch",
        "role": "gate draft of option G_adopt_gen3",
        "use": "apply only through the guarded owner execution path",
        "expected": "present",
    },
    {
        "path": "migration/gen3_draft/PINNED_TESTS.json",
        "role": "pinned suite run of the generator drafts at an earlier head",
        "use": "read as historical evidence; not a suite run at the adopting head",
        "expected": "present",
    },
    {
        "path": "scripts/v3x_seed521_owner_package.py",
        "role": "executable owner-package script: decision template, status, guarded run and package check",
        "use": "run only through the printed interfaces; never hand-edit a decision into existence",
        "expected": "present",
    },
    {
        "path": "scripts/v3x_seed521_owner_rehearsal.py",
        "role": "executable preflight and execute/rollback guard",
        "use": "run only through the printed preflight/execute interfaces after the owner file exists",
        "expected": "present",
    },
    {
        "path": "scripts/v3x_seed521_owner_readiness.py",
        "role": "producer and checker of the implementation-readiness evidence",
        "use": "use its read-only check; the strong walk is a worker/integration artifact, not an owner prerequisite",
        "expected": "present",
    },
    {
        "path": "scripts/v3x_seed521_blast_radius.py",
        "role": "producer and checker of the blast-radius evidence",
        "use": "use its read-only check when auditing the evidence; do not treat its scenarios as episodes",
        "expected": "present",
    },
    {
        "path": "scripts/v3x_seed521_remediation.py",
        "role": "producer and checker of the remediation-candidate evidence",
        "use": "use its read-only check when auditing the evidence",
        "expected": "present",
    },
    {
        "path": OWNER_DECISION,
        "role": "the owner's written decision",
        "use": "written by a person with the printed template; no lane script writes it",
        "expected": "absent_until_the_owner_decides",
    },
]


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _json(rel: str) -> Any:
    return json.loads((ROOT / rel).read_text())


def _get(obj: Any, path: str) -> Any:
    cur = obj
    for part in path.split("/"):
        cur = cur[int(part)] if isinstance(cur, list) else cur[part]
    return cur


def _ptr(file: str, path: str, value: Any) -> dict[str, Any]:
    return {"file": file, "path": path, "value": value}


def _yes(x: bool) -> str:
    return "yes" if x else "no"


def _fmt_money(x: float | None) -> str:
    if x is None:
        return "n/a"
    return f"{x:+.2f}"


def _fmt_ci(ci: list[float] | None) -> str:
    if ci is None:
        return "n/a"
    return f"[{ci[0]:+.2f}, {ci[1]:+.2f}]"


def _fmt_p(x: float | None) -> str:
    if x is None:
        return "n/a"
    return f"{x:.4f}"


def _count(x: Any) -> int:
    return len(x) if isinstance(x, (list, dict)) else int(x)


def _canon(obj: Any) -> str:
    return json.dumps(obj, indent=1, sort_keys=True) + "\n"


def _inventory(package: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for item in OWNER_PACKET:
        p = ROOT / item["path"]
        row = dict(item)
        pinned = package.get("sha256", {}).get(row["path"])
        if pinned:
            row["owner_package_pin_sha256"] = pinned
        if row.get("self_generated"):
            row["hashing"] = ("not pinned inside the artifact it describes; the check regenerates "
                              "the report and the rendering and compares both byte-for-byte")
        else:
            row["exists"] = p.exists()
            if row["exists"]:
                row["sha256"] = _sha(p)
                row["bytes"] = p.stat().st_size
                if pinned:
                    row["matches_owner_package_pin"] = row["sha256"] == pinned
        rows.append(row)
    static_paths = {row["path"] for row in rows}
    for rel, pinned in sorted(package.get("sha256", {}).items()):
        if rel in static_paths:
            continue
        p = ROOT / rel
        row = {
            "path": rel,
            "role": "input, guard or patch pinned by sha256 in the owner package",
            "use": "preserve byte-for-byte while the owner package is the evidence package; read the package for why it binds",
            "expected": "present",
            "exists": p.exists(),
            "owner_package_pin_sha256": pinned,
        }
        if row["exists"]:
            row["sha256"] = _sha(p)
            row["bytes"] = p.stat().st_size
            row["matches_owner_package_pin"] = row["sha256"] == pinned
        rows.append(row)
    return rows


def _scenario_table(blast: dict[str, Any]) -> dict[str, Any]:
    out = {}
    for name, sc in blast["registered_analysis"].items():
        hyps = {}
        for h, row in sc["hypotheses"].items():
            hyps[h] = {
                "verdict": row["verdict"],
                "evidential_status": row["evidential_status"],
                "primary_decision": row["decisions"]["primary"],
                "bca_decision": row["decisions"]["bca"],
                "point": row["numbers"]["point"],
                "ci95": row["numbers"]["ci95"],
                "perm_p": row["numbers"]["perm_p"],
                "companion_point": row["numbers"]["companion_point"],
            }
        out[name] = {
            "rows_moved_in_the_merged_file": sc["rows_moved_in_the_merged_file"],
            "hypotheses_equal_the_committed_record": sc.get("hypotheses_equal_the_committed_record"),
            "hypotheses_whose_decisions_move": sc["hypotheses_whose_decisions_move"],
            "hypotheses_whose_numbers_move": sc["hypotheses_whose_numbers_move"],
            "readings": sc["readings"],
            "hypotheses": hyps,
        }
    return out


def _decision_movements(scenarios: dict[str, Any]) -> list[dict[str, Any]]:
    base = scenarios["S0_committed"]["hypotheses"]
    rows = []
    for scenario in ("S1_scripted_rows_only", "S2_first_order"):
        for h, base_row in base.items():
            row = scenarios[scenario]["hypotheses"][h]
            changed = {}
            for field in ("verdict", "primary_decision", "bca_decision", "evidential_status"):
                if row[field] != base_row[field]:
                    changed[field] = {"S0_committed": base_row[field], scenario: row[field]}
            numbers_move = (
                row["point"] != base_row["point"]
                or row["ci95"] != base_row["ci95"]
                or row["perm_p"] != base_row["perm_p"]
                or row["companion_point"] != base_row["companion_point"]
            )
            rows.append({
                "scenario": scenario,
                "hypothesis": h,
                "decision_fields_that_move": changed,
                "numbers_move": numbers_move,
                "point_move": None if row["point"] is None or base_row["point"] is None else row["point"] - base_row["point"],
                "companion_point_move": (
                    None if row["companion_point"] is None or base_row["companion_point"] is None
                    else row["companion_point"] - base_row["companion_point"]
                ),
            })
    return rows


def _candidate_table(blast: dict[str, Any], remediation: dict[str, Any]) -> dict[str, Any]:
    out = {}
    for name, row in blast["world_changing_candidates"].items():
        cand = remediation["candidates"][name]
        out[name] = {
            "registered_worlds_changed": row["registered_worlds_changed"],
            "committed_rows_on_changed_worlds": row["committed_rows_on_changed_worlds"],
            "agent_episodes_that_would_be_new_provider_runs": row["agent_episodes_that_would_be_new_provider_runs"],
            "hypotheses_with_an_agent_cell_on_a_changed_world": row["hypotheses_with_an_agent_cell_on_a_changed_world"],
            "prospective_verdict": cand["verdict"]["prospective"],
            "retroactive_verdict": cand["verdict"]["retroactive"],
            "retroactive_conditions_measured": cand["verdict"]["retroactive_conditions_measured"],
            "retroactive_conditions_measured_that_hold": cand["verdict"]["retroactive_conditions_measured_that_hold"],
            "prospective_readings": cand["prospective"],
            "cause_addressed": cand["cause_addressed"],
            "aggregate_rule": cand["aggregate_rule"],
        }
    return out


def _readiness_by_option(readiness: dict[str, Any], package: dict[str, Any]) -> dict[str, Any]:
    out = {}
    for opt, row in readiness["O_options"].items():
        carried = row["files_that_differ_once_carried_out"]
        carried_battery = row["battery_entries_that_move_once_carried_out"]
        all_carried_files = sorted({f for files in carried.values() for f in files})
        all_carried_checks = sorted({c for files in carried_battery.values() for c in files})
        pkg = package["O_options"][opt]
        out[opt] = {
            "what": pkg["what"],
            "requires": pkg["requires"],
            "forward_transcript": pkg["forward"],
            "rollback_transcript": pkg["rollback"],
            "verify_transcript": pkg["verify"],
            "rehearsed": pkg["rehearsed"],
            "files_that_differ_once_decided": row["files_that_differ_once_decided"],
            "files_that_differ_once_carried_out": carried,
            "all_files_that_differ_once_carried_out": all_carried_files,
            "touches_src_once_carried_out": any(f.split(" ", 1)[1].startswith("src/") for f in all_carried_files),
            "battery_entries_that_move_once_decided": row["battery_entries_that_move_once_decided"],
            "battery_entries_that_move_once_carried_out": carried_battery,
            "all_battery_entries_that_move_once_carried_out": all_carried_checks,
            "decision_alone_is_guard_neutral": not row["battery_entries_that_move_once_decided"],
            "execution_is_guard_neutral": not all_carried_checks,
            "tracked_files_that_pin_a_changed_file": row["tracked_files_that_pin_a_changed_file"],
            "tracked_files_that_pin_a_changed_file_count": len(row["tracked_files_that_pin_a_changed_file"]),
            "sealed_result_files_that_differ": row["sealed_result_files_that_differ"],
            "way_back_states": row["way_back"],
            "battery_entries_that_write_the_work_tree": row["battery_entries_that_write_the_work_tree"],
            "d198_link": row.get("d198_link"),
        }
        if "preconditions_of_the_rule_now" in pkg:
            out[opt]["preconditions_of_the_rule_now"] = pkg["preconditions_of_the_rule_now"]
            out[opt]["verdict_of_the_rule_now"] = pkg["verdict_of_the_rule_now"]
        if "guards_it_trips_by_design" in pkg:
            out[opt]["guards_it_trips_by_design"] = pkg["guards_it_trips_by_design"]
        if "reverse_apply_is_a_clean_rollback" in pkg:
            out[opt]["reverse_apply_is_a_clean_rollback"] = pkg["reverse_apply_is_a_clean_rollback"]
        if "what_it_returns_as_measured_here" in pkg:
            out[opt]["what_it_returns_as_measured_here"] = pkg["what_it_returns_as_measured_here"]
        if "evidence_now" in pkg:
            out[opt]["evidence_now"] = pkg["evidence_now"]
    return out


def _option_consequences(package: dict[str, Any], readiness: dict[str, Any]) -> dict[str, Any]:
    """Cross-artifact consequence reading of the four owner options.

    The texts are analysis, not extra measurements: each factual predicate is
    copied from the owner package or readiness report and paired with an
    evidence pointer. They distinguish what the act of deciding closes from
    evidence that no decision file can create.
    """
    pre = package["O_options"]["G_adopt_gen3"]["preconditions_of_the_rule_now"]
    evidence_gaps = []
    for name, row in pre.items():
        if name == "P1_dated_entry_authorising_the_edit_under_src":
            continue
        evidence_gaps.append({"precondition": name, "holds_now": row["holds"], "why": row["why"]})
    return {
        "K_keep": {
            "what_a_valid_decision_can_close": "the owner question while leaving the tree, the artifact of record and the drafts as they are",
            "what_the_decision_file_alone_does_not_create": [
                "a new measurement",
                "a reconciliation of the first artifact with the post-anchor reading beyond the package already committed",
                "any satisfaction of the generator-adoption preconditions",
            ],
            "counterfactual_or_reading_consequence": "no counterfactual is enacted; ADOPTION.json remains the artifact of record and ADOPTION_POSTANCHOR.json remains the separate post-anchor reading",
            "negative_result_boundary": "nothing in the option rewrites a committed row or hides the failure",
            "evidence": [
                _ptr(PACKAGE, "O_options/K_keep/what", package["O_options"]["K_keep"]["what"]),
                _ptr(READINESS, "O_options/K_keep/files_that_differ_once_carried_out", readiness["O_options"]["K_keep"]["files_that_differ_once_carried_out"]),
            ],
        },
        "P_patch": {
            "what_a_valid_decision_can_close": "the guarded application of the correction-script patch and a corrected-artifact build under a new protocol and a new name",
            "what_the_decision_file_alone_does_not_create": [
                "the patch application",
                "the protocol commit required before the build",
                "the corrected artifact build",
                "the retirement or re-pointing of guards the patch trips by design",
            ],
            "counterfactual_or_reading_consequence": "the build measured in the owner package equals ADOPTION_POSTANCHOR.json in every block and has no verdict differing from the artifact of record; it is therefore not a new scientific reading, though it changes the artifact lineage and guards",
            "negative_result_boundary": "the artifact of record is preserved under its first protocol; the corrected artifact must be a new name, not a rewrite",
            "evidence": [
                _ptr(PACKAGE, "O_options/P_patch/what_it_returns_as_measured_here/every_block_equals_ADOPTION_POSTANCHOR", package["O_options"]["P_patch"]["what_it_returns_as_measured_here"]["every_block_equals_ADOPTION_POSTANCHOR"]),
                _ptr(PACKAGE, "O_options/P_patch/what_it_returns_as_measured_here/verdicts_that_differ_from_the_artifact_of_record", package["O_options"]["P_patch"]["what_it_returns_as_measured_here"]["verdicts_that_differ_from_the_artifact_of_record"]),
                _ptr(PACKAGE, "O_options/P_patch/guards_it_trips_by_design", package["O_options"]["P_patch"]["guards_it_trips_by_design"]),
            ],
        },
        "G_adopt_gen3": {
            "what_a_valid_decision_can_close": "only the owner-authorization part of the path; the objective evidence preconditions remain measurements or registrations outside the decision file",
            "what_the_decision_file_alone_does_not_create": [
                "a registration naming disjoint seeds",
                "gated mild_scan or noisy_scan worlds of the draft generator",
                "an agent measured on a draft world",
                "a suite run against the patched tree at the adopting head",
            ],
            "precondition_evidence_gaps_the_file_does_not_create": evidence_gaps,
            "counterfactual_or_reading_consequence": "the generator-draft engine is not the exact engine whose blast radius D198 priced, so the priced payload cannot be transferred as the whole adoption consequence without further measurement",
            "negative_result_boundary": "a prospective generator correction does not license retroactive rewriting of spent episodes",
            "evidence": [
                _ptr(PACKAGE, "O_options/G_adopt_gen3/preconditions_of_the_rule_now", pre),
                _ptr(READINESS, "E_engine/the_drafted_engine_adds_exactly_the_d198_payload", readiness["E_engine"]["the_drafted_engine_adds_exactly_the_d198_payload"]),
                _ptr(READINESS, "E_engine/rules_the_drafted_engine_adds_beyond_the_payload", readiness["E_engine"]["rules_the_drafted_engine_adds_beyond_the_payload"]),
            ],
        },
        "W_withdraw": {
            "what_a_valid_decision_can_close": "the withdrawal of the design as a candidate of a later registration, as an owner choice rather than as a verdict of the rule",
            "what_the_decision_file_alone_does_not_create": [
                "a false design reading",
                "a removal of the drafts or evidence from history",
                "a measurement supporting withdrawal",
            ],
            "counterfactual_or_reading_consequence": "the rule's design evidence is presently all true, so withdrawal is not forced by the rule even though the owner may choose it",
            "negative_result_boundary": "withdrawal leaves the negative result and the drafts as history rather than erasing them",
            "evidence": [
                _ptr(PACKAGE, "O_options/W_withdraw/evidence_now", package["O_options"]["W_withdraw"]["evidence_now"]),
                _ptr(PACKAGE, "O_options/W_withdraw/requires", package["O_options"]["W_withdraw"]["requires"]),
            ],
        },
    }


def build() -> dict[str, Any]:
    blast = _json(BLAST)
    remediation = _json(REMEDIATION)
    package = _json(PACKAGE)
    readiness = _json(READINESS)
    readiness_protocol = _json(READINESS_PROTOCOL)
    adoption = _json(ADOPTION)
    postanchor = _json(ADOPTION_POSTANCHOR)

    inputs_sha = {}
    missing_inputs = []
    for rel in INPUTS.values():
        p = ROOT / rel
        if p.exists():
            inputs_sha[rel] = _sha(p)
        else:
            missing_inputs.append(rel)

    scenarios = _scenario_table(blast)
    movements = _decision_movements(scenarios)
    candidates = _candidate_table(blast, remediation)
    moved_worlds = blast["moved_worlds"]
    readiness_options = _readiness_by_option(readiness, package)

    false_readings = [
        {"id": k, "statement": readiness_protocol["readings"][k]}
        for k, holds in readiness["readings"].items() if not holds
    ]
    true_readings = [
        {"id": k, "statement": readiness_protocol["readings"][k]}
        for k, holds in readiness["readings"].items() if holds
    ]

    inventory = _inventory(package)
    owner_decision_exists = (ROOT / OWNER_DECISION).exists()
    negative_evidence = [
        _ptr(REMEDIATION, "overall/negative_result_stands", remediation["overall"]["negative_result_stands"]),
        _ptr(REMEDIATION, "overall/honest_retroactive_fixes", remediation["overall"]["honest_retroactive_fixes"]),
        _ptr(BLAST, "verdict/negative_result_stands", blast["verdict"]["negative_result_stands"]),
        _ptr(BLAST, "verdict/row_transform", blast["verdict"]["row_transform"]),
        _ptr(READINESS, "verdict/negative_result_stands", readiness["verdict"]["negative_result_stands"]),
        _ptr(ADOPTION, "decision_by_rule/retroactive_use/verdict", adoption["decision_by_rule"]["retroactive_use"]["verdict"]),
        _ptr(ADOPTION_POSTANCHOR, "decision_by_rule/retroactive_use/verdict", postanchor["decision_by_rule"]["retroactive_use"]["verdict"]),
        _ptr(ADOPTION, "decision_by_rule/src_adoption_now/verdict", adoption["decision_by_rule"]["src_adoption_now"]["verdict"]),
        _ptr(PACKAGE, "artifact_of_record/replaced_here", package["artifact_of_record"]["replaced_here"]),
        _ptr(PACKAGE, "adopted_here", package["adopted_here"]),
    ]
    negative_preserved = (
        remediation["overall"]["negative_result_stands"] is True
        and remediation["overall"]["honest_retroactive_fixes"] == []
        and blast["verdict"]["negative_result_stands"] is True
        and blast["verdict"]["row_transform"] == "not_a_retroactive_fix"
        and readiness["verdict"]["negative_result_stands"] is True
        and adoption["decision_by_rule"]["retroactive_use"]["verdict"] == "reject"
        and postanchor["decision_by_rule"]["retroactive_use"]["verdict"] == "reject"
        and adoption["decision_by_rule"]["src_adoption_now"]["verdict"] == "defer"
        and package["artifact_of_record"]["replaced_here"] is False
        and package["adopted_here"] == []
    )

    packet_rows = [row for row in inventory if row["expected"] == "present" and row["path"] not in {REPORT_REL, DOC_REL}]
    packet_present = all(row["exists"] for row in packet_rows)
    packet_pins_current = all(row.get("matches_owner_package_pin", True) for row in packet_rows)
    no_adoption_decision = (
        not owner_decision_exists
        and package["adopted_here"] == []
        and package["closure"]["checks"]["C7_nothing_is_applied_in_this_tree"] is True
        and not (ROOT / DRAFT_GATE).exists()
    )
    implementation_guard_neutral = all(
        readiness_options[o]["decision_alone_is_guard_neutral"]
        and readiness_options[o]["execution_is_guard_neutral"]
        for o in readiness_options
    )
    d198_transfer = readiness_options["G_adopt_gen3"]["d198_link"]["the_drafted_engine_adds_exactly_the_d198_payload"]

    mechanism_chain = [
        {
            "id": "M1_the_failure_is_reproduced_by_the_frozen_tree",
            "what": "the frozen tree reproduces the seed-521 failure; the consequence analysis starts from a measured failure, not a hypothetical one",
            "evidence": [_ptr(REMEDIATION, "overall/the_frozen_tree_reproduces_the_failure", remediation["overall"]["the_frozen_tree_reproduces_the_failure"])],
        },
        {
            "id": "M2_the_engine_level_payload_is_localized_to_two_registered_worlds",
            "what": f"the priced engine-level correction touches {len(moved_worlds)} registered worlds, seeds {', '.join(sorted(moved_worlds, key=int))}; in each it adds one j100_vs_i155_break finding on the aggregate J100 row",
            "evidence": [
                _ptr(BLAST, "committed_rows/rows_on_a_moved_world", blast["committed_rows"]["rows_on_a_moved_world"])
            ] + [
                _ptr(BLAST, f"moved_worlds/{seed}/payload_is_one_finding_and_the_same_for_every_arm", moved_worlds[seed]["payload_is_one_finding_and_the_same_for_every_arm"])
                for seed in sorted(moved_worlds, key=int)
            ],
        },
        {
            "id": "M3_the_scripted_transform_is_mechanically_exact_but_not_a_retroactive_fix",
            "what": "the clean scripted-row transform matches an amended-engine rerun and preserves the frozen engine findings, yet the verdict of the blast-radius protocol remains not_a_retroactive_fix",
            "evidence": [
                _ptr(BLAST, "conditions/T1_the_transform_gives_the_rerun_on_clean_scripted_rows", blast["conditions"]["T1_the_transform_gives_the_rerun_on_clean_scripted_rows"]),
                _ptr(BLAST, "conditions/T2_every_row_the_transform_touches_holds_the_frozen_engine_findings", blast["conditions"]["T2_every_row_the_transform_touches_holds_the_frozen_engine_findings"]),
                _ptr(BLAST, "conditions/T3_the_locked_pre_pass_gains_the_payload_and_nothing_else", blast["conditions"]["T3_the_locked_pre_pass_gains_the_payload_and_nothing_else"]),
                _ptr(BLAST, "verdict/row_transform", blast["verdict"]["row_transform"]),
            ],
        },
        {
            "id": "M4_the_agent_counterfactual_is_not_identified_because_the_instruction_changes",
            "what": "the locked pre-pass gains the payload, but the instruction an agent reads is not byte-equal under the amended engine; therefore no committed agent episode identifies what an agent would have done",
            "evidence": [
                _ptr(BLAST, "conditions/T4_the_agent_reads_the_same_instruction", blast["conditions"]["T4_the_agent_reads_the_same_instruction"]),
                _ptr(BLAST, "not_measured/0", blast["not_measured"][0]),
            ],
        },
        {
            "id": "M5_the_two_brackets_have_different_registered_consequences",
            "what": "the scripted-only bracket moves the H1 BCa decision even though no engine produces that state; the first-order bracket moves no registered reading while assuming the agents' own findings unchanged, which no run has shown",
            "evidence": [
                _ptr(BLAST, "verdict/registered_readings/S1_scripted_rows_only", blast["verdict"]["registered_readings"]["S1_scripted_rows_only"]),
                _ptr(BLAST, "verdict/registered_readings/S2_first_order", blast["verdict"]["registered_readings"]["S2_first_order"]),
            ],
        },
        {
            "id": "M6_the_generator_draft_engine_is_not_the_priced_engine",
            "what": "the engine produced by the generator drafts does not add exactly the priced D198 payload: it adds at least one rule beyond it, so the priced blast radius does not transfer as the full consequence of G_adopt_gen3",
            "evidence": [
                _ptr(READINESS, "E_engine/the_drafted_engine_adds_exactly_the_d198_payload", readiness["E_engine"]["the_drafted_engine_adds_exactly_the_d198_payload"]),
                _ptr(READINESS, "E_engine/rules_the_drafted_engine_adds_beyond_the_payload", readiness["E_engine"]["rules_the_drafted_engine_adds_beyond_the_payload"]),
            ],
        },
    ]

    adoption_consequences = {
        "artifact_of_record": {
            "file": ADOPTION,
            "design_of_record": adoption["decision_by_rule"]["design_of_record"],
            "retroactive_use": adoption["decision_by_rule"]["retroactive_use"],
            "src_adoption_now": adoption["decision_by_rule"]["src_adoption_now"],
            "preconditions": adoption["preconditions"],
        },
        "postanchor_reading": {
            "file": ADOPTION_POSTANCHOR,
            "design_of_record": postanchor["decision_by_rule"]["design_of_record"],
            "retroactive_use": postanchor["decision_by_rule"]["retroactive_use"],
            "src_adoption_now": postanchor["decision_by_rule"]["src_adoption_now"],
            "preconditions": postanchor["preconditions"],
        },
        "p_patch_build_as_measured_in_the_owner_package": package["O_options"]["P_patch"].get("what_it_returns_as_measured_here"),
        "whole_design_measurements": {
            "world_arm_cells_read_under_both_children": package["W_whole_designs"]["cell_by_cell"]["world_arm_cells_read_under_both_children"],
            "moved_cell_rows": package["W_whole_designs"]["cell_by_cell"]["cells"],
            "cells_whose_loss_differs": package["W_whole_designs"]["cell_by_cell"]["cells_whose_loss_differs"],
            "cells_the_lineage_artifact_predicts": package["W_whole_designs"]["cell_by_cell"]["cells_the_lineage_artifact_predicts"],
            "the_two_sets_and_their_amounts_are_equal": package["W_whole_designs"]["cell_by_cell"]["the_two_sets_and_their_amounts_are_equal"],
            "cells_that_differ_in_anything_but_the_loss": package["W_whole_designs"]["cell_by_cell"]["cells_that_differ_in_anything_but_the_loss"],
            "placebo_child_reads_every_world_as_the_committed_child": package["W_whole_designs"]["placebo"]["placebo_child_reads_every_world_as_the_committed_child"],
        },
    }

    rep = {
        "_schema": SCHEMA,
        "_note": ("Post hoc, exploratory. Generated from committed artifacts only; not registered, "
                  "not an adoption decision, not a recommendation, and not a rerun of any agent. "
                  "The negative result is preserved as a result, not hidden by the consequence analysis."),
        "lane": LANE,
        "decision": DECISION,
        "generated_by": SCRIPT,
        "inputs_sha256": dict(sorted(inputs_sha.items())),
        "missing_inputs": missing_inputs,
        "mechanism": {
            "chain": mechanism_chain,
            "moved_worlds": {
                seed: {
                    "pool": row["pool"],
                    "broken_j100_row": row["cod_agl"],
                    "payload_defect_class": row["payload"]["defect_class"],
                    "payload_citation": row["payload"]["citations"][0],
                    "payload_is_one_finding_and_the_same_for_every_arm": row["payload_is_one_finding_and_the_same_for_every_arm"],
                    "instruction_is_byte_equal_by_env": {k: v["instruction_is_byte_equal"] for k, v in row["envs"].items()},
                    "instruction_lines_added_by_env": {k: len(v["instruction_lines_added"]) for k, v in row["envs"].items()},
                }
                for seed, row in sorted(moved_worlds.items(), key=lambda kv: int(kv[0]))
            },
            "conditions": blast["conditions"],
            "row_counts": {
                "rows_on_a_moved_world": blast["committed_rows"]["rows_on_a_moved_world"],
                "rows_the_transform_touches": blast["committed_rows"]["rows_the_transform_touches"],
                "touched_rows_that_do_not_hold_the_frozen_engine_findings": len(blast["committed_rows"]["touched_rows_that_do_not_hold_the_frozen_engine_findings"]),
                "touched_rows_that_already_cite_the_broken_row": len(blast["committed_rows"]["touched_rows_that_already_cite_the_broken_row"]),
            },
        },
        "counterfactuals": {
            "scenario_rule": {
                "S0_committed": "the merged file as committed; the anchor",
                "S1_scripted_rows_only": "every engine-reading scripted row of a moved world gains the payload; agent rows as committed; no engine produces this state",
                "S2_first_order": "S1 plus the locked pre-pass finding on agent rows, with the agents' own findings held as committed; no run has shown that counterfactual",
            },
            "scenarios": scenarios,
            "decision_movements": movements,
            "decision_fields_that_move": [r for r in movements if r["decision_fields_that_move"]],
            "world_changing_candidates": candidates,
            "adoption_consequences": adoption_consequences,
            "option_consequences": _option_consequences(package, readiness),
        },
        "implementation_readiness": {
            "walk_verdict": readiness["verdict"],
            "readings": readiness["readings"],
            "readings_that_hold": true_readings,
            "readings_that_do_not_hold": false_readings,
            "by_option": readiness_options,
            "implementation_is_guard_neutral": implementation_guard_neutral,
            "rollback_restores_the_work_tree": readiness["readings"]["R4_every_rollback_restores_the_work_tree"],
            "rollback_restores_the_battery": readiness["readings"]["R5_every_rollback_restores_the_battery"],
            "a_superseding_decision_can_be_executed": readiness["readings"]["R7_a_superseding_decision_can_be_executed"],
        },
        "negative_result_preservation": {
            "preserved": negative_preserved,
            "evidence": negative_evidence,
            "what_preservation_means": [
                "the artifact of record is not replaced in this tree",
                "retroactive use is rejected by the committed rule in both the first and post-anchor readings",
                "the row transform is labelled not_a_retroactive_fix",
                "the unmeasured agent counterfactual remains unmeasured",
                "the owner package adopts nothing",
            ],
            "what_would_not_preserve_it": [
                "rewriting a committed row as though the amended engine had produced it",
                "treating S2_first_order as an agent rerun",
                "treating the generator drafts' engine as the engine whose blast radius D198 priced without measuring the extra rules",
                "removing the negative-result wording because a prospective candidate passes its gate",
            ],
        },
        "owner_packet": {
            "decision_file": {
                "path": OWNER_DECISION,
                "exists": owner_decision_exists,
                "written_by": package["owner_decision"]["written_by"],
                "schema": package["owner_decision"]["schema"],
                "options": package["owner_decision"]["options"],
                "template_command": package["owner_decision"]["template"],
                "what_run_does_without_it": package["owner_decision"]["what_run_does_without_it"],
            },
            "artifacts": inventory,
            "artifact_packet_complete_before_this_lane_s_outputs": packet_present,
            "artifact_packet_pins_current": packet_pins_current,
            "exact_execution_interfaces": {
                "decision_template": package["owner_decision"]["template"],
                "run": "uv run python scripts/v3x_seed521_owner_package.py run --option <option>",
                "preflight_make_target": "make seed521-owner-preflight OPTION=<K_keep|P_patch|G_adopt_gen3|W_withdraw>",
                "execute_make_target": "make seed521-owner-execute OPTION=<K_keep|P_patch|G_adopt_gen3|W_withdraw>",
                "status_make_target": "make seed521-owner-status",
                "readiness_check_make_target": "make seed521-owner-readiness-check",
                "owner_check_make_target": "make seed521-owner-check",
            },
        },
        "not_measured": {
            "blast_radius": blast["not_measured"],
            "owner_package": package["not_measured_here"],
            "owner_readiness": readiness["not_measured"],
        },
        "no_adoption_decision": no_adoption_decision,
        "verdict": {
            "negative_result_preserved": negative_preserved,
            "no_adoption_decision": no_adoption_decision,
            "artifact_packet_complete_before_this_lane_s_outputs": packet_present,
            "artifact_packet_pins_current": packet_pins_current,
            "implementation_readiness_walk": readiness["verdict"]["rehearsal"],
            "implementation_is_guard_neutral": implementation_guard_neutral,
            "retroactive_fix_exists": bool(remediation["overall"]["honest_retroactive_fixes"]),
            "d198_prices_transfer_exactly_to_g_adopt_gen3": d198_transfer,
            "state": "exact_owner_packet_current; no adoption decision; negative result preserved" if negative_preserved and no_adoption_decision and packet_present and packet_pins_current else "inspect the failed predicates before use",
        },
    }
    return rep


def render(rep: dict[str, Any]) -> str:
    L: list[str] = []
    a = L.append
    a("# Seed 521: decision-consequence science (post hoc, exploratory)")
    a("")
    a(f"Generated by `{SCRIPT} build` from `{REPORT_REL}`; do not edit. This is not an adoption decision, not a recommendation, not registered, and not an agent rerun. It reads the committed remediation, blast-radius, owner-package, owner-rehearsal and readiness artifacts and states their consequences exactly. The negative result stays visible.")
    a("")
    a("## 1. Verdict")
    a("")
    v = rep["verdict"]
    a(f"- state: `{v['state']}`")
    a(f"- negative result preserved: {_yes(v['negative_result_preserved'])}")
    a(f"- no adoption decision in this tree: {_yes(v['no_adoption_decision'])}")
    a(f"- owner artifact packet complete before this lane's outputs: {_yes(v['artifact_packet_complete_before_this_lane_s_outputs'])}")
    a(f"- owner-package pins current at the bytes inventoried here: {_yes(v['artifact_packet_pins_current'])}")
    a(f"- implementation walk: `{v['implementation_readiness_walk']}`; guard-neutral: {_yes(v['implementation_is_guard_neutral'])}")
    a(f"- an honest retroactive fix exists in the remediation measurement: {_yes(v['retroactive_fix_exists'])}")
    a(f"- the priced D198 payload transfers exactly to `G_adopt_gen3`: {_yes(v['d198_prices_transfer_exactly_to_g_adopt_gen3'])}")
    a("")
    a("## 2. Blast-radius mechanism")
    a("")
    a("| Link | What the committed evidence says |")
    a("|---|---|")
    for row in rep["mechanism"]["chain"]:
        ev = "; ".join(f"`{e['file']}` `{e['path']}` = `{json.dumps(e['value'], sort_keys=True)}`" for e in row["evidence"])
        a(f"| `{row['id']}` | {row['what']} Evidence: {ev} |")
    a("")
    mw = rep["mechanism"]["moved_worlds"]
    a("| Seed | Pool | Broken aggregate J100 row | Payload | Same finding for every arm | Agent instruction byte-equal |")
    a("|---|---|---|---|---|---|")
    for seed, row in mw.items():
        instr = ", ".join(f"`{k}`: {_yes(x)}" for k, x in sorted(row["instruction_is_byte_equal_by_env"].items()))
        a(f"| {seed} | `{row['pool']}` | `{row['broken_j100_row']}` | `{row['payload_defect_class']}` citing `{row['payload_citation']['record']}` `{row['payload_citation']['key']}` | {_yes(row['payload_is_one_finding_and_the_same_for_every_arm'])} | {instr} |")
    a("")
    rc = rep["mechanism"]["row_counts"]
    a(f"Committed rows on a moved world: {sum(rc['rows_on_a_moved_world'].values()) if isinstance(rc['rows_on_a_moved_world'], dict) else rc['rows_on_a_moved_world']}; rows the transform touches: {sum(rc['rows_the_transform_touches'].values()) if isinstance(rc['rows_the_transform_touches'], dict) else rc['rows_the_transform_touches']}; touched rows missing the frozen engine findings: {rc['touched_rows_that_do_not_hold_the_frozen_engine_findings']}; touched rows already citing the broken row: {rc['touched_rows_that_already_cite_the_broken_row']}.")
    a("")
    a("## 3. Counterfactual and adoption consequences")
    a("")
    a("### 3.1 The registered analysis under the row-transform brackets")
    a("")
    a("These are scenario recomputations of committed rows. `S1_scripted_rows_only` is not producible by one engine, and `S2_first_order` is not an agent rerun; both are brackets.")
    a("")
    a("| Scenario | Hypothesis | Rows moved | Verdict | Primary decision | BCa decision | Point | CI 95% | perm p |")
    a("|---|---|---|---|---|---|---|---|---|")
    for sc_name, sc in rep["counterfactuals"]["scenarios"].items():
        for h, row in sc["hypotheses"].items():
            a(f"| `{sc_name}` | {h} | {sc['rows_moved_in_the_merged_file']} | {row['verdict']} | {row['primary_decision']} | {row['bca_decision']} | {_fmt_money(row['point'])} | {_fmt_ci(row['ci95'])} | {_fmt_p(row['perm_p'])} |")
    a("")
    movers = rep["counterfactuals"]["decision_fields_that_move"]
    if movers:
        a("Decision fields that differ from `S0_committed`:")
        a("")
        for row in movers:
            bits = []
            for field, change in row["decision_fields_that_move"].items():
                bits.append(f"{field}: `{change['S0_committed']}` → `{change[row['scenario']]}`")
            a(f"- {row['hypothesis']}, `{row['scenario']}`: " + "; ".join(bits))
    else:
        a("No decision field differs from `S0_committed`.")
    a("")
    a("### 3.2 World-changing candidates and the cost of a counterfactual")
    a("")
    a("| Candidate | Worlds changed (v22 / v22_subtle) | Engine-reading rows | Engine-blind rows | Agent episodes that would be new provider runs | Hypotheses with an agent cell on a changed world | Prospective verdict | Retroactive verdict |")
    a("|---|---|---|---|---|---|---|---|")
    for name, row in rep["counterfactuals"]["world_changing_candidates"].items():
        worlds = row["registered_worlds_changed"]
        hyps = ", ".join(row["hypotheses_with_an_agent_cell_on_a_changed_world"]) or "none"
        rows = row["committed_rows_on_changed_worlds"]
        a(f"| `{name}` | {worlds['v22']} / {worlds['v22_subtle']} | {rows.get('engine_reading', 0)} | {rows.get('engine_blind', 0)} | {rows.get('agent', 0)} | {hyps} | {row['prospective_verdict']} | {row['retroactive_verdict']} |")
    a("")
    a("A scripted row can be rebuilt by a program. An agent episode cannot: rerunning it is a new provider episode on a spent seed, not the missing counterfactual episode.")
    a("")
    a("### 3.3 What the adoption rule already returns")
    a("")
    ac = rep["counterfactuals"]["adoption_consequences"]
    a("| Artifact | Design of record | Retroactive use | Evidence reading behind retroactive use | Src adoption now | Unmet preconditions |")
    a("|---|---|---|---|---|---|")
    for key in ("artifact_of_record", "postanchor_reading"):
        row = ac[key]
        unmet = ", ".join(f"`{x}`" for x in row["src_adoption_now"]["preconditions_unmet"]) or "none"
        evidence_reading = row["retroactive_use"].get("on_evidence", "")
        a(f"| `{row['file']}` | {row['design_of_record']['verdict']} | {row['retroactive_use']['verdict']} | {evidence_reading} | {row['src_adoption_now']['verdict']} | {unmet} |")
    a("")
    wd = ac["whole_design_measurements"]
    a(f"The owner package's whole-design measurement reads {wd['world_arm_cells_read_under_both_children']} generator/engine cells under both children. Loss differs in {_count(wd['cells_whose_loss_differs'])} cells; the lineage artifact predicts {_count(wd['cells_the_lineage_artifact_predicts'])}; the two sets and amounts are equal: {_yes(wd['the_two_sets_and_their_amounts_are_equal'])}. Cells differing in anything but loss: {_count(wd['cells_that_differ_in_anything_but_the_loss'])}. The placebo child reads every world as the committed child: {_yes(wd['placebo_child_reads_every_world_as_the_committed_child'])}.")
    pp = ac["p_patch_build_as_measured_in_the_owner_package"]
    if pp:
        a(f" The build `P_patch` would produce equals `ADOPTION_POSTANCHOR.json` in every block: {_yes(pp['every_block_equals_ADOPTION_POSTANCHOR'])}; verdicts differing from the artifact of record: {len(pp['verdicts_that_differ_from_the_artifact_of_record'])}.")
    a("")
    a("### 3.4 What a decision closes, and what no decision file creates")
    a("")
    a("This matrix is a cross-artifact consequence reading, not a recommendation. The act of deciding and the evidence required by a design are different things.")
    a("")
    for opt, row in rep["counterfactuals"]["option_consequences"].items():
        a(f"#### `{opt}`")
        a("")
        a(f"- can close: {row['what_a_valid_decision_can_close']}")
        a("- the decision file alone does not create:")
        for x in row["what_the_decision_file_alone_does_not_create"]:
            a(f"  - {x}")
        if row.get("precondition_evidence_gaps_the_file_does_not_create"):
            a("- objective precondition gaps outside the file:")
            for gap in row["precondition_evidence_gaps_the_file_does_not_create"]:
                a(f"  - `{gap['precondition']}` holds now: {_yes(gap['holds_now'])} — {gap['why']}")
        a(f"- consequence for readings or counterfactuals: {row['counterfactual_or_reading_consequence']}")
        a(f"- negative-result boundary: {row['negative_result_boundary']}")
        a("- evidence: " + "; ".join(f"`{e['file']}` `{e['path']}` = `{json.dumps(e['value'], sort_keys=True)}`" for e in row["evidence"]))
        a("")
    a("## 4. Implementation readiness and consequences")
    a("")
    ir = rep["implementation_readiness"]
    a(f"The readiness walk is `{ir['walk_verdict']['rehearsal']}`, but it is not guard-neutral. A valid owner decision is itself a state change the negative guards can see; that is a consequence to plan for, not a defect hidden by this ledger.")
    a("")
    a("| Reading | Holds | Meaning |")
    a("|---|---|---|")
    for row in ir["readings_that_hold"] + ir["readings_that_do_not_hold"]:
        a(f"| `{row['id']}` | {_yes(rep['implementation_readiness']['readings'][row['id']])} | {row['statement']} |")
    a("")
    a("| Option | Decision alone guard-neutral | Execution guard-neutral | Touches `src/` when carried out | Pinning tracked files | Checks moving once decided | Checks moving once carried out | Way back rehearsed |")
    a("|---|---|---|---|---|---|---|---|")
    for opt, row in ir["by_option"].items():
        checks_dec = len(row["battery_entries_that_move_once_decided"])
        checks_exec = len(row["all_battery_entries_that_move_once_carried_out"])
        way = ", ".join(f"`{x}`" for x in row["way_back_states"]) or "none"
        a(f"| `{opt}` | {_yes(row['decision_alone_is_guard_neutral'])} | {_yes(row['execution_is_guard_neutral'])} | {_yes(row['touches_src_once_carried_out'])} | {row['tracked_files_that_pin_a_changed_file_count']} | {checks_dec} | {checks_exec} | {way} |")
    a("")
    for opt, row in ir["by_option"].items():
        a(f"### `{opt}`")
        a("")
        a(row["what"])
        a("")
        a("Requires:")
        for x in row["requires"]:
            a(f"- {x}")
        if row["forward_transcript"]:
            a("")
            a("Forward transcript (generated from the owner package, not executed here):")
            for x in row["forward_transcript"]:
                a(f"- `{x}`" if x.startswith(("uv ", "make ", "git ")) else f"- {x}")
        if row["rollback_transcript"]:
            a("")
            a("Rollback transcript:")
            for x in row["rollback_transcript"]:
                a(f"- `{x}`" if x.startswith(("uv ", "make ", "git ")) else f"- {x}")
        if row["verify_transcript"]:
            a("")
            a("Verify transcript:")
            for x in row["verify_transcript"]:
                a(f"- `{x}`" if x.startswith(("uv ", "make ", "git ")) else f"- {x}")
        a("")
        detail = (f"Files differing once decided: {len(row['files_that_differ_once_decided'])}; "
                  "files differing once carried out, by state: "
                  + "; ".join(f"`{s}` {len(files)}" for s, files in row["files_that_differ_once_carried_out"].items()))
        if row["battery_entries_that_move_once_decided"]:
            detail += "; checks moving once decided: " + ", ".join(f"`{x}`" for x in row["battery_entries_that_move_once_decided"])
        if row["all_battery_entries_that_move_once_carried_out"]:
            detail += "; checks moving once carried out: " + ", ".join(f"`{x}`" for x in row["all_battery_entries_that_move_once_carried_out"])
        if row.get("guards_it_trips_by_design"):
            detail += "; guards it trips by design: " + ", ".join(f"`{x}`" for x in row["guards_it_trips_by_design"])
        if row.get("reverse_apply_is_a_clean_rollback") is False:
            detail += "; reverse-apply is not the clean rollback: use the rehearsed checkout/clean path"
        if row.get("d198_link"):
            detail += f"; D198 payload transfer exact: {_yes(row['d198_link']['the_drafted_engine_adds_exactly_the_d198_payload'])}"
        a(detail)
        a("")
    a("## 5. Negative-result preservation")
    a("")
    nr = rep["negative_result_preservation"]
    a(f"Preserved: {_yes(nr['preserved'])}. Preservation means these exact properties, all read from committed artifacts:")
    for x in nr["what_preservation_means"]:
        a(f"- {x}")
    a("")
    a("| Evidence | Value |")
    a("|---|---|")
    for e in nr["evidence"]:
        a(f"| `{e['file']}` `{e['path']}` | `{json.dumps(e['value'], sort_keys=True)}` |")
    a("")
    a("What would not preserve it:")
    for x in nr["what_would_not_preserve_it"]:
        a(f"- {x}")
    a("")
    a("## 6. Exact artifacts the owner needs")
    a("")
    op = rep["owner_packet"]
    df = op["decision_file"]
    a(f"The decision file is `{df['path']}`; exists now: {_yes(df['exists'])}. It is written by {df['written_by']}; schema `{df['schema']}`. Options: " + ", ".join(f"`{x}`" for x in df["options"]) + f". Without it, `run` {df['what_run_does_without_it']}.")
    a("")
    a("| Artifact | Exists | sha256 | Owner-package pin match | Role | Use |")
    a("|---|---|---|---|---|---|")
    for row in op["artifacts"]:
        sha = row.get("sha256", "")
        short = f"`{sha}`" if sha else ""
        exists = "generated by this lane" if row.get("self_generated") else _yes(row["exists"])
        pin = "" if "matches_owner_package_pin" not in row else _yes(row["matches_owner_package_pin"])
        a(f"| `{row['path']}` | {exists} | {short} | {pin} | {row['role']} | {row['use']} |")
    a("")
    a("Exact execution interfaces, listed not run:")
    for name, cmd in op["exact_execution_interfaces"].items():
        a(f"- {name}: `{cmd}`")
    a("")
    a("## 7. Not measured")
    a("")
    for source, rows in rep["not_measured"].items():
        a(f"From `{source}`:")
        for x in rows:
            a(f"- {x}")
        a("")
    a("## 8. Boundary")
    a("")
    a("No owner decision is written here; no option is chosen; no patch is applied; no artifact of record is replaced; no agent, provider, network or world build is run. The correct use of this ledger is to make the consequences visible before a person writes the owner file. It does not tell the person which file to write.")
    a("")
    return "\n".join(L)


def check() -> list[str]:
    rep = build()
    problems: list[str] = []
    if not REPORT.exists():
        problems.append(f"{REPORT_REL} is not committed")
    elif REPORT.read_text() != _canon(rep):
        problems.append(f"{REPORT_REL} is not what the script writes now")
    if not DOC.exists():
        problems.append(f"{DOC_REL} is not committed")
    elif DOC.read_text() != render(rep):
        problems.append(f"{DOC_REL} is not what the script writes now")
    if rep["missing_inputs"]:
        problems.append("missing inputs: " + ", ".join(rep["missing_inputs"]))
    if not rep["verdict"]["negative_result_preserved"]:
        problems.append("the negative-result preservation predicates do not hold")
    if not rep["verdict"]["no_adoption_decision"]:
        problems.append("an owner decision, adoption or draft application is present; this pre-decision report is stale")
    if not rep["verdict"]["artifact_packet_complete_before_this_lane_s_outputs"]:
        problems.append("the owner artifact packet is incomplete")
    if not rep["verdict"]["artifact_packet_pins_current"]:
        problems.append("an artifact byte no longer matches the owner package pin")
    if rep["counterfactuals"]["adoption_consequences"]["artifact_of_record"]["retroactive_use"]["verdict"] != "reject":
        problems.append("the artifact of record no longer rejects retroactive use")
    if rep["implementation_readiness"]["implementation_is_guard_neutral"]:
        problems.append("the report says implementation is guard-neutral, contradicting the readiness walk it reads")
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("cmd", choices=("build", "check"))
    args = ap.parse_args(argv)
    if args.cmd == "build":
        rep = build()
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        REPORT.write_text(_canon(rep))
        DOC.write_text(render(rep))
        print(f"wrote {REPORT_REL} and {DOC_REL}")
        return 0
    problems = check()
    for p in problems:
        print("FAIL:", p)
    print(f"seed521-decision-consequence-check: {len(problems)} problem(s)")
    return 2 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
