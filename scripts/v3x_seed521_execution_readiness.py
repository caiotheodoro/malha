"""Seed 521: owner execution readiness, after the wave-16 consequence ledger.

    python scripts/v3x_seed521_execution_readiness.py build
    python scripts/v3x_seed521_execution_readiness.py check
    python scripts/v3x_seed521_execution_readiness.py render

Post hoc, exploratory, and not an owner decision. This program reads committed
artifacts only. It writes one generated execution-readiness packet with four
machine-checked parts:

  I  the exact patch, application and reversion inventory rehearsed for each
     owner option;
  R  a guard-neutral repair plan for the check movements the rehearsal found;
  M  the missing-evidence matrix: what a valid owner file would not create;
  C  the consequences, each tied to evidence pointers resolved again by check.

The plan is a plan. It applies no patch, edits no guard, chooses no option,
writes no owner file, builds no world and runs no agent. It does not invent the
unmeasured agent counterfactual: every row that needs an agent says so as a
missing-evidence row. The negative result is copied from the committed evidence
and cannot be removed by any repair row here.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = "scripts/v3x_seed521_execution_readiness.py"
SCHEMA = "malha-seed521-execution-readiness-1"
LANE = "seed521-owner-implementation-readiness"
DECISION = "D239"  # the lane's number; the integration may renumber it
OUT_DIR = ROOT / "results" / "v3x_seed521" / "execution_readiness"
REPORT = OUT_DIR / "REPORT.json"
DOC = ROOT / "docs" / "V3X_SEED521_EXECUTION_READINESS.md"
REPORT_REL = "results/v3x_seed521/execution_readiness/REPORT.json"
DOC_REL = "docs/V3X_SEED521_EXECUTION_READINESS.md"

CONSEQUENCE = "results/v3x_seed521/decision_consequence/REPORT.json"
READINESS = "results/v3x_seed521/owner_readiness/REPORT.json"
READINESS_PROTOCOL = "results/v3x_seed521/owner_readiness/PROTOCOL.json"
PACKAGE = "results/v3x_seed521/OWNER_PACKAGE.json"
REHEARSAL = "results/v3x_seed521/OWNER_REHEARSAL.json"
BLAST = "results/v3x_seed521/blast_radius/REPORT.json"
REMEDIATION = "results/v3x_seed521/remediation/REPORT.json"
ADOPTION = "results/v3x_seed521/ADOPTION.json"
ADOPTION_POSTANCHOR = "results/v3x_seed521/ADOPTION_POSTANCHOR.json"
OWNER_DECISION = "migration/seed521_owner/OWNER_DECISION.json"

P_PATCH = "migration/adoption_revenue_draft/v3x_adoption.patch"
G_SRC_PATCH = "migration/gen3_draft/src.patch"
G_GATE_PATCH = "migration/gen3_draft/gate.patch"
G_PINNED_TESTS = "migration/gen3_draft/PINNED_TESTS.json"
P_PROTOCOL_DRAFT = "migration/seed521_owner/ADOPTION_CORRECTED_PROTOCOL.draft.json"
P_PROTOCOL_OUT = "results/v3x_seed521/ADOPTION_CORRECTED_PROTOCOL.json"
ADOPTION_SCRIPT = "scripts/v3x_adoption.py"
DRAFT_GATE = "src/malha/forge/gate.py"

INPUTS = {
    "decision_consequence": CONSEQUENCE,
    "owner_readiness": READINESS,
    "owner_readiness_protocol": READINESS_PROTOCOL,
    "owner_package": PACKAGE,
    "owner_rehearsal": REHEARSAL,
    "blast_radius": BLAST,
    "remediation": REMEDIATION,
    "adoption_artifact_of_record": ADOPTION,
    "adoption_postanchor_reading": ADOPTION_POSTANCHOR,
    "p_patch": P_PATCH,
    "g_src_patch": G_SRC_PATCH,
    "g_gate_patch": G_GATE_PATCH,
    "g_pinned_tests": G_PINNED_TESTS,
    "p_protocol_draft": P_PROTOCOL_DRAFT,
}

OPTIONS = ("K_keep", "P_patch", "G_adopt_gen3", "W_withdraw")
STATE_PREFIX = {"K_keep": "K", "P_patch": "P", "G_adopt_gen3": "G", "W_withdraw": "W"}
PATCHES = {
    "K_keep": [],
    "W_withdraw": [],
    "P_patch": [P_PATCH],
    "G_adopt_gen3": [G_SRC_PATCH, G_GATE_PATCH],
}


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


def _canon(obj: Any) -> str:
    return json.dumps(obj, indent=1, sort_keys=True) + "\n"


def _yes(x: bool) -> str:
    return "yes" if x else "no"


def patch_targets(rel: str) -> list[str]:
    """Files a unified diff writes, read from its +++ and diff -ruN headers."""
    text = (ROOT / rel).read_text()
    out = []
    for line in text.splitlines():
        if line.startswith("+++ b/"):
            out.append(line[6:])
            continue
        m = re.match(r"diff \S+ a/(\S+) b/(\S+)", line)
        if m:
            out.append(m.group(2))
    return sorted({x for x in out if x != "/dev/null"})


def _state_rows(readiness: dict[str, Any], option: str) -> dict[str, Any]:
    prefix = STATE_PREFIX[option]
    states = readiness["W_walk"]["states"]
    return {name: row for name, row in sorted(states.items()) if name.startswith(prefix)}


def _changed_union(row: dict[str, Any]) -> list[str]:
    out = set(row.get("files_that_differ_once_decided", []))
    for files in row.get("files_that_differ_once_carried_out", {}).values():
        out.update(files)
    return sorted(out)


def inventory(readiness: dict[str, Any], package: dict[str, Any]) -> dict[str, Any]:
    """I: exact patches, application transcripts and rehearsed ways back."""
    pins = package.get("sha256", {})
    rehearsal_pins = _json(REHEARSAL).get("sha256", {})
    by_option = {}
    for opt in OPTIONS:
        row = readiness["O_options"][opt]
        states = _state_rows(readiness, opt)
        patch_rows = []
        for patch in PATCHES[opt]:
            p = ROOT / patch
            patch_rows.append({
                "path": patch,
                "exists": p.exists(),
                "sha256": _sha(p) if p.exists() else None,
                "owner_package_pin_sha256": pins.get(patch),
                "matches_owner_package_pin": bool(p.exists() and pins.get(patch) == _sha(p)),
                "owner_rehearsal_pin_sha256": rehearsal_pins.get(patch),
                "matches_owner_rehearsal_pin": bool(p.exists() and rehearsal_pins.get(patch) == _sha(p)),
                "target_files": patch_targets(patch),
                "applied_by": "the guarded owner execution path only",
                "reverse_before_commit": "the guarded rollback path of the same option",
                "reverse_after_commit": "git revert of the commit that applied it; never a rewrite of history",
            })
        if opt == "P_patch":
            patch_rows.append({
                "path": P_PROTOCOL_DRAFT,
                "exists": (ROOT / P_PROTOCOL_DRAFT).exists(),
                "sha256": _sha(ROOT / P_PROTOCOL_DRAFT),
                "owner_package_pin_sha256": pins.get(P_PROTOCOL_DRAFT),
                "matches_owner_package_pin": pins.get(P_PROTOCOL_DRAFT) == _sha(ROOT / P_PROTOCOL_DRAFT),
                "owner_rehearsal_pin_sha256": rehearsal_pins.get(P_PROTOCOL_DRAFT),
                "matches_owner_rehearsal_pin": rehearsal_pins.get(P_PROTOCOL_DRAFT) == _sha(ROOT / P_PROTOCOL_DRAFT),
                "target_files": [P_PROTOCOL_OUT],
                "applied_by": "copied to its committed protocol name only inside the P_patch transcript",
                "reverse_before_commit": "remove the uncommitted protocol output with the guarded rollback state",
                "reverse_after_commit": "git revert of the protocol/script commit; never a rewrite of history",
            })
        state_inventory = {}
        for name, st in states.items():
            state_inventory[name] = {
                "reached_by": st["reached_by"],
                "d162_state": st["d162_state"],
                "work_tree_equals_that_of": st["work_tree_equals_that_of"],
                "differs_from_the_base_commit": st["differs_from_the_base_commit"],
                "battery_entries_that_differ_from_S0": st["battery_entries_that_differ_from_S0"],
                "battery_entries_that_write_the_work_tree": st["battery_entries_that_write_the_work_tree"],
            }
        by_option[opt] = {
            "what": row.get("what", "the owner option exactly as the implementation-readiness walk rehearsed it"),
            "requires": package["O_options"][opt].get("requires", []),
            "patches": patch_rows,
            "forward_transcript": package["O_options"][opt]["forward"],
            "rollback_transcript": package["O_options"][opt]["rollback"],
            "verify_transcript": package["O_options"][opt]["verify"],
            "rehearsed": package["O_options"][opt]["rehearsed"],
            "guarded_owner_interface": {
                "entry_lines": f"uv run python scripts/v3x_seed521_owner_rehearsal.py entry-lines --option {opt}",
                "preflight_forward": f"uv run python scripts/v3x_seed521_owner_rehearsal.py preflight --option {opt}",
                "execute_forward": f"uv run python scripts/v3x_seed521_owner_rehearsal.py execute --option {opt}",
                "preflight_rollback": (f"uv run python scripts/v3x_seed521_owner_rehearsal.py preflight --option {opt} --rollback"
                                       if opt in ("P_patch", "G_adopt_gen3") else None),
                "execute_rollback": (f"uv run python scripts/v3x_seed521_owner_rehearsal.py execute --option {opt} --rollback"
                                     if opt in ("P_patch", "G_adopt_gen3") else None),
                "rollback_where_no_patch_exists": "a later dated entry",
                "the_d162_run_command_is_not_the_copyable_execution_interface": True,
            },
            "way_back_states": row["way_back"],
            "states": state_inventory,
            "files_changed_by_decision_or_execution": _changed_union(row),
            "sealed_result_files_that_differ": row["sealed_result_files_that_differ"],
            "rollback_restores_the_rehearsed_work_tree": readiness["readings"][
                "R4_every_rollback_restores_the_work_tree"],
            "rollback_restores_the_check_battery": readiness["readings"][
                "R5_every_rollback_restores_the_battery"],
        }
    return {
        "what": ("the exact patches, commands, rehearsal states, changed files and ways back "
                 "recorded by the committed owner package and implementation-readiness walk"),
        "by_option": by_option,
        "run_execute_boundary": {
            "what": "the D162 package transcript names `run`; D174 rehearsed `execute` as the guarded interface",
            "execute_controls": _ptr(REHEARSAL, "E_run_and_execute/summary/execute/controls",
                                     _json(REHEARSAL)["E_run_and_execute"]["summary"]["execute"]["controls"]),
            "execute_controls_accepted": _ptr(REHEARSAL, "E_run_and_execute/summary/execute/controls_accepted",
                                              _json(REHEARSAL)["E_run_and_execute"]["summary"]["execute"]["controls_accepted"]),
            "execute_attacks": _ptr(REHEARSAL, "E_run_and_execute/summary/execute/attacks",
                                    _json(REHEARSAL)["E_run_and_execute"]["summary"]["execute"]["attacks"]),
            "execute_attacks_refused": _ptr(REHEARSAL, "E_run_and_execute/summary/execute/attacks_refused",
                                            _json(REHEARSAL)["E_run_and_execute"]["summary"]["execute"]["attacks_refused"]),
            "run_attacks": _ptr(REHEARSAL, "E_run_and_execute/summary/run/attacks",
                                _json(REHEARSAL)["E_run_and_execute"]["summary"]["run"]["attacks"]),
            "run_attacks_refused": _ptr(REHEARSAL, "E_run_and_execute/summary/run/attacks_refused",
                                        _json(REHEARSAL)["E_run_and_execute"]["summary"]["run"]["attacks_refused"]),
        },
        "no_patch_is_applied_by_this_packet": True,
    }


def _common_decision_failures(readiness: dict[str, Any]) -> list[str]:
    rows = [readiness["O_options"][o]["battery_entries_that_move_once_decided"] for o in OPTIONS]
    return sorted(set.intersection(*(set(x) for x in rows)))


def repair_plan(readiness: dict[str, Any], consequence: dict[str, Any]) -> dict[str, Any]:
    """R: repairs that preserve or strengthen refusals; none is applied here."""
    common = _common_decision_failures(readiness)
    p_moves = sorted(set(consequence["implementation_readiness"]["by_option"]["P_patch"]["all_battery_entries_that_move_once_carried_out"]))
    g_moves = sorted(set(consequence["implementation_readiness"]["by_option"]["G_adopt_gen3"]["all_battery_entries_that_move_once_carried_out"]))
    rows = [
        {
            "id": "GR1_owner_state_sensitive_checks",
            "trigger": "a real owner file or a later entry exists",
            "observed_in": common,
            "problem": ("the committed tests encode the pre-decision state literally; a valid decision, "
                        "a withdrawal and even a reverted rehearsal state are read as test failures"),
            "planned_repair": [
                "introduce one explicit owner-state reader distinguishing absent, live, withdrawn and superseded decisions",
                "update the owner-package and owner-rehearsal tests to assert consistency with that state rather than the unconditional pre-decision state",
                "keep every attack case and every byte-pin refusal; add cases for withdrawn and superseded decisions instead of deleting the pre-decision control",
            ],
            "guard_neutral_invariants": {
                "requires_a_real_owner_entry_first": True,
                "deletes_assertions": False,
                "weakens_preflight_or_execute_refusals": False,
                "rewrites_decision_history": False,
                "changes_frozen_src_or_sealed_inputs": False,
            },
            "status": "planned_not_implemented",
        },
        {
            "id": "GR2_p_patch_protocol_and_lineage_repointing",
            "trigger": "P_patch is chosen and its script/protocol commit exists",
            "observed_in": p_moves,
            "problem": ("the corrected script intentionally invalidates pins of the first adoption protocol, "
                        "the lineage check and the owner rehearsal; those refusals are correct pre-patch guards, "
                        "not noise"),
            "planned_repair": [
                "commit the corrected protocol before any corrected build, exactly as the P_patch transcript states",
                "build the corrected artifact under its new name while preserving ADOPTION.json byte-for-byte as the artifact of record",
                "write post-patch lineage, package and rehearsal artifacts under new names that pin both the old immutable artifact and the corrected artifact",
                "re-point checks only to that versioned pair; retirement of a pre-patch check requires a replacement check that still refuses silent drift",
            ],
            "guard_neutral_invariants": {
                "requires_a_real_owner_entry_first": True,
                "deletes_assertions": False,
                "weakens_preflight_or_execute_refusals": False,
                "rewrites_decision_history": False,
                "changes_frozen_src_or_sealed_inputs": False,
            },
            "status": "planned_not_implemented",
        },
        {
            "id": "GR3_generator_frozen_base_accounting",
            "trigger": "G_adopt_gen3 is chosen, applied, committed or reverted in real history",
            "observed_in": [x for x in g_moves if "frozen" in x or "revenue-field" in x],
            "problem": ("the frozen gate correctly reports both the authorized edit and later revert commits as "
                        "touches of frozen paths; byte equality after a revert does not erase the touch"),
            "planned_repair": [
                "the owner entry must authorize the exact patch hashes before application",
                "carry out the evidence the option requires at the adopting head",
                "only after the resulting state is chosen and integrated, append a new frozen-base record describing that state; never edit the gate or rewrite an old base",
                "if the path is reverted, the base append still names the reverted final state rather than pretending no touch occurred",
            ],
            "guard_neutral_invariants": {
                "requires_a_real_owner_entry_first": True,
                "deletes_assertions": False,
                "weakens_preflight_or_execute_refusals": False,
                "rewrites_decision_history": False,
                "changes_frozen_src_or_sealed_inputs": "only through the already pinned owner-authorized patches, never as a repair side effect",
            },
            "status": "planned_not_implemented",
        },
        {
            "id": "GR4_engine_measurement_staleness_representation",
            "trigger": "the generator or oracle under src/ changes",
            "observed_in": [x for x in g_moves if x not in ("frozen_base gate", "revenue-field-no-adoption")],
            "problem": ("blast-radius, remediation, adoption and lineage artifacts are measurements of the frozen "
                        "engine; after adoption their checks correctly report stale inputs"),
            "planned_repair": [
                "preserve the frozen-engine measurements byte-for-byte",
                "write post-adoption measurements under new artifact names and protocols rather than overwriting the frozen-engine evidence",
                "make checks version-aware: the pre-adoption artifact must remain immutable and the post-adoption artifact must separately be current",
                "do not use the D198 row transform as a substitute for new agent episodes where the instruction changed",
            ],
            "guard_neutral_invariants": {
                "requires_a_real_owner_entry_first": True,
                "deletes_assertions": False,
                "weakens_preflight_or_execute_refusals": False,
                "rewrites_decision_history": False,
                "changes_frozen_src_or_sealed_inputs": False,
            },
            "status": "planned_not_implemented",
        },
        {
            "id": "GR5_battery_side_effect_isolation",
            "trigger": "independent of option; exposed by R9 in the readiness walk",
            "observed_in": sorted({k for st in readiness["W_walk"]["states"].values()
                                   for k in st["battery_entries_that_write_the_work_tree"]}),
            "problem": ("some battery entries write the work tree when a decision file names a draft; the walk "
                        "restores the tree, but the entries themselves are not side-effect free"),
            "planned_repair": [
                "move patch-application assertions in tests onto temporary copies or restore the original bytes in a finally block",
                "keep the assertions themselves and add a post-test tree-equality assertion",
                "rerun the readiness battery only after the owner-state repairs so the measurement is not mistaken for a decision",
            ],
            "guard_neutral_invariants": {
                "requires_a_real_owner_entry_first": False,
                "deletes_assertions": False,
                "weakens_preflight_or_execute_refusals": False,
                "rewrites_decision_history": False,
                "changes_frozen_src_or_sealed_inputs": False,
            },
            "status": "planned_not_implemented",
        },
    ]
    invariant_keys = sorted(rows[0]["guard_neutral_invariants"])
    for row in rows:
        if sorted(row["guard_neutral_invariants"]) != invariant_keys:
            raise AssertionError("repair rows do not carry the same invariant keys")
    return {
        "what": ("a conditional repair plan for the guard and test movements measured in the rehearsal; "
                 "guard-neutral means no refusal is weakened, no assertion is deleted, no history is rewritten "
                 "and no frozen input is edited as a side effect"),
        "repairs": rows,
        "all_repairs_guard_neutral_as_stated": all(
            not r["guard_neutral_invariants"]["deletes_assertions"]
            and not r["guard_neutral_invariants"]["weakens_preflight_or_execute_refusals"]
            and not r["guard_neutral_invariants"]["rewrites_decision_history"]
            for r in rows),
        "none_is_applied_here": True,
    }


def missing_evidence(consequence: dict[str, Any], readiness: dict[str, Any]) -> dict[str, Any]:
    """M: a matrix of evidence an owner file does not conjure into existence."""
    rows = []

    def add(row_id, blocks, current_state, evidence_item, closes_when, evidence,
            creates=False, why_absent_or_not_created=None):
        row = {
            "id": row_id,
            "blocks": blocks,
            "current_state": current_state,
            "evidence_item": evidence_item,
            "closes_when": closes_when,
            "owner_decision_file_alone_creates_it": creates,
            "evidence": evidence,
        }
        if why_absent_or_not_created is not None:
            row["why_absent_or_not_created"] = why_absent_or_not_created
        rows.append(row)

    add("ME01_owner_decision_file", list(OPTIONS), "missing",
        "the owner's written decision file",
        "a person writes the owner file with the printed template and commits it with its dated entry",
        [_ptr(CONSEQUENCE, "owner_packet/decision_file/exists",
              consequence["owner_packet"]["decision_file"]["exists"])])
    add("ME02_owner_entry_binding", list(OPTIONS), "missing",
        "the dated entry binding the option, package, owner file and patch hashes",
        "the dated entry carries the exact lines printed for the chosen option",
        [_ptr(CONSEQUENCE, "owner_packet/decision_file/template_command",
              consequence["owner_packet"]["decision_file"]["template_command"])])

    oc = consequence["counterfactuals"]["option_consequences"]
    precondition_closure = {
        "P2_registration_naming_disjoint_seeds": "a registration naming disjoint seeds exists and is attested where the owner file requires",
        "P3_noisy_scans_gated": "gated mild_scan and noisy_scan worlds of the draft generator exist",
        "P4_an_agent_measured_on_a_draft_world": "an agent is measured on a draft world rather than inferred from a scripted bracket",
    }
    for i, gap in enumerate(oc["G_adopt_gen3"]["precondition_evidence_gaps_the_file_does_not_create"], 3):
        add(f"ME{i:02d}_{gap['precondition']}", ["G_adopt_gen3"],
            "missing" if not gap["holds_now"] else "present", gap["precondition"],
            precondition_closure.get(gap["precondition"], "the precondition holds and is attested where the owner file requires"),
            [_ptr(CONSEQUENCE,
                  "counterfactuals/option_consequences/G_adopt_gen3/precondition_evidence_gaps_the_file_does_not_create/"
                  f"{i-3}/holds_now", gap["holds_now"])],
            why_absent_or_not_created=gap["why"])

    # The explicit not-created rows of every option. These are not duplicated
    # when they are already one of the structured generator preconditions.
    seen = {r["evidence_item"] for r in rows}
    n = len(rows) + 1
    for opt in OPTIONS:
        for text in oc[opt]["what_the_decision_file_alone_does_not_create"]:
            if text in seen:
                continue
            seen.add(text)
            idx = oc[opt]["what_the_decision_file_alone_does_not_create"].index(text)
            add(f"ME{n:02d}_{opt}_does_not_create", [opt], "not_created_by_the_decision_file",
                text,
                "the named evidence or step exists independently of the decision file, if the chosen path relies on it",
                [_ptr(CONSEQUENCE,
                      f"counterfactuals/option_consequences/{opt}/what_the_decision_file_alone_does_not_create/{idx}",
                      text)])
            n += 1

    # Every readiness limitation is a matrix row too. The scopes are explicit
    # rather than inferred from incidental wording: most limitations bound the
    # execution evidence as a whole; the drafted-engine and P_patch rows name
    # the option whose evidence they bound.
    readiness_scopes = {
        0: list(OPTIONS),                     # the whole suite in any state
        1: list(OPTIONS),                     # checks that rebuild
        2: ["G_adopt_gen3"],                  # the drafted engine beyond two worlds
        3: ["P_patch"],                       # a build of record under P_patch
        4: list(OPTIONS),                     # a real owner entry through the gates
        5: list(OPTIONS),                     # execute in this tree
        6: list(OPTIONS),                     # repair of what the readings found
        7: list(OPTIONS),                     # pins outside the tracked-file search
    }
    for j, text in enumerate(readiness["not_measured"]):
        add(f"ME{n:02d}_readiness_not_measured_{j}", readiness_scopes.get(j, list(OPTIONS)), "not_measured",
            text,
            "the limitation is measured, repaired, or explicitly carried forward by later work; this packet does not close it",
            [_ptr(READINESS, f"not_measured/{j}", text)])
        n += 1

    return {
        "what": ("missing or not-measured evidence, including evidence a valid owner decision file cannot create; "
                 "a row marked not_measured is not filled in by inference"),
        "rows": rows,
        "rows_where_owner_file_alone_creates_it": sorted(r["id"] for r in rows if r["owner_decision_file_alone_creates_it"]),
        "no_agent_counterfactual_is_invented": True,
    }


def consequences(readiness: dict[str, Any], consequence: dict[str, Any], matrix: dict[str, Any],
                 repairs: dict[str, Any]) -> dict[str, Any]:
    """C: consequence rows whose values are evidence pointers."""
    neg = consequence["negative_result_preservation"]
    ir = consequence["implementation_readiness"]
    es = _json(REHEARSAL)["E_run_and_execute"]["summary"]
    rows = [
        {
            "id": "C01_no_owner_decision_exists",
            "consequence": "execution remains in the pre-decision state",
            "value": consequence["owner_packet"]["decision_file"]["exists"] is False,
            "evidence": [_ptr(CONSEQUENCE, "owner_packet/decision_file/exists",
                              consequence["owner_packet"]["decision_file"]["exists"])],
        },
        {
            "id": "C02_negative_result_is_preserved",
            "consequence": "no execution path in the packet removes the seed-521 negative result",
            "value": neg["preserved"],
            "evidence": neg["evidence"],
        },
        {
            "id": "C03_implementation_is_not_guard_neutral",
            "consequence": "even a valid decision moves checks; execution is therefore not a silent operational step",
            "value": not ir["implementation_is_guard_neutral"],
            "evidence": [_ptr(CONSEQUENCE, "implementation_readiness/implementation_is_guard_neutral",
                              ir["implementation_is_guard_neutral"])],
        },
        {
            "id": "C04_reversion_restores_tree_not_battery",
            "consequence": "the rehearsed rollback restores bytes but not the whole check battery",
            "value": ir["rollback_restores_the_work_tree"] and not ir["rollback_restores_the_battery"],
            "evidence": [
                _ptr(CONSEQUENCE, "implementation_readiness/rollback_restores_the_work_tree",
                     ir["rollback_restores_the_work_tree"]),
                _ptr(CONSEQUENCE, "implementation_readiness/rollback_restores_the_battery",
                     ir["rollback_restores_the_battery"]),
            ],
        },
        {
            "id": "C05_generator_draft_is_not_the_priced_engine",
            "consequence": "D198 prices do not transfer exactly to G_adopt_gen3",
            "value": not consequence["verdict"]["d198_prices_transfer_exactly_to_g_adopt_gen3"],
            "evidence": [_ptr(CONSEQUENCE, "verdict/d198_prices_transfer_exactly_to_g_adopt_gen3",
                              consequence["verdict"]["d198_prices_transfer_exactly_to_g_adopt_gen3"])],
        },
        {
            "id": "C06_agent_counterfactual_remains_unmeasured",
            "consequence": "the instruction change means no committed episode identifies an agent under the amended engine",
            "value": consequence["mechanism"]["conditions"]["T4_the_agent_reads_the_same_instruction"] is False,
            "evidence": [_ptr(CONSEQUENCE, "mechanism/conditions/T4_the_agent_reads_the_same_instruction",
                              consequence["mechanism"]["conditions"]["T4_the_agent_reads_the_same_instruction"])],
        },
        {
            "id": "C07_scripted_transform_is_not_retroactive_fix",
            "consequence": "mechanical row movement does not rewrite what the frozen engine produced",
            "value": _json(BLAST)["verdict"]["row_transform"] == "not_a_retroactive_fix",
            "evidence": [_ptr(BLAST, "verdict/row_transform",
                              _json(BLAST)["verdict"]["row_transform"])],
        },
        {
            "id": "C08_missing_evidence_is_not_created_by_the_owner_file",
            "consequence": "the missing-evidence matrix has no row the decision file alone creates",
            "value": not matrix["rows_where_owner_file_alone_creates_it"],
            "evidence": [_ptr(CONSEQUENCE, "counterfactuals/option_consequences/G_adopt_gen3/precondition_evidence_gaps_the_file_does_not_create",
                              consequence["counterfactuals"]["option_consequences"]["G_adopt_gen3"][
                                  "precondition_evidence_gaps_the_file_does_not_create"])],
        },
        {
            "id": "C09_repair_plan_is_conditional_and_guard_neutral",
            "consequence": "the repair plan is stated as conditional repairs, not as applied edits or weakened checks",
            "value": repairs["all_repairs_guard_neutral_as_stated"] and repairs["none_is_applied_here"],
            "evidence": [_ptr(READINESS, "readings/R9_no_battery_entry_writes_the_work_tree",
                              readiness["readings"]["R9_no_battery_entry_writes_the_work_tree"])],
        },
        {
            "id": "C10_execute_not_run_is_the_rehearsed_interface",
            "consequence": "the guarded execute interface accepted every control and refused every attack in the rehearsal; the older run interface did not",
            "value": (es["execute"]["controls"] == es["execute"]["controls_accepted"]
                      and es["execute"]["attacks"] == es["execute"]["attacks_refused"]
                      and es["run"]["attacks_refused"] < es["run"]["attacks"]),
            "evidence": [
                _ptr(REHEARSAL, "E_run_and_execute/summary/execute/controls", es["execute"]["controls"]),
                _ptr(REHEARSAL, "E_run_and_execute/summary/execute/controls_accepted", es["execute"]["controls_accepted"]),
                _ptr(REHEARSAL, "E_run_and_execute/summary/execute/attacks", es["execute"]["attacks"]),
                _ptr(REHEARSAL, "E_run_and_execute/summary/execute/attacks_refused", es["execute"]["attacks_refused"]),
                _ptr(REHEARSAL, "E_run_and_execute/summary/run/attacks", es["run"]["attacks"]),
                _ptr(REHEARSAL, "E_run_and_execute/summary/run/attacks_refused", es["run"]["attacks_refused"]),
            ],
        },
    ]
    per_option = {}
    for opt in OPTIONS:
        row = ir["by_option"][opt]
        per_option[opt] = {
            "decision_alone_is_guard_neutral": row["decision_alone_is_guard_neutral"],
            "execution_is_guard_neutral": row["execution_is_guard_neutral"],
            "touches_src_once_carried_out": row.get("touches_src_once_carried_out", False),
            "forward_transcript": row["forward_transcript"],
            "rollback_transcript": row["rollback_transcript"],
        }
    return {
        "rows": rows,
        "all_rows_hold": all(r["value"] is True for r in rows),
        "by_option": per_option,
    }


def build() -> dict[str, Any]:
    consequence = _json(CONSEQUENCE)
    readiness = _json(READINESS)
    package = _json(PACKAGE)
    inv = inventory(readiness, package)
    rep = repair_plan(readiness, consequence)
    mat = missing_evidence(consequence, readiness)
    cons = consequences(readiness, consequence, mat, rep)
    owner_exists = (ROOT / OWNER_DECISION).exists()
    draft_gate_exists = (ROOT / DRAFT_GATE).exists()
    inputs = {k: _sha(ROOT / v) for k, v in INPUTS.items() if (ROOT / v).exists()}
    inputs_by_path = {v: _sha(ROOT / v) for v in INPUTS.values() if (ROOT / v).exists()}
    missing_inputs = sorted(v for v in INPUTS.values() if not (ROOT / v).exists())
    report = {
        "_schema": SCHEMA,
        "lane": LANE,
        "decision": DECISION,
        "generated_by": SCRIPT,
        "_note": ("post hoc, exploratory; generated from committed artifacts; not an owner decision, "
                  "not a recommendation, not a patch application and not an agent counterfactual"),
        "inputs_sha256": inputs,
        "inputs_sha256_by_path": dict(sorted(inputs_by_path.items())),
        "missing_inputs": missing_inputs,
        "owner_decision": {
            "path": OWNER_DECISION,
            "exists": owner_exists,
            "written_by": "a person; this script never writes it",
        },
        "in_this_tree": {
            "owner_decision_file_exists": owner_exists,
            "generator_gate_file_exists": draft_gate_exists,
            "p_corrected_protocol_exists": (ROOT / P_PROTOCOL_OUT).exists(),
            "patch_application_or_reversion_run_here": False,
        },
        "I_patch_application_reversion_inventory": inv,
        "R_guard_neutral_repair_plan": rep,
        "M_missing_evidence_matrix": mat,
        "C_machine_checked_consequences": cons,
        "verdict": {
            "state": ("execution_readiness_packet_current; awaiting_owner_decision; "
                      "repairs_planned_not_applied; negative_result_preserved"),
            "owner_decision_exists": owner_exists,
            "option_chosen_here": None,
            "negative_result_preserved": consequence["negative_result_preservation"]["preserved"],
            "implementation_is_guard_neutral": consequence["implementation_readiness"]["implementation_is_guard_neutral"],
            "rollback_restores_the_rehearsed_work_tree": consequence["implementation_readiness"]["rollback_restores_the_work_tree"],
            "rollback_restores_the_check_battery": consequence["implementation_readiness"]["rollback_restores_the_battery"],
            "all_inventory_patch_pins_match": all(
                p["sha256"] is not None and p["matches_owner_package_pin"]
                for o in OPTIONS for p in inv["by_option"][o]["patches"]
                if p["path"].endswith(".patch")),
            "all_consequence_rows_hold": cons["all_rows_hold"],
            "all_repair_rows_guard_neutral_as_stated": rep["all_repairs_guard_neutral_as_stated"],
            "no_agent_counterfactual_invented": mat["no_agent_counterfactual_is_invented"],
            "packet_ready_for_owner_use": (not owner_exists and not draft_gate_exists
                                           and consequence["negative_result_preservation"]["preserved"]
                                           and cons["all_rows_hold"]),
        },
        "not_done_here": [
            "no owner option is chosen and no owner file is written",
            "no patch is applied, committed, reverted or rolled back in this tree",
            "no guard, gate, test, frozen file or sealed input is edited",
            "no world is built and no agent is run",
            "the unmeasured agent counterfactual is left missing, not inferred",
            "the repair plan is conditional; implementing it after a real owner decision is separate work",
        ],
    }
    return report


def _fmt_list(xs: list[str]) -> str:
    return ", ".join(f"`{x}`" for x in xs) if xs else "none"


def render(rep: dict[str, Any]) -> str:
    v = rep["verdict"]
    L = [
        "# Seed 521: owner execution readiness (post hoc, exploratory)",
        "",
        (f"Generated by `{SCRIPT}` from `{REPORT_REL}`; do not edit. This is not an owner decision, "
         "not a recommendation, not a patch application and not an agent rerun. The negative result stays visible."),
        "",
        "## Verdict",
        "",
        f"- state: `{v['state']}`",
        f"- owner decision exists: {_yes(v['owner_decision_exists'])}",
        f"- option chosen here: `{v['option_chosen_here']}`",
        f"- negative result preserved: {_yes(v['negative_result_preserved'])}",
        f"- implementation is guard-neutral: {_yes(v['implementation_is_guard_neutral'])}",
        (f"- rollback restores rehearsed work tree / check battery: "
         f"{_yes(v['rollback_restores_the_rehearsed_work_tree'])} / {_yes(v['rollback_restores_the_check_battery'])}"),
        f"- all consequence rows hold: {_yes(v['all_consequence_rows_hold'])}",
        f"- agent counterfactual invented: {_yes(not v['no_agent_counterfactual_invented'])}",
        "",
        "## I. Exact patch, application and reversion inventory",
        "",
        "| Option | Patches / pinned inputs | Target files | Forward transcript | Reversion transcript | Rehearsed way back |",
        "|---|---|---|---|---|---|",
    ]
    inv = rep["I_patch_application_reversion_inventory"]["by_option"]
    for opt in OPTIONS:
        row = inv[opt]
        patches = []
        targets = []
        for p in row["patches"]:
            patches.append(f"`{p['path']}` `{p['sha256'][:12]}`")
            targets.extend(p["target_files"])
        L.append("| `{}` | {} | {} | {} | {} | {} |".format(
            opt,
            "<br>".join(patches) or "none",
            "<br>".join(f"`{x}`" for x in sorted(set(targets))) or "none beyond the owner file and entry",
            "<br>".join(row["forward_transcript"]) or "nothing beyond the owner file and entry",
            "<br>".join(row["rollback_transcript"]) or "a later dated entry",
            _fmt_list(row["way_back_states"])))
    L += [
        "",
        "The transcript columns are the D162 package transcripts, preserved exactly as evidence. They are not the copyable execution interface: the rehearsed guarded interface is `preflight` followed by `execute` of `scripts/v3x_seed521_owner_rehearsal.py`.",
        "",
        "| Option | Entry lines | Preflight | Execute | Rollback |",
        "|---|---|---|---|---|",
    ]
    for opt in OPTIONS:
        gui = inv[opt]["guarded_owner_interface"]
        rb = gui["execute_rollback"] or gui["rollback_where_no_patch_exists"]
        L.append("| `{}` | `{}` | `{}` | `{}` | {} |".format(
            opt, gui["entry_lines"], gui["preflight_forward"], gui["execute_forward"],
            f"`{rb}`" if rb.startswith("uv run") else rb))
    L += [
        "",
        "The decision template itself is printed by `uv run python scripts/v3x_seed521_owner_package.py decision-template --option <option>`; no lane script writes the owner file.",
        "",
        ("The state inventory is machine-readable in the report. It includes, per rehearsal state, the exact files differing from the base commit, "
         "the states whose work trees are byte-equal, the check entries moved, and the check entries that write the work tree. "
         "Rollback restored the rehearsed work tree but not the whole check battery; both facts are consequences, not defects hidden by the packet."),
        "",
        "## R. Guard-neutral repair plan",
        "",
        "Guard-neutral means: no refusal weakened, no assertion deleted, no history rewritten, and no frozen input edited as a repair side effect. Every row is conditional and unapplied.",
        "",
        "| Repair | Trigger | Observed in | Planned repair |",
        "|---|---|---|---|",
    ]
    for r in rep["R_guard_neutral_repair_plan"]["repairs"]:
        L.append("| `{}` | {} | {} | {} |".format(
            r["id"], r["trigger"], _fmt_list(r["observed_in"]),
            "<br>".join(r["planned_repair"])))
    L += [
        "",
        "## M. Missing-evidence matrix",
        "",
        "| Row | Blocks | State | Evidence item | Closes when | Owner file alone creates it |",
        "|---|---|---|---|---|---|",
    ]
    for r in rep["M_missing_evidence_matrix"]["rows"]:
        L.append("| `{}` | {} | `{}` | {} | {} | {} |".format(
            r["id"], _fmt_list(r["blocks"]), r["current_state"], r["evidence_item"], r["closes_when"],
            _yes(r["owner_decision_file_alone_creates_it"])))
    L += [
        "",
        "Rows that mention noisy scans, draft worlds or agents are evidence debts. They are not filled in by scenario arithmetic, scripted-row transforms or inference.",
        "",
        "## C. Machine-checked consequences",
        "",
        "| Consequence | Holds | Meaning |",
        "|---|---|---|",
    ]
    for r in rep["C_machine_checked_consequences"]["rows"]:
        L.append(f"| `{r['id']}` | {_yes(r['value'])} | {r['consequence']} |")
    L += [
        "",
        "Each consequence row carries evidence pointers in the JSON report. `check` resolves those pointers against the committed files rather than trusting the prose.",
        "",
        "## Not done here",
        "",
    ]
    L += [f"- {x}" for x in rep["not_done_here"]]
    L += [
        "",
        "## Inputs",
        "",
    ]
    L += [f"- `{path}` `{rep['inputs_sha256'][name][:16]}`" for name, path in sorted(INPUTS.items()) if name in rep["inputs_sha256"]]
    if rep["missing_inputs"]:
        L += ["", "Missing inputs: " + _fmt_list(rep["missing_inputs"])]
    return "\n".join(L) + "\n"


def _walk_ptrs(obj: Any):
    if isinstance(obj, dict):
        if set(obj) == {"file", "path", "value"}:
            yield obj
        else:
            for v in obj.values():
                yield from _walk_ptrs(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk_ptrs(v)


def check() -> list[str]:
    bad = []
    if not REPORT.exists():
        return [f"{REPORT_REL} is missing"]
    if not DOC.exists():
        bad.append(f"{DOC_REL} is missing")
        return bad
    try:
        committed = json.loads(REPORT.read_text())
    except json.JSONDecodeError as e:
        return [f"{REPORT_REL} is not JSON: {e}"]
    fresh = build()
    if REPORT.read_text() != _canon(fresh):
        bad.append(f"{REPORT_REL} is not what the script writes now")
    if DOC.read_text() != render(fresh):
        bad.append(f"{DOC_REL} is not what the script writes now")
    if committed != fresh:
        bad.append("the committed report is not the fresh build")
    if fresh["_schema"] != SCHEMA or fresh["lane"] != LANE:
        bad.append("schema or lane is wrong")
    for name, rel in INPUTS.items():
        p = ROOT / rel
        if not p.exists():
            bad.append(f"input missing: {rel}")
        elif fresh["inputs_sha256"].get(name) != _sha(p):
            bad.append(f"input hash stale: {rel}")
        elif fresh["inputs_sha256_by_path"].get(rel) != _sha(p):
            bad.append(f"input path hash stale: {rel}")
    logical_as_paths = {
        INPUTS[name]: fresh["inputs_sha256"][name]
        for name in INPUTS if name in fresh["inputs_sha256"]
    }
    present_logical_as_paths = {
        rel: digest for rel, digest in logical_as_paths.items() if (ROOT / rel).exists()
    }
    if fresh["inputs_sha256_by_path"] != dict(sorted(present_logical_as_paths.items())):
        bad.append("logical and path-keyed input hash tables disagree")
    for ptr in _walk_ptrs(fresh):
        try:
            got = _get(_json(ptr["file"]), ptr["path"])
        except (KeyError, IndexError, TypeError, OSError, json.JSONDecodeError) as e:
            bad.append(f"evidence pointer does not resolve: {ptr['file']} {ptr['path']}: {e}")
            continue
        if got != ptr["value"]:
            bad.append(f"evidence pointer value moved: {ptr['file']} {ptr['path']}")
    if (ROOT / OWNER_DECISION).exists():
        bad.append("an owner decision exists; this pre-decision readiness packet is stale")
    if (ROOT / DRAFT_GATE).exists() or (ROOT / P_PROTOCOL_OUT).exists():
        bad.append("a draft output exists in this tree; the packet's no-application boundary is false")
    # Patch inventory: exact bytes, package pins and target files.
    package = _json(PACKAGE)
    pins = package.get("sha256", {})
    for opt in OPTIONS:
        row = fresh["I_patch_application_reversion_inventory"]["by_option"][opt]
        for p in row["patches"]:
            rel = p["path"]
            if not (ROOT / rel).exists() or p["sha256"] != _sha(ROOT / rel):
                bad.append(f"inventory hash is stale for {rel}")
            if rel.endswith(".patch"):
                if pins.get(rel) != p["sha256"]:
                    bad.append(f"owner-package pin mismatch for {rel}")
                if p["target_files"] != patch_targets(rel):
                    bad.append(f"patch target inventory is stale for {rel}")
            elif pins.get(rel) is not None and pins.get(rel) != p["sha256"]:
                bad.append(f"owner-package pin mismatch for {rel}")
        if row["forward_transcript"] != _json(PACKAGE)["O_options"][opt]["forward"]:
            bad.append(f"forward transcript mismatch for {opt}")
    # Guard neutrality is a stated invariant of every repair row. The check is
    # deliberately strict about the prohibitions rather than trusting prose.
    for row in fresh["R_guard_neutral_repair_plan"]["repairs"]:
        inv = row["guard_neutral_invariants"]
        if inv["deletes_assertions"] or inv["weakens_preflight_or_execute_refusals"] or inv["rewrites_decision_history"]:
            bad.append(f"repair row is not guard-neutral: {row['id']}")
        if row["status"] != "planned_not_implemented":
            bad.append(f"repair row is not explicitly unapplied: {row['id']}")
    # Missing-evidence completeness: every not_measured row of the readiness
    # report appears exactly once in the matrix.
    readiness = _json(READINESS)
    needed = [r["evidence_item"] for r in fresh["M_missing_evidence_matrix"]["rows"]]
    for text in readiness["not_measured"]:
        if needed.count(text) != 1:
            bad.append(f"missing-evidence matrix does not carry readiness limitation exactly once: {text[:80]}")
    if fresh["M_missing_evidence_matrix"]["rows_where_owner_file_alone_creates_it"]:
        bad.append("a matrix row claims the owner file alone creates evidence")
    if not fresh["verdict"]["negative_result_preserved"]:
        bad.append("the negative result is not preserved")
    if fresh["verdict"]["option_chosen_here"] is not None:
        bad.append("an option is chosen")
    return sorted(set(bad))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=("build", "check", "render"))
    ap.add_argument("--check", action="store_true", help="with build: fail instead of writing on drift")
    a = ap.parse_args(argv)
    if a.cmd == "check":
        bad = check()
        for x in bad:
            print(f"FAIL: {x}")
        print(f"seed521 execution readiness: {len(bad)} problem(s)")
        return 1 if bad else 0
    rep = build()
    if a.cmd == "render":
        print(render(rep), end="")
        return 0
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    report_text, doc_text = _canon(rep), render(rep)
    if a.check:
        bad = []
        if not REPORT.exists() or REPORT.read_text() != report_text:
            bad.append(f"{REPORT_REL} differs")
        if not DOC.exists() or DOC.read_text() != doc_text:
            bad.append(f"{DOC_REL} differs")
        for x in bad:
            print(f"FAIL: {x}")
        print(f"seed521 execution readiness build-check: {len(bad)} problem(s)")
        return 1 if bad else 0
    REPORT.write_text(report_text)
    DOC.write_text(doc_text)
    print(f"wrote {REPORT_REL} and {DOC_REL}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
