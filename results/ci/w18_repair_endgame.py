"""Integration-safe ordering from the red wave-18 head to the still-open wave-17 close.

    uv run python results/ci/w18_repair_endgame.py plan   # print the ordering; writes nothing
    uv run python results/ci/w18_repair_endgame.py write  # write results/ci/closure_endgame/w18_repair/
    uv run python results/ci/w18_repair_endgame.py check  # byte-check the committed files

This is not a close and not a validation receipt. It exists because the wave-18 integrated
head completed hosted-red after the wave-18 integration report was written, while wave 17
was already open. The safe order therefore has two evidence boundaries that must not be
collapsed:

* the red wave-18 run is stored as failure evidence before repair work is integrated; and
* the wave-17 fixed point is walked only on `hillclimb/w17-integrated-malha`, with its own
  push blocks, exact-head local row, export, hosted observation and closure verification.

The ordering artifact is generated from the stored red evidence and git. The rehearsal is a
state-machine ordering rehearsal only: it runs no tests, downloads nothing, writes no receipt
and closes nothing.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def _load(name: str):
    key = f"_malha_w18_repair_endgame_{name}"
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, HERE / f"{name}.py")
        sys.modules[key] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sys.modules[key])
    return sys.modules[key]


ft = _load("final_head_tests")
ra = _load("run_attempts")
ce = _load("closure_endgame")
ci = ft.ci

SCHEMA = "malha-w18-repair-endgame/1"
DECISION = "D258"
WAVE = "w18"
CLOSURE_WAVE = "w17"
OUT = HERE / "closure_endgame" / "w18_repair"
OK, OPEN = 0, 1

PIN = {
    "branch": "hillclimb/w18-integrated-malha",
    "final_head": "911a404e1a251889a5eb555436d31235933eef99",
    "run_id": 47623270817,
}
CLOSURE_BRANCH = "hillclimb/w17-integrated-malha"

CONTROLS = (
    "red_evidence_append_only",
    "red_artifacts_not_validation",
    "source_package_before_release_layers",
    "integration_push_after_focused_checks",
    "integration_branch_is_not_closure",
    "w17_push_only_at_fixedpoint_blocks",
    "exact_head_green_before_tail_push",
    "exact_head_row_exported_before_tail_push",
    "hosted_exact_head_green_before_verification",
)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def dumps(obj) -> str:
    return json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def read_json(path: Path) -> dict:
    return json.loads(path.read_text())


def red_evidence() -> dict:
    """The stored wave-18 red evidence, with only the fields this ordering reads."""
    final = ft.evidence(WAVE)
    attempts = ra.record(WAVE)
    problems = []
    if final.get("verdict") != "final_head_run_red_stored":
        problems.append(f"final-head evidence verdict is {final.get('verdict')}")
    if attempts.get("verdict") != "not_success":
        problems.append(f"run-attempts verdict is {attempts.get('verdict')}")
    if attempts.get("attempts_counted_as_validation_runs"):
        problems.append("a failed wave-18 attempt is counted as a validation run")
    if ft.RED_FINAL_HEADS.get(WAVE, {}).get("run_id") != PIN["run_id"]:
        problems.append("final_head_tests.py does not pin the wave-18 red run")
    if ra.PINNED.get(WAVE, {}) != {
        "branch": PIN["branch"], "commit": PIN["final_head"], "run_id": PIN["run_id"]
    }:
        problems.append("run_attempts.py does not pin the wave-18 red run")
    problems += ft.disclosure_problems(WAVE)
    files = {}
    for rel in (
        f"{ci.CI_DIR}/final_head_tests/w18/final_push_observation.json",
        f"{ci.CI_DIR}/final_head_tests/w18/FINAL_HEAD_TESTS.json",
        f"{ci.CI_DIR}/run_attempts/w18/attempts_observation.json",
        f"{ci.CI_DIR}/run_attempts/w18/RUN_ATTEMPTS.json",
    ):
        p = ROOT / rel
        files[rel] = {"present": p.is_file(), "sha256": sha256(p.read_bytes()) if p.is_file() else None}
        if not p.is_file():
            problems.append(f"{rel} is absent")
    tiers = []
    for t in final.get("tiers", []):
        tests = t.get("tests") or {}
        tiers.append({
            "tier": t.get("tier"),
            "receipt_stored": t.get("receipt_stored"),
            "steps_not_passed": t.get("steps_not_passed"),
            "tests_collected": tests.get("collected"),
            "tests_passed": tests.get("passed"),
            "tests_failed": len(tests.get("failed", [])),
            "tests_errored": len(tests.get("errors", [])),
            "tests_skipped": tests.get("skipped"),
        })
    return {
        "pin": PIN,
        "final_head_evidence": {
            "path": f"{ci.CI_DIR}/final_head_tests/w18/",
            "verdict": final.get("verdict"),
            "run_conclusion": final.get("run_conclusion"),
            "tests_verdict": final.get("tests_verdict"),
            "failing_tests": final.get("failing_tests", []),
            "tiers": tiers,
        },
        "run_attempts": {
            "path": f"{ci.CI_DIR}/run_attempts/w18/",
            "verdict": attempts.get("verdict"),
            "attempts_stored": attempts.get("attempts_stored"),
            "counted_as_validation_runs": attempts.get("attempts_counted_as_validation_runs"),
            "not_counted": attempts.get("attempts_not_counted"),
        },
        "files": files,
        "problems": list(dict.fromkeys(problems)),
    }


def ordering() -> list[dict]:
    branch = PIN["branch"]
    return [
        {"n": 1, "phase": "red ledger", "id": "pin_the_wave18_red_exact_head",
         "status": "executed_in_this_lane",
         "action": "Pin the wave-18 integrated branch, exact head and hosted run in "
                   "results/ci/final_head_tests.py and results/ci/run_attempts.py.",
         "validation": "the pins are compared with the stored API observation and receipts",
         "writes": ["results/ci/final_head_tests.py", "results/ci/run_attempts.py"],
         "refusals": ["a pin alone stores no evidence and counts no validation"]},
        {"n": 2, "phase": "red ledger", "id": "store_the_wave18_red_final_head_once",
         "status": "executed_in_this_lane",
         "action": "Run `make final-head-tests FINAL_HEAD_WAVE=w18`; store the observation "
                   "and uploaded receipts byte for byte under results/ci/final_head_tests/w18/.",
         "validation": "make final-head-tests-check",
         "writes": ["results/ci/final_head_tests/w18/"],
         "refusals": ["an existing observation is never replaced",
                      "a red uploaded receipt is failure evidence, never a counted validation receipt"]},
        {"n": 3, "phase": "red ledger", "id": "store_every_wave18_attempt_once",
         "status": "executed_in_this_lane",
         "action": "Run `make run-attempts RUN_ATTEMPTS_WAVE=w18`; store every attempt, job, "
                   "annotation, artifact and receipt under results/ci/run_attempts/w18/.",
         "validation": "make run-attempts-check",
         "writes": ["results/ci/run_attempts/w18/"],
         "refusals": ["an attempt left out refuses the store",
                      "an attempt that did not conclude success counts as no validation run"]},
        {"n": 4, "phase": "repair integration", "id": "finish_source_repairs_before_closure",
         "status": "integration_executes",
         "action": "Merge the generated-artifact repair lanes and commit every source repair "
                   "before opening the wave-17 endgame walk. A receipt, ledger or layer edit is "
                   "not a source repair.",
         "validation": "frozen-gate, append-only-gate, privacy-gate and the focused repair tests named by the lanes",
         "writes": ["source paths and decision entries"],
         "refusals": ["editing a receipt or ledger to make red evidence look green refuses the walk"]},
        {"n": 5, "phase": "repair integration", "id": "rebuild_source_phase_artifacts_first",
         "status": "integration_executes",
         "action": "At the source commit, rebuild the provenance statement/macros, compile and "
                   "replace both paper PDFs, run `make arxiv-package`, then rebuild the owner "
                   "decision dossier. Commit this source phase before any release layer; do not "
                   "change provenance_macros.tex after it.",
         "validation": "uv run python scripts/provenance_consistency.py check, `make arxiv-check` "
                       "and `make owner-decision-dossier-check`",
         "writes": ["results/provenance/tag_statement.json", "paper/tables/provenance_macros.tex",
                    "paper/tables/provenance_tags.tex", "paper/malha.pdf",
                    "paper/malha_v22_draft.pdf", "paper/arxiv/MANIFEST.json",
                    "results/owner_decision_execution_dossier/",
                    "docs/OWNER_DECISION_EXECUTION_DOSSIER.md"],
         "refusals": ["a later provenance-only edit reopens the source phase",
                      "the arXiv manifest may not pin bytes the source no longer has",
                      ("if owner-dossier semantic fields move, that is a source change and the "
                       "cascade restarts; volatile artifacts are never byte-pinned to hide it")]},
        {"n": 6, "phase": "repair integration", "id": "rebuild_release_layers_in_dependency_order",
         "status": "integration_executes",
         "action": "Walk the release layers in order, one commit per layer: `make release-refresh` "
                   "and commit release/; `make paper-preflight` and commit its two outputs; "
                   "`make hf-cross-gzip` and commit its outputs; `make hf-offline-proof` and commit "
                   "its two outputs.",
         "validation": "`make hf-offline-proof-check`, `make arxiv-check`, "
                       "`make paper-preflight-check`, and focused pytest on the arXiv, HF-proof "
                       "and paper-preflight test files",
         "writes": ["release/", "paper/arxiv/PREFLIGHT.json", "docs/PAPER_PREFLIGHT.md",
                    "results/release/hf_cross_gzip.json", "docs/HF_CROSS_GZIP.md",
                    "results/release/hf_offline_proof.json", "docs/HF_OFFLINE_PROOF.md"],
         "refusals": ["redoing an earlier layer reopens later layers",
                      "a stale builder byte-pin is repaired by rerunning the proof, never by editing the receipt"]},
        {"n": 7, "phase": "repair integration", "id": "push_and_observe_the_integration_branch",
         "status": "integration_executes",
         "action": f"Only after the focused artifact checks pass, push the integration branch once "
                   f"and observe its exact-head hosted run. If it is red, store and disclose that red "
                   f"run and stop; do not treat the branch as closure evidence. The red run of `{branch}` "
                   "remains visible either way.",
         "validation": "make final-head-tests-observe on the exact integration HEAD",
         "writes": ["files in the git directory only"],
         "refusals": ["a pending or red hosted observation is not a green row",
                      "a green integration branch is not the wave-17 closure fixed point"]},
        {"n": 8, "phase": "wave-17 reconciliation", "id": "reconcile_the_repair_into_the_exact_w17_branch",
         "status": "integration_executes",
         "action": f"Check out `{CLOSURE_BRANCH}` exactly, reconcile the repaired integration head "
                   "without force or rewriting, clean the tree and stashes, and inspect the ledger. "
                   "Do not push this reconciliation outside the fixed-point push blocks.",
         "validation": "git status is empty; the wave-17 ledger is append-only; both red evidence stores remain present",
         "writes": [],
         "refusals": ["never force-push the wave branch",
                      "a diverged origin is reconciled explicitly, never overwritten"]},
        {"n": 9, "phase": "wave-17 closure", "id": "open_the_w17_walk_without_push_permission",
         "status": "integration_executes",
         "action": "Run `make closure-fixedpoint-run CLOSURE_WAVE=w17 CLOSURE_SESSION=<session>` "
                   "without CLOSURE_FLAGS=--push. Let it open the next walk and rebuild the release "
                   "layers inside that walk.",
         "validation": "the fixed point blocks at `pushed` or fails with evidence preserved",
         "writes": ["release/", "paper/arxiv/", "results/release/", "docs/HF_CROSS_GZIP.md",
                    "docs/HF_OFFLINE_PROOF.md", "results/ci/walks/w17.jsonl"],
         "refusals": ["a failed layer command is a step_failed row and the walk is not continued"]},
        {"n": 10, "phase": "wave-17 closure", "id": "push_only_at_the_two_fixedpoint_blocks",
         "status": "integration_executes",
         "action": f"When and only when the fixed point blocks at `pushed`, push HEAD once to "
                   f"refs/heads/{CLOSURE_BRANCH}; rerun without --push. When and only when it blocks "
                   "at `entry_pushed`, push the derived pushed-head-entry commit once and rerun.",
         "validation": "the fixed point itself derives the block and the entry",
         "writes": [],
         "refusals": ["no tail is pushed in either contents or entry push",
                      "a duplicate, foreign or manually typed pushed-head entry refuses"]},
        {"n": 11, "phase": "wave-17 closure", "id": "replace_receipts_and_close_atomically",
         "status": "integration_executes",
         "action": "Let the fixed point replace the local and hosted receipts only after the entry "
                   "push, render the closing record, append receipts_closed, render the outcome and "
                   "commit those pieces atomically; then run release-close and commit its record.",
         "validation": "make release-order and the fixed-point ledger rules",
         "writes": ["results/ci/"],
         "refusals": ["archived wave-16 slot bytes are never wave-17 evidence",
                      "a red hosted run is failure evidence, not a receipt",
                      "release-close before the atomic receipt commit refuses"]},
        {"n": 12, "phase": "wave-17 closure", "id": "validate_export_and_only_then_push_the_tail",
         "status": "integration_executes",
         "action": "When tail_pushed is the only open step, run `make final-head-tests-run` once on "
                   "the exact clean candidate HEAD, export with `make final-head-export OUT=<file>` "
                   "and carry out with `make final-head-carry-out BUNDLE=<file>`. Push the tail once "
                   "only if that row is green.",
         "validation": "the exported row is green and names the exact candidate HEAD",
         "writes": ["files in the git directory only"],
         "refusals": ["a dirty tree, absent row, red row or unexported row bars the tail push"]},
        {"n": 13, "phase": "wave-17 closure", "id": "observe_hosted_exact_head_then_verify",
         "status": "integration_executes",
         "action": "After hosted CI at the pushed final head completes, run "
                   "`make final-head-tests-observe`; only a green exact-head hosted observation may "
                   "be followed by `make closure-verify CLOSURE_WAVE=w17` and "
                   "`make closure-fixedpoint-check CLOSURE_WAVE=w17`.",
         "validation": "closure-verify and closure-fixedpoint-check both exit 0",
         "writes": ["files in the git directory only"],
         "refusals": ["a pending, foreign or red hosted exact-head row bars verification",
                      "the wave-18 red ledger is preserved, not overwritten or hidden"]},
    ]


# --------------------------------------------------------------- state-machine rehearsal


def initial_state() -> dict:
    return {
        "red_ledger": False,
        "source_final": False,
        "source_package": False,
        "release_layers": False,
        "integration_checked": False,
        "integration_pushed": False,
        "integration_hosted": None,
        "w17_ready": False,
        "contents_block": False,
        "contents_pushed": False,
        "entry_block": False,
        "entry_pushed": False,
        "tail_ready": False,
        "exact_head_row": None,
        "exact_head_exported": False,
        "tail_pushed": False,
        "hosted_exact_head": None,
        "verified": False,
    }


def refusal(control: str, problem: str) -> dict:
    return {"control": control, "problem": problem}


def apply_action(state: dict, action: str, quality: str | None = None) -> tuple[dict, dict | None]:
    s = copy.deepcopy(state)
    always = {
        "hide_w18_red_run": ("red_evidence_append_only", "stored red evidence is append-only"),
        "count_w18_artifacts_as_validation": (
            "red_artifacts_not_validation", "failed-job artifacts are not validation receipts"),
        "treat_integration_green_as_w17_closure": (
            "integration_branch_is_not_closure", "the integration branch is not the exact wave branch"),
    }
    if action in always:
        control, problem = always[action]
        return state, refusal(control, problem)
    if action == "store_w18_red_evidence":
        if s["red_ledger"]:
            return state, refusal("red_evidence_append_only", "the observation is not replaced")
        s["red_ledger"] = True
    elif action == "finish_source_repairs":
        if not s["red_ledger"]:
            return state, refusal("red_evidence_append_only", "the red run is not ledgered first")
        s["source_final"] = True
    elif action == "build_source_package":
        if not s["source_final"]:
            return state, refusal("source_package_before_release_layers", "the source is not final")
        s["source_package"] = True
    elif action == "rebuild_release_layers":
        if not s["source_package"]:
            return state, refusal("source_package_before_release_layers",
                                  "release layers may not precede the source package")
        s["release_layers"] = True
    elif action == "run_focused_artifact_checks":
        if not s["release_layers"]:
            return state, refusal("source_package_before_release_layers", "the layers are not rebuilt")
        if quality == "green":
            s["integration_checked"] = True
    elif action == "push_integration_branch":
        if not s["integration_checked"]:
            return state, refusal("integration_push_after_focused_checks",
                                  "the integration branch is not pushed before its checks")
        s["integration_pushed"] = True
    elif action == "observe_integration_hosted":
        if not s["integration_pushed"]:
            return state, refusal("w17_push_only_at_fixedpoint_blocks", "the branch was not pushed")
        s["integration_hosted"] = quality
    elif action == "reconcile_w17_exact_branch":
        if s["integration_hosted"] != "green":
            return state, refusal("integration_branch_is_not_closure",
                                  "there is no green repaired integration head to reconcile")
        s["w17_ready"] = True
    elif action == "open_walk_and_rebuild":
        if not s["w17_ready"]:
            return state, refusal("integration_branch_is_not_closure", "the exact branch is not ready")
        s["contents_block"] = True
    elif action == "push_contents_at_block":
        if not s["contents_block"]:
            return state, refusal("w17_push_only_at_fixedpoint_blocks", "no `pushed` block is open")
        s["contents_pushed"] = True
    elif action == "derive_entry_and_block":
        if not s["contents_pushed"]:
            return state, refusal("w17_push_only_at_fixedpoint_blocks", "the contents are not pushed")
        s["entry_block"] = True
    elif action == "push_entry_at_block":
        if not s["entry_block"]:
            return state, refusal("w17_push_only_at_fixedpoint_blocks", "no `entry_pushed` block is open")
        s["entry_pushed"] = True
    elif action == "close_receipts_atomically":
        if not s["entry_pushed"]:
            return state, refusal("w17_push_only_at_fixedpoint_blocks", "the entry is not pushed")
        s["tail_ready"] = True
    elif action == "run_exact_head":
        if not s["tail_ready"]:
            return state, refusal("exact_head_green_before_tail_push", "the closing tail is not ready")
        s["exact_head_row"] = quality
    elif action == "export_exact_head_row":
        if s["exact_head_row"] is None:
            return state, refusal("exact_head_row_exported_before_tail_push",
                                  "there is no exact-head row to export")
        s["exact_head_exported"] = True
    elif action == "push_tail":
        if s["exact_head_row"] != "green":
            return state, refusal("exact_head_green_before_tail_push",
                                  "the last exact-head row is absent or red")
        if not s["exact_head_exported"]:
            return state, refusal("exact_head_row_exported_before_tail_push",
                                  "the exact-head row is not exported")
        s["tail_pushed"] = True
    elif action == "observe_hosted_exact_head":
        if not s["tail_pushed"]:
            return state, refusal("w17_push_only_at_fixedpoint_blocks", "the tail is not pushed")
        s["hosted_exact_head"] = quality
    elif action == "verify_closure":
        if s["hosted_exact_head"] != "green":
            return state, refusal("hosted_exact_head_green_before_verification",
                                  "the hosted exact-head observation is absent or red")
        if not s["red_ledger"]:
            return state, refusal("red_evidence_append_only", "the red ledger is absent")
        s["verified"] = True
    else:
        return state, refusal("unknown_action", f"unknown action {action}")
    return s, None


VALID_SEQUENCE = [
    ("store_w18_red_evidence", None),
    ("finish_source_repairs", None),
    ("build_source_package", None),
    ("rebuild_release_layers", None),
    ("run_focused_artifact_checks", "green"),
    ("push_integration_branch", None),
    ("observe_integration_hosted", "green"),
    ("reconcile_w17_exact_branch", None),
    ("open_walk_and_rebuild", None),
    ("push_contents_at_block", None),
    ("derive_entry_and_block", None),
    ("push_entry_at_block", None),
    ("close_receipts_atomically", None),
    ("run_exact_head", "green"),
    ("export_exact_head_row", None),
    ("push_tail", None),
    ("observe_hosted_exact_head", "green"),
    ("verify_closure", None),
]


def play(actions: list[tuple[str, str | None]]) -> tuple[dict, list[dict]]:
    state = initial_state()
    events = []
    for n, (action, quality) in enumerate(actions, 1):
        state, bad = apply_action(state, action, quality)
        events.append({"n": n, "action": action, "quality": quality,
                       "refused": bad is not None, "refusal": bad})
        if bad:
            break
    return state, events


def prefix(n: int) -> list[tuple[str, str | None]]:
    return VALID_SEQUENCE[:n]


def rehearsal() -> dict:
    final, events = play(VALID_SEQUENCE)
    valid_ok = final["verified"] and all(not e["refused"] for e in events)
    probes = [
        {"id": "the_wave18_red_run_is_not_hidden", "prefix": prefix(1),
         "action": "hide_w18_red_run", "quality": None, "control": "red_evidence_append_only"},
        {"id": "failed_wave18_artifacts_are_not_validation", "prefix": prefix(3),
         "action": "count_w18_artifacts_as_validation", "quality": None,
         "control": "red_artifacts_not_validation"},
        {"id": "release_layers_do_not_precede_the_source_package", "prefix": prefix(2),
         "action": "rebuild_release_layers", "quality": None,
         "control": "source_package_before_release_layers"},
        {"id": "the_integration_branch_is_not_pushed_before_artifact_checks", "prefix": prefix(4),
         "action": "push_integration_branch", "quality": None,
         "control": "integration_push_after_focused_checks"},
        {"id": "a_green_integration_branch_is_not_the_w17_close", "prefix": prefix(7),
         "action": "treat_integration_green_as_w17_closure", "quality": None,
         "control": "integration_branch_is_not_closure"},
        {"id": "w17_is_not_pushed_before_the_contents_block", "prefix": prefix(8),
         "action": "push_contents_at_block", "quality": None,
         "control": "w17_push_only_at_fixedpoint_blocks"},
        {"id": "the_tail_is_not_pushed_before_exact_head_validation", "prefix": prefix(13),
         "action": "push_tail", "quality": None, "control": "exact_head_green_before_tail_push"},
        {"id": "a_red_exact_head_row_bars_the_tail_push",
         "prefix": prefix(13) + [("run_exact_head", "red"), ("export_exact_head_row", None)],
         "action": "push_tail", "quality": None, "control": "exact_head_green_before_tail_push"},
        {"id": "an_unexported_exact_head_row_bars_the_tail_push", "prefix": prefix(14),
         "action": "push_tail", "quality": None,
         "control": "exact_head_row_exported_before_tail_push"},
        {"id": "a_red_hosted_exact_head_observation_bars_verification",
         "prefix": prefix(16) + [("observe_hosted_exact_head", "red")],
         "action": "verify_closure", "quality": None,
         "control": "hosted_exact_head_green_before_verification"},
    ]
    rows = []
    for p in probes:
        state, events = play(p["prefix"] + [(p["action"], p["quality"])])
        last = events[-1]
        got = (last["refusal"] or {}).get("control")
        rows.append({"id": p["id"], "prefix_actions": len(p["prefix"]), "action": p["action"],
                     "expected_control": p["control"], "refused": last["refused"],
                     "control": got, "problem": (last["refusal"] or {}).get("problem"),
                     "as_expected": last["refused"] and got == p["control"] and not state["verified"]})
    exercised = sorted({r["control"] for r in rows if r["as_expected"]})
    return {
        "kind": "state-machine ordering rehearsal only; no validation run, no receipt, no network",
        "valid_sequence": {"actions": [a for a, _ in VALID_SEQUENCE], "all_as_expected": valid_ok,
                           "final_state": final},
        "negative_controls": rows,
        "control_coverage": {"required": sorted(CONTROLS), "exercised": exercised,
                             "missing": sorted(set(CONTROLS) - set(exercised))},
        "all_as_expected": valid_ok and all(r["as_expected"] for r in rows)
                         and not (set(CONTROLS) - set(exercised)),
    }


def build() -> dict:
    evidence = red_evidence()
    reh = rehearsal()
    start = ce.inspect_start(CLOSURE_WAVE)
    problems = list(evidence["problems"])
    if start["problems"]:
        problems += [f"wave-17 open-state premise: {p}" for p in start["problems"]]
    if not reh["all_as_expected"]:
        problems.append("the integration ordering rehearsal does not come out as expected")
    return {
        "schema": SCHEMA,
        "decision": DECISION,
        "depends_on_head": False,
        "what": "the integration-safe order from the red wave-18 exact head through repair, "
                "red ledgering, wave-17 reconciliation, exact-head validation/export, push blocks, "
                "hosted observation and closure verification; not a close and not validation evidence",
        "wave18_red_evidence": evidence,
        "wave17_red_open_state": {
            "branch": start["branch"],
            "commit": start["commit"],
            "ledger": start["ledger"],
            "closing_record_present": start["closing_record_present"],
            "closing_outcome_present": start["closing_outcome_present"],
            "release_closure_stale": start["release_closure"]["stale_for_the_red_open_head"],
            "red_hosted_run": start["red_hosted_run"],
        },
        "ordering": ordering(),
        "rehearsal": reh,
        "non_claims": [
            "no wave-17 ledger row was appended, rewritten or deleted by this lane",
            "no receipt was run or replaced by this lane",
            "no closing record, outcome or release closure exists because of this lane",
            "the wave-18 failed artifacts are failure evidence and counted validation receipts for nothing",
            "a green integration branch would not itself close wave 17",
            "the rehearsal exercises ordering controls in a model; the real gates remain the executors",
        ],
        "problems": problems,
    }


def render(rec: dict) -> str:
    ev = rec["wave18_red_evidence"]
    fe = ev["final_head_evidence"]
    att = ev["run_attempts"]
    w17 = rec["wave17_red_open_state"]
    lines = [
        "# Wave-18 red-head repair to wave-17 closure endgame ordering (D258)",
        "",
        ("Generated by `results/ci/w18_repair_endgame.py`. This is an ordering and rehearsal "
         "artifact, not a close, not a validation receipt and not permission to push. The "
         "wave-18 red evidence is stored failure evidence; integration executes every repair "
         "and closure step. Nothing here rewrites a ledger row, receipt, closing record or archived file."),
        "",
        "## Stored red state",
        "",
        (f"- wave-18 branch `{ev['pin']['branch']}`, exact head `{ev['pin']['final_head']}`, "
         f"hosted run {ev['pin']['run_id']}"),
        (f"- final-head evidence verdict `{fe['verdict']}`; hosted conclusion "
         f"`{fe['run_conclusion']}`; test verdict `{fe['tests_verdict']}`"),
        (f"- run-attempt evidence verdict `{att['verdict']}`; attempts stored "
         f"{att['attempts_stored']}; counted as validation runs: "
         f"{att['counted_as_validation_runs'] or 'none'}"),
        (f"- wave-17 closure branch `{w17['branch']}` remains historically red-open at "
         f"`{w17['commit']}`; ledger rows {w17['ledger']['rows']}, last event "
         f"`{w17['ledger']['last_event']}` in walk {w17['ledger']['walk']}"),
        "",
        "Hosted test tiers stored for the wave-18 red head:",
        "",
        "| tier | steps not passed | collected | passed | failed | errored | skipped |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for t in fe["tiers"]:
        lines.append(
            f"| {t['tier']} | {', '.join(t['steps_not_passed'] or []) or 'none'} | "
            f"{t['tests_collected']} | {t['tests_passed']} | {t['tests_failed']} | "
            f"{t['tests_errored']} | {t['tests_skipped']} |")
    lines += ["", "Failing tests stored for that head:", ""]
    lines += [f"- `{x}`" for x in fe["failing_tests"]]
    lines += ["", "## Required integration-safe order", ""]
    for st in rec["ordering"]:
        lines += [
            f"{st['n']}. **{st['id']}** ({st['phase']}; {st['status']}) — {st['action']}",
            f"   - validation: {st['validation']}",
            f"   - refusals: {'; '.join(st['refusals'])}",
            ""]
    reh = rec["rehearsal"]
    lines += [
        "## Rehearsal",
        "",
        reh["kind"] + ".",
        "",
        f"Valid sequence completes the model close: **{reh['valid_sequence']['all_as_expected']}**.",
        "",
        "| negative control | control exercised | as expected |",
        "|---|---|---:|",
    ]
    for row in reh["negative_controls"]:
        lines.append(f"| {row['id']} | `{row['control']}` | {row['as_expected']} |")
    lines += [
        "",
        "Uncovered controls: " + (", ".join(reh["control_coverage"]["missing"]) or "none"),
        "",
        "## Non-claims",
        "",
    ]
    lines += [f"- {x}." for x in rec["non_claims"]]
    if rec["problems"]:
        lines += ["", "## Problems", ""] + [f"- {x}" for x in rec["problems"]]
    return "\n".join(lines) + "\n"


def command_text() -> str:
    branch = CLOSURE_BRANCH
    return f"""# Wave-18 repair to wave-17 closure operator commands (design; integration executes)

# A. This worker lane already executed the red ledgering for the wave-18 exact head.
#    Verify it offline; never replace the stored observations.
make final-head-tests-check
make run-attempts-check

# B. Integrate every repair first. At the source commit, regenerate the source-phase artifacts
#    in this order. Compile the paper PDFs before packaging; do not edit provenance output later.
uv run python scripts/provenance_consistency.py build
# compile paper/malha.pdf from paper/malha.tex and copy the same bytes to paper/malha_v22_draft.pdf
make arxiv-package
make owner-decision-dossier

# C. Rebuild dependent release layers in dependency order, one commit per layer.
make release-refresh
make paper-preflight
make hf-cross-gzip
make hf-offline-proof
make hf-offline-proof-check
make arxiv-check
make paper-preflight-check
uv run pytest tests/test_arxiv_package.py tests/test_hf_offline_proof.py tests/test_paper_preflight.py

# D. Push and observe the integration branch only after those checks pass. A red observation stops
#    the close and is stored/disclosed; a green integration branch still is not the wave-17 close.
make final-head-tests-observe

# E. Reconcile into the exact wave-17 branch without force; do not push outside fixed-point blocks.
git fetch origin refs/heads/{branch}:refs/remotes/origin/{branch}
git switch {branch}
git status --porcelain --untracked-files=all   # must be empty before the walk

# F. Walk the fixed point WITHOUT --push. Push only when it blocks at `pushed` or `entry_pushed`.
make closure-fixedpoint-run CLOSURE_WAVE=w17 CLOSURE_SESSION=w17-endgame
git push origin HEAD:refs/heads/{branch}   # only at the `pushed` block
make closure-fixedpoint-run CLOSURE_WAVE=w17 CLOSURE_SESSION=w17-endgame
git push origin HEAD:refs/heads/{branch}   # only at the `entry_pushed` block
make closure-fixedpoint-run CLOSURE_WAVE=w17 CLOSURE_SESSION=w17-endgame

# G. When tail_pushed is the only open step, validate and export the exact candidate before pushing.
make final-head-tests-run
make final-head-export OUT=/tmp/w17-final-head-rows.json
make final-head-carry-out BUNDLE=/tmp/w17-final-head-rows.json
git push origin HEAD:refs/heads/{branch}   # only after the exact-head row is green
make closure-fixedpoint-run CLOSURE_WAVE=w17 CLOSURE_SESSION=w17-endgame

# H. Observe the hosted exact head and only then verify closure.
make final-head-tests-observe
make closure-verify CLOSURE_WAVE=w17
make closure-fixedpoint-check CLOSURE_WAVE=w17
"""


def paths() -> tuple[Path, Path, Path]:
    return OUT / "W18_REPAIR_ENDGAME.json", OUT / "README.md", OUT / "OPERATOR_COMMANDS.md"


def outputs() -> dict[Path, str]:
    rec = build()
    j, md, cmds = paths()
    return {j: dumps(rec), md: render(rec), cmds: command_text()}


def write(out=print) -> int:
    files = outputs()
    rec = json.loads(files[paths()[0]])
    if rec["problems"]:
        for p in rec["problems"]:
            out(f"w18 repair endgame: REFUSED ({p})")
        out("w18 repair endgame: nothing was written")
        return OPEN
    for p, text in files.items():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        out(f"wrote {p.relative_to(ROOT).as_posix()}")
    return OK


def check(out=print) -> int:
    files = outputs()
    rec = json.loads(files[paths()[0]])
    bad = list(rec["problems"])
    for p, text in files.items():
        if not p.is_file():
            bad.append(f"{p.relative_to(ROOT).as_posix()} is absent")
        elif p.read_text() != text:
            bad.append(f"{p.relative_to(ROOT).as_posix()} is not what the script writes now")
    for b in bad:
        out(f"w18 repair endgame: {b}")
    if not bad:
        out("w18 repair endgame: ok (ordering artifact current; red evidence stored; no close claimed)")
    return OPEN if bad else OK


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=("plan", "write", "check"))
    a = ap.parse_args(argv)
    if a.cmd == "write":
        return write()
    if a.cmd == "check":
        return check()
    rec = build()
    print(render(rec))
    return OPEN if rec["problems"] else OK


if __name__ == "__main__":
    sys.exit(main())
